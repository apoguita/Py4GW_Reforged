"""Farm the Brightclaw."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (12951.5, 20539.63),
    (10076.71, 18229.31),
    (7715.59, 18963.31),
    (4453.28, 18097.54),
    (3947.94, 18492.72),
    (2433.26, 18725.63),
    (1476.71, 18246.45),
    (1524.68, 19679.8),
    (3659.15, 20559.77),
]

farm = MultiboxFarm(
    "Brightclaw Farm 8man",
    outpost=390,
    legs=[
        Leg(exit=[(-7058, -10806)], map_id=201, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Brightclaw.png",
)
main = farm.main
