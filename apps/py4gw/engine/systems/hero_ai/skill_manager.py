"""Decides which skill to cast next: priorities, conditions and targets."""

from typing import Callable
from typing import Protocol
from typing import TypeVar
from typing import cast

from py4gw.engine.systems.hero_ai.combat import should_use_junundu_wail
from py4gw.engine.systems.hero_ai.custom_skills.skill_types import CastConditions
from py4gw.engine.systems.hero_ai.custom_skills.skill_types import CustomSkill


class _CustomSkillDataLike(Protocol):
    custom_skill_data: CustomSkill

from typing import Optional
from typing import Protocol

from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.attack_speed import player_attack_time_ms
from py4gw.engine.game.Effect import Effects
from py4gw.engine.game.Player import Player
from py4gw.engine.game.spirit_skills import SPIRIT_BUFF_MAP
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import SpiritModelID
from py4gw.engine.systems.game_checks.Agents import Agents
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.game_checks.Targeting import Targeting
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.custom_skill import CustomSkillClass
from py4gw.engine.systems.hero_ai.targeting import TargetAllyNonEnchanted
from py4gw.engine.systems.hero_ai.targeting import TargetAllyNonWeaponSpelled
from py4gw.engine.systems.hero_ai.targeting import TargetAllyWithMostAdjacentEnemies
from py4gw.engine.systems.hero_ai.targeting import TargetMinionNonEnchanted
from py4gw.engine.systems.hero_ai.targeting import TargetMinionOrAllyNonEnchanted
from py4gw.engine.systems.hero_ai.targeting import TargetSplinterWeapon
from py4gw.engine.systems.hero_ai.types import SkillNature
from py4gw.engine.systems.hero_ai.types import Skilltarget
from py4gw.engine.systems.hero_ai.types import SkillType

MAX_SKILLS = 8
MAX_NUM_PLAYERS = 8

class _SkillIDLike(Protocol):
    skill_id: int


class _SortableSkillDataLike(_SkillIDLike, _CustomSkillDataLike, Protocol):
    pass


_SortSkill = TypeVar("_SortSkill", bound=_SortableSkillDataLike)

class UniqueSkills:
    def __init__(self):
        self.energy_drain = GLOBAL_CACHE.Skill.GetID("Energy_Drain") 
        self.energy_tap = GLOBAL_CACHE.Skill.GetID("Energy_Tap")
        self.ether_lord = GLOBAL_CACHE.Skill.GetID("Ether_Lord")
        self.essence_strike = GLOBAL_CACHE.Skill.GetID("Essence_Strike")
        self.glowing_signet = GLOBAL_CACHE.Skill.GetID("Glowing_Signet")
        self.clamor_of_souls = GLOBAL_CACHE.Skill.GetID("Clamor_of_Souls")
        self.waste_not_want_not = GLOBAL_CACHE.Skill.GetID("Waste_Not_Want_Not")
        self.mend_body_and_soul = GLOBAL_CACHE.Skill.GetID("Mend_Body_and_Soul")
        self.grenths_balance = GLOBAL_CACHE.Skill.GetID("Grenths_Balance")
        self.deaths_retreat = GLOBAL_CACHE.Skill.GetID("Deaths_Retreat")
        self.plague_sending = GLOBAL_CACHE.Skill.GetID("Plague_Sending")
        self.plague_signet = GLOBAL_CACHE.Skill.GetID("Plague_Signet")
        self.plague_touch = GLOBAL_CACHE.Skill.GetID("Plague_Touch")
        self.golden_fang_strike = GLOBAL_CACHE.Skill.GetID("Golden_Fang_Strike")
        self.golden_fox_strike = GLOBAL_CACHE.Skill.GetID("Golden_Fox_Strike")
        self.golden_lotus_strike = GLOBAL_CACHE.Skill.GetID("Golden_Lotus_Strike")
        self.golden_phoenix_strike = GLOBAL_CACHE.Skill.GetID("Golden_Phoenix_Strike")
        self.golden_skull_strike = GLOBAL_CACHE.Skill.GetID("Golden_Skull_Strike")
        self.brutal_weapon = GLOBAL_CACHE.Skill.GetID("Brutal_Weapon")
        self.signet_of_removal = GLOBAL_CACHE.Skill.GetID("Signet_of_Removal")
        self.dwaynas_kiss = GLOBAL_CACHE.Skill.GetID("Dwaynas_Kiss")
        self.unnatural_signet = GLOBAL_CACHE.Skill.GetID("Unnatural_Signet")
        self.toxic_chill = GLOBAL_CACHE.Skill.GetID("Toxic_Chill")
        self.discord = GLOBAL_CACHE.Skill.GetID("Discord")
        self.empathic_removal = GLOBAL_CACHE.Skill.GetID("Empathic_Removal")
        self.iron_palm = GLOBAL_CACHE.Skill.GetID("Iron_Palm")
        self.melandrus_resilience = GLOBAL_CACHE.Skill.GetID("Melandrus_Resilience")
        self.necrosis = GLOBAL_CACHE.Skill.GetID("Necrosis")
        self.peace_and_harmony = GLOBAL_CACHE.Skill.GetID("Peace_and_Harmony")
        self.purge_signet = GLOBAL_CACHE.Skill.GetID("Purge_Signet")
        self.resilient_weapon = GLOBAL_CACHE.Skill.GetID("Resilient_Weapon")
        self.gaze_from_beyond = GLOBAL_CACHE.Skill.GetID("Gaze_from_Beyond")
        self.spirit_burn = GLOBAL_CACHE.Skill.GetID("Spirit_Burn")
        self.signet_of_ghostly_might = GLOBAL_CACHE.Skill.GetID("Signet_of_Ghostly_Might")
        self.burning = GLOBAL_CACHE.Skill.GetID("Burning")
        self.blind = GLOBAL_CACHE.Skill.GetID("Blind")
        self.cracked_armor = GLOBAL_CACHE.Skill.GetID("Cracked_Armor")
        self.crippled = GLOBAL_CACHE.Skill.GetID("Crippled")
        self.dazed = GLOBAL_CACHE.Skill.GetID("Dazed")
        self.deep_wound = GLOBAL_CACHE.Skill.GetID("Deep_Wound")
        self.disease = GLOBAL_CACHE.Skill.GetID("Disease")
        self.poison = GLOBAL_CACHE.Skill.GetID("Poison")
        self.weakness = GLOBAL_CACHE.Skill.GetID("Weakness")
        self.comfort_animal = GLOBAL_CACHE.Skill.GetID("Comfort_Animal")
        self.heal_as_one = GLOBAL_CACHE.Skill.GetID("Heal_as_One")
        self.never_rampage_alone = GLOBAL_CACHE.Skill.GetID("Never_Rampage_Alone")
        self.whirlwind_attack = GLOBAL_CACHE.Skill.GetID("Whirlwind_Attack")
        self.heroic_refrain = GLOBAL_CACHE.Skill.GetID("Heroic_Refrain")
        self.natures_blessing = GLOBAL_CACHE.Skill.GetID("Natures_Blessing")
        self.relentless_assault = GLOBAL_CACHE.Skill.GetID("Relentless_Assault")
        #junundu
        self.junundu_wail = GLOBAL_CACHE.Skill.GetID("Junundu_Wail")
        self.unknown_junundu_ability = GLOBAL_CACHE.Skill.GetID("Unknown_Junundu_Ability")
        self.leave_junundu = GLOBAL_CACHE.Skill.GetID("Leave_Junundu")
        self.junundu_tunnel = GLOBAL_CACHE.Skill.GetID("Junundu_Tunnel")
        self.junundu_siege = GLOBAL_CACHE.Skill.GetID("Junundu_Siege") or 1441
        #nightfall
        self.vial_of_purified_water = 1417
        self.harbinger_model_ids = {5458, 5459, 5460}  # Harbinger model IDs
        self.ursan_blessing = GLOBAL_CACHE.Skill.GetID("Ursan_Blessing")
        self.ursan_force_regular = GLOBAL_CACHE.Skill.GetID("Ursan_Force")
        #norn blood washes blood
        self.ursan_aura = GLOBAL_CACHE.Skill.GetID("Ursan_Aura")
        self.ursan_roar = 2395  # Ursan Roar (Blood Washes Blood)
        self.ursan_force = 2396  # Ursan Force (Blood Washes Blood)
        


def _PrioritizeSkills(
    Skill_Data: Callable[[int], _SortSkill],
    Skill_Order: list[int],
    combat_distance: float = Range.Spellcast.value,
) -> list[_SortSkill]:
        """
        Create a priority-based skill execution order.
        """
        #initialize skillbar
        original_skills: list[_SortSkill] = []
        for i in range(MAX_SKILLS):
            original_skills.append(Skill_Data(i+1))

        # Initialize the pointer and tracking list
        ptr = 0
        ptr_chk = [False] * MAX_SKILLS
        ordered_skills: list[_SortSkill] = []
        effective_natures = {
            id(skill): skill.custom_skill_data.GetDecision(combat_distance).nature
            for skill in original_skills
        }

        priorities = [
            SkillNature.CustomA,
            SkillNature.Interrupt,
            SkillNature.CustomB,
            SkillNature.Enchantment_Removal,
            SkillNature.CustomC,
            SkillNature.Healing,
            SkillNature.CustomD,
            SkillNature.Resurrection,
            SkillNature.CustomE,
            SkillNature.Hex_Removal,
            SkillNature.CustomF,
            SkillNature.Condi_Cleanse,
            SkillNature.CustomG,
            SkillNature.SelfTargeted,
            SkillNature.CustomH,
            SkillNature.EnergyBuff,
            SkillNature.CustomI,
            SkillNature.Buff,
            SkillNature.CustomJ,
            SkillNature.OffensiveA,
            SkillNature.CustomK,
            SkillNature.OffensiveB,
            SkillNature.CustomL,
            SkillNature.OffensiveC,
            SkillNature.CustomM,
            SkillNature.Offensive,
            SkillNature.CustomN,
        ]

        for priority in priorities:
            #for i in range(ptr,MAX_SKILLS):
            for i in range(MAX_SKILLS):
                skill = original_skills[i]
                effective_nature = effective_natures[id(skill)]
                if not ptr_chk[i] and effective_nature == priority.value:
                    Skill_Order[ptr] = i
                    ptr_chk[i] = True
                    ptr += 1
                    ordered_skills.append(skill)
        
        skill_types = [
            SkillType.Form,
            SkillType.Enchantment,
            SkillType.EchoRefrain,
            SkillType.WeaponSpell,
            SkillType.Chant,
            SkillType.Preparation,
            SkillType.Ritual,
            SkillType.Ward,
            SkillType.Well,
            SkillType.Stance,
            SkillType.Shout,
            SkillType.Glyph,
            SkillType.Signet,
            SkillType.Hex,
            SkillType.Trap,
            SkillType.Spell,
            SkillType.Skill,
            SkillType.PetAttack,
            SkillType.Attack,
        ]

        
        for skill_type in skill_types:
            #for i in range(ptr,MAX_SKILLS):
            for i in range(MAX_SKILLS):
                skill = original_skills[i]
                if not ptr_chk[i] and skill.custom_skill_data.SkillType == skill_type.value:
                    Skill_Order[ptr] = i
                    ptr_chk[i] = True
                    ptr += 1
                    ordered_skills.append(skill)

        combos = [3, 2, 1]  # Dual attack, off-hand attack, lead attack
        for combo in combos:
            #for i in range(ptr,MAX_SKILLS):
            for i in range(MAX_SKILLS):
                skill = original_skills[i]
                if not ptr_chk[i] and GLOBAL_CACHE.Skill.Data.GetCombo(skill.skill_id) == combo:
                    Skill_Order[ptr] = i
                    ptr_chk[i] = True
                    ptr += 1
                    ordered_skills.append(skill)
        
        # Fill in remaining unprioritized skills
        for i in range(MAX_SKILLS):
            if not ptr_chk[i]:
                Skill_Order[ptr] = i
                ptr_chk[i] = True
                ptr += 1
                ordered_skills.append(original_skills[i])
        
        return ordered_skills

    
def _IsSkillReady(slot, skill_order, skills, is_skill_enabled):
        original_index = skill_order[slot]
        if skills[slot].skill_id == 0:
            return False
        if skills[slot].skillbar_data.recharge != 0:
            return False
        return is_skill_enabled[original_index]

def _InCastingRoutine(aftercast_timer:ThrottledTimer, in_casting_routine):
        result = in_casting_routine
        if not aftercast_timer.IsExpired():
            result = True
        else:
            result = False

        return result
    
def _GetPartyTarget():
    party_target = Routines.Party.GetPartyTargetID()
    if party_target != 0:
        current_target = Player.GetTargetID()
        if current_target != party_target:
            if Agent.IsLiving(party_target):
                _, alliegeance = Agent.GetAllegiance(party_target)
                if alliegeance != 'Ally' and alliegeance != 'NPC/Minipet':
                    Targeting.SafeChangeTarget(party_target)
                    return party_target
    return 0

    
    

    


    
    


class SkillManager:
    class Autocombat: 
        custom_skill_data_handler = CustomSkillClass()
        class _SkillData:
            skill_id: int
            custom_skill_data: CustomSkill

            def __init__(self, slot):
                self.skill_id = GLOBAL_CACHE.SkillBar.GetSkillIDBySlot(slot)  # slot is 1 based
                self.skillbar_data = GLOBAL_CACHE.SkillBar.GetSkillData(slot)  # Fetch additional data from the skill bar
                self.custom_skill_data = SkillManager.Autocombat.custom_skill_data_handler.get_skill(self.skill_id)  # Retrieve custom skill data
                                
        def __init__(self):
            import PyPing
            self.unique_skills = UniqueSkills()
            self.skills: list[SkillManager.Autocombat._SkillData] = []
            self.skill_order = [0] * MAX_SKILLS
            self.skill_pointer = 0
            self.aftercast_timer = ThrottledTimer()
            self.stay_alert_timer = ThrottledTimer(2500)
            self.game_throttle_timer = ThrottledTimer(75)
            weapon_aftercast = self.GetWeaponAttackAftercast()
            self.weapon_aftercast_initialized = False
            self.auto_attack_timer = ThrottledTimer(weapon_aftercast)
            self.ping_handler = PyPing.PingHandler()
            self.in_casting_routine = False
            self.aggressive_enemies_only = False
            self.is_skill_enabled = [True] * MAX_SKILLS

            attributes = Agent.GetAttributes(Player.GetAgentID())

            self.fast_casting_exists = False
            self.fast_casting_level = 0
            self.expertise_exists = False
            self.expertise_level = 0

            for attribute in attributes:
                if attribute.GetName() == "Fast Casting":
                    self.fast_casting_exists = True
                    self.fast_casting_level = attribute.level
                    
                if attribute.GetName() == "Expertise":
                    self.expertise_exists = True
                    self.expertise_level = attribute.level

        @staticmethod
        def _normalize_weapon_requirement_name(value: str) -> str:
            text = ''.join(ch for ch in str(value or '') if ch.isalnum()).lower()
            if text.startswith('weapon'):
                text = text[6:]
            return text

        @classmethod
        def _matches_required_weapon(cls, required_weapon: str) -> bool:
            normalized_required_weapon = cls._normalize_weapon_requirement_name(required_weapon)
            if not normalized_required_weapon:
                return True

            player_id = Player.GetAgentID()
            if Agent.IsHoldingItem(player_id):
                return False

            if normalized_required_weapon in {"melee", "closecombat", "close"}:
                return Agent.IsMelee(player_id)

            if normalized_required_weapon in {"rangedmelee", "rangedmartial", "martialranged"}:
                return Agent.IsRanged(player_id)

            if normalized_required_weapon == "caster":
                return Agent.IsCaster(player_id)

            if normalized_required_weapon == "ranged":
                return Agent.IsRanged(player_id) or Agent.IsCaster(player_id)

            _, current_weapon_name = Agent.GetWeaponType(player_id)
            return cls._normalize_weapon_requirement_name(current_weapon_name) == normalized_required_weapon
                    
        def SetWeaponAttackAftercast(self):
            if not self.weapon_aftercast_initialized:
                weapon_aftercast = self.GetWeaponAttackAftercast()
                self.auto_attack_timer = ThrottledTimer(weapon_aftercast)
                self.weapon_aftercast_initialized = True
            if not Checks.Map.MapValid():
                self.weapon_aftercast_initialized = False

        def SetAggressiveEnemiesOnly(self, state, log_action=False):
            self.aggressive_enemies_only = state
            if log_action:
                if state:
                    ConsoleLog("Autocombat", f"Fighting aggressive enemies only.", Console.MessageType.Info)
                else:
                    ConsoleLog("Autocombat", f"Fighting all enemies", Console.MessageType.Info)

        def SetSkillEnabled(self, slot:int, state:bool):
            if 0 <= slot < MAX_SKILLS:
                self.is_skill_enabled[slot] = state

        def PrioritizeSkills(self):
            """
            Create a priority-based skill execution order.
            """
            self.skills = _PrioritizeSkills(self._SkillData, self.skill_order, self.get_combat_distance())
            
  
        def GetSkills(self):
            """
            Retrieve the prioritized skill set.
            """
            return self.skills
        
        def GetOrderedSkill(self, index:int)-> Optional[_SkillData]:
            """
            Retrieve the skill at the given index in the prioritized order.
            """
            if 0 <= index < MAX_SKILLS:
                return self.skills[index]
            return None  # Return None if the index is out of bounds
        
        def AdvanceSkillPointer(self):
            self.skill_pointer += 1
            if self.skill_pointer >= MAX_SKILLS:
                self.skill_pointer = 0
                
        def ResetSkillPointer(self):
            self.skill_pointer = 0
            
        def SetSkillPointer(self, pointer):
            if 0 <= pointer < MAX_SKILLS:
                self.skill_pointer = pointer
            else:
                self.skill_pointer = 0
                
        def GetSkillPointer(self):
            return self.skill_pointer
                
        def GetEnergyValues(self,agent_id):
            agent_energy = Agent.GetEnergy(agent_id)
            if agent_energy <= 0:
                return 1.0 #default return full energy to prevent issues
            
            return agent_energy

        def IsSkillReady(self, slot):
            return _IsSkillReady(slot, self.skill_order, self.skills, self.is_skill_enabled)
        
        def InCastingRoutine(self):
            return _InCastingRoutine(self.aftercast_timer, self.in_casting_routine)

        
        def GetPartyTargetID(self):
            return Routines.Party.GetPartyTargetID()
            
        def SafeChangeTarget(self, target_id):
            Targeting.SafeChangeTarget(target_id)
                
        def SafeInteract(self, target_id):
            Agents.SafeInteract(target_id)
                
            
        def GetPartyTarget(self):
            return _GetPartyTarget()
        
        def GetActiveScanRange(self):
            try:
                from py4gw.engine.systems.hero_ai.cache_data import CacheData
                cached_data = CacheData()
                cached_data.Update()
                return cached_data.GetActiveScanRange()
            except Exception:
                return Range.Earshot.value if self.stay_alert_timer.IsExpired() else Range.Spellcast.value
        
        def InAggro(self):
            try:
                from py4gw.engine.systems.hero_ai.cache_data import CacheData
                cached_data = CacheData()
                cached_data.Update()
                return bool(cached_data.data.in_aggro)
            except Exception:
                pass
            
            if self.stay_alert_timer.IsExpired():
                in_danger = Checks.Agents.InDanger(Range.Earshot, self.aggressive_enemies_only)
            else:
                in_danger = Checks.Agents.InDanger(Range.Spellcast, self.aggressive_enemies_only)
                
            if in_danger:
                self.stay_alert_timer.Reset()
                return True
                
        
        def get_combat_distance(self):
            return self.GetActiveScanRange()
        
        def GetAppropiateTarget(self, slot):
            
 
            v_target = 0

            decision = cast(_CustomSkillDataLike, self.skills[slot]).custom_skill_data.GetDecision(self.get_combat_distance())
            if decision.target_agent_id is not None:
                return decision.target_agent_id

            targeting_strict = self.skills[slot].custom_skill_data.Conditions.TargetingStrict
            target_allegiance = self.skills[slot].custom_skill_data.TargetAllegiance

            # Lazy helpers — only call expensive scans when a branch actually needs them
            _nearest_enemy = None
            def get_nearest_enemy():
                nonlocal _nearest_enemy
                if _nearest_enemy is None:
                    _nearest_enemy = Agents.GetNearestEnemy(self.get_combat_distance())
                return _nearest_enemy

            _lowest_ally = None
            def get_lowest_ally():
                nonlocal _lowest_ally
                if _lowest_ally is None:
                    _lowest_ally = Targeting.TargetLowestAlly(filter_skill_id=self.skills[slot].skill_id)
                return _lowest_ally

            if self.skills[slot].skill_id == self.unique_skills.heroic_refrain:
                if not self.HasEffect(Player.GetAgentID(), self.unique_skills.heroic_refrain):
                    return Player.GetAgentID()

            if target_allegiance == Skilltarget.Enemy:
                v_target = self.GetPartyTarget()
                if v_target == 0:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyCaster:
                v_target = Agents.GetNearestEnemyCaster(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyMartial:
                v_target = Agents.GetNearestEnemyMartial(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyMartialMelee:
                v_target = Agents.GetNearestEnemyMelee(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyClustered:
                v_target = Targeting.TargetClusteredEnemy(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyAttacking:
                v_target = Targeting.GetEnemyAttacking(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyCasting:
                v_target = Targeting.GetEnemyCasting(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyCastingSpell:
                v_target = Targeting.GetEnemyCastingSpell(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyInjured:
                v_target = Targeting.GetEnemyInjured(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyConditioned:
                v_target = Targeting.GetEnemyConditioned(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyBleeding:
                v_target = Targeting.GetEnemyBleeding(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyCrippled:
                v_target = Targeting.GetEnemyCrippled(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyPoisoned:
                v_target = Targeting.GetEnemyPoisoned(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyHexed:
                v_target = Targeting.GetEnemyHexed(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyDegenHexed:
                v_target = Targeting.GetEnemyDegenHexed(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyEnchanted:
                v_target = Targeting.GetEnemyEnchanted(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyMoving:
                v_target = Targeting.GetEnemyMoving(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyKnockedDown:
                v_target = Targeting.GetEnemyKnockedDown(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyNotNearby:
                v_target = Agents.GetNearestEnemyOutsideRange(Range.Nearby.value, self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.EnemyMartialRanged:
                v_target = Agents.GetNearestEnemyRanged(self.get_combat_distance())
                if v_target == 0 and not targeting_strict:
                    v_target = get_nearest_enemy()
            elif target_allegiance == Skilltarget.Ally:
                v_target = get_lowest_ally()
            elif target_allegiance == Skilltarget.AllyCaster:
                v_target = Targeting.TargetLowestAllyCaster(filter_skill_id=self.skills[slot].skill_id)
                if v_target == 0 and not targeting_strict:
                    v_target = get_lowest_ally()
            elif target_allegiance == Skilltarget.AllyMartial:
                v_target = Targeting.TargetLowestAllyMartial(filter_skill_id=self.skills[slot].skill_id)
                if v_target == 0 and not targeting_strict:
                    v_target = get_lowest_ally()
            elif target_allegiance == Skilltarget.AllyMartialMelee:
                v_target = Targeting.TargetLowestAllyMelee(filter_skill_id=self.skills[slot].skill_id)
                if v_target == 0 and not targeting_strict:
                    v_target = get_lowest_ally()
            elif target_allegiance == Skilltarget.AllyMartialRanged:
                v_target = Targeting.TargetLowestAllyRanged(filter_skill_id=self.skills[slot].skill_id)
                if v_target == 0 and not targeting_strict:
                    v_target = get_lowest_ally()
            elif target_allegiance == Skilltarget.AllyWithAdjacentEnemies:
                v_target = TargetAllyWithMostAdjacentEnemies()
            elif target_allegiance == Skilltarget.SplinterWeapon:
                v_target = TargetSplinterWeapon()
            elif target_allegiance == Skilltarget.OtherAlly:
                if self.skills[slot].custom_skill_data.Nature == SkillNature.EnergyBuff.value:
                    v_target = Targeting.TargetLowestAllyEnergy(other_ally=True, filter_skill_id=self.skills[slot].skill_id)
                    #print("Energy Buff Target: ", RawAgentArray().get_name(v_target))
                else:
                    v_target = Targeting.TargetLowestAlly(other_ally=True, filter_skill_id=self.skills[slot].skill_id)
            elif target_allegiance == Skilltarget.Self:
                v_target = Player.GetAgentID()
            elif target_allegiance == Skilltarget.Pet:
                v_target = GLOBAL_CACHE.Party.Pets.GetPetID(Player.GetAgentID())
            elif target_allegiance == Skilltarget.DeadAlly:
                v_target = Agents.GetDeadAlly(Range.Spellcast.value)
            elif target_allegiance == Skilltarget.ResurrectionAlly:
                v_target = Agents.GetResurrectionTarget(
                    Range.Spellcast.value,
                    reserve=True,
                    skill_id=self.skills[slot].skill_id,
                )
            elif target_allegiance == Skilltarget.Spirit:
                v_target = Agents.GetNearestSpirit(Range.Spellcast.value)
            elif target_allegiance == Skilltarget.Minion:
                v_target = Agents.GetLowestMinion(Range.Spellcast.value)
            elif target_allegiance == Skilltarget.MinionOrAllyNonEnchanted:
                v_target = TargetMinionOrAllyNonEnchanted(filter_skill_id=self.skills[slot].skill_id)
            elif target_allegiance == Skilltarget.MinionNonEnchanted:
                v_target = TargetMinionNonEnchanted()
            elif target_allegiance == Skilltarget.AllyNonEnchanted:
                v_target = TargetAllyNonEnchanted()
            elif target_allegiance == Skilltarget.NonWeaponSpelledAlly:
                v_target = Player.GetAgentID() if TargetAllyNonWeaponSpelled() else 0
            elif target_allegiance == Skilltarget.Corpse:
                v_target = Agents.GetNearestCorpse(Range.Spellcast.value)
            elif target_allegiance == Skilltarget.ExploitableCorpse:
                v_target = Agents.GetNearestExploitableCorpse(
                    Range.Spellcast.value,
                    reserve=True,
                    skill_id=self.skills[slot].skill_id,
                )
            else:
                v_target = self.GetPartyTarget()
                if v_target == 0:
                    v_target = get_nearest_enemy()
            return v_target

  
        def IsPartyMember(self, agent_id):
            return Routines.Party.IsPartyMember(agent_id)
        
        def HasEffect(self, agent_id, skill_id, exact_weapon_spell=False):
            return Checks.Effects.HasEffect(agent_id, skill_id, exact_weapon_spell)
            
        def GetAgentBuffList(self, agent_id):
                result_list = []
                buff_list = Effects.GetBuffs(agent_id)
                for buff in buff_list:
                    result_list.append(buff.skill_id)
                        
                effect_list = Effects.GetEffects(agent_id)
                for effect in effect_list:
                    result_list.append(effect.skill_id)    
                return result_list
                        
        def AreCastConditionsMet(self, slot, vTarget):
            number_of_features = 0
            feature_count = 0

            Conditions = self.skills[slot].custom_skill_data.Conditions

            """ Check if the skill is a resurrection skill and the target is dead """
            if self.skills[slot].custom_skill_data.Nature == SkillNature.Resurrection.value:
                return True if Agent.IsDead(vTarget) else False

            if self.skills[slot].custom_skill_data.Conditions.UniqueProperty:
                """ check all UniqueProperty skills """
                if cast(_SkillIDLike, self.skills[slot]).skill_id == self.unique_skills.junundu_wail:
                    dead_party_members = cast(list[int], Agents.GetDeadAllyArray(Range.Earshot.value))
                    nearby_enemy = cast(int, Agents.GetNearestEnemy(Range.Earshot.value))
                    return should_use_junundu_wail(
                        player_health=Agent.GetHealth(Player.GetAgentID()),
                        health_threshold=cast(CastConditions, Conditions).LessLife,
                        dead_party_members_in_earshot=len(dead_party_members),
                        has_enemy_in_earshot=nearby_enemy != 0,
                    )

                if (self.skills[slot].skill_id == self.unique_skills.energy_drain or
                    self.skills[slot].skill_id == self.unique_skills.energy_tap or
                    self.skills[slot].skill_id == self.unique_skills.ether_lord
                    ):
                    return self.GetEnergyValues(Player.GetAgentID()) < Conditions.LessEnergy

                if (self.skills[slot].skill_id == self.unique_skills.essence_strike):
                    energy = self.GetEnergyValues(Player.GetAgentID()) < Conditions.LessEnergy
                    return energy and (Agents.GetNearestSpirit(Range.Spellcast.value) != 0)

                if (self.skills[slot].skill_id == self.unique_skills.glowing_signet):
                    energy= self.GetEnergyValues(Player.GetAgentID()) < Conditions.LessEnergy
                    return energy and self.HasEffect(vTarget, self.unique_skills.burning)

                if (self.skills[slot].skill_id == self.unique_skills.clamor_of_souls):
                    energy = self.GetEnergyValues(Player.GetAgentID()) < Conditions.LessEnergy
                    return energy and Agent.IsHoldingItem(Player.GetAgentID())

                if (self.skills[slot].skill_id == self.unique_skills.waste_not_want_not):
                    energy= self.GetEnergyValues(Player.GetAgentID()) < Conditions.LessEnergy
                    return energy and not Agent.IsCasting(vTarget) and not Agent.IsAttacking(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.mend_body_and_soul):
                    spirits_exist = Agents.GetNearestSpirit(Range.Earshot.value)
                    life = Agent.GetHealth(Player.GetAgentID()) < Conditions.LessLife
                    return life or (spirits_exist and Agent.IsConditioned(vTarget))

                if (self.skills[slot].skill_id == self.unique_skills.grenths_balance):
                    life = Agent.GetHealth(Player.GetAgentID()) < Conditions.LessLife
                    return life and Agent.GetHealth(Player.GetAgentID()) < Agent.GetHealth(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.deaths_retreat):
                    return Agent.GetHealth(Player.GetAgentID()) < Agent.GetHealth(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.plague_sending or
                    self.skills[slot].skill_id == self.unique_skills.plague_signet or
                    self.skills[slot].skill_id == self.unique_skills.plague_touch
                    ):
                    return Agent.IsConditioned(Player.GetAgentID())

                if (self.skills[slot].skill_id == self.unique_skills.golden_fang_strike or
                    self.skills[slot].skill_id == self.unique_skills.golden_fox_strike or
                    self.skills[slot].skill_id == self.unique_skills.golden_lotus_strike or
                    self.skills[slot].skill_id == self.unique_skills.golden_phoenix_strike or
                    self.skills[slot].skill_id == self.unique_skills.golden_skull_strike
                    ):
                    return Agent.IsEnchanted(Player.GetAgentID())

                if (self.skills[slot].skill_id == self.unique_skills.brutal_weapon):
                    return not Agent.IsEnchanted(Player.GetAgentID())

                if (self.skills[slot].skill_id == self.unique_skills.signet_of_removal):
                    return not Agent.IsEnchanted(vTarget) and Agent.IsConditioned(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.dwaynas_kiss or
                    self.skills[slot].skill_id == self.unique_skills.unnatural_signet or
                    self.skills[slot].skill_id == self.unique_skills.toxic_chill
                    ):
                    return Agent.IsHexed(vTarget) or Agent.IsEnchanted(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.discord):
                    return (Agent.IsHexed(vTarget) and Agent.IsConditioned(vTarget)) or (Agent.IsEnchanted(vTarget))

                if (self.skills[slot].skill_id == self.unique_skills.empathic_removal or
                    self.skills[slot].skill_id == self.unique_skills.iron_palm or
                    self.skills[slot].skill_id == self.unique_skills.melandrus_resilience or
                    self.skills[slot].skill_id == self.unique_skills.necrosis or
                    self.skills[slot].skill_id == self.unique_skills.peace_and_harmony or
                    self.skills[slot].skill_id == self.unique_skills.purge_signet or
                    self.skills[slot].skill_id == self.unique_skills.resilient_weapon
                    ):
                    return Agent.IsHexed(vTarget) or Agent.IsConditioned(vTarget)

                if (self.skills[slot].skill_id == self.unique_skills.gaze_from_beyond or
                    self.skills[slot].skill_id == self.unique_skills.spirit_burn or
                    self.skills[slot].skill_id == self.unique_skills.signet_of_ghostly_might
                    ):
                    return True if Agents.GetNearestSpirit(Range.Spellcast.value) != 0 else False

                if (self.skills[slot].skill_id == self.unique_skills.comfort_animal or
                    self.skills[slot].skill_id == self.unique_skills.heal_as_one
                    ):
                    LessLife = Agent.GetHealth(vTarget) < Conditions.LessLife
                    dead = Agent.IsDead(vTarget)
                    return LessLife or dead

                if (self.skills[slot].skill_id == self.unique_skills.never_rampage_alone):
                    pet_id = GLOBAL_CACHE.Party.Pets.GetPetID(Player.GetAgentID())
                    return pet_id != 0 and Agent.IsAlive(pet_id)

                if (self.skills[slot].skill_id == self.unique_skills.whirlwind_attack):
                    weapon_type, _ = Agent.GetWeaponType(Player.GetAgentID())
                    return weapon_type not in (1, 6)  # Block for Bow (1) and Spear (6)

                if (self.skills[slot].skill_id == self.unique_skills.natures_blessing):
                    player_life = Agent.GetHealth(Player.GetAgentID()) < Conditions.LessLife
                    nearest_npc = Agents.GetNearestNPC(Range.Spirit.value)
                    if nearest_npc == 0:
                        return player_life

                    nearest_NPC_life = Agent.GetHealth(nearest_npc) < Conditions.LessLife
                    return player_life or nearest_NPC_life

                if (self.skills[slot].skill_id == self.unique_skills.relentless_assault):
                    return Agent.IsHexed(Player.GetAgentID()) or Agent.IsConditioned(Player.GetAgentID())

                if (self.skills[slot].skill_id == self.unique_skills.vial_of_purified_water):
                    return Agent.GetModelID(vTarget) in self.unique_skills.harbinger_model_ids

                if (self.skills[slot].skill_id == self.unique_skills.ursan_blessing):
                    return not self.HasEffect(Player.GetAgentID(), self.unique_skills.ursan_blessing)

                if (self.skills[slot].skill_id == self.unique_skills.ursan_aura):
                    return not self.HasEffect(Player.GetAgentID(), 228)

                if (self.skills[slot].skill_id == self.unique_skills.ursan_force_regular):
                    return not self.HasEffect(Player.GetAgentID(), self.unique_skills.ursan_force_regular)

                if (self.skills[slot].skill_id == self.unique_skills.ursan_roar):
                    return self.HasEffect(Player.GetAgentID(), 228)

                if (self.skills[slot].skill_id == self.unique_skills.ursan_force):
                    return self.HasEffect(Player.GetAgentID(), 228) and not self.HasEffect(Player.GetAgentID(), self.unique_skills.ursan_force)

                return True  # if no unique property is configured, return True for all UniqueProperty

            feature_count += (1 if Conditions.IsAlive else 0)
            feature_count += (1 if Conditions.HasCondition else 0)
            feature_count += (1 if Conditions.HasBleeding else 0)
            feature_count += (1 if Conditions.HasBlindness else 0)
            feature_count += (1 if Conditions.HasBurning else 0)
            feature_count += (1 if Conditions.HasCrackedArmor else 0)
            feature_count += (1 if Conditions.HasCrippled else 0)
            feature_count += (1 if Conditions.HasDazed else 0)
            feature_count += (1 if Conditions.HasDeepWound else 0)
            feature_count += (1 if Conditions.HasDisease else 0)
            feature_count += (1 if Conditions.HasPoison else 0)
            feature_count += (1 if Conditions.HasWeakness else 0)
            feature_count += (1 if Conditions.HasWeaponSpell else 0)
            feature_count += (1 if Conditions.HasEnchantment else 0)
            feature_count += (1 if Conditions.HasDervishEnchantment else 0)
            feature_count += (1 if Conditions.HasHex else 0)
            feature_count += (1 if Conditions.HasChant else 0)
            feature_count += (1 if Conditions.IsCasting else 0)
            feature_count += (1 if Conditions.IsKnockedDown else 0)
            feature_count += (1 if Conditions.IsMoving else 0)
            feature_count += (1 if Conditions.IsAttacking else 0)
            feature_count += (1 if Conditions.IsHoldingItem else 0)
            feature_count += (1 if Conditions.LessLife > 0 else 0)
            feature_count += (1 if Conditions.MoreLife > 0 else 0)
            feature_count += (1 if Conditions.LessEnergy > 0 else 0)
            feature_count += (1 if Conditions.Overcast > 0 else 0)
            feature_count += (1 if Conditions.IsPartyWide else 0)
            feature_count += (1 if Conditions.RequiresSpiritInEarshot else 0)
            feature_count += (1 if Conditions.EnemyCount > 0 else 0)
            feature_count += (1 if Conditions.AlliesInRange > 0 else 0)
            feature_count += (1 if Conditions.SpiritsInRange > 0 else 0)
            feature_count += (1 if Conditions.MinionsInRange > 0 else 0)
            feature_count += (1 if str(getattr(Conditions, "RequireWeapon", "") or "").strip() else 0)

            if Conditions.IsAlive:
                if Agent.IsAlive(vTarget):
                    number_of_features += 1

            is_conditioned = Agent.IsConditioned(vTarget)
            is_bleeding = Agent.IsBleeding(vTarget)
            is_blind = self.HasEffect(vTarget, self.unique_skills.blind)
            is_burning = self.HasEffect(vTarget, self.unique_skills.burning)
            is_cracked_armor = self.HasEffect(vTarget, self.unique_skills.cracked_armor)
            is_crippled = Agent.IsCrippled(vTarget)
            is_dazed = self.HasEffect(vTarget, self.unique_skills.dazed)
            is_deep_wound = self.HasEffect(vTarget, self.unique_skills.deep_wound)
            is_disease = self.HasEffect(vTarget, self.unique_skills.disease)
            is_poison = Agent.IsPoisoned(vTarget)
            is_weakness = self.HasEffect(vTarget, self.unique_skills.weakness)

            if Conditions.HasCondition:
                if (is_conditioned or 
                    is_bleeding or 
                    is_blind or 
                    is_burning or 
                    is_cracked_armor or 
                    is_crippled or 
                    is_dazed or 
                    is_deep_wound or 
                    is_disease or 
                    is_poison or 
                    is_weakness):
                    number_of_features += 1


            if Conditions.HasBleeding:
                if is_bleeding:
                    number_of_features += 1

            if Conditions.HasBlindness:
                if is_blind:
                    number_of_features += 1

            if Conditions.HasBurning:
                if is_burning:
                    number_of_features += 1

            if Conditions.HasCrackedArmor:
                if is_cracked_armor:
                    number_of_features += 1
            
            if Conditions.HasCrippled:
                if is_crippled:
                    number_of_features += 1
                    
            if Conditions.HasDazed:
                if is_dazed:
                    number_of_features += 1
            
            if Conditions.HasDeepWound:
                if is_deep_wound:
                    number_of_features += 1
                    
            if Conditions.HasDisease:
                if is_disease:
                    number_of_features += 1

            if Conditions.HasPoison:
                if is_poison:
                    number_of_features += 1

            if Conditions.HasWeakness:
                if is_weakness:
                    number_of_features += 1
            
            if Conditions.HasWeaponSpell:
                if Agent.IsWeaponSpelled(vTarget):
                    if len(Conditions.WeaponSpellList) == 0:
                        number_of_features += 1
                    else:
                        for skill_id in Conditions.WeaponSpellList:
                            if self.HasEffect(vTarget, skill_id, exact_weapon_spell=True):
                                number_of_features += 1
                                break

            if Conditions.HasEnchantment:
                if Agent.IsEnchanted(vTarget):
                    if len(Conditions.EnchantmentList) == 0:
                        number_of_features += 1
                    else:
                        for skill_id in Conditions.EnchantmentList:
                            if self.HasEffect(vTarget, skill_id):
                                number_of_features += 1
                                break

            if Conditions.HasDervishEnchantment:
                buff_list = self.GetAgentBuffList(Player.GetAgentID())
                for buff in buff_list:
                    skill_type, _ = GLOBAL_CACHE.Skill.GetType(buff)
                    if skill_type == SkillType.Enchantment.value:
                        _, profession = GLOBAL_CACHE.Skill.GetProfession(buff)
                        if profession == "Dervish":
                            number_of_features += 1
                            break

            if Conditions.HasHex:
                if Agent.IsHexed(vTarget):
                    if len(Conditions.HexList) == 0:
                        number_of_features += 1
                    else:
                        for skill_id in Conditions.HexList:
                            if self.HasEffect(vTarget, skill_id):
                                number_of_features += 1
                                break

            if Conditions.HasChant:
                if self.IsPartyMember(vTarget):
                    buff_list = self.GetAgentBuffList(vTarget)
                    for buff in buff_list:
                        skill_type, _ = GLOBAL_CACHE.Skill.GetType(buff)
                        if skill_type == SkillType.Chant.value:
                            if len(Conditions.ChantList) == 0:
                                number_of_features += 1
                            else:
                                if buff in Conditions.ChantList:
                                    number_of_features += 1
                                    break
                                    
            if Conditions.IsCasting:
                if Agent.IsCasting(vTarget):
                    casting_skill_id = Agent.GetCastingSkillID(vTarget)
                    if GLOBAL_CACHE.Skill.Data.GetActivation(casting_skill_id) >= 0.250:
                        if len(Conditions.CastingSkillList) == 0:
                            number_of_features += 1
                        else:
                            if casting_skill_id in Conditions.CastingSkillList:
                                number_of_features += 1

            if Conditions.IsKnockedDown:
                if Agent.IsKnockedDown(vTarget):
                    number_of_features += 1
                                
            if Conditions.IsMoving:
                if Agent.IsMoving(vTarget):
                    number_of_features += 1
            
            if Conditions.IsAttacking:
                if Agent.IsAttacking(vTarget):
                    number_of_features += 1

            if Conditions.IsHoldingItem:
                if Agent.IsHoldingItem(vTarget):
                    number_of_features += 1

            if Conditions.LessLife != 0:
                if Agent.GetHealth(vTarget) < Conditions.LessLife:
                    number_of_features += 1

            if Conditions.MoreLife != 0:
                if Agent.GetHealth(vTarget) > Conditions.MoreLife:
                    number_of_features += 1
            
            if Conditions.LessEnergy != 0:
                if self.IsPartyMember(vTarget):
                    energy = self.GetEnergyValues(vTarget)
                else:
                    number_of_features += 1 #henchmen, allies, pets or something else thats not reporting energy

            if Conditions.Overcast != 0:
                if Player.GetAgentID() == vTarget:
                    if Agent.GetOvercast(vTarget) < Conditions.Overcast:
                        number_of_features += 1
                        
            if Conditions.IsPartyWide:
                area = Range.SafeCompass.value if Conditions.PartyWideArea == 0 else Conditions.PartyWideArea
                less_life = Conditions.LessLife

                allies_array = Targeting.GetAllAlliesArray(area)
                total_group_life = 0.0
                for agent in allies_array:
                    total_group_life += Agent.GetHealth(agent)
                    
                total_group_life /= len(allies_array)
                
                if total_group_life < less_life:
                    number_of_features += 1
                                        
            if Conditions.RequiresSpiritInEarshot:            
                distance = Range.Earshot.value
                spirit_array = AgentArray.GetSpiritPetArray()
                spirit_array = AgentArray.Filter.ByDistance(spirit_array, Player.GetXY(), distance)            
                spirit_array = AgentArray.Filter.ByCondition(spirit_array, lambda agent_id: Agent.IsAlive(agent_id))
                
                if(len(spirit_array) > 0):
                    number_of_features += 1
                        
            if self.skills[slot].custom_skill_data.SkillType == SkillType.PetAttack.value:
                pet_id = GLOBAL_CACHE.Party.Pets.GetPetID(Player.GetAgentID())
                
                pet_attack_list = [GLOBAL_CACHE.Skill.GetID("Bestial_Mauling"),
                               GLOBAL_CACHE.Skill.GetID("Bestial_Pounce"),
                               GLOBAL_CACHE.Skill.GetID("Brutal_Strike"),
                               GLOBAL_CACHE.Skill.GetID("Disrupting_Lunge"),
                               GLOBAL_CACHE.Skill.GetID("Enraged_Lunge"),
                               GLOBAL_CACHE.Skill.GetID("Feral_Lunge"),
                               GLOBAL_CACHE.Skill.GetID("Ferocious_Strike"),
                               GLOBAL_CACHE.Skill.GetID("Maiming_Strike"),
                               GLOBAL_CACHE.Skill.GetID("Melandrus_Assault"),
                               GLOBAL_CACHE.Skill.GetID("Poisonous_Bite"),
                               GLOBAL_CACHE.Skill.GetID("Pounce"),
                               GLOBAL_CACHE.Skill.GetID("Predators_Pounce"),
                               GLOBAL_CACHE.Skill.GetID("Savage_Pounce"),
                               GLOBAL_CACHE.Skill.GetID("Scavenger_Strike")
                               ]
                
                for skill_id in pet_attack_list:
                    if self.skills[slot].skill_id == skill_id:
                        if self.HasEffect(pet_id,self.skills[slot].skill_id ):
                            return False
                        
            if Conditions.EnemyCount != 0:
                player_pos = Player.GetXY()
                enemy_array = Agents.GetFilteredEnemyArray(player_pos[0], player_pos[1], Conditions.EnemiesInRange)
                if len(enemy_array) >= Conditions.EnemyCount:
                    number_of_features += 1
                else:
                    number_of_features = 0
                    
            if Conditions.AlliesInRange != 0:
                player_pos = Player.GetXY()
                ally_array = ally_array = Agents.GetFilteredAllyArray(player_pos[0], player_pos[1], Conditions.AlliesInRangeArea,other_ally=True)
                if len(ally_array) >= Conditions.AlliesInRange:
                    number_of_features += 1
                else:
                    number_of_features = 0
                    
            if Conditions.SpiritsInRange != 0:
                player_pos = Player.GetXY()
                ally_array = ally_array = Agents.GetFilteredSpiritArray(player_pos[0], player_pos[1], Conditions.SpiritsInRangeArea)
                if len(ally_array) >= Conditions.SpiritsInRange:
                    number_of_features += 1
                else:
                    number_of_features = 0
                    
            if Conditions.MinionsInRange != 0:
                player_pos = Player.GetXY()
                ally_array = ally_array = Agents.GetFilteredMinionArray(player_pos[0], player_pos[1], Conditions.MinionsInRangeArea)
                if len(ally_array) >= Conditions.MinionsInRange:
                    number_of_features += 1
                else:
                    number_of_features = 0

            if str(getattr(Conditions, "RequireWeapon", "") or "").strip():
                if self._matches_required_weapon(Conditions.RequireWeapon):
                    number_of_features += 1
                else:
                    return False


            if feature_count == number_of_features:
                return True

            return False

        def SpiritBuffExists(self, skill_id):
            spirit_array = AgentArray.GetSpiritPetArray()
            distance = Range.Earshot.value
            spirit_array = AgentArray.Filter.ByDistance(spirit_array, Player.GetXY(), distance)
            spirit_array = AgentArray.Filter.ByCondition(spirit_array, lambda agent_id: Agent.IsAlive(agent_id))

            for spirit_id in spirit_array:
                spirit_model_id = Agent.GetPlayerNumber(spirit_id)

                try:
                    spirit_enum = SpiritModelID(spirit_model_id)
                except ValueError:
                    continue  # Skip invalid entries

                if SPIRIT_BUFF_MAP.get(spirit_enum) == skill_id:
                    return True

            return False

        
        def IsReadyToCast(self, slot: int) -> tuple[bool, int]:
            # --- Cheap target-independent checks first (avoid expensive target resolution) ---

            if Agent.IsCasting(Player.GetAgentID()):
                self.in_casting_routine = False
                return False, 0
            #if Agent.GetCastingSkill(Player.GetAgentID()) != 0:
            #    self.in_casting_routine = False
            #    return False, 0
            if GLOBAL_CACHE.SkillBar.GetCasting() != 0:
                self.in_casting_routine = False
                return False, 0

            # Check if no skill is assigned to the slot
            if self.skills[slot].skill_id == 0:
                self.in_casting_routine = False
                return False, 0

            # Check if the skill is recharging
            if not Checks.Skills.IsSkillIDReady(self.skills[slot].skill_id):
                self.in_casting_routine = False
                return False, 0

            # Check if there is enough energy
            current_energy = self.GetEnergyValues(Player.GetAgentID()) * Agent.GetMaxEnergy(Player.GetAgentID())
            energy_cost = Checks.Skills.GetEnergyCostWithEffects(self.skills[slot].skill_id, Player.GetAgentID())

            if self.expertise_exists:
                energy_cost = Checks.Skills.apply_expertise_reduction(energy_cost, self.expertise_level, self.skills[slot].skill_id)

            if current_energy < energy_cost:
                self.in_casting_routine = False
                return False, 0

            # Check if there is enough health
            current_hp = Agent.GetHealth(Player.GetAgentID())
            target_hp = self.skills[slot].custom_skill_data.Conditions.SacrificeHealth
            health_cost = GLOBAL_CACHE.Skill.Data.GetHealthCost(self.skills[slot].skill_id)
            if (current_hp < target_hp) and health_cost > 0:
                self.in_casting_routine = False
                return False, 0

            # Check if there is enough adrenaline
            adrenaline_required = GLOBAL_CACHE.Skill.Data.GetAdrenaline(self.skills[slot].skill_id)
            if adrenaline_required > 0 and self.skills[slot].skillbar_data.adrenaline_a < adrenaline_required:
                self.in_casting_routine = False
                return False, 0

            # Check spirit buff (target-independent)
            if self.SpiritBuffExists(self.skills[slot].skill_id):
                self.in_casting_routine = False
                return False, 0

            """
            # Check overcast conditions
            current_overcast = Agent.GetOvercast(Player.GetAgentID())
            overcast_target = self.skills[slot].custom_skill_data.Conditions.Overcast
            skill_overcast = Skill.Data.GetOvercast(self.skills[slot].skill_id)
            if (current_overcast >= overcast_target) and (skill_overcast > 0):
                self.in_casting_routine = False
                return False, 0
            """

            # Cannot cast spells while Vow of Silence is active
            _skill_type, _ = GLOBAL_CACHE.Skill.GetType(self.skills[slot].skill_id)
            _VOW_SPELL_TYPES = (
                SkillType.Spell.value, SkillType.Hex.value, SkillType.Enchantment.value,
                SkillType.Well.value, SkillType.Ward.value, SkillType.Glyph.value,
                SkillType.Ritual.value, SkillType.WeaponSpell.value, SkillType.Form.value,
            )
            if _skill_type in _VOW_SPELL_TYPES:
                if Checks.Effects.HasBuff(Player.GetAgentID(), 1517):  # Vow of Silence
                    self.in_casting_routine = False
                    return False, 0

            # --- Expensive target resolution (only if all cheap checks passed) ---
            old_target = Player.GetTargetID()
            v_target = cast(int | None, self.GetAppropiateTarget(slot))

            if v_target is None or v_target == 0:
                self.in_casting_routine = False
                #print("No valid target found for skill slot", slot)
                return False, 0

            # --- Target-dependent checks ---

            # Check combo conditions
            combo_type = GLOBAL_CACHE.Skill.Data.GetCombo(self.skills[slot].skill_id)
            dagger_status = Agent.GetDaggerStatus(v_target)
            if ((combo_type == 1 and dagger_status not in (0, 3)) or
                (combo_type == 2 and dagger_status != 1) or
                (combo_type == 3 and dagger_status != 2)):
                self.in_casting_routine = False
                return False, v_target

            # Check if the skill has the required conditions
            if not self.AreCastConditionsMet(slot, v_target):
                self.in_casting_routine = False
                return False, v_target

            order_allowed, allow_refresh, _ = Checks.Skills.GetEnchantmentOrderState(
                cast(_CustomSkillDataLike, self.skills[slot]).custom_skill_data.EnchantmentOrder)
            if not order_allowed:
                self.in_casting_routine = False
                return False, v_target
            target_allegiance = self.skills[slot].custom_skill_data.TargetAllegiance
            if (
                target_allegiance != Skilltarget.NonWeaponSpelledAlly.value
                and not allow_refresh
                and self.HasEffect(v_target, self.skills[slot].skill_id)
            ):
                self.in_casting_routine = False
                return False, v_target

            return True, v_target
        
        def IsOOCSkill(self, slot):
            if Checks.Skills.GetEnchantmentOrderState(cast(_CustomSkillDataLike, self.skills[slot]).custom_skill_data.EnchantmentOrder)[2]:
                return True
            if self.skills[slot].custom_skill_data.Conditions.IsOutOfCombat:
                return True

            skill_type = self.skills[slot].custom_skill_data.SkillType
            skill_nature = self.skills[slot].custom_skill_data.Nature

            if(skill_type == SkillType.Form.value or
            skill_type == SkillType.Preparation.value or
            skill_nature == SkillNature.Healing.value or
            skill_nature == SkillNature.Hex_Removal.value or
            skill_nature == SkillNature.Condi_Cleanse.value or
            skill_nature == SkillNature.EnergyBuff.value or
            skill_nature == SkillNature.Resurrection.value
            ):
                return True

            return False
        
        def ChooseTarget(self, interact=True):       
            if not self.InAggro():
                return False

                
            called_target = self.GetPartyTarget()
            #if Agent.IsAlive(called_target):
            if called_target != 0:
                self.SafeInteract(called_target)
                return True
                
            nearest = Agents.GetNearestEnemy(self.get_combat_distance())
            if nearest != 0:
                self.SafeInteract(nearest)
                return True
                
        def GetWeaponAttackAftercast(self) -> int:
            return player_attack_time_ms(unknown_ms=1750)

                
        def _HandleCombat(self,ooc=False):
            """
            tries to Execute the next skill in the skill order.
            """
        
            slot = cast(int, self.skill_pointer)
            skill_id = self.skills[slot].skill_id
            
            is_skill_ready = self.IsSkillReady(slot)
                
            if not is_skill_ready:
                self.AdvanceSkillPointer()
                return False
            
            is_ooc_skill = self.IsOOCSkill(slot)

            if ooc and not is_ooc_skill:
                self.AdvanceSkillPointer()
                return False
            
            
            is_read_to_cast, target_agent_id = self.IsReadyToCast(slot)
    
            if not is_read_to_cast:
                self.AdvanceSkillPointer()
                return False
            

            if target_agent_id == 0:
                self.AdvanceSkillPointer()
                return False

            if not Agent.IsLiving(target_agent_id):
                return False
                
            self.in_casting_routine = True

            
            if self.fast_casting_exists:
                activation, recharge = Checks.Skills.apply_fast_casting(skill_id, self.fast_casting_level)
            else:
                activation = GLOBAL_CACHE.Skill.Data.GetActivation(skill_id)

            self.aftercast = activation * 1000
            self.aftercast += GLOBAL_CACHE.Skill.Data.GetAftercast(skill_id) * 1000 
            
            skill_type, _ = GLOBAL_CACHE.Skill.GetType(skill_id)
            if skill_type == SkillType.Attack.value:
                self.aftercast = self.GetWeaponAttackAftercast()
                
                
            self.aftercast += self.ping_handler.GetCurrentPing()

            self.aftercast_timer.SetThrottleTime(self.aftercast)
            self.aftercast_timer.Reset()
            if not Checks.Skills.GetEnchantmentOrderState(cast(_CustomSkillDataLike, self.skills[slot]).custom_skill_data.EnchantmentOrder)[0]:
                self.in_casting_routine = False
                self.ResetSkillPointer()
                return False
            GLOBAL_CACHE.SkillBar.UseSkill(self.skill_order[self.skill_pointer]+1, target_agent_id)
            self.ResetSkillPointer()
            return True
			
			
			

        
        def HandleCombat(self):
            if self.game_throttle_timer.IsExpired():
                self.game_throttle_timer.Reset()
                self.PrioritizeSkills()
                if not self.InAggro():
                    if self._HandleCombat(ooc=True):
                        #self.auto_attack_timer.Reset()
                        pass
                    return
                   

                if self._HandleCombat(ooc=False):
                    #self.auto_attack_timer.Reset()
                    return
                
                if self.auto_attack_timer.IsExpired():
                    player_id = Player.GetAgentID()
                    if Agent.IsHoldingItem(player_id):
                        self.auto_attack_timer.Reset()
                        self.ResetSkillPointer()
                        return

                    if (
                        not Agent.IsAttacking(player_id) and
                        not Agent.IsCasting(player_id) #and
                        #not Agent.IsMoving(Player.GetAgentID())    
                    ):
                        self.ChooseTarget()

                    self.auto_attack_timer.Reset()
                    self.ResetSkillPointer()
                    return
                
                
