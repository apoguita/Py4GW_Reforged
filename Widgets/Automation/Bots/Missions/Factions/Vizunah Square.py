from __future__ import annotations

from typing import Callable

from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings

from Sources.FactionsRunner import consumables
from Sources.FactionsRunner import engine
from Sources.FactionsRunner import settings
from Sources.FactionsRunner import tooltip as mission_tooltip
from Sources.FactionsRunner import vizunah_square

# Pilot of the Factions Mainland Campaign Runner: one mission, ported from GwAu3 ZaishenRunner.
# What a user needs before Start is in vizunah_square.NOTES, shown as this widget's tooltip.

MODULE_NAME = 'Vizunah Square (Factions Runner)'
INI_PATH = 'Widgets/Automation/Bots/Missions/Factions'
INI_FILENAME = 'Vizunah_Square.ini'


initialized = False
ini_key = ''
botting_tree: BottingTree | None = None
applied_options: consumables.Options | None = None


def ensure_botting_tree() -> BottingTree:
    global botting_tree

    if botting_tree is None:
        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=get_execution_steps(),
            routine_name='VizunahSquare',
            repeat=False,
        )

    return botting_tree


def RunMission() -> BehaviorTree:
    # Hard mode and tries are read when the mission starts; the consumable options are applied in main()
    return engine.step('Vizunah Square', lambda: engine.run_mission('Vizunah Square', vizunah_square.run(
        hard_mode=settings.hard_mode(),
        tries=settings.tries(),
    )))


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ('Vizunah Square', RunMission),
    ]


def apply_options(tree: BottingTree) -> None:
    """Put the Mission Options' consumables on the tree when they change (between ticks: it rebuilds the services)."""
    global applied_options

    options = settings.options()
    if options != applied_options:
        consumables.configure(tree, options)
        applied_options = options
    consumables.renew_leases(tree)


def tooltip() -> None:
    mission_tooltip.draw('Vizunah Square', vizunah_square.NOTES)


def main() -> None:
    global initialized, ini_key

    if not initialized:
        if not ini_key:
            ini_key = Settings(f"{INI_PATH}/{INI_FILENAME}", "account").name
            if not ini_key:
                return

        ensure_botting_tree()
        initialized = True

    tree = ensure_botting_tree()
    apply_options(tree)
    tree.tick()
    tree.UI.draw_window(extra_tabs=[('Mission Options', settings.draw_tab)])


if __name__ == '__main__':
    main()
