"""Offline tests for distance-based Agent.GetAgentIDByName resolution.

Run: python "Examples and tests/tests/test_agent_id_by_name_nearest.py"
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, cast
import unittest


ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / "Py4GWCoreLib" / "Agent.py"


class _StripImports(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        return None


def _load_method_code():
    tree = ast.parse(AGENT.read_text(encoding="utf-8-sig"), filename=str(AGENT))
    agent_class = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Agent"
    )
    method = next(
        node for node in agent_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "GetAgentIDByName"
    )
    method.decorator_list = []
    method = _StripImports().visit(method)
    module = ast.Module(body=[method], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, str(AGENT), "exec")


FUNCTION_CODE = _load_method_code()


def _lookup(
    query: str,
    *,
    names: dict[int, str],
    valid: set[int],
    positions: dict[int, tuple[float, float]],
    player_xy: tuple[float, float] = (0.0, 0.0),
    order: list[int] | None = None,
) -> int:
    namespace: dict[str, Any] = {
        "Agent": SimpleNamespace(
            IsValid=lambda agent_id: agent_id in valid,
            GetNameByID=lambda agent_id: names.get(agent_id, ""),
            GetXY=lambda agent_id: positions[agent_id],
        ),
        "AgentArray": SimpleNamespace(
            GetAgentArray=lambda: list(order if order is not None else names)
        ),
        "Player": SimpleNamespace(GetXY=lambda: player_xy),
    }
    exec(FUNCTION_CODE, namespace)
    lookup = cast(Callable[[str], int], namespace["GetAgentIDByName"])
    return lookup(query)


class AgentIDByNameNearestTests(unittest.TestCase):
    def test_returns_zero_when_nothing_matches(self) -> None:
        result = _lookup(
            "Xandra",
            names={1: "Merchant"},
            valid={1},
            positions={1: (1.0, 1.0)},
        )
        self.assertEqual(result, 0)

    def test_returns_single_valid_match(self) -> None:
        result = _lookup(
            "Xandra",
            names={7: "High Priest Xandra"},
            valid={7},
            positions={7: (100.0, 200.0)},
            player_xy=(50.0, 50.0),
        )
        self.assertEqual(result, 7)

    def test_multiple_partial_matches_return_nearest(self) -> None:
        result = _lookup(
            "bandit",
            names={
                1: "Bandit",
                2: "Bandit Chief",
                3: "Merchant",
                4: "Highway Bandit",
            },
            valid={1, 2, 3, 4},
            positions={
                1: (200.0, 100.0),
                2: (110.0, 100.0),
                3: (100.0, 100.0),
                4: (150.0, 150.0),
            },
            player_xy=(100.0, 100.0),
        )
        self.assertEqual(result, 2)

    def test_matching_is_case_insensitive(self) -> None:
        result = _lookup(
            "XANDRA",
            names={10: "High Priest Xandra"},
            valid={10},
            positions={10: (1.0, 1.0)},
        )
        self.assertEqual(result, 10)

    def test_invalid_matches_are_ignored(self) -> None:
        result = _lookup(
            "Bandit",
            names={1: "Bandit", 2: "Bandit"},
            valid={2},
            positions={1: (0.0, 0.0), 2: (10.0, 0.0)},
        )
        self.assertEqual(result, 2)

    def test_only_invalid_matches_returns_zero(self) -> None:
        result = _lookup(
            "Bandit",
            names={1: "Bandit"},
            valid=set(),
            positions={1: (0.0, 0.0)},
        )
        self.assertEqual(result, 0)

    def test_equal_distance_keeps_first_agent_array_match(self) -> None:
        result = _lookup(
            "Twin",
            names={5: "Twin", 6: "Twin"},
            valid={5, 6},
            positions={5: (0.0, 10.0), 6: (10.0, 0.0)},
            order=[6, 5],
        )
        self.assertEqual(result, 6)


if __name__ == "__main__":
    unittest.main()
