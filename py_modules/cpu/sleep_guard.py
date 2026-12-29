"""Enables SMT, brings every CPU core online and lifts Panel's boost-off right before the system sleeps.

Sleeping with cores switched off can freeze the machine on resume, and with boost off
the kernel keeps the CPU at its base clock even once boost is back. A runtime systemd
unit ordered before sleep.target runs even when the plugin is busy or stuck, and /run
is gone after a reboot.
"""
from __future__ import annotations

import os
import subprocess

from pdc_platform.host_env import clean_env, resolve_bin

UNIT_NAME = "panel-de-control-sleep-cores.service"
_TIMEOUT_S = 10

# systemd expands $VAR in ExecStart: $$ passes a literal dollar to the shell.
_UNIT_HEAD = """[Unit]
Description=Panel de Control: CPU threads online before sleep
Before=sleep.target

[Service]
Type=oneshot
TimeoutStartSec=10
ExecStart=-/bin/sh -c '[ ! -e /run/panel-de-control-boost-off ] || echo 1 > /sys/devices/system/cpu/cpufreq/boost'
"""

UNIT_TEXT = _UNIT_HEAD + """ExecStart=/bin/sh -c 'rc=0; s=/sys/devices/system/cpu/smt/control; \
if [ "$$(cat "$$s" 2>/dev/null)" = off ]; then \
  echo on > "$$s" || rc=1; \
  [ "$$(cat "$$s" 2>/dev/null)" = on ] || rc=1; \
fi; \
for f in /sys/devices/system/cpu/cpu[0-9]*/online; do \
  if [ "$$(cat "$$f" 2>/dev/null)" = 0 ]; then echo 1 > "$$f" || rc=1; fi; \
done; \
read -r smt 2>/dev/null < /sys/devices/system/cpu/smt/active || smt=unknown; \
case "$$smt" in 0|1) ;; *) smt=unknown ;; esac; \
echo "pdc-sleep-cores rc=$$rc smt_active=$$smt"; exit "$$rc"'
"""


def _run_systemctl(*args: str) -> bool:
    try:
        result = subprocess.run(
            [resolve_bin("systemctl"), *args],
            check=False, capture_output=True, text=True,
            timeout=_TIMEOUT_S, env=clean_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _loaded_command():
    try:
        result = subprocess.run(
            [resolve_bin("systemctl"), "show", UNIT_NAME, "-p", "LoadState", "-p", "ExecStart"],
            check=False, capture_output=True, text=True, timeout=_TIMEOUT_S, env=clean_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if fields.get("LoadState") == "not-found":
        return ""
    if result.returncode == 0 and fields.get("LoadState") == "loaded":
        return fields.get("ExecStart")
    return None


class SleepCoreGuard:
    def __init__(self, root: str = "/", systemctl=_run_systemctl, *, gpd_win5=False, loaded_command=_loaded_command):
        self._dir = os.path.join(root, "run/systemd/system")
        self._unit = os.path.join(self._dir, UNIT_NAME)
        self._link = os.path.join(self._dir, "sleep.target.wants", UNIT_NAME)
        self._boost_off = os.path.join(root, "run/panel-de-control-boost-off")
        self._systemctl = systemctl
        self._gpd_win5 = gpd_win5
        self._loaded_command = loaded_command
        self._unit_text = UNIT_TEXT
        if gpd_win5:
            script = os.path.join(os.path.dirname(os.path.realpath(__file__)), "gpd_sleep.py")
            quoted = script.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
            self._unit_text = _UNIT_HEAD + f'ExecStart=/usr/bin/python3 -I "{quoted}"\n'
        self._loaded = False
        self.last_error: str | None = None

    @property
    def installed(self) -> bool:
        try:
            with open(self._unit) as f:
                current = f.read()
        except OSError:
            return False
        return current == self._unit_text and os.path.islink(self._link)

    @property
    def ready(self) -> bool:
        """Installed and loaded by a daemon-reload from this process."""
        return self._loaded and self.installed

    def mark_boost_off(self, off: bool) -> None:
        """Whether Panel is the one keeping boost off: another tool's choice is left as it is."""
        try:
            if off:
                with open(self._boost_off, "w"):
                    pass
            elif os.path.lexists(self._boost_off):
                os.unlink(self._boost_off)
        except OSError as error:
            self.last_error = f"boost_mark:{type(error).__name__}"

    def ensure(self) -> bool:
        """Idempotent: writes the unit when missing and reloads systemd until a reload
        succeeds, so a failed reload is retried on the next call."""
        if self.ready:
            return True
        if self._gpd_win5:
            command = self._loaded_command()
            if command is None:
                self.last_error = "loaded_unit_unknown"
                return False
            # Disable removes the sleep.target dependency and --now stops a
            # running legacy oneshot before the replacement becomes eligible.
            if command and "gpd_sleep.py" not in command:
                if not self._systemctl("disable", "--runtime", "--now", UNIT_NAME):
                    self.last_error = "legacy_guard_disable_failed"
                    return False
        if not self.installed and not self._write():
            return False
        if not self._systemctl("daemon-reload"):
            self.last_error = "daemon_reload_failed"
            return False
        if self._gpd_win5 and "gpd_sleep.py" not in (self._loaded_command() or ""):
            self.last_error = "scoped_guard_not_loaded"
            return False
        self._loaded = True
        self.last_error = None
        return True

    def _write(self) -> bool:
        try:
            os.makedirs(os.path.dirname(self._link), exist_ok=True)
            tmp = f"{self._unit}.tmp"
            with open(tmp, "w") as f:
                f.write(self._unit_text)
            os.replace(tmp, self._unit)
            if os.path.lexists(self._link):
                os.unlink(self._link)
            os.symlink(os.path.join("..", UNIT_NAME), self._link)
        except OSError as error:
            self.last_error = f"write:{type(error).__name__}"
            return False
        return True

    def remove(self, reload: bool = True, *, force_reload: bool = False) -> bool:
        """Remove the runtime unit. Force a reload to clear a cached unit whose files
        were already removed during unload."""
        present = False
        self._loaded = False
        self.mark_boost_off(False)
        for path in (self._link, self._unit):
            try:
                os.unlink(path)
                present = True
            except FileNotFoundError:
                pass
            except OSError as error:
                self.last_error = f"remove:{type(error).__name__}"
                return False
        if reload and (present or force_reload) and not self._systemctl("daemon-reload"):
            self.last_error = "daemon_reload_failed"
            return False
        self.last_error = None
        return True

    def diagnostics(self) -> dict:
        return {"installed": self.installed, "loaded": self._loaded, "last_error": self.last_error}
