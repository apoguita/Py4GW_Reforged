from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.engine.bot_building.build_base.build_mgr import BuildCoroutine
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.hero_ai.hex_removal.hex_removal_priority import HexRemovalPriority
from py4gw.engine.systems.hero_ai.hex_removal.hex_removal_priority import cast_hex_removal_and_track
from py4gw.engine.systems.hero_ai.hex_removal.hex_removal_priority import get_hexed_ally_for_removal

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
    from py4gw.engine.systems.hero_ai.custom_skills.skill_types import CustomSkill

__all__ = ["NoAttribute"]

class NoAttribute:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build


    #region R
    def Remove_Hex(self, min_priority: int = HexRemovalPriority.LOW) -> BuildCoroutine:
        remove_hex_id: int = Skill.GetID("Remove_Hex")

        if not self.build.IsSkillEquipped(remove_hex_id):
            return False

        target_agent_id = get_hexed_ally_for_removal(
            Range.Spellcast.value,
            reserve=True,
            skill_id=remove_hex_id,
            min_priority=min_priority,
        )
        if not target_agent_id:
            return False

        return (yield from cast_hex_removal_and_track(
            self.build,
            skill_id=remove_hex_id,
            target_agent_id=target_agent_id,
            aftercast_delay=250,
        ))
    #endregion

    #region S
    def Seed_of_Life(self) -> BuildCoroutine:
        seed_of_life_id: int = Skill.GetID("Seed_of_Life")
        seed_of_life: CustomSkill = self.build.GetCustomSkill(seed_of_life_id)
        health_threshold: float = max(0.0, min(1.0, float(seed_of_life.Conditions.LessLife or 0.80)))

        def _is_valid_seed_target(agent_id: int) -> bool:
            return (
                Agent.IsAlive(agent_id)
                and agent_id != Player.GetAgentID()
                and Agent.GetHealth(agent_id) <= health_threshold
            )

        def _resolve_seed_of_life_target() -> int:
            # Unlike ResolvePreferredPartySpikeAllyTarget, this evaluates all
            # candidates BEFORE ranking. A low-HP ally without a recent spike
            # must not hide a different ally who is actually taking damage.
            return self.build.ResolveRankedPartyAllyTarget(
                seed_of_life_id,
                seed_of_life,
                validator=lambda agent_id: (
                    _is_valid_seed_target(agent_id)
                    and self.build.GetPartyHealthDelta(agent_id) >= 0.08
                    and not Routines.Checks.Effects.HasBuff(agent_id, seed_of_life_id)
                ),
                rank_key=lambda agent_id: (
                    0 if Routines.Checks.Agents.IsMelee(agent_id)
                    else 1 if Routines.Checks.Agents.IsMartial(agent_id)
                    else 2,
                    -self.build.GetPartyHealthDelta(agent_id),
                    Agent.GetHealth(agent_id),
                ),
                sample_interval_ms=150,
                window_ms=1000,
            )

        if not self.build.IsSkillEquipped(seed_of_life_id):
            return False

        target_agent_id = _resolve_seed_of_life_target()
        return (yield from self.build.CastSkillIDAndRestoreTarget(
            seed_of_life_id,
            target_agent_id,
        ))
