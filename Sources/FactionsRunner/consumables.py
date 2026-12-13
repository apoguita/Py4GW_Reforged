"""Consumables and chests for the Factions runner.

A port of MasterVanquisherReforged's consumable block (`GwAu3_AddOns.au3`:
`_Vanquisher_ApplyConsumables` and the `_Vanquisher_Use*Buffered` functions it
calls) and `CheckForChest`, as ZaishenRunner's missions use them through
`Msn_MissionConsumables` (LegendaryGuardian's "Consumables" and "Open chests"
options). Each option is off by default, as in LegendaryGuardian.

The consumables run on the library's upkeep services (`BTUpkeepers.ConsumableService`
and `SummoningStoneService`) as BottingTree service trees; `service_steps` turns the
options into those services, with GwAu3's "use A, else B" choices kept through
`defer_to_model_ids`. What the move changes against GwAu3 is in the README's port
ledger. Chests stay a port of `CheckForChest`: no library owner opens chests.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Generator

from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.UIManager import UIManager
from Py4GWCoreLib.routines_src.behaviourtrees_src.upkeepers import BTUpkeepers

from . import engine as E

if TYPE_CHECKING:
    from Py4GWCoreLib.BottingTree import BottingTree

Gen = Generator[None, None, bool]


@dataclass(frozen=True)
class Options:
    """LegendaryGuardian's mission options (LG_Settings.au3 defaults: all off)."""

    conset: bool = False  # "Conset (armor, grail, essence)" -> $Bool_Conset
    pcons: bool = False  # "Pcons (candy corn, cupcake, ...)" -> $Bool_Bu
    summons: bool = False  # "Summons" -> $Bool_Stones
    birds_eye: bool = False  # "Bird's Eye Compass" -> $Bool_BirdsEye
    dp_removal: bool = False  # "Death penalty consumables" -> $Bool_Honeycomb
    res_scrolls: bool = False  # "Res scrolls in missions" -> $g_b_MsnResScrolls
    open_chests: bool = False  # "Open chests" -> $Bool_OpenChests


# ---------------------------------------------------------------------------
# Model ids (Vanquisher_Globals.au3, GwAu3_AddOns.au3)
# ---------------------------------------------------------------------------

ESSENCE_OF_CELERITY, ARMOR_OF_SALVATION, GRAIL_OF_MIGHT = 24859, 24860, 24861  # $Conset
TRIFECTA = 38619  # Heroes' Trifecta: a full conset in one, tried first
FEAST = 38618  # Empowering Feast: used before the separate pcons it holds
# $VANQUISHER_BU_MODEL_IDS, in order; the first FEAST_COUNT are what a feast gives
PCONS: tuple[int, ...] = (
    28432,  # Candy Corn
    22269,  # Birthday Cupcake
    28431,  # Candy Apple
    28436,  # Slice of Pumpkin Pie
    22752,  # Golden Egg
    17061,  # Bowl of Skalefin Soup
    35121,  # War Supplies
    17060,  # Drake Kabob
    17062,  # Pahnai Salad
)
FEAST_COUNT = 7
BIRDSEYE, INF_BIRDSEYE = 38614, 38616  # the library presets use the infinite one first, once per map
# $VANQUISHER_DEATH_MODEL_IDS, in eating order: party-wide first, then own from least to most removed
DP_REMOVERS: tuple[int, ...] = (22191, 30206, 26784, 21489, 28433, 30211, 35127, 21488, 19039, 6370)
DP_MIN_MORALE = -15  # $VANQUISHER_DP_MIN_MORALE, on GwAu3's scale (raw - 100)
STONE_RETRY_MS = 120000  # $VANQUISHER_STONE_RETRY_MS

LOCKPICK = 22751  # $ITEM_ID_Lockpicks
CHEST_RANGE = 1450.0  # CheckForChest's default
# $aChestID: chest gadget ids
CHEST_GADGETS = frozenset((
    65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 4576, 4577, 4578, 4579, 4580, 4581, 4582,
    6061, 6062, 6063, 6064, 6065, 7053, 8141,
))
# Ui_OpenChest(True) is a raw interact command in GwAu3 that needs no window. Reforged answers the chest's
# lockpick prompt instead, which only lands while that prompt is up (as Messaging's OpenChest handler does).
_OPEN_WITH_LOCKPICK = 2
CHEST_WINDOW_WAIT_MS = 1500  # per interact, for the lockpick prompt to come up
CHEST_INTERACT_TRIES = 3
CHEST_OPEN_RETRY_MS = 1500  # Messaging's OpenChest: send, wait 1.5 s, resend while the prompt stays up

SERVICE_PREFIX = "FactionsRunner:"


class _State:
    def __init__(self) -> None:
        self.opened_chests: set[int] = set()  # $OpenedChestAgentIDs, kept between goes as GwAu3's global is


_current = Options()  # what configure() last put on: read by the res scroll and the chests


def current_options() -> Options:
    return _current
_S = _State()


# ---------------------------------------------------------------------------
# _Vanquisher_ApplyConsumables, as library upkeep services
# ---------------------------------------------------------------------------

Step = tuple[str, Callable[[], object]]


def _consumable(model: int, *, defer_to: tuple[int, ...] = (), target_morale: int | None = None) -> Step:
    def build() -> object:
        return BTUpkeepers.ConsumableService(
            model,
            target_morale=target_morale,
            defer_to_model_ids=list(defer_to) if defer_to else None,
        )
    return (f"{SERVICE_PREFIX}Consumable:{model}", build)


def service_steps(options: Options) -> list[Step]:
    """The upkeep services for the options, in _Vanquisher_ApplyConsumables' order."""
    steps: list[Step] = []
    if options.birds_eye:  # _Vanquisher_UseBirdsEyeCompassBuffered (presets: once per map, infinite first)
        steps.append(_consumable(INF_BIRDSEYE))
        steps.append(_consumable(BIRDSEYE))
    if options.conset:  # _Vanquisher_UseConsetBuffered: the Trifecta when there is one, else the three
        steps.append(_consumable(TRIFECTA))
        for model in (ESSENCE_OF_CELERITY, ARMOR_OF_SALVATION, GRAIL_OF_MIGHT):
            steps.append(_consumable(model, defer_to=(TRIFECTA,)))
    if options.pcons:  # _Vanquisher_UseBUBuffered: the feast when there is one, else what it holds
        steps.append(_consumable(FEAST))
        for i, model in enumerate(PCONS):
            steps.append(_consumable(model, defer_to=(FEAST,) if i < FEAST_COUNT else ()))
    if options.summons:  # _Vanquisher_UseStonesBuffered
        steps.append((f"{SERVICE_PREFIX}SummoningStone",
                      lambda: BTUpkeepers.SummoningStoneService(retry_ms=STONE_RETRY_MS)))
    if options.dp_removal:  # _Vanquisher_UseDPRemovers: below -15 morale, in list order
        for i, model in enumerate(DP_REMOVERS):
            steps.append(_consumable(model, defer_to=DP_REMOVERS[:i], target_morale=100 + DP_MIN_MORALE))
    return steps


def configure(tree: "BottingTree", options: Options) -> None:
    """Put the options' services on the tree, in place of the ones set before, and turn
    HeroAI's resurrection scroll on or off with the res-scroll option.

    `SetServiceTrees` replaces every service tree, so the default party-wipe recovery
    that named planner steps add is put back the way `SetNamedPlannerSteps` adds it.
    Rebuilding the services keeps the planner and the blackboard: call it between ticks.
    """
    tree.SetServiceTrees(service_steps(options))
    tree.EnsurePartyWipeRecoveryService(
        default_step_name=lambda: (tree.GetNamedPlannerStepNames() or [None])[0],
    )
    tree.SetResurrectionScrollEnabled(options.res_scrolls)
    global _current
    _current = options


def renew_leases(tree: "BottingTree") -> None:
    """Every frame from the widget: while the bot runs with res scrolls on, HeroAI's scroll waits while
    RES_SCROLL_FOE_LIMIT or more foes are within FIGHT_RANGE and skips while a living member (our heroes
    included) has a res skill (Msn_ResScroll's conditions, the foe limit changed by the user). The lease lapses a
    few seconds after the bot stops."""
    if not _current.res_scrolls or not tree.IsStarted() or tree.IsPaused():
        return
    from Py4GWCoreLib.HeroAI import resurrection_scroll

    resurrection_scroll.lease_bot_policy(
        skip_if_res_available=True, enemies_within=E.FIGHT_RANGE, enemy_limit=E.RES_SCROLL_FOE_LIMIT
    )


def _party_dead() -> bool:
    """GetPartyDead outside a vanquish: our death alone counts."""
    return E.player_dead() or E.party_wiped()


# ---------------------------------------------------------------------------
# CheckForChest
# ---------------------------------------------------------------------------

def _lockpicks() -> int:
    return int(GLOBAL_CACHE.Inventory.GetModelCount(LOCKPICK) or 0)


def _nearest_chest(rng: float) -> int:
    best, best_d = 0, rng
    for agent_id in AgentArray.GetGadgetArray():
        if Agent.GetGadgetID(agent_id) not in CHEST_GADGETS:
            continue
        d = E.dist_to(*E.agent_xy(agent_id))
        if d <= best_d:
            best, best_d = int(agent_id), d
    return best


def _ground_items_near(x: float, y: float, rng: float) -> int:
    """_Vanquisher_GroundItemsNear: items lying on the ground within range of the spot."""
    return sum(1 for agent_id in AgentArray.GetItemArray() if E.distance(x, y, *E.agent_xy(agent_id)) <= rng)


def _answer_lockpick_prompt(chest: int) -> Gen:
    """Interact until the lockpick prompt is up, then answer "use lockpick" until it closes. True once it closed."""
    for _ in range(CHEST_INTERACT_TRIES):
        if not UIManager.IsLockedChestWindowVisible():
            Player.Interact(chest, False)
            start = E.now_ms()
            while not UIManager.IsLockedChestWindowVisible() and E.now_ms() - start < CHEST_WINDOW_WAIT_MS:
                if _party_dead():
                    return False
                yield from E.wait(100)
        if not UIManager.IsLockedChestWindowVisible():
            continue
        for _ in range(CHEST_INTERACT_TRIES):
            Player.SendDialog(_OPEN_WITH_LOCKPICK)
            yield from E.wait(CHEST_OPEN_RETRY_MS)
            if not UIManager.IsLockedChestWindowVisible():
                return True
    return False


def check_for_chest(rng: float = CHEST_RANGE) -> Gen:
    """CheckForChest: the nearest unopened chest in range walked to, opened with a lockpick, its drop waited for
    and looted (HeroAI picks up; we hold still till it's done). True if one was opened."""
    if not _current.open_chests or _party_dead() or _lockpicks() == 0:
        return False
    chest = _nearest_chest(rng)
    if not chest or chest in _S.opened_chests:
        return False
    _S.opened_chests.add(chest)
    E.log("Opening chest")
    # Walk all the way, open, then wait for the drop: it isn't there yet 0.5 s after opening from range
    cx, cy = E.agent_xy(chest)
    Player.Interact(chest, False)  # Agent_GoSignpost
    start = E.now_ms()
    limit = 5000 + E.dist_to(cx, cy) * 7
    while E.dist_to(cx, cy) > 150 and E.now_ms() - start < limit:
        if _party_dead():
            return True
        yield from E.wait(200)
    before = _ground_items_near(cx, cy, 600)
    if not (yield from _answer_lockpick_prompt(chest)):
        E.log("Chest didn't open (no lockpick prompt came up)")
        return True
    start = E.now_ms()
    while _ground_items_near(cx, cy, 600) <= before and E.now_ms() - start < 4000:
        yield from E.wait(200)
    yield from E.wait(300)
    # PickUpLoot: HeroAI's looting starts on its own once there's loot in range
    start = E.now_ms()
    while E.now_ms() - start < 1500 and not E.looting():
        yield
    while E.looting():
        yield
    return True
