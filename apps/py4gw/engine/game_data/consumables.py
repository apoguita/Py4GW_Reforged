"""The items bots use to stay strong: consets, food (PCons) and summoning stones, and the effect each gives.

`property_name` is the name `bot.Properties` uses. Import these lists instead of typing them out again.
"""

from __future__ import annotations

from typing import NamedTuple

from py4gw.engine.game_data.model_enums import ModelID


class Consumable(NamedTuple):
    property_name: str
    model_id: int
    effect_name: str


CONSET: tuple[Consumable, ...] = (
    Consumable("essence_of_celerity", ModelID.Essence_Of_Celerity.value, "Essence_of_Celerity_item_effect"),
    Consumable("grail_of_might", ModelID.Grail_Of_Might.value, "Grail_of_Might_item_effect"),
    Consumable("armor_of_salvation", ModelID.Armor_Of_Salvation.value, "Armor_of_Salvation_item_effect"),
)

PCONS: tuple[Consumable, ...] = (
    Consumable("birthday_cupcake", ModelID.Birthday_Cupcake.value, "Birthday_Cupcake_skill"),
    Consumable("golden_egg", ModelID.Golden_Egg.value, "Golden_Egg_skill"),
    Consumable("candy_corn", ModelID.Candy_Corn.value, "Candy_Corn_skill"),
    Consumable("candy_apple", ModelID.Candy_Apple.value, "Candy_Apple_skill"),
    Consumable("slice_of_pumpkin_pie", ModelID.Slice_Of_Pumpkin_Pie.value, "Pie_Induced_Ecstasy"),
    Consumable("drake_kabob", ModelID.Drake_Kabob.value, "Drake_Skin"),
    Consumable("bowl_of_skalefin_soup", ModelID.Bowl_Of_Skalefin_Soup.value, "Skale_Vigor"),
    Consumable("pahnai_salad", ModelID.Pahnai_Salad.value, "Pahnai_Salad_item_effect"),
    Consumable("war_supplies", ModelID.War_Supplies.value, "Well_Supplied"),
)

ROCK_CANDIES: tuple[Consumable, ...] = (
    Consumable("blue_rock_candy", ModelID.Blue_Rock_Candy.value, "Blue_Rock_Candy_Rush"),
    Consumable("green_rock_candy", ModelID.Green_Rock_Candy.value, "Green_Rock_Candy_Rush"),
    Consumable("red_rock_candy", ModelID.Red_Rock_Candy.value, "Red_Rock_Candy_Rush"),
)

CONSET_MODELS: tuple[int, ...] = tuple(item.model_id for item in CONSET)
PCON_MODELS: tuple[int, ...] = tuple(item.model_id for item in PCONS)
# What "restock PCons" fetches: the food, plus morale and resurrection items that give no lasting effect.
PCON_RESTOCK_MODELS: tuple[int, ...] = (
    *PCON_MODELS,
    ModelID.Honeycomb.value,
    ModelID.Scroll_Of_Resurrection.value,
)

# Any order will do. Bots try the Legionnaire crystal first, then the Igneous stone while under level 20.
SUMMONING_STONE_MODELS: tuple[int, ...] = (
    ModelID.Amber_Summon.value,
    ModelID.Arctic_Summon.value,
    ModelID.Automaton_Summon.value,
    ModelID.Celestial_Summon.value,
    ModelID.Chitinous_Summon.value,
    ModelID.Demonic_Summon.value,
    ModelID.Fossilized_Summon.value,
    ModelID.Frosty_Summon.value,
    ModelID.Gelatinous_Summon.value,
    ModelID.Ghastly_Summon.value,
    ModelID.Imperial_Guard_Summon.value,
    ModelID.Jadeite_Summon.value,
    ModelID.Merchant_Summon.value,
    ModelID.Mischievous_Summon.value,
    ModelID.Mysterious_Summon.value,
    ModelID.Mystical_Summon.value,
    ModelID.Shining_Blade_Summon.value,
    ModelID.Tengu_Summon.value,
    ModelID.Zaishen_Summon.value,
)

CONSUMABLE_MODELID_TO_EFFECT_NAME: dict[int, str] = {
    item.model_id: item.effect_name for item in (*CONSET, *PCONS, *ROCK_CANDIES)
}
