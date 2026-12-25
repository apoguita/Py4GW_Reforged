"""The widget side of a dungeon bot: options, statistics and the BottingTree, for one dungeon.

Each dungeon has its own widget in `Widgets/Automation/Bots/Missions/Dungeons/`; that file only
names its dungeon and hands `main` and `tooltip` to a `DungeonBot`.
"""

from __future__ import annotations

import os

import PyImGui
import PySystem

from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.Map import Map
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as CoreBT
from Py4GWCoreLib.routines_src.behaviourtrees_src.constants.lists import CONSET_UPKEEPS

from . import steps
from .model import CONTEXT
from .model import Dungeon
from .model import Options
from .model import RunStats

SETTINGS_DIR = 'Widgets/Automation/Bots/Missions/Dungeons'
SECTION = 'Options'


def _format_duration(seconds: float) -> str:
    minutes, remaining = divmod(int(seconds), 60)
    return f'{minutes}:{remaining:02d}'


class DungeonBot:
    """One dungeon's bot. The steps read `CONTEXT`, so each tick hands it this bot's options and stats."""

    def __init__(self, dungeon: Dungeon, module_name: str, icon: str) -> None:
        self.dungeon = dungeon
        self.module_name = module_name
        self.options = Options()
        self.stats = RunStats()
        self._settings_file = f'{SETTINGS_DIR}/{module_name}/{dungeon.key}.ini'
        self._icon_path = os.path.join(PySystem.Console.get_projects_path(), icon)
        self._start_index = 0
        self._last_fatal_message = ''
        self._tree: BottingTree | None = None

    # region Options

    def _settings(self) -> Settings:
        return Settings(self._settings_file)

    def _load_options(self) -> None:
        cfg = self._settings()
        options = self.options
        options.hard_mode = cfg.get_bool(SECTION, 'HardMode', options.hard_mode)
        options.manage_team = cfg.get_bool(SECTION, 'ManageTeam', options.manage_team)
        options.use_consets = cfg.get_bool(SECTION, 'UseConsets', options.use_consets)
        options.use_summoning_stones = cfg.get_bool(SECTION, 'UseSummoningStones', options.use_summoning_stones)
        options.min_free_slots = max(0, cfg.get_int(SECTION, 'MinFreeSlots', options.min_free_slots))
        options.keep_quest_item = cfg.get_bool(SECTION, 'KeepQuestItem', options.keep_quest_item)

    def _save_options(self) -> None:
        cfg = self._settings()
        options = self.options
        cfg.set_bool(SECTION, 'HardMode', options.hard_mode)
        cfg.set_bool(SECTION, 'ManageTeam', options.manage_team)
        cfg.set_bool(SECTION, 'UseConsets', options.use_consets)
        cfg.set_bool(SECTION, 'UseSummoningStones', options.use_summoning_stones)
        cfg.set_int(SECTION, 'MinFreeSlots', options.min_free_slots)
        cfg.set_bool(SECTION, 'KeepQuestItem', options.keep_quest_item)

    # endregion

    # region Tree

    def _conset_service(self, model_id: int) -> BehaviorTree:
        """Conset upkeep limited to dungeon levels, so none is burnt on the walk there."""
        service = CoreBT.Consumables.Upkeep(model_id)

        def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if self.options.use_consets and int(Map.GetMapID() or 0) in self.dungeon.dungeon_map_ids:
                service.blackboard = node.blackboard
                if service.tick() != BehaviorTree.NodeState.RUNNING:
                    service.reset()
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(BehaviorTree.ActionNode(name=f'DungeonConset({model_id})', action_fn=_tick))

    def _configure(self, tree: BottingTree) -> None:
        tree.Config.ConfigureUpkeep(
            looting_enabled=True,
            resurrection_scroll=False,
            auto_inventory_handler_enabled=True,
            heroai_state_logging=False,
        )
        tree.AddUpkeepTree('DungeonHeroFlag', steps.hero_flag_service)
        tree.EnsureSummoningStonePartyService(
            enabled=lambda: self.options.use_summoning_stones,
            map_ids=self.dungeon.dungeon_map_ids,
            excluded_summon_npc_names=self.dungeon.escort_npc_names,
        )
        for model_id in CONSET_UPKEEPS:
            tree.AddUpkeepTree(f'DungeonConset{model_id}', lambda model_id=model_id: self._conset_service(model_id))

    def _ensure_tree(self) -> BottingTree:
        if self._tree is None:
            self._load_options()
            self._tree = BottingTree.Create(
                self.module_name,
                main_routine=steps.build_run_steps(self.dungeon),
                routine_name=self.dungeon.name,
                repeat=True,
                configure_fn=self._configure,
            )
            # Keep the auto-click chests feature off the end chest: the quest reward is claimed first.
            setattr(self._tree, 'reserved_gadget_ids', (self.dungeon.end_chest_gadget_id,))
            self._tree.UI.override_draw_main(self._draw_main_tab)
            self._tree.UI.override_draw_help(self._draw_help)
        return self._tree

    def _stop_on_fatal_error(self, tree: BottingTree) -> None:
        if not tree.IsStarted():
            return
        self._last_fatal_message = str(tree.GetBlackboardValue(steps.FATAL_MESSAGE_KEY, '') or '')
        if self._last_fatal_message:
            steps.log(f'Stopped: {self._last_fatal_message}', warning=True)
            tree.Stop()

    # endregion

    # region UI

    def _draw_controls(self, tree: BottingTree) -> None:
        if tree.IsStarted():
            if PyImGui.button('Stop##DungeonBot'):
                tree.Stop()
                return
            PyImGui.same_line(0, -1)
            paused = tree.IsPaused()
            if PyImGui.button(f"{'Resume' if paused else 'Pause'}##DungeonBot"):
                tree.Pause(not paused)
            return

        step_names = tree.GetNamedPlannerStepNames()
        self._start_index = PyImGui.combo('Start At', self._start_index, step_names)
        if PyImGui.button('Start##DungeonBot'):
            if self._start_index > 0:
                # The town step opens a run; starting past it must open one too, or it is never counted.
                self.stats.begin()
            tree.RestartFromNamedPlannerStep(step_names[self._start_index], auto_start=True)

    def _draw_options(self) -> None:
        options = self.options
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
        if self.dungeon.keep_quest_item_label:
            options.keep_quest_item = PyImGui.checkbox(self.dungeon.keep_quest_item_label, options.keep_quest_item)
        after = (
            options.hard_mode,
            options.manage_team,
            options.use_consets,
            options.use_summoning_stones,
            options.min_free_slots,
            options.keep_quest_item,
        )
        if after != before:
            self._save_options()

    def _draw_statistics(self) -> None:
        stats = self.stats
        PyImGui.text(f'Successes: {stats.successes}   Failures: {stats.failures}')
        PyImGui.text(f'Current run: {_format_duration(stats.elapsed_s())}')
        if stats.durations_s:
            average = sum(stats.durations_s) / len(stats.durations_s)
            PyImGui.text(f'Average: {_format_duration(average)}   Fastest: {_format_duration(min(stats.durations_s))}')

    def _draw_main_tab(self) -> None:
        tree = self._ensure_tree()
        self._draw_controls(tree)
        PyImGui.text(f"Step: {tree.GetBlackboardValue('current_step_name', '') or 'Idle'}")
        if self._last_fatal_message:
            PyImGui.text_wrapped(f'Stopped: {self._last_fatal_message}')

        PyImGui.separator()
        self._draw_options()
        PyImGui.separator()
        self._draw_statistics()

    def _draw_help(self) -> None:
        PyImGui.text_wrapped(f'Single account with seven heroes. Press Start from any map to farm {self.dungeon.name}.')
        PyImGui.text_wrapped('Options apply from the next step.')
        PyImGui.text_wrapped('Untick the recommended team to keep your own party and skillbars.')

    def tooltip(self) -> None:
        PyImGui.begin_tooltip()
        PyImGui.text(self.module_name)
        PyImGui.text(f'{self.dungeon.name} farmer for one account and seven heroes.')
        PyImGui.text('Route ported from the GwAu3 dungeon scripts by Bubbletea.')
        PyImGui.end_tooltip()

    # endregion

    def main(self) -> None:
        if self._tree is None and not self._settings().is_ready():
            # Account settings bind after login; building earlier would load defaults.
            return
        # The steps are shared by every dungeon bot and read the running bot's state from CONTEXT.
        CONTEXT.options = self.options
        CONTEXT.stats = self.stats
        tree = self._ensure_tree()
        tree.tick()
        self._stop_on_fatal_error(tree)
        if not tree.IsStarted():
            # Stopped by the user or by an error: the open run is not a failed one.
            self.stats.abandon()
        tree.UI.draw_window(icon_path=self._icon_path, main_child_dimensions=(420, 400))
