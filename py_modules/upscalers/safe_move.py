"""Move files between two folders the user can write to, as root, without following a link on the way.

Checking a path and then using it leaves a window in which the user can swap a folder for a link. Here every
folder below the root is opened without following links and the work is done on the open folder, so a later swap
changes nothing. `ownership.as_owner` doesn't fit: one side may belong to root, and a move needs both.
"""

import contextlib
import errno
import hashlib
import os
import secrets
import shutil
import stat
from pathlib import Path

# A copy between disks in progress; one left by a power cut is cleared by the next copy into that folder.
_PARTIAL = ".lsfg-move-"
# What a filesystem without hard links (exFAT) answers.
_NO_LINKS = {errno.EPERM, errno.EOPNOTSUPP, errno.ENOTSUP}
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class UnsafePath(Exception):
    """The path leaves its root, or a folder on the way is a link."""


def _open_folder(name, dir_fd=None) -> int:
    try:
        return os.open(name, _FOLDER, dir_fd=dir_fd)
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            raise UnsafePath from error
        raise


@contextlib.contextmanager
def _parent(path: Path, root: Path, create=False):
    """The open folder that holds `path`, and its name there. New folders take the owner of the one they are in."""
    if root not in path.parents or ".." in path.parts:
        raise UnsafePath
    *folders, name = path.relative_to(root).parts
    fd = _open_folder(root)
    try:
        for folder in folders:
            owner = None
            try:
                child = _open_folder(folder, fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(folder, 0o755, dir_fd=fd)
                child, owner = _open_folder(folder, fd), os.fstat(fd)
            os.close(fd)
            fd = child
            if owner is not None and os.geteuid() == 0:
                os.fchown(fd, owner.st_uid, owner.st_gid)
        yield fd, name
    finally:
        os.close(fd)


def own_folders(path: Path, home: Path) -> None:
    """Gives the user back the folders towards `path` that some tool left as root's in their home, never past a link."""
    if home not in path.parents or ".." in path.parts:
        raise UnsafePath
    fd = _open_folder(home)
    try:
        owner = os.fstat(fd)
        for folder in path.relative_to(home).parts[:-1]:
            try:
                child = _open_folder(folder, fd)
            except FileNotFoundError:
                return
            os.close(fd)
            fd = child
            if os.geteuid() == 0 and os.fstat(fd).st_uid == 0:
                os.fchown(fd, owner.st_uid, owner.st_gid)
    finally:
        os.close(fd)


def _present(name: str, fd: int) -> bool:
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def _same_entry(info: os.stat_result, other: os.stat_result) -> bool:
    return (info.st_dev, info.st_ino) == (other.st_dev, other.st_ino)


def is_partial(name: str) -> bool:
    return name.startswith(_PARTIAL)


def exists(path: Path, root: Path) -> bool:
    try:
        with _parent(path, root) as (fd, name):
            return _present(name, fd)
    except (FileNotFoundError, NotADirectoryError, UnsafePath):
        return False


def files_under(folder: Path, root: Path) -> list[Path] | None:
    """Files and links inside `folder`, relative to it, without following any link. None if it isn't a folder.
    A copy cut short is not one of them."""
    with _parent(folder, root) as (fd, name):
        if not stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
            return None
        top = _open_folder(name, fd)
        try:
            found = []
            for current, folders, names, here in os.fwalk(".", follow_symlinks=False, dir_fd=top):
                links = [child for child in folders if stat.S_ISLNK(os.stat(child, dir_fd=here, follow_symlinks=False).st_mode)]
                found += [Path(current) / child for child in (*names, *links) if not is_partial(child)]
            return found
        finally:
            os.close(top)


def check_move(source: Path, source_root: Path, target: Path, target_root: Path) -> None:
    """Raise what `move_entry` would for the folders on both sides, touching nothing."""
    with _parent(source, source_root) as (fd, name):
        os.stat(name, dir_fd=fd, follow_symlinks=False)
    with contextlib.suppress(FileNotFoundError), _parent(target, target_root):
        pass


def _clear_partial(fd: int) -> None:
    for name in os.listdir(fd):
        if is_partial(name):
            with contextlib.suppress(OSError):
                os.unlink(name, dir_fd=fd)


def _copy_exclusive(source: str, target: str, fd: int) -> os.stat_result:
    """Copy within one folder without ever replacing `target`."""
    with open(os.open(source, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as reader:
        out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=fd)
        try:
            with open(out, "wb") as writer:
                shutil.copyfileobj(reader, writer)
                writer.flush()
                os.fsync(out)
                return os.fstat(out)
        except BaseException:
            os.unlink(target, dir_fd=fd)
            raise


def _copy(source: str, source_fd: int, target: str, target_fd: int, info: os.stat_result) -> None:
    if stat.S_ISLNK(info.st_mode):
        os.symlink(os.readlink(source, dir_fd=source_fd), target, dir_fd=target_fd)
        if os.geteuid() == 0:
            os.chown(target, info.st_uid, info.st_gid, dir_fd=target_fd, follow_symlinks=False)
        return
    with open(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_fd), "rb") as reader:
        opened = os.fstat(reader.fileno())
        if not _same_entry(info, opened):
            raise UnsafePath
        if not stat.S_ISREG(opened.st_mode):
            raise OSError(errno.EXDEV, "only files and links move between disks")
        _clear_partial(target_fd)
        partial = _PARTIAL + secrets.token_hex(8)
        out = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=target_fd)
        try:
            with open(out, "wb") as writer:
                shutil.copyfileobj(reader, writer)
                writer.flush()
                if os.geteuid() == 0:
                    os.fchown(out, opened.st_uid, opened.st_gid)
                os.fchmod(out, stat.S_IMODE(opened.st_mode) & 0o777)
                os.fsync(out)
                written = os.fstat(out)
            try:
                os.link(partial, target, src_dir_fd=target_fd, dst_dir_fd=target_fd, follow_symlinks=False)
            except OSError as error:
                if error.errno not in _NO_LINKS:
                    raise
                written = _copy_exclusive(partial, target, target_fd)
            try:
                # The user can write to the folder: what got the final name has to be the file written here.
                if not _same_entry(written, os.stat(target, dir_fd=target_fd, follow_symlinks=False)):
                    raise UnsafePath
                # The source is deleted next: the new name has to be on disk first.
                os.fsync(target_fd)
            except BaseException:
                os.unlink(target, dir_fd=target_fd)
                raise
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(partial, dir_fd=target_fd)


def move_entry(source: Path, source_root: Path, target: Path, target_root: Path, shared_target: bool) -> None:
    """Move a file, or a link as a link. With `shared_target` others may write there: a file that appears is kept."""
    with _parent(source, source_root) as (source_fd, old), _parent(target, target_root, create=True) as (target_fd, new):
        if _present(new, target_fd):
            raise FileExistsError(new)
        info = os.stat(old, dir_fd=source_fd, follow_symlinks=False)
        try:
            if stat.S_ISDIR(info.st_mode) or not shared_target:
                os.rename(old, new, src_dir_fd=source_fd, dst_dir_fd=target_fd)
                return
            # Unlike a rename, a link never replaces what is already there.
            os.link(old, new, src_dir_fd=source_fd, dst_dir_fd=target_fd, follow_symlinks=False)
        except OSError as error:
            if error.errno != errno.EXDEV and error.errno not in _NO_LINKS:
                raise
            _copy(old, source_fd, new, target_fd, info)
        try:
            # Narrows the window in which another file could take this name and be deleted; nothing closes it fully.
            if not _same_entry(info, os.stat(old, dir_fd=source_fd, follow_symlinks=False)):
                raise UnsafePath
            os.unlink(old, dir_fd=source_fd)
        except (OSError, UnsafePath):
            os.unlink(new, dir_fd=target_fd)
            raise


def _digest(path: Path, root: Path) -> str:
    with _parent(path, root) as (fd, name):
        with open(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise UnsafePath
            return hashlib.file_digest(handle, "sha256").hexdigest()


def same_file(first: Path, first_root: Path, second: Path, second_root: Path) -> bool:
    try:
        return _digest(first, first_root) == _digest(second, second_root)
    except (OSError, UnsafePath):
        return False


def remove(path: Path, root: Path) -> None:
    with _parent(path, root) as (fd, name):
        os.unlink(name, dir_fd=fd)


def prune(folder: Path, root: Path) -> None:
    """Only empty folders go; any file left keeps its own."""
    with contextlib.suppress(OSError, UnsafePath), _parent(folder, root) as (fd, name):
        for _, folders, _, current in os.fwalk(name, topdown=False, follow_symlinks=False, dir_fd=fd):
            _clear_partial(current)
            for child in folders:
                with contextlib.suppress(OSError):
                    os.rmdir(child, dir_fd=current)
        os.rmdir(name, dir_fd=fd)
