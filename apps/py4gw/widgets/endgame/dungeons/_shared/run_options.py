"""The Config and Restock tabs of a multibox dungeon bot, and the steps that apply them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.shared import BTShared
from py4gw.engine.bot_building.supplies.bag_check import BagLimits
from py4gw.engine.bot_building.supplies.restock_ui import DEFAULT_RESTOCK_DEFAULTS
from py4gw.engine.bot_building.supplies.restock_ui import DEFAULT_RESTOCK_ITEM_DEFINITIONS
from py4gw.engine.bot_building.supplies.restock_ui import draw_restock_group_grid
from py4gw.engine.bot_building.supplies.restock_ui import load_restock_quantities
from py4gw.engine.bot_building.supplies.restock_ui import save_restock_quantities

RESTOCK_GROUPS = ("Conset", "Personal PCons", "Morale", "Summoning")


@dataclass
class Toggle:
    """One checkbox. ``key`` is its name in the settings file, so never rename a key."""

    key: str
    label: str
    heading: str = ""
    help: str = ""
    # Saved files from before this toggle existed take the value of this other toggle.
    default_from: str = ""
    on: bool = True


class RunOptions:
    """What the user chose. Read ``options.on("HardMode")``, or the named properties below."""

    def __init__(
        self,
        settings: Settings,
        *,
        section: str = "Settings",
        conset_key: str = "ActivateConset",
        pcons_key: str = "ActivatePcons",
        extra_toggles: Sequence[Toggle] = (),
    ) -> None:
        self._settings = settings
        self._section = section
        self._conset_key = conset_key
        self._pcons_key = pcons_key
        self._loaded = False
        self.bag_limits = BagLimits(settings, section)
        self.restock_quantities: dict[int, int] = dict(DEFAULT_RESTOCK_DEFAULTS)
        self._toggles: dict[str, Toggle] = {
            toggle.key: toggle
            for toggle in (
                Toggle("HardMode", "Hard Mode (HM)"),
                *extra_toggles,
                Toggle("RestockConset", "Restock conset from storage", "Conset"),
                Toggle(conset_key, "Activate / maintain conset"),
                Toggle("RestockPcons", "Restock pcons from storage", "Personal consumables"),
                Toggle(pcons_key, "Activate / maintain pcons"),
                Toggle(
                    "RestockMoraleCons",
                    "Restock morale cons from storage",
                    "Morale consumables (party-wide)",
                    default_from="RestockPcons",
                ),
                Toggle(
                    "ActivateMoraleCons",
                    "Activate / maintain morale cons",
                    help="Four-Leaf Clover below 100 morale; Honeycomb below 110. Independent of personal PCons.",
                    default_from=pcons_key,
                ),
                Toggle("UseSummoningStone", "Use summoning stones", "Summoning stones"),
                Toggle("AutoLoot", "Auto loot", "Loot"),
            )
        }

    # region Reading

    def on(self, key: str) -> bool:
        self.load_once()
        return self._toggles[key].on

    @property
    def hard_mode(self) -> bool:
        return self.on("HardMode")

    @property
    def use_conset(self) -> bool:
        return self.on(self._conset_key)

    @property
    def use_pcons(self) -> bool:
        return self.on(self._pcons_key)

    @property
    def use_morale_cons(self) -> bool:
        return self.on("ActivateMoraleCons")

    @property
    def use_summoning_stone(self) -> bool:
        return self.on("UseSummoningStone")

    @property
    def auto_loot(self) -> bool:
        return self.on("AutoLoot")

    # endregion

    # region Saving

    def load_once(self) -> None:
        if self._loaded:
            return
        for toggle in self._toggles.values():
            default = self._toggles[toggle.default_from].on if toggle.default_from else toggle.on
            toggle.on = self._settings.get_bool(self._section, toggle.key, default)
        self.bag_limits.load()
        self.restock_quantities = load_restock_quantities(self._settings, self._section)
        self._loaded = True

    def save(self) -> None:
        for toggle in self._toggles.values():
            self._settings.set(self._section, toggle.key, toggle.on)
        self.bag_limits.save()
        save_restock_quantities(self._settings, self._section, self.restock_quantities)

    # endregion

    # region Steps

    def difficulty_node(self) -> BehaviorTree:
        return BT.Subtree(
            name="Apply Selected Difficulty", subtree_fn=lambda _node: BT.SetHardMode(self.hard_mode, log=True)
        )

    def restock_node(self) -> BehaviorTree:
        """Every account in the party tops itself up from its own storage."""

        def _build(_node: BehaviorTree.Node) -> BehaviorTree:
            wanted = [
                (model_id, quantity)
                for group, _label, model_id, _key, default in DEFAULT_RESTOCK_ITEM_DEFINITIONS
                if self._restocks(group) and (quantity := self.restock_quantities.get(model_id, default)) > 0
            ]
            if not wanted:
                return BT.Succeeder("RestockDisabled")
            return BTShared.RestockItems(
                wanted,
                party_only=True,
                include_self=True,
                allow_missing=True,
                refs_blackboard_prefix="dungeon_restock_item",
                timeout_ms=30_000,
                poll_interval_ms=100,
                log=True,
            )

        return BT.Subtree(name="Restock Selected Consumables", subtree_fn=_build)

    def _restocks(self, group: str) -> bool:
        return self.on(
            {
                "Conset": "RestockConset",
                "Personal PCons": "RestockPcons",
                "Morale": "RestockMoraleCons",
                "Summoning": "UseSummoningStone",
            }[group]
        )

    # endregion

    # region Tabs

    def draw_config(self) -> None:
        self.load_once()
        changed = False
        for toggle in self._toggles.values():
            if toggle.heading:
                PyImGui.separator()
                PyImGui.text(toggle.heading)
            value = PyImGui.checkbox(toggle.label, toggle.on)
            changed = changed or value != toggle.on
            toggle.on = value
            if toggle.help:
                PyImGui.text_wrapped(toggle.help)
        PyImGui.separator()
        PyImGui.text("Inventory maintenance")
        if self.bag_limits.draw() or changed:
            self.save()

    def draw_restock(self) -> None:
        self.load_once()
        PyImGui.text("Restock targets per account")
        PyImGui.text_wrapped(
            "Every account in the party tops itself up to these amounts from its own Xunlai storage. "
            "0 disables an item. Hover an icon for its name and state."
        )
        changed = False
        for group in RESTOCK_GROUPS:
            items = [
                (label, model_id, default)
                for item_group, label, model_id, _key, default in DEFAULT_RESTOCK_ITEM_DEFINITIONS
                if item_group == group
            ]
            if draw_restock_group_grid(
                group, items, self.restock_quantities, group_enabled=self._restocks(group), columns=4, icon_size=48.0
            ):
                changed = True
        PyImGui.separator()
        PyImGui.text_wrapped("The Config tab decides which groups are restocked. Turning one off keeps its amounts.")
        if changed:
            self.save()

    # endregion
