"""Click unopened chests near the player so the locked-chest listener can open them."""

from .controller import AutoClickChestsController
from .controller import get_controller

__all__ = ["AutoClickChestsController", "get_controller"]
