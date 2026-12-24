"""Shared BT pieces for the Factions missions, on the library's owners.

The GwAu3 missions are timed loops. Each loop here is one BT node ticked every frame
(``loop``); what a loop needs done for a few ticks (a walk, a talk, a fight) runs as a
child tree (``Child``). The library owns the rest:

- walking: ``BTMovement.MoveAndKill`` per waypoint (combat pause, stall recovery, closing in
  on foes, giving up on unreachable ones), ``BTMovement.Move`` for short moves;
- fights: BottingTree's headless HeroAI; ``BTAgents.ClearEnemiesInArea`` closes in on foes
  HeroAI hasn't engaged; ``FightLeashService`` keeps fights by a spot;
- hero formations: ``HeroesAndPets.Formation``;
- travel, Hard Mode, entering, resigning: ``BTMap`` and ``BTParty``;
- consumables, summons, res scrolls, chests: see ``consumables.py``.
"""

from __future__ import annotations

import math
from typing import Callable, Sequence

from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.Context import GWContext
from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
from Py4GWCoreLib.HeroesAndPets import Formation
from Py4GWCoreLib.Listeners import Listeners
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Party import Party
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.Routines import Routines
from Py4GWCoreLib.native_src.internals.types import Vec2f
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Console import ConsoleLog
from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils
from Py4GWCoreLib.routines_src.behaviourtrees_src.agents import BTAgents
from Py4GWCoreLib.routines_src.behaviourtrees_src.botting_movement import request_skip_cinematic
from Py4GWCoreLib.routines_src.behaviourtrees_src.composite import BTComposite
from Py4GWCoreLib.routines_src.behaviourtrees_src.map import BTMap
from Py4GWCoreLib.routines_src.behaviourtrees_src.movement import BTMovement
from Py4GWCoreLib.routines_src.behaviourtrees_src.party import BTParty

Point = tuple[float, float]
State = BehaviorTree.NodeState
RUNNING, SUCCESS, FAILURE = State.RUNNING, State.SUCCESS, State.FAILURE

LOG_SENDER = "FactionsRunner"
INFO, WARNING, ERROR, SUCCESS_MSG = 0, 1, 2, 4

FIGHT_RANGE = 1200.0  # $MSN_M_FIGHT_RANGE: foes nearer than this stop a walk
FIGHT_RELEASE_MS = 1500  # no fight this long before moving again
FIGHT_MAX_MS = 120000  # $VANQUISHER_FIGHT_MAX_MS: past this, foes that don't lose health are given up
DEAD_WAIT_MS = 120000  # Msn_MissionDown: dead this long with no one raising us: the go has failed
EMBARK_BEACH = 857


def log(message: str, message_type: int = INFO) -> None:
    ConsoleLog(LOG_SENDER, message, message_type)


def now_ms() -> int:
    return int(Utils.GetBaseTimestamp())


def distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def player_xy() -> Point:
    x, y = Player.GetXY()
    return float(x), float(y)


def agent_xy(agent_id: int) -> Point:
    x, y = Agent.GetXY(agent_id)
    return float(x), float(y)


def dist_to(point: Point) -> float:
    return distance(player_xy(), point)


def is_dead(agent_id: int) -> bool:
    return Agent.IsDead(agent_id)


def in_combat(node: BehaviorTree.Node) -> bool:
    return bool(node.blackboard.get("COMBAT_ACTIVE", False))


def looting(node: BehaviorTree.Node) -> bool:
    return bool(node.blackboard.get("LOOTING_ACTIVE", False))


# ---------------------------------------------------------------------------
# Agents and mission state
# ---------------------------------------------------------------------------

def find_npc(model: int, near: Point) -> int:
    """Msn_FindNpc: the living agent with this model (PlayerNumber) nearest the spot, or 0."""
    best, best_d = 0, 1e12
    for agent_id in AgentArray.GetAgentArray():
        if not Agent.IsLiving(agent_id) or Agent.GetPlayerNumber(agent_id) != model:
            continue
        d = distance(agent_xy(agent_id), near)
        if d < best_d:
            best, best_d = int(agent_id), d
    return best


def foes_near(spot: Point, rng: float, ignore: set[int] | None = None) -> list[int]:
    """Living foes within range of the spot."""
    foes = Routines.Agents.GetFilteredEnemyArray(spot[0], spot[1], rng) or []
    return [int(a) for a in foes if not ignore or int(a) not in ignore]


def nearest_foe(spot: Point, rng: float) -> int:
    foes = foes_near(spot, rng)
    return min(foes, key=lambda a: distance(agent_xy(a), spot)) if foes else 0


def nearest_point(path: Sequence[Point], spot: Point) -> int:
    """Msn_VsNearestPoint: index of the path point nearest the spot."""
    return min(range(len(path)), key=lambda i: distance(path[i], spot)) if path else 0


def has_objective(objective_id: int) -> bool:
    """Msn_AmHasObjective: the mission's objective list holds this id."""
    world = GWContext.World.GetContext()
    if world is None:
        return False
    return any(int(o.objective_id) == objective_id for o in (world.mission_objectives or []))


def party_wiped() -> bool:
    return bool(GLOBAL_CACHE.Party.IsPartyDefeated() or Routines.Checks.Party.IsPartyWiped())


class _Down:
    dead_since = 0


def mission_down() -> State | None:
    """Msn_MissionDown, per tick: FAILURE on a wipe or after DEAD_WAIT_MS dead, RUNNING while dead and
    waiting for a hero to raise us, None when alive."""
    if party_wiped():
        return FAILURE
    if not Routines.Checks.Player.IsDead():
        if _Down.dead_since:
            log(f"Resurrected after {round((now_ms() - _Down.dead_since) / 1000)} s -- carrying on.")
        _Down.dead_since = 0
        return None
    if not _Down.dead_since:
        log("Dead -- waiting for a hero to resurrect us.")
        _Down.dead_since = now_ms()
    return FAILURE if now_ms() - _Down.dead_since > DEAD_WAIT_MS else RUNNING


# ---------------------------------------------------------------------------
# Loops and child trees
# ---------------------------------------------------------------------------

Tick = Callable[[BehaviorTree.Node], State]


def loop(name: str, make: Callable[[], Tick]) -> BehaviorTree:
    """A GwAu3 loop as one node: ``make()`` is called each time the node starts, for fresh state,
    and returns the per-tick function."""
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        tick = make()

        def _guarded(node: BehaviorTree.Node) -> State:
            try:
                return tick(node)
            except Exception as exc:  # the mission's own failure, not a dead widget
                log(f"{name} raised {type(exc).__name__}: {exc}", ERROR)
                return FAILURE

        return BehaviorTree(BehaviorTree.ActionNode(action_fn=_guarded, aftercast_ms=0, name=name))

    return BehaviorTree(BehaviorTree.SubtreeNode(subtree_fn=_build, name=name))


def action(name: str, fn: Callable[[], object]) -> BehaviorTree:
    """Do something once and succeed."""
    def _do() -> State:
        fn()
        return SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(action_fn=_do, aftercast_ms=0, name=name))


def check(name: str, condition: Callable[[], bool]) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.ActionNode(
        action_fn=lambda: SUCCESS if condition() else FAILURE, aftercast_ms=0, name=name))


def wait_ms(ms: int) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.WaitForTimeNode(duration_ms=ms, name=f"Wait{ms}"))


def lazy(name: str, build: Callable[[], BehaviorTree]) -> BehaviorTree:
    """A subtree built when reached, from the state at that moment."""
    return BehaviorTree(BehaviorTree.SubtreeNode(subtree_fn=lambda _node: build(), name=name))


def sequence(name: str, *children: BehaviorTree) -> BehaviorTree:
    return BTComposite.Sequence(*children, name=name)


def selector(name: str, *children: BehaviorTree) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.SelectorNode(name=name, children=[
        BehaviorTree.SubtreeNode(subtree_fn=lambda _node, c=child: c, name=f"{name}{i + 1}")
        for i, child in enumerate(children)
    ]))


class Child:
    """A subtree a loop runs over a few ticks; a new key replaces it (an escort moved on)."""

    def __init__(self) -> None:
        self.tree: BehaviorTree | None = None
        self.key: object = None

    def run(self, node: BehaviorTree.Node, key: object, build: Callable[[], BehaviorTree]) -> State:
        if self.tree is None or key != self.key:
            self.stop()
            self.tree = build()
            self.key = key
        self.tree.blackboard = node.blackboard
        result = self.tree.tick()
        if result != RUNNING:
            self.stop()
        return result

    def stop(self) -> None:
        if self.tree is not None:
            self.tree.reset()
        self.tree = None
        self.key = None

    @property
    def running(self) -> bool:
        return self.tree is not None


def goto(node: BehaviorTree.Node, child: Child, spot: Point, near: float = 300.0) -> bool:
    """Walk toward the spot until within ``near``. True once there."""
    if dist_to(spot) <= near:
        child.stop()
        return True
    key = ("goto", round(spot[0] / 100), round(spot[1] / 100))
    child.run(node, key, lambda: BTMovement.Move(spot[0], spot[1], tolerance=near * 0.5, timeout_ms=20000))
    return False


class Fight:
    """Msn_MissionFight inside a loop: True while a fight is on. HeroAI fights; foes in range it hasn't
    engaged are gone after (ClearEnemiesInArea), and given up on once out of reach."""

    def __init__(self) -> None:
        self.child = Child()
        self.last_ms = 0
        self.clear_ms = 0
        self.gave_up: set[int] = set()

    def on(self, node: BehaviorTree.Node, rng: float = FIGHT_RANGE, center: Point | None = None) -> bool:
        now = now_ms()
        if in_combat(node) or looting(node):
            self.child.stop()
            self.last_ms = now
            return True
        spot = center if center is not None else player_xy()
        foes = foes_near(spot, rng, self.gave_up)
        if foes:
            self.last_ms = now
            if not self.child.running:
                self.clear_ms = now
            result = self.child.run(node, "clear", lambda: BTAgents.ClearEnemiesInArea(
                spot[0], spot[1], rng, give_up_after_ms=FIGHT_MAX_MS))
            if result == SUCCESS and now - self.clear_ms >= FIGHT_MAX_MS:
                self.gave_up.update(foes_near(spot, rng, self.gave_up))  # out of reach: let them be
            return result == RUNNING
        self.child.stop()
        return now - self.last_ms < FIGHT_RELEASE_MS


# ---------------------------------------------------------------------------
# Services every Factions mission runs
# ---------------------------------------------------------------------------

def skip_cinematics_service() -> BehaviorTree:
    """Skip a cinematic as soon as it plays (Msn_MissionSkipCinematic)."""
    state = {"last_ms": 0}

    def _tick() -> State:
        if Map.IsInCinematic() and now_ms() - state["last_ms"] >= 1000:
            if request_skip_cinematic():
                state["last_ms"] = now_ms()
        return RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(action_fn=_tick, aftercast_ms=0, name="SkipCinematics"))


def hero_formation_service(enabled: Callable[[], bool]) -> BehaviorTree:
    """Heroes spread facing the foes in fights ($g_b_MsnFormations), while ``enabled()``."""
    def _tick(node: BehaviorTree.Node) -> State:
        if enabled() and Map.IsExplorable():
            Formation.update_for_fight(in_combat(node), FIGHT_RANGE, FIGHT_RELEASE_MS)
        return RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(action_fn=_tick, aftercast_ms=0, name="HeroFormation"))


# ---------------------------------------------------------------------------
# Outposts: travel, mode, entering, leaving
# ---------------------------------------------------------------------------

def travel_into(outpost: int, name: str) -> BehaviorTree:
    """Msn_TravelInto: travel in fresh, via Embark Beach if already there (entering right after
    arriving there gives 007)."""
    def _unlocked() -> bool:
        if Map.GetMapID() != outpost and not Map.IsMapUnlocked(outpost):
            log(f"{name}'s outpost (map {outpost}) isn't unlocked on this character -- skipping it.", WARNING)
            return False
        return True

    def _out_first() -> BehaviorTree:
        if Map.GetMapID() == outpost or not Map.IsOutpost():
            log(f"Out to Embark Beach first, so the bot travels into {name} itself.")
            return BTMap.TravelToOutpost(EMBARK_BEACH, timeout=60000)
        return BehaviorTree(BehaviorTree.SucceederNode(name="AlreadyOut"))

    return sequence(
        f"TravelInto({name})",
        check("Unlocked", _unlocked),
        lazy("OutFirst", _out_first),
        action("Log", lambda: log(f"Travelling to {name}.")),
        BTMap.TravelToOutpost(outpost, timeout=60000),
    )


def set_mission_mode(hard_mode: bool) -> BehaviorTree:
    """Msn_SetMissionMode (mode only)."""
    def _unlocked() -> bool:
        if hard_mode and not Party.IsHardModeUnlocked():
            log("Hard Mode isn't unlocked -- skipping this mission.", WARNING)
            return False
        return True

    return sequence("SetMissionMode", check("HardModeUnlocked", _unlocked), BTMap.SetHardMode(hard_mode))


def enter_mission(map_id: int, wait: int = 30000) -> BehaviorTree:
    """Msn_EnterMission: Enter Mission, accepting other-campaign heroes. The native SkipCampaignPrompt
    listener answers that prompt; it is on only for the entry, so a player's own setting stays."""
    state = {"was_enabled": True}

    def _listener_on() -> None:
        state["was_enabled"] = bool(Listeners.SkipCampaignPrompt.IsEnabled())
        if not state["was_enabled"]:
            Listeners.SkipCampaignPrompt.Enable()

    def _listener_back() -> None:
        if not state["was_enabled"]:
            Listeners.SkipCampaignPrompt.Disable()

    def _failed() -> State:
        _listener_back()
        log("Didn't get into the mission.", WARNING)
        return FAILURE

    return sequence(
        "EnterMission",
        action("CampaignPromptListenerOn", _listener_on),
        selector(
            "EnterOrRestore",
            BTMap.EnterChallenge(map_id, timeout=wait),
            BehaviorTree(BehaviorTree.ActionNode(action_fn=_failed, aftercast_ms=0, name="EnterFailed")),
        ),
        action("CampaignPromptListenerBack", _listener_back),
    )


def leave_mission(outpost: int) -> BehaviorTree:
    """Msn_LeaveMission: resign (Return to Outpost after defeat), else travel out."""
    class _Leave:
        def __init__(self) -> None:
            self.phase = "loading"
            self.phase_ms = now_ms()
            self.resigned = False
            self.child = Child()

        def next(self, phase: str) -> None:
            self.phase, self.phase_ms = phase, now_ms()

    def _make() -> Tick:
        st = _Leave()

        def _tick(node: BehaviorTree.Node) -> State:
            since = now_ms() - st.phase_ms
            if st.phase == "loading":
                if Map.IsMapLoading() and since < 15000:
                    return RUNNING
                st.next("resign")
                since = 0
            if st.phase == "resign":
                if Map.IsExplorable() and not party_wiped() and since < 30000:
                    if not st.resigned:
                        log("Resigning to leave the mission.")
                        st.resigned = True
                        st.child.run(node, "resign", lambda: BTParty.Resign())
                    elif st.child.running:
                        st.child.run(node, "resign", lambda: BTParty.Resign())
                    return RUNNING
                if Map.IsExplorable() and party_wiped():
                    GLOBAL_CACHE.Party.ReturnToOutpost()
                st.next("outpost")
                since = 0
            if st.phase == "outpost":
                if not (Map.IsOutpost() and not Map.IsMapLoading()) and since < 30000:
                    return RUNNING
                if not Map.IsExplorable():
                    return SUCCESS
                log("Still in the mission -- travelling out.")
                st.next("travel")
            result = st.child.run(node, "travel", lambda: BTMap.TravelToOutpost(outpost, timeout=60000))
            return RUNNING if result == RUNNING else SUCCESS

        return _tick

    return sequence("LeaveMission", loop("LeaveMission", _make), wait_ms(2000))


def await_mission_end() -> BehaviorTree:
    """Msn_AwaitMissionEnd: up to 2 min until loaded into the outpost after a mission ends (travel or
    Hard Mode sent during the end sequence is dropped or crashes the client)."""
    def _make() -> Tick:
        start = now_ms()

        def _tick(_node: BehaviorTree.Node) -> State:
            if not Map.IsMapLoading() and Map.IsOutpost() and Player.GetAgentID() != 0:
                log(f"The mission's over -- in map {Map.GetMapID()} after {round((now_ms() - start) / 1000)} s.")
                return SUCCESS
            if now_ms() - start > 120000:
                log("Still not out to an outpost 2 min after the mission ended -- going on.", WARNING)
                return SUCCESS
            return RUNNING

        return _tick

    return sequence("AwaitMissionEnd", loop("AwaitMissionEnd", _make), wait_ms(2000))


# ---------------------------------------------------------------------------
# Walking
# ---------------------------------------------------------------------------

def walk(
    path: Sequence[Point],
    first: int,
    last: int,
    name: str,
    ended: Callable[[], bool],
    at_point: Callable[[], BehaviorTree] | None = None,
    chest: Callable[[], BehaviorTree] | None = None,
) -> BehaviorTree:
    """Msn_MissionWalk: path[first..last], HeroAI fighting on the way (MoveAndKill per point, foes
    within FIGHT_RANGE of each point cleared, unreachable ones given up). A point that can't be
    reached is skipped with a warning. After each point: ``chest`` then ``at_point``; a failure
    there, the go ending, or dying stops the walk."""
    step = 1 if last >= first else -1

    def _guard(where: str) -> BehaviorTree:
        def _make() -> Tick:
            def _tick(_node: BehaviorTree.Node) -> State:
                down = mission_down()
                if down is not None:
                    return down
                if ended():
                    return FAILURE
                if Formation.settling():  # the heroes' unflags still on their way to the game
                    return RUNNING
                log(where)
                return SUCCESS

            return _tick

        return loop("WalkGuard", _make)

    def _point(index: int) -> BehaviorTree:
        x, y = path[index]
        where = f"{name} waypoint {index + 1} ({x:.0f}, {y:.0f})"

        def _skipped() -> State:
            if ended() or party_wiped():
                return FAILURE
            log(f"Couldn't reach {where} -- going on to the next one.", WARNING)
            return SUCCESS

        children = [
            _guard(where),
            selector(
                "ReachPoint",
                BTMovement.MoveAndKill(Vec2f(float(x), float(y)), clear_area_radius=FIGHT_RANGE,
                                       give_up_after_ms=FIGHT_MAX_MS),
                BehaviorTree(BehaviorTree.ActionNode(action_fn=_skipped, aftercast_ms=0, name="SkipPoint")),
            ),
        ]
        if chest is not None:
            children.append(lazy("Chest", chest))
        if at_point is not None:
            children.append(lazy("AtPoint", at_point))
        return sequence(f"Point{index + 1}", *children)

    indices = range(first, last + step, step)
    return sequence(f"Walk({name})", *[_point(i) for i in indices])
