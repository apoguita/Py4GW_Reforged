from __future__ import annotations

from typing import TYPE_CHECKING

from py4gw.builds.skills.any_profession.no_attribute import NoAttribute as NoAttributeClass
from py4gw.builds.skills.any_profession.pve import PvE as PvEClass

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class AnySkills:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build
        self.NoAttribute: NoAttributeClass = NoAttributeClass(build)
        self.PvE: PvEClass = PvEClass(build)

