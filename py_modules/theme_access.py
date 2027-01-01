"""What Connect last answered about each theme on this device. For reports alone: nothing is decided from it."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from json_store import atomic_json_save

_ANSWERS = {"granted": "granted", "none": "no_access", "no_access": "no_access", "relink": "relink", "unlinked": "unlinked"}


class AccessRecord:
    def __init__(self, path: str | Path, clock: Callable[[], float] = time.time):
        self._path = Path(path)
        self._clock = clock
        self._lock = threading.Lock()

    def read(self) -> dict[str, dict]:
        try:
            raw = json.loads(self._path.read_bytes())
        except (OSError, ValueError):
            return {}
        return {theme: entry for theme, entry in raw.items() if isinstance(entry, dict)} if isinstance(raw, dict) else {}

    def note(self, theme_id: str, answer: str, reference: str | None) -> None:
        """An answer that settles nothing, like being offline, keeps the last one that did."""
        if answer in _ANSWERS:
            self._save(lambda themes: {**themes, theme_id: self._entry(themes.get(theme_id), _ANSWERS[answer], reference)})

    def unlinked(self) -> None:
        self._save(lambda themes: {theme: self._entry(entry, "unlinked", None) for theme, entry in themes.items()})

    def _entry(self, before: dict | None, access: str, reference: str | None) -> dict:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self._clock()))
        changed = before.get("changed") if before and before.get("access") == access else now
        return {"access": access, "confirmed": now, "changed": changed, "reference": reference}

    def _save(self, change: Callable[[dict[str, dict]], dict[str, dict]]) -> None:
        with self._lock:
            try:
                atomic_json_save(self._path, change(self.read()))
            except OSError:
                pass
