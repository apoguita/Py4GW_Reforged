"""The hover text of a scripted mission, drawn from its `NOTES`.

Each mission's `script.py` keeps a `NOTES: MissionNotes`, the port of its GwAu3 `Missions/Notes.ini` entry plus what a
user needs before pressing Start: where it starts, what the party needs, the mission's own rules, and how far
it's been tested.
"""
from __future__ import annotations

from dataclasses import dataclass

from py4gw.engine.basics.ui.widget_tooltip import draw_widget_tooltip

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


def draw(name: str, notes: MissionNotes) -> None:
    details = {
        "Requirements": notes.requirements,
        "Notes": notes.notes,
        "Tested": notes.status,
        "Credits": CREDITS,
    }
    draw_widget_tooltip(name, notes.description, details)
