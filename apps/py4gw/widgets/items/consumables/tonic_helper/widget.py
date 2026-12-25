
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Item import Bag
from py4gw.engine.game.Item import Item
from py4gw.engine.game.ItemArray import ItemArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

module_name = "Eat tonic on map load"


class config:
    def __init__(self):
        self.title_applied = False


widget_config = config()


game_throttle_timer = ThrottledTimer(100)
load_timer = ThrottledTimer(2500)


def doAction():
    
    items = ItemArray.GetItemArray([Bag.Backpack, Bag.Belt_Pouch, Bag.Bag_1, Bag.Bag_2])

    matching_items = ItemArray.Filter.ByCondition(items, lambda item_id: Item.GetModelID(item_id) in [
          ModelID.El_Abominable_Tonic,
          ModelID.El_Abyssal_Tonic,
          ModelID.El_Acolyte_Jin_Tonic,
          ModelID.El_Acolyte_Sousuke_Tonic,
          ModelID.El_Anton_Tonic,
          ModelID.El_Automatonic_Tonic,
          ModelID.El_Avatar_Of_Balthazar_Tonic,
          ModelID.El_Balthazars_Champion_Tonic,
          ModelID.El_Boreal_Tonic,
          ModelID.El_Cerebral_Tonic,
          ModelID.El_Cottontail_Tonic,
          ModelID.El_Destroyer_Tonic,
          ModelID.El_Dunkoro_Tonic,
          ModelID.El_Flame_Sentinel_Tonic,
          ModelID.El_Gelatinous_Tonic,
          ModelID.El_Ghostly_Hero_Tonic,
          ModelID.El_Ghostly_Priest_Tonic,
          ModelID.El_Goren_Tonic,
          ModelID.El_Guild_Lord_Tonic,
          ModelID.El_Gwen_Tonic,
          ModelID.El_Hayda_Tonic,
          ModelID.El_Henchman_Tonic,
          ModelID.El_Jora_Tonic,
          ModelID.El_Kahmu_Tonic,
          ModelID.El_Keiran_Thackeray_Tonic,
          ModelID.El_Koss_Tonic,
          ModelID.El_Kuunavang_Tonic,
          ModelID.El_Livia_Tonic,
          ModelID.El_Macabre_Tonic,
          ModelID.El_Magrid_The_Sly_Tonic,
          ModelID.El_Margonite_Tonic,
          ModelID.El_Master_Of_Whispers_Tonic,
          ModelID.El_Melonni_Tonic,
          ModelID.El_Miku_Tonic,
          ModelID.El_Mischievious_Tonic,
          ModelID.El_Morgahn_Tonic,
          ModelID.El_Mox_Tonic,
          ModelID.El_Norgu_Tonic,
          ModelID.El_Ogden_Stonehealer_Tonic,
          ModelID.El_Olias_Tonic,
          ModelID.El_Phantasmal_Tonic,
          ModelID.El_Priest_Of_Balthazar_Tonic,
          ModelID.El_Prince_Rurik_Tonic,
          ModelID.El_Pyre_Fiercehot_Tonic,
          ModelID.El_Queen_Salma_Tonic,
          ModelID.El_Razah_Tonic,
          ModelID.El_Reindeer_Tonic,
          ModelID.El_Searing_Tonic,
          ModelID.El_Shiro_Tonic,
          ModelID.El_Sinister_Automatonic_Tonic,
          ModelID.El_Skeletonic_Tonic,
          ModelID.El_Slightly_Mad_King_Tonic,
          ModelID.El_Tahlkora_Tonic,
          ModelID.El_Transmogrifier_Tonic,
          ModelID.El_Trapdoor_Tonic,
          ModelID.El_Unseen_Tonic,
          ModelID.El_Vekk_Tonic,
          ModelID.El_Xandra_Tonic,
          ModelID.El_Yuletide_Tonic,
          ModelID.El_Zenmai_Tonic,
          ModelID.El_Zhed_Shadowhoof_Tonic,
    ])
    if matching_items:
        print(f"Eating a tonic! item={matching_items[0]}, model={Item.GetModelID(matching_items[0])}, name={Item.GetName(matching_items[0])}")
        # ActionQueueManager().AddAction("ACTION", "UseItem", matching_items[0])
        GLOBAL_CACHE.Inventory.UseItem(matching_items[0])
        return  # Exit after using one pcon
    pass


def main():
    
    if not game_throttle_timer.IsExpired():
        return
    
    game_throttle_timer.Reset()
    
    is_map_valid = Routines.Checks.Map.MapValid()
    is_explorable = Map.IsExplorable() or Map.IsOutpost()
    
    if not is_map_valid:
        widget_config.title_applied = False
        load_timer.Reset()
        return
    
    if not is_explorable:
        widget_config.title_applied = False
        load_timer.Reset()
        return
    
    map_name = Map.GetMapName()

    if not widget_config.title_applied:
        if not load_timer.IsExpired():
            doAction()
            widget_config.title_applied = True
        else:
            if not load_timer.IsStopped():
                print("New Map - force reset")
                load_timer.Reset()
            else:
                print("New Map - not yet ready")


if __name__ == "__main__":
    main()

