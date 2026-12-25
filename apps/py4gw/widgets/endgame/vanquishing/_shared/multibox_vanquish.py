"""The parts every multibox vanquish shares: settings, notes, follower consumables, finishing the run.

A vanquish bot builds one `MultiboxVanquish`, then writes only its own route. See `apps/py4gw/widgets/endgame/vanquishing/ferndale`.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Generator
from typing import Any

import PyImGui

from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.consumables import CONSET
from py4gw.engine.game_data.consumables import PCONS
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

HOUSE_ZU_HELTZER = 77
CONSET_PROPERTIES = tuple(item.property_name for item in CONSET)
FOOD_PROPERTIES = tuple(item.property_name for item in PCONS if item.property_name != "war_supplies")


def vanquish_progress() -> tuple[int, int, int]:
    """Foes killed, foes remaining and total foes; all 0 outside a vanquishable area."""
    if not Routines.Checks.Map.MapValid() or not Routines.Checks.Map.IsExplorable() or not Map.IsVanquishable():
        return 0, 0, 0
    killed, remaining = Map.GetFoesKilled(), Map.GetFoesToKill()
    return killed, remaining, killed + remaining


class MultiboxVanquish:
    """One vanquish run by a multibox party. `area` names it on screen; `notes` are shown under Help.

    Give `faction` ("kurzick" or "luxon") for an area whose foes earn it: the party can then take the priest's
    blessing and donate afterwards.
    """

    def __init__(
        self,
        area: str,
        notes: tuple[str, ...],
        routine: Callable[[Botting], None],
        faction: str | None = None,
    ) -> None:
        self.area = area
        self.faction = faction
        self._first_step = ""
        self._return_step = ""
        self.notes = notes
        self.restart_after_run = True
        self.donate_after_run = True
        self.stop_when_complete = True
        self.bot = Botting(
            f"VQ {area}",
            upkeep_auto_inventory_management_active=True,
            upkeep_auto_loot_active=True,
            upkeep_honeycomb_active=True,
            **{f"upkeep_{item.property_name}_active": True for item in (*CONSET, *PCONS)},
        )
        self.bot.SetMainRoutine(routine)
        self.bot.UI.override_draw_config(self._draw_settings)
        self.bot.UI.override_draw_help(self._draw_notes)

    # region Steps of a run

    def prepare(self, outpost_map: int, **options: Any) -> None:
        """Recover from wipes, switch to multibox fighting, travel to the outpost and set hard mode."""
        self.bot.Events.OnPartyWipeRestartAt(lambda: self._return_step)
        self._first_step = self.bot.States.AddHeader(self.bot.bot_name)
        self.bot.Templates.Multibox_Aggressive()
        self.bot.Templates.Routines.PrepareForFarm(map_id_to_travel=outpost_map, **options)
        self.bot.Party.SetHardMode(True)

    def take_faction_blessing(self, priest: tuple[float, float]) -> None:
        def take() -> Generator[Any, Any, None]:
            from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT

            succeeded = yield from Routines.Yield.RunBehaviorTree(
                BT.TakeBlessing(pos=priest, faction=self.faction, multi_account=True, log=True)
            )
            if not succeeded:
                ConsoleLog(self.bot.bot_name, "Faction blessing failed.", Console.MessageType.Error)
                self.bot.helpers.Events.on_unmanaged_fail()

        self.bot.Interact.ys_pause_hero_ai()
        self.bot.States.AddCustomState(take, f"Take the {str(self.faction).title()} blessing")
        self.bot.Interact.ys_restore_hero_ai()

    def start_combat(self) -> None:
        """Add this just before the route."""
        self.bot.States.AddHeader("Start Combat")
        self.bot.UI.PrintMessageToConsole(self.bot.bot_name, f"Starting {self.area} kill route.")
        self.bot.Items.UseAllConsumables()
        self.bot.States.AddManagedCoroutine("FollowerConsumables", self._upkeep_follower_consumables)
        self.bot.States.AddManagedCoroutine("VanquishWatchdog", self._watch_progress)

    def finish(self, donate_at: int | None = None) -> None:
        """Go back to the outpost, donate the faction if there is one, and start again.

        `donate_at` is the town to donate in, if the party does not already return to it.
        """
        self._return_step = self.bot.States.AddHeader("Return to Outpost")
        self.bot.Multibox.ResignParty()
        self.bot.Wait.ForTime(3000)
        self.bot.Wait.UntilOnOutpost()
        self.bot.Wait.ForTime(3000)
        if self.faction and self.donate_after_run:
            self.bot.States.AddHeader("Donate Faction")
            if donate_at is not None:
                self.bot.Templates.Routines.PrepareForFarm(map_id_to_travel=donate_at)
            self.bot.Multibox.DonateFaction()
            self.bot.Wait.ForTime(25000)
        if self.restart_after_run:
            self.bot.States.JumpToStepName(self._first_step)

    # endregion

    def main(self, icon_path: str) -> None:
        if not Routines.Checks.Map.MapValid():
            return
        self.bot.Update()
        self.bot.UI.draw_window(icon_path=icon_path)

    def _upkeep_follower_consumables(self) -> Generator[Any, Any, None]:
        while True:
            if Routines.Checks.Map.MapValid() and Routines.Checks.Map.IsExplorable():
                sender = Player.GetAccountEmail()
                for item in (*CONSET, *PCONS):
                    if not self.bot.Properties.IsActive(item.property_name):
                        continue
                    message = (item.model_id, GLOBAL_CACHE.Skill.GetID(item.effect_name), 0, 0)
                    for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
                        if account.AccountEmail != sender:
                            GLOBAL_CACHE.ShMem.SendMessage(sender, account.AccountEmail, SharedCommandType.PCon, message)
                    yield from Routines.Yield.wait(250)
            yield from self.bot.Wait._coro_for_time(15000)

    def _watch_progress(self) -> Generator[Any, Any, None]:
        """Report the kill count, and head home as soon as the vanquish is complete."""
        last_remaining = None
        while True:
            yield from Routines.Yield.wait(1000, break_on_map_transition=True)
            killed, remaining, total = vanquish_progress()
            if not self.stop_when_complete or total == 0:
                continue
            if remaining != last_remaining:
                self.bot.UI.PrintMessageToConsole(
                    self.bot.bot_name, f"Vanquish progress: {killed}/{total} killed, {remaining} remaining."
                )
                last_remaining = remaining
            if Map.IsVanquishCompleted():
                self.bot.UI.PrintMessageToConsole(self.bot.bot_name, "Vanquish complete. Returning to outpost.")
                fsm = self.bot.config.FSM
                fsm.pause()
                yield
                fsm.jump_to_state_by_name(self._return_step)
                yield
                fsm.resume()
                yield
                return

    def _draw_settings(self) -> None:
        PyImGui.text(f"{self.area} Settings")
        PyImGui.separator()
        self.restart_after_run = PyImGui.checkbox("Restart after each run", self.restart_after_run)
        if self.faction:
            self.donate_after_run = PyImGui.checkbox("Donate faction after run", self.donate_after_run)
        self.stop_when_complete = PyImGui.checkbox("Stop when vanquish completes", self.stop_when_complete)
        PyImGui.separator()
        PyImGui.text("Automation")
        self.bot.UI.draw_property_checkbox("Auto loot", "auto_loot")
        self.bot.UI.draw_property_checkbox("Auto inventory management", "auto_inventory_management")
        self.bot.UI.draw_property_checkbox("Draw route overlay", "draw_path")
        PyImGui.separator()
        PyImGui.text("Consumables, for you and your followers")
        self.bot.UI.draw_property_checkbox("Conset", *CONSET_PROPERTIES)
        self.bot.UI.draw_property_checkbox("Food (PCons)", *FOOD_PROPERTIES)
        self.bot.UI.draw_property_checkbox("War Supplies", "war_supplies")
        self.bot.UI.draw_property_checkbox("Honeycomb (you only)", "honeycomb")

    def _draw_notes(self) -> None:
        killed, remaining, total = vanquish_progress()
        PyImGui.text(f"{self.area} Notes")
        PyImGui.separator()
        if total > 0:
            PyImGui.text(f"Vanquish progress: {killed}/{total} killed")
            PyImGui.progress_bar(killed / total, 260, 0, f"{killed / total * 100:.1f}%")
            PyImGui.text(f"Remaining foes: {remaining}")
        else:
            PyImGui.text("Vanquish progress is shown once the run is inside the area.")
        PyImGui.separator()
        for note in (*self.notes, "After a party wipe the bot returns to the outpost and starts again."):
            PyImGui.bullet_text(note)
