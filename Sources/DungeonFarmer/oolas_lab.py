"""Oola's Lab, ported from the Oola's Lab BT widget (itself from "13 - Oolas Lab.au3").

Run: Rata Sum (Oola's quest) -> Magus Stones -> Level 1 (dungeon key and lock) -> Level 2 (Flux Matrix
golem, dungeon key and lock) -> Level 3 (last fight, chest) -> reward in Rata Sum.

On Level 2 a Malfunctioning Enduring Golem guards the key. It only takes damage from Flux Matrices:
pick one up, charge it at the loader, carry it to the golem and drop it there, until the golem dies.
"""

from __future__ import annotations

from collections.abc import Callable

from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.enums_src.GameData_enums import Range
from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import AgentModelID
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.enums_src.Title_enums import TitleID
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Py4GWCoreLib.Routines import Routines
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from . import builds
from . import steps
from .model import Dungeon
from .model import HeroBuild
from .model import Point
from .model import Step

RATA_SUM = 640
MAGUS_STONES = 569
LEVEL_1 = 578
LEVEL_2 = 579
LEVEL_3 = 580

QUEST_LITTLE_WORKSHOP_OF_HORRORS = 827
# Inferred from the 0x8<quest>01 / 0x8<quest>07 pattern of the other dungeon quests; both worked live (2026-12-12).
QUEST_ACCEPT_DIALOG = 0x833B01
QUEST_REWARD_DIALOG = 0x833B07
OOLA: Point = (16024.0, 18468.0)

DUNGEON_KEY = ModelID.Dungeon_Key.value
FLUX_MATRIX = ModelID.Flux_Matrix.value
FLUX_GOLEM = AgentModelID.MALFUNCTIONING_ENDURING_GOLEM.value
LEVEL_1_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_KEY_ROOM.value
LEVEL_2_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON.value
OOLA_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_OOLAS_LAB.value
ITEM_EXPECTED_MS = 3_000

TOWN_EXIT: list[Point] = [(15282.0, 16762.0), (16466.0, 14159.0), (16350.0, 13500.0)]

MAGUS_ENTRY_SHRINE: Point = (14826.12, 13140.18)
MAGUS_ROUTE: list[Point] = [
    (9577.0, 9084.0),
    (7546.0, 11131.0),
    (5679.0, 14051.0),
    (2169.0, 13586.0),
    (725.0, 14403.0),
    (-2036.0, 12282.0),
    (-8071.0, 13775.0),
    (-11306.0, 16298.0),
    (-18157.0, 12585.0),
    (-19310.0, 8216.0),
    (-20086.0, 8111.0),
]
LAB_ENTRANCE: list[Point] = [(-20270.0, 8080.0)]

L1_ENTRY_SHRINE: Point = (18593.0, -2488.0)
L1_ROUTE: list[Point] = [
    (16334.0, -1733.0),
    (14113.0, -1109.0),
    (11413.0, -240.0),
    (9894.0, -470.0),
    (7283.0, -125.0),
    (5417.0, 1050.0),
    (3916.0, 3131.0),
    (6804.0, 4698.0),
    (4373.0, 5661.0),
    (1043.0, 5824.0),
    (-1053.0, 7664.0),
    (-1946.0, 8359.0),
    (-1809.0, 11710.0),
    (-2475.0, 13801.0),
    (-6297.0, 15760.0),
    (-8931.0, 16239.0),
    (-12272.0, 14565.0),
    (-14100.0, 12931.0),
    (-17567.0, 7660.0),
    (-16947.0, 5722.0),
    (-15680.0, 2638.0),
    (-14968.0, 1540.0),
]
L1_LOCK: Point = (-16724.0, -889.0)
L1_EXIT: list[Point] = [(-17600.0, -570.0)]

L2_ENTRY_SHRINE: Point = (19087.0, -19809.0)
L2_ROUTE: list[Point] = [
    (17841.0, -17192.0),
    (18331.0, -13591.0),
    (16783.0, -12647.0),
    (14750.0, -13529.0),
    (13199.0, -12214.0),
    (10829.0, -11288.0),
    (8812.0, -10670.0),
    (6285.0, -9975.0),
    (3112.0, -9392.0),
    (3511.0, -11050.0),
    (2008.0, -11783.0),
    (327.0, -12874.0),
    (-4523.0, -11588.0),
    (-7009.0, -10386.0),
    (-10242.0, -10288.0),
]
# The source walks here with fighting off, right before the golem.
L2_BEFORE_GOLEM: Point = (-10237.0, -7304.0)
FLUX_LOADER: Point = (-7121.0, -9728.0)
TO_FLUX_LOADER: list[Point] = [(-10786.0, -8935.0), (-9940.0, -10555.0)]
BACK_TO_GOLEM: Point = (-10421.80, -9864.97)
GOLEM_KEY_DROP: list[Point] = [(-10890.95, -9301.77), (-10464.18, -7148.66)]
L2_TO_LOCK: list[Point] = [
    (-10786.0, -8935.0),
    (-9940.0, -10555.0),
    (-7428.0, -10507.0),
    (-904.0, -14182.0),
    (3759.0, -16951.0),
]
L2_LOCK: Point = (4133.0, -17526.0)
L2_EXIT: list[Point] = [(4449.0, -17209.0), (6283.0, -19443.0), (6785.0, -20737.0), (6600.0, -21200.0)]

L3_ENTRY_SHRINE: Point = (-14843.0, 8081.0)
L3_ROUTE: list[Point] = [
    (-12231.0, 10347.0),
    (-12898.0, 14540.0),
    (-15512.0, 15773.0),
    (-17266.0, 14435.0),
    (-18527.0, 14353.0),
    (-16969.0, 13183.0),
    (-18092.0, 13489.0),
]
LAST_FIGHT: Point = (-18092.0, 13489.0)
END_CHEST: Point = (-18550.0, 13076.0)

GOLEM_SEARCH_RADIUS = Range.Compass.value
GOLEM_DROP_RANGE = 150.0
GOLEM_GONE_MS = 1_500
GOLEM_APPROACH_TIMEOUT_MS = 60_000
GOLEM_TIMEOUT_MS = 300_000
GOLEM_MOVE_INTERVAL_MS = 250
LOADER_CLICK_MS = 3_000
FLUX_DROP_MS = 3_000
LAST_FIGHT_CLEAR_MS = 5_000

# Same team as Bloodstone Caves: the source has no hero builds of its own for a heroes-only party.
HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdwOUVlmTuo5w8iB'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8Qdi0JQTAO1BopTGgHmGG'),
    HeroBuild(HeroType.Ogden.value, 'OwAT0GHD5xndPwrW/u4Fp6jGBA'),
    HeroBuild(HeroType.Norgu.value, 'OQhkAoB8AGK0LwKACIHUeWGARwFD'),
    HeroBuild(HeroType.Razah.value, 'OQhkAoC8AGKyJoBNxQY6ZARcxA'),
)

_State = BehaviorTree.NodeState


# region Flux golem


def _golem() -> int:
    return Routines.Agents.GetNearestAliveAgentByModelID(FLUX_GOLEM, GOLEM_SEARCH_RADIUS)


def _golem_alive() -> BehaviorTree:
    return BehaviorTree(BehaviorTree.ConditionNode(name='GolemAlive', condition_fn=lambda: bool(_golem())))


def _golem_gone() -> BehaviorTree:
    """Succeed once no living golem has been seen for a moment: agent arrays flicker."""
    gone_since: int | None = None

    def _check() -> BehaviorTree.NodeState:
        nonlocal gone_since
        now = int(Utils.GetBaseTimestamp())
        if _golem():
            gone_since = None
            return _State.FAILURE
        if gone_since is None:
            gone_since = now
        return _State.SUCCESS if now - gone_since >= GOLEM_GONE_MS else _State.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name='GolemGone', action_fn=_check))


def _walk_to_golem() -> BehaviorTree:
    """Follow the golem until close enough to drop the matrix on it; plain moves do not chase a walking target."""
    last_move_ms = 0

    def _chase() -> BehaviorTree.NodeState:
        nonlocal last_move_ms
        golem = _golem()
        if not golem:
            return _State.SUCCESS
        x, y = Agent.GetXY(golem)
        if steps.near((x, y), GOLEM_DROP_RANGE):
            return _State.SUCCESS
        now = int(Utils.GetBaseTimestamp())
        if now - last_move_ms >= GOLEM_MOVE_INTERVAL_MS:
            Player.Move(x, y)
            last_move_ms = now
        return _State.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name='WalkToGolem', condition_fn=_chase, throttle_interval_ms=50, timeout_ms=GOLEM_APPROACH_TIMEOUT_MS
        )
    )


def _flux_cycle() -> BehaviorTree:
    """One charge: take a matrix, load it, carry it to the golem and drop it there."""
    return BT.Sequence(
        name='Flux Cycle',
        children=[
            BT.Selector(
                name='Take Flux Matrix',
                children=[
                    BehaviorTree(
                        BehaviorTree.ConditionNode(
                            name='HoldingMatrix', condition_fn=lambda: Agent.IsHoldingItem(Player.GetAgentID())
                        )
                    ),
                    BT.PickupGroundItemByModelID(FLUX_MATRIX, max_distance=10_000.0, timeout_ms=30_000),
                ],
            ),
            BT.Wait(2000),
            BT.Move(TO_FLUX_LOADER, pause_on_combat=False, tolerance=250.0, avoid_obstacles=False),
            BT.MoveAndInteractWithGadget(
                pos=FLUX_LOADER,
                search_distance=1_500.0,
                interaction_count=1,
                interaction_interval_ms=LOADER_CLICK_MS,
                timeout_ms=30_000,
                pause_on_combat=False,
            ),
            BT.Move(BACK_TO_GOLEM, pause_on_combat=False, tolerance=250.0, avoid_obstacles=False),
            _walk_to_golem(),
            BT.DropBundle(),
            BT.Wait(FLUX_DROP_MS),
        ],
    )


def _drop_matrix() -> BehaviorTree:
    """A matrix still in hand after the golem only takes the weapon's place."""
    return BT.Selector(
        name='Drop Leftover Matrix',
        children=[
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name='HandsEmpty', condition_fn=lambda: not Agent.IsHoldingItem(Player.GetAgentID())
                )
            ),
            BT.DropBundle(),
        ],
    )


def _kill_golem() -> list[BehaviorTree]:
    # A restarted step finds the golem already dead and goes straight for the key.
    feed = BT.Sequence(
        name='Feed Golem',
        children=[
            _golem_alive(),
            BehaviorTree(
                BehaviorTree.RepeaterUntilSuccessNode(
                    BT.Sequence(name='Flux Round', children=[_flux_cycle(), _golem_gone()]).root,
                    timeout_ms=GOLEM_TIMEOUT_MS,
                    name='RepeatUntilGolemDead',
                )
            ),
        ],
    )
    return [
        # Looting would pick matrices up again after the golem, and swap them forever.
        steps.never_loot(FLUX_MATRIX),
        steps.hold_fire(),
        BT.Move(L2_BEFORE_GOLEM, pause_on_combat=False, avoid_obstacles=False),
        BT.Selector(name='Kill Golem', children=[feed, _golem_gone()]),
        _drop_matrix(),
        BT.Move(GOLEM_KEY_DROP, pause_on_combat=False, tolerance=150.0, avoid_obstacles=False),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
        BottingTree.EnableCombatTree(),
        steps.resume_looting(),
    ]


# endregion


def _claim_reward() -> BehaviorTree:
    return BT.MoveAndDialog(OOLA, QUEST_REWARD_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS)


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _blessing(name: str, map_id: int, shrine: Point) -> Step:
        return _step(
            name,
            map_id,
            lambda: [
                CoreBT.Party.SetTitle(TitleID.Deldrimor.value),
                steps.use_summoning_stone(),
                steps.visit_beacon(shrine),
            ],
        )

    return [
        _step(
            'Leave Rata Sum',
            RATA_SUM,
            lambda: [
                steps.accept_quest(dungeon, OOLA, QUEST_ACCEPT_DIALOG),
                BT.MoveAndExitMap(TOWN_EXIT, target_map_id=MAGUS_STONES),
            ],
        ),
        _step(
            'Magus Stones - Blessing',
            MAGUS_STONES,
            lambda: [CoreBT.Party.SetTitle(TitleID.Asuran.value), steps.visit_beacon(MAGUS_ENTRY_SHRINE)],
        ),
        _step(
            "Magus Stones - Enter Oola's Lab",
            MAGUS_STONES,
            lambda: [
                steps.fight_along(MAGUS_ROUTE, "To Oola's Lab"),
                BT.MoveAndExitMap(LAB_ENTRANCE, target_map_id=LEVEL_1),
            ],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _step(
            'Level 1 - Dungeon Key',
            LEVEL_1,
            lambda: [steps.fight_along(L1_ROUTE, 'To Dungeon Key'), steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS)],
        ),
        _step(
            'Level 1 - Exit',
            LEVEL_1,
            lambda: [
                steps.open_lock(L1_LOCK, LEVEL_1_LOCK_GADGET),
                BT.Wait(3000),
                BT.Selector(
                    name='Enter Level 2',
                    children=[
                        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
                        steps.restart_from('Level 1 - Dungeon Key', 'The gate to Level 2 is still closed.'),
                    ],
                ),
            ],
        ),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _step('Level 2 - To Golem', LEVEL_2, lambda: [steps.fight_along(L2_ROUTE, 'To Golem')]),
        _step('Level 2 - Kill Golem', LEVEL_2, _kill_golem),
        _step(
            'Level 2 - Exit',
            LEVEL_2,
            lambda: [
                steps.fight_along(L2_TO_LOCK, 'To Lock'),
                steps.open_lock(L2_LOCK, LEVEL_2_LOCK_GADGET),
                BT.Wait(3000),
                BT.Selector(
                    name='Enter Level 3',
                    children=[
                        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
                        steps.restart_from('Level 2 - Kill Golem', 'The gate to Level 3 is still closed.'),
                    ],
                ),
            ],
        ),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _step(
            'Level 3 - Last Fight',
            LEVEL_3,
            lambda: [
                steps.fight_along(L3_ROUTE, 'To Last Fight'),
                BT.WaitForClearEnemiesInArea(
                    LAST_FIGHT[0], LAST_FIGHT[1], radius=Range.Spirit.value, stable_clear_ms=LAST_FIGHT_CLEAR_MS
                ),
            ],
        ),
        # The next town step claims the quest reward from Oola.
        _step(
            'Level 3 - Rewards',
            LEVEL_3,
            lambda: [
                BT.Wait(3000),
                BT.Move(END_CHEST, pause_on_combat=False, avoid_obstacles=False),
                steps.loot_end_chest(OOLA_CHEST_GADGET),
                steps.record_result(dungeon),
            ],
        ),
    ]


DUNGEON = Dungeon(
    key='oolas_lab',
    name="Oola's Lab",
    quest_id=QUEST_LITTLE_WORKSHOP_OF_HORRORS,
    route_map_ids=(RATA_SUM, MAGUS_STONES, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=builds.PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=OOLA_CHEST_GADGET,
    claim_reward_in_town=_claim_reward,
)
