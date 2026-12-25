"""Camera-smoothing controller and profiled native callback."""

from typing import Optional

from py4gw.engine.game.Camera import Camera
from py4gw.engine.systems.system_settings.frame_controller import FrameController

from . import persistence


class CameraSmoothingController(FrameController):
    """Own the persisted toggle and execute the original camera update from a native callback."""

    CALLBACK_NAME = "DisableCameraSmoothing"

    def __init__(self) -> None:
        self.config = persistence.load()

    def set_disabled(self, disabled: bool) -> None:
        self.config.disable_smoothing = bool(disabled)
        persistence.save(self.config)

    def reload_account_settings(self) -> bool:
        self.config = persistence.load()
        return True

    def _apply(self) -> None:
        if not self.config.disable_smoothing:
            return
        try:
            position = Camera.GetCameraPositionToGo()
            Camera.SetCameraPosition(position[0], position[1], position[2])
        except Exception as exc:
            self.log("camera update error: %s" % exc)


_controller: Optional[CameraSmoothingController] = None


def get_controller() -> CameraSmoothingController:
    """Return the process-wide camera-smoothing controller."""

    global _controller
    if _controller is None:
        _controller = CameraSmoothingController()
    return _controller
