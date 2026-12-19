from __future__ import annotations
import ast
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Callable
import unittest

ROOT = Path(__file__).resolve().parents[2]
OWNER = "Py4GWCoreLib/routines_src/behaviourtrees_src/movement.py"
Point = tuple[float, float]
NextPointAhead = Callable[[Sequence[Point], int, Point, int], int]


def load_next_point_ahead() -> NextPointAhead:
    """Extract the pure helper from its owner; the module itself needs the injected Py4GW runtime."""
    tree = ast.parse((ROOT / OWNER).read_text(encoding="utf-8-sig"))
    nodes: list[ast.stmt] = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_next_point_ahead"
    ]
    assert len(nodes) == 1, f"expected one _next_point_ahead in {OWNER}, found {len(nodes)}"
    namespace: dict[str, Any] = {"__name__": "offline_owner", "math": math, "Sequence": Sequence, "Point2D": Point}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), OWNER, "exec"), namespace)
    return namespace["_next_point_ahead"]


STRAIGHT: list[Point] = [(0.0, 0.0), (500.0, 0.0), (1000.0, 0.0), (1500.0, 0.0), (2000.0, 0.0), (2500.0, 0.0)]
# Out and back: point 1 is a long spur away from the start, point 2 comes back beside point 0.
SPUR: list[Point] = [(0.0, 0.0), (3000.0, 0.0), (0.0, 200.0)]


class NextPointAheadTests(unittest.TestCase):
    def check(self, points: Sequence[Point], index: int, position: Point, lookahead: int, expected: int, why: str) -> None:
        observed = load_next_point_ahead()(points, index, position, lookahead)
        self.assertEqual(
            observed,
            expected,
            f"{why}: index={index} position={position} lookahead={lookahead} points={list(points)} "
            f"expected={expected} observed={observed}",
        )

    def test_pause_carried_player_past_the_current_point(self) -> None:
        self.check(STRAIGHT, 0, (1000.0, 0.0), 4, 2, "the player stands on point 2, so resume there")

    def test_player_still_nearest_the_current_point_keeps_it(self) -> None:
        self.check(STRAIGHT, 1, (0.0, 0.0), 4, 1, "points ahead are farther than the current one")

    def test_lookahead_caps_how_far_the_scan_goes(self) -> None:
        self.check(STRAIGHT, 0, (2500.0, 0.0), 2, 2, "only points 1 and 2 are candidates, point 5 is out of reach")

    def test_scan_stops_where_the_route_doubles_back(self) -> None:
        self.check(SPUR, 0, (0.0, 150.0), 4, 0, "point 2 is near but the route to it is a spur, so it is not skipped to")

    def test_last_point_has_nothing_ahead(self) -> None:
        self.check(STRAIGHT, 5, (2500.0, 0.0), 4, 5, "no later point exists")

    def test_zero_lookahead_never_skips(self) -> None:
        self.check(STRAIGHT, 0, (2500.0, 0.0), 0, 0, "lookahead 0 disables skipping")


if __name__ == "__main__":
    unittest.main(verbosity=2)
