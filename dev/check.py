"""Fail when a change adds a copied function, a broken or forbidden import, or a misplaced file.

    python dev/check.py                     check the working tree against dev/check_baseline.json
    python dev/check.py --update-baseline   drop fixed problems from the baseline (never adds any)
    python dev/check.py --accept-new        also record new problems; needs a maintainer's agreement

Problems that existed when the baseline was made are allowed. The placement rules are in docs/where-things-live.md.
Imports built at run time (importlib, __import__) and type-only imports are not checked.
"""

from __future__ import annotations

import argparse
import ast
import gc
import hashlib
import json
import os
import re
import subprocess
import sys
import warnings
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASELINE = Path(__file__).with_name("check_baseline.json")
MIN_LINES = 8
SKIPPED = ("docs/",)
PACKAGE = "apps/py4gw"  # Imported as `py4gw`.
FACADES = {f"{PACKAGE}/engine/bot_building/Routines.py"}

# Each layer may import the layers listed here, and itself. Widgets and their `_shared` folders may import them all.
_LOW = {"game_data", "basics", "native", "game", "storage", "ui"}
LAYERS: dict[str, set[str]] = {
    "game_data": set(),
    "basics": {"game_data"},
    "native": {"game_data", "basics"},
    "game": {"game_data", "basics", "native"},
    "storage": {"game_data", "basics", "native"},
    "ui": {"game_data", "basics", "native", "storage"},
    "systems": _LOW,
    "steps": _LOW | {"systems"},
    "bot_building": _LOW | {"systems", "steps"},
    "builds": _LOW | {"systems", "steps", "bot_building"},
}

PLACES: dict[str, str] = {
    f"{PACKAGE}/engine/game_data": "game_data",
    f"{PACKAGE}/engine/basics": "basics",
    f"{PACKAGE}/engine/basics/storage": "storage",
    f"{PACKAGE}/engine/basics/ui": "ui",
    f"{PACKAGE}/engine/game": "game",
    f"{PACKAGE}/engine/game/native": "native",
    f"{PACKAGE}/engine/systems": "systems",
    f"{PACKAGE}/engine/bot_building": "bot_building",
    f"{PACKAGE}/engine/bot_building/steps": "steps",
    f"{PACKAGE}/builds": "builds",
}

# The only folders that may hold Python files.
HOMES = (
    f"{PACKAGE}/widgets/", f"{PACKAGE}/builds/", f"{PACKAGE}/engine/", "dev/", "apps/bridge/", "apps/launcher/",
)
MANAGER = "Py4GW_widget_manager.py"  # Started by the DLL.

# The folders of docs/where-things-live.md. A new one is added there first.
_NAME = "[a-z0-9][a-z0-9_]*"
_CAMPAIGN = "(?:prophecies|factions|nightfall|eye_of_the_north|beyond|any_campaign)"
WIDGET_PLACES = re.compile("|".join((
    "_template",
    f"system/(?:developer/)?{_NAME}(?:/{_NAME})*",
    f"farming/(?:festivals/{_NAME}|chest_runs|tomes|weapons|materials|trophies|mixed_loot)(?:/{_NAME})+",
    f"endgame/(?:bounties|dungeons|elite_areas|vanquishing)(?:/{_NAME})+",
    f"character/(?:titles|skills|heroes|pets|hall_of_monuments|modes)(?:/{_NAME})+",
    f"items/(?:trading|crafting|consumables|inventory)(?:/{_NAME})+",
    f"campaigns/{_CAMPAIGN}/(?:leveling|outposts|story|quests|challenge_missions|minigames)(?:/{_NAME})+",
    rf"campaigns/{_CAMPAIGN}/missions/(?:\d\d_{_NAME}|any_mission)(?:/{_NAME})*",
    f"campaigns/bonus_mission_pack/missions(?:/{_NAME})+",
    f"party/(?:team|combat)(?:/{_NAME})+",
    f"interface/(?:map|chat_and_guild|calendar_and_timers|client)(?:/{_NAME})+",
)))
_PROFESSION = "(?:any_profession|assassin|dervish|elementalist|mesmer|monk|necromancer|paragon|ranger|ritualist|warrior)"
_LETTERS = "(?:a|d|e|me|mo|n|p|r|rt|w)"
BUILD_PLACES = re.compile(
    f"_shared|_template|any_profession|{_PROFESSION}/{_LETTERS}_(?:any|{_LETTERS})|skills(?:/{_PROFESSION})?"
)
ENGINE_PLACES = re.compile(
    "game_data|(?:game|systems)(?:/.+)?|basics(?:/(?:storage|ui)(?:/.+)?)?"
    "|bot_building(?:/(?:build_base|botting|botting_tree|modular|steps|supplies|team)(?:/.+)?)?"
)
ENGINE_FILES = (f"{PACKAGE}/engine/__init__.py", f"{PACKAGE}/engine/startup.py")


@dataclass(frozen=True)
class Function:
    path: str
    name: str
    line: int
    length: int
    fingerprint: str

    @property
    def key(self) -> str:
        return f"{self.path}::{self.name}"


@dataclass(frozen=True)
class BadImport:
    path: str
    line: int
    target: str
    reason: str

    @property
    def key(self) -> str:
        return f"{self.path} -> {self.target}"


@dataclass
class Baseline:
    duplicates: dict[str, list[str]] = field(default_factory=dict)
    imports: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


# --- reading the repository -------------------------------------------------


def repo_files(root: Path = ROOT) -> list[str]:
    """Tracked files plus new ones git does not ignore, so work is checked before it is committed."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, check=True,
    ).stdout.decode("utf-8")
    return sorted({name for name in listed.split("\0") if name and (root / name).is_file()})


def changed_files(root: Path) -> set[str]:
    """Files this change adds or edits, used to tell a new copy from the original."""

    def git(*arguments: str) -> str:
        done = subprocess.run(["git", *arguments], cwd=root, capture_output=True)
        return done.stdout.decode("utf-8") if done.returncode == 0 else ""

    # GitHub checks out a merge commit, whose first parent is the target branch.
    in_pull_request = os.environ.get("GITHUB_EVENT_NAME") == "pull_request"
    base = "HEAD^1" if in_pull_request else git("merge-base", "HEAD", "origin/main").strip() or "HEAD"
    listed = git("diff", "--name-only", "-z", base) + git("ls-files", "-z", "--others", "--exclude-standard")
    return {name for name in listed.split("\0") if name}


def read_text(root: Path, path: str) -> str:
    return (root / path).read_text(encoding="utf-8-sig", errors="replace")


def is_checked(path: str) -> bool:
    return path.endswith(".py") and not path.startswith(SKIPPED)


def parse(source: str) -> ast.Module:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source)


def parse_files(root: Path, files: Iterable[str]) -> tuple[dict[str, ast.Module], list[Problem]]:
    parsed: dict[str, ast.Module] = {}
    problems: list[Problem] = []
    for path in files:
        try:
            parsed[path] = parse(read_text(root, path))
        except (SyntaxError, ValueError) as error:
            problems.append(Problem(path, getattr(error, "lineno", None) or 1, f"cannot be parsed: {error}"))
    return parsed, problems


# --- copied functions -------------------------------------------------------


def _without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    first = body[0] if body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        return body[1:]
    return body


def _local_names(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    outer: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)
        ):
            if node.name:
                names.add(node.name)
        elif isinstance(node, ast.Global):
            outer.update(node.names)
    return names - outer


_NAME_FIELDS = {"id", "arg", "name"}
_IGNORED_FIELDS = {"ctx", "kind", "type_comment", "type_params"}


def fingerprint(function: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Hash a body, ignoring local names, docstrings and formatting.

    Names from outside the function still count: calling something else is different code. The
    tree is written out here because ast.dump changes between Python versions.
    """
    local = _local_names(function)
    numbers: dict[str, str] = {}
    out: list[str] = []

    def write(value: Any, name_field: bool = False) -> None:
        if isinstance(value, ast.AST):
            out.append(f"({type(value).__name__}")
            keeps_names = isinstance(value, (ast.keyword, ast.alias))
            for name in value._fields:
                child = getattr(value, name, None)
                if name in _IGNORED_FIELDS or child is None or child == []:
                    continue
                if name == "body" and isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    child = _without_docstring(child)
                out.append(f" {name}=")
                write(child, name in _NAME_FIELDS and not keeps_names)
            out.append(")")
        elif isinstance(value, list):
            out.append("[")
            for item in value:
                write(item)
            out.append("]")
        elif name_field and value in local:
            out.append(numbers.setdefault(value, f"%{len(numbers)}"))
        else:
            out.append(repr(value))

    for statement in _without_docstring(function.body):
        write(statement)
    return hashlib.sha256("".join(out).encode("utf-8", "surrogatepass")).hexdigest()[:20]


def functions_in(path: str, tree: ast.Module, lines: list[str]) -> list[Function]:
    found: list[Function] = []

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{scope}{child.name}"
                if not isinstance(child, ast.ClassDef):
                    body = _without_docstring(child.body)
                    if body:
                        span = lines[body[0].lineno - 1:body[-1].end_lineno]
                        length = sum(1 for line in span if line.strip() and not line.lstrip().startswith("#"))
                        # A copy squeezed onto fewer lines still counts, so short ones are kept for matching.
                        if length >= MIN_LINES // 2:
                            found.append(Function(path, name, child.lineno, length, fingerprint(child)))
                visit(child, f"{name}.")
            else:
                visit(child, scope)

    visit(tree, "")
    return found


def functions_in_files(root: Path, paths: list[str]) -> list[Function]:
    gc.disable()  # See scan().
    found: list[Function] = []
    for path in paths:
        source = read_text(root, path)
        try:
            tree = parse(source)
        except (SyntaxError, ValueError):
            continue  # parse_files reports it.
        found += functions_in(path, tree, source.splitlines())
    return found


def duplicate_groups(functions: Iterable[Function]) -> dict[str, list[Function]]:
    groups: defaultdict[str, list[Function]] = defaultdict(list)
    for function in functions:
        groups[function.fingerprint].append(function)
    return {
        mark: members for mark, members in groups.items()
        if len(members) > 1 and max(member.length for member in members) >= MIN_LINES
    }


def _home_rank(path: str) -> int:
    """Lower is a better home for shared code."""
    for rank, prefix in enumerate((f"{PACKAGE}/engine/", f"{PACKAGE}/builds/")):
        if path.startswith(prefix):
            return rank
    return 2 if "/_shared/" in path else 3


def _original_first(function: Function) -> tuple[int, str, int]:
    return _home_rank(function.path), function.path, function.line


def new_duplicates(
    groups: dict[str, list[Function]], baseline: dict[str, list[str]], changed: set[str]
) -> list[Problem]:
    known_groups = [set(keys) for keys in baseline.values()]
    groups_of: defaultdict[str, list[int]] = defaultdict(list)
    for index, keys in enumerate(known_groups):
        for key in keys:
            groups_of[key].append(index)

    offenders: list[tuple[Function, Function]] = []
    for mark, members in groups.items():
        if len(members) <= len(baseline.get(mark, ())):
            continue  # Nothing was added; a copy may have moved.
        keys = {member.key for member in members}
        candidates = {index for key in keys for index in groups_of[key]}
        if any(keys <= known_groups[index] for index in candidates):
            continue  # Known copies that were edited in the same way.
        known = set(baseline.get(mark, ()))
        if not known and candidates:
            known = max((known_groups[index] for index in sorted(candidates)), key=lambda group: len(group & keys))
        ordered = sorted(members, key=lambda member: (
            member.key not in known, member.path in changed, *_original_first(member),
        ))
        original = ordered[0]
        offenders += [(copy, original) for copy in ordered[1:] if copy.key not in known]

    flagged = {copy.key for copy, _ in offenders}
    problems: list[Problem] = []
    for copy, original in offenders:
        parts = copy.name.split(".")
        if any(f"{copy.path}::{'.'.join(parts[:end])}" in flagged for end in range(1, len(parts))):
            continue  # The function around it is already reported.
        problems.append(Problem(
            copy.path, copy.line,
            f"'{copy.name}' has the same body as '{original.name}' at {original.path}:{original.line}. "
            "Use that one, or move it to a shared folder.",
        ))
    return problems


# --- imports ----------------------------------------------------------------


def as_path(module: str) -> str:
    path = module.replace(".", "/")
    return f"apps/{path}" if path.split("/")[0] == "py4gw" else path


def layer_of(path: str) -> str | None:
    parts = path.split("/")
    for end in range(len(parts), 0, -1):
        layer = PLACES.get("/".join(parts[:end]))
        if layer:
            return layer
    return None


class Imports:
    """Resolves imports to the file that defines the name, looking through the package facades."""

    def __init__(self, trees: dict[str, ast.Module]) -> None:
        self.trees = trees
        self._exports: dict[str, dict[str, str]] = {}
        self._names: dict[str, set[str] | None] = {}
        self.folders = {
            "/".join(parts[:end]) for parts in (path.split("/") for path in trees) for end in range(1, len(parts))
        }
        self.tops = {path.split("/")[0].removesuffix(".py") for path in trees} | {"py4gw"}

    def file_of(self, module: str) -> str | None:
        base = as_path(module)
        return next((path for path in (f"{base}.py", f"{base}/__init__.py") if path in self.trees), None)

    @staticmethod
    def absolute(path: str, node: ast.ImportFrom) -> str:
        if not node.level:
            return node.module or ""
        package = path.split("/")[:-1]
        package = package[: len(package) - node.level + 1]
        if package[:2] == PACKAGE.split("/"):
            package = package[1:]
        return ".".join([*package, *([node.module] if node.module else [])])

    def exports(self, path: str) -> dict[str, str]:
        if path in self._exports:
            return self._exports[path]
        found = self._exports[path] = {}
        pending: list[ast.stmt] = list(self.trees[path].body)
        while pending:
            node = pending.pop(0)
            if isinstance(node, (ast.If, ast.Try)):
                pending += [*node.body, *node.orelse]
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                found[node.name] = path
            elif isinstance(node, ast.ImportFrom):
                module = self.absolute(path, node)
                for alias in node.names:
                    if alias.name == "*":
                        source = self.file_of(module)
                        for name, origin in (self.exports(source) if source else {}).items():
                            found.setdefault(name, origin)
                    else:
                        origin = self.resolve(module, alias.name)
                        if origin:
                            found[alias.asname or alias.name] = origin
        return found

    def resolve(self, module: str, name: str) -> str | None:
        direct = self.file_of(f"{module}.{name}")
        if direct:
            return direct
        path = self.file_of(module)
        if path and (path.endswith("/__init__.py") or path in FACADES):
            return self.exports(path).get(name, path)
        return path

    def names_in(self, path: str) -> set[str] | None:
        """Every name a module could offer, or None when that cannot be known without running it."""
        if path in self._names:
            return self._names[path]
        self._names[path] = set()  # Stops modules that star-import each other from looping.
        found: set[str] = set()
        known = True
        pending: list[ast.AST] = [*self.trees[path].body]
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.add(node.name)
                # Functions can add module names with `global`.
                found.update(name for inner in ast.walk(node) if isinstance(inner, ast.Global) for name in inner.names)
            elif isinstance(node, ast.Import):
                found.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name != "*":
                        found.add(alias.asname or alias.name)
                        continue
                    source = self.file_of(self.absolute(path, node))
                    offered = self.names_in(source) if source else None
                    known = known and offered is not None
                    found.update(offered or ())
            else:
                if isinstance(node, ast.Name):
                    if isinstance(node.ctx, ast.Store):
                        found.add(node.id)
                    known = known and node.id != "globals"
                pending += ast.iter_child_nodes(node)
        self._names[path] = found if known and "__getattr__" not in found else None
        return self._names[path]

    def missing(self, path: str) -> list[tuple[int, str]]:
        """(line, name) of imports from this repository that point at nothing."""

        def is_module(name: str) -> bool:
            return self.file_of(name) is not None or as_path(name) in self.folders

        found: list[tuple[int, str]] = []
        for node in ast.walk(self.trees[path]):
            if isinstance(node, ast.Import):
                found += [
                    (node.lineno, alias.name) for alias in node.names
                    if alias.name.split(".")[0] in self.tops and not is_module(alias.name)
                ]
            elif isinstance(node, ast.ImportFrom):
                module = self.absolute(path, node)
                if not node.level and module.split(".")[0] not in self.tops:
                    continue
                if not is_module(module):
                    found.append((node.lineno, module))
                    continue
                source = self.file_of(module)
                offered = self.names_in(source) if source else set[str]()
                if offered is None:
                    continue
                found += [
                    (node.lineno, f"{module}.{alias.name}") for alias in node.names
                    if alias.name != "*" and alias.name not in offered and not is_module(f"{module}.{alias.name}")
                ]
        return found

    def targets(self, path: str) -> list[tuple[int, str]]:
        """(line, target) pairs; the target is a file, or the dotted module when no file matches."""
        found: list[tuple[int, str]] = []
        pending: list[ast.AST] = [self.trees[path]]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Import):
                found += [(node.lineno, self.file_of(alias.name) or alias.name) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = self.absolute(path, node)
                found += [
                    (node.lineno, self.resolve(module, alias.name) or module or alias.name) for alias in node.names
                ]
            elif isinstance(node, ast.If) and _is_type_checking(node.test):
                pending += node.orelse
            else:
                pending += ast.iter_child_nodes(node)
        return sorted(set(found))


def _is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _shared_of(path: str) -> str | None:
    """`widgets/endgame/dungeons/_shared` for a file in it."""
    before, found, _ = path.partition("/_shared/")
    return f"{before}/_shared" if found and before.startswith(f"{PACKAGE}/widgets/") else None


def _widget_of(path: str, widget_folders: set[str]) -> str:
    folder = path.rsplit("/", 1)[0]
    while folder:
        if folder in widget_folders:
            return folder
        folder = folder.rpartition("/")[0]
    return "/".join(path.split("/")[:-1][:5])


def why_forbidden(path: str, target: str, widget_folders: set[str]) -> str | None:
    target_file = target if target.endswith(".py") else as_path(target) + "/_"
    if not path.startswith(f"{PACKAGE}/"):
        return None
    if target_file == MANAGER:
        return f"{PACKAGE} must not import {MANAGER}"
    from_shared, to_shared = _shared_of(path), _shared_of(target_file)
    to_widget = target_file.startswith(f"{PACKAGE}/widgets/") and not to_shared
    if path.startswith(f"{PACKAGE}/widgets/") and not from_shared:
        if to_widget and _widget_of(path, widget_folders) != _widget_of(target_file, widget_folders):
            return "widgets must not import each other"
        return None
    if to_widget:
        return "shared code must not import a widget"
    if target_file.startswith("apps/") and not target_file.startswith(f"{PACKAGE}/"):
        return "shared code must not import another app"
    if from_shared:
        if to_shared and not from_shared.startswith(to_shared.removesuffix("_shared")):
            return "a _shared folder must not import another one, except those of the folders around it"
        return None
    if to_shared:
        return "engine and builds must not import from widgets"
    source_layer, target_layer = layer_of(path), layer_of(target_file)
    if target in FACADES or path in FACADES or not source_layer or not target_layer:
        return None
    if source_layer != target_layer and target_layer not in LAYERS[source_layer]:
        return f"'{source_layer}' must not import '{target_layer}'"
    return None


def bad_imports(trees: dict[str, ast.Module], files: Iterable[str]) -> list[BadImport]:
    widget_folders = {path.rsplit("/", 1)[0] for path in files if path.endswith("/widget.json")}
    imports = Imports(trees)
    found: dict[str, BadImport] = {}
    for path in trees:
        for line, name in imports.missing(path):
            broken = BadImport(path, line, f"{name} (missing)", "it doesn't exist")
            found.setdefault(broken.key, broken)
        for line, target in imports.targets(path):
            reason = why_forbidden(path, target, widget_folders)
            if reason:
                bad = BadImport(path, line, target, reason)
                found.setdefault(bad.key, bad)
    return list(found.values())


# --- names ------------------------------------------------------------------


def bad_names(files: Iterable[str]) -> dict[str, tuple[str, str]]:
    """Misplaced files and badly named folders: what is wrong, and one file that shows it."""
    found: dict[str, tuple[str, str]] = {}
    for path in files:
        if path.startswith(SKIPPED):
            continue
        if path.endswith(".py") and not path.startswith(HOMES) and path not in (MANAGER, f"{PACKAGE}/__init__.py"):
            found[path] = "belongs in " + ", ".join(home.rstrip("/") for home in HOMES[:4]), path
        folder = path.rpartition("/")[0]
        misplaced = False
        if path.endswith("/widget.json") and folder.startswith(f"{PACKAGE}/widgets/"):
            misplaced = not WIDGET_PLACES.fullmatch(folder.removeprefix(f"{PACKAGE}/widgets/")) and "/_examples/" not in path
        elif path.endswith(".py") and path.startswith(f"{PACKAGE}/builds/") and path != f"{PACKAGE}/builds/__init__.py":
            misplaced = not BUILD_PLACES.fullmatch(folder.removeprefix(f"{PACKAGE}/builds").lstrip("/"))
            if not re.fullmatch(r"[a-z0-9_]+\.py", path.rpartition("/")[2]):
                found[path] = "must have a lowercase snake_case name", path
        elif path.endswith(".py") and path.startswith(f"{PACKAGE}/engine/") and path not in ENGINE_FILES:
            misplaced = not ENGINE_PLACES.fullmatch(folder.removeprefix(f"{PACKAGE}/engine").lstrip("/"))
        if misplaced:
            found.setdefault(folder, ("is not a place that docs/where-things-live.md lists", path))
        if re.search(r"/any_\w+/(?:.*/)?_shared/", path):
            found.setdefault(folder, ("is inside an any_... folder, which holds widgets only", path))
        parts = path.split("/")
        for index, part in enumerate(parts):
            is_file, name = index == len(parts) - 1, "/".join(parts[: index + 1])
            if (part.endswith("_src") and not is_file) or part.endswith("_src.py"):
                found.setdefault(name, ("ends in _src; name it by purpose", path))
            elif path.startswith(f"{PACKAGE}/widgets/") and "_shared" not in parts and index > 2 and not is_file and not re.fullmatch(r"[a-z0-9_]+", part):
                found.setdefault(name, ("must be a lowercase snake_case name", path))
    return found


# --- command line -----------------------------------------------------------


def scan(
    root: Path, files: list[str]
) -> tuple[dict[str, list[Function]], list[BadImport], dict[str, tuple[str, str]], list[Problem]]:
    gc.disable()  # Syntax trees hold no garbage, and rescanning them is slow.
    paths = [path for path in files if is_checked(path)]
    if len(paths) < 200:
        functions = functions_in_files(root, paths)
        trees, problems = parse_files(root, paths)
        imports = bad_imports(trees, files)
    else:  # Fingerprint in other processes while this one checks imports.
        paths.sort(key=lambda path: (root / path).stat().st_size, reverse=True)
        workers = min(4, os.cpu_count() or 1)
        shares = [paths[start::workers * 4] for start in range(workers * 4)]
        with ProcessPoolExecutor(workers) as pool:
            results = pool.map(functions_in_files, [root] * len(shares), shares)
            trees, problems = parse_files(root, paths)
            imports = bad_imports(trees, files)
            functions = [function for share in results for function in share]
    return duplicate_groups(functions), imports, bad_names(files), problems


def compare(
    groups: dict[str, list[Function]], imports: list[BadImport], names: dict[str, tuple[str, str]], baseline: Baseline,
    changed: set[str],
) -> list[Problem]:
    known_imports, known_names = set(baseline.imports), set(baseline.names)
    problems = new_duplicates(groups, baseline.duplicates, changed)
    problems += [
        Problem(bad.path, bad.line, f"imports {bad.target.removesuffix(' (missing)')}: {bad.reason}.")
        for bad in imports if bad.key not in known_imports
    ]
    problems += [
        Problem(path, 1, f"'{name}' {reason}.")
        for name, (reason, path) in names.items() if name not in known_names
    ]
    return sorted(problems, key=lambda problem: (problem.path, problem.line))


def load_baseline(path: Path) -> Baseline:
    if not path.is_file():
        return Baseline()
    data = json.loads(path.read_text(encoding="utf-8"))
    return Baseline(data["duplicates"], data["imports"], data["names"])


def save_baseline(
    path: Path, groups: dict[str, list[Function]], imports: list[BadImport], names: Iterable[str]
) -> None:
    by_first_member = sorted(
        (sorted(member.key for member in members), mark) for mark, members in groups.items()
    )
    data = {
        "duplicates": {mark: keys for keys, mark in by_first_member},
        "imports": sorted(bad.key for bad in imports),
        "names": sorted(names),
    }
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None, root: Path = ROOT, baseline_path: Path = BASELINE) -> int:
    parser = argparse.ArgumentParser(description="Check for copied functions, bad imports and misplaced files.")
    parser.add_argument("--update-baseline", action="store_true", help="drop fixed problems from the baseline")
    parser.add_argument("--accept-new", action="store_true", help="also record new problems in the baseline")
    options = parser.parse_args(argv)

    groups, imports, names, unreadable = scan(root, repo_files(root))
    problems = unreadable + compare(groups, imports, names, load_baseline(baseline_path), changed_files(root))

    if options.accept_new and not unreadable:
        save_baseline(baseline_path, groups, imports, names)
        print(f"Baseline saved. {len(problems)} new problem(s) accepted.")
        return 0
    for problem in problems:
        print(problem)
    if problems:
        print(f"\n{len(problems)} new problem(s). See CONTRIBUTING.md for where shared code goes.")
        return 1
    if options.update_baseline:
        save_baseline(baseline_path, groups, imports, names)
        print("Baseline updated.")
    print("OK: no new copied functions, bad imports or misplaced files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
