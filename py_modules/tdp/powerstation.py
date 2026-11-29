"""Read-only detection of PowerStation's TDP manager."""

import re
import subprocess
import time

from controllers.detect import _run
from pdc_platform.host_env import clean_env, resolve_bin

_UNIT = "powerstation.service"
_SERVICE = "org.shadowblip.PowerStation"
_TDP_INTERFACE = "org.shadowblip.GPU.Card.TDP"
_CARD_PATH = re.compile(r"/org/shadowblip/Performance/GPU/Card\d+$")


def _card_paths(tree: str) -> list[str]:
    paths = []
    for line in tree.splitlines():
        match = re.search(r"(/[^\s]+)", line)
        if match and _CARD_PATH.fullmatch(match.group(1)):
            paths.append(match.group(1))
    return paths


def probe(run=_run) -> bool:
    if run(["systemctl", "is-active", _UNIT]) != "active":
        return False
    tree = run(["busctl", "--system", "tree", _SERVICE])
    for path in _card_paths(tree):
        interface = run(
            ["busctl", "--system", "introspect", _SERVICE, path, _TDP_INTERFACE]
        )
        if interface:
            return True
    return False


class Detector:
    def __init__(self, run=_run, clock=time.monotonic, cache_seconds=15):
        self._run = run
        self._clock = clock
        self._cache_seconds = float(cache_seconds)
        self._checked_at = None
        self._active = False

    def capped_managers_clear(self, read_hhd_state) -> bool:
        """Query both managers together, including HHD instances started after Panel."""
        try:
            result = subprocess.run(
                [resolve_bin("systemctl"), "list-units", "--all", "--plain", "--no-pager",
                 "--no-legend", "--full", _UNIT, "hhd.service", "hhd@*.service", "hhd_local@*.service"],
                capture_output=True, text=True, check=True, timeout=1, env=clean_env(),
            )
        except (OSError, subprocess.SubprocessError):
            return False
        hhd_active = powerstation_active = False
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) < 4:
                return False
            unit, _, state = fields[:3]
            if state in {"inactive", "failed"}:
                continue
            if state != "active":
                return False
            if unit == _UNIT:
                powerstation_active = True
            else:
                hhd_active = True
        if hhd_active:
            try:
                enabled = read_hhd_state()["hhd"]["settings"]["tdp_enable"]
            except (KeyError, TypeError):
                return False
            if enabled is not False:
                return False
        return not powerstation_active or self._active_tdp_interface() is False

    def _active_tdp_interface(self) -> bool | None:
        paths = _card_paths(self._run(["busctl", "--system", "tree", _SERVICE]))
        if not paths:
            return None
        for path in paths:
            interfaces = self._run(["busctl", "--system", "introspect", _SERVICE, path])
            if not interfaces:
                return None
            if any(row.split()[:2] == [_TDP_INTERFACE, "interface"] for row in interfaces.splitlines()):
                return True
        return False

    def tdp_active(self) -> bool:
        now = self._clock()
        if (
            self._checked_at is not None
            and now - self._checked_at < self._cache_seconds
        ):
            return self._active
        self._active = probe(self._run)
        self._checked_at = now
        return self._active
