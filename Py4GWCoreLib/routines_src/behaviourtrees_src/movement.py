"""
BT routines file notes
======================

This file is both:
- part of the public BT grouped routine surface
- a discovery source for higher-level tooling

Authoring and discovery conventions
-----------------------------------
- Keep existing class names as the system-level grouping surface.
- Use `PascalCase` for public/front-facing routine methods.
- Use `snake_case` for helper/internal methods.
- Use `_snake_case` for explicitly private helpers.
- Keep helper/internal methods out of the public discovery surface.

Routine docstring template
--------------------------
Each user-facing routine method should use:
- a free human-readable description first
- a structured `Meta:` block after it

Template:

    \"\"\"
    One or more human-readable paragraphs explaining what the routine builds.

    Meta:
      Expose: true
      Audience: beginner
      Display: Move And Target
      Purpose: Build a tree that combines movement and a targeting step.
      UserDescription: Use this when you want to move first and then target something.
      Notes: Keep metadata single-line. Structural truth should stay in code.
    \"\"\"

Docstring parsing rules
-----------------------
- Only the `Meta:` section is intended for machine parsing.
- Keep metadata lines single-line and in `Key: Value` form.
- Unknown keys should be safe for tooling to ignore.
- Prefer adding presentation/help metadata in docstrings instead of duplicating
  structural metadata that already exists in code.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
import math
import random
import time
import PySystem
from typing import Any, TYPE_CHECKING, Callable, TypedDict, cast

from ...Agent import Agent

from ...Map import Map
from ...enums_src.GameData_enums import Allegiance
from ...enums_src.GameData_enums import Range
from ...native_src.internals.types import Point2D
from ...native_src.internals.types import PointPath
from ...native_src.internals.types import PointOrPath
from ...native_src.internals.types import Vec2f
from ...py4gwcorelib_src.BehaviorTree import BehaviorTree
from .composite import BTComposite
from .composite import BTCompositeHelpers
from ...Player import Player
from ...GlobalCache import GLOBAL_CACHE
from ...enums import SharedCommandType
from ...py4gwcorelib_src.Console import ConsoleLog, Console
from ..Checks import Checks
from ...UIManager import UIManager
from ...enums_src.UI_enums import ControlAction
from .local_avoidance import CircularObstacle
from .local_avoidance import choose_avoidance_target
from .local_avoidance import find_first_blocker



def _log(source: str, message: str, *, log: bool = False, message_type=Console.MessageType.Info) -> None:
    ConsoleLog(source, message, message_type, log=log)


def _fail_log(source: str, message: str, message_type=Console.MessageType.Warning) -> None:
    ConsoleLog(source, message, message_type, log=True)


DEFAULT_MOVE_TOLERANCE = 150.0
# Path points are at most 500 apart: farther than this after a pause, the player has left the path.
REPATH_DISTANCE = 1000.0
# A followed target gets a new move order once it is this far from the last one.
DESTINATION_SHIFT = 50.0

# Clock jitter allowed when matching a saved path record to the current map visit.
_RESUME_VISIT_TOLERANCE_MS = 2000

class BTMovement:
    """
    Public BT helper group for movement-first composite routines.

    Meta:
      Expose: true
      Audience: advanced
      Display: Movement
      Purpose: Group public BT routines that combine movement with targeting, interaction, and dialog flows.
      UserDescription: Built-in BT helper group for movement-driven BT routines.
      Notes: Public `PascalCase` methods in this class are discovery candidates when marked exposed.
    """
    @staticmethod
    def _as_path(pos: PointOrPath) -> list[Vec2f]:
        return PointPath.as_path(pos)

    @staticmethod
    def _build_path_tree(
        name: str,
        pos: PointOrPath,
        leaf_builder: Callable[[Vec2f], BehaviorTree],
    ) -> BehaviorTree:
        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(
                BehaviorTree.SucceederNode(
                    name=f"{name}EmptyPath",
                )
            )
        if len(points) == 1:
            return leaf_builder(points[0])
        return BTComposite.Sequence(
            *(leaf_builder(point) for point in points),
            name=name,
        )
        
    class _TimeoutState(TypedDict):
        started_ms: int | None
        waypoint_index: int | None
        paused_since_ms: int | None
        paused_total_ms: int
        last_progress_ms: int | None
        best_distance: float | None
        last_avoidance_target: Point2D | None
        best_avoidance_distance: float | None
        planner_pause_epoch: int

    class _MoveState(TypedDict):
        path_gen: Any | None
        path_points: list[Point2D] | None
        path_index: int
        last_distance: float | None
        last_progress_ms: int | None
        move_issued: bool
        completed: bool
        result_state: str
        result_reason: str
        initial_map_id: int | None
        last_move_point: Point2D | None
        pause_logged: bool
        was_paused: bool
        resume_recovery_active: bool
        resume_recovery_reason: str
        resume_recovery_restart_pending: bool
        current_pause_reason: str
        last_logged_waypoint_index: int
        failure_details: dict[str, Any]
        stall_retry_count: int
        strafe_side: str
        strafe_phase: int
        strafe_active: bool
        strafe_started_ms: int | None
        strafe_duration_ms: int
        last_move_command_ms: int | None
        last_flagged_waypoint: Point2D | None
        avoidance_active: bool
        avoidance_target: Point2D | None
        avoidance_blocker_id: int
        avoidance_side: int
        avoidance_last_eval_ms: int | None
        avoidance_last_command_ms: int | None
        avoidance_navmesh_gen: Any | None
        avoidance_navmesh_checked: bool
        avoidance_geometry_error_logged: bool
        avoidance_no_detour_blocker_id: int
        avoidance_no_detour_last_log_ms: int | None
        avoidance_logged_ignored_target_ids: set[int]
        avoidance_holding: bool
        avoidance_hold_id: int
        avoidance_hold_last_eval_ms: int | None
        avoidance_extra_error_logged: bool
        combat_release_pending: bool
        combat_release_started_ms: int | None
        deadline_started_ms: int | None
        
    #region Move
    @staticmethod
    def Move(
        x: float,
        y: float,
        tolerance: float = 50.0,
        timeout_ms: int = 15000,
        stall_threshold_ms: int = 500,
        pause_on_combat: bool = True,
        pause_flag_key: str = "PAUSE_MOVEMENT",
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
        path_points_override: list[tuple[float, float]] | None = None,
        avoid_obstacles: bool = True,
        avoid_gadgets: bool = True,
        ignore_destination_obstacles: bool = False,
        avoidance_lookahead: float = 500.0,
        avoidance_steering_distance: float = 400.0,
        avoidance_clearance: float = 80.0,
        avoidance_update_ms: int = 200,
        destination_obstacle_position: Point2D | None = None,
        destination_obstacle_ignore_distance: float = 1500.0,
        ignore_destination_npcs: bool = True,
        ignore_destination_gadgets: bool = True,
        combat_release_delay_ms: int = 0,
        pause_on_nearby_enemy_range: float = 0.0,
        allow_strafe_recovery: bool = True,
        allow_waypoint_jitter: bool = True,
        log_avoidance: bool = True,
        *,
        progress_timeout: bool = False,
        progress_hard_timeout_ms: int | None = None,
        pause_on_combat_stance: bool = False,
        deadline_ms: int = 0,
        waypoint_jitter: float = 10.0,
        stop_when: Callable[[BehaviorTree.Node], bool] | None = None,
        destination: Callable[[], Point2D | None] | None = None,
        extra_obstacles: Callable[[], Sequence[CircularObstacle]] | None = None,
    ) -> BehaviorTree:
        """
        Build a tree that moves the player to target coordinates using autopathing, proactive local avoidance, and runtime recovery logic.

        extra_obstacles returns circles the caller wants avoided on top of the
        agents and gadgets Move finds itself; it is asked on every avoidance
        update and is honoured even with avoid_obstacles=False. A circle with
        hazard=True is never walked through: Move goes around it on a ring, or
        waits (as a pause) while no way around exists or the circle has
        detour=False.

        Set log_avoidance=False to suppress routine local-avoidance messages
        while retaining other movement logs and failure diagnostics.
        By default the legacy waypoint timeout remains unchanged. Set
        progress_timeout=True to track meaningful progress toward the waypoint
        or a temporary detour. The inactivity budget is timeout_ms (with the
        existing resume-recovery extension); the active-time hard limit defaults
        to max(120000, 8 * effective_timeout_ms). A positive explicit hard limit
        overrides that value. Movement pauses observed by the watcher do not
        count toward either budget. pause_on_combat_stance optionally extends
        the existing combat gate to attacking and combat stance.

        A positive deadline_ms fails the whole move that long after it started.
        Unlike timeout_ms it also applies with pause_on_combat=False, and time
        spent paused or dead counts. waypoint_jitter is how far a repeated order
        may land from the waypoint. stop_when ends the move with success as soon
        as it returns True; it is checked on every tick, pauses included.
        destination follows a moving target and needs path_points_override,
        whose points it replaces; None keeps the last one.

        Meta:
            Expose: true
            Audience: advanced
            Display: Move
            Purpose: Move the player to target coordinates with waypoint tracking, local obstacle avoidance, pause handling, and timeout protection.
            UserDescription: Use this when you want a robust movement routine that can steer around nearby agents and collidable gadget candidates, pause, recover, and report progress through the blackboard.
            Notes: Writes movement and avoidance state to the blackboard and uses a parallel runtime with move, timeout, and map-transition watchers. Interaction composites may independently ignore NPCs or gadgets near the final destination during a bounded approach while retaining avoidance for all other obstacles.
        """
        if destination is not None and path_points_override is None:
            raise ValueError("Move follows a moving destination in a straight line: supply path_points_override.")

        resolved_destination_obstacle_position: Point2D = (
            (
                float(destination_obstacle_position[0]),
                float(destination_obstacle_position[1]),
            )
            if destination_obstacle_position is not None
            else (float(x), float(y))
        )
        avoidance_enabled = bool(avoid_obstacles) or extra_obstacles is not None
        state: BTMovement._MoveState = {
            "path_gen": None,
            "path_points": None,
            "path_index": 0,
            "last_distance": None,
            "last_progress_ms": None,
            "move_issued": False,
            "completed": False,
            "result_state": "",
            "result_reason": "",
            "initial_map_id": None,
            "last_move_point": None,
            "pause_logged": False,
            "was_paused": False,
            "resume_recovery_active": False,
            "resume_recovery_reason": "",
            "resume_recovery_restart_pending": False,
            "current_pause_reason": "",
            "last_logged_waypoint_index": -1,
            "failure_details": {},
            "stall_retry_count": 0,
            "strafe_side": "",
            "strafe_phase": 0,
            "strafe_active": False,
            "strafe_started_ms": None,
            "strafe_duration_ms": 500,
            "last_move_command_ms": None,
            "last_flagged_waypoint": None,
            "avoidance_active": False,
            "avoidance_target": None,
            "avoidance_blocker_id": 0,
            "avoidance_side": 0,
            "avoidance_last_eval_ms": None,
            "avoidance_last_command_ms": None,
            "avoidance_navmesh_gen": None,
            "avoidance_navmesh_checked": False,
            "avoidance_geometry_error_logged": False,
            "avoidance_no_detour_blocker_id": 0,
            "avoidance_no_detour_last_log_ms": None,
            "avoidance_logged_ignored_target_ids": set(),
            "avoidance_holding": False,
            "avoidance_hold_id": 0,
            "avoidance_hold_last_eval_ms": None,
            "avoidance_extra_error_logged": False,
            "combat_release_pending": bool(pause_on_combat and int(combat_release_delay_ms) > 0),
            "combat_release_started_ms": None,
            "deadline_started_ms": None,
        }

        def _reset_runtime() -> None:
            """
            Reset transient runtime movement state.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Reset Runtime Helper
                Purpose: Clear path-following and pause-related runtime state for the movement routine.
                UserDescription: Internal support routine.
                Notes: Leaves final result state alone so completion reporting can happen separately.
            """
            state["path_gen"] = None
            state["path_points"] = None
            state["path_index"] = 0
            state["last_distance"] = None
            state["last_progress_ms"] = None
            state["move_issued"] = False
            state["initial_map_id"] = None
            state["last_move_point"] = None
            state["pause_logged"] = False
            state["was_paused"] = False
            state["resume_recovery_active"] = False
            state["resume_recovery_reason"] = ""
            state["resume_recovery_restart_pending"] = False
            state["current_pause_reason"] = ""
            state["last_logged_waypoint_index"] = -1
            state["failure_details"] = {}
            state["stall_retry_count"] = 0
            state["strafe_side"] = ""
            state["strafe_phase"] = 0
            state["strafe_active"] = False
            state["strafe_started_ms"] = None
            state["strafe_duration_ms"] = 500
            state["last_move_command_ms"] = None
            state["last_flagged_waypoint"] = None
            state["avoidance_active"] = False
            state["avoidance_target"] = None
            state["avoidance_blocker_id"] = 0
            state["avoidance_side"] = 0
            state["avoidance_last_eval_ms"] = None
            state["avoidance_last_command_ms"] = None
            state["avoidance_navmesh_gen"] = None
            state["avoidance_navmesh_checked"] = False
            state["avoidance_geometry_error_logged"] = False
            state["avoidance_no_detour_blocker_id"] = 0
            state["avoidance_no_detour_last_log_ms"] = None
            state["avoidance_logged_ignored_target_ids"] = set()
            state["avoidance_holding"] = False
            state["avoidance_hold_id"] = 0
            state["avoidance_hold_last_eval_ms"] = None
            state["avoidance_extra_error_logged"] = False
            state["combat_release_pending"] = bool(pause_on_combat and int(combat_release_delay_ms) > 0)
            state["combat_release_started_ms"] = None
            state["deadline_started_ms"] = None

        def _reset_result() -> None:
            """
            Reset completion and failure-result tracking for movement.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Reset Result Helper
                Purpose: Clear the final result bookkeeping before a new movement attempt begins.
                UserDescription: Internal support routine.
                Notes: Preserves path runtime state until the broader runtime reset runs.
            """
            state["completed"] = False
            state["result_state"] = ""
            state["result_reason"] = ""
            state["failure_details"] = {}

        def _set_blackboard(node: BehaviorTree.Node, move_state: str, reason: str = "") -> None:
            """
            Publish movement state and path details to the blackboard.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Set Blackboard Helper
                Purpose: Write the current movement status, path information, and recovery flags to the blackboard.
                UserDescription: Internal support routine.
                Notes: Updates move-state keys consumed by diagnostics, UI, and downstream BT logic.
            """
            path_points: list[Point2D] = [
                (float(path_x), float(path_y))
                for path_x, path_y in (state["path_points"] or [])
            ]
            current_waypoint: Point2D | None = None
            current_waypoint_index: int = -1
            if state["path_points"] is not None and 0 <= state["path_index"] < len(state["path_points"]):
                waypoint_x, waypoint_y = state["path_points"][state["path_index"]]
                current_waypoint = (float(waypoint_x), float(waypoint_y))
                current_waypoint_index = int(state["path_index"])

            node.blackboard["move_state"] = move_state
            node.blackboard["move_reason"] = reason
            node.blackboard["move_target"] = (x, y)
            total_points: int = len(path_points)
            node.blackboard["move_path_index"] = int(state["path_index"])
            node.blackboard["move_path_count"] = int(total_points)
            node.blackboard["move_path_points"] = path_points
            node.blackboard["move_current_waypoint"] = current_waypoint
            node.blackboard["move_current_waypoint_index"] = current_waypoint_index
            node.blackboard["move_last_move_point"] = state["last_move_point"]
            node.blackboard["move_resume_recovery_active"] = bool(state["resume_recovery_active"])
            node.blackboard["move_resume_recovery_reason"] = state["resume_recovery_reason"]
            node.blackboard["move_resume_recovery_restart_pending"] = bool(state["resume_recovery_restart_pending"])
            node.blackboard["move_current_pause_reason"] = state["current_pause_reason"]
            node.blackboard["move_stall_retry_count"] = int(state["stall_retry_count"])
            node.blackboard["move_strafe_side"] = state["strafe_side"]
            node.blackboard["move_strafe_phase"] = int(state["strafe_phase"])
            node.blackboard["move_strafe_active"] = bool(state["strafe_active"])
            node.blackboard["move_avoidance_enabled"] = bool(avoid_obstacles)
            node.blackboard["move_avoidance_gadgets_enabled"] = bool(avoid_gadgets)
            node.blackboard["move_avoidance_ignore_destination_obstacles"] = bool(ignore_destination_obstacles)
            node.blackboard["move_avoidance_ignore_destination_npcs"] = bool(ignore_destination_npcs)
            node.blackboard["move_avoidance_ignore_destination_gadgets"] = bool(ignore_destination_gadgets)
            node.blackboard["move_avoidance_destination_obstacle_position"] = resolved_destination_obstacle_position
            node.blackboard["move_avoidance_destination_obstacle_ignore_distance"] = float(destination_obstacle_ignore_distance)
            node.blackboard["move_avoidance_active"] = bool(state["avoidance_active"])
            node.blackboard["move_avoidance_target"] = state["avoidance_target"]
            node.blackboard["move_avoidance_blocker_id"] = int(state["avoidance_blocker_id"])
            node.blackboard["move_avoidance_side"] = int(state["avoidance_side"])

        def _debug_enabled(node: BehaviorTree.Node) -> bool:
            """
            Determine whether verbose movement debug logging should be active.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Debug Enabled Helper
                Purpose: Use the routine log flag to control movement debug logging.
                UserDescription: Internal support routine.
                Notes: BT.Move should only emit verbose movement logs when the caller explicitly enables logging.
            """
            return log

        def _finalize_move(node: BehaviorTree.Node, move_state: str, reason: str = "") -> None:
            """
            Finalize movement with a terminal status and publish the result.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Finalize Move Helper
                Purpose: Mark movement complete, emit final diagnostics, publish blackboard state, and reset runtime state.
                UserDescription: Internal support routine.
                Notes: Includes detailed failure diagnostics when the movement result is `failed`.
            """
            state["completed"] = True
            state["result_state"] = move_state
            state["result_reason"] = reason
            _stop_strafe()
            if move_state == "failed":
                current_pos: Point2D = Player.GetXY()
                waypoint: Point2D | None = None
                distance_to_waypoint: float | None = None
                remaining_waypoints: int = 0
                if state["path_points"] is not None and 0 <= state["path_index"] < len(state["path_points"]):
                    waypoint = state["path_points"][state["path_index"]]
                    from ...Py4GWcorelib import Utils
                    distance_to_waypoint = Utils.Distance(current_pos, waypoint)
                    remaining_waypoints = len(state["path_points"]) - state["path_index"]
                failure_details: dict[str, Any] = state.get("failure_details", {})
                _fail_log(
                    "Move",
                    (
                        f"Movement failed: reason={reason or 'unknown'}, target=({x}, {y}), "
                        f"path_index={state['path_index']}, current_pos={current_pos}, "
                        f"waypoint={waypoint}, distance_to_waypoint={distance_to_waypoint}, "
                        f"remaining_waypoints={remaining_waypoints}, move_issued={state['move_issued']}, "
                        f"resume_recovery_active={state['resume_recovery_active']}, "
                        f"resume_recovery_reason={state['resume_recovery_reason']}, "
                        f"current_pause_reason={state['current_pause_reason']}, "
                        f"failure_details={failure_details}."
                    ),
                )
            elif _debug_enabled(node):
                _log(
                    "Move",
                    f"Finalizing move with state={move_state}, reason={reason or 'none'}, path_index={state['path_index']}.",
                    message_type=Console.MessageType.Info if move_state == "finished" else Console.MessageType.Warning,
                    log=True,
                )
            _set_blackboard(node, move_state, reason)
            _reset_runtime()

        def _get_pause_reason(node: BehaviorTree.Node) -> str:
            """
            Determine whether movement should pause and why.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Get Pause Reason Helper
                Purpose: Evaluate movement pause conditions such as loot handling, death, combat, external pause flags, and casting.
                UserDescription: Internal support routine.
                Notes: Returns an empty string when movement should continue normally.
            """
            account_email: str = Player.GetAccountEmail()
            index: int
            message: Any
            index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(account_email)
            if (
                index != -1
                and message
                and message.Command == SharedCommandType.PickUpLoot
                and bool(getattr(message, "Running", False))
            ):
                return "loot_message_active"
            if Checks.Player.IsDead():
                return "player_dead"

            # Some HeroAI combat states can briefly drop while an already-engaged
            # enemy is still alive near the player (for example after being pulled
            # outside the Vanquish waypoint radius).  Sensitive moves may opt into
            # a player-centered enemy gate so no route movement command competes
            # with that ongoing fight.
            nearby_enemy_range = max(0.0, float(pause_on_nearby_enemy_range))
            if nearby_enemy_range > 0.0:
                try:
                    from ..Agents import Agents as RoutinesAgents
                    nearby_enemy_id = int(RoutinesAgents.GetNearestEnemy(nearby_enemy_range) or 0)
                except Exception:
                    nearby_enemy_id = 0
                if nearby_enemy_id > 0 and Agent.IsAlive(nearby_enemy_id):
                    node.blackboard["move_pause_nearby_enemy_id"] = nearby_enemy_id
                    return "nearby_enemy"
                node.blackboard.pop("move_pause_nearby_enemy_id", None)

            if pause_on_combat and bool(node.blackboard.get("COMBAT_ACTIVE", False)):
                return "combat"
            if pause_on_combat and pause_on_combat_stance:
                player_id = int(Player.GetAgentID() or 0)
                if player_id > 0 and (
                    Agent.IsAttacking(player_id) or Agent.IsInCombatStance(player_id)
                ):
                    return "combat"
            if bool(node.blackboard.get(pause_flag_key, False)):
                return "external_pause"
            if _avoidance_hold_active(node):
                return "avoidance_hold"
            if Checks.Player.IsCasting():
                return "casting"
            return ""

        def _issue_move(
            target_x: float,
            target_y: float,
            *,
            flag_target: Point2D | None = None,
            allow_jitter: bool = True,
        ) -> None:
            """
            Send a move command toward the current waypoint.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Issue Move Helper
                Purpose: Dispatch the low-level move command and apply small jitter when repeated move points are too similar.
                UserDescription: Internal support routine.
                Notes: Records the last issued move point so repeated nudges can avoid exact duplicates.
            """
            from ...Party import Party
            from .party import _apply_multibox_all_flag
            move_x: float = target_x
            move_y: float = target_y
            last_move_point: Point2D | None = state["last_move_point"]
            if allow_jitter and allow_waypoint_jitter and last_move_point is not None:
                last_x, last_y = last_move_point
                if abs(move_x - last_x) <= waypoint_jitter and abs(move_y - last_y) <= waypoint_jitter:
                    move_x += random.uniform(-waypoint_jitter, waypoint_jitter)
                    move_y += random.uniform(-waypoint_jitter, waypoint_jitter)
            Player.Move(move_x, move_y)
            if flag_heroes_to_waypoint and Map.IsExplorable() and Party.IsPartyLeader():
                flag_x, flag_y = flag_target or (target_x, target_y)
                flag_waypoint = (float(flag_x), float(flag_y))
                last_flagged_waypoint = state["last_flagged_waypoint"]
                if last_flagged_waypoint is None or math.dist(last_flagged_waypoint, flag_waypoint) > 10.0:
                    if int(Party.GetHeroCount() or 0) > 0:
                        Party.Heroes.FlagAllHeroes(flag_waypoint[0], flag_waypoint[1])
                    _apply_multibox_all_flag(flag_waypoint[0], flag_waypoint[1])
                    state["last_flagged_waypoint"] = flag_waypoint
            state["last_move_point"] = (move_x, move_y)
            from ...Py4GWcorelib import Utils
            state["last_move_command_ms"] = Utils.GetBaseTimestamp()
            if log:
                if move_x != target_x or move_y != target_y:
                    _log(
                        "Move",
                        f"Moving to waypoint ({target_x}, {target_y}) with jittered point ({move_x}, {move_y}).",
                        message_type=Console.MessageType.Info,
                        log=log,
                    )
                else:
                    _log("Move", f"Moving to waypoint ({target_x}, {target_y}).", message_type=Console.MessageType.Info, log=log)

        def _get_combat_move_issue_cooldown_ms() -> int:
            player_living = Agent.GetLivingAgentByID(Player.GetAgentID())
            if player_living is None:
                return 1750

            attack_speed = float(getattr(player_living, "weapon_attack_speed", 0.0) or 0.0)
            attack_speed_modifier = float(getattr(player_living, "attack_speed_modifier", 1.0) or 1.0)
            if attack_speed <= 0.0:
                attack_speed = 1.75
            if attack_speed_modifier <= 0.0:
                attack_speed_modifier = 1.0
            return max(250, int((attack_speed / attack_speed_modifier) * 1000))

        def _try_nudge_combat_target(node: BehaviorTree.Node) -> None:
            from ..Agents import Agents as RoutinesAgents

            combat_distance = float(Range.Earshot.value)
            cached_data = node.blackboard.get("headless_heroai_cached_data")
            if cached_data is not None and hasattr(cached_data, "GetActiveScanRange"):
                try:
                    combat_distance = float(cached_data.GetActiveScanRange())
                except Exception:
                    combat_distance = float(Range.Earshot.value)

            target_id = int(RoutinesAgents.GetNearestEnemy(combat_distance) or 0)
            if target_id <= 0:
                return

            Player.ChangeTarget(target_id)
            Player.Interact(target_id, False)
            node.blackboard["move_pause_target_id"] = target_id

        def _try_issue_move(
            node: BehaviorTree.Node,
            target_x: float,
            target_y: float,
            now: int,
            *,
            flag_target: Point2D | None = None,
            allow_jitter: bool = True,
        ) -> bool:
            if bool(node.blackboard.get("COMBAT_ACTIVE", False)) and not pause_on_combat:
                last_move_command_ms = state["last_move_command_ms"]
                if last_move_command_ms is not None:
                    cooldown_ms = _get_combat_move_issue_cooldown_ms()
                    elapsed_ms = now - last_move_command_ms
                    if elapsed_ms < cooldown_ms:
                        _set_blackboard(node, "running", "waiting_attack_window")
                        return False

            _issue_move(target_x, target_y, flag_target=flag_target, allow_jitter=allow_jitter)
            return True

        def _clear_avoidance(*, preserve_side: bool = False) -> None:
            state["avoidance_active"] = False
            state["avoidance_target"] = None
            state["avoidance_blocker_id"] = 0
            state["avoidance_last_command_ms"] = None
            if not preserve_side:
                state["avoidance_side"] = 0
                state["avoidance_last_eval_ms"] = None

        def _tick_avoidance_navmesh(node: BehaviorTree.Node) -> bool:
            """Lazily prepare static geometry used to validate local detours."""
            if not avoidance_enabled or state["avoidance_navmesh_checked"]:
                return False

            from ...Pathing import AutoPathing

            auto_pathing = AutoPathing()
            if auto_pathing.get_navmesh() is not None:
                state["avoidance_navmesh_checked"] = True
                return False

            if state["avoidance_navmesh_gen"] is None:
                state["avoidance_navmesh_gen"] = auto_pathing.load_pathing_maps()

            try:
                next(state["avoidance_navmesh_gen"])
                _set_blackboard(node, "running", "loading_avoidance_navmesh")
                return True
            except StopIteration:
                state["avoidance_navmesh_gen"] = None
                state["avoidance_navmesh_checked"] = True
                return False

        def _agent_collision_radius(agent_id: int, fallback: float = 48.0) -> float:
            width, _ = Agent.GetModelScale1(agent_id)
            width = abs(float(width or 0.0))
            if not math.isfinite(width) or width <= 1.0 or width >= 500.0:
                return float(fallback)
            return max(32.0, min(160.0, width * 0.5))

        def _collect_avoidance_obstacles(
            node: BehaviorTree.Node,
            current_pos: Point2D,
        ) -> list[CircularObstacle]:
            """Collect the agent obstacles (when enabled) and the caller's extra circles."""
            obstacles = _collect_agent_obstacles(node, current_pos) if avoid_obstacles else []
            if extra_obstacles is not None:
                try:
                    obstacles.extend(extra_obstacles())
                except Exception as exc:
                    if not state["avoidance_extra_error_logged"]:
                        _fail_log("Move", f"extra_obstacles failed: {exc}")
                        state["avoidance_extra_error_logged"] = True
            return obstacles

        def _blocker_kind(blocker: CircularObstacle) -> str:
            if blocker.hazard:
                return "hazard"
            return "gadget" if Agent.IsGadget(int(blocker.agent_id)) else "living agent"

        def _stop_in_place() -> None:
            stop_x, stop_y = Player.GetXY()
            Player.Move(float(stop_x), float(stop_y))

        def _is_held_by(blocker: CircularObstacle | None, current_pos: Point2D, waypoint: Point2D, obstacles: list[CircularObstacle]) -> bool:
            """A hazard in the way that cannot (or must not) be gone around holds the move."""
            if blocker is None or not blocker.hazard:
                return False
            return choose_avoidance_target(
                current_pos,
                waypoint,
                obstacles,
                lookahead=max(100.0, float(avoidance_lookahead)),
                steering_distance=max(150.0, float(avoidance_steering_distance)),
                preferred_side=int(state["avoidance_side"]),
                is_walkable=_is_local_segment_walkable,
                ring_margin=max(0.0, float(avoidance_clearance)),
            ) is None

        def _avoidance_hold_active(node: BehaviorTree.Node) -> bool:
            """Keep a hazard hold until the hazard is gone or a way around it opens."""
            if not state["avoidance_holding"]:
                return False
            from ...Py4GWcorelib import Utils

            now = Utils.GetBaseTimestamp()
            last_eval_ms = state["avoidance_hold_last_eval_ms"]
            if last_eval_ms is not None and now - last_eval_ms < max(50, int(avoidance_update_ms)):
                return True
            state["avoidance_hold_last_eval_ms"] = now

            path_points = state["path_points"]
            held = False
            if path_points is not None and 0 <= state["path_index"] < len(path_points):
                current_pos: Point2D = Player.GetXY()
                waypoint_x, waypoint_y = path_points[state["path_index"]]
                waypoint = (float(waypoint_x), float(waypoint_y))
                obstacles = _collect_avoidance_obstacles(node, current_pos)
                blocker = find_first_blocker(
                    current_pos,
                    waypoint,
                    obstacles,
                    lookahead=max(100.0, float(avoidance_lookahead)),
                )
                held = _is_held_by(blocker, current_pos, waypoint, obstacles)
            if held:
                _stop_in_place()
                return True

            if log and log_avoidance:
                _log(
                    "Move",
                    f"Hazard {state['avoidance_hold_id']} no longer blocks the way; resuming.",
                    message_type=Console.MessageType.Info,
                    log=True,
                )
            state["avoidance_holding"] = False
            state["avoidance_hold_id"] = 0
            state["avoidance_hold_last_eval_ms"] = None
            node.blackboard.pop("move_avoidance_holding", None)
            return False

        def _collect_agent_obstacles(
            node: BehaviorTree.Node,
            current_pos: Point2D,
        ) -> list[CircularObstacle]:
            """Collect nearby living and gadget collision candidates on the player's plane."""
            from ...AgentArray import AgentArray
            from ..Party import Party as PartyRoutines

            player_id = int(Player.GetAgentID() or 0)
            player_agent = Agent.GetAgentByID(player_id)
            if player_id <= 0 or player_agent is None:
                return []

            player_zplane = int(player_agent.pos.zplane)
            player_radius = _agent_collision_radius(player_id)
            destination_interaction_ids: set[int] = {
                int(agent_id or 0)
                for agent_id in AgentArray.GetNPCMinipetArray()
            }
            if avoid_gadgets:
                destination_interaction_ids.update(
                    int(agent_id or 0)
                    for agent_id in AgentArray.GetGadgetArray()
                )
            destination_interaction_ids.discard(0)
            intentional_target_distance = max(
                350.0,
                float(tolerance) + 250.0,
            )
            destination_ignore_active = (
                bool(ignore_destination_obstacles)
                and math.dist(current_pos, resolved_destination_obstacle_position)
                <= max(0.0, float(destination_obstacle_ignore_distance))
            )
            node.blackboard["move_avoidance_destination_ignore_active"] = destination_ignore_active
            node.blackboard["move_avoidance_destination_obstacle_position"] = resolved_destination_obstacle_position
            node.blackboard["move_avoidance_ignored_target_id"] = 0
            scan_distance = max(
                250.0,
                float(avoidance_lookahead),
                float(avoidance_steering_distance),
            ) + 200.0
            scan_distance_sq = scan_distance * scan_distance
            safety_gap = max(0.0, float(avoidance_clearance))
            pass_through_allegiances = {
                int(Allegiance.Ally.value),
                int(Allegiance.SpiritPet.value),
                int(Allegiance.Minion.value),
            }

            obstacles: list[CircularObstacle] = []
            for raw_agent_id in AgentArray.GetAgentArray():
                agent_id = int(raw_agent_id or 0)
                if agent_id <= 0 or agent_id == player_id:
                    continue

                agent = Agent.GetAgentByID(agent_id)
                if agent is None:
                    continue
                if int(agent.pos.zplane) != player_zplane:
                    continue

                obstacle_radius: float | None = None
                if agent.is_living_type:
                    living = agent.GetAsAgentLiving()
                    if living is None or bool(living.is_dead) or not bool(living.is_alive):
                        continue

                    living_allegiance = int(living.allegiance or 0)

                    # Party members, allied summons, spirits, pets and minions
                    # are traversable in game. Treating them as solid circular
                    # obstacles can make a narrow corridor appear completely
                    # blocked even though the player can walk through them.
                    if PartyRoutines.IsPartyMember(agent_id):
                        continue
                    if living_allegiance in pass_through_allegiances:
                        continue

                    # Retain the legacy friendly-account fallback in case party
                    # data is temporarily unavailable while an instance loads.
                    if int(living.login_number or 0) != 0 and int(living.allegiance or 0) != 3:
                        continue
                    obstacle_radius = _agent_collision_radius(agent_id)
                elif avoid_gadgets and agent.is_gadget_type:
                    # Gadget semantics do not expose a reliable collidable flag.
                    # Only include objects with a credible runtime model width;
                    # unknown/zero-sized gadgets are ignored instead of receiving
                    # the living-agent fallback radius.
                    gadget_width = abs(float(agent.width1 or 0.0))
                    if (
                        not math.isfinite(gadget_width)
                        or gadget_width <= 1.0
                        or gadget_width >= 800.0
                    ):
                        continue
                    obstacle_radius = max(16.0, min(220.0, gadget_width * 0.5))
                else:
                    continue

                if obstacle_radius is None:
                    continue

                obstacle_pos = (float(agent.pos.x), float(agent.pos.y))
                ignore_this_destination_type = (
                    bool(ignore_destination_npcs)
                    if agent.is_living_type
                    else bool(ignore_destination_gadgets)
                )
                if (
                    destination_ignore_active
                    and ignore_this_destination_type
                    and agent_id in destination_interaction_ids
                    and math.dist(obstacle_pos, resolved_destination_obstacle_position)
                    <= intentional_target_distance
                ):
                    node.blackboard["move_avoidance_ignored_target_id"] = agent_id
                    logged_ignored_target_ids = state["avoidance_logged_ignored_target_ids"]
                    if log and log_avoidance and agent_id not in logged_ignored_target_ids:
                        _log(
                            "Move",
                            (
                                f"Interaction candidate {agent_id} is near the final destination; "
                                f"excluding it during the last {float(destination_obstacle_ignore_distance):.0f} "
                                "units of the destination approach."
                            ),
                            message_type=Console.MessageType.Info,
                            log=True,
                        )
                        logged_ignored_target_ids.add(agent_id)
                    continue
                delta_x = obstacle_pos[0] - current_pos[0]
                delta_y = obstacle_pos[1] - current_pos[1]
                if delta_x * delta_x + delta_y * delta_y > scan_distance_sq:
                    continue

                obstacles.append(
                    CircularObstacle(
                        agent_id=agent_id,
                        position=obstacle_pos,
                        radius=(
                            player_radius
                            + obstacle_radius
                            + safety_gap
                        ),
                    )
                )
            return obstacles

        def _is_local_segment_walkable(start: Point2D, end: Point2D) -> bool:
            """Keep temporary steering points inside known static geometry."""
            from ...Pathing import AutoPathing

            margin = max(20.0, min(100.0, float(avoidance_clearance) * 0.5))
            try:
                navmesh = AutoPathing().get_navmesh()
                if navmesh is None:
                    # Do not issue speculative detours without static geometry.
                    # Normal waypoint movement and recovery remain available.
                    return False
                return bool(
                    navmesh.contains(end[0], end[1], margin=margin)
                    and navmesh.has_line_of_sight(
                        start,
                        end,
                        margin=margin,
                        step_dist=50.0,
                    )
                )
            except Exception as exc:
                if not state["avoidance_geometry_error_logged"]:
                    _fail_log("Move", f"Local avoidance geometry check failed: {exc}")
                    state["avoidance_geometry_error_logged"] = True
                return False

        def _tick_local_avoidance(
            node: BehaviorTree.Node,
            current_pos: Point2D,
            waypoint: Point2D,
            now: int,
        ) -> bool:
            """Proactively steer around a dynamic obstacle before movement is blocked."""
            if not avoidance_enabled:
                return False

            update_interval = max(50, int(avoidance_update_ms))
            last_eval_ms = state["avoidance_last_eval_ms"]
            if last_eval_ms is not None and now - last_eval_ms < update_interval:
                return bool(state["avoidance_active"])
            state["avoidance_last_eval_ms"] = now

            obstacles = _collect_avoidance_obstacles(node, current_pos)
            blocker = find_first_blocker(
                current_pos,
                waypoint,
                obstacles,
                lookahead=max(100.0, float(avoidance_lookahead)),
            )
            if blocker is None:
                state["avoidance_no_detour_blocker_id"] = 0
                state["avoidance_no_detour_last_log_ms"] = None
                node.blackboard.pop("move_avoidance_blocked_without_detour", None)
                if state["avoidance_active"]:
                    previous_blocker_id = int(state["avoidance_blocker_id"])
                    _clear_avoidance(preserve_side=True)
                    node.blackboard.pop("move_avoidance_blocker_kind", None)
                    state["move_issued"] = _try_issue_move(
                        node,
                        waypoint[0],
                        waypoint[1],
                        now,
                        flag_target=waypoint,
                    )
                    if log and log_avoidance:
                        _log(
                            "Move",
                            f"Local path is clear after avoiding obstacle {previous_blocker_id}; resuming waypoint {waypoint}.",
                            message_type=Console.MessageType.Info,
                            log=True,
                        )
                return False

            decision = choose_avoidance_target(
                current_pos,
                waypoint,
                obstacles,
                lookahead=max(100.0, float(avoidance_lookahead)),
                steering_distance=max(150.0, float(avoidance_steering_distance)),
                preferred_side=int(state["avoidance_side"]),
                is_walkable=_is_local_segment_walkable,
                ring_margin=max(0.0, float(avoidance_clearance)),
            )
            # Keep an already-issued, still-safe detour briefly instead of
            # replacing it on every scan as moving obstacles shift. This uses
            # the same BT obstacle collection and navmesh as the new decision.
            previous_target = state["avoidance_target"]
            last_command_ms = state["avoidance_last_command_ms"]
            if (
                state["avoidance_active"]
                and previous_target is not None
                and last_command_ms is not None
                and math.dist(current_pos, previous_target) > 125.0
            ):
                elapsed_ms = now - last_command_ms
                if elapsed_ms < 1200:
                    nearby_decision = (
                        decision is not None
                        and math.dist(previous_target, decision.target) < 200.0
                    )
                    if (elapsed_ms < 550 or nearby_decision) and (
                        _is_local_segment_walkable(current_pos, previous_target)
                        and find_first_blocker(
                            current_pos,
                            previous_target,
                            obstacles,
                            lookahead=math.dist(current_pos, previous_target),
                        ) is None
                    ):
                        return True

            if decision is None and blocker.hazard:
                # Never walk through a hazard: stop and wait as a pause until
                # it is gone or a way around it opens (_avoidance_hold_active).
                _clear_avoidance(preserve_side=True)
                state["move_issued"] = False
                state["avoidance_holding"] = True
                state["avoidance_hold_id"] = int(blocker.agent_id)
                state["avoidance_hold_last_eval_ms"] = now
                node.blackboard["move_avoidance_holding"] = int(blocker.agent_id)
                node.blackboard["move_avoidance_blocker_kind"] = "hazard"
                _stop_strafe()
                _stop_in_place()
                if log and log_avoidance:
                    reason = "it must be waited out" if not blocker.detour else "no walkable way around it"
                    _log(
                        "Move",
                        f"Hazard {int(blocker.agent_id)} blocks the way and {reason}; waiting.",
                        message_type=Console.MessageType.Warning,
                        log=True,
                    )
                return True

            if decision is None:
                if state["avoidance_active"]:
                    # The last command was a detour, not the original waypoint.
                    # Allow normal waypoint movement to take over immediately.
                    state["move_issued"] = False
                _clear_avoidance(preserve_side=True)
                blocker_id = int(blocker.agent_id)
                blocker_kind = _blocker_kind(blocker)
                blocker_details = ""
                if blocker_kind == "living agent":
                    blocker_living = Agent.GetLivingAgentByID(blocker_id)
                    if blocker_living is not None:
                        blocker_allegiance_value = int(blocker_living.allegiance or 0)
                        try:
                            blocker_allegiance_name = Allegiance(blocker_allegiance_value).name
                        except ValueError:
                            blocker_allegiance_name = "Unknown"
                        blocker_details = (
                            f" (allegiance={blocker_allegiance_name}:"
                            f"{blocker_allegiance_value}, "
                            f"login_number={int(blocker_living.login_number or 0)}, "
                            f"owner_id={int(blocker_living.owner or 0)})"
                        )
                node.blackboard["move_avoidance_blocked_without_detour"] = blocker_id
                node.blackboard["move_avoidance_blocker_kind"] = blocker_kind

                previous_blocker_id = int(state["avoidance_no_detour_blocker_id"])
                last_log_ms = state["avoidance_no_detour_last_log_ms"]
                log_due = (
                    previous_blocker_id != blocker_id
                    or last_log_ms is None
                    or now - last_log_ms >= 2_000
                )
                if log and log_avoidance and log_due:
                    _log(
                        "Move",
                        (
                            f"{blocker_kind.capitalize()} {blocker_id}{blocker_details} "
                            "intersects the movement corridor, "
                            "but no walkable local detour is currently available."
                        ),
                        message_type=Console.MessageType.Warning,
                        log=True,
                    )
                    state["avoidance_no_detour_last_log_ms"] = now
                state["avoidance_no_detour_blocker_id"] = blocker_id
                return False

            was_active = bool(state["avoidance_active"])
            previous_blocker_id = int(state["avoidance_blocker_id"])
            previous_target = state["avoidance_target"]
            state["avoidance_active"] = True
            state["avoidance_target"] = decision.target
            state["avoidance_blocker_id"] = int(decision.blocker_id)
            state["avoidance_side"] = int(decision.side)
            blocker_kind = _blocker_kind(blocker)
            state["avoidance_no_detour_blocker_id"] = 0
            state["avoidance_no_detour_last_log_ms"] = None
            node.blackboard["move_avoidance_blocker_kind"] = blocker_kind
            node.blackboard.pop("move_avoidance_blocked_without_detour", None)

            target_changed = (
                previous_target is None
                or math.dist(previous_target, decision.target) >= 40.0
                or previous_blocker_id != int(decision.blocker_id)
            )
            last_command_ms = state["avoidance_last_command_ms"]
            command_due = last_command_ms is None or now - last_command_ms >= update_interval
            if target_changed or command_due:
                _stop_strafe()
                if _try_issue_move(
                    node,
                    decision.target[0],
                    decision.target[1],
                    now,
                    flag_target=waypoint,
                    allow_jitter=False,
                ):
                    state["avoidance_last_command_ms"] = now
                else:
                    # A combat cooldown can defer the command. Do not retain
                    # a timestamp belonging to a different, previously issued target.
                    state["avoidance_last_command_ms"] = None

            if log and log_avoidance and (not was_active or previous_blocker_id != int(decision.blocker_id)):
                side_name = "left" if decision.side > 0 else "right"
                _log(
                    "Move",
                    (
                        f"{blocker_kind.capitalize()} {decision.blocker_id} intersects the movement corridor; "
                        f"steering {side_name} via {decision.target} before contact."
                    ),
                    message_type=Console.MessageType.Info,
                    log=True,
                )
            return True

        def _stop_strafe() -> None:
            if not state["strafe_active"]:
                return

            if state["strafe_side"] == "left":
                UIManager.Keyup(ControlAction.ControlAction_StrafeLeft.value, 0)
            elif state["strafe_side"] == "right":
                UIManager.Keyup(ControlAction.ControlAction_StrafeRight.value, 0)

            state["strafe_active"] = False
            state["strafe_started_ms"] = None
            state["strafe_duration_ms"] = 500

        def _start_strafe(side: str, now: int) -> None:
            _stop_strafe()

            if side == "left":
                UIManager.Keydown(ControlAction.ControlAction_StrafeLeft.value, 0)
            else:
                UIManager.Keydown(ControlAction.ControlAction_StrafeRight.value, 0)

            state["strafe_side"] = side
            state["strafe_active"] = True
            state["strafe_started_ms"] = now
            state["strafe_duration_ms"] = random.randint(500, 1000)

        def _tick_strafe(now: int) -> bool:
            if not state["strafe_active"]:
                return False

            started_ms = state["strafe_started_ms"]
            if started_ms is None:
                _stop_strafe()
                return False

            if now - started_ms < state["strafe_duration_ms"]:
                return True

            _stop_strafe()
            return False

        def _move(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            """
            Drive the main movement execution loop.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Move Executor Helper
                Purpose: Resolve or consume path points, handle progress, pauses, retries, and completion for the movement routine.
                UserDescription: Internal support routine.
                Notes: Returns running while pathing continues, success on completion, and failure on unrecoverable movement errors.
            """
            from ...Pathing import AutoPathing
            from ...Py4GWcorelib import Utils

            now: int = Utils.GetBaseTimestamp()
            effective_tolerance: float = max(float(tolerance), 125.0) if not pause_on_combat else float(tolerance)
            if state["completed"] and state["result_state"] == "finished":
                if log:
                    _log("Move", f"Movement already finished ({state['result_reason']}).", message_type=Console.MessageType.Info, log=log)
                return BehaviorTree.NodeState.SUCCESS

            if state["completed"] and state["result_state"] == "failed":
                if log:
                    _log("Move", f"Movement already failed ({state['result_reason']}).", message_type=Console.MessageType.Warning, log=log)
                return BehaviorTree.NodeState.FAILURE

            if stop_when is not None and stop_when(node):
                _finalize_move(node, "finished", "stop_condition")
                return BehaviorTree.NodeState.SUCCESS

            if state["path_gen"] is None and state["path_points"] is None:
                _reset_result()
                state["initial_map_id"] = Map.GetMapID()
                if path_points_override is not None:
                    state["path_gen"] = None
                    state["path_points"] = [
                        (float(path_x), float(path_y))
                        for path_x, path_y in path_points_override
                    ]
                    state["path_index"] = 0
                    state["move_issued"] = False
                    state["last_distance"] = None
                    state["last_progress_ms"] = now
                    state["pause_logged"] = False
                    state["last_logged_waypoint_index"] = -1
                    if _debug_enabled(node):
                        _log(
                            "MoveDirect",
                            f"Starting direct move with {len(state['path_points'])} supplied points to ({x}, {y}).",
                            message_type=Console.MessageType.Info,
                            log=True,
                        )
                    _set_blackboard(node, "running")
                else:
                    state["path_gen"] = AutoPathing().get_path_to(x, y, margin=250)
                    if _debug_enabled(node):
                        _log("Move", f"Starting autopath to ({x}, {y}).", message_type=Console.MessageType.Info, log=True)
                    _set_blackboard(node, "running")

            if state["path_gen"] is not None:
                try:
                    next(state["path_gen"])
                    _set_blackboard(node, "running")
                    return BehaviorTree.NodeState.RUNNING
                except StopIteration as path_result:
                    state["path_points"] = list(path_result.value or [])
                    state["path_gen"] = None
                    state["path_index"] = 0
                    state["move_issued"] = False
                    state["last_distance"] = None
                    state["last_progress_ms"] = now
                    state["pause_logged"] = False
                    state["last_logged_waypoint_index"] = -1

                    if _debug_enabled(node):
                        _log(
                            "Move",
                            f"Autopath resolved with {len(state['path_points'])} points to ({x}, {y}).",
                            message_type=Console.MessageType.Info,
                            log=True,
                        )

                    current_pos: Point2D = Player.GetXY()
                    if Utils.Distance(current_pos, (x, y)) <= effective_tolerance:
                        if _debug_enabled(node):
                            _log("Move", "Already within tolerance of destination.", message_type=Console.MessageType.Success, log=True)
                        _finalize_move(node, "finished")
                        return BehaviorTree.NodeState.SUCCESS

                    if len(state["path_points"]) == 0:
                        if _debug_enabled(node):
                            _fail_log("Move", "Autopath returned no path points; failing because there is no path to follow.")
                        _finalize_move(node, "failed", "autopath_failed")
                        return BehaviorTree.NodeState.FAILURE

            if Checks.Player.IsDead():
                _stop_strafe()
                _clear_avoidance()
                state["avoidance_holding"] = False
                state["avoidance_hold_id"] = 0
                state["avoidance_hold_last_eval_ms"] = None
                node.blackboard.pop("move_avoidance_holding", None)
                if log and state["current_pause_reason"] != "player_dead":
                    _log("Move", "Player is dead; movement remains active and waiting.", message_type=Console.MessageType.Warning, log=log)
                state["was_paused"] = True
                state["current_pause_reason"] = "player_dead"
                state["last_progress_ms"] = None
                state["last_distance"] = None
                state["move_issued"] = False
                state["last_move_point"] = None
                state["resume_recovery_active"] = False
                state["resume_recovery_reason"] = ""
                state["stall_retry_count"] = 0
                state["strafe_side"] = ""
                state["strafe_phase"] = 0
                _set_blackboard(node, "paused", "player_dead")
                return BehaviorTree.NodeState.RUNNING

            pause_reason: str = _get_pause_reason(node)
            if pause_reason:
                _stop_strafe()
                _clear_avoidance()
                if pause_on_combat and int(combat_release_delay_ms) > 0:
                    # Any active pause breaks the quiet window. Combat explicitly
                    # arms the release delay so a short COMBAT_ACTIVE drop cannot
                    # immediately send a new movement order toward the waypoint.
                    if pause_reason in ("combat", "nearby_enemy") or state["combat_release_pending"]:
                        state["combat_release_pending"] = True
                        state["combat_release_started_ms"] = None
                if not state["pause_logged"] and log:
                        _log("Move", f"Movement paused due to {pause_reason}.", message_type=Console.MessageType.Info, log=log)
                if pause_reason == "combat" and not state["pause_logged"]:
                    _try_nudge_combat_target(node)
                state["pause_logged"] = True
                state["was_paused"] = True
                state["current_pause_reason"] = pause_reason
                state["last_progress_ms"] = None
                state["last_distance"] = None
                state["move_issued"] = False
                state["last_move_point"] = None
                state["resume_recovery_active"] = False
                state["resume_recovery_reason"] = ""
                state["stall_retry_count"] = 0
                state["strafe_side"] = ""
                state["strafe_phase"] = 0
                _set_blackboard(node, "paused", pause_reason)
                return BehaviorTree.NodeState.RUNNING

            # For sensitive moves (notably MoveAndKill's return to the waypoint),
            # require a continuous combat-free window before issuing/resuming movement.
            # This absorbs HeroAI COMBAT_ACTIVE flicker while an enemy is still being
            # chased or is temporarily outside the active scan range.
            release_delay_ms = max(0, int(combat_release_delay_ms))
            if pause_on_combat and release_delay_ms > 0 and state["combat_release_pending"]:
                release_started_ms = state["combat_release_started_ms"]
                if release_started_ms is None:
                    state["combat_release_started_ms"] = now
                    _set_blackboard(node, "paused", "combat_release_grace")
                    return BehaviorTree.NodeState.RUNNING
                if now - release_started_ms < release_delay_ms:
                    _set_blackboard(node, "paused", "combat_release_grace")
                    return BehaviorTree.NodeState.RUNNING
                state["combat_release_pending"] = False
                state["combat_release_started_ms"] = None

            if state["pause_logged"]:
                if log:
                    _log("Move", "Movement resumed.", message_type=Console.MessageType.Info, log=log)
                state["pause_logged"] = False
            if state["was_paused"]:
                state["was_paused"] = False
                state["resume_recovery_active"] = True
                state["resume_recovery_reason"] = state["current_pause_reason"]
                state["resume_recovery_restart_pending"] = True
                state["current_pause_reason"] = ""
                state["move_issued"] = False
                state["last_distance"] = None
                state["last_progress_ms"] = now
                state["last_move_point"] = None
                # A fight can drag the player behind a wall, where the old path leads straight into it.
                if path_points_override is None and state["path_points"] and state["path_index"] < len(state["path_points"]):
                    if Utils.Distance(Player.GetXY(), state["path_points"][state["path_index"]]) > REPATH_DISTANCE:
                        state["path_points"] = None
                        state["path_index"] = 0
                        _set_blackboard(node, "running", "repathing_after_pause")
                        return BehaviorTree.NodeState.RUNNING

            new_destination = destination() if destination is not None else None
            if new_destination is not None:
                followed = state["path_points"][-1] if state["path_points"] else None
                if followed is None or Utils.Distance(followed, new_destination) > DESTINATION_SHIFT:
                    state["path_points"] = [(float(new_destination[0]), float(new_destination[1]))]
                    state["path_index"] = 0
                    state["move_issued"] = False
                    state["last_distance"] = None

            if state["path_points"] is None or state["path_index"] >= len(state["path_points"]):
                if log:
                    _log("Move", "Movement finished with no remaining path points.", message_type=Console.MessageType.Success, log=log)
                _finalize_move(node, "finished")
                return BehaviorTree.NodeState.SUCCESS

            if _tick_avoidance_navmesh(node):
                return BehaviorTree.NodeState.RUNNING

            target_x, target_y = state["path_points"][state["path_index"]]
            if state["last_logged_waypoint_index"] != state["path_index"] and log:
                _log(
                    "Move",
                    f"Tracking waypoint {state['path_index'] + 1}/{len(state['path_points'])} at ({target_x}, {target_y}).",
                    message_type=Console.MessageType.Info,
                    log=log,
                )
                state["last_logged_waypoint_index"] = state["path_index"]
            current_pos: Point2D = Player.GetXY()
            current_distance: float = Utils.Distance(current_pos, (target_x, target_y))

            if current_distance <= effective_tolerance:
                _stop_strafe()
                _clear_avoidance()
                state["path_index"] += 1
                state["move_issued"] = False
                state["last_distance"] = None
                state["last_progress_ms"] = now
                state["resume_recovery_active"] = False
                state["resume_recovery_reason"] = ""
                state["resume_recovery_restart_pending"] = True
                state["stall_retry_count"] = 0
                state["strafe_side"] = ""
                state["strafe_phase"] = 0
                if log:
                    _log("Move", f"Reached waypoint, advancing to index {state['path_index']}.", message_type=Console.MessageType.Info, log=log)

                if state["path_index"] >= len(state["path_points"]):
                    if log:
                        _log("Move", "Reached final destination.", message_type=Console.MessageType.Success, log=log)
                    _finalize_move(node, "finished")
                    return BehaviorTree.NodeState.SUCCESS

                target_x, target_y = state["path_points"][state["path_index"]]
                if _tick_local_avoidance(node, current_pos, (target_x, target_y), now):
                    state["move_issued"] = True
                    state["last_distance"] = Utils.Distance(current_pos, (target_x, target_y))
                    state["last_progress_ms"] = now
                    _set_blackboard(node, "paused" if state["avoidance_holding"] else "running", "avoidance_hold" if state["avoidance_holding"] else "avoiding_obstacle")
                    return BehaviorTree.NodeState.RUNNING
                if not _try_issue_move(node, target_x, target_y, now):
                    return BehaviorTree.NodeState.RUNNING
                state["move_issued"] = True
                state["last_distance"] = Utils.Distance(Player.GetXY(), (target_x, target_y))
                state["last_progress_ms"] = now
                _set_blackboard(node, "running")
                return BehaviorTree.NodeState.RUNNING

            if _tick_local_avoidance(
                node,
                current_pos,
                (float(target_x), float(target_y)),
                now,
            ):
                state["move_issued"] = True
                state["last_distance"] = current_distance
                state["last_progress_ms"] = now
                _set_blackboard(node, "paused" if state["avoidance_holding"] else "running", "avoidance_hold" if state["avoidance_holding"] else "avoiding_obstacle")
                return BehaviorTree.NodeState.RUNNING

            if pause_on_combat and allow_strafe_recovery and _tick_strafe(now):
                _set_blackboard(node, "running", f"strafing_{state['strafe_side']}")
                return BehaviorTree.NodeState.RUNNING

            if not state["move_issued"]:
                _stop_strafe()
                if not _try_issue_move(node, target_x, target_y, now):
                    return BehaviorTree.NodeState.RUNNING
                state["move_issued"] = True
                state["last_distance"] = current_distance
                state["last_progress_ms"] = now
                _set_blackboard(node, "running")
                return BehaviorTree.NodeState.RUNNING

            if state["last_distance"] is None or current_distance < state["last_distance"] - 1.0:
                _stop_strafe()
                state["last_distance"] = current_distance
                state["last_progress_ms"] = now
                state["stall_retry_count"] = 0
            elif state["last_progress_ms"] is not None and now - state["last_progress_ms"] >= stall_threshold_ms:
                state["stall_retry_count"] += 1
                if log:
                    _log(
                        "Move",
                        f"No progress for {stall_threshold_ms}ms, nudging waypoint ({target_x}, {target_y}); retry {state['stall_retry_count']}.",
                        message_type=Console.MessageType.Warning,
                        log=log,
                    )
                if pause_on_combat and allow_strafe_recovery and state["stall_retry_count"] >= 4:
                    if state["strafe_phase"] == 0:
                        chosen_side = random.choice(("left", "right"))
                        state["strafe_phase"] = 1
                        _start_strafe(chosen_side, now)
                        if log:
                            _log(
                                "Move",
                                f"Retry threshold reached; strafing {chosen_side} for {state['strafe_duration_ms']}ms before reattempting movement.",
                                message_type=Console.MessageType.Warning,
                                log=log,
                            )
                        state["stall_retry_count"] = 0
                        state["last_progress_ms"] = now
                        _set_blackboard(node, "running", f"strafing_{chosen_side}")
                        return BehaviorTree.NodeState.RUNNING
                    if state["strafe_phase"] == 1:
                        opposite_side = "right" if state["strafe_side"] == "left" else "left"
                        state["strafe_phase"] = 2
                        _start_strafe(opposite_side, now)
                        if log:
                            _log(
                                "Move",
                                f"Still stalled after post-strafe retries; strafing {opposite_side} for {state['strafe_duration_ms']}ms.",
                                message_type=Console.MessageType.Warning,
                                log=log,
                            )
                        state["stall_retry_count"] = 0
                        state["last_progress_ms"] = now
                        _set_blackboard(node, "running", f"strafing_{opposite_side}")
                        return BehaviorTree.NodeState.RUNNING
                if not _try_issue_move(node, target_x, target_y, now):
                    return BehaviorTree.NodeState.RUNNING
                state["last_progress_ms"] = now
                state["last_distance"] = current_distance

            _set_blackboard(node, "running")
            return BehaviorTree.NodeState.RUNNING

        timeout_state: BTMovement._TimeoutState = {
            "started_ms": None,
            "waypoint_index": None,
            "paused_since_ms": None,
            "paused_total_ms": 0,
            "last_progress_ms": None,
            "best_distance": None,
            "last_avoidance_target": None,
            "best_avoidance_distance": None,
            "planner_pause_epoch": 0,
        }

        def _reset_timeout() -> None:
            """
            Reset timeout watcher state for the current waypoint.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Reset Timeout Helper
                Purpose: Clear timeout-tracking timestamps and waypoint bookkeeping for the movement timeout watcher.
                UserDescription: Internal support routine.
                Notes: Called when movement pauses, finishes, fails, or restarts from a new waypoint.
            """
            timeout_state["started_ms"] = None
            timeout_state["waypoint_index"] = None
            timeout_state["paused_since_ms"] = None
            timeout_state["paused_total_ms"] = 0
            timeout_state["last_progress_ms"] = None
            timeout_state["best_distance"] = None
            timeout_state["last_avoidance_target"] = None
            timeout_state["best_avoidance_distance"] = None

        def _reset_after_planner_pause(node: BehaviorTree.Node) -> bool:
            epoch = int(node.blackboard.get("MOVE_WATCHDOG_PAUSE_EPOCH", 0) or 0)
            if timeout_state["planner_pause_epoch"] == epoch:
                return False
            _reset_timeout()
            timeout_state["planner_pause_epoch"] = epoch
            return True

        def _timeout_legacy(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            """
            Watch the active waypoint for movement timeout conditions.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Timeout Helper
                Purpose: Fail the movement routine when waypoint progress exceeds the configured timeout budget.
                UserDescription: Internal support routine.
                Notes: Extends the timeout budget during resume recovery and ignores time spent while movement is paused.
            """
            from ...Py4GWcorelib import Utils

            if state["completed"] and state["result_state"] == "finished":
                if log:
                    _log("Move", f"Timeout watcher finished because movement succeeded ({state['result_reason']}).", message_type=Console.MessageType.Info, log=log)
                _reset_timeout()
                return BehaviorTree.NodeState.SUCCESS

            if state["completed"] and state["result_state"] == "failed":
                if log:
                    _log("Move", f"Timeout watcher finished because movement failed: {state['result_reason']}.", message_type=Console.MessageType.Info, log=log)
                _reset_timeout()
                return BehaviorTree.NodeState.SUCCESS

            if not pause_on_combat:
                _reset_timeout()
                return BehaviorTree.NodeState.RUNNING

            pause_reason: str = _get_pause_reason(node)
            is_paused: bool = bool(pause_reason)

            now: int = Utils.GetBaseTimestamp()
            if _reset_after_planner_pause(node):
                return BehaviorTree.NodeState.RUNNING

            if is_paused:
                _reset_timeout()
                return BehaviorTree.NodeState.RUNNING

            if state["path_points"] is None or state["path_index"] >= len(state["path_points"]):
                return BehaviorTree.NodeState.RUNNING

            if timeout_state["waypoint_index"] != state["path_index"]:
                timeout_state["started_ms"] = now
                timeout_state["waypoint_index"] = state["path_index"]
                timeout_state["paused_since_ms"] = None
                timeout_state["paused_total_ms"] = 0
                return BehaviorTree.NodeState.RUNNING

            if timeout_state["started_ms"] is None:
                timeout_state["started_ms"] = now
                timeout_state["waypoint_index"] = state["path_index"]
                return BehaviorTree.NodeState.RUNNING

            if state["resume_recovery_restart_pending"]:
                timeout_state["started_ms"] = now
                timeout_state["waypoint_index"] = state["path_index"]
                timeout_state["paused_since_ms"] = None
                timeout_state["paused_total_ms"] = 0
                state["resume_recovery_restart_pending"] = False
                return BehaviorTree.NodeState.RUNNING

            RECOVERY_FACTOR: int = 3
            elapsed_ms: int = now - cast(int, timeout_state["started_ms"]) - timeout_state["paused_total_ms"]
            effective_timeout_ms: int = timeout_ms * RECOVERY_FACTOR if state["resume_recovery_active"] else timeout_ms
            if effective_timeout_ms > 0 and elapsed_ms >= effective_timeout_ms:
                current_pos: Point2D = Player.GetXY()
                waypoint: Point2D | None = None
                distance_to_waypoint: float | None = None
                if state["path_points"] is not None and 0 <= state["path_index"] < len(state["path_points"]):
                    waypoint = state["path_points"][state["path_index"]]
                    distance_to_waypoint = Utils.Distance(current_pos, waypoint)
                state["failure_details"] = {
                    "timeout_elapsed_ms": int(elapsed_ms),
                    "timeout_budget_ms": int(effective_timeout_ms),
                    "base_timeout_ms": int(timeout_ms),
                    "paused_total_ms": int(timeout_state["paused_total_ms"]),
                    "paused_since_ms": timeout_state["paused_since_ms"],
                    "resume_recovery_active": bool(state["resume_recovery_active"]),
                    "resume_recovery_reason": state["resume_recovery_reason"],
                    "current_pause_reason": state["current_pause_reason"],
                    "current_pos": current_pos,
                    "current_waypoint": waypoint,
                    "distance_to_waypoint": distance_to_waypoint,
                }
                _fail_log(
                    "Move",
                    (
                        f"Movement timed out after {elapsed_ms}ms on path_index={state['path_index']} "
                        f"(budget={effective_timeout_ms}ms, base_timeout={timeout_ms}ms, "
                        f"paused_total={timeout_state['paused_total_ms']}ms, "
                        f"resume_recovery_active={state['resume_recovery_active']}, "
                        f"resume_recovery_reason='{state['resume_recovery_reason']}', "
                        f"current_pause_reason='{state['current_pause_reason']}', "
                        f"current_pos={current_pos}, "
                        f"waypoint={waypoint}, distance_to_waypoint={distance_to_waypoint})."
                    ),
                )
                _finalize_move(node, "failed", "timeout")
                _reset_timeout()
                return BehaviorTree.NodeState.FAILURE

            return BehaviorTree.NodeState.RUNNING

        def _timeout_progress(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            """Fail only after sustained lack of progress (or a bounded hard deadline).

            A waypoint may legitimately take longer than 15s.  The old watchdog
            measured total elapsed time at the same path_index, even when the
            player was making progress.  This watchdog instead observes actual
            improvement toward the waypoint.  During active local avoidance it
            also accepts improvement toward the temporary steering target.
            """
            from ...Py4GWcorelib import Utils

            if state["completed"]:
                _reset_timeout()
                return BehaviorTree.NodeState.SUCCESS

            # Keep the existing convention: Move with pause_on_combat=False has
            # no timeout watcher, because movement can compete with combat.
            if not pause_on_combat or timeout_ms <= 0:
                _reset_timeout()
                return BehaviorTree.NodeState.RUNNING

            now: int = Utils.GetBaseTimestamp()
            if _reset_after_planner_pause(node):
                return BehaviorTree.NodeState.RUNNING
            if state["path_points"] is None or state["path_index"] >= len(state["path_points"]):
                _reset_timeout()
                return BehaviorTree.NodeState.RUNNING
            if timeout_state["waypoint_index"] != state["path_index"]:
                _reset_timeout()
            pause_reason = _get_pause_reason(node)
            if (
                pause_reason
                or (state["combat_release_pending"] and state["combat_release_started_ms"] is not None)
                or not state["move_issued"]
            ):
                if timeout_state["started_ms"] is not None and timeout_state["paused_since_ms"] is None:
                    timeout_state["paused_since_ms"] = now
                return BehaviorTree.NodeState.RUNNING

            paused_since = timeout_state["paused_since_ms"]
            if paused_since is not None:
                paused_duration = max(0, now - paused_since)
                timeout_state["paused_total_ms"] += paused_duration
                last_progress = timeout_state["last_progress_ms"]
                if last_progress is not None:
                    timeout_state["last_progress_ms"] = last_progress + paused_duration
                timeout_state["paused_since_ms"] = None

            current_pos: Point2D = Player.GetXY()
            waypoint: Point2D = state["path_points"][state["path_index"]]
            distance: float = Utils.Distance(current_pos, waypoint)

            def _init_tracking() -> None:
                timeout_state["started_ms"] = now
                timeout_state["last_progress_ms"] = now
                timeout_state["waypoint_index"] = state["path_index"]
                timeout_state["best_distance"] = distance
                timeout_state["last_avoidance_target"] = None
                timeout_state["best_avoidance_distance"] = None
                timeout_state["paused_since_ms"] = None
                timeout_state["paused_total_ms"] = 0

            if (
                timeout_state["waypoint_index"] != state["path_index"]
                or timeout_state["started_ms"] is None
            ):
                _init_tracking()
                state["resume_recovery_restart_pending"] = False
                return BehaviorTree.NodeState.RUNNING

            if state["resume_recovery_restart_pending"]:
                # Resume recovery gets a fresh inactivity window, but not a
                # fresh hard-limit window for the same waypoint.
                timeout_state["last_progress_ms"] = now
                timeout_state["best_distance"] = distance
                timeout_state["last_avoidance_target"] = None
                timeout_state["best_avoidance_distance"] = None
                state["resume_recovery_restart_pending"] = False

            # Only *meaningful* improvement resets the inactivity timer.  Using
            # a minimum advancement avoids timer refreshes from position jitter.
            PROGRESS_UNITS: float = 40.0
            best_distance = timeout_state["best_distance"]
            if best_distance is None or distance <= best_distance - PROGRESS_UNITS:
                timeout_state["best_distance"] = distance
                timeout_state["last_progress_ms"] = now
                timeout_state["last_avoidance_target"] = None
                timeout_state["best_avoidance_distance"] = None
            elif state["avoidance_active"] and state["avoidance_target"] is not None:
                # A valid detour can initially move *away* from the main
                # waypoint.  Track physical advancement toward that steering
                # target without counting repeated move commands as progress.
                steering_target: Point2D = state["avoidance_target"]
                steering_distance = Utils.Distance(current_pos, steering_target)
                previous_target = timeout_state["last_avoidance_target"]
                if previous_target is None or Utils.Distance(previous_target, steering_target) >= 80.0:
                    timeout_state["last_avoidance_target"] = steering_target
                    timeout_state["best_avoidance_distance"] = steering_distance
                else:
                    avoidance_best = timeout_state["best_avoidance_distance"]
                    if avoidance_best is None or steering_distance <= avoidance_best - PROGRESS_UNITS:
                        timeout_state["best_avoidance_distance"] = steering_distance
                        timeout_state["last_progress_ms"] = now
            else:
                timeout_state["last_avoidance_target"] = None
                timeout_state["best_avoidance_distance"] = None

            last_progress_ms = timeout_state["last_progress_ms"]
            inactivity_ms = max(0, now - int(last_progress_ms if last_progress_ms is not None else now))
            elapsed_ms = max(0, now - cast(int, timeout_state["started_ms"]) - timeout_state["paused_total_ms"])
            base_budget_ms = int(timeout_ms) * (3 if state["resume_recovery_active"] else 1)
            # Extra time for a legitimate steering maneuver; no arbitrary
            # extra time while physically stationary.
            inactivity_budget_ms = max(base_budget_ms, 20_000) if state["avoidance_active"] else base_budget_ms
            # Even repeated lateral detours cannot extend a waypoint forever.
            hard_budget_ms = (
                int(progress_hard_timeout_ms)
                if progress_hard_timeout_ms is not None and progress_hard_timeout_ms > 0
                else max(120_000, max(0, base_budget_ms) * 8)
            )
            timeout_kind = (
                "waypoint_hard_limit" if elapsed_ms >= hard_budget_ms
                else "no_progress" if inactivity_budget_ms > 0 and inactivity_ms >= inactivity_budget_ms
                else ""
            )
            if timeout_kind:
                state["failure_details"] = {
                    "timeout_kind": timeout_kind,
                    "timeout_elapsed_ms": int(elapsed_ms),
                    "timeout_inactivity_ms": int(inactivity_ms),
                    "timeout_budget_ms": int(inactivity_budget_ms),
                    "timeout_hard_budget_ms": int(hard_budget_ms),
                    "base_timeout_ms": int(timeout_ms),
                    "paused_total_ms": timeout_state["paused_total_ms"],
                    "resume_recovery_active": bool(state["resume_recovery_active"]),
                    "resume_recovery_reason": state["resume_recovery_reason"],
                    "current_pause_reason": state["current_pause_reason"],
                    "current_pos": current_pos,
                    "current_waypoint": waypoint,
                    "distance_to_waypoint": distance,
                    "best_distance_to_waypoint": timeout_state["best_distance"],
                    "avoidance_active": bool(state["avoidance_active"]),
                }
                _fail_log(
                    "Move",
                    (
                        f"Movement stopped ({timeout_kind}) after {elapsed_ms}ms on path_index={state['path_index']} "
                        f"(inactivity={inactivity_ms}ms, budget={inactivity_budget_ms}ms, "
                        f"hard_limit={hard_budget_ms}ms, base_timeout={timeout_ms}ms, "
                        f"avoidance_active={state['avoidance_active']}, "
                        f"current_pos={current_pos}, waypoint={waypoint}, "
                        f"distance_to_waypoint={distance:.1f})."
                    ),
                )
                _finalize_move(node, "failed", "timeout")
                _reset_timeout()
                return BehaviorTree.NodeState.FAILURE

            return BehaviorTree.NodeState.RUNNING

        def _deadline_passed() -> bool:
            from ...Py4GWcorelib import Utils

            if deadline_ms <= 0 or state["completed"]:
                return False
            now: int = Utils.GetBaseTimestamp()
            if state["deadline_started_ms"] is None:
                state["deadline_started_ms"] = now
            return now - state["deadline_started_ms"] >= deadline_ms

        def _timeout(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if _deadline_passed():
                _finalize_move(node, "failed", "deadline")
                _reset_timeout()
                return BehaviorTree.NodeState.FAILURE
            if progress_timeout:
                return _timeout_progress(node)
            return _timeout_legacy(node)

        def _map_transition(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            """
            Detect successful completion through map loading or map change.

            Meta:
                Expose: false
                Audience: advanced
                Display: Internal Map Transition Helper
                Purpose: Finish the movement routine when map loading begins or the map id changes after movement starts.
                UserDescription: Internal support routine.
                Notes: Treats temporary map invalidity as a wait condition rather than an immediate failure.
            """
            if state["completed"] and state["result_state"] == "finished":
                return BehaviorTree.NodeState.SUCCESS

            if state["completed"] and state["result_state"] == "failed":
                return BehaviorTree.NodeState.SUCCESS

            current_map_id: int = Map.GetMapID()
            initial_map_id: int = int(state["initial_map_id"] or 0)
            map_loading: bool = Map.IsMapLoading()
            map_changed: bool = (
                initial_map_id != 0
                and current_map_id != 0
                and current_map_id != initial_map_id
            )

            if map_loading or map_changed:
                reason = "map_loading" if map_loading else "map_changed"
                if _debug_enabled(node):
                    _log(
                        "Move",
                        f"Movement finished successfully due to {reason}.",
                        message_type=Console.MessageType.Info,
                        log=True,
                    )
                _finalize_move(node, "finished", reason)
                return BehaviorTree.NodeState.SUCCESS

            if not Checks.Map.MapValid():
                if _debug_enabled(node):
                    _log(
                        "Move",
                        "Map is temporarily invalid during movement; waiting without finalizing move.",
                        message_type=Console.MessageType.Info,
                        log=True,
                    )
                return BehaviorTree.NodeState.RUNNING

            return BehaviorTree.NodeState.RUNNING

        move_node = BehaviorTree.ConditionNode(
            name="MoveExecutor",
            condition_fn=lambda node: _move(node),
        )
        timeout_node = BehaviorTree.ConditionNode(
            name="MoveTimeout",
            condition_fn=lambda node: _timeout(node),
        )
        map_transition_node = BehaviorTree.ConditionNode(
            name="MoveMapTransition",
            condition_fn=lambda node: _map_transition(node),
        )
        class _MoveParallelNode(BehaviorTree.ParallelNode):
            def reset(self) -> None:
                super().reset()
                _reset_runtime()
                _reset_result()
                _reset_timeout()

        tree: _MoveParallelNode = _MoveParallelNode(
            name="Move",
            children=[move_node, timeout_node, map_transition_node],
        )
        return BehaviorTree(tree)

    @staticmethod
    def MoveDirect(
        path_points: list[Vec2f],
        tolerance: float = 50.0,
        timeout_ms: int = 15000,
        stall_threshold_ms: int = 500,
        pause_on_combat: bool = True,
        pause_flag_key: str = "PAUSE_MOVEMENT",
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
        *,
        strict_path: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that follows caller-supplied waypoints using the same movement runtime as `Move`.

        Meta:
            Expose: true
            Audience: advanced
            Display: Move Direct
            Purpose: Follow a supplied waypoint list using the same movement runtime as `Move`.
            UserDescription: Use this when you already have a path and want the BT mover to follow it directly.
            Notes: Fails on an empty path. Opt-in strict_path disables local avoidance, strafe recovery and waypoint jitter; ordinary callers retain all defaults.
        """
        if not path_points:
            return BehaviorTree(
                BehaviorTree.FailerNode(
                    name="MoveDirectEmptyPath",
                )
            )

        final_x, final_y = path_points[-1].x, path_points[-1].y
        return BTMovement.Move(
            x=float(final_x),
            y=float(final_y),
            tolerance=tolerance,
            timeout_ms=timeout_ms,
            stall_threshold_ms=stall_threshold_ms,
            pause_on_combat=pause_on_combat,
            pause_flag_key=pause_flag_key,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            log=log,
            avoid_obstacles=not strict_path,
            allow_strafe_recovery=not strict_path,
            allow_waypoint_jitter=not strict_path,
            path_points_override=[
                (float(path_point.x), float(path_point.y))
                for path_point in path_points
            ],
        )
        
    @staticmethod
    def MoveAndKill(
        coords: Vec2f,
        clear_area_radius: float = Range.Spirit.value,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        log: bool = False,
        avoid_obstacles: bool = True,
        give_up_after_ms: int = 0,
        extra_obstacles: Callable[[], Sequence[CircularObstacle]] | None = None,
    ) -> BehaviorTree:
        """Walk to a waypoint, clear the foes within clear_area_radius, then return to it.
        give_up_after_ms > 0 leaves foes that can't be reached (see BTAgents.ClearEnemiesInArea).
        extra_obstacles is passed to every Move (see BTMovement.Move)."""
        from .agents import BTAgents

        def _return_to_waypoint(direct: bool) -> BehaviorTree:
            return BTMovement.Move(
                x=coords.x,
                y=coords.y,
                tolerance=400.0,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                avoid_obstacles=avoid_obstacles,
                log=log,
                combat_release_delay_ms=500,
                pause_on_nearby_enemy_range=min(float(clear_area_radius), float(Range.Spellcast.value)),
                path_points_override=[(float(coords.x), float(coords.y))] if direct else None,
                extra_obstacles=extra_obstacles,
            )

        def _is_inside_cleared_area(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from ...Py4GWcorelib import Utils

            # A fight going on outside the area can still drag the player away.
            if pause_on_combat and bool(node.blackboard.get("COMBAT_ACTIVE", False)):
                return BehaviorTree.NodeState.RUNNING
            if Utils.Distance(Player.GetXY(), (coords.x, coords.y)) <= clear_area_radius:
                return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.FAILURE

        return BTComposite.Sequence(    
            # Déplacement normal vers le waypoint.
            BTMovement.Move(
                x=coords.x,
                y=coords.y,
                tolerance=move_tolerance,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                avoid_obstacles=avoid_obstacles,
                log=log,
                extra_obstacles=extra_obstacles,
            ),

            # Nettoyage de la zone autour du waypoint.
            BTAgents.ClearEnemiesInArea(
                x=coords.x,
                y=coords.y,
                radius=clear_area_radius,
                log=log,
                give_up_after_ms=give_up_after_ms,
            ),

            # Le combat peut avoir entraîné le joueur loin du waypoint.
            # Revenir au waypoint après 500 ms continues sans combat.
            # Si HeroAI réengage pendant le retour, la même fenêtre de stabilité est
            # réarmée avant toute nouvelle commande de mouvement.
            # Outside the cleared area, or when a wall blocks the straight way back, look for a path.
            BehaviorTree(
                BehaviorTree.SelectorNode(
                    name="ReturnToWaypoint",
                    children=[
                        BTComposite.Sequence(
                            # An action node: the check stays RUNNING while a fight is on.
                            BehaviorTree(
                                BehaviorTree.ActionNode(
                                    name="IsInsideClearedArea",
                                    action_fn=_is_inside_cleared_area,
                                )
                            ),
                            _return_to_waypoint(direct=True),
                            name="ReturnStraight",
                        ),
                        _return_to_waypoint(direct=False),
                    ],
                )
            ),

            name="MoveAndKill",
        )

        

    @staticmethod
    def _move_to_model_id(
        modelID_or_encStr: int | str,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
        ignore_destination_obstacles: bool = False,
        move_tolerance: float = Range.Adjacent.value,
    ) -> BehaviorTree:
        """
        Build an internal support tree that resolves an agent by model id and moves to its coordinates.

        Meta:
          Expose: false
          Audience: advanced
          Display: Internal Move To Model ID Helper
          Purpose: Resolve an agent by model id and compose the movement subtree used by public movement routines.
          UserDescription: Internal support routine.
          Notes: Stores the resolved agent id and coordinates on the blackboard before delegating to `BTPlayer.Move`.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        def _move_to_resolved_agent(node: BehaviorTree.Node):
            """
            Convert the resolved model-id lookup result into a concrete move subtree.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Move To Resolved Agent Helper
              Purpose: Read the resolved agent id from the blackboard, store coordinates, and build the move subtree.
              UserDescription: Internal support routine.
              Notes: Returns a failing tree when no agent id has been resolved yet.
            """
            agent_id = int(node.blackboard.get("result", 0) or 0)
            if agent_id == 0:
                return BehaviorTree(BehaviorTree.FailerNode(name="MoveToModelIDMissingAgent"))

            agent_x, agent_y = Agent.GetXY(agent_id)
            node.blackboard["resolved_agent_id"] = agent_id
            node.blackboard["resolved_agent_xy"] = (agent_x, agent_y)
            return BTMovement.Move(
                x=agent_x,
                y=agent_y,
                tolerance=move_tolerance,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=ignore_destination_obstacles,
                log=log,
            )

        return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="MoveToModelID",
                children=[
                    BehaviorTree.SubtreeNode(
                        name="GetAgentIDByModelIDSubtree",
                        subtree_fn=lambda node: BTAgents.GetAgentIDByModelID(modelID_or_encStr, log=log),
                    ),
                    BehaviorTree.SubtreeNode(
                        name="MoveToResolvedAgentXYSubtree",
                        subtree_fn=_move_to_resolved_agent,
                    ),
                ],
            )
        )

    @staticmethod
    def MoveAndTarget(
        x: float,
        y: float,
        target_distance: float = Range.Adjacent.value,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that moves to coordinates and then targets the nearest NPC.

        Meta:
          Expose: true
          Audience: beginner
          Display: Move And Target
          Purpose: Move to a location and then target a nearby NPC.
          UserDescription: Use this when you want to walk somewhere first and then acquire a nearby NPC target.
          Notes: Combines the player move routine with the nearest-NPC targeting routine.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTCompositeHelpers.move_and_target(
            move_tree=BTMovement.Move(
                x=x,
                y=y,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                log=log,
            ),
            target_tree=BTAgents.TargetNearestNPC(distance=target_distance, log=log),
        )

    @staticmethod
    def MovePath(
        pos: PointOrPath,
        pause_on_combat: bool = True,
        tolerance: float = DEFAULT_MOVE_TOLERANCE,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
        ignore_destination_obstacles: bool = False,
        destination_obstacle_ignore_distance: float = 1500.0,
        ignore_destination_npcs: bool = True,
        ignore_destination_gadgets: bool = True,
        avoid_obstacles: bool = True,
        resume_key: str | None = None,
        extra_obstacles: Callable[[], Sequence[CircularObstacle]] | None = None,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path of one or more points.

        Meta:
          Expose: true
          Audience: beginner
          Display: Move Path
          Purpose: Move through a path of world coordinates in order.
          UserDescription: Use this when you want to walk through multiple points instead of a single destination.
          Notes: A single point collapses to one move step; an empty path succeeds immediately. When resume_key is supplied, completed waypoint progress survives subtree/planner reconstruction within the same visit to the map; a record from an earlier visit is ignored. A retry resumes from the nearest remaining forward waypoint. Local obstacle avoidance can be disabled for the whole path. Destination-obstacle exclusion uses the final path point, can filter NPCs and gadgets independently, and activates only during the configured final approach distance.
        """
        from .player import BTPlayer

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(
                BehaviorTree.SucceederNode(name="MovePathEmptyPath")
            )
        final_point = points[-1]
        final_destination: Point2D = (
            float(final_point.x),
            float(final_point.y),
        )
        def _waypoint(index: int) -> BehaviorTree:
            """Build one waypoint step; with resume_key it also records progress."""
            point = points[index]
            move = BTMovement.Move(
                x=point.x,
                y=point.y,
                tolerance=tolerance,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=ignore_destination_obstacles,
                ignore_destination_npcs=ignore_destination_npcs,
                ignore_destination_gadgets=ignore_destination_gadgets,
                avoid_obstacles=avoid_obstacles,
                destination_obstacle_position=final_destination,
                destination_obstacle_ignore_distance=destination_obstacle_ignore_distance,
                log=log,
                extra_obstacles=extra_obstacles,
            )
            if not resume_key:
                return move
            return BTComposite.Sequence(
                move,
                _mark_progress(index + 1),
                name=f"MovePath waypoint {index + 1}/{len(points)}",
            )

        if not resume_key:
            if len(points) == 1:
                return _waypoint(0)
            return BTComposite.Sequence(
                *[_waypoint(index) for index in range(len(points))],
                name="MovePath",
            )

        progress_key = f"bt_move_path_progress:{resume_key}"

        def _visit() -> tuple[int, int]:
            """Identify this visit: map id and the wall-clock time the instance started.

            A new visit to the same map starts at a different time, so its
            records never match an earlier visit's.
            """
            uptime_ms = int(Map.GetInstanceUptime() or 0)
            return int(Map.GetMapID()), int(time.time() * 1000) - uptime_ms

        def _mark_progress(next_index: int) -> BehaviorTree:
            def _mark(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
                map_id, instance_start_ms = _visit()
                node.blackboard[progress_key] = {
                    "map_id": map_id,
                    "instance_start_ms": instance_start_ms,
                    "next_index": int(next_index),
                }
                return BehaviorTree.NodeState.SUCCESS

            return BehaviorTree(
                BehaviorTree.ActionNode(
                    name=f"Record path progress {next_index}/{len(points)}",
                    action_fn=_mark,
                )
            )

        def _remaining_path(node: BehaviorTree.Node) -> BehaviorTree:
            from ...Py4GWcorelib import Utils

            map_id, instance_start_ms = _visit()
            record = node.blackboard.get(progress_key)
            floor_index = 0
            if (
                isinstance(record, dict)
                and record.get("map_id") == map_id
                and abs(int(record.get("instance_start_ms", 0)) - instance_start_ms) <= _RESUME_VISIT_TOLERANCE_MS
            ):
                floor_index = max(0, min(int(record.get("next_index", 0)), len(points)))

            current_xy = Player.GetXY()
            if floor_index >= len(points):
                if Utils.Distance(current_xy, final_destination) <= float(tolerance):
                    return BehaviorTree(BehaviorTree.SucceederNode(name="MovePath already complete"))
                floor_index = 0

            nearest_index = min(
                range(floor_index, len(points)),
                key=lambda index: Utils.Distance(
                    current_xy,
                    (float(points[index].x), float(points[index].y)),
                ),
            )
            node.blackboard[progress_key] = {
                "map_id": map_id,
                "instance_start_ms": instance_start_ms,
                "next_index": nearest_index,
            }
            if log:
                PySystem.Console.Log(
                    "MovePath",
                    f"Path key={resume_key!r} resumes at index={nearest_index}/{len(points)} floor={floor_index} player={current_xy}.",
                    PySystem.Console.MessageType.Info,
                )
            return BTComposite.Sequence(
                *[_waypoint(index) for index in range(nearest_index, len(points))],
                name="MovePath",
            )

        return BehaviorTree(
            BehaviorTree.SubtreeNode(
                name=f"MovePath resume {resume_key}",
                subtree_fn=_remaining_path,
            )
        )

    @staticmethod
    def MoveTargetAndInteract(
        x: float,
        y: float,
        target_distance: float = Range.Nearby.value,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that moves to coordinates, targets a nearby NPC, and interacts.

        Meta:
          Expose: true
          Audience: beginner
          Display: Move Target And Interact
          Purpose: Move to a location, target a nearby NPC, and interact with it.
          UserDescription: Use this when you want to travel to an area and immediately interact with a nearby NPC.
          Notes: Uses the nearest-NPC target search after movement before calling player interaction.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTCompositeHelpers.move_target_and_interact(
            move_tree=BTMovement.Move(
                x=x,
                y=y,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetNearestNPC(distance=target_distance, log=log),
            log=log,
        )

    @staticmethod
    def MoveAndKillPath(
        pos: PointOrPath,
        clear_area_radius: float = Range.Spirit.value,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        log: bool = False,
        avoid_obstacles: bool = True,
        extra_obstacles: Callable[[], Sequence[CircularObstacle]] | None = None,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path and clears enemies around each point.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move And Kill Path
          Purpose: Walk through path points and clear enemies around each point.
          UserDescription: Use this when a route should advance point by point while clearing nearby enemies.
          Notes: A single point collapses to the existing move-and-kill routine. Local obstacle avoidance can be disabled for every movement in the path. Movement diagnostics and clear-area logs use the shared log flag.
        """
        from .player import BTPlayer

        return BTMovement._build_path_tree(
            "MoveAndKillPath",
            pos,
            lambda point: BTMovement.MoveAndKill(
                coords=point,
                clear_area_radius=clear_area_radius,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                move_tolerance=move_tolerance,
                avoid_obstacles=avoid_obstacles,
                log=log,
                extra_obstacles=extra_obstacles,
            ),
        )

    @staticmethod
    def MoveAndTargetPath(
        pos: PointOrPath,
        target_distance: float = Range.Adjacent.value,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path and targets the nearest NPC at the final point.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move And Target Path
          Purpose: Walk through path points and then target a nearby NPC at the final point.
          UserDescription: Use this when you want multi-point movement before targeting an NPC near the destination.
          Notes: Intermediate points only move; targeting happens at the final point.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(BehaviorTree.SucceederNode(name="MoveAndTargetPathEmptyPath"))
        final_point = points[-1]
        return BTComposite.Sequence(
            *[
                BTMovement.Move(
                    x=point.x,
                    y=point.y,
                    tolerance=move_tolerance,
                    pause_on_combat=pause_on_combat,
                    flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                    log=False,
                )
                for point in points
            ],
            BTAgents.TargetNearestNPCXY(
                x=final_point.x,
                y=final_point.y,
                distance=target_distance,
                log=log,
            ),
            name="MoveAndTargetPath",
        )

    @staticmethod
    def MoveAndTargetGadgetPath(
        pos: PointOrPath,
        target_distance: float = Range.Adjacent.value,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path and targets the nearest gadget at the final point.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move And Target Gadget Path
          Purpose: Walk through path points and then target a nearby gadget at the final point.
          UserDescription: Use this when you want multi-point movement before targeting a gadget near the destination.
          Notes: Intermediate points only move; gadget targeting happens at the final point.
        """
        from .agents import BTAgents

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(BehaviorTree.SucceederNode(name="MoveAndTargetGadgetPathEmptyPath"))
        final_point = points[-1]
        return BTComposite.Sequence(
            *[
                BTMovement.Move(
                    x=point.x,
                    y=point.y,
                    tolerance=move_tolerance,
                    pause_on_combat=pause_on_combat,
                    flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                    log=False,
                )
                for point in points
            ],
            BTAgents.TargetNearestGadgetXY(
                x=final_point.x,
                y=final_point.y,
                distance=target_distance,
                log=log,
            ),
            name="MoveAndTargetGadgetPath",
        )

    @staticmethod
    def MoveTargetAndInteractPath(
        pos: PointOrPath,
        target_distance: float = Range.Area.value,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path, targets a nearby NPC at the final point, and interacts.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target And Interact Path
          Purpose: Walk through path points and then target and interact with a nearby NPC at the destination.
          UserDescription: Use this when an NPC interaction requires moving through multiple points first.
          Notes: Intermediate points only move; targeting and interaction happen at the final point.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(BehaviorTree.SucceederNode(name="MoveTargetAndInteractPathEmptyPath"))
        final_point = points[-1]
        return BTComposite.Sequence(
            *[
                BTMovement.Move(
                    x=point.x,
                    y=point.y,
                    tolerance=move_tolerance,
                    pause_on_combat=pause_on_combat,
                    flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                    ignore_destination_obstacles=(point_index == len(points) - 1),
                    log=False,
                )
                for point_index, point in enumerate(points)
            ],
            BTAgents.TargetNearestNPCXY(
                x=final_point.x,
                y=final_point.y,
                distance=target_distance,
                log=log,
            ),
            BTPlayer.InteractTarget(log=log),
            BTPlayer.Wait(250, log=False),
            name="MoveTargetAndInteractPath",
        )

    @staticmethod
    def MoveTargetInteractAndDialog(
        x: float,
        y: float,
        target_distance: float = Range.Nearby.value,
        dialog_id: str | int = 0,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that moves, targets, interacts, and sends a dialog id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Dialog
          Purpose: Move to a location, interact with a nearby NPC, and send a dialog id.
          UserDescription: Use this when an interaction flow needs both travel and a follow-up dialog selection.
          Notes: Sends a manual dialog id after the interaction succeeds.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTCompositeHelpers.move_target_interact_and_dialog(
            move_tree=BTMovement.Move(
                x=x,
                y=y,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetNearestNPC(distance=target_distance, log=log),
            dialog_id=dialog_id,
            log=log,
        )

    @staticmethod
    def MoveTargetInteractAndDialogPath(
        pos: PointOrPath,
        dialog_id: str | int,
        target_distance: float = Range.Nearby.value,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path, targets a nearby NPC at the final point, interacts, and sends a dialog id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Dialog Path
          Purpose: Walk through path points and then interact with a nearby NPC using a dialog id.
          UserDescription: Use this when an NPC dialog interaction needs multi-point movement first.
          Notes: Intermediate points only move; targeting, interaction, and dialog happen at the final point.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(BehaviorTree.SucceederNode(name="MoveTargetInteractAndDialogPathEmptyPath"))
        final_point = points[-1]
        return BTComposite.Sequence(
            *[
                BTMovement.Move(
                    x=point.x,
                    y=point.y,
                    tolerance=move_tolerance,
                    pause_on_combat=pause_on_combat,
                    flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                    ignore_destination_obstacles=(point_index == len(points) - 1),
                    log=False,
                )
                for point_index, point in enumerate(points)
            ],
            BTAgents.TargetNearestNPCXY(
                x=final_point.x,
                y=final_point.y,
                distance=target_distance,
                log=log,
            ),
            BTPlayer.InteractTarget(log=log),
            BTPlayer.Wait(250, log=False),
            BTPlayer.SendDialog(dialog_id=dialog_id, log=log),
            name="MoveTargetInteractAndDialogPath",
        )

    @staticmethod
    def MoveTargetInteractAndAutomaticDialog(
        x: float,
        y: float,
        target_distance: float = Range.Nearby.value,
        button_number: int = 0,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that moves, targets, interacts, and sends an automatic dialog button.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Automatic Dialog
          Purpose: Move to a location, interact with a nearby NPC, and press an automatic dialog button.
          UserDescription: Use this when an interaction flow requires choosing a visible dialog button after traveling.
          Notes: Waits for the dialog state and then sends the requested button index.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTCompositeHelpers._interact_and_automatic_dialog(
            move_tree=BTMovement.Move(
                x=x,
                y=y,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetNearestNPC(distance=target_distance, log=log),
            button_number=button_number,
            log=log,
        )

    @staticmethod
    def MoveTargetInteractAndAutomaticDialogPath(
        pos: PointOrPath,
        button_number: int = 0,
        target_distance: float = Range.Nearby.value,
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that walks a path, targets a nearby NPC at the final point, interacts, and presses an automatic dialog button.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Automatic Dialog Path
          Purpose: Walk through path points and then interact with a nearby NPC using an automatic dialog choice.
          UserDescription: Use this when a visible dialog button selection needs multi-point movement first.
          Notes: Intermediate points only move; targeting, interaction, and automatic dialog happen at the final point.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        points = BTMovement._as_path(pos)
        if not points:
            return BehaviorTree(BehaviorTree.SucceederNode(name="MoveTargetInteractAndAutomaticDialogPathEmptyPath"))
        final_point = points[-1]
        return BTComposite.Sequence(
            *[
                BTMovement.Move(
                    x=point.x,
                    y=point.y,
                    tolerance=move_tolerance,
                    pause_on_combat=pause_on_combat,
                    flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                    ignore_destination_obstacles=(point_index == len(points) - 1),
                    log=False,
                )
                for point_index, point in enumerate(points)
            ],
            BTAgents.TargetNearestNPCXY(
                x=final_point.x,
                y=final_point.y,
                distance=target_distance,
                log=log,
            ),
            BTPlayer.InteractTarget(log=log),
            BTPlayer.Wait(250, log=False),
            BTPlayer.SendAutomaticDialog(button_number=button_number, log=log),
            name="MoveTargetInteractAndAutomaticDialogPath",
        )

    @staticmethod
    def DialogAtXY(
        x: float,
        y: float,
        dialog_id: int | str,
        target_distance: float = 200.0,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that targets the nearest NPC around coordinates, interacts, and sends a dialog id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Dialog At XY
          Purpose: Interact with the nearest NPC around coordinates and send a dialog id.
          UserDescription: Use this when you are already in place and only need to target, interact, and send dialog.
          Notes: This does not include movement.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTComposite.Sequence(
            BTAgents.TargetNearestNPCXY(x=x, y=y, distance=target_distance, log=log),
            BTPlayer.InteractTarget(log=log),
            BTPlayer.Wait(250, log=False),
            BTPlayer.SendDialog(dialog_id=dialog_id, log=log),
            name="DialogAtXY",
        )

    @staticmethod
    def InteractWithGadgetAtXY(
        x: float,
        y: float,
        target_distance: float = 200.0,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that targets the nearest gadget around coordinates and interacts.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Interact With Gadget At XY
          Purpose: Interact with the nearest gadget around coordinates.
          UserDescription: Use this when you are already in place and only need to target and interact with a gadget.
          Notes: This does not include movement.
        """
        from .agents import BTAgents
        from .player import BTPlayer

        return BTComposite.Sequence(
            BTAgents.TargetNearestGadgetXY(x=x, y=y, distance=target_distance, log=log),
            BTPlayer.InteractTarget(log=log),
            BTPlayer.Wait(250, log=False),
            name="InteractWithGadgetAtXY",
        )

    @staticmethod
    def MoveAndExitMap(
        x: float,
        y: float,
        target_map_id: int = 0,
        target_map_name: str = "",
        move_tolerance: float = DEFAULT_MOVE_TOLERANCE,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that moves to coordinates and waits until the requested map loads.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move And Exit Map
          Purpose: Move to an exit point and wait for the target map to load.
          UserDescription: Use this when crossing a portal or zone line should transition into a known map.
          Notes: Accepts either a target map id or a target map name.
        """
        from .map import BTMap
        from .player import BTPlayer

        resolved_map_id = BTMap._resolve_map_id(target_map_id, target_map_name)
        return BTComposite.Sequence(
            BTMovement.Move(
                x=x,
                y=y,
                tolerance=move_tolerance,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                log=log,
            ),
            BTMap.WaitforMapLoad(
                map_id=resolved_map_id,
            ),
            name="MoveAndExitMap",
        )

    @staticmethod
    def MoveAndTargetByModelID(
        modelID_or_encStr: int | str,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that resolves an agent by model id, moves to it, and targets it.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move And Target By Model ID
          Purpose: Resolve an agent by model id, move to its position, and target it.
          UserDescription: Use this when you know the model id of the agent you want to approach and target.
          Notes: Resolves the current agent id dynamically before movement and targeting.
        """
        from .agents import BTAgents

        return BTCompositeHelpers.move_and_target(
            move_tree=BTMovement._move_to_model_id(
                modelID_or_encStr=modelID_or_encStr,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                log=log,
            ),
            target_tree=BTAgents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
        )

    @staticmethod
    def MoveTargetAndInteractByModelID(
        modelID_or_encStr: int | str,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that resolves an agent by model id, moves to it, and interacts.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target And Interact By Model ID
          Purpose: Resolve an agent by model id, move to it, target it, and interact.
          UserDescription: Use this when you want a direct approach-and-interact flow for a known model id.
          Notes: Uses the shared model-id resolver before running the interaction sequence.
        """
        from .agents import BTAgents

        return BTCompositeHelpers.move_target_and_interact(
            move_tree=BTMovement._move_to_model_id(
                modelID_or_encStr=modelID_or_encStr,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            log=log,
        )

    @staticmethod
    def MoveTargetInteractAndDialogByModelID(
        modelID_or_encStr: int | str,
        dialog_id: str | int = 0,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that resolves an agent by model id, moves to it, interacts, and sends a dialog id.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Dialog By Model ID
          Purpose: Resolve an agent by model id, approach it, and send a dialog id after interaction.
          UserDescription: Use this when a known model id requires a move, interaction, and a dialog response.
          Notes: Sends the manual dialog id after the interaction succeeds.
        """
        from .agents import BTAgents

        return BTCompositeHelpers.move_target_interact_and_dialog(
            move_tree=BTMovement._move_to_model_id(
                modelID_or_encStr=modelID_or_encStr,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            dialog_id=dialog_id,
            log=log,
        )

    @staticmethod
    def MoveTargetInteractAndAutomaticDialogByModelID(
        modelID_or_encStr: int | str,
        button_number: int = 0,
        pause_on_combat: bool = True,
        flag_heroes_to_waypoint: bool = False,
        log: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that resolves an agent by model id, moves to it, interacts, and presses an automatic dialog button.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Move Target Interact And Automatic Dialog By Model ID
          Purpose: Resolve an agent by model id, approach it, and send an automatic dialog choice.
          UserDescription: Use this when a known model id requires a move, interaction, and a visible dialog button selection.
          Notes: Uses the automatic dialog routine after the interaction succeeds.
        """
        from .agents import BTAgents

        return BTCompositeHelpers._interact_and_automatic_dialog(
            move_tree=BTMovement._move_to_model_id(
                modelID_or_encStr=modelID_or_encStr,
                pause_on_combat=pause_on_combat,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                log=log,
            ),
            target_tree=BTAgents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            button_number=button_number,
            log=log,
        )

    @staticmethod
    def FaceAndHold(
        position: Vec2f,
        *,
        facing_angle: float | None = None,
        facing_move_position: Vec2f | None = None,
        hold_ms: int = 1000,
        position_tolerance: float = 25.0,
        angle_tolerance: float = 0.08,
        timeout_ms: int = 26_000,
    ) -> BehaviorTree:
        """Reach a recorded cartography point and hold its explicit facing.

        Meta:
            Expose: true
            Audience: advanced
            Display: Face And Hold
            Purpose: Execute angle-facing or collision-facing cartography through one owner.
            UserDescription: Hold a recorded position and direction for the requested duration.
            Notes: Exactly one facing mode is required. Uses direct movement and keybind owners, with bounded execution and reset cleanup.
        """
        import time
        from .keybinds import BTKeybinds

        if (facing_angle is None) == (facing_move_position is None):
            raise ValueError("Supply exactly one facing mode.")
        if hold_ms < 0 or position_tolerance <= 0 or angle_tolerance <= 0 or timeout_ms <= 0:
            raise ValueError("Facing hold requires valid duration, tolerances and timeout.")

        destination = (float(position.x), float(position.y))
        target_angle = float(facing_angle) if facing_angle is not None else 0.0
        duration = max(1000, int(hold_ms)) / 1000.0

        class _FacingHoldNode(BehaviorTree.Node):
            def __init__(self) -> None:
                super().__init__(name="FacingHold")
                self.blackboard: dict[str, Any] = {}
                self.move = BTMovement.MoveDirect(
                    [position], tolerance=position_tolerance, strict_path=True,
                )
                self.turn: BehaviorTree | None = None
                self.turn_key: int | None = None
                self.last_tick: float | None = None
                self.active_elapsed = 0.0
                self.was_paused = False
                self.stable_since: float | None = None
                self.position_reached = False
                self.boundary_dispatched = False
                self.approach_dispatched = False
                self.result: BehaviorTree.NodeState | None = None
                self.map_id: int | None = None

            def _release(self) -> None:
                if self.turn_key is not None:
                    UIManager.Keyup(self.turn_key, 0)
                    self.turn_key = None
                if self.turn is not None:
                    self.turn.reset()
                    self.turn = None
                if self.boundary_dispatched or self.approach_dispatched:
                    current = Player.GetXY()
                    Player.Move(float(current[0]), float(current[1]))
                    self.boundary_dispatched = False
                    self.approach_dispatched = False

            def _finish(self, result: BehaviorTree.NodeState) -> BehaviorTree.NodeState:
                self._release()
                self.move.reset()
                self.result = result
                return result

            def reset(self) -> None:
                self._release()
                self.move.reset()
                self.last_tick = None
                self.active_elapsed = 0.0
                self.was_paused = False
                self.stable_since = None
                self.position_reached = False
                self.result = None
                self.map_id = None
                super().reset()

            def _tick_impl(self) -> BehaviorTree.NodeState:
                if self.result is not None:
                    return self.result
                if not Checks.Map.MapValid():
                    return self._finish(BehaviorTree.NodeState.FAILURE)
                if self.map_id is None:
                    self.map_id = int(Map.GetMapID())
                elif int(Map.GetMapID()) != self.map_id:
                    return self._finish(BehaviorTree.NodeState.FAILURE)
                now = time.monotonic()
                elapsed = 0.0 if self.last_tick is None else max(0.0, now - self.last_tick)
                self.last_tick = now
                paused = bool(self.blackboard.get("COMBAT_ACTIVE", False) or self.blackboard.get("PAUSE_MOVEMENT", False))
                if paused:
                    self.was_paused = True
                    self._release()
                    self.stable_since = None
                    if not self.position_reached:
                        self.move.blackboard = self.blackboard
                        self.move.tick()
                    return BehaviorTree.NodeState.RUNNING
                if not self.was_paused:
                    self.active_elapsed += elapsed
                self.was_paused = False
                if self.active_elapsed * 1000.0 >= timeout_ms:
                    return self._finish(BehaviorTree.NodeState.FAILURE)
                if not self.position_reached:
                    self.move.blackboard = self.blackboard
                    self.approach_dispatched = True
                    result = self.move.tick()
                    if result != BehaviorTree.NodeState.SUCCESS:
                        if result == BehaviorTree.NodeState.FAILURE:
                            return self._finish(result)
                        return BehaviorTree.NodeState.RUNNING
                    self.approach_dispatched = False
                    self.position_reached = True
                current = Player.GetXY()
                if math.hypot(float(current[0]) - destination[0], float(current[1]) - destination[1]) > position_tolerance:
                    self._release()
                    self.move.reset()
                    self.position_reached = False
                    self.stable_since = None
                    return BehaviorTree.NodeState.RUNNING
                if facing_move_position is not None:
                    if not self.boundary_dispatched:
                        Player.Move(float(facing_move_position.x), float(facing_move_position.y))
                        self.boundary_dispatched = True
                        self.stable_since = now
                else:
                    if self.turn is not None:
                        self.turn.blackboard = self.blackboard
                        result = self.turn.tick()
                        if result == BehaviorTree.NodeState.FAILURE:
                            return self._finish(result)
                        if result == BehaviorTree.NodeState.RUNNING:
                            return result
                        self._release()
                    agent_id = int(Player.GetAgentID() or 0)
                    if agent_id <= 0:
                        return self._finish(BehaviorTree.NodeState.FAILURE)
                    angle = float(Agent.GetRotationAngle(agent_id))
                    delta = (target_angle - angle + math.pi) % (2.0 * math.pi) - math.pi
                    if abs(delta) > angle_tolerance:
                        self.stable_since = None
                        self.turn_key = (
                            ControlAction.ControlAction_TurnLeft.value if delta > 0.0
                            else ControlAction.ControlAction_TurnRight.value
                        )
                        self.turn = BTKeybinds.PressKeybind(self.turn_key, duration_ms=40)
                        return BehaviorTree.NodeState.RUNNING
                    if self.stable_since is None:
                        self.stable_since = now
                if self.stable_since is not None and now - self.stable_since >= duration:
                    return self._finish(BehaviorTree.NodeState.SUCCESS)
                return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(_FacingHoldNode())
