import asyncio
import signal
import sys

import pytest

from game_freeze import BREATH_EVERY_S, BREATH_S, HOLD_MAX_MS, MAX_MS, QUIT_S, GameFreezer, available_memory, game_processes
from test_game_force_close import FakeProc
from test_tdp_guard_rpc import plugin  # noqa: F401


@pytest.fixture
def proc(tmp_path):
    fake = FakeProc(tmp_path)
    fake.add(1, 0, "systemd", uid=0)
    fake.add(100, 1, "gamescope-wl")
    fake.add(200, 100, "steam")
    fake.add(210, 200, "steamwebhelper")
    fake.add(300, 200, "reaper", ["/home/deck/.steam/ubuntu12_32/reaper", "SteamLaunch", "AppId=292030", "--", "proton", "witcher3.exe"])
    fake.add(310, 300, "pv-adverb")
    fake.add(320, 310, "wineserver")
    fake.add(330, 310, "MainThread", ["witcher3.exe"])
    fake.add(400, 200, "reaper", ["reaper", "SteamLaunch", "AppId=730", "--", "cs2"])
    fake.add(410, 400, "cs2")
    return fake


class Harness:
    def __init__(self, proc, ledger=None):
        self.proc = proc
        self.signals = []
        self.timers = []
        self.cancelled = []
        self.events = []
        self.freezer = GameFreezer(
            schedule=lambda delay, run: self.timers.append((delay, run)) or len(self.timers),
            cancel=self.cancelled.append,
            kill=lambda pid, sig: self.signals.append((pid, sig)),
            proc_root=proc.root,
            on_change=lambda event, fields: self.events.append((event, fields)),
            ledger=ledger,
        )


def test_freezes_only_that_games_tree_and_never_its_reaper_or_steam(proc):
    assert [process.pid for process in game_processes(292030, proc.root)] == [310, 320, 330]
    assert game_processes(99, proc.root) == []


def test_pause_stops_the_game_and_always_schedules_a_thaw(proc):
    h = Harness(proc)
    assert h.freezer.pause(292030, 600) is True
    assert h.signals == [(310, signal.SIGSTOP), (320, signal.SIGSTOP), (330, signal.SIGSTOP)]
    delay, run = h.timers[0]
    assert delay == 0.6
    run()
    assert sorted(h.signals[3:]) == [(310, signal.SIGCONT), (320, signal.SIGCONT), (330, signal.SIGCONT)]
    assert h.freezer.frozen is False
    assert [event for event, _ in h.events] == ["freeze", "thaw"]


def test_a_renewal_only_moves_the_deadline(proc):
    h = Harness(proc)
    h.freezer.pause(292030, 1000)
    h.freezer.pause(292030, 1000)
    assert len([s for s in h.signals if s[1] == signal.SIGSTOP]) == 3
    assert h.cancelled == [1]  # the menu's own deadline; the second timer is the breath
    assert [event for event, _ in h.events] == ["freeze"]


def _breath(h, delay):
    return next(run for when, run in reversed(h.timers) if when == delay)


def test_a_frozen_game_breathes_before_an_engine_watchdog_gives_up(proc):
    h = Harness(proc)
    h.freezer.hold([292030], 8000)
    _breath(h, BREATH_EVERY_S)()
    assert sorted(h.signals[-3:]) == [(310, signal.SIGCONT), (320, signal.SIGCONT), (330, signal.SIGCONT)]
    _breath(h, BREATH_S)()
    assert sorted(h.signals[-3:]) == [(310, signal.SIGSTOP), (320, signal.SIGSTOP), (330, signal.SIGSTOP)]
    assert BREATH_EVERY_S * 2 < 30
    assert [event for event, _ in h.events] == ["freeze"]


def test_a_game_thawed_mid_breath_stays_awake(proc):
    h = Harness(proc)
    h.freezer.hold([292030, 730], 8000)
    _breath(h, BREATH_EVERY_S)()
    h.freezer.release(730)
    _breath(h, BREATH_S)()
    assert [sig for pid, sig in h.signals if pid == 410][-1] == signal.SIGCONT
    assert [sig for pid, sig in h.signals if pid == 330][-1] == signal.SIGSTOP


def test_the_breath_ends_with_the_last_frozen_game(proc):
    h = Harness(proc)
    h.freezer.hold([292030], 8000)
    h.freezer.release_all()
    assert 1 in h.cancelled


def test_a_freeze_never_outlasts_the_cap(proc):
    h = Harness(proc)
    h.freezer.pause(292030, 60_000)
    assert h.timers[0][0] == MAX_MS / 1000


def test_another_game_thaws_the_first(proc):
    h = Harness(proc)
    h.freezer.pause(292030, 1000)
    h.freezer.pause(730, 1000)
    assert (410, signal.SIGSTOP) in h.signals
    assert all((pid, signal.SIGCONT) in h.signals for pid in (310, 320, 330))


def test_a_pid_reused_meanwhile_is_not_woken(proc):
    h = Harness(proc)
    h.freezer.pause(292030, 1000)
    proc.remove(330)
    proc.add(330, 1, "someone-else", start=999999)
    h.freezer.resume()
    assert (330, signal.SIGCONT) not in h.signals
    assert (320, signal.SIGCONT) in h.signals


def test_shortcut_ids_and_bad_input(proc):
    h = Harness(proc)
    assert h.freezer.pause(str(292030 << 32), 500) is True
    h.freezer.resume()
    for appid, ms in ((0, 500), ("x", 500), (292030, True), (292030, "500")):
        assert h.freezer.pause(appid, ms) is False


def test_nothing_to_freeze_reports_false_and_leaves_no_timer(proc):
    h = Harness(proc)
    assert h.freezer.pause(99, 500) is False
    assert h.freezer.hold([99], 500) == []
    assert h.cancelled == [1, 2] and len(h.timers) == 2
    h.freezer.resume()
    assert h.events == []



def test_arm_handhelds_are_not_frozen_until_validated(plugin, monkeypatch):  # noqa: F811
    main = sys.modules["main"]
    monkeypatch.setattr(main.device_tree, "is_arm", lambda: True)
    monkeypatch.setattr(main.game_freeze.GameFreezer, "pause", lambda *_: pytest.fail("froze on ARM"))
    monkeypatch.setattr(main.game_freeze.GameFreezer, "hold", lambda *_: pytest.fail("froze on ARM"))
    plugin._freeze_on_arm = None
    assert asyncio.run(plugin.pause_theme_game(292030, 1000)) is False
    assert asyncio.run(plugin.hold_theme_games([292030], 1000)) == {"supported": False, "frozen": [], "memory": None}


def sent(harness, sig):
    return sorted(pid for pid, value in harness.signals if value == sig)


def test_leaving_a_menu_never_wakes_a_game_held_in_the_background(proc):
    h = Harness(proc)
    assert h.freezer.hold(["292030"], 8000) == [292030]
    assert h.freezer.pause(730, 1000) is True
    h.freezer.resume()
    assert sent(h, signal.SIGCONT) == [410]
    assert h.freezer.frozen


def test_switching_wakes_the_game_in_front_and_freezes_the_one_left(proc):
    h = Harness(proc)
    h.freezer.hold([292030], 8000)
    h.signals.clear()
    assert h.freezer.hold([730], 8000) == [730]
    assert sent(h, signal.SIGCONT) == [310, 320, 330]
    assert sent(h, signal.SIGSTOP) == [410]


def test_a_game_both_paused_and_held_wakes_only_when_neither_wants_it(proc):
    h = Harness(proc)
    h.freezer.pause(730, 1000)
    h.freezer.hold([730], 8000)
    h.freezer.resume()
    assert sent(h, signal.SIGCONT) == []
    h.freezer.hold([], 1)
    assert sent(h, signal.SIGCONT) == [410]


def test_a_hold_nobody_renews_ends_by_itself(proc):
    h = Harness(proc)
    h.freezer.hold([292030, 730], 10**9)
    delay, run = h.timers[0]
    assert delay == HOLD_MAX_MS / 1000
    run()
    assert sent(h, signal.SIGCONT) == [310, 320, 330, 410]


def test_a_game_closed_while_held_is_forgotten_and_its_next_run_is_frozen_again(proc):
    h = Harness(proc)
    h.freezer.hold([730], 8000)
    proc.remove(410)
    assert h.freezer.hold([730], 8000) == []
    proc.add(420, 400, "cs2")
    assert h.freezer.hold([730], 8000) == [730]
    assert sent(h, signal.SIGSTOP) == [410, 420]


def test_the_next_start_wakes_what_a_dead_panel_left_frozen(proc, tmp_path):
    ledger = tmp_path / "frozen.json"
    Harness(proc, ledger).freezer.hold([292030], 8000)
    proc.remove(310)
    proc.remove(330)
    proc.add(310, 300, "pv-adverb", state="T")
    proc.add(330, 310, "someone-else", start=999, state="T")
    after = Harness(proc, ledger)
    assert after.freezer.recover() == 1
    assert after.signals == [(310, signal.SIGCONT), (320, signal.SIGCONT)]
    assert not ledger.exists()


@pytest.mark.parametrize("wake", ["release", "breath", "restart"])
def test_a_process_whose_main_thread_ended_is_woken_too(proc, tmp_path, wake):
    ledger = tmp_path / "frozen.json"
    proc.remove(330)
    proc.add(330, 310, "MainThread", state="Z")
    h = Harness(proc, ledger)
    h.freezer.hold([292030], 8000)
    assert (330, signal.SIGSTOP) in h.signals
    if wake == "release":
        h.freezer.shut()
    elif wake == "breath":
        _breath(h, BREATH_EVERY_S)()
    else:
        h = Harness(proc, ledger)
        h.freezer.recover()
    assert (330, signal.SIGCONT) in h.signals


def test_a_failure_halfway_leaves_nothing_frozen_without_an_end(proc):
    h = Harness(proc)
    find = h.freezer._find
    h.freezer._find = lambda appid, *rest: find(appid, *rest) if appid == 292030 else pytest.fail("unreadable")
    with pytest.raises(pytest.fail.Exception):
        h.freezer.hold([292030, 730], 8000)
    delay, run = h.timers[0]
    assert delay == 8
    run()
    assert sent(h, signal.SIGCONT) == [310, 320, 330]


def test_shutting_down_wakes_the_games_before_anything_that_can_fail(plugin, proc, monkeypatch):  # noqa: F811
    h = Harness(proc)
    h.freezer.hold([730], 8000)
    plugin._freezer = h.freezer
    monkeypatch.setattr(plugin, "_stop_pulse", lambda: pytest.fail("stuck"))
    with pytest.raises(pytest.fail.Exception):
        plugin._shutdown_hardware("uninstall")
    assert sent(h, signal.SIGCONT) == [410]


def test_memory_reads_what_linux_can_still_hand_out(tmp_path):
    info = tmp_path / "meminfo"
    info.write_text("MemTotal:       16040960 kB\nMemFree: 1 kB\nMemAvailable:    6774784 kB\n")
    assert available_memory(info) == {"available": 6616, "total": 15665}
    assert available_memory(tmp_path / "missing") is None


def test_nothing_freezes_after_the_panel_shuts(proc):
    h = Harness(proc)
    h.freezer.hold([292030], 8000)
    h.freezer.shut()
    h.signals.clear()
    assert h.freezer.hold([292030], 8000) == []
    assert h.freezer.pause(730, 1000) is False
    assert h.signals == []


def test_a_process_born_during_a_breath_is_frozen_too(proc, tmp_path):
    ledger = tmp_path / "frozen.json"
    h = Harness(proc, ledger)
    h.freezer.hold([730], 8000)
    _breath(h, BREATH_EVERY_S)()
    proc.add(420, 410, "cs2-game")
    _breath(h, BREATH_S)()
    assert (420, signal.SIGSTOP) in h.signals
    assert "420" in ledger.read_text()
    h.freezer.release(730)
    assert (420, signal.SIGCONT) in h.signals


def test_a_game_that_dies_frozen_leaves_no_timer_nor_record(proc, tmp_path):
    ledger = tmp_path / "frozen.json"
    h = Harness(proc, ledger)
    h.freezer.hold([730], 8000)
    proc.remove(410)
    _breath(h, BREATH_EVERY_S)()
    before = len(h.timers)
    _breath(h, BREATH_S)()
    assert len(h.timers) == before
    assert h.freezer.frozen is False
    assert not ledger.exists()


def test_a_game_being_closed_is_not_frozen_again_by_a_renewal(proc):
    h = Harness(proc)
    h.freezer.hold([292030, 730], 8000)
    with h.freezer.closing(730):
        assert h.freezer.hold([292030, 730], 8000) == [292030]
        assert h.freezer.pause(730, 1000) is False
        assert [sig for pid, sig in h.signals if pid == 410][-1] == signal.SIGCONT
    assert h.freezer.hold([292030, 730], 8000) == [292030, 730]


@pytest.mark.parametrize("ms", [float("nan"), float("inf")])
def test_a_freeze_without_an_end_is_refused(proc, ms):
    h = Harness(proc)
    assert h.freezer.hold([730], ms) == []
    assert h.freezer.pause(730, ms) is False
    assert h.signals == []


def test_a_paused_game_steam_asks_to_close_wakes_for_good_at_the_next_renewal(proc):
    h = Harness(proc)
    h.freezer.hold([292030, 730], 8000)
    status = proc.root / "410" / "status"
    status.write_text(status.read_text() + "SigPnd:\t0000000000000000\nShdPnd:\t0000000000004000\n")
    assert h.freezer.hold([292030, 730], 8000) == [292030]
    assert h.signals[-1] == (410, signal.SIGCONT)
    status.write_text(status.read_text().replace("4000", "0000"))  # awake, it is answering
    assert h.freezer.hold([292030, 730], 8000) == [292030]
    proc.remove(410)
    proc.add(420, 400, "cs2")
    assert h.freezer.hold([292030, 730], 8000) == [292030, 730]


def test_a_game_that_stays_open_after_being_asked_to_close_can_be_held_again(proc):
    h = Harness(proc)
    h.freezer.hold([730], 8000)
    status = proc.root / "410" / "status"
    text = status.read_text()
    status.write_text(text + "ShdPnd:\t0000000000004000\n")
    assert h.freezer.hold([730], 8000) == []
    status.write_text(text)
    assert h.freezer.hold([730], 8000) == []
    _breath(h, QUIT_S)()
    assert h.freezer.hold([730], 8000) == [730]


def test_a_breath_does_not_stop_again_a_game_asked_to_close(proc):
    h = Harness(proc)
    h.freezer.hold([730], 8000)
    status = proc.root / "410" / "status"
    status.write_text(status.read_text() + "ShdPnd:\t0000000000004000\n")
    _breath(h, BREATH_EVERY_S)()
    assert h.signals[-1] == (410, signal.SIGCONT) and not h.freezer.frozen
    assert [event for event, _ in h.events] == ["freeze", "thaw"]


def test_a_breath_reads_the_processes_once_however_many_games(proc, monkeypatch):
    import game_force_close
    h = Harness(proc)
    h.freezer.hold([292030, 730], 8000)
    _breath(h, BREATH_EVERY_S)()
    reads, table = [], game_force_close.process_table
    monkeypatch.setattr(game_force_close, "process_table", lambda root="/proc": reads.append(root) or table(root))
    game_force_close.process_table()  # another part of the plugin, on its own thread
    _breath(h, BREATH_S)()
    assert [str(root) for root in reads if str(root) != "/proc"] == [str(proc.root)]
