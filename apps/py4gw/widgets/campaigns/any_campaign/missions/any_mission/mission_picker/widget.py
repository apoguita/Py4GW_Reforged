"""Missions: pick a mission and the bot plays it.

Every mission has one folder, ``campaigns/<campaign>/missions/<number>_<mission>/``. The picker finds a
``recipe.json`` or ``script.py`` there by itself. A script has ``NAME``, ``NOTES``, ``run(hard_mode, tries)`` and
``add_services(tree)``. The folder may also hold a bot of its own (``widget.json`` and ``widget.py``).
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import ModuleType

import PyImGui

from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.widgets.campaigns._shared.missions import consumables
from py4gw.widgets.campaigns._shared.missions import tooltip as mission_tooltip
from py4gw.widgets.campaigns.any_campaign.missions.any_mission.mission_picker import recipe
from py4gw.widgets.campaigns.any_campaign.missions.any_mission.mission_picker import settings

BOT_NAME = "Missions"
CAMPAIGNS_FOLDER = Path(__file__).parents[4]
Source = Path | ModuleType
CAMPAIGNS = {
    "prophecies": "Prophecies",
    "factions": "Factions",
    "nightfall": "Nightfall",
    "eye_of_the_north": "Eye of the North",
}


def find_missions() -> dict[str, dict[str, Source]]:
    """Campaign -> mission name -> recipe file or script, in the order of the story."""
    found: dict[str, dict[str, Source]] = {}
    for campaign_folder, campaign in CAMPAIGNS.items():
        missions: dict[str, Source] = {}
        for folder in sorted((CAMPAIGNS_FOLDER / campaign_folder / "missions").iterdir()):  # 01_..., 02_...
            recipe_file = folder / "recipe.json"
            if recipe_file.is_file():
                missions[str(json.loads(recipe_file.read_text(encoding="utf-8-sig"))["name"])] = recipe_file
            elif (folder / "script.py").is_file():
                script = importlib.import_module(
                    f"py4gw.widgets.campaigns.{campaign_folder}.missions.{folder.name}.script"
                )
                missions[script.NAME] = script
        found[campaign] = missions
    return found


MISSIONS = find_missions()
campaign = next(iter(MISSIONS))
selected = next(iter(MISSIONS[campaign]))
tree: BottingTree | None = None  # the selected mission's bot
tree_mission = ""
applied_options: consumables.Options | None = None


def build_tree(name: str, source: Source) -> BottingTree:
    if isinstance(source, Path):
        return recipe.build_tree(BOT_NAME, name, source)
    return BottingTree.Create(
        BOT_NAME,
        # Hard mode and tries are read when the mission starts.
        main_routine=[(name, lambda: source.run(hard_mode=settings.hard_mode(), tries=settings.tries()))],
        routine_name=name,
    )


def current_tree() -> BottingTree:
    """The selected mission's bot. A new one is made only when the choice changes."""
    global tree, tree_mission, applied_options

    if tree is None or tree_mission != selected:
        tree = build_tree(selected, MISSIONS[campaign][selected])
        tree_mission, applied_options = selected, None
    return tree


def apply_options(bot: BottingTree, script: ModuleType) -> None:
    """Put the Mission Options on the bot when they change (between ticks: it rebuilds the services)."""
    global applied_options

    options = settings.options()
    if options != applied_options:
        consumables.configure(bot, options, services=[script.add_services])
        applied_options = options
    consumables.renew_leases(bot)


def draw_picker() -> None:
    global campaign, selected

    PyImGui.begin_disabled(tree is not None and tree.IsStarted())
    campaigns = list(MISSIONS)
    picked = campaigns[PyImGui.combo("Campaign", campaigns.index(campaign), campaigns)]
    if picked != campaign:
        campaign, selected = picked, next(iter(MISSIONS[picked]))
    names = list(MISSIONS[campaign])
    selected = names[PyImGui.combo("Mission", names.index(selected), names)]
    PyImGui.end_disabled()


def tooltip() -> None:
    source = MISSIONS[campaign][selected]
    if isinstance(source, ModuleType):
        mission_tooltip.draw(selected, source.NOTES)
    else:
        PyImGui.set_tooltip(f"Plays {selected} from its outpost, with heroes picked by priority.")


def main() -> None:
    bot = current_tree()
    source = MISSIONS[campaign][selected]
    tabs = []
    if isinstance(source, ModuleType):  # Recipes set their own party and don't read the options.
        apply_options(bot, source)
        tabs.append(("Mission Options", settings.draw_tab))
    try:
        bot.tick()
    except Exception:
        bot.Stop()  # Give the account back before the error is reported.
        raise
    bot.UI.draw_window(additional_ui=draw_picker, extra_tabs=tabs)


def on_disable() -> None:
    """main() is no longer called, so a running bot would never hand the account back."""
    if tree is not None:
        tree.Stop()
