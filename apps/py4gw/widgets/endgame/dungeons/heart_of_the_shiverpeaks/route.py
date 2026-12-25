"""Heart of the Shiverpeaks, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Central Transfer Chamber -> Battledepths -> Level 1 (one cracked wall) -> Level 2 (one
cracked wall) -> Level 3 (two cracked walls, Magmus, chest).

There is no repeatable quest here. Once the story quest of the same name is done, Budger
Blackpowder waits inside with powder kegs, and Magmus takes the place of Cyndr. Before that
quest he is missing and the first wall cannot be passed.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import SHIVERPEAKS_PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

CENTRAL_TRANSFER_CHAMBER = 652
BATTLEDEPTHS = 625
LEVEL_1 = 607
LEVEL_2 = 608
LEVEL_3 = 609

NO_QUEST = 0
BUDGER_MODEL = AgentModelID.BUDGER_BLACKPOWDER.value
MOUNTAIN_HEART_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_HEART_OF_THE_SHIVERPEAKS.value

TOWN_EXIT: list[Point] = [(45.03, 4049.09), (-26.51, 4298.99), (-28.0, 5000.0)]

BATTLEDEPTHS_SHRINE: Point = (-4936.22, 18806.61)
DUNGEON_ENTRANCE: list[Point] = [(6086.21, 7057.40), (6000.0, 7850.0)]

L1_ENTRY_SHRINE: Point = (17943.33, 16389.94)
L1_MID_SHRINE: Point = (11713.08, 5403.88)
L1_FIRST_BAIT: Point = (12191.62, 8044.09)
L1_FIRST_FIGHT: Point = (13416.62, 6778.86)
L1_SECOND_BAIT: list[Point] = [(11617.80, 8303.25), (10452.45, 7429.76)]
L1_SECOND_FIGHT: Point = (12627.68, 7539.06)
L1_JETS_LANDING: Point = (10206.29, -1174.60)
L1_KEG: Point = (11653.14, -2999.84)
L1_WALL: Point = (12153.01, -3075.72)
L1_BEYOND_WALL: Point = (13090.47, -3493.61)
L1_EXIT: list[Point] = [(18741.37, -6903.53), (19400.0, -6902.0)]

L2_ENTRY_SHRINE: Point = (-16915.05, -11485.23)
L2_KEG: Point = (-17083.17, -4723.95)
L2_WALL: Point = (-17082.86, -3732.54)
L2_BEYOND_WALL: Point = (-17141.51, -2783.76)
L2_EXIT: list[Point] = [(-18106.89, 2781.32), (-18550.0, 3800.0)]

L3_ENTRY_SHRINE: Point = (4470.16, -18737.69)
L3_FIRST_KEG: Point = (1620.94, -17496.41)
L3_FIRST_WALL: Point = (1250.77, -17308.04)
L3_BEYOND_FIRST_WALL: Point = (568.80, -16590.93)
L3_SECOND_KEG: Point = (-5026.95, -11307.02)
L3_SECOND_WALL: Point = (-5135.87, -11450.55)
L3_BEYOND_SECOND_WALL: Point = (-5833.83, -12009.04)
L3_BOSS_SHRINE: Point = (-6360.77, -12114.77)

# One spot per hero, to keep the fire of Magmus from hitting the whole party.
BOSS_HERO_SPOTS: list[Point] = [
    (-6222.29, -15373.50),
    (-5926.83, -15850.45),
    (-5871.39, -16214.56),
    (-6187.76, -16374.11),
    (-6346.66, -16068.32),
    (-6812.14, -16346.64),
    (-6597.09, -16631.40),
]
BOSS_BAIT: Point = (-7757.44, -16774.36)
BOSS_FIGHT: Point = (-6149.72, -16129.50)
BOSS_LOOP: list[Point] = [
    (-6930.04, -17025.67),
    (-8105.45, -17453.22),
    (-9198.47, -16759.33),
    (-8098.74, -16312.37),
]
CHEST_RADIUS = 5000.0
WALL_ATTEMPTS = 3
BAIT_REACHED_RADIUS = 200.0

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdoqK8GmVPp5k7iB'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZikbTTwQwBopDRQNmOG'),
    HeroBuild(HeroType.Ogden.value, 'OwAT0GHD5xndPo+ukLSXs6jGBA'),
    HeroBuild(HeroType.Norgu.value, 'OQZDAcw7QCVrAIg5ZMfvCXDpDA'),
    HeroBuild(HeroType.Razah.value, 'OQljAoC8JOngmgprIME4weYNMA'),
)


def _pass_wall(keg_at: Point, wall: Point, beyond: Point, give_up: BehaviorTree | None = None) -> BehaviorTree:
    """Blast a cracked wall; `give_up` is tried before the run is started over."""
    attempts = [steps.blast_wall(keg_at, BUDGER_MODEL, wall, beyond) for _ in range(WALL_ATTEMPTS)]
    last = [give_up] if give_up is not None else []
    return BT.Selector(
        name='Pass Cracked Wall',
        children=[*attempts, *last, steps.restart_run(f'The cracked wall before {beyond} stays closed.')],
    )


# region Battledepths


def _take_battledepths_blessing() -> list[BehaviorTree]:
    return [
        CoreBT.Party.SetTitle(TitleID.Deldrimor.value),
        steps.fight_along([(-2717.82, 13840.79), (-3574.72, 16702.29)], 'To Battledepths Shrine'),
        steps.visit_beacon(BATTLEDEPTHS_SHRINE),
    ]


def _enter_dungeon() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-4578.75, 17981.39), (-2846.57, 16197.48), (-1507.33, 14539.88), (504.85, 12392.30)],
            'Leave Battledepths Shrine',
        ),
        steps.fight_along([(1983.16, 11926.92), (4464.64, 12074.37)], 'Battledepths Corridor', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along([(6455.33, 12192.29), (7787.21, 10012.39)], 'Cross Battledepths'),
        steps.fight_along([(6933.48, 7291.50)], 'To Dungeon Entrance', flag_heroes=True),
        steps.unflag_heroes(),
        BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
    ]


# endregion


# region Level 1


def _bait_along(points: Sequence[Point]) -> Callable[[], Point | None]:
    """A bait reached through `points` in order, for a group that is not in a straight line."""
    index = 0

    def _next() -> Point:
        nonlocal index
        if index < len(points) - 1 and steps.near(points[index], BAIT_REACHED_RADIUS):
            index += 1
        return points[index]

    return _next


def _level_1_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(17593.00, 14891.71), (17129.26, 13478.33), (17198.62, 11392.78)], 'Level 1 Start'),
        steps.fight_along([(17022.33, 10442.37), (15583.19, 9701.55)], 'Level 1 Turn', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along([(15542.61, 7604.66), (14973.19, 5741.35), L1_FIRST_FIGHT], 'To First Group'),
        steps.pull_enemies(lambda: L1_FIRST_BAIT, L1_FIRST_FIGHT, L1_FIRST_FIGHT),
        steps.fight_along([(12781.62, 7354.61), L1_SECOND_FIGHT], 'To Second Group'),
        steps.pull_enemies(_bait_along(L1_SECOND_BAIT), L1_SECOND_FIGHT, L1_SECOND_FIGHT),
        # The source runs through the next room, but here a run that does not pause for fights pulls
        # the player back and forth between the route and the enemies.
        steps.fight_along([(12231.55, 7915.80), (11198.48, 7782.44), (10955.70, 6664.44)], 'After Second Group'),
        steps.fight_along([L1_MID_SHRINE], 'To Middle Shrine'),
        BT.Wait(3000),
    ]


def _level_1_to_last_shrine() -> list[BehaviorTree]:
    def _budger_missing(_node: BehaviorTree.Node) -> BehaviorTree:
        if Routines.Agents.GetNearestAliveAgentByModelID(BUDGER_MODEL, Range.Compass.value):
            return BT.Failer('BudgerIsHere')
        return steps.stop_bot(
            'Budger Blackpowder is not at the first cracked wall. He only comes once the story quest '
            'Heart of the Shiverpeaks is done on this character.'
        )

    return [
        steps.fight_along(
            [
                (12275.94, 4203.56),
                (11526.44, 2575.12),
                (9528.85, 2878.38),
                (8857.51, 945.57),
                (9845.00, -478.08),
            ],
            'To Ice Jets',
        ),
        steps.cross_jets(L1_JETS_LANDING),
        steps.fight_along([L1_KEG], 'To Cracked Wall'),
        _pass_wall(L1_KEG, L1_WALL, L1_BEYOND_WALL, give_up=BT.Subtree('Is Budger Missing', _budger_missing)),
        steps.fight_along([(13473.38, -4369.54), (15294.90, -5864.79), (17059.63, -5874.75)], 'To Last Shrine'),
        BT.Wait(3000),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along([(17087.46, -6683.53), (17494.53, -6889.00), (18501.81, -6898.13)], 'To Level 2 Portal'),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _level_2_to_last_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-15769.58, -9872.19), (-17047.68, -8188.31), (-17886.95, -6002.51), L2_KEG], 'To Cracked Wall'
        ),
        _pass_wall(L2_KEG, L2_WALL, L2_BEYOND_WALL),
        steps.fight_along(
            [L2_BEYOND_WALL, (-17565.69, -1613.65), (-17710.03, 1053.89), (-16621.19, 1811.96)], 'To Last Shrine'
        ),
        BT.Wait(3000),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-17226.95, 2114.02), (-18027.95, 2396.60)], 'To Level 3 Portal'),
        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
    ]


# endregion


# region Level 3


def _level_3_to_boss_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(3452.17, -18141.42), L3_FIRST_KEG], 'To First Cracked Wall', flag_heroes=True),
        steps.unflag_heroes(),
        _pass_wall(L3_FIRST_KEG, L3_FIRST_WALL, L3_BEYOND_FIRST_WALL),
        steps.fight_along(
            [
                L3_BEYOND_FIRST_WALL,
                (-343.84, -15111.40),
                (-1212.58, -13662.25),
                (-3312.93, -12582.12),
                (-3749.50, -11257.64),
                (-4311.32, -10352.82),
                L3_SECOND_KEG,
            ],
            'To Second Cracked Wall',
            flag_heroes=True,
        ),
        steps.unflag_heroes(),
        _pass_wall(L3_SECOND_KEG, L3_SECOND_WALL, L3_BEYOND_SECOND_WALL),
        steps.fight_along([L3_BOSS_SHRINE], 'To Boss Shrine'),
        BT.Wait(3000),
    ]


def _kill_magmus() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-7043.23, -13149.57), (-6830.95, -14353.48)], 'To Boss Arena'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([BOSS_HERO_SPOTS[0]], 'Enter Boss Arena', flag_heroes=True),
        # Lifts the flag of the whole team, which would otherwise pull the heroes together again.
        steps.unflag_heroes(),
        BT.Wait(500),
        *[BT.FlagHero(position, *spot) for position, spot in enumerate(BOSS_HERO_SPOTS, start=1)],
        BT.Wait(3000),
        steps.walk_to_bait(lambda: BOSS_BAIT),
        BT.Move(BOSS_FIGHT, pause_on_combat=False, avoid_obstacles=False),
        steps.fight_along([(-6621.55, -16355.82)], 'Fight Pulled Enemies'),
        steps.unflag_heroes(),
        # Magmus splits into Magma Blisters, and the chest only comes once all of them are dead.
        steps.fight_until_gadget(BOSS_LOOP, MOUNTAIN_HEART_CHEST_GADGET, CHEST_RADIUS, timeout_ms=900_000),
    ]


def _collect_rewards(dungeon: Dungeon) -> list[BehaviorTree]:
    return [
        BT.Wait(3000),
        steps.record_result(dungeon),
        steps.loot_end_chest(MOUNTAIN_HEART_CHEST_GADGET),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _blessing(name: str, map_id: int, shrine: Point) -> Step:
        return _step(name, map_id, lambda: [steps.visit_beacon(shrine, BUDGER_MODEL)])

    return [
        _step(
            'Leave Central Transfer Chamber',
            CENTRAL_TRANSFER_CHAMBER,
            lambda: [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=BATTLEDEPTHS)],
        ),
        _step('Battledepths - Blessing', BATTLEDEPTHS, _take_battledepths_blessing),
        _step('Battledepths - Enter Dungeon', BATTLEDEPTHS, _enter_dungeon),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _step('Level 1 - Reach Middle Shrine', LEVEL_1, _level_1_to_middle_shrine),
        _step('Level 1 - Reach Last Shrine', LEVEL_1, _level_1_to_last_shrine),
        _step('Level 1 - Exit', LEVEL_1, _leave_level_1),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _step('Level 2 - Reach Last Shrine', LEVEL_2, _level_2_to_last_shrine),
        _step('Level 2 - Exit', LEVEL_2, _leave_level_2),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _step('Level 3 - Reach Boss Shrine', LEVEL_3, _level_3_to_boss_shrine),
        _step('Level 3 - Kill Magmus', LEVEL_3, _kill_magmus),
        _step('Level 3 - Rewards', LEVEL_3, lambda: _collect_rewards(dungeon)),
    ]


DUNGEON = Dungeon(
    key='heart_of_the_shiverpeaks',
    name='Heart of the Shiverpeaks',
    quest_id=NO_QUEST,
    route_map_ids=(CENTRAL_TRANSFER_CHAMBER, BATTLEDEPTHS, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=SHIVERPEAKS_PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=MOUNTAIN_HEART_CHEST_GADGET,
    escort_npc_names=('Budger Blackpowder',),
)
