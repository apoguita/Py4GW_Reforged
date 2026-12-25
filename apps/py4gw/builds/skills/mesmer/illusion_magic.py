from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.engine.bot_building.build_base.build_mgr import BuildCoroutine
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Skill import Skill
from py4gw.engine.systems.hero_ai.targeting import TargetCasterClusterEnemy
from py4gw.engine.systems.hero_ai.targeting import TargetMeleeOrMartialClusterEnemy

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr

__all__ = ["IllusionMagic"]


class IllusionMagic:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build

    #region A
    def Arcane_Conundrum(self) -> BuildCoroutine:
        arcane_conundrum_id: int = Skill.GetID("Arcane_Conundrum")

        if not self.build.IsSkillEquipped(arcane_conundrum_id):
            return False

        target_agent_id = TargetCasterClusterEnemy(arcane_conundrum_id)
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=arcane_conundrum_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))
    #endregion

    #region I
    def Ineptitude(self) -> BuildCoroutine:
        ineptitude_id: int = Skill.GetID("Ineptitude")
        if not self.build.IsSkillEquipped(ineptitude_id):
            return False

        target_agent_id = TargetMeleeOrMartialClusterEnemy(ineptitude_id)
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=ineptitude_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))
    #endregion

    #region S
    def Signet_of_Clumsiness(self) -> BuildCoroutine:
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game_data.game_data_enums import Range

        signet_of_clumsiness_id: int = Skill.GetID("Signet_of_Clumsiness")
        if not self.build.IsSkillEquipped(signet_of_clumsiness_id):
            return False

        target_agent_id = Routines.Targeting.PickClusteredTarget(
            cluster_radius=Range.Adjacent.value,
            preferred_condition=lambda agent_id: Agent.IsAttacking(agent_id),
            filter_radius=Range.Spellcast.value,
        )
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=signet_of_clumsiness_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))
    #endregion

    #region W
    def Wandering_Eye(self) -> BuildCoroutine:
        wandering_eye_id: int = Skill.GetID("Wandering_Eye")
        if not self.build.IsSkillEquipped(wandering_eye_id):
            return False

        target_agent_id = TargetMeleeOrMartialClusterEnemy(wandering_eye_id)
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=wandering_eye_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))
    #endregion
