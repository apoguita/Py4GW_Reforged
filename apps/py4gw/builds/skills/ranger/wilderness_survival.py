from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr

class WildernessSurvival:
    def __init__(self, build: BuildMgr) -> None:
        self.build: BuildMgr = build

