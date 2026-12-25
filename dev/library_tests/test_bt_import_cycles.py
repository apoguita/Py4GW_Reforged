"""The behaviour-tree modules must not import each other in a loop at load time.

A loop such as player -> consumables -> items -> player stops py4gw from
loading at all, in every client. Imports inside functions or under TYPE_CHECKING
are lazy and are not counted.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BT_DIR = REPO / "apps" / "py4gw" / "engine" / "bot_building" / "steps" / "behaviour_trees"
BT_PACKAGE = "py4gw.engine.bot_building.steps.behaviour_trees"


def _is_type_checking(node: ast.If) -> bool:
    test = node.test
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _load_time_imports(tree: ast.Module) -> list[ast.ImportFrom | ast.Import]:
    found: list[ast.ImportFrom | ast.Import] = []
    pending: list[ast.stmt] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            found.append(node)
        elif isinstance(node, ast.If) and not _is_type_checking(node):
            pending.extend(node.body)
            pending.extend(node.orelse)
        elif isinstance(node, ast.Try):
            pending.extend(node.body)
    return found


def _bt_targets(node: ast.ImportFrom | ast.Import, modules: set[str]) -> set[str]:
    names: list[str] = []
    if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
    elif node.level == 1:
        base = node.module or ""
        names = [base] if base else [alias.name for alias in node.names]
        names = [f"{BT_PACKAGE}.{name}" for name in names]
    elif node.level == 0 and node.module:
        names = [node.module]
    targets: set[str] = set()
    for name in names:
        if name.startswith(BT_PACKAGE + "."):
            short = name[len(BT_PACKAGE) + 1:].split(".")[0]
            if short in modules:
                targets.add(short)
    return targets


def _graph() -> dict[str, set[str]]:
    modules = {path.stem for path in BT_DIR.glob("*.py") if path.stem != "__init__"}
    graph: dict[str, set[str]] = {}
    for name in sorted(modules):
        source = (BT_DIR / f"{name}.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        edges: set[str] = set()
        for node in _load_time_imports(tree):
            edges |= _bt_targets(node, modules)
        edges.discard(name)
        graph[name] = edges
    return graph


def _find_cycle(graph: dict[str, set[str]]) -> list[str]:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str]:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if state.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if nxt not in state:
                cycle = visit(nxt)
                if cycle:
                    return cycle
        stack.pop()
        state[node] = 2
        return []

    for start in sorted(graph):
        if start not in state:
            cycle = visit(start)
            if cycle:
                return cycle
    return []


class BTImportCycleTests(unittest.TestCase):
    def test_graph_sees_the_modules(self) -> None:
        graph = _graph()
        self.assertIn("player", graph)
        self.assertIn("items", graph)
        self.assertIn("player", graph["items"], "items.py imports BTPlayer at load time")

    def test_no_load_time_import_cycle(self) -> None:
        cycle = _find_cycle(_graph())
        self.assertEqual(cycle, [], "load-time import loop: " + " -> ".join(cycle))


if __name__ == "__main__":
    unittest.main()
