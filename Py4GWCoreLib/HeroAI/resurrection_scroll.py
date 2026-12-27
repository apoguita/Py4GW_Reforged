import time

import Py4GW
import PyImGui

from .settings import Settings
from .types import SkillNature
from typing import NamedTuple

from Py4GWCoreLib import Agent
from Py4GWCoreLib import AgentArray
from Py4GWCoreLib import GLOBAL_CACHE
from Py4GWCoreLib import ImGui
from Py4GWCoreLib import Map
from Py4GWCoreLib import Party
from Py4GWCoreLib import ModelID
from Py4GWCoreLib import Player
from Py4GWCoreLib import Range
from Py4GWCoreLib import Routines
from Py4GWCoreLib import SharedCommandType
from Py4GWCoreLib import Skill
from Py4GWCoreLib import SkillBar
from Py4GWCoreLib import SpiritModelID
from Py4GWCoreLib import ThrottledTimer
from Py4GWCoreLib import Timer
from Py4GWCoreLib.GlobalCache.SharedMemory import AccountStruct
from Py4GWCoreLib.GlobalCache.WhiteboardLocks import claim_resurrection_target
from Py4GWCoreLib.GlobalCache.WhiteboardLocks import publish_resurrection_scroll_state
from Py4GWCoreLib.GlobalCache.WhiteboardLocks import read_resurrection_scroll_states
from Py4GWCoreLib.ImGui_src.IconsFontAwesome5 import IconsFontAwesome5
from Py4GWCoreLib.py4gwcorelib_src.Console import Console
from Py4GWCoreLib.py4gwcorelib_src.Console import ConsoleLog
from Py4GWCoreLib.routines_src.behaviourtrees_src.botting_multibox import account_map_tuple

MODULE_NAME = "HeroAI Resurrection Scroll"

_SCROLL_MODEL_ID = ModelID.Scroll_Of_Resurrection.value
_CHECK_INTERVAL_MS = 1500
_USE_COOLDOWN_MS = 8000
_AFTERCAST_MS = 500
_CACHE_DELAY_MS = 8000

_BROADCAST_INTERVAL_MS = 1000

# SetResurrectionScroll message payload (leader -> account command):
#   Params = (enabled, skip_if_res_available, field_mask, 0)
#   field_mask selects which fields to apply; 0 = legacy payload (enabled only, from Params[0]).
_MSG_FIELD_ENABLED = 1
_MSG_FIELD_SKIP = 2

_settings = Settings()
_check_timer = ThrottledTimer(_CHECK_INTERVAL_MS)
_broadcast_timer = ThrottledTimer(_BROADCAST_INTERVAL_MS)
_cooldown_timer = Timer()
_cooldown_timer.Start()
_aftercast_timer = Timer()
_aftercast_timer.Start()
_explorable_entry_timer = Timer()

_status_text = ""
# (agent_id, name, first res skill name, every res skill id on the bar)
_res_cache: list[tuple[int, str, str, tuple[int, ...]]] = []
# Res skill holders only a bot lease counts: this client's heroes.
_lease_res_cache: list[tuple[int, str, str, tuple[int, ...]]] = []
_cache_built = False
_last_was_explorable = False
_on_cooldown = False
# The set of dead allies being waited on, and since when (for WaitSeconds).
_dead_signature: tuple[int, ...] = ()
_dead_since = 0.0

# Bot lease: a running bot may ask, for as long as it keeps renewing the lease, for the
# "skip if a res skill is available" check (its own heroes and GwAu3's res skill ids
# included) and for the scroll to wait while enemies are near. Runtime only: never written
# to the account's settings, and it lapses on its own once the bot stops renewing it.
_lease_until = 0.0
_lease_skip_if_res_available = False
_lease_enemies_within = 0.0
_lease_enemy_limit = 1


def lease_bot_policy(
    *,
    skip_if_res_available: bool = True,
    enemies_within: float = 0.0,
    enemy_limit: int = 1,
    lease_ms: int = 5000,
) -> None:
    """Apply a bot's scroll policy on this client for the next lease_ms.

    skip_if_res_available forces the "skip if a res skill is available" check on
    (False leaves the account setting in charge) and, while the lease holds, also
    counts this client's heroes. enemies_within > 0 holds
    the scroll while enemy_limit or more living enemies are within that range of the
    player (1: any enemy).
    """
    global _lease_until, _lease_skip_if_res_available, _lease_enemies_within, _lease_enemy_limit
    _lease_until = time.monotonic() + max(0, int(lease_ms)) / 1000.0
    _lease_skip_if_res_available = bool(skip_if_res_available)
    _lease_enemies_within = max(0.0, float(enemies_within))
    _lease_enemy_limit = max(1, int(enemy_limit))


def _lease_active() -> bool:
    return time.monotonic() < _lease_until


def _get_same_party_accounts() -> list[AccountStruct]:
    """Live player accounts in this *actual party*, never all clients in shared memory.

    A missing PartyID does not authorize broadcasting to unrelated instances:
    use the in-game party login roster when available, otherwise fall back to self.
    Both the local player and followers must be on the same map instance.
    """
    self_email = str(Player.GetAccountEmail() or "").strip()
    if not self_email:
        return []

    self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(self_email)
    try:
        if not Map.IsMapReady() or not Party.IsPartyLoaded():
            return [self_account] if self_account is not None else []
        party_id = int(Party.GetPartyID() or 0)
        party_login_numbers = {
            int(getattr(player, "login_number", 0) or 0)
            for player in (Party.GetPlayers() or [])
        }
        party_login_numbers.discard(0)
        local_map = (
            int(Map.GetMapID() or 0),
            int(Map.GetRegion()[0] or 0),
            int(Map.GetDistrict() or 0),
            int(Map.GetLanguage()[0] or 0),
        )
    except Exception:
        return [self_account] if self_account is not None else []

    if local_map[0] <= 0 or (party_id <= 0 and not party_login_numbers):
        return [self_account] if self_account is not None else []

    active_accounts = GLOBAL_CACHE.ShMem.GetAllAccountData(
        sort_results=False, include_isolated=True,
    )

    accounts: list[AccountStruct] = []
    seen: set[str] = set()
    for account in active_accounts or []:
        email = str(getattr(account, "AccountEmail", "") or "").strip()
        if not email or email in seen or not bool(getattr(account, "IsSlotActive", False)):
            continue
        account_party_id = int(getattr(getattr(account, "AgentPartyData", None), "PartyID", 0) or 0)
        if party_id > 0 and account_party_id != party_id:
            continue
        data = getattr(account, "AgentData", None)
        account_login = int(getattr(data, "LoginNumber", 0) or 0)
        if party_login_numbers and account_login not in party_login_numbers and email != self_email:
            continue
        if account_map_tuple(account) != local_map:
            continue
        accounts.append(account)
        seen.add(email)

    # A temporary ShMem slot mismatch must not prevent the local UI from working.
    if self_email not in seen and self_account is not None:
        accounts.append(self_account)

    return sorted(
        accounts,
        key=lambda account: (
            int(getattr(getattr(account, "AgentPartyData", None), "PartyPosition", 9999) or 9999),
            str(getattr(account, "AccountEmail", "") or ""),
        ),
    )


def _is_res_skill(skill_id: int) -> bool:
    """A resurrection skill as HeroAI's skill data marks it, the same data its combat uses."""
    from .combat import custom_skill_data_handler

    if not 0 < skill_id < custom_skill_data_handler.MaxSkillData:
        return False
    return custom_skill_data_handler.get_skill(skill_id).Nature == SkillNature.Resurrection.value


def _res_skill_ids(skill_ids: list[int]) -> tuple[int, ...]:
    """Every res skill id on a bar, in bar order."""
    return tuple(skill_id for skill_id in skill_ids if _is_res_skill(skill_id))


def _find_res_skill(skill_ids: list[int]) -> str | None:
    """The name of the first res skill on a bar, or None."""
    res_ids = _res_skill_ids(skill_ids)
    return Skill.GetNameFromWiki(res_ids[0]) if res_ids else None


def _cache_holder(agent_id: int, name: str, skill_ids: list[int]) -> None:
    res_ids = _res_skill_ids(skill_ids)
    if res_ids:
        _res_cache.append((agent_id, name, Skill.GetNameFromWiki(res_ids[0]), res_ids))


def _build_res_cache() -> None:
    global _res_cache, _lease_res_cache, _cache_built
    _res_cache = []
    _lease_res_cache = []

    player_id = Player.GetAgentID()
    if player_id != 0:
        try:
            player_skills = SkillBar.GetSkillbar()
            player_name = Agent.GetNameByID(player_id) or "Player"
            if not player_skills:
                ConsoleLog(MODULE_NAME, f"[Cache] {player_name}: skillbar empty (not loaded yet?)", Console.MessageType.Warning, log=False)
                return

            _cache_holder(player_id, player_name, list(player_skills))
        except Exception as exc:
            ConsoleLog(MODULE_NAME, f"[Cache] Error reading local skillbar: {exc}", Console.MessageType.Error)
            return

    try:
        for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
            account_agent_data = getattr(account, "AgentData", None)
            account_agent_id = int(getattr(account_agent_data, "AgentID", 0) or 0)
            if account_agent_id == 0 or account_agent_id == player_id:
                continue

            char_name = getattr(account_agent_data, "CharacterName", "") or getattr(account, "AccountEmail", "") or "Account"
            skillbar = getattr(account_agent_data, "Skillbar", None)
            skills = getattr(skillbar, "Skills", []) if skillbar is not None else []
            account_skill_ids = [int(skill.Id) for skill in skills if int(skill.Id) != 0]
            if not account_skill_ids:
                ConsoleLog(MODULE_NAME, f"[Cache] {char_name}: shared memory skillbar empty (not synced yet?)", Console.MessageType.Warning, log=False)
                return

            _cache_holder(account_agent_id, char_name, account_skill_ids)
    except Exception as exc:
        ConsoleLog(MODULE_NAME, f"[Cache] Error reading shared memory: {exc}", Console.MessageType.Error)
        return

    # This client's heroes (bot lease only): their bars are readable locally (other accounts'
    # heroes are not).
    try:
        for hero_position in range(1, int(Party.GetHeroCount() or 0) + 1):
            hero_agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero_position) or 0)
            if hero_agent_id == 0:
                continue
            hero_skill_ids = [
                skill_id
                for hero_skill in SkillBar.GetHeroSkillbar(hero_position) or []
                if (skill_id := int(getattr(getattr(hero_skill, "id", None), "id", 0) or 0)) != 0
            ]
            hero_res_ids = _res_skill_ids(hero_skill_ids)
            if hero_res_ids:
                hero_name = Agent.GetNameByID(hero_agent_id) or f"Hero {hero_position}"
                _lease_res_cache.append((hero_agent_id, hero_name, Skill.GetNameFromWiki(hero_res_ids[0]), hero_res_ids))
    except Exception as exc:
        # Only a bot lease counts heroes: carry on, so the account setting's cache is unaffected.
        ConsoleLog(MODULE_NAME, f"[Cache] Error reading hero skillbars: {exc}", Console.MessageType.Error)

    if not _res_cache and not _lease_res_cache:
        ConsoleLog(MODULE_NAME, "[Cache] No party members have a res skill equipped", Console.MessageType.Info)
    else:
        lease_note = f" (+{len(_lease_res_cache)} counted while a bot runs)" if _lease_res_cache else ""
        ConsoleLog(MODULE_NAME, f"[Cache] {len(_res_cache)} party member(s) with res skills cached{lease_note}", Console.MessageType.Info)

    _cache_built = True


def rebuild_cache() -> None:
    global _cache_built
    _cache_built = False


def _frozen_soil_positions() -> list[tuple[float, float]]:
    """Where living Frozen Soil spirits stand: res skills fail inside their range, scrolls do not."""
    positions: list[tuple[float, float]] = []
    for spirit_id in AgentArray.GetSpiritPetArray() or []:
        try:
            if Agent.GetPlayerNumber(spirit_id) != SpiritModelID.FROZEN_SOIL.value or not Agent.IsAlive(spirit_id):
                continue
            positions.append(Agent.GetXY(spirit_id))
        except Exception:
            continue
    return positions


def _near_frozen_soil(agent_id: int, spirits: list[tuple[float, float]]) -> bool:
    if not spirits:
        return False
    try:
        x, y = Agent.GetXY(agent_id)
    except Exception:
        return False
    limit = float(Range.Spirit.value) ** 2
    return any((x - sx) ** 2 + (y - sy) ** 2 <= limit for sx, sy in spirits)


def _shared_slot_for_agent(agent_id: int) -> AccountStruct | None:
    for slot in GLOBAL_CACHE.ShMem.GetAllActiveSlotsData() or []:
        if int(getattr(getattr(slot, "AgentData", None), "AgentID", 0) or 0) == agent_id:
            return slot
    return None


def _can_res_now(agent_id: int, res_ids: tuple[int, ...]) -> bool:
    """Whether a holder is casting a res skill or has one recharged with the energy to cast it.

    The local player is read from the client, other accounts and heroes from shared memory.
    A holder whose state cannot be read counts as able: the scroll waits rather than guesses.
    """
    try:
        if agent_id == Player.GetAgentID():
            if Agent.GetCastingSkillID(agent_id) in res_ids:
                return True
            energy = float(Agent.GetEnergy(agent_id)) * float(Agent.GetMaxEnergy(agent_id))
            recharges: dict[int, float] = {}
            for slot in range(1, 9):
                data = SkillBar.GetSkillData(slot)
                if data is not None and data.id.id in res_ids:
                    recharges[data.id.id] = float(data.get_recharge)
        else:
            shared = _shared_slot_for_agent(agent_id)
            if shared is None:
                return True
            skillbar = shared.AgentData.Skillbar
            if int(skillbar.CastingSkillID) in res_ids:
                return True
            if shared.AgentData.Energy.Current < 0:
                return True
            energy = float(shared.AgentData.Energy.Current) * float(shared.AgentData.Energy.Max)
            recharges = {int(skill.Id): float(skill.Recharge) for skill in skillbar.Skills if int(skill.Id) in res_ids}
    except Exception:
        return True
    if not recharges:
        return True
    return any(
        recharge <= 0.0 and energy >= float(Skill.Data.GetEnergyCost(skill_id) or 0)
        for skill_id, recharge in recharges.items()
    )


def _alive_party_member_has_res_skill(include_lease: bool = False, ready_only: bool = False) -> bool:
    holders = _res_cache + _lease_res_cache if include_lease else _res_cache
    frozen_soil = _frozen_soil_positions()
    for agent_id, _, _, res_ids in holders:
        if agent_id == 0:
            continue
        try:
            if not Agent.IsValid(agent_id) or Agent.IsDead(agent_id):
                continue
            if _near_frozen_soil(agent_id, frozen_soil):
                continue
            if ready_only and not _can_res_now(agent_id, res_ids):
                continue
            return True
        except Exception:
            pass
    return False


def _unknown_alive_member() -> str | None:
    """The name of an alive party member whose skillbar cannot be read, or None.

    Readable: this client, accounts and heroes in shared memory, and this client's heroes.
    Henchmen and players without Py4GW are not.
    """
    known = {
        int(getattr(getattr(slot, "AgentData", None), "AgentID", 0) or 0)
        for slot in GLOBAL_CACHE.ShMem.GetAllActiveSlotsData() or []
    }
    known.add(Player.GetAgentID())
    members = [Party.Players.GetAgentIDByLoginNumber(player.login_number) for player in Party.GetPlayers() or []]
    for hero in Party.GetHeroes() or []:
        if int(hero.owner_player_id) == Player.GetLoginNumber():
            known.add(int(hero.agent_id))
        members.append(int(hero.agent_id))
    members.extend(int(henchman.agent_id) for henchman in Party.GetHenchmen() or [])
    for agent_id in members:
        if agent_id == 0 or agent_id in known:
            continue
        try:
            if Agent.IsValid(agent_id) and not Agent.IsDead(agent_id):
                return Agent.GetNameByID(agent_id) or f"Agent {agent_id}"
        except Exception:
            continue
    return None


def _broadcast_local_state() -> None:
    """Publish THIS account's resurrection-scroll state on the whiteboard so the party can read it."""
    publish_resurrection_scroll_state(
        _settings.get_account_resurrection_scroll_enabled(),
        _settings.get_account_resurrection_scroll_skip_if_res_available(),
    )


def _send_state_command(
    target_email: str,
    *,
    enabled: bool | None = None,
    skip: bool | None = None,
) -> None:
    """Command another account to change its resurrection-scroll state via Messaging (never by
    writing its file). The target applies it locally in _consume_toggle_messages and re-broadcasts."""
    sender_email = str(Player.GetAccountEmail() or "").strip()
    target = str(target_email or "").strip()
    if not sender_email or not target:
        return
    mask = 0
    if enabled is not None:
        mask |= _MSG_FIELD_ENABLED
    if skip is not None:
        mask |= _MSG_FIELD_SKIP
    if mask == 0:
        return
    GLOBAL_CACHE.ShMem.SendMessage(
        sender_email,
        target,
        SharedCommandType.SetResurrectionScroll,
        (1 if enabled else 0, 1 if skip else 0, mask, 0),
    )


def apply_state_command(message: object) -> bool:
    """Apply a SetResurrectionScroll message in its recipient's local settings.

    Used by both the HeroAI tick and the always-running Messaging widget: the
    first consumer to receive a command handles it instead of discarding it.
    The caller owns the MarkMessageAsFinished lifecycle.
    """
    account_email = str(Player.GetAccountEmail() or "").strip()
    if not account_email or str(getattr(message, "ReceiverEmail", "") or "").strip() != account_email:
        return False
    if int(getattr(message, "Command", SharedCommandType.NoCommand)) != int(SharedCommandType.SetResurrectionScroll):
        return False

    _settings.ensure_initialized()
    params = getattr(message, "Params", (0, 0, 0, 0)) or (0, 0, 0, 0)
    mask = int(params[2] or 0) if len(params) > 2 else 0
    changed = False
    if mask == 0 or (mask & _MSG_FIELD_ENABLED):
        # mask == 0 is the original enabled-only message format.
        _settings.set_account_resurrection_scroll_enabled(bool(int(params[0] or 0)))
        changed = True
    if mask & _MSG_FIELD_SKIP:
        _settings.set_account_resurrection_scroll_skip_if_res_available(bool(int(params[1] or 0)))
        changed = True

    if changed:
        _broadcast_local_state()
        ConsoleLog(
            "HeroAI",
            f"Resurrection Scroll {'enabled' if is_enabled() else 'disabled'} for local account",
            Console.MessageType.Info,
        )
    return True


def _consume_toggle_messages() -> None:
    account_email = str(Player.GetAccountEmail() or "").strip()
    if not account_email:
        return

    for message_index, message in GLOBAL_CACHE.ShMem.GetAllMessages():
        if message is None or not getattr(message, "Active", False):
            continue
        if apply_state_command(message):
            GLOBAL_CACHE.ShMem.MarkMessageAsFinished(account_email, message_index)


def is_enabled() -> bool:
    """LOCAL account's resurrection-scroll enabled state (the only one it can read from Settings)."""
    return _settings.get_account_resurrection_scroll_enabled()


class ScrollOptions(NamedTuple):
    """The local account's scroll options, as its Settings hold them."""

    enabled: bool
    skip_if_res_available: bool
    wait_seconds: int
    ready_res_only: bool
    wait_if_unknown: bool
    frozen_soil_wait_seconds: int


def get_local_options() -> ScrollOptions:
    _settings.ensure_initialized()
    return ScrollOptions(
        _settings.get_account_resurrection_scroll_enabled(),
        _settings.get_account_resurrection_scroll_skip_if_res_available(),
        _settings.get_account_resurrection_scroll_wait_seconds(),
        _settings.get_account_resurrection_scroll_ready_res_only(),
        _settings.get_account_resurrection_scroll_wait_if_unknown(),
        _settings.get_account_resurrection_scroll_frozen_soil_wait_seconds(),
    )


def set_local_options(
    *,
    enabled: bool | None = None,
    skip_if_res_available: bool | None = None,
    wait_seconds: int | None = None,
    ready_res_only: bool | None = None,
    wait_if_unknown: bool | None = None,
    frozen_soil_wait_seconds: int | None = None,
) -> None:
    """Change the local account's scroll options; None leaves an option as it is."""
    _settings.ensure_initialized()
    if enabled is not None:
        _settings.set_account_resurrection_scroll_enabled(enabled)
    if skip_if_res_available is not None:
        _settings.set_account_resurrection_scroll_skip_if_res_available(skip_if_res_available)
    if wait_seconds is not None:
        _settings.set_account_resurrection_scroll_wait_seconds(wait_seconds)
    if ready_res_only is not None:
        _settings.set_account_resurrection_scroll_ready_res_only(ready_res_only)
    if wait_if_unknown is not None:
        _settings.set_account_resurrection_scroll_wait_if_unknown(wait_if_unknown)
    if frozen_soil_wait_seconds is not None:
        _settings.set_account_resurrection_scroll_frozen_soil_wait_seconds(frozen_soil_wait_seconds)
    if enabled is not None or skip_if_res_available is not None:
        _broadcast_local_state()


def status_text() -> str:
    """What the scroll is doing on this client, for status lines."""
    return _status_text


def _account_state(account_email: str, states: dict[str, tuple[bool, bool]]) -> tuple[bool, bool]:
    """(enabled, skip) for an account: own Settings for the local account, whiteboard for the rest."""
    self_email = str(Player.GetAccountEmail() or "").strip()
    if account_email == self_email:
        return (
            _settings.get_account_resurrection_scroll_enabled(),
            _settings.get_account_resurrection_scroll_skip_if_res_available(),
        )
    return states.get(account_email, (False, False))


def are_all_party_accounts_enabled() -> bool:
    accounts = _get_same_party_accounts()
    if not accounts:
        return is_enabled()
    states = read_resurrection_scroll_states()
    return all(_account_state(str(account.AccountEmail or ""), states)[0] for account in accounts)


def toggle_all_accounts() -> bool:
    """Toggle the scroll option for the active party, including the local client."""
    sender_email = str(Player.GetAccountEmail() or "").strip()
    if not sender_email:
        return False

    accounts = _get_same_party_accounts()
    if not accounts:
        return False

    new_enabled = not are_all_party_accounts_enabled()
    # Local changes are immediate; never rely on a message addressed to self.
    _settings.set_account_resurrection_scroll_enabled(new_enabled)
    _broadcast_local_state()

    remote_count = 0
    for account in accounts:
        target_email = str(getattr(account, "AccountEmail", "") or "").strip()
        if not target_email or target_email == sender_email:
            continue
        _send_state_command(target_email, enabled=new_enabled)
        remote_count += 1

    ConsoleLog(
        "HeroAI",
        f"Resurrection Scroll {'enabled' if new_enabled else 'disabled'} for active party: "
        f"local + {remote_count} other account(s)",
        Console.MessageType.Info,
    )
    return new_enabled


def _enemies_near(max_distance: float) -> int:
    player_x, player_y = Player.GetXY()
    return len(Routines.Agents.GetFilteredEnemyArray(player_x, player_y, max_distance))


def tick() -> None:
    global _on_cooldown, _status_text, _cache_built, _last_was_explorable, _dead_signature, _dead_since

    _settings.ensure_initialized()
    _consume_toggle_messages()

    # Heartbeat this account's state onto the whiteboard so party members can read it (even while
    # disabled, so the leader UI can show a truthful "off").
    if _broadcast_timer.IsExpired():
        _broadcast_timer.Reset()
        _broadcast_local_state()

    if not is_enabled():
        _status_text = "Disabled"
        return

    if not _check_timer.IsExpired():
        return
    _check_timer.Reset()

    if not Routines.Checks.Map.MapValid():
        _status_text = "Map invalid"
        _cache_built = False
        _last_was_explorable = False
        return

    if not Map.IsExplorable():
        _status_text = "Not in explorable"
        _cache_built = False
        _last_was_explorable = False
        return

    lease_active = _lease_active()
    skip_if_res_available = _settings.get_account_resurrection_scroll_skip_if_res_available() or (
        lease_active and _lease_skip_if_res_available
    )
    if skip_if_res_available and not _cache_built:
        if Routines.Checks.Map.IsMapReady() and Routines.Checks.Party.IsPartyLoaded():
            if not _last_was_explorable:
                _explorable_entry_timer.Reset()
                _last_was_explorable = True
                _status_text = "Waiting for skillbars to load..."
                return
            if not _explorable_entry_timer.HasElapsed(_CACHE_DELAY_MS):
                _status_text = "Waiting for skillbars to load..."
                return
            _build_res_cache()

    player_id = Player.GetAgentID()
    if player_id == 0:
        return

    if Agent.IsDead(player_id):
        _status_text = "Player is dead"
        return

    dead_ally_ids = Routines.Agents.GetDeadAllyArray(Range.Earshot.value)
    if not dead_ally_ids:
        _status_text = "All alive"
        _on_cooldown = False
        _dead_signature = ()
        return

    signature = tuple(sorted(dead_ally_ids))
    if signature != _dead_signature:
        _dead_signature = signature
        _dead_since = time.monotonic()

    if Agent.IsKnockedDown(player_id) or Agent.IsCasting(player_id):
        _status_text = "Dead party member - waiting for the player to act"
        return

    # A client that cannot actually use a scroll must NOT reserve the dead
    # ally on the shared Whiteboard: that starves other accounts in multibox.
    if skip_if_res_available:
        if _alive_party_member_has_res_skill(
            lease_active and _lease_skip_if_res_available,
            _settings.get_account_resurrection_scroll_ready_res_only(),
        ):
            _status_text = "Dead party member - res skill available"
            return
        if _settings.get_account_resurrection_scroll_wait_if_unknown():
            unknown = _unknown_alive_member()
            if unknown is not None:
                _status_text = f"Dead party member - {unknown}'s skillbar cannot be read"
                return

    wait_seconds = _settings.get_account_resurrection_scroll_wait_seconds()
    frozen_soil_wait = _settings.get_account_resurrection_scroll_frozen_soil_wait_seconds()
    if frozen_soil_wait > 0 and wait_seconds > 0:
        frozen_soil = _frozen_soil_positions()
        if any(_near_frozen_soil(agent_id, frozen_soil) for agent_id in (player_id, *dead_ally_ids)):
            wait_seconds = min(wait_seconds, frozen_soil_wait)
    remaining = wait_seconds - (time.monotonic() - _dead_since)
    if remaining > 0:
        _status_text = f"Dead party member - waiting {int(remaining) + 1}s"
        return

    if lease_active and _lease_enemies_within > 0 and _enemies_near(_lease_enemies_within) >= _lease_enemy_limit:
        _status_text = (
            "Dead party member - waiting for no enemies nearby"
            if _lease_enemy_limit == 1
            else f"Dead party member - waiting for fewer than {_lease_enemy_limit} enemies nearby"
        )
        return

    if not _aftercast_timer.HasElapsed(_AFTERCAST_MS):
        _status_text = "Dead party member - waiting aftercast"
        return

    if _on_cooldown and not _cooldown_timer.HasElapsed(_USE_COOLDOWN_MS):
        _status_text = "Dead party member - waiting cooldown"
        return

    item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(_SCROLL_MODEL_ID)
    if item_id == 0:
        _status_text = "Dead party member - no scroll in inventory"
        return

    dead_ally_id = claim_resurrection_target(
        dead_ally_ids,
        skill_id=0,
        aftercast_delay=_USE_COOLDOWN_MS,
    )
    if dead_ally_id == 0:
        _status_text = "Dead party member locked by another account"
        return

    Player.ChangeTarget(dead_ally_id)
    ConsoleLog(MODULE_NAME, f"Party member dead, using Scroll of Resurrection on {dead_ally_id}", Console.MessageType.Info)
    GLOBAL_CACHE.Inventory.UseItem(item_id)
    _aftercast_timer.Reset()
    _on_cooldown = True
    _cooldown_timer.Reset()
    _status_text = "Used scroll!"


def _draw_local_timing_options() -> None:
    """The local account's wait and res-check options (other accounts set their own)."""
    options = get_local_options()
    PyImGui.indent(16)
    wait_seconds = PyImGui.slider_int("Wait before use (s)##res_scroll_wait", options.wait_seconds, 0, 60)
    if wait_seconds != options.wait_seconds:
        set_local_options(wait_seconds=wait_seconds)
    frozen_wait = PyImGui.slider_int("Wait near Frozen Soil (s, 0 = same)##res_scroll_frozen_wait", options.frozen_soil_wait_seconds, 0, 10)
    if frozen_wait != options.frozen_soil_wait_seconds:
        set_local_options(frozen_soil_wait_seconds=frozen_wait)
    if options.skip_if_res_available:
        ready_only = PyImGui.checkbox("Only count res skills ready to cast##res_scroll_ready_only", options.ready_res_only)
        if ready_only != options.ready_res_only:
            set_local_options(ready_res_only=ready_only)
        wait_unknown = PyImGui.checkbox("Wait while a skillbar cannot be read##res_scroll_wait_unknown", options.wait_if_unknown)
        if wait_unknown != options.wait_if_unknown:
            set_local_options(wait_if_unknown=wait_unknown)
    PyImGui.unindent(16)


def draw_settings() -> None:
    _settings.ensure_initialized()

    if ImGui.begin_child("##ResurrectionScrollSettingsChild", (0, 0)):
        PyImGui.text("Party Members")
        PyImGui.separator()

        accounts = _get_same_party_accounts()
        if not accounts:
            PyImGui.text_disabled("No same-party accounts found.")
        else:
            self_email = str(Player.GetAccountEmail() or "").strip()
            states = read_resurrection_scroll_states()
            for account in accounts:
                account_email = str(account.AccountEmail or "")
                account_name = str(getattr(getattr(account, "AgentData", None), "CharacterName", "") or account_email)
                is_local = account_email == self_email

                enabled, skip = _account_state(account_email, states)

                new_enabled = PyImGui.checkbox(f"Enable##res_scroll_enabled_{account_email}", enabled)
                if new_enabled != enabled:
                    if is_local:
                        _settings.set_account_resurrection_scroll_enabled(new_enabled)
                        _broadcast_local_state()
                    else:
                        _send_state_command(account_email, enabled=new_enabled)

                PyImGui.same_line(0, 8)
                PyImGui.text(account_name)

                new_skip = PyImGui.checkbox(f"Skip if res skill available##res_scroll_skip_{account_email}", skip)
                if new_skip != skip:
                    if is_local:
                        _settings.set_account_resurrection_scroll_skip_if_res_available(new_skip)
                        _broadcast_local_state()
                    else:
                        _send_state_command(account_email, skip=new_skip)

                if is_local:
                    _draw_local_timing_options()

        PyImGui.spacing()
        PyImGui.separator()
        PyImGui.text(f"Local status: {_status_text}")
        if _lease_active():
            PyImGui.text_disabled("A running bot is steering the scroll (skip if res available, wait while enemies are near).")

        if _res_cache or _lease_res_cache:
            PyImGui.spacing()
            PyImGui.text("Local cached res skill holders:")
            for holders, suffix in ((_res_cache, ""), (_lease_res_cache, ", while a bot runs")):
                for agent_id, name, skill_name, _res_ids in holders:
                    alive = "?"
                    try:
                        alive = "alive" if Agent.IsValid(agent_id) and not Agent.IsDead(agent_id) else "dead"
                    except Exception:
                        pass
                    PyImGui.bullet_text(f"{name}: {skill_name} ({alive}{suffix})")

        PyImGui.spacing()
        if PyImGui.button(f"{IconsFontAwesome5.ICON_SCROLL} Rebuild local cache"):
            rebuild_cache()

    ImGui.end_child()
