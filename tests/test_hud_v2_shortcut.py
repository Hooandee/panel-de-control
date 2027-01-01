import os
import socket
import struct
import threading

import gamepad_shortcut
from gamepad_shortcut import PadChord, _DECK, _GO, _GO_S
from hud_v2.store import HudV2Store
from input_shortcut import Chord, ShortcutWatch


def test_deck_records_after_confirm_release_and_toggles_once_per_chord():
    def report(low=0, high=0):
        return struct.pack("<4s4xII48x", b"\x01\x00\x09\x40", low, high)

    def play(chord, frames):
        return [event for frame in frames for event in chord.matches(None, frame)]

    a = report(128)
    idle = report()
    left, pair, right = report(high=1 << 9), report(high=3 << 9), report(high=1 << 10)
    gesture = [left, pair, pair, right, idle]
    previews = []
    recording = PadChord(None, _DECK, previews.append)
    assert play(recording, [a, a, idle, *gesture]) == ["Pad:L4+R4"]
    assert previews == ["Pad:L4", "Pad:L4+R4"]
    watch = PadChord("Pad:L4+R4", _DECK)
    assert play(watch, [pair, right, idle, *gesture, *gesture]) == [True, True]
    assert play(watch, [a, report(128, 3 << 9), idle]) == []


def test_legion_reports_separate_the_extra_buttons_and_ignore_other_reports():
    go = PadChord(None, _GO)
    # As an 83E1 sends it at rest.
    frame = bytearray.fromhex("043c740100640464040101010202808a8080" + "00" * 6 + "02800000000080808080" + "00" * 30)
    assert len(frame) == 64
    assert not list(go.matches(None, frame))
    frame[20] = 0x88
    assert not list(go.matches(None, frame))
    assert not list(go.matches(None, bytes(60)))
    frame[20] = 0
    assert list(go.matches(None, frame)) == ["Pad:M2+Y1"]
    small = PadChord(None, _GO_S)
    assert not list(small.matches(None, bytes(32)))
    assert not list(small.matches(None, b"\0\0\3" + bytes(29)))
    assert list(small.matches(None, bytes(32))) == ["Pad:Y1+Y2"]


def test_disconnect_releases_capture_without_losing_other_controllers_key_up():
    def frame(key, value):
        return struct.pack("llHHi", 0, 0, 1, key, value) + struct.pack("llHHi", 0, 0, 0, 0, 0)

    results = []
    watch = ShortcutWatch(None, results.append)
    left, right = PadChord(None, None), PadChord(None, None)
    right.feed(set())
    watch._consume(left, 1, frame(304, 1))
    watch._consume(right, 2, frame(311, 1))
    watch._consume(left, 1, frame(304, 0))
    watch._reset_capture()
    watch._consume(left, 1, frame(307, 1))
    watch._consume(left, 1, frame(307, 0))
    assert results == ["Pad:X"]


def test_generic_pad_uses_a_single_controller_and_one_complete_frame():
    def frames(device, events):
        data = b"".join(struct.pack("llHHi", 0, 0, *event) for event in [*events, (0, 0, 0)])
        return list(device.matches(None, data))

    first, second = PadChord("Pad:Left+R1", None), PadChord("Pad:Left+R1", None)
    for pad in (first, second):
        assert frames(pad, []) == []
    assert frames(first, [(3, 16, -1)]) == []
    assert frames(second, [(1, 311, 1)]) == []
    assert frames(first, [(1, 311, 1)]) == [True]
    assert frames(first, [(1, 311, 2)]) == []


def test_resync_discards_stale_presses_and_restores_held_axes(monkeypatch):
    def ioctl(_fd, request, _data):
        if request == 0x80604518:
            return bytes(96)
        if request == 0x80084523:
            return sum(1 << axis for axis in (2, 3, 4, 5, 16)).to_bytes(8, "little")
        return struct.pack("6i", -1 if request == 0x80184550 else 0, 0, 1023, 0, 0, 0)

    monkeypatch.setattr("fcntl.ioctl", ioctl)
    watch = PadChord("Pad:Left+L2", None)
    watch.sync(0)
    pack = struct.Struct("llHHi").pack
    report = pack(0, 0, 0, 0, 0)
    trigger = pack(0, 0, 3, 2, 640)
    assert not list(watch.matches(0, pack(0, 0, 0, 3, 0) + trigger + report))
    assert not list(watch.matches(0, pack(0, 0, 3, 2, 260) + report))
    assert list(watch.matches(0, trigger + report)) == [True]


def test_generic_pad_does_not_record_the_right_stick():
    recording = PadChord(None, None)
    recording.feed(set())
    for z in (32768, 65535, 0):
        data = struct.pack("llHHi", 0, 0, 3, 2, z) + struct.pack("llHHi", 0, 0, 0, 0, 0)
        assert not list(recording.matches(None, data))


def test_chord_needs_exact_modifiers_and_a_new_press():
    chord = Chord("Ctrl+Shift+H")
    assert not chord.feed(35, 1)
    chord.feed(35, 0)
    chord.feed(97, 1)
    chord.feed(42, 1)
    chord.feed(56, 1)
    assert not chord.feed(35, 1)
    chord.feed(35, 0)
    chord.feed(56, 0)
    assert chord.feed(35, 1)
    assert not chord.feed(35, 2)
    assert not chord.feed(35, 1)
    assert not chord.feed(35, 0)
    assert chord.feed(35, 1)


def test_ctrl_held_when_leaving_the_menu(monkeypatch):
    monkeypatch.setattr("fcntl.ioctl", lambda *_: (1 << 29).to_bytes(16, "little"))
    single, combo = Chord("H"), Chord("Ctrl+H")
    for chord in (single, combo):
        chord.sync(0)
    assert not single.feed(35, 1)
    assert combo.feed(35, 1)


def test_dropped_events_are_ignored_until_resync(monkeypatch):
    monkeypatch.setattr("fcntl.ioctl", lambda *_: bytes(16))
    chord = Chord("H")
    pack = struct.Struct("llHHi").pack
    dropped = pack(0, 0, 0, 3, 0)
    press = pack(0, 0, 1, 35, 1)
    report = pack(0, 0, 0, 0, 0)
    assert not list(chord.matches(0, dropped + press))
    assert list(chord.matches(0, press + report + press)) == [35]


def test_single_key_and_separate_devices():
    keyboard = Chord("F10")
    other = Chord("F10")
    keyboard.feed(29, 1)
    assert not keyboard.feed(68, 1)
    assert other.feed(68, 1)


def test_shortcut_round_trip_without_cached_settings(tmp_path):
    path = str(tmp_path / "hud_v2.json")
    store = HudV2Store(path)
    old = store.save({"mode": "v2", "active": "gallery:fluidez", "enabled": True})
    assert "shortcut" not in old
    store.save({**old, "shortcut": "Ctrl+Shift+H"})
    assert HudV2Store(path).load() == {**old, "shortcut": "Ctrl+Shift+H"}
    store.save(old)
    assert HudV2Store(path).load() == old


def _sysfs(tmp_path, monkeypatch, hidraws, events):
    def node(kind, name, device):
        device.mkdir(parents=True, exist_ok=True)
        entry = tmp_path / "sys/class" / kind / name
        entry.mkdir(parents=True)
        (entry / "device").symlink_to(device)
        return device

    for name, (path, hid_id, interface) in hidraws.items():
        device = node("hidraw", name, tmp_path / "sys/devices" / path)
        (device / "uevent").write_text(f"DRIVER=hid-generic\nHID_ID={hid_id}\n")
        if interface:
            (device.parent / "bInterfaceNumber").write_text(interface + "\n")
    for name, path in events.items():
        device = tmp_path / "sys/devices" / path
        (device / "capabilities").mkdir(parents=True)
        (device / "capabilities/key").write_text("7cdb000000000000 0 0 0 0\n")
        real = device / name
        real.mkdir()
        (real / "device").symlink_to(device)
        links = tmp_path / "sys/class/input"
        links.mkdir(parents=True, exist_ok=True)
        (links / name).symlink_to(real)
    monkeypatch.setattr(gamepad_shortcut, "Path", lambda path: tmp_path / str(path).lstrip("/"))


_USB = "pci0000:00/0000:00:08.1/usb1/1-4"
_UHID = "virtual/misc/uhid"


def test_inputplumber_pad_replaces_the_grabbed_one(tmp_path, monkeypatch):
    # RC73XA on SteamOS: InputPlumber grabs the real pad (event15) and Steam reads its uhid Deck.
    _sysfs(tmp_path, monkeypatch, {
        "hidraw5": (f"{_USB}/1-4:1.5/0003:0B05:1B4C.0006", "0003:00000B05:00001B4C", "05"),
        "hidraw7": (f"{_UHID}/0003:28DE:12FD.0008", "0003:000028DE:000012FD", None),
    }, {
        "event15": f"{_USB}/1-4:1.5/0003:0B05:1B4C.0006/input/input15",
        "event20": f"{_UHID}/0005:045E:0B13.0009/input/input20",
        "event21": "virtual/input/input21",
    })
    found = dict(gamepad_shortcut.pads())
    assert found == {"/dev/hidraw7": _DECK, "/dev/input/event15": None, "/dev/input/event20": None}

    recording = PadChord(None, found["/dev/hidraw7"])
    idle = b"\x01\x00\x09\x40" + bytes(60)
    l1_r1 = idle[:8] + bytes([0b1100]) + idle[9:]
    assert [event for frame in (idle, l1_r1, idle) for event in recording.matches(None, frame)] == ["Pad:L1+R1"]


def test_inputplumber_pad_is_ignored_next_to_a_native_one(tmp_path, monkeypatch):
    _sysfs(tmp_path, monkeypatch, {
        "hidraw2": (f"{_USB}/1-4:1.2/0003:28DE:1205.0003", "0003:000028DE:00001205", "02"),
        "hidraw7": (f"{_UHID}/0003:28DE:12F0.0008", "0003:000028DE:000012F0", None),
    }, {})
    assert dict(gamepad_shortcut.pads()) == {"/dev/hidraw2": _DECK}


def test_a_native_pad_that_appears_later_replaces_the_virtual_one(monkeypatch):
    idle = b"\x01\x00\x09\x40" + bytes(60)
    l1_r1 = idle[:8] + bytes([0b1100]) + idle[9:]
    # Datagrams keep one report per read, as hidraw does.
    virtual, native = (socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM) for _ in range(2))
    found = [("virtual", _DECK)]
    opened = []
    monkeypatch.setattr("input_shortcut.pads", lambda: list(found))
    presses = []
    watch = ShortcutWatch("Pad:L1+R1", lambda: presses.append(1))

    def open_pad(path, layout):
        opened.append(path)
        return os.dup((virtual if path == "virtual" else native)[0].fileno()), PadChord("Pad:L1+R1", layout)

    monkeypatch.setattr(watch, "_open", open_pad)
    clock = [0.0]
    monkeypatch.setattr("input_shortcut.time.monotonic", lambda: clock[0])

    def until(done):
        for _ in range(300):
            if done():
                return
            threading.Event().wait(0.01)
        raise AssertionError("timed out")

    thread = threading.Thread(target=watch._run, daemon=True)
    thread.start()
    try:
        until(lambda: opened == ["virtual"])
        found[:] = [("native", _DECK)]
        clock[0] = 10.0
        until(lambda: "native" in opened)
        for _, pad in (virtual, native):
            for frame in (idle, l1_r1, idle):
                pad.send(frame)
        until(lambda: presses)
        threading.Event().wait(0.3)
        assert presses == [1] and watch.connected == 1
    finally:
        watch.stop.set()
        thread.join(2)
        for pad in (*virtual, *native):
            pad.close()
