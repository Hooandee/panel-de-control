"""Laptop CPU power through the maker's firmware attributes (ASUS, Lenovo)."""

import glob
import os

from sysfs import can_write, read_int, read_str, write_str
from tdp.backend import TDPBackend
from tdp.firmware_rewrites import FirmwareRewrites
from tdp.types import TdpLimits, TdpResult

_DRIVERS = ("asus-armoury", "lenovo-wmi-other*")
# Sustained first: it sets the range. The short ones follow it, inside their own range.
_RAILS = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt", "ppt_fppt")
# Lenovo only takes these while its power profile is the custom one.
_CUSTOM_PROFILE = "lenovo-wmi-gamezone"


class LaptopFirmwareBackend(TDPBackend):
    name = "laptop-firmware"
    auto_tdp_supported = False
    supports_levels = False
    read_tolerance_w = 0

    def __init__(self, root: str = "/", source=None) -> None:
        self._rails = {}
        self._firmware = FirmwareRewrites(root, source)
        self.on_rebase = None
        for driver in _DRIVERS:
            for base in glob.glob(os.path.join(root, "sys/class/firmware-attributes", driver, "attributes")):
                self._rails = self._rails or {
                    rail: os.path.join(base, rail) for rail in _RAILS if self._usable(os.path.join(base, rail))}
        self._profile = next((
            path for path in glob.glob(os.path.join(root, "sys/class/platform-profile/*"))
            if read_str(os.path.join(path, "name")) == _CUSTOM_PROFILE), None)
        self.supported = _RAILS[0] in self._rails

    @classmethod
    def _usable(cls, rail):
        low, high = cls._bounds(rail)
        return bool(low and high and low < high) and can_write(os.path.join(rail, "current_value"))

    @staticmethod
    def _bounds(rail):
        return read_int(os.path.join(rail, "min_value")), read_int(os.path.join(rail, "max_value"))

    def get_limits(self) -> TdpLimits:
        # Read every time: the maker's range is a different one on battery.
        low, high = self._bounds(self._rails[_RAILS[0]]) if self.supported else (0, 0)
        return TdpLimits(low or 0, high or 0, high or 0, high or 0)

    def read_applied(self) -> int | None:
        return read_int(os.path.join(self._rails[_RAILS[0]], "current_value")) if self.supported else None

    def _live(self) -> dict:
        rails = {rail: read_int(os.path.join(path, "current_value")) for rail, path in self._rails.items()}
        return {rail: value for rail, value in rails.items() if value is not None}

    def _choices(self):
        return (read_str(os.path.join(self._profile, "choices")) or "").split() if self._profile else []

    def _write(self, wanted: dict) -> bool:
        # Going down the sustained limit moves first and going up last, so it never tops the short ones.
        order = list(self._rails)
        if wanted.get(order[0], 0) > (self.read_applied() or 0):
            order.reverse()
        ok = True
        for rail in order:
            if rail in wanted:
                node = os.path.join(self._rails[rail], "current_value")
                ok = (read_int(node) == wanted[rail] or write_str(node, f"{wanted[rail]}\n")) and ok
        return ok and all(read_int(os.path.join(self._rails[rail], "current_value")) == value
                          for rail, value in wanted.items() if rail in self._rails)

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        if not self.supported:
            return TdpResult(watts, None, False, "laptop firmware limits unavailable")
        target = self.get_limits().clamp(watts)
        if self._firmware.replaced(self._live()) and callable(self.on_rebase):
            fresh = self.capture_limit_uw() or {}
            fresh.pop("profile", None)
            self.on_rebase(fresh)
        if "custom" in self._choices() and read_str(os.path.join(self._profile, "profile")) != "custom":
            write_str(os.path.join(self._profile, "profile"), "custom")
        wanted = {}
        for rail, path in self._rails.items():
            low, high = self._bounds(path)
            wanted[rail] = max(low or target, min(high or target, target))
        ok = self._write(wanted)
        if ok:
            self._firmware.note(wanted)
        return TdpResult(target, self.read_applied(), ok, "" if ok else "laptop firmware readback mismatch")

    def capture_limit_uw(self) -> dict | None:
        captured = {rail: value * 1_000_000 for rail, value in self._live().items() if value}
        choices = self._choices()
        profile = read_str(os.path.join(self._profile, "profile")) if self._profile else None
        if profile in choices:
            captured["profile"] = choices.index(profile) + 1
        return captured if _RAILS[0] in captured else None

    def restore_limit_uw(self, captured: dict) -> bool:
        if not self.supported or not isinstance(captured, dict):
            return False
        wanted = {}
        for rail, path in self._rails.items():
            if rail in captured:
                # What was captured on the charger can be out of range on battery.
                low, high = self._bounds(path)
                value = captured[rail] // 1_000_000
                wanted[rail] = max(low or value, min(high or value, value))
        ok = self._firmware.replaced(self._live()) or self._write(wanted)
        if ok:
            self._firmware.note(None)
        choices, index = self._choices(), captured.get("profile")
        if isinstance(index, int) and 0 < index <= len(choices) and choices[index - 1] != "custom":
            node = os.path.join(self._profile, "profile")
            # Leaving the custom profile hands the limits back to the firmware by itself.
            ok = write_str(node, choices[index - 1]) and read_str(node) == choices[index - 1]
        return ok
