# Frostmaw's Burrows BottingTree conversion.
# Uses native BT wrappers directly and exposes every dungeon waypoint as a planner step.

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Sequence
from functools import partial
from typing import TypedDict

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.steps.behaviour_trees.shared import account_emails_in_local_party
from py4gw.engine.bot_building.steps.behaviour_trees.shared import message_is_waiting
from py4gw.engine.bot_building.team.accounts import account_map_id
from py4gw.engine.bot_building.team.accounts import account_name
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.bot_building.team.accounts import travel_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunStatistics
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop
from py4gw.widgets.endgame.dungeons._shared.run_statistics import floor_timers
from py4gw.widgets.endgame.dungeons._shared.run_statistics import run_timer


class _FrozenSoilState(TypedDict):
    last_log_key: str
    last_call_target_id: int
    last_call_target_send_ms: int
    call_target_failure_key: str
    attack_refs: dict[str, tuple[int, int]]
    last_local_attack_ms: int
    last_attack_dispatch_log_ms: int
    tracked_spirit_id: int
    spirit_gone: bool
    was_blocking: bool


MODULE_NAME = "Frostmaw's Burrows BT"
INI_PATH = 'Widgets/Automation/Bots/Missions/Dungeons/Frostmaws Burrows BT'
INI_FILENAME = 'Frostmaws_Burrows_BT.ini'

DUNGEON_MAPS = (630, 631, 632, 633, 634)
QUEST_ID = 0x32A

# Frozen Soil. Verified in Frostmaw runtime:
# effect/skill ID 471, hostile spirit model ID 2933.
FROZEN_SOIL_EFFECT_ID = 471
FROZEN_SOIL_SPIRIT_MODEL_ID = 2933
FROZEN_SOIL_CALL_TARGET_RESEND_MS = 1_000
FROZEN_SOIL_SERVICE = "FrostmawFrozenSoilEmergencyService"

# Rare Chest of Burrows items with a verified model id.
DROPS = (
    TrackedDrop("Silverwing", 2039),
    TrackedDrop("Bonecage", 2058, label="Bonecage Scythe"),
    TrackedDrop("Icicle Staff", 2385, 2389),
)
FROZEN_SOIL_ATTACK_RESEND_MS = 2_500
FROZEN_SOIL_LOCAL_ATTACK_RESEND_MS = 1_000


def _frozen_soil_affected_alive_members(member_ids: Sequence[int]) -> list[int]:
    """Return living party members currently under the Frozen Soil effect."""
    affected: list[int] = []
    for agent_id in member_ids:
        try:
            if not Agent.IsAlive(int(agent_id)):
                continue
            if GLOBAL_CACHE.Effects.HasEffect(int(agent_id), FROZEN_SOIL_EFFECT_ID):
                affected.append(int(agent_id))
        except Exception:
            continue
    return affected


def _find_frozen_soil_spirit(reference_ids: Sequence[int]) -> int:
    """Resolve only the verified Frostmaw Frozen Soil spirit (model 2933).

    Do not fall back to another nearby spirit. Model 2933 is the verified
    Frozen Soil spirit; selecting another spirit can block resurrection while
    the Frozen Soil effect is still fading from the party.
    """
    reference_positions: list[tuple[float, float]] = []
    for agent_id in reference_ids:
        try:
            x, y = Agent.GetXY(int(agent_id))
            reference_positions.append((float(x), float(y)))
        except Exception:
            continue

    try:
        spirit_pet_ids = [int(agent_id) for agent_id in (AgentArray.GetSpiritPetArray() or [])]
    except Exception:
        spirit_pet_ids = []
    try:
        enemy_ids = [int(agent_id) for agent_id in (AgentArray.GetEnemyArray() or [])]
    except Exception:
        enemy_ids = []

    ordered_ids: list[int] = []
    seen: set[int] = set()
    for agent_id in (*spirit_pet_ids, *enemy_ids):
        if agent_id <= 0 or agent_id in seen:
            continue
        seen.add(agent_id)
        ordered_ids.append(agent_id)

    candidates: list[tuple[float, int]] = []
    for agent_id in ordered_ids:
        try:
            if not Agent.IsAlive(agent_id):
                continue
            if int(Agent.GetModelID(agent_id) or 0) != FROZEN_SOIL_SPIRIT_MODEL_ID:
                continue
            if reference_positions:
                x, y = Agent.GetXY(agent_id)
                distance_sq = min(
                    (float(x) - rx) ** 2 + (float(y) - ry) ** 2
                    for rx, ry in reference_positions
                )
            else:
                distance_sq = 0.0
            candidates.append((distance_sq, agent_id))
        except Exception:
            continue

    if not candidates:
        return 0
    candidates.sort()
    return int(candidates[0][1])


def _frozen_soil_spirit_scan_summary(reference_ids: Sequence[int]) -> str:
    """Compact one-shot diagnostics when the spirit still cannot be resolved."""
    try:
        ids = [int(agent_id) for agent_id in (AgentArray.GetSpiritPetArray() or [])]
    except Exception:
        ids = []

    reference_positions: list[tuple[float, float]] = []
    for reference_id in reference_ids:
        try:
            x, y = Agent.GetXY(int(reference_id))
            reference_positions.append((float(x), float(y)))
        except Exception:
            continue

    details: list[str] = []
    for agent_id in ids[:8]:
        try:
            name = str(Agent.GetNameByID(agent_id) or "?").strip() or "?"
            model_id = int(Agent.GetModelID(agent_id) or 0)
            is_spirit = bool(Agent.IsSpirit(agent_id))
            alive = bool(Agent.IsAlive(agent_id))
            x, y = Agent.GetXY(agent_id)
            distance = 0.0
            if reference_positions:
                distance = min(
                    ((float(x) - rx) ** 2 + (float(y) - ry) ** 2) ** 0.5
                    for rx, ry in reference_positions
                )
            details.append(
                f"id={agent_id} model={model_id} spirit={int(is_spirit)} alive={int(alive)} d={distance:.0f} name={name}"
            )
        except Exception:
            continue
    return f"SpiritPetArray={len(ids)}" + (" | " + " ; ".join(details) if details else "")


def _send_frozen_soil_call_target(target_id: int) -> tuple[bool, str]:
    """Call the verified Frozen Soil spirit as the party target.

    HeroAI in the current Reforged tree has a dedicated call-target subsystem,
    while the runtime exposed no HeroAICommandAPI.focus method.  Calling the
    target is therefore the next live test: the leader script can still select
    and call an agent while its character is dead, and the other clients can
    react to the party target call.
    """
    target_id = int(target_id)
    if target_id <= 0:
        return False, "invalid target"

    try:
        if int(Player.GetTargetID() or 0) != target_id:
            Player.ChangeTarget(target_id)
    except Exception as exc:
        return False, f"ChangeTarget failed: {exc}"

    try:
        Player.CallTarget(target_id)
        return True, f"CallTarget({target_id})"
    except Exception as exc:
        return False, f"CallTarget failed: {exc}"


def _frozen_soil_account_clients_alive() -> list[tuple[str, int, str]]:
    """Every living character of the user's own clients in this party and map: (email, agent id, name).

    Heroes are left out, because commands can only be sent to a running client.
    """
    party = set(account_emails_in_local_party())
    own_email = str(Player.GetAccountEmail() or "").strip()
    own_map = int(Map.GetMapID() or 0)
    clients = {
        str(account.AccountEmail): (int(account.AgentData.AgentID or 0), account_name(account))
        for account in active_accounts()
        # A client that is still loading must not be sent after an enemy on another map.
        if account.AccountEmail in party and account_map_id(account) in (0, own_map)
    }
    # Our own shared slot can be missing for a moment.
    clients[own_email] = (int(Player.GetAgentID() or 0), str(Player.GetName() or "local player"))
    return [(email, agent, name) for email, (agent, name) in clients.items() if agent > 0 and Agent.IsAlive(agent)]


def _dispatch_frozen_soil_attack(
    target_id: int,
    *,
    remote_refs: dict[str, tuple[int, int]],
    now_ms: int,
    last_local_attack_ms: int,
) -> tuple[int, int, int]:
    """Force living player clients to start attacking Frozen Soil.

    CallTarget is only a party ping.  The actual attack trigger is Interact on
    the local living client and SharedCommandType.InteractWithTarget on each
    living remote client. Messaging then changes/moves to the supplied agent and
    executes InteractAgent on that client.

    Returns (new_last_local_attack_ms, remote_sent_count, living_client_count).
    """
    target_id = int(target_id)
    if target_id <= 0:
        return int(last_local_attack_ms), 0, 0

    sender_email = str(Player.GetAccountEmail() or "").strip()
    if not sender_email:
        return int(last_local_attack_ms), 0, 0

    clients = _frozen_soil_account_clients_alive()
    remote_sent = 0

    for receiver_email, _agent_id, _label in clients:
        if receiver_email == sender_email:
            if now_ms - int(last_local_attack_ms) < FROZEN_SOIL_LOCAL_ATTACK_RESEND_MS:
                continue
            try:
                if int(Player.GetTargetID() or 0) != target_id:
                    Player.ChangeTarget(target_id)
                Player.Interact(target_id, False)
                last_local_attack_ms = now_ms
            except Exception as exc:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[FrozenSoil] Local attack trigger failed for agent {target_id}: {exc}.",
                    PySystem.Console.MessageType.Warning,
                )
            continue

        previous = remote_refs.get(receiver_email)
        if previous is not None:
            previous_index, previous_sent_ms = previous
            if message_is_waiting(
                sender_email,
                receiver_email,
                previous_index,
                SharedCommandType.InteractWithTarget,
            ):
                continue
            if now_ms - int(previous_sent_ms) < FROZEN_SOIL_ATTACK_RESEND_MS:
                continue

        try:
            message_index = int(
                GLOBAL_CACHE.ShMem.SendMessage(
                    sender_email,
                    receiver_email,
                    SharedCommandType.InteractWithTarget,
                    (float(target_id), 0.0, 0.0, 0.0),
                    ("Frozen Soil emergency attack", "", "", ""),
                )
            )
        except Exception as exc:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[FrozenSoil] Remote attack dispatch failed for {_label}: {exc}.",
                PySystem.Console.MessageType.Warning,
            )
            continue

        if message_index >= 0:
            remote_refs[receiver_email] = (message_index, now_ms)
            remote_sent += 1

    return int(last_local_attack_ms), int(remote_sent), len(clients)


def _frostmaw_party_member_agent_ids() -> tuple[list[int], int]:
    """Return resolved player/hero/henchman IDs for the Frozen Soil service."""
    try:
        if not Map.IsMapReady() or not Party.IsPartyLoaded():
            return [], 0

        expected_size = max(0, int(Party.GetPartySize() or 0))
        agent_ids: list[int] = []
        seen: set[int] = set()

        for player in Party.GetPlayers() or []:
            login_number = int(getattr(player, "login_number", 0) or 0)
            if login_number <= 0:
                continue
            agent_id = int(Party.Players.GetAgentIDByLoginNumber(login_number) or 0)
            if agent_id > 0 and agent_id not in seen:
                seen.add(agent_id)
                agent_ids.append(agent_id)

        for member in Party.GetHeroes() or []:
            agent_id = int(getattr(member, "agent_id", 0) or 0)
            if agent_id > 0 and agent_id not in seen:
                seen.add(agent_id)
                agent_ids.append(agent_id)

        for member in Party.GetHenchmen() or []:
            agent_id = int(getattr(member, "agent_id", 0) or 0)
            if agent_id > 0 and agent_id not in seen:
                seen.add(agent_id)
                agent_ids.append(agent_id)

        return agent_ids, expected_size
    except Exception:
        return [], 0


def _frostmaw_agent_label(agent_id: int) -> str:
    try:
        name = str(Agent.GetNameByID(int(agent_id)) or "").strip()
        if name:
            return name
    except Exception:
        pass
    return f"agent {int(agent_id)}"


def FrostmawFrozenSoilEmergencyService() -> BehaviorTree:
    """Handle only the Frostmaw-specific Frozen Soil resurrection blocker.

    The shared Core PartyMemberRecoveryService remains the sole owner of planner
    pause, corpse approach, 500u regroup positioning and recovery flag cleanup.
    This service only publishes a temporary recovery blocker and forces living
    player clients to attack the verified Frozen Soil spirit (model 2933).
    """
    state: _FrozenSoilState = {
        "last_log_key": "",
        "last_call_target_id": 0,
        "last_call_target_send_ms": 0,
        "call_target_failure_key": "",
        "attack_refs": {},
        "last_local_attack_ms": 0,
        "last_attack_dispatch_log_ms": 0,
        "tracked_spirit_id": 0,
        "spirit_gone": False,
        "was_blocking": False,
    }

    def _set_blocker(node: BehaviorTree.Node, blocked: bool) -> None:
        node.blackboard["party_member_recovery_blocked"] = bool(blocked)
        if blocked:
            node.blackboard["party_member_recovery_block_reason"] = "Frozen Soil"
        elif str(node.blackboard.get("party_member_recovery_block_reason", "") or "") == "Frozen Soil":
            node.blackboard.pop("party_member_recovery_block_reason", None)

    def _reset_attack_state(*, keep_tracking: bool = False) -> None:
        state["last_call_target_id"] = 0
        state["last_call_target_send_ms"] = 0
        state["call_target_failure_key"] = ""
        attack_refs = state.get("attack_refs")
        if isinstance(attack_refs, dict):
            attack_refs.clear()
        state["last_local_attack_ms"] = 0
        state["last_attack_dispatch_log_ms"] = 0
        if not keep_tracking:
            state["tracked_spirit_id"] = 0
            state["spirit_gone"] = False

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        try:
            map_ready = bool(Map.IsMapReady())
            party_loaded = bool(Party.IsPartyLoaded()) if map_ready else False
            explorable = bool(Map.IsExplorable()) if map_ready else False
        except Exception:
            map_ready = False
            party_loaded = False
            explorable = False

        if not map_ready or not party_loaded or not explorable:
            _set_blocker(node, False)
            _reset_attack_state()
            state["was_blocking"] = False
            state["last_log_key"] = ""
            return BehaviorTree.NodeState.RUNNING

        member_ids, expected_size = _frostmaw_party_member_agent_ids()
        if not member_ids or (expected_size > 0 and len(member_ids) < expected_size):
            _set_blocker(node, False)
            return BehaviorTree.NodeState.RUNNING

        dead_ids: list[int] = []
        for agent_id in member_ids:
            try:
                if Agent.IsDead(int(agent_id)):
                    dead_ids.append(int(agent_id))
            except Exception:
                continue

        # Frozen Soil only matters to this service while somebody needs a rez.
        if not dead_ids:
            if bool(state.get("was_blocking", False)):
                PySystem.Console.Log(
                    MODULE_NAME,
                    "[FrozenSoil] Party alive; Frozen Soil recovery blocker cleared.",
                    PySystem.Console.MessageType.Success,
                )
            _set_blocker(node, False)
            _reset_attack_state()
            state["was_blocking"] = False
            state["last_log_key"] = ""
            return BehaviorTree.NodeState.RUNNING

        affected_alive_ids = _frozen_soil_affected_alive_members(member_ids)
        dead_labels = tuple(_frostmaw_agent_label(agent_id) for agent_id in dead_ids)

        if not affected_alive_ids:
            if bool(state.get("was_blocking", False)):
                PySystem.Console.Log(
                    MODULE_NAME,
                    "[FrozenSoil] Blocking effect is gone; Core resurrection recovery released.",
                    PySystem.Console.MessageType.Success,
                )
            _set_blocker(node, False)
            _reset_attack_state()
            state["was_blocking"] = False
            state["last_log_key"] = ""
            return BehaviorTree.NodeState.RUNNING

        frozen_soil_id = _find_frozen_soil_spirit(affected_alive_ids)
        if frozen_soil_id > 0:
            _set_blocker(node, True)
            state["was_blocking"] = True
            state["spirit_gone"] = False
            state["tracked_spirit_id"] = int(frozen_soil_id)

            spirit_name = _frostmaw_agent_label(frozen_soil_id)
            try:
                spirit_model = int(Agent.GetModelID(frozen_soil_id) or 0)
            except Exception:
                spirit_model = 0

            block_key = f"frozen_soil:{frozen_soil_id}:dead:" + "|".join(dead_labels)
            if state.get("last_log_key") != block_key:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[FrozenSoil] Resurrection blocked. Calling target {spirit_name} "
                    f"(agent={frozen_soil_id}, model={spirit_model}) while dead: {', '.join(dead_labels)}.",
                    PySystem.Console.MessageType.Warning,
                )
                state["last_log_key"] = block_key

            now_ms = int(time.monotonic() * 1000.0)
            if (
                int(state.get("last_call_target_id", 0) or 0) != frozen_soil_id
                or now_ms - int(state.get("last_call_target_send_ms", 0) or 0) >= FROZEN_SOIL_CALL_TARGET_RESEND_MS
            ):
                sent, detail = _send_frozen_soil_call_target(frozen_soil_id)
                if sent:
                    state["last_call_target_id"] = int(frozen_soil_id)
                    state["last_call_target_send_ms"] = now_ms
                    state["call_target_failure_key"] = ""
                    PySystem.Console.Log(
                        MODULE_NAME,
                        f"[FrozenSoil] Party target call sent for agent {frozen_soil_id}: {detail}.",
                        PySystem.Console.MessageType.Info,
                    )
                else:
                    failure_key = f"{frozen_soil_id}:{detail}"
                    if state.get("call_target_failure_key") != failure_key:
                        PySystem.Console.Log(
                            MODULE_NAME,
                            f"[FrozenSoil] Party target call failed: {detail}.",
                            PySystem.Console.MessageType.Error,
                        )
                        state["call_target_failure_key"] = failure_key
                    state["last_call_target_send_ms"] = now_ms

            attack_refs = state.get("attack_refs")
            if not isinstance(attack_refs, dict):
                attack_refs = {}
                state["attack_refs"] = attack_refs

            last_local_attack_ms, remote_attack_sent, living_client_count = _dispatch_frozen_soil_attack(
                frozen_soil_id,
                remote_refs=attack_refs,
                now_ms=now_ms,
                last_local_attack_ms=int(state.get("last_local_attack_ms", 0) or 0),
            )
            state["last_local_attack_ms"] = int(last_local_attack_ms)
            if (
                remote_attack_sent > 0
                or now_ms - int(state.get("last_attack_dispatch_log_ms", 0) or 0) >= 5_000
            ):
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[FrozenSoil] Attack dispatch active for agent {frozen_soil_id}: "
                    f"living_clients={living_client_count}, remote_commands={remote_attack_sent}.",
                    PySystem.Console.MessageType.Info,
                )
                state["last_attack_dispatch_log_ms"] = now_ms

            return BehaviorTree.NodeState.RUNNING

        # If a previously verified model 2933 disappears, release the Core
        # recovery immediately even if effect 471 lingers for a few frames.
        tracked_spirit_id = int(state.get("tracked_spirit_id", 0) or 0)
        if tracked_spirit_id > 0 and not bool(state.get("spirit_gone", False)):
            state["spirit_gone"] = True
            _set_blocker(node, False)
            _reset_attack_state(keep_tracking=True)
            state["was_blocking"] = False
            state["last_log_key"] = f"frozen_soil:spirit_gone:{tracked_spirit_id}"
            PySystem.Console.Log(
                MODULE_NAME,
                f"[FrozenSoil] Spirit model {FROZEN_SOIL_SPIRIT_MODEL_ID} "
                f"(agent={tracked_spirit_id}) is gone; Core resurrection recovery released immediately.",
                PySystem.Console.MessageType.Success,
            )
            return BehaviorTree.NodeState.RUNNING

        if bool(state.get("spirit_gone", False)):
            _set_blocker(node, False)
            return BehaviorTree.NodeState.RUNNING

        # Effect 471 is active but model 2933 has not yet been resolved. Keep
        # recovery blocked rather than sending the party toward an un-rezzable corpse.
        _set_blocker(node, True)
        state["was_blocking"] = True
        block_key = "frozen_soil:no_hostile_spirit:dead:" + "|".join(dead_labels)
        if state.get("last_log_key") != block_key:
            PySystem.Console.Log(
                MODULE_NAME,
                "[FrozenSoil] Effect 471 is active, but the spirit was not resolved yet. "
                + _frozen_soil_spirit_scan_summary(affected_alive_ids),
                PySystem.Console.MessageType.Warning,
            )
            state["last_log_key"] = block_key

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="Frostmaw Frozen Soil Emergency Service",
            action_fn=_tick,
            aftercast_ms=100,
        )
    )


def _add_frostmaw_services(tree: BottingTree) -> None:
    if FROZEN_SOIL_SERVICE not in tree.GetServiceTreeNames():
        tree.AddServiceTree(FROZEN_SOIL_SERVICE, FrostmawFrozenSoilEmergencyService)
    tree.EnsurePartyMemberRecoveryService(regroup_distance=500.0, log=True)


run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Frostmaws2.png",
    dungeon_maps=DUNGEON_MAPS,
    drops=DROPS,
    statistics=RunStatistics(
        MODULE_NAME,
        "Frostmaw's Burrows",
        Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
        # Totals from before the current key names are still read.
        overall=run_timer(old_keys=("TotalRunTime", "FastestRun", "slowest_run")),
        old_runs_key="TotalRuns",
        floors=floor_timers(5),
        drops=DROPS,
    ),
    go_to_merchant=lambda key: BT.Sequence(
        name="Go To The Merchants In Sifhalla",
        children=[
            return_all_accounts(SIFHALLA, "Sifhalla", (JAGA_MORAINE, *DUNGEON_MAPS), key),
            BT.LeaveParty(),
        ],
    ),
    add_services=_add_frostmaw_services,
)


_clear_point_steps = partial(point_steps, build=partial(clear_point, pause_on_combat=True, move_tolerance=800.0))


DWARVEN_BLESSING_DIALOG = 0x84
SIFHALLA = 643
JAGA_MORAINE = 546
FROSTMAW_L1 = 630
FROSTMAW_L2 = 631
FROSTMAW_L3 = 632
FROSTMAW_L4 = 633
FROSTMAW_L5 = 634
BURROWS_CHEST_GADGET_ID = 8926
BURROWS_CHEST_POSITION = Vec2f(15514.00, -16373.00)

JAGA_ROUTE = [Vec2f(-9202.36, -21590.34), Vec2f(-8010.68, -18935.76), Vec2f(-8116.08, -14579.48), Vec2f(-8425.41, -12548.05), Vec2f(-8450.02, -10128.42), Vec2f(-8887.21, -7362.70), Vec2f(-6935.84, -5517.69), Vec2f(-4784.04, -3020.46), Vec2f(-4081.30, 174.96), Vec2f(-1113.24, 2075.98), Vec2f(602.50, 4852.32), Vec2f(605.76, 810.73), Vec2f(15.75, 10129.33), Vec2f(887.83, 13275.95), Vec2f(2001.30, 16280.64), Vec2f(2807.11, 18958.18), Vec2f(1972.66, 21732.93), Vec2f(1278.18, 24506.75)]


def _remaining_jaga_route_from_current_position() -> list[Vec2f]:
    """Resume Jaga from the nearest route point instead of replaying passed points."""
    try:
        if int(Map.GetMapID() or 0) != JAGA_MORAINE:
            return list(JAGA_ROUTE)
        current_x, current_y = Player.GetXY()
    except Exception:
        return list(JAGA_ROUTE)

    nearest_index = 0
    nearest_distance_sq = float("inf")
    for index, point in enumerate(JAGA_ROUTE):
        dx = float(point.x) - float(current_x)
        dy = float(point.y) - float(current_y)
        distance_sq = dx * dx + dy * dy
        if distance_sq < nearest_distance_sq:
            nearest_distance_sq = distance_sq
            nearest_index = index

    # Re-run the nearest point itself.  This preserves the MoveAndKill post-combat
    # return/clear guarantee, but never sends the party back through the whole Jaga route.
    return list(JAGA_ROUTE[nearest_index:])


def _build_jaga_vanquish_from_current_position() -> BehaviorTree:
    route = _remaining_jaga_route_from_current_position()
    try:
        current_x, current_y = Player.GetXY()
        start_index = len(JAGA_ROUTE) - len(route) + 1
        PySystem.Console.Log(
            MODULE_NAME,
            (
                f"[JagaResume] Building Jaga route from point {start_index:02d}/"
                f"{len(JAGA_ROUTE)} at current=({current_x:.0f}, {current_y:.0f})."
            ),
            PySystem.Console.MessageType.Info,
        )
    except Exception:
        pass
    return BT.VanquishNode(
        route,
        name="Jaga Moraine Route",
        clear_area_radius=Range.Spirit.value,
        pause_on_combat=True,
        log=False,
    )


def _jaga_route_and_quest_tail() -> BehaviorTree:
    return BT.Sequence(
        name="Jaga Route And Cold Vengeance",
        children=[
            BT.Subtree(
                name="Resume Jaga Route From Current Position",
                subtree_fn=lambda _node: _build_jaga_vanquish_from_current_position(),
            ),
            BT.Move(Vec2f(646.48, 24899.17), pause_on_combat=False, log=False),
            BT.MoveAndDialog(
                Vec2f(1025.91, 25481.72),
                dialog_id=0x832A01,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(QUEST_ID, timeout_ms=15_000),
            BT.Move(
                [Vec2f(1556.26, 24963.88), Vec2f(1723.61, 25814.54)],
                pause_on_combat=False,
                log=False,
            ),
        ],
    )
L1_ROUTE = [Vec2f(-15326.62, 17240.07), Vec2f(-14654.82, 16460.37), Vec2f(-13949.08, 15526.11), Vec2f(-13290.34, 15118.21), Vec2f(-12589.15, 16123.14), Vec2f(-12942.74, 14284.69), Vec2f(-12534.54, 13983.46), Vec2f(-12130.02, 13416.32), Vec2f(-10692.78, 11887.72), Vec2f(-11035.61, 12018.64), Vec2f(-10552.88, 12086.03), Vec2f(-10692.78, 11887.72), Vec2f(-11035.61, 12018.64)]
L2_ROUTE_A = [Vec2f(18851.07, -3966.53), Vec2f(17812.88, -4577.16), Vec2f(16836.19, -5152.30), Vec2f(16511.35, -6024.33), Vec2f(14824.19, -7040.45), Vec2f(13579.67, -7094.05), Vec2f(12395.61, -6901.50), Vec2f(11993.82, -7825.46), Vec2f(12066.84, -8798.73), Vec2f(12204.84, -9669.14), Vec2f(11179, -10788)]
L2_ROUTE_B = [Vec2f(12148.27, -10747.60), Vec2f(13428.25, -11445.93), Vec2f(13927.18, -12038.94), Vec2f(13997.46, -12528.07), Vec2f(14364.43, -14158.62), Vec2f(14034.07, -14417.76), Vec2f(14057.38, -15872.44), Vec2f(13841.90, -16372.93), Vec2f(13766.07, -17628.01), Vec2f(13953.39, -18542.89), Vec2f(13839.18, -18765.72)]
L3_ROUTE_A = [Vec2f(-17459.51, 10531.91), Vec2f(-16190.60, 11567.74), Vec2f(-15289.93, 11778.42), Vec2f(-14153.34, 12479.54), Vec2f(-12732.61, 13419.55), Vec2f(-10719.29, 14748.05), Vec2f(-10265.08, 15693.50), Vec2f(-8828.57, 15625.13), Vec2f(-8027.84, 14726.56), Vec2f(-7173.30, 14729.47), Vec2f(-6570.46, 14762.64), Vec2f(-5327.02, 14781.65), Vec2f(-4519.06, 14765.36), Vec2f(-3534.68, 15449.94), Vec2f(-1744.74, 17095.78),]
L3_ROUTE_B = [Vec2f(-1445.65, 16684.29), Vec2f(-258.55, 16408.79), Vec2f(22.50, 16289.21), Vec2f(458.91, 14844.25), Vec2f(987.77, 13940.77), Vec2f(2399.96, 13809.41), Vec2f(3997.43, 13437.99), Vec2f(4433.23, 13325.33), Vec2f(4395.41, 14271.70), Vec2f(4773.84, 14988.33), Vec2f(5673.85, 16152.36), Vec2f(7003.23, 16494.92), Vec2f(8159.75, 16750.51), Vec2f(9134.46, 17175.69), Vec2f(11395.14, 16781.35), Vec2f(12839.31, 16404.43), Vec2f(13848.74, 15766.62), Vec2f(14333.85, 15421.58), Vec2f(14112.61, 16961.38), Vec2f(15827.45, 16530.45)]
L4_ROUTE_A = [Vec2f(-13087.91, 16576.76), Vec2f(-11646.38, 15979.65), Vec2f(-12038.07, 15542.13), Vec2f(-13102.65, 15093.05), Vec2f(-12492.21, 14034.73), Vec2f(-13412.09, 13083.65), Vec2f(-14569.28, 11555.54), Vec2f(-14902.39, 9114.88), Vec2f(-16357.17, 9664.09), Vec2f(-17804.09, 8819.00), Vec2f(-18193.83, 8235.71), Vec2f(-19156.21, 7575.98), Vec2f(-19156.33, 5526.35), Vec2f(-18564.30, 4238.94), Vec2f(-17711.28, 2641.45), Vec2f(-16315.27, 2405.68), Vec2f(-15340.94, 2635.77), Vec2f(-14133.86, 1802.69), Vec2f(-13983.26, 601.52), Vec2f(-13329.61, -1080.57),]
L4_ROUTE_B = [Vec2f(-12753.33, -2681.69), Vec2f(-12894.02, -4285.28), Vec2f(-13119.36, -5947.45), Vec2f(-13013.19, -6519.09), Vec2f(-14280.20, -6142.41), Vec2f(-13293.21, -7833.95), Vec2f(-14090.45, -9543.70), Vec2f(-14637.39, -9662.75), Vec2f(-14597.26, -10095.21), Vec2f(-15842.62, -11754.90), Vec2f(-15666.06, -12007.23)]
L5_BOSS_ROUTE = [Vec2f(3469.12, -15729.53), Vec2f(2831.19, -14456.42), Vec2f(4773.45, -13949.30), Vec2f(5919.47, -13205.37), Vec2f(7033.25, -12410.89), Vec2f(8492.01, -13719.10), Vec2f(11087.41, -17307.95), Vec2f(12834.36, -17376.27), Vec2f(14552.52, -17537.88), Vec2f(15227.87, -15399.86), Vec2f(17991.94, -16068.67), Vec2f(16184.52, -16735.55), Vec2f(14465.54, -17302.57), Vec2f(15317.18, -15975.95), Vec2f(14552.52, -17537.88), Vec2f(15227.87, -15399.86), Vec2f(17991.94, -16068.67)]


def PrepareRun() -> BehaviorTree:
    already_inside = BT.Selector(
        name="Already Inside Frostmaw",
        children=[BT.IsCurrentMap(map_id=map_id, log=False) for map_id in DUNGEON_MAPS],
    )

    prepare = BT.Sequence(
        name="Prepare Frostmaw Run",
        children=[
            travel_all_accounts(SIFHALLA, "Sifhalla", "frostmaw_start"),
            run.check_bags(),
            run.create_party(),
            BT.AbandonQuest(quest_id=QUEST_ID, multi_account=True, include_self=True, timeout_ms=10_000, log=True),
            run.set_difficulty(),
            run.restock(),
            run.supplies(False),
        ],
    )
    return BT.Selector(name="Prepare Run Or Resume", children=[already_inside, prepare])


def TravelFrostmaw() -> BehaviorTree:
    already_inside = BT.Selector(
        name="Frostmaw Travel",
        children=[BT.IsCurrentMap(map_id=map_id, log=False) for map_id in DUNGEON_MAPS],
    )

    # If this planner step is restarted while already in Jaga Moraine, never run
    # the Sifhalla coordinates again and never replay the whole Jaga path.  Resume
    # from the nearest known route point instead.
    resume_in_jaga = BT.Sequence(
        name="Resume Frostmaw Travel In Jaga",
        children=[
            BT.IsCurrentMap(map_id=JAGA_MORAINE, log=False),
            run.supplies(False),
            _jaga_route_and_quest_tail(),
        ],
    )

    normal_entry = BT.Sequence(
        name="Sifhalla To Frostmaw",
        children=[
            run.supplies(False),
            BT.Move(
                [Vec2f(14732.36, 22591.97), Vec2f(16172.98, 22806.55)],
                pause_on_combat=False,
                log=False,
            ),
            BT.MoveAndExitMap(
                Vec2f(16900, 22830),
                target_map_id=JAGA_MORAINE,
                log=True,
                timeout_ms=10_000,
            ),
            BT.MoveAndDialog(
                Vec2f(-9153.42, -22776.35),
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
            ),
            _jaga_route_and_quest_tail(),
        ],
    )

    return BT.Selector(
        name="Travel To Frostmaw",
        children=[already_inside, resume_in_jaga, normal_entry],
    )


def EnterFrostmaw(enable_consumables_on_entry: bool=True) -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Dungeon Entry - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=FROSTMAW_L1, log=True),
            BT.IsQuestState(quest_id=QUEST_ID, state="active", log=True),
            BT.Succeeder("DungeonEntryAlreadyDone"),
        ],
    )
    normal_entry = BT.Sequence(
        name="Enter Frostmaw From Jaga Moraine",
        children=[
            BT.Move(Vec2f(1700, 26400), pause_on_combat=False, ignore_destination_obstacles=True, log=False),
            BT.WaitForMapLoad(map_id=FROSTMAW_L1, timeout_ms=60_000),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
        ],
    )
    entry = BT.Selector(children=[already_inside, normal_entry], name='Enter Frostmaw')

    if not enable_consumables_on_entry:
        return entry

    return BT.Sequence(name='Enter Frostmaw And Resume Consumables', children=[entry, run.supplies(True)])

def Level1_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 1 Start",
        map_id=FROSTMAW_L1,
        child=BT.Sequence(
            name="Frostmaw Level 1 Start",
            children=[
                run.supplies(True),
                run.statistics.start_run(),
                run.statistics.count_before(),
                BT.MoveAndDialog(Vec2f(-16144.88, 17615.97),dialog_id=DWARVEN_BLESSING_DIALOG, multi_account=True),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L2, FROSTMAW_L3, FROSTMAW_L4, FROSTMAW_L5),
    )


def Level1_EnterLevel2() -> BehaviorTree:
    return map_guarded_point(
        name="Level 1 Enter Level 2",
        map_id=FROSTMAW_L1,
        child=BT.Sequence(
            name="Enter Frostmaw Level 2",
            children=[
                BT.ClearEnemiesInArea(Vec2f(-11035.61, 12018.64)),
                BT.MoveAndExitMap(Vec2f(-10900, 10850), target_map_id=FROSTMAW_L2, log=True,timeout_ms=10_000)
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L2, FROSTMAW_L3, FROSTMAW_L4, FROSTMAW_L5),
    )


def Level2_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 2 Start",
        map_id=FROSTMAW_L2,
        child=BT.Sequence(
            name="Frostmaw Level 2 Start",
            children=[
                run.statistics.start_floor(2),
                BT.MoveAndDialog(Vec2f(19083.29, -3100.83), dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L3, FROSTMAW_L4, FROSTMAW_L5),
    )


def Level2_MidBlessing() -> BehaviorTree:
    return map_guarded_point(
        name="Level 2 Mid Blessing",
        map_id=FROSTMAW_L2,
        child=BT.MoveAndDialog(Vec2f(10720.54, -10235.50),dialog_id=DWARVEN_BLESSING_DIALOG, multi_account=True),
        skip_if_in_maps=(FROSTMAW_L3, FROSTMAW_L4, FROSTMAW_L5),
    )


def Level2_EnterLevel3() -> BehaviorTree:
    return map_guarded_point(
        name="Level 2 Enter Level 3",
        map_id=FROSTMAW_L2,
        child=BT.Sequence(
            name="Enter Frostmaw Level 3",
            children=[
                BT.ClearEnemiesInArea(Vec2f(13839.18, -18765.72)),
                BT.MoveAndExitMap(Vec2f(13950, -19400), target_map_id=FROSTMAW_L3, log=True,timeout_ms=10_000)
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L3, FROSTMAW_L4, FROSTMAW_L5),
    )


def Level3_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 3 Start",
        map_id=FROSTMAW_L3,
        child=BT.Sequence(
            name="Frostmaw Level 3 Start",
            children=[
                run.statistics.start_floor(3),
                BT.MoveAndDialog(Vec2f(-18533.34, 9900.28) ,dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L4, FROSTMAW_L5),
    )


def Level3_MidBlessing() -> BehaviorTree:
    return map_guarded_point(
        name="Level 3 Mid Blessing",
        map_id=FROSTMAW_L3,
        child=BT.MoveAndDialog(Vec2f(-1467.34, 18940.29) ,dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
        skip_if_in_maps=(FROSTMAW_L4, FROSTMAW_L5),
    )


def Level3_EnterLevel4() -> BehaviorTree:
    return map_guarded_point(
        name="Level 3 Enter Level 4",
        map_id=FROSTMAW_L3,
        child=BT.Sequence(
            name="Enter Frostmaw Level 4",
            children=[
                BT.ClearEnemiesInArea(Vec2f(15827.45, 16530.45)),
                BT.MoveAndExitMap(Vec2f(18400, 15800), target_map_id=FROSTMAW_L4, log=True,timeout_ms=10000),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L4, FROSTMAW_L5),
    )


def Level4_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 4 Start",
        map_id=FROSTMAW_L4,
        child=BT.Sequence(
            name="Frostmaw Level 4 Start",
            children=[
                run.statistics.start_floor(4),
                BT.MoveAndDialog(Vec2f(-13809.59, 16850.71) ,dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L5,),
    )


def Level4_MidBlessing() -> BehaviorTree:
    return map_guarded_point(
        name="Level 4 Mid Blessing",
        map_id=FROSTMAW_L4,
        child=BT.MoveAndDialog(Vec2f(-12082.09, -1269.08) ,dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
        skip_if_in_maps=(FROSTMAW_L5,),
    )


def Level4_EnterLevel5() -> BehaviorTree:
    return map_guarded_point(
        name="Level 4 Enter Level 5",
        map_id=FROSTMAW_L4,
        child=BT.Sequence(
            name="Enter Frostmaw Level 5",
            children=[
                BT.ClearEnemiesInArea(Vec2f(-15666.06, -12007.23)),
                BT.MoveAndExitMap(Vec2f(-16500, -12600), target_map_id=FROSTMAW_L5, log=True,timeout_ms=10_000),
            ],
        ),
        skip_if_in_maps=(FROSTMAW_L5,),
    )


def Level5_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Frostmaw Level 5 Start",
        children=[
            BT.IsCurrentMap(map_id=FROSTMAW_L5, log=True),
            run.statistics.start_floor(5),
            BT.MoveAndDialog(Vec2f(3928.42, -18217.92) ,dialog_id=DWARVEN_BLESSING_DIALOG,multi_account=True),
        ],
    )


def Level5_OpenChest() -> BehaviorTree:
    chest_pos = BURROWS_CHEST_POSITION
    return BT.Sequence(
        name="Open Burrows Chest And Collect Reward",
        children=[
            BT.IsCurrentMap(map_id=FROSTMAW_L5, log=True),
            BT.Move(chest_pos, pause_on_combat=False, tolerance=Range.Nearby.value, log=False),
            run.statistics.finish_run(),
            run.supplies(False),
            BT.MoveAndInteractWithGadget(
                gadget_id=BURROWS_CHEST_GADGET_ID,
                pos=chest_pos,
                search_distance=Range.Compass.value,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=750,
                account_settle_ms=1_500,
                timeout_ms=30_000,
                pause_on_combat=False,
                multi_account=True,
                include_self=True,
                log=True,
            ),
            BT.Wait(2_000),
            run.statistics.count_after(),
        ],
    )

def WaitForLathamInside(timeout_ms: int=30000) -> BehaviorTree:
    """Wait until Latham is resolvable by name inside the dungeon."""

    def _check(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        agent_id = Agent.GetAgentIDByName("Latham")

        if agent_id != 0:
            node.blackboard["latham_agent_id"] = agent_id
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name='Wait For Latham Inside Dungeon', condition_fn=_check, throttle_interval_ms=500, timeout_ms=timeout_ms))


def CollectInsideReward() -> BehaviorTree:
    """
    Collect the Cold Vengeance reward from Latham inside the dungeon.

    Wait until Latham is actually resolvable by name before targeting her.
    The lookup is retried every 500 ms for up to 30 seconds, without logging
    each internal attempt.
    """
    return BT.Sequence(
        name="Collect Inside Reward",
        children=[
            WaitForLathamInside(
                timeout_ms=30_000,
            ),
            BT.TargetAgentByName(agent_name='Latham', log=True),
            BT.LogMessage(message='Latham was found near the final chest. Attempting to collect the Cold Vengeance reward.', module_name=MODULE_NAME),
            BT.InteractTargetAndSendDialog(dialog_id=0x832A07, multi_account=True, log=True),
            BT.SendDialog(dialog_id=0x832A07, multi_account=True, log=True),
            BT.WaitForQuestCleared(QUEST_ID, timeout_ms=15000),
        ],
    )

def CollectRewardAndReturnToJaga(end_countdown_timeout_ms: int=190000) -> BehaviorTree:
    already_in_jaga = BT.Sequence(
        name="Skip Inside Reward - Already In Jaga Moraine",
        children=[
            BT.IsCurrentMap(map_id=JAGA_MORAINE, log=True),
            BT.LogMessage(message='The party is already in Jaga Moraine. Skipping the inside reward search and resuming the restart preparation.', module_name=MODULE_NAME),
            BT.Succeeder('InsideRewardAlreadyReturnedToJaga'),
        ],
    )

    reward_collected_inside = BT.Sequence(
        name="Collect Latham Reward Inside Dungeon",
        children=[
            # Do not gate the Latham lookup behind IsQuestState("complete").
            # TargetAgentByName works independently, while the quest-state mirror
            # can still report "active" for a short time after Frostmaw/chest.  If
            # Latham is present, try her directly and let WaitForQuestCleared be
            # the source of truth for whether the reward was actually collected.
            BT.IsCurrentMap(map_id=FROSTMAW_L5, log=True),
            BT.LogMessage(message='Level 5 confirmed after Frostmaw. Looking for Latham by name inside the dungeon.', module_name=MODULE_NAME),
            CollectInsideReward(),
            BT.WaitForQuestCleared(QUEST_ID, timeout_ms=15000),
            BT.LogMessage(message='Latham was found inside the dungeon and the Cold Vengeance reward was collected.', module_name=MODULE_NAME),
        ],
    )

    reward_not_collected_inside = BT.Sequence(
        name="Latham Unavailable Inside Dungeon",
        children=[
            BT.LogMessage(message='Latham was not found inside the dungeon or the inside reward could not be collected. The reward will be handled in Jaga Moraine.', module_name=MODULE_NAME),
            BT.Succeeder('InsideRewardUnavailable'),
        ],
    )

    return BT.Sequence(
        name="Collect Reward And Return To Jaga Moraine",
        children=[
            run.supplies(False),
            BT.Selector(name='Resolve Inside Reward', children=[already_in_jaga, reward_collected_inside, reward_not_collected_inside]),
            BT.LogMessage(message='Waiting for the end-of-dungeon countdown and the return to Jaga Moraine.', module_name=MODULE_NAME),
            BT.WaitForMapLoad(map_id=JAGA_MORAINE, timeout_ms=end_countdown_timeout_ms),
            BT.WaitUntilOnExplorable(timeout_ms=30000),
            BT.Wait(2000),
            BT.LogMessage(message='The party has returned to Jaga Moraine. Preparing the next dungeon run.', module_name=MODULE_NAME),
            BT.Move(Vec2f(1025.91, 25481.72), pause_on_combat=False, log=False),
        ],
    )


def ResolveLathamQuestAfterRun() -> BehaviorTree:
    """Resolve Cold Vengeance after the automatic return to Jaga Moraine.

    Two distinct flows are required:

    1) Reward collected from Latham inside Level 5:
       wait for the automatic return to Jaga Moraine, then retake Cold Vengeance
       directly from Latham. No Level 1 reset is needed.

    2) Reward could not be collected inside Level 5:
       wait for Jaga Moraine, collect the pending reward from Latham, enter
       Level 1 once, exit back to Jaga Moraine, then retake Cold Vengeance.
    """

    quest_already_active = BT.Sequence(
        name="Keep Active Cold Vengeance Quest",
        children=[
            BT.IsQuestState(quest_id=QUEST_ID, state="active", log=True),
            BT.LogMessage(
                message="Cold Vengeance is already active for the next run.",
                module_name=MODULE_NAME,
            ),
        ],
    )

    # If the reward was successfully collected inside Level 5, the quest is
    # cleared/missing when the party returns to Jaga Moraine. In this case
    # Latham can be used directly to retake Cold Vengeance.
    reward_collected_inside = BT.Sequence(
        name="Retake Cold Vengeance After Inside Reward",
        children=[
            BT.IsQuestState(quest_id=QUEST_ID, state="missing", log=True),
            BT.LogMessage(
                message=(
                    "Cold Vengeance reward was collected inside the dungeon. "
                    "Retaking the quest from Latham in Jaga Moraine."
                ),
                module_name=MODULE_NAME,
            ),
            BT.MoveAndDialog(
                Vec2f(1025.91, 25481.72),
                dialog_id=0x832A01,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(QUEST_ID, timeout_ms=15_000),
        ],
    )

    # If Latham could not be used inside the dungeon, Cold Vengeance remains
    # complete when Jaga Moraine loads. Collect the reward outside, then perform
    # the same Level 1 entry/exit reset used by Shandra before retaking the quest.
    reward_not_collected_inside = BT.Sequence(
        name="Collect Outside Reward Reset Latham And Retake Cold Vengeance",
        children=[
            BT.IsQuestState(quest_id=QUEST_ID, state="complete", log=True),
            BT.LogMessage(
                message=(
                    "Cold Vengeance reward is still pending. Collecting it from "
                    "Latham in Jaga Moraine before resetting the quest offer."
                ),
                module_name=MODULE_NAME,
            ),
            BT.MoveAndDialog(
                Vec2f(1025.91, 25481.72),
                dialog_id=0x832A07,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForQuestCleared(QUEST_ID, timeout_ms=15_000),

            BT.LogMessage(
                message=(
                    "Reward collected in Jaga Moraine. Entering and leaving "
                    "Level 1 once before retaking Cold Vengeance."
                ),
                module_name=MODULE_NAME,
            ),
            EnterFrostmaw(enable_consumables_on_entry=False),
            BT.MoveAndExitMap(
                Vec2f(-17505, 18508),
                target_map_id=JAGA_MORAINE,
                log=False,
                timeout_ms=10_000
            ),

            BT.Wait(2_000),

            BT.MoveAndDialog(
                Vec2f(1025.91, 25481.72),
                dialog_id=0x832A01,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(QUEST_ID, timeout_ms=15_000),
        ],
    )

    return BT.Sequence(
        name="Resolve Latham Quest After Run",
        children=[
            # Never try to resolve the next quest before the automatic dungeon
            # return has completed.
            BT.IsCurrentMap(map_id=JAGA_MORAINE, log=True),
            BT.Selector(
                name="Resolve Cold Vengeance State In Jaga Moraine",
                children=[
                    quest_already_active,
                    reward_collected_inside,
                    reward_not_collected_inside,
                ],
            ),
            BT.IsQuestState(quest_id=QUEST_ID, state="active", log=True),
        ],
    )

def PrepareNextDungeonRun() -> BehaviorTree:
    already_inside = BT.Sequence(name='Next Run Already Entered', children=[BT.IsCurrentMap(map_id=FROSTMAW_L1, log=True), BT.IsQuestState(quest_id=QUEST_ID, state='active', log=True)])

    continue_from_jaga = BT.Sequence(
        name='Enter Next Run From Jaga Moraine',
        children=[
            BT.IsCurrentMap(map_id=JAGA_MORAINE, log=True),
            BT.IsQuestState(quest_id=QUEST_ID, state='active', log=True),
            # Normal loop: keep the party created at startup. No reform, no
            # outpost-only restock; simply re-enter Frostmaw with Cold Vengeance active.
            EnterFrostmaw(),
        ],
    )

    continue_after_maintenance = BT.Sequence(
        name="Reform Party And Enter Next Run From Sifhalla",
        children=[
            BT.IsCurrentMap(map_id=SIFHALLA, log=True),
            BT.IsQuestState(quest_id=QUEST_ID, state='active', log=True),
            run.create_party(),
            run.set_difficulty(),
            run.restock(),
            TravelFrostmaw(),
            EnterFrostmaw(),
        ],
    )

    return BT.Selector(name='Prepare Next Dungeon Run', children=[already_inside, continue_from_jaga, continue_after_maintenance])


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    dungeon_run_steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        ("Travel To Frostmaw", TravelFrostmaw),
        ("Enter Frostmaw", EnterFrostmaw),

        ("Level 1 Start", Level1_Start),
        *_clear_point_steps("Level 1 Route",FROSTMAW_L1,L1_ROUTE,skip_if_in_maps=(FROSTMAW_L2,FROSTMAW_L3,FROSTMAW_L4,FROSTMAW_L5,),),
        ("Level 1 Enter Level 2", Level1_EnterLevel2),

        ("Level 2 Start", Level2_Start),
        *_clear_point_steps("Level 2 Route A",FROSTMAW_L2,L2_ROUTE_A,skip_if_in_maps=(FROSTMAW_L3,FROSTMAW_L4,FROSTMAW_L5,),),
        ("Level 2 Mid Blessing", Level2_MidBlessing),
        *_clear_point_steps("Level 2 Route B",FROSTMAW_L2,L2_ROUTE_B,skip_if_in_maps=(FROSTMAW_L3,FROSTMAW_L4,FROSTMAW_L5,),),
        ("Level 2 Enter Level 3", Level2_EnterLevel3),

        ("Level 3 Start", Level3_Start),
        *_clear_point_steps("Level 3 Route A",FROSTMAW_L3,L3_ROUTE_A,skip_if_in_maps=(FROSTMAW_L4,FROSTMAW_L5,),),
        ("Level 3 Mid Blessing", Level3_MidBlessing),
        *_clear_point_steps("Level 3 Route B",FROSTMAW_L3,L3_ROUTE_B,skip_if_in_maps=(FROSTMAW_L4,FROSTMAW_L5,),),
        ("Level 3 Enter Level 4", Level3_EnterLevel4),

        ("Level 4 Start", Level4_Start),
        *_clear_point_steps(
        "Level 4 Route A",FROSTMAW_L4,L4_ROUTE_A,skip_if_in_maps=(FROSTMAW_L5,),),
        ("Level 4 Mid Blessing", Level4_MidBlessing),
        *_clear_point_steps("Level 4 Route B",FROSTMAW_L4,L4_ROUTE_B,skip_if_in_maps=(FROSTMAW_L5,),),
        ("Level 4 Enter Level 5", Level4_EnterLevel5),
        ("Level 5 Start", Level5_Start),*_clear_point_steps("Level 5 Boss Route",FROSTMAW_L5,L5_BOSS_ROUTE,),
        ("Open Burrows Chest", Level5_OpenChest),
    ]

    return [
        ("Initialize Bot", run.initialize),
        ("Prepare Party And Supplies", PrepareRun),

        *dungeon_run_steps,

        ("Collect Reward And Return To Jaga", CollectRewardAndReturnToJaga),
        ("Resolve Latham Quest", ResolveLathamQuestAfterRun),
        ("Inventory Check And Maintenance", run.check_bags),
        ("Prepare Next Dungeon Run", PrepareNextDungeonRun),
    ]


def main() -> None:
    run.main(get_execution_steps)


if __name__ == "__main__":
    main()
