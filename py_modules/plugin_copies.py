"""Overlapping installs make Decky load Panel again before it has stopped the previous process, and it
then keeps no handle to that one: it lives on, writing the same hardware, until the next restart."""
import os
import signal
import time

_POLL_S = 0.25


def _identity(proc: str, pid) -> tuple[bytes, bytes, int, int]:
    with open(os.path.join(proc, str(pid), "cmdline"), "rb") as handle:
        title = handle.read().strip(b"\0 ")
    with open(os.path.join(proc, str(pid), "stat"), "rb") as handle:
        fields = handle.read().rpartition(b")")[2].split()
    return title, fields[0], int(fields[1]), int(fields[19])


def _others(proc: str, own_pid: int):
    try:
        title, _state, parent, started = _identity(proc, own_pid)
        pids = [int(name) for name in os.listdir(proc) if name.isdigit()]
    except (OSError, ValueError, IndexError):
        return
    if not title.endswith(b"/main.py)"):
        return
    for pid in pids:
        try:
            other_title, state, other_parent, other_started = _identity(proc, pid)
        except (OSError, ValueError, IndexError):
            continue
        if pid != own_pid and other_title == title and (other_started, pid) < (started, own_pid):
            yield pid, state, other_parent == parent, other_started


def older_copies(proc: str = "/proc", own_pid: int | None = None) -> dict[int, int]:
    """Running copies of ours that this same Decky started before us, as pid -> start time."""
    return {
        pid: started
        for pid, state, same_parent, started in _others(proc, own_pid or os.getpid())
        if same_parent and state not in (b"T", b"Z", b"X")
    }


def frozen_leftovers(proc: str = "/proc", own_pid: int | None = None) -> list[int]:
    """Copies frozen under a Decky that has since restarted, so nobody reads their socket."""
    return [
        pid for pid, state, same_parent, _started in _others(proc, own_pid or os.getpid())
        if not same_parent and state == b"T"
    ]


def holds_file_lock(pid: int, path: str = "/proc/locks") -> bool:
    try:
        with open(path, encoding="ascii", errors="replace") as handle:
            return any(line.split()[4:5] == [str(pid)] for line in handle)
    except OSError:
        return False


def freeze_older_copies(
    grace_s: float = 6.0, lock_s: float = 5.0,
    find=older_copies, leftovers=frozen_leftovers, locked=holds_file_lock, kill=os.kill, sleep=time.sleep,
) -> dict[int, str]:
    """Only for the copy Decky routes calls to. One that is already unloading gets time to finish.

    The lost copy is frozen, not stopped: Decky 3 and 4 still read its socket, and when that
    closes the loader spins on it forever and every plugin stops answering."""
    outcome: dict[int, str] = {}
    for pid in leftovers():
        try:
            kill(pid, signal.SIGKILL)
            outcome[pid] = "removed"
        except OSError:
            continue
    first = find()
    if not first:
        return outcome
    for _ in range(int(grace_s / _POLL_S)):
        sleep(_POLL_S)
        if not find():
            return outcome
    now = find()
    for pid in [pid for pid, started in first.items() if now.get(pid) == started]:
        try:
            kill(pid, signal.SIGSTOP)
            # Frozen inside a theme operation it would keep our own operations locked out.
            for _ in range(int(lock_s / _POLL_S)):
                if not locked(pid):
                    break
                kill(pid, signal.SIGCONT)
                sleep(_POLL_S)
                kill(pid, signal.SIGSTOP)
            outcome[pid] = "frozen_with_lock" if locked(pid) else "frozen"
        except ProcessLookupError:
            continue
        except OSError:
            outcome[pid] = "failed"
    return outcome
