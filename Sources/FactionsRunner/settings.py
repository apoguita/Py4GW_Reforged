"""The Factions runner's "Mission Options" tab: LegendaryGuardian's mission options, saved per account.

Shared by every Factions mission widget (and the storyline runner later), so the
choices are made once. Defaults are LegendaryGuardian's (`LG_Settings.au3`).
Loot is not here: HeroAI picks up by the account's shared loot filter.
"""
from __future__ import annotations

import PyImGui

from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings

from .consumables import Options

SETTINGS_FILE = "Widgets/Automation/Bots/Missions/Factions/FactionsRunner.ini"
SECTION = "Missions"

# (key in the ini, label, tooltip) for each consumable/chest option, in LegendaryGuardian's order
_OPTION_ROWS: tuple[tuple[str, str, str], ...] = (
    ("conset", "Conset (armor, grail, essence)",
     "A Heroes' Trifecta while there's one in the bags, else Essence of Celerity, Armor of Salvation and "
     "Grail of Might; put back on when they run out."),
    ("pcons", "Pcons (candy corn, cupcake, ...)",
     "An Empowering Feast while there's one in the bags, else the separate pcons it holds; Drake Kabob and "
     "Pahnai Salad either way."),
    ("summons", "Summons",
     "A summoning stone when no summon is alive and there's no Summoning Sickness; tried again every 2 min."),
    ("birds_eye", "Bird's Eye Compass", "Once per map (the infinite one first)."),
    ("dp_removal", "Death penalty consumables",
     "Eaten while morale is below -15%, one kind at a time in LegendaryGuardian's order."),
    ("res_scrolls", "Res scrolls in missions",
     "HeroAI reads one when party members are dead, fewer than 4 foes are near and nobody standing has a res "
     "skill; the bot walks into earshot of the dead first. Turns this account's HeroAI resurrection scroll on "
     "or off."),
    ("open_chests", "Open chests", "Chests within 1450 of each waypoint, with a lockpick."),
)


def _doc() -> Settings:
    return Settings(SETTINGS_FILE, "account")


def hard_mode() -> bool:
    return _doc().get_bool(SECTION, "hard_mode", True)


def tries() -> int:
    """Goes per mission before giving up (0: each mission's own)."""
    return max(0, _doc().get_int(SECTION, "tries", 0))


def options() -> Options:
    doc = _doc()
    return Options(**{key: doc.get_bool(SECTION, key, False) for key, _, _ in _OPTION_ROWS})


def _tooltip(text: str) -> None:
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip(text)


def draw_tab() -> None:
    """The "Mission Options" tab (BottingTree has its own "Settings" tab; the same label is an ImGui ID clash).
    Changes are saved at once; the widget puts the consumable options on the tree as they change."""
    doc = _doc()
    PyImGui.text_wrapped("Saved for this account. Consumables, res scrolls and chests apply at once; "
                         "Hard mode and tries from the next start.")

    PyImGui.separator_text("Difficulty")
    doc.set_bool(SECTION, "hard_mode", PyImGui.checkbox("Hard mode", hard_mode()))
    _tooltip("A mission whose Hard Mode isn't unlocked is skipped, as in LegendaryGuardian.")
    doc.set_int(SECTION, "tries", max(0, PyImGui.input_int("Tries per mission", tries())))
    _tooltip("0: each mission's own number of goes.")

    PyImGui.separator_text("Consumables and chests")
    for key, label, tip in _OPTION_ROWS:
        doc.set_bool(SECTION, key, PyImGui.checkbox(label, doc.get_bool(SECTION, key, False)))
        _tooltip(tip)

    PyImGui.separator_text("Loot")
    PyImGui.text_wrapped("Looting uses the account's shared loot filter (Py4GW settings), as every other bot does.")
