"""Mobile Ryzen in a desktop case (mini PCs): RyzenAdj, with the machine's own limits as range."""

import subprocess
import time

from tdp.backend import TDPBackend
from tdp.firmware_rewrites import FirmwareRewrites
from tdp.ryzenadj import _clean_env, _default_resolve, _parse_snapshot
from tdp.types import TdpLimits, TdpResult

_RAILS = ("stapm", "fast", "slow")
_MIN_W = 8
# The first reading runs while Panel starts.
_FIRST_TIMEOUT_S = 1
_TOLERANCE_W = 1
_FRESH_S = 5.0
# What is given back came from the chip, so it has to read the same again.
_EXACT_MW = 50


class DesktopRyzenadjBackend(TDPBackend):
    name = "ryzenadj-desktop"
    auto_tdp_supported = False
    supports_levels = False
    read_tolerance_w = _TOLERANCE_W
    blocking = True

    def __init__(self, resolve=_default_resolve, runner=None,
                 ceiling_hint_w: int | None = None, clock=time.monotonic, root: str = "/",
                 source=None) -> None:
        self._runner = runner or subprocess.run
        self._bin = resolve()
        self._clock = clock
        self._last, self._read_at = None, float("-inf")
        self._firmware = FirmwareRewrites(root, source)
        self.on_rebase = None
        self._timeout = _FIRST_TIMEOUT_S
        own = self._read() if self._bin else None
        self._timeout = 5
        self.supported = own is not None
        # The burst limit is not a sustained one, so it does not raise the ceiling.
        self._ceiling = ceiling_hint_w or (max(own["stapm"], own["slow"]) // 1000 if own else 0)

    def _call(self, *args) -> tuple[int, str]:
        try:
            done = self._runner([self._bin, *args], capture_output=True, text=True,
                                timeout=self._timeout, env=_clean_env())
        except (OSError, subprocess.SubprocessError):
            return 1, ""
        return done.returncode, done.stdout or ""

    def _read(self) -> dict | None:
        """The three limits in mW, or None when this chip or kernel does not tell them."""
        code, out = self._call("-i")
        live = _parse_snapshot(out, milliwatts=True) if code == 0 else None
        self._read_at, self._last = self._clock(), live or self._last
        return live

    def _recent(self) -> dict | None:
        """For the screen, that asks all the time: the last reading while it is fresh."""
        if self._clock() - self._read_at >= _FRESH_S:
            self._read()
        return self._last

    @staticmethod
    def _sustained_w(rails) -> int:
        return max(rails["stapm"], rails["slow"]) // 1000

    def _notice_new_limits(self) -> None:
        """A laptop started on battery gets more from its firmware once plugged in, which
        writes its own limits over the ones held here."""
        live = self._read()
        replaced = self._firmware.replaced(live, _TOLERANCE_W * 1000)
        if live is None or self._firmware.held and not replaced:
            return
        self._ceiling = max(self._ceiling, self._sustained_w(live))
        if replaced and callable(self.on_rebase):
            self.on_rebase({rail: live[rail] * 1000 for rail in _RAILS})

    def _write(self, rails: dict, tolerance_mw=_TOLERANCE_W * 1000) -> bool:
        for _ in range(2):  # the first write after boot may not hold
            self._call("--stapm-limit", str(rails["stapm"]), "--fast-limit", str(rails["fast"]),
                       "--slow-limit", str(rails["slow"]))
            live = self._read()
            if live and all(abs(live[rail] - rails[rail]) <= tolerance_mw for rail in _RAILS):
                return True
        return False

    def get_limits(self) -> TdpLimits:
        return TdpLimits(min(_MIN_W, self._ceiling), self._ceiling, self._ceiling, self._ceiling)

    def read_applied(self) -> int | None:
        live = self._recent() if self.supported else None
        return None if live is None else round(live["stapm"] / 1000)

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        if not self.supported:
            return TdpResult(watts, None, False, "ryzenadj limits unreadable")
        self._notice_new_limits()
        target = self.get_limits().clamp(watts)
        rails = dict.fromkeys(_RAILS, target * 1000)
        ok = self._write(rails)
        if ok:
            self._firmware.note(rails)
        return TdpResult(target, target if ok else self.read_applied(), ok,
                         "" if ok else "ryzenadj readback mismatch")

    def capture_limit_uw(self) -> dict | None:
        live = self._read() if self.supported else None
        return None if live is None else {rail: live[rail] * 1000 for rail in _RAILS}

    def restore_limit_uw(self, captured: dict) -> bool:
        if not self.supported or not isinstance(captured, dict) or set(captured) != set(_RAILS):
            return False
        ok = self._firmware.replaced(self._read(), _TOLERANCE_W * 1000) or self._write(
            {rail: captured[rail] // 1000 for rail in _RAILS}, _EXACT_MW)
        if ok:
            self._firmware.note(None)
        return ok
