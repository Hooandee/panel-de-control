import glob
import os
import journal
from gpu.nvidia_power import NvidiaPowerCap


def _read_int(path: str):
    try:
        with open(path) as handle:
            return int(handle.read().strip())
    except (OSError, ValueError):
        return None


def _write(path: str, value: int) -> bool:
    try:
        with open(path, "w") as handle:
            handle.write(str(value))
        return True
    except OSError as error:
        journal.write_failed(path, value, error)
        return False


def _integrated(directory: str) -> bool:
    """Only amdgpu APUs expose the northbridge voltage rail."""
    try:
        with open(os.path.join(directory, "in1_label")) as handle:
            return handle.read().strip() == "vddnb"
    except OSError:
        return False


class AmdGpuPowerCap:
    """Standard amdgpu TGP cap with exact bounds, readback and restoration."""

    @property
    def identity(self) -> str | None:
        return self._dir and f"amdgpu:{os.path.basename(os.path.realpath(os.path.join(self._dir, 'device')))}"

    def __init__(self, root: str = "/", device_key: str | None = None) -> None:
        self._root = root
        self._device_key = device_key
        self._dir = self._find()
        self._captured_uw = None

    def _find(self):
        if self._device_key not in (None, "steam_machine", "desktop_pc"):
            return None
        drm_devices = {
            os.path.realpath(path)
            for path in glob.glob(
                os.path.join(self._root, "sys/class/drm/card*/device")
            )
            if os.path.exists(path)
            and os.path.basename(os.path.dirname(path))[4:].isdigit()
        }
        pattern = os.path.join(self._root, "sys/class/hwmon/hwmon*")
        candidates = []
        for directory in sorted(glob.glob(pattern)):
            try:
                with open(os.path.join(directory, "name")) as handle:
                    name = handle.read().strip()
            except OSError:
                continue
            required = ("power1_cap", "power1_cap_min", "power1_cap_max")
            device = os.path.join(directory, "device")
            if (
                name == "amdgpu"
                and all(
                    os.path.exists(os.path.join(directory, leaf))
                    for leaf in required
                )
                and os.path.exists(device)
                and os.path.realpath(device) in drm_devices
            ):
                candidates.append(directory)
        if self._device_key == "desktop_pc":
            # On an integrated GPU this cap is the whole chip's power, not the graphics card's.
            candidates = [path for path in candidates if not _integrated(path)]
            candidates.sort(key=lambda path: (
                _read_int(os.path.join(path, "device/boot_vga")) or 0,
                _read_int(os.path.join(path, "power1_cap_max")) or 0), reverse=True)
            return candidates[0] if candidates else None
        return candidates[0] if len(candidates) == 1 else None

    @property
    def supported(self) -> bool:
        return self._dir is not None

    def _value(self, leaf):
        return _read_int(os.path.join(self._dir, leaf)) if self._dir else None

    @staticmethod
    def _watts(value):
        return None if value is None else round(value / 1_000_000)

    def state(self) -> dict:
        if not self.supported:
            return {"supported": False, "current_w": None, "min_w": None,
                    "max_w": None, "default_w": None}
        return {
            "supported": True,
            "current_w": self._watts(self._value("power1_cap")),
            "min_w": self._watts(self._value("power1_cap_min")),
            "max_w": self._watts(self._value("power1_cap_max")),
            "default_w": self._watts(self._value("power1_cap_default")),
        }

    def capture(self):
        return self._value("power1_cap") if self.supported else None

    def set_watts(self, watts: int) -> dict:
        state = self.state()
        if not state["supported"]:
            return {"ok": False, "requested_w": watts, "applied_w": None,
                    "detail": "amdgpu power cap unavailable"}
        requested = int(watts)
        target = max(state["min_w"], min(state["max_w"], requested))
        current = self._value("power1_cap")
        if self._captured_uw is None:
            self._captured_uw = current
        path = os.path.join(self._dir, "power1_cap")
        wrote = _write(path, target * 1_000_000)
        applied = self._watts(_read_int(path))
        ok = wrote and applied == target
        return {"ok": ok, "requested_w": requested, "applied_w": applied,
                "detail": "applied" if ok else "power cap readback mismatch"}

    def restore(self, target_uw=None) -> dict:
        if not self.supported:
            return {"ok": False, "applied_w": None, "detail": "amdgpu power cap unavailable"}
        target = target_uw if target_uw is not None else self._captured_uw
        if target is None:
            target = self._value("power1_cap_default")
        if target is None:
            return {"ok": False, "applied_w": None, "detail": "no restorable power cap"}
        path = os.path.join(self._dir, "power1_cap")
        wrote = _write(path, target)
        readback = _read_int(path)
        ok = wrote and readback == target
        if ok:
            self._captured_uw = None
        return {"ok": ok, "applied_w": self._watts(readback),
                "detail": "restored" if ok else "power cap restore mismatch"}


def _shares_cpu_power(root: str) -> bool:
    for hwmon in glob.glob(os.path.join(root, "sys/class/hwmon/hwmon*")):
        try:
            with open(os.path.join(hwmon, "name")) as handle:
                amd = handle.read().strip() == "amdgpu"
        except OSError:
            continue
        if amd and (_integrated(hwmon) or not any(
                os.path.exists(os.path.join(hwmon, leaf)) for leaf in ("power1_cap", "fan1_input"))):
            return True
    return False


def select_gpu_power_cap(device_key: str | None, root: str = "/"):
    """The graphics card's own limit, whoever makes it."""
    amd = AmdGpuPowerCap(root=root, device_key=device_key)
    if amd.supported or device_key != "desktop_pc":
        return amd
    nvidia = NvidiaPowerCap(root=root)
    if nvidia.present:
        return nvidia
    amd.reason = "shared" if _shares_cpu_power(root) else "unavailable"
    return amd
