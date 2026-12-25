"""Farm Asterius' Scythe in Varajar Fells with all accounts: walk to Asterius, wait until he dies, resign, repeat."""

from py4gw.engine.game.Map import Map
from py4gw.widgets.farming._shared.item_farm import MultiboxItemFarm

farm = MultiboxItemFarm(
    "Asterius Scythe Farm",
    item="Scythes",
    item_model_id=26956,
    outpost=Map.GetMapIDByName("Olafstead"),
    exit=(-2166, 861),
    map_id=553,  # Varajar Fells
    path=[
        (-3357, -741),
        (-2572, -3393),
        (-5767, -4300),
        (-8149, -2815),
        (-9563, -2276),
        (-12105, -868),
        (-15445, -4605),
    ],
    boss="Asterius the Mighty",  # He walks a patrol, so he may not be there yet.
    boss_model_id=6509,
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Asterius' Scythe.png",
    credits=["Developed by Mark", "BT conversion by Kendor"],
)
main = farm.main
