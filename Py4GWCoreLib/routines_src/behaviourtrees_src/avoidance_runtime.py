"""Shared game-runtime obstacle collection and incremental navmesh loading.

Geometry remains in local_avoidance.py; this module is used by both BT movement
and opt-in direct Player.Move steering.
"""
from __future__ import annotations

from collections.abc import Callable
import math
from typing import Any

from .local_avoidance import CircularObstacle, Point2D


def _agent_collision_radius(agent_id: int, fallback: float = 48.0) -> float:
    from ...Agent import Agent
    width, _ = Agent.GetModelScale1(agent_id)
    width = abs(float(width or 0.0))
    if not math.isfinite(width) or width <= 1.0 or width >= 500.0:
        return float(fallback)
    return max(32.0, min(160.0, width * 0.5))

def collect_avoidance_obstacles(
    current_pos: Point2D,
    *,
    scan_distance: float,
    clearance: float,
    avoid_gadgets: bool = True,
    ignore_obstacle: Callable[[int, Point2D, bool], bool] | None = None,
) -> list[CircularObstacle]:
    """Collect nearby collision candidates using the existing BT rules."""
    from ...Agent import Agent
    from ...AgentArray import AgentArray
    from ...Player import Player
    from ...enums_src.GameData_enums import Allegiance
    from ..Party import Party as PartyRoutines

    player_id = int(Player.GetAgentID() or 0)
    player_agent = Agent.GetAgentByID(player_id)
    if player_id <= 0 or player_agent is None:
        return []
    player_zplane = int(player_agent.pos.zplane)
    player_radius = _agent_collision_radius(player_id)
    scan_distance_sq = scan_distance * scan_distance
    safety_gap = max(0.0, float(clearance))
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
        if ignore_obstacle is not None and ignore_obstacle(agent_id, obstacle_pos, bool(agent.is_living_type)):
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


def advance_avoidance_navmesh(generator: Any | None) -> tuple[Any | None, Any | None, bool]:
    """Advance the existing AutoPathing loader by one tick.

    Return (mesh, generator, loading). Callers keep their own generator state.
    """
    from ...Pathing import AutoPathing

    pathing = AutoPathing()
    mesh = pathing.get_navmesh()
    if mesh is not None:
        return mesh, None, False
    if generator is None:
        generator = pathing.load_pathing_maps()
    try:
        next(generator)
    except StopIteration:
        return pathing.get_navmesh(), None, False
    return pathing.get_navmesh(), generator, True
