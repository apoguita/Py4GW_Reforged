"""Offline tests for the BT local-avoidance geometry (ordinary obstacles and hazards)."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
_PATH = ROOT / "Py4GWCoreLib" / "routines_src" / "behaviourtrees_src" / "local_avoidance.py"
_SPEC = importlib.util.spec_from_file_location("local_avoidance_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
la = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = la
_SPEC.loader.exec_module(la)

START = (0.0, 0.0)
TARGET = (2000.0, 0.0)


def _always_walkable(_start, _end) -> bool:
    return True


def _hazard(x: float, y: float, radius: float = 430.0, *, detour: bool = True, agent_id: int = 7):
    return la.CircularObstacle(agent_id=agent_id, position=(x, y), radius=radius, hazard=True, detour=detour)


class FindFirstBlockerTests(unittest.TestCase):
    def test_ordinary_obstacle_beyond_lookahead_is_ignored(self) -> None:
        body = la.CircularObstacle(agent_id=1, position=(900.0, 0.0), radius=100.0)
        self.assertIsNone(la.find_first_blocker(START, TARGET, [body], lookahead=500.0))

    def test_hazard_is_seen_when_its_edge_is_within_lookahead(self) -> None:
        # Centre 900 ahead, edge at 470: inside a 500 lookahead.
        hazard = _hazard(900.0, 0.0)
        self.assertIs(la.find_first_blocker(START, TARGET, [hazard], lookahead=500.0), hazard)

    def test_earliest_blocker_wins_across_kinds(self) -> None:
        body = la.CircularObstacle(agent_id=1, position=(300.0, 0.0), radius=100.0)
        hazard = _hazard(900.0, 0.0)
        self.assertIs(la.find_first_blocker(START, TARGET, [hazard, body], lookahead=500.0), body)


class OrdinaryObstacleTests(unittest.TestCase):
    def test_fan_detour_unchanged_for_bodies(self) -> None:
        body = la.CircularObstacle(agent_id=1, position=(300.0, 0.0), radius=100.0)
        decision = la.choose_avoidance_target(START, TARGET, [body], is_walkable=_always_walkable)
        self.assertIsNotNone(decision)
        assert decision is not None
        # The fan step is 400 from the player, not a ring around the obstacle.
        self.assertAlmostEqual(math.dist(START, decision.target), 400.0, places=3)


class HazardTests(unittest.TestCase):
    def test_detour_lands_on_ring_and_clears_hazard(self) -> None:
        hazard = _hazard(900.0, 0.0)
        decision = la.choose_avoidance_target(START, TARGET, [hazard], is_walkable=_always_walkable, ring_margin=70.0)
        self.assertIsNotNone(decision)
        assert decision is not None
        self.assertAlmostEqual(math.dist(hazard.position, decision.target), 500.0, places=3)
        self.assertGreaterEqual(la.segment_clearance(START, decision.target, [hazard]), 0.0)
        self.assertEqual(decision.blocker_id, 7)

    def test_preferred_side_is_kept(self) -> None:
        hazard = _hazard(900.0, 0.0)
        for side in (1, -1):
            decision = la.choose_avoidance_target(
                START, TARGET, [hazard], is_walkable=_always_walkable, preferred_side=side
            )
            assert decision is not None
            self.assertEqual(decision.side, side)

    def test_wait_only_hazard_gets_no_detour(self) -> None:
        hazard = _hazard(900.0, 0.0, detour=False)
        self.assertIsNone(la.choose_avoidance_target(START, TARGET, [hazard], is_walkable=_always_walkable))

    def test_no_walkable_ring_point_gets_no_detour(self) -> None:
        hazard = _hazard(900.0, 0.0)
        self.assertIsNone(la.choose_avoidance_target(START, TARGET, [hazard], is_walkable=lambda _a, _b: False))

    def test_inside_hazard_walks_straight_out(self) -> None:
        hazard = _hazard(200.0, 100.0)
        decision = la.choose_avoidance_target(START, TARGET, [hazard], is_walkable=_always_walkable, ring_margin=70.0)
        assert decision is not None
        self.assertAlmostEqual(math.dist(hazard.position, decision.target), 500.0, places=3)
        # Straight out: the exit point lies on the line from the centre through the player.
        away = (START[0] - 200.0, START[1] - 100.0)
        out = (decision.target[0] - 200.0, decision.target[1] - 100.0)
        self.assertAlmostEqual(away[0] * out[1] - away[1] * out[0], 0.0, places=3)
        self.assertGreater(away[0] * out[0] + away[1] * out[1], 0.0)

    def test_ring_point_may_not_cross_a_second_hazard(self) -> None:
        blocker = _hazard(900.0, 0.0, agent_id=1)
        # A second hazard covering the whole left side of the ring.
        left_wall = _hazard(900.0, 700.0, radius=420.0, agent_id=2)
        decision = la.choose_avoidance_target(START, TARGET, [blocker, left_wall], is_walkable=_always_walkable)
        assert decision is not None
        self.assertEqual(decision.side, -1)
        self.assertGreaterEqual(la.segment_clearance(START, decision.target, [blocker, left_wall]), 0.0)


if __name__ == "__main__":
    unittest.main()
