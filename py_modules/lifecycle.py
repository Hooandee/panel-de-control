import asyncio
import glob
import os
import time
from collections import deque

MIN_SUSPEND_S = 0.5
_CHARGER_TYPES = ("Mains", "USB")


def read_on_ac(root="/"):
    """True if a Mains supply is online. Machines without any Mains supply (Qualcomm
    pmic-glink ARM handhelds) report the charger as an online USB supply instead.
    Never raises."""
    has_mains = False
    port_online = False
    for d in glob.glob(os.path.join(root, "sys/class/power_supply", "*")):
        try:
            with open(os.path.join(d, "type")) as f:
                kind = f.read().strip()
            if kind not in _CHARGER_TYPES:
                continue
            with open(os.path.join(d, "online")) as f:
                online = f.read().strip() == "1"
        except OSError:
            continue
        if kind == "Mains":
            has_mains = True
            if online:
                return True
        elif online:
            port_online = True
    return port_online and not has_mains


def read_usb_pd_power(root="/"):
    """True while a USB-C port takes power under a Power Delivery contract. Some firmware (ROG Ally X with its battery
    full) reports its mains supply offline all the while."""
    for path in glob.glob(os.path.join(root, "sys/class/power_supply", "*")):
        try:
            with open(os.path.join(path, "type"), encoding="utf-8") as handle:
                if handle.read().strip() != "USB":
                    continue
            with open(os.path.join(path, "online"), encoding="utf-8") as handle:
                if handle.read().strip() != "1":
                    continue
            with open(os.path.join(path, "usb_type"), encoding="utf-8") as handle:
                if "[PD" in handle.read():
                    return True
        except OSError:
            continue
    return False


def read_mains_state(root="/", *, usb_fallback=False) -> bool | None:
    """Return confirmed mains status, optionally falling back to USB on battery-only handhelds."""
    states = []
    ports = []
    for path in glob.glob(os.path.join(root, "sys/class/power_supply", "*")):
        try:
            with open(os.path.join(path, "type"), encoding="utf-8") as handle:
                kind = handle.read().strip()
                if kind != "Mains" and not (usb_fallback and kind == "USB"):
                    continue
            with open(os.path.join(path, "online"), encoding="utf-8") as handle:
                online = handle.read().strip()
        except OSError:
            return None
        if online not in ("0", "1"):
            return None
        (states if kind == "Mains" else ports).append(online == "1")
    supplies = states or ports
    return any(supplies) if supplies else None


def _read_wakeup_count(root="/"):
    try:
        with open(os.path.join(root, "sys/power/wakeup_count")) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def read_suspend_time():
    try:
        return (
            time.clock_gettime(time.CLOCK_BOOTTIME)
            - time.clock_gettime(time.CLOCK_MONOTONIC)
        )
    except (AttributeError, OSError):
        return None


class LifecycleManager:
    """Re-applies controls after confirmed resume and AC/DC transitions.
    Decision logic is in check(now); run() is a thin async loop around it."""

    # Re-apply again this many seconds after an AC change: the firmware briefly reverts
    # to its default (an Ally drops to ~12 W on unplug) and a single re-apply mid-
    # transition can be lost, so re-assert once it has settled.
    _AC_SETTLE_RETRIES = (2.0, 4.0)
    # Resume has the same problem: the firmware reverts ppt to its default on wake and can
    # do so after the base delay, so a lone re-apply is lost. Re-assert across a window.
    _RESUME_SETTLE_RETRIES = (2.0, 5.0, 9.0)
    # A failing charger or cable can drop AC every few seconds; re-applying on each drop
    # lands mid-renegotiation. From the third change in a minute, wait for power to hold
    # steady before re-applying once.
    _AC_FLAP_WINDOW_S = 60.0
    _AC_FLAP_MIN_CHANGES = 3
    _AC_STABLE_S = 5.0
    _AC_UNSTABLE_WINDOW_S = 300.0
    _AC_UNSTABLE_MIN_CHANGES = 6
    _AC_UNSTABLE_QUIET_S = 600.0
    _SUSPEND_EVIDENCE_MAX_AGE_S = 10.0

    def __init__(self, apply_cb, root="/", wakeup_delay=4.0, interval=2.0,
                 read_wakeup=None, read_ac=None, reassert_cb=None,
                 read_suspend=None, event_cb=None):
        self._apply = apply_cb
        # Settle-retries re-assert only the power rails, not the full re-apply; fall back to
        # the full apply when not given.
        self._reassert = reassert_cb or apply_cb
        self._root = root
        self._wakeup_delay = wakeup_delay
        self._interval = interval
        self._read_wakeup = read_wakeup or (lambda: _read_wakeup_count(root))
        self._read_ac = read_ac or (lambda: read_on_ac(root))
        self._read_suspend = read_suspend or read_suspend_time
        self._event_cb = event_cb
        self._last_wakeup = None
        self._last_suspend = None
        self._observed_suspend = None
        self._suspend_evidence_since = None
        self._suspend_clock_available = False
        self._last_ac = None
        self._resume_count = 0
        self._ignored_wakeup_changes = 0
        self._ac_transition_count = 0
        self._ac_changes = deque()
        self._ac_stable_at = None
        self._ac_deferred_reapplies = 0
        self._ac_unstable = None
        self._ac_unstable_last_change = None
        self._ac_unstable_episodes = 0
        self._apply_failures = 0
        self._last_apply_failure = None
        self._poll_failures = 0
        self._last_poll_failure = None
        self._last_event = None
        self._resume_apply_at = None
        self._pending_light = []  # times for the TDP-only settle-retries
        self._pending_ac_light = []  # AC settle-retries, dropped when a burst defers them
        self._task = None

    def _emit(self, event, **details):
        record = {"event": event, **details}
        self._last_event = record
        if self._event_cb is None:
            return
        try:
            self._event_cb(dict(record))
        except Exception:  # noqa: BLE001 - diagnostics must not break lifecycle
            pass

    @staticmethod
    def _is_logarithmic_sample(count):
        return count > 0 and count & (count - 1) == 0

    def diagnostics(self):
        return {
            "suspend_clock_available": self._suspend_clock_available,
            "resume_count": self._resume_count,
            "ignored_wakeup_changes": self._ignored_wakeup_changes,
            "ac_transition_count": self._ac_transition_count,
            "ac_deferred_reapplies": self._ac_deferred_reapplies,
            "ac_waiting_stable": self._ac_stable_at is not None,
            "ac_unstable": (
                dict(self._ac_unstable) if self._ac_unstable is not None else None
            ),
            "ac_unstable_episodes": self._ac_unstable_episodes,
            "apply_failures": self._apply_failures,
            "last_apply_failure": (
                dict(self._last_apply_failure)
                if self._last_apply_failure is not None
                else None
            ),
            "poll_failures": self._poll_failures,
            "last_poll_failure": (
                dict(self._last_poll_failure)
                if self._last_poll_failure is not None
                else None
            ),
            "pending_full_reapplies": int(self._resume_apply_at is not None),
            "pending_tdp_reasserts": len(self._pending_light) + len(self._pending_ac_light),
            "last_event": (
                dict(self._last_event)
                if self._last_event is not None
                else None
            ),
        }

    def _safe(self, cb, ac, operation):
        try:
            cb(ac)
        except Exception as exc:  # noqa: BLE001 - one bad apply must not abort check()
            self._apply_failures += 1
            failure = {
                "operation": operation,
                "on_ac": bool(ac),
                "error": type(exc).__name__,
                "failure_count": self._apply_failures,
            }
            self._last_apply_failure = failure
            self._emit("apply_failed", **failure)

    def _record_poll_failure(self, stage, exc):
        self._poll_failures += 1
        failure = {
            "stage": stage,
            "error": type(exc).__name__,
            "failure_count": self._poll_failures,
        }
        self._last_poll_failure = failure
        if self._is_logarithmic_sample(self._poll_failures):
            self._emit("poll_failed", **failure)

    def _sample_inputs(self):
        samples = []
        for stage, reader in (
            ("read_wakeup", self._read_wakeup),
            ("read_ac", self._read_ac),
            ("read_suspend", self._read_suspend),
        ):
            try:
                samples.append((stage, True, reader()))
            except Exception as exc:  # noqa: BLE001 - one bad reader must not kill the poller
                samples.append((stage, False, exc))
        return samples

    def _accept_sample(self, stage, ok, value):
        if ok:
            return True, value
        self._record_poll_failure(stage, value)
        return False, None

    def _fire_due(self, pending, cb, now, operation, ac):
        """Fire cb once (with live AC) if any scheduled time is due; return the times left."""
        if not any(now >= t for t in pending):
            return pending
        self._safe(cb, ac, operation)
        return [t for t in pending if now < t]

    def _record_ac_change(self, now, wall):
        """Track AC changes; return True when this one is part of a flapping burst."""
        self._ac_changes.append(now)
        while self._ac_changes and now - self._ac_changes[0] > self._AC_UNSTABLE_WINDOW_S:
            self._ac_changes.popleft()
        episode = self._ac_unstable
        ongoing = (
            episode is not None
            and now - self._ac_unstable_last_change <= self._AC_UNSTABLE_QUIET_S
        )
        if ongoing:
            self._ac_unstable_last_change = now
            episode["last_at"] = wall
            episode["transitions"] += 1
        elif len(self._ac_changes) >= self._AC_UNSTABLE_MIN_CHANGES:
            self._ac_unstable_last_change = now
            self._ac_unstable = {
                "started_at": wall,
                "last_at": wall,
                "transitions": len(self._ac_changes),
            }
            self._ac_unstable_episodes += 1
            self._emit("ac_unstable", transitions=len(self._ac_changes))
        recent = sum(1 for t in self._ac_changes if now - t <= self._AC_FLAP_WINDOW_S)
        return recent >= self._AC_FLAP_MIN_CHANGES or (
            self._ac_stable_at is not None and self._ac_stable_at > now
        )

    def _observe_wakeup(self, now, wc, suspend_time):
        suspend_delta = (
            suspend_time - self._last_suspend
            if suspend_time is not None and self._last_suspend is not None
            else 0.0
        )
        wakeup_changed = wc is not None and self._last_wakeup is not None and wc != self._last_wakeup
        suspend_evidence = suspend_delta >= MIN_SUSPEND_S
        stale_suspend_evidence = (
            suspend_evidence
            and self._suspend_evidence_since is not None
            and (
                now - self._suspend_evidence_since
                > self._SUSPEND_EVIDENCE_MAX_AGE_S
            )
        )
        if stale_suspend_evidence:
            self._last_suspend = suspend_time
            self._suspend_evidence_since = None
            suspend_evidence = False
        elif suspend_evidence and not wakeup_changed:
            if self._suspend_evidence_since is None:
                self._suspend_evidence_since = now
        resumed_now = wakeup_changed and suspend_evidence
        if wakeup_changed and not resumed_now:
            self._ignored_wakeup_changes += 1
            if self._is_logarithmic_sample(self._ignored_wakeup_changes):
                reason = (
                    "stale_suspend_evidence"
                    if stale_suspend_evidence
                    else "suspend_clock_unavailable"
                    if suspend_time is None or self._last_suspend is None
                    else "suspend_delta_below_threshold"
                )
                self._emit(
                    "wakeup_change_ignored",
                    reason=reason,
                    ignored_count=self._ignored_wakeup_changes,
                )
        if wc is not None:
            self._last_wakeup = wc
        if wakeup_changed:
            self._suspend_evidence_since = None
        if wakeup_changed or self._last_suspend is None:
            self._last_suspend = suspend_time
        return suspend_delta if resumed_now else None

    def check(self, now, wall=None, samples=None):
        if samples is None:
            samples = self._sample_inputs()
        (wakeup_ok, wc), (ac_ok, ac), (_, suspend_time) = (
            self._accept_sample(*sample) for sample in samples
        )
        if not wakeup_ok or not ac_ok:
            return
        self._suspend_clock_available = suspend_time is not None
        if suspend_time is not None:
            self._observed_suspend = suspend_time
        elif self._suspend_evidence_since is not None:
            # A missing clock sample cannot invalidate evidence inside the pairing window.
            suspend_time = self._observed_suspend
        if self._last_ac is None:
            self._last_wakeup, self._last_ac = wc, ac
            self._last_suspend = suspend_time
            self._emit(
                "baseline",
                on_ac=bool(ac),
                suspend_clock_available=suspend_time is not None,
            )
            return
        suspend_delta = self._observe_wakeup(now, wc, suspend_time)
        waiting_for_wakeup = self._suspend_evidence_since is not None
        if suspend_delta is not None:
            self._resume_count += 1
            base = now + self._wakeup_delay
            # A new resume supersedes retries scheduled before this sleep.
            self._resume_apply_at = base
            self._pending_light = [base + d for d in self._RESUME_SETTLE_RETRIES]
            self._pending_ac_light.clear()
            self._emit(
                "resume_detected",
                suspend_seconds=round(suspend_delta, 3),
                full_delay_seconds=self._wakeup_delay,
                tdp_settle_retries=len(self._RESUME_SETTLE_RETRIES),
            )
        if ac != self._last_ac:
            self._last_ac = ac
            self._ac_transition_count += 1
            flapping = self._record_ac_change(now, now if wall is None else wall)
            if flapping or waiting_for_wakeup:
                self._ac_stable_at = now + self._AC_STABLE_S if flapping else now
                self._pending_ac_light = []
                self._emit("ac_changed", on_ac=bool(ac), deferred=True)
            elif self._resume_apply_at is not None:
                self._emit("ac_changed", on_ac=bool(ac), deferred_to_resume=True)
            else:
                self._apply_charger(now, ac, "ac-full-reapply")
                self._emit(
                    "ac_changed",
                    on_ac=bool(ac),
                    tdp_settle_retries=len(self._AC_SETTLE_RETRIES),
                )
        if waiting_for_wakeup:
            return
        self._apply_when_ready(now, ac)
        self._pending_light = self._fire_due(
            self._pending_light, self._reassert, now, "tdp-settle-reassert", ac
        )
        self._pending_ac_light = self._fire_due(
            self._pending_ac_light, self._reassert, now, "tdp-settle-reassert", ac
        )

    def _apply_charger(self, now, ac, operation):
        self._ac_stable_at = None
        self._safe(self._apply, ac, operation)
        self._pending_ac_light.extend(now + d for d in self._AC_SETTLE_RETRIES)

    def _apply_when_ready(self, now, ac):
        deadlines = (self._resume_apply_at, self._ac_stable_at)
        due = max((t for t in deadlines if t is not None), default=None)
        if due is None or now < due:
            return
        resume = due == self._resume_apply_at
        self._resume_apply_at = None
        if resume:
            self._ac_stable_at = None
            self._safe(self._apply, ac, "resume-full-reapply")
        else:
            self._apply_charger(now, ac, "ac-stable-reapply")
            self._ac_deferred_reapplies += 1
            self._emit("ac_stable", on_ac=bool(ac), deferred_reapplies=self._ac_deferred_reapplies)

    async def run(self):
        while True:
            try:
                # The kernel blocks wakeup_count reads while wakeup events are still
                # being processed, which right after resume lasts seconds.
                samples = await asyncio.to_thread(self._sample_inputs)
                # Monotonic, so a clock jump after wake cannot stall a deferred re-apply.
                self.check(time.monotonic(), time.time(), samples)
            except Exception as exc:  # noqa: BLE001 - the poller must never die
                self._record_poll_failure("check", exc)
            await asyncio.sleep(self._interval)

    def settled_on(self, on_ac):
        """Whether that charger state is known here and nothing is waiting to be applied for it."""
        return self._last_ac == on_ac and self._ac_stable_at is None and self._resume_apply_at is None

    def start(self):
        if self._task is None:
            self._task = asyncio.ensure_future(self.run())

    def stop(self):
        if self._task is not None:
            self._task.cancel()
            self._task = None
