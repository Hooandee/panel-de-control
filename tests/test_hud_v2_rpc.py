import asyncio
import time
import types

from hud_v2.rpc import HudV2Rpc, StreamUnsupported
from hud_v2.sampler import HudSampler


class FakePerf:
    def frames_since(self, after):
        return None, []

    def diagnostics(self):
        return {"helper": False, "python": None}


class Host(HudV2Rpc):
    def __init__(self, tmp_path, sockets=True, emit=None):
        self._path = str(tmp_path / "hud_v2.json")
        self._gamescope_perf = FakePerf()
        self.reader_calls = 0
        self.emitted = []
        self._sockets = sockets
        self._emit = emit

    def _init(self):
        self.inits = getattr(self, "inits", 0) + 1

    def _hud_v2_store_path(self):
        return self._path

    def _gamescope_focus_app(self):
        return 7

    def _hud_v2_sensors(self, wanted):
        return {"cpu_temp": 55.0} if "cpu_temp" in wanted else {}

    def _hud_v2_has_gamescope(self):
        return self._sockets

    async def _apply_stats_reader(self):
        self.reader_calls += 1

    def _release_stats_readers_sync(self):
        self.released = getattr(self, "released", 0) + 1

    async def _hud_v2_emit(self, payload):
        if self._emit:
            await self._emit(payload)
        self.emitted.append(payload)


def run(coro):
    return asyncio.run(coro)


def test_shortcut_renews_from_disk_after_backend_restart(tmp_path, monkeypatch):
    monkeypatch.setattr("hud_v2.rpc.ShortcutWatch.start", lambda self: None)

    async def verify():
        await Host(tmp_path).set_hud_v2({"enabled": True, "mode": "v2", "shortcut": "F10"})
        restarted = Host(tmp_path)
        await restarted.hud_v2_shortcut(7)
        state = restarted._support_hud_v2_state()
        assert state["shortcutConfigured"] and state["shortcutDevices"] == 0
        await restarted.hud_v2_shortcut(None)
        assert restarted._support_hud_v2_state()["shortcutDevices"] is None

    run(verify())


def test_state_reports_settings_and_capabilities(tmp_path):
    state = run(Host(tmp_path).get_hud_v2_state())
    assert state["settings"]["active"] == "gallery:nitido"
    assert state["capabilities"]["cpu_temp"] is True
    assert state["capabilities"]["gpu_temp"] is False
    assert state["capabilities"]["fps"] is True and state["capabilities"]["clock"] is True


def test_without_gamescope_fps_has_no_capability(tmp_path):
    state = run(Host(tmp_path, sockets=False).get_hud_v2_state())
    assert state["capabilities"]["fps"] is False and state["fpsSource"] == "missing"


def test_save_returns_normalized(tmp_path):
    host = Host(tmp_path)
    saved = run(host.set_hud_v2({"version": 1, "enabled": True, "mode": "v2", "rateHz": 50}))
    assert saved["rateHz"] == 4 and saved["enabled"] is True
    assert run(host.get_hud_v2_state())["settings"] == saved


def test_watch_twice_runs_one_stream_and_stops(tmp_path):
    host = Host(tmp_path)

    async def scenario():
        await host.hud_v2_watch(True, ["fps", "cpu_temp", "warp"])
        first = host._hud_v2_task
        await host.hud_v2_watch(True, ["fps"])
        assert host._hud_v2_task is first
        await asyncio.sleep(0.05)
        await host.hud_v2_watch(False, [])
        assert host._hud_v2_task is None
        return host.emitted

    emitted = run(scenario())
    assert emitted and set(emitted[-1]["values"]) == {"fps"}
    assert host.reader_calls == 2
    assert host._hud_v2_watching is False


def test_unsupported_emit_stops_the_stream_quietly(tmp_path):
    async def refuse(_payload):
        raise StreamUnsupported()

    host = Host(tmp_path, emit=refuse)

    async def scenario():
        await host.hud_v2_watch(True, ["fps"])
        await asyncio.sleep(0.05)
        return host._support_hud_v2_state()

    support = run(scenario())
    assert support["stream"] == "unsupported" and support["watching"] is False
    assert host.reader_calls == 2


def test_watch_keeps_the_live_game_id_until_it_stops(tmp_path):
    host = Host(tmp_path)

    async def scenario():
        await host.hud_v2_watch(True, ["fps"], 2416337709)
        held = host._hud_v2_live_appid
        await host.hud_v2_watch(True, ["fps"], "nope")
        bad = host._hud_v2_live_appid
        await host.hud_v2_watch(False, [])
        return held, bad, host._hud_v2_live_appid

    assert run(scenario()) == (2416337709, None, None)


def test_overlapping_watch_calls_leave_one_stream_and_a_running_reader(tmp_path):
    host = Host(tmp_path)
    reader = {"on": False}

    async def slow_reader():
        wanted = host._hud_v2_watching
        if not wanted:
            await asyncio.sleep(0.05)  # stopping joins the reader thread
        reader["on"] = wanted
        host.reader_calls += 1

    host._apply_stats_reader = slow_reader

    async def scenario():
        await host.hud_v2_watch(True, ["fps"])
        first = host._hud_v2_task
        await asyncio.gather(host.hud_v2_watch(False, []), host.hud_v2_watch(True, ["cpu_temp"]))
        tasks = [t for t in asyncio.all_tasks() if t.get_coro().__name__ == "_hud_v2_loop" and not t.done()]
        result = (host._hud_v2_watching, reader["on"], len(tasks), first.cancelled() or first.done())
        await host.hud_v2_watch(False, [])
        await asyncio.sleep(0)
        return result

    watching, reader_on, live_loops, first_gone = run(scenario())
    assert watching is True and reader_on is True
    assert live_loops == 1 and first_gone is True


def test_capabilities_wait_for_sources_that_need_two_reads(tmp_path):
    host = Host(tmp_path)
    reads = []

    def sensors(wanted):
        reads.append(1)
        first = len(reads) == 1
        return {"cpu_load": None if first else 12.0, "battery": 80, "battery_time": None}

    host._hud_v2_sensors = sensors
    caps = run(host.get_hud_v2_state())["capabilities"]
    assert caps["cpu_load"] is True
    assert caps["battery_time"] is True
    assert caps["gpu_temp"] is False


def test_a_failing_snapshot_is_logged_once_until_it_recovers(tmp_path, monkeypatch):
    import hud_v2.rpc as rpc_module

    events = []
    monkeypatch.setattr(rpc_module, "_diary", lambda event, **fields: events.append(event))
    real_sleep = asyncio.sleep

    async def quick(_seconds):
        await real_sleep(0)

    monkeypatch.setattr(rpc_module, "asyncio", types.SimpleNamespace(**{**vars(asyncio), "sleep": quick}))
    host = Host(tmp_path)
    calls = {"n": 0}

    def flaky(wanted):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise OSError("sensor gone")
        return {"cpu_temp": 50.0}

    host._hud_v2_sensors = flaky
    host._hud_v2_settings = {**host._hud_v2_current(), "rateHz": 4}

    async def scenario():
        await host.hud_v2_watch(True, ["cpu_temp"])
        for _ in range(200):
            if "v2_snapshot_recovered" in events:
                break
            await real_sleep(0.005)
        await host.hud_v2_watch(False, [])

    run(scenario())
    assert events.count("v2_snapshot_failed") == 1
    assert events.count("v2_snapshot_recovered") == 1


def test_unload_stops_the_overlay_stream_and_releases_the_readers(tmp_path):
    host = Host(tmp_path)

    async def scenario():
        await host.hud_v2_watch(True, ["fps"])
        host._hud_v2_stop()
        await asyncio.sleep(0)

    run(scenario())
    assert host._hud_v2_watching is False and host._hud_v2_task is None
    assert host.released == 1


def test_capabilities_are_probed_once_not_on_every_state_read(tmp_path):
    host = Host(tmp_path)
    reads = []
    original = host._hud_v2_sensors
    host._hud_v2_sensors = lambda wanted: (reads.append(1), original(wanted))[1]

    async def scenario():
        first = await host.get_hud_v2_state()
        after_first = len(reads)
        second = await host.get_hud_v2_state()
        return first, second, after_first

    first, second, after_first = run(scenario())
    assert after_first == 2 and len(reads) == after_first
    assert first["capabilities"] == second["capabilities"]


def test_tdp_and_fps_are_answered_live_while_the_rest_stays_cached(tmp_path):
    host = Host(tmp_path, sockets=False)
    host.tdp_ready = False
    host._hud_v2_tdp_capable = lambda: host.tdp_ready

    async def scenario():
        first = await host.get_hud_v2_state()
        host._sockets, host.tdp_ready = True, True
        second = await host.get_hud_v2_state()
        return first, second

    first, second = run(scenario())
    assert first["capabilities"]["tdp"] is False and first["capabilities"]["fps"] is False
    assert second["capabilities"]["tdp"] is True and second["capabilities"]["fps"] is True
    assert second["fpsSource"] == "gamescope"


def test_concurrent_state_reads_probe_the_sensors_once(tmp_path, monkeypatch):
    import hud_v2.rpc as rpc_module

    monkeypatch.setattr(rpc_module, "CAPABILITY_SECOND_READ_S", 0.05)
    host = Host(tmp_path)
    reads = []
    original = host._hud_v2_sensors
    host._hud_v2_sensors = lambda wanted: (reads.append(1), original(wanted))[1]

    async def scenario():
        await asyncio.gather(host.get_hud_v2_state(), host.get_hud_v2_state(), host.get_hud_v2_state())

    run(scenario())
    assert len(reads) == 2


def test_a_capability_that_read_empty_is_probed_again_after_the_retry_window(tmp_path, monkeypatch):
    import hud_v2.rpc as rpc_module

    monkeypatch.setattr(rpc_module, "CAPABILITY_SECOND_READ_S", 0)
    host = Host(tmp_path)
    now = [1000.0]
    monkeypatch.setattr(rpc_module.time, "monotonic", lambda: now[0])
    fan = [None]
    host._hud_v2_sensors = lambda wanted: {"cpu_temp": 55.0, "fan": fan[0]}

    assert run(host.get_hud_v2_state())["capabilities"]["fan"] is False
    fan[0] = 3000
    now[0] += 10
    assert run(host.get_hud_v2_state())["capabilities"]["fan"] is False
    now[0] += rpc_module.CAPABILITY_RETRY_S
    assert run(host.get_hud_v2_state())["capabilities"]["fan"] is True
    fan[0] = None
    now[0] += 3 * rpc_module.CAPABILITY_RETRY_S
    assert run(host.get_hud_v2_state())["capabilities"]["fan"] is True


def test_the_rpcs_make_sure_the_plugin_is_initialised(tmp_path):
    host = Host(tmp_path)

    async def scenario():
        await host.get_hud_v2_state()
        await host.set_hud_v2({"version": 1})
        await host.hud_v2_watch(False, [])

    run(scenario())
    assert host.inits == 3


def test_changing_the_watched_metrics_reapplies_the_readers(tmp_path):
    host = Host(tmp_path)

    async def scenario():
        await host.hud_v2_watch(True, ["cpu_temp"])
        before = host.reader_calls
        assert host._hud_v2_needs_frames() is False
        await host.hud_v2_watch(True, ["cpu_temp"])
        assert host.reader_calls == before
        await host.hud_v2_watch(True, ["cpu_temp", "fps"])
        assert host._hud_v2_needs_frames() is True and host.reader_calls == before + 1
        await host.hud_v2_watch(False, [])

    run(scenario())


def test_unload_cancels_the_thumbnail_warming(tmp_path):
    host = Host(tmp_path)
    seen = {}

    class Library:
        def warm(self, ids, width, cancel):
            seen["cancel"] = cancel

    host._hud_v2_shots = Library()

    async def scenario():
        host._hud_v2_warm([{"id": "a"}])
        await host._hud_v2_warming
        assert seen["cancel"].is_set() is False
        host._hud_v2_stop()
        assert seen["cancel"].is_set() is True

    run(scenario())


def test_support_state_keeps_the_last_measured_fps(tmp_path):
    host = Host(tmp_path)
    assert host._support_hud_v2_state()["lastFps"] is None
    host._hud_v2_sampler = types.SimpleNamespace(
        measured={"appid": 7, "fps": 59.94, "at": time.monotonic() - 5}, last_values={}, last_values_at=None)
    last = host._support_hud_v2_state()["lastFps"]
    assert last["appid"] == 7 and last["fps"] == 59.9 and 5 <= last["ageS"] < 60


def test_support_state_keeps_the_values_the_overlay_last_drew(tmp_path):
    class Perf(FakePerf):
        def frames_since(self, after):
            return 10.0, [(10.0, 16_666_667)]

    host = Host(tmp_path)
    host._hud_v2_sampler = HudSampler(Perf(), lambda: 7, lambda wanted: {"vram": 1.7744, "cpu_temp": None}, lambda: 10.0)
    host._hud_v2_sampler.snapshot({"fps", "vram", "cpu_temp"})
    assert host._support_hud_v2_state()["lastValues"] == {"fps": 60.0, "vram": 1.8, "cpu_temp": None}


def test_a_shortcut_recording_leaves_its_outcome_in_the_diary(tmp_path, monkeypatch):
    entries = []
    monkeypatch.setattr("hud_v2.rpc._diary", lambda event, **fields: entries.append((event, fields)))

    def start(watch):
        watch.sources, watch.heard = ["hidraw7"], True
        watch.notify("Pad:L1+R1")

    monkeypatch.setattr("hud_v2.rpc.ShortcutWatch.start", start)
    assert run(Host(tmp_path).hud_v2_record_pad("start")) == "Pad:L1+R1"
    assert entries == [("v2_pad_recording", {"outcome": "recorded", "sources": ["hidraw7"], "heard": True})]
