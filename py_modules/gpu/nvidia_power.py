"""NVIDIA board power limit through nvidia-smi, with the range the card itself reports."""

import glob
import os
import shutil
import subprocess
import time

from tdp.ryzenadj import _clean_env

_FIELDS = ("uuid", "power.limit", "power.min_limit", "power.max_limit", "power.default_limit")
_TIMEOUT_S = 5
_REFRESH_S = 15.0
_NVIDIA = "0x10de"
_TOLERANCE_W = 1


def _run(args):
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=_TIMEOUT_S, env=_clean_env())
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return done.returncode, f"{done.stdout}\n{done.stderr}".strip()


def _watts(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value > 0 else None


class NvidiaPowerCap:
    name = "nvidia-smi"

    def __init__(self, root: str = "/", run=_run, resolve=shutil.which,
                 clock=time.monotonic) -> None:
        self._root = root
        self._run = run
        self._binary = resolve("nvidia-smi")
        self._address = self._find()
        self._captured_uw = None
        self._known = None
        self.reason = None if self._address else "no_nvidia_card"
        if self._address and not self._binary:
            self.reason = "tool_missing"
        self._refused = False
        self._wrote = False
        self._clock = clock
        self._asked_at = float("-inf")

    def _find(self):
        cards = []
        for device in glob.glob(os.path.join(self._root, "sys/class/drm/card*/device")):
            if not os.path.basename(os.path.dirname(device))[4:].isdigit():
                continue
            try:
                with open(os.path.join(device, "vendor")) as handle:
                    if handle.read().strip() == _NVIDIA:
                        cards.append(os.path.basename(os.path.realpath(device)))
            except OSError:
                continue
        return cards[0] if len(set(cards)) == 1 else None

    def asleep(self) -> bool:
        path = os.path.join(self._root, "sys/bus/pci/devices", self._address or "", "power/runtime_status")
        try:
            with open(path) as handle:
                return handle.read().strip() in ("suspended", "suspending")
        except OSError:
            return False

    @property
    def identity(self) -> str:
        return f"{self.name}:{self._address}"

    @property
    def present(self) -> bool:
        return self._address is not None

    def _reading(self):
        """The last answer, refreshed now and then. A sleeping card is not woken to ask."""
        if (self._binary and self._address and not self._refused
                and self._clock() - self._asked_at >= _REFRESH_S and not self.asleep()):
            self._query()
        return self._known

    def _query(self):
        self._asked_at = self._clock()
        code, out = self._run([
            self._binary, "-i", self._address, f"--query-gpu={','.join(_FIELDS)}",
            "--format=csv,noheader,nounits"])
        values = [part.strip() for part in out.splitlines()[0].split(",")] if code == 0 and out else []
        if len(values) != len(_FIELDS):
            return None
        reading = dict(zip(("uuid", "current", "min", "max", "default"),
                           (values[0], *(_watts(value) for value in values[1:]))))
        if None in (reading["current"], reading["min"], reading["max"]):
            # Laptop cards publish a range but no limit: their driver keeps it to itself.
            self.reason = "driver_refuses"
            return None
        self._known, self.reason = reading, None
        return reading

    @property
    def supported(self) -> bool:
        return self._reading() is not None and not self._refused

    def state(self) -> dict:
        reading = self._known if self.supported else None
        if reading is None or not self.supported:
            if self._known is None and self._binary and self.asleep():
                self.reason = "asleep"
            return {"supported": False, "current_w": None, "min_w": None, "max_w": None, "default_w": None}
        default = reading["default"]
        return {
            "supported": True,
            "current_w": round(reading["current"]),
            # Inward, so both ends of the slider are values the card takes.
            "min_w": -int(-reading["min"] // 1),
            "max_w": int(reading["max"]),
            "default_w": None if default is None else round(default),
        }

    def capture(self):
        reading = self._query() if self.supported else None
        return None if reading is None else round(reading["current"] * 1_000_000)

    def _apply(self, watts: float) -> tuple[bool, float | None, str]:
        code, out = self._run([self._binary, "-i", self._address, "-pl", f"{watts:g}"])
        reading = self._query()
        current = reading["current"] if reading else None
        # It exits 0 even when the driver refuses, so its words and the readback decide.
        if "not supported" in out.lower():
            self._refused, self.reason = True, "driver_refuses"
            return False, current, "NVIDIA driver refuses power limits on this card"
        ok = code == 0 and current is not None and abs(current - watts) <= _TOLERANCE_W
        return ok, current, "applied" if ok else "power limit readback mismatch"

    def set_watts(self, watts: int) -> dict:
        state = self.state()
        if not state["supported"]:
            return {"ok": False, "requested_w": watts, "applied_w": None,
                    "detail": f"NVIDIA power limit unavailable: {self.reason}"}
        target = max(state["min_w"], min(state["max_w"], int(watts)))
        if self._captured_uw is None:
            self._captured_uw = self.capture()
        ok, current, detail = self._apply(target)
        self._wrote = self._wrote or ok
        return {"ok": ok, "requested_w": int(watts), "detail": detail,
                "applied_w": None if current is None else round(current)}

    def restore(self, target_uw=None) -> dict:
        target = target_uw if target_uw is not None else self._captured_uw
        if self._known is None and self._binary and self._address:
            self._query()
        if target is None and self._known and self._known["default"]:
            target = self._known["default"] * 1_000_000
        if self._refused and not self._wrote and target_uw is None:
            return {"ok": True, "applied_w": None, "detail": "nothing was changed"}
        if target is None or not self._known:
            return {"ok": False, "applied_w": None, "detail": "no restorable power limit"}
        ok, current, detail = self._apply(target / 1_000_000)
        if ok:
            self._captured_uw, self._wrote = None, False
        return {"ok": ok, "applied_w": None if current is None else round(current),
                "detail": "restored" if ok else detail}
