"""Loop checks shared by the solo material farmers."""

from __future__ import annotations

import math

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines


def load_skill_bar(bot: Botting):
    yield from bot.config.build_handler.LoadSkillBar()


def is_within_tolerance(pos1, pos2, tolerance=50):
    dx = pos1[0] - pos2[0]
    dy = pos1[1] - pos2[1]
    distance = math.hypot(dx, dy)  # sqrt(dx^2 + dy^2)
    return distance <= tolerance


def is_normal_reset_in_progress(bot_instance: Botting) -> bool:
    current_state = bot_instance.config.FSM.current_state
    return bool(current_state and current_state.name == "Reset Run")


def wait_for_condition(condition, timeout_ms: int, step_ms: int = 100) -> bool:
    elapsed = 0
    while elapsed < timeout_ms:
        if condition():
            return True
        yield from Routines.Yield.wait(step_ms)
        elapsed += step_ms
    return condition()
