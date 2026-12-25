"""Py4GW widget host — the always-on script the C++ DLL runs (`g_widget_host`).

The DLL calls this module's ``main()`` **every draw frame** (via ExecuteDraw, which runs both
``draw()`` and ``main()``). It has two jobs now:

  1. **Bootstrap once** — resolve the manager settings key, discover widgets, apply the saved
     enabled-state (forcing System widgets on). Widgets then run via their C++ PyCallbacks.
  2. **Render the launchpad every frame** — the launchpad (LaunchBar) is the widget-manager UI,
     and this always-on host is where it must be drawn (HEAD drew the old WM UI here). Without
     this the launchpad has no host and nothing appears on screen.

Both are made bulletproof: a missing/broken settings file must never stop the launchpad — the
cornerstone UI — from rendering.
"""

import os
import sys

# The DLL only adds this folder to the search path; `py4gw` is in `apps`.
_APPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apps")
if _APPS not in sys.path:
    sys.path.insert(0, _APPS)

from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.game.combat_events import combat_events as CombatEvents  # noqa: F401  Importing it starts the combat event listener.
from py4gw.engine.systems.hero_ai import interrupt  # noqa: F401  Importing it starts watching casts to interrupt.
from py4gw.engine.systems.launch_bar.launchpad import register_launchpad_once
from py4gw.engine.systems.widget_loader.widget_manager import WidgetHandler
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

MODULE_NAME = "Widget Manager"

widget_manager: WidgetHandler = get_widget_handler()

INI_KEY = ""
INI_PATH = "Widgets/WidgetManager"
INI_FILENAME = "WidgetManager.ini"


def _log(msg: str) -> None:
    try:
        import PySystem

        PySystem.Console.Log(MODULE_NAME, msg, PySystem.Console.MessageType.Warning)
    except Exception:
        pass


def _bootstrap_once() -> None:
    """Resolve settings + discover widgets + apply saved state. Retries each frame until done."""

    global INI_KEY
    if INI_KEY:
        return
    try:
        if not os.path.exists(INI_PATH):
            os.makedirs(INI_PATH, exist_ok=True)

        cfg = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")
        key = cfg.name
        if not key:
            return  # settings not ready yet — retry next frame (launchpad still renders below)

        # Order is load-bearing: MANAGER_INI_KEY must be set before discovery (it reads each
        # widget's saved-enabled state during load), then _apply_ini_configuration re-applies
        # and force-enables System widgets.
        INI_KEY = key
        widget_manager.MANAGER_INI_KEY = INI_KEY
        widget_manager.discover()
        widget_manager.enable_all = bool(cfg.get_bool("Configuration", "enable_all", True))
        widget_manager._apply_ini_configuration()
    except Exception as exc:
        _log("bootstrap error (will retry): %s" % exc)


def update():
    return  # widgets run via C++ callbacks; nothing on the update loop here


def draw():
    return  # nothing here; the launchpad renders via its own registered Draw callback


def main():
    """Called every draw frame by the widget host. Now only lifecycle: register the launchpad
    callback once and run the settings/discovery bootstrap once. The launchpad itself renders
    through its own Draw callback, so this host's steady-state per-frame cost is ~nil."""

    register_launchpad_once()
    _bootstrap_once()


if __name__ == "__main__":
    main()
