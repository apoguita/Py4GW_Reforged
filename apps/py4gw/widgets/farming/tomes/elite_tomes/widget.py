from typing import Any

import PyImGui

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.farming._shared.multibox_farm import Leg
from py4gw.widgets.farming._shared.multibox_farm import MultiboxFarm
from py4gw.widgets.farming.tomes.elite_tomes.tome_targets import ELITE_TOME_TARGETS

BOT_NAME = "Elite Tome Farmer by XLeek"

# =========================
# BOT SETTINGS & COUNTERS
# =========================

class BotSettings:
    TOTAL_RUNS: int = 0
    FAILED_RUNS: int = 0
    TOMES_DROPPED: int = 0
    _tome_count_before: int = 0  # snapshot before the run

def _success_rate():
    if BotSettings.TOTAL_RUNS == 0:
        return "0.00%"
    successful = BotSettings.TOTAL_RUNS - BotSettings.FAILED_RUNS
    return f"{successful / BotSettings.TOTAL_RUNS * 100:.2f}%"

def _increment_run(result: str):
    BotSettings.TOTAL_RUNS += 1
    if result == "fail":
        BotSettings.FAILED_RUNS += 1

def _snapshot_tome_count(model_id: int):
    """Takes a snapshot of the tome count in inventory before the run."""
    BotSettings._tome_count_before = GLOBAL_CACHE.Inventory.GetModelCount(model_id)

def _update_tome_count(model_id: int):
    """Calculates the delta and updates the dropped tomes counter."""
    count_after = GLOBAL_CACHE.Inventory.GetModelCount(model_id)
    delta = count_after - BotSettings._tome_count_before
    if delta > 0:
        BotSettings.TOMES_DROPPED += delta

# =========================
# UI STATE
# =========================

CLASS_LIST = list(ELITE_TOME_TARGETS.keys())
_selected_index = [0]
_farm_configured = [False]
_current_target: list[Any] = [None]
_chosen_class = [""]


def draw_class_selector():
    PyImGui.set_next_window_size(400, 230)
    if PyImGui.begin("Elite Tome Farmer - Configuration"):

        title_color = Color(255, 200, 100, 255)
        ImGui.push_font("Regular", 18)
        PyImGui.text_colored("Choose the class of the tome to farm", title_color.to_tuple_normalized())
        ImGui.pop_font()
        PyImGui.spacing()
        PyImGui.separator()
        PyImGui.spacing()

        new_index = PyImGui.combo("Target Class", _selected_index[0], CLASS_LIST)
        if new_index != _selected_index[0]:
            _selected_index[0] = new_index

        chosen_class = CLASS_LIST[_selected_index[0]]
        target = ELITE_TOME_TARGETS[chosen_class]

        PyImGui.spacing()

        if target["boss_name"] and target["boss_name"] != "TODO":
            PyImGui.text(f"Boss: {target['boss_name']}")
        else:
            PyImGui.text_colored(
                "Boss: Not configured",
                Color(255, 80, 80, 255).to_tuple_normalized()
            )

        if target.get("notes"):
            PyImGui.text(f"Notes: {target['notes']}")

        PyImGui.spacing()
        PyImGui.separator()
        PyImGui.spacing()

        ready = (
            target["outpost_map_id"] is not None
            and target["farm_map_id"] is not None
            and len(target["killing_path"]) > 0
        )

        if not ready:
            PyImGui.begin_disabled(True)
            PyImGui.button("Start Farming", 180, 30)
            PyImGui.end_disabled()
            PyImGui.text_colored(
                "This class is not configured yet.",
                Color(255, 150, 50, 255).to_tuple_normalized()
            )
        else:
            if PyImGui.button("Start Farming", 180, 30):
                _current_target[0] = target
                _set_target(target)
                _chosen_class[0] = chosen_class
                _farm_configured[0] = True
                ConsoleLog(BOT_NAME, f"Starting farm - Elite Tome: {chosen_class}")

    PyImGui.end()


# =========================
# THE FARM
# =========================

def _before_run():
    _snapshot_tome_count(_current_target[0]["tome_model_id"])
    yield


def _after_run():
    _update_tome_count(_current_target[0]["tome_model_id"])
    _increment_run("success")
    yield


# The outpost and the route are filled in when the user picks a class.
farm = MultiboxFarm(
    BOT_NAME,
    outpost=0,
    legs=[],
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Ssaresh's Kris Daggers.png",
    hard_mode=True,
    manage_inventory=False,
    loot_ms=8000,
    before_run=_before_run,
    after_run=_after_run,
    on_wipe=lambda: _increment_run("fail"),
)
bot = farm.bot


def _set_target(target: dict[str, Any]) -> None:
    farm.outpost = target["outpost_map_id"]
    farm.legs = [Leg(exit=[target["exit_coords"]], map_id=target["farm_map_id"], path=target["killing_path"])]
    bot.RebuildRoutine()


# =========================
# DRAW STATS
# =========================

def _draw_stats():
    successful = BotSettings.TOTAL_RUNS - BotSettings.FAILED_RUNS

    ImGui.push_font("Regular", 18)
    PyImGui.text("Statistics")
    ImGui.pop_font()
    PyImGui.spacing()

    if _chosen_class[0]:
        PyImGui.LabelTextV("Class", "%s", [_chosen_class[0]])

    PyImGui.spacing()

    if PyImGui.collapsing_header("Runs"):
        PyImGui.LabelTextV("Total", "%s", [str(BotSettings.TOTAL_RUNS)])

        PyImGui.push_style_color(PyImGui.ImGuiCol.Text, (0.0, 1.0, 0.0, 1.0))
        PyImGui.LabelTextV("Successful", "%s", [f"{successful} ({_success_rate()})"])
        PyImGui.pop_style_color(1)

        PyImGui.push_style_color(PyImGui.ImGuiCol.Text, (1.0, 0.0, 0.0, 1.0))
        PyImGui.LabelTextV("Failed", "%s", [str(BotSettings.FAILED_RUNS)])
        PyImGui.pop_style_color(1)

    if PyImGui.collapsing_header("Dropped Tomes"):
        PyImGui.push_style_color(PyImGui.ImGuiCol.Text, (1.0, 0.84, 0.0, 1.0))
        PyImGui.LabelTextV("Elite Tomes", "%s", [str(BotSettings.TOMES_DROPPED)])
        PyImGui.pop_style_color(1)

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    if PyImGui.button("Change Class", 180, 30):
        _farm_configured[0] = False
        _current_target[0] = None
        _chosen_class[0] = ""
        bot.Stop()
        ConsoleLog(BOT_NAME, "Class change requested - returning to selector")

bot.UI.override_draw_config(lambda: _draw_stats())


# =========================
# MAIN LOOP
# =========================

def main():
    if not _farm_configured[0]:
        draw_class_selector()
        return

    farm.main()


if __name__ == "__main__":
    main()
