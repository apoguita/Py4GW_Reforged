❤️ Support Py4GW

Hi everyone,

I'm Apo, the creator and lead developer of Py4GW.

Since 2024, Py4GW has grown from a small idea into an actively evolving open-source ecosystem. What started as a collection of tools has become a growing platform that includes Py4GW_Reforged, Py4GW_Reforged_Native, shared libraries, developer APIs, scripts, documentation, and everything needed to build on top of it.

This project is always moving forward.

Every week brings new ideas, new systems, API improvements, architectural changes, performance optimizations, reverse engineering work, compatibility updates, bug fixes, quality-of-life improvements, and new tools for developers and users alike. I'm always looking for ways to make the framework more capable, easier to use, and more enjoyable to build with.

While I'm the person leading the project and making the long-term technical decisions, Py4GW has become much more than just my work. It's a community of developers, creators, testers, contributors, and players who continue to push the project forward with ideas, feedback, code, documentation, and countless discussions.

My goal is to build the best open-source Guild Wars development framework I can, and to keep pushing it further with every release.

Everything is open source, and it always will be.

If Py4GW has helped you learn, build something you're proud of, saved you development time, or simply made Guild Wars more enjoyable, and you'd like to help support its continued evolution, you can do so through Ko-fi:

☕ https://ko-fi.com/apoguita

Please only donate if it's comfortably within your means. There is never any expectation or obligation to do so.

Whether you contribute financially, write code, report bugs, test new features, improve documentation, answer questions in Discord, or simply build awesome things with Py4GW, you're helping shape what this project becomes.

Thank you for being part of the journey.

Let's keep building.

# Py4GW Reforged

Py4GW Reforged is a Python automation and scripting library for the Guild Wars
client. It gives you tools for automation, scripting, and in-game interactions,
from single-character helpers to full multi-account bots.

This is the current, actively developed version of Py4GW. It replaces the
original project at https://github.com/apoguita/Py4GW, which is now retired.

## How it works

Python does not run standalone here. It runs embedded inside the Guild Wars
process through `Py4GW.dll`, which is injected into the game by the launcher.
Most of this library is meant to execute in-client against a live game, not from
a plain interpreter.

The library reaches the game through two parallel paths:

- Bindings - `Py*` modules (`PyAgent`, `PyPlayer`, `PyImGui`, `PySystem`, and
  more) provided by the DLL. `apps/py4gw/engine/game/native/stubs/` holds their type stubs,
  and the wrapper classes in `apps/py4gw/engine/game/` build on top.
- Shared memory - live game state (agent positions, health, map and world
  context, and so on) read directly from the game process.

`Py4GW.dll` itself is built by the companion C++ project:
https://github.com/apoguita/Py4GW_Reforged_Native

## Features

- Agent handling - manage NPCs, enemies, and allies.
- Inventory management - automate item handling and categorization.
- Pathfinding and navigation - built-in movement tools.
- Widgets - extensible in-game UI for travel, titles, and more.
- Event hooks - react to game events with your own logic.
- Hero AI and combat automation - rule-driven combat and party control.
- Multi-account support - run and coordinate multiple accounts at once, with a
  shared-memory layer for cross-account coordination.
- Lightweight and modular - fast, modular, and easy to extend.

## Requirements

- Python 3.13.0 32-bit (other versions can crash the Guild Wars client):
  https://www.python.org/downloads/release/python-3130/
- A Guild Wars client.

## Getting started

1. Clone this repository:

       git clone https://github.com/apoguita/Py4GW_Reforged.git

2. Enter the project directory:

       cd Py4GW_Reforged

3. Get the injected DLL and launcher from the Releases page, and follow the
   setup instructions there:
   https://github.com/apoguita/Py4GW_Reforged/releases

## Project layout

    apps/py4gw/                Everything that runs inside the game. Start with its README.md
      widgets/                 Everything you can turn on in game
      builds/                  How each profession fights
      engine/                  How it works underneath
    dev/                       Search, checks and tests for developers
    docs/                      Guides; docs/CATALOGUE.md lists every widget
    apps/launcher/             The launcher and injector
    apps/bridge/               Lets external tools and MCP clients talk to the game
    Py4GW_widget_manager.py    Started by the DLL; loads the widgets

While you play, `Settings/` and `json/` appear next to the DLL with what the bots save. They are not part of the repository.

**This layout needs a new `Py4GW.dll`.** The current one looks for these files in their old place, next to itself:

| Old place | New place |
|---|---|
| `offsets/` | `apps/py4gw/engine/game/native/offsets/` |
| `Assets/Fonts/` | `apps/py4gw/engine/basics/assets/fonts/` |
| `Settings/Defaults/` | `apps/py4gw/engine/basics/assets/defaults/settings/` |

A folder under `apps/py4gw/widgets/` is loaded when it holds a `widget.json` and a `widget.py`.

## Contributing

Contributions are welcome. `CONTRIBUTING.md` says where code goes and how to add a bot, and
`AGENTS.md` holds the instructions for AI agents.

1. Fork the repository.
2. Create a branch for your feature or fix.
3. Commit your changes and push the branch.
4. Open a pull request for review.

------------------------------------------------------------------------------
