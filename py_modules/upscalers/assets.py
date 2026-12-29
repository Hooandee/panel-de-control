"""Download, verify and unpack catalog assets into the plugin's cache."""

import hashlib
import http.client
import logging
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from http_util import ssl_context
from pdc_platform.host_env import clean_env, resolve_bin

from . import cab
from .catalog import Asset
from .safe_files import open_parent

CHUNK = 256 * 1024
TIMEOUT_S = 30
RETRIES = 3
BACKOFF_S = (2, 5)
USER_AGENT = "panel-de-control-upscalers"

Progress = Callable[[int], None]


def _wait(seconds: float, cancelled: Callable[[], bool]) -> bool:
    """Sleep in short steps; False as soon as the user cancels."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if cancelled():
            return False
        time.sleep(0.1)
    return not cancelled()


class AssetError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _untar(archive: Path, destination: Path) -> None:
    try:
        with tarfile.open(archive) as source:
            for member in source:
                relative = Path(member.name)
                if relative.is_absolute() or ".." in relative.parts or not (member.isdir() or member.isfile()):
                    raise AssetError("unsafe_archive")
                target = destination / relative
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.extractfile(member) as data, open(target, "wb") as out:
                    shutil.copyfileobj(data, out)
                target.chmod(0o755 if member.mode & 0o100 else 0o644)
    except (tarfile.TarError, EOFError, OSError) as error:
        raise AssetError("unpack_failed", type(error).__name__) from None


class AssetCache:
    _locks: dict[str, threading.Lock] = {}
    _locks_guard = threading.Lock()

    def __init__(self, root: Path, logger=None):
        self.root = root
        self.logger = logger

    def _lock(self, asset: Asset) -> threading.Lock:
        with AssetCache._locks_guard:
            return AssetCache._locks.setdefault(asset.sha256, threading.Lock())

    def file(self, asset: Asset) -> Path:
        return self.root / asset.sha256 / asset.filename

    def unpacked(self, asset: Asset) -> Path:
        return self.root / asset.sha256 / "unpacked"

    def member(self, asset: Asset) -> Path:
        relative = Path(str(asset.member))
        if relative.is_absolute() or ".." in relative.parts:
            raise AssetError("unsafe_archive")
        return self.unpacked(asset) / relative

    def ready(self, asset: Asset) -> bool:
        if asset.archive:
            return (self.unpacked(asset) / ".complete").is_file()
        if asset.member:
            return self.member(asset).is_file()
        return self.file(asset).is_file()

    def ensure(self, asset: Asset, progress: Progress, cancelled: Callable[[], bool]) -> Path:
        """Return the verified file (or unpacked folder for archives), fetching it if needed."""
        # Two callers fetching the same asset would write into one partial file.
        with self._lock(asset):
            return self._ensure(asset, progress, cancelled)

    def _ensure(self, asset: Asset, progress: Progress, cancelled: Callable[[], bool]) -> Path:
        if self.file(asset).parent.is_symlink() or (asset.archive and self.unpacked(asset).is_symlink()):
            raise AssetError("unsafe_archive")
        if not self.ready(asset):
            self._download(asset, progress, cancelled)
            if asset.archive:
                self._unpack(asset)
            elif asset.member:
                self._extract_member(asset)
        else:
            progress(asset.size)
        if asset.archive:
            return self.unpacked(asset)
        return self.member(asset) if asset.member else self.file(asset)

    def unpack_again(self, asset: Asset) -> Path:
        """Rebuild the unpacked folder from the verified download: an older unpack can be marked complete and be wrong."""
        shutil.rmtree(self.unpacked(asset), ignore_errors=True)
        return self.ensure(asset, lambda _done: None, lambda: False)

    def repair_missing_members(self, asset: Asset, members: set[str], cancelled: Callable[[], bool]) -> None:
        """Recover missing archive members in place while leaving every published file readable."""
        with self._lock(asset):
            if cancelled():
                raise AssetError("cancelled")
            root = self.unpacked(asset)
            missing = []
            for member in sorted(members):
                relative = Path(member)
                if not relative.parts or relative.is_absolute() or ".." in relative.parts:
                    raise AssetError("unsafe_archive")
                target = root / relative
                if root.is_symlink() or any((root / part).is_symlink() for part in (relative, *relative.parents)):
                    raise AssetError("unsafe_archive")
                if not target.is_file():
                    if target.exists():
                        raise AssetError("unsafe_archive")
                    missing.append(relative)
            if not missing:
                return
            self._download(asset, lambda _done: None, cancelled)
            with tempfile.TemporaryDirectory(prefix=".repair-", dir=root.parent) as directory:
                extracted = Path(directory) / "unpacked"
                self._unpack(asset, extracted)
                if any(not (extracted / relative).is_file() for relative in missing):
                    raise AssetError("recipe_files_invalid")
                if cancelled():
                    raise AssetError("cancelled")
                for relative in missing:
                    try:
                        parent = open_parent(self.root, (root / relative).relative_to(self.root), create=True)
                        try:
                            os.link(extracted / relative, relative.name, dst_dir_fd=parent)
                        finally:
                            os.close(parent)
                    except OSError:
                        raise AssetError("unsafe_archive") from None

    def _extract_member(self, asset: Asset) -> None:
        """Resolve one catalog member from a verified ZIP or the existing safe 7z unpacker."""
        target = self.member(asset)
        if self.file(asset).suffix.lower() == ".7z":
            if not (self.unpacked(asset) / ".complete").is_file():
                self._unpack(asset)
            if not target.is_file() or target.is_symlink():
                if self.logger:
                    self.logger.warning("Upscaler asset extraction asset=%s result=failed reason=member_missing",
                                        asset.id)
                raise AssetError("unpack_failed")
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(self.file(asset)) as archive:
                info = archive.getinfo(str(asset.member))
                fd, partial = tempfile.mkstemp(dir=target.parent, prefix=".part-")
                with os.fdopen(fd, "wb") as out, archive.open(info) as source:
                    shutil.copyfileobj(source, out)
                os.replace(partial, target)
        except (KeyError, zipfile.BadZipFile, OSError) as error:
            if self.logger:
                reason = "member_missing" if isinstance(error, KeyError) else "format_unreadable" if isinstance(error, zipfile.BadZipFile) else "read_failed"
                self.logger.warning("Upscaler asset extraction asset=%s result=failed reason=%s", asset.id, reason)
            raise AssetError("unpack_failed", type(error).__name__) from None

    def partial(self, asset: Asset) -> Path:
        """Kept across attempts and restarts so a dropped download resumes instead of starting over."""
        return self.file(asset).with_name(f".part-{asset.filename}")

    def _download(self, asset: Asset, progress: Progress, cancelled: Callable[[], bool]) -> None:
        target = self.file(asset)
        if target.is_file() and target.stat().st_size == asset.size and sha256(target) == asset.sha256:
            progress(asset.size)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        self._check_space(asset)
        last_error = AssetError("download_failed")
        for url in asset.urls:
            for attempt in range(RETRIES):
                if attempt and not _wait(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)], cancelled):
                    raise AssetError("cancelled")
                try:
                    self._fetch(url, asset, progress, cancelled)
                    os.replace(self.partial(asset), target)
                    return
                except AssetError as error:
                    last_error = error
                    if error.code in ("cancelled", "no_space"):
                        raise
                    self.partial(asset).unlink(missing_ok=True)
                    break
                except (OSError, http.client.HTTPException) as error:
                    last_error = AssetError("download_failed", f"{type(error).__name__}: {error}"[:200])
        raise last_error

    def _check_space(self, asset: Asset) -> None:
        have = self.partial(asset).stat().st_size if self.partial(asset).is_file() else 0
        # Archives are unpacked next to the download, so they need room for both.
        need = asset.size - have + (asset.size * 2 if asset.archive or asset.member else 0)
        free = shutil.disk_usage(self.root if self.root.exists() else self.root.parent).free
        if free < need:
            raise AssetError("no_space", str(need - free))

    def _fetch(self, url: str, asset: Asset, progress: Progress, cancelled: Callable[[], bool]) -> None:
        partial = self.partial(asset)
        have = partial.stat().st_size if partial.is_file() else 0
        if have >= asset.size:
            partial.unlink()
            have = 0
        headers = {"User-Agent": USER_AGENT}
        if have:
            headers["Range"] = f"bytes={have}-"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=ssl_context()) as response:
            if have and getattr(response, "status", 200) != 206:
                have = 0
            digest = hashlib.sha256()
            if have:
                with open(partial, "rb") as existing:
                    for chunk in iter(lambda: existing.read(CHUNK), b""):
                        digest.update(chunk)
            received = have
            progress(received)
            with open(partial, "ab" if have else "wb") as out:
                while True:
                    if cancelled():
                        raise AssetError("cancelled")
                    chunk = response.read(CHUNK)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > asset.size:
                        raise AssetError("size_mismatch")
                    digest.update(chunk)
                    out.write(chunk)
                    progress(received)
        if received != asset.size:
            raise OSError(f"stopped at {received} of {asset.size} bytes")
        if digest.hexdigest() != asset.sha256:
            raise AssetError("hash_mismatch")

    def _unpack(self, asset: Asset, destination: Path | None = None) -> None:
        if destination is None:
            destination = self.unpacked(asset)
        shutil.rmtree(destination, ignore_errors=True)
        staging = Path(tempfile.mkdtemp(dir=destination.parent, prefix=".unpack-"))
        extractor = "none"
        failure = "no_tool"
        fallback = False
        try:
            if self.file(asset).suffix.lower() == ".cab":
                extractor = "cab"
                try:
                    cab.extract(self.file(asset), staging)
                except cab.CabError as error:
                    raise AssetError("unpack_failed", str(error)) from None
            elif tarfile.is_tarfile(self.file(asset)):
                # 7z only peels the compression off a tarball and bsdtar is not on every distribution.
                extractor = "tarfile"
                _untar(self.file(asset), staging)
            else:
                for tool in (["bsdtar", "-xf"], ["7z", "x", "-y", f"-o{staging}"]):
                    binary = resolve_bin(tool[0])
                    if binary == tool[0]:
                        binary = shutil.which(tool[0])
                    if not binary:
                        fallback = True
                        if self.logger:
                            self.logger.info("Upscaler asset extraction asset=%s tool=%s result=unavailable",
                                             asset.id, tool[0])
                        continue
                    extractor = tool[0]
                    command = [binary, *tool[1:], str(self.file(asset))]
                    if tool[0] == "bsdtar":
                        command += ["-C", str(staging)]
                    try:
                        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                stdin=subprocess.DEVNULL, timeout=300, check=False, env=clean_env())
                    except (OSError, subprocess.TimeoutExpired) as error:
                        failure = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "spawn_failed"
                        if self.logger:
                            self.logger.warning("Upscaler asset extraction asset=%s tool=%s result=%s",
                                                asset.id, tool[0], failure)
                    else:
                        if result.returncode:
                            failure = "exit_nonzero"
                        elif any(path.is_file() for path in staging.rglob("*")):
                            failure = ""
                        else:
                            failure = "empty_archive"
                        if self.logger:
                            self.logger.log(logging.WARNING if failure else logging.INFO,
                                            "Upscaler asset extraction asset=%s tool=%s result=%s rc=%s",
                                            asset.id, tool[0], failure or "success", result.returncode)
                        if not failure:
                            break
                    fallback = True
                    shutil.rmtree(staging)
                    staging.mkdir()
                else:
                    # Without bsdtar or 7z a ZIP still unpacks.
                    if not zipfile.is_zipfile(self.file(asset)):
                        raise AssetError("unpack_failed", failure)
                    extractor = "zipfile"
                    with zipfile.ZipFile(self.file(asset)) as archive:
                        if any(name.startswith("/") or ".." in Path(name).parts for name in archive.namelist()):
                            raise AssetError("unsafe_archive")
                        archive.extractall(staging)
            for path in staging.rglob("*"):
                if path.is_symlink() or not path.resolve().is_relative_to(staging.resolve()):
                    raise AssetError("unsafe_archive")
            (staging / ".complete").write_text(asset.sha256)
            os.replace(staging, destination)
            if self.logger:
                self.logger.info("Upscaler asset extraction asset=%s result=%s tool=%s",
                                 asset.id, "recovered" if fallback else "success", extractor)
        except AssetError as error:
            if self.logger:
                self.logger.warning("Upscaler asset extraction asset=%s result=failed tool=%s reason=%s",
                                    asset.id, extractor, failure if error.code == "unpack_failed" else error.code)
            raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
