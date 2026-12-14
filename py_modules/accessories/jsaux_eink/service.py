"""JSAUX E-INK faceplate: finds the panel over Bluetooth LE and shows the frames the UI renders.

The UI draws every screen and hands over packed 1 bpp frames. This service owns the radio from a
single worker thread: it keeps only the latest frame waiting, spends the panel's battery through a
refresh budget, and connects only to transfer.
"""

import base64
import fcntl
import hashlib
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from json_store import atomic_json_save

from ..core.governor import Decision, Governor, Limits
from . import protocol
from .bluez import Advert, Snapshot
from .session import LinkError, Session

KINDS = ("user", "scheduled", "restore")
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
_ADVERT_BATTERY_S = 3600.0
_BATTERY_LOG_GAP_S = 3600.0
_BATTERY_LOG_SPAN_S = 14 * 24 * 3600.0


class Radio(Protocol):
    def snapshot(self) -> Snapshot: ...
    def discover(self, seconds: float, done: Callable[[Snapshot], bool]) -> Snapshot: ...
    def open(self, advert: Advert): ...


@contextmanager
def vendor_lease(path: Path = VENDOR_LEASE) -> Iterator[bool]:
    """Hold the lock the vendor's app takes around its own transfers, if that app ever created it."""
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        yield True
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        os.close(fd)


@dataclass
class _Pending:
    frame: bytes
    digest: str
    kind: str
    scene: str | None
    done: threading.Event = field(default_factory=threading.Event)
    outcome: str = "queued"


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
        self._governor = Governor(clock, governor if isinstance(governor, dict) else None, LIMITS)
        log_ = stored.get("battery_log")
        self._battery_log: list[list[float]] = [
            [float(t), int(p)] for t, p in (log_ if isinstance(log_, list) else [])
            if isinstance(t, (int, float)) and isinstance(p, int)][-400:]
        self._sleep_frame: bytes | None = self._read_sleep_frame()
        self._bluetooth = "unknown"
        self._advert: Advert | None = None
        self._battery: int | None = None
        self._battery_at: float | None = None
        self._battery_source: str | None = None
        self._probe = "idle"
        self._busy_by: str | None = None
        self._pending: _Pending | None = None
        self._link = None
        self._link_until = 0.0
        self._next_look = 0.0
        self._search = False
        self._retry_at = 0.0
        self._failures = 0
        self._not_found = 0
        self._safe_left = 0
        self._last_push: dict | None = None
        self._wake: Callable[[], None] = lambda: None

    def bind_wake(self, wake: Callable[[], None]) -> None:
        self._wake = wake

    # Commands from the UI (any thread) ------------------------------------------------------

    def push(self, frame: bytes, kind: str, scene: str | None = None) -> _Pending:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        digest = frame_digest(frame)
        with self._lock:
            if digest == self._governor.last_shown:
                pending = _Pending(frame, digest, kind, scene, outcome="duplicate")
                pending.done.set()
                return pending
            if self._pending is not None and self._pending.digest == digest:
                return self._pending
            if self._pending is not None and self._pending.kind == "user" and kind != "user":
                # A frame the user asked for wins over a scheduled one queued after it.
                pending = _Pending(frame, digest, kind, scene, outcome="superseded")
                pending.done.set()
                return pending
            if self._pending is not None:
                self._pending.outcome = "superseded"
                self._pending.done.set()
            self._pending = _Pending(frame, digest, kind, scene)
            if kind == "user":
                self._retry_at = 0.0
        self._wake()
        return self._pending

    def search(self) -> None:
        with self._lock:
            self._search = True
            self._not_found = 0
            self._retry_at = 0.0
        self._wake()

    def forget(self) -> None:
        with self._lock:
            self._address = None
            self._advert = None
            self._battery = self._battery_at = self._battery_source = None
            self._governor.forget_shown()
            self._close_link()
        self._log("INFO", "eink_forgotten")
        self._save()

    def set_sleep_frame(self, frame: bytes | None) -> None:
        with self._lock:
            self._sleep_frame = frame
        try:
            if frame is None:
                self._sleep_path.unlink(missing_ok=True)
            else:
                tmp = self._sleep_path.with_suffix(".tmp")
                tmp.write_bytes(frame)
                os.replace(tmp, self._sleep_path)
        except OSError as error:
            self._log("WARNING", "eink_save_failed", error=str(error))

    def suspend(self, wait_s: float) -> str:
        """Leave the sleep picture on the panel before the machine sleeps; e-ink keeps it unpowered."""
        with self._lock:
            frame = self._sleep_frame
        if frame is None or not self._enabled:
            return "none"
        pending = self.push(frame, "restore", "sleep")
        pending.done.wait(wait_s)
        self._log("INFO", "eink_sleep_frame", outcome=pending.outcome)
        return pending.outcome

    def resume(self) -> None:
        with self._lock:
            self._close_link()
            self._next_look = 0.0
            self._retry_at = 0.0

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

    def stop(self) -> None:
        with self._lock:
            self._close_link()
            if self._pending is not None:
                self._pending.outcome = "stopped"
                self._pending.done.set()
                self._pending = None
        self._save()

    # Worker -------------------------------------------------------------------------------------

    def tick(self) -> None:
        if not self._enabled:
            return
        now = self._monotonic()
        with self._lock:
            if self._link is not None and now >= self._link_until and self._pending is None:
                self._close_link()
            search, pending = self._search, self._pending
            due = pending is not None and now >= self._retry_at
        if search:
            self._scan(now)
        elif now >= self._next_look or (due and self._advert is None):
            self._look(now)
        if due:
            self._deliver(pending, self._monotonic())

    def _look(self, now: float) -> None:
        try:
            self._apply(self._radio.snapshot(), now)
        except Exception as error:  # noqa: BLE001 - D-Bus down or BlueZ missing must not stop the worker
            self._note_bluetooth("error", str(error))
        self._next_look = now + _LOOK_S

    def _scan(self, now: float) -> None:
        with self._lock:
            self._search = False
            self._probe = "searching"
        self._log("INFO", "eink_scan")
        try:
            snap = self._radio.discover(_SCAN_S, lambda s: self._pick(s) is not None)
        except LinkError as error:
            self._note_bluetooth("error", str(error))
            return
        except Exception as error:  # noqa: BLE001
            self._note_bluetooth("error", repr(error))
            return
        self._apply(snap, self._monotonic())
        with self._lock:
            if self._advert is None and self._probe == "searching":
                self._probe = "not_found" if self._bluetooth == "on" else self._probe
                self._log("INFO", "eink_not_found")

    def _pick(self, snap: Snapshot) -> Advert | None:
        for advert in snap.adverts:
            if self._address is not None:
                if advert.address == self._address:
                    return advert
            elif advert.info is None or advert.info.is_panel():
                return advert
        return None

    def _apply(self, snap: Snapshot, now: float) -> None:
        if snap.adapter is None:
            self._note_bluetooth("missing")
        elif not snap.powered:
            self._note_bluetooth("off")
        else:
            self._note_bluetooth("on")
        advert = self._pick(snap) if snap.powered else None
        with self._lock:
            was = self._advert is not None
            self._advert = advert
            if advert is not None and advert.info is not None and (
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
                self._advert = None
                self._probe = "bluetooth_" + value
        if changed:
            self._log("WARNING" if value == "error" else "INFO", "eink_bluetooth", state=value, detail=detail)

    def _note_battery(self, percent: int, source: str) -> None:
        now = self._clock()
        self._battery, self._battery_at, self._battery_source = percent, now, source
        if not self._battery_log or now - self._battery_log[-1][0] >= _BATTERY_LOG_GAP_S:
            self._battery_log.append([now, percent])
            self._battery_log = [item for item in self._battery_log if now - item[0] < _BATTERY_LOG_SPAN_S]

    def _deliver(self, pending: _Pending, now: float) -> None:
        decision = self._governor.decide(pending.digest, pending.kind)
        if decision is Decision.DUPLICATE:
            self._finish(pending, "duplicate")
            return
        if decision is not Decision.ALLOW:
            with self._lock:
                self._retry_at = now + self._governor.retry_in(pending.kind, None, decision)
            return
        if self._official_active():
            self._hold(now, "jsaux", _BUSY_S)
            return
        advert = self._advert
        if advert is None:
            self._scan(now)
            advert = self._advert
        if advert is None:
            wait = _NOT_FOUND_S[min(self._not_found, len(_NOT_FOUND_S) - 1)]
            with self._lock:
                self._not_found += 1
                self._retry_at = self._monotonic() + wait
            return
        if advert.connected and self._link is None:
            self._hold(now, "other", _BUSY_S)
            return
        with self._lease() as leased:
            if not leased:
                self._hold(now, "jsaux", _BUSY_S)
                return
            self._transfer(pending, advert)

    def _hold(self, now: float, by: str, wait: float) -> None:
        with self._lock:
            changed = self._busy_by != by
            self._busy_by, self._probe = by, "busy"
            self._retry_at = now + wait
        if changed:
            self._log("INFO", "eink_busy", by=by)

    def _transfer(self, pending: _Pending, advert: Advert) -> None:
        fast = self._safe_left == 0
        with self._lock:
            self._busy_by, self._probe = None, "sending"
        started = self._monotonic()
        try:
            if self._link is None:
                self._link = self._radio.open(advert)
            sent = Session(self._link, self._monotonic).send_frame(pending.frame, fast=fast)
        except (LinkError, protocol.ProtocolError, OSError) as error:
            stage = getattr(error, "stage", type(error).__name__)
            with self._lock:
                self._close_link()
                wait = _RETRY_S[min(self._failures, len(_RETRY_S) - 1)]
                self._failures += 1
                self._safe_left = _SAFE_TRANSFERS
                self._retry_at = self._monotonic() + wait
                self._probe = "failed"
                self._last_push = {"at": self._clock(), "ok": False, "kind": pending.kind, "scene": pending.scene,
                                   "stage": stage, "fast": fast}
            self._log("WARNING", "eink_push_failed", stage=stage, error=str(error)[:160], kind=pending.kind,
                      fast=fast, failures=self._failures, retry_s=wait)
            if pending.kind == "restore":
                self._finish(pending, "failed")
            return
        seconds = round(self._monotonic() - started, 2)
        with self._lock:
            self._governor.record(pending.digest, ok=True, kind=pending.kind)
            self._failures = self._not_found = 0
            self._safe_left = max(0, self._safe_left - 1)
            self._probe = "ready"
            self._address = advert.address
            self._note_battery(sent.info.battery, "panel")
            self._last_push = {"at": self._clock(), "ok": True, "kind": pending.kind, "scene": pending.scene,
                               "seconds": seconds, "packets": sent.packets, "fast": sent.fast}
            self._link_until = self._monotonic() + (_LINGER_S if pending.kind == "user" else 0.0)
        self._log("INFO", "eink_push", kind=pending.kind, scene=pending.scene, seconds=seconds,
                  packets=sent.packets, fast=sent.fast, battery=sent.info.battery)
        self._finish(pending, "shown")
        self._save()

    def _finish(self, pending: _Pending, outcome: str) -> None:
        with self._lock:
            if self._pending is pending:
                self._pending = None
                if self._link is not None and self._monotonic() >= self._link_until:
                    self._close_link()
        pending.outcome = outcome
        pending.done.set()

    def _close_link(self) -> None:
        link, self._link = self._link, None
        if link is not None:
            try:
                link.close()
            except Exception as error:  # noqa: BLE001 - a dead link must not block the next one
                self._log("WARNING", "eink_close_failed", error=repr(error))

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
