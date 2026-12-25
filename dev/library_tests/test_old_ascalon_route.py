from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "apps/py4gw/widgets/endgame/vanquishing/_shared/routes/Proph_Ascalon/OldAscalon.py"
ROUTE_DIGEST = "6c81614dda067bcdb81f2f4ff30744954eb6115e5db7c46bdae4905de7467c02"
CAPTURE_IDS = (
    "ROUTE-20261204-160707-599",
    "ROUTE-20261204-235005-754",
    "ROUTE-20261204-235543-344",
    "ROUTE-20261204-181753-122",
    "ROUTE-20261205-003559-890",
    "ROUTE-20261204-185342-140",
)
LITERAL_DIGESTS = (
    "d586c6175dfdd13ec718ed9bcf116f052e5a3030fb55edcf5a7fbe0797cd9346",
    "7d6b9f06784d6aec0f9ab6525a637c05cd4a679ba802bb97dd3afda0ebc3aa46",
    "284e05bff58a5a80d6d0bda087c6dcec703ff7b2a22431ba66dd3bb80b6339aa",
    "5d135b69d7e2de187e481e9096a19702c19b9aea1b9a304b0f35cd74bb8a5c92",
    "98701091dbcc39c7c20a5ec110d88cc197e540d22ebbd41d8ec8976615ecace1",
    "b767cf0cd64648b7bcc10324f91f6f59fbe8356561c744979362e9206c8e214a",
)


def _load():
    spec = importlib.util.spec_from_file_location("old_ascalon_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _digest(points):
    payload = json.dumps(points, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _flatten(route):
    return [point for segment in route for points in segment.values() for point in points]


def test_old_ascalon_preserves_the_installed_route_geometry():
    module = _load()
    points = _flatten(module.OldAscalon)

    assert len(points) == 185
    assert _digest(points) == ROUTE_DIGEST
    assert module.OldAscalon_outpost_path == [
        (1126, 1876),
        (520, 1900),
        (-300, 1900),
        (-426, 1874),
    ]
    assert module.OldAscalon_ids == {"outpost_id": 81, "map_id": 33}


def test_old_ascalon_uses_literal_movement_only_for_named_captures():
    module = _load()
    keys = [next(iter(segment)) for segment in module.OldAscalon]
    literals = [segment["literal_path"] for segment in module.OldAscalon if "literal_path" in segment]

    assert keys == [
        "path",
        "literal_path",
        "path",
        "literal_path",
        "path",
        "literal_path",
        "path",
        "literal_path",
        "path",
        "literal_path",
        "path",
        "literal_path",
        "path",
    ]
    assert [len(points) for points in literals] == [5, 4, 4, 9, 33, 27]
    assert tuple(_digest(points) for points in literals) == LITERAL_DIGESTS

    flattened = _flatten(module.OldAscalon)
    for superseded in (
        (7016, 10481),
        (-6031, 5872),
        (-20313, 16562),
        (-18666, -3264),
    ):
        assert superseded not in flattened


def test_old_ascalon_preserves_the_two_forward_reverse_patrols():
    module = _load()
    addendum_3 = module.OldAscalon[9]["literal_path"]
    addendum_2 = module.OldAscalon[11]["literal_path"]

    assert addendum_3[17:] == list(reversed(addendum_3[:16]))
    assert addendum_2[14:] == list(reversed(addendum_2[:13]))
    assert module.OldAscalon[8]["path"][-1] == (659, -5564)
    assert module.OldAscalon[10]["path"][0] == (-956, -8542)
    assert module.OldAscalon[10]["path"][-1] == (1161, -8850)
    assert module.OldAscalon[12]["path"][0] == (2898, -5411)


def test_old_ascalon_records_provenance_and_excludes_embark_beach():
    module = _load()
    source = ROUTE.read_text(encoding="utf-8")
    points = _flatten(module.OldAscalon)

    for capture_id in CAPTURE_IDS:
        assert capture_id in source
    assert (-1089.25, 13.8) not in points
    assert (-1623.72, 62.98) not in points
    assert "continuous_path" not in source
    assert "captured_at" not in source
    assert "started_at" not in source
    assert "completed_at" not in source
    assert "interaction_catalog" not in source
