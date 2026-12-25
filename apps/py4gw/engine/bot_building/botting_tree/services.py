"""Background services: party wipes, dead members, summoning stones, leaving hopeless fights."""

import math
import time
from typing import Callable
from typing import Sequence
from typing import TypedDict

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

# Lock target shared by every summoning stone (any positive id works; this one is a summon item).
_SUMMON_LOCK_MODEL_ID = 37810  # ModelID.Legionnaire_Summoning_Crystal


class _PartyMemberRecoveryState(TypedDict):
    target_id: int
    target_xy: tuple[float, float] | None
    regroup_xy: tuple[float, float] | None
    move_tree: BehaviorTree | None
    next_retry_ms: float
    last_wait_log_ms: float
    last_log_key: str
    map_id: int
    recovery_started_ms: float | None
    timed_out_dead_ids: set[int]


class _SummoningStoneServiceState(TypedDict):
    map_id: int
    map_entered_ms: float
    saw_active_summon: bool
    recovering: bool
    targets: list[tuple[str, str]]
    target_index: int
    next_attempt_ms: float


class BottingTreeServicesMixin:

    @staticmethod
    def PartyMemberRecoveryServiceTree(
        enabled: bool | Callable[[], bool] = True,
        regroup_distance: float = 500.0,
        move_tolerance: float = 100.0,
        retry_interval_ms: float = 2000.0,
        wait_log_interval_ms: float = 15000.0,
        log: bool = True,
        recovery_timeout_ms: float = 60000.0,
    ) -> BehaviorTree:
        """Pause planner progression and regroup safely for a dead party member.

        This is the shared BottingTree partial-death recovery service.  A full
        party wipe is deliberately left to ``PartyWipeRecoveryServiceTree``.

        Behaviour:
        - any partial party death freezes planner progression;
        - while combat is active, recovery movement/flags are cleared and no new
          recovery order is issued;
        - once combat is over, living members regroup at a point exactly
          ``regroup_distance`` units from the selected corpse;
        - remote HeroAI accounts are temporarily flagged to that safe point,
          including when the local leader is the dead member;
        - the living local player approaches the same safe point and HeroAI owns
          the actual resurrection action;
        - all recovery flags are restored as soon as combat resumes, the party is
          alive again, the map changes, or wipe recovery takes ownership.
        """
        from py4gw.engine.bot_building.steps.behaviour_trees.party import _TemporaryMultiboxFlags

        state: _PartyMemberRecoveryState = {
            "target_id": 0,
            "target_xy": None,
            "regroup_xy": None,
            "move_tree": None,
            "next_retry_ms": 0.0,
            "last_wait_log_ms": 0.0,
            "last_log_key": "",
            "map_id": 0,
            "recovery_started_ms": None,
            "timed_out_dead_ids": set(),
        }

        safe_distance = max(1.0, float(regroup_distance))
        tolerance = max(1.0, float(move_tolerance))
        retry_ms = max(100.0, float(retry_interval_ms))
        wait_log_ms = max(1000.0, float(wait_log_interval_ms))
        timeout_ms = max(1000.0, float(recovery_timeout_ms))
        corpse_retarget_distance = max(100.0, tolerance)

        def _log(message: str, message_type=PySystem.Console.MessageType.Info) -> None:
            if log:
                PySystem.Console.Log("PartyMemberRecoveryService", message, message_type)

        warning_times: dict[str, float] = {}

        def _warn(message: str) -> None:
            now = time.monotonic()
            if now - warning_times.get(message, float("-inf")) < 15.0:
                return
            if len(warning_times) >= 128:
                warning_times.clear()
            warning_times[message] = now
            PySystem.Console.Log("PartyMemberRecoveryService", message, PySystem.Console.MessageType.Warning)

        flags = _TemporaryMultiboxFlags(_warn)

        def _enabled() -> bool:
            try:
                return bool(enabled() if callable(enabled) else enabled)
            except Exception as exc:
                _warn(f"_enabled: {exc}")
                return False

        def _restore_remote_flags() -> None:
            restored, preserved = flags.restore()
            if restored or preserved:
                _log(f"Recovery flag cleanup: restored={restored}, preserved_user_flags={preserved}.")

        def _clear_target(*, restore_flags: bool = True) -> None:
            if restore_flags:
                _restore_remote_flags()
            move_tree = state.get("move_tree")
            if move_tree is not None:
                try:
                    move_tree.reset()
                except Exception as exc:
                    _warn(f"_clear_target: {exc}")
                    pass
            state["target_id"] = 0
            state["target_xy"] = None
            state["regroup_xy"] = None
            state["move_tree"] = None
            state["next_retry_ms"] = 0.0
            state["last_wait_log_ms"] = 0.0

        def _set_blackboard(node: BehaviorTree.Node, *, active: bool, target_id: int = 0, released: bool = False) -> None:
            node.blackboard["party_member_recovery_released"] = released
            node.blackboard["party_member_recovery_active"] = bool(active)
            node.blackboard["party_member_recovery_target_id"] = int(target_id)

        def _party_member_agent_ids() -> tuple[list[int], int]:
            from py4gw.engine.game.Agent import Agent

            try:
                expected_size = max(0, int(GLOBAL_CACHE.Party.GetPartySize() or 0))
                agent_ids: list[int] = []
                seen: set[int] = set()

                for player in GLOBAL_CACHE.Party.GetPlayers() or []:
                    login_number = int(getattr(player, "login_number", 0) or 0)
                    if login_number <= 0:
                        continue
                    agent_id = int(GLOBAL_CACHE.Party.Players.GetAgentIDByLoginNumber(login_number) or 0)
                    if agent_id > 0 and Agent.IsValid(agent_id) and agent_id not in seen:
                        seen.add(agent_id)
                        agent_ids.append(agent_id)

                for member in GLOBAL_CACHE.Party.GetHeroes() or []:
                    agent_id = int(getattr(member, "agent_id", 0) or 0)
                    if agent_id > 0 and Agent.IsValid(agent_id) and agent_id not in seen:
                        seen.add(agent_id)
                        agent_ids.append(agent_id)

                for member in GLOBAL_CACHE.Party.GetHenchmen() or []:
                    agent_id = int(getattr(member, "agent_id", 0) or 0)
                    if agent_id > 0 and Agent.IsValid(agent_id) and agent_id not in seen:
                        seen.add(agent_id)
                        agent_ids.append(agent_id)

                return agent_ids, expected_size
            except Exception as exc:
                _warn(f"_party_member_agent_ids: {exc}")
                return [], 0

        def _member_label(agent_id: int) -> str:
            from py4gw.engine.game.Agent import Agent

            try:
                name = str(Agent.GetNameByID(int(agent_id)) or "").strip()
                if name:
                    return name
            except Exception as exc:
                _warn(f"_member_label: {exc}")
                pass
            return f"agent {int(agent_id)}"

        def _combat_active(node: BehaviorTree.Node) -> bool:
            if bool(node.blackboard.get("COMBAT_ACTIVE", False)):
                return True
            try:
                from py4gw.engine.systems.hero_ai.combat_range import hero_ai_combat_detected
                return bool(hero_ai_combat_detected(include_party=True))
            except Exception as exc:
                _warn(f"_combat_active: {exc}")
                try:
                    return bool(Routines.Checks.Agents.InDanger())
                except Exception as exc:
                    _warn(f"_combat_active: {exc}")
                    return False

        def _safe_regroup_position(
            corpse_xy: tuple[float, float],
            local_id: int,
            dead_ids: list[int],
            member_ids: list[int],
        ) -> tuple[float, float]:
            from py4gw.engine.game.Agent import Agent

            cx, cy = float(corpse_xy[0]), float(corpse_xy[1])
            dead = {int(agent_id) for agent_id in dead_ids}
            anchor: tuple[float, float] | None = None

            if local_id > 0 and local_id not in dead:
                try:
                    ax, ay = Agent.GetXY(local_id)
                    anchor = (float(ax), float(ay))
                except Exception as exc:
                    _warn(f"_safe_regroup_position: {exc}")
                    anchor = None

            if anchor is None:
                best_distance_sq: float | None = None
                for agent_id in member_ids:
                    agent_id = int(agent_id)
                    if agent_id <= 0 or agent_id in dead:
                        continue
                    try:
                        ax, ay = Agent.GetXY(agent_id)
                        ax, ay = float(ax), float(ay)
                    except Exception as exc:
                        _warn(f"_safe_regroup_position: {exc}")
                        continue
                    distance_sq = (ax - cx) ** 2 + (ay - cy) ** 2
                    if best_distance_sq is None or distance_sq < best_distance_sq:
                        best_distance_sq = distance_sq
                        anchor = (ax, ay)

            if anchor is None:
                return (cx + safe_distance, cy)

            dx = anchor[0] - cx
            dy = anchor[1] - cy
            length = math.hypot(dx, dy)
            if length <= 1.0:
                return (cx + safe_distance, cy)

            scale = safe_distance / length
            return (cx + dx * scale, cy + dy * scale)

        def _reset_episode() -> None:
            flags.reset_episode()
            state["recovery_started_ms"] = None
            state["timed_out_dead_ids"].clear()

        def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
            from py4gw.engine.game.Agent import Agent
            from py4gw.engine.game.Map import Map
            from py4gw.engine.game.Player import Player

            if not _enabled():
                _clear_target(restore_flags=True)
                _reset_episode()
                _set_blackboard(node, active=False, released=True)
                state["last_log_key"] = ""
                return BehaviorTree.NodeState.RUNNING

            if (
                Map.IsMapLoading()
                or not Map.IsMapReady()
                or not Map.IsExplorable()
                or not GLOBAL_CACHE.Party.IsPartyLoaded()
            ):
                _clear_target(restore_flags=True)
                _reset_episode()
                state["map_id"] = 0
                _set_blackboard(node, active=False)
                state["last_log_key"] = ""
                return BehaviorTree.NodeState.RUNNING

            map_id = int(Map.GetMapID() or 0)
            if state["map_id"] != map_id:
                _clear_target(restore_flags=True)
                _reset_episode()
                state["map_id"] = map_id
                state["last_log_key"] = ""

            member_ids, expected_size = _party_member_agent_ids()
            if not member_ids:
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=False)
                return BehaviorTree.NodeState.RUNNING

            dead_ids = [agent_id for agent_id in member_ids if Agent.IsDead(int(agent_id))]
            if not dead_ids:
                was_active = bool(node.blackboard.get("party_member_recovery_active", False))
                _clear_target(restore_flags=True)
                _reset_episode()
                _set_blackboard(node, active=False)
                if was_active:
                    _log("Every party member is alive. Planner recovery released.", PySystem.Console.MessageType.Success)
                state["last_log_key"] = ""
                return BehaviorTree.NodeState.RUNNING

            # A total wipe belongs exclusively to the existing wipe service.
            if (
                (len(dead_ids) >= len(member_ids) and expected_size > 0 and len(member_ids) >= expected_size)
                or Routines.Checks.Party.IsPartyWiped()
                or bool(node.blackboard.get("party_wipe_recovery_active", False))
            ):
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=False)
                _reset_episode()
                state["last_log_key"] = "wipe"
                return BehaviorTree.NodeState.RUNNING

            dead_set = set(dead_ids)
            # After timeout, do not immediately re-enter recovery for the same
            # unresolved casualties. A new death can start a fresh attempt.
            if state["timed_out_dead_ids"]:
                state["timed_out_dead_ids"].intersection_update(dead_set)
                if dead_set <= state["timed_out_dead_ids"]:
                    _set_blackboard(node, active=False, released=True)
                    return BehaviorTree.NodeState.RUNNING
                state["timed_out_dead_ids"].clear()
                state["recovery_started_ms"] = None

            dead_labels = tuple(_member_label(agent_id) for agent_id in dead_ids)
            _set_blackboard(node, active=True, target_id=int(state["target_id"] or 0))

            # Dungeon-specific mechanics may temporarily block resurrection
            # recovery without taking ownership of movement/flags themselves.
            # The shared service remains the sole owner of corpse regrouping.
            if bool(node.blackboard.get("party_member_recovery_blocked", False)):
                reason = str(
                    node.blackboard.get("party_member_recovery_block_reason", "external recovery blocker")
                    or "external recovery blocker"
                )
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=True)
                state["recovery_started_ms"] = None
                key = "blocked:" + reason
                if state["last_log_key"] != key:
                    _log(
                        f"Dead member recovery blocked by {reason}; recovery flags cleared and recovery postponed. "
                        f"Dead: {', '.join(dead_labels)}."
                    )
                    state["last_log_key"] = key
                return BehaviorTree.NodeState.RUNNING

            # Partial death freezes the planner immediately, but corpse recovery
            # must never compete with HeroAI combat movement.
            if _combat_active(node):
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=True)
                state["recovery_started_ms"] = None
                key = "combat"
                if state["last_log_key"] != key:
                    _log(
                        f"Dead member detected during combat; recovery flags cleared and recovery postponed. Dead: {', '.join(dead_labels)}."
                    )
                    state["last_log_key"] = key
                return BehaviorTree.NodeState.RUNNING

            now_ms = time.monotonic() * 1000.0
            started_ms = state["recovery_started_ms"]
            if started_ms is None:
                state["recovery_started_ms"] = now_ms
            elif now_ms - started_ms >= timeout_ms:
                _clear_target(restore_flags=True)
                state["timed_out_dead_ids"] = dead_set
                state["recovery_started_ms"] = None
                _set_blackboard(node, active=False, released=True)
                _log(
                    f"Recovery timed out after {timeout_ms / 1000.0:.1f}s out of combat; "
                    f"releasing planner with unresolved members: {', '.join(dead_labels)}.",
                    PySystem.Console.MessageType.Warning,
                )
                return BehaviorTree.NodeState.RUNNING

            # If party membership is still resolving, never issue remote flags.
            # The planner remains paused because at least one resolved member is dead.
            if expected_size > 0 and len(member_ids) < expected_size:
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=True)
                key = f"unresolved:{len(member_ids)}/{expected_size}"
                if state["last_log_key"] != key:
                    _log(
                        f"Party state incomplete ({len(member_ids)}/{expected_size}); postponing member recovery.",
                        PySystem.Console.MessageType.Warning,
                    )
                    state["last_log_key"] = key
                return BehaviorTree.NodeState.RUNNING

            local_id = int(Player.GetAgentID() or 0)
            local_alive = local_id > 0 and local_id not in dead_ids and Agent.IsAlive(local_id)

            if local_id in dead_ids:
                target_id = local_id
            elif state["target_id"] in dead_ids:
                target_id = state["target_id"]
            elif local_alive:
                try:
                    px, py = Agent.GetXY(local_id)
                    target_id = min(
                        dead_ids,
                        key=lambda agent_id: (
                            (float(Agent.GetXY(agent_id)[0]) - float(px)) ** 2
                            + (float(Agent.GetXY(agent_id)[1]) - float(py)) ** 2
                        ),
                    )
                except Exception as exc:
                    _warn(f"_tick: {exc}")
                    target_id = int(dead_ids[0])
            else:
                target_id = int(dead_ids[0])

            try:
                tx, ty = Agent.GetXY(target_id)
                target_xy = (float(tx), float(ty))
            except Exception as exc:
                _warn(f"_tick: {exc}")
                return BehaviorTree.NodeState.RUNNING

            previous_xy = state["target_xy"]
            if (
                state["target_id"] != target_id
                or previous_xy is None
                or math.hypot(target_xy[0] - previous_xy[0], target_xy[1] - previous_xy[1]) >= corpse_retarget_distance
                or state["regroup_xy"] is None
            ):
                regroup_xy = _safe_regroup_position(target_xy, local_id, dead_ids, member_ids)
                # Preserve original follower flags across corpse changes; only the
                # active movement target is reset here.
                move_tree = state.get("move_tree")
                if move_tree is not None:
                    try:
                        move_tree.reset()
                    except Exception as exc:
                        _warn(f"_tick: {exc}")
                        pass
                state["target_id"] = target_id
                state["target_xy"] = target_xy
                state["regroup_xy"] = regroup_xy
                state["move_tree"] = None
                state["next_retry_ms"] = 0.0
                state["last_wait_log_ms"] = 0.0
                _log(
                    f"Recovery target {_member_label(target_id)} (agent={target_id}); safe regroup "
                    f"at ({regroup_xy[0]:.0f}, {regroup_xy[1]:.0f}), {safe_distance:.0f}u from corpse."
                )

            regroup_xy = state["regroup_xy"]
            if not isinstance(regroup_xy, tuple):
                return BehaviorTree.NodeState.RUNNING

            # Re-check immediately before writing flags to close the race where a
            # fight begins between target selection and flag dispatch.
            if _combat_active(node):
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=True)
                state["recovery_started_ms"] = None
                state["last_log_key"] = "combat"
                return BehaviorTree.NodeState.RUNNING

            _set_blackboard(node, active=True, target_id=target_id)
            try:
                flags.sync(regroup_xy, dead_ids, member_ids)
            except Exception as exc:
                _warn(f"Follower recovery positioning failed: {exc}")

            if not local_alive:
                state["last_log_key"] = "recovering:" + "|".join(dead_labels)
                return BehaviorTree.NodeState.RUNNING

            try:
                px, py = Agent.GetXY(local_id)
                corpse_distance = math.hypot(float(px) - target_xy[0], float(py) - target_xy[1])
                regroup_gap = math.hypot(float(px) - regroup_xy[0], float(py) - regroup_xy[1])
            except Exception as exc:
                _warn(f"_tick: {exc}")
                return BehaviorTree.NodeState.RUNNING

            now_ms = time.monotonic() * 1000.0
            if corpse_distance <= safe_distance or regroup_gap <= tolerance:
                move_tree = state.get("move_tree")
                if move_tree is not None:
                    try:
                        move_tree.reset()
                    except Exception as exc:
                        _warn(f"_tick: {exc}")
                        pass
                state["move_tree"] = None
                if now_ms - float(state["last_wait_log_ms"] or 0.0) >= wait_log_ms:
                    _log(
                        f"In resurrection range of {_member_label(target_id)} ({corpse_distance:.0f}u); waiting for HeroAI resurrection."
                    )
                    state["last_wait_log_ms"] = now_ms
                state["last_log_key"] = "recovering:" + "|".join(dead_labels)
                return BehaviorTree.NodeState.RUNNING

            if now_ms < float(state["next_retry_ms"] or 0.0):
                return BehaviorTree.NodeState.RUNNING

            move_tree = state.get("move_tree")
            if move_tree is None:
                move_tree = BTMovement.Move(
                    float(regroup_xy[0]),
                    float(regroup_xy[1]),
                    tolerance=tolerance,
                    timeout_ms=30000,
                    pause_on_combat=True,
                    flag_heroes_to_waypoint=False,
                    log=False,
                    ignore_destination_obstacles=True,
                )
                state["move_tree"] = move_tree
                _log(
                    f"Moving to safe regroup point {safe_distance:.0f}u from fallen {_member_label(target_id)}."
                )

            move_tree.blackboard = node.blackboard
            result = BehaviorTree.Node._normalize_state(move_tree.tick())

            # Combat may start during the movement tick itself. Clear every
            # recovery flag before yielding control back to HeroAI.
            if _combat_active(node):
                _clear_target(restore_flags=True)
                _set_blackboard(node, active=True)
                state["recovery_started_ms"] = None
                state["last_log_key"] = "combat"
                return BehaviorTree.NodeState.RUNNING

            if result == BehaviorTree.NodeState.FAILURE:
                _log(
                    f"Recovery approach to {_member_label(target_id)} failed; retrying in {retry_ms / 1000.0:.1f}s.",
                    PySystem.Console.MessageType.Warning,
                )
                state["move_tree"] = None
                state["next_retry_ms"] = now_ms + retry_ms
            elif result == BehaviorTree.NodeState.SUCCESS:
                state["move_tree"] = None
                state["next_retry_ms"] = now_ms + 500.0

            state["last_log_key"] = "recovering:" + "|".join(dead_labels)
            return BehaviorTree.NodeState.RUNNING

        class _RecoveryActionNode(BehaviorTree.ActionNode):
            def reset(self) -> None:
                _clear_target(restore_flags=True)
                _reset_episode()
                state["map_id"] = 0
                state["last_log_key"] = ""
                _set_blackboard(self, active=False)
                super().reset()

        return BehaviorTree(
            _RecoveryActionNode(
                name="PartyMemberRecoveryService",
                action_fn=_tick,
                aftercast_ms=100,
            )
        )

    @staticmethod
    def SummoningStonePartyServiceTree(
        enabled: bool | Callable[[], bool] = True,
        map_ids: Sequence[int] | None = None,
        initial_grace_ms: float = 3000.0,
        attempt_interval_ms: float = 5000.0,
        retry_cycle_delay_ms: float = 15000.0,
        log: bool = True,
        only_emails: Sequence[str] | None = None,
        model_ids: Sequence[int] | Callable[[], Sequence[int]] | None = None,
        excluded_summon_npc_names: Sequence[str] = (),
    ) -> BehaviorTree:
        """Keep one summoning-stone ally active for a multibox party.

        The service asks active accounts in the local party, one at a time, through
        ``SharedCommandType.UseSummoningStone``. The receiver-side Messaging handler
        owns Summoning Sickness checks and the final item use. Once an active summon
        is observed, requests stop; if that summon disappears, a new
        account-by-account cycle begins.

        ``only_emails`` narrows the accounts asked to that list; None means every
        party account. ``model_ids`` (or a callable returning them) limits the stones
        to that list in that order: only accounts carrying one are asked, and the
        first one they carry is sent as the stone to use. None leaves the choice to
        the receiver's priority. Requests take the whiteboard consumable-use lock, so
        several accounts running this service do not summon at the same moment.
        ``excluded_summon_npc_names`` names party allies that are not summons (escort
        NPCs such as Tekks); they are ignored here and by the receiving account.
        """
        state: _SummoningStoneServiceState = {
            "map_id": 0,
            "map_entered_ms": 0.0,
            "saw_active_summon": False,
            "recovering": False,
            "targets": [],
            "target_index": 0,
            "next_attempt_ms": 0.0,
        }
        allowed_maps = {int(map_id) for map_id in (map_ids or ()) if int(map_id) > 0}
        excluded_names = tuple(str(name).strip() for name in excluded_summon_npc_names if str(name).strip())
        excluded_names_csv = ",".join(excluded_names)
        wanted_emails = (
            {str(email or "").strip() for email in only_emails}
            if only_emails is not None
            else None
        )

        def _wanted_models() -> list[int] | None:
            if model_ids is None:
                return None
            raw = model_ids() if callable(model_ids) else model_ids
            return [int(model_id) for model_id in raw if int(model_id or 0) > 0]

        def _stone_for(email: str) -> int | None:
            """The stone to send: 0 = receiver's choice, None = this account carries none of the list."""
            wanted = _wanted_models()
            if wanted is None:
                return 0
            for model_id in wanted:
                if GLOBAL_CACHE.ShMem.AccountHasInventoryModel(email, model_id):
                    return model_id
            return None

        def _log(message: str, message_type=PySystem.Console.MessageType.Info) -> None:
            if not log:
                return
            PySystem.Console.Log(
                "SummoningStonePartyService",
                message,
                message_type,
            )

        def _enabled() -> bool:
            return bool(enabled() if callable(enabled) else enabled)

        def _reset_for_map(map_id: int) -> None:
            state["map_id"] = int(map_id)
            state["map_entered_ms"] = time.monotonic() * 1000.0
            state["saw_active_summon"] = False
            state["recovering"] = False
            state["targets"] = []
            state["target_index"] = 0
            state["next_attempt_ms"] = 0.0

        def _reset_disabled() -> None:
            state["map_id"] = 0
            state["map_entered_ms"] = 0.0
            state["saw_active_summon"] = False
            state["recovering"] = False
            state["targets"] = []
            state["target_index"] = 0
            state["next_attempt_ms"] = 0.0


        def _refresh_targets() -> list[tuple[str, str]]:
            from py4gw.engine.bot_building.steps.behaviour_trees.shared import _account_character_name
            from py4gw.engine.bot_building.steps.behaviour_trees.shared import account_emails_in_local_party
            from py4gw.engine.game.Player import Player

            sender_email = str(Player.GetAccountEmail() or "").strip()
            if not sender_email:
                state["targets"] = []
                return []

            emails = account_emails_in_local_party(include_self=True)

            # Try the local account first, then other party members.
            emails.sort(key=lambda email: email != sender_email)

            targets: list[tuple[str, str]] = []

            for email in emails:
                if wanted_emails is not None and email not in wanted_emails:
                    continue
                account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(email)

                if email == sender_email:
                    label = str(Player.GetName() or email)
                elif account is not None:
                    label = _account_character_name(account) or email
                else:
                    continue

                targets.append((email, label))

            state["targets"] = targets
            return targets

        def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from py4gw.engine.game.Agent import Agent
            from py4gw.engine.game.Item import has_active_party_summon
            from py4gw.engine.game.Map import Map
            from py4gw.engine.game.Player import Player
            from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType

            if not _enabled():
                if int(state["map_id"] or 0) != 0:
                    _reset_disabled()
                return BehaviorTree.NodeState.RUNNING

            if Map.IsMapLoading() or not Map.IsMapReady() or not Map.IsExplorable():
                return BehaviorTree.NodeState.RUNNING
            if not GLOBAL_CACHE.Party.IsPartyLoaded():
                return BehaviorTree.NodeState.RUNNING

            map_id = int(Map.GetMapID() or 0)
            if allowed_maps and map_id not in allowed_maps:
                return BehaviorTree.NodeState.RUNNING
            if map_id != int(state["map_id"] or 0):
                _reset_for_map(map_id)
                _log(
                    f"Map {map_id}: summon watcher active; first check after {max(0.0, float(initial_grace_ms)) / 1000.0:.1f}s."
                )
                return BehaviorTree.NodeState.RUNNING

            player_id = int(Player.GetAgentID() or 0)
            if player_id <= 0 or not Agent.IsValid(player_id) or Agent.IsDead(player_id):
                return BehaviorTree.NodeState.RUNNING
            if Routines.Checks.Party.IsPartyWiped():
                return BehaviorTree.NodeState.RUNNING

            summon_alive = has_active_party_summon(excluded_npc_names=excluded_names)

            if summon_alive:
                if bool(state["recovering"]):
                    _log("Summoned ally detected; request cycle stopped.", PySystem.Console.MessageType.Success)
                elif not bool(state["saw_active_summon"]):
                    _log("Active summoned ally detected; replacement monitoring enabled.",PySystem.Console.MessageType.Success,)
                state["saw_active_summon"] = True
                state["recovering"] = False
                state["targets"] = []
                state["target_index"] = 0
                state["next_attempt_ms"] = 0.0
                return BehaviorTree.NodeState.RUNNING

            now_ms = time.monotonic() * 1000.0
            initial_missing = not bool(state["saw_active_summon"])
            if initial_missing and now_ms - float(state["map_entered_ms"] or 0.0) < max(0.0, float(initial_grace_ms)):
                return BehaviorTree.NodeState.RUNNING

            if not bool(state["recovering"]):
                state["recovering"] = True
                state["target_index"] = 0
                state["next_attempt_ms"] = now_ms
                _refresh_targets()
                _log(
                    "No summon observed; trying party accounts one by one."
                    if initial_missing
                    else "Active summon disappeared; trying a replacement account by account.",
                    PySystem.Console.MessageType.Warning,
                )

            if now_ms < float(state["next_attempt_ms"] or 0.0):
                return BehaviorTree.NodeState.RUNNING

            targets: list[tuple[str, str]] = list(state["targets"] or [])
            if not targets:
                targets = _refresh_targets()
                if not targets:
                    state["next_attempt_ms"] = now_ms + max(250.0, float(retry_cycle_delay_ms))
                    return BehaviorTree.NodeState.RUNNING

            target_index = int(state["target_index"] or 0)
            if target_index >= len(targets):
                state["target_index"] = 0
                state["targets"] = _refresh_targets()
                state["next_attempt_ms"] = now_ms + max(250.0, float(retry_cycle_delay_ms))
                _log(
                    f"No summon detected after trying {len(targets)} account(s); retrying in {max(250.0, float(retry_cycle_delay_ms)) / 1000.0:.1f}s.",
                    PySystem.Console.MessageType.Warning,
                )
                return BehaviorTree.NodeState.RUNNING

            sender_email = str(Player.GetAccountEmail() or "").strip()
            if not sender_email:
                state["next_attempt_ms"] = now_ms + max(250.0, float(attempt_interval_ms))
                return BehaviorTree.NodeState.RUNNING

            receiver_email, label = targets[target_index]
            stone_model_id = _stone_for(receiver_email)
            if stone_model_id is None:
                state["target_index"] = target_index + 1
                return BehaviorTree.NodeState.RUNNING

            from py4gw.engine.systems.accounts.whiteboard_locks import claim_consumable_use

            # Every summon shares one lock: one summoning request in the party at a time.
            if not claim_consumable_use(
                _SUMMON_LOCK_MODEL_ID,
                int(GLOBAL_CACHE.Party.GetPartyID() or 0),
                int(max(250.0, float(attempt_interval_ms))) + 1000,
            ):
                state["next_attempt_ms"] = now_ms + max(250.0, float(attempt_interval_ms))
                return BehaviorTree.NodeState.RUNNING

            state["target_index"] = target_index + 1
            state["next_attempt_ms"] = now_ms + max(250.0, float(attempt_interval_ms))
            try:
                GLOBAL_CACHE.ShMem.SendMessage(
                    sender_email,
                    receiver_email,
                    SharedCommandType.UseSummoningStone,
                    (float(stone_model_id), 0.0, 0.0, 0.0),
                    (excluded_names_csv, "", "", ""),
                )
                _log(
                    f"Asking {label} to try a summoning stone ({target_index + 1}/{len(targets)})."
                )
            except Exception as exc:
                _log(
                    f"Summoning-stone request failed for {label}: {exc}",
                    PySystem.Console.MessageType.Warning,
                )

            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name="SummoningStonePartyService",
                action_fn=_tick,
                aftercast_ms=250,
            )
        )

    @staticmethod
    def PartyWipeRecoveryServiceTree(
        default_step_name: str | Callable[[], str | None] | None = None,
        return_interval_ms: float = 1000.0,
        shrine_step_resolver: Callable[[int, tuple[float, float], str], tuple[str, float] | str | None] | None = None,
    ) -> BehaviorTree:
        """
        Recover the planner after a party wipe.

        Two distinct recovery scenarios are supported:

        1. Recoverable wipe:
           - the party dies in an explorable area;
           - the player is revived at a shrine;
           - an optional resolver may select a safe already-reached named step
             near that shrine;
           - if no safe step can be resolved, the current named planner step is
             restarted exactly as before.

        2. Party defeated:
           - the party can no longer revive normally;
           - the game returns, or is instructed to return, to the outpost;
           - the current named planner step is restarted from the outpost.
        """
        state = {
            "active": False,
            "mode": "",
            "step_name": "",
            "failed_step_name": "",
            "last_return_ms": 0.0,
            "player_was_dead": False,
            "player_dead_pos": None,
            "suppressed_defeat_logged": False,
        }

        def _log(
            message: str,
            message_type=PySystem.Console.MessageType.Info,
        ) -> None:
            PySystem.Console.Log(
                "PartyWipeRecoveryService",
                message,
                message_type,
            )

        def _resolve_default_step_name() -> str:
            if callable(default_step_name):
                try:
                    resolved = default_step_name()
                except Exception:
                    resolved = None
            else:
                resolved = default_step_name

            return str(resolved or "")

        def _resolve_recovery_step(
            node: BehaviorTree.Node,
        ) -> str:
            current_step_name = str(
                node.blackboard.get(
                    "current_step_name",
                    "",
                )
                or ""
            )

            last_active_step_name = str(
                node.blackboard.get(
                    "last_active_planner_step_name",
                    "",
                )
                or ""
            )

            named_step_names = {
                str(name)
                for name in (
                    node.blackboard.get(
                        "named_planner_step_names",
                        [],
                    )
                    or []
                )
            }

            if (
                current_step_name
                and (
                    not named_step_names
                    or current_step_name
                    in named_step_names
                )
            ):
                return current_step_name

            if (
                last_active_step_name
                and (
                    not named_step_names
                    or last_active_step_name
                    in named_step_names
                )
            ):
                return last_active_step_name

            return _resolve_default_step_name()

        def _reset_state(
            node: BehaviorTree.Node,
        ) -> None:
            state["active"] = False
            state["mode"] = ""
            state["step_name"] = ""
            state["failed_step_name"] = ""
            state["last_return_ms"] = 0.0
            state["player_was_dead"] = False
            state["player_dead_pos"] = None

            node.blackboard[
                "party_wipe_recovery_active"
            ] = False

            node.blackboard[
                "party_wipe_recovery_mode"
            ] = ""

            node.blackboard[
                "party_wipe_recovery_step_name"
            ] = ""

        def _resolve_shrine_step(
            node: BehaviorTree.Node,
        ) -> tuple[str, float | None]:
            failed_step_name = str(
                state["failed_step_name"]
                or state["step_name"]
                or _resolve_recovery_step(node)
                or _resolve_default_step_name()
            )

            if not callable(shrine_step_resolver):
                return failed_step_name, None

            try:
                from py4gw.engine.game.Agent import Agent
                from py4gw.engine.game.Map import Map
                from py4gw.engine.game.Player import Player

                player_id = int(Player.GetAgentID() or 0)
                if player_id <= 0 or not Agent.IsValid(player_id):
                    return failed_step_name, None

                resolved = shrine_step_resolver(
                    int(Map.GetMapID() or 0),
                    Agent.GetXY(player_id),
                    failed_step_name,
                )

                if isinstance(resolved, tuple):
                    resolved_name = str(resolved[0] or "")
                    distance = float(resolved[1])
                else:
                    resolved_name = str(resolved or "")
                    distance = None

                if resolved_name:
                    return resolved_name, distance
            except Exception as exc:
                _log(
                    f"Shrine step resolver failed: {exc}. Falling back to '{failed_step_name}'.",
                    PySystem.Console.MessageType.Warning,
                )

            return failed_step_name, None

        def _request_step_restart(
            node: BehaviorTree.Node,
            *,
            shrine: bool = False,
        ) -> bool:
            if shrine:
                step_name, distance = _resolve_shrine_step(node)
                failed_step_name = str(
                    state["failed_step_name"]
                    or state["step_name"]
                    or _resolve_default_step_name()
                )

                if step_name and step_name != failed_step_name:
                    distance_text = "" if distance is None else f" ({distance:.0f} units from shrine)"
                    _log(
                        f"Shrine recovery selected safe step '{step_name}'{distance_text} instead of '{failed_step_name}'.",
                        PySystem.Console.MessageType.Success,
                    )
                state["step_name"] = step_name
            else:
                step_name = str(
                    state["step_name"]
                    or _resolve_default_step_name()
                )

            step_name = str(step_name or "")
            if not step_name:
                _log(
                    (
                        "Recovery completed, but no named planner "
                        "step could be resolved."
                    ),
                    PySystem.Console.MessageType.Warning,
                )
                return False

            node.blackboard["party_wipe_recovery_step_name"] = step_name
            node.blackboard["restart_step_name_request"] = step_name
            node.blackboard["restart_step_reason_request"] = (
                "shrine" if shrine else "defeated"
            )
            node.blackboard["restart_step_origin_step_name_request"] = str(
                state["failed_step_name"] or step_name
            )
            return True

        def _detect_revive_teleport() -> bool:
            """
            Detect a transition from the death location to a distant shrine.

            It handles both:
            - the dead agent being teleported before becoming alive;
            - the player becoming alive at a position far from the death point.
            """
            from py4gw.engine.basics.Utils import Utils
            from py4gw.engine.game.Agent import Agent
            from py4gw.engine.game.Player import Player
            from py4gw.engine.game_data.game_data_enums import Range

            player_id = Player.GetAgentID()

            if not Agent.IsValid(player_id):
                return False

            current_pos = Agent.GetXY(
                player_id
            )
            is_dead = bool(
                Agent.IsDead(player_id)
            )

            if is_dead:
                if not state["player_was_dead"]:
                    state["player_was_dead"] = True
                    state["player_dead_pos"] = current_pos
                    return False

                death_pos = state[
                    "player_dead_pos"
                ]

                if (
                    death_pos
                    and Utils.Distance(
                        death_pos,
                        current_pos,
                    )
                    > Range.Spellcast.value
                ):
                    # Some revive flows teleport the dead agent first.
                    state["player_was_dead"] = False
                    state["player_dead_pos"] = None
                    return True

                return False

            if not state["player_was_dead"]:
                return False

            state["player_was_dead"] = False

            death_pos = state[
                "player_dead_pos"
            ]
            state["player_dead_pos"] = None

            if not death_pos:
                return False

            return (
                Utils.Distance(
                    death_pos,
                    current_pos,
                )
                > Range.Spellcast.value
            )

        def _player_is_alive() -> bool:
            from py4gw.engine.game.Agent import Agent
            from py4gw.engine.game.Player import Player

            player_id = Player.GetAgentID()

            return bool(
                Agent.IsValid(player_id)
                and not Agent.IsDead(player_id)
            )

        def _can_resume_in_explorable() -> bool:
            from py4gw.engine.game.Map import Map

            return bool(
                Map.IsMapReady()
                and Map.IsExplorable()
                and GLOBAL_CACHE.Party.IsPartyLoaded()
                and _player_is_alive()
            )

        def _can_resume_from_outpost() -> bool:
            from py4gw.engine.game.Map import Map

            return bool(
                Map.IsMapReady()
                and Map.IsOutpost()
                and GLOBAL_CACHE.Party.IsPartyLoaded()
            )

        def _begin_recovery(
            node: BehaviorTree.Node,
            mode: str,
        ) -> None:
            from py4gw.engine.basics.ActionQueue import ActionQueueManager

            step_name = _resolve_recovery_step(
                node
            )

            state["active"] = True
            state["mode"] = mode
            state["step_name"] = step_name
            state["failed_step_name"] = step_name
            state["last_return_ms"] = 0.0

            node.blackboard[
                "party_wipe_recovery_active"
            ] = True

            node.blackboard[
                "party_wipe_recovery_mode"
            ] = mode

            node.blackboard[
                "party_wipe_recovery_step_name"
            ] = step_name

            ActionQueueManager().ResetAllQueues()

            if mode == "defeated":
                _log(
                    (
                        "Party defeated. Waiting for the outpost "
                        f"before restarting step '{step_name}'."
                    ),
                    PySystem.Console.MessageType.Warning,
                )
            else:
                _log(
                    (
                        "Recoverable party wipe detected. "
                        "Waiting for shrine revival before "
                        f"restarting step '{step_name}'."
                    ),
                    PySystem.Console.MessageType.Warning,
                )

        def _tick_party_wipe_service(
            node: BehaviorTree.Node,
        ) -> BehaviorTree.NodeState:
            from py4gw.engine.game.Map import Map

            now = time.monotonic() * 1000.0

            if bool(
                node.blackboard.get(
                    "party_wipe_recovery_suppressed",
                    False,
                )
            ):
                _reset_state(node)

                # The suppressing owner (normally an in-flight BT.Resign) is
                # responsible for the return. Log a defeat seen here once, so
                # a party stuck on the defeat screen is attributable.
                suppressed_wiped = bool(
                    Routines.Checks.Party.IsPartyWiped()
                )
                suppressed_defeated = bool(
                    GLOBAL_CACHE.Party.IsPartyDefeated()
                )
                if suppressed_wiped or suppressed_defeated:
                    if not state["suppressed_defeat_logged"]:
                        state["suppressed_defeat_logged"] = True
                        _log(
                            (
                                "Party wipe/defeat seen while recovery is "
                                "suppressed; leaving the return to the "
                                f"suppressing owner. map={Map.GetMapID()} "
                                f"wiped={suppressed_wiped} "
                                f"defeated={suppressed_defeated} "
                                f"step='{_resolve_recovery_step(node)}'"
                            ),
                            PySystem.Console.MessageType.Warning,
                        )
                else:
                    state["suppressed_defeat_logged"] = False

                return BehaviorTree.NodeState.RUNNING

            state["suppressed_defeat_logged"] = False

            revived_at_shrine = (
                _detect_revive_teleport()
            )

            party_wiped = bool(
                Routines.Checks.Party.IsPartyWiped()
            )

            party_defeated = bool(
                GLOBAL_CACHE.Party.IsPartyDefeated()
            )

            # ---------------------------------------------
            # Start recovery
            # ---------------------------------------------

            if not state["active"]:
                if not (
                    party_wiped
                    or party_defeated
                    or revived_at_shrine
                ):
                    node.blackboard[
                        "party_wipe_recovery_active"
                    ] = False
                    return BehaviorTree.NodeState.RUNNING

                recovery_mode = (
                    "defeated"
                    if party_defeated
                    else "shrine"
                )

                _begin_recovery(
                    node,
                    recovery_mode,
                )

                # The service may first notice the wipe on the same
                # tick as the shrine teleport.
                if (
                    recovery_mode == "shrine"
                    and revived_at_shrine
                    and _can_resume_in_explorable()
                ):
                    restarted = _request_step_restart(
                        node,
                        shrine=True,
                    )

                    if restarted:
                        _log(
                            (
                                "Shrine revival detected. "
                                f"Restarting step "
                                f"'{state['step_name']}' "
                                "in the current instance."
                            ),
                            PySystem.Console.MessageType.Success,
                        )

                    _reset_state(node)

                    return (
                        BehaviorTree.NodeState.SUCCESS
                        if restarted
                        else BehaviorTree.NodeState.FAILURE
                    )

                return BehaviorTree.NodeState.RUNNING

            # ---------------------------------------------
            # Recovery already active
            # ---------------------------------------------

            # A recoverable wipe may later become a true defeat.
            if party_defeated:
                if state["mode"] != "defeated":
                    state["mode"] = "defeated"

                    _log(
                        (
                            "The recoverable wipe became a party "
                            "defeat. Switching to outpost recovery."
                        ),
                        PySystem.Console.MessageType.Warning,
                    )

            node.blackboard[
                "party_wipe_recovery_active"
            ] = True

            node.blackboard[
                "party_wipe_recovery_mode"
            ] = state["mode"]

            node.blackboard[
                "party_wipe_recovery_step_name"
            ] = state["step_name"]

            # ---------------------------------------------
            # Shrine recovery: stay in the same instance
            # ---------------------------------------------

            if state["mode"] == "shrine":
                # If the game returned to an outpost anyway, fall back
                # to the outpost recovery behavior.
                if _can_resume_from_outpost():
                    state["mode"] = "defeated"

                    node.blackboard[
                        "party_wipe_recovery_mode"
                    ] = "defeated"

                    _log(
                        (
                            "The party returned to an outpost "
                            "during shrine recovery. Switching "
                            "to outpost recovery."
                        ),
                        PySystem.Console.MessageType.Warning,
                    )

                else:
                    shrine_recovery_complete = bool(
                        revived_at_shrine
                        or (
                            not party_wiped
                            and _can_resume_in_explorable()
                        )
                    )

                    if shrine_recovery_complete:
                        restarted = _request_step_restart(
                            node,
                            shrine=True,
                        )

                        if restarted:
                            _log(
                                (
                                    "Shrine revival detected. "
                                    f"Restarting step "
                                    f"'{state['step_name']}' "
                                    "in the current instance."
                                ),
                                PySystem.Console.MessageType.Success,
                            )

                        _reset_state(node)

                        return (
                            BehaviorTree.NodeState.SUCCESS
                            if restarted
                            else BehaviorTree.NodeState.FAILURE
                        )

                    # Never call ReturnToOutpost for a recoverable wipe.
                    return BehaviorTree.NodeState.RUNNING

            # ---------------------------------------------
            # Defeated recovery: resume from the outpost
            # ---------------------------------------------

            if _can_resume_from_outpost():
                restarted = _request_step_restart(
                    node
                )

                if restarted:
                    _log(
                        (
                            "Outpost loaded after party defeat. "
                            f"Restarting step "
                            f"'{state['step_name']}'."
                        ),
                        PySystem.Console.MessageType.Success,
                    )

                _reset_state(node)

                return (
                    BehaviorTree.NodeState.SUCCESS
                    if restarted
                    else BehaviorTree.NodeState.FAILURE
                )

            if (
                now
                - float(
                    state["last_return_ms"]
                )
                >= max(
                    100.0,
                    float(return_interval_ms),
                )
            ):
                GLOBAL_CACHE.Party.ReturnToOutpost()
                state["last_return_ms"] = now

                _log(
                    "Requesting return to outpost after party defeat."
                )

            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name="PartyWipeRecoveryService",
                action_fn=_tick_party_wipe_service,
                aftercast_ms=0,
            )
        )

    @staticmethod
    def FightLeashServiceTree(
        leash: Callable[[], tuple[tuple[float, float], float] | None],
        slack: float = 150.0,
        check_interval_ms: float = 1000.0,
        log: bool = True,
    ) -> BehaviorTree:
        """Keep fights on a leash: ``leash()`` gives (spot, radius), or None for no leash.

        Beyond the radius, HeroAI's combat is switched off and the player walks back to the spot,
        with the planner frozen (``fight_leash_active``) so no route movement pulls the other way.
        Combat comes back once within radius - slack, so it doesn't flap at the edge. Only combat
        this service switched off is switched back on. ``leash`` is asked at most every
        check_interval_ms, so it can follow a moving spot such as an escort.
        """
        from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
        from py4gw.engine.game.Map import Map
        from py4gw.engine.game.Player import Player

        class _LeashState:
            leash: tuple[tuple[float, float], float] | None = None
            next_check_ms: float = 0.0
            combat_off: bool = False
            move_tree: BehaviorTree | None = None
            move_spot: tuple[float, float] | None = None

        state = _LeashState()

        def _log(message: str) -> None:
            if log:
                PySystem.Console.Log("FightLeash", message, PySystem.Console.MessageType.Info)

        def _stop_moving() -> None:
            if state.move_tree is not None:
                state.move_tree.reset()
            state.move_tree = None
            state.move_spot = None

        def _release(node: BehaviorTree.Node) -> None:
            if state.combat_off:
                node.blackboard["combat_enabled_request"] = True
                state.combat_off = False
            _stop_moving()
            node.blackboard["fight_leash_active"] = False

        def _tick_fight_leash(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if not Map.IsExplorable() or Routines.Checks.Player.IsDead():
                _release(node)
                return BehaviorTree.NodeState.RUNNING

            now_ms = time.monotonic() * 1000.0
            if now_ms >= state.next_check_ms:
                state.leash = leash()
                state.next_check_ms = now_ms + float(check_interval_ms)
            current = state.leash
            if current is None:
                _release(node)
                return BehaviorTree.NodeState.RUNNING

            (spot_x, spot_y), radius = current
            player_x, player_y = Player.GetXY()
            distance = math.hypot(player_x - spot_x, player_y - spot_y)
            beyond = distance > radius or (state.combat_off and distance > radius - slack)
            if not beyond:
                if state.combat_off:
                    _log("Back within the leash -- fighting again.")
                _release(node)
                return BehaviorTree.NodeState.RUNNING

            if not state.combat_off and bool(node.blackboard.get("combat_enabled", True)):
                _log(f"{round(distance)} from the leash spot (limit {round(radius)}) -- breaking off the fight and going back.")
                node.blackboard["combat_enabled_request"] = False
                state.combat_off = True
            node.blackboard["fight_leash_active"] = True

            move_spot = state.move_spot
            if move_spot is not None and math.hypot(move_spot[0] - spot_x, move_spot[1] - spot_y) > 100.0:
                _stop_moving()  # the spot moved on (an escort): head for where it is now
            move_tree = state.move_tree
            if move_tree is None:
                move_tree = BTMovement.Move(
                    float(spot_x),
                    float(spot_y),
                    tolerance=max(50.0, float(radius) - float(slack) - 50.0),
                    timeout_ms=30000,
                    pause_on_combat=False,
                    log=False,
                    ignore_destination_obstacles=True,
                )
                state.move_tree = move_tree
                state.move_spot = (float(spot_x), float(spot_y))
            move_tree.blackboard = node.blackboard
            result = BehaviorTree.Node._normalize_state(move_tree.tick())
            if result in (BehaviorTree.NodeState.SUCCESS, BehaviorTree.NodeState.FAILURE):
                _stop_moving()
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name="FightLeashService",
                action_fn=_tick_fight_leash,
                aftercast_ms=0,
            )
        )
