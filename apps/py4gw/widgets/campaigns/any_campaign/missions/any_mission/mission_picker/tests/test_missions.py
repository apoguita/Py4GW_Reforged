"""Missions bot: the picker and its two missions, the option services, Vizunah Square's fight leash and escorts,
the loop helpers (Child, Fight), run from the real modules with the game modules stubbed.

    python -m unittest discover -s apps/py4gw/widgets/campaigns/any_campaign/missions/any_mission/mission_picker/tests
"""

from __future__ import annotations

import enum
import importlib
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[9]
sys.path += [str(ROOT), str(ROOT / "dev/library_tests")]

import fake_core  # noqa: E402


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


def _load() -> list[Any]:
    core = types.ModuleType("py4gw")
    core.__path__ = []
    tree = types.ModuleType("py4gw.engine.basics.BehaviorTree")
    setattr(tree, "BehaviorTree", FakeBehaviorTree)
    fakes = {"py4gw": core, "py4gw.engine.basics.BehaviorTree": tree}
    widgets = types.ModuleType("py4gw.widgets")
    widgets.__path__ = [str(ROOT / "apps/py4gw/widgets")]  # The code under test is the real one.
    fakes["py4gw.widgets"] = widgets
    steps = "py4gw.engine.bot_building.steps.behaviour_trees"
    fakes[steps] = fake_core.StandIn(steps)
    fakes[steps].__path__ = []
    # Of the steps, only loops.py is the real one.
    spec = importlib.util.spec_from_file_location(f"{steps}.loops", ROOT / "apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py")
    assert spec and spec.loader
    fakes[spec.name] = importlib.util.module_from_spec(spec)
    setattr(fakes[steps], "loops", fakes[spec.name])
    with mock.patch.dict(sys.modules, fakes):
        spec.loader.exec_module(fakes[spec.name])
        return [importlib.import_module(name) for name in (
            "py4gw.engine.bot_building.steps.behaviour_trees.loops", "py4gw.widgets.campaigns._shared.missions.consumables",
            "py4gw.widgets.campaigns.factions.missions.03_vizunah_square.script", "py4gw.widgets.campaigns.any_campaign.missions.any_mission.mission_picker.widget")]


L, C, V, W = _load()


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
            mock.patch.object(L, "player_xy", lambda: self.me),
            mock.patch.object(L, "find_npc", lambda model, _near: model if model in self.npcs else 0),
            mock.patch.object(L, "agent_xy", lambda agent: self.npcs[agent]),
            mock.patch.object(L, "is_dead", lambda agent: agent in self.dead),
            mock.patch.object(L, "foes_near", lambda spot, _rng, ignore=None: self.foes_at.get(spot, [])),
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
        with mock.patch.object(L, "find_npc", lambda model, _near: model), \
                mock.patch.object(L, "agent_xy", lambda agent: spots[agent]), \
                mock.patch.object(L, "is_dead", lambda _agent: False):
            self.assertEqual(V.escorts_at(), (sx - 100.0, sy + 100.0))

            spots[V.MHENLO] = (sx + 5000.0, sy)  # too far from the square: left out
            self.assertEqual(V.escorts_at(), (sx + 100.0, sy))

        with mock.patch.object(L, "find_npc", lambda _model, _near: 0):
            self.assertEqual(V.escorts_at(), V.SQUARE)

    def test_togo_on_once_past_the_route_point_or_gone(self) -> None:
        togo_at = {"xy": V.WITH_TOGO[10]}
        with mock.patch.object(L, "find_npc", lambda _model, _near: 5), \
                mock.patch.object(L, "agent_xy", lambda _agent: togo_at["xy"]), \
                mock.patch.object(L, "is_dead", lambda _agent: False):
            self.assertFalse(V.togo_on(11))
            self.assertTrue(V.togo_on(10))
        with mock.patch.object(L, "find_npc", lambda _model, _near: 0):
            self.assertTrue(V.togo_on(99))


class ChildTests(unittest.TestCase):
    def test_runs_till_done_then_lets_go(self) -> None:
        child = L.Child()
        node = types.SimpleNamespace(blackboard={"COMBAT_ACTIVE": False})
        tree = FakeTree(NodeState.RUNNING, NodeState.SUCCESS)

        self.assertEqual(child.run(node, "a", lambda: tree), NodeState.RUNNING)
        self.assertIs(tree.blackboard, node.blackboard)
        self.assertTrue(child.running)
        self.assertEqual(child.run(node, "a", lambda: FakeTree(NodeState.FAILURE)), NodeState.SUCCESS)
        self.assertFalse(child.running)
        self.assertEqual(tree.resets, 1)

    def test_a_new_key_replaces_the_tree(self) -> None:
        child = L.Child()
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
            mock.patch.object(L, "now_ms", self.clock),
            mock.patch.object(L, "player_xy", lambda: (0.0, 0.0)),
            mock.patch.object(L, "foes_near",
                              lambda _spot, _rng, ignore=None: [f for f in self.foes if not ignore or f not in ignore]),
            mock.patch.object(L.BTAgents, "ClearEnemiesInArea",
                              side_effect=lambda *a, **k: FakeTree(*self.clear_states)),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _node(self, combat: bool = False) -> Any:
        return types.SimpleNamespace(blackboard={"COMBAT_ACTIVE": combat, "LOOTING_ACTIVE": False})

    def test_heroai_fighting_is_a_fight(self) -> None:
        fight = L.Fight()
        self.assertTrue(fight.on(self._node(combat=True)))
        self.assertFalse(fight.child.running)

    def test_foes_in_range_are_closed_on(self) -> None:
        fight = L.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.RUNNING]
        self.assertTrue(fight.on(self._node()))
        self.assertTrue(fight.child.running)

    def test_the_fight_holds_for_the_release_window(self) -> None:
        fight = L.Fight()
        self.assertTrue(fight.on(self._node(combat=True)))
        self.clock.ms += L.FIGHT_RELEASE_MS - 1
        self.assertTrue(fight.on(self._node()))
        self.clock.ms += 2
        self.assertFalse(fight.on(self._node()))

    def test_foes_still_there_after_the_give_up_time_are_let_be(self) -> None:
        fight = L.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.RUNNING]
        fight.on(self._node())

        self.clock.ms += L.FIGHT_MAX_MS
        fight.child.tree = FakeTree(NodeState.SUCCESS)  # ClearEnemiesInArea gave up
        fight.on(self._node())

        self.assertEqual(fight.gave_up, {7})
        self.clock.ms += L.FIGHT_RELEASE_MS
        self.assertFalse(fight.on(self._node()))

    def test_foes_cleared_quickly_are_not_given_up(self) -> None:
        fight = L.Fight()
        self.foes = [7]
        self.clear_states = [NodeState.SUCCESS]
        fight.on(self._node())
        self.assertEqual(fight.gave_up, set())


class PickerTests(unittest.TestCase):
    """The window with one bot at a time: the picked mission's, set up as the original runs it."""

    def setUp(self) -> None:
        self.bots: list[mock.MagicMock] = []

        def bot(*args: Any, **kwargs: Any) -> mock.MagicMock:
            self.bots.append(mock.MagicMock(args=args, kwargs=kwargs))
            return self.bots[-1]

        step = types.SimpleNamespace(metadata=types.SimpleNamespace(title="Beacon 1"), source_step={"a": 1}, context=5)
        self.compile = mock.Mock()
        for target, name, value in (
            (W, "BottingTree", mock.Mock(Create=bot)), (W.recipe, "BottingTree", bot),
            (W.recipe, "compile_recipe_steps_to_bt", lambda recipe, recipe_name: (step,)),
            (W.recipe, "compile_recipe_step_to_bt", self.compile), (W.recipe, "load_recipe", mock.Mock()),
            (W, "PyImGui", mock.MagicMock()), (W.consumables, "configure", mock.Mock()),
            (W.consumables, "renew_leases", mock.Mock()), (W.settings, "options", lambda: C.Options()),
            (W, "campaign", "Prophecies"), (W, "selected", "Borlis Pass"), (W, "tree", None), (W, "tree_mission", ""),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_every_mission_is_there(self) -> None:
        for folder, campaign in W.CAMPAIGNS.items():
            recipes = list((W.CAMPAIGNS_FOLDER / folder / "missions").glob("*/recipe.json"))
            scripts = list((W.CAMPAIGNS_FOLDER / folder / "missions").glob("*/script.py"))
            self.assertTrue(recipes or scripts, campaign)
            self.assertEqual(len(W.MISSIONS[campaign]), len(recipes) + len(scripts), f"{campaign}: a name is used twice")
        script = W.MISSIONS["Factions"]["Vizunah Square"]
        self.assertTrue(callable(script.run) and callable(script.add_services) and script.NOTES)

    def test_a_recipe_runs_without_the_mission_options(self) -> None:
        W.main()
        bot = self.bots[0]
        self.assertEqual(bot.kwargs, {"pause_on_combat": False, "isolation_enabled": False})
        [(name, build)] = bot.SetNamedPlannerSteps.call_args.args[0]
        self.assertEqual(name, "001 Beacon 1")
        build()
        self.compile.assert_called_once_with({"a": 1}, 5)
        W.consumables.configure.assert_not_called()
        self.assertEqual(bot.UI.draw_window.call_args.kwargs["extra_tabs"], [])

    def test_a_script_gets_its_services_once_per_change(self) -> None:
        W.campaign, W.selected = "Factions", "Vizunah Square"
        W.main()
        W.main()
        W.consumables.configure.assert_called_once_with(self.bots[0], C.Options(), services=[V.add_services])
        self.assertEqual([name for name, _ in self.bots[0].kwargs["main_routine"]], ["Vizunah Square"])

    def test_picking_another_mission_makes_its_bot(self) -> None:
        W.main()
        W.PyImGui.combo.side_effect = [0, 0]
        W.draw_picker()
        self.assertEqual(W.selected, "The Great Northern Wall")
        W.PyImGui.combo.side_effect = [1, 0]
        W.draw_picker()
        self.assertEqual((W.campaign, W.selected), ("Factions", "Vizunah Square"))
        W.main()
        W.main()
        self.assertEqual(len(self.bots), 2)
        self.assertIs(W.tree, self.bots[1])

    def test_an_error_or_disabling_stops_the_bot(self) -> None:
        W.main()
        self.bots[0].tick.side_effect = ValueError
        with self.assertRaises(ValueError):
            W.main()
        W.on_disable()
        self.assertEqual(self.bots[0].Stop.call_count, 2)


if __name__ == "__main__":
    unittest.main()
