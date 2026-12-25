"""Quota shared by the mobstopper collecting and turn-in bots: how many to do, how many are done, and stopping."""

import PyImGui

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting

MOB_STOPPERS_PER_QUEST = 3


def get_user_settings(bot):
    if not hasattr(bot.config, "user_vars"):
        bot.config.user_vars = {}
    uv = bot.config.user_vars
    uv.setdefault("desired_mobstopper_quantity", 402)
    uv.setdefault("completed_mobstopper_cycles", 0)
    return uv


def normalize_target_quantity(desired: int, previous: int | None = None) -> int:
    if desired < 0:
        return 0

    remainder = desired % MOB_STOPPERS_PER_QUEST

    if remainder == 0:
        return desired

    if previous is None:
        return desired - remainder + (MOB_STOPPERS_PER_QUEST if remainder >= MOB_STOPPERS_PER_QUEST / 2 else 0)

    if desired > previous:
        return desired + (MOB_STOPPERS_PER_QUEST - remainder)
    else:
        return desired - remainder


def draw_settings_ui(bot: Botting):
    uv = get_user_settings(bot)
    PyImGui.text("Mobstopper Settings")

    old_desired = int(uv.get("desired_mobstopper_quantity", 9))
    desired = PyImGui.input_int("Desired Mobstoppers", old_desired)

    normalized = normalize_target_quantity(desired, old_desired)
    if normalized != old_desired:
        uv["desired_mobstopper_quantity"] = normalized

    PyImGui.text(f"Completed: {uv.get('completed_mobstopper_cycles', 0)}")
    if PyImGui.button("Reset Completed"):
        uv["completed_mobstopper_cycles"] = 0


def add_stop_step(bot: Botting):
    def _stop():
        uv = get_user_settings(bot)
        bot.States.AddHeader("Done")
        uv["completed_mobstopper_cycles"] = 0
        bot.Stop()
        yield

    bot.States.AddCustomState(_stop, "Stop")


