# Start here

Everything that runs inside the game is in one of three folders:

```text
apps/py4gw/
  widgets/    Everything you can turn on in game. Most changes happen here
  builds/     How each profession fights: one file per skill bar
  engine/     How it works underneath
    game_data/      Facts about the game: maps, items, creatures, quests, titles and their ids
    basics/         Nothing to do with the game: colours, timers, saved settings, window parts, icons and fonts
    game/           Reads and controls Guild Wars: agents, maps, party, items, skills
    systems/        Features many widgets rely on: HeroAI, looting, salvaging, the widget menu
    bot_building/   Ready-made bot actions: travel, fight, talk, form a party, restock
```

`widgets/` is grouped by what you want to do in the game:

```text
widgets/
  campaigns/    Per campaign: missions, story, leveling, quests, outposts, minigames
  endgame/      Dungeons, elite areas, vanquishing, bounties
  farming/      Materials, trophies, weapons, tomes, festivals, chest runs
  character/    Titles and skills
  party/        team/ has HeroAI and what steers a party; combat/ helps your own character fight
  items/        Inventory, consumables, crafting, trading
  interface/    Map and travel, calendar, chat, the game window
  system/       Py4GW itself, and developer tools
```

## Which folder does my widget go in?

`docs/where-things-live.md` decides, for widgets, builds, shared code and data alike. In short:

1. Say in one sentence what the player switches it on for. That is the first sentence of its `description`.
2. Go down the table there and stop at the first row that fits.

If each run plays one place to its end, such as a mission, dungeon or vanquish, it goes with that place, even when you
do it for the loot or a title.

## I want to add...

| What | Where | Copy or use |
|---|---|---|
| A mission | `widgets/campaigns/<campaign>/missions/<number>_<mission>/` | `campaigns/prophecies/missions/05_borlis_pass` |
| A dungeon | `widgets/endgame/dungeons/<dungeon>/` | `endgame/dungeons/arachnis_haunt` |
| A leveling or story bot | `widgets/campaigns/<campaign>/leveling/` or `story/` | `campaigns/nightfall/leveling/character_leveler` |
| A farm | `widgets/farming/`, by what drops: `materials/`, `trophies/`, `weapons/`, `tomes/`, `mixed_loot/` | `farming/weapons/exuros_will` |
| Something for a festival | `widgets/farming/festivals/<festival>/` | `farming/festivals/halloween/mobstoppers` |
| A chest run | `widgets/farming/chest_runs/` | `farming/chest_runs/pongmei_valley` |
| A title | `widgets/character/titles/<title>/` | `character/titles/deldrimor/title_farm` |
| A vanquish | `widgets/endgame/vanquishing/_shared/routes/<region>/` | `NF_Vabbi/GardenOfSeborhin.py` |
| A run to a new outpost | `widgets/campaigns/_shared/outposts/maps/<region>/` | |
| A build for a profession | `builds/<profession>/<pair>/`, such as `builds/assassin/a_me/` | `builds/_template/build_template.py` |
| Anything else | see `docs/where-things-live.md` | `widgets/_template` |
| Something several dungeon bots need | `widgets/endgame/dungeons/_shared/` (every topic can have one) | |
| Something any bot needs | `engine/bot_building/`: `botting_tree/steps/`, `supplies/` or `team/` | |
| A map, item, creature or quest id | `engine/game_data/` | |

## Three rules

1. **Search first:** `python dev/find.py "enter mission"`. `docs/CATALOGUE.md` lists everything there is.
2. **Widgets never import each other.** They can use the `_shared` folders, `builds` and `engine`.
3. **PvE only.** Nothing here plays against other players.

`CONTRIBUTING.md` in the root has the details.
