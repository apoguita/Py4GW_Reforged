"""Offline checks of the opt-in ways to end BTMovement.Move, and of the Dungeon Farmer steps built on them."""

from __future__ import annotations

import ast
import importlib
import math
import sys
import unittest
from collections.abc import Callable
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'py4gw'
TICK_MS = 50
RUN_SPEED = 288.0

Point = tuple[float, float]


class World:
    """A player who runs straight to the last ordered point, unless a wall at `wall_x` is in the way."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.now = 1_000
        self.position: Point = (0.0, 0.0)
        self.ordered: Point | None = None
        self.orders: list[Point] = []
        self.wall_x = math.inf
        self.dead = False
        self.casting = False
        self.enemies: list[Point] = []

    def move(self, x: float, y: float) -> None:
        self.ordered = (x, y)
        self.orders.append((x, y))

    def step(self) -> None:
        self.now += TICK_MS
        if self.ordered is None or self.dead or self.casting:
            return
        left = math.dist(self.position, self.ordered)
        reach = min(RUN_SPEED * TICK_MS / 1000, left)
        if left == 0:
            return
        x = self.position[0] + (self.ordered[0] - self.position[0]) * reach / left
        y = self.position[1] + (self.ordered[1] - self.position[1]) * reach / left
        if x <= self.wall_x:
            self.position = (x, y)


WORLD = World()
Utils = SimpleNamespace(GetBaseTimestamp=lambda: WORLD.now, Distance=math.dist)


def _stub(name: str, **attributes: Any) -> None:
    module = MagicMock()
    module.__spec__ = None
    for key, value in attributes.items():
        setattr(module, key, value)
    sys.modules[f'{PACKAGE}.{name}'] = module


def _load() -> tuple[Any, Any]:
    """Import the real movement and behavior tree modules over a stubbed game."""
    for name, folder in (
        ('', ''),
        *(('.' + name, name.replace('.', '/')) for name in (
            'engine', 'engine.basics', 'engine.basics.storage', 'engine.basics.ui', 'engine.game', 'engine.systems',
            'engine.systems.game_checks', 'engine.bot_building', 'engine.bot_building.steps',
            'engine.bot_building.steps.behaviour_trees',
        )),
    ):
        package = ModuleType(PACKAGE + name)
        package.__path__ = [str(ROOT / 'apps' / 'py4gw' / folder)]
        sys.modules[PACKAGE + name] = package
    player = SimpleNamespace(
        GetXY=lambda: WORLD.position,
        Move=WORLD.move,
        GetAgentID=lambda: 1,
        GetAccountEmail=lambda: '',
        ChangeTarget=lambda _agent: None,
        Interact=lambda _agent, _call: None,
    )
    checks = SimpleNamespace(
        Player=SimpleNamespace(IsDead=lambda: WORLD.dead, IsCasting=lambda: WORLD.casting),
        Map=SimpleNamespace(MapValid=lambda: True),
    )
    game_map = SimpleNamespace(GetMapID=lambda: 1, IsMapLoading=lambda: False, IsExplorable=lambda: True)
    memory = SimpleNamespace(ShMem=SimpleNamespace(PreviewNextMessage=lambda _email: (-1, None)))
    _stub('engine.game.Agent')
    _stub('engine.game.Map', Map=game_map)
    _stub('engine.game_data.all_enums')
    _stub('engine.game_data')
    _stub('engine.game_data.game_data_enums')
    _stub('engine.game_data.ui_enums')
    _stub('engine.game.native')
    _stub('engine.game.native.internals')
    _stub('engine.game.native.internals.types')
    _stub('engine.game.Player', Player=player)
    _stub('engine.game.Party')
    _stub('engine.game.Pathing')
    _stub('engine.systems.global_cache', GLOBAL_CACHE=memory)
    _stub('engine.game.UIManager')
    _stub('engine.basics.Color')
    _stub('engine.basics.Console')
    _stub('engine.basics.Utils', Utils=Utils)
    _stub('engine.systems.game_checks.Checks', Checks=checks)
    _stub('engine.systems.game_checks.Agents')
    _stub('engine.bot_building.steps.behaviour_trees.party')
    with patch.dict(sys.modules, {'PyImGui': MagicMock(), 'PySystem': MagicMock()}):
        tree = importlib.import_module(f'{PACKAGE}.engine.basics.BehaviorTree')
        movement = importlib.import_module(f'{PACKAGE}.engine.bot_building.steps.behaviour_trees.movement')
        kept = {name: module for name, module in sys.modules.items() if name.startswith(PACKAGE)}
    sys.modules.update(kept)
    return tree.BehaviorTree, movement.BTMovement


BehaviorTree, BTMovement = _load()
State = BehaviorTree.NodeState


def run(tree: Any, for_ms: int = 60_000, each_tick: Callable[[], None] | None = None, **blackboard: Any) -> Any:
    """Tick `tree` until it ends; returns its result and how long it took."""
    started = WORLD.now
    tree.blackboard.update(blackboard)
    while WORLD.now - started < for_ms:
        if each_tick is not None:
            each_tick()
        result = tree.tick()
        if result != State.RUNNING:
            return result, WORLD.now - started
        WORLD.step()
    return State.RUNNING, WORLD.now - started


def straight(point: Point, **options: Any) -> Any:
    return BTMovement.Move(
        x=point[0], y=point[1], path_points_override=[point], avoid_obstacles=False, allow_strafe_recovery=False, **options
    )


class MoveOptionTests(unittest.TestCase):
    def setUp(self) -> None:
        WORLD.reset()

    def test_blocked_move_that_ignores_fights_never_ended_without_a_deadline(self) -> None:
        WORLD.wall_x = 500.0
        self.assertEqual(run(straight((1000.0, 0.0), pause_on_combat=False))[0], State.RUNNING)

    def test_deadline_ends_a_blocked_move_that_ignores_fights(self) -> None:
        WORLD.wall_x = 500.0
        result, took = run(straight((1000.0, 0.0), pause_on_combat=False, deadline_ms=6_000))
        self.assertEqual(result, State.FAILURE)
        self.assertAlmostEqual(took, 6_000, delta=2 * TICK_MS)

    def test_deadline_counts_time_spent_dead(self) -> None:
        WORLD.dead = True
        self.assertEqual(run(straight((1000.0, 0.0), deadline_ms=3_000))[0], State.FAILURE)

    def test_deadline_starts_again_with_a_new_run(self) -> None:
        WORLD.wall_x = 500.0
        tree = straight((1000.0, 0.0), pause_on_combat=False, deadline_ms=6_000)
        self.assertEqual(run(tree)[0], State.FAILURE)
        tree.reset()
        WORLD.wall_x = math.inf
        self.assertEqual(run(tree)[0], State.SUCCESS)

    def test_stop_when_ends_the_move_on_the_way(self) -> None:
        result, _ = run(straight((1000.0, 0.0), stop_when=lambda _node: WORLD.position[0] >= 400.0))
        self.assertEqual(result, State.SUCCESS)
        self.assertLess(WORLD.position[0], 450.0)

    def test_stop_when_is_checked_during_a_pause(self) -> None:
        result, took = run(straight((1000.0, 0.0), stop_when=lambda _node: WORLD.now >= 2_000), COMBAT_ACTIVE=True)
        self.assertEqual(result, State.SUCCESS)
        self.assertLess(took, 1_500)

    def test_destination_is_followed(self) -> None:
        target: list[Point] = [(1000.0, 0.0)]

        def _shift() -> None:
            if WORLD.position[0] > 300.0:
                target[0] = (300.0, 900.0)

        result, _ = run(straight(target[0], destination=lambda: target[0]), each_tick=_shift)
        self.assertEqual(result, State.SUCCESS)
        self.assertLess(math.dist(WORLD.position, (300.0, 900.0)), 60.0)

    def test_destination_needs_a_straight_move(self) -> None:
        with self.assertRaises(ValueError):
            BTMovement.Move(x=0.0, y=0.0, destination=lambda: (1.0, 1.0))

    def test_repeated_orders_spread_over_the_asked_distance(self) -> None:
        WORLD.wall_x = 100.0
        for jitter, low, high in ((10.0, 0.0, 10.0), (50.0, 10.0, 50.0)):
            WORLD.orders.clear()
            run(straight((1000.0, 0.0), waypoint_jitter=jitter), for_ms=14_000)
            spread = max(abs(y) for _x, y in WORLD.orders)
            self.assertTrue(low < spread <= high, f'jitter {jitter}: orders spread over {spread}')


def _steps() -> dict[str, Any]:
    """The walking steps of Dungeon Farmer, over the real BTMovement."""
    names = (
        'near', 'best_effort', '_walk_straight', '_dash_to', '_dead_or_fighting', 'walk_through',
        '_press_against_wall', 'walk_to_bait', 'stand_on_plate',
    )
    source = ast.parse((ROOT / 'apps/py4gw/widgets/endgame/dungeons/_shared/steps.py').read_text(encoding='utf-8'))
    wanted: list[ast.stmt] = []
    for statement in source.body:
        if isinstance(statement, ast.FunctionDef) and statement.name in names:
            wanted.append(statement)
        elif isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Constant):
            wanted.append(statement)

    def _composite(node: Any) -> Any:
        return lambda name, children: BehaviorTree(node(name=name, children=[child.root for child in children]))

    by_distance = lambda agents, around, radius: [a for a in agents if math.dist(a, around) <= radius]
    scope: dict[str, Any] = {
        'BehaviorTree': BehaviorTree,
        '_State': State,
        'Callable': Callable,
        'Sequence': Sequence,
        'Point': Point,
        'Utils': Utils,
        'RoutinesBT': SimpleNamespace(Movement=BTMovement),
        'Player': SimpleNamespace(GetXY=lambda: WORLD.position, GetAgentID=lambda: 1),
        'Agent': SimpleNamespace(
            IsDead=lambda _agent: WORLD.dead,
            IsAlive=lambda _agent: True,
            IsMoving=lambda _agent: WORLD.ordered is not None and math.dist(WORLD.position, WORLD.ordered) > 0,
        ),
        'AgentArray': SimpleNamespace(
            GetEnemyArray=lambda: WORLD.enemies, Filter=SimpleNamespace(ByDistance=by_distance)
        ),
        'BT': SimpleNamespace(
            Subtree=lambda name, build: BehaviorTree(BehaviorTree.SubtreeNode(name=name, subtree_fn=build)),
            Sequence=_composite(BehaviorTree.SequenceNode),
            Selector=_composite(BehaviorTree.SelectorNode),
            Succeeder=lambda name: BehaviorTree(BehaviorTree.SucceederNode(name=name)),
            Wait=lambda duration_ms: BehaviorTree(BehaviorTree.WaitForTimeNode(duration_ms=duration_ms)),
        ),
        'restart_run': lambda message: BehaviorTree(
            BehaviorTree.ActionNode(name='RestartRun', action_fn=lambda: (WARNINGS.append(message), State.FAILURE)[1])
        ),
        'log': lambda message, warning=False: WARNINGS.append(message),
    }
    module = ast.Module(body=wanted, type_ignores=[])
    exec(compile(module, 'steps.py', 'exec', flags=annotations.compiler_flag), scope)
    return scope


WARNINGS: list[str] = []
STEPS = _steps()


class StepTests(unittest.TestCase):
    def setUp(self) -> None:
        WORLD.reset()
        WARNINGS.clear()

    def test_dash_reaches_its_landing(self) -> None:
        self.assertEqual(run(STEPS['_dash_to']((2000.0, 0.0)), COMBAT_ACTIVE=False)[0], State.SUCCESS)

    def test_blocked_dash_gives_up_after_the_time_of_a_straight_run(self) -> None:
        WORLD.wall_x = 300.0
        result, took = run(STEPS['_dash_to']((1000.0, 0.0)))
        self.assertEqual(result, State.FAILURE)
        self.assertAlmostEqual(took, 6_000, delta=2 * TICK_MS)

    def test_open_passage_is_walked(self) -> None:
        self.assertEqual(run(STEPS['walk_through']((1500.0, 0.0)))[0], State.SUCCESS)

    def test_closed_passage_fails(self) -> None:
        WORLD.wall_x = 200.0
        result, took = run(STEPS['walk_through']((1500.0, 0.0)))
        self.assertEqual(result, State.FAILURE)
        self.assertLess(took, 13_000)

    def test_closed_passage_fails_although_the_player_keeps_casting(self) -> None:
        WORLD.wall_x = 200.0

        def _cast() -> None:
            WORLD.casting = WORLD.now % 4_000 < 1_000

        result, took = run(STEPS['walk_through']((1500.0, 0.0)), each_tick=_cast)
        self.assertEqual(result, State.FAILURE)
        self.assertLess(took, 30_000)

    def test_fight_does_not_count_as_a_closed_passage(self) -> None:
        tree = STEPS['walk_through']((1500.0, 0.0))

        def _fight() -> None:
            tree.blackboard['COMBAT_ACTIVE'] = 2_000 < WORLD.now < 42_000

        self.assertEqual(run(tree, each_tick=_fight)[0], State.SUCCESS)

    def test_wall_press_ends_against_the_wall(self) -> None:
        WORLD.wall_x = 400.0
        result, took = run(STEPS['_press_against_wall']((1500.0, 0.0)))
        self.assertEqual(result, State.SUCCESS)
        self.assertGreater(WORLD.position[0], 380.0)
        self.assertLess(took, 4_000)
        self.assertEqual(WARNINGS, [])

    def test_bait_walk_stops_when_enemies_are_close(self) -> None:
        WORLD.enemies = [(2000.0, 0.0)]
        self.assertEqual(run(STEPS['walk_to_bait'](lambda: (2000.0, 0.0)))[0], State.SUCCESS)
        self.assertLess(WORLD.position[0], 1150.0)
        self.assertEqual(WARNINGS, [])

    def test_bait_waits_for_enemies_on_their_way(self) -> None:
        def _arrive() -> None:
            if WORLD.now > 9_000:
                WORLD.enemies = [(1000.0, 500.0)]

        result, took = run(STEPS['walk_to_bait'](lambda: (1000.0, 0.0)), each_tick=_arrive)
        self.assertEqual(result, State.SUCCESS)
        self.assertGreater(took, 7_900)
        self.assertEqual(WARNINGS, [])

    def test_bait_without_enemies_gives_up_on_time(self) -> None:
        result, took = run(STEPS['walk_to_bait'](lambda: (1000.0, 0.0), timeout_ms=15_000))
        self.assertEqual(result, State.SUCCESS)
        self.assertAlmostEqual(took, 15_000, delta=500)
        self.assertEqual(len(WARNINGS), 1)

    def test_nothing_to_pull_ends_at_once(self) -> None:
        self.assertEqual(run(STEPS['walk_to_bait'](lambda: None)), (State.SUCCESS, 0))
        self.assertEqual(WORLD.orders, [])

    def test_plate_is_reached_and_held(self) -> None:
        plate = (800.0, 0.0)
        result, took = run(STEPS['stand_on_plate'](plate, hold_ms=2_000))
        self.assertEqual(result, State.SUCCESS)
        self.assertLessEqual(math.dist(WORLD.position, plate), STEPS['PLATE_RADIUS'])
        # The hold starts once the leader stands on the plate, the whole way walked.
        self.assertGreaterEqual(took, 800.0 / RUN_SPEED * 1000 + 2_000 - TICK_MS)
        self.assertEqual(WARNINGS, [])

    def test_unreachable_plate_restarts_the_run_on_time(self) -> None:
        WORLD.wall_x = 300.0
        result, took = run(STEPS['stand_on_plate']((800.0, 0.0), hold_ms=2_000, timeout_ms=5_000))
        self.assertEqual(result, State.FAILURE)
        self.assertAlmostEqual(took, 5_000, delta=2 * TICK_MS)
        self.assertEqual(len(WARNINGS), 1)


if __name__ == '__main__':
    unittest.main()
