from __future__ import annotations

import os
from collections.abc import Callable

import PyImGui
import PySystem

from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Py4GWCoreLib.routines_src.behaviourtrees_src.constants.lists import CONSET_UPKEEPS
from Sources.DungeonFarmer import steps
from Sources.DungeonFarmer.model import CONTEXT
from Sources.DungeonFarmer.model import Dungeon
from Sources.DungeonFarmer.model import RunStats
from Sources.DungeonFarmer.registry import DUNGEONS
from Sources.DungeonFarmer.registry import index_of

MODULE_NAME = 'Dungeon Farmer BT'
MODULE_ICON = 'Assets\\Textures\\Module_Icons\\eotn.png'

SETTINGS_FILE = 'Widgets/Automation/Bots/Missions/Dungeons/Dungeon Farmer BT/Dungeon_Farmer_BT.ini'
SECTION = 'Options'

_ICON_PATH = os.path.join(PySystem.Console.get_projects_path(), 'Assets', 'Textures', 'Module_Icons', 'eotn.png')

_selected_index = 0
_start_index = 0
_last_fatal_message = ''
_tree: BottingTree | None = None


def _settings() -> Settings:
    return Settings(SETTINGS_FILE)


def _selected_dungeon() -> Dungeon:
    return DUNGEONS[_selected_index]


# region Options


def _load_options() -> None:
    global _selected_index
    cfg = _settings()
    options = CONTEXT.options
    _selected_index = index_of(cfg.get_str(SECTION, 'Dungeon', ''))
    options.hard_mode = cfg.get_bool(SECTION, 'HardMode', options.hard_mode)
    options.manage_team = cfg.get_bool(SECTION, 'ManageTeam', options.manage_team)
    options.use_consets = cfg.get_bool(SECTION, 'UseConsets', options.use_consets)
    options.use_summoning_stones = cfg.get_bool(SECTION, 'UseSummoningStones', options.use_summoning_stones)
    options.min_free_slots = max(0, cfg.get_int(SECTION, 'MinFreeSlots', options.min_free_slots))
    options.keep_quest_item = cfg.get_bool(SECTION, 'KeepQuestItem', options.keep_quest_item)


def _save_options() -> None:
    cfg = _settings()
    options = CONTEXT.options
    cfg.set_str(SECTION, 'Dungeon', _selected_dungeon().key)
    cfg.set_bool(SECTION, 'HardMode', options.hard_mode)
    cfg.set_bool(SECTION, 'ManageTeam', options.manage_team)
    cfg.set_bool(SECTION, 'UseConsets', options.use_consets)
    cfg.set_bool(SECTION, 'UseSummoningStones', options.use_summoning_stones)
    cfg.set_int(SECTION, 'MinFreeSlots', options.min_free_slots)
    cfg.set_bool(SECTION, 'KeepQuestItem', options.keep_quest_item)


# endregion


# region Tree


def _conset_service(model_id: int) -> BehaviorTree:
    """Conset upkeep limited to dungeon levels, so none is burnt on the walk there."""
    service = CoreBT.Upkeepers.ConsumableService(model_id)

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if CONTEXT.options.use_consets and int(Map.GetMapID() or 0) in _selected_dungeon().dungeon_map_ids:
            service.blackboard = node.blackboard
            if service.tick() != BehaviorTree.NodeState.RUNNING:
                service.reset()
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.ActionNode(name=f'DungeonConset({model_id})', action_fn=_tick))


def _configure(tree: BottingTree) -> None:
    tree.Config.ConfigureUpkeep(
        looting_enabled=True,
        resurrection_scroll=False,
        auto_inventory_handler_enabled=True,
        heroai_state_logging=False,
    )
    tree.AddUpkeepTree('DungeonHeroFlag', steps.hero_flag_service)
    for model_id in CONSET_UPKEEPS:
        tree.AddUpkeepTree(f'DungeonConset{model_id}', lambda model_id=model_id: _conset_service(model_id))


def _reserve_end_chest(tree: BottingTree) -> None:
    """Keep the auto-click chests feature off the end chest: the quest reward is claimed first."""
    setattr(tree, 'reserved_gadget_ids', (_selected_dungeon().end_chest_gadget_id,))


def _ensure_tree() -> BottingTree:
    global _tree
    if _tree is None:
        _load_options()
        _tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=steps.build_run_steps(_selected_dungeon()),
            routine_name=_selected_dungeon().name,
            repeat=True,
            configure_fn=_configure,
        )
        _reserve_end_chest(_tree)
        _tree.UI.override_draw_main(_draw_main_tab)
        _tree.UI.override_draw_help(_draw_help)
    return _tree


def _select_dungeon(tree: BottingTree, index: int) -> None:
    global _selected_index, _start_index
    _selected_index = index
    _start_index = 0
    dungeon = _selected_dungeon()
    CONTEXT.stats = RunStats()
    tree.SetMainRoutine(steps.build_run_steps(dungeon), name=dungeon.name, repeat=True)
    _reserve_end_chest(tree)
    _save_options()


def _stop_on_fatal_error(tree: BottingTree) -> None:
    global _last_fatal_message
    if not tree.IsStarted():
        return
    _last_fatal_message = str(tree.GetBlackboardValue(steps.FATAL_MESSAGE_KEY, '') or '')
    if _last_fatal_message:
        steps.log(f'Stopped: {_last_fatal_message}', warning=True)
        tree.Stop()


# endregion


# region UI


def _format_duration(seconds: float) -> str:
    minutes, remaining = divmod(int(seconds), 60)
    return f'{minutes}:{remaining:02d}'


def _draw_controls(tree: BottingTree) -> None:
    global _start_index
    if tree.IsStarted():
        if PyImGui.button('Stop##DungeonFarmer'):
            tree.Stop()
            return
        PyImGui.same_line(0, -1)
        paused = tree.IsPaused()
        if PyImGui.button(f"{'Resume' if paused else 'Pause'}##DungeonFarmer"):
            tree.Pause(not paused)
        return

    step_names = tree.GetNamedPlannerStepNames()
    _start_index = PyImGui.combo('Start At', _start_index, step_names)
    if PyImGui.button('Start##DungeonFarmer'):
        if _start_index > 0:
            # The town step opens a run; starting past it must open one too, or it is never counted.
            CONTEXT.stats.begin()
        tree.RestartFromNamedPlannerStep(step_names[_start_index], auto_start=True)


def _draw_options() -> None:
    options = CONTEXT.options
    before = (
        options.hard_mode,
        options.manage_team,
        options.use_consets,
        options.use_summoning_stones,
        options.min_free_slots,
        options.keep_quest_item,
    )
    options.hard_mode = PyImGui.checkbox('Hard Mode', options.hard_mode)
    options.manage_team = PyImGui.checkbox('Load recommended heroes and builds', options.manage_team)
    options.use_consets = PyImGui.checkbox('Use consets (inside the dungeon only)', options.use_consets)
    options.use_summoning_stones = PyImGui.checkbox('Use summoning stones', options.use_summoning_stones)
    options.min_free_slots = max(0, PyImGui.input_int('Stop below free slots', options.min_free_slots))
    keep_label = _selected_dungeon().keep_quest_item_label
    if keep_label:
        options.keep_quest_item = PyImGui.checkbox(keep_label, options.keep_quest_item)
    after = (
        options.hard_mode,
        options.manage_team,
        options.use_consets,
        options.use_summoning_stones,
        options.min_free_slots,
        options.keep_quest_item,
    )
    if after != before:
        _save_options()


def _draw_statistics() -> None:
    stats = CONTEXT.stats
    PyImGui.text(f'Successes: {stats.successes}   Failures: {stats.failures}')
    PyImGui.text(f'Current run: {_format_duration(stats.elapsed_s())}')
    if stats.durations_s:
        average = sum(stats.durations_s) / len(stats.durations_s)
        PyImGui.text(f'Average: {_format_duration(average)}   Fastest: {_format_duration(min(stats.durations_s))}')


def _draw_main_tab() -> None:
    tree = _ensure_tree()

    PyImGui.begin_disabled(tree.IsStarted())
    index = PyImGui.combo('Dungeon', _selected_index, [dungeon.name for dungeon in DUNGEONS])
    PyImGui.end_disabled()
    if index != _selected_index and not tree.IsStarted():
        _select_dungeon(tree, index)

    _draw_controls(tree)
    PyImGui.text(f"Step: {tree.GetBlackboardValue('current_step_name', '') or 'Idle'}")
    if _last_fatal_message:
        PyImGui.text_wrapped(f'Stopped: {_last_fatal_message}')

    PyImGui.separator()
    _draw_options()
    PyImGui.separator()
    _draw_statistics()


def _draw_help() -> None:
    PyImGui.text_wrapped('Single account with seven heroes. Pick a dungeon, then press Start from any map.')
    PyImGui.text_wrapped('The dungeon can only be changed while the bot is stopped. Options apply from the next step.')
    PyImGui.text_wrapped('Untick the recommended team to keep your own party and skillbars.')


def tooltip() -> None:
    PyImGui.begin_tooltip()
    PyImGui.text(MODULE_NAME)
    PyImGui.text('Dungeon farmer for one account and seven heroes, with a dungeon dropdown.')
    PyImGui.text('Routes ported from the GwAu3 dungeon scripts by Bubbletea.')
    PyImGui.end_tooltip()


# endregion


_no_dungeon_logged = False


def main() -> None:
    global _no_dungeon_logged
    if not DUNGEONS:
        if not _no_dungeon_logged:
            steps.log('No dungeon module could be loaded; see the errors above.', warning=True)
            _no_dungeon_logged = True
        return
    if _tree is None and not _settings().is_ready():
        # Account settings bind after login; building earlier would load defaults.
        return
    tree = _ensure_tree()
    tree.tick()
    _stop_on_fatal_error(tree)
    if not tree.IsStarted():
        # Stopped by the user or by an error: the open run is not a failed one.
        CONTEXT.stats.abandon()
    tree.UI.draw_window(icon_path=_ICON_PATH, main_child_dimensions=(420, 400))


if __name__ == '__main__':
    main()
