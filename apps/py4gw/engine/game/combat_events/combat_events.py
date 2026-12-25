"""
CombatEvents - combat state and triggers built from the native agent events.

The native ``agent_events`` listener (``PyAgentEvents``) only buffers the
server's per-agent packets. ``CombatEvents`` registers one per-frame callback
that drains that buffer, keeps per-agent combat state (casts, attacks,
knockdowns, stances, recharges) and fires the triggers registered with the
``On*`` methods. State lives in `helpers`; this module is
the public surface.

Every trigger receives the native capture timestamp as its last argument, on
the ``PySystem.get_tick_count64()`` clock.
"""

from __future__ import annotations

from typing import Callable
from typing import List
from typing import Optional
from typing import Tuple

import PyAgentEvents
import PyCallback
import PySystem

from py4gw.engine.game.combat_events import helpers
from py4gw.engine.game.combat_events.helpers import CastInfo
from py4gw.engine.game_data.event_enums import EventType


#region CombatEventQueue
class CombatEventQueue:
    """Read-only view of the native capture buffer.

    The buffer is drained by `CombatEvents` every frame; nothing else may drain
    it. Turning the capture on or off belongs to `Listeners` ("agent_events").
    """

    @staticmethod
    def IsEnabled() -> bool:
        return bool(PyAgentEvents.is_enabled())

    @staticmethod
    def PeekEventTuples() -> List[Tuple[int, int, int, int, int, float]]:
        return [event.as_tuple() for event in PyAgentEvents.peek_events()]

    @staticmethod
    def GetQueueSize() -> int:
        return int(PyAgentEvents.get_event_count())

    @staticmethod
    def GetCapacity() -> int:
        return int(PyAgentEvents.get_capacity())


#region CombatEvents
class CombatEvents:
    """Public combat-state queries and triggers."""

    _callback_name = "CombatEvents.Update"
    _callback_id = 0

    # --- History ------------------------------------------------------------

    @staticmethod
    def GetEvents() -> List[Tuple[int, int, int, int, int, float]]:
        """Recent events as (timestamp, type, agent, value, target, float_value)."""
        return helpers._get_events()

    @staticmethod
    def ClearEvents() -> None:
        helpers._clear_events()

    @staticmethod
    def GetRecentDamage(count: int = 20) -> List[Tuple[int, int, int, float, int, bool]]:
        return helpers._get_recent_damage(count)

    @staticmethod
    def GetRecentHealing(count: int = 20) -> List[Tuple[int, int, int, float, int]]:
        return helpers._get_recent_healing(count)

    @staticmethod
    def GetRecentEffectRenewals(count: int = 20) -> List[Tuple[int, int, int]]:
        return helpers._get_recent_effect_renewals(count)

    @staticmethod
    def GetRecentSkills(count: int = 20) -> List[Tuple[int, int, int, int, int]]:
        return helpers._get_recent_skills(count)

    # --- State ----------------------------------------------------------------

    @staticmethod
    def GetCast(agent_id: int) -> Optional[CastInfo]:
        """The agent's current cast, or None. ``duration_ms`` is 0 when the server
        sent no cast-time packet for it."""
        return helpers._find_cast(agent_id)

    @staticmethod
    def GetCastProgress(agent_id: int) -> float:
        """0.0-1.0 through the current cast, 1.0 if its duration is unknown, -1.0 if not casting."""
        return helpers._cast_progress(agent_id)

    @staticmethod
    def ClearRechargeData(agent_id: int) -> None:
        helpers._recharges.pop(agent_id, None)

    # --- Triggers -------------------------------------------------------------
    # Each On* returns a handle for RemoveCallback.

    @staticmethod
    def OnSkillActivated(cb: Callable[[int, int, int, int], None]) -> int:
        """cb(agent_id, skill_id, target_id, timestamp)"""
        return helpers._add_trigger("skill_activated", cb)

    @staticmethod
    def OnSkillFinished(cb: Callable[[int, int, int], None]) -> int:
        """cb(agent_id, skill_id, timestamp)"""
        return helpers._add_trigger("skill_finished", cb)

    @staticmethod
    def OnSkillInterrupted(cb: Callable[[int, int, int], None]) -> int:
        """cb(agent_id, skill_id, timestamp)"""
        return helpers._add_trigger("skill_interrupted", cb)

    @staticmethod
    def OnAttackStarted(cb: Callable[[int, int, int], None]) -> int:
        """cb(agent_id, target_id, timestamp)"""
        return helpers._add_trigger("attack_started", cb)

    @staticmethod
    def OnKnockdown(cb: Callable[[int, float, int], None]) -> int:
        """cb(agent_id, duration_seconds, timestamp)"""
        return helpers._add_trigger("knockdown", cb)

    @staticmethod
    def OnDamage(cb: Callable[[int, int, float, int, int], None]) -> int:
        """cb(target_id, source_id, fraction_of_max_hp, source_skill_id, timestamp)"""
        return helpers._add_trigger("damage", cb)

    @staticmethod
    def OnHealing(cb: Callable[[int, int, float, int, int], None]) -> int:
        """cb(target_id, source_id, fraction_of_max_hp, source_skill_id, timestamp)"""
        return helpers._add_trigger("healing", cb)

    @staticmethod
    def OnEffectRenewed(cb: Callable[[int, int, int], None]) -> int:
        """cb(agent_id, effect_id, timestamp)"""
        return helpers._add_trigger("effect_renewed", cb)

    @staticmethod
    def OnAftercastEnded(cb: Callable[[int, int], None]) -> int:
        """cb(agent_id, timestamp)"""
        return helpers._add_trigger("aftercast_ended", cb)

    @staticmethod
    def OnSkillRechargeStarted(cb: Callable[[int, int, int, int], None]) -> int:
        """cb(agent_id, skill_id, recharge_ms, timestamp)"""
        return helpers._add_trigger("skill_recharge_started", cb)

    @staticmethod
    def OnSkillRecharged(cb: Callable[[int, int, int], None]) -> int:
        """cb(agent_id, skill_id, timestamp)"""
        return helpers._add_trigger("skill_recharged", cb)

    @staticmethod
    def RemoveCallback(handle: int) -> bool:
        """Unregister one trigger by the handle its On* call returned."""
        return helpers._remove_trigger(handle)

    @staticmethod
    def ClearCallbacks() -> None:
        """Unregister every trigger, including other scripts' ones."""
        helpers._clear_triggers()

    # --- Lifecycle ------------------------------------------------------------

    @staticmethod
    def Update() -> None:
        helpers._update()

    @staticmethod
    def IsEnabled() -> bool:
        return helpers._is_active()

    @staticmethod
    def Enable() -> None:
        """Start draining the native buffer every frame. Safe to call again."""
        if CombatEvents._callback_id and PyCallback.PyCallback.IsRegistered(CombatEvents._callback_id):
            helpers._set_active(True)
            return
        helpers._set_active(True)
        # A fresh import of this module forgets the id; drop a leftover by name
        # so the buffer is never drained by two callbacks.
        PyCallback.PyCallback.RemoveByName(CombatEvents._callback_name)
        CombatEvents._callback_id = PyCallback.PyCallback.Register(
            CombatEvents._callback_name,
            PyCallback.Phase.Data,
            CombatEvents.Update,
            priority=7,
            context=PyCallback.Context.Draw,
        )

    @staticmethod
    def Disable() -> None:
        """Stop draining and forget all state. Registered triggers are kept."""
        helpers._set_active(False)
        if CombatEvents._callback_id:
            PyCallback.PyCallback.RemoveById(CombatEvents._callback_id)
            CombatEvents._callback_id = 0


COMBAT_EVENTS = CombatEvents()

try:
    CombatEvents.Enable()
except Exception as exc:
    PySystem.Console.Log("CombatEvents", f"Enable failed: {exc!r}", PySystem.Console.MessageType.Error)


EventTypes = EventType
