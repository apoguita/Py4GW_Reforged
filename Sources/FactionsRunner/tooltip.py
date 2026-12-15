"""The hover tooltip every Factions mission widget shows (the widget's `tooltip()` calls `draw`).

Each mission module keeps a `NOTES: MissionNotes`, the port of its GwAu3 `Missions/Notes.ini` entry plus what a
user needs before pressing Start: where it starts, what the party needs, the mission's own rules, and how far
it's been tested.
"""
from __future__ import annotations

from dataclasses import dataclass

import PyImGui

from Py4GWCoreLib import ImGui

_TITLE: tuple[float, float, float, float] = (1.0, 200 / 255, 100 / 255, 1.0)  # the gold other widgets use
_WIDTH = 560.0
CREDITS: tuple[str, ...] = (
    "Ported by ig354sell",
    "From the GwAu3 ZaishenRunner / LegendaryGuardian mission scripts",
)


@dataclass(frozen=True)
class MissionNotes:
    description: str  # what the widget plays, one short paragraph
    requirements: tuple[str, ...]  # before Start: outpost, party, builds, quests, Hard Mode
    notes: tuple[str, ...] = ()  # the mission's own rules and the port's known gaps
    status: tuple[str, ...] = ()  # live runs per mode ("Normal Mode: ...")


def _section(title: str, lines: tuple[str, ...]) -> None:
    if not lines:
        return
    PyImGui.spacing()
    PyImGui.text_colored(title, _TITLE)
    for line in lines:
        # bullet_text doesn't wrap: a bullet then wrapped text keeps long notes inside the fixed width
        PyImGui.bullet()
        PyImGui.text_wrapped(line)


def draw(name: str, notes: MissionNotes) -> None:
    PyImGui.set_next_window_size((_WIDTH, 0))
    PyImGui.begin_tooltip()

    ImGui.push_font("Regular", 20)
    PyImGui.text_colored(name, _TITLE)
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    PyImGui.text_wrapped(notes.description)
    _section("Requirements:", notes.requirements)
    _section("Notes:", notes.notes)
    _section("Tested:", notes.status)

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()
    PyImGui.text_colored("Credits:", _TITLE)
    for line in CREDITS:
        PyImGui.bullet_text(line)

    PyImGui.end_tooltip()
