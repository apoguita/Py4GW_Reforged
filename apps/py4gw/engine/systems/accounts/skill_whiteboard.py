"""Skill-scoped wrapper around the general whiteboard registry.

The underlying ``(kind, key)`` registry lives at
:mod:`py4gw.engine.systems.accounts.whiteboard`. This module pre-fills
``kind="skill"`` so skill-system callers keep their existing API.

A skill participates in whiteboard coordination when any of:

- its CustomSkill metadata has ``CoordinatesViaWhiteboard = True``, OR
- it is registered here via :func:`register` or ``@coordinates_whiteboard_skill_target``.

The combat loop (``BuildMgr._is_whiteboard_skill``) unions the two surfaces,
so a skill module under ``apps/py4gw/builds/skills/**`` can opt in
without touching HeroAI's custom-skill table.
"""

from typing import Callable
from typing import TypeVar

from py4gw.engine.systems.accounts.whiteboard import is_registered as _wb_is_registered
from py4gw.engine.systems.accounts.whiteboard import register as _wb_register
from py4gw.engine.systems.accounts.whiteboard import registered_keys as _wb_registered_keys
from py4gw.engine.systems.accounts.whiteboard import unregister as _wb_unregister

KIND = "skill"

F = TypeVar("F", bound=Callable[..., object])


def register(skill_id: int) -> None:
    """Mark ``skill_id`` as participating in the cross-hero whiteboard."""
    _wb_register(KIND, skill_id)


def unregister(skill_id: int) -> None:
    """Remove ``skill_id`` from the whiteboard registry."""
    _wb_unregister(KIND, skill_id)


def is_registered(skill_id: int) -> bool:
    """True if this skill has been opted into whiteboard coordination."""
    return _wb_is_registered(KIND, skill_id)


def registered_skill_ids() -> frozenset[int]:
    """Snapshot of currently registered skill IDs (read-only)."""
    return _wb_registered_keys(KIND)


def coordinates_whiteboard_skill_target(skill_id: int) -> Callable[[F], F]:
    """Decorator form that registers ``skill_id`` for SKILL_TARGET coordination.

    Usage on a skill method::

        @coordinates_whiteboard_skill_target(Skill.GetID("Power_Drain"))
        def Power_Drain(self) -> BuildCoroutine:
            ...
    """

    def _decorator(fn: F) -> F:
        register(skill_id)
        return fn

    return _decorator
