"""Farm the Wingstorm. From The Eternal Grove into Drazach Thicket."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-8809.31, -15449.91),
    (-7470.48, -12735.28),
    (-6612.19, -11486.74),
    (-5383.67, -10481.91),
    (-5094.75, -8604.45),
    (-6231.31, -9035.03),
    (-7788.61, -9345.19),
]

farm = MultiboxFarm(
    "Wingstorm Farm",
    outpost=222,
    legs=[
        Leg(exit=[(-6268.25, 14450.51)], map_id=195, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Wingstorm.png",
)
main = farm.main
