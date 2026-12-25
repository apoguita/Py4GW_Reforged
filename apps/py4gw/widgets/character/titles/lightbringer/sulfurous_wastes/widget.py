import os
import sys
import time
from typing import Callable

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.agents import BTAgents
from py4gw.engine.bot_building.steps.behaviour_trees.composite import BTComposite
from py4gw.engine.bot_building.steps.behaviour_trees.map import BTMap
from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
from py4gw.engine.bot_building.steps.behaviour_trees.party import BTParty
from py4gw.engine.bot_building.steps.behaviour_trees.player import BTPlayer
from py4gw.engine.bot_building.supplies.bag_check import ANY_ID_KITS
from py4gw.engine.bot_building.supplies.bag_check import BagCheck
from py4gw.engine.bot_building.supplies.bag_check import BagLimits
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.bot_building.team.hero_team import HeroTeam
from py4gw.engine.bot_building.team.party_mode import PartyMode
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Listeners import Listeners
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.title_enums import TITLE_TIERS
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

MODULE_NAME = "Lightbringer-Sunspear Sulfurous Wastes"

_RANGE_AGGRO = Range.Earshot.value 
_BLESSING_PRE_DIALOG_WAIT_MS = 8_000 


class BotSettings:
    BOT_NAME             = "Lightbringer-Sunspear Sulfurous Wastes"
    OUTPOST_TO_TRAVEL    = 545    # Remains of Sahlahja
    EXPLORABLE_TO_TRAVEL = 444    # The Sulfurous Wastes
    COORD_TO_EXIT_MAP    = (2200.0, -4900.0)   # Walk from outpost gate into explorable

    # Sunspear Undead Blessing NPC (near junundu entrance)
    SUNSPEAR_NPC_COORDS = (-660.0, 16000.0)
    SUNSPEAR_DIALOG_1   = 0x83
    SUNSPEAR_DIALOG_2   = 0x85

    # Junundu wurm burrow entry point (gadget agent)
    JUNUNDU_ENTRY_COORDS = (-615.0, 13450.0)

    # Lightbringer Margonite Blessing NPC (mid-run, before margonite groups)
    LB_NPC_COORDS = (-20600.0, 7270.0)
    LB_DIALOG     = 0x85

    # Tome pickup: pick up + drop to trigger quest update
    TOME_COORDS = (-21300.0, -14000.0)

    # Boss spawn trigger item
    BOSS_SPAWN_APPROACH = (-16000.0, -13100.0)
    BOSS_SPAWN_COORDS   = (-18180.0, -13540.0)

    # Pass-through path between groups 4 and 5 — enemies here are unreachable;
    # HeroAI is disabled and heroes are flagged forward during traversal.
    PASS_THROUGH_COORDS: list[tuple[float, float]] = [
        (-5553.0,  11502.0),
        (-9904.0,  12412.0),
        (-12235.0, 10215.0),
        (-13478.0, 8572.0),
    ]

    # 31 combat group positions as (x, y, label)
    COMBAT_GROUPS: list[tuple[float, float, str]] = [
        (-800.0,    12000.0,  "First Undead Group 1"),
        (-1700.0,   9800.0,   "First Undead Group 2"),
        (-3000.0,   10900.0,  "Second Undead Group 1"),
        (-4500.0,   11500.0,  "Second Undead Group 2"),
        (-5500.0,   11250.0,  "Second Undead Group 3"),
        (-13250.0,  6750.0,   "Third Undead Group"),
        (-22000.0,  9000.0,   "First Margonite Group 1"),
        (-22350.0,  11100.0,  "First Margonite Group 2"),
        (-19000.0,  5700.0,   "Djinn Group 1"),
        (-20800.0,  600.0,    "Djinn Group 2"),
        (-22000.0,  -1200.0,  "Djinn Group 3"),
        (-21500.0,  -6000.0,  "Undead Ritualist Boss 1"),
        (-20400.0,  -7400.0,  "Undead Ritualist Boss 2"),
        (-19500.0,  -9500.0,  "Undead Ritualist Boss 3"),
        (-22000.0,  -9400.0,  "Third Margonite Group 1"),
        (-22800.0,  -9800.0,  "Third Margonite Group 2"),
        (-23000.0,  -10600.0, "Fourth Margonite Group 1"),
        (-23150.0,  -12250.0, "Fourth Margonite Group 2"),
        (-22800.0,  -13500.0, "Fifth Margonite Group 1"),
        (-21300.0,  -14000.0, "Fifth Margonite Group 2"),
        (-22800.0,  -13500.0, "Sixth Margonite Group 1"),
        (-23000.0,  -10600.0, "Sixth Margonite Group 2"),
        (-21500.0,  -9500.0,  "Sixth Margonite Group 3"),
        (-21000.0,  -9500.0,  "Seventh Margonite Group 1"),
        (-19500.0,  -8500.0,  "Seventh Margonite Group 2"),
        (-22000.0,  -9400.0,  "Temple Monolith Group 1"),
        (-23000.0,  -10600.0, "Temple Monolith Group 2"),
        (-22800.0,  -13500.0, "Temple Monolith Group 3"),
        (-19500.0,  -13100.0, "Temple Monolith Group 4"),
        (-18000.0,  -13100.0, "Temple Monolith Group 5"),
        (-18000.0,  -13100.0, "Margonite Boss Group"),
    ]

    TEXTURE = os.path.join(
        PySystem.Console.get_projects_path(),
        "apps", "py4gw", "engine", "basics", "assets", "textures", "Skill_Icons", "[1813] - Lightbringer.jpg",
    )


# ── Globals ─────────────────────────────────────────────────────────────────────
_botting_tree: BottingTree | None = None
_diag_timer = ThrottledTimer(3000)  # diagnostic log every 3 s

# ── Party mode (Single Account with Heroes / Multiboxing) ────────────────────────
INI_PATH     = "Widgets/Automation/Bots/Farmers/Titles/Lightbringer-Sunspear Sulfurous Wastes"
INI_FILENAME = "Lightbringer-Sunspear_Sulfurous_Wastes.ini"

_settings_ini    = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")


def _rebuild_tree_for_party_mode() -> None:
    """Drop the tree, so _get_bot() builds one for the new party mode."""
    global _botting_tree
    if _botting_tree is not None and _botting_tree.IsStarted():
        _botting_tree.Stop()
    _botting_tree = None


_BOT_SCRIPT_DIR   = os.path.join(PySystem.Console.get_projects_path(), "Widgets", "Automation", "Bots", "Farmers", "Titles")  # Kept from before this was a widget, so saved files are still found.
_hero_team = HeroTeam(file=os.path.join(_BOT_SCRIPT_DIR, f"{BotSettings.BOT_NAME} Heroes.json"), default_templates={})
_party_mode = PartyMode(_settings_ini, _hero_team)
_bag_limits = BagLimits(_settings_ini, kits=ANY_ID_KITS)


# ── BT Node builders ────────────────────────────────────────────────────────────

def _setup_heroai_junundu_node() -> BehaviorTree:
    """
    After entering the wurm:
    1. Force HeroAI to rediscover the JununduWurm build by clearing both the
       class-level scan cache and the instance-level build caches on HeroAI's
       own BuildRegistry — no widget restart required.
    2. Block skill slot 8 (Leave Junundu) in HeroAI options so it is never fired.
    """
    def _configure():
        from py4gw.engine.bot_building.build_base.build_mgr import BuildRegistry

        # 1. Clear the class-level filesystem scan cache.
        BuildRegistry.ClearCache()

        # 2. Find HeroAI's BuildRegistry instance via sys.modules and clear
        #    its per-instance build caches so _iter_matchable_builds rescans.
        for module in list(sys.modules.values()):
            heroai_build_obj = getattr(module, "heroai_build", None)
            if heroai_build_obj is None:
                continue
            registry = getattr(heroai_build_obj, "_build_registry", None)
            if registry is None:
                continue
            registry._cached_runtime_builds = None
            registry._cached_match_only_builds = None
            registry._cached_runtime_matchable_builds = None
            registry._cached_match_only_matchable_builds = None
            break

        # 3. Block Leave Junundu (slot 8, index 7) in HeroAI options.
        email = str(Player.GetAccountEmail() or "")
        if not email:
            PySystem.Console.Log(MODULE_NAME, "[JununduSetup] No account email — skipping skill toggle.", PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.SUCCESS
        options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(email)
        if options is None:
            PySystem.Console.Log(MODULE_NAME, "[JununduSetup] HeroAI options not found — skipping skill toggle.", PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.SUCCESS
        skills = getattr(options, "Skills", None)
        if skills is not None:
            for i in range(min(7, len(skills))):
                skills[i] = True   # enable slots 1-7
            if len(skills) > 7:
                skills[7] = False  # block slot 8 = Leave Junundu (1443)
            PySystem.Console.Log(MODULE_NAME, f"[JununduSetup] Skills configured: slots 1-7 enabled, slot 8 blocked. len={len(skills)}", PySystem.Console.MessageType.Info)
        else:
            PySystem.Console.Log(MODULE_NAME, "[JununduSetup] options.Skills is None — skill toggle skipped.", PySystem.Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(email, options)
        PySystem.Console.Log(MODULE_NAME, "[JununduSetup] HeroAI setup complete. Registry caches cleared.", PySystem.Console.MessageType.Success)
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(_configure, name="SetupHeroAIJunundu"))


def _set_party_combat_node(enabled: bool, *, name: str = "") -> BehaviorTree:
    """Toggle HeroAIOptions.Combat directly (via shared memory) for every active account,
    including the leader's own email.

    KNOWN INCOMPLETE for the leader: BottingTree's own ticks.py calls
    EnsureHeroAIOptionsEnabled() every tick while headless HeroAI is enabled, which
    treats Combat=False on the LOCAL account as a policy violation and force-writes
    it back to True before the next frame (apps/py4gw/engine/bot_building/botting_tree/heroai.py,
    _heroai_options_match_runtime_policy/RestoreHeroAIOptions) — so this write does
    not actually stop the leader from fighting the unreachable hill enemies during
    pass-through. It is still correct and load-bearing for every ALT, which has no
    such self-heal running against it.

    Do NOT "fix" this by calling BottingTree.EnableHeroAITree/DisableHeroAITree for
    the leader instead — tried and reverted. SetHeadlessHeroAIEnabled() (which that
    calls) unconditionally calls _sync_multibox_heroai_widget(), which broadcasts
    SharedCommandType.DisableWidget/EnableWidget for "HeroAI" to every OTHER account
    whenever multibox mode is on — so it doesn't just disable the leader's own
    combat, it shuts off every alt's actual "HeroAI" widget (Following included, not
    just Combat) for as long as the leader's toggle is off. Confirmed broken live.
    The real fix needs a way to suppress just the leader's own combat engagement
    without touching headless_heroai's enabled state at all — not yet found; see
    [[project-lbss-bot]] before attempting this again.
    """
    node_name = name or ("EnableCombat" if enabled else "DisableCombat")

    def _apply(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        seen: set[str] = set()

        local_email = str(Player.GetAccountEmail() or "").strip()
        if local_email:
            local_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(local_email)
            if local_options is not None:
                local_options.Combat = bool(enabled)
                GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(local_email, local_options)
                seen.add(local_email)

        for account, options in GLOBAL_CACHE.ShMem.GetAllActiveAccountHeroAIPairs(sort_results=False):
            email = str(getattr(account, "AccountEmail", "") or "")
            if not email or email in seen:
                continue
            seen.add(email)
            options.Combat = bool(enabled)
            GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(email, options)
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(_apply, name=node_name))


def _explorable_guarded(name: str, child: BehaviorTree) -> BehaviorTree:
    """Only run child while actually on the farm's own explorable map.

    Ported from Shards Of Orr's _map_guarded_point. Named planner steps can be
    resumed directly from the BottingTree UI's "Start At" dropdown (or after a
    party-wipe-recovery restart) — without this gate, resuming a fight/pickup
    step while still at the outpost would call BTMovement.Move with raw
    explorable coordinates from the wrong map instead of failing loudly. LBSS
    has a single explorable (no multi-level progression), so unlike Shards Of
    Orr's version this only needs the "still on the active map" branch, not a
    skip_if_in_maps list for already-passed levels.
    """
    return BT.Sequence(
        name=name,
        children=[
            BT.IsCurrentMap(map_id=BotSettings.EXPLORABLE_TO_TRAVEL, log=False),
            child,
        ],
    )


def _junundu_pass_through_node(path: list[tuple[float, float]]) -> BehaviorTree:
    """Move through path with a narrow stretch where unreachable enemies sit on a hill
    above: with combat left on, every account (leader and, in multibox, every alt) stops
    to try to fight them and never manages to kill any of them. Combat is suppressed for
    the whole party via _set_party_combat_node, while Following stays on so everyone keeps
    walking through rather than getting stuck fighting.

    The disable is reasserted before every waypoint but the last, rather than once at the
    start: an alt that's already mid-attack or gets aggro'd right as it enters the stretch
    may not have that interrupted by the flag alone, so re-applying it periodically
    corrects that within one waypoint instead of leaving combat effectively on for the
    whole pass-through.

    Combat is re-enabled before the FINAL leg, not after the whole path: re-enabling only
    once fully done left just the short hop into the next fight for HeroAIOptions.Combat=True
    to actually land on every account, and it wasn't reliably ready in time (some accounts
    just didn't resume fighting on the next group). Flipping it back on a whole waypoint-leg
    earlier gives it that entire leg's travel time to settle instead of almost none.
    """
    wp_nodes: list[BehaviorTree] = []
    last_index = len(path) - 1
    for i, (wx, wy) in enumerate(path):
        if i < last_index:
            wp_nodes.append(_set_party_combat_node(False, name="DisableCombatForPassThrough"))
        else:
            wp_nodes.append(_set_party_combat_node(True, name="EnableCombatBeforeFinalLeg"))
        wp_nodes.append(BTMovement.Move(wx, wy, pause_on_combat=False))
        if i < last_index:
            wp_nodes.append(_maybe_revive_during_pass_through_node(f"PassThroughRevive{i}"))

    return BTComposite.Sequence(*wp_nodes, name="PassThroughPath")


def _junundu_fight_node(x: float, y: float, label: str = "") -> BehaviorTree:
    """Move to (x,y) and wait for HeroAI to clear the group."""
    node_label = label or f"{int(x)},{int(y)}"

    def _start(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        PySystem.Console.Log(MODULE_NAME, f"[Planner] → {node_label} ({x:.0f},{y:.0f})", PySystem.Console.MessageType.Info)
        return BehaviorTree.NodeState.SUCCESS

    return BTComposite.Sequence(
        BehaviorTree.ActionNode(_start, name="Start"),
        BTMovement.Move(x, y, pause_on_combat=False),
        BTAgents.WaitUntilOutOfCombat(range=_RANGE_AGGRO, timeout_ms=120000),
        _revive_dead_party_node(name=f"RevivePartyAfter_{node_label}"),
        name=f"JFight_{node_label}",
    )


def _sunspear_blessing_node() -> BehaviorTree:
    """Move to the Sunspear NPC and take both dialog steps.

    Ported straight from Shards of Orr's own blessing pickup: a bare
    BT.MoveAndDialog(..., multi_account=True, log=True), no failure-catching
    wrapper around it. Previously this went through a _resilient_dialog_node
    Selector+Succeeder wrapper, because a multi-account dialog dispatch timeout
    is a FAILURE, and this repo's SequenceNode resets to its first child on
    FAILURE — which used to mean an unabsorbed timeout here reset the *entire*
    farm loop back to the outpost. Now that the farm run uses named planner
    steps (_build_farm_sequence), an unrecovered FAILURE only restarts this one
    named step, the same protection Shards of Orr already gets from its own
    named steps — the wrapper was redundant once that landed.

    A flat wait before each dialog call (replacing the old wait wedged *between*
    the two calls) gives every account time to actually arrive and settle before
    the multi-account dispatch fires, instead of firing the moment the leader
    arrives and forcing the broadcast to time out on anyone still catching up —
    that race was the actual disconnect risk, not the dialog call itself.
    """
    xy = BotSettings.SUNSPEAR_NPC_COORDS
    multi_account = _party_mode.multibox
    return BT.Sequence(
        name="SunspearBlessing",
        children=[
            BT.Wait(_BLESSING_PRE_DIALOG_WAIT_MS),
            BT.MoveAndDialog(xy, dialog_id=BotSettings.SUNSPEAR_DIALOG_1, multi_account=multi_account, log=True),
            BT.Wait(_BLESSING_PRE_DIALOG_WAIT_MS),
            BT.MoveAndDialog(xy, dialog_id=BotSettings.SUNSPEAR_DIALOG_2, multi_account=multi_account, log=True),
        ],
    )


def _enter_junundu_node() -> BehaviorTree:
    """Walk to the wurm burrow and transform.

    Multiboxing: BT.MoveAndInteractWithGadget's multi_account mode makes the
    leader interact first, then dispatches the same gadget interaction to
    every other account in the same map instance in turn — each alt actually
    transforms into its own wurm, instead of only the leader doing so while
    alts stand there in human form.
    """
    x, y = BotSettings.JUNUNDU_ENTRY_COORDS

    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if _party_mode.multibox:
            # Like the blessing dialogs (see _sunspear_blessing_node), an unrecovered
            # FAILURE here now only resets this node's own named planner step ("Enter
            # Junundu"), not the whole farm loop, now that the run uses named steps —
            # so this fallback is no longer load-bearing the way it used to be. Left
            # in place since it wasn't part of the blessing-dialog change; its default
            # 90s timeout is generous but not infinite, so there's no real cost to
            # keeping it.
            return BT.Selector(
                name="EnterJununduMultibox",
                children=[
                    BT.MoveAndInteractWithGadget(
                        pos=(x, y),
                        search_distance=300.0,
                        interaction_distance=300.0,
                        account_settle_ms=3000,
                        multi_account=True,
                        include_self=True,
                        log=True,
                    ),
                    BT.Sequence(
                        name="EnterJununduMultiboxTimedOut",
                        children=[
                            BT.LogMessage(
                                message="EnterJunundu: gadget dispatch to one or more accounts timed out; continuing without resetting the run.",
                                module_name=MODULE_NAME,
                            ),
                            BT.Succeeder(name="EnterJununduMultiboxTimedOutContinue"),
                        ],
                    ),
                ],
            )
        return BTComposite.Sequence(
            BTMovement.Move(x, y, pause_on_combat=False),
            BTPlayer.Wait(2000),
            BTMovement.InteractWithGadgetAtXY(x, y, target_distance=300.0),
            BTPlayer.Wait(3500),
            name="EnterJununduSingleAccount",
        )

    return BehaviorTree(BehaviorTree.SubtreeNode(_build, name="EnterJunundu"))


def _lb_blessing_node() -> BehaviorTree:
    """Lightbringer Margonite Blessing, mid-run. See _sunspear_blessing_node for why this
    is now a bare BT.MoveAndDialog(multi_account=...), matching Shards of Orr, instead of
    going through a failure-catching wrapper."""
    xy = BotSettings.LB_NPC_COORDS

    return BTComposite.Sequence(
        BT.Wait(_BLESSING_PRE_DIALOG_WAIT_MS),
        BT.MoveAndDialog(xy, dialog_id=BotSettings.LB_DIALOG, multi_account=_party_mode.multibox, log=True),
        name="LightbringerBlessing",
    )


def _pickup_and_drop_node(x: float, y: float) -> BehaviorTree:
    return BTComposite.Sequence(
        BTMovement.Move(x, y, pause_on_combat=False),
        BTPlayer.Wait(500),
        BTAgents.TargetNearestItemXY(x, y, 200.0),
        BTPlayer.InteractTarget(),
        BTPlayer.Wait(2000),
        BTParty.DropBundle(),
        BTPlayer.Wait(1000),
        name=f"PickupAndDrop({int(x)},{int(y)})",
    )


def _boss_spawn_trigger_node(x: float, y: float) -> BehaviorTree:
    """Move to the boss spawn gadget and interact with it to trigger the boss group.

    InteractWithGadgetAtXY does not move — it searches for the nearest gadget within
    target_distance of the coordinates it's given and interacts, assuming the
    preceding Move already put the player in range. Both steps target the same
    verified approach point for that reason; giving them different coordinates
    (Move to one spot, then search for the gadget ~480 units away near the original
    BOSS_SPAWN_COORDS) is what was making the player walk back and forth between them.
    """
    approach_x, approach_y = -18191.19, -13059.67
    return BTComposite.Sequence(
        BTMovement.Move(approach_x, approach_y, pause_on_combat=False),
        BTPlayer.Wait(500),
        BTMovement.InteractWithGadgetAtXY(x, y, target_distance=300.0),
        BTPlayer.Wait(2000),
        name=f"BossSpawnTrigger({int(x)},{int(y)})",
    )


# ── Hero setup nodes ─────────────────────────────────────────────────────────────


def _combat_mode_node() -> BehaviorTree:
    def _get_mode(node: BehaviorTree.Node) -> BehaviorTree:
        return _get_bot().Config.Aggressive(
            multi_account=_party_mode.multibox,
            account_isolation=not _party_mode.multibox,
        )

    return BehaviorTree(
        BehaviorTree.SubtreeNode(_get_mode, name="ConfigureCombatMode")
    )


def _party_is_fully_alive() -> bool:
    hero_count = GLOBAL_CACHE.Party.GetHeroCount()
    for pos in range(1, hero_count + 1):
        hero_agent_id = GLOBAL_CACHE.Party.Heroes.GetHeroAgentIDByPartyPosition(pos)
        if hero_agent_id > 0 and not Agent.IsAlive(hero_agent_id):
            return False

    for account in active_accounts():
        agent_data = getattr(account, "AgentData", None)
        agent_id = int(getattr(agent_data, "AgentID", 0) or 0)
        if agent_id > 0 and not Agent.IsAlive(agent_id):
            return False

    return True


def _find_dead_party_member_position() -> tuple[float, float] | None:
    """Return the (x, y) of the first dead hero or active account found, or None if
    everyone's alive (or no position can be resolved for the one that's dead)."""
    hero_count = GLOBAL_CACHE.Party.GetHeroCount()
    for pos in range(1, hero_count + 1):
        hero_agent_id = GLOBAL_CACHE.Party.Heroes.GetHeroAgentIDByPartyPosition(pos)
        if hero_agent_id > 0 and not Agent.IsAlive(hero_agent_id):
            return Agent.GetXY(hero_agent_id)

    for account in active_accounts():
        agent_data = getattr(account, "AgentData", None)
        agent_id = int(getattr(agent_data, "AgentID", 0) or 0)
        if agent_id > 0 and not Agent.IsAlive(agent_id):
            return Agent.GetXY(agent_id)

    return None


def _wait_until_party_alive_or_fail(*, name: str, timeout_ms: int) -> BehaviorTree:
    def _check(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if _party_is_fully_alive():
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name=name, condition_fn=_check, throttle_interval_ms=500, timeout_ms=timeout_ms))


def _revive_dead_party_attempt(attempt_number: int) -> BehaviorTree:
    """One pass: if anyone's dead, walk back to their corpse and give Junundu Wail a
    chance to fire — JununduWurm.ProcessSkillCasting casts it on priority whenever
    _has_dead_party_member_nearby() is true (apps/py4gw/builds/any_profession/junundu_wurm.py),
    but only once the reviver is actually close enough — then re-check. Fails (so the
    enclosing Selector tries the next attempt) if the party is still not fully alive
    once the wait times out.
    """

    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if _party_is_fully_alive():
            return BT.Succeeder(name=f"RevivePartyAttempt{attempt_number}AllAlive")

        corpse_xy = _find_dead_party_member_position()
        if corpse_xy is None:
            return BT.Succeeder(name=f"RevivePartyAttempt{attempt_number}NoCorpseFound")

        return BT.Sequence(
            name=f"RevivePartyAttempt{attempt_number}ReturnToCorpse",
            children=[
                BTMovement.Move(corpse_xy[0], corpse_xy[1], pause_on_combat=False),
                _wait_until_party_alive_or_fail(name=f"RevivePartyAttempt{attempt_number}WaitAfterReturn", timeout_ms=10000),
            ],
        )

    return BehaviorTree(BehaviorTree.SubtreeNode(_build, name=f"RevivePartyAttempt{attempt_number}"))


def _revive_dead_party_node(*, name: str, max_attempts: int = 3) -> BehaviorTree:
    """If anyone (hero or, in multibox, an active account) is dead, walk back to their
    corpse and wait for Junundu Wail to revive them, then continue.

    WaitUntilOutOfCombat alone just holds position where the fight ended — if the
    corpse is out of range of that spot, the group never gets back close enough to
    revive it and just moves on missing a member. This actively returns to wherever
    the corpse actually is instead. Retries up to max_attempts (another death, Wail
    still on recharge, etc. can each cost an attempt without anyone actually being
    unrecoverable), then gives up and continues rather than blocking the run forever.

    Selector, not left to fail outright: this repo's SequenceNode resets to child 0
    on FAILURE, all the way up through every enclosing Sequence — so an unabsorbed
    failure here would reset the entire farm loop back to the outpost instead of
    just leaving one account behind. Logged so it's visible when it happens.
    """
    attempts = [_revive_dead_party_attempt(n) for n in range(1, max_attempts + 1)]
    attempts.append(
        BT.Sequence(
            name=f"{name}GaveUp",
            children=[
                BT.LogMessage(
                    message=f"{name}: a party member is still dead after {max_attempts} attempt(s) to return to them; continuing without resetting the run.",
                    module_name=MODULE_NAME,
                ),
                BT.Succeeder(name=f"{name}GaveUpContinue"),
            ],
        )
    )

    return BT.Selector(name=name, children=attempts)


def _maybe_revive_during_pass_through_node(name: str) -> BehaviorTree:
    """Check for a dead teammate between pass-through waypoints.

    Combat is deliberately suppressed (HeroAIOptions.Combat = False) for most of the
    pass-through, to stop the party fighting the unreachable hill enemies — but the
    standard "HeroAI" widget gates BOTH HandleCombat and HandleOutOfCombat behind that
    same Combat flag, so Wail can't fire at all while it's off, even after walking
    back to the corpse. If someone died during the no-combat stretch, briefly
    re-enable combat, run the normal revive-and-return logic, then re-suppress combat
    before continuing the rest of the path.
    """

    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if _party_is_fully_alive():
            return BT.Succeeder(name=f"{name}AllAlive")
        return BT.Sequence(
            name=f"{name}ReviveThenResumeSuppression",
            children=[
                _set_party_combat_node(True, name=f"{name}EnableCombatForRevive"),
                _revive_dead_party_node(name=f"{name}Revive"),
                _set_party_combat_node(False, name=f"{name}ResumeCombatSuppression"),
            ],
        )

    return BehaviorTree(BehaviorTree.SubtreeNode(_build, name=name))


# ── Merchant rules / inventory maintenance ─────────────────────────────────────────
# Ported from Shards Of Orr BT test.py's InventoryCheckAndMaintenance()/StartupInventoryCheck()
# and the _inventory_* helpers around it. Query real inventory state locally on every
# active account, and if anyone is below threshold, run MerchantRules across the whole
# party at the outpost.


def _inventory_check_and_maintenance_node() -> BehaviorTree:
    """With heroes nobody leaves the party: the heroes would have to be added again."""

    def _leave_party(_node: BehaviorTree.Node) -> BehaviorTree:
        return BT.LeaveParty() if _party_mode.multibox else BT.Succeeder("KeepHeroes")

    def _form_party(_node: BehaviorTree.Node) -> BehaviorTree:
        return _party_mode.form_party_node() if _party_mode.multibox else BT.Succeeder("KeptHeroes")

    bags = BagCheck(
        MODULE_NAME,
        _bag_limits,
        get_tree=lambda: _botting_tree,
        go_to_merchant=lambda _key: BT.Subtree("Leave Party", _leave_party),
        come_back=lambda _key: BT.Subtree("Form Party Again", _form_party),
    )
    return BT.Sequence(
        name="Inventory Check And Maintenance At Outpost",
        children=[BT.IsCurrentMap(map_id=BotSettings.OUTPOST_TO_TRAVEL, log=False), bags.check()],
    )


def _resign_node() -> BehaviorTree:
    return return_all_accounts(
        BotSettings.OUTPOST_TO_TRAVEL,
        "Remains Of Sahlahja",
        (BotSettings.EXPLORABLE_TO_TRAVEL,),
        "end_of_run",
        multi_account=_party_mode.multibox,
    )


# ── Farm sequence ────────────────────────────────────────────────────────────────

def _build_farm_sequence() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Named, individually-resumable planner steps (same shape Shards Of Orr BT test.py
    uses: get_execution_steps() -> list[(step_name, zero-arg builder)]), passed straight
    into BottingTree.Create(main_routine=..., repeat=True).

    Every entry pairs a name with a callable that builds a fresh BehaviorTree, not a
    pre-built tree object: BottingTreePlannerMixin rebuilds the whole named-step tree
    whenever the user (or the party-wipe-recovery service) restarts from a step, and a
    stale, already-ticked node instance carried across that rebuild could keep leftover
    internal state. Building fresh each time avoids that.

    Picking "Start At: Fight Group 12" from the BottingTree UI (or after a crash) skips
    every earlier step entirely rather than re-running it, so only pick a resume point at
    a stage whose prerequisites (party formed, hard mode set, transformed into the
    Junundu, relevant blessing already taken) are actually already true. This also means
    an unrecovered FAILURE deep in one step (e.g. every revive attempt exhausted) now only
    restarts that named step via ticks.py's "Restarting the current named step" path,
    not the whole farm loop back to the outpost - a side benefit of naming steps at all,
    independent of manual navigation.
    """
    G = BotSettings.COMBAT_GROUPS
    sx, sy = BotSettings.BOSS_SPAWN_APPROACH

    def _initial_setup() -> BehaviorTree:
        # One-time setup (party setup is flag-guarded; travel and hard-mode are idempotent).
        # Party mode (multi_account / isolation) must be applied before party setup, since
        # summoning/inviting alts relies on isolation already being disabled in shared memory.
        return BTComposite.Sequence(
            BTMap.TravelToOutpost(outpost_id=BotSettings.OUTPOST_TO_TRAVEL),
            _combat_mode_node(),
            _party_mode.form_party_once_node(),
            BTMap.SetHardMode(hard_mode=True),
            name="InitialSetup",
        )

    def _travel_and_enter_explorable() -> BehaviorTree:
        return BTComposite.Sequence(
            BTMap.TravelToOutpost(outpost_id=BotSettings.OUTPOST_TO_TRAVEL),
            BTMovement.MoveAndExitMap(
                x=BotSettings.COORD_TO_EXIT_MAP[0],
                y=BotSettings.COORD_TO_EXIT_MAP[1],
                target_map_id=BotSettings.EXPLORABLE_TO_TRAVEL,
            ),
            name="TravelAndEnterExplorable",
        )

    def _ensure_combat_enabled_for_junundu() -> BehaviorTree:
        # Best-effort: the standard "HeroAI" widget that drives multibox alts gates its
        # entire out-of-combat tick (apps/py4gw/widgets/party/team/heroai/widget.py:HandleOutOfCombat)
        # behind HeroAIOptions.Combat -- if that's off for an alt, ProcessOOC() (and so
        # Wail-on-a-dead-teammate, see Junundu_Wurm.py) never runs for them at all. Force
        # it on (and re-enable the leader's own Headless HeroAI) for every active account
        # here, up front, rather than relying on whatever state each client already
        # happened to be left in.
        return _set_party_combat_node(True, name="EnsureCombatEnabledForJunundu")

    def _boss_spawn_approach_and_trigger() -> BehaviorTree:
        return _explorable_guarded(
            "BossSpawnApproachAndTriggerMapGuard",
            BTComposite.Sequence(
                BTMovement.Move(sx, sy, pause_on_combat=False),
                _boss_spawn_trigger_node(BotSettings.BOSS_SPAWN_COORDS[0], BotSettings.BOSS_SPAWN_COORDS[1]),
                name="BossSpawnApproachAndTrigger",
            ),
        )

    def _tome_pickup() -> BehaviorTree:
        return _explorable_guarded(
            "TomePickupMapGuard",
            _pickup_and_drop_node(BotSettings.TOME_COORDS[0], BotSettings.TOME_COORDS[1]),
        )

    def _pass_through_to_group_05() -> BehaviorTree:
        return _explorable_guarded(
            "PassThroughToGroup05MapGuard",
            _junundu_pass_through_node(BotSettings.PASS_THROUGH_COORDS),
        )

    def _fight_group_builder(index: int) -> Callable[[], BehaviorTree]:
        def _build() -> BehaviorTree:
            return _explorable_guarded(
                f"FightGroup{index:02d}MapGuard",
                _junundu_fight_node(G[index][0], G[index][1], G[index][2]),
            )
        return _build

    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        ("Initial Setup", _initial_setup),
        ("Travel And Enter Explorable", _travel_and_enter_explorable),
        # Farm run. HeroAI is intentionally left running here (as Shards of Orr does through
        # its own blessing pickups) -- each multiboxed alt's headless HeroAI is what actually
        # walks it to the blessing NPCs and the wurm entrance by following the leader; the
        # blessing/gadget nodes themselves scope their own brief HeroAI pause around the
        # actual interaction (see BT.MoveAndDialog / BT.MoveAndInteractWithGadget).
        ("Sunspear Blessing", _sunspear_blessing_node),
        ("Enter Junundu", _enter_junundu_node),
        ("Ensure Combat Enabled For Junundu", _ensure_combat_enabled_for_junundu),
        ("Setup HeroAI Junundu", _setup_heroai_junundu_node),

        # Groups 0-4: undead clusters around junundu entrance
        *[(f"Fight Group {i:02d}", _fight_group_builder(i)) for i in range(5)],

        # Pass-through path to Group 05 (HeroAI combat suppressed; hill enemies unreachable)
        ("Pass Through To Group 05", _pass_through_to_group_05),
        ("Fight Group 05", _fight_group_builder(5)),

        # Lightbringer Margonite Blessing (granted before first margonite group)
        ("Lightbringer Blessing", _lb_blessing_node),

        # Groups 6-19: margonites, djinn, ritualist bosses
        *[(f"Fight Group {i:02d}", _fight_group_builder(i)) for i in range(6, 20)],

        # Tome pickup at group-19 position (triggers quest update)
        ("Tome Pickup", _tome_pickup),

        # Groups 20-29: sixth/seventh margonites + temple monoliths
        *[(f"Fight Group {i:02d}", _fight_group_builder(i)) for i in range(20, 30)],

        # Boss spawn: approach then interact with the spawn gadget
        ("Boss Spawn Approach And Trigger", _boss_spawn_approach_and_trigger),

        # Final boss group (group 30)
        ("Fight Group 30 (Boss)", _fight_group_builder(30)),

        # Return, resign, and sell/restock via MerchantRules if anyone needs it.
        # _resign_node() itself checks whether we're still in the explorable and
        # resigns from there -- no separate TravelToOutpost first, since that call
        # can't do anything (and just hangs) while still in an explorable map.
        ("Resign", _resign_node),
        ("Inventory Check And Maintenance", _inventory_check_and_maintenance_node),
    ]

    return steps


# ── BottingTree factory ──────────────────────────────────────────────────────────

def _get_bot() -> BottingTree:
    global _botting_tree
    _party_mode.load_once()
    _bag_limits.load()

    if _botting_tree is None:
        # Native listener, second line of defense underneath BottingTree's own planner-
        # level enable_party_wipe_recovery: auto-returns the leader to the outpost on a
        # full party wipe. Matches Shards Of Orr's ensure_botting_tree(). LBSS sets
        # pause_on_combat=False below ("Junundu is always in combat"), so a full wipe
        # mid-fight is a real scenario here with nothing native catching it otherwise.
        Listeners.AutoReturnOnDefeat.Enable()

        def _configure(tree: BottingTree) -> None:
            tree.Config.ConfigureUpkeep(
                looting_enabled=True,
                auto_inventory_handler_enabled=True,
                enable_party_wipe_recovery=True,
                enable_outpost_imp_service=False,
                enable_explorable_imp_service=False,
            )
            tree.pause_on_combat = False  # Junundu is always in combat; planner must keep ticking

        multi_account = _party_mode.multibox
        # Named steps instead of one flat repeated Sequence: BottingTree's own UI already
        # renders a "Start At" / "Restart From" dropdown over GetNamedPlannerStepNames()
        # (see apps/py4gw/engine/bot_building/botting_tree/ui.py), so wiring the farm run up this way
        # (matching Shards Of Orr BT test.py's get_execution_steps()) is what actually
        # turns that dropdown on for this bot -- no separate UI work needed. repeat=True
        # reuses BottingTreePlannerMixin's own loop-and-restart-current-step machinery in
        # place of the old manual RepeaterForeverNode wrapper.
        _botting_tree = BottingTree.Create(
            BotSettings.BOT_NAME,
            main_routine=_build_farm_sequence(),
            routine_name="LBSSFarmLoop",
            repeat=True,
            multi_account=multi_account,
            isolation_enabled=not multi_account,
            configure_fn=_configure,
        )
        _botting_tree.UI.override_draw_config(lambda: _draw_settings())
        _botting_tree.UI.override_draw_help(lambda: _draw_help())

    return _botting_tree


# ── Settings persistence ─────────────────────────────────────────────────────────


# ── UI ──────────────────────────────────────────────────────────────────────────

def _draw_settings():
    PyImGui.text("Bot Settings")
    PyImGui.separator()

    if _party_mode.draw():
        _rebuild_tree_for_party_mode()

    PyImGui.separator()
    PyImGui.text("Inventory Maintenance")
    if _bag_limits.draw():
        _bag_limits.save()


def _draw_help():
    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored(BotSettings.BOT_NAME, title_color.to_tuple_normalized())
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.text("Farms Lightbringer and Sunspear title points via Junundu wurms")
    PyImGui.text("in the Sulfurous Wastes. Kills all 31 mob groups per run.")
    PyImGui.spacing()
    PyImGui.text_colored("Requirements:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Start at Remains of Sahlahja outpost")
    PyImGui.bullet_text("Have the quest 'A Show of Force' active (recommended)")
    PyImGui.bullet_text("Have the quest 'Requiem for a Brain' active (recommended)")
    PyImGui.bullet_text("Rune of Doom in inventory (recommended)")
    PyImGui.bullet_text("Holy damage weapons equipped on player and heroes")
    PyImGui.bullet_text("Low-level heroes to share XP (optional)")
    PyImGui.spacing()
    PyImGui.text_colored("Credits:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Original AutoIt3 script by caustic-kronos (Kronos/Night/Svarog)")
    PyImGui.bullet_text("Py4GW port by george-ctrl, Northbound")


# ── Hero config I/O ─────────────────────────────────────────────────────────────


# ── Title statistics ─────────────────────────────────────────────────────────────

_session_baselines: dict[str, dict[str, int]] = {}
_session_start_times: dict[str, float] = {}


def _get_title_track_accounts():
    accounts = list(GLOBAL_CACHE.ShMem.GetAllAccountData())
    if _party_mode.multibox:
        return accounts
    own_email = Player.GetAccountEmail()
    filtered = [a for a in accounts if getattr(a, "AccountEmail", "") == own_email]
    if filtered:
        return filtered
    own_name = Player.GetName()
    filtered = [a for a in accounts if getattr(a.AgentData, "CharacterName", "") == own_name]
    return filtered if filtered else (accounts[:1] if len(accounts) == 1 else [])


def _draw_single_title(name: str, pts: int, tiers, label: str):
    tier_name = "Unranked"
    tier_rank = 0
    tier_max_rank = len(tiers)
    next_required = tiers[0].required if tiers else 0
    for i, tier in enumerate(tiers):
        if pts >= tier.required:
            tier_rank = i + 1
            tier_name = tier.name
            next_required = tiers[i + 1].required if i + 1 < len(tiers) else tier.required
        else:
            next_required = tier.required
            break
    is_maxed = bool(tiers) and pts >= tiers[-1].required
    tier_missing = max(next_required - pts, 0)

    PyImGui.text(f"{label}: {tier_name} [{tier_rank}/{tier_max_rank}]")
    PyImGui.text(f"Total Points: {pts:,}")
    if is_maxed:
        PyImGui.text("Next Rank: Maxed")
        PyImGui.progress_bar(1.0, -1, 0, "Complete")
        PyImGui.text_colored("Maximum rank achieved.", (0.4, 1.0, 0.4, 1.0))
    else:
        PyImGui.text(f"Points To Go: {tier_missing:,}")
        frac = min(pts / max(next_required, 1), 1.0)
        PyImGui.progress_bar(frac, -1, 0, f"{pts:,} / {next_required:,}")


def _draw_title_track():
    global _session_baselines, _session_start_times
    now = time.time()
    accounts = _get_title_track_accounts()
    if not accounts:
        PyImGui.text("No local account statistics available yet.")
        return

    lb_tiers  = TITLE_TIERS.get(TitleID.Lightbringer, [])
    ss_tiers  = TITLE_TIERS.get(TitleID.Sunspear, [])
    lb_idx = int(TitleID.Lightbringer)
    ss_idx = int(TitleID.Sunspear)

    for account in accounts:
        char_name = account.AgentData.CharacterName
        lb_pts = account.TitlesData.Titles[lb_idx].CurrentPoints
        ss_pts = account.TitlesData.Titles[ss_idx].CurrentPoints

        if char_name not in _session_baselines:
            _session_baselines[char_name] = {"lb": lb_pts, "ss": ss_pts}
            _session_start_times[char_name] = now

        bl = _session_baselines[char_name]
        elapsed = now - _session_start_times[char_name]
        formatted_time = time.strftime('%H:%M:%S', time.gmtime(elapsed))

        lb_gained = lb_pts - bl["lb"]
        ss_gained = ss_pts - bl["ss"]
        lb_hr = int(lb_gained / elapsed * 3600) if elapsed > 0 else 0
        ss_hr = int(ss_gained / elapsed * 3600) if elapsed > 0 else 0

        PyImGui.separator()
        ImGui.push_font("Regular", 18)
        PyImGui.text(f"Statistics – {char_name}")
        ImGui.pop_font()
        PyImGui.spacing()

        _draw_single_title(char_name, lb_pts, lb_tiers, "Lightbringer")
        PyImGui.text(f"  +{lb_gained:,} pts ({lb_hr:,}/hr)")
        PyImGui.spacing()
        _draw_single_title(char_name, ss_pts, ss_tiers, "Sunspear")
        PyImGui.text(f"  +{ss_gained:,} pts ({ss_hr:,}/hr)")
        PyImGui.spacing()
        PyImGui.text(f"Session running: {formatted_time}")


# ── Main ─────────────────────────────────────────────────────────────────────────

_EXPANDED_TAB_CHILD_SIZE = (500, 620)


def _draw_statistics_tab() -> None:
    if PyImGui.begin_child("LBSSStatisticsTabChild", _EXPANDED_TAB_CHILD_SIZE, False):
        _draw_title_track()
    PyImGui.end_child()


def _draw_heroes_tab() -> None:
    _hero_team.draw_tab("LBSSHeroesTabChild", _EXPANDED_TAB_CHILD_SIZE)


def main():
    _hero_team.load_once()
    if Map.IsMapLoading():
        return
    bot = _get_bot()
    bot.tick()

    if bot.IsStarted() and _diag_timer.IsExpired():
        _diag_timer.Reset()
        bb = bot.GetBlackboardValue
        px, py = Agent.GetXY(Player.GetAgentID())
        PySystem.Console.Log(MODULE_NAME,
            f"[Diag] pos=({px:.0f},{py:.0f})"
            f" combat={bb('COMBAT_ACTIVE', False)}"
            f" casting={Agent.IsCasting(Player.GetAgentID())}"
            f" pause_mv={bb('PAUSE_MOVEMENT', False)}"
            f" planner={bb('PLANNER_STATUS','?')}"
            f" move_state={bb('move_state','?')}"
            f" move_reason={bb('move_current_pause_reason','')}"
            f" stall={bb('move_stall_retry_count',0)}",
            PySystem.Console.MessageType.Info)
    bot.UI.draw_window(
        icon_path=BotSettings.TEXTURE,
        extra_tabs=[
            ("Statistics", _draw_statistics_tab),
            ("Heroes",     _draw_heroes_tab),
        ],
    )


if __name__ == "__main__":
    main()
