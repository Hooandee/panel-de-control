"""What Connect says about the early builds it gave this device: which may stay, and a copy of the one to go back to."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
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
_PART = "new.part"
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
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
        with self._lock:
            entry = self._entry(theme_id)
            # Another account may be linked now: only having given it back takes away what was theirs for good.
            before = [build for build in entry.get("theirs", []) if build not in (*answer.theirs, *answer.lost)]
            theirs = [*answer.theirs, *before]
            lost = list(answer.lost)
            if answer.installed == STOPS and theirs:
                lost += [build for build in entry.get("delivered", []) if build not in (*theirs, *lost)]
            stops = answer.installed == STOPS
            version = answer.version or next(iter(theirs), None)
            self._change(
                theme_id, installed=KEEPS if theirs else answer.installed, version=version, theirs=theirs, lost=lost,
                reason=("relink" if answer.access == "relink" else "no_access") if stops or lost else None,
                granted=answer.access == "granted", asked=int(self._clock()),
            )
            if stops or lost:
                self._only(theme_id, version, *theirs)

    def unlinked(self) -> None:
        """Whatever is not theirs for good needs the link."""
        with self._lock:
            for theme_id, entry in self._load().items():
                theirs = entry.get("theirs", [])
                if entry.get("installed") == WHILE_LINKED:
                    self._change(theme_id, installed=STOPS, reason="unlinked", granted=False)
                elif entry.get("installed") == KEEPS:
                    lost = [build for build in entry.get("delivered", []) if build not in theirs]
                    self._change(theme_id, version=next(iter(theirs), None), lost=lost, reason=entry.get("reason") or "unlinked", granted=False)

    def hold(self, theme_id: str, installed: str | None, *, unlinked: bool) -> str | None:
        """Why the installed build may not be on, or None."""
        entry = self._entry(theme_id)
        if installed is None:
            return None
        if installed not in entry.get("delivered", []):
            # Copied from somewhere else: it needs somebody here who may have it. Until Connect has answered, nobody knows.
            if entry.get("granted") or installed in (self.version(theme_id), *entry.get("theirs", [])):
                return None
            return "unlinked" if unlinked else (entry.get("reason") or "no_access") if "asked" in entry else None
        if entry.get("installed") == STOPS or installed in entry.get("lost", []):
            return entry.get("reason") or "no_access"
        return None

    def version(self, theme_id: str) -> str | None:
        """The build that can be installed again without access to the new ones."""
        entry = self._entry(theme_id)
        return entry.get("version") if entry.get("installed") in (KEEPS, WHILE_LINKED) else None

    def has_copy(self, theme_id: str, version: str) -> bool:
        try:
            with self._folder(theme_id) as folder:
                return f"{version}.zip" in os.listdir(folder)
        except OSError:
            return False

    def due(self, theme_id: str, every: float) -> bool:
        entry = self._entry(theme_id)
        asked = entry.get("asked")
        return entry.get("reason") in ("unlinked", "relink") or not isinstance(asked, int) or not 0 <= self._clock() - asked < every

    def copy(self, theme_id: str, version: str, size: int, sha256: str) -> bytes | None:
        if not _VERSION.fullmatch(version):
            return None
        try:
            with self._folder(theme_id) as folder:
                with os.fdopen(os.open(f"{version}.zip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder), "rb") as stream:
                    found = os.fstat(stream.fileno())
                    if not stat.S_ISREG(found.st_mode) or found.st_size != size:
                        return None
                    archive = stream.read(size + 1)
        except OSError:
            return None
        return archive if len(archive) == size and hashlib.sha256(archive).hexdigest() == sha256 else None

    @contextmanager
    def _folder(self, theme_id: str, *, create: bool = False) -> Iterator[int]:
        """Held open while it is used: its owner can swap it for a link, and root must not follow it."""
        if not _SAFE_CATALOG_ID.fullmatch(theme_id):
            raise FileNotFoundError(theme_id)
        if create:
            self._copies.mkdir(exist_ok=True)
        root = os.open(self._copies, _DIRECTORY)
        try:
            if create:
                with suppress(FileExistsError):
                    os.mkdir(theme_id, dir_fd=root)
            folder = os.open(theme_id, _DIRECTORY, dir_fd=root)
        finally:
            os.close(root)
        try:
            yield folder
        finally:
            os.close(folder)

    def _store(self, theme_id: str, version: str, archive: Path) -> bool:
        if not _VERSION.fullmatch(version):
            return False
        try:
            with self._folder(theme_id, create=True) as folder:
                with suppress(FileNotFoundError):
                    os.unlink(_PART, dir_fd=folder)
                part = os.open(_PART, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
                with os.fdopen(part, "wb") as target, archive.open("rb") as source:
                    shutil.copyfileobj(source, target)
                os.replace(_PART, f"{version}.zip", src_dir_fd=folder, dst_dir_fd=folder)
        except OSError:
            return False
        return True

    def _only(self, theme_id: str, *versions: str | None) -> None:
        with suppress(OSError), self._folder(theme_id) as folder:
            for name in os.listdir(folder):
                if name.removesuffix(".zip") not in versions:
                    os.unlink(name, dir_fd=folder)

    def diagnostics(self) -> Mapping[str, dict]:
        return {
            theme: {key: entry.get(key) for key in ("installed", "version", "theirs", "lost", "reason", "asked")}
            for theme, entry in self._load().items()
        }
