from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Sequence
from functools import partial

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.endgame.dungeons._shared.bundle import CombatBundle
from py4gw.widgets.endgame.dungeons._shared.bundle import enemy_within
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

# =============================================================================
# Metadata
# =============================================================================

MODULE_NAME = "Arachni's Haunt BT"


INI_PATH = "Widgets/Automation/Bots/Missions/Dungeons/Arachnis Haunt BT"
INI_FILENAME = "Arachnis_Haunt_BT.ini"


# =============================================================================
# Game identifiers
# =============================================================================

RATA_SUM = 640
MAGUS_STONES = 569
ARACHNI_LEVEL_1 = 584
ARACHNI_LEVEL_2 = 585

# Scrambled Reinforcements.
# Dialog family 0x831A corresponds to quest 0x31A, following the same encoding
# used by the other EotN dungeon quest dialogs.
SCRAMBLED_REINFORCEMENTS_QUEST_ID = 0x31A
HIXX_TAKE_DIALOG = 0x831A01
HIXX_REWARD_DIALOG = 0x831A07

ASURA_FLAME_STAFF_MODEL_ID = 24350
ASURA_FLAME_STAFF_MODEL_IDS = (ASURA_FLAME_STAFF_MODEL_ID,)
DUNGEON_KEY_MODEL_ID = 25410


# =============================================================================
# Coordinates / routes
# =============================================================================

RATA_EXIT = Vec2f(16408, 13467)

HIXX_QUEST_POSITION = Vec2f(-10121.00, -17087.00)
ARACHNI_ENTRANCE = Vec2f(-11487,-19073)

MAGUS_ROUTE_TO_HIXX = (
    (17569, 7596),
    (17065, -2078),
    (8300, -1399),
    (7310, -8574),
    (1496, -6595),
    (-3885, -10862),
    (-11430, -11481),
    (-8833, -16800),
    (-9386, -17217),
)

L1_ROUTE_TO_FIRST_STAFF = (
    (15920, 18220),
    (12390, 19660),
)

L1_WEB_1_BEFORE = Vec2f(12390, 19660)
L1_WEB_1_AFTER = Vec2f(11654, 19468)

L1_ROUTE_AFTER_WEB_1 = (
    (10042, 19039),
    (8697, 16821),
    (4829, 10355),
    (2372, 7958),
    (784, 9636),
    (-3441, 7418),
    (-5797, 7819),
    (-12839, 3761),
)

L1_WEB_2_BEFORE = Vec2f(-14526, 2459)
L1_WEB_2_AFTER = Vec2f(-15089, 2107)

L1_ROUTE_TO_EGG_GROUP_1 = (
    (-16729, 2640),
    (-18352, 3386),
    (-17643, 4460),
    (-15897, 4575),
    (-14919, 6378),
    (-15437, 7893),
    (-17662, 8641),
)

L1_EGG_GROUP_1 = (
    (-18845.00, 9089.00),
    (-18781.00, 9082.00),
    (-18648.00, 8265.00),
    (-18593.00, 8218.00),
    (-18677.00, 8200.00),
)

L1_ROUTE_TO_EGG_GROUP_2 = (
    (-16850, 11655),
    (-11222, 13743),
    (-3636, 16275),
)

L1_EGG_GROUP_2 = (
    (-3079.00, 16649.00),
    (-3010.00, 16674.00),
    (-2787.00, 16940.00),
    (-2739.00, 17000.00),
    (-2670.00, 17034.00),
)

L1_ROUTE_TO_WEB_3 = (
    (-1692, 17767),
    (-446, 17209),
)

L1_WEB_3_BEFORE = Vec2f(271, 16851)
L1_WEB_3_AFTER = Vec2f(916, 16565)

L1_ROUTE_TO_LOCK = (
    (2930, 16963),
    (2630, 19256),
)

L1_DUNGEON_LOCK = Vec2f(2072.00, 19791.00)
L1_EXIT_TO_LEVEL_2 = Vec2f(1358, 20065)

L2_STAFF_POSITION = Vec2f(12562, 16504)

L2_ROUTE_1 = (
    (12442, 14756),
    (10261, 9543),
)

L2_WEB_1_BEFORE = Vec2f(8534, 10960)
L2_WEB_1_AFTER = Vec2f(8298, 11257)

L2_ROUTE_2 = (
    (5862, 10498),
    (3249, 9839),
    (653, 11351),
)

L2_WEB_2_BEFORE = Vec2f(-111, 11909)
L2_WEB_2_AFTER = Vec2f(-440, 12183)

L2_ROUTE_3 = (
    (-3039, 12463),
    (-6061, 11791),
    (-7837, 12370),
    (-10186, 18128),
    (-15464, 18426),
)

L2_WEB_3_BEFORE = Vec2f(-15342, 16258)
L2_WEB_3_AFTER = Vec2f(-15316, 15860)

L2_ROUTE_TO_EGGS = (
    (-18060, 14298),
    (-18273, 12255),
    (-16826, 9488),
    (-16017, 10637),
    (-14017, 12170),
    (-13378, 14042),
    (-15336, 13872),
)

L2_EGG_GROUP_1 = (
    (-14091.00, 11739.00, 8819),
    (-14147.00, 11683.00, 8820),
    (-13520.00, 11955.00, 8823),
    (-13487.00, 11888.00, 8821),
    (-13507.00, 11803.00, 8822),
)

L2_EGG_GROUP_2 = (
    (-17178.00, 11320.00, 8827),
    (-17264.00, 11332.00, 8565),
    (-17331.00, 11597.00, 8826),
    (-17386.00, 11770.00, 8825),
    (-17394.00, 11675.00, 8824),
)

L2_BOSS_STAGING = Vec2f(-14351.38, 11640.90)
L2_FINAL_CHEST_POSITION = Vec2f(-17206.00, 11618.00)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/arachni2.png",
    dungeon_maps=(ARACHNI_LEVEL_1, ARACHNI_LEVEL_2),
    drops=(TrackedDrop("Insectoid Scythe", 2062),),
    go_to_merchant=lambda key: return_all_accounts(
        RATA_SUM, "Rata Sum", (MAGUS_STONES, ARACHNI_LEVEL_1, ARACHNI_LEVEL_2), key
    ),
)


flame_staff = CombatBundle(MODULE_NAME, "Asura Flame Staff", ASURA_FLAME_STAFF_MODEL_IDS)


# =============================================================================
# Spider Egg mechanics / named NPC waits
# =============================================================================

def WaitUntilNoNearbyEnemies(
    *,
    radius: float = Range.Compass.value,
    clear_for_ms: int = 2_000,
    timeout_ms: int = 120_000,
) -> BehaviorTree:
    """Wait until no living enemy remains nearby for a stable period.

    The stable-clear window prevents a delayed egg-room spawn from being
    mistaken for the end of combat immediately after re-enabling CombatTree.
    """
    state = {
        "started_at": 0.0,
        "clear_since": 0.0,
    }

    def _reset() -> None:
        state["started_at"] = 0.0
        state["clear_since"] = 0.0

    def _tick(
        node: BehaviorTree.Node,
    ) -> BehaviorTree.NodeState:
        now = time.monotonic()

        if bool(
            node.blackboard.get(
                "USER_INTERRUPT_ACTIVE",
                False,
            )
        ):
            _reset()
            return BehaviorTree.NodeState.FAILURE

        if float(state["started_at"]) <= 0.0:
            state["started_at"] = now

        elapsed_ms = int(
            (now - float(state["started_at"]))
            * 1000.0
        )

        if elapsed_ms >= max(0, int(timeout_ms)):
            PySystem.Console.Log(
                MODULE_NAME,
                "Timed out waiting for egg-room combat to finish.",
                PySystem.Console.MessageType.Warning,
            )
            _reset()
            return BehaviorTree.NodeState.FAILURE

        if enemy_within(radius):
            state["clear_since"] = 0.0
            return BehaviorTree.NodeState.RUNNING

        if float(state["clear_since"]) <= 0.0:
            state["clear_since"] = now
            return BehaviorTree.NodeState.RUNNING

        clear_elapsed_ms = int(
            (now - float(state["clear_since"]))
            * 1000.0
        )

        if clear_elapsed_ms < max(0, int(clear_for_ms)):
            return BehaviorTree.NodeState.RUNNING

        _reset()
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="Wait Until Egg Combat Is Clear",
            action_fn=_tick,
            aftercast_ms=100,
        )
    )


def BurnSpiderEggs(
    name: str,
    points: Sequence[PathPoint],
    *,
    force_drop_after: bool = False,
    pickup_after: bool = False,
) -> BehaviorTree:
    children: list[BehaviorTree] = [
        flame_staff.pick_up(allow_shrine_skip=False),
        BottingTree.DisableCombatTree(),
    ]

    for index, point in enumerate(
        points,
        start=1,
    ):
        x = float(point.x) if isinstance(point, Vec2f) else float(point[0])
        y = float(point.y) if isinstance(point, Vec2f) else float(point[1])

        # Level 2 Spider Eggs have been probed and use exact gadget IDs.
        # Level 1 can still use coordinate-only entries until those IDs are
        # captured; in that case the nearest gadget at the supplied position
        # is used as before.
        gadget_id = (
            int(point[2])
            if isinstance(point, tuple) and len(point) == 3
            else None
        )

        children.append(
            BT.MoveAndInteractWithGadget(
                pos=Vec2f(x, y),
                gadget_id=gadget_id,
                search_distance=300.0,
                interaction_distance=220.0,
                interaction_count=2,
                interaction_interval_ms=250,
                timeout_ms=15_000,
                pause_on_combat=False,
                multi_account=False,
                include_self=True,
                log=True,
            )
        )

    if force_drop_after:
        children.append(
            flame_staff.discard()
        )

    children.append(
        BottingTree.EnableCombatTree()
    )

    # When the egg mechanic explicitly drops the staff, do not recover it
    # until the spawned combat has genuinely finished.  Requiring a stable
    # enemy-free window also protects against slightly delayed spawns.
    if force_drop_after:
        children.append(
            WaitUntilNoNearbyEnemies(
                radius=Range.Compass.value,
                clear_for_ms=2_000,
                timeout_ms=120_000,
            )
        )

    if pickup_after:
        children.append(
            flame_staff.pick_up(allow_shrine_skip=False)
        )

    return BT.Sequence(
        name=name,
        children=children,
    )


def WaitForNamedAgent(
    name: str,
    *,
    timeout_ms: int = 60_000,
) -> BehaviorTree:
    def _check(
        node: BehaviorTree.Node,
    ) -> BehaviorTree.NodeState:
        agent_id = int(
            Agent.GetAgentIDByName(name)
            or 0
        )

        if agent_id > 0:
            node.blackboard[
                f"arachni_named_agent_{name}"
            ] = agent_id
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name=f"Wait For {name}",
            condition_fn=_check,
            throttle_interval_ms=500,
            timeout_ms=timeout_ms,
        )
    )


# =============================================================================
# Planner helpers
# =============================================================================


def _clear_with_staff(point: PathPoint, name: str) -> BehaviorTree:
    return BT.Sequence(
        name=f"{name} - Staff Managed",
        children=[flame_staff.fight(name, partial(clear_point, point, name)), flame_staff.pick_up()],
    )


_staff_point_steps = partial(point_steps, build=_clear_with_staff)


# =============================================================================
# Preparation / travel / quest
# =============================================================================

def PreparePartyAndSupplies() -> BehaviorTree:
    already_past_outpost = BT.Sequence(
        name="Skip Rata Preparation - Already Past Rata",
        children=[
            BT.Selector(
                name="Already In Magus Or Arachni",
                children=[
                    BT.IsCurrentMap(
                        MAGUS_STONES,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_1,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_2,
                        log=False,
                    ),
                ],
            ),
            BT.Succeeder(
                "ArachniPreparationAlreadyDone"
            ),
        ],
    )

    normal = BT.Sequence(
        name="Prepare Arachni Party From Rata Sum",
        map_id_or_name=RATA_SUM,
        random_travel=True,
        children=[
            # Inventory maintenance must complete before party formation.
            run.check_bags_in(RATA_SUM),
            run.create_party(),
            run.set_difficulty(),
            run.restock(),
            BT.LogMessage(
                message=(
                    "Arachni party formed and selected "
                    "settings applied."
                ),
                module_name=MODULE_NAME,
            ),
        ],
    )

    return BT.Selector(
        name="Prepare Party And Supplies",
        children=[
            already_past_outpost,
            normal,
        ],
    )


def TravelToMagusStones() -> BehaviorTree:
    skip = BT.Sequence(
        name="Skip Rata Exit",
        children=[
            BT.Selector(
                name="Already In Magus Or Arachni",
                children=[
                    BT.IsCurrentMap(
                        MAGUS_STONES,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_1,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_2,
                        log=False,
                    ),
                ],
            ),
            BT.Succeeder(
                "RataExitAlreadyDone"
            ),
        ],
    )

    normal = BT.Sequence(
        name="Rata Sum To Magus Stones",
        children=[
            BT.IsCurrentMap(
                RATA_SUM,
                log=True,
            ),
            BT.MoveAndExitMap(
                RATA_EXIT,
                target_map_id=MAGUS_STONES,
                timeout_ms=60_000,
                log=True,
            ),
            BT.WaitUntilOnExplorable(
                timeout_ms=30_000
            ),
            BT.Wait(2_000),
        ],
    )

    return BT.Selector(
        name="Travel To Magus Stones",
        children=[
            skip,
            normal,
        ],
    )


def TakeScrambledReinforcements() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Hixx Quest - Already In Dungeon",
        children=[
            BT.Selector(
                name="Already In Arachni",
                children=[
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_1,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_2,
                        log=False,
                    ),
                ],
            ),
            BT.Succeeder(
                "ArachniQuestAlreadyHandled"
            ),
        ],
    )

    already_active = BT.Sequence(
        name="Scrambled Reinforcements Already Active",
        children=[
            BT.IsCurrentMap(
                MAGUS_STONES,
                log=False,
            ),
            BT.IsQuestState(
                quest_id=SCRAMBLED_REINFORCEMENTS_QUEST_ID,
                state="active",
                log=True,
            ),
            BT.Succeeder(
                "ContinueWithActiveArachniQuest"
            ),
        ],
    )

    take = BT.Sequence(
        name="Take Scrambled Reinforcements",
        children=[
            BT.IsCurrentMap(
                MAGUS_STONES,
                log=True,
            ),
            BT.MoveAndDialog(
                HIXX_QUEST_POSITION,
                HIXX_TAKE_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(
                SCRAMBLED_REINFORCEMENTS_QUEST_ID,
                timeout_ms=15_000,
            ),
        ],
    )

    return BT.Selector(
        name="Handle Scrambled Reinforcements",
        children=[
            already_inside,
            already_active,
            take,
        ],
    )


def EnterArachnisHaunt() -> BehaviorTree:
    skip = BT.Sequence(
        name="Skip Arachni Entry - Already Inside",
        children=[
            BT.Selector(
                name="Already In Arachni",
                children=[
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_1,
                        log=False,
                    ),
                    BT.IsCurrentMap(
                        ARACHNI_LEVEL_2,
                        log=False,
                    ),
                ],
            ),
            BT.Succeeder(
                "ArachniEntryAlreadyDone"
            ),
        ],
    )

    normal = BT.Sequence(
        name="Enter Arachni's Haunt",
        children=[
            BT.IsCurrentMap(
                MAGUS_STONES,
                log=True,
            ),
            BT.MoveAndExitMap(
                ARACHNI_ENTRANCE,
                target_map_id=ARACHNI_LEVEL_1,
                timeout_ms=60_000,
                log=True,
            ),
            BT.WaitUntilOnExplorable(
                timeout_ms=30_000
            ),
            BT.Wait(2_000),
        ],
    )

    return BT.Selector(
        name="Enter Arachni's Haunt Or Resume",
        children=[
            skip,
            normal,
        ],
    )

class _RetryWebPassageUntilReachedNode(BehaviorTree.Node):
    """Keep probing the far side until the player physically crosses the web.

    Normal pathfinding can try to route around a still-closed web.  As in the
    EotN barricade cross-check, the far-side coordinate is therefore used as a
    direct movement target and success is based only on the player's real XY.
    """

    def __init__(
        self,
        destination: Vec2f,
        *,
        name: str,
        tolerance: float = 180.0,
        retry_interval_ms: int = 6_000,
    ) -> None:
        super().__init__(
            name=name,
            node_type="RetryWebPassageUntilReached",
            node_category="movement",
        )
        self.destination = destination
        self.tolerance = max(1.0, float(tolerance))
        self.retry_interval_ms = max(500, int(retry_interval_ms))
        self.move = self._coerce_node(
            BT.MoveDirect(
                destination,
                pause_on_combat=False,
                log=True,
            )
        )
        self.attempt_started_at = 0.0

    def get_children(self) -> list[BehaviorTree.Node]:
        return [self.move]

    def reset(self) -> None:
        super().reset()
        self.move.reset()
        self.attempt_started_at = 0.0

    def _destination_reached(self) -> bool:
        x, y = Player.GetXY()
        dx = float(x) - float(self.destination.x)
        dy = float(y) - float(self.destination.y)
        return (
            dx * dx + dy * dy
            <= self.tolerance * self.tolerance
        )

    def _restart_move(self, now: float) -> None:
        self.move.reset()
        self.attempt_started_at = now

    def _tick_impl(self) -> BehaviorTree.NodeState:
        if self._destination_reached():
            return BehaviorTree.NodeState.SUCCESS

        if self.blackboard is not None:
            self.move.blackboard = self.blackboard

        now = time.monotonic()

        if self.attempt_started_at <= 0.0:
            self.attempt_started_at = now
        elif (
            (now - self.attempt_started_at) * 1000.0
            >= self.retry_interval_ms
        ):
            PySystem.Console.Log(
                MODULE_NAME,
                (
                    f"{self.name}: web passage not confirmed; "
                    "retrying direct crossing."
                ),
                PySystem.Console.MessageType.Warning,
            )
            self._restart_move(now)

        move_state = BehaviorTree.Node._normalize_state(
            self.move.tick()
        )

        if self._destination_reached():
            return BehaviorTree.NodeState.SUCCESS

        if move_state != BehaviorTree.NodeState.RUNNING:
            self._restart_move(now)

        return BehaviorTree.NodeState.RUNNING


def CrossWebWithFlameStaff(
    name: str,
    before_point: Vec2f,
    after_point: Vec2f,
    *,
    force_drop_after: bool = False,
) -> BehaviorTree:
    """Carry the staff to a web and verify the player really reaches its far side."""

    children: list[BehaviorTree] = [
        flame_staff.pick_up(allow_shrine_skip=False),
        BT.Move(
            before_point,
            pause_on_combat=False,
            tolerance=180.0,
            log=False,
        ),
        BehaviorTree(
            _RetryWebPassageUntilReachedNode(
                after_point,
                name=f"{name} - Cross And Verify",
                tolerance=180.0,
                retry_interval_ms=6_000,
            )
        ),
    ]

    if force_drop_after:
        children.append(
            flame_staff.discard()
        )

    return BT.Sequence(
        name=name,
        children=children,
    )


# =============================================================================
# Level 1 mechanics
# =============================================================================

def Level1Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 1 Start",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=BT.Sequence(
            name="Start Arachni Level 1",
            children=[
                flame_staff.prepare(),
                run.statistics.start_run(),
                BT.MoveAndDialog(Vec2f(17507.00, 18900.00), dialog_id=0x84, multi_account=True, log=True)
            ],
        ),
    )


def AcquireLevel1Staff() -> BehaviorTree:
    return map_guarded_point(
        name="Acquire Level 1 Flame Staff",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=flame_staff.pick_up(allow_shrine_skip=False),
    )


def CrossLevel1Web1() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 1 Web 1",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=CrossWebWithFlameStaff(
            "Cross First Web With Flame Staff",
            L1_WEB_1_BEFORE,
            L1_WEB_1_AFTER,
        ),
    )


def CrossLevel1Web2() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 1 Web 2",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=CrossWebWithFlameStaff(
            "Cross Second Web With Flame Staff",
            L1_WEB_2_BEFORE,
            L1_WEB_2_AFTER,
        ),
    )


def BurnLevel1EggGroup1() -> BehaviorTree:
    return map_guarded_point(
        name="Burn Level 1 Egg Group 1",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=BurnSpiderEggs(
            "Burn Level 1 Egg Group 1",
            L1_EGG_GROUP_1,
            force_drop_after=True,
            pickup_after=True,
        ),
    )


def BurnLevel1EggGroup2() -> BehaviorTree:
    return map_guarded_point(
        name="Burn Level 1 Egg Group 2",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=BT.Sequence(
            name="Burn Level 1 Egg Group 2 And Recover Key",
            children=[
                BurnSpiderEggs(
                    "Burn Level 1 Egg Group 2",
                    L1_EGG_GROUP_2,
                    force_drop_after=True,
                    pickup_after=False,
                ),
                BT.AddModelToLootWhitelist(
                    DUNGEON_KEY_MODEL_ID
                ),
                BT.Wait(2_000),
                BT.LootItems(
                    distance=Range.SafeCompass.value,
                    timeout_ms=10_000,
                ),
                flame_staff.pick_up(allow_shrine_skip=False),
            ],
        ),
    )


def CrossLevel1Web3AndDiscardStaff() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 1 Web 3 And Drop Staff",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=CrossWebWithFlameStaff(
            "Cross Third Web And Explicitly Drop Staff",
            L1_WEB_3_BEFORE,
            L1_WEB_3_AFTER,
            force_drop_after=True,
        ),
    )


def OpenLevel1DungeonLock() -> BehaviorTree:
    return map_guarded_point(
        name="Open Level 1 Dungeon Lock",
        map_id=ARACHNI_LEVEL_1,
        skip_if_in_maps=(ARACHNI_LEVEL_2,),
        child=BT.MoveAndInteractWithGadget(
            pos=L1_DUNGEON_LOCK,
            gadget_id=None,
            search_distance=800.0,
            interaction_distance=Range.Nearby.value,
            interaction_count=2,
            interaction_interval_ms=750,
            timeout_ms=30_000,
            pause_on_combat=False,
            multi_account=False,
            include_self=True,
            log=True,
        ),
    )


def EnterLevel2() -> BehaviorTree:
    return BT.Sequence(
        name="Enter Arachni Level 2",
        children=[
            map_guarded_point(
                name="Arachni Level 1 Exit",
                map_id=ARACHNI_LEVEL_1,
                skip_if_in_maps=(ARACHNI_LEVEL_2,),
                child=BT.MoveAndExitMap(
                    L1_EXIT_TO_LEVEL_2,
                    target_map_id=ARACHNI_LEVEL_2,
                    timeout_ms=60_000,
                    log=True,
                ),
            ),
            BT.WaitForMapLoad(
                map_id=ARACHNI_LEVEL_2,
                timeout_ms=60_000,
            ),
            run.statistics.start_floor(2),
            BT.Wait(2_000),
        ],
    )


# =============================================================================
# Level 2 mechanics
# =============================================================================

def Level2StartAndAcquireStaff() -> BehaviorTree:
    return map_guarded_point(
        name="Level 2 Start And Staff",
        map_id=ARACHNI_LEVEL_2,
        child=BT.Sequence(
            name="Start Arachni Level 2",
            children=[
                BT.Move(
                    L2_STAFF_POSITION,
                    pause_on_combat=False,
                    tolerance=300.0,
                    log=False,
                ),
                flame_staff.pick_up(allow_shrine_skip=False),
            ],
        ),
    )


def CrossLevel2Web1() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 2 Web 1",
        map_id=ARACHNI_LEVEL_2,
        child=CrossWebWithFlameStaff(
            "Cross Level 2 Web 1",
            L2_WEB_1_BEFORE,
            L2_WEB_1_AFTER,
        ),
    )


def CrossLevel2Web2() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 2 Web 2",
        map_id=ARACHNI_LEVEL_2,
        child=CrossWebWithFlameStaff(
            "Cross Level 2 Web 2",
            L2_WEB_2_BEFORE,
            L2_WEB_2_AFTER,
        ),
    )


def CrossLevel2Web3() -> BehaviorTree:
    return map_guarded_point(
        name="Cross Level 2 Web 3",
        map_id=ARACHNI_LEVEL_2,
        child=CrossWebWithFlameStaff(
            "Cross Level 2 Web 3",
            L2_WEB_3_BEFORE,
            L2_WEB_3_AFTER,
        ),
    )


def BurnLevel2EggGroup1() -> BehaviorTree:
    return map_guarded_point(
        name="Burn Level 2 Egg Group 1",
        map_id=ARACHNI_LEVEL_2,
        child=BurnSpiderEggs(
            "Burn Level 2 Egg Group 1",
            L2_EGG_GROUP_1,
            force_drop_after=True,
            pickup_after=True,
        ),
    )


def BurnLevel2EggGroup2() -> BehaviorTree:
    return map_guarded_point(
        name="Burn Level 2 Egg Group 2",
        map_id=ARACHNI_LEVEL_2,
        child=BurnSpiderEggs(
            "Burn Level 2 Egg Group 2",
            L2_EGG_GROUP_2,
            force_drop_after=False,
            pickup_after=False,
        ),
    )


def ResolveArachniBossFight() -> BehaviorTree:
    return map_guarded_point(
        name="Resolve Arachni Boss Fight",
        map_id=ARACHNI_LEVEL_2,
        child=BT.Sequence(
            name="Resolve Arachni And Final Matriarch",
            children=[
                BT.Wait(8_000),
                flame_staff.fight(
                    "Arachni Final Boss Fight",
                    lambda: BT.MoveAndKill(L2_BOSS_STAGING, clear_area_radius=Range.Compass.value, log=False),
                ),
                flame_staff.pick_up(),
                BT.WaitUntilOutOfCombat(
                    timeout_ms=120_000
                ),
                BT.Wait(3_000),
            ],
        ),
    )


def CollectHixxReward() -> BehaviorTree:
    return map_guarded_point(
        name="Collect Hixx Reward",
        map_id=ARACHNI_LEVEL_2,
        child=BT.Sequence(
            name="Find Hixx And Collect Reward",
            children=[
                WaitForNamedAgent(
                    "Hixx",
                    timeout_ms=60_000,
                ),
                BT.TargetAgentByName(
                    agent_name="Hixx",
                    log=True,
                ),
                BT.InteractTargetAndSendDialog(
                    dialog_id=HIXX_REWARD_DIALOG,
                    multi_account=True,
                    log=True,
                ),
                BT.SendDialog(
                    dialog_id=HIXX_REWARD_DIALOG,
                    multi_account=True,
                    log=True,
                ),
                BT.WaitForQuestCleared(
                    SCRAMBLED_REINFORCEMENTS_QUEST_ID,
                    timeout_ms=15_000,
                ),
            ],
        ),
    )


def OpenFinalChest() -> BehaviorTree:
    return map_guarded_point(
        name="Open Arachni Final Chest",
        map_id=ARACHNI_LEVEL_2,
        child=BT.Sequence(
            name="Open Arachni Spoils Multibox",
            children=[
                run.statistics.count_before(),
                BT.MoveAndInteractWithGadget(
                    pos=L2_FINAL_CHEST_POSITION,
                    gadget_id=None,
                    search_distance=800.0,
                    interaction_distance=Range.Nearby.value,
                    interaction_count=2,
                    interaction_interval_ms=1_000,
                    account_settle_ms=3_000,
                    timeout_ms=90_000,
                    pause_on_combat=False,
                    multi_account=True,
                    include_self=True,
                    log=True,
                    ignore_destination_npcs=False,
                    ignore_destination_gadgets=True,
                ),
                BT.Wait(5_000),
                run.statistics.finish_run(),
                run.statistics.count_after(),
            ],
        ),
    )


def ReturnRetakeAndReenter() -> BehaviorTree:
    return BT.Sequence(
        name="Return To Magus And Prepare Next Arachni Run",
        children=[
            BT.LogMessage(
                message=(
                    "Waiting for the dungeon end countdown "
                    "and return to Magus Stones."
                ),
                module_name=MODULE_NAME,
            ),
            BT.WaitForMapLoad(
                map_id=MAGUS_STONES,
                timeout_ms=190_000,
            ),
            BT.WaitUntilOnExplorable(
                timeout_ms=30_000
            ),
            BT.Wait(2_000),
            BT.MoveAndDialog(
                HIXX_QUEST_POSITION,
                HIXX_TAKE_DIALOG,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(
                SCRAMBLED_REINFORCEMENTS_QUEST_ID,
                timeout_ms=15_000,
            ),
            EnterArachnisHaunt(),
        ],
    )


# =============================================================================
# Bot initialization / execution
# =============================================================================


def get_execution_steps() -> list[
    tuple[
        str,
        Callable[[], BehaviorTree],
    ]
]:
    return [
        ("Initialize Bot", lambda: run.initialize(flame_staff.reset())),
        (
            "Prepare Party And Supplies",
            PreparePartyAndSupplies,
        ),
        (
            "Travel Rata Sum To Magus Stones",
            TravelToMagusStones,
        ),

        *point_steps(
            "Magus Route To Hixx",
            MAGUS_STONES,
            MAGUS_ROUTE_TO_HIXX,
            skip_if_in_maps=(
                ARACHNI_LEVEL_1,
                ARACHNI_LEVEL_2,
            ),
        ),

        (
            "Take Scrambled Reinforcements",
            TakeScrambledReinforcements,
        ),
        (
            "Enter Arachni's Haunt",
            EnterArachnisHaunt,
        ),

        ("Level 1 Start", Level1Start),

        *point_steps(
            "Level 1 Route To First Staff",
            ARACHNI_LEVEL_1,
            L1_ROUTE_TO_FIRST_STAFF,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Acquire Flame Staff",
            AcquireLevel1Staff,
        ),
        (
            "Level 1 Cross Web 1",
            CrossLevel1Web1,
        ),

        *_staff_point_steps(
            "Level 1 Route After Web 1",
            ARACHNI_LEVEL_1,
            L1_ROUTE_AFTER_WEB_1,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Cross Web 2",
            CrossLevel1Web2,
        ),

        *_staff_point_steps(
            "Level 1 Route To Egg Group 1",
            ARACHNI_LEVEL_1,
            L1_ROUTE_TO_EGG_GROUP_1,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Burn Egg Group 1",
            BurnLevel1EggGroup1,
        ),

        *_staff_point_steps(
            "Level 1 Route To Egg Group 2",
            ARACHNI_LEVEL_1,
            L1_ROUTE_TO_EGG_GROUP_2,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Burn Egg Group 2",
            BurnLevel1EggGroup2,
        ),

        *_staff_point_steps(
            "Level 1 Route To Web 3",
            ARACHNI_LEVEL_1,
            L1_ROUTE_TO_WEB_3,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Cross Web 3 And Drop Staff",
            CrossLevel1Web3AndDiscardStaff,
        ),

        *point_steps(
            "Level 1 Route To Dungeon Lock",
            ARACHNI_LEVEL_1,
            L1_ROUTE_TO_LOCK,
            skip_if_in_maps=(ARACHNI_LEVEL_2,),
        ),

        (
            "Level 1 Open Dungeon Lock",
            OpenLevel1DungeonLock,
        ),
        (
            "Level 1 Enter Level 2",
            EnterLevel2,
        ),

        (
            "Level 2 Start And Acquire Staff",
            Level2StartAndAcquireStaff,
        ),

        *_staff_point_steps(
            "Level 2 Route 1",
            ARACHNI_LEVEL_2,
            L2_ROUTE_1,
        ),

        (
            "Level 2 Cross Web 1",
            CrossLevel2Web1,
        ),

        *_staff_point_steps(
            "Level 2 Route 2",
            ARACHNI_LEVEL_2,
            L2_ROUTE_2,
        ),

        (
            "Level 2 Cross Web 2",
            CrossLevel2Web2,
        ),

        *_staff_point_steps(
            "Level 2 Route 3",
            ARACHNI_LEVEL_2,
            L2_ROUTE_3,
        ),

        (
            "Level 2 Cross Web 3",
            CrossLevel2Web3,
        ),

        *_staff_point_steps(
            "Level 2 Route To Egg Room",
            ARACHNI_LEVEL_2,
            L2_ROUTE_TO_EGGS,
        ),

        (
            "Level 2 Burn Egg Group 1",
            BurnLevel2EggGroup1,
        ),
        (
            "Level 2 Burn Egg Group 2",
            BurnLevel2EggGroup2,
        ),
        (
            "Level 2 Resolve Arachni Boss",
            ResolveArachniBossFight,
        ),
        (
            "Level 2 Collect Hixx Reward",
            CollectHixxReward,
        ),
        (
            "Level 2 Open Final Chest",
            OpenFinalChest,
        ),
        (
            "Return / Retake / Re-enter",
            ReturnRetakeAndReenter,
        ),
    ]


def main() -> None:
    run.main(get_execution_steps)


if __name__ == "__main__":
    main()
