"""Farm the Sunspear title outside Yohlon Haven."""

from __future__ import annotations

import os

import PySystem

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.game_data.consumables import CONSET
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.character.titles._shared.title_farm import TitleFarm

OUTPOST = 381
AREA = 380
EXIT = (4603, 904)
WAY_BACK = (-20222, -14488)
BOUNTY_NPC = (-17223, -12543)
ROUTE: list[tuple[float, float]] = [
    (-18697, -12296),
    (-18557, -10503),
    (-17265, -15287),
    (-17158, -16655),
]
ICON = os.path.join(
    PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "Skill_Icons", "[1816] - Sunspear Rebirth Signet.jpg"
)


def routine(bot: Botting) -> None:
    bot.States.AddHeader(bot.bot_name)
    farm.prepare(OUTPOST)
    # Leave once and come back in, so that resigning always returns the party to this outpost.
    bot.Move.XYAndExitMap(*EXIT, target_map_id=AREA)
    bot.Move.XYAndExitMap(*WAY_BACK, target_map_id=OUTPOST)

    loop = bot.States.AddHeader(f"{bot.bot_name}_loop")
    bot.Items.Restock.ArmorOfSalvation()
    bot.Items.Restock.EssenceOfCelerity()
    bot.Items.Restock.GrailOfMight()
    bot.Items.Restock.WarSupplies()
    bot.Items.Restock.Honeycomb()
    bot.Move.XYAndExitMap(*EXIT, target_map_id=AREA)
    farm.fight_everything()
    farm.dialog(*BOUNTY_NPC, 0x85)
    bot.Move.FollowAutoPath(ROUTE)
    bot.Wait.UntilOutOfCombat()
    resign = bot.States.AddHeader("Resign")
    farm.restart_after_wipe(resign)
    bot.Multibox.ResignParty()
    bot.Wait.UntilOnOutpost()
    bot.States.JumpToStepName(loop)


def _draw_consumables() -> None:
    bot.UI.draw_property_checkbox("Restock & use Conset", *(item.property_name for item in CONSET))
    bot.UI.draw_property_checkbox("Restock & use War Supplies", "war_supplies")
    bot.UI.draw_property_checkbox("Restock & use Honeycomb", "honeycomb")


bot = Botting(
    "Sunspear Title Farm",
    upkeep_armor_of_salvation_restock=2,
    upkeep_essence_of_celerity_restock=2,
    upkeep_grail_of_might_restock=2,
    upkeep_war_supplies_restock=2,
    upkeep_honeycomb_restock=20,
    upkeep_hero_ai_active=True,
    upkeep_auto_inventory_management_active=True,
    upkeep_auto_loot_active=True,
)
farm = TitleFarm(
    bot,
    routine,
    titles=[TitleID.Sunspear],
    section="Settings",
    random_district=False,
    draw_more_settings=_draw_consumables,
    icon=ICON,
)


def main() -> None:
    farm.main()
