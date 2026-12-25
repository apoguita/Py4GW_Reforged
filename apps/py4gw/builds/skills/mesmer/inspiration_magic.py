from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.engine.bot_building.build_base.build_mgr import BuildCoroutine
from py4gw.engine.game.Skill import Skill
from py4gw.engine.systems.accounts.skill_whiteboard import coordinates_whiteboard_skill_target

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
    from py4gw.engine.systems.hero_ai.custom_skills.skill_types import CustomSkill


class InspirationMagic:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build

    def Hex_Eater_Signet(self) -> BuildCoroutine:
        hex_eater_signet_id: int = Skill.GetID("Hex_Eater_Signet")

        if not self.build.IsSkillEquipped(hex_eater_signet_id):
            return False

        hex_eater_signet: CustomSkill = self.build.GetCustomSkill(hex_eater_signet_id)
        target_agent_id = self.build.ResolveAllyTarget(
            hex_eater_signet_id,
            hex_eater_signet,
        )
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            hex_eater_signet_id,
            target_agent_id,
            log=False,
            aftercast_delay=250,
        ))

    @coordinates_whiteboard_skill_target(Skill.GetID("Leech_Signet"))
    def Leech_Signet(self) -> BuildCoroutine:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game_data.game_data_enums import Range

        leech_signet_id: int = Skill.GetID("Leech_Signet")
        if not self.build.IsSkillEquipped(leech_signet_id):
            return False

        # Leech Signet interrupts spells, not chants. Reuse the shared
        # spell-only targeting routine and the interrupt whiteboard.
        target_agent_id: int = Routines.Targeting.GetEnemyCastingSpell(
            Range.Spellcast.value
        )
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=leech_signet_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))

    def Drain_Enchantment(
        self,
        *,
        energy_threshold_pct: float = 0.80,
        energy_threshold_abs: float | None = None,
    ) -> BuildCoroutine:
        from py4gw.engine.basics.Utils import Utils
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game.AgentArray import AgentArray
        from py4gw.engine.game.Player import Player
        from py4gw.engine.game_data.game_data_enums import Range

        drain_enchantment_id: int = Skill.GetID("Drain_Enchantment")

        if not self.build.IsSkillEquipped(drain_enchantment_id):
            return False

        # Drain Enchantment refunds energy and health on a successful strip,
        # so gate on the player's current energy the same way Power_Drain
        # does. Absolute threshold (when set) wins over the percentage.
        player_id = Player.GetAgentID()
        if energy_threshold_abs is not None:
            current_energy_abs = Agent.GetEnergy(player_id) * Agent.GetMaxEnergy(player_id)
            if current_energy_abs > energy_threshold_abs:
                return False
        elif Agent.GetEnergy(player_id) > energy_threshold_pct:
            return False

        player_pos = Player.GetXY()
        enemy_array = Routines.Agents.GetFilteredEnemyArray(
            player_pos[0], player_pos[1], Range.Spellcast.value
        )
        enchanted_enemies = AgentArray.Filter.ByCondition(
            enemy_array,
            lambda agent_id: (
                Agent.IsValid(agent_id)
                and not Agent.IsDead(agent_id)
                and Agent.IsEnchanted(agent_id)
            ),
        )
        if not enchanted_enemies:
            return False

        # Rank lowest-HP enchanted enemy first, break ties by proximity so a
        # close, low-HP strip wins over a far one with the same HP.
        target_agent_id = min(
            enchanted_enemies,
            key=lambda agent_id: (
                Agent.GetHealth(agent_id),
                Utils.Distance(player_pos, Agent.GetXY(agent_id)),
            ),
        )

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=drain_enchantment_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))

    @coordinates_whiteboard_skill_target(Skill.GetID("Power_Spike"))
    def Power_Spike(self) -> BuildCoroutine:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game_data.game_data_enums import Range

        power_spike_id: int = Skill.GetID("Power_Spike")

        if not self.build.IsSkillEquipped(power_spike_id):
            return False

        target_agent_id: int = Routines.Targeting.GetEnemyCastingSpellOrChant(Range.Spellcast.value)
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=power_spike_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))

    @coordinates_whiteboard_skill_target(Skill.GetID("Power_Drain"))
    def Power_Drain(
        self,
        *,
        energy_threshold_pct: float = 0.70,
        energy_threshold_abs: float | None = None,
    ) -> BuildCoroutine:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game.Player import Player
        from py4gw.engine.game_data.game_data_enums import Range

        power_drain_id: int = Skill.GetID("Power_Drain")

        if not self.build.IsSkillEquipped(power_drain_id):
            return False

        # Power Drain exists to refill energy. Skip when the player does not
        # need it. Absolute threshold (when set) wins over the percentage
        # threshold so critical-tier call sites can express a flat floor.
        player_id = Player.GetAgentID()
        if energy_threshold_abs is not None:
            current_energy_abs = Agent.GetEnergy(player_id) * Agent.GetMaxEnergy(player_id)
            if current_energy_abs > energy_threshold_abs:
                return False
        elif Agent.GetEnergy(player_id) > energy_threshold_pct:
            return False

        target_agent_id: int = Routines.Targeting.GetEnemyCastingSpellOrChant(Range.Spellcast.value)
        if not target_agent_id:
            return False

        return (yield from self.build.CastSkillIDAndRestoreTarget(
            skill_id=power_drain_id,
            target_agent_id=target_agent_id,
            log=False,
            aftercast_delay=250,
        ))
