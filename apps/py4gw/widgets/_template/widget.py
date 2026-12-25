"""One line on what this widget does.

Copy this folder to apps/py4gw/widgets, apps/py4gw/widgets/assistants or apps/py4gw/widgets/tools and change widget.json.
"""

import PyImGui


def main() -> None:
    """Runs every frame while the widget is enabled."""
    if PyImGui.begin("My Widget"):
        PyImGui.text("It works.")
    PyImGui.end()
