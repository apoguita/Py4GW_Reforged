"""Starts the bridge client, which lives in `apps/bridge/injected_client.py`.

The package is dropped from ``sys.modules`` before the import on purpose. The widget loader gives this file a fresh
module name every time it loads, but a plain package import resolves from ``sys.modules``, so without this a reload
keeps the code from the last client start.
"""

from py4gw.engine.basics.Utils import Utils

Utils.ClearSubModules("apps.bridge")

from apps.bridge.injected_client import draw  # noqa: E402
from apps.bridge.injected_client import main  # noqa: E402
from apps.bridge.injected_client import on_disable  # noqa: E402
from apps.bridge.injected_client import on_enable  # noqa: E402

__all__ = ["draw", "main", "on_disable", "on_enable"]  # What the widget loader calls.
