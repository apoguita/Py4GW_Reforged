"""Bloodstone Caves, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Gadd's Encampment -> Sparkfly Swamp -> Level 1 (fire jets, key, lock)
-> Level 2 (fire jets, Crystal Ettin, key, lock) -> Level 3 (fire jets, Eldritch Ettin, chest)
-> reward in Gadd's Encampment.
"""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

GADDS_ENCAMPMENT = 638
SPARKFLY_SWAMP = 558
LEVEL_1 = 612
LEVEL_2 = 613
LEVEL_3 = 614

QUEST_CRYSTAL_METHOD = 832
QUEST_TALK_DIALOG = 0x834003
QUEST_ACCEPT_DIALOG = 0x834001
QUEST_REWARD_DIALOG = 0x834007
QUEST_GIVER: Point = (-8454.11, -23602.54)

DUNGEON_KEY = ModelID.Dungeon_Key.value
SPECTRAL_CRYSTAL = ModelID.Spectral_Crystal.value
DUNGEON_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON.value
ELDRITCH_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_BLOODSTONE_CAVES.value
CRYSTAL_ETTIN_MODEL = AgentModelID.CRYSTAL_ETTIN.value

# Waits for a key to drop: short where it only may lie around, long where it has to be.
KEY_PASSING_MS = 1_000
KEY_EXPECTED_MS = 3_000

TOWN_EXIT: list[Point] = [(-9872.71, -21459.35), (-9550.0, -19900.0)]

SPARKFLY_ENTRY_SHRINE: Point = (-9031.69, -19824.57)
SPARKFLY_CAVE_SHRINE: Point = (12646.60, -22987.58)
CAVE_ENTRANCE: list[Point] = [(12093.81, -24293.28), (12052.11, -24859.48), (12080.0, -25900.0)]

L1_ENTRY_SHRINE: Point = (9926.13, 17792.67)
L1_LOCK: Point = (18137.43, 15302.71)
L1_BEYOND_LOCK: Point = (18233.63, 15881.13)
L1_EXIT: list[Point] = [L1_BEYOND_LOCK, (19200.0, 15950.0)]

L2_ENTRY_SHRINE: Point = (894.72, 8394.00)
L2_SECOND_SHRINE: Point = (8851.50, -1877.25)
L2_THIRD_SHRINE: Point = (16263.83, -3844.53)
L2_ETTIN_HEROES: Point = (13666.66, -5900.00)
L2_ETTIN_FIGHT: Point = (13725.61, -6547.20)
L2_LOCK: Point = (16688.02, -10295.50)
L2_BEYOND_LOCK: Point = (16976.25, -10307.03)
L2_EXIT: list[Point] = [L2_BEYOND_LOCK, (17600.0, -10308.0)]

L3_ENTRY_SHRINE: Point = (-1533.88, -19304.40)
L3_MID_SHRINE: Point = (-9229.45, -16831.07)
L3_BOSS_HEROES: Point = (-12578.55, -17450.00)
L3_BOSS_FIGHT: Point = (-13061.00, -17347.64)
L3_BOSS: Point = (-14721.80, -16967.60)
BOSS_LOOP: list[Point] = [
    (-14096.98, -16286.58),
    (-15140.57, -16342.05),
    (-15048.20, -17351.23),
    (-13918.17, -17163.88),
]
CHEST_RADIUS = 5000.0

REACH_L1_MID_SHRINE = 'Level 1 - Reach Middle Shrine'
KILL_CRYSTAL_ETTIN = 'Level 2 - Kill Crystal Ettin'

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdwOUVlmTuo5w8iB'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8Qdi0JQTAO1BopTGgHmGG'),
    HeroBuild(HeroType.Ogden.value, 'OwAT0GHD5xndPwrW/u4Fp6jGBA'),
    HeroBuild(HeroType.Norgu.value, 'OQhkAoB8AGK0LwKACIHUeWGARwFD'),
    HeroBuild(HeroType.Razah.value, 'OQhkAoC8AGKyJoBNxQY6ZARcxA'),
)


# region Gadd's Encampment and Sparkfly Swamp


def _claim_reward() -> BehaviorTree:
    return BT.MoveAndDialog(QUEST_GIVER, QUEST_REWARD_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS)


def _sparkfly_to_cave_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-9189.87, -19324.64),
                (-8212.68, -18110.08),
                (-5158.23, -16274.85),
                (-3186.21, -14921.08),
                (-863.49, -14204.56),
                (1209.36, -15925.91),
                (2727.04, -17497.32),
                (5647.19, -19097.18),
                (8033.20, -20199.85),
                (10939.75, -21105.67),
            ],
            'To Cave Shrine',
            avoid_obstacles=True,
        ),
        steps.fight_along([(12541.04, -22941.79)], 'Clear Cave Shrine'),
        steps.visit_beacon(SPARKFLY_CAVE_SHRINE),
    ]


# endregion


# region Level 1


def _level_1_to_middle_shrine() -> list[BehaviorTree]:
    # The key drops from one of the groups on both sides of the second fire jets.
    return [
        steps.fight_along(
            [
                (10838.95, 17233.89),
                (12723.54, 16238.44),
                (12379.38, 14099.71),
                (13698.54, 13270.76),
            ],
            'To First Fire Jets',
        ),
        steps.cross_jets((14359.95, 12450.80)),
        steps.fight_along(
            [(14715.83, 11294.23), (14928.11, 10549.75), (14896.16, 10162.55), (15761.10, 8462.27)], 'To Key Guards'
        ),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.fight_along([(15665.78, 7975.77)], 'To Second Fire Jets'),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.cross_jets((15491.31, 6889.27)),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.fight_along([(15032.22, 5172.97)], 'Clear Middle Shrine'),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along([(15570.34, 7132.74)], 'Back To Fire Jets'),
        steps.cross_jets((15746.08, 8176.44)),
        steps.fight_along(
            [
                (16399.71, 10028.89),
                (17113.79, 12599.89),
                (16552.89, 13722.37),
                (17272.62, 13605.35),
                (17672.64, 15020.59),
                (18075.62, 15701.25),
            ],
            'To Level 2 Portal',
        ),
        steps.open_lock(L1_LOCK, DUNGEON_LOCK_GADGET),
        steps.pass_gate(L1_BEYOND_LOCK, REACH_L1_MID_SHRINE),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _level_2_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (94.10, 6762.52),
                (37.92, 4860.94),
                (1242.12, 4288.22),
                (2585.36, 2846.54),
                (4059.31, 3149.23),
                (5088.27, 1893.22),
                (4949.75, 1388.45),
                (5773.68, 1373.01),
                (6301.68, -187.48),
                (7103.58, -1443.24),
                (8259.09, -2646.29),
                L2_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
    ]


def _level_2_to_third_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (9905.37, -1205.96),
                (10212.70, -1637.87),
                (10500.18, -1306.24),
                (11377.24, -1814.37),
                (11451.54, -2402.78),
            ],
            'To Fire Jets',
        ),
        steps.cross_jets((12642.06, -3956.07)),
        steps.fight_along([L2_THIRD_SHRINE], 'To Third Shrine'),
    ]


def _kill_crystal_ettin() -> list[BehaviorTree]:
    return [
        steps.fight_along([(14294.87, -5377.94), (13685.30, -5515.51)], 'To Crystal Ettin'),
        steps.pull_enemies(lambda: steps.nearest_enemy_position(CRYSTAL_ETTIN_MODEL), L2_ETTIN_HEROES, L2_ETTIN_FIGHT),
        steps.hunt(CRYSTAL_ETTIN_MODEL, timeout_ms=300_000),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along([(15552.52, -8863.01), (16564.82, -10106.49)], 'To Level 3 Portal'),
        steps.open_lock(L2_LOCK, DUNGEON_LOCK_GADGET),
        steps.pass_gate(L2_BEYOND_LOCK, KILL_CRYSTAL_ETTIN),
        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
    ]


# endregion


# region Level 3


def _level_3_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-2722.87, -18619.01), (-4633.12, -18622.30)], 'To First Fire Jets'),
        steps.cross_jets((-5748.80, -18689.44)),
        steps.fight_along([(-6320.85, -17871.27)], 'To Second Fire Jets'),
        steps.cross_jets((-7058.07, -16496.05)),
        steps.cross_jets((-8463.90, -16125.15)),
        steps.fight_along([L3_MID_SHRINE], 'To Middle Shrine'),
    ]


def _kill_eldritch_ettin() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-10136.20, -16093.76)], 'To Last Fire Jets'),
        steps.cross_jets((-11940.15, -17279.52)),
        steps.fight_along([(-12361.57, -17801.06)], 'To Eldritch Ettin'),
        steps.pull_enemies(lambda: L3_BOSS, L3_BOSS_HEROES, L3_BOSS_FIGHT),
        steps.fight_until_gadget(BOSS_LOOP, ELDRITCH_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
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
                [
                    steps.accept_quest(dungeon, QUEST_GIVER, QUEST_ACCEPT_DIALOG, QUEST_TALK_DIALOG),
                    BT.MoveAndExitMap(TOWN_EXIT, target_map_id=SPARKFLY_SWAMP),
                ],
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
            'Sparkfly Swamp - Reach Cave Shrine',
            lambda: _step('Sparkfly Swamp - Reach Cave Shrine', SPARKFLY_SWAMP, _sparkfly_to_cave_shrine()),
        ),
        (
            'Sparkfly Swamp - Enter Bloodstone Caves',
            lambda: _step(
                'Sparkfly Swamp - Enter Bloodstone Caves',
                SPARKFLY_SWAMP,
                [BT.MoveAndExitMap(CAVE_ENTRANCE, target_map_id=LEVEL_1)],
            ),
        ),
        (
            'Level 1 - Blessing',
            lambda: _step(
                'Level 1 - Blessing', LEVEL_1, [steps.visit_beacon(L1_ENTRY_SHRINE)]
            ),
        ),
        (REACH_L1_MID_SHRINE, lambda: _step(REACH_L1_MID_SHRINE, LEVEL_1, _level_1_to_middle_shrine())),
        ('Level 1 - Exit', lambda: _step('Level 1 - Exit', LEVEL_1, _leave_level_1())),
        (
            'Level 2 - Blessing',
            lambda: _step(
                'Level 2 - Blessing', LEVEL_2, [steps.visit_beacon(L2_ENTRY_SHRINE)]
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
        (KILL_CRYSTAL_ETTIN, lambda: _step(KILL_CRYSTAL_ETTIN, LEVEL_2, _kill_crystal_ettin())),
        ('Level 2 - Exit', lambda: _step('Level 2 - Exit', LEVEL_2, _leave_level_2())),
        (
            'Level 3 - Blessing',
            lambda: _step(
                'Level 3 - Blessing', LEVEL_3, [steps.visit_beacon(L3_ENTRY_SHRINE)]
            ),
        ),
        (
            'Level 3 - Reach Middle Shrine',
            lambda: _step('Level 3 - Reach Middle Shrine', LEVEL_3, _level_3_to_middle_shrine()),
        ),
        (
            'Level 3 - Kill Eldritch Ettin',
            lambda: _step('Level 3 - Kill Eldritch Ettin', LEVEL_3, _kill_eldritch_ettin()),
        ),
        (
            'Level 3 - Chest',
            # The boss drops the crystal. The reward is claimed by the next town step,
            # where the quest giver is.
            lambda: _step(
                'Level 3 - Chest',
                LEVEL_3,
                [
                    steps.take_quest_item(SPECTRAL_CRYSTAL, max_distance=CHEST_RADIUS),
                    steps.loot_end_chest(ELDRITCH_CHEST_GADGET),
                    steps.record_result(dungeon),
                ],
            ),
        ),
    ]


DUNGEON = Dungeon(
    key='bloodstone_caves',
    name='Bloodstone Caves',
    quest_id=QUEST_CRYSTAL_METHOD,
    route_map_ids=(GADDS_ENCAMPMENT, SPARKFLY_SWAMP, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=ELDRITCH_CHEST_GADGET,
    claim_reward_in_town=_claim_reward,
    quest_item_model_id=SPECTRAL_CRYSTAL,
)
