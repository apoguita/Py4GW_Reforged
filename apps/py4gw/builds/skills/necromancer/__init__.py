from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.necromancer.blood_magic import BloodMagic as BloodMagicClass
from py4gw.builds.skills.necromancer.curses import Curses as CursesClass
from py4gw.builds.skills.necromancer.death_magic import DeathMagic as DeathMagicClass
from py4gw.builds.skills.necromancer.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.necromancer.soul_reaping import SoulReaping as SoulReapingClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class NecromancerSkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.BloodMagic: BloodMagicClass = BloodMagicClass(build)
        self.DeathMagic: DeathMagicClass = DeathMagicClass(build)
        self.SoulReaping: SoulReapingClass = SoulReapingClass(build)
        self.Curses: CursesClass = CursesClass(build)

