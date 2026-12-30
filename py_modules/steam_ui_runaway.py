"""Restarts Steam's interface when it runs away while a game is still counted as open.

Reports show the same end on several devices: the game's window is gone, Steam keeps the game as running, and
steamwebhelper jumps from 2 % to over 200 % of a core with its memory growing without a pause until the player
has to cut the power. Steam brings its interface back by itself when that process ends, and the game, which
hangs from Steam and not from its interface, stays open.
"""
from __future__ import annotations

import glob
import os
import re
import signal
import subprocess
import time

from pdc_platform.user_session import find_session, session_command
from user_session import x11_displays

MIN_CPU_PCT = 200.0
# (seconds without a pause, MB grown, MB/s it keeps up without its largest step): a slow climb needs longer to tell
# it from a heavy page, and one jump in memory is a page loading.
LIMITS = ((20.0, 600, 8.0), (50.0, 400, 4.0))
# With the game still on screen, or no way to tell, a heavy page in Steam's browser can climb slowly too: only the reported pace counts.
WINDOWED_MB_PER_S = 30.0
# Two samples further apart than this do not prove what happened in between (a suspend, a stalled disk).
MAX_GAP_S = 25.0
COOLDOWN_S = 600.0
MAX_RESTARTS = 3
TERM_GRACE_S = 5.0
NAME = "steamwebhelper"
STEAM_APP = "769"


def game_has_window() -> bool | None:
    """Whether gamescope has anything but Steam to show. None when it can't be asked."""
    session = find_session()
    for display in x11_displays() or [":0"]:
        cmd, env, identity = session_command(session, ["xprop", "-display", display, "-root", "GAMESCOPE_FOCUSABLE_APPS"])
        if not cmd:
            return None
        try:
            out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=2, **identity).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        apps = re.search(r"^GAMESCOPE_FOCUSABLE_APPS\(CARDINAL\) = ([\d, ]*)$", out, re.M)
        if apps:
            return bool(set(re.findall(r"\d+", apps[1])) - {STEAM_APP, "0"})
    return None


def _keeps_climbing(run: list[tuple[float, int, float]], pace: float) -> bool:
    steps = [(after[1] - before[1], after[0] - before[0]) for before, after in zip(run, run[1:])]
    steps.remove(max(steps))
    return sum(grown for grown, _ in steps) >= pace * sum(span for _, span in steps) > 0


class RunawayDetector:
    def __init__(self, game_has_window=lambda: None, main_process=lambda: _main_process("/")) -> None:
        self._game_has_window = game_has_window
        self._main_process = main_process
        self._subject: tuple | None = None
        self._run: list[tuple[float, int, float]] = []
        self._last_restart: float | None = None
        self._restarts = 0

    def observe(self, sample: dict) -> dict | None:
        now = sample.get("t")
        rss = ((sample.get("proc") or {}).get(NAME) or {}).get("rss_mb")
        cpu = ((sample.get("process_cpu") or {}).get("known_cpu_pct") or {}).get(NAME)
        game = (sample.get("ctx") or {}).get("game")
        if now is None or rss is None or cpu is None or not game or cpu < MIN_CPU_PCT:
            self._run = []
            return None
        subject = game, self._main_process()
        if subject != self._subject:
            self._subject, self._run = subject, []
        if self._run and (rss < self._run[-1][1] or not 0 < now - self._run[-1][0] <= MAX_GAP_S):
            self._run = []
        # Only the latest stretch counts: a video drips a little memory for as long as it plays.
        while len(self._run) > 1 and now - self._run[1][0] >= LIMITS[-1][0]:
            self._run.pop(0)
        self._run.append((now, rss, cpu))
        first = self._run[0]
        if not any(now - first[0] >= span and rss - first[1] >= growth and _keeps_climbing(self._run, pace)
                   for span, growth, pace in LIMITS):
            return None
        window = self._game_has_window()
        grown, span = rss - first[1], now - first[0]
        if window is not False and (grown < LIMITS[0][1] or grown / span < WINDOWED_MB_PER_S):
            return None
        self._run = []
        if self._restarts >= MAX_RESTARTS or (
            self._last_restart is not None and now - self._last_restart < COOLDOWN_S
        ):
            return None
        self._restarts += 1
        self._last_restart = now
        return {"span_s": round(now - first[0], 1), "rss_from_mb": first[1], "rss_to_mb": rss, "cpu_pct": cpu, "game_window": window,
                "process": subject[1], "top_cpu": (sample.get("process_cpu") or {}).get("top_cpu")}


def _main_process(root: str) -> tuple[int, str] | None:
    """The interface's own process: its children carry a Chromium --type."""
    for entry in glob.glob(os.path.join(root, "proc/[0-9]*")):
        try:
            with open(os.path.join(entry, "comm"), encoding="utf-8") as handle:
                if handle.read().strip() != NAME:
                    continue
            with open(os.path.join(entry, "cmdline"), "rb") as handle:
                if b"--type=" in handle.read():
                    continue
            return int(os.path.basename(entry)), _born(entry)
        except (OSError, ValueError, IndexError):
            continue
    return None


def _born(entry: str) -> str:
    with open(os.path.join(entry, "stat"), encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    return text[text.rindex(")") + 2:].split()[19]


def _pidfd(pid: int) -> int | None:
    """A reference that never reaches a later process with the same number. None where Python or the kernel lack it."""
    try:
        return os.pidfd_open(pid)
    except ProcessLookupError:
        raise
    except (AttributeError, OSError):
        return None


def restart_interface(process: tuple[int, str] | None, root: str = "/", *, sleep=time.sleep) -> str:
    """`process`: the one seen running away. The one Steam has started since is left alone."""
    if process is None:
        return "not_found"
    if _main_process(root) != process:
        return "replaced"
    pid, born = process
    entry = os.path.join(root, "proc", str(pid))

    def alive() -> bool:
        try:
            return _born(entry) == born
        except (OSError, ValueError, IndexError):
            return False

    def send(sig: int) -> None:
        # Also right after opening the pidfd: the number could have changed hands since it was read.
        if not alive():
            raise ProcessLookupError
        if pidfd is None:
            os.kill(pid, sig)
        else:
            signal.pidfd_send_signal(pidfd, sig)

    pidfd = None
    try:
        pidfd = _pidfd(pid)
        send(signal.SIGTERM)
        for _ in range(int(TERM_GRACE_S * 2)):
            if not alive():
                return "ended"
            sleep(0.5)
        send(signal.SIGKILL)
        return "killed"
    except ProcessLookupError:
        return "ended"
    except OSError as error:
        return f"failed:{type(error).__name__}"
    finally:
        if pidfd is not None:
            os.close(pidfd)
