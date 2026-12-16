from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path
from threading import Lock

from decky_diagnostics import head_regular_file
from http_util import ssl_context
from json_store import atomic_json_save
from version import read_version

CONTRACT = Path(__file__).resolve().parents[1] / "shared/contracts/analytics/v1.json"
_identity_lock = Lock()


def _support_ref(identity: str) -> str:
    return "pdc_" + hashlib.sha256(identity.encode()).hexdigest()[:32]


def report_reference(directory: str) -> str | None:
    if not _identity_lock.acquire(blocking=False):
        return None
    try:
        return _support_ref(_identity(Path(directory)))
    finally:
        _identity_lock.release()


def _identity(directory: Path) -> str:
    path = directory / "analytics-id"
    try:
        raw = head_regular_file(str(path), 64).strip()
    except FileNotFoundError:
        raw = ""
    if raw:
        try:
            saved = uuid.UUID(raw.strip('"'))
            if saved.version == 4:
                return str(saved)
        except ValueError:
            pass
    identity = str(uuid.uuid4())
    atomic_json_save(path, identity)
    return identity


def _session_id(now: float) -> str:
    # PostHog session IDs are UUIDv7. Decky's Python 3.11 predates uuid.uuid7().
    raw = bytearray(uuid.uuid4().bytes)
    raw[:6] = int(now * 1000).to_bytes(6, "big")
    raw[6] = 0x70 | (raw[6] & 15)
    return str(uuid.UUID(bytes=bytes(raw)))


def _theme_context(root: Path, allowed: frozenset) -> dict:
    installed, active, versions = set(), set(), set()
    try:
        with os.scandir(root) as entries:
            for entry in islice(entries, 128):
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    folder = Path(entry.path)
                    manifest = json.loads(head_regular_file(str(folder / "panel-theme.json"), 65536))
                    theme = manifest.get("catalogId")
                    if theme not in allowed:
                        continue
                    installed.add(theme)
                    config = json.loads(head_regular_file(str(folder / "config_USER.json"), 65536))
                    if config.get("active") is True:
                        active.add(theme)
                        version = json.loads(head_regular_file(str(folder / "theme.json"), 65536)).get("version")
                        if isinstance(version, str) and re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version):
                            versions.add(f"{theme}@{version}")
                except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                    continue
    except OSError:
        return {}
    return {
        "installed_themes": sorted(installed), "active_themes": sorted(active),
        "active_theme_versions": sorted(versions),
        "themes_observed_at": datetime.now(timezone.utc).isoformat(),
    }


class Analytics:
    def __init__(self, directory: Path, send, themes: Path | None = None, device: str | None = None,
                 running_version: str | None = None):
        from device_profiles import ARM_DEVICE_TABLE, DEVICE_TABLE

        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self._keys = contract["events"]
        self._values = {key: frozenset(values) for key, values in contract["values"].items()}
        self._idle = contract["session_idle_seconds"]
        self._max_age = contract["session_max_seconds"]
        with _identity_lock:
            identity = _identity(directory)
        self.support_ref = _support_ref(identity)
        profile = next((p for p in (*DEVICE_TABLE, *ARM_DEVICE_TABLE) if p.key == device), None)
        self._name = f"{profile.display_name if profile else 'Linux'} · {self.support_ref[4:12]}"
        self._themes = themes
        self._theme_properties = {}
        self._refresh_at = 0
        self._properties = {
            "distinct_id": identity, "support_ref": self.support_ref, "app_version": running_version or read_version(),
            "environment": "test" if os.getenv("PDC_ANALYTICS_TEST") == "1" else "production",
            "product": "panel_de_control", "platform": "linux", "surface": "decky",
            "device_profile": profile.key if profile else "other",
            "schema_version": contract["schema_version"],
            "$process_person_profile": True, "$geoip_disable": True, "$ip": None,
        }
        self._send = send
        self._session = None
        self._last = self._session_start = 0

    def _session_at(self, now: float) -> str:
        if (not self._session or now < self._last - 120 or now - self._last >= self._idle
                or now - self._session_start >= self._max_age):
            self._session = _session_id(now)
            self._session_start = self._last = now
        self._last = max(self._last, now)
        return self._session

    async def deliver(self, items: list, received_at: float) -> None:
        batch = []
        for item in items:
            if not isinstance(item, list) or len(item) != 3:
                continue
            name, value, age_ms = item
            if not all(isinstance(s, str) and len(s) <= 48 for s in (name, value)):
                continue
            if type(age_ms) is not int or not 0 <= age_ms <= 120000:
                continue
            key = self._keys.get(name)
            if key is None or value not in self._values[key]:
                continue
            now = received_at - age_ms / 1000
            batch.append({
                "event": name, "uuid": str(uuid.uuid4()),
                "timestamp": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                "properties": {**self._properties, "$session_id": self._session_at(now), key: value},
            })
        if batch:
            if self._themes and (received_at >= self._refresh_at or any(
                self._keys[event["event"]] == "theme" and event["event"] != "theme_viewed" for event in batch
            )):
                self._theme_properties = await asyncio.to_thread(_theme_context, self._themes, self._values["theme"])
                self._refresh_at = received_at + 300
            if self._themes:
                for event in batch:
                    event["properties"].update(self._theme_properties)
            fields = ("support_ref", "product", "platform", "device_profile", "environment", "app_version")
            batch[-1]["properties"]["$set"] = {
                "name": self._name, **{k: self._properties[k] for k in fields}, **self._theme_properties,
            }
            await self._send(batch)


def start(directory: str, token: str, themes: Path | None = None, device: str | None = None,
          running_version: str | None = None) -> Analytics:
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

    return Analytics(Path(directory), send, themes, device, running_version)
