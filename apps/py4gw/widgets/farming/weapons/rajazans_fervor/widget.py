"""Farm the Rajazan's Fervor."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (3573, 1788),
    (4670, 2949),
    (4731, 4260),
    (3939, 5265),
    (3116, 5570),
    (1409, 5723),
    (861, 2827),
    (2324, 725),
    (3878, 176),
    (5310, 450),
    (6926, 1304),
    (8602, 4138),
    (7779, 5905),
    (5006, 8008),
    (526, 8222),
    (-1485, 7155),
    (-3618, 6180),
    (-6605, 5235),
    (-8708, 3955),
    (-9104, 2126),
]

farm = MultiboxFarm(
    "Rajazan's Fervor",
    outpost=277,
    legs=[
        Leg(exit=[(3200, 2499)], map_id=227, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Rajazan's Fervor.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
