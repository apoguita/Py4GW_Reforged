from py4gw.builds.any_profession.hero_ai import HeroAI_Build
from py4gw.builds.skills.skills_template import SkillsTemplate
from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game_data.game_data_enums import Profession
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

Cyclone_Axe_ID = Skill.GetID("Cyclone_Axe")
Whirlwind_Attack_ID = Skill.GetID("Whirlwind_Attack")
Executioners_Strike_ID = Skill.GetID("Executioners_Strike")
Seven_Weapon_Stance_ID = Skill.GetID("Seven_Weapon_Stance")
Endure_Pain_ID = Skill.GetID("Endure_Pain")
Antidote_Signet_ID = Skill.GetID("Antidote_Signet")
Blind_ID = Skill.GetID("Blind")

class Seven_Weapon_Stance_Axe(BuildMgr):
    def __init__(self, match_only: bool = False):
        super().__init__(
            name="Seven Weapon Stance Axe",
            required_primary=Profession.Warrior,
            template_code="OQITEZJZVSpYHEqQsGAAAAAAAAA",
            required_skills=[
                Cyclone_Axe_ID,
                Whirlwind_Attack_ID,
                Seven_Weapon_Stance_ID,
            ],
            optional_skills=[
                Executioners_Strike_ID,
                Endure_Pain_ID,
                Antidote_Signet_ID,
            ],
        )
        if match_only:
            return

        self.SetFallback("HeroAI", HeroAI_Build(standalone_fallback=True))
        self.SetSkillCastingFn(self._run_local_skill_logic)
        self.skills: SkillsTemplate = SkillsTemplate(self)

    def _run_local_skill_logic(self):
        if not self.IsInAggro():
            return False

        if not Routines.Checks.Skills.CanCast():
            return False

        if (yield from self.skills.Warrior.Strength.Seven_Weapon_Stance()):
            return True

        if self.IsSkillEquipped(Antidote_Signet_ID) and (
            yield from self.CastSkillID(
                Antidote_Signet_ID,
                extra_condition=lambda: GLOBAL_CACHE.Effects.HasEffect(Player.GetAgentID(), Blind_ID),
                aftercast_delay=100,
            )
        ):
            return True

        if self.IsSkillEquipped(Endure_Pain_ID) and (yield from self.skills.Warrior.Strength.Endure_Pain()):
            return True

        if (yield from self.skills.Warrior.AxeMastery.Executioners_Strike()):
            return True

        if (yield from self.skills.Warrior.AxeMastery.Cyclone_Axe()):
            return True

        if (yield from self.skills.Warrior.NoAttribute.Whirlwind_Attack()):
            return True

        return False
