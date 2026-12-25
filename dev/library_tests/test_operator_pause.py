from __future__ import annotations
import __future__ as future_flags

import ast
import sys
import unittest
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS
from typing import Any
from typing import cast

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]


def load(relative: str, symbol: str, scope: dict[str, Any], baseline: bool = False) -> Any:
    path = ROOT / relative
    nodes = ast.parse(path.read_text(encoding='utf-8-sig')).body
    chosen: ast.ClassDef | ast.FunctionDef | None = None
    names = symbol.split('.')
    for name in names:
        chosen = next(n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == name)
        nodes = chosen.body
    assert chosen is not None
    if isinstance(chosen, ast.FunctionDef):
        chosen.decorator_list = []
    exec(compile(ast.fix_missing_locations(ast.Module(body=[chosen], type_ignores=[])),
                 str(path), 'exec', flags=future_flags.annotations.compiler_flag), scope)
    return scope[names[-1]]


def module(name: str, **fields: Any) -> ModuleType:
    result = ModuleType(name)
    result.__dict__.update(fields)
    sys.modules[name] = result
    return result


def noop(*args: Any, **kwargs: Any) -> None:
    pass


class Options:
    def __init__(self) -> None:
        self.Following = False
        self.Avoidance = True
        self.Looting = False
        self.Targeting = True
        self.Combat = True
        self.Skills = [True, False, True, False, False, True, True, False]

    def values(self) -> tuple[Any, ...]:
        return (self.Following, self.Avoidance, self.Looting, self.Targeting,
                self.Combat, tuple(self.Skills))


class Toggle:
    def __init__(self, active: bool) -> None:
        self.active = active

    def is_active(self) -> bool:
        return self.active

    def set_now(self, key: str, value: bool) -> None:
        self.active = value


class PauseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.modules = dict(sys.modules)
        self.addCleanup(self.restore_modules)
        self.email = 'account-a'
        self.options = {'account-a': Options(), 'account-b': Options()}
        self.original = {key: item.values() for key, item in self.options.items()}
        self.absent: set[str] = set()
        self.read_count = 0
        self.fail_reads: set[int] = set()
        self.commands: list[str] = []
        self.route_ticks = 0
        self.owner_available = True
        self.cache = NS(ShMem=NS(GetHeroAIOptionsFromEmail=self.get_options,
                                SetHeroAIOptionsByEmail=noop, GetAllMessages=self.get_messages,
                                MarkMessageAsRunning=noop, MarkMessageAsFinished=noop))
        console = NS(MessageType=NS(Info=0, Warning=1, Error=2, Success=3, Debug=4))
        self.player = NS(GetAccountEmail=self.get_email, GetAgentID=self.get_agent,
                         GetXY=self.get_xy, Move=self.move)
        self.routines = NS(Yield=NS(wait=self.wait, Movement=NS()))
        module('py4gw.engine.game.Player', Player=self.player)
        module('py4gw.engine.bot_building.Routines', Routines=self.routines)
        module('py4gw.engine.systems.global_cache', GLOBAL_CACHE=self.cache)
        module('py4gw.engine.game.UIManager', UIManager=NS(Keypress=self.keypress))
        module('py4gw.engine.systems.hero_ai.route_combat_policy', clear_route_combat_policy=noop)
        module('py4gw.engine.bot_building.steps.behaviour_trees.hero_flags', PollLegacyHeroFlagCleanup=self.no_cleanup)
        module('py4gw.engine.systems.accounts.shared_memory.HeroAIOptionStruct', HeroAIOptionStruct=Options)
        module('py4gw.engine.systems.accounts.shared_memory.Globals', SHMEM_MAX_NUMBER_OF_SKILLS=8)
        module('py4gw.engine.systems.hero_ai.settings', Settings=type('Settings', (), {
            'COMBAT_RANGE_MODE_LEGACY': 'legacy', 'set_runtime_combat_range_mode_override': noop}))
        fsm_scope = {'ConsoleLog': noop, 'Console': console, 'PySystem': NS(Console=console),
                     'ThrottledTimer': self.timer, 'Timer': self.timer, '_garden_loot_checkpoint': noop}
        self.fsm = load('apps/py4gw/engine/basics/FSM.py', 'FSM', fsm_scope)('test')
        self.state = NS(name='route', id=0, execute=self.execute_route, can_exit=self.no_cleanup,
                        poll_next_state=self.no_next, reset=noop, enter=noop)
        self.fsm.states = [self.state]
        self.fsm.start()
        stop_scope = {'__package__': 'py4gw.engine.bot_building.steps.coroutines',
                      'ControlAction': NS(ControlAction_MoveBackward=NS(value=1)),
                      'wait': self.wait, 'ConsoleLog': noop, 'Console': console}
        self.routines.Yield.Movement.StopMovement = load(
            'apps/py4gw/engine/bot_building/steps/coroutines/movement.py', 'Movement.StopMovement', stop_scope)
        self.messaging: dict[str, Any] = {
            'GLOBAL_CACHE': self.cache, 'HeroAIoptions': Options, 'SHMEM_MAX_NUMBER_OF_SKILLS': 8,
            'hero_ai_snapshots': {}, '_heroai_holds': {}, '_heroai_leases': {}, 'trace_movement_event': noop,
            '_HERO_AI_SUSPENDING_COMMANDS': set(), 'ConsoleLog': noop, 'Console': console,
            'MODULE_NAME': 'Messaging', 'Routines': self.routines}
        names = ['SnapshotHeroAIOptions', 'RestoreHeroAISnapshot', 'DisableHeroAIOptions',
                 'EnableHeroAIOptions', '_hero_ai_options_all_disabled',
                 '_has_active_hero_ai_suspending_message', 'HealStaleHeroAISnapshot',
                 '_acquire_heroai_hold', '_release_heroai_hold',
                 'AcquireHeroAIHold', 'ReleaseHeroAIHold', 'MessageDisableHeroAI', 'MessageEnableHeroAI']
        for name in names:
            load('apps/py4gw/widgets/system/messaging/widget.py', name, self.messaging)
        self.owner = NS(**{name: self.messaging[name] for name in names})
        handler = NS(get_widget_info=self.get_widget, is_widget_enabled=self.enabled,
                     disable_widget=noop, enable_widget=noop)
        module('py4gw.engine.systems.widget_loader.widget_manager', get_widget_handler=self.get_handler)
        self.handler = handler
        self.config = NS(FSM=self.fsm, fsm_running=True, initialized=True,
                         state_description='Running', upkeep=NS(hero_ai=Toggle(True),
                         hero_ai_paused=Toggle(False)), pause_on_danger_fn=self.no_cleanup)
        bot_scope: dict[str, Any] = {'__package__': 'py4gw'}
        names = ['Pause', 'Resume', '_release_operator_pause', 'Stop', 'Start',
                 'StartAtStep', 'ResetHeroAICombatState', 'Update']
        bot_cls: Any = type('Bot', (), {name: load('apps/py4gw/engine/bot_building/botting/Botting.py', 'BottingClass.'+name, bot_scope) for name in names})
        self.bot: Any = bot_cls()
        self.bot.config = self.config
        self.bot._start_coroutines = noop
        up_scope: dict[str, Any] = {'Player': self.player, 'GLOBAL_CACHE': self.cache,
                                  'cast': cast, '_HeroAIPauseOwner': Any,
                                  '__package__': 'py4gw.engine.bot_building.botting.helper_modules',
                                  'Agent': NS(IsMoving=self.no_cleanup)}
        up_cls: Any = type('Upkeepers', (), {name: load(
            'apps/py4gw/engine/bot_building/botting/helper_modules/Upkeepers.py', '_Upkeepers.'+name, up_scope)
            for name in ['__init__', 'apply_hero_ai_pause', 'release_hero_ai_pause', 'upkeep_hero_ai']})
        self.up: Any = up_cls(NS(parent=self.bot, _config=self.config, Events=NS()))
        self.bot.helpers = NS(Upkeepers=self.up)

    def restore_modules(self) -> None:
        for name in list(sys.modules):
            if name not in self.modules:
                del sys.modules[name]
        sys.modules.update(self.modules)

    def get_options(self, email: str) -> Options | None:
        self.read_count += 1
        if self.read_count in self.fail_reads:
            raise RuntimeError('native options read failed')
        return None if email in self.absent else self.options.get(email)

    def get_email(self) -> str:
        return self.email

    def get_agent(self) -> int:
        return 1

    def get_xy(self) -> tuple[int, int]:
        return (0, 0)

    def move(self, *args: Any) -> None:
        self.commands.append('move-current')

    def keypress(self, key: int, frame: int) -> None:
        self.commands.extend(['keydown', 'keyup'])

    def get_messages(self) -> list[Any]:
        return []

    def get_widget(self, name: str) -> Any:
        return NS(module=self.owner) if self.owner_available else None

    def get_handler(self) -> Any:
        return self.handler

    def enabled(self, name: str) -> bool:
        return True

    def no_cleanup(self, *args: Any) -> bool:
        return False

    def no_next(self) -> None:
        return None

    def execute_route(self) -> None:
        self.route_ticks += 1

    def wait(self, milliseconds: int) -> Any:
        yield None

    def timer(self, *args: Any) -> Any:
        return NS(Reset=noop, Start=noop, Stop=noop, IsExpired=self.expired)

    def expired(self, *args: Any) -> bool:
        return True

    def assert_disabled(self, email: str = 'account-a') -> None:
        self.assertFalse(any(self.options[email].values()[:5]))

    def test_operator_latch_real_fsm_and_native_safe_stop(self) -> None:
        self.bot.Pause()
        self.bot.Pause()
        self.fsm.pause()
        self.fsm.resume()
        self.fsm.update()
        self.assertEqual(self.route_ticks, 0)
        self.assertEqual(self.commands.count('keydown'), 1)
        self.assertEqual(self.commands.count('keyup'), 1)
        self.assertEqual(len(self.messaging['hero_ai_snapshots']['account-a']), 1)
        self.assert_disabled()
        self.options['account-a'].Skills = [False]*8
        self.bot.Resume()
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])
        self.fsm.update()
        self.assertEqual(self.route_ticks, 1)

    def test_overlap_releases_only_its_own_reason_in_both_orders(self) -> None:
        self.up.apply_hero_ai_pause()
        self.bot.Pause()
        self.assertEqual(self.messaging['_heroai_holds']['account-a'], 2)
        self.up.release_hero_ai_pause()
        self.assert_disabled()
        self.assertTrue(self.fsm.is_operator_paused())
        self.bot.Resume()
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])
        self.bot.Pause()
        self.up.apply_hero_ai_pause()
        self.bot.Resume()
        self.assert_disabled()
        self.up.release_hero_ai_pause('upkeep')
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])

    def test_real_upkeep_handoff_and_stale_healer(self) -> None:
        upkeep = self.up.upkeep_hero_ai()
        self.config.upkeep.hero_ai_paused.active = True
        next(upkeep)
        self.bot.Pause()
        self.config.upkeep.hero_ai_paused.active = False
        next(upkeep)
        self.owner.HealStaleHeroAISnapshot('account-a')
        self.assert_disabled()
        self.assertEqual(self.messaging['_heroai_holds']['account-a'], 1)
        self.bot.Resume()
        next(upkeep)
        upkeep.close()
        self.assertFalse(self.messaging['hero_ai_snapshots'])
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])

    def test_real_dialog_and_interaction_callers(self) -> None:
        for filename, symbol, extra in [('DIALOGS.py', '_DIALOGS', ['_restore_hero_ai_now']),
                                        ('INTERACT.py', '_INTERACT', [])]:
            with self.subTest(caller=filename):
                scope: dict[str, Any] = {'__package__': 'py4gw.engine.bot_building.botting.actions',
                                         'ActionQueueManager': self.queue_manager}
                cls: Any = type('Interaction', (), {name: load(
                    'apps/py4gw/engine/bot_building/botting/actions/'+filename, symbol+'.'+name, scope)
                    for name in ['_coro_pause_hero_ai', '_coro_restore_hero_ai', *extra]})
                caller: Any = cls()
                caller._config = self.config
                upkeep = self.up.upkeep_hero_ai()
                list(caller._coro_pause_hero_ai())
                next(upkeep)
                self.bot.Pause()
                list(caller._coro_restore_hero_ai())
                next(upkeep)
                self.owner.HealStaleHeroAISnapshot('account-a')
                self.assert_disabled()
                self.assertTrue(self.fsm.is_operator_paused())
                self.bot.Resume()
                next(upkeep)
                upkeep.close()
                self.assertEqual(self.options['account-a'].values(), self.original['account-a'])

    def queue_manager(self) -> Any:
        return NS(ResetAllQueues=noop)

    def test_stop_pending_cleanup_and_restart_on_captured_account(self) -> None:
        self.bot.Pause()
        self.email = 'account-b'
        self.absent.add('account-a')
        self.bot.Resume()
        self.assertTrue(self.fsm.is_operator_paused())
        self.bot.Stop()
        self.assertFalse(self.config.fsm_running)
        self.assertTrue(self.up._hero_ai_pause_holds)
        self.bot.Update()
        self.bot.Start()
        self.assertFalse(self.config.fsm_running)
        self.absent.clear()
        self.bot.Update()
        self.assertFalse(self.up._hero_ai_pause_holds)
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])
        self.assertEqual(self.options['account-b'].values(), self.original['account-b'])
        self.bot.Start()
        self.assertTrue(self.config.fsm_running)

    def test_existing_message_and_second_hold_share_the_stack(self) -> None:
        message = NS(ReceiverEmail='account-a', Params=[0])
        next(self.owner.MessageDisableHeroAI(1, message))
        self.bot.Pause()
        self.assertEqual(len(self.messaging['hero_ai_snapshots']['account-a']), 2)
        next(self.owner.MessageEnableHeroAI(1, message))
        self.assert_disabled()
        self.owner.AcquireHeroAIHold('account-a')
        self.bot.Resume()
        self.assert_disabled()
        self.owner.ReleaseHeroAIHold('account-a')
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])
        self.assertFalse(self.messaging['hero_ai_snapshots'])

    def test_release_failure_retains_canonical_hold_for_retry(self) -> None:
        self.bot.Pause()
        self.fail_reads.add(self.read_count + 2)
        with self.assertRaises(RuntimeError):
            self.bot.Resume()
        self.assertTrue(self.fsm.is_operator_paused())
        self.assertEqual(self.messaging['_heroai_holds']['account-a'], 1)
        self.assertTrue(self.up._hero_ai_pause_holds)
        self.bot.Resume()
        self.assertEqual(self.options['account-a'].values(), self.original['account-a'])


    def test_acquire_failure_retained_cleanup_and_no_orphan_reference(self) -> None:
        self.fail_reads.update({3, 4, 5})
        with self.assertRaises(RuntimeError):
            self.bot.Pause()
        self.assertTrue(self.fsm.is_operator_paused())
        self.assertTrue(self.up._hero_ai_pause_cleanup_pending)
        self.fsm.update()
        self.assertIn('keyup', self.commands)
        self.up.apply_hero_ai_pause('operator')
        self.assertEqual(self.messaging['_heroai_holds']['account-a'], 1)
        self.bot.Resume()
        self.assertFalse(self.messaging['_heroai_holds'])
        self.assertFalse(self.messaging['hero_ai_snapshots'])
        self.assertFalse(self.up._hero_ai_pause_holds)

    def test_stop_failure_still_stops_route_and_reset_releases_before_override(self) -> None:
        self.bot.Pause()
        self.fail_reads.add(self.read_count + 2)
        with self.assertRaises(RuntimeError):
            self.bot.Stop()
        self.assertFalse(self.config.fsm_running)
        self.assertTrue(self.fsm.finished)
        self.bot.ResetHeroAICombatState(active=False, combat=False)
        self.assertFalse(self.up._hero_ai_pause_holds)
        self.assertFalse(self.messaging['hero_ai_snapshots'])
        self.assertFalse(self.options['account-a'].Combat)
        self.assertEqual(self.options['account-a'].Skills, [False]*8)

    def test_missing_widget_fails_visibly_but_movement_stop_still_runs(self) -> None:
        self.owner_available = False
        with self.assertRaisesRegex(RuntimeError, 'Messaging'):
            self.bot.Pause()
        self.fsm.update()
        self.assertIn('keyup', self.commands)
        self.assertEqual(self.route_ticks, 0)
        self.assertFalse(self.up._hero_ai_pause_holds)



if __name__ == '__main__':
    unittest.main(verbosity=2)
