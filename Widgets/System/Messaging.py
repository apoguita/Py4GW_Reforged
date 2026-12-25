import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone

import Py4GW
import ctypes

from Py4GWCoreLib.HeroAI.cache_data import CacheData
from Py4GWCoreLib import GLOBAL_CACHE, Player, Map, Agent, Effects, Inventory, Party
from Py4GWCoreLib import ActionQueueManager
from Py4GWCoreLib import CombatPrepSkillsType
from Py4GWCoreLib import Console
from Py4GWCoreLib import ConsoleLog
from Py4GWCoreLib.py4gwcorelib_src.system_settings.loot_filters import LootFilters
import PyImGui
import PySystem
from Py4GWCoreLib import Range, TitleID
from Py4GWCoreLib import Routines
from Py4GWCoreLib import Utils, ImGui, Color, ColorPalette
from Py4GWCoreLib import SharedCommandType
from Py4GWCoreLib import UIManager
from Py4GWCoreLib import AutoPathing
from Py4GWCoreLib.GlobalCache.WhiteboardLocks import post_loot_lock, clear_loot_lock
from Py4GWCoreLib.Py4GWcorelib import Keystroke
from Py4GWCoreLib.Quest import Quest
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Widgets.Automation.Helpers import Pycons as PyconsHelper
from Widgets.Automation.Helpers.Pycons import pycons_should_consume_broadcast_item
from Py4GWCoreLib.py4gwcorelib_src.WidgetManager import get_widget_handler
from Py4GWCoreLib.GlobalCache.shared_memory_src.SharedMessageStruct import SharedMessageStruct
from Py4GWCoreLib.GlobalCache.shared_memory_src.Globals import SHMEM_MAX_NUMBER_OF_SKILLS
from Py4GWCoreLib.Item import has_active_party_summon, has_summoning_sickness

cached_data = CacheData()


MODULE_NAME = "Messaging"
MODULE_ICON = "Assets/Textures/Module_Icons/Messaging.png"
OPTIONAL = False

SUMMON_SPIRITS_LUXON = "Summon_Spirits_luxon"
SUMMON_SPIRITS_KURZICK = "Summon_Spirits_kurzick"
ARMOR_OF_UNFEELING = "Armor_of_Unfeeling"

width, height = 0, 0

# Merchant serialization lock: prevents concurrent merchant coroutines from
# issuing conflicting movement/interaction packets that crash the GW client.
# ProcessMessages() dispatches a new coroutine every frame, so without this
# lock, rapid ShMem dispatches create multiple simultaneous coroutines.
_merchant_busy: bool = False
MERCHANT_RULES_WIDGET_NAME = "Merchant Rules"
PYCONS_WIDGET_NAME = "Pycons"
_pcon_last_exec_ms_by_signature: dict[tuple[str, tuple[int, int, int, int]], int] = {}
PCON_EXEC_DEDUP_MS = 500
_pending_widget_enables: list[str] = []

# Resign can currently be broadcast more than once by multibox wrappers during
# the same transition. Only the first request should issue /resign on a client.
_RESIGN_DEDUP_MS = 2_500
_last_resign_ms_by_email: dict[str, int] = {}

_MESSAGE_TYPE_OPTIONS = tuple(
    command for command in SharedCommandType
    if command not in (
        SharedCommandType.NoCommand,
        SharedCommandType.AccountSettingsSync,
        SharedCommandType.AccountSettingsSyncResult,
    )
)
_message_recipient_index = 0
_message_type_index = next(
    (index for index, command in enumerate(_MESSAGE_TYPE_OPTIONS) if command is SharedCommandType.BroadcastChatCommand),
    0,
)
_message_params = [0.0, 0.0, 0.0, 0.0]
_message_extra_data = ["", "", "", ""]
_message_filter_text = ""
_message_status_filter_index = 0
_message_account_filter_index = 0
_selected_message_index: int | None = None
_message_status_text = ""
_MESSAGING_WINDOW_MIN_SIZE = (720.0, 500.0)
_MESSAGING_WINDOW_MAX_SIZE = (float("inf"), float("inf"))
_MESSAGE_HISTORY_LIMIT = 1000
_message_history_direction_index = 0
_message_history_filter_text = ""


@dataclass(frozen=True)
class MessageHistoryEntry:
    sequence: int
    timestamp: int
    sender: str
    receiver: str
    command: str
    params: tuple[float, float, float, float]
    extra_data: tuple[str, str, str, str]
    direction: str
    status: str


_message_history: deque[MessageHistoryEntry] = deque(maxlen=_MESSAGE_HISTORY_LIMIT)
_message_history_sequence = 0


def _extra_data(message: SharedMessageStruct) -> tuple[str, str, str, str]:
    """Extract the four ExtraData fields from a SharedMessageStruct as plain strings."""
    values: list[str] = []
    for raw in message.ExtraData:
        try:
            values.append(_c_wchar_array_to_str(raw))
        except Exception:
            values.append("")
    while len(values) < 4:
        values.append("")
    return values[0], values[1], values[2], values[3]


def _queue_widget_enable(widget_name: str) -> None:
    normalized = str(widget_name or "").strip()
    if not normalized:
        return
    if normalized not in _pending_widget_enables:
        _pending_widget_enables.append(normalized)


def _process_pending_widget_enables() -> None:
    if not _pending_widget_enables:
        return

    widget_name = _pending_widget_enables.pop(0)
    widget_handler = get_widget_handler()
    if widget_handler.is_widget_enabled(widget_name):
        return

    try:
        widget_handler.enable_widget(widget_name)
        if widget_name == "HeroAI":
            # WidgetHandler.enable_widget() already forces HeroAI options for the
            # local account. Do not touch the options a second time here.
            pass
    except Exception as exc:
        ConsoleLog(MODULE_NAME, f"Deferred EnableWidget('{widget_name}') failed: {exc}", Console.MessageType.Error, False)


class HeroAIoptions:
    def __init__(self):
        self.Following = False
        self.Avoidance = False
        self.Looting = False
        self.Targeting = False
        self.Combat = False
        self.Skills: list[bool] = [False] * SHMEM_MAX_NUMBER_OF_SKILLS


hero_ai_snapshots: dict[str, list[HeroAIoptions]] = {}

combat_prep_first_skills_check = True
hero_ai_has_ritualist_skills = False
hero_ai_has_paragon_skills = False

def _c_wchar_array_to_str(arr: ctypes.Array) -> str:
        """Convert c_wchar array back to Python str, stopping at null terminator."""
        return "".join(ch for ch in arr if ch != '\0').rstrip()


# Reply cache lives on GLOBAL_CACHE (singleton). A plain module-level dict
# would split when Py4GW reloads this widget under a synthetic module name.
def _inventory_cache() -> dict:
    cache = getattr(GLOBAL_CACHE, "_inventory_count_cache", None)
    if cache is None:
        cache = {}
        GLOBAL_CACHE._inventory_count_cache = cache
    return cache


def get_inventory_count(sender_email: str, model_id_min: int, model_id_max: int) -> int:
    return _inventory_cache().get(
        (sender_email, int(model_id_min), int(model_id_max)), -1
    )


def reset_inventory_count(sender_email: str, model_id_min: int, model_id_max: int) -> None:
    _inventory_cache().pop(
        (sender_email, int(model_id_min), int(model_id_max)), None
    )


def _inventory_state_cache() -> dict:
    cache = getattr(GLOBAL_CACHE, "_inventory_state_query_cache", None)
    if cache is None:
        cache = {}
        GLOBAL_CACHE._inventory_state_query_cache = cache
    return cache


def get_inventory_state(sender_email: str, request_id: str):
    """Return (occupied, capacity, id_kits, salvage_kits) for a completed query."""
    return _inventory_state_cache().get(
        (str(sender_email or "").strip(), str(request_id or "").strip())
    )


def reset_inventory_state(sender_email: str, request_id: str) -> None:
    _inventory_state_cache().pop(
        (str(sender_email or "").strip(), str(request_id or "").strip()),
        None,
    )


def _get_merchant_rules_widget():
    widget_handler = get_widget_handler()
    for widget_name in ("MerchantRules", MERCHANT_RULES_WIDGET_NAME):
        widget_info = widget_handler.get_widget_info(widget_name)
        if not widget_info or not getattr(widget_info, "module", None):
            continue
        widget_instance = getattr(widget_info.module, "WIDGET_INSTANCE", None)
        if widget_instance is not None:
            return widget_instance
    return None


def _get_pycons_widget_module():
    widget_handler = get_widget_handler()
    widget_info = widget_handler.get_widget_info(PYCONS_WIDGET_NAME)
    if not widget_info:
        return None
    if not bool(getattr(widget_info, "enabled", False)):
        return None
    return getattr(widget_info, "module", None)


def _message_type_name(command: SharedCommandType | None) -> str:
    if command is None:
        return "Unknown"
    return command.name.replace("_", " ")


def _message_command(message: SharedMessageStruct) -> SharedCommandType | None:
    try:
        return SharedCommandType(int(message.Command))
    except (TypeError, ValueError):
        return None


def _record_message_history(
    sender: str,
    receiver: str,
    command: SharedCommandType | None,
    params: tuple[float, float, float, float],
    extra_data: tuple[str, str, str, str],
    direction: str,
    status: str,
) -> None:
    global _message_history_sequence

    _message_history_sequence += 1
    _message_history.append(
        MessageHistoryEntry(
            sequence=_message_history_sequence,
            timestamp=int(PySystem.get_tick_count64()),
            sender=str(sender or ""),
            receiver=str(receiver or ""),
            command=_message_type_name(command),
            params=params,
            extra_data=extra_data,
            direction=direction,
            status=status,
        )
    )


def _record_received_message(message: SharedMessageStruct) -> None:
    params = (
        float(message.Params[0]),
        float(message.Params[1]),
        float(message.Params[2]),
        float(message.Params[3]),
    )
    _record_message_history(
        str(message.SenderEmail or ""),
        str(message.ReceiverEmail or ""),
        _message_command(message),
        params,
        _message_extra_values(message),
        "Received",
        "Dispatched",
    )


def _history_payload_summary(entry: MessageHistoryEntry) -> str:
    params = ", ".join(f"{value:g}" for value in entry.params if value != 0.0)
    extras = ", ".join(value for value in entry.extra_data if value)
    parts = []
    if params:
        parts.append(f"params: {params}")
    if extras:
        parts.append(f"extra: {extras}")
    return " | ".join(parts) if parts else "-"


def _message_recipients(messages: list[tuple[int, SharedMessageStruct]]) -> list[str]:
    current_email = str(Player.GetAccountEmail() or "").strip()
    recipients = {current_email} if current_email else set()
    for _, message in messages:
        sender = str(message.SenderEmail or "").strip()
        receiver = str(message.ReceiverEmail or "").strip()
        if sender:
            recipients.add(sender)
        if receiver:
            recipients.add(receiver)
    recipients.discard("")
    recipients.discard(current_email)
    return ["All other accounts", "Current account", *sorted(recipients)]


def _message_extra_values(message: SharedMessageStruct) -> tuple[str, str, str, str]:
    return _extra_data(message)


def _message_payload_summary(message: SharedMessageStruct) -> str:
    params = ", ".join(f"{float(value):g}" for value in message.Params if float(value) != 0.0)
    extras = ", ".join(value for value in _message_extra_values(message) if value)
    parts = []
    if params:
        parts.append(f"params: {params}")
    if extras:
        parts.append(f"extra: {extras}")
    return " | ".join(parts) if parts else "—"


def _message_age_text(message: SharedMessageStruct) -> str:
    try:
        timestamp = int(message.Timestamp)
        if timestamp <= 0:
            return "—"
        age_ms = max(0, int(PySystem.get_tick_count64()) - timestamp)
        if age_ms < 1000:
            return f"{age_ms}ms"
        if age_ms < 60_000:
            return f"{age_ms // 1000}s"
        return f"{age_ms // 60_000}m"
    except (TypeError, ValueError):
        return "—"


def _send_message_to_recipients(
    command: SharedCommandType,
    recipient: str,
    params: tuple[float, float, float, float],
    extra_data: tuple[str, str, str, str],
) -> int:
    sender_email = str(Player.GetAccountEmail() or "").strip()
    if not sender_email:
        return 0

    if command is SharedCommandType.BroadcastChatCommand and recipient == "All other accounts":
        chat_command = extra_data[0].strip().lstrip("/").strip()
        if not chat_command:
            return 0
        Player.SendChatCommand(chat_command)

    if recipient == "All other accounts":
        account_emails = [
            str(account.AccountEmail or "").strip()
            for account in GLOBAL_CACHE.ShMem.GetAllAccountData()
        ]
        recipients = [email for email in account_emails if email and email != sender_email]
    elif recipient == "Current account":
        recipients = [sender_email]
    else:
        recipients = [recipient] if recipient else []

    sent = 0
    for receiver_email in dict.fromkeys(recipients):
        if GLOBAL_CACHE.ShMem.SendMessage(sender_email, receiver_email, command, params, extra_data) >= 0:
            sent += 1
            _record_message_history(
                sender_email,
                receiver_email,
                command,
                params,
                extra_data,
                "Sent",
                "Queued",
            )
    return sent


def _draw_send_message_section(messages: list[tuple[int, SharedMessageStruct]]) -> None:
    global _message_recipient_index, _message_type_index, _message_status_text

    PyImGui.set_next_item_open(True, PyImGui.ImGuiCond.Once)
    if not PyImGui.collapsing_header("Send Message##messaging_send_section"):
        return

    recipients = _message_recipients(messages)
    _message_recipient_index = min(_message_recipient_index, len(recipients) - 1)
    _message_recipient_index = PyImGui.combo(
        "Recipient##messaging_sender_recipient", _message_recipient_index, recipients
    )

    command_names = [_message_type_name(command) for command in _MESSAGE_TYPE_OPTIONS]
    _message_type_index = min(_message_type_index, len(command_names) - 1)
    _message_type_index = PyImGui.combo("Message Type##messaging_sender_type", _message_type_index, command_names)
    selected_command = _MESSAGE_TYPE_OPTIONS[_message_type_index]

    if selected_command is SharedCommandType.BroadcastChatCommand:
        _message_extra_data[0] = PyImGui.input_text(
            "Chat Command##messaging_sender_command",
            _message_extra_data[0],
        )
        PyImGui.text("A leading slash is optional. Broadcast sends locally and to other accounts.")
    else:
        if PyImGui.collapsing_header("Numeric Parameters##messaging_sender_params"):
            for index in range(4):
                _message_params[index] = PyImGui.input_float(
                    f"Param {index + 1}##messaging_sender_param_{index}",
                    _message_params[index],
                )

        if PyImGui.collapsing_header("Extra Data##messaging_sender_extra"):
            for index in range(4):
                _message_extra_data[index] = PyImGui.input_text(
                    f"Extra {index + 1}##messaging_sender_extra_{index}",
                    _message_extra_data[index],
                )

    if PyImGui.button("Send Message##messaging_sender_submit"):
        recipient = recipients[_message_recipient_index]
        params = (
            float(_message_params[0]),
            float(_message_params[1]),
            float(_message_params[2]),
            float(_message_params[3]),
        )
        extra_data = (
            str(_message_extra_data[0]),
            str(_message_extra_data[1]),
            str(_message_extra_data[2]),
            str(_message_extra_data[3]),
        )
        if selected_command is SharedCommandType.BroadcastChatCommand and not extra_data[0].strip():
            _message_status_text = "Enter a chat command before sending."
        else:
            sent = _send_message_to_recipients(selected_command, recipient, params, extra_data)
            _message_status_text = f"Message queued for {sent} account(s)."

    if _message_status_text:
        PyImGui.text(_message_status_text)


def _draw_message_queue(messages: list[tuple[int, SharedMessageStruct]]) -> None:
    global _message_filter_text, _message_status_filter_index, _message_account_filter_index, _selected_message_index

    PyImGui.set_next_item_open(True, PyImGui.ImGuiCond.Once)
    if not PyImGui.collapsing_header("Message Queue##messaging_queue_section"):
        return

    _message_filter_text = PyImGui.input_text("Search##messaging_queue_search", _message_filter_text)
    PyImGui.same_line()
    status_options = ["All", "Pending", "Running"]
    _message_status_filter_index = PyImGui.combo(
        "Status##messaging_queue_status",
        min(_message_status_filter_index, len(status_options) - 1),
        status_options,
    )

    account_options = ["All accounts", "Current account", *_message_recipients(messages)[2:]]
    _message_account_filter_index = PyImGui.combo(
        "Account##messaging_queue_account",
        min(_message_account_filter_index, len(account_options) - 1),
        account_options,
    )

    query = _message_filter_text.strip().lower()
    selected_account = account_options[_message_account_filter_index]
    filtered_messages: list[tuple[int, SharedMessageStruct]] = []
    for index, message in messages:
        command = _message_command(message)
        state = "Running" if message.Running else "Pending"
        sender = str(message.SenderEmail or "")
        receiver = str(message.ReceiverEmail or "")
        searchable = f"{sender} {receiver} {_message_type_name(command)} {_message_payload_summary(message)}".lower()
        account_matches = selected_account == "All accounts" or (
            selected_account == "Current account" and receiver == Player.GetAccountEmail()
        ) or selected_account in (sender, receiver)
        status_matches = _message_status_filter_index == 0 or state == status_options[_message_status_filter_index]
        if account_matches and status_matches and (not query or query in searchable):
            filtered_messages.append((index, message))

    if not filtered_messages:
        PyImGui.text("No active messages match the current filters.")
        return

    if PyImGui.begin_table(
        "messaging_queue_table",
        7,
        PyImGui.TableFlags.Borders
        | PyImGui.TableFlags.RowBg
        | PyImGui.TableFlags.SizingStretchProp
        | PyImGui.TableFlags.ScrollY,
        (0.0, 280.0),
    ):
        PyImGui.table_setup_column("State", PyImGui.TableColumnFlags.WidthFixed, 70)
        PyImGui.table_setup_column("Age", PyImGui.TableColumnFlags.WidthFixed, 55)
        PyImGui.table_setup_column("Sender", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Receiver", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Type", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Payload", PyImGui.TableColumnFlags.WidthStretch, 1.5)
        PyImGui.table_setup_column("Action", PyImGui.TableColumnFlags.WidthFixed, 70)
        PyImGui.table_headers_row()

        for index, message in filtered_messages:
            command = _message_command(message)
            state = "Running" if message.Running else "Pending"
            PyImGui.table_next_row()
            PyImGui.table_next_column()
            if PyImGui.selectable(
                f"{state}##messaging_row_{index}",
                _selected_message_index == index,
                PyImGui.SelectableFlags.NoFlag,
                (0.0, 0.0),
            ):
                _selected_message_index = index
            PyImGui.table_next_column()
            PyImGui.text(_message_age_text(message))
            PyImGui.table_next_column()
            PyImGui.text(str(message.SenderEmail or "—"))
            PyImGui.table_next_column()
            PyImGui.text(str(message.ReceiverEmail or "—"))
            PyImGui.table_next_column()
            PyImGui.text(_message_type_name(command))
            PyImGui.table_next_column()
            PyImGui.text(_message_payload_summary(message))
            PyImGui.table_next_column()
            if PyImGui.button(f"Finish##messaging_finish_{index}"):
                GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
                if _selected_message_index == index:
                    _selected_message_index = None
        PyImGui.end_table()


def _draw_selected_message(messages: list[tuple[int, SharedMessageStruct]]) -> None:
    if _selected_message_index is None:
        return

    selected = next((message for index, message in messages if index == _selected_message_index), None)
    if selected is None:
        return

    PyImGui.set_next_item_open(True, PyImGui.ImGuiCond.Once)
    if not PyImGui.collapsing_header("Selected Message##messaging_selected_section"):
        return

    command = _message_command(selected)
    PyImGui.text(f"State: {'Running' if selected.Running else 'Pending'}")
    PyImGui.text(f"Sender: {selected.SenderEmail}")
    PyImGui.text(f"Receiver: {selected.ReceiverEmail}")
    PyImGui.text(f"Command: {_message_type_name(command)}")
    PyImGui.text(f"Params: {', '.join(str(value) for value in selected.Params)}")
    PyImGui.text_wrapped(f"Extra data: {', '.join(_message_extra_values(selected))}")
    PyImGui.text(f"Timestamp: {selected.Timestamp}")


def _history_age_text(entry: MessageHistoryEntry) -> str:
    age_ms = max(0, int(PySystem.get_tick_count64()) - entry.timestamp)
    if age_ms < 1000:
        return f"{age_ms}ms"
    if age_ms < 60_000:
        return f"{age_ms // 1000}s"
    return f"{age_ms // 60_000}m"


def _draw_message_history() -> None:
    global _message_history_direction_index, _message_history_filter_text

    PyImGui.set_next_item_open(False, PyImGui.ImGuiCond.Once)
    if not PyImGui.collapsing_header("Session History##messaging_history_section"):
        return

    _message_history_filter_text = PyImGui.input_text(
        "Search##messaging_history_search", _message_history_filter_text
    )
    PyImGui.same_line()
    direction_options = ["All", "Sent", "Received"]
    _message_history_direction_index = PyImGui.combo(
        "Direction##messaging_history_direction",
        min(_message_history_direction_index, len(direction_options) - 1),
        direction_options,
    )
    PyImGui.same_line()
    if PyImGui.button("Clear##messaging_history_clear"):
        _message_history.clear()

    query = _message_history_filter_text.strip().lower()
    selected_direction = direction_options[_message_history_direction_index]
    entries = []
    for entry in reversed(_message_history):
        searchable = (
            f"{entry.sender} {entry.receiver} {entry.command} "
            f"{entry.direction} {entry.status} {_history_payload_summary(entry)}"
        ).lower()
        if selected_direction != "All" and entry.direction != selected_direction:
            continue
        if query and query not in searchable:
            continue
        entries.append(entry)

    if not entries:
        PyImGui.text("No runtime history entries match the current filters.")
        PyImGui.text(f"Runtime history capacity: {_MESSAGE_HISTORY_LIMIT} entries.")
        return

    if PyImGui.begin_table(
        "messaging_history_table",
        7,
        PyImGui.TableFlags.Borders
        | PyImGui.TableFlags.RowBg
        | PyImGui.TableFlags.SizingStretchProp
        | PyImGui.TableFlags.ScrollY,
        (0.0, 240.0),
    ):
        PyImGui.table_setup_column("Age", PyImGui.TableColumnFlags.WidthFixed, 55)
        PyImGui.table_setup_column("Direction", PyImGui.TableColumnFlags.WidthFixed, 75)
        PyImGui.table_setup_column("Sender", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Receiver", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Type", PyImGui.TableColumnFlags.WidthStretch, 1.0)
        PyImGui.table_setup_column("Status", PyImGui.TableColumnFlags.WidthFixed, 80)
        PyImGui.table_setup_column("Payload", PyImGui.TableColumnFlags.WidthStretch, 1.5)
        PyImGui.table_headers_row()

        for entry in entries:
            PyImGui.table_next_row()
            PyImGui.table_next_column()
            PyImGui.text(_history_age_text(entry))
            PyImGui.table_next_column()
            PyImGui.text(entry.direction)
            PyImGui.table_next_column()
            PyImGui.text(entry.sender or "-")
            PyImGui.table_next_column()
            PyImGui.text(entry.receiver or "-")
            PyImGui.table_next_column()
            PyImGui.text(entry.command)
            PyImGui.table_next_column()
            PyImGui.text(entry.status)
            PyImGui.table_next_column()
            PyImGui.text(_history_payload_summary(entry))
        PyImGui.end_table()

    PyImGui.text(f"Runtime history: {len(_message_history)} / {_MESSAGE_HISTORY_LIMIT} entries.")

# region ImGui
def configure():
    DrawWindow()
    
def tooltip():
    PyImGui.begin_tooltip()

    # Title
    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored("Messaging", title_color.to_tuple_normalized())
    ImGui.pop_font()
    red = ColorPalette.GetColor("red")
    PyImGui.text_colored("This is a system Widget, deactivating it will cause issues.", red.to_tuple_normalized())
    PyImGui.separator()

    # Description
    #ellaborate a better description 
    PyImGui.text("This widget provides a comprehensive interface")
    PyImGui.text("for monitoring and managing messages exchanged")
    PyImGui.text("between accounts on your system using the shared")
    PyImGui.text("memory messaging system.")
    
    PyImGui.spacing()

    # Features
    PyImGui.text_colored("Features:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("View incoming messages")
    PyImGui.bullet_text("Mark messages as finished")
    PyImGui.bullet_text("Supports various message commands")

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    # Credits
    PyImGui.text_colored("Credits:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Developed by Apo")
    PyImGui.bullet_text("Contributors: Mark, frenkey, aC")

    PyImGui.end_tooltip()


def DrawWindow():
    PyImGui.set_next_window_size_constraints(_MESSAGING_WINDOW_MIN_SIZE, _MESSAGING_WINDOW_MAX_SIZE)
    if PyImGui.begin(MODULE_NAME):
        account_email = Player.GetAccountEmail()
        messages = GLOBAL_CACHE.ShMem.GetAllMessages()
        pending_count = sum(1 for _, message in messages if not message.Running)
        running_count = sum(1 for _, message in messages if message.Running)
        PyImGui.text(f"Account: {account_email}")
        PyImGui.text(
            f"Active messages: {len(messages)}    Pending: {pending_count}    "
            f"Running: {running_count}    Runtime history: {len(_message_history)}"
        )

        _draw_send_message_section(messages)
        _draw_message_queue(messages)
        _draw_selected_message(messages)
        _draw_message_history()

    PyImGui.end()


# endregion
# region HeroAI Snapshot
_heroai_holds: dict[str, int] = {}
# account -> {owner: expires_at_ms} for holds taken as a lease (see AcquireHeroAIHold).
_heroai_leases: dict[str, dict[str, int]] = {}

def SnapshotHeroAIOptions(account_email: str) -> bool:
    """Capture the current options before a suspending command."""
    global hero_ai_snapshots
    if not account_email:
        return False
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
    if hero_ai_options is None:
        return False
    
    data: HeroAIoptions = HeroAIoptions()
    data.Following = hero_ai_options.Following
    data.Avoidance = hero_ai_options.Avoidance
    data.Looting = hero_ai_options.Looting
    data.Targeting = hero_ai_options.Targeting
    data.Combat = hero_ai_options.Combat
    for skill_index in range(SHMEM_MAX_NUMBER_OF_SKILLS):
        data.Skills[skill_index] = bool(hero_ai_options.Skills[skill_index])

    hero_ai_snapshots.setdefault(account_email, []).append(data)
    return True



def RestoreHeroAISnapshot(account_email: str):
    global hero_ai_snapshots
    if not account_email:
        return
    account_snapshots = hero_ai_snapshots.get(account_email, [])
    if not account_snapshots:
        EnableHeroAIOptions(account_email)  # If no snapshot, just enable everything to be safe
        ConsoleLog(MODULE_NAME, "No Hero AI snapshot found, enabling all options as fallback.", Console.MessageType.Warning, True)
        return
    
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
    if hero_ai_options is None:
        return
    
    last_state = account_snapshots[-1]

    hero_ai_options.Following = last_state.Following
    hero_ai_options.Avoidance = last_state.Avoidance
    hero_ai_options.Looting = last_state.Looting
    hero_ai_options.Targeting = last_state.Targeting
    hero_ai_options.Combat = last_state.Combat
    for skill_index in range(SHMEM_MAX_NUMBER_OF_SKILLS):
        hero_ai_options.Skills[skill_index] = bool(last_state.Skills[skill_index])
    account_snapshots.pop()
    if not account_snapshots:
        hero_ai_snapshots.pop(account_email, None)


_HERO_AI_SUSPENDING_COMMANDS = {
    SharedCommandType.PixelStack,
    SharedCommandType.BruteForceUnstuck,
    SharedCommandType.InteractWithTarget,
    SharedCommandType.TakeDialogWithTarget,
    SharedCommandType.SendDialogToTarget,
    SharedCommandType.SendDialog,
    SharedCommandType.GetBlessing,
    SharedCommandType.MerchantItems,
    SharedCommandType.MerchantMaterials,
    SharedCommandType.OpenChest,
    SharedCommandType.PickUpLoot,
    SharedCommandType.UseSkill,
    SharedCommandType.DisableHeroAI,
    SharedCommandType.UseSkillCombatPrep,
}


def _hero_ai_options_all_disabled(account_email: str) -> bool:
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
    if hero_ai_options is None:
        return False
    return not any([
        bool(hero_ai_options.Following),
        bool(hero_ai_options.Avoidance),
        bool(hero_ai_options.Looting),
        bool(hero_ai_options.Targeting),
        bool(hero_ai_options.Combat),
    ])


def _has_active_hero_ai_suspending_message(account_email: str) -> bool:
    for _, message in GLOBAL_CACHE.ShMem.GetAllMessages():
        if message is None:
            continue
        if not getattr(message, "Active", False):
            continue
        if getattr(message, "ReceiverEmail", "") != account_email:
            continue
        if getattr(message, "Command", None) in _HERO_AI_SUSPENDING_COMMANDS:
            return True
    return False


def HealStaleHeroAISnapshot(account_email: str) -> None:
    global hero_ai_snapshots
    if not account_email:
        return

    if int(_heroai_holds.get(str(account_email), 0)) > 0:
        return

    account_snapshots = hero_ai_snapshots.get(account_email, [])
    if not account_snapshots:
        return

    if _has_active_hero_ai_suspending_message(account_email):
        return
    if GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email) is None:
        return

    restored = False
    while hero_ai_snapshots.get(account_email) and _hero_ai_options_all_disabled(account_email):
        RestoreHeroAISnapshot(account_email)
        restored = True

    if restored:
        ConsoleLog(
            MODULE_NAME,
            "Restored Hero AI options after detecting stale suspended-message state.",
            Console.MessageType.Warning,
            True,
        )

    if hero_ai_snapshots.get(account_email):
        hero_ai_snapshots.pop(account_email, None)



def DisableHeroAIOptions(account_email: str):
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
    if hero_ai_options is None:
        return

    hero_ai_options.Following = False
    hero_ai_options.Avoidance = False
    hero_ai_options.Looting = False
    hero_ai_options.Targeting = False
    hero_ai_options.Combat = False



def EnableHeroAIOptions(account_email: str):
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
    if hero_ai_options is None:
        return

    hero_ai_options.Following = True
    hero_ai_options.Avoidance = True
    hero_ai_options.Looting = True
    hero_ai_options.Targeting = True
    hero_ai_options.Combat = True



# endregion

def _heroai_now_ms() -> int:
    return int(PySystem.get_tick_count64())


def _acquire_heroai_hold(normalized: str) -> None:
    existing_holds = int(_heroai_holds.get(normalized, 0))
    _heroai_holds[normalized] = existing_holds + 1
    if existing_holds > 0:
        return
    snapshot_taken = False
    try:
        SnapshotHeroAIOptions(normalized)
        snapshot_taken = True
        DisableHeroAIOptions(normalized)
    except Exception:
        restoration_deferred = False
        if snapshot_taken:
            try:
                RestoreHeroAISnapshot(normalized)
            except Exception:
                restoration_deferred = True
        if not restoration_deferred:
            _heroai_holds.pop(normalized, None)
        raise


def _release_heroai_hold(normalized: str) -> None:
    existing_holds = int(_heroai_holds.get(normalized, 0))
    if existing_holds <= 0:
        return
    if existing_holds > 1:
        _heroai_holds[normalized] = existing_holds - 1
        return
    RestoreHeroAISnapshot(normalized)
    _heroai_holds.pop(normalized, None)


def AcquireHeroAIHold(account_email: str, owner: str = "", lease_ms: int = 0) -> None:
    """Suspend through the existing snapshot owner until its final hold releases.

    With ``owner`` and ``lease_ms`` the hold is a lease: calling again with the same owner
    renews it, and if it is not renewed in time Messaging releases it on its own
    (``ExpireHeroAIHolds``), so HeroAI comes back even if the holder stopped or crashed.
    Without them the hold lasts until ``ReleaseHeroAIHold``.
    """
    normalized = str(account_email or "")
    if not normalized:
        return
    leased = bool(owner) and int(lease_ms) > 0
    if leased:
        leases = _heroai_leases.get(normalized, {})
        if owner in leases:
            leases[owner] = _heroai_now_ms() + int(lease_ms)
            return
    _acquire_heroai_hold(normalized)
    if leased:
        _heroai_leases.setdefault(normalized, {})[owner] = _heroai_now_ms() + int(lease_ms)


def ReleaseHeroAIHold(account_email: str, owner: str = "") -> None:
    normalized = str(account_email or "")
    if not normalized:
        return
    if owner:
        leases = _heroai_leases.get(normalized, {})
        if owner not in leases:
            return
        # Release first: if the restore fails the lease stays, and expiry retries it.
        if GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(normalized) is None:
            raise RuntimeError(f"HeroAI options for {normalized} are unavailable")
        _release_heroai_hold(normalized)
        leases.pop(owner, None)
        if not leases:
            _heroai_leases.pop(normalized, None)
        return
    _release_heroai_hold(normalized)


def ExpireHeroAIHolds() -> None:
    """Release every lease that was not renewed in time and bring HeroAI back."""
    now = _heroai_now_ms()
    for account_email, leases in list(_heroai_leases.items()):
        for owner, expires_at in list(leases.items()):
            if int(expires_at) > now:
                continue
            try:
                ReleaseHeroAIHold(account_email, owner)
                ConsoleLog(
                    MODULE_NAME,
                    f"HeroAI hold '{owner}' was not renewed in time; released it.",
                    Console.MessageType.Warning,
                    True,
                )
            except Exception as exc:
                leases[owner] = now + 1_000  # retry once a second, not every frame
                ConsoleLog(
                    MODULE_NAME,
                    f"Could not release expired HeroAI hold '{owner}': {exc}; retrying.",
                    Console.MessageType.Warning,
                    True,
                )


# region InviteToParty


def InviteToParty(index :int, message: SharedMessageStruct):
    # ConsoleLog(MODULE_NAME, f"Processing InviteToParty message: {message}", Console.MessageType.Info)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.Party.Players.InvitePlayer(sender_data.AgentData.CharacterName)
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "InviteToParty message processed and finished.", Console.MessageType.Info, False)


# endregion


# region LeaveParty
def LeaveParty(index: int, message: SharedMessageStruct):
    # ConsoleLog(MODULE_NAME, f"Processing LeaveParty message: {message}", Console.MessageType.Info)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    GLOBAL_CACHE.Party.LeaveParty()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "LeaveParty message processed and finished.", Console.MessageType.Info, False)


# endregion

# region TravelToMap


def TravelToMap(index: int, message: SharedMessageStruct):
    # ConsoleLog(MODULE_NAME, f"Processing TravelToMap message: {message}", Console.MessageType.Info)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    map_id = int(message.Params[0])
    map_region = int(message.Params[1])
    map_district = int(message.Params[2])
    language = int(message.Params[3])

    yield from Routines.Yield.Map.TravelToRegion(map_id, map_region, map_district, language=language, log=True)
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "TravelToMap message processed and finished.", Console.MessageType.Info, False)


# endregion

# region Resign
def _is_resign_sender_in_local_party(sender_email: str, local_email: str) -> bool:
    party = GLOBAL_CACHE.Party
    if not sender_email or not party.IsPartyLoaded():
        return False

    local_agent_id = Player.GetAgentID()
    if local_agent_id <= 0:
        return False

    roster = {
        party.Players.GetAgentIDByLoginNumber(member.login_number): member.login_number
        for member in party.GetPlayers()
    }
    if local_agent_id not in roster:
        return False
    if sender_email == local_email:
        return True

    sender = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(sender_email)
    if sender is None or not sender.IsSlotActive or not sender.IsAccount:
        return False

    party_id = party.GetPartyID()
    if party_id <= 0 or sender.AgentPartyData.PartyID != party_id:
        return False

    sender_map = sender.AgentData.Map
    if (sender_map.MapID, sender_map.Region, sender_map.District, sender_map.Language) != (
        Map.GetMapID(), Map.GetRegion()[0], Map.GetDistrict(), Map.GetLanguage()[0],
    ):
        return False

    agent_id = sender.AgentData.AgentID
    character_name = sender.AgentData.CharacterName
    if agent_id <= 0 or agent_id == local_agent_id or not character_name:
        return False

    # Numeric IDs can agree across instances. Confirm the sender against the
    # receiver's current player roster before issuing /resign.
    return (
        agent_id in roster
        and party.Players.GetPlayerNameByLoginNumber(roster[agent_id]) == character_name
    )


def Resign(index: int, message: SharedMessageStruct):
    if not Routines.Checks.Map.MapValid():
        ConsoleLog(MODULE_NAME, "Map is not valid, cannot process resign message.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    receiver_email = str(message.ReceiverEmail or "").strip()
    sender_email = str(message.SenderEmail or "").strip()
    local_email = str(Player.GetAccountEmail() or "").strip()
    if (
        not local_email
        or receiver_email != local_email
        or not _is_resign_sender_in_local_party(sender_email, local_email)
    ):
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        ConsoleLog(MODULE_NAME, "Ignored shared Resign: sender is not confirmed in the local party.", Console.MessageType.Warning)
        return

    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    now_ms = int(time.monotonic() * 1000.0)
    last_ms = int(_last_resign_ms_by_email.get(receiver_email, 0) or 0)

    # Multibox Resign can currently reach a follower twice in rapid succession
    # (remote broadcast, then an include_self broadcast). Suppress the duplicate
    # instead of issuing several /resign commands during the same map transition.
    if last_ms > 0 and (now_ms - last_ms) < _RESIGN_DEDUP_MS:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        ConsoleLog(
            MODULE_NAME,
            f"Duplicate Resign ignored for {receiver_email or 'local client'} ({now_ms - last_ms} ms after previous request).",
            Console.MessageType.Info,
            False,
        )
        return

    _last_resign_ms_by_email[receiver_email] = now_ms

    # One received SharedCommandType.Resign -> one /resign command.
    Player.SendChatCommand("resign")
    yield from Routines.Yield.wait(100)

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "Resign message processed and finished.", Console.MessageType.Info, False)
# endregion

# region BroadcastChatCommand
def BroadcastChatCommand(index: int, message: SharedMessageStruct):
    """Execute a chat command received from the Messaging broadcast UI."""
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    command = _extra_data(message)[0].strip().lstrip("/").strip()
    if command:
        Player.SendChatCommand(command)
        ConsoleLog(MODULE_NAME, f"Broadcast chat command received: /{command}.", Console.MessageType.Info, False)
    else:
        ConsoleLog(MODULE_NAME, "Received an empty broadcast chat command.", Console.MessageType.Warning, False)

    yield from Routines.Yield.wait(1)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region PixelStack
def PixelStack(index: int, message: SharedMessageStruct):
    ConsoleLog(
        MODULE_NAME,
        f"Processing PixelStack message from {message.SenderEmail} to ({message.Params[0]}, {message.Params[1]}).",
        Console.MessageType.Info,
    )
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    def _can_process_pixelstack() -> bool:
        player_agent_id = Player.GetAgentID()
        if not player_agent_id or Agent.IsDead(player_agent_id):
            ConsoleLog(MODULE_NAME, "PixelStack aborted: player is dead.", Console.MessageType.Warning, log=True)
            return False
        if not Routines.Checks.Map.MapValid():
            ConsoleLog(MODULE_NAME, "PixelStack aborted: map is invalid.", Console.MessageType.Warning, log=True)
            return False
        return True

    if not _can_process_pixelstack():
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    SnapshotHeroAIOptions(message.ReceiverEmail)
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        if not _can_process_pixelstack():
            return
        Player.SendChatCommand("stuck")
        yield from Routines.Yield.wait(250)
        if not _can_process_pixelstack():
            return
        result = (yield from Routines.Yield.Movement.FollowPath(
            [(message.Params[0], message.Params[1])],
            tolerance=10,
            timeout=10000,
        ))
        yield from Routines.Yield.wait(100)
        if not _can_process_pixelstack():
            return

        if not result:
            ConsoleLog(MODULE_NAME, "PixelStack movement failed or timed out.", Console.MessageType.Warning, log=True)

            # --- Recovery sequence ---
            start_x, start_y = Player.GetXY()
            Player.SendChatCommand("stuck")
            # Step 1: Always walk backwards
            ConsoleLog(MODULE_NAME, "Recovery: walking backwards.", Console.MessageType.Info)
            if not _can_process_pixelstack():
                return
            yield from Routines.Yield.Movement.WalkBackwards(1500)
            # Step 2: strafe left
            ConsoleLog(MODULE_NAME, "Recovery: strafing left.", Console.MessageType.Info)
            if not _can_process_pixelstack():
                return
            yield from Routines.Yield.Movement.StrafeLeft(1500)
            # Step 3: If no movement after strafing left, strafe right
            left_x, left_y = Player.GetXY()
            if Utils.Distance((start_x, start_y), (left_x, left_y)) < 50:
                ConsoleLog(MODULE_NAME, "No movement detected, strafing right.", Console.MessageType.Info)
                if not _can_process_pixelstack():
                    return
                yield from Routines.Yield.Movement.StrafeRight(3500)  # we need to get away from that wall

        else:
            ConsoleLog(MODULE_NAME, "PixelStack movement succeeded.", Console.MessageType.Info, log=False)
    finally:
        EnableHeroAIOptions(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)


# endregion


# region BruteForceUnstuck
def BruteForceUnstuck(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing BruteForceUnstuck message: {message}", Console.MessageType.Info)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    SnapshotHeroAIOptions(message.ReceiverEmail)
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)

        # Initial stuck command
        Player.SendChatCommand("stuck")
        yield from Routines.Yield.wait(250)

        # --- Recovery sequence attempts ---
        start_x, start_y = Player.GetXY()

        # --- define wiggle helpers ---
        def wiggle_back_left():
            for _ in range(3):
                yield from Routines.Yield.Movement.WalkBackwards(250)
                yield from Routines.Yield.Movement.StrafeLeft(250)

        def wiggle_back_right():
            for _ in range(3):
                yield from Routines.Yield.Movement.WalkBackwards(250)
                yield from Routines.Yield.Movement.StrafeRight(250)

        # --- attempts dictionary ---
        attempts = [
            {"name": "backwards", "action": lambda: Routines.Yield.Movement.WalkBackwards(1000)},
            {"name": "strafe_left", "action": lambda: Routines.Yield.Movement.StrafeLeft(1000)},
            {"name": "strafe_right", "action": lambda: Routines.Yield.Movement.StrafeRight(2000)},
            {"name": "wiggle_back_left", "action": wiggle_back_left},
            {"name": "wiggle_back_right", "action": wiggle_back_right},
        ]

        for attempt in attempts:
            ConsoleLog(MODULE_NAME, f"Recovery: {attempt['name']}.", Console.MessageType.Info)
            yield from attempt["action"]()

            # Check movement
            cur_x, cur_y = Player.GetXY()
            if Utils.Distance((start_x, start_y), (cur_x, cur_y)) > 50:
                ConsoleLog(MODULE_NAME, f"Unstuck successful with {attempt['name']}.", Console.MessageType.Info)
                break
        else:
            ConsoleLog(MODULE_NAME, "All unstuck attempts failed.", Console.MessageType.Warning)

    finally:
        EnableHeroAIOptions(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region InteractWithTarget


def InteractWithTarget(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing InteractWithTarget message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    target = int(message.Params[0])
    if target == 0:
        ConsoleLog(MODULE_NAME, "Invalid target ID.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if not SnapshotHeroAIOptions(message.ReceiverEmail):
        ConsoleLog(MODULE_NAME, "Cannot capture HeroAI options; skipping NPC command.", Console.MessageType.Warning, True)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        if not (yield from _follow_interaction_target(target)):
            return
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Player.InteractAgent(target)

        ConsoleLog(MODULE_NAME, "InteractWithTarget message processed and finished.", Console.MessageType.Info, False)
    finally:
        try:
            RestoreHeroAISnapshot(message.ReceiverEmail)
        finally:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)


# endregion
def _follow_interaction_target(target: int):
    """Use the common FollowPath routine, then validate the live target range."""
    if not Agent.IsValid(target):
        ConsoleLog(MODULE_NAME, f"Interaction target {target} is no longer valid.", Console.MessageType.Warning, True)
        return False

    interaction_range = float(Range.Nearby.value)
    x, y = Agent.GetXY(target)
    deadline = time.monotonic() + 12.0
    reached = yield from Routines.Yield.Movement.FollowPath(
        [(x, y)],
        tolerance=interaction_range - 15.0,
        timeout=12_000,
        custom_exit_condition=lambda: not Agent.IsValid(target) or time.monotonic() >= deadline,
        stop_at_tolerance=True,
    )
    if not reached or not Agent.IsValid(target):
        ConsoleLog(MODULE_NAME, f"Interaction target {target}: approach failed; skipping interaction.", Console.MessageType.Warning, True)
        return False

    distance = Utils.Distance(Player.GetXY(), Agent.GetXY(target))
    if distance > interaction_range:
        ConsoleLog(MODULE_NAME, f"Interaction target {target}: still {distance:.0f} units away; skipping interaction.", Console.MessageType.Warning, True)
        return False
    return True


# region TakeDialogWithTarget
def TakeDialogWithTarget(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing TakeDialogWithTarget message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    target = int(message.Params[0])
    if target == 0:
        ConsoleLog(MODULE_NAME, "Invalid target ID.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if not SnapshotHeroAIOptions(message.ReceiverEmail):
        ConsoleLog(MODULE_NAME, "Cannot capture HeroAI options; skipping NPC command.", Console.MessageType.Warning, True)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        if not (yield from _follow_interaction_target(target)):
            return
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Player.InteractAgent(target)
        # Deprecated legacy transport name; the payload now represents the
        # 0-based automatic dialog button to press after interaction.
        yield from Routines.Yield.Player.SendAutomaticDialog(int(message.Params[1]))

        ConsoleLog(MODULE_NAME, "TakeDialogWithTarget message processed and finished.", Console.MessageType.Info, False)
    finally:
        try:
            RestoreHeroAISnapshot(message.ReceiverEmail)
        finally:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region SendDialogToTarget
def SendDialogToTarget(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing SendDialogToTarget message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    target = int(message.Params[0])
    if target == 0:
        ConsoleLog(MODULE_NAME, "Invalid target ID.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    dialog = int(message.Params[1])

    if not SnapshotHeroAIOptions(message.ReceiverEmail):
        ConsoleLog(MODULE_NAME, "Cannot capture HeroAI options; skipping NPC command.", Console.MessageType.Warning, True)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        if not (yield from _follow_interaction_target(target)):
            return
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Player.InteractAgent(target)
        yield from Routines.Yield.wait(500)
        Player.SendDialog(dialog)
        yield from Routines.Yield.wait(500)

        ConsoleLog(MODULE_NAME, "SendDialogToTarget message processed and finished.", Console.MessageType.Info, False)
    finally:
        try:
            RestoreHeroAISnapshot(message.ReceiverEmail)
        finally:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region SendDialog
def SendDialog(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing SendDialog message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    # Deprecated legacy command name retained for compatibility; this now
    # routes through the automatic dialog routine using a 0-based index.
    if not SnapshotHeroAIOptions(message.ReceiverEmail):
        ConsoleLog(MODULE_NAME, "Cannot capture HeroAI options; skipping NPC command.", Console.MessageType.Warning, True)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Player.SendAutomaticDialog(int(message.Params[0]))
        ConsoleLog(MODULE_NAME, "SendDialog message processed and finished.", Console.MessageType.Info, False)
    finally:
        try:
            RestoreHeroAISnapshot(message.ReceiverEmail)
        finally:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region GetBlessing
def GetBlessing(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    target = int(message.Params[0])
    if target == 0:
        ConsoleLog(MODULE_NAME, "Invalid target ID.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    extra0, extra1, _, _ = _extra_data(message)
    mode = extra0.strip().lower() or 'auto'

    auto_buttons: list[int] = []
    manual_dialog_id: int | None = None

    if mode == 'manual':
        manual_dialog_id = int(message.Params[1])
    else:
        raw_buttons = str(extra1 or '').strip()
        if raw_buttons:
            for part in raw_buttons.split(','):
                part = part.strip()
                if not part:
                    continue
                try:
                    auto_buttons.append(int(part))
                except ValueError:
                    continue
        if not auto_buttons:
            auto_buttons.append(int(message.Params[1]))
        if any(button < 0 for button in auto_buttons):
            ConsoleLog(MODULE_NAME, "Invalid blessing dialog button index.", Console.MessageType.Warning)
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
            return

    if not SnapshotHeroAIOptions(message.ReceiverEmail):
        ConsoleLog(MODULE_NAME, "Cannot capture HeroAI options; skipping NPC command.", Console.MessageType.Warning, True)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        if not (yield from _follow_interaction_target(target)):
            return
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Player.InteractAgent(target)
        yield from Routines.Yield.wait(250)
        if manual_dialog_id is not None:
            Player.SendDialog(manual_dialog_id)
            yield from Routines.Yield.wait(250)
        else:
            for dialog_button in auto_buttons:
                yield from Routines.Yield.Player.SendAutomaticDialog(dialog_button)

        ConsoleLog(MODULE_NAME, "GetBlessing message processed and finished.", Console.MessageType.Info, False)
    finally:
        try:
            RestoreHeroAISnapshot(message.ReceiverEmail)
        finally:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)


# endregion
# region MerchantItems
def MerchantItems(index: int, message: SharedMessageStruct):
    global _merchant_busy
    ConsoleLog(MODULE_NAME, f"Processing MerchantItems message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    # Serialize with MerchantMaterials to prevent concurrent NPC interaction conflicts
    wait_ms = 0
    while _merchant_busy and wait_ms < 120000:
        yield from Routines.Yield.wait(250)
        wait_ms += 250
    _merchant_busy = True

    def _extra_data(message: SharedMessageStruct) -> tuple[str, str, str, str]:
        values: list[str] = []
        for raw in message.ExtraData:
            try:
                values.append(_c_wchar_array_to_str(raw))
            except Exception:
                values.append("")
        while len(values) < 4:
            values.append("")
        return tuple(values[:4])

    extra0, extra1, extra2, extra3 = _extra_data(message)
    mode = extra0.strip().lower()

    if mode == "report_salvage_kits":
        # No file I/O in the router. Report the count to console; if a caller needs
        # this value it must be relayed back via a message payload and persisted by
        # the calling platform (see docs/archive/persistence/ini-manager/configparser-to-settings-migration-plan.md).
        try:
            salvage_kits_in_inv = int(GLOBAL_CACHE.Inventory.GetModelCount(ModelID.Salvage_Kit.value))
            ConsoleLog(MODULE_NAME, f"MerchantItems: salvage kits in inventory = {salvage_kits_in_inv}.", Console.MessageType.Info, False)
        finally:
            _merchant_busy = False
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    try:
        x = float(message.Params[0])
        y = float(message.Params[1])
        id_kits_target = int(message.Params[2])
        salvage_kits_target = int(message.Params[3])
    except Exception:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if id_kits_target < 0:
        id_kits_target = 0
    if salvage_kits_target < 0:
        salvage_kits_target = 0

    SnapshotHeroAIOptions(message.ReceiverEmail)
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        yield from Routines.Yield.Movement.FollowPath([(x, y)])
        yield from Routines.Yield.wait(100)
        ok = yield from Routines.Yield.Agents.InteractWithAgentXY(x, y)
        if not ok:
            ConsoleLog(MODULE_NAME, "MerchantItems: merchant NPC not found, skipping kit buy", Console.MessageType.Warning, False)
            return
        yield from Routines.Yield.wait(1200)

        yield from Routines.Yield.Merchant.RestockKitsToTarget(
            id_kits_target,
            salvage_kits_target,
            max_passes=2,
            pass_wait_ms=150,
        )
    finally:
        _merchant_busy = False
        RestoreHeroAISnapshot(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region MerchantMaterials
def MerchantMaterials(index: int, message: SharedMessageStruct):
    global _merchant_busy
    ConsoleLog(MODULE_NAME, f"Processing MerchantMaterials message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    # Serialize: wait for any concurrent merchant coroutine to finish first
    wait_ms = 0
    while _merchant_busy and wait_ms < 120000:
        yield from Routines.Yield.wait(250)
        wait_ms += 250
    _merchant_busy = True

    def _extra_data(message: SharedMessageStruct) -> tuple[str, str, str, str]:
        values: list[str] = []
        for raw in message.ExtraData:
            try:
                values.append(_c_wchar_array_to_str(raw))
            except Exception:
                values.append("")
        while len(values) < 4:
            values.append("")
        return tuple(values[:4])

    def _parse_selected_models(raw: str) -> set[int] | None:
        if not raw.strip():
            return None
        selected: set[int] = set()
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                selected.add(int(part))
            except ValueError:
                continue
        return selected or None

    def _parse_positive_int(raw: str) -> int | None:
        try:
            parsed = int(str(raw).strip())
        except Exception:
            return None
        return parsed if parsed > 0 else None

    extra0, extra1, extra2, extra3 = _extra_data(message)
    mode = extra0.strip().lower()
    selected_models = _parse_selected_models(extra1)

    def _parse_exact_quantity(raw: str, default: int = 250) -> int | None:
        value = str(raw).strip()
        if value == "":
            return int(default)
        try:
            parsed = int(value)
        except Exception:
            return int(default)
        return parsed if parsed > 0 else None

    try:
        x = float(message.Params[0])
        y = float(message.Params[1])
        start_threshold = int(message.Params[2])
        stop_threshold = int(message.Params[3])
    except Exception:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    SnapshotHeroAIOptions(message.ReceiverEmail)
    try:
        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        ConsoleLog(
            MODULE_NAME,
            (
                f"MerchantMaterials dispatch: mode={mode!r}, map_id={Map.GetMapID()}, "
                f"xy=({x:.2f}, {y:.2f}), selected_models_count={0 if selected_models is None else len(selected_models)}, "
                "max_per_item=disabled"
            ),
            Console.MessageType.Info,
            False,
        )

        if mode == "sell":
            sell_metrics = yield from Routines.Yield.Merchant.SellMaterialsAtTrader(
                x,
                y,
                selected_models=selected_models,
            )
            ConsoleLog(MODULE_NAME, f"MerchantMaterials sell metrics: {sell_metrics}", Console.MessageType.Info, False)

        elif mode == "deposit":
            deposit_metrics = yield from Routines.Yield.Merchant.DepositMaterials(
                selected_models=selected_models,
                exact_quantity=_parse_exact_quantity(extra3, default=250),
                max_deposit_items=_parse_positive_int(extra2),
            )
            ConsoleLog(MODULE_NAME, f"MerchantMaterials deposit metrics: {deposit_metrics}", Console.MessageType.Info, False)

        elif mode == "buy_ectoplasm":
            use_storage_gold = extra1.strip() == "1"
            ecto_metrics = yield from Routines.Yield.Merchant.BuyEctoplasm(
                x,
                y,
                use_storage_gold=use_storage_gold,
                start_threshold=start_threshold,
                stop_threshold=stop_threshold,
                max_ecto_to_buy=_parse_positive_int(extra2),
            )
            ConsoleLog(MODULE_NAME, f"MerchantMaterials buy_ectoplasm metrics: {ecto_metrics}", Console.MessageType.Info, False)

        elif mode == "sell_merchant_leftovers":
            # Check inventory first â€” skip NPC interaction if nothing to sell
            bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
            item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
            leftover_ids = []
            for item_id in item_array:
                if not GLOBAL_CACHE.Item.Type.IsMaterial(item_id):
                    continue
                if GLOBAL_CACHE.Item.Type.IsRareMaterial(item_id):
                    continue
                qty = int(GLOBAL_CACHE.Item.Properties.GetQuantity(item_id))
                if 0 < qty < 10:
                    leftover_ids.append(int(item_id))
            if leftover_ids:
                yield from Routines.Yield.Movement.FollowPath([(x, y)])
                yield from Routines.Yield.wait(100)
                ok = yield from Routines.Yield.Agents.InteractWithAgentXY(x, y)
                if not ok:
                    ConsoleLog(MODULE_NAME, "MerchantMaterials sell_merchant_leftovers: merchant NPC not found, skipping sell", Console.MessageType.Warning, False)
                else:
                    yield from Routines.Yield.wait(1200)
                    yield from Routines.Yield.Merchant.SellItems(leftover_ids)
                    yield from Routines.Yield.wait(300)
                    ConsoleLog(MODULE_NAME, f"MerchantMaterials sell_merchant_leftovers: sold {len(leftover_ids)} stacks", Console.MessageType.Info, False)
            else:
                ConsoleLog(MODULE_NAME, "MerchantMaterials sell_merchant_leftovers: no leftover stacks, skipping", Console.MessageType.Info, False)

        elif mode == "sell_rare_mats":
            # Parse comma-separated model IDs from extra1
            rare_model_ids: set[int] = set()
            for part in extra1.split(","):
                part = part.strip()
                if part:
                    try:
                        rare_model_ids.add(int(part))
                    except ValueError:
                        pass
            if rare_model_ids:
                yield from Routines.Yield.Movement.FollowPath([(x, y)])
                yield from Routines.Yield.wait(100)
                yield from Routines.Yield.Agents.InteractWithAgentXY(x, y)
                yield from Routines.Yield.wait(1000)
                bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
                item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
                sold_total = 0
                for item_id in item_array:
                    if int(GLOBAL_CACHE.Item.GetModelID(item_id)) not in rare_model_ids:
                        continue
                    stack_qty = int(GLOBAL_CACHE.Item.Properties.GetQuantity(item_id))
                    while stack_qty > 0:
                        quoted = yield from Routines.Yield.Merchant._wait_for_quote(
                            GLOBAL_CACHE.Trading.Trader.RequestSellQuote, item_id,
                            timeout_ms=750, step_ms=10)
                        if quoted <= 0:
                            break
                        GLOBAL_CACHE.Trading.Trader.SellItem(item_id, quoted)
                        new_qty = yield from Routines.Yield.Merchant._wait_for_stack_quantity_drop(
                            item_id, stack_qty, timeout_ms=750, step_ms=10)
                        if new_qty >= stack_qty:
                            break
                        sold_total += stack_qty - new_qty
                        stack_qty = new_qty
                ConsoleLog(MODULE_NAME, f"MerchantMaterials sell_rare_mats: sold {sold_total} unit(s)", Console.MessageType.Info, False)
        elif mode == "sell_scrolls":
            scroll_model_ids: set[int] = set()
            for part in extra1.split(","):
                part = part.strip()
                if part:
                    try:
                        scroll_model_ids.add(int(part))
                    except ValueError:
                        pass
            if scroll_model_ids:
                # Check inventory first â€” skip NPC interaction if nothing to sell
                bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
                item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
                sell_ids = [int(item_id) for item_id in item_array
                            if int(GLOBAL_CACHE.Item.GetModelID(item_id)) in scroll_model_ids]
                if sell_ids:
                    yield from Routines.Yield.Movement.FollowPath([(x, y)])
                    yield from Routines.Yield.wait(100)
                    ok = yield from Routines.Yield.Agents.InteractWithAgentXY(x, y)
                    if not ok:
                        ConsoleLog(MODULE_NAME, "MerchantMaterials sell_scrolls: merchant NPC not found, skipping sell", Console.MessageType.Warning, False)
                    else:
                        yield from Routines.Yield.wait(1200)
                        yield from Routines.Yield.Merchant.SellItems(sell_ids)
                        yield from Routines.Yield.wait(300)
                        ConsoleLog(MODULE_NAME, f"MerchantMaterials sell_scrolls: sold {len(sell_ids)} scroll(s)", Console.MessageType.Info, False)
                else:
                    ConsoleLog(MODULE_NAME, "MerchantMaterials sell_scrolls: no scrolls in inventory, skipping", Console.MessageType.Info, False)

        elif mode == "sell_nonsalvageable_golds":
            # Check inventory first â€” skip NPC interaction if nothing to sell
            bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
            item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
            sell_ids = []
            for item_id in item_array:
                _, rarity = GLOBAL_CACHE.Item.Rarity.GetRarity(item_id)
                if rarity != "Gold":
                    continue
                if not GLOBAL_CACHE.Item.Usage.IsIdentified(item_id):
                    continue
                if GLOBAL_CACHE.Item.Usage.IsSalvageable(item_id):
                    continue
                sell_ids.append(int(item_id))
            if sell_ids:
                yield from Routines.Yield.Movement.FollowPath([(x, y)])
                yield from Routines.Yield.wait(100)
                ok = yield from Routines.Yield.Agents.InteractWithAgentXY(x, y)
                if not ok:
                    ConsoleLog(MODULE_NAME, "MerchantMaterials sell_nonsalvageable_golds: merchant NPC not found, skipping sell", Console.MessageType.Warning, False)
                else:
                    yield from Routines.Yield.wait(1200)
                    yield from Routines.Yield.Merchant.SellItems(sell_ids)
                    yield from Routines.Yield.wait(300)
                    ConsoleLog(MODULE_NAME, f"MerchantMaterials sell_nonsalvageable_golds: sold {len(sell_ids)} item(s)", Console.MessageType.Info, False)
            else:
                ConsoleLog(MODULE_NAME, "MerchantMaterials sell_nonsalvageable_golds: no items in inventory, skipping", Console.MessageType.Info, False)
        else:
            ConsoleLog(
                MODULE_NAME,
                f"MerchantMaterials ignored unknown mode={mode!r}. Raw extra_data={_extra_data(message)!r}",
                Console.MessageType.Warning,
                False,
            )
    finally:
        _merchant_busy = False
        RestoreHeroAISnapshot(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region MerchantRules
def MerchantRules(index: int, message: SharedMessageStruct):
    global _merchant_busy
    widget = _get_merchant_rules_widget()
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    if widget is None:
        ConsoleLog(MODULE_NAME, "Merchant Rules widget is not available for shared message handling.", Console.MessageType.Warning, False)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    needs_merchant_lock = bool(widget._multibox_message_requires_merchant_lock(message))
    try:
        if not needs_merchant_lock:
            yield from widget.handle_shared_multibox_message(message)
            return

        ready_to_execute = yield from widget._wait_for_remote_execute_start(
            message,
            is_merchant_busy=lambda: _merchant_busy,
        )
        if not ready_to_execute:
            return
        _merchant_busy = True
        try:
            yield from widget.handle_shared_multibox_message(message)
        finally:
            _merchant_busy = False
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region UsePcon

_PARTY_WIDE_MORALE_MODELS = {
    int(ModelID.Four_Leaf_Clover.value),
    int(ModelID.Honeycomb.value),
    int(ModelID.Oath_Of_Purity.value),
    int(ModelID.Rainbow_Candy_Cane.value),
    int(ModelID.Elixir_Of_Valor.value),
    int(ModelID.Powerstone_Of_Courage.value),
}
_SELF_MORALE_MODELS = {
    int(ModelID.Pumpkin_Cookie.value),
    int(ModelID.Peppermint_Candy_Cane.value),
    int(ModelID.Refined_Jelly.value),
    int(ModelID.Seal_Of_The_Dragon_Empire.value),
    int(ModelID.Shining_Blade_Ration.value),
    int(ModelID.Wintergreen_Candy_Cane.value),
}
_MORALE_PCON_TARGET_BY_MODEL = {
    int(ModelID.Four_Leaf_Clover.value): 100,
    int(ModelID.Honeycomb.value): 110,
    int(ModelID.Oath_Of_Purity.value): 100,
    int(ModelID.Rainbow_Candy_Cane.value): 110,
    int(ModelID.Elixir_Of_Valor.value): 110,
    int(ModelID.Powerstone_Of_Courage.value): 110,
    int(ModelID.Pumpkin_Cookie.value): 110,
    int(ModelID.Peppermint_Candy_Cane.value): 100,
    int(ModelID.Refined_Jelly.value): 100,
    int(ModelID.Seal_Of_The_Dragon_Empire.value): 110,
    int(ModelID.Shining_Blade_Ration.value): 100,
    int(ModelID.Wintergreen_Candy_Cane.value): 100,
}


def _shared_effect_ids_for_receiver() -> set[int]:
    receiver_email = str(Player.GetAccountEmail() or "")
    if not receiver_email:
        return set()
    account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(receiver_email)
    if account is None:
        return set()
    buffs = getattr(getattr(getattr(account, "AgentData", None), "Buffs", None), "Buffs", [])
    return {
        int(getattr(buff, "SkillId", 0) or 0)
        for buff in buffs
        if int(getattr(buff, "SkillId", 0) or 0) > 0
    }


def _shared_receiver_morale() -> int | None:
    receiver_email = str(Player.GetAccountEmail() or "")
    if not receiver_email:
        return None
    account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(receiver_email)
    if account is None:
        return None
    morale = int(getattr(getattr(account, "AgentData", None), "Morale", 0) or 0)
    if morale <= 0:
        return None
    return morale


def _shared_party_min_morale_for_pcon() -> int | None:
    try:
        entries = GLOBAL_CACHE.ShMem.GetSharedPartyMorale() or []
    except Exception:
        return None
    valid_morale = [int(morale) for _, morale in entries if int(morale or 0) > 0]
    if not valid_morale:
        return None
    return min(valid_morale)


def _morale_target_for_models(model_ids: set[int]) -> int | None:
    targets = [
        int(_MORALE_PCON_TARGET_BY_MODEL[model_id])
        for model_id in model_ids
        if model_id in _MORALE_PCON_TARGET_BY_MODEL
    ]
    if not targets:
        return None
    return max(targets)


def UsePcon(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing UsePcon message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    pcon_model_id = int(message.Params[0])
    pcon_skill_id = int(message.Params[1])
    pcon_model_id2 = int(message.Params[2])
    pcon_skill_id2 = int(message.Params[3])
    now_ms = int(Utils.GetBaseTimestamp())
    signature = (
        str(message.ReceiverEmail),
        (pcon_model_id, pcon_skill_id, pcon_model_id2, pcon_skill_id2),
    )
    last_exec_ms = _pcon_last_exec_ms_by_signature.get(signature, 0)
    if now_ms - last_exec_ms < PCON_EXEC_DEDUP_MS:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    _pcon_last_exec_ms_by_signature[signature] = now_ms

    shared_effect_ids = _shared_effect_ids_for_receiver()
    if (pcon_skill_id != 0 and pcon_skill_id in shared_effect_ids) or \
       (pcon_skill_id2 != 0 and pcon_skill_id2 in shared_effect_ids):
        # ConsoleLog(MODULE_NAME, "Player already has the effect of one of the PCon skills.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    morale_model_ids = {model_id for model_id in (pcon_model_id, pcon_model_id2) if model_id > 0}
    morale_target = _morale_target_for_models(morale_model_ids)
    if morale_model_ids & _PARTY_WIDE_MORALE_MODELS:
        shared_party_min_morale = _shared_party_min_morale_for_pcon()
        if morale_target is not None and shared_party_min_morale is not None and shared_party_min_morale >= morale_target:
            ConsoleLog(
                MODULE_NAME,
                (
                    f"Skipping party-wide morale PCon {tuple(sorted(morale_model_ids))}: "
                    f"shared_party_min_morale={shared_party_min_morale} target={morale_target}"
                ),
                Console.MessageType.Info,
                False,
            )
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
            return
    elif morale_model_ids & _SELF_MORALE_MODELS:
        player_morale = _shared_receiver_morale()
        if morale_target is not None and player_morale is not None and player_morale >= morale_target:
            ConsoleLog(
                MODULE_NAME,
                (
                    f"Skipping self morale PCon {tuple(sorted(morale_model_ids))}: "
                    f"player_morale={player_morale} target={morale_target}"
                ),
                Console.MessageType.Info,
                False,
            )
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
            return

    # Check inventory to determine which PCon to use
    if GLOBAL_CACHE.Inventory.GetModelCount(pcon_model_id) > 0:
        pcon_model_to_use = pcon_model_id
    elif GLOBAL_CACHE.Inventory.GetModelCount(pcon_model_id2) > 0:
        pcon_model_to_use = pcon_model_id2
    else:
        # ConsoleLog(MODULE_NAME, "Player does not have any of the required PCons in inventory.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    item_id = GLOBAL_CACHE.Item.GetItemIdFromModelID(pcon_model_to_use)
    if item_id == 0:
        # ConsoleLog(MODULE_NAME, f"Could not find item ID for PCon model {pcon_model_to_use}.", Console.MessageType.Error)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    GLOBAL_CACHE.Inventory.UseItem(item_id)
    ConsoleLog(
        MODULE_NAME, f"Using PCon model {pcon_model_to_use} with item_id {item_id}.", Console.MessageType.Info, False
    )
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    # ConsoleLog(MODULE_NAME, "UsePcon message processed and finished.", Console.MessageType.Info)


# endregion


# region UseSummoningStone
def UseSummoningStone(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    # Guard against summon spam:
    # - Summoning Sickness already active
    # - summon ally already alive nearby/party-side
    # ExtraData[0]: comma-separated names of party allies that are not summons (escorts).
    excluded_npc_names = tuple(name for name in _extra_data(message)[0].split(",") if name.strip())
    if has_summoning_sickness(Player.GetAgentID()) or has_active_party_summon(
        GLOBAL_CACHE.Party.GetOthers(), excluded_npc_names=excluded_npc_names
    ):
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    player_level = Player.GetLevel()

    # Params[0]: the stone the sender asked for; 0 leaves the choice to the priority below.
    requested_model_id = int(message.Params[0] or 0)
    if requested_model_id > 0:
        igneous_too_high = requested_model_id == ModelID.Igneous_Summoning_Stone.value and player_level >= 20
        requested_id = 0 if igneous_too_high else GLOBAL_CACHE.Inventory.GetFirstModelID(requested_model_id)
        if requested_id:
            GLOBAL_CACHE.Inventory.UseItem(requested_id)
            yield from Routines.Yield.wait(500)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    legionnaire_id = GLOBAL_CACHE.Inventory.GetFirstModelID(ModelID.Legionnaire_Summoning_Crystal.value)
    if legionnaire_id:
        GLOBAL_CACHE.Inventory.UseItem(legionnaire_id)
        yield from Routines.Yield.wait(500)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if player_level < 20:
        igneous_id = GLOBAL_CACHE.Inventory.GetFirstModelID(ModelID.Igneous_Summoning_Stone.value)
        if igneous_id:
            GLOBAL_CACHE.Inventory.UseItem(igneous_id)
            yield from Routines.Yield.wait(500)
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
            return

    other_summons = [
        ModelID.Amber_Summon.value,
        ModelID.Arctic_Summon.value,
        ModelID.Automaton_Summon.value,
        ModelID.Celestial_Summon.value,
        ModelID.Chitinous_Summon.value,
        ModelID.Cracked_Ascalonian_War_Horn.value,
        ModelID.Demonic_Summon.value,
        ModelID.Fossilized_Summon.value,
        ModelID.Frosty_Summon.value,
        ModelID.Gelatinous_Summon.value,
        ModelID.Ghastly_Summon.value,
        ModelID.Imperial_Guard_Summon.value,
        ModelID.Jadeite_Summon.value,
        ModelID.Merchant_Summon.value,
        ModelID.Mischievous_Summon.value,
        ModelID.Mysterious_Summon.value,
        ModelID.Mystical_Summon.value,
        ModelID.Shining_Blade_Summon.value,
        ModelID.Tengu_Summon.value,
        ModelID.Zaishen_Summon.value,
    ]

    for summon_model in other_summons:
        item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(summon_model)
        if item_id:
            GLOBAL_CACHE.Inventory.UseItem(item_id)
            yield from Routines.Yield.wait(500)
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
            return

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion


# region PressKey
def PressKey(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing PressKey message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    key_id = int(message.Params[0])
    repetition = int(message.Params[1]) if len(message.Params) > 1 else 1

    if key_id:
        for _ in range(repetition):
            Keystroke.PressAndRelease(key_id)
            yield from Routines.Yield.wait(100)

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "PressKey message processed and finished.", Console.MessageType.Info, False)


# endregion
# region DonateToGuild
def DonateToGuild(index: int, message: SharedMessageStruct):
    MODULE = "DonateFaction"
    CHUNK = 5000
    STARTING_THRESHOLD = 10_000

    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    # --- Guards ---
    if not Routines.Checks.Map.MapValid():
        ConsoleLog(MODULE, "Invalid map, cannot donate.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    map_id = Map.GetMapID()
    TITLE_CAP = 10_000_000
    MATERIAL_EXCHANGE_DIALOG = 0x800101
    TOTAL_CUMULATIVE = 0
    if map_id == 77:  # House zu Heltzer
        faction = 0  # Kurzick
        npc_pos = (5408, 1494)
        CURRENT_FACTION = Player.GetKurzickData()[0]
        title = Player.GetTitle(TitleID.Kurzick)
        TOTAL_CUMULATIVE = title.current_points if title else 0
    elif map_id == 193:  # Cavalon
        faction = 1  # Luxon
        npc_pos = (9074, -1124)
        CURRENT_FACTION = Player.GetLuxonData()[0]
        title = Player.GetTitle(TitleID.Luxon)
        TOTAL_CUMULATIVE = title.current_points if title else 0
    else:
        ConsoleLog(MODULE, "Not in a valid outpost for donation.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    # --- Move to NPC ---
    px, py = Player.GetXY()
    z = Agent.GetZPlane(Player.GetAgentID())
    try:
        path3d = yield from AutoPathing().get_path(
            (px, py, z), (npc_pos[0], npc_pos[1], z), smooth_by_los=True, margin=100.0, step_dist=500.0
        )
    except Exception:
        path3d = []

    path2d = [(x, y) for (x, y, *_) in path3d] if path3d else [npc_pos]
    yield from Routines.Yield.Movement.FollowPath(path2d)

    # --- Interact with NPC ---
    yield from Routines.Yield.wait(400)
    yield from Routines.Yield.Agents.InteractWithAgentXY(*npc_pos)
    yield from Routines.Yield.wait(400)

    if CURRENT_FACTION < STARTING_THRESHOLD:
        ConsoleLog(
            MODULE,
            f"Skipping donation/conversion: current faction {CURRENT_FACTION:,} below {STARTING_THRESHOLD:,}.",
            Console.MessageType.Info,
        )
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    chunks = CURRENT_FACTION // CHUNK

    if TOTAL_CUMULATIVE < TITLE_CAP:  # donate faction points if title is not maxed
        # --- Donation loop ---
        for _ in range(chunks):
            if not UIManager.IsNPCDialogVisible():
                yield from Routines.Yield.Player.InteractTarget()
                yield from Routines.Yield.wait(300)
                if not UIManager.IsNPCDialogVisible():
                    break
            Player.DepositFaction(faction)
            yield from Routines.Yield.wait(300)
    else:  # swap faction points for mats if title is maxed
        swapped = 0
        while swapped < chunks:
            if not UIManager.IsNPCDialogVisible():
                yield from Routines.Yield.Player.InteractTarget()
                yield from Routines.Yield.wait(250)
                if not UIManager.IsNPCDialogVisible():
                    break
            Player.SendDialog(MATERIAL_EXCHANGE_DIALOG)
            yield from Routines.Yield.wait(300)
            swapped += 1

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

#region Open Chest
def OpenChest(index: int, message: SharedMessageStruct):
    start_time = time.time()
    
    cascade = int(message.Params[1]) == 1
    chest_id = int(message.Params[0])
    
    email_owner = message.ReceiverEmail or Player.GetAccountEmail()
    
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(email_owner, index)
    SnapshotHeroAIOptions(email_owner)
    
    def unlock_chest():
        has_lockpick = GLOBAL_CACHE.Inventory.GetModelCount(ModelID.Lockpick) > 0
        
        if not has_lockpick:
            ConsoleLog(MODULE_NAME, "No lockpicks available, halting.", Console.MessageType.Warning)
            return
            
        if not Agent.IsValid(chest_id):
            return
                
        DisableHeroAIOptions(email_owner)
        yield from Routines.Yield.wait(100)
        x, y = Agent.GetXY(chest_id)
        ConsoleLog(MODULE_NAME, f"Moving to chest at ({x}, {y})", Console.MessageType.Info)
        yield from Routines.Yield.Movement.FollowPath([(x, y)])
        yield from Routines.Yield.wait(100)
        
        ConsoleLog(MODULE_NAME, f"Interacting with chest ID {chest_id}", Console.MessageType.Info)
        yield from Routines.Yield.Player.InteractAgent(chest_id)
        yield from Routines.Yield.wait(150)

        ConsoleLog(MODULE_NAME, "Checking for locked chest window...", Console.MessageType.Info)
        if UIManager.IsLockedChestWindowVisible():
            while True:
                if time.time() - start_time > 30:
                    ConsoleLog(MODULE_NAME, "Timeout reached while opening chest, halting.", Console.MessageType.Warning)
                    return
            
                Player.SendDialog(2)
                yield from Routines.Yield.wait(1500)    
            
                if not UIManager.IsLockedChestWindowVisible():
                    ConsoleLog(MODULE_NAME, "Chest successfully unlocked.", Console.MessageType.Info)
                    return
        else:
            ConsoleLog(MODULE_NAME, "Chest is not locked or already opened.", Console.MessageType.Info)
                
    try:
        yield from unlock_chest()  
          
    finally:
        RestoreHeroAISnapshot(email_owner)      
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(email_owner, index)
          
        #Get Party Index and cascade to the next party index
        if cascade:
            ConsoleLog(MODULE_NAME, "Cascading OpenChest to next party member.", Console.MessageType.Info)
            account_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(email_owner)     
                   
            if account_data is not None:
                ConsoleLog(MODULE_NAME, f"Current account party position: {account_data.AgentPartyData.PartyPosition}", Console.MessageType.Info)
                
                party_id = account_data.AgentPartyData.PartyID
                map_id = Map.GetMapID()
                map_region = Map.GetRegion()[0]
                map_district = Map.GetDistrict()
                map_language = Map.GetLanguage()[0]

                def on_same_map_and_party(account : AccountStruct) -> bool:                    
                    on_same_map = (account.AgentPartyData.PartyID == party_id and
                            account.AgentData.Map.MapID == map_id and
                            account.AgentData.Map.Region == map_region and
                            account.AgentData.Map.District == map_district and
                            account.AgentData.Map.Language == map_language)
                    
                    return on_same_map
                
                all_accounts = GLOBAL_CACHE.ShMem.GetAllAccountData() or []                                    
                queued_accounts = [account for account in all_accounts if on_same_map_and_party(account) and account.AgentPartyData.PartyPosition > account_data.AgentPartyData.PartyPosition]
                chest_pos = Agent.GetXY(chest_id)
                                                
                sorted_by_party_index = sorted(
                    [acc for acc in queued_accounts if Utils.Distance((acc.AgentData.Pos.x, acc.AgentData.Pos.y), chest_pos) < 2500.0], 
                key=lambda acc: acc.AgentPartyData.PartyPosition ) if queued_accounts else []
                
                if sorted_by_party_index:
                    next_account = sorted_by_party_index[0]
                    ConsoleLog(MODULE_NAME, f"Cascading OpenChest to next party member: {next_account.AgentData.CharacterName} ({next_account.AccountEmail})", Console.MessageType.Info)
                    GLOBAL_CACHE.ShMem.SendMessage(
                        sender_email=email_owner,
                        receiver_email=next_account.AccountEmail,
                        command=SharedCommandType.OpenChest,
                        params=(chest_id, 1 if cascade else 0, 0, 0),
                    )
            else:
                ConsoleLog(MODULE_NAME, f"Account data of {email_owner} not found for cascading.", Console.MessageType.Warning)
                    
        else:
            ConsoleLog(MODULE_NAME, "OpenChest routine finished without cascading.", Console.MessageType.Info)
    

# region PickUpLoot
def PickUpLoot(index:int , message: SharedMessageStruct):
    def _get_loot_exit_reason() -> str:
        if not Routines.Checks.Map.MapValid():
            return "map_invalid"

        if GLOBAL_CACHE.Inventory.GetFreeSlotCount() < 1:
            ConsoleLog(
                MODULE_NAME,
                "No free slots in inventory, halting.",
                Console.MessageType.Error,
            )
            return "inventory_full"

        return ""

    def _GetBaseTimestamp():
        SHMEM_ZERO_EPOCH = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        return int((time.time() - SHMEM_ZERO_EPOCH) * 1000)

    claimed_item_id = 0
    try:
        # Everything from the running-mark down lives inside the try so the finally below always
        # restores HeroAI options and finishes the message -- even when a step raises, a wedged
        # (never-finished) message can no longer be left behind to swallow future PickUpLoot sends.
        GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
        SnapshotHeroAIOptions(message.ReceiverEmail)

        loot_array = LootFilters().GetLootArray(Range.Earshot.value)
        if len(loot_array) == 0:
            return

        ConsoleLog(MODULE_NAME, "Starting PickUpLoot routine", Console.MessageType.Info, False)

        DisableHeroAIOptions(message.ReceiverEmail)
        yield from Routines.Yield.wait(100)
        while True:
            loot_array = LootFilters().GetLootArray(Range.Earshot.value)
            if len(loot_array) == 0:
                break
            item_id = 0
            for candidate_item_id in loot_array:
                if candidate_item_id is None or candidate_item_id == 0:
                    continue
                owner_id = Agent.GetItemAgentOwnerID(candidate_item_id)
                if owner_id == 0 and post_loot_lock(candidate_item_id) < 0:
                    continue
                item_id = candidate_item_id
                claimed_item_id = candidate_item_id if owner_id == 0 else 0
                break
            if item_id == 0:
                break

            exit_reason = _get_loot_exit_reason()
            if exit_reason:
                LootFilters().report_failed(item_id)
                if claimed_item_id:
                    clear_loot_lock(claimed_item_id)
                    claimed_item_id = 0
                if exit_reason == "map_invalid":
                    ConsoleLog("PickUp Loot", "Map is not valid, halting.", Console.MessageType.Warning)
                elif exit_reason == "inventory_full":
                    ConsoleLog("PickUp Loot", "No free slots in inventory, halting.", Console.MessageType.Warning)
                ActionQueueManager().ResetAllQueues()
                return

            if not Agent.IsValid(item_id):
                if claimed_item_id:
                    clear_loot_lock(claimed_item_id)
                    claimed_item_id = 0
                yield from Routines.Yield.wait(100)
                continue

            pos = Agent.GetXY(item_id)
            follow_success = yield from Routines.Yield.Movement.FollowPath([pos], timeout=10000)
            if not follow_success:
                LootFilters().report_failed(item_id)
                if claimed_item_id:
                    clear_loot_lock(claimed_item_id)
                    claimed_item_id = 0
                ConsoleLog(
                    "PickUp Loot",
                    "Failed to follow path to loot item, halting.",
                    Console.MessageType.Warning,
                )
                ActionQueueManager().ResetAllQueues()
                return

            yield from Routines.Yield.wait(100)
            exit_reason = _get_loot_exit_reason()
            if exit_reason:
                if claimed_item_id:
                    clear_loot_lock(claimed_item_id)
                    claimed_item_id = 0
                ActionQueueManager().ResetAllQueues()
                return
            yield from Routines.Yield.Player.InteractAgent(item_id)
            yield from Routines.Yield.wait(100)
            start_time = _GetBaseTimestamp()
            timeout = 3000
            while True:
                current_time = _GetBaseTimestamp()

                delta = current_time - start_time
                if delta > timeout:
                    LootFilters().report_failed(item_id)
                    if claimed_item_id:
                        clear_loot_lock(claimed_item_id)
                        claimed_item_id = 0
                    ConsoleLog(
                        "PickUp Loot",
                        "Timeout reached while picking up loot, halting.",
                        Console.MessageType.Warning,
                    )
                    ActionQueueManager().ResetAllQueues()
                    return

                exit_reason = _get_loot_exit_reason()
                if exit_reason:
                    LootFilters().report_failed(item_id)
                    if claimed_item_id:
                        clear_loot_lock(claimed_item_id)
                        claimed_item_id = 0
                    if exit_reason == "map_invalid":
                        ConsoleLog(
                            "PickUp Loot",
                            "Map is not valid, halting.",
                            Console.MessageType.Warning,
                        )
                    elif exit_reason == "inventory_full":
                        ConsoleLog(
                            "PickUp Loot",
                            "No free slots in inventory, halting.",
                            Console.MessageType.Warning,
                        )
                    ActionQueueManager().ResetAllQueues()
                    return

                loot_array = LootFilters().GetLootArray(Range.Earshot.value)
                if item_id not in loot_array or len(loot_array) == 0:
                    if claimed_item_id:
                        clear_loot_lock(claimed_item_id)
                        claimed_item_id = 0
                    yield from Routines.Yield.wait(100)
                    break
                yield from Routines.Yield.wait(100)

        ConsoleLog(MODULE_NAME, "PickUpLoot routine finished.", Console.MessageType.Info, False)
    finally:
        if claimed_item_id:
            clear_loot_lock(claimed_item_id)
        RestoreHeroAISnapshot(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
#endregion

# region DisableHeroAI / EnableHeroAI
def MessageDisableHeroAI(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing DisableHeroAI message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    account_email = message.ReceiverEmail
    SnapshotHeroAIOptions(account_email)
    DisableHeroAIOptions(account_email)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, index)
    ConsoleLog(MODULE_NAME, "DisableHeroAI message processed and finished.", Console.MessageType.Info, False)
    yield


def MessageEnableHeroAI(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing EnableHeroAI message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    account_email = message.ReceiverEmail
    if message.Params[0]:
        EnableHeroAIOptions(account_email)
    else:
        RestoreHeroAISnapshot(account_email)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, index)
    ConsoleLog(MODULE_NAME, "EnableHeroAI message processed and finished.", Console.MessageType.Info, False)
    yield
    
# endregion


# region ConsoleMessage
def ConsoleMessage(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    sender_name = str(message.SenderEmail or "").strip()
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is not None:
        resolved_name = str(getattr(sender_data.AgentData, "CharacterName", "") or "").strip()
        if resolved_name:
            sender_name = resolved_name

    console_message = str(GLOBAL_CACHE.ShMem.GetAllAccounts()._c_wchar_array_to_str(message.ExtraData[0]) or "").strip()

    if not sender_name:
        sender_name = "HeroAI"
    if not console_message:
        console_message = "message received"

    ConsoleLog(sender_name, console_message, Console.MessageType.Info, True)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    yield

# endregion

# region SetActiveTitle
def SetActiveTitle(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    title_id = int(message.Params[0] or 0)
    if title_id > 0:
        Player.SetActiveTitle(title_id)

    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetActiveTitle message processed and finished.", Console.MessageType.Info, False)

# endregion

# region SetWindowGeometry
def SetWindowGeometry(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.set_window_geometry(int(message.Params[0]), int(message.Params[1]), int(message.Params[2]), int(message.Params[3]))
    yield from Routines.Yield.wait(1500)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetWindowGeometry message processed and finished.", Console.MessageType.Info, False)
# endregion
#region SetWindowActive
def SetWindowActive(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    PySystem.Console.set_window_active()
    
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetWindowActive message processed and finished.", Console.MessageType.Info, False)
# endregion
#region SetWindowTitle
def SetWindowTitle(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    extra = tuple(_c_wchar_array_to_str(arr) for arr in message.ExtraData)
    title = extra[0] if extra else ""

    PySystem.Console.set_window_title(title)

    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetWindowTitle message processed and finished.",
               Console.MessageType.Info, False)

# endregion
#region SetBorderless
def SetBorderless(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.set_borderless(bool(message.Params[0]))
    yield from Routines.Yield.wait(1000)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetBorderless message processed and finished.", Console.MessageType.Info, False)
# endregion
#region SetAlwaysOnTop
def SetAlwaysOnTop(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.set_always_on_top(bool(message.Params[0]))
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetAlwaysOnTop message processed and finished.", Console.MessageType.Info, False)
# endregion
#region FlashWindow
def FlashWindow(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.flash_window()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "FlashWindow message processed and finished.", Console.MessageType.Info, False)
# endregion
#region RequestAttention
def RequestAttention(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.request_attention()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "RequestAttention message processed and finished.", Console.MessageType.Info, False)
# endregion
# region SetTransparentClickThrough
def SetTransparentClickThrough(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.transparent_click_through(bool(message.Params[0]))
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetTransparentClickThrough message processed and finished.", Console.MessageType.Info, False)
# endregion
# region SetTransparency
def SetOpacity(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    PySystem.Console.adjust_window_opacity(int(message.Params[0]))
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetOpacity message processed and finished.", Console.MessageType.Info, False)
#endregion

#region UseSkill
def UseSkill(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, f"Processing UseSkill message: {message}", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    target = int(message.Params[0])
    if target == 0:
        ConsoleLog(MODULE_NAME, "Invalid target ID.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    yield from Routines.Yield.Agents.ChangeTarget(target)
    skill_id = int(message.Params[1])
    skill_slot = GLOBAL_CACHE.SkillBar.GetSlotBySkillID(skill_id)
    

    if skill_slot < 1 or skill_slot > 8:
        ConsoleLog(MODULE_NAME, "Invalid skill slot.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    SnapshotHeroAIOptions(message.ReceiverEmail)
    try:
        ConsoleLog(MODULE_NAME, f"Disable HERO AI.", Console.MessageType.Info)
        DisableHeroAIOptions(message.ReceiverEmail)
        ConsoleLog(MODULE_NAME, f"Changing target to {target}.", Console.MessageType.Info)
        yield from Routines.Yield.Agents.ChangeTarget(target)
        ConsoleLog(MODULE_NAME, f"Casting skill in slot {skill_slot}.", Console.MessageType.Info)
        yield from Routines.Yield.Skills.CastSkillSlot(slot=skill_slot, aftercast_delay=0, log=True)

        ConsoleLog(MODULE_NAME, "UseSkill message processed and finished.", Console.MessageType.Info, False)
    finally:
        RestoreHeroAISnapshot(message.ReceiverEmail)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)

# region UseItem (generic)
def _local_has_effect(effect_id: int) -> bool:
    if effect_id <= 0:
        return False
    try:
        pid = int(Player.GetAgentID())
        return bool(Effects.EffectExists(pid, int(effect_id)) or Effects.BuffExists(pid, int(effect_id)))
    except Exception:
        return False

def _player_is_dead() -> bool:
    try:
        fn = getattr(Player, "IsDead", None)
        if callable(fn):
            return bool(fn())
    except Exception:
        pass
    return False

def _map_is_loading() -> bool:
    try:
        for nm in ("IsLoading", "IsMapLoading", "IsLoadingMap", "IsInLoadingScreen"):
            fn = getattr(Map, nm, None)
            if callable(fn) and bool(fn()):
                return True
    except Exception:
        pass
    return False

def _inventory_ready() -> bool:
    try:
        inv = getattr(GLOBAL_CACHE, "Inventory", None)
        if inv is not None:
            fn = getattr(inv, "IsReady", None)
            if callable(fn):
                return bool(fn())
    except Exception:
        return False
    return True

def _should_block_item_use() -> bool:
    if not Routines.Checks.Map.MapValid():
        return True
    if _player_is_dead():
        return True
    if _map_is_loading():
        return True
    if not _inventory_ready():
        return True
    return False
def UseItem(index: int, message: SharedMessageStruct):
    ConsoleLog(MODULE_NAME, "UseItem: received broadcast.", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    if str(message.SenderEmail or "") == str(message.ReceiverEmail or ""):
        ConsoleLog(MODULE_NAME, "UseItem: blocked (self-message loop guard).", Console.MessageType.Info, False)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if len(message.Params) < 1:
        ConsoleLog(MODULE_NAME, "UseItem: missing model_id param.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    try:
        model_id = int(message.Params[0])
    except Exception:
        ConsoleLog(MODULE_NAME, "UseItem: invalid model_id.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    # Consume policy (team opt-in + per-item selected/enabled) is owned by Pycons;
    # the router does no config/file I/O.
    if not pycons_should_consume_broadcast_item(model_id):
        ConsoleLog(MODULE_NAME, "UseItem: blocked by Pycons consume policy.", Console.MessageType.Info, False)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    if _should_block_item_use():
        ConsoleLog(MODULE_NAME, "UseItem: blocked (safety checks).", Console.MessageType.Info, False)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    repeat = 1
    if len(message.Params) > 1:
        try:
            repeat = max(1, int(message.Params[1]))
        except Exception:
            repeat = 1
    effect_id = 0
    if len(message.Params) > 2:
        try:
            effect_id = int(message.Params[2])
        except Exception:
            effect_id = 0

    count = GLOBAL_CACHE.Inventory.GetModelCount(model_id)
    if count < 1:
        ConsoleLog(MODULE_NAME, f"UseItem: blocked (model_id {model_id} not in inventory).", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    if effect_id > 0 and _local_has_effect(effect_id):
        ConsoleLog(MODULE_NAME, f"UseItem: effect {effect_id} already active, skipping.", Console.MessageType.Info, False)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    used = 0
    for _ in range(repeat):
        if effect_id > 0 and _local_has_effect(effect_id):
            ConsoleLog(MODULE_NAME, f"UseItem: effect {effect_id} active mid-loop, stopping.", Console.MessageType.Info, False)
            break
        if GLOBAL_CACHE.Inventory.GetModelCount(model_id) < 1:
            ConsoleLog(MODULE_NAME, "UseItem: out of items mid-loop, stopping.", Console.MessageType.Info)
            break

        item_id = GLOBAL_CACHE.Item.GetItemIdFromModelID(model_id)
        if not item_id:
            ConsoleLog(MODULE_NAME, f"UseItem: could not resolve item_id for model_id {model_id}.", Console.MessageType.Warning)
            break

        GLOBAL_CACHE.Inventory.UseItem(item_id)
        used += 1
        ConsoleLog(MODULE_NAME, f"UseItem: used item_id {item_id} (model {model_id}).", Console.MessageType.Info, False)

        yield from Routines.Yield.wait(150)

    ConsoleLog(MODULE_NAME, f"UseItem: executed (requested={repeat}, used={used}, model_id={model_id}).", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion

# region UseSkillFromMessage
def UseSkillCombatPrep(index: int, message: SharedMessageStruct):
    global combat_prep_first_skills_check
    global hero_ai_has_paragon_skills
    global hero_ai_has_ritualist_skills

    account_email = message.ReceiverEmail
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(account_email, index)

    # --- Paragon Shouts ---
    paragon_skills = [
        "Theres_Nothing_to_Fear",
        "Stand_Your_Ground",
    ]

    # --- Ritualist Spirits ---
    skills_to_precast = [
        SUMMON_SPIRITS_LUXON,
        SUMMON_SPIRITS_KURZICK,
    ]
    spirit_skills_to_prep = [
        "Shelter",
        "Union",
        "Earthbind",
        "Displacement",
        "Signet_of_Spirits",
        "Bloodsong",
        "Vampirism",
        "Rejuvenation",
        "Recuperation",
    ]
    skills_to_postcast = [
        ARMOR_OF_UNFEELING,
    ]
    full_ritualist_skills = skills_to_precast + spirit_skills_to_prep + skills_to_postcast

    def curr_agent_has_ritualist_skills() -> bool:
        for skill in full_ritualist_skills:
            skill_id = GLOBAL_CACHE.Skill.GetID(skill)
            slot_number = GLOBAL_CACHE.SkillBar.GetSlotBySkillID(skill_id)

            if slot_number:
                return True
        return False

    def curr_agent_has_paragon_skills() -> bool:
        for skill in paragon_skills:
            skill_id = GLOBAL_CACHE.Skill.GetID(skill)
            slot_number = GLOBAL_CACHE.SkillBar.GetSlotBySkillID(skill_id)

            if slot_number:
                return True
        return False

    def cast_paragon_shouts():
        global cached_data

        ConsoleLog(MODULE_NAME, "Paragon shout skills initialized", Console.MessageType.Info)

        SnapshotHeroAIOptions(account_email)
        DisableHeroAIOptions(account_email)

        # --- Cast Paragon Shouts ---
        try:
            for skill in paragon_skills:
                skill_id = GLOBAL_CACHE.Skill.GetID(skill)
                slot_number = GLOBAL_CACHE.SkillBar.GetSlotBySkillID(skill_id)

                if not skill_id or not slot_number:
                    continue

                if not cached_data.combat_handler.IsReadyToCast(slot_number):
                    continue

                yield from Routines.Yield.Skills.CastSkillID(skill_id, aftercast_delay=100)

        except Exception as e:
            ConsoleLog(MODULE_NAME, f"Error during shout casting loop: {e}", Console.MessageType.Error)
            yield from Routines.Yield.wait(500)  # optional backoff

        # --- Re-enable Hero AI ---
        RestoreHeroAISnapshot(account_email)
        yield from Routines.Yield.wait(100)

    def cast_rit_spirits():
        global cached_data

        ConsoleLog(MODULE_NAME, "Ritualist skills initialized", Console.MessageType.Info)

        # --- Disable Hero AI ---
        SnapshotHeroAIOptions(account_email)
        DisableHeroAIOptions(account_email)

        # --- Cast Ritualist Skills ---
        try:
            for skill in full_ritualist_skills:
                skill_id = GLOBAL_CACHE.Skill.GetID(skill)
                slot_number = GLOBAL_CACHE.SkillBar.GetSlotBySkillID(skill_id)

                if not skill_id or not slot_number:
                    continue

                if skill in spirit_skills_to_prep and cached_data.combat_handler.SpiritBuffExists(skill_id):
                    continue

                if not cached_data.combat_handler.IsReadyToCast(slot_number):
                    continue

                if skill in spirit_skills_to_prep or skill == SUMMON_SPIRITS_LUXON or skill == SUMMON_SPIRITS_KURZICK:
                    yield from Routines.Yield.Skills.CastSkillID(skill_id, aftercast_delay=1250)

                if skill == ARMOR_OF_UNFEELING:
                    has_any_spirits_in_range = any(
                        cached_data.combat_handler.SpiritBuffExists(GLOBAL_CACHE.Skill.GetID(spirit_skill))
                        for spirit_skill in spirit_skills_to_prep
                    )
                    if has_any_spirits_in_range:
                        yield from Routines.Yield.Skills.CastSkillID(skill_id, aftercast_delay=1250)

        except Exception as e:
            ConsoleLog(MODULE_NAME, f"Error during spirit casting loop: {e}", Console.MessageType.Error)
            yield from Routines.Yield.wait(500)  # optional backoff

        # --- Re-enable Hero AI ---
        RestoreHeroAISnapshot(account_email)
        yield from Routines.Yield.wait(100)

    cast_params = message.Params[0]

    if combat_prep_first_skills_check:
        hero_ai_has_ritualist_skills = curr_agent_has_ritualist_skills()
        hero_ai_has_paragon_skills = curr_agent_has_paragon_skills()
        combat_prep_first_skills_check = False

    if cast_params == CombatPrepSkillsType.SpiritsPrep and hero_ai_has_ritualist_skills:
        yield from cast_rit_spirits()
    elif cast_params == CombatPrepSkillsType.ShoutsPrep and hero_ai_has_paragon_skills:
        yield from cast_paragon_shouts()

    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
#endregion

# region Widget handling
def Pycons(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    try:
        module = _get_pycons_widget_module()
        handler = getattr(module, "pycons_handle_shared_message", None) if module is not None else None
        if callable(handler):
            handler(message)
            return

        fallback = getattr(PyconsHelper, "pycons_reply_reload_unavailable_for_message", None)
        if callable(fallback):
            fallback(message)
    except Exception as exc:
        ConsoleLog(MODULE_NAME, f"Pycons shared-message error: {exc}", Console.MessageType.Error, False)
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    if False:
        yield None


def PauseWidgets(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    widget_handler = get_widget_handler()
    widget_handler.pause_optional_widgets()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "PauseWidgets message processed and finished.", Console.MessageType.Info, False)

def ResumeWidgets(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    widget_handler = get_widget_handler()
    widget_handler.resume_optional_widgets()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "ResumeWidgets message processed and finished.", Console.MessageType.Info, False)

def EnableWidget(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    extra = tuple(_c_wchar_array_to_str(arr) for arr in message.ExtraData)
    widget_name = extra[0].strip() if extra else ""
    if not widget_name:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    widget_handler = get_widget_handler()
    if not widget_handler.is_widget_enabled(widget_name):
        if widget_name == "HeroAI":
            _queue_widget_enable(widget_name)
        else:
            widget_handler.enable_widget(widget_name)
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, f"EnableWidget('{widget_name}') message processed and finished.", Console.MessageType.Info, False)

def DisableWidget(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    extra = tuple(_c_wchar_array_to_str(arr) for arr in message.ExtraData)
    widget_name = extra[0].strip() if extra else ""
    if not widget_name:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    widget_handler = get_widget_handler()
    if widget_handler.is_widget_enabled(widget_name):
        widget_handler.disable_widget(widget_name)
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, f"DisableWidget('{widget_name}') message processed and finished.", Console.MessageType.Info, False)
# endregion

#region SwitchCharacter
def SwitchCharacter(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    

    extra = tuple(GLOBAL_CACHE.ShMem.GetAllAccounts()._c_wchar_array_to_str(arr) for arr in message.ExtraData)
    character_name = extra[0] if extra else ""
    
    if character_name and character_name != Player.GetName():
        yield from Routines.Yield.RerollCharacter.Reroll(character_name)  
    
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SwitchCharacter message processed and finished.", Console.MessageType.Info, False)    
# endregion

#region LoadSkillTemplate
def LoadSkillTemplate(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    if Map.IsOutpost():
        extra = tuple(GLOBAL_CACHE.ShMem.GetAllAccounts()._c_wchar_array_to_str(arr) for arr in message.ExtraData)
        template = extra[0] if extra else ""
            
        if template:
            GLOBAL_CACHE.SkillBar.LoadSkillTemplate(template)
            yield from Routines.Yield.wait(100)
    
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "LoadSkillTemplate message processed and finished.", Console.MessageType.Info, False)
# endregion

#region SkipCutscene
def SkipCutscene(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    if Map.IsInCinematic():
        Map.SkipCinematic()
        yield from Routines.Yield.wait(100)
    
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SkipCutscene message processed and finished.", Console.MessageType.Info, False)
# endregion

#region TravelToGuildHall
def TravelToGuildHall(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    if Map.IsGuildHall():
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    Map.TravelGH()
    yield from Routines.Yield.wait(100)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "TravelToGuildHall message processed and finished.", Console.MessageType.Info, False)
# endregion

#region SetActiveTitle
def SetActiveTitle(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    title_id = int(message.Params[0])

    if title_id >= 0:
        Player.SetActiveTitle(title_id)
        yield from Routines.Yield.wait(100)

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetActiveTitle message processed and finished.", Console.MessageType.Info, False)
# endregion

#region SetActiveQuest
def SetActiveQuest(index : int, message : SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    id = int(message.Params[0])
    
    if id:
        Quest.SetActiveQuest(id)
        yield from Routines.Yield.wait(100)
    
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "SetActiveQuest message processed and finished.", Console.MessageType.Info, False)
# endregion

#region AbandonQuest
def AbandonQuest(index : int, message : SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    sender_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(message.SenderEmail)
    if sender_data is None:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return
    
    id = int(message.Params[0])
    
    if id:
        Quest.AbandonQuest(id)
        yield from Routines.Yield.wait(100)
    
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "AbandonQuest message processed and finished.", Console.MessageType.Info, False)
# endregion

#region RestockAllPcons
def RestockAllPcons(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    quantity = int(message.Params[0])
    pcon_models = [
        ModelID.Birthday_Cupcake.value,
        ModelID.Candy_Apple.value,
        ModelID.Golden_Egg.value,
        ModelID.Candy_Corn.value,
        ModelID.Honeycomb.value,
        ModelID.War_Supplies.value,
        ModelID.Slice_Of_Pumpkin_Pie.value,
        ModelID.Drake_Kabob.value,
        ModelID.Bowl_Of_Skalefin_Soup.value,
        ModelID.Pahnai_Salad.value,
        ModelID.Scroll_Of_Resurrection.value,
    ]
    for model_id in pcon_models:
        yield from Routines.Yield.Items.RestockItems(model_id, quantity)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "RestockAllPcons message processed and finished.", Console.MessageType.Info, False)
# endregion

#region RestockConset
def RestockConset(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    quantity = int(message.Params[0])
    conset_models = [
        ModelID.Essence_Of_Celerity.value,
        ModelID.Grail_Of_Might.value,
        ModelID.Armor_Of_Salvation.value,
    ]
    for model_id in conset_models:
        yield from Routines.Yield.Items.RestockItems(model_id, quantity)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "RestockConset message processed and finished.", Console.MessageType.Info, False)
# endregion

#region RestockResurrectionScroll
def RestockResurrectionScroll(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    quantity = int(message.Params[0])
    yield from Routines.Yield.Items.RestockItems(ModelID.Scroll_Of_Resurrection.value, quantity)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "RestockResurrectionScroll message processed and finished.", Console.MessageType.Info, False)
# endregion


#region RestockSummoningStones
def RestockSummoningStones(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    quantity = int(message.Params[0])

    legionnaire_model = ModelID.Legionnaire_Summoning_Crystal.value
    yield from Routines.Yield.Items.RestockItems(legionnaire_model, quantity)
    if GLOBAL_CACHE.Inventory.GetModelCount(legionnaire_model) > 0:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    summon_models = [
        ModelID.Tengu_Summon.value,
        ModelID.Igneous_Summoning_Stone.value,
        ModelID.Amber_Summon.value,
        ModelID.Arctic_Summon.value,
        ModelID.Automaton_Summon.value,
        ModelID.Celestial_Summon.value,
        ModelID.Chitinous_Summon.value,
        ModelID.Demonic_Summon.value,
        ModelID.Fossilized_Summon.value,
        ModelID.Frosty_Summon.value,
        ModelID.Gelatinous_Summon.value,
        ModelID.Ghastly_Summon.value,
        ModelID.Imperial_Guard_Summon.value,
        ModelID.Jadeite_Summon.value,
        ModelID.Merchant_Summon.value,
        ModelID.Mischievous_Summon.value,
        ModelID.Mysterious_Summon.value,
        ModelID.Mystical_Summon.value,
        ModelID.Shining_Blade_Summon.value,
        ModelID.Zaishen_Summon.value,
    ]
    for model_id in summon_models:
        result = yield from Routines.Yield.Items.RestockItems(model_id, quantity)
        if result:
            break
        yield from Routines.Yield.wait(1)

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "RestockSummoningStones message processed and finished.", Console.MessageType.Info, False)
# endregion


#region RestockItem
def RestockItem(index: int, message: SharedMessageStruct):
    """Restock one inventory model to a per-account target quantity."""
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    model_id = max(0, int(message.Params[0]))
    desired_quantity = max(0, int(message.Params[1]))
    allow_missing = bool(int(message.Params[2]))

    if model_id > 0 and desired_quantity > 0:
        yield from Routines.Yield.Items.RestockItems(
            model_id,
            desired_quantity,
            allow_missing=allow_missing,
        )

    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(
        MODULE_NAME,
        f"RestockItem processed: model={model_id}, target={desired_quantity}.",
        Console.MessageType.Info,
        False,
    )
# endregion


#region WithdrawGold
def WithdrawGold(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    target_gold = int(message.Params[0])
    deposit_all = bool(int(message.Params[1]))
    yield from Routines.Yield.Items.WithdrawGold(target_gold, deposit_all)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
    ConsoleLog(MODULE_NAME, "WithdrawGold message processed and finished.", Console.MessageType.Info, False)
# endregion

# region InventoryQuery
def InventoryQuery(index: int, message: SharedMessageStruct):
    """Cross-account inventory queries.

    extra0 modes:
      report_inventory_count:
        Count Params[0..1] model range and reply to sender.
      inventory_count_reply:
        Cache Params[2] under (sender, min, max).

      report_inventory_state:
        Run the inventory-space check locally on the receiving client.
        Request Params:
          [0] regular Identification Kit model id
          [1] Superior Identification Kit model id
          [2] Expert Salvage Kit model id
        Reply Params:
          [0] occupied regular-inventory slots
          [1] real regular-inventory capacity
          [2] total ID kits
          [3] total Expert Salvage Kits
        ExtraData[1] carries a request id.

      inventory_state_reply:
        Cache the four reply values under (sender, request_id).
    """
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)
    extra0, extra1, _extra2, _extra3 = _extra_data(message)
    mode = extra0.strip().lower()

    try:
        if mode == "report_inventory_count":
            try:
                range_start = int(message.Params[0])
                range_end = int(message.Params[1])
            except (TypeError, ValueError):
                range_start = range_end = 0

            if range_start > 0 and range_end >= range_start:
                try:
                    count = sum(
                        int(GLOBAL_CACHE.Inventory.GetModelCount(mid))
                        for mid in range(range_start, range_end + 1)
                    )
                except Exception as exc:
                    ConsoleLog(
                        MODULE_NAME,
                        f"[InventoryQuery] GetModelCount failed for range {range_start}..{range_end}: {exc}",
                        Console.MessageType.Error,
                    )
                    count = -1

                sender = str(message.SenderEmail or "").strip()
                my_email_local = str(message.ReceiverEmail or "").strip()
                if sender:
                    GLOBAL_CACHE.ShMem.SendMessage(
                        my_email_local,
                        sender,
                        SharedCommandType.InventoryQuery,
                        (float(range_start), float(range_end), float(count), 0.0),
                        ("inventory_count_reply", my_email_local, "", ""),
                    )

        elif mode == "inventory_count_reply":
            try:
                range_start = int(message.Params[0])
                range_end = int(message.Params[1])
                count = int(message.Params[2])
            except (TypeError, ValueError):
                range_start = range_end = 0
                count = -1

            if range_start > 0 and range_end >= range_start:
                key = (str(message.SenderEmail or ""), range_start, range_end)
                _inventory_cache()[key] = count

        elif mode == "report_inventory_state":
            request_id = str(extra1 or "").strip()
            try:
                id_kit_model = int(message.Params[0])
                superior_id_kit_model = int(message.Params[1])
                salvage_kit_model = int(message.Params[2])

                occupied, capacity = Inventory.GetInventorySpace()
                occupied = int(occupied)
                capacity = int(capacity)

                id_kits = 0
                for model_id in (id_kit_model, superior_id_kit_model):
                    if model_id > 0:
                        id_kits += int(GLOBAL_CACHE.Inventory.GetModelCount(model_id))

                salvage_kits = (
                    int(GLOBAL_CACHE.Inventory.GetModelCount(salvage_kit_model))
                    if salvage_kit_model > 0
                    else 0
                )
            except Exception as exc:
                ConsoleLog(
                    MODULE_NAME,
                    f"[InventoryQuery] Local inventory-state query failed: {exc}",
                    Console.MessageType.Error,
                )
                occupied = capacity = id_kits = salvage_kits = -1

            sender = str(message.SenderEmail or "").strip()
            my_email_local = str(message.ReceiverEmail or "").strip()
            if sender:
                GLOBAL_CACHE.ShMem.SendMessage(
                    my_email_local,
                    sender,
                    SharedCommandType.InventoryQuery,
                    (
                        float(occupied),
                        float(capacity),
                        float(id_kits),
                        float(salvage_kits),
                    ),
                    ("inventory_state_reply", request_id, my_email_local, ""),
                )

        elif mode == "inventory_state_reply":
            request_id = str(extra1 or "").strip()
            try:
                occupied = int(message.Params[0])
                capacity = int(message.Params[1])
                id_kits = int(message.Params[2])
                salvage_kits = int(message.Params[3])
            except (TypeError, ValueError):
                occupied = capacity = id_kits = salvage_kits = -1

            sender_email = str(message.SenderEmail or "").strip()
            _inventory_state_cache()[(sender_email, request_id)] = (
                occupied,
                capacity,
                id_kits,
                salvage_kits,
            )
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)

    yield

# endregion

# region EquipItem
def EquipItem(index: int, message: SharedMessageStruct):
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    if len(message.Params) < 1:
        ConsoleLog(MODULE_NAME, "EquipItem: missing model_id param.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    try:
        model_id = int(message.Params[0])
    except Exception:
        ConsoleLog(MODULE_NAME, "EquipItem: invalid model_id.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
    if not item_id:
        ConsoleLog(MODULE_NAME, f"EquipItem: model_id {model_id} not found in inventory.", Console.MessageType.Warning)
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
        return

    GLOBAL_CACHE.Inventory.EquipItem(item_id, Player.GetAgentID())
    yield from Routines.Yield.wait(750)

    ConsoleLog(MODULE_NAME, f"EquipItem: equipped item_id {item_id} (model {model_id}).", Console.MessageType.Info, False)
    GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion


# region CollectorExchange
def CollectorExchange(index: int, message: SharedMessageStruct):
    """
    Perform a collector exchange locally on the receiving Guild Wars client.

    Params:
      0 = output model id
      1 = input/trade model id
      2 = input quantity required per exchange
      3 = desired output count

    The collector window must already be open on this client.
    """
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    try:
        output_model_id = int(message.Params[0])
        input_model_id = int(message.Params[1])
        exchange_rate = max(1, int(message.Params[2]))
        target_output_count = max(1, int(message.Params[3]))

        label = _extra_data(message)[0].strip() or str(input_model_id)

        def _model_count(model_id: int) -> int:
            try:
                return int(GLOBAL_CACHE.Inventory.GetModelCount(int(model_id)) or 0)
            except Exception:
                return 0

        def _find_offered_item_id() -> int:
            try:
                offered = GLOBAL_CACHE.Trading.Collector.GetOfferedItems() or []
            except Exception:
                offered = []

            for item_id in offered:
                try:
                    if int(GLOBAL_CACHE.Item.GetModelID(item_id) or 0) == output_model_id:
                        return int(item_id)
                except Exception:
                    continue
            return 0

        def _build_trade_items(required: int) -> tuple[list[int], list[int]]:
            remaining = max(0, int(required))
            item_ids: list[int] = []
            quantities: list[int] = []

            for item_id in GLOBAL_CACHE.Inventory.GetAllInventoryItemIds():
                item_id = int(item_id or 0)
                if item_id <= 0:
                    continue

                try:
                    if int(GLOBAL_CACHE.Item.GetModelID(item_id) or 0) != input_model_id:
                        continue
                    quantity = int(
                        GLOBAL_CACHE.Item.Properties.GetQuantity(item_id)
                        or 1
                    )
                except Exception:
                    continue

                if quantity <= 0:
                    continue

                take = min(quantity, remaining)
                if take > 0:
                    item_ids.append(item_id)
                    quantities.append(take)
                    remaining -= take

                if remaining <= 0:
                    break

            if remaining > 0:
                return [], []

            return item_ids, quantities

        current_output = _model_count(output_model_id)
        if current_output >= target_output_count:
            ConsoleLog(
                MODULE_NAME,
                (
                    f"CollectorExchange [{label}]: already has "
                    f"{current_output}/{target_output_count} converted item(s)."
                ),
                Console.MessageType.Info,
                False,
            )
            return

        # Give the collector panel a moment to populate its offered items.
        offered_item_id = 0
        waited_ms = 0
        while offered_item_id <= 0 and waited_ms < 5_000:
            offered_item_id = _find_offered_item_id()
            if offered_item_id > 0:
                break
            yield from Routines.Yield.wait(100)
            waited_ms += 100

        if offered_item_id <= 0:
            ConsoleLog(
                MODULE_NAME,
                f"CollectorExchange [{label}]: collector offer was not found.",
                Console.MessageType.Warning,
                False,
            )
            return

        exchanges_done = 0

        while _model_count(output_model_id) < target_output_count:
            trade_ids, trade_quantities = _build_trade_items(exchange_rate)
            if not trade_ids:
                break

            GLOBAL_CACHE.Trading.Collector.ExchangeItem(
                offered_item_id,
                0,
                trade_ids,
                trade_quantities,
            )

            elapsed_ms = 0
            while (
                not GLOBAL_CACHE.Trading.IsTransactionComplete()
                and elapsed_ms < 5_000
            ):
                yield from Routines.Yield.wait(100)
                elapsed_ms += 100

            if elapsed_ms >= 5_000:
                ConsoleLog(
                    MODULE_NAME,
                    f"CollectorExchange [{label}]: transaction timed out.",
                    Console.MessageType.Warning,
                    False,
                )
                break

            exchanges_done += 1
            yield from Routines.Yield.wait(250)

        final_output = _model_count(output_model_id)
        remaining_input = _model_count(input_model_id)

        ConsoleLog(
            MODULE_NAME,
            (
                f"CollectorExchange [{label}]: exchanged {exchanges_done} time(s); "
                f"output={final_output}/{target_output_count}, "
                f"remaining input={remaining_input}."
            ),
            (
                Console.MessageType.Success
                if final_output >= target_output_count
                else Console.MessageType.Warning
            ),
            False,
        )

    except Exception as exc:
        ConsoleLog(
            MODULE_NAME,
            f"CollectorExchange failed: {exc}",
            Console.MessageType.Error,
            False,
        )
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion


# region AddModelToLootWhitelist
def AddModelToLootWhitelist(index: int, message: SharedMessageStruct):
    """
    Add one model ID to the receiving client's LIVE loot whitelist.

    Params:
      0 = item model id

    This intentionally uses LootFilters().add_model(), which changes the live
    filter state only. It does not overwrite the user's persisted loot-filter
    configuration and model additions survive map changes during the run.
    """
    GLOBAL_CACHE.ShMem.MarkMessageAsRunning(message.ReceiverEmail, index)

    try:
        model_id = int(message.Params[0])
        label = _extra_data(message)[0].strip()

        if model_id <= 0:
            ConsoleLog(
                MODULE_NAME,
                "AddModelToLootWhitelist: invalid model_id.",
                Console.MessageType.Warning,
                False,
            )
            return

        LootFilters().add_model(model_id)

        ConsoleLog(
            MODULE_NAME,
            (
                f"Added model {model_id}"
                + (f" ({label})" if label else "")
                + " to the live loot whitelist."
            ),
            Console.MessageType.Info,
            False,
        )

        # Keep this routine as a coroutine so it is compatible with the
        # Messaging dispatcher used by all other shared commands.
        yield from Routines.Yield.wait(50)

    except Exception as exc:
        ConsoleLog(
            MODULE_NAME,
            f"AddModelToLootWhitelist failed: {exc}",
            Console.MessageType.Error,
            False,
        )
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)
# endregion


# region Account settings synchronization
def AccountSettingsSync(index: int, message: SharedMessageStruct) -> None:
    """Prepare, apply, or cancel one registered private System Settings copy."""

    try:
        from Py4GWCoreLib.py4gwcorelib_src.system_settings.account_copy import get_copy_service

        get_copy_service().handle_sync_message(message)
    except Exception as exc:
        ConsoleLog(MODULE_NAME, "Account settings sync failed: %s" % exc, Console.MessageType.Error, False)
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)


def AccountSettingsSyncResult(index: int, message: SharedMessageStruct) -> None:
    """Advance the source transaction after a target acknowledgement."""

    try:
        from Py4GWCoreLib.py4gwcorelib_src.system_settings.account_copy import get_copy_service

        get_copy_service().handle_result_message(message)
    except Exception as exc:
        ConsoleLog(MODULE_NAME, "Account settings sync result failed: %s" % exc,
                   Console.MessageType.Error, False)
    finally:
        GLOBAL_CACHE.ShMem.MarkMessageAsFinished(message.ReceiverEmail, index)


# endregion


# region ProcessMessages
def ProcessMessages():
    account_email = Player.GetAccountEmail()
    index, message = GLOBAL_CACHE.ShMem.GetNextMessage(account_email)

    if index == -1 or message is None:
        return

    _record_received_message(message)

    match message.Command:
        case SharedCommandType.TravelToMap:
            GLOBAL_CACHE.Coroutines.append(TravelToMap(index, message))
        case SharedCommandType.InviteToParty:
            GLOBAL_CACHE.Coroutines.append(InviteToParty(index, message))
        case SharedCommandType.LeaveParty:
            GLOBAL_CACHE.Coroutines.append(LeaveParty(index, message))
        case SharedCommandType.InteractWithTarget:
            GLOBAL_CACHE.Coroutines.append(InteractWithTarget(index, message))
        case SharedCommandType.TakeDialogWithTarget:
            GLOBAL_CACHE.Coroutines.append(TakeDialogWithTarget(index, message))
        case SharedCommandType.SendDialogToTarget:
            GLOBAL_CACHE.Coroutines.append(SendDialogToTarget(index, message))
        case SharedCommandType.SendDialog:
            GLOBAL_CACHE.Coroutines.append(SendDialog(index, message))
        case SharedCommandType.GetBlessing:
            GLOBAL_CACHE.Coroutines.append(GetBlessing(index, message))
        case SharedCommandType.OpenChest:
            GLOBAL_CACHE.Coroutines.append(OpenChest(index, message))
            pass
        case SharedCommandType.PickUpLoot:
            GLOBAL_CACHE.Coroutines.append(PickUpLoot(index, message))
        case SharedCommandType.UseSkill:
            GLOBAL_CACHE.Coroutines.append(UseSkill(index, message))
        case SharedCommandType.Resign:
            GLOBAL_CACHE.Coroutines.append(Resign(index, message))
        case SharedCommandType.BroadcastChatCommand:
            GLOBAL_CACHE.Coroutines.append(BroadcastChatCommand(index, message))
        case SharedCommandType.PixelStack:
            GLOBAL_CACHE.Coroutines.append(PixelStack(index, message))
        case SharedCommandType.BruteForceUnstuck:
            GLOBAL_CACHE.Coroutines.append(BruteForceUnstuck(index, message))
        case SharedCommandType.PCon:
            GLOBAL_CACHE.ShMem.MarkMessageAsRunning(account_email, index)
            GLOBAL_CACHE.Coroutines.append(UsePcon(index, message))
        case SharedCommandType.UseSummoningStone:
            GLOBAL_CACHE.Coroutines.append(UseSummoningStone(index, message))
        case SharedCommandType.IdentifyItems:
            pass
        case SharedCommandType.SalvageItems:
            pass
        case SharedCommandType.MerchantItems:
            GLOBAL_CACHE.Coroutines.append(MerchantItems(index, message))
        case SharedCommandType.MerchantMaterials:
            GLOBAL_CACHE.Coroutines.append(MerchantMaterials(index, message))
        case SharedCommandType.MerchantRules:
            GLOBAL_CACHE.Coroutines.append(MerchantRules(index, message))
        case SharedCommandType.Pycons:
            GLOBAL_CACHE.Coroutines.append(Pycons(index, message))
        case SharedCommandType.DisableHeroAI:
            GLOBAL_CACHE.Coroutines.append(MessageDisableHeroAI(index, message))
        case SharedCommandType.EnableHeroAI:
            GLOBAL_CACHE.Coroutines.append(MessageEnableHeroAI(index, message))
        case SharedCommandType.ConsoleMessage:
            GLOBAL_CACHE.Coroutines.append(ConsoleMessage(index, message))
        case SharedCommandType.SetActiveTitle:
            GLOBAL_CACHE.Coroutines.append(SetActiveTitle(index, message))
        case SharedCommandType.PressKey:
            GLOBAL_CACHE.Coroutines.append(PressKey(index, message))
        case SharedCommandType.DonateToGuild:
            GLOBAL_CACHE.Coroutines.append(DonateToGuild(index, message))
        case SharedCommandType.SetWindowGeometry:
            GLOBAL_CACHE.Coroutines.append(SetWindowGeometry(index, message))
        case SharedCommandType.SetWindowActive:
            GLOBAL_CACHE.Coroutines.append(SetWindowActive(index, message))
        case SharedCommandType.SetWindowTitle:
            GLOBAL_CACHE.Coroutines.append(SetWindowTitle(index, message))
        case SharedCommandType.SetBorderless:
            GLOBAL_CACHE.Coroutines.append(SetBorderless(index, message))
        case SharedCommandType.SetAlwaysOnTop:
            GLOBAL_CACHE.Coroutines.append(SetAlwaysOnTop(index, message))
        case SharedCommandType.UseItem:
            GLOBAL_CACHE.Coroutines.append(UseItem(index, message))
        case SharedCommandType.FlashWindow:
            GLOBAL_CACHE.Coroutines.append(FlashWindow(index, message))
        case SharedCommandType.RequestAttention:
            GLOBAL_CACHE.Coroutines.append(RequestAttention(index, message))
        case SharedCommandType.SetTransparentClickThrough:
            GLOBAL_CACHE.Coroutines.append(SetTransparentClickThrough(index, message))
        case SharedCommandType.SetOpacity:
            GLOBAL_CACHE.Coroutines.append(SetOpacity(index, message))
        case SharedCommandType.PauseWidgets:
            GLOBAL_CACHE.Coroutines.append(PauseWidgets(index, message))
        case SharedCommandType.ResumeWidgets:
            GLOBAL_CACHE.Coroutines.append(ResumeWidgets(index, message))
        case SharedCommandType.EnableWidget:
            GLOBAL_CACHE.Coroutines.append(EnableWidget(index, message))
        case SharedCommandType.DisableWidget:
            GLOBAL_CACHE.Coroutines.append(DisableWidget(index, message))
        case SharedCommandType.SwitchCharacter:
            GLOBAL_CACHE.Coroutines.append(SwitchCharacter(index, message))
        case SharedCommandType.LoadSkillTemplate:
            GLOBAL_CACHE.Coroutines.append(LoadSkillTemplate(index, message))
        case SharedCommandType.SkipCutscene:
            GLOBAL_CACHE.Coroutines.append(SkipCutscene(index, message))
        case SharedCommandType.TravelToGuildHall:
            GLOBAL_CACHE.Coroutines.append(TravelToGuildHall(index, message))
        case SharedCommandType.UseSkillCombatPrep:
            GLOBAL_CACHE.Coroutines.append(UseSkillCombatPrep(index, message))
        case SharedCommandType.SetActiveTitle:
            GLOBAL_CACHE.Coroutines.append(SetActiveTitle(index, message))
        case SharedCommandType.SetActiveQuest:
            GLOBAL_CACHE.Coroutines.append(SetActiveQuest(index, message))
        case SharedCommandType.AbandonQuest:
            GLOBAL_CACHE.Coroutines.append(AbandonQuest(index, message))
        case SharedCommandType.RestockAllPcons:
            GLOBAL_CACHE.Coroutines.append(RestockAllPcons(index, message))
        case SharedCommandType.RestockConset:
            GLOBAL_CACHE.Coroutines.append(RestockConset(index, message))
        case SharedCommandType.SetResurrectionScroll:
            # The generic fallback previously consumed this command without
            # applying it, causing the native HeroAI button to toggle only local.
            try:
                from Py4GWCoreLib.HeroAI import resurrection_scroll
                resurrection_scroll.apply_state_command(message)
            except Exception as exc:
                ConsoleLog(MODULE_NAME, f"SetResurrectionScroll failed: {exc}", Console.MessageType.Error, False)
            finally:
                GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, index)
        case SharedCommandType.RestockResurrectionScroll:
            GLOBAL_CACHE.Coroutines.append(RestockResurrectionScroll(index, message))
        case SharedCommandType.RestockSummoningStones:
            GLOBAL_CACHE.Coroutines.append(RestockSummoningStones(index, message))
        case SharedCommandType.RestockItem:
            GLOBAL_CACHE.Coroutines.append(RestockItem(index, message))
        case SharedCommandType.WithdrawGold:
            GLOBAL_CACHE.Coroutines.append(WithdrawGold(index, message))
        case SharedCommandType.InventoryQuery:
            GLOBAL_CACHE.Coroutines.append(InventoryQuery(index, message))
        case SharedCommandType.EquipItem:
            GLOBAL_CACHE.Coroutines.append(EquipItem(index, message))
        case SharedCommandType.CollectorExchange:
            GLOBAL_CACHE.Coroutines.append(CollectorExchange(index, message))
        case SharedCommandType.AddModelToLootWhitelist:
            GLOBAL_CACHE.Coroutines.append(AddModelToLootWhitelist(index, message))
        case SharedCommandType.AccountSettingsSync:
            AccountSettingsSync(index, message)
        case SharedCommandType.AccountSettingsSyncResult:
            AccountSettingsSyncResult(index, message)
        case SharedCommandType.LootEx:
            # privately Handled Command, by frenkey
            pass
        case SharedCommandType.ReservedLegacyCommand:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, index)
            pass
        case _:
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, index)
            pass


# endregion


def main():
    ExpireHeroAIHolds()
    HealStaleHeroAISnapshot(Player.GetAccountEmail())
    _process_pending_widget_enables()
    ProcessMessages()
    try:
        from Py4GWCoreLib.py4gwcorelib_src.system_settings.account_copy import get_copy_service

        get_copy_service().tick()
    except Exception:
        pass


if __name__ == "__main__":
    main()
