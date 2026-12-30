"""Offline contract tests for the shared Nicholas and Zaishen cycle reader.

Run: python "Examples and tests/tests/test_calendar_cycles.py"
"""

from __future__ import annotations

import ast
import importlib.util
import pathlib
import sys
import types
import unittest
from collections import Counter
from datetime import date, datetime, timedelta, timezone


ROOT = pathlib.Path(__file__).resolve().parents[2]
CORE = ROOT / "Py4GWCoreLib"


class _ModelIDMeta(type):
    _next = 1000

    def __getattr__(cls, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        value = _ModelIDMeta._next
        _ModelIDMeta._next += 1
        setattr(cls, name, value)
        return value


class ModelID(metaclass=_ModelIDMeta):
    pass


def _fake_package(name: str) -> types.ModuleType:
    package = types.ModuleType(name)
    package.__path__ = []
    sys.modules[name] = package
    return package


for package_name in (
    "Py4GWCoreLib",
    "Py4GWCoreLib.enums_src",
    "Py4GWCoreLib.py4gwcorelib_src",
    "Py4GWCoreLib.py4gwcorelib_src.system_settings",
    "Py4GWCoreLib.py4gwcorelib_src.system_settings.loot_filters",
):
    _fake_package(package_name)

model_module = types.ModuleType("Py4GWCoreLib.enums_src.Model_enums")
setattr(model_module, "ModelID", ModelID)
sys.modules["Py4GWCoreLib.enums_src.Model_enums"] = model_module


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


calendar_enums = _load(
    "Py4GWCoreLib.enums_src.Calendar_enums",
    CORE / "enums_src" / "Calendar_enums.py",
)
cycles = _load(
    "Py4GWCoreLib.py4gwcorelib_src.calendar_cycles",
    CORE / "py4gwcorelib_src" / "calendar_cycles.py",
)
nicholas_filter = _load(
    "Py4GWCoreLib.py4gwcorelib_src.system_settings.loot_filters.nicholas",
    CORE / "py4gwcorelib_src" / "system_settings" / "loot_filters" / "nicholas.py",
)


ANCHOR = date(2026, 4, 4)
TRACKS = {
    "mission": 69,
    "bounty": 66,
    "vanquish": 136,
    "combat": 28,
}


class CalendarCycleTests(unittest.TestCase):
    def test_cycle_lengths_and_shared_anchor(self) -> None:
        expected_first = {
            "mission": ("Sunjiang District", "Factions"),
            "bounty": ("Vengeful Aatxe", None),
            "vanquish": ("Silverwood", None),
            "combat": ("Random Arena", None),
        }
        for track, length in TRACKS.items():
            with self.subTest(track=track):
                entry = cycles.get_zaishen_for_day(track, ANCHOR)
                self.assertEqual(entry.track.value, track)
                self.assertEqual(entry.rotation_day, ANCHOR)
                self.assertEqual(entry.index, 0)
                self.assertEqual(entry.cycle_length, length)
                self.assertEqual(entry.name, expected_first[track][0])
                self.assertEqual(entry.campaign, expected_first[track][1])

    def test_day_before_anchor_is_last_entry(self) -> None:
        expected_last = {
            "mission": "Curse of the Nornbear",
            "bounty": "Eldritch Ettin",
            "vanquish": "Tangle Root",
            "combat": "Heroes' Ascent",
        }
        day = ANCHOR - timedelta(days=1)
        for track, name in expected_last.items():
            with self.subTest(track=track):
                entry = cycles.get_zaishen_for_day(track, day)
                self.assertEqual(entry.index, TRACKS[track] - 1)
                self.assertEqual(entry.name, name)

    def test_each_cycle_wraps_by_its_own_length(self) -> None:
        day = date(2026, 12, 31)
        for track, length in TRACKS.items():
            with self.subTest(track=track):
                entry = cycles.get_zaishen_for_day(track, day)
                after = cycles.get_zaishen_for_day(track, day + timedelta(days=length))
                before = cycles.get_zaishen_for_day(track, day - timedelta(days=length))
                self.assertEqual((after.index, after.name), (entry.index, entry.name))
                self.assertEqual((before.index, before.name), (entry.index, entry.name))

    def test_known_wiki_dates(self) -> None:
        cases = {
            date(2026, 12, 27): (
                "Gates of Kryta",
                "Fenrir",
                "Twin Serpent Lakes",
                "Guild Versus Guild",
            ),
            date(2026, 12, 31): (
                "Boreas Seabed",
                "Rotscale",
                "Tangle Root",
                "Codex Arena",
            ),
            date(2027, 1, 3): (
                "Ruins of Surmia",
                "Myish, Lady of the Lake",
                "The Arid Sea",
                "Random Arena",
            ),
            date(2027, 1, 4): (
                "Curse of the Nornbear",
                "Frostmaw the Kinslayer",
                "Nahpui Quarter",
                "Codex Arena",
            ),
        }
        for day, expected in cases.items():
            with self.subTest(day=day):
                actual = cycles.get_zaishen_day(day)
                self.assertEqual(
                    (
                        actual.mission.name,
                        actual.bounty.name,
                        actual.vanquish.name,
                        actual.combat.name,
                    ),
                    expected,
                )

    def test_granular_getters_and_combined_day_agree(self) -> None:
        day = date(2026, 12, 31)
        combined = cycles.get_zaishen_day(day)
        self.assertEqual(combined.day, day)
        self.assertEqual(combined.mission, cycles.get_zaishen_mission(day))
        self.assertEqual(combined.bounty, cycles.get_zaishen_bounty(day))
        self.assertEqual(combined.vanquish, cycles.get_zaishen_vanquish(day))
        self.assertEqual(combined.combat, cycles.get_zaishen_combat(day))
        self.assertEqual(
            cycles.get_zaishen_for_day("mission", day),
            cycles.get_zaishen_mission(day),
        )
        with self.assertRaises(ValueError):
            cycles.get_zaishen_for_day("unknown", day)

    def test_combat_keeps_all_repeated_entries(self) -> None:
        names = [
            cycles.get_zaishen_combat(ANCHOR + timedelta(days=offset)).name
            for offset in range(28)
        ]
        counts = Counter(names)
        self.assertEqual(len(counts), 7)
        self.assertEqual(set(counts.values()), {4})
        self.assertEqual(
            set(counts),
            {
                "Random Arena",
                "Fort Aspenwood",
                "Jade Quarry",
                "Heroes' Ascent",
                "Alliance Battles",
                "Guild Versus Guild",
                "Codex Arena",
            },
        )

    def test_bounty_uses_canonical_punctuation(self) -> None:
        names = {
            cycles.get_zaishen_bounty(ANCHOR + timedelta(days=offset)).name
            for offset in range(66)
        }
        canonical = {
            "Droajam, Mage of the Sands",
            "Myish, Lady of the Lake",
            "Chung, the Attuned",
            "Nulfastu, Earthbound",
            "Mobrin, Lord of the Marsh",
            "Ssuns, Blessed of Dwayna",
            "Ilsundur, Lord of Fire",
            "Murakai, Lady of the Night",
        }
        self.assertTrue(canonical.issubset(names))
        self.assertTrue(all(name.count(",") == 1 for name in canonical))

    def test_mission_entries_all_have_campaigns(self) -> None:
        campaigns = {
            cycles.get_zaishen_mission(ANCHOR + timedelta(days=offset)).campaign
            for offset in range(69)
        }
        self.assertEqual(
            campaigns,
            {"Prophecies", "Factions", "Nightfall", "Eye of the North"},
        )

    def test_zaishen_day_changes_at_1600_utc(self) -> None:
        before = datetime(2026, 12, 31, 15, 59, 59, tzinfo=timezone.utc)
        after = datetime(2026, 12, 31, 16, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(cycles.get_zaishen_rotation_day(before), date(2026, 12, 30))
        self.assertEqual(cycles.get_zaishen_rotation_day(after), date(2026, 12, 31))
        offset = datetime(
            2026,
            12,
            31,
            17,
            0,
            0,
            tzinfo=timezone(timedelta(hours=1)),
        )
        self.assertEqual(cycles.get_zaishen_rotation_day(offset), date(2026, 12, 31))
        with self.assertRaises(ValueError):
            cycles.get_zaishen_rotation_day(datetime(2026, 12, 31, 16, 0))

    def test_nicholas_changes_at_monday_1500_utc(self) -> None:
        before = datetime(2027, 1, 4, 14, 59, 59, tzinfo=timezone.utc)
        after = datetime(2027, 1, 4, 15, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(
            cycles.get_nicholas_rotation_week(before),
            date(2026, 12, 28),
        )
        self.assertEqual(
            cycles.get_nicholas_rotation_week(after),
            date(2027, 1, 4),
        )

    def test_nicholas_midweek_and_reference_values(self) -> None:
        entry = cycles.get_nicholas_for_day(date(2026, 12, 31))
        self.assertEqual(entry.week, date(2026, 12, 28))
        self.assertEqual(entry.item, "Guardian Moss")
        self.assertEqual(entry.location, "Maishang Hills")
        self.assertIsInstance(entry.model_id, int)
        first = calendar_enums.NICHOLAS_CYCLE[0]
        self.assertEqual(cycles.get_nicholas_for_day(first["week"]).item, first["item"])

    def test_nicholas_wraps_without_mutating_the_table(self) -> None:
        cycle = calendar_enums.NICHOLAS_CYCLE
        original_id = id(cycle)
        original_count = len(cycle)
        base = date(2026, 12, 28)
        expected = cycles.get_nicholas_for_day(base)
        for weeks in (-140, 140, 700):
            with self.subTest(weeks=weeks):
                shifted = cycles.get_nicholas_for_day(
                    base + timedelta(weeks=weeks)
                )
                self.assertEqual(shifted.week, base + timedelta(weeks=weeks))
                self.assertEqual(shifted.item, expected.item)
                self.assertEqual(shifted.location, expected.location)
                self.assertEqual(shifted.model_id, expected.model_id)
        self.assertIs(calendar_enums.NICHOLAS_CYCLE, cycle)
        self.assertEqual(id(calendar_enums.NICHOLAS_CYCLE), original_id)
        self.assertEqual(len(calendar_enums.NICHOLAS_CYCLE), original_count)

    def test_loot_filter_reuses_shared_resolver_and_keeps_dict_shape(self) -> None:
        selected_day = date(2026, 12, 31)
        expected = cycles.get_nicholas_for_day(selected_day)
        legacy = nicholas_filter.entry_for_day(selected_day)
        self.assertEqual(legacy["item"], expected.item)
        self.assertEqual(legacy["model_id"], expected.model_id)
        self.assertEqual(legacy["week"], expected.week)
        selection = [nicholas_filter.NicholasSelection.on(selected_day)]
        self.assertEqual(
            nicholas_filter.resolve(selection, selected_day),
            {expected.model_id},
        )
        cache = nicholas_filter.NicholasCache()
        self.assertEqual(
            cache.model_ids(selection, selected_day),
            {expected.model_id},
        )

    def test_calendar_uses_shared_api_without_mutating_globals(self) -> None:
        source = (ROOT / "Widgets" / "Guild Wars" / "Calendar.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        functions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertNotIn("expand_cycle_if_needed", functions)
        self.assertNotIn("get_zaishen_quests_for_day", functions)
        self.assertIn("get_zaishen_day(day)", source)
        self.assertIn("get_nicholas_for_day(day)", source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                self.assertNotIn("NICHOLAS_CYCLE", node.names)


if __name__ == "__main__":
    unittest.main()
