"""Farm Sunspear points in Arkjok Ward, with a bounty from the Sunspear agent."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

farm = MultiboxFarm(
    "Sunspear Title Farm - Yohlon Haven",
    outpost=381,
    legs=[Leg(
        exit=[(5580, 946)],
        map_id=380,
        blessing=(-17223, -12543),
        blessing_dialog=0x85,
        path=[
            (-18601, -12507),
            (-18103, -8169),
            (-16868, -7706),
            (-18433, -14250),
            (-16334, -17663),
            (-14982, -16881),
        ],
    )],
    icon="apps/py4gw/engine/basics/assets/textures/Reforged_Icon.png",
    hard_mode=True,
)
main = farm.main
