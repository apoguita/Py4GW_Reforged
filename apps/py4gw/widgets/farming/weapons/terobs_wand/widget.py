"""Farm the Terob's Wand Farm."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-15214.96, 7701.02),
    (-18430.31, 3371.67),
]

farm = MultiboxFarm(
    "Terob's Wand Farm",
    outpost=425,
    legs=[
        Leg(exit=[(-15417.69, 8852.38)], map_id=384, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Terob's Wand.png",
)
main = farm.main
