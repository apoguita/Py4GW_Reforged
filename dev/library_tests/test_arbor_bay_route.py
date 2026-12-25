from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/EOTN_Tarnished_Coast/ArborBay.py"


EXPECTED_CARTOGRAPHY_HOLD = {
    "name": "AB: Carto Face South",
    "xy": (18391.0, -15304.99),
    "facing_angle": -0.7853981633974483,
    "hold_ms": 1250,
    "position_tolerance": 25.0,
    "angle_tolerance": 0.15,
    "location_capture_id": "LOC-20260924-125832-192",
}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_arbor_bay_geometry_and_cartography_hold_are_frozen():
    module = _load(ROUTE, "arbor_geometry")
    segment = module.ArborBay[0]
    points = [point for key, value in segment if key == "path" for point in value]
    holds = [value for key, value in segment if key == "face_hold"]
    digest = hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest()
    assert len(segment) == 18
    assert len(points) == 274
    assert digest == "a871db8f6879e15fb4ed147d419064bb8d38de6e57608510dd9461830b6e9736"
    assert holds == [EXPECTED_CARTOGRAPHY_HOLD]
    assert module.ArborBay_outpost_path == [(16129.67, 14160.49), (15545.26, 12675.66)]
    assert module.ArborBay_ids == {"outpost_id": 624, "map_id": 485}


EXPECTED_BLESSING_STEPS = [
    ('bless', (16362.0, 11627.0)),
    ('npc', (11134.0, -18131.0)),
    ('npc', (-16672.0, -18898.0)),
    ('npc', (-15630.0, -4698.0)),
    ('npc', (-16373.0, 9830.0)),
    ('npc', (-2939.0, 14220.0)),
    ('npc', (11736.0, 70.0)),
    ('npc', (-4128.0, -10433.0)),
]


def test_arborbay_blessings_use_the_steps_main_reads():
    spec = importlib.util.spec_from_file_location("arborbay_blessing_steps", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = []
    for entry in module.ArborBay:
        items = entry.items() if isinstance(entry, dict) else entry
        steps.extend((key, value) for key, value in items if key in {"bless", "npc"})
    assert steps == EXPECTED_BLESSING_STEPS
