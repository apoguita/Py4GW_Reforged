"""Offline composition tests for model-aware NPC movement/dialog wrappers.

Run: python "Examples and tests/tests/test_model_npc_dialog_wrappers.py"
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[2]
WRAPPERS = ROOT / "Sources" / "ApoSource" / "ApoBottingLib" / "wrappers.py"
MOVEMENT = (
    ROOT
    / "Py4GWCoreLib"
    / "routines_src"
    / "behaviourtrees_src"
    / "movement.py"
)

RANGE = SimpleNamespace(
    Nearby=SimpleNamespace(value=252.0),
    Adjacent=SimpleNamespace(value=166.0),
)


def _step(kind: str):
    def build(*args, **kwargs):
        return SimpleNamespace(kind=kind, args=args, kwargs=kwargs)

    return build


def _sequence(*children, **kwargs):
    return SimpleNamespace(
        kind="sequence",
        name=kwargs.get("name"),
        children=list(children),
    )


def _runtime_pause(name: str, builder, pause_on_combat=None):
    return SimpleNamespace(
        kind="runtime_pause",
        name=name,
        pause=pause_on_combat,
        child=builder(pause_on_combat),
    )


def _compile_functions(path: Path, names: set[str]):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    selected = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    assert {node.name for node in selected} == names
    future = ast.ImportFrom(
        module="__future__",
        names=[ast.alias(name="annotations")],
        level=0,
    )
    module = ast.Module(body=[future, *selected], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, str(path), "exec")


def _load_wrapper_builders():
    names = {
        "MoveToModelID",
        "MoveAndAutoDialogByModelID",
        "MoveAndDialogByModelID",
        "MoveAndAutoDialog",
        "MoveAndDialog",
    }
    namespace = {
        "Range": RANGE,
        "RoutinesBT": SimpleNamespace(
            Composite=SimpleNamespace(Sequence=_sequence),
            Movement=SimpleNamespace(
                _move_to_model_id=_step("internal_move_to_model_id")
            ),
        ),
        "Move": _step("positional_move"),
        "_wait_until_player_stops_moving": _step("wait_stop"),
        "Wait": _step("wait"),
        "_POST_MOVEMENT_SETTLE_MS": 150.0,
        "TargetNearestAndAutoDialog": _step("target_nearest_auto"),
        "TargetNearestAndSendDialog": _step("target_nearest_send"),
        "TargetAgentByModelIDAndAutoDialog": _step("target_model_auto"),
        "TargetAgentByModelIDAndSendDialog": _step("target_model_send"),
        "_movement_with_runtime_pause": _runtime_pause,
    }
    exec(_compile_functions(WRAPPERS, names), namespace)
    return namespace


class _SequenceNode:
    def __init__(self, name: str, children):
        self.name = name
        self.children = children


class _SubtreeNode:
    def __init__(self, name: str, subtree_fn):
        self.name = name
        self.subtree_fn = subtree_fn


class _FakeBehaviorTree:
    SequenceNode = _SequenceNode
    SubtreeNode = _SubtreeNode

    def __init__(self, node):
        self.root = node


class _StripImports(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        return None


def _load_model_move_helper():
    tree = ast.parse(
        MOVEMENT.read_text(encoding="utf-8-sig"),
        filename=str(MOVEMENT),
    )
    method = None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "BTMovement":
            for child in node.body:
                if (
                    isinstance(child, ast.FunctionDef)
                    and child.name == "_move_to_model_id"
                ):
                    method = child
                    break
    assert method is not None
    method.decorator_list = []
    method = _StripImports().visit(method)
    future = ast.ImportFrom(
        module="__future__",
        names=[ast.alias(name="annotations")],
        level=0,
    )
    module = ast.Module(body=[future, method], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {
        "Range": RANGE,
        "BehaviorTree": _FakeBehaviorTree,
        "BTAgents": SimpleNamespace(
            GetAgentIDByModelID=_step("get_agent_id_by_model")
        ),
        "BTMovement": SimpleNamespace(Move=_step("movement_move")),
        "Agent": SimpleNamespace(GetXY=lambda _agent_id: (10.0, 20.0)),
    }
    exec(compile(module, str(MOVEMENT), "exec"), namespace)
    return namespace["_move_to_model_id"]


class ModelDialogWrapperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = _load_wrapper_builders()

    def test_positional_auto_dialog_keeps_its_composition(self) -> None:
        tree = self.w["MoveAndAutoDialog"](
            (10, 20),
            buttons=[1, 2],
            target_distance=200.0,
            move_tolerance=99.0,
            pause_on_combat=False,
            flag_heroes_to_waypoint=True,
            log=True,
            multi_account=True,
        )
        self.assertEqual(tree.name, "MoveAndAutoDialog")
        self.assertEqual(
            [child.kind for child in tree.children],
            ["positional_move", "wait_stop", "wait", "target_nearest_auto"],
        )
        move = tree.children[0]
        self.assertEqual(move.kwargs["pos"], (10, 20))
        self.assertEqual(move.kwargs["tolerance"], 99.0)
        self.assertIs(move.kwargs["pause_on_combat"], False)
        self.assertIs(move.kwargs["flag_heroes_to_waypoint"], True)
        self.assertIs(move.kwargs["ignore_destination_obstacles"], True)
        self.assertIs(move.kwargs["log"], True)
        target = tree.children[3]
        self.assertEqual(target.kwargs["buttons"], [1, 2])
        self.assertEqual(target.kwargs["target_distance"], 200.0)
        self.assertIs(target.kwargs["log"], True)
        self.assertIs(target.kwargs["multi_account"], True)

    def test_positional_manual_dialog_keeps_its_composition(self) -> None:
        tree = self.w["MoveAndDialog"](
            (30, 40),
            dialog_id=0x84,
            target_distance=180.0,
            move_tolerance=91.0,
            pause_on_combat=True,
            flag_heroes_to_waypoint=True,
            log=True,
            multi_account=False,
        )
        self.assertEqual(tree.name, "MoveAndDialog")
        self.assertEqual(
            [child.kind for child in tree.children],
            ["positional_move", "wait_stop", "wait", "target_nearest_send"],
        )
        move = tree.children[0]
        self.assertEqual(move.kwargs["pos"], (30, 40))
        self.assertEqual(move.kwargs["tolerance"], 91.0)
        self.assertIs(move.kwargs["pause_on_combat"], True)
        target = tree.children[3]
        self.assertEqual(target.kwargs["dialog_id"], 0x84)
        self.assertEqual(target.kwargs["target_distance"], 180.0)
        self.assertIs(target.kwargs["multi_account"], False)

    def test_model_auto_dialog_takes_precedence_and_forwards_parameters(self) -> None:
        tree = self.w["MoveAndAutoDialog"](
            pos=(1, 2),
            buttons=[0, 1],
            target_distance=77.0,
            move_tolerance=88.0,
            pause_on_combat=False,
            flag_heroes_to_waypoint=True,
            log=True,
            multi_account=True,
            use_npc_model_or_enc_str=6725,
        )
        self.assertEqual(tree.name, "MoveAndAutoDialogByModelID")
        self.assertEqual(
            [child.kind for child in tree.children],
            ["runtime_pause", "wait_stop", "wait", "target_model_auto"],
        )
        move = tree.children[0]
        self.assertEqual(move.name, "MoveToModelID")
        self.assertIs(move.pause, False)
        internal = move.child
        self.assertEqual(internal.kind, "internal_move_to_model_id")
        self.assertEqual(internal.kwargs["modelID_or_encStr"], 6725)
        self.assertEqual(internal.kwargs["move_tolerance"], 88.0)
        self.assertIs(internal.kwargs["pause_on_combat"], False)
        self.assertIs(internal.kwargs["flag_heroes_to_waypoint"], True)
        self.assertIs(internal.kwargs["ignore_destination_obstacles"], True)
        self.assertIs(internal.kwargs["log"], True)
        self.assertNotIn("target_distance", internal.kwargs)
        target = tree.children[3]
        self.assertEqual(target.kwargs["modelID_or_encStr"], 6725)
        self.assertEqual(target.kwargs["buttons"], [0, 1])
        self.assertIs(target.kwargs["multi_account"], True)
        self.assertNotIn("target_distance", target.kwargs)

    def test_model_manual_dialog_takes_precedence_and_forwards_parameters(self) -> None:
        tree = self.w["MoveAndDialog"](
            pos=(1, 2),
            dialog_id=0x84,
            move_tolerance=66.0,
            pause_on_combat=True,
            flag_heroes_to_waypoint=True,
            log=True,
            multi_account=True,
            use_npc_model_or_enc_str="encoded-npc-model",
        )
        self.assertEqual(tree.name, "MoveAndDialogByModelID")
        self.assertEqual(
            [child.kind for child in tree.children],
            ["runtime_pause", "wait_stop", "wait", "target_model_send"],
        )
        move = tree.children[0]
        self.assertEqual(move.name, "MoveToModelID")
        self.assertIs(move.pause, True)
        internal = move.child
        self.assertEqual(
            internal.kwargs["modelID_or_encStr"], "encoded-npc-model"
        )
        self.assertEqual(internal.kwargs["move_tolerance"], 66.0)
        self.assertIs(internal.kwargs["pause_on_combat"], True)
        self.assertIs(internal.kwargs["flag_heroes_to_waypoint"], True)
        self.assertIs(internal.kwargs["ignore_destination_obstacles"], True)
        target = tree.children[3]
        self.assertEqual(target.kwargs["modelID_or_encStr"], "encoded-npc-model")
        self.assertEqual(target.kwargs["dialog_id"], 0x84)
        self.assertIs(target.kwargs["multi_account"], True)

    def test_missing_position_and_model_fails_at_construction(self) -> None:
        with self.assertRaises(ValueError):
            self.w["MoveAndAutoDialog"]()
        with self.assertRaises(ValueError):
            self.w["MoveAndDialog"]()

    def test_positional_wrappers_forward_sync_options(self) -> None:
        auto = self.w["MoveAndAutoDialog"](
            (1, 2),
            multi_account=True,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=45000,
        )
        self.assertIs(
            auto.children[3].kwargs["sync_followers_before_interaction"],
            True,
        )
        self.assertEqual(
            auto.children[3].kwargs["follower_approach_timeout_ms"],
            45000,
        )

        manual = self.w["MoveAndDialog"](
            (1, 2),
            dialog_id=0x84,
            multi_account=True,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=45000,
        )
        self.assertIs(
            manual.children[3].kwargs["sync_followers_before_interaction"],
            True,
        )
        self.assertEqual(
            manual.children[3].kwargs["follower_approach_timeout_ms"],
            45000,
        )

    def test_model_wrappers_forward_sync_options(self) -> None:
        auto = self.w["MoveAndAutoDialog"](
            pos=None,
            multi_account=True,
            use_npc_model_or_enc_str=321,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=55000,
        )
        self.assertEqual(auto.children[3].kind, "target_model_auto")
        self.assertIs(
            auto.children[3].kwargs["sync_followers_before_interaction"],
            True,
        )
        self.assertEqual(
            auto.children[3].kwargs["follower_approach_timeout_ms"],
            55000,
        )

        manual = self.w["MoveAndDialog"](
            pos=None,
            dialog_id=0x84,
            multi_account=True,
            use_npc_model_or_enc_str=321,
            sync_followers_before_interaction=True,
            follower_approach_timeout_ms=55000,
        )
        self.assertEqual(manual.children[3].kind, "target_model_send")
        self.assertIs(
            manual.children[3].kwargs["sync_followers_before_interaction"],
            True,
        )
        self.assertEqual(
            manual.children[3].kwargs["follower_approach_timeout_ms"],
            55000,
        )

    def test_model_variants_keep_existing_defaults(self) -> None:
        auto = self.w["MoveAndAutoDialogByModelID"](321)
        auto_move = auto.children[0].child
        self.assertEqual(auto_move.kwargs["move_tolerance"], 166.0)
        self.assertIsNone(auto_move.kwargs["pause_on_combat"])
        self.assertIs(auto_move.kwargs["ignore_destination_obstacles"], True)
        auto_target = auto.children[3]
        self.assertEqual(auto_target.kwargs["buttons"], 0)
        self.assertIs(auto_target.kwargs["multi_account"], False)

        manual = self.w["MoveAndDialogByModelID"](321, 0x84)
        manual_move = manual.children[0].child
        self.assertEqual(manual_move.kwargs["move_tolerance"], 166.0)
        self.assertIsNone(manual_move.kwargs["pause_on_combat"])
        manual_target = manual.children[3]
        self.assertEqual(manual_target.kwargs["dialog_id"], 0x84)
        self.assertIs(manual_target.kwargs["multi_account"], False)

    def test_direct_model_variants_accept_tolerance_and_pause(self) -> None:
        auto = self.w["MoveAndAutoDialogByModelID"](
            777,
            button_number=[2, 3],
            flag_heroes_to_waypoint=True,
            log=True,
            multi_account=True,
            move_tolerance=55.0,
            pause_on_combat=False,
        )
        auto_move = auto.children[0].child
        self.assertEqual(auto_move.kwargs["move_tolerance"], 55.0)
        self.assertIs(auto_move.kwargs["pause_on_combat"], False)
        self.assertEqual(auto.children[3].kwargs["buttons"], [2, 3])
        self.assertIs(auto.children[3].kwargs["multi_account"], True)

        manual = self.w["MoveAndDialogByModelID"](
            777,
            dialog_id=0x99,
            move_tolerance=44.0,
            pause_on_combat=True,
        )
        manual_move = manual.children[0].child
        self.assertEqual(manual_move.kwargs["move_tolerance"], 44.0)
        self.assertIs(manual_move.kwargs["pause_on_combat"], True)
        self.assertEqual(manual.children[3].kwargs["dialog_id"], 0x99)


class ModelMovementToleranceTests(unittest.TestCase):
    def test_tolerance_reaches_the_movement_step(self) -> None:
        build = _load_model_move_helper()
        tree = build(
            "model-id",
            pause_on_combat=False,
            flag_heroes_to_waypoint=True,
            log=True,
            ignore_destination_obstacles=True,
            move_tolerance=77.0,
        )
        self.assertEqual(tree.root.name, "MoveToModelID")
        resolve = tree.root.children[1].subtree_fn
        node = SimpleNamespace(blackboard={"result": 42})
        move = resolve(node)
        self.assertEqual(move.kind, "movement_move")
        self.assertEqual(move.kwargs["x"], 10.0)
        self.assertEqual(move.kwargs["y"], 20.0)
        self.assertEqual(move.kwargs["tolerance"], 77.0)
        self.assertIs(move.kwargs["pause_on_combat"], False)
        self.assertIs(move.kwargs["flag_heroes_to_waypoint"], True)
        self.assertIs(move.kwargs["ignore_destination_obstacles"], True)
        self.assertIs(move.kwargs["log"], True)
        self.assertEqual(node.blackboard["resolved_agent_id"], 42)
        self.assertEqual(node.blackboard["resolved_agent_xy"], (10.0, 20.0))

    def test_default_tolerance_is_unchanged(self) -> None:
        build = _load_model_move_helper()
        tree = build("model-id")
        resolve = tree.root.children[1].subtree_fn
        node = SimpleNamespace(blackboard={"result": 42})
        move = resolve(node)
        self.assertEqual(move.kwargs["tolerance"], 166.0)
        self.assertIs(move.kwargs["pause_on_combat"], True)
        self.assertIs(move.kwargs["flag_heroes_to_waypoint"], False)
        self.assertIs(move.kwargs["ignore_destination_obstacles"], False)


if __name__ == "__main__":
    unittest.main()
