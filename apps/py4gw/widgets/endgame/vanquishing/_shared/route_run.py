"""Walk recorded route files with a step-list bot: route keywords, consumable upkeep, wipe recovery and looping."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Generator
from types import ModuleType
from typing import Any

import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Pathing import AutoPathing
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.consumables import PCONS
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

UPKEEP_CHECK_MS = 30000
CONSET = (
    (ModelID.Essence_Of_Celerity.value, "Essence_of_Celerity_item_effect"),
    (ModelID.Grail_Of_Might.value, "Grail_of_Might_item_effect"),
    (ModelID.Armor_Of_Salvation.value, "Armor_of_Salvation_item_effect"),
)

Keyword = Callable[[str, Any], bool]


def route_entries(path: Any) -> list[tuple[str, Any]]:
    """The (keyword, value) pairs of a route, whichever of the three formats it was recorded in.

    1. `[(x, y), ...]`
    2. `[{"bless": (x, y), "path": [...]}, ...]`
    3. `[[("path", [...]), ("bless", (x, y)), ("path", [...])], ...]`, which allows a keyword twice
    """
    if not path:
        return []
    if isinstance(path[0], dict):
        return [entry for segment in path for entry in segment.items()]
    if isinstance(path[0], list):
        return [(key, value) for segment in path for key, value in segment]
    return [("path", path)]


def first_coordinate(path: Any) -> tuple[float, float]:
    for key, value in route_entries(path):
        if key in {"path", "literal_path"} and value:
            return value[0][0], value[0][1]
    return 0.0, 0.0


def load_transits(module: ModuleType, name: str) -> tuple[list[int], list[Any]]:
    """The maps between the outpost and the goal. Map id 0 means the path changes map through its own `map` keyword."""
    ids = getattr(module, f"{name}_ids", {})
    map_ids: list[int] = []
    paths: list[Any] = []
    while True:
        number = "" if not map_ids else str(len(map_ids) + 1)
        map_id = ids.get(f"transit_id{number}", 0)
        path = getattr(module, f"{name}_transit_path{number}", None)
        if not map_id and path is None:
            return map_ids, paths
        map_ids.append(map_id or 0)
        paths.append([(0, 0)] if path is None else path)


class RouteRun:
    """One queue of recorded routes. `restart_step` names the step to go back to after a defeat to the outpost."""

    def __init__(self, bot: Botting, restart_step: Callable[[], str]) -> None:
        self.bot = bot
        self.restart_step = restart_step
        self.use_conset = True
        self.use_pcons = True
        self.loops = 0
        self.section: tuple[str, float, float] = ("", 0.0, 0.0)

    def log(self, message: str) -> None:
        self.bot.UI.PrintMessageToConsole(self.bot.bot_name, message)

    # Route steps

    def add_path(self, path: Any, header: str | None = None, own_keyword: Keyword | None = None) -> None:
        """Add the steps of a route. `own_keyword` sees each keyword first and returns True if it handled it."""
        if header:
            self.bot.States.AddHeader(header)
        for key, value in route_entries(path):
            if own_keyword is None or not own_keyword(key, value):
                self._add_keyword(key, value)

    def _add_keyword(self, key: str, value: Any) -> None:
        bot = self.bot
        if key == "path":
            bot.Move.FollowAutoPath(value)
        elif key == "literal_path":
            bot.Move.FollowPath(value)
        elif key == "gadget":
            self.log("Interacting with Gadget.")
            bot.Move.XY(*value)
            bot.Wait.ForTime(1500)
            bot.Move.XYAndInteractGadget(*value)
        elif key == "npc":
            self.log("Interacting with NPC.")
            bot.Move.XY(*value)
            bot.Wait.ForTime(1500)
            bot.Move.XYAndInteractNPC(*value)
        elif key == "dialog":
            self.log("Sending dialog target.")
            bot.Wait.ForTime(500)
            bot.Multibox.SendDialogToTarget(value)
        elif key == "wait":
            self.log("Waiting...")
            bot.Wait.ForTime(value)
        elif key == "map":
            bot.Wait.ForMapToChange(value)
        elif key == "dropbundle":
            self.log("Dropping bundle.")
            bot.UI.Keybinds.DropBundle()
        elif key == "interacttarget":
            self.log(f"Interacting with target {value}.")
            Player.ChangeTarget(value)
            bot.Wait.ForTime(500)
            bot.Multibox.InteractWithTarget()
            bot.Wait.ForTime(5000)
        elif key == "followmodel":
            self._follow_model(*value)
        else:
            self.log(f"Unknown route keyword {key!r}: skipped.")

    def _follow_model(self, model_id: int, follow_range: float, time_ms: int) -> None:
        started: list[float] = []

        def timed_out() -> bool:
            if not started:
                started.append(time.time())
            return (time.time() - started[0]) * 1000 >= time_ms

        self.log(f"Following model {model_id} for {time_ms}ms.")
        self.bot.Move.FollowModel(model_id, follow_range, timed_out)

    def add_section(self, header: str, path: Any, step_name: str) -> None:
        """Add the step that makes `header` the place a shrine wipe walks back to."""
        section = (header, *first_coordinate(path))

        def set_section() -> Generator[None, None, None]:
            self.section = section
            yield

        self.bot.States.AddCustomState(set_section, step_name)

    def add_loop_jump(self, step: str) -> None:
        def jump() -> Generator[None, None, None]:
            self.loops += 1
            ConsoleLog(self.bot.bot_name, f"Back at outpost. Starting loop #{self.loops}. Jumping to: {step}", PySystem.Console.MessageType.Info, True)
            self._jump_to(step, resume=False)
            yield

        self.bot.States.AddCustomState(jump, "DoLoopJump")

    # Consumables

    def add_upkeep(self) -> None:
        if self.use_conset:
            self.bot.States.AddManagedCoroutine("ConsetUpkeep", self._conset_upkeep)
        if self.use_pcons:
            self.bot.States.AddManagedCoroutine("PconsUpkeep", self._pcons_upkeep)

    def stop_upkeep(self) -> None:
        """Stop the upkeep now. To add a step that stops it, use `bot.States.RemoveManagedCoroutine`."""
        self.bot.config.FSM.RemoveManagedCoroutine("ConsetUpkeep")
        self.bot.config.FSM.RemoveManagedCoroutine("PconsUpkeep")

    def _conset_upkeep(self) -> Generator[None, None, None]:
        yield from self._upkeep(CONSET, lambda: self.use_conset)

    def _pcons_upkeep(self) -> Generator[None, None, None]:
        yield from self._upkeep(tuple((item.model_id, item.effect_name) for item in PCONS), lambda: self.use_pcons)

    def _upkeep(self, items: tuple[tuple[int, str], ...], enabled: Callable[[], bool]) -> Generator[None, None, None]:
        while True:
            if enabled() and not Map.IsOutpost():
                for model_id, effect_name in items:
                    effect_id = GLOBAL_CACHE.Skill.GetID(effect_name)
                    yield from self.bot.helpers.Multibox._use_consumable_message((model_id, effect_id, 0, 0))
            yield from Routines.Yield.wait(UPKEEP_CHECK_MS)

    # Wipes

    def on_party_wipe(self) -> None:
        ConsoleLog("on_party_wipe", "event triggered")
        fsm = self.bot.config.FSM
        if fsm.current_state:  # Detaches a movement coroutine that would otherwise keep running.
            fsm.current_state.reset()
        if not fsm.is_paused():
            fsm.pause()
        self.stop_upkeep()
        fsm.AddManagedCoroutine("OnWipe_OPD", self._recover)

    def _recover(self) -> Generator[Any, Any, None]:
        while Agent.IsDead(Player.GetAgentID()):
            yield from self.bot.Wait._coro_for_time(1000)
        yield from Routines.Yield.wait(2000)
        while not Routines.Checks.Map.MapValid():
            yield from Routines.Yield.wait(500)

        if Map.IsOutpost():
            step = self.restart_step()
            ConsoleLog("on_party_wipe", f"Resurrected in outpost. Jumping to: {step}")
            self._jump_to(step)
            return

        step, goal_x, goal_y = self.section
        x, y = Player.GetXY()
        ConsoleLog("on_party_wipe", f"Revived at shrine ({x:.0f}, {y:.0f}). Navigating to section start ({goal_x:.0f}, {goal_y:.0f})")
        way_back = yield from AutoPathing().get_path((x, y, 0), (goal_x, goal_y, 0))
        if way_back:
            yield from Routines.Yield.Movement.FollowPath(
                path_points=[(point[0], point[1]) for point in way_back],
                tolerance=200,
                custom_pause_fn=self.bot.config.pause_on_danger_fn,
            )
        if self.use_conset:
            self.bot.config.FSM.AddManagedCoroutine("ConsetUpkeep", self._conset_upkeep)
        if self.use_pcons:
            self.bot.config.FSM.AddManagedCoroutine("PconsUpkeep", self._pcons_upkeep)
        ConsoleLog("on_party_wipe", f"Jumping to section: {step}")
        self._jump_to(step)

    def _jump_to(self, step: str, resume: bool = True) -> None:
        fsm = self.bot.config.FSM
        if fsm.current_state:
            fsm.current_state.reset()
        fsm.jump_to_state_by_name(step)
        if resume:
            fsm.resume()
