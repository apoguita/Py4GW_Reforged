"""The seven heroes a bot takes along: choosing them, saving them and adding them to the party."""

from __future__ import annotations

import json
import os
from collections.abc import Generator
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.JsonFactory import JsonFactory
from py4gw.engine.bot_building.steps.behaviour_trees.composite import BTComposite
from py4gw.engine.bot_building.team.hero_names import HERO_INDEX
from py4gw.engine.bot_building.team.hero_names import HERO_LABELS
from py4gw.engine.bot_building.team.hero_names import HERO_OPTIONS
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Party import Party
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

SLOT_COUNT = 7
FILE_SUFFIX = " Heroes.json"

DEFAULT_TEMPLATES: dict[HeroType, str] = {
    HeroType.Norgu: "OQBDAawDSvAIgcQ5ZkAFgZAEBA",
    HeroType.Gwen: "OQhkAsC8gFKzJIHM9MdDBcaG4iB",
    HeroType.Vekk: "OgVDI8gsS5AnATPmOHgCAZAFBA",
    HeroType.MasterOfWhispers: "OABDUshnSyBVBoBKgbhVVfCWCA",
    HeroType.Olias: "OAhjQoGYIP3hhWVVaO5EeDTqNA",
    HeroType.Ogden: "OwUUMsG/E4SNgbE3N3ETfQgZAMEA",
    HeroType.Razah: "OAWjMMgMJPYTr3jLcCNdmZgeAA",
}

_GREY = (0.7, 0.7, 0.7, 1.0)
_YELLOW = (1.0, 0.8, 0.2, 1.0)
_GREEN = (0.6, 0.9, 0.6, 1.0)


@dataclass
class PartyHeroSlot:
    hero_id: int = HeroType.None_.value
    template: str = ""


def normalize_team_size(party_size: int) -> int:
    """The team size to plan for: 4, 6 or 8."""
    if party_size <= 4:
        return 4
    return 6 if party_size <= 6 else 8


def hero_party_already_formed(hero_ids: Sequence[int]) -> bool:
    """True in an outpost, in a loaded party that already has all these heroes."""
    if not hero_ids or not Map.IsOutpost() or not Party.IsPartyLoaded() or Party.GetPartySize() <= 1:
        return False
    present = {int(hero.hero_id) for hero in Party.GetHeroes() or []}
    return all(int(hero_id) in present for hero_id in hero_ids)


class HeroTeam:
    """One bot's hero line-up. Create one per bot and keep it at module level.

    ``document`` saves through JsonFactory, per account. ``file`` saves to a plain
    ``<bot name> Heroes.json`` file, and lets the user copy the team of any other
    such file in the same folder.
    """

    def __init__(
        self,
        *,
        document: str = "",
        file: str = "",
        default_templates: Mapping[HeroType, str] = DEFAULT_TEMPLATES,
    ) -> None:
        if bool(document) == bool(file):
            raise ValueError("HeroTeam needs either a document or a file to save to.")
        self._document = JsonFactory(document) if document else None
        self._file = file
        self._default_templates = default_templates
        self._loaded = False
        self._import_index = 0
        self.slots: list[PartyHeroSlot] = [PartyHeroSlot() for _ in range(SLOT_COUNT)]
        self.unsaved = False
        self.status = ""

    # region Saving
    def load_once(self) -> None:
        """Load the saved team the first time this is called."""
        if not self._loaded:
            self.load()
            self._loaded = True

    def load(self) -> None:
        try:
            raw = self._read()
        except Exception as exc:
            self.status = f"Load error: {exc}"
            return
        if not raw:
            self.status = ""
            return
        self.slots = self._parse(raw)
        self.unsaved = False
        self.status = "Loaded."

    def save(self) -> None:
        payload = [{"hero_id": int(slot.hero_id), "template": slot.template} for slot in self.slots]
        try:
            if self._document is not None:
                self._document.set_json("slots", payload)
            else:
                os.makedirs(os.path.dirname(self._file), exist_ok=True)
                with open(self._file, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=2)
        except Exception as exc:
            self.status = f"Save error: {exc}"
            return
        self.unsaved = False
        self.status = "Saved."

    def reset(self) -> None:
        self.slots = [PartyHeroSlot() for _ in range(SLOT_COUNT)]
        self.unsaved = True
        self.status = "Reset to empty."

    def import_from(self, path: str) -> None:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                self.slots = self._parse(json.load(handle))
        except Exception as exc:
            self.status = f"Import error: {exc}"
            return
        self.unsaved = True
        self.save()
        if not self.unsaved:
            self.status = f"Imported from {_import_label(path)} and saved."

    def _read(self) -> object:
        if self._document is not None:
            return self._document.get_json("slots", [])
        if not os.path.exists(self._file):
            return []
        with open(self._file, "r", encoding="utf-8") as handle:
            return json.load(handle)

    @staticmethod
    def _parse(raw: object) -> list[PartyHeroSlot]:
        slots: list[PartyHeroSlot] = []
        for index in range(SLOT_COUNT):
            entry: dict[str, Any] = raw[index] if isinstance(raw, list) and index < len(raw) else {}
            hero_id = int(entry.get("hero_id", 0) or 0)
            slots.append(
                PartyHeroSlot(
                    hero_id=hero_id if hero_id in HERO_INDEX else 0,
                    template=str(entry.get("template", "") or ""),
                )
            )
        return slots

    def _importable_files(self) -> list[str]:
        folder = os.path.dirname(self._file)
        try:
            files = [os.path.join(folder, name) for name in os.listdir(folder) if name.endswith(FILE_SUFFIX)]
        except OSError:
            return []
        return sorted((path for path in files if os.path.isfile(path)), key=lambda path: os.path.basename(path).lower())

    # endregion

    # region Joining the party
    def chosen(self) -> list[PartyHeroSlot]:
        """The slots to use, in order, without empty slots and repeated heroes."""
        seen: set[int] = set()
        result: list[PartyHeroSlot] = []
        for slot in self.slots:
            hero_id = int(slot.hero_id)
            if hero_id > 0 and hero_id not in seen:
                seen.add(hero_id)
                result.append(slot)
        return result

    def add_heroes(self) -> None:
        for slot in self.chosen():
            GLOBAL_CACHE.Party.Heroes.AddHero(int(slot.hero_id))

    def load_template(self, position: int) -> bool:
        """Load the saved skill bar of the hero at this party position. False when no hero is there."""
        agent_id = GLOBAL_CACHE.Party.Heroes.GetHeroAgentIDByPartyPosition(position)
        if agent_id <= 0:
            return False
        hero_id = GLOBAL_CACHE.Party.Heroes.GetHeroIDByAgentID(agent_id)
        templates = {int(slot.hero_id): slot.template for slot in self.slots if slot.template}
        template = templates.get(hero_id, "")
        if template:
            GLOBAL_CACHE.SkillBar.LoadHeroSkillTemplate(position, template)
        return True

    def form_party(self, bot: Any) -> Generator[Any, Any, None]:
        """Coroutine bots: wait to be alone, then swap in this team. Leave the old party first."""
        for _ in range(8):
            yield from bot.Wait._coro_for_time(250)
            if GLOBAL_CACHE.Party.GetPlayerCount() <= 1:
                break
        GLOBAL_CACHE.Party.Heroes.KickAllHeroes()
        yield from bot.Wait._coro_for_time(500)
        self.add_heroes()
        yield from bot.Wait._coro_for_time(1000)
        for position in range(1, GLOBAL_CACHE.Party.GetHeroCount() + 1):
            if self.load_template(position):
                yield from bot.Wait._coro_for_time(500)

    def form_party_node(self) -> BehaviorTree:
        """Behaviour-tree bots: swap in this team."""

        def _kick() -> BehaviorTree.NodeState:
            GLOBAL_CACHE.Party.Heroes.KickAllHeroes()
            return BehaviorTree.NodeState.SUCCESS

        def _add() -> BehaviorTree.NodeState:
            self.add_heroes()
            return BehaviorTree.NodeState.SUCCESS

        def _load_templates() -> BehaviorTree.NodeState:
            for position in range(1, GLOBAL_CACHE.Party.GetHeroCount() + 1):
                self.load_template(position)
            return BehaviorTree.NodeState.SUCCESS

        return BTComposite.Sequence(
            BehaviorTree.ActionNode(_kick, aftercast_ms=500, name="KickHeroes"),
            BehaviorTree.ActionNode(_add, aftercast_ms=1000, name="AddHeroes"),
            BehaviorTree.ActionNode(_load_templates, aftercast_ms=500, name="LoadTemplates"),
            name="SetupHeroes",
        )

    # endregion

    # region Window
    def draw(self, *, slots_height: float = -1) -> None:
        """Draw the editor. Pass a fixed ``slots_height`` inside a window that resizes to its content."""
        PyImGui.text("Configure up to 7 heroes for Single Account mode.")
        PyImGui.text_colored("Heroes are added in order; duplicates and empty slots are skipped.", _GREY)
        PyImGui.spacing()

        if self.unsaved:
            PyImGui.text_colored("Unsaved changes", _YELLOW)
        elif self.status:
            PyImGui.text_colored(self.status, _GREEN)

        if PyImGui.button("Save", 100, 26):
            self.save()
        PyImGui.same_line(0, 8)
        if PyImGui.button("Reload", 100, 26):
            self.load()
        PyImGui.same_line(0, 8)
        if PyImGui.button("Reset", 100, 26):
            self.reset()
        if self._file:
            self._draw_import()
        PyImGui.separator()

        if PyImGui.begin_child("HeroSlotsChild", (0, slots_height), True):
            for index in range(SLOT_COUNT):
                self._draw_slot(index)
                if index < SLOT_COUNT - 1:
                    PyImGui.separator()
        PyImGui.end_child()

    def draw_tab(self, name: str, size: tuple[float, float]) -> None:
        """Draw the editor inside its own child region."""
        if PyImGui.begin_child(name, size, False):
            self.draw()
        PyImGui.end_child()

    def _draw_import(self) -> None:
        paths = self._importable_files()
        if not paths:
            PyImGui.text_colored("Import Team: save another title bot hero lineup first.", _GREY)
            return
        if self._import_index >= len(paths):
            self._import_index = 0
        self._import_index = PyImGui.combo(
            "Import Team From", self._import_index, [_import_label(path) for path in paths]
        )
        if PyImGui.button("Import Team", 120, 26):
            self.import_from(paths[self._import_index])

    def _draw_slot(self, index: int) -> None:
        slot = self.slots[index]

        PyImGui.text(f"Hero {index + 1}")
        PyImGui.same_line(70.0, 8.0)
        PyImGui.set_next_item_width(PyImGui.get_content_region_avail()[0])
        hero_id = _hero_combo(f"##hero_{index}", slot.hero_id)
        if hero_id != slot.hero_id:
            slot.hero_id = hero_id
            if hero_id == HeroType.None_.value:
                slot.template = ""
            elif not slot.template.strip():
                slot.template = self._default_templates.get(HeroType(hero_id), "")
            self.unsaved = True

        PyImGui.text("Template")
        PyImGui.same_line(0.0, 8.0)
        if PyImGui.small_button(f"Clear##slot_{index}") and (slot.hero_id != HeroType.None_.value or slot.template):
            slot.hero_id = HeroType.None_.value
            slot.template = ""
            self.unsaved = True
        PyImGui.set_next_item_width(PyImGui.get_content_region_avail()[0])
        template = PyImGui.input_text(f"##template_{index}", slot.template)
        if template != slot.template:
            slot.template = template
            self.unsaved = True

    # endregion


def _import_label(path: str) -> str:
    return os.path.basename(path).removesuffix(FILE_SUFFIX).removesuffix(".json")


def _hero_combo(label: str, hero_id: int) -> int:
    current = HERO_INDEX.get(hero_id, 0)
    if PyImGui.begin_combo(label, HERO_LABELS[current], PyImGui.ImGuiComboFlags.NoFlag):
        for index, text in enumerate(HERO_LABELS):
            if PyImGui.selectable(f"{text}##{label}_{index}", index == current, 0, [0.0, 0.0]):
                current = index
        PyImGui.end_combo()
    return int(HERO_OPTIONS[current])
