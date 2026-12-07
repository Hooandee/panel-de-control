"""The standalone DLSSG provider shipped in the verified HelixSR release."""

import ctypes
import os
import re
import stat
import struct
import sys
import threading
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import catalog, games, ini
from .recipes import Recipe

DIRECTORY = Path("OptiScaler/custom") / catalog.HELIXSR_FG_PROVIDER / "dlssg"
PROVIDER_DLL = "nvngx_dlssg.dll"
CONFIG = "helixsr.ini"
FILES = (PROVIDER_DLL, CONFIG)
LOG = "helixsr_fg.log"
MAX_GENERATED = "DlssFrameGeneration.MaxGeneratedFrames"
HUDLESS = "FrameGen.DisableHudless"
_LOADED = re.compile(rb"fg: HelixSR frame generation (?:runs on this GPU|built in \(multi-frame\))")


def needs_backbuffer(recipe: Recipe | None) -> bool:
    return bool(recipe and recipe.helixsr_fg_use_final_image)


def backbuffer_override(changes: dict[str, str], active: bool, current: str | None, before: str | None) -> str | None:
    if active:
        changes[HUDLESS] = "true" if before is None else current or "auto"
        return (current or "auto") if before is None else before
    if before is not None and changes.get(HUDLESS) != "false":
        changes[HUDLESS] = before if current == "true" else current or "auto"
    return None


def payload(archive: Path) -> dict[str, bytes]:
    prefix = f"{archive.stem}/helixsr-scaler/{DIRECTORY.as_posix()}"
    with zipfile.ZipFile(archive) as source:
        expected = {f"{prefix}/{name}": name for name in FILES}
        members = [member for member in source.infolist() if member.filename in expected]
        if len(members) != len(FILES) or {member.filename for member in members} != expected.keys():
            raise ValueError("provider layout")
        files = {expected[member.filename]: source.read(member) for member in members}
    text = files[CONFIG].decode("utf-8-sig")
    if ini.read(text, MAX_GENERATED) not in ("1", "2", "3", "4", "5"):
        raise ValueError("provider settings")
    files[CONFIG] = ini.apply(text, {MAX_GENERATED: "1"}).encode("utf-8")
    return files


def ready(target: Path) -> bool:
    folder = target / DIRECTORY
    try:
        if folder.resolve(strict=True) != target.resolve(strict=True) / DIRECTORY:
            return False
        dll = folder / PROVIDER_DLL
        config = games._regular_bytes(folder / CONFIG, 4096, nofollow=True)
        return dll.is_file() and not dll.is_symlink() and ini.read(config.decode("utf-8-sig"), MAX_GENERATED) == "1"
    except (OSError, ValueError, RuntimeError):
        return False


NO_FILE: tuple = ()
_IN_CREATE = 0x00000100
_IN_REPLACED = 0x000002C0  # MOVED_FROM, MOVED_TO, DELETE.
_IN_WATCH_LOST = 0x0000CC00  # DELETE_SELF, MOVE_SELF, Q_OVERFLOW, IGNORED.
_IN_ONLYDIR_NOFOLLOW = 0x03000000
_INOTIFY_EVENT = struct.Struct("iIII")


@lru_cache(maxsize=1)
def _inotify():
    if sys.platform != "linux":
        return None
    try:
        libc = ctypes.CDLL(None)
        libc.inotify_init1.argtypes = (ctypes.c_int,)
        libc.inotify_add_watch.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32)
    except (AttributeError, OSError):
        return None
    return libc


def snapshot(target: Path) -> tuple | None:
    """(dev, ino, size) of the log at session start; NO_FILE if absent; None if unobservable."""
    try:
        info = os.lstat(target / DIRECTORY / LOG)
    except FileNotFoundError:
        return NO_FILE
    except OSError:
        return None
    return (info.st_dev, info.st_ino, info.st_size) if stat.S_ISREG(info.st_mode) else None


@dataclass(frozen=True)
class _LogCursor:
    start: float
    inode: tuple[int, int]
    offset: int
    end: int
    loaded: bool = False


class RuntimeLogs:
    def __init__(self):
        self._active: dict[str, _LogCursor] = {}
        self._lock = threading.Lock()
        self._watch_lock = threading.Lock()
        self._watch = None
        self._watch_session: tuple[Path, float] | None = None

    def begin(self, target: Path | None, since: float) -> tuple | None:
        with self._watch_lock:
            if self._watch is not None:
                self._watch.close()
                self._watch = None
            self._watch_session = None
            if target is None:
                return None
            libc = _inotify()
            if libc is not None:
                fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
                if fd >= 0:
                    folder = os.fsencode(target / DIRECTORY)
                    events = _IN_CREATE | _IN_REPLACED | _IN_WATCH_LOST | _IN_ONLYDIR_NOFOLLOW
                    if libc.inotify_add_watch(fd, folder, events) >= 0:
                        self._watch = os.fdopen(fd, "rb", buffering=0)
                        self._watch_session = (target, since)
                    else:
                        os.close(fd)
            return snapshot(target)

    def close(self) -> None:
        self.begin(None, 0.0)

    def _file_event(self, target: Path, since: float) -> bool | None:
        with self._watch_lock:
            if self._watch is None or self._watch_session != (target, since):
                return None
            created = None
            for _ in range(4):
                try:
                    events = self._watch.read(16 * 1024)
                except OSError:
                    break
                if not events:
                    return created
                position = 0
                while position + _INOTIFY_EVENT.size <= len(events):
                    _, mask, _, name_length = _INOTIFY_EVENT.unpack_from(events, position)
                    if mask & _IN_WATCH_LOST:
                        self._watch.close()
                        self._watch = None
                        return None
                    position += _INOTIFY_EVENT.size
                    if events[position:position + name_length].partition(b"\0")[0] == os.fsencode(LOG):
                        created = bool(mask & _IN_CREATE)
                    position += name_length
            # A partial event history cannot establish which inode owns the pathname.
            self._watch.close()
            self._watch = None
            return None

    def state(self, appid: str, target: Path, since: float | None, start: tuple | None = None) -> str | None:
        if not ready(target):
            with self._lock:
                self._active.pop(appid, None)
            return None
        if since is None:
            return "prepared"
        log = target / DIRECTORY / LOG
        with self._lock:
            try:
                flags = os.O_NONBLOCK | os.O_NOFOLLOW
                with open(log, "rb", opener=lambda name, mode: os.open(name, mode | flags)) as file:
                    return self._state(appid, target, file, since, start)
            except FileNotFoundError:
                self._active.pop(appid, None)
            except OSError:
                pass
            return "prepared"

    def _state(self, appid: str, target: Path, file, since: float, start: tuple | None) -> str:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            return "prepared"
        inode, end = (info.st_dev, info.st_ino), info.st_size
        created = self._file_event(target, since) if start is not None else None
        if created is not None:
            current = os.lstat(target / DIRECTORY / LOG)
            if (current.st_dev, current.st_ino) != inode:
                return "prepared"
        previous = self._active.get(appid)
        same_file = previous is not None and previous.start == since and previous.inode == inode
        if not same_file or end < previous.end or created is not None:
            if created is not None:
                offset = 0 if created and info.st_nlink == 1 else end
            elif same_file and end < previous.end:
                offset = 0
            elif start and start[:2] == inode and end >= start[2]:
                offset = start[2]
            elif start is not None and getattr(info, "st_birthtime", 0) > since and info.st_nlink == 1:
                offset = 0
            else:
                offset = end
            previous = _LogCursor(since, inode, offset, offset)
        loaded = previous.loaded
        if not loaded and end > previous.end:
            position = max(previous.offset, end - 64 * 1024)
            file.seek(position)
            lines = file.read(end - position)
            after = os.fstat(file.fileno())
            if (after.st_size, after.st_mtime_ns) != (end, info.st_mtime_ns):
                return "prepared"
            loaded = bool(_LOADED.search(lines))
        self._active[appid] = _LogCursor(since, inode, previous.offset, end, loaded)
        return "loaded" if loaded else "prepared"
