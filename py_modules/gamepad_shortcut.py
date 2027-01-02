import fcntl
from pathlib import Path
import struct

from evdev_events import events, supports_key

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
# uhid Decks InputPlumber feeds to Steam on machines without a layout above. It grabs the real pad, which then stays
# silent for every other reader. Legion ids are left out: their own hidraw still answers, and both would fire twice.
_INPUTPLUMBER_DECKS = {f"0003:000028DE:0000{product}" for product in ("12F0", "12FA", "12FC", "12FD")}
_BUTTONS = {
    304: "A", 305: "B", 306: "C", 307: "X", 308: "Y", 309: "Z",
    310: "L1", 311: "R1", 312: "L2", 313: "R2", 314: "View", 315: "Menu",
    316: "Guide", 317: "L3", 318: "R3", 544: "Up", 545: "Down", 546: "Left", 547: "Right",
    **{704 + i: f"Extra{i + 1}" for i in range(40)},
}
_NAMES = set(_BUTTONS.values()) | {key for layout in (_DECK, _GO, _GO_S) for row in layout.values() for key in row if key}


def valid_pad(value):
    if not isinstance(value, str) or not value.startswith("Pad:") or len(value) > 160:
        return False
    keys = value[4:].split("+")
    return len(keys) == len(set(keys)) and _NAMES.issuperset(keys)


def _hid_id(node):
    lines = (node / "device/uevent").read_text().splitlines()
    return next((line[7:] for line in lines if line.startswith("HID_ID=")), "")


def _layout(node, hid):
    device = node / "device"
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
    native = set()
    virtual = []
    for node in Path("/sys/class/hidraw").glob("hidraw*"):
        try:
            hid = _hid_id(node)
            if hid in _INPUTPLUMBER_DECKS:
                virtual.append("/dev/" + node.name)
                continue
            layout = _layout(node, hid)
            if layout:
                native.add((node / "device").resolve().parents[1])
                yield "/dev/" + node.name, layout
        except OSError:
            continue
    if not native:
        yield from ((path, _DECK) for path in virtual)
    for node in Path("/sys/class/input").glob("event*"):
        try:
            # Steam and InputPlumber may mirror the same press on a virtual Xbox pad.
            path = node.resolve()
            if "/virtual/input/" in str(path) or not native.isdisjoint(path.parents):
                continue
            if supports_key(node, 304):  # BTN_GAMEPAD
                yield "/dev/input/" + node.name, None
        except OSError:
            continue


class PadChord:
    def __init__(self, value, layout, preview=None):
        self.preview = preview
        self.target = set(value[4:].split("+")) if value else None
        self.layout = layout
        self.previous = None
        self.ready = False
        self.blocked = False
        self.pending = None
        self.down = set()
        self.latched = False
        self.dropped = False
        self.triggers = {}

    def feed(self, buttons):
        if self.blocked or not self.ready:
            self.ready = True
            self.latched = bool(buttons) if self.target is None else self.target <= buttons
        if self.latched:
            self.latched = bool(buttons) if self.target is None else not buttons.isdisjoint(self.target)
        elif self.target:
            if self.target <= buttons:
                self.latched = True
                return buttons == self.target
        elif buttons:
            if not self.pending or len(buttons) > len(self.pending):
                self.pending = buttons
                if self.preview:
                    self.preview(self._chord())
        elif self.pending:
            chord = self._chord()
            self.pending = None
            return chord
        return None

    def _chord(self):
        return "Pad:" + "+".join(sorted(self.pending))

    def matches(self, fd, data):
        if self.layout:
            if self.layout is _DECK and (len(data) != 64 or data[:4] != b"\x01\x00\x09\x40"):
                return
            if self.layout is _GO and (len(data) < 60 or data[0] != 4 or data[2] != 0x74):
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
        for kind, code, value in events(self, fd, data):
            if kind == 1 and code in _BUTTONS:
                (self.down.add if value else self.down.discard)(_BUTTONS[code])
            elif kind == 3:
                self._axis(code, value)
            elif kind == 0 and code == 0:
                result = self.feed(self.down.copy())
                if result:
                    yield result

    def _axis(self, code, value):
        if code in (16, 17):
            pair = ("Left", "Right") if code == 16 else ("Up", "Down")
            self.down.difference_update(pair)
            if value:
                self.down.add(pair[value > 0])
        elif code in self.triggers:
            (self.down.add if value >= self.triggers[code] else self.down.discard)("L2" if code == 2 else "R2")

    def sync(self, fd):
        bits = int.from_bytes(fcntl.ioctl(fd, 0x80604518, bytes(96)), "little")
        self.down = {name for key, name in _BUTTONS.items() if bits & (1 << key)}
        axes = int.from_bytes(fcntl.ioctl(fd, 0x80084523, bytes(8)), "little")
        # Z/RZ may be the right stick. Accept triggers only alongside separate RX/RY axes.
        self.triggers.clear()
        for code in (16, 17, 2, 5):
            if not axes & (1 << code):
                continue
            value, minimum, maximum = struct.unpack_from("iii", fcntl.ioctl(fd, 0x80184540 + code, bytes(24)))
            if code in (2, 5):
                if axes & 0x18 != 0x18 or minimum < 0 or maximum <= minimum:
                    continue
                self.triggers[code] = minimum + (maximum - minimum + 1) // 2
            self._axis(code, value)
        self.ready = False
        self.pending = None
        self.feed(self.down.copy())
