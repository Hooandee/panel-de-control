"""Keeps a platform profile in step with the requested watts, for firmware that caps power by profile."""
import os
import time

from sysfs import read_str, write_str
from tdp import profile_writes
from tdp.asus_nb_wmi import AsusNbWmiBackend
from tdp.firmware_attr import FirmwareAttrBackend, find_profile_dir
from tdp.runtime_lock import RuntimeSafetyLock

_SETTLE_S = 0.1
_READ_ATTEMPTS = 3


class BandedProfile:
    """One platform-profile driver. What it was before Panel moved it is kept until it is given back."""

    def __init__(self, root, driver, bands, state_path=None):
        self._root, self._driver, self._bands = root, driver, tuple(bands)
        self._record = RuntimeSafetyLock(state_path)
        saved = self._record.load_copy() or {}
        self._found = saved.get("found")
        # A write that was cut short leaves either of the two: both are Panel's.
        self._own = set(saved.get("own", ()))
        self._unsaved = False
        self._moved_from = None

    def _path(self, name):
        # Looked up every time: the driver can appear after Panel.
        directory = find_profile_dir(self._root, self._driver)
        return os.path.join(directory, name) if directory else None

    def read(self):
        path = self._path("profile")
        return read_str(path) if path else None

    def _for_watts(self, watts):
        path = self._path("choices")
        choices = (read_str(path) or "").split() if path else []
        for top, names in self._bands:
            if top is None or watts <= top:
                return next((name for name in names if name in choices), None)
        return None

    def _write(self, profile):
        """None when the firmware does not tell whether it took it."""
        path = self._path("profile")
        if not path:
            return False
        if write_str(path, profile):
            profile_writes.note()
        for _attempt in range(_READ_ATTEMPTS):
            time.sleep(_SETTLE_S)
            current = self.read()
            if current is not None:
                return current == profile
        return None

    def _move(self, found, profile, current):
        """False when the profile was not moved, None when it may have been."""
        kept = self._found, self._own
        if not self._keep(found, {profile, current}):
            return False
        if self._write(profile):
            self._hold(profile)
            return True
        now = self.read()
        if now == current:
            self._keep(*kept)
            return False
        return None if now in (None, profile) else False

    def _hold(self, profile):
        """The profile in place, known here even while the record cannot be saved."""
        self._own = {profile}
        self._unsaved = not self._keep(self._found, self._own)

    def _keep(self, found, own):
        record = {"state": "profile_lent", "found": found, "own": sorted(own)}
        if not (self._record.persist_payload(record) if own else self._record.clear()):
            return False
        self._found, self._own, self._unsaved = found, own, False
        return True

    def follow(self, watts, required=False):
        """Move to the band of these watts. False when the firmware did not take it, or when there is
        no profile to move and the watts mean nothing without it (`required`). None when it may have moved."""
        self._moved_from = None
        current, wanted = self.read(), self._for_watts(watts)
        if None in (current, wanted):
            return not required
        if wanted == current:
            return True
        # Anything other than Panel's own profile was chosen by someone: that is what goes back.
        moved = self._move(self._found if current in self._own else current, wanted, current)
        if moved is not False:
            self._moved_from = current
        return moved

    def in_band(self, watts):
        if self._unsaved:
            self._hold(*self._own)
        current = self.read()
        return current is not None and current == self._for_watts(watts)

    def forget(self):
        self._moved_from = None
        return self._keep(None, set())

    def give_back(self):
        """Put back the profile found, unless someone has chosen another one since."""
        self._moved_from = None
        if self._found is None:
            return True
        current = self.read()
        if current is None:
            return False
        if current in self._own and current != self._found and not self._write(self._found):
            return False
        return self.forget()

    def undo(self):
        """Take back the last `follow`, unless it moved nothing or someone has chosen another profile since."""
        return self.put_back(self._moved_from)

    def put_back(self, before):
        current = self.read()
        if before is None or current not in self._own:
            return before is None or current is not None
        if before == self._found:
            return self.give_back()
        if current == before:
            self._hold(before)
            return True
        return bool(self._move(self._found, before, current))

    def diagnostics(self):
        return {"profile": self.read(), "found": self._found, "own": sorted(self._own)}


class _BandedProfileMixin:
    def __init__(self, *args, banded_profile, auto_tdp_allowed, **kwargs):
        super().__init__(*args, **kwargs)
        self._banded = banded_profile
        self._steady_band = False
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

    def prepare_rail_writes(self, targets):
        if self._giving_back:
            return self._banded.give_back()
        watts = self._band_watts(targets["pl1"], targets.get("pl2", 0))
        return self._banded.follow(watts, required=self.ignores_watts)

    def undo_rail_preparation(self):
        return self._banded.undo()

    def targets_unmet(self, targets):
        return self.ignores_watts and not self._banded.in_band(
            self._band_watts(targets["pl1"], targets.get("pl2", 0))
        )

    def apply_auto_targets(self, targets, ac):
        # One band for the whole session: every change of profile makes the firmware reload its limits.
        self._steady_band = True
        try:
            return super().apply_auto_targets(targets, ac)
        finally:
            self._steady_band = False

    def release(self):
        return all([super().release(), self._banded.give_back()])

    def disown(self):
        return all([super().disown(), self._banded.forget()])

    def diagnostics(self):
        return {**super().diagnostics(), "banded_profile": self._banded.diagnostics()}


class BandedFirmwareAttrBackend(_BandedProfileMixin, FirmwareAttrBackend):
    def transaction_extras(self):
        return {"banded_profile": self._banded.read()}

    def _restore_transaction(self):
        # The profile goes first: the firmware reloads its limits with it.
        if not self._banded.put_back(self._runtime_lock_payload.get("banded_profile")):
            return {"ok": False, "detail": "platform profile not put back"}
        return super()._restore_transaction()


class BandedAsusNbWmiBackend(_BandedProfileMixin, AsusNbWmiBackend):
    pass
