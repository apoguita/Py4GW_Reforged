"""Feather Farmer: a solo dervish kills Sensali in Jaya Bluffs."""

import os

from py4gw.builds.dervish.d_a.vow_of_strength_dust import DervBuildFarmStatus
from py4gw.builds.dervish.d_a.vow_of_strength_feathers import SENSALI_MODEL_IDS
from py4gw.builds.dervish.d_a.vow_of_strength_feathers import DervFeatherFarmer
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.farming._shared.solo_spot_farm import SoloSpotFarm

# x, y, kill at once instead of balling the Sensali up first
KILL_SPOTS = [
    (-472, -4342, True),
    (-1536, -1686, False),
    (586, -76, False),
    (-1556, 2786, False),
    (-2229, -815, True),
    (-5247, -3290, False),
    (-6994, -2273, False),
    (-5042, -6638, False),
    (-11040, -8577, False),
    (-10860, -2840, False),
    (-14900, -3000, False),
    (-12200, 150, False),
    (-12500, 4000, False),
    (-12111, 1690, False),
    (-10303, 4110, False),
    (-10500, 5500, False),
    (-9700, 2400, False),
]

bot = Botting(
    "Feather Farmer",
    custom_build=DervFeatherFarmer(),
    config_movement_timeout=15000,
    config_movement_tolerance=150,  # Can get stuck before it reaches the point, but near enough to fight
    upkeep_auto_inventory_management_active=False,
    upkeep_auto_loot_active=False,
)


def ball_sensali():
    """Wait up to 10 seconds for every Sensali to come close."""
    farm.log("Balling all Sensali...")
    farm.status = DervBuildFarmStatus.Ball
    yield from Routines.Yield.wait(100)
    for _ in range(100):
        if Agent.GetHealth(Player.GetAgentID()) < 0.80:
            farm.log("Dying, killing immediately!")
            return
        if len(farm.foes_in(Range.Nearby.value)) == len(farm.foes_in(Range.Spellcast.value)):
            farm.log("Sensali ready to kill!")
            return
        yield from Routines.Yield.wait(100)


farm = SoloSpotFarm(
    bot,
    outpost="Seitung Harbor",
    area="Jaya Bluffs",
    foes="Sensali",
    model_ids=set(SENSALI_MODEL_IDS),
    detect_range=Range.Area.value * 1.50,
    fight_range=Range.Spellcast.value,
    still_check_ms=3000,
    gather=ball_sensali,
)


def farm_feathers(bot: Botting) -> None:
    farm.start(
        near_merchant=(17113, 12283),
        merchant=(17290.00, 12426.00),
        exit_to_area=(16570, 17713),
        back_to_outpost=(11962, -14017),
    )
    for index, (x, y) in enumerate([(9000, -12680), (7588, -10609), (2900, -9700), (1540, -6995)], 1):
        bot.Move.XY(x, y, f"Run # {index}")
    farm.spots(KILL_SPOTS)
    farm.finish()


bot.SetMainRoutine(farm_feathers)
ICON = os.path.join(os.path.dirname(__file__), "feather_art.png")


def main():
    bot.Update()
    bot.UI.draw_window(icon_path=ICON)


if __name__ == "__main__":
    main()
