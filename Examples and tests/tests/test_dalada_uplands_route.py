from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "Sources/aC_Scripts/PyQuishAI_maps/EOTN_Charr_Homelands/Dalada_Uplands.py"

EXPECTED_BLESSINGS = [
    (-14971.0, 11013.0),
    (-17566.0, 469.0),
    (14918.0, -18156.0),
    (8655.0, -3971.0),
    (-2641.0, 449.0),
    (-3954.0, -11426.0),
    (5884.0, 11749.0),
]


def _load_route():
    spec = importlib.util.spec_from_file_location("dalada_route", ROUTE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_dalada_blessings_use_the_bless_step_main_reads():
    entries = _load_route().Dalada_Uplands
    assert all(set(entry) == {"bless", "path"} for entry in entries)
    assert [entry["bless"] for entry in entries] == EXPECTED_BLESSINGS


def test_dalada_preserves_installed_sweep_partitioning():
    module = _load_route()
    path_lengths = [len(entry["path"]) for entry in module.Dalada_Uplands]
    assert path_lengths == [8, 10, 8, 49, 15, 15, 2]
    assert module.Dalada_Uplands[0]["path"][0] == (-14350.5, 12790.6)
    assert module.Dalada_Uplands[-1]["path"][-1] == (1772.7, 13212.8)

