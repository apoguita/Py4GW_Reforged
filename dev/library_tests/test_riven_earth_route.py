from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/EOTN_Tarnished_Coast/RivenEarth.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_riven_earth_geometry_and_literal_segments_are_frozen():
    module = _load(ROUTE, "riven_geometry")
    route_entries = [
        (key, value)
        for entry in module.RivenEarth
        for key, value in entry.items()
        if key in {"path", "literal_path"}
    ]
    points = [point for _key, value in route_entries for point in value]
    route_digest = hashlib.sha256(json.dumps(route_entries, separators=(",", ":")).encode()).hexdigest()
    point_digest = hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest()
    assert len(module.RivenEarth) == 121
    assert sum("path" in entry for entry in module.RivenEarth) == 98
    assert sum("literal_path" in entry for entry in module.RivenEarth) == 15
    assert len(points) == 230
    assert route_digest == "f8e7113986da413c26a21b9d7116215c257da6e4525f734bd78086fdb1cf400a"
    assert point_digest == "3d4817149864597fcc4f5e3699101a4d20939c3c562018e9ee06ec78cc4b4e70"
    assert module.RivenEarth_outpost_path == [(19623, 16850), (20300, 16850)]
    assert module.RivenEarth_ids == {"outpost_id": 640, "map_id": 501}


EXPECTED_BLESSING_STEPS = [
    ('bless', (-24272.0, -5719.0)),
    ('npc', (-7937.0, -11515.0)),
    ('npc', (-3119.0, -467.0)),
    ('npc', (-16300.0, 9977.0)),
    ('npc', (-3054.0, 12916.0)),
    ('npc', (23718.0, -491.0)),
    ('npc', (11437.0, 8695.0)),
    ('npc', (9246.0, -8524.0)),
]


def test_rivenearth_blessings_use_the_steps_main_reads():
    spec = importlib.util.spec_from_file_location("rivenearth_blessing_steps", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = []
    for entry in module.RivenEarth:
        items = entry.items() if isinstance(entry, dict) else entry
        steps.extend((key, value) for key, value in items if key in {"bless", "npc"})
    assert steps == EXPECTED_BLESSING_STEPS
