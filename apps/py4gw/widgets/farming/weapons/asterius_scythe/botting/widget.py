"""Farm Asterius' Scythe in Varajar Fells."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

farm = MultiboxFarm(
    "Asterius Scythe Farm",
    outpost=645,
    legs=[Leg(
        exit=[(-2166, 861)],
        map_id=553,
        path=[
                (-3357, -741),
                (-2572, -3393),
                (-5767, -4300),
                (-8149, -2815),
                (-9563, -2276),
                (-12105, -868),
                (-15445, -4605),
        ],
    )],
    icon="apps/py4gw/engine/basics/assets/textures/Bots/asterius_scythe.png",
    hard_mode=True,
    manage_inventory=False,
    boss_model_id=6509,
    boss_wait_s=180,
    loot_ms=10000,
)
main = farm.main
