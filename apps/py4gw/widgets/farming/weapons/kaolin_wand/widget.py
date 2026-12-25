"""Farm the Kaolin Wand."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (19855, 12534),
]

farm = MultiboxFarm(
    "Kaolin Wand Farm",
    outpost=298,
    legs=[
        Leg(exit=[(-13887, -7773)], map_id=205, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Kaolin Wand.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
