from __future__ import annotations

from py4gw.widgets.endgame.dungeons._shared.hero_run import HeroDungeonRun
from py4gw.widgets.endgame.dungeons.sepulchre_of_dragrimmar.route import DUNGEON

MODULE_NAME = 'Sepulchre of Dragrimmar BT'
MODULE_ICON = 'apps\\py4gw\\engine\\basics\\assets\\textures\\Module_Icons\\eotn.png'

_BOT = HeroDungeonRun(DUNGEON, MODULE_NAME, MODULE_ICON)


def main() -> None:
    _BOT.main()


if __name__ == '__main__':
    main()
