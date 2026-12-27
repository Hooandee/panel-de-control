"""Plugins, services and machine state around Panel, written only when they change."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Callable

import theme_health
from lifecycle import MIN_SUSPEND_S, read_mains_state
from sysfs import read_int

_RIVAL_PLUGINS = {
    "simpledeckytdp": "tdp",
    "powertools": "tdp",
    "powercontrol": "tdp",
    "decktdp": "tdp",
    "tdpcontrol": "tdp",
    "hhddecky": "tdp",
    "handhelddaemon": "tdp",
    "fantastic": "fans",
    "fancontrol": "fans",
}
_POWER_SERVICES = {
    "hhd": "tdp",
    "powerstation": "tdp",
    "power-profiles-daemon": "profile",
    "tuned": "profile",
    "tuned-ppd": "profile",
    "steamos-manager": "tdp",
    "jupiter-fan-control": "fans",
    "fw-fanctrl": "fans",
    "armada-powerd": "tdp",
    "armada-steamos-manager": "tdp",
    "armada-control": "system",
    "inputplumber": "controller",
    "handycon": "controller",
}
_UNIT = re.compile(r"^(?P<stem>[A-Za-z0-9_.-]+?)(?:@[^.\s]*)?\.service$")
_MAX_PLUGINS = 64


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def plugin_inventory(plugins_dir: str, loader_settings: str) -> list[dict]:
    try:
        with open(loader_settings, encoding="utf-8") as handle:
            disabled = set(json.load(handle).get("disabled_plugins") or [])
    except (OSError, ValueError, AttributeError):
        disabled = set()
    plugins = []
    try:
        entries = sorted(os.scandir(plugins_dir), key=lambda entry: entry.name)
    except OSError:
        return plugins
    for entry in entries[:_MAX_PLUGINS]:
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        name = _manifest(entry.path, "plugin.json", "name") or entry.name
        plugins.append({
            "name": name[:80],
            "version": _manifest(entry.path, "package.json", "version"),
            "enabled": name not in disabled,
        })
    return plugins


def _manifest(directory: str, file_name: str, key: str) -> str | None:
    try:
        with open(os.path.join(directory, file_name), encoding="utf-8") as handle:
            value = json.load(handle).get(key)
    except (OSError, ValueError, AttributeError):
        return None
    return value[:80] if isinstance(value, str) else None


def active_services(run: Callable[[list[str]], str | None]) -> list[str]:
    output = run(["systemctl", "list-units", "--type=service", "--state=active", "--no-legend", "--plain"])
    found = set()
    for line in (output or "").splitlines():
        unit = line.split(None, 1)[0] if line.strip() else ""
        match = _UNIT.match(unit)
        if match and match.group("stem") in _POWER_SERVICES:
            found.add(match.group("stem"))
    return sorted(found)


def rivals(plugins: list[dict], services: list[str]) -> list[dict]:
    found = []
    for plugin in plugins:
        area = _RIVAL_PLUGINS.get(_normalise(plugin["name"]))
        if area and plugin.get("enabled", True):
            found.append({"name": plugin["name"], "kind": "plugin", "writes": area})
    for service in services:
        area = _POWER_SERVICES[service]
        if area in ("tdp", "fans", "profile"):
            found.append({"name": service, "kind": "service", "writes": area})
    return found


# These only show Handheld Daemon, which Panel already detects and asks to stop by itself.
_DAEMON_FRONTENDS = {"hhddecky", "handhelddaemon"}


def tdp_plugins(rivals: list[dict]) -> list[str]:
    """Enabled plugins that manage the TDP on their own."""
    return [
        rival["name"] for rival in rivals
        if rival["kind"] == "plugin" and rival["writes"] == "tdp"
        and _normalise(rival["name"]) not in _DAEMON_FRONTENDS
    ]


def context_snapshot(plugins_dir: str, loader_settings: str, run: Callable[[list[str]], str | None]) -> dict:
    plugins = plugin_inventory(plugins_dir, loader_settings)
    services = active_services(run)
    return {"plugins": plugins, "services": services, "rivals": rivals(plugins, services)}


def context_changes(previous: dict | None, current: dict) -> dict | None:
    if previous is None:
        return None
    before = {plugin["name"]: plugin for plugin in previous.get("plugins", [])}
    after = {plugin["name"]: plugin for plugin in current.get("plugins", [])}
    changes = {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "toggled": sorted(
            name for name in set(after) & set(before)
            if after[name].get("enabled") != before[name].get("enabled")
            or after[name].get("version") != before[name].get("version")
        ),
        "services_started": sorted(set(current.get("services", [])) - set(previous.get("services", []))),
        "services_stopped": sorted(set(previous.get("services", [])) - set(current.get("services", []))),
    }
    return {key: value for key, value in changes.items() if value} or None


_ARTWORK = re.compile(r"^\d+(?P<kind>p|_hero|_logo|_icon)?\.(?P<ext>png|jpg|jpeg|webp|ico)$", re.I)
_ARTWORK_KINDS = {"p": "cover", "_hero": "hero", "_logo": "logo", "_icon": "icon", None: "wide"}


def custom_artwork(userdata: str) -> dict:
    """SteamGridDB saves custom art as .png, which Steam tries only after .jpg fails."""
    counts: dict[str, int] = {}
    try:
        users = os.listdir(userdata)
    except OSError:
        return counts
    for user in users[:8]:
        try:
            names = os.listdir(os.path.join(userdata, user, "config", "grid"))
        except OSError:
            continue
        for name in names[:5000]:
            match = _ARTWORK.match(name)
            if match:
                key = f"{_ARTWORK_KINDS[match.group('kind')]}.{match.group('ext').lower()}"
                counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


_MAX_SECTION_JSON = 2000


def pick_fields(value: object, fields: tuple[str, ...] | None) -> object:
    if fields is None or not isinstance(value, dict):
        return value
    picked = {}
    for field in fields:
        current: object = value
        for part in field.split("."):
            if not isinstance(current, dict) or part not in current:
                break
            current = current[part]
        else:
            picked[field] = current
    return picked


def bounded(summary: dict) -> dict:
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True, default=str)
    if len(text) <= _MAX_SECTION_JSON:
        return summary
    return {"truncated": text[:_MAX_SECTION_JSON]}


def active_themes(sections: dict) -> list[str] | None:
    themes = (sections.get("themes") or {}).get("theme_report_diagnostics")
    installed = themes.get("installed") if isinstance(themes, dict) else None
    if not isinstance(installed, list):
        return None
    return [
        f"{theme.get('name')} {theme.get('version')}"
        for theme in installed
        if isinstance(theme, dict) and theme.get("active")
    ]


_MAX_THEME_FOLDERS = 32
_MAX_THEME_CHANGES = 16
_THEME_NAME_CHARS = 80


def hooandee_theme_folders(themes_root: object) -> dict[str, str]:
    """Folder to theme name of the installed Hooandee themes: the same rule as theme health
    (a usable theme.json next to panel-theme.json). Hidden folders are never CSS Loader's."""
    return {
        item["folder"][:_THEME_NAME_CHARS]: item["name"][:_THEME_NAME_CHARS]
        for item in theme_health.scan(themes_root)
        if item["kind"] == "hooandee" and not item["folder"].startswith(".")
    }


def theme_folder_event(previous: dict | None, current: dict) -> dict:
    """Counts, what appeared and what went (with the theme's name) and the whole current
    set, so the next session can compare against it."""
    before = previous or {}
    added = sorted(set(current) - set(before))
    removed = sorted(set(before) - set(current))
    event: dict = {
        "before": None if previous is None else len(previous),
        "after": len(current),
        "added": [{"folder": folder, "name": current[folder]} for folder in added[:_MAX_THEME_CHANGES]],
        "removed": [{"folder": folder, "name": before[folder]} for folder in removed[:_MAX_THEME_CHANGES]],
        "current": dict(sorted(current.items())[:_MAX_THEME_FOLDERS]),
    }
    more = max(0, len(added) - _MAX_THEME_CHANGES) + max(0, len(removed) - _MAX_THEME_CHANGES)
    if more:
        event["more"] = more
    return event


def stored_theme_folders(record: dict | None) -> dict | None:
    current = record.get("current") if isinstance(record, dict) else None
    if not isinstance(current, dict):
        return None
    return {str(folder): str(name) for folder, name in current.items()}


class ThemeFolderWatcher:
    """A different set of Hooandee theme folders becomes a line only when two scans in a
    row agree: an update swaps a folder out and back in. The set is also written once a
    day, so the next session finds it in the diary's newest files to compare against."""

    def __init__(self, last: dict | None) -> None:
        self._known = stored_theme_folders(last)
        self._last_t = last.get("t") if self._known is not None else None
        self._pending: dict | None = None

    @property
    def pending(self) -> bool:
        return self._pending is not None

    def observe(self, current: dict, now: float | None = None) -> tuple[str, dict] | None:
        now = time.time() if now is None else now
        if self._known is not None and set(current) == set(self._known):
            self._pending = None
            self._known = current
            if needs_snapshot({"t": self._last_t}, {}, (), now=now):
                self._last_t = now
                return "folders", theme_folder_event(current, current)
            return None
        if self._pending is None or set(self._pending) != set(current):
            self._pending = current
            return None
        event = theme_folder_event(self._known, current)
        message = "folders" if self._known is None else "folders_changed"
        self._known, self._pending, self._last_t = current, None, now
        return message, event


def canonical(value: object) -> str:
    """A value read back from the diary went through JSON (tuples became lists)."""
    return json.dumps(value, sort_keys=True, default=str)


def needs_snapshot(last: dict | None, current: dict, keys: tuple[str, ...], *, now: float | None = None) -> bool:
    """Full once a day and on change, compared even across sessions, so a restart
    that changes nothing adds nothing."""
    if not last or not isinstance(last.get("t"), (int, float)):
        return True
    now = time.time() if now is None else now
    if time.strftime("%Y%m%d", time.localtime(last["t"])) != time.strftime("%Y%m%d", time.localtime(now)):
        return True
    return any(canonical(last.get(key)) != canonical(current.get(key)) for key in keys)


def section_changes(previous: dict | None, current: dict) -> dict:
    if previous is None:
        return dict(current)
    return {name: state for name, state in current.items() if previous.get(name) != state}


_TEMP_BANDS = (80, 90, 95)
_TEMP_HYSTERESIS = 3
_LOW_DRAW_RATIO = 0.5
_LOW_DRAW_MIN_W = 10
_TDP_STEP_W = 2
_LOW_DRAW_GPU_BUSY = 90


def _temp_band(temp: float | None, previous_band: int) -> int:
    if temp is None:
        return previous_band
    band = sum(1 for threshold in _TEMP_BANDS if temp >= threshold)
    if band < previous_band and temp > _TEMP_BANDS[previous_band - 1] - _TEMP_HYSTERESIS:
        return previous_band
    return band


class StateWatcher:
    """A sample becomes a line only when something moves: game, power source,
    control state, TDP by 2 W or more, a temperature band, a busy GPU drawing under
    half its TDP (an idle GPU drawing little is a light game, not a problem), or
    the heartbeat."""

    def __init__(self, heartbeat_s: float = 1800.0) -> None:
        self._heartbeat_s = heartbeat_s
        self._last: dict | None = None
        self._last_at: float | None = None
        self._band = 0
        self._low_draw_samples = 0
        self._low_draw = False
        self._gpu_game = None
        self._slow_samples = 0
        self._slow_gpu = False

    def gpu_signal(self, sample: dict) -> str | None:
        game = sample.get("game")
        if game != self._gpu_game:
            self._gpu_game = game
            self._slow_samples = 0
            self._slow_gpu = False
        mhz = sample.get("gpu_mhz") or 0
        if not game or (sample.get("gpu_busy") or 0) < _LOW_DRAW_GPU_BUSY or mhz <= 0:
            self._slow_samples = 0
            return None
        self._slow_samples = self._slow_samples + 1 if mhz < 500 else 0
        if self._slow_samples == 2 and not self._slow_gpu:
            self._slow_gpu = True
            return "gpu_low_clock_busy"
        if self._slow_gpu and mhz >= 600:
            self._slow_gpu = False
            return "gpu_clock_recovered"
        return None

    def observe(self, sample: dict, now: float) -> str | None:
        temps = [value for value in (sample.get("cpu_c"), sample.get("gpu_c")) if isinstance(value, (int, float))]
        band = _temp_band(max(temps) if temps else None, self._band)
        low_draw = self._low_draw_state(sample)
        reason = self._reason(sample, band, low_draw, now)
        self._band = band
        self._low_draw = low_draw
        if reason is not None:
            self._last = dict(sample)
            self._last_at = now
        return reason

    def _low_draw_state(self, sample: dict) -> bool:
        watts, applied = sample.get("w"), sample.get("tdp_w")
        drawing_low = (
            sample.get("game") is not None
            and isinstance(watts, (int, float))
            and isinstance(applied, (int, float))
            and applied >= _LOW_DRAW_MIN_W
            and watts < applied * _LOW_DRAW_RATIO
            and isinstance(sample.get("gpu_busy"), (int, float))
            and sample["gpu_busy"] >= _LOW_DRAW_GPU_BUSY
        )
        self._low_draw_samples = self._low_draw_samples + 1 if drawing_low else 0
        if self._low_draw:
            return drawing_low
        return self._low_draw_samples >= 2

    def _reason(self, sample: dict, band: int, low_draw: bool, now: float) -> str | None:
        last = self._last
        if last is None:
            return "start"
        for key, reason in (("game", "game"), ("ac", "power_source"), ("control", "control")):
            if sample.get(key) != last.get(key):
                return reason
        tdp, last_tdp = sample.get("tdp_w"), last.get("tdp_w")
        if isinstance(tdp, (int, float)) and isinstance(last_tdp, (int, float)):
            if abs(tdp - last_tdp) >= _TDP_STEP_W:
                return "tdp"
        elif tdp != last_tdp:
            return "tdp"
        if band != self._band:
            return "temperature"
        if low_draw != self._low_draw:
            return "low_draw" if low_draw else "draw_recovered"
        if self._last_at is not None and now - self._last_at >= self._heartbeat_s:
            return "heartbeat"
        return None


def sleep_counters(root: str = "/") -> dict:
    power = os.path.join(root, "sys/power")
    stats = os.path.join(power, "suspend_stats")
    return {
        "ac": read_mains_state(root, usb_fallback=True),
        "last_us": read_int(os.path.join(stats, "last_hw_sleep")),
        "max_us": read_int(os.path.join(stats, "max_hw_sleep")),
        "irq": read_int(os.path.join(power, "pm_wakeup_irq")),
        "success": read_int(os.path.join(stats, "success")),
        "fail": read_int(os.path.join(stats, "fail")),
    }


def sleep_interval(before: dict, after: dict) -> dict | None:
    if before.get("suspended") is None or after.get("suspended") is None:
        return None
    suspended = after["suspended"] - before["suspended"]
    elapsed = after["sampled_at_boot"] - before["sampled_at_boot"]
    stats = after["counters"]

    def delta(key: str) -> int | None:
        old, new = before["counters"][key], stats[key]
        return new - old if old is not None and new is not None and new >= old else None

    successes, failures = delta("success"), delta("fail")
    if suspended < -0.001 or (suspended < MIN_SUSPEND_S and not failures):
        return None
    single = successes == 1 and failures == 0
    hw_us, max_us = stats["last_us"], stats["max_us"]
    hardware = None
    if single and hw_us is not None and 0 <= hw_us <= suspended * 1_000_000 and (
        max_us is None or suspended * 1_000_000 < max_us
    ):
        hardware = hw_us / 1_000_000
    # This spans the two samples, including awake time. Never extrapolate a short nap.
    average = None
    if suspended >= 300 and suspended <= elapsed <= suspended * 1.1 and all(
        item.get("ac") is False and item.get("battery_status") == "Discharging"
        and isinstance(item.get("energy_now_mwh"), (int, float)) and item["energy_now_mwh"] >= 0
        for item in (before, after)
    ):
        used = before["energy_now_mwh"] - after["energy_now_mwh"]
        if used >= 0:
            average = round(used * 3.6 / elapsed, 3)
    keys = ("bat", "energy_now_mwh", "battery_status", "ac", "game", "themes")
    return {
        "before": {key: before.get(key) for key in keys},
        "after": {key: after.get(key) for key in keys},
        "interval_s": round(elapsed, 3), "suspend_s": round(suspended, 3),
        "successes": successes, "failures": failures, "hw_sleep_s": hardware,
        "wakeup_irq": stats["irq"] if single else None, "interval_avg_w": average,
    }
