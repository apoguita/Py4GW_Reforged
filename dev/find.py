"""Find existing code before writing new code.

    python dev/find.py "enter mission"      every word must match
    python dev/find.py "enter mission" --all

Searches function and class names, docstrings, paths, widgets, widgets and recipes. Shared code
is listed first. If nothing matches every word, results that match the most words are shown.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from check import ROOT
from check import SKIPPED
from check import parse
from check import read_text
from check import repo_files

LIMIT = 30
SHARED = ("apps/py4gw/engine/", "apps/py4gw/builds/")


@dataclass(frozen=True)
class Entry:
    path: str
    line: int
    kind: str
    name: str
    description: str
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}  [{self.kind}] {self.name} - {self.description}"


def _first_line(text: str | None) -> str:
    return next((line.strip() for line in (text or "").splitlines() if line.strip()), "")


def _python_entries(path: str, source: str, is_widget: bool) -> list[Entry]:
    try:
        tree = parse(source)
    except (SyntaxError, ValueError):
        return []
    module_doc = ast.get_docstring(tree)
    title = Path(path).stem
    for node in tree.body:
        if (
            isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "MODULE_NAME" and isinstance(node.value, ast.Constant)
        ):
            title = str(node.value.value)
    kind = "widget" if is_widget else "module"
    entries = [Entry(path, 1, kind, title, _first_line(module_doc) or path, f"{path} {title} {module_doc or ''}")]

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{scope}{child.name}"
                doc = ast.get_docstring(child)
                if isinstance(child, ast.ClassDef):
                    entry_kind, summary = "class", f"class {child.name}"
                else:
                    entry_kind, summary = "function", f"def {child.name}({ast.unparse(child.args)})"
                entries.append(Entry(
                    path, child.lineno, entry_kind, name, _first_line(doc) or summary, f"{path} {name} {doc or ''}",
                ))
                if isinstance(child, ast.ClassDef):  # Functions inside functions cannot be reused.
                    visit(child, f"{name}.")
            else:
                visit(child, scope)

    visit(tree, "")
    return entries


def _json_entries(path: str, source: str) -> list[Entry]:
    try:
        data: Any = json.loads(source)
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    name = str(data.get("name") or Path(path).stem)
    if path.endswith("/widget.json"):
        authors = data.get("authors") or []
        credit = ", ".join(map(str, authors)) if isinstance(authors, list) else str(authors)
        summary = f"{data.get('category', 'no category')}, by {credit or 'unknown'}"
        return [Entry(path, 1, "widget", name, summary, f"{path} {name} {summary}")]
    steps = data.get("steps")
    if not isinstance(steps, list):
        return []
    titles = " ".join(str(step.get("name", "")) for step in steps if isinstance(step, dict))
    return [Entry(path, 1, "recipe", name, f"JSON recipe with {len(steps)} steps", f"{path} {name} {titles}")]


def _is_searchable(path: str) -> bool:
    if path.startswith(SKIPPED):
        return False
    return path.endswith((".py", ".pyi")) or (path.endswith(".json") and path.startswith(("apps/py4gw/widgets/", "apps/py4gw/engine/bot_building/modular/recipes/")))


def _spaced(text: str) -> str:
    """'BTMap.EnterChallenge' -> ' bt map enter challenge btmap enterchallenge', so words match from their start."""
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    return " " + " ".join(re.findall(r"[^\W_]+", f"{split} {text}")).lower()


def _score(entry: Entry, words: list[str]) -> tuple[int, int]:
    name, text = _spaced(entry.name), _spaced(entry.text)
    return sum(f" {word}" in text for word in words), sum(f" {word}" in name for word in words)


def search(root: Path, files: Iterable[str], query: str) -> tuple[list[Entry], bool]:
    """Return entries, best first, and whether they match every word."""
    words = [word.lower() for word in re.findall(r"[^\W_]+", query)]
    if not words:
        return [], True
    names = list(files)
    widget_folders = {path.rsplit("/", 1)[0] for path in names if path.endswith("/.widget")}
    found: list[tuple[int, int, Entry]] = []
    for path in filter(_is_searchable, names):
        source = read_text(root, path)
        haystack = f"{path} {source}".lower()
        if not any(word in haystack for word in words):
            continue
        if path.endswith(".json"):
            entries = _json_entries(path, source)
        else:
            entries = _python_entries(path, source, path.rsplit("/", 1)[0] in widget_folders)
        for entry in entries:
            matched, in_name = _score(entry, words)
            if matched:
                found.append((matched, in_name, entry))

    best = max((matched for matched, _, _ in found), default=0)

    def order(item: tuple[int, int, Entry]) -> tuple[int, int, str, int]:
        _, in_name, entry = item
        home = 0 if entry.path.startswith(SHARED) or "/_shared/" in entry.path else 1
        return -in_name, home, entry.path, entry.line

    kept = sorted((item for item in found if item[0] == best), key=order)
    return [entry for _, _, entry in kept], best == len(words)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find existing code before writing new code.")
    parser.add_argument("words", nargs="+", help="what you are looking for")
    parser.add_argument("--all", action="store_true", help=f"show every result, not just the first {LIMIT}")
    options = parser.parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    results, exact = search(ROOT, repo_files(), " ".join(options.words))
    if not results:
        print("Nothing found. Try fewer or different words.")
        return 1
    if not exact:
        print("Nothing matches every word. Closest results:\n")
    shown = results if options.all else results[:LIMIT]
    for entry in shown:
        print(entry)
    if len(shown) < len(results):
        print(f"\n{len(results) - len(shown)} more. Add a word to narrow it down, or use --all.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
