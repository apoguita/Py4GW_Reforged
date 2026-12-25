"""What the solo farmers pick up, identify and salvage, and storing the materials."""

from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Item import Item
from py4gw.engine.game.ItemArray import ItemArray
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.item_enums import Bags
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.inventory.AutoInventoryHandler import AutoInventoryHandler

INI_PATH = "Inventory/InventoryPlus"  # path to save ini key
INI_FILENAME = "InventoryPlus.ini"  # ini file name
VIABLE_LOOT = {
    # Coin
    ModelID.Gold_Coins,
    # Materials
    ModelID.Bone,
    ModelID.Plant_Fiber,
    ModelID.Pile_Of_Glittering_Dust,
    ModelID.Feather,
    # Materials from Farms
    ModelID.Abnormal_Seed,
    ModelID.Feathered_Crest,
    ModelID.Shadowy_Remnants,
    # Alcohol Pts
    ModelID.Bottle_Of_Rice_Wine,
    ModelID.Bottle_Of_Vabbian_Wine,
    ModelID.Dwarven_Ale,
    ModelID.Eggnog,
    # ModelID.Hard_Apple_Cider,
    ModelID.Hunters_Ale,
    ModelID.Shamrock_Ale,
    ModelID.Witchs_Brew,
    ModelID.Zehtukas_Jug,
    ModelID.Aged_Dwarven_Ale,
    ModelID.Bottle_Of_Grog,
    ModelID.Krytan_Brandy,
    ModelID.Spiked_Eggnog,
    # Dye
    ModelID.Vial_Of_Dye,
    # Commonish Rare Materials
    ModelID.Monstrous_Claw,
    ModelID.Monstrous_Eye,
    # Lockpick
    ModelID.Lockpick,
    # Halloween
    ModelID.Candy_Apple,
    ModelID.Pumpkin_Cookie,
    ModelID.Candy_Corn,
    ModelID.Squash_Serum,
    ModelID.Trick_Or_Treat_Bag,
    ModelID.Vial_Of_Absinthe,
    ModelID.Witchs_Brew,
    # Sweet Treat
    ModelID.Slice_Of_Pumpkin_Pie,
    ModelID.Candy_Cane_Shard,
    ModelID.Fruitcake,
    ModelID.Snowman_Summoner,
    ModelID.Frosty_Tonic,
}


def is_valid_item(item_id):
    if not Agent.IsValid(item_id):
        return False
    player_agent_id = Player.GetAgentID()
    owner_id = Agent.GetItemAgentOwnerID(item_id)
    if (owner_id == player_agent_id) or (owner_id == 0):
        return True
    return False


def get_valid_loot_array(viable_loot=VIABLE_LOOT, loot_salvagables=False):
    loot_array = AgentArray.GetItemArray()
    loot_array = AgentArray.Filter.ByDistance(loot_array, Player.GetXY(), Range.Spellcast.value * 3.00)

    agent_array = AgentArray.GetItemArray()

    item_array_model = AgentArray.Filter.ByCondition(
        agent_array, lambda agent_id: Item.GetModelID(Agent.GetItemAgentItemID(agent_id)) in viable_loot
    )

    item_array_salv = []
    if loot_salvagables:
        item_array_salv = AgentArray.Filter.ByCondition(
            agent_array, lambda agent_id: Item.Usage.IsSalvageable(Agent.GetItemAgentItemID(agent_id))
        )

    item_array = list(set(item_array_model + item_array_salv))
    item_array = AgentArray.Sort.ByDistance(item_array, Player.GetXY())

    # return item_array
    filtered_agent_ids = []
    for agent_id in loot_array[:]:  # Iterate over a copy to avoid modifying while iterating
        item_id = Agent.GetItemAgentItemID(agent_id)
        item_id = item_id
        model_id = Item.GetModelID(item_id)
        if model_id in viable_loot and is_valid_item(agent_id):
            # Black and White Dyes
            if (
                model_id == ModelID.Vial_Of_Dye
                and (GLOBAL_CACHE.Item.GetDyeColor(item_id) == 10 or GLOBAL_CACHE.Item.GetDyeColor(item_id) == 12)
                or model_id != ModelID.Vial_Of_Dye
            ):
                filtered_agent_ids.append(agent_id)
    return list(set(filtered_agent_ids + item_array_salv))


def identify_and_salvage_items():
    yield from Routines.Yield.wait(1500)
    yield from AutoInventoryHandler().IDAndSalvageItems()


def move_all_crafting_materials_to_storage():
    COMMON_FARMED_CRAFTING_MATERIALS = [
        ModelID.Wood_Plank,
        ModelID.Scale,
        ModelID.Tanned_Hide_Square,
        ModelID.Bolt_Of_Cloth,
        ModelID.Granite_Slab,
        ModelID.Bone,
        ModelID.Iron_Ingot,
        ModelID.Pile_Of_Glittering_Dust,
        ModelID.Feather,
    ]
    bag_list = ItemArray.CreateBagList(Bags.Backpack, Bags.BeltPouch, Bags.Bag1, Bags.Bag2)
    all_items = ItemArray.GetItemArray(bag_list)
    # Store remaining non-sold sellables
    item_ids_to_store = []
    for item_id in all_items:
        if GLOBAL_CACHE.Item.GetModelID(item_id) in COMMON_FARMED_CRAFTING_MATERIALS:
            item_ids_to_store.append(item_id)

    for item_id in item_ids_to_store:
        GLOBAL_CACHE.Inventory.DepositItemToStorage(item_id)
        yield from Routines.Yield.wait(250)


def set_autoloot_options_for_custom_bots(salvage_golds=False, module_active=False):
    """Set autoloot options for custom bots using the InventoryPlus INI"""

    cfg = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")

    # === Module State ===
    cfg.set("AutoManager", "module_active", module_active)

    # === Salvage Settings ===
    cfg.set("AutoSalvage", "salvage_whites", True)
    cfg.set("AutoSalvage", "salvage_rare_materials", False)
    cfg.set("AutoSalvage", "salvage_blues", True)
    cfg.set("AutoSalvage", "salvage_purples", True)
    cfg.set("AutoSalvage", "salvage_golds", salvage_golds)

    # === Identification Settings ===
    cfg.set("AutoIdentify", "id_whites", True)
    cfg.set("AutoIdentify", "id_blues", True)
    cfg.set("AutoIdentify", "id_purples", True)
    cfg.set("AutoIdentify", "id_golds", True)
    cfg.set("AutoIdentify", "id_greens", False)

    # === Deposit Settings ===
    cfg.set("AutoDeposit", "deposit_trophies", False)
    cfg.set("AutoDeposit", "deposit_materials", False)
    cfg.set("AutoDeposit", "deposit_event_items", False)
    cfg.set("AutoDeposit", "deposit_dyes", False)
    cfg.set("AutoDeposit", "deposit_golds", not salvage_golds)
    cfg.set("AutoDeposit", "deposit_greens", True)
    cfg.set("AutoDeposit", "keep_gold", 10000)

    # === Blacklists ===
    cfg.set("AutoSalvage", "salvage_blacklist", "31202,31203,31204")  # remove glacial stones
