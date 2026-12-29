from hud_v2.sampler import HudSampler
from hud_v2.sensors import cpu_load, ram_used_gib


class FakePerf:
    def __init__(self):
        self.frames = []
        self.newest = None

    def frames_since(self, after):
        return self.newest, [(at, ns) for at, ns in self.frames if at > after]


def make(perf, app=None, sensors=None, now=None):
    app = app if app is not None else [7]
    now = now if now is not None else [100.0]
    sampler = HudSampler(perf, app_id=lambda: app[0], read_sensors=sensors or (lambda wanted: {}), clock=lambda: now[0])
    return sampler, app, now


def test_without_frames_fps_is_missing():
    sampler, _app, _now = make(FakePerf())
    snap = sampler.snapshot({"fps", "low1"})
    assert snap["values"]["fps"] is None and snap["values"]["low1"] is None
    assert snap["sources"]["fps"] == "missing"
    assert snap["series"]["frametime"] == []


def test_fresh_frames_give_fps_and_series():
    perf = FakePerf()
    perf.frames = [(99.0 + i / 60, 16_666_667) for i in range(60)]
    perf.newest = perf.frames[-1][0]
    sampler, _app, _now = make(perf)
    snap = sampler.snapshot({"fps", "frametime"})
    assert round(snap["values"]["fps"]) == 60
    assert round(snap["values"]["frametime"], 1) == 16.7
    assert snap["sources"]["fps"] == "gamescope"
    assert 0 < len(snap["series"]["frametime"]) <= 90


def test_stale_frames_are_not_shown_as_live():
    perf = FakePerf()
    perf.frames = [(90.0, 16_666_667)]
    perf.newest = 90.0
    sampler, _app, _now = make(perf)
    assert sampler.snapshot({"fps"})["values"]["fps"] is None


def test_efficiency_and_budgets_need_real_frames_and_discharging_watts():
    perf = FakePerf()
    perf.frames, perf.newest = [(99.9, 20_000_000)], 99.9
    battery = {"battery_power": 10, "battery_status": "Discharging"}
    sampler, _, now = make(perf, sensors=lambda wanted: battery)
    wanted = {"fps_per_watt", "margin_30", "margin_40", "margin_60"}
    values = sampler.snapshot(wanted)["values"]
    assert values["fps_per_watt"] == 5
    assert round(values["margin_30"], 1) == 13.3
    assert values["margin_40"] == 5
    assert round(values["margin_60"], 1) == -3.3
    battery["battery_status"] = "Charging"
    assert sampler.snapshot(wanted)["values"]["fps_per_watt"] is None
    battery.update(battery_status="Discharging", battery_power=0)
    assert sampler.snapshot(wanted)["values"]["fps_per_watt"] is None
    now[0] += 5
    assert all(value is None for value in sampler.snapshot(wanted)["values"].values())


def test_series_resets_when_the_game_changes():
    perf = FakePerf()
    perf.frames = [(99.5, 16_666_667)]
    perf.newest = 99.5
    sampler, app, now = make(perf)
    assert sampler.snapshot({"fps"})["series"]["frametime"]
    app[0] = 8
    perf.frames, perf.newest = [], 99.5
    snap = sampler.snapshot({"fps"})
    assert snap["series"]["frametime"] == [] and snap["appid"] == 8


def test_only_requested_sensors_are_read_and_missing_ones_are_none():
    asked = []

    def sensors(wanted):
        asked.append(set(wanted))
        return {"cpu_temp": 61.0}

    sampler, _app, _now = make(FakePerf(), sensors=sensors)
    snap = sampler.snapshot({"cpu_temp", "gpu_temp", "fps"})
    assert asked == [{"cpu_temp", "gpu_temp"}]
    assert snap["values"]["cpu_temp"] == 61.0 and snap["values"]["gpu_temp"] is None


def test_session_counts_from_game_start():
    sampler, _app, now = make(FakePerf())
    sampler.snapshot({"session"})
    now[0] += 90
    assert sampler.snapshot({"session"})["values"]["session"] == 90


def test_cpu_load_needs_two_reads():
    first = "cpu  100 0 100 800 0 0 0 0 0 0\n"
    second = "cpu  150 0 150 900 0 0 0 0 0 0\n"
    load, prev = cpu_load(None, first)
    assert load is None
    load, _prev = cpu_load(prev, second)
    assert round(load) == 50


def test_ram_used_from_meminfo():
    text = "MemTotal:       16000000 kB\nMemFree: 1 kB\nMemAvailable:    8000000 kB\n"
    assert round(ram_used_gib(text), 2) == 7.63
    assert ram_used_gib("garbage") is None


def test_a_trip_to_the_steam_menu_keeps_the_session_and_series():
    perf = FakePerf()
    perf.frames = [(99.5, 16_666_667)]
    perf.newest = 99.5
    sampler, app, now = make(perf)
    sampler.snapshot({"session"})
    now[0] += 60
    app[0] = None
    sampler.snapshot({"session"})
    app[0] = 7
    now[0] += 30
    snap = sampler.snapshot({"session"})
    assert snap["values"]["session"] == 90


def test_leaving_the_game_stops_showing_its_fps():
    perf = FakePerf()
    perf.frames = [(99.5, 16_666_667)]
    perf.newest = 99.5
    sampler, app, _now = make(perf)
    assert sampler.snapshot({"fps"})["values"]["fps"] is not None
    app[0] = None
    snap = sampler.snapshot({"fps"})
    assert snap["values"]["fps"] is None and snap["sources"]["fps"] == "missing"


def test_relaunching_the_same_game_restarts_the_session_timer():
    sampler, app, now = make(FakePerf())
    now[0] = 0.0
    sampler.snapshot({"session"})
    now[0], app[0] = 3600.0, None
    sampler.snapshot({"session"})
    now[0], app[0] = 3700.0, 7
    assert sampler.snapshot({"session"})["values"]["session"] == 0
    now[0] = 3710.0
    assert sampler.snapshot({"session"})["values"]["session"] == 10


def test_frame_generation_names_the_model_and_derives_the_games_own_fps():
    perf = FakePerf()
    perf.frames = [(99.0 + i / 120, 8_333_333) for i in range(120)]
    perf.newest = perf.frames[-1][0]
    asked = []
    def framegen(app):
        asked.append(app)
        return {"model": "LSFG 4.0", "multiplier": 2}
    sampler = HudSampler(perf, app_id=lambda: 7, read_sensors=lambda wanted: {}, clock=lambda: 100.0, read_framegen=framegen)
    snap = sampler.snapshot({"fps", "fg_mult", "fg_base"})
    assert snap["values"]["fg_mult"] == 2 and round(snap["values"]["fg_base"]) == 60
    assert snap["framegen"] == {"model": "LSFG 4.0"} and asked == [7]
    assert "framegen" not in sampler.snapshot({"fps"})


def test_adaptive_frame_generation_names_the_model_without_guessing_a_multiplier():
    perf = FakePerf()
    perf.frames = [(99.0 + i / 120, 8_333_333) for i in range(120)]
    perf.newest = perf.frames[-1][0]
    sampler = HudSampler(perf, app_id=lambda: 7, read_sensors=lambda wanted: {}, clock=lambda: 100.0,
                         read_framegen=lambda app: {"model": "MAKO FG", "multiplier": None})
    snap = sampler.snapshot({"fps", "fg_mult", "fg_base"})
    assert snap["framegen"] == {"model": "MAKO FG"}
    assert snap["values"]["fg_mult"] is None and snap["values"]["fg_base"] is None


def test_frame_generation_pieces_stay_empty_without_a_generator():
    perf = FakePerf()
    perf.frames = [(99.0 + i / 60, 16_666_667) for i in range(60)]
    perf.newest = perf.frames[-1][0]
    sampler = HudSampler(perf, app_id=lambda: 7, read_sensors=lambda wanted: {}, clock=lambda: 100.0, read_framegen=lambda app: None)
    snap = sampler.snapshot({"fps", "fg_mult", "fg_base"})
    assert snap["values"]["fg_mult"] is None and snap["values"]["fg_base"] is None and "framegen" not in snap


def test_last_measured_fps_survives_after_the_game_is_gone():
    perf = FakePerf()
    perf.frames, perf.newest = [(9.9, 16_666_667)] * 30, 9.9
    sampler, app, now = make(perf, now=[10.0])
    assert sampler.measured is None
    sampler.snapshot({"fps"})
    app[0], now[0] = None, 20.0
    assert sampler.snapshot({"fps"})["values"]["fps"] is None
    assert sampler.measured["appid"] == 7 and round(sampler.measured["fps"]) == 60 and sampler.measured["at"] == 10.0
