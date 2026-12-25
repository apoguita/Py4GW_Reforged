from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/Proph_Kryta/ScoundrelsRise.py"
CAPTURE_ID = "ROUTE-20261203-142222-921"
CARTO_CAPTURE_ID = "ROUTE-20261203-164914-833"
CARTO_POINT = (-5573.7, 9322.35)
CAPTURE_DIGEST = "620f345b22236226b5473ac08f34dadcaa410603ab4dad9ea27d9b407632e240"


def _load():
    spec = importlib.util.spec_from_file_location("scoundrels_rise_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _digest(points):
    return hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest()


def _path_points(route):
    return [point for segment in route for point in segment["path"]]


def test_scoundrels_rise_uses_the_complete_in_map_capture():
    module = _load()
    points = _path_points(module.ScoundrelsRise)
    retained_capture = [point for point in points if point != CARTO_POINT]

    assert len(module.ScoundrelsRise) == 2
    assert len(points) == 128
    assert points[0] == (-1467, -6363)
    assert points[-1] == (-4853.35, 1313.15)
    assert _digest(retained_capture) == CAPTURE_DIGEST


def test_scoundrels_rise_splices_the_captured_carto_hold_into_route_order():
    module = _load()
    points = _path_points(module.ScoundrelsRise)
    carto_index = points.index(CARTO_POINT)

    assert points[carto_index - 1 : carto_index + 2] == [
        (-5807.96, 9034.68),
        CARTO_POINT,
        (-5309.56, 8949.29),
    ]
    assert module.ScoundrelsRise[0]["face_hold"] == {
        "name": "Scoundrel's Rise cartography point",
        "xy": CARTO_POINT,
        "facing_angle": 0.0,
        "hold_ms": 3000,
        "position_tolerance": 25.0,
        "angle_tolerance": 0.08,
    }
    assert "wait" not in module.ScoundrelsRise[0]


def test_scoundrels_rise_keeps_the_existing_outpost_boundary():
    module = _load()

    assert module.ScoundrelsRise_outpost_path == [
        (-1453.60, 24938.46),
        (-4334.29, 26859.33),
    ]
    assert module.ScoundrelsRise_ids == {"outpost_id": 14, "map_id": 54}


def test_scoundrels_rise_records_provenance_without_capture_timing():
    source = ROUTE.read_text(encoding="utf-8")

    assert CAPTURE_ID in source
    assert CARTO_CAPTURE_ID in source
    assert "captured_at" not in source
    assert "started_at" not in source
    assert "completed_at" not in source
