from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.engine.bot_building.build_base.build_mgr import BuildCoroutine
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game_data.game_data_enums import Range

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr

__all__ = ["FireMagic"]


class FireMagic:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build

    #region B
    def Burning_Speed(self) -> BuildCoroutine:
        """Self-cast Burning Speed while a foe stands within "nearby" range.

        Re-cast whenever the caster is not currently burning — independent of
        whether the Burning Speed enchantment itself is still up — so the caster
        is kept on fire for Contagion to spread. Burning is not exposed by the
        agent bitfield, so it is detected via the Burning effect id.
        """
        burning_speed_id: int = Skill.GetID("Burning_Speed")
        burning_id: int = Skill.GetID("Burning")

        if not self.build.IsSkillEquipped(burning_speed_id):
            return False
        if not Routines.Agents.GetNearestEnemy(Range.Nearby.value):
            return False
        if Routines.Checks.Agents.HasEffect(Player.GetAgentID(), burning_id):
            return False

        return (yield from self.build.CastSkillID(
            skill_id=burning_speed_id,
            log=False,
            aftercast_delay=250,
        ))
    #endregion
