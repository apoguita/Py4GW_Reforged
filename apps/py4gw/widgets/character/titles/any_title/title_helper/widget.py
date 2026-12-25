import traceback

import PyImGui

from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.basics.Timer import Timer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.systems.hero_ai.cache_data import CacheData
from py4gw.widgets.character.titles.any_title.title_helper import ItemSelector
from py4gw.widgets.character.titles.any_title.title_helper.titlehelper_main import TitleHelper
from py4gw.widgets.character.titles.any_title.title_helper.titlehelper_main import draw_title_helper_window

# === Paths and Constants ===

MODULE_NAME = "TitleHelper - By aC"
COLLAPSED = "collapsed"
X_POS = "x"
Y_POS = "y"

# === Persistent Window State ===
ini_window = Settings("Widgets/Config/titlehelper.ini", "global")
save_window_timer = Timer()
save_window_timer.Start()
first_run = True
window_x = ini_window.get_int(MODULE_NAME, X_POS, 100)
window_y = ini_window.get_int(MODULE_NAME, Y_POS, 100)
window_collapsed = ini_window.get_bool(MODULE_NAME, COLLAPSED, False)

# === TitleHelper State ===
title_helper = TitleHelper()
title_helper_runner = title_helper.run()
cached_data = CacheData()


def draw_widget(cached_data):
    global first_run, window_x, window_y, window_collapsed

    # Window geometry delegated to ImGui native persistence

    is_window_opened = PyImGui.begin(MODULE_NAME, PyImGui.WindowFlags.AlwaysAutoResize)

    if is_window_opened:
        draw_title_helper_window(title_helper)

    PyImGui.end()

    # Window geometry delegated to ImGui native persistence


def main():
    global cached_data
    try:
        if not Routines.Checks.Map.MapValid():
            return

        cached_data.Update()
        if Routines.Checks.Map.IsMapReady() and Routines.Checks.Party.IsPartyLoaded():
            draw_widget(cached_data)

        if ItemSelector.show_item_selector:
            ItemSelector.draw_item_selector_window()

        try:
            next(title_helper_runner)
        except StopIteration:
            pass

    except Exception as e:
        PySystem.Console.Log(MODULE_NAME, f"Unexpected error: {str(e)}", PySystem.Console.MessageType.Error)
        PySystem.Console.Log(MODULE_NAME, traceback.format_exc(), PySystem.Console.MessageType.Error)


if __name__ == "__main__":
    main()
