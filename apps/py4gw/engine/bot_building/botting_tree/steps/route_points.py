"""Turning a list of map points into bot steps, so a restarted bot resumes at the right point."""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range

PathPoint = Vec2f | tuple[float, float] | tuple[int, int]
Step = tuple[str, Callable[[], BehaviorTree]]


def on_any_map(name: str, map_ids: Sequence[int]) -> BehaviorTree:
    """Succeeds when the party is on one of these maps."""
    return BT.Selector(name=name, children=[BT.IsCurrentMap(map_id=map_id, log=False) for map_id in map_ids])


def map_guarded_point(
    name: str, map_id: int, child: BehaviorTree, skip_if_in_maps: Sequence[int] = ()
) -> BehaviorTree:
    """Run one step on its own map, or count it as done when a later map is already loaded."""
    on_map = BT.Sequence(name=f"{name} - Active Map", children=[BT.IsCurrentMap(map_id=map_id, log=False), child])
    if not skip_if_in_maps:
        return on_map
    return BT.Selector(name=name, children=[on_map, on_any_map(f"{name} - Already Passed", skip_if_in_maps)])


def clear_point(
    point: PathPoint,
    name: str,
    *,
    clear_area_radius: float = Range.Spirit.value,
    pause_on_combat: bool | None = None,
    move_tolerance: float = 500.0,
) -> BehaviorTree:
    """Walk to one point and kill everything around it."""
    return BT.VanquishNode(
        [point],
        name=name,
        clear_area_radius=clear_area_radius,
        pause_on_combat=pause_on_combat,
        move_tolerance=move_tolerance,
        log=False,
    )


def point_steps(
    prefix: str,
    map_id: int,
    points: Sequence[PathPoint],
    build: Callable[[PathPoint, str], BehaviorTree] = clear_point,
    *,
    skip_if_in_maps: Sequence[int] = (),
    first_number: int = 1,
) -> list[Step]:
    """One named step per point. ``build(point, name)`` makes the step; by default it clears the point."""

    def _step(point: PathPoint, name: str) -> Step:
        return name, lambda: map_guarded_point(name, map_id, build(point, name), skip_if_in_maps)

    return [_step(point, f"{prefix} - Point {number:02d}") for number, point in enumerate(points, start=first_number)]


def is_holding_bundle() -> bool:
    try:
        return bool(Agent.IsHoldingItem(Player.GetAgentID()))
    except Exception:
        return False


def is_core_shrine_resume(node: BehaviorTree.Node) -> bool:
    """True when the bot is resuming because the party was sent back to a shrine."""
    return str(node.blackboard.get("planner_restart_reason", "") or "") == "shrine"
