"""Farm one unique item with all the user's accounts: walk one route, loot, resign and start again. For BottingTree.

    farm = MultiboxItemFarm(
        "Sadi's Benediction Farm",
        item="Staves", item_model_id=19419,
        outpost=428, exit=(-3, 12656), map_id=399, path=[(-6079, 4930), (-7671, -3974)],
        icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Sadi's_Benediction.png",
        credits=["Developed by ..."],
    )
    main = farm.main

See `apps/py4gw/widgets/farming/weapons/sadis_benediction`. `MultiboxFarm` is the same for a `Botting` bot.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from collections.abc import Sequence

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Listeners import Listeners
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

GOLD = (1.0, 200 / 255, 100 / 255, 1.0)
GREY = (200 / 255, 200 / 255, 200 / 255, 1.0)
BOSS_TIMEOUT_S = 180
SETTLE_MS = 10_000
SUCCESS, RUNNING, FAILURE = BehaviorTree.NodeState.SUCCESS, BehaviorTree.NodeState.RUNNING, BehaviorTree.NodeState.FAILURE

Point = tuple[float, float]


def _count_own_stacks(model_id: int) -> int:
    bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
    item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
    return int(sum(1 for item_id in item_array if int(GLOBAL_CACHE.Item.GetModelID(item_id)) == int(model_id)))


def count_party_items(model_id: int) -> tuple[int, dict[str, int]]:
    """Count inventory copies, using the live local count when its mirror lags."""
    self_email = str(Player.GetAccountEmail() or '')
    accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
    if not accounts:
        count = _count_own_stacks(model_id)
        return count, {'Leader (local)': count} if count else {}

    breakdown: dict[str, int] = {}
    for account in accounts:
        if not account.IsSlotActive:
            continue
        email = str(account.AccountEmail or '')
        name = str(account.AccountName or '') or email or f'Slot {account.SlotNumber}'
        count = sum(
            1 for bag in account.InventoryBags.iter_bags() for slot in bag.Slots if int(slot.ModelID) == model_id
        )
        if self_email and email == self_email:
            count = max(count, _count_own_stacks(model_id))
        if count:
            breakdown[name] = count
    return sum(breakdown.values()), breakdown


class MultiboxItemFarm:
    """``name`` is also the name of the bot's settings, so never change it for an existing bot."""

    def __init__(
        self,
        name: str,
        *,
        item: str,
        item_model_id: int,
        outpost: int,
        exit: Point,
        map_id: int,
        path: Sequence[Point],
        icon: str,
        credits: Sequence[str],
        boss: str = "",
        boss_model_id: int = 0,
        headless_hero_ai: bool = False,
    ) -> None:
        """
        ``item``: what the item is called in the statistics, in the plural.
        ``boss``, ``boss_model_id``: wait at the end of the route until this boss was seen and died. Leave them out
        for a boss that stands on the route, because it is dead by then.
        ``headless_hero_ai``: let the bot run HeroAI itself instead of using the HeroAI widget.
        """
        self.name = name
        self.item = item
        self.item_model_id = item_model_id
        self.outpost = outpost
        self.exit = exit
        self.map_id = map_id
        self.path = list(path)
        self.credits = credits
        self.boss = boss
        self.boss_model_id = boss_model_id
        self.headless_hero_ai = headless_hero_ai
        self._icon = os.path.join(PySystem.Console.get_projects_path(), icon)
        self._tree: BottingTree | None = None
        self._count = 0
        self._per_account: dict[str, int] = {}
        self._counted_at = 0.0
        self._count_failed = False

    def main(self) -> None:
        tree = self._ensure_tree()
        tree.tick()
        tree.UI.draw_window(icon_path=self._icon, extra_tabs=[("Item Stats", self._draw_statistics)])

    def _ensure_tree(self) -> BottingTree:
        if self._tree is None:
            Listeners.AutoReturnOnDefeat.Enable()
            self._tree = BottingTree.Create(
                f"{self.name} BT",
                main_routine=self._steps(),
                routine_name=self.name,
                repeat=True,
                pause_on_combat=True,
                multi_account=True,
                auto_loot=True,
                isolation_enabled=False,
                activate_widget_list=None if self.headless_hero_ai else ["HeroAI"],
                configure_fn=self._configure,
            )
            self._tree.SetHeadlessHeroAIEnabled(self.headless_hero_ai, reset_runtime=True)
        return self._tree

    def _configure(self, tree: BottingTree) -> None:
        tree.Config.ConfigureUpkeep(
            looting_enabled=True,
            resurrection_scroll=True,
            auto_inventory_handler_enabled=True,
            consumable_upkeeps=(),
            heroai_state_logging=False,
            enable_party_wipe_recovery=True,
        )
        counter = BehaviorTree.ActionNode(name="Item Counter", action_fn=self._count_items)
        tree.AddServiceTree("Item Counter", BehaviorTree(counter))

    def _steps(self) -> list[tuple[str, Callable[[], BehaviorTree]]]:
        # Built when they start, because the party step needs the finished tree.
        return [
            ("Prepare For Farm", self._prepare),
            ("Prepare Multibox Party", self._form_party),
            ("Exit To Farm", lambda: BT.MoveAndExitMap(self.exit, target_map_id=self.map_id)),
            ("Wait For Farm Map", self._wait_for_farm_map),
            ("Kill Route", self._kill_route),
            ("Resign", lambda: BT.Resign(wait_for_map_load=True, target_map_id=self.outpost, multi_account=True)),
            ("Back On Outpost", self._wait_for_outpost),
        ]

    def _prepare(self) -> BehaviorTree:
        # Green weapons drop more often in Normal Mode.
        children = [BT.SetHardMode(False)]
        return BT.Sequence("Prepare For Farm", map_id_or_name=self.outpost, hard_mode=False, children=children)

    def _form_party(self) -> BehaviorTree:
        return BT.Sequence(
            "Prepare Multibox Party",
            children=[
                self._ensure_tree().Config.Aggressive(
                    multi_account=True,
                    account_isolation=False,
                    pause_on_danger=True,
                    auto_loot=True,
                    resurrection_scroll=True,
                    reset_hero_ai=self.headless_hero_ai,
                ),
                RoutinesBT.Shared.SummonAllAccounts(
                    refs_blackboard_key="item_farm_travel", timeout_ms=60_000, poll_interval_ms=250, log=True
                ),
                RoutinesBT.Shared.InviteAllAccounts(
                    refs_blackboard_key="item_farm_invite", timeout_ms=30_000, poll_interval_ms=250, log=True
                ),
            ],
        )

    def _wait_for_farm_map(self) -> BehaviorTree:
        children = [BT.WaitForMapLoad(self.map_id, timeout_ms=30_000), BT.Wait(4000)]
        return BT.Sequence("Wait For Farm Map", children=children)

    def _kill_route(self) -> BehaviorTree:
        children = [BT.VanquishNode(self.path)]
        if self.boss_model_id:
            children.append(self._wait_for_boss())
        return BT.Sequence("Kill Route", children=[*children, BT.Wait(SETTLE_MS)])

    def _wait_for_outpost(self) -> BehaviorTree:
        children = [BT.WaitUntilOnOutpost(timeout_ms=30_000), BT.Wait(SETTLE_MS)]
        return BT.Sequence("Back On Outpost", children=children)

    # The boss

    def _wait_for_boss(self) -> BehaviorTree:
        """Succeed when the boss was seen and died, or after three minutes."""
        started = 0.0
        boss_id = 0

        def finish(message: str) -> BehaviorTree.NodeState:
            nonlocal started, boss_id
            ConsoleLog(self.name, message)
            started, boss_id = 0.0, 0
            return SUCCESS

        def tick() -> BehaviorTree.NodeState:
            nonlocal started, boss_id
            started = started or time.monotonic()
            if time.monotonic() - started >= BOSS_TIMEOUT_S:
                return finish(f"Waited long enough for {self.boss}; continuing to resign.")
            if not boss_id:
                boss_id = self._find_boss()
                if boss_id:
                    ConsoleLog(self.name, f"{self.boss} spotted (agent {boss_id}).")
            elif not Agent.IsValid(boss_id):
                boss_id = 0
            elif Agent.IsDead(boss_id):
                return finish(f"{self.boss} killed.")
            return RUNNING

        return BehaviorTree(BehaviorTree.ActionNode(name="Wait For The Boss", action_fn=tick))

    def _find_boss(self) -> int:
        try:
            enemies = AgentArray.Filter.ByDistance(AgentArray.GetEnemyArray(), Player.GetXY(), Range.SafeCompass.value)
            return next((enemy for enemy in enemies if Agent.GetModelID(enemy) == self.boss_model_id), 0)
        except Exception as error:
            ConsoleLog(self.name, f"Boss lookup failed: {error}", PySystem.Console.MessageType.Warning)
            return 0

    # Statistics

    def _count_items(self) -> BehaviorTree.NodeState:
        """Once a second. A failure is logged once, until counting works again."""
        if time.monotonic() - self._counted_at < 1:
            return RUNNING
        self._counted_at = time.monotonic()
        try:
            count, self._per_account = count_party_items(self.item_model_id)
        except Exception as error:
            if not self._count_failed:
                ConsoleLog(self.name, f"Counting the {self.item} failed: {error}", PySystem.Console.MessageType.Error)
            self._count_failed = True
            return FAILURE
        if count > self._count:
            ConsoleLog(self.name, f"{self.item} in the party's bags: {count}")
        self._count, self._count_failed = count, False
        return RUNNING

    def _draw_statistics(self) -> None:
        """What the party holds now, which is not the same as what dropped."""
        PyImGui.text_colored(f"{self.name} Statistics", GOLD)
        PyImGui.separator()
        PyImGui.text(f"{self.item} currently in party inventories: {self._count}")
        PyImGui.text_colored("Per account:", GREY)
        for name, amount in sorted(self._per_account.items(), key=lambda entry: (-entry[1], entry[0])):
            PyImGui.bullet_text(f"{name}: {amount}")
        if not self._per_account:
            PyImGui.bullet_text("None yet.")
        for title, lines in (
            (
                "Requirements:",
                (
                    "6-8 well-geared player accounts",
                    "Launch the script on the party leader only",
                    "No heroes or henchmen, and Normal Mode: better green drop rates",
                    "The HeroAI widget on every account",
                ),
            ),
            ("Credits:", self.credits),
        ):
            PyImGui.separator()
            PyImGui.text_colored(title, GREY)
            for line in lines:
                PyImGui.bullet_text(line)
