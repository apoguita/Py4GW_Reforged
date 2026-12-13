"""Reusable planner steps for dungeon runs.

Recovery contract, imposed by BottingTree: after a shrine revive, a wipe, or a
failure, the *current named step* is restarted. Two rules follow for dungeons:

- cut named steps at resurrection shrines, so a restarted step is walkable from
  the shrine the party wakes up at;
- wrap each step with `on_map`, which skips a step already passed and sends the
  run back to town when the party was kicked out of the dungeon.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from collections.abc import Sequence

import PySystem

from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.enums_src.GameData_enums import Range
from Py4GWCoreLib.enums_src.Hero_enums import HeroType
from Py4GWCoreLib.enums_src.Model_enums import SpiritModelID
from Py4GWCoreLib.enums_src.Multiboxing_enums import SharedCommandType
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Party import Party
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.system_settings.loot_filters import LootFilters
from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils
from Py4GWCoreLib.Routines import Routines
from Sources.ApoSource.ApoBottingLib import wrappers as BT

from .model import CONTEXT
from .model import Dungeon
from .model import Point
from .model import Step

MODULE_NAME = 'Dungeon Farmer'
TOWN_STEP = 'Prepare In Town'
FATAL_MESSAGE_KEY = 'dungeon_farmer_fatal_message'
EYE_OF_THE_NORTH = 642

BLESSING_DIALOG = 0x84
# Every rank, with the Veteran versions. Dungeons give Dwarven Raider, Asuran lands Asuran Bodyguard.
DWARVEN_RAIDER_EFFECTS = (2445, 2446, 2447, 2448, 2549, 2565, 2566, 2567, 2568)
ASURAN_BODYGUARD_EFFECTS = (2434, 2435, 2436, 2481, 2548, 2552, 2553, 2554, 2555)
BLESSING_EFFECTS = DWARVEN_RAIDER_EFFECTS + ASURAN_BODYGUARD_EFFECTS
CLEAR_RADIUS = 1100.0
NPC_SEARCH_RADIUS = 1320.0
PLATE_RADIUS = 40.0
PLATE_SEARCH_RADIUS = 150.0
PLATE_ORDER_INTERVAL_MS = 750
# Close enough to click; the interact walks the last steps.
BEACON_APPROACH = 300.0
BEACON_TALK_RANGE = 200.0
BATTLE_OVER_AFTER_MS = 1500
KEY_SEARCH_RADIUS = 4000.0
LOCK_SEARCH_RADIUS = 1500.0
# Close enough to tell one gadget from its neighbours.
GADGET_BY_POSITION_RADIUS = 300.0
# `cross_trap` gives each run the time of a straight run at this speed (a little under running speed), plus the slack.
DASH_SPEED = 250.0
DASH_SLACK_MS = 2000
CHEST_SEARCH_RADIUS = 4000.0
CHEST_LOOT_RADIUS = 1000.0
CHEST_SIDE_STEP = 200.0
CHEST_ORDER_INTERVAL_MS = 1500
CHEST_TIMEOUT_MS = 60_000
QUEST_GIVER_TIMEOUT_MS = 30_000
PULL_RADIUS = 900.0
PULL_TIMEOUT_MS = 15_000
FROZEN_SOIL_RADIUS = Range.Spirit.value
CALL_SPIRIT_INTERVAL_MS = 2_000
HERO_CROSSING_TIMEOUT_MS = 15_000
HERO_CROSSED_RADIUS = 200.0
PASSAGE_RADIUS = 300.0
PASSAGE_TIMEOUT_MS = 10_000
MOVE_JITTER = 50.0
DROP_INTERVAL_MS = 1_000
GEARBOX_ATTEMPTS = 3
# The player walks the last steps after a click; whatever moves them before the gadget is used cancels it.
GEARBOX_CLICK_MS = 5_000
EGG_BURN_MS = 2_500
GEAR_EXPECTED_MS = 3_000
BUNDLE_PASSING_MS = 500
WEB_ATTEMPTS = 4
EGG_SEARCH_RADIUS = 2000.0
EGG_HATCH_MS = 2_500
REVIVED_AT_SHRINE_RADIUS = 1500.0
KEG_SEARCH_RADIUS = 2000.0
KEG_REACH = 400.0
KEG_ORDER_INTERVAL_MS = 1_500
KEG_TIMEOUT_MS = 20_000
KEG_FUSE_MS = 7_000
KEG_CARRIER_RADIUS = 3000.0
WALL_STOPPED_MS = 1_500
WALL_STOPPED_RADIUS = 20.0
WALL_PRESS_TIMEOUT_MS = 8_000

# Skills of the Ritualist build, cast ahead of traps and big fights.
SHELTER = 982
DISPLACEMENT = 1249
UNION = 911

# Fire, ice and poison jets all follow the instance clock.
JET_CYCLE_MS = 20_000
JET_SAFE_OFFSET_MS = 1_500
JET_WINDOW_MS = 500

_State = BehaviorTree.NodeState
# One model id, or every model of the same item.
ModelIds = int | Sequence[int]


# region Run control


def log(message: str, warning: bool = False) -> None:
    message_type = PySystem.Console.MessageType.Warning if warning else PySystem.Console.MessageType.Info
    PySystem.Console.Log(MODULE_NAME, message, message_type)


def restart_from(step_name: str, reason: str) -> BehaviorTree:
    """Send the planner back to the named step `step_name`.

    Stays RUNNING on purpose: a FAILURE would make the planner overwrite the
    request with a restart of the current step.
    """

    def _request(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if node.blackboard.get('restart_step_name_request') != step_name:
            log(f"{reason} Restarting from '{step_name}'.", warning=True)
            node.blackboard['restart_step_name_request'] = step_name
        return _State.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name=f'RestartFrom({step_name})', action_fn=_request))


def restart_run(reason: str) -> BehaviorTree:
    return restart_from(TOWN_STEP, reason)


def go_back_if_revived_earlier(step_name: str, steps_from_shrines: Sequence[tuple[Point, str]]) -> BehaviorTree:
    """Restart from the step of the shrine the party stands at, when `step_name` starts further along.

    A wipe revives the party at the nearest shrine, which can be several doors behind the running step.
    `steps_from_shrines` lists the shrines of the level with the step that starts there, in route order.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        for shrine, first_step in steps_from_shrines:
            if first_step == step_name:
                break
            if near(shrine, REVIVED_AT_SHRINE_RADIUS):
                return restart_from(first_step, f"The party was revived before the start of '{step_name}'.")
        return BT.Succeeder('NotRevivedEarlier')

    return BT.Subtree('Check Revival Shrine', _build)


def stop_bot(reason: str) -> BehaviorTree:
    """Ask the widget to stop the bot; the widget owns the BottingTree instance."""

    def _request(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        node.blackboard[FATAL_MESSAGE_KEY] = reason
        return _State.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name='StopBot', action_fn=_request))


def best_effort(name: str, child: BehaviorTree, warning: str) -> BehaviorTree:
    """Run an optional child; log instead of failing the whole step."""

    def _warn() -> BehaviorTree.NodeState:
        log(warning, warning=True)
        return _State.SUCCESS

    return BT.Selector(
        name=name,
        children=[child, BehaviorTree(BehaviorTree.ActionNode(name=f'{name}Skipped', action_fn=_warn))],
    )


def flag_heroes_at(point: Point, held_in_battle: bool = False) -> BehaviorTree:
    """Ask for the heroes at `point`; `hero_flag_service` places and lifts the actual flag.

    With `held_in_battle`, the flag stays during battles, until `unflag_heroes` or the player's death.
    """

    def _request() -> BehaviorTree.NodeState:
        CONTEXT.hero_flag = point
        CONTEXT.hero_flag_held_in_battle = held_in_battle
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='FlagHeroes', action_fn=_request))


def _clear_single_hero_flags() -> None:
    """Lift the flags placed with `BT.FlagHero`; lifting the flag of the whole team leaves them."""
    for position in range(1, int(Party.GetHeroCount() or 0) + 1):
        Party.Heroes.UnflagHero(position)


def unflag_heroes() -> BehaviorTree:
    def _request() -> BehaviorTree.NodeState:
        CONTEXT.hero_flag = None
        CONTEXT.hero_flag_held_in_battle = False
        _clear_single_hero_flags()
        return _State.SUCCESS

    return BT.Sequence(
        name='Unflag Heroes',
        children=[
            BehaviorTree(BehaviorTree.ActionNode(name='ForgetHeroFlag', action_fn=_request)),
            BT.UnflagAllHeroes(),
        ],
    )


def hold_fire() -> BehaviorTree:
    """Keep the player from walking off to fight or to loot, until `BottingTree.EnableCombatTree` and `resume_looting`."""

    def _pause_looting(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        # A request not handled yet says more than the state it is about to change.
        if node.blackboard.get('looting_enabled_request', node.blackboard.get('looting_enabled', True)):
            CONTEXT.looting_paused = True
            node.blackboard['looting_enabled_request'] = False
        return _State.SUCCESS

    return BT.Sequence(
        name='Hold Fire',
        children=[
            BottingTree.DisableCombatTree(),
            BehaviorTree(BehaviorTree.ActionNode(name='PauseLooting', action_fn=_pause_looting)),
        ],
    )


def resume_looting() -> BehaviorTree:
    """Turn looting back on if `hold_fire` turned it off."""

    def _resume(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if CONTEXT.looting_paused:
            CONTEXT.looting_paused = False
            node.blackboard['looting_enabled_request'] = True
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='ResumeLooting', action_fn=_resume))


def _spirit_blocking_revival() -> int:
    """The Frozen Soil that keeps the heroes from reviving the player, once no enemy is left around."""
    spirit = Routines.Agents.GetNearestAliveAgentByModelID(SpiritModelID.FROZEN_SOIL.value, FROZEN_SOIL_RADIUS)
    if not spirit:
        return 0
    enemies = AgentArray.Filter.ByDistance(AgentArray.GetEnemyArray(), Player.GetXY(), PULL_RADIUS)
    return 0 if any(enemy != spirit and Agent.IsAlive(enemy) for enemy in enemies) else spirit


def hero_flag_service() -> BehaviorTree:
    """Keep the heroes where the running step wants them, except during a battle.

    A flagged hero holds its ground while the player fights out of reach, so the
    flag is lifted when a battle starts and put back once it has stayed quiet,
    unless the step asked to hold it in battle.
    When the player dies, the heroes are freed to revive them, and sent to the
    Frozen Soil spirit first if there is one: nobody can be revived near it.
    """
    applied: Point | None = None
    last_fight_ms: int | None = None
    last_call_ms = 0
    was_dead = False

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal applied, last_fight_ms, last_call_ms, was_dead
        if not Map.IsMapReady() or not Map.IsExplorable():
            applied = None
            last_fight_ms = None
            was_dead = False
            return _State.RUNNING
        now = int(Utils.GetBaseTimestamp())
        dead = Agent.IsDead(Player.GetAgentID())
        if dead and not was_dead:
            _clear_single_hero_flags()
        was_dead = dead
        # COMBAT_ACTIVE drops when the player dies, but the battle is not over for the heroes.
        if node.blackboard.get('COMBAT_ACTIVE', False) or dead:
            last_fight_ms = now
        fighting = last_fight_ms is not None and now - last_fight_ms < BATTLE_OVER_AFTER_MS
        lifted = dead or (fighting and not CONTEXT.hero_flag_held_in_battle)
        wanted = None if lifted else CONTEXT.hero_flag
        spirit = _spirit_blocking_revival() if dead else 0
        if spirit:
            wanted = Agent.GetXY(spirit)
            # A single call can be missed, and the heroes then stand idle next to the spirit.
            if now - last_call_ms >= CALL_SPIRIT_INTERVAL_MS:
                Player.CallTarget(spirit)
                last_call_ms = now
        if wanted == applied:
            return _State.RUNNING
        if wanted is None:
            Party.Heroes.UnflagAllHeroes()
        else:
            Party.Heroes.FlagAllHeroes(wanted[0], wanted[1])
        applied = wanted
        return _State.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name='HeroFlagService', action_fn=_tick))


def on_map(dungeon: Dungeon, map_id: int, name: str, children: Sequence[BehaviorTree]) -> BehaviorTree:
    """Run `children` on `map_id`; skip them on a later map, restart the run on an earlier one."""

    def _map_ready() -> BehaviorTree.NodeState:
        ready = Map.IsMapReady() and Party.IsPartyLoaded() and int(Map.GetMapID() or 0) > 0
        return _State.SUCCESS if ready else _State.RUNNING

    def _resolve(_node: BehaviorTree.Node) -> BehaviorTree:
        current_map = int(Map.GetMapID() or 0)
        if current_map == map_id:
            # A step cut short by a wipe can leave flags, and fighting and looting off.
            cleanup = [unflag_heroes(), BottingTree.EnableCombatTree(), resume_looting()]
            return BT.Sequence(name=name, children=[*cleanup, *children])
        route = dungeon.route_map_ids
        if current_map in route and route.index(current_map) > route.index(map_id):
            return BT.Succeeder(f'{name} already passed')
        return restart_run(f"Step '{name}' expected map {map_id} but the party is on map {current_map}.")

    return BT.Sequence(
        name=f'{name} (guarded)',
        children=[
            BehaviorTree(BehaviorTree.WaitUntilNode(name='WaitMapReady', condition_fn=_map_ready)),
            BT.Subtree(name=f'{name} (resolve map)', subtree_fn=_resolve),
        ],
    )


# endregion


# region Town


def _begin_run() -> BehaviorTree:
    def _begin() -> BehaviorTree.NodeState:
        CONTEXT.stats.begin()
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='BeginRun', action_fn=_begin))


def _check_free_slots() -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        free_slots = int(GLOBAL_CACHE.Inventory.GetFreeSlotCount() or 0)
        minimum = CONTEXT.options.min_free_slots
        if free_slots < minimum:
            return stop_bot(f'Only {free_slots} free inventory slots (minimum {minimum}). Empty your bags.')
        return BT.Succeeder('EnoughFreeSlots')

    return BT.Subtree(name='Check Free Slots', subtree_fn=_build)


def _apply_difficulty() -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        hard_mode = CONTEXT.options.hard_mode
        if hard_mode and not Party.IsHardModeUnlocked():
            log('Hard Mode is not unlocked on this character; running in Normal Mode.', warning=True)
            hard_mode = False
        return BT.SetHardMode(hard_mode)

    return BT.Subtree(name='Apply Difficulty', subtree_fn=_build)


def _missing_heroes(dungeon: Dungeon) -> list[int]:
    return [hero.hero_id for hero in dungeon.heroes if not Party.GetHeroIndex(hero.hero_id)]


def _form_team(dungeon: Dungeon) -> BehaviorTree:
    def _team_complete() -> BehaviorTree.NodeState:
        return _State.RUNNING if _missing_heroes(dungeon) else _State.SUCCESS

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        expected = {hero.hero_id for hero in dungeon.heroes}
        present = {int(hero.hero_id) for hero in Party.GetHeroes() or []}
        if present == expected:
            return BT.Succeeder('TeamAlreadyFormed')
        return BT.Sequence(
            name='Form Team',
            children=[
                BT.CreateParty(hero_ids=[hero.hero_id for hero in dungeon.heroes]),
                best_effort(
                    'WaitForTeam',
                    BehaviorTree(
                        BehaviorTree.WaitUntilNode(
                            name='WaitForTeam',
                            condition_fn=_team_complete,
                            throttle_interval_ms=250,
                            timeout_ms=8000,
                        )
                    ),
                    'Some heroes did not join (not unlocked?); continuing with a smaller team.',
                ),
            ],
        )

    return BT.Subtree(name='Form Team', subtree_fn=_build)


def _load_builds(dungeon: Dungeon) -> BehaviorTree:
    def _set_behaviors() -> BehaviorTree.NodeState:
        behaviors = {hero.hero_id: hero.behavior for hero in dungeon.heroes}
        for member in Party.GetHeroes() or []:
            behavior = behaviors.get(int(member.hero_id))
            if behavior is not None and member.agent_id:
                Party.Heroes.SetHeroBehavior(member.agent_id, behavior)
        return _State.SUCCESS

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        children: list[BehaviorTree] = []
        profession = Agent.GetProfessionNames(Player.GetAgentID())[0]
        template = dungeon.player_templates.get(profession, '')
        if template:
            children.append(BT.LoadSkillbar(template))
        else:
            log(f"No player build for profession '{profession}'; keeping the current skillbar.", warning=True)
        for hero in dungeon.heroes:
            # Positions come from the live party: a hero that failed to join shifts the rest.
            position = int(Party.GetHeroIndex(hero.hero_id))
            if position:
                children.append(BT.LoadHeroSkillbar(position, hero.template))
        children.append(
            BehaviorTree(
                BehaviorTree.ActionNode(name='SetHeroBehaviors', action_fn=_set_behaviors, aftercast_ms=250),
            )
        )
        return BT.Sequence(name='Load Builds', children=children)

    return BT.Subtree(name='Load Builds', subtree_fn=_build)


def _setup_team(dungeon: Dungeon) -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        if not CONTEXT.options.manage_team:
            return BT.Succeeder('KeepCurrentTeam')
        return BT.Sequence(name='Setup Team', children=[_form_team(dungeon), _load_builds(dungeon)])

    return BT.Subtree(name='Setup Team', subtree_fn=_build)


def _reload_town(dungeon: Dungeon) -> BehaviorTree:
    """A quest handed in at the town is only offered again after the town has been reloaded."""
    return BT.Sequence(
        name='Reload Town',
        children=[BT.Travel(target_map_id=EYE_OF_THE_NORTH), BT.Travel(target_map_id=dungeon.town_map_id)],
    )


def _quest_is_done(dungeon: Dungeon) -> BehaviorTree:
    """Whether the quest reward is due; a quest asking for an item never shows as complete in the log."""
    done = [BT.IsQuestState(dungeon.quest_id, 'complete')]
    if dungeon.quest_item_model_id:
        done.append(
            BT.Sequence(
                name='Holds Quest Item',
                children=[
                    BT.IsQuestState(dungeon.quest_id, 'active'),
                    BT.IsItemInInventoryBags(dungeon.quest_item_model_id),
                ],
            )
        )
    return BT.Selector(name='Quest Is Done', children=done)


def _close_finished_quest(dungeon: Dungeon) -> BehaviorTree:
    """A completed quest no longer opens the dungeon, so it has to be taken again."""
    claim: list[BehaviorTree] = []
    if dungeon.claim_reward_in_town is not None:
        claim.append(
            BT.Sequence(
                name='Claim Quest Reward',
                children=[
                    _quest_is_done(dungeon),
                    dungeon.claim_reward_in_town(),
                    BT.WaitForQuestState(dungeon.quest_id, 'missing', timeout_ms=5000),
                    _reload_town(dungeon),
                ],
            )
        )
    if dungeon.keep_finished_quest:
        return BT.Succeeder('KeepFinishedQuest')
    return BT.Selector(
        name='Close Finished Quest',
        children=[
            *claim,
            BT.Sequence(
                name='Abandon Finished Quest',
                children=[
                    BT.IsQuestState(dungeon.quest_id, 'complete'),
                    BT.AbandonQuest(dungeon.quest_id),
                    BT.Wait(1000),
                ],
            ),
            BT.Succeeder('NoFinishedQuest'),
        ],
    )


def _prepare_in_town(dungeon: Dungeon) -> BehaviorTree:
    return BT.Sequence(
        name=TOWN_STEP,
        children=[
            BT.Travel(target_map_id=dungeon.town_map_id),
            unflag_heroes(),
            _close_finished_quest(dungeon),
            _check_free_slots(),
            _setup_team(dungeon),
            _apply_difficulty(),
            # Last, so retrying this step never counts as a failed run.
            _begin_run(),
        ],
    )


def build_run_steps(dungeon: Dungeon) -> list[Step]:
    """Complete named-step list of one run: the shared town step, then the dungeon's own steps."""
    return [(TOWN_STEP, lambda: _prepare_in_town(dungeon)), *dungeon.build_steps(dungeon)]


# endregion


# region Dungeon building blocks


def near(point: Point, radius: float) -> bool:
    return Utils.Distance(Player.GetXY(), point) <= radius


def fight_along(
    points: Sequence[Point], name: str, flag_heroes: bool = False, avoid_obstacles: bool = False
) -> BehaviorTree:
    """Walk `points` in order, clearing enemies around each one.

    Obstacle avoidance is off by default: it treats plates, open gates and
    shrines as walls and circles them until the move times out.

    With `flag_heroes`, the heroes are sent ahead to each point in turn. They stay
    flagged at the last one until `unflag_heroes`.
    """

    def _walk(stops: Sequence[Point]) -> BehaviorTree:
        return BT.VanquishNode(list(stops), name=name, clear_area_radius=CLEAR_RADIUS, avoid_obstacles=avoid_obstacles)

    if not flag_heroes:
        return _walk(points)
    return BT.Sequence(
        name=f'{name} (flagged)',
        children=[child for point in points for child in (flag_heroes_at(point), _walk([point]))],
    )


def _dash_to(landing: Point) -> BehaviorTree:
    """Run straight to `landing`, failing after the time a straight run should take.

    Fighting is off during the run: a run left going towards a spot it never reached
    kept the party from fighting back until it died (live, Kathandrax Level 1).
    """
    deadline_ms: int | None = None

    def _run() -> BehaviorTree.NodeState:
        nonlocal deadline_ms
        now = int(Utils.GetBaseTimestamp())
        if near(landing, 150.0):
            deadline_ms = None
            return _State.SUCCESS
        if deadline_ms is None:
            deadline_ms = now + int(Utils.Distance(Player.GetXY(), landing) / DASH_SPEED * 1000) + DASH_SLACK_MS
        elif now >= deadline_ms:
            deadline_ms = None
            return _State.FAILURE
        Player.Move(landing[0], landing[1])
        return _State.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name='DashTo', condition_fn=_run, throttle_interval_ms=300))


def cross_trap(path: Sequence[Point], label: str = 'Trap') -> BehaviorTree:
    """Run through a trap along `path`, recorded live, without stopping to fight, then fight again.

    The points must be walked ones (recorded positions), close enough to see each other:
    points worked out on a line between route points ended in walls and on cliffs.
    """
    return BT.Sequence(
        name=f'Cross {label}',
        children=[
            hold_fire(),
            flag_heroes_at(path[-1]),
            best_effort(
                f'Run Through {label}',
                BT.Sequence(name=f'Run Through {label}', children=[_dash_to(point) for point in path]),
                f'The run through {label} stopped short; fighting from here.',
            ),
            unflag_heroes(),
            BottingTree.EnableCombatTree(),
            resume_looting(),
        ],
    )


def fight_straight(points: Sequence[Point], name: str) -> BehaviorTree:
    """Walk straight from point to point, clearing enemies around each one.

    For places where pathfinding picks a wrong way, such as bridges. The points
    must be close together and see each other.
    """
    children: list[BehaviorTree] = []
    for point in points:
        # The second walk returns to the point when the fight moved the player away.
        children += [
            BT.MoveDirect(point, strict_path=True),
            BT.ClearEnemiesInArea(point, radius=CLEAR_RADIUS),
            BT.MoveDirect(point, strict_path=True),
        ]
    return BT.Sequence(name=name, children=children)


def visit_beacon(shrine: Point, escort_model_id: int = 0) -> BehaviorTree:
    """Talk to the blessing NPC at `shrine`, a Beacon of Droknar in dungeons.

    Dungeon routes only visit the first beacon of each level and walk past the
    others, giving up the bonus these hand out every 25 kills.
    `escort_model_id` is the quest NPC following the party, never to be mistaken
    for the beacon.
    """

    def _is_beacon(agent_id: int) -> bool:
        return int(Agent.GetModelID(agent_id) or 0) != escort_model_id

    def _target_beacon() -> BehaviorTree.NodeState:
        npcs = AgentArray.Filter.ByDistance(AgentArray.GetNPCMinipetArray(), shrine, NPC_SEARCH_RADIUS)
        beacon = next((npc for npc in AgentArray.Sort.ByDistance(npcs, shrine) if _is_beacon(npc)), 0)
        if not beacon:
            return _State.FAILURE
        Player.ChangeTarget(beacon)
        return _State.SUCCESS

    def _arrived() -> BehaviorTree.NodeState:
        beacon = Player.GetTargetID()
        close = bool(beacon) and near(Agent.GetXY(beacon), BEACON_TALK_RANGE)
        return _State.SUCCESS if close and not Agent.IsMoving(Player.GetAgentID()) else _State.RUNNING

    def _blessed() -> BehaviorTree.NodeState:
        player_id = Player.GetAgentID()
        active = any(GLOBAL_CACHE.Effects.HasEffect(player_id, effect) for effect in BLESSING_EFFECTS)
        return _State.SUCCESS if active else _State.RUNNING

    def _attempt(index: int) -> BehaviorTree:
        return BT.Sequence(
            name=f'Visit Beacon (attempt {index})',
            children=[
                BT.Move(shrine, tolerance=BEACON_APPROACH, avoid_obstacles=False),
                BehaviorTree(BehaviorTree.ActionNode(name='TargetBeacon', action_fn=_target_beacon, aftercast_ms=250)),
                BT.InteractTarget(),
                BT.Wait(500),
                BehaviorTree(BehaviorTree.WaitUntilNode(name='ReachBeacon', condition_fn=_arrived, timeout_ms=5000)),
                # The blessing check below passes at once on later visits, so the bonus needs its own time.
                BT.Wait(1000),
                BT.SendDialog(BLESSING_DIALOG),
                BT.Wait(1000),
                BehaviorTree(BehaviorTree.WaitUntilNode(name='WaitBlessing', condition_fn=_blessed, timeout_ms=3000)),
            ],
        )

    return best_effort(
        'Visit Beacon',
        BT.Selector(name='Beacon Attempts', children=[_attempt(index) for index in range(1, 4)]),
        'No blessing from the beacon; continuing without it.',
    )


def accept_quest(dungeon: Dungeon, npc: Point, dialog_id: int, talk_dialog_id: int = 0) -> BehaviorTree:
    """Make sure the dungeon quest is active, stopping the bot after three refusals.

    `talk_dialog_id` is for a quest giver who must be asked about the quest first.
    """

    def _attempt(index: int) -> BehaviorTree:
        reload = index > 1 and dungeon.claim_reward_in_town is not None
        accept = [BT.Wait(1000), BT.SendDialog(dialog_id)] if talk_dialog_id else []
        return BT.Sequence(
            name=f'Accept Quest (attempt {index})',
            children=[
                *([_reload_town(dungeon), _apply_difficulty()] if reload else []),
                BT.MoveAndDialog(npc, talk_dialog_id or dialog_id, target_distance=NPC_SEARCH_RADIUS),
                *accept,
                BT.WaitForQuestState(dungeon.quest_id, 'active', timeout_ms=5000),
            ],
        )

    return BT.Selector(
        name='Accept Quest',
        children=[
            BT.IsQuestState(dungeon.quest_id, 'active'),
            *[_attempt(index) for index in range(1, 4)],
            stop_bot(f'The quest of {dungeon.name} could not be accepted. Is it available on this character?'),
        ],
    )


def use_summoning_stone() -> BehaviorTree:
    """Fire-and-forget request to the Messaging widget; having no stone must not block the run."""

    def _dispatch() -> BehaviorTree.NodeState:
        email = str(Player.GetAccountEmail() or '').strip()
        if CONTEXT.options.use_summoning_stones and email:
            GLOBAL_CACHE.ShMem.SendMessage(
                email, email, SharedCommandType.UseSummoningStone, (0.0, 0.0, 0.0, 0.0), ('', '', '', '')
            )
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='UseSummoningStone', action_fn=_dispatch))


def cast_hero_skills(hero_id: int, skill_ids: Sequence[int], interval_ms: int) -> BehaviorTree:
    """Have one hero cast skills ahead of a trap, skipping any that is not on its bar.

    Skills the party cannot cast cost no time: without the hero, nothing waits.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        position = int(Party.GetHeroIndex(hero_id))
        skillbar = GLOBAL_CACHE.SkillBar.GetHeroSkillbar(position) if position else []
        slots = {int(skill.id.id): slot for slot, skill in enumerate(skillbar or [], start=1)}
        castable = [skill_id for skill_id in skill_ids if skill_id in slots]
        if not castable:
            return BT.Succeeder('NoHeroSkills')

        def _cast(slot: int) -> BehaviorTree.NodeState:
            GLOBAL_CACHE.SkillBar.HeroUseSkill(Player.GetAgentID(), slot, position)
            return _State.SUCCESS

        return BehaviorTree(
            BehaviorTree.SequenceNode(
                name='CastHeroSkills',
                children=[
                    BehaviorTree.ActionNode(
                        name=f'HeroCast({skill_id})',
                        action_fn=lambda slot=slots[skill_id]: _cast(slot),
                        aftercast_ms=interval_ms,
                    )
                    for skill_id in castable
                ],
            )
        )

    return BT.Subtree('Cast Hero Skills', _build)


def protective_spirits(interval_ms: int) -> BehaviorTree:
    return cast_hero_skills(HeroType.Xandra.value, (SHELTER, DISPLACEMENT, UNION), interval_ms)


def jets_are_safe(instance_uptime_ms: int) -> bool:
    """Each 20 s cycle of the instance clock is safe to enter 1.5 s in."""
    return (instance_uptime_ms - JET_SAFE_OFFSET_MS) % JET_CYCLE_MS < JET_WINDOW_MS


def wait_for_jets() -> BehaviorTree:
    def _safe() -> BehaviorTree.NodeState:
        return _State.SUCCESS if jets_are_safe(int(Map.GetInstanceUptime())) else _State.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name='WaitForJets', condition_fn=_safe, throttle_interval_ms=50))


def cross_jets(landing: Point) -> BehaviorTree:
    """Dash through the jets with the heroes, without stopping to fight, then clear the far side."""
    return BT.Sequence(
        name='Cross Jets',
        children=[
            wait_for_jets(),
            flag_heroes_at(landing),
            BT.Move(landing, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
            unflag_heroes(),
            fight_along([landing], 'Clear After Jets'),
        ],
    )


def cross_one_by_one(start: Point, landing: Point) -> BehaviorTree:
    """Cross the path of a rolling snowball: the player first, then one hero at a time.

    A snowball can kill everyone it hits, so the party must never stand in its way together.
    The player does not fight or loot meanwhile, as either can lead back into its path. Looting
    stays off afterwards: call `resume_looting` once the party is out of reach of the path.
    """

    def _has_crossed(position: int) -> BehaviorTree.NodeState:
        hero = int(Party.Heroes.GetHeroAgentIDByPartyPosition(position) or 0)
        crossed = not hero or Agent.IsDead(hero) or Utils.Distance(Agent.GetXY(hero), landing) <= HERO_CROSSED_RADIUS
        return _State.SUCCESS if crossed else _State.RUNNING

    def _bring_hero(position: int) -> BehaviorTree:
        return best_effort(
            'Bring Hero',
            BT.Sequence(
                name=f'Hero {position} Crosses',
                children=[
                    BT.FlagHero(position, landing[0], landing[1]),
                    BehaviorTree(
                        BehaviorTree.WaitUntilNode(
                            name='WaitForHero',
                            condition_fn=lambda: _has_crossed(position),
                            throttle_interval_ms=100,
                            timeout_ms=HERO_CROSSING_TIMEOUT_MS,
                        )
                    ),
                ],
            ),
            f'Hero {position} did not cross in time; calling the next one.',
        )

    def _cross(_node: BehaviorTree.Node) -> BehaviorTree:
        positions = range(1, int(Party.GetHeroCount() or 0) + 1)
        return BT.Sequence(
            name='Cross One By One',
            children=[
                hold_fire(),
                unflag_heroes(),
                # Flags of their own, so that each hero can be called separately.
                *[BT.FlagHero(position, start[0], start[1]) for position in positions],
                BT.Wait(2000),
                BT.Move(landing, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
                *[_bring_hero(position) for position in positions],
                unflag_heroes(),
                BottingTree.EnableCombatTree(),
            ],
        )

    return BT.Subtree('Cross One By One (current heroes)', _cross)


def _as_model_ids(model_id: ModelIds) -> tuple[int, ...]:
    return (model_id,) if isinstance(model_id, int) else tuple(model_id)


def collect_key(model_id: ModelIds, wait_ms: int, label: str = 'Key') -> BehaviorTree:
    """Pick up a dungeon key lying around, giving a fresh drop `wait_ms` to appear.

    Never fails: the key may already have been looted, and keys do not show in
    the bags. A key that was really missed shows at the lock.
    `model_id` can list several models of the same item, such as a lit and an unlit torch.
    """
    model_ids = _as_model_ids(model_id)

    def _on_ground() -> bool:
        items = AgentArray.Filter.ByDistance(AgentArray.GetItemArray(), Player.GetXY(), KEY_SEARCH_RADIUS)
        return any(
            int(GLOBAL_CACHE.Item.GetModelID(int(Agent.GetItemAgentItemID(agent_id) or 0)) or 0) in model_ids
            for agent_id in items
        )

    def _found() -> BehaviorTree.NodeState:
        return _State.SUCCESS if _on_ground() else _State.RUNNING

    return BT.Selector(
        name='Collect Key',
        children=[
            BT.Sequence(
                name='Pick Up Key',
                children=[
                    BehaviorTree(
                        BehaviorTree.WaitUntilNode(
                            name='WaitForKey', condition_fn=_found, throttle_interval_ms=100, timeout_ms=wait_ms
                        )
                    ),
                    BT.PickupGroundItemByModelID(model_ids, max_distance=KEY_SEARCH_RADIUS),
                    BehaviorTree(
                        BehaviorTree.ActionNode(
                            name='LogKey', action_fn=lambda: (log(f'{label} picked up.'), _State.SUCCESS)[1]
                        )
                    ),
                ],
            ),
            BT.Succeeder('NoKeyHere'),
        ],
    )


def _hands_full() -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ConditionNode(name='HandsFull', condition_fn=lambda: Agent.IsHoldingItem(Player.GetAgentID()))
    )


def never_loot(model_id: ModelIds) -> BehaviorTree:
    """Make looting ignore an item carried in hand; `collect_bundle` still picks it up.

    With two of them around, taking one drops the other, and looting swaps them forever.
    The change lasts for the session and leaves the user's saved loot filters alone.
    """

    def _ignore() -> BehaviorTree.NodeState:
        for single_model_id in _as_model_ids(model_id):
            LootFilters().blacklist_model(single_model_id)
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='NeverLoot', action_fn=_ignore))


def collect_bundle(model_id: ModelIds, wait_ms: int, label: str) -> BehaviorTree:
    """Pick up an item carried in hand, such as a gear, unless the player already holds one."""
    return BT.Selector(
        name=f'Collect {label}',
        children=[
            _hands_full(),
            collect_key(model_id, wait_ms, label),
        ],
    )


def _drop_in_battle(child: BehaviorTree, model_id: ModelIds, label: str) -> BehaviorTree:
    """Run `child`, dropping the item in hand when a battle starts and taking it back once it is over.

    An item in hand replaces the weapon. `child` is told to stand still, rather than not run
    at all, while the item is fetched: its own timeouts then leave that time out.
    """
    drop = BT.DropBundle()
    pick_up = collect_key(model_id, BUNDLE_PASSING_MS, label)
    carried = False
    last_fight_ms: int | None = None
    last_drop_ms: int | None = None
    dropping = False

    def _run(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal carried, last_fight_ms, last_drop_ms, dropping
        now = int(Utils.GetBaseTimestamp())
        holding = Agent.IsHoldingItem(Player.GetAgentID())
        fetching = False
        if _dead_or_fighting(node):
            last_fight_ms = now
            pick_up.reset()
            if holding:
                carried = True
                if last_drop_ms is None or now - last_drop_ms >= DROP_INTERVAL_MS:
                    last_drop_ms = now
                    dropping = True
        elif holding:
            carried = True
        elif carried:
            fetching = True
            if last_fight_ms is None or now - last_fight_ms >= BATTLE_OVER_AFTER_MS:
                pick_up.blackboard = node.blackboard
                # Given up after one try: the caller decides what a lost item means.
                carried = pick_up.tick() == _State.RUNNING
        if dropping:
            # Nothing else runs meanwhile: a `child` ending here would leave the drop key down.
            dropping = drop.tick() == _State.RUNNING
            return _State.RUNNING

        paused = node.blackboard.get('PAUSE_MOVEMENT', False)
        if fetching:
            node.blackboard['PAUSE_MOVEMENT'] = True
        child.blackboard = node.blackboard
        result = child.tick()
        node.blackboard['PAUSE_MOVEMENT'] = paused
        return result

    return BehaviorTree(BehaviorTree.ActionNode(name='DropInBattle', action_fn=_run))


def carry_along(points: Sequence[Point], name: str, model_id: ModelIds, label: str) -> BehaviorTree:
    """`fight_along` with an item in hand, put down during battles and taken along again afterwards."""
    return BT.Sequence(
        name=name,
        children=[
            child
            for point in points
            for child in (
                _drop_in_battle(fight_along([point], name), model_id, label),
                collect_bundle(model_id, BUNDLE_PASSING_MS, label),
            )
        ],
    )


def burn_web(stand: Point, beyond: Point, staff_model_id: int) -> BehaviorTree:
    """Burn the spider web between `stand` and `beyond` by walking into it with a flame staff.

    The walk is tried even without a staff: after a wipe the web can already be burnt.
    """

    def _attempt() -> BehaviorTree:
        return BT.Sequence(
            name='Try Web',
            children=[
                collect_bundle(staff_model_id, BUNDLE_PASSING_MS, 'Flame Staff'),
                carry_along([stand], 'To Web', staff_model_id, 'Flame Staff'),
                walk_through(beyond),
                carry_along([beyond], 'Clear After Web', staff_model_id, 'Flame Staff'),
            ],
        )

    return BT.Selector(
        name='Burn Web',
        children=[
            *[_attempt() for _ in range(WEB_ATTEMPTS)],
            restart_run(f'The spider web before {beyond} does not burn. Is the flame staff lost?'),
        ],
    )


def burn_eggs(stand: Point, gadget_ids: Sequence[int], staff_model_id: int) -> BehaviorTree:
    """Burn the spider eggs around `stand` one by one with a flame staff, killing what hatches in between.

    Eggs already gone are skipped. Without a staff the run starts over: the dungeon cannot be finished.
    """

    def _burn(gadget_id: int) -> BehaviorTree:
        def _build(_node: BehaviorTree.Node) -> BehaviorTree:
            if not Routines.Agents.GetNearestGadgetByID(gadget_id, EGG_SEARCH_RADIUS):
                return BT.Succeeder('NoEggHere')
            return BT.Selector(
                name='Burn Egg',
                children=[
                    BT.Sequence(
                        name='Burn Egg With Staff',
                        children=[
                            collect_bundle(staff_model_id, BUNDLE_PASSING_MS, 'Flame Staff'),
                            _hands_full(),
                            best_effort(
                                'Use Staff On Egg',
                                BT.MoveAndInteractWithGadget(
                                    gadget_id=gadget_id,
                                    search_distance=EGG_SEARCH_RADIUS,
                                    interaction_count=1,
                                    interaction_interval_ms=EGG_BURN_MS,
                                    timeout_ms=15_000,
                                ),
                                f'Spider egg {gadget_id} could not be used.',
                            ),
                            BT.Wait(EGG_HATCH_MS),
                            carry_along([stand], 'Kill Hatched Spiders', staff_model_id, 'Flame Staff'),
                        ],
                    ),
                    restart_run('The flame staff is lost and spider eggs are left.'),
                ],
            )

        return BT.Subtree(f'Spider Egg {gadget_id}', _build)

    return BT.Sequence(
        name='Burn Eggs',
        children=[
            BT.Move(stand, pause_on_combat=False, avoid_obstacles=False),
            *[_burn(gadget_id) for gadget_id in gadget_ids],
        ],
    )


def open_gearbox(
    position: Point, gadget_id: int, gear_model_id: int, beyond: Point, way_round: Sequence[Point] = ()
) -> BehaviorTree:
    """Put the carried gear into the gearbox near `position` and walk through the door it opens.

    `way_round` leads around a gearbox standing between the player and the door.
    The walk is tried even without a gear: after a wipe the door can already be open.
    """

    def _attempt() -> BehaviorTree:
        return BT.Sequence(
            name='Try Gearbox',
            children=[
                collect_bundle(gear_model_id, GEAR_EXPECTED_MS, 'Gear'),
                BT.Move(position, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
                best_effort(
                    'Use Gearbox',
                    BT.MoveAndInteractWithGadget(
                        gadget_id=gadget_id,
                        search_distance=LOCK_SEARCH_RADIUS,
                        interaction_count=1,
                        interaction_interval_ms=GEARBOX_CLICK_MS,
                        timeout_ms=15_000,
                    ),
                    'The gearbox could not be used; trying the door anyway.',
                ),
                *[
                    best_effort(
                        'Walk Round Gearbox',
                        BT.Move(point, pause_on_combat=False, avoid_obstacles=False),
                        f'Could not reach {point} on the way round the gearbox.',
                    )
                    for point in way_round
                ],
                walk_through(beyond),
            ],
        )

    return BT.Selector(
        name='Open Gearbox',
        children=[
            *[_attempt() for _ in range(GEARBOX_ATTEMPTS)],
            restart_run(f'The gearbox door before {beyond} stays closed.'),
        ],
    )


def gadget_at(position: Point) -> int:
    """Agent id of the gadget standing at `position`, for gadgets whose id is not known yet."""
    gadgets = AgentArray.Filter.ByDistance(AgentArray.GetGadgetArray(), position, GADGET_BY_POSITION_RADIUS)
    return Utils.GetFirstFromArray(AgentArray.Sort.ByDistance(gadgets, position))


def log_gadget_id(position: Point, label: str) -> BehaviorTree:
    """Write the gadget id found at `position` to the console, so it can go into `GadgetModelID`."""

    def _log() -> BehaviorTree.NodeState:
        gadget = gadget_at(position)
        if gadget:
            log(f'{label}: gadget id {Agent.GetGadgetID(gadget)} at {Agent.GetXY(gadget)}.')
        else:
            log(f'{label}: no gadget within {GADGET_BY_POSITION_RADIUS:.0f} of {position}.', warning=True)
        return _State.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name=f'Log {label} Id', action_fn=_log))


def use_gadget_at(position: Point, clicks: int = 2, interval_ms: int = 1000) -> BehaviorTree:
    """Walk to the gadget at `position` and click it; the waits keep the next move from cancelling a click."""
    return BT.MoveAndInteractWithGadget(
        pos=position,
        search_distance=GADGET_BY_POSITION_RADIUS,
        interaction_count=clicks,
        interaction_interval_ms=interval_ms,
        timeout_ms=20_000,
        pause_on_combat=False,
    )


def open_lock_at(position: Point, label: str) -> BehaviorTree:
    """`open_lock` by position, logging the gadget id, for locks whose id is not known yet."""
    return BT.Sequence(
        name=f'Open {label}',
        children=[
            BT.Move(position, pause_on_combat=False, avoid_obstacles=False),
            log_gadget_id(position, label),
            best_effort(
                'Use Lock', use_gadget_at(position, clicks=3), f'{label} could not be used; trying the way anyway.'
            ),
        ],
    )


def open_lock(position: Point, gadget_id: int) -> BehaviorTree:
    """Use the key on the lock near `position`."""
    return BT.Sequence(
        name='Open Lock',
        children=[
            BT.Move(position, pause_on_combat=False, avoid_obstacles=False),
            best_effort(
                'Use Lock',
                BT.MoveAndInteractWithGadget(
                    gadget_id=gadget_id,
                    search_distance=LOCK_SEARCH_RADIUS,
                    interaction_count=2,
                    interaction_interval_ms=1000,
                    timeout_ms=30_000,
                ),
                'The lock could not be used; trying the gate anyway.',
            ),
        ],
    )


def pass_gate(beyond: Point, key_step: str) -> BehaviorTree:
    """Walk through an unlocked gate; a gate still closed means the key of `key_step` was missed."""
    return BT.Selector(
        name='Pass Gate',
        children=[
            fight_along([beyond], 'Through Gate'),
            restart_from(key_step, f'The gate before {beyond} is still closed.'),
        ],
    )


def _dead_or_fighting(node: BehaviorTree.Node) -> bool:
    return bool(node.blackboard.get('COMBAT_ACTIVE', False)) or Agent.IsDead(Player.GetAgentID())


def walk_through(beyond: Point) -> BehaviorTree:
    """Walk straight to `beyond`, failing when a closed door or a raised bridge is in the way.

    Time spent dead or fighting does not count: it says nothing about the passage.
    Each order aims at a slightly different point: one repeated unchanged left the player
    standing before a spider web that was already burnt.
    """
    started_ms: int | None = None

    def _go(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal started_ms
        now = int(Utils.GetBaseTimestamp())
        if _dead_or_fighting(node):
            started_ms = None
            return _State.RUNNING
        if near(beyond, PASSAGE_RADIUS):
            started_ms = None
            return _State.SUCCESS
        if started_ms is None:
            started_ms = now
        elif now - started_ms >= PASSAGE_TIMEOUT_MS:
            started_ms = None
            return _State.FAILURE
        Player.Move(
            beyond[0] + random.uniform(-MOVE_JITTER, MOVE_JITTER), beyond[1] + random.uniform(-MOVE_JITTER, MOVE_JITTER)
        )
        return _State.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name='WalkThrough', condition_fn=_go, throttle_interval_ms=500))


def _take_keg(stand: Point, find_keg: Callable[[], int]) -> BehaviorTree:
    """Go to `stand` and click what `find_keg` returns, a keg or whoever hands them out, until a keg is in hand."""
    started_ms: int | None = None
    last_order_ms = 0
    orders = 0

    def _take(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal started_ms, last_order_ms, orders
        now = int(Utils.GetBaseTimestamp())
        if _dead_or_fighting(node):
            started_ms = None
            return _State.RUNNING
        keg = find_keg()
        in_reach = near(stand, KEG_REACH) or (bool(keg) and near(Agent.GetXY(keg), KEG_REACH))
        # A carried keg replaces the weapon.
        if orders and in_reach and Agent.IsHoldingItem(Player.GetAgentID()):
            started_ms = None
            orders = 0
            return _State.SUCCESS
        if started_ms is None:
            started_ms = now
        elif now - started_ms >= KEG_TIMEOUT_MS:
            started_ms = None
            orders = 0
            return _State.FAILURE
        if keg and (not orders or now - last_order_ms >= KEG_ORDER_INTERVAL_MS):
            Player.Interact(keg, False)
            last_order_ms = now
            orders += 1
        return _State.RUNNING

    return BT.Sequence(
        name='Take Keg',
        children=[
            BT.Move(stand, pause_on_combat=False, avoid_obstacles=False),
            BehaviorTree(BehaviorTree.WaitUntilNode(name='PickUpKeg', condition_fn=_take, throttle_interval_ms=250)),
            BT.Wait(1000),
        ],
    )


def blast_door(stand: Point, gadget_id: int, route: Sequence[Point], door: Point) -> BehaviorTree:
    """Carry a powder keg from `stand` along `route`, drop it at `door` and wait for the explosion.

    Whether the door opened only shows by walking through it: see `walk_through`.
    """
    return BT.Sequence(
        name='Blast Door',
        children=[
            _take_keg(stand, lambda: Routines.Agents.GetNearestGadgetByID(gadget_id, KEG_SEARCH_RADIUS)),
            fight_along(route, 'Carry Keg'),
            BT.Move(door, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
            BT.DropBundle(),
            BT.Wait(KEG_FUSE_MS),
        ],
    )


def _press_against_wall(beyond: Point) -> BehaviorTree:
    """Walk towards `beyond` until the closed wall stops the player.

    A keg dropped even 150 units short leaves the wall standing.
    """
    stopped_at: Point | None = None
    stopped_ms = 0

    def _press(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal stopped_at, stopped_ms
        now = int(Utils.GetBaseTimestamp())
        if _dead_or_fighting(node) or stopped_at is None or not near(stopped_at, WALL_STOPPED_RADIUS):
            stopped_at = Player.GetXY()
            stopped_ms = now
        elif now - stopped_ms >= WALL_STOPPED_MS:
            stopped_at = None
            return _State.SUCCESS
        if near(beyond, PASSAGE_RADIUS):
            stopped_at = None
            return _State.SUCCESS
        Player.Move(beyond[0], beyond[1])
        return _State.RUNNING

    return best_effort(
        'Press Against Wall',
        BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name='PressAgainstWall',
                condition_fn=_press,
                throttle_interval_ms=250,
                timeout_ms=WALL_PRESS_TIMEOUT_MS,
            )
        ),
        'The wall was not reached; dropping the keg here.',
    )


def _blast_and_pass(get_keg: Sequence[BehaviorTree], wall: Point, beyond: Point, retreat: Point) -> BehaviorTree:
    """Drop the keg brought by `get_keg` against `wall`, step back to `retreat`, then walk to `beyond`.

    The walk is tried even without a keg: after a wipe the wall can already be open.
    """
    blast = BT.Sequence(
        name='Place Keg',
        children=[
            *get_keg,
            BT.Move(wall, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
            _press_against_wall(beyond),
            BT.DropBundle(),
            # A player left pressed against the wall can stay stuck there once it is open.
            BT.Move(retreat, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
            BT.Wait(KEG_FUSE_MS),
        ],
    )
    return BT.Sequence(
        name='Blast Wall',
        children=[
            best_effort('Wall Keg', blast, 'No keg was placed; trying the wall anyway.'),
            walk_through(beyond),
        ],
    )


def blast_wall(stand: Point, carrier_model_id: int, wall: Point, beyond: Point) -> BehaviorTree:
    """Blow up `wall` with a keg from an NPC who hands them out near `stand`, then walk to `beyond`."""
    take = _take_keg(stand, lambda: Routines.Agents.GetNearestAliveAgentByModelID(carrier_model_id, KEG_CARRIER_RADIUS))
    return _blast_and_pass([take], wall, beyond, retreat=stand)


def blast_far_wall(
    stand: Point, gadget_id: int, route: Sequence[Point], wall: Point, beyond: Point, retreat: Point
) -> BehaviorTree:
    """Blow up `wall` with a keg carried along `route` from the keg stand near `stand`, then walk to `beyond`."""
    take = _take_keg(stand, lambda: Routines.Agents.GetNearestGadgetByID(gadget_id, KEG_SEARCH_RADIUS))
    return _blast_and_pass([take, fight_along(route, 'Carry Keg')], wall, beyond, retreat)


def pull_lever(position: Point, gadget_id: int) -> BehaviorTree:
    """Pull the lever near `position` once; a second click could undo the first."""
    return best_effort(
        'Pull Lever',
        BT.Sequence(
            name='Reach And Pull Lever',
            children=[
                BT.Move(position, pause_on_combat=False, tolerance=100.0, avoid_obstacles=False),
                BT.MoveAndInteractWithGadget(
                    gadget_id=gadget_id,
                    search_distance=LOCK_SEARCH_RADIUS,
                    interaction_count=1,
                    interaction_interval_ms=1000,
                    timeout_ms=10_000,
                ),
            ],
        ),
        'The lever could not be pulled; trying the passage anyway.',
    )


def stand_on_plate(plate: Point, hold_ms: int, timeout_ms: int = 60_000) -> BehaviorTree:
    """Press a Proof plate the way a player does: click it, then make sure the party leader stands on it."""
    last_order_ms = 0
    orders = 0

    def _press() -> BehaviorTree.NodeState:
        nonlocal last_order_ms, orders
        moving = Agent.IsMoving(Player.GetAgentID())
        if orders and not moving and near(plate, PLATE_RADIUS):
            orders = 0
            return _State.SUCCESS
        now = int(Utils.GetBaseTimestamp())
        if orders and (moving or now - last_order_ms < PLATE_ORDER_INTERVAL_MS):
            return _State.RUNNING
        # Click first. If the click stops short, a plain move covers the last steps.
        gadget = Routines.Agents.GetNearestGadgetXY(plate[0], plate[1], PLATE_SEARCH_RADIUS)
        if gadget and orders % 2 == 0:
            Player.Interact(gadget, False)
        else:
            Player.Move(plate[0], plate[1])
        last_order_ms = now
        orders += 1
        return _State.RUNNING

    return BT.Selector(
        name='Stand On Plate',
        children=[
            BT.Sequence(
                name='Reach Plate',
                children=[
                    BehaviorTree(
                        BehaviorTree.WaitUntilNode(
                            name='PressPlate',
                            condition_fn=_press,
                            throttle_interval_ms=150,
                            timeout_ms=timeout_ms,
                        )
                    ),
                    BT.Wait(hold_ms),
                ],
            ),
            restart_run(f'The plate at {plate} could not be reached.'),
        ],
    )


def gadget_nearby(gadget_id: int, radius: float) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name=f'GadgetNearby({gadget_id})',
            condition_fn=lambda: bool(Routines.Agents.GetNearestGadgetByID(gadget_id, radius)),
        )
    )


def fight_until_gadget(points: Sequence[Point], gadget_id: int, radius: float, timeout_ms: int) -> BehaviorTree:
    """Circle `points` until the end chest appears, the one reliable sign that the boss is dead."""
    return BT.Selector(
        name='Fight Until Chest',
        children=[
            BehaviorTree(
                BehaviorTree.RepeaterUntilSuccessNode(
                    BT.Sequence(
                        name='Boss Loop',
                        children=[
                            fight_along(points, 'Boss Arena'),
                            BT.Wait(500),
                            gadget_nearby(gadget_id, radius),
                        ],
                    ).root,
                    timeout_ms=timeout_ms,
                    name='RepeatUntilChest',
                )
            ),
            restart_run('The end chest never appeared.'),
        ],
    )


def walk_to_bait(bait: Callable[[], Point | None], timeout_ms: int = PULL_TIMEOUT_MS) -> BehaviorTree:
    """Walk towards `bait` until enemies are close; it returns None when there is nothing left to pull."""

    def _approach() -> BehaviorTree.NodeState:
        target = bait()
        enemies = AgentArray.Filter.ByDistance(AgentArray.GetEnemyArray(), Player.GetXY(), PULL_RADIUS)
        if target is None or any(Agent.IsAlive(enemy) for enemy in enemies):
            return _State.SUCCESS
        Player.Move(target[0], target[1])
        return _State.RUNNING

    return best_effort(
        'Approach',
        BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name='WalkToBait', condition_fn=_approach, throttle_interval_ms=250, timeout_ms=timeout_ms
            )
        ),
        'No enemy came close; fighting from here.',
    )


def bait_and_return(
    bait: Callable[[], Point | None], fight_at: Point, timeout_ms: int = PULL_TIMEOUT_MS
) -> BehaviorTree:
    """Walk to `bait` and back to `fight_at` with HeroAI paused, which would stop to fight at the bait."""
    return BT.Sequence(
        name='Bait And Return',
        children=[
            hold_fire(),
            walk_to_bait(bait, timeout_ms=timeout_ms),
            BT.Move(fight_at, pause_on_combat=False, avoid_obstacles=False),
            BottingTree.EnableCombatTree(),
            resume_looting(),
        ],
    )


def pull_enemies_to_flag(
    bait: Callable[[], Point | None], fight_at: Point, timeout_ms: int = PULL_TIMEOUT_MS
) -> BehaviorTree:
    """Draw enemies to `fight_at`, where the heroes stay flagged until the fight is over."""
    return BT.Sequence(
        name='Pull Enemies To Flag',
        children=[
            flag_heroes_at(fight_at, held_in_battle=True),
            BT.Wait(3000),
            protective_spirits(interval_ms=2000),
            bait_and_return(bait, fight_at, timeout_ms),
            fight_along([fight_at], 'Fight Pulled Enemies'),
            unflag_heroes(),
        ],
    )


def pull_enemies(bait: Callable[[], Point | None], heroes_at: Point, fight_at: Point) -> BehaviorTree:
    """Draw enemies with `walk_to_bait`, then bring them back to the waiting heroes."""
    return BT.Sequence(
        name='Pull Enemies',
        children=[
            flag_heroes_at(heroes_at),
            BT.Wait(3000),
            protective_spirits(interval_ms=2000),
            walk_to_bait(bait),
            BT.Move(fight_at, pause_on_combat=False, avoid_obstacles=False),
            unflag_heroes(),
            fight_along([fight_at], 'Fight Pulled Enemies'),
        ],
    )


def nearest_enemy_position(model_id: int) -> Point | None:
    """Where the closest living enemy of this model is, within the compass range."""
    enemy = Routines.Agents.GetNearestAliveAgentByModelID(model_id, Range.Compass.value)
    return Agent.GetXY(enemy) if enemy else None


def hunt(model_id: int, timeout_ms: int) -> BehaviorTree:
    """Go after every enemy of this model in sight until none is left."""

    def _chase(_node: BehaviorTree.Node) -> BehaviorTree:
        position = nearest_enemy_position(model_id)
        return BT.Succeeder('NothingToHunt') if position is None else fight_along([position], 'Chase')

    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            BT.Sequence(
                name='Hunt',
                children=[
                    BT.Subtree('Chase Enemy', _chase),
                    BT.Wait(500),
                    BehaviorTree(
                        BehaviorTree.ConditionNode(
                            name='NoneLeft', condition_fn=lambda: nearest_enemy_position(model_id) is None
                        )
                    ),
                ],
            ).root,
            timeout_ms=timeout_ms,
            name='RepeatUntilHunted',
        )
    )


def record_result(dungeon: Dungeon) -> BehaviorTree:
    """Count the run as successful when the quest is done, whether its reward is taken yet or not."""

    def _succeed() -> BehaviorTree.NodeState:
        CONTEXT.stats.succeed()
        log(f'{dungeon.name} completed.')
        return _State.SUCCESS

    return best_effort(
        'Record Result',
        BT.Sequence(
            name='Record Success',
            children=[
                BT.Selector(
                    name='Quest Done Or Handed In',
                    children=[_quest_is_done(dungeon), BT.IsQuestState(dungeon.quest_id, 'missing')],
                ),
                BehaviorTree(BehaviorTree.ActionNode(name='RecordSuccess', action_fn=_succeed)),
            ],
        ),
        'The dungeon quest is not done at the end chest.',
    )


def _open_end_chest(gadget_id: int) -> BehaviorTree:
    """Click the end chest until its loot lands on the ground.

    One click is not enough: anything that moves the player cancels it. After two
    clicks without loot, the player steps to another side of the chest.
    """
    known_items: set[int] | None = None
    last_order_ms = 0
    orders = 0

    def _open() -> BehaviorTree.NodeState:
        nonlocal known_items, last_order_ms, orders
        chest = Routines.Agents.GetNearestGadgetByID(gadget_id, CHEST_SEARCH_RADIUS)
        if not chest:
            return _State.RUNNING
        x, y = Agent.GetXY(chest)
        items = set(AgentArray.Filter.ByDistance(AgentArray.GetItemArray(), (x, y), CHEST_LOOT_RADIUS))
        if known_items is None:
            known_items = items
        # Only loot that appears next to the player comes from the chest.
        if orders and near((x, y), CHEST_LOOT_RADIUS) and items - known_items:
            return _State.SUCCESS
        now = int(Utils.GetBaseTimestamp())
        if orders and now - last_order_ms < CHEST_ORDER_INTERVAL_MS:
            return _State.RUNNING
        if orders % 3 == 2:
            angle = math.radians(45 * (orders // 3))
            Player.Move(x + CHEST_SIDE_STEP * math.cos(angle), y + CHEST_SIDE_STEP * math.sin(angle))
        else:
            Player.ChangeTarget(chest)
            Player.Interact(chest, False)
        last_order_ms = now
        orders += 1
        return _State.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name='OpenEndChest', condition_fn=_open, throttle_interval_ms=100, timeout_ms=CHEST_TIMEOUT_MS
        )
    )


def take_quest_item(model_id: int, max_distance: float = 2000.0) -> BehaviorTree:
    """Pick up the item the quest asks for, whatever the loot filters say."""
    return best_effort(
        'Quest Item',
        BT.Selector(
            name='Take Quest Item',
            children=[
                BT.IsItemInInventoryBags(model_id),
                BT.PickupGroundItemByModelID(model_id, max_distance=max_distance, timeout_ms=10_000),
                BT.IsItemInInventoryBags(model_id),
            ],
        ),
        'The quest item was not found.',
    )


def loot_end_chest(gadget_id: int, quest_item_model_id: int = 0) -> BehaviorTree:
    """Open the end chest and loot it, with the quest item if it comes from that chest."""
    quest_item = [take_quest_item(quest_item_model_id)] if quest_item_model_id else []
    return BT.Sequence(
        name='Loot End Chest',
        children=[
            best_effort('End Chest', _open_end_chest(gadget_id), 'The end chest could not be opened.'),
            *quest_item,
            BT.Wait(3000),
            BT.LootItems(distance=2000.0, timeout_ms=30_000),
        ],
    )


def collect_rewards(
    dungeon: Dungeon, npc_model_id: int, dialog_id: int, chest_gadget_id: int, chest_first: bool = False
) -> BehaviorTree:
    """Take the quest reward from the NPC in the dungeon and loot the end chest.

    `chest_first` is for dungeons that send the party back to town as soon as the reward is taken.
    """

    def _npc_here() -> BehaviorTree.NodeState:
        here = any(int(Agent.GetModelID(npc) or 0) == npc_model_id for npc in AgentArray.GetNPCMinipetArray())
        return _State.SUCCESS if here else _State.RUNNING

    chest = loot_end_chest(chest_gadget_id)
    return BT.Sequence(
        name='Collect Rewards',
        children=[
            BT.Wait(3000),
            *([chest] if chest_first else []),
            # The quest log can lag behind the death of the boss.
            best_effort(
                'Quest Completion',
                BT.WaitForQuestState(dungeon.quest_id, 'complete', timeout_ms=10_000),
                'The dungeon quest is still not complete.',
            ),
            best_effort(
                'Quest Reward',
                BT.Sequence(
                    name='Take Quest Reward',
                    children=[
                        # Asked for even if the quest is not shown as complete: Cold Vengeance never was.
                        # The quest giver follows the party and can still be on the way.
                        BehaviorTree(
                            BehaviorTree.WaitUntilNode(
                                name='WaitForQuestGiver',
                                condition_fn=_npc_here,
                                throttle_interval_ms=250,
                                timeout_ms=QUEST_GIVER_TIMEOUT_MS,
                            )
                        ),
                        BT.MoveAndDialogByModelID(npc_model_id, dialog_id),
                        BT.WaitForQuestState(dungeon.quest_id, 'missing', timeout_ms=5000),
                    ],
                ),
                'The quest reward could not be taken.',
            ),
            record_result(dungeon),
            *([] if chest_first else [chest]),
        ],
    )


# endregion
