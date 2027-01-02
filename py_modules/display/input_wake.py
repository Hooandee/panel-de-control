"""Raw input watch that lights the panel without waiting for Steam's activity signal (seconds
late). Touch, keys and most handheld pads are evdev. Valve-protocol controllers (Steam Deck,
Legion Go S) are read by Steam over hidraw while their evdev node stays silent, so their state
reports are parsed too; hidraw is not exclusive. Blocking: call off the event loop."""

import fcntl
import os
import re
import select
import struct
import threading
import time

EV_KEY, EV_REL, EV_ABS, EV_SW = 0x01, 0x02, 0x03, 0x05
_EVIOCGRAB = 0x40044590
REL_X, REL_Y = 0x00, 0x01
BTN_SOUTH = 0x130
_EVENT = struct.Struct("llHHi")
_ABSINFO = struct.Struct("6i")
# Share of an axis' range a stick must travel, so drift never counts as input.
_TRAVEL = 0.08
# Counts a pointer must travel within the window, so a mouse trembling on a desk never counts as input.
_POINTER_TRAVEL = 12
_POINTER_WINDOW_S = 1.0
_VALVE_HID = "HID_ID=0003:000028DE:"
_VALVE_STATE = 0x09
# Valve controllers stream ~250 reports/s at rest: drain in batches, not per report.
_HIDRAW_PACE_S = 0.05


def _eviocgabs(code):
    return (2 << 30) | (_ABSINFO.size << 16) | (ord("E") << 8) | (0x40 + code)


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def valve_report_input(report, previous):
    """(is_input, (buttons, rest)): a newly pressed button or a stick/trigger moved from where it
    was on opening; never the IMU. The first report after opening is only the baseline, so a held
    button, a resting thumb on a capacitive stick or a drifting stick never counts by itself."""
    if len(report) < 56 or report[2] != _VALVE_STATE:
        return False, previous
    buttons = int.from_bytes(report[8:16], "little")
    axes = struct.unpack_from("<2H4h", report, 44)
    if previous is None:
        return False, (buttons, axes)
    held, rest = previous
    # A stick held while opening is not at rest: follow it back towards its centre.
    rest = tuple(min(start, value, key=abs) for start, value in zip(rest, axes))
    limit = 32767 * _TRAVEL
    moved = any(abs(value - start) > limit for value, start in zip(axes, rest))
    return bool(buttons & ~held) or moved, (buttons, rest)


def _is_gamepad(key_capabilities):
    words = key_capabilities.split()
    try:
        return bool(int(words[-1 - BTN_SOUTH // 64], 16) & (1 << BTN_SOUTH % 64))
    except (IndexError, ValueError):
        return False


# A controller shows several interfaces: they share its USB device, or its HID device when there is no USB one.
_USB_DEVICE = re.compile(r".*/usb\d+(?:/[\d.-]+)+(?=/[\d.-]+:\d+\.\d+(?:/|$))")
_HID_DEVICE = re.compile(r".*?/[0-9A-F]{4}:[0-9A-F]{4}:[0-9A-F]{4}\.[0-9A-F]{4,}(?=/|$)")


def _controller(path):
    path = os.path.realpath(path)
    device = _USB_DEVICE.match(path) or _HID_DEVICE.match(path)
    return device.group() if device else path


def _made_by_a_program(pad):
    # Bluetooth controllers also come through uhid, under the same virtual folder.
    return "/devices/virtual/" in pad and "/0005:" not in pad


class InputWake:
    def __init__(self, dev="/dev", sys_class="/sys/class", ioctl=fcntl.ioctl, sleep=time.sleep):
        self._dev = dev
        self._sys = sys_class
        self._ioctl = ioctl
        self._sleep = sleep
        self._evdev = {}
        self._hidraw = {}
        self._axes = {}
        self._pads = {}
        self._out_of_reach = set()
        self._steam_pads = set()
        self._pointers = {}
        self._heard = set()
        self._unreadable = set()
        # `close` from the event loop must not pull fds out from under a running `wait`.
        self._lock = threading.Lock()

    def _open(self, path):
        try:
            return os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return None

    def open(self):
        with self._lock:
            self._close()
            self._out_of_reach, self._steam_pads = set(), set()
            inputs = os.path.join(self._sys, "input")
            for name in sorted(os.listdir(inputs)) if os.path.isdir(inputs) else []:
                base = os.path.join(inputs, name, "device")
                try:
                    ev = int(_read(os.path.join(base, "capabilities/ev")).split()[-1], 16)
                except (IndexError, ValueError):
                    continue
                if name.startswith("event") and ev & (1 << EV_KEY) and not ev & (1 << EV_SW):
                    fd = self._open(os.path.join(self._dev, "input", name))
                    pad = _controller(base) if _is_gamepad(_read(os.path.join(base, "capabilities/key"))) else None
                    if pad and _read(os.path.join(base, "id/vendor")) == "28de":
                        self._steam_pads.add(pad)
                    if fd is not None:
                        self._evdev[fd] = _read(os.path.join(base, "name")) or name
                        if pad:
                            self._pads[fd] = pad
                    elif pad:
                        self._out_of_reach.add(pad)
            hid = os.path.join(self._sys, "hidraw")
            for name in sorted(os.listdir(hid)) if os.path.isdir(hid) else []:
                if _VALVE_HID in _read(os.path.join(hid, name, "device/uevent")):
                    fd = self._open(os.path.join(self._dev, name))
                    if fd is not None:
                        self._hidraw[fd] = None
                        self._pads[fd] = _controller(os.path.join(hid, name, "device"))
            self._heard &= set(self._pads.values())
            self._unreadable &= set(self._pads.values())
            return len(self._evdev) + len(self._hidraw)

    def hears_gamepad(self):
        """Whether silence here means nobody is playing: a gamepad has been heard, none sends reports that cannot be
        read, and each one a program took over has a virtual one that can be read instead. Call it during silence."""
        with self._lock:
            pads = set(self._pads.values())
            if self._unreadable or not self._heard & pads:
                return False
            by_report = {self._pads[fd] for fd in self._hidraw if fd in self._pads}
            silenced = self._out_of_reach - by_report
            silenced |= {pad for fd, pad in list(self._pads.items()) if pad not in by_report and self._taken(fd)}
            if silenced & self._heard:
                return False
            # Steam's own virtual gamepads only move inside a game: they stand for nobody.
            stand_ins = [pad for pad in pads - silenced
                         if _made_by_a_program(pad) and (pad in by_report or pad not in self._steam_pads)]
            return sum(not _made_by_a_program(pad) for pad in silenced) <= len(stand_ins)

    def _taken(self, fd):
        try:
            self._ioctl(fd, _EVIOCGRAB, 1)
        except OSError:
            return True
        try:
            self._ioctl(fd, _EVIOCGRAB, 0)
        except OSError:
            self._drop(fd)  # Closing it is the other way to let go.
            return True
        return False

    def close(self):
        with self._lock:
            self._close()

    def _close(self):
        for fd in [*self._evdev, *self._hidraw]:
            self._drop(fd)

    def _drop(self, fd):
        self._evdev.pop(fd, None)
        self._hidraw.pop(fd, None)
        self._pads.pop(fd, None)
        self._pointers.pop(fd, None)
        self._axes = {k: v for k, v in self._axes.items() if k[0] != fd}
        try:
            os.close(fd)
        except OSError:
            pass

    def _reads(self, fd, size):
        """Yield pending chunks; an unplugged node (readable forever) is dropped, not spun on."""
        while True:
            try:
                data = os.read(fd, size)
            except BlockingIOError:
                return
            except OSError:
                self._drop(fd)
                return
            if not data:
                return
            yield data

    def _axis_moved(self, fd, code, value):
        if (fd, code) not in self._axes:
            try:
                rest, lo, hi = _ABSINFO.unpack(self._ioctl(fd, _eviocgabs(code), bytes(_ABSINFO.size)))[:3]
                self._axes[(fd, code)] = (rest, max(1, hi - lo))
            except OSError:
                self._axes[(fd, code)] = None
        axis = self._axes[(fd, code)]
        return axis is not None and abs(value - axis[0]) > axis[1] * _TRAVEL

    def _pointer_moved(self, fd, code, value):
        if code not in (REL_X, REL_Y):
            return bool(value)
        now = time.monotonic()
        since, travel = self._pointers.get(fd, (now, 0))
        if now - since > _POINTER_WINDOW_S:
            since, travel = now, 0
        travel += abs(value)
        self._pointers[fd] = (since, travel)
        return travel >= _POINTER_TRAVEL

    def _evdev_input(self, fd):
        for data in self._reads(fd, _EVENT.size * 64):
            for offset in range(0, len(data) - _EVENT.size + 1, _EVENT.size):
                _, _, kind, code, value = _EVENT.unpack_from(data, offset)
                if (
                    (kind == EV_KEY and value == 1)
                    or (kind == EV_ABS and self._axis_moved(fd, code, value))
                    or (kind == EV_REL and self._pointer_moved(fd, code, value))
                ):
                    return True
        return False

    def _hidraw_input(self, fd):
        found = False
        for report in self._reads(fd, 64):
            if len(report) >= 56 and fd in self._pads:
                trust = self._unreadable.discard if report[2] == _VALVE_STATE else self._unreadable.add
                trust(self._pads[fd])
            pressed, self._hidraw[fd] = valve_report_input(report, self._hidraw.get(fd))
            found = found or pressed
        return found

    def wait(self, timeout):
        """Label of the first deliberate input within `timeout`, else None."""
        with self._lock:
            deadline = time.monotonic() + timeout
            while True:
                fds = [*self._evdev, *self._hidraw]
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    ready = select.select(fds, [], [], remaining)[0] if fds else None
                except (OSError, ValueError):
                    ready = None
                if ready is None:
                    self._sleep(remaining)
                    return None
                for fd in ready:
                    if fd in self._evdev and self._evdev_input(fd):
                        source = self._evdev.get(fd, "input")
                    elif fd in self._hidraw and self._hidraw_input(fd):
                        source = "Valve controller"
                    else:
                        continue
                    if fd in self._pads:
                        self._heard.add(self._pads[fd])
                    return source
                if time.monotonic() >= deadline:
                    return None
                if any(fd in self._hidraw for fd in ready):
                    self._sleep(_HIDRAW_PACE_S)
