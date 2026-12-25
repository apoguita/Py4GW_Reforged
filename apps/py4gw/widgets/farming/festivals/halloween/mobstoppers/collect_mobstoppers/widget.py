from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.game.Quest import Quest
from py4gw.widgets.farming.festivals.halloween._shared.mobstopper_quota import MOB_STOPPERS_PER_QUEST
from py4gw.widgets.farming.festivals.halloween._shared.mobstopper_quota import add_stop_step
from py4gw.widgets.farming.festivals.halloween._shared.mobstopper_quota import draw_settings_ui
from py4gw.widgets.farming.festivals.halloween._shared.mobstopper_quota import get_user_settings

bot = Botting("Mobstopper Collector")

STEWARD_ID = 147
STEWARD_POSITION = (5332.0, 9048.0)
DIALOG_QUEST_SELECT = 0x846303
DIALOG_QUEST_ACCEPT = 0x846301
QUEST_ID = 1123
MAX_ITERATIONS = 5000


# ---------- Utility & Settings Helpers ----------
# ---------- Settings & UI ----------
bot.UI.override_draw_config(lambda: draw_settings_ui(bot))


# ---------- FSM Helper Steps ----------
# ---------- Actions ----------
def TravelToLionsArch(bot: Botting) -> None:
    bot.States.AddHeader("Travel to Lion's Arch")
    bot.Map.Travel(target_map_id=808)
    bot.States.AddHeader("Moving to Steward")
    bot.Move.XY(*STEWARD_POSITION, "Move to Steward")

def TakeQuest(bot: Botting) -> None:
    bot.Dialogs.WithModel(STEWARD_ID, DIALOG_QUEST_SELECT, "Talk to Steward")
    bot.Dialogs.WithModel(STEWARD_ID, DIALOG_QUEST_ACCEPT, "Accept Quest")
    bot.Wait.ForTime(50)


def AbandonQuest(bot: Botting) -> None:
    def _abandon_gen():
        Quest.AbandonQuest(QUEST_ID)
        Quest.RequestQuestInfo(QUEST_ID, False)
        bot.Wait.ForTime(50)
        yield

    bot.States.AddCustomState(_abandon_gen, "Abandon Quest")


# ---------- Main Bot Routine ----------
def create_bot_routine(bot: Botting) -> None:
    bot.States.AddHeader("Mobstopper Collection Started")
    TravelToLionsArch(bot)

    def _loop():
        uv = get_user_settings(bot)
        desired = int(uv.get("desired_mobstopper_quantity", 402))
        done = int(uv.get("completed_mobstopper_cycles", 0))
        bot.States.AddHeader(f"{done}/{desired} collected.")

        if done >= desired:
            add_stop_step(bot)
            yield
            return

        TakeQuest(bot)
        AbandonQuest(bot)

        uv["completed_mobstopper_cycles"] = done + MOB_STOPPERS_PER_QUEST

        fsm = bot.config.FSM
        fsm.jump_to_state_by_name("_loop")
        fsm.resume()
        yield

    bot.States.AddCustomState(_loop, "_loop")


bot.SetMainRoutine(create_bot_routine)


# ---------- Entry Point ----------

def main():
    bot.Update()
    bot.UI.draw_window(icon_path=None)


if __name__ == "__main__":
    main()
