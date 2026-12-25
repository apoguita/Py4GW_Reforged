"""PyQuishAI_BT builds a route-supplied departure (Plains of Jarin) from library steps."""
from __future__ import annotations

import ast
import importlib.util
import sys
import types
import unittest
from collections.abc import Mapping
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from typing import cast

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
BOT = ROOT / "apps/py4gw/widgets/endgame/vanquishing/any_area/pyquishai_bt/widget.py"
SHARED = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/route_session.py"
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/NF_Istan/PlainsofJarin.py"
FUNCTIONS = {
    "_build_departure_tree", "_party_henchman_names", "_departure_error",
    "action", "integer", "coordinate", "coordinate_path",
}


class NodeState:
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RUNNING = "RUNNING"


class FakeBehaviorTree:
    NodeState = NodeState
    Node = object

    class ActionNode:
        def __init__(self, name: str, action_fn: Any) -> None:
            self.name = name
            self.action_fn = action_fn

    class WaitUntilNode:
        def __init__(self, condition_fn: Any, throttle_interval_ms: int = 100, timeout_ms: int = 0, name: str = "") -> None:
            self.name = name
            self.condition_fn = condition_fn
            self.timeout_ms = timeout_ms

    def __init__(self, root: Any) -> None:
        self.root = root


def _step(kind: str):
    return lambda *args, **kwargs: (kind, args, kwargs)


FAKE_BT = types.SimpleNamespace(
    Sequence=lambda name, children: ("Sequence", name, children),
    Subtree=lambda name, subtree_fn: ("Subtree", name, subtree_fn),
    Failer=_step("Failer"),
    Wait=_step("Wait"),
    Travel=_step("Travel"),
    WaitForMapLoad=_step("WaitForMapLoad"),
    MoveDirect=_step("MoveDirect"),
    MoveAndAutoDialogByModelID=_step("MoveAndAutoDialogByModelID"),
)

FAKE_ROUTINES_BT = types.SimpleNamespace(
    Party=types.SimpleNamespace(LoadParty=_step("LoadParty")),
)


class Game:
    def __init__(self) -> None:
        self.map_id = 554
        self.players = 1
        self.heroes = 3
        self.party_henchmen: list[int] = []
        self.names: dict[int, str] = {}
        self.hired: list[int] = []
        self.logs: list[str] = []


game = Game()


def _install_game_modules() -> dict[str, Any]:
    saved = {name: sys.modules.get(name) for name in ("py4gw",)}
    party = types.SimpleNamespace(
        IsPartyLoaded=lambda: True,
        GetPlayerCount=lambda: game.players,
        GetHeroCount=lambda: game.heroes,
        GetHenchmanCount=lambda: len(game.party_henchmen),
        GetHenchmen=lambda: [types.SimpleNamespace(agent_id=a) for a in game.party_henchmen],
        Henchmen=types.SimpleNamespace(AddHenchman=lambda agent_id: game.hired.append(agent_id)),
    )
    module = types.ModuleType("py4gw")
    module.__dict__.update(
        Party=party,
        Agent=types.SimpleNamespace(
            GetEncNameStrByID=lambda agent_id, literal=False: game.names.get(agent_id, ""),
            GetAgentIDByEncString=lambda enc: next((a for a, n in game.names.items() if n == enc), 0),
        ),
    )
    sys.modules["py4gw"] = module
    return saved


def _load_bot() -> dict[str, Any]:
    console = types.SimpleNamespace(
        Log=lambda _module, message, _kind: game.logs.append(message),
        MessageType=types.SimpleNamespace(Error=3),
    )
    namespace: dict[str, Any] = {
        "BT": FAKE_BT, "RoutinesBT": FAKE_ROUTINES_BT, "BehaviorTree": FakeBehaviorTree, "Mapping": Mapping, "Sequence": Sequence,
        "cast": cast, "Coordinate": tuple, "MODULE_NAME": "PyQuishAI_BT",
        "Map": types.SimpleNamespace(GetMapID=lambda: game.map_id),
        "PySystem": types.SimpleNamespace(Console=console),
    }
    parsed = [ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path)) for path in (SHARED, BOT)]
    body: list[ast.stmt] = [n for tree in parsed for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS]
    assert {getattr(n, "name", "") for n in body} == FUNCTIONS
    annotations = ast.parse("from __future__ import annotations").body
    exec(compile(ast.Module(body=annotations + body, type_ignores=[]), str(BOT), "exec"), namespace)
    return namespace


def _load_route() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("PlainsofJarin_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DepartureTests(unittest.TestCase):
    def setUp(self) -> None:
        global game
        game = Game()
        saved = _install_game_modules()
        self.addCleanup(lambda: [sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v) for k, v in saved.items()])
        self.bot = _load_bot()
        self.route = _load_route()
        self.setup_record: dict[str, Any] = dict(self.route.PlainsofJarin_departure_setup)
        self.henchmen: tuple[str, ...] = tuple(self.setup_record["henchmen"])
        # Agents 11-14 are the captured henchmen standing in Dajkah Inlet.
        game.names = {11 + i: name for i, name in enumerate(self.henchmen)}

    def build(self, record: Mapping[str, Any] | None = None) -> Any:
        return self.bot["_build_departure_tree"](record or self.setup_record)

    def test_route_bless_records_are_plain_coordinates(self) -> None:
        blessings = [segment["bless"] for segment in self.route.PlainsofJarin if "bless" in segment]
        self.assertEqual(len(blessings), 3)
        for bless in blessings:
            self.assertIsInstance(bless, tuple)
            self.assertEqual(len(bless), 2)

    def test_poj_departure_runs_the_library_steps_in_order(self) -> None:
        kind, name, children = self.build()
        self.assertEqual(kind, "Sequence")
        self.assertIn("Dajkah Inlet", name)
        self.assertEqual(children[0], ("Travel", (), {"target_map_id": 554}))
        self.assertEqual(children[1], ("WaitForMapLoad", (), {"map_id": 554}))
        self.assertEqual(children[2][0], "Subtree")
        self.assertEqual(children[3][0], "MoveDirect")
        self.assertEqual(children[3][1][0], [tuple(p) for p in self.setup_record["path"]])
        self.assertEqual(children[5], ("MoveAndAutoDialogByModelID", (), {
            "modelID_or_encStr": self.setup_record["map_entry"]["encoded_name"], "button_number": 0, "log": True}))
        self.assertEqual(children[6], ("WaitForMapLoad", (), {"map_id": 449, "timeout_ms": 120000}))

    def test_hire_subtree_hires_only_missing_captured_henchmen(self) -> None:
        game.party_henchmen = [11, 12]
        subtree_fn = self.build()[2][2][2]
        kind, _name, children = subtree_fn(None)
        self.assertEqual(kind, "Sequence")
        # Hiring goes through the library LoadParty with only the missing henchmen.
        self.assertEqual(children[0], ("LoadParty", (), {"henchman_ids": [13, 14], "log": True}))
        wait = children[-1].root
        self.assertIsInstance(wait, FakeBehaviorTree.WaitUntilNode)
        self.assertFalse(wait.condition_fn())
        game.party_henchmen = [11, 12, 13, 14]
        self.assertTrue(wait.condition_fn())

    def test_hire_subtree_fails_on_wrong_map_or_unrelated_henchman(self) -> None:
        subtree_fn = self.build()[2][2][2]
        game.map_id = 449
        self.assertEqual(subtree_fn(None)[0], "Failer")
        game.map_id = 554
        game.names[99] = "\\x8101\\x0000"
        game.party_henchmen = [99]
        self.assertEqual(subtree_fn(None)[0], "Failer")
        self.assertEqual(game.hired, [])

    def test_party_is_verified_before_and_after_sailing(self) -> None:
        children = self.build()[2]
        before, after = children[4].root, children[7].root
        self.assertEqual(before.action_fn(), NodeState.FAILURE)
        game.party_henchmen = [11, 12, 13, 14]
        self.assertEqual(before.action_fn(), NodeState.SUCCESS)
        self.assertEqual(after.action_fn(), NodeState.FAILURE)  # still in Dajkah Inlet
        game.map_id = 449
        self.assertEqual(after.action_fn(), NodeState.SUCCESS)
        game.party_henchmen = [11, 12, 13]
        self.assertEqual(after.action_fn(), NodeState.FAILURE)

    def test_invalid_records_are_rejected_when_the_route_loads(self) -> None:
        duplicate = {**self.setup_record, "henchmen": (self.henchmen[0], self.henchmen[0])}
        with self.assertRaises(ValueError):
            self.build(duplicate)
        two_buttons = {**self.setup_record, "map_entry": {**self.setup_record["map_entry"], "button_positions": (0, 1)}}
        with self.assertRaises(ValueError):
            self.build(two_buttons)
        no_npc = {**self.setup_record, "map_entry": {**self.setup_record["map_entry"], "encoded_name": ""}}
        with self.assertRaises(ValueError):
            self.build(no_npc)


if __name__ == "__main__":
    unittest.main()
