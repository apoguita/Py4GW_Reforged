"""Mission engine for the Factions runner.

A port of the parts of GwAu3 ZaishenRunner `Missions/Missions.au3` (the `Msn_*`
engine) that the Factions missions use. The GwAu3 missions are written as timed
blocking loops; here each loop is a Python generator that yields once per frame,
and `GeneratorStep` runs one generator inside a BottingTree as a single action
node. That keeps each port close to its source loop by loop.

Combat is owned by BottingTree's headless HeroAI. Where a GwAu3 loop calls
`Msn_MissionFight` while foes are in range, a port yields while the blackboard's
`COMBAT_ACTIVE` is set and issues no movement of its own.

What is and isn't ported, function by function: README.md (port ledger).
"""
from __future__ import annotations

import math
from typing import Callable, Generator, Sequence

from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.Context import GWContext
from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
from Py4GWCoreLib.Listeners import Listeners
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Party import Party
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.Skillbar import SkillBar
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Console import ConsoleLog
from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils
from Py4GWCoreLib.routines_src.Checks import Checks

Gen = Generator[None, None, bool]
Point = tuple[float, float]

LOG_SENDER = "FactionsRunner"
# ConsoleLog message types
INFO, WARNING, ERROR, SUCCESS = 0, 1, 2, 4

# Missions.au3 constants
FIGHT_RANGE = 1200.0  # $MSN_M_FIGHT_RANGE: foes nearer than this stop a mission's walk
TALK_RANGE = 180.0  # $MSN_TALK_RANGE
TALK_NEAR = 400.0  # $MSN_TALK_NEAR
TALK_TRIES = 5  # $MSN_TALK_TRIES
WALKUP_NEAR = 200.0  # $MSN_WALKUP_NEAR
EMBARK_BEACH = 857

# Hero formation: [angle off the facing in degrees, distance], one row per slot ($g_a_MsnFormWide)
_FORM_WIDE: tuple[tuple[float, float], ...] = (
    (200.1, 368.03), (270.0, 472.1), (243.43, 282.86), (180.0, 126.5),
    (116.57, 282.86), (159.9, 368.03), (90.0, 472.1),
)
_FORM_ORDER: tuple[int, ...] = (3, 2, 4, 0, 5, 1, 6)  # $g_a_MsnFormOrder: slots used when fewer than 7 heroes


# ---------------------------------------------------------------------------
# Generator driver
# ---------------------------------------------------------------------------

_current_node: BehaviorTree.Node | None = None


class GeneratorStep(BehaviorTree.ActionNode):
    """Runs a generator one step per tick: RUNNING while it yields, then SUCCESS/FAILURE from its bool result."""

    def __init__(self, name: str, factory: Callable[[], Gen]) -> None:
        self._factory = factory
        self._gen: Gen | None = None
        super().__init__(action_fn=self._step, name=name)

    def _step(self, node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        global _current_node
        _current_node = node
        if self._gen is None:
            self._gen = self._factory()
        try:
            next(self._gen)
            return BehaviorTree.NodeState.RUNNING
        except StopIteration as done:
            self._gen = None
            return BehaviorTree.NodeState.SUCCESS if done.value else BehaviorTree.NodeState.FAILURE
        except Exception as exc:  # surface the mission's own failure rather than kill the widget
            self._gen = None
            log(f"{self.name} raised {type(exc).__name__}: {exc}", ERROR)
            return BehaviorTree.NodeState.FAILURE

    def reset(self) -> None:
        super().reset()
        if self._gen is not None:
            self._gen.close()
        self._gen = None


def step(name: str, factory: Callable[[], Gen]) -> BehaviorTree:
    return BehaviorTree(GeneratorStep(name, factory))


# ---------------------------------------------------------------------------
# Basics
# ---------------------------------------------------------------------------

def log(message: str, message_type: int = INFO) -> None:
    ConsoleLog(LOG_SENDER, message, message_type)


def now_ms() -> int:
    return int(Utils.GetBaseTimestamp())


def wait(ms: int) -> Generator[None, None, None]:
    """Sleep($ms): yields frames until `ms` have passed."""
    end = now_ms() + ms
    while now_ms() < end:
        yield


def in_combat() -> bool:
    return _current_node is not None and bool(_current_node.blackboard.get("COMBAT_ACTIVE", False))


def distance(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)


def player_xy() -> Point:
    x, y = Player.GetXY()
    return float(x), float(y)


def dist_to(x: float, y: float) -> float:
    px, py = player_xy()
    return distance(px, py, x, y)


def agent_xy(agent_id: int) -> Point:
    x, y = Agent.GetXY(agent_id)
    return float(x), float(y)


def move(x: float, y: float) -> None:
    Player.Move(float(x), float(y))


def is_dead(agent_id: int) -> bool:
    return Agent.IsDead(agent_id)


def player_dead() -> bool:
    return Agent.IsDead(Player.GetAgentID())


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

def find_npc(model: int, x: float, y: float) -> int:
    """Msn_FindNpc: agent id of the NPC with this model (PlayerNumber) nearest the spot, or 0."""
    best, best_d = 0, 1e12
    for aid in AgentArray.GetAgentArray():
        if not Agent.IsLiving(aid) or Agent.GetPlayerNumber(aid) != model:
            continue
        ax, ay = agent_xy(aid)
        d = distance(ax, ay, x, y)
        if d < best_d:
            best, best_d = int(aid), d
    return best


def _living_foes() -> list[int]:
    return [aid for aid in AgentArray.GetEnemyArray() if Agent.IsAlive(aid)]


def foes_near(x: float, y: float, rng: float) -> int:
    """Msn_FoesNear: living foes within range of the spot."""
    return sum(1 for aid in _living_foes() if distance(x, y, *agent_xy(aid)) <= rng)


def nearest_foe(x: float, y: float, rng: float) -> int:
    """Msn_VsNearestFoe: the living foe nearest the spot within range, or 0."""
    best, best_d = 0, rng
    for aid in _living_foes():
        d = distance(x, y, *agent_xy(aid))
        if d <= best_d:
            best, best_d = int(aid), d
    return best


def nearest_point(path: Sequence[Point], x: float, y: float) -> int:
    """Msn_VsNearestPoint: index of the path point nearest the spot."""
    best, best_d = 0, 1e12
    for i, (px, py) in enumerate(path):
        d = distance(x, y, px, py)
        if d < best_d:
            best, best_d = i, d
    return best


# ---------------------------------------------------------------------------
# Map, mission state
# ---------------------------------------------------------------------------

def has_objective(objective_id: int) -> bool:
    """Msn_AmHasObjective: the mission's objective list holds this id."""
    world = GWContext.World.GetContext()
    if world is None:
        return False
    objectives = world.mission_objectives or []
    return any(int(o.objective_id) == objective_id for o in objectives)


def is_cinematic() -> bool:
    return Map.IsInCinematic()


def skip_cinematic() -> Gen:
    """Msn_MissionSkipCinematic."""
    log("Cinematic -- skipping it.")
    end = now_ms() + 30000
    while is_cinematic() and now_ms() < end:
        Map.SkipCinematic()
        yield from wait(1000)
    yield from wait(1500)
    return True


def party_wiped() -> bool:
    """Msn_PartyWiped: party defeated or all dead."""
    return bool(GLOBAL_CACHE.Party.IsPartyDefeated() or Checks.Party.IsPartyWiped())


def mission_down() -> Gen:
    """Msn_MissionDown: True on a wipe, or if we're dead and no hero resurrects us within 2 min."""
    if party_wiped():
        return True
    if not player_dead():
        return False
    log("Dead -- waiting for a hero to resurrect us.")
    start = now_ms()
    while player_dead() and not party_wiped() and now_ms() - start < 120000:
        yield from wait(500)
    if player_dead():
        return True
    log(f"Resurrected after {round((now_ms() - start) / 1000)} s -- carrying on.")
    return False


def mission_out() -> bool:
    """Msn_MissionOut: out of a finished mission and loaded, in an outpost. (Its Abaddon's Gate exception, the
    Throne of Secrets explorable, is Nightfall's.)"""
    return not Map.IsMapLoading() and bool(Map.IsOutpost())


def await_mission_end() -> Gen:
    """Msn_AwaitMissionEnd: waits (up to 2 min, skipping the closing cinematic) until loaded into the outpost
    after a mission ends: travels or Hard Mode sent during the end sequence are dropped or crash the client."""
    start = now_ms()
    while now_ms() - start < 120000:
        if is_cinematic():
            Map.SkipCinematic()
            yield from wait(1000)
            continue
        if mission_out() and Player.GetAgentID() != 0:
            break
        yield from wait(500)
    if mission_out():
        log(f"The mission's over -- in map {Map.GetMapID()} after {round((now_ms() - start) / 1000)} s.")
        yield from wait(2000)  # settled in
    else:
        log("Still not out to an outpost 2 min after the mission ended -- going on.", WARNING)
    return True


def mission_await_end(map_id: int, wait_ms: int) -> Gen:
    """Msn_MissionAwaitEnd: up to `wait_ms` for the closing cinematic or the map to change, fighting what comes.
    True once it has; False if we died or it didn't."""
    log(f"Waiting up to {round(wait_ms / 1000)} s for the mission to end.")
    deadline = now_ms() + wait_ms
    while now_ms() < deadline:
        if is_cinematic() or not Map.IsExplorable() or Map.GetMapID() != map_id:
            return True
        if (yield from mission_down()):
            return False
        if fighting():
            yield
        else:
            yield from wait(500)
    return False


def run_mission(name: str, mission: Gen) -> Gen:
    """`name` is $g_s_MsnRunning, kept for the Watchdog resume (not ported yet). Msn_RunMission's wrap round each mission: True once it's completed, after the closing cinematic is
    skipped and we're loaded into the outpost. (Its option setup is the Mission Options tab; its Hard Mode
    infusion check lists no Factions mission; its vanquish reset and GUI title don't apply here.)"""
    done = yield from mission
    if done:
        yield from await_mission_end()
    return bool(done)


def outpost_settled(map_id: int, timeout_ms: int = 30000) -> Gen:
    end = now_ms() + timeout_ms
    while now_ms() < end:
        if Map.GetMapID() == map_id and Map.IsOutpost() and not Map.IsMapLoading() and Map.IsMapReady():
            yield from wait(1000)
            return True
        yield
    return False


def travel_to(map_id: int) -> Gen:
    if Map.GetMapID() == map_id and Map.IsOutpost():
        return True
    Map.Travel(map_id)
    return (yield from outpost_settled(map_id, 60000))


def travel_into(outpost: int, name: str) -> Gen:
    """Msn_TravelInto: travels in fresh (via Embark Beach if already there; entering right after arriving gives 007)."""
    if Map.GetMapID() != outpost and not Map.IsMapUnlocked(outpost):
        log(f"{name}'s outpost (map {outpost}) isn't unlocked on this character -- skipping it.", WARNING)
        return False
    if Map.GetMapID() == outpost or not Map.IsOutpost():
        log(f"Out to Embark Beach first, so the bot travels into {name} itself.")
        if not (yield from travel_to(EMBARK_BEACH)):
            return False
    log(f"Travelling to {name}.")
    if (yield from travel_to(outpost)):
        return True
    log(f"Couldn't travel to {name}.", WARNING)
    return False


def set_mission_mode(hard_mode: bool) -> Gen:
    """Msn_SetMissionMode (mode only; party setup isn't ported)."""
    if hard_mode and not Party.IsHardModeUnlocked():
        log("Hard Mode isn't unlocked -- skipping this mission.", WARNING)
        return False
    if Party.IsHardMode() != hard_mode:
        Party.SetHardMode() if hard_mode else Party.SetNormalMode()
        yield from wait(1000)
    if Party.IsHardMode() != hard_mode:
        log(f"Couldn't set {'Hard' if hard_mode else 'Normal'} Mode -- not party leader?", WARNING)
        return False
    return True


def enter_mission(wait_ms: int = 30000) -> Gen:
    """Msn_EnterMission: Enter Mission, accepting other-campaign characters. True once in.

    GwAu3 re-entered with 0 (= Yes) after 4 s when foreign heroes raised the "another campaign" prompt. From a
    script that prompt never shows and Map.ConfirmEnterChallenge (a different button) can't answer it, so the
    native SkipCampaignPrompt listener answers it instead. It is on only for the entry and restored after, so a
    player's own setting is left as it was."""
    was_enabled = bool(Listeners.SkipCampaignPrompt.IsEnabled())
    if not was_enabled:
        Listeners.SkipCampaignPrompt.Enable()
    try:
        start_map = Map.GetMapID()
        Map.EnterChallenge()
        warned = False
        start = now_ms()
        while not (Map.IsExplorable() and not Map.IsMapLoading()) and now_ms() - start < wait_ms:
            if (not warned and now_ms() - start > 4000 and not Map.IsMapLoading()
                    and Map.GetMapID() == start_map and not Map.IsExplorable()):
                log("Not loading yet -- heroes from another campaign? The campaign prompt listener is accepting them.")
                warned = True
            yield from wait(250)
        return Map.IsExplorable()
    finally:
        if not was_enabled:
            Listeners.SkipCampaignPrompt.Disable()


def leave_mission(outpost: int) -> Gen:
    """Msn_LeaveMission: resign (Return to Outpost before defeat disconnects), else travel out."""
    end = now_ms() + 15000
    while Map.IsMapLoading() and now_ms() < end:
        yield from wait(500)
    if Map.IsExplorable() and not party_wiped():
        log("Resigning to leave the mission.")
        Player.SendChatCommand("resign")
        end = now_ms() + 30000
        while Map.IsExplorable() and not party_wiped() and now_ms() < end:
            yield from wait(500)
    if Map.IsExplorable() and party_wiped():
        Party.ReturnToOutpost()
    end = now_ms() + 30000
    while not (Map.IsOutpost() and not Map.IsMapLoading()) and now_ms() < end:
        yield from wait(500)
    if Map.IsExplorable():
        log("Still in the mission -- travelling out.")
        yield from travel_to(outpost)
    yield from wait(2000)
    return True


# ---------------------------------------------------------------------------
# Heroes
# ---------------------------------------------------------------------------

def form_set(to_x: float, to_y: float, at_x: float | None = None, at_y: float | None = None) -> None:
    """Msn_FormSet: flags the heroes in the Wide arch round us (or the spot), facing (to_x, to_y)."""
    heroes = min(int(Party.GetHeroCount() or 0), 7)
    if heroes < 1:
        log("No heroes in the party -- nothing to flag.", WARNING)
        return
    x, y = player_xy() if at_x is None or at_y is None else (at_x, at_y)
    ref = math.atan2(to_y - y, to_x - x) if distance(x, y, to_x, to_y) > 1 else 0.0
    flagged = 0
    for hero in range(1, heroes + 1):
        slot = hero - 1 if heroes == 7 else _FORM_ORDER[hero - 1]
        angle_deg, radius = _FORM_WIDE[slot]
        angle = ref - math.radians(angle_deg)
        agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero) or 0)
        if agent_id > 0:
            # Through the action queue, which paces the calls (GwAu3 slept 100 ms between heroes);
            # direct same-frame calls to the native flag didn't take.
            GLOBAL_CACHE.Party.Heroes.FlagHero(agent_id, x + radius * math.cos(angle), y + radius * math.sin(angle))
            flagged += 1
    log(f"Heroes fanned out (Wide, {flagged} of {heroes}) at ({x:.0f}, {y:.0f}) facing ({to_x:.0f}, {to_y:.0f}).")
    _fight.formed = True
    _fight.at = (x, y)


def form_clear() -> None:
    """Msn_FormClear (Msn_GcUnflagHeroes): each hero's own flag cancelled, then the party-wide one.
    The party-wide cancel alone leaves per-hero flags standing. Queued, so it can't overtake flags
    still in the queue."""
    # UnflagHero takes the hero's PARTY POSITION (native unflag_hero(hero_index)), unlike FlagHero,
    # which takes the agent id (native flag_hero_agent). The stub's parameter name says agent_id; it isn't.
    for hero in range(1, min(int(Party.GetHeroCount() or 0), 7) + 1):
        GLOBAL_CACHE.Party.Heroes.UnflagHero(hero)
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    if _fight.formed:
        log("Heroes unflagged -- following again.")
    _fight.formed = False
    _fight.unflagged_ms = now_ms()


def form_hold(hold: bool) -> None:
    """Msn_FormHold: keeps the formation up between fights (waves at one spot); False clears it."""
    _fight.held = hold
    if not hold:
        form_clear()


# ---------------------------------------------------------------------------
# Fights: the order GwAu3's Msn_MissionFight keeps
# ---------------------------------------------------------------------------
# Foes within FIGHT_RANGE stop everything else; the heroes fan out facing them (Msn_FormFight); HeroAI fights
# till none are left, plus a quiet window that absorbs COMBAT_ACTIVE flicker; then the formation is cleared
# (unless a hold keeps it) and only then does the caller move again.

FORM_FOES = 1  # $MSN_FORM_FOES: foes this near to form up
FORM_ENGAGE = 600.0  # $MSN_FORM_ENGAGE: ...within this range
FORM_REAIM = 600.0  # $MSN_FORM_REAIM: moved this far from the formation: set again where we are
FIGHT_RELEASE_MS = 1500  # no fight this long before moving again
# After an unflag, hold still this long so the queued unflags reach the game before our moves do. GwAu3's
# unflag blocked 100 ms per hero before the walk went on; here every call shares the 50 ms/action queue.
UNFLAG_SETTLE_MS = 1000
_APPROACH_MS = 1000
# Fight leash ($g_i_MsnLeashR, Msn_MissionFightExit): beyond the radius from the leash spot the fight breaks off
# and we walk back. HeroAI owns targeting, so breaking off means switching its combat off till we're back.
LEASH_TICK_MS = 1000  # the mission's leash callback (its FightTick) runs at most this often
LEASH_SLACK = 150.0  # combat back on only this far inside the radius, so it doesn't flap at the edge
_LEASH_MOVE_MS = 500

Leash = tuple[Point, float]  # (spot, radius)


# Fight lifecycle constants (Missions.au3 / Vanquisher_Globals.au3)
FIGHT_MAX_MS = 120000  # $VANQUISHER_FIGHT_MAX_MS: past this a fight can be given up...
FIGHT_HARD_MAX_MS = 600000  # $VANQUISHER_FIGHT_HARD_MAX_MS: ...and past this it is, even if foes still lose health
FIGHT_PROGRESS_MS = 20000  # $VANQUISHER_FIGHT_PROGRESS_MS: how often a long fight checks the foes' health
FIGHT_LEASH = 500.0  # $VANQUISHER_FIGHT_LEASH: back to the fight's anchor once over range + this from it
PARTY_NEAR = 1200.0  # $MSN_PARTY_NEAR: half the living heroes this near: the party's with us
FORM_FOLLOW_MS = 2000  # $MSN_FORM_FOLLOW_MS: mid-fight re-forming round us at most this often
GIVE_UP_MARGIN = 300.0  # Msn_GiveUpFoes: foes within range + this are given up on
_BACK_MS = 30000  # MoveTo's own give-up time for the walk back to the anchor
_BACK_NEAR = 100.0


class _FightState:
    def __init__(self) -> None:
        self.formations = False  # $g_b_MsnFormations: a mission's choice (Msn_MissionStart: off)
        self.form_range = 0.0  # $g_i_MsnFormRange: foe range for the first flagging (0: FORM_ENGAGE)
        self.formed = False
        self.held = False
        self.on_us = False  # $g_b_MsnFormOnUs: the formation was set round us by a fight, not at a mission's spot
        self.at: Point = (0.0, 0.0)
        self.last_fight_ms = 0
        self.last_approach_ms = 0
        self.unflagged_ms = 0
        # One fight (a Msn_MissionFight call)
        self.active = False
        self.rng = FIGHT_RANGE
        self.anchor: Point = (0.0, 0.0)
        self.start_ms = 0
        self.progress_ms = 0  # $g_h_Vanquisher_FightProgress (0: not checked yet)
        self.foe_hp = 0.0
        self.last_follow_ms = 0
        self.back_since = 0  # walking back to the anchor (Msn_BackToParty) since, or 0
        self.gave_up: set[int] = set()  # $g_s_MsnGaveUpFoes
        self.at_label = ""  # $g_s_MsnMAt
        self.fought_label: str | None = None  # $g_s_MsnMFought
        # Leash
        self.leash_fn: Callable[[], Leash | None] | None = None
        self.leash: Leash | None = None
        self.leash_tick_ms = 0
        self.last_leash_move_ms = 0
        self.combat_off = False
        self.looting_off = False
        self.res_scroll_none = False  # $g_b_MsnResScrollNone
        self.res_scroll_ms = 0  # $g_h_MsnResScroll
        self.res_pausing = False  # $g_b_MsnResPausing
        self.res_scrolls_held = -1  # scrolls in the bags at the last look: a drop is HeroAI reading one


_fight = _FightState()


def _blackboard() -> dict[str, object] | None:
    return _current_node.blackboard if _current_node is not None else None


def _set_combat(enabled: bool) -> None:
    """Asks BottingTree's headless HeroAI to fight or not (applied on its next tick)."""
    bb = _blackboard()
    if bb is not None:
        bb["combat_enabled_request"] = enabled
    _fight.combat_off = not enabled


def _set_looting(enabled: bool) -> None:
    """Looting off only for fights with a short range (Msn_MissionFight loots only at full range); only turned
    back on if we turned it off, so a user's own 'looting off' stays off."""
    bb = _blackboard()
    if bb is None or enabled == (not _fight.looting_off):
        return
    if not enabled and not bool(bb.get("looting_enabled", True)):
        return  # already off by the user
    bb["looting_enabled_request"] = enabled
    _fight.looting_off = not enabled


def _looting() -> bool:
    bb = _blackboard()
    return bool(bb.get("LOOTING_ACTIVE", False)) if bb is not None else False


def reset_fight_state() -> None:
    """Msn_MissionStart's resets: a fresh fight state for a new mission go."""
    global _fight
    looting_off = _fight.looting_off
    _fight = _FightState()
    _fight.looting_off = looting_off
    _set_combat(True)
    _set_looting(True)


def set_at(label: str) -> None:
    """$g_s_MsnMAt: where we are, for the fight log ('Fighting N foes near <label>.')."""
    _fight.at_label = label


def set_formations(on: bool, form_range: float = 0.0) -> None:
    """A mission's $g_b_MsnFormations and $g_i_MsnFormRange: heroes fanned out in fights, first flagged once a
    foe is within `form_range` (0: FORM_ENGAGE; too far leaves the heroes behind the group). Set after
    reset_fight_state, which turns them off."""
    _fight.formations = on
    _fight.form_range = form_range


def set_leash(fn: Callable[[], Leash | None] | None) -> None:
    """The mission's leash: `fn` (a port of its $g_s_MsnFightTick) returns (spot, radius), or None for no leash."""
    _fight.leash_fn = fn
    _fight.leash = None
    _fight.leash_tick_ms = 0
    if fn is None and _fight.combat_off:
        _set_combat(True)


def _update_leash(now: int) -> None:
    if _fight.leash_fn is None:
        _fight.leash = None
        return
    if now - _fight.leash_tick_ms >= LEASH_TICK_MS:
        _fight.leash_tick_ms = now
        _fight.leash = _fight.leash_fn()


def _leashed_back(now: int) -> bool:
    """True while we're beyond the leash (or walking back inside its slack): combat off, back to the spot."""
    if _fight.leash is None:
        if _fight.combat_off:
            _set_combat(True)
        return False
    (lx, ly), radius = _fight.leash
    d = dist_to(lx, ly)
    if d > radius or (_fight.combat_off and d > radius - LEASH_SLACK):
        if not _fight.combat_off:
            log(f"{round(d)} from the leash spot (limit {round(radius)}) -- breaking off the fight and going back.")
            _set_combat(False)
        if now - _fight.last_leash_move_ms >= _LEASH_MOVE_MS:
            move(lx, ly)
            _fight.last_leash_move_ms = now
        return True
    if _fight.combat_off:
        log("Back within the leash -- fighting again.")
        _set_combat(True)
    return False


def _form_fight(rng: float) -> None:
    """Msn_FormFight: heroes fanned out round us facing the foes in range, unless already formed near here."""
    if _fight.formed and (_fight.held or dist_to(*_fight.at) <= FORM_REAIM):
        return
    px, py = player_xy()
    first = _fight.form_range if _fight.form_range > 0 else FORM_ENGAGE
    if not _fight.formed and foes_near(px, py, min(first, rng)) < FORM_FOES:
        return
    xs: list[float] = []
    ys: list[float] = []
    for aid in _living_foes():
        ax, ay = agent_xy(aid)
        if distance(px, py, ax, ay) <= rng:
            xs.append(ax)
            ys.append(ay)
    if xs:
        form_set(sum(xs) / len(xs), sum(ys) / len(ys))
        _fight.on_us = True


def _form_follow(now: int) -> None:
    """Msn_FormFollow: mid-fight, re-flag round us once we've moved on, so heroes aren't left behind. Not for a
    mission's spot or a hold; every FORM_FOLLOW_MS at most."""
    if _fight.held or (_fight.formed and not _fight.on_us):
        return
    if _fight.last_follow_ms and now - _fight.last_follow_ms < FORM_FOLLOW_MS:
        return
    _fight.last_follow_ms = now
    _form_fight(_fight.rng)


def foes_to_fight(rng: float) -> int:
    """Msn_FoesToFight: foes in range, minus given-up ones."""
    px, py = player_xy()
    return sum(1 for aid in _living_foes()
               if aid not in _fight.gave_up and distance(px, py, *agent_xy(aid)) <= rng)


def _foe_acting(rng: float) -> bool:
    """Msn_FoeActing: a foe in range attacking or casting: the fight is real even if healing keeps them topped up."""
    px, py = player_xy()
    for aid in _living_foes():
        if distance(px, py, *agent_xy(aid)) <= rng and (Agent.IsAttacking(aid) or Agent.IsCasting(aid)):
            return True
    return False


def _foe_hp_in_range(rng: float) -> float:
    """_Vanquisher_FoeHPInRange(range, walkable): total health of the foes in range. The walkable filter needs the
    Pathfinder plugin, which LegendaryGuardian leaves off by default (_Vanquisher_FoeWalkable is then True)."""
    px, py = player_xy()
    return sum(float(Agent.GetHealth(aid) or 0.0) for aid in _living_foes()
               if distance(px, py, *agent_xy(aid)) <= rng)


def _fight_still_progressing(now: int) -> bool:
    """_Vanquisher_FightStillProgressing: past the normal length, True while the foes keep losing health."""
    if now - _fight.start_ms > FIGHT_HARD_MAX_MS:
        return False
    if _fight.progress_ms and now - _fight.progress_ms < FIGHT_PROGRESS_MS:
        return True
    hp = _foe_hp_in_range(_fight.rng)
    first = _fight.progress_ms == 0
    progress = hp > 0 and (first or hp < _fight.foe_hp - 0.01)
    if first and hp > 0:
        log("Long fight -- carrying on while the foes are still losing health.")
    _fight.foe_hp = hp
    _fight.progress_ms = now
    return progress


def _give_up(rng: float) -> None:
    """Msn_GiveUpFoes: foes within range + GIVE_UP_MARGIN aren't stopped for again by a walk."""
    px, py = player_xy()
    for aid in _living_foes():
        if distance(px, py, *agent_xy(aid)) <= rng + GIVE_UP_MARGIN:
            _fight.gave_up.add(int(aid))


def heroes_with_us() -> bool:
    """Msn_HeroesWithUs: at least half the living heroes within PARTY_NEAR (no heroes: False)."""
    alive = near = 0
    for hero in range(1, int(Party.GetHeroCount() or 0) + 1):
        agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero) or 0)
        if agent_id == 0 or is_dead(agent_id):
            continue
        alive += 1
        if dist_to(*agent_xy(agent_id)) <= PARTY_NEAR:
            near += 1
    return alive > 0 and near * 2 >= alive


def _start_fight(rng: float, anchor: Point | None, foes: int, now: int) -> None:
    """The top of Msn_MissionFight: the log line once per place, the fight's timers, the first formation."""
    px, py = player_xy()
    if _fight.fought_label != _fight.at_label:
        where = _fight.at_label or f"({px:.0f}, {py:.0f})"
        log(f"Fighting {foes} foe{'s' if foes != 1 else ''} near {where}.")
        _fight.fought_label = _fight.at_label
    _fight.active = True
    _fight.rng = rng
    _fight.anchor = anchor if anchor is not None else (px, py)
    _fight.start_ms = now
    _fight.progress_ms = 0
    _fight.foe_hp = 0.0
    _fight.back_since = 0
    _fight.last_follow_ms = 0
    _set_looting(rng >= FIGHT_RANGE)
    if _fight.formations:
        _form_fight(rng)


def _end_fight() -> None:
    _fight.active = False
    if _fight.combat_off:
        _set_combat(True)  # fight over: HeroAI back on for the next one


def fighting(rng: float = FIGHT_RANGE, anchor: Point | None = None, skip_given_up: bool = False) -> bool:
    """Where a GwAu3 loop calls Msn_MissionFight(anchor, rng). True while the fight (or its aftermath: walking
    back to the party, looting) is on; the caller yields and issues no movement of its own. `skip_given_up`
    is the walk's Msn_FoesToFight count: foes given up on don't stop it again (other loops count all foes)."""
    now = now_ms()
    _update_leash(now)
    px, py = player_xy()
    foes = foes_to_fight(rng) if skip_given_up else foes_near(px, py, rng)
    engaged = foes > 0 or (in_combat() and not (skip_given_up and _fight.gave_up))
    if engaged:
        _fight.back_since = 0
        if not _fight.active:
            _start_fight(rng, anchor, foes, now)
        _fight.last_fight_ms = now
        # Msn_MissionFightExit's order: fight tick (the leash spot), give-up, form follow, leash
        if (now - _fight.start_ms > FIGHT_MAX_MS and not _fight_still_progressing(now)
                and not _foe_acting(_fight.rng)):
            log(f"Giving the fight up after {round((now - _fight.start_ms) / 1000)} s: the foes in range aren't "
                f"losing health (out of reach).", WARNING)
            _give_up(_fight.rng)
            _end_fight()
            _fight.last_fight_ms = 0  # no release wait: the walk goes straight on
            return False if skip_given_up else True
        if _fight.formations:
            _form_follow(now)
        if _leashed_back(now):
            return True
        # Foes in our fight range but outside HeroAI's aggro scan (Earshot): close in so HeroAI takes them on,
        # as GwAu3's UAI_Fight did for anything in range
        if not in_combat() and foes > 0 and now - _fight.last_approach_ms >= _APPROACH_MS:
            foe = nearest_foe(px, py, rng)
            if foe and skip_given_up and foe in _fight.gave_up:
                foe = 0
            # Never step after a foe outside the leash: that is the chase the leash exists to stop
            if foe and _fight.leash is not None:
                (lx, ly), radius = _fight.leash
                if distance(lx, ly, *agent_xy(foe)) > radius:
                    foe = 0
            if foe:
                move(*agent_xy(foe))
                _fight.last_approach_ms = now
        return True
    if now - _fight.last_fight_ms < FIGHT_RELEASE_MS:
        return True  # COMBAT_ACTIVE flickers between targets: not over yet
    if not _fight.active:
        return False
    # After UAI_Fight in Msn_MissionFight: back to the party, formation cleared, loot
    if _fight.combat_off:
        _set_combat(True)
    if _fight.back_since or not heroes_with_us():  # Msn_BackToParty ($g_b_MsnFormFollow is always on here)
        ax, ay = _fight.anchor
        d = dist_to(ax, ay)
        if not _fight.back_since and d > _fight.rng + FIGHT_LEASH:
            log(f"The fight pulled us {round(d)} from where it started -- back to the party.")
            _fight.back_since = now
        if _fight.back_since:
            if d > _BACK_NEAR and now - _fight.back_since < _BACK_MS:
                if now - _fight.last_leash_move_ms >= _LEASH_MOVE_MS:
                    move(ax, ay)
                    _fight.last_leash_move_ms = now
                return True
            _fight.back_since = 0
    if _fight.formed and not _fight.held:
        form_clear()
    # PickUpLoot: HeroAI does the picking up; nothing moves till it's done (not after a short-range fight)
    if _fight.rng >= FIGHT_RANGE and _looting():
        return True
    _end_fight()
    return False


def looting() -> bool:
    """HeroAI picking up loot outside a fight: callers hold still for it, as PickUpLoot blocked GwAu3's loops."""
    return _looting()


# ---------------------------------------------------------------------------
# Scroll of Resurrection (Msn_ResScroll)
# ---------------------------------------------------------------------------

RES_SCROLL_MODEL = 26501  # $GC_I_MODELID_SCROLL_OF_RESURRECTION
RES_SCROLL_EVERY_MS = 5000  # $MSN_RES_SCROLL_EVERY_MS
RES_SCROLL_EARSHOT = 900.0  # $MSN_RES_SCROLL_EARSHOT: just inside earshot (~1000)
RES_SCROLL_PAUSE_MS = 20000  # $MSN_RES_SCROLL_PAUSE_MS: after a scroll: energy back, the raised raise the rest
# Read only while fewer foes than this are within FIGHT_RANGE. GwAu3 waited for none; changed by the user: a party
# is overrun when groups gang up, and with three or fewer foes on it, it can take the raise.
RES_SCROLL_FOE_LIMIT = 4
# $RezSkillIDs (GwAu3_AddOns.au3) and $VanquisherPlayerRezSkillIDs
REZ_SKILLS = frozenset((2, 268, 304, 305, 306, 314, 315, 791, 963, 1128, 1222, 1263, 1481, 1592, 1778))
PLAYER_REZ_SKILLS = frozenset((791, 2))


def _party_others() -> list[int]:
    """Agent ids of the heroes then henchmen (Party_GetMyPartyHeroInfo / Party_GetMyPartyHenchmanInfo)."""
    ids: list[int] = []
    for hero in range(1, int(Party.GetHeroCount() or 0) + 1):
        ids.append(int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero) or 0))
    for hench in Party.GetHenchmen() or []:
        ids.append(int(getattr(hench, "agent_id", 0) or 0))
    return ids


def _count_dead() -> int:
    """_Vanquisher_CountDeadPartyMembers (nobody's dead in an outpost)."""
    if not Map.IsExplorable():
        return 0
    return int(player_dead()) + sum(1 for aid in _party_others() if aid and is_dead(aid))


def _nearest_dead() -> int:
    """_Vanquisher_GetNearestDeadPartyMember: -2 if we're dead, else the nearest dead hero/henchman, or 0."""
    if player_dead():
        return -2
    best, best_d = 0, 1e12
    for aid in _party_others():
        if aid and is_dead(aid):
            d = dist_to(*agent_xy(aid))
            if d < best_d:
                best, best_d = aid, d
    return best


def _res_skill_standing() -> bool:
    """Msn_ResSkillStanding: we or a living hero carry a resurrection skill (recharged or not)."""
    if not player_dead():
        for slot in range(1, 9):
            skill = int(SkillBar.GetSkillIDBySlot(slot) or 0)
            if skill in REZ_SKILLS or skill in PLAYER_REZ_SKILLS:
                return True
    for hero in range(1, int(Party.GetHeroCount() or 0) + 1):
        agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero) or 0)
        if agent_id == 0 or is_dead(agent_id):
            continue
        for hero_skill in SkillBar.GetHeroSkillbar(hero) or []:
            if int(getattr(getattr(hero_skill, "id", None), "id", 0) or 0) in REZ_SKILLS:
                return True
    return False


RES_SCROLL_READ_WAIT_MS = 4000  # HeroAI looks every 1.5 s and needs its 0.5 s aftercast: two looks and change


def _res_scrolls_held() -> int:
    return int(GLOBAL_CACHE.Inventory.GetModelCount(RES_SCROLL_MODEL) or 0)


def _res_scroll_read() -> bool:
    """True once since the last look if the scroll count dropped (HeroAI read one)."""
    held = _res_scrolls_held()
    read = 0 <= held < _fight.res_scrolls_held
    _fight.res_scrolls_held = held
    return read


def _res_scroll_hold() -> Gen:
    """Msn_ResScroll after a scroll: a 20 s pause fighting only what comes."""
    log(f"After the scroll: {_count_dead()} still dead -- holding {RES_SCROLL_PAUSE_MS // 1000} s for energy and "
        f"for heroes with a res skill to raise anyone still down.")
    pause = now_ms()
    _fight.res_pausing = True
    try:
        while now_ms() - pause < RES_SCROLL_PAUSE_MS:
            if (yield from mission_down()) or not Map.IsExplorable():
                break
            if is_cinematic():
                yield from skip_cinematic()
            if fighting():
                yield
            else:
                yield from wait(500)
    finally:
        _fight.res_pausing = False
    return True


def res_scroll() -> Gen:
    """Msn_ResScroll (missions only, if the option's on): anyone in the party dead, fewer than RES_SCROLL_FOE_LIMIT
    foes near (GwAu3: none), nobody standing with a res skill. Walks into earshot of the nearest dead one first,
    then a 20 s pause fighting only what comes.

    HeroAI reads the scroll (`HeroAI/resurrection_scroll.py`, which the widget leases to skip while a living
    member has a res skill and to wait while RES_SCROLL_FOE_LIMIT or more foes are within FIGHT_RANGE); this keeps
    the walk into earshot, which HeroAI doesn't do, and the 20 s hold after any scroll it reads."""
    from . import consumables

    if not consumables.current_options().res_scrolls or _fight.res_pausing:
        return False
    if _res_scroll_read():
        return (yield from _res_scroll_hold())
    if _fight.res_scroll_none:
        return False
    now = now_ms()
    if _fight.res_scroll_ms and now - _fight.res_scroll_ms < RES_SCROLL_EVERY_MS:
        return False
    _fight.res_scroll_ms = now
    if not Map.IsExplorable() or player_dead():
        return False
    party = 1 + int(Party.GetHeroCount() or 0) + len(Party.GetHenchmen() or [])
    dead = _count_dead()
    if dead == 0 or _res_skill_standing():
        return False
    if foes_near(*player_xy(), FIGHT_RANGE) >= RES_SCROLL_FOE_LIMIT:
        return False
    if not GLOBAL_CACHE.Inventory.GetFirstModelID(RES_SCROLL_MODEL):
        log(f"{dead} of {party} dead and no one standing to resurrect them, but there's no Scroll of "
            f"Resurrection in bags 1-4.", WARNING)
        _fight.res_scroll_none = True
        return False
    near = _nearest_dead()
    start = now_ms()
    while near > 0 and dist_to(*agent_xy(near)) > RES_SCROLL_EARSHOT and now_ms() - start < 15000:
        if (yield from mission_down()) or foes_near(*player_xy(), FIGHT_RANGE) >= RES_SCROLL_FOE_LIMIT:
            return False
        move(*agent_xy(near))
        yield from wait(250)
    # It only raises those within earshot: not read unless one is
    if near > 0 and dist_to(*agent_xy(near)) > RES_SCROLL_EARSHOT:
        log(f"{dead} of {party} dead, the nearest {round(dist_to(*agent_xy(near)))} away and we couldn't get to "
            f"them -- keeping the Scroll of Resurrection.", WARNING)
        return False
    log(f"{dead} of {party} dead and no one standing has a resurrection skill -- reading a Scroll of Resurrection.")
    start = now_ms()
    while now_ms() - start < RES_SCROLL_READ_WAIT_MS:
        if (yield from mission_down()) or party_wiped():
            return False
        if _res_scroll_read():
            yield from wait(1500)  # Msn_ResScroll's 1500 after the read
            return (yield from _res_scroll_hold())
        yield from wait(250)
    log("HeroAI didn't read the Scroll of Resurrection -- is its resurrection scroll option on?", WARNING)
    return False


def mission_consumables() -> Gen:
    """Msn_MissionConsumables: the res scroll. The consumables themselves (_Vanquisher_ApplyConsumables) are the
    library upkeep services consumables.configure puts on the tree."""
    yield from res_scroll()
    return True


# ---------------------------------------------------------------------------
# Talking, walking
# ---------------------------------------------------------------------------

def walk_up_to(x: float, y: float, attempt: int = 1) -> Gen:
    """Msn_WalkUpTo: to within WALKUP_NEAR (20 s max); stuck 1 s: sidestep, alternating sides, wider each try."""
    start = now_ms()
    still_since = now_ms()
    side = 1
    last_x, last_y = player_xy()
    while now_ms() - start < 20000:
        if dist_to(x, y) <= WALKUP_NEAR:
            return True
        move(x, y)
        yield from wait(300)
        if dist_to(last_x, last_y) > 30:
            still_since = now_ms()
            last_x, last_y = player_xy()
        elif now_ms() - still_since > 1000:
            dx, dy = x - last_x, y - last_y
            length = math.hypot(dx, dy)
            if length < 1:
                return True
            off = (150 + 100 * attempt) * side
            move(last_x - dy / length * off, last_y + dx / length * off)
            yield from wait(1000)
            side = -side
            still_since = now_ms()
            last_x, last_y = player_xy()
    return False


def _talk_once(model: int, x: float, y: float, who: str) -> Gen:
    agent = find_npc(model, x, y)
    end = now_ms() + 60000
    while agent == 0 and now_ms() < end:
        if dist_to(x, y) > 200:
            move(x, y)
        yield from wait(500)
        agent = find_npc(model, x, y)
    if agent == 0:
        log(f"Can't see {who} (npc {model}).", WARNING)
        return False
    Player.Interact(agent, False)
    ax, ay = agent_xy(agent)
    limit = 15000 + dist_to(ax, ay) * 7
    start = now_ms()
    moved_at = now_ms()
    last_x, last_y = player_xy()
    stuck = 0
    while dist_to(*agent_xy(agent)) > TALK_RANGE and now_ms() - start < limit:
        yield from wait(250)
        if now_ms() - moved_at > 3000:
            if dist_to(last_x, last_y) < 40:
                if dist_to(*agent_xy(agent)) <= TALK_NEAR:
                    yield from wait(750)
                    return True
                stuck += 1
                if stuck % 2 == 1:
                    move(*agent_xy(agent))
                else:
                    Player.Interact(agent, False)
            last_x, last_y = player_xy()
            moved_at = now_ms()
    yield from wait(750)
    return dist_to(*agent_xy(agent)) <= TALK_RANGE


def talk_to_npc(model: int, x: float, y: float, who: str) -> Gen:
    """Msn_TalkToNpc: each failed try walks right up to them and asks again."""
    for attempt in range(1, TALK_TRIES + 1):
        if (yield from _talk_once(model, x, y, who)):
            return True
        if (yield from mission_down()):
            return False
        if attempt == TALK_TRIES:
            break
        log(f"Didn't reach {who} (try {attempt} of {TALK_TRIES}) -- walking up to them and asking again.")
        agent = find_npc(model, x, y)
        tx, ty = agent_xy(agent) if agent else (x, y)
        yield from walk_up_to(tx, ty, attempt)
    log(f"Couldn't talk to {who} after {TALK_TRIES} tries.", WARNING)
    return False


UNSTICK_TRIES = 4  # $MSN_M_UNSTICK_TRIES
NO_PROGRESS_MS = 5 * 60000  # $MSN_M_NO_PROGRESS_MS: no waypoint reached this long (fights excluded): stuck
AHEAD = 4  # $MSN_M_AHEAD


def step_to(x: float, y: float) -> Gen:
    """Msn_MissionStepTo: short move, until there, stopped, or 4 s."""
    start = now_ms()
    last_x, last_y = player_xy()
    move(x, y)
    while now_ms() - start < 4000:
        yield from wait(500)
        if dist_to(x, y) < 100:
            return True
        if dist_to(last_x, last_y) < 20 and now_ms() - start > 1000:
            return True
        last_x, last_y = player_xy()
        move(x, y)
    return True


def unstick(path: Sequence[Point], prev: int, x: float, y: float, attempt: int, where: str) -> Gen:
    """Msn_MissionUnstick: try 1 backs off toward the previous point (or away from the target),
    2 and 3 also sidestep left/right, 4 backs off further."""
    my_x, my_y = player_xy()
    bx, by = my_x - x, my_y - y
    if 0 <= prev < len(path) and distance(path[prev][0], path[prev][1], my_x, my_y) > 100:
        bx, by = path[prev][0] - my_x, path[prev][1] - my_y
    length = math.hypot(bx, by)
    if length < 1:
        return True
    bx, by = bx / length, by / length
    ways = ("", "backing off", "backing off to the left", "backing off to the right", "backing well off")
    log(f"Not moving, {round(dist_to(x, y))} short of {where} at ({round(my_x)}, {round(my_y)}) -- "
        f"{ways[attempt]} and trying again ({attempt} of {UNSTICK_TRIES}).")
    back = 1000 if attempt == 4 else 450
    yield from step_to(my_x + bx * back, my_y + by * back)
    if attempt in (2, 3):
        side = 500 if attempt == 2 else -500
        px, py = player_xy()
        yield from step_to(px + by * side, py - bx * side)
    return True


def ahead(path: Sequence[Point], idx: int, last: int, step: int = 1) -> int:
    """Msn_MissionAhead: after a fight, the nearest point up to AHEAD past `idx` that's nearer than it, else `idx`.
    Stops where the route doubles back, so out-and-back spurs aren't skipped."""
    best_d = dist_to(*path[idx])
    best = idx
    route = 0.0
    for k in range(1, AHEAD + 1):
        pt = idx + k * step
        if (step == 1 and pt > last) or (step == -1 and pt < last):
            break
        route += distance(*path[pt - step], *path[pt])
        if route > distance(*path[idx], *path[pt]) * 1.5 + 200:
            break
        d = dist_to(*path[pt])
        if d < best_d:
            best, best_d = pt, d
    return best


def mission_walk(
    path: Sequence[Point],
    first: int,
    last: int,
    name: str,
    map_id: int,
    at_point: Callable[[], Gen] | None = None,
    aggro: float = FIGHT_RANGE,
) -> Gen:
    """Msn_MissionWalk: walks path[first..last]; HeroAI fights on the way.

    A blocked point is retried from different angles (unstick) before being skipped; the walk gives
    up only after NO_PROGRESS_MS without reaching any point. A fight that carries us past the target
    resumes from the nearer point ahead. `aggro`: the foe stop range; a small one runs through
    spawning areas, without loot. After each point: the mission's consumables (Msn_MissionConsumables),
    a chest opened if the option's on (not with a short aggro range), then `at_point`; False from it stops the walk. False if dead, out of the map, stuck, or `at_point` failed.
    """
    progress_at = now_ms()  # since a point was last reached, or a fight
    step = 1 if last >= first else -1  # a path can be walked backwards
    idx = first
    while (idx <= last) if step == 1 else (idx >= last):
        x, y = path[idx]
        where = f"{name} waypoint {idx + 1}"
        set_at(where)
        log(f"{where} ({x:.0f}, {y:.0f})")
        limit = max(60000.0, dist_to(x, y) * 10)
        point_at = stuck_at = now_ms()
        last_x, last_y = player_xy()
        tries = 0
        moving_still = 0
        last_move = 0
        was_fighting = False
        next_idx = idx + step
        skipped = False
        while True:
            if (yield from mission_down()):
                return False
            if Map.GetMapID() != map_id or not Map.IsExplorable():
                return False
            if now_ms() - progress_at > NO_PROGRESS_MS:
                log(f"Stuck: no waypoint reached in {NO_PROGRESS_MS // 60000} min, "
                    f"{round(dist_to(x, y))} short of {where}.", WARNING)
                return False
            if now_ms() - point_at > limit:
                log(f"Couldn't reach {where} in {round(limit / 1000)} s ({round(dist_to(x, y))} short) "
                    f"-- going on to the next one.", WARNING)
                break
            if is_cinematic():
                yield from skip_cinematic()
                point_at = stuck_at = now_ms()
                continue
            if fighting(aggro, skip_given_up=True) or looting():
                was_fighting = True
                point_at = stuck_at = progress_at = now_ms()
                last_x, last_y = player_xy()
                yield
                continue
            if was_fighting:
                was_fighting = False
                on = ahead(path, idx, last, step)
                if on != idx:
                    log(f"The fight took us past {where} -- on from waypoint {on + 1}.")
                    next_idx = on
                    skipped = True
                    break
            if dist_to(x, y) < 150:
                progress_at = now_ms()
                break
            if _fight.formed or _fight.held:
                form_hold(False)  # heroes follow again
            if now_ms() - _fight.unflagged_ms < UNFLAG_SETTLE_MS:
                yield
                continue
            if now_ms() - last_move >= 500:
                move(x, y)
                last_move = now_ms()
            yield
            if now_ms() - stuck_at > 3000:  # hardly moved in 3 s
                still = dist_to(last_x, last_y) < 40
                # Position can read stale while the game has us moving: not stuck, unless it happens 3 times running
                if still and Agent.IsMoving(Player.GetAgentID()):
                    moving_still += 1
                    if moving_still == 1:
                        px, py = player_xy()
                        log(f"Our position reads ({px:.0f}, {py:.0f}) and hasn't changed in 3 s, but the game has "
                            f"us moving -- not taken as stuck.")
                    if moving_still < 3:
                        still = False
                else:
                    moving_still = 0
                if still:
                    if tries >= UNSTICK_TRIES:
                        log(f"Still blocked {round(dist_to(x, y))} short of {where} after {tries} tries "
                            f"-- going on to the next one.", WARNING)
                        break
                    tries += 1
                    yield from unstick(path, idx - step, x, y, tries, where)
                last_x, last_y = player_xy()
                stuck_at = now_ms()
        idx = next_idx
        if skipped:
            continue
        yield from mission_consumables()
        if aggro >= FIGHT_RANGE:
            from . import consumables

            if (yield from consumables.check_for_chest()):
                log(f"Opened a chest by {where}.")
        if at_point is not None and not (yield from at_point()):
            return False
    return True
