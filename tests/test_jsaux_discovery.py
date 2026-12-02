"""USB-level discovery, driver recovery and handshake retries for the JSAUX PIXEL bridge."""

import os

import pytest

from accessories.jsaux_pixel import codec, detect, service
from accessories.jsaux_pixel.scenes.base import SceneContext
from test_jsaux_service import Clock, FakeLink, FakePanel, Hourly, Steady


def fremont(root, driver="ch341", tty="ttyUSB0", devnum="4", port="7-1"):
    """The Steam Machine layout: bridge on 7-1, one interface, driver symlink, tty child dir."""
    (root / "bus/usb-serial/devices").mkdir(parents=True, exist_ok=True)
    (root / "class/tty").mkdir(parents=True, exist_ok=True)
    device = root / "bus/usb/devices" / port
    interface = device / f"{port}:1.0"
    interface.mkdir(parents=True, exist_ok=True)
    for name, value in (("idVendor", "1a86"), ("idProduct", "7523"), ("busnum", "7"), ("devnum", devnum)):
        (device / name).write_text(value + "\n")
    if driver:
        target = root / "bus/usb/drivers" / driver
        target.mkdir(parents=True, exist_ok=True)
        os.symlink(target, interface / "driver")
    if tty:
        (interface / tty).mkdir(exist_ok=True)
    return device


def test_the_usb_route_finds_the_tty_when_usb_serial_and_class_tty_are_empty(tmp_path):
    fremont(tmp_path)
    port = detect.find_panel(tmp_path)
    assert (port.dev, port.bus_port, port.strong_supply) == ("/dev/ttyUSB0", "7-1", True)
    assert port.session.startswith("7-1:7:4:")


def test_a_tty_below_the_tty_subdirectory_is_found(tmp_path):
    device = fremont(tmp_path, driver="cdc_acm", tty=None)
    (device / "7-1:1.0/tty/ttyACM0").mkdir(parents=True)
    presence = detect.find_usb(tmp_path)[0]
    assert (presence.tty, presence.driver, presence.interfaces) == ("ttyACM0", "cdc_acm", ("7-1:1.0",))


def test_usb_presence_without_a_tty_reports_the_driver(tmp_path):
    fremont(tmp_path, driver=None, tty=None)
    assert detect.find_panel(tmp_path) is None
    presence = detect.find_usb(tmp_path)[0]
    assert (presence.driver, presence.tty) == (None, None)


def test_other_usb_devices_are_ignored(tmp_path):
    device = fremont(tmp_path)
    (device / "idProduct").write_text("7524\n")
    assert detect.find_usb(tmp_path) == []


def test_rebind_loads_the_module_when_missing_then_binds_the_interface(tmp_path):
    fremont(tmp_path, driver=None, tty=None)
    calls = []
    drivers = tmp_path / "bus/usb/drivers/ch341"

    def run(argv, **kw):
        calls.append(argv)
        drivers.mkdir(parents=True)

    presence = detect.find_usb(tmp_path)[0]
    assert detect.rebind_driver(presence, tmp_path, run) is None
    assert calls == [["modprobe", "ch341"]]
    assert (drivers / "bind").read_text() == "7-1:1.0"


def test_rebind_reports_the_failure(tmp_path):
    fremont(tmp_path, driver=None, tty=None)

    def run(argv, **kw):
        raise OSError("no modprobe")

    assert detect.rebind_driver(detect.find_usb(tmp_path)[0], tmp_path, run) == "no modprobe"


class Usb:
    """A bridge whose sysfs state the test changes between ticks."""

    def __init__(self, tmp_path, **kw):
        self.root = tmp_path
        self.kw = kw
        self.device = fremont(tmp_path, **kw)
        self.rebinds = []
        self.rebind_result = None

    def replug(self, devnum):
        for path in sorted(self.root.rglob("*"), reverse=True):
            if "bus/usb/devices" in str(path) and (path.is_file() or path.is_symlink()):
                path.unlink()
        self.device = fremont(self.root, devnum=devnum, **self.kw)

    def rebind(self, presence):
        self.rebinds.append(presence.interfaces[0])
        return self.rebind_result


def build(tmp_path, usb, handshake=lambda link: True, panel=None, sleeps=None, **kw):
    panel = panel or FakePanel()
    clock, logs = Clock(), []
    svc = service.PixelService(
        store_path=tmp_path / "pixel.json",
        find_panel=lambda: detect.find_panel(usb.root),
        find_usb=lambda: detect.find_usb(usb.root),
        rebind=usb.rebind,
        open_link=lambda port: FakeLink(panel),
        port_holders=lambda dev: [],
        clock=clock,
        sleep=(sleeps.append if sleeps is not None else (lambda s: None)),
        log=lambda level, message, **fields: logs.append((message, fields)),
        scenes={s.id: s for s in (Steady(), Hourly())},
        context=lambda now: SceneContext(now=now, options={}),
        handshake=handshake,
        **kw,
    )
    return svc, clock, logs


def advance(svc, clock, seconds=6.0, ticks=1):
    for _ in range(ticks):
        clock.t += seconds
        svc.tick()


@pytest.mark.parametrize("scene", [False, True])
def test_an_unbound_bridge_is_rebound_once_per_plug_and_again_on_retry(tmp_path, scene):
    usb = Usb(_mk(tmp_path), driver=None, tty=None)
    svc, clock, logs = build(tmp_path, usb)
    if scene:
        svc.set_scene("steady", {})
    advance(svc, clock, ticks=3)
    assert usb.rebinds == ["7-1:1.0"]
    state = svc.state()
    assert (state["probe"], state["usb_driver"], state["present"]) == ("no_tty", None, False)
    assert [f for m, f in logs if m == "rebind"] == [{"bus_port": "7-1", "result": "ok"}]
    svc.retry_probe()
    advance(svc, clock, ticks=2)
    assert usb.rebinds == ["7-1:1.0", "7-1:1.0"]
    usb.replug("5")
    advance(svc, clock, ticks=2)
    assert len(usb.rebinds) == 3


def _mk(tmp_path):
    root = tmp_path / "sys"
    root.mkdir()
    return root


def test_a_failed_rebind_is_journaled_with_its_error(tmp_path):
    usb = Usb(_mk(tmp_path), driver=None, tty=None)
    usb.rebind_result = "boom"
    svc, clock, logs = build(tmp_path, usb)
    advance(svc, clock)
    assert ("rebind", {"bus_port": "7-1", "result": "error", "error": "boom"}) in logs


def test_a_bridge_held_by_another_driver_is_left_alone(tmp_path):
    usb = Usb(_mk(tmp_path), driver="usbfs", tty=None)
    svc, clock, logs = build(tmp_path, usb)
    advance(svc, clock, ticks=4)
    assert usb.rebinds == []
    state = svc.state()
    assert (state["probe"], state["usb_driver"]) == ("no_tty", "usbfs")
    assert [f for m, f in logs if m == "no_tty"] == [{"bus_port": "7-1", "driver": "usbfs"}]


def test_a_recovered_tty_connects_without_another_rebind(tmp_path):
    usb = Usb(_mk(tmp_path), driver=None, tty=None)
    svc, clock, _ = build(tmp_path, usb)
    svc.set_scene("steady", {})
    advance(svc, clock)
    assert svc.state()["probe"] == "no_tty"
    (usb.device / "7-1:1.0/ttyUSB0").mkdir()
    advance(svc, clock, ticks=2)
    state = svc.state()
    assert (state["present"], state["probe"], state["usb_driver"]) == (True, "connected", None)
    assert len(usb.rebinds) == 1


def test_a_silent_first_handshake_is_retried_after_a_flush(tmp_path):
    usb = Usb(_mk(tmp_path))
    replies = iter([None, None, codec.frame(1, codec.Cmd.ANIMATION, b"\x01")])
    calls, sleeps = [], []

    def shake(link):
        calls.append(1)
        return next(replies)

    svc, clock, logs = build(tmp_path, usb, handshake=shake, sleeps=sleeps)
    svc.set_scene("steady", {})
    advance(svc, clock)
    assert len(calls) == 3 and [s for s in sleeps if s == 0.2] == [0.2, 0.2]
    assert svc.state()["present"] is True
    assert not [m for m, _ in logs if m == "not_a_panel"]


def failing(tmp_path, reply):
    usb = Usb(_mk(tmp_path))
    calls = []

    def shake(link):
        calls.append(1)
        return reply

    svc, clock, logs = build(tmp_path, usb, handshake=shake)
    svc.set_scene("steady", {})
    return usb, svc, clock, logs, calls


def test_three_failures_report_what_was_heard(tmp_path):
    _, svc, clock, logs, calls = failing(tmp_path, b"\xde\xad\xbe\xef")
    advance(svc, clock)
    assert len(calls) == 3
    state = svc.state()
    assert (state["probe"], state["handshake"]) == ("not_a_panel", "deadbeef")
    event = next(f for m, f in logs if m == "not_a_panel")
    assert (event["reply"], event["attempts"]) == ("deadbeef", 3)


def test_a_silent_bridge_reports_a_timeout(tmp_path):
    _, svc, clock, logs, _ = failing(tmp_path, None)
    advance(svc, clock)
    assert svc.state()["handshake"] == "timeout"
    assert next(f for m, f in logs if m == "not_a_panel")["reply"] == "timeout"


def test_not_a_panel_is_rechecked_after_30_then_120_seconds_and_a_replug_resets_it(tmp_path):
    usb, svc, clock, _, calls = failing(tmp_path, None)

    def attempts_after(seconds):
        before = len(calls)
        end = clock.t + seconds
        while clock.t < end:
            clock.t += 1
            svc.tick()
        return (len(calls) - before) // 3

    clock.t += 1
    svc.tick()
    assert len(calls) == 3
    assert attempts_after(28) == 0
    assert attempts_after(3) == 1
    assert attempts_after(118) == 0
    assert attempts_after(3) == 1
    assert attempts_after(290) == 0
    usb.replug("9")
    assert attempts_after(6) == 1
    assert attempts_after(20) == 0
    assert attempts_after(15) == 1


def test_an_explicit_retry_skips_the_backoff(tmp_path):
    _, svc, clock, _, calls = failing(tmp_path, None)
    advance(svc, clock, seconds=1)
    svc.retry_probe()
    advance(svc, clock, seconds=1)
    assert len(calls) == 6


def test_unplugging_during_the_backoff_clears_the_stuck_state(tmp_path):
    usb, svc, clock, _, calls = failing(tmp_path, None)
    advance(svc, clock, seconds=1)
    advance(svc, clock, seconds=6)
    assert svc.state()["probe"] == "not_a_panel"
    for path in sorted(usb.root.rglob("*"), reverse=True):
        if "bus/usb/devices" in str(path) and (path.is_file() or path.is_symlink()):
            path.unlink()
    advance(svc, clock, seconds=6)
    state = svc.state()
    assert (state["probe"], state["handshake"]) == ("not_found", None)
    usb.device = fremont(usb.root, devnum="8")
    advance(svc, clock, seconds=6)
    assert len(calls) == 6


def test_a_slow_handshake_does_not_hold_the_lock(tmp_path):
    import threading

    usb = Usb(_mk(tmp_path))
    started, release = threading.Event(), threading.Event()

    def slow(link):
        started.set()
        release.wait(5)
        return True

    svc, clock, _ = build(tmp_path, usb, handshake=slow)
    svc.set_scene("steady", {})
    clock.t += 1
    worker = threading.Thread(target=svc.tick)
    worker.start()
    assert started.wait(5)
    done = threading.Thread(target=lambda: (svc.state(), svc.suspend(lambda: None)))
    done.start()
    done.join(2)
    assert not done.is_alive()
    release.set()
    worker.join(5)
    assert svc.state()["present"] is False


def test_rebind_skips_the_bind_when_modprobe_already_bound_it(tmp_path):
    device = fremont(tmp_path, driver=None, tty=None)
    presence = detect.find_usb(tmp_path)[0]
    drivers = tmp_path / "bus/usb/drivers/ch341"

    def run(argv, **kw):
        drivers.mkdir(parents=True)
        os.symlink(drivers, device / "7-1:1.0/driver")

    assert detect.rebind_driver(presence, tmp_path, run) is None
    assert not (drivers / "bind").exists()


def test_rebind_without_an_interface_is_a_clear_error(tmp_path):
    presence = detect.UsbPresence("7-1", (), None, None)
    assert detect.rebind_driver(presence, tmp_path, lambda *a, **k: None) == "no interface"


def test_every_bridge_is_considered_in_numeric_port_order(tmp_path):
    root = _mk(tmp_path)
    fremont(root, port="7-10", driver=None, tty=None, devnum="3")
    fremont(root, port="7-2", driver=None, tty=None, devnum="2")
    assert [p.bus_port for p in detect.find_usb(root)] == ["7-2", "7-10"]
    assert detect.find_panel(root) is None
    (root / "bus/usb/devices/7-10/7-10:1.0/ttyUSB1").mkdir()
    assert detect.find_panel(root).bus_port == "7-10"


def test_each_unbound_bridge_is_rebound_once(tmp_path):
    root = _mk(tmp_path)
    fremont(root, port="7-2", driver=None, tty=None, devnum="2")
    fremont(root, port="7-10", driver=None, tty=None, devnum="3")
    usb = Usb.__new__(Usb)
    usb.root, usb.kw, usb.rebinds, usb.rebind_result = root, {}, [], None
    svc, clock, _ = build(tmp_path, usb)
    advance(svc, clock, ticks=3)
    assert sorted(usb.rebinds) == ["7-10:1.0", "7-2:1.0"]


def test_a_transport_error_is_recorded_and_retried_at_the_first_backoff_step(tmp_path):
    from accessories.jsaux_pixel.transport import TransportError

    usb = Usb(_mk(tmp_path))
    calls = []

    def shake(link):
        calls.append(1)
        raise TransportError("read /dev/ttyUSB0: " + "x" * 80)

    svc, clock, logs = build(tmp_path, usb, handshake=shake)
    svc.set_scene("steady", {})
    advance(svc, clock, seconds=1)
    assert len(calls) == 1
    outcome = svc.state()["handshake"]
    assert outcome.startswith("error:read /dev/ttyUSB0") and len(outcome) <= 60
    advance(svc, clock, seconds=29)
    assert len(calls) == 1
    advance(svc, clock, seconds=2)
    advance(svc, clock, seconds=29)
    assert len(calls) == 2


def test_the_reply_stays_while_connected_and_goes_on_unplug_or_retry(tmp_path):
    usb = Usb(_mk(tmp_path))
    reply = codec.frame(1, codec.Cmd.ANIMATION, b"\x01")
    svc, clock, _ = build(tmp_path, usb, handshake=lambda link: reply)
    svc.set_scene("steady", {})
    advance(svc, clock, ticks=2)
    state = svc.state()
    assert (state["present"], state["handshake"]) == (True, reply.hex())
    assert state["usb_driver"] == "ch341"
    svc.retry_probe()
    assert svc.state()["handshake"] is None


def test_a_suspend_before_the_rebind_cancels_it(tmp_path):
    usb = Usb(_mk(tmp_path), driver=None, tty=None)
    holder = {}

    svc, clock, logs = build(tmp_path, usb)
    real = svc._log
    svc._log = lambda level, message, **f: (real(level, message, **f), holder["svc"].suspend(lambda: None) if message == "no_tty" else None)
    holder["svc"] = svc
    advance(svc, clock)
    assert usb.rebinds == []


def test_a_link_opened_while_unloading_is_closed_not_stored(tmp_path):
    import threading

    usb = Usb(_mk(tmp_path))
    started, release = threading.Event(), threading.Event()
    links = []

    def slow(link):
        links.append(link)
        started.set()
        release.wait(5)
        return True

    svc, clock, _ = build(tmp_path, usb, handshake=slow)
    svc.set_scene("steady", {})
    clock.t += 1
    worker = threading.Thread(target=svc.tick)
    worker.start()
    assert started.wait(5)
    svc.stop()
    release.set()
    worker.join(5)
    assert svc.state()["present"] is False
    assert links[0].is_open is False
