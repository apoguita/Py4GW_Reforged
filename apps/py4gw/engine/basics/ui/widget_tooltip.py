"""The tooltip of a widget in the launch bar and the widget explorer. Its text comes from `widget.json`."""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Sequence

import PyImGui

from py4gw.engine.basics.ui.imgui.wrapper import ImGui

_GOLD = (1.0, 200 / 255, 100 / 255, 1.0)
_WIDTH = 560.0


def draw_widget_tooltip(name: str, description: str, details: Mapping[str, Sequence[str]]) -> None:
    """``details`` maps a heading, such as "Features", to its bullet points."""
    PyImGui.set_next_window_size((_WIDTH, 0))
    PyImGui.begin_tooltip()
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored(name, _GOLD)
    ImGui.pop_font()
    PyImGui.separator()
    PyImGui.text_wrapped(description)
    for heading, points in details.items():
        if not points:
            continue
        PyImGui.spacing()
        PyImGui.text_colored(f"{heading}:", _GOLD)
        for point in points:
            # `bullet_text` does not wrap.
            PyImGui.bullet()
            PyImGui.text_wrapped(point)
    PyImGui.end_tooltip()
