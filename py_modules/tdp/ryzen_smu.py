"""Desktop Ryzen package power (PPT) through the ryzen_smu kernel module."""

import os
import struct
import threading
import time

import journal
from tdp.backend import TDPBackend
from tdp.types import TdpLimits, TdpResult

_DRIVER = "sys/kernel/ryzen_smu_drv"
_MATISSE, _VERMEER, _RAPHAEL, _GRANITE_RIDGE = 4, 12, 20, 23

# (family, models) -> (driver codename, SetPPT command, PPT limit offset in the table, table versions).
# The command number means something else on the next generation: 0x56 sets the power on Zen 4
# and the temperature limit on Zen 3. Nothing is written unless CPUID, codename and table agree.
_CHIPS = (
    ((0x17, (0x71,)), _MATISSE, 0x53, 0x000,
     {0x240003, 0x240503, 0x240603, 0x240703, 0x240802, 0x240803, 0x240902, 0x240903}),
    ((0x19, (0x20, 0x21)), _VERMEER, 0x53, 0x000,
     {0x2D0803, 0x2D0903, 0x380005, 0x380505, 0x380605, 0x380705, 0x380804, 0x380805, 0x380904, 0x380905}),
    # 0x540208 (Dragon Range laptops) is left out: it answers OK to 0x56 and changes nothing.
    ((0x19, (0x61,)), _RAPHAEL, 0x56, 0x008,
     {*range(0x540000, 0x540006), *range(0x540100, 0x540106), 0x540108}),
    ((0x1A, (0x44,)), _GRANITE_RIDGE, 0x56, 0x008,
     {0x620105, 0x620205, 0x621101, 0x621102, 0x621201, 0x621202}),
)

_OK = 0x01
_MIN_W = 30
# Boards that lift the limit report hundreds of watts nobody can cool: the slider stops at the
# highest stock PPT of the socket, and what the board had is still given back exactly.
_MAX_W = 230
_MAX_SANE_W = 2000
_TOLERANCE_W = 1
# The driver refreshes its copy of the table once a second at most.
_CONFIRM_TRIES, _CONFIRM_GAP_S = 8, 0.2


def _cpu_family_model(root):
    found = {}
    try:
        with open(os.path.join(root, "proc/cpuinfo")) as handle:
            for line in handle:
                key, _, value = line.partition(":")
                if key.strip() in ("cpu family", "model") and value.strip().isdigit():
                    found.setdefault(key.strip(), int(value))
                if len(found) == 2:
                    break
    except OSError:
        return None
    return (found.get("cpu family"), found.get("model"))


class RyzenSmuBackend(TDPBackend):
    name = "ryzen-smu"
    auto_tdp_supported = False
    supports_levels = False
    read_tolerance_w = _TOLERANCE_W

    def __init__(self, root: str = "/", ceiling_hint_w: int | None = None, sleep=time.sleep) -> None:
        self._dir = os.path.join(root, _DRIVER)
        self._lock = threading.Lock()
        self._sleep = sleep
        self.reason = None
        self._chip = self._identify(root)
        current = self._read_limit() if self._chip else None
        if self._chip and current is None:
            self.reason = "limit_unreadable"
        self.supported = current is not None
        ceiling = ceiling_hint_w or (round(current) if current else 0)
        self._ceiling = min(ceiling, _MAX_W)

    def _identify(self, root):
        cpu = _cpu_family_model(root)
        chip = next((chip for chip in _CHIPS
                     if cpu and cpu[0] == chip[0][0] and cpu[1] in chip[0][1]), None)
        if chip is None:
            self.reason = "chip_not_covered"
            return None
        codename = self._read("codename")
        if codename is None:
            self.reason = "driver_missing"
            return None
        if codename.strip() != b"%02d" % chip[1]:
            self.reason = "codename_mismatch"
            return None
        raw = self._read("pm_table_version")
        version = struct.unpack("<I", raw[:4])[0] if raw and len(raw) >= 4 else None
        if version not in chip[4]:
            self.reason = "table_not_covered" if version is None else f"table_not_covered:{version:#x}"
            return None
        return chip

    def _read(self, leaf):
        try:
            with open(os.path.join(self._dir, leaf), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write(self, leaf, data) -> bool:
        path = os.path.join(self._dir, leaf)
        try:
            with open(path, "wb", buffering=0) as handle:
                return handle.write(data) == len(data)
        except OSError as error:
            journal.write_failed(path, data.hex(), error)
            return False

    def _read_limit(self) -> float | None:
        table, offset = self._read("pm_table"), self._chip[3]
        if table is None or len(table) < offset + 4:
            return None
        watts = struct.unpack_from("<f", table, offset)[0]
        return watts if 0 < watts <= _MAX_SANE_W else None

    def _send(self, milliwatts: int) -> bool:
        args = struct.pack("<6I", milliwatts, 0, 0, 0, 0, 0)
        with self._lock:
            # The arguments are shared by every program using the driver: only send the command
            # while they are still the ones just written.
            if not self._write("smu_args", args) or self._read("smu_args") != args:
                return False
            if not self._write("rsmu_cmd", struct.pack("<I", self._chip[2])):
                return False
            status = self._read("rsmu_cmd")
        return bool(status) and status[0] == _OK

    def get_limits(self) -> TdpLimits:
        return TdpLimits(min(_MIN_W, self._ceiling), self._ceiling, self._ceiling, self._ceiling)

    def read_applied(self) -> int | None:
        watts = self._read_limit() if self.supported else None
        return None if watts is None else round(watts)

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        if not self.supported:
            return TdpResult(watts, None, False, f"ryzen_smu unavailable: {self.reason}")
        target = self.get_limits().clamp(watts)
        sent = self._send(target * 1000)
        # The driver can report success for a command the chip refused, so only the table counts.
        ok = sent and self._confirmed(target)
        applied = self.read_applied()
        return TdpResult(target, applied, ok, "" if ok else "PPT readback mismatch")

    def capture_limit_uw(self) -> dict | None:
        watts = self._read_limit() if self.supported else None
        return None if watts is None else {"ppt": round(watts * 1000) * 1000}

    def restore_limit_uw(self, captured: dict) -> bool:
        value = captured.get("ppt") if isinstance(captured, dict) else None
        if not self.supported or not isinstance(value, int) or value <= 0:
            return False
        return self._send(value // 1000) and self._confirmed(value / 1_000_000)

    def _confirmed(self, watts) -> bool:
        for attempt in range(_CONFIRM_TRIES):
            if attempt:
                self._sleep(_CONFIRM_GAP_S)
            applied = self._read_limit()
            if applied is not None and abs(applied - watts) <= _TOLERANCE_W:
                return True
        return False

    def selection_diagnostics(self) -> dict:
        return {"reason": self.reason, "ceiling_w": self._ceiling}
