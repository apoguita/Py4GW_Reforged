from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.ranger.beast_mastery import BeastMastery as BeastMasteryClass
from py4gw.builds.skills.ranger.expertise import Expertise as ExpertiseClass
from py4gw.builds.skills.ranger.marksmanship import Marksmanship as MarksmanshipClass
from py4gw.builds.skills.ranger.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.ranger.wilderness_survival import WildernessSurvival as WildernessSurvivalClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class RangerSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.BeastMastery: BeastMasteryClass = BeastMasteryClass(build)
        self.Expertise: ExpertiseClass = ExpertiseClass(build)
        self.WildernessSurvival: WildernessSurvivalClass = WildernessSurvivalClass(build)
        self.Marksmanship: MarksmanshipClass = MarksmanshipClass(build)

