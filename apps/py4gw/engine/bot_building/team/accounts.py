"""The player's other accounts: who is active, where they are, what to call them, moving them together."""

from __future__ import annotations

from collections.abc import Generator
from collections.abc import Sequence
from typing import Any

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.behaviour_trees.shared import BTShared
from py4gw.engine.bot_building.steps.behaviour_trees.shared import message_is_waiting
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.system_settings.name_obfuscation.resolve import display_account_name
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

TRAVEL_TIMEOUT_MS = 60_000

# (region, district, language). Every account meets in Europe, English, district 1.
District = tuple[int, int, int]
MEETING_DISTRICT: District = (2, 1, 0)

NodeState = BehaviorTree.NodeState


# region Who


def account_key(email: str) -> str:
    """The email as a key that is safe in a settings file."""
    return str(email).replace("@", "_at_").replace(".", "_")


def display_email(key: str) -> str:
    """The email back from an ``account_key``."""
    return str(key).replace("_at_", "@").replace("_", ".")


def active_accounts(*, include_isolated: bool = False) -> list[AccountStruct]:
    """Every running account once. Accounts isolated from this bot are left out unless asked for."""
    accounts = GLOBAL_CACHE.ShMem.GetAllAccountData(sort_results=False, include_isolated=include_isolated)
    unique: dict[str, AccountStruct] = {}
    for account in accounts or []:
        email = str(account.AccountEmail or "").strip()
        if email:
            unique.setdefault(email, account)
    return list(unique.values())


def account_name(account: AccountStruct) -> str:
    """The character name, or the email while no character is loaded."""
    return str(account.AgentData.CharacterName or "").strip() or str(account.AccountEmail or "Unknown account")


def private_account_label(account: AccountStruct) -> str:
    """The name to show or log. Follows the user's "hide account names" setting."""
    return display_account_name(
        str(account.AgentData.CharacterName or "").strip(), str(account.AccountEmail or "Unknown account")
    )


# endregion


# region Where


def account_map_id(account: AccountStruct) -> int:
    return int(account.AgentData.Map.MapID or 0)


def account_district(account: AccountStruct) -> District:
    place = account.AgentData.Map
    return (int(place.Region or 0), int(place.District or 0), int(place.Language or 0))


def all_accounts_on_map(map_id: int, district: District | None = None) -> bool:
    accounts = active_accounts()
    return bool(accounts) and all(
        account_map_id(account) == int(map_id) and (district is None or account_district(account) == district)
        for account in accounts
    )


def all_accounts_on_map_node(map_id: int, name: str) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.ConditionNode(name=name, condition_fn=lambda _node: all_accounts_on_map(map_id)))


def wait_for_all_accounts_on_map(
    map_id: int, *, name: str, district: District | None = None, timeout_ms: int = TRAVEL_TIMEOUT_MS
) -> BehaviorTree:
    def _check(_node: BehaviorTree.Node) -> NodeState:
        return NodeState.SUCCESS if all_accounts_on_map(map_id, district) else NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(name=name, condition_fn=_check, throttle_interval_ms=500, timeout_ms=timeout_ms)
    )


# endregion


# region Commands to every account


def send_widget_state(widget_name: str, *, enabled: bool, refs_key: str) -> BehaviorTree:
    """Switch a widget on or off on every account."""
    return BTShared.SendAndWait(
        command=SharedCommandType.EnableWidget if enabled else SharedCommandType.DisableWidget,
        extra_data=(widget_name, "", "", ""),
        include_self=True,
        refs_blackboard_key=refs_key,
        timeout_ms=20_000,
        poll_interval_ms=100,
        log=True,
    )


def travel_all_accounts(map_id: int, town: str, key: str, district: District = MEETING_DISTRICT) -> BehaviorTree:
    """Send every account to the same district of a town and wait until all of them are there."""
    return BT.Sequence(
        name=f"Travel Every Account To {town}",
        children=[
            BTShared.SendAndWait(
                command=SharedCommandType.TravelToMap,
                params=(float(map_id), *(float(value) for value in district)),
                include_self=True,
                refs_blackboard_key=f"{key}_travel_{int(map_id)}_refs",
                timeout_ms=TRAVEL_TIMEOUT_MS,
                poll_interval_ms=250,
                log=True,
            ),
            wait_for_all_accounts_on_map(map_id, name=f"Wait For Every Account In {town}", district=district),
        ],
    )


def return_all_accounts(
    map_id: int, town: str, resign_from: Sequence[int], key: str, *, multi_account: bool = True
) -> BehaviorTree:
    """Get every account to ``town``: already there, by resigning from one of these maps, or by travel.

    With ``multi_account=False`` only this client resigns: for a party of heroes.
    """
    resign = BT.Sequence(
        name=f"Resign Party To {town}",
        children=[
            BT.Selector(
                name="Current Map Can Be Resigned",
                children=[BT.IsCurrentMap(map_id=explorable, log=False) for explorable in resign_from],
            ),
            BT.Resign(
                wait_for_map_load=True,
                target_map_id=map_id,
                multi_account=multi_account,
                timeout_ms=TRAVEL_TIMEOUT_MS,
                log=True,
            ),
            wait_for_all_accounts_on_map(map_id, name=f"Wait For Party Return To {town}"),
        ],
    )
    return BT.Selector(
        name=f"Ensure Every Account Is In {town}",
        children=[
            all_accounts_on_map_node(map_id, f"Every Account Already In {town}"),
            *([resign] if resign_from else []),
            travel_all_accounts(map_id, town, key),
        ],
    )


# endregion


# region The same for coroutine bots

# (email, message index) of a command on its way.
SentCommands = list[tuple[str, int]]


def send_command(
    command: SharedCommandType,
    params: tuple[float, float, float, float] = (0, 0, 0, 0),
    extra_data: tuple[str, str, str, str] = ("", "", "", ""),
    *,
    emails: Sequence[str] | None = None,
    include_self: bool = False,
) -> SentCommands:
    """Send a command to every other account, or only to ``emails``. The Messaging widget carries it out."""
    own_email = Player.GetAccountEmail()
    receivers = [str(account.AccountEmail) for account in active_accounts()] if emails is None else emails
    return [
        (email, int(GLOBAL_CACHE.ShMem.SendMessage(own_email, email, command, params, extra_data)))
        for email in receivers
        if email and (include_self or email != own_email)
    ]


def wait_until_done(
    sent: SentCommands, command: SharedCommandType, *, timeout_ms: int = 30_000
) -> Generator[Any, Any, bool]:
    """Wait until every account has carried out what ``send_command`` sent. False when time runs out."""
    own_email = Player.GetAccountEmail()
    for _ in range(max(1, timeout_ms // 100)):
        if not any(message_is_waiting(own_email, email, index, int(command)) for email, index in sent):
            return True
        yield from Routines.Yield.wait(100)
    ConsoleLog("Accounts", f"Not every account finished {command.name} in time.", Console.MessageType.Warning)
    return False


def wait_for_accounts_here(count: int, *, timeout_ms: int = 60_000) -> Generator[Any, Any, bool]:
    """Wait until ``count`` accounts, this one included, are on this map.

    Count the accounts before you send them off: they disappear from the list while a map loads.
    """
    here = 0
    for _ in range(max(1, timeout_ms // 500)):
        map_id = int(Map.GetMapID())
        here = sum(account_map_id(account) == map_id for account in active_accounts())
        if here >= count:
            yield from Routines.Yield.wait(1000)
            return True
        yield from Routines.Yield.wait(500)
    ConsoleLog("Accounts", f"Only {here} of {count} accounts arrived in time.", Console.MessageType.Warning)
    return False


def leave_party(*, all_accounts: bool) -> Generator[Any, Any, None]:
    """Leave the party, on every account if asked, and wait until this account is alone."""
    if all_accounts:
        sent = send_command(SharedCommandType.LeaveParty)
        yield from wait_until_done(sent, SharedCommandType.LeaveParty, timeout_ms=5000)
    if GLOBAL_CACHE.Party.GetPlayerCount() > 1 or GLOBAL_CACHE.Party.GetHeroCount() > 0:
        GLOBAL_CACHE.Party.LeaveParty()
    for _ in range(20):
        yield from Routines.Yield.wait(250)
        if GLOBAL_CACHE.Party.GetPlayerCount() <= 1:
            return


def let_hero_ai_fight(*, looting: bool = True) -> None:
    """On every account: switch HeroAI on, with following, targeting and all skills, and end isolation."""
    own_email = Player.GetAccountEmail()
    for account in active_accounts():
        email = str(account.AccountEmail)
        GLOBAL_CACHE.ShMem.SetAccountIsolationByEmail(email, False)
        options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(email)
        if options is not None:
            options.Following = options.Avoidance = options.Targeting = options.Combat = True
            options.Looting = looting
            for index in range(len(options.Skills)):
                options.Skills[index] = True
            GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(email, options)
        if email != own_email:
            GLOBAL_CACHE.ShMem.SendMessage(
                own_email, email, SharedCommandType.EnableWidget, (0, 0, 0, 0), ("HeroAI", "", "", "")
            )
    get_widget_handler().enable_widget("HeroAI")


# endregion
