"""Shared inventory/bags item monitor for Colorize and item operations.

The default scan remains the four normal inventory bags for Colorize. Callers performing an item
operation can pass the explicit Bags scope, including equipment, materials, and Xunlai tabs. There
is deliberately no legacy special ``I`` mode and no nested frame-prefix search here; the current
FrameTree exposes direct accessors for each supported window.
"""

import time
from collections.abc import Iterable
from dataclasses import dataclass

import PyInventory

from py4gw.engine.game.frame_tree.frame import Frame
from py4gw.engine.game.Item import Item
from py4gw.engine.game.UIManager import UIManager
from py4gw.engine.game.UIManager import XunlaiStorageWindow
from py4gw.engine.game_data.item_enums import INVENTORY_BAGS
from py4gw.engine.game_data.item_enums import INVENTORY_WITH_EQUIPMENT_BAGS
from py4gw.engine.game_data.item_enums import Bags
from py4gw.engine.game_data.ui_enums import WindowID


@dataclass
class InventorySlot:
    item_id: int
    rarity: str
    bag: Bags
    slot: int
    is_id_kit: bool = False
    is_salvage_kit: bool = False
    bag_frame: Frame | None = None
    inventory_frame: Frame | None = None


class InventoryMonitor:
    def __init__(self, refresh_interval: float = 0.25) -> None:
        self._refresh_interval = float(refresh_interval)
        self._last_scan = 0.0
        self._last_visibility: tuple[bool, bool, bool] | None = None
        self._last_bags: tuple[int, ...] | None = None
        self._cached: list[InventorySlot] = []

    def scan(self, bags: Iterable[Bags] = INVENTORY_BAGS, force: bool = False) -> list[InventorySlot]:
        requested_bags = tuple(bags)
        bag_ids = tuple(int(bag.value) for bag in requested_bags)
        bags_visible = bool(UIManager.IsWindowVisible(WindowID.WindowID_InventoryBags))
        inventory_visible = bool(UIManager.IsWindowVisible(WindowID.WindowID_Inventory))
        storage_visible = bool(XunlaiStorageWindow.IsOpen())
        active_storage_bag = XunlaiStorageWindow.GetActiveTabBag() if storage_visible else None
        visibility = (bags_visible, inventory_visible, storage_visible)
        now = time.monotonic()
        if (not force
                and (now - self._last_scan) < self._refresh_interval
                and visibility == self._last_visibility
                and bag_ids == self._last_bags):
            return self._cached
        self._last_scan = now
        self._last_visibility = visibility
        self._last_bags = bag_ids
        output: list[InventorySlot] = []
        for bag in requested_bags:
            try:
                bag_instance = PyInventory.Bag(int(bag.value), bag.name)
                for item in bag_instance.GetItems() or []:
                    item_id = int(item.get("item_id", 0) if isinstance(item, dict) else item.item_id)
                    if not item_id:
                        continue
                    item_instance = Item.item_instance(item_id)
                    if item_instance is None:
                        continue
                    _, rarity = Item.Rarity.GetRarity(item_id)
                    slot = int(item.get("slot", -1) if isinstance(item, dict) else item.slot)
                    bag_frame = None
                    inventory_frame = None
                    if bag in INVENTORY_WITH_EQUIPMENT_BAGS:
                        bag_frame = Frame.bag_slot(bag, slot) if bags_visible else None
                        if bag in INVENTORY_WITH_EQUIPMENT_BAGS and inventory_visible:
                            inventory_frame = Frame.inventory_bag_slot(bag, slot)
                    elif storage_visible and bag == active_storage_bag:
                        if bag == Bags.MaterialStorage:
                            bag_frame = Frame.material_slot(slot, max_tabs=XunlaiStorageWindow.MAX_TABS,
                                                            raw_slot=True)
                        else:
                            bag_frame = Frame.storage_slot(bag, slot)
                    output.append(InventorySlot(
                        item_id=item_id,
                        rarity=rarity,
                        bag=bag,
                        slot=slot,
                        is_id_kit=bool(item_instance.is_id_kit),
                        is_salvage_kit=bool(item_instance.is_salvage_kit),
                        bag_frame=bag_frame if bag_frame and bag_frame.is_usable else None,
                        inventory_frame=inventory_frame if inventory_frame and inventory_frame.is_usable else None,
                    ))
            except Exception:
                continue
        self._cached = output
        return self._cached

    def hovered_slot(self, bags: Iterable[Bags] = INVENTORY_BAGS) -> InventorySlot | None:
        """Return the visible slot beneath the mouse from this monitor's own snapshot."""
        for entry in self.scan(bags):
            for frame in (entry.bag_frame, entry.inventory_frame):
                if frame is not None and frame.is_mouse_over():
                    return entry
        return None
