from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/EOTN_Tarnished_Coast/VerdantCascades.py"


def _load():
    spec = importlib.util.spec_from_file_location("verdant_cascades_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_verdant_geometry_and_map_metadata_are_frozen():
    module = _load()
    route_entries = [
        (key, value)
        for entry in module.VerdantCascades
        for key, value in entry.items()
        if key in {"path", "literal_path"}
    ]
    points = [point for _key, value in route_entries for point in value]
    assert len(module.VerdantCascades) == 156
    assert sum("path" in entry for entry in module.VerdantCascades) == 129
    assert sum("literal_path" in entry for entry in module.VerdantCascades) == 19
    assert len(points) == 237
    assert hashlib.sha256(json.dumps(route_entries, separators=(",", ":")).encode()).hexdigest() == "d5959312e2eea7cc9337fc87847124e31332d3f8a6f00b5fb27f19cdc1723874"
    assert hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest() == "2f04e2f6a702f571f83dec8dacc0960cdaf479b2fbc9823e0613e5e4d558ca7a"
    assert module.VerdantCascades_outpost_path == [(-22340, 10813), (-22785, 6107)]
    assert module.VerdantCascades_ids == {"outpost_id": 639, "map_id": 566}


EXPECTED_BLESSING_STEPS = [
    ('bless', (-20294.0, 6576.0)),
    ('npc', (-17292.0, -8270.0)),
    ('npc', (-700.0, -7661.0)),
    ('npc', (-7420.0, 14680.0)),
    ('npc', (2186.0, 7178.0)),
    ('npc', (23325.0, -9221.0)),
    ('npc', (12581.0, 3435.0)),
    ('npc', (25132.0, 11062.0)),
]


def test_verdantcascades_blessings_use_the_steps_main_reads():
    spec = importlib.util.spec_from_file_location("verdantcascades_blessing_steps", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = []
    for entry in module.VerdantCascades:
        items = entry.items() if isinstance(entry, dict) else entry
        steps.extend((key, value) for key, value in items if key in {"bless", "npc"})
    assert steps == EXPECTED_BLESSING_STEPS
