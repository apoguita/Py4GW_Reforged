"""LegendaryGuardian's mission options on the library's owners.

- consumables: ``BTConsumables.Upkeep`` services (the presets carry each item's effect);
- summons: BottingTree's ``SummoningStonePartyService``;
- res scrolls: HeroAI's resurrection scroll (``resurrection_scroll_enabled_request``) with the
  bot's lease (``resurrection_scroll.lease_bot_policy``);
- chests: Messaging's ``OpenChest`` command (walks up, answers the lockpick prompt), the
  one HeroAI's "unlock chest" button sends.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from Py4GWCoreLib.Agent import Agent
from Py4GWCoreLib.AgentArray import AgentArray
from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.Routines import Routines
from Py4GWCoreLib.UIManager import UIManager
from Py4GWCoreLib.enums import GadgetModelID, ModelID, SharedCommandType
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.behaviourtrees_src.consumables import BTConsumables

from . import mission as M

if TYPE_CHECKING:
    from Py4GWCoreLib.BottingTree import BottingTree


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


# Item lists from Vanquisher_Globals.au3 and GwAu3_AddOns.au3
ESSENCE_OF_CELERITY = ModelID.Essence_Of_Celerity.value  # $Conset
ARMOR_OF_SALVATION = ModelID.Armor_Of_Salvation.value
GRAIL_OF_MIGHT = ModelID.Grail_Of_Might.value
TRIFECTA = ModelID.Heroes_Trifecta.value  # a full conset in one, tried first
FEAST = ModelID.Empowering_Feast.value  # used before the separate pcons it holds
# $VANQUISHER_BU_MODEL_IDS, in order; the first FEAST_COUNT are what a feast gives
PCONS: tuple[int, ...] = tuple(
    model.value
    for model in (
        ModelID.Candy_Corn,
        ModelID.Birthday_Cupcake,
        ModelID.Candy_Apple,
        ModelID.Slice_Of_Pumpkin_Pie,
        ModelID.Golden_Egg,
        ModelID.Bowl_Of_Skalefin_Soup,
        ModelID.War_Supplies,
        ModelID.Drake_Kabob,
        ModelID.Pahnai_Salad,
    )
)
FEAST_COUNT = 7
BIRDSEYE = ModelID.Birds_Eye_Compass.value  # the presets use the infinite one first, once per map
INF_BIRDSEYE = ModelID.Infinite_Birds_Eye_Compass.value
# $VANQUISHER_DEATH_MODEL_IDS, in eating order: party-wide first, then own from least to most removed
DP_REMOVERS: tuple[int, ...] = tuple(
    model.value
    for model in (
        ModelID.Four_Leaf_Clover,
        ModelID.Oath_Of_Purity,
        ModelID.Honeycomb,
        ModelID.Rainbow_Candy_Cane,
        ModelID.Pumpkin_Cookie,
        ModelID.Seal_Of_The_Dragon_Empire,
        ModelID.Shining_Blade_Ration,
        ModelID.Wintergreen_Candy_Cane,
        ModelID.Refined_Jelly,
        ModelID.Peppermint_Candy_Cane,
    )
)
DP_MIN_MORALE = -15  # $VANQUISHER_DP_MIN_MORALE, on GwAu3's scale (raw - 100)
STONE_RETRY_MS = 120000  # $VANQUISHER_STONE_RETRY_MS

LOCKPICK = ModelID.Lockpick.value  # $ITEM_ID_Lockpicks
CHEST_RANGE = 1450.0  # CheckForChest's default
CHEST_GADGETS = frozenset(int(chest) for chest in (  # $aChestID
    GadgetModelID.CHEST_KRYTAN, GadgetModelID.CHEST_ELONIAN, GadgetModelID.CHEST_MAGUUMA,
    GadgetModelID.CHEST_PHANTOM, GadgetModelID.CHEST_ASCALONIAN, GadgetModelID.CHEST_MINERS,
    GadgetModelID.CHEST_STEEL, GadgetModelID.CHEST_SHIVERPEAK, GadgetModelID.CHEST_DARKSTONE,
    GadgetModelID.CHEST_OBSIDIAN, GadgetModelID.CHEST_FORBIDDEN, GadgetModelID.CHEST_KURZICK,
    GadgetModelID.CHEST_STONEROOT, GadgetModelID.CHEST_SHING_JEA, GadgetModelID.CHEST_LUXON,
    GadgetModelID.CHEST_DEEP_JADE, GadgetModelID.CHEST_CANTHAN, GadgetModelID.CHEST_ANCIENT_ELONIAN,
    GadgetModelID.CHEST_ISTANI, GadgetModelID.CHEST_VABBI, GadgetModelID.CHEST_KOURNAN,
    GadgetModelID.CHEST_MARGONITE, GadgetModelID.CHEST_DEMONIC, GadgetModelID.CHEST_GENERIC,
))
CHEST_MS = 30000  # Messaging's OpenChest gives up after 30 s

SERVICE_PREFIX = "FactionsRunner:"

Step = tuple[str, Callable[[], object]]


class _State:
    current = Options()  # what configure() last put on: read by the res-scroll lease and the chests
    opened_chests: set[int] = set()  # $OpenedChestAgentIDs, kept between goes as GwAu3's global is


def current_options() -> Options:
    return _State.current


def _consumable(model: int, *, defer_to: tuple[int, ...] = (), target_morale: int | None = None) -> Step:
    def build() -> object:
        return BTConsumables.Upkeep(
            model,
            target_morale=target_morale,
            defer_to_model_ids=list(defer_to) if defer_to else None,
        )
    return (f"{SERVICE_PREFIX}Consumable:{model}", build)


def service_steps(options: Options) -> list[Step]:
    """The consumable services for the options, in _Vanquisher_ApplyConsumables' order."""
    steps: list[Step] = []
    if options.birds_eye:  # _Vanquisher_UseBirdsEyeCompassBuffered: once per map, infinite first
        steps.append(_consumable(INF_BIRDSEYE))
        steps.append(_consumable(BIRDSEYE, defer_to=(INF_BIRDSEYE,)))
    if options.conset:  # _Vanquisher_UseConsetBuffered: the Trifecta when there is one, else the three
        steps.append(_consumable(TRIFECTA))
        for model in (ESSENCE_OF_CELERITY, ARMOR_OF_SALVATION, GRAIL_OF_MIGHT):
            steps.append(_consumable(model, defer_to=(TRIFECTA,)))
    if options.pcons:  # _Vanquisher_UseBUBuffered: the feast when there is one, else what it holds
        steps.append(_consumable(FEAST))
        for i, model in enumerate(PCONS):
            steps.append(_consumable(model, defer_to=(FEAST,) if i < FEAST_COUNT else ()))
    if options.dp_removal:  # _Vanquisher_UseDPRemovers: below -15 morale, in list order
        for i, model in enumerate(DP_REMOVERS):
            steps.append(_consumable(model, defer_to=DP_REMOVERS[:i], target_morale=100 + DP_MIN_MORALE))
    return steps


def configure(tree: "BottingTree", options: Options) -> None:
    """Put the options on the tree, replacing the ones set before. Call between ticks.

    ``SetServiceTrees`` replaces every service, so the mission's own services are put back
    after the consumables (``mission_services``, set by the widget)."""
    tree.SetServiceTrees(service_steps(options))
    for add in _MissionServices.adders:
        add(tree)
    tree.EnsureSummoningStonePartyService(
        enabled=lambda: _State.current.summons,
        retry_cycle_delay_ms=float(STONE_RETRY_MS),
    )
    tree.blackboard['resurrection_scroll_enabled_request'] = options.res_scrolls  # applied next tick
    _State.current = options


class _MissionServices:
    adders: list[Callable[["BottingTree"], None]] = []


def mission_services(*adders: Callable[["BottingTree"], None]) -> None:
    """The services the mission always runs (recovery, leash, formations), re-added by ``configure``."""
    _MissionServices.adders = list(adders)


RES_SCROLL_FOE_LIMIT = 4  # Msn_ResScroll: read with fewer than this many foes near


def renew_leases(tree: "BottingTree") -> None:
    """Every frame from the widget: while the bot runs with res scrolls on, HeroAI's scroll waits while
    RES_SCROLL_FOE_LIMIT or more foes are within FIGHT_RANGE and skips while a living member (heroes
    included) has a res skill (Msn_ResScroll's conditions). The lease lapses a few seconds after the bot stops."""
    if not _State.current.res_scrolls or not tree.IsStarted() or tree.IsPaused():
        return
    from Py4GWCoreLib.HeroAI import resurrection_scroll

    resurrection_scroll.lease_bot_policy(
        skip_if_res_available=True, enemies_within=M.FIGHT_RANGE, enemy_limit=RES_SCROLL_FOE_LIMIT
    )


# ---------------------------------------------------------------------------
# CheckForChest
# ---------------------------------------------------------------------------

def _nearest_chest(rng: float) -> int:
    best, best_d = 0, rng
    for agent_id in AgentArray.GetGadgetArray():
        if int(agent_id) in _State.opened_chests or Agent.GetGadgetID(agent_id) not in CHEST_GADGETS:
            continue
        d = M.dist_to(M.agent_xy(agent_id))
        if d <= best_d:
            best, best_d = int(agent_id), d
    return best


def _open_chest_running(email: str) -> bool:
    _, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(email)
    return message is not None and int(message.Command) == int(SharedCommandType.OpenChest)


def check_for_chest(rng: float = CHEST_RANGE) -> BehaviorTree:
    """CheckForChest: the nearest unopened chest in range opened with a lockpick, then held still
    while HeroAI loots it. Succeeds whether or not there was one."""
    def _make() -> M.Tick:
        st = {"chest": 0, "start": 0, "sent": False}

        def _tick(node: BehaviorTree.Node) -> M.State:
            email = str(Player.GetAccountEmail() or "")
            if not st["sent"]:
                if (not _State.current.open_chests or not email or Routines.Checks.Player.IsDead()
                        or int(GLOBAL_CACHE.Inventory.GetModelCount(LOCKPICK) or 0) == 0):
                    return M.SUCCESS
                chest = _nearest_chest(rng)
                if not chest:
                    return M.SUCCESS
                _State.opened_chests.add(chest)
                M.log("Opening chest")
                GLOBAL_CACHE.ShMem.SendMessage(email, email, SharedCommandType.OpenChest, (chest, 1, 0, 0))
                st["chest"], st["start"], st["sent"] = chest, M.now_ms(), True
                return M.RUNNING
            elapsed = M.now_ms() - int(st["start"])
            if elapsed < 1000 or (elapsed < CHEST_MS + 5000 and (
                    _open_chest_running(email) or UIManager.IsLockedChestWindowVisible())):
                return M.RUNNING
            if elapsed < CHEST_MS + 10000 and M.looting(node):  # HeroAI picks up the drop
                return M.RUNNING
            return M.SUCCESS

        return _tick

    return M.loop("CheckForChest", _make)
