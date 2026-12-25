from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.item_enums import Bags
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.farming_routines import FarmSkale
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASCALON_CITY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import BELT_POUCH_MODEL_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import BRONLOW_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import SKALE_FIN_MODEL_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import LogMessage
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import exit_current_map
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import merchant_cleanup


def AcquireBeltPouch(
    exclude_models: list[int] | None = None,
) -> BehaviorTree:
    belt_pouch_exclude_models = list(exclude_models or [])
    for model_id in (SKALE_FIN_MODEL_ID, BELT_POUCH_MODEL_ID):
        if model_id not in belt_pouch_exclude_models:
            belt_pouch_exclude_models.append(model_id)

    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="AcquireBeltPouch  ",
            children=[
                BehaviorTree.RepeaterUntilSuccessNode(
                    name="FarmUntilEnoughSkaleFinsForBeltPouch",
                    child=BehaviorTree.SequenceNode(
                        name="BeltPouchFarmLoop",
                        children=[
                            LogMessage("Traveling to Ascalon City before belt pouch farm"),
                            BT.Travel(ASCALON_CITY_MAP_ID),
                            LogMessage("Handling merchant before belt pouch farm"),
                            merchant_cleanup(
                                exclude_models=belt_pouch_exclude_models,
                                destroy_zero_value_items=True,
                            ),
                            exit_current_map(),
                            LogMessage("Running belt pouch farming node"),
                            BehaviorTree.SubtreeNode(
                                name="PerformBeltPouchFarmingTree",
                                subtree_fn=lambda node: FarmSkale(),
                            ),
                            LogMessage("Returning to Ascalon City after belt pouch farm"),
                            BT.Travel(ASCALON_CITY_MAP_ID),
                            LogMessage("Handling merchant after belt pouch farm"),
                            merchant_cleanup(
                                exclude_models=belt_pouch_exclude_models,
                                destroy_zero_value_items=True,
                            ),
                            BehaviorTree.SelectorNode(
                                name="EnoughSkaleFinsOrRepeatBeltPouchFarm",
                                children=[
                                    BehaviorTree.SequenceNode(
                                        name="EnoughSkaleFinsForBeltPouch",
                                        children=[
                                            BT.HasItemQuantity(SKALE_FIN_MODEL_ID, 5),
                                            LogMessage("Enough Skale Fins collected for belt pouch"),
                                        ],
                                    ),
                                    BehaviorTree.SequenceNode(
                                        name="RepeatBeltPouchFarm",
                                        children=[
                                            LogMessage("Not enough Skale Fins yet, restarting belt pouch farm"),
                                            BehaviorTree.FailerNode(
                                                name="RepeatBeltPouchFarmLoop",
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
                LogMessage("Traveling to Ascalon City for belt pouch exchange"),
                BT.Travel(ASCALON_CITY_MAP_ID),
                exit_current_map(),
                LogMessage("Moving to Bronlow"),
                BT.MoveAndInteract(BRONLOW_COORDS, target_distance=Range.Area.value),
                LogMessage("Exchanging 5 Skale Fins for Belt Pouch"),
                BT.ExchangeCollectorItem(
                    output_model_id=BELT_POUCH_MODEL_ID,
                    trade_model_ids=[SKALE_FIN_MODEL_ID],
                    quantity_list=[5],
                ),
                BT.IsItemInInventoryBags(BELT_POUCH_MODEL_ID),
                LogMessage("Belt pouch acquired"),
                LogMessage("Equipping belt pouch"),
                BT.EquipInventoryBag(
                    modelID_or_encStr=BELT_POUCH_MODEL_ID,
                    target_bag=Bags.BeltPouch,
                ),
                LogMessage("Traveling to Ascalon City."),
                BT.Travel(ASCALON_CITY_MAP_ID),
                LogMessage("Belt pouch equipped, Routine complete."),
            ],
        )
    )
