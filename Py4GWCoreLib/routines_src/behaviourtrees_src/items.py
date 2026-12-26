"""
BT routines file notes
======================

This file is both:
- part of the public BT grouped routine surface
- a discovery source for higher-level tooling

Authoring and discovery conventions
-----------------------------------
- Keep existing class names as the system-level grouping surface.
- Use `PascalCase` for public/front-facing routine methods.
- Use `snake_case` for helper/internal methods.
- Use `_snake_case` for explicitly private helpers.
- Keep helper/internal methods out of the public discovery surface.

Routine docstring template
--------------------------
Each user-facing routine method should use:
- a free human-readable description first
- a structured `Meta:` block after it

Template:

    \"\"\"
    One or more human-readable paragraphs explaining what the routine builds.

    Meta:
      Expose: true
      Audience: beginner
      Display: Loot Item
      Purpose: Build a tree that interacts with a target item flow.
      UserDescription: Use this when you want to perform a common item interaction routine.
      Notes: Keep metadata single-line. Structural truth should stay in code.
    \"\"\"

Docstring parsing rules
-----------------------
- Only the `Meta:` section is intended for machine parsing.
- Keep metadata lines single-line and in `Key: Value` form.
- Unknown keys should be safe for tooling to ignore.
- Prefer adding presentation/help metadata in docstrings instead of duplicating
  structural metadata that already exists in code.
"""

from __future__ import annotations

import time
import math
from collections.abc import Callable, Generator, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Optional, cast

import PySystem
import PyInventory
import PyGameThread
from ...AgentArray import AgentArray
from Py4GWCoreLib import AgentArray

from ...Agent import Agent
from ...GlobalCache import GLOBAL_CACHE
from ...GlobalCache.WhiteboardLocks import clear_loot_lock, post_loot_lock
from ...Inventory import Inventory
from ...Player import Player
from ...Py4GWcorelib import ConsoleLog, Console
from ...UIManager import (
    AnySalvageWindow,
    ExpertSalvageUnidentifiedWindow,
    LesserSalvageWindow,
    SalvageConfirmationPopup,
    SalvageMaterialsDialog,
    SalvageOptionsWindow,
    UIManager,
)
from ...enums_src.Item_enums import INVENTORY_BAGS, Bags, Rarity, SalvageMode
from ...Item import Item
from ...enums_src.Model_enums import ModelID
from ...enums_src.UI_enums import ControlAction
from ...py4gwcorelib_src.system_settings.loot_filters import LootFilters
from ...py4gwcorelib_src.BehaviorTree import BehaviorTree
from .composite import BTComposite
from .player import BTPlayer
from ...FrameTree import Frame, FrameId, FrameKeyError


_SALVAGE_DEBUG = False


def _log(source: str, message: str, *, log: bool = False, message_type=Console.MessageType.Info) -> None:
    ConsoleLog(source, message, message_type, log=log)


def _fail_log(source: str, message: str, message_type=Console.MessageType.Warning) -> None:
    ConsoleLog(source, message, message_type, log=True)


def _salvage_trace(message: str) -> None:
    """Emit salvage execution diagnostics through the visible console path."""
    if not _SALVAGE_DEBUG:
        return
    _log("SalvageItem", message, log=True)


def _invoke_salvage_binding(salvage_kit_id: int, item_id: int) -> None:
    """Run the native binding from the game-thread callback."""
    _salvage_trace(
        "native salvage binding invoked item=%d kit=%d"
        % (int(item_id), int(salvage_kit_id))
    )
    PyInventory.PyInventory().Salvage(int(salvage_kit_id), int(item_id))


def enqueue_salvage_request(salvage_kit_id: int, item_id: int) -> bool:
    """Schedule the native salvage start on the Guild Wars game thread."""
    if int(salvage_kit_id) <= 0 or int(item_id) <= 0:
        return False
    try:
        PyGameThread.enqueue(
            lambda kit_id=int(salvage_kit_id), target_id=int(item_id): _invoke_salvage_binding(
                kit_id, target_id
            )
        )
        _salvage_trace(
            "native salvage binding dispatched item=%d kit=%d"
            % (int(item_id), int(salvage_kit_id))
        )
        return True
    except Exception as exc:
        _salvage_trace(
            "native salvage binding dispatch failed item=%d kit=%d error=%r"
            % (int(item_id), int(salvage_kit_id), exc)
        )
        return False


@dataclass(frozen=True)
class SalvageKitInfo:
    """Read-only native capability facts for one usable salvage kit."""

    item_id: int
    model_id: int
    uses: int
    bag: Bags
    slot: int
    is_lesser: bool
    is_expert: bool
    is_perfect: bool


@dataclass
class _GeneratorState:
    gen: Generator[None, None, None] | None = None


@dataclass(frozen=True)
class _SalvageTarget:
    """Live facts BT.Items.SalvageItem reads from one item each tick."""

    item_id: int
    quantity: int
    rarity: Rarity
    is_identified: bool
    is_salvageable: bool
    is_inventory_item: bool
    is_stackable: bool
    upgrade_slots: frozenset[int]


def _read_salvage_target(item_id: int) -> _SalvageTarget | None:
    """Read the item through PyItem and Item.Mods; None when it no longer exists."""
    if item_id <= 0:
        return None
    instance = Item.item_instance(item_id)
    if instance is None or int(instance.item_id) <= 0:
        return None
    raw_rarity = int(instance.rarity.value) if instance.rarity is not None else 0
    rarity = Rarity(raw_rarity) if raw_rarity in Rarity._value2member_map_ else Rarity.White
    return _SalvageTarget(
        item_id=int(instance.item_id),
        quantity=int(instance.quantity),
        rarity=rarity,
        is_identified=bool(instance.is_identified),
        is_salvageable=bool(instance.is_salvageable),
        is_inventory_item=bool(instance.is_inventory_item),
        is_stackable=bool(Item.Properties.IsStackable(item_id)),
        upgrade_slots=frozenset(int(slot) for _name, slot in Item.Mods.GetUpgrades(item_id)),
    )


def _salvage_confirm_popup_open() -> bool:
    return (
        LesserSalvageWindow.IsOpen()
        or SalvageMaterialsDialog.IsOpen()
        or SalvageConfirmationPopup.IsOpen()
    )


def _confirm_salvage_popup() -> bool:
    """Accept the native salvage window, then answer the open confirm popup."""
    try:
        Inventory.inventory_instance().AcceptSalvageWindow()
    except Exception:
        pass
    return (
        LesserSalvageWindow.Confirm()
        or SalvageMaterialsDialog.Confirm()
        or SalvageConfirmationPopup.Confirm()
    )


def _salvage_bag(value: int) -> Bags | None:
    try:
        return Bags(int(value))
    except (TypeError, ValueError):
        return None


def _salvage_entry_value(entry: object, name: str, fallback: int = 0) -> int:
    try:
        value = entry.get(name, fallback) if isinstance(entry, dict) else getattr(entry, name, fallback)
        return int(value)
    except (AttributeError, TypeError, ValueError):
        return fallback


def _salvage_usage_fact(item_id: int, name: str) -> bool:
    try:
        return bool(getattr(Item.Usage, name)(item_id))
    except (AttributeError, TypeError, ValueError):
        return False


def kit_matches_tier(
    item_id: int,
    model_id: int,
    tier_model_ids: tuple[ModelID, ...],
    tier_checks: tuple[Callable[[int], bool], ...] = (),
) -> bool:
    """Whether a kit belongs to a salvage tier by known model ID or by a native capability check.

    The native checks (e.g. ``Item.Usage.IsExpertSalvageKit``) keep newer kits such as the
    Infinite Superior Salvage Kit working without a per-model whitelist entry; the model IDs
    preserve the previous behavior for existing kits.
    """
    if model_id in tier_model_ids:
        return True
    return any(check(item_id) for check in tier_checks)


def scan_salvage_kits(bag_ids: Iterable[int]) -> list[SalvageKitInfo]:
    """Read usable kits from the exact bag scope supplied by the caller."""
    output: list[SalvageKitInfo] = []
    seen: set[int] = set()
    for raw_bag_id in bag_ids:
        bag = _salvage_bag(int(raw_bag_id))
        if bag is None:
            continue
        try:
            bag_items = PyInventory.Bag(int(bag.value), bag.name).GetItems() or []
        except Exception as exc:
            _fail_log("SalvageItem", "Kit scan failed for bag=%s: %s" % (bag.name, exc), Console.MessageType.Error)
            continue
        for entry in bag_items:
            item_id = _salvage_entry_value(entry, "item_id")
            if item_id <= 0 or item_id in seen:
                continue
            seen.add(item_id)
            try:
                uses = int(Item.Usage.GetUses(item_id))
                if uses <= 0 or not _salvage_usage_fact(item_id, "IsSalvageKit"):
                    continue
                kit = SalvageKitInfo(
                    item_id=item_id,
                    model_id=int(Item.GetModelID(item_id)),
                    uses=uses,
                    bag=bag,
                    slot=_salvage_entry_value(entry, "slot", -1),
                    is_lesser=_salvage_usage_fact(item_id, "IsLesserKit"),
                    is_expert=_salvage_usage_fact(item_id, "IsExpertSalvageKit"),
                    is_perfect=_salvage_usage_fact(item_id, "IsPerfectSalvageKit"),
                )
                if not (kit.is_lesser or kit.is_expert or kit.is_perfect):
                    _salvage_trace(
                        "Ignoring kit with no recognized native capability: "
                        f"item={item_id} model={kit.model_id} bag={bag.name} slot={kit.slot}",
                    )
                    continue
                output.append(kit)
            except Exception as exc:
                _fail_log("SalvageItem", "Kit inspection failed for item=%d: %s" % (item_id, exc), Console.MessageType.Error)
    return output


def select_salvage_kit(
    mode: SalvageMode,
    bag_ids: Iterable[int],
    allow_expert_for_common_materials: bool = True,
) -> SalvageKitInfo | None:
    """Select the least-used compatible kit while preserving capability priority."""
    kits = scan_salvage_kits(bag_ids)
    if mode == SalvageMode.LesserCraftingMaterials:
        preferred = [kit for kit in kits if kit.is_lesser]
        if not preferred and allow_expert_for_common_materials:
            preferred = [kit for kit in kits if kit.is_expert or kit.is_perfect]
    elif mode in (
        SalvageMode.RareCraftingMaterials,
        SalvageMode.Prefix,
        SalvageMode.Suffix,
        SalvageMode.Inscription,
    ):
        preferred = [kit for kit in kits if kit.is_perfect]
        if not preferred:
            preferred = [kit for kit in kits if kit.is_expert]
    else:
        preferred = []
    return min(preferred, key=lambda kit: (kit.uses, kit.item_id)) if preferred else None


class _GroundItemPickup:
    """Shared BT item interaction: native click first, avoidance only on a stall."""

    def __init__(self) -> None:
        self.target_id = 0
        self.map_id: int | None = None
        self.best_distance: float | None = None
        self.progress_at: float | None = None
        self.last_click_at: float | None = None
        self.first_click_at = 0.0
        self.approach: BehaviorTree | None = None
        self.approach_deadline = 0.0
        self.recovery_attempted = False

    def _clear_approach(self) -> None:
        if self.approach is not None:
            self.approach.reset()
        self.approach = None
        self.approach_deadline = 0.0

    def reset(self) -> None:
        self._clear_approach()
        self.target_id = 0
        self.map_id = None
        self.best_distance = None
        self.progress_at = None
        self.last_click_at = None
        self.first_click_at = 0.0
        self.recovery_attempted = False

    def tick(self, agent_id: int, now: float, remaining_ms: int,
             interval_ms: int, log: bool = False) -> bool:
        """Return True only when a native interaction was dispatched."""
        from ...Map import Map
        from ..Checks import Checks
        from ...enums_src.GameData_enums import Range

        if not Checks.Map.MapValid() or Map.IsMapLoading() or not Agent.IsValid(agent_id):
            self.reset()
            return False
        map_id = Map.GetMapID()
        if self.map_id is not None and self.map_id != map_id:
            self.reset()
            return False
        if self.target_id != agent_id:
            self.reset()
            self.target_id = agent_id
            self.map_id = map_id

        # Observe native movement without replacing normal successful pickups.
        try:
            target_xy = Agent.GetXY(agent_id)
            distance = math.dist(Player.GetXY(), target_xy)
            if not math.isfinite(distance):
                raise ValueError("non-finite item distance")
        except Exception as exc:
            _log("GroundItemPickup", f"Cannot measure item distance: {exc}",
                 log=log, message_type=Console.MessageType.Warning)
            self._clear_approach()
            distance = None
            target_xy = None
            self.best_distance = None
            self.progress_at = None

        tolerance = max(80.0, float(Range.Touch.value))
        if distance is not None:
            if self.best_distance is None or distance < self.best_distance - 20.0:
                self.best_distance = distance
                self.progress_at = now

            if distance <= tolerance:
                self._clear_approach()
            elif (self.approach is None and not self.recovery_attempted
                  and self.last_click_at is not None and self.progress_at is not None
                  and now - max(self.progress_at, self.first_click_at) >= 1.5
                  and remaining_ms >= 1500 and target_xy is not None):
                # Reuse the official movement implementation, once per target.
                # Leave time for the native click to finish the pickup.
                from .movement import BTMovement

                budget_ms = min(4000, remaining_ms - 500)
                self.recovery_attempted = True
                self.approach_deadline = now + budget_ms / 1000.0
                self.approach = BTMovement.Move(
                    x=target_xy[0], y=target_xy[1], tolerance=tolerance,
                    timeout_ms=budget_ms, pause_on_combat=False,
                    flag_heroes_to_waypoint=False, avoid_obstacles=True,
                    avoid_gadgets=True, allow_strafe_recovery=False, log=log,
                )
                _log("GroundItemPickup", f"Native pickup stalled for {agent_id}; trying BT avoidance.", log=log)

        if self.approach is not None:
            if now < self.approach_deadline:
                result = self.approach.tick()
                if result == BehaviorTree.NodeState.RUNNING:
                    return False
            self._clear_approach()
            # Move may finish on a map transition; never interact in that case.
            if (not Checks.Map.MapValid() or Map.IsMapLoading()
                    or Map.GetMapID() != map_id or not Agent.IsValid(agent_id)):
                self.reset()
                return False
            # Whether avoidance succeeded or failed, resume the existing native pickup.

        if self.last_click_at is not None and now - self.last_click_at < max(0, interval_ms) / 1000.0:
            return False
        if self.last_click_at is None:
            self.first_click_at = now
        self.last_click_at = now
        Player.ChangeTarget(agent_id)
        Player.Interact(agent_id, False)
        return True


class BTItems:
    """
    Public BT helper group for inventory and item-management routines.

    Meta:
      Expose: true
      Audience: advanced
      Display: Items
      Purpose: Group public BT routines related to inventory item spawning, movement, destruction, and lookup.
      UserDescription: Built-in BT helper group for item and inventory routines.
      Notes: Public `PascalCase` methods in this class are discovery candidates when marked exposed.
    """
    BONUS_ITEM_MODELS = [
        ModelID.Bonus_Luminescent_Scepter.value,
        ModelID.Bonus_Nevermore_Flatbow.value,
        ModelID.Bonus_Rhinos_Charge.value,
        ModelID.Bonus_Serrated_Shield.value,
        ModelID.Bonus_Soul_Shrieker.value,
        ModelID.Bonus_Tigers_Roar.value,
        ModelID.Bonus_Wolfs_Favor.value,
        ModelID.Igneous_Summoning_Stone.value,
    ]

    @staticmethod
    def _resolve_model_id_value(modelID_or_encStr: int | str) -> int:
        if isinstance(modelID_or_encStr, str):
            return Agent.GetModelIDByEncString(modelID_or_encStr)
        return int(modelID_or_encStr)

    @staticmethod
    def EquipItemByModelID(modelID_or_encStr: int | str, aftercast_ms: int = 750, log: bool = False) -> BehaviorTree:
        """
        Build a tree that equips an item by its model ID.

        Meta:
          Expose: true
          Audience: beginner
          Display: Equip Item
          Purpose: Equip an item by its model ID.
          UserDescription: Use this when you want to equip a specific item from your inventory.
          Notes: Completes after a configurable aftercast delay to allow the inventory to update.
        """
        def _equip_item() -> BehaviorTree.NodeState:
            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            equipped_count = GLOBAL_CACHE.Inventory.GetModelCountInEquipped(resolved_model_id)
            inventory_count = GLOBAL_CACHE.Inventory.GetModelCount(resolved_model_id)
            _log(
                "EquipItemByModelID",
                (
                    f"Resolved model {modelID_or_encStr!r} -> {resolved_model_id}. "
                    f"inventory_count={inventory_count}, equipped_count={equipped_count}."
                ),
                log=log,
            )
            item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(resolved_model_id)
            if item_id == 0:
                _fail_log(
                    "EquipItemByModelID",
                    f"Item model {resolved_model_id} not found in inventory.",
                    Console.MessageType.Error,
                )
                return BehaviorTree.NodeState.FAILURE

            _log(
                "EquipItemByModelID",
                f"Equipping item_id={item_id} for model {resolved_model_id} on player {Player.GetAgentID()}.",
                log=log,
            )
            GLOBAL_CACHE.Inventory.EquipItem(item_id, Player.GetAgentID())
            _log(
                "EquipItemByModelID",
                f"Equip request sent for item_id={item_id}.",
                log=log,
            )
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"EquipItemByModelID({modelID_or_encStr})",
                action_fn=_equip_item,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def EquipInventoryBag(
        modelID_or_encStr: int | str,
        target_bag: int,
        timeout_ms: int = 2500,
        poll_interval_ms: int = 125,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that equips an inventory bag item into the requested bag slot.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Equip Inventory Bag
          Purpose: Equip an inventory bag item into a specific bag slot.
          UserDescription: Use this when you want to equip a belt pouch or bag from inventory into its container slot.
          Notes: Mirrors the bag-equip helper flow, including the backpack-slot fallback when native item use does not populate the target bag.
        """
        from ...Py4GWcorelib import Utils

        inventory_frame_hash = 291586130
        state = {
            "stage": "init",
            "resolved_model_id": 0,
            "item_id": 0,
            "native_deadline_ms": 0,
            "final_deadline_ms": 0,
            "next_check_ms": 0,
            "key_up_ms": 0,
        }

        def _reset_state() -> None:
            state["stage"] = "init"
            state["resolved_model_id"] = 0
            state["item_id"] = 0
            state["native_deadline_ms"] = 0
            state["final_deadline_ms"] = 0
            state["next_check_ms"] = 0
            state["key_up_ms"] = 0

        def _bag_is_populated() -> bool:
            target_container_item = GLOBAL_CACHE.Inventory.GetBagContainerItem(target_bag)
            target_bag_size = GLOBAL_CACHE.Inventory.GetBagSize(target_bag)
            return target_container_item != 0 or target_bag_size > 0

        def _get_backpack_slot_frame():
            return Frame.bag_slot(Bags.Backpack, 0)

        def _equip_inventory_bag(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            now = int(Utils.GetBaseTimestamp())

            if _bag_is_populated():
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            if state["stage"] == "init":
                resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
                item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(resolved_model_id)
                if item_id == 0:
                    _fail_log("EquipInventoryBag", f"Item model {resolved_model_id} not found in inventory.", Console.MessageType.Error)
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                GLOBAL_CACHE.Inventory.UseItem(item_id)
                state["stage"] = "wait_native"
                state["resolved_model_id"] = resolved_model_id
                state["item_id"] = item_id
                state["native_deadline_ms"] = now + min(timeout_ms, 250)
                state["final_deadline_ms"] = now + timeout_ms
                state["next_check_ms"] = now + poll_interval_ms
                node.blackboard["equip_inventory_bag_last_model_id"] = resolved_model_id
                node.blackboard["equip_inventory_bag_last_item_id"] = item_id
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "wait_native":
                if now < int(state["next_check_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                if now <= int(state["native_deadline_ms"]):
                    state["next_check_ms"] = now + poll_interval_ms
                    return BehaviorTree.NodeState.RUNNING

                if GLOBAL_CACHE.Inventory.MoveModelToBagSlot(int(state["resolved_model_id"]), Bags.Backpack, 0):
                    _log(
                        "EquipInventoryBag",
                        f"Native UseItem did not populate bag {target_bag}; trying backpack slot double-click fallback for model {int(state['resolved_model_id'])}.",
                        message_type=Console.MessageType.Warning,
                        log=log,
                    )
                    state["stage"] = "fallback_wait_before_open"
                    state["next_check_ms"] = now + poll_interval_ms
                else:
                    _log(
                        "EquipInventoryBag",
                        f"Fallback move to backpack slot 0 failed for model {int(state['resolved_model_id'])}.",
                        message_type=Console.MessageType.Warning,
                        log=log,
                    )
                    state["stage"] = "final_wait"
                    state["next_check_ms"] = now + poll_interval_ms

                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "fallback_wait_before_open":
                if now < int(state["next_check_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                if not GLOBAL_CACHE.Inventory.IsInventoryBagsOpen():
                    UIManager.Keydown(ControlAction.ControlAction_ToggleAllBags.value, 0)
                    state["stage"] = "fallback_toggle_bags_release"
                    state["key_up_ms"] = now + 75
                    return BehaviorTree.NodeState.RUNNING

                state["stage"] = "fallback_wait_before_double_click"
                state["next_check_ms"] = now + poll_interval_ms
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "fallback_toggle_bags_release":
                if now < int(state["key_up_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                UIManager.Keyup(ControlAction.ControlAction_ToggleAllBags.value, 0)
                state["stage"] = "fallback_wait_before_double_click"
                state["next_check_ms"] = now + poll_interval_ms
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "fallback_wait_before_double_click":
                if now < int(state["next_check_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                slot = _get_backpack_slot_frame()
                if not slot.is_usable:
                    _fail_log("EquipInventoryBag", "Frame does not exist for backpack slot 0.", Console.MessageType.Error)
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                slot.mouse_action(9)
                state["stage"] = "fallback_double_click_confirm"
                state["next_check_ms"] = now + 60
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "fallback_double_click_confirm":
                if now < int(state["next_check_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                slot = _get_backpack_slot_frame()
                if not slot.is_usable:
                    _fail_log("EquipInventoryBag", "Frame does not exist for backpack slot 0.", Console.MessageType.Error)
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                slot.mouse_click_action(9)
                state["stage"] = "final_wait"
                state["next_check_ms"] = now + 60
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "final_wait":
                if now < int(state["next_check_ms"]):
                    return BehaviorTree.NodeState.RUNNING

                if _bag_is_populated():
                    _reset_state()
                    return BehaviorTree.NodeState.SUCCESS

                if now <= int(state["final_deadline_ms"]):
                    state["next_check_ms"] = now + poll_interval_ms
                    return BehaviorTree.NodeState.RUNNING

                _fail_log(
                    "EquipInventoryBag",
                    (
                        f"Failed to equip model {int(state['resolved_model_id'])} item {int(state['item_id'])} into bag {target_bag} within {timeout_ms}ms. "
                        f"container_item={GLOBAL_CACHE.Inventory.GetBagContainerItem(target_bag)} "
                        f"size={GLOBAL_CACHE.Inventory.GetBagSize(target_bag)}."
                    ),
                    Console.MessageType.Error,
                )
                _reset_state()
                return BehaviorTree.NodeState.FAILURE

            _reset_state()
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name=f"EquipInventoryBag({modelID_or_encStr}, {target_bag})",
                condition_fn=_equip_inventory_bag,
            )
        )
        
    @staticmethod
    def IsItemInInventoryBags(modelID_or_encStr: int | str) -> BehaviorTree:
        def _is_item_in_inventory_bags() -> bool:
            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            return GLOBAL_CACHE.Inventory.GetModelCount(resolved_model_id) > 0

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name=f"IsItemInInventoryBags({modelID_or_encStr})",
                condition_fn=_is_item_in_inventory_bags,
            )
        )

    @staticmethod
    def IsItemEquipped(modelID_or_encStr: int | str) -> BehaviorTree:
        def _is_item_equipped() -> bool:
            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            return GLOBAL_CACHE.Inventory.GetModelCountInEquipped(resolved_model_id) > 0

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name=f"IsItemEquipped({modelID_or_encStr})",
                condition_fn=_is_item_equipped,
            )
        )

    @staticmethod
    def SpawnBonusItems(log: bool = False, aftercast_ms: int = 500) -> BehaviorTree:
        """
        Build a tree that issues the `/bonus` command to spawn bonus items.

        Meta:
          Expose: true
          Audience: beginner
          Display: Spawn Bonus Items
          Purpose: Spawn available bonus items through the `/bonus` command.
          UserDescription: Use this when you want bonus items to appear in inventory before other item routines run.
          Notes: Completes after a configurable aftercast delay to allow the inventory to update.
        """
        def _spawn_bonus_items():
            """
            Issue the `/bonus` command to spawn bonus inventory items.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Spawn Bonus Items Helper
              Purpose: Send the `/bonus` chat command for the enclosing item routine.
              UserDescription: Internal support routine.
              Notes: Returns success immediately after sending the command.
            """
            Player.SendChatCommand("bonus")
            _log("SpawnBonusItems", "Sent /bonus command.", message_type=Console.MessageType.Info, log=log)
            return BehaviorTree.NodeState.SUCCESS

        tree = BehaviorTree.ActionNode(
            name="SpawnBonusItems",
            action_fn=_spawn_bonus_items,
            aftercast_ms=aftercast_ms,
        )
        return BehaviorTree(tree)

    @staticmethod
    def DestroyItem(
        modelID_or_encStr: int | str,
        log: bool = False,
        required: bool = False,
        aftercast_ms: int = 600,
    ) -> BehaviorTree:
        """
        Build a tree that destroys the first inventory item matching a model id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Destroy Item
          Purpose: Destroy the first inventory item matching a model id.
          UserDescription: Use this when you want to remove a specific item model from inventory.
          Notes: Can be marked optional or required; required mode fails when the item is missing.
        """
        def _destroy_item():
            """
            Destroy the first inventory item matching the requested model id.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Destroy Item Helper
              Purpose: Perform the actual inventory lookup and destroy request for a single item model.
              UserDescription: Internal support routine.
              Notes: Required mode fails when the item is missing; optional mode succeeds quietly.
            """
            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(resolved_model_id)
            if item_id == 0:
                _fail_log(
                    "DestroyItem",
                    f"Item model {resolved_model_id} was not found in inventory for destruction.",
                    Console.MessageType.Warning if required else Console.MessageType.Info,
                )
                if required:
                    return BehaviorTree.NodeState.FAILURE
                return BehaviorTree.NodeState.SUCCESS

            GLOBAL_CACHE.Inventory.DestroyItem(item_id)
            _log(
                "DestroyItem",
                f"Queued destroy for item model {resolved_model_id} (item_id={item_id}).",
                message_type=Console.MessageType.Info,
                log=log,
            )
            return BehaviorTree.NodeState.SUCCESS

        tree = BehaviorTree.ActionNode(
            name="DestroyItem",
            action_fn=_destroy_item,
            aftercast_ms=aftercast_ms,
        )
        return BehaviorTree(tree)

    @staticmethod
    def DestroyBonusItems(
        exclude_list: list[int] | None = None,
        log: bool = False,
        aftercast_ms: int = 125,
    ) -> BehaviorTree:
        """
        Build a tree that destroys spawned bonus items except for excluded models.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Destroy Bonus Items
          Purpose: Destroy bonus item models while preserving any excluded models.
          UserDescription: Use this after spawning bonus items when you only want to keep selected bonus models.
          Notes: Runs a composed destroy pass over the known bonus item model list.
        """
        excluded_models = set(exclude_list or [
            ModelID.Igneous_Summoning_Stone.value,
        ])
        bonus_models_to_destroy = [
            model_id
            for model_id in BTItems.BONUS_ITEM_MODELS
            if model_id not in excluded_models
        ]

        return BTComposite.Sequence(
            BTPlayer.PrintMessageToConsole(
                source="DestroyBonusItems",
                message=f"Destroy pass starting for models: {bonus_models_to_destroy}",
            ),
            *[
                BTItems.DestroyItem(modelID_or_encStr=model_id, log=log, required=False, aftercast_ms=aftercast_ms)
                for model_id in bonus_models_to_destroy
            ],
            name="DestroyBonusItems",
        )

    @staticmethod
    def CustomizeWeapon(
        frame_label: str = "Merchant.CustomizeWeaponButton",
        aftercast_ms: int = 500,
    ) -> BehaviorTree:
        """
        Build a tree that clicks the merchant customize-weapon button by UI alias.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Customize Weapon
          Purpose: Click the customize-weapon button when the merchant window is open.
          UserDescription: Use this when you want to trigger weapon customization from an open merchant or crafter window.
          Notes: Resolves the target frame through the FrameTree alias table using the provided label.
        """
        def _click_customize_weapon() -> BehaviorTree.NodeState:
            try:
                frame = Frame.from_label(frame_label)
            except FrameKeyError:
                return BehaviorTree.NodeState.FAILURE
            if not frame.exists:
                return BehaviorTree.NodeState.FAILURE

            frame.click()
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"CustomizeWeapon({frame_label})",
                action_fn=_click_customize_weapon,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def DestroyItems(
        model_ids: list[int],
        log: bool = False,
        aftercast_ms: int = 100,
    ) -> BehaviorTree:
        """
        Build a tree that repeatedly destroys any inventory items matching a list of model ids.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Destroy Items
          Purpose: Destroy all matching inventory items across a list of model ids.
          UserDescription: Use this when you want to clear several item models from inventory over multiple ticks.
          Notes: Processes one matching item at a time and returns RUNNING between destroy attempts using the configured throttle.
        """
        from ...Py4GWcorelib import Utils

        models_to_destroy = [int(model_id) for model_id in model_ids]
        state = {
            "next_attempt_ms": 0,
        }

        def _destroy_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            """
            Process one pending destroy step from the configured model list.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Destroy Items Helper
              Purpose: Drive the repeated destroy loop for a list of model ids over multiple ticks.
              UserDescription: Internal support routine.
              Notes: Stores the last destroyed model and item ids on the blackboard and throttles repeated destroy attempts.
            """
            now = Utils.GetBaseTimestamp()
            if now < int(state["next_attempt_ms"]):
                return BehaviorTree.NodeState.RUNNING

            for model_id in models_to_destroy:
                item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
                if item_id == 0:
                    continue

                GLOBAL_CACHE.Inventory.DestroyItem(item_id)
                state["next_attempt_ms"] = int(now + aftercast_ms)
                node.blackboard["destroy_items_last_model_id"] = model_id
                node.blackboard["destroy_items_last_item_id"] = item_id
                _log(
                    "DestroyItems",
                    f"Queued destroy for item model {model_id} (item_id={item_id}).",
                    message_type=Console.MessageType.Info,
                    log=log,
                )
                return BehaviorTree.NodeState.RUNNING

            _log(
                "DestroyItems",
                f"Destroy pass completed for models: {models_to_destroy}",
                message_type=Console.MessageType.Info,
                log=log,
            )
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name="DestroyItems",
                condition_fn=_destroy_items,
            )
        )

    @staticmethod
    def WaitForAnyModelInInventory(
        model_ids: list[int],
        timeout_ms: int = 5000,
        throttle_interval_ms: int = 100,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that waits until any requested model id appears in inventory.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Wait For Any Model In Inventory
          Purpose: Wait until at least one of the requested model ids exists in inventory.
          UserDescription: Use this when a later step depends on any one of several item models being present.
          Notes: Uses a wait-until node with throttling and timeout support.
        """
        def _wait_for_any_model() -> BehaviorTree.NodeState:
            """
            Check whether any requested model id is currently present in inventory.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Wait For Any Model Helper
              Purpose: Probe inventory for the first available model among the requested ids.
              UserDescription: Internal support routine.
              Notes: Returns success as soon as any matching item is found and otherwise keeps the wait node running.
            """
            for model_id in model_ids:
                item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
                if item_id != 0:
                    _log("WaitForAnyModelInInventory", f"Detected inventory model {model_id} as item_id={item_id}.", message_type=Console.MessageType.Info, log=log)
                    return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name="WaitForAnyModelInInventory",
                condition_fn=_wait_for_any_model,
                throttle_interval_ms=throttle_interval_ms,
                timeout_ms=timeout_ms,
            )
        )

    @staticmethod
    def MoveModelToBagSlot(
        modelID_or_encStr: int | str,
        target_bag: int = 1,
        slot: int = 0,
        log: bool = False,
        required: bool = True,
        aftercast_ms: int = 250,
    ) -> BehaviorTree:
        """
        Build a tree that moves the first matching model id into a target bag slot.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Model To Bag Slot
          Purpose: Move an inventory item model into a specific bag and slot.
          UserDescription: Use this when you want a known model to be organized into a specific inventory location.
          Notes: Optional mode succeeds quietly on failure, while required mode fails and logs a warning.
        """
        def _move_model_to_bag_slot():
            """
            Move the first matching model id into the requested bag slot.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Move Model To Bag Slot Helper
              Purpose: Perform the actual inventory move request for the enclosing routine.
              UserDescription: Internal support routine.
              Notes: Required mode fails on move failure; optional mode succeeds quietly.
            """
            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            moved = GLOBAL_CACHE.Inventory.MoveModelToBagSlot(resolved_model_id, target_bag, slot)
            if not moved:
                if required:
                    _fail_log(
                        "MoveModelToBagSlot",
                        f"Failed to move model {resolved_model_id} to bag {target_bag} slot {slot}.",
                    )
                    return BehaviorTree.NodeState.FAILURE
                return BehaviorTree.NodeState.SUCCESS

            _log(
                "MoveModelToBagSlot",
                f"Moved model {resolved_model_id} to bag {target_bag} slot {slot}.",
                message_type=Console.MessageType.Info,
                log=log,
            )
            return BehaviorTree.NodeState.SUCCESS

        tree = BehaviorTree.ActionNode(
            name="MoveModelToBagSlot",
            action_fn=_move_model_to_bag_slot,
            aftercast_ms=aftercast_ms,
        )
        return BehaviorTree(tree)

    @staticmethod
    def GetItemNameByItemID(item_id: int) -> BehaviorTree:
        """
        Build a tree that requests and retrieves an item name by item id.

        Meta:
          Expose: true
          Audience: advanced
          Display: Get Item Name By Item ID
          Purpose: Request an item name and store the resolved name on the blackboard.
          UserDescription: Use this when you need the item name text for a known item id during tree execution.
          Notes: Stores the resolved name in `blackboard['result']` and waits up to 2000ms for the name to become ready.
        """
        def _request_item_name(node):
            """
            Request item-name resolution for the provided item id.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Request Item Name Helper
              Purpose: Dispatch the item-name request before the wait step begins.
              UserDescription: Internal support routine.
              Notes: Returns success immediately after sending the request.
            """
            GLOBAL_CACHE.Item.RequestName(item_id)
            return BehaviorTree.NodeState.SUCCESS

        def _check_item_name_ready(node):
            """
            Check whether the requested item name has been populated yet.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Check Item Name Ready Helper
              Purpose: Gate the repeater until the requested item name is available.
              UserDescription: Internal support routine.
              Notes: Returns failure while the item name is still pending so the repeater keeps waiting.
            """
            if not GLOBAL_CACHE.Item.IsNameReady(item_id):
                return BehaviorTree.NodeState.FAILURE
            return BehaviorTree.NodeState.SUCCESS

        def _get_item_name(node):
            """
            Read the resolved item name and store it on the blackboard.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Get Item Name Helper
              Purpose: Store the resolved item name in `blackboard['result']` for later steps.
              UserDescription: Internal support routine.
              Notes: Returns failure if the name is still empty after the ready check sequence.
            """
            name = ''
            if GLOBAL_CACHE.Item.IsNameReady(item_id):
                name = GLOBAL_CACHE.Item.GetName(item_id)

            node.blackboard["result"] = name
            return BehaviorTree.NodeState.SUCCESS if name else BehaviorTree.NodeState.FAILURE

        tree = BehaviorTree.SequenceNode(
            name="GetItemNameByItemIDRoot",
            children=[
                BehaviorTree.ActionNode(name="RequestItemName", action_fn=_request_item_name),
                BehaviorTree.RepeaterUntilSuccessNode(
                    name="WaitUntilItemNameReadyRepeater",
                    timeout_ms=2000,
                    child=BehaviorTree.SelectorNode(
                        name="WaitUntilItemNameReadySelector",
                        children=[
                            BehaviorTree.ConditionNode(name="CheckItemNameReady", condition_fn=_check_item_name_ready),
                            BehaviorTree.SequenceNode(
                                name="WaitForThrottle",
                                children=[
                                    BehaviorTree.WaitForTimeNode(name="Throttle100ms", duration_ms=100),
                                    BehaviorTree.FailerNode(name="FailToRepeat")
                                ]
                            ),
                        ]
                    )
                ),
                BehaviorTree.ActionNode(name="GetItemName", action_fn=_get_item_name)
            ]
        )
        return BehaviorTree(tree)

    @staticmethod
    def HasItemQuantity(model_id: int, quantity: int) -> BehaviorTree:
        """
        Build a tree that checks for at least a certain quantity of an item model in inventory.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Wait For Item Quantity
          Purpose: Check for at least a certain quantity of an item model in inventory.
          UserDescription: Use this when you want to check for a specific quantity of an item model before proceeding.
          Notes: Returns success if the requested quantity is met or exceeded, and failure otherwise.
        """
        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name=f"HasItemQuantity({model_id}, {quantity})",
                condition_fn=lambda: GLOBAL_CACHE.Inventory.GetModelCount(model_id) >= quantity,
            )
        )

    @staticmethod
    def SpawnAndDestroyBonusItems(exclude_list: list[int] | None = None, log: bool = False) -> BehaviorTree:
        """
        Build a tree that spawns bonus items and then destroys the unwanted ones.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Spawn And Destroy Bonus Items
          Purpose: Spawn available bonus items and immediately clean them up except for excluded models.
          UserDescription: Use this when you want a one-step bonus spawn and cleanup routine.
          Notes: Composes the existing spawn and destroy bonus item routines with a short settle delay.
        """
        from ..BehaviourTrees import BT

        return BT.Composite.Sequence(
            BT.Items.SpawnBonusItems(log=log),
            BT.Player.Wait(duration_ms=125, log=False),
            BT.Items.DestroyBonusItems(exclude_list=exclude_list, log=log),
            name="SpawnAndDestroyBonusItems",
        )

    @staticmethod
    def AddModelToLootWhitelist(model_id: int, aftercast_ms: int = 50) -> BehaviorTree:
        """
        Build a tree that adds a model id to the loot whitelist.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Add Model To Loot Whitelist
          Purpose: Add an item model id to the active loot whitelist.
          UserDescription: Use this when a routine should mark an item model as lootable before item collection starts.
          Notes: Returns success immediately after mutating the local loot configuration.
        """
        def _add_model_to_loot_whitelist() -> BehaviorTree.NodeState:
            LootFilters().add_model(model_id)
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"AddModelToLootWhitelist({model_id})",
                action_fn=_add_model_to_loot_whitelist,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def LootItems(distance: float, timeout_ms: int = 10000, aftercast_ms: int = 500) -> BehaviorTree:
        """
        Build a tree that loots nearby items until no loot remains, inventory fills, or timeout expires.
        Uses native pickup with shared, bounded obstacle-avoidance recovery if movement stalls.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Loot Items
          Purpose: Interact with nearby loot items using the active loot configuration.
          UserDescription: Use this when you want to perform a bounded nearby loot pass.
          Notes: Stops when no items remain, bags are full, or the timeout expires.
        """
        state = {
            "started_at": 0.0,
            "last_item_agent_id": 0,
            "claimed_item_agent_id": 0,
        }

        pickup = _GroundItemPickup()

        def _clear_claim() -> None:
            if state["claimed_item_agent_id"]:
                clear_loot_lock(int(state["claimed_item_agent_id"]))
                state["claimed_item_agent_id"] = 0

        def _reset() -> None:
            pickup.reset()
            _clear_claim()
            state["started_at"] = 0.0
            state["last_item_agent_id"] = 0

        def _loot_items() -> BehaviorTree.NodeState:
            if state["started_at"] == 0.0:
                state["started_at"] = time.monotonic()

            if GLOBAL_CACHE.Inventory.GetFreeSlotCount() <= 0:
                _reset()
                return BehaviorTree.NodeState.SUCCESS

            loot_array = LootFilters().GetLootArray(distance)
            if not loot_array:
                _reset()
                return BehaviorTree.NodeState.SUCCESS

            now = time.monotonic()
            remaining_ms = int(timeout_ms - (now - state["started_at"]) * 1000)
            if remaining_ms <= 0:
                _reset()
                return BehaviorTree.NodeState.SUCCESS

            item_agent_id = 0
            for candidate_item_id in loot_array:
                owner_id = Agent.GetItemAgentOwnerID(candidate_item_id)
                if owner_id == 0:
                    if post_loot_lock(candidate_item_id) < 0:
                        continue
                    if state["claimed_item_agent_id"] != candidate_item_id:
                        _clear_claim()
                    state["claimed_item_agent_id"] = candidate_item_id
                else:
                    _clear_claim()
                item_agent_id = candidate_item_id
                break
            if item_agent_id == 0:
                _reset()
                return BehaviorTree.NodeState.SUCCESS

            state["last_item_agent_id"] = item_agent_id
            pickup.tick(item_agent_id, now, remaining_ms, interval_ms=0)
            if not Agent.IsValid(item_agent_id) and state["claimed_item_agent_id"]:
                _clear_claim()
                pickup.reset()
            elif Agent.IsValid(item_agent_id):
                live_loot = LootFilters().GetLootArray(distance)
                if item_agent_id not in live_loot and state["claimed_item_agent_id"]:
                    _clear_claim()
                    pickup.reset()
            return BehaviorTree.NodeState.RUNNING

        class _LootActionNode(BehaviorTree.ActionNode):
            def reset(self) -> None:
                _reset()
                super().reset()

        return BehaviorTree(
            _LootActionNode(
                name="LootItems",
                action_fn=_loot_items,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def RestockItems(model_id: int, desired_quantity: int, allow_missing: bool = False) -> BehaviorTree:
        """
        Build a tree that restocks an inventory model from storage up to the requested quantity.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Restock Items
          Purpose: Withdraw a model from storage until the requested on-character quantity is met.
          UserDescription: Use this when a step needs a consumable or item restocked from storage before leaving outpost.
          Notes: Mirrors the original coroutine flow using native BT state: check, withdraw once, wait, then re-check.
        """
        from ...Py4GWcorelib import Utils

        state = {
            "started": False,
            "resume_ms": 0,
        }

        def _reset_state() -> None:
            state["started"] = False
            state["resume_ms"] = 0

        def _restock_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            now = int(Utils.GetBaseTimestamp())
            current_bags = int(GLOBAL_CACHE.Inventory.GetModelCount(model_id) or 0)
            desired = int(desired_quantity)

            if current_bags >= desired:
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            if not state["started"]:
                needed = desired - current_bags
                available = int(GLOBAL_CACHE.Inventory.GetModelCountInStorage(model_id) or 0)
                if needed <= 0:
                    _reset_state()
                    return BehaviorTree.NodeState.SUCCESS
                if available <= 0:
                    _reset_state()
                    return BehaviorTree.NodeState.SUCCESS if allow_missing else BehaviorTree.NodeState.FAILURE

                moved = bool(GLOBAL_CACHE.Inventory.WithdrawItemFromStorageByModelID(model_id, needed))
                if not moved:
                    fallback_amount = min(needed, available)
                    if fallback_amount > 0:
                        moved = bool(GLOBAL_CACHE.Inventory.WithdrawItemFromStorageByModelID(model_id, fallback_amount))
                    if not moved:
                        _reset_state()
                        return BehaviorTree.NodeState.SUCCESS if allow_missing else BehaviorTree.NodeState.FAILURE

                state["started"] = True
                state["resume_ms"] = now + 100
                node.blackboard["restock_items_last_model_id"] = int(model_id)
                node.blackboard["restock_items_last_requested_quantity"] = desired
                return BehaviorTree.NodeState.RUNNING

            if now < int(state["resume_ms"]):
                return BehaviorTree.NodeState.RUNNING

            final_bags = int(GLOBAL_CACHE.Inventory.GetModelCount(model_id) or 0)
            _reset_state()
            if final_bags >= desired:
                return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.SUCCESS if allow_missing else BehaviorTree.NodeState.FAILURE

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"RestockItems({model_id},{desired_quantity})",
                action_fn=_restock_items,
            )
        )

    @staticmethod
    def RestockItemsFromList(
        items: Sequence[tuple[int, int]],
        allow_missing: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that restocks multiple inventory models from storage up to their requested quantities.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Restock Items From List
          Purpose: Restock several models from storage in sequence using `(model_id, desired_quantity)` pairs.
          UserDescription: Use this when a step needs several consumables or items restocked before leaving outpost.
          Notes: Reuses the single-item restock routine for each list entry and preserves the same allow-missing behavior.
        """
        return BTComposite.Sequence(
            *[
                BTItems.RestockItems(
                    model_id=int(model_id),
                    desired_quantity=int(desired_quantity),
                    allow_missing=allow_missing,
                )
                for model_id, desired_quantity in items
            ],
            name="RestockItemsFromList",
        )

    @staticmethod
    def DepositModelToStorage(model_id: int, aftercast_ms: int = 350) -> BehaviorTree:
        """
        Build a tree that deposits all inventory items of a specific model into storage.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Deposit Model To Storage
          Purpose: Deposit all items matching a model id into Xunlai storage.
          UserDescription: Use this when you want to move one inventory model to storage.
          Notes: Repeats until no matching inventory item remains.
        """
        def _deposit_model_to_storage() -> BehaviorTree.NodeState:
            item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
            if item_id == 0:
                return BehaviorTree.NodeState.SUCCESS

            GLOBAL_CACHE.Inventory.DepositItemToStorage(item_id)
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"DepositModelToStorage({model_id})",
                action_fn=_deposit_model_to_storage,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def DepositGoldKeep(gold_amount_to_leave_on_character: int = 0, aftercast_ms: int = 350) -> BehaviorTree:
        """
        Build a tree that deposits character gold while preserving a requested amount on the character.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Deposit Gold Keep
          Purpose: Deposit as much gold as possible into storage while leaving a specified amount on the character.
          UserDescription: Use this when you want to clean up character gold without fully emptying it.
          Notes: Obeys storage cap and succeeds quietly when nothing needs to be deposited.
        """
        def _deposit_gold_keep() -> BehaviorTree.NodeState:
            gold_on_character = GLOBAL_CACHE.Inventory.GetGoldOnCharacter()
            gold_in_storage = GLOBAL_CACHE.Inventory.GetGoldInStorage()
            if gold_on_character <= gold_amount_to_leave_on_character:
                return BehaviorTree.NodeState.SUCCESS

            available_storage = max(0, 1_000_000 - gold_in_storage)
            gold_to_deposit = min(
                gold_on_character - gold_amount_to_leave_on_character,
                available_storage,
            )
            if gold_to_deposit <= 0:
                return BehaviorTree.NodeState.SUCCESS

            GLOBAL_CACHE.Inventory.DepositGold(gold_to_deposit)
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"DepositGoldKeep({gold_amount_to_leave_on_character})",
                action_fn=_deposit_gold_keep,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def EqualizeGold(
        target_gold: int,
        deposit_all: bool = True,
        log: bool = False,
        aftercast_ms: int = 150,
    ) -> BehaviorTree:
        """
        Build a tree that adjusts character gold toward a target amount by optionally depositing excess first and then withdrawing.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Withdraw Gold
          Purpose: Bring character gold toward a target amount while respecting storage availability and cap.
          UserDescription: Use this when a step needs a target amount of character gold before proceeding.
          Notes: Mirrors the existing yield helper flow: deposit excess if requested, wait, then withdraw toward target and wait again.
        """
        from ...Py4GWcorelib import Utils

        state = {
            "stage": "init",
            "resume_ms": 0,
        }

        def _reset_state() -> None:
            state["stage"] = "init"
            state["resume_ms"] = 0

        def _withdraw_gold() -> BehaviorTree.NodeState:
            now = int(Utils.GetBaseTimestamp())

            if state["stage"] == "wait_after_deposit":
                if now < int(state["resume_ms"]):
                    return BehaviorTree.NodeState.RUNNING
                state["stage"] = "withdraw"

            if state["stage"] == "wait_after_withdraw":
                if now < int(state["resume_ms"]):
                    return BehaviorTree.NodeState.RUNNING
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            gold_on_char = int(GLOBAL_CACHE.Inventory.GetGoldOnCharacter() or 0)

            if state["stage"] == "init":
                if deposit_all and gold_on_char > target_gold:
                    to_deposit = gold_on_char - int(target_gold)
                    gold_in_storage = int(GLOBAL_CACHE.Inventory.GetGoldInStorage() or 0)
                    available_space = max(0, 1_000_000 - gold_in_storage)
                    to_deposit = min(to_deposit, available_space)
                    if to_deposit > 0:
                        GLOBAL_CACHE.Inventory.DepositGold(to_deposit)
                        if log:
                            _log("WithdrawGold", f"Deposited {to_deposit} gold (excess).", message_type=Console.MessageType.Info, log=log)
                        state["stage"] = "wait_after_deposit"
                        state["resume_ms"] = now + max(0, int(aftercast_ms))
                        return BehaviorTree.NodeState.RUNNING
                state["stage"] = "withdraw"

            if state["stage"] == "withdraw":
                if gold_on_char < target_gold:
                    to_withdraw = int(target_gold) - gold_on_char
                    gold_in_storage = int(GLOBAL_CACHE.Inventory.GetGoldInStorage() or 0)
                    to_withdraw = min(to_withdraw, gold_in_storage)
                    if to_withdraw > 0:
                        GLOBAL_CACHE.Inventory.WithdrawGold(to_withdraw)
                        if log:
                            _log("WithdrawGold", f"Withdrew {to_withdraw} gold.", message_type=Console.MessageType.Info, log=log)
                        state["stage"] = "wait_after_withdraw"
                        state["resume_ms"] = now + max(0, int(aftercast_ms))
                        return BehaviorTree.NodeState.RUNNING
                    _fail_log("WithdrawGold", "Not enough gold in storage to reach target.")
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            _reset_state()
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"WithdrawGold({target_gold})",
                action_fn=_withdraw_gold,
            )
        )

    @staticmethod
    def BuyMaterial(
        model_id: int,
        rare_trader: bool = False,
        log: bool = False,
        aftercast_ms: int = 250,
    ) -> BehaviorTree:
        return BTItems.BuyMaterials(
            model_id=model_id,
            batches=1,
            rare_trader=rare_trader,
            log=log,
            aftercast_ms=aftercast_ms,
        )

    @staticmethod
    def BuyMaterials(
        model_id: int,
        batches: int = 1,
        rare_trader: bool = False,
        log: bool = False,
        aftercast_ms: int = 250,
    ) -> BehaviorTree:
        """
        Build a tree that buys one or more material-trader batches of the requested material.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Buy Materials
          Purpose: Buy one or more batches of a material from the currently open trader window.
          UserDescription: Use this when a material trader is already open and you need to buy a material multiple times.
          Notes: Mirrors the original helper flow: resolve the offered item, request a quote, wait for the quote, buy, wait for completion, then repeat for the requested batch count.
        """
        target_batches = max(0, int(batches))
        state = {
            "stage": "init",
            "item_id": 0,
            "remaining_batches": target_batches,
        }

        def _reset_state() -> None:
            state["stage"] = "init"
            state["item_id"] = 0
            state["remaining_batches"] = target_batches

        def _buy_material() -> BehaviorTree.NodeState:
            if state["remaining_batches"] <= 0:
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            if state["stage"] == "init":
                item_id = 0
                for candidate in GLOBAL_CACHE.Trading.Trader.GetOfferedItems():
                    if GLOBAL_CACHE.Item.GetModelID(candidate) == model_id:
                        item_id = candidate
                        break

                if item_id == 0:
                    _fail_log("BuyMaterial", f"Model {model_id} not sold here.")
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                state["item_id"] = item_id
                GLOBAL_CACHE.Trading.Trader.RequestQuote(item_id)
                state["stage"] = "wait_for_quote"
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "wait_for_quote":
                quoted_item_id = int(GLOBAL_CACHE.Trading.Trader.GetQuotedItemID() or 0)
                cost = int(GLOBAL_CACHE.Trading.Trader.GetQuotedValue() or -1)
                if quoted_item_id != int(state["item_id"]) or cost < 0:
                    return BehaviorTree.NodeState.RUNNING

                if cost == 0:
                    _fail_log("BuyMaterial", f"Item {state['item_id']} has no price.")
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                GLOBAL_CACHE.Trading.Trader.BuyItem(int(state["item_id"]), cost)
                state["stage"] = "wait_for_completion"
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "wait_for_completion":
                if not GLOBAL_CACHE.Trading.IsTransactionComplete():
                    return BehaviorTree.NodeState.RUNNING

                state["remaining_batches"] -= 1
                if log:
                    quantity = 1 if rare_trader else 10
                    _log(
                        "BuyMaterials",
                        f"Bought batch {target_batches - state['remaining_batches']}/{target_batches} for model {model_id} ({quantity} units).",
                        message_type=Console.MessageType.Success,
                        log=log,
                    )
                if state["remaining_batches"] <= 0:
                    _reset_state()
                    return BehaviorTree.NodeState.SUCCESS

                state["stage"] = "init"
                state["item_id"] = 0
                return BehaviorTree.NodeState.RUNNING

            _reset_state()
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"BuyMaterials({model_id}, {target_batches}, rare_trader={rare_trader})",
                action_fn=_buy_material,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def BuyMaterialsFromList(
        materials: list[tuple[int, int]],
        rare_trader: bool = False,
        log: bool = False,
        aftercast_ms: int = 125,
    ) -> BehaviorTree:
        """
        Build a tree that buys multiple materials from a list of `(model_id, batches)` entries.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Buy Materials From List
          Purpose: Buy several material batches from the currently open trader window.
          UserDescription: Use this when a material trader is already open and you want to buy a prepared list of materials and batch counts.
          Notes: Runs the existing single-material BT purchase routine sequentially for each entry in the provided list.
        """
        return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="BuyMaterialsFromList",
                children=[
                    BTItems.BuyMaterials(
                        model_id=model_id,
                        batches=batches,
                        rare_trader=rare_trader,
                        log=log,
                        aftercast_ms=aftercast_ms,
                    ).root
                    for model_id, batches in materials
                ],
            )
        )

    @staticmethod
    def BuyMerchantItem(
        model_id: int,
        quantity: int = 1,
        log: bool = False,
        aftercast_ms: int = 250,
    ) -> BehaviorTree:
        """
        Build a tree that buys one or more copies of a merchant item by model id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Buy Merchant Item
          Purpose: Buy one or more copies of a standard merchant item from the currently open merchant window.
          UserDescription: Use this when a merchant window is already open and you want to buy a specific item model a fixed number of times.
          Notes: Resolves the offered item once, buys at merchant price, then waits for each transaction to complete before the next purchase.
        """
        target_quantity = max(0, int(quantity))
        state = {
            "stage": "init",
            "item_id": 0,
            "remaining_quantity": target_quantity,
            "item_value": 0,
        }

        def _reset_state() -> None:
            state["stage"] = "init"
            state["item_id"] = 0
            state["remaining_quantity"] = target_quantity
            state["item_value"] = 0

        def _buy_merchant_item() -> BehaviorTree.NodeState:
            if state["remaining_quantity"] <= 0:
                _reset_state()
                return BehaviorTree.NodeState.SUCCESS

            if state["stage"] == "init":
                item_id = 0
                item_value = 0
                for candidate in GLOBAL_CACHE.Trading.Merchant.GetOfferedItems():
                    if GLOBAL_CACHE.Item.GetModelID(candidate) != model_id:
                        continue
                    item_id = candidate
                    item_value = int(GLOBAL_CACHE.Item.Properties.GetValue(candidate) or 0)
                    break

                if item_id == 0 or item_value <= 0:
                    _fail_log("BuyMerchantItem", f"Model {model_id} not sold here.")
                    _reset_state()
                    return BehaviorTree.NodeState.FAILURE

                state["item_id"] = item_id
                state["item_value"] = item_value
                GLOBAL_CACHE.Trading.Merchant.BuyItem(item_id, item_value * 2)
                state["stage"] = "wait_for_completion"
                return BehaviorTree.NodeState.RUNNING

            if state["stage"] == "wait_for_completion":
                if not GLOBAL_CACHE.Trading.IsTransactionComplete():
                    return BehaviorTree.NodeState.RUNNING

                state["remaining_quantity"] -= 1
                if log:
                    _log(
                        "BuyMerchantItem",
                        f"Bought {target_quantity - state['remaining_quantity']}/{target_quantity} of model {model_id}.",
                        message_type=Console.MessageType.Success,
                        log=log,
                    )
                if state["remaining_quantity"] <= 0:
                    _reset_state()
                    return BehaviorTree.NodeState.SUCCESS

                state["stage"] = "init"
                return BehaviorTree.NodeState.RUNNING

            _reset_state()
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"BuyMerchantItem({model_id}, {target_quantity})",
                action_fn=_buy_merchant_item,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def ExchangeCollectorItem(
        output_model_id: int,
        trade_model_ids: list[int],
        quantity_list: list[int],
        cost: int = 0,
        aftercast_ms: int = 250,
    ) -> BehaviorTree:
        """
        Build a tree that exchanges collector items based on the specified output model, trade models, and quantities.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Exchange Collector Item
          Purpose: Exchange collector items based on the specified output model, trade models, and quantities.
          UserDescription: Use this when you want to exchange collector items with specific models and quantities.
          Notes: Returns success if the exchange is successful, and failure otherwise.
        """
        def _exchange_item() -> BehaviorTree.NodeState:
            k = min(len(trade_model_ids), len(quantity_list))
            if k == 0:
                return BehaviorTree.NodeState.FAILURE

            requested_models = trade_model_ids[:k]
            requested_quantities = quantity_list[:k]

            offered_item_id = 0
            for candidate in GLOBAL_CACHE.Trading.Collector.GetOfferedItems():
                if GLOBAL_CACHE.Item.GetModelID(candidate) == output_model_id:
                    offered_item_id = candidate
                    break

            if offered_item_id == 0:
                return BehaviorTree.NodeState.FAILURE

            trade_item_ids: list[int] = []
            trade_item_quantities: list[int] = []

            for model_id, required_quantity in zip(requested_models, requested_quantities):
                remaining_quantity = int(required_quantity)

                for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
                    if item_id == 0:
                        continue
                    if GLOBAL_CACHE.Item.GetModelID(item_id) != model_id:
                        continue

                    item_quantity = int(GLOBAL_CACHE.Item.Properties.GetQuantity(item_id) or 1)
                    if item_quantity <= 0:
                        continue

                    used_quantity = min(item_quantity, remaining_quantity)
                    trade_item_ids.append(item_id)
                    trade_item_quantities.append(used_quantity)
                    remaining_quantity -= used_quantity

                    if remaining_quantity <= 0:
                        break

                if remaining_quantity > 0:
                    return BehaviorTree.NodeState.FAILURE

            GLOBAL_CACHE.Trading.Collector.ExchangeItem(
                offered_item_id,
                cost,
                trade_item_ids,
                trade_item_quantities,
            )
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"ExchangeCollectorItem({output_model_id})",
                action_fn=_exchange_item,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def CraftItem(
        output_model_id: int,
        cost: int,
        trade_model_ids: list[int],
        quantity_list: list[int],
        aftercast_ms: int = 500,
    ) -> BehaviorTree:
        """
        Build a tree that crafts an offered item using the requested trade materials and gold cost.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Craft Item
          Purpose: Craft an offered item through the crafter window.
          UserDescription: Use this when a crafter is already open and you want to craft a specific offered model.
          Notes: Resolves the offered item id and the input inventory item ids before dispatching the craft action.
        """
        def _craft_item() -> BehaviorTree.NodeState:
            k = min(len(trade_model_ids), len(quantity_list))
            if k == 0:
                return BehaviorTree.NodeState.FAILURE

            target_item_id = 0
            for offered_item_id in GLOBAL_CACHE.Trading.Merchant.GetOfferedItems():
                if GLOBAL_CACHE.Item.GetModelID(offered_item_id) == output_model_id:
                    target_item_id = offered_item_id
                    break
            if target_item_id == 0:
                return BehaviorTree.NodeState.FAILURE

            trade_item_ids: list[int] = []
            for model_id in trade_model_ids[:k]:
                item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
                if item_id == 0:
                    return BehaviorTree.NodeState.FAILURE
                trade_item_ids.append(item_id)

            GLOBAL_CACHE.Trading.Crafter.CraftItem(
                target_item_id,
                cost,
                trade_item_ids,
                quantity_list[:k],
            )
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"CraftItem({output_model_id})",
                action_fn=_craft_item,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def _collect_sellable_inventory_item_ids(exclude_models: list[int] | None = None) -> list[int]:
        excluded_models = set(exclude_models or [])
        sellable_item_ids: list[int] = []

        for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
            if item_id == 0:
                continue

            model_id = GLOBAL_CACHE.Item.GetModelID(item_id)
            if model_id in excluded_models:
                continue

            item_value = GLOBAL_CACHE.Item.Properties.GetValue(item_id)
            if item_value <= 0:
                continue

            sellable_item_ids.append(item_id)

        return sellable_item_ids
    
    @staticmethod
    def _collect_zero_value_inventory_item_ids(exclude_models: list[int] | None = None) -> list[int]:
        excluded_models = set(exclude_models or [])
        zero_value_item_ids: list[int] = []

        for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
            if item_id == 0:
                continue

            model_id = GLOBAL_CACHE.Item.GetModelID(item_id)
            if model_id in excluded_models:
                continue

            item_value = GLOBAL_CACHE.Item.Properties.GetValue(item_id)
            if item_value > 0:
                continue

            zero_value_item_ids.append(item_id)

        return zero_value_item_ids

    @staticmethod
    def NeedsInventoryCleanup(exclude_models: list[int] | None = None) -> BehaviorTree:
        def _needs_inventory_cleanup() -> bool:
            return bool(BTItems._collect_sellable_inventory_item_ids(exclude_models=exclude_models)) or bool(
                BTItems._collect_zero_value_inventory_item_ids(exclude_models=exclude_models)
            )

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name="NeedsInventoryCleanupExcluding",
                condition_fn=_needs_inventory_cleanup,
            )
        )

    @staticmethod
    def SellInventoryItems(
        exclude_models: list[int] | None = None,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that sells all inventory items with value greater than zero while excluding specified models.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Sell Inventory Items
          Purpose: Sell all inventory items with value greater than zero while excluding specified models.
          UserDescription: Use this when you want to clear out inventory space by selling items but want to keep certain models.
          Notes: Processes all eligible items in a single tick by queuing them up in the merchant action queue; logs the count of sold items if logging is enabled.
        """
        def _collect_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            sellable_item_ids = BTItems._collect_sellable_inventory_item_ids(exclude_models=exclude_models)
            node.blackboard["merchant_sell_item_ids"] = sellable_item_ids
            node.blackboard["merchant_sell_queued_count"] = 0

            if not sellable_item_ids:
                if log:
                    _log(
                        "SellInventoryItems",
                        "No eligible inventory items found to sell.",
                        message_type=Console.MessageType.Info,
                        log=True,
                    )
                return BehaviorTree.NodeState.SUCCESS

            if log:
                excluded_models_text = ", ".join(str(model_id) for model_id in sorted(set(exclude_models or []))) or "none"
                _log(
                    "SellInventoryItems",
                    f"Selling {len(sellable_item_ids)} inventory items. Excluded models: {excluded_models_text}.",
                    message_type=Console.MessageType.Info,
                    log=True,
                )

            return BehaviorTree.NodeState.SUCCESS

        def _queue_sell_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from Py4GWCoreLib.Py4GWcorelib import ActionQueueManager
            item_ids = list(node.blackboard.get("merchant_sell_item_ids", []))
            if not item_ids:
                node.blackboard["merchant_sell_queued_count"] = 0
                return BehaviorTree.NodeState.SUCCESS

            merchant_queue = ActionQueueManager()
            merchant_queue.ResetQueue("ACTION")

            queued_count = 0
            for item_id in item_ids:
                quantity = GLOBAL_CACHE.Item.Properties.GetQuantity(item_id)
                value = GLOBAL_CACHE.Item.Properties.GetValue(item_id)
                cost = quantity * value

                if quantity <= 0 or value <= 0:
                    continue

                merchant_queue.AddAction(
                    "ACTION",
                    GLOBAL_CACHE.Trading._merchant_instance.merchant_sell_item,
                    item_id,
                    cost,
                )
                queued_count += 1

            node.blackboard["merchant_sell_queued_count"] = queued_count
            return BehaviorTree.NodeState.SUCCESS

        def _wait_for_sell_queue_to_finish(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from Py4GWCoreLib.Py4GWcorelib import ActionQueueManager
            queued_count = int(node.blackboard.get("merchant_sell_queued_count", 0) or 0)
            if queued_count <= 0:
                return BehaviorTree.NodeState.SUCCESS

            if not ActionQueueManager().IsEmpty("ACTION"):
                return BehaviorTree.NodeState.RUNNING

            if log:
                _log(
                    "SellInventoryItems",
                    f"Sold {queued_count} inventory items through merchant queue.",
                    message_type=Console.MessageType.Info,
                    log=True,
                )
            return BehaviorTree.NodeState.SUCCESS

        tree = BehaviorTree.SequenceNode(
            name="SellInventoryItemsExcluding",
            children=[
                BehaviorTree.ActionNode(
                    name="CollectSellableInventoryItems",
                    action_fn=_collect_items,
                    aftercast_ms=0,
                ),
                BehaviorTree.ActionNode(
                    name="QueueMerchantSellItems",
                    action_fn=_queue_sell_items,
                    aftercast_ms=0,
                ),
                BehaviorTree.ActionNode(
                    name="WaitForMerchantSellQueue",
                    action_fn=_wait_for_sell_queue_to_finish,
                    aftercast_ms=0,
                ),
            ],
        )
        return BehaviorTree(tree)

    @staticmethod
    def DestroyZeroValueItems(
        exclude_models: list[int] | None = None,
        log: bool = False,
        aftercast_ms: int = 100,
    ) -> BehaviorTree:
        state = {
            "next_attempt_ms": 0,
        }

        def _collect_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            zero_value_item_ids = BTItems._collect_zero_value_inventory_item_ids(exclude_models=exclude_models)
            node.blackboard["zero_value_destroy_item_ids"] = zero_value_item_ids
            node.blackboard["zero_value_destroy_index"] = 0
            return BehaviorTree.NodeState.SUCCESS

        def _destroy_items(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from Py4GWCoreLib.Py4GWcorelib import Utils
            now = Utils.GetBaseTimestamp()
            if now < int(state["next_attempt_ms"]):
                return BehaviorTree.NodeState.RUNNING

            item_ids = list(node.blackboard.get("zero_value_destroy_item_ids", []))
            item_index = int(node.blackboard.get("zero_value_destroy_index", 0) or 0)
            if item_index >= len(item_ids):
                return BehaviorTree.NodeState.SUCCESS

            item_id = item_ids[item_index]
            model_id = GLOBAL_CACHE.Item.GetModelID(item_id)
            GLOBAL_CACHE.Inventory.DestroyItem(item_id)
            node.blackboard["zero_value_destroy_index"] = item_index + 1
            state["next_attempt_ms"] = int(now + aftercast_ms)

            if log:
                _log(
                    "DestroyZeroValueItems",
                    f"Queued destroy for zero-value item model {model_id} (item_id={item_id}).",
                    message_type=Console.MessageType.Info,
                    log=True,
                )

            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="DestroyZeroValueItemsExcluding",
                children=[
                    BehaviorTree.ActionNode(
                        name="CollectZeroValueItems",
                        action_fn=_collect_items,
                        aftercast_ms=0,
                    ),
                    BehaviorTree.ConditionNode(
                        name="DestroyZeroValueItems",
                        condition_fn=_destroy_items,
                    ),
                ],
            )
        )

    @staticmethod
    def IdentifyItem(
        item_id: int,
        id_kit_id: int | None = None,
        timeout_ms: int = 2000,
        aftercast_ms: int = 0,
    ) -> BehaviorTree.ActionNode:
        """
        Build an action node that identifies one inventory item and waits until the game reports it identified.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Identify Item
          Purpose: Identify one inventory item with an identification kit and confirm the result.
          UserDescription: Use this when you want a BT step that identifies one known item.
          Notes: Succeeds at once when the item is already identified or no longer in inventory. Uses id_kit_id when it is a usable kit, otherwise the first ID kit. Fails when no kit is available or the game does not confirm within timeout_ms.
        """
        state = {"fired_at": 0.0}

        def _identified_or_gone() -> bool:
            instance = Item.item_instance(item_id) if item_id > 0 else None
            if instance is None or int(instance.item_id) <= 0 or not instance.is_inventory_item:
                return True
            return bool(instance.is_identified)

        def _kit() -> int:
            kit_id = int(id_kit_id or 0)
            if kit_id > 0 and Item.Usage.IsIDKit(kit_id) and int(Item.Usage.GetUses(kit_id)) > 0:
                return kit_id
            return int(Inventory.GetFirstIDKit() or 0)

        def _identify(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if _identified_or_gone():
                state["fired_at"] = 0.0
                return BehaviorTree.NodeState.SUCCESS
            now = time.monotonic()
            if not state["fired_at"]:
                kit_id = _kit()
                if kit_id <= 0:
                    return BehaviorTree.NodeState.FAILURE
                Inventory.IdentifyItem(item_id, kit_id)
                state["fired_at"] = now
                return BehaviorTree.NodeState.RUNNING
            if (now - state["fired_at"]) * 1000 >= timeout_ms:
                state["fired_at"] = 0.0
                return BehaviorTree.NodeState.FAILURE
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree.ActionNode(name="Items.IdentifyItem", action_fn=_identify, aftercast_ms=aftercast_ms)

    @staticmethod
    def IdentifyInventoryItems(
        rarities: list[str] | None = None,
        slot_blacklist: list[tuple[int, int]] | None = None,
        per_item_delay_ms: int = 50,
        log: bool = False,
        item_ids: list[int] | None = None,
        per_item_timeout_ms: int = 2000,
    ) -> BehaviorTree:
        """
        Build a tree that identifies the given items, or every unidentified inventory item matching the rarity filter.

        Meta:
          Expose: true
          Audience: beginner
          Display: Identify Inventory Items
          Purpose: Identify a list of items, or every unidentified item currently in inventory bags.
          UserDescription: Use this when you want a BT step that runs a full identify pass with no manual item list.
          Notes: With item_ids it identifies exactly those items. Without it, auto-collects on first tick from Backpack + Belt Pouch + Bag 1 + Bag 2, defaulting to Blue/Purple/Gold when rarities is omitted. Runs Items.IdentifyItem per item; stops early when no ID kit is left. per_item_delay_ms throttles the packet rate to avoid anti-abuse disconnects.
        """
        active_rarities = set(rarities if rarities is not None else ["Blue", "Purple", "Gold"])
        run: dict[str, Any] = {"pending": None, "current": None, "next_at": 0.0, "identified": 0}

        def collect_unidentified_ids() -> list[int]:
            picked: list[int] = []
            seen: set[int] = set()
            for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
                if item_id in seen or item_id == 0:
                    continue
                seen.add(item_id)
                try:
                    inst = Item.item_instance(item_id)
                    if inst is None or not inst.is_inventory_item:
                        continue
                    if inst.is_identified:
                        continue
                    if inst.rarity.name not in active_rarities:
                        continue
                except Exception:
                    continue
                picked.append(item_id)
            return picked

        def _finish() -> BehaviorTree.NodeState:
            if log and run["identified"] > 0:
                _log("IdentifyInventoryItems", f"Identified {run['identified']} items.", log=True)
            run.update(pending=None, current=None, next_at=0.0, identified=0)
            return BehaviorTree.NodeState.SUCCESS

        def tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if run["pending"] is None:
                pending = list(dict.fromkeys(int(i) for i in item_ids)) if item_ids is not None else collect_unidentified_ids()
                if log and item_ids is None:
                    _log("IdentifyInventoryItems", f"Auto-collected {len(pending)} unidentified items.", log=True)
                run["pending"] = pending
            now = time.monotonic()
            current = cast(Optional[BehaviorTree.ActionNode], run["current"])
            if current is None:
                if now < run["next_at"]:
                    return BehaviorTree.NodeState.RUNNING
                pending = cast(list[int], run["pending"])
                if not pending:
                    return _finish()
                current = BTItems.IdentifyItem(pending.pop(0), timeout_ms=per_item_timeout_ms)
                run["current"] = current
            result = current.tick()
            if result == BehaviorTree.NodeState.RUNNING:
                return BehaviorTree.NodeState.RUNNING
            run["current"] = None
            run["next_at"] = now + max(0, per_item_delay_ms) / 1000.0
            if result == BehaviorTree.NodeState.SUCCESS:
                run["identified"] += 1
            elif int(Inventory.GetFirstIDKit() or 0) <= 0:
                _fail_log("IdentifyInventoryItems", "Out of ID kits.")
                return _finish()
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(name="IdentifyInventoryItems", action_fn=tick, aftercast_ms=0)
        )

    @staticmethod
    def IdentifyAndSalvageBySettings(
        identify: bool = True,
        salvage: bool = True,
        timeout_ms: int = 180000,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that has System Settings identify and then salvage the inventory now, and waits until both finish.

        Meta:
          Expose: true
          Audience: beginner
          Display: Identify And Salvage By Settings
          Purpose: Run the player's System Settings Identification and Salvage passes at this point of a routine.
          UserDescription: Use this when your bot should process its loot now; the player's settings decide what is identified, kept and salvaged.
          Notes: Identification runs first so Salvage sees the newly identified items. Applies the player's rarity toggles, filters, keep list, Bags scope, kit choice and item lease, and runs even when the automatic switches are off. Fails when a pass cannot start or both have not finished within timeout_ms.
        """
        steps = [name for name, wanted in (("Identification", identify), ("Salvage", salvage)) if wanted]
        run: dict[str, Any] = {"index": 0, "requested": False, "deadline": 0.0}

        def _controller(name: str) -> Any:
            if name == "Identification":
                from ...py4gwcorelib_src.system_settings.identification import get_controller as identification_controller

                return identification_controller()
            from ...py4gwcorelib_src.system_settings.salvage import get_controller as salvage_controller

            return salvage_controller()

        def _done(result: BehaviorTree.NodeState) -> BehaviorTree.NodeState:
            run.update(index=0, requested=False, deadline=0.0)
            return result

        def tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            now = time.monotonic()
            if not run["deadline"]:
                run["deadline"] = now + max(0, timeout_ms) / 1000.0
            while run["index"] < len(steps):
                name = steps[run["index"]]
                controller = _controller(name)
                if not run["requested"]:
                    if not controller.request_pass():
                        _fail_log("IdentifyAndSalvageBySettings", f"{name} pass could not start: {controller.status()}")
                        return _done(BehaviorTree.NodeState.FAILURE)
                    run["requested"] = True
                    _log("IdentifyAndSalvageBySettings", f"{name} pass requested.", log=log)
                    return BehaviorTree.NodeState.RUNNING
                if controller.is_pass_pending():
                    if now >= run["deadline"]:
                        _fail_log("IdentifyAndSalvageBySettings", f"{name} pass did not finish within {timeout_ms} ms.")
                        return _done(BehaviorTree.NodeState.FAILURE)
                    return BehaviorTree.NodeState.RUNNING
                _log("IdentifyAndSalvageBySettings", f"{name} pass finished.", log=log)
                run["index"] += 1
                run["requested"] = False
            return _done(BehaviorTree.NodeState.SUCCESS)

        return BehaviorTree(
            BehaviorTree.ActionNode(name="IdentifyAndSalvageBySettings", action_fn=tick, aftercast_ms=0)
        )

    class SavalvageProgress:
        def __init__(self, item_id: int, salvage_started_at: float, initial_qty: int, salvage_amount: int):
            self.item_id = item_id
            self.salvage_started_at = salvage_started_at
            self.initial_qty = initial_qty
            self.desired_qty = initial_qty - salvage_amount
            self.salvage_amount = salvage_amount
            self.confirm_clicked_at = 0.0
            self.salvaged_any = False

    @staticmethod
    def SalvageItem(
        item_id: int,
        salvage_mode: "SalvageMode | int" = 0,
        salvage_amount: Optional[int] = None,
        preferred_kit_id: Optional[int] = None,
        allow_expert_for_common_materials: bool = False,
        state_key: str = "_salvage_state",
        timeout_ms_per_item: int = 1500,
        aftercast_ms: int = 0,
        debug_enabled: bool = False,
    ):
        """
        Build an action node that salvages an item using the requested salvage mode and UI flow.

        Meta:
          Expose: true
          Audience: advanced
          Display: Salvage Item
          Purpose: Drive the salvage window workflow for a target item until the requested salvage completes or fails.
          UserDescription: Use this when you want a BT step that manages salvage UI and progress automatically for one item.
          Notes: Stores runtime state in the blackboard, supports expert or lesser kits, and returns running while the salvage flow is in progress.
        """
        lesser_kit_model_ids = (
            ModelID.Salvage_Kit,
            ModelID.Salvage_Kit_preSearing,
        )

        def _reset_state(node: BehaviorTree.Node):
            node.blackboard.pop(state_key, None)

        def _debug(message: str, msg_type: Any = PySystem.Console.MessageType.Info):
            if not debug_enabled:
                return
            PySystem.Console.Log("BTNodes.Items.SalvageItem", message, msg_type)

        expert_model_ids = (ModelID.Expert_Salvage_Kit, ModelID.Superior_Salvage_Kit)
        expert_checks = (Item.Usage.IsExpertSalvageKit,)
        upgrade_model_ids = (
            ModelID.Perfect_Salvage_Kit,
            ModelID.Expert_Salvage_Kit,
            ModelID.Superior_Salvage_Kit,
        )
        upgrade_checks = (Item.Usage.IsPerfectSalvageKit, Item.Usage.IsExpertSalvageKit)

        def _preferred_kit_fits(valid_model_ids: tuple[ModelID, ...], tier_checks: tuple[Callable[[int], bool], ...] = ()) -> bool:
            kit_id = int(preferred_kit_id or 0)
            if kit_id <= 0 or not Item.Usage.IsSalvageKit(kit_id) or int(Item.Usage.GetUses(kit_id)) <= 0:
                return False
            return kit_matches_tier(kit_id, int(Item.GetModelID(kit_id)), valid_model_ids, tier_checks)

        def _resolve_kit(mode: SalvageMode) -> int:
            if mode == SalvageMode.LesserCraftingMaterials:
                fits = _preferred_kit_fits(lesser_kit_model_ids) or (
                    allow_expert_for_common_materials and _preferred_kit_fits(expert_model_ids, expert_checks)
                )
            elif mode == SalvageMode.RareCraftingMaterials:
                fits = _preferred_kit_fits(expert_model_ids, expert_checks)
            else:
                fits = _preferred_kit_fits(upgrade_model_ids, upgrade_checks)
            if fits:
                return int(preferred_kit_id or 0)
            kit = select_salvage_kit(
                mode,
                [int(bag.value) for bag in INVENTORY_BAGS],
                allow_expert_for_common_materials=allow_expert_for_common_materials,
            )
            return kit.item_id if kit is not None else 0

        def _is_mod_salvaged(item: _SalvageTarget, mode: SalvageMode) -> bool:
            match mode:
                case SalvageMode.Prefix:
                    return int(Item.Mods.Slot.Prefix) not in item.upgrade_slots
                case SalvageMode.Suffix:
                    return int(Item.Mods.Slot.Suffix) not in item.upgrade_slots
                case SalvageMode.Inscription:
                    return int(Item.Mods.Slot.Inscription) not in item.upgrade_slots
            return False

        def _salvage(node: BehaviorTree.Node):
            if item_id is None or item_id <= 0:
                _debug(f"Invalid item_id={item_id}.")
                return BehaviorTree.NodeState.FAILURE

            try:
                mode = SalvageMode(int(salvage_mode))
            except Exception:
                mode = SalvageMode.NONE

            if mode == SalvageMode.NONE:
                _debug(f"Invalid salvage mode for item_id={item_id}: raw={salvage_mode!r}.")
                return BehaviorTree.NodeState.FAILURE

            state = node.blackboard.get(state_key)
            state = cast(BTItems.SavalvageProgress, state) if state else None
            item = _read_salvage_target(item_id)

            if state and item_id != state.item_id:
                _debug(f"State item mismatch: requested={item_id}, state_item={state.item_id}.")
                return BehaviorTree.NodeState.SUCCESS
            if item is None:
                _debug(f"Item {item_id} no longer exists.")
                return BehaviorTree.NodeState.SUCCESS
            if not item.is_salvageable:
                _debug(f"Item {item.item_id} is no longer salvageable.")
                return BehaviorTree.NodeState.SUCCESS
            if not item.is_inventory_item:
                _debug(f"Item {item.item_id} is no longer in inventory.")
                return BehaviorTree.NodeState.SUCCESS
            if _is_mod_salvaged(item, mode):
                _debug(f"Requested salvage mode {mode.name} already resolved for item {item.item_id}.")
                return BehaviorTree.NodeState.SUCCESS

            if state is None:
                state = BTItems.SavalvageProgress(
                    item_id=item.item_id,
                    salvage_started_at=0.0,
                    initial_qty=item.quantity,
                    salvage_amount=min(item.quantity, salvage_amount if salvage_amount else item.quantity),
                )
                node.blackboard[state_key] = state
                _debug(
                    f"Initialized salvage state for item={item.item_id} mode={mode.name} "
                    f"qty={item.quantity} desired_qty={state.desired_qty} timeout_ms={timeout_ms_per_item}."
                )

            now = time.monotonic()
            if Inventory.GetFreeSlotCount() <= 0:
                _debug(f"Cannot salvage item {item.item_id}: no free inventory slots.", PySystem.Console.MessageType.Warning)
                return BehaviorTree.NodeState.FAILURE

            if not state.salvage_started_at:
                kit_id = _resolve_kit(mode)
                kit_model = int(Item.GetModelID(kit_id)) if kit_id > 0 else 0
                if kit_id <= 0 or (
                    kit_model in lesser_kit_model_ids
                    and (item.rarity > Rarity.White and not item.is_identified)
                ):
                    _debug(
                        f"Failed to resolve valid salvage kit for item={item.item_id} mode={mode.name}. "
                        f"kit_id={kit_id} kit_model={kit_model or 'None'} "
                        f"item_rarity={item.rarity.name} item_identified={item.is_identified}.",
                        PySystem.Console.MessageType.Warning,
                    )
                    return BehaviorTree.NodeState.FAILURE

                _debug(
                    f"Starting salvage item={item.item_id} mode={mode.name} kit_id={kit_id} "
                    f"kit_model={kit_model} item_qty={item.quantity} "
                    f"preferred_kit_id={preferred_kit_id or 0}."
                )
                if not enqueue_salvage_request(kit_id, item_id):
                    _debug(
                        f"Failed to dispatch native salvage binding for item={item.item_id} kit={kit_id}.",
                        PySystem.Console.MessageType.Warning,
                    )
                    return BehaviorTree.NodeState.FAILURE
                state.salvage_started_at = now
                return BehaviorTree.NodeState.RUNNING

            if _salvage_confirm_popup_open():
                _debug(f"Salvage confirm popup open for item={item.item_id}.")
                if _confirm_salvage_popup():
                    state.confirm_clicked_at = now
                    _debug(f"Confirmed salvage popup for item={item.item_id}.")
                    return BehaviorTree.NodeState.RUNNING

            if SalvageOptionsWindow.IsOpen():
                _debug(f"Salvage choice window open for item={item.item_id}, selecting mode={mode.name}.")
                if SalvageOptionsWindow.SelectAndConfirmOption(mode):
                    state.confirm_clicked_at = now
                    _debug(f"Selected salvage option {mode.name} for item={item.item_id}.")
                    return BehaviorTree.NodeState.RUNNING
                _debug(
                    f"Failed to select salvage option {mode.name} for item={item.item_id}; cancelling.",
                    PySystem.Console.MessageType.Warning,
                )
                SalvageOptionsWindow.Cancel()
                return BehaviorTree.NodeState.FAILURE

            inventory_instance: Any = Inventory.inventory_instance()
            try:
                is_salvaging = bool(inventory_instance.IsSalvaging())
            except Exception:
                is_salvaging = False
            try:
                transaction_done = bool(inventory_instance.IsSalvageTransactionDone())
            except Exception:
                transaction_done = False

            if transaction_done:
                _debug(f"Salvage transaction done for item={item.item_id}; calling FinishSalvage().")
                try:
                    inventory_instance.FinishSalvage()
                except Exception as exc:
                    _debug(f"FinishSalvage failed for item={item.item_id}: {exc!r}.", PySystem.Console.MessageType.Warning)
                    return BehaviorTree.NodeState.FAILURE
                state.confirm_clicked_at = now
                return BehaviorTree.NodeState.RUNNING

            current_qty = item.quantity
            initial_qty = state.initial_qty
            desired_qty = state.desired_qty
            confirm_clicked_at = state.confirm_clicked_at
            qty_changed = current_qty < initial_qty
            item_gone = not item.is_inventory_item
            mod_salvaged = _is_mod_salvaged(item, mode)
            windows_closed_after_confirm = (
                confirm_clicked_at > 0.0
                and not AnySalvageWindow.IsOpen()
                and not is_salvaging
                and (now - confirm_clicked_at) >= 0.20
            )

            if not item_gone and item.is_stackable and qty_changed and current_qty > desired_qty:
                _debug(
                    f"Partial salvage item={item.item_id}: initial_qty={initial_qty}, current_qty={current_qty}, "
                    f"desired_qty={desired_qty}. Restarting for remaining quantity."
                )
                state.salvage_started_at = 0.0
                state.initial_qty = item.quantity
                return BehaviorTree.NodeState.RUNNING

            if qty_changed or item_gone or windows_closed_after_confirm or mod_salvaged:
                _debug(
                    f"Salvage complete item={item.item_id} mode={mode.name} "
                    f"qty_changed={qty_changed} item_gone={item_gone} "
                    f"windows_closed_after_confirm={windows_closed_after_confirm} mod_salvaged={mod_salvaged} "
                    f"initial_qty={initial_qty} current_qty={current_qty} desired_qty={desired_qty}."
                )
                return BehaviorTree.NodeState.SUCCESS

            if (now - float(state.salvage_started_at)) * 1000 >= timeout_ms_per_item:
                _debug(
                    f"Timeout item={item.item_id} mode={mode.name} after {timeout_ms_per_item} ms. "
                    f"initial_qty={initial_qty} current_qty={current_qty} desired_qty={desired_qty} "
                    f"confirm_clicked_at={confirm_clicked_at:.3f} "
                    f"inventory_state={{is_salvaging:{is_salvaging}, transaction_done:{transaction_done}}} "
                    f"windows={{options:{SalvageOptionsWindow.IsOpen()}, "
                    f"lesser_confirm:{LesserSalvageWindow.IsOpen()}, "
                    f"materials_dialog:{SalvageMaterialsDialog.IsOpen()}, "
                    f"materials_confirm:{SalvageConfirmationPopup.IsOpen()}, "
                    f"expert_unidentified:{ExpertSalvageUnidentifiedWindow.IsOpen()}}} "
                    f"free_slots={Inventory.GetFreeSlotCount()}.",
                    PySystem.Console.MessageType.Warning,
                )
                node.blackboard.pop(state_key, None)
                return BehaviorTree.NodeState.FAILURE

            _debug(
                f"Waiting item={item.item_id} mode={mode.name} "
                f"elapsed_ms={int((now - float(state.salvage_started_at)) * 1000)} "
                f"initial_qty={initial_qty} current_qty={current_qty} desired_qty={desired_qty} "
                f"confirm_clicked_at={confirm_clicked_at:.3f} "
                f"is_salvaging={is_salvaging} transaction_done={transaction_done}."
            )
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree.ActionNode(
            name="Items.SalvageItems",
            action_fn=_salvage,
            aftercast_ms=aftercast_ms,
        )

    @staticmethod
    def SalvageInventoryItems(
        rarities: list[str] | None = None,
        slot_blacklist: list[tuple[int, int]] | None = None,
        per_item_delay_ms: int = 100,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that salvages every salvageable inventory item matching the rarity filter.

        Meta:
          Expose: true
          Audience: beginner
          Display: Salvage Inventory Items
          Purpose: Salvage every salvageable item currently in inventory bags.
          UserDescription: Use this when you want a BT step that runs a full salvage pass with no manual item list.
          Notes: Auto-collects on first tick and skips items that are not identified (except whites). Handles the Purple/Gold materials confirmation dialog automatically. per_item_delay_ms throttles the packet rate to avoid anti-abuse disconnects.
        """
        active_rarities = set(rarities if rarities is not None else ["White", "Blue", "Purple", "Gold"])
        state = _GeneratorState()

        def collect_salvageable_ids() -> list[int]:
            from ...Item import Item
            picked: list[int] = []
            seen: set[int] = set()
            for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
                if item_id in seen or item_id == 0:
                    continue
                seen.add(item_id)
                try:
                    inst = Item.item_instance(item_id)
                    if inst is None or not inst.is_inventory_item:
                        continue
                    if inst.is_salvage_kit or inst.is_id_kit:
                        continue
                    if not inst.is_salvageable:
                        continue
                    rarity_name = inst.rarity.name
                    if rarity_name not in active_rarities:
                        continue
                    if rarity_name != "White" and not inst.is_identified:
                        continue
                except Exception:
                    continue
                picked.append(item_id)
            return picked

        def tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from ..yield_src.items import Items as YieldItems
            if state.gen is None:
                item_ids = collect_salvageable_ids()
                if log:
                    _log("SalvageInventoryItems", f"Auto-collected {len(item_ids)} salvageable items.", log=True)
                if not item_ids:
                    return BehaviorTree.NodeState.SUCCESS
                state.gen = YieldItems.SalvageItemsAndVerify(item_ids, log=log, per_item_delay_ms=per_item_delay_ms)
            try:
                next(state.gen)
                return BehaviorTree.NodeState.RUNNING
            except StopIteration:
                state.gen = None
                return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(name="SalvageInventoryItems", action_fn=tick, aftercast_ms=0)
        )

    @staticmethod
    def PickupGroundItemByModelID(
        model_ids: int | Sequence[int],
        max_distance: float = 5_000.0,
        timeout_ms: int = 15_000,
        allow_unassigned: bool = True,
        interaction_interval_ms: int = 500,
        aftercast_ms: int = 100,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Pick up the nearest ground item matching one of the supplied model IDs.

        Uses the shared BT ground-item interaction, with native pickup first
        and bounded obstacle avoidance recovery if the native approach stalls.

        Meta:
        Expose: true
        Audience: intermediate
        Display: Pickup Ground Item By Model ID
        Purpose: Find and pick up a specific nearby ground item by model ID.
        UserDescription: Use this for bundles, torches, quest objects, or other
        ground items that should be picked up by the local account.
        Notes: Does not use LootConfig, multibox loot, or shared loot locks.
        """
        accepted_model_ids = (
            {int(model_ids)}
            if isinstance(model_ids, int)
            else {
                int(model_id)
                for model_id in model_ids
            }
        )

        state = {
            "started_at": 0.0,
            "target_agent_id": 0,
            "interacted": False,
        }

        pickup = _GroundItemPickup()

        def _trace(message: str) -> None:
            if log:
                ConsoleLog(
                    "PickupGroundItemByModelID",
                    message,
                    log=True,
                )

        def _reset() -> None:
            state["started_at"] = 0.0
            state["target_agent_id"] = 0
            pickup.reset()
            state["interacted"] = False

        def _item_exists(agent_id: int) -> bool:
            if agent_id <= 0:
                return False

            try:
                return bool(
                    Agent.GetItemAgentByID(agent_id)
                )
            except Exception:
                return False

        def _find_nearest_matching_item() -> int:
            local_player_id = int(
                Player.GetAgentID() or 0
            )

            item_agents = AgentArray.GetItemArray()
            item_agents = AgentArray.Filter.ByDistance(
                item_agents,
                Player.GetXY(),
                float(max_distance),
            )
            item_agents = AgentArray.Sort.ByDistance(
                item_agents,
                Player.GetXY(),
            )

            for candidate in item_agents:
                agent_id = int(candidate)

                if not _item_exists(agent_id):
                    continue

                try:
                    owner_id = int(
                        Agent.GetItemAgentOwnerID(
                            agent_id
                        )
                        or 0
                    )
                except Exception:
                    owner_id = 0

                if owner_id != local_player_id:
                    if not (
                        allow_unassigned
                        and owner_id == 0
                    ):
                        continue

                try:
                    item_id = int(
                        Agent.GetItemAgentItemID(
                            agent_id
                        )
                        or 0
                    )
                except Exception:
                    continue

                if item_id <= 0:
                    continue

                try:
                    model_id = int(
                        GLOBAL_CACHE.Item.GetModelID(
                            item_id
                        )
                        or 0
                    )
                except Exception:
                    continue

                if model_id in accepted_model_ids:
                    return agent_id

            return 0

        def _pickup_item() -> BehaviorTree.NodeState:
            now = time.monotonic()

            if not accepted_model_ids:
                _reset()
                return BehaviorTree.NodeState.FAILURE

            if state["started_at"] <= 0.0:
                state["started_at"] = now

            if (
                now - float(state["started_at"])
            ) * 1000.0 >= max(
                1,
                int(timeout_ms),
            ):
                _trace(
                    "Timed out while trying to pick up the item."
                )
                _reset()
                return BehaviorTree.NodeState.FAILURE

            target_agent_id = int(
                state["target_agent_id"]
            )

            if target_agent_id > 0:
                if not _item_exists(target_agent_id):
                    if state["interacted"]:
                        _trace(
                            "Ground item disappeared after interaction."
                        )
                        _reset()
                        return BehaviorTree.NodeState.SUCCESS

                    state["target_agent_id"] = 0
                    pickup.reset()
                    return BehaviorTree.NodeState.RUNNING

            if target_agent_id <= 0:
                target_agent_id = (
                    _find_nearest_matching_item()
                )

                if target_agent_id <= 0:
                    return BehaviorTree.NodeState.RUNNING

                state["target_agent_id"] = (
                    target_agent_id
                )
                state["interacted"] = False

                _trace(
                    f"Found item agent "
                    f"{target_agent_id}."
                )

            remaining_ms = int(max(1, int(timeout_ms)) - (now - float(state["started_at"])) * 1000.0)
            if pickup.tick(target_agent_id, now, remaining_ms, interaction_interval_ms, log):
                if not state["interacted"]:
                    _trace(f"Interacting with item agent {target_agent_id}.")
                state["interacted"] = True

            return BehaviorTree.NodeState.RUNNING

        class _PickupActionNode(BehaviorTree.ActionNode):
            def reset(self) -> None:
                _reset()
                super().reset()

        return BehaviorTree(
            _PickupActionNode(
                name="PickupGroundItemByModelID",
                action_fn=_pickup_item,
                aftercast_ms=aftercast_ms,
            )
        )
