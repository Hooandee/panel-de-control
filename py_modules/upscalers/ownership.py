"""Give what Panel created inside a user's folder to that folder's owner, without ever leaving it.

Decky runs Panel as root inside folders the user can write to, so a symlink planted there must never
make root chown something outside: walks never follow links and every path is checked to stay inside.
"""

import contextlib
import ctypes
import os
import shutil
import tempfile
import time
from pathlib import Path


@contextlib.contextmanager
def as_owner(home):
    """Touch files with the permissions of the home's owner instead of root's, in this thread only.

    The user can swap any folder of theirs for a link while Panel works in it; checking the path first leaves
    that window open, the kernel's own permission check doesn't.
    """
    if home is None or os.geteuid() != 0:
        yield
        return
    info = os.stat(home)
    if info.st_uid == 0:
        yield
        return
    libc = ctypes.CDLL(None)
    for call in (libc.setfsuid, libc.setfsgid):
        call.argtypes, call.restype = [ctypes.c_uint], ctypes.c_uint
    # Both calls return the previous id and never fail loudly: an invalid id only reads the current one.
    current = 0xFFFFFFFF
    try:
        libc.setfsgid(info.st_gid)
        libc.setfsuid(info.st_uid)
        if libc.setfsuid(current) != info.st_uid or libc.setfsgid(current) != info.st_gid:
            raise PermissionError("could not take the owner's permissions")
        yield
    finally:
        libc.setfsuid(0)
        libc.setfsgid(0)


def replace_bytes(path: Path, data: bytes) -> None:
    """Write a user's file whole or not at all, keeping its mode."""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if path.exists():
            shutil.copymode(path, tmp)
        else:
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


def sweep(folder: Path, prefix: str, min_age_s: float = 0) -> None:
    """Delete the staging folders an interrupted Panel left in a user's folder."""
    try:
        for entry in list(os.scandir(folder)):
            if entry.name.startswith(prefix) and entry.is_dir(follow_symlinks=False) \
                    and time.time() - entry.stat(follow_symlinks=False).st_mtime >= min_age_s:
                shutil.rmtree(entry.path, ignore_errors=True)
    except OSError:
        pass


def own_like(folder: Path, paths: list[Path]) -> None:
    if os.geteuid() != 0:
        return
    try:
        stat = folder.stat()
        root = os.path.realpath(folder)
    except OSError:
        return
    for path in paths:
        if path.is_symlink():
            continue
        items = [path]
        if path.is_dir():
            for current, dirs, files in os.walk(path, followlinks=False):
                items += [Path(current) / name for name in (*dirs, *files)]
        for item in items:
            if item.is_symlink() or os.path.commonpath([root, os.path.realpath(item)]) != root:
                continue
            try:
                os.chown(item, stat.st_uid, stat.st_gid, follow_symlinks=False)
            except OSError:
                pass


def own_with_parents(home: Path, path: Path) -> None:
    """A file Panel wrote under the user's home, and every folder it had to create on the way, become the user's."""
    if os.geteuid() != 0:
        return
    try:
        stat = home.stat()
        root = os.path.realpath(home)
    except OSError:
        return
    for item in [path, *path.parents]:
        if os.path.realpath(item) == root or os.path.commonpath([root, os.path.realpath(item)]) != root:
            break
        if item.is_symlink():
            continue
        try:
            os.chown(item, stat.st_uid, stat.st_gid, follow_symlinks=False)
        except OSError:
            pass


def own_like_ancestor(path: Path) -> None:
    """A file root wrote among the user's files takes the owner of its nearest folder that isn't root's.

    Nothing changes if any step of the way is a symlink, so a link can never point root's chown elsewhere.
    """
    if os.geteuid() != 0:
        return
    chain = [path]
    for parent in path.parents:
        try:
            if any(os.path.islink(p) for p in (path, *chain, parent)):
                return
            stat = os.lstat(parent)
        except OSError:
            return
        if stat.st_uid != 0:
            owner_root = os.path.realpath(parent)
            for item in chain:
                if os.path.commonpath([owner_root, os.path.realpath(item)]) != owner_root:
                    return
            for item in chain:
                try:
                    os.chown(item, stat.st_uid, stat.st_gid, follow_symlinks=False)
                except OSError:
                    pass
            return
        chain.append(parent)
