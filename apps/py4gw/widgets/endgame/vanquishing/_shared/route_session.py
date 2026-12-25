"""Reading recorded routes and keeping session totals."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Timer import FormatTime
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree


class SessionStats:
    def __init__(self) -> None:
        self.started_at = 0.0
        self.current_run_started_at = 0.0
        self.runs_attempted = 0
        self.runs_completed = 0
        self.runs_failed = 0
        self.run_times: list[float] = []

    def start_run(self) -> None:
        if self.current_run_started_at > 0.0:
            return
        now = time.monotonic()
        if self.started_at <= 0.0:
            self.started_at = now
        self.current_run_started_at = now
        self.runs_attempted += 1

    def complete_run(self) -> float:
        duration = self.current_run_time()
        if self.current_run_started_at > 0.0:
            self.runs_completed += 1
            self.run_times.append(duration)
        self.current_run_started_at = 0.0
        return duration

    def fail_run(self) -> float:
        duration = self.current_run_time()
        if self.current_run_started_at > 0.0:
            self.runs_failed += 1
        self.current_run_started_at = 0.0
        return duration

    def current_run_time(self) -> float:
        if self.current_run_started_at <= 0.0:
            return 0.0
        return time.monotonic() - self.current_run_started_at

    def total_time(self) -> float:
        if self.started_at <= 0.0:
            return 0.0
        return time.monotonic() - self.started_at


def condition(name: str, condition_fn: Callable[[], bool]) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name=name,
            condition_fn=condition_fn,
        )
    )


def action(name: str, action_fn: Callable[[], BehaviorTree.NodeState]) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=name,
            action_fn=action_fn,
        )
    )


def integer(value: object, field_name: str) -> int:
    if not isinstance(value, (int, float, str)):
        raise ValueError(f'{field_name} must be an integer-compatible value, got {value!r}.')
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{field_name} must be an integer-compatible value, got {value!r}.') from error


def dialog_id(value: object) -> int | str:
    if isinstance(value, (int, str)):
        return value
    raise ValueError(f'dialog must be an int or string, got {value!r}.')


def follow_model_parameters(value: object) -> tuple[int | str, float, int]:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError(f'followmodel must contain model, range and timeout, got {value!r}.')

    model_id = value[0]
    follow_range = value[1]
    timeout_ms = value[2]
    if not isinstance(model_id, (int, str)):
        raise ValueError(f'followmodel model must be an int or string, got {model_id!r}.')
    if not isinstance(follow_range, (int, float)):
        raise ValueError(f'followmodel range must be numeric, got {follow_range!r}.')
    return model_id, float(follow_range), integer(timeout_ms, 'followmodel timeout')


def iter_segment_items(segment: object) -> list[tuple[str, object]]:
    if isinstance(segment, Mapping):
        return [(str(key), value) for key, value in segment.items()]
    if isinstance(segment, list):
        items: list[tuple[str, object]] = []
        for entry in segment:
            if not isinstance(entry, tuple) or len(entry) != 2:
                raise ValueError(f'Invalid tuple-list map segment: {entry!r}.')
            items.append((str(entry[0]), entry[1]))
        return items
    raise ValueError(f'Invalid structured map segment: {segment!r}.')


def is_coordinate(value: object) -> bool:
    return (
        isinstance(value, (tuple, list))
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def is_plain_path(path: Sequence[object]) -> bool:
    return bool(path) and all(is_coordinate(point) for point in path)


def coordinate(value: object, field_name: str) -> tuple[float, float]:
    if not isinstance(value, (tuple, list)) or len(value) < 2:
        raise ValueError(f'{field_name} must be a coordinate, got {value!r}.')

    x = value[0]
    y = value[1]
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        raise ValueError(f'{field_name} must contain numeric coordinates, got {value!r}.')
    return float(x), float(y)


def coordinate_path(value: object, field_name: str) -> list[tuple[float, float]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f'{field_name} must be a coordinate path, got {value!r}.')
    return [coordinate(point, f'{field_name}[{index}]') for index, point in enumerate(value)]


def route_attribute(module: object, name: str, suffix: str = '') -> object:
    """A route file's `<name><suffix>`, also when its letters differ in case.

    The attribute does not always match the file name: `SlaversExileSelvetarm.py`
    defines `SlaversExileSelveTarm`. An exact miss falls back to a
    case-insensitive scan, which keeps the route usable instead of loading an
    empty path.
    """
    wanted = f'{name}{suffix}'
    value = getattr(module, wanted, None)
    if value is not None:
        return value

    lowered = wanted.lower()
    for attribute in dir(module):
        if attribute.lower() == lowered:
            return getattr(module, attribute)
    return None


def load_transit_data(module: object, name: str) -> tuple[tuple[int, ...], tuple[list[object], ...]]:
    """The ids and paths of the maps between the outpost and the goal."""
    ids = route_attribute(module, name, '_ids')
    if not isinstance(ids, Mapping):
        ids = {}

    transit_ids: list[int] = []
    transit_paths: list[list[object]] = []

    index = 1
    while True:
        id_key = 'transit_id' if index == 1 else f'transit_id{index}'
        path_suffix = '_transit_path' if index == 1 else f'_transit_path{index}'
        transit_id = int(ids.get(id_key, 0) or 0)
        transit_path = route_attribute(module, name, path_suffix)

        if transit_id <= 0 and transit_path is None:
            break

        transit_ids.append(transit_id)
        transit_paths.append(list(transit_path or ()))
        index += 1

    return tuple(transit_ids), tuple(transit_paths)


def isolation_enabled(tree: BottingTree | None) -> bool:
    """Whether the botting tree isolates this account from the wider group.

    Mirrors the `Account Isolation` checkbox of the botting tree UI. While it is
    on, the shared-memory gate only delivers messages between accounts that share
    a party or an isolation group, so a party that does not exist yet cannot be
    formed over the bus.
    """
    if tree is None:
        return False
    try:
        return bool(tree.IsIsolationEnabled())
    except Exception:
        return False


def format_time(seconds: float) -> str:
    return FormatTime(max(0, seconds) * 1000, 'hh:mm:ss')


def draw_session(stats: SessionStats) -> None:
    PyImGui.text(f'Current run: {format_time(stats.current_run_time())}')
    PyImGui.text(f'Session: {format_time(stats.total_time())}')
    PyImGui.text(f'Runs: {stats.runs_completed} completed / {stats.runs_attempted} attempted')
    if stats.runs_failed:
        PyImGui.text(f'Incomplete paths: {stats.runs_failed}')
    if stats.run_times:
        average = sum(stats.run_times) / len(stats.run_times)
        PyImGui.text(f'Best: {format_time(min(stats.run_times))}')
        PyImGui.text(f'Average: {format_time(average)}')
        PyImGui.text(f'Worst: {format_time(max(stats.run_times))}')
