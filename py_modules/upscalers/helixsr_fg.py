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

import osinfo

from . import catalog, games, ini

DIRECTORY = Path("OptiScaler/custom") / catalog.HELIXSR_FG_PROVIDER / "dlssg"
PROVIDER_DLL = "nvngx_dlssg.dll"
CONFIG = "helixsr.ini"
FILES = (PROVIDER_DLL, CONFIG)
LOG = "helixsr_fg.log"
MAX_GENERATED = "DlssFrameGeneration.MaxGeneratedFrames"
HUDLESS = "FrameGen.DisableHudless"
_LOADED = re.compile(rb"fg: HelixSR frame generation (?:runs on this GPU|built in \(multi-frame\))")


def needs_backbuffer(appid: str, device: str) -> bool:
    # Deep Rock Galactic supplies a HUD-less input that gives black interpolated frames on Jupiter.
    return appid == "548430" and device == "steam_deck_lcd" and osinfo.read_os_id() == "steamos"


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


_STATX_BTIME = 0x0800
_AT_EMPTY_PATH = 0x1000
# linux/stat.h fixes struct statx at 256 bytes with stx_mask at 0x00 and stx_btime at 0x50.
_STATX_MASK = struct.Struct("=I")
_STATX_BIRTH = struct.Struct("=qI")


@lru_cache(maxsize=1)
def _statx():
    if sys.platform != "linux":
        return None
    try:
        call = ctypes.CDLL(None).statx
    except (AttributeError, OSError):
        return None
    call.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p)
    call.restype = ctypes.c_int
    return call


def _created_at(file, info: os.stat_result) -> float | None:
    native = getattr(info, "st_birthtime", None)
    if native is not None:
        return native
    call = _statx()
    if call is None:
        return None
    buffer = (ctypes.c_uint64 * 32)()
    if call(file.fileno(), b"", _AT_EMPTY_PATH, _STATX_BTIME, ctypes.byref(buffer)):
        return None
    if not _STATX_MASK.unpack_from(buffer)[0] & _STATX_BTIME:
        return None
    seconds, nanoseconds = _STATX_BIRTH.unpack_from(buffer, 0x50)
    return seconds + nanoseconds / 1e9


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

    def state(self, appid: str, target: Path, since: float | None) -> str | None:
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
                    return self._state(appid, file, since)
            except FileNotFoundError:
                self._active.pop(appid, None)
            except OSError:
                pass
            return "prepared"

    def _state(self, appid: str, file, since: float) -> str:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            return "prepared"
        inode, end = (info.st_dev, info.st_ino), info.st_size
        previous = self._active.get(appid)
        if previous is None or previous.start != since or end < previous.end or previous.inode != inode:
            created = _created_at(file, info)
            # An old log can reappear with a recent mtime. Without birth time, only new bytes after this offset count.
            fresh = created is not None and since <= created <= info.st_mtime
            offset = 0 if fresh else end
            previous = _LogCursor(since, inode, offset, offset)
        loaded = previous.loaded
        if not loaded and end > previous.end and info.st_mtime >= since:
            position = max(previous.offset, end - 64 * 1024)
            file.seek(position)
            lines = file.read(end - position)
            after = os.fstat(file.fileno())
            if (after.st_size, after.st_mtime_ns) != (end, info.st_mtime_ns):
                return "prepared"
            loaded = bool(_LOADED.search(lines))
        self._active[appid] = _LogCursor(since, inode, previous.offset, end, loaded)
        return "loaded" if loaded else "prepared"
