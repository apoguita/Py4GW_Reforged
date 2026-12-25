"""Send the dialogs of campaign quests, picked from tabs with notes."""

from typing import Any

import PyImGui

from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Player import Player
from py4gw.widgets.campaigns.any_campaign.quests.dialog_sender import factions
from py4gw.widgets.campaigns.any_campaign.quests.dialog_sender import nightfall

CAMPAIGNS: dict[str, dict[str, dict[str, Any]]] = {
    "Factions": factions.DIALOG_GROUPS,
    "Nightfall": nightfall.DIALOG_GROUPS,
}
TABS_PER_ROW = 5


def draw_group(group: dict[str, Any]) -> None:
    for dialog_id, label in group.get("dialogs", []):
        if PyImGui.button(f"{label} [0x{dialog_id:X}]"):
            Player.SendDialog(dialog_id)
    if note := group.get("note"):
        PyImGui.spacing()
        PyImGui.text_wrapped(f"Note: {note}")


def draw_campaign(groups: dict[str, dict[str, Any]]) -> None:
    names = list(groups)
    for start in range(0, len(names), TABS_PER_ROW):
        PyImGui.separator()
        if PyImGui.begin_tab_bar(f"quests_{start}"):
            for name in names[start : start + TABS_PER_ROW]:
                if PyImGui.begin_tab_item(name):
                    draw_group(groups[name])
                    PyImGui.end_tab_item()
            PyImGui.end_tab_bar()


def main() -> None:
    if not (Routines.Checks.Map.IsMapReady() and Routines.Checks.Party.IsPartyLoaded()):
        return
    if PyImGui.begin("Quest Dialogs", PyImGui.WindowFlags.AlwaysAutoResize):
        if PyImGui.begin_tab_bar("campaigns"):
            for campaign, groups in CAMPAIGNS.items():
                if PyImGui.begin_tab_item(campaign):
                    draw_campaign(groups)
                    PyImGui.end_tab_item()
            PyImGui.end_tab_bar()
    PyImGui.end()
