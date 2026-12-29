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

from analytics_queue import BatchRejected, BatchSender, analytics_contract
from decky_diagnostics import head_regular_file
from http_util import ssl_context
from json_store import atomic_json_save
from version import read_version

RESOLVE_SOCKET = "/run/systemd/resolve/io.systemd.Resolve"
_identity_lock = Lock()
_first_identity = None
_VERSION = re.compile(r"[0-9]{1,5}(?:\.[0-9]{1,5}){2}")
_THEME_VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}")
_RELEASE = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,6}){0,3}")
_SLOW = re.compile(r"themes:(reset|set_theme_state|delete_theme|set_patch_of_theme):"
                   r"(ok|error|late):(5s|15s|30s|60s|90s)")
_THEMES = ("installed_themes", "active_themes", "active_theme_versions")
_PROFILE = ("support_ref", "product", "platform", "device_profile", "environment", "app_version",
            "os_name", "os_version", "os_build")
_DISTROS = {"steamos": "SteamOS", "bazzite": "Bazzite", "cachyos": "CachyOS", "arch": "Arch Linux",
            "fedora": "Fedora", "ubuntu": "Ubuntu", "debian": "Debian", "armada": "Armada",
            "chimeraos": "ChimeraOS", "nobara": "Nobara"}


def _timestamp(value):
    return isinstance(value, str) and value.endswith("+00:00") and datetime.fromisoformat(value).isoformat() == value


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
                        if isinstance(version, str) and _THEME_VERSION.fullmatch(version):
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
    name = _DISTROS.get(release.get("ID", "").lower())

    def numeric(key):
        value = release.get(key, "")
        return value if name and _RELEASE.fullmatch(value) else None

    return {"os_name": name or "Linux", "os_version": numeric("VERSION_ID"), "os_build": numeric("BUILD_ID")}


def _measurements(rules: dict, feature: str, supplied: object) -> dict:
    if not isinstance(supplied, dict):
        return {}
    result = {}
    reason = supplied.get("tdp_reason")
    if feature in ("set_tdp_watts", "apply_power_preset") and reason in rules["tdp_reasons"]:
        result["tdp_reason"] = reason
    duration = supplied.get("duration_ms")
    low, high = rules["duration_ms"]
    if type(duration) is int and low <= duration <= high:
        result["duration_ms"] = duration
    bounds = rules["integer"].get(feature)
    for field in ("previous", "requested", "observed"):
        value = supplied.get(field)
        if bounds and type(value) is int and bounds[0] <= value <= bounds[1]:
            result[field] = value
        elif feature in rules["boolean"] and type(value) is bool:
            result[field] = value
    return result


class Analytics:
    def __init__(self, directory: Path, send, themes: Path | None = None, device: str | None = None,
                 running_version: str | None = None, first_start: bool = False):
        global _first_identity
        from device_profiles import ARM_DEVICE_TABLE, DESKTOP_PC, DEVICE_TABLE, GENERIC, GENERIC_ARM

        contract = analytics_contract()
        self._keys = contract["events"]
        self._measurements = contract["feature_measurements"]
        self._values = {key: frozenset(values) for key, values in contract["values"].items()}
        self._idle = contract["session_idle_seconds"]
        self._max_age = contract["session_max_seconds"]
        with _identity_lock:
            identity = _identity(directory)
            self._clean_start = first_start and identity == _first_identity
            _first_identity = None
        self.support_ref = _support_ref(identity)
        profiles = (*DEVICE_TABLE, *ARM_DEVICE_TABLE, DESKTOP_PC, GENERIC, GENERIC_ARM)
        profile = next((p for p in profiles if p.key == device), None)
        self._name = f"{profile.display_name if profile else 'Linux'} · {self.support_ref[4:12]}"
        self._themes = themes
        self._theme_properties = {}
        self._published = None
        self.last_delivery: tuple[str, str] | None = None
        self._system = _system_context()
        self._refresh_at = 0
        test = os.getenv("PDC_ANALYTICS_TEST") == "1"
        version = read_version() if running_version is None else running_version
        if not isinstance(version, str) or not _VERSION.fullmatch(version):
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
        self.sender: BatchSender | None = None
        self._session = None
        self._section = None
        self._last = self._session_start = 0

    def validate_batch(self, batch: dict) -> bool:
        try:
            if (not isinstance(batch, dict) or batch.keys() != {"event", "uuid", "timestamp", "properties"}
                    or batch["event"] != "telemetry_batch"):
                return False
            props = batch["properties"]
            actions = props["timeline"]
            if (not isinstance(actions, list) or not actions
                    or type(props["event_count"]) is not int or props["event_count"] != len(actions)
                    or type(props["batch_version"]) is not int or props["batch_version"] != 1
                    or batch["timestamp"] != actions[0]["timestamp"]):
                return False
            if props.keys() - self._properties.keys() - {
                "$session_id", "os_name", "os_version", "os_build", "batch_version", "timeline",
                "event_count", "$set", *_THEMES,
            }:
                return False
            for key, expected in self._properties.items():
                if key != "app_version" and (type(props[key]) is not type(expected) or props[key] != expected):
                    return False
            version = props["app_version"]
            if version != "unknown" and not _VERSION.fullmatch(version):
                return False
            session = uuid.UUID(props["$session_id"])
            if session.version != 7 or str(session) != props["$session_id"]:
                return False
            if props["os_name"] not in {*_DISTROS.values(), "Linux"}:
                return False
            for key in ("os_version", "os_build"):
                if props[key] is not None and (props["os_name"] == "Linux" or not _RELEASE.fullmatch(props[key])):
                    return False
            themes = {key: props[key] for key in _THEMES if key in props}
            if themes and not self._valid_themes(themes):
                return False
            if "$set" in props:
                profile = props["$set"]
                expected = {"name": self._name, **{k: props[k] for k in _PROFILE}, **themes}
                if themes:
                    expected["themes_observed_at"] = profile["themes_observed_at"]
                    if len(themes) != len(_THEMES) or not _timestamp(expected["themes_observed_at"]):
                        return False
                if profile != expected:
                    return False
            return all(self._valid_action(action, bool(themes)) for action in actions)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return False

    def _valid_themes(self, themes):
        allowed = self._values["theme"]
        for values in themes.values():
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values) or values != sorted(set(values)):
                return False
        active = allowed
        if len(themes) != 1:
            active = set(themes["active_themes"])
            if not active <= set(themes["installed_themes"]) <= allowed:
                return False
        for item in themes["active_theme_versions"]:
            theme, _, version = item.partition("@")
            if theme not in active or not _THEME_VERSION.fullmatch(version):
                return False
        return True

    def _valid_action(self, action, has_themes):
        if (not isinstance(action, dict) or action.keys() != {"seq", "timestamp", "event", "properties"}
                or not _timestamp(action["timestamp"])):
            return False
        name = action["event"]
        key = self._keys[name]
        data = action["properties"].copy()
        value = data.pop(key)
        if value not in self._values[key]:
            return False
        if "install_kind" in data or "install_month" in data:
            if data.pop("install_kind") != "clean_start" or data.pop("install_month") != action["timestamp"][:7]:
                return False
        if "themes_observed_at" in data:
            if not has_themes or not _timestamp(data.pop("themes_observed_at")):
                return False
        if name == "feature_result":
            return (data.pop("outcome") in self._values["feature_outcome"]
                    and data == _measurements(self._measurements, value, data))
        if name == "product_issue" and "issue_code" in data:
            return data.pop("issue_code") in self._values["issue_code"] and not data
        if name == "slow_operation":
            parts = (value, data.pop("operation"), data.pop("outcome"), data.pop("duration_bucket"))
            return not data and bool(_SLOW.fullmatch(":".join(parts)))
        return not data

    def _session_at(self, now: float) -> str:
        if (not self._session or now < self._last - 120 or now - self._last >= self._idle
                or now - self._session_start >= self._max_age):
            self._session = _session_id(now)
            self._session_start = self._last = now
        self._last = max(self._last, now)
        return self._session

    def _prepare(self, items: list, received_at: float):
        batch = []
        section = self._section
        repeated = None
        for item in items:
            if not isinstance(item, list) or len(item) not in (3, 4):
                continue
            name, value, age_ms = item[:3]
            if len(item) == 4 and name != "feature_result":
                continue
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
                if len(item) == 4:
                    detail.update(_measurements(self._measurements, value, item[3]))
            elif name == "product_issue" and ":" in value:
                value, code = value.split(":", 1)
                if code not in self._values["issue_code"]:
                    continue
                detail["issue_code"] = code
            elif name == "slow_operation":
                slow = _SLOW.fullmatch(value)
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
        prior_themes = self._theme_properties
        if self._themes and (received_at >= self._refresh_at or any(
            self._keys[event["event"]] == "theme" and not event["event"].endswith(("_viewed", "_started")) for event in batch
        )):
            snapshot = _theme_context(self._themes, self._values["theme"])
            self._refresh_at = received_at + (300 if snapshot else 15)
            if snapshot:
                self._theme_properties = snapshot
                # Nothing was known before the first look: the events waiting for it belong to these themes.
                prior_themes = prior_themes or snapshot
        state = (self._session, {k: v for k, v in self._theme_properties.items() if k != "themes_observed_at"})
        if not batch and state != self._published:
            batch.append({
                "event": "theme_state_changed", "uuid": str(uuid.uuid4()),
                "timestamp": datetime.fromtimestamp(received_at, timezone.utc).isoformat(),
                "properties": {**self._properties, "$session_id": repeated, "theme_state": "inventory_changed"},
            })
        if not batch:
            return
        if self._clean_start:
            batch[0]["properties"].update(install_kind="clean_start", install_month=batch[0]["timestamp"][:7])
        latest = batch[-1]["properties"]
        if self.sender:
            for event in batch[:-1]:
                event["properties"].update(self._system, **prior_themes)
        else:
            for event in batch:
                if event["event"] in ("health_signal", "product_issue") or event["event"].endswith("_failed"):
                    event["properties"].update(self._system)
                    if "active_theme_versions" in self._theme_properties:
                        event["properties"]["active_theme_versions"] = self._theme_properties["active_theme_versions"]
        if self.sender or state != self._published:
            latest.update(self._system, **self._theme_properties)
        if state != self._published:
            latest["$set"] = {"name": self._name, **{k: latest[k] for k in _PROFILE}, **self._theme_properties}
        return batch, section, state

    async def deliver(self, items: list, received_at: float) -> None:
        prepared = await asyncio.to_thread(self._prepare, items, received_at)
        if not prepared:
            return
        batch, section, state = prepared
        if self.sender:
            await self.sender.enqueue(batch)
        else:
            await self._send(batch)
            self._delivered(batch[-1]["properties"])
        self._section = section
        self._published = state
        self._clean_start = False

    def _delivered(self, props):
        session_ref = hashlib.sha256(props["$session_id"].encode()).hexdigest()[:32]
        self.last_delivery = ("session_" + session_ref, props["environment"])

    def close(self):
        if self.sender:
            self.sender.close()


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

    def encode_request(batch):
        return json.dumps({"api_key": token, "batch": batch}, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")

    async def send(batch):
        body = await asyncio.to_thread(encode_request, batch)
        timeout = aiohttp.ClientTimeout(total=4)
        connector = aiohttp.TCPConnector(resolver=Resolver(), use_dns_cache=False)
        async with aiohttp.ClientSession(timeout=timeout, connector=connector, trust_env=False) as session:
            async with session.post(
                "https://eu.i.posthog.com/batch/", data=body, headers={"Content-Type": "application/json"},
                ssl=tls, allow_redirects=False,
            ) as response:
                if response.status in (400, 413, 422):
                    raise BatchRejected("invalid analytics payload")
                if not 200 <= response.status < 300:
                    raise OSError("analytics rejected")

    client = Analytics(Path(directory), send, themes, device, running_version, first_start)
    client.sender = BatchSender(Path(directory), send, client._delivered)
    client.sender.queue.validate = client.validate_batch
    return client
