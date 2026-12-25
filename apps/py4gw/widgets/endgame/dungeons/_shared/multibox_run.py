"""Everything a multibox dungeon bot needs besides its route.

A dungeon bot is a list of steps plus one ``MultiboxDungeonRun``::

    run = MultiboxDungeonRun(
        name="Bogroot Growths BT",
        settings=Settings("Widgets/.../Bogroot_Growths_BT.ini", "global"),
        icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Frog Scepter.png",
        dungeon_maps=(LEVEL_1, LEVEL_2),
        drops=(TrackedDrop("Froggy", 1953, 1974),),
        go_to_merchant=lambda key: return_all_accounts(TOWN, "Gadd's Encampment", (SWAMP, LEVEL_1, LEVEL_2), key),
    )

    def main() -> None:
        run.main(get_execution_steps)

The run owns the bot tree, the window and its tabs, the user's options, restocking,
consumables, summoning stones, the merchant visit and the statistics.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import Step
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSET_UPKEEPS
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSUMABLE_UPKEEPS
from py4gw.engine.bot_building.steps.behaviour_trees.consumables import BTConsumables
from py4gw.engine.bot_building.supplies.bag_check import BagCheck
from py4gw.engine.bot_building.team.hero_picker import PartyHeroPicker
from py4gw.engine.game.Listeners import Listeners
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.player_enums import PlayerStatus
from py4gw.widgets.endgame.dungeons._shared.run_options import RunOptions
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunStatistics
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop
from py4gw.widgets.endgame.dungeons._shared.run_statistics import floor_timers

CONSET = tuple(int(model_id) for model_id in CONSET_UPKEEPS)
MORALE_CONS = (int(ModelID.Four_Leaf_Clover.value), int(ModelID.Honeycomb.value))
PCONS = tuple(int(model) for model in CONSUMABLE_UPKEEPS if int(model) not in (*CONSET, *MORALE_CONS))


class MultiboxDungeonRun:
    def __init__(
        self,
        *,
        name: str,
        settings: Settings,
        icon: str,
        dungeon_maps: Sequence[int],
        drops: Sequence[TrackedDrop],
        go_to_merchant: Callable[[str], BehaviorTree],
        come_back_from_merchant: Callable[[str], BehaviorTree] | None = None,
        options: RunOptions | None = None,
        statistics: RunStatistics | None = None,
        default_heroes: Sequence[int] = (),
        window_size: tuple[int, int] = (550, 400),
        not_a_summon: Sequence[str] = (),
        upkeep: Mapping[str, Any] | None = None,
        add_services: Callable[[BottingTree], None] | None = None,
        conset_and_pcons_allowed: Callable[[], bool] = lambda: True,
    ) -> None:
        """
        ``not_a_summon``: names of friendly NPCs that must not count as the party's summoned creature.
        ``upkeep``: changes to the standard ``ConfigureUpkeep`` settings.
        ``add_services``: adds background services only this dungeon needs.
        ``conset_and_pcons_allowed``: an extra condition, for bots that save them for the last floor.
        """
        self.name = name
        self.options = options or RunOptions(settings)
        self.statistics = statistics or RunStatistics(
            name, name.removesuffix(" BT"), settings, floors=floor_timers(len(dungeon_maps)), drops=drops
        )
        self.heroes = PartyHeroPicker(settings, default_heroes=default_heroes)
        self._bags = BagCheck(
            name,
            self.options.bag_limits,
            get_tree=lambda: self._tree,
            go_to_merchant=go_to_merchant,
            come_back=come_back_from_merchant,
        )
        self._icon = os.path.join(PySystem.Console.get_projects_path(), icon)
        self._dungeon_maps = tuple(int(map_id) for map_id in dungeon_maps)
        self._window_size = window_size
        self._not_a_summon = tuple(not_a_summon)
        self._upkeep = dict(upkeep or {})
        self._add_services = add_services
        self._conset_and_pcons_allowed = conset_and_pcons_allowed
        self._tree: BottingTree | None = None
        self._supplies_on = True
        self._configured: tuple[tuple[int, ...], bool] | None = None

    # region Widget callbacks

    @property
    def tree(self) -> BottingTree:
        if self._tree is None:
            raise RuntimeError("The bot tree exists once main() has run.")
        return self._tree

    @property
    def is_started(self) -> bool:
        return self._tree is not None and self._tree.IsStarted()

    def main(self, get_steps: Callable[[], Sequence[Step]]) -> None:
        """Run and draw the bot. Call it from the widget's ``main()``."""
        if self._tree is None:
            Listeners.AutoReturnOnDefeat.Enable()
            self._tree = BottingTree.Create(
                self.name,
                main_routine=list(get_steps()),
                routine_name="MultiAccountSequence",
                repeat=True,
                multi_account=True,
                isolation_enabled=False,
                configure_fn=self._configure,
            )
        # Reconfigure only on a change: it rebuilds the list of background services.
        if self._wanted_configuration() != self._configured:
            self._configure(self._tree)
        self._tree.tick()
        self._tree.UI.draw_window(
            icon_path=self._icon,
            iconwidth=96,
            main_child_dimensions=self._window_size,
            extra_tabs=[
                ("Statistics", self.statistics.draw),
                ("Party", self.heroes.draw_tab),
                ("Config", self.options.draw_config),
                ("Restock", self.options.draw_restock),
            ],
        )

    # endregion

    # region Steps

    def initialize(self, *before: BehaviorTree) -> BehaviorTree:
        """The first step of every run."""
        return BT.Sequence(
            name=f"Initialize {self.name}",
            children=[
                *before,
                self.tree.Config.Aggressive(
                    multi_account=True,
                    auto_loot=self.options.auto_loot,
                    resurrection_scroll=True,
                    account_isolation=False,
                ),
                BT.SetPlayerStatus(PlayerStatus.Offline, log=True),
                BT.LogMessage(message=f"{self.name} initialized.", module_name=self.name),
            ],
        )

    def create_party(self) -> BehaviorTree:
        """Invite every account, then add the heroes from the Party tab."""
        return self.heroes.create_party_node(multibox_invite=True, timeout_ms=30_000, log=True)

    def set_difficulty(self) -> BehaviorTree:
        return self.options.difficulty_node()

    def restock(self) -> BehaviorTree:
        return self.options.restock_node()

    def check_bags(self) -> BehaviorTree:
        """When one account runs low, take all of them to the merchant."""
        return self._bags.check()

    def check_bags_in(self, town: int) -> BehaviorTree:
        return self._bags.check_when_in(town)

    def supplies(self, on: bool) -> BehaviorTree:
        """Allow or stop consumables and summoning stones. They are only ever used on the dungeon's own maps."""

        def _apply(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if self._supplies_on != on:
                self._supplies_on = on
                state = "resumed" if on else "suspended"
                PySystem.Console.Log(self.name, f"Consumables {state}.", PySystem.Console.MessageType.Info)
            return BehaviorTree.NodeState.SUCCESS

        name = "Resume Consumables" if on else "Suspend Consumables"
        return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_apply, aftercast_ms=0))

    # endregion

    # region Background services

    def _in_dungeon(self) -> bool:
        return (
            self._supplies_on
            and Map.IsMapReady()
            and not Map.IsMapLoading()
            and int(Map.GetMapID() or 0) in self._dungeon_maps
        )

    def _wanted_configuration(self) -> tuple[tuple[int, ...], bool]:
        use_conset = self._supplies_on and self.options.use_conset and self._conset_and_pcons_allowed()
        return (CONSET if use_conset else (), self.options.auto_loot)

    def _configure(self, tree: BottingTree) -> None:
        conset, auto_loot = self._configured = self._wanted_configuration()
        upkeep: dict[str, Any] = {
            "looting_enabled": auto_loot,
            "resurrection_scroll": True,
            "auto_inventory_handler_enabled": True,
            "consumable_upkeeps": conset,
            "enable_party_wipe_recovery": True,
            "enable_nearest_shrine_recovery": True,
            "heroai_state_logging": False,
            **self._upkeep,
        }
        tree.Config.ConfigureUpkeep(**upkeep)
        for model_id in PCONS:
            self._add_consumable(tree, model_id, lambda: self.options.use_pcons and self._conset_and_pcons_allowed())
        for model_id in MORALE_CONS:
            self._add_consumable(tree, model_id, lambda: self.options.use_morale_cons)
        tree.EnsureSummoningStonePartyService(
            enabled=lambda: self.options.use_summoning_stone and self._in_dungeon(),
            map_ids=self._dungeon_maps,
            initial_grace_ms=2_000,
            attempt_interval_ms=5_000,
            retry_cycle_delay_ms=15_000,
            log=True,
            excluded_summon_npc_names=self._not_a_summon,
        )
        if self._add_services is not None:
            self._add_services(tree)

    def _add_consumable(self, tree: BottingTree, model_id: int, wanted: Callable[[], bool]) -> None:
        """Keep one consumable up while it is wanted and the party is in the dungeon."""

        def _service() -> BehaviorTree:
            upkeep = BTConsumables.Upkeep(model_id)

            def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
                if wanted() and self._in_dungeon():
                    upkeep.blackboard = node.blackboard
                    if upkeep.tick() != BehaviorTree.NodeState.RUNNING:
                        upkeep.reset()
                return BehaviorTree.NodeState.RUNNING

            return BehaviorTree(BehaviorTree.ActionNode(name=f"DungeonConsumable({model_id})", action_fn=_tick))

        tree.AddUpkeepTree(f"DungeonConsumable{model_id}", _service)

    # endregion
