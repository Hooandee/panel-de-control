"""Local probes shared by Decky conflict detection and diagnostic reports."""
from __future__ import annotations

import json
import os
import stat
import subprocess

MAX_DECKY_PLUGINS = 64
_MAX_PLUGIN_MANIFEST_BYTES = 16384
_MAX_PLUGIN_FIELD = 80
_RELATED_PLUGINS = (("mako", "mako"), ("lsfg", "lsfg-vk"), ("framegen", "framegen"))


def head_regular_file(path: str, n: int) -> str:
    # O_NONBLOCK prevents a FIFO in a user-writable directory from stalling the reader.
    flags = os.O_RDONLY | os.O_NONBLOCK
    flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("not_regular")
        raw = os.read(fd, n)
    finally:
        os.close(fd)
    return raw.decode("utf-8", "replace")


def _plugin_manifest_field(folder: str, filename: str, key: str) -> str | None:
    try:
        raw = head_regular_file(os.path.join(folder, filename), _MAX_PLUGIN_MANIFEST_BYTES)
        value = json.loads(raw).get(key)
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(value, str):
        return None
    value = "".join(ch for ch in value if ch.isprintable()).strip()
    return value[:_MAX_PLUGIN_FIELD] or None


def _related_plugin(name: str | None) -> str | None:
    lowered = (name or "").lower()
    return next((family for marker, family in _RELATED_PLUGINS if marker in lowered), None)


def decky_plugins(plugins_dir: str | None) -> dict:
    empty = {"status": "unavailable", "plugins": [], "related": [], "truncated": False}
    if not isinstance(plugins_dir, str) or not plugins_dir:
        return empty
    try:
        entries = sorted(os.scandir(plugins_dir), key=lambda entry: entry.name)
    except OSError:
        return empty
    plugins = []
    related = []
    scanned = 0
    for entry in entries:
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        listed = len(plugins) < MAX_DECKY_PLUGINS
        scanned += 1
        if scanned > 4 * MAX_DECKY_PLUGINS:
            break
        name = _plugin_manifest_field(entry.path, "plugin.json", "name")
        family = _related_plugin(entry.name) or _related_plugin(name)
        if not listed and family is None:
            continue
        version = _plugin_manifest_field(entry.path, "package.json", "version")
        if family and len(related) < 8:
            related.append({"name": family, "version": version})
        if listed:
            plugin = {"name": name or entry.name[:_MAX_PLUGIN_FIELD], "version": version}
            if any(other["name"] == plugin["name"] for other in plugins):
                plugin["folder"] = entry.name[:_MAX_PLUGIN_FIELD]
            plugins.append(plugin)
    plugins.sort(key=lambda plugin: plugin["name"].lower())
    return {"status": "captured", "plugins": plugins, "related": related, "truncated": scanned > MAX_DECKY_PLUGINS}


def capture_command(cmd, *, run=None, env=None) -> str | None:
    try:
        if run is None:
            run = subprocess.run
        result = run(cmd, capture_output=True, text=True, timeout=5, env=env)
    except Exception:
        return None
    stdout = result.stdout or ""
    if stdout or result.returncode == 0:
        return stdout
    return f"[exit {result.returncode}] {(result.stderr or '').strip()[:500]}"
