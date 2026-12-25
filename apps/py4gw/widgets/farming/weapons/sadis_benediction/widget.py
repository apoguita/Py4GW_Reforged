"""Farm Sadi's Benediction in Forum Highlands with all accounts: fight down to Commander Sadi-Belai, resign, repeat."""

from py4gw.widgets.farming._shared.item_farm import MultiboxItemFarm

farm = MultiboxItemFarm(
    "Sadi's Benediction Farm",
    item="Staves",
    item_model_id=19419,
    outpost=428,  # Tihark Orchard. Its map name has "outpost" in it, so looking it up by name finds nothing.
    exit=(-3, 12656),
    map_id=399,  # Forum Highlands
    # The walk of the Zealous Benediction elite capture. It ends in Sadi-Belai's group, so there is no boss to wait for.
    path=[(-6079, 4930), (-7671, -3974), (-8311, -8169), (3971, -12376)],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Sadi's_Benediction.png",
    credits=["Route from the Zealous Benediction capture bot", "BT conversion and staff counter by Kendor"],
)
main = farm.main
