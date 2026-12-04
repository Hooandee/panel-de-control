"""The standalone DLSSG provider shipped in the verified HelixSR release."""

import re
import stat
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import catalog, games, ini

DIRECTORY = Path("OptiScaler/custom") / catalog.HELIXSR_FG_PROVIDER / "dlssg"
PROVIDER_DLL = "nvngx_dlssg.dll"
CONFIG = "helixsr.ini"
FILES = (PROVIDER_DLL, CONFIG)
LOG = "helixsr_fg.log"
MAX_GENERATED = "DlssFrameGeneration.MaxGeneratedFrames"
_LOADED = re.compile(rb"fg: HelixSR frame generation (?:runs on this GPU|built in \(multi-frame\))")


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


@dataclass(frozen=True)
class _LogCursor:
    start: float
    inode: tuple[int, int] | None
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
                info = log.lstat()
                if not stat.S_ISREG(info.st_mode):
                    return "prepared"
                inode, end = (info.st_dev, info.st_ino), info.st_size
            except FileNotFoundError:
                inode, end = None, 0
            except OSError:
                return "prepared"
            previous = self._active.get(appid)
            # Opening an existing log after a launch may see an append to data from an earlier process.
            # Only bytes after the first observed offset (or in a log that then appeared) belong to this session.
            if (previous is None or previous.start != since or end < previous.end
                    or (previous.inode is not None and previous.inode != inode)):
                self._active[appid] = _LogCursor(since, inode, end, end)
                return "prepared"
            loaded = previous.loaded
            if inode is not None and end > previous.end and info.st_mtime >= since and not loaded:
                try:
                    limit = min(64 * 1024, end - previous.offset)
                    lines = games._regular_bytes(log, limit, nofollow=True, tail=True)
                    after = log.lstat()
                    if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != (*inode, end, info.st_mtime_ns):
                        return "prepared"
                    loaded = bool(_LOADED.search(lines))
                except OSError:
                    return "prepared"
            self._active[appid] = _LogCursor(since, inode, previous.offset, end, loaded)
            return "loaded" if loaded else "prepared"
