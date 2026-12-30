import signal
import types

import pytest

import steam_ui_runaway
from steam_ui_runaway import RunawayDetector, _main_process, restart_interface
from test_tdp_seed import make_plugin  # noqa: F401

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
    detector = detector or RunawayDetector(lambda: False, lambda: (12, "77"))
    return [row[0] for row in rows if detector.observe(_sample(*row, **kwargs))]


@pytest.mark.parametrize("rows, at", [
    (APEX_STELLAR_BLADE, 40), (APEX_PAPER_MARIO, 40), (APEX_SEKIRO, 51), (LEGION_WAYDROID, 71),
])
@pytest.mark.report(1391, 1956)
def test_every_reported_runaway_is_caught_before_the_power_was_cut(rows, at):
    assert _fires(rows) == [at]


def test_the_interface_without_a_game_or_with_steady_memory_is_left_alone():
    assert _fires(APEX_STELLAR_BLADE, game=None) == []
    assert _fires([(t, 1600, 350) for t in range(0, 200, 10)]) == []
    assert _fires([(t, 1600 + t * 10, 90) for t in range(0, 200, 10)]) == []


@pytest.mark.parametrize("rows", [
    [(0, 500, 205), (10, 500, 205), (20, 1100, 205), (30, 1100, 205), (40, 1110, 205), (50, 1120, 205), (60, 1130, 205)],
    [(0, 500, 205), (10, 1100, 205), (20, 1100, 205), (30, 1100, 205)],
])
def test_one_jump_in_memory_is_not_a_runaway(rows):
    assert _fires(rows) == []


def test_a_jump_inside_a_steady_climb_does_not_hide_it():
    # The report's own samples: most of the growth came in a single step.
    rows = [(0, 1492, 4.5), (10, 1828, 228.1), (20, 2380, 322.9), (30, 2468, 319.9)]
    assert _fires(rows, RunawayDetector(lambda: True)) == [30]


def test_another_game_or_another_interface_process_starts_over():
    rows = APEX_PAPER_MARIO[2:]
    detector = RunawayDetector(lambda: False)
    assert _fires(rows[:2], detector, game="1") == _fires(rows[2:], detector, game="2") == []
    process = iter([(12, "77"), (12, "77"), (12, "99")])
    assert _fires(rows, RunawayDetector(lambda: False, lambda: next(process))) == []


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


def _signals(monkeypatch, on_signal=lambda pid, sig: None):
    """Records what is sent by number, as on a system without pidfd."""
    sent = []

    def kill(pid, sig):
        sent.append((pid, sig))
        on_signal(pid, sig)

    monkeypatch.setattr(steam_ui_runaway, "_pidfd", lambda _pid: None)
    monkeypatch.setattr(steam_ui_runaway.os, "kill", kill)
    return sent


def _reuse(main):
    text = (main / "stat").read_text()
    (main / "stat").write_text(text.replace(" 77 0", " 99 0"))


def test_only_the_interface_process_is_signalled(tmp_path, monkeypatch):
    _process(tmp_path, 10, "steam", [b"steam"])
    _process(tmp_path, 11, "steamwebhelper", [b"steamwebhelper", b"--type=zygote"])
    main = _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper", b"-lang=es_ES"])
    sent = _signals(monkeypatch, lambda *_: (main / "stat").unlink())
    assert restart_interface(_main_process(str(tmp_path)), str(tmp_path), sleep=lambda _s: None) == "ended"
    assert sent == [(12, signal.SIGTERM)]


def test_an_interface_that_ignores_the_request_is_killed(tmp_path, monkeypatch):
    _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper"])
    sent = _signals(monkeypatch)
    assert restart_interface(_main_process(str(tmp_path)), str(tmp_path), sleep=lambda _s: None) == "killed"
    assert sent == [(12, signal.SIGTERM), (12, signal.SIGKILL)]


@pytest.mark.parametrize("wait", [1, 10])
def test_a_process_that_takes_over_the_number_is_never_signalled(tmp_path, monkeypatch, wait):
    main = _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper"])
    sent, waits = _signals(monkeypatch), []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == wait:
            _reuse(main)

    assert restart_interface(_main_process(str(tmp_path)), str(tmp_path), sleep=sleep) == "ended"
    assert sent == [(12, signal.SIGTERM)]


def test_signals_go_through_a_pidfd_opened_on_the_same_process(tmp_path, monkeypatch):
    main = _process(tmp_path, 12, "steamwebhelper", [b"./steamwebhelper"])
    by_number, sent, closed = _signals(monkeypatch), [], []
    monkeypatch.setattr(steam_ui_runaway, "_pidfd", lambda pid: 1000 + pid)
    monkeypatch.setattr(steam_ui_runaway.signal, "pidfd_send_signal", lambda *args: sent.append(args), raising=False)
    monkeypatch.setattr(steam_ui_runaway.os, "close", closed.append)
    assert restart_interface(_main_process(str(tmp_path)), str(tmp_path), sleep=lambda _s: None) == "killed"
    assert sent == [(1012, signal.SIGTERM), (1012, signal.SIGKILL)]
    assert closed == [1012] and by_number == []

    sent.clear()
    monkeypatch.setattr(steam_ui_runaway, "_pidfd", lambda pid: _reuse(main) or 1000 + pid)
    assert restart_interface(_main_process(str(tmp_path)), str(tmp_path), sleep=lambda _s: None) == "ended"
    assert sent == []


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


def test_an_interface_that_already_restarted_by_itself_is_left_alone(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    plugin, _ = make_plugin({})
    _process(tmp_path, 12, "steamwebhelper", [b"steamwebhelper"])
    sent = _signals(monkeypatch)
    find, restart = steam_ui_runaway._main_process, steam_ui_runaway.restart_interface
    monkeypatch.setattr(steam_ui_runaway, "_main_process", lambda *_: find(str(tmp_path)))
    monkeypatch.setattr(steam_ui_runaway, "game_has_window", lambda: True)
    monkeypatch.setattr(
        steam_ui_runaway, "restart_interface", lambda *process: restart(*process, str(tmp_path), sleep=lambda _: None),
    )
    noted = []

    class Diary:
        def write(self, _level, _topic, event, **_detail):
            noted.append(event)
            if event == "runaway":
                (tmp_path / "proc/12/comm").write_text("gone")
                _process(tmp_path, 13, "steamwebhelper", [b"steamwebhelper"], born="101")

    observe = plugin._watch_steam_interface(Diary())
    for at, memory in ((0, 500), (10, 850), (20, 1200)):
        observe(_sample(at, memory, 225))
    assert noted == ["runaway", "restarted"]
    assert sent == []
