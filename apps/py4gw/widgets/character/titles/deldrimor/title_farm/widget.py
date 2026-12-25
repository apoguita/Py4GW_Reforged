"""Farm the Deldrimor title in the Secret Lair of the Snowmen."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.supplies.guild_hall_merchant import GuildHallMerchant
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm
from py4gw.widgets.character.titles._shared.title_farm import bot_settings

SIFHALLA = 639
SECRET_LAIR = 701
# The party gets stuck on the scenery here.
STUCK_SPOT = (-14450.0, 3411.0)
STUCK_RADIUS = 600.0


def routine(bot: Botting) -> None:
    bot.States.AddHeader("Prepare For Farm")
    farm.prepare(SIFHALLA)
    loop = bot.States.AddHeader("Deldrimor_loop")
    farm.dialog(-23884, 13954, 0x84, every_account=False)  # Only the leader enters the dungeon.
    bot.Wait.ForMapToChange(target_map_id=SECRET_LAIR)
    farm.fight_everything()
    combat = bot.States.AddHeader("Start Combat")
    farm.use_supplies()
    farm.dialog(-14078, 15449, 0x84)
    bot.Move.XY(-14804, 10703)
    bot.Move.XY(-15628, 9589)
    bot.Move.XY(-17602, 6858)
    bot.Wait.ForTime(1000)
    bot.Move.XY(-19769, 5046)
    bot.Move.XY(-16697.96, 1302.89)
    # bot.Move.XY(-14673.79, 2621.35) # Default
    bot.Move.XY(-15090.34, 2057.10)  # Updated to avoid agroing both corridor and bridge groups
    farm.dialog(-12482, 3924, 0x84)
    bot.Move.XY(-14450.00, 3411.00)
    bot.States.AddCustomState(_unstick, "Recover if near stuck spot")
    bot.Move.XY(-13824.00, 924.00)
    bot.Move.XY(-13752.06, -504.66)
    bot.Move.XY(-12084.77, -1592.58)
    bot.Move.XY(-12745.70, -3899.97)
    bot.Move.XY(-13262.00, -7346.00)
    bot.Move.XY(-14891.95, -10069.69)
    bot.Move.XY(-9573.00, -10963.00)
    bot.Move.FollowPath([(-9703.92, -10948.97)])
    bot.Wait.UntilOutOfCombat()
    bot.Items.LootItems()
    farm.dialog(-16093, -10723, 0x84)
    bot.Move.XY(-15756.00, -12335.00)
    bot.Interact.WithGadgetAtXY(-15435.00, -12277.00)  # lock
    bot.Wait.ForTime(3000)
    bot.Move.XY(-17542.00, -14048.00)
    bot.Move.XY(-13088.00, -17749.00)
    bot.Move.XY(-13004.20, -17304.91)
    bot.Wait.UntilOutOfCombat()
    bot.Items.LootItems()
    bot.Move.XY(-11136.00, -18043.00)
    bot.Interact.WithGadgetAtXY(-11136.00, -18043.00)  # boss lock
    bot.Wait.ForTime(3000)
    bot.Move.XY(-7422.59, -18622.13)
    bot.Wait.ForTime(60000)
    bot.Interact.WithGadgetAtXY(-7594.00, -18657.00)
    bot.Items.LootItems()
    resign = bot.States.AddHeader("Resign")
    farm.restart_after_wipe(resign if farm.multibox else combat)
    farm.return_to(SIFHALLA)
    bot.States.JumpToStepName(loop)


def _unstick() -> Generator[Any, Any, None]:
    """Type /stuck when the leader is still near the known stuck spot within five seconds."""
    for _ in range(20):
        if Utils.Distance(Player.GetXY(), STUCK_SPOT) <= STUCK_RADIUS:
            Player.SendChatCommand("stuck")
            yield from Routines.Yield.wait(1500)
            return
        yield from Routines.Yield.wait(250)


bot = Botting(
    "Deldrimor title farm by Wick Divinus",  # Names the settings files, so it must stay.
    upkeep_honeycomb_active=True,
    upkeep_hero_ai_active=True,
    upkeep_auto_inventory_management_active=True,
    upkeep_auto_loot_active=True,
)
settings = bot_settings(bot)
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Deldrimor],
    supplies=Supplies(bot, settings, "TitleBotSettings"),
    merchant=GuildHallMerchant(settings, "TitleBotSettings"),
)


def main() -> None:
    farm.main()
