"""Farm the Eye of Argon."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-6988, 8797),
    (-5883, 9168),
    (-4752, 8737),
    (-4599, 5727),
    (-8331, -1268),
]

farm = MultiboxFarm(
    "Eye of Argon shield Farm",
    outpost=387,
    legs=[
        Leg(exit=[(-419, 4024)], map_id=436, path=[]),
        Leg(exit=[(5316, 7722)], map_id=369, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Eye_of_Argon.png",
)
main = farm.main
