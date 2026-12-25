"""Follower heroes: follow, behaviour and smart skill casts, moved from the Hero Helper widget.

Call ``update()`` once per frame; the settings in ``get_settings()`` say what runs.
"""

from __future__ import annotations

import random
import time
from collections.abc import Iterable
from collections.abc import Sequence
from typing import Any
from typing import NamedTuple
from typing import TypedDict

import PyPing
import PySystem

from py4gw.engine.basics.ActionQueue import ActionQueue
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Effect import Effects
from py4gw.engine.game.Item import Bag
from py4gw.engine.game.Item import Item
from py4gw.engine.game.ItemArray import ItemArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game.Skillbar import SkillBar
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

from .settings import get_settings

LOG_NAME = "Hero Helper"

ALL_HEXES = [
    "Amity", "Defender's_Zeal", "Pacifism", "Scourge_Enchantment",
    "Scourge_Healing", "Scourge_Sacrifice",

    "Atrophy", "Barbs", "Blood_Bond", "Cacophony", "Corrupt_Enchantment",
    "Defile_Defenses", "Defile_Flesh", "Depravity", "Faintheartedness",
    "Icy_Veins", "Insidious_Parasite", "Life_Siphon", "Life_Transfer",
    "Lingering_Curse", "Malaise", "Malign_Intervention", "Mark_of_Fury",
    "Mark_of_Pain", "Mark_of_Subversion", "Meekness", "Parasitic_Bond",
    "Price_of_Failure", "Putrid_Bile", "Reaper's_Mark", "Reckless_Haste",
    "Rigor_Mortis", "Rising_Bile", "Shadow_of_Fear", "Shivers_of_Dread",
    "Soul_Barbs", "Soul_Bind", "Soul_Leech", "Spinal_Shivers",
    "Spiteful_Spirit", "Spoil_Victor", "Suffering", "Ulcerous_Lungs",
    "Vile_Miasma", "Vocal_Minority", "Wail_of_Doom", "Weaken_Knees",
    "Wither",

    "Air_of_Disenchantment", "Arcane_Conundrum", "Arcane_Languor", "Backfire",
    "Calculated_Risk", "Clumsiness", "Confusing_Images", "Conjure_Nightmare",
    "Conjure_Phantasm", "Crippling_Anguish", "Diversion", "Empathy",
    "Enchanter's_Conundrum", "Ether_Lord", "Ether_Nightmare", "Ether_Phantom",
    "Ethereal_Burden", "Fevered_Dreams", "Fragility", "Frustration", "Guilt",
    "Ignorance", "Illusion_of_Pain", "Images_of_Remorse", "Imagined_Burden",
    "Ineptitude", "Kitah's_Burden", "Migraine", "Mind_Wrack", "Mistrust",
    "Overload", "Panic", "Phantom_Pain", "Power_Flux", "Power_Leech",
    "Price_of_Pride", "Recurring_Insecurity", "Shame", "Shared_Burden",
    "Shrinking_Armor", "Soothing_Images", "Spirit_Shackles",
    "Spirit_of_Failure", "Stolen_Speed", "Sum_of_All_Fears",
    "Visions_of_Regret", "Wandering_Eye", "Wastrel's_Demise",
    "Wastrel's_Worry", "Web_of_Disruption",

    "Ash_Blast", "Blurred_Vision", "Chilling_Winds", "Deep_Freeze",
    "Earthen_Shackles", "Freezing_Gust", "Frozen_Burst", "Glimmering_Mark",
    "Grasping_Earth", "Ice_Prison", "Ice_Spikes", "Icicles", "Icy_Shackles",
    "Incendiary_Bonds", "Lightning_Strike", "Lightning_Surge",
    "Mark_of_Rodgort", "Mind_Freeze", "Mirror_of_Ice", "Rust", "Shard_Storm",
    "Shatterstone", "Smoldering_Embers", "Teinai's_Prison", "Winter's_Embrace",

    "Assassin's_Promise", "Augury_of_Death", "Dark_Prison", "Enduring_Toxin",
    "Expose_Defenses", "Hidden_Caltrops", "Mark_of_Death", "Mark_of_Insecurity",
    "Mark_of_Instability", "Mirrored_Stance", "Scorpion_Wire", "Seeping_Wound",
    "Shadow_Fang", "Shadow_Prison", "Shadow_Shroud", "Shadowy_Burden",
    "Shameful_Fear", "Siphon_Speed", "Siphon_Strength",

    "Binding_Chains", "Dulled_Weapon", "Lamentation", "Painful_Bond",
    "Renewing_Surge",
]


class HeroSkillRecord(TypedDict):
    hero_index: int
    hero_agent_id: int
    skill_slot: int
    skill_id: int
    skill_name: str


class EnergyData(NamedTuple):
    percentage: float
    max: float
    current: int
    regen: float


class HealthData(NamedTuple):
    percentage: float
    max: float
    current: int
    regen: float


# (hero party position, skill slot, skill id, target agent id)
HeroCast = tuple[int, int, int, int]

action_queue = ActionQueue()


class Heroes:
    """Reads and commands for the follower heroes, shared by the smart skills, follow and scripts."""

    HERO_BEHAVIOUR_FIGHT = 0
    HERO_BEHAVIOUR_GUARD = 1
    HERO_BEHAVIOUR_AVOID_COMBAT = 2

    execution_timers: dict[str, float] = {}
    last_cast_logs: dict[tuple[Any, int, int], float] = {}
    console_logs: list[str] = []
    hero_skill_cache: list[HeroSkillRecord] = []
    last_map_id: int | None = None
    effect_cache: dict[tuple[int, int], dict[str, Any]] = {}
    agent_name_cache: dict[int, str] = {}
    cached_agent_ids: set[int] = set()

    @staticmethod
    def is_game_ready() -> bool:
        return Map.IsMapReady() and Party.IsPartyLoaded()

    @staticmethod
    def get_energy_data(agent_id: int | None = None) -> EnergyData:
        agent_id = agent_id or Player.GetAgentID()
        if not agent_id or Agent.IsDead(agent_id):
            return EnergyData(0, 0, 0, 0)

        perc = Agent.GetEnergy(agent_id)
        max_val = Agent.GetMaxEnergy(agent_id)
        return EnergyData(perc, max_val, int(perc * max_val), Agent.GetEnergyRegen(agent_id))

    @staticmethod
    def get_hp_data(agent_id: int | None = None) -> HealthData:
        agent_id = agent_id or Player.GetAgentID()
        if not agent_id or Agent.IsDead(agent_id):
            return HealthData(0, 0, 0, 0)

        perc = Agent.GetHealth(agent_id)
        max_val = Agent.GetMaxHealth(agent_id)
        return HealthData(perc, max_val, int(perc * max_val), Agent.GetHealthRegen(agent_id))

    @staticmethod
    def is_agent_alive(agent_id: int | None) -> bool:
        return agent_id is not None and Agent.IsLiving(agent_id)

    @staticmethod
    def set_heroes_behaviour(behaviour: int) -> None:
        heroes = Party.GetHeroes()
        if not heroes:
            return
        for hero in heroes:
            if hero.agent_id:
                Party.Heroes.SetHeroBehavior(hero.agent_id, behaviour)

    @staticmethod
    def flag_heroes(*position: float) -> None:
        x, y = position if position else Player.GetXY()
        if x is not None and y is not None:
            Party.Heroes.FlagAllHeroes(x, y)

    @staticmethod
    def unflag_heroes() -> None:
        Party.Heroes.UnflagAllHeroes()

    @staticmethod
    def can_execute_with_delay(identifier: str, delay_ms: int, jitter_ms: int = 0) -> bool:
        now = time.time() * 1000
        last = Heroes.execution_timers.get(identifier, 0)
        jitter = random.randint(-jitter_ms, jitter_ms) if jitter_ms else 0
        if now - last >= delay_ms + jitter:
            Heroes.execution_timers[identifier] = now
            return True
        return False

    @staticmethod
    def log_event(
        hero_id: int | None = None,
        skill_name: str | None = None,
        target_name: str | None = None,
        skill_id: int | None = None,
        target_id: int | None = None,
        message: str | None = None,
        cooldown: float = 10,
    ) -> None:
        if skill_id and target_id:
            key = (hero_id, skill_id, target_id)
            now = time.time()
            if key in Heroes.last_cast_logs and now - Heroes.last_cast_logs[key] < cooldown:
                return
            Heroes.last_cast_logs[key] = now
            message = f"Casting skill [{skill_name}] on target [{target_name}]"

        if message:
            Heroes.console_logs.append(message)
            Heroes.console_logs = Heroes.console_logs[-5:]
            PySystem.Console.Log(LOG_NAME, message, PySystem.Console.MessageType.Notice)

    @staticmethod
    def cache_hero_skills() -> list[HeroSkillRecord]:
        if not Heroes.should_update_cache():
            return Heroes.hero_skill_cache

        Heroes.hero_skill_cache.clear()
        Heroes.last_map_id = Map.GetMapID()

        for idx, hero in enumerate(Party.GetHeroes() or [], start=1):
            Heroes._cache_skills_for_hero(idx, hero.agent_id)

        return Heroes.hero_skill_cache

    @staticmethod
    def reset_hero_skill_cache() -> None:
        Heroes.hero_skill_cache.clear()

    @staticmethod
    def should_update_cache() -> bool:
        return Map.GetMapID() != Heroes.last_map_id

    @staticmethod
    def _cache_skills_for_hero(hero_index: int, hero_agent_id: int) -> None:
        skillbar = SkillBar.GetHeroSkillbar(hero_index)
        if not skillbar:
            return

        for slot, skill in enumerate(skillbar, start=1):
            Heroes.hero_skill_cache.append({
                "hero_index": hero_index,
                "hero_agent_id": hero_agent_id,
                "skill_slot": slot,
                "skill_id": skill.id.id,
                "skill_name": Skill.GetName(skill.id.id),
            })

    @staticmethod
    def get_active_effects(agent_id: int) -> dict[int, float]:
        return {
            effect.skill_id: effect.time_remaining or 5
            for effect in Effects.GetEffects(agent_id) or []
        }

    @staticmethod
    def should_check_effect(agent_id: int, effect_id: int) -> bool:
        key = (agent_id, effect_id)
        now = time.time()

        return key not in Heroes.effect_cache or now >= Heroes.effect_cache[key]["expires"]

    @staticmethod
    def update_effect_cache(agent_id: int, effect_id: int, time_left: float) -> None:
        Heroes.effect_cache[(agent_id, effect_id)] = {
            "result": True,
            "expires": time.time() + time_left,
        }

    @staticmethod
    def check_for_effects(agent_id: int, effect_ids: Iterable[int]) -> bool:
        if not Heroes.is_agent_alive(agent_id):
            return False

        active = Heroes.get_active_effects(agent_id)
        for effect_id in effect_ids:
            if effect_id not in active:
                continue
            if not Heroes.should_check_effect(agent_id, effect_id):
                return True
            Heroes.update_effect_cache(agent_id, effect_id, active[effect_id])
            return True
        return False

    @staticmethod
    def has_effect_on_player_or_heroes(effect_id: int) -> bool:
        agents = [Player.GetAgentID()] + [h.agent_id for h in Party.GetHeroes()]
        return any(Heroes.check_for_effects(aid, [effect_id]) for aid in agents)

    @staticmethod
    def get_heroes_with_skill(skill_id: int) -> list[HeroSkillRecord]:
        return [
            h for h in Heroes.cache_hero_skills()
            if h["skill_id"] == skill_id and Heroes.can_hero_cast_skill(h["hero_index"], skill_id)
        ]

    @staticmethod
    def can_hero_cast_skill(hero_index: int, skill_id: int) -> bool:
        skills = SkillBar.GetHeroSkillbar(hero_index)
        return any(s.id.id == skill_id and s.recharge == 0 for s in skills or [])

    @staticmethod
    def cast_hero_skill(hero_index: int, skill_slot: int, target_id: int) -> None:
        SkillBar.HeroUseSkill(target_id, skill_slot, hero_index)

    @staticmethod
    def get_nearby_range() -> float:
        return Range.Nearby.value

    @staticmethod
    def get_spell_cast_range() -> float:
        return Range.Spellcast.value

    @staticmethod
    def get_spirit_range() -> float:
        return Range.Spirit.value

    @staticmethod
    def is_specific_spirit_in_range(spirit_id: int, custom_range: float) -> bool:
        spirits = AgentArray.GetSpiritPetArray()
        if not spirits or spirit_id not in spirits:
            return False

        px, py = Player.GetXY()
        sx, sy = Agent.GetXY(spirit_id)
        return Utils.Distance((px, py), (sx, sy)) <= custom_range

    @staticmethod
    def count_spirits_in_range(spirit_ids: Iterable[int], custom_range: float) -> int:
        return sum(1 for sid in spirit_ids if Heroes.is_specific_spirit_in_range(sid, custom_range))

    @staticmethod
    def count_enemies_in_range(custom_range: float, position: tuple[float, float] | None = None) -> int:
        if position is None:
            position = Player.GetXY()
        return sum(
            1 for eid in AgentArray.GetEnemyArray() or []
            if not Agent.IsDead(eid) and Utils.Distance(position, Agent.GetXY(eid)) <= custom_range
        )

    @staticmethod
    def get_best_panic_target() -> int | None:
        player_pos = Player.GetXY()
        spell_range = Heroes.get_spell_cast_range()
        nearby_range = Range.Nearby.value
        enemy_ids = AgentArray.GetEnemyArray() or []

        candidates: list[tuple[int, int, float, int]] = []
        for enemy_id in enemy_ids:
            if not Heroes.is_agent_alive(enemy_id):
                continue

            enemy_pos = Agent.GetXY(enemy_id)
            distance_from_player = Utils.Distance(player_pos, enemy_pos)
            if distance_from_player > spell_range:
                continue

            clustered_enemies = Heroes.count_enemies_in_range(nearby_range, enemy_pos)
            if clustered_enemies < 3:
                continue

            candidates.append((
                -clustered_enemies,
                0 if Agent.IsCaster(enemy_id) else 1,
                distance_from_player,
                enemy_id,
            ))

        if not candidates:
            return None

        candidates.sort()
        return candidates[0][3]

    @staticmethod
    def get_best_xinrae_target() -> int | None:
        player_id = Player.GetAgentID()
        if not player_id:
            return None

        player_pos = Player.GetXY()
        ally_ids = set(AgentArray.GetAllyArray() or [])
        ally_ids.add(player_id)

        candidates: list[tuple[int, float, float, int]] = []
        for ally_id in ally_ids:
            if not Heroes.is_agent_alive(ally_id):
                continue
            if Agent.IsWeaponSpelled(ally_id):
                continue

            ally_pos = Agent.GetXY(ally_id)
            distance_from_player = Utils.Distance(player_pos, ally_pos)
            if distance_from_player > Heroes.get_spell_cast_range() * 1.2:
                continue

            enemies_near = Heroes.count_enemies_in_range(Range.Earshot.value, ally_pos)
            if enemies_near <= 0:
                continue

            candidates.append((
                -enemies_near,
                Agent.GetHealth(ally_id),
                distance_from_player,
                ally_id,
            ))

        if not candidates:
            return None

        candidates.sort()
        return candidates[0][3]

    @staticmethod
    def get_best_bip_target() -> int | None:
        def _get_shared_party_account(agent_id: int) -> Any:
            own_party_id = Party.GetPartyID()
            own_map_id = Map.GetMapID()
            own_region = Map.GetRegion()[0]
            own_district = Map.GetDistrict()
            own_language = Map.GetLanguage()[0]

            for account in GLOBAL_CACHE.ShMem.GetAllAccountData(sort_results=False, include_isolated=True) or []:
                if not getattr(account, "IsSlotActive", False):
                    continue
                if int(account.AgentData.AgentID) != int(agent_id):
                    continue
                if int(account.AgentPartyData.PartyID) != int(own_party_id):
                    continue
                same_map = (
                    int(account.AgentData.Map.MapID) == int(own_map_id) and
                    int(account.AgentData.Map.Region) == int(own_region) and
                    int(account.AgentData.Map.District) == int(own_district) and
                    int(account.AgentData.Map.Language) == int(own_language)
                )
                if same_map:
                    return account
            return None

        def _has_bip_style_effect(agent_id: int, effect_ids: list[int]) -> bool:
            if agent_id == Player.GetAgentID():
                return Heroes.check_for_effects(agent_id, effect_ids)

            account = _get_shared_party_account(agent_id)
            if account is None:
                return False

            active_buffs = {int(buff.SkillId) for buff in account.AgentData.Buffs.Buffs if int(buff.SkillId) != 0}
            return any(int(effect_id) in active_buffs for effect_id in effect_ids)

        def _get_party_energy_percentage(agent_id: int) -> float:
            if agent_id == Player.GetAgentID():
                return Heroes.get_energy_data(agent_id).percentage

            account = _get_shared_party_account(agent_id)
            if account is None:
                return 1.0

            return float(account.AgentData.Energy.Current)

        player_id = Player.GetAgentID()
        if not player_id:
            return None

        bip_id = Skill.GetID("Blood_is_Power")
        blood_ritual_id = Skill.GetID("Blood_Ritual")
        less_energy_threshold = 0.40
        spell_range = Heroes.get_spell_cast_range()
        player_pos = Player.GetXY()

        ordered_party_player_ids: list[int] = []
        for party_player in Party.GetPlayers() or []:
            agent_id = int(Party.Players.GetAgentIDByLoginNumber(party_player.login_number) or 0)
            if agent_id:
                ordered_party_player_ids.append(agent_id)

        for ally_id in ordered_party_player_ids:
            if not Heroes.is_agent_alive(ally_id):
                continue
            if Utils.Distance(player_pos, Agent.GetXY(ally_id)) > spell_range:
                continue
            if _has_bip_style_effect(ally_id, [bip_id, blood_ritual_id]):
                continue
            if _get_party_energy_percentage(ally_id) > less_energy_threshold:
                continue
            return ally_id

        return None

    @staticmethod
    def is_fighting(agent_id: int | None = None) -> bool:
        agent_id = agent_id or Player.GetAgentID()
        return Agent.IsAttacking(agent_id) or Agent.IsCasting(agent_id)

    @staticmethod
    def is_auto_attacking(agent_id: int | None = None) -> bool:
        agent_id = agent_id or Player.GetAgentID()
        return Agent.IsAttacking(agent_id)

    @staticmethod
    def is_hero_attacking() -> bool:
        return any(
            Agent.IsAttacking(hero.agent_id)
            for hero in Party.GetHeroes() or []
            if hero.agent_id
        )

    @staticmethod
    def can_cast(agent_id: int | None = None) -> bool:
        agent_id = agent_id or Player.GetAgentID()
        return bool(agent_id) and not any([
            Agent.IsDead(agent_id),
            Agent.IsKnockedDown(agent_id),
            Agent.IsCasting(agent_id),
            Agent.IsMoving(agent_id),
        ])

    @staticmethod
    def can_attack(agent_id: int | None = None) -> bool:
        agent_id = agent_id or Player.GetAgentID()
        return bool(agent_id) and not any([
            Agent.IsDead(agent_id),
            Agent.IsKnockedDown(agent_id),
            Agent.IsCasting(agent_id),
            Agent.IsMoving(agent_id),
            Agent.IsAttacking(agent_id),
        ])

    @staticmethod
    def can_fight(agent_id: int | None = None) -> bool:
        return Heroes.can_attack(agent_id) or Heroes.can_cast(agent_id)

    @staticmethod
    def get_aftercast(skill_id: int) -> float:
        activation = Skill.Data.GetActivation(skill_id)
        aftercast = Skill.Data.GetAftercast(skill_id)
        ping = PyPing.PingHandler().GetCurrentPing()
        return max(activation * 1000 + aftercast * 750 + ping + 50, 500)

    @staticmethod
    def smartcast_hero_skill(
        skill_id: int,
        min_enemies: int = 0,
        enemy_range_check: float | None = None,
        effect_check: bool = False,
        cast_target_id: int | None = None,
        hero_target: bool = False,
        distance_check_range: float | None = None,
        allow_out_of_combat: bool = False,
        min_health_perc: float | None = None,
        min_energy_perc: float | None = None,
        target_distance_check_range: float | None = None,
        exclude_caster_target: bool = False,
    ) -> HeroCast | None:
        """The first follower hero that can cast this skill now, and on whom; None if none can."""
        heroes_ready = Heroes.get_heroes_with_skill(skill_id)
        if not heroes_ready:
            return None

        player_id = Player.GetAgentID()
        if not player_id or not Heroes.is_agent_alive(player_id):
            return None

        cast_target_id = cast_target_id or player_id

        if min_enemies > 0:
            enemy_range_check = enemy_range_check or Heroes.get_spell_cast_range()
            enemies_near = Heroes.count_enemies_in_range(enemy_range_check, Player.GetXY())

            if not allow_out_of_combat and enemies_near < min_enemies and not Heroes.is_fighting():
                return None

        if effect_check and Heroes.check_for_effects(cast_target_id, [skill_id]):
            return None

        distance_check_range = distance_check_range or Heroes.get_spell_cast_range() + 200

        for hero in heroes_ready:
            hero_index = hero["hero_index"]
            hero_id = hero.get("hero_agent_id") or Party.Heroes.GetHeroAgentIDByPartyPosition(hero_index)
            if not hero_id:
                continue
            if exclude_caster_target and hero_id == cast_target_id:
                continue

            distance = Utils.Distance(Player.GetXY(), Agent.GetXY(hero_id))
            if distance > distance_check_range:
                continue

            if hero_target:
                cast_target_id = hero_id

            if cast_target_id and target_distance_check_range is not None:
                target_distance = Utils.Distance(Agent.GetXY(hero_id), Agent.GetXY(cast_target_id))
                if target_distance > target_distance_check_range:
                    continue

            energy = Heroes.get_energy_data(hero_id)
            health = Heroes.get_hp_data(hero_id)

            if min_health_perc and health.percentage < min_health_perc:
                continue
            if min_energy_perc and energy.percentage < min_energy_perc:
                continue
            if energy.current <= Skill.Data.GetEnergyCost(skill_id):
                continue
            if not Heroes.can_hero_cast_skill(hero_index, skill_id):
                continue

            return hero_index, hero["skill_slot"], skill_id, cast_target_id

        return None

    @staticmethod
    def cache_agent_names() -> None:
        if Heroes.should_update_cache():
            Heroes.reset_agent_name_cache()
            Heroes.cached_agent_ids.clear()

        agents = (
            set(AgentArray.GetNPCMinipetArray()) |
            set(AgentArray.GetAllyArray()) |
            set(AgentArray.GetNeutralArray())
        )

        new_ids = agents - Heroes.cached_agent_ids
        for aid in new_ids:
            Agent.RequestName(aid)

        for aid in agents:
            if aid not in Heroes.agent_name_cache and Agent.IsNameReady(aid):
                Heroes.agent_name_cache[aid] = Agent.GetNameByID(aid)

        Heroes.cached_agent_ids.update(new_ids)

    @staticmethod
    def get_agent_name_by_id(agent_id: int) -> str | None:
        if agent_id in Heroes.agent_name_cache:
            return Heroes.agent_name_cache[agent_id]

        Agent.RequestName(agent_id)
        if Agent.IsNameReady(agent_id):
            name = Agent.GetNameByID(agent_id)
            Heroes.agent_name_cache[agent_id] = name
            return name

        return None

    @staticmethod
    def reset_agent_name_cache() -> None:
        Heroes.agent_name_cache.clear()

    @staticmethod
    def is_melee_class() -> bool:
        player_id = Player.GetAgentID()
        if not player_id:
            return False

        profession, _ = Agent.GetProfessionNames(player_id)
        return profession in {"Assassin", "Dervish", "Warrior", "Paragon", "Ranger"}

    @staticmethod
    def holds_melee_weapon() -> bool:
        items = ItemArray.GetItemArray(ItemArray.CreateBagList(Bag.Equipped_Items))
        if not items:
            return False

        main_hand = items[0] if items else None
        if not main_hand:
            return False

        item_type, _ = Item.GetItemType(main_hand)
        return item_type in {2, 15, 27, 32, 35, 36}  # axe, hammer, sword, daggers, scythe, spear

    @staticmethod
    def holds_physical_weapon() -> bool:
        player_id = Player.GetAgentID()
        if not player_id:
            return False

        # Query the active main-hand item directly.  The equipped-items bag is
        # not ordered by weapon slot, and the higher-level weapon-name mapping
        # can lag newly exposed weapon variants.
        weapon_item_type = Agent.GetWeaponItemType(player_id)
        physical_item_types = {2, 5, 15, 27, 32, 35, 36}
        return weapon_item_type in physical_item_types or Agent.IsMartial(player_id)

    @staticmethod
    def format_spell_title_case(spell_name: str) -> str:
        skip = {"of"}
        words = spell_name.split()
        return "_".join(
            word.capitalize() if word.lower() not in skip else word.lower()
            for word in words
        )

    @staticmethod
    def find_maintenance_cast(
        skill_id: int,
        target_ids: Sequence[int],
        exclude_caster_target: bool = False,
        **smartcast_options: Any,
    ) -> tuple[Any, int] | None:
        if not target_ids:
            return None

        uncovered_targets = [
            target_id for target_id in target_ids
            if not Heroes.check_for_effects(target_id, [skill_id])
        ]
        if not uncovered_targets:
            return None

        for target_id in uncovered_targets:
            result = Heroes.smartcast_hero_skill(
                skill_id=skill_id,
                cast_target_id=target_id,
                effect_check=False,
                target_distance_check_range=Heroes.get_spell_cast_range(),
                exclude_caster_target=exclude_caster_target,
                **smartcast_options,
            )
            if result:
                return result, target_id

        return None

    @staticmethod
    def get_party_member_ids() -> list[int]:
        targets: list[int] = []
        player_id = Player.GetAgentID()
        if player_id:
            targets.append(player_id)

        for party_player in Party.GetPlayers() or []:
            party_player_id = Party.Players.GetAgentIDByLoginNumber(party_player.login_number)
            if party_player_id and party_player_id not in targets:
                targets.append(party_player_id)

        for hero in Party.GetHeroes() or []:
            hero_id = hero.agent_id
            if hero_id and hero_id not in targets:
                targets.append(hero_id)

        return targets

    @staticmethod
    def get_melee_party_targets() -> list[int]:
        return [
            agent_id for agent_id in Heroes.get_party_member_ids()
            if Heroes.is_agent_alive(agent_id) and Checks.Agents.IsMelee(agent_id)
        ]


hero_aftercast_timers: dict[int, float] = {}


def execute_hero_skill(hero_index: int, skill_slot: int, skill_id: int, target_id: int) -> None:
    now = time.time()

    if None in (hero_index, skill_slot, skill_id, target_id):
        Heroes.log_event(message=(
            f"Error: Invalid parameters in execute_hero_skill(). "
            f"hero_index={hero_index}, skill_slot={skill_slot}, "
            f"skill_id={skill_id}, target_id={target_id}"
        ))
        return

    if not Heroes.can_hero_cast_skill(hero_index, skill_id):
        return

    if hero_index in hero_aftercast_timers and now < hero_aftercast_timers[hero_index]:
        return

    Heroes.cast_hero_skill(hero_index, skill_slot, target_id)
    delay = Heroes.get_aftercast(skill_id) / 1000
    hero_aftercast_timers[hero_index] = now + delay


def smart_interrupt() -> None:
    if Party.GetHeroCount() == 0:
        return

    if not Heroes.can_execute_with_delay("smart_interrupt", 250):
        return

    skills_to_rupt_ids = {Skill.GetID(name) for name in get_settings().skills_to_rupt}
    skill_class_pairs = [
        (Skill.GetID("Cry_of_Frustration"), "Mesmer"),
        (Skill.GetID("Power_Drain"), "Mesmer"),
    ]

    spell_range = Heroes.get_spell_cast_range()
    player_pos = Player.GetXY()
    enemies = AgentArray.GetEnemyArray() or []

    casting_enemies = [
        eid for eid in enemies
        if Heroes.is_agent_alive(eid)
        and Agent.IsCasting(eid)
        and Utils.Distance(player_pos, Agent.GetXY(eid)) <= spell_range
        and Agent.GetCastingSkillID(eid) in skills_to_rupt_ids
    ]

    if not casting_enemies:
        return

    casting_enemies.sort(key=lambda eid: Utils.Distance(player_pos, Agent.GetXY(eid)))

    for enemy_id in casting_enemies:
        for skill_id, _ in skill_class_pairs:
            result = Heroes.smartcast_hero_skill(
                skill_id=skill_id,
                enemy_range_check=spell_range,
                cast_target_id=enemy_id,
                distance_check_range=spell_range + 200,
                target_distance_check_range=spell_range,
            )
            if result:
                execute_hero_skill(*result)
                return  # Interrupt once per cycle


def smart_panic() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_panic", 500):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    target_id = Heroes.get_best_panic_target()
    if not target_id:
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=Skill.GetID("Panic"),
        cast_target_id=target_id,
        effect_check=True,
        distance_check_range=Heroes.get_spell_cast_range() + 200,
        target_distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=False,
        min_energy_perc=0.20,
    )

    if result:
        execute_hero_skill(*result)


def smart_hex_removal() -> None:
    if not Heroes.can_execute_with_delay("smart_hex_removal", 1000):
        return
    if Party.GetHeroCount() == 0:
        return

    player_id = Player.GetAgentID()
    if not player_id or not Heroes.is_agent_alive(player_id):
        return

    settings = get_settings()
    profs = Agent.GetProfessionShortNames(player_id)
    is_paragon = "P" in profs

    hex_sets = [
        (Heroes.holds_melee_weapon(), settings.hexes_melee),
        (not Heroes.holds_melee_weapon(), settings.hexes_caster),
        (True, settings.hexes_all),
        (is_paragon, settings.hexes_paragon),
        (True, settings.hexes_user),
    ]

    if not any(
        cond and Heroes.check_for_effects(player_id, {Skill.GetID(name) for name in hex_list})
        for cond, hex_list in hex_sets
    ):
        return

    hex_removal_skills = [
        "Shatter_Hex", "Remove_Hex", "Smite_Hex", "Blessed_Light",
    ]

    for skill_id in map(Skill.GetID, hex_removal_skills):
        result = Heroes.smartcast_hero_skill(skill_id=skill_id)
        if result:
            execute_hero_skill(*result)
            break


def smart_cond_removal() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_cond_removal", 250):
        return

    player_id = Player.GetAgentID()
    if not player_id or not Heroes.is_agent_alive(player_id):
        return

    conditions = get_settings().conditions
    cond_sets = {
        "melee": {data["id"] for data in conditions.values() if data["melee"]},
        "caster": {data["id"] for data in conditions.values() if data["caster"]},
        "both": {data["id"] for data in conditions.values() if data["both"]},
    }

    holds_melee = Heroes.holds_melee_weapon()
    condition_found = (
        (holds_melee and Heroes.check_for_effects(player_id, cond_sets["melee"])) or
        (not holds_melee and Heroes.check_for_effects(player_id, cond_sets["caster"])) or
        Heroes.check_for_effects(player_id, cond_sets["both"])
    )

    if not condition_found:
        return

    cond_removal_skills = [
        "Mend_Body_and_Soul", "Dismiss_Condition", "Mend_Condition",
        "Smite_Condition", "Purge_Conditions", "Mend_Ailment",
        "Its_Just_a_Flesh_Wound", "Blessed_Light",
    ]

    for skill_id in map(Skill.GetID, cond_removal_skills):
        result = Heroes.smartcast_hero_skill(skill_id=skill_id)
        if result:
            execute_hero_skill(*result)
            break


def smart_vigorous() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_vigorous", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return
    if not Heroes.is_melee_class() or not Heroes.holds_melee_weapon():
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=Skill.GetID("Vigorous_Spirit"),
        min_enemies=2,
        enemy_range_check=Heroes.get_nearby_range(),
        effect_check=True,
        distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=False,
        min_energy_perc=0.25,
    )

    if result:
        execute_hero_skill(*result)


def smart_splinter() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_splinter", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return
    if not Heroes.is_melee_class() or not Heroes.holds_melee_weapon():
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=Skill.GetID("Splinter_Weapon"),
        min_enemies=2,
        enemy_range_check=Heroes.get_spirit_range(),
        effect_check=True,
        distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=False,
        min_energy_perc=0.25,
    )

    if result:
        execute_hero_skill(*result)


def smart_xinrae() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_xinrae", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    target_id = Heroes.get_best_xinrae_target()
    if not target_id:
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=Skill.GetID("Xinraes_Weapon"),
        cast_target_id=target_id,
        distance_check_range=Heroes.get_spell_cast_range() * 1.2,
        target_distance_check_range=Heroes.get_spell_cast_range() * 1.2,
        allow_out_of_combat=False,
        min_energy_perc=0.25,
    )

    if result:
        execute_hero_skill(*result)


def smart_honor() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_honor", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    honor_id = Skill.GetID("Strength_of_Honor")
    selection = Heroes.find_maintenance_cast(
        skill_id=honor_id,
        target_ids=Heroes.get_melee_party_targets(),
        min_enemies=0,
        enemy_range_check=Heroes.get_spell_cast_range(),
        distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=True,
        min_energy_perc=0.25,
    )
    if selection:
        execute_hero_skill(*selection[0])


def smart_life_bond() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_life_bond", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    life_bond_id = Skill.GetID("Life_Bond")
    selection = Heroes.find_maintenance_cast(
        skill_id=life_bond_id,
        target_ids=Heroes.get_melee_party_targets(),
        exclude_caster_target=True,
        min_enemies=0,
        enemy_range_check=Heroes.get_spell_cast_range(),
        distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=True,
        min_energy_perc=0.25,
    )
    if selection:
        execute_hero_skill(*selection[0])


def smart_dark_aura() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_dark_aura", 1000):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    # Only cast on Necromancer primary players
    primary, _ = Agent.GetProfessionNames(player_id)
    if primary != "Necromancer":
        return

    masochism_id = Skill.GetID("Masochism")
    dark_aura_id = Skill.GetID("Dark_Aura")

    # Get heroes with Dark Aura skill
    heroes_with_dark_aura = Heroes.get_heroes_with_skill(dark_aura_id)
    if not heroes_with_dark_aura:
        return

    # Check the first hero with Dark Aura
    hero_info = heroes_with_dark_aura[0]
    hero_index = hero_info["hero_index"]
    hero_id = Party.Heroes.GetHeroAgentIDByPartyPosition(hero_index)

    if not hero_id or not Heroes.is_agent_alive(hero_id):
        return

    # Check if the hero has Masochism active on themselves
    if not Heroes.check_for_effects(hero_id, [masochism_id]):
        # Cast Masochism on the hero itself
        result = Heroes.smartcast_hero_skill(
            skill_id=masochism_id,
            min_enemies=0,
            enemy_range_check=Heroes.get_spell_cast_range(),
            effect_check=True,
            hero_target=True,  # Cast on the hero itself
            distance_check_range=Heroes.get_spell_cast_range(),
            allow_out_of_combat=True,
            min_energy_perc=0.25,
        )
        if result:
            execute_hero_skill(*result)
            return  # Wait for Masochism to be applied before casting Dark Aura

    # Only cast Dark Aura if Masochism is already active on the hero
    result = Heroes.smartcast_hero_skill(
        skill_id=dark_aura_id,
        min_enemies=0,
        enemy_range_check=Heroes.get_spell_cast_range(),
        effect_check=True,
        distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=True,
        min_energy_perc=0.25,
    )

    if result:
        execute_hero_skill(*result)


def smart_st() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_st", 1000):
        return
    if not Heroes.is_fighting():
        return

    spirit_range = Heroes.get_spirit_range() + 200
    spell_range = Heroes.get_spell_cast_range()

    for skill_name in ["Shelter", "Union"]:
        result = Heroes.smartcast_hero_skill(
            skill_id=Skill.GetID(skill_name),
            min_enemies=3,
            enemy_range_check=spell_range,
            hero_target=True,
            effect_check=True,
            distance_check_range=spirit_range,
        )
        if result:
            execute_hero_skill(*result)


def smart_sos() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_sos", 1000):
        return

    player_pos = Player.GetXY()
    enemies_in_range = Heroes.count_enemies_in_range(Heroes.get_spell_cast_range(), player_pos)
    sos_spirits = [4229, 4230, 4231]
    spirits_in_range = Heroes.count_spirits_in_range(sos_spirits, Heroes.get_spell_cast_range() + 200)

    needs_sos = (
        (enemies_in_range > 6 and spirits_in_range < 3) or
        (enemies_in_range > 4 and spirits_in_range < 2) or
        (enemies_in_range > 2 and spirits_in_range < 1)
    )

    if not needs_sos or not (Heroes.is_fighting() or Heroes.can_fight()):
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=Skill.GetID("Signet_of_Spirits"),
        min_enemies=0,
        enemy_range_check=Heroes.get_spell_cast_range(),
        hero_target=True,
        distance_check_range=Heroes.get_spell_cast_range() + 200,
    )

    if result:
        execute_hero_skill(*result)


def smart_bip() -> None:
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_bip", 500):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    bip_id = Skill.GetID("Blood_is_Power")
    target_id = Heroes.get_best_bip_target()
    if not target_id:
        return

    result = Heroes.smartcast_hero_skill(
        skill_id=bip_id,
        min_enemies=0,
        enemy_range_check=Heroes.get_spell_cast_range(),
        effect_check=True,
        cast_target_id=target_id,
        distance_check_range=Heroes.get_spell_cast_range() + 200,
        target_distance_check_range=Heroes.get_spell_cast_range(),
        allow_out_of_combat=True,
        min_health_perc=0.5,
    )

    if result:
        execute_hero_skill(*result)


def smart_incoming_fallback() -> None:
    """Force heroes to use Incoming! and Fall Back! regardless of Essence of Celerity being active."""
    if Party.GetHeroCount() == 0:
        return
    if not Heroes.can_execute_with_delay("smart_incoming_fallback", 500):
        return

    player_id = Player.GetAgentID()
    if not Heroes.is_agent_alive(player_id):
        return

    # Only use these shouts out of combat
    if Heroes.count_enemies_in_range(Heroes.get_spell_cast_range(), Player.GetXY()) > 0:
        return

    incoming_id = Skill.GetID("Incoming")
    fallback_id = Skill.GetID("Fall_Back")

    # Both shouts are party-wide: if the player already has either one active, no cast needed
    if Heroes.check_for_effects(player_id, [incoming_id, fallback_id]):
        return

    # Try Incoming first, then Fall Back, whichever a hero has ready
    for skill_id in [incoming_id, fallback_id]:
        result = Heroes.smartcast_hero_skill(
            skill_id=skill_id,
            min_enemies=0,
            effect_check=False,          # combined check already done above
            hero_target=True,            # shout is Self-targeting, cast on the hero itself
            distance_check_range=Heroes.get_spell_cast_range() + 200,
            allow_out_of_combat=True,
        )
        if result:
            execute_hero_skill(*result)
            return


# Follow state
last_follow_state: bool | None = None
last_player_position: tuple[float, float] | None = None
follow_toggled_time: float = 0
last_movement_time: float = 0
last_autoattack_unfollow_time: float = 0
is_waiting_to_unfollow = False
is_following_disabled_due_to_idle = False
is_following_disabled_due_to_attack = False
is_following_active = False
last_logged_follow_delay: int = 0


def should_unfollow_due_to_idle(current_position: tuple[float, float], min_moving_time: float) -> bool:
    if not last_player_position:
        return False
    return current_position == last_player_position and (time.time() - last_movement_time) >= min_moving_time


def smart_hero_follow() -> None:
    global is_following_active, last_logged_follow_delay, last_follow_state

    settings = get_settings()
    if not is_following_active:
        Heroes.log_event(message=f"Heroes on follow every ({settings.follow_delay}ms)")

    action_queue.add_action(Heroes.flag_heroes)
    is_following_active = True
    last_logged_follow_delay = settings.follow_delay
    last_follow_state = settings.smart_follow_toggled

    if settings.hero_behaviour != Heroes.HERO_BEHAVIOUR_AVOID_COMBAT:
        settings.last_known_hero_behaviour = settings.hero_behaviour
        set_hero_behaviour(Heroes.HERO_BEHAVIOUR_AVOID_COMBAT)
        settings.hero_behaviour = Heroes.HERO_BEHAVIOUR_AVOID_COMBAT


def smart_hero_unfollow() -> None:
    global is_following_active, last_follow_state

    if not is_following_active:
        return

    settings = get_settings()
    action_queue.add_action(Heroes.unflag_heroes)
    Heroes.log_event(message="Heroes have stopped following")

    if settings.hero_behaviour != settings.last_known_hero_behaviour:
        set_hero_behaviour(settings.last_known_hero_behaviour)
        settings.hero_behaviour = settings.last_known_hero_behaviour

    is_following_active = False
    last_follow_state = settings.smart_follow_toggled


def update_hero_follow_state() -> None:
    global last_follow_state, last_player_position, last_movement_time
    global follow_toggled_time, last_autoattack_unfollow_time
    global is_waiting_to_unfollow, is_following_disabled_due_to_idle
    global is_following_disabled_due_to_attack, is_following_active

    if not Heroes.can_execute_with_delay("update_follow_state", 500):
        return

    settings = get_settings()
    now = time.time()
    current_pos = Player.GetXY()
    enemies_nearby = Heroes.count_enemies_in_range(Heroes.get_spell_cast_range(), current_pos)
    idle_threshold = 2 if enemies_nearby > 0 else 5

    if settings.smart_follow_toggled and last_follow_state != settings.smart_follow_toggled:
        follow_toggled_time = now

    if Heroes.is_auto_attacking():
        smart_hero_unfollow()
        is_following_disabled_due_to_attack = True
        last_autoattack_unfollow_time = now
        return

    if now - last_autoattack_unfollow_time < 8:
        return

    is_following_disabled_due_to_attack = False

    if not settings.smart_follow_toggled:
        smart_hero_unfollow()
        return

    if should_unfollow_due_to_idle(current_pos, idle_threshold):
        if now - follow_toggled_time >= idle_threshold and not is_waiting_to_unfollow:
            smart_hero_unfollow()
            is_waiting_to_unfollow = True
            is_following_disabled_due_to_idle = True
            return

    if current_pos != last_player_position:
        last_movement_time = now
        is_waiting_to_unfollow = False
        if is_following_disabled_due_to_idle:
            smart_hero_follow()
            is_following_disabled_due_to_idle = False

    if not is_following_disabled_due_to_idle and not is_following_disabled_due_to_attack:
        smart_hero_follow()

    last_player_position = current_pos
    last_follow_state = settings.smart_follow_toggled


def set_hero_behaviour(behaviour: int) -> None:
    """Queue every follower hero onto this behaviour: 0 Fight, 1 Guard, 2 Avoid Combat."""
    action_queue.add_action(lambda: Heroes.set_heroes_behaviour(behaviour))

    behaviour_str = {
        Heroes.HERO_BEHAVIOUR_FIGHT: "Fight",
        Heroes.HERO_BEHAVIOUR_GUARD: "Guard",
        Heroes.HERO_BEHAVIOUR_AVOID_COMBAT: "Avoid",
    }.get(behaviour, f"Unknown ({behaviour})")

    Heroes.log_event(message=f"Set all heroes to {behaviour_str}.")


def update() -> None:
    """One frame of follower-hero work: follow, the enabled smart skills, queued commands, settings save."""
    if not Heroes.is_game_ready():
        return

    settings = get_settings()

    if Heroes.can_execute_with_delay("cache_agent_names", 2000):
        Heroes.cache_agent_names()
        Heroes.cache_hero_skills()

    if Map.IsExplorable():
        update_hero_follow_state()
        if settings.smart_interrupt_toggled:
            smart_interrupt()
        if settings.smart_panic_enabled:
            smart_panic()
        if settings.smart_hex_cleanse_toggled:
            smart_hex_removal()
        if settings.smart_con_cleanse_toggled:
            smart_cond_removal()
        if settings.smart_vigorous_enabled:
            smart_vigorous()
        if settings.smart_splinter_enabled:
            smart_splinter()
        if settings.smart_xinrae_enabled:
            smart_xinrae()
        if settings.smart_honor_enabled:
            smart_honor()
        if settings.smart_life_bond_enabled:
            smart_life_bond()
        if settings.smart_dark_aura_enabled:
            smart_dark_aura()
        if settings.smart_st_enabled:
            smart_st()
        if settings.smart_bip_enabled:
            smart_bip()
        if settings.smart_sos_enabled:
            smart_sos()
        if settings.smart_incoming_fallback_enabled:
            smart_incoming_fallback()

    if not action_queue.is_empty():
        action_queue.execute_next()

    settings.save_if_changed()
