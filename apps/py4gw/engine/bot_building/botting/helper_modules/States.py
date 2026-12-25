"""The coroutines behind `bot.States`."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers
    
from typing import TYPE_CHECKING
from typing import Any
from typing import Generator

from .decorators import _yield_step


#region STATES
class _States:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        
    def insert_header_step(self, step_name: str) -> str:
        from py4gw.engine.bot_building.Routines import Routines
        header_name = f"[H]{step_name}_{self._config.get_counter("HEADER_COUNTER")}"
        self._config.FSM.AddYieldRoutineStep(
            name=header_name,
            coroutine_fn=lambda: Routines.Yield.wait(100)
        )
        return header_name
        
    @_yield_step(label="JumpToStepName", counter_key="JUMP_TO_STEP_NAME")
    def jump_to_step_name(self, step_name: str) -> Generator[Any, Any, None]:
        self._config.FSM.pause()
        yield
        self._config.FSM.jump_to_state_by_name(step_name)
        yield
        self._config.FSM.resume()
        yield
