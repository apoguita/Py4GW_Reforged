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

Not ported: reconnect resume (Msn_Step).
"""
from __future__ import annotations

from dataclasses import dataclass

from Py4GWCoreLib.Map import Map

from . import engine as E
from .engine import Gen, Point
from .tooltip import MissionNotes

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
LEAD = 700  # an escort this far behind (and behind on the way): waited for
CLOSE = 350  # till this near
GUARD_RANGE = 1200  # foes this near an escort: gone back to and fought by them
GUARD_MS = 180000
WAIT_MS = 120000
STILL_MS = 8000  # Togo stood this long: foes round him killed, then talked to
TOGO_TALKS = 4
GATE_FOES = 2500  # at the gate: foes this near gone after
# Fights kept by the escorts and the heroes, foes let come (not chased)
ESCORT_LEASH = 900  # on the walks: a fight no further than this from Mhenlo (then Togo)
HOLD_LEASH = 700  # at the square and holds: no further than this from the hold, where the heroes are pinned
REPIN_MS = 20000
REPIN_MIN_MS = 3000  # port-only: see square()
STRAGGLER_MS = 20000
STRAGGLERS, WAVES_OVER_MS = 3, 30000
PIN_MOVED = 300
STRAGGLER_FIGHT_MS = 90000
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


@dataclass
class _State:
    outpost: int = OUTPOST
    leg: int = 0  # 1 to the square (Mhenlo), 2 with Togo, 3 holding, 0 none
    pin: Point = SQUARE
    face: Point = (0.0, 0.0)


S = _State()


def quarter() -> str:
    return "Local" if S.outpost == LOCAL else "Foreign"


# ---------------------------------------------------------------------------
# Entry: Msn_RunVizunahSquare
# ---------------------------------------------------------------------------

def run(hard_mode: bool = False, tries: int = 0) -> Gen:
    """True once the mission is completed. `tries`: goes before giving up (0: the mission's own, as
    Msn_Attempts). The consumable and chest options are on the tree already (consumables.configure)."""
    attempts = tries if tries > 0 else ATTEMPTS
    S.outpost = OUTPOST
    if not Map.IsMapUnlocked(OUTPOST) and Map.IsMapUnlocked(LOCAL):
        S.outpost = LOCAL
    if not (yield from E.travel_into(S.outpost, f"Vizunah Square ({quarter()} Quarter)")):
        return False
    if not (yield from E.set_mission_mode(hard_mode)):
        return False
    for attempt in range(1, attempts + 1):
        E.log(f"Entering Vizunah Square (go {attempt} of {attempts}).")
        yield from E.wait(3000)
        E.log(f"Waiting up to {ENTER_MS // 1000} s for the countdown (a party from the other quarter may join).")
        if not (yield from E.enter_mission(ENTER_MS)):
            E.log("Didn't get into the mission.", E.WARNING)
            return False
        yield from E.wait(2000)
        if (yield from mission()):
            E.log("Vizunah Square completed.", E.SUCCESS)
            return True
        yield from E.leave_mission(S.outpost)
    return False


def ended() -> bool:
    """Msn_VsEnded: out of the mission's map."""
    return Map.GetMapID() != MAP or not Map.IsExplorable()


def _out() -> Gen:
    """Common loop guard: Msn_MissionDown() Or Msn_VsEnded()."""
    if (yield from E.mission_down()):
        return True
    return ended()


def mission() -> Gen:
    """Msn_VsMission: True once it's ended (out of the map)."""
    # Msn_MissionStart: fresh engine state, then the res scroll (the consumables are upkeep services on the tree)
    E.reset_fight_state()
    yield from E.mission_consumables()
    S.leg = 0
    E.set_leash(fight_tick)
    done = yield from steps()
    E.set_leash(None)
    S.leg = 0
    E.form_hold(False)
    if not done:
        if E.party_wiped():
            E.log("The party died -- the mission failed.", E.WARNING)
        elif ended() and Map.GetMapID() == S.outpost:
            E.log("Back in the outpost -- Mhenlo or Togo died, or the mission failed.", E.WARNING)
    return done


def steps() -> Gen:
    """Msn_VsSteps."""
    if S.outpost == LOCAL:
        if not (yield from local_gate()):
            return (yield from finished())
        E.log("Ahead of Togo to the square.")
        if not (yield from E.mission_walk(LOCAL_TO_SQUARE, 0, len(LOCAL_TO_SQUARE) - 1, "Square route", MAP)):
            return (yield from finished())
    else:
        E.log("To the gate, for Brother Mhenlo to have it opened.")
        if not (yield from E.mission_walk(TO_GATE, 0, len(TO_GATE) - 1, "Gate route", MAP)):
            return (yield from finished())
        if not (yield from gate()):
            return (yield from finished())
        E.log("Through the Am Fah streets to the square, Mhenlo along.")
        S.leg = 1
        if not (yield from E.mission_walk(TO_SQUARE, 0, len(TO_SQUARE) - 1, "Square route", MAP, escorts)):
            return (yield from finished())

    S.leg = 3
    E.form_hold(True)
    held = yield from square()
    E.form_hold(False)
    if not held:
        return (yield from finished())

    E.log("With Master Togo and Mhenlo to the west end.")
    S.leg = 2
    near = E.nearest_point(WITH_TOGO, *E.player_xy())
    if near <= DOOR_AT + 1:
        if not (yield from E.mission_walk(WITH_TOGO, 0, DOOR_AT, "Togo route", MAP, escorts)):
            return (yield from finished())
        if not (yield from hold("the door", DOOR_HOLD, DOOR_FACE, "east", DOOR_TOGO_GONE, False)):
            return (yield from finished())
    if near <= GROUND_AT + 1:
        if not (yield from E.mission_walk(WITH_TOGO, DOOR_AT + 1, GROUND_AT, "Togo route", MAP, escorts)):
            return (yield from finished())
        if not (yield from hold("the ground past the door", GROUND, GROUND_FACE, "west", GROUND_TOGO_GONE, True)):
            return (yield from finished())
    if not (yield from E.mission_walk(WITH_TOGO, GROUND_AT + 1, len(WITH_TOGO) - 1, "Togo route", MAP, escorts)):
        return (yield from finished())
    S.leg = 0
    E.form_hold(True)
    return (yield from end())


def fight_tick() -> E.Leash | None:
    """Msn_VsFightTick: the leash moved to Mhenlo (to the square), Togo (with him; Mhenlo instead while foes are
    on him), or the hold. The engine calls it at most once a second, as the source throttles it."""
    if S.leg in (1, 2):
        escort = E.find_npc(MHENLO if S.leg == 1 else TOGO, *E.player_xy())
        if S.leg == 2:
            mhenlo = E.find_npc(MHENLO, *E.player_xy())
            if mhenlo and not E.is_dead(mhenlo) and E.foes_near(*E.agent_xy(mhenlo), GUARD_RANGE) > 0:
                escort = mhenlo
        if not escort or E.is_dead(escort):
            return None
        return E.agent_xy(escort), ESCORT_LEASH
    if S.leg == 3:
        return S.pin, HOLD_LEASH
    return None


def finished() -> Gen:
    """Msn_VsDone: a walk or fight that stopped is a success if the mission ended with us alive, not in the outpost."""
    if not ended() or E.party_wiped():
        return False
    deadline = E.now_ms() + 30000
    while (Map.IsMapLoading() or Map.GetMapID() == MAP) and E.now_ms() < deadline:
        if E.is_cinematic():
            Map.SkipCinematic()
        yield from E.wait(500)
    return Map.GetMapID() not in (S.outpost, MAP)


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------

def local_gate() -> Gen:
    """Msn_VsLocalGate: at the Local gate till Togo sets off (the gate can't be read), up to LOCAL_GATE_MS."""
    E.log("At the Local Quarter's gate till it opens and Togo sets off.")
    E.set_at("the gate")
    start = E.now_ms()
    while E.now_ms() - start < LOCAL_GATE_MS:
        if (yield from _out()):
            return False
        togo = E.find_npc(TOGO, *TOGO_START)
        if togo and E.distance(*E.agent_xy(togo), *TOGO_START) > 200:
            E.log(f"Togo's set off -- the gate's open ({round((E.now_ms() - start) / 1000)} s).")
            return True
        if E.is_cinematic():
            yield from E.skip_cinematic()
        elif not E.fighting() and E.dist_to(*LOCAL_GATE) > 200:
            E.move(*LOCAL_GATE)
        yield from E.wait(500)
    E.log(f"Togo hadn't set off in {LOCAL_GATE_MS // 60000} min -- going on.")
    return True


def gate() -> Gen:
    """Msn_VsGate: at the gate till "Find Togo" is up, up to GATE_MS. It opens ~90 s in, once Mhenlo walks up."""
    E.set_at("the gate")
    start = E.now_ms()
    while E.now_ms() - start < GATE_MS:
        if (yield from _out()):
            return False
        if E.has_objective(FIND_TOGO):
            E.log(f"The gate's open ({round((E.now_ms() - start) / 1000)} s).")
            return True
        if not E.fighting():
            foe = E.nearest_foe(*GATE, GATE_FOES)  # foes standing off round the gate gone after
            if foe:
                E.move(*E.agent_xy(foe))
            elif E.dist_to(*GATE) > 400:
                E.move(*GATE)
        yield from E.wait(500)
    E.log(f"No word of the gate in {GATE_MS // 60000} min -- going on.")
    return True


# ---------------------------------------------------------------------------
# The square
# ---------------------------------------------------------------------------

def escorts_at() -> Point:
    """Msn_VsEscortsAt: between Togo and Mhenlo (those alive within 2500 of the square), else the square's hold."""
    xs: list[float] = []
    ys: list[float] = []
    for npc in (TOGO, MHENLO):
        agent = E.find_npc(npc, *SQUARE)
        if not agent or E.is_dead(agent):
            continue
        x, y = E.agent_xy(agent)
        if E.distance(x, y, *SQUARE) > 2500:
            continue
        xs.append(x)
        ys.append(y)
    if not xs:
        return SQUARE
    return sum(xs) / len(xs), sum(ys) / len(ys)


def pin() -> None:
    """Msn_VsPin: heroes flagged round Togo and Mhenlo, facing where the waves come from."""
    S.pin = escorts_at()
    E.form_set(*FACE, *S.pin)


def square() -> Gen:
    """Msn_VsSquare: held against the Afflicted till "Travel with Mhenlo and Togo" is up, up to SQUARE_MS."""
    E.log("Holding the square against the Afflicted till Togo's ready to go on.")
    E.set_at("the square")
    pin()  # set during the first fight, the heroes stood in the 12-foe wave and the party died (HM)
    start = pinned = calm = E.now_ms()
    off = 0
    foes = 0
    while E.now_ms() - start < SQUARE_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            yield from E.wait(1000)
            pin()  # the cinematic drops the flags
            pinned = E.now_ms()
            continue
        # GwAu3 re-pins whenever the escorts drift PIN_MOVED; its flags blocked 100 ms per hero, so that was
        # self-limiting. Here flags share the 50 ms/action queue with movement and HeroAI, so not more often
        # than REPIN_MIN_MS or the queue backs up and later unflags land late.
        since = E.now_ms() - pinned
        if since > REPIN_MS or (since > REPIN_MIN_MS and E.distance(*escorts_at(), *S.pin) > PIN_MOVED):
            pin()
            pinned = E.now_ms()
        now = E.foes_near(*SQUARE, GATE_FOES)
        if now > foes or now > STRAGGLERS:
            calm = E.now_ms()
        foes = now
        if E.has_objective(TRAVEL):
            E.log(f"Togo's ready to go on ({round((E.now_ms() - start) / 1000)} s at the square).")
            return True
        if E.fighting():
            off = 0
            yield
            continue
        if E.nearest_foe(*SQUARE, GATE_FOES) == 0 or E.now_ms() - calm < WAVES_OVER_MS:
            off = 0
        elif off == 0:
            off = E.now_ms()
        elif E.now_ms() - off > STRAGGLER_MS:
            if not (yield from clear_stragglers()):
                return False
            off = 0
            pinned = E.now_ms()
            continue
        if E.dist_to(*S.pin) > 300:
            E.move(*S.pin)
        yield from E.wait(500)
    E.log(f"No word from Togo after {SQUARE_MS // 60000} min at the square -- going on.")
    return True


def clear_stragglers() -> Gen:
    """Msn_VsClearStragglers: heroes unflagged, foes standing off killed, then back and reflagged."""
    E.log("The waves are over; the last foes are standing off -- letting the heroes go to kill them.")
    E.form_hold(False)
    S.leg = 0
    start = E.now_ms()
    while E.now_ms() - start < STRAGGLER_FIGHT_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            continue
        if E.fighting():
            yield
            continue
        foe = E.nearest_foe(*SQUARE, GATE_FOES)
        if not foe:
            break
        E.move(*E.agent_xy(foe))
        yield from E.wait(400)
    E.log("Back to the square -- the heroes flagged into their spots again.")
    S.leg = 3
    S.pin = escorts_at()
    back = E.now_ms()
    while E.dist_to(*S.pin) > 300 and E.now_ms() - back < 20000:
        if (yield from _out()):
            return False
        E.move(*S.pin)
        yield from E.wait(500)
    E.form_hold(True)
    pin()
    return True


# ---------------------------------------------------------------------------
# Holds past the square
# ---------------------------------------------------------------------------

def hold_pin() -> None:
    """Msn_VsHoldPin."""
    E.form_set(*S.face, *S.pin)


def togo_on(gone: int) -> bool:
    """Msn_VsTogoOn: Togo nearest route point `gone` or further on (or gone)."""
    togo = E.find_npc(TOGO, *S.pin)
    if not togo or E.is_dead(togo):
        return True
    return E.nearest_point(WITH_TOGO, *E.agent_xy(togo)) >= gone


def hold(where: str, spot: Point, face: Point, facing: str, togo_gone: int, talk: bool) -> Gen:
    """Msn_VsHold: held at the recorded spot, heroes flagged there, till the spawns stop and Togo moves on."""
    E.log(f"At {where}: holding with the heroes flagged at ({spot[0]:.0f}, {spot[1]:.0f}) facing {facing} till the spawns stop.")
    E.set_at(where)
    S.pin, S.face, S.leg = spot, face, 3
    E.form_hold(True)
    hold_pin()
    start = pinned = calm = E.now_ms()
    off = quiet = talked = 0
    talks = 0
    foes = 0
    while E.now_ms() - start < DOOR_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            yield from E.wait(1000)
            hold_pin()
            pinned = E.now_ms()
            continue
        if E.now_ms() - pinned > REPIN_MS:
            hold_pin()
            pinned = E.now_ms()
        now = E.foes_near(*spot, GATE_FOES)
        if now > foes or now > STRAGGLERS:
            calm = E.now_ms()
        foes = now
        over = E.now_ms() - calm >= WAVES_OVER_MS
        if E.fighting():
            off = quiet = 0
            yield
            continue
        if now == 0:
            off = 0
            if over:
                if quiet == 0:
                    quiet = E.now_ms()
                if togo_on(togo_gone):
                    E.log(f"The spawns have stopped and Togo's going on -- after him ({round((E.now_ms() - start) / 1000)} s at {where}).")
                    return hold_leave()
                if talk and talks < TOGO_TALKS and (talked == 0 or E.now_ms() - talked > STILL_MS):
                    togo = E.find_npc(TOGO, *spot)
                    if togo and not E.is_dead(togo):
                        talks += 1
                        E.log(f"The spawns have stopped -- talking to Master Togo to go on (try {talks} of {TOGO_TALKS}).")
                        yield from E.talk_to_npc(TOGO, *E.agent_xy(togo), "Master Togo")
                        talked = E.now_ms()
                        continue
                if E.now_ms() - quiet > DOOR_QUIET_MS:
                    E.log(f"The spawns have stopped and nothing's about, but Togo hasn't moved in {DOOR_QUIET_MS // 1000} s -- on.")
                    return hold_leave()
        elif not over:
            off = quiet = 0
        elif off == 0:
            off = E.now_ms()
        elif E.now_ms() - off > DOOR_HUNT_MS:
            if not (yield from hold_hunt(where)):
                return False
            off = 0
            pinned = E.now_ms()
            continue
        if E.dist_to(*spot) > 300:
            E.move(*spot)
        yield from E.wait(500)
    E.log(f"Still no way on after {DOOR_MS // 60000} min at {where} -- going on.")
    return hold_leave()


def hold_leave() -> bool:
    """Msn_VsHoldLeave: heroes unflagged, back to escorting Togo."""
    E.form_hold(False)
    S.leg = 2
    return True


def hold_hunt(where: str) -> Gen:
    """Msn_VsHoldHunt: spawns over, foes left hiding: the party hunts them; more spawning brings it back."""
    E.log("The spawns have stopped; foes are left standing off -- the party goes after them.")
    E.form_hold(False)
    S.leg = 0
    start = E.now_ms()
    while E.now_ms() - start < STRAGGLER_FIGHT_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            continue
        if E.foes_near(*S.pin, GATE_FOES) > STRAGGLERS:
            E.log(f"More spawning -- back to the hold at {where}.")
            break
        if E.fighting():
            yield
            continue
        foe = E.nearest_foe(*S.pin, GATE_FOES)
        if not foe:
            break
        E.move(*E.agent_xy(foe))
        yield from E.wait(400)
    E.log(f"Back to the hold at {where} -- the heroes flagged at ({S.pin[0]:.0f}, {S.pin[1]:.0f}) again.")
    S.leg = 3
    back = E.now_ms()
    while E.dist_to(*S.pin) > 300 and E.now_ms() - back < 20000:
        if (yield from _out()):
            return False
        E.move(*S.pin)
        yield from E.wait(500)
    E.form_hold(True)
    hold_pin()
    return True


# ---------------------------------------------------------------------------
# Escorts (each walk point)
# ---------------------------------------------------------------------------

def escorts() -> Gen:
    """Msn_VsEscorts: an escort under attack defended, one fallen behind waited for."""
    if S.leg == 1:
        if not (yield from guard(MHENLO, "Brother Mhenlo")):
            return False
        return (yield from wait_for(MHENLO, "Brother Mhenlo", TO_SQUARE))
    if S.leg == 2:
        # Only Togo is waited for: Mhenlo stops to heal minions endlessly
        if not (yield from guard(TOGO, "Master Togo")):
            return False
        if not (yield from guard(MHENLO, "Brother Mhenlo")):
            return False
        return (yield from wait_for(TOGO, "Master Togo", WITH_TOGO))
    return True


def guard(npc: int, who: str) -> Gen:
    """Msn_VsGuard: foes within GUARD_RANGE of the escort: fight by them till none, up to GUARD_MS."""
    start = E.now_ms()
    said = False
    while E.now_ms() - start < GUARD_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            continue
        agent = E.find_npc(npc, *E.player_xy())
        if not agent or E.is_dead(agent):
            return True
        x, y = E.agent_xy(agent)
        if E.foes_near(x, y, GUARD_RANGE) == 0:
            return True
        if not said:
            E.log(f"Foes on {who} ({round(E.dist_to(x, y))} away) -- fighting by them.")
            said = True
        if E.fighting(anchor=(x, y)):  # Msn_MissionFight at the escort, not at us
            yield
        else:
            E.move(x, y)
            yield from E.wait(300)
    E.log(f"Still foes on {who} after {GUARD_MS // 60000} min -- going on.")
    return True


def behind(agent: int, path: list[Point], lead: float = LEAD) -> bool:
    """Msn_VsBehind: the escort is over `lead` from us and nearer the way's start than we are."""
    if not agent or E.is_dead(agent) or E.dist_to(*E.agent_xy(agent)) <= lead:
        return False
    return E.nearest_point(path, *E.agent_xy(agent)) < E.nearest_point(path, *E.player_xy())


def wait_for(npc: int, who: str, path: list[Point]) -> Gen:
    """Msn_VsWaitFor: an escort far behind waited for, fighting; a stood-still Togo talked to."""
    agent = E.find_npc(npc, *E.player_xy())
    if not behind(agent, path):
        return True
    E.log(f"{who} is {round(E.dist_to(*E.agent_xy(agent)))} behind -- waiting for them.")
    start = still = E.now_ms()
    talks = 0
    last_x, last_y = E.agent_xy(agent)
    while E.now_ms() - start < WAIT_MS:
        if (yield from _out()):
            return False
        if E.is_cinematic():
            yield from E.skip_cinematic()
            continue
        agent = E.find_npc(npc, *E.player_xy())
        if not agent or E.is_dead(agent) or E.dist_to(*E.agent_xy(agent)) <= CLOSE:
            return True
        x, y = E.agent_xy(agent)
        if E.distance(x, y, last_x, last_y) > 100:
            last_x, last_y = x, y
            still = E.now_ms()
        if E.fighting():
            yield
        elif E.now_ms() - still > STILL_MS:
            if npc == TOGO and talks < TOGO_TALKS and E.foes_near(x, y, 1500) == 0:
                talks += 1
                E.log(f"Master Togo has stopped -- talking to him (try {talks} of {TOGO_TALKS}).")
                yield from E.talk_to_npc(TOGO, x, y, "Master Togo")
                still = E.now_ms()
            else:
                E.move(x, y)
                yield from E.wait(500)
        else:
            yield from E.wait(500)
    E.log(f"{who} hasn't caught up in {WAIT_MS // 1000} s -- going on.")
    return True


# ---------------------------------------------------------------------------
# The end
# ---------------------------------------------------------------------------

def end() -> Gen:
    """Msn_VsEnd: Shiro's Construct and its Afflicted killed; the last dead ends the mission."""
    E.log("Shiro's Construct and the Afflicted at the west end.")
    E.set_at("Shiro's Construct")
    start = E.now_ms()
    while E.now_ms() - start < END_MS:
        if ended() or E.is_cinematic():
            break
        if (yield from E.mission_down()):
            return False
        if E.fighting():
            yield
        elif E.foes_near(*END, 2000) > 0 or E.dist_to(*END) > 600:
            E.move(*END)
            yield from E.wait(500)
        else:
            yield from E.wait(500)  # all dead: the mission's ending
    if ended() or E.is_cinematic():
        return True
    # Msn_MissionAwaitEnd(MAP, 60000): up to 60 s more for the cinematic or map change, fighting what comes
    E.log("Waiting up to 60 s for the mission to end.")
    deadline = E.now_ms() + 60000
    while E.now_ms() < deadline:
        if E.is_cinematic() or ended():
            return True
        if (yield from E.mission_down()):
            return False
        if E.fighting():
            yield
        else:
            yield from E.wait(500)
    return False
