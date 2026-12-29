"""Force-closes a game Steam could not stop with TerminateApp.

Steam starts every game under its `reaper` (`reaper SteamLaunch AppId=<id> -- ...`), which is a child
subreaper: the game, Proton's wineserver and pressure-vessel stay inside its tree even when they double-fork.
A Steam packaged as a Flatpak hands the game over to the system's portal instead, outside that tree: there the
game is known by the app id Steam leaves in its environment.
Only those processes are signalled, SIGTERM first and SIGKILL after a short grace; Steam, its web helper, gamescope,
root-owned processes and Panel's own ancestry are never touched, wherever they appear.
"""

import os
import signal
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

TERM_GRACE_S = 3.0
KILL_GRACE_S = 2.0
POLL_S = 0.1
MAX_APPID = 0xFFFFFFFF

# `steam-runtime-launch-client`, as the kernel cuts it.
LAUNCH_CLIENT = "steam-runtime-l"
PROTECTED_NAMES = frozenset({
    "steam", "steamwebhelper", LAUNCH_CLIENT, "gamescope", "gamescope-wl", "gamescopereaper",
    "systemd", "plugin_loader", "pluginloader", "plasmashell", "kwin_wayland", "kwin_x11",
})


@dataclass(frozen=True)
class Process:
    pid: int
    ppid: int
    uid: int
    name: str
    state: str
    start: int
    argv: tuple[str, ...]


def normalize_appid(value: object) -> int | None:
    """Steam app ids, or a shortcut's 64-bit game id (the app id lives in its upper 32 bits)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.isdecimal() and len(value) <= 20:
        number = int(value)
    else:
        return None
    if number > MAX_APPID:
        number >>= 32
    return number if 0 < number <= MAX_APPID else None


def _read(path: str) -> bytes:
    with open(path, "rb", buffering=0) as handle:
        return handle.read()


def read_process(proc_root: str | os.PathLike[str], pid: int) -> Process | None:
    base = f"{os.fspath(proc_root)}/{pid}"
    try:
        stat = _read(f"{base}/stat").decode("utf-8", "replace")
        uid = _status_uid(f"{base}/status")
        argv = _read(f"{base}/cmdline")[: 64 * 1024]
    except OSError:
        return None
    # comm sits between the first "(" and the last ")"; it may itself contain spaces or parentheses.
    head, _, rest = stat.rpartition(")")
    fields = rest.split()
    if "(" not in head or len(fields) < 20:
        return None
    try:
        ppid = int(fields[1])
        start = int(fields[19])
    except ValueError:
        return None
    return Process(
        pid=pid,
        ppid=ppid,
        uid=uid,
        name=head.split("(", 1)[1][:32].lower(),
        state=fields[0],
        start=start,
        argv=tuple(part.decode("utf-8", "replace") for part in argv.split(b"\0") if part),
    )


def _status_uid(path: str) -> int:
    _, found, rest = (b"\n" + _read(path)).partition(b"\nUid:")
    try:
        if found:
            return int(rest.split(None, 1)[0])
    except (IndexError, ValueError):
        pass
    raise OSError("no uid")


def process_table(proc_root: str | os.PathLike[str] = "/proc") -> dict[int, Process]:
    table: dict[int, Process] = {}
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return table
    for entry in entries:
        if entry.isdecimal():
            process = read_process(proc_root, int(entry))
            if process is not None:
                table[process.pid] = process
    return table


def is_reaper_for(process: Process, appid: int) -> bool:
    if process.name != "reaper" and not (process.argv and os.path.basename(process.argv[0]) == "reaper"):
        return False
    marker = f"AppId={appid}"
    # Arguments after "--" are the game's own; only the reaper's options identify it.
    options = process.argv[: process.argv.index("--")] if "--" in process.argv else process.argv
    return marker in options


def protected_pids(table: dict[int, Process], own_pid: int) -> set[int]:
    protected = {0, 1, own_pid}
    pid = own_pid
    while pid in table and table[pid].ppid not in protected:
        pid = table[pid].ppid
        protected.add(pid)
    protected.update(process.pid for process in table.values() if process.name in PROTECTED_NAMES)
    return protected


def _subtree(
    table: dict[int, Process], roots: list[Process], owners: set[int], own_pid: int | None,
) -> list[Process]:
    protected = protected_pids(table, os.getpid() if own_pid is None else own_pid)
    children: dict[int, list[Process]] = {}
    for process in table.values():
        children.setdefault(process.ppid, []).append(process)
    tree: dict[int, Process] = {}
    pending = list(roots)
    while pending:
        process = pending.pop()
        if process.pid in tree:
            continue
        tree[process.pid] = process
        pending.extend(children.get(process.pid, ()))
    return sorted(
        (process for process in tree.values()
         if process.pid not in protected and process.uid in owners and process.uid != 0),
        key=lambda process: process.pid,
    )


def _environment_appids(proc_root: Path, pid: int) -> set[int | None]:
    try:
        entries = (proc_root / str(pid) / "environ").read_bytes()[: 256 * 1024].split(b"\0")
    except OSError:
        return set()
    return {
        normalize_appid(value.decode("ascii", "replace"))
        for name, _, value in (entry.partition(b"=") for entry in entries)
        if name in (b"SteamAppId", b"SteamGameId")
    }


def _is_launch_client(process: Process) -> bool:
    # The cut name is shared with the runtime's launcher service, which stays beside games run the usual way.
    return process.name == LAUNCH_CLIENT and bool(process.argv) \
        and os.path.basename(process.argv[0]) == "steam-runtime-launch-client"


def _handed_over(
    table: dict[int, Process], reapers: list[Process], appid: int, proc_root: str | os.PathLike[str],
) -> list[Process]:
    """The game's processes when its reaper only keeps the client that asked another service to run it."""
    def ancestors(process: Process) -> Iterator[Process]:
        seen = {process.pid}
        while (parent := table.get(process.ppid)) is not None and parent.pid not in seen:
            seen.add(parent.pid)
            yield parent
            process = parent

    kept = {process.pid for process in reapers}
    if not any(
        _is_launch_client(process) and any(parent.pid in kept for parent in ancestors(process))
        for process in table.values()
    ):
        return []
    owners = {process.uid for process in reapers}
    root = Path(proc_root)
    return [
        process for process in table.values()
        if process.uid in owners and process.pid not in kept
        and appid in _environment_appids(root, process.pid)
        and not any(parent.name == "steam" for parent in ancestors(process))
    ]


def game_tree(
    table: dict[int, Process], appid: int, own_pid: int | None = None, proc_root: str | os.PathLike[str] = "/proc",
) -> list[Process]:
    """The reaper(s) for this app id and every descendant, wherever the game runs, minus anything protected."""
    roots = [process for process in table.values() if is_reaper_for(process, appid) and process.uid != 0]
    if not roots:
        return []
    return _subtree(
        table, roots + _handed_over(table, roots, appid, proc_root), {root.uid for root in roots}, own_pid)


def _alive(proc_root: Path, process: Process) -> bool:
    current = read_process(proc_root, process.pid)
    # Same pid and start time is the same process; a zombie is already dead and cannot be signalled.
    return current is not None and current.start == process.start and current.state != "Z"


def force_close(
    appid: object,
    *,
    proc_root: str | os.PathLike[str] = "/proc",
    own_pid: int | None = None,
    kill=os.kill,
    sleep=time.sleep,
    clock=time.monotonic,
    term_grace: float = TERM_GRACE_S,
    kill_grace: float = KILL_GRACE_S,
) -> dict[str, object]:
    number = normalize_appid(appid)
    if number is None:
        return {"result": "failed", "code": "invalid_appid"}
    root = Path(proc_root)

    def find() -> list[Process]:
        return game_tree(process_table(root), number, own_pid, root)

    def signal_all(processes: list[Process], signum: int) -> None:
        for process in processes:
            if not _alive(root, process):
                continue
            try:
                kill(process.pid, signum)
            except (ProcessLookupError, PermissionError):
                continue

    def wait(processes: list[Process], grace: float) -> list[Process]:
        deadline = clock() + grace
        remaining = [process for process in processes if _alive(root, process)]
        while remaining and clock() < deadline:
            sleep(POLL_S)
            remaining = [process for process in remaining if _alive(root, process)]
        return remaining

    tree = find()
    if not tree:
        return {"result": "not_found", "appid": number}
    signal_all(tree, signal.SIGTERM)
    remaining = wait(tree, term_grace)
    # Anything the game spawned while shutting down goes too: still under the reaper, or, if the reaper
    # already exited, under a survivor of the original tree.
    table = process_table(root)
    survivors = [table[process.pid] for process in remaining if table.get(process.pid, process).start == process.start and process.pid in table]
    owners = {process.uid for process in tree}
    known = {process.pid for process in remaining}
    for process in find() + _subtree(table, survivors, owners, own_pid):
        if process.pid not in known:
            known.add(process.pid)
            remaining.append(process)
    if not remaining:
        return {"result": "terminated", "appid": number, "processes": len(tree)}
    signal_all(remaining, signal.SIGKILL)
    left = wait(remaining, kill_grace)
    if left:
        return {
            "result": "failed",
            "appid": number,
            "processes": len(tree),
            "remaining": [process.name for process in left][:8],
        }
    return {"result": "killed", "appid": number, "processes": len(tree), "killed": len(remaining)}
