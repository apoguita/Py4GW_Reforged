"""Vizunah Square (map 215), ported from GwAu3 ZaishenRunner `Missions/VizunahSquare.au3`.

Mhenlo and Togo must both survive; no bonus, rewards by time.
From the Foreign Quarter (292):
- At the gate Mhenlo has the guard open it ("Find Togo" comes up); he leads round the west to the square.
- Square: cinematic with Togo, Afflicted waves; "Travel with Mhenlo and Togo" ~3 min in, then Togo leads on.
- A stopped Togo is waited for, foes round him killed, and he's talked to.
- West end: "Defeat Shiro's Construct"; the last one dead ends the mission.
From the Local Quarter (291), when the Foreign Quarter isn't unlocked:
- Start by Togo in the south behind a gate (~85 s shut); Togo sets off north, we go to the square,
  hold till Mhenlo's party arrives, then as above.

Each GwAu3 loop is one BT node (``L.loop``); the walks, fights, leash, hero formations and
services are shared (``apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py`` and ``apps/py4gw/widgets/campaigns/_shared/missions``). Not ported:
reconnect resume (Msn_Step).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.steps.behaviour_trees import loops as L
from py4gw.engine.bot_building.steps.behaviour_trees.loops import FAILURE
from py4gw.engine.bot_building.steps.behaviour_trees.loops import RUNNING
from py4gw.engine.bot_building.steps.behaviour_trees.loops import SUCCESS
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Child
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Fight
from py4gw.engine.bot_building.steps.behaviour_trees.loops import Point
from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
from py4gw.engine.game.Map import Map
from py4gw.engine.systems.system_settings.heroes_and_pets.heroes_and_pets import Formation
from py4gw.widgets.campaigns._shared.missions import consumables
from py4gw.widgets.campaigns._shared.missions import flow as M
from py4gw.widgets.campaigns._shared.missions.tooltip import MissionNotes

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree

NAME = "Vizunah Square"  # What the mission list calls it.

# The widget's tooltip; GwAu3's Notes.ini entry is the Tested line (it had Hard Mode: 2 runs, Normal Mode: not yet)
NOTES = MissionNotes(
    description=(
        "Plays the Vizunah Square mission with BottingTree and HeroAI: through the gate with Mhenlo, the "
        "Afflicted waves in the square, then Togo's escort past the door and the ground beyond to Shiro's "
        "Construct. Tries again from the outpost if a go fails."
    ),
    requirements=(
        "Vizunah Square unlocked: Foreign Quarter, or Local Quarter for Canthan characters. The bot travels there.",
        "Your party set up before Start (heroes and builds); team setup isn't ported yet.",
        "Hard Mode unlocked on the character to tick Hard Mode.",
    ),
    notes=(
        "Consets are recommended for Hard Mode (Mission Options > Consumables).",
        "Mhenlo and Togo must both survive; if either dies the go fails.",
        "No bonus objective: the reward goes by completion time.",
        "Heroes from another campaign are accepted at entry.",
        "Doesn't resume after a disconnect.",
    ),
    status=(
        "Normal Mode: completed.",
        "Hard Mode: completed, consets on.",
    ),
)

OUTPOST = 292  # the Foreign Quarter
LOCAL = 291  # the Local Quarter
MAP = 215
ATTEMPTS = 2
ENTER_MS = 90000  # two-party countdown (up to 60 s) plus the load
MHENLO, TOGO = 3172, 3171  # npc models (PlayerNumber)
FIND_TOGO = 483  # objective "Find Togo in Vizunah Square": up once the gate's open
TRAVEL = 484  # objective "Travel with Mhenlo and Togo": up once the square's held

LOCAL_GATE: Point = (-3507, -11272)
TOGO_START: Point = (-3469, -11675)
LOCAL_GATE_MS = 180000
GATE: Point = (-4434, 3195)
GATE_MS = 180000
SQUARE: Point = (-4203, -6677)
FACE: Point = (-4607, -7639)  # where the waves come from
SQUARE_MS = 6 * 60000
END: Point = (162, -17307)  # Shiro's Construct
END_MS = 5 * 60000
END_AWAIT_MS = 60000
LEAD = 700  # an escort this far behind (and behind on the way): waited for
CLOSE = 350  # till this near
GUARD_RANGE = 1200  # foes this near an escort: gone back to and fought by them
GUARD_MS = 180000
WAIT_MS = 120000
STILL_MS = 8000  # Togo stood this long: foes round him killed, then talked to
TOGO_TALKS = 4
GATE_FOES = 2500  # at the gate: foes this near gone after
# Fights kept by the escorts and the heroes, foes let come (not chased): FightLeashService
ESCORT_LEASH = 900  # on the walks: a fight no further than this from Mhenlo (then Togo)
HOLD_LEASH = 700  # at the square and holds: no further than this from the hold, where the heroes are pinned
REPIN_MS = 20000
REPIN_MIN_MS = 3000  # flags share the action queue with movement and HeroAI: not more often than this
CINEMATIC_SETTLE_MS = 1000  # after a cinematic (it drops the flags), then re-pinned
STRAGGLER_MS = 20000
STRAGGLERS, WAVES_OVER_MS = 3, 30000
PIN_MOVED = 300
STRAGGLER_FIGHT_MS = 90000
BACK_MS = 20000
DOOR_HOLD: Point = (7023, -118)
DOOR_FACE: Point = (8023, -118)  # east
DOOR_AT = 33  # Togo route point by the door hold
DOOR_TOGO_GONE = 35
DOOR_HUNT_MS = 10000
DOOR_QUIET_MS = 60000
DOOR_MS = 8 * 60000
GROUND: Point = (9770, -10160)
GROUND_FACE: Point = (8770, -10160)  # west
GROUND_AT = 66
GROUND_TOGO_GONE = 69

TO_GATE: list[Point] = [(-4737, 3903), (-4598, 3281), (-4434, 3195)]
TO_SQUARE: list[Point] = [
    (-4262, 2846), (-3912, 2330), (-3631, 1916), (-3280, 1399), (-2930, 883), (-2530, 465), (-2291, -131),
    (-2509, -767), (-2782, -1375), (-3027, -1919), (-3232, -2376), (-3472, -2909), (-4005, -2908), (-4651, -2906),
    (-5151, -2905), (-5771, -2904), (-6339, -3224), (-6882, -3608), (-7269, -3980), (-7681, -4501), (-8095, -5023),
    (-8508, -5545), (-8919, -6065), (-9300, -6559), (-9636, -7118), (-9824, -7729), (-9675, -8309), (-9512, -8947),
    (-9346, -9592), (-8973, -10116), (-8437, -10298), (-7825, -10209), (-7225, -10046), (-6742, -9915), (-6192, -9767),
    (-5693, -9452), (-5393, -8910), (-5132, -8343), (-4583, -7322),
]
LOCAL_TO_SQUARE: list[Point] = [
    (-3504, -11165), (-3451, -10647), (-3400, -10149), (-3412, -9646), (-3432, -9142), (-3458, -8642), (-3537, -8144),
    (-3619, -7644), (-3731, -7156), (-3860, -6669), (-4203, -6677),
]
WITH_TOGO: list[Point] = [
    (-3894, -6476), (-3493, -6049), (-3068, -5523), (-2620, -5234), (-2047, -5109), (-1460, -4815), (-937, -4500),
    (-376, -4329), (277, -4265), (934, -4198), (1596, -4140), (2227, -3940), (2710, -3798), (3199, -3693), (3688, -3587),
    (4108, -3648), (4681, -3945), (5205, -4236), (5714, -4659), (6210, -5100), (6588, -5644), (6929, -6182), (7499, -6018),
    (7575, -5523), (7652, -5028), (7733, -4414), (7635, -3805), (7598, -3305), (7561, -2806), (7481, -2196), (7299, -1599),
    (7152, -1121), (7004, -643), (6914, -102), (7008, 391), (7351, 881), (7396, 1551), (7442, 2209), (7892, 2502),
    (8393, 2846), (9017, 2855), (9591, 2863), (10112, 2634), (10424, 2197), (10618, 1622), (10651, 998), (10684, 377),
    (10717, -247), (10744, -747), (10777, -1368), (10810, -1992), (10843, -2616), (10878, -3284), (11066, -3877),
    (11245, -4444), (11334, -5053), (11332, -5554), (11329, -6178), (11327, -6802), (11325, -7303), (11323, -7924),
    (11321, -8424), (11319, -8924), (11183, -9429), (10579, -9485), (9982, -9665), (9713, -10093), (9843, -10684),
    (10248, -11061), (10661, -11504), (10681, -12128), (10552, -12702), (10155, -13180), (9764, -13630), (9318, -14059),
    (9088, -14604), (9006, -15222), (8925, -15841), (8859, -16337), (8774, -16838), (8475, -17386), (8076, -17847),
    (7508, -18104), (6913, -18238), (6348, -18023), (5808, -17710), (5375, -17459), (4830, -17160), (4240, -16969),
    (3754, -16850), (3194, -16705), (2605, -16527), (2089, -16179), (1526, -15920), (999, -15879),
]

# Legs: who the fight leash follows
NO_LEG, TO_SQUARE_LEG, TOGO_LEG, HOLD_LEG = 0, 1, 2, 3


@dataclass
class _State:
    outpost: int = OUTPOST
    leg: int = NO_LEG
    pin: Point = SQUARE
    face: Point = FACE
    formations: bool = False  # heroes spread facing the foes in fights (the Afflicted burst on death)
    stop: bool = False  # a go couldn't start: no more tries


S = _State()


def quarter() -> str:
    return "Local" if S.outpost == LOCAL else "Foreign"


def ended() -> bool:
    """Msn_VsEnded: out of the mission's map."""
    return Map.GetMapID() != MAP or not Map.IsExplorable()


def out() -> L.State | None:
    """Every loop's guard, Msn_MissionDown() Or Msn_VsEnded(): FAILURE to stop, RUNNING while dead and
    waiting to be raised, None to go on."""
    down = M.mission_down()
    if down is not None:
        return down
    return FAILURE if ended() else None


class _Cinematic:
    """A loop's view of the cinematics the skip service skips: True while one plays and for
    CINEMATIC_SETTLE_MS after, then ``just_ended`` once (the flags it dropped are put back)."""

    def __init__(self) -> None:
        self.ended_ms = 0
        self.just_ended = False

    def playing(self) -> bool:
        self.just_ended = False
        if Map.IsInCinematic():
            self.ended_ms = L.now_ms()
            return True
        if self.ended_ms:
            if L.now_ms() - self.ended_ms < CINEMATIC_SETTLE_MS:
                return True
            self.ended_ms = 0
            self.just_ended = True
        return False


# ---------------------------------------------------------------------------
# Services: the leash, the formations, cinematics, recovery
# ---------------------------------------------------------------------------

def fight_leash() -> tuple[Point, float] | None:
    """Msn_VsFightTick: in a fight, the leash on Mhenlo (to the square), Togo (with him; Mhenlo instead
    while foes are on him), or the hold."""
    me = L.player_xy()
    if not L.foes_near(me, L.FIGHT_RANGE):
        return None
    if S.leg in (TO_SQUARE_LEG, TOGO_LEG):
        escort = L.find_npc(MHENLO if S.leg == TO_SQUARE_LEG else TOGO, me)
        if S.leg == TOGO_LEG:
            mhenlo = L.find_npc(MHENLO, me)
            if mhenlo and not L.is_dead(mhenlo) and L.foes_near(L.agent_xy(mhenlo), GUARD_RANGE):
                escort = mhenlo
        if not escort or L.is_dead(escort):
            return None
        return L.agent_xy(escort), ESCORT_LEASH
    if S.leg == HOLD_LEG:
        return S.pin, HOLD_LEASH
    return None


def add_services(tree: "BottingTree") -> None:
    """The mission's own services (consumables.configure puts them back after its own)."""
    tree.EnsurePartyWipeRecoveryService(
        default_step_name=lambda: (tree.GetNamedPlannerStepNames() or [None])[0],
    )
    tree.EnsurePartyMemberRecoveryService(enabled=lambda: consumables.current_options().res_scrolls)
    tree.EnsureFightLeashService(fight_leash)
    tree.AddServiceTree("VizunahSquare:SkipCinematics", L.skip_cinematics_service)
    tree.AddServiceTree("VizunahSquare:HeroFormation", lambda: L.hero_formation_service(lambda: S.formations))


# ---------------------------------------------------------------------------
# Entry: Msn_RunVizunahSquare
# ---------------------------------------------------------------------------

def run(hard_mode: bool = False, tries: int = 0) -> BehaviorTree:
    """Succeeds once the mission is completed. ``tries``: goes before giving up (0: the mission's own, as
    Msn_Attempts). The consumable and chest options are on the tree already (consumables.configure)."""
    attempts = tries if tries > 0 else ATTEMPTS

    def _pick_outpost() -> None:
        S.outpost = OUTPOST
        S.stop = False
        if not Map.IsMapUnlocked(OUTPOST) and Map.IsMapUnlocked(LOCAL):
            S.outpost = LOCAL

    def _attempt(n: int) -> BehaviorTree:
        def _enter_failed() -> L.State:
            S.stop = True
            return FAILURE

        def _go_failed() -> L.State:
            return FAILURE

        return L.sequence(
            f"Go{n}",
            L.check("MoreTries", lambda: not S.stop),
            L.action("Log", lambda: L.log(f"Entering Vizunah Square (go {n} of {attempts}).")),
            L.wait_ms(3000),
            L.action("LogCountdown", lambda: L.log(
                f"Waiting up to {ENTER_MS // 1000} s for the countdown (a party from the other quarter may join).")),
            L.selector(
                "Enter",
                M.enter_mission(MAP, ENTER_MS),
                BehaviorTree(BehaviorTree.ActionNode(action_fn=_enter_failed, aftercast_ms=0, name="EnterFailed")),
            ),
            L.wait_ms(2000),
            L.selector(
                "PlayOrLeave",
                L.sequence("Played", mission(), L.action("Log", lambda: L.log("Vizunah Square completed.",
                                                                              L.SUCCESS_MSG)),
                           M.await_mission_end()),
                L.sequence("Left", L.lazy("LeaveMission", lambda: M.leave_mission(S.outpost)),
                           BehaviorTree(BehaviorTree.ActionNode(action_fn=_go_failed, aftercast_ms=0,
                                                                name="GoFailed"))),
            ),
        )

    return L.sequence(
        "VizunahSquare",
        L.action("PickOutpost", _pick_outpost),
        L.lazy("Travel", lambda: M.travel_into(S.outpost, f"Vizunah Square ({quarter()} Quarter)")),
        M.set_mission_mode(hard_mode),
        L.selector("Goes", *[_attempt(n) for n in range(1, attempts + 1)]),
    )


def mission() -> BehaviorTree:
    """Msn_VsMission: succeeds once it's ended with us out of the map, not in the outpost."""
    def _start() -> None:
        S.leg = NO_LEG
        S.formations = True

    def _stop(result: L.State) -> None:
        S.leg = NO_LEG
        S.formations = False
        Formation.hold(False)
        Formation.clear()
        if result == SUCCESS:
            return
        if M.party_wiped():
            L.log("The party died -- the mission failed.", L.WARNING)
        elif ended() and Map.GetMapID() == S.outpost:
            L.log("Back in the outpost -- Mhenlo or Togo died, or the mission failed.", L.WARNING)

    return L.sequence(
        "Mission",
        L.action("Start", _start),
        _finally("Steps", lambda: L.selector("StepsOrDone", steps(), finished()), _stop),
    )


def _finally(name: str, build: Callable[[], BehaviorTree], after: Callable[[L.State], None]) -> BehaviorTree:
    """Run a subtree, then ``after(result)`` whichever way it ended."""
    def _make() -> L.Tick:
        child = Child()

        def _tick(node: BehaviorTree.Node) -> L.State:
            result = child.run(node, name, build)
            if result != RUNNING:
                after(result)
            return result

        return _tick

    return L.loop(name, _make)


def _walk(path: list[Point], first: int, last: int, name: str, escorts: bool = False) -> BehaviorTree:
    return M.walk(path, first, last, name, ended,
                  at_point=escort_checks if escorts else None,
                  chest=consumables.check_for_chest)


def _set_leg(leg: int) -> BehaviorTree:
    def _set() -> None:
        S.leg = leg
    return L.action(f"Leg{leg}", _set)


def steps() -> BehaviorTree:
    """Msn_VsSteps."""
    def _route() -> BehaviorTree:
        if S.outpost == LOCAL:
            return L.sequence(
                "LocalRoute",
                local_gate(),
                L.action("Log", lambda: L.log("Ahead of Togo to the square.")),
                _walk(LOCAL_TO_SQUARE, 0, len(LOCAL_TO_SQUARE) - 1, "Square route"),
            )
        return L.sequence(
            "ForeignRoute",
            L.action("Log", lambda: L.log("To the gate, for Brother Mhenlo to have it opened.")),
            _walk(TO_GATE, 0, len(TO_GATE) - 1, "Gate route"),
            gate(),
            L.action("Log", lambda: L.log("Through the Am Fah streets to the square, Mhenlo along.")),
            _set_leg(TO_SQUARE_LEG),
            _walk(TO_SQUARE, 0, len(TO_SQUARE) - 1, "Square route", escorts=True),
        )

    def _with_togo() -> BehaviorTree:
        near = L.nearest_point(WITH_TOGO, L.player_xy())
        legs: list[BehaviorTree] = []
        if near <= DOOR_AT + 1:
            legs += [_walk(WITH_TOGO, 0, DOOR_AT, "Togo route", escorts=True),
                     hold("the door", DOOR_HOLD, DOOR_FACE, "east", DOOR_TOGO_GONE, False)]
        if near <= GROUND_AT + 1:
            legs += [_walk(WITH_TOGO, DOOR_AT + 1, GROUND_AT, "Togo route", escorts=True),
                     hold("the ground past the door", GROUND, GROUND_FACE, "west", GROUND_TOGO_GONE, True)]
        legs.append(_walk(WITH_TOGO, GROUND_AT + 1, len(WITH_TOGO) - 1, "Togo route", escorts=True))
        return L.sequence("WithTogo", *legs)

    def _to_end() -> None:
        S.leg = NO_LEG
        Formation.hold(True)

    return L.sequence(
        "Steps",
        L.lazy("Route", _route),
        square(),
        L.action("Log", lambda: L.log("With Master Togo and Mhenlo to the west end.")),
        _set_leg(TOGO_LEG),
        L.lazy("WithTogo", _with_togo),
        L.action("ToEnd", _to_end),
        end(),
    )


def finished() -> BehaviorTree:
    """Msn_VsDone: a walk or fight that stopped is a success if the mission ended with us alive, not in
    the outpost."""
    def _make() -> L.Tick:
        start = L.now_ms()

        def _tick(_node: BehaviorTree.Node) -> L.State:
            if not ended() or M.party_wiped():
                return FAILURE
            if (Map.IsMapLoading() or Map.GetMapID() == MAP) and L.now_ms() - start < 30000:
                return RUNNING  # the skip service skips the closing cinematic
            return SUCCESS if Map.GetMapID() not in (S.outpost, MAP) else FAILURE

        return _tick

    return L.loop("Finished", _make)


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------

def local_gate() -> BehaviorTree:
    """Msn_VsLocalGate: at the Local gate till Togo sets off (the gate can't be read), up to LOCAL_GATE_MS."""
    def _make() -> L.Tick:
        start = L.now_ms()
        fight, child, cine = Fight(), Child(), _Cinematic()
        L.log("At the Local Quarter's gate till it opens and Togo sets off.")

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            togo = L.find_npc(TOGO, TOGO_START)
            if togo and L.distance(L.agent_xy(togo), TOGO_START) > 200:
                L.log(f"Togo's set off -- the gate's open ({round((L.now_ms() - start) / 1000)} s).")
                return SUCCESS
            if L.now_ms() - start >= LOCAL_GATE_MS:
                L.log(f"Togo hadn't set off in {LOCAL_GATE_MS // 60000} min -- going on.")
                return SUCCESS
            if not cine.playing() and not fight.on(node):
                L.goto(node, child, LOCAL_GATE, 200)
            return RUNNING

        return _tick

    return L.loop("LocalGate", _make)


def gate() -> BehaviorTree:
    """Msn_VsGate: at the gate till "Find Togo" is up, up to GATE_MS. It opens ~90 s in, once Mhenlo walks up."""
    def _make() -> L.Tick:
        start = L.now_ms()
        fight, child = Fight(), Child()

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            if M.has_objective(FIND_TOGO):
                L.log(f"The gate's open ({round((L.now_ms() - start) / 1000)} s).")
                return SUCCESS
            if L.now_ms() - start >= GATE_MS:
                L.log(f"No word of the gate in {GATE_MS // 60000} min -- going on.")
                return SUCCESS
            if not fight.on(node):
                foe = L.nearest_foe(GATE, GATE_FOES)  # foes standing off round the gate gone after
                if foe:
                    L.goto(node, child, L.agent_xy(foe), 200)
                else:
                    L.goto(node, child, GATE, 400)
            return RUNNING

        return _tick

    return L.loop("Gate", _make)


# ---------------------------------------------------------------------------
# The square and the holds past it
# ---------------------------------------------------------------------------

def escorts_at() -> Point:
    """Msn_VsEscortsAt: between Togo and Mhenlo (those alive within 2500 of the square), else the square's hold."""
    spots: list[Point] = []
    for npc in (TOGO, MHENLO):
        agent = L.find_npc(npc, SQUARE)
        if not agent or L.is_dead(agent):
            continue
        spot = L.agent_xy(agent)
        if L.distance(spot, SQUARE) <= 2500:
            spots.append(spot)
    if not spots:
        return SQUARE
    return sum(x for x, _ in spots) / len(spots), sum(y for _, y in spots) / len(spots)


def pin_square() -> None:
    """Msn_VsPin: heroes flagged round Togo and Mhenlo, facing where the waves come from."""
    S.pin, S.face = escorts_at(), FACE
    Formation.set(S.face[0], S.face[1], S.pin[0], S.pin[1])


def pin_hold() -> None:
    """Msn_VsHoldPin."""
    Formation.set(S.face[0], S.face[1], S.pin[0], S.pin[1])


def hunt(where: str, pin_at: Callable[[], Point], repin: Callable[[], None], more_spawns_return: bool) -> BehaviorTree:
    """Msn_VsClearStragglers / Msn_VsHoldHunt: heroes unflagged, the foes left standing off gone after,
    then back to the spot and reflagged. ``more_spawns_return``: more spawning brings the party back."""
    class _Hunt:
        def __init__(self) -> None:
            self.start = L.now_ms()
            self.back_ms = 0
            self.fight, self.child, self.cine = Fight(), Child(), _Cinematic()

    def _make() -> L.Tick:
        st = _Hunt()
        Formation.hold(False)
        Formation.clear()
        S.leg = NO_LEG

        def _go_back() -> None:
            L.log(f"Back to {where} -- the heroes flagged into their spots again.")
            S.leg = HOLD_LEG
            S.pin = pin_at()
            st.back_ms = L.now_ms()

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            if st.cine.playing():
                return RUNNING
            if not st.back_ms:
                if L.now_ms() - st.start >= STRAGGLER_FIGHT_MS:
                    _go_back()
                elif more_spawns_return and len(L.foes_near(S.pin, GATE_FOES)) > STRAGGLERS:
                    L.log(f"More spawning -- back to the hold at {where}.")
                    _go_back()
                elif st.fight.on(node):
                    return RUNNING
                else:
                    foe = L.nearest_foe(S.pin, GATE_FOES)
                    if not foe:
                        _go_back()
                    else:
                        L.goto(node, st.child, L.agent_xy(foe), 150)
                        return RUNNING
            if L.now_ms() - st.back_ms < BACK_MS and not L.goto(node, st.child, S.pin, 300):
                return RUNNING
            st.child.stop()
            Formation.hold(True)
            repin()
            return SUCCESS

        return _tick

    return L.loop("Hunt", _make)


class _Waves:
    """The square's and the holds' wave count: ``calm_ms`` is when the foes last grew or were many."""

    def __init__(self) -> None:
        self.calm_ms = L.now_ms()
        self.foes = 0

    def update(self, spot: Point) -> int:
        now = len(L.foes_near(spot, GATE_FOES))
        if now > self.foes or now > STRAGGLERS:
            self.calm_ms = L.now_ms()
        self.foes = now
        return now

    def over(self) -> bool:
        return L.now_ms() - self.calm_ms >= WAVES_OVER_MS


def square() -> BehaviorTree:
    """Msn_VsSquare: held against the Afflicted till "Travel with Mhenlo and Togo" is up, up to SQUARE_MS."""
    class _Square:
        def __init__(self) -> None:
            self.start = self.pinned = L.now_ms()
            self.off = 0
            self.waves = _Waves()
            self.fight, self.child, self.hunt, self.cine = Fight(), Child(), Child(), _Cinematic()

    def _make() -> L.Tick:
        L.log("Holding the square against the Afflicted till Togo's ready to go on.")
        S.leg = HOLD_LEG
        Formation.hold(True)
        pin_square()  # set during the first fight, the heroes stood in the 12-foe wave and the party died (HM)
        st = _Square()

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            if st.hunt.running:
                result = st.hunt.run(node, "hunt", lambda: hunt("the square", escorts_at, pin_square, False))
                if result == RUNNING:
                    return RUNNING
                if result == FAILURE:
                    return FAILURE
                st.off, st.pinned = 0, L.now_ms()
            if st.cine.playing():
                return RUNNING
            now = L.now_ms()
            since = now - st.pinned
            if st.cine.just_ended or since > REPIN_MS or (
                    since > REPIN_MIN_MS and L.distance(escorts_at(), S.pin) > PIN_MOVED):
                pin_square()
                st.pinned = now
            st.waves.update(SQUARE)
            if M.has_objective(TRAVEL):
                L.log(f"Togo's ready to go on ({round((now - st.start) / 1000)} s at the square).")
                return _leave_hold()
            if now - st.start >= SQUARE_MS:
                L.log(f"No word from Togo after {SQUARE_MS // 60000} min at the square -- going on.")
                return _leave_hold()
            if st.fight.on(node):
                st.off = 0
                return RUNNING
            if L.nearest_foe(SQUARE, GATE_FOES) == 0 or not st.waves.over():
                st.off = 0
            elif st.off == 0:
                st.off = now
            elif now - st.off > STRAGGLER_MS:
                L.log("The waves are over; the last foes are standing off -- letting the heroes go to kill them.")
                st.child.stop()
                return st.hunt.run(node, "hunt", lambda: hunt("the square", escorts_at, pin_square, False))
            L.goto(node, st.child, S.pin, 300)
            return RUNNING

        return _tick

    return L.loop("Square", _make)


def _leave_hold() -> L.State:
    """Msn_VsHoldLeave: heroes unflagged, back to escorting Togo."""
    Formation.hold(False)
    Formation.clear()
    S.leg = TOGO_LEG
    return SUCCESS


def togo_on(gone: int) -> bool:
    """Msn_VsTogoOn: Togo nearest route point ``gone`` or further on (or gone)."""
    togo = L.find_npc(TOGO, S.pin)
    if not togo or L.is_dead(togo):
        return True
    return L.nearest_point(WITH_TOGO, L.agent_xy(togo)) >= gone


def talk_to_togo() -> BehaviorTree:
    return BTMovement.MoveTargetAndInteractByModelID(TOGO, pause_on_combat=False)


def hold(where: str, spot: Point, face: Point, facing: str, togo_gone: int, talk: bool) -> BehaviorTree:
    """Msn_VsHold: held at the recorded spot, heroes flagged there, till the spawns stop and Togo moves on."""
    class _Hold:
        def __init__(self) -> None:
            self.start = self.pinned = L.now_ms()
            self.off = self.quiet = self.talked = 0
            self.talks = 0
            self.waves = _Waves()
            self.fight, self.child, self.side, self.cine = Fight(), Child(), Child(), _Cinematic()
            self.side_kind = ""

    def _make() -> L.Tick:
        L.log(f"At {where}: holding with the heroes flagged at ({spot[0]:.0f}, {spot[1]:.0f}) facing {facing} "
              "till the spawns stop.")
        S.pin, S.face, S.leg = spot, face, HOLD_LEG
        Formation.hold(True)
        pin_hold()
        st = _Hold()

        def _side(node: BehaviorTree.Node, kind: str) -> L.State:
            st.side_kind = kind
            build = talk_to_togo if kind == "talk" else (lambda: hunt(where, lambda: spot, pin_hold, True))
            return st.side.run(node, kind, build)

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            now = L.now_ms()
            if st.side.running:  # a talk to Togo or a hunt under way
                result = _side(node, st.side_kind)
                if result == RUNNING:
                    return RUNNING
                if st.side_kind == "hunt":
                    if result == FAILURE:
                        return FAILURE
                    st.off, st.pinned = 0, now
                else:
                    st.talked = now
            if st.cine.playing():
                return RUNNING
            if st.cine.just_ended or now - st.pinned > REPIN_MS:
                pin_hold()
                st.pinned = now
            foes = st.waves.update(spot)
            over = st.waves.over()
            if now - st.start >= DOOR_MS:
                L.log(f"Still no way on after {DOOR_MS // 60000} min at {where} -- going on.")
                return _leave_hold()
            if st.fight.on(node):
                st.off = st.quiet = 0
                return RUNNING
            if foes == 0:
                st.off = 0
                if over:
                    if st.quiet == 0:
                        st.quiet = now
                    if togo_on(togo_gone):
                        L.log(f"The spawns have stopped and Togo's going on -- after him "
                              f"({round((now - st.start) / 1000)} s at {where}).")
                        return _leave_hold()
                    if talk and st.talks < TOGO_TALKS and (st.talked == 0 or now - st.talked > STILL_MS):
                        togo = L.find_npc(TOGO, spot)
                        if togo and not L.is_dead(togo):
                            st.talks += 1
                            L.log(f"The spawns have stopped -- talking to Master Togo to go on "
                                  f"(try {st.talks} of {TOGO_TALKS}).")
                            st.child.stop()
                            return _side(node, "talk")
                    if now - st.quiet > DOOR_QUIET_MS:
                        L.log(f"The spawns have stopped and nothing's about, but Togo hasn't moved in "
                              f"{DOOR_QUIET_MS // 1000} s -- on.")
                        return _leave_hold()
            elif not over:
                st.off = st.quiet = 0
            elif st.off == 0:
                st.off = now
            elif now - st.off > DOOR_HUNT_MS:
                L.log("The spawns have stopped; foes are left standing off -- the party goes after them.")
                st.child.stop()
                return _side(node, "hunt")
            L.goto(node, st.child, spot, 300)
            return RUNNING

        return _tick

    return L.loop("Hold", _make)


# ---------------------------------------------------------------------------
# Escorts (after each walk point)
# ---------------------------------------------------------------------------

def escort_checks() -> BehaviorTree:
    """Msn_VsEscorts: an escort under attack defended, one fallen behind waited for."""
    if S.leg == TO_SQUARE_LEG:
        return L.sequence("Escorts", guard(MHENLO, "Brother Mhenlo"),
                          wait_for(MHENLO, "Brother Mhenlo", TO_SQUARE))
    if S.leg == TOGO_LEG:
        # Only Togo is waited for: Mhenlo stops to heal minions endlessly
        return L.sequence("Escorts", guard(TOGO, "Master Togo"), guard(MHENLO, "Brother Mhenlo"),
                          wait_for(TOGO, "Master Togo", WITH_TOGO))
    return BehaviorTree(BehaviorTree.SucceederNode(name="NoEscort"))


def guard(npc: int, who: str) -> BehaviorTree:
    """Msn_VsGuard: foes within GUARD_RANGE of the escort: fight by them till none, up to GUARD_MS."""
    def _make() -> L.Tick:
        start = L.now_ms()
        fight, child, cine = Fight(), Child(), _Cinematic()
        said = [False]

        def _tick(node: BehaviorTree.Node) -> L.State:
            stop = out()
            if stop is not None:
                return stop
            if cine.playing():
                return RUNNING
            agent = L.find_npc(npc, L.player_xy())
            if not agent or L.is_dead(agent):
                return SUCCESS
            spot = L.agent_xy(agent)
            if not L.foes_near(spot, GUARD_RANGE):
                return SUCCESS
            if L.now_ms() - start >= GUARD_MS:
                L.log(f"Still foes on {who} after {GUARD_MS // 60000} min -- going on.")
                return SUCCESS
            if not said[0]:
                L.log(f"Foes on {who} ({round(L.dist_to(spot))} away) -- fighting by them.")
                said[0] = True
            if not fight.on(node, center=spot):  # Msn_MissionFight at the escort, not at us
                L.goto(node, child, spot, 200)
            return RUNNING

        return _tick

    return L.loop(f"Guard({who})", _make)


def behind(agent: int, path: list[Point], lead: float = LEAD) -> bool:
    """Msn_VsBehind: the escort is over ``lead`` from us and nearer the way's start than we are."""
    if not agent or L.is_dead(agent) or L.dist_to(L.agent_xy(agent)) <= lead:
        return False
    return L.nearest_point(path, L.agent_xy(agent)) < L.nearest_point(path, L.player_xy())


def wait_for(npc: int, who: str, path: list[Point]) -> BehaviorTree:
    """Msn_VsWaitFor: an escort far behind waited for, fighting; a stood-still Togo talked to."""
    class _Wait:
        def __init__(self) -> None:
            self.start = self.still = L.now_ms()
            self.talks = 0
            self.last: Point = (0.0, 0.0)
            self.started = False
            self.fight, self.child, self.cine = Fight(), Child(), _Cinematic()

    def _make() -> L.Tick:
        st = _Wait()

        def _tick(node: BehaviorTree.Node) -> L.State:
            agent = L.find_npc(npc, L.player_xy())
            if not st.started:
                if not behind(agent, path):
                    return SUCCESS
                st.started, st.last = True, L.agent_xy(agent)
                L.log(f"{who} is {round(L.dist_to(st.last))} behind -- waiting for them.")
            stop = out()
            if stop is not None:
                return stop
            if st.child.running and st.child.key == "talk":
                if st.child.run(node, "talk", talk_to_togo) == RUNNING:
                    return RUNNING
                st.still = L.now_ms()
            if st.cine.playing():
                return RUNNING
            if not agent or L.is_dead(agent) or L.dist_to(L.agent_xy(agent)) <= CLOSE:
                return SUCCESS
            if L.now_ms() - st.start >= WAIT_MS:
                L.log(f"{who} hasn't caught up in {WAIT_MS // 1000} s -- going on.")
                return SUCCESS
            spot = L.agent_xy(agent)
            if L.distance(spot, st.last) > 100:
                st.last, st.still = spot, L.now_ms()
            if st.fight.on(node):
                return RUNNING
            if L.now_ms() - st.still > STILL_MS:
                if npc == TOGO and st.talks < TOGO_TALKS and not L.foes_near(spot, 1500):
                    st.talks += 1
                    L.log(f"Master Togo has stopped -- talking to him (try {st.talks} of {TOGO_TALKS}).")
                    st.child.stop()
                    st.child.run(node, "talk", talk_to_togo)
                else:
                    L.goto(node, st.child, spot, 200)
            return RUNNING

        return _tick

    return L.loop(f"WaitFor({who})", _make)


# ---------------------------------------------------------------------------
# The end
# ---------------------------------------------------------------------------

def end() -> BehaviorTree:
    """Msn_VsEnd: Shiro's Construct and its Afflicted killed; the last dead ends the mission. Then up
    to END_AWAIT_MS for the closing cinematic or the map change (Msn_MissionAwaitEnd)."""
    def _make() -> L.Tick:
        start = L.now_ms()
        fight, child = Fight(), Child()
        L.log("Shiro's Construct and the Afflicted at the west end.")

        def _tick(node: BehaviorTree.Node) -> L.State:
            if ended() or Map.IsInCinematic():
                return SUCCESS
            down = M.mission_down()
            if down is not None:
                return down
            elapsed = L.now_ms() - start
            if elapsed >= END_MS + END_AWAIT_MS:
                return FAILURE
            if fight.on(node):
                return RUNNING
            if elapsed < END_MS:
                L.goto(node, child, END, 150 if L.foes_near(END, 2000) else 600)
            return RUNNING

        return _tick

    return L.loop("End", _make)
