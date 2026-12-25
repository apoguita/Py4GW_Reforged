"""Sepulchre of Dragrimmar, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Sifhalla -> Drakkar Lake -> Level 1 (three Proof plates, ice jets) -> Level 2 (boss, chest).
"""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import HERO_FIGHT
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

SIFHALLA = 643
DRAKKAR_LAKE = 513
LEVEL_1 = 628
LEVEL_2 = 629

QUEST_ANVIL_OF_DRAGRIMMAR = 809
QUEST_ACCEPT_DIALOG = 0x832901
QUEST_REWARD_DIALOG = 0x832907
OUTRUNNER_REMLOK_MODEL = AgentModelID.OUTRUNNER_REMLOK.value
DRAGRIMMAR_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_SEPULCHRE_OF_DRAGRIMMAR.value

TOWN_EXIT: list[Point] = [(12448.28, 23344.72), (10103.63, 23900.82), (8832.0, 23870.0)]

DRAKKAR_PATH: list[Point] = [
    (6942.81, 23501.56),
    (2709.38, 22225.49),
    (117.71, 24059.28),
    (-3600.69, 23860.12),
    (-5515.01, 23614.28),
    (-8553.96, 22686.27),
    (-10450.03, 24092.98),
]
REMLOK: Point = (-10900.43, 24724.79)
DUNGEON_ENTRANCE: list[Point] = [(-11786.77, 25309.69), (-12009.97, 26331.78), (-12138.0, 26829.0)]

# Level 1. The dungeon has two shrines here; every named step starts walkable from one of them.
L1_ENTRY_SHRINE: Point = (-7574.39, -16278.89)
L1_MID_SHRINE: Point = (-940.0, -1703.0)
PROOF_OF_STRENGTH: Point = (-5353.57, -15803.93)
PROOF_OF_KINSHIP: Point = (14048.40, 1567.97)
PROOF_OF_DUTY: Point = (7976.27, -12215.46)
DUTY_HERO_SPOT: Point = (6845.21, -13011.62)
DUTY_PLAYER_SPOT: Point = (7169.81, -12762.44)
L1_FROM_MID_SHRINE: list[Point] = [(1486.14, -3410.04), (3384.38, -3620.19), (6926.44, -4410.98)]
L1_EXIT: Point = (20100.0, -3530.0)

# Level 2.
L2_ENTRY_SHRINE: Point = (-4609.18, -18599.54)
L2_ARENA_SHRINE: Point = (5277.83, -16159.95)
BOSS_LOOP: list[Point] = [(7080.99, -18992.91), (7213.55, -19100.57)]
CHEST_RADIUS = 4000.0

REVIVED_AT_SHRINE_RADIUS = 1500.0

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdwOUVlmTuo5w8iB'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZiENQTwQwBopTGgP2OG', HERO_FIGHT),
    HeroBuild(HeroType.Olias.value, 'OAhjYgHcoO5h9AjgMUVlmDzLGA'),
    HeroBuild(HeroType.Norgu.value, 'OQZDAcw7QCVrANB5ZIgwCXDpDA', HERO_FIGHT),
    HeroBuild(HeroType.Razah.value, 'OQlkAkC8QZizJQD0EGCmuMQNeHD', HERO_FIGHT),
)


# region Level 1


def _strength_and_first_jets() -> list[BehaviorTree]:
    return [
        steps.fight_along([PROOF_OF_STRENGTH], 'To Proof Of Strength'),
        steps.stand_on_plate(PROOF_OF_STRENGTH, hold_ms=1500),
        steps.fight_along([(-6513.14, -14135.96), (-6441.54, -11211.19)], 'To First Ice Jets'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=1000),
        steps.cross_jets((-5965.81, -10139.52)),
        steps.fight_along(
            [(-4825.55, -8184.08), (-3700.24, -7580.34), (-1907.58, -7227.20), (-409.38, -5862.40)],
            'To Second Ice Jets',
        ),
        steps.cross_jets((929.52, -5739.59)),
        steps.fight_along([(1726.21, -4467.45), (-109.0, -2543.0)], 'To Middle Shrine'),
        BT.Move(L1_MID_SHRINE, pause_on_combat=False, tolerance=steps.BEACON_APPROACH, avoid_obstacles=False),
    ]


def _proof_of_kinship() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [*L1_FROM_MID_SHRINE, (6929.27, -975.02), (9723.23, -679.10), (13580.86, -927.80), PROOF_OF_KINSHIP],
            'To Proof Of Kinship',
        ),
        steps.stand_on_plate(PROOF_OF_KINSHIP, hold_ms=1500),
    ]


def _proof_of_duty() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        if steps.near(L1_MID_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return steps.fight_along([*L1_FROM_MID_SHRINE, (7143.73, -5087.08)], 'Shrine To Duty Ice Jets')
        return steps.fight_along(
            [
                (13312.74, -881.14),
                (9858.12, -943.51),
                (7315.73, -657.23),
                (7201.59, -4144.49),
                (7143.73, -5087.08),
            ],
            'Kinship To Duty Ice Jets',
        )

    return [
        BT.Subtree('Approach Duty Ice Jets', _approach),
        steps.cross_jets((7535.35, -6084.06)),
        steps.fight_along(
            [(7614.77, -6581.47), (7739.27, -9640.60), (6188.27, -11896.93), DUTY_HERO_SPOT],
            'To Proof Of Duty',
        ),
        BT.Move(DUTY_PLAYER_SPOT, tolerance=100.0, avoid_obstacles=False),
        steps.flag_heroes_at(DUTY_HERO_SPOT),
        steps.wait_for_jets(),
        steps.stand_on_plate(PROOF_OF_DUTY, hold_ms=0),
        BT.Move(DUTY_HERO_SPOT, pause_on_combat=False, avoid_obstacles=False),
        steps.unflag_heroes(),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        if steps.near(L1_MID_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return steps.fight_along(L1_FROM_MID_SHRINE, 'Shrine To Level 1 Exit')
        return BT.Sequence(
            name='Duty To Level 1 Exit',
            children=[
                steps.fight_along(
                    [(6188.27, -11896.93), (7739.27, -9640.60), (7614.77, -6581.47), (7453.27, -5924.77)],
                    'Back To Ice Jets',
                ),
                steps.cross_jets((7065.36, -5021.38)),
                steps.fight_along([(7201.59, -4144.49)], 'Leave Ice Jets'),
            ],
        )

    return [
        BT.Subtree('Return Towards Exit', _approach),
        steps.fight_along([(7315.73, -657.23), (9858.12, -943.51)], 'To Exit Corridor'),
        steps.fight_along(
            [(13312.74, -881.14), (15055.97, -1794.87), (16291.25, -2787.01)], 'Exit Corridor', flag_heroes=True
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along([(17559.75, -3197.61), (19071.94, -3506.61)], 'To Level 2 Portal', flag_heroes=True),
        steps.unflag_heroes(),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _to_boss_arena() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-3738.14, -16090.02), (-2608.03, -14483.42), (-538.38, -12715.28), (883.26, -11112.65)],
            'Level 2 First Half',
        ),
        steps.fight_along(
            [(2386.18, -13066.67), (3227.75, -14485.69), (4267.84, -16957.67)], 'Level 2 Second Half', flag_heroes=True
        ),
        steps.unflag_heroes(),
        steps.fight_along([L2_ARENA_SHRINE], 'To Arena Shrine'),
        BT.Wait(3000),
    ]


def _kill_boss() -> list[BehaviorTree]:
    return [
        steps.fight_along([(5025.43, -17562.29)], 'Enter Boss Arena'),
        steps.fight_until_gadget(BOSS_LOOP, DRAGRIMMAR_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, children: 'list[BehaviorTree]') -> BehaviorTree:
        return steps.on_map(dungeon, map_id, name, children)

    return [
        (
            'Leave Sifhalla',
            lambda: _step('Leave Sifhalla', SIFHALLA, [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=DRAKKAR_LAKE)]),
        ),
        (
            'Drakkar Lake - Reach Remlok',
            lambda: _step(
                'Drakkar Lake - Reach Remlok',
                DRAKKAR_LAKE,
                [
                    CoreBT.Party.SetTitle(TitleID.Norn.value),
                    steps.fight_along(DRAKKAR_PATH, 'Cross Drakkar Lake', avoid_obstacles=True),
                ],
            ),
        ),
        (
            'Drakkar Lake - Enter Sepulchre',
            lambda: _step(
                'Drakkar Lake - Enter Sepulchre',
                DRAKKAR_LAKE,
                [
                    steps.accept_quest(dungeon, REMLOK, QUEST_ACCEPT_DIALOG),
                    BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
                ],
            ),
        ),
        (
            'Level 1 - Blessing',
            lambda: _step(
                'Level 1 - Blessing',
                LEVEL_1,
                [steps.visit_beacon(L1_ENTRY_SHRINE, OUTRUNNER_REMLOK_MODEL)],
            ),
        ),
        (
            'Level 1 - Proof Of Strength',
            lambda: _step('Level 1 - Proof Of Strength', LEVEL_1, _strength_and_first_jets()),
        ),
        ('Level 1 - Proof Of Kinship', lambda: _step('Level 1 - Proof Of Kinship', LEVEL_1, _proof_of_kinship())),
        ('Level 1 - Proof Of Duty', lambda: _step('Level 1 - Proof Of Duty', LEVEL_1, _proof_of_duty())),
        ('Level 1 - Exit', lambda: _step('Level 1 - Exit', LEVEL_1, _leave_level_1())),
        (
            'Level 2 - Blessing',
            lambda: _step(
                'Level 2 - Blessing',
                LEVEL_2,
                [steps.visit_beacon(L2_ENTRY_SHRINE, OUTRUNNER_REMLOK_MODEL)],
            ),
        ),
        ('Level 2 - Reach Boss', lambda: _step('Level 2 - Reach Boss', LEVEL_2, _to_boss_arena())),
        ('Level 2 - Kill Boss', lambda: _step('Level 2 - Kill Boss', LEVEL_2, _kill_boss())),
        (
            'Level 2 - Rewards',
            lambda: _step(
                'Level 2 - Rewards',
                LEVEL_2,
                [steps.collect_rewards(dungeon, OUTRUNNER_REMLOK_MODEL, QUEST_REWARD_DIALOG, DRAGRIMMAR_CHEST_GADGET)],
            ),
        ),
    ]


DUNGEON = Dungeon(
    key='sepulchre_of_dragrimmar',
    name='Sepulchre of Dragrimmar',
    quest_id=QUEST_ANVIL_OF_DRAGRIMMAR,
    route_map_ids=(SIFHALLA, DRAKKAR_LAKE, LEVEL_1, LEVEL_2),
    dungeon_map_ids=(LEVEL_1, LEVEL_2),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=DRAGRIMMAR_CHEST_GADGET,
    escort_npc_names=('Outrunner Remlok',),
)
