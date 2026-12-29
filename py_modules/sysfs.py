"""Shared sysfs read/write helpers. Never raise — a missing/unreadable attribute
returns None (honest 'unknown'), a failed write returns False.

Consolidation target: fans/hwmon.py, fans/control.py and power/reader.py still
carry their own private copies of these (pre-existing backlog); new code should
import from here, and those can migrate incrementally."""
import errno
import os

import journal


def read_str(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def read_int(path):
    v = read_str(path)
    if v is None:
        return None
    try:
        return int(v)
    except ValueError:
        return None


def write_str(path, value) -> bool:
    try:
        with open(path, "w") as f:
            f.write(str(value))
        return True
    except OSError as error:
        journal.write_failed(path, value, error)
        return False


def can_write(path) -> bool:
    """Open for writing without writing: a sandbox that fakes root answers os.access with
    yes for nodes the kernel then refuses."""
    try:
        os.close(os.open(path, os.O_WRONLY))
        return True
    except OSError as error:
        return error.errno in (errno.EBUSY, errno.EAGAIN)  # taken for a moment, not refused
