"""JSAUX E-INK faceplate: finds the panel over Bluetooth LE and shows the frames the UI renders.

The UI draws every screen and hands over packed 1 bpp frames. Only the worker thread touches the
radio and the GATT link; the other threads queue frames and raise flags. One frame waits at a time,
the panel's battery is spent through a refresh budget, and the link is open only to transfer.
"""

import base64
import fcntl
import hashlib
import json
import os
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from json_store import atomic_json_save

from ..core.governor import LOW_BATTERY_PCT, Decision, Governor, Limits
from ..core.scrub import scrub
from . import protocol
from .bluez import Advert, Snapshot
from .session import Session

# The sleep picture beats what the user asked for, which beats what the UI schedules.
PRIORITY = {"scheduled": 0, "user": 1, "restore": 2}
# Every refresh drains the panel's battery (the vendor rates it at 22 days at one per minute), so the
# budget caps automatic refreshes near that rate; the UI decides when a refresh is worth it.
LIMITS = Limits(min_gap={"scheduled": 50.0, "live": 50.0, "alert": 20.0}, automatic_per_hour=70,
                automatic_per_day=1500, user_per_hour=120, restore_per_hour=12, daily_ceiling=2000)
VENDOR_LEASE = Path("/tmp/jsaux-ble-adapter.lock")
_LOOK_S = 30.0
_SCAN_S = 12.0
_LINGER_S = 20.0
_RETRY_S = (10.0, 60.0, 300.0, 900.0)
_NOT_FOUND_S = (30.0, 120.0, 300.0)
_BUSY_S = 30.0
_SAFE_TRANSFERS = 3
# Failures the slower safe mode can help with; a link too slow for fast mode is slower still in it.
_SAFE_AFTER = frozenset({"write", "rejected", "invalid", "ack", "disconnected", "notify"})
_RESCAN_S = 10.0
_ADVERT_BATTERY_S = 3600.0
# How long a charge reading still says anything about the panel. Older than this it is unknown: the
# plate may have been charged since, and a budget held down by a stale 3 % would never let go.
_BATTERY_FRESH_S = 3600.0
# BlueZ drops an unpaired device ~30 s after it stops listening; the panel is still there.
_SEEN_S = 900.0
# What BlueZ answers once it has dropped the device object the advert points at, which it does for
# an unpaired panel while the machine sleeps. The panel is there; the path to it is not.
_GONE_MARKS = ("unknownobject", "does not exist")
_BATTERY_LOG_GAP_S = 3600.0
_BATTERY_LOG_SPAN_S = 14 * 24 * 3600.0


class Radio(Protocol):
    def snapshot(self) -> Snapshot: ...
    def discover(self, seconds: float, done: Callable[[Snapshot], bool]) -> Snapshot: ...
    def open(self, advert: Advert): ...


@contextmanager
def vendor_lease(path: Path = VENDOR_LEASE, owners: frozenset[int] = frozenset({0, 1000})) -> Iterator[str]:
    """Hold the lock the vendor's app takes around its own transfers: `absent` when that app never
    created it, `held` while we hold it, `busy` while the app does. /tmp is world-writable: a lock
    file another account planted is ignored."""
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        yield "absent"
        return
    try:
        if os.fstat(fd).st_uid not in owners:
            yield "absent"
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield "busy"
            return
        yield "held"
    finally:
        os.close(fd)


@dataclass
class Request:
    frame: bytes
    digest: str
    kind: str
    scene: str | None
    done: threading.Event = field(default_factory=threading.Event)
    outcome: str = "queued"

    def settle(self, outcome: str) -> None:
        """A request ends once; later outcomes (a superseded frame that still went out) are ignored."""
        if not self.done.is_set():
            self.outcome = outcome
            self.done.set()


def _settled(frame: bytes, digest: str, kind: str, scene: str | None, outcome: str) -> Request:
    request = Request(frame, digest, kind, scene)
    request.settle(outcome)
    return request


def frame_digest(frame: bytes) -> str:
    return hashlib.sha1(frame).hexdigest()


def decode_frame(data: object) -> bytes:
    if isinstance(data, (bytes, bytearray)):
        frame = bytes(data)
    else:
        try:
            frame = base64.b64decode(str(data or ""), validate=True)
        except ValueError:
            raise ValueError("frame is not base64") from None
    if len(frame) != protocol.FRAME_BYTES:
        raise ValueError(f"frame must be {protocol.FRAME_BYTES} bytes")
    return frame


def _battery_log(value) -> list[list[float]]:
    items = value if isinstance(value, list) else []
    return [[float(item[0]), int(item[1])] for item in items
            if isinstance(item, list) and len(item) == 2 and isinstance(item[0], (int, float))
            and isinstance(item[1], int) and 0 <= item[1] <= 100][-400:]


class EInkService:
    def __init__(self, *, store_path: Path, radio: Radio, log: Callable[..., None], enabled: bool = True,
                 official_active: Callable[[], bool] = lambda: False,
                 lease: Callable[[], object] = vendor_lease,
                 clock: Callable[[], float] = time.time, monotonic: Callable[[], float] = time.monotonic):
        self._store_path = Path(store_path)
        self._sleep_path = self._store_path.with_name("jsaux_eink_sleep.bin")
        self._radio, self._log, self._enabled = radio, log, enabled
        self._official_active, self._lease = official_active, lease
        self._clock, self._monotonic = clock, monotonic
        self._lock = threading.RLock()
        stored = self._load()
        address = stored.get("address")
        self._address: str | None = address if isinstance(address, str) and address else None
        governor = stored.get("governor")
        self._governor = Governor(clock, governor if isinstance(governor, dict) else None, LIMITS,
                                  battery=self._fresh_battery)
        self._battery_log = _battery_log(stored.get("battery_log"))
        self._sleep_frame: bytes | None = self._read_sleep_frame()
        self._bluetooth = "unknown"
        self._advert: Advert | None = None
        self._live = False
        self._seen_at = float("-inf")
        self._battery: int | None = None
        self._battery_at: float | None = None
        self._battery_source: str | None = None
        self._probe = "idle"
        self._busy_by: str | None = None
        self._pending: Request | None = None
        self._link = None
        self._link_address: str | None = None
        self._link_until = 0.0
        self._in_flight: Request | None = None
        self._radio_busy = False
        # Bumped by forget(): a transfer that started before must not bring the old panel back.
        self._generation = 0
        self._drop_link = False
        self._stopping = False
        self._next_look = 0.0
        self._scanned_at = float("-inf")
        self._search = False
        self._sleep_lock = threading.Lock()
        self._retry_at = 0.0
        self._failures = 0
        self._not_found = 0
        # Whether the path to the panel was already thrown away and looked up again since the last
        # frame that went out: it is worth doing once, not over and over.
        self._rediscovered = False
        self._safe_left = 0
        self._last_push: dict | None = None
        self._wake: Callable[[], None] = lambda: None

    def bind_wake(self, wake: Callable[[], None]) -> None:
        self._wake = wake

    # Commands from the UI (any thread) ------------------------------------------------------

    def push(self, frame: bytes, kind: str, scene: str | None = None) -> Request:
        if kind not in PRIORITY:
            raise ValueError(f"unknown kind {kind!r}")
        digest = frame_digest(frame)
        with self._lock:
            waiting = self._pending
            # While another frame is on its way, the one on the panel now will not be there for long.
            if digest == self._governor.last_shown and self._in_flight is None:
                # Already on the panel: whatever waits behind it is dropped if this request outranks it.
                if waiting is not None and PRIORITY[kind] >= PRIORITY[waiting.kind]:
                    self._pending = None
                    waiting.settle("superseded")
                return _settled(frame, digest, kind, scene, "duplicate")
            if waiting is not None and waiting.digest == digest:
                if PRIORITY[kind] > PRIORITY[waiting.kind]:
                    waiting.kind = kind
                    self._retry_at = 0.0
                request = waiting
            elif waiting is not None and PRIORITY[kind] < PRIORITY[waiting.kind]:
                return _settled(frame, digest, kind, scene, "superseded")
            else:
                if waiting is not None:
                    waiting.settle("superseded")
                request = self._pending = Request(frame, digest, kind, scene)
                if kind != "scheduled":
                    self._retry_at = 0.0
        self._wake()
        return request

    def search(self) -> None:
        with self._lock:
            self._search = True
            self._not_found = 0
            self._retry_at = 0.0
        self._wake()

    def forget(self) -> None:
        with self._lock:
            self._address = None
            self._generation += 1
            self._advert, self._live, self._seen_at = None, False, float("-inf")
            self._battery = self._battery_at = self._battery_source = None
            self._governor.forget_shown()
            self._cancel_pending("forgotten")
            self._drop_link = True
        self._log("INFO", "eink_forgotten")
        self._save()
        self._wake()

    def set_sleep_frame(self, frame: bytes | None) -> None:
        with self._sleep_lock:
            with self._lock:
                self._sleep_frame = frame
            try:
                if frame is None:
                    self._sleep_path.unlink(missing_ok=True)
                    return
                self._sleep_path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=self._sleep_path.parent, prefix=".sleep-")
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(frame)
                    os.replace(tmp, self._sleep_path)
                except BaseException:
                    Path(tmp).unlink(missing_ok=True)
                    raise
            except OSError as error:
                self._log("WARNING", "eink_save_failed", error=scrub(error))

    def suspend(self, wait_s: float) -> str:
        """Leave the sleep picture on the panel before the machine sleeps; e-ink keeps it unpowered."""
        with self._lock:
            frame = self._sleep_frame
            # Steam warns ~60 ms before logind, which then waits at most 5 s. Connecting alone takes
            # ~3 s (BlueZ forgets an unpaired panel), so only an open link can finish in time; a
            # transfer cut by the sleep would leave the panel half drawn.
            in_time = self._bluetooth == "on" and (self._link is not None or
                                                   (self._in_flight is not None and self._in_flight.kind == "restore"))
        if frame is None or not self._enabled:
            return "none"
        if not in_time:
            # Connecting from scratch does not fit in what logind waits: the UI keeps a page that
            # does not go stale on the panel while nobody is around, so this is not a frozen clock.
            self._log("INFO", "eink_sleep_frame", outcome="no_time")
            return "no_time"
        request = self.push(frame, "restore", "sleep")
        if wait_s > 0 and request.done.wait(wait_s):
            self._log("INFO", "eink_sleep_frame", outcome=request.outcome)
        elif wait_s > 0:
            self._log("WARNING", "eink_sleep_frame", outcome="late")
        return request.outcome

    def resume(self) -> None:
        with self._lock:
            # A sleep picture that did not make it before the machine slept would now cover the UI.
            if self._pending is not None and self._pending.kind == "restore":
                self._cancel_pending("expired")
            self._drop_link = True
            self._next_look = 0.0
            self._retry_at = 0.0
        self._wake()

    def state(self) -> dict:
        with self._lock:
            advert = self._advert
            return {
                "supported": self._enabled,
                "bluetooth": self._bluetooth,
                "detected": advert is not None,
                "remembered": self._address is not None,
                "rssi": advert.rssi if advert else None,
                "battery": self._battery,
                "battery_at": self._battery_at,
                "battery_source": self._battery_source,
                "battery_log": [list(item) for item in self._battery_log[-48:]],
                "probe": self._probe,
                "busy_by": self._busy_by,
                "pending": self._pending.kind if self._pending else None,
                "last_push": dict(self._last_push) if self._last_push else None,
                "writes": self._governor.stats(),
                "sleep_frame": self._sleep_frame is not None,
                "shown": self._governor.last_shown,
            }

    def log(self, level: str, message: str, **fields) -> None:
        self._log(level, message, **fields)

    def start(self) -> None:
        """A plugin reload in the same process starts a new worker on this service."""
        with self._lock:
            self._stopping = False

    def stop(self) -> None:
        """Called after the worker stopped or gave up waiting; a tick still running closes the link."""
        with self._lock:
            self._stopping = True
            self._cancel_pending("stopped")
            busy = self._radio_busy
        if not busy:
            self._close_link()
        self._save()

    def _cancel_pending(self, outcome: str) -> None:
        if self._pending is not None:
            self._pending.settle(outcome)
            self._pending = None

    # Worker -------------------------------------------------------------------------------------

    def tick(self) -> None:
        if not self._enabled:
            return
        with self._lock:
            if self._stopping:
                return
            self._radio_busy = True
        try:
            self._drop_stale_link()
            self._tick()
        finally:
            self._drop_stale_link()
            with self._lock:
                self._radio_busy = False

    def _drop_stale_link(self) -> None:
        with self._lock:
            drop = self._stopping or self._drop_link or (self._link is not None and self._monotonic() >= self._link_until)
            self._drop_link = False
        if drop:
            self._close_link()

    def _tick(self) -> None:
        now = self._monotonic()
        with self._lock:
            search, request = self._search, self._pending
            due = request is not None and now >= self._retry_at
        if search:
            self._scan()
        elif now >= self._next_look or (due and not self._live):
            self._look(now)
        if due:
            self._deliver(request)

    def _current(self, request: Request) -> bool:
        with self._lock:
            return self._pending is request and not self._stopping

    def _look(self, now: float) -> None:
        try:
            self._apply(self._radio.snapshot())
        except Exception as error:  # noqa: BLE001 - D-Bus down or BlueZ missing must not stop the worker
            self._note_bluetooth("error", scrub(repr(error)))
        self._next_look = now + _LOOK_S

    def _scan(self) -> None:
        with self._lock:
            self._search = False
            if self._monotonic() - self._scanned_at < _RESCAN_S:
                return
            self._scanned_at = self._monotonic()
            if self._bluetooth in ("on", "unknown"):
                self._probe = "searching"
        self._log("INFO", "eink_scan")
        try:
            snap = self._radio.discover(_SCAN_S, lambda s: self._pick(s) is not None)
        except Exception as error:  # noqa: BLE001
            self._note_bluetooth("error", scrub(repr(error)))
            return
        self._apply(snap)
        with self._lock:
            # It advertises whenever it is not connected: a full scan without it means it is gone.
            missing = not self._live and self._bluetooth == "on"
            lost = missing and self._advert is not None
            if missing:
                self._advert = None
                self._probe = "not_found"
        if lost:
            self._log("INFO", "eink_lost", rssi=None)
        if missing:
            self._log("INFO", "eink_not_found")

    def _pick(self, snap: Snapshot) -> Advert | None:
        if self._address is not None:
            return next((a for a in snap.adverts if a.address == self._address), None)
        # Nothing remembered yet: only something that calls itself the faceplate and, when its advert
        # says so, has its geometry; with several around, the closest one.
        candidates = [a for a in snap.adverts if protocol.is_display_name(a.name)
                      and (a.info is None or a.info.is_panel())]
        return max(candidates, key=lambda a: a.rssi if a.rssi is not None else -999, default=None)

    def _apply(self, snap: Snapshot) -> None:
        state = "missing" if snap.adapter is None else ("on" if snap.powered else "off")
        self._note_bluetooth(state)
        advert = self._pick(snap) if state == "on" else None
        now = self._monotonic()
        with self._lock:
            was = self._advert is not None
            self._live = advert is not None
            if advert is not None:
                self._seen_at = now
            elif state == "on" and now - self._seen_at < _SEEN_S:
                advert = self._advert
            self._advert = advert
            if self._live and advert.info is not None and (
                    self._battery_source != "panel" or self._battery_at is None
                    or self._clock() - self._battery_at >= _ADVERT_BATTERY_S):
                self._note_battery(advert.info.battery, "advert")
            if advert is not None and (self._probe in ("idle", "searching", "not_found")
                                       or (self._probe == "busy" and self._pending is None)):
                self._probe, self._busy_by = "ready", None
        if was != (advert is not None):
            self._log("INFO", "eink_detected" if advert else "eink_lost", rssi=advert.rssi if advert else None)

    def _note_bluetooth(self, value: str, detail: str | None = None) -> None:
        with self._lock:
            changed = value != self._bluetooth
            self._bluetooth = value
            if value != "on":
                self._advert, self._live = None, False
                self._probe = "bluetooth_" + value
                self._drop_link = True
            elif self._probe.startswith("bluetooth_"):
                self._probe = "idle"
        if changed:
            self._log("WARNING" if value == "error" else "INFO", "eink_bluetooth", state=value, detail=detail)

    def _fresh_battery(self) -> int | None:
        """What the panel last said about its charge, while that is recent enough to mean anything.

        Read without the lock: the budget asks for it from inside it.
        """
        percent, at = self._battery, self._battery_at
        if percent is None or at is None or self._clock() - at >= _BATTERY_FRESH_S:
            return None
        return percent

    def _note_battery(self, percent: int, source: str) -> None:
        now = self._clock()
        self._battery, self._battery_at, self._battery_source = percent, now, source
        if not self._battery_log or now - self._battery_log[-1][0] >= _BATTERY_LOG_GAP_S:
            self._battery_log.append([now, percent])
            self._battery_log = [item for item in self._battery_log if now - item[0] < _BATTERY_LOG_SPAN_S]

    def _deliver(self, request: Request) -> None:
        with self._lock:
            if self._pending is not request:
                return
            decision = self._governor.decide(request.digest, request.kind)
            if decision not in (Decision.ALLOW, Decision.DUPLICATE):
                self._retry_at = self._monotonic() + self._governor.retry_in(request.kind, None, decision)
        if decision is Decision.DUPLICATE:
            self._finish(request, "duplicate")
        if decision is not Decision.ALLOW:
            return
        if self._official_active():
            self._hold("jsaux")
            return
        if not self._live:
            self._scan()
        with self._lock:
            advert = self._advert if self._live else None
        if not self._current(request):
            return
        if advert is None:
            with self._lock:
                if self._pending is request:
                    self._retry_at = self._monotonic() + _NOT_FOUND_S[min(self._not_found, len(_NOT_FOUND_S) - 1)]
                    self._not_found += 1
            return
        if advert.connected and self._link is None:
            self._hold("other")
            return
        # Looking for the panel may have brought a fresher charge with it: what the budget allowed a
        # moment ago, with an older reading, is worth asking again before spending it.
        with self._lock:
            if self._pending is not request:
                return
            decision = self._governor.decide(request.digest, request.kind)
            if decision not in (Decision.ALLOW, Decision.DUPLICATE):
                self._retry_at = self._monotonic() + self._governor.retry_in(request.kind, None, decision)
        if decision is Decision.DUPLICATE:
            self._finish(request, "duplicate")
        if decision is not Decision.ALLOW:
            return
        with self._lease() as lease:
            if lease == "busy":
                self._hold("jsaux")
                return
            self._transfer(request, advert, linger=lease == "absent")

    def _hold(self, by: str) -> None:
        with self._lock:
            changed = self._busy_by != by
            self._busy_by, self._probe = by, "busy"
            if self._pending is not None:
                self._retry_at = self._monotonic() + _BUSY_S
        if changed:
            self._log("INFO", "eink_busy", by=by)

    def _transfer(self, request: Request, advert: Advert, linger: bool = True) -> None:
        # The sleep picture has a few seconds before the machine sleeps: never the slow mode for it.
        fast = self._safe_left == 0 or request.kind == "restore"
        with self._lock:
            self._busy_by, self._probe = None, "sending"
            generation = self._generation
        if self._link is not None and self._link_address != advert.address:
            self._close_link()
        started = self._monotonic()
        try:
            if self._link is None:
                link = self._radio.open(advert)
                with self._lock:
                    self._link, self._link_address = link, advert.address
            if not self._current(request):
                # Superseded while connecting: the newer frame goes out on the next tick, same link.
                with self._lock:
                    self._probe = "ready"
                    self._link_until = self._monotonic() + (_LINGER_S if linger else 0.0)
                return
            # The panel says what it has left in the same breath as its geometry. That is the only
            # charge that is certainly current, so the budget hears it before 360 packets go out.
            session = Session(self._link, self._monotonic)
            info = session.query_info()
            with self._lock:
                self._note_battery(info.battery, "panel")
                # Asking the panel about itself takes a moment, and anything may have happened in
                # it: the user putting the picture that is up there back, which drops this frame.
                # The check and the flag that stops it being dropped again go under one lock.
                superseded = self._pending is not request or self._stopping
                decision = Decision.ALLOW if superseded else self._governor.decide(request.digest, request.kind)
                if superseded or decision is not Decision.ALLOW:
                    self._probe = "ready"
                    self._link_until = self._monotonic() + self._linger_s(linger)
                    if not superseded and self._pending is request:
                        self._retry_at = self._monotonic() + self._governor.retry_in(request.kind, None, decision)
                else:
                    self._in_flight = request
            if superseded:
                return
            if decision is not Decision.ALLOW:
                if decision is Decision.DUPLICATE:
                    self._finish(request, "duplicate")
                else:
                    self._log("INFO", "eink_push_held", kind=request.kind, battery=info.battery,
                              decision=decision.value)
                return
            try:
                sent = session.send_frame(request.frame, fast=fast, info=info)
            finally:
                with self._lock:
                    self._in_flight = None
        except Exception as error:  # noqa: BLE001 - any failure backs off; a bug must not retry every second
            self._failed(request, error, fast)
            return
        seconds = round(self._monotonic() - started, 2)
        with self._lock:
            self._governor.record(request.digest, ok=True, kind=request.kind)
            self._failures = self._not_found = 0
            self._rediscovered = False
            self._safe_left = max(0, self._safe_left - 1)
            self._probe = "ready"
            if generation == self._generation:
                self._address = advert.address
            self._note_battery(sent.info.battery, "panel")
            self._last_push = {"at": self._clock(), "ok": True, "kind": request.kind, "scene": request.scene,
                               "seconds": seconds, "packets": sent.packets, "fast": sent.fast}
            self._link_until = self._monotonic() + self._linger_s(linger)
        self._log("INFO", "eink_push", kind=request.kind, scene=request.scene, seconds=seconds,
                  packets=sent.packets, fast=sent.fast, battery=sent.info.battery)
        self._finish(request, "shown")
        self._save()

    def _linger_s(self, allowed: bool) -> float:
        """How long the link waits after a frame, with nothing else to send.

        Measured on a Steam Machine: writing a frame over an open link takes ~3.1 s, which fits the
        5 s logind gives a delay inhibitor, while finding and connecting to the panel first takes
        4.7 to 7.9 s, which does not. Waiting a little after every frame is what lets a suspend soon
        after a refresh leave its picture up. An open link costs the panel more than advertising
        does, so a panel running low is let go of at once; the backend does not know how close the
        machine is to sleeping, and asking the UI for that would cost a round trip on every frame.
        Keeping the link past the vendor's lock would lock that app out for as long.
        """
        charge = self._fresh_battery()
        if not allowed or (charge is not None and charge < LOW_BATTERY_PCT):
            return 0.0
        return _LINGER_S

    def _failed(self, request: Request, error: Exception, fast: bool) -> None:
        stage = getattr(error, "stage", None) or type(error).__name__
        # A device object that is no longer there is not a panel that is no longer there: BlueZ
        # forgets an unpaired device while the machine sleeps, and the advert in hand points at
        # nothing. Waiting out a backoff only keeps the panel blank for longer; looking for it again
        # takes a second. Once per frame, so a panel that really is gone still backs off.
        vanished = any(mark in str(error).lower() for mark in _GONE_MARKS)
        self._close_link()
        with self._lock:
            lost_path = vanished and not self._rediscovered
            wait = 0.0 if lost_path else _RETRY_S[min(self._failures, len(_RETRY_S) - 1)]
            self._failures += 1
            if stage in _SAFE_AFTER:
                self._safe_left = _SAFE_TRANSFERS
            if lost_path:
                self._rediscovered = True
                self._advert, self._live, self._seen_at = None, False, float("-inf")
                self._scanned_at = float("-inf")
                self._search = True
            if self._pending is request:
                self._retry_at = self._monotonic() + wait
            self._probe = "failed"
            self._last_push = {"at": self._clock(), "ok": False, "kind": request.kind, "scene": request.scene,
                               "stage": stage, "fast": fast}
        # Packets may have reached the panel before the failure: what it shows is no longer known.
        with self._lock:
            self._governor.forget_shown()
        self._log("WARNING", "eink_push_failed", stage=stage, error=scrub(error), kind=request.kind,
                  fast=fast, failures=self._failures, retry_s=wait, rediscover=lost_path)
        if lost_path:
            # The next tick looks for the panel again instead of waiting for the next round.
            self._wake()
        if request.kind == "restore":
            # The machine is going to sleep: a retry would land after it wakes up.
            self._finish(request, "failed")

    def _finish(self, request: Request, outcome: str) -> None:
        with self._lock:
            if self._pending is request:
                self._pending = None
        request.settle(outcome)

    def _close_link(self) -> None:
        with self._lock:
            link, self._link, self._link_address = self._link, None, None
        if link is not None:
            try:
                link.close()
            except Exception as error:  # noqa: BLE001 - a dead link must not block the next one
                self._log("WARNING", "eink_close_failed", error=scrub(repr(error)))

    # Persistence ----------------------------------------------------------------------------

    def _read_sleep_frame(self) -> bytes | None:
        try:
            data = self._sleep_path.read_bytes()
        except OSError:
            return None
        return data if len(data) == protocol.FRAME_BYTES else None

    def _load(self) -> dict:
        try:
            data = json.loads(self._store_path.read_text())
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        with self._lock:
            data = {"address": self._address, "governor": self._governor.snapshot(),
                    "battery_log": self._battery_log}
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json_save(str(self._store_path), data)
        except OSError as error:
            self._log("WARNING", "eink_save_failed", error=str(error))
