"""Refresh budget for a faceplate: what each write costs (flash wear, battery) sets its limits."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

_HOUR = 3600.0
_DAY = 24 * _HOUR
_OWN_BUDGET = ("user", "boundary", "restore")
# A faceplate with its own battery spends it on every refresh, so the budget tightens as it empties:
# below LOW_BATTERY_PCT the gaps stretch and a live page settles down, below _CRITICAL_PCT only what the
# user asked for, and the picture left for the night, are worth the charge that is left.
LOW_BATTERY_PCT = 20
_LOW_FACTOR = 5.0
_LOW_LIVE_S = 15 * 60.0
_CRITICAL_PCT = 5


@dataclass(frozen=True)
class Limits:
    """Defaults are the JSAUX PIXEL's: every GIF it accepts is stored in its flash."""
    min_gap: dict = field(default_factory=lambda: {"scheduled": 20.0, "live": 60.0, "alert": 20.0})
    automatic_per_hour: int = 60
    automatic_per_day: int = 600
    user_per_hour: int = 240
    boundary_gap: float = 60.0
    boundary_per_hour: int = 30
    restore_per_hour: int = 60
    daily_ceiling: int = 1500



class Decision(Enum):
    ALLOW = "allow"
    DUPLICATE = "duplicate"
    TOO_SOON = "too_soon"
    BUDGET = "budget"


class Governor:
    def __init__(self, clock: Callable[[], float] = time.time, snapshot: dict | None = None,
                 limits: Limits | None = None, battery: Callable[[], int | None] = lambda: None):
        self._clock = clock
        self._limits = limits or Limits()
        self._battery = battery
        self._uploads: list[tuple[float, str, str | None]] = []
        self._last_hash: str | None = None
        self._restore(snapshot or {})

    def decide(self, content_hash: str, kind: str, metric: str | None = None) -> Decision:
        if content_hash == self._last_hash:
            return Decision.DUPLICATE
        now = self._clock()
        self._prune(now)
        if len(self._uploads) >= self._limits.daily_ceiling:
            return Decision.BUDGET
        charge = self._charge()
        if charge is not None and charge < _CRITICAL_PCT and kind not in ("user", "restore"):
            return Decision.BUDGET
        if kind == "user":
            recent = sum(1 for t, k, _ in self._uploads if k == "user" and now - t < _HOUR)
            return Decision.BUDGET if recent >= self._limits.user_per_hour else Decision.ALLOW
        if kind == "boundary":
            # A precomputed window runs out: without this upload a clock would loop back. It skips the
            # automatic budget but keeps its own, so a scene with a wrong expiry cannot hammer the flash.
            boundaries = [t for t, k, _ in self._uploads if k == "boundary" and now - t < _HOUR]
            if len(boundaries) >= self._limits.boundary_per_hour:
                return Decision.BUDGET
            if boundaries and now - max(boundaries) < self._limits.boundary_gap:
                return Decision.TOO_SOON
            return Decision.ALLOW
        if kind == "restore":
            # Putting the scene back after an alert or a resume: blocking it would leave the alert
            # (or a stale frame) up for an hour.
            restores = sum(1 for t, k, _ in self._uploads if k == "restore" and now - t < _HOUR)
            return Decision.BUDGET if restores >= self._limits.restore_per_hour else Decision.ALLOW
        automatic = [(t, k, m) for t, k, m in self._uploads if k not in _OWN_BUDGET]
        if sum(1 for t, _, _ in automatic if now - t < _HOUR) >= self._limits.automatic_per_hour:
            return Decision.BUDGET
        if len(automatic) >= self._limits.automatic_per_day:
            return Decision.BUDGET
        gap = self._gap(kind)
        relevant = self._relevant(kind, metric, automatic)
        if relevant and now - max(relevant) < gap:
            return Decision.TOO_SOON
        return Decision.ALLOW

    def retry_in(self, kind: str, metric: str | None = None, decision: "Decision | None" = None) -> float:
        now = self._clock()
        self._prune(now)
        automatic = [(t, k, m) for t, k, m in self._uploads if k not in _OWN_BUDGET]
        gap = self._gap(kind)
        if kind == "boundary":
            gap, relevant = self._limits.boundary_gap, [t for t, k, _ in self._uploads if k == "boundary"]
        else:
            relevant = self._relevant(kind, metric, automatic)
        wait = gap - (now - max(relevant)) if relevant else 0.0
        if decision is Decision.BUDGET or sum(1 for t, _, _ in automatic if now - t < _HOUR) >= self._limits.automatic_per_hour:
            wait = max(wait, 60.0)
        return max(1.0, wait)

    def record(self, content_hash: str, ok: bool, kind: str = "user", metric: str | None = None) -> None:
        if not ok:
            return
        self._uploads.append((self._clock(), kind, metric))
        self._last_hash = content_hash

    @property
    def last_shown(self) -> str | None:
        return self._last_hash

    def forget_shown(self) -> None:
        self._last_hash = None

    def stats(self) -> dict:
        now = self._clock()
        self._prune(now)
        return {
            "last_hour": sum(1 for t, _, _ in self._uploads if now - t < _HOUR),
            "last_day": len(self._uploads),
        }

    def snapshot(self) -> dict:
        return {"last_hash": self._last_hash, "uploads": [list(u) for u in self._uploads]}

    def _charge(self) -> int | None:
        try:
            charge = self._battery()
        except Exception:  # noqa: BLE001 - a budget must never fail over a reading
            return None
        return charge if isinstance(charge, int) and not isinstance(charge, bool) else None

    def _gap(self, kind: str) -> float:
        """How long after the last write of its kind another is worth it, given the charge left."""
        gap = self._limits.min_gap.get(kind, self._limits.min_gap["scheduled"])
        charge = self._charge()
        if charge is None or charge >= LOW_BATTERY_PCT:
            return gap
        return max(gap * _LOW_FACTOR, _LOW_LIVE_S if kind == "live" else 0.0)

    def _relevant(self, kind: str, metric: str | None, automatic: list) -> list[float]:
        if kind == "live":
            return [t for t, _, m in self._uploads if m == metric]
        if kind == "alert":
            # Alerts only wait for each other, so a burst collapses into one write per gap.
            return [t for t, k, _ in automatic if k == "alert"]
        return [t for t, _, _ in automatic]

    def _prune(self, now: float) -> None:
        # A wall clock set backwards would leave writes "in the future" blocking the gap for hours.
        self._uploads = [(min(t, now), k, m) for t, k, m in self._uploads if now - t < _DAY]

    def _restore(self, snapshot: dict) -> None:
        last = snapshot.get("last_hash")
        self._last_hash = last if isinstance(last, str) else None
        uploads = snapshot.get("uploads")
        if not isinstance(uploads, list):
            return
        for item in uploads:
            if (isinstance(item, list) and len(item) == 3 and isinstance(item[0], (int, float))
                    and isinstance(item[1], str) and (item[2] is None or isinstance(item[2], str))):
                self._uploads.append((float(item[0]), item[1], item[2]))
