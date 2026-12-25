from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.paragon.command import Command as CommandClass
from py4gw.builds.skills.paragon.leadership import Leadership as LeadershipClass
from py4gw.builds.skills.paragon.motivation import Motivation as MotivationClass
from py4gw.builds.skills.paragon.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.paragon.spear_mastery import SpearMastery as SpearMasteryClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class ParagonSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.SpearMastery: SpearMasteryClass = SpearMasteryClass(build)
        self.Command: CommandClass = CommandClass(build)
        self.Motivation: MotivationClass = MotivationClass(build)
        self.Leadership: LeadershipClass = LeadershipClass(build)

