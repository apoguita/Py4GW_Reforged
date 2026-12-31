"""Offline tests for the synchronized multibox pre-approach phase.

Run: python "Examples and tests/tests/test_multibox_pre_approach.py"
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, cast
import unittest


ROOT = Path(__file__).resolve().parents[2]
MESSAGING = ROOT / "Widgets" / "System" / "Messaging.py"
HELPERS = ROOT / "Sources" / "ApoSource" / "ApoBottingLib" / "helpers.py"
WRAPPERS = ROOT / "Sources" / "ApoSource" / "ApoBottingLib" / "wrappers.py"
MULTIBOX_ENUMS = (
    ROOT / "Py4GWCoreLib" / "enums_src" / "Multiboxing_enums.py"
)


class _StripImports(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        return None

    def visit_Import(self, node):
        return None


def _load_functions(
    path: Path,
    names: set[str],
    namespace: dict[str, Any],
    *,
    strip_imports: bool = False,
) -> dict[str, Any]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    assert {node.name for node in selected} == names
    if strip_imports:
        transformer = _StripImports()
        selected = [cast(ast.FunctionDef, transformer.visit(node)) for node in selected]
    future = ast.ImportFrom(
        module="__future__",
        names=[ast.alias(name="annotations")],
        level=0,
    )
    module = ast.Module(body=[future, *selected], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace


def _step(kind: str):
    def build(*args, **kwargs):
        return SimpleNamespace(kind=kind, args=args, kwargs=kwargs)

    return build


class OrderingTests(unittest.TestCase):
    def test_new_command_is_appended_to_the_enum(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "multiboxing_enums_for_approach_test",
            str(MULTIBOX_ENUMS),
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        commands = list(module.SharedCommandType)
        self.assertEqual(commands[-1].name, "ApproachInteractionTarget")

    def test_messaging_registers_the_new_command(self) -> None:
        source = MESSAGING.read_text(encoding="utf-8")
        self.assertIn("SharedCommandType.ApproachInteractionTarget,", source)
        self.assertIn("case SharedCommandType.ApproachInteractionTarget:", source)

    def test_multibox_steps_capture_then_approach_before_interacting(self) -> None:
        namespace: dict[str, Any] = {
            "BehaviorTree": SimpleNamespace(Node=object),
            "_capture_current_target": _step("capture"),
            "_send_multibox_approach_target": _step("send_approach"),
            "_wait_for_multibox_approach_ready": _step("wait_ready"),
            "_select_multibox_captured_target": _step("select_captured"),
            "RoutinesBT": SimpleNamespace(
                Player=SimpleNamespace(InteractTarget=_step("interact"))
            ),
        }
        _load_functions(
            WRAPPERS,
            {"_multibox_target_and_interaction_steps"},
            namespace,
        )
        build = cast(
            Callable[..., list[SimpleNamespace]],
            namespace["_multibox_target_and_interaction_steps"],
        )
        target = SimpleNamespace(kind="target", args=(), kwargs={})

        old_order = build(
            target,
            log=True,
            sync_followers_before_interaction=False,
            follower_approach_timeout_ms=45000,
        )
        self.assertEqual(
            [step.kind for step in old_order],
            ["target", "interact", "capture"],
        )

        synced = build(
            target,
            log=True,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=45000,
        )
        self.assertEqual(
            [step.kind for step in synced],
            [
                "target",
                "capture",
                "send_approach",
                "wait_ready",
                "select_captured",
                "interact",
            ],
        )
        self.assertEqual(synced[2].kwargs["timeout_ms"], 45000)
        self.assertIs(synced[2].kwargs["log"], True)
        self.assertEqual(synced[3].kwargs["timeout_ms"], 45000)
        self.assertIs(synced[3].kwargs["log"], True)
        self.assertIs(synced[4].kwargs["log"], True)
        self.assertIs(synced[5].kwargs["log"], True)


class ApproachHandlerTests(unittest.TestCase):
    def _run_handler(
        self,
        *,
        target: int = 500,
        follow_ok: bool = True,
    ) -> tuple[list[tuple[str, Any]], dict[str, Any]]:
        events: list[tuple[str, Any]] = []
        state = {"follow_ok": follow_ok}

        def wait(ms: int):
            events.append(("wait", ms))
            yield from ()

        def follow(target_id: int, timeout_ms: int, stop_distance: float):
            events.append(
                ("follow", (target_id, timeout_ms, stop_distance))
            )
            yield from ()
            return state["follow_ok"]

        def change_target(target_id: int):
            events.append(("change_target", target_id))
            yield from ()

        class ShMem:
            def GetAccountDataFromEmail(self, _email: str):
                return SimpleNamespace(AccountEmail="leader")

            def MarkMessageAsRunning(self, _email: str, index: int) -> None:
                events.append(("running", index))

            def MarkMessageAsFinished(self, _email: str, index: int) -> None:
                events.append(("finished", index))

        namespace: dict[str, Any] = {
            "ConsoleLog": lambda *_args: None,
            "Console": SimpleNamespace(
                MessageType=SimpleNamespace(
                    Info=0,
                    Warning=1,
                    Error=2,
                )
            ),
            "MODULE_NAME": "Messaging",
            "GLOBAL_CACHE": SimpleNamespace(ShMem=ShMem()),
            "Range": SimpleNamespace(Nearby=SimpleNamespace(value=252.0)),
            "SnapshotHeroAIOptions": lambda _email: events.append(("snapshot", None)) or True,
            "DisableHeroAIOptions": lambda _email: events.append(("disable", None)),
            "RestoreHeroAISnapshot": lambda _email: events.append(("restore", None)),
            "_follow_interaction_target": follow,
            "Routines": SimpleNamespace(
                Yield=SimpleNamespace(
                    wait=wait,
                    Agents=SimpleNamespace(ChangeTarget=change_target),
                )
            ),
        }
        _load_functions(
            MESSAGING,
            {"ApproachInteractionTarget"},
            namespace,
        )
        handler = cast(
            Callable[[int, Any], Any],
            namespace["ApproachInteractionTarget"],
        )
        message = SimpleNamespace(
            ReceiverEmail="alt-1",
            SenderEmail="leader-1",
            Params=(float(target), 45000.0, 252.0, 0.0),
        )
        list(handler(9, message))
        return events, state

    def test_handler_only_approaches_and_selects_target(self) -> None:
        events, _state = self._run_handler()
        names = [name for name, _value in events]
        self.assertIn("snapshot", names)
        self.assertIn("disable", names)
        self.assertIn("follow", names)
        self.assertIn("change_target", names)
        self.assertIn("restore", names)
        self.assertIn("finished", names)
        self.assertLess(names.index("follow"), names.index("change_target"))
        self.assertLess(names.index("change_target"), names.index("restore"))
        follow_payload = dict(events)["follow"]
        self.assertEqual(follow_payload, (500, 45000, 252.0))
        self.assertNotIn("interact", names)
        self.assertNotIn("dialog", names)

    def test_failed_follow_restores_heroai_and_never_selects(self) -> None:
        events, _state = self._run_handler(follow_ok=False)
        names = [name for name, _value in events]
        self.assertNotIn("change_target", names)
        self.assertIn("restore", names)
        self.assertIn("finished", names)

    def test_invalid_target_finishes_without_starting_any_action(self) -> None:
        events, _state = self._run_handler(target=0)
        names = [name for name, _value in events]
        self.assertEqual(names, ["running", "finished"])


class ReadinessWaitTests(unittest.TestCase):
    target_id = 500
    target_xy = (0.0, 0.0)

    def _load_wait(self):
        tree = ast.parse(HELPERS.read_text(encoding="utf-8-sig"))
        constants: dict[str, Any] = {}
        wanted_constants = {
            "_MULTIBOX_DIALOG_TARGET_KEY",
            "_MULTIBOX_APPROACH_REFS_KEY",
            "_MULTIBOX_APPROACH_STARTED_KEY",
            "_MULTIBOX_APPROACH_LAST_CHECK_KEY",
            "_MULTIBOX_APPROACH_MISSING_KEY",
            "_MULTIBOX_APPROACH_GRACE_MS",
        }
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in wanted_constants:
                        constants[target.id] = ast.literal_eval(node.value)
        self.assertEqual(set(constants), wanted_constants)

        clock = SimpleNamespace(now=1000.0)
        clock.monotonic = lambda: clock.now
        state: dict[str, Any] = {
            "target_valid": True,
            "inboxes": {},
            "accounts": {},
            "warnings": [],
        }

        class ShMem:
            def GetInbox(self, index: int):
                return state["inboxes"].get(index)

            def GetAccountDataFromEmail(self, email: str):
                return state["accounts"].get(email)

        class _ActionNode:
            def __init__(self, name: str, action_fn):
                self.name = name
                self.action_fn = action_fn

        class FakeBehaviorTree:
            class NodeState:
                SUCCESS = "SUCCESS"
                RUNNING = "RUNNING"
                FAILURE = "FAILURE"

            ActionNode = _ActionNode

            def __init__(self, node):
                self.node = node

        namespace: dict[str, Any] = {
            **constants,
            "BehaviorTree": FakeBehaviorTree,
            "time": clock,
            "SharedCommandType": SimpleNamespace(ApproachInteractionTarget=77),
            "Range": SimpleNamespace(Nearby=SimpleNamespace(value=252.0)),
            "Agent": SimpleNamespace(
                IsValid=lambda _agent_id: state["target_valid"],
                GetXY=lambda _agent_id: self.target_xy,
            ),
            "Map": SimpleNamespace(
                GetMapID=lambda: 1,
                GetRegion=lambda: (2, "region"),
                GetDistrict=lambda: 3,
                GetLanguage=lambda: (4, "language"),
            ),
            "Player": SimpleNamespace(GetAccountEmail=lambda: "leader"),
            "GLOBAL_CACHE": SimpleNamespace(ShMem=ShMem()),
            "_log_multibox_approach_warning": lambda message: state["warnings"].append(message),
        }
        _load_functions(
            HELPERS,
            {
                "_wait_for_multibox_approach_ready",
                "_finish_multibox_approach_wait",
            },
            namespace,
            strip_imports=True,
        )
        return namespace, state, clock

    def _account(
        self,
        *,
        map_id: int = 1,
        x: float = 10.0,
        y: float = 10.0,
        target_id: int = 500,
    ):
        return SimpleNamespace(
            AgentData=SimpleNamespace(
                Map=SimpleNamespace(
                    MapID=map_id,
                    Region=2,
                    District=3,
                    Language=4,
                ),
                Pos=SimpleNamespace(x=x, y=y),
                TargetID=target_id,
            )
        )

    def _make_node(
        self,
        namespace: dict[str, Any],
        *,
        refs: list[tuple[str, int]] | None = None,
    ):
        target_key = namespace["_MULTIBOX_DIALOG_TARGET_KEY"]
        refs_key = namespace["_MULTIBOX_APPROACH_REFS_KEY"]
        blackboard: dict[str, Any] = {target_key: self.target_id}
        if refs is not None:
            blackboard[refs_key] = refs
        return SimpleNamespace(blackboard=blackboard)

    def test_wait_succeeds_when_follower_is_near_same_map_and_targeting(self) -> None:
        namespace, state, _clock = self._load_wait()
        state["accounts"]["alt-1"] = self._account()
        state["inboxes"][7] = SimpleNamespace(
            Active=False,
            ReceiverEmail="alt-1",
            SenderEmail="leader",
            Command=77,
        )
        node = self._make_node(namespace, refs=[("alt-1", 7)])
        action = namespace["_wait_for_multibox_approach_ready"](
            timeout_ms=100,
            poll_interval_ms=50,
        ).node.action_fn
        self.assertEqual(action(node), "SUCCESS")
        self.assertEqual(
            node.blackboard[namespace["_MULTIBOX_APPROACH_MISSING_KEY"]],
            [],
        )
        self.assertEqual(
            node.blackboard[namespace["_MULTIBOX_APPROACH_REFS_KEY"]],
            [],
        )

    def test_wait_fails_on_timeout_when_follower_is_far(self) -> None:
        namespace, state, clock = self._load_wait()
        state["accounts"]["alt-1"] = self._account(x=1000.0, y=1000.0)
        state["inboxes"][7] = SimpleNamespace(
            Active=False,
            ReceiverEmail="alt-1",
            SenderEmail="leader",
            Command=77,
        )
        node = self._make_node(namespace, refs=[("alt-1", 7)])
        action = namespace["_wait_for_multibox_approach_ready"](
            timeout_ms=100,
            poll_interval_ms=50,
        ).node.action_fn
        self.assertEqual(action(node), "RUNNING")
        missing = node.blackboard[namespace["_MULTIBOX_APPROACH_MISSING_KEY"]]
        self.assertTrue(missing[0].startswith("alt-1 (distance"))
        clock.now = 1002.0
        self.assertEqual(action(node), "FAILURE")
        self.assertTrue(state["warnings"])

    def test_wait_requires_matching_map_and_selected_target(self) -> None:
        namespace, state, _clock = self._load_wait()
        state["accounts"]["alt-1"] = self._account(map_id=99, target_id=123)
        state["inboxes"][7] = SimpleNamespace(
            Active=False,
            ReceiverEmail="alt-1",
            SenderEmail="leader",
            Command=77,
        )
        node = self._make_node(namespace, refs=[("alt-1", 7)])
        action = namespace["_wait_for_multibox_approach_ready"](
            timeout_ms=100,
            poll_interval_ms=50,
        ).node.action_fn
        self.assertEqual(action(node), "RUNNING")
        missing = node.blackboard[namespace["_MULTIBOX_APPROACH_MISSING_KEY"]][0]
        self.assertIn("map", missing)
        self.assertIn("target", missing)

    def test_wait_does_not_accept_ready_position_while_handler_is_active(self) -> None:
        namespace, state, clock = self._load_wait()
        state["accounts"]["alt-1"] = self._account()
        inbox = SimpleNamespace(
            Active=True,
            ReceiverEmail="alt-1",
            SenderEmail="leader",
            Command=77,
        )
        state["inboxes"][7] = inbox
        node = self._make_node(namespace, refs=[("alt-1", 7)])
        action = namespace["_wait_for_multibox_approach_ready"](
            timeout_ms=1000,
            poll_interval_ms=50,
        ).node.action_fn
        self.assertEqual(action(node), "RUNNING")
        self.assertIn(
            "handler",
            node.blackboard[namespace["_MULTIBOX_APPROACH_MISSING_KEY"]][0],
        )
        inbox.Active = False
        clock.now += 0.1
        self.assertEqual(action(node), "SUCCESS")

    def test_wait_without_recipients_and_invalid_target_paths(self) -> None:
        namespace, state, _clock = self._load_wait()
        node = self._make_node(namespace)
        action = namespace["_wait_for_multibox_approach_ready"](
            timeout_ms=100,
            poll_interval_ms=50,
        ).node.action_fn
        self.assertEqual(action(node), "SUCCESS")

        state["target_valid"] = False
        node = self._make_node(namespace, refs=[("alt-1", 7)])
        self.assertEqual(action(node), "FAILURE")
        self.assertEqual(
            node.blackboard[namespace["_MULTIBOX_APPROACH_MISSING_KEY"]],
            ["target"],
        )

    def test_send_helper_builds_the_new_shared_command(self) -> None:
        tree = ast.parse(HELPERS.read_text(encoding="utf-8-sig"))
        target_key = "_MULTIBOX_DIALOG_TARGET_KEY"
        refs_key = "_MULTIBOX_APPROACH_REFS_KEY"
        constants: dict[str, Any] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id in {target_key, refs_key}
                    ):
                        constants[target.id] = ast.literal_eval(node.value)

        class _SubtreeNode:
            def __init__(self, name: str, subtree_fn):
                self.name = name
                self.subtree_fn = subtree_fn

        class FakeBehaviorTree:
            SubtreeNode = _SubtreeNode

            def __init__(self, node):
                self.node = node

        namespace: dict[str, Any] = {
            **constants,
            "BehaviorTree": FakeBehaviorTree,
            "Range": SimpleNamespace(Nearby=SimpleNamespace(value=252.0)),
            "SharedCommandType": SimpleNamespace(ApproachInteractionTarget=77),
            "RoutinesBT": SimpleNamespace(
                Shared=SimpleNamespace(SendCommand=_step("send_command"))
            ),
        }
        _load_functions(
            HELPERS,
            {"_send_multibox_approach_target"},
            namespace,
            strip_imports=True,
        )
        tree_node = namespace["_send_multibox_approach_target"](
            timeout_ms=45000,
            log=True,
        )
        sent = tree_node.node.subtree_fn(
            SimpleNamespace(
                blackboard={namespace[target_key]: self.target_id}
            )
        )
        self.assertEqual(sent.kind, "send_command")
        self.assertEqual(sent.kwargs["command"], 77)
        self.assertEqual(
            sent.kwargs["params"],
            (500.0, 45000.0, 252.0, 0.0),
        )
        self.assertEqual(
            sent.kwargs["refs_blackboard_key"],
            namespace[refs_key],
        )
        self.assertIs(sent.kwargs["log"], True)


class TargetHelperSequencesTests(unittest.TestCase):
    def _build_helpers(self):
        def sequence(*children, name: str = ""):
            return SimpleNamespace(kind="sequence", name=name, children=list(children))

        namespace: dict[str, Any] = {
            "BehaviorTree": SimpleNamespace(Node=object),
            "Range": SimpleNamespace(Nearby=SimpleNamespace(value=252.0)),
            "_final_point": lambda _pos: SimpleNamespace(x=10.0, y=20.0),
            "_pause_heroai_for_action": lambda tree, suspend_shared_options=False: tree,
            "_capture_current_target": _step("capture"),
            "_send_multibox_approach_target": _step("send_approach"),
            "_wait_for_multibox_approach_ready": _step("wait_ready"),
            "_select_multibox_captured_target": _step("select_captured"),
            "_send_multibox_take_dialog_with_target": _step("remote_take"),
            "_send_multibox_auto_dialog": _step("remote_auto"),
            "_send_multibox_dialog_to_target": _step("remote_dialog"),
            "RoutinesBT": SimpleNamespace(
                Composite=SimpleNamespace(Sequence=sequence),
                Agents=SimpleNamespace(
                    TargetNearestNPCXY=_step("target_nearest"),
                    TargetAgentByModelID=_step("target_model"),
                ),
                Player=SimpleNamespace(
                    InteractTarget=_step("interact"),
                    SendAutomaticDialog=_step("local_auto"),
                    SendDialog=_step("local_dialog"),
                ),
            ),
        }
        _load_functions(
            WRAPPERS,
            {
                "_multibox_target_and_interaction_steps",
                "TargetNearestAndAutoDialog",
                "TargetNearestAndSendDialog",
                "TargetAgentByModelIDAndAutoDialog",
                "TargetAgentByModelIDAndSendDialog",
            },
            namespace,
        )
        return namespace

    def test_positional_target_helpers_require_followers_before_local_dialog(self) -> None:
        w = self._build_helpers()
        sync = dict(
            multi_account=True,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=45000,
        )
        expected_prefix = [
            "target_nearest",
            "capture",
            "send_approach",
            "wait_ready",
            "select_captured",
            "interact",
        ]

        auto = w["TargetNearestAndAutoDialog"](
            (10.0, 20.0),
            buttons=[0, 1],
            **sync,
        )
        self.assertEqual(
            [child.kind for child in auto.children[:6]],
            expected_prefix,
        )
        self.assertEqual(
            [child.kind for child in auto.children[6:]],
            ["sequence", "sequence"],
        )
        self.assertEqual(
            [child.kind for child in auto.children[6].children],
            ["local_auto", "remote_take"],
        )
        self.assertEqual(
            [child.kind for child in auto.children[7].children],
            ["local_auto", "remote_auto"],
        )
        self.assertEqual(auto.children[2].kwargs["timeout_ms"], 45000)
        self.assertEqual(auto.children[3].kwargs["timeout_ms"], 45000)

        manual = w["TargetNearestAndSendDialog"](
            (10.0, 20.0),
            dialog_id=0x84,
            **sync,
        )
        self.assertEqual(
            [child.kind for child in manual.children[:6]],
            expected_prefix,
        )
        self.assertEqual(
            [child.kind for child in manual.children[6:]],
            ["local_dialog", "remote_dialog"],
        )

    def test_model_target_helpers_require_followers_before_local_dialog(self) -> None:
        w = self._build_helpers()
        sync = dict(
            multi_account=True,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=55000,
        )
        auto = w["TargetAgentByModelIDAndAutoDialog"](
            321,
            buttons=[2],
            **sync,
        )
        self.assertEqual(
            [child.kind for child in auto.children[:6]],
            [
                "target_model",
                "capture",
                "send_approach",
                "wait_ready",
                "select_captured",
                "interact",
            ],
        )
        self.assertEqual(
            [child.kind for child in auto.children[6:]],
            ["sequence"],
        )
        self.assertEqual(
            [child.kind for child in auto.children[6].children],
            ["local_auto", "remote_take"],
        )
        self.assertEqual(auto.children[2].kwargs["timeout_ms"], 55000)

        manual = w["TargetAgentByModelIDAndSendDialog"](
            321,
            dialog_id=0x84,
            **sync,
        )
        self.assertEqual(
            [child.kind for child in manual.children[:6]],
            [
                "target_model",
                "capture",
                "send_approach",
                "wait_ready",
                "select_captured",
                "interact",
            ],
        )
        self.assertEqual(
            [child.kind for child in manual.children[6:]],
            ["local_dialog", "remote_dialog"],
        )

    def test_sync_is_off_by_default_and_does_not_insert_pre_approach(self) -> None:
        w = self._build_helpers()
        auto = w["TargetNearestAndAutoDialog"](
            (10.0, 20.0),
            buttons=[0],
            multi_account=True,
        )
        self.assertEqual(
            [child.kind for child in auto.children[:4]],
            [
                "target_nearest",
                "interact",
                "capture",
                "sequence",
            ],
        )
        self.assertEqual(
            [child.kind for child in auto.children[3].children],
            ["local_auto", "remote_take"],
        )
        self.assertNotIn("send_approach", [child.kind for child in auto.children])


if __name__ == "__main__":
    unittest.main()
