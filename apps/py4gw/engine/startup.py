"""Runs once, before anything else in `py4gw`: names available everywhere, `print` to the console, Python packages."""

import builtins
import os
import subprocess
import sys
import types as _types

import PyAgentEvents
import PyDXOverlay
import PyGameThread
import PyInventory
import PyPing
import PySystem

from py4gw.engine.basics.Console import ConsoleLog


def find_system_python():
    try:
        python_path = subprocess.check_output("where python", shell=True).decode().split("\n")[0].strip()
        if python_path and os.path.exists(python_path):
            return os.path.dirname(python_path)
    except Exception:
        pass
    return sys.prefix if sys.prefix and os.path.exists(sys.prefix) else None

system_python_path = find_system_python()
if system_python_path:
    site_packages_path = os.path.join(system_python_path, "Lib", "site-packages")
    if site_packages_path not in sys.path:
        sys.path.append(site_packages_path)
    os.environ["PATH"] = site_packages_path + os.pathsep + os.environ["PATH"]

# Widgets may use these without importing them.
builtins.Console = PySystem.Console
builtins.ConsoleLog = ConsoleLog
builtins.PySystem = PySystem
builtins.PyPing = PyPing
builtins.PyGameThread = PyGameThread
builtins.PyDXOverlay = PyDXOverlay
builtins.PyAgentEvents = PyAgentEvents

# ── Reforged: PyInventory.Bag.GetItems() returns dicts.
#    Convert each dict to a SimpleNamespace so all legacy attribute-access
#    callers (item.model_id, item.item_id, item.quantity, item.slot, …)
#    work retroactively. ──
_Bag = PyInventory.Bag
_orig_Bag_GetItems = _Bag.GetItems
def _wrapped_Bag_GetItems(self):
    items = _orig_Bag_GetItems(self)
    return [_types.SimpleNamespace(**item) if isinstance(item, dict) else item for item in (items or [])]
_Bag.GetItems = _wrapped_Bag_GetItems


class Py4GWLogger:
    def write(self, message):
        if message.strip():  # Avoid logging empty lines
            PySystem.Console.Log("print:", f"{message.strip()}", PySystem.Console.MessageType.Info)

    def flush(self):  
        pass  # Required for sys.stdout but does nothing
    
class Py4GWLoggerError:
    def write(self, message):
        if message.strip():  # Avoid logging empty lines
            PySystem.Console.Log("print:", f"{message.strip()}", PySystem.Console.MessageType.Error)

    def flush(self):  
        pass  # Required for sys.stdout but does nothing

# Redirect Python's print output to Py4GW Console
sys.stdout = Py4GWLogger()
sys.stderr = Py4GWLoggerError()
