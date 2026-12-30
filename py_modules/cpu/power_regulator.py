"""Average CPU package power held by moving the maximum clock, for CPUs whose own power
limit cannot be written. The counter it follows is the CPU's, so the watts are measured."""

import contextlib
import glob
import os
import subprocess
import threading
import time

from power.rapl import RaplPackagePower
from sysfs import can_write, read_int, read_str, write_str
from tdp.backend import TDPBackend
from tdp.ryzenadj import _clean_env
from tdp.types import TdpLimits, TdpResult

_CPUFREQ = "sys/devices/system/cpu/cpufreq"
_TICK_S = 1.0
_FLOOR_FRACTION = 0.25
# Power grows faster than the clock, so the clock moves less than the power has to.
_EXPONENT = 0.4
_LOW_BAND = 0.93
_AIM = 0.97  # inside the band, so it settles under the request and not just above it
_RISE_STEP = 1.05
_FALL_STEP = 0.7
_WRITE_STEP = 0.01
_BLIND_TICKS = 5
_CONFIRM_TRIES, _CONFIRM_GAP_S = 20, 0.05
# Highest stock package power of each desktop family. Processors with graphics inside need less.
_TOP_W = {
    **{("23", model): 142 for model in ("1", "8", "113")},
    ("25", "33"): 142,
    ("25", "97"): 230,
    ("26", "68"): 230,
}
_OTHER_TOP_W, _INTEL_TOP_W = 90, 253

# Outlives a killed Panel: its input closes with the process and it writes the clocks back.
# Stopping Decky signals every process of the service, so those signals are ignored.
_WATCHDOG = 'trap "" TERM INT HUP; cat >/dev/null; while [ "$#" -gt 1 ]; do echo "$2" >"$1"; shift 2; done'


def _spawn_watchdog(pairs):
    argv = ["/bin/sh", "-c", _WATCHDOG, "pdc-cpu-clock"]
    for path, value in pairs:
        argv += [path, str(value)]
    return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True, env=_clean_env())


def _socket_top_w(root) -> int:
    fields = {}
    for line in (read_str(os.path.join(root, "proc/cpuinfo")) or "").splitlines():
        key, _, value = line.partition(":")
        fields.setdefault(key.strip(), value.strip())
    chip = (fields.get("cpu family"), fields.get("model"))
    if fields.get("vendor_id") == "GenuineIntel":
        return _INTEL_TOP_W
    return _TOP_W.get(chip, _OTHER_TOP_W)


class CpuPowerRegulator(TDPBackend):
    name = "cpu-regulator"
    averaged = True
    auto_tdp_supported = False
    supports_levels = False
    blocks_fallback = False

    def __init__(self, root: str = "/", top_w: int | None = None, meter=None,
                 watchdog=_spawn_watchdog, threaded: bool = True, sleep=time.sleep) -> None:
        self._root = root
        self._meter = meter or RaplPackagePower(root)
        self._spawn = watchdog
        self._threaded = threaded
        self._sleep = sleep
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._thread = None
        self._guard = None
        self._base = {}
        self._left_behind = None
        self._cap = None
        self._target = None
        self._blind = 0
        self.watts = None
        self.status = "idle"
        self._top = top_w or _socket_top_w(root)
        domain = self._meter._find_domain() if hasattr(self._meter, "_find_domain") else None
        self.supported = bool(self._paths()) and (
            meter is not None or domain is not None and read_int(os.path.join(domain, "energy_uj")) is not None)

    def _paths(self) -> list:
        paths = sorted(glob.glob(os.path.join(self._root, _CPUFREQ, "policy*")))
        return paths if paths and all(can_write(self._node(path)) for path in paths) else []

    @staticmethod
    def _node(path):
        return os.path.join(path, "scaling_max_freq")

    @staticmethod
    def _hardware(path):
        return read_int(os.path.join(path, "cpuinfo_max_freq")) or 0

    # The clock each policy had, or None when it was simply the hardware's top: the top itself
    # moves when boost is switched, and has to be asked again on the way back.
    def _capture(self) -> dict | None:
        base = {}
        for path in self._paths():
            current, top = read_int(self._node(path)), self._hardware(path)
            if current is None or not top:
                return None
            base[os.path.basename(path)] = None if current >= top else current
        return base or None

    def _own(self, path):
        top = self._hardware(path)
        value = self._base.get(os.path.basename(path))
        return top if value is None else min(value, top)

    @property
    def active(self) -> bool:
        return self._target is not None

    def get_limits(self) -> TdpLimits:
        return TdpLimits(15 if self._top > 30 else 6, self._top, self._top, self._top)

    def read_applied(self) -> int | None:
        return self._target

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        target = self.get_limits().clamp(watts)
        if not self.supported:
            return TdpResult(target, None, False, "CPU power is not measurable here")
        with self._lock:
            if not self.active:
                base = self._left_behind or self._capture()
                if base is None:
                    return TdpResult(target, None, False, "CPU clock unreadable")
                self._left_behind = None
                self._base = base
                self._cap = None
                self._blind = 0
                self.status = "holding"
                if not self._arm():
                    self.status = "idle"
                    return TdpResult(target, None, False, "CPU clock watchdog unavailable")
            self._target = target
        self._start()
        return TdpResult(target, target, True, "")

    def adopt(self, captured) -> None:
        """The clocks written down by a Panel that was killed. The ones read now are its cap."""
        tops = {os.path.basename(path): self._hardware(path) for path in self._paths()}
        self._left_behind = {
            name: None if value >= tops.get(name, 0) else value
            for name, value in (captured or {}).items() if isinstance(value, int)} or None

    def capture_limit_uw(self) -> dict | None:
        with self._lock:
            base = self._base if self.active else self._capture()
            if not base:
                return None
            tops = {os.path.basename(path): self._hardware(path) for path in self._paths()}
            return {name: value or tops[name] for name, value in base.items() if name in tops}

    def restore_limit_uw(self, captured: dict) -> bool:
        with self._lock:
            if not self.active:
                self.adopt(captured)
                self._base, self._left_behind = self._left_behind or {}, None
            ok = self._release()
        self._wake.set()
        return ok

    def _release(self, status="idle") -> bool:
        ok = self._write_all(self._own)
        if ok:
            self._target, self._cap, self.watts, self.status = None, None, None, status
            self._disarm()
        return ok

    def _write_all(self, value_for, confirm=True) -> bool:
        wanted = {}
        for path in self._paths():
            value = max(value_for(path), read_int(os.path.join(path, "scaling_min_freq")) or 0)
            wanted[self._node(path)] = value
            if read_int(self._node(path)) != value:
                write_str(self._node(path), f"{value}\n")
        if not confirm:
            return True
        # The kernel applies the new clock from a queue, late when every core is busy.
        for _ in range(_CONFIRM_TRIES):
            # Drivers round to their own steps.
            if all(abs((read_int(node) or 0) - value) <= value * 0.03 for node, value in wanted.items()):
                return True
            self._sleep(_CONFIRM_GAP_S)
        return False

    def _arm(self) -> bool:
        self._disarm()
        try:
            self._guard = self._spawn([(self._node(path), self._own(path)) for path in self._paths()])
        except OSError:
            return False
        # A shell that cannot start dies at once, and nobody would be left to restore the clocks.
        self._sleep(_CONFIRM_GAP_S)
        return self._guard.poll() is None

    def _disarm(self) -> None:
        guard, self._guard = self._guard, None
        if guard is not None:
            guard.kill()
            guard.wait()
            guard.stdin.close()

    @contextlib.contextmanager
    def lifted(self):
        """Put the machine's own clocks back while something else reads or changes them."""
        with self._lock:
            held = self.active and self._cap is not None
            if held:
                self._write_all(self._own)
            try:
                yield
            finally:
                if self.active:
                    self._base = self._capture() or self._base
                    if not self._arm():
                        self._release("watchdog_lost")
                    elif held:
                        self._write_all(self._capped)

    def own_max_khz(self) -> int | None:
        with self._lock:
            return max(self._own(path) for path in self._paths()) if self.active else None

    def _capped(self, path):
        return min(self._own(path), round(self._cap))

    def step(self) -> None:
        with self._lock:
            if not self.active:
                return
            watts = self._meter.read()
            if watts is None:
                self._blind += 1
                if self._blind >= _BLIND_TICKS:
                    self._release("measurement_lost")
                return
            self._blind = 0
            self.watts = watts if self.watts is None else round((self.watts + watts) / 2, 1)
            paths = self._paths()
            if not paths:
                return
            top = max(self._own(path) for path in paths)
            floor = max(self._hardware(path) for path in paths) * _FLOOR_FRACTION
            cap = self._cap if self._cap is not None else top
            if watts > self._target:
                # Measured clocks can already sit under the cap; lowering from there bites at once.
                clocks = [read_int(os.path.join(path, "scaling_cur_freq")) or 0 for path in paths]
                running = max(clocks) or cap
                wanted = min(cap, running) * max(_FALL_STEP, (self._target * _AIM / watts) ** _EXPONENT)
            elif watts < self._target * _LOW_BAND:
                wanted = cap * min(_RISE_STEP, (self._target / max(watts, 1)) ** _EXPONENT)
            else:
                wanted = cap
            wanted = min(top, max(floor, wanted))
            self.status = "floor" if wanted <= floor and watts > self._target else "holding"
            if self._cap is None or abs(wanted - cap) >= cap * _WRITE_STEP or wanted == top != cap:
                self._cap = wanted
            self._write_all(self._capped, confirm=False)

    def _start(self) -> None:
        if self._threaded and (self._thread is None or not self._thread.is_alive()):
            self._wake.clear()
            self._thread = threading.Thread(target=self._loop, name="pdc-cpu-power", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while self.active:
            self.step()
            if self._wake.wait(_TICK_S):
                self._wake.clear()

    def diagnostics(self) -> dict:
        return {"supported": self.supported, "status": self.status, "target_w": self._target,
                "measured_w": self.watts, "cap_khz": None if self._cap is None else round(self._cap),
                "top_w": self._top}
