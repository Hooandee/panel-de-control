from __future__ import annotations

import asyncio
import os
import tempfile
import threading
import time
from typing import Optional

import journal
from input_shortcut import ShortcutWatch

from .model import METRICS
from .sampler import FRAME_METRICS, LOCAL_METRICS, HudSampler
from .screenshots import ENCODE_SLOTS, ScreenshotLibrary
from .store import HudV2Store


CAPABILITY_SECOND_READ_S = 0.3
# A sensor that read empty (fan at 0 rpm, no GPU client yet) is probed again after this long; a positive is kept.
CAPABILITY_RETRY_S = 60.0
# Answered live on every read: a backend or gamescope that is not ready at the first probe comes up later.
LIVE_CAPABILITIES = FRAME_METRICS | {"tdp"}
# Matches the width the editor asks for its thumbnails.
SHOT_THUMB_WIDTH = 320
# Requests in flight at once, so a screen of thumbnails cannot occupy every thread the backend shares.
SHOT_REQUEST_SLOTS = ENCODE_SLOTS


class StreamUnsupported(Exception):
    """Decky without `emit`: the overlay cannot receive pushed snapshots."""


def _live_appid(value):
    return value if type(value) is int and 0 < value <= 0xFFFFFFFF else None


def _diary(event: str, **fields) -> None:
    diary = journal.active
    if diary is not None:
        diary.write("info", "hud", event, **fields)


async def _shortcut_event(name, value):
    try:
        import decky

        await decky.emit(name, value)
    except Exception as error:  # noqa: BLE001
        _diary("v2_shortcut_failed", error=type(error).__name__)


class HudV2Rpc:
    """Decky RPC surface of the custom overlay, mixed into the Plugin class by main.py."""

    _pad_recording = None
    _shortcut_timeout: Optional[asyncio.TimerHandle] = None
    _shortcut_watch: Optional[ShortcutWatch] = None
    _shortcut_appid: Optional[int] = None
    _hud_v2_settings: Optional[dict] = None
    _hud_v2_sampler: Optional[HudSampler] = None
    _hud_v2_task: Optional[asyncio.Task] = None
    _hud_v2_watching: bool = False
    _hud_v2_metrics: frozenset = frozenset()
    _hud_v2_stream: str = "idle"
    _hud_v2_last_emit: Optional[float] = None
    _hud_v2_live_appid: Optional[int] = None
    _hud_v2_lock: Optional[asyncio.Lock] = None
    _hud_v2_capabilities_cache: Optional[dict] = None
    _hud_v2_capabilities_at: float = 0.0
    _hud_v2_capabilities_lock = threading.Lock()
    _hud_v2_shots: Optional[ScreenshotLibrary] = None
    _hud_v2_shots_count: Optional[int] = None
    _hud_v2_shot_slots: Optional[asyncio.Semaphore] = None
    _hud_v2_warming: Optional[asyncio.Task] = None
    _hud_v2_warm_cancel: Optional[threading.Event] = None

    def _hud_v2_store_path(self) -> str:
        import decky

        return os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "hud_v2.json")

    def _hud_v2_store(self) -> HudV2Store:
        return HudV2Store(self._hud_v2_store_path())

    def _hud_v2_current(self) -> dict:
        if self._hud_v2_settings is None:
            self._hud_v2_settings = self._hud_v2_store().load()
        return self._hud_v2_settings

    async def _hud_v2_emit(self, payload: dict) -> None:
        import decky

        emit = getattr(decky, "emit", None)
        if emit is None:
            raise StreamUnsupported()
        await emit("hud_v2_snapshot", payload)

    def _hud_v2_capabilities(self) -> dict:
        # The probe sleeps between two reads, so it is shared; only negatives are ever probed again.
        with self._hud_v2_capabilities_lock:
            cached = self._hud_v2_capabilities_cache
            now = time.monotonic()
            if cached is None or (not all(cached.values()) and now - self._hud_v2_capabilities_at >= CAPABILITY_RETRY_S):
                probed = self._hud_v2_capabilities_probe()
                merged = {metric: bool((cached or {}).get(metric)) or found for metric, found in probed.items()}
                if merged != cached:
                    _diary("v2_sensors", missing=sorted(metric for metric, found in merged.items() if not found))
                cached = merged
                self._hud_v2_capabilities_cache = cached
                self._hud_v2_capabilities_at = now
        live = dict.fromkeys(FRAME_METRICS, self._hud_v2_has_gamescope())
        live["fps_per_watt"] = live["fps"] and cached.get("battery_power", False)
        live["tdp"] = self._hud_v2_tdp_capable()
        return {**cached, **live}

    def _hud_v2_tdp_capable(self) -> bool:
        return False

    def _hud_v2_framegen(self, app: int) -> dict | None:
        """{"model", "multiplier"} of the frame generator Panel runs in this game, or None."""
        return None

    def _hud_v2_capabilities_probe(self) -> dict:
        wanted = set(METRICS) - LIVE_CAPABILITIES - LOCAL_METRICS
        read = dict(self._hud_v2_sensors(wanted) or {})
        # CPU load and fdinfo GPU load are deltas: their first read only primes.
        time.sleep(CAPABILITY_SECOND_READ_S)
        read.update({k: v for k, v in (self._hud_v2_sensors(wanted) or {}).items() if v is not None})
        if read.get("battery") is not None:
            # Time left exists whenever there is a battery; it only reads empty while charging.
            read["battery_time"] = read.get("battery_time") or 0
        return {
            metric: metric in LOCAL_METRICS or read.get(metric) is not None
            for metric in METRICS
            if metric not in LIVE_CAPABILITIES
        }

    def _hud_v2_screenshots(self) -> ScreenshotLibrary:
        if self._hud_v2_shots is None:
            import decky

            home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
            runtime = getattr(decky, "DECKY_PLUGIN_RUNTIME_DIR", "") or tempfile.gettempdir()
            self._hud_v2_shots = ScreenshotLibrary(home, os.path.join(runtime, "hud-screenshots"))
        return self._hud_v2_shots

    async def list_hud_screenshots(self) -> list:
        """The user's Steam screenshots, newest first: `id`, `appid`, `mtime`. Empty where Steam keeps none."""
        try:
            shots = await asyncio.to_thread(self._hud_v2_screenshots().listing)
        except Exception as error:  # noqa: BLE001
            _diary("v2_screenshots_failed", error=type(error).__name__)
            shots = []
        self._hud_v2_shots_count = len(shots)
        self._hud_v2_warm(shots)
        return shots

    def _hud_v2_warm(self, shots: list) -> None:
        """Reduces the listed thumbnails in the background so the pickers find them ready."""
        if not shots or (self._hud_v2_warming is not None and not self._hud_v2_warming.done()):
            return
        library = self._hud_v2_screenshots()
        ids = [shot["id"] for shot in shots]
        cancel = self._hud_v2_warm_cancel = threading.Event()

        async def run() -> None:
            try:
                await asyncio.to_thread(library.warm, ids, SHOT_THUMB_WIDTH, cancel)
            except Exception as error:  # noqa: BLE001
                _diary("v2_screenshots_warm_failed", error=type(error).__name__)

        self._hud_v2_warming = asyncio.ensure_future(run())

    async def get_hud_screenshot(self, shot_id: str, width: int = 1280) -> Optional[str]:
        """One screenshot as a reduced JPEG data URL, None when it is gone or too heavy to send."""
        if self._hud_v2_shot_slots is None:
            self._hud_v2_shot_slots = asyncio.Semaphore(SHOT_REQUEST_SLOTS)
        try:
            async with self._hud_v2_shot_slots:
                return await asyncio.to_thread(self._hud_v2_screenshots().image, shot_id, width)
        except Exception as error:  # noqa: BLE001
            _diary("v2_screenshot_failed", error=type(error).__name__)
            return None

    async def get_hud_v2_state(self) -> dict:
        self._init()
        settings = await asyncio.to_thread(self._hud_v2_current)
        capabilities = await asyncio.to_thread(self._hud_v2_capabilities)
        return {
            "settings": settings,
            "capabilities": capabilities,
            "fpsSource": "gamescope" if capabilities["fps"] else "missing",
        }

    async def set_hud_v2(self, settings: dict) -> dict:
        self._init()
        saved = await asyncio.to_thread(self._hud_v2_store().save, settings)
        previous = self._hud_v2_settings or {}
        self._hud_v2_settings = saved
        if any(previous.get(k) != saved.get(k) for k in ("enabled", "mode", "shortcut")):
            self._sync_shortcut()
        _diary("v2_saved", mode=saved["mode"], enabled=saved["enabled"], active=saved["active"], skin=saved.get("skin"))
        return saved

    def _stop_pad_recording(self):
        if self._pad_recording is not None:
            watch, finish = self._pad_recording
            watch.stop.set()
            finish(None)
            self._pad_recording = None

    async def hud_v2_record_pad(self, action: str):
        if action == "keyboard":
            # Give the physical report priority over Steam Input's mapped key.
            await asyncio.sleep(0.04)
            return "busy" if self._pad_recording and self._pad_recording[0].capturing else None
        self._stop_pad_recording()
        if action != "start":
            return None
        loop = asyncio.get_running_loop()
        result = loop.create_future()

        def complete(chord):
            if not result.done():
                result.set_result(chord)

        async def preview(chord):
            if not result.done():
                await _shortcut_event("hud_v2_pad_preview", chord)

        def show(chord):
            if not loop.is_closed():
                asyncio.run_coroutine_threadsafe(preview(chord), loop)

        watch = ShortcutWatch(None, lambda chord: loop.call_soon_threadsafe(complete, chord), show)
        self._pad_recording = watch, complete
        watch.start()
        outcome = "cancelled"
        try:
            chord = await asyncio.wait_for(result, 15)
            if chord:
                outcome = "unavailable" if chord == "unavailable" else "recorded"
            return chord
        except asyncio.TimeoutError:
            outcome = "timeout"
            return None
        finally:
            _diary("v2_pad_recording", outcome=outcome, sources=watch.sources, heard=watch.heard)
            if self._pad_recording and self._pad_recording[0] is watch:
                self._stop_pad_recording()

    async def hud_v2_shortcut(self, appid=None) -> None:
        if _live_appid(appid) is None:
            self._stop_shortcut()
            return
        if self._shortcut_timeout:
            self._shortcut_timeout.cancel()
        # Expire the watch if the frontend disappears without disarming it.
        lease = asyncio.get_running_loop().call_later(12, self._stop_shortcut)
        self._shortcut_timeout = lease
        if appid == self._shortcut_appid and self._shortcut_watch:
            return
        if self._hud_v2_settings is None:
            saved = await asyncio.to_thread(self._hud_v2_store().load)
            if self._shortcut_timeout is not lease:
                return
            if self._hud_v2_settings is None:
                self._hud_v2_settings = saved
        self._shortcut_appid = appid
        self._sync_shortcut()

    def _stop_shortcut(self) -> None:
        if self._shortcut_timeout:
            self._shortcut_timeout.cancel()
            self._shortcut_timeout = None
        self._shortcut_appid = None
        self._sync_shortcut()

    def _sync_shortcut(self) -> None:
        settings = self._hud_v2_settings or {}
        appid = self._shortcut_appid
        key = settings.get("shortcut") if appid and settings.get("enabled") and settings.get("mode") == "v2" else None
        if self._shortcut_watch:
            self._shortcut_watch.stop.set()
            self._shortcut_watch = None
        if not key:
            return
        loop = asyncio.get_running_loop()

        async def emit():
            if self._shortcut_watch is watch:
                await _shortcut_event("hud_v2_toggle", appid)

        def notify():
            if not loop.is_closed():
                asyncio.run_coroutine_threadsafe(emit(), loop)

        watch = ShortcutWatch(key, notify)
        self._shortcut_watch = watch
        watch.start()

    async def hud_v2_watch(self, visible: bool, metrics: list, appid=None) -> bool:
        """`appid` is Steam's live id of the running game, the one gamescope knows a non-Steam shortcut by."""
        self._init()
        if self._hud_v2_lock is None:
            self._hud_v2_lock = asyncio.Lock()
        async with self._hud_v2_lock:
            frames_before = self._hud_v2_needs_frames()
            self._hud_v2_metrics = frozenset(m for m in metrics or [] if m in METRICS)
            visible = bool(visible)
            self._hud_v2_live_appid = _live_appid(appid) if visible else None
            if visible != self._hud_v2_watching:
                self._hud_v2_watching = visible
                _diary("v2_visible", visible=visible, metrics=sorted(self._hud_v2_metrics))
                await self._apply_stats_reader()
            elif self._hud_v2_needs_frames() != frames_before:
                await self._apply_stats_reader()
            running = self._hud_v2_task is not None and not self._hud_v2_task.done()
            if self._hud_v2_watching and not running:
                self._hud_v2_stream = "running"
                self._hud_v2_task = asyncio.create_task(self._hud_v2_loop())
            elif not self._hud_v2_watching:
                self._hud_v2_cancel()
        return True

    def _hud_v2_needs_frames(self) -> bool:
        """The gamescope frame reader is only worth running while the shown design has frame metrics."""
        return self._hud_v2_watching and bool(self._hud_v2_metrics & FRAME_METRICS)

    def _hud_v2_cancel(self) -> None:
        task, self._hud_v2_task = self._hud_v2_task, None
        if task is not None:
            task.cancel()
        self._hud_v2_stream = "idle"

    async def _hud_v2_loop(self) -> None:
        if self._hud_v2_sampler is None:
            self._hud_v2_sampler = HudSampler(self._gamescope_perf, self._gamescope_focus_app, self._hud_v2_sensors,
                                              read_framegen=self._hud_v2_framegen)
        sampler = self._hud_v2_sampler
        settings = await asyncio.to_thread(self._hud_v2_current)
        while True:
            try:
                snapshot = await asyncio.to_thread(sampler.snapshot, set(self._hud_v2_metrics))
                await self._hud_v2_emit(snapshot)
            except StreamUnsupported:
                self._hud_v2_stream = "unsupported"
                self._hud_v2_watching = False
                await self._apply_stats_reader()
                _diary("v2_stream_unsupported")
                return
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                if self._hud_v2_stream != "failing":
                    _diary("v2_snapshot_failed", error=type(error).__name__)
                self._hud_v2_stream = "failing"
            else:
                if self._hud_v2_stream == "failing":
                    _diary("v2_snapshot_recovered")
                self._hud_v2_stream = "running"
                self._hud_v2_last_emit = time.monotonic()
            settings = self._hud_v2_settings or settings
            await asyncio.sleep(1 / settings["rateHz"])

    def _hud_v2_stop(self) -> None:
        self._stop_pad_recording()
        self._stop_shortcut()
        self._hud_v2_watching = False
        self._hud_v2_cancel()
        if self._hud_v2_warm_cancel is not None:
            self._hud_v2_warm_cancel.set()
        # Unload is synchronous: release the gamescope readers that only the overlay was keeping alive.
        self._release_stats_readers_sync()

    def _support_hud_v2_state(self) -> dict:
        settings = self._hud_v2_settings or {}
        last = self._hud_v2_last_emit
        try:
            perf = self._gamescope_perf.diagnostics()
        except Exception:  # noqa: BLE001
            perf = None
        measured = self._hud_v2_sampler.measured if self._hud_v2_sampler else None
        values = self._hud_v2_sampler.last_values if self._hud_v2_sampler else {}
        values_at = self._hud_v2_sampler.last_values_at if self._hud_v2_sampler else None
        return {
            "mode": settings.get("mode"),
            "enabled": settings.get("enabled"),
            "active": settings.get("active"),
            "skin": settings.get("skin"),
            "missingSensors": sorted(metric for metric, found in (self._hud_v2_capabilities_cache or {}).items() if not found),
            "rateHz": settings.get("rateHz"),
            "shortcutConfigured": bool(settings.get("shortcut")),
            "shortcutDevices": self._shortcut_watch.connected if self._shortcut_watch else None,
            "watching": self._hud_v2_watching,
            "metrics": sorted(self._hud_v2_metrics),
            "stream": self._hud_v2_stream,
            "fpsSource": "gamescope" if self._hud_v2_has_gamescope() else "missing",
            "perf": perf,
            "lastFps": {
                "appid": measured["appid"],
                "fps": round(measured["fps"], 1),
                "ageS": round(time.monotonic() - measured["at"], 1),
            } if measured else None,
            "lastValues": {
                metric: round(value, 1) if isinstance(value, float) else value for metric, value in sorted(values.items())
            },
            "lastValuesAgeS": round(time.monotonic() - values_at, 1) if values_at is not None else None,
            "screenshots": self._hud_v2_shots_count,
            "lastEmitAgeS": round(time.monotonic() - last, 1) if last is not None else None,
        }
