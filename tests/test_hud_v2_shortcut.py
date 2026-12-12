import struct

from hud_v2.store import HudV2Store
from keyboard_shortcut import Chord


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
