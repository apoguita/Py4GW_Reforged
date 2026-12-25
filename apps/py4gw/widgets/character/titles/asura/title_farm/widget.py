"""Farm the Asura title by vanquishing Magus Stones over and over."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.supplies.guild_hall_merchant import GuildHallMerchant
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm
from py4gw.widgets.character.titles._shared.title_farm import bot_settings

RATA_SUM = 640
MAGUS_STONES = 569


def routine(bot: Botting) -> None:
    start = bot.States.AddHeader("Prepare For Farm")
    farm.prepare(RATA_SUM)
    bot.States.AddHeader("Zoning into explorable area")
    bot.Move.XY(-6062, -2688, "Exit Outpost")
    bot.Wait.ForMapLoad(target_map_name="Magus Stones")
    farm.fight_everything()
    combat = bot.States.AddHeader("Start Combat")
    farm.restart_after_wipe(combat)
    bot.States.AddManagedCoroutine("AsuraVanquishWatchdog", lambda: _watch_vanquish(bot))
    farm.use_supplies()
    _take_blessing(14778, 13178)

    # Path segment 1
    bot.Move.XY(18825, 6180, "First Spider Group")
    bot.Move.XY(18447, 4537, "Second Spider Group")
    bot.Move.XY(18331, 2108, "Spider Pop")
    bot.Move.XY(17526, 143, "Spider Pop 2")
    bot.Move.XY(17205, -1355, "Third Spider Group")
    bot.Move.XY(17542, -4865, "Krait Group")
    bot.Move.XY(15562, -5524, "Moving")
    bot.Move.XY(16270, -6288, "Moving")
    bot.Move.XY(17501, -5545, "Moving")
    bot.Move.XY(18111, -8030, "Krait Group")
    bot.Move.XY(18409, -8474, "Moving")
    bot.Move.XY(18613, -11799, "Froggy Group")
    bot.Move.XY(17154, -15669, "Krait Patrol")
    bot.Move.XY(14250, -16744, "Second Patrol")
    bot.Move.XY(12186, -14139, "Krait Patrol")
    bot.Move.XY(12540, -13440, "Krait Patrol")
    bot.Move.XY(13234, -9948, "Krait Group")
    bot.Move.XY(8875, -9065, "Krait Group")
    bot.Move.XY(8647, -5852, "Moving")
    bot.Move.XY(6939, -3629, "Moving")
    bot.Move.XY(8711, -6046, "Moving")
    bot.Move.XY(7616, -8978, "Moving")
    bot.Move.XY(4671, -8699, "Krait Patrol")
    bot.Move.XY(-5203, -8280, "Moving")
    bot.Move.XY(1534, -5493, "Krait Group")
    bot.Move.XY(1052, -7074, "Moving")
    bot.Move.XY(-1029, -8724, "Spider Group")
    bot.Move.XY(-3439, -10339, "Krait Group")
    bot.Move.XY(-3024, -12586, "Spider Cave")
    bot.Move.XY(-742, -13786, "Spider Cave")
    bot.Move.XY(-2755, -14099, "Spider Cave")
    bot.Move.XY(-3393, -15633, "Spider Cave")
    bot.Move.XY(-4635, -16643, "Spider Pop")
    bot.Move.XY(-7814, -17796, "Spider Group")
    bot.Move.XY(-10109, -17520, "Moving")
    bot.Move.XY(-9111, -17237, "Moving")
    bot.Move.XY(-10963, -15506, "Ranger Boss Group")
    bot.Move.XY(-13975, -17857, "Corner Spiders")
    bot.Move.XY(-11912, -10641, "Froggy Group")
    bot.Move.XY(-8760, -9933, "Krait Boss Warrior")
    bot.Move.XY(-14030, -9780, "Froggy Coing Group")
    bot.Move.XY(-12368, -7330, "Froggy Group")

    # Path segment 2 blessing
    _take_blessing(-9317, -2618)

    # Path segment 2
    bot.Move.XY(-12368, -7330, "Froggy Group")
    bot.Move.XY(-16527, -8175, "Froggy Patrol")
    bot.Move.XY(-17391, -5984, "Froggy Group")
    bot.Move.XY(-15704, -3996, "Froggy Patrol")
    bot.Move.XY(-16609, -2607, "Moving")
    bot.Move.XY(-16480, 2522, "Krait Group")
    bot.Move.XY(-17090, 5252, "Krait Group")
    bot.Move.XY(-18640, 8724, "Moving")
    bot.Move.XY(-18484, 12021, "Krait Patrol")
    bot.Move.XY(-17180, 13093, "Krait Patrol")
    bot.Move.XY(-15072, 14075, "Froggy Group")
    bot.Move.XY(-11888, 15628, "Froggy Group")
    bot.Move.XY(-12043, 18463, "Froggy Boss Warrior")
    bot.Move.XY(-8876, 17415, "Froggy Group")
    bot.Move.XY(-4770, 20353, "Froggy Group")
    bot.Move.XY(-10970, 16860, "Moving Back")
    bot.Move.XY(-9301, 15054, "Moving")
    bot.Move.XY(-9942, 12561, "Moving")
    bot.Move.XY(-9786, 10297, "Moving")
    bot.Move.XY(-5379, 16642, "Krait Group")
    bot.Move.XY(-2828, 18210, "Moving")
    bot.Move.XY(-4246, 16728, "Krait Group")
    bot.Move.XY(-2974, 14197, "Krait Group")
    bot.Move.XY(-5228, 12475, "Boss Patrol")
    bot.Move.XY(-6756, 12380, "Moving")
    bot.Move.XY(-3468, 10837, "Lonely Patrol")
    bot.Move.XY(-3804, 8017, "Krait Group")
    bot.Move.XY(-3288, 7276, "Moving")
    bot.Move.XY(-1346, 12360, "Moving")

    # Path segment 3 blessing
    _take_blessing(4835, 440)

    # Path segment 3
    bot.Move.XY(-1346, 12360, "Moving")
    bot.Move.XY(874, 14367, "Moving")
    bot.Move.XY(3572, 13698, "Krait Group Standing")
    bot.Move.XY(5899, 14205, "Moving")
    bot.Move.XY(7407, 11867, "Krait Group")
    bot.Move.XY(9541, 9027, "Rider")
    bot.Move.XY(12639, 7537, "Rider Group")
    bot.Move.XY(9064, 7312, "Rider")
    bot.Move.XY(7986, 4365, "Krait group")
    bot.Move.XY(8558, 2759, "Moving")
    bot.Move.XY(10685, 3500, "Moving")
    bot.Move.XY(10202, 5369, "Moving")
    bot.Move.XY(8043, 5949, "Moving")
    bot.Move.XY(7978, 3339, "Moving")
    bot.Move.XY(6341, 3029, "Krait Group")
    bot.Move.XY(5362, 3391, "Moving")
    bot.Move.XY(7097, 92, "Krait Group")
    bot.Move.XY(8943, -985, "Krait Boss")
    bot.Move.XY(10949, -2056, "Krait Patrol")
    bot.Move.XY(13780, -5667, "Rider Patrol")
    bot.Move.XY(10752, 991, "Moving")
    bot.Move.XY(8193, -841, "Moving Back")
    bot.Move.XY(3284, -1599, "Krait Group")
    bot.Move.XY(-76, -1498, "Krait Group")
    bot.Move.XY(578, 719, "Krait Group")
    bot.Move.XY(1703, 3975, "Moving")
    bot.Move.XY(316, 2489, "Krait Group")
    bot.Move.XY(-1018, -1235, "Moving Back")
    bot.Move.XY(-3195, -1538, "Krait Patrol")
    bot.Move.XY(-6322, -2565, "Krait Group")
    bot.Move.XY(-11414, 4055, "Leftovers Krait")
    bot.Move.XY(-7030, 8396, "Moving")
    bot.Move.XY(-8689, 11227, "Leftovers Krait and Rider")
    bot.Move.XY(4671, -8699, "Krait Patrol")
    bot.Move.XY(-1018, -1235, "Moving Back")
    bot.Move.XY(-6322, -2565, "Krait Group")
    bot.Move.XY(-8760, -9933, "Krait Boss Warrior")

    bot.States.AddHeader("Return to Outpost")
    farm.return_to(RATA_SUM)
    bot.States.JumpToStepName(start)


def _take_blessing(x: float, y: float) -> None:
    farm.dialog(x, y, 0x84)
    bot.Wait.ForTime(6000)


def _watch_vanquish(bot: Botting) -> Generator[Any, Any, None]:
    """Go home as soon as the area is cleared, instead of walking the rest of the route."""
    while True:
        yield from Routines.Yield.wait(1000)
        if not Routines.Checks.Map.MapValid() or not Routines.Checks.Map.IsExplorable():
            continue
        if Map.GetMapID() != MAGUS_STONES or Map.GetInstanceUptime() < 10_000 or Map.GetFoesKilled() <= 0:
            continue
        if Map.IsVanquishComplete():
            bot.Events.OnPartyWipeCallback(None)
            fsm = bot.config.FSM
            fsm.pause()
            yield from Routines.Yield.Movement.StopMovement()
            fsm.jump_to_state_by_name("[H]Return to Outpost_4")
            fsm.resume()
            return


bot = Botting(
    "Asura Title Farm",
    upkeep_honeycomb_restock=20,
    upkeep_hero_ai_active=True,
    upkeep_auto_inventory_management_active=True,
)
settings = bot_settings(bot)
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Asuran],
    supplies=Supplies(bot, settings, "TitleBotSettings"),
    merchant=GuildHallMerchant(settings, "TitleBotSettings"),
    looting=False,
)


def main() -> None:
    farm.main()
