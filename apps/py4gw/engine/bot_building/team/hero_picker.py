"""The Party tab of multibox bots: which heroes to add after every account has been invited."""

from __future__ import annotations

from collections.abc import Sequence

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.team.hero_names import HERO_INDEX
from py4gw.engine.bot_building.team.hero_names import HERO_LABELS
from py4gw.engine.bot_building.team.hero_names import HERO_OPTIONS


class PartyHeroPicker:
    """Heroes without skill templates, saved as ``<section>/HeroSlotN`` in the bot's settings.

    The choice is read when the party is formed, so changing it needs no restart. For
    heroes with their own skill templates use ``HeroTeam`` instead.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        section: str = "Party",
        slot_count: int = 7,
        default_heroes: Sequence[int] = (),
    ) -> None:
        self._settings = settings
        self._section = section
        self._defaults = [*(int(hero) for hero in default_heroes), *([0] * slot_count)][:slot_count]
        self._slots: list[int] = []

    def _load(self) -> list[int]:
        if not self._slots:
            for index, default in enumerate(self._defaults):
                hero_id = int(self._settings.get_int(self._section, self._key(index), default) or 0)
                self._slots.append(hero_id if hero_id in HERO_INDEX else 0)
        return self._slots

    @staticmethod
    def _key(index: int) -> str:
        return f"HeroSlot{index + 1}"

    def _set(self, index: int, hero_id: int) -> None:
        self._slots[index] = hero_id
        self._settings.set(self._section, self._key(index), hero_id)

    def selected_hero_ids(self) -> list[int]:
        """The chosen heroes in slot order, without empty slots and repeats."""
        return list(dict.fromkeys(hero_id for hero_id in self._load() if hero_id > 0))

    def clear(self) -> None:
        for index, hero_id in enumerate(self._load()):
            if hero_id:
                self._set(index, 0)

    def draw_tab(self) -> None:
        PyImGui.text("Heroes added when CreateParty runs")
        PyImGui.separator()
        PyImGui.text("Leave every slot <Empty> to add no heroes.")
        PyImGui.text("Heroes are added in slot order; duplicate selections are ignored.")
        PyImGui.spacing()

        for index, hero_id in enumerate(self._load()):
            current = HERO_INDEX.get(hero_id, 0)
            chosen = int(PyImGui.combo(f"Hero {index + 1}##PartyHeroPicker{index + 1}", current, HERO_LABELS))
            if chosen != current:
                self._set(index, int(HERO_OPTIONS[max(0, min(chosen, len(HERO_OPTIONS) - 1))]))

        PyImGui.spacing()
        PyImGui.separator()
        names = [HERO_LABELS[HERO_INDEX[hero_id]] for hero_id in self.selected_hero_ids()]
        PyImGui.text(f"Selected: {', '.join(names) or 'none'}")
        if PyImGui.button("Clear Party Heroes##PartyHeroPickerClear"):
            self.clear()

    def create_party_node(
        self, *, multibox_invite: bool = True, timeout_ms: int = 30_000, log: bool = True
    ) -> BehaviorTree:
        """Form the party with the heroes chosen at that moment."""
        return BT.Subtree(
            name="Create Party From Party Tab",
            subtree_fn=lambda _node: BT.CreateParty(
                hero_ids=self.selected_hero_ids(),
                multibox_invite=multibox_invite,
                timeout_ms=timeout_ms,
                log=log,
            ),
        )
