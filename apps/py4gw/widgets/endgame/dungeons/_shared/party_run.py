"""Steps shared by the two older dungeon bots, `bogroot_growths/botting` and `shards_of_orr/botting`.

New dungeon bots use `multibox_run.py` and `steps.py` instead.
"""

from __future__ import annotations

import time
from typing import Generator

import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


def count_model_in_inventory(model_id: int) -> int:
    bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
    item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
    count = 0
    for item_id in item_array:
        if int(GLOBAL_CACHE.Item.GetModelID(item_id)) == int(model_id):
            count += max(1, int(GLOBAL_CACHE.Item.Properties.GetQuantity(item_id)))
    return count


def get_leftover_material_item_ids(batch_size: int = 10) -> list[int]:
    """Return item IDs of common (non-rare) material stacks with quantity < batch_size."""
    bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
    item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
    leftovers: list[int] = []
    for item_id in item_array:
        if not GLOBAL_CACHE.Item.Type.IsMaterial(item_id):
            continue
        if GLOBAL_CACHE.Item.Type.IsRareMaterial(item_id):
            continue
        qty = int(GLOBAL_CACHE.Item.Properties.GetQuantity(item_id))
        if 0 < qty < batch_size:
            leftovers.append(int(item_id))
    return leftovers


def disable_widgets_on_alts_only(widget_names: tuple[str, ...]) -> Generator:
    if not widget_names:
        yield
        return

    my_email = Player.GetAccountEmail()
    for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
        account_email = str(getattr(account, "AccountEmail", "") or "")
        if not account_email or account_email == my_email:
            continue
        for widget_name in widget_names:
            GLOBAL_CACHE.ShMem.SendMessage(
                my_email,
                account_email,
                SharedCommandType.DisableWidget,
                (0, 0, 0, 0),
                (widget_name, "", "", ""),
            )
    yield from Routines.Yield.wait(500)


def get_material_item_ids_by_models(selected_models: set[int]) -> list[int]:
    bag_list = GLOBAL_CACHE.ItemArray.CreateBagList(1, 2, 3, 4)
    item_array = GLOBAL_CACHE.ItemArray.GetItemArray(bag_list)
    result: list[int] = []
    for item_id in item_array:
        if not GLOBAL_CACHE.Item.Type.IsMaterial(item_id):
            continue
        if GLOBAL_CACHE.Item.Type.IsRareMaterial(item_id):
            continue
        model_id = int(GLOBAL_CACHE.Item.GetModelID(item_id))
        if model_id in selected_models:
            result.append(int(item_id))
    return result


def move_to(x: float, y: float, tolerance: float = 180.0, max_tries: int = 60):
    Player.Move(x, y)

    for _ in range(max_tries):
        px, py = Player.GetXY()
        dist = Utils.Distance((px, py), (x, y))

        if dist <= tolerance:
            return True

        yield from Routines.Yield.wait(100)

    return False


def wait_for_map(map_name: str, max_tries: int = 120):
    for _ in range(max_tries):
        if Map.GetMapName() == map_name:
            return True
        yield from Routines.Yield.wait(500)
    return False


def find_nearest_npc_by_name(name_fragment: str, max_dist: float = 2000.0) -> int:
    """Find nearest NPC whose name contains name_fragment."""
    player_pos = Player.GetXY()

    npcs = AgentArray.GetNPCMinipetArray()
    npcs = AgentArray.Filter.ByDistance(npcs, player_pos, max_dist)
    npcs = AgentArray.Sort.ByDistance(npcs, player_pos)

    for npc_id in npcs:
        npc_id = int(npc_id)

        try:
            npc_name = Agent.GetNameByID(npc_id)
        except Exception:
            continue

        if name_fragment.lower() in npc_name.lower():
            return npc_id

    return 0


def drop_bundle_safe(times: int = 2, delay_ms: int = 250) -> Generator:
    for _ in range(times):
        yield from Routines.Yield.Keybinds.DropBundle()
        yield from Routines.Yield.wait(delay_ms)
    yield


def toggle_wait_for_party(enabled: bool) -> Generator:
    yield


def command_type_routine_in_message_is_active(account_email, shared_command_type):
    """Checks if a multibox command is active for an account"""
    index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(account_email)
    if index == -1 or message is None:
        return False
    if message.Command != shared_command_type:
        return False
    return True


def TargetNearestNPC():
    npc_array = AgentArray.GetNPCMinipetArray()
    npc_array = AgentArray.Filter.ByDistance(npc_array,Player.GetXY(), 200)
    npc_array = AgentArray.Sort.ByDistance(npc_array, Player.GetXY())
    if len(npc_array) > 0:
        Player.ChangeTarget(npc_array[0])


def UseSummons():
    """
    Uses:
    - Summons (model ID 30209)
    - Legionnary Summoning Crystal (model ID 37810)
    - Mysterious 31155
    """

    summons = [
        ("Summons", 30209),
        ("Legionnary Crystal", 37810),
        ("Mysterious", 31155),
    ]

    for name, model_id in summons:
        ConsoleLog("UseSummons", f"Searching for {name}...", log=True)

        item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)

        if item_id:
            ConsoleLog("UseSummons", f"{name} found (item_id: {item_id}), using...", log=True)
            GLOBAL_CACHE.Inventory.UseItem(item_id)
            yield from Routines.Yield.wait(1000)
            ConsoleLog("UseSummons", f"{name} used!", log=True)
        else:
            ConsoleLog("UseSummons", f"{name} not found in inventory", log=True)

    yield


def step_anchor() -> Generator:
    yield


def summon_and_invite_party(bot: Botting, settle_ms: int = 1000) -> Generator:
    """Summon all alts to the leader's current map+district, then invite with retries.

    settle_ms -- extra wait after all alts have arrived before sending invites.
                 Use a larger value (e.g. 2500) after a Guild Hall merchant run
                 to give accounts more time to fully settle.
    """
    _my_email = Player.GetAccountEmail()
    _live_map = int(Map.GetMapID())

    # --- Wait for the leader's own ShMem to reflect the live map ---
    # Required so the district/region/language comparison below is valid.
    _ld_deadline = time.time() + 15.0
    while time.time() < _ld_deadline:
        _ld = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(_my_email)
        if _ld and int(_ld.AgentData.Map.MapID) == _live_map:
            break
        yield from Routines.Yield.wait(250)
    else:
        ConsoleLog(bot.config.bot_name, "[Party] Leader ShMem did not update in time — proceeding anyway", PySystem.Console.MessageType.Warning)

    _ld = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(_my_email)
    if not _ld:
        ConsoleLog(bot.config.bot_name, "[Party] Could not read leader ShMem — skipping invite", PySystem.Console.MessageType.Warning)
        yield
        return

    # --- Snapshot alt count BEFORE dispatching travel commands ---
    # GetAllAccountData() shrinks while alts are mid-travel (they temporarily
    # drop out of ShMem during map transitions). A fixed denominator prevents
    # the arrival check from satisfying itself prematurely.
    _expected_alt_count = len([
        acc for acc in GLOBAL_CACHE.ShMem.GetAllAccountData()
        if acc.AccountEmail != _my_email
    ])
    _expected_size = _expected_alt_count + 1  # leader + all alts

    ConsoleLog(bot.config.bot_name, f"[Party] Summoning {_expected_alt_count} alt(s) to current map")
    yield from bot.Multibox._helpers.Multibox._summon_all_accounts()

    # --- Wait until every alt's ShMem shows the same MapID+Region+Language+District ---
    # All four fields are required: Europe-Spanish-District1 and Europe-German-District1
    # share a MapID but are completely different zone instances.
    _arrival_deadline = time.time() + 90.0
    ConsoleLog(bot.config.bot_name, f"[Party] Waiting for {_expected_alt_count} alt(s) to arrive on map {_live_map} "
                         f"(region={_ld.AgentData.Map.Region} language={_ld.AgentData.Map.Language} district={_ld.AgentData.Map.District})")
    while time.time() < _arrival_deadline:
        _accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
        _arrived  = sum(
            1 for acc in _accounts
            if (acc.AccountEmail != _my_email                              and
                int(acc.AgentData.Map.MapID) == _live_map                  and
                acc.AgentData.Map.Region     == _ld.AgentData.Map.Region   and
                acc.AgentData.Map.Language   == _ld.AgentData.Map.Language and
                acc.AgentData.Map.District   == _ld.AgentData.Map.District)
        )
        if _arrived >= _expected_alt_count:
            ConsoleLog(bot.config.bot_name, f"[Party] All {_expected_alt_count} alt(s) on correct district — settling")
            break
        ConsoleLog(bot.config.bot_name, f"[Party] {_arrived}/{_expected_alt_count} alts on correct district — waiting")
        yield from Routines.Yield.wait(1000)
    else:
        _accounts = GLOBAL_CACHE.ShMem.GetAllAccountData()
        _arrived  = sum(
            1 for acc in _accounts
            if (acc.AccountEmail != _my_email                              and
                int(acc.AgentData.Map.MapID) == _live_map                  and
                acc.AgentData.Map.Region     == _ld.AgentData.Map.Region   and
                acc.AgentData.Map.Language   == _ld.AgentData.Map.Language and
                acc.AgentData.Map.District   == _ld.AgentData.Map.District)
        )
        ConsoleLog(bot.config.bot_name, f"[Party] Arrival timeout — {_arrived}/{_expected_alt_count} on correct district. Proceeding.", PySystem.Console.MessageType.Warning)

    yield from Routines.Yield.wait(settle_ms)

    # --- Invite with retries ---
    # The framework method handles per-account matching (MapID+Region+Language+District+PartyID)
    # and profession-priority ordering.
    for _attempt in range(3):
        ConsoleLog(bot.config.bot_name, f"[Party] Sending invites (attempt {_attempt + 1})")
        yield from bot.Multibox._helpers.Multibox._invite_all_accounts()

        _party_deadline = time.time() + 10.0
        while time.time() < _party_deadline:
            if Party.GetPartySize() >= _expected_size:
                break
            yield from Routines.Yield.wait(500)

        _actual = Party.GetPartySize()
        if _actual >= _expected_size:
            ConsoleLog(bot.config.bot_name, f"[Party] Party full ({_actual}/{_expected_size}) after attempt {_attempt + 1}", log=True)
            yield
            return

        ConsoleLog(bot.config.bot_name, f"[Party] Party incomplete ({_actual}/{_expected_size}) — retrying", PySystem.Console.MessageType.Warning)
        yield from Routines.Yield.wait(1500)

    _actual = Party.GetPartySize()
    ConsoleLog(bot.config.bot_name, f"[Party] Still incomplete after 3 attempts ({_actual}/{_expected_size}) — proceeding", PySystem.Console.MessageType.Warning)
    yield
