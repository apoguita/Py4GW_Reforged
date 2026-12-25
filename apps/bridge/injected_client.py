import inspect
import os
import queue
import socket
import threading
import time
import traceback
from dataclasses import asdict
from dataclasses import is_dataclass
from typing import TYPE_CHECKING
from typing import Any
from typing import cast

import PyImGui

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Effect import Effects
from py4gw.engine.game.Inventory import Inventory
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Quest import Quest
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game.Skillbar import SkillBar
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

from .transport import PROTOCOL_VERSION
from .transport import make_error_response
from .transport import make_response
from .transport import recv_json_message
from .transport import send_json_message

MODULE_NAME = "Bridge Client"
MODULE_ICON = "apps/py4gw/engine/basics/assets/textures/Module_Icons/Bridge Client.png"
OPTIONAL = True

__widget__ = {
    "name": "Bridge Client",
    "enabled": False,
    "category": "System",
    "subcategory": "Bridge",
    "icon": "ICON_SITEMAP",
    "quickdock": False,
    "hidden": False,
}

INI_KEY = ""
INI_PATH = "Widgets/BridgeClient"
INI_FILENAME = "BridgeClient.ini"


def _now_ms() -> int:
    return int(time.time() * 1000)

port = 47811
class BridgeClientState:
    def __init__(self):
        self.daemon_host = "127.0.0.1"
        self.daemon_port = port
        self.auth_token = ""
        self.sock: socket.socket | None = None
        self.socket_thread: threading.Thread | None = None
        self.stop_evt = threading.Event()
        self.inbox: "queue.Queue[dict[str, Any]]" = queue.Queue()
        self.outbox: "queue.Queue[dict[str, Any]]" = queue.Queue()
        self.pending_ops: dict[str, dict[str, Any]] = {}
        self.pending_widget_reload = False
        self.connected = False
        self.session_id = ""
        self.last_error = ""
        self.last_connect_attempt_ms = 0
        self.last_heartbeat_ms = 0
        self.requests_processed = 0
        self.responses_sent = 0
        self.cleanup_ttl_ms = 60_000
        self.heartbeat_interval_ms = 2000
        self.ui_host = "127.0.0.1"
        self.ui_port = port
        self.ui_token = ""

    def get_hwnd(self) -> int:
        try:
            return int(PySystem.Console.get_gw_window_handle())
        except Exception:
            return 0

    def get_pid(self) -> int:
        return int(os.getpid())

    def get_client_meta(self) -> dict[str, Any]:
        try:
            account_email = Player.GetAccountEmail()
        except Exception:
            account_email = ""
        try:
            character_name = Player.GetName() if Player.IsPlayerLoaded() else ""
        except Exception:
            character_name = ""
        return {
            "hwnd": self.get_hwnd(),
            "pid": self.get_pid(),
            "account_email": account_email,
            "character_name": character_name,
        }

    def start(self):
        if self.socket_thread and self.socket_thread.is_alive():
            return
        self.stop_evt.clear()
        self.socket_thread = threading.Thread(target=self._socket_loop, daemon=True)
        self.socket_thread.start()

    def stop(self):
        """Ask the socket thread to flush what is queued and close.

        The reply to the command that triggered a widget reload is queued before the
        manager disables this widget at the end of the same frame, so it may still be in
        the outbox when the reload reaches here. Closing the socket first loses it and
        the caller sees a timeout for a command that did happen, which is exactly what
        `widgets.reload` reports today. The loop owns the socket, so it flushes and
        closes; this waits for it, bounded, because a module reload follows.
        """
        self.stop_evt.set()
        self.connected = False
        thread = self.socket_thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass
        self.sock = None

    def _enqueue_response(self, response: dict[str, Any]):
        self.outbox.put(response)

    def _send_heartbeat(self):
        if not self.sock:
            return
        now = _now_ms()
        if now - self.last_heartbeat_ms < self.heartbeat_interval_ms:
            return
        self.last_heartbeat_ms = now
        self.outbox.put(
            {
                "type": "heartbeat",
                "protocol_version": PROTOCOL_VERSION,
                "client": self.get_client_meta(),
            }
        )

    def _flush_outbox(self):
        if not self.sock:
            return
        while True:
            try:
                msg = self.outbox.get_nowait()
            except queue.Empty:
                break
            send_json_message(self.sock, msg)
            self.responses_sent += 1

    def _try_connect(self):
        now = _now_ms()
        if now - self.last_connect_attempt_ms < 1000:
            return
        self.last_connect_attempt_ms = now
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.connect((self.daemon_host, self.daemon_port))
            self.sock = sock
            self.connected = True
            self.last_error = ""
            send_json_message(
                sock,
                {
                    "type": "hello",
                    "protocol_version": PROTOCOL_VERSION,
                    "token": self.auth_token,
                    "client": self.get_client_meta(),
                },
            )
        except Exception as exc:
            self.connected = False
            self.last_error = f"connect: {exc}"
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    def _socket_loop(self):
        while not self.stop_evt.is_set():
            if not self.connected:
                if self.stop_evt.is_set():
                    break
                self._try_connect()
                time.sleep(0.25)
                continue
            try:
                self._flush_outbox()
                self._send_heartbeat()
                msg = recv_json_message(self.sock, timeout=0.2)  # type: ignore[arg-type]
                mtype = str(msg.get("type") or "")
                if mtype == "request":
                    self.inbox.put(msg)
                elif mtype == "hello_ack":
                    self.session_id = str(msg.get("session_id") or "")
            except socket.timeout:
                continue
            except Exception as exc:
                self.last_error = f"socket: {exc}"
                self.connected = False
                try:
                    if self.sock:
                        self.sock.close()
                except Exception:
                    pass
                self.sock = None
                time.sleep(1.0)

        # Leaving: the outbox can still hold the reply to the command that stopped this
        # client (a widget reload does exactly that), so flush before closing.
        try:
            self._flush_outbox()
        except Exception:
            pass
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass
        self.sock = None


STATE = BridgeClientState()


# Maps in-code var names to the on-disk key names under [Connection].
_SETTING_KEYS = {
    "daemon_host": "host",
    "daemon_port": "port",
    "auth_token": "token",
}


def _load_settings():
    cfg = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")
    STATE.daemon_host = str(cfg.get_str("Connection", "host", "127.0.0.1"))
    STATE.daemon_port = int(cfg.get_int("Connection", "port", port))
    STATE.auth_token = str(cfg.get_str("Connection", "token", ""))
    STATE.ui_host = STATE.daemon_host
    STATE.ui_port = STATE.daemon_port
    STATE.ui_token = STATE.auth_token


def _save_setting(name: str, value: Any):
    cfg = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")
    cfg.set("Connection", _SETTING_KEYS.get(name, name), value)


def _apply_connection_settings():
    new_host = str(STATE.ui_host or "127.0.0.1")
    try:
        new_port = int(STATE.ui_port)
    except Exception:
        new_port = port
    new_port = max(1, min(65535, new_port))
    new_token = str(STATE.ui_token or "")

    changed = (
        new_host != STATE.daemon_host
        or new_port != STATE.daemon_port
        or new_token != STATE.auth_token
    )

    STATE.ui_host = new_host
    STATE.ui_port = new_port
    STATE.ui_token = new_token

    if not changed:
        return

    STATE.daemon_host = new_host
    STATE.daemon_port = new_port
    STATE.auth_token = new_token
    _save_setting("daemon_host", new_host)
    _save_setting("daemon_port", new_port)
    _save_setting("auth_token", new_token)
    STATE.stop()
    STATE.start()


def _coerce_input_text_result(result: Any, previous: str) -> tuple[bool, str]:
    if isinstance(result, tuple) and len(result) >= 2:
        return bool(result[0]), str(result[1])
    if isinstance(result, str):
        return result != previous, result
    return False, previous


def _coerce_input_int_result(result: Any, previous: int) -> tuple[bool, int]:
    if isinstance(result, tuple) and len(result) >= 2:
        return bool(result[0]), int(result[1])
    if isinstance(result, int):
        return result != previous, int(result)
    return False, previous


def _map_state() -> dict[str, Any]:
    region_id, region_name = Map.GetRegion()
    language_id, language_name = Map.GetLanguage()
    return {
        "source_mode": "native",
        "map_data_loaded": bool(Map.IsMapDataLoaded()),
        "map_ready": bool(Map.IsMapReady()),
        "is_loading": bool(Map.IsMapLoading()),
        "is_cinematic": bool(Map.IsInCinematic()),
        "is_outpost": bool(Map.IsOutpost()),
        "is_explorable": bool(Map.IsExplorable()),
        "instance_type": {"id": int(Map.GetInstanceType()), "name": Map.GetInstanceTypeName()},
        "map": {"id": int(Map.GetMapID()), "name": Map.GetMapName()},
        "region": {"id": int(region_id), "name": region_name},
        "language": {"id": int(language_id), "name": language_name},
    }


def _player_state() -> dict[str, Any]:
    map_ready = bool(Map.IsMapReady())
    player_loaded = bool(Player.IsPlayerLoaded()) if map_ready else False
    result = {"source_mode": "hybrid", "map_ready": map_ready, "player_loaded": player_loaded, "player": None}
    if not player_loaded:
        return result
    x, y = Player.GetXY()
    result["player"] = {
        "agent_id": int(Player.GetAgentID()),
        "name": Player.GetName(),
        "account_name": Player.GetAccountName(),
        "account_email": Player.GetAccountEmail(),
        "target_id": int(Player.GetTargetID()),
        "position": {"x": float(x), "y": float(y)},
        "hwnd": STATE.get_hwnd(),
        "pid": STATE.get_pid(),
    }
    return result


def _register_op(request_id: str, op: dict[str, Any]) -> None:
    now = _now_ms()
    op["request_id"] = request_id
    op.setdefault("created_ms", now)
    op["updated_ms"] = now
    STATE.pending_ops[request_id] = op


def _set_op_state(request_id: str, state: str, error: dict[str, Any] | None = None):
    op = STATE.pending_ops.get(request_id)
    if not op:
        return
    op["state"] = state
    op["updated_ms"] = _now_ms()
    if error is not None:
        op["error"] = error


def _status_payload(op: dict[str, Any]) -> dict[str, Any]:
    return {
        "request_id": op.get("request_id"),
        "state": op.get("state"),
        "kind": op.get("kind"),
        "created_ms": op.get("created_ms"),
        "updated_ms": op.get("updated_ms"),
        "meta": op.get("meta", {}),
        "error": op.get("error"),
    }


def _jsonable(value: Any, _depth: int = 0) -> Any:
    if _depth > 4:
        return repr(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if is_dataclass(value):
        try:
            return _jsonable(asdict(value), _depth + 1)
        except Exception:
            return repr(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v, _depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v, _depth + 1) for v in value]
    if hasattr(value, "value") and isinstance(getattr(value, "value"), (int, str)):
        # enum-like
        try:
            return {"value": value.value, "name": getattr(value, "name", str(value))}
        except Exception:
            pass
    for attr in ("x", "y", "z"):
        if hasattr(value, attr):
            try:
                coords = {k: float(getattr(value, k)) for k in ("x", "y", "z") if hasattr(value, k)}
                if coords:
                    return coords
            except Exception:
                break
    if hasattr(value, "__dict__"):
        try:
            return {
                "__type__": value.__class__.__name__,
                "fields": {k: _jsonable(v, _depth + 1) for k, v in vars(value).items() if not k.startswith("_")},
            }
        except Exception:
            return repr(value)
    return repr(value)


def _list_public_callables(target: Any) -> list[dict[str, Any]]:
    methods: list[dict[str, Any]] = []
    for name in dir(target):
        if name.startswith("_"):
            continue
        try:
            fn = getattr(target, name)
        except Exception:
            continue
        if not callable(fn):
            continue
        sig = ""
        try:
            sig = str(inspect.signature(fn))
        except Exception:
            sig = "(...)"
        methods.append({"name": name, "signature": sig})
    methods.sort(key=lambda m: m["name"])
    return methods


def _invoke_class_method(target: Any, class_name: str, params: dict[str, Any], request_id: str) -> dict[str, Any]:
    method_name = str(params.get("method") or "")
    if not method_name:
        return make_error_response(request_id, "validation_method", "method required")
    if method_name.startswith("_"):
        return make_error_response(request_id, "validation_method", "private methods are blocked")
    try:
        fn = getattr(target, method_name)
    except AttributeError:
        return make_error_response(request_id, "not_supported", f"{class_name}.{method_name} not found")
    if not callable(fn):
        return make_error_response(request_id, "validation_method", f"{class_name}.{method_name} is not callable")

    args = params.get("args", [])
    kwargs = params.get("kwargs", {})
    if not isinstance(args, list):
        return make_error_response(request_id, "validation_args", "args must be list")
    if not isinstance(kwargs, dict):
        return make_error_response(request_id, "validation_kwargs", "kwargs must be object")

    try:
        result = fn(*args, **kwargs)
        return make_response(
            request_id,
            {
                "class": class_name,
                "method": method_name,
                "result": _jsonable(result),
            },
        )
    except Exception as exc:
        return make_error_response(request_id, "execution_error", f"{class_name}.{method_name}: {exc}")


def _widget_handler():
    """Resolve the widget manager lazily.

    The injected client loads before the widget layer is ready, so the manager is
    imported at call time rather than at module import.
    """
    from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

    return get_widget_handler()


def _find_widget(name: str):
    """Resolve a widget by its full id or by the plain name the manager indexes it by.

    The full id is `folder/script`; the plain name is the file stem. `get_widget_info`
    resolves both (full id first), and the scan is the fallback for a manager that
    does not expose it.
    """
    handler = _widget_handler()
    getter = getattr(handler, "get_widget_info", None)
    if callable(getter):
        widget = getter(name)
        if widget is not None:
            return handler, widget
    for candidate in (getattr(handler, "widgets", {}) or {}).values():
        if str(getattr(candidate, "plain_name", "") or "") == name:
            return handler, candidate
    return handler, None


def _widget_config_functions(widget: Any) -> tuple[Any, Any]:
    """Resolve the config surface a widget declares for the bridge.

    Same idea as `ensure_botting_tree`: the widget owns the functions and the
    bridge only calls them, so no command ever pokes a widget's internals. A
    widget that declares neither cannot be configured remotely.
    """
    module = getattr(widget, "module", None)
    if module is None:
        return None, None
    getter = getattr(module, "bridge_config_get", None)
    setter = getattr(module, "bridge_config_set", None)
    return (
        getter if callable(getter) else None,
        setter if callable(setter) else None,
    )


def _resolve_botting_tree(module: Any) -> tuple["BottingTree | None", str]:
    """Return the tree a widget owns, and why it could not when the factory raised.

    `ensure_botting_tree` is the widget's own factory and the only supported way to
    obtain the tree; reading the attribute is the fallback for a widget that builds it
    once at import. A factory that raises is not allowed to take the caller down with
    it: `widgets.list`, `widgets.reload` and the start/stop path all resolve every
    widget's tree, so one broken widget would otherwise fail the whole command.
    """
    try:
        factory = getattr(module, "ensure_botting_tree", None)
        tree = factory() if callable(factory) else getattr(module, "botting_tree", None)
    except Exception as exc:
        return None, f'{type(exc).__name__}: {exc}'
    return cast("BottingTree | None", tree), ""


def _widget_payload(widget: Any, *, include_step_names: bool = True) -> dict[str, Any]:
    """Report one widget without changing its state.

    `botting_tree` is null until the widget has built one, which is what a caller
    needs to know before asking to start or stop it. A widget whose factory raises
    reports `tree_error` and keeps the rest of the listing intact. A real tree
    reports its current named planner step; single-widget responses also list the
    available step names (the all-widget listing omits them to stay small).
    """
    module = getattr(widget, "module", None)
    tree, tree_error = _resolve_botting_tree(module) if module is not None else (None, "")
    payload: dict[str, Any] = {
        "id": str(getattr(widget, "folder_script_name", "") or ""),
        "name": str(getattr(widget, "plain_name", "") or ""),
        "enabled": bool(getattr(widget, "enabled", False)),
        "module_loaded": module is not None,
        "botting_tree": None,
    }
    if tree_error:
        payload["tree_error"] = tree_error
    if tree is not None:
        try:
            current_step = str(tree.GetBlackboardValue("current_step_name", "") or "")
            tree_payload: dict[str, Any] = {
                "started": bool(tree.IsStarted()),
                "paused": bool(tree.IsPaused()),
                "current_step": current_step or None,
            }
            if include_step_names:
                tree_payload["steps"] = [
                    str(step_name) for step_name in tree.GetNamedPlannerStepNames()
                ]
            payload["botting_tree"] = tree_payload
        except Exception as exc:  # a broken tree must not take the listing down
            payload["botting_tree"] = {"error": str(exc)}
    return payload


class _ConsoleBridge:
    @staticmethod
    def load(path: str) -> None:
        PySystem.Console.load(str(path))

    @staticmethod
    def run() -> None:
        PySystem.Console.run()

    @staticmethod
    def stop() -> None:
        PySystem.Console.stop()

    @staticmethod
    def pause() -> None:
        PySystem.Console.pause()

    @staticmethod
    def resume() -> None:
        PySystem.Console.resume()

    @staticmethod
    def status() -> str:
        return str(PySystem.Console.status())

    @staticmethod
    def defer_load(path: str, delay_ms: int = 1000) -> None:
        PySystem.Console.defer_load(str(path), int(delay_ms))

    @staticmethod
    def defer_run(delay_ms: int = 1000) -> None:
        PySystem.Console.defer_run(int(delay_ms))

    @staticmethod
    def defer_stop(delay_ms: int = 1000) -> None:
        PySystem.Console.defer_stop(int(delay_ms))

    @staticmethod
    def defer_load_and_run(path: str, delay_ms: int = 1000) -> None:
        PySystem.Console.defer_load_and_run(str(path), int(delay_ms))

    @staticmethod
    def defer_stop_load_and_run(path: str, delay_ms: int = 1000) -> None:
        PySystem.Console.defer_stop_load_and_run(str(path), int(delay_ms))

    @staticmethod
    def get_projects_path() -> str:
        try:
            return str(PySystem.Console.get_projects_path())
        except Exception:
            return str(PySystem.Console.get_projects_path())


def _namespace_registry() -> dict[str, dict[str, Any]]:
    return {
        # Bridge namespace projections over py4gw source-of-truth libraries.
        "console": {"class": "Console", "target": _ConsoleBridge, "source": "Py4GW", "kind": "runtime"},
        "map": {"class": "Map", "target": Map, "source": "py4gw", "kind": "corelib"},
        "player": {"class": "Player", "target": Player, "source": "py4gw", "kind": "corelib"},
        "agent": {"class": "Agent", "target": Agent, "source": "py4gw", "kind": "corelib"},
        "agent_array": {"class": "AgentArray", "target": AgentArray, "source": "py4gw", "kind": "corelib"},
        "party_raw": {
            "class": "Party",
            "target": Party,
            "source": "py4gw",
            "kind": "corelib",
            "ambiguous_label": True,
            "preferred_label": "party_corelib",
            "note": "Historical bridge label; routes through py4gw.engine.game.Party.",
        },
        "party_corelib": {
            "class": "Party",
            "target": Party,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "party_raw",
            "note": "Preferred clear alias for the py4gw Party source-of-truth library.",
        },
        "party_wrapper": {
            "class": "Party",
            "target": Party,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "party_raw",
            "note": "Legacy compatibility alias; prefer party_corelib.",
        },
        "skill": {"class": "Skill", "target": Skill, "source": "py4gw", "kind": "corelib"},
        "skillbar_raw": {
            "class": "SkillBar",
            "target": SkillBar,
            "source": "py4gw",
            "kind": "corelib",
            "ambiguous_label": True,
            "preferred_label": "skillbar_corelib",
            "note": "Historical bridge label; routes through py4gw.SkillBar.",
        },
        "skillbar_corelib": {
            "class": "SkillBar",
            "target": SkillBar,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "skillbar_raw",
            "note": "Preferred clear alias for the py4gw SkillBar source-of-truth library.",
        },
        "skillbar_wrapper": {
            "class": "SkillBar",
            "target": SkillBar,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "skillbar_raw",
            "note": "Legacy compatibility alias; prefer skillbar_corelib.",
        },
        "inventory_raw": {
            "class": "Inventory",
            "target": Inventory,
            "source": "py4gw",
            "kind": "corelib",
            "ambiguous_label": True,
            "preferred_label": "inventory_corelib",
            "note": "Historical bridge label; routes through py4gw.engine.game.Inventory.",
        },
        "inventory_corelib": {
            "class": "Inventory",
            "target": Inventory,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "inventory_raw",
            "note": "Preferred clear alias for the py4gw Inventory source-of-truth library.",
        },
        "inventory_wrapper": {
            "class": "Inventory",
            "target": Inventory,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "inventory_raw",
            "note": "Legacy compatibility alias; prefer inventory_corelib.",
        },
        "quest_raw": {
            "class": "Quest",
            "target": Quest,
            "source": "py4gw",
            "kind": "corelib",
            "ambiguous_label": True,
            "preferred_label": "quest_corelib",
            "note": "Historical bridge label; routes through py4gw.engine.game.Quest.",
        },
        "quest_corelib": {
            "class": "Quest",
            "target": Quest,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "quest_raw",
            "note": "Preferred clear alias for the py4gw Quest source-of-truth library.",
        },
        "quest_wrapper": {
            "class": "Quest",
            "target": Quest,
            "source": "py4gw",
            "kind": "corelib",
            "alias_of": "quest_raw",
            "note": "Legacy compatibility alias; prefer quest_corelib.",
        },
        "effects_raw": {
            "class": "Effects",
            "target": Effects,
            "source": "py4gw",
            "kind": "wrapper",
            "ambiguous_label": True,
            "preferred_label": "effects_corelib",
            "note": "Historical bridge label; routes through py4gw.Effects.",
        },
        "effects_corelib": {
            "class": "Effects",
            "target": Effects,
            "source": "py4gw",
            "kind": "wrapper",
            "alias_of": "effects_raw",
            "note": "Preferred clear alias for the py4gw Effects source-of-truth library.",
        },
        "effects_wrapper": {
            "class": "Effects",
            "target": Effects,
            "source": "py4gw",
            "kind": "wrapper",
            "alias_of": "effects_raw",
            "note": "Legacy compatibility alias; prefer effects_corelib.",
        },
        # Bridge namespace projections over GLOBAL_CACHE.
        "party": {"class": "GLOBAL_CACHE.Party", "target": GLOBAL_CACHE.Party, "source": "GLOBAL_CACHE", "kind": "cache"},
        "party.players": {
            "class": "GLOBAL_CACHE.Party.Players",
            "target": GLOBAL_CACHE.Party.Players,
            "source": "GLOBAL_CACHE",
            "kind": "cache",
        },
        "party.heroes": {
            "class": "GLOBAL_CACHE.Party.Heroes",
            "target": GLOBAL_CACHE.Party.Heroes,
            "source": "GLOBAL_CACHE",
            "kind": "cache",
        },
        "party.henchmen": {
            "class": "GLOBAL_CACHE.Party.Henchmen",
            "target": GLOBAL_CACHE.Party.Henchmen,
            "source": "GLOBAL_CACHE",
            "kind": "cache",
        },
        "party.pets": {
            "class": "GLOBAL_CACHE.Party.Pets",
            "target": GLOBAL_CACHE.Party.Pets,
            "source": "GLOBAL_CACHE",
            "kind": "cache",
        },
        "skillbar": {"class": "GLOBAL_CACHE.SkillBar", "target": GLOBAL_CACHE.SkillBar, "source": "GLOBAL_CACHE", "kind": "cache"},
        "inventory": {"class": "GLOBAL_CACHE.Inventory", "target": GLOBAL_CACHE.Inventory, "source": "GLOBAL_CACHE", "kind": "cache"},
        "quest": {"class": "GLOBAL_CACHE.Quest", "target": GLOBAL_CACHE.Quest, "source": "GLOBAL_CACHE", "kind": "cache"},
        "effects": {"class": "GLOBAL_CACHE.Effects", "target": GLOBAL_CACHE.Effects, "source": "GLOBAL_CACHE", "kind": "cache"},
        "shmem": {"class": "GLOBAL_CACHE.ShMem", "target": GLOBAL_CACHE.ShMem, "source": "GLOBAL_CACHE", "kind": "cache"},
    }


def _generic_targets() -> dict[str, tuple[str, Any]]:
    return {
        namespace: (str(info["class"]), info["target"])
        for namespace, info in _namespace_registry().items()
    }


def _namespace_descriptions() -> list[dict[str, Any]]:
    descriptions: list[dict[str, Any]] = []
    for namespace, info in sorted(_namespace_registry().items()):
        descriptions.append(
            {
                "namespace": namespace,
                "class": str(info["class"]),
                "source": str(info["source"]),
                "kind": str(info["kind"]),
                "ambiguous_label": bool(info.get("ambiguous_label", False)),
                "alias_of": str(info.get("alias_of") or ""),
                "preferred_label": str(info.get("preferred_label") or ""),
                "note": str(info.get("note") or ""),
            }
        )
    return descriptions


def _command_registry() -> list[dict[str, Any]]:
    return [
        {"command": "system.ping", "access": "read", "safety": "safe", "kind": "curated", "scope": "system"},
        {"command": "system.list_namespaces", "access": "read", "safety": "safe", "kind": "curated", "scope": "system"},
        {"command": "system.list_commands", "access": "read", "safety": "safe", "kind": "curated", "scope": "system"},
        {"command": "client.describe", "access": "read", "safety": "safe", "kind": "curated", "scope": "client"},
        {"command": "map.get_state", "access": "read", "safety": "safe", "kind": "curated", "scope": "map"},
        {"command": "player.get_state", "access": "read", "safety": "safe", "kind": "curated", "scope": "player"},
        {"command": "agent.list", "access": "read", "safety": "safe", "kind": "curated", "scope": "agent"},
        {"command": "agent.get_info", "access": "read", "safety": "safe", "kind": "curated", "scope": "agent"},
        {
            "command": "map.travel",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "map",
            "guards": ["reject_if_loading", "reject_if_cinematic"],
        },
        {
            "command": "map.skip_cinematic",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "map",
            "guards": ["reject_if_not_cinematic"],
        },
        {"command": "ops.get_status", "access": "read", "safety": "safe", "kind": "curated", "scope": "ops"},
        {
            "command": "widgets.list",
            "access": "read",
            "safety": "safe",
            "kind": "curated",
            "scope": "widgets",
            "note": "Every widget the manager knows, with its enabled state and botting tree.",
        },
        {
            "command": "widgets.status",
            "access": "read",
            "safety": "safe",
            "kind": "curated",
            "scope": "widgets",
        },
        {
            "command": "widgets.enable",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["reject_if_loading"],
        },
        {
            "command": "widgets.disable",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
        },
        {
            "command": "widgets.start",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["widget_must_be_enabled", "widget_must_own_a_botting_tree", "reject_if_loading"],
            "note": "Same effect as the Start button of a widget that owns a botting tree.",
        },
        {
            "command": "widgets.start_at_step",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["widget_must_be_enabled", "widget_must_own_a_botting_tree", "reject_if_loading"],
            "note": "Rebuild and start the botting tree at a named planner step, like the widget's Start At control.",
        },
        {
            "command": "widgets.stop",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["widget_must_own_a_botting_tree"],
        },
        {
            "command": "widgets.reload",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["reject_if_loading"],
            "note": "Re-runs the manager's discovery: every widget is disabled and reimported, then re-enabled if it was.",
        },
        {
            "command": "widgets.config.get",
            "access": "read",
            "safety": "safe",
            "kind": "curated",
            "scope": "widgets",
            "note": "The settings a widget declares for the bridge, plus whether they are writable right now.",
        },
        {
            "command": "widgets.config.set",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "widgets",
            "guards": ["reject_if_loading"],
            "note": "Writes through the widget's own setter; the widget answers with the reason when it refuses.",
        },
        {
            "command": "shmem.send_command",
            "access": "write",
            "safety": "guarded",
            "kind": "curated",
            "scope": "shmem",
            "guards": ["receiver_email_required", "shared_memory_send_must_succeed"],
        },
        {
            "command": "<namespace>.list_methods",
            "access": "read",
            "safety": "safe",
            "kind": "reflection",
            "scope": "dynamic",
            "note": "Dynamic reflection over registered bridge namespaces.",
        },
        {
            "command": "<namespace>.call",
            "access": "dynamic",
            "safety": "restricted",
            "kind": "reflection",
            "scope": "dynamic",
            "note": "Dynamic invocation over registered bridge namespaces; caller should apply allowlists.",
        },
    ]


def _handle_command(request: dict[str, Any]) -> dict[str, Any]:
    request_id = str(request.get("request_id") or "")
    command = str(request.get("command") or "")
    params = request.get("params", {})
    if not isinstance(params, dict):
        return make_error_response(request_id, "validation_params", "params must be object")

    try:
        if command == "system.ping":
            return make_response(request_id, {"pong": True, "time_ms": _now_ms()})

        if command == "system.list_namespaces":
            return make_response(
                request_id,
                {
                    "namespaces": [item["namespace"] for item in _namespace_descriptions()],
                    "details": _namespace_descriptions(),
                    "note": "Use <namespace>.list_methods and <namespace>.call",
                },
            )

        if command == "system.list_commands":
            return make_response(
                request_id,
                {
                    "commands": _command_registry(),
                    "note": "Use this metadata to distinguish read-only, guarded, and reflection-driven commands.",
                },
            )

        if command == "client.describe":
            return make_response(
                request_id,
                {
                    "session_id": STATE.session_id,
                    "connected": STATE.connected,
                    "client": STATE.get_client_meta(),
                    "metrics": {
                        "pending_ops": len(STATE.pending_ops),
                        "requests_processed": STATE.requests_processed,
                        "responses_sent": STATE.responses_sent,
                    },
                },
            )

        if command == "map.get_state":
            return make_response(request_id, _map_state())

        if command == "player.get_state":
            return make_response(request_id, _player_state())

        if command in (
            "widgets.list",
            "widgets.status",
            "widgets.enable",
            "widgets.disable",
            "widgets.start",
            "widgets.start_at_step",
            "widgets.stop",
            "widgets.reload",
            "widgets.config.get",
            "widgets.config.set",
        ):
            if command == "widgets.list":
                manager = _widget_handler()
                records = [
                    _widget_payload(widget, include_step_names=False)
                    for widget in (getattr(manager, "widgets", {}) or {}).values()
                ]
                records.sort(key=lambda record: record["name"].lower())
                return make_response(request_id, {"count": len(records), "widgets": records})

            if command == "widgets.reload":
                if Map.IsMapLoading():
                    return make_error_response(
                        request_id, "guard_map_loading", "map is loading", retryable=True
                    )
                manager = _widget_handler()
                started_before = [
                    str(getattr(widget, "plain_name", "") or "")
                    for widget in (getattr(manager, "widgets", {}) or {}).values()
                    if (_widget_payload(widget).get("botting_tree") or {}).get("started") is True
                ]
                STATE.pending_widget_reload = True
                return make_response(
                    request_id,
                    {
                        "scheduled": True,
                        "started_before": started_before,
                        "note": (
                            "The manager disables and reimports every widget on the next frame; "
                            "widgets enabled now come back enabled, running trees do not."
                        ),
                    },
                )

            name = str(params.get("name") or "").strip()
            if not name:
                return make_error_response(request_id, "validation_name", "name required")

            if (
                command in ("widgets.enable", "widgets.start", "widgets.start_at_step")
                and Map.IsMapLoading()
            ):
                return make_error_response(
                    request_id, "guard_map_loading", "map is loading", retryable=True
                )

            manager, widget = _find_widget(name)
            if widget is None:
                return make_error_response(request_id, "widget_not_found", f"no widget named {name}")
            plain_name = str(getattr(widget, "plain_name", "") or name)
            # Mutations address the widget by its full id: two widgets can share a
            # file name in different folders, and the plain name would not tell
            # them apart. The plain name stays in the payload for human reading.
            widget_id = str(getattr(widget, "folder_script_name", "") or plain_name)

            if command.startswith("widgets.config.") and getattr(widget, "module", None) is None:
                return make_error_response(
                    request_id,
                    "widget_module_missing",
                    f"{plain_name} has no loaded module; enable it first",
                )

            if command == "widgets.status":
                return make_response(request_id, _widget_payload(widget))

            if command == "widgets.config.get":
                getter, _setter = _widget_config_functions(widget)
                if getter is None:
                    return make_error_response(
                        request_id,
                        "widget_config_unavailable",
                        f"{plain_name} declares no bridge_config_get",
                    )
                try:
                    config = getter()
                except Exception as exc:
                    return make_error_response(
                        request_id, "widget_config_error", f"get: {exc}"
                    )
                return make_response(request_id, {"id": widget_id, "name": plain_name, "config": config})

            if command == "widgets.config.set":
                if Map.IsMapLoading():
                    return make_error_response(
                        request_id, "guard_map_loading", "map is loading", retryable=True
                    )
                values = params.get("values")
                if not isinstance(values, dict) or not values:
                    return make_error_response(
                        request_id, "validation_values", "values must be a non-empty object"
                    )
                _getter, setter = _widget_config_functions(widget)
                if setter is None:
                    return make_error_response(
                        request_id,
                        "widget_config_unavailable",
                        f"{plain_name} declares no bridge_config_set",
                    )
                try:
                    result = setter(values)
                except Exception as exc:
                    return make_error_response(
                        request_id, "widget_config_error", f"set: {exc}"
                    )
                refusal = result.get("error") if isinstance(result, dict) else None
                if isinstance(refusal, dict):
                    return make_error_response(
                        request_id,
                        str(refusal.get("code") or "widget_config_rejected"),
                        str(refusal.get("message") or "the widget refused the change"),
                    )
                if not isinstance(result, dict):
                    return make_error_response(
                        request_id,
                        "widget_config_error",
                        "the widget's setter returned no record",
                    )
                payload = {"id": widget_id, "name": plain_name}
                payload.update(result)
                return make_response(request_id, payload)

            if command == "widgets.enable":
                manager.enable_widget(widget_id)
                return make_response(request_id, _widget_payload(widget))

            if command == "widgets.disable":
                manager.disable_widget(widget_id)
                return make_response(request_id, _widget_payload(widget))

            # start/stop only mean something for a widget that owns a botting tree.
            module = getattr(widget, "module", None)
            if module is None:
                return make_error_response(
                    request_id,
                    "widget_module_missing",
                    f"{plain_name} has no loaded module; enable it first",
                )
            tree, tree_error = _resolve_botting_tree(module)
            if tree is None:
                if tree_error:
                    return make_error_response(
                        request_id,
                        "widget_tree_failed",
                        f"{plain_name}: {tree_error}",
                    )
                return make_error_response(
                    request_id,
                    "widget_has_no_botting_tree",
                    f"{plain_name} does not own a botting tree",
                )

            was_started = bool(tree.IsStarted())
            if command == "widgets.start":
                if not bool(getattr(widget, "enabled", False)):
                    return make_error_response(
                        request_id, "guard_widget_disabled", f"{plain_name} is not enabled"
                    )
                tree.Start()
            elif command == "widgets.start_at_step":
                if not bool(getattr(widget, "enabled", False)):
                    return make_error_response(
                        request_id, "guard_widget_disabled", f"{plain_name} is not enabled"
                    )
                step_name = str(params.get("step") or "").strip()
                if not step_name:
                    return make_error_response(request_id, "validation_step", "step required")
                step_names = [str(name) for name in tree.GetNamedPlannerStepNames()]
                if not step_names:
                    return make_error_response(
                        request_id,
                        "widget_has_no_named_planner_steps",
                        f"{plain_name} has no named planner steps",
                    )
                if step_name not in step_names:
                    return make_error_response(
                        request_id,
                        "validation_step",
                        f"unknown planner step {step_name!r}; valid values: {', '.join(step_names)}",
                    )
                try:
                    restarted = bool(
                        tree.RestartFromNamedPlannerStep(step_name, auto_start=True)
                    )
                except Exception as exc:
                    return make_error_response(
                        request_id,
                        "widget_start_at_step_failed",
                        f"{plain_name}: {type(exc).__name__}: {exc}",
                    )
                if not restarted:
                    return make_error_response(
                        request_id,
                        "widget_has_no_named_planner_steps",
                        f"{plain_name} did not restart from {step_name!r}",
                    )
            else:
                tree.Stop()
            payload = _widget_payload(widget)
            payload["was_started"] = was_started
            return make_response(request_id, payload)

        if command == "agent.list":
            group = str(params.get("group") or "all").lower()
            getter_map = {
                "all": AgentArray.GetAgentArray,
                "ally": AgentArray.GetAllyArray,
                "enemy": AgentArray.GetEnemyArray,
                "item": AgentArray.GetItemArray,
                "gadget": AgentArray.GetGadgetArray,
                "npc": AgentArray.GetNPCMinipetArray,
            }
            getter = getter_map.get(group)
            if getter is None:
                return make_error_response(request_id, "validation_group", f"unsupported group: {group}")
            return make_response(request_id, {"group": group, "agents": [int(a) for a in getter()]})

        if command == "agent.get_info":
            agent_id = int(params.get("agent_id") or 0)
            if agent_id <= 0 or not Agent.IsValid(agent_id):
                return make_error_response(request_id, "invalid_agent", "agent not valid")
            x, y = Agent.GetXY(agent_id)
            return make_response(
                request_id,
                {
                    "agent_id": agent_id,
                    "xy": {"x": float(x), "y": float(y)},
                    "z_plane": int(Agent.GetZPlane(agent_id)),
                },
            )

        if command.endswith(".list_methods") or command.endswith(".call"):
            namespace, suffix = command.rsplit(".", 1)
            targets = _generic_targets()
            target_info = targets.get(namespace)
            if target_info is not None:
                display_name, target_obj = target_info
                if suffix == "list_methods":
                    return make_response(
                        request_id,
                        {"namespace": namespace, "class": display_name, "methods": _list_public_callables(target_obj)},
                    )
                if suffix == "call":
                    return _invoke_class_method(target_obj, display_name, params, request_id)

        if command == "map.travel":
            map_id = int(params.get("map_id") or 0)
            if map_id <= 0:
                return make_error_response(request_id, "invalid_map_id", "map_id must be > 0")
            if bool(params.get("reject_if_loading", True)) and Map.IsMapLoading():
                return make_error_response(request_id, "guard_map_loading", "map is loading", retryable=True)
            if bool(params.get("reject_if_cinematic", True)) and Map.IsInCinematic():
                return make_error_response(request_id, "guard_cinematic", "in cinematic", retryable=True)
            mode = str(params.get("mode") or "travel")
            if mode == "region":
                Map.TravelToRegion(
                    map_id,
                    int(params.get("server_region") or 0),
                    int(params.get("district_number") or 0),
                    int(params.get("language") or 0),
                )
            elif mode == "district":
                Map.TravelToDistrict(
                    map_id,
                    int(params.get("district") or 0),
                    int(params.get("district_number") or 0),
                )
            else:
                Map.Travel(map_id)
            _register_op(
                request_id,
                {
                    "state": "queued",
                    "kind": "local_queue",
                    "meta": {"action": "map.travel", "map_id": map_id},
                    "probe": {"type": "map_id", "map_id": map_id},
                },
            )
            return make_response(request_id, {"accepted": True, "result_mode": "queued", "queue": "ACTION"})

        if command == "map.skip_cinematic":
            if bool(params.get("reject_if_not_cinematic", True)) and not Map.IsInCinematic():
                return make_error_response(request_id, "guard_not_cinematic", "not in cinematic")
            Map.SkipCinematic()
            _register_op(
                request_id,
                {
                    "state": "queued",
                    "kind": "local_queue",
                    "meta": {"action": "map.skip_cinematic"},
                    "probe": {"type": "not_cinematic"},
                },
            )
            return make_response(request_id, {"accepted": True, "result_mode": "queued", "queue": "TRANSITION"})

        if command == "ops.get_status":
            tracked_id = str(params.get("request_id") or "")
            if not tracked_id:
                return make_error_response(request_id, "validation_request_id", "request_id required")
            op = STATE.pending_ops.get(tracked_id)
            if op is None:
                return make_response(request_id, {"request_id": tracked_id, "state": "expired"})
            return make_response(request_id, _status_payload(op))

        if command == "shmem.send_command":
            sender_email = Player.GetAccountEmail()
            receiver_email = str(params.get("receiver_email") or "")
            if not receiver_email:
                return make_error_response(request_id, "validation_receiver", "receiver_email required")
            raw_command = params.get("command")
            if isinstance(raw_command, str):
                try:
                    command_enum = SharedCommandType[raw_command]
                except KeyError:
                    return make_error_response(request_id, "validation_command", f"unknown command: {raw_command}")
            else:
                try:
                    command_enum = SharedCommandType(int(raw_command))
                except Exception:
                    return make_error_response(request_id, "validation_command", "invalid command")
            raw_params = params.get("msg_params", [0, 0, 0, 0])
            if not isinstance(raw_params, (list, tuple)):
                return make_error_response(request_id, "validation_msg_params", "msg_params must be list")
            msg_params = [float(v) for v in list(raw_params)[:4]]
            while len(msg_params) < 4:
                msg_params.append(0.0)
            extra_data = params.get("extra_data", [])
            if not isinstance(extra_data, (list, tuple)):
                return make_error_response(request_id, "validation_extra_data", "extra_data must be list")
            msg_index = GLOBAL_CACHE.ShMem.SendMessage(
                sender_email,
                receiver_email,
                command_enum,
                tuple(msg_params),
                tuple(str(v) for v in extra_data),
            )
            if msg_index < 0:
                return make_error_response(request_id, "shmem_send_failed", "shared memory send failed")
            _register_op(
                request_id,
                {
                    "state": "queued",
                    "kind": "remote_message",
                    "meta": {"receiver_email": receiver_email, "message_index": int(msg_index), "command": command_enum.name},
                    "probe": {"type": "shmem_message", "receiver_email": receiver_email, "message_index": int(msg_index)},
                },
            )
            return make_response(
                request_id,
                {
                    "accepted": True,
                    "result_mode": "async",
                    "transport": "shmem",
                    "message_index": int(msg_index),
                    "receiver_email": receiver_email,
                },
            )

        return make_error_response(request_id, "not_supported", f"unsupported command: {command}")
    except Exception as exc:
        return make_error_response(request_id, "internal_error", str(exc))


def _update_pending_ops():
    now = _now_ms()
    for request_id, op in list(STATE.pending_ops.items()):
        state = str(op.get("state") or "")
        if state in {"completed", "failed"}:
            if now - int(op.get("updated_ms", now)) > STATE.cleanup_ttl_ms:
                STATE.pending_ops.pop(request_id, None)
            continue
        probe = op.get("probe", {})
        if not isinstance(probe, dict):
            continue
        try:
            ptype = probe.get("type")
            if ptype == "map_id":
                target_map_id = int(probe.get("map_id") or 0)
                if target_map_id > 0 and Map.IsMapReady() and Map.GetMapID() == target_map_id:
                    _set_op_state(request_id, "completed")
            elif ptype == "not_cinematic":
                if not Map.IsInCinematic():
                    _set_op_state(request_id, "completed")
            elif ptype == "shmem_message":
                receiver = str(probe.get("receiver_email") or "")
                target_index = int(probe.get("message_index") or -1)
                found = False
                for msg_index, message in GLOBAL_CACHE.ShMem.GetAllMessages():
                    if int(msg_index) != target_index:
                        continue
                    if str(getattr(message, "ReceiverEmail", "")) != receiver:
                        continue
                    found = True
                    active = bool(getattr(message, "Active", False))
                    running = bool(getattr(message, "Running", False))
                    if running:
                        _set_op_state(request_id, "running")
                    if not active and not running:
                        _set_op_state(request_id, "completed")
                    break
                if not found:
                    _set_op_state(request_id, "completed")
        except Exception as exc:
            _set_op_state(request_id, "failed", {"code": "probe_error", "message": str(exc)})


def _process_inbox():
    while True:
        try:
            request = STATE.inbox.get_nowait()
        except queue.Empty:
            break
        request_id = str(request.get("request_id") or "")
        try:
            response = _handle_command(request)
        except Exception as exc:
            response = make_error_response(request_id, "internal_error", str(exc))
        STATE._enqueue_response(response)
        STATE.requests_processed += 1


def _run_pending_widget_reload():
    """Ask the manager for a full widget reload, once per scheduled request.

    `WidgetManager.reload_widgets()` disables every enabled widget before it
    rediscovers them, and this widget's `on_disable` closes the bridge socket.
    The reply to a command is queued after its handler returns and the socket
    loop is what flushes it, so closing the socket inside the handler would lose
    the answer: the command only schedules the reload and `main()` runs it.
    """
    if not STATE.pending_widget_reload:
        return
    STATE.pending_widget_reload = False
    reloader = getattr(_widget_handler(), "reload_widgets", None)
    if not callable(reloader):
        STATE.last_error = "widgets.reload: the manager exposes no reload_widgets"
        return
    reloader()


def on_enable():
    """Reopen the socket after the manager enables the widget again.

    A freshly imported module is left to `main()`, which loads the saved
    settings first; the start that needs them belongs to that path.
    """
    if INI_KEY:
        STATE.start()


def on_disable():
    """Close the socket when the manager disables the widget.

    Without this the thread outlives the module that owns it: the manager
    imports this file fresh on every load, and a stale loop would keep answering
    with the command table it was started with, as a second session.
    """
    STATE.stop()


def tooltip():
    PyImGui.begin_tooltip()
    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored(MODULE_NAME, title_color.to_tuple_normalized())
    ImGui.pop_font()
    PyImGui.separator()
    PyImGui.text("TCP bridge client for the external bridge daemon.")
    PyImGui.text("Executes namespaced commands in the injected runtime.")
    PyImGui.end_tooltip()


def draw():
    if not INI_KEY:
        return
    if ImGui.Begin(INI_KEY, MODULE_NAME, flags=PyImGui.WindowFlags.AlwaysAutoResize):
        PyImGui.text(f"Connected: {STATE.connected}")
        PyImGui.text(f"Daemon: {STATE.daemon_host}:{STATE.daemon_port}")
        PyImGui.text(f"HWND: {STATE.get_hwnd()}")
        PyImGui.text(f"PID: {STATE.get_pid()}")
        PyImGui.text(f"Session: {STATE.session_id or '-'}")
        PyImGui.separator()
        PyImGui.text(f"Inbox: {STATE.inbox.qsize()}")
        PyImGui.text(f"Outbox: {STATE.outbox.qsize()}")
        PyImGui.text(f"Pending ops: {len(STATE.pending_ops)}")
        PyImGui.text(f"Req processed: {STATE.requests_processed}")
        PyImGui.text(f"Resp sent: {STATE.responses_sent}")
        if STATE.last_error:
            PyImGui.separator()
            PyImGui.text_wrapped(f"Last error: {STATE.last_error}")

        _, STATE.ui_host = _coerce_input_text_result(
            PyImGui.input_text("Host", STATE.ui_host),
            STATE.ui_host,
        )

        _, STATE.ui_port = _coerce_input_int_result(
            PyImGui.input_int("Port", int(STATE.ui_port)),
            int(STATE.ui_port),
        )

        # Some PyImGui builds in this project do not support the password-flags overload.
        _, STATE.ui_token = _coerce_input_text_result(
            PyImGui.input_text("Token", STATE.ui_token),
            STATE.ui_token,
        )

        if PyImGui.button("Apply Connection Settings"):
            _apply_connection_settings()
        PyImGui.same_line(0, 8)
        if PyImGui.button("Reset Draft"):
            STATE.ui_host = STATE.daemon_host
            STATE.ui_port = STATE.daemon_port
            STATE.ui_token = STATE.auth_token

        if PyImGui.button("Reconnect"):
            STATE.stop()
            STATE.start()
    ImGui.End(INI_KEY)


def main():
    global INI_KEY
    try:
        if not INI_KEY:
            INI_KEY = Settings(f"{INI_PATH}/{INI_FILENAME}", "account").name
            if not INI_KEY:
                return
            _load_settings()
            STATE.start()
        _process_inbox()
        _update_pending_ops()
        _run_pending_widget_reload()
    except Exception as exc:
        STATE.last_error = f"main: {exc}"
        try:
            PySystem.Console.Log(MODULE_NAME, traceback.format_exc(), PySystem.Console.MessageType.Error)
        except Exception:
            pass


if __name__ == "__main__":
    main()
