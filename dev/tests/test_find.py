"""Tests for dev/find.py: python -m unittest discover -s dev/tests"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import find

FILES = {
    "apps/py4gw/engine/game/Map.py": (
        'class Map:\n    def EnterChallenge(self):\n        """Enter a mission."""\n\n'
        "    def GetCenter(self, mission):\n        return 0\n"
    ),
    "Widgets/Bots/.widget": "",
    "Widgets/Bots/Runner.py": 'MODULE_NAME = "Lazy Runner"\n\ndef enter_mission(name, tries=2):\n    return name\n',
    "apps/py4gw/widgets/missions/widget.json": '{"name": "Missions", "category": "Bots", "authors": ["Ann", "Bo"]}',
    "apps/py4gw/engine/bot_building/modular/recipes/missions/borlis_pass.json": '{"name": "Borlis Pass", "steps": [{"name": "Beacon 1"}, {"type": "wait"}]}',
    "docs/old.py": "def enter_mission():\n    pass\n",
    "Widgets/Bots/broken.py": "def enter_mission(:\n",
}


class FindTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for path, text in FILES.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")

    def search(self, query: str) -> tuple[list[str], bool]:
        entries, exact = find.search(self.root, FILES, query)
        return [str(entry) for entry in entries], exact

    def test_names_and_docstrings_match_from_the_start_of_a_word(self) -> None:
        self.assertEqual(self.search("enter mission"), ([
            "Widgets/Bots/Runner.py:3  [function] enter_mission - def enter_mission(name, tries=2)",
            "apps/py4gw/engine/game/Map.py:2  [function] Map.EnterChallenge - Enter a mission.",
        ], True))

    def test_joined_names_match(self) -> None:
        self.assertIn("Map.EnterChallenge", self.search("enterchallenge")[0][0])

    def test_widgets_recipes_and_widgets(self) -> None:
        self.assertEqual(
            self.search("ann")[0], ["apps/py4gw/widgets/missions/widget.json:1  [widget] Missions - Bots, by Ann, Bo"]
        )
        self.assertEqual(self.search("beacon")[0], [
            "apps/py4gw/engine/bot_building/modular/recipes/missions/borlis_pass.json:1  [recipe] Borlis Pass - JSON recipe with 2 steps",
        ])
        self.assertIn("[widget] Lazy Runner", self.search("lazy")[0][0])

    def test_falls_back_to_the_closest_match(self) -> None:
        results, exact = self.search("borlis zebra")
        self.assertFalse(exact)
        self.assertEqual(len(results), 1)

    def test_nothing_found(self) -> None:
        self.assertEqual(self.search("zebra")[0], [])


if __name__ == "__main__":
    unittest.main()
