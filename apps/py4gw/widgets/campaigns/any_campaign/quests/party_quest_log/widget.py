

from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Quest import Quest
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.utils import SameMapOrPartyAsAccount
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler
from py4gw.widgets.campaigns._shared.quest_data import QuestNode

MODULE_NAME = "Party Quest Log"
Utils.ClearSubModules(MODULE_NAME.replace(" ", ""), log=False)
from py4gw.widgets.campaigns.any_campaign.quests.party_quest_log.quest import QuestCache
from py4gw.widgets.campaigns.any_campaign.quests.party_quest_log.settings import Settings
from py4gw.widgets.campaigns.any_campaign.quests.party_quest_log.ui import UI

settings = Settings()

UI.QuestLogWindow.window_pos = (settings.LogPosX, settings.LogPosY)
UI.QuestLogWindow.window_size = (settings.LogPosWidth, settings.LogPosHeight)

quest_cache = QuestCache()
fetch_and_handle_quests = True
previous_quest_log : list[int] = [quest.quest_id for quest in quest_cache.quest_data.quest_log.values()]
previous_character = ""

throttle = ThrottledTimer(1000)
is_party_leader = False
accounts : dict[int, AccountStruct] = {}
widget_handler = get_widget_handler()
module_info = None

def on_enable():
    global settings
    settings.load_settings()
        
    UI.QuestLogWindow.window_pos = (settings.LogPosX, settings.LogPosY)
    UI.QuestLogWindow.window_size = (settings.LogPosWidth, settings.LogPosHeight)

def configure():    
    UI.ConfigWindow.open = True
    UI.draw_configure(accounts)

def create_quest_node_generator(fresh_ids: list[int]):
    global quest_cache, previous_character
    
    for qid in fresh_ids:            
        if previous_character != Player.GetName():
            return
        
        quest_node = QuestNode(qid)
        quest_cache.quest_data.quest_log[qid] = quest_node
        
        yield from quest_node.coro_initialize()
        
def fetch_new_quests(fresh_ids: list[int]):
    GLOBAL_CACHE.Coroutines.append(create_quest_node_generator(fresh_ids))

def main():
    global quest_cache, accounts, previous_character, is_party_leader
     
    if not Map.IsMapReady() and not Map.IsInCinematic():
        return        
    
    if throttle.IsExpired():
        throttle.Reset()
        
        if Party.IsPartyLoaded():
            character_name = Player.GetName()
            quest_log = Quest.GetQuestLog()
            new_quest_ids = [q.quest_id for q in quest_log]
            
            if previous_quest_log != new_quest_ids:
                character_changed = character_name != previous_character and previous_character != "" and character_name != ""
                
                deleted_ids = [qid for qid in previous_quest_log if qid not in new_quest_ids] if not character_changed else previous_quest_log
                fresh_ids = [qid for qid in new_quest_ids if qid not in previous_quest_log] if not character_changed else new_quest_ids
                    
                for qid in deleted_ids:        
                    quest_cache.quest_data.quest_log.pop(qid, None)
                
                if fresh_ids:
                    fetch_new_quests(fresh_ids)
                
                previous_quest_log.clear()
                previous_quest_log.extend(new_quest_ids)
                previous_character = character_name
            
        accounts.clear()
        shmem_accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
        acc_mail = Player.GetAccountEmail()
        
        for acc in shmem_accounts:        
            if acc.AccountEmail != acc_mail and acc.IsSlotActive:
                if  SameMapOrPartyAsAccount(acc) and acc.AgentPartyData.PartyID == GLOBAL_CACHE.Party.GetPartyID():
                    accounts[acc.AgentData.AgentID] = acc     
        
        is_party_leader = GLOBAL_CACHE.Party.GetPartyLeaderID() == Player.GetAgentID()
            
        if fetch_and_handle_quests:    
            quest_cache.quest_data.update()
        
    UI.draw_overlays(accounts)
    
    if Map.WorldMap.IsWindowOpen():
        return
    
    UI.draw_log(quest_cache.quest_data, accounts)          


__all__ = ['main', 'configure']
