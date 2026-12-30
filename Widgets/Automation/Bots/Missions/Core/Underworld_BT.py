"""Underworld BT migration (Planner-first, harmonized with Shards).

This is a genuine BottingTree script: no legacy Botting FSM, no FSM jump,
no generator-managed legacy movement. Implemented through Dhuum (last sections require in-game validation).

START: outpost preparation or already inside Underworld, as party leader.
Dhuum completes the current Underworld itinerary; see the Dhuum tab before running.
Requires Sources.ApoSource.ApoBottingLib.wrappers and current BottingTree.
"""
from __future__ import annotations

import time
import os
import json
import unicodedata
from datetime import datetime, timezone
from collections.abc import Callable

import PyImGui
import PySystem
from Py4GWCoreLib import Agent, AgentArray, Map, GLOBAL_CACHE, Player, SharedCommandType, Inventory, JsonFactory
from Py4GWCoreLib.Quest import Quest
from Py4GWCoreLib.enums import CONSUMABLE_MODELID_TO_EFFECT_NAME
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.ImGui_src.types import Alignment
from Py4GWCoreLib import ImGui
from Py4GWCoreLib.py4gwcorelib_src.Color import Color
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.native_src.internals.types import Vec2f
from Py4GWCoreLib.enums_src.Player_enums import PlayerStatus
from Py4GWCoreLib.enums_src.GameData_enums import Range
from Py4GWCoreLib.EnemyBlacklist import EnemyBlacklist
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings
from Py4GWCoreLib.enums_src.Model_enums import ModelID
from Py4GWCoreLib.enums_src.Map_enums import name_to_map_id
from Py4GWCoreLib.routines_src.behaviourtrees_src.constants.lists import CONSET_UPKEEPS, CONSUMABLE_UPKEEPS as ALL_CONSUMABLE_UPKEEPS
from Py4GWCoreLib.routines_src.behaviourtrees_src.shared import BTShared
from Sources.Sky.DungeonParty import DungeonPartyConfig
from Sources.Sky.ConsumableRestockUI import draw_restock_group_grid
from Sources.ApoSource.ApoBottingLib import wrappers as BT
from Widgets.System.Messaging import (
    get_inventory_state, reset_inventory_state,
    get_inventory_count, reset_inventory_count,
)

MODULE_NAME = "Underworld BT"
MODULE_CATEGORY = "Automation"
MODULE_TAGS = ["Underworld", "UW", "Multibox", "BottingTree"]
MODULE_DESCRIPTION = "BT-only UW migration: Chamber through Dhuum, with configurable Dhuum party options."
UW_MAP_ID = 72
TEXTURE = os.path.join(PySystem.Console.get_projects_path(), 'Assets', 'Textures', 'Module_Icons', 'Underworld.png')
MODULE_ICON = "Assets\\Textures\\Module_Icons\\Underworld.png"

# Original Underworld.py dialogue and quest IDs; kept unmodified.
QUEST_CLEAR = 101
QUEST_RESTORE_MONUMENTS = 109
QUEST_DEMON_ASSASSIN = 104
QUEST_FOUR_HORSEMEN = 106
QUEST_TERRORWEB_QUEEN = 107
NPC_LOST_SOUL = 2425
NPC_REAPER = 2399

# Same shared Settings + Party + Restock UI components used by Shards.
INI_PATH = "Widgets/Automation/Bots/Missions/Dungeons/Underworld BT"
INI_FILENAME = "Underworld_BT.ini"
_settings = Settings(f"{INI_PATH}/{INI_FILENAME}", "global")
_party_config = DungeonPartyConfig(_settings)
_settings_loaded = False
_use_hard_mode = True
_restock_conset = True
_restock_uw_scrolls = True
_activate_conset = True
_prefer_heroes_trifecta = False
_limit_conset_2h = False
_CONSET_LIMIT_MS = 2 * 60 * 60 * 1000
_restock_pcons = True
_activate_pcons = True
_restock_morale = True
_activate_morale = True
_use_summoning_stone = True
# Selection matches the legacy UW entry points, where scroll use is mandatory.
ENTRYPOINTS = (
    ("Embark Beach", int(name_to_map_id["Embark Beach"])),
    ("Temple of the Ages", int(name_to_map_id["Temple of the Ages"])),
    ("Chantry of Secrets", int(name_to_map_id["Chantry of Secrets"])),
    ("Zin Ku Corridor", int(name_to_map_id["Zin Ku Corridor"])),
)
_entrypoint_index = 0
# Shards of Orr inventory maintenance: local InventoryQuery on each client.
EYE_OF_THE_NORTH = 642
INVENTORY_BAG_IDS = frozenset((1, 2, 3, 4))
ID_KIT_MODEL_IDS = (int(ModelID.Superior_Identification_Kit.value),)
SALVAGE_KIT_MODEL_IDS = (int(ModelID.Superior_Salvage_Kit.value),)
MERCHANT_RULES_WIDGET_NAME = "MerchantRules"
INVENTORY_TRAVEL_REGION = 2
INVENTORY_TRAVEL_DISTRICT = 1
INVENTORY_TRAVEL_LANGUAGE = 0
INVENTORY_MAINTENANCE_RETRY_COUNT = 2
INVENTORY_SNAPSHOT_SETTLE_MS = 2_000
INVENTORY_TRAVEL_TIMEOUT_MS = 60_000
INVENTORY_MERCHANT_TIMEOUT_MS = 240_000
_INVENTORY_QUERY_POLL_MS = 200
_INVENTORY_QUERY_TIMEOUT_MS = 10_000
_inventory_maintenance_enabled = True
_inventory_min_free_slots = 5
_inventory_min_id_kits = 1
_inventory_min_salvage_kits = 2
_inventory_status_snapshot: dict[str, dict[str, object]] = {}

UW_SCROLL_MODEL_ID = 3746
MORALE_MODELS = (int(ModelID.Four_Leaf_Clover.value), int(ModelID.Honeycomb.value))
PCON_MODELS = tuple(int(mid) for mid in ALL_CONSUMABLE_UPKEEPS
                    if int(mid) not in CONSET_UPKEEPS and int(mid) not in MORALE_MODELS)
# Share the Restock design and item definitions with Shards, without importing
# its bot instance or any of its runtime state.
RESTOCK_DEFS = (
    ("Conset", "Essence of Celerity", int(ModelID.Essence_Of_Celerity.value), "Essence", 10),
    ("Conset", "Grail of Might", int(ModelID.Grail_Of_Might.value), "Grail", 10),
    ("Conset", "Armor of Salvation", int(ModelID.Armor_Of_Salvation.value), "Armor", 10),
    ("Personal PCons", "Birthday Cupcake", int(ModelID.Birthday_Cupcake.value), "Cupcake", 10),
    ("Personal PCons", "Golden Egg", int(ModelID.Golden_Egg.value), "Egg", 10),
    ("Personal PCons", "Candy Corn", int(ModelID.Candy_Corn.value), "CandyCorn", 10),
    ("Personal PCons", "Candy Apple", int(ModelID.Candy_Apple.value), "CandyApple", 10),
    ("Personal PCons", "Pumpkin Pie", int(ModelID.Slice_Of_Pumpkin_Pie.value), "PumpkinPie", 10),
    ("Personal PCons", "Drake Kabob", int(ModelID.Drake_Kabob.value), "DrakeKabob", 10),
    ("Personal PCons", "Skalefin Soup", int(ModelID.Bowl_Of_Skalefin_Soup.value), "SkalefinSoup", 10),
    ("Personal PCons", "Pahnai Salad", int(ModelID.Pahnai_Salad.value), "PahnaiSalad", 10),
    ("Personal PCons", "War Supplies", int(ModelID.War_Supplies.value), "WarSupplies", 10),
    ("Morale", "Four-Leaf Clover", int(ModelID.Four_Leaf_Clover.value), "Clover", 10),
    ("Morale", "Honeycomb", int(ModelID.Honeycomb.value), "Honeycomb", 10),
    ("Summoning", "Legionnaire Crystal", int(ModelID.Legionnaire_Summoning_Crystal.value), "Legionnaire", 10),
    ("Summoning", "Tengu Stone", int(ModelID.Tengu_Summon.value), "Tengu", 10),
    ("Summoning", "Mysterious Stone", int(ModelID.Mysterious_Summon.value), "Mysterious", 10),
    ("UW Entry", "Passage Scroll to the Underworld", UW_SCROLL_MODEL_ID, "UWScroll", 5),
)
_restock_quantities = {mid:default for _,_,mid,_,default in RESTOCK_DEFS}
_configured_upkeeps = None
# Latched on Dhuum chest appearance: consumable/summon services stay off through loot.
_dhuum_chest_detected = False

# Exact Shards direct PCon upkeep mechanics, adapted to Underworld (map 72).
# Core ConfigureUpkeep continues managing consets only.
_PCON_DIRECT_DISPATCH_INTERVAL_MS = 650
PCON_USAGE_LOG = False
_pcon_direct_index = 0
_pcon_direct_last_dispatch_ms = 0
_pcon_direct_runtime_logged = False
_pcon_direct_last_recipient_signature: tuple[str, ...] = ()
_pcon_direct_morale_remote_index = 0
_PCON_PARTY_MORALE_TARGET_BY_MODEL = {
    int(ModelID.Four_Leaf_Clover.value): 100,
    int(ModelID.Honeycomb.value): 110,
}


def _load_settings() -> None:
    global _settings_loaded, _use_hard_mode, _restock_conset, _restock_uw_scrolls, _activate_conset
    global _restock_pcons, _activate_pcons, _restock_morale, _activate_morale
    global _use_summoning_stone, _entrypoint_index
    if _settings_loaded:
        return
    values = (
        ("HardMode", "_use_hard_mode"),
        ("RestockUWScrolls", "_restock_uw_scrolls"),
        ("RestockConset", "_restock_conset"), ("ActivateConset", "_activate_conset"),
        ("PreferHeroesTrifecta", "_prefer_heroes_trifecta"),
        ("LimitConset2h", "_limit_conset_2h"),
        ("RestockPcons", "_restock_pcons"), ("ActivatePcons", "_activate_pcons"),
        ("RestockMorale", "_restock_morale"), ("ActivateMorale", "_activate_morale"),
        ("UseSummoningStone", "_use_summoning_stone"),
    )
    for key, var in values:
        globals()[var] = bool(_settings.get_bool("Settings", key, globals()[var]))
    global _inventory_maintenance_enabled, _inventory_min_free_slots
    global _inventory_min_id_kits, _inventory_min_salvage_kits
    _inventory_maintenance_enabled = bool(_settings.get_bool("Settings", "InventoryMaintenanceEnabled", True))
    _inventory_min_free_slots = max(0, int(_settings.get_int("Settings", "InventoryMinFreeSlots", 5)))
    _inventory_min_id_kits = max(0, int(_settings.get_int("Settings", "InventoryMinIdKits", 1)))
    _inventory_min_salvage_kits = max(0, int(_settings.get_int("Settings", "InventoryMinSalvageKits", 2)))
    _entrypoint_index = max(0, min(len(ENTRYPOINTS)-1,
        int(_settings.get_int("Settings", "Entrypoint", 0))))
    for _group, _label, mid, key, default in RESTOCK_DEFS:
        _restock_quantities[mid] = max(0, int(_settings.get_int("Settings", "Restock"+key, default)))
    _settings_loaded = True


def _save_settings() -> None:
    flags = {
        "HardMode": _use_hard_mode,
        "RestockUWScrolls": _restock_uw_scrolls,
        "RestockConset": _restock_conset, "ActivateConset": _activate_conset,
        "PreferHeroesTrifecta": _prefer_heroes_trifecta,
        "LimitConset2h": _limit_conset_2h,
        "RestockPcons": _restock_pcons, "ActivatePcons": _activate_pcons,
        "RestockMorale": _restock_morale, "ActivateMorale": _activate_morale,
        "UseSummoningStone": _use_summoning_stone,
        "Entrypoint": _entrypoint_index,
    }
    for key,value in flags.items():
        _settings.set("Settings", key, value)
    _settings.set("Settings", "InventoryMaintenanceEnabled", _inventory_maintenance_enabled)
    _settings.set("Settings", "InventoryMinFreeSlots", int(_inventory_min_free_slots))
    _settings.set("Settings", "InventoryMinIdKits", int(_inventory_min_id_kits))
    _settings.set("Settings", "InventoryMinSalvageKits", int(_inventory_min_salvage_kits))
    for _group, _label, mid, key, _default in RESTOCK_DEFS:
        _settings.set("Settings", "Restock"+key, int(_restock_quantities.get(mid,0)))


def _draw_run_config() -> None:
    global _use_hard_mode, _restock_conset, _restock_uw_scrolls, _activate_conset
    global _restock_pcons, _activate_pcons, _restock_morale, _activate_morale
    global _use_summoning_stone, _entrypoint_index
    _load_settings()
    PyImGui.text("Underworld Run Config")
    PyImGui.separator()
    index = int(PyImGui.combo("Entry point", _entrypoint_index, [name for name,_ in ENTRYPOINTS]))
    if index != _entrypoint_index:
        _entrypoint_index = max(0,min(len(ENTRYPOINTS)-1,index))
        _save_settings()
    new = PyImGui.checkbox("Hard Mode (HM)",_use_hard_mode)
    if new != _use_hard_mode:
        _use_hard_mode=new; _save_settings()
    PyImGui.separator()
    previous_group = None
    for group, label, name in (
        ("UW Entry", "Restock UW passage scrolls (leader only)", "_restock_uw_scrolls"),
        ("Conset", "Restock conset from storage", "_restock_conset"),
        ("Conset", "Activate / maintain conset", "_activate_conset"),
        ("Conset", "Prefer Heroes' Trifecta", "_prefer_heroes_trifecta"),
        ("Conset", "Stop conset upkeep after 2h in UW", "_limit_conset_2h"),
        ("Personal PCons", "Restock pcons from storage", "_restock_pcons"),
        ("Personal PCons", "Activate / maintain pcons", "_activate_pcons"),
        ("Morale", "Restock morale cons from storage", "_restock_morale"),
        ("Morale", "Activate / maintain morale cons", "_activate_morale"),
        ("Summoning", "Use summoning stones", "_use_summoning_stone"),
    ):
        if group != previous_group:
            PyImGui.separator(); PyImGui.text(group)
        previous_group = group
        old=globals()[name]
        new=PyImGui.checkbox(label,old)
        if new != old:
            globals()[name]=new
            _save_settings()
            if name in ("_activate_conset", "_limit_conset_2h", "_prefer_heroes_trifecta"):
                _sync_upkeeps(force=True)
    PyImGui.text_wrapped("Party heroes are configured in Party. UW passage scroll stock is configured in Restock and withdrawn only by the leader before entry.")
    global _inventory_maintenance_enabled, _inventory_min_free_slots
    global _inventory_min_id_kits, _inventory_min_salvage_kits
    PyImGui.separator()
    PyImGui.text("Inventory maintenance (Shards of Orr)")
    value = PyImGui.checkbox("Run MerchantRules when inventory is low", _inventory_maintenance_enabled)
    if value != _inventory_maintenance_enabled:
        _inventory_maintenance_enabled = value
        _save_settings()
    if _inventory_maintenance_enabled:
        for label, attr in (
            ("Minimum free slots", "_inventory_min_free_slots"),
            ("Minimum Superior ID kits (0 = disabled)", "_inventory_min_id_kits"),
            ("Minimum Superior salvage kits (0 = disabled)", "_inventory_min_salvage_kits"),
        ):
            old = int(globals()[attr])
            new = max(0, int(PyImGui.input_int(label, old)))
            if new != old:
                globals()[attr] = new
                _save_settings()
        PyImGui.text_wrapped(
            "Checks actual bags and Superior kits on every active multibox account. "
            "MerchantRules uses the active Shards of Orr profile and receives the requested kit stocks. "
            "Maintenance is attempted in Eye of the North, before UW party setup. "
            "A fresh mandatory check blocks the passage scroll if thresholds are not met."
        )
    PyImGui.text_wrapped("PCons are maintained on the UW party via Shards direct multibox dispatcher. Morale items are triggered only below their targets.")


def _draw_restock_config() -> None:
    _load_settings()
    PyImGui.text("Restock targets (same UI component as Shards)")
    PyImGui.text_wrapped("A target of 0 disables that item. UW Entry scrolls are restocked on the leader only; other groups are per account.")
    enabled={"UW Entry":_restock_uw_scrolls, "Conset":_restock_conset,"Personal PCons":_restock_pcons,
             "Morale":_restock_morale,"Summoning":_use_summoning_stone}
    changed=False
    for group in ("UW Entry","Conset","Personal PCons","Morale","Summoning"):
        items=[(label,mid,default) for grp,label,mid,key,default in RESTOCK_DEFS if grp==group]
        changed=draw_restock_group_grid(group, items, _restock_quantities,
                   group_enabled=enabled[group],columns=4,icon_size=48.0) or changed
    if changed: _save_settings()


def _restock_node() -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        enabled={"Conset":_restock_conset,"Personal PCons":_restock_pcons,
                 "Morale":_restock_morale,"Summoning":_use_summoning_stone}
        items=[(mid,int(_restock_quantities.get(mid,0))) for grp,label,mid,key,default in RESTOCK_DEFS
               if grp != "UW Entry" and enabled[grp] and int(_restock_quantities.get(mid,0))>0]
        if not items:
            return BT.Succeeder("NoRestockItemsSelected")
        return BTShared.RestockItems(items,party_only=True,include_self=True,
                   allow_missing=True,refs_blackboard_prefix="uw_restock",
                   timeout_ms=30_000,poll_interval_ms=100,log=True)
    return BT.Subtree(name="Restock Selected Consumables", subtree_fn=_build)


def _uw_scroll_restock_node() -> BehaviorTree:
    """Native local BT restock; only the leader needs the entry scroll.

    This must NOT use BTShared.RestockItems, which would withdraw from each
    follower account's storage too.
    """
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        quantity = int(_restock_quantities.get(UW_SCROLL_MODEL_ID, 0))
        if not _restock_uw_scrolls or quantity <= 0:
            return BT.Succeeder("UW Scroll Restock Disabled")
        return BT.RestockItems(
            model_id=UW_SCROLL_MODEL_ID,
            desired_quantity=quantity,
            allow_missing=False,
        )
    return BT.Subtree(name="Restock UW Passage Scrolls on Leader", subtree_fn=_build)




# Shards multibox inventory service, adapted to UW entry preparation.
def _inventory_accounts() -> list[object]:
    """Return the active accounts targeted by shared BT commands.

    Unlike the statistics view, inventory maintenance respects BottingTree
    account isolation so unrelated active clients are never moved or checked.
    """
    try:
        accounts = GLOBAL_CACHE.ShMem.GetAllAccountData(sort_results=False)
    except TypeError:
        accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
    except Exception:
        accounts = []

    unique: list[object] = []
    seen: set[str] = set()
    for account in accounts or []:
        email = str(getattr(account, "AccountEmail", "") or "").strip()
        if not email or email in seen:
            continue
        seen.add(email)
        unique.append(account)
    return unique


def _shared_account_label(account: object) -> str:
    agent_data = getattr(account, "AgentData", None)
    character_name = str(getattr(agent_data, 'CharacterName', '') or '').strip()
    if character_name:
        return character_name
    return str(getattr(account, "AccountEmail", "") or "Unknown account")


def _shared_account_map_id(account: object) -> int:
    agent_data = getattr(account, "AgentData", None)
    map_data = getattr(agent_data, "Map", None)
    return int(getattr(map_data, "MapID", 0) or 0)


def _shared_account_map_instance(account: object) -> tuple[int, int, int, int]:
    agent_data = getattr(account, "AgentData", None)
    map_data = getattr(agent_data, "Map", None)
    return (int(getattr(map_data, 'MapID', 0) or 0), int(getattr(map_data, 'Region', 0) or 0), int(getattr(map_data, 'District', 0) or 0), int(getattr(map_data, 'Language', 0) or 0))


def _iter_shared_inventory_slots(account: object):
    """Yield mirrored slots only for diagnostic item listing.

    Threshold decisions do NOT use this SharedMemory snapshot. Capacity and
    free-slot counts are queried locally on each client through InventoryQuery.
    """
    inventory_bags = getattr(account, "InventoryBags", None)
    if inventory_bags is None:
        return

    for bag in inventory_bags.iter_bags():
        bag_id = int(getattr(bag, "BagID", 0) or 0)
        if bag_id not in INVENTORY_BAG_IDS:
            continue
        for slot in bag.Slots:
            yield bag_id, slot


def _local_inventory_state() -> tuple[int, int, int, int]:
    occupied, capacity = Inventory.GetInventorySpace()
    id_kits = sum(
        int(GLOBAL_CACHE.Inventory.GetModelCount(model_id))
        for model_id in ID_KIT_MODEL_IDS
    )
    salvage_kits = sum(
        int(GLOBAL_CACHE.Inventory.GetModelCount(model_id))
        for model_id in SALVAGE_KIT_MODEL_IDS
    )
    return int(occupied), int(capacity), int(id_kits), int(salvage_kits)


def _inventory_target_accounts() -> list[tuple[str, str]]:
    """Return every active account as (email, display label), including self."""
    targets: list[tuple[str, str]] = []
    seen: set[str] = set()

    for account in _inventory_accounts():
        email = str(getattr(account, "AccountEmail", "") or "").strip()
        if not email or email in seen:
            continue
        seen.add(email)
        targets.append((email, _shared_account_label(account)))

    local_email = str(Player.GetAccountEmail() or "").strip()
    if local_email and local_email not in seen:
        local_name = str(Player.GetName() or "").strip()
        targets.append((local_email, local_name or local_email))

    return targets


def _build_inventory_status(
    email: str,
    label: str,
    state: tuple[int, int, int, int] | None,
) -> dict[str, object]:
    if state is None:
        occupied = capacity = id_kits = salvage_kits = -1
    else:
        occupied, capacity, id_kits, salvage_kits = (int(value) for value in state)

    available = capacity > 0 and occupied >= 0 and occupied <= capacity
    free_slots = max(0, capacity - occupied) if available else 0

    return {
        "email": str(email),
        "label": str(label),
        "available": available,
        "capacity": capacity,
        "occupied": occupied,
        "free_slots": free_slots,
        "id_kits": id_kits,
        "salvage_kits": salvage_kits,
    }


def _inventory_account_statuses() -> list[dict[str, object]]:
    statuses: list[dict[str, object]] = []

    for raw_status in _inventory_status_snapshot.values():
        status = dict(raw_status)
        account_issues: list[str] = []

        if not bool(status.get("available", False)):
            account_issues.append("inventory query unavailable")
        else:
            free_slots = int(status.get("free_slots", 0) or 0)
            id_kits = int(status.get("id_kits", 0) or 0)
            salvage_kits = int(status.get("salvage_kits", 0) or 0)

            if _inventory_min_free_slots > 0 and free_slots < _inventory_min_free_slots:
                account_issues.append(f"free slots {free_slots}/{_inventory_min_free_slots}")
            if _inventory_min_id_kits > 0 and id_kits < _inventory_min_id_kits:
                account_issues.append(f"ID kits {id_kits}/{_inventory_min_id_kits}")
            if _inventory_min_salvage_kits > 0 and salvage_kits < _inventory_min_salvage_kits:
                account_issues.append(f"salvage kits {salvage_kits}/{_inventory_min_salvage_kits}")

        status["issues"] = account_issues
        statuses.append(status)

    return statuses


def _inventory_maintenance_issues() -> list[str]:
    statuses = _inventory_account_statuses()
    if not statuses:
        return ["No active account inventory query result is available."]

    return [
        f"{status['label']}: {', '.join(status['issues'])}"
        for status in statuses
        if status["issues"]
    ]


def _log_inventory_statuses(statuses: list[dict[str, object]]) -> None:
    if not statuses:
        PySystem.Console.Log(
            MODULE_NAME,
            "[Inventory] No active account inventory query result is available.",
            PySystem.Console.MessageType.Warning,
        )
        return

    for status in statuses:
        issues = list(status["issues"])
        result = "MAINTENANCE" if issues else "OK"
        if bool(status.get("available", False)):
            message = (
                f"[Inventory] {status['label']}: free={status['free_slots']}/{status['capacity']}, "
                f"occupied={status['occupied']}, Superior ID kits={status['id_kits']}, "
                f"Superior salvage kits={status['salvage_kits']} -> {result}"
            )
        else:
            message = f"[Inventory] {status['label']}: local inventory query unavailable -> {result}"

        PySystem.Console.Log(
            MODULE_NAME,
            message,
            PySystem.Console.MessageType.Warning if issues else PySystem.Console.MessageType.Info,
        )


def _query_all_inventory_states_node(
    name: str,
    *,
    timeout_ms: int=_INVENTORY_QUERY_TIMEOUT_MS,
) -> BehaviorTree:
    """Query real inventory state locally on every active Guild Wars client."""
    state: dict[str, object] = {
        "started": False,
        "request_id": "",
        "sender_email": "",
        "pending": {},
        "results": {},
        "started_at": 0.0,
    }

    def _reset() -> None:
        state["started"] = False
        state["request_id"] = ""
        state["sender_email"] = ""
        state["pending"] = {}
        state["results"] = {}
        state["started_at"] = 0.0

    def _finish() -> BehaviorTree.NodeState:
        global _inventory_status_snapshot
        _inventory_status_snapshot = dict(state["results"])
        _reset()
        return BehaviorTree.NodeState.SUCCESS

    def _start() -> None:
        request_id = f"uw_inventory_state_{int(time.monotonic() * 1000)}"
        sender_email = str(Player.GetAccountEmail() or "").strip()
        targets = _inventory_target_accounts()

        results: dict[str, dict[str, object]] = {}
        pending: dict[str, str] = {}

        for email, label in targets:
            if email == sender_email:
                try:
                    local_state = _local_inventory_state()
                except Exception as exc:
                    PySystem.Console.Log(
                        MODULE_NAME,
                        f"[Inventory] Local inventory query failed on {label}: {exc}",
                        PySystem.Console.MessageType.Error,
                    )
                    local_state = None
                results[email] = _build_inventory_status(email, label, local_state)
                continue

            if not sender_email:
                results[email] = _build_inventory_status(email, label, None)
                continue

            reset_inventory_state(email, request_id)
            GLOBAL_CACHE.ShMem.SendMessage(
                sender_email,
                email,
                SharedCommandType.InventoryQuery,
                (
                    float(ID_KIT_MODEL_IDS[0] if len(ID_KIT_MODEL_IDS) > 0 else 0),
                    float(ID_KIT_MODEL_IDS[1] if len(ID_KIT_MODEL_IDS) > 1 else 0),
                    float(SALVAGE_KIT_MODEL_IDS[0] if SALVAGE_KIT_MODEL_IDS else 0),
                    0.0,
                ),
                ("report_inventory_state", request_id, "", ""),
            )
            pending[email] = label

        state["started"] = True
        state["request_id"] = request_id
        state["sender_email"] = sender_email
        state["pending"] = pending
        state["results"] = results
        state["started_at"] = time.monotonic()

        PySystem.Console.Log(
            MODULE_NAME,
            f"[Inventory] Requested real inventory state from {len(targets)} active account(s).",
            PySystem.Console.MessageType.Info,
        )

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        try:
            if bool(node.blackboard.get("USER_INTERRUPT_ACTIVE", False)):
                _reset()
                return BehaviorTree.NodeState.FAILURE

            if not bool(state["started"]):
                _start()

            pending: dict[str, str] = state["pending"]
            request_id = str(state["request_id"])

            for email in list(pending):
                reply = get_inventory_state(email, request_id)
                if reply is None:
                    continue
                label = pending.pop(email)
                state["results"][email] = _build_inventory_status(email, label, reply)

            if not pending:
                return _finish()

            elapsed_ms = int(
                (time.monotonic() - float(state["started_at"])) * 1000.0
            )
            if elapsed_ms < max(0, int(timeout_ms)):
                return BehaviorTree.NodeState.RUNNING

            for email, label in list(pending.items()):
                state["results"][email] = _build_inventory_status(email, label, None)
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[Inventory] Real inventory query timed out for {label}.",
                    PySystem.Console.MessageType.Warning,
                )
            pending.clear()
            return _finish()

        except Exception as exc:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[Inventory] Multibox inventory-state query failed: {exc}",
                PySystem.Console.MessageType.Error,
            )
            return _finish()

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=name,
            action_fn=_tick,
            aftercast_ms=_INVENTORY_QUERY_POLL_MS,
        )
    )


def _inventory_recipient_emails() -> list[str]:
    """Return every currently active account that must receive maintenance."""
    return [email for email, _label in _inventory_target_accounts()]


def _inventory_maintenance_trigger_node() -> BehaviorTree:
    def _log(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        statuses = _inventory_account_statuses()
        trigger_labels = [str(status["label"]) for status in statuses if status["issues"]]
        recipients = _inventory_recipient_emails()
        trigger_text = ", ".join(trigger_labels) if trigger_labels else "inventory verification"
        recipient_text = ", ".join(
            str(status["label"])
            for status in statuses
            if str(status["email"]) in recipients
        )
        PySystem.Console.Log(
            MODULE_NAME,
            (
                f"[Inventory] Maintenance triggered by: {trigger_text}. "
                f"MerchantRules will run on ALL {len(recipients)} active account(s)"
                + (f": {recipient_text}." if recipient_text else ".")
            ),
            PySystem.Console.MessageType.Warning,
        )
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="Log Collective Inventory Maintenance Trigger",
            action_fn=_log,
            aftercast_ms=0,
        )
    )


def _inventory_model_label(model_id: int) -> str:
    try:
        return str(ModelID(int(model_id)).name)
    except Exception:
        return f"model_{int(model_id)}"


def _log_unhealthy_inventory_contents() -> None:
    """Log mirrored item contents for accounts that still fail local-query thresholds."""
    status_by_email = {
        str(status["email"]): status
        for status in _inventory_account_statuses()
        if status["issues"]
    }

    for account in _inventory_accounts():
        email = str(getattr(account, "AccountEmail", "") or "").strip()
        status = status_by_email.get(email)
        if status is None:
            continue

        label = str(status["label"])
        entries: list[str] = []
        for bag_id, slot in _iter_shared_inventory_slots(account):
            model_id = int(getattr(slot, "ModelID", 0) or 0)
            quantity = int(getattr(slot, "Quantity", 0) or 0)
            if model_id <= 0 or quantity <= 0:
                continue
            slot_no = int(getattr(slot, "Slot", 0) or 0)
            entries.append(
                f"B{bag_id}:S{slot_no} {_inventory_model_label(model_id)}({model_id}) x{quantity}"
            )

        if bool(status.get("available", False)):
            PySystem.Console.Log(
                MODULE_NAME,
                (
                    f"[Inventory diagnostic] {label}: "
                    f"free={status['free_slots']}/{status['capacity']}, "
                    f"Superior ID kits={status['id_kits']}, "
                    f"Superior salvage kits={status['salvage_kits']}, "
                    f"mirrored occupied items={len(entries)}."
                ),
                PySystem.Console.MessageType.Warning,
            )
        else:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[Inventory diagnostic] {label}: local inventory query unavailable; mirrored occupied items={len(entries)}.",
                PySystem.Console.MessageType.Warning,
            )

        chunk_size = 8
        for start_index in range(0, len(entries), chunk_size):
            PySystem.Console.Log(
                MODULE_NAME,
                f"[Inventory diagnostic] {label}: "
                + " | ".join(entries[start_index:start_index + chunk_size]),
                PySystem.Console.MessageType.Info,
            )


def _inventory_is_healthy_node(name: str, *, log_success: bool=True) -> BehaviorTree:
    def _check(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        statuses = _inventory_account_statuses()
        _log_inventory_statuses(statuses)

        if not statuses:
            PySystem.Console.Log(MODULE_NAME, "Inventory maintenance required - no active account inventory snapshot is available.", PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.FAILURE

        issues = [
            f"{status['label']}: {', '.join(status['issues'])}"
            for status in statuses
            if status["issues"]
        ]
        if issues:
            PySystem.Console.Log(MODULE_NAME, "Inventory maintenance required - " + "; ".join(issues), PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.FAILURE

        if log_success:
            PySystem.Console.Log(MODULE_NAME, "Inventory check passed on every active account.", PySystem.Console.MessageType.Success)
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ConditionNode(name=name, condition_fn=_check))


def _all_accounts_on_map(map_id: int) -> bool:
    accounts = _inventory_accounts()
    return bool(accounts) and all((_shared_account_map_id(account) == int(map_id) for account in accounts))


def _all_accounts_on_map_instance(map_id: int, region: int, district: int, language: int) -> bool:
    expected = (int(map_id), int(region), int(district), int(language))
    accounts = _inventory_accounts()
    return bool(accounts) and all((_shared_account_map_instance(account) == expected for account in accounts))


def _all_accounts_on_map_node(map_id: int, name: str) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.ConditionNode(name=name, condition_fn=lambda _node: _all_accounts_on_map(map_id)))


def _wait_for_all_accounts_on_inventory_instance(map_id: int, *, name: str, timeout_ms: int=INVENTORY_TRAVEL_TIMEOUT_MS) -> BehaviorTree:
    def _check(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if _all_accounts_on_map_instance(map_id, INVENTORY_TRAVEL_REGION, INVENTORY_TRAVEL_DISTRICT, INVENTORY_TRAVEL_LANGUAGE):
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name=name, condition_fn=_check, throttle_interval_ms=500, timeout_ms=timeout_ms))


def _send_widget_state(widget_name: str, *, enabled: bool, refs_key: str) -> BehaviorTree:
    return BTShared.SendAndWait(command=SharedCommandType.EnableWidget if enabled else SharedCommandType.DisableWidget, extra_data=(widget_name, '', '', ''), include_self=True, refs_blackboard_key=refs_key, timeout_ms=20000, poll_interval_ms=100, log=True)


def _set_local_auto_inventory_handler(enabled: bool) -> BehaviorTree:
    def _set(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if botting_tree is None:
            return BehaviorTree.NodeState.SUCCESS

        fn = getattr(botting_tree, "SetAutoInventoryHandlerEnabled", None)
        if fn is None:
            return BehaviorTree.NodeState.SUCCESS

        try:
            fn(enabled)
        except Exception:
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='Enable Local Auto Inventory Handler' if enabled else 'Disable Local Auto Inventory Handler', action_fn=_set, aftercast_ms=0))


def _travel_all_accounts_to_eotn(attempt_key: str) -> BehaviorTree:
    return BT.Sequence(
        name="Travel Every Account To Eye of the North",
        children=[
            BTShared.SendAndWait(command=SharedCommandType.TravelToMap, params=(float(EYE_OF_THE_NORTH), float(INVENTORY_TRAVEL_REGION), float(INVENTORY_TRAVEL_DISTRICT), float(INVENTORY_TRAVEL_LANGUAGE)), include_self=True, refs_blackboard_key=f'{attempt_key}_travel_eotn_refs', timeout_ms=INVENTORY_TRAVEL_TIMEOUT_MS, poll_interval_ms=250, log=True),
            _wait_for_all_accounts_on_inventory_instance(EYE_OF_THE_NORTH, name="Wait For Every Account In Eye of the North EU-English-1"),
        ],
    )


def _return_all_accounts_to_eotn(attempt_key: str) -> BehaviorTree:
    # UW checks run before party formation / scroll use, so no resignation from
    # a dungeon is needed. A Planner jump directly inside UW skips this step.
    return BT.Selector(
        name="Ensure Every Account Is In Eye of the North",
        children=[
            _all_accounts_on_map_node(EYE_OF_THE_NORTH, "Every Account Already In Eye of the North"),
            _travel_all_accounts_to_eotn(attempt_key),
        ],
    )


def _restore_local_auto_inventory_after_merchant(_attempt_key: str) -> BehaviorTree:
    return _set_local_auto_inventory_handler(False)


def _merchant_stock_request_spec() -> str:
    """Encode this bot's desired carried Merchant Stock targets for MerchantRules."""
    targets: list[str] = []
    if _inventory_min_id_kits > 0 and ID_KIT_MODEL_IDS:
        targets.append(f"{int(ID_KIT_MODEL_IDS[0])}:{int(_inventory_min_id_kits)}")
    if _inventory_min_salvage_kits > 0 and SALVAGE_KIT_MODEL_IDS:
        targets.append(f"{int(SALVAGE_KIT_MODEL_IDS[0])}:{int(_inventory_min_salvage_kits)}")
    return "stock:" + ",".join(targets) if targets else ""


def _run_merchant_rules(attempt_key: str) -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        recipients = _inventory_recipient_emails()
        if not recipients:
            PySystem.Console.Log(MODULE_NAME, "[Inventory] MerchantRules aborted: no active account recipients.", PySystem.Console.MessageType.Error)
            return BehaviorTree(BehaviorTree.FailerNode(name="No Active MerchantRules Recipients"))

        request_id = f"uw_inventory_{attempt_key}_{int(time.monotonic() * 1000)}"
        PySystem.Console.Log(
            MODULE_NAME,
            f"[Inventory] Dispatching MerchantRules to all {len(recipients)} active account(s).",
            PySystem.Console.MessageType.Info,
        )
        execute = BTShared.SendAndWait(
            command=SharedCommandType.MerchantRules,
            params=(3.0, 0.0, 0.0, 0.0),
            extra_data=(request_id, _merchant_stock_request_spec(), "0", "0"),
            recipients=recipients,
            include_self=True,
            refs_blackboard_key=f"{attempt_key}_merchant_rules_refs",
            timeout_ms=INVENTORY_MERCHANT_TIMEOUT_MS,
            poll_interval_ms=250,
            log=True,
        )

        return BT.Selector(
            name="Execute MerchantRules And Restore Local Auto Inventory Handler",
            children=[
                BT.Sequence(name="MerchantRules Completed", children=[execute, _restore_local_auto_inventory_after_merchant(attempt_key)]),
                BT.Sequence(name="Restore Local Auto Inventory Handler After MerchantRules Failure", children=[_restore_local_auto_inventory_after_merchant(f"{attempt_key}_failure"), BehaviorTree(BehaviorTree.FailerNode(name="Propagate MerchantRules Failure"))]),
            ],
        )

    return BT.Subtree(name="Run MerchantRules On All Active Accounts", subtree_fn=_build)


def _inventory_maintenance_attempt(attempt_number: int) -> BehaviorTree:
    """Run one MerchantRules attempt while staying in Eye of the North.

    MerchantRules stays disabled outside the actual maintenance window. Any
    failure restores the local auto inventory handler and disables MerchantRules before retrying.
    """
    attempt_key = f"inventory_attempt_{attempt_number}"

    normal_attempt = BT.Sequence(
        name=f"Inventory Maintenance Attempt {attempt_number} - Run",
        children=[
            BT.LogMessage(
                message=(
                    f"Inventory maintenance attempt {attempt_number}/"
                    f"{INVENTORY_MAINTENANCE_RETRY_COUNT} in Eye of the North."
                ),
                module_name=MODULE_NAME,
            ),
            _set_local_auto_inventory_handler(False),
            _send_widget_state(
                MERCHANT_RULES_WIDGET_NAME,
                enabled=True,
                refs_key=f"{attempt_key}_enable_merchant_rules_refs",
            ),
            BT.Wait(1_000),
            _run_merchant_rules(attempt_key),
            BT.Wait(INVENTORY_SNAPSHOT_SETTLE_MS),
            _query_all_inventory_states_node(
                name=f"Refresh Real Inventories After Attempt {attempt_number}"
            ),
            _inventory_is_healthy_node(
                f"Verify Inventory After Attempt {attempt_number}",
                log_success=True,
            ),
            _send_widget_state(
                MERCHANT_RULES_WIDGET_NAME,
                enabled=False,
                refs_key=f"{attempt_key}_disable_merchant_rules_success_refs",
            ),
        ],
    )

    cleanup_failure = BT.Sequence(
        name=f"Inventory Maintenance Attempt {attempt_number} - Cleanup Failure",
        children=[
            _restore_local_auto_inventory_after_merchant(f"{attempt_key}_cleanup"),
            _send_widget_state(
                MERCHANT_RULES_WIDGET_NAME,
                enabled=False,
                refs_key=f"{attempt_key}_disable_merchant_rules_failure_refs",
            ),
            BehaviorTree(
                BehaviorTree.FailerNode(
                    name=f"Inventory Maintenance Attempt {attempt_number} Failed"
                )
            ),
        ],
    )

    return BT.Selector(
        name=f"Inventory Maintenance Attempt {attempt_number}",
        children=[normal_attempt, cleanup_failure],
    )

def _stop_for_inventory_failure_node() -> BehaviorTree:
    stopped = False

    def _stop(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal stopped
        if not stopped:
            stopped = True
            issues = _inventory_maintenance_issues()
            issue_text = "; ".join(issues) if issues else "unknown verification error"
            PySystem.Console.Log(MODULE_NAME, f'Inventory maintenance failed twice. The bot was paused safely. Remaining issue(s): {issue_text}', PySystem.Console.MessageType.Error)
            _log_unhealthy_inventory_contents()

            if botting_tree is not None:
                fn = getattr(botting_tree, "SetAutoInventoryHandlerEnabled", None)
                if callable(fn):
                    try:
                        fn(False)
                    except Exception:
                        pass


            if botting_tree is not None:
                fn = getattr(botting_tree, "Pause", None)
                if callable(fn):
                    try:
                        fn(True)
                    except Exception:
                        pass

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name='Pause Bot After Inventory Maintenance Failure', action_fn=_stop, aftercast_ms=0))


def InventoryCheckAndMaintenance() -> BehaviorTree:
    # MerchantRules is OFF during normal gameplay and inventory inspection. It is
    # enabled only inside a real maintenance attempt, then disabled again on both
    # success and failure paths.
    disabled = BT.Sequence(
        name="Inventory Maintenance Disabled",
        children=[
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name="Inventory Maintenance Disabled Check",
                    condition_fn=lambda _node: not _inventory_maintenance_enabled,
                )
            ),
            _send_widget_state(
                MERCHANT_RULES_WIDGET_NAME,
                enabled=False,
                refs_key="inventory_disabled_merchant_off_refs",
            ),
        ],
    )

    maintenance_attempts = [
        _inventory_maintenance_attempt(attempt_number)
        for attempt_number in range(1, INVENTORY_MAINTENANCE_RETRY_COUNT + 1)
    ]
    maintenance_attempts.append(_stop_for_inventory_failure_node())

    enabled_flow = BT.Sequence(
        name="Enabled Inventory Check And Maintenance",
        children=[
            _send_widget_state(
                MERCHANT_RULES_WIDGET_NAME,
                enabled=False,
                refs_key="inventory_check_merchant_off_refs",
            ),
            _query_all_inventory_states_node(
                name="Query Real Inventory State On Every Active Account"
            ),
            BT.Selector(
                name="Check Inventory Thresholds",
                children=[
                    _inventory_is_healthy_node(
                        "Inventory Thresholds Already Satisfied",
                        log_success=True,
                    ),
                    BT.Sequence(
                        name="Run Inventory Maintenance",
                        children=[
                            _inventory_maintenance_trigger_node(),
                            _send_widget_state(
                                MERCHANT_RULES_WIDGET_NAME,
                                enabled=False,
                                refs_key="inventory_before_travel_merchant_off_refs",
                            ),
                            _return_all_accounts_to_eotn("inventory_maintenance_setup"),
                            BT.Wait(INVENTORY_SNAPSHOT_SETTLE_MS),
                            BT.Selector(
                                name="Retry Inventory Maintenance In Eye of the North",
                                children=maintenance_attempts,
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )

    return BT.Selector(
        name="Inventory Check And Maintenance",
        children=[disabled, enabled_flow],
    )



def _pcon_effect_name(model_id: int) -> str:
    """Resolve the persistent effect used by SharedCommandType.PCon."""
    model_id = int(model_id)
    overrides = {
        int(ModelID.Blue_Rock_Candy.value): "Blue_Rock_Candy_Rush",
        int(ModelID.Green_Rock_Candy.value): "Green_Rock_Candy_Rush",
        int(ModelID.Red_Rock_Candy.value): "Red_Rock_Candy_Rush",
        int(ModelID.Birthday_Cupcake.value): "Birthday_Cupcake_skill",
        int(ModelID.Bowl_Of_Skalefin_Soup.value): "Skale_Vigor",
        int(ModelID.Candy_Apple.value): "Candy_Apple_skill",
        int(ModelID.Candy_Corn.value): "Candy_Corn_skill",
        int(ModelID.Drake_Kabob.value): "Drake_Skin",
        int(ModelID.Golden_Egg.value): "Golden_Egg_skill",
        int(ModelID.Pahnai_Salad.value): "Pahnai_Salad_item_effect",
        int(ModelID.Slice_Of_Pumpkin_Pie.value): "Pie_Induced_Ecstasy",
        int(ModelID.War_Supplies.value): "Well_Supplied",
    }
    if model_id in overrides:
        return overrides[model_id]
    return str(CONSUMABLE_MODELID_TO_EFFECT_NAME.get(model_id, "") or "")


def _pcon_account_map_tuple(account: object) -> tuple[int, int, int, int]:
    map_obj = getattr(getattr(account, "AgentData", None), "Map", None)
    return (
        int(getattr(account, "MapID", 0) or getattr(map_obj, "MapID", 0) or 0),
        int(getattr(account, "MapRegion", 0) or getattr(map_obj, "Region", 0) or 0),
        int(getattr(account, "MapDistrict", 0) or getattr(map_obj, "District", 0) or 0),
        int(getattr(account, "MapLanguage", 0) or getattr(map_obj, "Language", 0) or 0),
    )


def _pcon_account_party_id(account: object) -> int:
    return int(getattr(getattr(account, "AgentPartyData", None), "PartyID", 0) or 0)


def _direct_pcon_party_emails() -> list[str]:
    local_email = str(Player.GetAccountEmail() or "").strip()
    if not local_email:
        return []

    try:
        local_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(local_email)
    except Exception:
        local_account = None

    try:
        accounts = list(GLOBAL_CACHE.ShMem.GetAllAccountData(sort_results=False) or [])
    except TypeError:
        accounts = list(GLOBAL_CACHE.ShMem.GetAllAccountData() or [])
    except Exception:
        accounts = []

    local_party_id = _pcon_account_party_id(local_account) if local_account is not None else 0
    local_map = _pcon_account_map_tuple(local_account) if local_account is not None else None

    result: list[str] = []
    seen: set[str] = set()
    for account in accounts:
        email = str(getattr(account, "AccountEmail", "") or "").strip()
        if not email or email in seen:
            continue
        if bool(getattr(account, "IsHero", False)) or bool(getattr(account, "IsNPC", False)):
            continue

        account_party_id = _pcon_account_party_id(account)
        same_party = local_party_id > 0 and account_party_id == local_party_id
        same_map_fallback = (
            local_party_id <= 0
            and local_map is not None
            and _pcon_account_map_tuple(account) == local_map
        )
        if not same_party and not same_map_fallback:
            continue

        seen.add(email)
        result.append(email)

    if local_email not in seen:
        result.append(local_email)
    return result


def _reset_direct_pcon_runtime() -> None:
    global _pcon_direct_index, _pcon_direct_last_dispatch_ms
    global _pcon_direct_runtime_logged, _pcon_direct_last_recipient_signature
    global _pcon_direct_morale_remote_index
    _pcon_direct_index = 0
    _pcon_direct_last_dispatch_ms = 0
    _pcon_direct_runtime_logged = False
    _pcon_direct_last_recipient_signature = ()
    _pcon_direct_morale_remote_index = 0


def _bot_is_started() -> bool:
    if botting_tree is None:
        return False
    try:
        fn = getattr(botting_tree, "IsStarted", None)
        if callable(fn):
            return bool(fn())
    except Exception:
        pass
    return bool(getattr(botting_tree, "started", False))


def _shared_party_min_morale_for_direct_pcons() -> int | None:
    """Return the lowest valid shared party morale, or None while unavailable."""
    try:
        entries = GLOBAL_CACHE.ShMem.GetSharedPartyMorale() or []
    except Exception:
        return None

    values: list[int] = []
    for entry in entries:
        try:
            morale = int(entry[1] or 0)
        except (TypeError, ValueError, IndexError):
            continue
        if morale > 0:
            values.append(morale)
    return min(values) if values else None


def _dispatch_party_morale_pcon(model_id: int, recipients: list[str], sender_email: str) -> None:
    """Use one party-wide morale PCon when the shared morale is below its target.

    Only one account is allowed to attempt the party-wide item per service pass;
    this prevents Four-Leaf Clover / Honeycomb from being consumed by several
    multibox clients at the same time before SharedMemory reflects the new morale.
    """
    global _pcon_direct_morale_remote_index

    target_morale = _PCON_PARTY_MORALE_TARGET_BY_MODEL.get(int(model_id))
    if target_morale is None:
        return

    party_min_morale = _shared_party_min_morale_for_direct_pcons()
    if party_min_morale is None or party_min_morale >= int(target_morale):
        return

    local_agent_id = int(Player.GetAgentID() or 0)
    local_is_dead = bool(local_agent_id and Agent.IsDead(local_agent_id))
    if (
        not local_is_dead
        and GLOBAL_CACHE.Inventory.GetModelCount(int(model_id)) > 0
    ):
        item_id = int(GLOBAL_CACHE.Item.GetItemIdFromModelID(int(model_id)) or 0)
        if item_id > 0:
            GLOBAL_CACHE.Inventory.UseItem(item_id)
            if PCON_USAGE_LOG:
                PySystem.Console.Log(
                    MODULE_NAME,
                    (
                        f"[PCons] Party morale use: model={int(model_id)}, "
                        f"morale={party_min_morale} -> target={int(target_morale)}."
                    ),
                    PySystem.Console.MessageType.Info,
                )
            return

    remote_recipients = [
        email for email in recipients
        if email and email != sender_email
    ]
    if not remote_recipients:
        return

    # If the leader cannot consume it (dead/missing item), rotate the single
    # remote attempt so another account gets a chance on the next service pass.
    receiver_email = remote_recipients[
        _pcon_direct_morale_remote_index % len(remote_recipients)
    ]
    _pcon_direct_morale_remote_index = (
        _pcon_direct_morale_remote_index + 1
    ) % max(1, len(remote_recipients))

    try:
        GLOBAL_CACHE.ShMem.SendMessage(
            sender_email,
            receiver_email,
            SharedCommandType.PCon,
            (int(model_id), 0, 0, 0),
        )
    except Exception:
        return


def _tick_direct_pcon_upkeep() -> None:
    """Maintain persistent PCons plus party-wide morale consumables directly."""
    global _pcon_direct_index, _pcon_direct_last_dispatch_ms
    global _pcon_direct_runtime_logged, _pcon_direct_last_recipient_signature

    if _dhuum_chest_detected or not _bot_is_started() or not (_activate_pcons or _activate_morale):
        if _pcon_direct_runtime_logged or _pcon_direct_last_dispatch_ms:
            _reset_direct_pcon_runtime()
        return

    try:
        if not Map.IsMapReady() or not Map.IsExplorable():
            return
        if int(Map.GetMapID() or 0) != UW_MAP_ID:
            return
    except Exception:
        return

    enabled_models = ((PCON_MODELS if _activate_pcons else ()) +
                      (MORALE_MODELS if _activate_morale else ()))
    if not enabled_models:
        return

    now_ms = int(time.monotonic() * 1000.0)
    if now_ms - int(_pcon_direct_last_dispatch_ms) < _PCON_DIRECT_DISPATCH_INTERVAL_MS:
        return
    _pcon_direct_last_dispatch_ms = now_ms

    recipients = _direct_pcon_party_emails()
    if not recipients:
        return

    recipient_signature = tuple(sorted(recipients))
    if not _pcon_direct_runtime_logged or recipient_signature != _pcon_direct_last_recipient_signature:
        _pcon_direct_runtime_logged = True
        _pcon_direct_last_recipient_signature = recipient_signature
        PySystem.Console.Log(
            MODULE_NAME,
            f"[Consumables] Direct multibox upkeep: pcons={len(PCON_MODELS) if _activate_pcons else 0}, "
            f"morale_cons={len(MORALE_MODELS) if _activate_morale else 0}, accounts={len(recipients)}.",
            PySystem.Console.MessageType.Info,
        )

    model_id = int(enabled_models[_pcon_direct_index % len(enabled_models)])
    _pcon_direct_index = (_pcon_direct_index + 1) % len(enabled_models)

    sender_email = str(Player.GetAccountEmail() or "").strip()
    if not sender_email:
        return

    # Four-Leaf Clover and Honeycomb are morale consumables, not persistent
    # effects.  They are driven by the same party-morale thresholds used by
    # Messaging.UsePcon: Clover <100, Honeycomb <110.
    if model_id in _PCON_PARTY_MORALE_TARGET_BY_MODEL:
        _dispatch_party_morale_pcon(model_id, recipients, sender_email)
        return

    effect_name = _pcon_effect_name(model_id)
    effect_id = int(GLOBAL_CACHE.Skill.GetID(effect_name) or 0) if effect_name else 0
    if effect_id <= 0:
        return

    local_agent_id = int(Player.GetAgentID() or 0)
    local_is_dead = bool(local_agent_id and Agent.IsDead(local_agent_id))
    local_has_effect = bool(
        local_agent_id and GLOBAL_CACHE.Effects.HasEffect(local_agent_id, effect_id)
    )
    if (
        not local_is_dead
        and not local_has_effect
        and GLOBAL_CACHE.Inventory.GetModelCount(model_id) > 0
    ):
        item_id = int(GLOBAL_CACHE.Item.GetItemIdFromModelID(model_id) or 0)
        if item_id > 0:
            GLOBAL_CACHE.Inventory.UseItem(item_id)
            if PCON_USAGE_LOG:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[PCons] Local use: model={model_id}, effect={effect_id} ({effect_name}).",
                    PySystem.Console.MessageType.Info,
                )

    # Persistent effects are personal: every remote client receives the same
    # request and Messaging.UsePcon checks its own effect/inventory before use.
    params = (model_id, effect_id, 0, 0)
    for receiver_email in recipients:
        if not receiver_email or receiver_email == sender_email:
            continue
        try:
            GLOBAL_CACHE.ShMem.SendMessage(
                sender_email,
                receiver_email,
                SharedCommandType.PCon,
                params,
            )
        except Exception:
            continue


def _conset_time_limit_reached() -> bool:
    if not _limit_conset_2h:
        return False
    try:
        return (Map.IsMapReady() and Map.GetMapID() == UW_MAP_ID
                and int(Map.GetInstanceUptime()) >= _CONSET_LIMIT_MS)
    except Exception:
        return False


def _enabled_upkeeps() -> tuple[int,...]:
    if _conset_time_limit_reached():
        return ()
    return tuple(int(mid) for mid in CONSET_UPKEEPS) if (_activate_conset and not _dhuum_chest_detected) else ()


def _sync_upkeeps(*, force: bool=False) -> None:
    global _configured_upkeeps
    if botting_tree is None:
        return
    target=_enabled_upkeeps()
    if not force and (target, _prefer_heroes_trifecta)==_configured_upkeeps:
        return
    _configure(botting_tree)
    _configured_upkeeps=(target, _prefer_heroes_trifecta)
    if not target and _activate_conset and _conset_time_limit_reached():
        _uw_log("[Conset] Two-hour instance limit reached; conset upkeep disabled.")


# Pre-entry equipment window. The Planner holds on this node for 60 seconds.
# UI is drawn independently of the BT node so capture buttons remain usable.
_UW_ARMOR_PREP_SECONDS = 60.0
_uw_armor_prep_started_at: float | None = None
_uw_armor_prep_skip_requested = False


def _uw_armor_prep_node() -> BehaviorTree:
    def _wait(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        global _uw_armor_prep_started_at, _uw_armor_prep_skip_requested
        if Map.GetMapID() == UW_MAP_ID:
            _uw_armor_prep_started_at = None
            _uw_armor_prep_skip_requested = False
            return BehaviorTree.NodeState.SUCCESS
        if _dhuum_sacrifice_emails and _uw_armor_prep_started_at is None:
            entries = [_dhuum_armor_entry(email) for email in _dhuum_sacrifice_emails]
            if all(not entry.get('capture_request') and
                   all(_dhuum_armor_profile_summary(entry, profile) == '5/5'
                       for profile in ('normal', 'sacrifice')) for entry in entries):
                _uw_armor_prep_skip_requested = False
                _uw_log('[UW] All selected sacrifice armor profiles already saved; skipping 60s preparation.')
                return BehaviorTree.NodeState.SUCCESS
        now = time.monotonic()
        if _uw_armor_prep_started_at is None:
            _uw_armor_prep_started_at = now
            _uw_armor_prep_skip_requested = False
            _uw_log('[UW] Armor preparation started: 60 seconds before using the passage scroll.')
        if _uw_armor_prep_skip_requested or now - _uw_armor_prep_started_at >= _UW_ARMOR_PREP_SECONDS:
            _uw_armor_prep_started_at = None
            _uw_armor_prep_skip_requested = False
            _uw_log('[UW] Armor preparation complete. Using the Underworld passage scroll.')
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name='Prepare sacrifice armor before UW scroll (60s)', action_fn=_wait))


def _draw_uw_armor_prep_popup() -> None:
    global _uw_armor_prep_skip_requested
    if _uw_armor_prep_started_at is None or Map.GetMapID() == UW_MAP_ID:
        return
    remaining = max(0, int(_UW_ARMOR_PREP_SECONDS - (time.monotonic() - _uw_armor_prep_started_at) + 0.999))
    # A dedicated foreground window is more reliable than an ImGui popup opened
    # from a tree tick (OpenPopup needs the same UI ID scope as BeginPopup).
    if PyImGui.begin('UW - Armor Preparation (60 seconds)'):
        PyImGui.text(f'Entering the Underworld in: {remaining} seconds')
        PyImGui.text_wrapped('Before using the scroll, equip each follower with their armor, '
                              'then save both NORMAL and SACRIFICE sets. The capture reads '
                              'the currently equipped armor on that follower account.')
        PyImGui.separator()
        local = str(Player.GetAccountEmail() or '').strip().lower()
        displayed = 0
        for account, _opts in _horsemen_accounts():
            email = str(account.AccountEmail or '').strip().lower()
            if not email or email == local or email not in _dhuum_sacrifice_emails:
                continue
            displayed += 1
            label = str(getattr(account.AgentData, 'CharacterName', '') or email)
            entry = _dhuum_armor_entry(email)
            PyImGui.text(f'{label} : NORMAL {_dhuum_armor_profile_summary(entry, "normal")} | '
                          f'SACRIFICE {_dhuum_armor_profile_summary(entry, "sacrifice")}')
            if PyImGui.button(f'Save NORMAL armor##uwprep_n_{email}'):
                _dhuum_request_armor_capture(account, 'normal')
            if PyImGui.button(f'Save SACRIFICE armor##uwprep_s_{email}'):
                _dhuum_request_armor_capture(account, 'sacrifice')
            pending = entry.get('capture_request')
            if isinstance(pending, dict) and pending:
                PyImGui.text('Capture in progress, waiting for follower...')
            response = entry.get('capture_response')
            if isinstance(response, dict) and str(response.get('id', '')) == _dhuum_armor_last_request.get(email, ''):
                PyImGui.text_wrapped('Result: ' + str(response.get('message', '')))
            PyImGui.separator()
        if not displayed:
            PyImGui.text_wrapped('No sacrifice followers detected. Select them in the Dhuum tab.')
        PyImGui.text_wrapped('The scroll will be used automatically after 60 seconds, '
                              'even if a capture is incomplete. You can also continue early.')
        if PyImGui.button('Continue now - Use scroll'):
            _uw_armor_prep_skip_requested = True
    PyImGui.end()


def _scroll_use_node() -> BehaviorTree:
    """Use UW scroll in the outpost, unlike explorable-only UseConsumable."""
    def _use(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if Map.GetMapID()==UW_MAP_ID:
            return BehaviorTree.NodeState.SUCCESS
        iid=GLOBAL_CACHE.Inventory.GetFirstModelID(UW_SCROLL_MODEL_ID)
        if not iid:
            PySystem.Console.Log(MODULE_NAME, "No Passage Scroll to the Underworld (3746) in inventory.",PySystem.Console.MessageType.Error)
            return BehaviorTree.NodeState.FAILURE
        GLOBAL_CACHE.Inventory.UseItem(iid)
        return BehaviorTree.NodeState.SUCCESS
    return BehaviorTree(BehaviorTree.ActionNode(name="Use Underworld Passage Scroll",action_fn=_use,aftercast_ms=500))


def _when_not_inside(factory: Callable[[],BehaviorTree], name: str) -> BehaviorTree:
    """Skip outpost-only preparation if debugging from map 72."""
    return BT.Selector(name=name,children=[
        BT.IsCurrentMap(map_id=UW_MAP_ID, log=False),factory(),
    ])










def _entry_steps() -> list[tuple[str,Callable[[],BehaviorTree]]]:
    """Planner-friendly individual preparation substeps, matching Shards."""
    return [
        ("Prepare UW - 00 - Inventory maintenance (all accounts)",
         lambda: _when_not_inside(InventoryCheckAndMaintenance,
             "UW Inventory / already inside")),
        ("Prepare UW - 01 - Travel to entry point", lambda: _when_not_inside(
            lambda: BT.Travel(target_map_id=ENTRYPOINTS[_entrypoint_index][1], random_travel=True, log=True),
            "UW Travel / already inside")),
        ("Prepare UW - 02 - Verify outpost", lambda: _when_not_inside(
            lambda: BT.IsCurrentMap(map_id=ENTRYPOINTS[_entrypoint_index][1], log=True),
            "UW Outpost / already inside")),
        ("Prepare UW - 03 - Create Party", lambda: _when_not_inside(
            lambda: _party_config.create_party_node(multibox_invite=True, timeout_ms=30_000, log=True),
            "UW Party / already inside")),
        ("Prepare UW - 03A - Enable Dhuum Helper on all party accounts", lambda: _when_not_inside(
            _dhuum_enable_helper, "UW Dhuum Helper / already inside")),
        ("Prepare UW - 04 - Apply difficulty", lambda: _when_not_inside(
            lambda: BT.SetHardMode(hard_mode=_use_hard_mode, log=True),
            "UW Difficulty / already inside")),
       ("Prepare UW - 05 - Restock supplies", lambda: _when_not_inside(_restock_node,"UW Restock / already inside")),
       ("Prepare UW - 05A - Restock passage scrolls (leader)", lambda: _when_not_inside(_uw_scroll_restock_node,"UW Scroll Restock / already inside")),
       ("Prepare UW - 05B - Query inventories after restock", lambda: _when_not_inside(
           lambda: BT.Selector(name="Inventory pre-scroll query enabled", children=[
               BehaviorTree(BehaviorTree.ConditionNode(
                   name="Inventory maintenance disabled", condition_fn=lambda _node: not _inventory_maintenance_enabled)),
               _query_all_inventory_states_node("Check real inventories immediately before UW scroll"),
           ]), "UW Inventory pre-scroll query / already inside")),
       ("Prepare UW - 05C - Verify inventories before scroll", lambda: _when_not_inside(
           lambda: BT.Selector(name="Inventory pre-scroll guard", children=[
               BehaviorTree(BehaviorTree.ConditionNode(
                   name="Inventory maintenance disabled", condition_fn=lambda _node: not _inventory_maintenance_enabled)),
               _inventory_is_healthy_node("All UW party inventories ready for passage scroll"),
           ]), "UW Inventory guard / already inside")),
       ("Prepare UW - 05D - Configure Dhuum armor (60s)", lambda: _when_not_inside(_uw_armor_prep_node, "UW Armor Prep / already inside")),
       ("Enter UW - 06 - Use UW Scroll", lambda: _when_not_inside(_scroll_use_node,"UW Scroll / already inside")),
       ("Enter UW - 07 - Wait for map 72", lambda: BT.Selector(
           name="Wait For Underworld Entry", children=[
               BT.IsCurrentMap(map_id=UW_MAP_ID, log=False),
               BT.WaitForMapLoad(map_id=UW_MAP_ID, timeout_ms=60_000),
           ])),
       ("Enter UW - 08 - Wait until explorable", lambda: BT.WaitUntilOnExplorable(timeout_ms=30_000)),
       ("Enter UW - 09 - Settle", lambda: BT.Wait(2_000)),
    ]


botting_tree: BottingTree | None = None
initialized = False

# Detect a completed dungeon->outpost transition, including when the client
# returns automatically before the generic party-wipe service observes the death.
_uw_instance_seen = False
_uw_outpost_restarted = False


def _recover_after_uw_outpost(tree: BottingTree) -> bool:
    """Restart the *whole preparation* once after leaving a known UW instance.

    The native party-wipe service restarts the failed named step. That is correct
    for recoverable shrine wipes in Shards, but not for an Underworld defeat:
    resuming a waypoint after returning to an outpost cannot work.
    """
    global _uw_instance_seen, _uw_outpost_restarted, run_start_ms

    if not Map.IsMapReady():
        return False

    if Map.GetMapID() == UW_MAP_ID and Map.IsExplorable():
        _uw_instance_seen = True
        _uw_outpost_restarted = False
        return False

    if not _uw_instance_seen or _uw_outpost_restarted or not Map.IsOutpost():
        return False

    # Latch before restarting so subsequent ticks in the outpost do not reset
    # the newly-running CreateParty/Restock/Scroll preparation.
    _uw_outpost_restarted = True
    _uw_instance_seen = False
    _stats().finish("return_to_outpost")
    restarted = tree.RestartFromNamedPlannerStep("Initialize Bot", auto_start=True)
    if restarted:
        section_times.clear()
        run_start_ms = 0
        PySystem.Console.Log(
            MODULE_NAME,
            "[UW Recovery] Returned from UW (wipe/exit). "
            "Restarting from Initialize Bot and outpost preparation.",
            PySystem.Console.MessageType.Warning,
        )
    else:
        # Allow retry on the next frame if the Planner was not built yet.
        _uw_instance_seen = True
        _uw_outpost_restarted = False
        PySystem.Console.Log(
            MODULE_NAME,
            "[UW Recovery] Could not restart named step 'Initialize Bot'.",
            PySystem.Console.MessageType.Error,
        )
    return bool(restarted)

run_start_ms = 0
section_times: dict[str, int] = {}

# Section order follows the original UW.py (including sections not migrated yet).
UW_TRACKED_SECTIONS = (
    "Clear the Chamber", "Pass the Mountains", "Restore Mountains",
    "Demon Assassin", "Restore Planes", "The Four Horsemen",
    "Restore Pools", "Terrorweb Queen", "Restore Pit", "Imprisoned Spirits",
    "Restore Vale", "Wrathful Spirits", "Unwanted Guests",
    "Restore Wastes", "Servants of Grenth", "Dhuum",
)
UW_LAST_MIGRATED_SECTION = "Dhuum"
UW_STATS_MAX_HISTORY = 100

# Underworld Chest rare weapons, resolved from this repository's Model_enums.
UW_RARE_WEAPONS = (
    ("Eternal Blade", int(ModelID.Eternal_Blade.value)),
    ("Dhuum's Soul Reaper", int(ModelID.Dhumms_Soul_Reaper.value)),
)
UW_RARE_QUERY_TIMEOUT_MS = 10_000
# Baseline is kept in memory: missing/restarted snapshots never count as zero drops.
_uw_rare_baseline: dict[str, dict[int, int]] = {}
_uw_rare_baseline_run_id = ""
_uw_rare_session_counts: dict[int, int] = {}
_uw_rare_session_chests = 0


class UWRunTracker:
    """Non-blocking UW progress tracker; only writes JSON on milestones/end.

    Times are monotonic elapsed real time, independent of Map.GetInstanceUptime.
    A jump during Planner debugging marks the run ineligible for best/averages.
    Outpost returns are labeled as transitions, not automatically as defeats.
    """

    def __init__(self) -> None:
        self.active = False
        self.started = 0.0
        self.run_id = ""
        self.hard_mode = False
        self.completed: dict[str, float] = {}
        self.last_split_at = 0.0
        self.step_name = ""
        self.last_step_index: int | None = None
        self.debug_run = False
        self._last_map_in_uw = False
        self._finished_this_instance = False
        self._history: list[dict] = []
        self.rare_drops: dict[str, dict[str, int]] = {}
        self.rare_chests: int = 0
        self.rare_processed_runs: list[str] = []
        self._path = self._get_path()
        self._read_history()

    @staticmethod
    def _get_path() -> str:
        try:
            project_root = PySystem.Console.get_projects_path()
        except Exception:
            project_root = os.getcwd()
        return os.path.join(str(project_root), "Widgets", "Config", "Underworld_BT_statistics.json")

    def _read_history(self) -> None:
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                if isinstance(data.get("runs"), list):
                    self._history = [x for x in data["runs"] if isinstance(x, dict)][-UW_STATS_MAX_HISTORY:]
                drops = data.get("rare_drops", {})
                if isinstance(drops, dict):
                    self.rare_drops = {
                        str(account): {str(mid): max(0, int(count)) for mid, count in items.items()}
                        for account, items in drops.items() if isinstance(items, dict)
                    }
                self.rare_chests = max(0, int(data.get("rare_chests", 0) or 0))
                self.rare_processed_runs = [str(x) for x in data.get("rare_processed_runs", []) if x][-200:]
        except (OSError, ValueError, TypeError):
            self._history = []

    def _save_history(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            temp = self._path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump({
                    "version": 2,
                    "runs": self._history[-UW_STATS_MAX_HISTORY:],
                    "rare_drops": self.rare_drops,
                    "rare_chests": self.rare_chests,
                    "rare_processed_runs": self.rare_processed_runs[-200:],
                }, handle, ensure_ascii=False, indent=2)
            os.replace(temp, self._path)
        except OSError as exc:
            PySystem.Console.Log(MODULE_NAME, f"[Statistics] Save failed: {exc}",
                                 PySystem.Console.MessageType.Warning)

    def start_if_necessary(self) -> None:
        if self.active or not Map.IsMapReady():
            return
        if Map.GetMapID() != UW_MAP_ID or not Map.IsExplorable():
            self._finished_this_instance = False
            return
        # Do not create a second phantom run while the Planner is sitting at
        # its development STOP/checkpoint in the very same UW instance.
        if self._finished_this_instance:
            return
        self.active = True
        self.started = time.monotonic()
        self.run_id = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.hard_mode = bool(_use_hard_mode)
        self.completed = {}
        self.last_split_at = self.started
        self.step_name = ""
        self.last_step_index = None
        self.debug_run = False
        self._last_map_in_uw = True

    def elapsed(self) -> float:
        return max(0.0, time.monotonic() - self.started) if self.active else 0.0

    def watch_planner(self, tree: BottingTree) -> None:
        if not self.active:
            return
        try:
            step = str(tree.GetBlackboardValue("current_step_name", "") or "")
        except Exception:
            return
        if not step or step == self.step_name:
            return
        self.step_name = step
        # Recognize explicit backwards jumps. Forward gaps can be normal when
        # instant BT steps complete between display frames, so do not infer skips.
        try:
            step_names = tree.GetNamedPlannerStepNames()
            index = list(step_names).index(step)
            if self.last_step_index is not None and index < self.last_step_index:
                self.debug_run = True
            if self.last_step_index is None and index > 10 and not self.completed:
                self.debug_run = True
            self.last_step_index = index
        except (AttributeError, ValueError, TypeError):
            pass

    def record_section(self, section: str) -> None:
        self.start_if_necessary()
        if not self.active or section not in UW_TRACKED_SECTIONS or section in self.completed:
            return
        now = time.monotonic()
        self.completed[section] = round(now - self.started, 3)
        self.last_split_at = now
        PySystem.Console.Log(
            MODULE_NAME,
            f"[Statistics] {section}: cumulative {self.format_time(self.completed[section])}",
            PySystem.Console.MessageType.Info,
        )
        if section == UW_LAST_MIGRATED_SECTION:
            self.finish("success" if not self.debug_run and len(self.completed) >= 16 else "checkpoint")

    def split_seconds(self, section: str) -> float | None:
        if section not in self.completed:
            return None
        index = UW_TRACKED_SECTIONS.index(section)
        for previous in reversed(UW_TRACKED_SECTIONS[:index]):
            if previous in self.completed:
                return max(0.0, self.completed[section] - self.completed[previous])
        return self.completed[section]

    def finish(self, outcome: str) -> None:
        if not self.active:
            return
        total = round(self.elapsed(), 3)
        splits = {name: round(v, 3) for name in self.completed
                  if (v := self.split_seconds(name)) is not None}
        record = {
            "run_id": self.run_id,
            "ended_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": "HM" if self.hard_mode else "NM",
            "outcome": outcome,
            "total_seconds": total,
            "sections_cumulative_seconds": dict(self.completed),
            "sections_split_seconds": splits,
            "last_planner_step": self.step_name,
            "debug_run": self.debug_run,
        }
        self._history.append(record)
        self._history = self._history[-UW_STATS_MAX_HISTORY:]
        self._save_history()
        PySystem.Console.Log(MODULE_NAME,
             f"[Statistics] Saved {outcome}, {self.format_time(total)} at {self.step_name!r}.",
             PySystem.Console.MessageType.Info)
        self.active = False
        self._last_map_in_uw = False
        self._finished_this_instance = True

    def reset_saved_statistics(self) -> bool:
        """Clear persisted run history; preserve an active run and its current splits.

        The JSON file is rewritten with an empty list, so old records cannot
        reappear when this script or the Statistics tab reloads.
        """
        previous = list(self._history)
        old_rare = (self.rare_drops, self.rare_chests, self.rare_processed_runs)
        self._history = []
        self.rare_drops, self.rare_chests, self.rare_processed_runs = {}, 0, []
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            temp = self._path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump({"version": 2, "runs": [], "rare_drops": {},
                           "rare_chests": 0, "rare_processed_runs": []},
                          handle, ensure_ascii=False, indent=2)
            os.replace(temp, self._path)
        except OSError as exc:
            self._history = previous
            self.rare_drops, self.rare_chests, self.rare_processed_runs = old_rare
            PySystem.Console.Log(MODULE_NAME,
                                 f"[Statistics] Reset failed: {exc}",
                                 PySystem.Console.MessageType.Warning)
            return False
        PySystem.Console.Log(MODULE_NAME,
                             "[Statistics] Saved history and records reset.",
                             PySystem.Console.MessageType.Info)
        return True

    def successful_runs(self) -> list[dict]:
        mode = "HM" if _use_hard_mode else "NM"
        return [record for record in self._history
                if record.get("outcome") == "success"
                and not record.get("debug_run") and record.get("mode") == mode][-5:]

    def section_average(self, section: str) -> float | None:
        values = [float(r["sections_split_seconds"][section]) for r in self.successful_runs()
                  if section in r.get("sections_split_seconds", {})]
        return sum(values) / len(values) if values else None

    @staticmethod
    def format_time(seconds: float | None) -> str:
        if seconds is None:
            return "--:--"
        n = max(0, int(seconds))
        return f"{n // 3600:02d}:{(n // 60) % 60:02d}:{n % 60:02d}"


_uw_stats_reset_confirm = False
_uw_tracker: UWRunTracker | None = None


def _stats() -> UWRunTracker:
    global _uw_tracker
    if _uw_tracker is None:
        _uw_tracker = UWRunTracker()
    return _uw_tracker


def _uw_rare_shared_count(account: object, model_id: int) -> int | None:
    """Shards-style inventory mirror; None when the mirror is unavailable."""
    bags = getattr(account, "InventoryBags", None)
    if bags is None:
        return None
    try:
        entries = list(bags.iter_bags())
        if not entries:
            return None
        found_slots = False
        total = 0
        for bag in entries:
            if int(getattr(bag, "BagID", 0) or 0) not in INVENTORY_BAG_IDS:
                continue
            slots = getattr(bag, "Slots", None)
            if slots is None:
                continue
            found_slots = True
            for slot in slots:
                if int(getattr(slot, "ModelID", 0) or 0) == model_id:
                    total += max(0, int(getattr(slot, "Quantity", 0) or 0))
        return total if found_slots else None
    except Exception:
        return None


def _uw_rare_inventory_node(*, after_chest: bool) -> BehaviorTree:
    """Non-blocking BT snapshot, local + isolated multibox members only.

    On timeout, do not credit a zero drop; never interrupt the chest sequence.
    """
    state: dict[str, object] = {"started": False, "pending": {}, "values": {}, "run_id": "", "at": 0.0}

    def _reset() -> None:
        state.update(started=False, pending={}, values={}, run_id="", at=0.0)

    def _start() -> None:
        tracker = _stats()
        tracker.start_if_necessary()
        run_id = tracker.run_id
        values: dict[str, dict[int, int]] = {}
        pending: dict[tuple[str, int], str] = {}
        sender = str(Player.GetAccountEmail() or "").strip()
        if not sender or not run_id:
            _reset()
            return
        values[sender] = {}
        for _label, mid in UW_RARE_WEAPONS:
            values[sender][mid] = max(0, int(GLOBAL_CACHE.Inventory.GetModelCount(mid)))
        seen = {sender}
        for account in _inventory_accounts():
            email = str(getattr(account, "AccountEmail", "") or "").strip()
            if not email or email in seen:
                continue
            seen.add(email)
            values[email] = {}
            for _label, mid in UW_RARE_WEAPONS:
                mirrored = _uw_rare_shared_count(account, mid)
                if mirrored is not None:
                    values[email][mid] = mirrored
                else:
                    reset_inventory_count(email, mid, mid)
                    GLOBAL_CACHE.ShMem.SendMessage(
                        sender, email, SharedCommandType.InventoryQuery,
                        (float(mid), float(mid), 0.0, 0.0), ('report_inventory_count',),
                    )
                    pending[(email, mid)] = email
        state.update(started=True, pending=pending, values=values,
                     run_id=run_id, at=time.monotonic())

    def _finish() -> None:
        global _uw_rare_baseline, _uw_rare_baseline_run_id, _uw_rare_session_chests
        tracker = _stats()
        run_id = str(state["run_id"])
        values = dict(state["values"])
        if not after_chest:
            _uw_rare_baseline = {email: dict(counts) for email, counts in values.items()}
            _uw_rare_baseline_run_id = run_id
            _uw_log(f"[Rare Drops] Pre-chest snapshot: {len(values)} account(s).")
            return
        if run_id != _uw_rare_baseline_run_id or not _uw_rare_baseline:
            _uw_log("[Rare Drops] No matching pre-chest snapshot: skip drop count.")
            return
        if run_id in tracker.rare_processed_runs:
            return
        tracked = 0
        for email, after in values.items():
            before = _uw_rare_baseline.get(email, {})
            if not all(mid in before and mid in after for _label, mid in UW_RARE_WEAPONS):
                continue
            tracked += 1
            totals = tracker.rare_drops.setdefault(email, {})
            for label, mid in UW_RARE_WEAPONS:
                delta = max(0, int(after[mid]) - int(before[mid]))
                totals[str(mid)] = int(totals.get(str(mid), 0)) + delta
                _uw_rare_session_counts[mid] = _uw_rare_session_counts.get(mid, 0) + delta
                if delta:
                    _uw_log(f"[Rare Drops] {email}: {label} +{delta}")
        if tracked:
            tracker.rare_processed_runs.append(run_id)
            tracker.rare_processed_runs = tracker.rare_processed_runs[-200:]
            tracker.rare_chests += 1
            _uw_rare_session_chests += 1
            tracker._save_history()
            _uw_log(f"[Rare Drops] Recorded {tracked} complete account snapshot(s).")
        else:
            _uw_log("[Rare Drops] No complete before/after data: no drop recorded.")

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if bool(node.blackboard.get("USER_INTERRUPT_ACTIVE", False)):
            _reset()
            return BehaviorTree.NodeState.FAILURE
        try:
            if not bool(state["started"]):
                _start()
                if not bool(state["started"]):
                    return BehaviorTree.NodeState.SUCCESS
            pending = state["pending"]
            for (email, mid) in list(pending):
                result = int(get_inventory_count(email, mid, mid))
                if result >= 0:
                    state["values"].setdefault(email, {})[mid] = result
                    pending.pop((email, mid), None)
            if pending and (time.monotonic() - float(state["at"])) * 1000 < UW_RARE_QUERY_TIMEOUT_MS:
                return BehaviorTree.NodeState.RUNNING
            if pending:
                _uw_log(f"[Rare Drops] {len(pending)} inventory queries timed out; omitted.")
            _finish()
        except Exception as exc:
            PySystem.Console.Log(MODULE_NAME, f"[Rare Drops] Snapshot failed: {exc}",
                                 PySystem.Console.MessageType.Warning)
        _reset()
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(
        name="Record UW chest rare drops" if after_chest else "Snapshot UW rare weapons before chest",
        action_fn=_tick, aftercast_ms=0))


def _draw_statistics() -> None:
    """Render statistics as compact, readable native PyImGui tables.

    Presentation only: collection, timing, eligibility rules and JSON schema
    remain unchanged.
    """
    global _uw_stats_reset_confirm, _uw_rare_session_chests
    tracker = _stats()
    if not tracker.active and not tracker._history:
        tracker._read_history()

    mode = "HM" if _use_hard_mode else "NM"
    successful = tracker.successful_runs()
    best_total = (min(float(r["total_seconds"]) for r in successful)
                  if successful else None)
    average_total = (sum(float(r["total_seconds"]) for r in successful) / len(successful)
                     if successful else None)
    time_fmt = tracker.format_time

    PyImGui.text("UNDERWORLD  |  RUN STATISTICS")
    PyImGui.separator()
    PyImGui.text(f"Mode: {mode}   |   Status: {'RUNNING' if tracker.active else 'IDLE'}"
                  f"   |   Current: {time_fmt(tracker.elapsed()) if tracker.active else '--:--'}")
    PyImGui.text(f"Best complete: {time_fmt(best_total)}   |   "
                  f"Average (last {len(successful)}): {time_fmt(average_total)}")
    if tracker.active:
        PyImGui.text(f"Run type: {'Debug / manual restart' if tracker.debug_run else 'Normal'}")
    PyImGui.text_wrapped(f"Planner: {tracker.step_name or '(no active step)'}")

    PyImGui.separator()
    PyImGui.text("STATISTICS MANAGEMENT")
    if not _uw_stats_reset_confirm:
        if PyImGui.button("Reset saved statistics##uw_stats_reset"):
            _uw_stats_reset_confirm = True
    else:
        PyImGui.text_wrapped("Confirm reset? This permanently clears saved runs, "
                              "averages and personal bests for BOTH NM and HM. "
                              "The current run and its splits will be kept.")
        if PyImGui.button("Confirm reset##uw_stats_confirm"):
            if tracker.reset_saved_statistics():
                _uw_rare_session_counts.clear()
                _uw_rare_session_chests = 0
                _uw_stats_reset_confirm = False
        PyImGui.same_line()
        if PyImGui.button("Cancel##uw_stats_cancel"):
            _uw_stats_reset_confirm = False


    PyImGui.separator()
    PyImGui.text("QUEST PROGRESS")
    table_flags = (PyImGui.TableFlags.RowBg |
                   PyImGui.TableFlags.Borders |
                   PyImGui.TableFlags.ScrollY)
    if PyImGui.begin_table("##uw_statistics_quests", 5, table_flags, 0.0, 350.0):
        PyImGui.table_setup_column("Quest", PyImGui.TableColumnFlags.WidthStretch, 0.0)
        PyImGui.table_setup_column("Split", PyImGui.TableColumnFlags.WidthFixed, 80.0)
        PyImGui.table_setup_column("Cumulative", PyImGui.TableColumnFlags.WidthFixed, 88.0)
        PyImGui.table_setup_column("Avg split", PyImGui.TableColumnFlags.WidthFixed, 86.0)
        PyImGui.table_setup_column("Best split", PyImGui.TableColumnFlags.WidthFixed, 86.0)
        PyImGui.table_headers_row()

        for section in UW_TRACKED_SECTIONS:
            cumulative = tracker.completed.get(section)
            split = tracker.split_seconds(section)
            historical = [float(r["sections_split_seconds"][section])
                          for r in successful
                          if section in r.get("sections_split_seconds", {})]
            best_split = min(historical) if historical else None
            is_migrated = (UW_TRACKED_SECTIONS.index(section) <=
                           UW_TRACKED_SECTIONS.index(UW_LAST_MIGRATED_SECTION))

            PyImGui.table_next_row()
            PyImGui.table_next_column()
            marker = "[OK] " if cumulative is not None else ("[ ] " if is_migrated else "[-] ")
            PyImGui.text(marker + section)
            PyImGui.table_next_column()
            PyImGui.text(time_fmt(split))
            PyImGui.table_next_column()
            PyImGui.text(time_fmt(cumulative))
            PyImGui.table_next_column()
            PyImGui.text(time_fmt(tracker.section_average(section)))
            PyImGui.table_next_column()
            PyImGui.text(time_fmt(best_split))
        PyImGui.end_table()

    PyImGui.separator()
    PyImGui.text("UNDERWORLD CHEST  |  RARE WEAPON DROPS")
    PyImGui.text(f"Recorded chests: {tracker.rare_chests}   |   This session: {_uw_rare_session_chests}")
    if PyImGui.begin_table("##uw_rare_weapons", 5, table_flags, 0.0, 145.0):
        PyImGui.table_setup_column("Rare weapon", PyImGui.TableColumnFlags.WidthStretch, 0.0)
        PyImGui.table_setup_column("Session", PyImGui.TableColumnFlags.WidthFixed, 70.0)
        PyImGui.table_setup_column("All time", PyImGui.TableColumnFlags.WidthFixed, 70.0)
        PyImGui.table_setup_column("Per chest", PyImGui.TableColumnFlags.WidthFixed, 85.0)
        PyImGui.table_setup_column("ModelID", PyImGui.TableColumnFlags.WidthFixed, 70.0)
        PyImGui.table_headers_row()
        for label, model_id in UW_RARE_WEAPONS:
            total = sum(int(items.get(str(model_id), 0)) for items in tracker.rare_drops.values())
            session = int(_uw_rare_session_counts.get(model_id, 0))
            rate = (f"{total / tracker.rare_chests * 100:.1f}%"
                    if tracker.rare_chests else "--")
            PyImGui.table_next_row()
            for field in (label, str(session), str(total), rate, str(model_id)):
                PyImGui.table_next_column()
                PyImGui.text(field)
        PyImGui.end_table()

    PyImGui.text("DROPS BY ACCOUNT")
    if PyImGui.begin_table("##uw_rare_accounts", 3, table_flags, 0.0, 135.0):
        PyImGui.table_setup_column("Account", PyImGui.TableColumnFlags.WidthStretch, 0.0)
        PyImGui.table_setup_column("Eternal Blade", PyImGui.TableColumnFlags.WidthFixed, 110.0)
        PyImGui.table_setup_column("Soul Reaper", PyImGui.TableColumnFlags.WidthFixed, 105.0)
        PyImGui.table_headers_row()
        for account, totals in sorted(tracker.rare_drops.items()):
            PyImGui.table_next_row()
            for field in (account,
                          str(totals.get(str(UW_RARE_WEAPONS[0][1]), 0)),
                          str(totals.get(str(UW_RARE_WEAPONS[1][1]), 0))):
                PyImGui.table_next_column()
                PyImGui.text(field)
        PyImGui.end_table()
    PyImGui.text_wrapped("Drops are counted from per-account inventory differences "
                          "before and after the final chest, as in Shards. "
                          "Missing inventory data is not treated as a zero drop. "
                          "Per-chest figures are item counts / recorded chests, not a probability.")
    if not successful:
        PyImGui.text_wrapped("Timing averages require a complete, non-debug UW clear through Dhuum.")


def _action(name: str, func: Callable[[], None]) -> BehaviorTree:
    """A one-shot, synchronous BT action. Any error FAILS the node."""
    def _run(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        try:
            func()
            return BehaviorTree.NodeState.SUCCESS
        except Exception as ex:
            PySystem.Console.Log(MODULE_NAME, f"[{name}] {ex}", PySystem.Console.MessageType.Error)
            return BehaviorTree.NodeState.FAILURE
    return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_run, aftercast_ms=0))




# Stage-aware UW blacklist manager. Do NOT assign guessed model IDs: learn them
# from live foes, and remove only the IDs that this script itself introduced.
# Enable/disable transitions intentionally follow the original Underworld.py.
_UW_BLACKLIST_ALIASES: dict[str, tuple[str, ...]] = {
    "obsidian guardian": ("obsidian guardian", "gardien d'obsidienne", "gardien d obsidienne", "gardien obsidien"),
    "vengeful aatxe": ("vengeful aatxe", "aatxe vengeur", "aatxe revenchard", "aatxe revanchard"),
    "chained soul": ("chained soul", "ame enchainee", "ame enchainee", "esprit enchaine"),
    "banished dream rider": ("banished dream rider", "cavalier des reves banni", "cavalier du reve banni", "chevaucheur de reves banni"),
    "tortured spirit": ("tortured spirit", "esprit torture", "esprit tourmente"),
    "obsidian behemoth": ("obsidian behemoth", "behemoth d'obsidienne", "behemoth d obsidienne", "behemoth obsidien"),
}
_UW_BLACKLIST_ACTIVE: dict[str, bool] = {name: False for name in _UW_BLACKLIST_ALIASES}
_UW_BLACKLIST_ACTIVE.update({"obsidian guardian": True, "vengeful aatxe": True})
_UW_BLACKLIST_OWNED_IDS: dict[str, set[int]] = {name: set() for name in _UW_BLACKLIST_ALIASES}
_UW_BLACKLIST_SCAN_AT = 0.0
_UW_BLACKLIST_LOGGED: set[tuple[str, int]] = set()


def _uw_normalized_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in value if not unicodedata.combining(c)).split())


def _uw_blacklist_category(name: str) -> str | None:
    normalized = _uw_normalized_name(name)
    for category, aliases in _UW_BLACKLIST_ALIASES.items():
        if normalized == _uw_normalized_name(category):
            return category
        if any(normalized == _uw_normalized_name(alias) for alias in aliases):
            return category
    return None


def _uw_enemy_is_category(normalized: str, category: str) -> bool:
    if any(_uw_normalized_name(alias) in normalized for alias in _UW_BLACKLIST_ALIASES[category]):
        return True
    tokens = set(normalized.split())
    if category == "vengeful aatxe":
        return "aatxe" in tokens and any(t.startswith(("reven", "revan", "venge")) for t in tokens)
    if category == "obsidian guardian":
        return any(t.startswith(("gardien", "guardian")) for t in tokens) and any(t.startswith(("obsidi",)) for t in tokens)
    if category == "obsidian behemoth":
        return any(t.startswith(("behemot",)) for t in tokens) and any(t.startswith(("obsidi",)) for t in tokens)
    if category == "chained soul":
        return ("soul" in tokens and "chained" in tokens) or ("ame" in tokens and any(t.startswith("enchain") for t in tokens))
    if category == "banished dream rider":
        return any(t.startswith(("rider", "cavalier", "chevaucheur")) for t in tokens) and any(t.startswith(("dream", "reve")) for t in tokens) and any(t.startswith(("banish", "banni")) for t in tokens)
    if category == "tortured spirit":
        return any(t.startswith(("spirit", "esprit")) for t in tokens) and any(t.startswith(("tortur", "tourment")) for t in tokens)
    return False


def _uw_set_blacklist(category: str, enabled: bool) -> None:
    blacklist = EnemyBlacklist()
    normalized = _uw_blacklist_category(category)
    if normalized is None:
        # Preserve compatibility with unrelated legacy names, if any.
        if enabled:
            blacklist.add_name(category)
        else:
            blacklist.remove_name(category)
        return
    _UW_BLACKLIST_ACTIVE[normalized] = bool(enabled)
    for alias in _UW_BLACKLIST_ALIASES[normalized]:
        if enabled:
            if alias.casefold() not in blacklist.get_all_names():
                blacklist.add_name(alias)
        else:
            blacklist.remove_name(alias)
    if enabled:
        _uw_scan_blacklists(force=True)
    else:
        for model_id in tuple(_UW_BLACKLIST_OWNED_IDS[normalized]):
            # Do not remove a model id needed by another active blacklist family.
            if not any(other != normalized and _UW_BLACKLIST_ACTIVE[other]
                       and model_id in _UW_BLACKLIST_OWNED_IDS[other]
                       for other in _UW_BLACKLIST_ALIASES):
                blacklist.remove(model_id)
            _UW_BLACKLIST_OWNED_IDS[normalized].discard(model_id)
        _uw_log(f"[UW Blacklist] {normalized}: OFF (temporary IDs withdrawn)")


def _blacklist(name: str, enabled: bool) -> BehaviorTree:
    return _action(f"{'Blacklist' if enabled else 'Unblacklist'}: {name}",
                   lambda: _uw_set_blacklist(name, enabled))


def _uw_scan_blacklists(force: bool = False) -> None:
    global _UW_BLACKLIST_SCAN_AT
    if not Map.IsMapReady() or Map.GetMapID() != UW_MAP_ID or Map.IsOutpost():
        _UW_BLACKLIST_SCAN_AT = 0.0
        return
    now = time.monotonic()
    if not force and now - _UW_BLACKLIST_SCAN_AT < 0.5:
        return
    _UW_BLACKLIST_SCAN_AT = now
    blacklist = EnemyBlacklist()
    active = [category for category, enabled in _UW_BLACKLIST_ACTIVE.items() if enabled]
    if not active:
        return
    for agent_id in AgentArray.GetEnemyArray() or []:
        if not Agent.IsValid(agent_id):
            continue
        model_id = int(Agent.GetModelID(agent_id) or 0)
        if model_id <= 0:
            continue
        name = str(Agent.GetNameByID(agent_id) or "").strip()
        normalized = _uw_normalized_name(name)
        if not normalized:
            continue
        for category in active:
            if not _uw_enemy_is_category(normalized, category):
                continue
            if not blacklist.contains(model_id):
                blacklist.add(model_id)
                _UW_BLACKLIST_OWNED_IDS[category].add(model_id)
            if (category, model_id) not in _UW_BLACKLIST_LOGGED:
                _UW_BLACKLIST_LOGGED.add((category, model_id))
                _uw_log(f"[UW Blacklist] {category}: ModelID={model_id}, "
                        f"name={name!r}, active=True, blacklisted={blacklist.is_blacklisted(agent_id)}")


def _record(label: str) -> BehaviorTree:
    def _do() -> None:
        section_times[label] = Map.GetInstanceUptime()
        normalized = "Demon Assassin" if label == "Deamon Assassin" else label
        _stats().record_section(normalized)
        PySystem.Console.Log(MODULE_NAME, f"Section complete: {label}", PySystem.Console.MessageType.Info)
    return _action(f"Record {label}", _do)


def _quest_npc(model: int, dialog: int, quest_id: int, name: str) -> BehaviorTree:
    # Do not silently advance when a dialog failed. The original script retried
    # via active quest checks; here BT reports FAILURE if not accepted.
    return BT.Sequence(name=name, children=[
        BT.MoveAndDialogByModelID(model, dialog_id=dialog, multi_account=False, log=False),
        BT.WaitForActiveQuest(quest_id, timeout_ms=20_000),
    ])


def _wait_quest_completed(quest_id: int, timeout_ms: int = 90_000) -> BehaviorTree:
    """Native BT condition: avoid the broken BT.WaitForQuestState wrapper.

    Quest.IsQuestCompleted is used in the original Underworld.py. Timeout and
    map transitions fail explicitly rather than silently skipping a quest.
    """
    started_at: float | None = None

    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal started_at
        if Map.GetMapID() != UW_MAP_ID:
            return BehaviorTree.NodeState.FAILURE
        if Quest.IsQuestCompleted(quest_id):
            return BehaviorTree.NodeState.SUCCESS
        now = time.monotonic()
        if started_at is None:
            started_at = now
        if (now - started_at) * 1000 >= timeout_ms:
            PySystem.Console.Log(
                MODULE_NAME,
                f"Quest {quest_id} not completed after {timeout_ms}ms. Stopping this section.",
                PySystem.Console.MessageType.Warning,
            )
            started_at = None
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(
        name=f"Wait quest {quest_id} completed", action_fn=_tick, aftercast_ms=0,
    ))


def InitializeBot() -> BehaviorTree:
    def _set_run_start() -> None:
        global run_start_ms
        run_start_ms = Map.GetInstanceUptime()
        section_times.clear()
    bot = ensure_botting_tree()
    return BT.Sequence(name="Initialize UW BT", children=[
        bot.Config.Aggressive(multi_account=True, auto_loot=True, resurrection_scroll=True, account_isolation=False),
        BT.SetPlayerStatus(PlayerStatus.Offline, log=False),
        _action("Start run clock", _set_run_start),
    ])


HORSEMEN_HOLD_X = 11510.0
HORSEMEN_HOLD_Y = -18234.0
# C1..C7, assigned to visible party slots 2..8.
HORSEMEN_SPREAD = (
    (11660.0, -18069.0), (11632.0, -17842.0),
    (11450.0, -17701.0), (11223.0, -17729.0),
    (11082.0, -17911.0), (11110.0, -18138.0),
    (11292.0, -18279.0),
)
_horsemen_follower_flags: dict[str, tuple[float, float]] = {}
_horsemen_policy: str | None = None
_horsemen_options_snapshot: dict[str, tuple[bool, bool]] = {}

# Four Horsemen: supplemental direct healing, never a global HeroAI override.
_HORSEMEN_REAPER_XY = (11371.0, -17990.0)
_HORSEMEN_HEAL_THRESHOLD = 0.75
_HORSEMEN_EMERGENCY_THRESHOLD = 0.40
_HORSEMEN_PARTY_CRITICAL_HP = 0.35
_HORSEMEN_HEAL_POLL_S = 0.25
_HORSEMEN_HEAL_INTERVAL_S = 1.0
# Only direct, non-self, non-party-only heals. Resolve IDs from the actual bar.
_HORSEMEN_HEAL_NAMES = (
    "Word_of_Healing", "Patient_Spirit", "Spirit_Light", "Mend_Body_and_Soul",
    "Healing_Burst", "Orison_of_Healing", "Dwaynas_Kiss", "Heal_Other",
    "Jameis_Gaze", "Signet_of_Rejuvenation",
)
_horsemen_heal_ids: dict[int, str] = {}
_horsemen_heal_active = False
_horsemen_heal_last_poll = 0.0
_horsemen_heal_next_cast = 0.0
_horsemen_heal_last_caster = 0
_horsemen_heal_error_logged = False


def _horsemen_reaper_heal_tick(tree) -> None:
    from Py4GWCoreLib import Party, Skill, SkillBar
    global _horsemen_heal_active, _horsemen_heal_last_poll, _horsemen_heal_next_cast
    global _horsemen_heal_last_caster, _horsemen_heal_error_logged
    try:
        if not (_bot_is_started() and Map.IsMapReady() and Map.GetMapID() == UW_MAP_ID
                and _horsemen_policy == "defense" and not Quest.IsQuestCompleted(QUEST_FOUR_HORSEMEN)):
            _horsemen_heal_active = False
            _horsemen_heal_last_poll = 0.0
            _horsemen_heal_next_cast = 0.0
            _horsemen_heal_last_caster = 0
            _horsemen_heal_error_logged = False
            return
        if not _horsemen_heal_active:
            _horsemen_heal_active = True
            PySystem.Console.Log(MODULE_NAME, "[4H Heal] Reaper protection enabled.", PySystem.Console.MessageType.Info)
        now = time.monotonic()
        if now - _horsemen_heal_last_poll < _HORSEMEN_HEAL_POLL_S:
            return
        _horsemen_heal_last_poll = now
        if now < _horsemen_heal_next_cast:
            return
        # All Reapers share a model ID; restrict to the Chaos Plains position.
        allies = set(AgentArray.GetAllyArray() or [])
        allies.update(AgentArray.GetNPCMinipetArray() or [])
        reapers = []
        for aid in allies:
            if Agent.IsValid(aid) and Agent.IsAlive(aid) and Agent.GetModelID(aid) == NPC_REAPER:
                x, y = Agent.GetXY(aid)
                d2 = (x - _HORSEMEN_REAPER_XY[0])**2 + (y - _HORSEMEN_REAPER_XY[1])**2
                if d2 <= 600.0**2:
                    reapers.append((d2, aid))
        if not reapers:
            return
        target = min(reapers)[1]
        hp = float(Agent.GetHealth(target))
        if not 0.0 < hp < _HORSEMEN_HEAL_THRESHOLD:
            return
        # Never divert a healer while a visible living party member is critical.
        heroes = list(Party.GetHeroes() or [])
        player_id = int(Player.GetAgentID() or 0)
        party_ids = {player_id}
        party_ids.update(int(h.agent_id) for h in heroes)
        party_ids.update(int(Party.Players.GetAgentIDByLoginNumber(p.login_number) or 0)
                         for p in Party.GetPlayers() or [])
        party_hp = [float(Agent.GetHealth(a)) for a in party_ids
                    if a and Agent.IsValid(a) and Agent.IsAlive(a)]
        if any(0.0 < value < _HORSEMEN_PARTY_CRITICAL_HP for value in party_hp):
            return
        # Resolve only known direct heals. Unknown skills remain with native AI.
        if not _horsemen_heal_ids:
            for name in _HORSEMEN_HEAL_NAMES:
                sid = int(GLOBAL_CACHE.Skill.GetID(name) or 0)
                if sid > 0:
                    _horsemen_heal_ids[sid] = name
        tx, ty = Agent.GetXY(target)
        candidates = []
        for index, hero in enumerate(heroes, 1):
            if int(hero.owner_player_id) != int(Player.GetLoginNumber()):
                continue
            aid = int(hero.agent_id)
            if not Agent.IsValid(aid) or not Agent.IsAlive(aid) or Agent.IsCasting(aid) or Agent.IsKnockedDown(aid):
                continue
            if float(Agent.GetHealth(aid)) < 0.50:
                continue
            x, y = Agent.GetXY(aid)
            if (x-tx)**2 + (y-ty)**2 > (float(Range.Spellcast.value)-50.0)**2:
                continue
            energy = float(Agent.GetEnergy(aid)) * float(Agent.GetMaxEnergy(aid))
            raw_bar = SkillBar.GetHeroSkillbar(index)
            bar = getattr(raw_bar, "skills", raw_bar)
            for slot, data in enumerate(bar or [], 1):
                if slot > 8:
                    break
                if isinstance(data, dict):
                    sid = data.get("skill_id", data.get("id", 0))
                    recharge = data.get("recharge", None)
                else:
                    sid = getattr(data, "id", getattr(data, "skill_id", 0))
                    recharge = getattr(data, "recharge", None)
                sid = int(getattr(sid, "id", sid) or 0)
                if sid not in _horsemen_heal_ids or recharge is None or int(recharge) != 0:
                    continue
                cost = float(Skill.Data.GetEnergyCost(sid))
                reserve = 5.0 if hp < _HORSEMEN_EMERGENCY_THRESHOLD else 10.0
                if energy < cost + reserve:
                    continue
                cast_time = float(Skill.Data.GetActivation(sid))
                candidates.append((aid == _horsemen_heal_last_caster, cast_time, -energy, index, slot, aid, sid))
        if not candidates:
            return
        _, cast_time, _, index, slot, aid, sid = min(candidates)
        # Do not change the leader target, flags or HeroAI options.
        SkillBar.HeroUseSkill(target, slot, index)
        _horsemen_heal_last_caster = aid
        _horsemen_heal_next_cast = now + max(_HORSEMEN_HEAL_INTERVAL_S, cast_time + float(Skill.Data.GetAftercast(sid)))
        PySystem.Console.Log(MODULE_NAME, f"[4H Heal] Hero {index}: {_horsemen_heal_ids[sid]} -> Chaos Reaper ({hp:.0%}).", PySystem.Console.MessageType.Info)
    except Exception as exc:
        if not _horsemen_heal_error_logged:
            _horsemen_heal_error_logged = True
            PySystem.Console.Log(MODULE_NAME, f"[4H Heal] Protection check failed: {exc}", PySystem.Console.MessageType.Warning)


def _horsemen_accounts():
    """Active, non-isolated player accounts belonging to the leader's party."""
    party_id = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
    if party_id <= 0:
        return []
    result = []
    for account, options in GLOBAL_CACHE.ShMem.GetAllActiveAccountHeroAIPairs(sort_results=False):
        if (not account or options is None or not account.IsSlotActive
                or account.IsHero or getattr(account, 'IsIsolated', False)):
            continue
        if int(account.AgentPartyData.PartyID or 0) != party_id:
            continue
        result.append((account, options))
    return result


def _horsemen_apply_policy() -> None:
    """Maintain the actual old HeroAI options through multibox snapshot updates."""
    if _horsemen_policy is None or Map.GetMapID() != UW_MAP_ID:
        return
    for account, options in _horsemen_accounts():
        email = str(account.AccountEmail)
        if email not in _horsemen_options_snapshot:
            _horsemen_options_snapshot[email] = (bool(options.Following), bool(options.Looting))
        options.Looting = False
        if _horsemen_policy == 'staging':
            options.Following = False
            # Original adapter pins followers at their current positions when
            # following is disabled. Do NOT use the unused seven-point array.
            # The one-shot anchor is set in _horsemen_start_staging().
        else:
            options.Following = True
            point = _horsemen_follower_flags.get(email.lower())
            if point is not None:
                options.AllFlag.x = options.AllFlag.y = 0.0
                options.IsFlagged = True
                options.FlagPos.x, options.FlagPos.y = point
                options.FlagFacingAngle = 0.0


def _horsemen_start_staging() -> None:
    global _horsemen_policy
    _horsemen_follower_flags.clear()
    _horsemen_policy = 'staging'
    _horsemen_apply_policy()
    for account, options in _horsemen_accounts():
        try:
            x, y = float(account.AgentData.Pos.x), float(account.AgentData.Pos.y)
            options.IsFlagged = True
            options.FlagPos.x, options.FlagPos.y = x, y
            options.FlagFacingAngle = 0.0
        except (AttributeError, TypeError, ValueError):
            pass
    PySystem.Console.Log(MODULE_NAME, '[4H] Following OFF, looting OFF; followers anchored in place.',
                         PySystem.Console.MessageType.Info)


def _horsemen_start_defense() -> None:
    global _horsemen_policy
    _horsemen_policy = 'defense'
    _horsemen_apply_policy()


def _horsemen_clear_flags() -> None:
    """Release native individual flags and HeroAI account flags."""
    _horsemen_follower_flags.clear()
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for position in range(1, int(GLOBAL_CACHE.Party.GetHeroCount() or 0) + 1):
        GLOBAL_CACHE.Party.Heroes.UnflagHero(position)
    for _, options in _horsemen_accounts():
        options.IsFlagged = False
        options.FlagPos.x = options.FlagPos.y = 0.0
        options.AllFlag.x = options.AllFlag.y = 0.0
        options.Following = True


def _horsemen_set_spread() -> None:
    roster = _imprisoned_slots()
    if [entry[0] for entry in roster] != list(range(2, 9)):
        raise RuntimeError('Four Horsemen: party roster slots 2..8 are not available.')
    _horsemen_start_defense()
    _horsemen_clear_flags()
    for (slot, kind, name, target, _aux), (x, y) in zip(roster, HORSEMEN_SPREAD):
        if kind == 'Hero':
            GLOBAL_CACHE.Party.Heroes.FlagHero(int(target), x, y)
        else:
            _horsemen_follower_flags[str(target.AccountEmail).lower()] = (x, y)
        _uw_log(f'[4H] C{slot - 1}: {name} ({kind}) -> ({x}, {y})')
    _horsemen_apply_policy()


def _horsemen_restore_policy() -> None:
    global _horsemen_policy
    if _horsemen_policy is not None:
        _horsemen_clear_flags()
    for account, options in _horsemen_accounts():
        snapshot = _horsemen_options_snapshot.get(str(account.AccountEmail))
        if snapshot is not None:
            options.Following, options.Looting = snapshot
        else:
            options.Following, options.Looting = True, True
    _horsemen_options_snapshot.clear()
    _horsemen_policy = None
    PySystem.Console.Log(MODULE_NAME, '[4H] Original Following/Looting options restored.',
                         PySystem.Console.MessageType.Info)


def _horsemen_clear_stale_target() -> BehaviorTree:
    """Avoid retaining a despawned Horseman target after the encounter."""
    return _action("Clear stale Horsemen target",
                   lambda: Player.ChangeTarget(Player.GetAgentID()))


# Imprisoned Spirits: slots are the visible, 1-based party roster positions.
# Players come first (including leader in slot 1), followed by native heroes.
# Follower account flags use HeroAI ShMem; hero flags use the native party API.
IMPRISONED_QUEST_ID = 105
IMPRISONED_LEFT_POINTS = ((13849, 6602), (13876, 6752), (13985, 6840),
                          (13598, 6779), (13845,6834))
IMPRISONED_RIGHT_POINTS = ((12871, 2512), (12640, 2485), (12402, 2472),
                           (12137, 2444), (12150, 2139), (12239, 2324))
_imprisoned_team_assignments: dict[int, str] = {}
_imprisoned_runtime_active = False
_imprisoned_snapshot: dict[str, tuple[bool, bool]] = {}
_imprisoned_target_flags: dict[str, tuple[float, float]] = {}
_imprisoned_hero_flags: dict[int, tuple[float, float]] = {}
_imprisoned_timer_started: float | None = None


def _imprisoned_accounts() -> list[tuple[object, object]]:
    local_email = str(Player.GetAccountEmail() or '').strip().lower()
    party_id = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
    result = []
    for account, options in _horsemen_accounts():
        if str(account.AccountEmail or '').strip().lower() == local_email:
            continue
        if int(account.AgentPartyData.PartyID or 0) != party_id:
            continue
        if bool(getattr(account, 'IsHero', False)):
            continue
        result.append((account, options))
    return result


def _imprisoned_slots() -> list[tuple[int, str, str, object, object]]:
    """(UI slot, kind, display name, account/agent, options/hero index).

    GW places human party players first. ShMem PartyPosition is 0-based;
    hero indices for GetHeroAgentIDByPartyPosition are 1-based amongst heroes.
    """
    from Py4GWCoreLib import Party
    player_count = int(Party.GetPlayerCount() or 0)
    hero_count = int(Party.GetHeroCount() or 0)
    slots = []
    for account, options in _imprisoned_accounts():
        party_pos = int(account.AgentPartyData.PartyPosition)
        slot = party_pos + 1
        if not 2 <= slot <= player_count:
            continue
        char = str(getattr(account.AgentData, 'CharacterName', '') or account.AccountEmail)
        slots.append((slot, 'Follower', char, account, options))
    for hero_index in range(1, hero_count + 1):
        agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero_index) or 0)
        slot = player_count + hero_index
        if agent_id <= 0:
            continue
        name = str(Agent.GetNameByID(agent_id) or f'Hero {hero_index}')
        slots.append((slot, 'Hero', name, agent_id, hero_index))
    return sorted(slots, key=lambda entry: entry[0])


def _imprisoned_read_team(slot: int) -> str:
    slot = int(slot)
    cached = _imprisoned_team_assignments.get(slot)
    if cached in ('left', 'right'):
        return cached
    stored = str(_settings.get_str('ImprisonedSpiritsSlots', f'slot_{slot}', '') or '').lower()
    if stored not in ('left', 'right'):
        # An editable initial example for 4 players + 4 heroes: 2/3 right,
        # 4 left, then alternating the heroes. No hard-coded account names.
        stored = {2: 'right', 3: 'right', 4: 'left', 5: 'left',
                  6: 'right', 7: 'left', 8: 'right'}.get(slot,
                  'left' if slot % 2 else 'right')
    _imprisoned_team_assignments[slot] = stored
    return stored


def _imprisoned_set_team(slot: int, team: str) -> None:
    if team not in ('left', 'right'):
        raise ValueError(f'Invalid Imprisoned Spirits side: {team}')
    slot = int(slot)
    _imprisoned_team_assignments[slot] = team
    _settings.set('ImprisonedSpiritsSlots', f'slot_{slot}', team)


def _draw_imprisoned_config() -> None:
    PyImGui.text('Imprisoned Spirits - assign party members by slot')
    PyImGui.text_wrapped('Slot 1 (leader) moves with the BT and is not flagged. '
                          'Assign each slot 2..8 LEFT or RIGHT; this includes heroes and multibox followers.')
    roster = _imprisoned_slots()
    if not roster:
        PyImGui.text('No party roster detected. Join the group first.')
        return
    flags = PyImGui.TableFlags.RowBg | PyImGui.TableFlags.BordersInnerV | PyImGui.TableFlags.BordersOuterH
    if PyImGui.begin_table('##uw_imprisoned_slot_teams', 4, flags, 0.0, 0.0):
        PyImGui.table_setup_column('Slot', PyImGui.TableColumnFlags.WidthFixed, 42.0)
        PyImGui.table_setup_column('Character', PyImGui.TableColumnFlags.WidthStretch, 0.0)
        PyImGui.table_setup_column('Left', PyImGui.TableColumnFlags.WidthFixed, 55.0)
        PyImGui.table_setup_column('Right', PyImGui.TableColumnFlags.WidthFixed, 55.0)
        PyImGui.table_headers_row()
        for slot, kind, name, _, _ in roster:
            team = _imprisoned_read_team(slot)
            PyImGui.table_next_row()
            PyImGui.table_next_column()
            PyImGui.text(str(slot))
            PyImGui.table_next_column()
            PyImGui.text(f'{name} ({kind})')
            PyImGui.table_next_column()
            if PyImGui.button(f'{"[X]" if team == "left" else "[ ]"}##uw_left_{slot}'):
                _imprisoned_set_team(slot, 'left')
            PyImGui.table_next_column()
            if PyImGui.button(f'{"[X]" if team == "right" else "[ ]"}##uw_right_{slot}'):
                _imprisoned_set_team(slot, 'right')
        PyImGui.end_table()
    left = sum(_imprisoned_read_team(slot) == 'left' for slot, *_ in roster)
    right = len(roster) - left
    PyImGui.text(f'Allocation: {left} LEFT / {right} RIGHT')
    if not left or not right:
        PyImGui.text('WARNING: assign at least one party member to each side.')
    if len(roster) != 7:
        PyImGui.text(f'WARNING: found {len(roster)}/7 secondary members; verify party composition and ShMem.')
    PyImGui.text_wrapped('Settings are saved by party slot. Changes made during an active event '
                          'take effect at the next flag assignment (Planner step 02).')


def _imprisoned_apply_policy() -> None:
    if not _imprisoned_runtime_active or Map.GetMapID() != UW_MAP_ID:
        return
    for account, options in _imprisoned_accounts():
        email = str(account.AccountEmail)
        if email not in _imprisoned_snapshot:
            _imprisoned_snapshot[email] = (bool(options.Following), bool(options.Looting))
        options.Looting = False
        if email in _imprisoned_target_flags:
            x, y = _imprisoned_target_flags[email]
            options.IsFlagged = True
            options.FlagPos.x = x
            options.FlagPos.y = y
            options.FlagFacingAngle = 0.0


def _imprisoned_stage_flags() -> None:
    global _imprisoned_runtime_active
    roster = _imprisoned_slots()
    if len(roster) != 7 or [slot for slot, *_ in roster] != list(range(2, 9)):
        raise RuntimeError('Imprisoned Spirits: party slots 2..8 must be available; check ShMem and hero roster.')
    left = [entry for entry in roster if _imprisoned_read_team(entry[0]) == 'left']
    right = [entry for entry in roster if _imprisoned_read_team(entry[0]) == 'right']
    if not left or not right:
        raise RuntimeError('Imprisoned Spirits: assign at least one party slot to LEFT and RIGHT.')
    if len(left) > len(IMPRISONED_LEFT_POINTS) or len(right) > len(IMPRISONED_RIGHT_POINTS):
        raise RuntimeError('Imprisoned Spirits: too many members for available team coordinates.')
    _imprisoned_target_flags.clear()
    _imprisoned_hero_flags.clear()
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for _, options in _imprisoned_accounts():
        options.IsFlagged = False
        options.AllFlag.x = 0.0
        options.AllFlag.y = 0.0
    for side, members, points in (('LEFT', left, IMPRISONED_LEFT_POINTS),
                                  ('RIGHT', right, IMPRISONED_RIGHT_POINTS)):
        for (slot, kind, name, target, aux), (x, y) in zip(members, points):
            if kind == 'Follower':
                email = str(target.AccountEmail)
                _imprisoned_target_flags[email] = (float(x), float(y))
            else:
                agent_id = int(target)
                GLOBAL_CACHE.Party.Heroes.FlagHero(agent_id, float(x), float(y))
                _imprisoned_hero_flags[agent_id] = (float(x), float(y))
            PySystem.Console.Log(MODULE_NAME,
                f'[Imprisoned] Slot {slot} {name} ({kind}) -> {side} ({x},{y})',
                PySystem.Console.MessageType.Info)
    _imprisoned_runtime_active = True
    _imprisoned_apply_policy()


def _imprisoned_clear_flags() -> None:
    # Same proven pattern as EotN Storyline BT / A Little Help:
    # UnflagHero takes the 1-based hero position (1..hero_count) here,
    # NOT the world agent_id used by FlagHero(agent_id, x, y).
    hero_count = int(GLOBAL_CACHE.Party.GetHeroCount() or 0)
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for hero_position in range(1, hero_count + 1):
        GLOBAL_CACHE.Party.Heroes.UnflagHero(hero_position)
    _imprisoned_hero_flags.clear()
    _imprisoned_target_flags.clear()
    for _, options in _imprisoned_accounts():
        options.IsFlagged = False
        options.FlagPos.x = 0.0
        options.FlagPos.y = 0.0
        options.AllFlag.x = 0.0
        options.AllFlag.y = 0.0
        options.Following = True
    PySystem.Console.Log(MODULE_NAME,
        f'[Imprisoned] Unflagged {hero_count} individual hero positions, '
        'cleared HeroAI flags and enabled follower Following.',
        PySystem.Console.MessageType.Info)


def _imprisoned_dead_member_deflag_tick() -> None:
    """Release Imprisoned defense flags outside the suspended Planner.

    The shared party-member recovery service continues ticking on partial
    deaths, but cannot pull native heroes away from their individual flags.
    After the left defense interval, safely release those flags only when
    the whole party is out of combat; normal recovery then owns regroup/rez.
    """
    global _imprisoned_runtime_active
    if not _imprisoned_runtime_active or Map.GetMapID() != UW_MAP_ID:
        return
    if not (_imprisoned_target_flags or _imprisoned_hero_flags):
        return
    if _imprisoned_timer_started is None:
        return
    if time.monotonic() - _imprisoned_timer_started < 28.0:
        return
    try:
        from Py4GWCoreLib import Routines
        if not Routines.Checks.Party.IsPartyMemberDead():
            return
        from Py4GWCoreLib.botting_src.helpers_src.HeroAICombatRange import hero_ai_combat_detected
        if hero_ai_combat_detected(include_party=True):
            return
    except Exception as exc:
        # Fail closed: never break a defense formation if combat/death state
        # could not be verified reliably.
        PySystem.Console.Log(MODULE_NAME,
            f'[Imprisoned] Death deflag check unavailable: {exc}',
            PySystem.Console.MessageType.Warning)
        return

    # Prevent the per-frame policy from reapplying remote flags before the
    # shared recovery service gets a chance to regroup the party.
    _imprisoned_runtime_active = False
    _imprisoned_clear_flags()
    PySystem.Console.Log(MODULE_NAME,
        '[Imprisoned] Fallen member after defense, party out of combat: '
        'released hero and follower flags for global resurrection recovery.',
        PySystem.Console.MessageType.Warning)


def _imprisoned_restore_policy() -> None:
    global _imprisoned_runtime_active, _imprisoned_timer_started
    # Stop the per-frame Imprisoned policy before releasing the party.
    _imprisoned_runtime_active = False
    _imprisoned_clear_flags()
    for account, options in _imprisoned_accounts():
        email = str(account.AccountEmail)
        old = _imprisoned_snapshot.get(email)
        # Do not restore a stale Following=False snapshot from the defense phase.
        # The next Planner steps require every follower to move with the leader.
        options.Following = True
        options.Looting = old[1] if old is not None else True
    _imprisoned_timer_started = None
    _imprisoned_snapshot.clear()


def _imprisoned_start_timer() -> None:
    global _imprisoned_timer_started
    _imprisoned_timer_started = time.monotonic()
    PySystem.Console.Log(MODULE_NAME, "[Imprisoned] Timer started: left 28s, chained souls 90s.", PySystem.Console.MessageType.Info)


def _imprisoned_wait_elapsed(seconds: float) -> BehaviorTree:
    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if Map.GetMapID() != UW_MAP_ID or _imprisoned_timer_started is None:
            return BehaviorTree.NodeState.FAILURE
        return (BehaviorTree.NodeState.SUCCESS if time.monotonic() - _imprisoned_timer_started >= seconds
                else BehaviorTree.NodeState.RUNNING)
    return BehaviorTree(BehaviorTree.ActionNode(
        name=f"Wait until {seconds:g}s from Imprisoned quest start", action_fn=_tick, aftercast_ms=0))


# Planner is the sole execution source: each tuple is independently selectable.
# A selected waypoint deliberately does NOT redo preceding dialogues or routes.
CHAMBER_ROUTE = [(-1505, 6352), (-755, 8982), (1259, 10214),
                 (-3729, 13414), (-5855, 11202), (-5806, 12831)]
MOUNTAIN_PASSAGE = [(-2740, 10133), (-728, 8910), (-1807, 5883),
                    (-3486, 1176), (536, 1321), (3418, 2213),
                    (4911, 1425), (7938, 616), (8001, -2390),
                    (8705, -5293), (6528, -7283)]
MOUNTAIN_RESTORE = [(4455, -7967), (2008, -10290), (-542, -9046),
                    (-2408, -7698), (-4233, -5583), (-6140, -5230),
                    (-7923, -4567)]

# Coordinates and order copied from Restore_Pools / Restore_Pit of original
# Underworld.py; labels are new, not route modifications.
POOLS_RESTORE_ROUTE = [
    (6869, -17771), (2867, -19746), (1753, -14703),
    (-12703, -10990), (-5974, -19739),
    (-7217, -19394), (-5688, -19471),
]
PIT_RESTORE_ROUTE_INITIAL = [(13017,-16900),(13440,-10272),(11644,-4407),(14178, -57)]
PIT_RESTORE_ROUTE_APPROACH = [(15323, 2970), (15393, 406)]
PIT_BRIDGE_PATH = [(15252, 316), (13451, 1123), (13181, 1419), (13076, 1547)]
PIT_RESTORE_ROUTE_FINAL = [
    (13216, 1428), (13896, 3670), (15382, 6581),
    (10620, 2665), (8598,5885),
]



def _planner_step(name: str, factory: Callable[[], BehaviorTree]) -> tuple[str, Callable[[], BehaviorTree]]:
    """Check map when the selected step starts, without replaying earlier steps."""
    def _build() -> BehaviorTree:
        return BT.Sequence(name=name, children=[BT.IsCurrentMap(map_id=UW_MAP_ID, log=False), factory()])
    return name, _build




def _planner_vanquish_steps(section: str, label: str,
                        points: list[tuple[int, int]], *,
                        combat: bool = True, first_index: int = 1
                        ) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """One selectable Planner entry per old Move.XY waypoint.

    Capture coordinates in default arguments to avoid late-binding bugs.
    No hidden 'resume' state: a user-selected point starts at exactly that point.
    """
    result = []
    for index, (x, y) in enumerate(points, start=first_index):
        name = f"{section} - {label} Point {index:02d} ({x}, {y})"
        result.append(_planner_step(
            name,
            (lambda x=x, y=y, name=name: BT.VanquishNode(steps=[Vec2f(x, y)], name=name, pause_on_combat=True, log=False))
            if combat else
            (lambda x=x, y=y: BT.Move(Vec2f(x, y), pause_on_combat=False, log=False)),
        ))
    return result


def _planner_action(section: str, label: str,
                    factory: Callable[[], BehaviorTree]
                    ) -> tuple[str, Callable[[], BehaviorTree]]:
    return _planner_step(f"{section} - {label}", factory)


def _spawn_planner_steps(
    spawn: int,
    point: tuple[int, int],
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    x, y = point

    return [
        _planner_action(
            "Restore Planes",
            f"0{3 + spawn} - Spawn {spawn} - Approach ({x}, {y})",
            lambda: BT.VanquishNode(
                steps=[Vec2f(x, y)],
                clear_area_radius=Range.Longbow.value,
                log=False,
            ),
        ),
        _planner_action(
            "Restore Planes",
            f"0{3 + spawn} - Spawn {spawn} - Clear area",
            lambda: BT.WaitForClearEnemiesInArea(
                x=x,
                y=y,
                radius=Range.Longbow.value,
                allowed_alive_enemies=0,
                stable_clear_ms=15000,
                keep_player_near_center=False,
                center_tolerance=750.0,
                log=True,
            ),
        ),
    ]


# ---------------------------------------------------------------------------
# Remaining original sections: Restore Vale -> Dhuum.
# Keep every operation as a named Planner step. The original script's timing
# and model IDs are retained; high-risk behavior is guarded by timeouts.
# ---------------------------------------------------------------------------
UW_QUEST_ESCORT = 108
UW_QUEST_WRATHFUL = 110
UW_QUEST_UNWANTED = 103
UW_QUEST_SERVANTS = 102
UW_QUEST_NIGHTMARE = 1129
UW_KEEPER_ID = 2373
UW_KING_ID = 2403
UW_SPIRIT_FORM_BUFF = 3134
UW_SERVANTS_SPREAD = ((2559, 20301), (3032, 20148), (2813, 20590),
                      (2516, 19665), (3231, 19472), (3691, 19979),
                      (2039, 20175))
_dhuum_sacrifice_emails: set[str] = set()
_dhuum_min_spiritforms = 2
_dhuum_ready = False
_dhuum_combat_hold = False
_dhuum_flags_active = False  # Flags start only at planner step 08.
_dhuum_policy_snapshot: dict[str, tuple[bool, bool, bool]] = {}
_dhuum_spirit_completed_accounts: set[str] = set()
# Tracks completed EquipItem commands, not verified equipped items.
_dhuum_normal_armor_restored: set[str] = set()
_dhuum_spirit_armor_trees: dict[str, BehaviorTree] = {}
_dhuum_spirit_detected_at: dict[str, float] = {}
DHUUM_HELPER_MIN_SPIRIT_SECONDS = 7.0
_dhuum_helper_released: set[str] = set()
_dhuum_armor_queued_slots: dict[tuple[str, str], set[str]] = {}
_dhuum_armor_retry_at: dict[str, float] = {}
_dhuum_rest_100_seen = False
_dhuum_rest_watch_next = 0.0
_servants_policy_active = False
_uw_pacifist_active = False
_servants_flag_cache: dict[str, tuple[float, float]] = {}


def _uw_log(message: str, error: bool = False) -> None:
    PySystem.Console.Log(MODULE_NAME, message, PySystem.Console.MessageType.Warning if error else PySystem.Console.MessageType.Info)


def _wait_until(label: str, condition: Callable[[], bool], timeout_s: float = 180.0) -> BehaviorTree:
    started = None
    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal started
        if not Map.IsMapReady() or Map.GetMapID() != UW_MAP_ID:
            started = None
            return BehaviorTree.NodeState.FAILURE
        if condition():
            started = None
            return BehaviorTree.NodeState.SUCCESS
        now = time.monotonic()
        if started is None:
            started = now
        if now-started > timeout_s:
            _uw_log(f'[{label}] Timeout {timeout_s:.0f}s: condition was never met.', True)
            started = None
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.RUNNING
    return BehaviorTree(BehaviorTree.ActionNode(name=label, action_fn=_tick, aftercast_ms=0))


def _wait_npc_near(model: int, radius: float, timeout_s: float, label: str) -> BehaviorTree:
    def _condition() -> bool:
        px, py = Player.GetXY()
        return any(Agent.IsValid(a) and int(Agent.GetModelID(a)) == model and
                   (Agent.GetXY(a)[0]-px)**2+(Agent.GetXY(a)[1]-py)**2 <= radius**2
                   for a in AgentArray.GetAgentArray() or [])
    return _wait_until(label, _condition, timeout_s)


def _uw_focus_keeper() -> None:
    candidates = [a for a in AgentArray.GetEnemyArray() or []
                  if Agent.IsValid(a) and Agent.IsAlive(a) and int(Agent.GetModelID(a)) == UW_KEEPER_ID]
    if not candidates:
        _uw_log('[Keeper] No living Keeper of Souls currently detectable.', True)
        return
    px, py = Player.GetXY()
    target = min(candidates, key=lambda a: (Agent.GetXY(a)[0]-px)**2+(Agent.GetXY(a)[1]-py)**2)
    Player.ChangeTarget(target)
    _uw_log(f'[Keeper] Targeted agent {target}.')


def _uw_set_follow_policy(following: bool, looting: bool | None = None) -> None:
    for _account, opts in _horsemen_accounts():
        opts.Following = following
        if looting is not None:
            opts.Looting = looting


def _uw_wrathful_pacifist(enabled: bool) -> None:
    global _uw_pacifist_active
    _uw_pacifist_active = bool(enabled)
    for _account, opts in _horsemen_accounts():
        opts.Combat = not enabled


def _uw_wrathful_tick() -> None:
    if _uw_pacifist_active and Map.GetMapID() == UW_MAP_ID:
        for _account, opts in _horsemen_accounts():
            opts.Combat = False


def _uw_set_combat_policy(enabled: bool) -> None:
    # Direct one-shot party option. Dhuum's persistent combat hold is managed
    # separately by its own lifecycle, not by unrelated quests.
    for _account, opts in _horsemen_accounts():
        opts.Combat = bool(enabled)


def _uw_set_servants_flags() -> None:
    global _servants_policy_active
    roster = _imprisoned_slots()
    if [entry[0] for entry in roster] != list(range(2, 9)):
        raise RuntimeError('Servants: party roster slots 2..8 are not available.')
    _imprisoned_clear_flags()
    _servants_flag_cache.clear()
    for (_, kind, name, target, _aux), (x, y) in zip(roster, UW_SERVANTS_SPREAD):
        if kind == 'Hero':
            GLOBAL_CACHE.Party.Heroes.FlagHero(int(target), float(x), float(y))
        else:
            account = target
            _servants_flag_cache[str(account.AccountEmail).lower()] = (float(x), float(y))
    _servants_policy_active = True
    _uw_log('[Servants] Set all 7 individual defense flags.')


def _uw_servants_tick() -> None:
    if not _servants_policy_active or Map.GetMapID() != UW_MAP_ID:
        return
    for account, options in _horsemen_accounts():
        point = _servants_flag_cache.get(str(account.AccountEmail).lower())
        if point:
            options.IsFlagged = True
            options.FlagPos.x, options.FlagPos.y = point
            options.FlagFacingAngle = 0.0
        options.Looting = False


def _uw_clear_servants() -> None:
    global _servants_policy_active
    _servants_policy_active = False
    _servants_flag_cache.clear()
    # FlagHero uses agent IDs, while UnflagHero expects 1-based hero positions.
    # UnflagAllHeroes alone does not reliably release individually flagged heroes.
    hero_count = int(GLOBAL_CACHE.Party.GetHeroCount() or 0)
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for position in range(1, hero_count + 1):
        GLOBAL_CACHE.Party.Heroes.UnflagHero(position)
    for _account, opts in _horsemen_accounts():
        opts.IsFlagged = False
        opts.FlagPos.x = opts.FlagPos.y = 0.0
        opts.AllFlag.x = opts.AllFlag.y = 0.0
        opts.Following = True
        opts.Looting = True


def _dhuum_settings_load() -> None:
    global _dhuum_sacrifice_emails, _dhuum_min_spiritforms
    raw = _settings.get_str('DhuumBT', 'SacrificeEmails', '') or ''
    _dhuum_sacrifice_emails = {e.strip().lower() for e in raw.split(';') if e.strip()}
    _dhuum_min_spiritforms = max(1, min(8, int(_settings.get_int('DhuumBT', 'MinSpiritforms', 2))))


def _dhuum_settings_save() -> None:
    _settings.set('DhuumBT', 'SacrificeEmails', ';'.join(sorted(_dhuum_sacrifice_emails)))
    _settings.set('DhuumBT', 'MinSpiritforms', int(_dhuum_min_spiritforms))


_DHUUM_ARMOR_SLOT_LABELS = {'2': 'Chest', '3': 'Legs', '4': 'Head', '5': 'Feet', '6': 'Hands'}
_dhuum_armor_doc = JsonFactory('Widgets/EquippedArmor.json', 'global')
_dhuum_armor_last_request: dict[str, str] = {}


def _dhuum_armor_entry(email: str) -> dict:
    try:
        # Global JSON is shared across separate Py4GW clients: refresh disk view.
        _dhuum_armor_doc.reload()
        entry = _dhuum_armor_doc.get_json(email, {})
        return dict(entry) if isinstance(entry, dict) else {}
    except Exception as exc:
        _uw_log(f'[Dhuum] Cannot read armor setup for {email}: {exc}', True)
        return {}


def _dhuum_request_armor_capture(account: object, profile: str) -> None:
    """Ask the actual follower client to read EQUIPPED bag 22.

    SharedMemory mirrors only inventory bags 1..4, NOT equipped armor. The
    companion Dhuum Helper widget therefore fulfills this request locally.
    """
    if profile not in ('normal', 'sacrifice'):
        return
    email = str(account.AccountEmail or '').strip().lower()
    sender = str(Player.GetAccountEmail() or '').strip()
    if not sender or not email or email == sender.lower():
        return
    try:
        from uuid import uuid4
        request_id = uuid4().hex
        # Enable the companion widget BEFORE submitting; it handles the capture
        # even outside UW and never changes the account's currently worn armor.
        index = GLOBAL_CACHE.ShMem.SendMessage(
            sender, str(account.AccountEmail), SharedCommandType.EnableWidget,
            (0.0, 0.0, 0.0, 0.0), ('Dhuum Helper', '', '', ''))
        if int(index) < 0:
            raise RuntimeError('EnableWidget could not be queued')
        entry = _dhuum_armor_entry(email)
        entry['capture_request'] = {'id': request_id, 'profile': profile}
        # This is the same global JsonFactory document read by Dhuum Helper.
        _dhuum_armor_doc.set_json(email, entry)
        _dhuum_armor_doc.save()
        _dhuum_armor_last_request[email] = request_id
        _uw_log(f'[Dhuum] Requested {profile} armor capture on follower {email}.')
    except Exception as exc:
        _uw_log(f'[Dhuum] Armor capture request failed for {email}: {exc}', True)


def _dhuum_armor_profile_summary(entry: dict, profile: str) -> str:
    pieces = entry.get(profile, {})
    count = sum(bool(int((pieces or {}).get(slot, 0) or 0))
                for slot in _DHUUM_ARMOR_SLOT_LABELS) if isinstance(pieces, dict) else 0
    return f'{count}/5' if count else 'not saved'


def _draw_dhuum_config() -> None:
    PyImGui.text('Dhuum - sacrifice / armor / chest / restart')
    PyImGui.text_wrapped('Equip the normal or low-armor set ON EACH FOLLOWER, then click the matching capture button here. '
                          'The local Dhuum Helper widget reads equipped items (bag 22); no Model IDs to enter.')
    PyImGui.text_wrapped('Each sacrifice follower needs BOTH complete 5-piece sets recorded before running.')
    PyImGui.separator()
    local = str(Player.GetAccountEmail() or '').lower()
    for account, _opts in _horsemen_accounts():
        email = str(account.AccountEmail or '').strip().lower()
        if not email or email == local:
            continue
        label = str(getattr(account.AgentData, 'CharacterName', '') or email)
        updated = PyImGui.checkbox(f'Sacrifice: {label}##dhuum_{email}', email in _dhuum_sacrifice_emails)
        if updated != (email in _dhuum_sacrifice_emails):
            if updated:
                _dhuum_sacrifice_emails.add(email)
            else:
                _dhuum_sacrifice_emails.discard(email)
            _dhuum_settings_save()
        entry = _dhuum_armor_entry(email)
        normal_count = _dhuum_armor_profile_summary(entry, 'normal')
        sacrifice_count = _dhuum_armor_profile_summary(entry, 'sacrifice')
        PyImGui.text(f'    Armor: normal {normal_count} | sacrifice {sacrifice_count}')
        if PyImGui.button(f'Capture NORMAL equipped armor##normal_{email}'):
            _dhuum_request_armor_capture(account, 'normal')
        if PyImGui.button(f'Capture SACRIFICE equipped armor##sacrifice_{email}'):
            _dhuum_request_armor_capture(account, 'sacrifice')
        reply = entry.get('capture_response', {})
        if isinstance(reply, dict) and reply:
            reply_id = str(reply.get('id', ''))
            if reply_id == _dhuum_armor_last_request.get(email, ''):
                PyImGui.text_wrapped('    Capture: ' + str(reply.get('message', '')))
        pending = entry.get('capture_request', {})
        if isinstance(pending, dict) and pending:
            PyImGui.text('    Waiting for the follower widget to read equipped armor...')
        PyImGui.separator()
    if not _dhuum_sacrifice_emails:
        PyImGui.text_wrapped('WARNING: choose at least one sacrifice account.')
    PyImGui.text_wrapped('Normal armor is requested as soon as Spirit Form is detected, before Dhuum Helper can approach the mayor.')
    PyImGui.text_wrapped('Dhuum Helper is enabled for all accounts during preparation, temporarily disabled on sacrifices before Dhuum, and re-enabled individually after normal armor commands complete. HeroAI stays ON.')


def _dhuum_validate_party() -> None:
    local = str(Player.GetAccountEmail() or '').lower()
    follower_emails = {str(account.AccountEmail or '').lower()
                       for account, _opts in _horsemen_accounts()
                       if str(account.AccountEmail or '').lower() != local}
    if not _dhuum_sacrifice_emails:
        raise RuntimeError('Select sacrifice accounts in the Dhuum tab first.')
    if _dhuum_sacrifice_emails - follower_emails:
        raise RuntimeError(f'Dhuum sacrifice account(s) missing: {_dhuum_sacrifice_emails - follower_emails}')

def _dhuum_flag_groups() -> None:
    global _dhuum_flags_active
    _dhuum_validate_party()
    if _dhuum_rest_100_seen:
        return
    # Individual sacrifices ONLY; no survivor/hero immobilization.
    # Allow following until the follower reaches the flag, otherwise some HeroAI
    # clients refuse to navigate (the old Dhuum implementation did exactly this).
    local = str(Player.GetAccountEmail() or '').lower()
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for account, opts in _horsemen_accounts():
        email = str(account.AccountEmail or '').lower()
        if not email or email == local:
            continue
        opts.IsFlagged = False
        opts.FlagPos.x = opts.FlagPos.y = 0.0
        opts.AllFlag.x = opts.AllFlag.y = 0.0
        opts.Following = True
        opts.Combat = True
        if email in _dhuum_sacrifice_emails:
            if _dhuum_has_spirit_form(account) or email in _dhuum_spirit_completed_accounts:
                opts.Following = not _dhuum_has_spirit_form(account)
                continue
            opts.IsFlagged = True
            opts.FlagPos.x, opts.FlagPos.y = -15386.0, 17295.0
            opts.FlagFacingAngle = 0.0
            _uw_log(f'[Dhuum] Sacrifice {email}: follow to individual flag (-15386,17295).')
        else:
            _uw_log(f'[Dhuum] Survivor {email}: no flag, combat enabled.')
    _dhuum_flags_active = True

def _dhuum_start_fight() -> None:
    global _dhuum_ready, _dhuum_flags_active, _dhuum_combat_hold, _dhuum_rest_100_seen, _dhuum_chest_detected, _dhuum_rest_watch_next
    _dhuum_ready = False
    _dhuum_rest_watch_next = 0.0
    _dhuum_chest_detected = False
    _dhuum_rest_100_seen = False
    _dhuum_validate_party()
    _dhuum_flags_active = False
    _dhuum_combat_hold = False
    _dhuum_policy_snapshot.clear()
    _dhuum_spirit_completed_accounts.clear()
    _dhuum_normal_armor_restored.clear()
    _dhuum_spirit_armor_trees.clear()
    _dhuum_spirit_detected_at.clear()
    _dhuum_helper_released.clear()
    _dhuum_armor_queued_slots.clear()
    _dhuum_armor_retry_at.clear()
    for account, opts in _horsemen_accounts():
        _dhuum_policy_snapshot[str(account.AccountEmail).lower()] = (
            bool(opts.Combat), bool(opts.Following), bool(opts.Looting))
    # Never gate combat on Spirit Form; the threshold can deadlock the entire fight.
    _uw_set_combat_policy(True)
    _dhuum_ready = True
    _uw_log('[Dhuum] Runtime active; survivor combat enabled immediately; no Spirit Form threshold.')

def _dhuum_tick() -> None:
    global _dhuum_rest_100_seen, _dhuum_flags_active, _dhuum_rest_watch_next
    if not _dhuum_ready or Map.GetMapID() != UW_MAP_ID:
        return
    # The Reapers change from Dhuum's Rest to their Ghostly Fury spell when
    # the Rest meter fills. Detect this without creating a blocking Planner gate.
    now = time.monotonic()
    if not _dhuum_rest_100_seen and now >= _dhuum_rest_watch_next:
        _dhuum_rest_watch_next = now + 0.5
        for agent_id in AgentArray.GetAgentArray() or []:
            try:
                if not Agent.IsValid(agent_id):
                    continue
                if int(Agent.GetCastingSkillID(agent_id) or 0) != 3136:
                    continue
                name = str(Agent.GetNameByID(agent_id) or '').lower()
                if 'reaper' not in name and 'faucheur' not in name:
                    continue
                _dhuum_rest_100_seen = True
                _dhuum_flags_active = False
                GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
                for pos in range(1, int(GLOBAL_CACHE.Party.GetHeroCount() or 0) + 1):
                    GLOBAL_CACHE.Party.Heroes.UnflagHero(pos)
                for account, opts in _horsemen_accounts():
                    opts.IsFlagged = False
                    opts.FlagPos.x = opts.FlagPos.y = 0.0
                    opts.AllFlag.x = opts.AllFlag.y = 0.0
                    opts.Following = not _dhuum_has_spirit_form(account)
                    opts.Combat = True
                _uw_log('[Dhuum] Reaper casting Ghostly Fury: Rest-full transition inferred; '
                        'all sacrifice/hero flags cleared; combat stays ON.')
                break
            except (AttributeError, TypeError, ValueError):
                continue
    for account, opts in _horsemen_accounts():
        email = str(account.AccountEmail or '').lower()
        if not email or email == str(Player.GetAccountEmail() or '').lower():
            continue
        # Observe sacrifices independently of the flag phase and Rest meter.
        if email in _dhuum_sacrifice_emails:
            if _dhuum_has_spirit_form(account):
                if email not in _dhuum_spirit_completed_accounts:
                    _uw_log(f'[Dhuum] Spirit Form detected on {email}.')
                _dhuum_spirit_completed_accounts.add(email)
                opts.IsFlagged = False
                opts.FlagPos.x = opts.FlagPos.y = 0.0
                opts.AllFlag.x = opts.AllFlag.y = 0.0
                opts.Following = False
                # The mayor dialogue does NOT remove Spirit Form. Restore armor
                # now, with the helper still disabled on this follower.
                _dhuum_tick_spirit_armor(account, email, now)
                continue
            if email in _dhuum_spirit_completed_accounts:
                # Also finish a pending equipment transaction if the buff drops.
                _dhuum_tick_spirit_armor(account, email, now)
                opts.IsFlagged = False
                opts.Following = True
                opts.Combat = True
                continue
            if _dhuum_rest_100_seen:
                opts.IsFlagged = False
                opts.Following = True
                opts.Combat = True
                continue
            if not _dhuum_flags_active:
                continue
            opts.IsFlagged = True
            opts.FlagPos.x, opts.FlagPos.y = -15386.0, 17295.0
            opts.FlagFacingAngle = 0.0
            # Follow is left ON while walking to the sacrifice flag. Disable it
            # only after arrival, without touching Combat/Targeting/Skills.
            try:
                p = account.AgentData
                px, py = float(p.X), float(p.Y)
                close = (px + 15386.0)**2 + (py - 17295.0)**2 <= 450.0**2
            except (AttributeError, TypeError, ValueError):
                close = False
            opts.Following = not close
        elif email not in _dhuum_sacrifice_emails:
            opts.IsFlagged = False
            opts.Following = True
            opts.Combat = True


def _dhuum_has_spirit_form(account: object) -> bool:
    try:
        return (int(account.AgentData.Map.MapID) == UW_MAP_ID
                and any(int(buff.SkillId) == UW_SPIRIT_FORM_BUFF
                        for buff in account.AgentData.Buffs.Buffs))
    except (AttributeError, TypeError, ValueError):
        return False

def _dhuum_spirit_count() -> int:
    count = 0
    for account, _opts in _horsemen_accounts():
        try:
            if int(account.AgentData.Map.MapID) != UW_MAP_ID:
                continue
            if any(int(buff.SkillId) == UW_SPIRIT_FORM_BUFF for buff in account.AgentData.Buffs.Buffs):
                count += 1
        except (AttributeError, TypeError, ValueError):
            pass
    return count


def _dhuum_enable_combat_if_ready() -> bool:
    # Kept for callers of older revisions; this method no longer gates combat.
    global _dhuum_combat_hold
    _dhuum_combat_hold = False
    _uw_set_combat_policy(True)
    return True

def _dhuum_chest_id() -> int:
    for agent_id in AgentArray.GetAgentArray() or []:
        if not Agent.IsValid(agent_id) or not Agent.IsGadget(agent_id):
            continue
        x, y = Agent.GetXY(agent_id)
        if (x+14381.)**2 + (y-17283.)**2 > 300.**2:
            continue
        name = _uw_normalized_name(str(Agent.GetNameByID(agent_id) or ''))
        # Do not guess a ModelID; accept only a chest-like gadget in the original
        # Dhuum chest spawn area, in either English or French game clients.
        if 'underworld chest' in name or 'coffre' in name:
            return int(agent_id)
    return 0


def _dhuum_chest_stop_services_tick() -> None:
    """Latch chest detection outside Planner (also works when Planner is suspended)."""
    global _dhuum_chest_detected
    if not Map.IsMapReady():
        return
    # Leaving UW ends the chest latch so the next run can restock/use consets.
    if Map.IsOutpost():
        _dhuum_chest_detected = False
        return
    if _dhuum_chest_detected or not _dhuum_ready:
        return
    if int(Map.GetMapID() or 0) != UW_MAP_ID:
        return
    if not _dhuum_chest_id():
        return
    _dhuum_chest_detected = True
    _reset_direct_pcon_runtime()
    _uw_log('[Dhuum] UW chest detected: consets, PCons/morale and summoning disabled until next run.')


def _dhuum_finish() -> None:
    global _dhuum_ready, _dhuum_combat_hold, _dhuum_flags_active, _dhuum_rest_100_seen
    _dhuum_rest_100_seen = False
    # Stop the tick policy BEFORE unflagging, or flags reappear immediately.
    _dhuum_ready = False
    _dhuum_combat_hold = False
    _dhuum_flags_active = False
    GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
    for position in range(1, int(GLOBAL_CACHE.Party.GetHeroCount() or 0) + 1):
        GLOBAL_CACHE.Party.Heroes.UnflagHero(position)
    for account, opts in _horsemen_accounts():
        opts.IsFlagged = False
        opts.FlagPos.x = opts.FlagPos.y = 0.0
        opts.AllFlag.x = opts.AllFlag.y = 0.0
        opts.Following = True
        opts.Combat = True
        opts.Looting = True
    _dhuum_policy_snapshot.clear()
    _dhuum_spirit_completed_accounts.clear()
    _dhuum_normal_armor_restored.clear()
    _dhuum_spirit_armor_trees.clear()
    _dhuum_spirit_detected_at.clear()
    _dhuum_helper_released.clear()
    _dhuum_armor_queued_slots.clear()
    _dhuum_armor_retry_at.clear()
    _uw_log('[Dhuum] All individual hero/follower flags cleared; follow/combat/loot ON.')

def _dhuum_chest_interaction() -> BehaviorTree:
    """Open UW chest using Shards' native multibox gadget interaction."""
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        chest_agent_id = _dhuum_chest_id()
        if not chest_agent_id:
            return BT.Sequence(name='Missing UW chest', children=[
                _action('Missing UW chest', lambda: (_ for _ in ()).throw(
                    RuntimeError('UW chest not found near Dhuum')))])
        # GetGadgetID is the gadget type ID, unlike the transient agent ID.
        gadget_id = int(Agent.GetGadgetID(chest_agent_id) or 0)
        if gadget_id <= 0:
            return BT.Sequence(name='Unknown UW chest gadget', children=[
                _action('Unknown UW chest gadget', lambda: (_ for _ in ()).throw(
                    RuntimeError('UW chest gadget ID not available')))])
        x, y = Agent.GetXY(chest_agent_id)
        _uw_log(f'[Dhuum] Opening UW chest with Shards gadget interaction (gadget_id={gadget_id}).')
        return BT.MoveAndInteractWithGadget(
            gadget_id=gadget_id,
            pos=Vec2f(float(x), float(y)),
            search_distance=700.0,
            interaction_distance=Range.Nearby.value,
            interaction_count=2,
            interaction_interval_ms=1000,
            account_settle_ms=3000,
            timeout_ms=90000,
            multi_account=True,
            include_self=True,
            log=False,
        )
    return BT.Subtree(name='Open UW chest on all accounts (Shards)', subtree_fn=_build)


def _dhuum_helper_state(*, enabled: bool, sacrifices_only: bool, refs_key: str) -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        local = str(Player.GetAccountEmail() or '').strip()
        recipients = list(dict.fromkeys(
            str(account.AccountEmail) for account, _opts in _horsemen_accounts()
            if str(account.AccountEmail or '').strip()
            and (not sacrifices_only or str(account.AccountEmail).lower() in _dhuum_sacrifice_emails)
        ))
        if not sacrifices_only and local and local.lower() not in {e.lower() for e in recipients}:
            recipients.append(local)
        if sacrifices_only:
            _dhuum_validate_party()
        if not recipients:
            return BehaviorTree(BehaviorTree.FailerNode(name='No Dhuum Helper recipients'))
        return BTShared.SendAndWait(
            command=SharedCommandType.EnableWidget if enabled else SharedCommandType.DisableWidget,
            extra_data=('Dhuum Helper', '', '', ''), recipients=recipients,
            include_self=not sacrifices_only, refs_blackboard_key=refs_key,
            timeout_ms=20_000, poll_interval_ms=100, log=True)
    return BT.Subtree(name='Enable Dhuum Helper' if enabled else 'Disable Dhuum Helper', subtree_fn=_build)


def _dhuum_enable_helper() -> BehaviorTree:
    return _dhuum_helper_state(enabled=True, sacrifices_only=False, refs_key='uw_dhuum_helper_prepare_refs')


def _dhuum_hold_sacrifice_helpers() -> BehaviorTree:
    return _dhuum_helper_state(enabled=False, sacrifices_only=True, refs_key='uw_dhuum_helper_hold_refs')


def _dhuum_disable_helper() -> BehaviorTree:
    return _dhuum_helper_state(enabled=False, sacrifices_only=False, refs_key='uw_dhuum_helper_finish_refs')


def _dhuum_tick_spirit_armor(account: object, email: str, now: float) -> None:
    """Independent per-follower BT: equip normal pieces, THEN enable helper.

    SharedMemory does not expose equipped bag 22. SendAndWait acknowledges
    handler completion; it cannot prove the game accepted the equipment swap.
    """
    if email in _dhuum_helper_released or now < _dhuum_armor_retry_at.get(email, 0.0):
        return
    detected_at = _dhuum_spirit_detected_at.setdefault(email, now)
    tree = _dhuum_spirit_armor_trees.get(email)
    if tree is None:
        pieces = _dhuum_armor_entry(email).get('normal', {})
        try:
            models = [int(pieces.get(slot, 0) or 0) for slot in _DHUUM_ARMOR_SLOT_LABELS]
            if len(models) != 5 or any(mid <= 0 for mid in models):
                raise ValueError('normal armor profile incomplete')
        except (AttributeError, TypeError, ValueError) as exc:
            _uw_log(f'[Dhuum] {email}: {exc}; helper held, retrying.', True)
            _dhuum_armor_retry_at[email] = now + 5.0
            return
        recipient = str(account.AccountEmail)
        children = []
        if email not in _dhuum_normal_armor_restored:
            for i, mid in enumerate(models):
                children.append(BTShared.SendAndWait(
                    command=SharedCommandType.EquipItem, params=(float(mid), 0.0, 0.0, 0.0),
                    recipients=[recipient], include_self=False,
                    refs_blackboard_key=f'uw_spirit_equip_{i}_refs',
                    timeout_ms=20_000, poll_interval_ms=100, log=True))
            children.append(_action('Normal armor commands completed',
                lambda: _dhuum_normal_armor_restored.add(email)))
        # Both gates must pass: all five dispatches and at least seven seconds
        # since first Spirit Form detection, independently for each follower.
        def _wait_release(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if time.monotonic() < detected_at + DHUUM_HELPER_MIN_SPIRIT_SECONDS:
                return BehaviorTree.NodeState.RUNNING
            return BehaviorTree.NodeState.SUCCESS
        children.append(BehaviorTree(BehaviorTree.ActionNode(
            name='Minimum Spirit Form settle before helper', action_fn=_wait_release, aftercast_ms=0)))
        children.append(BTShared.SendAndWait(
            command=SharedCommandType.EnableWidget, extra_data=('Dhuum Helper', '', '', ''),
            recipients=[recipient], include_self=False, refs_blackboard_key='uw_spirit_helper_refs',
            timeout_ms=20_000, poll_interval_ms=100, log=True))
        tree = BT.Sequence(name=f'Restore armor then release Dhuum Helper: {email}', children=children)
        _dhuum_spirit_armor_trees[email] = tree
        _uw_log(f'[Dhuum] {email}: restoring normal armor before enabling mayor helper.')
    try:
        result = tree.tick()
    except Exception as exc:
        _uw_log(f'[Dhuum] {email}: spirit armor transaction error: {exc}', True)
        result = BehaviorTree.NodeState.FAILURE
    if result == BehaviorTree.NodeState.SUCCESS:
        _dhuum_helper_released.add(email)
        _dhuum_spirit_armor_trees.pop(email, None)
        _uw_log(f'[Dhuum] {email}: normal armor commands completed; helper enabled (equipped pieces not verified).')
    elif result == BehaviorTree.NodeState.FAILURE:
        _dhuum_spirit_armor_trees.pop(email, None)
        _dhuum_armor_retry_at[email] = now + 2.0
        _uw_log(f'[Dhuum] {email}: armor/helper command timed out; retrying.', True)


def _dhuum_switch_armor_profile(profile: str, only_email: str | None = None) -> bool:
    """Queue every saved piece; retry rejected queue submissions, not confirmed equips."""
    sender = str(Player.GetAccountEmail() or '').strip()
    if profile not in ('normal', 'sacrifice') or not sender:
        return False
    matched = False
    complete = True
    sent = 0
    for account, _opts in _horsemen_accounts():
        email = str(account.AccountEmail or '').strip().lower()
        if email not in _dhuum_sacrifice_emails:
            continue
        if only_email is not None and email != only_email.lower():
            continue
        matched = True
        pieces = _dhuum_armor_entry(email).get(profile, {})
        try:
            valid = isinstance(pieces, dict) and all(int(pieces.get(slot, 0) or 0) > 0
                                                     for slot in _DHUUM_ARMOR_SLOT_LABELS)
        except (TypeError, ValueError):
            valid = False
        if not valid:
            _uw_log(f'[Dhuum] {profile} armor incomplete on {email} (need 5 pieces).', True)
            complete = False
            continue
        # Per-frame restoration retries only missing submissions. Explicit Planner
        # requests (including after chest) deliberately send the full set again.
        queued = (_dhuum_armor_queued_slots.setdefault((email, profile), set())
                  if only_email is not None else set())
        for slot in _DHUUM_ARMOR_SLOT_LABELS:
            if slot in queued:
                continue
            try:
                index = GLOBAL_CACHE.ShMem.SendMessage(
                    sender, str(account.AccountEmail), SharedCommandType.EquipItem,
                    (float(int(pieces[slot])), 0.0, 0.0, 0.0))
                if int(index) < 0:
                    raise RuntimeError('EquipItem could not be queued')
                queued.add(slot)
                sent += 1
            except Exception as exc:
                _uw_log(f'[Dhuum] {profile} armor {slot} queue failed on {email}: {exc}', True)
        if len(queued) != len(_DHUUM_ARMOR_SLOT_LABELS):
            complete = False
    if sent:
        _uw_log(f'[Dhuum] Queued {sent} {profile} armor equip requests (equipment not verified).')
    return matched and complete


def _dhuum_prechest_loot_policy() -> None:
    # Shards approach: let HeroAI do normal auto-loot after opening.
    for _account, opts in _horsemen_accounts():
        opts.Looting = True
        opts.Combat = True
        opts.Following = True


def _dhuum_resign_to_next_run() -> BehaviorTree:
    # BT.Resign is already used by Shards and handles the whole multibox party.
    # The existing _recover_after_uw_outpost() will then restart at Initialize Bot.
    return BT.Resign(
        wait_for_map_load=True,
        target_map_id=ENTRYPOINTS[_entrypoint_index][1],
        multi_account=True,
        timeout_ms=60_000,
        log=True,
    )

def _uw_route(section: str, points: tuple[tuple[int, int], ...], prefix: str) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [_planner_action(section, f'{prefix} {index:02d} ({x}, {y})',
                            lambda x=x, y=y: BT.Move(Vec2f(x,y), log=False))
            for index, (x,y) in enumerate(points, 1)]


def _keeper_approach_steps(number: int, coords: tuple[tuple[int, int], ...]) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    result = []
    for i, (x,y) in enumerate(coords, 1):
        result.append(_planner_action('Unwanted Guests', f'{number:02d} - Keeper {number} approach {i} ({x},{y})',
                                      lambda x=x,y=y: BT.Move(Vec2f(x,y), log=False)))
    result.append(_planner_action('Unwanted Guests', f'{number:02d} - Target Keeper {number}',
                                  lambda: _action('Focus Keeper of Souls', _uw_focus_keeper)))
    result.append(_planner_action('Unwanted Guests', f'{number:02d} - Target settle',lambda: BT.Wait(500)))
    result.append(_planner_action('Unwanted Guests', f'{number:02d} - Retarget Keeper {number}',
                                  lambda: _action('Focus Keeper of Souls again', _uw_focus_keeper)))
    return result

def _uw_follow_king() -> BehaviorTree:
    started = None
    last_move = 0.0
    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal started, last_move
        if Map.GetMapID() != UW_MAP_ID:
            return BehaviorTree.NodeState.FAILURE
        now = time.monotonic()
        if started is None:
            started = now
        if now-started > 600.:
            _uw_log('[Dhuum] King did not reach destination within 600 seconds.',True)
            return BehaviorTree.NodeState.FAILURE
        kings = [a for a in AgentArray.GetAgentArray() or []
                 if Agent.IsValid(a) and int(Agent.GetModelID(a)) == UW_KING_ID]
        if not kings:
            return BehaviorTree.NodeState.RUNNING
        king = kings[0]
        x,y = Agent.GetXY(king)
        if (x+11278.)**2 + (y-17297.)**2 < 1500.**2:
            return BehaviorTree.NodeState.SUCCESS
        px,py = Player.GetXY()
        if (px-x)**2+(py-y)**2>1000.**2 and now-last_move>.5:
            Player.Move(x,y)
            last_move=now
        return BehaviorTree.NodeState.RUNNING
    return BehaviorTree(BehaviorTree.ActionNode(name='Follow King Frozenwind',action_fn=_tick,aftercast_ms=0))


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Shards-style selectable Planner steps, without duplicate section trees.

    Important: jumping to a waypoint does not recreate previous preconditions.
    For testing, select the required setup/quest-accept step first when needed.
    """
    return [
        ("Initialize Bot", InitializeBot),
        *_entry_steps(),

        # V2: each combat-filter transition is its own independently selectable step.
        _planner_action("Clear the Chamber", "01A - Blacklist Obsidian Guardian",
                        lambda: _blacklist("obsidian guardian", True)),
        _planner_action("Clear the Chamber", "01B - Blacklist Vengeful Aatxe",
                        lambda: _blacklist("vengeful aatxe", True)),
        _planner_action("Clear the Chamber", "01C - Blacklist Chained Soul",
                        lambda: _blacklist("chained soul", True)),
        _planner_action("Clear the Chamber", "01D - Clear legacy Wrathful typo filter",
                        lambda: _blacklist("wastfull spirit", False)),
        _planner_action("Clear the Chamber", "01E - Unblacklist Obsidian Behemoth",
                        lambda: _blacklist("obsidian behemoth", False)),
        _planner_action("Clear the Chamber", "01F - Unblacklist Banished Dream Rider",
                        lambda: _blacklist("banished dream rider", False)),
        _planner_action("Clear the Chamber", "02 - Accept quest (101)",
                        lambda: _quest_npc(NPC_LOST_SOUL, 0x806501, QUEST_CLEAR, "Accept Chamber quest")),
        _planner_action("Clear the Chamber", "03 - Approach (769, 6564)",
                        lambda: BT.Move(Vec2f(769, 6564), pause_on_combat=False, log=False)),
        _planner_action("Clear the Chamber", "04 - Settle 5 seconds", lambda: BT.Wait(5_000)),
        *_planner_vanquish_steps("Clear the Chamber", "05 - Route", CHAMBER_ROUTE),
        _planner_action("Clear the Chamber", "06 - Verify quest complete (101)",
                        lambda: _wait_quest_completed(QUEST_CLEAR, timeout_ms=90_000)),
        _planner_action("Clear the Chamber", "07 - Claim Reaper reward",
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER, dialog_id=0x806507, multi_account=False)),
        _planner_action("Clear the Chamber", "08 - Reward settle", lambda: BT.Wait(1_000)),
        _planner_action("Clear the Chamber", "09 - Accept Restore Monuments (109)",
                        lambda: _quest_npc(NPC_REAPER, 0x806D01, QUEST_RESTORE_MONUMENTS, "Accept Monuments")),
        _planner_action("Clear the Chamber", "10 - Completed", lambda: _record("Clear the Chamber")),

        *_planner_vanquish_steps("Pass the Mountains", "Route", MOUNTAIN_PASSAGE),
        _planner_action("Pass the Mountains", "Completed", lambda: _record("Pass the Mountains")),

        *_planner_vanquish_steps("Restore Mountains", "Route", MOUNTAIN_RESTORE),
        _planner_action("Restore Mountains", "Settle 5 seconds", lambda: BT.Wait(5_000)),
        _planner_action("Restore Mountains", "Completed", lambda: _record("Restore Mountains")),

        _planner_action("Demon Assassin", "01 - Approach Reaper (-8250, -5171)",
                        lambda: BT.Move(Vec2f(-8250, -5171), log=False)),
        _planner_action("Demon Assassin", "02 - Accept quest (104)",
                        lambda: _quest_npc(NPC_REAPER, 0x806801, QUEST_DEMON_ASSASSIN, "Accept Demon Assassin")),
        _planner_action("Demon Assassin", "03 - Fight (-3645, -5820)",
                        lambda: BT.VanquishNode(steps=[Vec2f(-3645, -5820)], name="Demon Assassin fight", pause_on_combat=True, log=False)),
        _planner_action("Demon Assassin", "04 - Verify quest complete (104)",
                        lambda: _wait_quest_completed(QUEST_DEMON_ASSASSIN, timeout_ms=120_000)),
        _planner_action("Demon Assassin", "05 - Completed", lambda: _record("Deamon Assassin")),

        _planner_action("Restore Planes", "00 - Blacklist Banished Dream Rider",
                        lambda: _blacklist("banished dream rider", True)),
        _planner_action("Restore Planes", "01 - Secure Path (13837, -14736)",
                        lambda: BT.VanquishNode(steps=[Vec2f(13837, -14736)], clear_area_radius=Range.Longbow.value, name="Restore Planes", pause_on_combat=True, log=False)),
        _planner_action("Restore Planes", "03 - Unblacklist Dream Rider",
                        lambda: _blacklist("banished dream rider", False)),
        *_spawn_planner_steps(1, (13790, -15568)),
        *_spawn_planner_steps(2, (11287, -17921)),
        _planner_action("Restore Planes", "06 - Completed", lambda: _record("Restore Planes")),

        _planner_action("The Four Horsemen", "01 - Check Obsidian Guardian blacklist",
                        lambda: _action("Verify live Guardian blacklist", lambda: _uw_scan_blacklists(force=True))),
        _planner_action("The Four Horsemen", "02 - Approach staging point (13473, -12091)",
                        lambda: BT.VanquishNode(steps=[Vec2f(13473, -12091)],clear_area_radius=Range.Earshot.value, name="Horsemen staging", pause_on_combat=True, log=False)),
        _planner_action("The Four Horsemen", "03 - Disable following and loot; anchor followers",
                        lambda: _action("4H staging options", _horsemen_start_staging)),
        _planner_action("The Four Horsemen", "03A - Flag ALL heroes",
                        lambda: BT.FlagAllHeroes(13473, -12091)),
        _planner_action("The Four Horsemen", "04 - Approach Chaos Reaper (11371, -17990)",
                        lambda: BT.Move(Vec2f(11371, -17990), pause_on_combat=False, log=False)),
        _planner_action("The Four Horsemen", "05 - Accept quest (106)",
                        lambda: _quest_npc(NPC_REAPER, 0x806A01,
                                           QUEST_FOUR_HORSEMEN, "Accept Four Horsemen")),
        _planner_action("The Four Horsemen", "06 - Spawn settle 28 seconds",
                        lambda: BT.Wait(32_000)),
        _planner_action("The Four Horsemen", "07 - Return to Chaos Reaper",
                        lambda: BT.Move(Vec2f(11371, -17990), pause_on_combat=False, log=False)),
        _planner_action("The Four Horsemen", "08 - Clear staging flags",
                        lambda: BT.Sequence(
                            name="4H Resume Follow Before Lab Teleport",
                            children=[
                                _action("4H resume following before teleport", _horsemen_start_defense),
                                BT.UnflagAllHeroes(log=False),
                            ],
                        )),
        _planner_action("The Four Horsemen", "09 - Reaper teleport to Lab (0x8D)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x8D, multi_account=False, log=False)),

        _planner_action("The Four Horsemen", "10 - Resume following, keep looting off",
                        lambda: _action("4H defense following", _horsemen_start_defense)),
        _planner_action("The Four Horsemen", "11 - Reaper teleport to Chaos (0x8B)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x8B, multi_account=False, log=False)),
        _planner_action("The Four Horsemen", "12 - Teleport settle 1 second",
                        lambda: BT.Wait(1_000)),
        _planner_action("The Four Horsemen", "13 - Unflag old positions",
                        lambda: _action("4H clear old flags", _horsemen_clear_flags)),
        _planner_action("The Four Horsemen", "14 - Flag ALL heroes and followers at defense",
                        lambda: BT.FlagAllHeroes(x=HORSEMEN_HOLD_X, y=HORSEMEN_HOLD_Y)),
        _planner_action("The Four Horsemen", "15 - Move leader to defense position",
                        lambda: BT.Move(Vec2f(HORSEMEN_HOLD_X, HORSEMEN_HOLD_Y),
                                        pause_on_combat=False, log=False)),
        _planner_action("The Four Horsemen", "16 - Hold defense until area clear",
                        lambda: BT.WaitForClearEnemiesInArea(
                            x=HORSEMEN_HOLD_X,
                            y=HORSEMEN_HOLD_Y,
                            radius=1500.0,
                            allowed_alive_enemies=0,
                            stable_clear_ms=8000,
                            keep_player_near_center=True,
                            center_tolerance=100.0,
                            log=False)),
        _planner_action("The Four Horsemen", "17A - Wait for quest 106 completed",
                        lambda: _wait_quest_completed(QUEST_FOUR_HORSEMEN, timeout_ms=360_000)),
        _planner_action("The Four Horsemen", "18 - Clear despawned target",
                        _horsemen_clear_stale_target),
        _planner_action("The Four Horsemen", "19 - Clear defense flags",
                        lambda: _action("4H clear defense flags", _horsemen_clear_flags)),
        _planner_action("The Four Horsemen", "2. - Recover 10 seconds",
                        lambda: BT.Wait(10_000)),
        _planner_action("The Four Horsemen", "21 - Return to Chaos Reaper",
                        lambda: BT.Move(Vec2f(11371, -17990), pause_on_combat=False, log=False)),
        _planner_action("The Four Horsemen", "22 - Claim local reward (0x806A07)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x806A07, multi_account=False, log=False)),
        _planner_action("The Four Horsemen", "23 - Restore following and looting",
                        lambda: _action("4H restore options", _horsemen_restore_policy)),
        _planner_action("The Four Horsemen", "24 - Record completion",
                        lambda: _record("The Four Horsemen")),

        # Source: Underworld.py Restore_Pools. One named Planner entry per
        # old Move.XY. Unlike Four Horsemen, this section has no quest dialog.
        _planner_action("Restore Pools", "01A - Restore following and looting",
                        lambda: _action("Restore follower following and looting", _horsemen_restore_policy)),
        _planner_action("Restore Pools", "01B - Blacklist Banished Dream Rider",
                        lambda: _blacklist("banished dream rider", True)),
        *_planner_vanquish_steps("Restore Pools", "02 - Route", POOLS_RESTORE_ROUTE),
        _planner_action("Restore Pools", "03 - Record completion",
                        lambda: _record("Restore Pools")),

        # Terrorweb Queen: original quest ID 107, accept dialog 0x806B01,
        # reward dialog 0x806B07, Reaper teleport dialog 0x8B.
        # Followers do NOT claim quests or rewards, per the latest user choice.
        _planner_action("Terrorweb Queen", "00 - Check Obsidian Guardian blacklist",
                        lambda: _action("Verify live Guardian blacklist", lambda: _uw_scan_blacklists(force=True))),
        _planner_action("Terrorweb Queen", "01 - Move to Pools Reaper (-6957, -19478)",
                        lambda: BT.VanquishNode(steps=[Vec2f(-6957, -19478)], name="Pools Reaper approach", pause_on_combat=True, log=False)),
        _planner_action("Terrorweb Queen", "02 - Accept quest 107 (0x806B01)",
                        lambda: _quest_npc(NPC_REAPER, 0x806B01, QUEST_TERRORWEB_QUEEN,
                                           "Accept Terrorweb Queen")),
        _planner_action("Terrorweb Queen", "03 - Approach Queen (-12432, -15874)",
                        lambda: BT.VanquishNode(steps=[Vec2f(-12432, -15874)], name="Terrorweb Queen fight", pause_on_combat=True, log=False)),
        _planner_action("Terrorweb Queen", "04 - Return to Pools Reaper (-6957, -19478)",
                        lambda: BT.VanquishNode(steps=[Vec2f(-6957, -19478)], name="Return to Pools Reaper", pause_on_combat=True, log=False)),
        _planner_action("Terrorweb Queen", "05 - Wait 10 seconds",
                        lambda: BT.Wait(10_000)),
        _planner_action("Terrorweb Queen", "06 - Claim leader reward (0x806B07)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x806B07, multi_account=False, log=False)),
        _planner_action("Terrorweb Queen", "07 - Wait 3 seconds",
                        lambda: BT.Wait(3_000)),
        _planner_action("Terrorweb Queen", "08 - Reaper teleport (0x8B)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x8B, multi_account=False, log=False)),
        _planner_action("Terrorweb Queen", "09 - Record completion",
                        lambda: _record("Terrorweb Queen")),

        # Restore Pit: preserve original waypoints exactly, including the
        # four-point bridge passage. Named bridge node can be restarted alone.
        *_planner_vanquish_steps("Restore Pit", "01 - First approach", PIT_RESTORE_ROUTE_INITIAL),
        _planner_action("Restore Pit", "02 - Remove Dream Rider blacklist",
                        lambda: _blacklist("banished dream rider", False)),
        *_planner_vanquish_steps("Restore Pit", "03 - Approach bridge", PIT_RESTORE_ROUTE_APPROACH),
        _planner_action("Restore Pit", "04 - Cross bridge (MoveDirect)",
                        lambda: BT.MoveDirect(
                            [Vec2f(x,y) for x,y in PIT_BRIDGE_PATH],
                            pause_on_combat=True,
                            log=False)),
        *_planner_vanquish_steps("Restore Pit", "05 - Final route", PIT_RESTORE_ROUTE_FINAL),
        _planner_action("Restore Pit", "06 - Wait 3 seconds",
                        lambda: BT.Wait(3_000)),
        _planner_action("Restore Pit", "07 - Record completion",
                        lambda: _record("Restore Pit")),

        # Imprisoned Spirits: configured party-slot teams, timed left/right phases,
        # temporary Chained Soul blacklist exception, teleport back to Chamber.
        _planner_action("Imprisoned Spirits", "01 - Approach staging (13212, 4978)",
                        lambda: BT.Move(Vec2f(13212, 4978), log=False)),
        _planner_action("Imprisoned Spirits", "02 - Assign left/right party-slot flags",
                        lambda: _action("Set original Imprisoned teams", _imprisoned_stage_flags)),
        _planner_action("Imprisoned Spirits", "03 - Approach Bone Pits Reaper (8692, 6292)",
                        lambda: BT.Move(Vec2f(8692, 6292), log=False)),
        _planner_action("Imprisoned Spirits", "04 - Reaper final approach (8598, 5885)",
                        lambda: BT.Move(Vec2f(8598, 5885), log=False)),
        _planner_action("Imprisoned Spirits", "05 - Accept quest 105 (0x806901)",
                        lambda: _quest_npc(NPC_REAPER, 0x806901, IMPRISONED_QUEST_ID, "Accept Imprisoned Spirits")),
        _planner_action("Imprisoned Spirits", "06 - Start timed event clock",
                        lambda: _action("Start Imprisoned clock", _imprisoned_start_timer)),
        _planner_action("Imprisoned Spirits", "07 - Move toward left side (13845, 6834)",
                        lambda: BT.Move(Vec2f(13845,6834), pause_on_combat=False, log=False)),
        _planner_action("Imprisoned Spirits", "08 - Wait for 28-second mark",
                        lambda: _imprisoned_wait_elapsed(28.0)),
        _planner_action("Imprisoned Spirits", "09 - Release left/right team flags",
                        lambda: _action("Release Imprisoned flags", _imprisoned_clear_flags)),
        _planner_action("Imprisoned Spirits", "10 - Move toward right side (12663, 2470)",
                        lambda: BT.Move(Vec2f(12663, 2470), pause_on_combat=False, log=False)),
        _planner_action("Imprisoned Spirits", "11 - Hold right side 40 seconds",
                        lambda: BT.Wait(40_000)),
        _planner_action("Imprisoned Spirits", "12 - Wait for 90-second mark",
                        lambda: _imprisoned_wait_elapsed(90.0)),
        _planner_action("Imprisoned Spirits", "13 - Allow Chained Soul targets",
                        lambda: _blacklist("chained soul", False)),
        _planner_action("Imprisoned Spirits", "14 - Move toward center (10437, 5005)",
                        lambda: BT.Move(Vec2f(10437, 5005), log=False)),
        _planner_action("Imprisoned Spirits", "14A - Unflag native heroes and HeroAI accounts",
                        lambda: BT.UnflagAllHeroes(log=False)),
        _planner_action("Imprisoned Spirits", "14B - Clear event flag cache",
                        lambda: _action("Clear Imprisoned flag cache", _imprisoned_clear_flags)),
        _planner_action("Imprisoned Spirits", "15 - Verify quest 105 completed",
                        lambda: _wait_quest_completed(IMPRISONED_QUEST_ID, timeout_ms=360_000)),
        _planner_action("Imprisoned Spirits", "16 - Re-blacklist Chained Souls",
                        lambda: _blacklist("chained soul", True)),
        _planner_action("Imprisoned Spirits", "17 - Restore party looting/following",
                        lambda: _action("Restore party options", _imprisoned_restore_policy)),
        _planner_action("Imprisoned Spirits", "18 - Return to Bone Pits Reaper (8692, 6292)",
                        lambda: BT.Move(Vec2f(8692, 6292), log=False)),
        _planner_action("Imprisoned Spirits", "19 - Teleport to Chamber (0x8D)",
                        lambda: BT.MoveAndDialogByModelID(
                            NPC_REAPER, dialog_id=0x8D, multi_account=False, log=False)),
        _planner_action("Imprisoned Spirits", "20 - Record completion",
                        lambda: _record("Imprisoned Spirits")),

        # Restore Vale - Escort of Souls (quest 108).
        _planner_action('Restore Vale', '01 - Travel to Reaper (-5806,12831)',
                        lambda: BT.Move(Vec2f(-5806,12831), log=False)),
        _planner_action('Restore Vale', '02 - Reaper dialog 0x806C03',
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER, dialog_id=0x806C03, log=False)),
        _planner_action('Restore Vale', '03 - Accept Escort of Souls (108)',
                        lambda: _quest_npc(NPC_REAPER,0x806C01,UW_QUEST_ESCORT,'Accept Escort of Souls')),
        *_uw_route('Restore Vale', ((-8660,5655),(-9431,1659),(-11123,2531),
                                     (-11926,1146),(-10691,98),(-15424,1319),(-13246,5110)), '04 - Travel'),
        _planner_action('Restore Vale','05 - Settle 3s',lambda: BT.Wait(3000)),
        _planner_action('Restore Vale','05A - Verify Escort of Souls (108) completed',
                        lambda: _wait_quest_completed(UW_QUEST_ESCORT, timeout_ms=180_000)),
        _planner_action('Restore Vale','06 - Record',lambda: _record('Restore Vale')),

        # Wrathful Spirits - first pass is pacifist around Tortured Spirits.
        _planner_action('Wrathful Spirits','01 - Approach Reaper (-13248.00, 5256.00)',
                        lambda: BT.Move(Vec2f(-13248.00, 5256.00),log=False)),
        _planner_action('Wrathful Spirits','02 - Reaper dialog 0x806E03',
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER,dialog_id=0x806E03,log=False)),
        _planner_action('Wrathful Spirits','03 - Accept quest 110',
                        lambda: _quest_npc(NPC_REAPER,0x806E01,UW_QUEST_WRATHFUL,'Accept Wrathful Spirits')),
        _planner_action('Wrathful Spirits','03A - Disable combat for pacifist approach',
                        lambda: _action('Wrathful pacifist combat',lambda: _uw_wrathful_pacifist(True))),
        _planner_action('Wrathful Spirits','04 - Blacklist tortured spirit',
                        lambda: _blacklist('tortured spirit',True)),
        _planner_action('Wrathful Spirits','05 - Disable followers during first approach',
                        lambda: _action('Disable following',lambda: _uw_set_follow_policy(False))),
        _planner_action('Wrathful Spirits','06 - Cross pacifist part (-13422,973)',
                        lambda: BT.Move(Vec2f(-13422,973),pause_on_combat=False,log=False)),
        _planner_action('Wrathful Spirits','06A - Re-enable combat',
                        lambda: _action('Wrathful restore combat',lambda: _uw_wrathful_pacifist(False))),
        _planner_action('Wrathful Spirits','07 - Restore following',
                        lambda: _action('Restore following',lambda: _uw_set_follow_policy(True))),
        _planner_action('Wrathful Spirits','08 - Unblacklist tortured spirit',
                        lambda: _blacklist('tortured spirit',False)),
        *_uw_route('Wrathful Spirits', ((-13791,1642),(-12889,963),(-11445,1154),
            (-10554,1695),(-9481,963),(-9949,177),(-11498,-173),(-12677,-205),
            (-13622,336),(-12974,4116),(-14184,7279),(-15055,3755),(-13409,4933)), '09 - Loop'),
        _planner_action('Wrathful Spirits','10 - Reaper approach (-13248.00, 5256.00)',
                        lambda: BT.Move(Vec2f(-13248.00, 5256.00),log=False)),
        _planner_action('Wrathful Spirits','11 - Verify quest 110 completed',
                        lambda: _wait_quest_completed(UW_QUEST_WRATHFUL,timeout_ms=120_000)),
        _planner_action('Wrathful Spirits','12 - Claim reward leader 0x806E07',
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER,dialog_id=0x806E07,log=False)),
        _planner_action('Wrathful Spirits','13 - Teleport Chamber 0x8D',
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER,dialog_id=0x8D,log=False)),
        _planner_action('Wrathful Spirits','14 - Settle 3s',lambda: BT.Wait(3000)),
        _planner_action('Wrathful Spirits','15 - Record',lambda: _record('Wrathful Spirits')),

        # Unwanted Guests: original six-Keeper route and target cadence.
        # The original script leaves the party at the first staging point while
        # the leader accepts the quest at the Reaper. Unlike the legacy CB
        # CLOSE_TO_AGGRO mode (a no-op under HeroAI), explicitly protect the
        # stationary party using BT's shared hero/follower flags and keep Combat on.
        _planner_action('Unwanted Guests','01 - Blacklist Obsidian Behemoth',
                        lambda: _blacklist('obsidian behemoth',True)),
        _planner_action('Unwanted Guests','02 - Stage party near Keeper 1 (-2965,10260)',
                        lambda: BT.Move(Vec2f(-2965,10260), log=False)),
        _planner_action('Unwanted Guests','03 - Wait for party (5s)',lambda: BT.Wait(5000)),
        _planner_action('Unwanted Guests','04 - Enable combat for followers',
                        lambda: _action('Enable HeroAI combat',lambda: _uw_set_combat_policy(True))),
        _planner_action('Unwanted Guests','04A - Flag ALL secondary members at Keeper 1',
                        lambda: BT.FlagAllHeroes(x=-2965,y=10260)),
        _planner_action('Unwanted Guests','04B - Disable follower following',
                        lambda: _action('Hold follower position',lambda: _uw_set_follow_policy(False))),
        _planner_action('Unwanted Guests','05 - Leader goes to Reaper (-5806,12831)',
                        lambda: BT.Move(Vec2f(-5806,12831),log=False)),
        _planner_action('Unwanted Guests','06 - Accept quest 103',
                        lambda: _quest_npc(NPC_REAPER,0x806701,UW_QUEST_UNWANTED,'Accept Unwanted Guests')),
        # The original issues THREE focus commands for Keeper 1, with 500ms
        # between calls. This is kept separate from the fixed 20s defense hold.
        _planner_action('Unwanted Guests','07A - Focus Keeper 1 (first)',
                        lambda: _action('Focus Keeper 1 first',_uw_focus_keeper)),
        _planner_action('Unwanted Guests','07B - Wait 0.5s',lambda: BT.Wait(500)),
        _planner_action('Unwanted Guests','07C - Focus Keeper 1 (second)',
                        lambda: _action('Focus Keeper 1 second',_uw_focus_keeper)),
        _planner_action('Unwanted Guests','07D - Wait 0.5s',lambda: BT.Wait(500)),
        _planner_action('Unwanted Guests','07E - Focus Keeper 1 (third)',
                        lambda: _action('Focus Keeper 1 third',_uw_focus_keeper)),
        _planner_action('Unwanted Guests','07F - Hold Keeper 1 defense 20s',lambda: BT.Wait(20_000)),
        _planner_action('Unwanted Guests','08A - Clear initial party defense flags',
                        lambda: BT.UnflagAllHeroes()),
        _planner_action('Unwanted Guests','08B - Restore follower following',
                        lambda: _action('Restore follower following',lambda: _uw_set_follow_policy(True))),
        # Original teleports from the Reaper to Vale before Keeper 2.
        _planner_action('Unwanted Guests','09 - Teleport Vale 0x91',
                lambda: BT.MoveAndDialogByModelID(NPC_REAPER,dialog_id=0x91,log=False)),
        *_keeper_approach_steps(2, ((-12953,750),(-7648,6739))),
        _planner_action('Unwanted Guests','10 - Keeper 2 depart (-7589,6801)',
                        lambda: BT.Move(Vec2f(-7589,6801),log=False)),
        *_keeper_approach_steps(3, ((-4095,12964),)),
        _planner_action('Unwanted Guests','11 - Keeper 3 depart (-647,13356)',
                        lambda: BT.Move(Vec2f(-647,13356),log=False)),
        *_keeper_approach_steps(4, ((1098,12215),)),
        _planner_action('Unwanted Guests','12 - Keeper 4 depart (3113,9503)',
                        lambda: BT.Move(Vec2f(3113,9503),log=False)),
        *_keeper_approach_steps(5, ((1586,10362),)),
        _planner_action('Unwanted Guests','13 - Keeper 5 depart (367,7214)',
                        lambda: BT.Move(Vec2f(367,7214),log=False)),
        *_keeper_approach_steps(6, ((-3125,916),(-597,-537),(-344,2155))),
        _planner_action('Unwanted Guests','14 - Keeper 6 depart (1256,4623)',
                        lambda: BT.Move(Vec2f(1256,4623),log=False)),
        # The original records here without checking the quest. In BT, protect
        # downstream Restore Wastes from silent partial completion.
        _planner_action('Unwanted Guests','14A - Verify quest 103 completed',
                        lambda: _wait_quest_completed(UW_QUEST_UNWANTED, timeout_ms=120_000)),
        _planner_action('Unwanted Guests','15 - Remove Behemoth blacklist',
                        lambda: _blacklist('obsidian behemoth',False)),
        _planner_action('Unwanted Guests','16 - Record',lambda: _record('Unwanted Guests')),

        *_uw_route('Restore Wastes', ((3891,7572),(4106,16031),(2486,21723),
             (-1452,21202),(542,18310)), '01 - Travel'),
        _planner_action('Restore Wastes','02 - Settle 3s',lambda: BT.Wait(3000)),
        _planner_action('Restore Wastes','03 - Record',lambda: _record('Restore Wastes')),

        # Servants of Grenth: spread 7 secondary members using their actual
        # roster positions, not BT.FlagHero's mixed hero/player numbering.
        _planner_action('Servants of Grenth','01 - Staging (2700,19952)',
                        lambda: BT.Move(Vec2f(2700,19952),log=False)),
        _planner_action('Servants of Grenth','02 - Spread defense flags (all 7 slots)',
                        lambda: _action('Spread Servants flags',_uw_set_servants_flags)),
        _planner_action('Servants of Grenth','03 - Leader approaches Reaper (554,18384)',
                        lambda: BT.Move(Vec2f(554,18384),log=False)),
        _planner_action('Servants of Grenth','04 - Accept quest 102',
                        lambda: _quest_npc(NPC_REAPER,0x806601,UW_QUEST_SERVANTS,'Accept Servants of Grenth')),
        _planner_action('Servants of Grenth','05 - Return to defense (2700,19952)',
                        lambda: BT.Move(Vec2f(2700,19952),log=False)),
        # Stop the policy and clear ALL flags in one action, before the next tick.
        _planner_action('Servants of Grenth','06A - Clear native hero and HeroAI flags',
                        lambda: _action('Clear Servants flags',_uw_clear_servants)),
        _planner_action('Servants of Grenth','07 - Wait quest 102 completed',
                        lambda: _wait_quest_completed(UW_QUEST_SERVANTS,timeout_ms=360_000)),
        _planner_action('Servants of Grenth','08 - Reward settle 30 seconds',
                        lambda: BT.Wait(30_000)),
        _planner_action('Servants of Grenth','09 - Reaper approach (554,18384)',
                        lambda: BT.Move(Vec2f(554,18384),log=False)),
        _planner_action('Servants of Grenth','10 - Claim reward leader 0x806607',
                        lambda: BT.MoveAndDialogByModelID(NPC_REAPER,dialog_id=0x806607,log=False)),
        _planner_action('Servants of Grenth','11 - Record',lambda: _record('Servants of Grenth')),

        # Dhuum - the last stage needs explicit configuration and live validation.
        _planner_action('Dhuum','01 - Verify sacrifice configuration',
                        lambda: _action('Check Dhuum config',_dhuum_validate_party)),
        _planner_action('Dhuum','02 - Follow King Frozenwind to destination',
                        lambda: _uw_follow_king()),
        _planner_action('Dhuum','03 - Move to King destination (-11278,17297)',
                        lambda: BT.Move(Vec2f(-11278,17297),log=False)),
        _planner_action('Dhuum','04 - Wait King in interact range',
                        lambda: _wait_npc_near(UW_KING_ID,1100.,180.,'Wait King Frozenwind')),
        _planner_action('Dhuum','05 - King settle 10 seconds',lambda: BT.Wait(10_000)),
        _planner_action('Dhuum','05A - Hold Dhuum Helper on sacrifice followers',
                        _dhuum_hold_sacrifice_helpers),
        _planner_action('Dhuum','06 - Accept Nightmare Cometh (1129)',
                        lambda: _quest_npc(UW_KING_ID,0x846901,UW_QUEST_NIGHTMARE,'Accept Nightmare Cometh')),
        _planner_action('Dhuum','07 - Begin encounter (combat ON, no Spirit threshold)',
                        lambda: _action('Begin Dhuum fight',_dhuum_start_fight)),
        _planner_action('Dhuum','07B - Equip sacrifice armor profiles where configured',
                        lambda: _action('Equip sacrifice armor', lambda: _dhuum_switch_armor_profile('sacrifice'))),
        _planner_action('Dhuum','08 - Flag sacrifices only (survivors free)',
                        lambda: _action('Flag Dhuum groups',_dhuum_flag_groups)),
        _planner_action('Dhuum','09A - Snapshot rare weapon inventory before chest',
                        lambda: _uw_rare_inventory_node(after_chest=False)),
        _planner_action('Dhuum','10 - Move into Dhuum fight (-14007,17287)',
                        lambda: BT.Move(Vec2f(-14007,17287),pause_on_combat=False,log=False)),
        _planner_action('Dhuum','12 - Wait for Underworld chest',
                        lambda: _wait_until('Dhuum chest appears',lambda: _dhuum_chest_id()>0,1200.)),
        _planner_action('Dhuum','13 - Record full UW completion',lambda: _record('Dhuum')),
        # Disable the per-frame Dhuum flag policy BEFORE issuing the native unflag.
        _planner_action('Dhuum','14 - Full deflag, enable follow/combat and auto-loot',
                        lambda: _action('Restore Dhuum party policy', _dhuum_finish)),
        _planner_action('Dhuum','15 - Disable Dhuum Helper after fight', _dhuum_disable_helper),
        _planner_action('Dhuum','16 - Restore normal armor profiles where configured',
                        lambda: _action('Restore normal armor', lambda: _dhuum_switch_armor_profile('normal'))),
        _planner_action('Dhuum','17 - Open UW chest via multibox interaction',_dhuum_chest_interaction),
        _planner_action('Dhuum','18 - Loot sweep A (-14324,17549)',
                        lambda: BT.Move(Vec2f(-14324,17549),log=False)),
        _planner_action('Dhuum','19 - Loot sweep B (-14243,17017)',
                        lambda: BT.Move(Vec2f(-14243,17017),log=False)),
        _planner_action('Dhuum','20 - Quest completion leader 0x846907',
                        lambda: BT.MoveAndDialogByModelID(UW_KING_ID,dialog_id=0x846907,log=False)),
        _planner_action('Dhuum','21 - Record rare chest drops across accounts',
                        lambda: _uw_rare_inventory_node(after_chest=True)),
        _planner_action('Dhuum','22 - Resign party back to UW entry outpost',_dhuum_resign_to_next_run),

    ]


def _configure(tree: BottingTree) -> None:
    tree.Config.ConfigureUpkeep(
        looting_enabled=True,
        # Inventory is checked in the preparation Planner only. Never enable
        # the Core automatic handler: it may resign mid-Underworld on low space.
        auto_inventory_handler_enabled=False,
        consumable_upkeeps=_enabled_upkeeps(),
        prefer_heroes_trifecta=_prefer_heroes_trifecta,
        enable_party_wipe_recovery=False,
        heroai_state_logging=False,
    )
    tree.EnsureSummoningStonePartyService(
        enabled=lambda: _use_summoning_stone and not _dhuum_chest_detected and Map.GetMapID()==UW_MAP_ID,
        map_ids=(UW_MAP_ID,),
        initial_grace_ms=2_000,
        attempt_interval_ms=5_000,
        retry_cycle_delay_ms=15_000,
        log=True,
    )


def ensure_botting_tree() -> BottingTree:
    global botting_tree
    _load_settings()
    if botting_tree is None:
        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=get_execution_steps(),
            routine_name="MultiAccountSequence",
            repeat=False,
            multi_account=True,
            isolation_enabled=False,
            configure_fn=_configure,
            pause_planner_on_combat=True,
            pause_planner_on_looting=True,
        )
        _sync_upkeeps(force=True)
    return botting_tree


def tooltip() -> None:
    """Detailed module overview and author credits."""
    PyImGui.set_next_window_size((600, 0))
    PyImGui.begin_tooltip()

    title_color = Color(255, 200, 100, 255)
    ImGui.image(MODULE_ICON, (32, 32))
    PyImGui.same_line(0, 10)
    ImGui.push_font("Regular", 20)
    ImGui.text_aligned(
        MODULE_NAME,
        alignment=Alignment.MidLeft,
        color=title_color.color_tuple,
        height=32,
    )
    ImGui.pop_font()

    PyImGui.spacing()
    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    PyImGui.text_wrapped('A multibox BottingTree expedition through the Underworld, from the first chamber to the final confrontation with Dhuum. Coordinates party movement, Reaper quests, difficult encounters and the final reward chest through a selectable, step-by-step Planner.')
    PyImGui.spacing()

    PyImGui.text_colored("Features:", title_color.to_tuple_normalized())
    PyImGui.bullet_text('Planner checkpoints cover the Underworld itinerary, including Chamber, Mountains, Planes and the major Reaper quests.')
    PyImGui.bullet_text('Coordinates multibox party progression with quest dialogs, target filters and encounter-specific combat policies.')
    PyImGui.bullet_text('Includes dedicated party assignments for Imprisoned Spirits and the Four Horsemen encounter.')
    PyImGui.bullet_text('Dhuum preparation supports designated sacrifice accounts, two recorded armor sets and post-sacrifice restoration.')
    PyImGui.bullet_text('Configurable entry outposts, Normal/Hard Mode, consets, PCons, morale items and summoning stones.')
    PyImGui.bullet_text('Provides multibox inventory maintenance, per-item restock targets and Underworld entry scroll handling.')
    PyImGui.bullet_text('Tracks quest and run timings, chest rewards and rare drops by account.')
    PyImGui.spacing()

    PyImGui.text_colored("Credits:", title_color.to_tuple_normalized())
    PyImGui.bullet_text('Underworld BottingTree implementation and multibox encounter logic: Sky.')
    PyImGui.bullet_text('Built on Py4GW and the BottingTree framework by Apo and contributors.')

    PyImGui.end_tooltip()



def main() -> None:
    global initialized
    if not initialized:
        _dhuum_settings_load()
        ensure_botting_tree()
        initialized = True
    tree = ensure_botting_tree()
    _dhuum_chest_stop_services_tick()
    _sync_upkeeps()
    _stats().start_if_necessary()
    if _horsemen_policy is not None:
        if Map.IsMapReady() and Map.IsOutpost():
            _horsemen_restore_policy()
        else:
            _horsemen_apply_policy()
    _recover_after_uw_outpost(tree)
    _imprisoned_dead_member_deflag_tick()
    if _imprisoned_runtime_active:
        if Map.IsMapReady() and Map.IsOutpost():
            _imprisoned_restore_policy()
        else:
            _imprisoned_apply_policy()
    if Map.IsMapReady() and Map.IsOutpost():
        if _servants_policy_active: _uw_clear_servants()
        if _uw_pacifist_active: _uw_wrathful_pacifist(False)
        if _dhuum_ready: _dhuum_finish()
    _uw_scan_blacklists()
    _uw_servants_tick()
    _uw_wrathful_tick()
    _dhuum_tick()
    tree.tick()
    _horsemen_reaper_heal_tick(tree)
    _draw_uw_armor_prep_popup()
    _stats().watch_planner(tree)
    _tick_direct_pcon_upkeep()
    tree.UI.draw_window(icon_path=MODULE_ICON, iconwidth=80, main_child_dimensions=(550, 380), extra_tabs=[
        ("Party", _party_config.draw_tab),
        ("Config", _draw_run_config),
        ("Restock", _draw_restock_config),
        ("Imprisoned Spirits", _draw_imprisoned_config),
        ("Statistics", _draw_statistics),
        ("Dhuum", _draw_dhuum_config),
    ])


if __name__ == "__main__":
    main()
