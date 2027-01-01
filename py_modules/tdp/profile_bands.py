"""Keeps a platform profile in step with the requested watts, for firmware that caps power by profile."""
import glob
import os
import time

from sysfs import read_str
from tdp import profile_writes
from tdp.asus_nb_wmi import AsusNbWmiBackend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.runtime_lock import RuntimeSafetyLock
from tdp.types import TdpResult

_PP_BASE = "sys/class/platform-profile"
_SETTLE_S = 0.1


class BandedProfile:
    """One platform-profile driver. What it was before Panel moved it is kept until it is given back."""

    def __init__(self, root, driver, bands, state_path=None):
        self._bands = tuple(bands)
        self._dir = next(
            (path for path in sorted(glob.glob(os.path.join(root, _PP_BASE, "*")))
             if read_str(os.path.join(path, "name")) == driver),
            None,
        )
        self._record = RuntimeSafetyLock(state_path)
        saved = self._record.load_copy() or {}
        self._found = saved.get("found")
        # A write that failed or was cut short leaves either of the two: both are Panel's.
        self._own = {saved.get("written"), saved.get("previous")} - {None}

    def read(self):
        return read_str(os.path.join(self._dir, "profile")) if self._dir else None

    def _for_watts(self, watts):
        choices = (read_str(os.path.join(self._dir, "choices")) or "").split() if self._dir else []
        for top, names in self._bands:
            if top is None or watts <= top:
                return next((name for name in names if name in choices), None)
        return None

    def _write(self, profile):
        try:
            with open(os.path.join(self._dir, "profile"), "w") as handle:
                handle.write(profile)
        except OSError:
            return False
        profile_writes.note()
        time.sleep(_SETTLE_S)
        return self.read() == profile

    def _move(self, found, profile, current):
        if not self._keep(found, profile, current) or not self._write(profile):
            return False
        self._keep(found, profile)
        return True

    def _keep(self, found, written, previous=None):
        record = {"state": "profile_lent", "found": found, "written": written}
        if previous is not None:
            record["previous"] = previous
        if not self._record.persist_payload(record):
            return False
        self._found, self._own = found, {written, previous} - {None}
        return True

    def follow(self, watts):
        """Move to the band of these watts. False when the firmware did not take it."""
        current, wanted = self.read(), self._for_watts(watts)
        if current is None or wanted in (None, current):
            return True
        # Anything other than Panel's own profile was chosen by someone: that is what goes back.
        found = self._found if self._found and current in self._own else current
        return self._move(found, wanted, current)

    def give_back(self):
        """Put back the profile found, unless someone has chosen another one since."""
        if self._found is None or self._dir is None:
            return True
        current = self.read()
        if current is None:
            return False
        if current in self._own and current != self._found and not self._write(self._found):
            return False
        self._found, self._own = None, set()
        return self._record.clear()

    def undo(self, before):
        """The watts were refused: back to the profile of the watts still in place."""
        current = self.read()
        if None in (before, current) or before == current:
            return
        if before == self._found:
            self.give_back()
        else:
            self._move(self._found, before, current)

    def diagnostics(self):
        return {"profile": self.read(), "found": self._found, "own": sorted(self._own)}


class _BandedProfileMixin:
    def __init__(self, *args, banded_profile, auto_tdp_allowed=True, **kwargs):
        super().__init__(*args, **kwargs)
        self._banded = banded_profile
        self._giving_power_back = self._steady_band = self._band_moved = False
        self._wanted_band = None
        self.auto_tdp_safe = self.auto_tdp_safe and auto_tdp_allowed
        self.auto_tdp_supported = auto_tdp_allowed
        # The same BIOS versions: there one watt across a band is a jump of profile, not a correction.
        self.ignores_watts = not auto_tdp_allowed

    def _band_watts(self, pl1, pl2):
        if self._steady_band:
            return float("inf")
        # A boost limit at the firmware's own minimum says nothing about the power asked for.
        reading = self.observe().surfaces.get(self.name, {}).get("pl2")
        lowest = max((reading.min_w or 0) if reading else 0, self._rail_floors.get("pl2", 0))
        return max(pl1, pl2) if pl2 > lowest else pl1

    def set_levels(self, pl1, pl2, pl3, ac):
        before = self._banded.read()
        self._wanted_band, self._band_moved = self._band_watts(pl1, pl2), False
        result = super().set_levels(pl1, pl2, pl3, ac)
        if not result.ok and self._band_moved and not self._giving_power_back:
            self._banded.undo(before)
        return result

    def prepare_rail_writes(self):
        self._band_moved = True
        return self._banded.give_back() if self._giving_power_back else self._banded.follow(self._wanted_band)

    def apply_auto_targets(self, targets, ac):
        # One band for the whole session: every change of profile makes the firmware reload its limits.
        self._steady_band = True
        try:
            return super().apply_auto_targets(targets, ac)
        finally:
            self._steady_band = False

    def give_back_targets(self, targets, ac):
        self._giving_power_back = True
        try:
            return super().give_back_targets(targets, ac)
        finally:
            self._giving_power_back = False

    def release(self):
        return all([super().release(), self._banded.give_back()])

    def disown(self):
        return all([super().disown(), self._banded.give_back()])

    def diagnostics(self):
        return {**super().diagnostics(), "banded_profile": self._banded.diagnostics()}


class BandedFirmwareAttrBackend(_BandedProfileMixin, FirmwareAttrBackend):
    pass


class BandedAsusNbWmiBackend(_BandedProfileMixin, AsusNbWmiBackend):
    pass
