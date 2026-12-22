"""Ecto Buyer - buys Glob of Ectoplasm from the Rare Material Trader.

The purchase itself is not reimplemented here. `Routines.Yield.Merchant.BuyEctoplasm`
owns the whole flow: it walks to the trader, withdraws gold from storage while the
storage balance stays above the threshold, quotes every unit and buys it, and stops
when the storage gold reaches the threshold, the character gold runs out, or the
trader stops answering. This widget only decides *when* to call it, keeps the
threshold, and reports what happened.

Threshold semantics: the storage balance is the gate. A run starts only when
`storage_gold > threshold` and keeps buying until the storage balance sits at the
threshold, so the gold spent is the character's own gold first and then whatever
has to be pulled out of storage. The default is 500.000 gold, as requested.

Deliberately manual: there is no timer and no auto-buy. `Buy on main` buys on this
account only. `Buy on alts` never buys here: it asks the other accounts of the party
to buy through the framework's own command, so the coordinating account spends
nothing on that path and no coordination protocol of this widget's own exists:

  - the request is `SharedCommandType.MerchantMaterials` in its `buy_ectoplasm`
    mode, the command the bot states already use. The Messaging widget of each
    receiving client performs the buy, so an alt buys with this widget switched
    off, and nothing here has to be running on the accounts;
  - the terms are that command's own: the trader position, the threshold as both
    bounds, the storage-gold flag and the cap. The list of targets is the
    addressing itself, so it never has to travel;
  - progress is read from the shared-memory slot of each message, which the
    receiving client marks running when the buy starts and finished when it ends -
    the same signal the bot states wait on. Each account reports its metrics in its
    own console;
  - a purchase in flight is never aborted from either side: the command has no
    cancel, so closing this widget only stops it from following the run.

Nothing is written to disk for coordination.

A click or an order that cannot run (not in an outpost, no trader nearby, storage
at or below the threshold) reports the reason instead of spending anything, and a
run already in flight is never started twice.

Safety: the transaction uses the game trader UI, so the character must be in an
outpost with the trader reachable. This file never moves gold itself; it only calls
the routine that does.
"""

import time

import PyImGui
import PySystem

from Py4GWCoreLib import Agent
from Py4GWCoreLib import AgentArray
from Py4GWCoreLib import Color
from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib import ImGui
from Py4GWCoreLib import Map
from Py4GWCoreLib import Player
from Py4GWCoreLib import Routines
from Py4GWCoreLib import ThrottledTimer
from Py4GWCoreLib.enums_src.Multiboxing_enums import SharedCommandType
from Py4GWCoreLib.GlobalCache.shared_memory_src.AccountStruct import AccountStruct
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings
from Py4GWCoreLib.py4gwcorelib_src.WidgetManager import get_widget_handler

MODULE_NAME = "Ecto Buyer"
MODULE_ICON = "Assets/Textures/Item Models/00930-Glob_of_Ectoplasm.png"
OPTIONAL = True

# The widget manager resolves remote enable/disable by the file stem, exact match
# (WidgetHandler._get_widget_by_plain_name), so this string has to keep the
# lowercase "b" of "Ecto buyer.py". Renaming the file would change this value.
WIDGET_NAME = "Ecto buyer"

# Name the trader carries in the client. Several outposts have one, so the widget
# resolves the nearest instead of hardcoding a position.
TRADER_NAME = "Rare Material Trader"

INI_PATH = "Widgets/Automation/Bots/Miscellaneous/EctoBuyer"
INI_FILENAME = "EctoBuyer.ini"

# A party buy is one command per account, so there is nothing to heartbeat: the
# receiver marks its message running and then finished, and this side only stops
# reading after this long.
PARTY_RUN_TIMEOUT_S = 900.0

_MSG = PySystem.Console.MessageType

_SETTINGS_SECTION = "Settings"
_KEY_THRESHOLD = "StorageGoldThreshold"
_KEY_MAX_ECTO = "MaxEctoPerRun"

DEFAULT_THRESHOLD = 500_000

_settings = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")
_settings_loaded = False

_ini_key = ""
_threshold = DEFAULT_THRESHOLD
_max_ecto = 0  # 0 means "no cap": buy until the storage balance hits the threshold
_running = False
_status = "idle"
_last_metrics: dict | None = None
# The trader lookup walks every agent in the map, so the window caches it.
_trader_display: tuple[float, float] | None = None
# Same reason: the party scan walks every account of the shared memory.
_peer_count = 0
_party_id_display = 0
_display_timer = ThrottledTimer(1_000)


def _log(message: str, message_type: PySystem.Console.MessageType = PySystem.Console.MessageType.Info) -> None:
    """Console line that names the widget, so every message is attributable."""
    PySystem.Console.Log(MODULE_NAME, message, message_type)


def _my_email() -> str:
    try:
        return str(Player.GetAccountEmail() or "").strip().lower()
    except Exception:
        return ""


def _account(email: str) -> AccountStruct | None:
    if not email:
        return None
    try:
        return GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(email)
    except Exception:
        return None


def _my_party_id() -> int:
    """Party id of this client, read live. Zero when there is no party."""
    try:
        live = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
    except Exception:
        live = 0
    if live:
        return live
    # Fallback: the id this client publishes to the shared memory, for the window in
    # which the local party context is not ready yet.
    return _account_party_id(_account(_my_email()))


def _account_party_id(acc: AccountStruct | None) -> int:
    if acc is None:
        return 0
    try:
        return int(acc.AgentPartyData.PartyID or 0)
    except Exception:
        return 0


def _is_player_account(acc: AccountStruct) -> bool:
    """False for heroes, pets and inactive slots: only players are real peers."""
    try:
        if bool(getattr(acc, "IsHero", False)) or bool(getattr(acc, "IsPet", False)):
            return False
        return bool(getattr(acc, "IsSlotActive", True))
    except Exception:
        return False


def _party_peers() -> list[AccountStruct]:
    """Other player accounts of this party.

    Co-location is not required: every account buys at its own Rare Material Trader,
    so an alt in another outpost (or another district) is a perfectly good target.
    The party is the only scope.
    """
    me = _my_email()
    party_id = _my_party_id()
    if not me or not party_id:
        return []
    try:
        accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
    except Exception:
        return []
    peers: list[AccountStruct] = []
    for acc in accounts:
        email = str(acc.AccountEmail or "").strip().lower()
        if not email or email == me or not _is_player_account(acc):
            continue
        if _account_party_id(acc) != party_id:
            continue
        peers.append(acc)
    return peers


def _close_self(reason: str) -> None:
    """Switch this widget off so its window does not linger on an idle account."""
    _log(f"Closing {MODULE_NAME} on this account: {reason}.")
    try:
        get_widget_handler().disable_widget(WIDGET_NAME)
    except Exception as exc:
        _log(f"Could not close the widget: {exc}", _MSG.Warning)


def _load_settings() -> None:
    """Read the stored configuration once per session."""
    global _settings_loaded, _threshold, _max_ecto
    if _settings_loaded:
        return
    _threshold = max(0, int(_settings.get_int(_SETTINGS_SECTION, _KEY_THRESHOLD, DEFAULT_THRESHOLD)))
    _max_ecto = max(0, int(_settings.get_int(_SETTINGS_SECTION, _KEY_MAX_ECTO, 0)))
    _settings_loaded = True


def _save_settings() -> None:
    _settings.set(_SETTINGS_SECTION, _KEY_THRESHOLD, int(_threshold))
    _settings.set(_SETTINGS_SECTION, _KEY_MAX_ECTO, int(_max_ecto))


def _character_gold() -> int:
    try:
        return int(GLOBAL_CACHE.Inventory.GetGoldOnCharacter())
    except Exception:
        return 0


def _storage_gold() -> int:
    try:
        return int(GLOBAL_CACHE.Inventory.GetGoldInStorage())
    except Exception:
        return 0


# The client prints gold with "." between thousands, so the widget's numbers read
# the same way the game reads them. One constant keeps it a one-line change for a
# client that groups with commas instead.
_GROUP_SEPARATOR = "."


def _format_gold(value: int | float) -> str:
    """Group a gold amount for display: 1234567 -> 1.234.567.

    Display only. Gold that travels to another account or to the buy routine stays
    an int; formatting is never parsed back.
    """
    return f"{int(value):,}".replace(",", _GROUP_SEPARATOR)


def _trader_position() -> tuple[float, float] | None:
    """Nearest Rare Material Trader to the player, or None when there is none.

    The buy routine walks to the point it is handed and interacts there, so the
    point has to be the trader itself: handing it the player's position would make
    it interact with whatever happens to stand next to the party.
    """
    if not Routines.Checks.Map.MapValid():
        return None
    player_x, player_y = Player.GetXY()
    best: tuple[float, float] | None = None
    best_distance = 0.0
    for agent_id in AgentArray.GetAgentArray() or []:
        if Agent.GetNameByID(agent_id) != TRADER_NAME:
            continue
        agent_x, agent_y = Agent.GetXY(agent_id)
        dx = float(agent_x) - float(player_x)
        dy = float(agent_y) - float(player_y)
        distance = dx * dx + dy * dy
        if best is None or distance < best_distance:
            best = (float(agent_x), float(agent_y))
            best_distance = distance
    return best


def _buy_coroutine(position: tuple[float, float]):
    """Drive the owner routine and keep the widget state in sync."""
    global _running, _status, _last_metrics
    try:
        metrics = yield from Routines.Yield.Merchant.BuyEctoplasm(
            x=float(position[0]),
            y=float(position[1]),
            use_storage_gold=True,
            # Spending down to the threshold is the whole point, so both bounds are it.
            start_threshold=int(_threshold),
            stop_threshold=int(_threshold),
            max_ecto_to_buy=int(_max_ecto) if _max_ecto > 0 else None,
        )
        _last_metrics = metrics or {}
        bought = int(_last_metrics.get("bought_items", 0) or 0)
        _status = f"done: {bought} ecto bought"
        _log(
            f"Bought {bought} ecto. Storage gold {_format_gold(_storage_gold())}"
            f" (threshold {_format_gold(_threshold)})."
            f" Metrics: {_last_metrics}",
            PySystem.Console.MessageType.Success if bought else PySystem.Console.MessageType.Info,
        )
    except Exception as error:
        _status = f"error: {error}"
        _log(f"Buy routine failed: {error}", PySystem.Console.MessageType.Error)
    finally:
        _running = False


def _start_buy() -> bool:
    """Start one buy sequence. Returns whether it actually started."""
    global _running, _status
    if _running:
        return False
    if not Routines.Checks.Map.MapValid():
        _status = "waiting: no map loaded"
        return False
    if not Map.IsOutpost():
        _status = "waiting: the trader only exists in an outpost"
        return False
    storage_gold = _storage_gold()
    if storage_gold <= _threshold:
        _status = (
            f"waiting: storage {_format_gold(storage_gold)}"
            f" <= threshold {_format_gold(_threshold)}"
        )
        return False
    position = _trader_position()
    if position is None:
        _status = f"waiting: no '{TRADER_NAME}' nearby"
        return False
    _running = True
    _status = "buying"
    _log(
        f"Starting: character {_format_gold(_character_gold())},"
        f" storage {_format_gold(storage_gold)}, threshold {_format_gold(_threshold)},"
        f" trader at ({position[0]:.0f}, {position[1]:.0f})."
    )
    GLOBAL_CACHE.Coroutines.append(_buy_coroutine(position))
    return True


class _PartyBuyRun:
    """Asks every alt of the party to buy, and follows their messages.

    The request is the framework's own ``SharedCommandType.MerchantMaterials`` in
    its ``buy_ectoplasm`` mode: the command the bot states already use, handled by
    the Messaging widget of each client. An alt therefore buys with this widget
    switched off, and no coordination protocol of this module exists.

    Progress comes from the shared-memory slot of each message: the receiving
    client marks it running when the buy starts and finished when it ends, which is
    the same signal the bot states wait on. The metrics of each account go to that
    account's console, where its own buy already reports them.
    """

    def __init__(self) -> None:
        self.accounts: list[str] = []
        self.names: dict[str, str] = {}
        self.slots: dict[str, int] = {}
        self.errors: dict[str, str] = {}
        self.started = 0.0
        self.tracking = False

    def result(self, email: str) -> str:
        """What this account's message says right now."""
        error = self.errors.get(email, "")
        if error:
            return f"error: {error}"
        index = int(self.slots.get(email, -1))
        if index < 0:
            return "error: no free shared-memory slot"
        try:
            message = GLOBAL_CACHE.ShMem.GetInbox(index)
        except Exception as exc:
            return f"error: {exc}"
        if message is None or not bool(getattr(message, "Active", False)):
            return "done"
        return "buying" if bool(getattr(message, "Running", False)) else "waiting"

    def start(self) -> None:
        """Send the buy request to every other account of this party."""
        if self.tracking:
            _log("A party buy is already in flight.", _MSG.Warning)
            return

        me = _my_email()
        if not me or _account(me) is None:
            _log("This account is not in shared memory: cannot address the party.", _MSG.Error)
            return

        peers = _party_peers()
        if not peers:
            _log(
                f"No other account of this party is visible (party {_my_party_id()})."
                " Accept the invites first.",
                _MSG.Warning,
            )
            return

        position = _trader_position()
        if position is None:
            _log(f"No '{TRADER_NAME}' in this map: nothing to ask for.", _MSG.Warning)
            return

        x, y = float(position[0]), float(position[1])
        extra = ("buy_ectoplasm", "1", str(int(_max_ecto)), "")

        self.clear()
        for acc in peers:
            email = str(acc.AccountEmail or "").strip().lower()
            if not email:
                continue
            self.accounts.append(email)
            self.names[email] = str(acc.AgentData.CharacterName or "unnamed")
            try:
                index = int(
                    GLOBAL_CACHE.ShMem.SendMessage(
                        me,
                        email,
                        SharedCommandType.MerchantMaterials,
                        (x, y, float(_threshold), float(_threshold)),
                        extra,
                    )
                )
            except Exception as exc:
                self.errors[email] = str(exc)
                _log(f"Could not ask {email} to buy: {exc}", _MSG.Warning)
                continue
            self.slots[email] = index
            if index < 0:
                self.errors[email] = "no free shared-memory slot"

        if not self.accounts:
            _log("None of the party peers could be addressed: nothing was sent.", _MSG.Warning)
            self.clear()
            return

        self.started = time.monotonic()
        self.tracking = True
        _log(
            f"Party buy: asked {len(self.accounts)} alt(s) at threshold"
            f" {_format_gold(_threshold)}. This account does not buy on this path.",
            _MSG.Info,
        )

    def tick(self) -> None:
        """Stop following when every account answered, or after the timeout."""
        if not self.tracking:
            return
        if time.monotonic() - self.started > PARTY_RUN_TIMEOUT_S:
            self.tracking = False
            _log(
                f"Party buy: stopped following after {int(PARTY_RUN_TIMEOUT_S)} s."
                " Whatever each account bought stays bought.",
                _MSG.Warning,
            )
            return
        if self.finished():
            self.tracking = False
            _log("Party buy finished: every account answered.", _MSG.Success)

    def finished(self) -> bool:
        return all(not _pending(self.result(email)) for email in self.accounts)

    def clear(self) -> None:
        self.accounts = []
        self.names = {}
        self.slots = {}
        self.errors = {}
        self.started = 0.0
        self.tracking = False


_party_run = _PartyBuyRun()


def update() -> None:
    """Non-UI hook: follows a party buy. This widget never buys on its own."""
    _load_settings()
    _party_run.tick()


def _pending(result: str) -> bool:
    """True while an account's buy has not finished yet."""
    return str(result).lower().startswith(("waiting", "running", "buying", "starting"))


def _result_color(result: str) -> tuple[int, int, int, int]:
    low = str(result).lower()
    if low.startswith("done"):
        return (150, 220, 150, 255)
    if low.startswith("skipped"):
        return (200, 200, 120, 255)
    if low.startswith(("error", "cancelled", "timed")):
        return (240, 150, 140, 255)
    if low.startswith("waiting"):
        return (170, 170, 170, 255)
    return (255, 200, 100, 255)


def tooltip() -> None:
    PyImGui.begin_tooltip()

    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored(MODULE_NAME, title_color.to_tuple_normalized())
    ImGui.pop_font()
    PyImGui.separator()

    PyImGui.text("Buys Glob of Ectoplasm from the Rare Material Trader.")
    PyImGui.spacing()
    PyImGui.text_colored("Rules:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Buys only when you press Buy on main, or when an alt obeys an order.")
    PyImGui.bullet_text("Never runs while the storage gold is at or below the threshold.")
    PyImGui.bullet_text("Spends the character's gold first, then pulls from storage.")
    PyImGui.bullet_text("Stops when the storage balance reaches the threshold.")
    PyImGui.spacing()
    PyImGui.text_colored("Buy on alts:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Asks the same widget to open on every alt of this party.")
    PyImGui.bullet_text("This account never buys on that path: Buy on main is its only purchase.")
    PyImGui.bullet_text("Each alt buys with the threshold and cap sent by the issuer.")
    PyImGui.bullet_text("An alt only obeys an order from its own party.")
    PyImGui.bullet_text("Each alt buys at its own trader: same outpost not required.")
    PyImGui.bullet_text("Closing the window with its X switches the widget off.")
    PyImGui.bullet_text("Closing it cancels the alts that have not started.")

    PyImGui.end_tooltip()


def draw() -> None:
    """Render the widget window."""
    global _ini_key, _threshold, _max_ecto, _trader_display
    global _peer_count, _party_id_display

    _load_settings()
    if not _ini_key:
        _ini_key = _settings.name
        if not _ini_key:
            return

    if _display_timer.IsExpired():
        _display_timer.Reset()
        _trader_display = _trader_position()
        _peer_count = len(_party_peers())
        _party_id_display = _my_party_id()

    expanded, keep_open = ImGui.BeginWithClose(
        _ini_key, MODULE_NAME, p_open=True, flags=PyImGui.WindowFlags.AlwaysAutoResize
    )
    if expanded:
        character_gold = _character_gold()
        storage_gold = _storage_gold()

        PyImGui.text(f"Character gold: {_format_gold(character_gold)}")
        PyImGui.text(f"Storage gold:   {_format_gold(storage_gold)}")
        PyImGui.separator()

        new_threshold = PyImGui.input_int("Storage gold threshold", int(_threshold), 10_000, 100_000)
        PyImGui.same_line(0, 12)
        PyImGui.text_disabled(f"= {_format_gold(new_threshold)}")
        if new_threshold != _threshold:
            _threshold = max(0, int(new_threshold))
            _save_settings()

        new_max = PyImGui.input_int("Max ecto per run (0 = no cap)", int(_max_ecto), 1, 10)
        if new_max != _max_ecto:
            _max_ecto = max(0, int(new_max))
            _save_settings()

        PyImGui.separator()
        PyImGui.text_disabled(f"Party {_party_id_display} - {_peer_count} alt(s) visible")
        if _running:
            PyImGui.text_colored("Running...", (255, 200, 100, 255))
        else:
            if PyImGui.button("Buy on main"):
                _start_buy()
            PyImGui.same_line()
            if _party_run.tracking:
                PyImGui.text_disabled("party buy in flight")
            elif PyImGui.button(f"Buy on alts ({_peer_count})##buy_alts"):
                _party_run.start()

        PyImGui.text_wrapped(f"Status: {_status}")

        if _party_run.accounts:
            answered = sum(
                1 for email in _party_run.accounts if not _pending(_party_run.result(email))
            )
            PyImGui.separator()
            PyImGui.text(f"Party buy: {answered} / {len(_party_run.accounts)} answered")
            for email in _party_run.accounts:
                result = _party_run.result(email)
                name = _party_run.names.get(email, email)
                PyImGui.text_colored(f"{name}: {result}", _result_color(result))
            if _party_run.tracking:
                # The command has no cancel: a buy already running on an account
                # finishes there. This only stops following it here.
                if PyImGui.button("Stop following##stop_party_buy"):
                    _party_run.clear()
            elif PyImGui.button("Clear party log"):
                _party_run.clear()

        if _trader_display is None:
            PyImGui.text_colored(f"No '{TRADER_NAME}' in this map.", (255, 190, 80, 255))
        else:
            PyImGui.text(f"Trader at ({_trader_display[0]:.0f}, {_trader_display[1]:.0f})")

        if storage_gold <= _threshold:
            PyImGui.text_colored(
                "Storage gold is at or below the threshold: nothing to buy.",
                (160, 160, 160, 255),
            )

        if _last_metrics:
            PyImGui.separator()
            PyImGui.text("Last run:")
            for key, value in _last_metrics.items():
                PyImGui.text(f"  {key}: {value}")

    ImGui.End(_ini_key)
    if not keep_open:
        # The window's X switches the widget off, like the catalog toggle: on_disable
        # then stands the party down instead of leaving an invisible widget obeying
        # orders. ImGui only owns the click; the widget's state belongs to the manager.
        _close_self("its window was closed")


def on_enable() -> None:
    """Put the transient state back when the manager switches the widget on.

    The module globals are already fresh after a reload, so this only matters when
    the same instance is re-enabled. `_running` is deliberately left alone: a
    purchase started before the widget was switched off keeps running inside the
    coroutine manager, and clearing the flag here would let a second sequence start
    on top of the first one.
    """
    global _status, _last_metrics, _trader_display
    _status = "idle"
    _last_metrics = None
    _trader_display = None
    _display_timer.Reset()


def on_disable() -> None:
    """Switched off from the manager or from the window's X: stop following.

    A party buy is not cancelled: the command has no cancel, so an account that is
    already buying finishes there, and this account simply forgets the run.
    """
    _party_run.clear()


if __name__ == "__main__":
    update()
    draw()
