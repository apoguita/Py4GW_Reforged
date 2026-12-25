"""Farm the Ssaresh's Kris Daggers."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-21300, 7346),
    (-20330, 4770),
    (-18717, 3333),
    (-19402, 1440),
]

farm = MultiboxFarm(
    "Ssaresh's Kris Daggers Farm",
    outpost=288,
    legs=[
        Leg(exit=[(-16458.88, 13664.13)], map_id=199, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Ssaresh's Kris Daggers.png",
    hard_mode=True,
    manage_inventory=False,
    loot_ms=8000,
)
main = farm.main
