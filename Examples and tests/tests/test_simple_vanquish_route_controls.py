from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path
import unittest
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
WIDGET = ROOT / "Widgets/Automation/Bots/Vanquish/Simple_Vanquish.py"


class SimpleVanquishRouteControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = WIDGET.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def _function(self, name: str) -> ast.FunctionDef:
        return next(
            node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.FunctionDef) and node.name == name
        )

    def test_route_keywords_dispatch_boundary_hold_and_status_checkpoint(self) -> None:
        source = ast.unparse(self._function("_handle_keyword"))
        self.assertIn("key == 'boundary_face_hold'", source)
        self.assertIn("_face_boundary_and_hold_location(bot, data)", source)
        self.assertIn("key == 'face_hold'", source)
        self.assertIn("_face_and_hold_location(bot, data)", source)
        self.assertIn("key == 'literal_path'", source)
        self.assertIn("bot.Move.FollowPath(value)", source)
        self.assertIn("key == 'vanquish_status'", source)
        self.assertIn("_log_vanquish_status(label)", source)

    def test_literal_paths_are_reversible_and_supply_recovery_start(self) -> None:
        functions: list[ast.stmt] = [
            self._function("_get_first_path_coord"),
            self._function("_build_reversed_path"),
        ]
        namespace: dict[str, Any] = {
            "Mapping": Mapping,
            "ROUTE_BLESSING_KEYS": frozenset({
                "bless",
                "vanguard_blessing",
                "norn_blessing",
                "asuran_blessing",
                "faction_blessing",
            }),
        }
        module = ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[]))
        exec(compile(module, str(WIDGET), "exec"), namespace)
        literal = [(1.0, 2.0), (3.0, 4.0)]
        route = [{"literal_path": literal}]
        self.assertEqual(namespace["_get_first_path_coord"](route), (1.0, 2.0))
        self.assertEqual(
            namespace["_build_reversed_path"](route),
            [{"literal_path": list(reversed(literal))}],
        )

    def test_status_checkpoint_reads_both_live_vanquish_counters(self) -> None:
        source = ast.unparse(self._function("_log_vanquish_status"))
        self.assertIn("Map.GetFoesKilled()", source)
        self.assertIn("Map.GetFoesToKill()", source)
        self.assertIn("VQ_CLEANUP_CHECKPOINT", source)

    def test_reverse_cleanup_count_is_loaded_clamped_and_applied(self) -> None:
        queue_class = next(
            node
            for node in self.tree.body
            if isinstance(node, ast.ClassDef) and node.name == "QueuedVanquish"
        )
        queue_source = ast.unparse(queue_class)
        load_source = ast.unparse(self._function("_load_vanquish_data"))
        build_source = ast.unparse(self._function("bot_routine"))

        self.assertIn("reverse_cleanup_passes: int=2", queue_source)
        self.assertIn("max(0, min(2, int(reverse_cleanup_passes)))", queue_source)
        self.assertIn("ids.get('reverse_cleanup_passes', 2)", load_source)
        self.assertIn("reverse_cleanup_passes=reverse_cleanup_passes", load_source)
        self.assertGreaterEqual(
            build_source.count("vq.reverse_cleanup_passes >= 1"),
            2,
        )
        self.assertGreaterEqual(
            build_source.count("vq.reverse_cleanup_passes >= 2"),
            2,
        )


if __name__ == "__main__":
    unittest.main()
