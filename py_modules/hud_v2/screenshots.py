from __future__ import annotations

import base64
import hashlib
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

from ambient.adapters.optimizer import find_ffmpeg, run_command
from pdc_platform.steam_paths import steam_roots

LIMIT = 24
MAX_WIDTH = 1280
MIN_WIDTH = 160
RAW_MAX_BYTES = 1_500_000
ENCODE_TIMEOUT_S = 20
CACHE_MAX_FILES = 96
# Encodes allowed at once: enough to hide the per-file latency, few enough to leave the handheld's cores to the game.
ENCODE_SLOTS = 3
_ID = re.compile(r"^(\d{1,10})/(\d{1,10})/([\w.\-]{1,200}\.jpe?g)$", re.I)
_PER_APP_DIR = "760/remote"

Runner = Callable[[list, Optional[threading.Event], float], int]


class ScreenshotLibrary:
    """The user's own Steam screenshots, listed newest first and served reduced so a stage can use them as a backdrop."""

    def __init__(self, home: str, cache_dir: str, find: Callable[[], Optional[str]] = find_ffmpeg, run: Runner = run_command):
        self._home = home
        self._cache_dir = cache_dir
        self._find = find
        self._run = run
        self._slots = threading.BoundedSemaphore(ENCODE_SLOTS)
        self._guard = threading.Lock()
        self._keys: dict[str, threading.Lock] = {}
        self._prune_lock = threading.Lock()

    def _userdata_dirs(self) -> list[Path]:
        return [root / "userdata" for root in steam_roots(self._home)]

    def listing(self) -> list[dict]:
        found: dict[str, tuple[float, dict]] = {}
        for userdata in self._userdata_dirs():
            try:
                users = [entry for entry in userdata.iterdir() if entry.name.isdecimal()]
            except OSError:
                continue
            for user in users:
                try:
                    apps = [entry for entry in (user / _PER_APP_DIR).iterdir() if entry.name.isdecimal()]
                except OSError:
                    continue
                for app in apps:
                    try:
                        files = list((app / "screenshots").glob("*.jp*g"))
                    except OSError:
                        continue
                    for file in files:
                        try:
                            stat = file.stat()
                        except OSError:
                            continue
                        if not file.is_file() or not _ID.match(f"{user.name}/{app.name}/{file.name}"):
                            continue
                        real = str(file.resolve())
                        if real not in found:
                            found[real] = (stat.st_mtime, {"id": f"{user.name}/{app.name}/{file.name}", "appid": int(app.name), "mtime": int(stat.st_mtime)})
        newest = sorted(found.values(), key=lambda item: item[0], reverse=True)
        return [entry for _, entry in newest[:LIMIT]]

    def _resolve(self, shot_id: str) -> Optional[Path]:
        match = _ID.match(shot_id) if isinstance(shot_id, str) else None
        if not match:
            return None
        for userdata in self._userdata_dirs():
            path = userdata / match.group(1) / _PER_APP_DIR / match.group(2) / "screenshots" / match.group(3)
            try:
                real = path.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if real.is_file() and userdata.resolve() in real.parents:
                return real
        return None

    def image(self, shot_id: str, width: int = MAX_WIDTH) -> Optional[str]:
        """A JPEG data URL no wider than `width`, or None when the file is gone or cannot be reduced and is too heavy to send as is."""
        source = self._resolve(shot_id)
        if source is None:
            return None
        try:
            stat = source.stat()
        except OSError:
            return None
        width = max(MIN_WIDTH, min(MAX_WIDTH, int(width)))
        data = self._reduced(source, stat, width)
        if data is None and stat.st_size < RAW_MAX_BYTES:
            try:
                data = source.read_bytes()
            except OSError:
                data = None
        return None if data is None else "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")

    def _reduced(self, source: Path, stat: os.stat_result, width: int) -> Optional[bytes]:
        key = f"{source}:{stat.st_size}:{stat.st_mtime_ns}:{width}"
        target = os.path.join(self._cache_dir, "shot-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:32] + ".jpg")
        cached = _read(target)
        if cached is not None:
            return cached
        with self._key_lock(target):
            cached = _read(target)
            if cached is not None:
                return cached
            ffmpeg = self._find()
            if ffmpeg is None:
                return None
            partial = target + ".part"
            command = [
                ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
                "-vf", f"scale='min({width},iw)':-2:flags=bilinear", "-frames:v", "1", "-map_metadata", "-1",
                "-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj420p", "-f", "image2", partial,
            ]
            try:
                os.makedirs(self._cache_dir, exist_ok=True)
                with self._slots:
                    done = self._run(command, None, ENCODE_TIMEOUT_S) == 0
                if not done or not os.path.isfile(partial) or os.path.getsize(partial) == 0:
                    return None
                os.replace(partial, target)
            except OSError:
                return None
            finally:
                try:
                    os.unlink(partial)
                except OSError:
                    pass
            with self._prune_lock:
                self._prune(target)
        return _read(target)

    def _key_lock(self, target: str) -> threading.Lock:
        """One lock per cached file: two askers of the same reduction encode it once, different ones run side by side."""
        with self._guard:
            if len(self._keys) > CACHE_MAX_FILES * 4:
                self._keys = {key: lock for key, lock in self._keys.items() if lock.locked()}
            return self._keys.setdefault(target, threading.Lock())

    def warm(self, shot_ids: list[str], width: int, cancel: Optional[threading.Event] = None) -> int:
        """Reduces the given screenshots ahead of being asked for, at most `ENCODE_SLOTS` at a time. Returns how many are ready; `cancel` stops it between items."""
        if not shot_ids:
            return 0

        def one(shot_id: str) -> Optional[bytes]:
            return None if cancel is not None and cancel.is_set() else self.image(shot_id, width)

        with ThreadPoolExecutor(max_workers=ENCODE_SLOTS) as pool:
            return sum(1 for data in pool.map(one, shot_ids) if data)

    def _prune(self, keep: str) -> None:
        try:
            entries = [(entry.stat().st_mtime, entry.path) for entry in os.scandir(self._cache_dir) if entry.name.endswith(".jpg")]
        except OSError:
            return
        entries.sort()
        for _, path in entries[: max(0, len(entries) - CACHE_MAX_FILES)]:
            if path != keep:
                try:
                    os.unlink(path)
                except OSError:
                    pass


def _read(path: str) -> Optional[bytes]:
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    return data or None
