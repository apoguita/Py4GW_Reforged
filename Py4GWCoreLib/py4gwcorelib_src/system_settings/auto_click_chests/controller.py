"""Profiled update callback that clicks unopened chests near the player.

The native ``auto_open_locked_chest`` listener only answers the lock window once a chest has
been clicked. This feature supplies the click: it interacts with the nearest chest in range, once
per chest per map instance, then lets the listener send the key/lockpick response.

The game exposes no "opened" flag on chest gadgets, so chests are remembered by agent ID after
the first click and forgotten on every map change.

When a bot is running (and no enemy is near), the bot is paused for the duration of the opening
and resumed afterwards, so its movement does not drag the character away from the chest.
"""

import time
from typing import Optional

from Py4GWCoreLib.enums_src.GameData_enums import Range
from Py4GWCoreLib.enums_src.Model_enums import GadgetModelID
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.Player import Player
from Py4GWCoreLib.py4gwcorelib_src import BotRegistry
from Py4GWCoreLib.routines_src.Checks import Checks

from . import model
from . import persistence


_CALLBACK_NAME = "Auto Click Chests"
_LISTENER_NAME = "auto_open_locked_chest"
_SCAN_INTERVAL_S = 0.5
_OPENING_INTERVAL_S = 0.1
# After the lock window closes the character still kneels to open the chest; moving cancels it
# (and the lockpick is already spent). Keep the bot paused until the chest's drop appears near
# it, or at most this long.
_DROP_WAIT_S = 6.0
_DROP_RANGE = 400.0
# A failed attempt is retried only after this long, so the bot can finish its fight and loot.
# An attempt stopped by an enemy does not count as one of the _MAX_ATTEMPTS: enemies at the edge
# of earshot otherwise burn every attempt in a second.
_RETRY_DELAY_S = 5.0
# Unlocked chest (no lock window): done once the player has stood next to it this long.
_ARRIVED_IDLE_S = 1.5
_ARRIVED_RANGE = 300.0
# Time limit per attempt: walking time to the chest at a conservative run speed, plus time to
# open it. A walk that stops getting closer ends earlier (_NO_PROGRESS_S).
_RUN_SPEED = 250.0
_OPENING_BASE_S = 6.0
# An attempt cut short (enemy, timeout) is retried; after this many attempts the chest is skipped.
_MAX_ATTEMPTS = 3
# Give up on a chest the character stops getting closer to (behind a wall, on a ledge).
_NO_PROGRESS_S = 3.0
# A paused bot can still have a move queued, or clear the action queue, right after the click,
# so the interact is re-sent while the character stands still short of the chest. A chest only
# counts as unreachable once this many re-sends brought it no closer.
_REISSUE_S = 1.0
_MAX_REISSUES = 3
_PROGRESS_STEP = 50.0
# Enemies within this radius block the click so the character is never pulled out of a fight.
_DANGER_RANGE = Range.Earshot

_CHEST_GADGET_IDS = frozenset(e.value for e in GadgetModelID if e.name.startswith("CHEST_"))
# GadgetModelID only lists a few regional chests, so the display name is the main signal.
# Lower-case "chest" in the client languages Py4GW users run.
_CHEST_NAME_WORDS = ("chest", "coffre", "truhe", "cofre", "forziere", "skrzynia")
# Door and token keys never open a treasure chest, so they do not count.
_NON_CHEST_KEYS = frozenset((ModelID.Cell_Key, ModelID.Prison_Key, ModelID.Zaishen_Key))
_KEY_MODEL_IDS = frozenset(
    e.value for e in ModelID if e.name.endswith("_Key") and e not in _NON_CHEST_KEYS
)


# Lockpicks and chest keys: one of these is spent when a lock window is answered.
_OPENER_MODEL_IDS = frozenset(
    int(e.value)
    for e in ModelID
    if e is ModelID.Lockpick
    or (e.name.endswith("_Key") and e not in (ModelID.Cell_Key, ModelID.Prison_Key, ModelID.Zaishen_Key))
)


def _opener_count() -> int:
    """Lockpicks and chest keys in the bags, in one pass over the bag items."""
    from Py4GWCoreLib.Item import Item
    from Py4GWCoreLib.ItemArray import ItemArray

    total = 0
    for item_id in ItemArray.GetItemArray(ItemArray.CreateBagList(1, 2, 3, 4)):
        if int(Item.GetModelID(item_id)) in _OPENER_MODEL_IDS:
            total += int(Item.Properties.GetQuantity(item_id))
    return total


def _log(message: str, warning: bool = True) -> None:
    try:
        import PySystem

        msg_type = PySystem.Console.MessageType.Warning if warning else PySystem.Console.MessageType.Info
        PySystem.Console.Log(_CALLBACK_NAME, message, msg_type)
    except Exception:
        pass


def _listener_state() -> tuple[bool, bool, bool]:
    """(listener enabled, use key, use lockpick) read from the native listener."""
    try:
        import PyListeners

        return (
            bool(PyListeners.is_enabled(_LISTENER_NAME)),
            bool(PyListeners.get_auto_open_use_key()),
            bool(PyListeners.get_auto_open_use_lockpick()),
        )
    except Exception:
        return (False, False, False)


def _has_opener(use_key: bool, use_lockpick: bool) -> bool:
    """Whether the inventory holds something the listener is allowed to open a chest with."""
    from Py4GWCoreLib.Item import Item
    from Py4GWCoreLib.ItemArray import ItemArray

    wanted: set[int] = set()
    if use_lockpick:
        wanted.add(int(ModelID.Lockpick.value))
    if use_key:
        wanted.update(_KEY_MODEL_IDS)
    if not wanted:
        return False
    for item_id in ItemArray.GetItemArray(ItemArray.CreateBagList(1, 2, 3, 4)):
        if Item.GetModelID(item_id) in wanted:
            return True
    return False


class AutoClickChestsController:
    """Click each chest within range once per map instance."""

    def __init__(self) -> None:
        self.config = persistence.load()
        self._registered = False
        self._settings_account_email = ""
        self._map_key: tuple[int, int] = (0, 0)
        # Chests done for this map: opened, unreachable, or out of attempts.
        self._clicked: set[int] = set()
        self._attempts: dict[int, int] = {}
        self._retry_after: dict[int, float] = {}
        self._items_before: set[int] = set()
        self._openers_before = 0
        self._next_scan = 0.0
        # Current opening, if any.
        self._opening_chest = 0
        self._opening_started = 0.0
        self._opening_timeout = 0.0
        self._saw_lock_window = False
        self._done_at = 0.0
        self._idle_since = 0.0
        self._best_distance = 0.0
        self._progress_at = 0.0
        self._last_interact = 0.0
        self._reissues = 0
        self._paused_bots: list[object] = []
        # Per map: gadget agent id -> is a chest (only decided once the name is known).
        self._chest_cache: dict[int, bool] = {}
        # Per map: chest id -> last reason logged for not clicking it, to log each reason once.
        self._wait_reason: dict[int, str] = {}

    # region settings
    def set_enabled(self, enabled: bool) -> None:
        self.config.enabled = bool(enabled)
        persistence.save(self.config)

    def set_pause_bots(self, value: bool) -> None:
        self.config.pause_bots = bool(value)
        persistence.save(self.config)

    def set_max_range(self, value: int) -> None:
        self.config.max_range = max(model.RANGE_MIN, min(model.RANGE_MAX, int(value)))
        persistence.save(self.config)

    def reload_account_settings(self) -> bool:
        self.config = persistence.load()
        return True
    # endregion

    # region callback
    def register(self) -> None:
        """Register one profiled Main callback, idempotently across widget reloads."""
        try:
            import PyCallback

            from Py4GWCoreLib.py4gwcorelib_src.Profiling import ProfilingRegistry

            PyCallback.PyCallback.RemoveByName(_CALLBACK_NAME)
            PyCallback.PyCallback.Register(
                _CALLBACK_NAME,
                PyCallback.Phase.Update,
                self._callback,
                priority=99,
                context=PyCallback.Context.Main,
            )
            ProfilingRegistry().register(_CALLBACK_NAME)
            self._registered = True
        except Exception as exc:
            _log("callback registration error: %s" % exc)

    def unregister(self) -> None:
        try:
            import PyCallback

            PyCallback.PyCallback.RemoveByName(_CALLBACK_NAME)
        except Exception:
            pass
        self._registered = False

    def _callback(self) -> None:
        try:
            from Py4GWCoreLib.py4gwcorelib_src.Profiling import ProfilingRegistry

            registry = ProfilingRegistry()
            if registry.enabled:
                registry.runcall_scope("widgets", "%s:main" % _CALLBACK_NAME, self._tick)
                return
        except Exception:
            pass
        self._tick()
    # endregion

    def _refresh_local_config_after_bind(self) -> bool:
        try:
            account_email = str(Player.GetAccountEmail() or "").strip()
        except Exception:
            return False
        if not account_email:
            return False
        if account_email == self._settings_account_email:
            return True
        if not persistence.local_is_ready():
            return False
        self.config = persistence.load()
        self._settings_account_email = account_email
        return True

    def _track_map(self) -> bool:
        """Forget clicked chests when the map or the instance changes; False on a change."""
        map_id = int(Map.GetMapID() or 0)
        uptime = int(Map.GetInstanceUptime() or 0)
        same_map = map_id == self._map_key[0] and uptime >= self._map_key[1]
        if not same_map:
            self._clicked.clear()
            self._attempts.clear()
            self._retry_after.clear()
            self._chest_cache.clear()
            self._wait_reason.clear()
        self._map_key = (map_id, uptime)
        return same_map

    def _tick(self) -> None:
        if not self._refresh_local_config_after_bind():
            return
        if not self.config.enabled:
            self._finish_opening()
            return
        now = time.monotonic()
        if now < self._next_scan:
            return

        try:
            if not Checks.Map.MapValid() or not Map.IsExplorable():
                self._finish_opening()
                self._clicked.clear()
                self._attempts.clear()
                self._retry_after.clear()
                self._map_key = (0, 0)
                self._next_scan = now + _SCAN_INTERVAL_S
                return
            if not self._track_map():
                self._finish_opening()

            if self._opening_chest:
                self._next_scan = now + _OPENING_INTERVAL_S
                self._update_opening(now)
                return
            self._next_scan = now + _SCAN_INTERVAL_S

            chest_id = self._nearest_unclicked_chest()
            if not chest_id:
                return
            listener_on, use_key, use_lockpick = _listener_state()
            if not listener_on:
                self._note_wait(chest_id, "the 'Auto-open locked chests' listener is off")
                return
            reason = self._click_blocker()
            if reason:
                self._note_wait(chest_id, reason)
                return
            if not _has_opener(use_key, use_lockpick):
                self._note_wait(chest_id, "no lockpick/key the listener is allowed to use")
                return

            self._start_opening(chest_id, now)
        except Exception as exc:
            self._finish_opening()
            _log("chest click error: %s" % exc)

    def _note_wait(self, chest_id: int, reason: str) -> None:
        """Log once per chest and reason why it is not being clicked yet."""
        if self._wait_reason.get(chest_id) == reason:
            return
        self._wait_reason[chest_id] = reason
        _log("chest %d in range, not clicking: %s" % (chest_id, reason), warning=False)

    def _start_opening(self, chest_id: int, now: float) -> None:
        if self.config.pause_bots:
            self._paused_bots = BotRegistry.pause_running()
            _log("opening chest %d, paused %d running bot(s)" % (chest_id, len(self._paused_bots)), warning=False)
        else:
            _log("opening chest %d" % chest_id, warning=False)
        from Py4GWCoreLib.AgentArray import AgentArray

        self._items_before = set(AgentArray.GetItemArray())
        self._openers_before = _opener_count()
        Player.Interact(chest_id, False)
        self._opening_timeout = _OPENING_BASE_S + self._distance_to(chest_id) / _RUN_SPEED
        self._attempts[chest_id] = self._attempts.get(chest_id, 0) + 1
        self._opening_chest = chest_id
        self._opening_started = now
        self._saw_lock_window = False
        self._done_at = 0.0
        self._idle_since = 0.0
        self._best_distance = float("inf")
        self._progress_at = now
        self._last_interact = now
        self._reissues = 0

    def _update_opening(self, now: float) -> None:
        """Wait for the chest to open, then hand control back to any paused bot."""
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.UIManager import UIManager
        from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils

        # The listener answers the lock window within a frame, so the window itself is often never
        # seen here; a lockpick or key leaving the bags is the reliable sign the chest was used.
        if not self._saw_lock_window and _opener_count() < self._openers_before:
            self._saw_lock_window = True
            self._done_at = now + _DROP_WAIT_S
        if self._done_at:
            if now >= self._done_at or self._chest_dropped():
                self._end_opening(done=True)
            return
        if now - self._opening_started > self._opening_timeout:
            self._end_opening(done=False, reason="timed out")
            return
        # A fight belongs to the bot: give it back right away, and retry the chest afterwards.
        if Checks.Agents.InDanger(_DANGER_RANGE):
            self._end_opening(done=False, reason="enemy within earshot", counts=False)
            return

        if UIManager.IsLockedChestWindowVisible():
            self._saw_lock_window = True
            return
        if self._saw_lock_window:
            self._done_at = now + _DROP_WAIT_S
            return

        player_id = Player.GetAgentID()
        if Agent.IsValid(self._opening_chest):
            distance = Utils.Distance(Player.GetXY(), Agent.GetXY(self._opening_chest))
            near = distance <= _ARRIVED_RANGE
            if not near:
                if distance < self._best_distance - _PROGRESS_STEP:
                    self._best_distance = distance
                    self._progress_at = now
                    self._reissues = 0
                elif not Agent.IsMoving(player_id) and now - self._last_interact >= _REISSUE_S:
                    Player.Interact(self._opening_chest, False)
                    self._last_interact = now
                    self._reissues += 1
                elif now - self._progress_at >= _NO_PROGRESS_S and self._reissues >= _MAX_REISSUES:
                    self._end_opening(done=False, reason="chest not reached")
                    return
        else:
            near = True
        if near and not Agent.IsMoving(player_id):
            if not self._idle_since:
                # Standing at the chest with no lock window yet: click once more in case the
                # first interact was dropped on the way, then give it time to open.
                Player.Interact(self._opening_chest, False)
                self._idle_since = now
            elif now - self._idle_since >= _ARRIVED_IDLE_S:
                # Only a lock window proves the chest was used; without one (the click was
                # overridden, or the chest is already open) it is retried up to _MAX_ATTEMPTS.
                self._end_opening(done=False, reason="no lock window at the chest")
        else:
            self._idle_since = 0.0

    def _chest_dropped(self) -> bool:
        """A new item lies near the chest: it has opened."""
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.AgentArray import AgentArray
        from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils

        if not Agent.IsValid(self._opening_chest):
            return False
        chest_pos = Agent.GetXY(self._opening_chest)
        for item_id in AgentArray.GetItemArray():
            if item_id in self._items_before:
                continue
            if Utils.Distance(chest_pos, Agent.GetXY(item_id)) <= _DROP_RANGE:
                return True
        return False

    @staticmethod
    def _distance_to(agent_id: int) -> float:
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils

        return float(Utils.Distance(Player.GetXY(), Agent.GetXY(agent_id)))

    def _end_opening(self, done: bool, reason: str = "", counts: bool = True) -> None:
        """End the current attempt; the chest is retried later unless done or out of attempts."""
        chest_id = self._opening_chest
        attempts = self._attempts.get(chest_id, 0)
        if not counts:
            self._attempts[chest_id] = attempts - 1
        if done or (counts and attempts >= _MAX_ATTEMPTS):
            self._clicked.add(chest_id)
        else:
            self._retry_after[chest_id] = time.monotonic() + _RETRY_DELAY_S
        if reason:
            if chest_id in self._clicked:
                outcome = "skipping it"
            elif counts:
                outcome = "will retry (%d of %d attempts used)" % (attempts, _MAX_ATTEMPTS)
            else:
                outcome = "will retry (not counted)"
            _log("chest %d: attempt stopped (%s), %s" % (chest_id, reason, outcome), warning=False)
        self._finish_opening()

    def _finish_opening(self) -> None:
        if self._paused_bots:
            BotRegistry.resume(self._paused_bots)
            _log("resumed %d bot(s)" % len(self._paused_bots), warning=False)
        self._paused_bots = []
        self._opening_chest = 0
        self._saw_lock_window = False
        self._done_at = 0.0
        self._idle_since = 0.0

    def _is_chest(self, agent_id: int) -> bool:
        from Py4GWCoreLib.Agent import Agent

        cached = self._chest_cache.get(agent_id)
        if cached is not None:
            return cached
        if Agent.GetGadgetID(agent_id) in _CHEST_GADGET_IDS:
            self._chest_cache[agent_id] = True
            return True
        name = (Agent.GetNameByID(agent_id) or "").lower()
        if not name:
            return False  # name not resolved yet: decide on a later scan
        is_chest = any(word in name for word in _CHEST_NAME_WORDS)
        self._chest_cache[agent_id] = is_chest
        if not is_chest:
            _log(
                "gadget %d '%s' (gadget id %d) in range, not treated as a chest"
                % (agent_id, name, Agent.GetGadgetID(agent_id)),
                warning=False,
            )
        return is_chest

    def _nearest_unclicked_chest(self) -> int:
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.AgentArray import AgentArray

        now = time.monotonic()
        player_pos = Player.GetXY()
        gadgets = AgentArray.GetGadgetArray()
        gadgets = AgentArray.Filter.ByDistance(gadgets, player_pos, float(self.config.max_range))
        gadgets = AgentArray.Sort.ByDistance(gadgets, player_pos)
        # A dungeon bot may have to claim its quest reward before it opens the end chest.
        reserved = BotRegistry.reserved_gadgets()
        for agent_id in gadgets:
            if agent_id in self._clicked or self._retry_after.get(agent_id, 0.0) > now:
                continue
            if not self._is_chest(agent_id):
                continue
            if reserved and int(Agent.GetGadgetID(agent_id) or 0) in reserved:
                self._note_wait(agent_id, "the running bot opens it")
                continue
            return agent_id
        return 0

    @staticmethod
    def _click_blocker() -> str:
        """Why the player cannot click a chest right now, or "" when it can."""
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.UIManager import UIManager

        player_id = Player.GetAgentID()
        if not player_id or Agent.IsDead(player_id):
            return "player dead"
        if Agent.IsCasting(player_id):
            return "player casting"
        if UIManager.IsLockedChestWindowVisible():
            return "a lock window is already open"
        if Checks.Agents.InDanger(_DANGER_RANGE):
            return "enemy within earshot"
        return ""


_controller: Optional[AutoClickChestsController] = None


def get_controller() -> AutoClickChestsController:
    """Return the process-wide auto-click-chests controller."""

    global _controller
    if _controller is None:
        _controller = AutoClickChestsController()
    return _controller
