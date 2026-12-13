"""Editing one launch bar never touches another, although tile ids repeat across bars."""

import importlib
import sys
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "launch_bar_under_test"


def _load(name: str) -> Any:
    # A bare package object skips Py4GWCoreLib's __init__, which needs native modules.
    package = ModuleType(PACKAGE)
    package.__path__ = [str(ROOT / "Py4GWCoreLib/py4gwcorelib_src/launch_bar")]
    sys.modules[PACKAGE] = package
    with patch.dict(sys.modules, {"PyImGui": MagicMock()}):
        return importlib.import_module(f"{PACKAGE}.{name}")


manager_module = _load("manager")
model = _load("model")


class FakeTabs:
    """Dear ImGui's tab bar: a tab requested with SetSelected shows on the next frame."""

    SET_SELECTED = 2

    def __init__(self, gui: Any, shown: str) -> None:
        self.shown = shown
        self._next = shown
        gui.TabItemFlags.SetSelected = self.SET_SELECTED
        gui.TabItemFlags.NoFlag = 0
        gui.begin.return_value = True
        gui.begin_tab_bar.side_effect = self._begin_bar
        gui.begin_tab_item.side_effect = self._item
        gui.begin_tab_item_closable.side_effect = lambda *args: (self._item(*args), True)
        for control in ("button", "tab_item_button", "begin_popup", "begin_popup_modal", "collapsing_header"):
            getattr(gui, control).return_value = False

    def _begin_bar(self, _name: str) -> bool:
        self.shown = self._next
        return True

    def _item(self, label: str, _open: bool = True, flags: int = 0) -> bool:
        bar_id = label.split("##tab_")[1]
        if flags & self.SET_SELECTED:
            self._next = bar_id
        return bar_id == self.shown

    def click(self, bar_id: str) -> None:
        self._next = bar_id


class LaunchBarBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        bars = model.LaunchBarSet()
        self.system = bars.add(name="System")
        self.system.system = True
        self.system_tile = self.system.add_tile()
        self.manager = manager_module.LaunchBarManager(bars)
        self.manager.runtime = MagicMock()
        self.manager.functions = MagicMock()
        self.before = self.system.to_dict()

    def _new_bar_with_tile(self) -> tuple[Any, Any]:
        bar = self.manager.add_bar()
        tile = bar.add_tile()
        self.assertEqual(tile.id, self.system_tile.id, "the two bars must share a tile id for this test")
        return bar, tile

    def test_widget_goes_to_the_bar_being_edited(self) -> None:
        _bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(tile.id, "widget")
        self.manager.assign_widget("HeroAI.py")

        self.assertEqual(tile.widget_id, "HeroAI.py")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_function_goes_to_the_bar_being_edited(self) -> None:
        _bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(tile.id, "function")
        self.manager.assign_function("toggle_map")

        self.assertEqual(tile.function_id, "toggle_map")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_open_picker_keeps_its_bar_when_another_is_selected(self) -> None:
        _bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(tile.id, "widget")
        self.manager.selected_id = self.system.id
        self.manager.assign_widget("HeroAI.py")

        self.assertEqual(tile.widget_id, "HeroAI.py")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_deleted_bar_receives_nothing(self) -> None:
        bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(tile.id, "widget")
        self.manager._remove_bar(bar.id)
        self.manager.assign_widget("HeroAI.py")

        self.assertEqual(self.system.to_dict(), self.before)

    def test_new_bar_stays_selected_in_the_editor(self) -> None:
        with patch.object(manager_module, "PyImGui", MagicMock()) as gui:
            tabs = FakeTabs(gui, self.system.id)
            self.manager._draw_settings()
            bar = self.manager.add_bar()
            for frame in range(3):
                self.manager._draw_settings()
                self.assertEqual(self.manager.selected_id, bar.id, f"frame {frame}")
            self.assertEqual(tabs.shown, bar.id)

            tabs.click(self.system.id)
            self.manager._draw_settings()
            self.assertEqual(self.manager.selected_id, self.system.id)



class WindowButtonTests(unittest.TestCase):
    """A BottingTree bot placed on a launch bar by hand gets a show/hide tile, like one added from the Widget Manager."""

    BOT = "Bots/MyBot.py"

    def setUp(self) -> None:
        bars = model.LaunchBarSet()
        self.manual = bars.add(name="Mine")
        self.preset = bars.add(name="Active", source="active")
        self.manager = manager_module.LaunchBarManager(bars)
        self.runtime = MagicMock()
        self.runtime.revision.return_value = 1
        self.manager.runtime = self.runtime

    def _place(self, bar: Any, widget_id: str) -> Any:
        tile = bar.add_tile()
        tile.widget_id = widget_id
        return tile

    def _widgets(self, *needing: str) -> None:
        self.runtime.list_widgets.return_value = [
            MagicMock(id=widget_id, needs_window_button=True) for widget_id in needing
        ]

    def test_manual_tile_of_a_bot_becomes_a_show_hide_tile(self) -> None:
        bot_tile = self._place(self.manual, self.BOT)
        other_tile = self._place(self.manual, "Other.py")
        self._widgets(self.BOT)

        self.manager._sync_window_buttons()

        self.assertTrue(bot_tile.toggles_window)
        self.assertFalse(other_tile.toggles_window)
        self.runtime.set_window_buttons.assert_called_with({self.BOT})

    def test_preset_bar_tiles_are_left_alone(self) -> None:
        tile = self._place(self.preset, self.BOT)
        self._widgets(self.BOT)

        self.manager._sync_window_buttons()

        self.assertFalse(tile.toggles_window)
        self.runtime.set_window_buttons.assert_called_with(set())

    def test_conversion_does_not_rerun_on_the_next_frame(self) -> None:
        self._place(self.manual, self.BOT)
        self._widgets(self.BOT)
        self.manager._sync_window_buttons()
        self.runtime.set_window_buttons.reset_mock()

        self.manager._sync_window_buttons()

        self.runtime.set_window_buttons.assert_not_called()


if __name__ == "__main__":
    unittest.main()
