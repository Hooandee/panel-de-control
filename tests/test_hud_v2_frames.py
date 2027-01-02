import json
from pathlib import Path

import pytest

from hud_v2.frames import downsample, frame_stats

_FIXTURE = Path(__file__).resolve().parents[1] / "shared/contracts/hud/fixtures/frame-cases.json"
_CASES = json.loads(_FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", _CASES, ids=lambda case: case["name"])
def test_frame_contract(case):
    times = [value for value, repeat in case["times"] for _ in range(repeat)]
    stats = frame_stats(times)
    for field, expected in case["stats"].items():
        assert stats[field] == (None if expected is None else pytest.approx(expected))
    assert downsample(times, case["limit"]) == case["downsample"]


def test_downsample_keeps_spike():
    values = [16.0] * 300 + [50.0] + [16.0] * 300
    result = downsample(values, 60)
    assert len(result) == 60
    assert 50.0 in result
