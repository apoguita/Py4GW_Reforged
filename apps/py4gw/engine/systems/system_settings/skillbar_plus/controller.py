"""Skillbar+ controller and native callback registration."""

from typing import Optional

from py4gw.engine.systems.system_settings.frame_controller import FrameController

from . import persistence
from .runtime import SkillbarPlusRuntime


class SkillbarPlusController(FrameController):
    """Own persisted settings, transient autocast slots, and the callback-driven runtime."""

    CALLBACK_NAME = "SkillbarPlus"
    WHEN = "draw"

    def __init__(self) -> None:
        self.config = persistence.load()
        self.autocast_slots: list[bool] = [False] * 8
        self.runtime = SkillbarPlusRuntime(self.config, self.autocast_slots)

    def set_option(self, key: str, value: object) -> None:
        if not hasattr(self.config, key):
            raise AttributeError("Unknown Skillbar+ option: %s" % key)
        setattr(self.config, key, value)
        persistence.save(self.config)

    def reload_account_settings(self) -> bool:
        self.config = persistence.load()
        self.runtime = SkillbarPlusRuntime(self.config, self.autocast_slots)
        return True

    def reset_autocast_slots(self) -> None:
        self.autocast_slots[:] = [False] * 8

    def _apply(self) -> None:
        self.runtime.draw()


_controller: Optional[SkillbarPlusController] = None


def get_controller() -> SkillbarPlusController:
    """Return the process-wide Skillbar+ controller."""

    global _controller
    if _controller is None:
        _controller = SkillbarPlusController()
    return _controller
