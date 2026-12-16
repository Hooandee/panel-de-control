"""Optional product metrics. No resident worker or polling loop."""
from __future__ import annotations

import json
import os
import re
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from http_util import ssl_context
from version import read_version

CONTRACT = Path(__file__).resolve().parents[1] / "shared/contracts/analytics/v1.json"


def _identity(directory: Path) -> str:
    path = directory / "analytics-id"
    try:
        with path.open("x", encoding="ascii") as output:
            os.fchmod(output.fileno(), 0o600)
            identity = str(uuid.uuid4())
            output.write(identity)
            return identity
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, encoding="ascii") as saved:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("invalid installation ID file")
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
    def __init__(self, directory: Path, send):
        self._contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self._keys = {name: key for key in ("section", "theme") for name in self._contract["events"][key]}
        self._identity = _identity(directory)
        self._version = read_version()
        self._send = send
        self._session = None
        self._last = self._session_start = 0

    async def deliver(self, items: list, received_at: float) -> None:
        batch = []
        contract = self._contract
        for item in items:
            if not isinstance(item, list) or len(item) != 3:
                continue
            name, value, age_ms = item
            if not all(isinstance(s, str) and len(s) <= 48 for s in (name, value)):
                continue
            if type(age_ms) is not int or not 0 <= age_ms <= 120000:
                continue
            now = received_at - age_ms / 1000
            key = self._keys.get(name)
            if key is None or value not in contract[key + "s"]:
                continue
            if (not self._session or now - self._last >= contract["session_idle_seconds"]
                    or now - self._session_start >= contract["session_max_seconds"] or now < self._last):
                self._session = _session_id(now)
                self._session_start = now
            self._last = now
            batch.append({
                "event": name, "uuid": str(uuid.uuid4()),
                "timestamp": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                "properties": {
                    "distinct_id": self._identity, "$session_id": self._session,
                    "$process_person_profile": False, "$geoip_disable": True, "$ip": None,
                    "product": "panel_de_control", "platform": "linux", "surface": "decky",
                    "schema_version": contract["schema_version"], "app_version": self._version, key: value,
                },
            })
        if batch:
            await self._send(batch)


def start(directory: str) -> Analytics | None:
    token = os.environ.get("PDC_POSTHOG_PROJECT_TOKEN", "")
    if os.environ.get("PDC_ANALYTICS_OPT_IN") != "1" or not re.fullmatch(r"phc_[a-zA-Z0-9_-]+", token):
        return None
    import aiohttp

    tls = ssl_context()

    async def send(batch):
        timeout = aiohttp.ClientTimeout(total=4)
        async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
            async with session.post(
                "https://eu.i.posthog.com/batch/", json={"api_key": token, "batch": batch},
                ssl=tls, allow_redirects=False,
            ) as response:
                if not 200 <= response.status < 300:
                    raise OSError("analytics rejected")

    return Analytics(Path(directory), send)
