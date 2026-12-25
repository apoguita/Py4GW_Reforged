"""Farm the Scar Eater."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (15204, 1321),
    (14314, -769),
    (14097, -1194),
    (12216, -1054),
    (12831, -3230),
    (14683, -3208),
    (17338, -2931),
]

farm = MultiboxFarm(
    "Scar Eater Farm",
    outpost=130,
    legs=[
        Leg(exit=[(18046, 1734)], map_id=128, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/The Scar Eater.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
