"""A solo farm that walks from spot to spot, kills one kind of foe, loots, resigns and starts again.

The bot describes the farm and writes only its route out of the outpost. See
`apps/py4gw/widgets/farming/materials/glittering_dust`.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Sequence
from typing import Any

from py4gw.builds.dervish.d_a.vow_of_strength_dust import DervBuildFarmStatus
from py4gw.engine.basics.ActionQueue import ActionQueueManager
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.coroutines.return_to_outpost import return_to_outpost
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.farming._shared.loot import VIABLE_LOOT
from py4gw.widgets.farming._shared.loot import get_valid_loot_array
from py4gw.widgets.farming._shared.loot import identify_and_salvage_items
from py4gw.widgets.farming._shared.loot import move_all_crafting_materials_to_storage
from py4gw.widgets.farming._shared.loot import set_autoloot_options_for_custom_bots
from py4gw.widgets.farming._shared.materials import is_within_tolerance
from py4gw.widgets.farming._shared.materials import load_skill_bar
from py4gw.widgets.farming._shared.merchant import buy_id_kits
from py4gw.widgets.farming._shared.merchant import buy_salvage_kits
from py4gw.widgets.farming._shared.merchant import sell_non_essential_mats

Point = tuple[float, float]
FIGHT_TIMEOUT_MS = 120_000


class SoloSpotFarm:
    """Fights, loots, gets unstuck and restarts by itself.

    `foes` is the plural shown in the log. `detect_range` pauses the walk; `fight_range` starts a fight between
    two spots. `gather` runs before the kill, to pull the foes together. `rest` waits for full health after a
    fight between two spots.
    """

    def __init__(
        self,
        bot: Botting,
        *,
        outpost: str,
        area: str,
        foes: str,
        model_ids: set[int],
        detect_range: float,
        fight_range: float,
        still_check_ms: int,
        gather: Callable[[], Generator[Any, Any, Any]] | None = None,
        rest: bool = False,
    ) -> None:
        self.bot = bot
        self.outpost = outpost
        self.area = area
        self.foes = foes
        self.model_ids = model_ids
        self.detect_range = detect_range
        self.fight_range = fight_range
        self.gather = gather
        self.rest = rest
        self._stuck_timer = ThrottledTimer(3000)
        self._still_timer = ThrottledTimer(still_check_ms)
        self._last_position: Point = (0, 0)
        self._stuck_count = 0
        self._unstuck_count = 0
        self._fail_count = 0
        self._ignored_items: list[int] = []
        self._is_fighting = False
        self._is_looting = False
        self._first_step = ""
        self._farm_step = ""

    # region Route

    def start(self, *, near_merchant: Point, merchant: Point, exit_to_area: Point, back_to_outpost: Point) -> None:
        """Add the steps up to and including entering the area to farm."""
        bot = self.bot
        set_autoloot_options_for_custom_bots(salvage_golds=False, module_active=False)
        bot.Properties.Disable("hero_ai")
        bot.Properties.Disable("auto_loot")
        bot.Events.OnDeathCallback(self._on_death)
        bot.helpers.Events.set_on_unmanaged_fail(self._on_unmanaged_fail)

        self._first_step = bot.States.AddHeader("Starting Loop")
        bot.Map.Travel(target_map_name=self.outpost)
        bot.States.AddCustomState(lambda: load_skill_bar(bot), "Loading Skillbar")
        bot.Move.XY(*near_merchant, "Move close to Merch")
        bot.Interact.WithNpcAtXY(*merchant, "Interact with Merchant")
        bot.States.AddCustomState(
            lambda: Routines.Yield.Items.WithdrawGold(10000), "Fill inventory with gold"
        )
        bot.States.AddCustomState(sell_non_essential_mats, "Sell non-essential Materials")
        bot.States.AddCustomState(buy_id_kits, "Buying ID Kits")
        bot.States.AddCustomState(lambda: buy_salvage_kits(custom_amount=10), "Buying Salvage Kits")
        bot.States.AddCustomState(identify_and_salvage_items, "Salvaging Items")
        bot.States.AddCustomState(move_all_crafting_materials_to_storage, "Move crafting materials to storage")

        # Enter and leave once, so that resigning returns the player next to the exit.
        bot.States.AddCustomState(lambda: self._set_status(DervBuildFarmStatus.Setup), "Setup Resign")
        bot.Move.XY(*exit_to_area, "Exit Outpost for resign spot")
        bot.Wait.ForMapLoad(target_map_name=self.area)
        bot.Move.XY(*back_to_outpost, "Setup resign spot")
        bot.Wait.ForMapLoad(target_map_name=self.outpost)

        self._farm_step = bot.States.AddHeader("Farm Loop")
        bot.config.set_pause_on_danger_fn(self._sees_foes_or_loot)
        bot.Properties.Enable("hero_ai")
        bot.Properties.Enable("pause_on_danger")
        bot.States.AddCustomState(return_to_outpost, "Return to the outpost if dead")
        bot.Wait.ForTime(2000)
        bot.Wait.ForMapLoad(target_map_name=self.outpost)
        bot.States.AddManagedCoroutine("handle_stuck", self._get_unstuck)
        bot.States.AddManagedCoroutine("handle_loot", self._loot_between_spots)
        bot.States.AddManagedCoroutine("handle_danger", self._fight_between_spots)
        bot.States.AddCustomState(lambda: self._set_status(DervBuildFarmStatus.Move), "Exit Outpost To Farm")
        bot.Move.XY(*exit_to_area, "Exit Outpost To Farm")
        bot.Wait.ForMapLoad(target_map_name=self.area)

    def spots(self, spots: Sequence[tuple[float, float, bool]]) -> None:
        """Kill the foes at every (x, y, kill at once) spot. The flag skips `gather`."""
        for index, (x, y, at_once) in enumerate(spots, 1):
            self.bot.Move.XY(x, y, f"Move to Kill Spot {index}")
            self.bot.States.AddCustomState(lambda at_once=at_once: self.fight(at_once), f"Killing {self.foes}")

    def finish(self) -> None:
        """Salvage the loot and resign. The bot then starts again."""
        bot = self.bot
        bot.States.AddCustomState(lambda: self._set_status(DervBuildFarmStatus.Wait), "Waiting to return")
        bot.States.AddHeader("ID and Salvage at the End")
        bot.States.AddCustomState(identify_and_salvage_items, "ID and Salvage loot")
        bot.States.AddCustomState(self._forget_ignored_items, "Reset looting")
        bot.Party.Resign()
        bot.Wait.ForTime(3000)
        bot.Wait.UntilCondition(lambda: Agent.IsDead(Player.GetAgentID()))

    # endregion
    # region Fight and loot

    def foes_in(self, distance: float) -> list[int]:
        x, y = Player.GetXY()
        nearby = Routines.Agents.GetFilteredEnemyArray(x, y, distance)
        return [agent_id for agent_id in nearby if Agent.GetModelID(agent_id) in self.model_ids]

    def others_in(self, distance: float) -> list[int]:
        x, y = Player.GetXY()
        nearby = Routines.Agents.GetFilteredEnemyArray(x, y, distance)
        return [agent_id for agent_id in nearby if Agent.GetModelID(agent_id) not in self.model_ids]

    @property
    def status(self) -> str:
        return self.bot.config.build_handler.status  # type: ignore[attr-defined]

    @status.setter
    def status(self, status: str) -> None:
        self.bot.config.build_handler.status = status  # type: ignore[attr-defined]

    def fight(self, at_once: bool = False):
        if self._is_fighting:
            return
        if not self.foes_in(Range.Earshot.value):
            self.log(f"No {self.foes} detected!")
            return
        self.log("Farming...")
        self._is_fighting = True
        if self.gather and not at_once and not self.others_in(Range.Earshot.value):
            yield from self.gather()
        self.status = DervBuildFarmStatus.Kill
        self.log(f"Killing all {self.foes}! None shall survive!")

        started = Utils.GetBaseTimestamp()
        while self.foes_in(Range.Earshot.value):
            if Utils.GetBaseTimestamp() - started > FIGHT_TIMEOUT_MS:
                self.log("Fight took too long, setting back to [Move] status")
                self.status = DervBuildFarmStatus.Move
                yield from Routines.Yield.wait(1000)
                yield from Routines.Yield.Player.Resign()
                return
            if Agent.IsDead(Player.GetAgentID()):
                self.log("Died fighting, setting back to [Move] status")
                self.status = DervBuildFarmStatus.Move
                return
            yield from Routines.Yield.wait(100)

        self.status = DervBuildFarmStatus.Move
        self.log("Finished farming.")
        self._is_fighting = False
        yield from Routines.Yield.wait(100)

    def _loot(self):
        items = get_valid_loot_array(viable_loot=VIABLE_LOOT)
        yield from Routines.Yield.wait(500)
        self.log("Looting items...")
        failed = yield from Routines.Yield.Items.LootItemsWithMaxAttempts(items, log=True)
        self._ignored_items += failed or []
        self.log("Looting items finished")
        yield

    def _sees_foes_or_loot(self) -> bool:
        if self.foes_in(self.detect_range):
            return True
        return any(item not in self._ignored_items for item in get_valid_loot_array(viable_loot=VIABLE_LOOT) or ())

    def _set_status(self, status: str):
        self._is_fighting = False
        self.status = status
        yield

    def _forget_ignored_items(self):
        self._ignored_items = []
        yield

    # endregion
    # region Always running

    def _is_farming_as(self, status: str) -> bool:
        return Map.GetMapID() == Map.GetMapIDByName(self.area) and self.status == status

    def _fight_between_spots(self):
        while True:
            if not self._is_alive_in_map():
                yield from Routines.Yield.wait(1000)
                continue
            if (
                self._is_farming_as(DervBuildFarmStatus.Move)
                and self.bot.config.pause_on_danger_fn()
                and self.foes_in(self.fight_range)
            ):
                yield from self.fight()
                while self.rest and Agent.GetHealth(Player.GetAgentID()) < 0.99:
                    self.log("Dying, need recovery...")
                    yield from Routines.Yield.wait(2000)
            yield from Routines.Yield.wait(500)

    def _loot_between_spots(self):
        while True:
            if not self._is_alive_in_map():
                yield from Routines.Yield.wait(1000)
                continue
            if (
                self._is_farming_as(DervBuildFarmStatus.Move)
                and not self._is_looting
                and self.bot.config.pause_on_danger_fn()
                and get_valid_loot_array(viable_loot=VIABLE_LOOT)
            ):
                self._is_looting = True
                self.log("Setting to [Loot] status")
                self.status = DervBuildFarmStatus.Loot
                yield from Routines.Yield.wait(500)
                yield from self._loot()
                yield from Routines.Yield.wait(500)
                self.log("Setting back to [Move] status")
                self.status = DervBuildFarmStatus.Move
                self._is_looting = False
            yield from Routines.Yield.wait(500)

    def _get_unstuck(self):
        while True:
            if not Routines.Checks.Map.MapValid() and not Routines.Checks.Map.IsExplorable():
                yield from Routines.Yield.wait(1000)
                continue
            if Agent.IsDead(Player.GetAgentID()):
                yield from Routines.Yield.wait(1000)
                yield from Routines.Yield.Player.Resign()
                continue

            if self._is_farming_as(DervBuildFarmStatus.Move):
                if self._stuck_timer.IsExpired():
                    Player.SendChatCommand("stuck")
                    self._stuck_timer.Reset()
                if self._stands_still():
                    self.log("Farmer is stuck, attempting unstuck procedure...")
                    self._unstuck_count += 1
                    self._step_aside()
                    yield
                if self._stuck_count >= 10 or self._unstuck_count >= 15:
                    self._stuck_count = self._unstuck_count = 0
                    yield from Routines.Yield.Player.Resign()
                    continue

            if self._is_farming_as(DervBuildFarmStatus.Loot):
                if self._stands_still():
                    self.log("Looting is stuck, attempting unstuck procedure...")
                    yield
                if self._stuck_count >= 10:
                    self._stuck_count = 0
                    yield from Routines.Yield.Player.Resign()
                    continue
            yield from Routines.Yield.wait(500)

    def _stands_still(self) -> bool:
        """Once per check interval: has the player not moved since the last one, with nothing to fight or loot?"""
        if not self._still_timer.IsExpired():
            return False
        self._still_timer.Reset()
        position = Player.GetXY()
        if is_within_tolerance(self._last_position, position) and not self.bot.config.pause_on_danger_fn():
            self._stuck_count += 1
            return True
        self._last_position = position
        self._stuck_timer.Reset()
        self._stuck_count = 0
        return False

    @staticmethod
    def _step_aside() -> None:
        """Walk back, then left or right."""
        Player.SendChatCommand("stuck")
        x, y = Player.GetXY()
        facing = Agent.GetRotationAngle(Player.GetAgentID())
        for angle in (facing + math.pi, facing + random.choice((-1, 1)) * math.pi / 2):
            for _ in range(9):
                Player.Move(x + math.cos(angle) * 200, y + math.sin(angle) * 200)

    @staticmethod
    def _is_alive_in_map() -> bool:
        in_map = Routines.Checks.Map.MapValid() or Routines.Checks.Map.IsExplorable()
        return in_map and not Agent.IsDead(Player.GetAgentID())

    # endregion
    # region Starting again

    def _on_death(self) -> None:
        self.log("Player is dead. Restarting...")
        ActionQueueManager().ResetAllQueues()
        self.bot.config.FSM.pause()
        self.bot.config.FSM.AddManagedCoroutine("OnDeath", self._restart_after_death())

    def _restart_after_death(self):
        yield from Routines.Yield.wait(1000)
        count = GLOBAL_CACHE.Inventory.GetModelCount
        id_kits = count(ModelID.Identification_Kit) + count(ModelID.Superior_Identification_Kit)
        needs_merchant = (
            id_kits == 0 or count(ModelID.Salvage_Kit) == 0 or GLOBAL_CACHE.Inventory.GetFreeSlotCount() < 2
        )
        self._jump(self._first_step if needs_merchant else self._farm_step)
        yield

    def _on_unmanaged_fail(self) -> bool:
        self.log("Handling explorable mode unmanaged error...")
        self.bot.config.FSM.pause()
        self.bot.config.FSM.AddManagedCoroutine("Force Reset", self._restart_after_fail())
        return self._fail_count > 5

    def _restart_after_fail(self):
        self._fail_count += 1
        self.log(f"Something went wrong forcing a reset... Attempt: {self._fail_count}")
        yield from Routines.Yield.wait(1000)
        self._jump(self._first_step)
        yield

    def _jump(self, step: str) -> None:
        self.bot.config.FSM.jump_to_state_by_name(step)
        self.bot.config.FSM.resume()

    def log(self, message: str) -> None:
        ConsoleLog(self.bot.bot_name, message)

    # endregion
