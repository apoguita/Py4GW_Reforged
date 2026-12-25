"""Farm the Darkroot's Daggers."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

ROUTE = [
    (-19123.88, -6413.41),
    (-20367.02, -3802.24),
]

farm = MultiboxFarm(
    "Darkroot's Daggers Farm",
    outpost=230,
    legs=[
        Leg(exit=[(-4494.75, 4760)], map_id=209, path=ROUTE),
    ],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Darkroot's Daggers.png",
)
main = farm.main
