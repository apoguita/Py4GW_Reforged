"""Catacombs of Kathandrax, route from the Zaishen Bounty route data (apps/py4gw/widgets/endgame/bounties/_shared/routes).

Run: Doomlore Shrine -> Dalada Uplands -> Sacnoth Valley (Swithin Nye's quest) -> Level 1 (dungeon
key, lock) -> Level 2 (dungeon key, lock) -> Level 3 (boss key, lock, Ilsundur, chest) -> end timer
back to Sacnoth Valley, where the next run starts; town is only visited when the timer fails.

Kathandrax's Crusher asks for the Hammer of Kathandrax: Swithin Nye takes it in Sacnoth Valley on
the way to the next run (unless the keep option abandons the quest in the dungeon to keep the
hammer for the Survivor title), and offers the quest again only after one visit to Level 1 (as Shandra
does in Shards of Orr; inferred from the hammer exchange bot, which zones through Level 1 each time).

Still to read live: the lock ids, so locks are found by position. The end chest is gadget 8921
(read live); the chest search also accepts the other unassigned dungeon chest ids or a chest name.
"""

from __future__ import annotations

from collections.abc import Callable

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as CoreBT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.enemy_blacklist import EnemyBlacklist
from py4gw.widgets.endgame.dungeons._shared import steps
from py4gw.widgets.endgame.dungeons._shared.builds import PLAYER_TEMPLATES
from py4gw.widgets.endgame.dungeons._shared.model import CONTEXT
from py4gw.widgets.endgame.dungeons._shared.model import Dungeon
from py4gw.widgets.endgame.dungeons._shared.model import HeroBuild
from py4gw.widgets.endgame.dungeons._shared.model import Point
from py4gw.widgets.endgame.dungeons._shared.model import Step

DOOMLORE_SHRINE = 648
DALADA_UPLANDS = 647
SACNOTH_VALLEY = 651
LEVEL_1 = 570
LEVEL_2 = 571
LEVEL_3 = 676

QUEST_KATHANDRAXS_CRUSHER = 805
QUEST_ACCEPT_DIALOG = 0x832501
QUEST_REWARD_DIALOG = 0x832507
REWARD_ATTEMPTS = 3
SWITHIN_NYE: Point = (18392.0, -18153.0)
# The route data waits 20 s before talking to him, without saying why: he may still be walking in.
SWITHIN_TIMEOUT_MS = 20_000
SWITHIN_RADIUS = 400.0

HAMMER = ModelID.Hammer_of_Kathandrax.value
KEYS = (ModelID.Dungeon_Key.value, ModelID.Boss_Key.value)
KEY_EXPECTED_MS = 3_000
# Dungeon chest ids not given to any dungeon yet; the Kathandrax chest is assumed to be one of them.
# Ilsundur, level 29, stands still in his arena (model read live 2026-12-13).
ILSUNDUR_MODEL_ID = AgentModelID.ILSUNDUR_LORD_OF_FIRE.value
# 8921 seen live at (-277, -529) once Ilsundur died (2026-12-13); the others are fallbacks.
CHEST_ID_CANDIDATES = (8921, 8924, 8928, 8929)
CHEST_NAME_WORD = 'chest'
CHEST_RADIUS = 3000.0
ILSUNDUR_TIMEOUT_MS = 600_000
# The end timer puts the party back in Sacnoth Valley after about three minutes (190 s in the other
# dungeon widgets); assumed to land near Swithin Nye, as the other dungeons do near their quest giver.
THROWN_OUT_TIMEOUT_MS = 240_000

TOWN_EXIT: list[Point] = [(-15746.0, 14047.0), (-15389.0, 13543.0)]

DALADA_PATH: list[Point] = [
    (-16441.63, 6963.09),
    (-13127.78, 3064.42),
    (-12153.60, -1620.56),
    (-10799.39, -5933.95),
    (-10792.64, -10339.91),
    (-6457.85, -12080.34),
    (-2524.05, -14339.00),
    (1768.76, -14194.90),
    (5492.09, -15560.70),
    (10669.48, -17345.08),
]
DALADA_EXIT: list[Point] = [(14302.0, -19624.0), (14341.57, -20040.52)]

SACNOTH_PATH: list[Point] = [
    (9735.01, 15041.05),
    (7494.28, 11407.95),
    (8390.69, 6935.53),
    (10675.85, 2786.21),
    (13007.0, 537.0),
    (13070.0, -242.0),
    (14042.0, -3084.0),
    (15032.0, -5761.0),
    (16279.0, -8732.0),
    (16803.0, -11677.0),
    (16081.0, -14671.0),
    (15564.0, -15130.0),
    (15698.0, -16081.0),
    (15950.0, -16720.0),
    (16574.0, -17106.0),
    (17273.0, -17819.0),
    (18016.0, -17953.0),
]
DUNGEON_ENTRANCE: list[Point] = [(18969.0, -16616.0), (19300.0, -16214.0), (19750.0, -16000.0)]
L1_EXIT_TO_SACNOTH: list[Point] = [(18591.0, -19263.0), (18600.0, -21000.0)]

L1_ENTRY_SHRINE: Point = (18591.0, -19263.0)
L1_TO_FIRING_TRAP: list[Point] = [
    (16931.0, -12494.0),
    (17207.0, -7925.0),
    (14918.0, -7749.0),
    (11474.0, -7842.0),
    (10416.0, -5539.0),
    # Walked live, 2026-12-13.
    (7531.0, -5896.0),
]
# The trap at (6667, -6043) never stops firing: run through it on the floor the user walked (2026-12-13).
L1_FIRING_TRAP_CROSSING: list[Point] = [
    (6648.0, -5943.0),
    (6197.0, -6059.0),
    (5709.0, -6077.0),
    (5112.0, -6020.0),
    (4410.0, -5917.0),
    (3922.0, -5681.0),
]
L1_TO_KEY_BOSS: list[Point] = [
    (3846.0, -5735.0),
    (3043.0, -3928.0),
    (884.0, -874.0),
    (1341.0, 2467.0),
    (1144.0, 6985.0),
    (2559.0, 5923.0),
    (2713.0, 3236.0),
]
# The key boss's loop has traps 7915, 8142 and 8143 on the floor: fighting there wiped the party
# twice (run 5). The party runs through them to a spot the user chose live and fights there.
L1_KEY_BOSS_SAFE_SPOT: Point = (3783.0, 2788.0)
L1_KEY_BOSS_IN: list[Point] = [(3048.0, 3094.0), (3482.0, 2877.0), L1_KEY_BOSS_SAFE_SPOT]
L1_KEY_BOSS_OUT: list[Point] = [(3482.0, 2877.0), (3048.0, 3094.0), (2707.0, 3311.0)]
# Where the user flags the heroes for this fight (live, 2026-12-13); the flag stays for the whole battle.
L1_KEY_BOSS_HERO_FLAG: Point = (2991.0, 3071.0)
KEY_BOSS_FIGHT_TIMEOUT_MS = 120_000
L1_TO_LOCK: list[Point] = [
    (2706.0, 3249.0),
    (1776.0, 7082.0),
    (1583.0, 548.0),
    (-3177.0, -3347.0),
    (-5038.0, -3833.0),
    (-6285.0, -1829.0),
]
L1_LOCK: Point = (-6580.0, -1760.0)
L1_BEYOND_LOCK: Point = (-7289.0, 1554.0)
L1_TO_EXIT: list[Point] = [
    (-10048.0, 2702.0),
    (-11995.0, 3903.0),
    (-14103.0, 3363.0),
    (-15343.0, 836.0),
    (-15323.0, -1626.0),
]
L1_EXIT: list[Point] = [(-16501.0, -2834.0), (-17246.0, -3047.0)]

L2_ENTRY_SHRINE: Point = (16788.0, -4903.0)
L2_TO_LOCK: list[Point] = [
    (17041.0, -2297.0),
    (14643.0, -1055.0),
    (10890.0, -88.0),
    (8972.0, -2056.0),
    (11669.0, -3465.0),
    (10538.0, -5279.0),
    (8932.0, -7961.0),
    (6932.0, -9110.0),
    (2559.0, -11594.0),
    (-65.0, -11220.0),
    (-159.0, -12956.0),
    (-4616.0, -11013.0),
    (-5659.0, -9367.0),
    (-6334.0, -9676.0),
]
L2_LOCK: Point = (-6506.0, -9604.0)
L2_BEYOND_LOCK: Point = (-12446.0, -10556.0)
L2_TO_EXIT: list[Point] = [
    (-13585.0, -6775.0),
    (-12181.0, -6214.0),
    (-10611.0, -5580.0),
    (-12588.0, -2664.0),
    (-15983.0, -2022.0),
]
L2_EXIT: list[Point] = [(-16618.0, -637.0), (-17328.0, -616.0)]

L3_ENTRY_SHRINE: Point = (-17643.0, 9567.0)
# Where wipes before Ilsundur revived the party (live, 2026-12-13).
L3_ARENA_SHRINE: Point = (-5382.0, -2421.0)
L3_TO_LOCK: list[Point] = [
    (-16516.0, 9739.0),
    (-15766.0, 10602.0),
    (-14412.0, 12811.0),
    (-12814.0, 14520.0),
    (-11008.0, 12973.0),
    (-11090.0, 12388.0),
]
L3_LOCK: Point = (-11323.0, 11996.0)
L3_BEYOND_LOCK: Point = (-8854.0, 9113.0)
L3_TO_ILSUNDUR: list[Point] = [
    (-8021.0, 5645.0),
    (-9357.0, 4307.0),
    (-9170.0, 3126.0),
    (-7615.0, 371.0),
    (-5556.0, -2726.0),
    (-4493.0, -3762.0),
    (-3638.0, -4432.0),
    (-3069.0, -5488.0),
    (-470.0, -6029.0),
    (1541.0, -6450.0),
    (1998.0, -5392.0),
    (-1003.0, -5422.0),
    (-1214.0, -4219.0),
    (326.0, -4118.0),
    (761.0, -2639.0),
    (612.0, -816.0),
    (715.0, 820.0),
    (-669.0, 2050.0),
    (-1438.0, 2109.0),
    (-2395.0, 1825.0),
]
# The route data ends here, so Ilsundur is assumed to fight around these points.
ILSUNDUR_ARENA: list[Point] = [(-642.0, 2062.0), (345.0, 247.0), (-35.0, -563.0)]

ENTER_CATACOMBS_STEP = 'Sacnoth Valley - Enter Catacombs'
L1_TO_LOCK_STEP = 'Level 1 - To Lock'
L2_TO_LOCK_STEP = 'Level 2 - To Lock'
L3_TO_LOCK_STEP = 'Level 3 - To Lock'

# Same team as Shards of Orr: the route data names no hero builds.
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


# region Sacnoth Valley


def _keep_hammer() -> bool:
    return CONTEXT.options.keep_quest_item


def _wait_for_swithin() -> BehaviorTree:
    """Give Swithin Nye the time to reach his spot, logging his model once he is there."""

    def _here() -> BehaviorTree.NodeState:
        npcs = AgentArray.Filter.ByDistance(AgentArray.GetNPCMinipetArray(), SWITHIN_NYE, SWITHIN_RADIUS)
        if not npcs:
            return _State.RUNNING
        steps.log(f'Swithin Nye: model id {Agent.GetModelID(npcs[0])} at {Agent.GetXY(npcs[0])}.')
        return _State.SUCCESS

    return steps.best_effort(
        'Wait For Swithin Nye',
        BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name='WaitForSwithin', condition_fn=_here, throttle_interval_ms=500, timeout_ms=SWITHIN_TIMEOUT_MS
            )
        ),
        'Nobody stands at Swithin Nye spot; talking anyway.',
    )


def _swithin_dialog(dialog_id: int, state: str) -> BehaviorTree:
    return BT.Sequence(
        name=f'Swithin Nye {dialog_id:#x}',
        children=[
            BT.MoveAndDialog(SWITHIN_NYE, dialog_id, target_distance=steps.NPC_SEARCH_RADIUS),
            BT.WaitForQuestState(QUEST_KATHANDRAXS_CRUSHER, state, timeout_ms=5000),
        ],
    )


def _handle_quest() -> BehaviorTree:
    """Hand in the hammer from the last run, then take the quest again.

    Swithin Nye offers the quest again only after a trip into Level 1 and back (confirmed live, 2026-12-13).
    """
    hand_in = BT.Sequence(
        name='Hand In Hammer',
        children=[
            # Kept hammers are for the Survivor title, not for Swithin Nye.
            BehaviorTree(BehaviorTree.ConditionNode(name='HandsInHammers', condition_fn=lambda: not _keep_hammer())),
            BT.IsItemInInventoryBags(HAMMER),
            BT.IsQuestState(QUEST_KATHANDRAXS_CRUSHER, 'active'),
            steps.best_effort(
                'Quest Reward',
                # One try right after the end timer left the hammer in the bags (live, run 2):
                # the dialog can go out before his window opens.
                BT.Selector(
                    name='Reward Attempts',
                    children=[_swithin_dialog(QUEST_REWARD_DIALOG, 'missing') for _ in range(REWARD_ATTEMPTS)],
                ),
                "The Kathandrax's Crusher reward could not be taken.",
            ),
        ],
    )
    visit_level_1 = BT.Sequence(
        name='Visit Level 1 And Ask Again',
        children=[
            BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
            BT.MoveAndExitMap(L1_EXIT_TO_SACNOTH, target_map_id=SACNOTH_VALLEY),
            BT.Move(SWITHIN_NYE, pause_on_combat=False, avoid_obstacles=False),
            _swithin_dialog(QUEST_ACCEPT_DIALOG, 'active'),
        ],
    )
    take_quest = BT.Selector(
        name='Take Quest',
        children=[
            BT.IsQuestState(QUEST_KATHANDRAXS_CRUSHER, 'active'),
            # The first run of a session may find him ready to give it.
            _swithin_dialog(QUEST_ACCEPT_DIALOG, 'active'),
            steps.best_effort(
                'Quest After Level 1 Visit',
                visit_level_1,
                "Kathandrax's Crusher could not be taken; going in without it.",
            ),
        ],
    )
    return BT.Sequence(
        name="Kathandrax's Crusher",
        children=[BT.Selector(name='Hand In If Due', children=[hand_in, BT.Succeeder('NothingToHandIn')]), take_quest],
    )


# endregion


# region Levels


# Boulders rolling through the Level 3 trap field and Ilsundur's arena are targetable foes:
# chasing them got the party flattened (live, 2026-12-13).
ROLLING_BOULDER_MODEL_ID = AgentModelID.ROLLING_BOULDER.value


# The HeroAI enemy blacklist is saved and global, so the boulders are taken off it again after the end
# chest when this run put them on it. A run stopped before the chest leaves them listed, as logged.
_boulders_added_by_run = False


def _ignore_rolling_boulders() -> BehaviorTree:
    """Put the boulders on the HeroAI enemy blacklist, once per step."""

    def _add() -> BehaviorTree.NodeState:
        global _boulders_added_by_run
        blacklist = EnemyBlacklist()
        if not blacklist.contains(ROLLING_BOULDER_MODEL_ID):
            blacklist.add(ROLLING_BOULDER_MODEL_ID)
            _boulders_added_by_run = True
            steps.log(
                f'Rolling boulders (model {ROLLING_BOULDER_MODEL_ID}) added to the saved HeroAI enemy blacklist '
                'until the end chest; a run stopped before it leaves them there.'
            )
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='IgnoreRollingBoulders', action_fn=_add))


def _forget_rolling_boulders() -> BehaviorTree:
    """Take the boulders off the enemy blacklist when this run put them there."""

    def _remove() -> BehaviorTree.NodeState:
        global _boulders_added_by_run
        if _boulders_added_by_run:
            EnemyBlacklist().remove(ROLLING_BOULDER_MODEL_ID)
            _boulders_added_by_run = False
            steps.log(f'Rolling boulders (model {ROLLING_BOULDER_MODEL_ID}) removed from the enemy blacklist.')
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='ForgetRollingBoulders', action_fn=_remove))


def _route(points: list[Point], name: str) -> BehaviorTree:
    """fight_along from the route point nearest the player.

    A restarted step (after a stuck move, say) would otherwise walk back to its first point,
    through every trap on the way, as seen live on Level 1.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        position = Player.GetXY()
        start = min(range(len(points)), key=lambda index: Utils.Distance(position, points[index]))
        if start:
            steps.log(f'{name}: resuming at route point {start + 1} of {len(points)}.')
        return steps.fight_along(points[start:], name)

    return BT.Subtree(name, _build)


def _leave_level(
    lock: Point, label: str, beyond: Point, key_step: str, route: list[Point], exit_points: list[Point], next_map: int
) -> list[BehaviorTree]:
    """Use the key on the lock, pass the gate and take the portal to the next level."""
    return [
        # Keys are usually looted on the way; this catches one left on the ground.
        steps.collect_key(KEYS, KEY_EXPECTED_MS),
        steps.open_lock_at(lock, label),
        BT.Wait(3000),
        steps.pass_gate(beyond, key_step),
        _route(route, 'To Portal'),
        BT.Selector(
            name='Take Portal',
            children=[
                BT.MoveAndExitMap(exit_points, target_map_id=next_map),
                steps.restart_from(key_step, 'The way to the next level is still closed.'),
            ],
        ),
    ]


def _chest_agent() -> int:
    """The end chest: one of the unassigned dungeon chest ids, or a gadget named like a chest."""
    gadgets = AgentArray.Filter.ByDistance(AgentArray.GetGadgetArray(), ILSUNDUR_ARENA[-1], CHEST_RADIUS)
    for gadget in gadgets:
        if int(Agent.GetGadgetID(gadget) or 0) in CHEST_ID_CANDIDATES:
            return gadget
        if CHEST_NAME_WORD in (Agent.GetNameByID(gadget) or '').lower():
            return gadget
    return 0


def _ilsundur_dead() -> bool:
    """Ilsundur seen dead: a dead boss stays in the enemy array, at 0 health."""
    return any(
        Agent.GetModelID(enemy) == ILSUNDUR_MODEL_ID and Agent.IsDead(enemy) for enemy in AgentArray.GetEnemyArray()
    )


def _kill_ilsundur() -> list[BehaviorTree]:
    def _chest_found() -> bool:
        chest = _chest_agent()
        if chest:
            steps.log(f'End chest: gadget id {Agent.GetGadgetID(chest)} at {Agent.GetXY(chest)}.')
            return True
        # A chest the lists miss must not keep the party circling a dead boss's arena (live, run 2).
        if _ilsundur_dead():
            steps.log(
                'Ilsundur is dead but no known end chest is in sight; collecting the rewards anyway.', warning=True
            )
            return True
        return False

    return [
        _route(L3_TO_ILSUNDUR, 'To Ilsundur'),
        BT.Selector(
            name='Fight Until Chest',
            children=[
                BehaviorTree(
                    BehaviorTree.RepeaterUntilSuccessNode(
                        BT.Sequence(
                            name='Boss Loop',
                            children=[
                                steps.fight_along(ILSUNDUR_ARENA, 'Ilsundur Arena'),
                                BT.Wait(500),
                                BehaviorTree(BehaviorTree.ConditionNode(name='ChestFound', condition_fn=_chest_found)),
                            ],
                        ).root,
                        timeout_ms=ILSUNDUR_TIMEOUT_MS,
                        name='RepeatUntilChest',
                    )
                ),
                steps.restart_run('The end chest never appeared.'),
            ],
        ),
    ]


def _log_landing() -> BehaviorTree.NodeState:
    position = Player.GetXY()
    distance = Utils.Distance(position, SWITHIN_NYE)
    steps.log(f'End timer: back in Sacnoth Valley at {position}, {distance:.0f} from Swithin Nye.')
    return _State.SUCCESS


def _collect_rewards(dungeon: Dungeon) -> list[BehaviorTree]:
    def _loot(_node: BehaviorTree.Node) -> BehaviorTree:
        chest = _chest_agent()
        if not chest:
            return steps.take_quest_item(HAMMER)
        return steps.loot_end_chest(int(Agent.GetGadgetID(chest)), HAMMER)

    def _abandon_to_keep(_node: BehaviorTree.Node) -> BehaviorTree:
        # Abandoning the quest in the dungeon keeps the hammer; the next run takes the quest again.
        if not _keep_hammer():
            return BT.Succeeder('HandInHammerNextRun')
        return steps.best_effort(
            'Keep Hammer',
            BT.Sequence(
                name='Abandon Quest To Keep Hammer',
                children=[
                    BT.IsItemInInventoryBags(HAMMER),
                    BT.AbandonQuest(dungeon.quest_id),
                    BT.WaitForQuestState(dungeon.quest_id, 'missing', timeout_ms=5000),
                ],
            ),
            "The quest was not abandoned: no hammer in the bags, or the abandon did not go through.",
        )

    def _next_run(_node: BehaviorTree.Node) -> BehaviorTree:
        # The loop skips the town step, so its free-slot check runs here; town checks it again.
        free_slots = int(GLOBAL_CACHE.Inventory.GetFreeSlotCount() or 0)
        if free_slots < CONTEXT.options.min_free_slots:
            return steps.restart_run(f'Only {free_slots} free inventory slots; starting the next run from town.')
        CONTEXT.stats.begin()
        return steps.restart_from(ENTER_CATACOMBS_STEP, 'Back in Sacnoth Valley after the end timer.')

    # Waiting for the end timer skips the walk from Doomlore Shrine; without it, the run loops through town.
    next_run_from_sacnoth = BT.Sequence(
        name='Next Run From Sacnoth Valley',
        children=[
            BT.WaitForMapLoad(map_id=SACNOTH_VALLEY, timeout_ms=THROWN_OUT_TIMEOUT_MS),
            BT.Wait(3000),
            BehaviorTree(BehaviorTree.ActionNode(name='LogLanding', action_fn=_log_landing)),
            steps.fight_along([SWITHIN_NYE], 'To Swithin Nye'),
            BT.Subtree(name='Next Run', subtree_fn=_next_run),
        ],
    )

    return [
        BT.Wait(3000),
        BT.Subtree('Loot End Chest', _loot),
        steps.record_result(dungeon),
        _forget_rolling_boulders(),
        # Otherwise Swithin Nye takes the hammer in Sacnoth Valley, on the way to the next run.
        BT.Subtree('Keep Hammer', _abandon_to_keep),
        steps.best_effort(
            'Wait For End Timer',
            next_run_from_sacnoth,
            'The end timer did not bring the party to Sacnoth Valley; starting the next run from town.',
        ),
    ]


# endregion


def _build_steps(dungeon: Dungeon) -> list[Step]:
    # Where a wipe revives the party on each level, with the step that starts there. A step
    # restarted after a wipe walks from the shrine straight to its own route, through every
    # trap its earlier steps cross on recorded paths (live, run 5).
    shrines: dict[int, list[tuple[Point, str]]] = {
        LEVEL_1: [(L1_ENTRY_SHRINE, 'Level 1 - To Firing Trap')],
        LEVEL_2: [(L2_ENTRY_SHRINE, L2_TO_LOCK_STEP)],
        LEVEL_3: [(L3_ENTRY_SHRINE, L3_TO_LOCK_STEP), (L3_ARENA_SHRINE, 'Level 3 - Kill Ilsundur')],
    }

    def _step(name: str, map_id: int, build: Callable[[], list[BehaviorTree]], at_shrine: bool = False) -> Step:
        # A blessing step starts at the shrine itself: going back from there would skip the blessing.
        go_back = (
            [steps.go_back_if_revived_earlier(name, shrines[map_id])] if map_id in shrines and not at_shrine else []
        )
        return name, lambda: steps.on_map(dungeon, map_id, name, [_ignore_rolling_boulders(), *go_back, *build()])

    def _blessing(name: str, map_id: int, shrine: Point) -> Step:
        return _step(
            name,
            map_id,
            lambda: [
                CoreBT.Party.SetTitle(TitleID.Deldrimor.value),
                steps.visit_beacon(shrine),
            ],
            at_shrine=True,
        )

    return [
        _step(
            'Leave Doomlore Shrine',
            DOOMLORE_SHRINE,
            lambda: [BT.MoveAndExitMap(TOWN_EXIT, target_map_id=DALADA_UPLANDS)],
        ),
        _step(
            'Dalada Uplands - Cross',
            DALADA_UPLANDS,
            lambda: [
                _route(DALADA_PATH, 'Cross Dalada Uplands'),
                BT.MoveAndExitMap(DALADA_EXIT, target_map_id=SACNOTH_VALLEY),
            ],
        ),
        _step(
            'Sacnoth Valley - To Swithin Nye',
            SACNOTH_VALLEY,
            lambda: [
                _route(SACNOTH_PATH, 'Cross Sacnoth Valley'),
                BT.Move(SWITHIN_NYE, avoid_obstacles=False),
            ],
        ),
        _step(
            ENTER_CATACOMBS_STEP,
            SACNOTH_VALLEY,
            lambda: [
                _wait_for_swithin(),
                _handle_quest(),
                BT.MoveAndExitMap(DUNGEON_ENTRANCE, target_map_id=LEVEL_1),
            ],
        ),
        _blessing('Level 1 - Blessing', LEVEL_1, L1_ENTRY_SHRINE),
        _step('Level 1 - To Firing Trap', LEVEL_1, lambda: [_route(L1_TO_FIRING_TRAP, 'To Firing Trap')]),
        _step('Level 1 - Firing Trap', LEVEL_1, lambda: [steps.cross_trap(L1_FIRING_TRAP_CROSSING, 'Firing Trap')]),
        _step('Level 1 - To Key Boss', LEVEL_1, lambda: [_route(L1_TO_KEY_BOSS, 'To Key Boss')]),
        _step(
            'Level 1 - Key Boss',
            LEVEL_1,
            lambda: [
                steps.cross_trap(L1_KEY_BOSS_IN, 'Key Boss Traps'),
                steps.flag_heroes_at(L1_KEY_BOSS_HERO_FLAG, held_in_battle=True),
                steps.best_effort(
                    'Fight At Safe Spot',
                    BT.WaitUntilOutOfCombat(timeout_ms=KEY_BOSS_FIGHT_TIMEOUT_MS),
                    'The fight at the key boss safe spot did not end in time; going on.',
                ),
                steps.unflag_heroes(),
                steps.fight_along([L1_KEY_BOSS_SAFE_SPOT], 'Key Boss Safe Spot'),
                steps.cross_trap(L1_KEY_BOSS_OUT, 'Key Boss Traps'),
            ],
        ),
        _step(L1_TO_LOCK_STEP, LEVEL_1, lambda: [_route(L1_TO_LOCK, 'To Level 1 Lock')]),
        _step(
            'Level 1 - Exit',
            LEVEL_1,
            lambda: _leave_level(
                L1_LOCK, 'Level 1 Lock', L1_BEYOND_LOCK, L1_TO_LOCK_STEP, L1_TO_EXIT, L1_EXIT, LEVEL_2
            ),
        ),
        _blessing('Level 2 - Blessing', LEVEL_2, L2_ENTRY_SHRINE),
        _step(L2_TO_LOCK_STEP, LEVEL_2, lambda: [_route(L2_TO_LOCK, 'To Level 2 Lock')]),
        _step(
            'Level 2 - Exit',
            LEVEL_2,
            lambda: _leave_level(
                L2_LOCK, 'Level 2 Lock', L2_BEYOND_LOCK, L2_TO_LOCK_STEP, L2_TO_EXIT, L2_EXIT, LEVEL_3
            ),
        ),
        _blessing('Level 3 - Blessing', LEVEL_3, L3_ENTRY_SHRINE),
        _step(L3_TO_LOCK_STEP, LEVEL_3, lambda: [_route(L3_TO_LOCK, 'To Level 3 Lock')]),
        _step(
            'Level 3 - Boss Lock',
            LEVEL_3,
            lambda: [
                steps.collect_key(KEYS, KEY_EXPECTED_MS),
                steps.open_lock_at(L3_LOCK, 'Level 3 Lock'),
                BT.Wait(3000),
                steps.pass_gate(L3_BEYOND_LOCK, L3_TO_LOCK_STEP),
            ],
        ),
        _step('Level 3 - Kill Ilsundur', LEVEL_3, _kill_ilsundur),
        _step('Level 3 - Rewards', LEVEL_3, lambda: _collect_rewards(dungeon)),
    ]


DUNGEON = Dungeon(
    key='catacombs_of_kathandrax',
    name='Catacombs of Kathandrax',
    quest_id=QUEST_KATHANDRAXS_CRUSHER,
    route_map_ids=(DOOMLORE_SHRINE, DALADA_UPLANDS, SACNOTH_VALLEY, LEVEL_1, LEVEL_2, LEVEL_3),
    dungeon_map_ids=(LEVEL_1, LEVEL_2, LEVEL_3),
    heroes=HEROES,
    player_templates=PLAYER_TEMPLATES,
    build_steps=_build_steps,
    end_chest_gadget_id=CHEST_ID_CANDIDATES[0],
    quest_item_model_id=HAMMER,
    # Swithin Nye takes the hammer in Sacnoth Valley, on the way to the next run.
    keep_finished_quest=True,
    keep_quest_item_label='Keep the Hammer of Kathandrax (abandons the quest)',
)
