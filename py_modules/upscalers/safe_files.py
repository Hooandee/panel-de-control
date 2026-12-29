"""Descriptor-relative access below a trusted directory."""

import os
from pathlib import Path


def open_parent(root: Path, relative: Path, *, create=False) -> int:
    """Return a caller-owned directory descriptor without following links."""
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("unsafe_path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in relative.parts[:-1]:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise
