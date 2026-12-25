from dataclasses import dataclass

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.storage.Settings import Settings as IniSettings
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Timer import Timer
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.attack_speed import player_attack_time_ms
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.accounts.shared_memory.Globals import SHMEM_MAX_NUMBER_OF_SKILLS
from py4gw.engine.systems.accounts.shared_memory.HeroAIOptionStruct import HeroAIOptionStruct
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.enemy_blacklist import EnemyBlacklist

from .combat import CombatClass
from .constants import MAX_NUM_PLAYERS
from .constants import SHARED_MEMORY_FILE_NAME
from .constants import STAY_ALERT_TIME
from .globals import HeroAI_Window_varsClass
from .party_cache import PartyCache
from .targeting import GetEnemiesNearHeroes

INI_DIR = "HeroAI"
MAIN_WINDOW_INI = "main_window.ini"
CONSUMABLES_WINDOW_INI = "consumables_window.ini"
FORMATION_WINDOW_INI = "formation_window.ini"
FLAGGING_WINDOW_INI = "flagging_window.ini"

@dataclass
class GameData:
    _instance = None  # Singleton instance
    def __new__(cls, name=SHARED_MEMORY_FILE_NAME, num_players=MAX_NUM_PLAYERS):
        if cls._instance is None:
            cls._instance = super(GameData, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        self.reset()
        
        self.angle_changed = False
        self.old_angle = 0.0
      
        
    def reset(self):
        #attributes
        self.fast_casting_exists = False
        self.fast_casting_level = 0
        self.expertise_exists = False
        self.expertise_level = 0

        
        #combat field data
        self.local_in_aggro = False
        self.hero_in_aggro = False
        self.in_aggro = False
        self.leader_in_aggro = False
        self.party_in_aggro = False
        self.party_position = -1
        self.is_leader = False
        self.weapon_type = 0
              
        
    def update(self):
        from py4gw.engine.game.Map import Map
        if not Map.IsMapReady():
                return False
            
        if Map.IsInCinematic():
            return False
        
        #Player data
        self.weapon_type = Agent.GetWeaponType(Player.GetAgentID())[0]
        attributes = Agent.GetAttributes(Player.GetAgentID())
        self.fast_casting_exists = False
        self.fast_casting_level = 0
        self.expertise_exists = False
        self.expertise_level = 0
        #check for attributes
        for attribute in attributes:
            if attribute.GetName() == "Fast Casting":
                self.fast_casting_exists = True
                self.fast_casting_level = attribute.level
                
            if attribute.GetName() == "Expertise":
                self.expertise_exists = True
                self.expertise_level = attribute.level
            



        
    
@dataclass
class UIStateData:
    def __init__(self):
        self.show_classic_controls = True

class CacheData:
    _instance = None  # Singleton instance
    def __new__(cls, name=SHARED_MEMORY_FILE_NAME, num_players=MAX_NUM_PLAYERS):
        if cls._instance is None:
            cls._instance = super(CacheData, cls).__new__(cls)
            cls._instance._initialized = False  # Ensure __init__ runs only once
        return cls._instance
    
    def GetWeaponAttackAftercast(self) -> int:
        return player_attack_time_ms(caster_seconds=0.5)
    
    def __init__(self, throttle_time=75):
        if not self._initialized:
            self.account_email = ""
            self._shmem_options_valid = False
            self._last_options_slot = -1
            self._options_published = False
            self.ini_key : str = ""
            self.formation_window_ini_key : str = ""
            self.flagging_window_ini_key : str = ""
        
            self.consumables_ini_key : str = ""
            
            self.party_position : int = -1
            self.party : PartyCache = PartyCache()
            self.account_data : AccountStruct = AccountStruct()
            self.account_options : HeroAIOptionStruct = HeroAIOptionStruct()
            
            self.combat_handler = CombatClass()
            # self.HeroAI_vars: HeroAI_varsClass = HeroAI_varsClass()
            self.HeroAI_windows: HeroAI_Window_varsClass = HeroAI_Window_varsClass()
            self.name_refresh_throttle = ThrottledTimer(1000)
            self.game_throttle_time = throttle_time
            self.game_throttle_timer = Timer()
            self.game_throttle_timer.Start()
            self.shared_memory_timer = Timer()
            self.shared_memory_timer.Start()
            self.stay_alert_timer = Timer()
            self.stay_alert_timer.Start()
            self.aftercast_timer = Timer()
            self.data: GameData = GameData()
            self.auto_attack_timer = Timer()
            self.auto_attack_timer.Start()
            self.auto_attack_time =  self.GetWeaponAttackAftercast()
            self.draw_floating_loot_buttons = False
            self.reset()
            self.ui_state_data = UIStateData()
            self.follow_throttle_timer = ThrottledTimer(250)
            self.follow_throttle_timer.Start()
            self.option_show_floating_targets = True
            self.global_options = HeroAIOptionStruct()
            
            for i in range(SHMEM_MAX_NUMBER_OF_SKILLS):
                self.global_options.Skills[i] = True
                
            self.global_options.Following = True
            self.global_options.Avoidance = True
            self.global_options.Looting = True
            self.global_options.Targeting = True
            self.global_options.Combat = True
            
            self._initialized = True             
            self.in_looting_routine = False
            
        
    def reset(self):
        self.data.reset()   
        
    def _republish_options_if_slot_changed(self):
        """Re-anchor this account's HeroAI options to its current shared-memory slot.

        HeroAIOptions live at the same index as the account slot. When the C++
        writer moves this account to a new slot (expired-slot reclaim, claim
        race), the old index keeps stale options and the new index holds
        leftovers from its previous occupant. Detecting the index change and
        republishing our last valid options re-anchors them without any
        cross-account write. The first successful resolution also publishes
        once, which covers a freshly recreated shared-memory region.
        """
        if not self.account_email or not self._shmem_options_valid:
            return

        try:
            slot_index = GLOBAL_CACHE.ShMem.GetSlotByEmail(self.account_email)
        except Exception:
            return

        if slot_index == -1:
            # Slot not visible yet (or this frame); force a republish when it
            # comes back so a bounce cannot leave options orphaned.
            self._last_options_slot = -1
            return

        if slot_index != self._last_options_slot or not self._options_published:
            self._last_options_slot = slot_index
            GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(self.account_email, self.account_options)
            self._options_published = True
        
    def InAggro(self, enemy_array, aggro_range = Range.Earshot.value):
        bl = EnemyBlacklist()
        if bl.is_empty():
            return Checks.Agents.InAggro(aggro_range)
        # Blacklist active: filter enemy array manually so blacklisted enemies
        # never trigger the in-aggro state.
        player_pos = Player.GetXY()
        filtered = AgentArray.Filter.ByDistance(enemy_array, player_pos, aggro_range)
        filtered = [e for e in filtered if Agent.IsAlive(e) and not bl.is_blacklisted(e)]
        return len(filtered) > 0
    
    def GetActiveScanRange(self) -> float:
        from .settings import Settings

        if self.data.party_position == 0 or Settings().get_combat_range_mode() == Settings.COMBAT_RANGE_MODE_LEGACY:
            return Range.Earshot.value if self.stay_alert_timer.HasElapsed(STAY_ALERT_TIME) else Range.Spellcast.value

        HighRange = Range.Longbow.value if not self.data.in_aggro else Range.Spellcast.value
        LowRange = Range.Longbow.value if not self.data.in_aggro else Range.Earshot.value
        return LowRange if self.stay_alert_timer.HasElapsed(STAY_ALERT_TIME) else HighRange

    def IsHeadlessCombatPauseActive(self) -> bool:
        return bool(self.data.in_aggro or self.data.local_in_aggro)
        
    def UpdateCombat(self):
        self.combat_handler.Update(self)
        self.combat_handler.PrioritizeSkills()
        
    def Update(self):
        try:
            if not self.ini_key:
                self.ini_key = IniSettings(f"{f"{INI_DIR}/"}/{MAIN_WINDOW_INI}", "account").name

            if not self.consumables_ini_key:
                self.consumables_ini_key = IniSettings(f"{f"{INI_DIR}/"}/{CONSUMABLES_WINDOW_INI}", "account").name

            if not self.formation_window_ini_key:
                self.formation_window_ini_key = IniSettings(f"{f"{INI_DIR}/"}/{FORMATION_WINDOW_INI}", "account").name

            if not self.flagging_window_ini_key:
                self.flagging_window_ini_key = IniSettings(f"{f"{INI_DIR}/"}/{FLAGGING_WINDOW_INI}", "account").name
            
            if not self.ini_key or not self.consumables_ini_key or not self.formation_window_ini_key or not self.flagging_window_ini_key:
                return

            if not Checks.Map.MapValid():
                self.data.reset()
                self.party.reset()
                return
            

            if self.game_throttle_timer.HasElapsed(self.game_throttle_time):
                self.game_throttle_timer.Reset()
                self.account_email = Player.GetAccountEmail()
                self.data.reset()
                if self.data.update() is False:
                    self.party.reset()
                    return
                
                self.party.reset()
                self.party.update()
                
                self.account_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(self.account_email) or self.account_data

                from .utils import SameMapOrPartyAsAccount
                from .utils import detached_hero_ai_options

                shmem_account_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(self.account_email)
                if shmem_account_options is not None:
                    # Detach: the shmem struct is a live view. If this account's
                    # slot index later changes (C++ slot churn), the cached view
                    # would silently start showing another account's options.
                    self.account_options = detached_hero_ai_options(shmem_account_options)
                    self._shmem_options_valid = True

                self._republish_options_if_slot_changed()

                leader_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsByPartyNumber(0)
                if leader_options is not None:
                    self.global_options = detached_hero_ai_options(leader_options)

                self.data.party_position = int(self.account_data.AgentPartyData.PartyPosition)
                self.data.is_leader = bool(
                    getattr(self.account_data.AgentPartyData, "IsPartyLeader", False)
                    or Player.GetAgentID() == GLOBAL_CACHE.Party.GetPartyLeaderID()
                )
                
                self.data.party_in_aggro = False
                self.data.leader_in_aggro = False
                for account in self.party:
                    if not account.IsSlotActive or not SameMapOrPartyAsAccount(account):
                        continue
                    account_in_aggro = bool(account.InAggro)
                    if int(account.AgentPartyData.PartyPosition) == 0:
                        self.data.leader_in_aggro = account_in_aggro
                    if account_in_aggro:
                        self.data.party_in_aggro = True
                    
                enemy_array = AgentArray.GetEnemyArray()
                active_scan_range = self.GetActiveScanRange()
                # Leader-only and local: hero combat joins this account's own
                # fight but is not published to the shared in-aggro flag.
                hero_in_aggro = (
                    bool(GetEnemiesNearHeroes(enemy_array, Range.Spellcast.value))
                    if self.data.party_position == 0 else False
                )
                self.data.hero_in_aggro = hero_in_aggro
                if hero_in_aggro:
                    self.data.party_in_aggro = True
                local_in_aggro = self.InAggro(enemy_array, active_scan_range)
                self.data.local_in_aggro = local_in_aggro

                # Publish our own aggro into shared memory so other party members can
                # aggregate it into party_in_aggro. The C++ writer leaves InAggro
                # Python-owned (it never writes this field); the migration dropped the
                # old publish, which left followers' party_in_aggro permanently False
                # so their combat branch never fired (OOC still ran). Cheap single-bool
                # write into the already-mapped buffer.
                GLOBAL_CACHE.ShMem.SetInAggroByEmail(self.account_email, local_in_aggro)

                from .settings import Settings
                if self.data.party_position == 0 or Settings().get_combat_range_mode() == Settings.COMBAT_RANGE_MODE_LEGACY:
                    effective_in_aggro = local_in_aggro or hero_in_aggro
                else:
                    effective_in_aggro = self.data.party_in_aggro

                if effective_in_aggro:
                    self.stay_alert_timer.Reset()

                if not self.stay_alert_timer.HasElapsed(STAY_ALERT_TIME):
                    effective_in_aggro = True
                self.data.in_aggro = effective_in_aggro
                self.auto_attack_time = self.GetWeaponAttackAftercast()
                
        except Exception as e:
            ConsoleLog(f"Update Cache Data Error:", e)
                       
            
                     
