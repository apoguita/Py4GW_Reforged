"""Offline tests for TakeBlessing's Norn challenge mode.

The real functions are lifted out of wrappers.py and run against a small fake
behavior-tree runtime and a scripted Norn hunter, so the flow (talk, accept,
fight, talk again) is exercised without the game client.
"""
from __future__ import annotations

import ast
import sys
import types
import unittest
from enum import Enum
from pathlib import Path
from typing import Any
from typing import Callable
from typing import cast
from unittest import mock

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
WRAPPERS = ROOT / "apps/py4gw/engine/bot_building/botting_tree/steps/wrappers.py"
HUNTER_NAME = "\\x8102\\x24DD\\xAE9D\\xFC30\\x120C"
OTHER_NAME = "\\x8102\\x24D8\\xE982\\xB7FA\\x4F0A"


class State(Enum):
    RUNNING = 1
    SUCCESS = 2
    FAILURE = 3


class World:
    """A scripted Norn hunter and the dialog/effect state the flow reads."""

    def __init__(self, offers_challenge: bool = True, turns_hostile: bool = True) -> None:
        self.clock = 0
        self.agents: dict[int, dict[str, Any]] = {
            10: {"name": HUNTER_NAME, "model": 6425, "xy": (100.0, 0.0), "allegiance": 6},
            11: {"name": OTHER_NAME, "model": 6425, "xy": (60.0, 0.0), "allegiance": 6},
        }
        self.offers_challenge = offers_challenge
        self.turns_hostile = turns_hostile
        self.dialog_visible = False
        self.buttons = 0
        self.target = 0
        self.interactions: list[int] = []
        self.clicks: list[int] = []
        self.moves: list[Any] = []
        self.effects: list[int] = []
        self.hostile_at: int | None = None
        self.friendly_at: int | None = None

    def update(self) -> None:
        if self.hostile_at is not None and self.clock >= self.hostile_at:
            self.agents[10]["allegiance"] = 3
            self.hostile_at = None
            self.friendly_at = self.clock + 30_000
        if self.friendly_at is not None and self.clock >= self.friendly_at:
            self.agents[10]["allegiance"] = 6
            self.agents[10]["xy"] = (700.0, 0.0)
            self.friendly_at = None

    def interact(self) -> None:
        self.interactions.append(self.target)
        if self.target != 10:
            return
        if len(self.interactions) == 1 and not self.offers_challenge:
            return
        self.dialog_visible, self.buttons = True, 1

    def click(self, button: int) -> None:
        self.clicks.append(button)
        self.dialog_visible, self.buttons = False, 0
        if len(self.clicks) == 1 and self.turns_hostile:
            self.hostile_at = self.clock + 1_000
        elif len(self.clicks) == 2:
            self.effects.append(2469)


class Node:
    blackboard: dict[str, Any] = {}

    def tick(self) -> State:
        raise NotImplementedError


class Action(Node):
    def __init__(self, fn: Callable[["Node"], State]) -> None:
        self.fn = fn

    def tick(self) -> State:
        return self.fn(self)


class WaitUntil(Node):
    def __init__(self, world: World, condition_fn: Callable[["Node"], State], timeout_ms: int) -> None:
        self.world, self.fn, self.timeout_ms, self.started = world, condition_fn, timeout_ms, None

    def tick(self) -> State:
        if self.started is None:
            self.started = self.world.clock
        if self.world.clock - self.started > self.timeout_ms:
            return State.FAILURE
        return self.fn(self)


class Seq(Node):
    def __init__(self, children: list[Node]) -> None:
        self.children, self.index = list(children), 0

    def tick(self) -> State:
        while self.index < len(self.children):
            result = self.children[self.index].tick()
            if result is not State.SUCCESS:
                return result
            self.index += 1
        return State.SUCCESS


class Sub(Node):
    def __init__(self, fn: Callable[["Node"], Node]) -> None:
        self.fn, self.child = fn, None

    def tick(self) -> State:
        if self.child is None:
            self.child = self.fn(self)
        return self.child.tick()


def _done() -> Node:
    return Action(lambda _node: State.SUCCESS)


def _build(world: World) -> dict[str, Any]:
    """Exec the real Norn functions from wrappers.py against fakes for `world`."""
    names = {"_find_identity_agent", "_agent_is_hostile", "_blessing_effect_signature", "_take_norn_challenge_blessing", "TakeBlessing"}
    tree = ast.parse(WRAPPERS.read_text(encoding="utf-8"), filename=str(WRAPPERS))
    body: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            body.append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id.startswith(("_NORN_", "NORN_")) for t in targets):
                body.append(node)

    def _act(effect: Callable[[], None]) -> Node:
        def _fn(_node: Node) -> State:
            effect()
            return State.SUCCESS
        return Action(_fn)

    behavior_tree = types.SimpleNamespace(
        NodeState=State,
        Node=Node,
        ActionNode=lambda name, action_fn, **_kw: Action(action_fn),
        WaitUntilNode=lambda name, condition_fn, throttle_interval_ms, timeout_ms: WaitUntil(world, condition_fn, timeout_ms),
    )

    def _behavior_tree(node: Node) -> Node:
        return node

    for attr in ("NodeState", "Node", "ActionNode", "WaitUntilNode"):
        setattr(_behavior_tree, attr, getattr(behavior_tree, attr))

    player = types.SimpleNamespace(
        ChangeTarget=lambda agent_id, log=False: _act(lambda: setattr(world, "target", agent_id)),
        InteractTarget=lambda log=False: _act(world.interact),
        SendAutomaticDialog=lambda button_number, log=False: _act(lambda: world.click(button_number)),
    )
    namespace: dict[str, Any] = {
        "BehaviorTree": _behavior_tree,
        "RoutinesBT": types.SimpleNamespace(
            Player=player,
            Composite=types.SimpleNamespace(Sequence=lambda *children, name="": Seq(list(children))),
        ),
        "Sequence": lambda name, children: Seq(list(children)),
        "Subtree": lambda name, subtree_fn: Sub(subtree_fn),
        "Succeeder": lambda name="": _done(),
        "Failer": lambda name="": Action(lambda _node: State.FAILURE),
        "Move": lambda pos, **_kw: _act(lambda: world.moves.append(pos)),
        "Wait": lambda duration_ms, log=False: _done(),
        "LogMessage": lambda message: _done(),
        "_wait_until_player_stops_moving": lambda log=False: _done(),
        "_pause_heroai_for_action": lambda tree, suspend_shared_options=False: tree,
        "_final_point": lambda pos: types.SimpleNamespace(x=pos[0], y=pos[1]),
        "_POST_MOVEMENT_SETTLE_MS": 0,
        "PointOrPath": object,
        "SequenceABC": list,
        "cast": cast,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), str(WRAPPERS), "exec", dont_inherit=True), namespace)
    return namespace


def _fake_modules(world: World) -> dict[str, types.ModuleType]:
    def module(name: str, **attrs: Any) -> types.ModuleType:
        mod = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(mod, key, value)
        return mod

    agent = types.SimpleNamespace(
        IsValid=lambda agent_id: agent_id in world.agents,
        IsLiving=lambda agent_id: agent_id in world.agents,
        GetEncNameStrByID=lambda agent_id, literal=False: world.agents[agent_id]["name"],
        GetModelID=lambda agent_id: world.agents[agent_id]["model"],
        GetXY=lambda agent_id: world.agents[agent_id]["xy"],
        GetAllegiance=lambda agent_id: (world.agents[agent_id]["allegiance"], ""),
    )
    effects = types.SimpleNamespace(
        GetEffects=lambda _agent_id: [types.SimpleNamespace(skill_id=s, attribute_level=1) for s in world.effects],
        GetBuffs=lambda _agent_id: [],
    )
    return {
        "py4gw": module("py4gw"),
        "py4gw.engine.game.Agent": module("py4gw.engine.game.Agent", Agent=agent),
        "py4gw.engine.game.AgentArray": module("py4gw.engine.game.AgentArray", AgentArray=types.SimpleNamespace(GetAgentArray=lambda: list(world.agents))),
        "py4gw.engine.game.UIManager": module("py4gw.engine.game.UIManager", UIManager=types.SimpleNamespace(
            IsNPCDialogVisible=lambda: world.dialog_visible,
            GetDialogButtonCount=lambda: world.buttons,
        )),
        "py4gw.Py4GWcorelib": module("py4gw.Py4GWcorelib", Utils=types.SimpleNamespace(GetBaseTimestamp=lambda: world.clock)),
        "py4gw.engine.game.Effect": module("py4gw.engine.game.Effect", Effects=effects),
        "py4gw.engine.game.Player": module("py4gw.engine.game.Player", Player=types.SimpleNamespace(GetAgentID=lambda: 1)),
    }


def _run(world: World, max_ms: int = 200_000) -> State:
    with mock.patch.dict(sys.modules, _fake_modules(world)):
        Node.blackboard = {}
        root = _build(world)["TakeBlessing"](
            (90.0, 0.0), norn_challenge=True, target_xy=(100.0, 0.0), encoded_name=HUNTER_NAME, model_id=6425,
        )
        while world.clock <= max_ms:
            world.update()
            result = root.tick()
            if result is not State.RUNNING:
                return result
            world.clock += 100
    raise AssertionError("Norn blessing tree never finished")


class TakeNornBlessingTests(unittest.TestCase):
    def test_no_dialog_means_nothing_to_do(self) -> None:
        world = World(offers_challenge=False)
        self.assertIs(_run(world), State.SUCCESS)
        self.assertEqual(world.interactions, [10])
        self.assertEqual(world.clicks, [])
        self.assertEqual(Node.blackboard["norn_blessing_outcome"], "no_dialog")

    def test_challenge_is_accepted_fought_and_completed(self) -> None:
        world = World()
        self.assertIs(_run(world), State.SUCCESS)
        self.assertEqual(world.interactions, [10, 10], "talks to the same hunter before and after the fight")
        self.assertEqual(world.clicks, [0, 0], "accepts the challenge, then takes the blessing")
        self.assertEqual(world.moves[-1], (700.0, 0.0), "walks to where the hunter ended the fight")
        self.assertGreaterEqual(world.clock, 31_000, "waits for the fight to end")

    def test_hunter_that_never_turns_hostile_fails_the_step(self) -> None:
        world = World(turns_hostile=False)
        self.assertIs(_run(world), State.FAILURE)
        self.assertEqual(world.clicks, [0])

    def test_targets_the_named_hunter_not_the_nearest_same_model_npc(self) -> None:
        world = World(offers_challenge=False)
        _run(world)
        self.assertEqual(world.interactions, [10])

    def test_norn_mode_requires_an_identity(self) -> None:
        world = World()
        with mock.patch.dict(sys.modules, _fake_modules(world)):
            take_blessing = _build(world)["TakeBlessing"]
            with self.assertRaisesRegex(ValueError, "encoded_name or model_id"):
                take_blessing((0.0, 0.0), norn_challenge=True)
            with self.assertRaisesRegex(ValueError, "faction"):
                take_blessing((0.0, 0.0), faction="luxon", norn_challenge=True, model_id=6425)


if __name__ == "__main__":
    unittest.main()
