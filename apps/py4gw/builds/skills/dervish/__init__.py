from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.dervish.earth_prayers import EarthPrayers as EarthPrayersClass
from py4gw.builds.skills.dervish.mysticism import Mysticism as MysticismClass
from py4gw.builds.skills.dervish.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.dervish.scythe_mastery import ScytheMastery as ScytheMasteryClass
from py4gw.builds.skills.dervish.wind_prayers import WindPrayers as WindPrayersClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class DervishSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.ScytheMastery: ScytheMasteryClass = ScytheMasteryClass(build)
        self.WindPrayers: WindPrayersClass = WindPrayersClass(build)
        self.EarthPrayers: EarthPrayersClass = EarthPrayersClass(build)
        self.Mysticism: MysticismClass = MysticismClass(build)

