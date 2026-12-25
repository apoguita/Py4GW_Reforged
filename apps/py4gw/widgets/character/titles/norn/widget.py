"""Farm the Norn title in Varajar Fells. Each run ends at the bosses of The Path to Revelations.

The bosses only appear while that quest is active, so the bot takes it again whenever it was completed.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.supplies.guild_hall_merchant import GuildHallMerchant
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import leave_party
from py4gw.engine.bot_building.team.accounts import send_command
from py4gw.engine.bot_building.team.accounts import wait_for_accounts_here
from py4gw.engine.bot_building.team.accounts import wait_until_done
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm
from py4gw.widgets.character.titles._shared.title_farm import bot_settings

OLAFSTEAD = 645
TARNISHED_HAVEN = 641
VARAJAR_FELLS = 553
PATH_TO_REVELATIONS = 893
KERRSH = (25203.0, -10694.0)
TAKE_QUEST = 0x837D01

# After a wipe the party walks on from the nearest of these points.
ROUTE: list[tuple[float, float]] = [
    (-2484.73, 118.55),
    (-3059.12, -419.00),
    (-3301.01, -2008.23),
    (-2034, -4512),
    (-5278, -5771),
    (-5456, -7921),
    (-8793, -5837),
    (-14092, -9662),
    (-17260, -7906),
    (-21964, -12877),
    (-22275, -12462),
    (-21671, -2163),
    (-19592, 772),
    (-13795, -751),
    (-17012, -5376),
    (-12071, -4274),
    (-8351, -2633),
    (-4362, -1610),
    (-4316, 4033),
    (-8809, 5639),
    (-14916, 2475),
    (-11282, 5466),
    (-16051, 6492),
    (-16934, 11145),
    (-19378, 14555),
    (-22751, 14163),
    (-15932, 9386),
    (-13777, 8097),
    (-4729, 15385),
    (-2290, 14879),
    (-1810, 4679),
    (-6911, 5240),
    (-15471, 6384),
    (-411, 5874),
    (2859, 3982),
    (4909, -4259),
    (7514, -6587),
    (3800, -6182),
    (7755, -11467),
    (15403, -4243),
    (21597, -6798),
    (24522, -6532),
    (22883, -4248),
    (18606, -1894),
    (14969, -4048),
    (13599, -7339),
    (10056, -4967),
    (10147, -1630),
    (8963, 4043),
    (9339.46, 3859.12),
    (15576, 7156),
    (22838, 7914),
    (22961, 12757),
    (18067, 8766),
    (13311, 11917),
    (13714, 14520),
    (11126, 10443),
    (5575, 4696),
    (-503, 9182),
    (1582, 15275),
    (7857, 10409),
]


def routine(bot: Botting) -> None:
    bot.States.AddHeader("Prepare For Farm")
    farm.visit_merchant()
    next_run = bot.States.AddHeader("Path to Revelations Quest Check")
    bot.States.AddCustomState(lambda: _take_quest_again(bot), "Take Path to Revelations Again")
    farm.prepare(OLAFSTEAD, visit_merchant=False)
    bot.Move.FollowPath([(-328.0, 1240.0), (-1500.0, 1250.0)])
    bot.Wait.ForMapLoad(target_map_id=VARAJAR_FELLS)
    farm.fight_everything()
    combat = bot.States.AddHeader("Start Combat")
    farm.restart_after_wipe(combat, before_jump=lambda: _walk_back_to_route(bot))
    farm.use_supplies()

    # Initial path to first blessing
    bot.Move.XY(-2484.73, 118.55, "Start")
    bot.Move.XY(-3059.12, -419.00, "Move to bridge")
    bot.Move.XY(-3301.01, -2008.23, "Move to shrine")
    bot.Move.XY(-2034, -4512, "Move to blessing 1")
    bot.Wait.ForTime(5000)
    farm.dialog(-1892, -4505, 0x84)
    bot.Wait.ForTime(5000)

    # Path to blessing 2
    bot.Move.XY(-5278, -5771, "Aggro: Berzerker")
    bot.Move.XY(-5456, -7921, "Aggro: Berzerker")
    bot.Move.XY(-8793, -5837, "Aggro: Berzerker")
    bot.Move.XY(-14092, -9662, "Aggro: Vaettir and Berzerker")
    bot.Move.XY(-17260, -7906, "Aggro: Vaettir and Berzerker")
    bot.Move.XY(-21964, -12877, "Aggro: Jotun")
    bot.Move.XY(-25341.00, -11957.00)
    bot.Wait.ForTime(5000)
    farm.dialog(-25341, -11957, 0x84)
    bot.Wait.ForTime(10000)

    # Path to blessing 3
    bot.Move.XY(-22275, -12462, "Move to area 2")
    bot.Move.XY(-21671, -2163, "Aggro: Berzerker")
    bot.Move.XY(-19592, 772, "Aggro: Berzerker")
    bot.Move.XY(-13795, -751, "Aggro: Berzerker")
    bot.Move.XY(-17012, -5376, "Aggro: Berzerker")
    bot.Move.XY(-10606.23, -1625.26)
    bot.Move.XY(-12158.00, -4277.00)
    bot.Wait.ForTime(5000)
    farm.dialog(-12158, -4277, 0x84)
    bot.Wait.ForTime(10000)

    # Path to blessing 4
    bot.Move.XY(-12071, -4274, "Aggro: Berzerker")
    bot.Move.XY(-8351, -2633, "Move to regroup")
    bot.Move.XY(-4362, -1610, "Aggro: Lake")
    bot.Move.XY(-4316, 4033, "Aggro: Lake")
    bot.Move.XY(-8809, 5639, "Aggro: Lake")
    bot.Move.XY(-14916, 2475)
    bot.Move.XY(-11204.00, 5479.00)
    bot.Wait.ForTime(5000)
    farm.dialog(-11204, 5479, 0x84)
    bot.Wait.ForTime(10000)

    # Path to blessing 5
    bot.Move.XY(-11282, 5466, "Aggro: Elemental")
    bot.Move.XY(-16051, 6492, "Aggro: Elemental")
    bot.Move.XY(-16934, 11145, "Aggro: Elemental")
    bot.Move.XY(-19378, 14555)
    bot.Move.XY(-22889.00, 14165.00)
    bot.Wait.ForTime(5000)
    farm.dialog(-22889, 14165, 0x84)
    bot.Wait.ForTime(10000)

    # Path to blessing 6
    bot.Move.XY(-22751, 14163, "Aggro: Elemental")
    bot.Move.XY(-15932, 9386, "Move to camp")
    bot.Move.XY(-13777, 8097, "Aggro: Lake")
    bot.Move.XY(-2217.00, 14914.00)
    bot.Wait.ForTime(5000)
    farm.dialog(-2217, 14914, 0x84)
    bot.Wait.ForTime(10000)

    # The Path to Revelations (The quest is required beforehand, otherwise the enemies will not spawn)
    bot.Move.XY(19416.26, 1142.77)
    bot.Move.XY(24169.45, -4288.69)
    bot.Move.XY(24169.45, -4288.69)
    bot.Move.XY(19745, -2718)
    for _boss in range(6):
        bot.Move.XY(23504, 1801)
        bot.Wait.ForTime(10000)
        bot.Wait.UntilOutOfCombat()

    farm.return_to(OLAFSTEAD)
    bot.States.JumpToStepName(next_run)


def _accounts_with_completed_quest() -> list[str]:
    own_email = Player.GetAccountEmail()
    if not farm.multibox:
        return [own_email] if bot.Quest.IsQuestCompleted(PATH_TO_REVELATIONS) else []
    return [
        account.AccountEmail
        for account in active_accounts()
        if any(quest.QuestID == PATH_TO_REVELATIONS and quest.IsCompleted for quest in account.QuestLog.Quests)
    ]


def _take_quest_again(bot: Botting) -> Generator[Any, Any, None]:
    """Abandon the completed quest and take it from Kerrsh in Tarnished Haven, on every account that needs it."""
    emails = _accounts_with_completed_quest()
    if not emails:
        return
    count = len(active_accounts())
    yield from leave_party(all_accounts=farm.multibox)
    yield from farm.travel_now(TARNISHED_HAVEN)
    if farm.multibox:
        yield from bot.helpers.Multibox._summon_all_accounts()
        yield from wait_for_accounts_here(count)

    leader_needs_it = Player.GetAccountEmail() in emails
    if leader_needs_it:
        bot.Quest.AbandonQuest(PATH_TO_REVELATIONS)
    sent = send_command(SharedCommandType.AbandonQuest, (PATH_TO_REVELATIONS, 0, 0, 0), emails=emails)
    yield from wait_until_done(sent, SharedCommandType.AbandonQuest, timeout_ms=10_000)
    yield from Routines.Yield.wait(500)

    yield from Routines.Yield.Agents.TargetNearestNPCXY(*KERRSH, 600.0)
    kerrsh = int(Player.GetTargetID() or 0)
    if leader_needs_it:
        yield from bot.Move._coro_xy_and_dialog(*KERRSH, TAKE_QUEST)
    if kerrsh:
        sent = send_command(SharedCommandType.SendDialogToTarget, (kerrsh, TAKE_QUEST, 0, 0), emails=emails)
        yield from wait_until_done(sent, SharedCommandType.SendDialogToTarget)
    yield from Routines.Yield.wait(500)


def _walk_back_to_route(bot: Botting) -> Generator[Any, Any, None]:
    here = Player.GetXY()
    nearest = min(range(len(ROUTE)), key=lambda index: Utils.Distance(ROUTE[index], here))
    remaining = ROUTE[nearest:]
    bot.config.path = remaining.copy()
    bot.config.path_to_draw = remaining.copy()
    yield from Routines.Yield.Movement.FollowPath(
        path_points=remaining,
        tolerance=bot.config.config_properties.movement_tolerance.get("value"),
        timeout=bot.config.config_properties.movement_timeout.get("value"),
        custom_pause_fn=lambda: False,
    )


bot = Botting(
    "Norn title farm by Wick Divinus",  # Names the settings files, so it must stay.
    upkeep_honeycomb_active=True,
    upkeep_hero_ai_active=True,
    upkeep_auto_inventory_management_active=True,
    upkeep_auto_loot_active=True,
)
settings = bot_settings(bot)
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Norn],
    supplies=Supplies(bot, settings, "TitleBotSettings", summoning_stones=False),
    merchant=GuildHallMerchant(settings, "TitleBotSettings"),
)


def main() -> None:
    farm.main()
