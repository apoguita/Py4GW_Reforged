from __future__ import annotations

import ast
import builtins
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOTS = ("Drazach Thicket.py", "Ferndale.py")
FOLDER = ROOT / "Widgets/Automation/Bots/Vanquish/Factions/Echovald Forest"
TEMPLATES = ROOT / "Py4GWCoreLib/botting_src/subclases_src/TEMPLATES_src.py"


class Recorder:
    """Record every attribute call made through a fake bot."""

    def __init__(self, events: list[tuple[str, tuple[Any, ...], dict[str, Any]]], name: str = "bot") -> None:
        self.events = events
        self.name = name

    def __getattr__(self, name: str) -> "Recorder":
        return Recorder(self.events, self.name + "." + name)

    def __call__(self, *args: Any, **kwargs: Any) -> None:
        self.events.append((self.name, args, kwargs))


def _finish(generator: Any) -> Any:
    while True:
        try:
            next(generator)
        except StopIteration as result:
            return result.value


def _widget(filename: str, tree_succeeds: bool = True) -> tuple[dict[str, Any], list[Any]]:
    """Load the widget's route functions with the library owners replaced by recorders."""
    path = FOLDER / filename
    module = ast.parse(path.read_text(encoding="utf-8-sig"))
    calls: list[Any] = []

    def _run_behavior_tree(tree: Any):
        calls.append(("RunBehaviorTree", tree))
        yield
        return tree_succeeds

    wrappers = NS(TakeBlessing=lambda **kwargs: ("TakeBlessing", kwargs))
    original_import = builtins.__import__

    def _importer(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "Sources.ApoSource.ApoBottingLib":
            return NS(wrappers=wrappers)
        return original_import(name, *args, **kwargs)

    ns: dict[str, Any] = {
        "Botting": object,
        "Routines": NS(Yield=NS(RunBehaviorTree=_run_behavior_tree)),
        "ConsoleLog": lambda _name, message, _kind=None: calls.append(("log", message)),
        "PySystem": NS(Console=NS(MessageType=NS(Error="Error"))),
        "__builtins__": dict(vars(builtins), __import__=_importer),
    }
    for node in module.body:
        target = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            target = node.target.id
        if target is None:
            continue
        try:
            ns[target] = ast.literal_eval(node.value)  # type: ignore[arg-type]
        except (ValueError, TypeError):
            pass
    functions: list[ast.stmt] = [
        node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in {"_take_kurzick_blessing", "bot_routine"}
    ]
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), ns)
    return ns, calls


def _templates_module() -> Any:
    spec = importlib.util.spec_from_file_location("templates_src_under_test", TEMPLATES)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PrepareForFarmModeTests(unittest.TestCase):
    def test_keep_mode_wires_callbacks_and_travels_without_reforming_the_party(self) -> None:
        events: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        routines = _templates_module()._TEMPLATES._Routines(Recorder(events))
        routines.PrepareForFarm(map_id_to_travel=77, party_reset_mode="keep")
        self.assertEqual(
            [event[0] for event in events],
            [
                "bot.States.AddHeader",
                "bot.Events.OnPartyMemberBehindCallback",
                "bot.Events.OnPartyMemberInDangerCallback",
                "bot.Events.OnPartyMemberDeadBehindCallback",
                "bot.Travel_To_Random_District",
            ],
        )
        self.assertEqual(events[-1][2], {"target_map_id": 77})

    def test_default_mode_still_resets_summons_and_invites(self) -> None:
        events: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        routines = _templates_module()._TEMPLATES._Routines(Recorder(events))
        routines.PrepareForFarm(map_id_to_travel=77)
        names = [event[0] for event in events]
        for step in ("bot.Multibox.KickAllAccounts", "bot.Multibox.SummonAllAccounts", "bot.Multibox.InviteAllAccounts"):
            self.assertIn(step, names)


class RouteBlessingTests(unittest.TestCase):
    def test_route_keeps_the_party_and_blesses_before_the_kill_route(self) -> None:
        for filename in BOTS:
            with self.subTest(bot=filename):
                ns, _ = _widget(filename)
                events: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
                ns["bot_routine"](Recorder(events))
                names = [event[0] for event in events]
                prepare = names.index("bot.Templates.Routines.PrepareForFarm")
                self.assertEqual(events[prepare][2]["party_reset_mode"], "keep")
                blessing = next(
                    index
                    for index, event in enumerate(events)
                    if event[0] == "bot.States.AddCustomState" and event[1][1] == "Take the Kurzick blessing"
                )
                self.assertEqual(names[blessing - 1], "bot.Interact.ys_pause_hero_ai")
                self.assertEqual(names[blessing + 1], "bot.Interact.ys_restore_hero_ai")
                path = names.index("bot.Move.FollowPath")
                self.assertLess(blessing, path)
                self.assertEqual(events[path][1][0], ns["Vanquish_Path"])

    def test_blessing_runs_the_library_faction_owner(self) -> None:
        for filename in BOTS:
            with self.subTest(bot=filename):
                ns, calls = _widget(filename)
                events: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
                _finish(ns["_take_kurzick_blessing"](Recorder(events)))
                self.assertEqual(
                    calls,
                    [
                        (
                            "RunBehaviorTree",
                            (
                                "TakeBlessing",
                                {"pos": ns["COORDS_FOR_PRIEST"], "faction": "kurzick", "multi_account": True, "log": True},
                            ),
                        )
                    ],
                )
                self.assertEqual(events, [])

    def test_failed_blessing_stops_the_bot(self) -> None:
        for filename in BOTS:
            with self.subTest(bot=filename):
                ns, calls = _widget(filename, tree_succeeds=False)
                events: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
                _finish(ns["_take_kurzick_blessing"](Recorder(events)))
                self.assertIn(("log", "Kurzick blessing failed."), calls)
                self.assertEqual([event[0] for event in events], ["bot.helpers.Events.on_unmanaged_fail"])


if __name__ == "__main__":
    unittest.main()
