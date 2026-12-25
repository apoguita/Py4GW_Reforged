from __future__ import annotations
import __future__ as future_flags

import ast
import importlib.util
import math
import sys
import types
import unittest
from enum import Enum
from enum import auto
from pathlib import Path
from typing import Any

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
class NodeState(Enum):
    RUNNING = auto()
    SUCCESS = auto()
    FAILURE = auto()

class Node:

    def __init__(self, name='', node_type='', node_category='', **_kwargs):
        self.name = name
        self.node_type = node_type
        self.node_category = node_category
        self.blackboard = {}
        self.last_state = None

    @staticmethod
    def _normalize_state(value):
        return value if isinstance(value, NodeState) else None

    def _tick_impl(self):
        raise NotImplementedError

    def tick(self):
        self.last_state = self._tick_impl()
        return self.last_state

    def reset(self):
        self.last_state = None

class ActionNode(Node):

    def __init__(self, action_fn, aftercast_ms=0, name='ActionNode'):
        super().__init__(name=name, node_type='ActionNode', node_category='action')
        self.action_fn = action_fn
        self.aftercast_ms = aftercast_ms

    def _tick_impl(self):
        try:
            return self.action_fn(self)
        except TypeError:
            return self.action_fn()

class BehaviorTree:
    NodeState = NodeState
    Node = Node
    ActionNode = ActionNode

    def __init__(self, root):
        self.root = root
        self.blackboard = root.blackboard

    def tick(self):
        return self.root.tick()

    def reset(self):
        self.root.reset()

class Runtime:

    def __init__(self):
        self.player_xy = (15000.0, 15000.0)
        self.agent_xy = {10: (16051.0, 15183.0), 20: (16051.0, 15183.0)}
        self.valid = {10, 20}
        self.move_calls = []
        self.move_option_snapshots = []
        self.interactions = []
        self.resolutions = [10]
        self.completed = False
        self.hero_options = types.SimpleNamespace(Following=True, Avoidance=True, Looting=True, Targeting=True, Combat=True, Skills=[True, False, True])
        self.hero_writes = 0
        self.hero_options_available = True
        self.hero_set_raises = False
        self.remote_message = types.SimpleNamespace(Active=True, SenderEmail='test@example.invalid', ReceiverEmail='remote@example.invalid', Command=1)
        self.inbox_mode = 'message'
        self.now_ms = 1_000

    def resolve(self):
        if len(self.resolutions) > 1:
            return self.resolutions.pop(0)
        return self.resolutions[0]

class FakeAgent:

    @staticmethod
    def GetXY(agent_id):
        return runtime.agent_xy[agent_id]

    @staticmethod
    def IsValid(agent_id):
        return agent_id in runtime.valid

    @staticmethod
    def GetGadgetID(agent_id):
        return 123 if agent_id in runtime.valid else 0

class FakePlayer:

    @staticmethod
    def GetXY():
        return runtime.player_xy

    @staticmethod
    def Move(x, y):
        runtime.move_option_snapshots.append({'Following': runtime.hero_options.Following, 'Avoidance': runtime.hero_options.Avoidance, 'Looting': runtime.hero_options.Looting, 'Targeting': runtime.hero_options.Targeting, 'Combat': runtime.hero_options.Combat, 'Skills': list(runtime.hero_options.Skills)})
        runtime.move_calls.append((float(x), float(y)))
        runtime.player_xy = (float(x), float(y))

    @staticmethod
    def GetAccountEmail():
        return 'test@example.invalid'

    @staticmethod
    def ChangeTarget(_agent_id):
        return None

    @staticmethod
    def Interact(agent_id, _call_target=False):
        runtime.interactions.append(agent_id)

class FakeSharedMemory:

    def GetHeroAIOptionsFromEmail(self, _email):
        if not runtime.hero_options_available:
            return None
        return runtime.hero_options

    def SetHeroAIOptionsByEmail(self, _email, _options):
        if runtime.hero_set_raises:
            raise RuntimeError('HeroAI options write failed')
        runtime.hero_writes += 1

    def GetInbox(self, _index):
        if runtime.inbox_mode == 'raise':
            raise RuntimeError('inbox unavailable')
        if runtime.inbox_mode == 'none':
            return None
        if runtime.inbox_mode == 'mismatch':
            return types.SimpleNamespace(Active=True, SenderEmail='unexpected@example.invalid', ReceiverEmail='remote@example.invalid', Command=1)
        return runtime.remote_message

    def SendMessage(self, _sender, _receiver, _command, _params):
        runtime.remote_message.Active = True
        return 7

    def GetAccountDataFromEmail(self, email):
        return self._account(email)

    def GetAllAccountData(self):
        return [self._account('test@example.invalid'), self._account('remote@example.invalid')]

    @staticmethod
    def _account(email):
        map_data = types.SimpleNamespace(MapID=1, Region=2, Language=0, District=1)
        return types.SimpleNamespace(AccountEmail=email, IsSlotActive=True, PartyID=5, AgentData=types.SimpleNamespace(Map=map_data))

class FakeUtils:

    @staticmethod
    def Distance(left, right):
        return math.dist(left, right)

def _stub_module(name: str, **attributes: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    return module

def _install_module_stubs():
    package_names = ('py4gw', 'py4gw.engine.bot_building.steps', 'py4gw.engine.bot_building.steps.behaviour_trees', 'py4gw.engine.basics')
    for name in package_names:
        module = types.ModuleType(name)
        module.__path__ = []
        sys.modules[name] = module
    sys.modules['py4gw.engine.game.Agent'] = _stub_module('py4gw.engine.game.Agent', Agent=FakeAgent)
    sys.modules['py4gw.engine.game.Player'] = _stub_module('py4gw.engine.game.Player', Player=FakePlayer)
    sys.modules['py4gw.engine.systems.global_cache'] = _stub_module('py4gw.engine.systems.global_cache', GLOBAL_CACHE=types.SimpleNamespace(ShMem=FakeSharedMemory()))
    sys.modules['py4gw.Py4GWcorelib'] = _stub_module('py4gw.Py4GWcorelib', Console=types.SimpleNamespace(MessageType=types.SimpleNamespace(Warning=1, Info=2, Success=3)), ConsoleLog=lambda *_args, **_kwargs: None, Utils=FakeUtils)
    sys.modules['py4gw.engine.basics.BehaviorTree'] = _stub_module('py4gw.engine.basics.BehaviorTree', BehaviorTree=BehaviorTree)
    sys.modules['py4gw.engine.game_data'] = types.ModuleType('py4gw.engine.game_data')
    sys.modules['py4gw.engine.game_data.game_data_enums'] = _stub_module('py4gw.engine.game_data.game_data_enums', Range=types.SimpleNamespace(Adjacent=types.SimpleNamespace(value=166.0), Nearby=types.SimpleNamespace(value=252.0), Earshot=types.SimpleNamespace(value=1000.0), Area=types.SimpleNamespace(value=322.0), Spirit=types.SimpleNamespace(value=2500.0), Spellcast=types.SimpleNamespace(value=1248.0)), Allegiance=object)
    sys.modules['py4gw.engine.systems.accounts.multiboxing_enums'] = _stub_module('py4gw.engine.systems.accounts.multiboxing_enums', SharedCommandType=types.SimpleNamespace(InteractWithTarget=1))
    sys.modules['py4gw.engine.game.AgentArray'] = _stub_module('py4gw.engine.game.AgentArray', AgentArray=types.SimpleNamespace(GetGadgetArray=lambda: [10]))
    sys.modules['py4gw.engine.systems.game_checks.Agents'] = _stub_module('py4gw.engine.systems.game_checks.Agents', Agents=types.SimpleNamespace(GetNearestGadgetByID=lambda **_kwargs: 10))
    sys.modules['py4gw.engine.systems.game_checks.Checks'] = _stub_module('py4gw.engine.systems.game_checks.Checks', Checks=object)
    sys.modules['py4gw.engine.bot_building.steps.shared_command_coordination'] = _stub_module('py4gw.engine.bot_building.steps.shared_command_coordination', get_local_route_auxiliary_owner=lambda: None)
    sys.modules['py4gw.engine.bot_building.steps.behaviour_trees.composite'] = _stub_module('py4gw.engine.bot_building.steps.behaviour_trees.composite', BTCompositeHelpers=object, BTComposite=object)
    sys.modules['py4gw.engine.bot_building.steps.behaviour_trees.movement'] = _stub_module('py4gw.engine.bot_building.steps.behaviour_trees.movement', BTMovement=object)
    sys.modules['py4gw.engine.bot_building.steps.behaviour_trees.player'] = _stub_module('py4gw.engine.bot_building.steps.behaviour_trees.player', BTPlayer=object)
    sys.modules['py4gw.engine.game.native'] = types.ModuleType('py4gw.engine.game.native')
    sys.modules['py4gw.engine.game.native.internals'] = types.ModuleType('py4gw.engine.game.native.internals')
    sys.modules['py4gw.engine.game.native.internals.types'] = _stub_module('py4gw.engine.game.native.internals.types', Point2D=tuple, PointOrPath=object, PointPath=types.SimpleNamespace(as_path=lambda value: value), Vec2f=object)
    sys.modules['py4gw.engine.game.Map'] = _stub_module('py4gw.engine.game.Map', Map=object)
    sys.modules['py4gw.engine.game_data.all_enums'] = _stub_module('py4gw.engine.game_data.all_enums', SharedCommandType=object)
    sys.modules['py4gw.engine.game.UIManager'] = _stub_module('py4gw.engine.game.UIManager', UIManager=object)
    sys.modules['py4gw.engine.game_data.ui_enums'] = _stub_module('py4gw.engine.game_data.ui_enums', ControlAction=object)
    sys.modules['py4gw.engine.basics.Console'] = _stub_module('py4gw.engine.basics.Console', ConsoleLog=lambda *_args, **_kwargs: None, Console=types.SimpleNamespace(MessageType=types.SimpleNamespace(Info=1, Warning=2)))
    sys.modules['py4gw.engine.bot_building.steps.behaviour_trees.local_avoidance'] = _stub_module('py4gw.engine.bot_building.steps.behaviour_trees.local_avoidance', CircularObstacle=object, choose_avoidance_target=lambda *_args, **_kwargs: None, find_first_blocker=lambda *_args, **_kwargs: None)


class _HeroAIOptions:
    def __init__(self):
        self.Following = self.Avoidance = self.Looting = self.Targeting = self.Combat = False
        self.Skills = [False, False, False]


def _load_messaging_holds() -> dict[str, Any]:
    """Load the real Messaging hold/lease functions against the fake shared memory."""
    scope: dict[str, Any] = {
        'GLOBAL_CACHE': types.SimpleNamespace(ShMem=FakeSharedMemory()),
        'HeroAIoptions': _HeroAIOptions,
        'SHMEM_MAX_NUMBER_OF_SKILLS': 3,
        'hero_ai_snapshots': {},
        '_heroai_holds': {},
        '_heroai_leases': {},
        'ConsoleLog': lambda *_a, **_k: None,
        'Console': types.SimpleNamespace(MessageType=types.SimpleNamespace(Warning=1)),
        'MODULE_NAME': 'Messaging',
        'PySystem': types.SimpleNamespace(get_tick_count64=lambda: runtime.now_ms),
    }
    wanted = {'SnapshotHeroAIOptions', 'RestoreHeroAISnapshot', 'DisableHeroAIOptions',
              'EnableHeroAIOptions', '_heroai_now_ms', '_acquire_heroai_hold',
              '_release_heroai_hold', 'AcquireHeroAIHold', 'ReleaseHeroAIHold', 'ExpireHeroAIHolds'}
    path = ROOT / 'apps/py4gw/widgets/system/messaging/widget.py'
    nodes: list[ast.stmt] = [n for n in ast.parse(path.read_text(encoding='utf-8-sig')).body
             if isinstance(n, ast.FunctionDef) and n.name in wanted]
    assert {getattr(n, 'name', '') for n in nodes} == wanted
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec',
                 flags=future_flags.annotations.compiler_flag), scope)
    return scope


messaging: dict[str, Any] = {}


def _acquire_lease(email, owner, lease_ms):
    messaging['AcquireHeroAIHold'](email, owner, lease_ms)


def _release_lease(email, owner):
    messaging['ReleaseHeroAIHold'](email, owner)


def _message_is_waiting(*args: Any) -> bool:
    """The real function, reading the fake inbox."""
    path = ROOT / 'apps/py4gw/engine/bot_building/steps/behaviour_trees/shared.py'
    nodes: list[ast.stmt] = [n for n in ast.parse(path.read_text(encoding='utf-8-sig')).body
             if isinstance(n, ast.FunctionDef) and n.name == 'message_is_waiting']
    scope: dict[str, Any] = {'GLOBAL_CACHE': types.SimpleNamespace(ShMem=FakeSharedMemory())}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), scope)
    return scope['message_is_waiting'](*args)


def _install_all_stubs() -> None:
    _install_module_stubs()
    sys.modules['py4gw.engine.bot_building.steps.behaviour_trees.shared'] = _stub_module(
        'py4gw.engine.bot_building.steps.behaviour_trees.shared',
        acquire_hero_ai_lease=_acquire_lease, release_hero_ai_lease=_release_lease,
        message_is_waiting=_message_is_waiting)


# The node imports some modules when a tree is built, so the stubs are installed while
# loading it and again for each test, and sys.modules is restored afterwards.
_saved_modules = dict(sys.modules)
_install_all_stubs()
spec = importlib.util.spec_from_file_location("py4gw.engine.bot_building.steps.behaviour_trees.agents", ROOT / "apps/py4gw/engine/bot_building/steps/behaviour_trees/agents.py")
assert spec is not None and spec.loader is not None
agents_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = agents_module
spec.loader.exec_module(agents_module)
sys.modules.clear()
sys.modules.update(_saved_modules)
LEASE_MS = agents_module._GADGET_HERO_AI_LEASE_MS


class GadgetInteractionTests(unittest.TestCase):

    def setUp(self):
        global runtime
        runtime = Runtime()
        messaging.clear()
        messaging.update(_load_messaging_holds())
        saved = dict(sys.modules)
        self.addCleanup(lambda: (sys.modules.clear(), sys.modules.update(saved)))
        _install_all_stubs()
        # One fake clock drives both the node and the Messaging lease.
        real_time = agents_module.time
        setattr(agents_module, 'time', types.SimpleNamespace(monotonic=lambda: runtime.now_ms / 1000.0))
        self.addCleanup(setattr, agents_module, 'time', real_time)

    def assert_hero_ai_on(self):
        o = runtime.hero_options
        self.assertEqual((o.Following, o.Avoidance, o.Looting, o.Targeting, o.Combat), (True,) * 5)
        self.assertEqual(o.Skills, [True, False, True])
        self.assertFalse(messaging['_heroai_holds'])
        self.assertFalse(messaging['_heroai_leases'])

    def assert_hero_ai_off(self):
        o = runtime.hero_options
        self.assertEqual((o.Following, o.Avoidance, o.Looting, o.Targeting, o.Combat), (False,) * 5)

    def arrived_tree(self, **overrides):
        """Build a local-only tree standing at the gadget and tick until HeroAI is suspended."""
        values = dict(gadget_id=123, interaction_distance=100.0, interaction_interval_ms=0, suspend_hero_ai=True)
        values.update(overrides)
        runtime.player_xy = runtime.agent_xy[10]
        tree = agents_module.BTAgents.MoveAndInteractWithGadget(**values)
        self.assertEqual(tree.tick(), NodeState.RUNNING)  # find
        self.assertEqual(tree.tick(), NodeState.RUNNING)  # arrive -> suspend
        self.assert_hero_ai_off()
        return tree

    def test_completed_interaction_restores_hero_ai(self):
        tree = self.arrived_tree()
        runtime.now_ms += 200  # the node settles 100 ms after suspending
        result = NodeState.RUNNING
        for _ in range(10):
            result = tree.tick()
            if result != NodeState.RUNNING:
                break
        self.assertEqual(result, NodeState.SUCCESS)
        self.assertEqual(runtime.interactions, [10])
        self.assert_hero_ai_on()

    def test_reset_restores_hero_ai_and_stops(self):
        tree = self.arrived_tree()
        tree.reset()
        self.assert_hero_ai_on()
        self.assertEqual(runtime.move_calls[-1], runtime.player_xy)

    def test_exception_restores_hero_ai_and_fails(self):
        tree = self.arrived_tree()

        class ExplodingBlackboard(dict):
            def get(self, *_args, **_kwargs):
                raise RuntimeError('blackboard read failed')

        tree.root.blackboard = ExplodingBlackboard()
        self.assertEqual(tree.tick(), NodeState.FAILURE)
        self.assert_hero_ai_on()

    def test_abandoned_node_hero_ai_comes_back_when_lease_expires(self):
        self.arrived_tree()  # the script stops ticking the tree and never resets it
        runtime.now_ms += LEASE_MS - 1
        messaging['ExpireHeroAIHolds']()
        self.assert_hero_ai_off()
        runtime.now_ms += 1
        messaging['ExpireHeroAIHolds']()
        self.assert_hero_ai_on()

    def test_ticking_renews_the_lease(self):
        tree = self.arrived_tree(interaction_count=50, interaction_interval_ms=1)
        for _ in range(5):
            runtime.now_ms += LEASE_MS - 100
            tree.tick()
            messaging['ExpireHeroAIHolds']()
            self.assert_hero_ai_off()
        tree.reset()
        self.assert_hero_ai_on()

    def test_failed_release_is_retried_by_expiry(self):
        tree = self.arrived_tree()
        runtime.hero_options_available = False
        tree.reset()  # restore fails: options unreadable
        self.assertTrue(messaging['_heroai_leases'])
        runtime.hero_options_available = True
        runtime.now_ms += LEASE_MS
        messaging['ExpireHeroAIHolds']()
        self.assert_hero_ai_on()

    def test_lease_shares_messaging_snapshot_with_other_holds(self):
        messaging['AcquireHeroAIHold']('test@example.invalid')  # e.g. operator pause
        tree = self.arrived_tree()
        tree.reset()
        self.assert_hero_ai_off()  # operator pause still holds it
        messaging['ReleaseHeroAIHold']('test@example.invalid')
        self.assert_hero_ai_on()

    def test_suspend_disabled_never_touches_hero_ai(self):
        runtime.player_xy = runtime.agent_xy[10]
        tree = agents_module.BTAgents.MoveAndInteractWithGadget(
            gadget_id=123, interaction_distance=100.0, interaction_interval_ms=0, suspend_hero_ai=False)
        for _ in range(10):
            if tree.tick() != NodeState.RUNNING:
                break
        self.assertTrue(runtime.hero_options.Following)
        self.assertFalse(messaging['_heroai_holds'])


if __name__ == '__main__':
    unittest.main()
