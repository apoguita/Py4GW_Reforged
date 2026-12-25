"""Switch the background services on and off."""

from typing import TYPE_CHECKING
from typing import Callable
from typing import Protocol
from typing import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree

if TYPE_CHECKING:
    from py4gw.engine.bot_building.build_base.bt_build_mgr import BTBuildMgr

class _BottingTreeMemberRecoveryHost(Protocol):
    _service_steps: list[tuple[str, Callable[[], object] | object]]
    _service_trees: list[tuple[str, BehaviorTree]]

    def _coerce_runtime_tree(
        self,
        subtree_or_builder: Callable[[], object] | object,
    ) -> BehaviorTree: ...

    def _rebuild_root_tree(self) -> None: ...

    def AddServiceTree(
        self,
        name: str,
        subtree_or_builder: Callable[[], object] | object,
    ) -> None: ...

    @staticmethod
    def PartyMemberRecoveryServiceTree(
        enabled: bool | Callable[[], bool] = True,
        regroup_distance: float = 500.0,
        move_tolerance: float = 100.0,
        retry_interval_ms: float = 2000.0,
        wait_log_interval_ms: float = 15000.0,
        log: bool = True,
        recovery_timeout_ms: float = 60000.0,
    ) -> BehaviorTree: ...


class _BottingTreeFightLeashHost(Protocol):
    _service_steps: list[tuple[str, Callable[[], object] | object]]
    _service_trees: list[tuple[str, BehaviorTree]]

    def _coerce_runtime_tree(
        self,
        subtree_or_builder: Callable[[], object] | object,
    ) -> BehaviorTree: ...

    def _rebuild_root_tree(self) -> None: ...

    def AddServiceTree(
        self,
        name: str,
        subtree_or_builder: Callable[[], object] | object,
    ) -> None: ...

    @staticmethod
    def FightLeashServiceTree(
        leash: Callable[[], tuple[tuple[float, float], float] | None],
        slack: float = 150.0,
        check_interval_ms: float = 1000.0,
        log: bool = True,
    ) -> BehaviorTree: ...


class _BottingTreeSummoningServiceHost(Protocol):
    _service_steps: list[tuple[str, Callable[[], object] | object]]
    _service_trees: list[tuple[str, BehaviorTree]]

    def _coerce_runtime_tree(
        self,
        subtree_or_builder: Callable[[], object] | object,
    ) -> BehaviorTree: ...

    def _rebuild_root_tree(self) -> None: ...

    def AddServiceTree(
        self,
        name: str,
        subtree_or_builder: Callable[[], object] | object,
    ) -> None: ...

    @staticmethod
    def SummoningStonePartyServiceTree(
        enabled: bool | Callable[[], bool] = True,
        map_ids: Sequence[int] | None = None,
        initial_grace_ms: float = 3000.0,
        attempt_interval_ms: float = 5000.0,
        retry_cycle_delay_ms: float = 15000.0,
        log: bool = True,
        *,
        excluded_summon_npc_names: Sequence[str] = (),
    ) -> BehaviorTree: ...

class BottingTreeUpkeepMixin:
    def _reset_party_member_recovery(self) -> None:
        for service_name, service_tree in self._service_trees:
            if service_name == 'PartyMemberRecoveryService':
                service_tree.reset()

    def SetServiceTrees(
        self,
        steps: Sequence[tuple[str, Callable[[], object] | object]],
    ):
        self._reset_party_member_recovery()
        self._service_steps = list(steps)
        self._service_trees = [
            (step_name, self._coerce_runtime_tree(subtree_or_builder))
            for step_name, subtree_or_builder in self._service_steps
        ]
        self._rebuild_root_tree()

    def AddServiceTree(self, name: str, subtree_or_builder: Callable[[], object] | object):
        self._service_steps.append((name, subtree_or_builder))
        self._service_trees.append((name, self._coerce_runtime_tree(subtree_or_builder)))
        self._rebuild_root_tree()

    def ClearServiceTrees(self):
        self._reset_party_member_recovery()
        self._service_steps = []
        self._service_trees = []
        self._rebuild_root_tree()

    def GetServiceTreeNames(self) -> list[str]:
        return [step_name for step_name, _ in self._service_steps]

    def SetUpkeepTrees(
        self,
        steps: Sequence[tuple[str, Callable[[], object] | object]],
    ):
        self.SetServiceTrees(steps)

    def AddUpkeepTree(self, name: str, subtree_or_builder: Callable[[], object] | object):
        self.AddServiceTree(name, subtree_or_builder)

    def ClearUpkeepTrees(self):
        self.ClearServiceTrees()

    def GetUpkeepTreeNames(self) -> list[str]:
        return self.GetServiceTreeNames()

    def AddBuild(self, build: "BTBuildMgr") -> None:
        self.AddServiceTree(f"Build:{build.build_name}", build.get_rotation_tree)

    def AddPartyMemberRecoveryService(
        self: _BottingTreeMemberRecoveryHost,
        *,
        enabled: bool | Callable[[], bool] = True,
        regroup_distance: float = 500.0,
        move_tolerance: float = 100.0,
        retry_interval_ms: float = 2000.0,
        wait_log_interval_ms: float = 15000.0,
        log: bool = True,
        recovery_timeout_ms: float = 60000.0,
    ) -> None:
        self.AddServiceTree(
            'PartyMemberRecoveryService',
            lambda: self.PartyMemberRecoveryServiceTree(
                enabled=enabled,
                regroup_distance=regroup_distance,
                move_tolerance=move_tolerance,
                retry_interval_ms=retry_interval_ms,
                wait_log_interval_ms=wait_log_interval_ms,
                log=log,
                recovery_timeout_ms=recovery_timeout_ms,
            ),
        )

    def EnsurePartyMemberRecoveryService(
        self: _BottingTreeMemberRecoveryHost,
        *,
        enabled: bool | Callable[[], bool] = True,
        regroup_distance: float = 500.0,
        move_tolerance: float = 100.0,
        retry_interval_ms: float = 2000.0,
        wait_log_interval_ms: float = 15000.0,
        log: bool = True,
        recovery_timeout_ms: float = 60000.0,
    ) -> None:
        subtree_or_builder = lambda: self.PartyMemberRecoveryServiceTree(
            enabled=enabled,
            regroup_distance=regroup_distance,
            move_tolerance=move_tolerance,
            retry_interval_ms=retry_interval_ms,
            wait_log_interval_ms=wait_log_interval_ms,
            log=log,
            recovery_timeout_ms=recovery_timeout_ms,
        )
        for index, (service_name, _existing) in enumerate(self._service_steps):
            if service_name != 'PartyMemberRecoveryService':
                continue
            self._service_trees[index][1].reset()
            self._service_steps[index] = (service_name, subtree_or_builder)
            self._service_trees[index] = (service_name, self._coerce_runtime_tree(subtree_or_builder))
            self._rebuild_root_tree()
            return
        self.AddServiceTree('PartyMemberRecoveryService', subtree_or_builder)

    def AddSummoningStonePartyService(
        self: _BottingTreeSummoningServiceHost,
        *,
        enabled: bool | Callable[[], bool] = True,
        map_ids: Sequence[int] | None = None,
        initial_grace_ms: float = 3000.0,
        attempt_interval_ms: float = 5000.0,
        retry_cycle_delay_ms: float = 15000.0,
        log: bool = True,
        excluded_summon_npc_names: Sequence[str] = (),
    ) -> None:
        self.AddServiceTree(
            'SummoningStonePartyService',
            lambda: self.SummoningStonePartyServiceTree(
                enabled=enabled,
                map_ids=map_ids,
                initial_grace_ms=initial_grace_ms,
                attempt_interval_ms=attempt_interval_ms,
                retry_cycle_delay_ms=retry_cycle_delay_ms,
                log=log,
                excluded_summon_npc_names=excluded_summon_npc_names,
            ),
        )

    def EnsureSummoningStonePartyService(
        self: _BottingTreeSummoningServiceHost,
        *,
        enabled: bool | Callable[[], bool] = True,
        map_ids: Sequence[int] | None = None,
        initial_grace_ms: float = 3000.0,
        attempt_interval_ms: float = 5000.0,
        retry_cycle_delay_ms: float = 15000.0,
        log: bool = True,
        excluded_summon_npc_names: Sequence[str] = (),
    ) -> None:
        subtree_or_builder = lambda: self.SummoningStonePartyServiceTree(
            enabled=enabled,
            map_ids=map_ids,
            initial_grace_ms=initial_grace_ms,
            attempt_interval_ms=attempt_interval_ms,
            retry_cycle_delay_ms=retry_cycle_delay_ms,
            log=log,
            excluded_summon_npc_names=excluded_summon_npc_names,
        )
        for index, (service_name, _existing) in enumerate(self._service_steps):
            if service_name != 'SummoningStonePartyService':
                continue
            self._service_steps[index] = (service_name, subtree_or_builder)
            self._service_trees[index] = (service_name, self._coerce_runtime_tree(subtree_or_builder))
            self._rebuild_root_tree()
            return
        self.AddServiceTree('SummoningStonePartyService', subtree_or_builder)

    def AddPartyWipeRecoveryService(
        self,
        default_step_name: str | Callable[[], str | None] | None = None,
        return_interval_ms: float = 1000.0,
        shrine_step_resolver: Callable[[int, tuple[float, float], str], tuple[str, float] | str | None] | None = None,
    ) -> None:
        self.AddServiceTree(
            'PartyWipeRecoveryService',
            lambda: self.PartyWipeRecoveryServiceTree(
                default_step_name=default_step_name,
                return_interval_ms=return_interval_ms,
                shrine_step_resolver=shrine_step_resolver,
            ),
        )

    def EnsurePartyWipeRecoveryService(
        self,
        default_step_name: str | Callable[[], str | None] | None = None,
        return_interval_ms: float = 1000.0,
        shrine_step_resolver: Callable[[int, tuple[float, float], str], tuple[str, float] | str | None] | None = None,
    ) -> None:
        subtree_or_builder = lambda: self.PartyWipeRecoveryServiceTree(
            default_step_name=default_step_name,
            return_interval_ms=return_interval_ms,
            shrine_step_resolver=shrine_step_resolver,
        )
        for index, (service_name, _existing) in enumerate(self._service_steps):
            if service_name != 'PartyWipeRecoveryService':
                continue
            self._service_steps[index] = (service_name, subtree_or_builder)
            self._service_trees[index] = (service_name, self._coerce_runtime_tree(subtree_or_builder))
            self._rebuild_root_tree()
            return
        self.AddServiceTree('PartyWipeRecoveryService', subtree_or_builder)

    def AddFightLeashService(
        self: _BottingTreeFightLeashHost,
        leash: Callable[[], tuple[tuple[float, float], float] | None],
        slack: float = 150.0,
        log: bool = True,
    ) -> None:
        """Keep fights within ``leash()``'s (spot, radius); see FightLeashServiceTree."""
        self.AddServiceTree(
            'FightLeashService',
            lambda: self.FightLeashServiceTree(leash=leash, slack=slack, log=log),
        )

    def EnsureFightLeashService(
        self: _BottingTreeFightLeashHost,
        leash: Callable[[], tuple[tuple[float, float], float] | None],
        slack: float = 150.0,
        log: bool = True,
    ) -> None:
        subtree_or_builder = lambda: self.FightLeashServiceTree(leash=leash, slack=slack, log=log)
        for index, (service_name, _existing) in enumerate(self._service_steps):
            if service_name != 'FightLeashService':
                continue
            self._service_trees[index][1].reset()
            self._service_steps[index] = (service_name, subtree_or_builder)
            self._service_trees[index] = (service_name, self._coerce_runtime_tree(subtree_or_builder))
            self._rebuild_root_tree()
            return
        self.AddServiceTree('FightLeashService', subtree_or_builder)
