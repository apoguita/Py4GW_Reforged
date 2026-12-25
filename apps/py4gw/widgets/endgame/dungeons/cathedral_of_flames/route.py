"""Cathedral of Flames, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Doomlore Shrine -> Level 1 (key, lock) -> Level 2 (poison jets, key, lock)
-> Level 3 (key, lock, boss key, fire jets, boss lock, Murakai) -> reward in Doomlore Shrine.
"""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import HERO_FIGHT
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

DOOMLORE_SHRINE = 648
LEVEL_1 = 560
LEVEL_2 = 567
LEVEL_3 = 568

QUEST_TEMPLE_OF_THE_DAMNED = 801
QUEST_ACCEPT_DIALOG = 0x832101
QUEST_TALK_DIALOG = 0x832105
ENTER_DUNGEON_DIALOG = 0x88
QUEST_REWARD_DIALOG = 0x832107
QUEST_GIVER: Point = (-19166.0, 17980.0)

DUNGEON_KEY = ModelID.Dungeon_Key.value
BOSS_KEY = ModelID.Boss_Key.value
SURMIA_CARVING = ModelID.Exquisite_Surmia_Carving.value
DUNGEON_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON.value
KEY_ROOM_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_KEY_ROOM.value
BOSS_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_BOSS_CATHEDRAL_OF_FLAMES.value
MURAKAI_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_CATHEDRAL_OF_FLAMES.value

# Waits for a key to drop: short where it only may lie around, long where it has to be.
KEY_PASSING_MS = 1_000
KEY_EXPECTED_MS = 3_000

L1_ENTRY_SHRINE: Point = (-18282.04, -8584.02)
L1_LOCK: Point = (-13407.75, 3160.48)
L1_EXIT: list[Point] = [(-18987.34, 682.49), (-19500.0, 520.0)]

L2_ENTRY_SHRINE: Point = (-7223.29, 16120.60)
L2_LOCK: Point = (10402.06, 12451.32)
L2_EXIT: list[Point] = [(16355.60, 8773.04), (16800.0, 8700.0)]

L3_ENTRY_SHRINE: Point = (17161.98, 1075.70)
L3_MID_SHRINE: Point = (9158.59, -11229.96)
L3_BOSS_SHRINE: Point = (812.84, -4627.37)
L3_KEY_ROOM_LOCK: Point = (-6698.12, -15083.65)
L3_BOSS_LOCK: Point = (951.53, -5729.16)
L3_BEFORE_FIRE_JETS: Point = (1098.04, -6314.30)
L3_AFTER_FIRE_JETS: Point = (1091.90, -5598.21)
L3_MID_SHRINE_TO_BRIDGE: list[Point] = [
    (9748.29, -12550.44),
    (10386.37, -14519.17),
    (8641.00, -15698.63),
    (7005.65, -17276.36),
    (5840.97, -19467.42),
]
# Enemies on the side branch, halfway across, pull the party off the bridge, and pathfinding then
# circles there. Crossed in straight lines instead, with a stop at the branch to come back to.
L3_BRIDGE: list[Point] = [
    (3078.50, -19475.27),
    (1281.0, -19421.0),
    (154.31, -19491.55),
    (-1400.75, -19394.49),
]
L3_AFTER_BRIDGE: list[Point] = [(-3241.69, -18871.45), (-5369.73, -16937.57)]
BOSS_LOOP: list[Point] = [(-719.61, 1549.28), (214.67, 1515.18), (130.36, 620.85), (-756.47, 516.27)]
CHEST_RADIUS = 5000.0

REVIVED_AT_SHRINE_RADIUS = 1500.0

REACH_L3_MID_SHRINE = 'Level 3 - Reach Middle Shrine'
TAKE_BOSS_KEY = 'Level 3 - Boss Key'

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OAWjMMgMJPYTrX48xBNdmjwLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhkQoG4hEyzdoqK8GmVPp5k7iB'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZi0JQTwQwBopTGgP2OG', HERO_FIGHT),
    HeroBuild(HeroType.Ogden.value, 'OwAT0GHD5xndPo+ukLSXs6jGBA'),
    HeroBuild(HeroType.Norgu.value, 'OQZDAcw7QCVrANB5ZIg4UXDpDA', HERO_FIGHT),
    HeroBuild(HeroType.Razah.value, 'OQlkAkC8QZizJQD0EGCmuMQNeHD', HERO_FIGHT),
)


# region Town


def _enter_dungeon() -> BehaviorTree:
    return BT.Sequence(
        name='Enter Cathedral',
        children=[
            BT.MoveAndDialog(QUEST_GIVER, QUEST_TALK_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS),
            BT.Wait(1000),
            BT.SendDialog(ENTER_DUNGEON_DIALOG),
            BT.WaitForMapLoad(map_id=LEVEL_1),
        ],
    )


def _claim_reward() -> BehaviorTree:
    return BT.MoveAndDialog(QUEST_GIVER, QUEST_REWARD_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS)


# endregion


# region Level 1


def _level_1_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-17546.03, -9465.70)], 'Leave Entry Shrine'),
        steps.fight_along([(-15850.48, -8629.69)], 'First Corridor', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along([(-14716.71, -8689.59), (-12382.66, -8603.75)], 'To First Hall'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along(
            [
                (-10991.78, -8565.29),
                (-11038.81, -5505.62),
                (-11363.25, -4103.09),
                (-13417.49, -3524.67),
                (-12827.54, -2135.58),
                (-10410.80, 519.64),
                (-11906.28, 1995.09),
            ],
            'To Key Guards',
        ),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along([(-12917.39, 3386.93)], 'Kill Key Guards'),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
        steps.open_lock(L1_LOCK, DUNGEON_LOCK_GADGET),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along([(-14222.16, 2473.59)], 'Through Level 1 Gate'),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-15946.02, 2036.34),
                (-16536.27, 741.38),
                (-17020.11, 2000.00),
                (-17907.20, 2133.76),
                (-18324.20, 1426.01),
                (-18506.88, 872.02),
            ],
            'To Level 2 Portal',
        ),
        BT.MoveAndExitMap(L1_EXIT, target_map_id=LEVEL_2),
    ]


# endregion


# region Level 2


def _level_2_to_middle_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-3649.33, 15223.04), (-2174.56, 13800.59)], 'Leave Entry Shrine'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along(
            [(-1912.97, 11435.51), (-1924.68, 10871.66), (323.52, 11730.39), (2781.53, 12412.57)],
            'To First Poison Jets',
        ),
        steps.cross_jets((3192.91, 13201.58)),
        steps.fight_along([(3502.21, 14076.48), (4040.78, 14734.46), (4088.64, 15347.57)], 'To Second Poison Jets'),
        steps.cross_jets((5075.75, 16283.96)),
        steps.fight_along(
            [
                (5983.75, 17333.57),
                (7435.77, 17668.04),
                (8316.80, 16191.33),
                (6893.04, 14336.02),
                (5143.38, 12057.13),
            ],
            'To Middle Shrine',
        ),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along([(6705.04, 12668.03), (8035.54, 13086.06)], 'To Key Guards'),
        steps.protective_spirits(interval_ms=3000),
        steps.fight_along([(9026.17, 12985.64), (9756.64, 12880.32)], 'Kill Key Guards'),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
        steps.open_lock(L2_LOCK, DUNGEON_LOCK_GADGET),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along([(11069.57, 11746.63), (11888.79, 10691.59)], 'Through Level 2 Gate'),
        steps.fight_along(
            [(13265.31, 8869.82), (13933.72, 9433.41), (15496.97, 10393.47), (15646.53, 9251.93)],
            'Last Corridor',
            flag_heroes=True,
        ),
        steps.unflag_heroes(),
        steps.fight_along([(15908.45, 8749.17), (16055.83, 8995.81)], 'To Level 3 Portal'),
        BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
    ]


# endregion


# region Level 3


def _level_3_entry() -> list[BehaviorTree]:
    return [
        steps.fight_along([(16659.35, -517.89)], 'Clear Level 3 Entry'),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.visit_beacon(L3_ENTRY_SHRINE),
    ]


def _level_3_to_middle_shrine() -> list[BehaviorTree]:
    # The key of the first lock drops from any of the groups met before the long hall.
    return [
        steps.fight_along([(16607.00, -661.89)], 'First Group'),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.fight_along([(15669.71, -1244.79)], 'Second Group'),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.fight_along([(14323.71, -2225.85)], 'Third Group', flag_heroes=True),
        steps.collect_key(DUNGEON_KEY, KEY_PASSING_MS),
        steps.fight_along([(15309.38, -3463.30)], 'Fourth Group', flag_heroes=True),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
        steps.unflag_heroes(),
        steps.fight_along(
            [
                (17083.99, -5533.50),
                (17422.58, -7673.37),
                (15998.42, -8543.62),
                (13312.28, -8600.21),
                (12029.14, -9380.98),
                (11359.38, -11758.23),
                (12529.47, -13751.68),
                (11430.05, -14298.30),
                (9991.98, -13270.22),
                (9084.84, -11275.48),
            ],
            'To Middle Shrine',
        ),
    ]


def _cross_bridge() -> BehaviorTree:
    return BT.Sequence(
        name='Middle Shrine To Far Side',
        children=[
            steps.fight_along(L3_MID_SHRINE_TO_BRIDGE, 'To Bridge'),
            steps.fight_straight(L3_BRIDGE, 'Cross Bridge'),
            steps.fight_along(L3_AFTER_BRIDGE, 'Leave Bridge'),
        ],
    )


def _take_boss_key() -> list[BehaviorTree]:
    return [
        _cross_bridge(),
        steps.fight_along([(-6720.43, -15445.86)], 'To Boss Key Room'),
        steps.open_lock(L3_KEY_ROOM_LOCK, KEY_ROOM_LOCK_GADGET),
        steps.pass_gate((-7742.37, -13666.89), REACH_L3_MID_SHRINE),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_along(
            [(-8718.95, -13130.85), (-9026.71, -12411.36), (-9072.73, -11688.29)],
            'Boss Key Room',
            flag_heroes=True,
        ),
        steps.collect_key(BOSS_KEY, KEY_PASSING_MS),
        steps.fight_along([(-9346.17, -11202.34)], 'End Of Boss Key Room', flag_heroes=True),
        steps.collect_key(BOSS_KEY, KEY_EXPECTED_MS),
        steps.unflag_heroes(),
    ]


def _open_boss_gate() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        # After a death the boss key is kept, so the key room is not visited again.
        if steps.near(L3_MID_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return _cross_bridge()
        return BT.Sequence(
            name='Key Room To Boss Gate',
            children=[
                steps.fight_along([(-8680.44, -12689.08), (-7263.59, -14533.99)], 'Leave Key Room', flag_heroes=True),
                steps.unflag_heroes(),
                steps.fight_along([(-5512.42, -16791.55)], 'Past Key Room Gate'),
            ],
        )

    return [
        BT.Subtree('Approach Boss Gate', _approach),
        steps.fight_along(
            [
                (-3496.01, -14990.38),
                (-3605.28, -12426.69),
                (-3623.22, -10667.02),
                (-3731.71, -8570.10),
                (-1654.04, -8878.01),
                (246.04, -7542.59),
                L3_BEFORE_FIRE_JETS,
            ],
            'To Fire Jets',
        ),
        steps.cross_jets(L3_AFTER_FIRE_JETS),
        steps.open_lock(L3_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Move(L3_AFTER_FIRE_JETS, pause_on_combat=False, avoid_obstacles=False),
        BT.Wait(3000),
        steps.pass_gate(L3_BOSS_SHRINE, TAKE_BOSS_KEY),
    ]


def _kill_murakai() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-385.06, -3016.69), (-1152.41, -1511.11), (-1864.98, -324.20)], 'To Murakai'),
        BT.Wait(3000),
        steps.fight_along([(-1267.52, 413.57)], 'Enter Arena'),
        BT.Wait(3000),
        steps.protective_spirits(interval_ms=2000),
        steps.fight_until_gadget(BOSS_LOOP, MURAKAI_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, children: list[BehaviorTree]) -> BehaviorTree:
        return steps.on_map(dungeon, map_id, name, children)

    return [
        (
            'Enter Cathedral',
            lambda: _step(
                'Enter Cathedral',
                DOOMLORE_SHRINE,
                [steps.accept_quest(dungeon, QUEST_GIVER, QUEST_ACCEPT_DIALOG), _enter_dungeon()],
            ),
        ),
        (
            'Level 1 - Blessing',
            lambda: _step(
                'Level 1 - Blessing',
                LEVEL_1,
                [
                    CoreBT.Party.SetTitle(TitleID.Ebon_Vanguard.value),
                    steps.visit_beacon(L1_ENTRY_SHRINE),
                ],
            ),
        ),
        (
            'Level 1 - Reach Middle Shrine',
            lambda: _step('Level 1 - Reach Middle Shrine', LEVEL_1, _level_1_to_middle_shrine()),
        ),
        ('Level 1 - Exit', lambda: _step('Level 1 - Exit', LEVEL_1, _leave_level_1())),
        (
            'Level 2 - Blessing',
            lambda: _step(
                'Level 2 - Blessing', LEVEL_2, [steps.visit_beacon(L2_ENTRY_SHRINE)]
            ),
        ),
        (
            'Level 2 - Reach Middle Shrine',
            lambda: _step('Level 2 - Reach Middle Shrine', LEVEL_2, _level_2_to_middle_shrine()),
        ),
        ('Level 2 - Exit', lambda: _step('Level 2 - Exit', LEVEL_2, _leave_level_2())),
        ('Level 3 - Blessing', lambda: _step('Level 3 - Blessing', LEVEL_3, _level_3_entry())),
        (REACH_L3_MID_SHRINE, lambda: _step(REACH_L3_MID_SHRINE, LEVEL_3, _level_3_to_middle_shrine())),
        (TAKE_BOSS_KEY, lambda: _step(TAKE_BOSS_KEY, LEVEL_3, _take_boss_key())),
        ('Level 3 - Open Boss Gate', lambda: _step('Level 3 - Open Boss Gate', LEVEL_3, _open_boss_gate())),
        ('Level 3 - Kill Murakai', lambda: _step('Level 3 - Kill Murakai', LEVEL_3, _kill_murakai())),
        (
            'Level 3 - Chest',
            # The quest is only complete with the carving from the chest. The reward is
            # claimed by the next town step, where the quest giver is.
            lambda: _step(
                'Level 3 - Chest',
                LEVEL_3,
                [
                    BT.Wait(3000),
                    steps.loot_end_chest(MURAKAI_CHEST_GADGET, SURMIA_CARVING),
                    steps.record_result(dungeon),
                ],
            ),
        ),
    ]


DUNGEON = Dungeon(
    key='cathedral_of_flames',
    name='Cathedral of Flames',
    quest_id=QUEST_TEMPLE_OF_THE_DAMNED,
    route_map_ids=(DOOMLORE_SHRINE, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=MURAKAI_CHEST_GADGET,
    claim_reward_in_town=_claim_reward,
    quest_item_model_id=SURMIA_CARVING,
)
