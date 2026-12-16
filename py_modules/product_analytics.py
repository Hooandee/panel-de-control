from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from decky_diagnostics import head_regular_file
from http_util import ssl_context
from json_store import atomic_json_save
from version import read_version

CONTRACT = Path(__file__).resolve().parents[1] / "shared/contracts/analytics/v1.json"


def _identity(directory: Path) -> str:
    path = directory / "analytics-id"
    try:
        raw = head_regular_file(str(path), 64).strip()
    except FileNotFoundError:
        raw = ""
    if not raw:
        identity = str(uuid.uuid4())
        atomic_json_save(path, identity)
        return identity
    identity = uuid.UUID(raw.strip('"'))
    if identity.version != 4:
        raise ValueError("invalid installation ID")
    return str(identity)


def _session_id(now: float) -> str:
    # PostHog session IDs are UUIDv7. Decky's Python 3.11 predates uuid.uuid7().
    raw = bytearray(uuid.uuid4().bytes)
    raw[:6] = int(now * 1000).to_bytes(6, "big")
    raw[6] = 0x70 | (raw[6] & 15)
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

    def _session_at(self, now: float) -> str:
        if (not self._session or now < self._last
                or now - self._last >= self._contract["session_idle_seconds"]
                or now - self._session_start >= self._contract["session_max_seconds"]):
            self._session = _session_id(now)
            self._session_start = now
        self._last = now
        return self._session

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
            batch.append({
                "event": name, "uuid": str(uuid.uuid4()),
                "timestamp": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                "properties": {
                    "distinct_id": self._identity, "$session_id": self._session_at(now),
                    "$process_person_profile": False, "$geoip_disable": True, "$ip": None,
                    "product": "panel_de_control", "platform": "linux", "surface": "decky",
                    "schema_version": contract["schema_version"], "app_version": self._version, key: value,
                },
            })
        if batch:
            await self._send(batch)


def start(directory: str, token: str) -> Analytics:
    import aiohttp

    tls = ssl_context()

    class Resolver(aiohttp.ThreadedResolver):
        # A request timeout cannot stop getaddrinfo in the shared executor.
        pending = None

        async def resolve(self, *args, **kwargs):
            if self.pending is None or self.pending.done():
                self.pending = asyncio.create_task(super().resolve(*args, **kwargs))
                self.pending.add_done_callback(lambda task: None if task.cancelled() else task.exception())
            return await asyncio.shield(self.pending)

    resolver = None

    async def send(batch):
        nonlocal resolver
        if resolver is None:
            resolver = Resolver()
        timeout = aiohttp.ClientTimeout(total=4)
        connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False)
        async with aiohttp.ClientSession(timeout=timeout, connector=connector, trust_env=False) as session:
            async with session.post(
                "https://eu.i.posthog.com/batch/", json={"api_key": token, "batch": batch},
                ssl=tls, allow_redirects=False,
            ) as response:
                if not 200 <= response.status < 300:
                    raise OSError("analytics rejected")

    return Analytics(Path(directory), send)
