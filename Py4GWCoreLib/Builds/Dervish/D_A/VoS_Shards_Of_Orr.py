"""Combat Automator build for Shards of Orr, with contact-based defenses."""

from __future__ import annotations

from collections.abc import Generator

from Py4GWCoreLib import Agent
from Py4GWCoreLib import BuildMgr
from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib import Player
from Py4GWCoreLib import Profession
from Py4GWCoreLib import Range
from Py4GWCoreLib import Routines
from Py4GWCoreLib import Weapon

# Fixed game skill IDs, independent of the order of the player's bar.
SHADOW_REFUGE = 814
SHROUD_OF_DISTRESS = 1031
UNSEEN_FURY = 1041
VOW_OF_STRENGTH = 1759
SAND_SHARDS = 1510
MIRAGE_CLOAK = 1500
VEIL_OF_THORNS = 1757
IAU = 2356
ZEALOUS_SWEEP = 2071

REFUGE_TEMPLATE = "Ogek8Vp5KzikLTE03m5F3V3GN5FI"
SHROUD_TEMPLATE = "Ogek8Vp5Kzi0BUE03m5F3V3GN5FI"

REQUIRED_SKILLS = (
    UNSEEN_FURY,
    VOW_OF_STRENGTH,
    SAND_SHARDS,
    MIRAGE_CLOAK,
    VEIL_OF_THORNS,
    IAU,
    ZEALOUS_SWEEP,
)
UTILITIES = (SHADOW_REFUGE, SHROUD_OF_DISTRESS)


class VoS_Shards_Of_Orr(BuildMgr):
    """Owns the whole bar, leaving navigation and loot to the existing BT."""

    def __init__(self, match_only: bool = False) -> None:
        super().__init__(
            name="VoS Shards of Orr (D/A)",
            required_primary=Profession.Dervish,
            required_secondary=Profession.Assassin,
            template_code=REFUGE_TEMPLATE,
            required_skills=list(REQUIRED_SKILLS),
            optional_skills=list(UTILITIES),
        )
        if match_only:
            return

        # No generic skill fallback: it would defeat our timing gates.
        self.SetOOCFn(self._ooc)
        self.SetCombatFn(self._combat)

    def ScoreMatch(
        self,
        current_primary: Profession | None = None,
        current_secondary: Profession | None = None,
        current_skills: list[int] | None = None,
    ) -> int:
        skills = self._get_current_skills() if current_skills is None else current_skills
        # Match either of the two complete bars, never the Death's Charge variant.
        if len(skills) != 8 or len(set(skills) & set(UTILITIES)) != 1:
            return -1
        return super().ScoreMatch(current_primary, current_secondary, skills)

    def _ooc(self) -> Generator[None, None, None]:
        self.ResetAutoAttack()
        player_id = Player.GetAgentID()
        if not self._can_fight(player_id) or self._is_local_cast_pending():
            return
        # Prepare offensive enchantments and the instant IAU at their own ranges.
        yield from self._prebuff(player_id)

    @staticmethod
    def _has_effect(player_id: int, skill_id: int) -> bool:
        return bool(GLOBAL_CACHE.Effects.HasEffect(player_id, skill_id))

    @staticmethod
    def _can_fight(player_id: int) -> bool:
        return (
            Agent.IsAlive(player_id)
            and not Agent.IsHoldingItem(player_id)
            and not Agent.IsCasting(player_id)
            and Agent.GetWeaponType(player_id)[0] == Weapon.Scythe.value
        )

    def _enemies(self, radius: float) -> list[int]:
        px, py = Player.GetXY()
        enemies = Routines.Agents.GetFilteredEnemyArray(px, py, radius)
        return [
            enemy for enemy in (enemies or [])
            if self._is_valid_enemy_target_candidate(enemy)
            and Agent.GetAllegiance(enemy)[1] == "Enemy"
        ]

    def _energy_available(self, player_id: int, skill_id: int, reserve: float) -> bool:
        energy = Agent.GetEnergy(player_id) * Agent.GetMaxEnergy(player_id)
        cost = float(Routines.Checks.Skills.GetEnergyCostWithEffects(skill_id, player_id))
        return energy >= cost + reserve

    def _prebuff_allowed(self, player_id: int, skill_id: int) -> bool:
        if skill_id not in (IAU, VOW_OF_STRENGTH, SAND_SHARDS):
            return False
        if self._has_effect(player_id, skill_id):
            return False
        if skill_id == IAU:
            return bool(self._enemies(Range.Nearby.value))
        enemies = self._enemies(Range.Area.value)
        if skill_id == VOW_OF_STRENGTH:
            return bool(enemies)

        # Sand Shards costs energy for its splash damage: require a real pack,
        # rather than two unrelated targets on opposite sides of the player.
        positions = [Agent.GetXY(enemy) for enemy in enemies]
        cluster_radius_squared = Range.Adjacent.value ** 2
        return any(
            (x - other_x) ** 2 + (y - other_y) ** 2 <= cluster_radius_squared
            for index, (x, y) in enumerate(positions)
            for other_x, other_y in positions[index + 1:]
        )

    def _prebuff(self, player_id: int) -> Generator[None, None, bool]:
        for skill_id in (IAU, VOW_OF_STRENGTH, SAND_SHARDS):
            if self._prebuff_allowed(player_id, skill_id):
                urgent_iau = skill_id == IAU and (
                    Agent.IsCrippled(player_id) or Agent.GetHealth(player_id) <= 0.50
                )
                if (yield from self._cast(
                    skill_id,
                    player_id,
                    reserve=0.0 if urgent_iau else 5.0,
                    prebuff=True,
                )):
                    return True
        return False

    def _cast(
        self,
        skill_id: int,
        player_id: int,
        *,
        reserve: float = 0.0,
        target_id: int = 0,
        prebuff: bool = False,
    ) -> Generator[None, None, bool]:
        def still_allowed() -> bool:
            phase_allowed = (
                self._prebuff_allowed(player_id, skill_id)
                if prebuff
                else self.IsInAggro()
            )
            return (
                phase_allowed
                and self._can_fight(player_id)
                and self._energy_available(player_id, skill_id, reserve)
            )

        if not still_allowed():
            return False

        # These are command-throttle delays, not simulated game cast times.
        # BuildMgr and the native client still enforce readiness and casting.
        # Match the existing Grenth Farmer's fast enchantment cadence, leaving
        # extra space for the weapon attack to start before issuing another command.
        delay = 250
        if skill_id in (IAU, UNSEEN_FURY):
            delay = 150
        elif skill_id == ZEALOUS_SWEEP:
            delay = 500

        return bool((yield from self.CastSkillID(
            skill_id,
            extra_condition=still_allowed,
            aftercast_delay=delay,
            target_agent_id=target_id,
        )))

    def _combat(self) -> Generator[None, None, None]:
        player_id = Player.GetAgentID()
        if not self.IsInAggro() or not self._can_fight(player_id):
            return
        if self._is_local_cast_pending():
            return

        nearby = self._enemies(Range.Nearby.value)
        adjacent = self._enemies(Range.Adjacent.value)
        hp = Agent.GetHealth(player_id)
        energy_fraction = Agent.GetEnergy(player_id)
        reserve = 5.0

        has_iau = self._has_effect(player_id, IAU)
        # Exception to the contact rule: a combat snare prevents reaching it.
        if Agent.IsCrippled(player_id) and not has_iau and nearby:
            if (yield from self._cast(IAU, player_id)):
                return

        if not adjacent:
            # Aggro can start before melee contact. Finish offensive preparation
            # here too. IAU may fire at Nearby; contact enchantments must wait.
            if (yield from self._prebuff(player_id)):
                return
            # Engage through BuildMgr's normal melee targeting, never a teleport.
            if (yield from self.AutoAttack("EnemyClustered")):
                self.SetTickSuccess()
            return

        current = Player.GetTargetID()
        px, py = Player.GetXY()
        def distance_squared(agent_id: int) -> float:
            x, y = Agent.GetXY(agent_id)
            return (x - px) ** 2 + (y - py) ** 2

        target = current if current in adjacent else min(adjacent, key=distance_squared)
        count = len(adjacent)
        casters = any(Agent.IsCaster(enemy) for enemy in nearby)
        martial_threat = any(not Agent.IsCaster(enemy) for enemy in nearby)

        utility = SHADOW_REFUGE if self.IsSkillEquipped(SHADOW_REFUGE) else SHROUD_OF_DISTRESS
        utility_threshold = 0.70 if utility == SHADOW_REFUGE else 0.60
        utility_needed = hp <= utility_threshold and not self._has_effect(player_id, utility)

        def missing(skill_id: int) -> bool:
            return not self._has_effect(player_id, skill_id)

        # Emergency protection before offensive enchantments.
        if utility_needed and hp <= 0.45:
            if (yield from self._cast(utility, player_id)):
                return

        if missing(UNSEEN_FURY):
            if (yield from self._cast(UNSEEN_FURY, player_id, reserve=0.0 if hp <= 0.55 else reserve)):
                return

        if not has_iau:
            if (yield from self._cast(IAU, player_id, reserve=0.0 if hp <= 0.50 else reserve)):
                return

        if missing(VEIL_OF_THORNS) and casters and hp <= 0.55:
            if (yield from self._cast(VEIL_OF_THORNS, player_id)):
                return

        # Mirage is expensive; spend the reserve only in a physical emergency.
        if missing(MIRAGE_CLOAK) and hp <= 0.50 and martial_threat:
            if (yield from self._cast(MIRAGE_CLOAK, player_id)):
                return

        # With multiple targets, Sweep is more likely to pay its own energy cost.
        if count >= 2 and energy_fraction <= 0.65:
            if (yield from self._cast(ZEALOUS_SWEEP, player_id, target_id=target)):
                return

        if utility_needed:
            if (yield from self._cast(utility, player_id, reserve=0.0 if hp <= 0.55 else reserve)):
                return

        if missing(VOW_OF_STRENGTH):
            if (yield from self._cast(VOW_OF_STRENGTH, player_id, reserve=reserve)):
                return

        # Do not consume charges by refreshing an existing Sand Shards.
        if count >= 2 and missing(SAND_SHARDS):
            if (yield from self._cast(SAND_SHARDS, player_id, reserve=reserve)):
                return

        # Save Mirage for multiple nearby targets (enchantment-loss splash)
        # or when block is useful. VoS/Sand and energy recovery take priority.
        if missing(MIRAGE_CLOAK) and (
            len(nearby) >= 2 or (hp <= 0.65 and martial_threat)
        ):
            if (yield from self._cast(MIRAGE_CLOAK, player_id, reserve=reserve)):
                return

        if missing(VEIL_OF_THORNS) and (casters or len(nearby) >= 3):
            if (yield from self._cast(VEIL_OF_THORNS, player_id, reserve=reserve)):
                return

        # Single-target Sweep is a damage skill, not an energy-positive action.
        if count >= 2 or energy_fraction >= 0.75:
            if (yield from self._cast(ZEALOUS_SWEEP, player_id, target_id=target)):
                return

        if (yield from self.AutoAttack("EnemyClustered")):
            self.SetTickSuccess()
