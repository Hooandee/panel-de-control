"""Run commands inside the logged-in desktop/game session from the root plugin backend."""

import os
import pwd
import re
from pathlib import Path
from typing import Callable, NamedTuple

from controllers.detect import clean_env, resolve_bin
from device_tree import host_binary


class UserSession(NamedTuple):
    uid: int
    runtime: str
    user: str


def x11_displays() -> list[str]:
    """Local X servers in numeric order, bounded for Gamescope probes."""
    try:
        sockets = os.listdir("/tmp/.X11-unix")
    except OSError:
        return []
    numbers = sorted(int(name[1:]) for name in sockets if re.fullmatch(r"X[0-9]{1,3}", name))
    return [f":{number}" for number in numbers[:4]]


def session_for_uid(uid: int) -> UserSession | None:
    try:
        return UserSession(uid, f"/run/user/{uid}", pwd.getpwuid(uid).pw_name)
    except KeyError:
        return None


def spawn_args(
    session: UserSession,
    argv: list[str],
    resolve: Callable[[str], str] = resolve_bin,
) -> tuple[list[str], dict, dict]:
    """(command, env, subprocess identity kwargs) to run argv as the session's user."""
    uid, runtime, user = session
    env = clean_env()
    env["XDG_RUNTIME_DIR"] = runtime
    env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    identity = {}
    if os.geteuid() == 0:
        # Not runuser: it opens a PAM login session per call (logind scope, lastlog2
        # write), and at watcher cadence that churn can take systemd down.
        try:
            account = pwd.getpwuid(uid)
            gid, home, shell = account.pw_gid, account.pw_dir, account.pw_shell
        except KeyError:
            gid, home, shell = uid, None, None
        try:
            groups = os.getgrouplist(user, gid)
        except OSError:
            groups = [gid]
        identity = {"user": uid, "group": gid, "extra_groups": groups}
        env["USER"] = env["LOGNAME"] = user
        if home:
            env["HOME"] = home
        if shell:
            env["SHELL"] = shell
    return [host_binary(resolve(argv[0])), *argv[1:]], env, identity


def spawn_for_home(home, argv: list[str]) -> tuple[list[str], dict] | None:
    """(command, subprocess kwargs) to run argv as the user who owns `home`; None when root finds no session for them."""
    if os.geteuid() != 0:
        return argv, {"env": {**clean_env(), "HOME": str(home)}}
    session = session_for_uid(Path(home).stat().st_uid)
    if session is None:
        return None
    command, env, identity = spawn_args(session, argv)
    return command, {"env": env, **identity}
