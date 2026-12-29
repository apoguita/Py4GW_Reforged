"""Offline tests for BT.MoveToQuestMarker.

The real quest-marker helpers are lifted from wrappers.py and exercised with a
scripted map, quest and movement child. No injected client is required.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import Enum
import math
from pathlib import Path
import sys
import time
import types
from typing import Any, Callable, cast
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
WRAPPERS = ROOT / "Sources/ApoSource/ApoBottingLib/wrappers.py"


class State(Enum):
    RUNNING = 1
    SUCCESS = 2
    FAILURE = 3


class BaseNode:
    def __init__(self, *, name: str = "", node_type: str = "", node_category: str = "", **_kw: Any) -> None:
        self.name = name
        self.node_type = node_type
        self.node_category = node_category
        self.blackboard: dict[str, Any] = {}

    def reset(self) -> None:
        pass

    def tick(self) -> State:
        return self._tick_impl()

    def _tick_impl(self) -> State:
        raise NotImplementedError


class FakeBehaviorTree:
    Node = BaseNode
    NodeState = State

    def __init__(self, root: BaseNode) -> None:
        self.root = root
        self.blackboard: dict[str, Any] = {}


class FakeMove:
    def __init__(self, target: Any, world: "World") -> None:
        self.target = target
        self.world = world
        self.blackboard: dict[str, Any] = {}
        self.reset_count = 0
        self.ticks = 0

    def tick(self) -> State:
        self.ticks += 1
        return self.world.move_result

    def reset(self) -> None:
        self.reset_count += 1


class World:
    def __init__(self, *, quest_id: int = 41, map_id: int = 100) -> None:
        self.now_ms = 0.0
        self.quest_id = quest_id
        self.map_id = map_id
        self.map_ready = True
        self.completed = False
        self.map_to = map_id
        self.markers: dict[int, tuple[float, float] | None] = {map_id: (100.0, 200.0)}
        self.requested: list[int] = []
        self.moves: list[FakeMove] = []
        self.move_result = State.RUNNING

    def read_marker(self, quest_id: int) -> Any:
        from types import SimpleNamespace

        if self.map_id not in self.markers:
            return None
        marker = self.markers[self.map_id]
        if marker is None:
            return None
        return SimpleNamespace(
            quest_id=quest_id,
            map_id=self.map_id,
            x=marker[0],
            y=marker[1],
        )

    def advance(self, ms: float) -> None:
        self.now_ms += ms


def _load_namespace(world: World) -> dict[str, Any]:
    names = {
        "QuestMarkerTarget",
        "_normalize_quest_marker_coords",
        "GetQuestMarker",
        "_QuestMarkerNavigator",
        "_QuestMarkerMoveNode",
        "MoveToQuestMarker",
    }
    tree = ast.parse(WRAPPERS.read_text(encoding="utf-8"), filename=str(WRAPPERS))
    body: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names:
            body.append(node)
        elif isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id.startswith("_QUEST_") for t in node.targets):
                body.append(node)

    py_system = types.SimpleNamespace(
        Console=types.SimpleNamespace(
            Log=lambda *_args, **_kwargs: None,
            MessageType=types.SimpleNamespace(Info=0, Warning=1),
        )
    )
    namespace: dict[str, Any] = {
        "Any": Any,
        "Callable": Callable,
        "cast": cast,
        "dataclass": dataclass,
        "math": math,
        "time": time,
        "PySystem": py_system,
        "BehaviorTree": FakeBehaviorTree,
    }
    def _factory_move(pos: Any, **_kw: Any) -> FakeMove:
        move = FakeMove(pos, world)
        world.moves.append(move)
        return move

    namespace["Move"] = _factory_move
    exec(compile(ast.Module(body=body, type_ignores=[]), str(WRAPPERS), "exec"), namespace)
    return namespace


def _fake_modules(world: World) -> dict[str, types.ModuleType]:
    root = types.ModuleType("Py4GWCoreLib")
    root.__path__ = []  # type: ignore[attr-defined]
    map_module = types.ModuleType("Py4GWCoreLib.Map")
    quest_module = types.ModuleType("Py4GWCoreLib.Quest")
    map_module.Map = types.SimpleNamespace(  # type: ignore[attr-defined]
        GetMapID=lambda: world.map_id if world.map_ready else 0,
        IsMapReady=lambda: world.map_ready,
        IsMapIDMatch=lambda left, right: int(left) == int(right),
    )
    quest_module.Quest = types.SimpleNamespace(  # type: ignore[attr-defined]
        GetActiveQuest=lambda: world.quest_id,
        GetQuestData=lambda qid: pc_data(world, qid),
        IsQuestCompleted=lambda qid: bool(world.completed),
        RequestQuestInfo=lambda qid, update_marker=False: world.requested.append(int(qid)),
    )
    return {
        "Py4GWCoreLib": root,
        "Py4GWCoreLib.Map": map_module,
        "Py4GWCoreLib.Quest": quest_module,
    }


def pc_data(world: World, quest_id: int) -> Any:
    from types import SimpleNamespace

    marker = world.markers.get(world.map_id) or (0.0, 0.0)
    return SimpleNamespace(
        quest_id=quest_id,
        marker_x=marker[0],
        marker_y=marker[1],
        is_completed=world.completed,
        map_to=world.map_to,
    )


def _navigator(world: World, namespace: dict[str, Any], **overrides: Any) -> Any:
    cls = namespace["_QuestMarkerNavigator"]
    target_cls = namespace["QuestMarkerTarget"]

    def _move_builder(target: Any) -> FakeMove:
        move = FakeMove(target, world)
        world.moves.append(move)
        return move

    def _read_marker(qid: int) -> Any:
        marker = world.markers.get(world.map_id)
        if marker is None:
            return None
        return target_cls(qid, world.map_id, marker[0], marker[1])

    kwargs: dict[str, Any] = {
        "requested_quest_id": None,
        "tolerance": 150.0,
        "max_map_hops": 12,
        "marker_timeout_ms": 10_000,
        "arrival_settle_ms": 2_000,
        "log": False,
        "resolve_quest_id": lambda: world.quest_id,
        "is_completed": lambda qid: world.completed,
        "read_marker": _read_marker,
        "get_destination_map_id": lambda qid: world.map_to,
        "maps_match": lambda left, right: int(left) == int(right),
        "request_update": lambda qid: world.requested.append(int(qid)),
        "map_ready": lambda: world.map_ready,
        "get_map_id": lambda: world.map_id,
        "move_builder": _move_builder,
        "now_ms": lambda: world.now_ms,
    }
    kwargs.update(overrides)
    return cls(**kwargs)


class QuestMarkerNavigationTests(unittest.TestCase):
    def test_normalize_rejects_invalid_and_signed_wraps_unsigned_coordinates(self) -> None:
        normalize = _load_namespace(World())["_normalize_quest_marker_coords"]
        self.assertIsNone(normalize(0, 0))
        self.assertIsNone(normalize(2147483648, 10))
        self.assertIsNone(normalize(math.nan, 10))
        self.assertIsNone(normalize(None, "bad"))
        self.assertEqual(normalize(-125.5, 42.25), (-125.5, 42.25))
        self.assertEqual(normalize(4294967295, 4294967196), (-1.0, -100.0))

    def test_get_quest_marker_returns_active_quest_coordinate_for_current_map(self) -> None:
        world = World(quest_id=41, map_id=100)
        namespace = _load_namespace(world)
        with mock.patch.dict(sys.modules, _fake_modules(world)):
            marker = namespace["GetQuestMarker"]()
            explicit = namespace["GetQuestMarker"](77)
        self.assertEqual((marker.quest_id, marker.map_id, marker.x, marker.y), (41, 100, 100.0, 200.0))
        self.assertEqual(explicit.quest_id, 77)

    def test_get_quest_marker_keeps_completed_quest_with_reward_marker(self) -> None:
        world = World()
        getter = _load_namespace(world)["GetQuestMarker"]
        with mock.patch.dict(sys.modules, _fake_modules(world)):
            world.completed = True
            marker = getter()
            self.assertIsNotNone(marker)
            self.assertEqual((marker.quest_id, marker.map_id, marker.x, marker.y), (41, 100, 100.0, 200.0))
            world.completed = False
            world.map_ready = False
            self.assertIsNone(getter())

    def test_no_active_quest_fails_without_moving_or_requesting(self) -> None:
        world = World(quest_id=0)
        namespace = _load_namespace(world)
        navigator = _navigator(world, namespace)
        self.assertIs(navigator.tick({}), State.FAILURE)
        self.assertEqual(world.moves, [])
        self.assertEqual(world.requested, [])

    def test_already_completed_quest_with_marker_moves_to_reward_npc(self) -> None:
        world = World()
        world.completed = True
        namespace = _load_namespace(world)
        navigator = _navigator(world, namespace)
        board: dict[str, Any] = {}
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 1)
        self.assertEqual(world.requested, [41])
        self.assertEqual(board["quest_marker_status"], "moving")
        world.advance(250)
        world.move_result = State.SUCCESS
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "settling")
        world.advance(2_000)
        self.assertIs(navigator.tick(board), State.SUCCESS)
        self.assertEqual(board["quest_marker_status"], "arrived")

    def test_completed_quest_without_marker_uses_timeout_fallback(self) -> None:
        world = World()
        world.completed = True
        world.markers[100] = None
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(world.moves, [])
        self.assertEqual(board["quest_marker_status"], "waiting_marker")
        world.advance(10_000)
        self.assertIs(navigator.tick(board), State.SUCCESS)
        self.assertEqual(board["quest_marker_status"], "completed_without_marker")
        self.assertEqual(world.moves, [])

    def test_stable_marker_on_final_map_moves_then_succeeds(self) -> None:
        world = World()
        namespace = _load_namespace(world)
        navigator = _navigator(world, namespace)
        board: dict[str, Any] = {}
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(world.requested, [41])
        self.assertEqual(len(world.moves), 1)
        marker = world.moves[0].target
        self.assertEqual((marker.map_id, marker.x, marker.y), (100, 100.0, 200.0))
        world.advance(250)
        world.move_result = State.SUCCESS
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "settling")
        world.advance(2_000)
        self.assertIs(navigator.tick(board), State.SUCCESS)
        self.assertEqual(board["quest_marker_status"], "arrived")
        self.assertEqual(board["quest_marker_hops"], 0)

    def test_completion_during_settle_does_not_cut_the_arrival_wait_short(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.move_result = State.SUCCESS
        navigator.tick(board)
        world.completed = True
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "settling")
        self.assertEqual(len(world.moves), 1)
        world.advance(2_000)
        self.assertIs(navigator.tick(board), State.SUCCESS)
        self.assertEqual(board["quest_marker_status"], "arrived")

    def test_completion_while_moving_does_not_stop_the_reward_marker_child(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.completed = True
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "moving")
        self.assertEqual(len(world.moves), 1)
        self.assertEqual(world.moves[0].ticks, 1)
        world.move_result = State.SUCCESS
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "settling")

    def test_new_marker_same_map_resets_old_movement_child(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        old_move = world.moves[0]
        world.markers[100] = (500.0, 600.0)
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(old_move.reset_count, 1)
        self.assertEqual(len(world.moves), 2)
        self.assertEqual((world.moves[1].target.x, world.moves[1].target.y), (500.0, 600.0))
        self.assertEqual(board["quest_marker_hops"], 0)

    def test_map_change_discards_child_and_waits_before_reading_new_marker(self) -> None:
        world = World(map_id=100)
        world.map_to = 200
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        old_move = world.moves[0]
        world.markers[200] = (30.0, 40.0)
        world.map_id = 200
        world.advance(1_000)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(old_move.reset_count, 1)
        self.assertEqual(len(world.moves), 1, "old coordinate must not be reused in the new map")
        self.assertEqual(world.requested, [41, 41])
        self.assertEqual(board["quest_marker_hops"], 1)
        world.advance(100)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 1, "marker refresh grace period is still active")
        world.advance(200)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 1, "marker was refreshed but the map has not settled yet")
        self.assertEqual(board["quest_marker_status"], "waiting_map_settle")
        world.advance(1_200)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 2)
        new_marker = world.moves[1].target
        self.assertEqual((new_marker.map_id, new_marker.x, new_marker.y), (200, 30.0, 40.0))

    def test_map_id_zero_while_loading_is_not_a_hop_and_does_not_reset_move(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        move = world.moves[0]
        world.map_id = 0
        world.advance(300)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(move.reset_count, 0)
        self.assertEqual(board["quest_marker_hops"], 0)
        self.assertEqual(len(world.moves), 1)
        world.map_id = 100
        world.advance(300)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(move.reset_count, 0)

    def test_portal_reached_but_not_crossed_does_not_report_false_arrival(self) -> None:
        world = World(map_id=100)
        world.map_to = 200
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.move_result = State.SUCCESS
        navigator.tick(board)
        world.advance(2_100)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "settling")
        world.advance(7_900)
        self.assertIs(navigator.tick(board), State.FAILURE)
        self.assertEqual(board["quest_marker_status"], "portal_not_crossed")

    def test_max_map_hops_stops_a_portal_loop(self) -> None:
        world = World(map_id=100)
        world.markers[200] = (30.0, 40.0)
        world.markers[300] = (50.0, 60.0)
        navigator = _navigator(world, _load_namespace(world), max_map_hops=1)
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.map_id = 200
        navigator.tick(board)
        world.map_id = 300
        self.assertIs(navigator.tick(board), State.FAILURE)
        self.assertEqual(board["quest_marker_status"], "max_map_hops")
        self.assertEqual(board["quest_marker_hops"], 2)

    def test_transient_move_failure_retries_and_then_reaches_marker(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.move_result = State.FAILURE
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(board["quest_marker_status"], "retrying_move")
        self.assertEqual(board["quest_marker_move_retries"], 1)
        self.assertEqual(len(world.moves), 2)
        self.assertEqual(world.moves[0].reset_count, 1)
        self.assertEqual(world.moves[1].ticks, 0)

        world.move_result = State.SUCCESS
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(world.moves[1].ticks, 0, "backoff has not expired yet")
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(world.moves[1].ticks, 1)
        self.assertEqual(board["quest_marker_status"], "settling")
        world.advance(2_000)
        self.assertIs(navigator.tick(board), State.SUCCESS)
        self.assertEqual(board["quest_marker_status"], "arrived")

    def test_persistent_move_failure_retries_until_budget_then_fails(self) -> None:
        world = World()
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.move_result = State.FAILURE
        result = State.RUNNING
        for _ in range(44):
            world.advance(250)
            result = navigator.tick(board)
            if result is not State.RUNNING:
                break
        self.assertIs(result, State.FAILURE)
        self.assertEqual(board["quest_marker_status"], "move_timeout")
        self.assertGreater(board["quest_marker_move_retries"], 1)
        self.assertGreater(len(world.moves), 2)

    def test_map_change_during_retry_backoff_abandons_old_target(self) -> None:
        world = World(map_id=100)
        navigator = _navigator(world, _load_namespace(world))
        board: dict[str, Any] = {}
        navigator.tick(board)
        world.move_result = State.FAILURE
        world.advance(250)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 2)
        retry_child = world.moves[1]
        world.markers[200] = (30.0, 40.0)
        world.map_id = 200
        world.map_to = 200
        world.move_result = State.RUNNING
        world.advance(500)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(retry_child.reset_count, 1)
        self.assertEqual(board["quest_marker_hops"], 1)
        self.assertEqual(board["quest_marker_move_retries"], 0)
        self.assertEqual(len(world.moves), 2)
        world.advance(1_499)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 2)
        self.assertEqual(board["quest_marker_status"], "waiting_map_settle")
        world.advance(1)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 3)
        self.assertEqual(
            (world.moves[2].target.map_id, world.moves[2].target.x, world.moves[2].target.y),
            (200, 30.0, 40.0),
        )

    def test_wrapper_factory_returns_bt_that_reads_live_quest_and_map(self) -> None:
        world = World()
        namespace = _load_namespace(world)
        with mock.patch.dict(sys.modules, _fake_modules(world)):
            with mock.patch.object(namespace["time"], "monotonic", lambda: world.now_ms / 1000.0):
                tree = namespace["MoveToQuestMarker"](log=False)
                first = tree.root.tick()
                world.advance(250)
                world.move_result = State.SUCCESS
                second = tree.root.tick()
                world.advance(2_000)
                final = tree.root.tick()
        self.assertIsInstance(tree, FakeBehaviorTree)
        self.assertEqual((first, second, final), (State.RUNNING, State.RUNNING, State.SUCCESS))
        self.assertEqual(world.requested, [41])
        self.assertEqual(len(world.moves), 1)

    def test_reset_discards_child_and_starts_a_fresh_navigation(self) -> None:
        world = World()
        namespace = _load_namespace(world)
        navigator = _navigator(world, namespace)
        board: dict[str, Any] = {}
        navigator.tick(board)
        old_move = world.moves[0]
        navigator.reset()
        self.assertEqual(old_move.reset_count, 1)
        self.assertIs(navigator.tick(board), State.RUNNING)
        self.assertEqual(len(world.moves), 2)
        self.assertEqual(world.requested, [41, 41])
        self.assertEqual(board["quest_marker_hops"], 0)


if __name__ == "__main__":
    unittest.main()
