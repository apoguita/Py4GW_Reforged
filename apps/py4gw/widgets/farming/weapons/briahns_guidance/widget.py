"""Farm Briahn's Guidance in the Mirror of Lyss."""

from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm

farm = MultiboxFarm(
    "Briahn's Shield Farm",
    outpost=403,
    legs=[Leg(
        exit=[(-20980, 21010)],
        map_id=419,
        path=[(18958, -16168), (15387, -15626), (12662, -14341), (7304, -12588)],
    )],
    icon="apps/py4gw/engine/basics/assets/textures/Bots/briahns_guidance.png",
    hard_mode=None,
    manage_inventory=False,
    way_back=(23805, -17117),
    boss_model_id=5518,
    boss_wait_s=30,
    loot_ms=10000,
)
main = farm.main
