"""Farm the Exuro's Will."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-8097, -13973),
    (-7129, -15616),
    (-6878, -16406),
    (-7656, -17393),
    (-6303, -18706),
    (-8616, -19107),
]

farm = MultiboxFarm(
    "Exuro Farm",
    outpost=495,
    legs=[
        Leg(exit=[(-16382, -13370)], map_id=472, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Exuro's Will.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
