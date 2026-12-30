"""Mobile Ryzen in a desktop case (mini PCs): RyzenAdj, with the machine's own limits as range."""

import subprocess

from tdp.backend import TDPBackend
from tdp.ryzenadj import _clean_env, _default_resolve, _parse_snapshot
from tdp.types import TdpLimits, TdpResult

_RAILS = ("stapm", "fast", "slow")
_MIN_W = 8
_TOLERANCE_W = 1


class DesktopRyzenadjBackend(TDPBackend):
    name = "ryzenadj-desktop"
    auto_tdp_supported = False
    supports_levels = False
    read_tolerance_w = _TOLERANCE_W
    blocking = True

    def __init__(self, resolve=_default_resolve, runner=subprocess.run,
                 ceiling_hint_w: int | None = None) -> None:
        self._runner = runner
        self._bin = resolve()
        own = self._read() if self._bin else None
        self.supported = own is not None
        # The burst limit is not a sustained one, so it does not raise the ceiling.
        self._ceiling = ceiling_hint_w or (max(own["stapm"], own["slow"]) // 1000 if own else 0)

    def _call(self, *args) -> tuple[int, str]:
        try:
            done = self._runner([self._bin, *args], capture_output=True, text=True,
                                timeout=5, env=_clean_env())
        except (OSError, subprocess.SubprocessError):
            return 1, ""
        return done.returncode, done.stdout or ""

    def _read(self) -> dict | None:
        """The three limits in mW, or None when this chip or kernel does not tell them."""
        code, out = self._call("-i")
        return _parse_snapshot(out, milliwatts=True) if code == 0 else None

    def _write(self, rails: dict) -> bool:
        for _ in range(2):  # the first write after boot may not hold
            self._call("--stapm-limit", str(rails["stapm"]), "--fast-limit", str(rails["fast"]),
                       "--slow-limit", str(rails["slow"]))
            live = self._read()
            if live and all(abs(live[rail] - rails[rail]) <= _TOLERANCE_W * 1000 for rail in _RAILS):
                return True
        return False

    def get_limits(self) -> TdpLimits:
        return TdpLimits(min(_MIN_W, self._ceiling), self._ceiling, self._ceiling, self._ceiling)

    def read_applied(self) -> int | None:
        live = self._read() if self.supported else None
        return None if live is None else round(live["stapm"] / 1000)

    def set_tdp(self, watts: int, ac: bool) -> TdpResult:
        if not self.supported:
            return TdpResult(watts, None, False, "ryzenadj limits unreadable")
        target = self.get_limits().clamp(watts)
        ok = self._write(dict.fromkeys(_RAILS, target * 1000))
        return TdpResult(target, target if ok else self.read_applied(), ok,
                         "" if ok else "ryzenadj readback mismatch")

    def capture_limit_uw(self) -> dict | None:
        live = self._read() if self.supported else None
        return None if live is None else {rail: live[rail] * 1000 for rail in _RAILS}

    def restore_limit_uw(self, captured: dict) -> bool:
        if not self.supported or not isinstance(captured, dict) or set(captured) != set(_RAILS):
            return False
        return self._write({rail: captured[rail] // 1000 for rail in _RAILS})
