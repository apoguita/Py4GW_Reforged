
import PySystem

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines

Utils.ClearSubModules("ItemHandling")
Utils.ClearSubModules("ItemManager")
Utils.ClearSubModules("frenkeyLib")

from py4gw.widgets.items.inventory.item_manager.btrees import TraderPriceCheckManager
from py4gw.widgets.items.inventory.item_manager.config import Config
from py4gw.widgets.items.inventory.item_manager.ui import UI

MODULE_NAME = "Item Manager"

MODULE_CONFIG = Config()
MODULE_UI : UI | None = None
def _tick_trader_price_check() -> None:
    previous_kind = TraderPriceCheckManager.get_kind()
    state = TraderPriceCheckManager.tick()
    current_kind = TraderPriceCheckManager.get_kind()

    if current_kind is not None and current_kind != previous_kind:
        PySystem.Console.Log(
            MODULE_NAME,
            f"Starting trader price check for {current_kind}.",
            PySystem.Console.MessageType.Info,
        )

    if state is None:
        return

    if state.name == "RUNNING":
        return

    quote_count, failed_count, skipped_count = TraderPriceCheckManager.summary()
    finished_kind = current_kind or previous_kind
    if state.name == "SUCCESS" and finished_kind is not None:
        checked_type = "rune / insignia" if finished_kind == "runes" else "material"
        PySystem.Console.Log(
            MODULE_NAME,
            f"Finished {checked_type} trader price check. Collected {quote_count} quotes, failed {failed_count}, skipped {skipped_count}.",
            PySystem.Console.MessageType.Success,
        )
    elif finished_kind is not None:
        PySystem.Console.Log(
            MODULE_NAME,
            f"Trader price check for {finished_kind} failed.",
            PySystem.Console.MessageType.Warning,
        )

def configure():    
    pass


def main():
    global MODULE_UI
    
    try:
        if not Routines.Checks.Map.MapValid():
            return
        
        if not MODULE_CONFIG._ensure_ini():
            return
        
        if MODULE_UI is None:
            PySystem.Console.Log(MODULE_NAME, "Initializing UI...", PySystem.Console.MessageType.Info)
            MODULE_UI = UI(MODULE_CONFIG)
            MODULE_UI.floating_button.load_visibility()
        
        MODULE_UI.draw()
        _tick_trader_price_check()
    
    except Exception as e:
        PySystem.Console.Log(MODULE_NAME, f"Error: {e}", PySystem.Console.MessageType.Error)
        raise

# These functions need to be available at module level
__all__ = ['main', 'configure']
