"""The coroutines behind `bot.Merchant`."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers
    
from typing import TYPE_CHECKING
from typing import Any
from typing import Generator
from typing import List

from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.game.frame_tree.frame import Frame
from py4gw.engine.game.frame_tree.frame_ids import FrameId
from py4gw.engine.game_data.model_enums import ModelID

from .decorators import _yield_step


#region MERCHANT
class _Merchant:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        self._Events = parent.Events
        self.MERCHANT_FRAME = 3613855137  # Hash for "MerchantFrame"
        
    def _offers(self, model_id: int) -> bool:
        from py4gw.engine.game.Item import Item
        from py4gw.engine.game.Merchant import Trading
        return any(Item.GetModelID(item_id) == model_id for item_id in Trading.Trader.GetOfferedItems())

    def _is_merchant(self) -> bool:
        return self._offers(ModelID.Salvage_Kit.value)

    def _is_material_trader(self) -> bool:
        return self._offers(ModelID.Wood_Plank.value)

    def _is_rare_material_trader(self) -> bool:
        return self._offers(ModelID.Glob_Of_Ectoplasm.value)

    def _is_rune_trader(self) -> bool:
        return self._offers(ModelID.Rune_Of_Superior_Vigor.value)

    def _is_scroll_trader(self) -> bool:
        return self._offers(ModelID.Scroll_Of_Berserkers_Insight.value)

    def _is_dye_trader(self) -> bool:
        return self._offers(ModelID.Vial_Of_Dye.value) and not self._is_material_trader()

    def _get_merchant_minimum_quantity(self) -> int:
        required_quantity = 10 #if is_material_trader else 1
        if not self._is_material_trader():
            required_quantity = 1
            
        return required_quantity
    
    def _merchant_frame_exists(self) -> bool:
        merchant_frame_id = Frame(FrameId.Merchant)
        merchant_frame_exists = merchant_frame_id.exists
        return merchant_frame_exists
    
    def _get_materials_to_sell(self) -> List[int]:
        from py4gw.engine.game.ItemArray import ItemArray
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        bags_to_check = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
        bag_item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bags_to_check)
        materials_to_sell = ItemArray.Filter.ByCondition(bag_item_array, lambda item_id: GLOBAL_CACHE.Item.Type.IsMaterial(item_id))
        return materials_to_sell
    
    def _count_stacks_of_model(self, model_id: int) -> int:
        from py4gw.engine.game.Item import Item
        from py4gw.engine.game.ItemArray import ItemArray
        bags_to_check = ItemArray.CreateBagList(1, 2, 3, 4)
        item_array = ItemArray.GetItemArray(bags_to_check)

        # Filter items by the given model_id
        matching_items = ItemArray.Filter.ByCondition(
            item_array,
            lambda item_id: Item.GetModelID(item_id) == model_id
        )

        # Return the number of stacks found (full or partial)
        return len(matching_items)

    def _buy_item(self, model_id: int, desired_quantity: int) -> Generator[Any, Any, None]:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE

        if self._merchant_frame_exists(): # and self._is_merchant(): 
            offered_items = GLOBAL_CACHE.Trading.Merchant.GetOfferedItems()
            for item in offered_items:
                item_model = GLOBAL_CACHE.Item.GetModelID(item)
                if item_model == model_id:
                    value = GLOBAL_CACHE.Item.Properties.GetValue(item) * 2
                    bought = 0
                    while bought < desired_quantity:
                        GLOBAL_CACHE.Trading.Merchant.BuyItem(item, value)
                        bought += 1
                        yield from Routines.Yield.wait(75)  # wait between purchases
                    break
                
    def _sell_item(self, item_id: int, quantity: int) -> Generator[Any, Any, None]:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE

        if self._merchant_frame_exists(): # and self._is_merchant(): 
            value = GLOBAL_CACHE.Item.Properties.GetValue(item_id)
            sold = 0
            while sold < quantity:
                GLOBAL_CACHE.Trading.Merchant.SellItem(item_id, value)
                sold += 1
                yield from Routines.Yield.wait(75)  # wait between sales
                

                
    @_yield_step(label="SellMaterialsToMerchant", counter_key="SELL_MATERIALS_TO_MERCHANT")
    def sell_materials_to_merchant(self) -> Generator[Any, Any, None]:
        from py4gw.engine.bot_building.Routines import Routines
        if self._merchant_frame_exists(): # and self._is_merchant():    
            yield from Routines.Yield.Merchant.SellItems(self._get_materials_to_sell(), log=False)
        else:
            ConsoleLog("SellMaterialsToMerchant", "Merchant window is not open.", Console.MessageType.Error)
            self._Events.on_unmanaged_fail()
            return


    @_yield_step(label="RestockIdentificationKits", counter_key="RESTOCK_IDENTIFICATION_KITS")
    def restock_identification_kits(self):
        if self._config.upkeep.identify_kits.is_active():
            qty = self._config.upkeep.identify_kits.get("restock_quantity")
            current_stacks = self._count_stacks_of_model(ModelID.Superior_Identification_Kit.value)
            needed_stacks = max(0, qty - current_stacks)
            if needed_stacks > 0:
                yield from self._buy_item(ModelID.Superior_Identification_Kit.value, needed_stacks)

    @_yield_step(label="RestockSalvageKits", counter_key="RESTOCK_SALVAGE_KITS")
    def restock_salvage_kits(self):
        if self._config.upkeep.salvage_kits.is_active():
            qty = self._config.upkeep.salvage_kits.get("restock_quantity")
            current_stacks = self._count_stacks_of_model(ModelID.Salvage_Kit.value)
            needed_stacks = max(0, qty - current_stacks)
            if needed_stacks > 0:
                yield from self._buy_item(ModelID.Salvage_Kit.value, needed_stacks)
                
    @_yield_step(label="BuyItem", counter_key="BUY_ITEM")
    def buy_item(self, model_id: int, quantity: int) -> Generator[Any, Any, None]:
        yield from self._buy_item(model_id, quantity)
        
    @_yield_step(label="SellItem", counter_key="SELL_ITEM")
    def sell_item(self, item_id: int, quantity: int) -> Generator[Any, Any, None]:
        yield from self._sell_item(item_id, quantity)
        
