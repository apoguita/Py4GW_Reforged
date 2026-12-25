from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.monk.divine_favor import DivineFavor as DivineFavorClass
from py4gw.builds.skills.monk.healing_prayers import HealingPrayers as HealingPrayersClass
from py4gw.builds.skills.monk.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.monk.protection_prayers import ProtectionPrayers as ProtectionPrayersClass
from py4gw.builds.skills.monk.smiting_prayers import SmitingPrayers as SmitingPrayersClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class MonkSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.HealingPrayers: HealingPrayersClass = HealingPrayersClass(build)
        self.SmitingPrayers: SmitingPrayersClass = SmitingPrayersClass(build)
        self.ProtectionPrayers: ProtectionPrayersClass = ProtectionPrayersClass(build)
        self.DivineFavor: DivineFavorClass = DivineFavorClass(build)

