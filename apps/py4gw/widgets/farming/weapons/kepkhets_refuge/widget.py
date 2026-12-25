"""Farm the Kepkhet's Refuge."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (18852, -55),
    (18945, 2607),
    (11721, -1835),
    (11144, -4195),
    (10807, -5303),
    (10325, -7976),
    (11231, -13170),
]

farm = MultiboxFarm(
    "Kepkhet Farm 6man",
    outpost=38,
    legs=[
        Leg(exit=[(-20335, -375)], map_id=113, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Kepkhet's Refuge.png",
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
