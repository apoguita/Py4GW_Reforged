"""Offline tests for BTConsumables.plan_self_morale / project_self_morale.

The real attributes and methods are extracted from consumables.py and run with a stand-in
ModelID holding only the self morale items. Morale uses the 100-based scale
(100 = neutral, 110 = +10% boost, 40 = -60% death penalty).

Run: python test_bt_consumables_self_morale_plan.py
"""

from __future__ import annotations

import ast
import textwrap
import unittest
from pathlib import Path
from typing import Any

CONSUMABLES = Path(__file__).resolve().parents[2] / "Py4GWCoreLib/routines_src/behaviourtrees_src/consumables.py"
NAMES = {"SELF_MORALE_ITEM_EFFECTS", "project_self_morale", "plan_self_morale"}
COOKIE, SEAL, JELLY, WINTERGREEN, PEPPERMINT, RATION = 1, 2, 3, 4, 5, 6
MODEL_IDS = {
    "Pumpkin_Cookie": COOKIE,
    "Seal_Of_The_Dragon_Empire": SEAL,
    "Refined_Jelly": JELLY,
    "Wintergreen_Candy_Cane": WINTERGREEN,
    "Peppermint_Candy_Cane": PEPPERMINT,
    "Shining_Blade_Ration": RATION,
}


def _load() -> Any:
    source = CONSUMABLES.read_text(encoding="utf-8")
    lines = source.splitlines()
    cls = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "BTConsumables")
    chunks = []
    for node in cls.body:
        start = node.lineno
        if isinstance(node, ast.FunctionDef):
            name = node.name
            if node.decorator_list:
                start = node.decorator_list[0].lineno
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
        else:
            continue
        if name in NAMES:
            chunks.append(textwrap.indent(textwrap.dedent("\n".join(lines[start - 1:node.end_lineno])), "    "))
    assert len(chunks) == len(NAMES), "self morale planner pieces missing from BTConsumables"
    model_ids = "class ModelID:\n" + "".join(f"    class {name}:\n        value = {value}\n" for name, value in MODEL_IDS.items())
    code = "from typing import Sequence\n" + model_ids + "class BTConsumables:\n" + "\n".join(chunks)
    namespace: dict[str, Any] = {}
    exec(compile(code, str(CONSUMABLES), "exec"), namespace)
    return namespace["BTConsumables"]


class SelfMoralePlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bt = _load()

    def test_item_effects(self) -> None:
        project = self.bt.project_self_morale
        self.assertEqual(project(COOKIE, 100), 110)
        self.assertEqual(project(SEAL, 75), 85, "a boost first works off death penalty")
        self.assertEqual(project(JELLY, 70), 85)
        self.assertEqual(project(WINTERGREEN, 95), 100, "a DP removal stops at no penalty")
        self.assertEqual(project(JELLY, 105), 105, "a DP removal does nothing without a penalty")
        self.assertEqual(project(PEPPERMINT, 40), 100)
        self.assertEqual(project(RATION, 70), 85)
        self.assertEqual(project(99, 70), 70, "not a self morale item")

    def test_plans(self) -> None:
        plan = self.bt.plan_self_morale
        self.assertEqual(plan(100, 110, {COOKIE: 3}), [COOKIE])
        self.assertEqual(plan(70, 100, {JELLY: 2, PEPPERMINT: 1}), [JELLY, JELLY], "two 15% removals before a full removal")
        self.assertEqual(plan(40, 100, {JELLY: 1, PEPPERMINT: 1}), [PEPPERMINT], "nothing else gets near")
        self.assertEqual(plan(110, 110, {COOKIE: 1}), [], "already there")
        self.assertEqual(plan(90, 100, {JELLY: 1}), [], "a 15% removal would only remove 10%")
        self.assertEqual(plan(100, 110, {}), [])

    def test_order_breaks_ties_and_min_boost_gain_blocks_small_boosts(self) -> None:
        plan = self.bt.plan_self_morale
        self.assertEqual(plan(100, 110, {COOKIE: 1, SEAL: 1}, [SEAL, COOKIE]), [SEAL])
        self.assertEqual(plan(100, 110, {COOKIE: 1, SEAL: 1}, [COOKIE, SEAL]), [COOKIE])
        self.assertEqual(plan(106, 110, {COOKIE: 1}, min_boost_gain=5), [], "only 4 of the boost counts")


if __name__ == "__main__":
    unittest.main()
