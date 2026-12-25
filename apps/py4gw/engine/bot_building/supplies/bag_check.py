"""Check every account's bag space and identification and salvage kits; send all to the merchant when one runs low.

limits = BagLimits(settings)
bags = BagCheck("My Bot", limits, get_tree=lambda: tree,
                go_to_merchant=lambda key: travel_all_accounts(RATA_SUM, "Rata Sum", key))
steps = [("Check Bags", bags.check)]
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.shared import BTShared
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import private_account_label
from py4gw.engine.bot_building.team.accounts import send_widget_state
from py4gw.engine.game.Inventory import Inventory
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.accounts.inventory_reports import get_inventory_state
from py4gw.engine.systems.accounts.inventory_reports import reset_inventory_state
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.system_settings.name_obfuscation.resolve import display_account_name

MERCHANT_WIDGET = "MerchantRules"
MERCHANT_ATTEMPTS = 2
MERCHANT_TIMEOUT_MS = 240_000
BAGS_SETTLE_MS = 2_000
QUERY_TIMEOUT_MS = 10_000
QUERY_POLL_MS = 200

MessageType = PySystem.Console.MessageType
NodeState = BehaviorTree.NodeState


@dataclass(frozen=True)
class Kits:
    """Which identification (one or two models) and salvage kits count."""

    name: str
    id_models: tuple[int, ...]
    salvage_model: int
    # Tell MerchantRules how many to buy. Without it, the user's own MerchantRules settings decide.
    order: bool = True


SUPERIOR_KITS = Kits("Superior ", (int(ModelID.Superior_Identification_Kit),), int(ModelID.Superior_Salvage_Kit))
ANY_ID_KITS = Kits(
    "",
    (int(ModelID.Identification_Kit), int(ModelID.Superior_Identification_Kit)),
    int(ModelID.Expert_Salvage_Kit),
    order=False,
)

# Names in the settings file: enabled, free slots, ID kits, salvage kits. Never rename them.
DEFAULT_KEYS = (
    "InventoryMaintenanceEnabled",
    "InventoryMinFreeSlots",
    "InventoryMinIdKits",
    "InventoryMinSalvageKits",
)


class BagLimits:
    """The user's limits for "this account needs a merchant", saved with the bot's settings."""

    def __init__(
        self,
        settings: Settings,
        section: str = "Settings",
        *,
        kits: Kits = SUPERIOR_KITS,
        keys: tuple[str, str, str, str] = DEFAULT_KEYS,
    ) -> None:
        self._settings = settings
        self._section = section
        self._keys = keys
        self.kits = kits
        self.enabled = True
        self.free_slots = 5
        self.id_kits = 1
        self.salvage_kits = 2

    def load(self) -> None:
        enabled, free_slots, id_kits, salvage_kits = self._keys
        self.enabled = self._settings.get_bool(self._section, enabled, True)
        self.free_slots = max(0, self._settings.get_int(self._section, free_slots, 5))
        self.id_kits = max(0, self._settings.get_int(self._section, id_kits, 1))
        self.salvage_kits = max(0, self._settings.get_int(self._section, salvage_kits, 2))

    def save(self) -> None:
        for key, value in zip(self._keys, self._values()):
            self._settings.set(self._section, key, value)

    def _values(self) -> tuple[bool, int, int, int]:
        return (self.enabled, self.free_slots, self.id_kits, self.salvage_kits)

    def draw(self) -> bool:
        """Draw the limits. Returns True when the user changed one."""
        before = self._values()
        self.enabled = PyImGui.checkbox("Run MerchantRules when inventory is low", self.enabled)
        if self.enabled:
            kits = self.kits.name
            self.free_slots = max(0, int(PyImGui.input_int("Minimum free slots", self.free_slots)))
            self.id_kits = max(0, int(PyImGui.input_int(f"Minimum {kits}ID kits (0 = disabled)", self.id_kits)))
            self.salvage_kits = max(
                0, int(PyImGui.input_int(f"Minimum {kits}salvage kits (0 = disabled)", self.salvage_kits))
            )
            PyImGui.text_wrapped("When one account is below a limit, MerchantRules runs on every active account.")
        return before != self._values()

    def merchant_order(self) -> str:
        """The kits MerchantRules must leave each account with."""
        wanted = [
            f"{model_id}:{count}"
            for model_id, count in (
                (self.kits.id_models[0], self.id_kits),
                (self.kits.salvage_model, self.salvage_kits),
            )
            if self.kits.order and count > 0
        ]
        return "stock:" + ",".join(wanted) if wanted else ""


@dataclass(frozen=True)
class AccountBags:
    """What one account reported. ``capacity`` is 0 when it did not answer."""

    label: str
    occupied: int = 0
    capacity: int = 0
    id_kits: int = 0
    salvage_kits: int = 0

    @property
    def answered(self) -> bool:
        return self.capacity > 0 and 0 <= self.occupied <= self.capacity

    @property
    def free_slots(self) -> int:
        return self.capacity - self.occupied

    def problems(self, limits: BagLimits) -> list[str]:
        if not self.answered:
            return ["inventory query unavailable"]
        return [
            f"{name} {have}/{wanted}"
            for name, have, wanted in (
                ("free slots", self.free_slots, limits.free_slots),
                ("ID kits", self.id_kits, limits.id_kits),
                ("salvage kits", self.salvage_kits, limits.salvage_kits),
            )
            if have < wanted
        ]


class BagCheck:
    """The "check bags, visit the merchant, check again" step of a multibox bot.

    ``go_to_merchant(key)`` builds the step that brings every account to a merchant town, and
    ``come_back(key)`` the step afterwards when the bot starts from another town.
    MerchantRules is switched on only while it is needed, so it never acts during a run.
    When the merchant cannot fix the bags in two attempts, the bot is paused.
    """

    def __init__(
        self,
        bot_name: str,
        limits: BagLimits,
        *,
        get_tree: Callable[[], BottingTree | None],
        go_to_merchant: Callable[[str], BehaviorTree],
        come_back: Callable[[str], BehaviorTree] | None = None,
    ) -> None:
        self._bot_name = bot_name
        self._limits = limits
        self._get_tree = get_tree
        self._go_to_merchant = go_to_merchant
        self._come_back = come_back
        self._bags: dict[str, AccountBags] = {}

    # region Steps

    def check(self) -> BehaviorTree:
        """Check every account's bags and, when one is below a limit, send them all to the merchant."""
        attempts = [self._merchant_attempt(number) for number in range(1, MERCHANT_ATTEMPTS + 1)]
        disabled = BT.Sequence(
            name="Inventory Maintenance Disabled",
            children=[
                BehaviorTree(
                    BehaviorTree.ConditionNode(
                        name="Inventory Maintenance Disabled Check",
                        condition_fn=lambda _node: not self._limits.enabled,
                    )
                ),
                self._merchant_widget(False, "disabled"),
            ],
        )
        enabled = BT.Sequence(
            name="Enabled Inventory Check And Maintenance",
            children=[
                self._merchant_widget(False, "before_check"),
                self._query("Query Inventory On Every Active Account"),
                BT.Selector(
                    name="Check Inventory Thresholds",
                    children=[
                        self._is_healthy("Inventory Thresholds Already Satisfied"),
                        BT.Sequence(
                            name="Run Inventory Maintenance",
                            children=[
                                self._go_to_merchant("inventory_maintenance"),
                                BT.Wait(BAGS_SETTLE_MS),
                                BT.Selector(
                                    name="Retry Inventory Maintenance",
                                    children=[*attempts, self._pause_bot()],
                                ),
                                *([self._come_back("after_maintenance")] if self._come_back else []),
                            ],
                        ),
                    ],
                ),
            ],
        )
        return BT.Selector(name="Inventory Check And Maintenance", children=[disabled, enabled])

    def check_when_in(self, map_id: int) -> BehaviorTree:
        """The same check, skipped when the party is not in this town."""
        return BT.Selector(
            name="Startup Inventory Check",
            children=[
                BT.Sequence(
                    name="Check Inventories Before Leaving Town",
                    children=[BT.IsCurrentMap(map_id=map_id, log=False), self.check()],
                ),
                BT.Succeeder("Skip Startup Inventory Check Outside Town"),
            ],
        )

    # endregion

    def _log(self, message: str, kind: MessageType = MessageType.Info) -> None:
        PySystem.Console.Log(self._bot_name, f"[Inventory] {message}", kind)

    def _merchant_widget(self, enabled: bool, key: str) -> BehaviorTree:
        return send_widget_state(MERCHANT_WIDGET, enabled=enabled, refs_key=f"inventory_{key}_widget_refs")

    def _auto_inventory(self, enabled: bool) -> BehaviorTree:
        """Pause this client's own inventory handler so it does not compete with MerchantRules."""

        def _set(_node: BehaviorTree.Node) -> NodeState:
            self._set_auto_inventory(enabled)
            return NodeState.SUCCESS

        name = "Enable Local Auto Inventory Handler" if enabled else "Disable Local Auto Inventory Handler"
        return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_set, aftercast_ms=0))

    def _set_auto_inventory(self, enabled: bool) -> None:
        tree = self._get_tree()
        if tree is not None:
            tree.SetAutoInventoryHandlerEnabled(enabled)

    def _merchant_attempt(self, number: int) -> BehaviorTree:
        key = f"attempt_{number}"
        run = BT.Sequence(
            name=f"Inventory Maintenance Attempt {number} - Run",
            children=[
                BT.LogMessage(
                    message=f"Inventory maintenance attempt {number}/{MERCHANT_ATTEMPTS}.",
                    module_name=self._bot_name,
                ),
                self._auto_inventory(False),
                self._merchant_widget(True, f"{key}_on"),
                BT.Wait(1_000),
                BT.Subtree(name="Run MerchantRules On All Accounts", subtree_fn=lambda _node: self._merchant_run(key)),
                self._auto_inventory(True),
                BT.Wait(BAGS_SETTLE_MS),
                self._query(f"Refresh Inventory After Attempt {number}"),
                self._is_healthy(f"Verify Inventory After Attempt {number}"),
                self._merchant_widget(False, f"{key}_done"),
            ],
        )
        clean_up = BT.Sequence(
            name=f"Inventory Maintenance Attempt {number} - Clean Up",
            children=[
                self._auto_inventory(True),
                self._merchant_widget(False, f"{key}_failed"),
                BT.Failer(f"Inventory Maintenance Attempt {number} Failed"),
            ],
        )
        return BT.Selector(name=f"Inventory Maintenance Attempt {number}", children=[run, clean_up])

    def _merchant_run(self, key: str) -> BehaviorTree:
        recipients = [email for email, _label in _targets()]
        if not recipients:
            self._log("MerchantRules aborted: no active accounts.", MessageType.Error)
            return BT.Failer("No Active MerchantRules Accounts")
        self._log(f"Running MerchantRules on all {len(recipients)} active account(s).")
        return BTShared.SendAndWait(
            command=SharedCommandType.MerchantRules,
            params=(3.0, 0.0, 0.0, 0.0),
            extra_data=(f"bag_check_{key}_{int(time.monotonic() * 1000)}", self._limits.merchant_order(), "0", "0"),
            recipients=recipients,
            include_self=True,
            refs_blackboard_key=f"{key}_merchant_rules_refs",
            timeout_ms=MERCHANT_TIMEOUT_MS,
            poll_interval_ms=250,
            log=True,
        )

    def _query(self, name: str) -> BehaviorTree:
        """Ask every client for its real bag state: only the client itself knows its bag sizes."""
        waiting: dict[str, str] = {}
        request_id = ""
        started_at = 0.0

        def _start() -> None:
            nonlocal request_id, started_at
            request_id = f"bag_check_{int(time.monotonic() * 1000)}"
            started_at = time.monotonic()
            waiting.clear()
            self._bags = {}
            sender = str(Player.GetAccountEmail() or "").strip()
            kits = self._limits.kits
            first_id_kit, second_id_kit, *_ = (*kits.id_models, 0)
            for email, label in _targets():
                if email == sender:
                    self._bags[email] = _own_bags(label, kits)
                    continue
                self._bags[email] = AccountBags(label)
                if not sender:
                    continue
                reset_inventory_state(email, request_id)
                GLOBAL_CACHE.ShMem.SendMessage(
                    sender,
                    email,
                    SharedCommandType.InventoryQuery,
                    (float(first_id_kit), float(second_id_kit), float(kits.salvage_model), 0.0),
                    ("report_inventory_state", request_id, "", ""),
                )
                waiting[email] = label

        def _tick(node: BehaviorTree.Node) -> NodeState:
            nonlocal request_id
            if bool(node.blackboard.get("USER_INTERRUPT_ACTIVE", False)):
                request_id = ""
                return NodeState.FAILURE
            if not request_id:
                _start()
            for email in list(waiting):
                reply = get_inventory_state(email, request_id)
                if reply is not None:
                    self._bags[email] = AccountBags(waiting.pop(email), *(int(value) for value in reply))
            if waiting and (time.monotonic() - started_at) * 1000.0 < QUERY_TIMEOUT_MS:
                return NodeState.RUNNING
            for label in waiting.values():
                self._log(f"{label} did not answer the inventory query.", MessageType.Warning)
            request_id = ""
            return NodeState.SUCCESS

        return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_tick, aftercast_ms=QUERY_POLL_MS))

    def _problems(self) -> list[str]:
        if not self._bags:
            return ["no active account answered"]
        return [
            f"{bags.label}: {', '.join(problems)}"
            for bags in self._bags.values()
            if (problems := bags.problems(self._limits))
        ]

    def _is_healthy(self, name: str) -> BehaviorTree:
        def _check(_node: BehaviorTree.Node) -> NodeState:
            for bags in self._bags.values():
                if bags.answered:
                    self._log(
                        f"{bags.label}: free={bags.free_slots}/{bags.capacity}, "
                        f"ID kits={bags.id_kits}, salvage kits={bags.salvage_kits}"
                    )
            problems = self._problems()
            if problems:
                self._log("Maintenance required - " + "; ".join(problems), MessageType.Warning)
                return NodeState.FAILURE
            self._log("Check passed on every active account.", MessageType.Success)
            return NodeState.SUCCESS

        return BehaviorTree(BehaviorTree.ConditionNode(name=name, condition_fn=_check))

    def _pause_bot(self) -> BehaviorTree:
        paused = False

        def _pause(_node: BehaviorTree.Node) -> NodeState:
            nonlocal paused
            if not paused:
                paused = True
                self._log(
                    f"Maintenance failed {MERCHANT_ATTEMPTS} times, so the bot was paused. "
                    f"Still wrong: {'; '.join(self._problems()) or 'unknown'}",
                    MessageType.Error,
                )
                self._set_auto_inventory(True)
                tree = self._get_tree()
                if tree is not None:
                    tree.Pause(True)
            return NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name="Pause Bot After Inventory Maintenance Failure", action_fn=_pause, aftercast_ms=0
            )
        )


def _targets() -> list[tuple[str, str]]:
    """Every active account as (email, name to show), including this one."""
    targets = [(str(account.AccountEmail), private_account_label(account)) for account in active_accounts()]
    own_email = str(Player.GetAccountEmail() or "").strip()
    if own_email and own_email not in {email for email, _label in targets}:
        targets.append((own_email, display_account_name(str(Player.GetName() or "").strip(), own_email)))
    return targets


def _own_bags(label: str, kits: Kits) -> AccountBags:
    occupied, capacity = Inventory.GetInventorySpace()
    return AccountBags(
        label,
        int(occupied),
        int(capacity),
        sum(int(GLOBAL_CACHE.Inventory.GetModelCount(model_id)) for model_id in kits.id_models),
        int(GLOBAL_CACHE.Inventory.GetModelCount(kits.salvage_model)),
    )
