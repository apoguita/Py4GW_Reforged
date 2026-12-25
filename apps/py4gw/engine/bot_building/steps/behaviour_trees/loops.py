"""Write a timed script as behavior tree nodes.

Each loop is one node ticked every frame (``loop``); what it needs done for a few ticks (a walk,
a talk, a fight) runs as a child tree (``Child``). Used by the missions ported from GwAu3, whose
scripts are blocking loops. The rest of the core still does the work:

- walking: ``BTMovement.Move`` for short moves (``goto``);
- fights: BottingTree's headless HeroAI; ``BTAgents.ClearEnemiesInArea`` closes in on foes
  HeroAI hasn't engaged (``Fight``);
- hero formations: ``HeroesAndPets.Formation``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from collections.abc import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.behaviour_trees.agents import BTAgents
from py4gw.engine.bot_building.steps.behaviour_trees.composite import BTComposite
from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.system_settings.heroes_and_pets.formation import Formation

Point = tuple[float, float]
State = BehaviorTree.NodeState
RUNNING, SUCCESS, FAILURE = State.RUNNING, State.SUCCESS, State.FAILURE

LOG_SENDER = "Bot"
INFO, WARNING, ERROR, SUCCESS_MSG = 0, 1, 2, 4

FIGHT_RANGE = 1200.0  # $MSN_M_FIGHT_RANGE: foes nearer than this stop a walk
FIGHT_RELEASE_MS = 1500  # no fight this long before moving again
FIGHT_MAX_MS = 120000  # $VANQUISHER_FIGHT_MAX_MS: past this, foes that don't lose health are given up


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
# Services
# ---------------------------------------------------------------------------

def _cutscene_active() -> bool:
    from py4gw.engine.systems.global_cache import GLOBAL_CACHE

    try:
        return bool(Map.IsMapReady() and GLOBAL_CACHE.Party.IsPartyLoaded() and Map.IsInCinematic())
    except Exception:
        return False


def _request_skip_cinematic() -> bool:
    try:
        if not _cutscene_active():
            return False
        Map.SkipCinematic()
        return True
    except Exception:
        return False


def skip_cinematics_service() -> BehaviorTree:
    """Skip a cinematic as soon as it plays (Msn_MissionSkipCinematic)."""
    state = {"last_ms": 0}

    def _tick() -> State:
        if Map.IsInCinematic() and now_ms() - state["last_ms"] >= 1000:
            if _request_skip_cinematic():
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
