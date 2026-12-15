from hud_v2.frames import downsample, frame_stats


def test_frame_stats_low1_is_fps_of_slowest_percent():
    times = [16.67] * 99 + [50.0]
    stats = frame_stats(times)
    assert round(stats["fps"]) == 59
    assert round(stats["low1"]) == 20
    assert stats["frametime_ms"] == 50.0


def test_frame_stats_low1_uses_at_least_one_frame():
    stats = frame_stats([10.0, 20.0, 40.0])
    assert round(stats["low1"]) == 25


def test_frame_stats_empty_is_all_none():
    assert frame_stats([]) == {"fps": None, "low1": None, "frametime_ms": None}


def test_frame_stats_ignores_non_positive_times():
    assert frame_stats([0.0, -1.0]) == {"fps": None, "low1": None, "frametime_ms": None}


def test_downsample_keeps_spike():
    values = [16.0] * 300 + [50.0] + [16.0] * 300
    result = downsample(values, 60)
    assert len(result) == 60
    assert 50.0 in result


def test_downsample_short_series_unchanged():
    assert downsample([1.0, 2.0], 60) == [1.0, 2.0]
