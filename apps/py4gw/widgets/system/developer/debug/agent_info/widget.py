"""A window with everything the client knows about the agents around the player."""

import PyImGui

from py4gw.engine.bot_building.Routines import Routines
from py4gw.widgets.system.developer._shared.agent_viewer import draw_agents_view


def main() -> None:
    if not Routines.Checks.Map.MapValid():
        return
    if PyImGui.begin("Agent Info Viewer", PyImGui.WindowFlags.AlwaysAutoResize):
        draw_agents_view()
    PyImGui.end()
