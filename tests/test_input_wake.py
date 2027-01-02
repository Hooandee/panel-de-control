import os
import struct

import pytest

import display.input_wake as iw
from display.input_wake import EV_ABS, EV_KEY, EV_REL, InputWake, valve_report_input

_EVENT = struct.Struct("llHHi")
ABS_X, BTN_SOUTH, BTN_TOUCH = 0x00, 0x130, 0x14A


def _evdev(tmp_path, name, label, ev_bits, events=()):
    base = tmp_path / "sys" / "input" / name / "device"
    (base / "capabilities").mkdir(parents=True)
    (base / "capabilities" / "ev").write_text(f"{ev_bits:x}\n")
    (base / "name").write_text(label + "\n")
    (tmp_path / "dev" / "input").mkdir(parents=True, exist_ok=True)
    (tmp_path / "dev" / "input" / name).write_bytes(b"".join(_EVENT.pack(0, 0, *e) for e in events))


def _report(buttons=0, sticks=(0, 0, 0, 0), triggers=(0, 0), imu=0):
    r = bytearray(64)
    r[0], r[2], r[3] = 0x01, 0x09, 0x40
    r[8:16] = buttons.to_bytes(8, "little")
    struct.pack_into("<6h", r, 24, *([imu] * 6))
    struct.pack_into("<2H", r, 44, *triggers)
    struct.pack_into("<4h", r, 48, *sticks)
    return bytes(r)


def _hidraw(tmp_path, name, hid_id, reports=()):
    node = tmp_path / "sys" / "hidraw" / name / "device"
    node.mkdir(parents=True)
    (node / "uevent").write_text(f"HID_ID=0003:{hid_id}\n")
    (tmp_path / "dev").mkdir(exist_ok=True)
    (tmp_path / "dev" / name).write_bytes(b"".join(reports))


def _watch(tmp_path, slept=None):
    absinfo = struct.Struct("6i").pack(0, -32768, 32767, 0, 0, 0)
    return InputWake(str(tmp_path / "dev"), str(tmp_path / "sys"), ioctl=lambda *a: absinfo,
                     sleep=(slept.append if slept is not None else lambda s: None))


def test_touch_press_wakes_but_a_release_does_not(tmp_path):
    _evdev(tmp_path, "event7", "FTS3528", 0x1B, [(EV_KEY, BTN_TOUCH, 1)])
    _evdev(tmp_path, "event2", "pad", 0x20000B, [(EV_KEY, BTN_SOUTH, 0)])
    watch = _watch(tmp_path)
    assert watch.open() == 2
    assert watch.wait(0) == "FTS3528"


def test_stick_drift_is_ignored_but_a_push_counts(tmp_path):
    _evdev(tmp_path, "event2", "drifting", 0x20000B, [(EV_ABS, ABS_X, 2000)])
    _evdev(tmp_path, "event3", "pushed", 0x20000B, [(EV_ABS, ABS_X, 20000)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "pushed"


def test_only_a_gamepad_proves_that_silence_means_idle(tmp_path):
    _evdev(tmp_path, "event7", "FTS3528", 0x1B, [(EV_KEY, BTN_TOUCH, 1)])
    keys = tmp_path / "sys" / "input" / "event7" / "device" / "capabilities" / "key"
    keys.write_text("400 0 0 0 0 0\n")
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "FTS3528" and not watch.hears_gamepad()

    _evdev(tmp_path, "event8", "pad", 0x20000B, [(EV_KEY, BTN_SOUTH, 1)])
    keys = tmp_path / "sys" / "input" / "event8" / "device" / "capabilities" / "key"
    keys.write_text("7fdb000000000000 0 0 0 0\n")
    (tmp_path / "dev" / "input" / "event7").write_bytes(b"")
    watch.open()
    assert watch.wait(0) == "pad" and watch.hears_gamepad()


def _pad(tmp_path, name, events):
    _evdev(tmp_path, name, name, 0x20000B, events)
    (tmp_path / "sys" / "input" / name / "device" / "capabilities" / "key").write_text("7fdb000000000000 0 0 0 0\n")


def test_a_gamepad_another_program_takes_over_no_longer_proves_silence(tmp_path):
    _pad(tmp_path, "event8", [(EV_KEY, BTN_SOUTH, 1)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "event8" and watch.hears_gamepad()
    plain, calls = watch._ioctl, []

    def grabbed(fd, request, arg):
        calls.append(request)
        if request == iw._EVIOCGRAB:
            raise OSError(16, "Device or resource busy")
        return plain(fd, request, arg)

    watch._ioctl = grabbed
    watch.open()
    assert not watch.hears_gamepad() and calls == [iw._EVIOCGRAB]

    _pad(tmp_path, "event9", [(EV_KEY, BTN_SOUTH, 1)])
    (tmp_path / "dev" / "input" / "event8").write_bytes(b"")
    watch.open()
    assert watch.wait(0) == "event9" and not watch.hears_gamepad()


def _machine(tmp_path, *interfaces):
    """Lay out evdev gamepads and Valve hidraw nodes as the kernel does: (node, device folder, vendor)."""
    for node, folder, vendor in interfaces:
        base = tmp_path / "devices" / folder
        if node.startswith("hidraw"):
            base.mkdir(parents=True, exist_ok=True)
            (base / "uevent").write_text("HID_ID=0003:000028DE:00001205\n")
        else:
            (base / "capabilities").mkdir(parents=True)
            (base / "id").mkdir()
            (base / "capabilities" / "ev").write_text("20000b\n")
            (base / "capabilities" / "key").write_text("7fdb000000000000 0 0 0 0\n")
            (base / "name").write_text(node + "\n")
            (base / "id" / "vendor").write_text(vendor + "\n")
        link = tmp_path / "sys" / ("hidraw" if node.startswith("hidraw") else "input") / node
        link.mkdir(parents=True)
        (link / "device").symlink_to(base)
        dev = tmp_path / "dev" / ("" if node.startswith("hidraw") else "input")
        dev.mkdir(parents=True, exist_ok=True)
        (dev / node).write_bytes(b"")


_USB = "pci0000:00/0000:00:14.0/usb1/1-{0}/1-{0}:1.{1}"
_CLAW = [("event5", _USB.format(5, 0) + "/input/input5", "0db0"), ("event9", "virtual/input/input9", "045e")]
_DECK = [("event5", _USB.format(3, 2) + "/0003:28DE:1205.0003/input/input5", "28de"),
         ("hidraw1", _USB.format(3, 0) + "/0003:28DE:1205.0001", "28de"),
         ("hidraw2", _USB.format(3, 2) + "/0003:28DE:1205.0003", "28de"),
         ("event9", "virtual/input/input9", "28de")]
_GO_S = [("event5", _USB.format(4, 0) + "/input/input5", "1a86"), ("event6", _USB.format(4, 1) + "/input/input6", "1a86"),
         ("event9", "virtual/misc/uhid/0003:28DE:12FF.0007/input/input9", "28de"),
         ("hidraw2", "virtual/misc/uhid/0003:28DE:12FF.0007", "28de")]
_EXTERNAL = ("event20", _USB.format(8, 0) + "/input/input20", "045e")


@pytest.mark.parametrize("hidden", ["taken over", "out of reach"])
@pytest.mark.parametrize(("machine", "played", "taken"), [
    (_CLAW, "event9", {"event5"}), (_DECK, "hidraw2", {"event5"}), (_GO_S, "hidraw2", {"event5", "event6", "event9"}),
], ids=["claw", "deck", "go_s"])
def test_another_gamepad_nobody_can_hear_hides_who_is_playing(tmp_path, machine, played, taken, hidden):
    _machine(tmp_path, *machine, _EXTERNAL)
    watch = _watch(tmp_path)
    plain = watch._ioctl

    def grabbed(fd, request, arg):
        if request == iw._EVIOCGRAB and watch._evdev[fd] in taken:
            raise OSError(16, "Device or resource busy")
        return plain(fd, request, arg)

    watch._ioctl = grabbed
    node = tmp_path / "dev" / ("" if played.startswith("hidraw") else "input") / played
    node.write_bytes(_report() + _report(buttons=1) if played.startswith("hidraw") else _EVENT.pack(0, 0, EV_KEY, BTN_SOUTH, 1))
    watch.open()
    assert watch.wait(0) and watch.hears_gamepad()

    if hidden == "taken over":
        taken = taken | {"event20"}
    else:
        (tmp_path / "dev" / "input" / "event20").unlink()
        watch.open()
    assert not watch.hears_gamepad()


def test_a_gamepad_that_cannot_be_let_go_is_closed_and_proves_nothing(tmp_path):
    _pad(tmp_path, "event8", [(EV_KEY, BTN_SOUTH, 1)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "event8"
    (fd,) = watch._pads

    def stuck(_fd, request, arg):
        if request == iw._EVIOCGRAB and not arg:
            raise OSError(5, "I/O error")

    watch._ioctl = stuck
    assert not watch.hears_gamepad() and not watch._pads
    with pytest.raises(OSError):
        os.fstat(fd)


def test_a_gamepad_is_only_checked_while_nothing_else_uses_its_descriptor(tmp_path):
    _pad(tmp_path, "event8", [(EV_KEY, BTN_SOUTH, 1)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "event8"
    held = []
    watch._ioctl = lambda *_args: held.append(watch._lock.locked())
    assert watch.hears_gamepad() and held == [True, True]


def test_a_gamepad_that_was_unplugged_no_longer_proves_silence(tmp_path):
    _pad(tmp_path, "event8", [(EV_KEY, BTN_SOUTH, 1)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "event8"
    (tmp_path / "dev" / "input" / "event8").unlink()
    watch.open()
    assert not watch.hears_gamepad()


def test_a_controller_whose_reports_cannot_be_read_hides_who_is_playing(tmp_path):
    _hidraw(tmp_path, "hidraw2", "000028DE:00001205", [_report(), _report(buttons=1)])
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) == "Valve controller" and watch.hears_gamepad()
    other = bytearray(_report())
    other[2] = 0x45
    _hidraw(tmp_path, "hidraw3", "000028DE:00001302", [bytes(other)])
    (tmp_path / "dev" / "hidraw2").write_bytes(b"")
    watch.open()
    assert watch.wait(0) is None and not watch.hears_gamepad()

    (tmp_path / "dev" / "hidraw3").write_bytes(_report() * 2)
    watch.open()
    assert watch.wait(0) is None and watch.hears_gamepad()


def test_moving_a_mouse_or_its_wheel_counts_but_a_trembling_one_does_not(tmp_path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(iw.time, "monotonic", lambda: clock[0])
    _evdev(tmp_path, "event4", "mouse", 0x17, [(EV_REL, 0, 3), (EV_REL, 1, -3)])
    node = tmp_path / "dev" / "input" / "event4"
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) is None
    clock[0] = 1.5
    with node.open("ab") as f:
        f.write(_EVENT.pack(0, 0, EV_REL, 0, 7))
    assert watch.wait(0) is None
    with node.open("ab") as f:
        f.write(_EVENT.pack(0, 0, EV_REL, 1, -6))
    assert watch.wait(0) == "mouse"
    with node.open("ab") as f:
        f.write(_EVENT.pack(0, 0, EV_REL, 8, -1))
    assert watch.wait(0) == "mouse"


def test_switches_and_keyless_sensors_are_not_watched(tmp_path):
    _evdev(tmp_path, "event1", "Lid Switch", 0x21, [(EV_KEY, 0, 1)])
    _evdev(tmp_path, "event5", "IMU", 0x9, [(EV_ABS, ABS_X, 30000)])
    assert _watch(tmp_path).open() == 0


def test_valve_controllers_wake_on_press_and_push_not_at_rest(tmp_path):
    _hidraw(tmp_path, "hidraw2", "000028DE:00001205", [_report(imu=v, sticks=(800, -900, 0, 0)) for v in (100, -2000)])
    _hidraw(tmp_path, "hidraw1", "00002808:00001015", [_report(buttons=1)])
    watch = _watch(tmp_path)
    assert watch.open() == 1 and watch.wait(0) is None
    (tmp_path / "dev" / "hidraw2").write_bytes(_report() + _report(buttons=1 << 7))
    watch.open()
    assert watch.wait(0) == "Valve controller"
    rest = valve_report_input(_report(), None)[1]
    assert valve_report_input(_report(sticks=(0, 12000, 0, 0)), rest)[0]
    assert valve_report_input(_report(triggers=(0, 20000)), rest)[0]
    held = valve_report_input(_report(buttons=1), None)
    assert not held[0] and not valve_report_input(_report(buttons=1), held[1])[0]


def test_a_drifting_valve_stick_is_not_input_but_moving_it_is(tmp_path):
    drift = _report(sticks=(0, 0, -4100, 300))
    _hidraw(tmp_path, "hidraw2", "000028DE:00001205", [drift, _report(sticks=(0, 0, -4500, 0)), drift])
    watch = _watch(tmp_path)
    for _rescan in range(3):
        watch.open()
        assert watch.wait(0) is None

    (tmp_path / "dev" / "hidraw2").write_bytes(drift + _report(sticks=(0, 0, 9000, 0)))
    watch.open()
    assert watch.wait(0) == "Valve controller"


def test_letting_go_of_a_valve_stick_held_on_opening_is_not_constant_input(tmp_path):
    centred = _report(sticks=(0, 0, 0, 0))
    _hidraw(tmp_path, "hidraw2", "000028DE:00001205", [_report(sticks=(20000, 0, 0, 0))] + [centred] * 3)
    watch = _watch(tmp_path)
    watch.open()
    assert watch.wait(0) is None

    state = next(iter(watch._hidraw.values()))
    assert valve_report_input(_report(sticks=(20000, 0, 0, 0)), state)[0]


def test_unplugged_device_is_dropped_and_an_empty_watch_sleeps(tmp_path, monkeypatch):
    _evdev(tmp_path, "event7", "touch", 0x1B)
    slept = []
    watch = _watch(tmp_path, slept)
    watch.open()

    def gone(fd, n):
        raise OSError(19, "No such device")

    monkeypatch.setattr(iw.os, "read", gone)
    assert watch.wait(0) is None
    assert watch.wait(0.25) is None
    assert slept and slept[-1] > 0
