"""Both vanquish bots read baked Norn records into the library Norn blessing."""
from __future__ import annotations

import ast
import builtins
import types
import unittest
from collections.abc import Mapping
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
BOTS = ROOT / "apps/py4gw/widgets/endgame/vanquishing"
EFFECT_IDS = (2469, 2470, 2471, 2472, 2551, 2591, 2592, 2593, 2594, 2595)
RECORD: dict[str, Any] = {
    "name": "Drakkar Lake - Durdan Cliffjumper",
    "interaction_mode": "norn_challenge",
    "route_standoff_xy": (7416.57, 23696.12),
    "player_approach_xy": (7416.57, 23696.12),
    "target_xy": (7367.00, 23752.00),
    "encoded_name": "\\x8102\\x24DD\\xAE9D\\xFC30\\x120C",
    "model_id": 6425,
    "target_name": "Durdan Cliffjumper",
    "effect_ids": EFFECT_IDS,
}
EXPECTED: dict[str, Any] = {
    "pos": (7416.57, 23696.12),
    "norn_challenge": True,
    "target_xy": (7367.0, 23752.0),
    "encoded_name": "\\x8102\\x24DD\\xAE9D\\xFC30\\x120C",
    "model_id": 6425,
    "effect_ids": EFFECT_IDS,
    "log": True,
}


def _functions(path: Path, names: set[str], namespace: dict[str, Any]) -> dict[str, Any]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    body: list[ast.stmt] = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    exec(compile(ast.Module(body=body, type_ignores=[]), str(path), "exec", dont_inherit=True), namespace)
    return namespace


def _fake_wrappers(calls: list[dict[str, Any]]) -> types.SimpleNamespace:
    return types.SimpleNamespace(
        NORN_HUNTING_PARTY_EFFECT_IDS=EFFECT_IDS,
        TakeBlessing=lambda **kwargs: calls.append(kwargs) or ("tree", kwargs),
    )


class PyQuishAIBTReaderTests(unittest.TestCase):
    def _reader(self, calls: list[dict[str, Any]]) -> Any:
        namespace: dict[str, Any] = {
            "BT": _fake_wrappers(calls), "Mapping": Mapping, "Sequence": Sequence, "cast": cast,
            "BehaviorTree": object, "Coordinate": tuple,
        }
        _functions(ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/route_session.py", {"coordinate"}, namespace)
        return _functions(BOTS / "any_area/pyquishai_bt/widget.py", {"_norn_blessing"}, namespace)["_norn_blessing"]

    def test_norn_record_becomes_library_norn_blessing(self) -> None:
        calls: list[dict[str, Any]] = []
        self._reader(calls)(RECORD, "bless")
        self.assertEqual(calls, [EXPECTED])

    def test_unknown_interaction_mode_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported interaction_mode"):
            self._reader([])({**RECORD, "interaction_mode": "refresh"}, "bless")

    def test_dispatcher_routes_mapping_bless_and_norn_blessing_keys(self) -> None:
        source = (BOTS / "any_area/pyquishai_bt/widget.py").read_text(encoding="utf-8-sig")
        self.assertIn("elif key in ('bless', 'norn_blessing') and isinstance(value, Mapping):", source)


class SimpleVanquishReaderTests(unittest.TestCase):
    def _namespace(self, calls: list[dict[str, Any]], tree_succeeds: bool, events: list[Any]) -> dict[str, Any]:
        def _run_behavior_tree(tree: Any):
            events.append(("RunBehaviorTree", tree))
            yield
            return tree_succeeds

        wrappers = _fake_wrappers(calls)
        original_import = builtins.__import__

        def _importer(name: str, *args: Any, **kwargs: Any) -> Any:
            if name == "py4gw.engine.bot_building.botting_tree.steps":
                return types.SimpleNamespace(wrappers=wrappers)
            return original_import(name, *args, **kwargs)

        namespace: dict[str, Any] = {
            "Mapping": Mapping, "Any": Any, "cast": cast, "Botting": object,
            "Routines": types.SimpleNamespace(Yield=types.SimpleNamespace(RunBehaviorTree=_run_behavior_tree)),
            "ConsoleLog": lambda *args: events.append(("log", args[1])),
            "BotSettings": types.SimpleNamespace(BOT_NAME="Simple Vanquish"),
            "PySystem": types.SimpleNamespace(Console=types.SimpleNamespace(MessageType=types.SimpleNamespace(Error="Error"))),
            "__builtins__": dict(vars(builtins), __import__=_importer),
        }
        return _functions(
            BOTS / "any_area/simple_vanquish/widget.py",
            {"_is_norn_blessing", "_take_norn_blessing", "_build_reversed_path"},
            namespace,
        )

    @staticmethod
    def _finish(generator: Any) -> None:
        for _ in generator:
            pass

    def _bot(self, events: list[Any]) -> Any:
        return types.SimpleNamespace(helpers=types.SimpleNamespace(Events=types.SimpleNamespace(
            on_unmanaged_fail=lambda: events.append("stop"),
        )))

    def test_norn_record_runs_library_norn_blessing(self) -> None:
        calls: list[dict[str, Any]] = []
        events: list[Any] = []
        ns = self._namespace(calls, True, events)
        self._finish(ns["_take_norn_blessing"](self._bot(events), RECORD))
        self.assertEqual(calls, [EXPECTED])
        self.assertNotIn("stop", events)

    def test_failed_norn_blessing_stops_the_bot(self) -> None:
        events: list[Any] = []
        ns = self._namespace([], False, events)
        self._finish(ns["_take_norn_blessing"](self._bot(events), RECORD))
        self.assertIn(("log", "Norn blessing failed: Drakkar Lake - Durdan Cliffjumper."), events)
        self.assertEqual(events[-1], "stop")

    def test_reversed_route_skips_norn_records(self) -> None:
        ns = self._namespace([], True, [])
        route = [{"bless": RECORD, "path": [(1.0, 2.0), (3.0, 4.0)]}, {"norn_blessing": RECORD}, {"bless": (5.0, 6.0)}]
        self.assertEqual(
            ns["_build_reversed_path"](route),
            [{"bless": (5.0, 6.0)}, {}, {"path": [(3.0, 4.0), (1.0, 2.0)]}],
        )
        self.assertTrue(ns["_is_norn_blessing"]("norn_blessing", RECORD))
        self.assertFalse(ns["_is_norn_blessing"]("bless", (5.0, 6.0)))


if __name__ == "__main__":
    unittest.main()
