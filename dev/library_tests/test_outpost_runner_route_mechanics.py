from __future__ import annotations

import ast
import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path
from typing import Any

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
MECHANICS = ROOT / "apps" / "py4gw" / "widgets" / "campaigns" / "_shared" / "outposts" / "route_mechanics.py"
OLD_RUNNER = ROOT / "apps" / "py4gw" / "widgets" / "campaigns" / "any_campaign" / "outposts" / "outpost_runner" / "v1" / "runner_fsm.py"
RUNNER = ROOT / "apps" / "py4gw" / "widgets" / "campaigns" / "any_campaign" / "outposts" / "outpost_runner" / "v2" / "widget.py"
FIGHTER = ROOT / "apps" / "py4gw" / "widgets" / "campaigns" / "any_campaign" / "outposts" / "outpost_runner" / "fighter" / "widget.py"
MAPS = ROOT / "apps" / "py4gw" / "widgets" / "campaigns" / "_shared" / "outposts" / "maps"
JADE_SEA = MAPS / "Cantha - The Jade Sea"
ECHOVALD = MAPS / "Cantha - Echovald Forest"
SHING_JEA = MAPS / "Cantha - Shing Jea Island"
VABBI = MAPS / "NF - Vabbi Tour"
TORMENT = MAPS / "NF - Realm of Torment"
KOURNA = MAPS / "NF - Kourna"
DESOLATION = MAPS / "NF - Desolation"
REVELRY_ELONA = MAPS / "Wayfarers Reverie - Elona"

ETERNAL_GROVE_ROUTE = ECHOVALD / "_9_VasburgArmory_To_TheEternalGrove.py"
TSUMEI_ROUTE = SHING_JEA / "_1_ShingJeaMonastery_To_TsumeiVillage.py"
RANKOR_DWC_ROUTE = MAPS / "Tyria - Beacon's Perch To Droknars Forge" / "_5_CampRankor_To_DeldrimorWarCamp.py"
ELONA_SEEKERS_ROUTE = MAPS / "Tyria - Desert Outposts" / "_4_ElonaReach_to_SeekersPassage.py"
HARVEST_ROUTE = JADE_SEA / "_7_HarvestTemple_To_UnwakingWatersKurzick.py"
BASALT_ROUTE = DESOLATION / "_1_BonePalace_To_BasaltGrotto.py"
LAIR_ROUTE = DESOLATION / "_2_BonePalace_To_LairOfTheForgotten.py"
KEY_OF_AHDASHIM_ROUTE = REVELRY_ELONA / "_6_dashavestibule_to_hiddencityofahdashim.py"

CANHTA_ROUTE_EXPECTATIONS = {
    JADE_SEA / "_1_Cavalon_To_BreakerHollow.py": "ROUTE-20260905-115546-323",
    JADE_SEA / "_2_BreakerHollow_To_AspenwoodGateLuxon.py": "ROUTE-20260905-120012-484",
    JADE_SEA / "_3_GyalaHatchery_To_EredonTerrace.py": "ROUTE-20260910-172546-445",
    JADE_SEA / "_4_EredonTerrace_To_BaiPaasuReach.py": "ROUTE-20260910-172852-363",
    JADE_SEA / "_5_UnwakingWatersLuxon_To_SeafarersRest.py": "ROUTE-20260910-175318-524",
    JADE_SEA / "_6_SeafarersRest_To_AuriosMines.py": "ROUTE-20260910-175542-883",
    JADE_SEA / "_8_Cavalon_To_JadeFlatsLuxon.py": "ROUTE-20260910-181100-432",
    ECHOVALD / "_1_HouseZuHeltzer_To_SaintAnjekasShrine.py": "ROUTE-20260910-173207-900",
    ECHOVALD / "_2_SaintAnjekasShrine_To_LutgardisConservatory.py": "ROUTE-20260910-173531-803",
    ECHOVALD / "_3_SaintAnjekasShrine_To_BrauerAcademy.py": "ROUTE-20260910-173849-995",
    ECHOVALD / "_4_UnwakingWatersKurzick_To_VasburgArmory.py": "ROUTE-20260910-174117-968",
    ECHOVALD / "_5_UnwakingWatersKurzick_To_DurheimArchives.py": "ROUTE-20260910-174532-032",
    ECHOVALD / "_6_VasburgArmory_To_AmatzBasin.py": "ROUTE-20260910-174813-450",
    ECHOVALD / "_7_HouseZuHeltzer_To_AspenwoodGateKurzick.py": "ROUTE-20260910-213119-662",
    ECHOVALD / "_8_LutgardisConservatory_To_JadeFlatsKurzick.py": "ROUTE-20260910-214257-099",
    ETERNAL_GROVE_ROUTE: "ROUTE-20260914-211649-677",
    TSUMEI_ROUTE: "ROUTE-20260910-181601-806",
}

NIGHTFALL_ROUTE_EXPECTATIONS = {
    VABBI / "_3_honurhill_to_dashavestibulepostcampaign.py": "ROUTE-20260910-192540-375",
    VABBI / "_4_HonurHill_To_YahnurMarket.py": "ROUTE-20260910-202958-660",
    VABBI / "_5_GrandCourtOfSebelkeh_To_DzagonurBastion.py": "ROUTE-20260910-203705-316",
    TORMENT / "_1_gateoftorment_to_gateofthenightfallenlands.py": "ROUTE-20260910-193010-552",
    TORMENT / "_2_gateoftorment_to_theshadownexus.py": "ROUTE-20260910-193856-605",
    KOURNA / "_1_pogahnpassage_to_camphojanu.py": "ROUTE-20260910-195056-356",
    KOURNA / "_2_NunduBay_To_DajkahInlet.py": "ROUTE-20260910-202654-187",
    KOURNA / "_3_KodonurCrossroads_To_RilohnRefuge.py": "ROUTE-20260911-224924-163",
}


def _route_assignments(route: Path) -> dict[str, Any]:
    tree = ast.parse(route.read_text(encoding="utf-8"))
    result: dict[str, Any] = {}

    class ReplaceMapLookups(ast.NodeTransformer):
        def visit_Subscript(self, node: ast.Subscript) -> ast.Constant:
            return ast.copy_location(ast.Constant(value=0), node)

    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        if target.id.endswith(("_ids", "_outpost_path", "_segments")):
            result[target.id] = ast.literal_eval(ReplaceMapLookups().visit(node.value))
    return result


def _load_mechanics():
    spec = importlib.util.spec_from_file_location("test_route_mechanics_runtime", MECHANICS)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeTree:
    class NodeState:
        SUCCESS = "SUCCESS"
        RUNNING = "RUNNING"
        FAILURE = "FAILURE"

    class WaitUntilNode:
        def __init__(self, condition_fn, throttle_interval_ms=100, timeout_ms=0, name="WaitUntilNode"):
            self.condition_fn = condition_fn
            self.timeout_ms = timeout_ms
            self.name = name

    class SequenceNode:
        def __init__(self, children=None, name="SequenceNode"):
            self.children = list(children or [])
            self.name = name

    def __init__(self, root):
        self.root = root


class _FakeRuntime:
    """Install fake py4gw/BT modules so a registered tree step can run offline."""

    def __init__(self, tree_succeeds: bool = True) -> None:
        self.tree_succeeds = tree_succeeds
        self.trees: list[_FakeTree] = []
        self.logs: list[str] = []
        self.bt_calls: list[tuple[str, dict[str, object]]] = []
        self._saved: dict[str, Any] = {}

    def __enter__(self) -> "_FakeRuntime":
        runtime = self

        def _run_behavior_tree(tree):
            runtime.trees.append(tree)
            yield
            return runtime.tree_succeeds

        def _recorder(name):
            def _call(**kwargs):
                runtime.bt_calls.append((name, kwargs))
                return (name, kwargs)
            return _call

        core: Any = types.ModuleType("py4gw")
        core.Routines = types.SimpleNamespace(Yield=types.SimpleNamespace(RunBehaviorTree=_run_behavior_tree))
        core.ConsoleLog = lambda _name, message, _kind=None: runtime.logs.append(message)
        core.PySystem = types.SimpleNamespace(
            Console=types.SimpleNamespace(MessageType=types.SimpleNamespace(Error="Error", Warning="Warning"))
        )
        corelib_src = types.ModuleType("py4gw.engine.basics")
        bt_module: Any = types.ModuleType("py4gw.engine.basics.BehaviorTree")
        bt_module.BehaviorTree = _FakeTree
        wrappers: Any = types.ModuleType("py4gw.engine.bot_building.botting_tree.steps.wrappers")
        for name in ("TakeBlessing", "MoveToModelID", "TargetAgentByModelIDAndAutoDialog", "WaitForMapLoad"):
            setattr(wrappers, name, _recorder(name))
        botting_lib: Any = types.ModuleType("py4gw.engine.bot_building.botting_tree.steps")
        botting_lib.wrappers = wrappers
        modules: dict[str, Any] = {
            "py4gw": core,
            "py4gw.engine.basics": corelib_src,
            "py4gw.engine.basics.BehaviorTree": bt_module,
            "py4gw.engine.bot_building": types.ModuleType("py4gw.engine.bot_building"),
            "py4gw.engine.bot_building.botting_tree.steps": botting_lib,
            "py4gw.engine.bot_building.botting_tree.steps.wrappers": wrappers,
        }
        for name, module in modules.items():
            self._saved[name] = sys.modules.get(name)
            sys.modules[name] = module
        return self

    def __exit__(self, *_exc: object) -> None:
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    @staticmethod
    def run(state_fn) -> None:
        generator = state_fn()
        try:
            while True:
                next(generator)
        except StopIteration:
            pass


class SharedRouteMechanicsTests(unittest.TestCase):
    @staticmethod
    def _bot():
        calls: list[tuple[str, Any, Any]] = []

        class Move:
            @staticmethod
            def FollowPath(points, step_name=""):
                calls.append(("direct", list(points), step_name))

            @staticmethod
            def FollowAutoPath(points, step_name="", resume_key=None):
                calls.append(("path", list(points), (step_name, resume_key)))

            @staticmethod
            def FollowPathAndExitMap(
                points,
                target_map_id=0,
                step_name="",
                resume_key=None,
            ):
                calls.append(("portal", list(points), (target_map_id, step_name, resume_key)))

        class Interact:
            @staticmethod
            def WithNpcAtXY(x, y, step_name=""):
                calls.append(("npc", (x, y), step_name))

            @staticmethod
            def WithGadgetAtXY(x, y, step_name=""):
                calls.append(("gadget", (x, y), step_name))

        class Wait:
            @staticmethod
            def UntilCondition(condition, duration=1000):
                calls.append(("condition", condition, duration))

            @staticmethod
            def ForMapLoad(target_map_id=0, target_map_name="", timeout_ms=10000):
                calls.append(("map_load", target_map_id, timeout_ms))

        class Party:
            @staticmethod
            def FlagAllHeroes(x, y):
                calls.append(("flag", (x, y), None))

            @staticmethod
            def UnflagAllHeroes():
                calls.append(("unflag", None, None))

        class States:
            @staticmethod
            def AddCustomState(execute_fn, name):
                calls.append(("custom", execute_fn, name))

        class Events:
            @staticmethod
            def on_unmanaged_fail():
                calls.append(("unmanaged_fail", None, None))

        return (
            types.SimpleNamespace(
                Move=Move,
                Interact=Interact,
                Wait=Wait,
                Party=Party,
                States=States,
                helpers=types.SimpleNamespace(Events=Events),
            ),
            calls,
        )

    def test_portal_extension_uses_450_units_and_captured_heading(self) -> None:
        mechanics = _load_mechanics()
        extended = mechanics.extended_portal_path([(0.0, 0.0), (300.0, 400.0)])
        self.assertEqual(extended[:2], [(0.0, 0.0), (300.0, 400.0)])
        self.assertAlmostEqual(math.dist(extended[-2], extended[-1]), 450.0)
        self.assertEqual(extended[-1], (570.0, 760.0))

    def test_unknown_single_point_heading_is_not_invented(self) -> None:
        mechanics = _load_mechanics()
        self.assertEqual(
            mechanics.extended_portal_path([(300.0, 400.0)]),
            [(300.0, 400.0)],
        )

    def test_outpost_departure_uses_public_movement_owner(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        mechanics.register_outpost_departure(
            bot,
            [(0.0, 0.0), (100.0, 0.0)],
            target_map_id=2,
            step_name="Leave outpost",
        )
        self.assertEqual(calls, [("portal", [(0.0, 0.0), (100.0, 0.0), (550.0, 0.0)], (2, "Leave outpost", None))])

    def test_dialogue_departure_starts_inside_the_outpost(self) -> None:
        mechanics = _load_mechanics()
        self.assertFalse(
            mechanics.requires_physical_outpost_departure(
                434,
                [{"map_id": 434, "steps": [{"type": "npc_dialog_sequence"}]}],
            )
        )
        self.assertTrue(
            mechanics.requires_physical_outpost_departure(
                434,
                [{"map_id": 419, "path": [(0.0, 0.0)]}],
            )
        )

    def test_transition_segment_uses_public_owner_and_resume_key(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        owns_map_travel = mechanics.register_botting_segment(
            bot,
            "Route",
            2,
            {"map_id": 1, "path": [(0.0, 0.0), (100.0, 0.0)]},
            target_map_id=2,
            resume_key_prefix="outpost-fighter:4:1",
        )
        self.assertTrue(owns_map_travel)
        self.assertEqual(calls[0][0], "portal")
        self.assertEqual(calls[0][1][-1], (550.0, 0.0))
        self.assertEqual(
            calls[0][2],
            (2, "Route segment 3 step 1", "outpost-fighter:4:1:segment:2:step:1"),
        )

    def test_direct_bridge_path_does_not_use_autopath(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        owns_map_travel = mechanics.register_botting_segment(
            bot,
            "Bridge route",
            0,
            {
                "map_id": 1,
                "steps": [
                    {
                        "type": "direct_path",
                        "name": "Bridge Start to Bridge End",
                        "path": [(10.0, 20.0), (30.0, 40.0)],
                    }
                ],
            },
        )
        self.assertFalse(owns_map_travel)
        self.assertEqual(
            calls,
            [("direct", [(10.0, 20.0), (30.0, 40.0)], "Bridge Start to Bridge End")],
        )

    def test_unknown_steps_still_fail_closed_at_route_boundary(self) -> None:
        mechanics = _load_mechanics()
        bot, _calls = self._bot()
        with self.assertRaisesRegex(ValueError, "registered public py4gw owners"):
            mechanics.register_botting_segment(
                bot,
                "Unsupported route",
                0,
                {"map_id": 1, "steps": [{"type": "invented_interaction"}]},
            )

    def test_blessing_runs_library_take_blessing_then_timed_effect_check(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        owns_map_travel = mechanics.register_botting_segment(
            bot,
            "Blessing route",
            0,
            {
                "map_id": 1,
                "steps": [
                    {
                        "type": "blessing",
                        "name": "Margonite Battle",
                        "target_xy": (10.0, 20.0),
                        "player_approach_xy": (8.0, 18.0),
                        "visible_button": 1,
                        "effect_ids": (1849, 2036, 2037),
                    }
                ],
            },
        )
        self.assertFalse(owns_map_travel)
        self.assertEqual([(call[0], call[2]) for call in calls], [("custom", "Margonite Battle")])
        with _FakeRuntime() as runtime:
            runtime.run(calls[0][1])
        self.assertEqual(
            runtime.bt_calls,
            [("TakeBlessing", {"pos": [(8.0, 18.0), (10.0, 20.0)], "buttons": 0, "log": True})],
        )
        sequence = runtime.trees[0].root
        self.assertEqual(len(sequence.children), 2)
        wait = sequence.children[1].root
        self.assertEqual(wait.timeout_ms, mechanics.BLESSING_EFFECT_TIMEOUT_MS)
        self.assertNotIn(("unmanaged_fail", None, None), calls)

    def test_failed_tree_step_stops_the_route(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        mechanics.register_botting_segment(
            bot,
            "Blessing route",
            0,
            {
                "map_id": 1,
                "steps": [
                    {
                        "type": "blessing",
                        "name": "Margonite Battle",
                        "target_xy": (10.0, 20.0),
                        "player_approach_xy": (8.0, 18.0),
                        "effect_ids": (1849,),
                    }
                ],
            },
        )
        with _FakeRuntime(tree_succeeds=False) as runtime:
            runtime.run(calls[0][1])
        self.assertIn(("unmanaged_fail", None, None), calls)
        self.assertEqual(runtime.logs, ["Margonite Battle: step failed."])

    def test_timed_condition_logs_errors_and_keeps_waiting(self) -> None:
        mechanics = _load_mechanics()

        def _broken() -> bool:
            raise RuntimeError("skillbar unavailable")

        with _FakeRuntime() as runtime:
            wait = mechanics._timed_condition(_broken, 5_000, "Regroup").root
            self.assertEqual(wait.timeout_ms, 5_000)
            self.assertEqual(wait.condition_fn(), _FakeTree.NodeState.RUNNING)
            self.assertEqual(runtime.logs, ["Regroup: check failed: skillbar unavailable"])
            done = mechanics._timed_condition(lambda: True, 5_000, "Done").root
            self.assertEqual(done.condition_fn(), _FakeTree.NodeState.SUCCESS)
            pending = mechanics._timed_condition(lambda: False, 5_000, "Pending").root
            self.assertEqual(pending.condition_fn(), _FakeTree.NodeState.RUNNING)

    def test_junundu_composes_party_gadget_and_postcondition_owners(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        mechanics.register_botting_segment(
            bot,
            "Junundu route",
            0,
            {
                "map_id": 1,
                "steps": [
                    {
                        "type": "enter_junundu",
                        "name": "Enter Junundu party",
                        "target_xy": (10.0, 20.0),
                        "player_approach_xy": (9.0, 19.0),
                        "party_regroup_xy": (10.0, 20.0),
                    }
                ],
            },
        )
        self.assertEqual(
            [call[0] for call in calls],
            ["path", "flag", "custom", "gadget", "custom", "unflag"],
        )

    def test_dialog_sequence_runs_library_multi_page_composition(self) -> None:
        mechanics = _load_mechanics()
        bot, calls = self._bot()
        owns_map_travel = mechanics.register_botting_segment(
            bot,
            "Dedrick route",
            0,
            {
                "map_id": 1,
                "steps": [
                    {
                        "type": "npc_dialog_sequence",
                        "name": "Gatekeeper Dedrick transfer",
                        "model_id_or_encoded_name": 3435,
                        "button_numbers": [0, 0, 0],
                        "target_map_id": 2,
                    }
                ],
            },
        )
        self.assertTrue(owns_map_travel)
        self.assertEqual([(call[0], call[2]) for call in calls], [("custom", "Gatekeeper Dedrick transfer")])
        with _FakeRuntime() as runtime:
            runtime.run(calls[0][1])
        self.assertEqual(
            runtime.bt_calls,
            [
                ("MoveToModelID", {"modelID_or_encStr": 3435, "log": True}),
                ("TargetAgentByModelIDAndAutoDialog", {"modelID_or_encStr": 3435, "buttons": [0, 0, 0], "log": True}),
                ("WaitForMapLoad", {"map_id": 2, "timeout_ms": mechanics.MAP_TRANSFER_TIMEOUT_MS}),
            ],
        )

    def test_route_helper_contains_no_private_or_parallel_interaction_owner(self) -> None:
        source = MECHANICS.read_text(encoding="utf-8")
        self.assertNotIn("._coro_", source)
        self.assertNotIn("reliable_interaction", source)
        self.assertNotIn("_RouteInteractionRuntime", source)
        self.assertNotIn("UntilCondition", source)
        self.assertNotIn("bot.Dialogs.", source)
        self.assertIn("bot.Move.FollowPathAndExitMap", source)
        self.assertIn("bot.Interact.WithGadgetAtXY", source)
        self.assertIn("Routines.Yield.RunBehaviorTree", source)
        self.assertIn("BT.TakeBlessing(", source)

    def test_both_consumers_import_route_mechanics_without_reload(self) -> None:
        for path in (RUNNER, FIGHTER):
            with self.subTest(path=path.name):
                source = path.read_text(encoding="utf-8")
                self.assertNotIn("importlib.reload", source)
                for name in (
                    "register_botting_segment",
                    "register_outpost_departure",
                    "requires_physical_outpost_departure",
                ):
                    self.assertIn(f"from py4gw.widgets.campaigns._shared.outposts.route_mechanics import {name}", source)

    def test_old_runner_skips_step_routes_instead_of_crashing(self) -> None:
        source = OLD_RUNNER.read_text(encoding="utf-8")
        skip = source.index('if any("path" not in seg for seg in segments):')
        self.assertLess(skip, source.index('path = seg["path"]'))

class CapturedRouteTests(unittest.TestCase):
    def test_interaction_routes_are_restored_with_captured_provenance(self) -> None:
        expected = {
            HARVEST_ROUTE: "ROUTE-20260910-180114-736",
            BASALT_ROUTE: "ROUTE-20260902-140340-849",
            LAIR_ROUTE: "ROUTE-20260910-151459-766",
            KEY_OF_AHDASHIM_ROUTE: "ROUTE-20260825-144829-324",
        }
        for route, capture_id in expected.items():
            with self.subTest(route=route.name):
                data = _route_assignments(route)
                ids = next(value for key, value in data.items() if key.endswith("_ids"))
                self.assertEqual(ids["source_route_id"], capture_id)
                source = route.read_text(encoding="utf-8")
                self.assertNotIn("agent_id_runtime_only", source)
                self.assertNotIn("captured_at", source)

        harvest_steps = _route_assignments(HARVEST_ROUTE)["_7_harvesttemple_to_unwakingwaterskurzick_segments"][0][
            "steps"
        ]
        self.assertEqual([step["type"] for step in harvest_steps], ["path", "npc_dialog_sequence"])
        dialog_step = harvest_steps[1]
        self.assertEqual(dialog_step["model_id_or_encoded_name"], 3435)
        self.assertEqual(dialog_step["button_numbers"], [0, 0, 0])
        self.assertNotIn("visible_button_labels", dialog_step)
        key_data = _route_assignments(KEY_OF_AHDASHIM_ROUTE)
        key_outpost_path = next(value for key, value in key_data.items() if key.endswith("_outpost_path"))
        key_segments = next(value for key, value in key_data.items() if key.endswith("_segments"))
        self.assertEqual(key_outpost_path, [])
        self.assertEqual(
            [step["type"] for step in key_segments[0]["steps"]],
            ["path", "npc_dialog_sequence"],
        )
        key_dialog = key_segments[0]["steps"][1]
        self.assertEqual(key_dialog["model_id_or_encoded_name"], 4646)
        self.assertEqual(key_dialog["button_numbers"], [0, 0])
        self.assertNotIn("visible_button_labels", key_dialog)
        for route in (BASALT_ROUTE, LAIR_ROUTE):
            segments = next(value for key, value in _route_assignments(route).items() if key.endswith("_segments"))
            step_types = [step["type"] for segment in segments for step in segment.get("steps", [])]
            self.assertIn("blessing", step_types)
            self.assertIn("enter_junundu", step_types)

    def test_all_retained_captured_routes_preserve_source_and_destination(self) -> None:
        expected = {**CANHTA_ROUTE_EXPECTATIONS, **NIGHTFALL_ROUTE_EXPECTATIONS}
        self.assertEqual(len(expected), 25)
        for route, capture_id in expected.items():
            with self.subTest(route=route.name):
                data = _route_assignments(route)
                ids = next(value for key, value in data.items() if key.endswith("_ids"))
                segments = next(value for key, value in data.items() if key.endswith("_segments"))
                self.assertEqual(ids["source_route_id"], capture_id)
                self.assertTrue(segments)
                final = segments[-1]
                self.assertEqual(final.get("path", final.get("steps")), [])
                source = route.read_text(encoding="utf-8")
                self.assertNotIn("agent_id_runtime_only", source)
                self.assertNotIn("captured_at", source)
                self.assertNotIn("npc_dialog_sequence", source)
                self.assertNotIn("enter_junundu", source)
                self.assertNotIn("blessing", source)

    def test_retained_route_paths_have_no_cross_map_coordinate_jump(self) -> None:
        for route in (*CANHTA_ROUTE_EXPECTATIONS, *NIGHTFALL_ROUTE_EXPECTATIONS):
            segments = next(value for key, value in _route_assignments(route).items() if key.endswith("_segments"))
            for segment_index, segment in enumerate(segments[:-1]):
                paths = [segment.get("path", [])]
                paths.extend(step.get("path", []) for step in segment.get("steps", []))
                for path in paths:
                    for left, right in zip(path, path[1:]):
                        with self.subTest(route=route.name, segment=segment_index):
                            self.assertLessEqual(math.dist(left, right), 2_000.0)

    def test_eternal_grove_stitch_and_direct_bridge_are_preserved(self) -> None:
        data = _route_assignments(ETERNAL_GROVE_ROUTE)
        segments = next(value for key, value in data.items() if key.endswith("_segments"))
        steps = segments[0]["steps"]
        self.assertEqual([step["type"] for step in steps], ["path", "direct_path", "path"])
        self.assertEqual(steps[1]["path"], [(1352.85, 11706.08), (-11.16, 10773.75)])
        retained = [point for step in steps for point in step.get("path", [])]
        for removed in ((18568.48, 2017.34), (14692.08, 1762.97), (14551.83, 1282.04)):
            self.assertNotIn(removed, retained)

    def test_tsumei_uses_captured_angled_portal_exit(self) -> None:
        segments = next(value for key, value in _route_assignments(TSUMEI_ROUTE).items() if key.endswith("_segments"))
        self.assertEqual(segments[0]["portal_exit_xy"], (-4717.07, -13301.82))
        self.assertEqual(segments[-1]["path"], [])

    def test_rilohn_uses_shared_450_unit_portal_extension(self) -> None:
        route = KOURNA / "_3_KodonurCrossroads_To_RilohnRefuge.py"
        segments = next(value for key, value in _route_assignments(route).items() if key.endswith("_segments"))
        assert isinstance(segments, list)
        floodplain = segments[0]
        assert isinstance(floodplain, dict)
        path = floodplain["path"]
        assert isinstance(path, list)
        self.assertNotIn("portal_exit_xy", floodplain)
        self.assertEqual(path[-2:], [(-15288.94, 8208.61), (-15322.8, 8710.21)])
        extended = _load_mechanics().extended_portal_path(path)
        self.assertAlmostEqual(math.dist(extended[-2], extended[-1]), 450.0)

    def test_explicit_outpost_portal_endpoints_are_never_shorter_than_450(self) -> None:
        failures: list[str] = []
        for route in (*CANHTA_ROUTE_EXPECTATIONS, *NIGHTFALL_ROUTE_EXPECTATIONS):
            segments = next(value for key, value in _route_assignments(route).items() if key.endswith("_segments"))
            assert isinstance(segments, list)
            for segment_index, segment in enumerate(segments):
                assert isinstance(segment, dict)
                if "portal_exit_xy" not in segment:
                    continue
                path = segment.get("path", [])
                assert isinstance(path, list)
                if not path:
                    failures.append(f"{route.name} segment {segment_index}: missing approach path")
                    continue
                distance = math.dist(path[-1], segment["portal_exit_xy"])
                if distance < 450.0:
                    failures.append(
                        f"{route.name} segment {segment_index}: explicit endpoint is {distance:.2f} units"
                    )
        self.assertEqual(failures, [])

    def test_camp_rankor_replacement_splice_is_preserved(self) -> None:
        data = _route_assignments(RANKOR_DWC_ROUTE)
        ids = next(value for key, value in data.items() if key.endswith("_ids"))
        segments = next(value for key, value in data.items() if key.endswith("_segments"))
        path = segments[0]["path"]
        self.assertEqual(ids["replacement_route_id"], "ROUTE-20260911-202732-875")
        self.assertIn((335.99, -28006.2), path)
        self.assertNotIn((-411.82, -26334.12), path)

    def test_elona_seekers_smoothed_capture_is_preserved(self) -> None:
        data = _route_assignments(ELONA_SEEKERS_ROUTE)
        ids = next(value for key, value in data.items() if key.endswith("_ids"))
        segments = next(value for key, value in data.items() if key.endswith("_segments"))
        self.assertEqual(ids["replacement_route_id"], "ROUTE-20260911-210807-345")
        self.assertEqual(segments[1]["path"][-1], (-16318.77, 7771.75))


if __name__ == "__main__":
    unittest.main()
