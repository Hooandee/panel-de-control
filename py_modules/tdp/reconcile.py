from dataclasses import dataclass, field, replace

CONFIRM_S = 0.75
VERIFY_S = 0.5
MIN_CORRECTION_S = 2.0
RETRY_S = (0.5, 2.0, 5.0)
DEGRADED_RETRY_S = 30.0
DEGRADED_RETRY_MAX_S = 240.0
# Another manager can rewrite as slowly as every 15 s; three such writes span over 30 s.
CONFLICT_WINDOW_S = 60.0
CONFLICT_COUNT = 3
UNVERIFIABLE_HEARTBEAT_S = 15.0


@dataclass(frozen=True)
class TargetSet:
    requested: dict[str, int]
    target: dict[str, int]
    reasons: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ReconcileMemory:
    pending_signature: tuple | None = None
    pending_since: float | None = None
    failures: int = 0
    next_retry_at: float = 0.0
    last_write_at: float | None = None
    drift_times: tuple[float, ...] = ()
    live_limit_signature: tuple | None = None


@dataclass(frozen=True)
class ReconcileDecision:
    action: str
    status: str
    reason: str
    memory: ReconcileMemory
    conflict_persistent: bool = False


def _live_bounds(observation, rail):
    mins, maxes = [], []
    for rails in observation.surfaces.values():
        reading = rails.get(rail)
        if reading is None:
            continue
        if reading.min_w is not None:
            mins.append(int(reading.min_w))
        if reading.max_w is not None:
            maxes.append(int(reading.max_w))
    return (max(mins) if mins else None, min(maxes) if maxes else None)


def rail_bounds(safe_bounds, observation):
    bounds = {}
    for rail, bound in safe_bounds.items():
        lo, hi = int(bound["min"]), int(bound["max"])
        live_min, live_max = _live_bounds(observation, rail)
        if live_min is not None:
            lo = max(lo, live_min)
        if live_max is not None:
            hi = min(hi, live_max)
        bounds[rail] = (lo, hi)
    return bounds


def build_targets(requested, safe_bounds, observation, probe_live_max=False):
    target, reasons = {}, {}
    for rail, raw in requested.items():
        bound = safe_bounds[rail]
        safe_min, safe_max = int(bound["min"]), int(bound["max"])
        live_min, live_max = _live_bounds(observation, rail)
        lo = max(safe_min, live_min) if live_min is not None else safe_min
        effective_live_max = None if probe_live_max else live_max
        hi = (
            min(safe_max, effective_live_max)
            if effective_live_max is not None
            else safe_max
        )
        if hi < lo:
            lo = hi = max(safe_min, min(safe_max, hi))
        value = max(lo, min(int(raw), hi))
        target[rail] = value
        if value > int(raw):
            reasons[rail] = (
                "live_min"
                if live_min is not None and lo == live_min
                else "safe_min"
            )
        elif value < int(raw):
            reasons[rail] = (
                "live_max"
                if effective_live_max is not None and hi == effective_live_max
                else "safe_max"
            )
    return TargetSet(dict(requested), target, reasons)


def _live_limit_signature(targets, observation, tolerance):
    limited = []
    saw_divergence = False
    for surface, rails in observation.surfaces.items():
        for rail, reading in rails.items():
            expected = targets.target.get(rail)
            applied = reading.applied_w
            live_max = reading.max_w
            if expected is None or applied is None:
                continue
            if abs(int(applied) - int(expected)) <= tolerance:
                continue
            saw_divergence = True
            if live_max is None or int(expected) <= int(live_max):
                return None
            if int(applied) > int(live_max) + tolerance:
                return None
            limited.append(
                (surface, rail, int(expected), int(applied), int(live_max))
            )
    return tuple(sorted(limited)) if saw_divergence and limited else None


def _signature(targets, observation, tolerance):
    values = []
    for surface, rails in observation.surfaces.items():
        for rail, reading in rails.items():
            expected = targets.target.get(rail)
            applied = reading.applied_w
            if expected is None or applied is None:
                continue
            if abs(int(applied) - int(expected)) > tolerance:
                values.append((surface, rail, int(applied), int(expected)))
    return tuple(sorted(values))


def _has_target_readback(targets, observation):
    observed = {
        rail
        for rails in observation.surfaces.values()
        for rail, reading in rails.items()
        if reading.applied_w is not None
    }
    return set(targets.target) <= observed


def _divergence_reason(targets, observation):
    by_rail = {}
    for rails in observation.surfaces.values():
        for rail, reading in rails.items():
            if rail not in targets.target or reading.applied_w is None:
                continue
            by_rail.setdefault(rail, set()).add(int(reading.applied_w))
    if any(len(values) > 1 for values in by_rail.values()):
        return "surface_mismatch"
    return "external_drift"


def _steady_status(targets):
    if not targets.reasons:
        return "in_sync", ""
    reason = next(iter(targets.reasons.values()))
    return "constrained", reason


def _heartbeat_delay(value):
    try:
        delay = float(value)
    except (TypeError, ValueError):
        return UNVERIFIABLE_HEARTBEAT_S
    return delay if delay > 0 else UNVERIFIABLE_HEARTBEAT_S


def _optional_delay(value):
    try:
        delay = float(value)
    except (TypeError, ValueError):
        return None
    return delay if delay > 0 else None


def _recent_memory(memory, now):
    recent = tuple(
        seen for seen in memory.drift_times
        if now - seen <= CONFLICT_WINDOW_S
    )
    return replace(memory, drift_times=recent), len(recent) >= CONFLICT_COUNT


def decide(
    targets,
    observation,
    memory,
    now,
    tolerance,
    write_only=False,
    force=False,
    heartbeat_s=None,
    authoritative_reassert_s=None,
    unmet=False,
):
    memory, conflict = _recent_memory(memory, now)
    if memory.live_limit_signature is not None:
        current_limit = _live_limit_signature(targets, observation, tolerance)
        if current_limit == memory.live_limit_signature:
            return ReconcileDecision(
                "hold",
                "constrained",
                "power_source_limit",
                memory,
                conflict,
            )
        memory = replace(memory, live_limit_signature=None)
    heartbeat = _heartbeat_delay(heartbeat_s)
    if write_only:
        if memory.failures:
            status = (
                "rejected"
                if memory.failures > len(RETRY_S)
                else "settling"
            )
            action = "apply" if now >= memory.next_retry_at else "hold"
            return ReconcileDecision(
                action,
                status,
                "write_rejected",
                memory,
                conflict,
            )
        if force or now >= memory.next_retry_at:
            return ReconcileDecision(
                "apply",
                "unverifiable",
                "read_unavailable",
                replace(
                    memory,
                    next_retry_at=now + heartbeat,
                ),
                conflict,
            )
        return ReconcileDecision(
            "hold",
            "unverifiable",
            "read_unavailable",
            memory,
            conflict,
        )
    if not _has_target_readback(targets, observation):
        if memory.failures:
            status = (
                "rejected"
                if memory.failures > len(RETRY_S)
                else "settling"
            )
            action = "apply" if now >= memory.next_retry_at else "hold"
            return ReconcileDecision(
                action,
                status,
                "write_rejected",
                memory,
                conflict,
            )
        if (
            memory.last_write_at is not None
            and memory.next_retry_at > 0.0
            and now >= memory.next_retry_at
        ):
            return ReconcileDecision(
                "apply",
                "unverifiable",
                "read_unavailable",
                memory,
                conflict,
            )
        return ReconcileDecision(
            "hold",
            "unverifiable",
            "read_unavailable",
            memory,
            conflict,
        )
    signature = _signature(targets, observation, tolerance)
    if not signature and not unmet:
        reassert_s = _optional_delay(authoritative_reassert_s)
        status, reason = _steady_status(targets)
        clean = replace(
            memory,
            pending_signature=None,
            pending_since=None,
            failures=0,
            next_retry_at=0.0,
        )
        if memory.failures and reassert_s is not None:
            failure_status = (
                "rejected"
                if memory.failures > len(RETRY_S)
                else "settling"
            )
            action = "apply" if now >= memory.next_retry_at else "hold"
            return ReconcileDecision(
                action,
                failure_status,
                "write_rejected",
                memory,
                conflict,
            )
        if reassert_s is not None and (
            memory.last_write_at is None
            or now - memory.last_write_at >= reassert_s
        ):
            return ReconcileDecision(
                "apply",
                status,
                "periodic_reassert",
                clean,
                conflict,
            )
        return ReconcileDecision("hold", status, reason, clean, conflict)
    if memory.failures and now < memory.next_retry_at:
        status = (
            "rejected"
            if memory.failures > len(RETRY_S)
            else "settling"
        )
        return ReconcileDecision(
            "hold",
            status,
            "write_rejected",
            memory,
            conflict,
        )
    if memory.failures and now >= memory.next_retry_at:
        return ReconcileDecision(
            "apply",
            "drift",
            "write_rejected",
            memory,
            conflict,
        )
    reason = _divergence_reason(targets, observation)
    if memory.pending_signature != signature:
        armed = replace(
            memory,
            pending_signature=signature,
            pending_since=now,
        )
        return ReconcileDecision(
            "confirm_again",
            "settling",
            reason,
            armed,
            conflict,
        )
    pending_since = (
        memory.pending_since
        if memory.pending_since is not None
        else now
    )
    if now - pending_since < CONFIRM_S:
        return ReconcileDecision(
            "confirm_again",
            "settling",
            reason,
            memory,
            conflict,
        )
    if (
        memory.last_write_at is not None
        and now - memory.last_write_at < MIN_CORRECTION_S
    ):
        return ReconcileDecision(
            "hold",
            "settling",
            reason,
            memory,
            conflict,
        )
    ready, conflict = _recent_memory(
        replace(memory, drift_times=memory.drift_times + (now,)),
        now,
    )
    return ReconcileDecision("apply", "drift", reason, ready, conflict)


def after_apply(
    targets,
    observation,
    memory,
    now,
    wrote_ok,
    tolerance,
    write_only=False,
    heartbeat_s=None,
    probe_live_max=False,
):
    memory, conflict = _recent_memory(memory, now)
    heartbeat = _heartbeat_delay(heartbeat_s)
    if write_only and wrote_ok:
        pending = replace(
            memory,
            pending_signature=None,
            pending_since=None,
            next_retry_at=now + heartbeat,
            last_write_at=now,
        )
        return ReconcileDecision(
            "verify",
            "unverifiable",
            "read_unavailable",
            pending,
            conflict,
        )
    has_readback = _has_target_readback(targets, observation)
    signature = _signature(targets, observation, tolerance)
    live_limit = (
        _live_limit_signature(targets, observation, tolerance)
        if probe_live_max and not wrote_ok and has_readback
        else None
    )
    if live_limit is not None:
        constrained = replace(
            memory,
            pending_signature=None,
            pending_since=None,
            failures=0,
            next_retry_at=0.0,
            last_write_at=now,
            live_limit_signature=live_limit,
        )
        return ReconcileDecision(
            "hold",
            "constrained",
            "power_source_limit",
            constrained,
            conflict,
        )
    if wrote_ok and has_readback and not signature:
        status, reason = _steady_status(targets)
        clean = replace(
            memory,
            pending_signature=None,
            pending_since=None,
            failures=0,
            next_retry_at=now + VERIFY_S,
            last_write_at=now,
            live_limit_signature=None,
        )
        return ReconcileDecision("verify", status, reason, clean, conflict)
    if wrote_ok and not has_readback:
        pending = replace(
            memory,
            pending_signature=None,
            pending_since=None,
            next_retry_at=now + heartbeat,
            last_write_at=now,
        )
        return ReconcileDecision(
            "verify",
            "unverifiable",
            "read_unavailable",
            pending,
            conflict,
        )
    failures = memory.failures + 1
    if failures <= len(RETRY_S):
        delay = RETRY_S[failures - 1]
        retry = replace(
            memory,
            failures=failures,
            next_retry_at=now + delay,
            last_write_at=now,
        )
        return ReconcileDecision(
            "retry",
            "settling",
            "write_rejected",
            retry,
            conflict,
        )
    degraded_rounds = failures - len(RETRY_S) - 1
    degraded = replace(
        memory,
        failures=failures,
        next_retry_at=now + min(DEGRADED_RETRY_S * 2 ** min(degraded_rounds, 8),
                                DEGRADED_RETRY_MAX_S),
        last_write_at=now,
    )
    return ReconcileDecision(
        "degrade",
        "rejected",
        "write_rejected",
        degraded,
        conflict,
    )
