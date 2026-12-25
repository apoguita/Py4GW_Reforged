import traceback

import PySystem

from py4gw.engine.basics.ActionQueue import ActionQueueManager
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.ui.HotkeyManager import HOTKEY_MANAGER
from py4gw.engine.basics.ui.Overlay import Overlay
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

#do not ever disable this module, it is the main module for everything
MODULE_NAME = "Environment Upkeeper"

__widget__ = {
    "name": "Environment Upkeeper",
    "enabled": True,
    "category": "Coding",
    "subcategory": "Environment",
    "icon": "ICON_TREE",
    "quickdock": False,
    "hidden": True ##special category for Environment Upkeeper (do not use)
}

class WidgetConfig:
    def __init__(self):
        self.action_queue_manager = ActionQueueManager()
        # The loot singleton is kept alive by holding it.
        from py4gw.engine.systems.system_settings.loot_filters import LootFilters

        self.loot_config = LootFilters()

        self.overlay = Overlay()
        
        self.throttle_action_queue = ThrottledTimer(50)
        self.throttle_transition_queue = ThrottledTimer(50)
        self.throttle_loot_queue = ThrottledTimer(1250)
        self.throttle_merchant_queue = ThrottledTimer(750)
        self.throttle_salvage_queue = ThrottledTimer(325)
        self.throttle_identify_queue = ThrottledTimer(250)
        self.throttle_fast_queue = ThrottledTimer(20)

widget_config = WidgetConfig()

def main():
    global widget_config

    HOTKEY_MANAGER.update()
    
    if Routines.Checks.Map.MapValid():
        GLOBAL_CACHE._update_cache()
    else:
        # A map change makes every agent/item id meaningless, so the loot class clears its own
        # session ids. Driving it from here as well keeps the old behaviour when the map is invalid.
        from py4gw.engine.systems.system_settings.loot_filters import LootFilters

        LootFilters().on_map_change()
    
    for routine in GLOBAL_CACHE.Coroutines[:]:
        try:
            next(routine)
        except StopIteration:
            if routine in GLOBAL_CACHE.Coroutines:
                GLOBAL_CACHE.Coroutines.remove(routine)
        except Exception as exc:
            # Retire one failed command and continue servicing the remaining list.
            ConsoleLog(
                MODULE_NAME,
                f"Shared coroutine failed and was retired: {exc}\n{traceback.format_exc()}",
                PySystem.Console.MessageType.Error,
            )
            if routine in GLOBAL_CACHE.Coroutines:
                GLOBAL_CACHE.Coroutines.remove(routine)
    
    if Map.IsMapLoading() or Map.IsInCinematic():
        widget_config.action_queue_manager.ResetNonTransitionQueues()
        
        if widget_config.throttle_transition_queue.IsExpired():
            widget_config.action_queue_manager.ProcessQueue("TRANSITION")
            widget_config.throttle_transition_queue.Reset()
        return
    
    if not Routines.Checks.Map.MapValid():
        return
    
    if widget_config.throttle_action_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("ACTION")
        widget_config.throttle_action_queue.Reset()
        
    if widget_config.throttle_loot_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("LOOT")
        widget_config.throttle_loot_queue.Reset()
        
    if widget_config.throttle_merchant_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("MERCHANT")
        widget_config.throttle_merchant_queue.Reset()
        
    if widget_config.throttle_salvage_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("SALVAGE")
        widget_config.throttle_salvage_queue.Reset()
        
    if widget_config.throttle_identify_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("IDENTIFY")
        widget_config.throttle_identify_queue.Reset()
        
    if widget_config.throttle_fast_queue.IsExpired():
        widget_config.action_queue_manager.ProcessQueue("FAST")
        widget_config.throttle_fast_queue.Reset()
        
    widget_config.overlay.UpkeepTextures()
         
    
if __name__ == "__main__":
    main()
