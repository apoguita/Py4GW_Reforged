"""Bogroot Growths, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Gadd's Encampment -> Sparkfly Swamp (Giriff's quest) -> Level 1 (poison jets)
-> Level 2 (boss key, boss lock, Khabuus, chest).
"""

from __future__ import annotations

from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import AgentModelID
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.enums_src.Title_enums import TitleID
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from . import steps
from .builds import PLAYER_TEMPLATES
from .model import Dungeon
from .model import HeroBuild
from .model import Point
from .model import Step

GADDS_ENCAMPMENT = 638
SPARKFLY_SWAMP = 558
LEVEL_1 = 615
LEVEL_2 = 616

QUEST_GIRIFFS_WAR = 802
QUEST_ACCEPT_DIALOG = 0x832201
QUEST_TALK_DIALOG = 0x832205
QUEST_REWARD_DIALOG = 0x832207
GIRIFF_MODEL = AgentModelID.GIRIFF.value

BOSS_KEY = ModelID.Boss_Key.value
BOSS_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_BOSS_BOGROOT_GROWTHS.value
BOGROOT_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_BOGROOT_GROWTHS.value
KEY_EXPECTED_MS = 3_000

TOWN_EXIT: list[Point] = [(-9872.71, -21459.35), (-9550.0, -19900.0)]

SPARKFLY_ENTRY_SHRINE: Point = (-9013.38, -19849.72)
SPARKFLY_SOUTH_SHRINE: Point = (-5624.32, -3444.16)
SPARKFLY_NORTH_SHRINE: Point = (4840.75, 7169.96)
GIRIFF: Point = (12253.01, 22798.17)
DUNGEON_ENTRANCE: list[Point] = [(12731.11, 25775.64), (13100.0, 26600.0)]

L1_ENTRY_SHRINE: Point = (19032.72, 7925.75)
L1_PLANT_SHRINE: Point = (5037.63, 2126.41)
L1_JETS_SHRINE: Point = (-1592.57, -8621.73)
L1_EXIT: list[Point] = [(7255.23, -18253.97), (7550.0, -19200.0)]

L2_ENTRY_SHRINE: Point = (-11101.04, -5560.44)
L2_SECOND_SHRINE: Point = (-856.01, 11038.97)
L2_THIRD_SHRINE: Point = (8557.63, 4301.30)
L2_BOSS_LOCK: Point = (17830.65, -6229.62)
L2_THIRD_SHRINE_TO_KEY: list[Point] = [(8253.77, 3133.10), (9913.24, 652.08)]
L2_KEY_GUARDS: list[Point] = [(9951.02, -1058.64), (9782.28, -1756.80)]
BOSS_LOOP: list[Point] = [(15559.52, -17543.50), (15411.74, -18966.32), (14585.07, -17913.50)]
CHEST_RADIUS = 4000.0

REVIVED_AT_SHRINE_RADIUS = 1500.0

TAKE_BOSS_KEY = 'Level 2 - Boss Key'

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OASjcMgMJPYTrX48xBNdmfiLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhjQoGYIP3hhWVVaO5imDzLGA'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZiENQTwQwBopTGgP2OG'),
    HeroBuild(HeroType.Olias.value, 'OAhjUwGYoSANUBKgbh4BNbTOXMA'),
    HeroBuild(HeroType.Norgu.value, 'OQREAZwTdI9CsCgAmnlBYJUG0DA'),
    HeroBuild(HeroType.Razah.value, 'OQlkAkC8QZizJQD0EGCmuMQNeHD'),
)


# region Sparkfly Swamp


def _sparkfly_to_south_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-9379.44, -18535.71), (-10259.97, -14860.05), (-11321.68, -10920.33), (-8857.33, -7392.17)],
            'To South Shrine',
            avoid_obstacles=True,
        ),
        steps.fight_along([SPARKFLY_SOUTH_SHRINE], 'Clear South Shrine'),
        steps.visit_beacon(SPARKFLY_SOUTH_SHRINE),
    ]


def _sparkfly_to_north_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-5782.02, -2730.78), (-2279.61, -1226.25), (755.10, 1699.93), (2569.24, 5566.48)],
            'To North Shrine',
            avoid_obstacles=True,
        ),
        steps.fight_along([SPARKFLY_NORTH_SHRINE], 'Clear North Shrine'),
        steps.visit_beacon(SPARKFLY_NORTH_SHRINE),
    ]


def _enter_dungeon(dungeon: Dungeon) -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (4671.94, 7338.19),
                (6160.38, 10094.89),
                (6229.43, 13986.65),
                (7875.34, 18448.79),
                (10124.39, 22242.89),
                (12146.19, 22614.46),
            ],
            'To Giriff',
            avoid_obstacles=True,
        ),
        steps.accept_quest(dungeon, GIRIFF, QUEST_ACCEPT_DIALOG),
        BT.MoveAndDialog(GIRIFF, QUEST_TALK_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS),
        BT.Wait(1000),
        steps.fight_along([(11449.20, 24068.90), (12565.46, 25417.80)], 'To Dungeon Entrance'),
        BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
    ]


# endregion


# region Level 1


def _level_1_entry() -> list[BehaviorTree]:
    return [
        steps.use_summoning_stone(),
        steps.fight_along(
            [(16236.64, 1906.85), (17963.56, 3201.89), (18181.64, 5389.06), (19129.97, 6817.71)], 'To Entry Shrine'
        ),
        steps.visit_beacon(L1_ENTRY_SHRINE, GIRIFF_MODEL),
    ]


def _level_1_to_plant_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (17595.85, 7980.63),
                (16267.92, 8572.65),
                (14147.00, 7964.73),
                (12912.41, 7663.61),
                (11398.24, 6463.08),
                (9548.36, 7065.83),
                (7885.85, 6266.49),
                (6867.43, 5582.22),
                (5831.64, 3835.08),
                L1_PLANT_SHRINE,
            ],
            'Through The Plants',
        ),
    ]


def _level_1_to_jets_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(3653.80, -281.02), (1728.24, -459.40), (295.61, -2146.61)], 'To First Poison Jets'),
        steps.cross_jets((-425.35, -3063.77)),
        steps.cross_jets((-809.22, -3893.51)),
        steps.fight_along([(-1369.83, -5652.05), (-1009.26, -6624.25)], 'To Third Poison Jets'),
        steps.cross_jets((-461.49, -7525.18)),
        steps.fight_along([(-436.89, -7708.84)], 'To Fourth Poison Jets'),
        steps.cross_jets((-143.34, -8604.33)),
        steps.fight_along([L1_JETS_SHRINE], 'To Jets Shrine'),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along([(251.72, -8624.72), (978.85, -9791.40), (1191.98, -10095.00)], 'To Last Poison Jets'),
        steps.cross_jets((1859.22, -11029.35)),
        steps.fight_along(
            [
                (1672.68, -12154.58),
                (1052.35, -13831.23),
                (2127.61, -15438.91),
                (5162.43, -16352.45),
                (7340.49, -17486.63),
            ],
            'To Level 2 Portal',
        ),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _level_2_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-9518.88, -1653.94), (-9608.52, -620.84), (-9162.26, -289.03), (-8947.08, 159.03), (-7923.09, 1388.55)],
            'Leave Entry Shrine',
        ),
        steps.fight_along(
            [
                (-6818.09, 3240.37),
                (-5281.04, 3419.49),
                (-4459.80, 4393.33),
                (-2607.54, 5744.61),
                (-2927.48, 7522.07),
                (-2500.42, 9312.38),
                (-115.70, 9314.74),
                L2_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
    ]


def _level_2_to_third_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (58.96, 11526.05),
                (3222.08, 12437.14),
                (3295.69, 13804.87),
                (5792.66, 13562.67),
                (5724.62, 11601.27),
                (6945.81, 9723.85),
            ],
            'To Third Shrine',
        ),
        steps.fight_along([(7895.49, 7065.83), (8031.77, 6497.36)], 'Shrine Guards', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along([(8407.53, 4410.94)], 'Clear Third Shrine'),
    ]


def _take_boss_key() -> list[BehaviorTree]:
    return [
        steps.fight_along(L2_THIRD_SHRINE_TO_KEY, 'To Key Guards'),
        steps.fight_along(L2_KEY_GUARDS, 'Kill Key Guards', flag_heroes=True),
        steps.collect_key(BOSS_KEY, KEY_EXPECTED_MS),
        steps.unflag_heroes(),
    ]


def _open_boss_gate() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        if steps.near(L2_THIRD_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return steps.fight_along([*L2_THIRD_SHRINE_TO_KEY, *L2_KEY_GUARDS], 'Shrine To Key Room')
        return BT.Succeeder('AlreadyInKeyRoom')

    return [
        BT.Subtree('Approach Boss Gate', _approach),
        steps.fight_along([(10395.95, -4212.06), (11843.05, -6499.96), (14304.43, -6227.38)], 'To Boss Gate'),
        steps.fight_along([(17130.34, -5328.26)], 'Gate Guards', flag_heroes=True),
        steps.unflag_heroes(),
        steps.open_lock(L2_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate((18098.64, -8507.48), TAKE_BOSS_KEY),
        steps.fight_along([(17490.98, -9776.90), (16685.33, -11711.93), (19597.70, -11594.93)], 'To Boss Shrine'),
    ]


def _kill_khabuus() -> list[BehaviorTree]:
    return [
        steps.fight_along([(18077.48, -13828.63), (16244.83, -14714.24), (14295.88, -15496.04)], 'To Khabuus'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_until_gadget(BOSS_LOOP, BOGROOT_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, children: list[BehaviorTree]) -> BehaviorTree:
        return steps.on_map(dungeon, map_id, name, children)

    return [
        (
            "Leave Gadd's Encampment",
            lambda: _step(
                "Leave Gadd's Encampment",
                GADDS_ENCAMPMENT,
                [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=SPARKFLY_SWAMP)],
            ),
        ),
        (
            'Sparkfly Swamp - Blessing',
            lambda: _step(
                'Sparkfly Swamp - Blessing',
                SPARKFLY_SWAMP,
                [CoreBT.Party.SetTitle(TitleID.Asuran.value), steps.visit_beacon(SPARKFLY_ENTRY_SHRINE)],
            ),
        ),
        (
            'Sparkfly Swamp - Reach South Shrine',
            lambda: _step('Sparkfly Swamp - Reach South Shrine', SPARKFLY_SWAMP, _sparkfly_to_south_shrine()),
        ),
        (
            'Sparkfly Swamp - Reach North Shrine',
            lambda: _step('Sparkfly Swamp - Reach North Shrine', SPARKFLY_SWAMP, _sparkfly_to_north_shrine()),
        ),
        (
            'Sparkfly Swamp - Enter Bogroot',
            lambda: _step('Sparkfly Swamp - Enter Bogroot', SPARKFLY_SWAMP, _enter_dungeon(dungeon)),
        ),
        ('Level 1 - Blessing', lambda: _step('Level 1 - Blessing', LEVEL_1, _level_1_entry())),
        (
            'Level 1 - Reach Plant Shrine',
            lambda: _step('Level 1 - Reach Plant Shrine', LEVEL_1, _level_1_to_plant_shrine()),
        ),
        (
            'Level 1 - Reach Jets Shrine',
            lambda: _step('Level 1 - Reach Jets Shrine', LEVEL_1, _level_1_to_jets_shrine()),
        ),
        ('Level 1 - Exit', lambda: _step('Level 1 - Exit', LEVEL_1, _leave_level_1())),
        (
            'Level 2 - Blessing',
            lambda: _step(
                'Level 2 - Blessing',
                LEVEL_2,
                [steps.use_summoning_stone(), steps.visit_beacon(L2_ENTRY_SHRINE, GIRIFF_MODEL)],
            ),
        ),
        (
            'Level 2 - Reach Second Shrine',
            lambda: _step('Level 2 - Reach Second Shrine', LEVEL_2, _level_2_to_second_shrine()),
        ),
        (
            'Level 2 - Reach Third Shrine',
            lambda: _step('Level 2 - Reach Third Shrine', LEVEL_2, _level_2_to_third_shrine()),
        ),
        (TAKE_BOSS_KEY, lambda: _step(TAKE_BOSS_KEY, LEVEL_2, _take_boss_key())),
        ('Level 2 - Open Boss Gate', lambda: _step('Level 2 - Open Boss Gate', LEVEL_2, _open_boss_gate())),
        ('Level 2 - Kill Khabuus', lambda: _step('Level 2 - Kill Khabuus', LEVEL_2, _kill_khabuus())),
        (
            'Level 2 - Rewards',
            lambda: _step(
                'Level 2 - Rewards',
                LEVEL_2,
                [steps.collect_rewards(dungeon, GIRIFF_MODEL, QUEST_REWARD_DIALOG, BOGROOT_CHEST_GADGET)],
            ),
        ),
    ]


DUNGEON = Dungeon(
    key='bogroot_growths',
    name='Bogroot Growths',
    quest_id=QUEST_GIRIFFS_WAR,
    route_map_ids=(GADDS_ENCAMPMENT, SPARKFLY_SWAMP, LEVEL_1, LEVEL_2),
    dungeon_map_ids=(LEVEL_1, LEVEL_2),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=BOGROOT_CHEST_GADGET,
)
