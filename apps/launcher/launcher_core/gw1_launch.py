"""GW1 launch pipeline: CreateProcessW (suspended) -> multiclient patch -> resume ->
handle the updater/relaunch handoff -> wait for window -> inject a DLL.

Adapted from the proven primitives already in this repo's root ``Patcher.py`` and
``Py4GW_Launcher.py`` (``Patcher.patch``/``launch_and_patch``, ``GWLauncher.inject_dll``/
``wait_for_gw_window``) -- same ctypes calls, same signature bytes, same offsets. Not a
rewrite: this only reshapes that logic around a ``GameProfile`` input and a single
``LaunchResult`` return value instead of the launcher's global ``log_history`` list and
UI/account model.

Scope for this slice (deliberately narrow): Py4GW injection only -- no gMod injection
yet (near-identical follow-up once this is proven). GW1 auto-login (``-email``/
``-password``/``-character``) is wired up, ported from GWxLauncher's
``Gw1InjectionService`` auto-login arg builder -- see ``_build_auto_login_args``. This
is a headless, scriptable entry point: call ``launch_py4gw_profile(profile)`` and read
the ``LaunchResult``.

``profile.py4gw_enabled`` is no longer a hard requirement to launch at all -- a
profile with it off still launches normally (process creation, the multiclient patch,
resume, window-wait all still happen), it just skips the DLL-injection step. Only the
py4gw_dll_path validation and the actual injection call are conditional on it.

Updater/relaunch handoff (rare, only during a large content update)
---------------------------------------------------------------------
This GW1 client build *can* launch a short-lived update/patcher process first (named
``Gw.tmp``, confirmed via live process-tree monitoring), which exits once the update
is applied, after which the real, final ``Gw.exe`` starts under a new PID -- possibly
from a different install folder than the one launched. Empirically, this only happens
when there's an actual large update to apply: with no update pending, the originally
launched process stays alive and never spawns anything -- confirmed by a clean retest
with no hop, no ``Gw.tmp``, injection straight into the original PID. So this handoff
is real but rare, not the normal case, and shouldn't be assumed to happen on every
launch.

A third variant, also confirmed live: a large individual data-file re-download (e.g.
``Gw.dat``, ~7k files) can happen entirely in-place inside the original process, with
no hop and no hang signal at all -- injection succeeded before the download even
started, and the client (with Py4GW already attached) survived the download running
underneath it. So "large content update" doesn't necessarily imply the exit/relaunch
path; it can also just be silent background I/O in an otherwise-normal, responsive
process.

I looked for the equivalent handling in GWxLauncher's C# GW1 pipeline
(``Gw1LaunchOrchestrator``, ``Gw1InjectionService``, ``Gw1InstanceTracker``,
``Gw1ClientStateProbe``) and did not find an explicit "wait for the first process to
exit, then rescan for the real one" mechanism there for the direct-launch path -- so
this isn't a straight port of existing C# logic the way the injection primitives are.
The one adjacent pattern that *does* exist is ``Gw1InjectionService
.TryApplyMulticlientPatchToRunningProcess`` / ``TryInjectGModBestEffort``, used on the
Steam-launch path to patch/inject into a process the launcher didn't create (and
therefore couldn't suspend) -- ``_apply_multiclient_patch`` here is reused the same
way against the rescanned second-stage process, best-effort, since it can't be
suspended either.

Behavior: after resuming the first (suspended, patched) process, `_wait_for_window_or_exit`
polls once for whichever happens first -- a window on that same still-alive process
(the normal case), or the process exiting (the rare update-hop case). This has to be
a single combined poll and not two sequential waits: waiting out a fixed exit-timeout
before ever checking for a window would burn that entire timeout on every normal
launch, even though the window typically appears within a few seconds. The wait
itself is stall-based, not elapsed-time-based -- see `_wait_for_window_or_exit`'s
docstring for why (short version: a window reporting hung via ``IsHungAppWindow`` is
treated as "still legitimately busy," not a timeout, so a genuinely slow update
doesn't get killed just for taking a while). Only on the "exited" branch do we scan
for a replacement process and re-apply the multiclient patch to it (best-effort,
since it's already running and can't be suspended).

Reserved extension point
-------------------------
``launch_py4gw_profile`` takes an optional ``pre_injection_config`` (see
``PreInjectionConfig`` below). This is an explicit, documented no-op today, not real
logic -- nothing sets it, and `launch_py4gw_profile` does nothing with it even if
something did. It exists because Apo mentioned a name-obfuscation config that will
need to reach the child process before it resumes, and the exact mechanism (env var
vs. file, and the data shape) is still his call to make. See `PreInjectionConfig`'s
docstring for the reasoning behind keeping this inert rather than building real
environment-block-construction logic against a guessed format.
"""

from __future__ import annotations

import configparser
import ctypes
import ctypes.wintypes
import dataclasses
import os
import re
import shutil
import time
import winreg
from typing import Callable
from typing import Optional

import psutil
import pywintypes
import win32gui
import win32process

from launcher_core import mod_root
from launcher_core.crypto import unprotect_password
from launcher_core.mod_root import _mod_root
from launcher_core.profile import GameProfile

kernel32 = ctypes.windll.kernel32
ntdll = ctypes.windll.ntdll
user32 = ctypes.windll.user32

# -- process/memory access rights & flags --
# Multiclient-patch mask: matches Patcher.py / Py4GW_Launcher.py, and also matches
# GWxLauncher's own TryApplyGw1MulticlientPatch OpenProcess call byte-for-byte.
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400

# Injection mask: narrowed to match GWxLauncher's Gw1InjectionService.InjectDllIntoProcess
# exactly (PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
# PROCESS_VM_WRITE | PROCESS_VM_READ = 0x043A). The original Python launchers (this one's
# first draft included) requested PROCESS_ALL_ACCESS (0x1F0FFF) here instead -- no reason
# to request more than the working reference implementation does.
PROCESS_CREATE_THREAD = 0x0002
PROCESS_INJECTION_ACCESS = (
    PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ
)

CREATE_SUSPENDED = 0x00000004

# RELAY 094: GW1's Steam app ID, confirmed against GWxLauncher's own
# SteamLaunchService.Gw1SteamGameId.
STEAM_GW1_APP_ID = "29720"
STEAM_GW1_URI = f"steam://rungameid/{STEAM_GW1_APP_ID}"

# RELAY 094 follow-up: GW1 shows two genuinely distinct Win32 window
# classes during startup, confirmed via a real live capture (GetClassName
# on every new window for the launched PID, not assumed) -- the
# splash/patch dialog is `ArenaNet_Dialog_Class` (a real window, not just a
# transient flash: it stayed up across several observed launches, exactly
# the thing a slow content update would keep visible for minutes), and the
# actual 3D game client is a separate, later-appearing
# `ArenaNet_Dx_Window_Class`. Waiting specifically for this class (see
# `_is_gw_main_window` below), instead of "any visible window for this
# PID," means injection timing no longer depends on how long the dialog
# stays up -- a multi-minute patch just means a longer wait for this class
# to exist, not a premature "found a window" against the splash/patch
# dialog. Applies to both launch paths (direct and Steam) since both share
# `_wait_for_window_or_exit` (the only window-wait function left in this
# file -- `_wait_for_gw_window` used to be a second, flat-timeout variant
# for the Steam path and the post-respawn direct-path wait, but both call
# sites moved onto this one during the same follow-up, since a respawned
# process can show its own splash dialog too and deserves the same
# patient, class-filtered wait as the first one).
GW_MAIN_WINDOW_CLASS = "ArenaNet_Dx_Window_Class"

# RELAY 094 follow-up: Chris's own live-play observation -- the splash/patch
# dialog can close and re-open several times ("1-2 maybe 3" transitions)
# over the course of a single patch cycle, not just once. A window closing
# and re-opening within the *same* process is already handled for free by
# _wait_for_window_or_exit's own polling (it re-checks GW_MAIN_WINDOW_CLASS's
# existence from scratch every pass, regardless of how many times the
# dialog itself has cycled in between) -- but this pipeline's "exited"
# branch (the Gw.tmp-style handoff: the process itself exits and a new one
# takes over) previously only tolerated ONE such exit/respawn before giving
# up, on both launch paths. Bumped to a bounded retry loop instead -- 5 is
# a generous margin over Chris's own "1-2 maybe 3," not a guess pulled from
# nowhere.
MAX_PROCESS_RESPAWN_ATTEMPTS = 5


def _is_gw_main_window(hwnd: int, pid: int) -> bool:
    """True only for `pid`'s real 3D game window -- see `GW_MAIN_WINDOW_CLASS`'s
    own comment for why class name, not just visibility+PID, is the right
    filter here. Swallows `pywintypes.error` itself (returns False) rather
    than letting callers each repeat the same "a window can be destroyed
    mid-enumeration" guard.
    """
    try:
        if not win32gui.IsWindowVisible(hwnd):
            return False
        _, window_pid = win32process.GetWindowThreadProcessId(hwnd)
        if window_pid != pid:
            return False
        return win32gui.GetClassName(hwnd) == GW_MAIN_WINDOW_CLASS
    except pywintypes.error:
        return False

VIRTUAL_MEM = 0x1000 | 0x2000  # MEM_COMMIT | MEM_RESERVE
PAGE_READWRITE = 0x04
MEM_RELEASE = 0x8000
STILL_ACTIVE = 259

# How long a window is allowed to report hung (IsHungAppWindow) before we give up on
# it -- a real freeze/crash, not a legitimate "still installing a big update" stall.
HANG_FAIL_THRESHOLD_DEFAULT = 60.0

# Last-resort safety valve for _wait_for_window_or_exit, not a tuned guess: this
# should only ever be hit if something is silently wrong (no window, no exit, no
# hang reported) since the primary exit conditions are stall-based, not elapsed-time-
# based. 30 minutes is deliberately generous -- a real 15-minute content update
# should never trip this.
ABSOLUTE_CEILING_DEFAULT = 1800.0

# Multiclient patch signature + payload (Patcher.py: byte-for-byte identical).
_MULTICLIENT_SIGNATURE = bytes(
    [0x56, 0x57, 0x68, 0x00, 0x01, 0x00, 0x00, 0x89, 0x85, 0xF4, 0xFE, 0xFF, 0xFF, 0xC7, 0x00, 0x00, 0x00, 0x00, 0x00]
)
_MULTICLIENT_PATCH_PAYLOAD = bytes([0x31, 0xC0, 0x90, 0xC3])
_MULTICLIENT_PATCH_OFFSET = 0x1A
_GW_MODULE_SCAN_SIZE = 0x48D000


class PROCESS_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Reserved1", ctypes.c_void_p),
        ("PebBaseAddress", ctypes.c_void_p),
        ("Reserved2", ctypes.c_void_p * 2),
        ("UniqueProcessId", ctypes.c_ulong),
        ("Reserved3", ctypes.c_void_p),
    ]


class PEB(ctypes.Structure):
    _fields_ = [
        ("InheritedAddressSpace", ctypes.c_ubyte),
        ("ReadImageFileExecOptions", ctypes.c_ubyte),
        ("BeingDebugged", ctypes.c_ubyte),
        ("BitField", ctypes.c_ubyte),
        ("Mutant", ctypes.c_void_p),
        ("ImageBaseAddress", ctypes.c_void_p),
    ]


class STARTUPINFO(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("lpReserved", ctypes.c_wchar_p),
        ("lpDesktop", ctypes.c_wchar_p),
        ("lpTitle", ctypes.c_wchar_p),
        ("dwX", ctypes.c_ulong),
        ("dwY", ctypes.c_ulong),
        ("dwXSize", ctypes.c_ulong),
        ("dwYSize", ctypes.c_ulong),
        ("dwXCountChars", ctypes.c_ulong),
        ("dwYCountChars", ctypes.c_ulong),
        ("dwFillAttribute", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("wShowWindow", ctypes.c_ushort),
        ("cbReserved2", ctypes.c_ushort),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", ctypes.c_void_p),
        ("hStdOutput", ctypes.c_void_p),
        ("hStdError", ctypes.c_void_p),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", ctypes.c_void_p),
        ("hThread", ctypes.c_void_p),
        ("dwProcessId", ctypes.c_ulong),
        ("dwThreadId", ctypes.c_ulong),
    ]


@dataclasses.dataclass
class PreInjectionConfig:
    """Reserved extension point for delivering config to the child process before it
    resumes -- most likely Apo's name-obfuscation hook, which needs its config in
    place before/at injection time, the same shape of problem GWxLauncher already
    solved for GW2 by setting environment variables before injecting its
    folder-redirect hook.

    This is an explicit, documented no-op today, not real logic: `launch_py4gw_profile`
    accepts an instance of this but does nothing with it. The fields below are a guess
    at the eventual shape (env vars and/or a config file path), not a finalized
    contract -- the exact mechanism is still Apo's call to make. Keeping this as an
    inert placeholder (rather than building real environment-block-construction code
    against a guessed format) means there's a stable parameter for future callers to
    target without a signature change, without also carrying speculative, never-
    exercised ctypes code that nothing has ever tested.
    """

    extra_environment: Optional[dict] = None
    config_file_path: Optional[str] = None


@dataclasses.dataclass
class LaunchResult:
    success: bool
    pid: Optional[int]
    error: Optional[str]
    log: list


class _ObservableLog(list):
    """A plain list of log lines that also notifies an optional callback as each line
    is added -- lets a caller (e.g. a UI running this on a background thread) observe
    pipeline progress live, without needing access to internal state. Behaves exactly
    like a list to everything else (iteration, indexing, len, `LaunchResult.log`).
    """

    def __init__(self, on_message: Optional[Callable[[str], None]] = None):
        super().__init__()
        self.on_message = on_message


def _log(log: list, message: str) -> None:
    log.append(message)
    print(f"[gw1_launch] {message}")
    on_message = getattr(log, "on_message", None)
    if on_message is not None:
        on_message(message)


def _resolve_gmod_launch_decision(profile: GameProfile, gmod_injection_enabled: bool, log: list) -> bool:
    """RELAY 091: decides whether gMod injection should actually be attempted
    this launch. Used to be a hard gate that failed the whole launch (even
    Py4GW) if gmod_dll_path was unresolved -- gMod is opt-in/auxiliary,
    unlike Py4GW (the equivalent check just above this call site, deliberately
    left as a hard fail, unchanged), so a missing gMod path shouldn't block
    the client from launching at all.

    Pulled out as its own function specifically so it's unit-testable without
    mocking the surrounding Win32 launch pipeline (CreateProcessW etc.) --
    this repo had no test coverage for gw1_launch.py at all before this,
    verified via a real search, not assumed.

    If the saved path is missing/stale, re-runs mod_root.find_dll_under_mod_root
    once before giving up -- auto-detect (RELAY 083) only ever runs at
    profile creation/import time, so a profile made before the gMod DLL
    existed on disk (or whose auto-detect found 0/2+ matches back then) would
    otherwise stay permanently unresolved. If that resolves it, mutates
    profile.gmod_dll_path in place -- session-only self-heal (helps a same-
    session retry reuse the same in-memory GameProfile, since gw1_launch.py
    has no accounts_store/disk-persistence responsibility of its own and
    bridge.py's _run_launch doesn't save profiles after a launch attempt);
    deliberately NOT written to accounts.json here, since that would need new
    plumbing (LaunchResult would need a new field, bridge.py would need to
    act on it) for a fix whose whole point is "gMod is auxiliary, keep this
    minimal." Explicit decision, not an oversight -- if this needs to survive
    an app restart later, that's a separate, bigger follow-up.
    """
    if not (profile.gmod_enabled and gmod_injection_enabled):
        return False
    if profile.gmod_dll_path and os.path.exists(profile.gmod_dll_path):
        return True

    redetected = mod_root.find_dll_under_mod_root("gMod.dll")
    if redetected:
        profile.gmod_dll_path = redetected
        _log(log, f"gmod_dll_path was unresolved; auto-detected: {redetected}")
        return True

    _log(log, "gMod path not set or not found -- launching without gMod injection")
    return False


def _get_process_module_base(process_handle: int) -> Optional[int]:
    pbi = PROCESS_BASIC_INFORMATION()
    return_length = ctypes.c_ulong(0)

    if ntdll.NtQueryInformationProcess(
        process_handle, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), ctypes.byref(return_length)
    ) != 0:
        return None

    buffer = ctypes.create_string_buffer(ctypes.sizeof(PEB))
    bytes_read = ctypes.c_size_t()
    if not kernel32.ReadProcessMemory(
        process_handle, pbi.PebBaseAddress, buffer, ctypes.sizeof(PEB), ctypes.byref(bytes_read)
    ):
        return None

    peb = PEB.from_buffer(buffer)
    return peb.ImageBaseAddress


def _apply_multiclient_patch(pid: int, log: list) -> bool:
    process_handle = kernel32.OpenProcess(
        PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION, False, pid
    )
    if not process_handle:
        _log(log, f"Multiclient patch - could not open process {pid}: {ctypes.GetLastError()}")
        return False

    try:
        module_base = _get_process_module_base(process_handle)
        if module_base is None:
            _log(log, "Multiclient patch - failed to get module base")
            return False

        gwdata = ctypes.create_string_buffer(_GW_MODULE_SCAN_SIZE)
        bytes_read = ctypes.c_size_t()
        if not kernel32.ReadProcessMemory(
            process_handle, module_base, gwdata, _GW_MODULE_SCAN_SIZE, ctypes.byref(bytes_read)
        ):
            _log(log, f"Multiclient patch - failed to read process memory: {ctypes.GetLastError()}")
            return False

        idx = gwdata.raw.find(_MULTICLIENT_SIGNATURE)
        if idx == -1:
            _log(log, "Multiclient patch - failed to find signature")
            return False

        patch_address = module_base + idx - _MULTICLIENT_PATCH_OFFSET
        bytes_written = ctypes.c_size_t()
        if not kernel32.WriteProcessMemory(
            process_handle, patch_address, _MULTICLIENT_PATCH_PAYLOAD, len(_MULTICLIENT_PATCH_PAYLOAD),
            ctypes.byref(bytes_written)
        ):
            _log(log, f"Multiclient patch - failed to write process memory: {ctypes.GetLastError()}")
            return False

        _log(log, f"Multiclient patch - patched at address {hex(patch_address)}")
        return True
    finally:
        kernel32.CloseHandle(process_handle)


def _write_autoexec_script(script_path: str, log: list) -> None:
    """RELAY 057: writes `script_path` into Py4GW.ini's [settings]
    autoexec_script key, immediately before injection -- the same key
    Py4GW_Reforged_Native's RunAutoexecOnce() reads once per session,
    after the settings document binds (confirmed directly against
    Py4GW_Reforged_Native/src/Py4GW.cpp). Mirrors the old standalone
    Py4GW_Launcher.py's own IniHandler.write_key exactly (plain
    configparser read-modify-write, preserving every other section/key)
    -- NOT the native-backed Settings/PySettings class, which isn't
    importable from this process (confirmed directly: it only exists
    inside an injected Gw.exe, this launcher runs before injection, as
    its own separate process). Deliberately its own small function, not
    a general ini-write utility -- this is the only real caller.

    `Py4GW.ini` is root-scoped (RELAY 053's own investigation confirmed
    this directly against upstream's IniManager migration) -- one shared
    file for the whole mod checkout, not per-account. A concurrent/paced
    multibox launch with different scripts per account can race on this
    shared key (confirmed: the old launcher had the same latent gap) --
    accepted, per Apo's own call (2026-07-17 Discord): "not a real
    problem in practice... up to you if you want to improve on it." The
    mixed-script warning (see bridge.py) is the mitigation, not a fix.

    Best-effort: a write failure here (e.g. the mod repo isn't actually
    checked out, or Py4GW.ini doesn't exist yet) must not block the
    actual GW1 launch, which doesn't depend on this succeeding.
    """
    ini_path = _mod_root() / "Py4GW.ini"
    try:
        config = configparser.ConfigParser()
        if ini_path.exists():
            config.read(ini_path)
        if not config.has_section("settings"):
            config.add_section("settings")
        config.set("settings", "autoexec_script", script_path)
        with open(ini_path, "w") as f:
            config.write(f)
        _log(log, f"Wrote autoexec_script to {ini_path}")
    except OSError as e:
        _log(log, f"Could not write autoexec_script to Py4GW.ini (non-fatal): {e}")


def _write_account_anchor(account_anchor: str, log: list) -> None:
    """RELAY 094: writes `account_anchor` into Py4GW.ini's [settings]
    account_anchor key, mirroring _write_autoexec_script() exactly (same
    plain configparser read-modify-write, same best-effort/non-fatal
    framing, same root-scoped/shared-file limitation -- moot here in
    practice, per Apo's own confirmation a user can only have one
    Steam-linked account, so there's nothing to race against).

    Deliberately a distinct key from `email` -- Steam-linked accounts have
    no email Py4GW can read from memory at all (Apo confirmed directly),
    so this isn't a fallback value for that field, it's a different concept
    entirely: an opaque anchor Py4GW_Reforged_Native's
    System::UpdateAccountAnchor() reads to resolve the per-account settings
    folder when the memory-based read can't run.
    """
    ini_path = _mod_root() / "Py4GW.ini"
    try:
        config = configparser.ConfigParser()
        if ini_path.exists():
            config.read(ini_path)
        if not config.has_section("settings"):
            config.add_section("settings")
        config.set("settings", "account_anchor", account_anchor)
        with open(ini_path, "w") as f:
            config.write(f)
        _log(log, f"Wrote account_anchor to {ini_path}")
    except OSError as e:
        _log(log, f"Could not write account_anchor to Py4GW.ini (non-fatal): {e}")


def _inject_dll(pid: int, dll_path: str, log: list) -> bool:
    if not dll_path or not os.path.exists(dll_path):
        _log(log, f"Inject DLL - invalid DLL path: {dll_path!r}")
        return False

    _log(log, f"Inject DLL - starting injection of {dll_path} into PID {pid}")
    process_handle = None
    allocated_memory = None
    thread_handle = None

    try:
        process_handle = kernel32.OpenProcess(PROCESS_INJECTION_ACCESS, False, pid)
        if not process_handle:
            _log(log, f"Inject DLL - failed to open process: {ctypes.get_last_error()}")
            return False

        process_exit_code = ctypes.c_ulong(0)
        if (
            not kernel32.GetExitCodeProcess(process_handle, ctypes.byref(process_exit_code))
            or process_exit_code.value != STILL_ACTIVE
        ):
            _log(log, f"Inject DLL - process {pid} is not STILL_ACTIVE (exit code {process_exit_code.value}); aborting")
            return False

        loadlib_addr = kernel32.GetProcAddress(kernel32._handle, b"LoadLibraryA")
        if not loadlib_addr:
            _log(log, "Inject DLL - failed to get LoadLibraryA address")
            return False

        dll_path_bytes = dll_path.encode("ascii") + b"\0"
        path_size = len(dll_path_bytes)

        allocated_memory = kernel32.VirtualAllocEx(process_handle, 0, path_size, VIRTUAL_MEM, PAGE_READWRITE)
        if not allocated_memory:
            _log(log, f"Inject DLL - failed to allocate memory in target process: {ctypes.GetLastError()}")
            return False

        written = ctypes.c_size_t(0)
        if not kernel32.WriteProcessMemory(
            process_handle, allocated_memory, dll_path_bytes, path_size, ctypes.byref(written)
        ) or written.value != path_size:
            _log(log, "Inject DLL - failed to write DLL path to target process")
            return False

        thread_handle = kernel32.CreateRemoteThread(
            process_handle, None, 0, loadlib_addr, allocated_memory, 0, None
        )
        if not thread_handle:
            _log(log, "Inject DLL - failed to create remote thread")
            return False

        kernel32.WaitForSingleObject(thread_handle, 5000)

        exit_code = ctypes.c_ulong(0)
        if kernel32.GetExitCodeThread(thread_handle, ctypes.byref(exit_code)):
            _log(log, f"Inject DLL - injection thread exit code: {exit_code.value}")
            return exit_code.value != 0
        return False
    finally:
        if thread_handle:
            kernel32.CloseHandle(thread_handle)
        if allocated_memory and process_handle:
            kernel32.VirtualFreeEx(process_handle, allocated_memory, 0, MEM_RELEASE)
        if process_handle:
            kernel32.CloseHandle(process_handle)


def _wait_for_window_or_exit(
    pid: int,
    log: list,
    absolute_ceiling: float = ABSOLUTE_CEILING_DEFAULT,
    hang_fail_threshold: float = HANG_FAIL_THRESHOLD_DEFAULT,
) -> str:
    """Poll `pid` for whichever happens first: a visible, *responsive*
    `GW_MAIN_WINDOW_CLASS` window while still alive (the normal case --
    return "window"), or the process exiting before that window appears
    (the updater/relaunch handoff case -- return "exited").

    Class-filtered, not "any window for this PID" -- see
    `GW_MAIN_WINDOW_CLASS`'s own comment. The splash/patch dialog
    (`ArenaNet_Dialog_Class`) staying up for however long a real content
    update takes is exactly why this matters: this function simply doesn't
    count it as a match at all, rather than accepting it early and reporting
    "window" before the game is actually ready. A slow patch just reads as
    "still polling, nothing found yet" here -- `absolute_ceiling` (not
    `hang_fail_threshold`) is what actually bounds that wait now.

    Still stall-based on top of that class filter, not elapsed-time-based,
    for the main window itself once it exists: a `GW_MAIN_WINDOW_CLASS`
    window that reports hung (``IsHungAppWindow``) is treated as "still
    legitimately busy" -- e.g. a large in-place data redownload after the
    real window already appeared (see this module's own docstring for that
    variant) -- and polling continues. Only two things actually fail this
    wait: (a) the process exits with no matching window ever appearing, or
    (b) a `GW_MAIN_WINDOW_CLASS` window stays hung for `hang_fail_threshold`
    seconds straight, treated as an actual freeze/crash rather than a slow
    update. `absolute_ceiling` is a last-resort safety valve for the case
    where neither of those clean signals ever fires, not a tuned duration --
    see its docstring.

    This also has to be a single combined poll, not a sequential "wait for exit,
    then wait for a window": sequencing them means the normal (no update pending)
    case always burns the full wait before ever checking for a window, even though
    the window typically appears within a few seconds.
    """
    _log(
        log,
        f"Waiting for a window or process exit on PID {pid} (stall-based; "
        f"hang_fail_threshold={hang_fail_threshold}s, absolute_ceiling={absolute_ceiling}s)",
    )
    start_time = time.time()
    hang_started_at: Optional[float] = None
    found_windows = []

    def enum_windows_callback(hwnd, _):
        if _is_gw_main_window(hwnd, pid):
            found_windows.append(hwnd)
        return True

    while time.time() - start_time < absolute_ceiling:
        try:
            if psutil.Process(pid).status() != psutil.STATUS_RUNNING:
                _log(log, f"PID {pid} is no longer running")
                return "exited"
        except psutil.NoSuchProcess:
            _log(log, f"PID {pid} no longer exists")
            return "exited"

        found_windows.clear()
        win32gui.EnumWindows(enum_windows_callback, None)
        if found_windows:
            hwnd = found_windows[0]
            if user32.IsHungAppWindow(hwnd):
                if hang_started_at is None:
                    hang_started_at = time.time()
                    _log(log, f"Window found for PID {pid} but reports hung -- may be a legitimate large update, watching")
                elif time.time() - hang_started_at >= hang_fail_threshold:
                    _log(log, f"Window for PID {pid} has been hung for {hang_fail_threshold}s+; treating as actually stuck")
                    return "hung"
            else:
                if hang_started_at is not None:
                    _log(log, f"Window for PID {pid} recovered from hung state")
                _log(log, f"Found {len(found_windows)} window(s) for PID {pid}, responsive")
                return "window"

        time.sleep(0.25)

    _log(log, f"Hit the absolute ceiling ({absolute_ceiling}s) waiting for PID {pid} -- last-resort safety valve, not expected in normal operation")
    return "timeout"


def _set_gw_window_title(pid: int, title: str, log: list) -> None:
    """Renames `pid`'s GW window titlebar/taskbar entry to `title` via
    win32gui.SetWindowText, following the pattern GWxLauncher's own
    WindowTitleService.cs already validates (SetWindowText via user32 -- no
    character-limit issue in practice).

    GW1 is known to transition from an initial splash window to the real
    main window shortly after launch -- mirrors WindowTitleService.cs's own
    750ms splash-recheck: re-scans ~1s after the first SetWindowText call and
    retitles the real window too if a different hwnd now owns `pid`.

    Purely cosmetic (a titlebar/taskbar label) and best-effort like
    `_apply_gw1_registry_fix`: wrapped in a blanket try/except so a failure
    here can never raise, block, or fail the launch.
    """
    def _find_first_visible_hwnd() -> Optional[int]:
        found = []

        def enum_windows_callback(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd):
                    _, window_pid = win32process.GetWindowThreadProcessId(hwnd)
                    if window_pid == pid:
                        found.append(hwnd)
            except pywintypes.error:
                # A window can be destroyed mid-enumeration; skip it rather than
                # letting one bad handle crash the whole enumeration (see
                # _is_gw_main_window/_wait_for_window_or_exit above).
                pass
            return True

        win32gui.EnumWindows(enum_windows_callback, None)
        return found[0] if found else None

    try:
        _log(log, f"Window title - attempting to set to {title!r} for PID {pid}")

        hwnd = _find_first_visible_hwnd()
        if hwnd is None:
            _log(log, f"Window title - no visible window found for PID {pid}; skipping (cosmetic, not a launch failure)")
            return

        win32gui.SetWindowText(hwnd, title)
        _log(log, f"Window title - set to {title!r}")

        time.sleep(1.0)
        second_hwnd = _find_first_visible_hwnd()
        if second_hwnd is not None and second_hwnd != hwnd:
            win32gui.SetWindowText(second_hwnd, title)
            _log(log, "Window title - splash window transitioned to the real main window; re-applied there too")
    except Exception as e:
        _log(log, f"Window title - failed to set (cosmetic, continuing): {e}")


def _find_replacement_process(exe_path: str, exclude_pid: int, launched_after: float, log: list, timeout: float = 15.0) -> Optional[int]:
    """Poll for a new process running `exe_path` that started after `launched_after`.

    Used after the first (updater-stage) process exits, to locate the real, final
    Gw.exe it hands off to. Matches by resolved executable path plus a start-time
    floor (with a small buffer for clock granularity), same idea as GWxLauncher's
    SteamProcessAttachService.TryAttachToSteamProcess, just triggered by "the process
    we launched exited" instead of "Steam spawned something."
    """
    target_path = os.path.normcase(os.path.abspath(exe_path))
    start_time = time.time()

    _log(log, f"Scanning for the follow-up process for {exe_path!r} (excluding PID {exclude_pid})")
    while time.time() - start_time < timeout:
        for proc in psutil.process_iter(["pid", "exe", "create_time"]):
            if proc.info["pid"] == exclude_pid:
                continue
            try:
                proc_exe = proc.info["exe"]
                if not proc_exe or os.path.normcase(os.path.abspath(proc_exe)) != target_path:
                    continue
                if proc.info["create_time"] < launched_after - 2.0:
                    continue
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

            _log(log, f"Found follow-up process PID {proc.info['pid']}")
            return proc.info["pid"]

        time.sleep(0.5)

    _log(log, f"Timed out waiting for a follow-up process for {exe_path!r}")
    return None


def _attach_to_steam_process(exe_path: str, launched_after: float, log: list, timeout: float = 5.0) -> Optional[int]:
    """RELAY 094: Steam owns process creation once GW1 is launched via
    `STEAM_GW1_URI` -- there is no suspended process handle to patch, by
    design, not as a workaround. Ported from GWxLauncher's
    SteamProcessAttachService.TryAttachToSteamProcess (confirmed directly
    against Services/SteamProcessAttachService.cs): poll by process *name*
    ("Gw"/"GW", since .NET's GetProcessesByName strips the extension) with a
    2-second buffer against `launched_after` for clock skew, same as that
    reference and the same buffer `_find_replacement_process` above already
    uses for the same reason.

    Adds one thing the C# reference doesn't have: once a name match is
    found, validates its *resolved* exe path against `exe_path` before
    accepting it. Name-only matching is fine for GWxLauncher's
    single-account-type case, but this is a multibox tool where more than
    one Gw.exe copy across different accounts/install folders is the normal
    case, so precision matters more here -- an empty/unresolvable `exe_path`
    (AccessDenied reading another user's process, or a genuinely empty
    profile.executable_path) skips the path check rather than rejecting the
    match outright, since name-plus-recency is still meaningfully selective
    on its own.
    """
    target_path = os.path.normcase(os.path.abspath(exe_path)) if exe_path else None
    start_time = time.time()

    _log(log, f"Waiting for Steam to spawn Gw.exe (up to {timeout}s)")
    while time.time() - start_time < timeout:
        for proc in psutil.process_iter(["pid", "name", "exe", "create_time"]):
            name = (proc.info["name"] or "").lower()
            if name not in ("gw.exe", "gw"):
                continue
            try:
                if proc.info["create_time"] < launched_after - 2.0:
                    continue
                proc_exe = proc.info["exe"]
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

            if target_path and proc_exe and os.path.normcase(os.path.abspath(proc_exe)) != target_path:
                continue

            _log(log, f"Found Steam-spawned process PID {proc.info['pid']}")
            return proc.info["pid"]

        time.sleep(0.2)

    _log(log, f"Timed out waiting for Steam to spawn a matching Gw.exe process (after {timeout}s)")
    return None


def _apply_gw1_registry_fix(profile: GameProfile, log: list) -> None:
    """Writes profile.executable_path into both Path and Src under
    HKEY_CURRENT_USER\\Software\\ArenaNet\\Guild Wars before every launch --
    ported from GWxLauncher's ApplyGw1RegistryFix (UI/Controllers/
    ProfileLaunchController.cs). GW1 reads this key at startup; a stale or
    missing entry (e.g. left over from a different install, or another
    profile's path) is a real, confirmed candidate for the extra splash
    screen seen testing two profiles side by side -- one install's registry
    entry pointing at the wrong (or no) executable.

    Best-effort only, same as the C# original: HKCU normally doesn't need
    elevation, but this must never block a launch over a registry write
    failing (a locked-down machine, a weird permissions setup, etc.).
    """
    if not profile.executable_path:
        return
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, r"Software\ArenaNet\Guild Wars", 0, winreg.KEY_READ | winreg.KEY_WRITE
        ) as key:
            def _current(name: str) -> Optional[str]:
                try:
                    value, _ = winreg.QueryValueEx(key, name)
                    return value
                except FileNotFoundError:
                    return None

            if _current("Path") != profile.executable_path or _current("Src") != profile.executable_path:
                winreg.SetValueEx(key, "Path", 0, winreg.REG_SZ, profile.executable_path)
                winreg.SetValueEx(key, "Src", 0, winreg.REG_SZ, profile.executable_path)
                _log(log, "GW1 registry fix applied (Path/Src updated)")
    except OSError as e:
        _log(log, f"GW1 registry fix failed (best-effort, continuing): {e}")


def _prepare_per_profile_gmod_folder(profile: GameProfile) -> str:
    """Builds/refreshes `profile`'s per-profile gMod folder and returns the path
    to the gMod DLL that should actually be injected -- never
    `profile.gmod_dll_path` directly.

    gMod resolves modlist.txt relative to wherever its *injected* DLL module
    actually lives, not wherever the canonical DLL sits on disk -- confirmed
    from gMod's own source and GWxLauncher's tested PreparePerProfileGModFolder.
    So each profile gets its own folder (RELAY 066: `<mod repo root>\\Settings\\
    Py4GW_Reforged_Launcher\\accounts\\<profile.id>\\` -- moved off %AppData%
    together with accounts.json/launcher_settings.json, same "everything
    stays inside the repo" requirement) containing:

    - A per-launch DLL named `gMod_<pid>_<ns>.dll` -- hardlinked to
      profile.gmod_dll_path when possible (os.link), otherwise copied
      (shutil.copy2 fallback for cross-volume cases). The filename is unique
      per launch (not the fixed name "gMod.dll") to sidestep a Windows-only
      lock interaction: every profile's gmod_dll_path auto-defaults to the
      *same* source file (`<mod_root>/apps/launcher/gmod/gMod.dll` -- see
      mod_root.find_dll_under_mod_root), so once account #1 launches and
      GW.exe #1 has that file loaded as an executable, the underlying NTFS
      inode is opened without FILE_SHARE_WRITE. Re-hardlinking the source
      then fails with ACCESS_DENIED (CreateHardLinkW needs
      FILE_WRITE_ATTRIBUTES on the source to bump its link count), and even
      the shutil.copy2 fallback can trip: unlink() of the previous
      per-profile "gMod.dll" marks it delete-pending while the loaded inode
      is still referenced, and open(dst, 'wb') at that same path returns
      ACCESS_DENIED until every handle closes. A fresh unique filename each
      launch avoids both problems -- the injector uses LoadLibraryA on the
      full path so the filename doesn't matter, and gMod only cares about
      its DLL's *folder* for modlist.txt lookup.
    - modlist.txt: one absolute path per line, from profile.gmod_plugin_paths.
      Entries that don't currently exist on disk are pruned from this file but
      never from profile.gmod_plugin_paths itself -- a temporarily missing
      path (an unplugged USB drive, say) shouldn't permanently drop a
      configured mod, just skip it for this one launch.

    Best-effort deletes any stale `gMod_*.dll` siblings from prior launches,
    plus any pre-fix legacy `gMod.dll` at the folder root -- expected to
    succeed for exited processes' files, and to silently fail (leaving the
    file for a later pass) while a previous launch is still running with its
    DLL loaded.

    Raises on any failure that actually blocks producing a usable DLL for
    this launch (folder creation, or both the hardlink and the copy fallback
    failing) rather than swallowing it -- the caller aborts the launch on
    this, same as any other injection-prep failure in this pipeline.
    """
    folder = mod_root.resolve_mod_repo_path() / "Settings" / "Py4GW_Reforged_Launcher" / "accounts" / profile.id
    folder.mkdir(parents=True, exist_ok=True)

    dll_dest = folder / f"gMod_{os.getpid()}_{time.time_ns()}.dll"
    try:
        os.link(profile.gmod_dll_path, dll_dest)
    except OSError:
        shutil.copy2(profile.gmod_dll_path, dll_dest)

    for stale in list(folder.glob("gMod_*.dll")) + [folder / "gMod.dll"]:
        if stale == dll_dest or not stale.exists():
            continue
        try:
            stale.unlink()
        except OSError:
            pass

    modlist_path = folder / "modlist.txt"
    existing_paths = [p for p in profile.gmod_plugin_paths if os.path.exists(p)]
    modlist_path.write_text("\n".join(existing_paths), encoding="utf-8")

    return str(dll_dest)


def _build_auto_login_args(profile: GameProfile, log: list) -> str:
    """Builds the -email/-password/-character command-line suffix for GW1
    auto-login, ported from GWxLauncher's Gw1InjectionService auto-login arg
    builder. Returns "" (no auto-login args at all) unless auto_login_enabled
    and both email and password_protected are actually configured -- matching
    the C# original, which never emits -character on its own, only alongside
    a real email+password.

    -character is always included once auto-login is actually being used
    (the real name if auto-select is on and a name is stored, otherwise a
    literal space placeholder) -- per GWxLauncher's own comment, GW.exe is
    more reliable with -character always present, even as a placeholder,
    than omitted entirely.

    Decryption failures are caught and logged, falling back to a normal
    manual-login launch (returns "") rather than failing the whole launch
    over a password that can't be decrypted (e.g. a DPAPI blob from a
    different Windows user or machine).
    """
    if not (profile.auto_login_enabled and profile.email and profile.password_protected):
        return ""

    try:
        password = unprotect_password(profile.password_protected)
    except Exception as e:
        _log(log, f"Auto-login: stored password could not be decrypted, falling back to manual login: {e}")
        return ""

    if not password:
        _log(log, "Auto-login: decrypted password was empty, falling back to manual login")
        return ""

    args = f' -email "{profile.email}" -password "{password}"'
    if profile.auto_select_character_enabled and profile.character_name:
        args += f' -character "{profile.character_name}"'
    else:
        args += ' -character " "'
    _log(log, "Auto-login: -email/-password/-character arguments added")
    return args


def _redact_command_line_for_log(command_line: str) -> str:
    """Masks the -password value before it ever reaches a log line.
    LaunchResult.log entries get printed to stdout, forwarded to on_log, and
    (see launcher.py's own persistence of the full per-launch log) written
    to an on-disk log file -- none of those are somewhere a real plaintext
    password should end up, even though the real, unredacted command_line
    still gets used for CreateProcessW itself. This is the only place the
    real command_line is ever put in front of _log().
    """
    return re.sub(r'(-password\s+)"[^"]*"', r'\1"***"', command_line)


def _launch_gw1_via_steam(
    profile: GameProfile,
    *,
    absolute_ceiling: float,
    hang_fail_threshold: float,
    post_window_settle_delay: float,
    multiclient_enabled: bool,
    py4gw_injection_enabled: bool,
    gmod_injection_enabled: bool,
    steam_attach_timeout: float,
    window_title_rename_enabled: bool,
    log: list,
) -> LaunchResult:
    """RELAY 094: Steam-login launch/attach path, used instead of the direct
    `CreateProcessW` pipeline above whenever `profile.use_steam_login` is
    set. Steam-linked accounts have no email Py4GW can read from memory and
    no ArenaNet credentials this launcher can auto-fill, so this path is a
    genuinely different shape, not a variant of the direct one:

    1. Launch via the `STEAM_GW1_URI` (`os.startfile`, the Python equivalent
       of GWxLauncher's `Process.Start(UseShellExecute=true)` on the same
       URI) -- Steam owns process creation from this point on.
    2. Discover the real process via `_attach_to_steam_process` (polls by
       name, not exit-then-match -- there's no PID to wait on).
    3. Multiclient patch and gMod injection become best-effort against an
       already-running process. Verified directly against this file's own
       `_apply_multiclient_patch` and `_inject_dll` before assuming a new
       patch function was needed (RELAY 094's own entry text guessed one
       would be): neither one actually depends on the target process being
       suspended (both just `OpenProcess` by PID and read/write/inject),
       and this module's own docstring already documents `_apply_multiclient_patch`
       being reused best-effort against the update-hop replacement process
       for the exact same reason -- established precedent in this codebase,
       not a new pattern. Reused as-is; no new function.
    4. Py4GW injection stays conceptually the same as the direct path (wait
       for window, settle, inject) but keys off the discovered/attached PID.
    5. `_apply_gw1_registry_fix` still runs first -- GW1 reads that registry
       key at startup regardless of how the process was created, so it's
       equally relevant here.

    Elevation/UAC is NOT handled here -- flagged, not solved, per this
    entry's own instruction. GWxLauncher's own Steam path has zero
    elevation/admin handling either (confirmed directly against
    `SteamLaunchService.cs`/`Gw1LaunchOrchestrator.cs`), so there's no
    reference implementation to port. Whatever a protected default Steam
    install actually needs here is unknown until tested for real.

    `profile.executable_path` is deliberately NOT passed to
    `_attach_to_steam_process` here -- found live: a Steam profile that had
    ever been pointed at `steam.exe` (the old pre-toggle shortcut, or just
    an editable field a user can drift back into out of habit) permanently
    fails to attach, since the real discovered `Gw.exe`'s path can never
    equal that. Apo's own confirmation that a user can only have one
    Steam-linked account (see this repo's RELAY 094 notes) means the
    multibox-precision reason that check exists for the direct-launch case
    doesn't apply here -- name-plus-recency is already unambiguous for a
    Steam-owned launch, so there's nothing this validation actually buys on
    this path, only a way for a stale field to silently break it.

    Uses `_wait_for_window_or_exit` (`absolute_ceiling`/`hang_fail_threshold`),
    not a flat `window_wait_timeout` -- found live, same failure shape as
    the attach-timeout bug above: a genuine content update after a Steam
    launch can take minutes, and this now specifically waits for
    `GW_MAIN_WINDOW_CLASS` (see that constant's own comment), not just any
    window, so the splash/patch dialog staying up doesn't get mistaken for
    "ready." Chris's own point, and correct: this is the same shape of
    problem the direct-launch path already handles for exactly this reason
    -- unified onto the same function rather than re-solving it here.
    """
    _apply_gw1_registry_fix(profile, log)

    launch_timestamp = time.time()
    _log(log, f"Launching via Steam: {STEAM_GW1_URI}")
    try:
        os.startfile(STEAM_GW1_URI)
    except OSError as e:
        return LaunchResult(False, None, f"Steam URI launch failed: {e}", log)

    pid = _attach_to_steam_process("", launch_timestamp, log, timeout=steam_attach_timeout)
    if pid is None:
        return LaunchResult(
            False, None, "Steam launch accepted, but no matching Gw.exe process was found", log
        )

    if multiclient_enabled:
        if not _apply_multiclient_patch(pid, log):
            _log(log, "Multiclient patch failed (Steam best-effort -- timing window missed / access denied / incompatible state, continuing)")
    else:
        _log(log, "Multiclient patch disabled (App Settings) -- skipping")

    will_inject_gmod = _resolve_gmod_launch_decision(profile, gmod_injection_enabled, log)
    if will_inject_gmod:
        try:
            per_profile_gmod_dll = _prepare_per_profile_gmod_folder(profile)
        except Exception as e:
            _log(log, f"gMod per-profile folder setup failed (Steam best-effort, continuing): {e}")
        else:
            if _inject_dll(pid, per_profile_gmod_dll, log):
                _log(log, "gMod DLL injection reported success")
            else:
                _log(log, "gMod DLL injection failed (Steam best-effort -- injection window likely missed, continuing)")
    elif profile.gmod_enabled and gmod_injection_enabled:
        pass  # RELAY 091: already logged the specific unresolved-path reason above.
    elif profile.gmod_enabled and not gmod_injection_enabled:
        _log(log, "gMod injection globally disabled (App Settings) -- launching without it")
    else:
        _log(log, "gMod injection disabled for this profile -- launching without it")

    outcome = "exited"
    for attempt in range(MAX_PROCESS_RESPAWN_ATTEMPTS + 1):
        outcome = _wait_for_window_or_exit(pid, log, absolute_ceiling=absolute_ceiling, hang_fail_threshold=hang_fail_threshold)
        if outcome != "exited" or attempt == MAX_PROCESS_RESPAWN_ATTEMPTS:
            break
        _log(
            log,
            f"Process exited (possible patch-cycle restart, attempt {attempt + 1}/{MAX_PROCESS_RESPAWN_ATTEMPTS}) "
            "-- looking for a follow-up Steam-spawned process",
        )
        new_pid = _attach_to_steam_process("", time.time(), log, timeout=steam_attach_timeout)
        if new_pid is None:
            break
        pid = new_pid
        if multiclient_enabled:
            if not _apply_multiclient_patch(pid, log):
                _log(log, "Multiclient patch on the follow-up process failed (best-effort, continuing)")
        else:
            _log(log, "Multiclient patch disabled (App Settings) -- skipping")

    if outcome == "exited":
        return LaunchResult(False, pid, "Gw.exe kept exiting during patch/update without ever showing its main window", log)
    elif outcome == "hung":
        return LaunchResult(False, pid, f"Window stayed hung for {hang_fail_threshold}s+; treating as stuck, not a slow update", log)
    elif outcome == "timeout":
        return LaunchResult(False, pid, f"Hit the absolute ceiling ({absolute_ceiling}s) with no window, exit, or hang signal", log)
    # outcome == "window": pid's window is already confirmed, fall straight through.

    if window_title_rename_enabled:
        if profile.auto_select_character_enabled and profile.character_name:
            window_title = profile.character_name
        else:
            window_title = profile.name
        _set_gw_window_title(pid, window_title, log)
    else:
        _log(log, "Window title renaming disabled (App Settings) -- leaving the default title")

    if profile.py4gw_enabled and py4gw_injection_enabled:
        _log(log, f"Window found; waiting {post_window_settle_delay}s before injecting Py4GW")
        time.sleep(post_window_settle_delay)

        if profile.script_path:
            _write_autoexec_script(profile.script_path, log)

        if profile.use_steam_login and profile.steam_account_anchor:
            _write_account_anchor(profile.steam_account_anchor, log)

        if not _inject_dll(pid, profile.py4gw_dll_path, log):
            return LaunchResult(False, pid, "Py4GW DLL injection failed", log)

        _log(log, "Py4GW DLL injection reported success")
    elif profile.py4gw_enabled and not py4gw_injection_enabled:
        _log(log, "Py4GW injection globally disabled (App Settings) -- launching without it")
    else:
        _log(log, "Py4GW injection disabled for this profile -- launching without it")

    return LaunchResult(True, pid, None, log)


def launch_py4gw_profile(
    profile: GameProfile,
    *,
    pre_injection_config: Optional[PreInjectionConfig] = None,
    post_window_settle_delay: float = 5.0,
    absolute_ceiling: float = ABSOLUTE_CEILING_DEFAULT,
    hang_fail_threshold: float = HANG_FAIL_THRESHOLD_DEFAULT,
    replacement_scan_timeout: float = 300.0,
    multiclient_enabled: bool = True,
    py4gw_injection_enabled: bool = True,
    gmod_injection_enabled: bool = True,
    steam_attach_timeout: float = 30.0,
    window_title_rename_enabled: bool = True,
    on_log: Optional[Callable[[str], None]] = None,
) -> LaunchResult:
    """Launch `profile`'s executable, optionally auto-logging in, and inject Py4GW
    and/or gMod into it per the profile's own toggles.

    RELAY 094: if `profile.use_steam_login` is set, this dispatches entirely
    to `_launch_gw1_via_steam` instead, and skips the `executable_path`
    requirement below -- Steam owns the actual launch, and (found live)
    `executable_path` no longer has any real use on that path either (see
    `_launch_gw1_via_steam`'s own docstring for why it stopped being used
    for post-attach validation too), so requiring it here would just be an
    artificial gate with nothing behind it. `steam_attach_timeout` only
    matters on that path -- bumped from GWxLauncher's 5s parity default to
    30s after a real live test: a cold Steam launch (DRM/overlay/update
    checks before `Gw.exe` even exists as a process) can legitimately take
    longer than 5s to spawn the process at all, well before any window-wait
    logic even begins. Confirmed live: `_attach_to_steam_process` timed out
    twice at 5s while Steam was still genuinely loading the game in the
    background, and the character-select screen appeared afterward with no
    injection ever attempted, since the launcher had already given up.

    `profile.py4gw_enabled`/`profile.gmod_enabled` each gate only their own
    DLL-path validation and injection call: a profile with both off still gets
    a completely normal launch (process creation, the multiclient patch,
    resume, window-wait), just with nothing injected. Auto-login
    (`-email`/`-password`/`-character`) is applied whenever
    `profile.auto_login_enabled` and credentials are configured, regardless of
    either injection toggle -- see `_build_auto_login_args`.

    Py4GW and gMod inject at opposite points in the pipeline, because gMod
    must be loaded and hooked before the game creates its D3D9 device (very
    early), while Py4GW injects after the window appears and settles: gMod
    goes in between `_apply_multiclient_patch` and `kernel32.ResumeThread`,
    while the process is still suspended; Py4GW goes in near the end, after
    `_wait_for_window_or_exit` confirms a window and `post_window_settle_delay`
    passes. See `_prepare_per_profile_gmod_folder` for why gMod's DLL is never
    injected from `profile.gmod_dll_path` directly.

    `multiclient_enabled`, `py4gw_injection_enabled`, and `gmod_injection_enabled`
    are the global App Settings master switches (see AppState.multiclient_enabled/
    py4gw_injection_enabled/gmod_injection_enabled in launcher.py) -- all default
    True so a caller that doesn't pass them gets today's existing behavior.
    `multiclient_enabled` gates both `_apply_multiclient_patch` call sites; off,
    the patch is skipped entirely rather than attempted-and-ignored.
    `py4gw_injection_enabled`/`gmod_injection_enabled` each gate their DLL-path
    validation and injection step the same way `profile.py4gw_enabled`/
    `profile.gmod_enabled` already do -- both must be true for injection to
    actually happen, so a globally-off switch can't be defeated by a single
    profile's own toggle, and a profile with injection off isn't blocked by an
    unrelated missing DLL path when injection is already globally disabled.

    `window_title_rename_enabled` (RELAY 098, default True): global-only,
    deliberately no per-profile equivalent -- Apo's own complaint (Discord)
    was "I want this off entirely, and there's no config option for it,"
    not "off for one profile." Off skips both `_set_gw_window_title` call
    sites (here and in `_launch_gw1_via_steam`) entirely -- purely cosmetic,
    the client keeps whatever title GW1 itself set.

    `LaunchResult.pid` is whichever process ends up injected into (or, if
    `py4gw_enabled` is off, whichever process the launch ultimately resolves to) --
    if the updater/relaunch handoff (see module docstring) happens, that's the
    second, replacement process, not the one this function originally created.

    `pre_injection_config` is accepted but intentionally unused -- see
    `PreInjectionConfig`'s docstring for why.

    This function blocks for the full duration of the launch (seconds to, rarely,
    tens of minutes during a large update) -- callers driving a UI from this should
    run it on a background thread and use `on_log` to observe progress live rather
    than blocking the UI thread. `on_log` is called with each raw log line as it's
    produced (same strings that end up in `LaunchResult.log`); it's called from
    whatever thread `launch_py4gw_profile` itself runs on, so it must not touch
    anything that isn't thread-safe (e.g. no direct ImGui calls).
    """
    log: list = _ObservableLog(on_log)

    if profile.use_steam_login:
        return _launch_gw1_via_steam(
            profile,
            absolute_ceiling=absolute_ceiling,
            hang_fail_threshold=hang_fail_threshold,
            post_window_settle_delay=post_window_settle_delay,
            multiclient_enabled=multiclient_enabled,
            py4gw_injection_enabled=py4gw_injection_enabled,
            gmod_injection_enabled=gmod_injection_enabled,
            steam_attach_timeout=steam_attach_timeout,
            window_title_rename_enabled=window_title_rename_enabled,
            log=log,
        )

    if not profile.executable_path or not os.path.exists(profile.executable_path):
        return LaunchResult(False, None, f"executable_path not found: {profile.executable_path!r}", log)

    _apply_gw1_registry_fix(profile, log)

    if (
        profile.py4gw_enabled and py4gw_injection_enabled
        and (not profile.py4gw_dll_path or not os.path.exists(profile.py4gw_dll_path))
    ):
        return LaunchResult(False, None, f"py4gw_dll_path not found: {profile.py4gw_dll_path!r}", log)

    will_inject_gmod = _resolve_gmod_launch_decision(profile, gmod_injection_enabled, log)

    command_line = f'"{profile.executable_path}"'
    if profile.windowed_mode_enabled:
        command_line += " -windowed"
    command_line += _build_auto_login_args(profile, log)
    if profile.launch_arguments:
        command_line += f" {profile.launch_arguments}"

    startup_info = STARTUPINFO()
    startup_info.cb = ctypes.sizeof(startup_info)
    process_info = PROCESS_INFORMATION()

    launch_timestamp = time.time()
    _log(log, f"Launching (suspended): {_redact_command_line_for_log(command_line)}")
    success = kernel32.CreateProcessW(
        None,
        command_line,
        None,
        None,
        False,
        CREATE_SUSPENDED,
        None,
        None,
        ctypes.byref(startup_info),
        ctypes.byref(process_info),
    )
    if not success:
        return LaunchResult(False, None, f"CreateProcessW failed: {ctypes.GetLastError()}", log)

    pid = process_info.dwProcessId

    def _abort(reason: str) -> LaunchResult:
        kernel32.TerminateProcess(process_info.hProcess, 0)
        kernel32.CloseHandle(process_info.hProcess)
        kernel32.CloseHandle(process_info.hThread)
        _log(log, reason)
        return LaunchResult(False, pid, reason, log)

    if multiclient_enabled:
        if not _apply_multiclient_patch(pid, log):
            return _abort("Failed to apply multiclient patch; aborting launch")
    else:
        _log(log, "Multiclient patch disabled (App Settings) -- skipping")

    # gMod injects here, while the process is still suspended -- it must be
    # loaded and hooked before the game creates its D3D9 device, which happens
    # very early (the opposite timing from Py4GW's post-window injection
    # below). _inject_dll uses CreateRemoteThread, which is independent of the
    # primary thread's own suspended state, so this is safe against it.
    if will_inject_gmod:
        try:
            per_profile_gmod_dll = _prepare_per_profile_gmod_folder(profile)
        except Exception as e:
            return _abort(f"gMod per-profile folder setup failed: {e}")
        _log(log, f"gMod per-profile folder ready; injecting {per_profile_gmod_dll}")

        if not _inject_dll(pid, per_profile_gmod_dll, log):
            return _abort("gMod DLL injection failed")

        _log(log, "gMod DLL injection reported success")
    elif profile.gmod_enabled and gmod_injection_enabled:
        # RELAY 091: enabled at both levels, but the path never resolved even
        # after _resolve_gmod_launch_decision's auto-detect retry -- that
        # function already logged the specific reason at the point of
        # discovery, so there's nothing more useful to add here (the old
        # single else-branch message below would be misleading in this case:
        # gMod isn't "disabled", it's enabled with an unresolved path).
        pass
    elif profile.gmod_enabled and not gmod_injection_enabled:
        _log(log, "gMod injection globally disabled (App Settings) -- launching without it")
    else:
        _log(log, "gMod injection disabled for this profile -- launching without it")

    if kernel32.ResumeThread(process_info.hThread) == -1:
        return _abort(f"Failed to resume thread: {ctypes.GetLastError()}")

    _log(log, f"Process resumed (PID {pid})")
    kernel32.CloseHandle(process_info.hProcess)
    kernel32.CloseHandle(process_info.hThread)

    outcome = "exited"
    for attempt in range(MAX_PROCESS_RESPAWN_ATTEMPTS + 1):
        outcome = _wait_for_window_or_exit(pid, log, absolute_ceiling=absolute_ceiling, hang_fail_threshold=hang_fail_threshold)
        if outcome != "exited" or attempt == MAX_PROCESS_RESPAWN_ATTEMPTS:
            break
        _log(
            log,
            f"Process exited (possible patch-cycle restart, attempt {attempt + 1}/{MAX_PROCESS_RESPAWN_ATTEMPTS}) "
            "-- scanning for a follow-up process",
        )
        replacement_pid = _find_replacement_process(
            profile.executable_path, exclude_pid=pid, launched_after=launch_timestamp, log=log,
            timeout=replacement_scan_timeout,
        )
        if replacement_pid is None:
            break
        pid = replacement_pid
        if multiclient_enabled:
            if not _apply_multiclient_patch(pid, log):
                _log(log, "Multiclient patch on the follow-up process failed (best-effort, continuing)")
        else:
            _log(log, "Multiclient patch disabled (App Settings) -- skipping")

    if outcome == "exited":
        return LaunchResult(False, pid, "Gw.exe kept exiting during update without ever showing its main window", log)

    elif outcome == "hung":
        return LaunchResult(False, pid, f"Window stayed hung for {hang_fail_threshold}s+; treating as stuck, not a slow update", log)

    elif outcome == "timeout":
        return LaunchResult(False, pid, f"Hit the absolute ceiling ({absolute_ceiling}s) with no window, exit, or hang signal", log)

    # outcome == "window": pid's window is already confirmed, fall straight through.

    if window_title_rename_enabled:
        if profile.auto_select_character_enabled and profile.character_name:
            window_title = profile.character_name
        else:
            window_title = profile.name
        _set_gw_window_title(pid, window_title, log)
    else:
        _log(log, "Window title renaming disabled (App Settings) -- leaving the default title")

    if profile.py4gw_enabled and py4gw_injection_enabled:
        _log(log, f"Window found; waiting {post_window_settle_delay}s before injecting Py4GW")
        time.sleep(post_window_settle_delay)

        if profile.script_path:
            _write_autoexec_script(profile.script_path, log)

        if profile.use_steam_login and profile.steam_account_anchor:
            _write_account_anchor(profile.steam_account_anchor, log)

        if not _inject_dll(pid, profile.py4gw_dll_path, log):
            return LaunchResult(False, pid, "Py4GW DLL injection failed", log)

        _log(log, "Py4GW DLL injection reported success")
    elif profile.py4gw_enabled and not py4gw_injection_enabled:
        _log(log, "Py4GW injection globally disabled (App Settings) -- launching without it")
    else:
        _log(log, "Py4GW injection disabled for this profile -- launching without it")

    return LaunchResult(True, pid, None, log)
