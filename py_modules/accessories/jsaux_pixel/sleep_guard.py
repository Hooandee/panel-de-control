"""Hears the machine going to sleep from logind and holds the sleep until the panel is ready.

Steam only announces the suspends it starts itself, and nothing makes the machine wait for the
panel to answer. A delay inhibitor does, for at most logind's own limit (5 s by default).
"""

import json
import select
import subprocess
import threading
from collections.abc import Callable

from pdc_platform.host_env import clean_env, resolve_bin

_MONITOR = ("busctl", "monitor", "--system", "--json=short",
            "--match=type='signal',sender='org.freedesktop.login1',path='/org/freedesktop/login1',"
            "interface='org.freedesktop.login1.Manager',member='PrepareForSleep'")
_INHIBIT = ("systemd-inhibit", "--what=sleep", "--mode=delay", "--who=Panel de Control",
            "--why=Turn the front panel off before sleep")
# Ends with its stdin, so the lock never outlives Panel.
_HOLD = ("sh", "-c", "echo ready; exec cat")
_READY_TIMEOUT_S = 2.0
_RETRY_S = 30.0


def sleeping_from(line: bytes) -> bool | None:
    try:
        message = json.loads(line)
    except ValueError:
        return None
    if not isinstance(message, dict) or message.get("member") != "PrepareForSleep":
        return None
    payload = message.get("payload")
    data = payload.get("data") if isinstance(payload, dict) else None
    return data[0] if isinstance(data, list) and len(data) == 1 and isinstance(data[0], bool) else None


class SleepGuard:
    def __init__(self, *, suspend: Callable[[], object], resume: Callable[[], object], log: Callable[..., None],
                 monitor: tuple[str, ...] = _MONITOR, inhibit: tuple[str, ...] = _INHIBIT, retry_s: float = _RETRY_S):
        self._suspend, self._resume, self._log = suspend, resume, log
        self._monitor_cmd, self._inhibit_cmd, self._retry_s = monitor, inhibit, retry_s
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._monitor: subprocess.Popen | None = None
        self._inhibitor: subprocess.Popen | None = None
        self._status: str | None = None
        self._thread = threading.Thread(target=self._run, name="jsaux-pixel-sleep", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            monitor = self._monitor
        if monitor is not None:
            monitor.terminate()
        self._release()
        self._thread.join(3.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._watch()
                error = "monitor closed"
            except Exception as failure:  # the panel must keep working without this
                error = str(failure)
            self._release()
            if not self._stop.is_set():
                self._note(error)
                self._stop.wait(self._retry_s)

    def _watch(self) -> None:
        with self._lock:
            if self._stop.is_set():
                return
            monitor = self._monitor = self._spawn(self._monitor_cmd)
        try:
            self._arm()
            self._note("ready")
            for line in monitor.stdout:
                sleeping = sleeping_from(line)
                if sleeping is None:
                    continue
                try:
                    (self._suspend if sleeping else self._resume)()
                except Exception as failure:
                    self._log("ERROR", "sleep_guard_failed", sleeping=sleeping, error=repr(failure))
                finally:
                    if sleeping:
                        self._release()
                if not sleeping:
                    self._arm()
        finally:
            monitor.terminate()
            monitor.wait()
            monitor.stdout.close()
            monitor.stdin.close()

    def _arm(self) -> None:
        with self._lock:
            if self._stop.is_set() or self._inhibitor is not None:
                return
            inhibitor = self._inhibitor = self._spawn((*self._inhibit_cmd, *_HOLD))
        readable, _, _ = select.select([inhibitor.stdout], [], [], _READY_TIMEOUT_S)
        if not readable or inhibitor.stdout.readline() != b"ready\n":
            self._release()
            raise RuntimeError("no sleep inhibitor")

    def _release(self) -> None:
        with self._lock:
            inhibitor, self._inhibitor = self._inhibitor, None
        if inhibitor is None:
            return
        inhibitor.stdin.close()
        try:
            inhibitor.wait(1.0)
        except subprocess.TimeoutExpired:
            inhibitor.terminate()
            inhibitor.wait()

    def _note(self, status: str) -> None:
        if status != self._status:
            self._status = status
            self._log("INFO" if status == "ready" else "WARNING", "sleep_guard", status=status)

    @staticmethod
    def _spawn(command: tuple[str, ...]) -> subprocess.Popen:
        return subprocess.Popen([resolve_bin(command[0]), *command[1:]], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=clean_env())
