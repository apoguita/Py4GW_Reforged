"""Offline tests for CombatEvents on the native agent_events buffer.

The real py4gw.engine.game.combat_events.combat_events and combat_event_queue.helpers modules
are imported with fake native modules (PyAgentEvents, PySystem, PyCallback)
and fake Map/Skill owners, so the per-frame drain, the per-agent state and
the triggers run exactly as they do in the client.
"""

from __future__ import annotations

import ast
import importlib
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "apps" / "py4gw"

_FAKED = (
    "PySystem",
    "PyAgentEvents",
    "PyCallback",
    "py4gw",
    "py4gw.engine.game_data.all_enums",
    "py4gw.engine.game_data",
    "py4gw.engine.game_data.event_enums",
    "py4gw.engine.game.Map",
    "py4gw.engine.game.Skill",
    "py4gw.engine.game.combat_events.combat_events",
    "py4gw.engine.game.combat_events",
    "py4gw.engine.game.combat_events.helpers",
)
_saved: Dict[str, Optional[types.ModuleType]] = {}


class Clock:
    now = 100_000


class FakeConsole:
    class MessageType:
        Info = 0
        Warning = 1
        Error = 2

    logs: List[str] = []

    @staticmethod
    def Log(source: str, message: str, level: int = 0) -> None:
        FakeConsole.logs.append(message)


class FakeEvent:
    def __init__(self, ts: int, etype: int, agent: int, value: int = 0, target: int = 0, fval: float = 0.0):
        self.timestamp = ts
        self.event_type = etype
        self.agent_id = agent
        self.value = value
        self.target_id = target
        self.float_value = fval

    def as_tuple(self):
        return (self.timestamp, self.event_type, self.agent_id, self.value, self.target_id, self.float_value)


class FakeBuffer:
    events: List[FakeEvent] = []
    enabled = True
    broken = False

    @staticmethod
    def get_and_clear_events() -> List[FakeEvent]:
        if FakeBuffer.broken:
            raise RuntimeError("buffer gone")
        drained = list(FakeBuffer.events)
        FakeBuffer.events.clear()
        return drained

    @staticmethod
    def peek_events() -> List[FakeEvent]:
        return list(FakeBuffer.events)


class FakeCallbackRegistry:
    registered: Dict[int, str] = {}
    next_id = 1

    @staticmethod
    def Register(name, phase, fn, priority=99, context=1) -> int:
        cid = FakeCallbackRegistry.next_id
        FakeCallbackRegistry.next_id += 1
        FakeCallbackRegistry.registered[cid] = name
        return cid

    @staticmethod
    def IsRegistered(cid: int) -> bool:
        return cid in FakeCallbackRegistry.registered

    @staticmethod
    def RemoveById(cid: int) -> bool:
        return FakeCallbackRegistry.registered.pop(cid, None) is not None

    @staticmethod
    def RemoveByName(name: str) -> bool:
        ids = [cid for cid, n in FakeCallbackRegistry.registered.items() if n == name]
        for cid in ids:
            del FakeCallbackRegistry.registered[cid]
        return bool(ids)


class FakeMap:
    ready = True

    @staticmethod
    def IsMapReady() -> bool:
        return FakeMap.ready


STANCE_SKILL = 900


class FakeSkill:
    @staticmethod
    def GetType(skill_id: int):
        return (3, "Stance") if skill_id == STANCE_SKILL else (0, "Spell")

    class Attribute:
        @staticmethod
        def GetDuration(skill_id: int):
            return (5, 5)

    class Data:
        @staticmethod
        def GetRecharge(skill_id: int) -> float:
            return 10.0


def _module(name: str, **attrs: Any) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def setUpModule() -> None:
    for name in _FAKED:
        _saved[name] = sys.modules.get(name)

    sys.modules["PySystem"] = _module(
        "PySystem", get_tick_count64=lambda: Clock.now, Console=FakeConsole
    )
    sys.modules["PyAgentEvents"] = _module(
        "PyAgentEvents",
        get_and_clear_events=FakeBuffer.get_and_clear_events,
        peek_events=FakeBuffer.peek_events,
        is_enabled=lambda: FakeBuffer.enabled,
        get_event_count=lambda: len(FakeBuffer.events),
        get_capacity=lambda: 1000,
    )
    sys.modules["PyCallback"] = _module(
        "PyCallback",
        PyCallback=FakeCallbackRegistry,
        Phase=types.SimpleNamespace(Data=1),
        Context=types.SimpleNamespace(Draw=1),
    )

    package = _module("py4gw")
    package.__path__ = [str(CORE)]  # submodules load from disk; __init__ does not run
    sys.modules["py4gw"] = package
    enums = _module("py4gw.engine.game_data")
    enums.__path__ = [str(CORE / "engine" / "game_data")]
    sys.modules["py4gw.engine.game_data"] = enums
    event_enums = importlib.import_module("py4gw.engine.game_data.event_enums")
    sys.modules["py4gw.engine.game_data.all_enums"] = _module("py4gw.engine.game_data.all_enums", EventType=event_enums.EventType)
    sys.modules["py4gw.engine.game.Map"] = _module("py4gw.engine.game.Map", Map=FakeMap)
    sys.modules["py4gw.engine.game.Skill"] = _module("py4gw.engine.game.Skill", Skill=FakeSkill)


def tearDownModule() -> None:
    for name, mod in _saved.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod


class CombatEventsStateTests(unittest.TestCase):
    def setUp(self) -> None:
        for name in ("py4gw.engine.game.combat_events.combat_events", "py4gw.engine.game.combat_events.helpers",
                     "py4gw.engine.game.combat_events"):
            sys.modules.pop(name, None)
        Clock.now = 100_000
        FakeBuffer.events = []
        FakeBuffer.enabled = True
        FakeBuffer.broken = False
        FakeMap.ready = True
        FakeConsole.logs = []
        FakeCallbackRegistry.registered = {}
        self.ce = importlib.import_module("py4gw.engine.game.combat_events.combat_events")
        self.h = importlib.import_module("py4gw.engine.game.combat_events.helpers")
        self.E = self.ce.EventType
        self.CE = self.ce.CombatEvents

    def push(self, etype, agent, value=0, target=0, fval=0.0, ts=None) -> None:
        FakeBuffer.events.append(FakeEvent(Clock.now if ts is None else ts, int(etype), agent, value, target, fval))

    def frame(self, advance_ms: int = 0) -> None:
        Clock.now += advance_ms
        self.CE.Update()

    # --- lifecycle ---

    def test_import_registers_one_frame_callback_and_enable_is_idempotent(self) -> None:
        self.assertEqual(list(FakeCallbackRegistry.registered.values()), ["CombatEvents.Update"])
        self.CE.Enable()
        self.assertEqual(len(FakeCallbackRegistry.registered), 1)
        self.assertTrue(self.CE.IsEnabled())
        self.CE.Disable()
        self.assertEqual(FakeCallbackRegistry.registered, {})
        self.assertFalse(self.CE.IsEnabled())

    def test_fresh_import_replaces_the_old_frame_callback(self) -> None:
        sys.modules.pop("py4gw.engine.game.combat_events.combat_events", None)
        importlib.import_module("py4gw.engine.game.combat_events.combat_events")
        self.assertEqual(list(FakeCallbackRegistry.registered.values()), ["CombatEvents.Update"])

    # --- casts ---

    def test_cast_time_packet_before_activation_gives_real_duration(self) -> None:
        enemy = 50
        self.push(self.E.CASTTIME, enemy, fval=1.5)
        self.push(self.E.SKILL_ACTIVATED, enemy, value=123, target=7)
        self.frame()

        cast = self.CE.GetCast(enemy)
        self.assertIsNotNone(cast)
        assert cast is not None
        self.assertEqual((cast.skill_id, cast.target_id, cast.start_ms, cast.duration_ms), (123, 7, 100_000, 1500))
        self.frame(advance_ms=600)
        self.assertEqual(self.h._get_remaining_cast_time(enemy), 900)
        self.assertAlmostEqual(self.CE.GetCastProgress(enemy), 0.4)
        self.assertEqual(self.h._casting_target_id(enemy), 7)

        self.push(self.E.SKILL_FINISHED, enemy, value=123)
        self.frame()
        self.assertIsNone(self.CE.GetCast(enemy))

    def test_cast_without_cast_time_packet_has_unknown_duration_and_ages_out(self) -> None:
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        cast = self.CE.GetCast(50)
        assert cast is not None
        self.assertEqual(cast.duration_ms, 0)
        self.assertEqual(self.h._get_remaining_cast_time(50), 0)
        self.frame(advance_ms=30_001)
        self.assertIsNone(self.CE.GetCast(50))

    def test_cast_ends_by_itself_once_its_duration_has_passed(self) -> None:
        self.push(self.E.CASTTIME, 50, fval=1.0)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.frame(advance_ms=1001)
        self.assertIsNone(self.CE.GetCast(50))

    def test_instant_skill_consumes_its_cast_time_so_it_does_not_leak(self) -> None:
        self.push(self.E.CASTTIME, 50, fval=2.0)
        self.push(self.E.INSTANT_SKILL_ACTIVATED, 50, value=5)
        self.push(self.E.SKILL_ACTIVATED, 50, value=6)
        self.frame()
        cast = self.CE.GetCast(50)
        assert cast is not None
        self.assertEqual((cast.skill_id, cast.duration_ms), (6, 0))

    def test_stopped_and_interrupted_end_the_cast(self) -> None:
        for end_type in (self.E.SKILL_STOPPED, self.E.INTERRUPTED):
            self.push(self.E.SKILL_ACTIVATED, 50, value=123)
            self.frame()
            self.assertTrue(self.h._is_casting(50))
            self.push(end_type, 50, value=123)
            self.frame()
            self.assertFalse(self.h._is_casting(50), end_type)

    # --- triggers ---

    def test_triggers_get_native_timestamp_and_can_be_removed(self) -> None:
        seen: List[tuple] = []
        handle = self.CE.OnSkillInterrupted(lambda agent, skill, ts: seen.append((agent, skill, ts)))
        self.push(self.E.SKILL_ACTIVATED, 50, value=123, ts=99_950)
        self.push(self.E.INTERRUPTED, 50, value=0, ts=99_980)
        self.frame()
        # skill id falls back to the agent's last activation when the packet has none
        self.assertEqual(seen, [(50, 123, 99_980)])

        self.assertTrue(self.CE.RemoveCallback(handle))
        self.assertFalse(self.CE.RemoveCallback(handle))
        self.push(self.E.SKILL_ACTIVATED, 50, value=124)
        self.push(self.E.INTERRUPTED, 50, value=124)
        self.frame()
        self.assertEqual(len(seen), 1)

    def test_a_failing_trigger_is_logged_and_others_still_run(self) -> None:
        seen: List[int] = []

        def broken(agent: int, skill: int, target: int, ts: int) -> None:
            raise RuntimeError("boom")

        self.CE.OnSkillActivated(broken)
        self.CE.OnSkillActivated(lambda agent, skill, target, ts: seen.append(skill))
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.assertEqual(seen, [123])
        self.assertTrue(any("boom" in line for line in FakeConsole.logs))

    def test_damage_trigger_reports_receiver_dealer_and_dealers_skill(self) -> None:
        seen: List[tuple] = []
        self.CE.OnDamage(lambda target, source, frac, skill, ts: seen.append((target, source, frac, skill)))
        self.push(self.E.SKILL_ACTIVATED, 60, value=321, target=70)
        self.push(self.E.DAMAGE, 70, target=60, fval=-0.1)
        self.frame()
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][:2], (70, 60))
        self.assertAlmostEqual(seen[0][2], -0.1)
        self.assertEqual(seen[0][3], 321)
        recent = self.CE.GetRecentDamage(5)
        self.assertEqual([(r[1], r[2]) for r in recent], [(70, 60)])

    # --- other state ---

    def test_knockdown_disabled_attack_and_targeting(self) -> None:
        aftercast: List[int] = []
        self.CE.OnAftercastEnded(lambda agent, ts: aftercast.append(agent))
        self.push(self.E.KNOCKED_DOWN, 50, fval=2.0)
        self.push(self.E.ATTACK_STARTED, 60, target=1)
        self.push(self.E.SKILL_ACTIVATED, 61, value=9, target=1)
        self.push(self.E.DISABLED, 62, value=1)
        self.frame()
        self.assertTrue(self.h._is_knocked_down(50))
        self.assertFalse(self.h._can_act(50))
        self.assertEqual(self.h._attack_target(60), 1)
        self.assertEqual(sorted(self.h._agents_targeting(1)), [60, 61])
        self.assertFalse(self.h._can_act(62))

        self.push(self.E.DISABLED, 62, value=0)
        self.push(self.E.ATTACK_STOPPED, 60)
        self.frame(advance_ms=500)
        self.assertEqual(self.h._get_knockdown_time_remaining(50), 1500)
        self.assertEqual(aftercast, [62])
        self.assertTrue(self.h._can_act(62))
        self.assertEqual(self.h._attack_target(60), 0)

    def test_recharges_server_data_wins_over_estimates(self) -> None:
        # Enemy: no recharge packets, so the activation creates an estimate.
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        # Player: server sends the real recharge, so later activations are not estimated.
        self.push(self.E.SKILL_RECHARGE, 1, value=200, fval=4.0)
        self.push(self.E.SKILL_ACTIVATED, 1, value=201)
        self.frame()
        self.assertTrue(self.h._is_cooldown_estimated(50, 123))
        self.assertEqual(self.h._get_remaining_recharge_time(50, 123), 10_000)
        self.assertFalse(self.h._is_cooldown_estimated(1, 200))
        self.assertEqual(self.h._get_remaining_recharge_time(1, 200), 4_000)
        self.assertEqual(self.h._get_remaining_recharge_time(1, 201), 0)
        self.push(self.E.SKILL_RECHARGED, 1, value=200)
        self.frame()
        self.assertFalse(self.h._is_skill_on_cooldown(1, 200))

    def test_stance_is_tracked_and_expires(self) -> None:
        self.push(self.E.SKILL_ACTIVATED, 50, value=STANCE_SKILL)
        self.frame()
        self.assertEqual(self.h._get_stance(50), STANCE_SKILL)
        self.frame(advance_ms=5_000)
        self.assertFalse(self.h._has_stance(50))

    # --- map change ---

    def test_map_change_clears_state_and_discards_loading_events(self) -> None:
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.assertTrue(self.h._is_casting(50))

        FakeMap.ready = False
        self.push(self.E.SKILL_ACTIVATED, 51, value=124)
        self.frame()
        self.assertFalse(self.h._is_casting(50))
        self.assertEqual(FakeBuffer.events, [])

        FakeMap.ready = True
        self.frame()
        self.assertFalse(self.h._is_casting(51))
        self.assertEqual(self.CE.GetEvents(), [])

    def test_buffer_failure_clears_state_and_logs_once(self) -> None:
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.assertTrue(self.h._is_casting(50))
        FakeBuffer.broken = True
        self.frame()
        self.frame()
        self.assertFalse(self.h._is_casting(50))
        self.assertTrue(self.h._can_act(50))
        self.assertEqual(sum("buffer failed" in line for line in FakeConsole.logs), 1)
        FakeBuffer.broken = False
        self.push(self.E.SKILL_ACTIVATED, 50, value=124)
        self.frame()
        self.assertEqual(self.h._casting_skill_id(50), 124)

    # --- HeroAI interrupt timing ---

    def _enemy_cast_timing(self, sampler_elapsed: Optional[int]):
        source = (CORE / "engine" / "systems" / "hero_ai" / "interrupt.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_enemy_cast_timing")
        namespace: Dict[str, Any] = {
            "CombatEvents": self.CE,
            "_now_ms": lambda: Clock.now,
            "cast_observer": types.SimpleNamespace(elapsed_ms=lambda agent, skill: sampler_elapsed),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "interrupt.py", "exec"), namespace)
        return namespace["_enemy_cast_timing"]

    def test_interrupt_timing_prefers_packets(self) -> None:
        timing = self._enemy_cast_timing(sampler_elapsed=50)
        self.push(self.E.CASTTIME, 50, fval=0.75)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.frame(advance_ms=200)
        self.assertEqual(timing(50, 123, 2000), (200, 750, "packets"))

    def test_interrupt_timing_uses_skill_table_when_no_cast_time_packet(self) -> None:
        timing = self._enemy_cast_timing(sampler_elapsed=50)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.frame(advance_ms=200)
        self.assertEqual(timing(50, 123, 2000), (200, 2000, "packet start + skill table"))

    def test_interrupt_timing_ignores_stale_event_cast(self) -> None:
        # Library still holds a cast whose start is older than the whole cast
        # (a missed end/activation packet): the sampler wins.
        timing = self._enemy_cast_timing(sampler_elapsed=100)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.frame(advance_ms=2500)
        self.assertEqual(timing(50, 123, 2000), (100, 2000, "sampler + skill table"))

    def test_interrupt_timing_never_younger_than_sampler(self) -> None:
        timing = self._enemy_cast_timing(sampler_elapsed=400)
        self.push(self.E.CASTTIME, 50, fval=1.0)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.frame(advance_ms=200)
        self.assertEqual(timing(50, 123, 2000), (400, 1000, "packets"))

    def test_interrupt_timing_with_events_off_is_the_current_behavior(self) -> None:
        timing = self._enemy_cast_timing(sampler_elapsed=300)
        self.CE.Disable()
        self.push(self.E.CASTTIME, 50, fval=1.0)
        self.push(self.E.SKILL_ACTIVATED, 50, value=123)
        self.frame()
        self.assertEqual(timing(50, 123, 2000), (300, 2000, "sampler + skill table"))
        self.assertEqual(timing(50, 123, 2000)[0], 300)

    def test_interrupt_timing_falls_back_to_sampler_for_unseen_or_other_cast(self) -> None:
        timing = self._enemy_cast_timing(sampler_elapsed=50)
        self.assertEqual(timing(50, 123, 2000), (50, 2000, "sampler + skill table"))
        self.push(self.E.SKILL_ACTIVATED, 50, value=999)
        self.frame()
        self.assertEqual(timing(50, 123, 2000), (50, 2000, "sampler + skill table"))


if __name__ == "__main__":
    unittest.main()
