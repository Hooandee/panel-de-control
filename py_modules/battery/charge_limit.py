import glob
import os
import time

from device_quirks import fixed_charge_cap
from sysfs import read_int, read_str, write_str

_SUPPLY = "sys/class/power_supply"
_HWMON = "sys/class/hwmon"
_THRESHOLD = "charge_control_end_threshold"
_START_THRESHOLD = "charge_control_start_threshold"
# The firmware accepts a wider range, but a floor of 20 keeps the UI sane (a
# 5% cap would be a footgun) and a ceiling of 100 = "no limit".
_MIN = 20
_MAX = 100


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class ChargeLimitBackend:
    """Interface + no-op default (= the unsupported case).

    `adjustable` = the threshold is a settable percentage (show a slider). False
    for fixed firmware caps that are only on/off (Lenovo conservation mode).

    `fixed_percent` = where such a cap stops, when it is known. The kernel does not report it."""

    supported = False
    adjustable = True
    fixed_percent = None
    name = "unsupported"

    def get(self):
        return None

    def range(self):
        return (_MIN, _MAX)

    def capping(self):
        """Whether an on/off cap is on right now, whoever turned it on. None when it cannot be told."""
        return None

    def set(self, percent):
        return False

    def disable(self):
        return False


class NullChargeLimit(ChargeLimitBackend):
    """No charge-limit interface on this device — honest 'not supported'."""


class _FileChargeLimit(ChargeLimitBackend):
    """A single sysfs file holding the cap percent. Subclasses locate the file and
    define the 'no limit' sentinel (`_OFF`) written on disable. Writing needs root
    (the plugin runs as root); every `set`/`disable` reads back to confirm the
    write stuck."""

    _OFF = _MAX

    def __init__(self, path):
        self._path = path
        self.supported = path is not None

    def get(self):
        if not self.supported:
            return None
        return read_int(self._path)

    def _write(self, value):
        if not self.supported:
            return False
        if not write_str(self._path, value):
            return False
        return self.get() == value

    def set(self, percent):
        return self._write(_clamp(int(percent), _MIN, _MAX))

    def disable(self):
        return self._write(self._OFF)


class SysfsChargeLimit(_FileChargeLimit):
    """Standard `charge_control_end_threshold` (ASUS/Lenovo and any kernel exposing
    it under power_supply/BAT*). 100 = no cap."""

    _OFF = _MAX
    name = "sysfs-threshold"

    def __init__(self, root="/"):
        super().__init__(self._find(root))

    @staticmethod
    def _find(root):
        base = os.path.join(root, _SUPPLY)
        for d in sorted(glob.glob(os.path.join(base, "*"))):
            p = os.path.join(d, _THRESHOLD)
            if os.path.exists(p):
                return p
        return None


class QcomBattmgrChargeLimit(SysfsChargeLimit):
    """Snapdragon pmic-glink battery. The driver reports 0 until a limit is applied
    and returns success even when the charger firmware rejects the request, so a
    write that leaves the value unchanged means the firmware has no charge limit."""

    name = "qcom-battmgr"
    # The driver clamps the end threshold to 55-100.
    _MIN_END = 55
    _IGNORED_WRITES_TO_GIVE_UP = 2
    _NO_CAP_START = 95

    def __init__(self, root="/"):
        super().__init__(root)
        self._ignored_writes = 0
        if self.supported and "pmic-glink" not in (
            read_str(os.path.join(os.path.dirname(self._path), "uevent")) or ""
        ):
            self.supported = False

    def range(self):
        return (self._MIN_END, _MAX)

    def set(self, percent):
        value = _clamp(int(percent), self._MIN_END, _MAX)
        if not self._write(value):
            return False
        return value < _MAX or self._lift_resume_threshold()

    def _write(self, value):
        before = self.get()
        if super()._write(value):
            self._ignored_writes = 0
            return True
        if before == 0 and self.get() == 0:
            self._ignored_writes += 1
            if self._ignored_writes >= self._IGNORED_WRITES_TO_GIVE_UP:
                self.supported = False
        return False

    def disable(self):
        # The driver keeps the resume threshold when the end threshold moves, so a
        # lifted cap would otherwise wait for the battery to drain below the old start.
        if self.get() not in (0, _MAX) and not self._write(_MAX):
            return False
        return self._lift_resume_threshold()

    def _lift_resume_threshold(self):
        start_path = os.path.join(os.path.dirname(self._path), _START_THRESHOLD)
        start = read_int(start_path)
        if start is None or start == 0 or start >= self._NO_CAP_START:
            return True
        return write_str(start_path, self._NO_CAP_START) and read_int(start_path) == self._NO_CAP_START


class SteamDeckChargeLimit(_FileChargeLimit):
    """Steam Deck `steamdeck_hwmon/max_battery_charge_level`. 0 = no cap (distinct
    from the ASUS/Lenovo 100)."""

    _OFF = 0
    name = "steamdeck-hwmon"

    def __init__(self, root="/"):
        super().__init__(self._find(root))

    @staticmethod
    def _find(root):
        base = os.path.join(root, _HWMON)
        for h in sorted(glob.glob(os.path.join(base, "hwmon*"))):
            if read_str(os.path.join(h, "name")) == "steamdeck_hwmon":
                p = os.path.join(h, "max_battery_charge_level")
                if os.path.exists(p):
                    return p
        return None


class LenovoConservationMode(ChargeLimitBackend):
    """Lenovo (Legion Go) `conservation_mode`: a boolean (1=cap on) with a
    firmware-controlled threshold, NOT a settable percent."""

    adjustable = False
    name = "lenovo-conservation"

    def __init__(self, root="/"):
        self._path = self._find(root)
        self.supported = self._path is not None

    @staticmethod
    def _find(root):
        # NEVER recursive-glob /sys/devices — it walks the entire (huge) device
        # tree and blocks _init, hanging the UI on its spinner. Probe the stable
        # flat ACPI/platform symlinks first, then a bounded-depth fallback.
        # The bounded walk alone took 16 s on a ROG Ally, so it only runs when the
        # Lenovo ACPI device that owns conservation_mode exists at all.
        patterns = [
            "sys/bus/acpi/devices/VPC2004:*/conservation_mode",
            "sys/bus/platform/devices/VPC2004:*/conservation_mode",
        ]
        if glob.glob(os.path.join(root, "sys/bus/acpi/devices/VPC2004:*")):
            for depth in range(2, 7):
                patterns.append(os.path.join("sys/devices", *(["*"] * depth), "conservation_mode"))
        for pat in patterns:
            matches = glob.glob(os.path.join(root, pat))
            if matches:
                return matches[0]
        return None

    def get(self):
        return None  # firmware-fixed threshold; percent unknown

    def capping(self):
        value = read_int(self._path) if self.supported else None
        return None if value is None else value == 1

    def set(self, percent):
        if not self.supported:
            return False
        return write_str(self._path, 1) and read_int(self._path) == 1

    def disable(self):
        if not self.supported:
            return False
        return write_str(self._path, 0) and read_int(self._path) == 0


class ChargeTypesLimit(ChargeLimitBackend):
    """Kernel `charge_types` (Lenovo, Acer, …): Long_Life is the firmware's fixed cap (on/off)."""

    adjustable = False
    name = "charge-types"
    _ON = "Long_Life"
    _OFF = "Standard"

    _ACTIVE_TTL = 30.0

    def __init__(self, root="/", clock=time.monotonic):
        self._path = self._find(root)
        self.supported = self._path is not None
        self._clock = clock
        self._cached = None  # (timestamp, value)
        self._generation = 0  # bumped on every write: a read that straddles one is not cached

    @classmethod
    def _find(cls, root):
        for d in sorted(glob.glob(os.path.join(root, _SUPPLY, "*"))):
            if read_str(os.path.join(d, "type")) != "Battery" or read_str(os.path.join(d, "scope")) == "Device":
                continue  # a charger, or the battery of a controller
            path = os.path.join(d, "charge_types")
            modes = {token.strip("[]") for token in (read_str(path) or "").split()}
            if {cls._ON, cls._OFF} <= modes:
                return path
        return None

    def _read(self):
        tokens = (read_str(self._path) or "").split() if self.supported else []
        selected = [t.strip("[]") for t in tokens if t.startswith("[")]
        return selected[0] if selected else (tokens[0] if len(tokens) == 1 else None)

    def active(self):
        # The ideapad_acpi read can take ~12 s on the Legion Go S and runs off the serial
        # executor: cache it, but never store a value read across a concurrent write.
        now = self._clock()
        cached = self._cached
        if cached is not None and now - cached[0] < self._ACTIVE_TTL:
            return cached[1]
        generation = self._generation
        value = self._read()
        if generation == self._generation:
            self._cached = (now, value)
        return value

    def get(self):
        return None  # firmware-fixed threshold; percent unknown

    def capping(self):
        mode = self.active()
        return None if mode is None else mode == self._ON

    def _select(self, mode):
        if not self.supported:
            return False
        self._generation += 1
        self._cached = None
        ok = write_str(self._path, mode)
        self._generation += 1
        self._cached = None
        return ok and self._read() == mode

    def set(self, percent):
        return self._select(self._ON)

    def disable(self):
        mode = self._read()
        if mode is None:
            return False  # what is there now may be someone's own choice
        if mode != self._ON:
            self._cached = None
            return True  # another mode, such as Fast, is someone's own choice and has no cap
        return self._select(self._OFF)


def select_charge_limit(device, root="/"):
    """Pick the charge-limit strategy for the detected device (mirrors
    tdp.factory). Steam Deck uses its hwmon level; Legion falls back to Lenovo
    charge_types Long_Life, then conservation mode (both on/off) when the standard
    threshold is absent; ASUS uses the standard threshold. MSI Claw is probed via the standard path. Falls back
    to Null (honest) when nothing is present."""
    key = getattr(device, "key", "")
    if key == "steam_machine":
        return NullChargeLimit()
    if getattr(device, "arch", "x86") == "arm":
        candidates = [QcomBattmgrChargeLimit, SysfsChargeLimit]
    elif key.startswith("steam_deck"):
        candidates = [SteamDeckChargeLimit, SysfsChargeLimit]
    elif key == "zotac_gaming_zone":
        # No upstream Zotac charge-limit ABI exists yet. Adopt only the standard
        # power-supply percentage contract if the running kernel exposes it; never
        # mistake an accessory Deck hwmon or unrelated Lenovo ACPI node for support.
        candidates = [SysfsChargeLimit]
    elif key.startswith("legion"):
        candidates = [SysfsChargeLimit, ChargeTypesLimit, LenovoConservationMode]
    else:
        # Unrecognised / other: probe every known interface, standard threshold first.
        candidates = [SysfsChargeLimit, SteamDeckChargeLimit, ChargeTypesLimit, LenovoConservationMode]
    for candidate in candidates:
        backend = candidate(root)
        if backend.supported:
            if not backend.adjustable:
                backend.fixed_percent = fixed_charge_cap(device, root)
            return backend
    return NullChargeLimit()
