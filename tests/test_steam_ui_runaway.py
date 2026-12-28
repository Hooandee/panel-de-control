import signal
import types

import pytest

import steam_ui_runaway
from steam_ui_runaway import RunawayDetector, restart_interface

# (seconds, steamwebhelper MB, CPU %) as the reports recorded them up to the forced power-off.
APEX_STELLAR_BLADE = [(0, 1326, 1.8), (10, 1577, 126.1), (20, 1996, 366), (30, 2405, 352.8), (40, 2756, 356.6), (50, 3112, 357)]
APEX_PAPER_MARIO = [(0, 1393, 8.9), (10, 1711, 133), (20, 2642, 341.7), (30, 3112, 341.7), (40, 3604, 343.5)]
APEX_SEKIRO = [(0, 4926, 235.7), (11, 5090, 235.4), (21, 5207, 234.9), (31, 5292, 235.6), (41, 5395, 234.7), (51, 5642, 231.1)]
LEGION_WAYDROID = [(0, 1462, 2.4), (10, 1577, 120.7), (20, 1633, 366.9), (30, 1727, 362.8), (40, 1833, 361), (50, 1951, 361.7),
                   (60, 2062, 361.3), (71, 2104, 366.2)]


def _sample(t, rss, cpu, game="ns:sekiro"):
    return {"t": 1000.0 + t, "ctx": {"game": game}, "proc": {"steamwebhelper": {"n": 8, "rss_mb": rss}},
            "process_cpu": {"known_cpu_pct": {"steamwebhelper": cpu}}}


def _fires(rows, detector=None, **kwargs):
    detector = detector or RunawayDetector(lambda: False)
    return [row[0] for row in rows if detector.observe(_sample(*row, **kwargs))]


@pytest.mark.parametrize("rows, at", [
    (APEX_STELLAR_BLADE, 40), (APEX_PAPER_MARIO, 40), (APEX_SEKIRO, 51), (LEGION_WAYDROID, 71),
])
def test_every_reported_runaway_is_caught_before_the_power_was_cut(rows, at):
    assert _fires(rows) == [at]


def test_the_interface_without_a_game_or_with_steady_memory_is_left_alone():
    assert _fires(APEX_STELLAR_BLADE, game=None) == []
    assert _fires([(t, 1600, 350) for t in range(0, 200, 10)]) == []
    assert _fires([(t, 1600 + t * 10, 90) for t in range(0, 200, 10)]) == []


def test_a_suspend_between_samples_does_not_count_as_growth():
    assert _fires([(0, 1500, 300), (10, 1600, 300), (4000, 2600, 300), (4010, 2650, 300)]) == []


def test_it_does_not_restart_the_interface_again_right_away_nor_for_ever():
    detector = RunawayDetector(lambda: False)
    rows = [(t, 1500 + t * 40, 340) for t in range(0, 6000, 10)]
    fired = _fires(rows, detector)
    assert len(fired) == 3
    assert min(b - a for a, b in zip(fired, fired[1:])) >= 600


def _process(root, pid, name, args, born="77"):
    entry = root / "proc" / str(pid)
    entry.mkdir(parents=True)
    (entry / "comm").write_text(f"{name}\n")
    (entry / "cmdline").write_bytes(b"\0".join(args) + b"\0")
    (entry / "stat").write_text(f"{pid} ({name}) S " + " ".join(["0"] * 18 + [born]) + " 0\n")
    return entry


def test_only_the_interface_process_is_signalled(tmp_path):
    _process(tmp_path, 10, "steam", [b"steam"])
    _process(tmp_path, 11, "steamwebhelper", [b"steamwebhelper", b"--type=zygote"])
    main = _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper", b"-lang=es_ES"])
    sent = []

    def kill(pid, sig):
        sent.append((pid, sig))
        (main / "stat").unlink()

    assert restart_interface(str(tmp_path), kill=kill, sleep=lambda _s: None) == "ended"
    assert sent == [(12, signal.SIGTERM)]


def test_an_interface_that_ignores_the_request_is_killed_and_a_reused_pid_is_not(tmp_path):
    main = _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper"])
    sent = []
    assert restart_interface(str(tmp_path), kill=lambda *a: sent.append(a), sleep=lambda _s: None) == "killed"
    assert sent == [(12, signal.SIGTERM), (12, signal.SIGKILL)]

    def reuse(pid, sig):
        sent.append((pid, sig))
        text = (main / "stat").read_text()
        (main / "stat").write_text(text.replace(" 77 0", " 99 0"))

    sent.clear()
    assert restart_interface(str(tmp_path), kill=reuse, sleep=lambda _s: None) == "ended"
    assert sent == [(12, signal.SIGTERM)]


HEAVY_VIDEO = [(t, 1200 + t * 4.5, 230) for t in range(0, 300, 10)]
HEAVY_PAGE = [(t, 1200 + t * 10, 230) for t in range(0, 300, 10)]


@pytest.mark.parametrize("rows, window, caught", [
    (HEAVY_VIDEO, True, False), (HEAVY_VIDEO, False, False), (HEAVY_VIDEO, None, False), (APEX_PAPER_MARIO, True, True),
    (HEAVY_PAGE, True, False), (HEAVY_PAGE, None, False), (HEAVY_PAGE, False, True),
])
def test_a_game_still_on_screen_needs_the_pace_of_the_reports(rows, window, caught):
    assert bool(_fires(rows, RunawayDetector(lambda: window))) is caught


@pytest.mark.parametrize("answer, expected", [
    ("GAMESCOPE_FOCUSABLE_APPS(CARDINAL) = 769", False),
    ("GAMESCOPE_FOCUSABLE_APPS(CARDINAL) = 769, 814380", True),
    ("GAMESCOPE_FOCUSABLE_APPS:  not found.", None),
])
def test_the_games_window_is_read_from_gamescope(monkeypatch, answer, expected):
    monkeypatch.setattr(steam_ui_runaway, "find_session", lambda: None)
    monkeypatch.setattr(steam_ui_runaway, "x11_displays", lambda: [":0"])
    monkeypatch.setattr(steam_ui_runaway, "session_command", lambda _session, args: (args, {}, {}))
    monkeypatch.setattr(steam_ui_runaway.subprocess, "run", lambda *_a, **_k: types.SimpleNamespace(stdout=answer))
    assert steam_ui_runaway.game_has_window() is expected
