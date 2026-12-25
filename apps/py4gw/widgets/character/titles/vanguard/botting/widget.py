"""Farm the Vanguard title in Dalada Uplands with the older, step-based bot engine."""

from __future__ import annotations

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm
from py4gw.widgets.character.titles._shared.title_farm import bot_settings
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_1_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_2_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_3_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_4_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_UPLANDS_OUTPOST_PATH

DOOMLORE_SHRINE = 648
DALADA_UPLANDS = 647
# Every part of the route starts with a blessing.
SEGMENTS = [
    ((-14971, 11013), DALADA_SEGMENT_1_PATH),
    ((-2641, 449), DALADA_SEGMENT_2_PATH),
    ((-3954, -11426), DALADA_SEGMENT_3_PATH),
    ((5884, 11749), DALADA_SEGMENT_4_PATH),
]


def routine(bot: Botting) -> None:
    start = bot.States.AddHeader("Enable Combat Mode")
    farm.prepare(DOOMLORE_SHRINE)
    combat = bot.States.AddHeader("Start Combat")
    farm.restart_after_wipe(combat)
    bot.Move.FollowPathAndExitMap(DALADA_UPLANDS_OUTPOST_PATH, target_map_id=DALADA_UPLANDS)
    bot.Wait.ForMapLoad(target_map_id=DALADA_UPLANDS)
    bot.Wait.ForTime(4000)
    farm.fight_everything()
    farm.use_supplies()
    for (x, y), path in SEGMENTS:
        farm.dialog(x, y, 0x84, 0x85)
        bot.Move.FollowAutoPath(path)
    bot.Multibox.ResignParty()
    bot.Wait.UntilOnOutpost()
    bot.Wait.ForTime(5000)
    bot.States.JumpToStepName(start)


bot = Botting(
    "Vanguard Title Farm",
    upkeep_honeycomb_restock=20,
    upkeep_hero_ai_active=True,
    upkeep_auto_inventory_management_active=True,
    upkeep_auto_loot_active=True,
)
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Ebon_Vanguard],
    supplies=Supplies(bot, bot_settings(bot), "TitleBotSettings", summoning_stones=False),
    random_district=False,
)


def main() -> None:
    farm.main()
