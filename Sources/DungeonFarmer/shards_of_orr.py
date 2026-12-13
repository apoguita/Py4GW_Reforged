"""Shards of Orr, ported from the BotsHub AutoIt farm (SoO.au3, by TDawg and Gahais).

Run: Vlox's Falls -> Arbor Bay (Shandra's quest) -> Level 1 (dungeon key, door) -> Level 2 (two torch
rooms, dungeon key, door) -> Level 3 (torch run past ten braziers, boss key, door, Fendi Nin, chest).

Braziers are lit with a torch carried in hand. The flame goes out after a while: lighting a
brazier rekindles it, so the torch is walked from brazier to brazier, back to the last one when
the flame dies. Identifiers checked against the Shards of Orr BT widget.

Still to read live: the gadget ids of the three doors, so these are found by position.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.enums_src.Title_enums import TitleID
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from . import builds
from . import steps
from .model import Dungeon
from .model import HeroBuild
from .model import Point
from .model import Step

VLOXS_FALLS = 624
ARBOR_BAY = 485
LEVEL_1 = 581
LEVEL_2 = 582
LEVEL_3 = 583

QUEST_LOST_SOULS = 0x324
QUEST_ACCEPT_DIALOG = 0x832401
# The AutoIt farm sends this one too when Shandra is talked to with the quest already done once.
QUEST_ACCEPT_AGAIN_DIALOG = 0x832405
QUEST_REWARD_DIALOG = 0x832407
SHANDRA: Point = (12056.0, -17882.0)
SHANDRA_NAME = 'Shandra'
SHANDRA_TIMEOUT_MS = 30_000
# Read live in Arbor Bay 2026-12-13; her names read empty there, so the name stays a fallback.
SHANDRA_MODEL_ID = 7071
SHANDRA_LEG_WAIT_MS = 5_000
# The way back from Fendi to the boss door, where Shandra can stay stuck behind the party.
# True where the leg crosses a trap, waited for like on the way in.
SHANDRA_SEARCH_ROUTE: list[tuple[Point, bool]] = [
    ((-15250.0, 15900.0), False),
    ((-13300.0, 13550.0), True),
    ((-10000.0, 11150.0), False),
    ((-9450.0, 10550.0), False),
    ((-9150.0, 10250.0), False),
    ((-8650.0, 9200.0), True),
    ((-9850.0, 7600.0), True),
]
# The Shards of Orr BT gives the quest log 15 s to clear after the reward dialog.
QUEST_REWARD_WAIT_MS = 15_000

DUNGEON_KEY = ModelID.Dungeon_Key.value
BOSS_KEY = ModelID.Boss_Key.value
# The torch changes model between unlit and lit; which id is which is not confirmed.
TORCH = (ModelID.Shards_Of_Orr_Torch.value, ModelID.Shards_Of_Orr_Torch_Other_State.value)
FENDI_CHEST_GADGET = GadgetModelID.CHEST_DUNGEON_SHARDS_OF_ORR.value
# Effect on the player while the torch burns.
TORCH_FLAME_EFFECT = 2545
ITEM_EXPECTED_MS = 3_000
TORCH_EXPECTED_MS = 5_000
BRAZIER_ATTEMPTS = 6
FLAME_WAIT_MS = 3_000
FENDI_TIMEOUT_MS = 600_000
CHEST_RADIUS = 3000.0

TOWN_EXIT: list[Point] = [(16448.0, 14830.0), (15827.0, 13368.0), (15450.0, 12680.0)]

ARBOR_SHRINE: Point = (16362.0, 11627.0)
ARBOR_TO_SHANDRA: list[Point] = [
    (13122.0, 10437.0),
    (10668.0, 6530.0),
    (11891.0, -224.0),
    (8803.0, -5104.0),
    (8125.0, -8247.0),
    (8634.0, -11529.0),
    (9559.0, -13494.0),
    (10314.0, -16111.0),
    (11156.0, -17802.0),
]
DUNGEON_ENTRANCE: list[Point] = [(11177.0, -17683.0), (10218.0, -18864.0), (9519.0, -19968.0), (9250.0, -20200.0)]
BACK_TO_SHANDRA: list[Point] = [(10218.0, -18864.0), (11177.0, -17683.0), (11996.0, -17846.0)]
L1_EXIT_TO_ARBOR: list[Point] = [(-15000.0, 8600.0), (-15650.0, 8900.0)]

L1_ENTRY_SHRINE: Point = (-11657.0, 10465.0)
L1_SECOND_SHRINE: Point = (9200.0, 12000.0)
L1_THIRD_SHRINE: Point = (16000.0, 12000.0)
L1_DOOR: Point = (15041.0, 5475.0)

L2_ENTRY_SHRINE: Point = (-14076.0, -19457.0)
L2_TORCH_CHEST: Point = (-14709.0, -16548.0)
L2_ROOM_1_EXIT: Point = (-11000.0, -6000.0)
L2_DOOR: Point = (-18725.0, -9171.0)
L2_EXIT: list[Point] = [(-18725.0, -9171.0), (-19300.0, -8200.0)]

L3_ENTRY_SHRINE: Point = (17544.0, 18810.0)
L3_SECOND_SHRINE: Point = (-2300.0, 8000.0)
L3_TORCH_CHEST: Point = (16134.0, 17590.0)
L3_DOOR: Point = (-9214.0, 6323.0)
FENDI_ARENA: list[Point] = [(-15250.0, 15900.0), (-16300.0, 16600.0), (-15850.0, 17500.0)]

REACH_L1_SECOND_SHRINE = 'Level 1 - Reach Second Shrine'
TAKE_L1_KEY = 'Level 1 - Dungeon Key'
LEAVE_L1 = 'Level 1 - Exit'
L2_FIRST_ROOM = 'Level 2 - First Torch Room'
REACH_L3_SECOND_SHRINE = 'Level 3 - Reach Second Shrine'
LIGHT_L3_BRAZIERS = 'Level 3 - Braziers'
TAKE_L3_KEY = 'Level 3 - Boss Key'

# Each shrine with the step that starts there, in route order. Level 2 has a single shrine.
STEPS_FROM_SHRINES: dict[int, list[tuple[Point, str]]] = {
    LEVEL_1: [
        (L1_ENTRY_SHRINE, REACH_L1_SECOND_SHRINE),
        (L1_SECOND_SHRINE, TAKE_L1_KEY),
        (L1_THIRD_SHRINE, LEAVE_L1),
    ],
    LEVEL_3: [
        (L3_ENTRY_SHRINE, REACH_L3_SECOND_SHRINE),
        (L3_SECOND_SHRINE, LIGHT_L3_BRAZIERS),
    ],
}

# Same team as Bloodstone Caves: neither source names hero builds.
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


# region Doors


def _open_door(position: Point, label: str) -> BehaviorTree:
    """`steps.open_lock` by position until the door ids are known."""
    return steps.open_lock_at(position, label)


# endregion


# region Torch and braziers


def _holding_torch() -> bool:
    return Agent.IsHoldingItem(Player.GetAgentID())


def _flame_lit() -> bool:
    return GLOBAL_CACHE.Effects.HasEffect(Player.GetAgentID(), TORCH_FLAME_EFFECT)


def _take_torch_from_chest(chest: Point) -> BehaviorTree:
    return BT.Sequence(
        name='Take Torch',
        children=[
            BT.Selector(
                name='Open Torch Chest',
                children=[
                    BehaviorTree(BehaviorTree.ConditionNode(name='HoldingTorch', condition_fn=_holding_torch)),
                    steps.best_effort(
                        'Torch Chest',
                        steps.use_gadget_at(chest, clicks=2, interval_ms=1500),
                        'The torch chest could not be opened; looking for a torch on the ground.',
                    ),
                ],
            ),
            steps.collect_bundle(TORCH, TORCH_EXPECTED_MS, 'Torch'),
        ],
    )


def _fetch_torch(step_on_loss: str) -> BehaviorTree:
    """Pick up the torch wherever it was dropped, such as where the player died."""
    return BT.Selector(
        name='Fetch Torch',
        children=[
            BehaviorTree(BehaviorTree.ConditionNode(name='HoldingTorch', condition_fn=_holding_torch)),
            BT.PickupGroundItemByModelID(TORCH, max_distance=20_000.0, timeout_ms=90_000),
            steps.restart_from(step_on_loss, 'No torch found.'),
        ],
    )


def _carry_torch(points: Sequence[Point], name: str) -> BehaviorTree:
    return steps.carry_along(points, name, TORCH, 'Torch')


def _while_lit(child: BehaviorTree) -> BehaviorTree:
    """Run `child`, failing as soon as the torch flame goes out."""

    def _run(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if not _flame_lit():
            x, y = Player.GetXY()
            Player.Move(x, y)
            child.reset()
            return _State.FAILURE
        child.blackboard = node.blackboard
        return child.tick()

    return BehaviorTree(BehaviorTree.ActionNode(name='WhileTorchLit', action_fn=_run))


def _light(brazier: Point) -> BehaviorTree:
    return BT.Sequence(
        name='Light Brazier',
        children=[
            steps.use_gadget_at(brazier, clicks=3),
            BehaviorTree(
                BehaviorTree.WaitUntilNode(
                    name='WaitFlame',
                    condition_fn=lambda: _State.SUCCESS if _flame_lit() else _State.RUNNING,
                    timeout_ms=FLAME_WAIT_MS,
                )
            ),
        ],
    )


def _carry_flame(previous: Point, via: Sequence[Point], brazier: Point) -> BehaviorTree:
    """Walk the lit torch to the next brazier, going back to rekindle it at the last one when it goes out."""

    def _attempt(index: int) -> BehaviorTree:
        rekindle = [BT.Move(previous, pause_on_combat=False, avoid_obstacles=False), _light(previous)] if index else []
        return BT.Sequence(
            name=f'Carry Flame (attempt {index + 1})',
            children=[
                *rekindle,
                _while_lit(BT.Move([*via, brazier], pause_on_combat=False, avoid_obstacles=False)),
                _light(brazier),
            ],
        )

    return BT.Selector(name='Carry Flame', children=[_attempt(index) for index in range(BRAZIER_ATTEMPTS)])


def _light_braziers(first: Point, route: Sequence[tuple[Sequence[Point], Point]]) -> BehaviorTree:
    """Light the torch at `first`, then each brazier of `route` in turn, reached through its own waypoints.

    Fighting is held off on the way: the torch replaces the weapon, and a stop lets the flame die.
    """
    children: list[BehaviorTree] = [
        steps.hold_fire(),
        BT.Move(first, pause_on_combat=False, avoid_obstacles=False),
        _light(first),
    ]
    previous = first
    for via, brazier in route:
        children.append(_carry_flame(previous, via, brazier))
        previous = brazier
    children += [BT.DropBundle(), BottingTree.EnableCombatTree(), steps.resume_looting()]
    return BT.Sequence(name='Light Braziers', children=children)


# endregion


# region Arbor Bay


def _shandra_dialog(dialog_id: int, state: str) -> BehaviorTree:
    return BT.Sequence(
        name=f'Shandra {dialog_id:#x}',
        children=[
            BT.MoveAndDialog(SHANDRA, dialog_id, target_distance=steps.NPC_SEARCH_RADIUS),
            BT.WaitForQuestState(QUEST_LOST_SOULS, state, timeout_ms=5000),
        ],
    )


def _take_quest() -> BehaviorTree:
    return BT.Selector(
        name='Take Lost Souls',
        children=[
            _shandra_dialog(QUEST_ACCEPT_DIALOG, 'active'),
            _shandra_dialog(QUEST_ACCEPT_AGAIN_DIALOG, 'active'),
        ],
    )


def _handle_quest() -> BehaviorTree:
    """Hand in a finished quest, then take it again; Shandra only offers it after one visit to Level 1."""
    hand_in = BT.Selector(
        name='Hand In Lost Souls',
        children=[
            BT.Sequence(
                name='Quest Done',
                children=[
                    BT.IsQuestState(QUEST_LOST_SOULS, 'complete'),
                    steps.best_effort(
                        'Quest Reward',
                        _shandra_dialog(QUEST_REWARD_DIALOG, 'missing'),
                        'The Lost Souls reward could not be taken.',
                    ),
                ],
            ),
            BT.Succeeder('NothingToHandIn'),
        ],
    )
    visit_level_1 = BT.Sequence(
        name='Visit Level 1 And Ask Again',
        children=[
            BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
            BT.MoveAndExitMap(L1_EXIT_TO_ARBOR, target_map_id=ARBOR_BAY),
            BT.Move(BACK_TO_SHANDRA, pause_on_combat=False, avoid_obstacles=False),
            _take_quest(),
        ],
    )
    return BT.Selector(
        name='Lost Souls',
        children=[
            BT.IsQuestState(QUEST_LOST_SOULS, 'active'),
            BT.Sequence(name='Take Quest', children=[hand_in, _take_quest()]),
            steps.best_effort(
                'Quest After Level 1 Visit', visit_level_1, 'Lost Souls could not be taken; going in without it.'
            ),
        ],
    )


# endregion


# region Level 1


def _level_1_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along(
            [
                (-11750.0, 9925.0),
                (-10486.0, 9587.0),
                (-6196.0, 10260.0),
                (-4000.0, 12000.0),
            ],
            'To First Poison Trap',
        ),
        steps.cross_jets((-2200.0, 13000.0)),
        steps.fight_along([(2650.0, 16200.0), (3350.0, 15400.0)], 'To Second Poison Trap'),
        steps.cross_jets((4200.0, 14325.0)),
        steps.cross_jets((7600.0, 12500.0)),
        steps.fight_along([L1_SECOND_SHRINE], 'To Second Shrine'),
    ]


def _take_level_1_key() -> list[BehaviorTree]:
    return [
        steps.fight_along([(7300.0, 12200.0), (6300.0, 10400.0)], 'Kill Key Boss'),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
        steps.fight_along([(11200.0, 13900.0)], 'Before Poison Trap'),
        steps.cross_jets((12500.0, 14250.0)),
        steps.fight_along([(13750.0, 15900.0), (16000.0, 17000.0), L1_THIRD_SHRINE], 'To Third Shrine'),
    ]


def _leave_level_1() -> list[BehaviorTree]:
    return [
        steps.fight_along([(14000.0, 7400.0)], 'To Poison Traps'),
        steps.cross_jets((14400.0, 6000.0)),
        steps.cross_jets((15000.0, 5300.0)),
        _open_door(L1_DOOR, 'Level 1 Door'),
        steps.fight_along([(18000.0, 1900.0), (19700.0, 700.0)], 'Past Door', flag_heroes=True),
        steps.unflag_heroes(),
        BT.Selector(
            name='Enter Level 2',
            children=[
                BT.MoveAndExitMap([(20000.0, 900.0), (20400.0, 1300.0)], target_map_id=LEVEL_2),
                steps.restart_from(TAKE_L1_KEY, 'The way to Level 2 is still closed.'),
            ],
        ),
    ]


# endregion


# region Level 2


def _level_2_first_room() -> list[BehaviorTree]:
    # A wipe sends the party back to the only shrine of the level, before this room.
    return [
        steps.fight_along([(-14600.0, -16650.0), (-16600.0, -16500.0)], 'To Torch Chest'),
        _take_torch_from_chest(L2_TORCH_CHEST),
        _carry_torch([(-9300.0, -17300.0), (-9600.0, -16600.0)], 'To Torch Room'),
        _light_braziers(
            (-11242.0, -14612.0),
            [
                ([(-10033.0, -12701.0)], (-11019.0, -11550.0)),
                ([], (-9028.0, -9021.0)),
                ([], (-6805.0, -11511.0)),
                ([], (-8984.0, -13842.0)),
            ],
        ),
        steps.fight_along(
            [(-9358.0, -12411.0), (-10143.0, -11136.0), (-8871.0, -9951.0), (-7722.0, -11522.0)],
            'Clear Torch Room',
            flag_heroes=True,
        ),
        steps.unflag_heroes(),
        BT.Move((-8912.0, -13586.0), pause_on_combat=False, avoid_obstacles=False),
        steps.collect_bundle(TORCH, TORCH_EXPECTED_MS, 'Torch'),
        _carry_torch([(-10500.0, -9600.0), (-11000.0, -7800.0), L2_ROOM_1_EXIT], 'To Second Torch Room'),
    ]


def _level_2_second_room() -> list[BehaviorTree]:
    return [
        _fetch_torch(L2_FIRST_ROOM),
        _carry_torch([L2_ROOM_1_EXIT, (-6900.0, -4200.0)], 'To Poison Trap'),
        steps.cross_jets((-5000.0, -3500.0)),
        steps.collect_bundle(TORCH, TORCH_EXPECTED_MS, 'Torch'),
        _carry_torch([(-4000.0, -4000.0), (-3900.0, -4163.0)], 'Into Second Torch Room'),
        _light_braziers((-3717.0, -4254.0), [([], (-8251.0, -3240.0)), ([], (-8278.0, -1670.0))]),
        steps.fight_along(
            [(-6553.0, -2347.0), (-7733.0, -2487.0), (-6481.0, -2668.0)], 'Clear Second Torch Room', flag_heroes=True
        ),
        steps.unflag_heroes(),
        steps.collect_key(DUNGEON_KEY, ITEM_EXPECTED_MS),
    ]


def _leave_level_2() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-9000.0, -4350.0)], 'To Poison Trap'),
        steps.cross_jets((-11204.0, -4331.0)),
        steps.fight_along([(-11500.0, -8400.0), (-16000.0, -8700.0), (-17500.0, -9500.0)], 'To Door'),
        _open_door(L2_DOOR, 'Level 2 Door'),
        BT.Selector(
            name='Enter Level 3',
            children=[
                BT.MoveAndExitMap(L2_EXIT, target_map_id=LEVEL_3),
                steps.restart_from('Level 2 - Second Torch Room', 'The way to Level 3 is still closed.'),
            ],
        ),
    ]


# endregion


# region Level 3


def _level_3_to_second_shrine() -> list[BehaviorTree]:
    return [
        steps.fight_along([(16337.0, 16366.0), (16313.0, 17997.0)], 'Leave Shrine', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along([(16000.0, 18400.0), (10000.0, 19425.0)], 'To Poison Trap'),
        steps.cross_jets((9600.0, 18700.0)),
        steps.fight_along([(9100.0, 18000.0)], 'Past Poison Trap'),
        steps.fight_along([(9000.0, 17000.0), (8000.0, 15000.0)], 'Down The Slope', flag_heroes=True),
        steps.unflag_heroes(),
        steps.fight_along(
            [(4000.0, 9200.0), (1800.0, 7500.0), (2300.0, 8000.0), (1100.0, 7100.0), L3_SECOND_SHRINE],
            'To Second Shrine',
        ),
    ]


def _light_level_3_braziers() -> list[BehaviorTree]:
    # The way back west is cleared first: the torch run cannot stop to fight.
    return [
        steps.fight_along(
            [(-4500.0, 6500.0), (-6523.0, 5533.0), (-10000.0, 3400.0), (-11500.0, 3500.0)], 'Clear Brazier Way'
        ),
        steps.fight_along(
            [
                (-4723.0, 6703.0),
                (-1337.0, 7825.0),
                (2913.0, 8190.0),
                (5846.0, 11037.0),
                (9796.0, 18960.0),
                (14068.0, 19549.0),
            ],
            'Back To Torch Chest',
        ),
        _take_torch_from_chest(L3_TORCH_CHEST),
        _light_braziers(
            (15692.0, 17111.0),
            [
                ([], (12969.0, 19842.0)),
                ([(9657.0, 18783.0)], (8236.0, 16950.0)),
                ([(8000.0, 14708.0), (6102.0, 12590.0)], (5549.0, 9920.0)),
                ([], (-536.0, 6109.0)),
                ([(-2346.0, 7961.0), (-4329.0, 6606.0)], (-3814.0, 5599.0)),
                ([], (-4959.0, 7558.0)),
                ([], (-7532.0, 4536.0)),
                ([], (-8814.0, 3727.0)),
                ([], (-11044.0, 482.0)),
                ([], (-12686.0, 2945.0)),
            ],
        ),
    ]


def _take_level_3_key() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-11600.0, 2400.0), (-10000.0, 3000.0)], 'Kill Key Boss'),
        steps.collect_key(BOSS_KEY, ITEM_EXPECTED_MS, 'Boss Key'),
        steps.fight_along([(-9200.0, 6000.0)], 'To Boss Door'),
        _open_door(L3_DOOR, 'Level 3 Door'),
        steps.fight_along([(-9850.0, 7600.0), (-8650.0, 9200.0)], 'Past Boss Door'),
    ]


def _kill_fendi() -> list[BehaviorTree]:
    return [
        steps.fight_along([(-9850.0, 7600.0)], 'To Poison Traps'),
        steps.cross_jets((-8650.0, 9200.0)),
        steps.cross_jets((-9150.0, 10250.0)),
        steps.fight_along([(-9450.0, 10550.0)], 'Past Poison Traps'),
        BT.Move((-10000.0, 11150.0), pause_on_combat=False, avoid_obstacles=False),
        steps.fight_along([(-13300.0, 13550.0)], 'Before Fire Traps'),
        steps.cross_jets((-15250.0, 15900.0)),
        steps.fight_until_gadget(FENDI_ARENA, FENDI_CHEST_GADGET, CHEST_RADIUS, timeout_ms=FENDI_TIMEOUT_MS),
    ]


def _shandra_agent() -> int:
    """Shandra by model, or by name: NPC names often read empty on this client."""
    for agent_id in AgentArray.GetAgentArray():
        if not Agent.IsValid(agent_id) or Agent.IsDead(agent_id):
            continue
        if int(Agent.GetModelID(agent_id) or 0) == SHANDRA_MODEL_ID:
            return agent_id
        if SHANDRA_NAME.lower() in (Agent.GetNameByID(agent_id) or '').lower():
            return agent_id
    return 0


def _take_reward_inside() -> BehaviorTree:
    """Talk to Shandra for the Lost Souls reward once Fendi is dead.

    She follows the party through Level 3 and can stay stuck in a corridor behind it, so when she
    does not show up the way back to the boss door is searched, waiting for the traps on the way.
    """
    shandra = 0
    searched = False

    def _reset() -> BehaviorTree.NodeState:
        nonlocal shandra, searched
        shandra = 0
        searched = False
        return _State.SUCCESS

    def _look() -> BehaviorTree.NodeState:
        nonlocal shandra
        shandra = _shandra_agent()
        if not shandra:
            return _State.RUNNING
        steps.log(f'Shandra found: model id {Agent.GetModelID(shandra)} at {Agent.GetXY(shandra)}.')
        return _State.SUCCESS

    def _wait_for_shandra(timeout_ms: int) -> BehaviorTree:
        return BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name='WaitForShandra', condition_fn=_look, throttle_interval_ms=500, timeout_ms=timeout_ms
            )
        )

    def _still_on_level_3() -> bool:
        nonlocal searched
        searched = True
        return int(Map.GetMapID() or 0) == LEVEL_3

    def _search_leg(point: Point, past_trap: bool) -> BehaviorTree:
        return BT.Sequence(
            name=f'Search Shandra At {point}',
            children=[
                BehaviorTree(BehaviorTree.ConditionNode(name='OnLevel3', condition_fn=_still_on_level_3)),
                *([steps.wait_for_jets()] if past_trap else []),
                BT.Move(point, pause_on_combat=False, avoid_obstacles=False),
                _wait_for_shandra(SHANDRA_LEG_WAIT_MS),
            ],
        )

    def _target() -> BehaviorTree.NodeState:
        Player.ChangeTarget(shandra)
        return _State.SUCCESS

    def _taken() -> BehaviorTree.NodeState:
        steps.log('Lost Souls reward taken in the dungeon.')
        return _State.SUCCESS

    def _explain() -> BehaviorTree.NodeState:
        if shandra:
            reason = 'Shandra did not answer the reward dialog in time'
        elif searched:
            reason = 'Shandra was not found, even on the way back to the boss door'
        else:
            reason = f'Shandra did not show up within {SHANDRA_TIMEOUT_MS // 1000} s'
        steps.log(
            f'Lost Souls reward not taken in the dungeon: {reason}; Shandra in Arbor Bay takes it next run.',
            warning=True,
        )
        return _State.SUCCESS

    return BT.Selector(
        name='Quest Reward',
        children=[
            BT.Sequence(
                name='Take Quest Reward',
                children=[
                    BehaviorTree(BehaviorTree.ActionNode(name='ResetShandraSearch', action_fn=_reset)),
                    BT.Selector(
                        name='Find Shandra',
                        children=[
                            _wait_for_shandra(SHANDRA_TIMEOUT_MS),
                            *[_search_leg(point, past_trap) for point, past_trap in SHANDRA_SEARCH_ROUTE],
                        ],
                    ),
                    BehaviorTree(BehaviorTree.ActionNode(name='TargetShandra', action_fn=_target, aftercast_ms=250)),
                    BT.InteractTargetAndSendDialog(QUEST_REWARD_DIALOG),
                    BT.Wait(1000),
                    BT.SendDialog(QUEST_REWARD_DIALOG),
                    BT.WaitForQuestState(QUEST_LOST_SOULS, 'missing', timeout_ms=QUEST_REWARD_WAIT_MS),
                    BehaviorTree(BehaviorTree.ActionNode(name='LogRewardTaken', action_fn=_taken)),
                ],
            ),
            BehaviorTree(BehaviorTree.ActionNode(name='ExplainNoReward', action_fn=_explain)),
        ],
    )


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        return name, lambda: steps.on_map(dungeon, map_id, name, build())

    def _route_step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]]) -> Step:
        shrines = STEPS_FROM_SHRINES.get(map_id, [])
        return _step(
            name,
            map_id,
            lambda: [steps.never_loot(TORCH), steps.go_back_if_revived_earlier(name, shrines), *build()],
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
        _step("Leave Vlox's Falls", VLOXS_FALLS, lambda: [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=ARBOR_BAY)]),
        _step(
            'Arbor Bay - Blessing',
            ARBOR_BAY,
            lambda: [CoreBT.Party.SetTitle(TitleID.Asuran.value), steps.visit_beacon(ARBOR_SHRINE)],
        ),
        _step(
            'Arbor Bay - Enter Shards of Orr',
            ARBOR_BAY,
            lambda: [
                steps.fight_along(ARBOR_TO_SHANDRA, 'To Shandra'),
                _handle_quest(),
                BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
            ],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _route_step(REACH_L1_SECOND_SHRINE, LEVEL_1, _level_1_to_second_shrine),
        _route_step(TAKE_L1_KEY, LEVEL_1, _take_level_1_key),
        _route_step(LEAVE_L1, LEVEL_1, _leave_level_1),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _route_step(L2_FIRST_ROOM, LEVEL_2, _level_2_first_room),
        _route_step('Level 2 - Second Torch Room', LEVEL_2, _level_2_second_room),
        _route_step('Level 2 - Exit', LEVEL_2, _leave_level_2),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _route_step(REACH_L3_SECOND_SHRINE, LEVEL_3, _level_3_to_second_shrine),
        _route_step(LIGHT_L3_BRAZIERS, LEVEL_3, _light_level_3_braziers),
        _route_step(TAKE_L3_KEY, LEVEL_3, _take_level_3_key),
        _route_step('Level 3 - Kill Fendi', LEVEL_3, _kill_fendi),
        _step(
            'Level 3 - Rewards',
            LEVEL_3,
            lambda: [
                BT.Wait(3000),
                steps.loot_end_chest(FENDI_CHEST_GADGET),
                _take_reward_inside(),
                steps.record_result(dungeon),
            ],
        ),
    ]


DUNGEON = Dungeon(
    key='shards_of_orr',
    name='Shards of Orr',
    quest_id=QUEST_LOST_SOULS,
    route_map_ids=(VLOXS_FALLS, ARBOR_BAY, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=builds.PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=FENDI_CHEST_GADGET,
    # Shandra takes a reward still due in Arbor Bay, on the way to the next run.
    keep_finished_quest=True,
)
