import glob
import os

from sysfs import read_str
from tdp.asus_nb_wmi import AsusNbWmiBackend


_UW = 1_000_000
_NODES = (("pl1", "power1", "slowPPT"), ("pl3", "power2", "fastPPT"))
# What the driver publishes on this chip; it refuses anything above.
_FALLBACK_CAPS = {"pl1": 29, "pl3": 30}


class AmdgpuPptBackend(AsusNbWmiBackend):
    """ROG Xbox Ally (Z2 A): the chip's own limits, through amdgpu as on the Steam Deck.

    Its firmware accepts the asus-nb-wmi rails and echoes them back, but the chip stays at
    20 W (#1469). SteamOS drives this model through amdgpu too."""

    name = "amdgpu-ppt"
    _AUTO_RAILS = frozenset(("pl1", "pl3"))
    _UNWRITTEN_W = None

    def __init__(self, *args, former: AsusNbWmiBackend | None = None, **kwargs) -> None:
        # A version that used the ASUS rails may have stopped while holding them.
        self._former = former
        super().__init__(*args, **kwargs)
        # This path does not need the kernel's ASUS power table.
        self.kernel_power_limits_missing = False
        self.manual_write_max_ac = min(self.manual_write_max_ac, *self._caps.values())

    @property
    def safety_locked(self) -> bool:
        return super().safety_locked or (self._former is not None and self._former.safety_locked)

    def recover_runtime_transaction(self) -> dict:
        former = self._former.recover_runtime_transaction() if self._former else {"ok": True}
        return super().recover_runtime_transaction() if former["ok"] else former

    def relinquish_ownership(self) -> dict:
        former = self._former.relinquish_ownership() if self._former else {"ok": True}
        return super().relinquish_ownership() if former["ok"] else former

    def _rail_max(self, rail: str) -> int:
        return min(super()._rail_max(rail), self._caps.get(rail, _FALLBACK_CAPS["pl1"]))

    def _discover_paths(self, root: str) -> dict[str, str]:
        self._caps = dict(_FALLBACK_CAPS)
        for chip in sorted(glob.glob(os.path.join(root, "sys/class/hwmon/hwmon*"))):
            if read_str(os.path.join(chip, "name")) != "amdgpu":
                continue
            if all(
                read_str(os.path.join(chip, f"{node}_label")) == label
                and os.access(os.path.join(chip, f"{node}_cap"), os.W_OK)
                for _rail, node, label in _NODES
            ):
                for rail, node, _label in _NODES:
                    self._caps[rail] = (
                        self._read_rail(os.path.join(chip, f"{node}_cap_max")) or self._caps[rail]
                    )
                return {rail: os.path.join(chip, f"{node}_cap") for rail, node, _ in _NODES}
        return {}

    def _read_rail(self, path: str | None) -> int | None:
        value = self._read_int(path)
        return None if value is None else round(value / _UW)

    def _write_rail(self, path: str, watts: int) -> bool:
        return self._write(path, watts * _UW)
