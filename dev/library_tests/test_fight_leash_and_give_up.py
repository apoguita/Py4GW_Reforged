"""BottingTree FightLeashService and ClearEnemiesInArea's give-up, run from their real source.

Each function is compiled out of its library file and run against a minimal BehaviorTree
stand-in, with stub modules for the game calls it imports.
"""

from __future__ import annotations

import ast
import enum
import math
import sys
import time
import types
import unittest
from pathlib import Path
from typing import Any
from typing import Callable
from unittest import mock

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
SERVICES = ROOT / "apps" / "py4gw" / "engine" / "bot_building" / "botting_tree" / "services.py"
AGENTS = ROOT / "apps" / "py4gw" / "engine" / "bot_building" / "steps" / "behaviour_trees" / "agents.py"


class NodeState(enum.Enum):
    RUNNING = 0
    SUCCESS = 1
    FAILURE = 2


class FakeBehaviorTree:
    """Just enough of BehaviorTree: one action/condition root ticked against a shared blackboard."""

    NodeState = NodeState

    class Node:
        @staticmethod
        def _normalize_state(state: Any) -> Any:
            return state

    class ActionNode:
        def __init__(self, name: str = "", action_fn: Callable[..., Any] | None = None, aftercast_ms: int = 0) -> None:
            self.fn = action_fn

    class ConditionNode:
        def __init__(self, name: str = "", condition_fn: Callable[..., Any] | None = None) -> None:
            self.fn = condition_fn

    def __init__(self, root: Any) -> None:
        self.root = root
        self.blackboard: dict[str, Any] = {}

    def tick(self) -> Any:
        return self.root.fn(types.SimpleNamespace(blackboard=self.blackboard))

    def reset(self) -> None:
        pass


def _function(path: Path, name: str, package: str, namespace: dict[str, Any]) -> Callable[..., Any]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace.update({"__package__": package, "__name__": f"{package}._under_test"})
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


def _mod(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


# ---------------------------------------------------------------------------
# Fight leash
# ---------------------------------------------------------------------------

class LeashWorld:
    player = (0.0, 0.0)
    explorable = True
    dead = False
    moves: list[tuple[float, float]] = []
    logs: list[str] = []


class FakeMoveTree(FakeBehaviorTree):
    def __init__(self, x: float, y: float) -> None:
        super().__init__(None)
        LeashWorld.moves.append((x, y))

    def tick(self) -> Any:
        return NodeState.RUNNING


_console = types.SimpleNamespace(
    Log=lambda sender, message, message_type=0: LeashWorld.logs.append(message),
    MessageType=types.SimpleNamespace(Info=0, Warning=1),
)
_leash_stubs = {
    "py4gw": _mod("py4gw"),
    "py4gw.engine.bot_building.botting_tree": _mod("py4gw.engine.bot_building.botting_tree"),
    "py4gw.engine.game.Map": _mod("py4gw.engine.game.Map", Map=types.SimpleNamespace(IsExplorable=lambda: LeashWorld.explorable)),
    "py4gw.engine.game.Player": _mod("py4gw.engine.game.Player", Player=types.SimpleNamespace(GetXY=lambda: LeashWorld.player)),
    "py4gw.engine.bot_building.steps": _mod("py4gw.engine.bot_building.steps"),
    "py4gw.engine.bot_building.steps.behaviour_trees": _mod("py4gw.engine.bot_building.steps.behaviour_trees"),
    "py4gw.engine.bot_building.steps.behaviour_trees.movement": _mod(
        "py4gw.engine.bot_building.steps.behaviour_trees.movement",
        BTMovement=types.SimpleNamespace(Move=lambda x, y, **kwargs: FakeMoveTree(x, y)),
    ),
}
FightLeashServiceTree = _function(SERVICES, "FightLeashServiceTree", "py4gw.engine.bot_building.botting_tree", {
    "BehaviorTree": FakeBehaviorTree,
    "Callable": Callable,
    "math": math,
    "time": time,
    "PySystem": types.SimpleNamespace(Console=_console),
    "Routines": types.SimpleNamespace(Checks=types.SimpleNamespace(
        Player=types.SimpleNamespace(IsDead=lambda: LeashWorld.dead))),
})


class FightLeashTests(unittest.TestCase):
    def setUp(self) -> None:
        LeashWorld.player = (0.0, 0.0)
        LeashWorld.explorable = True
        LeashWorld.dead = False
        LeashWorld.moves = []
        LeashWorld.logs = []
        self.leash: tuple[tuple[float, float], float] | None = ((0.0, 0.0), 700.0)
        with mock.patch.dict(sys.modules, _leash_stubs):
            self.tree = FightLeashServiceTree(lambda: self.leash, check_interval_ms=0.0)
        self.bb = self.tree.blackboard

    def tick(self) -> None:
        with mock.patch.dict(sys.modules, _leash_stubs):
            self.tree.tick()

    def test_inside_the_leash_nothing_happens(self) -> None:
        LeashWorld.player = (600.0, 0.0)
        self.tick()

        self.assertFalse(self.bb["fight_leash_active"])
        self.assertNotIn("combat_enabled_request", self.bb)
        self.assertEqual(LeashWorld.moves, [])

    def test_beyond_the_leash_combat_goes_off_and_we_walk_back(self) -> None:
        LeashWorld.player = (800.0, 0.0)
        self.tick()

        self.assertTrue(self.bb["fight_leash_active"])
        self.assertIs(self.bb["combat_enabled_request"], False)
        self.assertEqual(LeashWorld.moves, [(0.0, 0.0)])

    def test_combat_comes_back_only_inside_the_slack(self) -> None:
        LeashWorld.player = (800.0, 0.0)
        self.tick()
        self.bb.pop("combat_enabled_request")

        LeashWorld.player = (650.0, 0.0)  # inside the radius, not yet past the 150 slack
        self.tick()
        self.assertTrue(self.bb["fight_leash_active"])
        self.assertNotIn("combat_enabled_request", self.bb)

        LeashWorld.player = (500.0, 0.0)
        self.tick()
        self.assertFalse(self.bb["fight_leash_active"])
        self.assertIs(self.bb["combat_enabled_request"], True)

    def test_combat_the_user_turned_off_is_not_turned_on(self) -> None:
        self.bb["combat_enabled"] = False
        LeashWorld.player = (800.0, 0.0)
        self.tick()
        LeashWorld.player = (0.0, 0.0)
        self.tick()

        self.assertNotIn("combat_enabled_request", self.bb)

    def test_no_leash_releases_it(self) -> None:
        LeashWorld.player = (800.0, 0.0)
        self.tick()
        self.leash = None
        self.tick()

        self.assertFalse(self.bb["fight_leash_active"])
        self.assertIs(self.bb["combat_enabled_request"], True)

    def test_a_moving_spot_restarts_the_walk_back(self) -> None:
        LeashWorld.player = (2000.0, 0.0)
        self.tick()
        self.leash = ((500.0, 0.0), 700.0)
        self.tick()

        self.assertEqual(LeashWorld.moves, [(0.0, 0.0), (500.0, 0.0)])


# ---------------------------------------------------------------------------
# ClearEnemiesInArea give-up
# ---------------------------------------------------------------------------

class FightWorld:
    now = 0
    foes: dict[int, float] = {}  # agent id -> health
    acting: set[int] = set()
    logs: list[str] = []


_fight_agent = types.SimpleNamespace(
    IsAlive=lambda agent_id: FightWorld.foes.get(agent_id, 0.0) > 0,
    GetXY=lambda agent_id: (100.0, 0.0),
    GetHealth=lambda agent_id: FightWorld.foes.get(agent_id, 0.0),
    IsAttacking=lambda agent_id: agent_id in FightWorld.acting,
    IsCasting=lambda agent_id: False,
)
_fight_stubs = {
    "py4gw": _mod("py4gw", SharedCommandType=types.SimpleNamespace(PickUpLoot=99)),
    "py4gw.Py4GWcorelib": _mod("py4gw.Py4GWcorelib", Utils=types.SimpleNamespace(
        GetBaseTimestamp=lambda: FightWorld.now, Distance=lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1]))),
    "py4gw.engine.systems.global_cache": _mod("py4gw.engine.systems.global_cache", GLOBAL_CACHE=types.SimpleNamespace(
        ShMem=types.SimpleNamespace(PreviewNextMessage=lambda email: (-1, None)))),
    "py4gw.engine.bot_building.steps": _mod("py4gw.engine.bot_building.steps"),
    "py4gw.engine.bot_building.steps.behaviour_trees": _mod("py4gw.engine.bot_building.steps.behaviour_trees"),
}
ClearEnemiesInArea = _function(AGENTS, "ClearEnemiesInArea", "py4gw.engine.bot_building.steps.behaviour_trees", {
    "BehaviorTree": FakeBehaviorTree,
    "Range": types.SimpleNamespace(Earshot=types.SimpleNamespace(value=1000.0)),
    "Agent": _fight_agent,
    "Player": types.SimpleNamespace(
        GetXY=lambda: (0.0, 0.0), GetAccountEmail=lambda: "", ChangeTarget=lambda agent_id: None,
        Interact=lambda agent_id, call_target: None),
    "RoutinesAgents": types.SimpleNamespace(GetFilteredEnemyArray=lambda x, y, r: list(FightWorld.foes)),
    "Checks": types.SimpleNamespace(Player=types.SimpleNamespace(IsDead=lambda: False, IsCasting=lambda: False)),
    "Console": types.SimpleNamespace(MessageType=types.SimpleNamespace(Success=4, Warning=1)),
    "_log": lambda sender, message, log=False, message_type=0: FightWorld.logs.append(message),
})


def _clear(**kwargs: Any) -> Any:
    with mock.patch.dict(sys.modules, _fight_stubs):
        return ClearEnemiesInArea(0.0, 0.0, 1000.0, **kwargs)


class ClearEnemiesGiveUpTests(unittest.TestCase):
    def setUp(self) -> None:
        FightWorld.now = 1_000
        FightWorld.foes = {7: 1.0}
        FightWorld.acting = set()
        FightWorld.logs = []

    def run_until(self, tree: FakeBehaviorTree, until_ms: int, step_ms: int = 1_000) -> Any:
        result = None
        with mock.patch.dict(sys.modules, _fight_stubs):
            while FightWorld.now <= until_ms:
                result = tree.tick()
                if result != NodeState.RUNNING:
                    return result
                FightWorld.now += step_ms
        return result

    def test_without_give_up_an_unreachable_foe_keeps_it_running(self) -> None:
        tree = _clear()

        self.assertEqual(self.run_until(tree, 700_000, step_ms=10_000), NodeState.RUNNING)

    def test_unhurt_foes_are_given_up_after_the_limit(self) -> None:
        tree = _clear(give_up_after_ms=120_000)

        self.assertEqual(self.run_until(tree, 200_000), NodeState.SUCCESS)
        self.assertGreater(FightWorld.now, 121_000)
        self.assertTrue(any("Giving up" in line for line in FightWorld.logs))
        # The given-up foe no longer counts on the next tick.
        with mock.patch.dict(sys.modules, _fight_stubs):
            self.assertEqual(tree.tick(), NodeState.SUCCESS)

    def test_foes_still_losing_health_are_fought_on(self) -> None:
        tree = _clear(give_up_after_ms=120_000)
        with mock.patch.dict(sys.modules, _fight_stubs):
            while FightWorld.now <= 300_000:
                FightWorld.foes[7] = max(0.05, 1.0 - FightWorld.now / 400_000)
                self.assertEqual(tree.tick(), NodeState.RUNNING)
                FightWorld.now += 1_000

    def test_an_acting_foe_is_not_given_up_before_the_hard_limit(self) -> None:
        FightWorld.acting = {7}
        tree = _clear(give_up_after_ms=120_000)

        self.assertEqual(self.run_until(tree, 590_000, step_ms=10_000), NodeState.RUNNING)
        self.assertEqual(self.run_until(tree, 620_000, step_ms=10_000), NodeState.SUCCESS)


if __name__ == "__main__":
    unittest.main()
