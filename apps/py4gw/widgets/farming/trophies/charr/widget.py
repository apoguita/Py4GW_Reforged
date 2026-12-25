"""Farm Charr in the Northlands, before the Searing."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-12603, -2389),
    (-13137, -4024),
    (-14936, -5728),
    (-13889, -6633),
    (-12212, -8044),
    (-10209, -5856),
    (-9734, -4228),
    (-5599, -4529),
    (-3721, -6626),
    (-1223, -3256),
    (229, -4576),
    (793, -4253),
    (2871, -4145),
    (2533, -2395),
    (1667, -3082),
    (85, -3258),
]


def use_imp_stone() -> Generator[Any, Any, None]:
    item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(ModelID.Igneous_Summoning_Stone.value)
    if item_id:
        GLOBAL_CACHE.Inventory.UseItem(item_id)
        yield from Routines.Yield.wait(1000)


farm = MultiboxFarm(
    "Chaar farm 4man",
    outpost=779,
    legs=[Leg(exit=[(-13542, 961)], map_id=147, path=ROUTE, on_arrival=use_imp_stone)],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Presearing Charr Farmer.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
