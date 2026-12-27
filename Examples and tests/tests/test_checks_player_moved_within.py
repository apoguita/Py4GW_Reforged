"""Offline tests for Routines.Checks.Player.MsSinceMoved / MovedWithin.

The real attributes and methods are extracted from Checks.py and run against fake Agent, Map,
Player and clock modules.

Run: python test_checks_player_moved_within.py
"""

from __future__ import annotations

import ast
import sys
import textwrap
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

CHECKS = Path(__file__).resolve().parents[2] / "Py4GWCoreLib/routines_src/Checks.py"
NAMES = {"_MOVE_EPSILON_SQ", "_MOVE_RESET_SQ", "_move_map", "_move_xy", "_moved_at_ms", "MsSinceMoved", "MovedWithin"}


class World:
    now_ms = 10_000
    xy = (0.0, 0.0)
    moving = False
    map_id = 1


def _load() -> Any:
    source = CHECKS.read_text(encoding="utf-8")
    tree = ast.parse(source)
    checks = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Checks")
    player = next(n for n in checks.body if isinstance(n, ast.ClassDef) and n.name == "Player")
    lines = source.splitlines()
    chunks = []
    for node in player.body:
        start = node.lineno
        if isinstance(node, ast.FunctionDef):
            name = node.name
            if node.decorator_list:
                start = node.decorator_list[0].lineno
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        if name in NAMES:
            chunks.append(textwrap.dedent("\n".join(lines[start - 1:node.end_lineno])))
    assert len(chunks) == len(NAMES), "movement recency pieces missing from Checks.Player"
    body = "\n".join(chunks).replace("from ..Agent import", "from fake_world import").replace("from ..Map import", "from fake_world import")
    code = "class Checks:\n    class Player:\n" + textwrap.indent(body, "        ")
    namespace: dict[str, Any] = {"Player": types.SimpleNamespace(GetAgentID=lambda: 7)}
    exec(compile(code, str(CHECKS), "exec"), namespace)
    return namespace["Checks"]


def _fake_world() -> types.ModuleType:
    module = types.ModuleType("fake_world")
    module.Agent = types.SimpleNamespace(GetXY=lambda *_: World.xy, IsMoving=lambda *_: World.moving)  # type: ignore[attr-defined]
    module.Map = types.SimpleNamespace(  # type: ignore[attr-defined]
        GetMapID=lambda: World.map_id,
        GetRegion=lambda: (0, ""),
        GetDistrict=lambda: 0,
        GetLanguage=lambda: (0, ""),
    )
    return module


class MovedWithinTests(unittest.TestCase):
    def setUp(self) -> None:
        World.now_ms, World.xy, World.moving, World.map_id = 10_000, (0.0, 0.0), False, 1
        self.patches = [
            patch.dict(sys.modules, {"fake_world": _fake_world()}),
            patch("time.monotonic", lambda: World.now_ms / 1000.0),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.checks: Any = _load()

    def step(self, ms: int, xy: tuple[float, float], moving: bool) -> Any:
        World.now_ms += ms
        World.xy, World.moving = xy, moving
        return self.checks.Player.MsSinceMoved()

    def test_nothing_counts_until_the_player_walks(self) -> None:
        self.assertIsNone(self.step(0, (0.0, 0.0), False), "first sight on a map")
        self.assertIsNone(self.step(500, (0.0, 0.0), False))
        self.assertFalse(self.checks.Player.MovedWithin(5000))

    def test_walking_then_standing(self) -> None:
        self.step(0, (0.0, 0.0), False)
        self.assertEqual(self.step(250, (100.0, 0.0), True), 0, "moved just now")
        self.assertEqual(self.step(1000, (100.0, 0.0), False), 1000)
        self.assertTrue(self.checks.Player.MovedWithin(1500))
        World.now_ms += 1000
        self.assertFalse(self.checks.Player.MovedWithin(1500))

    def test_a_teleport_or_map_change_starts_over(self) -> None:
        self.step(0, (0.0, 0.0), False)
        self.step(250, (100.0, 0.0), True)
        self.assertIsNone(self.step(250, (5000.0, 0.0), True), "a jump past 2000 is not a walk")
        self.step(250, (5100.0, 0.0), True)
        World.map_id = 2
        self.assertIsNone(self.step(250, (5200.0, 0.0), True), "new map")

    def test_moving_flag_without_position_change_is_not_a_move(self) -> None:
        self.step(0, (0.0, 0.0), False)
        self.assertIsNone(self.step(250, (2.0, 0.0), True), "under 5 units")


if __name__ == "__main__":
    unittest.main()
