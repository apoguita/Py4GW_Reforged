"""A bot that resigns must not count a wipe, and a repeated last step must not count a second run."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_core

ROOT = fake_core.ROOT


def _load(name: str, file: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _checks(in_area: bool) -> Any:
    checks = types.SimpleNamespace(Map=types.SimpleNamespace(MapValid=lambda: in_area, IsExplorable=lambda: in_area))

    def wait(_ms: int):
        yield

    return types.SimpleNamespace(Checks=checks, Yield=types.SimpleNamespace(wait=wait))


class RunsAreCountedOnce(unittest.TestCase):
    def _wipe(self, resigning: bool) -> tuple[list[str], MagicMock]:
        events = _load("events_under_test", "apps/py4gw/engine/bot_building/botting/actions/EVENTS.py")
        fsm = MagicMock()
        callbacks: list[Any] = []
        config = types.SimpleNamespace(
            FSM=fsm,
            events=types.SimpleNamespace(on_party_wipe=types.SimpleNamespace(set_callback=callbacks.append)),
        )
        bot = types.SimpleNamespace(config=config, helpers=None, bot_name="test")
        counted: list[str] = []
        events._EVENTS(bot).OnPartyWipeRestartAt(
            "[H]Start_1", also_from_town=True, on_wipe=lambda: counted.append("fail"), unless=lambda: resigning
        )
        alive = types.SimpleNamespace(IsDead=lambda _agent_id: False)
        fakes = {
            "py4gw.engine.bot_building.Routines": types.SimpleNamespace(Routines=_checks(True)),
            "py4gw.engine.game.Agent": types.SimpleNamespace(Agent=alive),
        }
        with patch.dict(sys.modules, fakes):  # type: ignore[arg-type]
            callbacks[0]()
            for _ in fsm.AddManagedCoroutine.call_args.args[1]():
                pass
        fsm.resume.assert_called_once()
        return counted, fsm

    def test_a_wipe_counts_and_restarts(self) -> None:
        counted, fsm = self._wipe(resigning=False)
        self.assertEqual(counted, ["fail"])
        fsm.jump_to_state_by_name.assert_called_once_with("[H]Start_1")

    def test_a_resign_is_no_wipe(self) -> None:
        counted, fsm = self._wipe(resigning=True)
        self.assertEqual(counted, [])
        fsm.jump_to_state_by_name.assert_not_called()

    def test_a_repeated_last_step_counts_one_run(self) -> None:
        statistics = _load("statistics_under_test", "apps/py4gw/widgets/endgame/dungeons/_shared/run_statistics.py")
        stats = statistics.RunStatistics("test", "Test", MagicMock(), floors=(), drops=())
        stats._step = lambda _name, action: action
        stats.save = stats.load_once = lambda: None
        for _ in range(2):
            stats.start_run()()
            stats.finish_run()()
            stats.finish_run()()
        self.assertEqual(stats._runs, 2)


if __name__ == "__main__":
    unittest.main()
