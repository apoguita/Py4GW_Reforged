"""Darkrime Delves, ported from the GwAu3 "Farm_Dungeons - Public" script by Bubbletea.

Run: Longeye's Ledge -> Bjora Marches (Einarr's quest) -> Level 1 (powder kegs, boss key and lock,
bridge, ice spouts, dungeon key and lock) -> Level 2 (ice spouts, boss key and lock)
-> Level 3 (Havoc Soulwail, chest) -> thrown back to Bjora Marches, reward from Einarr.
"""

from __future__ import annotations

from collections.abc import Callable

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

LONGEYES_LEDGE = 650
BJORA_MARCHES = 482
LEVEL_1 = 635
LEVEL_2 = 636
LEVEL_3 = 637

QUEST_MISANTHROPIC_JOTUN = 811
QUEST_ACCEPT_DIALOG = 0x832B01
QUEST_TALK_DIALOG = 0x832B05
QUEST_REWARD_DIALOG = 0x832B07

DUNGEON_KEY = ModelID.Dungeon_Key.value
BOSS_KEY = ModelID.Boss_Key.value
KEG_GADGET = GadgetModelID.DWARVEN_POWDER_KEG_DARKRIME_DELVES.value
LEVER_GADGET = GadgetModelID.LEVER_DUNGEON_DARKRIME_DELVES.value
GATE_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_KEY_ROOM.value
# The same boss lock gadget serves Cathedral of Flames and Darkrime Delves.
BOSS_LOCK_GADGET = GadgetModelID.LOCK_DUNGEON_BOSS_CATHEDRAL_OF_FLAMES.value
HAVOC_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_DARKRIME_DELVES.value

KEY_EXPECTED_MS = 3_000
# The source waits this long next to Einarr before talking, without saying why.
EINARR_SETTLE_MS = 40_000
# The dungeon throws the party out three minutes after the boss died.
THROWN_OUT_TIMEOUT_MS = 240_000

TOWN_EXIT: list[Point] = [(-25754.96, 16041.74), (-26550.0, 16300.0)]

BJORA_PATH: list[Point] = [
    (17384.71, -16737.68),
    (14418.34, -14945.03),
    (11650.21, -12561.11),
    (9709.22, -8531.90),
    (6073.94, -5688.00),
    (3830.29, -1697.78),
    (482.46, -497.40),
    (-3851.23, -1788.15),
    (-7052.73, -2749.25),
    (-9723.53, 156.99),
    (-12443.31, 2287.14),
    (-15090.90, 2839.32),
    (-16984.67, 4159.93),
    (-17727.35, 4499.99),
    (-15426.31, 7911.68),
    (-13968.89, 11367.90),
    (-13733.97, 14204.89),
    (-15817.15, 13759.97),
]
EINARR: Point = (-15888.47, 13736.59)
# Leaves out the cave shrine of the source: it is a dead end with its NPC standing in the only way in.
EINARR_TO_ENTRANCE: list[Point] = [
    (-13359.92, 14335.21),
    (-11242.26, 16288.39),
    (-8625.95, 17350.53),
    (-7152.62, 18659.51),
]
DUNGEON_ENTRANCE: list[Point] = [(-6739.38, 19095.68), (-6350.0, 19850.0)]

L1_ENTRY_SHRINE: Point = (15126.76, 16660.75)
L1_SECOND_SHRINE: Point = (5964.00, -1536.34)
L1_FOURTH_SHRINE: Point = (-14915.67, 4244.40)
L1_FIRST_KEG: Point = (8035.14, 2450.18)
L1_FIRST_KEG_ROUTE: list[Point] = [(5867.48, 985.36), (5951.93, -76.28), (6469.46, -1240.35)]
L1_FIRST_DOOR: Point = (6715.30, -1504.60)
L1_BEFORE_FIRST_DOOR: Point = (6534.07, -1377.21)
L1_BEYOND_FIRST_DOOR: Point = (7176.97, -1911.14)
L1_FIRST_DOOR_TO_KEY: list[Point] = [
    (6994.04, -2864.88),
    (5856.38, -4291.53),
    (3826.19, -3958.51),
    (548.24, -3053.81),
    (-1159.84, -3477.63),
    (-1000.73, -2523.03),
]
L1_SECOND_KEG: Point = (-467.42, 1371.17)
L1_SECOND_KEG_ROUTE: list[Point] = [(430.86, 2162.21)]
L1_SECOND_DOOR: Point = (592.89, 2282.52)
L1_BEYOND_SECOND_DOOR: Point = (1265.27, 2760.23)
L1_BOSS_LOCK: Point = (1517.48, 3764.80)
L1_BEYOND_BOSS_LOCK: Point = (700.85, 5661.35)
L1_BEYOND_BRIDGE: Point = (-9111.03, 5626.16)
L1_BEFORE_LEVER: Point = (-12608.82, -1705.36)
L1_LEVER: Point = (-12207.16, -1728.67)
L1_AFTER_LEVER: Point = (-11803.99, -1554.90)
L1_LEVER_PASSAGE: Point = (-10585.56, -1673.89)
L1_KEY_HEROES: Point = (-5499.02, -2995.45)
L1_GATE_LOCK: Point = (-15466.03, 2588.37)
L1_BEYOND_GATE: Point = (-16662.90, 2376.82)
L1_EXIT: list[Point] = [(-18089.93, 10531.31), (-19000.0, 10900.0)]

L2_ENTRY_SHRINE: Point = (19852.52, 14298.67)
L2_SECOND_SHRINE: Point = (8179.88, 3409.99)
L2_THIRD_SHRINE: Point = (-15298.78, -4760.33)
L2_FOURTH_SHRINE: Point = (-13057.53, -14489.01)
L2_BEFORE_BOSS_LOCK: Point = (-19097.29, -644.80)
L2_BOSS_LOCK: Point = (-19265.34, -944.16)
L2_EXIT: list[Point] = [(-19285.65, -638.09), (-20200.0, -800.0)]

L3_ENTRY_SHRINE: Point = (-16374.24, 17858.68)
BOSS_LOOP: list[Point] = [(-15829.39, 11469.59), (-16949.02, 12267.45), (-17389.39, 10970.26)]
CHEST_RADIUS = 4000.0

REVIVED_AT_SHRINE_RADIUS = 1500.0

TAKE_L1_BOSS_KEY = 'Level 1 - Boss Key'
TAKE_DUNGEON_KEY = 'Level 1 - Dungeon Key'
TAKE_L2_BOSS_KEY = 'Level 2 - Boss Key'

HEROES = (
    HeroBuild(HeroType.Livia.value, 'OAhiYwh8UzEejzqq0cyNMvYA'),
    HeroBuild(HeroType.Xandra.value, 'OASjcMgMJPYTrX48xBNdmfiLGA'),
    HeroBuild(HeroType.MasterOfWhispers.value, 'OAhjQoGYIP3hhWVVaO5imDzLGA'),
    HeroBuild(HeroType.Gwen.value, 'OQlkAkC8QZi0JQTwQwBopTGgP2OG'),
    HeroBuild(HeroType.Olias.value, 'OAhjUwGYoSANUBKgbh4BNbTOXMA'),
    HeroBuild(HeroType.Norgu.value, 'OQREAZwTdI9CsCgAmnlBYJUG0DA'),
    HeroBuild(HeroType.Razah.value, 'OQlkAkC8QZizJQD0EGCmuMQNeHD'),
)


# region Bjora Marches


def _take_quest(dungeon: Dungeon) -> list[BehaviorTree]:
    def _settle(_node: BehaviorTree.Node) -> BehaviorTree:
        return BT.Selector(
            name='Settle Near Einarr',
            children=[BT.IsQuestState(dungeon.quest_id, 'active'), BT.Wait(EINARR_SETTLE_MS)],
        )

    return [
        steps.fight_along(BJORA_PATH, 'Cross Bjora Marches', avoid_obstacles=True),
        BT.Move(EINARR, avoid_obstacles=False),
        BT.Subtree('Wait For Einarr', _settle),
        steps.accept_quest(dungeon, EINARR, QUEST_ACCEPT_DIALOG),
        BT.MoveAndDialog(EINARR, QUEST_TALK_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS),
        BT.Wait(1000),
    ]


# endregion


# region Level 1


def _blast_first_door() -> BehaviorTree:
    return steps.blast_door(L1_FIRST_KEG, KEG_GADGET, L1_FIRST_KEG_ROUTE, L1_FIRST_DOOR)


def _level_1_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (12981.04, 15659.21),
                (11765.12, 14170.55),
                (8984.39, 13799.75),
                (6743.60, 13611.04),
                (4196.57, 12676.69),
                (4322.02, 10355.77),
                (5704.68, 8288.22),
            ],
            'To Keg Corridor',
        ),
        steps.fight_along(
            [(7778.80, 7480.70), (7745.03, 5467.54), (7477.93, 3688.68)], 'Keg Corridor', flag_heroes=True
        ),
        steps.unflag_heroes(),
        steps.fight_along([(8044.47, 2422.56)], 'To First Keg'),
        # The next step checks the door, and blasts it again if needed.
        steps.best_effort('First Keg', _blast_first_door(), 'The first keg was not placed; trying again later.'),
        steps.fight_along([L1_SECOND_SHRINE], 'To Second Shrine'),
    ]


def _pass_first_door() -> BehaviorTree:
    def _try() -> BehaviorTree:
        return BT.Sequence(
            name='Try First Door',
            children=[
                BT.Move(L1_BEFORE_FIRST_DOOR, pause_on_combat=False, avoid_obstacles=False),
                steps.walk_through(L1_BEYOND_FIRST_DOOR),
            ],
        )

    def _blast_again() -> BehaviorTree:
        return BT.Sequence(
            name='Blast First Door Again',
            children=[
                steps.fight_along([(6041.54, 1089.15), (7584.55, 2117.12)], 'Back To First Keg'),
                _blast_first_door(),
                _try(),
            ],
        )

    return BT.Selector(
        name='Pass First Door',
        children=[_try(), _blast_again(), _blast_again(), steps.restart_run('The first door stays closed.')],
    )


def _take_level_1_boss_key() -> list[BehaviorTree]:
    return [
        _pass_first_door(),
        steps.fight_along(L1_FIRST_DOOR_TO_KEY, 'To Boss Key'),
        steps.collect_key(BOSS_KEY, KEY_EXPECTED_MS),
    ]


def _level_1_to_third_shrine() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        if not steps.near(L1_SECOND_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return BT.Succeeder('AlreadyPastFirstDoor')
        return BT.Sequence(
            name='Second Shrine To Boss Key Room',
            children=[_pass_first_door(), steps.fight_along(L1_FIRST_DOOR_TO_KEY, 'Back To Boss Key Room')],
        )

    def _blast_second_door() -> BehaviorTree:
        return BT.Sequence(
            name='Open Second Door',
            children=[
                steps.blast_door(L1_SECOND_KEG, KEG_GADGET, L1_SECOND_KEG_ROUTE, L1_SECOND_DOOR),
                steps.walk_through(L1_BEYOND_SECOND_DOOR),
            ],
        )

    return [
        BT.Subtree('Approach Second Keg', _approach),
        steps.fight_along([(-648.94, -47.89), (-531.81, 1327.35)], 'To Second Keg'),
        BT.Selector(
            name='Pass Second Door',
            children=[
                _blast_second_door(),
                _blast_second_door(),
                _blast_second_door(),
                steps.restart_run('The second door stays closed.'),
            ],
        ),
        steps.fight_along([L1_BOSS_LOCK], 'To Boss Lock'),
        steps.open_lock(L1_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate(L1_BEYOND_BOSS_LOCK, TAKE_L1_BOSS_KEY),
    ]


def _level_1_to_fourth_shrine() -> list[BehaviorTree]:
    # The bridge is raised or lowered at random; the way around it is long.
    over_bridge = BT.Sequence(
        name='Over Bridge',
        children=[
            steps.walk_through(L1_BEYOND_BRIDGE),
            steps.fight_along([(-9294.67, 5566.63), (-11567.01, 5513.87)], 'Leave Bridge'),
        ],
    )
    around_bridge = BT.Sequence(
        name='Around Bridge',
        children=[
            steps.fight_along(
                [
                    (-7230.90, 5660.75),
                    (-4884.93, 6320.24),
                    (-4705.21, 9020.31),
                    (-3934.46, 11571.06),
                    (-5171.97, 12341.00),
                    (-8509.68, 14810.46),
                    (-9127.73, 15082.25),
                ],
                'To North Shrine',
            ),
            steps.fight_along(
                [
                    (-10767.18, 16533.16),
                    (-11587.40, 14519.52),
                    (-11374.56, 11273.16),
                    (-11237.38, 8441.42),
                    (-11389.27, 6394.81),
                ],
                'From North Shrine',
            ),
        ],
    )
    return [
        steps.fight_along(
            [
                (-585.27, 6690.00),
                (-713.23, 7005.09),
                (-3795.52, 5468.10),
                (-5230.02, 6244.04),
                (-6438.72, 5808.63),
                (-7754.23, 5575.86),
            ],
            'To Bridge',
        ),
        BT.Selector(name='Reach Far Side', children=[over_bridge, around_bridge]),
        steps.fight_along([(-12683.95, 4878.77), (-14694.94, 4267.22)], 'To Fourth Shrine'),
    ]


def _pass_lever_spouts() -> BehaviorTree:
    """The lever stands between ice spouts and opens the passage behind them."""

    def _try() -> BehaviorTree:
        return BT.Sequence(
            name='Pull Lever And Pass',
            children=[
                BT.Move(L1_BEFORE_LEVER, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
                steps.wait_for_jets(),
                steps.flag_heroes_at(L1_AFTER_LEVER),
                steps.pull_lever(L1_LEVER, LEVER_GADGET),
                BT.Move(L1_AFTER_LEVER, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
                steps.unflag_heroes(),
                steps.fight_along([L1_AFTER_LEVER], 'Clear After Lever'),
                steps.walk_through(L1_LEVER_PASSAGE),
            ],
        )

    return BT.Selector(
        name='Pass Lever Spouts',
        children=[_try(), _try(), steps.restart_run('The passage behind the lever stays closed.')],
    )


def _take_dungeon_key() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-14494.38, 3789.48), (-14305.18, 1774.22), (-13840.11, 203.31)], 'To First Ice Spouts'),
        steps.cross_jets((-13281.80, -739.06)),
        steps.fight_along([(-13150.74, -1139.20), (-13133.16, -2506.38)], 'To Lever'),
        _pass_lever_spouts(),
        steps.fight_along([(-9325.34, -1791.08), (-8734.80, -1861.46)], 'To Last Ice Spouts'),
        steps.cross_jets((-8047.52, -2189.38)),
        steps.fight_along([(-8381.82, -4179.46), (-6809.65, -3890.39), (-5344.80, -2917.07)], 'To Dungeon Key'),
        steps.wait_for_jets(),
        steps.flag_heroes_at(L1_KEY_HEROES),
        steps.collect_key(DUNGEON_KEY, KEY_EXPECTED_MS),
        BT.Move(L1_KEY_HEROES, pause_on_combat=False, avoid_obstacles=False),
        steps.unflag_heroes(),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        # After a death the dungeon key is kept, so the ice spouts are not visited again.
        if steps.near(L1_FOURTH_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return steps.fight_along([(-14494.38, 3789.48)], 'Fourth Shrine To Gate')
        return BT.Sequence(
            name='Dungeon Key To Gate',
            children=[
                steps.fight_along([(-6857.13, -3880.78), (-8352.29, -4205.38), (-8077.10, -2383.01)], 'Leave Key'),
                steps.cross_jets((-8999.28, -1870.98)),
                steps.fight_along([(-10341.08, -1709.13), (-11525.40, -1594.03)], 'Back To Lever'),
                steps.cross_jets((-12597.19, -2151.09)),
                steps.fight_along([(-13151.37, -1470.09), (-13281.80, -739.06)], 'Back To First Ice Spouts'),
                steps.cross_jets((-13840.11, 203.31)),
                steps.fight_along([(-14399.24, 2198.22)], 'To Gate'),
            ],
        )

    return [
        BT.Subtree('Approach Gate', _approach),
        steps.fight_along([(-14549.06, 2397.96)], 'Before Gate'),
        steps.open_lock(L1_GATE_LOCK, GATE_LOCK_GADGET),
        BT.Wait(3000),
        steps.pass_gate(L1_BEYOND_GATE, TAKE_DUNGEON_KEY),
        steps.fight_along(
            [
                (-17741.41, 2532.40),
                (-18654.71, 4437.27),
                (-19050.19, 6331.44),
                (-17876.95, 8326.22),
                (-17504.16, 9900.04),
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
            [
                (18057.06, 13305.94),
                (15938.10, 12760.05),
                (15201.70, 15356.58),
                (15723.63, 17351.37),
                (15755.23, 18978.68),
                (13238.16, 19155.57),
                (11690.24, 18012.28),
                (10642.48, 16381.08),
            ],
            'To Ice Spouts',
        ),
        steps.cross_jets((9916.70, 15460.14)),
        steps.fight_along(
            [
                (8204.63, 13654.08),
                (7153.06, 12157.56),
                (7831.78, 9809.81),
                (7149.29, 7012.35),
                (7437.63, 5408.36),
                (7501.55, 4341.50),
                L2_SECOND_SHRINE,
            ],
            'To Second Shrine',
        ),
    ]


def _level_2_to_third_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (7711.44, 993.34),
                (6657.96, -1916.49),
                (4461.17, -2470.75),
                (1463.05, -3455.62),
                (-873.56, -3261.13),
                (-3283.73, -2425.16),
                (-5348.33, -141.22),
                (-7249.20, 912.45),
                (-8631.67, 304.26),
                (-9666.61, -566.28),
                (-11336.74, -1688.21),
                (-11596.26, -3371.25),
                (-12909.17, -3598.10),
                (-15295.85, -4646.40),
            ],
            'To Third Shrine',
        ),
    ]


def _level_2_to_fourth_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-15928.75, -4047.72),
                (-18073.33, -5864.25),
                (-19273.70, -8810.20),
                (-19276.82, -12607.28),
                (-16512.76, -10812.16),
                (-13881.65, -11515.92),
                (-12990.12, -14473.88),
            ],
            'To Fourth Shrine',
        ),
    ]


def _take_level_2_boss_key() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-12926.18, -16679.14), (-13036.75, -17404.02), (-12724.40, -18656.62), (-11302.48, -18757.66)],
            'To Boss Key',
        ),
        steps.collect_key(BOSS_KEY, KEY_EXPECTED_MS),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    def _approach(_node: BehaviorTree.Node) -> BehaviorTree:
        # After a death the boss key is kept, and the party may already be back at the third shrine.
        if steps.near(L2_THIRD_SHRINE, REVIVED_AT_SHRINE_RADIUS):
            return BT.Succeeder('AlreadyAtThirdShrine')
        key_room = [(-12850.01, -17946.80), (-12922.70, -15956.16), (-12988.38, -14435.92)]
        return steps.fight_along(
            [
                *([] if steps.near(L2_FOURTH_SHRINE, REVIVED_AT_SHRINE_RADIUS) else key_room),
                (-13410.91, -12976.28),
                (-14626.20, -11041.15),
                (-17351.94, -11444.11),
                (-19369.38, -9903.49),
                (-18842.75, -7369.76),
                (-17028.88, -5055.47),
                (-15311.59, -4731.33),
            ],
            'Back To Third Shrine',
        )

    return [
        BT.Subtree('Approach Third Shrine', _approach),
        steps.fight_along(
            [(-15888.29, -4024.02), (-18229.57, -5132.31), (-18075.07, -3463.14), (-18060.55, -2791.77)],
            'To Last Ice Spouts',
        ),
        steps.cast_hero_skills(HeroType.Xandra.value, (steps.SHELTER,), interval_ms=2000),
        steps.cross_jets((-18081.59, -816.58)),
        steps.fight_along([L2_BEFORE_BOSS_LOCK], 'To Boss Lock'),
        steps.open_lock(L2_BOSS_LOCK, BOSS_LOCK_GADGET),
        BT.Wait(3000),
        BT.Selector(
            name='Enter Level 3',
            children=[
                BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
                steps.restart_from(TAKE_L2_BOSS_KEY, 'The boss gate is still closed.'),
            ],
        ),
    ]


# endregion


# region Level 3


def _level_3_to_boss_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-14245.99, 15915.47),
                (-12091.12, 15625.29),
                (-11019.48, 13944.72),
                (-10749.80, 11714.71),
                (-11502.87, 10056.31),
                (-13170.60, 7241.60),
                (-14467.17, 6335.98),
                (-16139.99, 5310.32),
            ],
            'To Boss Shrine',
        ),
    ]


def _kill_havoc_soulwail() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [(-16899.34, 6647.02), (-16490.34, 7955.41), (-15745.62, 9366.00), (-15336.97, 10173.94)],
            'To Havoc Soulwail',
        ),
        steps.fight_until_gadget(BOSS_LOOP, HAVOC_CHEST_GADGET, CHEST_RADIUS, timeout_ms=600_000),
    ]


def _collect_rewards(dungeon: Dungeon) -> list[BehaviorTree]:
    # Leaving any other way than being thrown out would mean crossing Bjora Marches again.
    claim_reward = BT.Sequence(
        name='Claim Reward In Bjora Marches',
        children=[
            BT.WaitForMapLoad(map_id=BJORA_MARCHES, timeout_ms=THROWN_OUT_TIMEOUT_MS),
            BT.Wait(5000),
            # The party comes back next to Einarr, not at the dungeon entrance.
            BT.MoveAndDialog(EINARR, QUEST_REWARD_DIALOG, target_distance=steps.NPC_SEARCH_RADIUS),
            BT.WaitForQuestState(dungeon.quest_id, 'missing', timeout_ms=5000),
        ],
    )
    return [
        BT.Wait(3000),
        steps.loot_end_chest(HAVOC_CHEST_GADGET),
        steps.record_result(dungeon),
        steps.best_effort('Quest Reward', claim_reward, 'The quest reward could not be taken.'),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _blessing(name: str, map_id: int, shrine: Point) -> Step:
        return _step(name, map_id, lambda: [steps.visit_beacon(shrine)])

    return [
        _step(
            "Leave Longeye's Ledge",
            LONGEYES_LEDGE,
            lambda: [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=BJORA_MARCHES)],
        ),
        _step(
            'Bjora Marches - Quest',
            BJORA_MARCHES,
            lambda: [CoreBT.Party.SetTitle(TitleID.Norn.value), *_take_quest(dungeon)],
        ),
        _step(
            'Bjora Marches - Enter Darkrime Delves',
            BJORA_MARCHES,
            lambda: [
                steps.fight_along(EINARR_TO_ENTRANCE, 'To Dungeon Entrance'),
                BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
            ],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _step('Level 1 - Reach Second Shrine', LEVEL_1, _level_1_to_second_shrine),
        _step(TAKE_L1_BOSS_KEY, LEVEL_1, _take_level_1_boss_key),
        _step('Level 1 - Reach Third Shrine', LEVEL_1, _level_1_to_third_shrine),
        _step('Level 1 - Reach Fourth Shrine', LEVEL_1, _level_1_to_fourth_shrine),
        _step(TAKE_DUNGEON_KEY, LEVEL_1, _take_dungeon_key),
        _step('Level 1 - Exit', LEVEL_1, _leave_level_1),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _step('Level 2 - Reach Second Shrine', LEVEL_2, _level_2_to_second_shrine),
        _step('Level 2 - Reach Third Shrine', LEVEL_2, _level_2_to_third_shrine),
        _step('Level 2 - Reach Fourth Shrine', LEVEL_2, _level_2_to_fourth_shrine),
        _step(TAKE_L2_BOSS_KEY, LEVEL_2, _take_level_2_boss_key),
        _step('Level 2 - Exit', LEVEL_2, _leave_level_2),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _step('Level 3 - Reach Boss Shrine', LEVEL_3, _level_3_to_boss_shrine),
        _step('Level 3 - Kill Havoc Soulwail', LEVEL_3, _kill_havoc_soulwail),
        _step('Level 3 - Rewards', LEVEL_3, lambda: _collect_rewards(dungeon)),
    ]


DUNGEON = Dungeon(
    key='darkrime_delves',
    name='Darkrime Delves',
    quest_id=QUEST_MISANTHROPIC_JOTUN,
    route_map_ids=(LONGEYES_LEDGE, BJORA_MARCHES, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=HAVOC_CHEST_GADGET,
)
