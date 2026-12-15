"""Arachni's Haunt, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Rata Sum -> Magus Stones (Commander Hixx's quest) -> Level 1 (poison jets, spider webs, two nests,
dungeon key, lock) -> Level 2 (fire jets, spider webs, two nests, Arachni, chest and quest reward).

Each level has an Asura Flame Staff, carried in hand, that burns the webs closing the way and the
eggs of the nests. The player drops it when dying, and it does not follow to the next level.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import AgentModelID
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.enums_src.Title_enums import TitleID
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from . import steps
from .model import Dungeon
from .model import HeroBuild
from .model import Point
from .model import Step

RATA_SUM = 640
MAGUS_STONES = 569
LEVEL_1 = 584
LEVEL_2 = 585

QUEST_SCRAMBLED_REINFORCEMENTS = 794
QUEST_ACCEPT_DIALOG = 0x831A01
QUEST_REWARD_DIALOG = 0x831A07
QUEST_ATTEMPTS = 3
HIXX_MODEL = AgentModelID.COMMANDER_HIXX.value

DUNGEON_KEY = ModelID.Dungeon_Key.value
FLAME_STAFF = ModelID.Asura_Flame_Staff.value
LEVEL_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_KEY_ROOM.value
ARACHNI_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_ARACHNIS_HAUNT.value
ITEM_EXPECTED_MS = 3_000

TOWN_EXIT: list[Point] = [(16361.56, 14280.44), (16400.0, 13400.0)]

MAGUS_ENTRY_SHRINE: Point = (14826.12, 13140.18)
MAGUS_SECOND_SHRINE: Point = (4774.36, 145.44)
MAGUS_THIRD_SHRINE: Point = (-9353.52, -2730.48)
MAGUS_CAVE_SHRINE: Point = (-10032.87, -17147.89)
CAVE_ENTRANCE: list[Point] = [(-9931.30, -17811.29), (-11319.57, -18498.86), (-11470.0, -19300.0)]

L1_ENTRY_SHRINE: Point = (17448.79, 18871.83)
L1_SECOND_SHRINE: Point = (4957.45, 9692.71)
L1_THIRD_SHRINE: Point = (-16130.52, 851.78)
L1_FIRST_NEST_HEROES: list[Point] = [
    (-19105.54, 8693.83),
    (-19255.11, 8482.52),
    (-19074.24, 8183.67),
    (-18861.42, 8882.58),
    (-18469.26, 8906.65),
    (-18371.54, 8617.28),
    (-18848.52, 8287.50),
]
L1_SECOND_NEST: Point = (-3306.69, 16920.30)
L1_SECOND_NEST_HEROES: list[Point] = [
    (-3485.26, 17131.09),
    (-3582.87, 17345.98),
    (-3401.81, 17451.38),
    (-3045.56, 17219.38),
    (-3137.01, 16963.71),
    (-2936.59, 16799.46),
    (-3264.85, 16700.71),
]
L1_LOCK: Point = (2083.25, 19704.77)
L1_EXIT: list[Point] = [(1996.52, 19529.31), (1650.0, 19900.0)]

L2_ENTRY_SHRINE: Point = (9509.27, 17749.48)
L2_SECOND_SHRINE: Point = (6385.09, 10232.93)
L2_THIRD_SHRINE: Point = (-6819.36, 15565.71)
L2_BEFORE_JETS: Point = (2915.29, 10038.09)
L2_FIRST_NEST_HEROES: Point = (-14107.09, 12199.95)
L2_SECOND_NEST_HEROES: list[Point] = [
    (-16565.46, 11441.20),
    (-16409.13, 11673.08),
    (-16796.43, 12070.04),
    (-17164.69, 12008.99),
    (-17150.70, 11580.38),
    (-17333.90, 12204.65),
    (-16850.71, 12366.17),
]
# The last two points look for spiders left behind at the first nest.
BOSS_LOOP: list[Point] = [
    (-17053.45, 12109.34),
    (-16458.20, 11856.86),
    (-16856.54, 11366.59),
    (-14208.57, 12473.38),
    (-16538.70, 11048.57),
]
CHEST_RADIUS = 5000.0

REACH_MAGUS_SECOND_SHRINE = 'Magus Stones - Reach Second Shrine'
REACH_MAGUS_THIRD_SHRINE = 'Magus Stones - Reach Third Shrine'
REACH_CAVE = "Magus Stones - Reach Arachni's Haunt"
REACH_L1_SECOND_SHRINE = 'Level 1 - Reach Second Shrine'
REACH_L1_THIRD_SHRINE = 'Level 1 - Reach Third Shrine'
BURN_L1_FIRST_NEST = 'Level 1 - Burn First Nest'
TAKE_DUNGEON_KEY = 'Level 1 - Dungeon Key'
REACH_L2_SECOND_SHRINE = 'Level 2 - Reach Second Shrine'
REACH_L2_THIRD_SHRINE = 'Level 2 - Reach Third Shrine'
KILL_ARACHNI = 'Level 2 - Kill Arachni'

# Each shrine with the step that starts there, in route order. The second nest of Level 1
# is closer to the second shrine than to the third.
STEPS_FROM_SHRINES: dict[int, list[tuple[Point, str]]] = {
    MAGUS_STONES: [
        (MAGUS_ENTRY_SHRINE, REACH_MAGUS_SECOND_SHRINE),
        (MAGUS_SECOND_SHRINE, REACH_MAGUS_THIRD_SHRINE),
        (MAGUS_THIRD_SHRINE, REACH_CAVE),
    ],
    LEVEL_1: [
        (L1_ENTRY_SHRINE, REACH_L1_SECOND_SHRINE),
        (L1_SECOND_SHRINE, REACH_L1_THIRD_SHRINE),
        (L1_THIRD_SHRINE, BURN_L1_FIRST_NEST),
    ],
    LEVEL_2: [
        (L2_ENTRY_SHRINE, REACH_L2_SECOND_SHRINE),
        (L2_SECOND_SHRINE, REACH_L2_THIRD_SHRINE),
        (L2_THIRD_SHRINE, KILL_ARACHNI),
    ],
}

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhjYYHbIP5hzQVNaKNncDzLGA'),
    HeroBuild(HeroType.Xandra.value, 'OAKjYhgMpOYTrX48xBNdmQnLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhjQoGYIP3hhWVVaO5imDzLGA'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZizJQDMEKCmuMgPuGD'),
    HeroBuild(HeroType.Olias.value, 'OANDUshvSANUBoBbh4BBE3V1DA'),
    HeroBuild(HeroType.Norgu.value, 'OQREAZwTdI9CsCgAmn9JYJUG0DA'),
    HeroBuild(HeroType.Razah.value, 'OQlkAkC8QdizJQDY6yADBOsHWDD'),
)

PLAYER_TEMPLATES = {
    'Warrior': 'OQgjENVsITtlXTlTVT3k0gMTvFA',
    'Ranger': 'OggicxiM1WeNVOVNdTOAyMVcAA',
    'Monk': 'Owgj4wQjITtlXTlTVT2kDgMT3DA',
    'Necromancer': 'OAhjYMHsITtlXTlTVT2kDgMT7BA',
    'Mesmer': 'OQhjAMCsITtlXTlTVT3kDgMTNBA',
    'Elementalist': 'OghjkwMjITtlXTlTVT2kDgMTwCA',
    'Assassin': 'Owhi8xiM1WeNVOVNdTOAyMFBBA',
    'Ritualist': 'OACjAyiM5QtlXTlTVT3kDgMTQTA',
    'Paragon': 'OQijIymM6QtlXTlTVT3kDgMT1YA',
    'Dervish': 'OgijIyrM7QtlXTlTVT3k0gMT8XA',
}


def _collect_staff() -> BehaviorTree:
    return steps.collect_bundle(FLAME_STAFF, ITEM_EXPECTED_MS, 'Flame Staff')


def _carry_staff(points: Sequence[Point], name: str) -> BehaviorTree:
    return steps.carry_along(points, name, FLAME_STAFF, 'Flame Staff')


def _burn_web(stand: Point, beyond: Point) -> BehaviorTree:
    return steps.burn_web(stand, beyond, FLAME_STAFF)


def _burn_eggs(stand: Point, gadget_ids: Sequence[int]) -> BehaviorTree:
    return steps.burn_eggs(stand, gadget_ids, FLAME_STAFF)


def _surround_nest(hero_spots: Sequence[Point], player_spot: Point) -> list[BehaviorTree]:
    """Post the heroes around a nest, until `unflag_heroes`, and prepare them for the spiders."""
    return [
        *[BT.FlagHero(position, *spot) for position, spot in enumerate(hero_spots, start=1)],
        BT.Move(player_spot, pause_on_combat=False, avoid_obstacles=False),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
    ]


# region Magus Stones


def _magus_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(13994.17, 12193.04), (11881.57, 11625.64)], 'Leave First Shrine'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along(
            [
                (11423.41, 9622.20),
                (11360.24, 8084.87),
                (9550.54, 7736.93),
                (8279.44, 5883.40),
                (8071.33, 4086.14),
                (6622.77, 2814.89),
                (5920.25, 1297.56),
                MAGUS_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
        BT.Wait(3000),
    ]


def _magus_to_third_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (3301.51, -868.80),
                (-121.50, -1584.16),
                (-3392.73, -1542.49),
                (-5134.90, -2754.12),
                MAGUS_THIRD_SHRINE,
            ],
            'To Third Shrine',
        ),
        BT.Wait(3000),
    ]


def _magus_to_cave() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-8518.09, -5303.18),
                (-8220.53, -8241.41),
                (-9932.84, -10764.30),
                (-10782.12, -12648.87),
                (-10734.16, -15004.55),
                (-9665.13, -17120.73),
                MAGUS_CAVE_SHRINE,
            ],
            "To Arachni's Haunt",
        ),
        BT.Wait(3000),
    ]


def _accept_quest(dungeon: Dungeon) -> BehaviorTree:
    """Ask Commander Hixx by model: other characters stand near the entrance."""

    def _attempt(index: int) -> BehaviorTree:
        return BT.Sequence(
            name=f'Accept Quest (attempt {index})',
            children=[
                BT.MoveAndDialogByModelID(HIXX_MODEL, QUEST_ACCEPT_DIALOG),
                BT.WaitForQuestState(dungeon.quest_id, 'active', timeout_ms=5000),
            ],
        )

    return BT.Selector(
        name='Accept Quest',
        children=[
            BT.IsQuestState(dungeon.quest_id, 'active'),
            *[_attempt(index) for index in range(1, QUEST_ATTEMPTS + 1)],
            steps.stop_bot(f'The quest of {dungeon.name} could not be accepted. Is it available on this character?'),
        ],
    )


# endregion


# region Level 1


def _level_1_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(16479.05, 18287.76), (14599.39, 19153.18), (13146.59, 19506.33)], 'To Flame Staff'),
        _collect_staff(),
        _burn_web((12189.54, 19543.39), (11339.31, 19371.03)),
        steps.cross_jets((10053.07, 18845.02)),
        _carry_staff(
            [
                (9118.08, 17327.62),
                (8660.36, 16130.49),
                (7393.57, 14116.07),
                (6010.27, 12452.73),
                (5890.43, 10323.93),
                L1_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
        BT.Wait(3000),
    ]


def _level_1_to_third_shrine() -> list[BehaviorTree]:
    return [
        _carry_staff([(4756.97, 9878.95)], 'Leave Second Shrine'),
        steps.cross_jets((3965.16, 9182.34)),
        _carry_staff(
            [
                (2828.16, 8575.14),
                (1844.72, 8449.62),
                (764.47, 10034.79),
                (-234.83, 9504.12),
                (-1555.10, 8212.21),
                (-3021.14, 7379.33),
                (-3962.44, 6787.27),
                (-3194.53, 4840.74),
                (-5169.04, 3499.67),
                (-7846.41, 1791.80),
                (-9390.11, 870.00),
                (-10816.64, 74.23),
            ],
            'To Lok The Mischievous',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        _carry_staff([(-11756.18, 1623.04), (-12579.32, 3012.67), (-13742.64, 2726.10)], 'Kill Lok The Mischievous'),
        _burn_web((-14542.28, 2254.17), (-15279.37, 1974.55)),
        _carry_staff([L1_THIRD_SHRINE], 'To Third Shrine'),
        BT.Wait(3000),
    ]


def _burn_level_1_first_nest() -> list[BehaviorTree]:
    return [
        _carry_staff([(-18236.54, 1899.63)], 'To Poison Jets'),
        steps.cross_jets((-18446.93, 3076.77)),
        _carry_staff([(-18368.97, 3479.84)], 'To More Poison Jets'),
        steps.cross_jets((-18060.67, 4400.18)),
        steps.cross_jets((-16447.09, 4546.23)),
        steps.cross_jets((-15320.69, 5109.67)),
        steps.cross_jets((-15112.10, 6128.56)),
        _carry_staff([(-15755.52, 8383.44), (-18857.99, 8637.69)], 'To First Nest'),
        *_surround_nest(L1_FIRST_NEST_HEROES, (-18812.59, 8612.48)),
        _burn_eggs((-18716.59, 8254.86), (8545, 8813, 8812)),
        _burn_eggs((-18826.58, 9023.68), (8811, 8398)),
        _carry_staff(
            [(-18920.75, 8631.09), (-18327.21, 8376.28), (-18321.32, 9193.27), (-19134.06, 8374.57)],
            'Clear First Nest',
        ),
        steps.unflag_heroes(),
        _carry_staff(
            [
                (-17905.60, 9442.46),
                (-17185.16, 11476.15),
                (-14663.17, 12071.88),
                (-12825.80, 11949.66),
                (-11096.35, 14338.21),
                (-8273.95, 15797.19),
                (-6262.50, 16227.46),
                L1_SECOND_NEST,
            ],
            'To Second Nest',
        ),
    ]


def _take_dungeon_key() -> list[BehaviorTree]:
    return [
        _collect_staff(),
        _carry_staff([L1_SECOND_NEST], 'Reach Second Nest'),
        *_surround_nest(L1_SECOND_NEST_HEROES, (-3216.56, 17105.90)),
        _burn_eggs((-2789.76, 17025.86), (8817, 8814, 8815)),
        _burn_eggs((-3078.79, 16726.49), (8816, 8818)),
        _carry_staff(
            [(-3148.40, 16915.89), (-3264.85, 16700.71), (-3148.40, 16915.89), (-3485.26, 17131.09)],
            'Clear Second Nest',
        ),
        steps.unflag_heroes(),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
        # Some spiders run off to this side with the key.
        _carry_staff([(-3565.45, 17257.50), (-933.57, 17953.26), (21.53, 16957.36)], 'Look For Dungeon Key'),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        _burn_web((319.44, 16867.74), (1095.01, 16521.30)),
        # The staff is kept up to the portal: a closed gate sends the run back to the second nest.
        _carry_staff([(2374.80, 16570.28), (3729.18, 17761.38), (2302.02, 19449.00)], 'To Level 2 Portal'),
        steps.open_lock(L1_LOCK, LEVEL_LOCK_GADGET),
        BT.Wait(3000),
        BT.Selector(
            name='Enter Level 2',
            children=[
                BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
                steps.restart_from(TAKE_DUNGEON_KEY, 'The gate to Level 2 is still closed.'),
            ],
        ),
    ]


# endregion


# region Level 2


def _level_2_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(10712.55, 17166.44), (12709.84, 16605.11), (12926.95, 17038.88)], 'To Flame Staff'),
        _collect_staff(),
        _carry_staff(
            [
                (12709.84, 16605.11),
                (10712.55, 17166.44),
                (7796.09, 16816.38),
                (6668.55, 14886.73),
                (8210.15, 13029.56),
                (7175.15, 11496.18),
                L2_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
        BT.Wait(3000),
    ]


def _level_2_to_third_shrine() -> list[BehaviorTree]:
    return [
        _carry_staff([(5138.98, 10202.06), (3223.59, 9871.00)], 'To Fire Jets'),
        steps.flag_heroes_at(L2_BEFORE_JETS),
        BT.Move(L2_BEFORE_JETS, pause_on_combat=False, avoid_obstacles=False),
        steps.cross_jets((2136.37, 10481.67)),
        _carry_staff([(394.47, 11420.36)], 'To Spider Web'),
        _burn_web((-152.14, 11874.62), (-734.77, 12320.93)),
        _carry_staff(
            [
                (-2128.40, 12347.79),
                (-3472.13, 12480.56),
                (-4694.02, 11476.46),
                (-6106.69, 11770.56),
                (-7595.82, 12230.40),
                (-7788.16, 13479.68),
                (-7349.56, 14949.23),
                L2_THIRD_SHRINE,
            ],
            'To Third Shrine',
        ),
        BT.Wait(3000),
    ]


def _kill_arachni() -> list[BehaviorTree]:
    return [
        _carry_staff(
            [
                (-7669.18, 17510.01),
                (-9348.07, 18223.84),
                (-11872.65, 18347.11),
                (-13820.34, 18446.51),
                (-15465.95, 17511.27),
            ],
            'To Last Spider Web',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        _burn_web((-15384.81, 16272.87), (-15266.50, 15270.05)),
        _carry_staff([(-14031.47, 13904.16), (-14132.48, 12047.29)], 'To First Nest'),
        steps.flag_heroes_at(L2_FIRST_NEST_HEROES, held_in_battle=True),
        _burn_eggs((-13555.05, 11879.77), (8823, 8821, 8822)),
        _carry_staff([(-14348.68, 12017.71)], 'Round First Nest'),
        _burn_eggs((-14176.01, 11767.62), (8819, 8820)),
        _carry_staff([(-14348.68, 12017.71)], 'Clear First Nest'),
        steps.unflag_heroes(),
        _carry_staff(
            [(-14244.87, 12362.38), (-13770.38, 12575.31), (-15282.37, 11186.13), (-16926.63, 11549.24)],
            'To Second Nest',
        ),
        *_surround_nest(L2_SECOND_NEST_HEROES, (-16929.59, 11926.60)),
        _burn_eggs((-17237.95, 11383.30), (8827, 8565)),
        _carry_staff([(-16443.57, 11834.64)], 'Round Second Nest'),
        _burn_eggs((-17333.62, 11677.66), (8826, 8824, 8825)),
        steps.unflag_heroes(),
        steps.fight_until_gadget(BOSS_LOOP, ARACHNI_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _route_step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return _step(
            name,
            map_id,
            lambda: [
                steps.never_loot(FLAME_STAFF),
                steps.go_back_if_revived_earlier(name, STEPS_FROM_SHRINES[map_id]),
                *build(),
            ],
        )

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
        _step('Leave Rata Sum', RATA_SUM, lambda: [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=MAGUS_STONES)]),
        _step(
            'Magus Stones - Blessing',
            MAGUS_STONES,
            lambda: [CoreBT.Party.SetTitle(TitleID.Asuran.value), steps.visit_beacon(MAGUS_ENTRY_SHRINE)],
        ),
        _route_step(REACH_MAGUS_SECOND_SHRINE, MAGUS_STONES, _magus_to_second_shrine),
        _route_step(REACH_MAGUS_THIRD_SHRINE, MAGUS_STONES, _magus_to_third_shrine),
        _route_step(REACH_CAVE, MAGUS_STONES, _magus_to_cave),
        _route_step(
            "Magus Stones - Enter Arachni's Haunt",
            MAGUS_STONES,
            lambda: [_accept_quest(dungeon), BT.MoveAndExitMap(CAVE_ENTRANCE, target_map_id=LEVEL_1)],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _route_step(REACH_L1_SECOND_SHRINE, LEVEL_1, _level_1_to_second_shrine),
        _route_step(REACH_L1_THIRD_SHRINE, LEVEL_1, _level_1_to_third_shrine),
        _route_step(BURN_L1_FIRST_NEST, LEVEL_1, _burn_level_1_first_nest),
        _route_step(TAKE_DUNGEON_KEY, LEVEL_1, _take_dungeon_key),
        _route_step('Level 1 - Exit', LEVEL_1, _leave_level_1),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _route_step(REACH_L2_SECOND_SHRINE, LEVEL_2, _level_2_to_second_shrine),
        _route_step(REACH_L2_THIRD_SHRINE, LEVEL_2, _level_2_to_third_shrine),
        _route_step(KILL_ARACHNI, LEVEL_2, _kill_arachni),
        _step(
            'Level 2 - Rewards',
            LEVEL_2,
            lambda: [
                steps.collect_rewards(dungeon, HIXX_MODEL, QUEST_REWARD_DIALOG, ARACHNI_CHEST_GADGET, chest_first=True)
            ],
        ),
    ]


DUNGEON = Dungeon(
    key='arachnis_haunt',
    name="Arachni's Haunt",
    quest_id=QUEST_SCRAMBLED_REINFORCEMENTS,
    route_map_ids=(RATA_SUM, MAGUS_STONES, LEVEL_1, LEVEL_2),
    dungeon_map_ids=(LEVEL_1, LEVEL_2),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=ARACHNI_CHEST_GADGET,
)
