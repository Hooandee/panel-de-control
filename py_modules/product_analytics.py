from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import socket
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
RESOLVE_SOCKET = "/run/systemd/resolve/io.systemd.Resolve"
_identity_lock = Lock()
_first_identity = None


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
    global _first_identity
    path = directory / "analytics-id"
    missing = False
    try:
        raw = head_regular_file(str(path), 64).strip()
    except FileNotFoundError:
        raw = ""
        missing = True
    if raw:
        try:
            saved = uuid.UUID(raw.strip('"'))
            if saved.version == 4:
                return str(saved)
        except ValueError:
            pass
    identity = str(uuid.uuid4())
    atomic_json_save(path, identity)
    if missing:
        _first_identity = identity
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


def _system_context() -> dict:
    from osinfo import _parse_os_release

    release = _parse_os_release()
    names = {"steamos": "SteamOS", "bazzite": "Bazzite", "cachyos": "CachyOS", "arch": "Arch Linux",
             "fedora": "Fedora", "ubuntu": "Ubuntu", "debian": "Debian", "armada": "Armada",
             "chimeraos": "ChimeraOS", "nobara": "Nobara"}
    name = names.get(release.get("ID", "").lower())

    def numeric(key):
        value = release.get(key, "")
        return value if name and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6}){0,3}", value) else None

    return {"os_name": name or "Linux", "os_version": numeric("VERSION_ID"), "os_build": numeric("BUILD_ID")}


class Analytics:
    def __init__(self, directory: Path, send, themes: Path | None = None, device: str | None = None,
                 running_version: str | None = None, first_start: bool = False):
        global _first_identity
        from device_profiles import ARM_DEVICE_TABLE, DEVICE_TABLE

        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self._keys = contract["events"]
        self._values = {key: frozenset(values) for key, values in contract["values"].items()}
        self._idle = contract["session_idle_seconds"]
        self._max_age = contract["session_max_seconds"]
        with _identity_lock:
            identity = _identity(directory)
            self._clean_start = first_start and identity == _first_identity
            _first_identity = None
        self.support_ref = _support_ref(identity)
        profile = next((p for p in (*DEVICE_TABLE, *ARM_DEVICE_TABLE) if p.key == device), None)
        self._name = f"{profile.display_name if profile else 'Linux'} · {self.support_ref[4:12]}"
        self._themes = themes
        self._theme_properties = {}
        self._published = None
        self.last_delivery: tuple[str, str] | None = None
        self._system = _system_context()
        self._refresh_at = 0
        test = os.getenv("PDC_ANALYTICS_TEST") == "1"
        version = read_version() if running_version is None else running_version
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){2}", version):
            version = "unknown"
        self._properties = {
            "distinct_id": identity if test else f"pdc:{identity}", "support_ref": self.support_ref,
            "app_version": version, "environment": "test" if test else "production",
            "product": "panel_de_control", "platform": "linux",
            "device_profile": profile.key if profile else "other",
            "schema_version": contract["schema_version"],
            "$process_person_profile": True, "$geoip_disable": True, "$ip": None,
        }
        self._send = send
        self._session = None
        self._section = None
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
        section = self._section
        repeated = None
        for item in items:
            if not isinstance(item, list) or len(item) != 3:
                continue
            name, value, age_ms = item
            if not all(isinstance(s, str) and len(s) <= 64 for s in (name, value)):
                continue
            if type(age_ms) is not int or not 0 <= age_ms <= 120000:
                continue
            key = self._keys.get(name)
            detail = {}
            if name == "feature_result":
                value, _, outcome = value.partition(":")
                if outcome not in self._values["feature_outcome"]:
                    continue
                detail["outcome"] = outcome
            elif name == "product_issue" and ":" in value:
                value, code = value.split(":", 1)
                if code not in self._values["issue_code"]:
                    continue
                detail["issue_code"] = code
            elif name == "slow_operation":
                slow = re.fullmatch(r"themes:(reset|set_theme_state|delete_theme|set_patch_of_theme):"
                                    r"(ok|error|late):(5s|15s|30s|60s|90s)", value)
                if not slow:
                    continue
                value = "themes"
                detail = dict(zip(("operation", "outcome", "duration_bucket"), slow.groups()))
            if key is None or value not in self._values[key]:
                continue
            now = received_at - age_ms / 1000
            session = self._session_at(now)
            if name == "section_viewed":
                if section == (session, value):
                    repeated = session
                    continue
                section = (session, value)
            timestamp = datetime.fromtimestamp(now, timezone.utc).isoformat()
            batch.append({
                "event": name, "uuid": str(uuid.uuid4()),
                "timestamp": timestamp,
                "properties": {**self._properties, "$session_id": session, key: value, **detail},
            })
        if not batch and not repeated:
            return
        if self._themes and (received_at >= self._refresh_at or any(
            self._keys[event["event"]] == "theme" and not event["event"].endswith(("_viewed", "_started")) for event in batch
        )):
            snapshot = await asyncio.to_thread(_theme_context, self._themes, self._values["theme"])
            self._refresh_at = received_at + (300 if snapshot else 15)
            if snapshot:
                self._theme_properties = snapshot
        state = (self._session, {k: v for k, v in self._theme_properties.items() if k != "themes_observed_at"})
        if not batch and state != self._published:
            batch.append({
                "event": "theme_state_changed", "uuid": str(uuid.uuid4()),
                "timestamp": datetime.fromtimestamp(received_at, timezone.utc).isoformat(),
                "properties": {**self._properties, "$session_id": repeated, "theme_state": "inventory_changed"},
            })
        if batch:
            if self._clean_start:
                batch[0]["properties"].update(install_kind="clean_start", install_month=batch[0]["timestamp"][:7])
            for event in batch:
                if event["event"] in ("health_signal", "product_issue") or event["event"].endswith("_failed"):
                    event["properties"].update(self._system)
                    if "active_theme_versions" in self._theme_properties:
                        event["properties"]["active_theme_versions"] = self._theme_properties["active_theme_versions"]
            latest = batch[-1]["properties"]
            if state != self._published:
                latest.update(self._system, **self._theme_properties)
                fields = ("support_ref", "product", "platform", "device_profile", "environment", "app_version")
                latest["$set"] = {
                    "name": self._name, **{k: latest[k] for k in fields}, **self._system, **self._theme_properties,
                }
            await self._send(batch)
            props = batch[-1]["properties"]
            session_ref = hashlib.sha256(props["$session_id"].encode()).hexdigest()[:32]
            self.last_delivery = ("session_" + session_ref, props["environment"])
            self._section = section
            self._published = state
            self._clean_start = False


def start(directory: str, token: str, themes: Path | None = None, device: str | None = None,
          running_version: str | None = None, first_start: bool = False) -> Analytics:
    import aiohttp

    tls = ssl_context()

    class Resolver(aiohttp.abc.AbstractResolver):
        # A timed-out getaddrinfo would still hold a worker during Decky shutdown.
        async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
            reader, writer = await asyncio.open_unix_connection(RESOLVE_SOCKET)
            try:
                request = {"method": "io.systemd.Resolve.ResolveHostname", "parameters": {"name": host, "family": family}}
                writer.write(json.dumps(request).encode() + b"\0")
                await writer.drain()
                reply = json.loads((await reader.readuntil(b"\0"))[:-1])
            finally:
                writer.close()
            addresses = [
                {"hostname": host, "host": socket.inet_ntop(item["family"], bytes(item["address"])),
                 "port": port, "family": item["family"], "proto": socket.IPPROTO_TCP, "flags": socket.AI_NUMERICHOST}
                for item in reply.get("parameters", {}).get("addresses", [])
                if item["family"] in (socket.AF_INET, socket.AF_INET6)
            ]
            if not addresses:
                raise OSError("analytics host unavailable")
            return addresses

        async def close(self):
            pass

    async def send(batch):
        timeout = aiohttp.ClientTimeout(total=4)
        connector = aiohttp.TCPConnector(resolver=Resolver(), use_dns_cache=False)
        async with aiohttp.ClientSession(timeout=timeout, connector=connector, trust_env=False) as session:
            async with session.post(
                "https://eu.i.posthog.com/batch/", json={"api_key": token, "batch": batch},
                ssl=tls, allow_redirects=False,
            ) as response:
                if not 200 <= response.status < 300:
                    raise OSError("analytics rejected")

    return Analytics(Path(directory), send, themes, device, running_version, first_start)
