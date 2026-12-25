from __future__ import annotations

import math
from collections.abc import Callable

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

# region Metadata

MODULE_NAME = "Bogroot Growths BT"
INI_PATH = "Widgets/Automation/Bots/Missions/Dungeons/Bogroot Growths BT"
INI_FILENAME = "Bogroot_Growths_BT.ini"

# endregion


# region Identifiers

GADDS_ENCAMPMENT = 638
SPARKFLY_SWAMP = 558
BOGROOT_LEVEL_1 = 615
BOGROOT_LEVEL_2 = 616

TEKKS_QUEST_ID = 0x339
DWARVEN_BLESSING_DIALOG = 0x84
TEKKS_TAKE_DIALOG = 0x833901
TEKKS_REWARD_DIALOG = 0x833907

BOSS_KEY_MODEL_ID = 25416


# endregion


# region Routes

GADDS_EXIT = Vec2f(-9451.37, -19766.40)
SPARKFLY_BLESSING = Vec2f(-8950.0, -19843.0)
TEKKS_POSITION = Vec2f(12500.0, 22648.0)

SPARKFLY_TO_TEKKS = [
    Vec2f(-11521,-11694),
    Vec2f(-9117, -8543),
    Vec2f(-6026,-2485),
    Vec2f(1216, 9780),
    Vec2f(10970,23481),

]

BOGROOT_ENTRANCE_PATH = [
    Vec2f(11676.01, 22685.0),
    Vec2f(11562.77, 24059.0),
    Vec2f(13097.0, 26393.0),
]

L1_BLESSING = Vec2f(19045.95, 7877.0)
L1_PATH_1 = [
    Vec2f(18148,7553),
    Vec2f(10030.42, 7026.09),
    Vec2f(8058,7742),
]
L1_PATH_2 = [
    Vec2f(945,521),
    Vec2f(1114, 166)
]

L1_PATH_3 = [
    Vec2f(2112, -11454),
    Vec2f(1210,-14420),
    Vec2f(7317,-18067),
]

L2_ENTRY_BLESSING = Vec2f(-11055.0, -5551.0)
L2_PATH_1 = [

    Vec2f(-11164,-3795),
    Vec2f(-12071,-1409),
    Vec2f(-6727,3297),
    Vec2f(-3769,5280),
    Vec2f(-2963,7834),
    Vec2f(-106,9683),
    Vec2f(-193,10887),

]
L2_BLESSING_2 = Vec2f(-955.0, 10984.0)
L2_PATH_2 = [
    Vec2f(3240,13784),
    Vec2f(5660,13616),
    Vec2f(6837,10120),
    Vec2f(8284,6418),
]
L2_BLESSING_3 = Vec2f(8591.0, 4285.0)
L2_PATH_3 = [
    Vec2f(8366,2377),
    Vec2f(11327,-5481),
    Vec2f(17249,-5822),


]
L2_DOOR = Vec2f(17867.55, -6250.63)
L2_PATH_4 = [
    Vec2f(17555.0, -11963.0),
    Vec2f(18761.0, -12747.0),

]
L2_BLESSING_4 = Vec2f(19619.0, -11498.0)
FROGGY_BOSS_PATH = [
    Vec2f(14079.80, -17776.0),
    Vec2f(15116.40, -18733.0),
]
BOGROOT_CHEST_POSITION = Vec2f(14982.66, -19122.0)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Frog Scepter.png",
    dungeon_maps=(BOGROOT_LEVEL_1, BOGROOT_LEVEL_2),
    drops=(
        TrackedDrop("Froggy", 1953, 1974, label="Frog Scepter"),
        TrackedDrop("GB", 2474, label="Glacial Blades"),
    ),
    go_to_merchant=lambda key: BT.Sequence(
        name="Return To Gadd's Encampment",
        children=[
            return_all_accounts(
                GADDS_ENCAMPMENT, "Gadd's Encampment", (SPARKFLY_SWAMP, BOGROOT_LEVEL_1, BOGROOT_LEVEL_2), key
            ),
            BT.LeaveParty(),
        ],
    ),
    not_a_summon=("Tekks",),
)

# endregion


# region Runtime settings


# endregion


# region Statistics


# endregion


# region Bot tree


def PreparePartyAndSupplies() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Preparation - Already In Bogroot",
        children=[
            BT.Selector(
                name="Check Bogroot Floor",
                children=[
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_1, log=True),
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_2, log=True),
                ],
            ),
            BT.Succeeder("Bogroot Preparation Already Done"),
        ],
    )

    normal = BT.Sequence(
        name="Prepare Party And Supplies From Gadd's Encampment",
        map_id_or_name=GADDS_ENCAMPMENT,
        random_travel=True,
        children=[
            run.check_bags_in(GADDS_ENCAMPMENT),
            run.create_party(),
            BT.AbandonQuest(
                quest_id=TEKKS_QUEST_ID,
                multi_account=True,
                include_self=True,
                timeout_ms=10_000,
                log=True,
            ),
            run.set_difficulty(),
            run.restock(),
        ],
    )
    return BT.Selector(
        name="Prepare Frog Scepter Party And Supplies",
        children=[already_inside, normal],
    )


def TravelToTekksStart() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Tekks Travel Start - Already In Bogroot",
        children=[
            BT.Selector(
                name="Check Bogroot Floor",
                children=[
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_1, log=True),
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_2, log=True),
                ],
            ),
            BT.Succeeder("Tekks Travel Start Already Done"),
        ],
    )

    normal = BT.Sequence(
        name="Start Travel From Gadd's Encampment To Tekks",
        children=[
            run.supplies(False),
            BT.MoveAndExitMap(GADDS_EXIT, target_map_id=SPARKFLY_SWAMP, log=True),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.MoveAndDialog(
                SPARKFLY_BLESSING,
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=True,
            ),
        ],
    )

    return BT.Selector(
        name="Start Travel To Tekks",
        children=[already_inside, normal],
    )


def TravelToTekksFinish() -> BehaviorTree:
    name = "Finish Sparkfly Route To Tekks"
    return map_guarded_point(
        name=name,
        map_id=SPARKFLY_SWAMP,
        child=BT.Sequence(
            name=name,
            children=[
                BT.WaitUntilOutOfCombat(timeout_ms=90_000),
                BT.Move(TEKKS_POSITION, pause_on_combat=False, log=False),
            ],
        ),
        skip_if_in_maps=(BOGROOT_LEVEL_1, BOGROOT_LEVEL_2),
    )

def HandleTekksQuest() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Tekks Handler - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=BOGROOT_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
            BT.Succeeder("TekksHandlerAlreadyDone"),
        ],
    )
    active = BT.Sequence(name="Tekks' War Already Active", children=[BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state='active', log=True), BT.Succeeder('ContinueWithActiveQuest')])
    completed = BT.Sequence(
        name="Collect And Retake Tekks' War",
        children=[
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="complete", log=True),
            BT.MoveAndDialog(TEKKS_POSITION, TEKKS_REWARD_DIALOG, pause_on_combat=False, multi_account=True, log=True),
            BT.WaitForQuestCleared(TEKKS_QUEST_ID, timeout_ms=15_000),
            BT.MoveAndDialog(TEKKS_POSITION, TEKKS_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=True),
            BT.WaitForActiveQuest(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )
    missing = BT.Sequence(
        name="Take Tekks' War",
        children=[
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="missing", log=True),
            BT.MoveAndDialog(TEKKS_POSITION, TEKKS_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=True),
            BT.WaitForActiveQuest(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )
    return BT.Selector(children=[already_inside, active, completed, missing], name="Handle Tekks Quest")


def EnterBogroot(enable_consumables_on_entry: bool = True) -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Bogroot Entry - Already Inside",
        children=[
            BT.Selector(
                name="Check Bogroot Floor",
                children=[
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_1, log=True),
                    BT.IsCurrentMap(map_id=BOGROOT_LEVEL_2, log=True),
                ],
            ),
            BT.Succeeder("Bogroot Entry Already Done"),
        ],
    )

    normal = BT.Sequence(
        name="Enter Bogroot Growths",
        children=[
            BT.Move(
                BOGROOT_ENTRANCE_PATH,
                pause_on_combat=False,
                ignore_destination_obstacles=True,
                log=False,
            ),
            BT.WaitForMapLoad(map_id=BOGROOT_LEVEL_1, timeout_ms=60_000),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
        ],
    )

    entry = BT.Selector(name="Enter Bogroot Growths", children=[already_inside, normal])

    if not enable_consumables_on_entry:
        return entry

    return BT.Sequence(
        name="Enter Bogroot Growths And Resume Consumables",
        children=[entry, run.supplies(True)],
    )


# region Planner point steps


# endregion


# region Dungeon route actions


def Level1_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Bogroot Level 1 - Start",
        children=[
            run.supplies(True),
            run.statistics.start_run(),
            run.statistics.count_before(),
            BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
            BT.MoveAndDialog(
                L1_BLESSING,
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=True,
            ),
        ],
    )


def Level1_EnterLevel2() -> BehaviorTree:
    name = "Bogroot Level 1 - Enter Level 2"
    return BT.Sequence(
        name=name,
        children=[
            map_guarded_point(
                name=name,
                map_id=BOGROOT_LEVEL_1,
                child=BT.MoveAndExitMap(
                    Vec2f(7731, -19298),
                    target_map_id=BOGROOT_LEVEL_2,
                ),
                skip_if_in_maps=(BOGROOT_LEVEL_2,),
            ),
            run.statistics.start_floor(2),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
        ],
    )


def Level2_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Bogroot Level 2 - Start",
        children=[
            BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
            BT.MoveAndDialog(
                L2_ENTRY_BLESSING,
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=True,
            ),
        ],
    )


def Level2_Blessing2() -> BehaviorTree:
    return BT.MoveAndDialog(
        L2_BLESSING_2,
        dialog_id=DWARVEN_BLESSING_DIALOG,
        multi_account=True,
        log=True,
    )


def Level2_Blessing3() -> BehaviorTree:
    return BT.MoveAndDialog(
        L2_BLESSING_3,
        dialog_id=DWARVEN_BLESSING_DIALOG,
        multi_account=True,
        log=True,
    )


def Level2_OpenDoor() -> BehaviorTree:
    return BT.Sequence(
        name="Bogroot Level 2 - Open Boss Door",
        children=[
            BT.IsCurrentMap(map_id=BOGROOT_LEVEL_2, log=False),
            BT.MoveAndInteractWithGadget(
                pos=L2_DOOR,
                pause_on_combat=True,
                log=True,
            ),
        ],
    )


def Level2_Blessing4() -> BehaviorTree:
    return BT.MoveAndDialog(
        L2_BLESSING_4,
        dialog_id=DWARVEN_BLESSING_DIALOG,
        multi_account=True,
        log=True,
    )


def Level2_ZhimFight() -> BehaviorTree:
    return BT.WaitForClearEnemiesInArea(
        16017.74,
        -19040.79,
        radius=Range.Compass.value,
        allowed_alive_enemies=0,
        interact_interval_ms=750,
        stable_clear_ms=10_000,
        keep_player_near_center=False,
        center_tolerance=750.0,
        log=True,
    )


# endregion

def OpenFinalChest() -> BehaviorTree:
    return BT.Sequence(
        name="Open Bogroot Final Chest",
        children=[
            BT.Move(BOGROOT_CHEST_POSITION, pause_on_combat=False, log=False),
            BT.Wait(2_000),
            run.statistics.finish_run(),
            run.supplies(False),
            BT.MoveAndInteractWithGadget(
                pos=BOGROOT_CHEST_POSITION,
                search_distance=700.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=1_000,
                account_settle_ms=3_000,
                timeout_ms=90_000,
                multi_account=True,
                include_self=True,
                log=True,
            ),
            BT.LootItems(distance=Range.Spirit.value),
            BT.Wait(5_000),
            run.statistics.count_after(),
        ],
    )

def ExitBogrootLevel1ToSparkfly() -> BehaviorTree:
    """Leave Level 1 through the same entry-side portal used from Sparkfly.

    The reset entry starts at the Sparkfly-side spawn.  Rather than hard-code a
    portal coordinate, build an exit point dynamically by extending the vector
    from the first Deldrimor blessing back through the current spawn position.
    This keeps the reset tied to the actual entry spawn if the coordinate shifts.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        player_x, player_y = Player.GetXY()
        dx = float(player_x) - float(L1_BLESSING.x)
        dy = float(player_y) - float(L1_BLESSING.y)
        length = math.hypot(dx, dy)

        if length <= 1.0:
            return BT.Failer("Cannot Resolve Bogroot Entry Exit Direction")

        # Walk well beyond the spawn in the opposite direction from the first
        # blessing; MoveAndExitMap completes as soon as Sparkfly loads.
        extension = 2_500.0
        exit_point = Vec2f(
            float(player_x) + (dx / length) * extension,
            float(player_y) + (dy / length) * extension,
        )
        return BT.MoveAndExitMap(
            exit_point,
            target_map_id=SPARKFLY_SWAMP,
            log=False,
        )

    return BT.Subtree(
        name="Exit Bogroot Level 1 To Sparkfly",
        subtree_fn=_build,
    )


def CollectRewardAndReturnToSparkfly(end_countdown_timeout_ms: int = 190_000) -> BehaviorTree:
    """Try the inside Tekks reward, then wait for the automatic return to Sparkfly."""
    already_in_sparkfly = BT.Sequence(
        name="Skip Inside Tekks Reward - Already In Sparkfly Swamp",
        children=[
            BT.IsCurrentMap(map_id=SPARKFLY_SWAMP, log=True),
            BT.LogMessage(
                message=(
                    "The party is already in Sparkfly Swamp. Skipping the inside "
                    "Tekks search and resuming the restart preparation."
                ),
                module_name=MODULE_NAME,
            ),
            BT.Succeeder("InsideTekksRewardAlreadyReturnedToSparkfly"),
        ],
    )

    reward_collected_inside = BT.Sequence(
        name="Collect Tekks Reward Inside Dungeon",
        children=[
            # Do not gate the lookup behind IsQuestState('complete').  As in
            # The mirrored quest state can lag immediately after
            # the boss/chest.  Tekks presence + WaitForQuestCleared is the source
            # of truth for a successful inside reward.
            BT.IsCurrentMap(map_id=BOGROOT_LEVEL_2, log=True),
            BT.Move(Vec2f(14079.80, -17776.0), pause_on_combat=False, log=False),
            BT.LogMessage(
                message="Level 2 confirmed after Z'him. Looking for Tekks by name inside the dungeon.",
                module_name=MODULE_NAME,
            ),
            CollectTekksRewardInsideDungeon(),
            BT.WaitForQuestCleared(TEKKS_QUEST_ID, timeout_ms=15_000),
            BT.LogMessage(
                message="Tekks was found inside the dungeon and the Tekks' War reward was collected.",
                module_name=MODULE_NAME,
            ),
        ],
    )

    reward_not_collected_inside = BT.Sequence(
        name="Tekks Unavailable Inside Dungeon",
        children=[
            BT.LogMessage(
                message=(
                    "Tekks was not found inside the dungeon or the inside reward could not be "
                    "collected. The reward will be handled in Sparkfly Swamp."
                ),
                module_name=MODULE_NAME,
            ),
            BT.Succeeder("InsideTekksRewardUnavailable"),
        ],
    )

    return BT.Sequence(
        name="Collect Reward And Return To Sparkfly",
        children=[
            run.supplies(False),
            BT.Selector(
                name="Resolve Inside Tekks Reward",
                children=[already_in_sparkfly, reward_collected_inside, reward_not_collected_inside],
            ),
            BT.LogMessage(
                message="Waiting for the end-of-dungeon countdown and the return to Sparkfly Swamp.",
                module_name=MODULE_NAME,
            ),
            BT.WaitForMapLoad(map_id=SPARKFLY_SWAMP, timeout_ms=end_countdown_timeout_ms),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.LogMessage(
                message="The party has returned to Sparkfly Swamp. Resolving Tekks' War for the next run.",
                module_name=MODULE_NAME,
            ),
            BT.Move(TEKKS_POSITION, pause_on_combat=False, log=False),
        ],
    )


def WaitForTekksInside(timeout_ms: int = 30_000) -> BehaviorTree:
    """Wait until Tekks is resolvable by name inside Bogroot Growths."""

    def _check(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        agent_id = Agent.GetAgentIDByName("Tekks")

        if agent_id != 0:
            node.blackboard["tekks_agent_id"] = agent_id
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name="Wait For Tekks Inside Dungeon",
            condition_fn=_check,
            throttle_interval_ms=500,
            timeout_ms=timeout_ms,
        )
    )


def CollectTekksRewardInsideDungeon() -> BehaviorTree:
    """Collect Tekks' War from Tekks at the final chest when he is present."""
    return BT.Sequence(
        name="Collect Tekks Reward Inside Dungeon",
        children=[
            WaitForTekksInside(timeout_ms=30_000),
            BT.TargetAgentByName(agent_name="Tekks", log=True),
            BT.LogMessage(
                message="Tekks was found near the final chest. Attempting to collect the Tekks' War reward.",
                module_name=MODULE_NAME,
            ),
            BT.InteractTargetAndSendDialog(
                dialog_id=TEKKS_REWARD_DIALOG,
                multi_account=True,
                log=True,
            ),
            BT.SendDialog(
                dialog_id=TEKKS_REWARD_DIALOG,
                multi_account=True,
                log=True,
            ),
            BT.WaitForQuestCleared(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )


def ResolveTekksQuestAfterRun() -> BehaviorTree:
    """Leave Sparkfly with Tekks' War active for the next dungeon run."""

    direct_retake = BT.Sequence(
        name="Retake Tekks' War Directly",
        children=[
            BT.MoveAndDialog(
                TEKKS_POSITION,
                TEKKS_TAKE_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )

    retake_after_reset_entry = BT.Sequence(
        name="Reset Tekks By Entering Bogroot Level 1",
        children=[
            BT.LogMessage(
                message=(
                    "Tekks did not offer Tekks' War directly. Entering and leaving "
                    "Bogroot Level 1 once before retrying."
                ),
                module_name=MODULE_NAME,
            ),
            EnterBogroot(enable_consumables_on_entry=False),
            ExitBogrootLevel1ToSparkfly(),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.Move(TEKKS_POSITION, pause_on_combat=False, log=False),
            BT.MoveAndDialog(
                TEKKS_POSITION,
                TEKKS_TAKE_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )

    quest_already_active = BT.Sequence(
        name="Keep Active Tekks' War Quest",
        children=[
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
            BT.LogMessage(
                message="Tekks' War is already active for the next run.",
                module_name=MODULE_NAME,
            ),
        ],
    )

    reward_collected_inside = BT.Sequence(
        name="Retake Tekks' War After Inside Reward",
        children=[
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="missing", log=True),
            BT.Selector(
                name="Retake Tekks' War With Reset Fallback",
                children=[
                    direct_retake,
                    BT.Sequence(
                        name="Retake Completed Despite Wait Failure",
                        children=[
                            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
                            BT.Succeeder("TekksWarRetakeAlreadyCompleted"),
                        ],
                    ),
                    retake_after_reset_entry,
                ],
            ),
        ],
    )

    reward_not_collected_inside = BT.Sequence(
        name="Collect Outside Reward And Retake Tekks' War",
        children=[
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="complete", log=True),
            BT.LogMessage(
                message="The Tekks' War reward is still pending. Collecting it from Tekks in Sparkfly Swamp.",
                module_name=MODULE_NAME,
            ),
            BT.MoveAndDialog(
                TEKKS_POSITION,
                TEKKS_REWARD_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForQuestCleared(TEKKS_QUEST_ID, timeout_ms=15_000),
            BT.LogMessage(
                message="The Tekks' War reward was collected successfully in Sparkfly Swamp.",
                module_name=MODULE_NAME,
            ),

            # If the reward is collected only after the automatic return, Tekks
            # needs one zone reset before offering the repeatable quest again.
            EnterBogroot(enable_consumables_on_entry=False),
            ExitBogrootLevel1ToSparkfly(),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.Move(TEKKS_POSITION, pause_on_combat=False, log=False),
            BT.MoveAndDialog(
                TEKKS_POSITION,
                TEKKS_TAKE_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(TEKKS_QUEST_ID, timeout_ms=15_000),
        ],
    )

    return BT.Sequence(
        name="Resolve Tekks Quest After Run",
        children=[
            BT.IsCurrentMap(map_id=SPARKFLY_SWAMP, log=True),
            BT.Selector(
                name="Resolve Tekks' War State In Sparkfly Swamp",
                children=[quest_already_active, reward_collected_inside, reward_not_collected_inside],
            ),
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
        ],
    )


def PrepareNextBogrootRun() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Next Bogroot Run Already Entered",
        children=[
            BT.IsCurrentMap(map_id=BOGROOT_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
        ],
    )

    continue_from_sparkfly = BT.Sequence(
        name="Enter Next Bogroot Run From Sparkfly Swamp",
        children=[
            BT.IsCurrentMap(map_id=SPARKFLY_SWAMP, log=True),
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
            EnterBogroot(),
        ],
    )

    continue_after_maintenance = BT.Sequence(
        name="Reform Party And Enter Next Bogroot Run From Gadd's Encampment",
        children=[
            BT.IsCurrentMap(map_id=GADDS_ENCAMPMENT, log=True),
            BT.IsQuestState(quest_id=TEKKS_QUEST_ID, state="active", log=True),
            run.create_party(),
            run.set_difficulty(),
            run.restock(),
            TravelToTekksStart(),
            BT.Move(SPARKFLY_TO_TEKKS, pause_on_combat=True, log=False),
            TravelToTekksFinish(),
            EnterBogroot(),
        ],
    )

    return BT.Selector(
        name="Prepare Next Bogroot Run",
        children=[already_inside, continue_from_sparkfly, continue_after_maintenance],
    )


# endregion


# region Execution


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ("Initialize Bot", run.initialize),
        ("Prepare Party And Supplies", PreparePartyAndSupplies),

        ("Travel To Tekks - Start", TravelToTekksStart),
        *point_steps(
            "Sparkfly Route To Tekks",
            SPARKFLY_SWAMP,
            SPARKFLY_TO_TEKKS,
            skip_if_in_maps=(BOGROOT_LEVEL_1, BOGROOT_LEVEL_2),
        ),
        ("Travel To Tekks - Finish", TravelToTekksFinish),
        ("Handle Tekks Quest", HandleTekksQuest),
        ("Enter Bogroot Growths", EnterBogroot),

        ("Level 1 Start", Level1_Start),
        *point_steps(
            "Level 1 Route 1",
            BOGROOT_LEVEL_1,
            L1_PATH_1,
            skip_if_in_maps=(BOGROOT_LEVEL_2,),
        ),
        *point_steps(
            "Level 1 Route 2",
            BOGROOT_LEVEL_1,
            L1_PATH_2,
            skip_if_in_maps=(BOGROOT_LEVEL_2,),
        ),
        *point_steps(
            "Level 1 Route 3",
            BOGROOT_LEVEL_1,
            L1_PATH_3,
            skip_if_in_maps=(BOGROOT_LEVEL_2,),
        ),
        ("Level 1 Enter Level 2", Level1_EnterLevel2),

        ("Level 2 Start", Level2_Start),
        *point_steps("Level 2 Route 1", BOGROOT_LEVEL_2, L2_PATH_1),
        ("Level 2 Blessing 2", Level2_Blessing2),
        *point_steps("Level 2 Route 2", BOGROOT_LEVEL_2, L2_PATH_2),
        ("Level 2 Blessing 3", Level2_Blessing3),
        *point_steps("Level 2 Route 3", BOGROOT_LEVEL_2, L2_PATH_3),
        ("Level 2 Open Boss Door", Level2_OpenDoor),
        *point_steps("Level 2 Route 4", BOGROOT_LEVEL_2, L2_PATH_4),
        ("Level 2 Blessing 4", Level2_Blessing4),
        *point_steps(
            "Route To Z'him",
            BOGROOT_LEVEL_2,
            FROGGY_BOSS_PATH,
        ),
        ("Z'him Fight", Level2_ZhimFight),

        ("Open Final Chest", OpenFinalChest),
        ("Collect Reward And Return To Sparkfly", CollectRewardAndReturnToSparkfly),
        ("Resolve Tekks Quest", ResolveTekksQuestAfterRun),
        ("Inventory Check And Maintenance", run.check_bags),
        ("Prepare Next Bogroot Run", PrepareNextBogrootRun),
    ]


def main() -> None:
    run.main(get_execution_steps)


if __name__ == "__main__":
    main()
