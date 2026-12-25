"""For characters that are still levelling: henchmen, a first bow, profession trainers, starter items, bot artwork."""

from __future__ import annotations

import os
from collections.abc import Collection
from collections.abc import Generator
from collections.abc import Mapping
from typing import Any

import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.ui.imgui.ImGui import ImGui
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Profession
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

TRAINER_MODEL_ID = 201  # every profession trainer in the Great Temple of Balthazar

LONGBOW_DATA = {
    "buy":    [(ModelID.Wood_Plank.value, 10), (ModelID.Feather.value, 5)],
    "pieces": [(11723, [ModelID.Wood_Plank.value, ModelID.Feather.value], [100, 50])],
}


def get_mission_header_step(fsm):
    """Return the [H] header state name for the current state (so we restart the mission, not a sub-step)."""
    if not fsm.current_state or not fsm.states:
        return None
    try:
        idx = fsm.states.index(fsm.current_state)
    except ValueError:
        return None
    for i in range(idx, -1, -1):
        if fsm.states[i].name.startswith("[H]"):
            return fsm.states[i].name
    return None


def ConfigurePacifistEnv(bot: Botting) -> None:
    bot.Templates.Pacifist()


def AddHenchies():
    for i in range(1, 8):
        GLOBAL_CACHE.Party.Henchmen.AddHenchman(i)
        yield from Routines.Yield.wait(250)


def ReturnToOutpost():
    yield from Routines.Yield.wait(4000)
    is_map_ready = Map.IsMapReady()
    is_party_loaded = GLOBAL_CACHE.Party.IsPartyLoaded()
    is_explorable = Map.IsExplorable()
    is_party_defeated = GLOBAL_CACHE.Party.IsPartyDefeated()

    if is_map_ready and is_party_loaded and is_explorable and is_party_defeated:
        GLOBAL_CACHE.Party.ReturnToOutpost()
        yield from Routines.Yield.wait(4000)


def BuyLongbowMaterials():
    for mat, count in LONGBOW_DATA["buy"]:
        for _ in range(count):
            yield from Routines.Yield.Merchant.BuyMaterial(mat)


def DoCraftLongbow(bot: Botting):
    for weapon_id, mats, qtys in LONGBOW_DATA["pieces"]:
        result = yield from Routines.Yield.Items.CraftItem(weapon_id, 5000, mats, qtys)
        if not result:
            ConsoleLog("DoCraftWeapon", f"Failed to craft weapon ({weapon_id}).", PySystem.Console.MessageType.Error)
            bot.helpers.Events.on_unmanaged_fail()
            return False
        yield
        result = yield from Routines.Yield.Items.EquipItem(weapon_id)
        if not result:
            ConsoleLog("DoCraftWeapon", f"Failed to equip weapon ({weapon_id}).", PySystem.Console.MessageType.Error)
            bot.helpers.Events.on_unmanaged_fail()
            return False
        yield
    return True


def AddHenchmenLA():
    party_size = Map.GetMaxPartySize()

    henchmen_list = []
    if party_size <= 4:
        henchmen_list.extend([2, 3, 1])
    elif Map.GetMapID() == Map.GetMapIDByName("Lions Arch"):
        henchmen_list.extend([7, 2, 5, 3, 1])
    elif Map.GetMapID() == Map.GetMapIDByName("Ascalon City"):
        henchmen_list.extend([2, 3, 1])
    else:
        henchmen_list.extend([2,8,6,7,3,5,1])

    # Add all henchmen quickly
    for henchman_id in henchmen_list:
        GLOBAL_CACHE.Party.Henchmen.AddHenchman(henchman_id)
        ConsoleLog("addhenchman",f"Added Henchman: {henchman_id}", log=False)

    # Single wait for all henchmen to join
    yield from Routines.Yield.wait(1000)


def trainer_dialogs(primary: str, already_unlocked: Collection[str] = ()) -> list[int]:
    """The dialogs that unlock each other profession at the trainers in the Great Temple of Balthazar."""
    skip = {primary, "_None", *already_unlocked}
    return [profession.value << 8 | 0x84 for profession in Profession if profession.name not in skip]


def destroy_starter_items(
    armor_by_profession: Mapping[str, Collection[int]], other_items: Collection[int]
) -> Generator[Any, Any, None]:
    """Destroy the armor this character started with, and other starting items it has no use for."""
    primary, _ = Agent.GetProfessionNames(Player.GetAgentID())
    for model_id in (*armor_by_profession.get(primary, ()), *other_items):
        yield from Routines.Yield.Items.DestroyItem(model_id)


def draw_leveler_art(file_name: str, last_levels: tuple[int, int, int], width: float = 96.0) -> None:
    """Draw the quarter of the picture that matches the character's level. `last_levels` ends the first three."""
    level = Agent.GetLevel(Player.GetAgentID())
    quarter = sum(level > last for last in last_levels) / 4
    ImGui.DrawTextureExtended(
        texture_path=os.path.join(
            PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "hearts_of_the_north", file_name
        ),
        size=(width, width),
        uv0=(quarter, 0.0),
        uv1=(quarter + 0.25, 1.0),
        tint=(255, 255, 255, 255),
        border_color=(0, 0, 0, 0),
    )
