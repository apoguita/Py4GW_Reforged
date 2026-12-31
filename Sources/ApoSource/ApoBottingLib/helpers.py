import random
import time
from collections.abc import Callable
from collections.abc import Mapping
from typing import TypedDict
from typing import cast

from Py4GWCoreLib.botting_tree_src.enums import HeroAIStatus
from Py4GWCoreLib.enums_src.Multiboxing_enums import SharedCommandType
from Py4GWCoreLib.native_src.internals.types import PointOrPath
from Py4GWCoreLib.native_src.internals.types import PointPath
from Py4GWCoreLib.native_src.internals.types import Vec2f
from Py4GWCoreLib.py4gwcorelib_src.ActionQueue import ActionQueueManager
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as RoutinesBT

_HEROAI_GUARD_KEY = '__apobottinglib_restore_headless_heroai'
_MULTIBOX_DIALOG_TARGET_KEY = '__apobottinglib_multibox_dialog_target_id'
_MULTIBOX_APPROACH_REFS_KEY = '__apobottinglib_multibox_approach_refs'
_MULTIBOX_APPROACH_STARTED_KEY = '__apobottinglib_multibox_approach_started'
_MULTIBOX_APPROACH_LAST_CHECK_KEY = '__apobottinglib_multibox_approach_last_check'
_MULTIBOX_APPROACH_MISSING_KEY = '__apobottinglib_multibox_approach_missing'
_MULTIBOX_APPROACH_GRACE_MS = 1500
_POST_MOVEMENT_SETTLE_MS = 125
_WAITSPECIAL_EMOTES: tuple[str, ...] = (
    'attention',
    'bowhead',
    'catchbreath',
    'dancenew',
    'drums',
    'excited',
    'fame',
    'flex',
    'flute',
    'guitar',
    'jump',
    'kneel',
    'paper',
    'rock',
    'salute',
    'scissors',
    'sit',
    'violin',
)
_heroai_pause_counter = 0


def _save_headless_heroai_state() -> BehaviorTree:
    started = {'value': False}

    def _save(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if not started['value']:
            ActionQueueManager().ResetAllQueues()
            node.blackboard[_HEROAI_GUARD_KEY] = bool(node.blackboard.get('headless_heroai_enabled', True))
            # Use the documented Core request option for a local-only pause.
            node.blackboard['headless_heroai_sync_followers_request'] = False
            node.blackboard['headless_heroai_enabled_request'] = False
            node.blackboard['headless_heroai_reset_runtime_request'] = True
            started['value'] = True

        if bool(node.blackboard.get('headless_heroai_enabled', True)):
            return BehaviorTree.NodeState.RUNNING
        if node.blackboard.get('HEROAI_STATUS', '') != HeroAIStatus.DISABLED.value:
            return BehaviorTree.NodeState.RUNNING
        if bool(node.blackboard.get('COMBAT_ACTIVE', False)):
            return BehaviorTree.NodeState.RUNNING
        if bool(node.blackboard.get('LOOTING_ACTIVE', False)):
            return BehaviorTree.NodeState.RUNNING
        if bool(node.blackboard.get('USER_INTERRUPT_ACTIVE', False)):
            return BehaviorTree.NodeState.RUNNING
        if bool(node.blackboard.get('PAUSE_MOVEMENT', False)):
            return BehaviorTree.NodeState.RUNNING

        started['value'] = False
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='PauseHeadlessHeroAIUntilReady', action_fn=_save))


def _restore_headless_heroai_state() -> BehaviorTree:
    def _restore(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        restore_enabled = bool(node.blackboard.pop(_HEROAI_GUARD_KEY, node.blackboard.get('headless_heroai_enabled', True)))
        # Restore only this client's headless HeroAI state.
        node.blackboard['headless_heroai_sync_followers_request'] = False
        node.blackboard['headless_heroai_enabled_request'] = restore_enabled
        node.blackboard['headless_heroai_reset_runtime_request'] = True
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name='RestoreHeadlessHeroAIState', action_fn=_restore))


def _wait_until_player_action_settles(
    timeout_ms: int = 4000,
    throttle_interval_ms: int = 100,
) -> BehaviorTree:
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
    from Py4GWCoreLib.Player import Player
    from Py4GWCoreLib.routines_src.Checks import Checks

    queue_names = ('ACTION', 'FAST', 'LOOT', 'MERCHANT', 'SALVAGE', 'IDENTIFY')

    def _is_ready() -> BehaviorTree.NodeState:
        if not Checks.Map.MapValid() or Checks.Map.IsLoading():
            return BehaviorTree.NodeState.SUCCESS

        player_agent_id = Player.GetAgentID()
        if player_agent_id == 0 or not Agent.IsValid(player_agent_id) or Checks.Player.IsDead():
            return BehaviorTree.NodeState.SUCCESS

        if Checks.Player.IsKnockedDown():
            return BehaviorTree.NodeState.RUNNING
        if Checks.Player.IsCasting():
            return BehaviorTree.NodeState.RUNNING
        if GLOBAL_CACHE.SkillBar.GetCasting() != 0:
            return BehaviorTree.NodeState.RUNNING
        if Agent.IsMoving(player_agent_id):
            return BehaviorTree.NodeState.RUNNING
        if Agent.IsAttacking(player_agent_id):
            return BehaviorTree.NodeState.RUNNING

        action_queue_manager = ActionQueueManager()
        for queue_name in queue_names:
            if not action_queue_manager.IsEmpty(queue_name):
                return BehaviorTree.NodeState.RUNNING

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name='WaitUntilPlayerActionSettles',
            condition_fn=_is_ready,
            throttle_interval_ms=max(1, int(throttle_interval_ms)),
            timeout_ms=max(0, int(timeout_ms)),
        )
    )


def _save_shared_heroai_state(guard_key: str) -> BehaviorTree:
    """Snapshot and suspend the local account's shared HeroAI options."""

    def _save(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
        from Py4GWCoreLib.Player import Player

        account_email = str(Player.GetAccountEmail() or '').strip()
        if not account_email:
            node.blackboard[guard_key] = None
            return BehaviorTree.NodeState.SUCCESS

        try:
            options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
        except Exception:
            options = None

        if options is None:
            node.blackboard[guard_key] = None
            return BehaviorTree.NodeState.SUCCESS

        skills = getattr(options, 'Skills', None)
        skill_snapshot = (
            [bool(skills[index]) for index in range(len(skills))]
            if skills is not None
            else []
        )

        node.blackboard[guard_key] = {
            'account_email': account_email,
            'Following': bool(getattr(options, 'Following', False)),
            'Avoidance': bool(getattr(options, 'Avoidance', False)),
            'Looting': bool(getattr(options, 'Looting', False)),
            'Targeting': bool(getattr(options, 'Targeting', False)),
            'Combat': bool(getattr(options, 'Combat', False)),
            'Skills': skill_snapshot,
        }

        for option_name in ('Following', 'Avoidance', 'Looting', 'Targeting', 'Combat'):
            if hasattr(options, option_name):
                setattr(options, option_name, False)

        if skills is not None:
            for index in range(len(skills)):
                skills[index] = False

        try:
            GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(account_email, options)
        except Exception:
            pass

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='SuspendSharedHeroAIOptions',
            action_fn=_save,
        )
    )


def _restore_shared_heroai_state(guard_key: str) -> BehaviorTree:
    """Restore the exact local shared HeroAI state captured by the guard."""

    def _restore(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE

        snapshot = node.blackboard.pop(guard_key, None)
        if not isinstance(snapshot, dict):
            return BehaviorTree.NodeState.SUCCESS

        account_email = str(snapshot.get('account_email', '') or '').strip()
        if not account_email:
            return BehaviorTree.NodeState.SUCCESS

        try:
            options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email)
        except Exception:
            options = None

        if options is None:
            return BehaviorTree.NodeState.SUCCESS

        for option_name in ('Following', 'Avoidance', 'Looting', 'Targeting', 'Combat'):
            if hasattr(options, option_name):
                setattr(options, option_name, bool(snapshot.get(option_name, False)))

        skills = getattr(options, 'Skills', None)
        skill_snapshot = list(snapshot.get('Skills', []) or [])
        if skills is not None:
            for index in range(min(len(skills), len(skill_snapshot))):
                skills[index] = bool(skill_snapshot[index])

        try:
            GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(account_email, options)
        except Exception:
            pass

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='RestoreSharedHeroAIOptions',
            action_fn=_restore,
        )
    )


def _pause_heroai_for_action(action_tree: BehaviorTree, suspend_shared_options: bool = False, *, restore_on_reset: bool = False) -> BehaviorTree:
    global _heroai_pause_counter
    _heroai_pause_counter += 1
    name = f'HeroAIPausedAction_{_heroai_pause_counter}'

    shared_guard_key = f'__apobottinglib_restore_shared_heroai_{name}'
    suspend_shared = (
        [_save_shared_heroai_state(shared_guard_key)]
        if suspend_shared_options
        else []
    )
    guarded_restore_shared = (
        [_restore_shared_heroai_state(shared_guard_key)]
        if suspend_shared_options
        else []
    )
    failure_restore_shared = (
        [_restore_shared_heroai_state(shared_guard_key)]
        if suspend_shared_options
        else []
    )

    guarded_action = RoutinesBT.Composite.Sequence(
        *suspend_shared,
        _save_headless_heroai_state(),
        action_tree,
        _wait_until_player_action_settles(),
        *guarded_restore_shared,
        _restore_headless_heroai_state(),
        name=name,
    )
    restore_after_failure = RoutinesBT.Composite.Sequence(
        _wait_until_player_action_settles(),
        *failure_restore_shared,
        _restore_headless_heroai_state(),
        BehaviorTree(BehaviorTree.FailerNode(name=f'{name}Failed')),
        name=f'{name}RestoreAfterFailure',
    )
    class _PausedActionSelector(BehaviorTree.SelectorNode):
        blackboard: dict[str, object]
        def reset(self) -> None:
            super().reset()
            if restore_on_reset:
                if shared_guard_key in self.blackboard:
                    restore_shared = _restore_shared_heroai_state(shared_guard_key)
                    restore_shared.blackboard = self.blackboard
                    restore_shared.tick()
                if _HEROAI_GUARD_KEY in self.blackboard:
                    restore_headless = _restore_headless_heroai_state()
                    restore_headless.blackboard = self.blackboard
                    restore_headless.tick()

    return BehaviorTree(
        _PausedActionSelector(
            name=name,
            children=[
                BehaviorTree.SubtreeNode(
                    name=f'{name}Run',
                    subtree_fn=lambda node: guarded_action,
                ),
                BehaviorTree.SubtreeNode(
                    name=f'{name}Restore',
                    subtree_fn=lambda node: restore_after_failure,
                ),
            ],
        )
    )


def _movement_with_runtime_pause(
    name: str,
    builder: Callable[[bool], BehaviorTree],
    pause_on_combat: bool | None = None,
) -> BehaviorTree:
    def _subtree(node: BehaviorTree.Node) -> BehaviorTree:
        resolved_pause = bool(node.blackboard.get('pause_on_combat', True)) if pause_on_combat is None else bool(pause_on_combat)
        return builder(resolved_pause)

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name=name,
            subtree_fn=_subtree,
        )
    )


def _coerce_dialog_int(value: int | str) -> int:
    if isinstance(value, str):
        return int(value.strip(), 0)
    return int(value)


def _capture_current_target(target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY) -> BehaviorTree:
    from Py4GWCoreLib.Player import Player

    def _capture(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        target_id = int(Player.GetTargetID() or 0)
        if target_id <= 0:
            return BehaviorTree.NodeState.FAILURE
        node.blackboard[target_blackboard_key] = target_id
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='CaptureCurrentTarget',
            action_fn=_capture,
        )
    )


def _select_multibox_captured_target(
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    log: bool = False,
) -> BehaviorTree:
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        target_id = int(node.blackboard.get(target_blackboard_key, 0) or 0)
        if target_id <= 0:
            return BehaviorTree(
                BehaviorTree.FailerNode(name='SelectCapturedMultiboxTargetMissing')
            )
        return RoutinesBT.Player.ChangeTarget(agent_id=target_id, log=log)

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name='SelectCapturedMultiboxTarget',
            subtree_fn=_build,
        )
    )


def _send_multibox_approach_target(
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    timeout_ms: int = 30000,
    log: bool = False,
    aftercast_ms: int = 100,
) -> BehaviorTree:
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        from Py4GWCoreLib import Range

        target_id = int(node.blackboard.get(target_blackboard_key, 0) or 0)
        if target_id <= 0:
            return BehaviorTree(
                BehaviorTree.FailerNode(name='SendMultiboxApproachMissingTarget')
            )
        approach_timeout_ms = max(1, int(timeout_ms))
        return RoutinesBT.Shared.SendCommand(
            command=SharedCommandType.ApproachInteractionTarget,
            params=(
                float(target_id),
                float(approach_timeout_ms),
                float(Range.Nearby.value),
                0.0,
            ),
            extra_data=('', '', '', ''),
            refs_blackboard_key=_MULTIBOX_APPROACH_REFS_KEY,
            log=log,
            aftercast_ms=aftercast_ms,
        )

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name='SendMultiboxApproachTarget',
            subtree_fn=_build,
        )
    )


def _wait_for_multibox_approach_ready(
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    timeout_ms: int = 30000,
    poll_interval_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    def _is_ready(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from Py4GWCoreLib import Range
        from Py4GWCoreLib.Agent import Agent
        from Py4GWCoreLib.GlobalCache import GLOBAL_CACHE
        from Py4GWCoreLib.Map import Map
        from Py4GWCoreLib.Player import Player

        now = time.monotonic()
        started = node.blackboard.get(_MULTIBOX_APPROACH_STARTED_KEY)
        if started is None:
            started = now
            node.blackboard[_MULTIBOX_APPROACH_STARTED_KEY] = now
            node.blackboard[_MULTIBOX_APPROACH_LAST_CHECK_KEY] = 0.0
            node.blackboard[_MULTIBOX_APPROACH_MISSING_KEY] = []

        wait_ms = max(1, int(timeout_ms)) + _MULTIBOX_APPROACH_GRACE_MS
        deadline = float(started) + wait_ms / 1000.0
        last_check = float(node.blackboard.get(_MULTIBOX_APPROACH_LAST_CHECK_KEY, 0.0) or 0.0)
        interval = max(10, int(poll_interval_ms)) / 1000.0
        if now - last_check < interval and now < deadline:
            return BehaviorTree.NodeState.RUNNING
        node.blackboard[_MULTIBOX_APPROACH_LAST_CHECK_KEY] = now

        target_id = int(node.blackboard.get(target_blackboard_key, 0) or 0)
        refs = list(node.blackboard.get(_MULTIBOX_APPROACH_REFS_KEY, []) or [])
        if target_id <= 0 or not Agent.IsValid(target_id):
            message = f'Multibox approach failed: target {target_id} is not valid.'
            node.blackboard[_MULTIBOX_APPROACH_MISSING_KEY] = ['target']
            _log_multibox_approach_warning(message)
            node.blackboard.pop(_MULTIBOX_APPROACH_STARTED_KEY, None)
            node.blackboard.pop(_MULTIBOX_APPROACH_LAST_CHECK_KEY, None)
            return BehaviorTree.NodeState.FAILURE

        if not refs:
            _finish_multibox_approach_wait(node)
            return BehaviorTree.NodeState.SUCCESS

        target_x, target_y = Agent.GetXY(target_id)
        leader_map = (
            int(Map.GetMapID() or 0),
            int(Map.GetRegion()[0] or 0),
            int(Map.GetDistrict() or 0),
            int(Map.GetLanguage()[0] or 0),
        )
        sender_email = str(Player.GetAccountEmail() or '')
        command_value = int(SharedCommandType.ApproachInteractionTarget)
        max_distance_squared = float(Range.Nearby.value) ** 2
        missing: list[str] = []

        for receiver_email, message_index in refs:
            receiver = str(receiver_email or '')
            issues: list[str] = []
            inbox = GLOBAL_CACHE.ShMem.GetInbox(int(message_index))
            is_active = (
                bool(getattr(inbox, 'Active', False))
                and str(getattr(inbox, 'ReceiverEmail', '') or '') == receiver
                and str(getattr(inbox, 'SenderEmail', '') or '') == sender_email
                and int(getattr(inbox, 'Command', -1)) == command_value
            )
            if is_active:
                issues.append('handler')

            account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(receiver)
            if account is None:
                issues.append('account')
            else:
                account_map = (
                    int(account.AgentData.Map.MapID),
                    int(account.AgentData.Map.Region),
                    int(account.AgentData.Map.District),
                    int(account.AgentData.Map.Language),
                )
                if account_map != leader_map:
                    issues.append('map')
                position = account.AgentData.Pos
                dx = float(position.x) - target_x
                dy = float(position.y) - target_y
                if dx * dx + dy * dy > max_distance_squared:
                    issues.append('distance')
                if int(getattr(account.AgentData, 'TargetID', 0) or 0) != target_id:
                    issues.append('target')

            if issues:
                missing.append(f'{receiver} ({"+".join(issues)})')

        if not missing:
            _finish_multibox_approach_wait(node)
            return BehaviorTree.NodeState.SUCCESS

        node.blackboard[_MULTIBOX_APPROACH_MISSING_KEY] = missing
        if now >= deadline:
            _log_multibox_approach_warning(
                f'Multibox approach timed out for target {target_id}: '
                + ', '.join(missing)
            )
            node.blackboard.pop(_MULTIBOX_APPROACH_STARTED_KEY, None)
            node.blackboard.pop(_MULTIBOX_APPROACH_LAST_CHECK_KEY, None)
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='WaitForMultiboxApproachReady',
            action_fn=_is_ready,
        )
    )


def _finish_multibox_approach_wait(node: BehaviorTree.Node) -> None:
    node.blackboard[_MULTIBOX_APPROACH_MISSING_KEY] = []
    node.blackboard[_MULTIBOX_APPROACH_REFS_KEY] = []
    node.blackboard.pop(_MULTIBOX_APPROACH_STARTED_KEY, None)
    node.blackboard.pop(_MULTIBOX_APPROACH_LAST_CHECK_KEY, None)


def _log_multibox_approach_warning(message: str) -> None:
    try:
        import PySystem

        PySystem.Console.Log(
            'WaitForMultiboxApproachReady',
            message,
            PySystem.Console.MessageType.Warning,
        )
    except Exception:
        pass


def _send_multibox_auto_dialog(button_number: int, log: bool = False, aftercast_ms: int = 100) -> BehaviorTree:
    return RoutinesBT.Shared.SendAndWait(
        command=SharedCommandType.SendDialog,
        params=(float(int(button_number)), 0.0, 0.0, 0.0),
        extra_data=('auto', '', '', ''),
        timeout_ms=10000,
        poll_interval_ms=100,
        log=log,
        aftercast_ms=aftercast_ms,
    )


def _send_multibox_manual_dialog(dialog_id: int | str, log: bool = False, aftercast_ms: int = 100) -> BehaviorTree:
    return RoutinesBT.Shared.SendAndWait(
        command=SharedCommandType.SendManualDialog,
        params=(float(_coerce_dialog_int(dialog_id)), 0.0, 0.0, 0.0),
        timeout_ms=10000,
        poll_interval_ms=100,
        log=log,
        aftercast_ms=aftercast_ms,
    )


def _send_multibox_dialog_to_target(
    dialog_id: int | str,
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    log: bool = False,
    aftercast_ms: int = 100,
) -> BehaviorTree:
    dialog_value = float(_coerce_dialog_int(dialog_id))

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name='SendMultiboxDialogToTarget',
            subtree_fn=lambda node: RoutinesBT.Shared.SendAndWait(
                command=SharedCommandType.SendDialogToTarget,
                params=(
                    float(int(node.blackboard.get(target_blackboard_key, 0) or 0)),
                    dialog_value,
                    0.0,
                    0.0,
                ),
                timeout_ms=20000,
                poll_interval_ms=100,
                log=log,
                aftercast_ms=aftercast_ms,
            ),
        )
    )


def _send_multibox_take_dialog_with_target(
    button_number: int,
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    log: bool = False,
    aftercast_ms: int = 100,
) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name='SendMultiboxTakeDialogWithTarget',
            subtree_fn=lambda node: RoutinesBT.Shared.SendAndWait(
                command=SharedCommandType.TakeDialogWithTarget,
                params=(
                    float(int(node.blackboard.get(target_blackboard_key, 0) or 0)),
                    float(int(button_number)),
                    0.0,
                    0.0,
                ),
                timeout_ms=20000,
                poll_interval_ms=100,
                log=log,
                aftercast_ms=aftercast_ms,
            ),
        )
    )


def _send_multibox_get_blessing_with_target(
    buttons: int | list[int] | tuple[int, ...],
    *,
    target_blackboard_key: str = _MULTIBOX_DIALOG_TARGET_KEY,
    log: bool = False,
    aftercast_ms: int = 100,
) -> BehaviorTree:
    if isinstance(buttons, int):
        resolved_buttons = [int(buttons)]
    else:
        resolved_buttons = [int(button) for button in buttons]

    buttons_csv = ','.join(str(button) for button in resolved_buttons)
    first_button = resolved_buttons[0] if resolved_buttons else 0

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name='SendMultiboxGetBlessingWithTarget',
            subtree_fn=lambda node: RoutinesBT.Shared.SendAndWait(
                command=SharedCommandType.GetBlessing,
                params=(
                    float(int(node.blackboard.get(target_blackboard_key, 0) or 0)),
                    float(first_button),
                    0.0,
                    0.0,
                ),
                extra_data=('auto', buttons_csv, '', ''),
                timeout_ms=max(20_000, 15_000 + 4_000 * len(resolved_buttons)),
                poll_interval_ms=100,
                log=log,
                aftercast_ms=aftercast_ms,
            ),
        )
    )


def _final_point(pos: PointOrPath) -> Vec2f:
    point = PointPath.final_point(pos)
    if point is None:
        raise ValueError('PointPath cannot be empty.')
    return point


def _wait_special(emote: str | None = None, duration_ms: int = 0, log: bool = False) -> BehaviorTree:
    def _pick_emote(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        node.blackboard['waitspecial_emote'] = emote or random.choice(_WAITSPECIAL_EMOTES)
        return BehaviorTree.NodeState.SUCCESS

    return RoutinesBT.Composite.Sequence(
        BehaviorTree(
            BehaviorTree.ActionNode(
                name='WaitSpecialPickEmote',
                action_fn=_pick_emote,
            )
        ),
        BehaviorTree(
            BehaviorTree.SubtreeNode(
                name='WaitSpecialSendEmote',
                subtree_fn=lambda node: RoutinesBT.Player.SendChatCommand(
                    command=str(node.blackboard.get('waitspecial_emote', 'dance')),
                    log=log,
                ),
            )
        ),
        RoutinesBT.Player.Wait(duration_ms=duration_ms, log=log),
        name='WaitSpecial',
    )


def _wait_until_player_stops_moving(
    timeout_ms: int = 2000,
    throttle_interval_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.Player import Player

    def _not_moving() -> BehaviorTree.NodeState:
        if not Agent.IsMoving(Player.GetAgentID()):
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name='WaitUntilPlayerStopsMoving',
            condition_fn=_not_moving,
            throttle_interval_ms=max(1, int(throttle_interval_ms)),
            timeout_ms=max(0, int(timeout_ms)),
        )
    )


class _MoveAndKillStep(TypedDict, total=False):
    pos: PointOrPath
    path: PointOrPath
    clear_area_radius: float
    pause_on_combat: bool | None
    flag_heroes_to_waypoint: bool


def _coerce_vanquish_step(
    step: object,
    clear_area_radius: float,
    pause_on_combat: bool | None,
    flag_heroes_to_waypoint: bool,
) -> tuple[PointOrPath, float, bool | None, bool]:
    if isinstance(step, Mapping):
        step_data = cast(_MoveAndKillStep, dict(step))
        resolved_pos = step_data.get('pos', step_data.get('path'))
        step_clear_area_radius = float(step_data.get('clear_area_radius', clear_area_radius))
        step_pause_on_combat = cast(bool | None, step_data.get('pause_on_combat', pause_on_combat))
        step_flag_heroes_to_waypoint = bool(step_data.get('flag_heroes_to_waypoint', flag_heroes_to_waypoint))
    else:
        resolved_pos = cast(PointOrPath | None, step)
        step_clear_area_radius = clear_area_radius
        step_pause_on_combat = pause_on_combat
        step_flag_heroes_to_waypoint = flag_heroes_to_waypoint

    if resolved_pos is None:
        raise ValueError('VanquishNode steps must provide `pos` or `path`.')

    return (
        resolved_pos,
        step_clear_area_radius,
        step_pause_on_combat,
        step_flag_heroes_to_waypoint,
    )
