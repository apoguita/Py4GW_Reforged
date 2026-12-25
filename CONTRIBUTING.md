# Contributing

## Before you write code

Someone has probably built part of it already. Search first:

```
python dev/find.py "enter mission"
```

`docs/CATALOGUE.md` lists every widget and every shared module. Extend what you find. If you can't, say why
in your pull request.

## Where code goes

Everything that runs inside the game is in `apps/py4gw/`. Its `README.md` is the start page.

- **You turn it on in game:** `widgets/`, in the folder named after the part of Guild Wars it is about.
- **Several widgets on one topic need it:** that topic's `_shared/` folder, such as `widgets/endgame/dungeons/_shared/`.
- **It is how a profession fights:** `builds/`
- **It would still make sense without any particular mission, farm or dungeon:** `engine/`

`docs/where-things-live.md` decides the exact folder, for widgets, builds, shared code and data alike. Work down its
tables and stop at the first row that fits.

Code moves into a shared folder when a second widget needs it, in the same change.

```text
apps/py4gw/
  widgets/          Start from _template/; small examples are in system/developer/_examples/
    campaigns/      One folder per campaign: missions, story, leveling, quests, outposts, minigames
    endgame/        Dungeons, elite areas, vanquishing, bounties
    farming/        By what drops: materials, trophies, weapons, tomes, mixed_loot; also festivals and chest runs
    character/      Titles and skills
    party/          team/ has HeroAI and what steers a party; combat/ helps your own character fight
    items/          Inventory, consumables, crafting, trading
    interface/      Map and travel, calendar, chat, the game window
    system/         Keeps Py4GW itself running; developer/ has the tools for writing widgets
  builds/           One folder per profession, one file per skill bar; skills/ has the single skills
  engine/
    bot_building/   BottingTree, Botting, team/, supplies/, recipes; steps/ has move, fight, talk, wait
    systems/        HeroAI, inventory, accounts, System Settings, map overlay, widget loading
    game/           Agents, map, party, items, skills, quests; native/ has the DLL bindings and memory offsets
    basics/         Timers, colours; storage/ saves settings, ui/ has window parts, assets/ has icons and fonts
    game_data/      Facts about the game: ids and names of maps, items, creatures, quests, titles
apps/launcher/      Starts the game with Py4GW
apps/bridge/        Lets other programs talk to the game
dev/                find.py, check.py, catalogue.py and the tests
docs/               How things work
```

`Settings/` and `json/` hold what users save and are not in the repository. `Py4GW_widget_manager.py` stays in the root
because the DLL starts it from there.

## Add a widget

1. Copy `apps/py4gw/widgets/_template/` into the folder in `apps/py4gw/widgets/` that `docs/where-things-live.md` gives.
2. Fill in `widget.json`. Never change `id` afterwards: saved settings depend on it.
   `category` is `Automation` (bots and assistants), `Guild Wars`, `Coding` or `System`; `System` widgets keep
   running when the user pauses the others. `apps/py4gw/engine/systems/widget_loader/widget_manifest.py` describes every field.
3. Put the window in `widget.py`. It is the only file the game loads by itself.
4. Run `python dev/catalogue.py` to add it to the catalogue.

**One folder per mission, farm, dungeon or title.** If a second bot plays the same content, give each bot a
subfolder there. `docs/where-things-live.md` says how to name it:

```text
apps/py4gw/widgets/farming/materials/bones/
  cathedral_of_flames/   widget.json, widget.py
  <another area>/        widget.json, widget.py
```

## Start from the shared part

| To add | Use | Example |
|---|---|---|
| A mission | a `recipe.json` (below) | `campaigns/prophecies/missions/05_borlis_pass` |
| A dungeon for all accounts | `MultiboxDungeonRun` in `apps/py4gw/widgets/endgame/dungeons/_shared/multibox_run.py` | `endgame/dungeons/arachnis_haunt` |
| A dungeon with your own heroes | `HeroDungeonRun` in `apps/py4gw/widgets/endgame/dungeons/_shared/hero_run.py` | `endgame/dungeons/bloodstone_caves` |
| Carrying a torch or staff | `CombatBundle` in `apps/py4gw/widgets/endgame/dungeons/_shared/bundle.py` | `endgame/dungeons/shards_of_orr/botting_tree` |
| A vanquish that only needs a route | a route file (below) | `apps/py4gw/widgets/endgame/vanquishing/_shared/routes/NF_Vabbi/GardenOfSeborhin.py` |
| A vanquish with its own steps, or for all accounts | `MultiboxVanquish` in `apps/py4gw/widgets/endgame/vanquishing/_shared/multibox_vanquish.py` | `endgame/vanquishing/ferndale` |
| A farm for all accounts | `MultiboxFarm` in `apps/py4gw/widgets/farming/_shared/multibox_farm.py` | `farming/weapons/exuros_will`; with a boss: `farming/weapons/briahns_guidance` |
| A title farm | `TitleFarm` in `apps/py4gw/widgets/character/titles/_shared/title_farm.py` | `character/titles/deldrimor/title_farm` |
| A chest run | `ChestRun` in `apps/py4gw/widgets/farming/chest_runs/_shared/chest_runs.py` | `farming/chest_runs` |
| A hero team, summoning everyone | `apps/py4gw/engine/bot_building/team/` | |
| Consumables, restocking | `apps/py4gw/engine/bot_building/supplies/` | |
| A merchant visit in a `Botting` bot | `guild_hall_merchant.py` in `apps/py4gw/engine/bot_building/supplies/` | `character/titles/deldrimor/title_farm` |
| A merchant visit in a `BottingTree` bot | `BagCheck` in `apps/py4gw/engine/bot_building/supplies/bag_check.py` | `character/titles/lightbringer/sulfurous_wastes` |
| Saved options | `SavedOptions` in `apps/py4gw/engine/bot_building/saved_options.py` | `docs/persistence/README.md` |

Examples are in `apps/py4gw/widgets/` unless they say otherwise. A `Botting` bot runs a list of steps; a `BottingTree`
bot runs a behavior tree. New bots use `BottingTree`.

## Add a mission

Every mission has a folder: `apps/py4gw/widgets/campaigns/<campaign>/missions/<number>_<mission>/`. Put a `recipe.json` in it
and delete its `.gitkeep`. The number is its place in the story, such as `03_vizunah_square`. The Missions bot finds it by itself.
A mission outside the story goes in `<campaign>/challenge_missions/`. `docs/automation/behavior-trees/modular-json/architecture.md` lists the step types.

If a recipe can't express the mission, write a `script.py` there instead. It needs `NAME`, `NOTES`, `run(hard_mode, tries)` and
`add_services(tree)`; `campaigns/factions/missions/03_vizunah_square` is the example. Steps every mission needs,
such as travelling and entering, are in `apps/py4gw/widgets/campaigns/_shared/missions/`.

## Add a vanquish route

Make `apps/py4gw/widgets/endgame/vanquishing/_shared/routes/<region>/<Area>.py`. The bots in `endgame/vanquishing/any_area` find it by themselves. Every name in
the file starts with the file's name:

```python
MyArea = [{"bless": (4032, -14621), "path": [(1130, -13809), (-535, -10938)]}]  # the vanquish
MyArea_outpost_path = [(-1398, 14343), (-2100, 14479)]  # out of the outpost
MyArea_ids = {"outpost_id": 428, "map_id": 394}
```

If there is a map in between, add its id as `"transit_id"` and the way through it as `MyArea_transit_path`. A second
one is `transit_id2` and `MyArea_transit_path2`.

A path is a list of points, or a list of parts like the one above. A part can hold `path`, `literal_path` (walk
exactly these points), `bless`, `npc`, `gadget` (each a point), `dialog` (its id), `wait` (ms), `map` (wait for this
map id), `dropbundle` and `followmodel` (`(model_id, range, ms)`), in the order they happen.

## Recover from a wipe

In a `Botting` bot, keep what `AddHeader` returns. It is the step's full name, and the bot can't jump to a
name you typed yourself:

```python
start = bot.States.AddHeader("Start Combat")
bot.Events.OnPartyWipeRestartAt(start)
```

## Import rules

- Imports only go down: `widgets` -> `_shared` -> `builds` -> `engine`.
- Widgets never import each other. A `_shared` folder may only import the `_shared` folders around it.
- Inside `engine`: `bot_building` -> `systems` -> `game` -> `basics`. Two exceptions: `basics/ui` must not import
  `game`, and `basics/storage` and `game` must not import each other.
- Import the module you need, for example `from py4gw.engine.game.Agent import Agent`. There is no file that
  re-exports everything.

## Names

- Name new folders by purpose, in snake_case, never by author. Credit authors in `widget.json`.
- Don't end names in `_src`.
- A "bot" is the thing a user runs. Don't name shared code "bot".

## Before you open a pull request

```
python -m pip install ruff==0.17.8    # once
python -m ruff check .
python dev/catalogue.py               # after changing a widget or shared module
python dev/check.py
python -m unittest discover -s dev/tests
python dev/library_tests
```

Use Python 3.13 or newer. On Windows, type `py` if `python` is not found.

- `dev/tests` starts every bot against a fake game, but only on 32-bit Windows Python (the version the game
  uses). On any other Python that test is skipped, so run it there if you can.
- Put a widget's own tests in a `tests/` folder next to it and run them with `python -m unittest discover -s`
  and that folder.
- `check.py` fails on a new copy of a function that is 8 lines or longer, an import that breaks the rules or
  points at nothing, or a file or folder that `docs/where-things-live.md` has no place for. It only catches exact copies, so searching first still matters.
- Problems older than the checks are listed in `dev/check_baseline.json` and allowed. If you fixed one, run
  `python dev/check.py --update-baseline`. Only use `--accept-new` if a maintainer agrees.
- `python -m ruff check --fix .` fixes most import problems.

- Run Pyright on the files you changed if you have it. The repository still has old errors; don't add any.

None of this proves a bot works in game. Say in the pull request what you ran in game, or that you didn't.
