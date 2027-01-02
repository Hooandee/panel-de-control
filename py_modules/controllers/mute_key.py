"""Steam's game mode answers the volume keys but ignores mute, so a button set to it did nothing."""

import glob
import os
from pathlib import Path
import subprocess

from controllers.detect import clean_env, resolve_bin
from input_shortcut import Chord, ShortcutWatch, _open_keyboard
from pdc_platform.user_session import find_session, session_command

TARGET = "KeyMute"
_KEY_MUTE = 113
_REMAP_KEYBOARD = "InputPlumber Keyboard"


def wanted(overrides) -> bool:
    return any(target.get("key") == TARGET for targets in (overrides or {}).values()
               for target in targets if isinstance(target, dict))


def _loginctl(*args) -> str:
    try:
        return subprocess.run([resolve_bin("loginctl"), *args], env=clean_env(), capture_output=True,
                              text=True, timeout=3, check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def in_game_mode(uid: int, runtime: str) -> bool:
    """Desktops mute by themselves, also with a game in a nested gamescope."""
    if not os.path.exists(os.path.join(runtime, "gamescope-0")):
        return False
    session = _loginctl("show-user", str(uid), "-p", "Display", "--value")
    shown = _loginctl("show-session", session, "-p", "Type", "-p", "Desktop") if session else ""
    told = dict(line.split("=", 1) for line in shown.splitlines() if "=" in line)
    if told.get("Desktop"):
        return "gamescope" in told["Desktop"].lower()
    return told.get("Type") != "x11" and all(
        path.endswith(".lock") for path in glob.glob(os.path.join(runtime, "wayland-*")))


def toggle_mute(stop) -> None:
    session = find_session()
    if not session or not in_game_mode(session[0], session[1]):
        return
    cmd, env, identity = session_command(session, ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
    if stop.is_set():
        return  # the button was given another use while the session was looked up
    try:
        subprocess.run(cmd, env=env, cwd="/", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=3, check=False, **identity)
    except (OSError, subprocess.TimeoutExpired):
        pass


class _MuteChord(Chord):
    """Mute has no combinations: another button held as Shift or Ctrl does not stop it."""

    def __init__(self):
        self.mods, self.key = [], _KEY_MUTE
        self.down = set()
        self.dropped = False

    def feed(self, code, value):
        return code == self.key and value == 1


class MuteKey(ShortcutWatch):
    """Listens only to the keyboard the remap types on, and only while a button is set to mute."""

    def __init__(self, notify=None):
        super().__init__("Mute", notify or (lambda: toggle_mute(self.stop)))

    def _devices(self):
        for node in glob.glob("/sys/class/input/event*"):
            try:
                name = Path(node, "device/name").read_text().strip()
            except OSError:
                continue
            if name == _REMAP_KEYBOARD:
                yield Path("/dev/input", os.path.basename(node)), None

    def _open(self, path, layout):
        chord = _MuteChord()
        return _open_keyboard(path, chord), chord
