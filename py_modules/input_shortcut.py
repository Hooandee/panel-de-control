import ctypes
import fcntl
import os
from pathlib import Path
import select
import struct
import threading
import time

from evdev_events import EVENT, events, supports_key
from gamepad_shortcut import PadChord, pads, valid_pad

_KEYS = {
    **dict(zip("1234567890", range(2, 12))),
    **dict(zip("QWERTYUIOP", range(16, 26))),
    **dict(zip("ASDFGHJKL", range(30, 39))),
    **dict(zip("ZXCVBNM", range(44, 51))),
    **{f"F{i}": code for i, code in enumerate([*range(59, 69), 87, 88, *range(183, 195)], 1)},
    "Space": 57, "Backspace": 14, "Enter": 28, "Tab": 15, "Insert": 110, "Delete": 111,
    "Home": 102, "End": 107, "PageUp": 104, "PageDown": 109, "Pause": 119,
    "ArrowUp": 103, "ArrowDown": 108, "ArrowLeft": 105, "ArrowRight": 106,
    "Minus": 12, "Equal": 13, "BracketLeft": 26, "BracketRight": 27, "Backslash": 43,
    "Semicolon": 39, "Quote": 40, "Backquote": 41, "Comma": 51, "Period": 52, "Slash": 53,
    **{f"Numpad{i}": code for i, code in enumerate([82, 79, 80, 81, 75, 76, 77, 71, 72, 73])},
}
_MODS = {"Ctrl": (29, 97), "Alt": (56, 100), "Shift": (42, 54), "Meta": (125, 126)}
_MODIFIER_CODES = {code for pair in _MODS.values() for code in pair}
_EV_KEY, _EV_MSC = 1, 4
_EVIOCSMASK = 0x40104593


def valid_shortcut(value):
    if valid_pad(value):
        return True
    if not isinstance(value, str) or len(value) > 40:
        return False
    *mods, key = value.split("+")
    return key in _KEYS and mods == [name for name in _MODS if name in mods]


class Chord:
    def __init__(self, value):
        *self.mods, key = value.split("+")
        self.key = _KEYS[key]
        self.down = set()
        self.dropped = False

    def sync(self, fd):
        # EVIOCGKEY: a modifier can already be held when game focus returns.
        bits = int.from_bytes(fcntl.ioctl(fd, 0x80104518, bytes(16)), "little")
        self.down = {code for code in _MODIFIER_CODES if bits & (1 << code)}

    def feed(self, code, value):
        if value == 0:
            self.down.discard(code)
            return False
        if value != 1 or code in self.down:
            return False
        if code != self.key and code not in _MODIFIER_CODES:
            return False
        self.down.add(code)
        return code == self.key and self.mods == [
            name for name, codes in _MODS.items() if not self.down.isdisjoint(codes)
        ]

    def matches(self, fd, data):
        for kind, code, value in events(self, fd, data):
            if kind == _EV_KEY and self.feed(code, value):
                yield self.key


def _open_keyboard(path, chord):
    key = chord.key
    if not supports_key(Path("/sys/class/input") / path.name, key):
        return None
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        # The kernel forwards only the trigger and modifiers. Exclude raw scan codes too.
        bits = (1 << key) | sum(1 << c for c in _MODIFIER_CODES)
        for kind, allowed in ((_EV_MSC, 0), (_EV_KEY, bits)):
            mask = ctypes.create_string_buffer(allowed.to_bytes(96, "little"))
            fcntl.ioctl(fd, _EVIOCSMASK, struct.pack("IIQ", kind, 96, ctypes.addressof(mask)))
        chord.sync(fd)
        return fd
    except Exception:
        os.close(fd)
        raise


class ShortcutWatch:
    def __init__(self, shortcut, notify, preview=None):
        self.preview = preview
        self.shortcut = shortcut
        self.gamepad = shortcut is None or shortcut.startswith("Pad:")
        self.notify = notify
        self.stop = threading.Event()
        self.connected = 0
        self.capturing = None
        # For the support diary: a pad another program grabs opens fine and never reports a button.
        self.sources: list[str] = []
        self.heard = False

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="input-shortcut").start()

    def _devices(self):
        if self.gamepad:
            yield from pads()
        else:
            for path in Path("/dev/input").glob("event*"):
                yield path, None

    def _open(self, path, layout):
        if not self.gamepad:
            chord = Chord(self.shortcut)
            return _open_keyboard(path, chord), chord
        chord = PadChord(self.shortcut, layout, self.preview)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not layout:
                chord.sync(fd)
            return fd, chord
        except OSError:
            os.close(fd)
            raise

    def _reset_capture(self):
        self.capturing = None
        if self.preview:
            self.preview("")

    def _consume(self, chord, fd, data):
        if self.shortcut is None:
            # Other pads must still process key releases while the first one owns the chord.
            chord.blocked = self.capturing is not None and chord is not self.capturing
        for result in chord.matches(fd, data):
            if self.shortcut is None:
                self.heard = True
                self.notify(result)
                return True
            self.notify()
        if self.shortcut is None:
            if chord.pending:
                self.heard = True
                self.capturing = chord
            elif self.capturing is chord:
                self._reset_capture()
        return False

    def _run(self):
        devices = {}
        poll = select.poll()
        scan_at = 0

        def close(fd):
            poll.unregister(fd)
            os.close(fd)
            if devices.pop(fd)[1] is self.capturing:
                self._reset_capture()
            self.connected = len(devices)

        try:
            while not self.stop.is_set():
                if time.monotonic() >= scan_at:
                    scan_at = time.monotonic() + 2
                    found = list(self._devices())
                    # A pad that appears later can replace one already open: reading both would fire twice.
                    wanted = {path for path, _ in found}
                    for fd in [fd for fd, (path, _) in devices.items() if path not in wanted]:
                        close(fd)
                    opened = {path for path, _ in devices.values()}
                    for path, layout in found:
                        if path in opened:
                            continue
                        try:
                            fd, chord = self._open(path, layout)
                        except OSError:
                            continue
                        if fd is not None:
                            devices[fd] = path, chord
                            name = os.path.basename(path)
                            if name not in self.sources:
                                self.sources.append(name)
                            poll.register(fd, select.POLLIN)
                    self.connected = len(devices)
                    if self.shortcut is None and not devices:
                        self.notify("unavailable")
                        return
                for fd, _ in poll.poll(250):
                    if self.stop.is_set():
                        return
                    try:
                        data = os.read(fd, EVENT.size * 64)
                        if data:
                            _, chord = devices[fd]
                            if self._consume(chord, fd, data):
                                return
                            continue
                    except BlockingIOError:
                        continue
                    except OSError:
                        pass
                    close(fd)
                    scan_at = 0
        finally:
            for fd in devices:
                os.close(fd)
            self.connected = 0
