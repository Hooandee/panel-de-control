import json
import shutil

import journal
from json_store import atomic_json_save

from .model import VERSION, normalize_settings


def _unreadable(reason: str) -> None:
    if journal.active is not None:
        journal.active.write("WARNING", "hud", "v2_settings_unreadable", reason=reason)


class HudV2Store:
    def __init__(self, path: str):
        self._path = path

    def load(self) -> dict:
        try:
            with open(self._path) as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            return normalize_settings({})
        except (OSError, ValueError) as error:
            _unreadable(type(error).__name__)
            self._keep_bad_copy()
            return normalize_settings({})
        if self._is_newer(raw):
            self._keep_bad_copy()
            return normalize_settings({})
        if not isinstance(raw, dict) or raw.get("version", VERSION) != VERSION:
            _unreadable("old_version")
            self._keep_bad_copy()
        return normalize_settings(raw)

    def save(self, settings: dict) -> dict:
        clean = normalize_settings(settings)
        if self._newer_on_disk():
            return normalize_settings({})
        atomic_json_save(self._path, clean)
        return clean

    def _is_newer(self, raw) -> bool:
        version = raw.get("version") if isinstance(raw, dict) else None
        newer = isinstance(version, int) and not isinstance(version, bool) and version > VERSION
        if newer and journal.active is not None:
            journal.active.write("WARNING", "hud", "v2_settings_newer", version=version)
        return newer

    def _newer_on_disk(self) -> bool:
        try:
            with open(self._path) as handle:
                return self._is_newer(json.load(handle))
        except (OSError, ValueError):
            return False

    def _keep_bad_copy(self) -> None:
        try:
            shutil.copyfile(self._path, f"{self._path}.bad")
        except OSError:
            pass
