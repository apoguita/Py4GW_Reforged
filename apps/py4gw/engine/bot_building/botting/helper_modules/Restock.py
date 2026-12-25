"""Withdraw consumables from storage."""

from typing import TYPE_CHECKING

from py4gw.engine.game_data.consumables import CONSET_MODELS
from py4gw.engine.game_data.consumables import PCON_RESTOCK_MODELS
from py4gw.engine.game_data.consumables import SUMMONING_STONE_MODELS

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers
    
from typing import TYPE_CHECKING
from typing import Any
from typing import Generator

from py4gw.engine.game_data.model_enums import ModelID

from .decorators import _yield_step


#region RESTOCK
class _Restock:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        self._Events = parent.Events

    def _restock_summoning_stones_impl(self, quantity: int = 250):
        """Internal generator for summoning stone restock (safe to yield from)."""
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        legionnaire_model = ModelID.Legionnaire_Summoning_Crystal.value
        legionnaire_before = GLOBAL_CACHE.Inventory.GetModelCount(legionnaire_model)
        legionnaire_full = yield from self._restock_item(legionnaire_model, quantity)
        legionnaire_after = GLOBAL_CACHE.Inventory.GetModelCount(legionnaire_model)

        # Legionnaire has priority: stop if we have any legionnaire stones at all.
        if legionnaire_after > 0:
            return

        summon_models = (ModelID.Tengu_Summon.value, ModelID.Igneous_Summoning_Stone.value, *SUMMONING_STONE_MODELS)
        for model_id in summon_models:
            result = yield from self._restock_item(model_id, quantity)
            if result:
                break
            yield
    
    def _restock_item(self, model_id: int, desired_quantity: int) -> Generator[Any, Any, bool]:
        from py4gw.engine.bot_building.Routines import Routines
        result = yield from Routines.Yield.Items.RestockItems(model_id, desired_quantity)
        if not result:
            yield
            return False
        yield
        return True
    
    @_yield_step(label="RestockBirthdayCupcake", counter_key="RESTOCK_BIRTHDAY_CUPCAKE")   
    def restock_birthday_cupcake (self):
        if self._config.upkeep.birthday_cupcake.is_active():
            qty = self._config.upkeep.birthday_cupcake.get("restock_quantity")
            yield from self._restock_item(ModelID.Birthday_Cupcake.value, qty)

    @_yield_step(label="RestockBCandyApple", counter_key="RESTOCK_CANDY_APPLE")   
    def restock_candy_apple (self):
        if self._config.upkeep.candy_apple.is_active():
            qty = self._config.upkeep.candy_apple.get("restock_quantity")
            yield from self._restock_item(ModelID.Candy_Apple.value, qty)

    @_yield_step(label="RestockHoneycomb", counter_key="RESTOCK_HONEYCOMB")
    def restock_honeycomb(self):
        if (self._config.upkeep.honeycomb.is_active() or
            self._config.upkeep.morale.is_active()):
            qty = self._config.upkeep.honeycomb.get("restock_quantity")
            yield from self._restock_item(ModelID.Honeycomb.value, qty)
             

    @_yield_step(label="RestockWarSupplies", counter_key="RESTOCK_WAR_SUPPLIES")
    def restock_war_supplies(self):
        if self._config.upkeep.war_supplies.is_active():
            qty = self._config.upkeep.war_supplies.get("restock_quantity")
            yield from self._restock_item(ModelID.War_Supplies.value, qty)

    @_yield_step(label="RestockEssenceOfCelerity", counter_key="RESTOCK_ESSENCE_OF_CELERITY")
    def restock_essence_of_celerity(self):
        if self._config.upkeep.essence_of_celerity.is_active():
            qty = self._config.upkeep.essence_of_celerity.get("restock_quantity")
            yield from self._restock_item(ModelID.Essence_Of_Celerity.value, qty)

    @_yield_step(label="RestockGrailOfMight", counter_key="RESTOCK_GRAIL_OF_MIGHT")
    def restock_grail_of_might(self):
        if self._config.upkeep.grail_of_might.is_active():
            qty = self._config.upkeep.grail_of_might.get("restock_quantity")
            yield from self._restock_item(ModelID.Grail_Of_Might.value, qty)

    @_yield_step(label="RestockArmorOfSalvation", counter_key="RESTOCK_ARMOR_OF_SALVATION")
    def restock_armor_of_salvation(self):
        if self._config.upkeep.armor_of_salvation.is_active():
            qty = self._config.upkeep.armor_of_salvation.get("restock_quantity")
            yield from self._restock_item(ModelID.Armor_Of_Salvation.value, qty)

    @_yield_step(label="RestockGoldenEgg", counter_key="RESTOCK_GOLDEN_EGG")
    def restock_golden_egg(self):
        if self._config.upkeep.golden_egg.is_active():
            qty = self._config.upkeep.golden_egg.get("restock_quantity")
            yield from self._restock_item(ModelID.Golden_Egg.value, qty)

    @_yield_step(label="RestockCandyCorn", counter_key="RESTOCK_CANDY_CORN")
    def restock_candy_corn(self):
        if self._config.upkeep.candy_corn.is_active():
            qty = self._config.upkeep.candy_corn.get("restock_quantity")
            yield from self._restock_item(ModelID.Candy_Corn.value, qty)

    @_yield_step(label="RestockSliceOfPumpkinPie", counter_key="RESTOCK_SLICE_OF_PUMPKIN_PIE")
    def restock_slice_of_pumpkin_pie(self):
        if self._config.upkeep.slice_of_pumpkin_pie.is_active():
            qty = self._config.upkeep.slice_of_pumpkin_pie.get("restock_quantity")
            yield from self._restock_item(ModelID.Slice_Of_Pumpkin_Pie.value, qty)

    @_yield_step(label="RestockDrakeKabob", counter_key="RESTOCK_DRAKE_KABOB")
    def restock_drake_kabob(self):
        if self._config.upkeep.drake_kabob.is_active():
            qty = self._config.upkeep.drake_kabob.get("restock_quantity")
            yield from self._restock_item(ModelID.Drake_Kabob.value, qty)

    @_yield_step(label="RestockBowlOfSkalefinSoup", counter_key="RESTOCK_BOWL_OF_SKALEFIN_SOUP")
    def restock_bowl_of_skalefin_soup(self):
        if self._config.upkeep.bowl_of_skalefin_soup.is_active():
            qty = self._config.upkeep.bowl_of_skalefin_soup.get("restock_quantity")
            yield from self._restock_item(ModelID.Bowl_Of_Skalefin_Soup.value, qty)

    @_yield_step(label="RestockPahnaiSalad", counter_key="RESTOCK_PAHNAI_SALAD")
    def restock_pahnai_salad(self):
        if self._config.upkeep.pahnai_salad.is_active():
            qty = self._config.upkeep.pahnai_salad.get("restock_quantity")
            yield from self._restock_item(ModelID.Pahnai_Salad.value, qty)

    @_yield_step(label="RestockCitySpeed", counter_key="RESTOCK_CITY_SPEED")
    def restock_city_speed(self, quantity: int = 250):
        """Restock city speed items — tries each item in CITY_SPEED_ITEMS order, stops at first successful restock."""
        if not self._config.upkeep.city_speed.is_active():
            return
        from py4gw.engine.bot_building.Routines import Routines
        for model in Routines.Yield.Upkeepers.CITY_SPEED_ITEMS:
            model_id = model.value if hasattr(model, "value") else int(model)
            result = yield from self._restock_item(model_id, quantity)
            if result:
                break
            yield

    @_yield_step(label="RestockSummoningStones", counter_key="RESTOCK_SUMMONING_STONES")
    def restock_summoning_stones(self, quantity: int = 250):
        """Restock summoning stones in priority order, stops at first successful restock."""
        yield from self._restock_summoning_stones_impl(quantity)

    @_yield_step(label="RestockConsetPconsSummoningStonesCitySpeed", counter_key="RESTOCK_CONSET_PCONS_SUMMON_STONES_CITY_SPEED")
    def restock_conset_pcons_summoning_stones_city_speed(self, quantity: int = 250):
        """Restock conset, pcons, summoning stones, and city speed boost items."""
        for model_id in (*CONSET_MODELS, *PCON_RESTOCK_MODELS):
            yield from self._restock_item(model_id, quantity)

        yield from self._restock_summoning_stones_impl(quantity)

        from py4gw.engine.bot_building.Routines import Routines
        for model in Routines.Yield.Upkeepers.CITY_SPEED_ITEMS:
            model_id = model.value if hasattr(model, "value") else int(model)
            result = yield from self._restock_item(model_id, quantity)
            if result:
                break
            yield

    @_yield_step(label="ForceRestockItem", counter_key="FORCE_RESTOCK_ITEM")
    def force_restock_item(self, model_id: int, quantity: int):
        """Restock unconditionally — bypasses upkeep config is_active check."""
        yield from self._restock_item(model_id, quantity)
