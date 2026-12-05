"""The standalone DLSSG provider shipped in the verified HelixSR release."""

import os
import re
import stat
import threading
import zipfile
from dataclasses import dataclass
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


def snapshot(target: Path) -> tuple | None:
    """(dev, ino, size) of the log at session start; NO_FILE if absent; None if the provider is not installed."""
    if not ready(target):
        return None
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
                    return self._state(appid, file, since, start)
            except FileNotFoundError:
                self._active.pop(appid, None)
            except OSError:
                pass
            return "prepared"

    def _state(self, appid: str, file, since: float, start: tuple | None) -> str:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            return "prepared"
        inode, end = (info.st_dev, info.st_ino), info.st_size
        previous = self._active.get(appid)
        if previous is None or previous.start != since or end < previous.end or previous.inode != inode:
            truncated = previous is not None and previous.start == since and end < previous.end
            if start is None and not truncated:
                offset = end
            elif truncated or start == NO_FILE or start[:2] != inode or end < start[2]:
                offset = 0
            else:
                offset = start[2]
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
