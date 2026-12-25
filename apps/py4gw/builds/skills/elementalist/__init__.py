from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.elementalist.air_magic import AirMagic as AirMagicClass
from py4gw.builds.skills.elementalist.earth_magic import EarthMagic as EarthMagicClass
from py4gw.builds.skills.elementalist.energy_storage import EnergyStorage as EnergyStorageClass
from py4gw.builds.skills.elementalist.fire_magic import FireMagic as FireMagicClass
from py4gw.builds.skills.elementalist.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.elementalist.water_magic import WaterMagic as WaterMagicClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class ElementalistSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.AirMagic: AirMagicClass = AirMagicClass(build)
        self.EarthMagic: EarthMagicClass = EarthMagicClass(build)
        self.FireMagic: FireMagicClass = FireMagicClass(build)
        self.WaterMagic: WaterMagicClass = WaterMagicClass(build)
        self.EnergyStorage: EnergyStorageClass = EnergyStorageClass(build)

