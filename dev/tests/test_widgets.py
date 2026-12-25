"""Widget loading, run through the real WidgetManager with the game modules faked.

    python -m unittest discover -s dev/tests
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
MANAGER = ROOT / "apps/py4gw/engine/systems/widget_loader/widget_manager.py"
FAKED = [
    "PySystem", "PyPing", "PyGameThread", "PyDXOverlay", "PyAgentEvents", "PyImGui", "PyCallback",
    *(f"py4gw.{name}" for name in (
        "engine.basics.ui.HotkeyManager", "engine.basics.ui.imgui.Style", "engine.basics.ui.imgui.types", "engine.basics.ui.imgui.IconsFontAwesome5", "engine.basics.ui.imgui.wrapper", "engine.basics.ui.widget_tooltip", "engine.systems.global_cache",
        "engine.basics.io_enums", "engine.systems.accounts.multiboxing_enums", "engine.game.Player", "engine.basics.Color",
        "engine.basics.Profiling",
    )),
]


def load_file(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


manifests = load_file("widget_manifest_under_test", ROOT / "apps/py4gw/engine/systems/widget_loader/widget_manifest.py")


class FakeSettings:
    """One in-memory document, shared like the real per-account settings."""

    data: dict[str, dict[str, Any]] = {}

    def __init__(self, *_: object) -> None:
        pass

    def is_ready(self) -> bool:
        return True

    def has(self, section: str, key: str) -> bool:
        return key in self.data.get(section, {})

    def get_bool(self, section: str, key: str, default: bool = False) -> bool:
        return self.data.get(section, {}).get(key, default)

    get_str = get_bool

    def set(self, section: str, key: str, value: Any) -> None:
        self.data.setdefault(section, {})[key] = value

    def clone_section(self, source: str, target: str) -> None:
        self.data.setdefault(target, {}).update(self.data.get(source, {}))


def load_manager(case: unittest.TestCase, project: Path, source: Path = MANAGER) -> tuple[Any, Any]:
    """The WidgetManager module and the fake PySystem it logs to. The fakes last until the test ends."""
    fakes: dict[str, Any] = {name: MagicMock() for name in FAKED}
    fakes["PySystem"].Console.get_projects_path.return_value = str(project)
    fakes["py4gw.engine.basics.storage.Settings"] = MagicMock(Settings=FakeSettings)
    fakes["py4gw.engine.systems.widget_loader.widget_manifest"] = manifests
    for package in (
        "", ".engine", ".engine.basics", ".engine.game_data", ".engine.basics.storage", ".engine.basics.ui",
        ".engine.basics.ui.imgui", ".engine.game", ".engine.systems", ".engine.systems.widget_loader",
    ):
        module = ModuleType(f"py4gw{package}")
        module.__path__ = []
        fakes[f"py4gw{package}"] = module
    modules = patch.dict(sys.modules, fakes)
    modules.start()
    case.addCleanup(modules.stop)
    return load_file("widget_manager_under_test", source), fakes["PySystem"]


class WidgetCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        (self.project / "Widgets").mkdir()
        FakeSettings.data = {}

    def widget(self, path: str) -> None:
        file = self.project / "Widgets" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        (file.parent / ".widget").touch()
        file.write_text("def main():\n    pass\n", encoding="utf-8")

    def built_in(self, folder: str, code: str = "def main():\n    pass\n", **manifest: Any) -> None:
        path = self.project / "apps/py4gw/widgets" / folder
        path.mkdir(parents=True, exist_ok=True)
        data = {
            "id": path.name,
            "name": path.name.title(),
            "category": "Bots",
            "authors": ["Ann"],
            "description": "Farms things.",
            **manifest,
        }
        (path / "widget.json").write_text(json.dumps(data), encoding="utf-8")
        (path / "widget.py").write_text(code, encoding="utf-8")

    def discover(self) -> Any:
        manager, self.system = load_manager(self, self.project)
        self.handler = manager.get_widget_handler()
        self.handler.discover()
        self.handler._apply_ini_configuration()
        return self.handler

    def logged(self) -> str:
        return " ".join(str(call.args[1]) for call in self.system.Console.Log.call_args_list)


class LoaderTests(WidgetCase):
    def test_only_widget_py_is_loaded_and_the_manifest_names_it(self) -> None:
        self.widget("System/Messaging.py")
        self.built_in("missions")
        (self.project / "apps/py4gw/widgets/missions/helper.py").write_text("raise SystemExit", encoding="utf-8")
        self.built_in("_template", id="my_widget")
        handler = self.discover()
        self.assertEqual(len(handler.widgets), 2)
        widget = handler.widgets["missions"]
        self.assertEqual(
            (widget.name, widget.category, widget.plain_name, widget.widget_path, widget.enabled),
            ("Missions", "Bots", "missions", "missions", False),
        )

    def test_the_manifest_describes_the_widget(self) -> None:
        self.built_in("one", tags=["farm"], aliases=["uno"], optional=False, details={"Notes": ["Slow."]})
        self.built_in("two", code="def main():\n    pass\n\ndef tooltip():\n    pass\n")
        handler = self.discover()
        one, two = handler.widgets["one"], handler.widgets["two"]
        self.assertIn("farm", one.tags)
        self.assertEqual(one.aliases, ["uno"])
        self.assertFalse(one.optional)
        self.assertTrue(two.optional)
        one.tooltip()
        draw = sys.modules["py4gw.engine.basics.ui.widget_tooltip"].draw_widget_tooltip
        draw.assert_called_once_with("One", "Farms things.", {"Notes": ("Slow.",)})
        two.tooltip()
        draw.assert_called_once()

    def test_enabling_is_saved_and_found_by_id(self) -> None:
        self.built_in("missions")
        handler = self.discover()
        handler.enable_widget("missions")
        self.assertTrue(handler.is_widget_enabled("missions"))
        self.assertTrue(FakeSettings.data["Widget:missions"]["enabled"])
        self.assertTrue(self.discover().widgets["missions"].enabled)

    def test_a_broken_widget_does_not_stop_the_others(self) -> None:
        self.built_in("a", id="Bad Id")
        self.built_in("b", id="same")
        self.built_in("c", id="same")
        self.built_in("d")
        self.assertEqual(sorted(self.discover().widgets), ["d", "same"])
        self.assertIn("'Bad Id' must be snake_case", self.logged())
        self.assertIn("'same' is already used", self.logged())

    def test_a_widget_may_hold_another(self) -> None:
        self.built_in("missions")
        self.built_in("missions/nightfall/tihark")
        self.assertEqual(set(self.discover().widgets), {"missions", "tihark"})

    def test_no_widgets_folder(self) -> None:
        self.widget("System/Messaging.py")
        self.assertEqual(len(self.discover().widgets), 1)

    def test_a_missing_script_is_logged(self) -> None:
        manager, system = load_manager(self, self.project)
        self.assertFalse(manager.Widget(folder_script_name="Gone.py", script_path="Gone.py").enabled)
        self.assertIn("Widget script not found: Gone.py", system.Console.Log.call_args.args[1])


class ReplacedWidgetTests(WidgetCase):
    OLD = "Automation/Bots/Old Bot.py"

    def setUp(self) -> None:
        super().setUp()
        self.old_id = manifests.saved_id(self.OLD)
        FakeSettings.data = {
            f"Widget:{self.old_id}": {"enabled": True, "windows_hidden": True},
            "Favorites": {"favorites": f"Other.py,{self.old_id}"},
        }
        self.built_in("new_bot", replaces=[self.OLD])

    def test_saved_state_follows_the_widget(self) -> None:
        widget = self.discover().widgets["new_bot"]
        self.assertTrue(widget.enabled)
        self.assertTrue(widget.windows_hidden)
        self.assertEqual(FakeSettings.data["Favorites"]["favorites"], "Other.py,new_bot")

    def test_old_names_find_the_widget(self) -> None:
        handler = self.discover()
        for name in (self.old_id, self.OLD, "Old Bot"):
            self.assertIs(handler.get_widget_info(name), handler.widgets["new_bot"], name)
        self.assertTrue(handler.is_widget_enabled("Old Bot"))
        self.assertIsNone(handler.get_widget_info("Unknown"))
        self.assertEqual(handler.widgets["new_bot"].plain_name, "Old Bot")

    def test_heroai_options_follow_every_name(self) -> None:
        self.built_in("assistants/heroai", replaces=["Automation/HeroAI.py"])
        handler = self.discover()
        handler._force_heroai_player_options = force = MagicMock()
        for name in ("HeroAI", "heroai", "Automation/HeroAI.py"):
            handler.enable_widget(name)
            force.assert_called_once_with(True)
            force.reset_mock()
        handler.enable_widget("new_bot")
        force.assert_not_called()

    def test_system_widgets_are_always_on(self) -> None:
        self.built_in("tools/messaging", category="System")
        self.assertTrue(self.discover().widgets["messaging"].enabled)

    def test_the_widgets_folder_may_be_missing(self) -> None:
        (self.project / "Widgets").rmdir()
        self.assertEqual(list(self.discover().widgets), ["new_bot"])

    def test_nothing_moves_while_the_old_widget_exists(self) -> None:
        self.widget(self.OLD)
        handler = self.discover()
        self.assertTrue(handler.widgets[self.old_id].enabled)
        self.assertFalse(handler.widgets["new_bot"].enabled)
        self.assertIs(handler.get_widget_info("Old Bot"), handler.widgets[self.old_id])
        self.assertEqual(FakeSettings.data["Favorites"]["favorites"], f"Other.py,{self.old_id}")

    def test_a_later_choice_is_not_overwritten(self) -> None:
        self.discover().disable_widget("new_bot")
        self.assertFalse(self.discover().widgets["new_bot"].enabled)


class ManifestTests(WidgetCase):
    def test_mistakes_are_explained(self) -> None:
        for change, message in (
            ({"authors": []}, "must name someone"),
            ({"author": "Ann"}, "unknown ['author']"),
            ({"name": 3}, "'name' must be text"),
            ({"details": ["No heading"]}, "'details' must map headings"),
            ({"optional": "no"}, "'optional' must be true or false"),
            ({"icon": "gone.png"}, "icon not found"),
            ({"replaces": "Old.py"}, "'replaces' must be a list"),
            ({"id": "x" * 61}, "60 characters"),
        ):
            with self.subTest(change=change):
                self.built_in("one", **{"id": "one", **change})
                with self.assertRaisesRegex(manifests.WidgetError, message.replace("[", r"\[")):
                    manifests.load_manifest(str(self.project / "apps/py4gw/widgets/one"))

    def test_every_widget_in_the_repository_is_valid(self) -> None:
        folders = [*manifests.find_widgets(str(ROOT / "apps/py4gw/widgets")), str(ROOT / "apps/py4gw/widgets/_template")]
        found = [manifests.load_manifest(folder) for folder in folders]
        self.assertEqual(len({manifest.id for manifest in found}), len(found), "two widgets share an id")


if __name__ == "__main__":
    unittest.main()
