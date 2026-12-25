"""A solo Shadow Form run past every place where a chest can appear, again and again.

    run = ChestRun(
        "Pongmei Chestrun",
        outpost=283,
        enter=lambda bot: bot.Move.XYAndExitMap(-13350, 11350, target_map_id=211),
        path=[(-12529.30, 380.60), (-6576.30, 250.94)],
        merchant=(6409.31, 8373.04),
        builds={"Assassin": lambda: SF_Assassin_Hells_Precipice()},
        is_valuable=lambda item_id: True,
    )
    main = run.main

See `apps/py4gw/widgets/farming/chest_runs`.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any

import PySystem

from py4gw.engine.basics.ActionQueue import ActionQueueManager
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
from py4gw.engine.bot_building.mystic_healing_support import MysticHealingSupport
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.stuck_helper import StuckHelper
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Item import Item
from py4gw.engine.game.ItemArray import ItemArray
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.item_enums import Bags
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

Point = tuple[float, float]
Coroutine = Generator[Any, Any, None]

IDENTIFICATION_KIT = 5899
KITS_TO_CARRY = 2
FREE_SLOTS_NEEDED = 5
ICON = "apps/py4gw/engine/basics/assets/textures/Module_Icons/YAVB 2.0 mascot.png"


def _unidentified_items(rarities: Sequence[str]) -> list[int]:
    items = [Item.item_instance(item_id) for item_id in ItemArray.GetItemArray(
        ItemArray.CreateBagList(*range(Bags.Backpack, Bags.Bag2 + 1))
    )]
    return [item.item_id for item in items if item.rarity.name in rarities and not item.is_identified]


class ChestRun:
    """``name`` is also the name of the bot's settings, so never change it for an existing bot."""

    def __init__(
        self,
        name: str,
        *,
        outpost: int,
        enter: Callable[[Botting], None],
        path: Sequence[Point],
        merchant: Point,
        builds: Mapping[str, Callable[[], BuildMgr]],
        is_valuable: Callable[[int], bool],
        chest_distance: int = 3000,
        healers_wait_at: Point | None = None,
        prepare: Callable[[Botting], None] | None = None,
        cupcake: bool = True,
    ) -> None:
        """``enter``: the steps that leave the outpost, with the hard mode setting if it matters.

        ``builds``: profession -> the build it runs with. Other professions cannot use the bot.
        ``is_valuable``: these gold and purple items go to storage; the others are sold.
        ``healers_wait_at``: take three Mystic Healing heroes and flag them here.
        ``prepare``: extra steps before the first run, for example to make a resign end next to the exit.
        """
        self.outpost = outpost
        self.enter = enter
        self.path = path
        self.merchant = merchant
        self.builds = builds
        self.is_valuable = is_valuable
        self.chest_distance = chest_distance
        self.healers_wait_at = healers_wait_at
        self.prepare = prepare
        self.cupcake = cupcake
        self._opened: set[int] = set()
        self._run_step = ""
        self._stuck = StuckHelper(config={"log_enabled": False, "movement_timeout_handler": self._resign})
        self.bot = Botting(
            name,
            custom_build=next(iter(builds.values()))(),
            upkeep_alcohol_target_drunk_level=1,
            upkeep_birthday_cupcake_active=cupcake,
            upkeep_hero_ai_active=False,
            config_log_actions=False,
        )
        self.bot.SetMainRoutine(self._routine)

    def _routine(self, bot: Botting) -> None:
        bot.Events.OnDeathCallback(self._on_death)

        bot.States.AddHeader("Initialize Bot")
        for name in ("alcohol", "auto_inventory_management", "auto_loot", "hero_ai", "pause_on_danger",
                     "identify_kits", "salvage_kits"):
            bot.Properties.Disable(name)
        if not self.cupcake:
            bot.Properties.Disable("birthday_cupcake")
        bot.Properties.Enable("halt_on_death")
        bot.Properties.Set("movement_timeout", value=-1)

        bot.States.AddHeader("Travel and Setup")
        bot.Map.Travel(self.outpost)
        bot.States.AddCustomState(self._equip_skill_bar, "Equip SkillBar")
        if self.healers_wait_at is not None:
            bot.States.AddHeader("Setup Heroes for Mystic Healing Support")
            MysticHealingSupport.SetupHealingParty(bot)
        bot.States.AddHeader("Inventory Management")
        bot.States.AddCustomState(self._empty_bags, "Empty The Bags")
        if self.prepare is not None:
            bot.States.AddHeader("Prepare")
            self.prepare(bot)

        self._run_step = bot.States.AddHeader("Chest Run")
        self.enter(bot)
        bot.Wait.ForTime(3000)
        bot.States.AddCustomState(lambda: self._stuck.Toggle(True), "Activate Stuck Helper")
        bot.States.AddManagedCoroutine("Run Stuck Handler", self._stuck.Run)
        bot.Wait.ForTime(500)
        if self.healers_wait_at is not None:
            bot.Party.FlagAllHeroes(*self.healers_wait_at)
            MysticHealingSupport.InitHeroComanagedRoutines(bot)
        bot.Properties.Enable("build_ticker")
        bot.Properties.Enable("alcohol")
        for number, (x, y) in enumerate(self.path, start=1):
            bot.Move.XY(x, y, f"Moving to point {number}")
            bot.States.AddCustomState(self._open_nearby_chest, f"Detect and Open Chest at point {number}")

        bot.States.AddHeader("Reset Farm Loop")
        bot.Properties.Disable("build_ticker")
        bot.States.AddCustomState(lambda: self._stuck.Toggle(False), "Deactivate Stuck Helper")
        bot.States.RemoveManagedCoroutine("Run Stuck Handler")
        if self.healers_wait_at is not None:
            MysticHealingSupport.RemoveHeroComanagedRoutines(bot)
        bot.Party.Resign()
        bot.Wait.ForTime(10000)
        bot.States.AddCustomState(self._empty_bags, "Empty The Bags")
        bot.States.JumpToStepName(self._run_step)

    def _equip_skill_bar(self) -> Coroutine:
        profession, _ = Agent.GetProfessionNames(Player.GetAgentID())
        if profession not in self.builds:
            message = f"The profession '{profession}' is not supported by this bot."
            ConsoleLog(self.bot.bot_name, message, PySystem.Console.MessageType.Error)
            self.bot.Stop()
            return
        self.bot.OverrideBuild(self.builds[profession]())
        yield from self.bot.config.build_handler.LoadSkillBar()

    @staticmethod
    def _resign() -> Coroutine:
        yield from Routines.Yield.Player.Resign()
        yield from Routines.Yield.wait(500)

    def _on_death(self) -> None:
        ConsoleLog(self.bot.bot_name, "Player died. Starting again.", PySystem.Console.MessageType.Notice)
        ActionQueueManager().ResetAllQueues()
        self.bot.config.FSM.pause()
        self.bot.config.FSM.AddManagedCoroutine("OnDeath", self._start_again())

    def _start_again(self) -> Coroutine:
        yield from Routines.Yield.wait(1000)
        yield from Routines.Yield.Player.Resign()
        yield from Routines.Yield.wait(11000)
        yield from self._empty_bags()
        self.bot.config.FSM.jump_to_state_by_name(self._run_step)
        self.bot.config.FSM.resume()

    def _empty_bags(self) -> Coroutine:
        """In the outpost: once the bags are nearly full, identify, store what is valuable and sell the rest."""
        self._opened.clear()
        if GLOBAL_CACHE.Inventory.GetFreeSlotCount() >= FREE_SLOTS_NEEDED:
            return
        yield from Routines.Yield.Movement.FollowPath(path_points=[self.merchant])
        yield from Routines.Yield.Agents.InteractWithAgentXY(*self.merchant)
        yield from Routines.Yield.wait(1000)
        missing_kits = KITS_TO_CARRY - GLOBAL_CACHE.Inventory.GetModelCount(IDENTIFICATION_KIT)
        if missing_kits > 0:
            yield from Routines.Yield.Merchant.BuyIDKits(missing_kits)

        items = _unidentified_items(["Purple", "Gold"])
        yield from Routines.Yield.Items.IdentifyItems(items)
        yield from Routines.Yield.wait(500)
        valuable = [item_id for item_id in items if self.is_valuable(item_id)]
        ConsoleLog(self.bot.bot_name, f"Identified {len(items)} items, {len(valuable)} of them go to storage.")
        for item_id in valuable:
            GLOBAL_CACHE.Inventory.DepositItemToStorage(item_id)
            yield from Routines.Yield.wait(500)
        yield from Routines.Yield.Merchant.SellItems([item_id for item_id in items if item_id not in valuable])
        yield from Routines.Yield.wait(500)

    def _open_nearby_chest(self) -> Coroutine:
        chest_id = Routines.Agents.GetNearestChest(self.chest_distance)
        if not chest_id or chest_id in self._opened:
            return

        def set_looting(is_looting: bool) -> None:
            """Casting would interrupt picking up the item."""
            signal = getattr(self.bot.config.build_handler, "SetLootingSignal", None)
            if signal is not None:
                signal(is_looting)

        yield from Routines.Yield.Agents.InteractWithNearestChest(
            self.chest_distance,
            before_interact_fn=lambda: set_looting(True),
            after_interact_fn=lambda: set_looting(False),
        )
        self._opened.add(chest_id)
        yield from Routines.Yield.wait(200)

    def configure(self) -> None:
        self.bot.UI.draw_configure_window()

    def main(self) -> None:
        self.bot.Update()
        self.bot.UI.draw_window(icon_path=os.path.join(PySystem.Console.get_projects_path(), ICON))
