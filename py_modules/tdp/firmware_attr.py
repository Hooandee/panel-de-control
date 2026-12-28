import errno
import glob
import os
import time

from sysfs import read_str
from tdp.backend import TDPBackend
from tdp.diagnostics import trace_operation
from tdp.runtime_lock import RuntimeSafetyLock
from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult
import journal

_FW_BASE = "sys/class/firmware-attributes"
_PP_BASE = "sys/class/platform-profile"
# ASUS exposes a SECOND, legacy PL1 interface (asus-nb-wmi: direct ppt files) that Steam
# and HHD also write. The effective SoC limit is the last write across BOTH interfaces,
# so a write mirrors our (clamped) setpoint here too to stay authoritative under a game.
_LEGACY_BASE = "sys/devices/platform/asus-nb-wmi"
_LEGACY_NODES = (("pl1", "ppt_pl1_spl"), ("pl2", "ppt_pl2_sppt"), ("pl3", "ppt_fppt"))
_RAIL_ATTRS = (
    ("pl1", "ppt_pl1_spl"),
    ("pl2", "ppt_pl2_sppt"),
    ("pl3", "ppt_pl3_fppt"),
)

# Boost headroom derived from sustained PL1 when the user sets a single TDP value.
# PL2 (slow) and PL3 (fast) are scaled above PL1, then clamped to each rail's sysfs max.
_PL2_BOOST_RATIO = 1.2
_PL3_BOOST_RATIO = 1.4
_CUSTOM_REARM_COOLDOWN_S = 60.0
_CUSTOM_RETURN_DELAYS_S = (0.0, 0.25, 0.5, 1.0)
_HANDOFF_RETRY_S = (30.0, 60.0, 120.0, 300.0)


def _normalise_rail_floors(values):
    if not isinstance(values, dict):
        return {}
    known_rails = {rail for rail, _attr in _RAIL_ATTRS}
    floors = {}
    for rail, value in values.items():
        if rail not in known_rails:
            continue
        try:
            floor = int(value)
        except (TypeError, ValueError):
            continue
        if floor > 0:
            floors[rail] = floor
    return floors


def _normalise_rail_values(values):
    if not isinstance(values, dict):
        return {}
    known_rails = {rail for rail, _attr in _RAIL_ATTRS}
    normalised = {}
    for rail, value in values.items():
        if rail not in known_rails:
            continue
        try:
            normalised[rail] = int(value)
        except (TypeError, ValueError):
            continue
    return normalised


class FirmwareAttrBackend(TDPBackend):
    """TDP via kernel firmware-attributes. Covers ASUS (asus-armoury), Lenovo
    (lenovo-wmi-other), MSI (msi-wmi-platform): ppt_pl1_spl/ppt_pl2_sppt/ppt_pl3_fppt
    with current_value (watts) + min_value/max_value. Never raises."""

    reports_live_max = True

    low_battery_hold_strategy = "primary"

    def __init__(
        self,
        driver_prefix,
        fallback,
        root="/",
        profile_name=None,
        is_generic=False,
        rail_floors=None,
        menu_rail_floors=None,
        restore_floors_on_refusal=False,
        low_rails_via_legacy=False,
        ignored_live_maxes=None,
        cap_boost_to_active=False,
        readback_settle_delays=None,
        authoritative_reassert_s=None,
        trust_live_bounds=False,
        safety_lock_path=None,
        restore_on_release=False,
        ownership_lock_path=None,
        relinquish_failed_restore=False,
        clamp_ownership_snapshot=False,
        named_profile_owns_rails=False,
        optional_rails=None,
        probe_live_max_on_ac=False,
        rearm_custom_on_ignored_writes=False,
        rearm_custom_on_unapplied_writes=False,
        firmware_handoff_profile=None,
        low_battery_pins_rails=False,
        firmware_fallback_rails=None,
        write_max_ac=None,
        keeps_watts_across_boots=False,
    ):
        self.name = f"firmware-attr:{driver_prefix}"
        self._driver_prefix = driver_prefix
        self._fallback = fallback
        self.manual_write_max_ac = max(fallback.max_ac_w, write_max_ac or 0)
        self._giving_back: dict[str, int] = {}
        self._keeps_watts_across_boots = bool(keeps_watts_across_boots)
        self._root = root
        self._profile_name = profile_name  # Lenovo: set this platform-profile to "custom" first
        self._is_generic = is_generic
        self._trust_live_bounds = bool(trust_live_bounds)
        self._safety_lock = RuntimeSafetyLock(safety_lock_path)
        self._restore_on_release = bool(restore_on_release)
        self._relinquish_failed_restore = bool(relinquish_failed_restore)
        self._clamp_ownership_snapshot = bool(clamp_ownership_snapshot)
        self.reselection_safe_after_use = self._restore_on_release
        self._ownership_lock = RuntimeSafetyLock(ownership_lock_path)
        self._named_profile_owns_rails = bool(named_profile_owns_rails)
        self._optional_rails = frozenset(optional_rails or ())
        self._rail_floors = _normalise_rail_floors(rail_floors)
        self.menu_rail_floors = _normalise_rail_floors(menu_rail_floors)
        self._restore_floors_on_refusal = bool(restore_floors_on_refusal)
        self._low_rails_via_legacy = bool(low_rails_via_legacy)
        self._low_rails_refused = False
        self._ignored_live_maxes = _normalise_rail_values(ignored_live_maxes)
        self.probe_live_max_on_ac = bool(probe_live_max_on_ac)
        self._rearm_custom_on_unapplied_writes = bool(rearm_custom_on_unapplied_writes)
        self.rearms_on_ignored_writes = bool(rearm_custom_on_ignored_writes)
        self._custom_rearm_enabled = (
            bool(rearm_custom_on_ignored_writes) or self._rearm_custom_on_unapplied_writes
        )
        self._last_custom_rearm_at = None
        self._last_custom_rearm = None
        self._rollback_rearmed = False
        self._handoff_profile = firmware_handoff_profile
        self.low_battery_pins_rails = bool(low_battery_pins_rails)
        self._firmware_fallback_rails = _normalise_rail_values(firmware_fallback_rails)
        self._handoff = None
        self._custom_return_pending = False
        self._last_write_error = None
        self._firmware_io_error = False
        self.cap_boost_to_active = bool(cap_boost_to_active)
        self._readback_settle_delays = tuple(
            float(delay) for delay in (readback_settle_delays or ())
        )
        self._dir = self._find_driver_dir(driver_prefix)
        self.supported = self._dir is not None and os.path.exists(self._attr("ppt_pl1_spl"))
        self._pp_dir = self._find_profile_dir()
        self._pp_choices = None
        self._legacy = self._find_legacy_nodes(driver_prefix)  # ASUS dual-interface
        self._primary_rails = tuple(
            rail
            for rail, attr in _RAIL_ATTRS
            if os.path.exists(self._attr(attr))
        )
        self._rails = tuple(
            rail
            for rail, _attr in _RAIL_ATTRS
            if rail in self._primary_rails or rail in self._legacy
        )
        self.supports_levels = any(rail != "pl1" for rail in self._rails)
        self.auto_tdp_safe = self._auto_tdp_rails_ready()
        self._runtime_lock_payload = self._safety_lock.load_payload()
        self._recovery_failures = 0
        self._write_circuit_open = (
            self._runtime_lock_payload.get("detail")
            or self._runtime_lock_payload.get("state")
            if self._runtime_lock_payload
            else None
        )
        self._owned_payload = (
            self._ownership_lock.load_copy()
            if self._restore_on_release
            else None
        )
        self._owns_state = False
        self._ownership_recovery_pending = self._owned_payload is not None
        self._selection_failure = {}
        complete_primary = all(rail in self._primary_rails for rail, _attr in _RAIL_ATTRS)
        complete_legacy = all(rail in self._legacy for rail, _attr in _RAIL_ATTRS)
        self.power_per_source = driver_prefix == "asus-armoury"
        try:
            reassert_s = float(authoritative_reassert_s)
        except (TypeError, ValueError):
            reassert_s = 0.0
        self.authoritative_reassert_s = (
            reassert_s
            if driver_prefix == "asus-armoury"
            and complete_primary
            and complete_legacy
            and reassert_s > 0
            else None
        )

    def _auto_tdp_rails_ready(self):
        if not self.supported or "pl1" not in self._primary_rails:
            return False
        if any(
            rail not in self._primary_rails
            for rail, _attr in _RAIL_ATTRS
            if rail not in self._optional_rails
        ):
            return False
        return all(
            self._read_int(self._attr(attr)) is not None
            and os.access(self._attr(attr), os.W_OK)
            for rail, attr in _RAIL_ATTRS
            if rail in self._primary_rails
        )

    def _reported_bounds(self, attr):
        # Read live, never cache: the firmware ceiling is dynamic.
        lo = self._read_int(self._attr(attr, "min_value"))
        hi = self._read_int(self._attr(attr, "max_value"))
        return lo, hi

    def _live_bounds(self, attr):
        lo, hi = self._reported_bounds(attr)
        if (
            self._reaches_low_rails()
            and not self._low_rails_refused
            and lo is not None
            and lo > self._fallback.min_w
        ):
            lo = self._fallback.min_w
        return lo, hi

    def _reaches_low_rails(self):
        """asus-armoury range-checks writes against a per-model table; asus-nb-wmi sends the
        same firmware call without it, and the last write wins."""
        return (
            self._low_rails_via_legacy
            and all(rail in self._legacy for rail, _attr in _RAIL_ATTRS)
        )

    def _parked_watts(self, rail):
        """What asus-armoury holds while asus-nb-wmi carries a lower value. One watt above its
        minimum, so another writer choosing that minimum is still noticed."""
        lo, hi = self._reported_bounds(dict(_RAIL_ATTRS)[rail])
        if lo is None or lo <= 0:
            return None
        return lo + 1 if hi is None or hi <= 0 or hi > lo else lo

    def _below_reported_min(self, rail, watts):
        lo, _hi = self._reported_bounds(dict(_RAIL_ATTRS)[rail])
        return self._reaches_low_rails() and lo is not None and watts < lo

    def _surface_watts(self, surface, rail, watts):
        if surface == self.name and self._below_reported_min(rail, watts):
            return self._parked_watts(rail)
        return watts

    @staticmethod
    def _rail_for_attr(attr):
        return next(
            (rail for rail, rail_attr in _RAIL_ATTRS if rail_attr == attr),
            None,
        )

    def _static_bounds(self, attr):
        rail = self._rail_for_attr(attr)
        hi = self._profile_rail_max(attr)
        lo = max(
            self._fallback.min_w,
            self._rail_floors.get(rail, self._fallback.min_w),
        )
        return min(lo, hi), hi

    def _validated_live_bounds(self, attr):
        mn, reported_max = self._live_bounds(attr)
        rail = self._rail_for_attr(attr)
        mx = self._effective_live_max(rail, reported_max)
        if (
            mn is None
            or mx is None
            or mn <= 0
            or mx <= 0
            or mn > mx
        ):
            return None
        static_lo, static_hi = self._static_bounds(attr)
        lo = max(static_lo, mn)
        hi = min(static_hi, mx)
        return (lo, hi) if lo <= hi else None

    def _find_legacy_nodes(self, driver_prefix):
        """Detect the legacy asus-nb-wmi ppt files (the second PL1 interface). ASUS only;
        empty on other vendors and on kernels that dropped the legacy nodes."""
        if not driver_prefix.startswith("asus"):
            return {}
        base = os.path.join(self._root, _LEGACY_BASE)
        return {rail: os.path.join(base, node)
                for rail, node in _LEGACY_NODES
                if os.path.exists(os.path.join(base, node))}

    def _transaction_surfaces(self, targets):
        attrs = dict(_RAIL_ATTRS)
        primary = [
            (self.name, rail, self._attr(attrs[rail]))
            for rail in reversed(self._rails)
            if rail in self._primary_rails and rail in targets
        ]
        legacy = [
            ("asus-nb-wmi", rail, self._legacy[rail])
            for rail in ("pl3", "pl2", "pl1")
            if rail in self._legacy and rail in targets
        ]
        return primary + legacy

    @staticmethod
    def _surface_label(surface, rail):
        return f"{surface}/{rail}"

    def _capture_transaction(self, surfaces):
        snapshot = {}
        missing = []
        for surface, rail, path in surfaces:
            value = self._read_int(path)
            if value is None:
                missing.append(f"{self._surface_label(surface, rail)}=unavailable")
            else:
                snapshot[path] = value
        profile = self.read_profile() if self._pp_dir else None
        if self._pp_dir and profile is None:
            missing.append("platform-profile=unavailable")
        return snapshot, profile, missing

    def _snapshot_mismatches(
        self,
        surfaces,
        snapshot,
        profile,
        compare_values=True,
    ):
        mismatches = []
        for surface, rail, path in surfaces:
            current = self._read_int(path)
            expected = snapshot[path]
            if current is None:
                mismatches.append(f"{self._surface_label(surface, rail)}=unavailable")
            elif compare_values and current != expected:
                mismatches.append(f"{self._surface_label(surface, rail)}={current}")
        if self._pp_dir:
            current_profile = self.read_profile()
            if current_profile is None:
                mismatches.append("platform-profile=unavailable")
            elif current_profile != profile:
                mismatches.append(f"platform-profile={current_profile}")
        return mismatches

    def _firmware_holds_rails(self, surfaces, snapshot, targets, profile):
        # Lenovo firmware pins its own rails at <=20 % battery and ignores (or EBUSYs)
        # both the write and the rollback. If no rail kept a value this transaction
        # wrote, nothing of Panel's is left behind and the lock would only hide TDP.
        # Models that re-arm on unapplied writes or hand off to a named profile keep
        # their lock.
        if self._rearm_custom_on_unapplied_writes or self._handoff_profile is not None:
            return False
        if not targets:
            return False
        current, current_profile, missing = self._capture_transaction(surfaces)
        if missing or current_profile != profile:
            return False
        # 83L3 drops back to its own rails mid-game; they may share a value with the target.
        fallback = self._firmware_fallback_rails
        if fallback and all(
            current[path] == fallback.get(rail)
            for _surface, rail, path in surfaces
        ):
            return True
        for _surface, _rail, path in surfaces:
            target = targets.get(path)
            if target is None:
                return False
            if target != snapshot[path] and current[path] == target:
                return False
        return True

    @staticmethod
    def _payload_targets(payload, paths_by_label):
        saved = payload.get("targets") if isinstance(payload, dict) else None
        if not isinstance(saved, dict) or set(saved) != set(paths_by_label):
            return {}
        try:
            return {paths_by_label[label]: int(value) for label, value in saved.items()}
        except (TypeError, ValueError):
            return {}

    def _named_profile_owns_transaction_rails(self, purpose, profile):
        return (
            purpose == "transaction"
            and self._named_profile_owns_rails
            and isinstance(profile, str)
            and profile != "custom"
            and profile in self.profile_choices()
        )

    def _source(self):
        return self.read_power_source() if self.power_per_source and self.read_power_source else None

    def _leave_to_other_source(self, pl1, source, first_claim, crossed=None, targets=None):
        """The charger moved halfway: what was read before belongs to the other source and is not written here."""
        attrs = dict(_RAIL_ATTRS)
        rails = {rail: self._read_int(self._attr(attrs[rail])) for rail in self._primary_rails}
        if crossed and rails.get(crossed) == targets[crossed] and any(
            watts != targets[rail] for rail, watts in rails.items()
        ):
            # That write landed on this side, over a power nobody had read.
            top = self._live_bounds(attrs[crossed])[1]
            for surface, rail, path in self._transaction_surfaces(targets) if top else ():
                if rail == crossed:
                    self._write(path, self._surface_watts(surface, rail, top))
        if self._safety_lock.clear():
            self._runtime_lock_payload = None
        else:
            self._write_circuit_open = "runtime lock clear failed"
        if first_claim and self._ownership_lock.clear():
            self._owned_payload = None
        return TdpResult(pl1, self.read_applied(), False, f"power source changed from {source}")

    def _rollback_transaction(
        self,
        surfaces,
        snapshot,
        profile,
        restore_rails=True,
        allow_rearm=True,
    ):
        self._rollback_rearmed = False
        source = self._source()
        snapshot = self._snapshot_within_live_max(surfaces, snapshot)
        write_failures = []
        profile_path = os.path.join(self._pp_dir, "profile") if self._pp_dir else None
        # A named mode refuses the rails, so they go in once custom is back.
        profile_first = bool(profile_path) and profile == "custom" and self.read_profile() != "custom"
        if profile_first and not self._write(profile_path, profile):
            write_failures.append("platform-profile")
        if restore_rails:
            def carries_rail(surface, rail, path):
                # Below asus-armoury's minimum only the legacy node holds the real value, and the last write wins.
                return (
                    surface != self.name
                    and self._below_reported_min(rail, snapshot[path])
                    and snapshot.get(self._attr(dict(_RAIL_ATTRS)[rail])) == self._parked_watts(rail)
                )

            for surface, rail, path in sorted(reversed(surfaces), key=lambda item: carries_rail(*item)):
                if self._source() != source:
                    break
                if self._unchanged_after_io_error(path, snapshot[path]):
                    continue
                if not self._write(path, snapshot[path]):
                    write_failures.append(self._failed_write_label(surface, rail))
        if (
            profile_path
            and not profile_first
            and not (self._firmware_io_error and self.read_profile() == profile)
            and not self._write(profile_path, profile)
        ):
            write_failures.append("platform-profile")

        mismatches = self._settled_snapshot_mismatches(
            surfaces, snapshot, profile, compare_values=restore_rails,
        )
        if (
            mismatches
            and all("=unavailable" not in mismatch for mismatch in mismatches)
            and restore_rails
            and allow_rearm
            and self._rearm_custom_on_unapplied_writes
            and self._custom_rearm_allowed(profile)
        ):
            self._rollback_rearmed = True
            rearmed = self._rearm_custom(
                surfaces,
                {rail: snapshot[path] for _surface, rail, path in surfaces},
            )
            self._last_custom_rearm = "rollback_not_recovered"
            if rearmed:
                mismatches = self._settled_snapshot_mismatches(
                    surfaces, snapshot, profile,
                )
                if not mismatches:
                    self._last_custom_rearm = "rollback_recovered"
                    return True, []
            write_failures.append("custom re-arm not confirmed")
        if not mismatches and profile == "custom":
            self._custom_return_pending = False
        return not mismatches, write_failures + mismatches

    def _settled_snapshot_mismatches(
        self,
        surfaces,
        snapshot,
        profile,
        compare_values=True,
    ):
        mismatches = self._snapshot_mismatches(
            surfaces, snapshot, profile, compare_values=compare_values,
        )
        for delay in self._readback_settle_delays:
            if not mismatches:
                break
            time.sleep(delay)
            mismatches = self._snapshot_mismatches(
                surfaces, snapshot, profile, compare_values=compare_values,
            )
        return mismatches

    def _unrestorable(self, purpose, detail):
        if purpose == "transaction" and self._hand_off_to_firmware():
            return {"ok": True, "detail": f"firmware handed off to {self._handoff_profile}"}
        return {"ok": False, "detail": detail}

    def _restore_payload(self, purpose):
        payload = self._runtime_lock_payload
        if purpose == "ownership":
            payload = self._owned_payload
        if (
            purpose == "transaction"
            and isinstance(payload, dict)
            and payload.get("state") == "handoff_pending"
            and self._handoff_profile is not None
        ):
            return self._retry_firmware_handoff(payload)
        if purpose == "transaction" and isinstance(payload, dict) and payload.get("source") not in (None, self._source()):
            # Its watts are the other source's: Panel, which knows both, settles each one.
            if not self._safety_lock.clear():
                return {"ok": False, "detail": "firmware transaction lock clear failed"}
            self._runtime_lock_payload = self._write_circuit_open = None
            return {"ok": True, "detail": "firmware transaction of the other power source dropped"}
        saved = payload.get("snapshot") if isinstance(payload, dict) else None
        if not isinstance(saved, dict) or not saved:
            return self._unrestorable(purpose, f"firmware {purpose} snapshot unavailable")
        surfaces = self._transaction_surfaces({rail: 0 for rail in self._rails})
        current = {
            self._surface_label(surface, rail): path
            for surface, rail, path in surfaces
        }
        if set(saved) != set(current):
            return self._unrestorable(purpose, f"firmware {purpose} surfaces changed")
        try:
            snapshot = {current[label]: int(value) for label, value in saved.items()}
        except (TypeError, ValueError):
            return self._unrestorable(purpose, f"firmware {purpose} snapshot invalid")
        adjusted = []
        if purpose == "ownership" and self._clamp_ownership_snapshot:
            snapshot, adjusted = self._snapshot_within_live_bounds(surfaces, snapshot)
        profile = payload.get("profile")
        if isinstance(profile, str) and not self._pp_dir:
            return self._unrestorable(purpose, f"firmware {purpose} profile unavailable")
        if self._pp_dir and not isinstance(profile, str):
            return self._unrestorable(purpose, f"firmware {purpose} profile unavailable")
        if (
            purpose == "transaction"
            and self._named_profile_owns_rails
            and isinstance(profile, str)
            and profile != "custom"
            and profile not in self.profile_choices()
        ):
            return self._unrestorable(purpose, "firmware transaction profile invalid")
        profile_owns_rails = self._named_profile_owns_transaction_rails(
            purpose,
            profile,
        )
        recovered, problems = self._rollback_transaction(
            surfaces,
            snapshot,
            profile,
            restore_rails=not profile_owns_rails,
            allow_rearm=not payload.get("custom_rearm_attempted"),
        )
        if (
            not recovered
            and purpose == "transaction"
            and self._firmware_holds_rails(
                surfaces,
                snapshot,
                self._payload_targets(payload, current),
                profile,
            )
        ):
            recovered = True
        if not recovered:
            detail = f"firmware {purpose} recovery failed: " + ", ".join(problems)
            payload = {**payload, "state": "rollback_failed", "detail": detail}
            if self._rollback_rearmed:
                payload["custom_rearm_attempted"] = True
            self._write_circuit_open = detail
            if purpose == "transaction":
                self._runtime_lock_payload = payload
                self._recovery_failures += 1
                self._safety_lock.persist_payload(payload)
                rearm_pending = (
                    self._rearm_custom_on_unapplied_writes
                    and profile == "custom"
                    and not payload.get("custom_rearm_attempted")
                )
                if not rearm_pending and self._hand_off_to_firmware():
                    return {
                        "ok": True,
                        "detail": f"firmware handed off to {self._handoff_profile}",
                    }
            else:
                self._owned_payload = payload
                self._ownership_recovery_pending = True
                self._ownership_lock.persist_payload(payload)
            return {"ok": False, "detail": detail}
        lock = self._safety_lock if purpose == "transaction" else self._ownership_lock
        if not lock.clear():
            detail = f"firmware {purpose} recovery confirmed; runtime lock clear failed"
            self._write_circuit_open = detail
            return {"ok": False, "detail": detail}
        if purpose == "transaction":
            self._runtime_lock_payload = None
            self._recovery_failures = 0
        else:
            self._owned_payload = None
            self._owns_state = False
            self._ownership_recovery_pending = False
        self._write_circuit_open = None
        detail = f"firmware {purpose} recovered"
        if adjusted:
            detail += "; snapshot clamped to live bounds: " + ", ".join(adjusted)
        return {"ok": True, "detail": detail}

    def _retry_firmware_handoff(self, payload):
        detail = "firmware handoff not confirmed"
        pending = {**payload, "state": "handoff_pending", "detail": detail}
        self._runtime_lock_payload = pending
        self._write_circuit_open = detail
        if not self._safety_lock.persist_payload(pending):
            self._write_circuit_open += "; runtime lock persistence failed"
        elif self._hand_off_to_firmware():
            return {"ok": True, "detail": f"firmware handed off to {self._handoff_profile}"}
        return {"ok": False, "detail": self._write_circuit_open}

    def _hand_off_to_firmware(self):
        profile = self._handoff_profile
        with trace_operation(self, "firmware_handoff", target={"profile": profile}) as trace:
            trace.update(ok=False, stage="profile_choices")
            if not self._pp_dir or profile not in self.profile_choices():
                return False
            trace["stage"] = "profile_write"
            if not self._write(os.path.join(self._pp_dir, "profile"), profile):
                return False
            trace["stage"] = "profile_readback"
            observed = self.read_profile()
            trace["observed_profile"] = observed
            if observed != profile:
                return False
            trace["stage"] = "rail_readback"
            surfaces = self._transaction_surfaces({rail: 0 for rail in self._rails})
            for _surface, _rail, path in surfaces:
                if self._read_int(path) is None:
                    return False
            trace["stage"] = "lock_clear"
            if not self._safety_lock.clear():
                return False
            self._runtime_lock_payload = None
            self._recovery_failures = 0
            self._write_circuit_open = None
            self._custom_return_pending = False
            self._schedule_handoff_retry()
            trace.update(ok=True, stage="confirmed")
            return True

    def _schedule_handoff_retry(self):
        attempts = 0 if self._handoff is None else self._handoff["attempts"] + 1
        delay = _HANDOFF_RETRY_S[min(attempts, len(_HANDOFF_RETRY_S) - 1)]
        self._handoff = {"attempts": attempts, "retry_at": time.monotonic() + delay}

    def _handoff_retry_waiting(self):
        return self._handoff is not None and time.monotonic() < self._handoff["retry_at"]

    def expedite_handoff_retry(self):
        if self._handoff is not None:
            self._handoff["retry_at"] = 0.0

    def recovery_diagnostics(self):
        payload = self._runtime_lock_payload
        snapshot = payload.get("snapshot", {}) if isinstance(payload, dict) else {}
        return {
            "profile": self.read_profile(),
            "rails": {
                rail: self._read_int(self._attr(attr))
                for rail, attr in _RAIL_ATTRS if rail in self._primary_rails
            },
            "transaction": None if payload is None else {
                "state": payload.get("state"),
                "profile": payload.get("profile"),
                "snapshot": {
                    rail: snapshot.get(self._surface_label(self.name, rail))
                    for rail in self._primary_rails
                },
            },
            "ownership_pending": self._ownership_recovery_pending,
        }

    def recover_runtime_transaction(self):
        self._firmware_io_error = False
        result = {"ok": True, "detail": "no firmware recovery pending"}
        if self._runtime_lock_payload is not None:
            self._refresh_recovery_capabilities()
            recovered = self._restore_payload(
                "transaction",
            )
            if not recovered["ok"]:
                return recovered
            if self._handoff is not None:
                result = recovered
        if self._ownership_recovery_pending:
            return self._restore_ownership()
        return result

    def _restore_ownership(self):
        restored = self._restore_payload("ownership")
        if restored["ok"] or not self._relinquish_failed_restore:
            return restored
        # A hand-back the firmware refuses must not cost the user TDP control.
        if not self.relinquish_ownership()["ok"]:
            return restored
        self._write_circuit_open = None
        diary = journal.active
        if diary is not None:
            diary.write(
                "WARNING", "tdp", "ownership_relinquished",
                backend=self.name, detail=restored["detail"],
            )
        return {
            "ok": True,
            "relinquished": True,
            "detail": "firmware ownership snapshot abandoned after failed restore ("
            + restored["detail"]
            + "); Panel resumes control",
        }

    def relinquish_ownership(self):
        if self._runtime_lock_payload is not None:
            return {
                "ok": False,
                "detail": "firmware transaction recovery pending",
            }
        if not self._ownership_recovery_pending:
            return {"ok": True, "detail": "no firmware ownership pending"}
        if self._owned_payload is None:
            return {
                "ok": False,
                "detail": "firmware ownership snapshot unavailable",
            }
        if not self.disown():
            return {
                "ok": False,
                "detail": "firmware ownership marker clear failed",
            }
        return {"ok": True, "detail": "firmware ownership relinquished"}

    def disown(self):
        if self._runtime_lock_payload is not None or (
            self._owned_payload is not None and not self._ownership_lock.clear()
        ):
            return False
        self._owned_payload = None
        self._owns_state = False
        self._ownership_recovery_pending = False
        return True

    def reconciliation_levels(self, levels):
        return {
            rail: int(levels[rail])
            for rail in self._rails
            if rail in levels
        }

    def _find_driver_dir(self, prefix):
        base = os.path.join(self._root, _FW_BASE)
        for d in sorted(glob.glob(os.path.join(base, prefix + "*"))):
            if os.path.isdir(os.path.join(d, "attributes")):
                return d
        return None

    def _refresh_recovery_capabilities(self):
        self._dir = self._find_driver_dir(self._driver_prefix)
        self.supported = self._dir is not None and os.path.exists(
            self._attr("ppt_pl1_spl")
        )
        self._pp_dir = self._find_profile_dir()
        self._pp_choices = None
        self._legacy = self._find_legacy_nodes(self._driver_prefix)
        self._primary_rails = tuple(
            rail
            for rail, attr in _RAIL_ATTRS
            if os.path.exists(self._attr(attr))
        )
        self._rails = tuple(
            rail
            for rail, _attr in _RAIL_ATTRS
            if rail in self._primary_rails or rail in self._legacy
        )
        self.supports_levels = any(rail != "pl1" for rail in self._rails)
        self.auto_tdp_safe = self._auto_tdp_rails_ready()

    def _attr(self, name, leaf="current_value"):
        return os.path.join(self._dir or "", "attributes", name, leaf)

    def _read_int(self, path):
        try:
            with open(path) as f:
                return int(f.read().strip())
        except (OSError, ValueError):
            return None

    def _write(self, path, value):
        self._last_write_error = None
        try:
            with open(path, "w") as f:
                f.write(f"{value}\n")
            return True
        except OSError as error:
            self._last_write_error = errno.errorcode.get(error.errno, "OSError")
            if error.errno == errno.EIO:
                self._firmware_io_error = True
            journal.write_failed(path, value, error)
            return False

    def _unchanged_after_io_error(self, path, value):
        # Lenovo WMI answers EIO only after a ~4 s timeout. Once the firmware is failing,
        # rewriting a rail that already reads the snapshot only stacks more timeouts.
        return self._firmware_io_error and self._read_int(path) == value

    def _write_rejected_above_live_max(self, surface, rail, value, ac):
        if not (
            ac
            and self.probe_live_max_on_ac
            and surface == self.name
            and self._last_write_error == "EINVAL"
        ):
            return False
        _lo, live_hi = self._live_bounds(dict(_RAIL_ATTRS)[rail])
        live_hi = self._effective_live_max(rail, live_hi)
        return live_hi is not None and int(value) > live_hi

    def _snapshot_within_live_max(self, surfaces, snapshot):
        if not self.probe_live_max_on_ac:
            return snapshot
        attrs = dict(_RAIL_ATTRS)
        bounded = dict(snapshot)
        for surface, rail, path in surfaces:
            value = bounded.get(path)
            if surface != self.name or value is None:
                continue
            _lo, live_hi = self._live_bounds(attrs[rail])
            live_hi = self._effective_live_max(rail, live_hi)
            if live_hi is not None and value > live_hi:
                bounded[path] = live_hi
        return bounded

    def _snapshot_within_live_bounds(self, surfaces, snapshot):
        # asus-armoury keeps separate AC and battery caches (untouched ones read the AC
        # default) and range-checks writes against the current source: a snapshot taken
        # on the charger is EINVAL on every rail once restored on battery.
        attrs = dict(_RAIL_ATTRS)
        bounded = dict(snapshot)
        adjusted = []
        for surface, rail, path in surfaces:
            value = bounded.get(path)
            if surface != self.name or value is None:
                continue
            lo, hi = self._reported_bounds(attrs[rail])
            hi = self._effective_live_max(rail, hi)
            lo = lo if lo is not None and lo > 0 else None
            hi = hi if hi is not None and hi > 0 else None
            if lo is not None and hi is not None and lo > hi:
                continue
            clamped = value
            if lo is not None and clamped < lo:
                clamped = lo
            if hi is not None and clamped > hi:
                clamped = hi
            if clamped != value:
                bounded[path] = clamped
                adjusted.append(f"{self._surface_label(surface, rail)}={value}->{clamped}")
        return bounded, adjusted

    def _failed_write_label(self, surface, rail):
        label = self._surface_label(surface, rail)
        return f"{label}!{self._last_write_error}" if self._last_write_error else label

    def _writes_ignored(self, observation, surfaces, snapshot, targets):
        observed = observation.surfaces
        return any(
            snapshot[path] != targets[rail] for _surface, rail, path in surfaces
        ) and all(
            (reading := observed.get(surface, {}).get(rail)) is not None
            and reading.applied_w == snapshot[path]
            for surface, rail, path in surfaces
        )

    def _writes_not_taken(self, observation, surfaces, snapshot, targets):
        if self._rearm_custom_on_unapplied_writes:
            return self._writes_unapplied(observation, surfaces, snapshot, targets)
        return self._writes_ignored(observation, surfaces, snapshot, targets)

    def _writes_unapplied(self, observation, surfaces, snapshot, targets):
        observed = observation.surfaces
        changing = [
            (surface, rail)
            for surface, rail, path in surfaces
            if snapshot[path] != targets[rail]
        ]
        return bool(changing) and all(
            (reading := observed.get(surface, {}).get(rail)) is not None
            and reading.applied_w is not None
            and reading.applied_w != targets[rail]
            and not (
                reading.max_w is not None
                and targets[rail] > reading.max_w
                and reading.applied_w == reading.max_w
            )
            for surface, rail in changing
        )

    def _custom_rearm_allowed(self, previous_profile):
        choices = self.profile_choices()
        return (
            self._custom_rearm_enabled
            and previous_profile == "custom"
            and "custom" in choices
            and any(choice != "custom" for choice in choices)
            and (
                self._last_custom_rearm_at is None
                or time.monotonic() - self._last_custom_rearm_at
                >= _CUSTOM_REARM_COOLDOWN_S
            )
        )

    def _return_to_custom(self):
        profile_path = os.path.join(self._pp_dir, "profile")
        for delay in _CUSTOM_RETURN_DELAYS_S:
            time.sleep(delay)
            if self._write(profile_path, "custom") and self.read_profile() == "custom":
                self._custom_return_pending = False
                return True
        self._custom_return_pending = True
        return False

    def _rearm_custom(self, surfaces, targets):
        # Some Legion Go S firmware silently drops every custom rail write until the
        # gamezone profile leaves "custom" and re-enters it.
        self._last_custom_rearm_at = time.monotonic()
        choices = self.profile_choices()
        transient = "balanced" if "balanced" in choices else next(
            choice for choice in choices if choice != "custom"
        )
        profile_path = os.path.join(self._pp_dir, "profile")
        left_custom = self._write(profile_path, transient)
        if not left_custom and self.read_profile() == "custom":
            return False
        if not self._return_to_custom():
            return False
        for surface, rail, path in surfaces:
            if not self._write(path, targets[rail]):
                return False
        return True

    def get_limits(self):
        if not self.supported:
            return self._fallback
        if not self._is_generic and not self._trust_live_bounds:
            # The profile is the authority for the range; the firmware's reported max
            # lies (and, cached, stranded users at 15 W). Writes still clamp live.
            return self._fallback
        if self._trust_live_bounds:
            live = self._validated_live_bounds("ppt_pl1_spl")
            if live is None:
                return self._fallback
            mn, mx = live
        else:
            mn, mx = self._live_bounds("ppt_pl1_spl")
        max_ac_w = min(
            self._fallback.max_ac_w,
            mx if mx is not None else self._fallback.max_ac_w,
        )
        max_w = min(self._fallback.max_w, max_ac_w)
        live_min = mn if mn is not None else self._fallback.min_w
        min_w = min(max_w, max(self._fallback.min_w, live_min))
        default_w = max(min_w, min(self._fallback.default_w, max_w))
        return TdpLimits(
            min_w=min_w,
            default_w=default_w,
            max_w=max_w,
            max_ac_w=max_ac_w,
        )

    def ready(self):
        if not self.selection_ready():
            return False
        if not self._trust_live_bounds:
            return True
        return all(
            self._validated_live_bounds(attr) is not None
            for rail, attr in _RAIL_ATTRS
            if rail in self._primary_rails
        )

    @property
    def safety_locked(self):
        return (
            self._write_circuit_open is not None
            or self._ownership_recovery_pending
        )

    def probe(self):
        return self.ready()

    def selection_ready(self):
        self._selection_failure = {}
        if not self.supported:
            self._selection_failure = {"unready_reason": "not_present"}
            return False
        if self._write_circuit_open is not None:
            self._selection_failure = {"unready_reason": "transaction_locked"}
            return False
        if self._ownership_recovery_pending:
            self._selection_failure = {"unready_reason": "ownership_recovery"}
            return False
        surfaces = self._transaction_surfaces({rail: 0 for rail in self._rails})
        _snapshot, _profile, missing = self._capture_transaction(surfaces)
        if not surfaces:
            self._selection_failure = {"unready_reason": "no_transaction_surface"}
            return False
        if missing:
            self._selection_failure = {
                "unready_reason": "snapshot_unavailable",
                "unavailable": list(missing),
            }
            return False
        return True

    def selection_diagnostics(self):
        return dict(self._selection_failure)

    def _find_profile_dir(self):
        if not self._profile_name:
            return None
        base = os.path.join(self._root, _PP_BASE)
        for d in sorted(glob.glob(os.path.join(base, "*"))):
            if read_str(os.path.join(d, "name")) == self._profile_name:
                return d
        return None

    def factory_power(self):
        if not self._keeps_watts_across_boots:
            return None
        rails = self.observe().surfaces.get(self.name, {})
        tops = [rails[rail].max_w for rail in ("pl1", "pl2", "pl3") if rail in rails]
        return tuple((tops + tops[-1:] * 2)[:3]) if tops and all(tops) else None

    def read_profile(self):
        """Active firmware profile (e.g. 'performance', 'custom'), or None. Read live —
        the active profile changes when the user picks a mode."""
        return read_str(os.path.join(self._pp_dir, "profile")) if self._pp_dir else None

    def profile_choices(self):
        """Available firmware profiles, e.g. ['low-power','balanced','performance',
        'custom']. Static, cached. Empty when unsupported."""
        if self._pp_choices is None:
            raw = read_str(os.path.join(self._pp_dir, "choices")) if self._pp_dir else None
            self._pp_choices = raw.split() if raw else []
        return self._pp_choices

    def set_profile(self, mode):
        """Write a named firmware profile. Returns True on confirmed readback; False
        for an unknown mode or when unsupported."""
        if not self._pp_dir or mode not in self.profile_choices():
            return False
        self._write(os.path.join(self._pp_dir, "profile"), mode)
        return self.read_profile() == mode

    def level_limits(self):
        if self._trust_live_bounds:
            return {
                key: {"min": bounds[0], "max": bounds[1]}
                for key, attr in _RAIL_ATTRS
                if key in self._rails
                for bounds in (
                    self._validated_live_bounds(attr)
                    or self._static_bounds(attr),
                )
            }
        if self._is_generic:
            out = {}
            for key, attr in _RAIL_ATTRS:
                if key not in self._rails:
                    continue
                mn, mx = self._live_bounds(attr)
                if mn is not None and mx is not None:
                    hi = min(mx, self._profile_rail_max(attr))
                    lo = min(
                        hi,
                        max(
                            self._fallback.min_w,
                            mn,
                            self._rail_floors.get(key, self._fallback.min_w),
                        ),
                    )
                    out[key] = {"min": lo, "max": hi}
            return out
        mn = self._fallback.min_w
        bounds = {
            rail: {"min": mn, "max": self._profile_rail_max(attr)}
            for rail, attr in _RAIL_ATTRS
        }
        for rail, floor in self._rail_floors.items():
            bound = bounds[rail]
            bound["min"] = min(bound["max"], max(bound["min"], floor))
        return {rail: bounds[rail] for rail in self._rails}

    def _profile_rail_max(self, attr):
        """Recognised-device ceiling for a rail, mirroring level_limits(): PL1 = charger
        max, boost rails profile-scaled. The profile is the authority — not the
        firmware's reported max, which some ASUS kernels report as a bogus 150 W."""
        mx = self._fallback.max_ac_w
        if self.cap_boost_to_active:
            return mx
        if attr == "ppt_pl2_sppt":
            return round(mx * _PL2_BOOST_RATIO)
        if attr == "ppt_pl3_fppt":
            return round(mx * _PL3_BOOST_RATIO)
        return mx

    def _write_rail_max(self, attr):
        found = self._giving_back.get(self._rail_for_attr(attr), 0)
        return max(self._profile_rail_max(attr), self.manual_write_max_ac, found)

    def give_back_targets(self, targets, ac):
        self._giving_back = targets
        try:
            return self.apply_targets(targets, ac)
        finally:
            self._giving_back = {}

    def _effective_live_max(self, rail, reported):
        if reported == self._ignored_live_maxes.get(rail):
            return None
        return reported

    def _clamp_live(self, value, attr, ac=False):
        mn, mx = self._live_bounds(attr)
        write_hi = self._write_rail_max(attr)
        rail = self._rail_for_attr(attr)
        live_hi = self._effective_live_max(rail, mx)
        if ac and self.probe_live_max_on_ac:
            live_hi = None
        hi = min(live_hi if live_hi is not None else write_hi, write_hi)
        live_lo = mn if mn is not None else self._fallback.min_w
        floor = max(self._fallback.min_w, self._rail_floors.get(rail, self._fallback.min_w))
        lo = min(hi, max(live_lo, min(floor, self._giving_back.get(rail, floor))))
        return max(lo, min(int(value), hi))

    def set_levels(self, pl1, pl2, pl3, ac):
        if not self.supported:
            return TdpResult(pl1, None, False, "firmware-attributes path not present")
        if self._write_circuit_open is not None:
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                f"firmware write circuit open: {self._write_circuit_open}",
            )
        if self._ownership_recovery_pending:
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                "firmware ownership recovery pending",
            )
        requested = {"pl1": pl1, "pl2": pl2, "pl3": pl3}
        if self._handoff_retry_waiting():
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                "firmware recovery retry pending; "
                f"fallback={self._handoff_profile}; observed={self.read_profile()}",
            )
        if self._custom_return_pending and not self._return_to_custom():
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                "custom return pending: platform-profile="
                + str(self.read_profile())
                + "; no rail writes performed",
            )
        if self._trust_live_bounds and any(
            self._validated_live_bounds(attr) is None
            for rail, attr in _RAIL_ATTRS
            if rail in self._primary_rails
        ):
            return TdpResult(pl1, self.read_applied(), False, "firmware live bounds invalid")
        attrs = dict(_RAIL_ATTRS)
        targets = {
            rail: self._clamp_live(requested[rail], attrs[rail], ac=ac)
            for rail in self._rails
        }
        surfaces = self._transaction_surfaces(targets)
        source = self._source()
        snapshot, previous_profile, missing = self._capture_transaction(surfaces)
        found = [snapshot.get(self._attr(attr)) for _rail, attr in _RAIL_ATTRS]
        self.rails_before_write = (source, found) if all(found) and self._source() == source else None
        self._firmware_io_error = False
        if missing:
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                "transaction snapshot unavailable: "
                + ", ".join(missing)
                + "; no writes performed",
            )
        first_claim = self._restore_on_release and self._owned_payload is None
        if first_claim:
            owned = snapshot
            if self._clamp_ownership_snapshot:
                owned, _adjusted = self._snapshot_within_live_bounds(surfaces, snapshot)
            owned_payload = {
                "state": "ownership_pending",
                "detail": "firmware ownership snapshot pending",
                "snapshot": {
                    self._surface_label(surface, rail): owned[path]
                    for surface, rail, path in surfaces
                },
                "profile": previous_profile,
            }
            if not self._ownership_lock.persist_payload(owned_payload):
                return TdpResult(
                    pl1,
                    self.read_applied(),
                    False,
                    "ownership safety lock unavailable; no writes performed",
                )
            self._owned_payload = owned_payload
        lock_payload = {
            "state": "transaction_pending",
            "detail": "firmware transaction pending",
            "locked_at": round(time.time()),
            "snapshot": {
                self._surface_label(surface, rail): snapshot[path]
                for surface, rail, path in surfaces
            },
            "targets": {
                self._surface_label(surface, rail): self._surface_watts(
                    surface, rail, targets[rail]
                )
                for surface, rail, _path in surfaces
            },
            "profile": previous_profile,
            "source": source,
        }
        if not self._safety_lock.persist_payload(lock_payload):
            if first_claim:
                if self._ownership_lock.clear():
                    self._owned_payload = None
                else:
                    self._ownership_recovery_pending = True
                    self._write_circuit_open = "ownership marker clear failed"
            return TdpResult(
                pl1,
                self.read_applied(),
                False,
                "transaction safety lock unavailable; no writes performed",
            )
        self._runtime_lock_payload = lock_payload

        failed = []
        refused_rails = set()
        live_max_rejected = False
        if self._pp_dir:
            profile_path = os.path.join(self._pp_dir, "profile")
            if not self._write(profile_path, "custom"):
                failed.append("platform-profile")
            else:
                current_profile = self.read_profile()
                if current_profile != "custom":
                    failed.append(
                        "platform-profile="
                        + (current_profile if current_profile is not None else "unavailable")
                    )
        if not failed:
            crossed = None
            for surface, rail, path in surfaces:
                if self._source() != source:
                    break
                crossed = rail
                if not self._write(path, self._surface_watts(surface, rail, targets[rail])):
                    live_max_rejected = self._write_rejected_above_live_max(
                        surface, rail, targets[rail], ac,
                    )
                    failed.append(self._failed_write_label(surface, rail))
                    refused_rails = {rail}
                    break
                if self._source() != source:
                    break
            else:
                crossed = None
            if self._source() != source:
                return self._leave_to_other_source(pl1, source, first_claim, crossed, targets)

        observation = self.observe()
        mismatches = self._observation_mismatches(observation, targets)
        if not failed:
            for delay in self._readback_settle_delays:
                if not mismatches:
                    break
                time.sleep(delay)
                observation = self.observe()
                mismatches = self._observation_mismatches(
                    observation,
                    targets,
                )
        rearm_detail = None
        if (
            not failed
            and mismatches
            and self._custom_rearm_allowed(previous_profile)
            and self._writes_not_taken(observation, surfaces, snapshot, targets)
        ):
            rearmed = self._rearm_custom(surfaces, targets)
            observation = self.observe()
            mismatches = self._observation_mismatches(observation, targets)
            for delay in self._readback_settle_delays if rearmed else ():
                if not mismatches:
                    break
                time.sleep(delay)
                observation = self.observe()
                mismatches = self._observation_mismatches(observation, targets)
            recovered = rearmed and not mismatches
            self._last_custom_rearm = "recovered" if recovered else "not_recovered"
            if not recovered:
                rearm_detail = "custom re-arm not confirmed"
            if self._custom_return_pending:
                # Rails cannot be restored outside "custom"; keep the transaction lock
                # for restart recovery and retry the return before the next write.
                pending_payload = {
                    **lock_payload,
                    "state": "custom_return_pending",
                    "detail": "custom return pending",
                }
                if self._safety_lock.persist_payload(pending_payload):
                    self._runtime_lock_payload = pending_payload
                return TdpResult(
                    pl1,
                    self._read_int(self._attr("ppt_pl1_spl")),
                    False,
                    "write not confirmed: "
                    + ", ".join(mismatches + [rearm_detail])
                    + "; custom return pending: platform-profile="
                    + str(self.read_profile()),
                )
        applied = observation.surfaces.get(self.name, {}).get("pl1")
        applied_w = applied.applied_w if applied else None
        if self._source() != source:
            return self._leave_to_other_source(pl1, source, first_claim)
        problems = failed + mismatches + ([rearm_detail] if rearm_detail else [])
        if problems:
            if not failed and applied_w == targets["pl1"]:
                # A refused boost rail leaves PL1 in place; all rails off target is
                # another writer (SteamOS sets them flat), not the firmware's answer.
                refused_rails = {
                    rail
                    for rail, reading in observation.surfaces.get(self.name, {}).items()
                    if reading.applied_w is not None and reading.applied_w != targets.get(rail)
                }
            self._restore_refused_floors(refused_rails, targets)
            if any(problem.startswith("asus-nb-wmi/") for problem in problems) and any(
                self._below_reported_min(rail, watts) for rail, watts in targets.items()
            ):
                # Back to the range asus-armoury accepts, so the retry still applies.
                self._low_rails_refused = True
            rollback_ok, rollback_problems = self._rollback_transaction(
                surfaces,
                snapshot,
                previous_profile,
                restore_rails=not self._named_profile_owns_transaction_rails(
                    "transaction", previous_profile
                ),
            )
            if self._source() != source:
                return self._leave_to_other_source(pl1, source, first_claim)
            rollback_detail = "rollback confirmed"
            if not rollback_ok and self._firmware_holds_rails(
                surfaces,
                snapshot,
                {path: targets[rail] for _surface, rail, path in surfaces},
                previous_profile,
            ):
                rollback_ok = True
                rollback_detail = "firmware holds rails: " + ", ".join(rollback_problems)
            if self._handoff is not None or (
                self._handoff_profile is not None
                and previous_profile == self._handoff_profile
            ):
                handoff = self._retry_firmware_handoff(lock_payload)
                return TdpResult(
                    pl1,
                    self.read_applied(),
                    False,
                    "write not confirmed: " + ", ".join(problems)
                    + "; " + (rollback_detail if rollback_ok else "rollback failed")
                    + "; " + handoff["detail"],
                )
            if not rollback_ok:
                rollback_detail = "rollback failed: " + ", ".join(rollback_problems)
                self._write_circuit_open = rollback_detail
                lock_payload = {
                    **lock_payload,
                    "state": "rollback_failed",
                    "detail": rollback_detail,
                }
                if self._rollback_rearmed:
                    lock_payload["custom_rearm_attempted"] = True
                self._runtime_lock_payload = lock_payload
                if not self._safety_lock.persist_payload(lock_payload):
                    self._write_circuit_open += "; runtime lock persistence failed"
            elif not self._safety_lock.clear():
                rollback_detail += "; runtime lock clear failed"
                self._write_circuit_open = rollback_detail
            else:
                self._runtime_lock_payload = None
                if first_claim:
                    if self._ownership_lock.clear():
                        self._owned_payload = None
                    else:
                        self._ownership_recovery_pending = True
                        self._write_circuit_open = "ownership marker clear failed"
                        rollback_detail += "; ownership marker clear failed"
            restored_applied_w = (
                self._read_int(self._attr("ppt_pl1_spl"))
                if applied_w is not None
                else None
            )
            failure_kind = (
                "target_not_applied"
                if not failed
                and mismatches
                and all("=unavailable" not in mismatch for mismatch in mismatches)
                else "live_max_rejected"
                if live_max_rejected and rollback_ok
                else None
            )
            return TdpResult(
                pl1,
                restored_applied_w,
                False,
                "write not confirmed: "
                + ", ".join(problems)
                + "; "
                + rollback_detail,
                failure_kind,
            )
        if not self._safety_lock.clear():
            self._write_circuit_open = "write confirmed; runtime lock clear failed"
            return TdpResult(
                pl1,
                applied_w,
                False,
                self._write_circuit_open,
            )
        self._runtime_lock_payload = None
        self._handoff = None
        if self._restore_on_release:
            self._owns_state = True
        return TdpResult(
            pl1,
            applied_w,
            True,
            "",
        )

    def _restore_refused_floors(self, refused_rails, targets):
        """The firmware did not take a low boost rail: the retry goes back to the floors,
        so PL1 still applies."""
        if self._restore_floors_on_refusal and any(
            targets[rail] < self.menu_rail_floors.get(rail, 0) for rail in refused_rails
        ):
            self._rail_floors, self.menu_rail_floors = self.menu_rail_floors, {}

    def set_tdp(self, watts, ac):
        # Single-value entry: write all rails flat (SPPT = FPPT = PL1). Boost headroom
        # is opt-in via set_levels, never implied by a bare TDP value.
        if not self.supported:
            return TdpResult(watts, None, False, "firmware-attributes path not present")
        lim = self.get_limits()
        target = lim.clamp(watts, ac)
        return self.set_levels(target, target, target, ac)

    def read_applied(self):
        primary = self.observe().surfaces.get(self.name, {})
        reading = primary.get("pl1")
        return reading.applied_w if reading else None

    def observe(self):
        if not self.supported:
            return TdpObservation(readable=True)
        primary = {}
        for rail, attr in _RAIL_ATTRS:
            path = self._attr(attr)
            if not os.path.exists(path):
                continue
            lo, hi = self._live_bounds(attr)
            watts = self._read_int(path)
            if self._reaches_low_rails() and watts == self._parked_watts(rail):
                carried = self._read_int(self._legacy[rail])
                if carried is not None and self._below_reported_min(rail, carried):
                    watts = carried
            primary[rail] = RailReading(
                watts,
                lo,
                self._effective_live_max(rail, hi),
            )
        surfaces = {self.name: primary} if primary else {}
        legacy = {
            rail: RailReading(self._read_int(path))
            for rail, path in self._legacy.items()
        }
        if legacy:
            surfaces["asus-nb-wmi"] = legacy
        return TdpObservation(readable=True, surfaces=surfaces)

    def diagnostics(self):
        reported = {}
        for rail, attr in _RAIL_ATTRS:
            if rail not in self._rails:
                continue
            lo, hi = self._reported_bounds(attr)
            reported[rail] = {"min": lo, "max": hi}
        diagnostics = {
            "boost_capped_to_active": self.cap_boost_to_active,
            "ignored_live_maxes": dict(self._ignored_live_maxes),
            "probe_live_max_on_ac": self.probe_live_max_on_ac,
            "readback_settle_ms": round(
                sum(self._readback_settle_delays) * 1000
            ),
            "reported_live_bounds": reported,
        }
        if self._low_rails_via_legacy:
            diagnostics["low_rails"] = (
                "refused" if self._low_rails_refused
                else "asus-nb-wmi" if self._reaches_low_rails()
                else "unavailable"
            )
        if self._custom_rearm_enabled:
            diagnostics["custom_rearm"] = {
                "last": self._last_custom_rearm,
                "return_pending": self._custom_return_pending,
            }
        if self._handoff is not None:
            diagnostics["firmware_handoff"] = {
                "profile": self._handoff_profile,
                "observed_profile": self.read_profile(),
                "attempts": self._handoff["attempts"],
                "retry_in_s": max(0, round(self._handoff["retry_at"] - time.monotonic())),
            }
        if self._restore_on_release:
            diagnostics["owns_state"] = self._owns_state
            diagnostics["ownership_recovery_pending"] = (
                self._ownership_recovery_pending
            )
        if self._write_circuit_open is not None:
            diagnostics["write_circuit_open"] = self._write_circuit_open
        if isinstance(self._runtime_lock_payload, dict):
            lock = {
                key: self._runtime_lock_payload[key]
                for key in ("state", "snapshot", "profile", "custom_rearm_attempted")
                if key in self._runtime_lock_payload
            }
            locked_at = self._runtime_lock_payload.get("locked_at")
            if isinstance(locked_at, (int, float)):
                lock["locked_s"] = max(0, round(time.time() - locked_at))
            lock["recovery_failures"] = self._recovery_failures
            diagnostics["transaction_lock"] = lock
        if self._trust_live_bounds:
            diagnostics["live_bounds_valid"] = {
                rail: self._validated_live_bounds(attr) is not None
                for rail, attr in _RAIL_ATTRS
                if rail in self._rails
            }
        if self._selection_failure:
            diagnostics["selection_failure"] = dict(self._selection_failure)
        return diagnostics

    def release(self):
        if not self._restore_on_release:
            return True
        if self._runtime_lock_payload is not None:
            recovered = self._restore_payload("transaction")
            if not recovered["ok"]:
                return False
        if self._owned_payload is None:
            return not self._ownership_recovery_pending
        restored = self._restore_ownership()
        return bool(restored["ok"] and not restored.get("relinquished"))

    def _observation_mismatches(self, observation, targets):
        bad = []
        for surface, rails in (
            (self.name, self._primary_rails),
            ("asus-nb-wmi", self._legacy),
        ):
            observed = observation.surfaces.get(surface, {})
            for rail in rails:
                if rail not in targets:
                    continue
                reading = observed.get(rail)
                if reading is None or reading.applied_w is None:
                    bad.append(f"{surface}/{rail}=unavailable")
                elif reading.applied_w != targets[rail]:
                    bad.append(f"{surface}/{rail}={reading.applied_w}")
        return bad
