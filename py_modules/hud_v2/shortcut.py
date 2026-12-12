"""Non-exclusive Linux keyboard shortcut for the running game."""

import ctypes
import fcntl
import glob
import os
import select
import struct
import threading
import time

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
_EVENT = struct.Struct("llHHi")
_EV_KEY = 1
_EVIOCSMASK = 0x40104593


def valid_shortcut(value):
    if not isinstance(value, str) or len(value) > 40:
        return False
    *mods, key = value.split("+")
    return key in _KEYS and mods == [name for name in _MODS if name in mods]


class Chord:
    def __init__(self, value):
        *self.mods, key = value.split("+")
        self.key = _KEYS[key]
        self.down = set()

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
        self.down.add(code)
        return code == self.key and self.mods == [
            name for name, codes in _MODS.items() if not self.down.isdisjoint(codes)
        ]


def _open_keyboard(path, chord):
    key = chord.key
    event = os.path.basename(path)
    with open(f"/sys/class/input/{event}/device/capabilities/key") as caps:
        words = caps.read().split()
        if len(words) <= key // 64 or not int(words[-1 - key // 64], 16) & (1 << (key % 64)):
            return None
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        # The kernel forwards only the trigger and modifiers. Exclude raw scan codes too.
        bits = (1 << key) | sum(1 << c for c in _MODIFIER_CODES)
        for kind, allowed in ((4, 0), (_EV_KEY, bits)):
            mask = ctypes.create_string_buffer(allowed.to_bytes(96, "little"))
            fcntl.ioctl(fd, _EVIOCSMASK, struct.pack("IIQ", kind, 96, ctypes.addressof(mask)))
        chord.sync(fd)
        return fd
    except Exception:
        os.close(fd)
        raise


class ShortcutWatch:
    def __init__(self, shortcut, notify):
        self.shortcut = shortcut
        self.notify = notify
        self.stop = threading.Event()
        self.connected = 0

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="hud-shortcut").start()

    def _run(self):
        devices = {}
        poll = select.poll()
        scan_at = 0
        try:
            while not self.stop.is_set():
                if time.monotonic() >= scan_at:
                    scan_at = time.monotonic() + 2
                    known = {path for path, _ in devices.values()}
                    for path in set(glob.glob("/dev/input/event*")) - known:
                        chord = Chord(self.shortcut)
                        try:
                            fd = _open_keyboard(path, chord)
                        except OSError:
                            continue
                        if fd is not None:
                            devices[fd] = path, chord
                            poll.register(fd, select.POLLIN)
                    self.connected = len(devices)
                for fd, _ in poll.poll(250):
                    try:
                        data = os.read(fd, _EVENT.size * 64)
                    except BlockingIOError:
                        continue
                    except OSError:
                        data = b""
                    if not data:
                        poll.unregister(fd)
                        os.close(fd)
                        del devices[fd]
                        self.connected = len(devices)
                        scan_at = 0
                        continue
                    chord = devices[fd][1]
                    for _, _, kind, code, value in _EVENT.iter_unpack(data):
                        if kind == _EV_KEY and chord.feed(code, value) and not self.stop.is_set():
                            self.notify()
                        elif kind == 0 and code == 3:  # SYN_DROPPED
                            try:
                                chord.sync(fd)
                            except OSError:
                                chord.down.clear()
        finally:
            for fd in devices:
                os.close(fd)
            self.connected = 0
