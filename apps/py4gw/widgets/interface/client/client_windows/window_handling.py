
import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.interface.client.client_windows.settings import Settings

MODULE_NAME = "MultiBoxing"

def set_window_active(acc: AccountStruct, settings: Settings, ctrl_pressed: bool = False):
    try:
        ConsoleLog(MODULE_NAME, f"Setting window active for account: {acc.AccountEmail}", PySystem.Console.MessageType.Info,False)
        account_mail = settings.get_account_mail()
        
        # if ctrl_pressed:
        #     while PyImGui.get_io().key_ctrl:
        #         yield from Routines.Yield.wait(100)
                
        # if settings.move_slave_to_main and not ctrl_pressed:
        #     main_region = settings.main_region
        #     if main_region:
                
        #         if account_mail:
        #             GLOBAL_CACHE.ShMem.SendMessage(account_mail, acc.AccountEmail, SharedCommandType.SetWindowGeometry, (main_region.x, main_region.y, main_region.w, main_region.h))

        GLOBAL_CACHE.ShMem.SendMessage(account_mail, acc.AccountEmail, SharedCommandType.SetWindowActive, (0,0,0,0))
    except Exception as e:
        ConsoleLog(MODULE_NAME, f"Error setting window active: {e}", message_type=1)
    pass


def is_window_active() -> bool:
    try:
        # user32 = ctypes.windll.user32
        # foreground_window = user32.GetForegroundWindow()
        # gw_window = PySystem.Console.get_gw_window_handle()
        return PySystem.window.is_window_active()
    
    except Exception as e:
        ConsoleLog(MODULE_NAME, f"Error checking if window is active: {e}", PySystem.Console.MessageType.Error)
        return False

def set_window_title(title: str):
    try:
        PySystem.window.set_window_title(title)
    except Exception as e:
        ConsoleLog(MODULE_NAME, f"Error setting window title: {e}", message_type=1)
    pass
