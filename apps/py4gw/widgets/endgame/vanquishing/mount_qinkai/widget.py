"""Vanquish Mount Qinkai over and over, and donate the Luxon faction in Cavalon."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import PySystem

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.saved_options import Option
from py4gw.engine.bot_building.saved_options import SavedOptions
from py4gw.engine.bot_building.supplies.guild_hall_merchant import GuildHallMerchant
from py4gw.engine.bot_building.supplies.guild_hall_merchant import OptionKeys
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import leave_party
from py4gw.engine.bot_building.team.accounts import send_command
from py4gw.engine.bot_building.team.accounts import wait_until_done
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm
from py4gw.widgets.character.titles._shared.title_farm import bot_settings

SECTION = "MountQinkaiSettings"
ICON = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "hearts_of_the_north", "VQ_Helmet.png")
MOUNT_QINKAI_OUTPOST = 389
CAVALON = 193
LUXON_PRIEST = (-8394, -9801)
BRIBE = 0x84
TAKE_BLESSING = 0x86
DONATE_AT = "donation_min_luxon_points"

ROUTE: list[tuple[float, float]] = [
    (-13384.42, -9866.60),  # snake yetis
    (-17490.23, -10193.84),  # tendril
    (-13498.94, -4763.97),
    (-11674.48, -4599.29),  # wallow patrol
    (-14406.66, -2555.92),  # hole
    (-13735.23, -1511.41),  # exit hole
    (-10319.44, 2159.07),  # cave entrance
    (-7937.16, 3062.79),  # wallow patrol
    (-9173.34, 7675.70),
    (-8041.39, 8370.92),
    (-4787.85, 6801.43),  # clear
    (-3314.36, 7860.74),
    (-2001.17, 9037.19),
    (-6694.74, 2240.26),  # out of cave
    (-9176.05, -13.35),
    (-6789.09, 189.53),  # just in case
    (-6890.70, -3249.73),  # lower wallows
    (-8307.69, -5465.48),
    (-5021.97, -3830.00),
    (-2310.74, -8512.54),
    (1983.03, -8555.85),  # lower oxix
    (6484.80, 1017.07),  # wallow patrol
    (6212.15, -8736.39),  # beach onis
    (11368.18, -7458.21),  # beach patrol
    (14728.93, -9258.35),
    (14774.19, -4493.75),
    (11622.91, -4078.38),
    (13287.39, 296.37),
    (16030.41, 6932.02),
    (11591.91, 7965.41),  # water
    (10822.86, 9232.65),
    (7920.46, 5972.42),
    (6274.33, 7410.21),  # hill
    (5824.00, 5289.97),
    (4266.50, 5832.48),
    (1506.29, 1406.74),  # last aptrols
    (1737.57, 1202.17),
    (4450.66, 1146.03),  # just in case
    (700.20, -398.73),
    (-273.59, -2516.34),
    (95.02, -3131.64),
    (-1687.58, -3565.68),
]


def routine(bot: Botting) -> None:
    start = bot.States.AddHeader("VQ Mount Qinkai")
    farm.fight_everything()
    farm.prepare(MOUNT_QINKAI_OUTPOST)
    bot.Move.XYAndExitMap(-5490, 13672, 200)
    bot.Wait.ForTime(4000)
    # The priest only blesses the side you have more faction with, unless you bribe them.
    bribe = Player.GetKurzickData()[0] >= Player.GetLuxonData()[0]
    farm.dialog(*LUXON_PRIEST, *((BRIBE, TAKE_BLESSING) if bribe else (TAKE_BLESSING,)))

    combat = bot.States.AddHeader("Start Combat")
    farm.restart_after_wipe(combat, regroup=False)
    farm.use_supplies()
    bot.States.AddManagedCoroutine("Upkeep Consumables", lambda: supplies.keep_in_use(all_accounts=farm.multibox))
    bot.Move.FollowAutoPath(ROUTE, "Kill Route")
    bot.Wait.UntilOutOfCombat()
    farm.return_to(MOUNT_QINKAI_OUTPOST)
    bot.States.AddCustomState(lambda: _donate_luxon(bot), "Donate Luxon Faction")
    bot.States.JumpToStepName(start)


def _donate_luxon(bot: Botting) -> Generator[Any, Any, None]:
    """Go to Cavalon and donate, once an account has the amount of faction chosen in the settings."""
    yield from Routines.Yield.wait(1000)
    if farm.multibox:
        luxon = {str(account.AccountEmail): int(account.FactionData.Luxon.Current) for account in active_accounts()}
    else:
        luxon = {}
    luxon[Player.GetAccountEmail()] = int(Player.GetLuxonData()[0])
    donors = [email for email, points in luxon.items() if points >= donation.number(DONATE_AT)]
    if not donors:
        return
    yield from leave_party(all_accounts=farm.multibox)
    yield from farm.travel_now(CAVALON)
    if farm.multibox:
        yield from bot.helpers.Multibox._summon_all_accounts()
        yield from Routines.Yield.wait(4000)
    sent = send_command(SharedCommandType.DonateToGuild, emails=donors, include_self=True)
    yield from wait_until_done(sent, SharedCommandType.DonateToGuild, timeout_ms=90_000)
    yield from Routines.Yield.wait(1000)


bot = Botting("VQ Mount Qinkai", upkeep_honeycomb_active=True, upkeep_hero_ai_active=True, upkeep_auto_loot_active=True)
settings = bot_settings(bot)
supplies = Supplies(bot, settings, SECTION, on_by_default=True)
donation = SavedOptions(settings, SECTION, [Option(DONATE_AT, "Donate at this much Luxon faction", 10_000, low=10_000)])
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Luxon],
    section=SECTION,
    supplies=supplies,
    merchant=GuildHallMerchant(
        settings,
        SECTION,
        rare_materials={ModelID.Jadeite_Shard.value: "Jadeite Shards"},
        buys_ectos=True,
        keys=OptionKeys(sell_rare="merchant_sell_jadeite_shards"),
    ),
    multibox_by_default=True,
    draw_more_settings=donation.draw,
    icon=ICON,
)


def main() -> None:
    # The map needs a moment after loading before the bot can walk.
    if Map.GetInstanceUptime() > 1500:
        farm.main()
