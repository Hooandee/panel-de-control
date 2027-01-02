from abc import ABC, abstractmethod

from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult

_PARTIAL_READS_TO_ACCEPT = 5


class TDPBackend(ABC):
    supported: bool = True
    auto_tdp_supported: bool = True
    supports_levels: bool = False
    blocking: bool = False
    name: str = "base"
    readback: bool = True
    # Whether this machine can be read at all: a failed reading is then waited for, not guessed.
    tells_power: bool = True
    partial_read: bool = False  # the last reading left out a limit this machine may well tell
    _missed_reads: dict = {}
    told_rails: dict = {}  # limits the last reading showed, also those the guard does not watch
    withholds_reading: bool = False  # the last read worked, but showed watts Panel could not write back
    auto_tdp_safe: bool = False
    guard_interval_s: float = 2.0
    heartbeat_s: float | None = None
    # The firmware keeps one power for the charger and another for the battery.
    power_per_source: bool = False
    read_power_source = None  # set by who writes, to notice the charger moving halfway through
    writing_to = None  # the power source the next write is for, set with it
    note_rails_in_custom = None  # told what the firmware's custom mode held, on entering it from a named one. False: not kept
    authoritative_reassert_s: float | None = None
    low_battery_hold_strategy: str | None = None
    read_tolerance_w: int = 0
    reselection_safe_after_use: bool = False
    measured_verification: bool = False
    measured_not_honored: bool = False
    probe_trace: tuple[dict, ...] = ()
    ignores_watts: bool = False  # the firmware caps power by other means and takes the watts as a formality
    primary_rail: str = "pl1"
    # Highest charger PL1 this backend will write; the manual extra range never exceeds it.
    manual_write_max_ac: int | None = None

    @abstractmethod
    def get_limits(self) -> TdpLimits:
        """Authoritative limits for this device (read from sysfs when available)."""

    @abstractmethod
    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        """Apply a sustained TDP target in watts. Must never raise. Reads back to verify."""

    @abstractmethod
    def read_applied(self) -> int | None:
        """Currently-applied sustained limit in watts, or None if unreadable."""

    def level_limits(self) -> dict:
        """Per-PL min/max bounds. Returns empty dict on backends without PL support."""
        return {}

    def auto_level_limits(self) -> dict:
        return self.level_limits()

    def set_levels(self, pl1: int, pl2: int, pl3: int, ac: bool) -> TdpResult:
        """Set explicit per-PL targets. Defaults to applying pl1 via set_tdp."""
        return self.set_tdp(pl1, ac)

    def observe(self) -> TdpObservation:
        applied = self.read_applied()
        surfaces = {}
        if applied is not None:
            surfaces[self.name] = {"pl1": RailReading(applied)}
        return TdpObservation(readable=self.readback, surfaces=surfaces)

    def reconciliation_levels(self, levels: dict) -> dict[str, int]:
        rails = ("pl1", "pl2", "pl3") if self.supports_levels else ("pl1",)
        return {rail: int(levels[rail]) for rail in rails}

    def physical_levels(self, levels: dict) -> dict[str, int]:
        return self.reconciliation_levels(levels)

    def auto_physical_levels(self, levels: dict) -> dict[str, int]:
        return self.physical_levels(levels)

    def selection_ready(self) -> bool:
        """Whether this candidate is usable without performing a hardware write."""
        return bool(self.supported)

    def selection_diagnostics(self) -> dict:
        return {}

    def apply_targets(self, targets: dict[str, int], ac: bool) -> TdpResult:
        primary = int(targets[self.primary_rail])
        return self.set_levels(
            int(targets.get("pl1", primary)),
            int(targets.get("pl2", primary)),
            int(targets.get("pl3", targets.get("pl2", primary))),
            ac,
        )

    def apply_auto_targets(self, targets: dict[str, int], ac: bool) -> TdpResult:
        return self.apply_targets(targets, ac)

    def give_back_targets(self, targets: dict[str, int], ac: bool) -> TdpResult:
        """Write the power the machine had, which can be above what Panel offers."""
        return self.apply_targets(targets, ac)

    def prepare_rail_writes(self, targets: dict[str, int]) -> bool | None:
        """Called once nothing else stops the watts from being written. False calls the write off with
        nothing changed; None as well, but something may have changed and has to be undone."""
        return True

    def targets_unmet(self, targets: dict[str, int]) -> bool:
        """Whether these watts are not in force even if the limits read back as asked."""
        return False

    def undo_rail_preparation(self) -> bool:
        """Called when the watts were refused, before the earlier ones are written back."""
        return True

    def profile_choices(self) -> list:
        return []

    def read_profile(self) -> str | None:
        return None

    def set_profile(self, mode: str) -> bool:
        return False

    def release(self) -> bool:
        """Return hardware owned by this backend to its pre-control state."""
        return True

    def _note_partial_read(self, missing) -> None:
        """A limit left out is a failed read, until it has been missing for a while."""
        self._missed_reads = {rail: self._missed_reads.get(rail, 0) + 1 for rail in missing}
        self.partial_read = any(times < _PARTIAL_READS_TO_ACCEPT for times in self._missed_reads.values())

    def disown(self) -> bool:
        """Leave the hardware as it is and forget the state `release` would put back."""
        return True

    def machine_power_known(self) -> bool:
        """Whether the current reading is the machine's own power and not a driver placeholder."""
        return True

    def factory_power(self) -> tuple[int, int, int] | None:
        """What to give back when Panel's own watts outlive a reboot and hide the machine's."""
        return None


class NullBackend(TDPBackend):
    supported = False
    name = "unsupported"
    readback = False
    guard_interval_s = 0.0

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def get_limits(self) -> TdpLimits:
        return TdpLimits(min_w=0, default_w=0, max_w=0, max_ac_w=0)

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        return TdpResult(watts, None, False, f"TDP unsupported on this device: {self._reason}")

    def read_applied(self) -> int | None:
        return None
