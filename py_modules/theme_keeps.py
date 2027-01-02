"""What Connect says about the early builds it gave this device: which may stay, and a copy of the one to go back to."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from json_store import atomic_json_save
from theme_remote_contract import _SAFE_CATALOG_ID

KEEPS = "keeps"
WHILE_LINKED = "while_linked"
STOPS = "stops"
_ANSWERS = frozenset({KEEPS, WHILE_LINKED, STOPS})
# Both become part of a path that root writes to and deletes from.
_VERSION = re.compile(r"\d+\.\d+\.\d+")
_MAX_DELIVERED = 20
_MAX_STATE_BYTES = 64 * 1024


@dataclass(frozen=True, slots=True)
class Answer:
    """`installed` is unknown when Connect cannot tell, and then nothing changes."""

    access: str
    installed: str = "unknown"
    version: str | None = None
    theirs: tuple[str, ...] = ()
    lost: tuple[str, ...] = ()


class ThemeKeeps:
    def __init__(self, path: str | Path, copies: str | Path, clock: Callable[[], float] = time.time):
        self._path = Path(path)
        self._copies = Path(copies)
        self._clock = clock
        self._lock = threading.RLock()

    def _load(self) -> dict[str, dict]:
        try:
            if self._path.stat().st_size > _MAX_STATE_BYTES:
                return {}
            raw = json.loads(self._path.read_bytes())
        except (OSError, ValueError):
            return {}
        return {theme: entry for theme, entry in raw.items() if isinstance(entry, dict)} if isinstance(raw, dict) else {}

    def _change(self, theme_id: str, **values: object) -> None:
        with self._lock:
            themes = self._load()
            try:
                atomic_json_save(self._path, {**themes, theme_id: {**themes.get(theme_id, {}), **values}})
            except OSError:
                pass  # Asked again at the next review; an install never fails for it.

    def _entry(self, theme_id: str) -> dict:
        with self._lock:
            return self._load().get(theme_id, {})

    def delivered(self, theme_id: str, version: str, archive: Path) -> None:
        """Called with the verified archive. Without room for the copy, the build can still be asked for again."""
        with self._lock:
            entry = self._entry(theme_id)
            versions = [known for known in entry.get("delivered", []) if known != version][-_MAX_DELIVERED + 1:]
            # Access was there a moment ago: an earlier refusal no longer says anything.
            answer = {} if entry.get("installed") == KEEPS else {"installed": WHILE_LINKED}
            self._change(
                theme_id, delivered=[*versions, version], version=version, reason=None,
                lost=[known for known in entry.get("lost", []) if known != version], **answer,
            )
            if not self._store(theme_id, version, archive):
                return
            self._only(theme_id, version, *entry.get("theirs", [])[:1])

    def noted(self, theme_id: str, answer: Answer) -> None:
        if answer.installed not in _ANSWERS:
            return
        stops = answer.installed == STOPS
        with self._lock:
            reason = ("relink" if answer.access == "relink" else "no_access") if stops or answer.lost else None
            self._change(
                theme_id, installed=answer.installed, version=answer.version, theirs=list(answer.theirs),
                lost=list(answer.lost), reason=reason, asked=int(self._clock()),
            )
            if stops or answer.lost:
                self._only(theme_id, *(() if stops else (answer.version, *answer.theirs)))

    def unlinked(self) -> None:
        """Whatever is not theirs for good needs the link."""
        with self._lock:
            for theme_id, entry in self._load().items():
                theirs = entry.get("theirs", [])
                if entry.get("installed") == WHILE_LINKED:
                    self._change(theme_id, installed=STOPS, reason="unlinked")
                elif entry.get("installed") == KEEPS and theirs:
                    lost = [build for build in entry.get("delivered", []) if build not in theirs]
                    self._change(theme_id, version=theirs[0], lost=lost, reason=entry.get("reason") or "unlinked")

    def hold(self, theme_id: str, installed: str | None) -> str | None:
        """Why the installed build may not be on, or None. Only for builds that came from Connect."""
        entry = self._entry(theme_id)
        if installed is None or installed not in entry.get("delivered", []):
            return None
        if entry.get("installed") == STOPS or installed in entry.get("lost", []):
            return entry.get("reason") or "no_access"
        return None

    def version(self, theme_id: str) -> str | None:
        """The build that can be installed again without access to the new ones."""
        entry = self._entry(theme_id)
        return entry.get("version") if entry.get("installed") in (KEEPS, WHILE_LINKED) else None

    def due(self, theme_id: str, every: float) -> bool:
        entry = self._entry(theme_id)
        asked = entry.get("asked")
        return entry.get("reason") in ("unlinked", "relink") or not isinstance(asked, int) or not 0 <= self._clock() - asked < every

    def copy(self, theme_id: str, version: str, sha256: str) -> Path | None:
        folder = self._folder(theme_id)
        if folder is None or not _VERSION.fullmatch(version):
            return None
        path = folder / f"{version}.zip"
        try:
            with path.open("rb") as stream:
                return path if hashlib.file_digest(stream, "sha256").hexdigest() == sha256 else None
        except OSError:
            return None

    def _folder(self, theme_id: str) -> Path | None:
        """None for anything that would leave the folder of copies."""
        folder = self._copies / theme_id
        if not _SAFE_CATALOG_ID.fullmatch(theme_id) or self._copies.is_symlink() or folder.is_symlink():
            return None
        return folder

    def _store(self, theme_id: str, version: str, archive: Path) -> bool:
        folder = self._folder(theme_id)
        if folder is None or not _VERSION.fullmatch(version):
            return False
        part = None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            handle, part = tempfile.mkstemp(dir=folder)
            with os.fdopen(handle, "wb") as target, archive.open("rb") as source:
                shutil.copyfileobj(source, target)
            os.replace(part, folder / f"{version}.zip")
        except OSError:
            if part is not None:
                Path(part).unlink(missing_ok=True)
            return False
        return True

    def _only(self, theme_id: str, *versions: str | None) -> None:
        folder = self._folder(theme_id)
        for path in folder.glob("*.zip") if folder else ():
            if path.stem not in versions:
                path.unlink(missing_ok=True)

    def diagnostics(self) -> Mapping[str, dict]:
        return {
            theme: {key: entry.get(key) for key in ("installed", "version", "theirs", "lost", "reason", "asked")}
            for theme, entry in self._load().items()
        }
