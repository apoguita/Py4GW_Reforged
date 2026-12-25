"""Farm the Mindsquall. From Rata Sum into Magus Stones."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (10933.76, 11521.52),
    (7221.61, 10923.58),
    (5173.3, 10854.7),
    (3845.28, 13876.48),
    (-1146.77, 12302.44),
    (-4257.07, 12403.8),
    (-6287.15, 13025.13),
    (-8988.33, 12881.63),
]

farm = MultiboxFarm(
    "The Mindsquall Farm",
    outpost=640,
    legs=[
        Leg(exit=[(16429.57, 13491.29)], map_id=569, path=ROUTE, blessing=(14810.47, 13164.24)),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/The Mindsquall.png",
)
main = farm.main
