from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/EOTN_Tarnished_Coast/SparkflySwamp.py"


def _load():
    spec = importlib.util.spec_from_file_location("sparkfly_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sparkfly_geometry_and_map_metadata_are_frozen():
    module = _load()
    route_entries = [
        (key, value)
        for entry in module.SparkflySwamp
        for key, value in entry.items()
        if key in {"path", "literal_path"}
    ]
    points = [point for _key, value in route_entries for point in value]
    route_digest = hashlib.sha256(json.dumps(route_entries, separators=(",", ":")).encode()).hexdigest()
    point_digest = hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest()

    assert len(module.SparkflySwamp) == 30
    assert sum("path" in entry for entry in module.SparkflySwamp) == 19
    assert sum("literal_path" in entry for entry in module.SparkflySwamp) == 4
    assert len(points) == 294
    assert route_digest == "682fdb8425504c8aec9b0db31abfc45ab2fdf64f9176438bac58a3174912c623"
    assert point_digest == "e8673e68d8c698fb2de5a24af7a5f5f34601c79d586defb734dedf3d8ec625f8"
    assert module.SparkflySwamp_outpost_path == [
        (-9673.29, -22652.21),
        (-9774.56, -22162.1),
        (-9712.22, -21662.88),
        (-9644.17, -21162.92),
        (-9576.08, -20664.99),
        (-9690.0, -18500.0),
    ]
    assert module.SparkflySwamp_ids == {"outpost_id": 638, "map_id": 558}


EXPECTED_BLESSING_STEPS = [
    ('bless', (-8950.0, -19843.0)),
    ('npc', (-4550.0, 15959.0)),
    ('npc', (10582.0, 24346.0)),
    ('npc', (8634.0, -11189.0)),
    ('npc', (12542.0, -22714.0)),
    ('npc', (-5244.0, -3222.0)),
    ('npc', (4770.0, 6679.0)),
]


def test_sparkflyswamp_blessings_use_the_steps_main_reads():
    spec = importlib.util.spec_from_file_location("sparkflyswamp_blessing_steps", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = []
    for entry in module.SparkflySwamp:
        items = entry.items() if isinstance(entry, dict) else entry
        steps.extend((key, value) for key, value in items if key in {"bless", "npc"})
    assert steps == EXPECTED_BLESSING_STEPS
