"""A farm for all the user's accounts: walk one route, kill what is on it, resign and start again.

    farm = MultiboxFarm(
        "Exuro Farm",
        outpost=495,
        legs=[Leg(exit=[(-16382, -13370)], map_id=472, path=[(-8097, -13973), (-7129, -15616)])],
        icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Exuro's Will.png",
    )
    main = farm.main

See `apps/py4gw/widgets/farming/weapons/exuros_will`, and `briahns_guidance` for a farm that waits for a boss to die.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import PySystem

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range

Point = tuple[float, float]
Step = Callable[[], Generator[Any, Any, None]]


@dataclass(frozen=True)
class Leg:
    """One area of the route."""

    exit: Sequence[Point]  # The way out of the outpost or the previous area; the last point is in the portal.
    map_id: int
    path: Sequence[Point]
    blessing: Point | None = None  # An NPC to take a blessing or bounty from first.
    blessing_dialog: int = 0x84
    on_arrival: Step | None = None  # For example use a summoning stone.


class MultiboxFarm:
    """``name`` is also the name of the bot's settings, so never change it for an existing bot."""

    def __init__(
        self,
        name: str,
        *,
        outpost: int,
        legs: Sequence[Leg],
        icon: str,
        hard_mode: bool | None = False,
        manage_inventory: bool = True,
        loot_ms: int = 0,
        way_back: Point | None = None,
        boss_model_id: int = 0,
        boss_wait_s: int = 0,
        before_run: Step | None = None,
        after_run: Step | None = None,
        on_wipe: Callable[[], None] | None = None,
    ) -> None:
        """``hard_mode``: None keeps what the leader has chosen.
        ``loot_ms``: how long to wait for loot after the last fight.

        ``way_back`` is the portal back from the first area. With it, the party first walks out and in once, so that
        resigning brings it back next to the exit.
        ``boss_wait_s``: how long to wait at the end of the route for ``boss_model_id`` to die, if it is not dead yet.
        ``before_run`` and ``after_run`` run in the outpost, and ``on_wipe`` as soon as the party is dead.
        """
        self.outpost = outpost
        self.legs = legs
        self.hard_mode = hard_mode
        self.manage_inventory = manage_inventory
        self.loot_ms = loot_ms
        self.way_back = way_back
        self.boss_model_id = boss_model_id
        self.boss_wait_s = boss_wait_s
        self.before_run = before_run
        self.after_run = after_run
        self.on_wipe = on_wipe
        self._icon = icon
        self._start = ""
        self._is_resigning = False
        self._boss_id = 0
        self._boss_is_dead = False
        self._leg_steps: dict[int, str] = {}  # Map ID -> the step that walks its path.
        self.bot = Botting(name)
        self.bot.SetMainRoutine(self._routine)

    def _routine(self, bot: Botting) -> None:
        bot.Templates.Multibox_Aggressive()
        bot.Events.ReturnToOutpostOnDefeat()
        bot.Events.OnPartyWipeRestartAt(
            self._step_after_wipe, also_from_town=True, on_wipe=self.on_wipe, unless=lambda: self._is_resigning
        )
        bot.Templates.Routines.PrepareForFarm(map_id_to_travel=self.outpost)
        if not self.manage_inventory:
            bot.Properties.Disable("auto_inventory_management")
        if self.hard_mode is not None:
            bot.Party.SetHardMode(self.hard_mode)
        if self.way_back is not None:
            first = self.legs[0]
            bot.Move.FollowPathAndExitMap(list(first.exit), target_map_id=first.map_id)
            bot.Move.XYAndExitMap(*self.way_back, target_map_id=self.outpost)
        if self.boss_model_id:
            bot.States.AddManagedCoroutine("Watch For The Boss", self._watch_for_boss)

        self._start = bot.States.AddHeader("Exit Outpost")
        self._leg_steps.clear()
        bot.States.AddCustomState(lambda: self._set_resigning(False), "Start The Run")
        if self.boss_model_id:
            bot.States.AddCustomState(self._forget_boss, "Forget The Last Boss")
        if self.before_run is not None:
            bot.States.AddCustomState(self.before_run, "Before The Run")
        for number, leg in enumerate(self.legs, start=1):
            bot.Move.FollowPathAndExitMap(list(leg.exit), target_map_id=leg.map_id)
            bot.Wait.ForMapLoad(leg.map_id)
            bot.Wait.ForTime(3000)
            if leg.on_arrival is not None:
                bot.States.AddCustomState(leg.on_arrival, "On Arrival")
            self._leg_steps[leg.map_id] = bot.States.AddHeader(f"Combat {number}")
            if leg.blessing is not None:
                bot.Move.XYAndInteractNPC(*leg.blessing)
                bot.Wait.ForTime(2000)
                bot.Multibox.SendDialogToTarget(leg.blessing_dialog)
                bot.Wait.ForTime(6000)
            if leg.path:
                bot.Move.FollowAutoPath(list(leg.path))
            bot.Wait.UntilOutOfCombat()
        if self.boss_model_id:
            bot.States.AddCustomState(self._wait_for_boss, "Wait For The Boss")
        if self.loot_ms:
            bot.Wait.ForTime(self.loot_ms)

        bot.States.AddHeader("Resign and Return to Outpost")
        bot.States.AddCustomState(lambda: self._set_resigning(True), "End The Run")
        bot.Multibox.ResignParty()
        bot.Wait.ForMapToChange(target_map_id=self.outpost)
        bot.Wait.UntilOnOutpost()
        if self.after_run is not None:
            bot.States.AddCustomState(self.after_run, "After The Run")
        bot.States.JumpToStepName(self._start)

    def _step_after_wipe(self) -> str:
        """Revived at a shrine: walk this area's path again. Back in the outpost: start over."""
        return self._leg_steps.get(Map.GetMapID(), self._start)

    def _set_resigning(self, is_resigning: bool) -> Generator[Any, Any, None]:
        self._is_resigning = is_resigning
        yield

    def _forget_boss(self) -> Generator[Any, Any, None]:
        self._boss_id = 0
        self._boss_is_dead = False
        yield

    def _watch_for_boss(self) -> Generator[Any, Any, None]:
        """Runs all the time, because the boss may well die on the way to the end of the route."""
        while True:
            yield from Routines.Yield.wait(1000)
            if not Routines.Checks.Map.MapValid() or self._boss_is_dead:
                continue
            if self._boss_id:
                self._boss_is_dead = Agent.IsDead(self._boss_id)
                continue
            here = Player.GetXY()
            for agent_id in AgentArray.GetEnemyArray():
                in_range = Utils.Distance(here, Agent.GetXY(agent_id)) <= Range.SafeCompass.value
                if in_range and Agent.GetModelID(agent_id) == self.boss_model_id:
                    self._boss_id = agent_id
                    break

    def _wait_for_boss(self) -> Generator[Any, Any, None]:
        for _ in range(self.boss_wait_s):
            if self._boss_is_dead:
                return
            yield from Routines.Yield.wait(1000)

    def main(self) -> None:
        self.bot.Update()
        self.bot.UI.draw_window(icon_path=os.path.join(PySystem.Console.get_projects_path(), self._icon))
