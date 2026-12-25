from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.mesmer.domination_magic import DominationMagic as DominationMagicClass
from py4gw.builds.skills.mesmer.fast_casting import FastCasting as FastCastingClass
from py4gw.builds.skills.mesmer.illusion_magic import IllusionMagic as IllusionMagicClass
from py4gw.builds.skills.mesmer.inspiration_magic import InspirationMagic as InspirationMagicClass
from py4gw.builds.skills.mesmer.no_attribute import NoAttribute as NoAttributeClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class MesmerSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.FastCasting: FastCastingClass = FastCastingClass(build)
        self.IllusionMagic: IllusionMagicClass = IllusionMagicClass(build)
        self.DominationMagic: DominationMagicClass = DominationMagicClass(build)
        self.InspirationMagic: InspirationMagicClass = InspirationMagicClass(build)

