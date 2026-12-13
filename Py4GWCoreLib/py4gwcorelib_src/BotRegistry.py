"""Process-wide registry of bot controllers, so system features can pause a running bot.

``BottingClass`` (FSM bots) and ``BottingTree`` (behaviour-tree bots) register themselves on
construction. References are weak: a bot whose widget is unloaded drops out on its own.

Only bots this module paused are resumed, so a bot the user paused stays paused.

A bot that clicks some gadgets itself, such as a dungeon end chest, lists their gadget ids in a
``reserved_gadget_ids`` attribute; system features leave those alone while the bot runs.
"""

import weakref
from typing import Any


_bots: "weakref.WeakSet[Any]" = weakref.WeakSet()


def register(bot: Any) -> None:
    """Track a bot controller (``BottingClass`` or ``BottingTree``)."""
    try:
        _bots.add(bot)
    except TypeError:
        pass


def _is_running(bot: Any) -> bool:
    """Started and not paused, for either bot flavour."""
    config = getattr(bot, "config", None)
    fsm = getattr(config, "FSM", None)
    if config is not None and fsm is not None and hasattr(config, "fsm_running"):
        return bool(config.fsm_running) and not fsm.is_paused() and not getattr(fsm, "finished", False)
    if hasattr(bot, "IsStarted") and hasattr(bot, "IsPaused"):
        return bool(bot.IsStarted()) and not bool(bot.IsPaused())
    return False


def _set_paused(bot: Any, paused: bool) -> None:
    config = getattr(bot, "config", None)
    fsm = getattr(config, "FSM", None)
    if fsm is not None and hasattr(config, "fsm_running"):
        if paused:
            fsm.pause()
        else:
            fsm.resume()
        return
    if hasattr(bot, "Pause"):
        bot.Pause(paused)


def running_bots() -> list[Any]:
    """Every registered bot that is started and not paused."""
    return [bot for bot in list(_bots) if _is_running(bot)]


def reserved_gadgets() -> set[int]:
    """Gadget ids that the running bots click themselves."""
    return {int(gadget_id) for bot in running_bots() for gadget_id in getattr(bot, "reserved_gadget_ids", ())}


def pause_running() -> list[Any]:
    """Pause every running bot; return the ones paused so the caller can resume exactly those."""
    paused: list[Any] = []
    for bot in running_bots():
        try:
            _set_paused(bot, True)
            paused.append(bot)
        except Exception:
            continue
    return paused


def hold(bots: list[Any]) -> None:
    """Re-pause bots from ``pause_running`` that were resumed meanwhile.

    An FSM bot's own event coroutines (party member behind, in danger) end with
    ``FSM.resume()`` and run while the FSM is paused, so they can lift this module's pause.
    """
    for bot in bots:
        try:
            if _is_running(bot):
                _set_paused(bot, True)
        except Exception:
            continue


def resume(bots: list[Any]) -> None:
    """Resume bots previously returned by ``pause_running``.

    An FSM bot is resumed even once stopped: ``FSM.start()`` does not clear the paused flag,
    so a bot stopped while paused here would otherwise stay frozen after its next start.
    A stopped behaviour-tree bot is skipped: its ``Stop()`` and ``Start()`` clear the flag.
    """
    for bot in bots:
        try:
            config = getattr(bot, "config", None)
            is_fsm = config is not None and hasattr(config, "fsm_running")
            if not is_fsm and hasattr(bot, "IsStarted") and not bot.IsStarted():
                continue
            _set_paused(bot, False)
        except Exception:
            continue
