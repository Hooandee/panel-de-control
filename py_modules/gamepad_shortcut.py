import fcntl
from pathlib import Path
import struct


# Each row starts at bit zero of its byte. Skip capacitive contact and motion.
_DECK = {
    8: ("R2", "L2", "R1", "L1", "Y", "B", "X", "A"),
    9: ("Up", "Right", "Left", "Down", "View", "Steam", "Menu", "L5"),
    10: ("R5", "LeftPad", "RightPad", None, None, None, "L3"),
    11: (None, None, "R3"),
    13: (None, "L4", "R4"),
    14: (None, None, "QAM"),
}
_GO = {
    18: ("Right", "Left", "Down", "Up", "R3", "L3", "QAM", "Legion"),
    19: ("R2", "R1", "L2", "L1", "Y", "X", "B", "A"),
    20: ("Menu", "View", "M3", "M2", "M1", "Y3", "Y2", "Y1"),
}
_GO_S = {
    0: ("Legion", "QAM", "L3", "R3", "Up", "Down", "Left", "Right"),
    1: ("A", "B", "X", "Y", "L1", "L2", "R1", "R2"),
    2: ("Y1", "Y2", None, None, None, None, "View", "Menu"),
}
_BUTTONS = {
    304: "A", 305: "B", 306: "C", 307: "X", 308: "Y", 309: "Z",
    310: "L1", 311: "R1", 312: "L2", 313: "R2", 314: "View", 315: "Menu",
    316: "Guide", 317: "L3", 318: "R3", 544: "Up", 545: "Down", 546: "Left", 547: "Right",
    **{704 + i: f"Extra{i + 1}" for i in range(40)},
}
_NAMES = set(_BUTTONS.values()) | {key for layout in (_DECK, _GO, _GO_S) for row in layout.values() for key in row if key}
_EVENT = struct.Struct("llHHi")


def valid_pad(value):
    if not isinstance(value, str) or not value.startswith("Pad:") or len(value) > 160:
        return False
    keys = value[4:].split("+")
    return len(keys) == len(set(keys)) and _NAMES.issuperset(keys)


def _layout(node):
    device = node / "device"
    hid = next((line[7:] for line in (device / "uevent").read_text().splitlines() if line.startswith("HID_ID=")), "")
    interface = (device / "../bInterfaceNumber").read_text().strip()
    if interface == "02":
        if hid == "0003:000028DE:00001205":
            return _DECK
        if hid.startswith("0003:000017EF:") and hid[-4:] in ("6182", "6183", "6184", "6185", "61EB", "61EC", "61ED", "61EE"):
            return _GO
    if interface == "06" and hid in ("0003:00001A86:0000E310", "0003:00001A86:0000E311"):
        return _GO_S
    return None


def pads():
    for node in Path("/sys/class/hidraw").glob("hidraw*"):
        try:
            layout = _layout(node)
            if layout:
                yield "/dev/" + node.name, layout
        except OSError:
            continue
    for node in Path("/sys/class/input").glob("event*"):
        try:
            # Steam and InputPlumber may mirror the same press on a virtual Xbox pad.
            if "/virtual/input/" in str(node.resolve()):
                continue
            caps = (node / "device/capabilities/key").read_text().split()
            if len(caps) >= 5 and int(caps[-5], 16) & (1 << (304 - 256)):
                yield "/dev/input/" + node.name, None
        except OSError:
            continue


class PadChord:
    def __init__(self, value, layout):
        self.target = set(value[4:].split("+")) if value else None
        self.layout = layout
        self.previous = None
        self.ready = False
        self.pending = None
        self.down = set()
        self.latched = False

    def feed(self, buttons):
        if not self.ready:
            self.ready = True
            self.latched = bool(buttons)
        if self.latched:
            self.latched = bool(buttons) if self.target is None else not buttons.isdisjoint(self.target)
        elif self.target:
            if self.target <= buttons and self.target != buttons:
                self.latched = True
            elif buttons == self.target:
                self.latched = True
                return True
        elif buttons:
            if not self.pending or len(buttons) > len(self.pending):
                self.pending = buttons
        elif self.pending:
            chord = "Pad:" + "+".join(sorted(self.pending))
            self.pending = None
            return chord
        return None

    def matches(self, fd, data):
        if self.layout:
            if self.layout is _DECK and (len(data) != 64 or data[:4] != b"\x01\x00\x09\x40"):
                return
            if self.layout is _GO and (len(data) != 60 or data[0] != 4 or data[2] != 0x74):
                return
            if self.layout is _GO_S and len(data) != 32:
                return
            raw = data[8:15] if self.layout is _DECK else data[18:21] if self.layout is _GO else data[:3]
            if raw == self.previous:
                return
            buttons = {name for i, row in self.layout.items() for bit, name in enumerate(row)
                       if name and data[i] & (1 << bit)}
            result = self.feed(buttons)
            self.previous = raw
            if result:
                yield result
            return
        for _, _, kind, code, value in _EVENT.iter_unpack(data):
            if kind == 1 and code in _BUTTONS:
                (self.down.add if value else self.down.discard)(_BUTTONS[code])
            elif kind == 3 and code in (16, 17):
                pair = ("Left", "Right") if code == 16 else ("Up", "Down")
                self.down.difference_update(pair)
                if value:
                    self.down.add(pair[value > 0])
            elif kind == 3 and code in (2, 5):
                (self.down.add if value >= 128 else self.down.discard)("L2" if code == 2 else "R2")
            elif kind == 0 and code == 3:
                self.sync(fd)
            elif kind == 0 and code == 0:
                result = self.feed(self.down.copy())
                if result:
                    yield result

    def sync(self, fd):
        bits = int.from_bytes(fcntl.ioctl(fd, 0x80604518, bytes(96)), "little")
        self.down = {name for key, name in _BUTTONS.items() if bits & (1 << key)}
        self.ready = False
        self.pending = None
        self.feed(self.down.copy())
