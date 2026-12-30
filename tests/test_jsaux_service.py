import dataclasses
import json

import pytest

from accessories.jsaux_pixel import codec, detect, service, transport
from accessories.jsaux_pixel.render.canvas import Canvas
from accessories.jsaux_pixel.scenes.base import Scene, SceneContext, Segment


class Clock:
    def __init__(self):
        self.t = 1_700_000_000.0

    def __call__(self):
        return self.t


class FakeLink:
    def __init__(self, panel):
        self.panel = panel
        self.is_open = False

    def open(self):
        if self.panel.unplugged:
            raise transport.TransportError("gone")
        self.is_open = True

    def close(self):
        self.is_open = False

    def send(self, data):
        self.panel.sent.append(data)

    def request(self, data, timeout):
        if self.panel.fail_after is not None and len(self.panel.sent) >= self.panel.fail_after:
            self.panel.unplugged = True
            raise transport.TransportError("unplugged")
        self.panel.sent.append(data)
        status = b"\x00" if data[3] == codec.Cmd.ANIMATION and data[6] > 3 else b"\x01"
        return codec.frame(data[2], data[3], status)


class FakePanel:
    def __init__(self):
        self.sent, self.unplugged, self.fail_after, self.holders = [], False, None, []
        self.session = "7-1:7:4"

    def find(self):
        return None if self.unplugged else detect.PanelPort("/dev/ttyUSB0", "7-1", True, self.session)

    def uploads(self):
        return [f for f in self.sent if f[3] == codec.Cmd.GIF_BEGIN]

    def commands(self, cmd):
        return [f for f in self.sent if f[3] == cmd]


class Steady(Scene):
    id = "steady"
    UPLOADS_PER_HOUR = 0

    def key(self, ctx):
        return ctx.options.get("colour", 1)

    def render(self, ctx):
        c = Canvas()
        c.rect(0, 0, 8, 8, (200, 0, 0) if ctx.options.get("colour", 1) == 1 else (0, 200, 0))
        return Segment([c], [100])


class Hourly(Scene):
    id = "hourly"
    UPLOADS_PER_HOUR = 1

    def key(self, ctx):
        return int(ctx.now // 3600)

    def render(self, ctx):
        c = Canvas()
        c.px(int(ctx.now // 3600) % 64, 0, (255, 255, 255))
        return Segment([c], [100], valid_until=(int(ctx.now // 3600) + 1) * 3600)


class Firmware(Scene):
    id = "fw"
    UPLOADS_PER_HOUR = 0

    def key(self, ctx):
        return "fw"

    def render(self, ctx):
        return Segment([], [], firmware_animation=2)


@pytest.fixture
def rig(tmp_path):
    panel, clock, logs = FakePanel(), Clock(), []

    def make(**kw):
        svc = service.PixelService(
            store_path=tmp_path / "pixel.json",
            find_panel=panel.find,
            open_link=lambda port: FakeLink(panel),
            port_holders=lambda dev: panel.holders,
            clock=clock,
            log=lambda level, message, **fields: logs.append((level, message, fields)),
            scenes={s.id: s for s in (Steady(), Hourly(), Firmware())},
            context=lambda now: SceneContext(now=now, options={}),
            handshake=kw.pop("handshake", lambda link: True),
            **kw,
        )
        return svc

    return panel, clock, logs, make


def test_unchanged_scene_uploads_once(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    for _ in range(50):
        svc.tick()
        clock.t += 30
    assert len(panel.uploads()) == 1
    assert svc.state()["present"] is True


def test_scene_expiry_triggers_exactly_one_new_upload(rig):
    panel, clock, _, make = rig
    clock.t = 3600 * 1000 + 10
    svc = make()
    svc.set_scene("hourly", {})
    svc.tick()
    clock.t += 1800
    svc.tick()
    clock.t += 1800
    svc.tick()
    svc.tick()
    assert len(panel.uploads()) == 2


def test_restart_does_not_resend_what_the_panel_already_shows(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    again = make()
    again.tick()
    assert len(panel.uploads()) == 1


def test_brightness_is_sent_capped_to_the_supply(rig):
    panel, _, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    svc.set_brightness(100)
    svc.tick()
    assert panel.commands(codec.Cmd.BRIGHTNESS)[-1] == codec.frame(1, codec.Cmd.BRIGHTNESS, bytes([80]))


def test_firmware_animations_never_upload_a_gif(rig):
    panel, _, _, make = rig
    svc = make()
    svc.set_scene("fw", {})
    svc.tick()
    svc.tick()
    assert panel.uploads() == []
    assert panel.commands(codec.Cmd.ANIMATION)[-1] == codec.frame(1, codec.Cmd.ANIMATION, b"\x02")
    assert len([f for f in panel.commands(codec.Cmd.ANIMATION) if f[6] == 2]) == 1


def test_unplug_mid_upload_logs_and_waits_for_the_panel_to_return(rig):
    panel, clock, logs, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    panel.fail_after = len(panel.sent) + 2
    svc.set_scene("steady", {"colour": 2})
    svc.tick()
    assert svc.state()["present"] is False
    assert any(m == "upload_failed" for _, m, _ in logs)
    sent = len(panel.sent)
    for _ in range(5):
        clock.t += 1
        svc.tick()
    assert len(panel.sent) == sent
    panel.unplugged, panel.fail_after = False, None
    clock.t += 10
    svc.tick()
    assert len(panel.commands(codec.Cmd.GIF_END)) == 2
    assert svc.state()["present"] is True


def test_port_held_by_another_app_is_left_alone(rig):
    panel, _, _, make = rig
    panel.holders = [(321, "jsaux-matrix-dae")]
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    assert panel.sent == []
    assert svc.state()["busy_by"] == "jsaux-matrix-dae"


def test_disabled_service_never_touches_hardware(rig):
    panel, _, _, make = rig
    svc = make(enabled=False)
    svc.set_scene("steady", {})
    svc.tick()
    assert panel.sent == []
    assert svc.state()["present"] is False


def test_settings_persist(rig, tmp_path):
    _, _, _, make = rig
    svc = make()
    svc.set_scene("steady", {"colour": 2})
    svc.set_brightness(40)
    stored = json.loads((tmp_path / "pixel.json").read_text())
    assert stored["scene"] == {"id": "steady", "options": {"colour": 2}}
    assert stored["brightness"] == 40
    assert make().state()["scene"] == "steady"


def test_unknown_scene_is_rejected(rig):
    _, _, _, make = rig
    with pytest.raises(ValueError):
        make().set_scene("nope", {})


def test_worker_thread_ticks_until_stopped(rig):
    panel, _, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    worker = service.Worker(svc, interval=0.01)
    worker.start()
    for _ in range(200):
        if panel.uploads():
            break
        import time
        time.sleep(0.01)
    worker.stop()
    assert not worker.is_alive()
    assert len(panel.uploads()) == 1


def test_nothing_is_written_until_a_scene_is_chosen(rig):
    panel, clock, _, make = rig
    svc = make()
    for _ in range(3):
        svc.tick()
        clock.t += 10
    assert panel.sent == []
    assert svc.state()["scene"] is None
    assert svc.state()["present"] is False


def test_commands_without_reply_get_the_official_settle_gap(rig):
    panel, clock, _, make = rig
    sleeps = []
    svc = make(sleep=sleeps.append)
    svc.set_scene("steady", {})
    svc.tick()
    assert sleeps and all(s >= 0.02 for s in sleeps)
    assert len(sleeps) >= 2


def _local(hour, minute=0):
    from datetime import datetime
    return datetime(2026, 10, 22, hour, minute).timestamp()


def test_night_schedule_switches_the_screen_off_and_back(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.set_night({"enabled": True, "from": "23:00", "to": "07:30"})
    clock.t = _local(22, 59)
    svc.tick()
    clock.t = _local(23, 1)
    svc.tick()
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x00")
    assert svc.state()["night_active"] is True
    clock.t = _local(23, 30)
    svc.tick()
    offs = [f for f in panel.commands(codec.Cmd.POWER) if f[6] == 0]
    assert len(offs) == 1
    clock.t = _local(7, 31) + 86400
    svc.tick()
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x01")
    assert svc.state()["night_active"] is False


def test_night_schedule_never_turns_on_a_screen_the_user_switched_off(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.set_night({"enabled": True, "from": "23:00", "to": "07:00"})
    svc.set_power(False)
    clock.t = _local(7, 30)
    svc.tick()
    assert all(f[6] == 0 for f in panel.commands(codec.Cmd.POWER))


def test_invalid_night_schedule_is_rejected(rig):
    _, _, _, make = rig
    with pytest.raises(ValueError):
        make().set_night({"enabled": True, "from": "25:00", "to": "07:00"})


def test_game_scene_takes_over_while_playing_and_returns_after(rig, tmp_path):
    panel, clock, _, make = rig
    game = {"on": False}
    from accessories.jsaux_pixel import service as svc_module
    svc = svc_module.PixelService(
        store_path=tmp_path / "auto.json", find_panel=panel.find, open_link=lambda port: FakeLink(panel),
        port_holders=lambda dev: [], clock=clock, log=lambda *a, **k: None,
        scenes={s.id: s for s in (Steady(), Firmware())},
        context=lambda now: SceneContext(now=now, game={"appid": "1"} if game["on"] else None),
        handshake=lambda link: True, sleep=lambda s: None,
    )
    svc.set_scene("steady", {})
    svc.set_game_scene("fw")
    svc.tick()
    assert panel.uploads() and not panel.commands(codec.Cmd.ANIMATION)
    game["on"] = True
    clock.t += 30
    svc.tick()
    clock.t += 30
    svc.tick()
    assert panel.commands(codec.Cmd.ANIMATION)
    assert svc.state()["scene"] == "steady" and svc.state()["showing"] == "fw"
    game["on"] = False
    clock.t += 30
    svc.tick()
    clock.t += 30
    svc.tick()
    assert len(panel.commands(codec.Cmd.GIF_END)) == 2
    assert svc.state()["showing"] == "steady"


def test_game_scene_can_be_cleared(rig):
    _, _, _, make = rig
    svc = make()
    svc.set_game_scene(None)
    assert svc.state()["game_scene"] is None
    with pytest.raises(ValueError):
        svc.set_game_scene("nope")


def test_alert_interrupts_then_returns(rig, tmp_path):
    panel, clock, _, make = rig
    from accessories.jsaux_pixel import service as svc_module
    svc = svc_module.PixelService(
        store_path=tmp_path / "alert.json", find_panel=panel.find, open_link=lambda port: FakeLink(panel),
        port_holders=lambda dev: [], clock=clock, log=lambda *a, **k: None,
        scenes={s.id: s for s in (Steady(), Firmware())},
        context=lambda now: SceneContext(now=now), handshake=lambda link: True, sleep=lambda s: None,
    )
    svc.set_scene("steady", {})
    svc.tick()
    svc.show_alert("fw", {"kind": "x"}, seconds=20)
    svc.tick()
    assert svc.state()["showing"] == "fw"
    clock.t += 21
    svc.tick()
    assert svc.state()["showing"] == "steady"
    assert len(panel.commands(codec.Cmd.GIF_END)) == 2


def test_alerts_are_ignored_when_no_scene_is_chosen(rig):
    panel, _, _, make = rig
    svc = make()
    svc.show_alert("fw", {}, seconds=20)
    svc.tick()
    assert panel.commands(codec.Cmd.ANIMATION) == []


def _asleep():
    c = Canvas()
    c.rect(20, 20, 6, 6, (40, 40, 120))
    return Segment([c, Canvas()], [50, 50])


def test_suspend_turns_the_panel_off_and_resume_brings_it_back(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    svc.suspend(_asleep)
    assert codec.frame(1, codec.Cmd.POWER, b"\x00") in panel.sent
    uploads = len(panel.uploads())
    for _ in range(5):
        clock.t += 30
        svc.tick()
    assert len(panel.uploads()) == uploads
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x00")
    svc.resume()
    svc.tick()
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x01")
    assert svc.state()["suspended"] is False


def test_suspend_can_leave_the_pet_asleep_instead(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.set_on_suspend("pet")
    svc.tick()
    svc.suspend(_asleep)
    assert len(panel.uploads()) == 2
    assert codec.frame(1, codec.Cmd.POWER, b"\x00") not in panel.sent
    assert svc.state()["on_suspend"] == "pet"
    svc.resume()
    svc.tick()
    assert len(panel.uploads()) == 3


@pytest.mark.parametrize("dark", (True, False))
def test_the_panel_goes_dark_only_when_the_machine_shuts_down(rig, dark):
    panel, _, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.set_on_suspend("pet")
    svc.tick()
    svc.stop(dark=dark)
    off = codec.frame(1, codec.Cmd.POWER, b"\x00")
    assert (panel.commands(codec.Cmd.POWER)[-1] == off) is dark
    again = make()
    again.tick()
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x01")


def test_an_unplugged_panel_does_not_break_the_shutdown(rig):
    panel, _, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    panel.fail_after = len(panel.sent)
    svc.stop(dark=True)
    assert svc.state()["present"] is False


def test_suspend_choice_is_validated_and_kept(rig):
    _, _, _, make = rig
    svc = make()
    with pytest.raises(ValueError):
        svc.set_on_suspend("explode")
    svc.set_on_suspend("pet")
    assert make().state()["on_suspend"] == "pet"


def test_the_worker_notices_a_resume_by_the_clock_jump():
    calls = []

    class Svc:
        def tick(self):
            calls.append("tick")

        def resume(self):
            calls.append("resume")

        def log(self, *a, **k):
            pass

    wall, mono = [1000.0], [50.0]
    worker = service.Worker(Svc(), wall=lambda: wall[0], monotonic=lambda: mono[0])
    worker.step()
    wall[0] += 2
    mono[0] += 2
    worker.step()
    wall[0] += 3600
    mono[0] += 2
    worker.step()
    assert calls.count("resume") == 1


def test_the_game_scene_keeps_its_own_options(rig):
    _, _, _, make = rig
    svc = make()
    svc.set_game_scene("steady", {"colour": 2})
    assert svc.state()["game_options"] == {"colour": 2}
    assert make().state()["game_options"] == {"colour": 2}
    svc.set_game_scene(None)
    assert svc.state()["game_options"] == {}


def test_a_suspend_that_never_happened_wears_off(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    svc.suspend(_asleep)
    clock.t += 60
    svc.tick()
    assert svc.state()["suspended"] is True
    clock.t += 200
    svc.tick()
    assert svc.state()["suspended"] is False
    assert panel.commands(codec.Cmd.POWER)[-1] == codec.frame(1, codec.Cmd.POWER, b"\x01")


def test_refresh_rewrites_without_forgetting_what_is_shown(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    svc.refresh()
    clock.t += 1
    svc.tick()
    assert len(panel.uploads()) == 1


def test_a_panel_plugged_in_again_gets_its_scene_back_once(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    svc._drop(clock.t)
    panel.session = "7-1:7:5"
    clock.t += 60
    svc.tick()
    svc.tick()
    assert len(panel.uploads()) == 2


def test_a_plugin_restart_on_the_same_plug_in_writes_nothing(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    again = make()
    again.tick()
    assert len(panel.uploads()) == 1


def _playing(svc, game):
    base = svc._context
    svc._context = lambda now: dataclasses.replace(base(now), game=game[0])


def test_a_scene_chosen_during_a_game_wins_over_the_game_scene_until_the_game_ends(rig):
    panel, clock, _, make = rig
    svc = make()
    game = [{"appid": "1", "name": "X", "started_at": clock.t}]
    _playing(svc, game)
    svc.set_scene("steady", {})
    svc.set_game_scene("hourly")
    for _ in range(3):
        svc.tick()
        clock.t += 11
    assert svc.state()["showing"] == "hourly"
    svc.set_scene("steady", {"colour": 2})
    svc.tick()
    assert svc.state()["showing"] == "steady"
    clock.t += 3600
    svc.tick()
    assert svc.state()["showing"] == "steady"
    game[0] = None
    for _ in range(3):
        svc.tick()
        clock.t += 11
    game[0] = {"appid": "2", "name": "Y", "started_at": clock.t}
    for _ in range(3):
        svc.tick()
        clock.t += 11
    assert svc.state()["showing"] == "hourly"


def test_no_scene_probes_passively_and_exposes_the_detected_panel(rig):
    panel, clock, logs, make = rig
    panel.find = lambda: detect.PanelPort("/dev/ttyUSB0", "3-1", False, "3-1:3:2")
    opened = []
    svc = make()
    svc._open_link = lambda port: opened.append(port) or FakeLink(panel)
    svc.tick()
    state = svc.state()
    assert (state["detected"], state["present"], state["probe"]) == (True, False, "idle_no_scene")
    assert (state["port"], state["bus_port"], state["busy_by"]) == ("/dev/ttyUSB0", "3-1", None)
    assert opened == [] and panel.sent == []
    for _ in range(3):
        clock.t += 30
        svc.tick()
    assert [m for _, m, _ in logs].count("detected") == 1
    svc.set_scene("steady", {})
    svc.tick()
    assert svc.state()["present"] is True and svc.state()["probe"] == "connected"
    assert len(panel.uploads()) == 1


def test_no_scene_reports_a_missing_panel_once(rig):
    panel, clock, logs, make = rig
    panel.unplugged = True
    svc = make()
    for _ in range(3):
        svc.tick()
        clock.t += 30
    state = svc.state()
    assert (state["detected"], state["probe"]) == (False, "not_found")
    assert [m for _, m, _ in logs].count("panel_not_found") == 1


def test_no_scene_reports_who_holds_the_port_and_logs_it_once(rig):
    panel, clock, logs, make = rig
    panel.holders = [(321, "jsaux-matrix-dae")]
    svc = make()
    svc.tick()
    state = svc.state()
    assert (state["detected"], state["busy_by"], state["probe"]) == (True, "jsaux-matrix-dae", "busy")
    assert panel.sent == []
    panel.holders = []
    clock.t += 30
    svc.tick()
    assert svc.state()["busy_by"] is None
    assert [f["holder"] for _, m, f in logs if m == "busy"] == ["jsaux-matrix-dae"]


def test_open_link_without_any_scene_is_closed_by_the_passive_probe(rig):
    panel, clock, logs, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    assert svc.state()["present"] is True
    svc._scene_id = None
    svc._governor.forget_shown()
    clock.t += 30
    svc.tick()
    state = svc.state()
    assert state["present"] is False and state["probe"] != "connected"
    assert [m for _, m, _ in logs].count("disconnected") == 1
    clock.t += 30
    svc.tick()
    state = svc.state()
    assert (state["detected"], state["present"], state["probe"]) == (True, False, "idle_no_scene")


def test_state_does_not_wait_on_a_slow_passive_probe(rig):
    import threading

    _, _, _, make = rig
    entered, release = threading.Event(), threading.Event()

    def slow():
        entered.set()
        release.wait(5)
        return False

    svc = make(official_active=slow)
    worker = threading.Thread(target=svc.tick)
    worker.start()
    assert entered.wait(2)
    done = threading.Event()
    threading.Thread(target=lambda: (svc.state(), done.set())).start()
    assert done.wait(1)
    release.set()
    worker.join()


def test_unplugging_a_connected_panel_clears_the_detection_and_replug_restores_it(rig):
    panel, clock, _, make = rig
    svc = make()
    svc.set_scene("steady", {})
    svc.tick()
    assert svc.state()["detected"] is True
    panel.unplugged = True
    clock.t += 30
    svc.tick()
    state = svc.state()
    assert (state["present"], state["detected"], state["port"], state["probe"]) == (False, False, None, "not_found")
    panel.unplugged = False
    clock.t += 30
    svc.tick()
    assert svc.state()["detected"] is True


def test_passive_probe_rechecks_a_found_panel_slowly_and_a_missing_one_quickly(rig):
    panel, clock, _, make = rig
    finds = []
    real_find = panel.find
    panel.find = lambda: finds.append(1) or real_find()
    svc = make()
    svc.tick()
    clock.t += service._RECONNECT_S + 1
    svc.tick()
    assert len(finds) == 1
    clock.t += service._BUSY_RECHECK_S
    svc.tick()
    assert len(finds) == 2

    panel.unplugged = True
    clock.t += service._BUSY_RECHECK_S + 1
    svc.tick()
    n = len(finds)
    clock.t += service._RECONNECT_S + 1
    svc.tick()
    assert len(finds) == n + 1
