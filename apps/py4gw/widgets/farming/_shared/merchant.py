"""Merchant visits of the solo farmers: sell materials and buy kits."""

from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.ItemArray import ItemArray
from py4gw.engine.game_data.item_enums import Bags
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


def sell_non_essential_mats():
    MERCHABLE_CRAFTING_MATERIALS_MODEL_ID = [
        ModelID.Wood_Plank,
        ModelID.Scale,
        ModelID.Tanned_Hide_Square,
        ModelID.Bolt_Of_Cloth,
        ModelID.Granite_Slab,
        ModelID.Chitin_Fragment,
    ]
    bag_list = ItemArray.CreateBagList(Bags.Backpack, Bags.BeltPouch, Bags.Bag1, Bags.Bag2)
    all_items = ItemArray.GetItemArray(bag_list)
    item_ids_to_sell = []

    for item_id in all_items:
        if GLOBAL_CACHE.Item.GetModelID(item_id) in MERCHABLE_CRAFTING_MATERIALS_MODEL_ID:
            item_ids_to_sell.append(item_id)

    yield from Routines.Yield.Merchant.SellItems(item_ids_to_sell)


def buy_id_kits(custom_amount=1):
    yield from Routines.Yield.wait(1500)
    kits_in_inv = GLOBAL_CACHE.Inventory.GetModelCount(ModelID.Identification_Kit)
    sup_kits_in_inv = GLOBAL_CACHE.Inventory.GetModelCount(ModelID.Superior_Identification_Kit)
    if (kits_in_inv + sup_kits_in_inv) < custom_amount:
        kits_needed = custom_amount - (kits_in_inv + sup_kits_in_inv)
        yield from Routines.Yield.Merchant.BuyIDKits(kits_needed)


def buy_salvage_kits(custom_amount=10):
    yield from Routines.Yield.wait(1500)
    kits_in_inv = GLOBAL_CACHE.Inventory.GetModelCount(ModelID.Salvage_Kit)
    if kits_in_inv < custom_amount:
        kits_needed = custom_amount - kits_in_inv
        yield from Routines.Yield.Merchant.BuySalvageKits(kits_needed)
