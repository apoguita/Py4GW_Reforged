from __future__ import annotations

import ast
import builtins
import importlib.util
import unittest
from collections.abc import Callable
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BOTS = ("drazach_thicket/widget.py", "ferndale/widget.py")
FOLDER = ROOT / "apps/py4gw/widgets/endgame/vanquishing"
SHARED = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/multibox_vanquish.py"
TEMPLATES = ROOT / "apps/py4gw/engine/bot_building/botting/actions/TEMPLATES.py"


Event = tuple[str, tuple[Any, ...], dict[str, Any]]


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


def _constants(module: ast.Module) -> dict[str, Any]:
    """The module's literal constants, such as coordinates."""
    found: dict[str, Any] = {}
    for node in module.body:
        target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
        value = getattr(node, "value", None)
        if isinstance(target, ast.Name) and value is not None:
            try:
                found[target.id] = ast.literal_eval(value)
            except (ValueError, TypeError):
                pass
    return found


def _run(filename: str, tree_succeeds: bool = True) -> tuple[dict[str, Any], list[Event], list[Any]]:
    """Build a bot's steps on a recorder. Returns its constants, the recorded calls and what the library was asked."""
    calls: list[Any] = []

    def _run_behavior_tree(tree: Any):
        calls.append(("RunBehaviorTree", tree))
        yield
        return tree_succeeds

    wrappers = NS(TakeBlessing=lambda **kwargs: ("TakeBlessing", kwargs))
    original_import = builtins.__import__

    def _importer(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "py4gw.engine.bot_building.botting_tree.steps":
            return NS(wrappers=wrappers)
        return original_import(name, *args, **kwargs)

    shared = ast.parse(SHARED.read_text(encoding="utf-8"))
    ns: dict[str, Any] = _constants(shared) | {
        "Any": Any,
        "Callable": Callable,
        "Generator": Generator,
        "Botting": object,
        "Routines": NS(Yield=NS(RunBehaviorTree=_run_behavior_tree)),
        "ConsoleLog": lambda _name, message, _kind=None: calls.append(("log", message)),
        "Console": NS(MessageType=NS(Error="Error")),
        "__builtins__": dict(vars(builtins), __import__=_importer),
    }
    classes: list[ast.stmt] = [node for node in shared.body if isinstance(node, ast.ClassDef)]
    exec(compile(ast.Module(body=classes, type_ignores=[]), str(SHARED), "exec"), ns)

    events: list[Event] = []
    vanquish = object.__new__(ns["MultiboxVanquish"])
    vanquish.area = "Test"
    vanquish.faction = "kurzick"
    vanquish.bot = Recorder(events)
    vanquish.donate_after_run = vanquish.restart_after_run = True

    path = FOLDER / filename
    module = ast.parse(path.read_text(encoding="utf-8-sig"))
    ns.update(_constants(module), vanquish=vanquish)
    functions: list[ast.stmt] = [node for node in module.body if getattr(node, "name", "") == "bot_routine"]
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), ns)
    ns["bot_routine"](vanquish.bot)
    return ns, events, calls


def _blessing(events: list[Event]) -> int:
    return next(
        index
        for index, event in enumerate(events)
        if event[0] == "bot.States.AddCustomState" and event[1][1] == "Take the Kurzick blessing"
    )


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
                ns, events, _ = _run(filename)
                names = [event[0] for event in events]
                prepare = names.index("bot.Templates.Routines.PrepareForFarm")
                self.assertEqual(events[prepare][2]["party_reset_mode"], "keep")
                blessing = _blessing(events)
                self.assertEqual(names[blessing - 1], "bot.Interact.ys_pause_hero_ai")
                self.assertEqual(names[blessing + 1], "bot.Interact.ys_restore_hero_ai")
                path = names.index("bot.Move.FollowPath")
                self.assertLess(blessing, path)
                self.assertEqual(events[path][1][0], ns["Vanquish_Path"])

    def test_blessing_runs_the_library_faction_owner(self) -> None:
        for filename in BOTS:
            with self.subTest(bot=filename):
                ns, events, calls = _run(filename)
                recorded = len(events)
                _finish(events[_blessing(events)][1][0]())
                wanted = {"pos": ns["KURZICK_PRIEST"], "faction": "kurzick", "multi_account": True, "log": True}
                self.assertEqual(calls, [("RunBehaviorTree", ("TakeBlessing", wanted))])
                self.assertEqual(events[recorded:], [])

    def test_failed_blessing_stops_the_bot(self) -> None:
        for filename in BOTS:
            with self.subTest(bot=filename):
                _, events, calls = _run(filename, tree_succeeds=False)
                recorded = len(events)
                _finish(events[_blessing(events)][1][0]())
                self.assertIn(("log", "Faction blessing failed."), calls)
                self.assertEqual([event[0] for event in events[recorded:]], ["bot.helpers.Events.on_unmanaged_fail"])


if __name__ == "__main__":
    unittest.main()
