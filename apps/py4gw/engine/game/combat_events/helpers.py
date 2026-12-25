"""Combat-event state built from the native ``agent_events`` listener.

The native listener copies the server's per-agent packets into a ring buffer and
does nothing else. Once per frame ``_update`` (registered by
``CombatEvents.Enable``) drains that buffer, folds every event into per-agent
state and fires the triggers registered for that event type. Queries read the
state; they never re-scan the event history.

Every event keeps the native capture timestamp (``PySystem.get_tick_count64``
clock), so timing math stays exact even though state is updated once per frame.
"""

from __future__ import annotations

from collections import deque
from typing import Callable
from typing import Deque
from typing import Dict
from typing import List
from typing import NamedTuple
from typing import Optional
from typing import Set
from typing import Tuple

import PyAgentEvents
import PySystem

from py4gw.engine.game_data.event_enums import EventType

EventTuple = Tuple[int, int, int, int, int, float]
Trigger = Callable[..., None]


class CastInfo(NamedTuple):
    """An agent's current cast as reported by the server packets."""

    skill_id: int
    target_id: int
    start_ms: int
    # 0 when no cast-time packet preceded this cast.
    duration_ms: int


_HISTORY_SIZE = 2000
_CAST_MAX_AGE_MS = 30_000
_ATTACK_MAX_AGE_MS = 10_000
_LOG_SOURCE = "CombatEvents"

_CAST_START_TYPES = (EventType.SKILL_ACTIVATED, EventType.ATTACK_SKILL_ACTIVATED)
_CAST_END_TYPES = (
    EventType.SKILL_FINISHED,
    EventType.ATTACK_SKILL_FINISHED,
    EventType.SKILL_STOPPED,
    EventType.ATTACK_SKILL_STOPPED,
    EventType.INTERRUPTED,
)
_ATTACK_START_TYPES = (EventType.ATTACK_STARTED, EventType.ATTACK_SKILL_ACTIVATED)
_ATTACK_END_TYPES = (
    EventType.ATTACK_STOPPED,
    EventType.MELEE_ATTACK_FINISHED,
    EventType.ATTACK_SKILL_FINISHED,
    EventType.ATTACK_SKILL_STOPPED,
)
_PENDING_SKILL_TYPES = (
    EventType.SKILL_ACTIVATED,
    EventType.ATTACK_SKILL_ACTIVATED,
    EventType.SKILL_ACTIVATE_PACKET,
)
_DAMAGE_TYPES = (EventType.DAMAGE, EventType.CRITICAL, EventType.ARMOR_IGNORING)


# --- State -------------------------------------------------------------------

_events: Deque[EventTuple] = deque(maxlen=_HISTORY_SIZE)
_casts: Dict[int, CastInfo] = {}
# The cast-time packet arrives before the activation it belongs to (same order
# GWToolbox's SkillMonitorWidget relies on); it waits here for that activation.
_pending_cast_ms: Dict[int, int] = {}
_attacks: Dict[int, Tuple[int, int]] = {}  # agent -> (target_id, start_ms)
_knockdowns: Dict[int, Tuple[int, int]] = {}  # agent -> (start_ms, duration_ms)
_disabled: Set[int] = set()
_stances: Dict[int, Tuple[int, int, int]] = {}  # agent -> (skill_id, start_ms, end_ms)
# agent -> {skill_id: (start_ms, duration_ms, end_ms, is_estimated)}
_recharges: Dict[int, Dict[int, Tuple[int, int, int, bool]]] = {}
_tracked_agents: Set[int] = set()  # agents the server sends real recharge packets for
_observed: Dict[int, Set[int]] = {}  # agent -> skill ids seen in use
_last_skill: Dict[int, int] = {}  # agent -> most recent activated skill

_triggers: Dict[str, Dict[int, Trigger]] = {}
_next_handle = 1
_active = False
_map_ready = False
_map_cls = None  # py4gw.engine.game.Map.Map, imported on first drain (Map imports Agent).
_drain_failed = False  # logged once per failure streak


def _get_tick_count() -> int:
    """Current time on the same clock the native listener stamps events with."""
    return int(PySystem.get_tick_count64())


def _set_active(is_active: bool) -> None:
    global _active, _map_ready
    _active = is_active
    if not is_active:
        _reset_state()
        _map_ready = False


def _is_active() -> bool:
    return _active


def _reset_state() -> None:
    """Forget everything tied to agent ids; ids are reused after a map change."""
    _events.clear()
    _casts.clear()
    _pending_cast_ms.clear()
    _attacks.clear()
    _knockdowns.clear()
    _disabled.clear()
    _stances.clear()
    _recharges.clear()
    _tracked_agents.clear()
    _observed.clear()
    _last_skill.clear()


# --- Triggers ----------------------------------------------------------------

def _add_trigger(event_name: str, callback: Trigger) -> int:
    global _next_handle
    handle = _next_handle
    _next_handle += 1
    _triggers.setdefault(event_name, {})[handle] = callback
    return handle


def _remove_trigger(handle: int) -> bool:
    for callbacks in _triggers.values():
        if callbacks.pop(handle, None) is not None:
            return True
    return False


def _clear_triggers() -> None:
    _triggers.clear()


def _fire(event_name: str, *args: object) -> None:
    callbacks = _triggers.get(event_name)
    if not callbacks:
        return
    for handle, callback in list(callbacks.items()):
        try:
            callback(*args)
        except Exception as exc:
            PySystem.Console.Log(
                _LOG_SOURCE,
                f"Trigger {handle} for '{event_name}' raised: {exc!r}",
                PySystem.Console.MessageType.Error,
            )


# --- Per-frame drain ---------------------------------------------------------

def _update() -> None:
    """Drain the native buffer into state; called once per frame by PyCallback."""
    global _map_ready, _map_cls, _drain_failed
    if not _active:
        return

    if _map_cls is None:
        from ..Map import Map

        _map_cls = Map
    if not _map_cls.IsMapReady():
        if _map_ready:
            _reset_state()
            _map_ready = False
        PyAgentEvents.get_and_clear_events()
        return
    if not _map_ready:
        _reset_state()
        _map_ready = True

    try:
        events = PyAgentEvents.get_and_clear_events()
    except Exception as exc:
        # Drop the state so every consumer falls back to its non-event path
        # until the buffer can be read again.
        _reset_state()
        if not _drain_failed:
            _drain_failed = True
            PySystem.Console.Log(
                _LOG_SOURCE,
                f"Reading the agent_events buffer failed, combat state cleared: {exc!r}",
                PySystem.Console.MessageType.Error,
            )
        return
    _drain_failed = False

    for event in events:
        try:
            _process_event(
                int(event.timestamp),
                int(event.event_type),
                int(event.agent_id),
                int(event.value),
                int(event.target_id),
                float(event.float_value),
            )
        except Exception as exc:
            PySystem.Console.Log(
                _LOG_SOURCE,
                f"Failed to process event {event!r}: {exc!r}",
                PySystem.Console.MessageType.Error,
            )
    _cleanup_expired_stances()


def _process_event(ts: int, etype: int, agent: int, val: int, target: int, fval: float) -> None:
    _events.append((ts, etype, agent, val, target, fval))

    if etype in _PENDING_SKILL_TYPES and val > 0:
        _last_skill[agent] = val

    if etype in _CAST_START_TYPES:
        _observe_skill(agent, val)
        _casts[agent] = CastInfo(val, target, ts, _pending_cast_ms.pop(agent, 0))
        if etype == EventType.ATTACK_SKILL_ACTIVATED:
            _attacks[agent] = (target, ts)
        _check_stance(ts, agent, val)
        _create_estimated_recharge(ts, agent, val)
        _fire("skill_activated", agent, val, target, ts)
    elif etype == EventType.INSTANT_SKILL_ACTIVATED:
        _observe_skill(agent, val)
        _pending_cast_ms.pop(agent, None)
        _create_estimated_recharge(ts, agent, val)
        _fire("skill_activated", agent, val, target, ts)
    elif etype == EventType.CASTTIME:
        _pending_cast_ms[agent] = int(fval * 1000)
    elif etype in _CAST_END_TYPES:
        _casts.pop(agent, None)
        if etype in _ATTACK_END_TYPES:
            _attacks.pop(agent, None)
        skill_id = val or _last_skill.get(agent, 0)
        if etype in (EventType.SKILL_FINISHED, EventType.ATTACK_SKILL_FINISHED):
            _fire("skill_finished", agent, skill_id, ts)
        elif etype == EventType.INTERRUPTED:
            _fire("skill_interrupted", agent, skill_id, ts)
    elif etype == EventType.ATTACK_STARTED:
        _attacks[agent] = (target, ts)
        _fire("attack_started", agent, target, ts)
    elif etype in _ATTACK_END_TYPES:
        _attacks.pop(agent, None)
    elif etype == EventType.DISABLED:
        was_disabled = agent in _disabled
        if val == 1:
            _disabled.add(agent)
        else:
            _disabled.discard(agent)
            if was_disabled:
                _fire("aftercast_ended", agent, ts)
    elif etype == EventType.KNOCKED_DOWN:
        _knockdowns[agent] = (ts, int(fval * 1000))
        _fire("knockdown", agent, fval, ts)
    elif etype in _DAMAGE_TYPES:
        # agent = receiver, target = dealer; the packet carries no skill id.
        _fire("damage", agent, target, fval, _last_skill.get(target, 0), ts)
    elif etype == EventType.HEALING:
        _fire("healing", agent, target, fval, _last_skill.get(target, 0), ts)
    elif etype == EventType.EFFECT_RENEWED:
        _fire("effect_renewed", agent, val, ts)
    elif etype == EventType.SKILL_RECHARGE:
        recharge_ms = int(fval * 1000)
        _recharges.setdefault(agent, {})[val] = (ts, recharge_ms, ts + recharge_ms, False)
        _tracked_agents.add(agent)
        _fire("skill_recharge_started", agent, val, recharge_ms, ts)
    elif etype == EventType.SKILL_RECHARGED:
        _recharges.get(agent, {}).pop(val, None)
        _fire("skill_recharged", agent, val, ts)


def _observe_skill(agent: int, skill_id: int) -> None:
    if skill_id > 0:
        _observed.setdefault(agent, set()).add(skill_id)


def _check_stance(ts: int, agent: int, skill_id: int) -> None:
    if skill_id <= 0:
        return
    from ..Skill import Skill

    skill_type, _ = Skill.GetType(skill_id)
    if skill_type != 3:
        return
    dur_0, dur_15 = Skill.Attribute.GetDuration(skill_id)
    dur_0 = dur_0 if dur_0 > 0 else 0
    dur_15 = dur_15 if dur_15 > dur_0 else dur_0
    duration = (dur_0 + (dur_15 - dur_0) * 0.4) * 0.8 if dur_15 > dur_0 else (dur_0 or 5.0)
    _stances[agent] = (skill_id, ts, ts + int(duration * 1000))


def _create_estimated_recharge(ts: int, agent: int, skill_id: int) -> None:
    if skill_id <= 0 or agent in _tracked_agents:
        return
    from ..Skill import Skill

    base_recharge = Skill.Data.GetRecharge(skill_id)
    if base_recharge <= 0:
        return
    recharge_ms = int(base_recharge * 1000)
    _recharges.setdefault(agent, {})[skill_id] = (ts, recharge_ms, ts + recharge_ms, True)
    _fire("skill_recharge_started", agent, skill_id, recharge_ms, ts)


def _cleanup_expired_stances() -> None:
    now = _get_tick_count()
    for agent_id in [aid for aid, (_, _, end) in _stances.items() if now >= end]:
        del _stances[agent_id]


# --- Queries -----------------------------------------------------------------

def _find_cast(agent_id: int) -> Optional[CastInfo]:
    if not _active:
        return None
    cast = _casts.get(agent_id)
    if cast is None:
        return None
    elapsed = _get_tick_count() - cast.start_ms
    if elapsed > _CAST_MAX_AGE_MS:
        return None
    if cast.duration_ms > 0 and elapsed > cast.duration_ms:
        return None
    return cast


def _is_casting(agent_id: int) -> bool:
    return _find_cast(agent_id) is not None


def _casting_skill_id(agent_id: int) -> int:
    cast = _find_cast(agent_id)
    return cast.skill_id if cast else 0


def _casting_target_id(agent_id: int) -> int:
    cast = _find_cast(agent_id)
    return cast.target_id if cast else 0


def _cast_progress(agent_id: int) -> float:
    cast = _find_cast(agent_id)
    if not cast:
        return -1.0
    if cast.duration_ms <= 0:
        return 1.0
    return min((_get_tick_count() - cast.start_ms) / cast.duration_ms, 1.0)


def _get_remaining_cast_time(agent_id: int) -> int:
    cast = _find_cast(agent_id)
    if not cast or cast.duration_ms <= 0:
        return 0
    return max(0, cast.duration_ms - (_get_tick_count() - cast.start_ms))


def _find_attack(agent_id: int) -> Optional[int]:
    if not _active:
        return None
    attack = _attacks.get(agent_id)
    if attack is None:
        return None
    target_id, start_ms = attack
    if _get_tick_count() - start_ms > _ATTACK_MAX_AGE_MS:
        return None
    return target_id


def _is_attacking(agent_id: int) -> bool:
    return _find_attack(agent_id) is not None


def _attack_target(agent_id: int) -> int:
    return _find_attack(agent_id) or 0


def _is_disabled(agent_id: int) -> bool:
    return _active and agent_id in _disabled


def _find_knockdown(agent_id: int) -> Optional[Tuple[int, int]]:
    if not _active:
        return None
    knockdown = _knockdowns.get(agent_id)
    if knockdown is None:
        return None
    start_ms, duration_ms = knockdown
    if _get_tick_count() - start_ms >= duration_ms:
        return None
    return knockdown


def _is_knocked_down(agent_id: int) -> bool:
    return _find_knockdown(agent_id) is not None


def _get_knockdown_time_remaining(agent_id: int) -> int:
    knockdown = _find_knockdown(agent_id)
    if not knockdown:
        return 0
    start_ms, duration_ms = knockdown
    return max(0, duration_ms - (_get_tick_count() - start_ms))


def _can_act(agent_id: int) -> bool:
    if _is_knocked_down(agent_id):
        return False
    if _is_casting(agent_id):
        return False
    if _is_disabled(agent_id):
        return _is_attacking(agent_id)
    return True


def _get_remaining_recharge_time(agent_id: int, skill_id: int) -> int:
    if not _active:
        return 0
    data = _recharges.get(agent_id, {}).get(skill_id)
    if data is None:
        return 0
    return max(0, data[2] - _get_tick_count())


def _is_skill_on_cooldown(agent_id: int, skill_id: int) -> bool:
    return _get_remaining_recharge_time(agent_id, skill_id) > 0


def _get_skills_on_cooldown(agent_id: int) -> List[Tuple[int, int, bool]]:
    """(skill_id, remaining_ms, is_estimated) for every skill still recharging."""
    if not _active:
        return []
    now = _get_tick_count()
    return [
        (skill_id, end - now, is_estimated)
        for skill_id, (_, _, end, is_estimated) in _recharges.get(agent_id, {}).items()
        if now < end
    ]


def _is_cooldown_estimated(agent_id: int, skill_id: int) -> bool:
    if not _active:
        return False
    data = _recharges.get(agent_id, {}).get(skill_id)
    return bool(data and data[3])


def _get_observed_skillbar(agent_id: int) -> Set[int]:
    if not _active:
        return set()
    return set(_observed.get(agent_id, set()))


def _has_stance(agent_id: int) -> bool:
    if not _active:
        return False
    stance = _stances.get(agent_id)
    return stance is not None and _get_tick_count() < stance[2]


def _get_stance(agent_id: int) -> int:
    if not _has_stance(agent_id):
        return 0
    return _stances[agent_id][0]


def _get_stance_cooldown(agent_id: int) -> int:
    if not _active:
        return 0
    stance = _stances.get(agent_id)
    if stance is None:
        return 0
    return max(0, stance[2] - _get_tick_count())


def _agents_targeting(target_id: int) -> List[int]:
    """Agents whose current cast or attack is aimed at ``target_id``."""
    if not _active:
        return []
    result: Set[int] = set()
    for agent_id in list(_casts):
        cast = _find_cast(agent_id)
        if cast and cast.target_id == target_id:
            result.add(agent_id)
    for agent_id in list(_attacks):
        if _find_attack(agent_id) == target_id:
            result.add(agent_id)
    return list(result)


def _is_targeted(target_id: int) -> bool:
    return bool(_agents_targeting(target_id))


def _get_pending_skill(agent_id: int) -> int:
    if not _active:
        return 0
    return _last_skill.get(agent_id, 0)


# --- History queries ---------------------------------------------------------

def _get_events() -> List[EventTuple]:
    if not _active:
        return []
    return list(_events)


def _clear_events() -> None:
    _events.clear()


def _get_recent_damage(count: int = 20) -> List[Tuple[int, int, int, float, int, bool]]:
    """(timestamp, target_id, source_id, fraction, skill_id, is_critical), oldest first."""
    if not _active:
        return []
    result: List[Tuple[int, int, int, float, int, bool]] = []
    for ts, etype, agent, val, target, fval in reversed(_events):
        if etype in _DAMAGE_TYPES:
            result.append((ts, agent, target, fval, val, etype == EventType.CRITICAL))
            if len(result) >= count:
                break
    result.reverse()
    return result


def _get_recent_healing(count: int = 20) -> List[Tuple[int, int, int, float, int]]:
    """(timestamp, target_id, source_id, fraction, skill_id), oldest first."""
    if not _active:
        return []
    result: List[Tuple[int, int, int, float, int]] = []
    for ts, etype, agent, val, target, fval in reversed(_events):
        if etype == EventType.HEALING:
            result.append((ts, agent, target, fval, val))
            if len(result) >= count:
                break
    result.reverse()
    return result


def _get_recent_skills(count: int = 20) -> List[Tuple[int, int, int, int, int]]:
    """(timestamp, agent_id, skill_id, target_id, event_type), oldest first."""
    if not _active:
        return []
    skill_types = (
        EventType.SKILL_ACTIVATED,
        EventType.ATTACK_SKILL_ACTIVATED,
        EventType.SKILL_FINISHED,
        EventType.ATTACK_SKILL_FINISHED,
        EventType.INTERRUPTED,
        EventType.INSTANT_SKILL_ACTIVATED,
    )
    result: List[Tuple[int, int, int, int, int]] = []
    for ts, etype, agent, val, target, _ in reversed(_events):
        if etype in skill_types:
            result.append((ts, agent, val, target, etype))
            if len(result) >= count:
                break
    result.reverse()
    return result


def _get_recent_effect_renewals(count: int = 20) -> List[Tuple[int, int, int]]:
    """(timestamp, agent_id, effect_id), oldest first."""
    if not _active:
        return []
    result: List[Tuple[int, int, int]] = []
    for ts, etype, agent, val, _, _ in reversed(_events):
        if etype == EventType.EFFECT_RENEWED:
            result.append((ts, agent, val))
            if len(result) >= count:
                break
    result.reverse()
    return result


def _has_effect_renewed(agent_id: int, effect_id: int, window_ms: int = 10000) -> bool:
    if not _active:
        return False
    now = _get_tick_count()
    for ts, etype, agent, val, _, _ in reversed(_events):
        if now - ts > window_ms:
            break
        if etype == EventType.EFFECT_RENEWED and agent == agent_id and val == effect_id:
            return True
    return False


def _get_recent_healing_received(agent_id: int, count: int = 20) -> List[Tuple[int, int, float, int]]:
    """(timestamp, source_id, fraction, skill_id), oldest first."""
    result: List[Tuple[int, int, float, int]] = []
    for ts, target_id, source_id, amount, skill_id in reversed(_get_recent_healing(count * 4)):
        if target_id == agent_id:
            result.append((ts, source_id, amount, skill_id))
            if len(result) >= count:
                break
    result.reverse()
    return result


def _get_recent_healing_dealt(agent_id: int, count: int = 20) -> List[Tuple[int, int, float, int]]:
    """(timestamp, target_id, fraction, skill_id), oldest first."""
    result: List[Tuple[int, int, float, int]] = []
    for ts, target_id, source_id, amount, skill_id in reversed(_get_recent_healing(count * 4)):
        if source_id == agent_id:
            result.append((ts, target_id, amount, skill_id))
            if len(result) >= count:
                break
    result.reverse()
    return result
