import json
import pathlib

import pytest

from hud_v2.model import DEFAULTS, normalize_settings
from hud_v2.store import HudV2Store

FIXTURES = pathlib.Path(__file__).resolve().parent.parent / "shared" / "contracts" / "hud" / "fixtures"
CASES = json.loads((FIXTURES / "normalization-cases.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_normalization_cases(case):
    expected = DEFAULTS if case["expect"] == "defaults" else case["expect"]
    assert normalize_settings(case["input"]) == expected


def test_normalizing_is_idempotent():
    for case in CASES:
        once = normalize_settings(case["input"])
        assert normalize_settings(once) == once


def test_piece_and_layout_counts_are_capped():
    pieces = [{"id": f"p{i}", "kind": "text", "text": "x", "shape": "text", "x": 0, "y": 0} for i in range(80)]
    layouts = {f"l{i}": {"id": f"l{i}", "name": "x", "mode": "free", "pieces": pieces} for i in range(50)}
    result = normalize_settings({"version": 1, "layouts": layouts})
    assert len(result["layouts"]) == 30
    assert all(len(layout["pieces"]) == 40 for layout in result["layouts"].values())


def test_missing_file_loads_defaults(tmp_path):
    assert HudV2Store(str(tmp_path / "hud_v2.json")).load() == DEFAULTS


def test_save_round_trips_normalized(tmp_path):
    store = HudV2Store(str(tmp_path / "hud_v2.json"))
    saved = store.save({"version": 1, "enabled": True, "mode": "v2", "rateHz": 3, "active": "gallery:arcade"})
    assert saved["rateHz"] == 3 and saved["enabled"] is True
    assert store.load() == saved


def test_corrupt_file_keeps_a_copy_and_loads_defaults(tmp_path):
    path = tmp_path / "hud_v2.json"
    path.write_text("{broken")
    assert HudV2Store(str(path)).load() == DEFAULTS
    assert (tmp_path / "hud_v2.json.bad").read_text() == "{broken"


def test_future_version_keeps_a_copy(tmp_path):
    path = tmp_path / "hud_v2.json"
    path.write_text(json.dumps({"version": 7}))
    assert HudV2Store(str(path)).load() == DEFAULTS
    assert (tmp_path / "hud_v2.json.bad").exists()
