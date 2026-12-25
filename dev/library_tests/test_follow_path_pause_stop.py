from __future__ import annotations

import ast
import sys
import unittest
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS
from typing import Any
from typing import Callable
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def constant(value: Any) -> Callable[..., Any]:
    def result(*args: Any, **kwargs: Any) -> Any:
        return value

    return result


def load(relative: str, name: str, scope: dict[str, Any]) -> Any:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig"))
    node = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name
    )
    if isinstance(node, ast.FunctionDef):
        node.decorator_list = []
    exec(
        compile(
            ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])),
            relative,
            "exec",
        ),
        scope,
    )
    return scope[name]


class PauseStopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.moves: list[tuple[float, float]] = []
        self.pressed: list[int] = []
        self.held: set[int] = set()
        self.queue: list[Callable[[], None]] = []
        self.state = NS(paused=False, xy=(0.0, 0.0), map_id=1)

        def move(x: float, y: float) -> None:
            self.moves.append((x, y))

        def press(key: int, frame: int) -> None:
            self.pressed.append(key)

            def down() -> None:
                self.held.add(key)
                self.queue.append(lambda: self.held.discard(key))

            self.queue.append(down)

        def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
            return abs(a[0] - b[0])

        def wait(delay: int) -> Any:
            yield delay

        checks = NS(
            Map=NS(MapValid=constant(True)), Party=NS(IsPartyWiped=constant(False))
        )
        self.scope: dict[str, Any] = {
            "__name__": "offline_owner",
            "__package__": "py4gw.engine.bot_building.steps.coroutines",
            "Player": NS(
                GetXY=lambda: self.state.xy, GetAgentID=constant(1), Move=move
            ),
            "Agent": NS(IsValid=constant(True), IsCasting=constant(False)),
            "Utils": NS(Distance=distance, GetBaseTimestamp=constant(0)),
            "GLOBAL_CACHE": NS(Party=NS(IsPartyDefeated=constant(False))),
            "ConsoleLog": constant(None),
            "Console": NS(MessageType=NS(Info=0, Debug=0, Warning=0)),
            "ControlAction": NS(ControlAction_MoveBackward=NS(value=123)),
            "wait": wait,
            "PyUIManager": NS(UIManager=NS(key_press=press)),
        }
        keypress = load("apps/py4gw/engine/game/UIManager.py", "Keypress", self.scope)
        ui = NS(Keypress=keypress)
        modules: dict[str, Any] = {
            **{name: ModuleType(name) for name in (
                "py4gw", "py4gw.engine.game", "py4gw.engine.systems", "py4gw.engine.systems.game_checks")},
            "py4gw.engine.systems.game_checks.Checks": NS(Checks=checks),
            "py4gw.engine.game.Pathing": NS(AutoPathing=object),
            "py4gw.engine.game.Map": NS(
                Map=NS(
                    GetMapID=lambda: self.state.map_id, IsInCinematic=constant(False)
                )
            ),
            "py4gw.engine.game.UIManager": NS(UIManager=ui),
        }
        context = patch.dict(sys.modules, modules)
        context.start()
        self.addCleanup(context.stop)
        self.scope["Sequence"] = Sequence
        load("apps/py4gw/engine/bot_building/steps/coroutines/movement.py", "resume_index", self.scope)
        self.movement = load(
            "apps/py4gw/engine/bot_building/steps/coroutines/movement.py", "Movement", self.scope
        )
        self.scope["Movement"] = self.movement

    def pump(self) -> None:
        current, self.queue = self.queue, []
        for command in current:
            command()

    def route(self) -> Any:
        return self.movement.FollowPath(
            [(400.0, 0.0)],
            custom_pause_fn=lambda: self.state.paused,
            stop_on_party_wipe=False,
            autopath=False,
        )

    def test_real_generator_stops_once_then_resumes(self) -> None:
        route = self.route()
        next(route)
        self.assertEqual(self.moves, [(400.0, 0.0)])
        self.state.paused = True
        next(route)
        self.assertEqual(self.pressed, [123])
        self.pump()
        self.pump()
        next(route)
        next(route)
        self.assertEqual(self.pressed, [123], "same pause must not repeat stop input")
        self.assertEqual(self.moves, [(400.0, 0.0)])
        self.state.paused = False
        next(route)
        self.assertEqual(self.moves[-1], (400.0, 0.0))
        self.state.paused = True
        next(route)
        self.assertEqual(self.pressed, [123, 123], "a new pause must stop again")
        route.close()
        self.pump()
        self.pump()
        self.assertEqual(self.held, set())

    def test_stop_releases_without_any_further_generator_tick(self) -> None:
        for finish in [False, True]:
            with self.subTest(close=finish):
                stop = self.movement.StopMovement()
                next(stop)
                self.pump()
                self.assertEqual(self.held, {123})
                if finish:
                    stop.close()
                self.pump()
                self.assertEqual(
                    self.held,
                    set(),
                    "native release must not depend on Python resumption",
                )
                stop.close()

    def test_cancel_follow_path_during_stop_still_releases(self) -> None:
        route = self.route()
        next(route)
        self.state.paused = True
        next(route)
        self.pump()
        route.close()
        self.pump()
        self.assertEqual(self.held, set())

    def test_map_change_during_pause_does_not_leave_input_held(self) -> None:
        self.scope["ActionQueueManager"] = constant(NS(ResetAllQueues=constant(None)))
        route = self.route()
        next(route)
        self.state.paused = True
        next(route)
        self.state.map_id = 2
        with self.assertRaises(StopIteration):
            next(route)
        self.pump()
        self.pump()
        self.assertEqual(self.held, set())
        self.assertEqual(self.moves, [(400.0, 0.0)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
