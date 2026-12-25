"""Factions runner (Vizunah Square): the option services, the fight leash's legs, the escorts' spot,
the loop helpers (Child, Fight), run from the real modules with the game modules stubbed.
"""

from __future__ import annotations

import enum
import importlib
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class NodeState(enum.Enum):
    RUNNING = 0
    SUCCESS = 1
    FAILURE = 2


class FakeBehaviorTree:
    NodeState = NodeState

    class Node:
        pass

    def __init__(self, root: Any = None) -> None:
        self.root = root
        self.blackboard: dict[str, Any] = {}


class FakeTree:
    """A child tree for Child: returns the given states in turn."""

    def __init__(self, *states: NodeState) -> None:
        self.states = list(states)
        self.blackboard: dict[str, Any] = {}
        self.resets = 0

    def tick(self) -> NodeState:
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def reset(self) -> None:
        self.resets += 1


def _stub(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__path__ = []  # type: ignore[attr-defined]  # a package, for the submodules
    cache: dict[str, Any] = {}

    def __getattr__(attr: str) -> Any:
        if attr.startswith("__"):
            raise AttributeError(attr)
        return cache.setdefault(attr, mock.MagicMock(name=f"{name}.{attr}"))

    module.__getattr__ = __getattr__  # type: ignore[attr-defined]
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


_STUBBED = (
    "PyImGui", "Py4GWCoreLib", "Py4GWCoreLib.Agent", "Py4GWCoreLib.AgentArray", "Py4GWCoreLib.Context",
    "Py4GWCoreLib.GlobalCache", "Py4GWCoreLib.HeroesAndPets", "Py4GWCoreLib.Listeners", "Py4GWCoreLib.Map",
    "Py4GWCoreLib.Party", "Py4GWCoreLib.Player", "Py4GWCoreLib.Routines", "Py4GWCoreLib.UIManager",
    "Py4GWCoreLib.enums", "Py4GWCoreLib.native_src", "Py4GWCoreLib.native_src.internals",
    "Py4GWCoreLib.native_src.internals.types", "Py4GWCoreLib.py4gwcorelib_src",
    "Py4GWCoreLib.py4gwcorelib_src.Console", "Py4GWCoreLib.py4gwcorelib_src.Settings",
    "Py4GWCoreLib.py4gwcorelib_src.Utils", "Py4GWCoreLib.routines_src", "Py4GWCoreLib.routines_src.behaviourtrees_src",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.agents",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.botting_movement",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.composite",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.consumables",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.map", "Py4GWCoreLib.routines_src.behaviourtrees_src.movement",
    "Py4GWCoreLib.routines_src.behaviourtrees_src.party",
)


def _load() -> tuple[Any, Any, Any, dict[str, types.ModuleType]]:
    stubs = {name: _stub(name) for name in _STUBBED}
    stubs["Py4GWCoreLib.py4gwcorelib_src.BehaviorTree"] = _stub(
        "Py4GWCoreLib.py4gwcorelib_src.BehaviorTree", BehaviorTree=FakeBehaviorTree)
    for name in [n for n in sys.modules if n.startswith("Sources.FactionsRunner")]:
        del sys.modules[name]
    with mock.patch.dict(sys.modules, stubs):
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        mission = importlib.import_module("Sources.FactionsRunner.mission")
        consumables = importlib.import_module("Sources.FactionsRunner.consumables")
        vizunah = importlib.import_module("Sources.FactionsRunner.vizunah_square")
    return mission, consumables, vizunah, stubs


M, C, V, STUBS = _load()


class Clock:
    def __init__(self) -> None:
        self.ms = 100_000

    def __call__(self) -> int:
        return self.ms


class OptionServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[tuple[int, dict[str, Any]]] = []

        def upkeep(model: int, **kwargs: Any) -> str:
            self.calls.append((model, kwargs))
            return f"tree:{model}"

        self.upkeep = mock.patch.object(C.BTConsumables, "Upkeep", side_effect=upkeep)
        self.upkeep.start()
        self.addCleanup(self.upkeep.stop)

    def _built(self, options: Any) -> list[tuple[int, dict[str, Any]]]:
        self.calls.clear()
        for _name, build in C.service_steps(options):
            build()
        return list(self.calls)

    def test_no_options_no_services(self) -> None:
        self.assertEqual(C.service_steps(C.Options()), [])

    def test_conset_uses_the_trifecta_first(self) -> None:
        built = self._built(C.Options(conset=True))

        self.assertEqual([m for m, _ in built],
                         [C.TRIFECTA, C.ESSENCE_OF_CELERITY, C.ARMOR_OF_SALVATION, C.GRAIL_OF_MIGHT])
        self.assertIsNone(built[0][1]["defer_to_model_ids"])
        for _model, kwargs in built[1:]:
            self.assertEqual(kwargs["defer_to_model_ids"], [C.TRIFECTA])

    def test_pcons_defer_to_the_feast_only_for_what_it_holds(self) -> None:
        built = self._built(C.Options(pcons=True))

        self.assertEqual(built[0][0], C.FEAST)
        held = built[1:1 + C.FEAST_COUNT]
        extra = built[1 + C.FEAST_COUNT:]
        self.assertTrue(all(kwargs["defer_to_model_ids"] == [C.FEAST] for _, kwargs in held))
        self.assertEqual([m for m, _ in extra], list(C.PCONS[C.FEAST_COUNT:]))
        self.assertTrue(all(kwargs["defer_to_model_ids"] is None for _, kwargs in extra))

    def test_dp_removers_go_in_order_below_the_morale_floor(self) -> None:
        built = self._built(C.Options(dp_removal=True))

        self.assertEqual([m for m, _ in built], list(C.DP_REMOVERS))
        for i, (_model, kwargs) in enumerate(built):
            self.assertEqual(kwargs["target_morale"], 100 + C.DP_MIN_MORALE)
            expected = list(C.DP_REMOVERS[:i]) if i else None
            self.assertEqual(kwargs["defer_to_model_ids"], expected)

    def test_service_names_are_unique(self) -> None:
        names = [name for name, _ in C.service_steps(C.Options(conset=True, pcons=True, birds_eye=True,
                                                                dp_removal=True))]
        self.assertEqual(len(names), len(set(names)))


class FightLeashTests(unittest.TestCase):
    """fight_leash: Mhenlo to the square, Togo after it (Mhenlo while foes are on him), the hold's pin."""

    def setUp(self) -> None:
        self.npcs: dict[int, tuple[float, float]] = {V.MHENLO: (100.0, 0.0), V.TOGO: (0.0, 200.0)}
        self.dead: set[int] = set()
        self.foes_at: dict[tuple[float, float], list[int]] = {}
        self.me = (0.0, 0.0)
        patches = [
            mock.patch.object(M, "player_xy", lambda: self.me),
            mock.patch.object(M, "find_npc", lambda model, _near: model if model in self.npcs else 0),
            mock.patch.object(M, "agent_xy", lambda agent: self.npcs[agent]),
            mock.patch.object(M, "is_dead", lambda agent: agent in self.dead),
            mock.patch.object(M, "foes_near", lambda spot, _rng, ignore=None: self.foes_at.get(spot, [])),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(setattr, V.S, "leg", V.NO_LEG)

    def test_no_leash_out_of_a_fight(self) -> None:
        V.S.leg = V.TO_SQUARE_LEG
        self.assertIsNone(V.fight_leash())

    def test_to_the_square_the_leash_is_on_mhenlo(self) -> None:
        V.S.leg = V.TO_SQUARE_LEG
        self.foes_at[self.me] = [7]
        self.assertEqual(V.fight_leash(), ((100.0, 0.0), V.ESCORT_LEASH))

    def test_with_togo_it_moves_to_mhenlo_while_foes_are_on_him(self) -> None:
        V.S.leg = V.TOGO_LEG
        self.foes_at[self.me] = [7]
        self.assertEqual(V.fight_leash(), ((0.0, 200.0), V.ESCORT_LEASH))

        self.foes_at[(100.0, 0.0)] = [8]
        self.assertEqual(V.fight_leash(), ((100.0, 0.0), V.ESCORT_LEASH))

    def test_a_dead_escort_drops_the_leash(self) -> None:
        V.S.leg = V.TO_SQUARE_LEG
        self.foes_at[self.me] = [7]
        self.dead.add(V.MHENLO)
        self.assertIsNone(V.fight_leash())

    def test_holding_the_leash_is_on_the_pin(self) -> None:
        V.S.leg = V.HOLD_LEG
        V.S.pin = (500.0, 500.0)
        self.foes_at[self.me] = [7]
        self.assertEqual(V.fight_leash(), ((500.0, 500.0), V.HOLD_LEASH))


class EscortsTests(unittest.TestCase):
    def test_pin_between_the_escorts_near_the_square_else_the_square(self) -> None:
        sx, sy = V.SQUARE
        spots = {V.TOGO: (sx + 100.0, sy), V.MHENLO: (sx - 300.0, sy + 200.0)}
        with mock.patch.object(M, "find_npc", lambda model, _near: model), \
                mock.patch.object(M, "agent_xy", lambda agent: spots[agent]), \
                mock.patch.object(M, "is_dead", lambda _agent: False):
            self.assertEqual(V.escorts_at(), (sx - 100.0, sy + 100.0))

            spots[V.MHENLO] = (sx + 5000.0, sy)  # too far from the square: left out
            self.assertEqual(V.escorts_at(), (sx + 100.0, sy))

        with mock.patch.object(M, "find_npc", lambda _model, _near: 0):
            self.assertEqual(V.escorts_at(), V.SQUARE)

    def test_togo_on_once_past_the_route_point_or_gone(self) -> None:
        togo_at = {"xy": V.WITH_TOGO[10]}
        with mock.patch.object(M, "find_npc", lambda _model, _near: 5), \
                mock.patch.object(M, "agent_xy", lambda _agent: togo_at["xy"]), \
                mock.patch.object(M, "is_dead", lambda _agent: False):
            self.assertFalse(V.togo_on(11))
            self.assertTrue(V.togo_on(10))
        with mock.patch.object(M, "find_npc", lambda _model, _near: 0):
            self.assertTrue(V.togo_on(99))


class ChildTests(unittest.TestCase):
    def test_runs_till_done_then_lets_go(self) -> None:
        child = M.Child()
        node = types.SimpleNamespace(blackboard={"COMBAT_ACTIVE": False})
        tree = FakeTree(NodeState.RUNNING, NodeState.SUCCESS)

        self.assertEqual(child.run(node, "a", lambda: tree), NodeState.RUNNING)
        self.assertIs(tree.blackboard, node.blackboard)
        self.assertTrue(child.running)
        self.assertEqual(child.run(node, "a", lambda: FakeTree(NodeState.FAILURE)), NodeState.SUCCESS)
        self.assertFalse(child.running)
        self.assertEqual(tree.resets, 1)

    def test_a_new_key_replaces_the_tree(self) -> None:
        child = M.Child()
        node = types.SimpleNamespace(blackboard={})
        first = FakeTree(NodeState.RUNNING)
        child.run(node, "a", lambda: first)

        second = FakeTree(NodeState.RUNNING)
        child.run(node, "b", lambda: second)

        self.assertEqual(first.resets, 1)
        self.assertIs(child.tree, second)


class FightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = Clock()
        self.foes: list[int] = []
        self.clear_states: list[NodeState] = []
        patches = [
            mock.patch.object(M, "now_ms", self.clock),
            mock.patch.object(M, "player_xy", lambda: (0.0, 0.0)),
            mock.patch.object(M, "foes_near",
                              lambda _spot, _rng, ignore=None: [f for f in self.foes if not ignore or f not in ignore]),
            mock.patch.object(M.BTAgents, "ClearEnemiesInArea",
                              side_effect=lambda *a, **k: FakeTree(*self.clear_states)),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _node(self, combat: bool = False) -> Any:
        return types.SimpleNamespace(blackboard={"COMBAT_ACTIVE": combat, "LOOTING_ACTIVE": False})

    def test_heroai_fighting_is_a_fight(self) -> None:
        fight = M.Fight()
        self.assertTrue(fight.on(self._node(combat=True)))
        self.assertFalse(fight.child.running)

    def test_foes_in_range_are_closed_on(self) -> None:
        fight = M.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.RUNNING]
        self.assertTrue(fight.on(self._node()))
        self.assertTrue(fight.child.running)

    def test_the_fight_holds_for_the_release_window(self) -> None:
        fight = M.Fight()
        self.assertTrue(fight.on(self._node(combat=True)))
        self.clock.ms += M.FIGHT_RELEASE_MS - 1
        self.assertTrue(fight.on(self._node()))
        self.clock.ms += 2
        self.assertFalse(fight.on(self._node()))

    def test_foes_still_there_after_the_give_up_time_are_let_be(self) -> None:
        fight = M.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.RUNNING]
        fight.on(self._node())

        self.clock.ms += M.FIGHT_MAX_MS
        fight.child.tree = FakeTree(NodeState.SUCCESS)  # ClearEnemiesInArea gave up
        fight.on(self._node())

        self.assertEqual(fight.gave_up, {7})
        self.clock.ms += M.FIGHT_RELEASE_MS
        self.assertFalse(fight.on(self._node()))

    def test_foes_cleared_quickly_are_not_given_up(self) -> None:
        fight = M.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.SUCCESS]
        fight.on(self._node())
        self.assertEqual(fight.gave_up, set())


if __name__ == "__main__":
    unittest.main()
