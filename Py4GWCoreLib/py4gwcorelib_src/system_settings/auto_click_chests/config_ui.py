"""System Settings UI for auto-click-chests, drawn inside the "Auto-open locked chests" section."""

import PyImGui

from . import model
from .controller import AutoClickChestsController
from .controller import get_controller


def _draw(controller: AutoClickChestsController) -> None:
    config = controller.config
    enabled = PyImGui.checkbox("Click unopened chests nearby##auto_click_chests_enabled", config.enabled)
    if enabled != config.enabled:
        controller.set_enabled(enabled)

    _draw_range(controller)

    pause_bots = PyImGui.checkbox("Pause a running bot while opening##auto_click_chests_pause", config.pause_bots)
    if pause_bots != config.pause_bots:
        controller.set_pause_bots(pause_bots)

    PyImGui.text_wrapped(
        "Clicks each chest in range once per map, in explorable areas only, when no enemy is in "
        "earshot and you carry a lockpick or key the listener may use. A running bot is paused "
        "while the character walks to and opens the chest, then resumed; an enemy coming into "
        "earshot resumes it at once."
    )


# Set when the user picks "Custom", so the slider stays shown even on a value that matches a
# named range; cleared when a named range is picked.
_custom_range = False


def _draw_range(controller: AutoClickChestsController) -> None:
    global _custom_range

    config = controller.config
    labels = ["%s (%d)" % (name, value) for name, value in model.RANGE_PRESETS] + ["Custom"]
    custom_index = len(model.RANGE_PRESETS)
    current = custom_index
    if not _custom_range:
        for index, (_, value) in enumerate(model.RANGE_PRESETS):
            if value == config.max_range:
                current = index
                break
    picked = PyImGui.combo("Range##auto_click_chests_range_preset", current, labels)
    if picked != current:
        _custom_range = picked == custom_index
        if not _custom_range:
            controller.set_max_range(model.RANGE_PRESETS[picked][1])
    if picked == custom_index:
        max_range = PyImGui.slider_int(
            "Custom range##auto_click_chests_range", config.max_range, model.RANGE_MIN, model.RANGE_MAX
        )
        if max_range != config.max_range:
            controller.set_max_range(max_range)


def draw_options() -> None:
    """Draw the auto-click options; called from the auto-open listener section."""
    _draw(get_controller())
