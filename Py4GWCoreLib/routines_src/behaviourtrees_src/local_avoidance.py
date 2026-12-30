"""Pure geometry helpers for BT real-time local obstacle avoidance.

The global route remains owned by :mod:`Py4GWCoreLib.Pathing`.  This module
only selects a short-lived steering point around dynamic circular obstacles.
It deliberately has no game-runtime imports so the geometry can be tested
offline.

Two kinds of circle are handled.  An ordinary obstacle is a body to step past
(an agent or a gadget): when no detour exists the mover may push on.  A hazard
is an area to stay out of (a trap, a damage field): it is bypassed on a ring
around its centre, left by the shortest way when the player is already inside,
and never walked through.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from collections.abc import Callable, Sequence


Point2D = tuple[float, float]
WalkableCheck = Callable[[Point2D, Point2D], bool]

# Bearings, measured at the hazard centre from the route direction, of the
# ring points tried around a hazard.  90 is the plain sideways bypass; the
# larger ones reach the ring from a player already close to the hazard.
_HAZARD_RING_ANGLES: tuple[float, ...] = (90.0, 110.0, 130.0, 150.0, 70.0, 50.0)


@dataclass(frozen=True, slots=True)
class CircularObstacle:
    """A dynamic obstacle represented by its collision centre and radius.

    radius is how close the player's centre may come.  hazard marks an area
    to stay out of rather than a body to step past.  detour=False on a hazard
    means never go around it: wait until it is gone.
    """

    agent_id: int
    position: Point2D
    radius: float
    hazard: bool = False
    detour: bool = True


@dataclass(frozen=True, slots=True)
class AvoidanceDecision:
    """A temporary steering target selected around the first blocker."""

    blocker_id: int
    target: Point2D
    side: int
    clearance: float


def _distance_to_segment(point: Point2D, start: Point2D, end: Point2D) -> tuple[float, float]:
    """Return distance to a segment and the clamped projection ratio."""

    segment_x = end[0] - start[0]
    segment_y = end[1] - start[1]
    segment_length_sq = segment_x * segment_x + segment_y * segment_y
    if segment_length_sq <= 1e-9:
        return math.dist(point, start), 0.0

    relative_x = point[0] - start[0]
    relative_y = point[1] - start[1]
    projection = (relative_x * segment_x + relative_y * segment_y) / segment_length_sq
    projection = max(0.0, min(1.0, projection))
    nearest = (
        start[0] + segment_x * projection,
        start[1] + segment_y * projection,
    )
    return math.dist(point, nearest), projection


def segment_clearance(start: Point2D, end: Point2D, obstacles: Sequence[CircularObstacle]) -> float:
    """Return the smallest free distance between a segment and all obstacles."""

    if not obstacles:
        return float("inf")

    clearance = float("inf")
    for obstacle in obstacles:
        distance, _ = _distance_to_segment(obstacle.position, start, end)
        clearance = min(clearance, distance - max(0.0, float(obstacle.radius)))
    return clearance


def find_first_blocker(
    start: Point2D,
    target: Point2D,
    obstacles: Sequence[CircularObstacle],
    *,
    lookahead: float,
) -> CircularObstacle | None:
    """Find the earliest obstacle intersecting the forward lookahead segment.

    A hazard is seen once its edge, not its centre, is within the lookahead.
    """

    target_x = target[0] - start[0]
    target_y = target[1] - start[1]
    target_distance = math.hypot(target_x, target_y)
    if target_distance <= 1e-6:
        return None

    direction_x = target_x / target_distance
    direction_y = target_y / target_distance
    base_lookahead = max(1.0, float(lookahead))

    first: CircularObstacle | None = None
    first_along = float("inf")
    for obstacle in obstacles:
        radius = max(0.0, float(obstacle.radius))
        probe_distance = min(
            target_distance,
            base_lookahead + (radius if obstacle.hazard else 0.0),
        )
        probe_end = (
            start[0] + direction_x * probe_distance,
            start[1] + direction_y * probe_distance,
        )
        distance, projection = _distance_to_segment(obstacle.position, start, probe_end)
        if projection <= 1e-4:
            continue
        if distance >= radius:
            continue
        along = projection * probe_distance
        if along < first_along:
            first = obstacle
            first_along = along
    return first


def _hazard_bypass_target(
    start: Point2D,
    target: Point2D,
    blocker: CircularObstacle,
    obstacles: Sequence[CircularObstacle],
    *,
    ring_margin: float,
    preferred_side: int,
    is_walkable: WalkableCheck | None,
) -> AvoidanceDecision | None:
    """Choose a point on a ring around a hazard's centre.

    Inside the hazard, the point straight out from the centre is used.
    Otherwise a ring point is accepted only when the way to it stays out of
    every hazard; a point from which the way on to the target is clear wins.
    """

    delta_x = target[0] - start[0]
    delta_y = target[1] - start[1]
    target_distance = math.hypot(delta_x, delta_y)
    if target_distance <= 1e-6:
        return None
    unit_x = delta_x / target_distance
    unit_y = delta_y / target_distance

    centre_x, centre_y = blocker.position
    hazard_radius = max(0.0, float(blocker.radius))
    ring = hazard_radius + max(1.0, float(ring_margin))

    away_x = start[0] - centre_x
    away_y = start[1] - centre_y
    away_length = math.hypot(away_x, away_y)
    if away_length < hazard_radius:
        if away_length <= 1.0:
            away_x, away_y, away_length = -unit_y, unit_x, 1.0
        exit_point = (
            centre_x + away_x / away_length * ring,
            centre_y + away_y / away_length * ring,
        )
        if is_walkable is not None and not is_walkable(start, exit_point):
            return None
        cross = unit_x * (exit_point[1] - centre_y) - unit_y * (exit_point[0] - centre_x)
        return AvoidanceDecision(
            blocker_id=int(blocker.agent_id),
            target=exit_point,
            side=1 if cross >= 0.0 else -1,
            clearance=ring - hazard_radius,
        )

    # A hazard the player already stands in cannot be cleared by any segment
    # from here; leaving it is the job of the walk forward, not of this check.
    hazards = [
        obstacle
        for obstacle in obstacles
        if obstacle.hazard and math.dist(start, obstacle.position) >= max(0.0, float(obstacle.radius))
    ]

    stable_side = 1 if preferred_side > 0 else -1 if preferred_side < 0 else 0
    best: tuple[float, AvoidanceDecision] | None = None
    for side in (1, -1):
        for angle_degrees in _HAZARD_RING_ANGLES:
            angle = math.radians(angle_degrees * side)
            ring_x = unit_x * math.cos(angle) - unit_y * math.sin(angle)
            ring_y = unit_x * math.sin(angle) + unit_y * math.cos(angle)
            candidate = (centre_x + ring_x * ring, centre_y + ring_y * ring)

            if is_walkable is not None and not is_walkable(start, candidate):
                continue
            approach_clearance = segment_clearance(start, candidate, hazards)
            if approach_clearance < 0.0:
                continue

            onward_clear = segment_clearance(candidate, target, hazards) >= 0.0
            progress = (candidate[0] - start[0]) * unit_x + (candidate[1] - start[1]) * unit_y
            travel = math.dist(start, candidate)
            score = (100000.0 if onward_clear else 0.0) + progress * 10.0 - travel
            if stable_side and side == stable_side:
                score += 250.0
            if best is None or score > best[0]:
                best = (
                    score,
                    AvoidanceDecision(
                        blocker_id=int(blocker.agent_id),
                        target=candidate,
                        side=side,
                        clearance=approach_clearance,
                    ),
                )

    return best[1] if best is not None else None


def choose_avoidance_target(
    start: Point2D,
    target: Point2D,
    obstacles: Sequence[CircularObstacle],
    *,
    lookahead: float = 500.0,
    steering_distance: float = 400.0,
    preferred_side: int = 0,
    is_walkable: WalkableCheck | None = None,
    ring_margin: float = 80.0,
) -> AvoidanceDecision | None:
    """Choose a safe temporary target around a blocker in the desired corridor.

    Candidate headings remain forward-facing.  The score favours progress,
    clearance, small angular changes, and the previously selected side so the
    mover does not oscillate left/right while passing an agent.  A hazard
    blocker is bypassed on a ring ring_margin outside its radius instead, and
    one with detour=False gets no target at all.
    """

    blocker = find_first_blocker(start, target, obstacles, lookahead=lookahead)
    if blocker is None:
        return None
    if blocker.hazard:
        if not blocker.detour:
            return None
        return _hazard_bypass_target(
            start,
            target,
            blocker,
            obstacles,
            ring_margin=ring_margin,
            preferred_side=preferred_side,
            is_walkable=is_walkable,
        )

    delta_x = target[0] - start[0]
    delta_y = target[1] - start[1]
    target_distance = math.hypot(delta_x, delta_y)
    if target_distance <= 1e-6:
        return None

    direction_angle = math.atan2(delta_y, delta_x)
    step = min(target_distance, max(150.0, float(steering_distance)))

    stable_side = 1 if preferred_side > 0 else -1 if preferred_side < 0 else 0
    if stable_side:
        sides = (stable_side, -stable_side)
    else:
        sides = (1, -1)

    candidates: list[tuple[float, AvoidanceDecision]] = []
    for angle_degrees in (25.0, 40.0, 55.0, 70.0):
        for side in sides:
            angle = direction_angle + math.radians(angle_degrees * side)
            candidate = (
                start[0] + math.cos(angle) * step,
                start[1] + math.sin(angle) * step,
            )
            if is_walkable is not None and not is_walkable(start, candidate):
                continue

            clearance = segment_clearance(start, candidate, obstacles)
            if clearance < 0.0:
                # If we are already inside the blocker's collision circle, a
                # straight segment starts in collision by definition. Without
                # this recovery case every steering candidate is rejected and
                # BT.Move repeatedly issues its original blocked waypoint.
                blocker_start_distance = math.dist(start, blocker.position)
                blocker_end_distance = math.dist(candidate, blocker.position)
                already_overlapping = blocker_start_distance < blocker.radius
                moving_outward = blocker_end_distance > blocker_start_distance + 30.0
                other_clearance = segment_clearance(
                    start, candidate,
                    [obstacle for obstacle in obstacles if obstacle.agent_id != blocker.agent_id],
                )
                if not (already_overlapping and moving_outward and other_clearance >= 0.0):
                    continue
                clearance = min(0.0, blocker_end_distance - blocker.radius)

            progress = (
                (candidate[0] - start[0]) * (delta_x / target_distance)
                + (candidate[1] - start[1]) * (delta_y / target_distance)
            )
            side_bonus = 80.0 if stable_side and side == stable_side else 0.0
            score = progress + min(clearance, 300.0) * 1.5 - angle_degrees * 1.5 + side_bonus
            candidates.append(
                (
                    score,
                    AvoidanceDecision(
                        blocker_id=int(blocker.agent_id),
                        target=candidate,
                        side=side,
                        clearance=clearance,
                    ),
                )
            )

    if not candidates:
        return None
    return max(candidates, key=lambda candidate: candidate[0])[1]
