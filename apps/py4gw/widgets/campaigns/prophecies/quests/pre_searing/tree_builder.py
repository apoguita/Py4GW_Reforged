from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import LogMessage
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import equip_build_for_level
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import exit_current_map
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import merchant_cleanup

botting_tree: BottingTree | None = None
selected_start_sequence = "Sequence_001_Common"


def ensure_botting_tree() -> BottingTree:
    global botting_tree
    if botting_tree is None:
        botting_tree = BottingTree.Create(
            bot_name="Beautiful Pre-Searing",
            repeat=False,
            reset=False,
            multi_account=False,
            configure_fn=lambda tree: tree.Config.ConfigureUpkeep(
                looting_enabled=True,
                restore_isolation_on_stop=True,
                enable_outpost_imp_service=True,
                enable_explorable_imp_service=True,
                enable_party_wipe_recovery=False,
            ),
        )
    return botting_tree


def CommonMapExit(
    travel_map_id: int,
    path_tree: BehaviorTree,
    exclude_models: list[int] | None = None,
    alternate_exit: str | None = None,
) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="CommonMapExit",
            children=[
                LogMessage("Common map exit routine started"),
                BT.Travel(travel_map_id),
                equip_build_for_level(),
                merchant_cleanup(
                    exclude_models=exclude_models,
                    destroy_zero_value_items=True,
                ),
                exit_current_map(alternate_exit=alternate_exit),
                LogMessage("Running outpost path"),
                BehaviorTree.SubtreeNode(
                    name="PerformOutpostPath",
                    subtree_fn=lambda node: path_tree,
                ),
            ],
        ),
    )
