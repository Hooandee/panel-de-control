import json
import shutil

from json_store import atomic_json_save

from .model import VERSION, normalize_settings


class HudV2Store:
    def __init__(self, path: str):
        self._path = path

    def load(self) -> dict:
        try:
            with open(self._path) as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            return normalize_settings({})
        except (OSError, ValueError):
            self._keep_bad_copy()
            return normalize_settings({})
        if not isinstance(raw, dict) or raw.get("version", VERSION) != VERSION:
            self._keep_bad_copy()
        return normalize_settings(raw)

    def save(self, settings: dict) -> dict:
        clean = normalize_settings(settings)
        atomic_json_save(self._path, clean)
        return clean

    def _keep_bad_copy(self) -> None:
        try:
            shutil.copyfile(self._path, f"{self._path}.bad")
        except OSError:
            pass
