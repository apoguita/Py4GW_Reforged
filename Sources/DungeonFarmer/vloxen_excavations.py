"""Vloxen Excavations, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Umbral Grotto (Molenin's quest) -> Level 1 (boss key and lock) -> Level 2 (four gearbox doors,
dungeon key and lock, brittle wall) -> Level 3 (boss key and lock, Zoldark the Unholy, chest)
-> reward in Umbral Grotto.

Each gearbox needs a Master Gear, dropped nearby and carried in hand.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.enums_src.Hero_enums import HeroType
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

UMBRAL_GROTTO = 639
LEVEL_1 = 604
LEVEL_2 = 605
LEVEL_3 = 606

QUEST_DREDGING_THE_DEPTHS = 828
QUEST_ACCEPT_DIALOG = 0x833C01
QUEST_REWARD_DIALOG = 0x833C07
MOLENIN: Point = (-24734.23, 11842.46)

BOSS_KEY = ModelID.Boss_Key.value
DUNGEON_KEY = ModelID.Dungeon_Key.value
MASTER_GEAR = ModelID.Master_Gear.value
# These gadget ids are shared with Bogroot Growths (boss lock) and Darkrime Delves (powder keg).
BOSS_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_BOSS_BOGROOT_GROWTHS.value
DUNGEON_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON.value
GEARBOX_GADGET = GadgetModelID.GEARBOX_VLOXEN_EXCAVATIONS.value
KEG_GADGET = GadgetModelID.DWARVEN_POWDER_KEG_DARKRIME_DELVES.value
ZOLDARK_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_VLOXEN_EXCAVATIONS.value

# Waits for an item to drop: short where it only may lie around, long where it has to be.
ITEM_PASSING_MS = 1_000
ITEM_EXPECTED_MS = 3_000

TOWN_EXIT: list[Point] = [(-25031.61, 11350.42), (-25900.0, 10750.0)]

L1_ENTRY_SHRINE: Point = (-13833.55, 19224.39)
L1_BEFORE_ROCK: Point = (-15903.08, 7179.44)
L1_ROCK_PATH: Point = (-16412.41, 5098.74)
L1_BEYOND_ROCK: Point = (-17151.0, 3012.0)
L1_LAST_SHRINE: Point = (-13233.17, -10367.66)
L1_TO_BOSS_KEY: list[Point] = [
    (-9661.54, -8094.25),
    (-8263.11, -8681.05),
    (-7779.47, -9563.11),
    (-7015.26, -10162.46),
    (-6277.48, -10446.44),
]
L1_HERO_SPOTS: list[Point] = [
    (-5973.44, -10282.90),
    (-6141.81, -10275.84),
    (-6439.68, -10455.38),
    (-6374.56, -10783.97),
    (-6428.71, -11130.43),
    (-6103.77, -10850.38),
    (-5776.71, -10565.67),
]
L1_PULL_START: Point = (-6046.74, -10720.30)
L1_BAIT: Point = (-3751.56, -14680.21)
L1_PULL_FIGHT: Point = (-6102.71, -10689.89)
L1_BOSS_LOCK: Point = (-2446.79, -15763.88)
L1_BEYOND_BOSS_LOCK: Point = (-2575.37, -17432.12)
L1_EXIT: list[Point] = [(-2453.90, -18385.10), (-2073.80, -19300.19), (-2150.0, -19800.0)]

L2_ENTRY_SHRINE: Point = (8825.54, 19266.63)
L2_FIRST_GEARBOX: Point = (7399.38, 16863.55)
L2_BEYOND_FIRST_GEARBOX: Point = (6798.12, 15947.93)
# Using this gearbox leaves the player behind it, where the straight way to the door is blocked.
L2_ROUND_FIRST_GEARBOX: list[Point] = [(7753.37, 16823.10), (7204.0, 16558.0)]
L2_SECOND_GEARBOX: Point = (4103.38, 2812.96)
L2_BEYOND_SECOND_GEARBOX: Point = (4203.53, 1765.05)
L2_THIRD_GEARBOX: Point = (11634.61, 2337.24)
L2_BEYOND_THIRD_GEARBOX: Point = (12262.90, 3106.46)
L2_PULL_FIGHT: Point = (11008.47, 11289.71)
L2_BAIT: Point = (12199.08, 14018.20)
L2_FOURTH_GEARBOX: Point = (14124.39, 12534.04)
L2_BEYOND_FOURTH_GEARBOX: Point = (14514.56, 11966.32)
L2_FIFTH_SHRINE: Point = (14434.49, 11843.21)
L2_TO_DUNGEON_KEY: list[Point] = [(14848.56, 10721.82), (14943.88, 10133.65), (16288.51, 10017.23)]
L2_DUNGEON_LOCK: Point = (16603.56, 11368.58)
L2_BEYOND_DUNGEON_LOCK: Point = (17450.86, 12110.67)
L2_KEG: Point = (17716.05, 16126.33)
L2_KEG_ROUTE: list[Point] = [
    (17119.44, 13801.64),
    (17108.33, 11535.42),
    (15757.00, 9195.92),
    (15508.02, 7016.37),
    (15127.75, 5611.38),
    (15376.79, 4918.63),
]
L2_KEG_RETREAT: Point = (15127.75, 5611.38)
L2_WALL: Point = (15394.34, 4834.77)
L2_BEYOND_WALL: Point = (15649.25, 3954.62)
L2_EXIT: list[Point] = [(18627.33, -6881.99), (19200.0, -6890.0)]
WALL_ATTEMPTS = 3

L3_ENTRY_SHRINE: Point = (-12500.44, -17889.25)
L3_LAST_SHRINE: Point = (-1124.13, -13353.03)
L3_BEFORE_BOSS_LOCK: list[Point] = [(-710.72, -12101.01), (-635.45, -13022.32)]
L3_BOSS_LOCK: Point = (-495.66, -13095.34)
L3_BEYOND_BOSS_LOCK: Point = (414.37, -14659.19)
BOSS_LOOP: list[Point] = [
    (1571.07, -15311.25),
    (1852.93, -15672.27),
    (1473.77, -16306.52),
    (1040.46, -15404.54),
]
CHEST_RADIUS = 5000.0

TAKE_L1_BOSS_KEY = 'Level 1 - Boss Key'
TAKE_DUNGEON_KEY = 'Level 2 - Dungeon Key'
TAKE_L3_BOSS_KEY = 'Level 3 - Boss Key'
REACH_L1_MIDDLE_SHRINE = 'Level 1 - Reach Middle Shrine'
REACH_L1_LAST_SHRINE = 'Level 1 - Reach Last Shrine'
REACH_L2_SECOND_SHRINE = 'Level 2 - Reach Second Shrine'
REACH_L2_THIRD_SHRINE = 'Level 2 - Reach Third Shrine'
REACH_L2_FOURTH_SHRINE = 'Level 2 - Reach Fourth Shrine'
REACH_L2_FIFTH_SHRINE = 'Level 2 - Reach Fifth Shrine'
REACH_L3_LAST_SHRINE = 'Level 3 - Reach Last Shrine'

# A wipe revives the party at the nearest shrine, which can be several doors behind the running step.
# Each shrine is listed with the step that starts there, in route order.
STEPS_FROM_SHRINES: dict[int, list[tuple[Point, str]]] = {
    LEVEL_1: [(L1_ENTRY_SHRINE, REACH_L1_MIDDLE_SHRINE), ((-17602.54, 2868.65), REACH_L1_LAST_SHRINE)],
    LEVEL_2: [
        (L2_ENTRY_SHRINE, REACH_L2_SECOND_SHRINE),
        ((6869.18, 15679.60), REACH_L2_THIRD_SHRINE),
        ((4545.83, 1600.14), REACH_L2_FOURTH_SHRINE),
        ((12449.51, 3389.43), REACH_L2_FIFTH_SHRINE),
    ],
    LEVEL_3: [(L3_ENTRY_SHRINE, REACH_L3_LAST_SHRINE)],
}

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdoqK8GmVPp5k7iB'),
    HeroBuild(HeroType.Gwen.value, 'OQZEApwTlI52cA2EY6gTlBA9x0A'),
    HeroBuild(HeroType.Ogden.value, 'OwAT0GHD5xndPo+ukLSXs6jGBA'),
    HeroBuild(HeroType.Norgu.value, 'OQZDAcw7QCVrANB5ZIg4UXDpDA'),
    HeroBuild(HeroType.Razah.value, 'OQhkAoC8AGKzJgI0EMd40MwQ4iB'),
)

PLAYER_TEMPLATES = {
    'Warrior': 'OQgjENVsIT7iXTlTVT2k0gMTcFA',
    'Ranger': 'OggicxiMtLeNVOVNZTOAyMVcAA',
    'Monk': 'Owgj4wQjIT7iXTlTVT2kDgMT3DA',
    'Necromancer': 'OAhjYMHsIT7iXTlTVT2kDgMT7BA',
    'Mesmer': 'OQhjAMCsIT7iXTlTVT2kDgMTNBA',
    'Elementalist': 'OghjkwMjIT7iXTlTVT2kDgMTwCA',
    'Assassin': 'Owhi8xiMtLeNVOVNZTOAyMFBBA',
    'Ritualist': 'OACjAyiM5Q7iXTlTVT2kDgMTQTA',
    'Paragon': 'OQijIymM6Q7iXTlTVT2kDgMT1YA',
    'Dervish': 'OgijIyrM7Q7iXTlTVT2k0gMT8XA',
}


def _claim_reward() -> BehaviorTree:
    return BT.MoveAndDialog(MOLENIN, QUEST_REWARD_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS)


def _if_revived_at(shrine: Point, way_back: Callable[[], BehaviorTree]) -> BehaviorTree:
    """Walk `way_back` only when a death sent the party back to `shrine`; keys are kept."""

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        if steps.near(shrine, steps.REVIVED_AT_SHRINE_RADIUS):
            return way_back()
        return BT.Succeeder('NotRevived')

    return BT.Subtree('Way Back From Shrine', _build)


# region Level 1


def _cross_rock_path() -> BehaviorTree:
    """Clear the rolling rock's path from a distance, then cross it without a stop.

    HeroAI stops in the path to fight or to revive whoever the rock killed, and the
    rock then kills the player too.
    """
    return BT.Sequence(
        name='Cross Rock Path',
        children=[
            steps.pull_enemies_to_flag(lambda: L1_ROCK_PATH, L1_BEFORE_ROCK, timeout_ms=20_000),
            # The pull sets the rock rolling; let it pass before anyone walks back in.
            BT.Wait(10_000),
            steps.hold_fire(),
            steps.flag_heroes_at(L1_BEYOND_ROCK, held_in_battle=True),
            BT.Move(L1_ROCK_PATH, pause_on_combat=False, avoid_obstacles=False),
            BT.Move(L1_BEYOND_ROCK, pause_on_combat=False, avoid_obstacles=False),
            BottingTree.EnableCombatTree(),
            steps.resume_looting(),
            steps.unflag_heroes(),
        ],
    )


def _level_1_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-14012.69, 17499.42),
                (-13940.80, 14189.62),
                (-15562.73, 12802.01),
                (-15866.67, 12077.89),
                (-16674.63, 11373.40),
                (-17888.89, 8412.45),
                L1_BEFORE_ROCK,
            ],
            'To Rolling Rock',
        ),
        _cross_rock_path(),
        steps.fight_along([(-17558.68, 2859.61)], 'To Middle Shrine'),
        BT.Wait(3000),
    ]


def _level_1_to_last_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-17947.12, 362.90),
                (-17453.41, -1710.54),
                (-17048.75, -4133.35),
                (-17400.95, -7678.41),
                (-15420.14, -9642.28),
                (-13258.92, -10364.67),
            ],
            'To Last Shrine',
        ),
        BT.Wait(3000),
    ]


def _walk_to_level_1_boss_key() -> BehaviorTree:
    return BT.Sequence(
        name='To Boss Key',
        children=[
            steps.fight_along([(-11938.26, -10147.11)], 'Leave Last Shrine'),
            steps.fight_along(L1_TO_BOSS_KEY, 'Boss Key Room', flag_heroes=True),
            steps.unflag_heroes(),
        ],
    )


def _take_level_1_boss_key() -> list[BehaviorTree]:
    return [_walk_to_level_1_boss_key(), steps.collect_key(BOSS_KEY, ITEM_EXPECTED_MS)]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        _if_revived_at(L1_LAST_SHRINE, _walk_to_level_1_boss_key),
        # The group before the boss lock is pulled back to heroes standing apart.
        *[BT.FlagHero(position, *spot) for position, spot in enumerate(L1_HERO_SPOTS, start=1)],
        BT.Move(L1_PULL_START, pause_on_combat=False, avoid_obstacles=False),
        steps.protective_spirits(interval_ms=2000),
        steps.bait_and_return(lambda: L1_BAIT, L1_PULL_FIGHT, timeout_ms=30_000),
        steps.fight_along([(-5766.41, -11150.74)], 'Fight Pulled Enemies'),
        steps.unflag_heroes(),
        steps.fight_along(
            [(-5745.08, -11185.18), (-4715.03, -14040.29), (-2724.51, -15507.21)], 'To Boss Lock', flag_heroes=True
        ),
        steps.unflag_heroes(),
        steps.open_lock(L1_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate(L1_BEYOND_BOSS_LOCK, TAKE_L1_BOSS_KEY),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _search_gear_along(points: Sequence[Point], name: str) -> list[BehaviorTree]:
    """Clear `points` one by one, looking for a Master Gear at each."""
    return [
        child
        for point in points
        for child in (steps.fight_along([point], name), steps.collect_bundle(MASTER_GEAR, ITEM_PASSING_MS, 'Gear'))
    ]


def _pass_gearbox(gearbox: Point, beyond: Point, way_round: Sequence[Point] = ()) -> BehaviorTree:
    return steps.open_gearbox(gearbox, GEARBOX_GADGET, MASTER_GEAR, beyond, way_round)


def _level_2_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(9272.21, 18650.75)], 'Level 2 Start'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(9357.84, 17255.71), (10692.47, 17235.91)], 'To First Gear'),
        *_search_gear_along([(9373.50, 17102.35), (7753.37, 16823.10)], 'First Gear'),
        _pass_gearbox(L2_FIRST_GEARBOX, L2_BEYOND_FIRST_GEARBOX, L2_ROUND_FIRST_GEARBOX),
        steps.fight_along([(6875.66, 15724.64)], 'To Second Shrine'),
        BT.Wait(3000),
    ]


def _level_2_to_third_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (7263.72, 14475.96),
                (8239.53, 12474.26),
                (6443.35, 10855.06),
                (5937.82, 9730.58),
                (6718.14, 7955.17),
                (7185.29, 6997.63),
                (6778.87, 6530.81),
            ],
            'To Second Gear',
        ),
        *_search_gear_along(
            [(6272.23, 5274.37), (5962.67, 4599.72), (4811.26, 3809.84), (4363.93, 3114.47)], 'Second Gear'
        ),
        _pass_gearbox(L2_SECOND_GEARBOX, L2_BEYOND_SECOND_GEARBOX),
        steps.fight_along([(4519.11, 1637.26)], 'To Third Shrine'),
        BT.Wait(3000),
    ]


def _level_2_to_fourth_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(5975.64, 1657.54), (7019.73, 1388.40), (9097.66, 2302.15), (11002.14, 2834.40), (11598.77, 1514.75)],
            'To Third Gear',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        *_search_gear_along(
            [(12591.34, 826.54), (13339.67, 736.97), (11986.45, 1082.84), (11334.95, 2398.49)], 'Third Gear'
        ),
        _pass_gearbox(L2_THIRD_GEARBOX, L2_BEYOND_THIRD_GEARBOX),
        steps.fight_along([(12449.51, 3389.43)], 'To Fourth Shrine'),
        BT.Wait(3000),
    ]


def _level_2_to_fifth_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(12259.09, 4419.84), (11408.72, 5959.38), (10575.46, 7052.96), (10526.70, 9283.91), L2_PULL_FIGHT],
            'To Fourth Gear Room',
        ),
        steps.pull_enemies_to_flag(lambda: L2_BAIT, L2_PULL_FIGHT, timeout_ms=20_000),
        steps.fight_along([(10859.30, 12733.59), (11111.02, 14245.50), (11876.39, 14981.00)], 'To Fourth Gear'),
        *_search_gear_along([(12886.33, 13917.00), (13774.89, 13214.02), (12447.64, 14130.26)], 'Fourth Gear'),
        steps.fight_along([(13918.97, 13000.46)], 'To Fourth Gearbox'),
        _pass_gearbox(L2_FOURTH_GEARBOX, L2_BEYOND_FOURTH_GEARBOX),
        BT.Wait(3000),
    ]


def _take_dungeon_key() -> list[BehaviorTree]:
    return [
        steps.fight_along([(14603.51, 11518.10)], 'Leave Fifth Shrine'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(L2_TO_DUNGEON_KEY, 'To Dungeon Key'),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
    ]


def _blast_brittle_wall() -> list[BehaviorTree]:
    def _blast() -> BehaviorTree:
        return steps.blast_far_wall(L2_KEG, KEG_GADGET, L2_KEG_ROUTE, L2_WALL, L2_BEYOND_WALL, L2_KEG_RETREAT)

    def _fetch_another_keg() -> BehaviorTree:
        return BT.Sequence(
            name='Fetch Another Keg',
            children=[steps.fight_along(list(reversed(L2_KEG_ROUTE)), 'Back To Keg Room'), _blast()],
        )

    return [
        _if_revived_at(L2_FIFTH_SHRINE, lambda: steps.fight_along(L2_TO_DUNGEON_KEY, 'Back To Dungeon Key Room')),
        steps.fight_along([(16610.79, 11236.86)], 'To Dungeon Lock'),
        steps.open_lock(L2_DUNGEON_LOCK, DUNGEON_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate(L2_BEYOND_DUNGEON_LOCK, TAKE_DUNGEON_KEY),
        steps.fight_along(
            [(17376.05, 13146.70), (17731.17, 14903.24), (17647.40, 16110.80)],
            'To Keg Room',
        ),
        BT.Selector(
            name='Pass Brittle Wall',
            children=[
                _blast(),
                *[_fetch_another_keg() for _ in range(WALL_ATTEMPTS - 1)],
                steps.restart_run('The brittle wall stays closed.'),
            ],
        ),
    ]


def _level_2_to_last_shrine() -> list[BehaviorTree]:
    back_to_wall = [(14603.51, 11518.10), (14943.88, 10133.65), *L2_KEG_ROUTE[2:]]
    return [
        _if_revived_at(L2_FIFTH_SHRINE, lambda: steps.fight_along(back_to_wall, 'Back To Brittle Wall')),
        steps.fight_along([L2_BEYOND_WALL, (17677.01, 1252.00)], 'To Last Shrine'),
        BT.Wait(3000),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(17970.06, 5.71), (17501.62, -2752.30), (17051.55, -4762.02), (17000.95, -6870.13)], 'To Level 3 Portal'
        ),
        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
    ]


# endregion


# region Level 3


def _level_3_to_last_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-10391.98, -18317.89),
                (-8342.72, -16899.33),
                (-6496.76, -17201.72),
                (-6507.50, -15145.49),
                (-5693.61, -14118.42),
                (-3188.40, -13957.91),
                L3_LAST_SHRINE,
            ],
            'To Last Shrine',
        ),
        BT.Wait(3000),
    ]


def _take_level_3_boss_key() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-738.81, -12194.23), (-676.24, -10331.64), (421.13, -7568.55), (1209.92, -6534.67)], 'To Boss Key'
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(1078.16, -4993.53), (1290.89, -4647.87)], 'Boss Key Room', flag_heroes=True),
        steps.unflag_heroes(),
        steps.collect_key(BOSS_KEY, ITEM_EXPECTED_MS),
    ]


def _open_boss_gate() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        # After a death the boss key is kept, and the last shrine is next to the lock.
        if steps.near(L3_LAST_SHRINE, steps.REVIVED_AT_SHRINE_RADIUS):
            return BT.Succeeder('AlreadyNearBossLock')
        return steps.fight_along([(825.54, -7097.56), (-446.09, -9633.60)], 'Leave Boss Key Room')

    return [
        BT.Subtree('Approach Boss Lock', _approach),
        steps.fight_along(L3_BEFORE_BOSS_LOCK, 'To Boss Lock'),
        steps.open_lock(L3_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate(L3_BEYOND_BOSS_LOCK, TAKE_L3_BOSS_KEY),
    ]


def _kill_zoldark() -> list[BehaviorTree]:
    way_back = [*L3_BEFORE_BOSS_LOCK, (-590.76, -13250.43), L3_BEYOND_BOSS_LOCK]
    return [
        _if_revived_at(L3_LAST_SHRINE, lambda: steps.fight_along(way_back, 'Back To Zoldark')),
        steps.fight_until_gadget(BOSS_LOOP, ZOLDARK_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


def _collect_rewards(dungeon: Dungeon) -> list[BehaviorTree]:
    # The next town step claims the quest reward, where the quest giver is.
    return [
        BT.Wait(3000),
        steps.fight_along([(1965.33, -16946.10), (3100.07, -17252.12)], 'To Chest'),
        steps.loot_end_chest(ZOLDARK_CHEST_GADGET),
        steps.record_result(dungeon),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _route_step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return _step(
            name, map_id, lambda: [steps.go_back_if_revived_earlier(name, STEPS_FROM_SHRINES[map_id]), *build()]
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
        _step(
            'Leave Umbral Grotto',
            UMBRAL_GROTTO,
            lambda: [
                steps.accept_quest(dungeon, MOLENIN, QUEST_ACCEPT_DIALOG),
                BT.MoveAndExitMap(TOWN_EXIT, target_map_id=LEVEL_1),
            ],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _route_step(REACH_L1_MIDDLE_SHRINE, LEVEL_1, _level_1_to_middle_shrine),
        _route_step(REACH_L1_LAST_SHRINE, LEVEL_1, _level_1_to_last_shrine),
        _route_step(TAKE_L1_BOSS_KEY, LEVEL_1, _take_level_1_boss_key),
        _route_step('Level 1 - Exit', LEVEL_1, _leave_level_1),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _route_step(REACH_L2_SECOND_SHRINE, LEVEL_2, _level_2_to_second_shrine),
        _route_step(REACH_L2_THIRD_SHRINE, LEVEL_2, _level_2_to_third_shrine),
        _route_step(REACH_L2_FOURTH_SHRINE, LEVEL_2, _level_2_to_fourth_shrine),
        _route_step(REACH_L2_FIFTH_SHRINE, LEVEL_2, _level_2_to_fifth_shrine),
        _route_step(TAKE_DUNGEON_KEY, LEVEL_2, _take_dungeon_key),
        _route_step('Level 2 - Blast Brittle Wall', LEVEL_2, _blast_brittle_wall),
        _route_step('Level 2 - Reach Last Shrine', LEVEL_2, _level_2_to_last_shrine),
        _route_step('Level 2 - Exit', LEVEL_2, _leave_level_2),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _route_step(REACH_L3_LAST_SHRINE, LEVEL_3, _level_3_to_last_shrine),
        _route_step(TAKE_L3_BOSS_KEY, LEVEL_3, _take_level_3_boss_key),
        _route_step('Level 3 - Open Boss Gate', LEVEL_3, _open_boss_gate),
        _route_step('Level 3 - Kill Zoldark', LEVEL_3, _kill_zoldark),
        _step('Level 3 - Rewards', LEVEL_3, lambda: _collect_rewards(dungeon)),
    ]


DUNGEON = Dungeon(
    key='vloxen_excavations',
    name='Vloxen Excavations',
    quest_id=QUEST_DREDGING_THE_DEPTHS,
    route_map_ids=(UMBRAL_GROTTO, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=ZOLDARK_CHEST_GADGET,
    claim_reward_in_town=_claim_reward,
)
