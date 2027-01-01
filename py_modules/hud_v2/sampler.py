import threading
import time
from collections import deque
from typing import Callable

from .frames import downsample, frame_stats

FRAME_TARGETS = {"margin_30": 30, "margin_40": 40, "margin_60": 60}
# Frame generation: the multiplier in use and the game's own frames, read from what Panel configured and observed.
FRAMEGEN_METRICS = {"fg_mult", "fg_base"}
FRAME_METRICS = {"fps", "low1", "frametime", "fps_per_watt", *FRAME_TARGETS, *FRAMEGEN_METRICS}
# playtime is Steam's own count: the frontend adds it to the session the sampler reports.
LOCAL_METRICS = {"clock", "date", "session", "playtime"}
HISTORY_S = 10.0
FPS_WINDOW_S = 1.0
STALE_S = 2.0
# A game absent for longer than this and then seen again is a new launch; shorter is a trip to Steam's menu.
RELAUNCH_GAP_S = 60.0
SERIES_POINTS = 90
FPS_BUCKET_S = 0.5


class HudSampler:
    """One overlay snapshot: frame stats from gamescope plus the sensors the design shows."""

    def __init__(
        self,
        perf,
        app_id: Callable[[], int | None],
        read_sensors: Callable[[set[str]], dict],
        clock: Callable[[], float] = time.monotonic,
        read_framegen: Callable[[int], dict | None] | None = None,
    ):
        self._perf = perf
        self._app_id = app_id
        self._read_sensors = read_sensors
        self._read_framegen = read_framegen
        self._clock = clock
        self._frames: deque[tuple[float, float]] = deque()
        self._after = float("-inf")
        self._app: int | None = None
        self._gone_at: float | None = None
        self._started = clock()
        # The last real reading, kept for the support report after the game is gone.
        self.measured: dict | None = None
        self.last_values: dict = {}
        self.last_values_at: float | None = None
        self._lock = threading.Lock()

    def snapshot(self, metrics: set[str]) -> dict:
        with self._lock:
            return self._snapshot(metrics)

    def _snapshot(self, metrics: set[str]) -> dict:
        now = self._clock()
        app = self._app_id()
        if app is None:
            if self._gone_at is None:
                self._gone_at = now
        elif app != self._app or (self._gone_at is not None and now - self._gone_at > RELAUNCH_GAP_S):
            self._gone_at = None
            self._app, self._started = app, now
            self._frames.clear()
            self._after = float("-inf")
        else:
            self._gone_at = None
        newest, frames = self._perf.frames_since(self._after)
        for at, ns in frames:
            self._frames.append((at, ns / 1e6))
            self._after = max(self._after, at)
        while self._frames and now - self._frames[0][0] > HISTORY_S:
            self._frames.popleft()
        live = app is not None and newest is not None and now - newest <= STALE_S and bool(self._frames)

        values: dict = {metric: None for metric in metrics}
        if live:
            recent = [ms for at, ms in self._frames if now - at <= FPS_WINDOW_S]
            stats = frame_stats(recent)
            values.update({"fps": stats["fps"], "frametime": stats["frametime_ms"],
                           "low1": frame_stats([ms for _at, ms in self._frames])["low1"]})
            if stats["fps"] is not None:
                self.measured = {"appid": app, "fps": stats["fps"], "at": now}
            if stats["frametime_ms"] is not None:
                for metric in metrics & FRAME_TARGETS.keys():
                    values[metric] = 1000 / FRAME_TARGETS[metric] - stats["frametime_ms"]
        details = {}
        if live and metrics & FRAMEGEN_METRICS and self._read_framegen is not None:
            framegen = self._read_framegen(app) or {}
            multiplier = framegen.get("multiplier")
            if isinstance(framegen.get("model"), str):
                details["framegen"] = {"model": framegen["model"]}
                # An adaptive multiplier isn't published: the model is named, without a multiplier or base FPS.
                if type(multiplier) is int and multiplier > 1:
                    # gamescope counts every presented frame, generated ones included: the game's own are a share of them.
                    values["fg_mult"] = multiplier
                    if values.get("fps") is not None:
                        values["fg_base"] = values["fps"] / multiplier
        if "session" in metrics:
            values["session"] = round(now - self._started)
        wanted = metrics - FRAME_METRICS - LOCAL_METRICS
        if "fps_per_watt" in metrics:
            wanted.add("battery_power")
        if wanted:
            read = self._read_sensors(wanted) or {}
            values.update({metric: read.get(metric) for metric in wanted})
            if "battery_compact" in wanted:
                details["batteryDetail"] = {"status": read.get("battery_status"), "seconds": read.get("battery_time")}
            if "fps_per_watt" in metrics and read.get("battery_status") == "Discharging":
                watts = read.get("battery_power")
                if watts is not None and watts > 0 and values.get("fps") is not None:
                    values["fps_per_watt"] = values["fps"] / watts
        self.last_values = {metric: values.get(metric) for metric in metrics}
        self.last_values_at = now
        return {
            **details,
            "at": now,
            "appid": app,
            "values": self.last_values,
            "series": {
                "frametime": downsample([ms for _at, ms in self._frames], SERIES_POINTS) if live else [],
                "fps": self._fps_series(now) if live else [],
            },
            "sources": {"fps": "gamescope" if live else "missing"},
        }

    def _fps_series(self, now: float) -> list[float]:
        buckets: dict[int, list[float]] = {}
        for at, ms in self._frames:
            buckets.setdefault(int((now - at) // FPS_BUCKET_S), []).append(ms)
        return [frame_stats(buckets[key])["fps"] for key in sorted(buckets, reverse=True)]
