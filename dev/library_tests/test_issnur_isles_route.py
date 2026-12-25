from __future__ import annotations

import ast
from collections.abc import Mapping
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / 'apps/py4gw/widgets/endgame/vanquishing/_shared/routes/NF_Istan/IssnurIsles.py'
FSM = ROOT / 'apps/py4gw/widgets/endgame/vanquishing/any_area/simple_vanquish/widget.py'
BT = ROOT / 'apps/py4gw/widgets/endgame/vanquishing/any_area/pyquishai_bt/widget.py'


def _load_definitions(path: Path, names: set[str], scope: dict[str, Any]) -> None:
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    selected: list[ast.stmt] = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(selected) == len(names)
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), scope)


def _route() -> tuple[list[dict[str, Any]], dict[str, int]]:
    scope: dict[str, Any] = {}
    exec(compile(ROUTE.read_text(), str(ROUTE), 'exec'), scope)
    return scope['IssnurIsles'], scope['IssnurIsles_ids']


def test_bridge_is_exact_and_blessings_keep_legacy_shape() -> None:
    route, ids = _route()
    assert {'literal_path': [(2155.3, -12252.13), (2570.56, -10996.04)]} in route
    assert all((2155.3, -12252.13) not in entry.get('path', []) for entry in route)
    assert [entry['bless'] for entry in route if 'bless' in entry] == [
        (-15434.66, 10790.87), (-10559.35, -4338.26), (7864.06, -4554.69), (-818.55, 7885.4)]
    assert ids['outpost_exit_timeout_ms'] == 15000


def test_both_real_reverse_builders_omit_forward_only_hold() -> None:
    route, _ids = _route()
    scope: dict[str, Any] = {'Any': Any, 'Sequence': Sequence, 'Mapping': Mapping, 'cast': cast}
    _load_definitions(FSM, {'_build_reversed_path'}, scope)
    fsm_reverse = scope['_build_reversed_path'](route)
    _load_definitions(BT, {'_reverse_path', '_is_plain_path', '_is_coordinate', '_iter_segment_items', '_hold_is_forward_only'}, scope)
    bt_reverse = scope['_reverse_path'](route)
    assert sum('boundary_face_hold' in entry for entry in route) == 1
    assert not any('boundary_face_hold' in entry for entry in fsm_reverse)
    assert not any(key == 'boundary_face_hold' for entry in bt_reverse for key, _value in entry)
    bridge = [(2155.3, -12252.13), (2570.56, -10996.04)]
    assert {'literal_path': bridge[::-1]} in fsm_reverse
    assert any(key == 'literal_path' and value == bridge[::-1] for entry in bt_reverse for key, value in entry)


def test_real_fsm_exit_registration_preserves_default_and_honors_override() -> None:
    scope: dict[str, Any] = {'Botting': object}
    _load_definitions(FSM, {'_register_outpost_exit'}, scope)
    calls: list[tuple[str, dict[str, Any]]] = []
    def composite(path: object, **kwargs: Any) -> None:
        calls.append(('composite', kwargs))
    def follow(path: object) -> None:
        calls.append(('path', {}))
    def wait(**kwargs: Any) -> None:
        calls.append(('wait', kwargs))
    bot = SimpleNamespace(
        Move=SimpleNamespace(
            FollowPathAndExitMap=composite,
            FollowPath=follow),
        Wait=SimpleNamespace(ForMapLoad=wait))
    scope['_register_outpost_exit'](bot, [(1, 2)], 486, None)
    assert calls == [('composite', {'target_map_id': 486})]
    calls.clear()
    scope['_register_outpost_exit'](bot, [(1, 2)], 486, 15000)
    assert calls == [('path', {}), ('wait', {'target_map_id': 486, 'timeout_ms': 15000})]
