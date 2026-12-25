"""Dust Farmer: a solo dervish kills Fog Nightmares in The Black Curtain."""

import os

from py4gw.builds.dervish.d_a.vow_of_strength_dust import DervDustFarmer
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.widgets.farming._shared.solo_spot_farm import SoloSpotFarm

KILL_SPOTS = [
    (7725, -2295, False),
    (7704, -3418, False),
    (6921, -4925, False),
    (9625, -4173, False),
    (11412, -6359, False),
    (12916, -7558, False),
    (12211, -4925, False),
    (13504, -4102, False),
    (11904, -3596, False),
    (11857, -2561, False),
    (13267, -2115, False),
    (12656, -1221, False),
    (13773, 771, False),
    (12626, 1507, False),
    (10832, 413, False),
    (10750, 1061, False),
]

bot = Botting(
    "Dust Farmer",
    custom_build=DervDustFarmer(),
    config_movement_timeout=15000,
    config_movement_tolerance=150,  # Can get stuck before it reaches the point, but near enough to fight
    upkeep_auto_inventory_management_active=False,
    upkeep_auto_loot_active=False,
)
farm = SoloSpotFarm(
    bot,
    outpost="Temple of the Ages",
    area="The Black Curtain",
    foes="Fog Nightmares",
    model_ids={AgentModelID.FOG_NIGHTMARE, AgentModelID.SPINED_ALOE},
    detect_range=Range.Earshot.value,
    fight_range=Range.Earshot.value,
    still_check_ms=6000,
    rest=True,
)


def farm_dust(bot: Botting) -> None:
    farm.start(
        near_merchant=(-5053.52, 19196.66),
        merchant=(-5048.00, 19468.00),
        exit_to_area=(-5265, 15913),
        back_to_outpost=(-5176, 16531),
    )
    bot.Move.XY(-4014, 13044, "Avoid Plant Mobs")
    bot.Move.XY(-5617, 6085, "Run to spot 1")
    bot.Move.XY(310, 1364, "Run to spot 2")
    farm.spots(KILL_SPOTS)
    farm.finish()


bot.SetMainRoutine(farm_dust)
ICON = os.path.join(os.path.dirname(__file__), "dust_art.png")


def main():
    bot.Update()
    bot.UI.draw_window(icon_path=ICON)


if __name__ == "__main__":
    main()
