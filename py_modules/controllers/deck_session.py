"""Own the lifetime of the Deck's selective input worker outside the system bus."""

import glob
import json
import os
import select
import signal
import subprocess
import threading
import time

from controllers import deck_paddles, detect, ip_profile
from pdc_platform.user_session import find_session, session_command


def available():
    return (all(os.access("/usr/bin/" + tool, os.X_OK)
                for tool in ("dbus-run-session", "inputplumber", "bwrap", "python3"))
            and all(glob.glob(f"/usr/lib/python3.*/site-packages/{module}/__init__.py")
                    for module in ("dbus", "gi")))


def controller_present():
    paths = map(os.path.realpath, glob.glob("/sys/class/hidraw/hidraw*"))
    return any("28de:1205" in path.lower() and ":1.2/" in path for path in paths)


def manager_free() -> bool | None:
    states = detect._run(["systemctl", "is-active", "inputplumber.service", "hhd.service",
                          "hhd@*.service", "hhd_local@*.service"], timeout=0.5).splitlines()
    if not states:
        return None
    return all(state in ("inactive", "failed", "unknown") for state in states)


def valid(overrides):
    return all(
        source in deck_paddles.PADDLES and isinstance(targets, list) and len(targets) == 1
        and (targets[0] == deck_paddles.SCREENSHOT
             or isinstance(targets[0], dict) and set(targets[0]) == {"key"}
             and targets[0]["key"] in ip_profile.KEY_TARGETS)
        for source, targets in overrides.items()
    )


class PaddleSession:
    def __init__(self, on_exit):
        self.on_exit = on_exit
        self.proc = None
        self.applied = {}
        self.status = "idle"
        self.last_capture = None
        self.closed = False

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def _events(self, proc):
        for line in proc.stdout:
            if self.proc is proc:
                self.last_capture = line.strip()[:48]
        if self.proc is proc:
            self.status = "worker_exited"
            self.on_exit(proc)

    def stop(self):
        proc, self.proc = self.proc, None
        self.applied = {}
        self.status = "idle"
        if proc is None:
            return
        proc.stdin.close()  # EOF also releases the private bus if Decky dies.
        try:
            proc.wait(timeout=0.6)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.status = "stop_failed"

    def apply(self, overrides):
        if self.closed or not valid(overrides):
            return False
        free = manager_free() if overrides else True
        # A systemctl timeout can keep an unchanged worker, never start one.
        if free is not False and overrides and self.running() and self.applied == overrides:
            return True
        self.stop()
        if self.status == "stop_failed":
            return False
        if not free:
            self.status = "manager_unavailable"
            return False
        if not overrides:
            return True
        if not controller_present():
            self.status = "controller_unavailable"
            return False
        session = find_session()
        if not session or not session[0] or self.closed:
            self.status = "session_unavailable"
            return False
        cmd, env, identity = session_command(session, [
            "dbus-run-session", "--", "/usr/bin/python3", "-I", deck_paddles.__file__,
            json.dumps(overrides),
        ])
        try:
            self.proc = subprocess.Popen(
                cmd, env=env, cwd="/", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, start_new_session=True, **identity,
            )
            out = self.proc.stdout
            deadline = time.monotonic() + 4
            while not self.closed and time.monotonic() < deadline:
                if select.select([out], [], [], 0.1)[0]:
                    if out.readline().strip() != "ready" or self.closed:
                        break
                    self.applied = overrides
                    self.status = "ready"
                    threading.Thread(target=self._events, args=(self.proc,), daemon=True).start()
                    return True
        except OSError:
            pass
        self.stop()
        self.status = "startup_failed"
        return False
