from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.game_checks.Agents import Agents
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.game_checks.Targeting import Targeting
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.enemy_blacklist import EnemyBlacklist

from .constants import BLOOD_IS_POWER
from .constants import BLOOD_RITUAL


def _filter_blacklisted(agent_id: int) -> int:
    """Return 0 if the agent is blacklisted (by model ID or name), otherwise return agent_id unchanged."""
    if agent_id == 0:
        return 0
    bl = EnemyBlacklist()
    if bl.is_empty():
        return agent_id
    return 0 if bl.is_blacklisted(agent_id) else agent_id

def GetAllAlliesArray(distance=Range.SafeCompass.value, ordered=True):
    #Pets are added here
    ally_array = Targeting.GetAllAlliesArray(distance, ordered=ordered)
    return ally_array

def FilterAllyArray(array, distance, other_ally=False, filter_skill_id=0):
    #this is multibox!
    from .utils import CheckForEffect
    array = AgentArray.Filter.ByDistance(array, Player.GetXY(), distance)
    array = AgentArray.Filter.ByCondition(array, lambda agent_id: Agent.IsAlive(agent_id))
        
    if other_ally:
        array = AgentArray.Filter.ByCondition(array, lambda agent_id: Player.GetAgentID() != agent_id)
    
    if filter_skill_id != 0:
        array = AgentArray.Filter.ByCondition(array, lambda agent_id: not CheckForEffect(agent_id, filter_skill_id))
    
    return array

def SortAlliesByLowestHp(agent_array):
    """Sort allies by current HP ascending, with party position as a stable
    tiebreak. Python's sort is stable, so equal-HP entries preserve party order
    (players -> heroes -> pet-owners)."""
    party_order = {
        agent_id: index
        for index, agent_id in enumerate(GetAllAlliesArray(Range.SafeCompass.value, ordered=True) or [])
    }
    fallback_index = len(party_order)
    return sorted(
        agent_array or [],
        key=lambda agent_id: (
            Agent.GetHealth(agent_id),
            party_order.get(agent_id, fallback_index),
            agent_id,
        ),
    )


def IsResurrectablePartyMember(agent_id: int) -> bool:
    if not agent_id or not Agent.IsValid(agent_id):
        return False
    return Routines.Party.IsPartyMember(agent_id)


def TargetDeadPartyMember(
    distance=Range.Spellcast.value,
    reserve: bool = False,
    skill_id: int = 0,
    aftercast_delay: int = 250,
):
    if reserve:
        return Agents.GetResurrectionTarget(
            distance,
            reserve=True,
            skill_id=skill_id,
            aftercast_delay=aftercast_delay,
        )
    return Agents.GetDeadAlly(distance)

def TargetAllyByPredicate(
    predicate=None,
    other_ally=False,
    filter_skill_id=0,
    include_spirit_pets=False,
    distance=Range.Spellcast.value,
):
    ally_array = GetAllAlliesArray(distance, ordered=True)
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)

    if not include_spirit_pets:
        spirit_pet_ids = set(AgentArray.GetSpiritPetArray() or [])
        ally_array = [agent_id for agent_id in ally_array if agent_id not in spirit_pet_ids]

    if predicate is not None:
        ally_array = AgentArray.Filter.ByCondition(ally_array, predicate)

    return Utils.GetFirstFromArray(ally_array)

def TargetLowestAlly(other_ally=False, filter_skill_id=0, distance=Range.Spellcast.value):
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id) 
     
    
    spirit_pet_array = AgentArray.GetSpiritPetArray()
    spirit_pet_array = FilterAllyArray(spirit_pet_array, distance, other_ally, filter_skill_id)
    spirit_pet_array = AgentArray.Filter.ByCondition(spirit_pet_array, lambda agent_id: not Agent.IsSpawned(agent_id)) #filter spirits
    ally_array = AgentArray.Manipulation.Merge(ally_array, spirit_pet_array) #added Pets

    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetAllyWithMostAdjacentEnemies(
    distance: float = Range.Spellcast.value,
    adjacent_range: float = Range.Adjacent.value,
    min_enemies: int = 2,
) -> int:
    """Select any living allied creature surrounded by enough living foes.

    Unlike the ordinary ally selectors, this intentionally includes spirits
    and minions and does not apply persistent-effect filtering. Ancestors'
    Rage ends after one second, so an effect-presence filter would incorrectly
    suppress valid summoned targets whose effects are not observable.
    """
    player_id = Player.GetAgentID()
    player_xy = Player.GetXY()
    candidate_ids = set(AgentArray.GetAllyArray() or [])
    candidate_ids.update(AgentArray.GetSpiritPetArray() or [])
    candidate_ids.update(AgentArray.GetMinionArray() or [])
    candidate_ids.update(AgentArray.GetNPCMinipetArray() or [])
    if player_id:
        candidate_ids.add(player_id)

    candidates = [
        agent_id
        for agent_id in candidate_ids
        if agent_id
        and Agent.IsValid(agent_id)
        and Agent.IsTargettable(agent_id)
        and Agent.IsAlive(agent_id)
        and Utils.Distance(Agent.GetXY(agent_id), player_xy) <= distance
    ]

    return Targeting.PickClusteredTarget(
        adjacent_range,
        filter_radius=distance,
        candidate_agent_ids=candidates,
        min_enemy_targets=min_enemies,
        candidate_is_enemy=False,
    )


def _is_buffable_ally(agent_id: int, player_xy: tuple[float, float], distance: float) -> bool:
    """Return whether an ally can receive a buff: valid, targetable, alive and in range."""
    return bool(
        agent_id
        and Agent.IsValid(agent_id)
        and Agent.IsTargettable(agent_id)
        and Agent.IsAlive(agent_id)
        and Utils.Distance(Agent.GetXY(agent_id), player_xy) <= distance
    )


def TargetSplinterWeapon(distance=Range.Spellcast.value):
    """Resolve Splinter Weapon's ordered martial/summon target policy.

    Party members deliberately outrank temporary allies, matching the game's
    current AI priority. EVAS is the first non-party fallback because its
    dagger chain reliably spends Splinter's limited attack charges; minions
    are the final fallback. Candidates carrying any weapon spell are skipped
    here so selection can continue into the next priority tier.
    """
    ebon_vanguard_assassin_model_id = 5903
    player_id = Player.GetAgentID()
    player_xy = Player.GetXY()

    def is_eligible(agent_id: int) -> bool:
        return (
            _is_buffable_ally(agent_id, player_xy, distance)
            and not Checks.Agents.IsWeaponSpelled(agent_id)
        )

    if is_eligible(player_id) and Checks.Agents.IsMartial(player_id):
        return player_id

    party_candidates = [
        agent_id
        for agent_id in GetAllAlliesArray(distance, ordered=True) or []
        if agent_id != player_id
        and is_eligible(agent_id)
        and Routines.Party.IsPartyMember(agent_id)
        and Checks.Agents.IsMartial(agent_id)
    ]
    if party_candidates:
        return party_candidates[0]

    allied_creatures = set(AgentArray.GetAllyArray() or [])
    allied_creatures.update(AgentArray.GetNPCMinipetArray() or [])
    evas_candidates = [
        agent_id
        for agent_id in allied_creatures
        if is_eligible(agent_id)
        and Agent.GetModelID(agent_id) == ebon_vanguard_assassin_model_id
    ]
    if evas_candidates:
        return min(
            evas_candidates,
            key=lambda agent_id: (Utils.Distance(Agent.GetXY(agent_id), player_xy), agent_id),
        )

    minion_candidates = [
        agent_id
        for agent_id in AgentArray.GetMinionArray() or []
        if is_eligible(agent_id)
    ]
    if minion_candidates:
        return min(
            minion_candidates,
            key=lambda agent_id: (Utils.Distance(Agent.GetXY(agent_id), player_xy), agent_id),
        )

    return 0


def TargetMinionOrAllyNonEnchanted(filter_skill_id=0, distance=Range.Spellcast.value):
    minion_array = AgentArray.GetMinionArray()
    minion_array = AgentArray.Filter.ByDistance(minion_array, Player.GetXY(), distance)
    minion_array = AgentArray.Filter.ByCondition(minion_array, lambda agent_id: Agent.IsAlive(agent_id))
    minion_array = AgentArray.Filter.ByCondition(minion_array, lambda agent_id: not Agent.IsEnchanted(agent_id))
    minion_array = SortAlliesByLowestHp(minion_array)
    minion_target = Utils.GetFirstFromArray(minion_array)
    if minion_target:
        return minion_target

    return TargetAllyNonEnchanted(distance=distance)


def TargetMinionNonEnchanted(distance=Range.Spellcast.value):
    minion_array = AgentArray.GetMinionArray()
    minion_array = AgentArray.Filter.ByDistance(minion_array, Player.GetXY(), distance)
    minion_array = AgentArray.Filter.ByCondition(minion_array, lambda agent_id: Agent.IsAlive(agent_id))
    minion_array = AgentArray.Filter.ByCondition(minion_array, lambda agent_id: not Agent.IsEnchanted(agent_id))
    minion_array = SortAlliesByLowestHp(minion_array)
    return Utils.GetFirstFromArray(minion_array)


def TargetAllyNonEnchanted(distance=Range.Spellcast.value):
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, False, 0)

    spirit_pet_array = AgentArray.GetSpiritPetArray()
    spirit_pet_array = FilterAllyArray(spirit_pet_array, distance, False, 0)
    spirit_pet_array = AgentArray.Filter.ByCondition(spirit_pet_array, lambda agent_id: not Agent.IsSpawned(agent_id))
    ally_array = AgentArray.Manipulation.Merge(ally_array, spirit_pet_array)

    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not Agent.IsEnchanted(agent_id))
    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetAllyNonWeaponSpelled(distance=Range.Earshot.value):
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, False, 0)

    spirit_pet_array = AgentArray.GetSpiritPetArray()
    spirit_pet_array = FilterAllyArray(spirit_pet_array, distance, False, 0)
    spirit_pet_array = AgentArray.Filter.ByCondition(spirit_pet_array, lambda agent_id: not Agent.IsSpawned(agent_id))
    ally_array = AgentArray.Manipulation.Merge(ally_array, spirit_pet_array)

    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not Agent.IsWeaponSpelled(agent_id))
    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetLowestAllyEnergy(other_ally=False, filter_skill_id=0, less_energy=1.0, distance=Range.Spellcast.value):
    global BLOOD_IS_POWER, BLOOD_RITUAL
    from py4gw.engine.systems.accounts.whiteboard_locks import BLOOD_ENERGY_BUFF_LOCK_KEY
    from py4gw.engine.systems.accounts.whiteboard_locks import filter_unlocked_buff_targets

    from .utils import CheckForEffect
    from .utils import GetEnergyValues
    from .utils import IsValidEnergyValue

    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not CheckForEffect(agent_id, BLOOD_IS_POWER))
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not CheckForEffect(agent_id, BLOOD_RITUAL))
    ally_array = filter_unlocked_buff_targets(ally_array, BLOOD_ENERGY_BUFF_LOCK_KEY)
    
    ally_array = AgentArray.Filter.ByCondition(
        ally_array,
        lambda agent_id: IsValidEnergyValue(GetEnergyValues(agent_id)) and GetEnergyValues(agent_id) <= less_energy,
    )

    # Prioritize the ally with the lowest current energy, breaking ties by distance to the caster so
    # the closest eligible ally wins when energy values match.
    player_xy = Player.GetXY()
    ally_array = sorted(
        ally_array or [],
        key=lambda agent_id: (
            GetEnergyValues(agent_id),
            Utils.Distance(Agent.GetXY(agent_id), player_xy),
            agent_id,
        ),
    )

    ally = Utils.GetFirstFromArray(ally_array)
    return ally


def TargetLowestAllyCaster(other_ally=False, filter_skill_id=0, distance=Range.Spellcast.value):
    from py4gw.engine.systems.game_checks.Checks import Checks
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: Checks.Agents.IsCaster(agent_id))

    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetLowestAllyMartial(other_ally=False, filter_skill_id=0, distance=Range.Spellcast.value):
    from py4gw.engine.systems.game_checks.Checks import Checks

    from .utils import HasIllusionaryWeaponry
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: Checks.Agents.IsMartial(agent_id))
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not HasIllusionaryWeaponry(agent_id))

    spirit_pet_array = AgentArray.GetSpiritPetArray()
    spirit_pet_array = FilterAllyArray(spirit_pet_array, distance, other_ally, filter_skill_id)
    spirit_pet_array = AgentArray.Filter.ByCondition(spirit_pet_array, lambda agent_id: not Agent.IsSpawned(agent_id)) #filter spirits
    ally_array = AgentArray.Manipulation.Merge(ally_array, spirit_pet_array) #added Pets

    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetLowestAllyMelee(other_ally=False, filter_skill_id=0, distance=Range.Spellcast.value):
    from py4gw.engine.systems.game_checks.Checks import Checks

    from .utils import HasIllusionaryWeaponry
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: Checks.Agents.IsMelee(agent_id))
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: not HasIllusionaryWeaponry(agent_id))

    spirit_pet_array = AgentArray.GetSpiritPetArray()
    spirit_pet_array = FilterAllyArray(spirit_pet_array, distance, other_ally, filter_skill_id)
    spirit_pet_array = AgentArray.Filter.ByCondition(spirit_pet_array, lambda agent_id: not Agent.IsSpawned(agent_id)) #filter spirits
    ally_array = AgentArray.Manipulation.Merge(ally_array, spirit_pet_array) #added Pets

    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetLowestAllyRanged(other_ally=False, filter_skill_id=0, distance=Range.Spellcast.value):
    from py4gw.engine.systems.game_checks.Checks import Checks
    ally_array = AgentArray.GetAllyArray()
    ally_array = FilterAllyArray(ally_array, distance, other_ally, filter_skill_id)
    ally_array = AgentArray.Filter.ByCondition(ally_array, lambda agent_id: Checks.Agents.IsRanged(agent_id))

    ally_array = SortAlliesByLowestHp(ally_array)
    return Utils.GetFirstFromArray(ally_array)


def TargetNearestItem():
    return Targeting.TargetNearestItem()


def TargetClusteredEnemy(
    area=4500.0,
    *,
    skill_id: int = 0,
    cluster_radius: float | None = None,
):
    if not skill_id:
        return _filter_blacklisted(
            Targeting.TargetClusteredEnemy(area, cluster_radius=cluster_radius)
        )

    player_x, player_y = Player.GetXY()
    enemy_array = Agents.GetFilteredEnemyArray(player_x, player_y, area)
    enemy_array = AgentArray.Filter.ByCondition(
        enemy_array,
        lambda agent_id: Agent.IsValid(agent_id) and not Agent.IsDead(agent_id),
    )
    if not enemy_array:
        return 0

    aoe_range = GLOBAL_CACHE.Skill.Data.GetAoERange(skill_id) or Range.Nearby.value
    effective_cluster_radius = float(
        cluster_radius if cluster_radius is not None else Range.Earshot.value
    )
    player_pos = (player_x, player_y)

    scored: list[tuple[int, int, float, float, int]] = []
    for agent_id in enemy_array:
        target_x, target_y = Agent.GetXY(agent_id)

        # Use aggro area to define the local blob, then prefer the center-ish
        # target within that blob that also maximizes actual AoE hits.
        blob = Agents.GetFilteredEnemyArray(
            target_x, target_y, effective_cluster_radius
        )
        blob = AgentArray.Filter.ByCondition(
            blob,
            lambda eid: Agent.IsValid(eid) and not Agent.IsDead(eid),
        )
        if not blob:
            continue

        aoe_hits = Agents.GetFilteredEnemyArray(target_x, target_y, aoe_range)
        aoe_hits = AgentArray.Filter.ByCondition(
            aoe_hits,
            lambda eid: Agent.IsValid(eid) and not Agent.IsDead(eid),
        )

        center_x = sum(Agent.GetXY(eid)[0] for eid in blob) / len(blob)
        center_y = sum(Agent.GetXY(eid)[1] for eid in blob) / len(blob)
        center_distance = Utils.Distance((target_x, target_y), (center_x, center_y))
        player_distance = Utils.Distance(player_pos, (target_x, target_y))

        scored.append(
            (len(aoe_hits), len(blob), center_distance, player_distance, agent_id)
        )

    if not scored:
        return 0

    scored.sort(key=lambda item: (-item[0], -item[1], item[2], item[3]))
    return _filter_blacklisted(scored[0][4])

def GetEnemyAttacking(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyAttacking(max_distance, aggressive_only))

def GetEnemyCasting(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyCasting(max_distance, aggressive_only))

def GetEnemyCastingSpell(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyCastingSpell(max_distance, aggressive_only))

def GetEnemyCastingSpellOrChant(max_distance=4500.0, aggressive_only=False):
    return _filter_blacklisted(Targeting.GetEnemyCastingSpellOrChant(max_distance, aggressive_only))

def GetEnemyInjured(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyInjured(max_distance, aggressive_only))

def GetEnemyHealthy(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyHealthy(max_distance, aggressive_only))

def GetEnemyConditioned(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyConditioned(max_distance, aggressive_only))

def GetEnemyBleeding(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyBleeding(max_distance, aggressive_only))

def GetEnemyPoisoned(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyPoisoned(max_distance, aggressive_only))
    
def GetEnemyCrippled(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyCrippled(max_distance, aggressive_only))

def GetEnemyHexed(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyHexed(max_distance, aggressive_only))

def GetEnemyDegenHexed(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyDegenHexed(max_distance, aggressive_only))

def GetEnemyEnchanted(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyEnchanted(max_distance, aggressive_only))

def GetEnemyMoving(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyMoving(max_distance, aggressive_only))

def GetEnemyKnockedDown(max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyKnockedDown(max_distance, aggressive_only))

def GetEnemyWithEffect(effect_skill_id, max_distance=4500.0, aggressive_only = False):
    return _filter_blacklisted(Targeting.GetEnemyWithEffect(effect_skill_id, max_distance, aggressive_only))


def TargetAllyWeaponSpell(
    weapon_spell_skill_id,
    max_distance=Range.Spellcast.value,
    refresh_window_ms=1000,
    allow_overlap_weapon_spell=False,
):
    # Picks the best ally to receive `weapon_spell_skill_id`.
    # Eligible allies have no conflicting weapon spell, or already carry this same
    # weapon spell with <= refresh_window_ms remaining (refresh tier). Scoring
    # prefers allies about to take damage: most enemies within Earshot first,
    # then lowest HP, then closest to the caster.
    if not weapon_spell_skill_id:
        return 0

    ally_array = GetAllAlliesArray(max_distance) or []
    if not ally_array:
        return 0

    def _is_refresh_eligible(agent_id):
        if allow_overlap_weapon_spell:
            return not Checks.Agents.HasEffect(agent_id, weapon_spell_skill_id, exact_weapon_spell=True)
        if not Agent.IsWeaponSpelled(agent_id):
            return True
        if not Checks.Agents.HasEffect(agent_id, weapon_spell_skill_id, exact_weapon_spell=True):
            return False
        remaining_ms = GLOBAL_CACHE.Effects.GetEffectTimeRemaining(agent_id, weapon_spell_skill_id)
        return remaining_ms <= refresh_window_ms

    candidates = [
        agent_id for agent_id in ally_array
        if Agent.IsValid(agent_id)
        and Checks.Agents.IsAlive(agent_id)
        and _is_refresh_eligible(agent_id)
    ]
    if not candidates:
        return 0

    def _enemies_near(agent_id):
        ally_x, ally_y = Agent.GetXY(agent_id)
        nearby = Agents.GetFilteredEnemyArray(ally_x, ally_y, Range.Earshot.value)
        nearby = AgentArray.Filter.ByCondition(
            nearby,
            lambda enemy_id: Agent.IsValid(enemy_id) and not Agent.IsDead(enemy_id),
        )
        return len(nearby)

    player_pos = Player.GetXY()
    scored = [
        (
            -_enemies_near(agent_id),
            Agent.GetHealth(agent_id),
            Utils.Distance(player_pos, Agent.GetXY(agent_id)),
            agent_id,
        )
        for agent_id in candidates
    ]
    scored.sort()
    return scored[0][3]


def TargetMeleeOrMartialClusterEnemy(
    skill_id: int,
    *,
    require_attacking: bool = False,
    max_distance: float = Range.Spellcast.value,
) -> int:
    """Pick the densest-cluster enemy for a melee-group AoE skill.

    Candidate pool is (IsMelee OR IsMartial OR IsAttacking); falls back to
    any enemy when no IsMelee/IsMartial is in range. Ranks by cluster size
    then player-distance. require_attacking=True hard-requires IsAttacking.
    """
    player_x, player_y = Player.GetXY()
    enemy_array = Agents.GetFilteredEnemyArray(player_x, player_y, max_distance)
    enemy_array = AgentArray.Filter.ByCondition(
        enemy_array,
        lambda agent_id: Agent.IsValid(agent_id) and not Agent.IsDead(agent_id),
    )
    if not enemy_array:
        return 0

    aoe_range = GLOBAL_CACHE.Skill.Data.GetAoERange(skill_id) or Range.Nearby.value

    melees_present = any(
        Agent.IsMelee(agent_id) or Agent.IsMartial(agent_id)
        for agent_id in enemy_array
    )

    if melees_present:
        candidates = [
            agent_id for agent_id in enemy_array
            if Agent.IsMelee(agent_id)
            or Agent.IsMartial(agent_id)
            or Agent.IsAttacking(agent_id)
        ]
    else:
        candidates = list(enemy_array)

    if require_attacking:
        candidates = [agent_id for agent_id in candidates if Agent.IsInCombatStance(agent_id)]

    if not candidates:
        return 0

    player_pos = (player_x, player_y)
    scored: list[tuple[int, float, int]] = []
    for agent_id in candidates:
        target_x, target_y = Agent.GetXY(agent_id)
        nearby = Agents.GetFilteredEnemyArray(target_x, target_y, aoe_range)
        nearby = AgentArray.Filter.ByCondition(
            nearby,
            lambda eid: Agent.IsValid(eid) and not Agent.IsDead(eid),
        )
        cluster_score = max(0, len(nearby) - 1)
        distance = Utils.Distance(player_pos, Agent.GetXY(agent_id))
        scored.append((cluster_score, distance, agent_id))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return _filter_blacklisted(scored[0][2])


def TargetCasterClusterEnemy(
    skill_id: int,
    *,
    max_distance: float = Range.Spellcast.value,
) -> int:
    """Pick the densest-caster-cluster enemy for a caster-targeted AoE hex.

    Candidate pool is IsCaster only. Ranks by caster-cluster size DESC
    (adjacent casters within the skill's AoE range), then player-distance
    ASC. Returns 0 if no caster is in range.
    """
    player_x, player_y = Player.GetXY()
    enemy_array = Agents.GetFilteredEnemyArray(player_x, player_y, max_distance)
    enemy_array = AgentArray.Filter.ByCondition(
        enemy_array,
        lambda agent_id: Agent.IsValid(agent_id) and not Agent.IsDead(agent_id),
    )
    if not enemy_array:
        return 0

    casters = [agent_id for agent_id in enemy_array if Agent.IsCaster(agent_id)]
    if not casters:
        return 0

    aoe_range = GLOBAL_CACHE.Skill.Data.GetAoERange(skill_id) or Range.Nearby.value

    player_pos = (player_x, player_y)
    scored: list[tuple[int, float, int]] = []
    for agent_id in casters:
        target_x, target_y = Agent.GetXY(agent_id)
        nearby = Agents.GetFilteredEnemyArray(target_x, target_y, aoe_range)
        nearby = AgentArray.Filter.ByCondition(
            nearby,
            lambda eid: Agent.IsValid(eid) and not Agent.IsDead(eid) and Agent.IsCaster(eid),
        )
        cluster_score = max(0, len(nearby) - 1)
        distance = Utils.Distance(player_pos, Agent.GetXY(agent_id))
        scored.append((cluster_score, distance, agent_id))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return _filter_blacklisted(scored[0][2])


def TargetStrengthOfHonor(distance=Range.Spellcast.value):
    """Prefer unbuffed melee party members, then melee summons.

    The caster's own maintained-buff list carries each buff's target, so a
    summon this caster already enchanted is skipped without relying on the
    summon's incomplete effect table.
    """
    from .utils import CheckForEffect

    strength_of_honor_id = GLOBAL_CACHE.Skill.GetID("Strength_of_Honor")
    player_id = Player.GetAgentID()
    player_xy = Player.GetXY()

    maintained_targets = {
        int(buff.target_agent_id)
        for buff in GLOBAL_CACHE.Effects.GetBuffs(player_id)
        if int(buff.skill_id) == strength_of_honor_id and buff.target_agent_id
    }

    def is_eligible(agent_id: int) -> bool:
        return (
            agent_id not in maintained_targets
            and _is_buffable_ally(agent_id, player_xy, distance)
            and Checks.Agents.IsMelee(agent_id)
        )

    party_candidates = [
        agent_id
        for agent_id in GetAllAlliesArray(distance, ordered=True) or []
        if Routines.Party.IsPartyMember(agent_id)
        and is_eligible(agent_id)
        and not CheckForEffect(agent_id, strength_of_honor_id)
    ]
    if party_candidates:
        return party_candidates[0]

    summon_ids = set(AgentArray.GetAllyArray() or [])
    summon_ids.update(AgentArray.GetSpiritPetArray() or [])
    summon_ids.update(AgentArray.GetMinionArray() or [])
    summon_ids.update(AgentArray.GetNPCMinipetArray() or [])
    summon_candidates = [
        agent_id
        for agent_id in summon_ids
        if not Routines.Party.IsPartyMember(agent_id)
        and (
            Agent.IsPet(agent_id)
            or Agent.IsMinion(agent_id)
            or Agent.GetOwnerID(agent_id) != 0
            or Agent.CanBeViewedInPartyWindow(agent_id)
        )
        and is_eligible(agent_id)
    ]
    if summon_candidates:
        return min(
            summon_candidates,
            key=lambda agent_id: (Utils.Distance(Agent.GetXY(agent_id), player_xy), agent_id),
        )

    return 0


def GetEnemiesNearHeroes(enemy_array: list[int], distance: float = Range.Spellcast.value) -> list[int]:
    """Return living, non-blacklisted enemies within distance of any living hero in the local party."""
    blacklist = EnemyBlacklist()
    found: set[int] = set()
    for hero in GLOBAL_CACHE.Party.GetHeroes():
        hero_id = int(hero.agent_id)
        if hero_id == 0 or not Agent.IsAlive(hero_id):
            continue
        for enemy_id in AgentArray.Filter.ByDistance(enemy_array, Agent.GetXY(hero_id), distance):
            if Agent.IsAlive(enemy_id) and not blacklist.is_blacklisted(enemy_id):
                found.add(int(enemy_id))
    return sorted(found)
