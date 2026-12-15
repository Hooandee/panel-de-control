"""The vendor's companion app runs as a systemd user unit; while it is active it owns the device."""

import pwd
import subprocess
import time
from collections.abc import Callable

from controllers.detect import clean_env

RECHECK_S = 60.0


def uid_of(user: str) -> int:
    try:
        return pwd.getpwnam(user).pw_uid
    except KeyError:
        return 1000


def run(argv: list[str], env: dict) -> int:
    try:
        return subprocess.run(argv, env=env, timeout=15, capture_output=True).returncode
    except (OSError, subprocess.TimeoutExpired):
        return -1


class OfficialApp:
    def __init__(self, unit: str, *, user: str, uid: int, run: Callable[[list[str], dict], int],
                 monotonic: Callable[[], float] = time.monotonic):
        self._unit, self._user, self._uid = unit, user, uid
        self._run, self._monotonic = run, monotonic
        self._cached: tuple[float, bool] | None = None

    def _systemctl(self, *args: str) -> int:
        env = {**clean_env(), "XDG_RUNTIME_DIR": f"/run/user/{self._uid}",
               "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{self._uid}/bus"}
        return self._run(["runuser", "-u", self._user, "--", "systemctl", "--user", *args], env)

    def active(self) -> bool:
        now = self._monotonic()
        if self._cached is None or now - self._cached[0] >= RECHECK_S:
            self._cached = (now, self._systemctl("is-active", self._unit) == 0)
        return self._cached[1]

    def pause(self) -> int:
        """Stop and disable the unit; returns systemctl's exit code."""
        code = self._systemctl("disable", "--now", self._unit)
        if code == 0:
            self._cached = (self._monotonic(), False)
        return code
