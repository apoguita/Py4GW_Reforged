from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.warrior.axe_mastery import AxeMastery as AxeMasteryClass
from py4gw.builds.skills.warrior.hammer_mastery import HammerMastery as HammerMasteryClass
from py4gw.builds.skills.warrior.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.warrior.strength import Strength as StrengthClass
from py4gw.builds.skills.warrior.swordsmanship import Swordsmanship as SwordsmanshipClass
from py4gw.builds.skills.warrior.tactics import Tactics as TacticsClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class WarriorSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.Strength: StrengthClass = StrengthClass(build)
        self.AxeMastery: AxeMasteryClass = AxeMasteryClass(build)
        self.HammerMastery: HammerMasteryClass = HammerMasteryClass(build)
        self.Swordsmanship: SwordsmanshipClass = SwordsmanshipClass(build)
        self.Tactics: TacticsClass = TacticsClass(build)

