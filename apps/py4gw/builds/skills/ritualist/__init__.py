from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.ritualist.channeling_magic import ChannelingMagic as ChannelingMagicClass
from py4gw.builds.skills.ritualist.communing import Communing as CommuningClass
from py4gw.builds.skills.ritualist.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.ritualist.restoration_magic import RestorationMagic as RestorationMagicClass
from py4gw.builds.skills.ritualist.spawning_power import SpawningPower as SpawningPowerClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class RitualistSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.Communing: CommuningClass = CommuningClass(build)
        self.RestorationMagic: RestorationMagicClass = RestorationMagicClass(build)
        self.ChannelingMagic: ChannelingMagicClass = ChannelingMagicClass(build)
        self.SpawningPower: SpawningPowerClass = SpawningPowerClass(build)

