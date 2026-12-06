"""Shared party preparation and inventory counters for Kendor's green-weapon farms."""

from collections.abc import Callable
import time
from typing import Any, Protocol, cast

import PyImGui
import PySystem

from Py4GWCoreLib import GLOBAL_CACHE, Player
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as RoutinesBT
from Py4GWCoreLib.routines_src.behaviourtrees_src.botting_inventory import count_model_stacks_in_inventory
from Sources.ApoSource.ApoBottingLib import wrappers as BT


class BlackboardOwner(Protocol):
    """The existing runtime blackboard shape at the untyped tree boundary."""

    @property
    def blackboard(self) -> dict[str, Any]: ...


def count_party_items(model_id: int) -> tuple[int, dict[str, int]]:
    """Count inventory copies, using the live local count when its mirror lags."""
    self_email = str(Player.GetAccountEmail() or '')
    accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
    if not accounts:
        count = count_model_stacks_in_inventory(model_id)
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
            count = max(count, count_model_stacks_in_inventory(model_id))
        if count:
            breakdown[name] = count
    return sum(breakdown.values()), breakdown


def create_item_counter(
    model_id: int, count_key: str, breakdown_key: str, module_name: str
) -> Callable[[BehaviorTree.Node], BehaviorTree.NodeState]:
    """Build a once-per-second service with observable, rate-limited failures."""
    last_run_ms = 0.0
    failed = False

    def tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal last_run_ms, failed
        now_ms = time.monotonic() * 1000.0
        if now_ms - last_run_ms < 1000:
            return BehaviorTree.NodeState.RUNNING
        last_run_ms = now_ms
        try:
            board = cast(BlackboardOwner, node).blackboard
            count, breakdown = count_party_items(model_id)
            previous = int(board.get(count_key, 0) or 0)
            if count > previous:
                PySystem.Console.Log(
                    module_name, f'Inventory model {model_id}: party total {count}', PySystem.Console.MessageType.Info
                )
            board[count_key] = count
            board[breakdown_key] = breakdown
            failed = False
        except Exception as exc:
            if not failed:
                PySystem.Console.Log(
                    module_name,
                    f'Inventory counter for model {model_id} failed: {exc}',
                    PySystem.Console.MessageType.Error,
                )
            failed = True
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.RUNNING

    return tick


def prepare_multibox_party(tree: BottingTree, refs_key: str, headless: bool) -> BehaviorTree:
    """Form the player-only party through the existing shared-account routines."""
    return BT.Sequence(
        name='Prepare Multibox Party',
        children=[
            tree.Config.Aggressive(
                multi_account=True,
                account_isolation=False,
                pause_on_danger=True,
                auto_loot=True,
                resurrection_scroll=True,
                reset_hero_ai=headless,
            ),
            RoutinesBT.Shared.SummonAllAccounts(
                refs_blackboard_key=f'{refs_key}_travel', timeout_ms=60_000, poll_interval_ms=250, log=True
            ),
            RoutinesBT.Shared.InviteAllAccounts(
                refs_blackboard_key=f'{refs_key}_invite', timeout_ms=30_000, poll_interval_ms=250, log=True
            ),
        ],
    )


def draw_item_counts(tree: BottingTree | None, count_key: str, breakdown_key: str, plural: str) -> None:
    """Show current inventory holdings, rather than claiming lifetime drops."""
    board = cast(BlackboardOwner, tree).blackboard if tree is not None else {}
    count = int(board.get(count_key, 0) or 0)
    breakdown = cast(dict[str, int], board.get(breakdown_key, {}) or {})
    PyImGui.text(f'{plural} currently in party inventories: {count}')
    PyImGui.spacing()
    PyImGui.text_colored('Per Account Breakdown:', (200 / 255, 200 / 255, 200 / 255, 1.0))
    if breakdown:
        for name, amount in sorted(breakdown.items(), key=lambda entry: (-entry[1], entry[0])):
            PyImGui.bullet_text(f'{name}: {amount}')
    else:
        PyImGui.bullet_text('No copies recorded yet.')
    PyImGui.spacing()
