"""Consumables and gold for a run: the user's choices, their settings, their tab and the steps that use them.

    supplies = RunSupplies(Settings(f"{INI_PATH}/{INI_FILENAME}", "account"))
    supplies.load()                                                # Once the account is known.
    children += supplies.steps()                                   # In the outpost.
    tree.Config.ConfigureUpkeep(consumable_upkeeps=supplies.upkeeps())
    supplies.draw(on_upkeep_change=lambda: configure(tree))        # In the window.
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSET_UPKEEPS
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSUMABLE_UPKEEPS
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

SECTION = "Settings"
CONSETS = tuple(int(model_id) for model_id in CONSET_UPKEEPS)
PCONS = tuple(int(model_id) for model_id in CONSUMABLE_UPKEEPS if int(model_id) not in CONSETS)
HONEYCOMB = int(ModelID.Honeycomb.value)
RESURRECTION_SCROLL = int(ModelID.Scroll_Of_Resurrection.value)
QUANTITIES = dict.fromkeys((*CONSETS, *PCONS), 10) | {RESURRECTION_SCROLL: 25}
NAMES = {int(model.value): model.name.replace("_", " ").replace(" Of ", " of ") for model in ModelID}

KEEP_GOLD = 10_000
SETTLE_MS = 750
OTHER_ACCOUNTS_TIMEOUT_MS = 15_000
ORANGE = (255, 190, 80, 255)
GREY = (200, 200, 200, 255)
BLUE = (150, 190, 255, 255)


def parse_model_id_list(raw: str, allowed: Sequence[int]) -> set[int]:
    """Parse a comma-separated model ID string, keeping only known models.

    Unknown or malformed entries are dropped rather than raising: the INI is
    user-editable and a stray value should not break widget init.
    """
    allowed_set = {int(model_id) for model_id in allowed}
    parsed: set[int] = set()
    for chunk in str(raw or '').split(','):
        text = chunk.strip()
        if not text:
            continue
        try:
            value = int(text)
        except ValueError:
            continue
        if value in allowed_set:
            parsed.add(value)
    return parsed


def serialize_model_id_list(model_ids: set[int]) -> str:
    return ','.join(str(model_id) for model_id in sorted(int(value) for value in model_ids))


@dataclass
class _Group:
    """The conset or the pcons: two switches and a list to pick from."""

    label: str
    models: tuple[int, ...]
    keys: tuple[str, str, str]  # The names of `use`, `restock` and `selected` in the user's settings.
    use: bool = True
    restock: bool = True
    selected: set[int] = field(init=False)

    def __post_init__(self) -> None:
        self.selected = set(self.models)

    def picked(self) -> tuple[int, ...]:
        return tuple(model_id for model_id in self.models if model_id in self.selected)

    def load(self, settings: Settings) -> None:
        use_key, restock_key, selected_key = self.keys
        self.use = settings.get_bool(SECTION, use_key, True)
        self.restock = settings.get_bool(SECTION, restock_key, True)
        stored = settings.get_str(SECTION, selected_key, "")
        if stored.strip():
            self.selected = parse_model_id_list(stored, self.models)

    def save(self, settings: Settings) -> None:
        for key, value in zip(self.keys, (self.use, self.restock, serialize_model_id_list(self.selected))):
            settings.set(SECTION, key, value)

    def draw(self) -> None:
        PyImGui.text(self.label)
        self.use = PyImGui.checkbox(f"Use##{self.label}", self.use)
        PyImGui.same_line(0.0, 12.0)
        self.restock = PyImGui.checkbox(f"Restock from storage##{self.label}", self.restock)
        # Only the part after ### identifies the header, so it stays open while the count changes.
        count = f"{len(self.selected)}/{len(self.models)} selected"
        if not PyImGui.collapsing_header(f"{self.label} items ({count})###{self.label}_items"):
            return
        if self.use:
            PyImGui.text_colored("Only ticked items are used and restocked.", GREY)
        else:
            PyImGui.text_colored("Group is off; selection is remembered.", ORANGE)
        if PyImGui.button(f"Select all##{self.label}"):
            self.selected = set(self.models)
        PyImGui.same_line(0.0, 6.0)
        if PyImGui.button(f"Select none##{self.label}"):
            self.selected = set()
        for model_id in self.models:
            if PyImGui.checkbox(f"{NAMES[model_id]}##{self.label}_{model_id}", model_id in self.selected):
                self.selected.add(model_id)
            else:
                self.selected.discard(model_id)
            if model_id == HONEYCOMB:
                PyImGui.same_line(0.0, 6.0)
                PyImGui.text_colored("(used when the party's morale is low)", BLUE)


class RunSupplies:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.consets = _Group("Consets", CONSETS, ("ActivateConset", "RestockConset", "SelectedConsets"))
        self.pcons = _Group("Pcons", PCONS, ("ActivatePcons", "RestockPcons", "SelectedPcons"))
        self.resurrection_scrolls = True
        self.other_accounts = True
        self.keep_gold = True

    def load(self) -> None:
        self.consets.load(self._settings)
        self.pcons.load(self._settings)
        self.resurrection_scrolls = self._settings.get_bool(SECTION, "RestockScrollOfResurrection", True)
        self.other_accounts = self._settings.get_bool(SECTION, "RestockMultiAccount", True)
        self.keep_gold = self._settings.get_bool(SECTION, "KeepGoldOnAccounts", True)

    def save(self) -> None:
        self.consets.save(self._settings)
        self.pcons.save(self._settings)
        self._settings.set(SECTION, "RestockScrollOfResurrection", self.resurrection_scrolls)
        self._settings.set(SECTION, "RestockMultiAccount", self.other_accounts)
        self._settings.set(SECTION, "KeepGoldOnAccounts", self.keep_gold)

    def upkeeps(self) -> tuple[int, ...]:
        """What to use during the run."""
        return tuple(model_id for group in (self.consets, self.pcons) if group.use for model_id in group.picked())

    def restock_items(self) -> tuple[tuple[int, int], ...]:
        """(model ID, quantity) to carry at the start of a run."""
        models = [model_id for group in (self.consets, self.pcons) if group.restock for model_id in group.picked()]
        if self.resurrection_scrolls:
            models.append(RESURRECTION_SCROLL)
        return tuple((model_id, QUANTITIES[model_id]) for model_id in models)

    def steps(self) -> list[BehaviorTree]:
        """Subtrees, so that every run looks at the choices again."""
        return [
            BT.Subtree(name="Restock Consumables", subtree_fn=lambda _node: self._restock()),
            BT.Subtree(name="Restock Other Accounts", subtree_fn=lambda _node: self._restock_other_accounts()),
            BT.Subtree(name="Keep Gold On Accounts", subtree_fn=lambda _node: self._level_gold()),
        ]

    def _restock(self) -> BehaviorTree:
        items = self.restock_items()
        if not items:
            return BT.Succeeder("Restock Disabled")
        return BT.Sequence(
            name="Restock Passes",
            children=[
                BT.RestockItemsFromList(items, allow_missing=True),
                BT.Subtree(name="Restock Again If Short", subtree_fn=lambda _node: self._restock_again()),
            ],
        )

    def _restock_again(self) -> BehaviorTree:
        """Right after a load the storage can still look empty, which made the first items go missing."""
        items = self.restock_items()
        if all(GLOBAL_CACHE.Inventory.GetModelCount(model_id) >= quantity for model_id, quantity in items):
            return BT.Succeeder("Consumables Already Stocked")
        return BT.Sequence(
            name="Settle And Retry",
            children=[BT.Wait(duration_ms=SETTLE_MS), BT.RestockItemsFromList(items, allow_missing=True)],
        )

    def _restock_other_accounts(self) -> BehaviorTree:
        items = self.restock_items()
        if not self.other_accounts or not items:
            return BT.Succeeder("Remote Restock Disabled")
        return RoutinesBT.Shared.RestockItems(
            items,
            party_only=True,
            include_self=False,
            refs_blackboard_prefix="remote_restock_refs",
            timeout_ms=OTHER_ACCOUNTS_TIMEOUT_MS,
            log=True,
        )

    def _level_gold(self) -> BehaviorTree:
        """Put gold in storage or take it out until every account carries the same amount."""
        if not self.keep_gold:
            return BT.Succeeder("Keep Gold Disabled")
        return BT.Sequence(
            name="Level The Gold",
            children=[
                BT.EqualizeGold(target_gold=KEEP_GOLD),
                RoutinesBT.Shared.EqualizeGold(
                    KEEP_GOLD, include_self=False, timeout_ms=OTHER_ACCOUNTS_TIMEOUT_MS, log=True
                ),
            ],
        )

    def _choices(self) -> tuple[object, ...]:
        return self.upkeeps(), self.restock_items(), self.other_accounts, self.keep_gold, self._group_choices()

    def _group_choices(self) -> tuple[object, ...]:
        return tuple((group.use, group.restock, frozenset(group.selected)) for group in (self.consets, self.pcons))

    def draw(self, on_upkeep_change: Callable[[], None]) -> None:
        """``on_upkeep_change`` gives `upkeeps` to the bot again. Restocking changes from the next run on."""
        before = self._choices()
        upkeeps = self.upkeeps()
        PyImGui.text_wrapped(
            "The bot uses consumables from the bags. Restocking takes them out of storage before a run, "
            "so keep a few bag slots free."
        )
        for group in (self.consets, self.pcons):
            PyImGui.separator()
            group.draw()
        PyImGui.separator()
        self.resurrection_scrolls = PyImGui.checkbox(
            "Restock Scrolls of Resurrection from storage", self.resurrection_scrolls
        )
        self.other_accounts = PyImGui.checkbox("Also restock the other accounts in the party", self.other_accounts)
        self.keep_gold = PyImGui.checkbox(f"Keep {KEEP_GOLD} gold on every account", self.keep_gold)
        PyImGui.text_wrapped("The other accounts need the Messaging widget.")
        PyImGui.separator()
        PyImGui.text(f"In use: {len(self.upkeeps())} items. Restocked per run: {len(self.restock_items())} items.")
        if self._choices() != before:
            self.save()
        if self.upkeeps() != upkeeps:
            on_upkeep_change()
