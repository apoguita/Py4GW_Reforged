"""Offline tests for BTConsumables.order_alcohol: which drink to try first toward a drunk level.

The real methods are extracted from consumables.py and run on a small class carrying only
the strong-alcohol set they read.

Run: python test_bt_consumables_alcohol_order.py
"""

from __future__ import annotations

import ast
import textwrap
import unittest
from pathlib import Path
from typing import Any

CONSUMABLES = Path(__file__).resolve().parents[2] / "Py4GWCoreLib/routines_src/behaviourtrees_src/consumables.py"
METHODS = {"alcohol_points", "order_alcohol"}
STRONG = 10
STRONG_2 = 11
WEAK = 20
WEAK_2 = 21


def _load() -> Any:
    source = CONSUMABLES.read_text(encoding="utf-8")
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "BTConsumables")
    chunks = []
    for node in cls.body:
        if isinstance(node, ast.FunctionDef) and node.name in METHODS:
            start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
            chunks.append(textwrap.indent(textwrap.dedent("\n".join(source.splitlines()[start - 1:node.end_lineno])), "    "))
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "ALCOHOL_PREFERENCES" for t in node.targets):
            chunks.append("    " + (ast.get_source_segment(source, node) or ""))
    assert len(chunks) == 3, "order_alcohol, alcohol_points or ALCOHOL_PREFERENCES missing"
    body = f"class BTConsumables:\n    STRONG_ALCOHOL_MODEL_IDS = frozenset({{{STRONG}, {STRONG_2}}})\n" + "\n".join(chunks)
    namespace: dict[str, Any] = {}
    exec(compile(body, str(CONSUMABLES), "exec"), namespace)
    return namespace["BTConsumables"]


class OrderAlcoholTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bt = _load()

    def test_points(self) -> None:
        self.assertEqual(self.bt.alcohol_points(STRONG), 3)
        self.assertEqual(self.bt.alcohol_points(WEAK), 1)

    def test_smooth_takes_the_weakest_drink_that_reaches_the_target(self) -> None:
        drinks = [STRONG, WEAK]
        self.assertEqual(self.bt.order_alcohol(drinks, 1, 2), [WEAK, STRONG], "a weak drink already reaches 2")
        self.assertEqual(self.bt.order_alcohol(drinks, 0, 3), [STRONG, WEAK], "only the strong drink reaches 3")
        self.assertEqual(self.bt.order_alcohol(drinks, 0, 5), [STRONG, WEAK], "nothing reaches: strongest first")

    def test_strong_first_and_weak_first(self) -> None:
        drinks = [WEAK, STRONG]
        self.assertEqual(self.bt.order_alcohol(drinks, 0, 2, "strong_first"), [STRONG, WEAK])
        self.assertEqual(self.bt.order_alcohol(drinks, 0, 4, "weak_first"), [WEAK, STRONG], "both fit under 4")
        self.assertEqual(self.bt.order_alcohol(drinks, 0, 2, "weak_first"), [WEAK, STRONG], "strong overshoots 2")

    def test_ties_keep_the_given_order_and_duplicates_drop(self) -> None:
        self.assertEqual(self.bt.order_alcohol([WEAK_2, WEAK, WEAK_2, 0], 0, 1), [WEAK_2, WEAK])
        self.assertEqual(self.bt.order_alcohol([STRONG_2, STRONG], 0, 3, "strong_first"), [STRONG_2, STRONG])

    def test_preferences_listed(self) -> None:
        self.assertEqual(self.bt.ALCOHOL_PREFERENCES, ("smooth", "strong_first", "weak_first"))


if __name__ == "__main__":
    unittest.main()
