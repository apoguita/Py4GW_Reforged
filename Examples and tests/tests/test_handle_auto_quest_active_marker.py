"""Offline checks for the active-quest-marker default of HandleAutoQuest."""

from __future__ import annotations

import ast
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class _QuestData:
    def __init__(self, marker_x: int, marker_y: int, map_to: int = 0) -> None:
        self.marker_x = marker_x
        self.marker_y = marker_y
        self.map_to = map_to


class _FakeQuestInstance:
    active_quest_id = 0
    data: _QuestData | None = None

    def get_active_quest_id(self) -> int:
        return self.active_quest_id

    def get_quest_data(self, quest_id: int) -> _QuestData | None:
        if quest_id == self.active_quest_id:
            return self.data
        return None


class _NodeState:
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RUNNING = "RUNNING"


class _ActionNode:
    def __init__(self, *, name: str, action_fn: Any) -> None:
        self.name = name
        self.action_fn = action_fn


class _SequenceNode:
    def __init__(self, *, name: str, children: list[Any]) -> None:
        self.name = name
        self.children = children


class _BehaviorTree:
    NodeState = _NodeState

    class Node:
        def __init__(self, **_kwargs: Any) -> None:
            self.blackboard: dict[str, Any] = {}

        def reset(self) -> None:
            return

        def tick(self) -> str:
            return self._tick_impl()

        def _tick_impl(self) -> str:
            raise NotImplementedError

    ActionNode = _ActionNode
    SequenceNode = _SequenceNode

    def __init__(self, root: Any) -> None:
        self.root = root


class _Console:
    MessageType = SimpleNamespace(Info="INFO", Warning="WARNING", Error="ERROR")
    messages: list[tuple[str, str, str]] = []

    @classmethod
    def Log(cls, module: str, message: str, level: str = "INFO") -> None:
        cls.messages.append((module, message, level))


class ActiveQuestMarkerTests(unittest.TestCase):
    def setUp(self) -> None:
        _FakeQuestInstance.active_quest_id = 0
        _FakeQuestInstance.data = None
        _Console.messages = []

    @staticmethod
    def _load_quest() -> Any:
        py_quest = types.ModuleType("PyQuest")
        py_quest.PyQuest = lambda: _FakeQuestInstance()  # type: ignore[attr-defined]
        spec = importlib.util.spec_from_file_location(
            "quest_active_marker_under_test",
            ROOT / "Py4GWCoreLib" / "Quest.py",
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"PyQuest": py_quest}):
            spec.loader.exec_module(module)
        return module.Quest

    @staticmethod
    def _load_handle_auto_quest() -> Any:
        return ActiveQuestMarkerTests._load_wrapper_namespace()["HandleAutoQuest"]

    @staticmethod
    def _load_wrapper_namespace() -> dict[str, Any]:
        source = (ROOT / "Sources/ApoSource/ApoBottingLib/wrappers.py").read_text(encoding="utf-8")
        module = ast.parse(source)
        nodes = [
            node
            for node in module.body
            if (
                isinstance(node, ast.FunctionDef)
                and node.name == "HandleAutoQuest"
            )
            or (
                isinstance(node, ast.ClassDef)
                and node.name == "_RetryOnMapChangeNode"
            )
            or (
                isinstance(node, ast.Assign)
                and any(
                    isinstance(target, ast.Name)
                    and target.id.startswith("_HANDLE_AUTO_QUEST_")
                    for target in node.targets
                )
            )
        ]
        assert len(nodes) == 4, [getattr(node, "name", type(node).__name__) for node in nodes]
        wrapper = ast.Module(
            body=[
                ast.ImportFrom(
                    module="__future__",
                    names=[ast.alias(name="annotations")],
                    level=0,
                ),
                *nodes,
            ],
            type_ignores=[],
        )
        ast.fix_missing_locations(wrapper)
        namespace: dict[str, Any] = {
            "BehaviorTree": _BehaviorTree,
            "PySystem": SimpleNamespace(Console=_Console),
            "PointPath": SimpleNamespace(
                final_point=lambda value: SimpleNamespace(x=value[0], y=value[1])
            ),
            "PointOrPath": tuple,
            "Wait": lambda *_args, **_kwargs: "WAIT",
            "Subtree": lambda *_args, **_kwargs: "SUBTREE",
        }
        exec(compile(wrapper, "HandleAutoQuest.wrappers", "exec"), namespace)
        return namespace

    @staticmethod
    def _pre_checks(tree: Any) -> _ActionNode:
        root = tree.root
        if hasattr(root, "_attempt"):
            root = root._attempt.root
        return root.children[0]

    def test_marker_conversion_and_invalid_values(self) -> None:
        quest = self._load_quest()
        self.assertIsNone(quest.GetActiveQuestMarker())

        _FakeQuestInstance.active_quest_id = 498
        _FakeQuestInstance.data = _QuestData(123, -456, map_to=369)
        self.assertEqual(quest.GetActiveQuestMarker(), (123.0, -456.0))

        _FakeQuestInstance.data = _QuestData((-500) & 0xFFFFFFFF, 300)
        self.assertEqual(quest.GetActiveQuestMarker(), (-500.0, 300.0))

        for marker_x, marker_y in ((2147483648, 0), (0, 2147483648), (0, 0)):
            _FakeQuestInstance.data = _QuestData(marker_x, marker_y)
            self.assertIsNone(quest.GetActiveQuestMarker())

    def test_no_arguments_resolves_active_marker_at_execution(self) -> None:
        handle_auto_quest = self._load_handle_auto_quest()
        calls: list[bool] = []

        class MarkerQuest:
            @staticmethod
            def GetActiveQuestMarker() -> tuple[float, float]:
                calls.append(True)
                return -768.0, 5131.0

        modules = {
            "Py4GW": types.ModuleType("Py4GW"),
            "Py4GWCoreLib.Agent": SimpleNamespace(
                Agent=SimpleNamespace(GetXY=lambda _agent: (0.0, 0.0))
            ),
            "Py4GWCoreLib.Quest": SimpleNamespace(Quest=MarkerQuest),
            "Py4GWCoreLib.routines_src": types.ModuleType("routines_src"),
            "Py4GWCoreLib.routines_src.Agents": SimpleNamespace(
                Agents=SimpleNamespace(
                    GetAgentIDByModelOrEncStr=lambda _value: 0,
                    GetNearestNPCXY=lambda *_args: 0,
                )
            ),
        }
        with patch.dict(sys.modules, modules):
            tree = handle_auto_quest(log=True)
            pre_checks = self._pre_checks(tree)
            result = pre_checks.action_fn(None)

        self.assertEqual(result, _NodeState.SUCCESS)
        self.assertEqual(calls, [True])
        self.assertEqual(
            _Console.messages[0],
            (
                "HandleAutoQuest",
                "HandleAutoQuest resolved active quest marker at (-768.0, 5131.0).",
                "INFO",
            ),
        )

    def test_missing_marker_fails_with_one_warning(self) -> None:
        handle_auto_quest = self._load_handle_auto_quest()

        class MissingMarkerQuest:
            @staticmethod
            def GetActiveQuestMarker() -> None:
                return None

        modules = {
            "Py4GW": types.ModuleType("Py4GW"),
            "Py4GWCoreLib.Agent": SimpleNamespace(
                Agent=SimpleNamespace(GetXY=lambda _agent: (0.0, 0.0))
            ),
            "Py4GWCoreLib.Quest": SimpleNamespace(Quest=MissingMarkerQuest),
            "Py4GWCoreLib.routines_src": types.ModuleType("routines_src"),
            "Py4GWCoreLib.routines_src.Agents": SimpleNamespace(
                Agents=SimpleNamespace(
                    GetAgentIDByModelOrEncStr=lambda _value: 0,
                    GetNearestNPCXY=lambda *_args: 0,
                )
            ),
        }
        with patch.dict(sys.modules, modules):
            tree = handle_auto_quest()
            result = self._pre_checks(tree).action_fn(None)

        self.assertEqual(result, _NodeState.FAILURE)
        self.assertEqual(len(_Console.messages), 1)
        self.assertIn("no usable marker", _Console.messages[0][1])
        self.assertEqual(_Console.messages[0][2], "WARNING")

    def test_explicit_pos_and_model_do_not_read_marker(self) -> None:
        handle_auto_quest = self._load_handle_auto_quest()
        calls: list[bool] = []
        get_xy_calls: list[int] = []

        class MarkerQuest:
            @staticmethod
            def GetActiveQuestMarker() -> None:
                calls.append(True)
                return None

        agent = SimpleNamespace(GetXY=lambda agent_id: (get_xy_calls.append(agent_id), (10.0, 20.0))[1])
        modules = {
            "Py4GW": types.ModuleType("Py4GW"),
            "Py4GWCoreLib.Agent": SimpleNamespace(Agent=agent),
            "Py4GWCoreLib.Quest": SimpleNamespace(Quest=MarkerQuest),
            "Py4GWCoreLib.routines_src": types.ModuleType("routines_src"),
            "Py4GWCoreLib.routines_src.Agents": SimpleNamespace(
                Agents=SimpleNamespace(
                    GetAgentIDByModelOrEncStr=lambda _value: 55,
                    GetNearestNPCXY=lambda *_args: 0,
                )
            ),
        }
        with patch.dict(sys.modules, modules):
            pos_tree = handle_auto_quest(pos=(12.5, -7.25))
            self.assertEqual(self._pre_checks(pos_tree).action_fn(None), _NodeState.SUCCESS)
            model_tree = handle_auto_quest(use_npc_model_or_enc_str=1234)
            self.assertEqual(self._pre_checks(model_tree).action_fn(None), _NodeState.SUCCESS)

        self.assertEqual(calls, [])
        self.assertEqual(get_xy_calls, [55])

    def test_retry_node_refreshes_marker_after_map_change(self) -> None:
        namespace = self._load_wrapper_namespace()
        retry_node = namespace["_RetryOnMapChangeNode"]

        class Map:
            map_id = 414
            loading = False

            @classmethod
            def GetMapID(cls) -> int:
                return cls.map_id

            @classmethod
            def IsMapLoading(cls) -> bool:
                return cls.loading

        class Utils:
            now = 1_000

            @classmethod
            def GetBaseTimestamp(cls) -> int:
                return cls.now

        class Attempt:
            def __init__(self) -> None:
                self.root = object()
                self.blackboard: dict[str, Any] = {}
                self.ticks = 0
                self.resets = 0
                self.result = _NodeState.RUNNING

            def reset(self) -> None:
                self.resets += 1

            def tick(self) -> str:
                self.ticks += 1
                return self.result

        modules = {
            "Py4GWCoreLib.Map": SimpleNamespace(Map=Map),
            "Py4GWCoreLib.Py4GWcorelib": SimpleNamespace(Utils=Utils),
        }
        refreshed: list[float] = []
        marker = [-768.0, 5131.0]
        refresh_results = [False, True]

        def refresh_marker() -> bool:
            refreshed.append(Utils.now)
            result = refresh_results.pop(0)
            if result:
                marker[:] = [-23030.0, 16878.0]
            return result

        attempt = Attempt()
        with patch.dict(sys.modules, modules):
            node = retry_node(attempt, refresh_marker)
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(attempt.ticks, 1)

            Map.map_id = 419
            Map.loading = True
            Utils.now = 1_010
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(attempt.resets, 1)
            self.assertEqual(refreshed, [])

            Map.loading = False
            Utils.now = 1_200
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(refreshed, [])

            Utils.now = 1_600
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(refreshed, [1_600])

            Utils.now = 1_700
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(refreshed, [1_600, 1_700])
            self.assertEqual(marker, [-23030.0, 16878.0])

            Utils.now = 1_800
            attempt.result = _NodeState.SUCCESS
            self.assertEqual(node.tick(), _NodeState.SUCCESS)
            self.assertEqual(attempt.ticks, 2)

    def test_retry_node_does_not_swallow_non_map_failure(self) -> None:
        namespace = self._load_wrapper_namespace()
        retry_node = namespace["_RetryOnMapChangeNode"]

        class Map:
            @staticmethod
            def GetMapID() -> int:
                return 414

            @staticmethod
            def IsMapLoading() -> bool:
                return False

        class Utils:
            @staticmethod
            def GetBaseTimestamp() -> int:
                return 1_000

        class Attempt:
            root = object()
            blackboard: dict[str, Any] = {}

            @staticmethod
            def reset() -> None:
                return

            @staticmethod
            def tick() -> str:
                return _NodeState.FAILURE

        modules = {
            "Py4GWCoreLib.Map": SimpleNamespace(Map=Map),
            "Py4GWCoreLib.Py4GWcorelib": SimpleNamespace(Utils=Utils),
        }
        with patch.dict(sys.modules, modules):
            node = retry_node(Attempt(), lambda: True)
            self.assertEqual(node.tick(), _NodeState.FAILURE)

    def test_retry_node_discards_attempt_result_when_map_changes_during_tick(self) -> None:
        namespace = self._load_wrapper_namespace()
        retry_node = namespace["_RetryOnMapChangeNode"]

        class Map:
            map_id = 414
            loading = False

            @classmethod
            def GetMapID(cls) -> int:
                return cls.map_id

            @classmethod
            def IsMapLoading(cls) -> bool:
                return cls.loading

        class Utils:
            now = 1_000

            @classmethod
            def GetBaseTimestamp(cls) -> int:
                return cls.now

        class Attempt:
            def __init__(self) -> None:
                self.root = object()
                self.blackboard: dict[str, Any] = {}
                self.ticks = 0
                self.resets = 0

            def reset(self) -> None:
                self.resets += 1

            def tick(self) -> str:
                self.ticks += 1
                if self.ticks == 1:
                    Map.map_id = 419
                return _NodeState.SUCCESS

        modules = {
            "Py4GWCoreLib.Map": SimpleNamespace(Map=Map),
            "Py4GWCoreLib.Py4GWcorelib": SimpleNamespace(Utils=Utils),
        }
        attempt = Attempt()
        with patch.dict(sys.modules, modules):
            node = retry_node(attempt, lambda: True)
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual((attempt.ticks, attempt.resets), (1, 1))

            Utils.now = 1_200
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(attempt.ticks, 1)

            Utils.now = 1_600
            self.assertEqual(node.tick(), _NodeState.RUNNING)
            self.assertEqual(attempt.ticks, 1)

            Utils.now = 1_700
            self.assertEqual(node.tick(), _NodeState.SUCCESS)
            self.assertEqual(attempt.ticks, 2)


if __name__ == "__main__":
    unittest.main()
