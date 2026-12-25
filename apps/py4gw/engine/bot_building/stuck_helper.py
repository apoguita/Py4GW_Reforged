"""Notice that a runner is stuck and run a handler that frees it."""

from collections.abc import Iterable
from typing import Any
from typing import Callable
from typing import NotRequired
from typing import Tuple
from typing import TypedDict

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player

StuckHandler = Tuple[str, Callable[..., bool], Callable[..., Any]]

class StuckHelperConfig(TypedDict):
    custom_scenarios: NotRequired[Iterable[StuckHandler]]
    log_enabled: NotRequired[bool]
    stuck_interval_ms: NotRequired[int]
    movement_check_interval_ms: NotRequired[int]
    movement_timeout_ms: NotRequired[int]
    movement_timeout_handler: NotRequired[Callable[..., Any]]
    movement_not_moved_distance: NotRequired[int]

default_config: StuckHelperConfig = {
    "custom_scenarios": [],
    "log_enabled": True,
    "stuck_interval_ms": 5000,
    "movement_check_interval_ms": 3000,
    "movement_timeout_ms": 45000,
    "movement_timeout_handler": lambda: None,
    "movement_not_moved_distance": 300
}

class StuckHelper:
    def __init__(self, config: StuckHelperConfig = default_config) -> None:
        self.name = "StuckHelper"

        # Config
        self.custom_scenarios = config.get("custom_scenarios", [])
        self.log_enabled = config.get("log_enabled", True)
        self.STUCK_INTERVAL = config.get("stuck_interval_ms", 5000)
        self.MOVEMENT_INTERVAL = config.get("movement_check_interval_ms", 3000)
        self.MOVEMENT_TIMEOUT = config.get("movement_timeout_ms", 45000)
        self.movement_timeout_handler = config.get("movement_timeout_handler", lambda: None)
        self.MOVEMENT_NOT_MOVED_DISTANCE = config.get("movement_not_moved_distance", 300)

        # state
        self.prev_pos = (0, 0)
        self.movement_stuck_time = 0
        self.is_active = True

        # Timers
        self.stuck_timer = ThrottledTimer(self.STUCK_INTERVAL)
        self.stuck_timer.Start()
        self.movement_timer = ThrottledTimer(self.MOVEMENT_INTERVAL)
        self.movement_timer.Start()

    def __name__(self) -> str:
        return "StuckHelper"

    # Private handlers for top-level checks (each is a generator so we can `yield from` them)
    def _check_map_valid(self):
        if not Routines.Checks.Map.MapValid():
            ConsoleLog(self.name, "Map is not valid, halting...", PySystem.Console.MessageType.Debug, self.log_enabled)
            yield from Routines.Yield.wait(1000)

        # If map is valid this generator simply completes without yielding.
        return None

    def _check_player_dead(self):
        if Agent.IsDead(Player.GetAgentID()):
            ConsoleLog(self.name, "Player is dead, waiting...", PySystem.Console.MessageType.Debug, self.log_enabled)
            yield from Routines.Yield.wait(1000)
        # Generator completes (returns None) when player is alive
        return None

    def _handle_movement_timeout(self):
        if self.movement_stuck_time >= self.MOVEMENT_TIMEOUT:
            ConsoleLog(self.name, "Movement timeout exceeded, executing movement timeout handler...", PySystem.Console.MessageType.Debug, self.log_enabled)
            result = self.movement_timeout_handler()

            # If result is an iterable (but not a string/bytes), yield from it.
            if isinstance(result, Iterable):
                yield from result

            else:
                yield

            self.movement_stuck_time = 0  # Reset counter after handling
            self.is_active = False  # Optionally stop the helper after timeout handling


    def _scheduled_stuck_command(self):
        if self.stuck_timer.IsExpired():
            ConsoleLog(self.name, "Stuck timer expired, issuing scheduled stuck command...", PySystem.Console.MessageType.Debug, self.log_enabled)
            Player.SendChatCommand("stuck")
            self.stuck_timer.Reset()

        yield None

    def _scheduled_movement_check(self):
        if self.movement_timer.IsExpired():
            current_player_pos = Player.GetXY()
            ConsoleLog(self.name, f"Checking movement. Old pos: {self.prev_pos}, Current pos: {current_player_pos}", PySystem.Console.MessageType.Debug, self.log_enabled)

            # Check if player has not moved significantly
            if Utils.Distance(current_player_pos, self.prev_pos) < self.MOVEMENT_NOT_MOVED_DISTANCE:
                self.movement_stuck_time += self.MOVEMENT_INTERVAL
                ConsoleLog(self.name, f"No significant movement detected. Bot has been stuck for: {self.movement_stuck_time}ms", PySystem.Console.MessageType.Debug, self.log_enabled)
            else:
                self.movement_stuck_time = 0  # Reset counter if moved
                ConsoleLog(self.name, "Significant movement detected, resetting stuck counter.", PySystem.Console.MessageType.Debug, self.log_enabled)

            self.prev_pos = current_player_pos
            self.movement_timer.Reset()

        yield None

    def _handle_custom_scenarios(self):
        for (handler_name, condition_fn, handler) in self.custom_scenarios:
            if condition_fn():
                ConsoleLog(self.name, f"Executing stuck handler: {handler_name}", PySystem.Console.MessageType.Debug, self.log_enabled)
                result = handler()

                # if handler returns a generator/iterable, yield from it; otherwise yield the result
                if isinstance(result, Iterable):
                    yield from result

                else:
                    yield None

                # Break after handling one scenario to avoid multiple handlers in one cycle
                self.is_active = False  # Optionally stop the helper after timeout handling
                break
        yield None


    def Run(self):
        ConsoleLog(self.name, "Starting StuckHelper...", PySystem.Console.MessageType.Debug, self.log_enabled)
        
        # Main lop which checks for stuck conditions in order of priority
        # Assuming the custom scenarios have priority over the base checks
        while self.is_active:
            yield from self._check_map_valid()
            yield from self._check_player_dead()
            yield from self._handle_custom_scenarios()
            yield from self._handle_movement_timeout()
            yield from self._scheduled_stuck_command()
            yield from self._scheduled_movement_check()
            yield  # Yield to allow other routines to run in case none of the above yielded anything


    def Toggle(self, enable: bool) -> None:
        self.is_active = enable
        ConsoleLog(self.name, f"StuckHelper {'activated' if enable else 'deactivated'}.", PySystem.Console.MessageType.Debug, self.log_enabled)
