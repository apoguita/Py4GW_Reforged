"""Play a mission from its outpost and back: travel, Hard Mode, enter, walk, leave.

Built on ``apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py``; travel, entering and resigning are the library's
``BTMap`` and ``BTParty``, and walks are its ``BTMovement.MoveAndKill`` (combat pause, stall
recovery, closing in on foes, giving up on unreachable ones).
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.behaviour_trees.loops import FAILURE
from py4gw.engine.bot_building.steps.behaviour_trees.loops import FIGHT_MAX_MS
from py4gw.engine.bot_building.steps.behaviour_trees.loops import FIGHT_RANGE
from py4gw.engine.bot_building.steps.behaviour_trees.loops import RUNNING
from py4gw.engine.bot_building.steps.behaviour_trees.loops import SUCCESS
from py4gw.engine.bot_building.steps.behaviour_trees.loops import WARNING
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Child
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Point
from py4gw.engine.bot_building.steps.behaviour_trees.loops import State
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Tick
from py4gw.engine.bot_building.steps.behaviour_trees.loops import action
from py4gw.engine.bot_building.steps.behaviour_trees.loops import check
from py4gw.engine.bot_building.steps.behaviour_trees.loops import lazy
from py4gw.engine.bot_building.steps.behaviour_trees.loops import log
from py4gw.engine.bot_building.steps.behaviour_trees.loops import loop
from py4gw.engine.bot_building.steps.behaviour_trees.loops import now_ms
from py4gw.engine.bot_building.steps.behaviour_trees.loops import selector
from py4gw.engine.bot_building.steps.behaviour_trees.loops import sequence
from py4gw.engine.bot_building.steps.behaviour_trees.loops import wait_ms
from py4gw.engine.bot_building.steps.behaviour_trees.map import BTMap
from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
from py4gw.engine.bot_building.steps.behaviour_trees.party import BTParty
from py4gw.engine.game.Listeners import Listeners
from py4gw.engine.game.Map import Map
from py4gw.engine.game.native.context.Context import GWContext
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.system_settings.heroes_and_pets.heroes_and_pets import Formation

DEAD_WAIT_MS = 120000  # Msn_MissionDown: dead this long with no one raising us: the go has failed
EMBARK_BEACH = 857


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
