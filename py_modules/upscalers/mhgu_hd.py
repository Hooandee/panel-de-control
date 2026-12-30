"""PixelCover's MHGU HD Pixel Pack 4.0 as a mod of MHGU Recomp.

The pack ships as an Inno Setup installer inside a ZIP on MediaFire, which only hands it to a browser: the user
downloads it, Panel finds it in Downloads and never runs it. Inno Setup keeps each file in its own LZMA2 chunk, and
`mhgu_hd_pack.json` (built by scripts/build-mhgu-hd-index.py) records where the chunks of the textures and of the
HD UI for Xbox buttons start. Panel reads the installer once, front to back, straight out of the ZIP, writes those
files into the port's `mods/HDPixelPack/romfs` and keeps them only if the whole installer has the expected SHA-256.
"""

import codecs
import errno
import functools
import hashlib
import json
import lzma
import os
import shutil
import stat
import tempfile
import time
import zipfile
import zlib
from pathlib import Path

from json_store import atomic_json_save

from . import games, ownership

PAGE = "https://www.mediafire.com/file/kq4f9pvzyjzues7/MHGU_HD_Pixel_Pack_4.0_Installer.zip/file"
ZIP_SIZE = 1835225164
INDEX = Path(__file__).with_name("mhgu_hd_pack.json")
MODS = "mods"
FOLDER = "HDPixelPack"
LOAD_ORDER = "load_order.txt"
RECEIPT = ".panel-de-control-hd.json"
LOG = "log.txt"
MAGIC = b"zlb\x1a"
BLOCK = 1 << 20
# Room for the pack plus the port's own log and caches.
MARGIN = 256 * 1024 * 1024
STAGING = ".pdc-hd-"
# Checking every file stats 9,115 of them: the game page reads the result again only after this long.
INTACT_TTL_S = 60
_intact_seen: dict[tuple, tuple[float, bool]] = {}
# Downloads of the right size that turned out not to be the pack: not offered again until the file changes.
_rejected: set[tuple[str, int]] = set()


class PackError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@functools.lru_cache(maxsize=1)
def _index() -> dict:
    return json.loads(INDEX.read_text())


def _sizes() -> tuple[int, int]:
    index = _index()
    return index["installer"]["size"], sum(entry[3] for entry in index["files"])


def candidates(folders, limit: int = 4) -> list[dict]:
    """The pack's ZIP or its installer among the downloads, newest first, told apart by their exact size."""
    installer_size = _index()["installer"]["size"]
    found = []
    for folder in folders:
        try:
            for entry in os.scandir(folder):
                name = entry.name.lower()
                if not entry.is_file(follow_symlinks=False) or not name.endswith((".zip", ".exe")):
                    continue
                info = entry.stat(follow_symlinks=False)
                if (entry.path, info.st_mtime_ns) in _rejected:
                    continue
                if info.st_size == (ZIP_SIZE if name.endswith(".zip") else installer_size):
                    found.append((info.st_mtime_ns, entry.path, info.st_size))
        except OSError:
            continue
    return [{"path": path, "filename": Path(path).name, "size": size, "modified": str(mtime)}
            for mtime, path, size in sorted(found, reverse=True)[:limit]]


def _check_paths(root: Path) -> None:
    """Every path Panel touches must be a real entry of the port's own folder."""
    real = os.path.realpath(root)
    mods = root / MODS
    for path in (mods, mods / FOLDER, mods / LOAD_ORDER, mods / RECEIPT):
        if path.is_symlink() or os.path.commonpath([real, os.path.realpath(path)]) != real:
            raise PackError("link")


def _receipt(root: Path) -> dict | None:
    try:
        data = json.loads((root / MODS / RECEIPT).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("version") == 1 else None


def _intact(root: Path, at: float) -> bool:
    base = root / MODS / FOLDER / "romfs"
    try:
        key = (str(root), at, base.stat().st_mtime_ns)
    except OSError:
        return False
    seen = _intact_seen.get(key)
    if seen and time.monotonic() - seen[0] < INTACT_TTL_S:
        return seen[1]
    try:
        intact = all((base / entry[0]).stat().st_size == entry[3] for entry in _index()["files"])
    except OSError:
        intact = False
    _intact_seen.clear()
    _intact_seen[key] = (time.monotonic(), intact)
    return intact


def _loaded(root: Path, since: float) -> str:
    """What the port's log says about the pack since Panel put it in place."""
    log = root / LOG
    try:
        if log.stat().st_mtime < since:
            return "not_run"
        with log.open("rb") as handle:
            text = handle.read(2 * 1024 * 1024).decode("utf-8", "replace")
    except OSError:
        return "not_run"
    if f"[mods] {FOLDER}: romfs" in text:
        return "loaded"
    return "not_loaded" if "[mods]" in text else "not_run"


def status(root: Path) -> dict:
    _, files_size = _sizes()
    result = {"state": "off", "page": PAGE, "download_size": ZIP_SIZE, "size": files_size}
    receipt = _receipt(root)
    if receipt is None:
        return result
    at = float(receipt.get("at") or 0)
    result["state"] = "installed" if _intact(root, at) else "changed"
    if result["state"] == "installed":
        result["log"] = _loaded(root, at)
    return result


class _Reader:
    """The installer read once from start to end, hashed as it goes."""

    def __init__(self, handle, progress, cancelled):
        self.handle, self.progress, self.cancelled = handle, progress, cancelled
        self.position = 0
        self.digest = hashlib.sha256()

    def read(self, size: int) -> bytes:
        parts = []
        while size > 0:
            if self.cancelled():
                raise PackError("cancelled")
            try:
                part = self.handle.read(min(size, BLOCK))
            except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):
                raise PackError("mismatch") from None
            if not part:
                raise PackError("mismatch")
            self.digest.update(part)
            self.position += len(part)
            size -= len(part)
            parts.append(part)
            self.progress(self.position)
        return b"".join(parts)

    def skip_to(self, offset: int) -> None:
        if offset < self.position:
            raise PackError("mismatch")
        while self.position < offset:
            self.read(min(offset - self.position, BLOCK))


def _unpack(data: bytes, size: int) -> bytes:
    if data[:4] != MAGIC:
        raise PackError("mismatch")
    prop = data[4]
    if prop > 40:
        raise PackError("mismatch")
    dict_size = (2 | (prop & 1)) << (prop // 2 + 11)
    decoder = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA2, "dict_size": dict_size}])
    try:
        out = decoder.decompress(data[5:], max_length=size + 1)
    except lzma.LZMAError:
        raise PackError("mismatch") from None
    if len(out) != size:
        raise PackError("mismatch")
    return out


def _open(source: Path, installer_size: int):
    """The installer itself, or the one ZIP member of exactly its size: never through a link, only a regular file."""
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise PackError("mismatch") from None
    handle = os.fdopen(fd, "rb")
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        handle.close()
        raise PackError("mismatch")
    if source.suffix.lower() == ".exe":
        return handle
    try:
        package = zipfile.ZipFile(handle)
        member = next((info for info in package.infolist()
                       if info.filename.lower().endswith(".exe") and info.file_size == installer_size), None)
        if member is None:
            raise PackError("mismatch")
        return _Member(package.open(member), package, handle)
    except (zipfile.BadZipFile, NotImplementedError, OSError):
        handle.close()
        raise PackError("mismatch") from None
    except PackError:
        handle.close()
        raise


class _Member:
    """The ZIP member, closing the archive and the download with it."""

    def __init__(self, member, package, handle):
        self.member, self.package, self.handle = member, package, handle

    def read(self, size: int) -> bytes:
        return self.member.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        for item in (self.member, self.package, self.handle):
            item.close()


def _extract(source: Path, staging: Path, progress, cancelled) -> None:
    index = _index()
    installer = index["installer"]
    by_chunk: dict[int, list] = {}
    for target, offset, length, size in index["files"]:
        relative = Path(target)
        if relative.is_absolute() or ".." in relative.parts:
            raise PackError("mismatch")
        by_chunk.setdefault(offset, [length, size, []])[2].append(relative)
    with _open(source, installer["size"]) as handle:
        reader = _Reader(handle, progress, cancelled)
        progress(0)
        for offset in sorted(by_chunk):
            length, size, targets = by_chunk[offset]
            reader.skip_to(offset)
            data = _unpack(reader.read(length), size)
            for relative in targets:
                out = staging / "romfs" / relative
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
        reader.skip_to(installer["size"])
        if handle.read(1) or reader.digest.hexdigest() != installer["sha256"]:
            raise PackError("mismatch")


def _needed(mods: Path) -> int:
    """What the pack takes on this drive: an SD card in exFAT gives every small file a whole cluster."""
    cluster = max(1, os.statvfs(mods).f_frsize)
    return sum(-(-entry[3] // cluster) * cluster for entry in _index()["files"]) + MARGIN


def install(root: Path, source: Path, progress=lambda _done, _total: None, cancelled=lambda: False,
            proc: str = "/proc") -> None:
    if games.running_under(root, proc):
        raise PackError("game_running")
    _check_paths(root)
    mods = root / MODS
    receipt = _receipt(root)
    if receipt is None and (mods / FOLDER).exists():
        raise PackError("foreign")
    installer_size, _ = _sizes()
    try:
        mods.mkdir(exist_ok=True)
        ownership.sweep(mods, STAGING)
        if shutil.disk_usage(mods).free < _needed(mods):
            raise PackError("space")
        with tempfile.TemporaryDirectory(prefix=STAGING, dir=mods) as tmp:
            staging = Path(tmp) / FOLDER
            read_at = os.lstat(source).st_mtime_ns
            try:
                _extract(source, staging, lambda done: progress(done, installer_size), cancelled)
            except PackError as error:
                if error.code == "mismatch":
                    _rejected.add((str(source), read_at))
                raise
            if games.running_under(root, proc):
                raise PackError("game_running")
            _check_paths(root)
            _place(mods, staging, receipt)
    except OSError as error:
        if error.errno in (errno.ENOSPC, errno.EDQUOT):
            raise PackError("space") from None
        raise


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _place(mods: Path, staging: Path, before: dict | None) -> None:
    """The receipt goes first, so removal always knows what to undo; a step that fails puts everything back."""
    order = _read(mods / LOAD_ORDER)
    adds_line = _needs_line(order)
    added = bool(before and before.get("load_order_added")) or adds_line
    previous = staging.parent / "previous"
    if (mods / FOLDER).exists():
        (mods / FOLDER).rename(previous)
    try:
        atomic_json_save(mods / RECEIPT, {"version": 1, "load_order_added": added, "at": time.time()})
        if adds_line:
            ownership.replace_bytes(mods / LOAD_ORDER, _with_line(order))
        staging.rename(mods / FOLDER)
    except OSError:
        if previous.exists():
            previous.rename(mods / FOLDER)
        if before is None:
            (mods / RECEIPT).unlink(missing_ok=True)
        else:
            atomic_json_save(mods / RECEIPT, before)
        if adds_line and _read(mods / LOAD_ORDER) != order:
            ownership.replace_bytes(mods / LOAD_ORDER, order)
        raise


# load_order.txt is the player's: Panel adds and takes away its own line and leaves every other byte as it is.
def _needs_line(order: bytes | None) -> bool:
    """A load order the player set gets the pack last; without one the port loads every folder."""
    if order is None or order.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return False
    return FOLDER.encode() not in (line.strip() for line in order.removeprefix(codecs.BOM_UTF8).splitlines())


def _with_line(order: bytes) -> bytes:
    newline = b"\r\n" if b"\r\n" in order else b"\n"
    return order + (b"" if not order or order.endswith((b"\n", b"\r")) else newline) + FOLDER.encode() + newline


def _without_line(order: bytes) -> bytes:
    lines = order.splitlines(keepends=True)
    for index in reversed(range(len(lines))):
        if lines[index].strip() == FOLDER.encode():
            del lines[index]
            break
    return b"".join(lines)


def remove(root: Path, proc: str = "/proc") -> None:
    receipt = _receipt(root)
    if receipt is None:
        return
    if games.running_under(root, proc):
        raise PackError("game_running")
    _check_paths(root)
    mods = root / MODS
    ownership.sweep(mods, STAGING)
    if (mods / FOLDER).exists():
        shutil.rmtree(mods / FOLDER)
    order = _read(mods / LOAD_ORDER)
    if receipt.get("load_order_added") and order is not None:
        ownership.replace_bytes(mods / LOAD_ORDER, _without_line(order))
    (mods / RECEIPT).unlink(missing_ok=True)
