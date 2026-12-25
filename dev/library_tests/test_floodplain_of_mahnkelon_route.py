from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/NF_Kourna/TheFloodplainOfMahnkelon.py"


def _load():
    spec = importlib.util.spec_from_file_location("floodplain_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_floodplain_geometry_outpost_route_and_metadata_are_frozen():
    module = _load()
    route_entries = [
        (key, value)
        for entry in module.TheFloodplainOfMahnkelon
        for key, value in entry.items()
        if key in {"path", "literal_path"}
    ]
    points = [point for _key, value in route_entries for point in value]
    assert len(module.TheFloodplainOfMahnkelon) == 4
    assert len(points) == 82
    assert hashlib.sha256(json.dumps(route_entries, separators=(",", ":")).encode()).hexdigest() == "3f5beb854fd0c9b1b37ea645fbdd2826a961a593858cfea218f1d79d80a6a6ea"
    assert hashlib.sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest() == "f04b009e4f8c92fb4218f334f97df28704ee433da86faebe6131cb4d75f10084"
    assert module.TheFloodplainOfMahnkelon_outpost_path == [
        (206.72, 1511.54), (71.34, 1852.07), (482.83, 2143.01),
        (897.72, 2429.09), (1303.28, 2728.32), (1723.19, 3006.65),
        (2151.2, 3272.78), (2621.13, 3445.44), (3124.82, 3431.84),
        (3620.55, 3343.87), (4019.08, 3652.56), (4368.92, 4016.34),
        (4522.98, 4181.55), (4800, 4600),
    ]
    assert module.TheFloodplainOfMahnkelon_ids == {"outpost_id": 424, "map_id": 384}


EXPECTED_BLESSING_STEPS = [
    ('bless', (-19169.0, -13401.0)),
    ('bless', (-5874.0, -11335.0)),
    ('bless', (13428.0, 1475.0)),
    ('bless', (-647.0, 11744.0)),
]


def test_thefloodplainofmahnkelon_blessings_use_the_steps_main_reads():
    spec = importlib.util.spec_from_file_location("thefloodplainofmahnkelon_blessing_steps", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = []
    for entry in module.TheFloodplainOfMahnkelon:
        items = entry.items() if isinstance(entry, dict) else entry
        steps.extend((key, value) for key, value in items if key in {"bless", "npc"})
    assert steps == EXPECTED_BLESSING_STEPS
