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


# Registered again because `_load` drops it: with a copy of its own, the manager would miss the changes made here.
model = _load("model")
sys.modules[f"{PACKAGE}.model"] = model
manager_module = _load("manager")
widget_runtime = _load("widget_runtime")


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
        bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(bar.id, tile.id, "widget")
        self.manager.assign_widget("HeroAI.py")

        self.assertEqual(tile.widget_id, "HeroAI.py")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_function_goes_to_the_bar_being_edited(self) -> None:
        bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(bar.id, tile.id, "function")
        self.manager.assign_function("toggle_map")

        self.assertEqual(tile.function_id, "toggle_map")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_open_picker_keeps_its_bar_when_another_is_selected(self) -> None:
        bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(bar.id, tile.id, "widget")
        self.manager.selected_id = self.system.id
        self.manager.assign_widget("HeroAI.py")

        self.assertEqual(tile.widget_id, "HeroAI.py")
        self.assertEqual(self.system.to_dict(), self.before)

    def test_picker_opened_for_one_bar_is_not_drawn_for_another(self) -> None:
        bar, tile = self._new_bar_with_tile()
        # The frame after a bar is selected from outside the tabs still draws the old one.
        self.manager.selected_id = self.system.id
        self.manager.start_assign(bar.id, tile.id, "widget")

        with patch.object(manager_module, "PyImGui", MagicMock()) as gui:
            gui.button.return_value = False
            self.manager._draw_tile_binding(self.system.id, self.system_tile)
            gui.input_text.assert_not_called()
            self.manager._draw_tile_binding(bar.id, tile)
            gui.input_text.assert_called_once()

    def test_deleted_bar_receives_nothing(self) -> None:
        bar, tile = self._new_bar_with_tile()
        self.manager.start_assign(bar.id, tile.id, "widget")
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
    """New tiles of a BottingTree bot hide its window by default; existing tiles stay as the user set them up."""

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

    def _bots(self, *widget_ids: str) -> None:
        self.runtime.list_widgets.return_value = [
            MagicMock(id=widget_id, needs_window_button=True) for widget_id in widget_ids
        ]
        self.runtime.revision.return_value += 1

    def _assign(self, widget_id: str) -> Any:
        tile = self.manual.add_tile()
        self.manager.start_assign(self.manual.id, tile.id, "widget")
        self.manager.assign_widget(widget_id)
        return tile

    def test_new_tile_of_a_bot_hides_its_window_once_the_bot_has_drawn(self) -> None:
        bot_tile = self._assign(self.BOT)
        other_tile = self._assign("Other.py")
        self.manager._sync_window_buttons()
        self.assertFalse(bot_tile.toggles_window)

        self._bots(self.BOT)
        self.manager._sync_window_buttons()

        self.assertTrue(bot_tile.toggles_window)
        self.assertFalse(other_tile.toggles_window)
        self.runtime.set_window_buttons.assert_called_with({self.BOT})

    def test_new_tile_waits_for_the_bot_across_a_restart(self) -> None:
        tile = self._assign(self.BOT)
        self.assertTrue(model.Tile.from_dict(tile.to_dict()).click_undecided)

    def test_tile_saved_before_this_option_is_not_undecided(self) -> None:
        saved = self._place(self.manual, self.BOT).to_dict()
        del saved["click_undecided"], saved["toggles_window"]
        self.assertFalse(model.Tile.from_dict(saved).click_undecided)

    def test_existing_tiles_keep_starting_and_stopping(self) -> None:
        self._place(self.manual, self.BOT)
        self._bots(self.BOT)
        before = self.manual.to_dict()

        self.manager._sync_window_buttons()

        self.assertEqual(self.manual.to_dict(), before)
        self.runtime.set_window_buttons.assert_called_with(set())

    def test_show_hide_tile_can_be_switched_back(self) -> None:
        tile = self._assign(self.BOT)
        self._bots(self.BOT)
        self.manager._sync_window_buttons()
        self.runtime.set_window_buttons.assert_called_with({self.BOT})

        tile.toggles_window = False
        self.manager._sync_window_buttons()

        self.assertFalse(tile.toggles_window)
        self.runtime.set_window_buttons.assert_called_with(set())

    def test_preset_bar_tiles_are_left_alone(self) -> None:
        tile = self._place(self.preset, self.BOT)
        self._bots(self.BOT)

        self.manager._sync_window_buttons()

        self.assertFalse(tile.toggles_window)
        self.runtime.set_window_buttons.assert_called_with(set())

    def test_sync_does_not_rerun_on_the_next_frame(self) -> None:
        self._place(self.manual, self.BOT)
        self.manager._sync_window_buttons()
        self.runtime.set_window_buttons.reset_mock()

        self.manager._sync_window_buttons()

        self.runtime.set_window_buttons.assert_not_called()


class FakeWidget:
    """The parts of WidgetManager.Widget the launch bar runtime touches."""

    def __init__(self, enabled: bool, hidden: bool = False) -> None:
        self.enabled = enabled
        self.windows_hidden = hidden
        self.has_window_button = False
        self.plain_name = "plain"

    def set_windows_hidden(self, hidden: bool) -> None:
        self.windows_hidden = hidden


class WindowHidingTests(unittest.TestCase):
    """WidgetRuntime with fake widgets: WidgetManager needs native modules and cannot be imported offline."""

    def setUp(self) -> None:
        self.handler = MagicMock()
        self.handler.widgets = {}
        self.handler.get_widget_info.side_effect = lambda widget_id: self.handler.widgets.get(widget_id)
        patcher = patch.object(widget_runtime, "_handler", return_value=self.handler)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.runtime = widget_runtime.WidgetRuntime()

    def test_hidden_widget_without_a_tile_is_shown(self) -> None:
        orphan = FakeWidget(enabled=True, hidden=True)
        tiled = FakeWidget(enabled=True, hidden=True)
        self.handler.widgets = {"Orphan.py": orphan, "Tiled.py": tiled}

        self.runtime.set_window_buttons({"Tiled.py"})

        self.assertFalse(orphan.windows_hidden, "no tile could bring its windows back")
        self.assertFalse(orphan.has_window_button)
        self.assertTrue(tiled.windows_hidden)
        self.assertTrue(tiled.has_window_button)

    def test_toggle_window_starts_a_stopped_widget(self) -> None:
        stopped = FakeWidget(enabled=False)
        self.handler.widgets = {"Bot.py": stopped}

        self.runtime.toggle_window("Bot.py")

        self.handler.enable_widget.assert_called_once_with("plain")
        self.assertFalse(stopped.windows_hidden)

    def test_toggle_window_hides_then_shows_a_running_widget(self) -> None:
        running = FakeWidget(enabled=True)
        self.handler.widgets = {"Bot.py": running}

        self.runtime.toggle_window("Bot.py")
        self.assertTrue(running.windows_hidden)
        self.runtime.toggle_window("Bot.py")
        self.assertFalse(running.windows_hidden)

        self.handler.enable_widget.assert_not_called()
        self.handler._request_disable_widget.assert_not_called()


if __name__ == "__main__":
    unittest.main()
