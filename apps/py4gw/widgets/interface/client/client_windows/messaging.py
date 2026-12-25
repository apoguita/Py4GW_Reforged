from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.interface.client.client_windows.enum import MultiBoxingMessageType

MODULE_NAME = "MultiBoxing"

def position_clients(account_mail, regions, accounts):
    for acc in accounts:
        if not acc.AccountEmail:
            continue
        
        ConsoleLog(MODULE_NAME, f"Positioning client for account: {acc.AccountEmail}")
        
        region = next(
            (r for r in regions if r.account == acc.AccountEmail), None) if regions else None

        if region:
            GLOBAL_CACHE.ShMem.SendMessage(account_mail, acc.AccountEmail, SharedCommandType.SetWindowGeometry, (region.x, region.y, region.w, region.h))

    pass


def send_reload_settings(settings):
    ConsoleLog(MODULE_NAME, "Sending reload settings command to all clients.", Console.MessageType.Info)
    for acc in settings.accounts:
        GLOBAL_CACHE.ShMem.SendMessage(settings.get_account_mail(
        ), acc.AccountEmail, SharedCommandType.MultiBoxing, (MultiBoxingMessageType.ReloadSettings.value, 0, 0, 0))
    pass


current_account = ""

def handle_reload_settings(index, message):
    from py4gw.widgets.interface.client.client_windows.settings import Settings
            
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(current_account, index)
    Settings().load_settings()
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(current_account, index)

def HandleReceivedMessages():
    global current_account
    
    if not current_account or current_account != Player.GetAccountEmail():
        current_account = Player.GetAccountEmail()
        
        if not current_account:
            return
    
    messages = GLOBAL_CACHE.ShMem.GetAllMessages()
    messages = [msg for msg in messages if msg[1].Command == SharedCommandType.MultiBoxing and msg[1].ReceiverEmail == current_account]

    for index, message in messages:
        param = int(message.Params[0] if len(message.Params) > 0 else 0)        
        msg_type = MultiBoxingMessageType(param) if param in [e.value for e in MultiBoxingMessageType] else None    
        
        match msg_type:
            case MultiBoxingMessageType.ReloadSettings:
                handle_reload_settings(index, message)
            
            case _:
                GLOBAL_CACHE.ShMem.MarkMessageAsFinished(current_account, index)
                        
