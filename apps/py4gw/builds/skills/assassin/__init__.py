from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.assassin.critical_strikes import CriticalStrikes as CriticalStrikesClass
from py4gw.builds.skills.assassin.dagger_mastery import DaggerMastery as DaggerMasteryClass
from py4gw.builds.skills.assassin.deadly_arts import DeadlyArts as DeadlyArtsClass
from py4gw.builds.skills.assassin.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.assassin.shadow_arts import ShadowArts as ShadowArtsClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class AssassinSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.DaggerMastery: DaggerMasteryClass = DaggerMasteryClass(build)
        self.DeadlyArts: DeadlyArtsClass = DeadlyArtsClass(build)
        self.ShadowArts: ShadowArtsClass = ShadowArtsClass(build)
        self.CriticalStrikes: CriticalStrikesClass = CriticalStrikesClass(build)

