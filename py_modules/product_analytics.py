"""Opt-in product metrics. No journal, hardware or account data enters this queue."""
from __future__ import annotations

import http.client
import json
import os
import queue
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from http_util import ssl_context
from version import read_version

CONTRACT = Path(__file__).resolve().parents[1] / "shared/contracts/analytics/v1.json"


def _send(payload: dict) -> None:
    conn = http.client.HTTPSConnection("eu.i.posthog.com", timeout=4, context=ssl_context())
    try:
        conn.request("POST", "/batch/", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        if not 200 <= conn.getresponse().status < 300:
            raise OSError("analytics rejected")
    finally:
        conn.close()


def _identity(directory: Path) -> str:
    path = directory / "analytics-id"
    try:
        with path.open("x", encoding="ascii") as output:
            os.fchmod(output.fileno(), 0o600)
            identity = str(uuid.uuid4())
            output.write(identity)
            return identity
    except FileExistsError:
        with path.open(encoding="ascii") as saved:
            identity = uuid.UUID(saved.read(64))
        if identity.version != 4:
            raise ValueError("invalid installation ID")
        return str(identity)


def _session_id(now: float) -> str:
    # PostHog session IDs are UUIDv7. Decky's Python 3.11 predates uuid.uuid7().
    raw = bytearray(os.urandom(16))
    raw[:6] = int(now * 1000).to_bytes(6, "big")
    raw[6] = 0x70 | (raw[6] & 15)
    raw[8] = 0x80 | (raw[8] & 63)
    return str(uuid.UUID(bytes=bytes(raw)))


class Analytics:
    def __init__(self, directory: Path, token: str, send=_send, interval: float = 60):
        # Constructed on the dedicated loader thread, never on Decky's event loop.
        self._contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self._keys = {name: key for key in ("section", "theme") for name in self._contract["events"][key]}
        self._identity = _identity(directory)
        self._queue = queue.Queue(maxsize=256)
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(token, send, interval), daemon=True, name="product-analytics",
        )
        self._thread.start()

    @property
    def active(self) -> bool:
        return not self._stop.is_set()

    def record(self, events: list) -> None:
        if self._stop.is_set() or not isinstance(events, list) or len(events) > 32:
            return
        for item in events:
            if not isinstance(item, list) or len(item) != 2:
                continue
            name, value = item
            if not all(isinstance(s, str) and len(s) <= 48 for s in item):
                continue
            key = self._keys.get(name)
            if key is None or value not in self._contract[key + "s"]:
                continue
            try:
                self._queue.put_nowait((time.time(), name, key, value))
            except queue.Full:
                return

    def close(self) -> None:
        self._stop.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass

    def _run(self, token, send, interval):
        try:
            contract = self._contract
            version = read_version()
            session = None
            last = session_start = 0
            while not self._stop.is_set():
                item = self._queue.get()
                if item is None or self._stop.wait(interval):
                    return
                items = [item]
                while len(items) < 64:
                    try:
                        item = self._queue.get_nowait()
                    except queue.Empty:
                        break
                    if item is None:
                        return
                    items.append(item)
                batch = []
                for now, name, key, value in items:
                    if (not session or now - last >= contract["session_idle_seconds"]
                            or now - session_start >= contract["session_max_seconds"] or now < last):
                        session = _session_id(now)
                        session_start = now
                    last = now
                    batch.append({
                        "event": name, "uuid": str(uuid.uuid4()),
                        "timestamp": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                        "properties": {
                            "distinct_id": self._identity, "$session_id": session,
                            "$process_person_profile": False, "$geoip_disable": True, "$ip": None,
                            "product": "panel_de_control", "platform": "linux", "surface": "decky",
                            "schema_version": contract["schema_version"], "app_version": version, key: value,
                        },
                    })
                for delay in (0, 30, 120):
                    if self._stop.wait(delay):
                        return
                    try:
                        send({"api_key": token, "batch": batch})
                        break
                    except Exception:
                        continue
        except Exception:
            self._stop.set()


def start(directory: str) -> Analytics | None:
    token = os.environ.get("PDC_POSTHOG_PROJECT_TOKEN", "")
    if os.environ.get("PDC_ANALYTICS_OPT_IN") != "1" or not re.fullmatch(r"phc_[a-zA-Z0-9_-]+", token):
        return None
    return Analytics(Path(directory), token)
