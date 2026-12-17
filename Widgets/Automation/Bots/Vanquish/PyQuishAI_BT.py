from __future__ import annotations
from typing import Any
from typing import cast
from typing import NamedTuple

import importlib
import inspect
import math
import os
import time
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from typing import TypeAlias

import PyImGui
import PySystem

from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.enums import Range
from Py4GWCoreLib.enums import SharedCommandType
from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as RoutinesBT
from Py4GWCoreLib.routines_src.behaviourtrees_src.constants.lists import (
    CONSET_UPKEEPS,
    CONSUMABLE_UPKEEPS,
)
from Sources.ApoSource.ApoBottingLib import wrappers as BT


MODULE_NAME = 'PyQuishAI BT'
MODULE_ICON = 'Textures\\Module_Icons\\PyQuishAI.png'
MODULE_CATEGORY = 'Automation'
MODULE_TAGS = ['Bot', 'Vanquish', 'BehaviorTree']

INI_PATH = 'Widgets/Automation/Bots/Vanquish/PyQuishAI_BT'
INI_FILENAME = 'PyQuishAI_BT.ini'
MAP_PACKAGE = 'Sources.aC_Scripts.PyQuishAI_maps'
TEXTURE = os.path.join(
    PySystem.Console.get_projects_path(),
    'Sources',
    'ApoSource',
    'textures',
    'VQ_Helmet.png',
)

# Consumable upkeep. The core list already separates the conset trio from the
# plain pcons, so the same split the Reputation Farmer uses is reused here
# rather than hard-coding model IDs a second time.
PCON_UPKEEPS: tuple[int, ...] = tuple(
    int(model_id) for model_id in CONSUMABLE_UPKEEPS if int(model_id) not in CONSET_UPKEEPS
)

CONSET_MODEL_IDS: tuple[int, ...] = tuple(int(model_id) for model_id in CONSET_UPKEEPS)


def _display_name(model_id: int) -> str:
    """Human label for a consumable model.

    The enum member name is the single owner of a readable identifier here.
    `CONSUMABLE_UPKEEP_PRESETS` is keyed by preset slug rather than model ID, so
    it cannot answer a reverse lookup without rebuilding an index the core
    already declines to expose.
    """
    for member in ModelID:
        if int(member.value) == int(model_id):
            return member.name.replace('_', ' ').replace(' Of ', ' of ')
    return f'Model {model_id}'


# Selection state, populated by `_load_settings`. Defaults mirror the previous
# all-on behaviour so an existing INI keeps working unchanged.
_selected_conset: set[int] = set(CONSET_MODEL_IDS)
_selected_pcons: set[int] = set(PCON_UPKEEPS)

# Models whose upkeep is a party-morale rule rather than an effect upkeep: the
# service drinks them on a morale threshold, so they are worth flagging in the
# UI instead of presenting every row as interchangeable.
PARTY_MORALE_MODEL_IDS: frozenset[int] = frozenset(
    {
        int(ModelID.Honeycomb.value),
    }
)

# Storage restock targets pulled into bags before each run. `allow_missing` is
# on at the tree level, so an item the player simply does not own is skipped
# instead of failing the run.
CONSUMABLE_RESTOCK_QUANTITY = 10
SCROLL_OF_RESURRECTION_RESTOCK_QUANTITY = 25
RESTOCK_SETTLE_MS = 750
REMOTE_RESTOCK_TIMEOUT_MS = 15_000
CONSUMABLE_RESTOCK_ITEMS: tuple[tuple[int, int], ...] = tuple(
    (int(model_id), CONSUMABLE_RESTOCK_QUANTITY) for model_id in CONSUMABLE_UPKEEPS
) + (
    (int(ModelID.Scroll_Of_Resurrection.value), SCROLL_OF_RESURRECTION_RESTOCK_QUANTITY),
)

# Party forming budget: how long each account gets to answer the summon and the
# invite before the step moves on.
REMOTE_PARTY_TIMEOUT_MS = 15_000
# Vanquish staging: Embark Beach is where the vanquish signposts live. In an
# outpost the followers do not walk after the leader, so the dialog fan-out is
# what moves them. Travel itself stays local: a formed party travels with its
# leader.
EMBARK_BEACH_MAP_ID = 857

# Automatic ZQuest: how long the resolver waits for the active quest to name a map, and
# how often it re-reads the quest text while it waits.
ZQUEST_QUEST_RESOLVE_TIMEOUT_MS = 20_000
ZQUEST_QUEST_TEXT_POLL_MS = 500
GREAT_TEMPLE_MAP_ID = 248
# Anchor for the vanquish signpost in Embark Beach. It ranks the named signposts
# and doubles as the fallback point when the name cannot be resolved.
VANQUISH_SIGNPOST: tuple[float, float] = (-428.0, -3439.0)
# Embark Beach holds several signposts, so the target is resolved by name and
# then narrowed to the one nearest the player instead of using a fixed spot.
ZQUEST_SIGNPOST_NAME = 'vanquish'
# The quest reward NPC in the Great Temple of Balthazar is "Zehnchu [Zaishen
# Challenge]". Its agent id changes between maps and sessions and it stands among
# other NPCs, so it is resolved by that unique name; the coordinate is kept only
# as the fallback point for the point-based node.
ZQUEST_REWARD_NPC: tuple[float, float] = (-5019.0, -5496.0)
ZQUEST_REWARD_NPC_NAME = 'zehnchu'
# 0-based button pressed on the signpost dialog; the vanquish selector may need
# another entry once the real list is known.
ZQUEST_DIALOG_BUTTON = 0
# Acknowledgement budget for the shared-message commands; a healthy client
# answers in well under a second.
ZQUEST_MESSAGE_TIMEOUT_MS = 10_000
# Time allowed for the signpost to show up in the agent array before falling
# back to the leader-first approach.
ZQUEST_AGENT_WAIT_MS = 5_000
# Every account walks to the signpost on its own; this only bounds a wedged one.
ZQUEST_DIALOG_TIMEOUT_MS = 100_000
# Settle after the dialog before the next step travels: a map change cancels an
# open dialog, and the handler marks its message finished as soon as it presses.
ZQUEST_DIALOG_SETTLE_MS = 500
# Character gold kept on every account during the preparation. The shared command
# reused for it equalizes in both directions: it deposits the excess and pulls
# from storage when the character is short.
KEEP_GOLD_AMOUNT = 10_000
REMOTE_KEEP_GOLD_TIMEOUT_MS = 15_000

_SETTINGS_SECTION = 'Settings'
_KEY_RESTOCK_CONSET = 'RestockConset'
_KEY_ACTIVATE_CONSET = 'ActivateConset'
_KEY_RESTOCK_PCONS = 'RestockPcons'
_KEY_ACTIVATE_PCONS = 'ActivatePcons'
_KEY_SELECTED_CONSET = 'SelectedConsets'
_KEY_SELECTED_PCONS = 'SelectedPcons'
_KEY_RESTOCK_SCROLL_OF_RESURRECTION = 'RestockScrollOfResurrection'
_KEY_RESTOCK_MULTI_ACCOUNT = 'RestockMultiAccount'
_KEY_KEEP_GOLD_ON_ACCOUNTS = 'KeepGoldOnAccounts'
_KEY_QUEUE_ITEMS = 'VanquishQueue'
_KEY_AUTOMATIC_ZQUEST = 'AutomaticZQuestHandling'
_KEY_PARTY_PLAN_4 = 'PartyPlan4'
_KEY_PARTY_PLAN_6 = 'PartyPlan6'
_KEY_PARTY_PLAN_8 = 'PartyPlan8'

# Party plans: one list per outpost size. An entry is an account email or
# `hero:<id>`, and the plan decides who is summoned, who is invited and which heroes
# this account loads. An empty plan keeps the plain "invite everyone" behaviour.
PARTY_SIZES: tuple[int, ...] = (4, 6, 8)
HERO_PREFIX = 'hero:'
_PLAN_KEYS: dict[int, str] = {
    4: _KEY_PARTY_PLAN_4,
    6: _KEY_PARTY_PLAN_6,
    8: _KEY_PARTY_PLAN_8,
}

Coordinate: TypeAlias = tuple[float, float]


# Static discovery avoids scanning the source tree every frame. The map modules remain
# the source of truth for paths and map identifiers.
MAP_ROOT = os.path.join(
    PySystem.Console.get_projects_path(),
    'Sources',
    'aC_Scripts',
    'PyQuishAI_maps',
)


def _scan_map_catalog() -> dict[str, tuple[str, ...]]:
    """Build the region -> map catalog from the map pack on disk.

    Runs once per widget load, so adding or removing a map file only needs a
    widget reload. Regions are the subfolders, maps are their `.py` files;
    `__init__.py`, private files and `__pycache__` are skipped. An empty region
    folder is dropped so the map combo never resolves to nothing.
    """
    catalog: dict[str, tuple[str, ...]] = {}
    try:
        with os.scandir(MAP_ROOT) as region_entries:
            regions = sorted(region_entries, key=lambda entry: entry.name)
    except OSError:
        return catalog

    for region_entry in regions:
        if not region_entry.is_dir() or region_entry.name == '__pycache__':
            continue
        try:
            with os.scandir(region_entry.path) as file_entries:
                files = sorted(file_entries, key=lambda entry: entry.name)
        except OSError:
            continue
        maps = tuple(
            os.path.splitext(entry.name)[0]
            for entry in files
            if entry.is_file()
            and entry.name.endswith('.py')
            and not entry.name.startswith('_')
        )
        if maps:
            catalog[region_entry.name] = maps
    return catalog


# The map modules stay the source of truth for paths and identifiers; this index
# is only the discovery layer the UI walks.
MAP_CATALOG: dict[str, tuple[str, ...]] = _scan_map_catalog()


class VanquishDefinition:
    """Immutable-by-convention data loaded from one PyQuish map module.

    Py4GW loads widgets through a dynamic module loader which does not always
    register the module in ``sys.modules`` before executing it.  Python 3.13's
    ``@dataclass`` implementation expects that registration while resolving
    postponed annotations, and otherwise crashes during widget import with
    ``AttributeError: 'NoneType' object has no attribute '__dict__'``.

    A small explicit container avoids that loader dependency entirely.
    """

    __slots__ = (
        'region',
        'map_name',
        'outpost_id',
        'explorable_id',
        'outpost_path',
        'vanquish_path',
        'transit_ids',
        'transit_paths',
        'reverse_cleanup_passes',
        'outpost_exit_timeout_ms',
    )

    def __init__(
        self,
        region: str,
        map_name: str,
        outpost_id: int,
        explorable_id: int,
        outpost_path: Sequence[Coordinate],
        vanquish_path: Sequence[object],
        transit_ids: Sequence[int],
        transit_paths: Sequence[Sequence[object]],
        reverse_cleanup_passes: int = 2,
        outpost_exit_timeout_ms: int | None = None,
    ) -> None:
        self.region = region
        self.map_name = map_name
        self.outpost_id = outpost_id
        self.explorable_id = explorable_id
        self.outpost_path: list[Coordinate] = list(outpost_path)
        self.vanquish_path: list[object] = list(vanquish_path)
        self.transit_ids: tuple[int, ...] = tuple(transit_ids)
        self.transit_paths: tuple[list[object], ...] = tuple(list(path) for path in transit_paths)
        self.reverse_cleanup_passes = max(0, min(2, int(reverse_cleanup_passes)))
        if outpost_exit_timeout_ms is not None and outpost_exit_timeout_ms <= 0:
            raise ValueError("outpost_exit_timeout_ms must be positive")
        self.outpost_exit_timeout_ms = outpost_exit_timeout_ms

    @property
    def display_name(self) -> str:
        return f'{self.region.replace("_", " ")} / {self.map_name}'


class SessionStats:
    def __init__(self) -> None:
        self.started_at = 0.0
        self.current_run_started_at = 0.0
        self.runs_attempted = 0
        self.runs_completed = 0
        self.runs_failed = 0
        self.run_times: list[float] = []

    def start_run(self) -> None:
        if self.current_run_started_at > 0.0:
            return
        now = time.monotonic()
        if self.started_at <= 0.0:
            self.started_at = now
        self.current_run_started_at = now
        self.runs_attempted += 1

    def complete_run(self) -> float:
        duration = self.current_run_time()
        if self.current_run_started_at > 0.0:
            self.runs_completed += 1
            self.run_times.append(duration)
        self.current_run_started_at = 0.0
        return duration

    def fail_run(self) -> float:
        duration = self.current_run_time()
        if self.current_run_started_at > 0.0:
            self.runs_failed += 1
        self.current_run_started_at = 0.0
        return duration

    def current_run_time(self) -> float:
        if self.current_run_started_at <= 0.0:
            return 0.0
        return time.monotonic() - self.current_run_started_at

    def total_time(self) -> float:
        if self.started_at <= 0.0:
            return 0.0
        return time.monotonic() - self.started_at


REGIONS = tuple(MAP_CATALOG)
region_index = 0
map_index = 0
loaded_region_index = 0
loaded_map_index = 0
loop_runs = False
# Automatic ZQuest handling: take the signpost quest at Embark Beach and let it name the
# map. `take_zquest` is derived from this switch and from the queue by
# `_sync_take_zquest`, and has no switch of its own.
automatic_zquest = False
# Vanquish queue: (region, map name) entries walked one after another. Every entry
# repeats Prepare, route, sweeps and completion; a filled queue owns the plan shape and
# an empty one runs the map selected in the combos.
vanquish_queue: list[tuple[str, str]] = []
# Derived: automatic handling on and no queue to walk. Never set by hand.
take_zquest = False
# The definition the active quest named this run, the quest id (kept for the party
# cleanup) and the request for the widget loop to install the resolved plan.
_auto_definition: VanquishDefinition | None = None
_active_vanquish_quest_id = 0
_pending_planner_swap = False
_swap_build_without_staging = False
_swap_start_pending = False
forward_clear_radius = 2500
reverse_clear_radius_1 = 5000
reverse_clear_radius_2 = 10000
_party_plans: dict[int, list[str]] = {size: [] for size in PARTY_SIZES}

# Consumable upkeep state (persisted per account, same keys as the other BTs).
_settings = Settings(f'{INI_PATH}/{INI_FILENAME}', 'account')
_settings_loaded = False
_restock_conset = True
_activate_conset = True
_restock_pcons = True
_activate_pcons = True
_restock_scroll_of_resurrection = True
_restock_multi_account = True
_keep_gold_on_accounts = True

initialized = False
ini_key = ''
botting_tree: BottingTree | None = None
pending_rebuild = False
# Raised by the tree when the cleanup sweep could not finish the vanquish; the
# widget loop stops the bot from outside the tick instead of failing the step.
_stop_after_sweeps = False
last_load_error = ''
stats = SessionStats()


def _parse_model_id_list(raw: str, allowed: Sequence[int]) -> set[int]:
    """Parse a comma-separated model ID string, keeping only known models.

    Unknown or malformed entries are dropped rather than raising: the INI is
    user-editable and a stray value should not break widget init.
    """
    allowed_set = {int(model_id) for model_id in allowed}
    parsed: set[int] = set()
    for chunk in str(raw or '').split(','):
        text = chunk.strip()
        if not text:
            continue
        try:
            value = int(text)
        except ValueError:
            continue
        if value in allowed_set:
            parsed.add(value)
    return parsed


def _serialize_model_id_list(model_ids: set[int]) -> str:
    return ','.join(str(model_id) for model_id in sorted(int(value) for value in model_ids))


def _parse_queue(raw: str) -> list[tuple[str, str]]:
    """Queue entries from their stored form, dropping anything the pack cannot load.

    Entries are stored as `region|map;region|map`. The INI is user-editable and the map
    pack changes, so an entry that no longer resolves is dropped instead of breaking
    widget init or producing a plan step nobody can walk.
    """
    entries: list[tuple[str, str]] = []
    for chunk in str(raw or '').split(';'):
        region, separator, map_name = chunk.partition('|')
        region = region.strip()
        map_name = map_name.strip()
        if not separator or not region or not map_name:
            continue
        if map_name not in MAP_CATALOG.get(region, ()):
            continue
        entries.append((region, map_name))
    return entries


def _serialize_queue(entries: Sequence[tuple[str, str]]) -> str:
    return ';'.join(f'{region}|{map_name}' for region, map_name in entries)
def _parse_plan_entries(raw: str) -> list[str]:
    """A stored per-size party plan: one entry per `;`, blanks and repeats dropped.

    An entry is an account email or `hero:<id>`. Repeats are dropped here as well as in
    the UI, so a hand-edited INI cannot ask one party to hold the same alt or the same
    hero twice.
    """
    entries: list[str] = []
    for chunk in str(raw or '').split(';'):
        entry = chunk.strip()
        if entry and entry not in entries:
            entries.append(entry)
    return entries


def _serialize_plan_entries(entries: Sequence[str]) -> str:
    return ';'.join(entry for entry in entries if entry)


def _hero_label(hero_id: int) -> str:
    """Display name for a hero id: MasterOfWhispers -> Master Of Whispers."""
    try:
        name = HeroType(int(hero_id)).name
    except ValueError:
        return f'Hero {hero_id}'
    if name.isupper():
        return name
    parts: list[str] = []
    for character in name:
        if character.isupper() and parts:
            parts.append(' ')
        parts.append(character)
    return ''.join(parts)


def _split_plan(plan: Sequence[str]) -> tuple[list[int], list[str]]:
    """Separate one plan into (hero ids, account emails).

    The halves have different owners: accounts are summoned and invited over shared
    memory, heroes are added locally by the party leader.
    """
    hero_ids: list[int] = []
    emails: list[str] = []
    for entry in plan:
        value = str(entry or '').strip()
        if not value:
            continue
        if value.startswith(HERO_PREFIX):
            try:
                hero_id = int(value[len(HERO_PREFIX):])
            except ValueError:
                continue
            if hero_id > 0 and hero_id not in hero_ids:
                hero_ids.append(hero_id)
        elif value not in emails:
            emails.append(value)
    return hero_ids, emails


def _stored_bool(section: str, key: str, default: bool) -> bool:
    """Read a stored boolean from the text it was written as.

    `Settings.set` persists `str(value)`, so a stored `False` reads back as the string
    "False", and `Settings.get_bool` answers `bool("False")` -- True. That turns every
    switch back on after a reload. The text is parsed here until the library does it.
    """
    raw = str(_settings.get_str(section, key, '')).strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def _sync_take_zquest() -> None:
    """Taking the signpost quest only makes sense with automatic handling.

    The map comes from the quest the signpost hands over, so taking it without reading it
    would stage the party for a quest the plan is not going to walk. A queued run picks its
    maps from the list, so it never takes one either.
    """
    global take_zquest
    take_zquest = automatic_zquest and not vanquish_queue


def _set_automatic_zquest(value: bool) -> None:
    """Flip Automatic ZQuest handling the way the Config tab does.

    Turning it on clears `loop_runs`, since a repeated pass would have nothing left to
    accept. `take_zquest` is derived from the switch, and every path that flips it comes
    through here, so the checkbox and the bridge cannot drift.
    """
    global automatic_zquest
    global loop_runs
    automatic_zquest = bool(value)
    if automatic_zquest:
        loop_runs = False
    _sync_take_zquest()
    _save_settings()
    _request_rebuild()


def _set_loop_runs(value: bool) -> None:
    """Flip the repeat loop the way the Config tab does.

    The loop and automatic ZQuest are mutually exclusive: a repeated pass has nothing left
    to accept from the signpost, so turning the loop on turns the automatic switch off.
    Both the checkbox and the bridge come through here, which is what keeps them in step.
    """
    global loop_runs
    loop_runs = bool(value)
    if loop_runs and automatic_zquest:
        _set_automatic_zquest(False)
    _save_settings()
    _request_rebuild()


def _queue_changed() -> None:
    """Bring the derived switch and the plan back in step after the queue moves."""
    _sync_take_zquest()
    _save_settings()
    _request_rebuild()


def _load_settings() -> None:
    global _settings_loaded
    global _restock_conset, _activate_conset
    global _restock_pcons, _activate_pcons
    global _restock_scroll_of_resurrection
    global _restock_multi_account
    global _keep_gold_on_accounts
    global _selected_conset, _selected_pcons
    global vanquish_queue
    global automatic_zquest
    global _party_plans

    if _settings_loaded:
        return
    _restock_conset = _stored_bool(_SETTINGS_SECTION, _KEY_RESTOCK_CONSET, True)
    _activate_conset = _stored_bool(_SETTINGS_SECTION, _KEY_ACTIVATE_CONSET, True)
    _restock_pcons = _stored_bool(_SETTINGS_SECTION, _KEY_RESTOCK_PCONS, True)
    _activate_pcons = _stored_bool(_SETTINGS_SECTION, _KEY_ACTIVATE_PCONS, True)
    _restock_scroll_of_resurrection = _stored_bool(_SETTINGS_SECTION, _KEY_RESTOCK_SCROLL_OF_RESURRECTION, True)
    _restock_multi_account = _stored_bool(_SETTINGS_SECTION, _KEY_RESTOCK_MULTI_ACCOUNT, True)
    _keep_gold_on_accounts = _stored_bool(_SETTINGS_SECTION, _KEY_KEEP_GOLD_ON_ACCOUNTS, True)

    stored_conset = _settings.get_str(_SETTINGS_SECTION, _KEY_SELECTED_CONSET, '')
    if stored_conset.strip():
        _selected_conset = _parse_model_id_list(stored_conset, CONSET_MODEL_IDS)

    stored_pcons = _settings.get_str(_SETTINGS_SECTION, _KEY_SELECTED_PCONS, '')
    if stored_pcons.strip():
        _selected_pcons = _parse_model_id_list(stored_pcons, PCON_UPKEEPS)

    vanquish_queue = _parse_queue(_settings.get_str(_SETTINGS_SECTION, _KEY_QUEUE_ITEMS, ''))
    automatic_zquest = _stored_bool(_SETTINGS_SECTION, _KEY_AUTOMATIC_ZQUEST, False)
    _sync_take_zquest()
    for size in PARTY_SIZES:
        _party_plans[size] = _parse_plan_entries(
            _settings.get_str(_SETTINGS_SECTION, _PLAN_KEYS[size], ''),
        )

    _settings_loaded = True


def _save_settings() -> None:
    _settings.set(_SETTINGS_SECTION, _KEY_RESTOCK_CONSET, _restock_conset)
    _settings.set(_SETTINGS_SECTION, _KEY_ACTIVATE_CONSET, _activate_conset)
    _settings.set(_SETTINGS_SECTION, _KEY_RESTOCK_PCONS, _restock_pcons)
    _settings.set(_SETTINGS_SECTION, _KEY_ACTIVATE_PCONS, _activate_pcons)
    _settings.set(_SETTINGS_SECTION, _KEY_RESTOCK_SCROLL_OF_RESURRECTION, _restock_scroll_of_resurrection)
    _settings.set(_SETTINGS_SECTION, _KEY_RESTOCK_MULTI_ACCOUNT, _restock_multi_account)
    _settings.set(_SETTINGS_SECTION, _KEY_KEEP_GOLD_ON_ACCOUNTS, _keep_gold_on_accounts)
    _settings.set(_SETTINGS_SECTION, _KEY_SELECTED_CONSET, _serialize_model_id_list(_selected_conset))
    _settings.set(_SETTINGS_SECTION, _KEY_SELECTED_PCONS, _serialize_model_id_list(_selected_pcons))
    _settings.set(_SETTINGS_SECTION, _KEY_QUEUE_ITEMS, _serialize_queue(vanquish_queue))
    _settings.set(_SETTINGS_SECTION, _KEY_AUTOMATIC_ZQUEST, automatic_zquest)
    for size in PARTY_SIZES:
        _settings.set(
            _SETTINGS_SECTION,
            _PLAN_KEYS[size],
            _serialize_plan_entries(_party_plans[size]),
        )


def _enabled_consumable_upkeeps() -> tuple[int, ...]:
    """Upkeep model IDs for the currently enabled and individually selected items.

    Ordering follows the core lists (consets then pcons); duplicates are
    collapsed because `ConfigureUpkeep` would otherwise register two services
    for one model.
    """
    enabled: list[int] = []
    if _activate_conset:
        enabled.extend(model_id for model_id in CONSET_MODEL_IDS if model_id in _selected_conset)
    if _activate_pcons:
        enabled.extend(model_id for model_id in PCON_UPKEEPS if model_id in _selected_pcons)
    return tuple(dict.fromkeys(enabled))


def _consumable_restock_items() -> tuple[tuple[int, int], ...]:
    """Restock targets for the enabled groups only."""
    wanted: set[int] = set()
    if _restock_conset:
        wanted.update(model_id for model_id in CONSET_MODEL_IDS if model_id in _selected_conset)
    if _restock_pcons:
        wanted.update(model_id for model_id in PCON_UPKEEPS if model_id in _selected_pcons)
    if _restock_scroll_of_resurrection:
        wanted.add(int(ModelID.Scroll_Of_Resurrection.value))
    return tuple(
        (model_id, quantity)
        for model_id, quantity in CONSUMABLE_RESTOCK_ITEMS
        if model_id in wanted
    )


def _consumables_short_of_target() -> bool:
    """True when any enabled model is still below its bag target."""
    for model_id, quantity in _consumable_restock_items():
        try:
            if int(GLOBAL_CACHE.Inventory.GetModelCount(model_id) or 0) < int(quantity):
                return True
        except Exception:
            return True
    return False


def _runtime_restock_node() -> BehaviorTree:
    """Resolve the restock list when the step is ticked, not when it is built.

    `get_execution_steps` builds the whole plan once at tree creation, so a
    restock node baked in at build time would freeze the list that was enabled
    at that moment. Building it inside a Subtree keeps the Consumables toggles
    meaningful for the next run without a full plan rebuild.

    `RoutinesBT.Items.RestockItems` samples the storage cache once per item and,
    with `allow_missing=True`, treats a cold zero read as "nothing to do" and
    advances. The first model in the list therefore risks being skipped on the
    run's opening frames (observed live: Essence of Celerity, first in
    CONSET_UPKEEPS, only landed on a second run). The remediation is a settle
    wait plus a second pass -- but the wait is gated on the bags actually being
    short, so a run whose consumables are already stocked pays no delay at all.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        items = _consumable_restock_items()
        if not items:
            return BT.Succeeder('Restock Disabled')
        return BT.Sequence(
            name='Restock Passes',
            children=[
                BT.RestockItemsFromList(tuple(items), allow_missing=True),
                _restock_retry_guard(),
            ],
        )

    return BT.Subtree(name='Restock Selected Consumables', subtree_fn=_build)


def _restock_retry_guard() -> BehaviorTree:
    """Settle, then re-run the restock only if something is still missing.

    The selector semantics matter here: a first child that returns SUCCESS
    short-circuits the whole guard (nothing missing, no delay), while returning
    FAILURE hands control to the settle-and-retry branch. Returning RUNNING
    would pin the selector to the first child permanently, so it is deliberately
    not used.
    """

    def _nothing_missing(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if _consumables_short_of_target():
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.SUCCESS

    return BT.Subtree(
        name='Restock Retry Guard',
        subtree_fn=lambda _node: BehaviorTree(
            BehaviorTree.SelectorNode(
                name='Retry Restock If Short',
                children=[
                    BehaviorTree(
                        BehaviorTree.ActionNode(
                            name='Consumables Already Stocked',
                            action_fn=_nothing_missing,
                        )
                    ),
                    BehaviorTree(
                        BehaviorTree.SequenceNode(
                            name='Settle And Retry',
                            children=[
                                BT.Wait(duration_ms=RESTOCK_SETTLE_MS),
                                BT.RestockItemsFromList(
                                    _consumable_restock_items(),
                                    allow_missing=True,
                                ),
                            ],
                        )
                    ),
                ],
            )
        ),
    )


def _remote_account_emails() -> list[str]:
    """Emails of the other clients in the shared-memory group, self excluded.

    Each receiver resolves the command through its own Messaging widget. The
    sender is skipped because its bags are already handled by the local nodes.
    """
    try:
        sender_email = str(Player.GetAccountEmail() or '')
        accounts = GLOBAL_CACHE.ShMem.GetAllAccountData() or []
    except Exception:
        return []

    recipients: list[str] = []
    for account in accounts:
        email = str(getattr(account, 'AccountEmail', '') or '').strip()
        if not email or email == sender_email or email in recipients:
            continue
        recipients.append(email)
    return recipients


def _remote_restock_commands() -> tuple[tuple[SharedCommandType, int], ...]:
    """Shared restock commands for the enabled groups, one quantity each.

    The shared command surface is aggregate: `RestockConset` and `RestockAllPcons`
    restock a fixed model list with a single quantity, so the per-item checklist
    cannot travel over the bus. Quantities, however, mirror the local target:
    `RestockAllPcons` runs at the pcon quantity and the scroll, which that handler
    also moves, is topped up to its own target afterwards.
    """
    items = _consumable_restock_items()
    if not items:
        return ()

    conset_ids = {int(model_id) for model_id in CONSET_MODEL_IDS}
    pcon_ids = {int(model_id) for model_id in PCON_UPKEEPS}
    scroll_id = int(ModelID.Scroll_Of_Resurrection.value)

    def _highest_quantity(model_ids: set[int]) -> int:
        quantities = [int(quantity) for model_id, quantity in items if int(model_id) in model_ids]
        return max(quantities) if quantities else 0

    commands: list[tuple[SharedCommandType, int]] = []

    conset_quantity = _highest_quantity(conset_ids)
    if conset_quantity > 0:
        commands.append((SharedCommandType.RestockConset, conset_quantity))

    pcon_quantity = _highest_quantity(pcon_ids)
    if pcon_quantity > 0:
        commands.append((SharedCommandType.RestockAllPcons, pcon_quantity))

    scroll_quantity = _highest_quantity({scroll_id})
    if scroll_quantity > 0:
        # RestockAllPcons already pulled the scroll up to the pcon quantity; this
        # pass raises it to its own, higher target.
        commands.append((SharedCommandType.RestockResurrectionScroll, scroll_quantity))

    return tuple(commands)


def _remote_restock_node() -> BehaviorTree:
    """Restock the other accounts in the group through the shared command bus.

    Requires the `Messaging` widget on every receiver: without it the message is
    never consumed and the dispatch wait runs into its timeout. Recipients and
    commands are resolved when the step ticks, so toggles and party changes apply
    to the next run without a plan rebuild.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        if not _restock_multi_account:
            return BT.Succeeder('Remote Restock Disabled')
        recipients = _remote_account_emails()
        if not recipients:
            return BT.Succeeder('Remote Restock No Recipients')
        commands = _remote_restock_commands()
        if not commands:
            return BT.Succeeder('Remote Restock Disabled')
        return BT.Sequence(
            name='Restock Other Accounts',
            children=[
                BT.Selector(
                    name=f'RestockCommand{int(command)}',
                    children=[
                        RoutinesBT.Shared.SendAndWait(
                            command=command,
                            params=(float(quantity), 0.0, 0.0, 0.0),
                            recipients=recipients,
                            refs_blackboard_key=f'__remote_restock_refs_{int(command)}',
                            timeout_ms=REMOTE_RESTOCK_TIMEOUT_MS,
                            poll_interval_ms=100,
                            log=True,
                            aftercast_ms=100,
                        ),
                        # Housekeeping: a receiver that never answers is a diagnostic,
                        # not a reason to abort the vanquish.
                        BT.Succeeder(f'RestockCommand{int(command)}Skipped'),
                    ],
                )
                for command, quantity in commands
            ],
        )

    return BT.Subtree(name='Restock Other Accounts', subtree_fn=_build)




def _keep_gold_node() -> BehaviorTree:
    """Leave `KEEP_GOLD_AMOUNT` on every account during the preparation.

    Reuses the existing `WithdrawGold` shared command, which equalizes in both
    directions: it deposits the excess over the target and withdraws from storage
    when the character is short. Recipients resolve it through their own
    `Messaging` widget, so that widget has to be running on every client.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        if not _keep_gold_on_accounts:
            return BT.Succeeder('Keep Gold Disabled')

        children: list[BehaviorTree] = [
            BT.EqualizeGold(target_gold=KEEP_GOLD_AMOUNT),
        ]

        recipients = _remote_account_emails()
        if recipients:
            children.append(
                BT.Selector(
                    name='WithdrawGoldOnAccounts',
                    children=[
                        RoutinesBT.Shared.SendAndWait(
                            command=SharedCommandType.WithdrawGold,
                            params=(float(KEEP_GOLD_AMOUNT), 1.0, 0.0, 0.0),
                            recipients=recipients,
                            refs_blackboard_key='__keep_gold_refs',
                            timeout_ms=REMOTE_KEEP_GOLD_TIMEOUT_MS,
                            poll_interval_ms=100,
                            log=True,
                            aftercast_ms=100,
                        ),
                        BT.Succeeder('WithdrawGoldSkipped'),
                    ],
                )
            )

        return BT.Sequence(name='Keep Gold On Accounts', children=children)

    return BT.Subtree(name='Keep Gold On Accounts', subtree_fn=_build)


def _selected_region() -> str:
    return REGIONS[max(0, min(region_index, len(REGIONS) - 1))]


def _selected_maps() -> tuple[str, ...]:
    return MAP_CATALOG[_selected_region()]


def _selected_map() -> str:
    maps = _selected_maps()
    return maps[max(0, min(map_index, len(maps) - 1))]


# ---- Bridge config surface ---------------------------------------------------
# The bridge resolves these two by name, the same way it resolves
# `ensure_botting_tree`, so a caller never has to poke module globals: a write goes
# through the same path the Config tab uses, including the rebuild request, and is
# refused while a run is in progress for the same reason the tab disables its panel.
_BRIDGE_CONFIG_WRITABLE: tuple[str, ...] = (
    'region',
    'map',
    'loop_runs',
    'automatic_zquest',
    'forward_clear_radius',
    'reverse_clear_radius_1',
    'reverse_clear_radius_2',
)


def _config_error(code: str, message: str) -> dict[str, Any]:
    return {'error': {'code': code, 'message': message}}


def _config_locked() -> dict[str, Any] | None:
    """The condition the Config tab uses to disable its whole panel."""
    tree = botting_tree
    if tree is not None and tree.IsStarted():
        return _config_error(
            'locked',
            'a run is in progress; stop the bot before changing its configuration',
        )
    return None


def bridge_config_get() -> dict[str, Any]:
    """Report the configuration a bridge caller may read, and what it may write."""
    tree = botting_tree
    locked = bool(tree is not None and tree.IsStarted())
    return {
        'region': _selected_region(),
        'map': _selected_map(),
        'loop_runs': bool(loop_runs),
        'automatic_zquest': bool(automatic_zquest),
        'take_zquest': bool(take_zquest),
        'forward_clear_radius': int(forward_clear_radius),
        'reverse_clear_radius_1': int(reverse_clear_radius_1),
        'reverse_clear_radius_2': int(reverse_clear_radius_2),
        'regions': list(REGIONS),
        'maps': list(_selected_maps()),
        'locked': locked,
        'writable': not locked,
        'writable_keys': list(_BRIDGE_CONFIG_WRITABLE),
    }


def bridge_config_set(values: dict[str, Any] | None) -> dict[str, Any]:
    """Apply a subset of the writable keys, or refuse with a reason.

    Every value is validated before anything is applied, so a call that names an
    unknown region leaves the configuration untouched instead of half-written. The
    order mirrors the Config tab: a region change resets the map to the first one,
    and anything that alters the plan asks for a rebuild.
    """
    global region_index
    global map_index
    global loop_runs
    global forward_clear_radius
    global reverse_clear_radius_1
    global reverse_clear_radius_2

    changes = dict(values or {})
    unknown = sorted(key for key in changes if key not in _BRIDGE_CONFIG_WRITABLE)
    if unknown:
        return _config_error(
            'unknown_key',
            f"not writable: {', '.join(unknown)}; writable: {', '.join(_BRIDGE_CONFIG_WRITABLE)}",
        )

    refused = _config_locked()
    if refused is not None:
        return refused

    current_region = _selected_region()
    region = str(changes.get('region', current_region) or '')
    if region not in REGIONS:
        return _config_error(
            'unknown_region',
            f"{region!r} is not a region; regions: {', '.join(REGIONS)}",
        )

    maps = list(MAP_CATALOG.get(region, ()))
    if 'map' in changes:
        map_name = str(changes.get('map') or '')
    elif region == current_region:
        map_name = _selected_map()
    else:
        map_name = maps[0] if maps else ''
    if map_name and map_name not in maps:
        return _config_error(
            'unknown_map',
            f"{map_name!r} is not in {region}; maps: {', '.join(maps)}",
        )

    radii: dict[str, int] = {}
    for key in ('forward_clear_radius', 'reverse_clear_radius_1', 'reverse_clear_radius_2'):
        if key not in changes:
            continue
        try:
            radii[key] = max(1200, min(10000, int(changes[key])))
        except (TypeError, ValueError):
            return _config_error('invalid_value', f'{key} must be an integer')

    if 'region' in changes:
        region_index = REGIONS.index(region)
        map_index = 0
    if map_name:
        map_index = maps.index(map_name)
    if 'automatic_zquest' in changes:
        _set_automatic_zquest(bool(changes['automatic_zquest']))
    if 'loop_runs' in changes:
        _set_loop_runs(bool(changes['loop_runs']))
    for key, value in radii.items():
        if key == 'forward_clear_radius':
            forward_clear_radius = value
        elif key == 'reverse_clear_radius_1':
            reverse_clear_radius_1 = value
        else:
            reverse_clear_radius_2 = value

    _request_rebuild()
    return bridge_config_get()


def _load_transit_data(module: object, map_name: str) -> tuple[tuple[int, ...], tuple[list[object], ...]]:
    ids = getattr(module, f'{map_name}_ids', {})
    transit_ids: list[int] = []
    transit_paths: list[list[object]] = []

    index = 1
    while True:
        id_key = 'transit_id' if index == 1 else f'transit_id{index}'
        path_name = f'{map_name}_transit_path' if index == 1 else f'{map_name}_transit_path{index}'
        transit_id = int(ids.get(id_key, 0) or 0)
        transit_path = getattr(module, path_name, None)

        if transit_id <= 0 and transit_path is None:
            break

        transit_ids.append(transit_id)
        transit_paths.append(list(transit_path or ()))
        index += 1

    return tuple(transit_ids), tuple(transit_paths)


def load_definition(region: str, map_name: str) -> VanquishDefinition:
    """Load one map module by name, whoever picked it.

    Split out of `load_selected_definition` so the queue can load every entry it holds
    without moving the combos in the Config tab.
    """
    module_name = f'{MAP_PACKAGE}.{region}.{map_name}'
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        missing_name = str(error.name or '')
        if missing_name and (
            missing_name == module_name
            or module_name.startswith(f'{missing_name}.')
        ):
            raise ValueError(
                f'Missing PyQuish map module: {region}/{map_name}.py. '
                f'Copy the NF_Desolation map pack into {MAP_PACKAGE.replace(".", "/")}.'
            ) from error
        raise

    ids = getattr(module, f'{map_name}_ids', None)
    if not isinstance(ids, Mapping):
        # Compatibility with two legacy map files whose ID dictionary had an
        # unrelated variable name. The supplied hotfixes correct them, while
        # this fallback makes the BT script tolerant of an older map folder.
        candidates = [
            value
            for key, value in vars(module).items()
            if key.endswith('_ids') and isinstance(value, Mapping)
        ]
        if len(candidates) != 1:
            raise ValueError(f'No unambiguous ID dictionary found for {region}/{map_name}.')
        ids = candidates[0]

    outpost_id = int(ids.get('outpost_id', 0) or 0)
    explorable_id = int(ids.get('map_id', 0) or 0)
    outpost_path = list(getattr(module, f'{map_name}_outpost_path', ()) or ())
    vanquish_path = list(getattr(module, map_name, ()) or ())
    transit_ids, transit_paths = _load_transit_data(module, map_name)

    if outpost_id <= 0:
        raise ValueError(f'Invalid outpost ID for {region}/{map_name}.')
    if not vanquish_path:
        raise ValueError(f'No vanquish path found for {region}/{map_name}.')

    return VanquishDefinition(
        region=region,
        map_name=map_name,
        outpost_id=outpost_id,
        explorable_id=explorable_id,
        outpost_path=outpost_path,
        vanquish_path=vanquish_path,
        transit_ids=transit_ids,
        transit_paths=transit_paths,
        reverse_cleanup_passes=_integer(cast(Mapping[str, object], ids).get('reverse_cleanup_passes', 2), 'reverse_cleanup_passes'),
        outpost_exit_timeout_ms=_integer(cast(Mapping[str, object], ids)['outpost_exit_timeout_ms'], 'outpost_exit_timeout_ms') if 'outpost_exit_timeout_ms' in ids else None,
    )


def load_selected_definition() -> VanquishDefinition:
    return load_definition(_selected_region(), _selected_map())


def _condition(name: str, condition_fn: Callable[[], bool]) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name=name,
            condition_fn=condition_fn,
        )
    )


def _action(name: str, action_fn: Callable[[], BehaviorTree.NodeState]) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=name,
            action_fn=action_fn,
        )
    )


def _vanquish_completed() -> bool:
    if not (Map.IsExplorable() and Map.IsVanquishable()):
        return False

    # The world context briefly reports 0 killed / 0 remaining while some
    # explorable maps are still initializing.  Map.IsVanquishCompleted()
    # only checks ``foes_to_kill == 0`` and therefore returns a false positive
    # during that window, which would skip every named route point instantly.
    foes_killed = int(Map.GetFoesKilled() or 0)
    foes_remaining = int(Map.GetFoesToKill() or 0)
    counter_initialized = (foes_killed + foes_remaining) > 0
    return bool(
        counter_initialized
        and foes_remaining == 0
        and Map.IsVanquishCompleted()
    )


def _completed_condition(name: str = 'VanquishCompleted') -> BehaviorTree:
    return _condition(name, _vanquish_completed)


def _skip_if_completed(child: BehaviorTree, name: str) -> BehaviorTree:
    return BT.Selector(
        name=f'SkipIfCompleted:{name}',
        children=[
            _completed_condition(name=f'AlreadyCompleted:{name}'),
            child,
        ],
    )


def _blessing_parameters(region: str) -> tuple[str | None, int]:
    if region == 'Factions_EchovaldForest':
        return 'kurzick', 0x86
    if region == 'Factions_TheJadeSea':
        return 'luxon', 0x86
    if region.startswith('Factions_'):
        return None, 0x86
    if region.startswith('NF_'):
        return None, 0x85
    if region.startswith('EOTN_'):
        return None, 0x84
    return None, 0x86


def _coordinate(value: object, field_name: str) -> Coordinate:
    if not isinstance(value, (tuple, list)) or len(value) < 2:
        raise ValueError(f'{field_name} must be a coordinate, got {value!r}.')

    x = value[0]
    y = value[1]
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        raise ValueError(f'{field_name} must contain numeric coordinates, got {value!r}.')
    return float(x), float(y)


def _coordinate_path(value: object, field_name: str) -> list[Coordinate]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f'{field_name} must be a coordinate path, got {value!r}.')
    return [_coordinate(point, f'{field_name}[{index}]') for index, point in enumerate(value)]


def _integer(value: object, field_name: str) -> int:
    if not isinstance(value, (int, float, str)):
        raise ValueError(f'{field_name} must be an integer-compatible value, got {value!r}.')
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{field_name} must be an integer-compatible value, got {value!r}.') from error


def _dialog_id(value: object) -> int | str:
    if isinstance(value, (int, str)):
        return value
    raise ValueError(f'dialog must be an int or string, got {value!r}.')


def _follow_model_parameters(value: object) -> tuple[int | str, float, int]:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError(f'followmodel must contain model, range and timeout, got {value!r}.')

    model_id = value[0]
    follow_range = value[1]
    timeout_ms = value[2]
    if not isinstance(model_id, (int, str)):
        raise ValueError(f'followmodel model must be an int or string, got {model_id!r}.')
    if not isinstance(follow_range, (int, float)):
        raise ValueError(f'followmodel range must be numeric, got {follow_range!r}.')
    return model_id, float(follow_range), _integer(timeout_ms, 'followmodel timeout')


def _route_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{field_name} must be numeric.')
    return float(value)


def _build_keyword_action(
    definition: VanquishDefinition,
    key: str,
    value: object,
    clear_radius: float,
    combat_path: bool,
    skip_when_completed: bool,
) -> list[BehaviorTree]:
    children: list[BehaviorTree] = []

    if key == 'path':
        path = _coordinate_path(value, 'path')
        if combat_path:
            for point_index, point in enumerate(path):
                child = BT.VanquishNode(
                    [point],
                    clear_area_radius=clear_radius,
                    flag_heroes_to_waypoint=False,
                    name=f'VanquishPoint:{point_index}',
                    log=False,
                )
                if skip_when_completed:
                    child = _skip_if_completed(child, f'PathPoint:{point_index}')
                children.append(child)
        elif path:
            children.append(BT.Move(path, pause_on_combat=True, log=False))
        return children

    if key == 'literal_path':
        path = _coordinate_path(value, 'literal_path')
        if not path:
            return children
        child = BT.MoveDirect(path, pause_on_combat=True, strict_path=True, log=False)
    elif key in ('face_hold', 'boundary_face_hold'):
        if not isinstance(value, Mapping):
            raise ValueError(f'{key} requires a mapping.')
        data = cast(Mapping[str, object], value)
        position = _coordinate(data.get('xy'), f'{key}.xy')
        hold_ms = _integer(data.get('hold_ms', 1000), f'{key}.hold_ms')
        position_tolerance = _route_number(data.get('position_tolerance', 25.0), f'{key}.position_tolerance')
        angle_tolerance = _route_number(data.get('angle_tolerance', 0.08), f'{key}.angle_tolerance')
        child = BT.FaceAndHold(
            position,
            facing_angle=_route_number(data.get('facing_angle'), 'face_hold.facing_angle') if key == 'face_hold' else None,
            facing_move_position=_coordinate(data.get('facing_move_xy'), 'boundary_face_hold.facing_move_xy') if key == 'boundary_face_hold' else None,
            hold_ms=hold_ms, position_tolerance=position_tolerance,
            angle_tolerance=angle_tolerance,
        )
    elif key == 'vanquish_status':
        child = _action(f'VanquishStatus:{value}', lambda: _log_vanquish_status(value))
    elif key == 'bless':
        faction, dialog_id = _blessing_parameters(definition.region)
        pos = _coordinate(value, 'bless')
        if faction:
            child = BT.TakeBlessing(
                pos=pos,
                faction=faction,
                blessing_dialog_id=dialog_id,
                multi_account=True,
                log=True,
            )
        else:
            # `TakeBlessing`'s no-faction multibox fan-out sends `GetBlessing`, whose
            # receiver walks to the target but takes the dialog through code paths the
            # faction branch owns; the shrine instead is taken with the fan-out command
            # that is wired for dialogs. Same shape the widget used before the rebuild.
            child = BT.Sequence(
                name='BlessShrine',
                children=[
                    BT.Move(pos, tolerance=150.0, log=True),
                    BT.TargetNearestAndAutoDialog(
                        pos,
                        buttons=0,
                        multi_account=True,
                        log=True,
                    ),
                ],
            )
    elif key == 'gadget':
        child = BT.MoveAndInteractWithGadget(
            pos=_coordinate(value, 'gadget'),
            interaction_count=1,
            multi_account=True,
            log=True,
        )
    elif key == 'npc':
        child = BT.MoveAndInteract(
            pos=_coordinate(value, 'npc'),
            target_distance=Range.Nearby.value,
            log=True,
        )
    elif key == 'dialog':
        child = BT.SendDialog(dialog_id=_dialog_id(value), multi_account=True, log=True)
    elif key == 'wait':
        child = BT.Wait(duration_ms=_integer(value, 'wait'), log=False)
    elif key == 'map':
        child = BT.WaitForMapLoad(map_id=_integer(value, 'map'), timeout_ms=45_000)
    elif key == 'dropbundle':
        child = BT.DropBundle(log=True)
    elif key == 'followmodel':
        model_id, follow_range, timeout_ms = _follow_model_parameters(value)
        child = BT.FollowModel(
            modelID_or_encStr=model_id,
            follow_range=follow_range,
            timeout_ms=timeout_ms,
            log=True,
        )
    else:
        raise ValueError(f'Unsupported PyQuish map keyword: {key!r}.')

    if skip_when_completed:
        child = _skip_if_completed(child, key)
    children.append(child)
    return children


def _iter_segment_items(segment: object) -> list[tuple[str, object]]:
    if isinstance(segment, Mapping):
        return [(str(key), value) for key, value in segment.items()]
    if isinstance(segment, list):
        items: list[tuple[str, object]] = []
        for entry in segment:
            if not isinstance(entry, tuple) or len(entry) != 2:
                raise ValueError(f'Invalid tuple-list map segment: {entry!r}.')
            items.append((str(entry[0]), entry[1]))
        return items
    raise ValueError(f'Invalid structured map segment: {segment!r}.')


def _is_coordinate(value: object) -> bool:
    return (
        isinstance(value, (tuple, list))
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def _is_plain_path(path: Sequence[object]) -> bool:
    return bool(path) and all(_is_coordinate(point) for point in path)


def _build_path_tree(
    definition: VanquishDefinition,
    path: Sequence[object],
    *,
    name: str,
    clear_radius: float,
    combat_path: bool,
    skip_when_completed: bool,
) -> BehaviorTree:
    children: list[BehaviorTree] = []

    if _is_plain_path(path):
        children.extend(
            _build_keyword_action(
                definition,
                'path',
                path,
                clear_radius,
                combat_path,
                skip_when_completed,
            )
        )
    else:
        for segment in path:
            for key, value in _iter_segment_items(segment):
                children.extend(
                    _build_keyword_action(
                        definition,
                        key,
                        value,
                        clear_radius,
                        combat_path,
                        skip_when_completed,
                    )
                )

    if not children:
        return BT.Succeeder(name=f'{name}:Empty')
    return BT.Sequence(name=name, children=children)


def _hold_is_forward_only(key: str, value: object) -> bool:
    return key in ('face_hold', 'boundary_face_hold') and isinstance(value, Mapping) and bool(cast(Mapping[str, object], value).get('forward_only', False))


def _reverse_path(path: Sequence[object]) -> list[object]:
    if _is_plain_path(path):
        return list(reversed(path))

    reversed_segments: list[object] = []
    for segment in reversed(path):
        items = list(reversed(_iter_segment_items(segment)))
        reversed_items = [
            (key, list(reversed(value)) if key in ('path', 'literal_path') and isinstance(value, Sequence) else value)
            for key, value in items
            if not _hold_is_forward_only(key, value)
        ]
        reversed_segments.append(reversed_items)
    return reversed_segments


def _build_transit_tree(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = []

    if definition.outpost_path:
        first_target = definition.explorable_id
        if definition.transit_ids and definition.transit_ids[0] > 0:
            first_target = definition.transit_ids[0]
        if first_target <= 0:
            raise ValueError(f'No target map ID for the outpost exit of {definition.display_name}.')
        children.append(
            BT.MoveAndExitMap(
                definition.outpost_path,
                target_map_id=first_target,
                timeout_ms=definition.outpost_exit_timeout_ms if definition.outpost_exit_timeout_ms is not None else 45_000,
                log=True,
            )
        )

    for index, transit_path in enumerate(definition.transit_paths):
        next_map_id = definition.explorable_id
        if index + 1 < len(definition.transit_ids) and definition.transit_ids[index + 1] > 0:
            next_map_id = definition.transit_ids[index + 1]

        if _is_plain_path(transit_path) and next_map_id > 0:
            transit_move_path = _coordinate_path(transit_path, f'transit path {index + 1}')
            children.append(
                BT.MoveAndExitMap(
                    transit_move_path,
                    target_map_id=next_map_id,
                    timeout_ms=45_000,
                    log=True,
                )
            )
            continue

        children.append(
            _build_path_tree(
                definition,
                transit_path,
                name=f'TransitPath:{index + 1}',
                clear_radius=0.0,
                combat_path=False,
                skip_when_completed=False,
            )
        )
        if next_map_id > 0:
            children.append(BT.WaitForMapLoad(map_id=next_map_id, timeout_ms=45_000))

    if not children:
        return BT.Succeeder(name='NoTransitRequired')
    return BT.Sequence(name='TravelToVanquishMap', children=children)


def _mark_run_started() -> BehaviorTree.NodeState:
    stats.start_run()
    PySystem.Console.Log(
        MODULE_NAME,
        f'Starting vanquish: {_selected_region()}/{_selected_map()}.',
        PySystem.Console.MessageType.Info,
    )
    return BehaviorTree.NodeState.SUCCESS


def _mark_run_completed() -> BehaviorTree.NodeState:
    duration = stats.complete_run()
    PySystem.Console.Log(
        MODULE_NAME,
        f'Vanquish completed in {_format_time(duration)}.',
        PySystem.Console.MessageType.Success,
    )
    return BehaviorTree.NodeState.SUCCESS


def _build_completion_fallback() -> BehaviorTree:
    """Stop the bot when the vanquish is still incomplete after both sweeps."""
    return BT.Sequence(
        name='VanquishIncomplete',
        children=[
            BT.LogMessage(
                message=(
                    'The vanquish is still incomplete after the configured cleanup '
                    'sweeps. Stopping the bot.'
                ),
                module_name=MODULE_NAME,
            ),
            _action('RequestBotStop', _request_bot_stop),
        ],
    )


def _build_run_preparation(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = [
        ensure_botting_tree().Config.Aggressive(
            # `AggressiveTree` resolves isolation as `not multi_account`, so the flag has
            # to stay True here and in every node that acts on the whole party: with
            # `multi_account=False` Account Isolation turns on, the shared-memory gate
            # drops the party traffic and `_build_form_party` skips itself, leaving the
            # run working the map with the leader alone.
            multi_account=True,
            resurrection_scroll=False,
        ),
    ]

    if _restock_conset or _restock_pcons or _restock_scroll_of_resurrection:
        children.append(_runtime_restock_node())
        if _restock_multi_account:
            children.append(_remote_restock_node())

    children.append(_keep_gold_node())

    children.extend(
        [
            _action('RecordRunStart', _mark_run_started),
            # Rebuild here, in the outpost: the transit that follows walks out to the
            # explorable, and no account can be summoned into an explorable. The plan is
            # resolved when the node runs, because the outpost's size is only known by
            # standing in it.
            _build_party_rebuild(),
            _build_transit_tree(definition),
        ]
    )

    return BT.Sequence(
        name=f'Prepare:{definition.map_name}',
        map_id_or_name=definition.outpost_id,
        # A low-traffic district: the wrapper prepends `BT.Travel(..., random_travel=True)`,
        # which skips the trip when the map is current and otherwise picks a district at
        # random from the pool. `eu` is the wrapper's own default (the Italian, Spanish,
        # Polish and Russian channels); it is spelled out so nobody has to go looking for
        # which pool the run uses.
        random_travel=True,
        region_pool='eu',
        hard_mode=True,
        children=children,
    )


def _build_forward_point(
    definition: VanquishDefinition,
    point: Coordinate,
    point_number: int,
) -> BehaviorTree:
    child = BT.VanquishNode(
        [point],
        clear_area_radius=float(forward_clear_radius),
        flag_heroes_to_waypoint=False,
        name=f'ForwardPoint:{point_number}',
        log=False,
    )
    return _skip_if_completed(child, f'ForwardPoint:{point_number}')


def _build_forward_action(
    definition: VanquishDefinition,
    key: str,
    value: object,
    action_number: int,
) -> BehaviorTree:
    children = _build_keyword_action(
        definition,
        key,
        value,
        clear_radius=float(forward_clear_radius),
        combat_path=True,
        skip_when_completed=True,
    )
    if not children:
        return BT.Succeeder(name=f'ForwardAction:{action_number}:Empty')
    return BT.Sequence(
        name=f'ForwardAction:{action_number}:{key}',
        children=children,
    )


def _log_vanquish_status(label: object) -> BehaviorTree.NodeState:
    PySystem.Console.Log(
        MODULE_NAME,
        f'VQ_CLEANUP_CHECKPOINT label={str(label)!r}; '
        f'foes_killed={int(Map.GetFoesKilled() or 0)}; '
        f'foes_remaining={int(Map.GetFoesToKill() or 0)}',
        PySystem.Console.MessageType.Info,
    )
    return BehaviorTree.NodeState.SUCCESS


def _build_cleanup_sweeps(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = [_completed_condition('CompletedAfterForwardPass')]
    reverse_path = _reverse_path(definition.vanquish_path)
    radii = (reverse_clear_radius_1, reverse_clear_radius_2)
    for index in range(definition.reverse_cleanup_passes):
        number = index + 1
        sweep = _build_path_tree(
            definition, reverse_path, name=f'ReverseVanquishPass{number}',
            clear_radius=float(radii[index]), combat_path=True,
            skip_when_completed=True,
        )
        result = _completed_condition(f'CompletedAfterReversePass{number}')
        if number == definition.reverse_cleanup_passes:
            result = BT.Selector(
                name='ValidateFinalSweep',
                children=[result, _build_completion_fallback()],
            )
        children.append(BT.Sequence(
            name=f'ReverseSweep{number}', children=[sweep, result],
        ))
    if definition.reverse_cleanup_passes == 0:
        children.append(_build_completion_fallback())
    return BT.Selector(name='CompleteOrSweepAgain', children=children)


def _build_run_completion(
    definition: VanquishDefinition,
    is_last_queue_entry: bool = True,
) -> BehaviorTree:
    """Record the run and resign only when the party still has to be in an outpost.

    The trip back is needed by the repeat loop, which starts from an outpost, and by the
    staging flow, which ends in Embark Beach so the next run starts from a staged
    position. A queue also needs it between entries, because the next Prepare travels
    from an outpost; only the last entry can stay in the map it cleared.
    """
    children: list[BehaviorTree] = [_action('RecordRunCompletion', _mark_run_completed)]
    if vanquish_queue:
        needs_outpost = bool(loop_runs or take_zquest or not is_last_queue_entry)
    else:
        needs_outpost = bool(loop_runs or take_zquest)
    if needs_outpost:
        children.append(
            BT.Resign(
                wait_for_map_load=True,
                target_map_id=definition.outpost_id,
                multi_account=True,
                log=True,
            )
        )
    return BT.Sequence(
        name=f'Complete:{definition.map_name}',
        children=children,
    )


def _isolation_enabled() -> bool:
    """Whether the botting tree isolates this account from the wider group.

    Mirrors the `Account Isolation` checkbox of the botting tree UI. While it is
    on, the shared-memory gate only delivers messages between accounts that share
    a party or an isolation group, so a party that does not exist yet cannot be
    formed over the bus.
    """
    tree = botting_tree
    if tree is None:
        return False
    try:
        return bool(tree.IsIsolationEnabled())
    except Exception:
        return False


def _party_plan_for_current_map() -> list[str]:
    """The configured invite list for the outpost the party is standing in.

    The outpost decides the party size, and the run only learns which outpost that is
    after it travels, so this is read when the node executes rather than when the planner
    is built. A size with no configured plan returns nothing, and the caller falls back to
    inviting every account on the map.
    """
    try:
        limit = int(Map.GetMaxPartySize() or 0)
    except Exception:
        return []
    return [entry for entry in _party_plans.get(limit, []) if entry]


def _build_hero_load(hero_ids: Sequence[int]) -> BehaviorTree:
    """Fill the plan's hero slots with this account's own heroes.

    `LoadParty` is the owner: leader-only, outpost-only, and it skips heroes the party
    already holds. `clear_existing` is not optional here -- the run's own `LeaveParty`
    kicks players, not heroes, so without it a queue would carry the previous map's
    heroes into the next outpost and eat the free slots.

    There is no unlock query, so the step verifies what the party actually received and
    logs the difference instead of assuming the add worked.
    """
    expected = list(dict.fromkeys(int(hero_id) for hero_id in hero_ids if int(hero_id) > 0))

    def _verify() -> BehaviorTree.NodeState:
        present: set[int] = set()
        for hero in GLOBAL_CACHE.Party.GetHeroes() or []:
            raw_id = getattr(hero, 'hero_id', 0)
            get_id = getattr(raw_id, 'GetID', None)
            raw_value: object = get_id() if callable(get_id) else raw_id
            if not isinstance(raw_value, (int, float, str)):
                continue
            try:
                hero_id = int(raw_value)
            except (TypeError, ValueError):
                continue
            if hero_id > 0:
                present.add(hero_id)
        missing = [hero_id for hero_id in expected if hero_id not in present]
        if missing:
            names = ', '.join(f'{_hero_label(hero_id)} ({hero_id})' for hero_id in missing)
            PySystem.Console.Log(
                MODULE_NAME,
                f'Party heroes not added: {names}. Not unlocked on this account, or the '
                'party had no free slot for them.',
                PySystem.Console.MessageType.Warning,
            )
        return BehaviorTree.NodeState.SUCCESS

    return BT.Sequence(
        name='LoadPlanHeroes',
        children=[
            RoutinesBT.Party.LoadParty(
                hero_ids=expected,
                clear_existing=True,
                require_outpost=True,
                log=True,
            ),
            _action('VerifyPlanHeroes', _verify),
        ],
    )


def _invite_accepts_only_emails() -> bool:
    """Whether the loaded library's invite takes a recipient list.

    `InviteAllAccounts` gained `only_emails` for the party plans. A client keeps the
    library it imported at injection, so a widget reload can find the older signature;
    the plan then stands down instead of raising inside the tree, where a failure would
    make the planner restart the step on every tick.
    """
    try:
        parameters = inspect.signature(RoutinesBT.Multibox.InviteAllAccounts).parameters
    except (TypeError, ValueError):
        return False
    return 'only_emails' in parameters


_INVITE_ACCEPTS_ONLY_EMAILS = _invite_accepts_only_emails()
_PLAN_FALLBACK_LOGGED = False


def _accounts_outside_plan(plan: Sequence[str]) -> list[str]:
    """Visible accounts this run will not invite, this client excluded.

    They took the signpost quest along with everyone else and would never run it. The main
    account is the only client that runs this widget, so it is the one that knows both ends
    of the comparison and can drop those quests on their behalf.
    """
    participants = {str(email or '').strip() for email in plan}
    sender = str(Player.GetAccountEmail() or '').strip()
    outsiders: list[str] = []
    for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
        email = str(getattr(account, 'AccountEmail', '') or '').strip()
        if not email or email == sender or email in participants:
            continue
        outsiders.append(email)
    return outsiders


def _build_party_from_plan_or_all(_node: BehaviorTree.Node) -> BehaviorTree:
    """The party tree for this outpost, shared by the form and the rebuild steps.

    With a plan for this outpost's size, the same three owners the plain flow uses are
    narrowed to it: `CreateParty` still leaves the group (multibox_invite=False), the
    summon and the invite take `only_emails`, and this account loads the heroes. Without
    a plan the original `CreateParty(multibox_invite=True)` runs, so an untouched tab
    behaves exactly as before.

    Skipped when `Account Isolation` is enabled: the shared-memory gate refuses messages
    between accounts that are not in the same party or isolation group, so with no party
    yet the summon and invite would be dropped while the local `LeaveParty` still
    disbanded whatever was left.
    """
    if _isolation_enabled():
        return BT.Succeeder('Party Skipped: Account Isolation')

    plan = _party_plan_for_current_map()
    if not plan:
        return BT.CreateParty(
            multibox_invite=True,
            timeout_ms=REMOTE_PARTY_TIMEOUT_MS,
            poll_interval_ms=100,
            log=True,
        )

    hero_ids, plan_emails = _split_plan(plan)

    global _PLAN_FALLBACK_LOGGED
    if plan_emails and not _INVITE_ACCEPTS_ONLY_EMAILS:
        if not _PLAN_FALLBACK_LOGGED:
            _PLAN_FALLBACK_LOGGED = True
            PySystem.Console.Log(
                MODULE_NAME,
                'The loaded library predates InviteAllAccounts(only_emails): the party '
                'plan stands down and every account on the map is invited, as before. '
                'Restart the client to apply the plan.',
                PySystem.Console.MessageType.Warning,
            )
        return BT.CreateParty(
            multibox_invite=True,
            timeout_ms=REMOTE_PARTY_TIMEOUT_MS,
            poll_interval_ms=100,
            log=True,
        )

    children: list[BehaviorTree] = []

    # Everyone took the signpost quest, so the accounts this plan leaves out hold one they
    # will never run. Three of those and the signpost stops handing out new ones, silently:
    # at the limit it answers with the generic "quest still active" line. The main account
    # withdraws them through the shared command, best effort -- housekeeping must never
    # fail the vanquish.
    outsiders = _accounts_outside_plan(plan_emails)
    if _active_vanquish_quest_id > 0 and outsiders:
        children.append(
            BT.Selector(
                name='QuestCleanupBestEffort',
                children=[
                    RoutinesBT.Shared.SendAndWait(
                        command=SharedCommandType.AbandonQuest,
                        params=(float(_active_vanquish_quest_id), 0.0, 0.0, 0.0),
                        recipients=outsiders,
                        include_self=False,
                        refs_blackboard_key='quest_cleanup_refs',
                        timeout_ms=ZQUEST_MESSAGE_TIMEOUT_MS,
                        log=True,
                    ),
                    BT.Succeeder('QuestCleanupSkipped'),
                ],
            )
        )

    # Parked wherever the run ends: an account this plan leaves out would otherwise be left
    # in whichever outpost it was last summoned to. Fire-and-forget, same as the reward
    # step's own guild hall travel.
    if outsiders:
        children.append(
            BT.Selector(
                name='OutsidersToGuildHallBestEffort',
                children=[
                    RoutinesBT.Shared.SendCommand(
                        command=SharedCommandType.TravelToGuildHall,
                        recipients=outsiders,
                        include_self=False,
                        refs_blackboard_key='outsider_gh_refs',
                        log=True,
                    ),
                    BT.Succeeder('GuildHallTravelSkipped'),
                ],
            )
        )

    children.append(BT.CreateParty(multibox_invite=False, log=True))
    if plan_emails:
        children.append(
            RoutinesBT.Multibox.SummonAllAccounts(
                only_emails=plan_emails,
                timeout_ms=REMOTE_PARTY_TIMEOUT_MS,
                poll_interval_ms=100,
                log=True,
            )
        )
        children.append(
            RoutinesBT.Multibox.InviteAllAccounts(
                only_emails=plan_emails,
                timeout_ms=REMOTE_PARTY_TIMEOUT_MS,
                poll_interval_ms=100,
                log=True,
            )
        )
    if hero_ids:
        children.append(_build_hero_load(hero_ids))
    return BT.Sequence(name='Party From Plan', children=children)


def _build_form_party() -> BehaviorTree:
    """Form the party for the outpost the run starts in, or for its plan."""
    return BT.Subtree(name='Form Party', subtree_fn=_build_party_from_plan_or_all)


def _build_disband_for_travel() -> BehaviorTree:
    """Leave the party before the run travels to the outpost.

    `BT.Sequence(map_id_or_name=...)` prepends a travel node to the Prepare step, so the
    travel happens before any child of that sequence runs; a party larger than the
    destination allows is refused there and the step times out waiting for the map. This
    step runs before Prepare for exactly that reason: the leader travels alone and the
    rebuild at the outpost forms the party its size allows.

    `CreateParty(multibox_invite=False)` is the owning wrapper's leave flow: it drops
    players and heroes without summoning or inviting anyone.
    """
    return BT.CreateParty(multibox_invite=False, log=True)


def _build_party_rebuild() -> BehaviorTree:
    """Rebuild the group at the outpost the run just travelled to.

    The plan belongs to the outpost's party size and the planner was built before the run
    knew which outpost that is, so it is resolved when this node executes. Same owners
    and same fallback as `Form Party`.
    """
    return BT.Subtree(name='Party Rebuild', subtree_fn=_build_party_from_plan_or_all)


def _route_steps(
    definition: VanquishDefinition,
    suffix: str = '',
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Points and actions of one route, named so a queued plan stays unique.

    The planner restarts steps by name, so a queue that repeats the same route steps
    for several maps has to carry the map in every name. `suffix` is empty for a
    single-map run, which keeps the names that run has always used.
    """
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = []

    point_number = 0
    action_number = 0
    path_items: list[tuple[str, object]] = []
    if _is_plain_path(definition.vanquish_path):
        path_items.append(('path', definition.vanquish_path))
    else:
        for segment in definition.vanquish_path:
            path_items.extend(_iter_segment_items(segment))

    for key, value in path_items:
        if key == 'path':
            points = _coordinate_path(value, 'vanquish path')
            for point in points:
                point_number += 1
                current_point_number = point_number
                steps.append(
                    (
                        f'Point {current_point_number}{suffix}',
                        lambda definition=definition, point=point, point_number=current_point_number: _build_forward_point(
                            definition,
                            point,
                            point_number,
                        ),
                    )
                )
            continue

        action_number += 1
        current_action_number = action_number
        steps.append(
            (
                f'Action {current_action_number}: {key}{suffix}',
                lambda definition=definition, key=key, value=value, action_number=current_action_number: _build_forward_action(
                    definition,
                    key,
                    value,
                    action_number,
                ),
            )
        )

    return steps


def _staging_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """The ZQuest staging pair: take the quest first, claim the reward at the end.

    Both plans use it -- one map or a queue -- because the quest is taken once and the
    reward is claimed once, whatever the plan walks in between.
    """
    if not take_zquest:
        return []
    return [
        (
            'Take ZQuest',
            lambda: _build_zquest_staging(),
        ),
    ]


def _reward_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Claim the staged reward; see `_staging_steps`."""
    if not take_zquest:
        return []
    return [
        (
            'Take ZQuest Reward',
            lambda: _build_zquest_reward(),
        ),
    ]


def _party_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """The party and staging steps, which only exist for the staging flow.

    Without staging there is nothing to gather for and nothing to drop first: the
    preparation travels alone and its rebuild leaves whatever the leader carried in, so the
    run starts at `Prepare`.

    With automatic handling the group gathers at the Great Temple of Balthazar instead: the
    leader drops whatever party it carried, travels alone to the temple and the summon forms
    the party there, where eight accounts fit and the reward NPC lives.
    """
    if not take_zquest:
        return []
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = []
    if automatic_zquest:
        # Distinct names on purpose: the planner restarts a failed step by name, so two
        # steps called "Leave Party" would be indistinguishable.
        steps.append(('Leave Party (start)', _build_disband_for_travel))
        steps.append(('Travel to GToB', _build_travel_to_great_temple))
    steps.extend(
        [
            ('Form Party', _build_form_party),
            *_staging_steps(),
            ('Leave Party', _build_disband_for_travel),
        ]
    )
    return steps


def _build_travel_to_great_temple() -> BehaviorTree:
    """Travel to the Great Temple of Balthazar, where the automatic run gathers."""

    return _build_travel_to_map(GREAT_TEMPLE_MAP_ID, 'GreatTempleOfBalthazar')


def get_execution_steps(
    definition: VanquishDefinition,
    *,
    without_staging: bool = False,
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Steps for one map, from the party gather to the reward claim.

    `without_staging` builds the plan for a run already staged: the automatic ZQuest
    swap replaces the running planner once the signpost quest named the map, and the
    party is already formed with the quest taken.
    """
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = (
        [] if without_staging else _party_steps()
    )
    if not without_staging and take_zquest:
        # The signpost decides the map, so the route cannot be planned before the quest
        # is read: this step names the area and asks the loop to install that plan.
        steps.append(('Resolve ZQuest', _build_auto_zquest_resolver))
    steps.append(
        (
            f'Prepare {definition.map_name}',
            lambda definition=definition: _build_run_preparation(definition),
        )
    )
    steps.extend(_route_steps(definition))
    steps.extend(
        [
            (
                'Cleanup sweeps',
                lambda definition=definition: _build_cleanup_sweeps(definition),
            ),
            (
                'Complete and return',
                lambda definition=definition: _build_run_completion(definition),
            ),
        ]
    )
    steps.extend(_reward_steps())
    return steps


def _queue_definitions() -> list[VanquishDefinition]:
    """Definitions for the queue, in order, one per route map.

    Two pack files can describe the same map, and a repeated route map would produce
    duplicate planner step names, which is exactly what the restart-by-name logic
    cannot tell apart.
    """
    definitions: list[VanquishDefinition] = []
    seen: set[int] = set()
    for region, map_name in vanquish_queue:
        definition = load_definition(region, map_name)
        route_map_id = int(definition.explorable_id or definition.outpost_id)
        if route_map_id in seen:
            continue
        seen.add(route_map_id)
        definitions.append(definition)
    if not definitions:
        raise ValueError('The vanquish queue is empty: add at least one map in Config.')
    return definitions


def _queue_entry_steps(
    definition: VanquishDefinition,
    is_last_queue_entry: bool,
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Prepare, walk, sweep and complete one queued map.

    Every step carries the map name: the queue repeats the same four steps per entry
    and the planner restarts steps by name, so two entries cannot share one.
    """
    suffix = f' (map {int(definition.explorable_id or definition.outpost_id)})'
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        (
            f'Leave Party {definition.map_name}',
            _build_disband_for_travel,
        ),
        (
            f'Prepare {definition.map_name}',
            lambda definition=definition: _build_run_preparation(definition),
        )
    ]
    steps.extend(_route_steps(definition, suffix))
    steps.append(
        (
            f'Cleanup sweeps {definition.map_name}',
            lambda definition=definition: _build_cleanup_sweeps(definition),
        )
    )
    steps.append(
        (
            f'Complete and return {definition.map_name}',
            lambda definition=definition, is_last_queue_entry=is_last_queue_entry: _build_run_completion(
                definition,
                is_last_queue_entry,
            ),
        )
    )
    return steps


def get_queue_execution_steps(
    definitions: Sequence[VanquishDefinition],
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """One plan for the whole queue: party, staging, one vanquish per entry, reward."""
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = _party_steps()
    last_index = len(definitions) - 1
    for index, definition in enumerate(definitions):
        steps.extend(
            _queue_entry_steps(
                definition,
                is_last_queue_entry=index == last_index,
            )
        )
    steps.extend(_reward_steps())
    return steps


def _configure_upkeep(tree: BottingTree) -> None:
    """Push the run configuration and the consumable upkeep service.

    Called once at creation and again whenever a consumables toggle changes;
    `ConfigureUpkeep` only replaces the upkeep trees, so it does not disturb a
    running planner (the same runtime-reconfigure pattern the Reputation Farmer
    and Shards Of Orr BTs use).
    """
    tree.Config.ConfigureUpkeep(
        # The tree owns this switch: its Settings tab has the `Looting` checkbox that calls
        # `SetLootingEnabled`. Re-pushing a value from here would silently undo that choice
        # every time the upkeep is reconfigured, so the current state is passed through.
        looting_enabled=bool(tree.looting_enabled),
        resurrection_scroll=False,
        enable_party_wipe_recovery=True,
        heroai_state_logging=True,
        heroai_state_log_interval_ms=5000,
        consumable_upkeeps=_enabled_consumable_upkeeps(),
    )


def ensure_botting_tree() -> BottingTree:
    global botting_tree
    global last_load_error
    global loaded_region_index
    global loaded_map_index

    if botting_tree is None:
        # A filled queue owns the plan shape; an empty one runs the selected map.
        if _swap_build_without_staging:
            steps = get_execution_steps(load_selected_definition(), without_staging=True)
        elif vanquish_queue:
            steps = get_queue_execution_steps(_queue_definitions())
        else:
            steps = get_execution_steps(load_selected_definition())
        last_load_error = ''
        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=steps,
            routine_name='PyQuishAISequence',
            repeat=loop_runs,
            reset=False,
            multi_account=True,
            configure_fn=_configure_upkeep,
        )
        botting_tree.UI.override_draw_help(_draw_help)
        loaded_region_index = region_index
        loaded_map_index = map_index

    return botting_tree


def _request_rebuild() -> None:
    global pending_rebuild
    pending_rebuild = True


def _request_bot_stop() -> BehaviorTree.NodeState:
    """Ask the widget loop to stop the bot and keep the step alive until it does.

    Returning RUNNING instead of failing is deliberate: a failure would make the
    planner restart the current named step, and the stop has to run outside the
    tree tick so `BottingTree.Stop` can reset the tree and restore the account
    state safely.
    """
    global _stop_after_sweeps
    _stop_after_sweeps = True
    return BehaviorTree.NodeState.RUNNING


def _apply_pending_stop() -> None:
    """Stop the bot when the tree requested it, outside of the tree tick."""
    global _stop_after_sweeps
    if not _stop_after_sweeps:
        return
    _stop_after_sweeps = False
    if botting_tree is None:
        return
    botting_tree.Stop()
    PySystem.Console.Log(
        MODULE_NAME,
        'Vanquish incomplete after both cleanup sweeps. Bot stopped.',
        PySystem.Console.MessageType.Warning,
    )


def _apply_pending_planner_swap() -> None:
    """Install the plan for the map the signpost quest named.

    Runs from the widget loop, after the tick that resolved the map: the running planner
    must not be mutated from inside one of its own nodes. The tree is stopped and rebuilt
    without the staging steps -- the party is already formed and the quest already taken --
    and started again at `Prepare` for the resolved map.
    """
    global _pending_planner_swap
    global _swap_build_without_staging
    global _swap_start_pending
    global pending_rebuild

    if not _pending_planner_swap:
        return
    if _auto_definition is None:
        _pending_planner_swap = False
        return
    if botting_tree is not None and botting_tree.IsStarted():
        botting_tree.Stop()
    _swap_build_without_staging = True
    _swap_start_pending = True
    pending_rebuild = True
    _pending_planner_swap = False


def _apply_pending_rebuild() -> None:
    global botting_tree
    global pending_rebuild
    global last_load_error
    global region_index
    global map_index
    global _swap_build_without_staging
    global _swap_start_pending

    if not pending_rebuild:
        return
    if botting_tree is not None and botting_tree.IsStarted():
        return

    previous_tree = botting_tree
    attempted_region = _selected_region()
    attempted_map = _selected_map()
    if previous_tree is not None:
        previous_tree.Stop()
    botting_tree = None
    pending_rebuild = False

    try:
        ensure_botting_tree()
    except Exception as error:
        botting_tree = previous_tree
        region_index = loaded_region_index
        map_index = loaded_map_index
        _swap_build_without_staging = False
        _swap_start_pending = False
        last_load_error = (
            f'{attempted_region}/{attempted_map}: {error}'
        )
        PySystem.Console.Log(
            MODULE_NAME,
            (
                f'Failed to load {attempted_region}/{attempted_map}: {error}. '
                'The previous map selection was restored.'
            ),
            PySystem.Console.MessageType.Error,
        )
        return

    _swap_build_without_staging = False
    if _swap_start_pending:
        _swap_start_pending = False
        if botting_tree is not None:
            botting_tree.Start()


def _build_travel_to_map(map_id: int, label: str) -> BehaviorTree:
    """Travel to a map, in a random low-traffic district, through the library.

    Shared by the staging travel, the reward travel and the approach to the
    vanquish outpost. `BT.Travel` with `random_travel` is the library's own
    version of this: it skips the trip when the map is already current, picks the
    district from the same four low-traffic channels this bot used to spell out,
    and waits for the map to load. Travel is local: a formed party travels with
    its leader, and broadcasting a TravelToMap command per follower would fight
    the party travel.
    """

    if map_id <= 0:
        return BT.Succeeder(name=f'No{label}Travel')

    return BT.Travel(
        target_map_id=map_id,
        random_travel=True,
        log=True,
    )


def _nearest_living_agent(
    position: tuple[float, float],
    *,
    name_filter: str = '',
    max_distance: float = 0.0,
) -> tuple[int, tuple[float, float]]:
    """Nearest living, non-player agent to a point, as (agent_id, xy).

    Players are excluded so a party member standing on the spot cannot be picked
    instead of the NPC. Names come from `Agent.GetNameByID`, which returns an
    empty string until the client has decoded the name, hence the retry gate the
    callers wrap around this.
    """
    player_id = int(Player.GetAgentID() or 0)
    best_id = 0
    best_position = (0.0, 0.0)
    best_distance = 0.0

    for agent_id in AgentArray.GetAgentArray():
        if agent_id == player_id or not Agent.IsLiving(agent_id):
            continue
        if Agent.IsPlayer(agent_id):
            continue
        if name_filter:
            name = str(Agent.GetNameByID(agent_id) or '')
            if name_filter not in name.lower():
                continue
        x, y = Agent.GetXY(agent_id)
        distance = math.hypot(x - position[0], y - position[1])
        if max_distance > 0.0 and distance > max_distance:
            continue
        if best_id == 0 or distance < best_distance:
            best_id = int(agent_id)
            best_position = (float(x), float(y))
            best_distance = distance
    return best_id, best_position


def _leader_anchor() -> tuple[float, float]:
    """Leader position, falling back to the staging anchor when it cannot be read.

    `Player.GetXY` is the only source that reflects where the party actually is;
    the staging anchor is the last resort for the frames where the map data is not
    ready yet, so the resolver always has a usable reference.
    """
    try:
        position = Player.GetXY()
        if position:
            return float(position[0]), float(position[1])
    except Exception:
        pass
    return VANQUISH_SIGNPOST


def _resolve_vanquish_signpost() -> tuple[int, tuple[float, float]]:
    """Nearest 'Zaishen Vanquish' signpost to the leader.

    Embark Beach holds several signposts, so the name alone does not pick one. The
    closest to the leader is the one the party is actually going to walk to,
    whichever side of the outpost it spawned on; a fixed anchor assumed one side.
    The anchor stays as the reference for the frames where the position cannot be
    read yet.
    """
    return _nearest_living_agent(_leader_anchor(), name_filter=ZQUEST_SIGNPOST_NAME)


def _resolve_reward_npc() -> tuple[int, tuple[float, float]]:
    """Reward NPC in the Great Temple of Balthazar, resolved by its name.

    "Zehnchu [Zaishen Challenge]" is a single NPC standing among others, so the
    name is the identity and no distance filter is needed; `Agent.GetNameByID`
    may return an empty string until the client decodes it, which is what the
    caller's retry gate is for.
    """
    return _nearest_living_agent(ZQUEST_REWARD_NPC, name_filter=ZQUEST_REWARD_NPC_NAME)


class MultiboxDialogSpec(NamedTuple):
    """Everything one multibox autodialog step needs."""

    button: int
    fallback_point: tuple[float, float]
    agent_key: str
    refs_key: str
    resolve: Callable[[], tuple[int, tuple[float, float]]]


_SIGNPOST_DIALOG = MultiboxDialogSpec(
    button=ZQUEST_DIALOG_BUTTON,
    fallback_point=VANQUISH_SIGNPOST,
    agent_key='zquest_signpost_agent_id',
    refs_key='zquest_dialog_refs',
    resolve=_resolve_vanquish_signpost,
)

_REWARD_DIALOG = MultiboxDialogSpec(
    button=ZQUEST_DIALOG_BUTTON,
    fallback_point=ZQUEST_REWARD_NPC,
    agent_key='zquest_reward_agent_id',
    refs_key='zquest_reward_refs',
    resolve=_resolve_reward_npc,
)


def _build_multibox_dialog(spec: MultiboxDialogSpec) -> BehaviorTree:
    """Resolve an agent, fan the dialog out and wait for every account.

    The command goes to every account, this client included, so one handler does
    all the work: it walks to the agent, interacts by id and presses the button.
    Nothing runs locally in parallel, which is why the leader behaves exactly
    like the rest. When the agent cannot be resolved the point-based node takes
    over and fans out the same dialog after walking there. Confirmation is a
    message-dispatch wait, so it only proves each handler finished, not that the
    game accepted the dialog.
    """

    def _resolve(node: BehaviorTree.Node) -> bool:
        agent_id = int(spec.resolve()[0] or 0)
        node.blackboard[spec.agent_key] = agent_id
        return agent_id > 0

    def _resolved_branch(node: BehaviorTree.Node) -> BehaviorTree:
        agent_id = int(node.blackboard.get(spec.agent_key, 0) or 0)
        if agent_id <= 0:
            return _condition('DialogAgentMissing', lambda: False)
        return BT.Sequence(
            name='DispatchAndWaitDialog',
            children=[
                BT.Subtree(name='DispatchDialog', subtree_fn=_dispatch),
                BT.Subtree(name='WaitDialogs', subtree_fn=_wait),
            ],
        )

    def _fallback_branch(node: BehaviorTree.Node) -> BehaviorTree:
        agent_id = int(node.blackboard.get(spec.agent_key, 0) or 0)
        if agent_id > 0:
            return _condition('DialogAgentAlreadyResolved', lambda: False)
        return BT.TargetNearestAndAutoDialog(
            spec.fallback_point,
            buttons=spec.button,
            multi_account=True,
            log=True,
        )

    def _dispatch(node: BehaviorTree.Node) -> BehaviorTree:
        agent_id = int(node.blackboard.get(spec.agent_key, 0) or 0)
        if agent_id <= 0:
            return BT.Succeeder('DialogDispatchSkipped')
        return RoutinesBT.Shared.SendCommand(
            command=SharedCommandType.TakeDialogWithTarget,
            params=(float(agent_id), float(spec.button), 0.0, 0.0),
            include_self=True,
            refs_blackboard_key=spec.refs_key,
            log=True,
        )

    def _wait(_node: BehaviorTree.Node) -> BehaviorTree:
        return RoutinesBT.Shared.WaitCommandDispatch(
            command=SharedCommandType.TakeDialogWithTarget,
            refs_blackboard_key=spec.refs_key,
            timeout_ms=ZQUEST_DIALOG_TIMEOUT_MS,
            poll_interval_ms=250,
            log=True,
        )

    return BT.Sequence(
        name='MultiboxDialog',
        children=[
            BT.Selector(
                name='FindDialogAgent',
                children=[
                    BehaviorTree(
                        BehaviorTree.WaitUntilNode(
                            name='WaitForDialogAgent',
                            condition_fn=_resolve,
                            throttle_interval_ms=250,
                            timeout_ms=ZQUEST_AGENT_WAIT_MS,
                        )
                    ),
                    BT.Succeeder('DialogAgentNotVisibleYet'),
                ],
            ),
            BT.Selector(
                name='DialogPath',
                children=[
                    BT.Subtree(name='ResolvedDialog', subtree_fn=_resolved_branch),
                    BT.Subtree(name='FallbackDialog', subtree_fn=_fallback_branch),
                ],
            ),
            BT.Wait(duration_ms=ZQUEST_DIALOG_SETTLE_MS),
        ],
    )


# region Automatic ZQuest: reading the map out of the signpost quest


def _strip_quest_markup(text: str) -> str:
    """Quest text without the client's markup and control characters.

    Two kinds of noise show up in the strings the client returns: colour tags like
    `<c=@Quest>` and unresolved substitution markers like the `{s}` the vanquish objective
    can carry at the very start. Both are dropped, otherwise the text never begins with the
    verb the parser looks for.
    """
    plain: list[str] = []
    angle = 0
    brace = 0
    for character in text:
        if character == '<':
            angle += 1
            continue
        if character == '>' and angle:
            angle -= 1
            continue
        if character == '{':
            brace += 1
            continue
        if character == '}' and brace:
            brace -= 1
            continue
        if angle or brace:
            continue
        plain.append(character if character.isprintable() else ' ')
    return ' '.join(''.join(plain).split())


def _objective_area(objectives: str) -> tuple[str, str]:
    """(area, location) named by a vanquish objective.

    Objectives read `Clear <area> near <outpost> of all enemies in hard mode.` or
    `Clear <area> in <region> of all enemies in hard mode.`. The area is what is left after
    the verb, once the mode clause and the location clause are cut away: `Clear the
    Floodplain of Mahnkelon in Kourna of all enemies in hard mode.` yields (`the Floodplain
    of Mahnkelon`, `Kourna`). Returns two empty strings when the text is not a vanquish
    objective.
    """
    text = _strip_quest_markup(objectives or '')
    lowered = text.lower()
    for verb in ('clear ', 'vanquish '):
        if lowered.startswith(verb):
            rest = text[len(verb):]
            rest_lowered = lowered[len(verb):]
            break
    else:
        return '', ''

    # The mode clause sits at the end and must go first: `in hard mode` is also a
    # location-looking phrase and would otherwise be taken as the area's location.
    for marker in (' of all enemies', ' in hard mode', ' in normal mode'):
        position = rest_lowered.find(marker)
        if position >= 0:
            rest = rest[:position]
            rest_lowered = rest_lowered[:position]

    area = rest
    location = ''
    for marker in (' near ', ' in '):
        position = rest_lowered.find(marker)
        if position >= 0:
            area = rest[:position]
            location = rest[position + len(marker):]
            break
    return area.strip(), location.strip()


def _area_key(text: str) -> str:
    """Comparison key for an area or region name.

    Map files are named without spaces (`PongmeiValley`, `TheAlkaliPan`) while the objective
    has them and often carries a leading article, so the key drops everything but letters
    and digits and then the article.
    """
    key = ''.join(character for character in text.lower() if character.isalnum())
    if key.startswith('the'):
        key = key[3:]
    return key


def _region_matches_hint(region: str, location: str) -> bool:
    """Whether a catalog region answers the location clause of the objective."""
    hint = _area_key(location)
    if not hint:
        return False
    region_key = _area_key(region.replace('_', ' '))
    return hint in region_key or region_key in hint


# Map files whose name differs from the in-game area name. Both the wiki and the client
# spell this one `Tahnnakai Temple`; the file drops an `a`, so the day it comes up the area
# would never match.
_MAP_FILE_ALIASES: dict[str, tuple[str, str]] = {
    'tahnnakaitemple': ('Factions_KainengCity', 'TahnnakiTemple'),
}


def _match_map_key(area_key: str, location: str = '') -> tuple[str, str]:
    """Catalog (region, map) whose name matches the area, most specific first.

    Tiers: equality, map name ending with the area, area ending with the map name,
    containment. A tier that names several maps is narrowed by the location clause when the
    objective has one, which is what separates the two `DeldrimorBowl` entries. Anything
    still ambiguous is reported as no match: guessing would run the wrong route.
    """
    if not area_key:
        return '', ''
    alias = _MAP_FILE_ALIASES.get(area_key)
    if alias and alias[1] in MAP_CATALOG.get(alias[0], ()):
        return alias
    pairs = [
        (region, map_name)
        for region, maps in MAP_CATALOG.items()
        for map_name in maps
    ]
    tiers: tuple[Callable[[str], bool], ...] = (
        lambda key: key == area_key,
        lambda key: key.endswith(area_key),
        lambda key: area_key.endswith(key),
        lambda key: area_key in key or key in area_key,
    )
    for matches in tiers:
        found = [pair for pair in pairs if matches(_area_key(pair[1]))]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            hinted = [pair for pair in found if _region_matches_hint(pair[0], location)]
            if len(hinted) == 1:
                return hinted[0]
            # The map pack can hold one area twice under different region folders
            # (`DeldrimorBowl`). Those entries describe the same area, so the first one wins
            # instead of stopping the run over a data duplication.
            if len({pair[1] for pair in found}) == 1:
                return sorted(found)[0]
            return '', ''
    return '', ''


def _resolve_map_from_text(text: str) -> tuple[str, str]:
    """Catalog (region, map) named by a vanquish objective or description."""
    area, location = _objective_area(text)
    if not area:
        return '', ''
    return _match_map_key(_area_key(area), location)


def _resolve_map_from_quest_name(name: str) -> tuple[str, str]:
    """Catalog (region, map) named by a quest title, the last fallback source."""
    text = _strip_quest_markup(name or '')
    if ':' in text:
        text = text.rsplit(':', 1)[-1]
    return _match_map_key(_area_key(_objective_area(text)[0] or text))


def _active_quest_id() -> int:
    """The active quest id, or 0.

    Only the active quest is read, never the log. `RequestQuestInfo` is what the client uses
    to select a quest, so asking for the text of every logged quest walks the quest tracker
    through unrelated entries: the run ends up resolving a map, and switching the client,
    for a quest the party is not doing.
    """
    try:
        return int(GLOBAL_CACHE.Quest.GetActiveQuest() or 0)
    except Exception:
        return 0


def _quest_text_value(raw: object) -> str:
    """Client quest string, minus the decoder's failure sentinel.

    The async decoders answer `Timeout` when the text has not arrived yet; the rest of the
    repo treats it as a retry signal, never as text. Returning '' keeps the poll going
    instead of trying to match an area called "Timeout".
    """
    text = str(raw or '')
    return '' if text.strip().lower() == 'timeout' else text


def _read_quest_texts(quest_id: int, request: bool, request_info: bool = False) -> tuple[str, str, str]:
    """(objectives, description, name) for a quest, empty while not ready.

    The vanquish objective is the string that names the area (`Clear Pongmei Valley near
    Kaineng City of all enemies in hard mode.`), so it is the primary source; the
    description is only a fallback and the title the last resort.

    `request_info` asks the client for the quest record itself, once per quest: the per-field
    decoders answer with the `Timeout` sentinel when the record was never requested, which
    is what the account quest cache does before it reads a field.
    """
    if request_info:
        GLOBAL_CACHE.Quest.RequestQuestInfo(quest_id)
    if request:
        GLOBAL_CACHE.Quest.RequestQuestObjectives(quest_id)
        GLOBAL_CACHE.Quest.RequestQuestDescription(quest_id)
        GLOBAL_CACHE.Quest.RequestQuestName(quest_id)
    objectives = ''
    if GLOBAL_CACHE.Quest.IsQuestObjectivesReady(quest_id):
        objectives = _quest_text_value(GLOBAL_CACHE.Quest.GetQuestObjectives(quest_id))
    description = ''
    if GLOBAL_CACHE.Quest.IsQuestDescriptionReady(quest_id):
        description = _quest_text_value(GLOBAL_CACHE.Quest.GetQuestDescription(quest_id))
    name = ''
    if GLOBAL_CACHE.Quest.IsQuestNameReady(quest_id):
        name = _quest_text_value(GLOBAL_CACHE.Quest.GetQuestName(quest_id))
    return objectives, description, name


def _select_map(region: str, map_name: str) -> None:
    """Point the combos at the resolved map so the UI and the plan agree."""
    global region_index
    global map_index
    if region in REGIONS:
        region_index = REGIONS.index(region)
    maps = MAP_CATALOG.get(region, ())
    if map_name in maps:
        map_index = maps.index(map_name)


def _now_ms() -> float:
    """Monotonic clock in milliseconds for the readiness deadline."""

    return time.monotonic() * 1000.0


def _build_auto_zquest_resolver() -> BehaviorTree:
    """Name the area from the vanquish quest the signpost just gave the party.

    The plan cannot be built before this runs: the route belongs to the map and the signpost
    picks the map. The step reads the objectives of the **active** quest -- never the quest
    log, because `RequestQuestInfo` selects the quest it describes and walking the log would
    leave the client tracking an unrelated one -- resolves the area against the map catalog
    and stores the definition, then asks the widget loop to install that plan.

    It never reports success while it is waiting: a completed pass stops the tree, and the
    swap has to happen with the tree still running, so the step stays RUNNING until the loop
    replaces it. The clock is capped, and when it runs out the step logs what it saw and
    reports success so the run ends instead of retrying a quest that will not resolve.
    """
    state: dict[str, float | str | bool] = {
        'deadline_ms': 0.0,
        'last_request_ms': 0.0,
        'last_text': '',
        'info_requested': False,
    }

    def _stop(message: str) -> BehaviorTree.NodeState:
        PySystem.Console.Log(MODULE_NAME, message, PySystem.Console.MessageType.Error)
        return BehaviorTree.NodeState.SUCCESS

    def _resolve() -> BehaviorTree.NodeState:
        global _auto_definition
        global _pending_planner_swap
        global _active_vanquish_quest_id

        if _auto_definition is not None and not _pending_planner_swap:
            # The swap clears the request; seeing the definition without it means the
            # planner was not replaced and this step would run forever.
            return _stop(
                'Automatic ZQuest: the map was resolved but the plan swap did not apply. '
                'Stopping instead of walking the wrong plan.'
            )

        now = _now_ms()
        if not state['deadline_ms']:
            state['deadline_ms'] = now + ZQUEST_QUEST_RESOLVE_TIMEOUT_MS

        request = now - float(state['last_request_ms']) >= ZQUEST_QUEST_TEXT_POLL_MS
        if request:
            state['last_request_ms'] = now

        quest_id = _active_quest_id()
        if quest_id > 0:
            request_info = not bool(state['info_requested'])
            if request_info:
                state['info_requested'] = True
            objectives, description, name = _read_quest_texts(quest_id, request, request_info)
            if objectives or description or name:
                state['last_text'] = objectives or description or name
            region, map_name = (
                _resolve_map_from_text(objectives)
                or _resolve_map_from_text(description)
                or _resolve_map_from_quest_name(name)
            )
            if region and map_name:
                definition = load_definition(region, map_name)
                _select_map(region, map_name)
                _auto_definition = definition
                # Kept for the party cleanup: the accounts the plan leaves out hold this
                # same quest and would never run it.
                _active_vanquish_quest_id = quest_id
                _pending_planner_swap = True
                PySystem.Console.Log(
                    MODULE_NAME,
                    (
                        f'Automatic ZQuest: quest {quest_id} names {region}/{map_name} '
                        f'("{state["last_text"]}"). Continuing at Prepare.'
                    ),
                    PySystem.Console.MessageType.Success,
                )
                return BehaviorTree.NodeState.RUNNING

        if now >= float(state['deadline_ms']):
            return _stop(
                'Automatic ZQuest: no map matched the active quest after '
                f'{ZQUEST_QUEST_RESOLVE_TIMEOUT_MS // 1000}s (active quest {quest_id}, '
                f'last read: "{state["last_text"] or "nothing"}"). '
                'Check the quest is in the log and that its area exists under '
                'Sources/aC_Scripts/PyQuishAI_maps.'
            )

        return BehaviorTree.NodeState.RUNNING

    return _action('ResolveZQuest', _resolve)


# endregion


def _build_zquest_staging() -> BehaviorTree:
    """Travel to Embark Beach and take the vanquish quest from the signpost.

    Runs before Prepare travels to the vanquish outpost. The step is only
    included when `take_zquest` is on, and the UI keeps that toggle off while the
    repeat loop is enabled.
    """
    return BT.Sequence(
        name='TakeZQuest',
        children=[
            _build_travel_to_map(EMBARK_BEACH_MAP_ID, 'EmbarkBeach'),
            _build_multibox_dialog(_SIGNPOST_DIALOG),
        ],
    )


def _build_leave_party_and_travel_gh() -> BehaviorTree:
    """Dissolve the party on every account and send them to the guild hall.

    Mirrors HeroAI's "Leave & Travel to GH" command: every account, this client
    included, receives LeaveParty and then TravelToGuildHall through its own
    Messaging widget. That means the leader needs the widget enabled as well; if
    it is off the leave is never acknowledged and the step fails after
    `ZQUEST_MESSAGE_TIMEOUT_MS`.

    The leave is awaited so every client is out of the party before the guild
    hall travel is dispatched. The travel itself is fire-and-forget: a map load
    takes longer than a message ack, and this is the last step of the plan.
    """

    def _remote_leave(_node: BehaviorTree.Node) -> BehaviorTree:
        return RoutinesBT.Shared.SendAndWait(
            command=SharedCommandType.LeaveParty,
            include_self=True,
            refs_blackboard_key='zquest_leave_refs',
            timeout_ms=ZQUEST_MESSAGE_TIMEOUT_MS,
            poll_interval_ms=250,
            log=True,
        )

    def _remote_travel(_node: BehaviorTree.Node) -> BehaviorTree:
        return RoutinesBT.Shared.SendCommand(
            command=SharedCommandType.TravelToGuildHall,
            include_self=True,
            refs_blackboard_key='zquest_gh_refs',
            log=True,
        )

    return BT.Sequence(
        name='LeavePartyAndTravelGH',
        children=[
            BT.Subtree(name='RemoteLeaveParty', subtree_fn=_remote_leave),
            BT.Subtree(name='RemoteTravelGH', subtree_fn=_remote_travel),
        ],
    )


def _build_zquest_reward() -> BehaviorTree:
    """Claim the quest reward in the Great Temple of Balthazar.

    Runs after the run completed and resigned, so the party travels from the
    vanquish outpost to the temple and claims the reward there. The dialog is
    fanned out like the signpost one: every account walks to the reward NPC, and
    the step only ends once all of them finished.
    """
    return BT.Sequence(
        name='ZQuestReward',
        children=[
            _build_travel_to_map(GREAT_TEMPLE_MAP_ID, 'GreatTempleOfBalthazar'),
            _build_multibox_dialog(_REWARD_DIALOG),
            _build_leave_party_and_travel_gh(),
        ],
    )
HERO_CHOICES: tuple[int, ...] = tuple(int(hero) for hero in HeroType if int(hero) > 0)


def _party_plan_candidates() -> list[tuple[str, str]]:
    """(email, label) for every other account this client can reach.

    Same shared-memory source the summon and invite nodes use, so the tab can only
    offer accounts the run is actually able to invite.
    """
    sender = str(Player.GetAccountEmail() or '')
    candidates: list[tuple[str, str]] = []
    try:
        accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
    except Exception:
        return candidates
    for account in accounts:
        email = str(getattr(account, 'AccountEmail', '') or '')
        if not email or email == sender:
            continue
        name = str(
            getattr(account, 'CharacterName', '')
            or getattr(getattr(account, 'AgentData', None), 'CharacterName', '')
            or ''
        )
        candidates.append((email, f'{name} ({email})' if name else email))
    candidates.sort(key=lambda entry: entry[1].lower())
    return candidates


def _draw_party_plan_column(size: int, options: Sequence[tuple[str, str]]) -> bool:
    """One party-size column: a dropdown per slot. Returns True when it changed.

    An entry already held by another slot of this column is not offered again: one party
    cannot hold the same alt or the same hero twice, and filtering the list is where that
    rule belongs -- the stored side drops repeats too, so a hand-edited INI cannot
    smuggle one in.
    """
    slots = max(0, size - 1)
    plan = _party_plans.setdefault(size, [])
    while len(plan) < slots:
        plan.append('')
    del plan[slots:]

    changed = False
    # A duplicate that got past the stored side could not be shown at all (the combo
    # refuses to offer it), so it is dropped instead of left invisible.
    seen: set[str] = set()
    for index in range(slots):
        entry = plan[index]
        if not entry:
            continue
        if entry in seen:
            plan[index] = ''
            changed = True
        else:
            seen.add(entry)

    for slot in range(slots):
        selected = plan[slot]
        taken = {entry for index, entry in enumerate(plan) if index != slot and entry}
        values: list[str] = ['']
        labels: list[str] = ['(none)']
        for value, label in options:
            if value in taken:
                continue
            values.append(value)
            labels.append(label)
        index = values.index(selected) if selected in values else 0
        new_index = PyImGui.combo(f'Slot {slot + 1}##partyplan{size}_{slot}', index, labels)
        if new_index != index:
            plan[slot] = values[new_index]
            changed = True
    return changed


def _draw_party_plan_tab() -> None:
    """Party tab: which alts and heroes each party size brings.

    Three columns, one per size the vanquish outposts offer. The run reads the column
    matching the outpost it travelled to, at run time, so the same config works for 4, 6
    and 8 player maps without switching anything. Heroes come from this account's own
    roster; an alt's heroes are never used.
    """
    tree = botting_tree
    locked = bool(tree is not None and tree.IsStarted())
    if locked:
        PyImGui.text_colored(
            'Stop the bot before changing the party plans.',
            (255, 190, 80, 255),
        )
    PyImGui.begin_disabled(locked)

    candidates = _party_plan_candidates()
    options: list[tuple[str, str]] = list(candidates)
    for hero_id in HERO_CHOICES:
        options.append((f'{HERO_PREFIX}{hero_id}', f'{_hero_label(hero_id)} (hero)'))

    # A stored account that is not visible right now (offline, or not sharing memory
    # yet) still belongs in the list: dropping it would leave the slot showing "(none)"
    # while the config keeps the value the run would use. Heroes are always listed, so
    # this only ever adds stale emails.
    known = {value for value, _label in options}
    for plan in _party_plans.values():
        for entry in plan:
            if entry and entry not in known:
                known.add(entry)
                options.append((entry, f'{entry} (not visible)'))

    PyImGui.text_wrapped(
        'Pick which alts and heroes each party size brings. The size comes from the '
        'vanquish outpost the run travels to: 4, 6 or 8. Heroes are added by this '
        'account, not by the alts. A size with every slot on "(none)" keeps the previous '
        'behaviour and invites every account already on the map.'
    )
    if not candidates:
        PyImGui.text_colored(
            'No other accounts visible in shared memory: only heroes are offered.',
            (255, 190, 80, 255),
        )
    PyImGui.separator()

    changed = False
    if PyImGui.begin_table(
        'pyquishai_party_plan',
        len(PARTY_SIZES),
        PyImGui.TableFlags.Borders | PyImGui.TableFlags.RowBg | PyImGui.TableFlags.SizingStretchSame,
    ):
        for size in PARTY_SIZES:
            PyImGui.table_setup_column(f'{size} Man')
        PyImGui.table_next_row()
        for column, size in enumerate(PARTY_SIZES):
            PyImGui.table_set_column_index(column)
            PyImGui.text(f'{size} Man')
            changed = _draw_party_plan_column(size, options) or changed
        PyImGui.end_table()

    if changed:
        _save_settings()
        _request_rebuild()
    PyImGui.end_disabled()


def _draw_config() -> None:
    global region_index
    global map_index
    global loop_runs
    global forward_clear_radius
    global reverse_clear_radius_1
    global reverse_clear_radius_2

    tree = botting_tree
    locked = bool(tree is not None and tree.IsStarted())
    PyImGui.text('Region and map')
    PyImGui.separator()
    if locked:
        PyImGui.text_colored('Stop the bot before changing the map.', (255, 190, 80, 255))

    PyImGui.begin_disabled(locked)
    new_region_index = PyImGui.combo('Region', region_index, list(REGIONS))
    if new_region_index != region_index:
        region_index = new_region_index
        map_index = 0
        _request_rebuild()

    maps = _selected_maps()
    map_index = max(0, min(map_index, len(maps) - 1))
    new_map_index = PyImGui.combo('Map', map_index, list(maps))
    if new_map_index != map_index:
        map_index = new_map_index
        _request_rebuild()
    PyImGui.separator()
    PyImGui.text('Vanquish queue')
    PyImGui.begin_disabled(automatic_zquest)
    if automatic_zquest:
        PyImGui.text_colored(
            'Automatic ZQuest names the maps; turn it off to queue them.',
            (255, 190, 80, 255),
        )
    if not vanquish_queue:
        PyImGui.text_disabled('Empty: the run uses the map above.')
    remove_index = -1
    for index, (entry_region, entry_map) in enumerate(vanquish_queue):
        PyImGui.text(f'{index + 1}. {entry_region}/{entry_map}')
        PyImGui.same_line(0, 8)
        if PyImGui.button(f'Remove##queue{index}'):
            remove_index = index
    if remove_index >= 0:
        del vanquish_queue[remove_index]
        _queue_changed()
    if PyImGui.button('Add the selected map'):
        entry = (_selected_region(), _selected_map())
        if entry not in vanquish_queue:
            vanquish_queue.append(entry)
            _queue_changed()
    PyImGui.same_line(0, 8)
    if PyImGui.button('Clear the queue'):
        if vanquish_queue:
            vanquish_queue.clear()
            _queue_changed()
    PyImGui.text_disabled(
        f'{len(vanquish_queue)} queued. While the queue has entries it owns the plan.'
    )
    PyImGui.end_disabled()

    PyImGui.separator()
    PyImGui.begin_disabled(automatic_zquest)
    new_loop_runs = PyImGui.checkbox('Loop vanquish', loop_runs)
    if new_loop_runs != loop_runs:
        _set_loop_runs(new_loop_runs)
    PyImGui.end_disabled()

    new_automatic_zquest = PyImGui.checkbox('Automatic ZQuest', automatic_zquest)
    if new_automatic_zquest != automatic_zquest:
        _set_automatic_zquest(new_automatic_zquest)
    if automatic_zquest:
        PyImGui.text_colored(
            'Loop vanquish is off while Automatic ZQuest is enabled.',
            (160, 160, 160, 255),
        )

    PyImGui.separator()
    PyImGui.text('Enemy sweep radius')
    new_forward = max(1200, min(10000, PyImGui.input_int('Forward pass', forward_clear_radius)))
    new_reverse_1 = max(1200, min(10000, PyImGui.input_int('Reverse pass 1', reverse_clear_radius_1)))
    new_reverse_2 = max(1200, min(10000, PyImGui.input_int('Reverse pass 2', reverse_clear_radius_2)))
    if (new_forward, new_reverse_1, new_reverse_2) != (
        forward_clear_radius,
        reverse_clear_radius_1,
        reverse_clear_radius_2,
    ):
        forward_clear_radius = new_forward
        reverse_clear_radius_1 = new_reverse_1
        reverse_clear_radius_2 = new_reverse_2
        _request_rebuild()

    PyImGui.end_disabled()

def _apply_consumable_upkeep_change() -> None:
    """Re-push the upkeep service so toggles apply without a tree rebuild.

    `ConfigureUpkeep` replaces only the upkeep trees, so this is safe while the
    bot is running; the restock toggles take effect on the next run preparation.
    """
    if botting_tree is None:
        return
    _configure_upkeep(botting_tree)


def _draw_consumable_group(
    label: str,
    model_ids: tuple[int, ...],
    selected: set[int],
    activate: bool,
    restock: bool,
    on_change,
) -> tuple[bool, bool, set[int]]:
    """Draw one conset/pcon group: master toggles plus a per-item checklist.

    Returns the (possibly updated) activate flag, restock flag and selection so
    the caller can persist them and re-push the upkeep service.
    """
    new_selection = set(selected)

    # The collapsing header's identity is its label, so the volatile "n/m
    # selected" count must not live in the portion ImGui hashes. Everything
    # before "###" is display-only; the part after it is the stable identity.
    # Without this split the label changes on every toggle, which ImGui reads as
    # a brand-new item defaulting to closed -- collapsing the list on each click.
    if PyImGui.collapsing_header(
        f'{label} ({len(new_selection)}/{len(model_ids)} selected)###{label}_group_header'
    ):
        PyImGui.text_colored(
            'Only ticked items are used and restocked.' if activate else 'Group is off; selection is remembered.',
            (200, 200, 200, 255) if activate else (255, 190, 80, 255),
        )

        if PyImGui.button(f'Select all##{label}'):
            new_selection = set(model_ids)
            on_change()
        PyImGui.same_line(0.0, 6.0)
        if PyImGui.button(f'Select none##{label}'):
            new_selection = set()
            on_change()

        for model_id in model_ids:
            checked = model_id in new_selection
            new_checked = PyImGui.checkbox(f'{_display_name(model_id)}##{label}_{model_id}', checked)
            if new_checked != checked:
                if new_checked:
                    new_selection.add(model_id)
                else:
                    new_selection.discard(model_id)
                on_change()
            if model_id in PARTY_MORALE_MODEL_IDS:
                PyImGui.same_line(0.0, 6.0)
                PyImGui.text_colored(
                    '(party morale rule)',
                    (150, 190, 255, 255),
                )

    return activate, restock, new_selection


def _draw_consumables() -> None:
    global _restock_conset, _activate_conset
    global _restock_pcons, _activate_pcons
    global _restock_scroll_of_resurrection
    global _restock_multi_account
    global _keep_gold_on_accounts
    global _selected_conset, _selected_pcons

    def _persist() -> None:
        _save_settings()

    def _persist_and_apply() -> None:
        _save_settings()
        _apply_consumable_upkeep_change()

    PyImGui.text('Consumable Upkeep')
    PyImGui.separator()
    PyImGui.text_wrapped(
        'Upkeep consumes from bags. Restock pulls the item from storage into '
        'bags during the Prepare step, so run preparation needs enough free slots '
        'and a storage window the bot can reach.'
    )
    PyImGui.text_wrapped(
        'Each group has a master switch for whether the bot uses/restocks it at '
        'all, and a per-item checklist for which consumables are included.'
    )
    PyImGui.separator()

    PyImGui.text('ConSets')
    new_activate_conset = PyImGui.checkbox('Use Consets##group', _activate_conset)
    if new_activate_conset != _activate_conset:
        _activate_conset = new_activate_conset
        _persist_and_apply()
    PyImGui.same_line(0.0, 12.0)
    new_restock_conset = PyImGui.checkbox('Restock Consets from storage##group', _restock_conset)
    if new_restock_conset != _restock_conset:
        _restock_conset = new_restock_conset
        _persist()

    _, _, updated_conset = _draw_consumable_group(
        'Conset items',
        CONSET_MODEL_IDS,
        _selected_conset,
        _activate_conset,
        _restock_conset,
        _persist_and_apply,
    )
    if updated_conset != _selected_conset:
        _selected_conset = updated_conset

    PyImGui.separator()

    PyImGui.text('PCons')
    new_activate_pcons = PyImGui.checkbox('Use Pcons##group', _activate_pcons)
    if new_activate_pcons != _activate_pcons:
        _activate_pcons = new_activate_pcons
        _persist_and_apply()
    PyImGui.same_line(0.0, 12.0)
    new_restock_pcons = PyImGui.checkbox('Restock Pcons from storage##group', _restock_pcons)
    if new_restock_pcons != _restock_pcons:
        _restock_pcons = new_restock_pcons
        _persist()

    PyImGui.separator()
    new_keep_gold_on_accounts = PyImGui.checkbox(
        f'Keep {KEEP_GOLD_AMOUNT} gold on every account##group',
        _keep_gold_on_accounts,
    )
    if new_keep_gold_on_accounts != _keep_gold_on_accounts:
        _keep_gold_on_accounts = new_keep_gold_on_accounts
        _persist()

    _, _, updated_pcons = _draw_consumable_group(
        'Pcon items',
        PCON_UPKEEPS,
        _selected_pcons,
        _activate_pcons,
        _restock_pcons,
        _persist_and_apply,
    )
    if updated_pcons != _selected_pcons:
        _selected_pcons = updated_pcons

    PyImGui.separator()

    PyImGui.text('Scroll Of Resurrection')
    new_restock_scroll_of_resurrection = PyImGui.checkbox(
        'Restock Scroll Of Resurrection from storage##group',
        _restock_scroll_of_resurrection,
    )
    if new_restock_scroll_of_resurrection != _restock_scroll_of_resurrection:
        _restock_scroll_of_resurrection = new_restock_scroll_of_resurrection
        _persist()

    PyImGui.separator()

    PyImGui.text('Multibox restock')
    new_restock_multi_account = PyImGui.checkbox(
        'Also restock the other accounts##group',
        _restock_multi_account,
    )
    if new_restock_multi_account != _restock_multi_account:
        _restock_multi_account = new_restock_multi_account
        _persist()
    PyImGui.text_wrapped(
        'The other accounts are restocked through the shared command bus, so the '
        'Messaging widget must be enabled on every client. Each group uses the '
        'same quantity as this account, but the bus cannot carry the per-item '
        'checklist: remote clients restock their whole conset or pcon group.'
    )

    PyImGui.separator()
    active = _enabled_consumable_upkeeps()
    if active:
        PyImGui.text(f'Upkeep active for {len(active)} consumable model(s).')
    else:
        PyImGui.text_colored('Consumable upkeep is disabled.', (255, 190, 80, 255))

    scheduled = _consumable_restock_items()
    if scheduled:
        PyImGui.text(f'Restock list: {len(scheduled)} model(s) per run.')
    else:
        PyImGui.text('Restock list: empty.')


def _draw_help() -> None:
    PyImGui.text_wrapped('PyQuishAI rebuilt on BottingTree and BehaviorTree nodes only. No legacy FSM is used.')
    PyImGui.separator()
    PyImGui.text_wrapped('Select a map in Config, then start it from the Main tab.')
    PyImGui.text_wrapped('Every route coordinate is a named planner step: Point 1, Point 2, and so on.')
    PyImGui.text_wrapped('A failed movement or party-wipe recovery restarts the current point instead of the full route.')
    PyImGui.text_wrapped('Choose the Prepare step in Navigation to force a complete restart from the outpost.')
    PyImGui.text_wrapped('The bot performs the forward route, followed by up to two reverse sweeps if foes remain.')
    PyImGui.text_wrapped('Consumable upkeep is configured in the Consumables tab: consets and pcons are separated.')
    PyImGui.text_wrapped('Enable Restock to pull consumables from storage into bags during each Prepare step.')


def _format_time(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d}'


def _draw_run_status() -> None:
    PyImGui.text(f'Selected: {_selected_region()} / {_selected_map()}')
    if last_load_error:
        PyImGui.text_colored(f'Load error: {last_load_error}', (255, 80, 80, 255))

    if Map.IsExplorable() and Map.IsVanquishable():
        killed = int(Map.GetFoesKilled() or 0)
        remaining = int(Map.GetFoesToKill() or 0)
        total = killed + remaining
        if total > 0:
            progress = 100.0 * killed / total
            PyImGui.text(f'Vanquish: {killed} / {total} ({progress:.1f}%)')
        else:
            PyImGui.text('Vanquish: initializing foe counter...')

    PyImGui.text(f'Current run: {_format_time(stats.current_run_time())}')
    PyImGui.text(f'Session: {_format_time(stats.total_time())}')
    PyImGui.text(f'Runs: {stats.runs_completed} completed / {stats.runs_attempted} attempted')
    if stats.runs_failed:
        PyImGui.text(f'Incomplete paths: {stats.runs_failed}')
    if stats.run_times:
        average = sum(stats.run_times) / len(stats.run_times)
        PyImGui.text(f'Best: {_format_time(min(stats.run_times))}')
        PyImGui.text(f'Average: {_format_time(average)}')
        PyImGui.text(f'Worst: {_format_time(max(stats.run_times))}')


def _freeze_stopped_run(tree: BottingTree) -> None:
    if stats.current_run_started_at <= 0.0 or tree.IsStarted():
        return
    stats.fail_run()


def _reset_auto_resolution_on_stop() -> None:
    """Put the discovery plan back once an automatic run is over.

    The swap replaces the planner steps with the resolved route, and that plan outlives the
    run: stopping and starting again without reloading the widget would skip the signpost
    and walk a map the party may no longer hold. The tree is rebuilt here, while it is
    stopped, so the next start reads the quest again.

    The rebuild is applied in the same call: deferring it to the next frame would lose the
    race against a start, and `_apply_pending_rebuild` refuses to touch a running tree.
    """
    global _auto_definition
    global _active_vanquish_quest_id
    global _swap_build_without_staging
    global pending_rebuild

    if _auto_definition is None:
        return
    if botting_tree is not None and botting_tree.IsStarted():
        return
    _auto_definition = None
    _active_vanquish_quest_id = 0
    _swap_build_without_staging = False
    pending_rebuild = True
    _apply_pending_rebuild()


def main() -> None:
    global initialized
    global ini_key
    global last_load_error

    if not initialized:
        if not ini_key:
            ini_key = Settings(f'{INI_PATH}/{INI_FILENAME}', 'account').name
            if not ini_key:
                return
        _load_settings()
        try:
            ensure_botting_tree()
        except Exception as error:
            last_load_error = str(error)
            PySystem.Console.Log(
                MODULE_NAME,
                f'Initialization failed: {error}',
                PySystem.Console.MessageType.Error,
            )
            return
        initialized = True

    _apply_pending_stop()
    _apply_pending_planner_swap()
    _apply_pending_rebuild()
    tree = ensure_botting_tree()
    tree.tick()
    _freeze_stopped_run(tree)
    _reset_auto_resolution_on_stop()
    tree = ensure_botting_tree()
    tree.UI.draw_window(
        icon_path=TEXTURE,
        additional_ui=_draw_run_status,
        extra_tabs=[
            ('Config', _draw_config),
            ('Party', _draw_party_plan_tab),
            ('Consumables', _draw_consumables),
        ],
    )


if __name__ == '__main__':
    main()
