# Where things live

Status: current. `python dev/check.py` checks the folder names in it

This page decides the place of every file. Work through a table from the top and **stop at the first row that fits**.
If no row fits, don't pick the nearest one: add a row here first, in the same change.

**PvE only.** The test: *is another player an opponent?* If so, it has no place here. That rules out arenas, Heroes'
Ascent, Guild versus Guild, Alliance Battles, Fort Aspenwood, Jade Quarry, Costume Brawl, Dragon Arena, Rollerbeetle
Racing and snowball fights between players. Fights against NPCs are fine wherever they happen, such as Zaishen
Challenge, Zaishen Elite and Snowball Dominance. So is spending Balthazar faction on PvE skills.

## 1. Which part of the repository

| # | It is... | Place |
|---|---|---|
| 1 | Written by a program separately for each player: settings, logs, caches | Never committed |
| 2 | Tied to one spot by a tool that looks for it there | That spot. Root: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `CLAUDE.md`, `Py4GW.dll`, `Py4GW_widget_manager.py`, `pyproject.toml`, `pyrightconfig.json`, `.gitignore`. Also `.github/` |
| 3 | A document | `docs/<topic>/`, `docs/` itself if it is about the whole repository, or a `README.md` in the folder it explains |
| 4 | Only for checking, searching or testing the repository | `dev/`. Tests of one widget or one program stay in its folder |
| 5 | Part of a program that runs outside the game | `apps/<program>/` |
| 6 | A widget: a player can switch it on in game. Also the ones to copy from, `_template` and `_examples` | `apps/py4gw/widgets/`, sections 2 to 4 |
| 7 | Code that fights with particular skills or one skill bar, or a helper made for such code, even if a widget sets it up. The machinery that finds and runs builds is row 8, HeroAI with its own rules per skill is row 8, and so are template codes | `apps/py4gw/builds/`, section 5 |
| 8 | Code or data used by the above | Section 6 |

## 2. The purpose of a widget

The first sentence of `description` in `widget.json` states **one purpose: what the player switches it on for.** That
sentence decides the folder. What else happens along the way doesn't count: a chest run also raises Treasure Hunter, a
crafting helper also walks to the crafter.

- If the sentence names two purposes, the first one counts. Rewrite it so that it names one.
- A widget that only sets up or extends one other widget goes next to that widget.
- When a widget covers several things of one kind, write `any_...` in the place of each name that varies:
  `campaigns/prophecies/missions/any_mission/`, `campaigns/any_campaign/missions/any_mission/`,
  `endgame/dungeons/any_dungeon/`, `endgame/elite_areas/any_elite_area/`, `endgame/vanquishing/any_area/`,
  `campaigns/any_campaign/minigames/any_game/`, `farming/festivals/any_festival/`, `character/titles/any_title/`.

## 3. Which folder

| # | The purpose is... | Place |
|---|---|---|
| 1 | Py4GW itself: its settings, its looks, or a service other widgets need | `system/` |
| 2 | Writing or debugging widgets | `system/developer/` |
| 3 | Something that only works, or is only worth doing, while a festival is on | `farming/festivals/<festival>/` |
| 4 | Killing a boss for a bounty quest (Zaishen, Wanted by the Shining Blade) | `endgame/bounties/` |
| 5 | One **place** from section 4: each run plays one place to its end, or the widget helps you do that | That place |
| 6 | A title or the points behind it (reputation, Kurzick or Luxon faction): raising, spending, tracking or protecting. Not Treasure Hunter by opening chests: that is a chest run, row 12 | `character/titles/<title>/` |
| 7 | Skills, professions and attributes of your own character: learning, looking up, or saving and loading templates | `character/skills/` |
| 8 | Heroes: unlocking or outfitting them | `character/heroes/` |
| 9 | Catching or raising pets | `character/pets/` |
| 10 | The Hall of Monuments | `character/hall_of_monuments/` |
| 11 | Keeping to the rules of a special mode of a character (Dhuum's Covenant, Melandru's Accord, Reforged Mode) | `character/modes/` |
| 12 | Going out for items or gold: the widget does the run | `farming/<kind>/`, below |
| 13 | Any other handling of items: picking up while you play, using, making, trading, storing, viewing | `items/<kind>/`, below |
| 14 | Playing part of a dungeon or an elite area, such as one quest or the first rooms | That place |
| 15 | Gaining levels or experience | `campaigns/<campaign>/leveling/` |
| 16 | Unlocking outposts | `campaigns/<campaign>/outposts/` |
| 17 | Playing the story: several missions or primary quests in a row | `campaigns/<campaign>/story/` |
| 18 | Any other quests: playing, showing or helping with them | `campaigns/<campaign>/quests/` |
| 19 | Leading, following, commanding or watching a party, heroes or your other accounts | `party/team/` |
| 20 | Your own character in a fight: casting, targeting, or showing effects, recharge and damage | `party/combat/` |
| 21 | Finding your way: maps, routes on screen, travel | `interface/map/` |
| 22 | Chat, friends or the guild | `interface/chat_and_guild/` |
| 23 | Dates and times: events, resets, how long a run takes | `interface/calendar_and_timers/` |
| 24 | How the game itself is shown and started: window, frame rate, camera, hiding parts of the interface, log-in, character selection | `interface/client/` |

**Finishing one place beats the reward.** If each run plays one place to its end, row 5 decides, even when you do it for
an item or a title. So a Frog Scepter bot is in Bogroot Growths, and bots for the Guardian, Protector and Vanquisher
titles are with the missions and vanquishes. Row 5 does not fit when:

- one run plays several places in a row, as a leveler or a story bot does
- a run stops before the end, as a bot that enters a dungeon, kills for bones and leaves does

`<campaign>` is `prophecies` (with pre-Searing), `factions`, `nightfall`, `eye_of_the_north`, `beyond`,
`bonus_mission_pack`, or `any_campaign` for core content and for several campaigns at once.

Inside `farming/<kind>/`, the folder is named after the first of these that the purpose names: the item, the foe,
the area. So `weapons/exuros_will`, `mixed_loot/vaettirs`, `chest_runs/pongmei_valley`.

`farming/<kind>/`, first match:

| Kind | What the purpose names |
|---|---|
| `chest_runs` | Opening locked chests |
| `tomes` | Tomes |
| `weapons` | Weapons, shields and focus items |
| `materials` | Common and rare crafting materials |
| `trophies` | Things a collector or NPC takes in exchange, including gemstones, War Supplies and what Nicholas wants |
| `mixed_loot` | Gold, anything else, or several kinds |

`items/<kind>/`, first match:

| Kind | What the purpose names |
|---|---|
| `trading` | Buying, selling, or passing items between players and accounts |
| `crafting` | Making something, including armor and consets |
| `consumables` | Using an item from your bags, including tonics and miniatures |
| `inventory` | Everything else: picking up, seeing, sorting, storing, identifying, salvaging |

## 4. Places

A place is finished when the game says so:

| Place | Finished when... | Folder |
|---|---|---|
| Dungeon, including Slavers' Exile and the two tunnels of Reforged | The end chest appears | `endgame/dungeons/<dungeon>/` |
| Elite area: Underworld, Fissure of Woe, Tomb of the Primeval Kings, Sorrow's Furnace, The Deep, Urgoz's Warren, Domain of Anguish | Its last quest or boss is done | `endgame/elite_areas/<area>/` |
| Vanquish | The area counts as vanquished | `endgame/vanquishing/<area>/` |
| Mission from the lists below | The mission counts as completed | `campaigns/<campaign>/missions/<number>_<mission>/` |
| Bonus Mission Pack mission | The mission counts as completed | `campaigns/bonus_mission_pack/missions/<mission>/` |
| Challenge mission, including Zaishen Challenge and Zaishen Elite | It ends with a score | `campaigns/<campaign>/challenge_missions/<mission>/` |
| Minigame against NPCs: Polymock, Norn Fighting Tournament, Punch-Out Extravaganza (Kilroy's dwarven boxing) | It is won or lost | `campaigns/<campaign>/minigames/<game>/` |

A daily or Zaishen quest doesn't change the place: today's Zaishen mission is still that mission.

Guild Wars Beyond has quests, not missions, even where a quest has a map of its own. So a bot that repeats Auspicious
Beginnings for War Supplies is a farm for trophies.

Every mission below has its folder already. One that nobody has written yet holds only an empty `.gitkeep`; delete that
file when you add the mission. Mission numbers, which are ours where the story lets you choose:

- **Prophecies:** 01 The Great Northern Wall, 02 Fort Ranik, 03 Ruins of Surmia, 04 Nolani Academy, 05 Borlis Pass,
  06 The Frost Gate, 07 Gates of Kryta, 08 D'Alessio Seaboard, 09 Divinity Coast, 10 The Wilds, 11 Bloodstone Fen,
  12 Aurora Glade, 13 Riverside Province, 14 Sanctum Cay, 15 Dunes of Despair, 16 Thirsty River, 17 Elona Reach,
  18 Augury Rock, 19 The Dragon's Lair, 20 Ice Caves of Sorrow, 21 Iron Mines of Moladune, 22 Thunderhead Keep,
  23 Ring of Fire, 24 Abaddon's Mouth, 25 Hell's Precipice
- **Factions:** 01 Minister Cho's Estate, 02 Zen Daijun, 03 Vizunah Square, 04 Nahpui Quarter, 05 Tahnnakai Temple,
  06 Arborstone, 07 Boreas Seabed, 08 Sunjiang District, 09 The Eternal Grove, 10 Gyala Hatchery,
  11 Unwaking Waters, 12 Raisu Palace, 13 Imperial Sanctum
- **Nightfall:** 01 Chahbek Village, 02 Jokanur Diggings, 03 Blacktide Den, 04 Consulate Docks, 05 Venta Cemetery,
  06 Kodonur Crossroads, 07 Pogahn Passage, 08 Rilohn Refuge, 09 Moddok Crevice, 10 Tihark Orchard,
  11 Dasha Vestibule, 12 Dzagonur Bastion, 13 Grand Court of Sebelkeh, 14 Jennur's Horde, 15 Nundu Bay,
  16 Gate of Desolation, 17 Ruins of Morah, 18 Gate of Pain, 19 Gate of Madness, 20 Abaddon's Gate
- **Eye of the North:** 01 Curse of the Nornbear, 02 Blood Washes Blood, 03 A Gate Too Far, 04 Against the Charr,
  05 Warband of Brothers, 06 Assault on the Stronghold, 07 Finding the Bloodstone, 08 The Elusive Golemancer,
  09 Genius Operated Living Enchanted Manifestation, 10 Destruction's Depths, 11 A Time for Heroes

## 5. Builds

| # | It is... | Place |
|---|---|---|
| 1 | A file to copy from | `builds/_template/` |
| 2 | How to use single skills, for use in several bars | `builds/skills/<profession>/<attribute>.py`; `no_attribute.py` for skills without one. Skills without a profession: `builds/skills/any_profession/`, in `pve.py` or `no_attribute.py` |
| 3 | A helper made for builds or skill files, used by more than one | `builds/_shared/`. Used by one: in that file |
| 4 | A skill bar for any profession, for a character the game gives you, or the fallback when no bar matches (`hero_ai.py`) | `builds/any_profession/` |
| 5 | A skill bar for one primary profession | `builds/<profession>/<pair>/`, with the pair as `a_me`, or `a_any` for any secondary |

The profession and pair are the ones the build itself asks for (`required_primary`, `required_secondary`), written as
`w` warrior, `r` ranger, `mo` monk, `n` necromancer, `me` mesmer, `e` elementalist, `a` assassin, `rt` ritualist, `p` paragon,
`d` dervish. Where the bar is used doesn't count: a bar for one farm is still a build.

One file per bar, named after its elite skill (`energy_surge.py`). If another bar in the folder has the same elite, or there
is no elite, its job is added or used instead (`shadow_form_vaettirs.py`, `pre_searing.py`). Two bars with the same pair, elite
and job should become one.

The base classes and the search for a matching build are in `engine/bot_building/build_base/`.

## 6. Code and data that others use

| # | It is... | Place |
|---|---|---|
| 1 | Imported by code in `engine/` or `builds/` that is not part of the same thing, also when it is imported by a name in text (finding a file on disk is not importing). Or, whoever uses it: a general tool that fits `basics/` or `game/` of section 7, or a table of facts that covers the whole game (all titles, all maps, all quests) | `engine/`, section 7 |
| 2 | How to play one mission: its recipe or script | That mission's folder |
| 3 | Used by one widget, and not one entry of a list it picks from | That widget's folder |
| 4 | One entry of a list that widgets pick from, such as routes | All entries together: `_shared/` of the folder that holds everything on the list. A list across top-level folders, such as the modular recipes: `engine/`, with the code that reads it |
| 5 | Something any bot may do on its way, whatever it plays: walk, fight, form a party, set up heroes, visit a merchant, restock, open a chest it passes. Its window counts too | `engine/bot_building/` |
| 6 | About one kind of content: a place from section 4, or rows 2 to 7, 12 and 14 to 18 of section 3 | `_shared/` of that content, no matter which widgets import it |
| 7 | Anything else | `engine/`, section 7 |

"That content" means the deepest folder that still holds everything the code is about. `any_...` folders hold widgets only,
never a `_shared/`. Examples:

| It is... | Place |
|---|---|
| Any vanquish route, such as Arbor Bay | `endgame/vanquishing/_shared/routes/` |
| How a recorded vanquish route is read and walked | `endgame/vanquishing/_shared/` |
| Any outpost route, from every campaign | `campaigns/_shared/outposts/` |
| How any dungeon run is organised | `endgame/dungeons/_shared/` |
| Selling and checking bag space, for any bot | `engine/bot_building/supplies/` |
| What the solo farmers pick up and sell | `farming/_shared/` |
| Steps of the Nightfall leveling | `campaigns/nightfall/leveling/_shared/` |
| Nightfall steps for leveling and missions | `campaigns/nightfall/_shared/` |
| First steps of new characters in several campaigns | `campaigns/_shared/` |

A `_shared` folder may import the `_shared` folders around it, never one beside it or deeper: the story steps in
`eye_of_the_north/story/_shared/` may use `eye_of_the_north/_shared/`.

So code moves at most once: from a widget to `_shared` or `engine/` when a second widget needs it.

## 7. Engine

First, two things that don't depend on a layer:

- Images, fonts, styles and default settings go to `basics/assets/<kind>/`, whatever they are for. A picture that only one
  widget uses stays with that widget.
- `startup.py` stays directly in `engine/`. Nothing else does.

Everything else goes in the **first layer that fits**. A layer may import the layers above it in this table, never the ones
below.

| # | Layer | It is... |
|---|---|---|
| 1 | `game_data/` | Facts about Guild Wars: what a wiki could list (maps, skills, items, creatures, quests, titles), where portals and NPCs stand, and the game's own numbered codes (interface messages, packets). Not where something sits in memory or in the interface: that is `game/`. Not our own choices, such as priorities, presets and routes: those stay with the code that uses them |
| 2 | `basics/` | Useful for a program that has nothing to do with Guild Wars: timers, colours, keys, saved settings, window parts |
| 3 | `game/` | A way to read or control **one** part of the running client, for this account. Not a panel or card that shows it to the player |
| 4 | `systems/` | A service that runs by itself, answers questions or keeps state. Not the steps, supplies and team work that `bot_building/` lists, even if they are useful without a bot |
| 5 | `bot_building/` | Something a bot is made of |

**Place the whole thing by its main purpose, not file by file.** A thing is one file, or one folder once it needs a second
file, with its logic, saved settings and window together. Only a file that holds nothing but facts is split off, to
`game_data/`. A helper that only this thing uses stays with it, even if it is general.

**What it is decides the layer, not what it imports today.** If it needs something from a layer below, move that piece up or
let the caller pass it in.

`game_data/`: one file per kind of fact (`model_enums.py`, `map_enums.py`). It imports nothing but Python and itself.

`basics/`:

| # | It is... | Place |
|---|---|---|
| 1 | Saving and loading | `basics/storage/` |
| 2 | Drawing: window parts, overlays, hotkeys | `basics/ui/` |
| 3 | Anything else | `basics/` |

`game/`:

| # | It is... | Place |
|---|---|---|
| 1 | Memory layouts, function addresses, byte patterns, packets being read, the DLL's type stubs | `game/native/` |
| 2 | One part of the client | `game/`, named as the game names it: `agent`, `map`, `party`, `skill` |

`systems/`:

| # | It is... | Place |
|---|---|---|
| 1 | A feature the player sets up in the System Settings window, and code only such features use | `systems/system_settings/<feature>/` |
| 2 | How heroes and accounts fight, follow and pick targets without orders, including HeroAI's rules per skill | `systems/hero_ai/` |
| 3 | The player's accounts: the stored list of them, and the channel between them (shared memory, messages, whiteboards, reports). What one feature sends through it stays with that feature | `systems/accounts/` |
| 4 | Items: looting, storing, identifying, salvaging, pricing | `systems/inventory/` |
| 5 | The same reads as `game/`, remembered for a moment | `systems/global_cache/` |
| 6 | Yes or no questions, and picking agents, from several parts of the client | `systems/game_checks/` |
| 7 | Finding, loading and starting widgets | `systems/widget_loader/` |
| 8 | Anything else | `systems/`, a new system named after what it does |

The older item code inside `systems/inventory/` moves only as a whole and keeps its names.

`bot_building/`. A **step** is a function that returns a behavior tree and has no window or saved settings of its own. It
does one thing and ends, or keeps one thing going without a bot, such as consumables (`BT.Upkeepers`).

| # | It is... | Place |
|---|---|---|
| 1 | The base classes of builds, and the search for a matching one | `bot_building/build_base/` |
| 2 | A step that needs a running `BottingTree` bot, or is made from such steps | `bot_building/botting_tree/steps/` |
| 3 | Any other step | `bot_building/steps/behaviour_trees/` |
| 4 | How a `BottingTree` bot itself works: planner, background services, window | `bot_building/botting_tree/` |
| 5 | Playing recipes, and the recipes themselves | `bot_building/modular/` |
| 6 | Supplies and loot, for one account or all: choosing, buying, restocking and using consumables and kits, selling, checking bag space | `bot_building/supplies/` |
| 7 | Heroes, other accounts and party forming | `bot_building/team/` |
| 8 | Anything else | `bot_building/` |

**Only for the older `Botting` bots:** `bot_building/botting/`, and the coroutines and frame-by-frame steps in
`bot_building/steps/`. New code doesn't go there: new bots use `BottingTree`. Coroutines that already exist and get shared go
to `bot_building/steps/coroutines/`.

## 8. Names

- Name folders as the game does, in snake_case without apostrophes: `frostmaws_burrows`.
- One folder per dungeon, mission, title and so on. If several widgets share it, each gets a subfolder, named
  after the first of these that tells them apart: the area (`bones/cathedral_of_flames`), the foe, the party (`solo`,
  `heroes`, `multibox`), a short word for what it does differently (`leveler`, `title_farm`).
- New bots use `BottingTree`, so the framework is not a name for a new folder. A `botting/` folder next to a
  `botting_tree/` one holds the older bot, until the group agrees that the new one replaces it.
- Where the place ends in a kind and not in a name (`quests`, `leveling`, `team`, `client`), each widget gets a folder
  named after what it does: `party/team/agent_follower`.
- Files are snake_case too. An older file in `engine/` keeps its name until it moves to another folder.
- Never a person's name, `misc`, `other`, `utils` or `common`.
