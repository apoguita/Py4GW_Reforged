"""One saved hero line-up for each party size, for bots that visit towns with different size limits."""

from __future__ import annotations

import json
import os

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.bot_building.team.hero_names import HERO_INDEX
from py4gw.engine.bot_building.team.hero_names import HERO_LABELS
from py4gw.engine.bot_building.team.hero_names import HERO_OPTIONS
from py4gw.engine.bot_building.team.hero_team import DEFAULT_TEMPLATES
from py4gw.engine.bot_building.team.hero_team import PartyHeroSlot
from py4gw.engine.bot_building.team.hero_team import hero_party_already_formed
from py4gw.engine.bot_building.team.hero_team import normalize_team_size
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.hero_enums import HeroType

HERO_GUARD = 1  # The heroes' "Guard" stance.
DEFAULT_HEROES: dict[int, tuple[HeroType, ...]] = {
    4: (HeroType.Gwen, HeroType.Vekk, HeroType.Olias),
    6: (HeroType.Gwen, HeroType.Norgu, HeroType.MasterOfWhispers, HeroType.Olias, HeroType.Razah),
    8: (
        HeroType.Norgu,
        HeroType.Gwen,
        HeroType.Vekk,
        HeroType.MasterOfWhispers,
        HeroType.Olias,
        HeroType.Razah,
        HeroType.Ogden,
    ),
}
TEMPLATES = DEFAULT_TEMPLATES | {
    HeroType.Xandra: DEFAULT_TEMPLATES[HeroType.Razah],
    HeroType.ZhedShadowhoof: DEFAULT_TEMPLATES[HeroType.Vekk],
}


def _defaults() -> dict[int, list[PartyHeroSlot]]:
    return {
        size: [PartyHeroSlot(hero.value, TEMPLATES[hero]) for hero in heroes]
        for size, heroes in DEFAULT_HEROES.items()
    }


class HeroFormations:
    """Create one per bot, use `slots(4 | 6 | 8)`, and show `draw()` in a tab."""

    def __init__(self, file: str) -> None:
        self._file = file
        self._formations = _defaults()
        self._loaded = False
        self.unsaved = False
        self.status = ""

    def slots(self, team_size: int) -> list[PartyHeroSlot]:
        self._load_once()
        if len(self._formations.get(team_size, ())) != len(DEFAULT_HEROES[team_size]):
            self._formations[team_size] = _defaults()[team_size]
        return self._formations[team_size]

    def setup_step(self, bot_name: str) -> BehaviorTree:
        """Form the team for the town the player is in, and load its skill bars. A complete team is kept.

        The town decides the team size, so build this when the step runs:
        ``BT.Subtree("Setup Hero Team", lambda _node: formations.setup_step(BOT_NAME))``.
        """
        try:
            team_size = normalize_team_size(Map.GetMaxPartySize())
        except Exception:  # The map can be unreadable just after loading.
            team_size = 8
        templates: dict[int, str] = {}
        for slot in self.slots(team_size):
            if slot.hero_id > 0:
                templates.setdefault(int(slot.hero_id), slot.template.strip())
        heroes = list(templates)
        return BT.Selector(
            name="HeroPartySetup",
            children=[
                BT.Sequence(
                    name="HeroTeamAlreadyFormed?",
                    children=[
                        BehaviorTree(
                            BehaviorTree.ConditionNode(
                                name="HeroTeamAlreadyFormed?", condition_fn=lambda _node: hero_party_already_formed(heroes)
                            )
                        ),
                        BT.LogMessage("Hero team already formed - skipping leave party", module_name=bot_name),
                    ],
                ),
                BT.Sequence(
                    name="Form Hero Team",
                    children=[
                        BT.CreateParty(hero_ids=heroes, log=False),
                        BT.Wait(1000),
                        *[
                            BT.LoadHeroSkillbar(position, template)
                            for position, template in enumerate(templates.values(), start=1)
                            if template
                        ],
                        RoutinesBT.Party.ForceHeroState(HERO_GUARD),
                    ],
                ),
            ],
        )

    def reset(self) -> None:
        self._formations = _defaults()
        self.unsaved = True
        self.status = "Party presets reset to defaults. Save to keep them."

    def _load_once(self) -> None:
        if not self._loaded:
            self.load()

    def load(self) -> None:
        self._loaded = True
        self._formations = _defaults()
        if not os.path.exists(self._file):
            self.unsaved = False
            self.status = "Nothing saved yet. Using the defaults."
            return
        try:
            with open(self._file, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            for size, entries in saved.items():
                count = len(DEFAULT_HEROES.get(int(size), DEFAULT_HEROES[8]))
                slots = [PartyHeroSlot(int(entry.get("hero_id", 0)), str(entry.get("template", ""))) for entry in entries]
                self._formations[int(size)] = (slots + [PartyHeroSlot() for _ in range(count)])[:count]
        except Exception:
            self._formations = _defaults()
            self.status = "Failed to load party formation config. Using defaults."
            self.unsaved = True

    def save(self) -> None:
        payload = {
            str(size): [{"hero_id": slot.hero_id, "template": slot.template} for slot in slots]
            for size, slots in self._formations.items()
        }
        try:
            os.makedirs(os.path.dirname(self._file), exist_ok=True)
            with open(self._file, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, sort_keys=True)
                handle.write("\n")
        except Exception:
            self.unsaved = True
            self.status = "Failed to save party formation."
            return
        self.unsaved = False
        self.status = "Party formation saved."

    def draw(self) -> None:
        self._load_once()
        if self.unsaved:
            PyImGui.text_colored("Unsaved party changes", (1.0, 0.8, 0.2, 1.0))
        elif self.status:
            PyImGui.text_colored(self.status, (0.6, 0.9, 0.6, 1.0))
        if PyImGui.button("Save Party Formation"):
            self.save()
        PyImGui.same_line(0.0, 8.0)
        if PyImGui.button("Reload Saved"):
            self.load()
        PyImGui.same_line(0.0, 8.0)
        if PyImGui.button("Reset Defaults"):
            self.reset()
        PyImGui.separator()
        if PyImGui.begin_tab_bar("PartyFormationTabs"):
            for team_size in DEFAULT_HEROES:
                if PyImGui.begin_tab_item(f"Team of {team_size}"):
                    for index in range(len(DEFAULT_HEROES[team_size])):
                        self._draw_slot(team_size, index)
                        PyImGui.separator()
                    PyImGui.end_tab_item()
            PyImGui.end_tab_bar()

    def _draw_slot(self, team_size: int, index: int) -> None:
        slot = self.slots(team_size)[index]
        PyImGui.text(f"Hero {index + 1}")
        PyImGui.same_line(90.0, 8.0)
        current = HERO_INDEX.get(int(slot.hero_id), 0)
        chosen = PyImGui.combo(f"##party_hero_{team_size}_{index}", current, HERO_LABELS)
        if chosen != current:
            hero = HERO_OPTIONS[chosen]
            slot.hero_id = int(hero.value)
            slot.template = "" if hero == HeroType.None_ else TEMPLATES.get(hero, slot.template)
            self.unsaved = True
        PyImGui.text("Template")
        PyImGui.same_line(90.0, 8.0)
        template = PyImGui.input_text(f"##party_template_{team_size}_{index}", slot.template)
        if template != slot.template:
            slot.template = template
            self.unsaved = True
