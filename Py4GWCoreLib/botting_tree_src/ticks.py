from typing import Any
from typing import Protocol

import PySystem

from ..GlobalCache import GLOBAL_CACHE
from ..Routines import Routines
from ..UIManager import UIManager
from ..py4gwcorelib_src.BehaviorTree import BehaviorTree
from .account_config import BottingTreeAccountConfig
from .enums import HeroAIStatus, PlannerStatus


class _BottingTreeTicksHost(Protocol):
    account_config: BottingTreeAccountConfig
    started: bool
    paused: bool
    pause_on_combat: bool
    pause_planner_on_combat: bool
    pause_planner_on_looting: bool
    headless_heroai: Any
    planner_tree: BehaviorTree | None
    _last_heroai_state: str | None
    _last_planner_gate_state: str | None

    def SetMultiAccount(self, multi_account: bool, *, apply_runtime: bool = True) -> bool: ...
    def SetIsolationEnabled(self, enabled: bool) -> bool: ...
    def SetHeadlessHeroAIEnabled(self, enabled: bool, *, reset_runtime: bool = True, sync_followers: bool = True) -> None: ...
    def IsHeadlessHeroAIEnabled(self) -> bool: ...
    def SetCombatEnabled(self, enabled: bool) -> bool: ...
    def IsCombatEnabled(self) -> bool: ...
    def _disable_heroai_widget_for_headless(self) -> None: ...
    def SetLootingEnabled(self, enabled: bool) -> None: ...
    def IsLootingEnabled(self) -> bool: ...
    def SetResurrectionScrollEnabled(self, enabled: bool) -> None: ...
    def IsResurrectionScrollEnabled(self) -> bool: ...
    def ConfigureAutoInventoryHandler(self, enabled: bool | None = None, *, restore_on_stop: bool = True) -> None: ...
    def _apply_auto_inventory_handler_policy(self) -> bool: ...
    def IsAutoInventoryHandlerEnabled(self) -> bool: ...
    def ConfigureWidget(self, widget_name: str, enabled: bool, *, restore_on_stop: bool = True) -> None: ...
    def _apply_widget_policies(self) -> bool: ...
    def EnsureHeroAIOptionsEnabled(self) -> None: ...
    def _should_log_heroai_state(self, state: str) -> bool: ...
    def RestoreAccountIsolation(self) -> bool: ...
    def _release_runtime_state(self) -> None: ...
    def GetNamedPlannerStepNames(self) -> list[str]: ...
    def GetServiceTreeNames(self) -> list[str]: ...


class BottingTreeTicksMixin:
    def _tick_heroai(self: _BottingTreeTicksHost, node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        bb = node.blackboard
        requested_multi_account = bb.pop('multi_account_request', None)
        if isinstance(requested_multi_account, bool):
            self.SetMultiAccount(requested_multi_account)
        bb.update(self.account_config.as_blackboard_state())

        requested_isolation = bb.pop('account_isolation_enabled_request', None)
        if isinstance(requested_isolation, bool):
            self.SetIsolationEnabled(requested_isolation)
        bb.update(self.account_config.as_blackboard_state())

        requested_enabled = bb.pop('headless_heroai_enabled_request', None)
        requested_reset_runtime = bool(bb.pop('headless_heroai_reset_runtime_request', True))
        requested_sync_followers = bool(bb.pop('headless_heroai_sync_followers_request', True))
        if isinstance(requested_enabled, bool):
            self.SetHeadlessHeroAIEnabled(
                requested_enabled,
                reset_runtime=requested_reset_runtime,
                sync_followers=requested_sync_followers,
            )
        bb['headless_heroai_enabled'] = self.IsHeadlessHeroAIEnabled()
        if self.started and not self.paused and self.IsHeadlessHeroAIEnabled():
            self._disable_heroai_widget_for_headless()

        requested_looting_enabled = bb.pop('looting_enabled_request', None)
        if isinstance(requested_looting_enabled, bool):
            self.SetLootingEnabled(requested_looting_enabled)
        bb['looting_enabled'] = self.IsLootingEnabled()

        requested_combat_enabled = bb.pop('combat_enabled_request', None)
        if isinstance(requested_combat_enabled, bool):
            self.SetCombatEnabled(requested_combat_enabled)
        bb['combat_enabled'] = self.IsCombatEnabled()

        requested_resurrection_scroll_enabled = bb.pop('resurrection_scroll_enabled_request', None)
        if isinstance(requested_resurrection_scroll_enabled, bool):
            self.SetResurrectionScrollEnabled(requested_resurrection_scroll_enabled)
        bb['resurrection_scroll_enabled'] = self.IsResurrectionScrollEnabled()

        requested_auto_inventory_handler_enabled = bb.pop('auto_inventory_handler_enabled_request', None)
        if isinstance(requested_auto_inventory_handler_enabled, bool):
            self.ConfigureAutoInventoryHandler(
                requested_auto_inventory_handler_enabled,
                restore_on_stop=True,
            )
        self._apply_auto_inventory_handler_policy()
        bb['auto_inventory_handler_enabled'] = self.IsAutoInventoryHandlerEnabled()

        requested_widget_enabled = bb.pop('widget_enabled_requests', None)
        if isinstance(requested_widget_enabled, dict):
            for widget_name, enabled in requested_widget_enabled.items():
                if isinstance(enabled, bool):
                    self.ConfigureWidget(str(widget_name), enabled, restore_on_stop=True)
        self._apply_widget_policies()

        requested_pause_on_combat = bb.pop('pause_on_combat_request', None)
        if isinstance(requested_pause_on_combat, bool):
            self.pause_on_combat = requested_pause_on_combat
        bb['pause_on_combat'] = self.pause_on_combat

        if not self.started or self.paused:
            bb['COMBAT_ACTIVE'] = False
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = ''
            return BehaviorTree.NodeState.RUNNING

        if not self.IsHeadlessHeroAIEnabled():
            if self._should_log_heroai_state('disabled'):
                PySystem.Console.Log('BottingTree', 'Headless HeroAI is disabled.', PySystem.Console.MessageType.Info)
            self._last_heroai_state = 'disabled'
            bb['COMBAT_ACTIVE'] = False
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.DISABLED.value
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = ''
            self.headless_heroai.reset()
            return BehaviorTree.NodeState.RUNNING

        # Never let HeroAI resume combat while an NPC dialog is still open.
        # Planner/dialog steps must remain free to continue, so this guard lives
        # in the HeroAI tick instead of blocking MoveAndDialog/SendDialog.
        if UIManager.IsNPCDialogVisible():
            if self._should_log_heroai_state('npc_dialog'):
                PySystem.Console.Log(
                    'BottingTree',
                    'HeroAI paused because an NPC dialog is open.',
                    PySystem.Console.MessageType.Info,
                )
            self._last_heroai_state = 'npc_dialog'
            bb['COMBAT_ACTIVE'] = False
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.NPC_DIALOG.value
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = self.headless_heroai.GetBuildContractName()
            self.headless_heroai.reset()
            return BehaviorTree.NodeState.RUNNING

        self.EnsureHeroAIOptionsEnabled()

        if Routines.Checks.Map.IsLoading() or not Routines.Checks.Map.IsExplorable():
            self._last_heroai_state = 'waiting_map'
            bb['COMBAT_ACTIVE'] = False
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.WAITING_MAP.value
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = ''
            self.headless_heroai.reset()
            return BehaviorTree.NodeState.RUNNING

        if Routines.Checks.Player.IsDead():
            if self._last_heroai_state != 'player_dead':
                # This early return bypasses HeadlessHeroAI.initialize(), which
                # normally cancels the build coroutine when the player dies.
                self.headless_heroai.heroai_build.ResetTickExecution()
                PySystem.Console.Log('BottingTree', 'Local death: HeroAI combat execution cleared.', PySystem.Console.MessageType.Info)
            if self._should_log_heroai_state('player_dead'):
                PySystem.Console.Log('BottingTree', 'HeroAI paused because player is dead.', PySystem.Console.MessageType.Warning)
            self._last_heroai_state = 'player_dead'
            bb['COMBAT_ACTIVE'] = False
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.PLAYER_DEAD.value
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = self.headless_heroai.GetBuildContractName()
            return BehaviorTree.NodeState.RUNNING

        if self._last_heroai_state == 'player_dead':
            # Rebuild transient combat execution once on local revival, without
            # resetting the planner, recovery services, or named step.
            # HeadlessHeroAI.reset() defaults combat to enabled; preserve policy.
            combat_enabled = self.IsCombatEnabled()
            self.headless_heroai.reset()
            self.SetCombatEnabled(combat_enabled)
            self._last_heroai_state = None
            PySystem.Console.Log('BottingTree', 'Local revival: HeroAI runtime reset; planner step preserved.', PySystem.Console.MessageType.Info)

        if Routines.Checks.Player.IsKnockedDown():
            if self._should_log_heroai_state('knocked_down'):
                PySystem.Console.Log('BottingTree', 'HeroAI paused because player is knocked down.', PySystem.Console.MessageType.Warning)
            self._last_heroai_state = 'knocked_down'
            bb['COMBAT_ACTIVE'] = bool(self.headless_heroai.cached_data.IsHeadlessCombatPauseActive())
            bb['LOOTING_ACTIVE'] = False
            bb['PAUSE_MOVEMENT'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.PLAYER_KNOCKED_DOWN.value
            bb['HEROAI_SUCCESS'] = False
            bb['HEROAI_BUILD_CONTRACT'] = self.headless_heroai.GetBuildContractName()
            return BehaviorTree.NodeState.RUNNING

        self.headless_heroai.tick()
        bb['headless_heroai_cached_data'] = self.headless_heroai.cached_data
        bb['USER_INTERRUPT_ACTIVE'] = self.headless_heroai.IsUserInterrupting()
        bb['LOOTING_ACTIVE'] = self.headless_heroai.IsLootingActive()
        bb['PAUSE_MOVEMENT'] = bool(bb['LOOTING_ACTIVE'] or bb['USER_INTERRUPT_ACTIVE'])
        bb['HEROAI_BUILD_CONTRACT'] = self.headless_heroai.GetBuildContractName()

        combat_active = bool(self.headless_heroai.cached_data.IsHeadlessCombatPauseActive())

        if combat_active:
            if self._last_heroai_state != 'combat':
                self._last_heroai_state = 'combat'
            bb['COMBAT_ACTIVE'] = True
            bb['HEROAI_STATUS'] = HeroAIStatus.COMBAT_TICK.value
        else:
            if self._last_heroai_state != 'ooc':
                self._last_heroai_state = 'ooc'
            bb['COMBAT_ACTIVE'] = False
            bb['HEROAI_STATUS'] = HeroAIStatus.OOC_TICK.value

        bb['HEROAI_SUCCESS'] = bool(self.headless_heroai.heroai_build.DidTickSucceed())
        return BehaviorTree.NodeState.RUNNING

    def _tick_planner(self: _BottingTreeTicksHost, node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        bb = node.blackboard

        def _mark_planner_suspended() -> None:
            # One generation per interruption of the planner tick stream.
            if not bb.get('planner_policy_suspended', False):
                bb['MOVE_WATCHDOG_PAUSE_EPOCH'] = int(
                    bb.get('MOVE_WATCHDOG_PAUSE_EPOCH', 0) or 0
                ) + 1
            bb['planner_policy_suspended'] = True

        if not self.started or self.paused:
            _mark_planner_suspended()
            bb['PLANNER_STATUS'] = PlannerStatus.IDLE.value
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            return BehaviorTree.NodeState.RUNNING

        # Keep the planner frozen for the whole recovery transaction, not only
        # while the party is physically dead. On the first shrine-revival frame
        # the party may already be alive, but the recovery service still needs one
        # tick to resolve and request the correct named step restart.
        if (
            bool(bb.get('party_wipe_recovery_active', False))
            or Routines.Checks.Party.IsPartyWiped()
            or GLOBAL_CACHE.Party.IsPartyDefeated()
        ):
            _mark_planner_suspended()
            bb['PLANNER_STATUS'] = 'PAUSED: Party wipe recovery'
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            return BehaviorTree.NodeState.RUNNING

        # A partial party death is owned by the shared member-recovery service.
        # Freeze the planner immediately, including the first frame before the
        # parallel service branch has published its active flag.
        if (
            'PartyMemberRecoveryService' in self.GetServiceTreeNames()
            and not bool(bb.get('party_member_recovery_released', False))
            and (
                bool(bb.get('party_member_recovery_active', False))
                or Routines.Checks.Party.IsPartyMemberDead()
            )
        ):
            _mark_planner_suspended()
            bb['PLANNER_STATUS'] = 'PAUSED: Party member recovery'
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            return BehaviorTree.NodeState.RUNNING

        # The fight leash walks the player back to its spot; no route movement may pull the other way.
        if (
            'FightLeashService' in self.GetServiceTreeNames()
            and bool(bb.get('fight_leash_active', False))
        ):
            _mark_planner_suspended()
            bb['PLANNER_STATUS'] = 'PAUSED: Fight leash'
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            return BehaviorTree.NodeState.RUNNING

        # Existing callers keep ticking exactly as before unless they opt in.
        suspend_for_combat = (
            self.pause_planner_on_combat
            and self.pause_on_combat
            and bool(bb.get('COMBAT_ACTIVE', False))
        )
        suspend_for_looting = (
            self.pause_planner_on_looting
            and bool(bb.get('LOOTING_ACTIVE', False))
        )
        if suspend_for_combat or suspend_for_looting:
            gate_state = 'paused_on_combat' if suspend_for_combat else 'paused_on_looting'
            self._last_planner_gate_state = gate_state
            bb['PLANNER_STATUS'] = (
                PlannerStatus.PAUSED_ON_COMBAT.value
                if suspend_for_combat
                else PlannerStatus.PAUSED_ON_LOOTING.value
            )
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_HEROAI.value
            _mark_planner_suspended()
            return BehaviorTree.NodeState.RUNNING

        bb.pop('planner_policy_suspended', None)

        if bb.get('COMBAT_ACTIVE', False) and self.pause_on_combat:
            if self._last_planner_gate_state != 'paused_on_combat':
                self._last_planner_gate_state = 'paused_on_combat'
            bb['PLANNER_STATUS'] = PlannerStatus.PAUSED_ON_COMBAT.value
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_HEROAI.value
        elif bb.get('LOOTING_ACTIVE', False):
            if self._last_planner_gate_state != 'paused_on_looting':
                self._last_planner_gate_state = 'paused_on_looting'
            bb['PLANNER_STATUS'] = PlannerStatus.PAUSED_ON_LOOTING.value
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_HEROAI.value

        if self.planner_tree is None:
            if self._last_planner_gate_state != 'idle_no_planner':
                PySystem.Console.Log('BottingTree', 'Planner tree is not set; planner idling.', PySystem.Console.MessageType.Warning)
                self._last_planner_gate_state = 'idle_no_planner'
            bb['PLANNER_STATUS'] = PlannerStatus.IDLE.value
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            return BehaviorTree.NodeState.RUNNING

        self._last_planner_gate_state = 'planner_tick'
        bb['PLANNER_STATUS'] = PlannerStatus.TICK.value
        bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
        self.planner_tree.blackboard = bb
        planner_result = BehaviorTree.Node._normalize_state(self.planner_tree.tick())
        if planner_result is None:
            raise TypeError('Planner tree returned a non-NodeState result.')
        if planner_result == BehaviorTree.NodeState.SUCCESS:
            PySystem.Console.Log('BottingTree', 'Planner tree completed.', PySystem.Console.MessageType.Success)
            bb['PLANNER_STATUS'] = 'PLANNER: Completed'
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            self.started = False
            self.paused = False
            self.RestoreAccountIsolation()
            self._release_runtime_state()
        elif planner_result == BehaviorTree.NodeState.FAILURE:
            bb['PLANNER_OWNER'] = PlannerStatus.OWNER_PLANNER.value
            current_step_name = str(bb.get('current_step_name', '') or '')
            named_step_names = self.GetNamedPlannerStepNames()
            if current_step_name and current_step_name in named_step_names:
                PySystem.Console.Log(
                    'BottingTree',
                    f"Planner step '{current_step_name}' failed. Restarting the current named step.",
                    PySystem.Console.MessageType.Warning,
                )
                bb['PLANNER_STATUS'] = f'PLANNER: Restarting {current_step_name}'
                bb['restart_step_name_request'] = current_step_name
            else:
                PySystem.Console.Log('BottingTree', 'Planner tree failed.', PySystem.Console.MessageType.Warning)
                bb['PLANNER_STATUS'] = 'PLANNER: Failed'
                self.started = False
                self.paused = False
                self.RestoreAccountIsolation()
                self._release_runtime_state()
        return BehaviorTree.NodeState.RUNNING

    def _tick_service_tree(
        self: _BottingTreeTicksHost,
        node: BehaviorTree.Node,
        service_tree: BehaviorTree,
        service_name: str,
    ) -> BehaviorTree.NodeState:
        if not self.started or self.paused:
            return BehaviorTree.NodeState.RUNNING

        service_tree.blackboard = node.blackboard
        service_result = BehaviorTree.Node._normalize_state(service_tree.tick())
        if service_result is None:
            raise TypeError(f"Service tree '{service_name}' returned a non-NodeState result.")
        if service_result in (BehaviorTree.NodeState.SUCCESS, BehaviorTree.NodeState.FAILURE):
            PySystem.Console.Log(
                'BottingTree',
                f"Upkeep tree '{service_name}' returned {service_result.name}.",
                PySystem.Console.MessageType.Info if service_result == BehaviorTree.NodeState.SUCCESS else PySystem.Console.MessageType.Warning,
            )
        if service_result in (BehaviorTree.NodeState.SUCCESS, BehaviorTree.NodeState.FAILURE):
            service_tree.reset()
        return BehaviorTree.NodeState.RUNNING