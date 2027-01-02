import os
import time

from tdp.backend import TDPBackend
from tdp.runtime_lock import RuntimeSafetyLock
from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult
import journal
from lifecycle import read_mains_state, read_on_ac

# A revert this soon after our own write is the firmware; later ones (resume, other tools) are drift.
_FIRMWARE_REVERT_WINDOW_S = 60.0
_BATTERY_CEILING_TTL_S = 600.0

_POWERCAP = "sys/devices/virtual/powercap"
# Prefer the MMIO interface (current on recent kernels), fall back to the legacy one.
_RAPL_SURFACES = (
    ("mmio", "intel-rapl-mmio/intel-rapl-mmio:0"),
    ("msr", "intel-rapl/intel-rapl:0"),
)
_RAPL_NAMES = {"long_term": "pl1", "short_term": "pl2"}
_CLAW_PL2_RESTORE_MAX_W = 37


_DESKTOP_MAX_SANE_W = 500


def _sane_w(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    watts = value // 1_000_000
    return watts if 0 < watts <= _DESKTOP_MAX_SANE_W else None


def _read_uw(path: str) -> int | None:
    try:
        with open(path) as handle:
            return int(handle.read().strip())
    except (OSError, ValueError):
        return None


def firmware_pl1_ceiling_w(root: str = "/", hint_w: int | None = None,
                           portable: bool = False) -> int | None:
    """Effective firmware PL1 for package-0, read before any write. The package
    obeys the lowest PL1 across the MMIO and MSR surfaces, so that is the ceiling;
    an "unlimited" PL1 is ignored and the declared maximum is used instead.
    `hint_w` is the effective value captured earlier in this boot and wins. A `portable`
    machine started on battery can have a lower PL1, so there its CPU's own rating counts too."""
    if isinstance(hint_w, int) and 0 < hint_w <= _DESKTOP_MAX_SANE_W:
        return hint_w
    limits, maxima = [], []
    for _label, base in _RAPL_SURFACES:
        directory = os.path.join(root, _POWERCAP, base)
        limit = _sane_w(_read_uw(os.path.join(directory, "constraint_0_power_limit_uw")))
        maximum = _sane_w(_read_uw(os.path.join(directory, "constraint_0_max_power_uw")))
        if limit is not None:
            limits.append(limit)
        if maximum is not None:
            maxima.append(maximum)
    if limits:
        started_low = portable and read_mains_state(root) is False
        return max(min(limits), max(maxima, default=0)) if started_low else min(limits)
    return max(maxima) if maxima else None


class IntelRaplBackend(TDPBackend):
    """Intel handheld TDP control through the kernel powercap RAPL interface."""

    name = "intel-rapl"
    supports_levels = False
    auto_tdp_safe = False
    read_tolerance_w = 1
    low_battery_hold_strategy = "primary"

    def __init__(
        self,
        fallback: TdpLimits,
        root: str = "/",
        safety_lock_path: str | None = None,
        ownership_lock_path: str | None = None,
        auto_tdp_allowed: bool = True,
        write_max_ac: int | None = None,
        sync_surfaces: bool = False,
        baseline_path: str | None = None,
        battery_ceiling: bool = False,
    ) -> None:
        self._battery_ceiling_enabled = bool(battery_ceiling)
        self._fallback = fallback
        self._write_limits = fallback.with_ac_max(write_max_ac)
        self._root = root
        self._safety_lock = RuntimeSafetyLock(safety_lock_path)
        self._ownership_lock = RuntimeSafetyLock(ownership_lock_path)
        self._dir = self._find_rapl_dir()
        self.supported = self._dir is not None
        # The package obeys the lowest PL1 of MMIO and MSR; writing one surface
        # while the other stays lower "confirms" a limit the CPU never reaches.
        self._sync_surfaces = bool(sync_surfaces)
        self._pl1_dirs = (
            [d for d in (os.path.join(root, _POWERCAP, base) for _l, base in _RAPL_SURFACES)
             if os.path.exists(os.path.join(d, "constraint_0_power_limit_uw"))]
            if sync_surfaces else ([self._dir] if self._dir else [])
        )
        self._auto_surfaces = self._find_auto_surfaces()
        self.auto_tdp_safe = bool(auto_tdp_allowed) and (
            len(self._auto_surfaces) == len(_RAPL_SURFACES)
        )
        self._baseline_path = baseline_path
        self._baseline_lock = RuntimeSafetyLock(baseline_path)
        self._runtime_lock_payload = self._safety_lock.load_payload()
        self._owned_payload = self._ownership_lock.load_copy()
        self._owns_state = False
        self._ownership_recovery_pending = self._owned_payload is not None
        self._on_ac = None
        self._written_w = None
        self._written_at = None
        self._battery_ceiling_w = None
        self._ceiling_since = None
        self._write_circuit_open = (
            self._runtime_lock_payload.get("detail")
            if self._runtime_lock_payload
            else None
        )

    def _find_rapl_dir(self):
        for _label, base in _RAPL_SURFACES:
            d = os.path.join(self._root, _POWERCAP, base)
            if os.path.exists(os.path.join(d, "constraint_0_power_limit_uw")):
                return d
        return None

    def _find_auto_surfaces(self):
        surfaces = {}
        for label, base in _RAPL_SURFACES:
            directory = os.path.join(self._root, _POWERCAP, base)
            if self._read_text(os.path.join(directory, "name")) != "package-0":
                continue
            constraints = {}
            for index in range(8):
                name = self._read_text(
                    os.path.join(directory, f"constraint_{index}_name")
                )
                if name in _RAPL_NAMES:
                    limit = os.path.join(
                        directory,
                        f"constraint_{index}_power_limit_uw",
                    )
                    if self._read_int(limit) is not None and os.access(
                        limit,
                        os.W_OK,
                    ):
                        constraints[_RAPL_NAMES[name]] = limit
            if set(constraints) == {"pl1", "pl2"}:
                surfaces[label] = constraints
        return surfaces

    def _auto_paths(self):
        return {
            f"{surface}/{rail}": path
            for surface, rails in self._auto_surfaces.items()
            for rail, path in rails.items()
        }

    def _capture_auto_snapshot(self):
        snapshot = {}
        missing = []
        for label, path in self._auto_paths().items():
            value = self._read_int(path)
            if value is None:
                missing.append(label)
            else:
                snapshot[label] = value
        return snapshot, missing

    def _ordered_labels(self, targets):
        paths = self._auto_paths()
        raising = any(
            (current := self._read_int(paths[label])) is None
            or int(target) > current
            for label, target in targets.items()
        )
        rails = ("pl2", "pl1") if raising else ("pl1", "pl2")
        return [
            label
            for rail in rails
            for label in paths
            if label.endswith(f"/{rail}")
        ]

    def _write_and_verify_snapshot(self, snapshot):
        paths = self._auto_paths()
        if set(snapshot) != set(paths):
            return False, ["RAPL surfaces changed"]
        problems = []
        for label in self._ordered_labels(snapshot):
            if not self._write_twice(paths[label], int(snapshot[label])):
                problems.append(f"{label}=write-failed")
                break
        for label, target in snapshot.items():
            value = self._read_int(paths[label])
            if value is None or abs(round(value / 1_000_000) - round(int(target) / 1_000_000)) > self.read_tolerance_w:
                problems.append(f"{label}=unconfirmed")
        return not problems, problems

    def _snapshot_valid(self, snapshot):
        if set(snapshot) != set(self._auto_paths()):
            return False
        minimum = self._fallback.min_w * 1_000_000
        maximum = {
            "pl1": self._fallback.max_ac_w * 1_000_000,
            "pl2": max(
                self._fallback.max_ac_w,
                _CLAW_PL2_RESTORE_MAX_W,
            )
            * 1_000_000,
        }
        if any(
            not minimum <= value <= maximum[label.rsplit("/", 1)[1]]
            for label, value in snapshot.items()
        ):
            return False
        return all(
            snapshot[f"{surface}/pl2"] >= snapshot[f"{surface}/pl1"]
            for surface in ("mmio", "msr")
        )

    def _restore_payload(self, purpose):
        payload = (
            self._runtime_lock_payload
            if purpose == "transaction"
            else self._owned_payload
        )
        snapshot = payload.get("snapshot") if isinstance(payload, dict) else None
        if not isinstance(snapshot, dict) or not snapshot:
            return {"ok": False, "detail": f"RAPL {purpose} snapshot unavailable"}
        try:
            normalized = {label: int(value) for label, value in snapshot.items()}
        except (TypeError, ValueError):
            return {"ok": False, "detail": f"RAPL {purpose} snapshot invalid"}
        if not self._snapshot_valid(normalized):
            return {"ok": False, "detail": f"RAPL {purpose} snapshot invalid"}
        restored, problems = self._write_and_verify_snapshot(normalized)
        lock = self._safety_lock if purpose == "transaction" else self._ownership_lock
        if not restored:
            detail = f"RAPL {purpose} recovery failed: " + ", ".join(problems)
            failed_payload = {**payload, "state": "rollback_failed", "detail": detail}
            lock.persist_payload(failed_payload)
            if purpose == "transaction":
                self._runtime_lock_payload = failed_payload
            else:
                self._owned_payload = failed_payload
                self._ownership_recovery_pending = True
            self._write_circuit_open = detail
            return {"ok": False, "detail": detail}
        if not lock.clear():
            detail = f"RAPL {purpose} recovered; runtime lock clear failed"
            self._write_circuit_open = detail
            if purpose == "ownership":
                self._ownership_recovery_pending = True
            return {"ok": False, "detail": detail}
        if purpose == "transaction":
            self._runtime_lock_payload = None
        else:
            self._owned_payload = None
            self._owns_state = False
            self._ownership_recovery_pending = False
        self._write_circuit_open = None
        return {"ok": True, "detail": f"RAPL {purpose} recovered"}

    @property
    def safety_locked(self):
        return bool(
            self._runtime_lock_payload is not None
            or self._ownership_recovery_pending
            or self._write_circuit_open is not None
        )

    @property
    def owns_auto_state(self):
        return bool(
            self._owned_payload is not None
            or self._runtime_lock_payload is not None
        )

    @property
    def reselection_safe_after_use(self):
        return self.owns_auto_state

    def ready(self):
        return bool(self.supported and not self.safety_locked)

    def probe(self):
        return self.ready()

    def _constraint(self, i: int) -> str:
        return os.path.join(self._dir or "", f"constraint_{i}_power_limit_uw")

    def _read_int(self, path):
        try:
            with open(path) as f:
                return int(f.read().strip())
        except (OSError, ValueError):
            return None

    def _read_text(self, path):
        try:
            with open(path) as f:
                return f.read().strip()
        except OSError:
            return None

    def _write_twice(self, path, value) -> bool:
        """The readback's tolerance would take a limit 1 W away, left by a write that was missed, for the new one."""
        written = self._write(path, value)
        return written if self._read_int(path) == value else self._write(path, value) or written

    def _write(self, path, value) -> bool:
        try:
            with open(path, "w") as f:
                f.write(str(value))
            return True
        except OSError as error:
            journal.write_failed(path, value, error)
            return False

    def get_limits(self) -> TdpLimits:
        return self._fallback

    def auto_level_limits(self):
        maximum = min(self._fallback.max_w, 30)
        return {
            rail: {"min": self._fallback.min_w, "max": maximum}
            for rail in ("pl1", "pl2")
        }

    def auto_physical_levels(self, levels):
        return {
            "pl1": int(levels["pl1"]),
            "pl2": int(levels.get("pl2", levels["pl1"])),
        }

    def _clamp_auto(self, watts):
        maximum = min(self._fallback.max_w, 30)
        return max(self._fallback.min_w, min(int(watts), maximum))

    def apply_auto_targets(self, targets: dict[str, int], ac: bool) -> TdpResult:
        self._written_at = None
        self._battery_ceiling_w = None
        requested = int(targets["pl1"])
        if not self.auto_tdp_safe:
            return TdpResult(requested, None, False, "complete PL1/PL2 RAPL control unavailable")
        if self.safety_locked:
            return TdpResult(requested, self.read_applied(), False, "RAPL recovery pending")

        target_w = {
            "long_term": self._clamp_auto(requested),
            "short_term": self._clamp_auto(targets.get("pl2", requested)),
        }
        snapshot, missing = self._capture_auto_snapshot()
        if missing:
            return TdpResult(
                requested,
                self.read_applied(),
                False,
                "RAPL snapshot unavailable: " + ", ".join(missing),
            )
        if not self._snapshot_valid(snapshot):
            return TdpResult(
                requested,
                self.read_applied(),
                False,
                "RAPL snapshot outside the safe restore envelope",
            )
        first_claim = self._owned_payload is None
        if first_claim:
            owned_payload = {
                "state": "ownership_pending",
                "detail": "RAPL ownership snapshot pending",
                "snapshot": snapshot,
            }
            if not self._ownership_lock.persist_payload(owned_payload):
                return TdpResult(
                    requested,
                    self.read_applied(),
                    False,
                    "RAPL ownership safety lock unavailable; no writes performed",
                )
            self._owned_payload = owned_payload
        transaction_payload = {
            "state": "transaction_pending",
            "detail": "RAPL transaction pending",
            "snapshot": snapshot,
        }
        if not self._safety_lock.persist_payload(transaction_payload):
            if first_claim:
                if self._ownership_lock.clear():
                    self._owned_payload = None
                else:
                    self._ownership_recovery_pending = True
                    self._write_circuit_open = "RAPL ownership lock clear failed"
            return TdpResult(
                requested,
                self.read_applied(),
                False,
                "RAPL transaction safety lock unavailable; no writes performed",
            )
        self._runtime_lock_payload = transaction_payload
        target_snapshot = {
            label: target_w["long_term" if label.endswith("/pl1") else "short_term"]
            * 1_000_000
            for label in snapshot
        }
        confirmed, problems = self._write_and_verify_snapshot(target_snapshot)
        if not confirmed:
            rollback = self._restore_payload("transaction")
            rollback_detail = rollback["detail"]
            if first_claim and not rollback["ok"]:
                self._ownership_recovery_pending = True
            if rollback["ok"] and first_claim:
                if self._ownership_lock.clear():
                    self._owned_payload = None
                else:
                    self._ownership_recovery_pending = True
                    self._write_circuit_open = "RAPL ownership lock clear failed"
                    rollback_detail += "; ownership lock clear failed"
            return TdpResult(
                target_w["long_term"],
                self.read_applied(),
                False,
                "AutoTDP PL1/PL2 write not confirmed: "
                + ", ".join(problems)
                + "; "
                + rollback_detail,
            )
        if not self._safety_lock.clear():
            self._write_circuit_open = "RAPL write confirmed; transaction lock clear failed"
            return TdpResult(
                target_w["long_term"],
                self.read_applied(),
                False,
                self._write_circuit_open,
            )
        self._runtime_lock_payload = None
        self._owns_state = True
        return TdpResult(
            target_w["long_term"],
            self.read_applied(),
            True,
            "",
        )

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        if not self.supported:
            return TdpResult(watts, None, False, "intel-rapl powercap not present")
        if self._owned_payload is not None or self._runtime_lock_payload is not None:
            if not self._release_auto_state():
                return TdpResult(
                    watts,
                    self.read_applied(),
                    False,
                    "RAPL AutoTDP state could not be restored",
                )
        if not self._capture_baseline():
            return TdpResult(
                watts,
                self.read_applied(),
                False,
                "firmware PL1 could not be recorded for hand-back",
            )
        target = self._write_limits.clamp(watts, ac)
        self._on_ac = bool(ac)
        if ac:
            self._battery_ceiling_w = None
        self._written_w = target
        self._written_at = time.monotonic()
        # A BIOS-locked surface refuses the write but still counts: the package
        # obeys the lowest PL1, so with several surfaces success is judged on that
        # effective value. A single surface keeps requiring the write itself.
        written = [self._write_twice(self._pl1_path(directory), target * 1_000_000)
                   for directory in self._pl1_dirs]
        applied = self.read_applied()
        # RAPL quantizes the limit to the package power-unit granularity, so the
        # readback can round to target±1 W even on a good write — accept ±1 W.
        success = (applied is not None and abs(applied - target) <= 1
                   and (self._sync_surfaces or all(written)))
        detail = "" if success else f"write not confirmed (wanted {target}, read {applied})"
        return TdpResult(target, applied, success, detail)

    @staticmethod
    def _pl1_path(directory: str) -> str:
        return os.path.join(directory, "constraint_0_power_limit_uw")

    def read_applied(self) -> int | None:
        return self._lowest_w([self._read_int(self._pl1_path(d)) for d in self._pl1_dirs])

    @staticmethod
    def _lowest_w(limits_uw) -> int | None:
        known = [value for value in limits_uw if value is not None]
        return round(min(known) / 1_000_000) if known else None

    def capture_limit_uw(self) -> dict | None:
        """Every driven PL1 surface, verbatim, keyed by its powercap directory."""
        captured = {os.path.basename(d): self._read_int(self._pl1_path(d))
                    for d in self._pl1_dirs}
        if not captured or any(value is None for value in captured.values()):
            return None
        return captured

    def restore_limit_uw(self, captured: dict) -> bool:
        """Write captured firmware PL1 values back verbatim (never clamped) and
        confirm each by exact readback."""
        by_name = {os.path.basename(d): d for d in self._pl1_dirs}
        if not isinstance(captured, dict) or set(captured) != set(by_name):
            return False
        ok = True
        for name, value in captured.items():
            path = self._pl1_path(by_name[name])
            if self._read_int(path) != int(value):
                self._write(path, int(value))
            ok = self._read_int(path) == int(value) and ok
        return ok

    def _read_constraint_w(self, index):
        value = self._read_int(self._constraint(index))
        return round(value / 1_000_000) if value is not None else None

    def observe(self):
        if not self.supported:
            return TdpObservation(readable=True)
        if self._owns_state:
            surfaces = {}
            for label, paths in self._auto_surfaces.items():
                rails = {}
                for rail, path in paths.items():
                    value = self._read_int(path)
                    if value is not None:
                        rails[rail] = RailReading(
                            round(value / 1_000_000)
                        )
                surface = self.name if label == "mmio" else f"{self.name}:{label}"
                surfaces[surface] = rails
            return TdpObservation(readable=True, surfaces=surfaces)
        rails = {}
        sustained = [self._read_int(self._pl1_path(directory)) for directory in self._pl1_dirs]
        boost = self._read_constraint_w(1)
        self._note_partial_read(("pl1",) if None in sustained else ())
        if (applied := self._lowest_w(sustained)) is not None:
            rails["pl1"] = RailReading(applied, max_w=self._observe_battery_ceiling())
        if boost is not None:
            rails["pl2"] = RailReading(boost)
        return TdpObservation(
            readable=True,
            surfaces={self.name: rails} if rails else {},
        )

    def auto_observation_confirmed(self, observation, setpoint, tolerance):
        if self.safety_locked or not self._owns_state:
            return False
        for label in self._auto_paths():
            source, rail = label.split("/", 1)
            surface = self.name if source == "mmio" else f"{self.name}:{source}"
            reading = observation.surfaces.get(surface, {}).get(rail)
            if (
                reading is None
                or reading.applied_w is None
                or abs(int(reading.applied_w) - int(setpoint)) > int(tolerance)
            ):
                return False
        return True

    def recover_runtime_transaction(self):
        if self._runtime_lock_payload is not None:
            recovered = self._restore_payload("transaction")
            if not recovered["ok"]:
                return recovered
        if self._ownership_recovery_pending:
            return self._restore_payload("ownership")
        return {"ok": True, "detail": "no RAPL recovery pending"}

    def _observe_battery_ceiling(self) -> int | None:
        # MSI Claw firmware puts its own battery PL1 back on the MMIO surface a few
        # seconds after any higher write. Rewriting it is a fight the package never
        # sees, so the reverted value is published as the live ceiling until AC.
        if (self._on_ac is not False or not self._sync_surfaces
                or not self._battery_ceiling_enabled):
            return None
        if read_on_ac(self._root):
            self._battery_ceiling_w = None
            return None
        now = time.monotonic()
        if (self._battery_ceiling_w is not None
                and now - self._ceiling_since >= _BATTERY_CEILING_TTL_S):
            # Retry the higher target now and then: the cap may have been a one-off reset.
            self._battery_ceiling_w = None
        recent_write = (self._written_at is not None
                        and now - self._written_at <= _FIRMWARE_REVERT_WINDOW_S)
        if self._battery_ceiling_w is None and self._written_w is not None and recent_write:
            firmware = (self._baseline_lock.load_payload() or {}).get("pl1_uw") or {}
            reverted = []
            for directory in self._pl1_dirs:
                own = firmware.get(os.path.basename(directory))
                current = self._read_int(self._pl1_path(directory))
                if own is None or current is None or current != int(own):
                    continue
                if round(current / 1_000_000) < self._written_w:
                    reverted.append(round(current / 1_000_000))
            self._battery_ceiling_w = min(reverted) if reverted else None
            self._ceiling_since = now
        return self._battery_ceiling_w

    def _capture_baseline(self) -> bool:
        if self._baseline_path is None or self._baseline_lock.exists():
            return True
        captured = self.capture_limit_uw()
        return captured is not None and self._baseline_lock.persist_payload(
            {"state": "baseline", "pl1_uw": captured}
        )

    def _restore_baseline(self) -> bool:
        # Panel remembers that power too, and gives it back when this copy is damaged.
        captured = (self._baseline_lock.load_payload() or {}).get("pl1_uw")
        low, top = self._write_limits.min_w * 1_000_000, self._write_limits.max_ac_w * 1_000_000
        whole = isinstance(captured, dict) and all(
            # A version that did not sign it could not tell a damaged value.
            type(value) is int and (self._baseline_lock.signed or low <= value <= top) for value in captured.values()
        )
        if whole and not self.restore_limit_uw(captured):
            return False
        return self._baseline_lock.clear()

    def diagnostics(self) -> dict:
        def watts(values):
            return {
                name: None if value is None else round(value / 1_000_000)
                for name, value in values.items()
            }

        baseline = self._baseline_lock.load_payload()
        diagnostics = {
            "pl1_surfaces": watts({
                os.path.basename(d): self._read_int(self._pl1_path(d))
                for d in self._pl1_dirs
            }),
            "firmware_pl1_w": watts(baseline.get("pl1_uw") or {}) if baseline else None,
        }
        if self._battery_ceiling_w is not None:
            diagnostics["battery_ceiling_w"] = self._battery_ceiling_w
        return diagnostics

    def _release_auto_state(self):
        if self._runtime_lock_payload is not None:
            recovered = self._restore_payload("transaction")
            if not recovered["ok"]:
                return False
        if self._owned_payload is None:
            return not self._ownership_recovery_pending
        return bool(self._restore_payload("ownership")["ok"])

    def disown(self):
        if self._runtime_lock_payload is not None or not self._baseline_lock.clear() or (
            self._owned_payload is not None and not self._ownership_lock.clear()
        ):
            return False
        self._owned_payload = None
        self._owns_state = False
        self._ownership_recovery_pending = False
        return True

    def release(self):
        self._written_w = None
        self._written_at = None
        self._battery_ceiling_w = None
        return self._release_auto_state() and self._restore_baseline()
