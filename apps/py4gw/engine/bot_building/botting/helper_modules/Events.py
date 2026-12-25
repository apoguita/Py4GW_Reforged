"""What `bot.Events` runs by default."""

from typing import TYPE_CHECKING
from typing import Callable
from typing import Optional

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers


# region EVENTS
class _Events:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        self._custom_unmanaged_fail: Optional[Callable[[], bool]] = None
        
    def set_on_unmanaged_fail(self, fn: Optional[Callable[[], bool]]) -> None:
        """Set a custom function to be called on unmanaged fail.
        
        The function should return True if the bot should stop, False to continue.
        If None is provided, the default behavior will be used (stop the bot).
        """
        self._custom_unmanaged_fail = fn
        
    def reset_on_unmanaged_fail(self) -> None:
        """Reset to the default unmanaged fail behavior."""
        self._custom_unmanaged_fail = None

    def on_unmanaged_fail(self):
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog

        def _stop_with_reason(reason: str) -> None:
            owner = getattr(self.parent, "_modular_owner", None)
            if owner is not None:
                try:
                    owner.record_diagnostics_event(
                        "unmanaged_fail",
                        message=reason,
                        autostart_session=True,
                    )
                except Exception:
                    pass
                try:
                    owner.stop(reason=reason)
                    return
                except Exception:
                    pass
            self.parent.Stop()

        result = True
        if self._custom_unmanaged_fail:
            result =  self._custom_unmanaged_fail()
            result = result if result is not None else True

        if result:
            ConsoleLog("On Unmanaged Fail", "there was an unmanaged failure, stopping bot.", Console.MessageType.Error)
            _stop_with_reason("On Unmanaged Fail")
            return True
        
    def default_on_unmanaged_fail(self) -> bool:
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog

        def _stop_with_reason(reason: str) -> None:
            owner = getattr(self.parent, "_modular_owner", None)
            if owner is not None:
                try:
                    owner.record_diagnostics_event(
                        "unmanaged_fail",
                        message=reason,
                        autostart_session=True,
                    )
                except Exception:
                    pass
                try:
                    owner.stop(reason=reason)
                    return
                except Exception:
                    pass
            self.parent.Stop()

        ConsoleLog("On Unmanaged Fail", "there was an unmanaged failure, stopping bot.", Console.MessageType.Error)
        _stop_with_reason("On Unmanaged Fail")
        return True
    
    
