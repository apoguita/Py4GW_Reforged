from __future__ import annotations

from Sources.DungeonFarmer.bot import DungeonBot
from Sources.DungeonFarmer.arachnis_haunt import DUNGEON

MODULE_NAME = "Arachni's Haunt BT"
MODULE_ICON = 'Assets\\Textures\\Module_Icons\\eotn.png'

_BOT = DungeonBot(DUNGEON, MODULE_NAME, MODULE_ICON)


def tooltip() -> None:
    _BOT.tooltip()


def main() -> None:
    _BOT.main()


if __name__ == '__main__':
    main()
