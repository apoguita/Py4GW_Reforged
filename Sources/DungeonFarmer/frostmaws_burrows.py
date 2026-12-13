"""Frostmaw's Burrows, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Sifhalla -> Jaga Moraine -> Level 1 (snowball) -> Levels 2 to 4
-> Level 5 (snowball, Frostmaw the Kinslayer, chest).
"""

from __future__ import annotations

from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import AgentModelID
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Title_enums import TitleID
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from . import steps
from .builds import SHIVERPEAKS_PLAYER_TEMPLATES
from .model import HERO_FIGHT
from .model import Dungeon
from .model import HeroBuild
from .model import Point
from .model import Step

SIFHALLA = 643
JAGA_MORAINE = 546
LEVEL_1 = 630
LEVEL_2 = 631
LEVEL_3 = 632
LEVEL_4 = 633
LEVEL_5 = 634

QUEST_COLD_VENGEANCE = 810
QUEST_ACCEPT_DIALOG = 0x832A01
QUEST_REWARD_DIALOG = 0x832A07
LATHAM_MODEL = AgentModelID.LATHAM.value
BURROWS_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_FROSTMAWS_BURROWS.value

TOWN_EXIT: list[Point] = [(14732.36, 22591.97), (16172.98, 22806.55), (16900.0, 22830.0)]

JAGA_PATH: list[Point] = [
    (-9202.36, -21590.34),
    (-8010.68, -18935.76),
    (-8116.08, -14579.48),
    (-8425.41, -12548.05),
    (-8450.02, -10128.42),
    (-8887.21, -7362.70),
    (-6935.84, -5517.69),
    (-4784.04, -3020.46),
    (-4081.30, 174.96),
    (-1113.24, 2075.98),
    (602.50, 4852.32),
    (605.76, 8100.73),
    (15.75, 10129.33),
    (887.83, 13275.95),
    (2001.30, 16280.64),
    (2807.11, 18958.18),
    (1972.66, 21732.93),
    (1278.18, 24506.75),
]
LATHAM: Point = (1025.91, 25481.72)
DUNGEON_ENTRANCE: list[Point] = [(1556.26, 24963.88), (1723.61, 25814.54), (1700.0, 26400.0)]

L1_ENTRY_SHRINE: Point = (-16144.88, 17615.97)
L1_SNOWBALL_START: Point = (-12534.54, 13983.46)
L1_SNOWBALL_LANDING: Point = (-12130.02, 13416.32)
L1_EXIT: list[Point] = [(-10687.08, 11836.65), (-10800.0, 11050.0)]

L2_ENTRY_SHRINE: Point = (19083.29, -3100.83)
L2_AMBUSH_BAIT: Point = (13757.89, -14586.56)
L2_AMBUSH_HEROES: Point = (13716.87, -12583.29)
L2_AMBUSH_FIGHT: Point = (13738.96, -12641.44)
L2_EXIT: list[Point] = [(13949.12, -18752.70), (13950.0, -19400.0)]

L3_ENTRY_SHRINE: Point = (-18533.34, 9900.28)
L3_FIRST_BAIT: Point = (-13860.63, 11725.29)
L3_FIRST_HEROES: Point = (-16190.60, 11567.74)
L3_FIRST_FIGHT: Point = (-15749.74, 11414.38)
L3_SECOND_BAIT: Point = (14150.57, 15503.61)
L3_SECOND_HEROES: Point = (12696.54, 16445.68)
L3_SECOND_FIGHT: Point = (13006.82, 16118.51)
L3_EXIT: list[Point] = [(17519.36, 15666.69), (18600.0, 15800.0)]

L4_ENTRY_SHRINE: Point = (-13809.59, 16850.71)
L4_EXIT: list[Point] = [(-15819.34, -12105.20), (-16500.0, -12600.0)]

L5_ENTRY_SHRINE: Point = (3928.42, -18217.92)
L5_SNOWBALL_START: Point = (3815.32, -17806.90)
L5_SNOWBALL_LANDING: Point = (4029.21, -16480.07)
L5_GATHERING: Point = (9335.11, -14505.16)
BOSS_LOOP: list[Point] = [
    (14552.52, -17537.88),
    (15227.87, -15399.86),
    (17991.94, -16068.67),
    (16184.52, -16735.55),
    (14465.54, -17302.57),
    (15317.18, -15975.95),
]
CHEST_RADIUS = 5000.0

REVIVED_AT_SHRINE_RADIUS = 2000.0

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OASjcMgMJPYTrX48xBNdmfiLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhjQoGYIP3hhWVVaO5imDzLGA'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QdiDNY6x1MdjQOsHWDD', HERO_FIGHT),
    HeroBuild(HeroType.Olias.value, 'OAhjYgHcoO5h9gloMUVlmDzLGA'),
    HeroBuild(HeroType.Norgu.value, 'OQZDAcw7QCVrAIg5ZjQwCXDpDA', HERO_FIGHT),
    HeroBuild(HeroType.Razah.value, 'OQhkAoC8AGKzJY6pBGCmuMwI8iB', HERO_FIGHT),
)


# region Levels 1 and 2


def _cross_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-15326.62, 17240.07),
                (-14654.82, 16460.37),
                (-13949.08, 15526.11),
                (-13290.34, 15118.21),
                (-12589.15, 16123.14),
            ],
            'To Snowball',
        ),
        # The path of the snowball is within fighting and looting reach of the last two points.
        steps.hold_fire(),
        BT.Move((-12942.74, 14284.69), pause_on_combat=False, avoid_obstacles=False),
        BT.Move(L1_SNOWBALL_START, pause_on_combat=False, avoid_obstacles=False),
        steps.protective_spirits(interval_ms=2000),
        steps.cross_one_by_one(L1_SNOWBALL_START, L1_SNOWBALL_LANDING),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along([(-10692.78, 11887.72)], 'Away From Snowball'),
        steps.resume_looting(),
        steps.fight_along([(-11035.61, 12018.64), (-10552.88, 12086.03)], 'To Level 2 Portal'),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


def _level_2_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (18851.07, -3966.53),
                (17812.88, -4577.16),
                (16836.19, -5152.30),
                (16511.35, -6024.33),
                (14824.19, -7040.45),
                (13579.67, -7094.05),
                (12395.61, -6901.50),
                (11993.82, -7825.46),
                (12066.84, -8798.73),
                (12204.84, -9669.14),
                (13034.36, -10913.34),
                (12832.82, -11574.88),
                (13366.93, -11057.35),
                (10720.54, -10235.50),
            ],
            'To Middle Shrine',
        ),
        BT.Wait(3000),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along([(12148.27, -10747.60), (13428.25, -11445.93), (13927.18, -12038.94)], 'To Ambush'),
        steps.pull_enemies(lambda: L2_AMBUSH_BAIT, L2_AMBUSH_HEROES, L2_AMBUSH_FIGHT),
        steps.fight_along(
            [
                (13997.46, -12528.07),
                (14364.43, -14158.62),
                (14034.07, -14417.76),
                (14057.38, -15872.44),
                (13841.90, -16372.93),
                (13766.07, -17628.01),
                (13953.39, -18542.89),
                (13839.18, -18765.72),
            ],
            'To Level 3 Portal',
        ),
        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
    ]


# endregion


# region Levels 3 and 4


def _level_3_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-17459.51, 10531.91), (-16190.60, 11567.74)], 'To First Group'),
        steps.pull_enemies(lambda: L3_FIRST_BAIT, L3_FIRST_HEROES, L3_FIRST_FIGHT),
        steps.fight_along(
            [
                (-15109.77, 11547.42),
                (-15289.93, 11778.42),
                (-14153.34, 12479.54),
                (-12732.61, 13419.55),
                (-10719.29, 14748.05),
                (-10639.61, 15252.04),
            ],
            'First Corridor',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [(-10265.08, 15693.50), (-9531.16, 16541.52), (-8915.18, 15443.65), (-8027.84, 14726.56)], 'Second Corridor'
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [
                (-7173.30, 14729.47),
                (-6570.46, 14762.64),
                (-5327.02, 14781.65),
                (-4519.06, 14765.36),
                (-3534.68, 15449.94),
                (-1744.74, 17095.78),
                (-1467.34, 18940.29),
            ],
            'To Middle Shrine',
        ),
        BT.Wait(3000),
    ]


def _leave_level_3() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-1445.65, 16684.29),
                (-258.55, 16408.79),
                (22.50, 16289.21),
                (458.91, 14844.25),
                (987.77, 13940.77),
                (2399.96, 13809.41),
                (3997.43, 13437.99),
                (4433.23, 13325.33),
                (4395.41, 14271.70),
                (4773.84, 14988.33),
                (5673.85, 16152.36),
            ],
            'Third Corridor',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [(7003.23, 16494.92), (8159.75, 16750.51), (9134.46, 17175.69), (11395.14, 16781.35), (12696.54, 16445.68)],
            'To Last Group',
        ),
        steps.pull_enemies(lambda: L3_SECOND_BAIT, L3_SECOND_HEROES, L3_SECOND_FIGHT),
        steps.fight_along(
            [
                (13848.74, 15766.62),
                (14918.00, 14839.65),
                (15751.12, 13829.25),
                (16850.69, 13787.97),
                (17236.95, 14599.62),
                (17236.99, 15361.53),
            ],
            'To Level 4 Portal',
        ),
        BT.MoveAndExitMap(L3_EXIT, target_map_id=LEVEL_4),
    ]


def _level_4_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-13087.91, 16576.76), (-11646.38, 15979.65), (-12038.07, 15542.13)], 'Entry Corridor'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [(-13102.65, 15093.05), (-12492.21, 14034.73), (-13412.09, 13083.65), (-14569.28, 11555.54)],
            'Northern Caves',
        ),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(-14902.39, 9114.88), (-16357.17, 9664.09)], 'Western Turn'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(-17804.09, 8819.00), (-18193.83, 8235.71), (-19156.21, 7575.98)], 'Western Corridor'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(-19156.33, 5526.35), (-18564.30, 4238.94)], 'Southern Turn'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(-17711.28, 2641.45), (-16315.27, 2405.68)], 'Southern Corridor'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [
                (-15340.94, 2635.77),
                (-14133.86, 1802.69),
                (-13983.26, 601.52),
                (-13329.61, -1080.57),
                (-12082.09, -1269.08),
            ],
            'To Middle Shrine',
        ),
        BT.Wait(3000),
    ]


def _leave_level_4() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-12753.33, -2681.69), (-12894.02, -4285.28)], 'To First Cave'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [(-13119.36, -5947.45), (-13013.19, -6519.09), (-14280.20, -6142.41), (-13293.21, -7833.95)],
            'To Second Cave',
        ),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [
                (-14090.45, -9543.70),
                (-14637.39, -9662.75),
                (-14597.26, -10095.21),
                (-15842.62, -11754.90),
                (-15666.06, -12007.23),
            ],
            'To Level 5 Portal',
        ),
        BT.MoveAndExitMap(L4_EXIT, target_map_id=LEVEL_5),
    ]


# endregion


# region Level 5


def _to_boss_arena() -> BehaviorTree:
    """The whole way from the entry; a party revived at the arena shrine is already there."""

    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        if not steps.near(L5_ENTRY_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return BT.Succeeder('AlreadyPastSnowball')
        return BT.Sequence(
            name='Entry To Boss Arena',
            children=[
                steps.cross_one_by_one(L5_SNOWBALL_START, L5_SNOWBALL_LANDING),
                steps.fight_along([(3469.12, -15729.53), (2831.19, -14456.42)], 'Away From Snowball'),
                steps.resume_looting(),
                steps.fight_along(
                    [(4773.45, -13949.30), (5919.47, -13205.37), (7033.25, -12410.89)], 'To Gathering Point'
                ),
                BT.Wait(5000),
                steps.fight_along([(8492.01, -13719.10)], 'Before Gathering Point'),
                steps.flag_heroes_at(L5_GATHERING),
                BT.Move(L5_GATHERING, pause_on_combat=False, avoid_obstacles=False),
                steps.unflag_heroes(),
                BT.Wait(5000),
                steps.fight_along([(11087.41, -17307.95), (12834.36, -17376.27)], 'To Boss Arena'),
            ],
        )

    return BT.Subtree('Reach Boss Arena', _approach)


def _kill_frostmaw() -> list[BehaviorTree]:
    return [
        _to_boss_arena(),
        steps.fight_until_gadget(BOSS_LOOP, BURROWS_CHEST_GADGET, CHEST_RADIUS, timeout_ms=900_000),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, children: list[BehaviorTree]) -> BehaviorTree:
        return steps.on_map(dungeon, map_id, name, children)

    def _blessing(name: str, map_id: int, shrine: Point) -> BehaviorTree:
        return _step(name, map_id, [steps.use_summoning_stone(), steps.visit_beacon(shrine)])

    return [
        (
            'Leave Sifhalla',
            lambda: _step('Leave Sifhalla', SIFHALLA, [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=JAGA_MORAINE)]),
        ),
        (
            'Jaga Moraine - Reach Latham',
            lambda: _step(
                'Jaga Moraine - Reach Latham',
                JAGA_MORAINE,
                [
                    CoreBT.Party.SetTitle(TitleID.Norn.value),
                    steps.fight_along(JAGA_PATH, 'Cross Jaga Moraine', avoid_obstacles=True),
                ],
            ),
        ),
        (
            'Jaga Moraine - Enter Burrows',
            lambda: _step(
                'Jaga Moraine - Enter Burrows',
                JAGA_MORAINE,
                [
                    steps.accept_quest(dungeon, LATHAM, QUEST_ACCEPT_DIALOG),
                    BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
                ],
            ),
        ),
        ('Level 1 - Blessing', lambda: _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE)),
        ('Level 1 - Exit', lambda: _step('Level 1 - Exit', LEVEL_1, _cross_level_1())),
        ('Level 2 - Blessing', lambda: _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE)),
        (
            'Level 2 - Reach Middle Shrine',
            lambda: _step('Level 2 - Reach Middle Shrine', LEVEL_2, _level_2_to_middle_shrine()),
        ),
        ('Level 2 - Exit', lambda: _step('Level 2 - Exit', LEVEL_2, _leave_level_2())),
        ('Level 3 - Blessing', lambda: _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE)),
        (
            'Level 3 - Reach Middle Shrine',
            lambda: _step('Level 3 - Reach Middle Shrine', LEVEL_3, _level_3_to_middle_shrine()),
        ),
        ('Level 3 - Exit', lambda: _step('Level 3 - Exit', LEVEL_3, _leave_level_3())),
        ('Level 4 - Blessing', lambda: _blessing('Level 4 - Blessing', LEVEL_4, L4_ENTRY_SHRINE)),
        (
            'Level 4 - Reach Middle Shrine',
            lambda: _step('Level 4 - Reach Middle Shrine', LEVEL_4, _level_4_to_middle_shrine()),
        ),
        ('Level 4 - Exit', lambda: _step('Level 4 - Exit', LEVEL_4, _leave_level_4())),
        ('Level 5 - Blessing', lambda: _blessing('Level 5 - Blessing', LEVEL_5, L5_ENTRY_SHRINE)),
        ('Level 5 - Kill Frostmaw', lambda: _step('Level 5 - Kill Frostmaw', LEVEL_5, _kill_frostmaw())),
        (
            'Level 5 - Rewards',
            lambda: _step(
                'Level 5 - Rewards',
                LEVEL_5,
                [steps.collect_rewards(dungeon, LATHAM_MODEL, QUEST_REWARD_DIALOG, BURROWS_CHEST_GADGET)],
            ),
        ),
    ]


DUNGEON = Dungeon(
    key='frostmaws_burrows',
    name="Frostmaw's Burrows",
    quest_id=QUEST_COLD_VENGEANCE,
    route_map_ids=(SIFHALLA, JAGA_MORAINE, LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4, LEVEL_5),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4, LEVEL_5),
    heroes=HEROES,
    player_templates=SHIVERPEAKS_PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=BURROWS_CHEST_GADGET,
)
