"""Farm the Ice Breaker."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-21836.37, 15600.12),
    (-22630.61, 13523.55),
    (-20800.78, 13247.58),
    (-18927.65, 14829.27),
    (-18313.14, 12205.53),
    (-16212.95, 10640.76),
    (-14645.55, 10270.77),
    (-12738.45, 9654.81),
    (-13882.84, 14651.44),
    (-11230.53, 16500.39),
    (-9226.18, 14034.68),
    (-6594.39, 15729.2),
    (-4177.07, 15850.13),
    (-2378.74, 15625.52),
    (1615.12, 14791.13),
    (2790.79, 14775.57),
    (3902.81, 14059.6),
    (5074.49, 14427.69),
    (7194.55, 14765.6),
    (9113.74, 14959.46),
    (10939.6, 14962.41),
    (12161.31, 14508.19),
]

farm = MultiboxFarm(
    "Ice Breaker Farm",
    outpost=155,
    legs=[
        Leg(exit=[(7589, -45014)], map_id=26, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/The Ice Breaker.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
