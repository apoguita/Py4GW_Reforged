"""Tests for dev/check.py: python -m unittest discover -s dev/tests"""

from __future__ import annotations

import ast
import contextlib
import io
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check

BODY = '''
def {name}({arg}):
    """{doc}"""
    total = 0
    for item in {arg}:
        if item > 3:
            total += item
        else:
            total -= 1
    print(total)
    {last}
'''


def function(name: str = "work", arg: str = "items", doc: str = "Doc.", last: str = "return total") -> str:
    return BODY.format(name=name, arg=arg, doc=doc, last=last)


def mark(source: str) -> str:
    node = ast.parse(textwrap.dedent(source)).body[0]
    assert isinstance(node, ast.FunctionDef)
    return check.fingerprint(node)


class RepoCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, path: str, text: str = "") -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(textwrap.dedent(text), encoding="utf-8")

    def files(self) -> list[str]:
        return sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*") if path.is_file() and ".git" not in path.parts
        )

    def baseline(self) -> check.Baseline:
        groups, imports, names, _ = check.scan(self.root, self.files())
        path = self.root / "baseline.json"
        check.save_baseline(path, groups, imports, names)
        saved = check.load_baseline(path)
        path.unlink()
        return saved

    def problems(self, baseline: check.Baseline | None = None, changed: set[str] | None = None) -> list[str]:
        groups, imports, names, unreadable = check.scan(self.root, self.files())
        found = check.compare(groups, imports, names, baseline or check.Baseline(), changed or set())
        return [str(item) for item in unreadable + found]


class FingerprintTests(unittest.TestCase):
    def test_ignores_names_docstrings_and_formatting(self) -> None:
        other = function("other", "values", "Different.").replace("total", "result").replace("item > 3", "(item  >  3)")
        self.assertEqual(mark(function()), mark(other))

    def test_different_outside_name_or_value_is_different_code(self) -> None:
        self.assertNotEqual(mark(function()), mark(function().replace("print", "log")))
        self.assertNotEqual(mark(function()), mark(function().replace("3", "4")))

    def test_swapped_locals_are_different(self) -> None:
        self.assertNotEqual(
            mark("def f(a, b):\n    c = a + b\n    return a - b"),
            mark("def f(a, b):\n    c = a + b\n    return b - a"),
        )


class DuplicateTests(RepoCase):
    def test_copy_fails_and_names_the_shared_original(self) -> None:
        self.write("apps/py4gw/widgets/a.py", function("copy"))
        self.write("apps/py4gw/engine/game/b.py", function("original"))
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("apps/py4gw/widgets/a.py:2: 'copy'"), found)
        self.assertIn("'original' at apps/py4gw/engine/game/b.py:2", found[0])

    def test_the_changed_file_is_the_copy(self) -> None:
        self.write("apps/py4gw/widgets/old.py", function("original"))
        self.write("apps/py4gw/widgets/missions/_shared/new.py", function("copy"))
        found = self.problems(changed={"apps/py4gw/widgets/missions/_shared/new.py"})
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("apps/py4gw/widgets/missions/_shared/new.py:"), found)

    def test_short_functions_are_allowed(self) -> None:
        short = "def f(a):\n    b = a\n    c = b\n    d = c\n    return d\n"
        self.write("apps/py4gw/widgets/a.py", short)
        self.write("apps/py4gw/widgets/b.py", short)
        self.assertEqual(self.problems(), [])

    def test_baseline_allows_old_copies_but_not_a_third(self) -> None:
        self.write("apps/py4gw/widgets/a.py", function())
        self.write("apps/py4gw/widgets/b.py", function())
        saved = self.baseline()
        self.assertEqual(self.problems(saved), [])
        self.write("apps/py4gw/engine/game/c.py", function())  # Sorts before the known copies, but is still the new one.
        found = self.problems(saved)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("apps/py4gw/engine/game/c.py:"), found)

    def test_known_copies_can_be_fixed_together(self) -> None:
        for name in "abc":
            self.write(f"apps/py4gw/widgets/{name}.py", function())
        saved = self.baseline()
        for name in "ab":
            self.write(f"apps/py4gw/widgets/{name}.py", function(last="return total + 1"))
        self.assertEqual(self.problems(saved), [])

    def test_moving_a_known_copy_is_allowed(self) -> None:
        self.write("apps/py4gw/widgets/a.py", function())
        self.write("apps/py4gw/widgets/b.py", function())
        saved = self.baseline()
        (self.root / "apps/py4gw/widgets/b.py").unlink()
        self.write("apps/py4gw/widgets/missions/_shared/b.py", function())
        self.assertEqual(self.problems(saved), [])

    def test_inner_functions_are_reported_once(self) -> None:
        outer = "def outer():\n" + textwrap.indent(function().strip(), "    ") + "\n    return work\n"
        self.write("apps/py4gw/widgets/a.py", outer)
        self.write("apps/py4gw/widgets/b.py", outer)
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn("'outer'", found[0])


class ImportTests(RepoCase):
    def assert_import(self, path: str, line: str, reason: str | None) -> None:
        with self.subTest(path=path, line=line):
            self.write(path, line)
            found = self.problems()
            (self.root / path).unlink()
            if reason is None:
                self.assertEqual(found, [])
            else:
                self.assertEqual(len(found), 1, found)
                self.assertIn(reason, found[0])

    def test_rules(self) -> None:
        app = "apps/py4gw"
        for path in (
            "engine/basics/timer.py", "engine/game/native/dll.py", "engine/game/agents.py", "engine/systems/combat.py",
            "engine/bot_building/steps/walk.py", "engine/bot_building/tree.py", "builds/any_profession/monk.py",
            "widgets/endgame/dungeons/_shared/enter.py", "widgets/farming/_shared/loop.py", "widgets/endgame/dungeons/one/helper.py",
            "widgets/system/two/helper.py",
        ):
            self.write(f"{app}/{path}", "x = 1\n")
        self.write("apps/bridge/client.py", "x = 1\n")
        for folder in ("endgame/dungeons/one", "system/two"):
            self.write(f"{app}/widgets/{folder}/widget.json", "{}")
        for path, line, reason in (
            ("engine/systems/a.py", "from py4gw.engine.game import agents", None),
            ("engine/game/a.py", "from py4gw.engine.systems import combat", "'game' must not import 'systems'"),
            ("engine/game/a.py", "def f():\n    from ..systems import combat", "'game' must not import 'systems'"),
            ("engine/basics/a.py", "import py4gw.engine.game.native.dll", "'basics' must not import 'native'"),
            ("engine/systems/a.py", "from py4gw.engine.bot_building.steps import walk", "'systems' must not import 'steps'"),
            ("engine/bot_building/steps/a.py", "from py4gw.engine.bot_building import tree", "'steps' must not import"),
            ("engine/bot_building/a.py", "from py4gw.engine.basics.timer import x", None),
            ("engine/bot_building/a.py", "from py4gw.builds.any_profession import monk", "'bot_building' must not import 'builds'"),
            ("engine/bot_building/a.py", "import py4gw.widgets.system.two.helper", "must not import a widget"),
            ("builds/any_profession/a.py", "from py4gw.engine.bot_building import tree", None),
            ("builds/any_profession/a.py", "import py4gw.widgets.farming._shared.loop", "must not import from widgets"),
            ("widgets/endgame/dungeons/_shared/a.py", "import py4gw.builds.any_profession.monk", None),
            ("widgets/endgame/dungeons/_shared/a.py", "from py4gw.widgets.endgame.dungeons._shared import enter", None),
            ("widgets/endgame/dungeons/_shared/a.py", "from py4gw.widgets.farming._shared import loop", "another one"),
            ("widgets/endgame/dungeons/_shared/a.py", "import py4gw.widgets.endgame.dungeons.one.helper", "must not import a widget"),
            ("widgets/endgame/dungeons/_shared/a.py", "import apps.bridge.client", "must not import another app"),
            ("widgets/endgame/dungeons/one/_shared/a.py", "from py4gw.widgets.endgame.dungeons._shared import enter", None),
            ("widgets/endgame/dungeons/one/sub/a.py", "from py4gw.widgets.endgame.dungeons.one import helper", None),
            ("widgets/endgame/dungeons/one/a.py", "from py4gw.widgets.system.two import helper", "must not import each other"),
            ("widgets/endgame/dungeons/one/a.py", "import py4gw.widgets.endgame.dungeons._shared.enter", None),
            ("widgets/system/two/a.py", "import py4gw.widgets.farming._shared.loop", None),
            ("widgets/system/two/a.py", "import apps.bridge.client", None),
        ):
            self.assert_import(f"{app}/{path}", line, reason)

    def test_type_only_imports_are_allowed(self) -> None:
        self.write("apps/py4gw/engine/bot_building/tree.py")
        self.write(
            "apps/py4gw/engine/game/a.py",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from py4gw.engine.bot_building import tree\n",
        )
        self.assertEqual(self.problems(), [])

    def test_the_package_facade_does_not_hide_the_real_file(self) -> None:
        self.write("apps/py4gw/engine/bot_building/__init__.py", "from .tree import Tree\n")
        self.write("apps/py4gw/engine/bot_building/tree.py", "class Tree: ...\n")
        self.write("apps/py4gw/engine/game/a.py", "from py4gw.engine.bot_building import Tree\n")
        self.assertIn("'game' must not import 'bot_building'", " ".join(self.problems()))

    def test_imports_that_point_at_nothing(self) -> None:
        self.write("apps/py4gw/widgets/missions/_shared/__init__.py")
        self.write("apps/py4gw/widgets/missions/_shared/real.py", "import os\nLIMIT: int = 3\nif os.name:\n    SPEED = 1\ndef go():\n    global late\n")
        self.write("apps/py4gw/widgets/missions/_shared/star.py", "from py4gw.widgets.missions._shared.real import *\n")
        self.write("apps/py4gw/widgets/missions/_shared/dynamic.py", "def __getattr__(name):\n    return name\n")
        self.write("apps/py4gw/widgets/missions/_shared/user.py", """\
            import json
            from missing_library import anything
            from . import real, star
            from .real import LIMIT, SPEED, go, late, os
            from py4gw.widgets.missions._shared.star import LIMIT, go
            from py4gw.widgets.missions._shared.dynamic import whatever
            from py4gw.widgets.missions._shared.real import moved
            import py4gw.widgets.missions._shared.gone
            from .gone import thing
        """)
        found = self.problems()
        self.assertEqual(found, [
            "apps/py4gw/widgets/missions/_shared/user.py:7: imports py4gw.widgets.missions._shared.real.moved: it doesn't exist.",
            "apps/py4gw/widgets/missions/_shared/user.py:8: imports py4gw.widgets.missions._shared.gone: it doesn't exist.",
        ])

    def test_baseline_allows_old_imports(self) -> None:
        self.write("apps/py4gw/widgets/x/_shared/tool.py")
        self.write("apps/py4gw/widgets/y/_shared/a.py", "from py4gw.widgets.x._shared import tool\n")
        saved = self.baseline()
        self.write("apps/py4gw/widgets/y/_shared/a.py", "\n\nfrom py4gw.widgets.x._shared import tool\n")
        self.assertEqual(self.problems(saved), [])


class NameTests(RepoCase):
    def test_new_src_names_fail(self) -> None:
        self.write("apps/py4gw/engine/old_src/a.py")
        saved = self.baseline()
        self.write("apps/py4gw/engine/old_src/b.py")
        self.assertEqual(self.problems(saved), [])
        self.write("apps/py4gw/engine/old_src/c_src.py")
        self.write("apps/py4gw/widgets/new_src/_shared/d.py")
        self.assertEqual(len(self.problems(saved)), 2)

    def test_misplaced_files_and_folder_names(self) -> None:
        for path in ("Bots/jane/a.py", "loose.py", "apps/py4gw/widgets/My Bot/widget.py", "apps/py4gw/widgets/my_bot/widget.py", "Bots/a.txt"):
            self.write(path)
        found = " ".join(self.problems())
        self.assertIn("'Bots/jane/a.py' belongs in apps/py4gw/widgets, apps/py4gw/builds, apps/py4gw/engine", found)
        self.assertIn("'loose.py' belongs in", found)
        self.assertIn("'apps/py4gw/widgets/My Bot' must be a lowercase", found)
        self.assertEqual(len(self.problems()), 3)


    def test_only_the_listed_folders_hold_widgets_and_builds(self) -> None:
        good = (
            "widgets/system/clock", "widgets/farming/weapons/totem_axe", "widgets/farming/festivals/halloween/quests",
            "widgets/campaigns/factions/missions/02_zen_daijun", "widgets/campaigns/any_campaign/missions/any_mission/picker",
            "widgets/campaigns/bonus_mission_pack/missions/togo", "widgets/endgame/dungeons/oolas_lab/heroes",
        )
        bad = (
            "widgets/bots/clock", "widgets/farming/totem_axe", "widgets/campaigns/factions/missions/zen_daijun",
            "widgets/campaigns/cantha/quests/a", "widgets/party/clock",
        )
        for folder in (*good, *bad):
            self.write(f"apps/py4gw/{folder}/widget.json", "{}")
        for path in ("builds/assassin/a_me/x.py", "builds/any_profession/x.py", "builds/skills/monk/x.py", "builds/_shared/x.py"):
            self.write(f"apps/py4gw/{path}")
        for path in ("builds/Assassin/x.py", "builds/assassin/x.py", "builds/helpers/x.py"):
            self.write(f"apps/py4gw/{path}")
        self.write("apps/py4gw/widgets/endgame/dungeons/any_dungeon/_shared/x.py")
        found = self.problems()
        self.assertEqual(len(found), len(bad) + 2 + 1, found)  # Windows sees Assassin and assassin as one folder.
        for folder in bad:
            self.assertIn(f"'apps/py4gw/{folder}' is not a place", " ".join(found))


class CommandTests(RepoCase):
    def run_check(self, *argv: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = check.main(list(argv), self.root, self.root / "dev/baseline.json")
        return code, output.getvalue()

    def test_uncommitted_files_are_checked_and_update_never_accepts(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.write("dev/keep.txt")
        self.write("apps/py4gw/widgets/a.py", function())
        self.write("apps/py4gw/widgets/b.py", function())
        self.assertEqual(self.run_check()[0], 1)
        self.assertEqual(self.run_check("--update-baseline")[0], 1)
        self.assertFalse((self.root / "dev/baseline.json").exists())
        self.assertEqual(self.run_check("--accept-new")[0], 0)
        self.assertEqual(self.run_check()[0], 0)
        (self.root / "apps/py4gw/widgets/b.py").unlink()
        self.assertEqual(self.run_check("--update-baseline")[0], 0)
        self.assertEqual(check.load_baseline(self.root / "dev/baseline.json").duplicates, {})

    def test_a_file_that_cannot_be_parsed_fails(self) -> None:
        self.write("apps/py4gw/widgets/a.py", "def broken(:\n")
        self.assertIn("cannot be parsed", " ".join(self.problems()))


if __name__ == "__main__":
    unittest.main()
