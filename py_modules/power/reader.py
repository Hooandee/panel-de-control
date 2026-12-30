import glob
import os
import time

import device_tree
from power.drm_fdinfo import DrmFdinfoGpuBusy
from power.intel import IntelGpuUtil
from power.rapl import RaplPackagePower


_REPROBE_S = 60.0


class PowerReader:
    """Reads actual APU/GPU power draw in watts and GPU utilisation from sysfs.

    AMD: `amdgpu` hwmon exposes power1_average / power1_input in microwatts;
    `gpu_busy_percent` is under the DRM card device node. Never raises; returns
    None for any field that is unavailable (honest 'unknown').

    Sysfs paths are resolved once at construction and cached. If a cached path
    is absent at read time (e.g. module loaded later) the lookup is retried.

    `gpu_busy_percent` on some APUs (notably the Steam Deck's Van Gogh) is an
    INSTANTANEOUS sample of a tiny window that swings wildly 0<->100. A single
    read is unrepresentative (a ~30% game reads e.g. 0,0,0,100,100,0,...
    averaging ~22). read_gpu_busy() therefore sub-samples a short
    burst and returns the arithmetic mean — the honest time-average of GPU
    utilisation (mangohud does the same). The mean, not a percentile: `decide`
    already owns the up/down asymmetry (recent-peak up, smoothed-mean down)
    across its outer window; biasing this reading upward would corrupt both
    branches. Cheap: ~12 microsecond sysfs reads over ~120 ms vs a 2 s loop."""

    def __init__(self, root="/", gpu_samples=12, gpu_sample_gap=0.01, clock=time.monotonic):
        self._root = root
        self._clock = clock
        self._throttle_probes = device_tree.is_arm(root)
        # A source that is missing (every amdgpu node on ARM) is looked for again only after this long.
        self._retry_at = {"amdgpu": clock() + _REPROBE_S, "busy": clock() + _REPROBE_S}
        self._gpu_samples = max(1, gpu_samples)
        self._gpu_sample_gap = max(0.0, gpu_sample_gap)
        self._amdgpu_hwmon = self._find_amdgpu_dir()
        self._gpu_busy_path = self._find_gpu_busy_path()
        self._intel_gpu = IntelGpuUtil(root=root)
        self._desktop_cpu = RaplPackagePower(root, clock=clock)
        self._fdinfo_gpu = (
            DrmFdinfoGpuBusy(root=root)
            if glob.glob(os.path.join(root, "sys/class/devfreq/*.gpu"))
            else None
        )
        self._gpu_busy_diagnostics = {
            "source": "unknown",
            "state": "not_sampled",
        }
        (
            self._desktop_hwmon,
            self._desktop_gpu_device,
        ) = self._find_desktop_gpu_sources()

    def _read_int(self, path):
        try:
            with open(path) as f:
                return int(f.read().strip())
        except (OSError, ValueError):
            return None

    def _amdgpu_dirs(self) -> list[str]:
        base = os.path.join(self._root, "sys/class/hwmon")
        directories = []
        for h in sorted(glob.glob(os.path.join(base, "hwmon*"))):
            try:
                with open(os.path.join(h, "name")) as f:
                    if f.read().strip() == "amdgpu":
                        directories.append(h)
            except OSError:
                continue
        return directories

    def _drm_device_dirs(self) -> list[str]:
        pattern = os.path.join(self._root, "sys/class/drm/card*/device")
        return [
            path
            for path in sorted(glob.glob(pattern))
            if os.path.exists(path)
            and os.path.basename(os.path.dirname(path))[4:].isdigit()
        ]

    def apu_power_source(self) -> bool:
        # A second amdgpu (dGPU, eGPU) reports its own board power, not the APU package.
        return len(self._amdgpu_dirs()) == 1

    def _find_amdgpu_dir(self) -> str | None:
        directories = self._amdgpu_dirs()
        return directories[0] if directories else None

    def _find_gpu_busy_path(self) -> str | None:
        paths = [
            os.path.join(directory, "gpu_busy_percent")
            for directory in self._drm_device_dirs()
            if os.path.exists(os.path.join(directory, "gpu_busy_percent"))
        ]
        return paths[0] if paths else None

    @staticmethod
    def _has_power_cap(directory: str) -> bool:
        return all(
            os.path.exists(os.path.join(directory, leaf))
            for leaf in ("power1_cap", "power1_cap_min", "power1_cap_max")
        )

    def _find_desktop_gpu_sources(self) -> tuple[str | None, str | None]:
        hwmons = self._amdgpu_dirs()
        drm_devices = self._drm_device_dirs()
        drm_by_identity = {
            os.path.realpath(directory): directory for directory in drm_devices
        }
        correlated = []
        for hwmon in hwmons:
            device = os.path.join(hwmon, "device")
            if not os.path.exists(device):
                continue
            drm = drm_by_identity.get(os.path.realpath(device))
            if drm is not None:
                correlated.append((hwmon, drm))

        cap_candidates = [
            pair for pair in correlated if self._has_power_cap(pair[0])
        ]
        if len(cap_candidates) == 1:
            return cap_candidates[0]
        if len(cap_candidates) > 1 or len(correlated) > 1:
            return None, None
        if len(correlated) == 1:
            return correlated[0]
        return None, None

    def _refresh_desktop_gpu_sources(self) -> None:
        (
            self._desktop_hwmon,
            self._desktop_gpu_device,
        ) = self._find_desktop_gpu_sources()

    def _read_watts_from(self, directory):
        if directory is None:
            return None
        for leaf in ("power1_average", "power1_input"):
            uw = self._read_int(os.path.join(directory, leaf))
            if uw is not None and uw > 0:
                return round(uw / 1_000_000, 1)
        return None

    def _due(self, source: str) -> bool:
        if not self._throttle_probes:
            return True
        now = self._clock()
        if now < self._retry_at[source]:
            return False
        self._retry_at[source] = now + _REPROBE_S
        return True

    def _amdgpu(self) -> str | None:
        if self._amdgpu_hwmon is not None and os.path.isdir(self._amdgpu_hwmon):
            return self._amdgpu_hwmon
        if self._amdgpu_hwmon is not None or self._due("amdgpu"):
            self._amdgpu_hwmon = self._find_amdgpu_dir()
        return self._amdgpu_hwmon

    def read_watts(self):
        """Actual power draw in watts (float, 1 decimal), or None if unavailable."""
        return self._read_watts_from(self._amdgpu())

    def _read_gpu_busy_from(self, path):
        if path is None:
            return None
        valid = []
        for i in range(self._gpu_samples):
            raw = self._read_int(path)
            if raw is not None:
                valid.append(max(0, min(raw, 100)))
            if self._gpu_sample_gap and i < self._gpu_samples - 1:
                time.sleep(self._gpu_sample_gap)
        if not valid:
            return None
        return round(sum(valid) / len(valid))

    def read_gpu_busy(self):
        """GPU utilisation as an integer percent (0–100), or None if unavailable.

        Sub-samples a short burst and returns the mean of the valid reads, to
        de-noise the instantaneous sensor (see class docstring). Honest: returns
        None only if EVERY read failed (never fabricates a 0)."""
        if self._gpu_busy_path is not None and not os.path.exists(self._gpu_busy_path):
            self._gpu_busy_path = self._find_gpu_busy_path()
        elif self._gpu_busy_path is None and self._due("busy"):
            self._gpu_busy_path = self._find_gpu_busy_path()
        if self._gpu_busy_path is None:
            if self._amdgpu() is not None:
                self._gpu_busy_diagnostics = {
                    "source": "amdgpu",
                    "state": "busy_unavailable",
                }
                return None
            if self._fdinfo_gpu is not None:
                value = self._fdinfo_gpu.read()
                self._gpu_busy_diagnostics = {
                    "source": "drm_fdinfo",
                    "state": (
                        "ok" if value is not None
                        else "warming_up" if self._fdinfo_gpu.has_clients
                        else "no_clients"
                    ),
                }
                return value
            value = self._intel_gpu.read_gpu_busy()
            self._gpu_busy_diagnostics = self._intel_gpu.diagnostics()
            return value
        value = self._read_gpu_busy_from(self._gpu_busy_path)
        self._gpu_busy_diagnostics = {
            "source": "amdgpu_sysfs",
            "state": "ok" if value is not None else "unavailable",
        }
        return value

    def gpu_diagnostics(self):
        return dict(self._gpu_busy_diagnostics)

    def read(self):
        return {"watts": self.read_watts(), "gpu_busy": self.read_gpu_busy()}

    def busy_clock_mhz(self):
        if not self._gpu_busy_path:
            return None
        # Match the DRM device that supplied the load, including on multi-GPU systems.
        root = os.path.join(os.path.dirname(self._gpu_busy_path), "hwmon")
        for path in glob.glob(os.path.join(root, "hwmon*", "freq1_input")):
            hz = self._read_int(path)
            if hz and hz > 0:
                return round(hz / 1_000_000)
        return None

    def _hwmon_mhz(self, leaf):
        if self._desktop_hwmon is None:
            return None
        hz = self._read_int(os.path.join(self._desktop_hwmon, leaf))
        return None if hz is None else round(hz / 1_000_000)

    def _vram_mb(self, leaf):
        directory = self._desktop_gpu_device
        value = self._read_int(os.path.join(directory, leaf)) if directory else None
        return None if value is None else round(value / (1024 * 1024))

    def read_desktop(self, device_key=None):
        """Explicit dual-domain snapshot. CPU power is the package energy counter, or
        unknown where the host has none."""
        if device_key not in (None, "steam_machine", "desktop_pc"):
            return {
                "cpu_watts": None,
                "gpu_watts": None,
                "gpu_busy": None,
                "gpu_clock_mhz": None,
                "gpu_clock_max_mhz": None,
                "vram_used_mb": None,
                "vram_total_mb": None,
            }
        if (
            self._desktop_hwmon is None
            or not os.path.isdir(self._desktop_hwmon)
            or self._desktop_gpu_device is None
            or not os.path.isdir(self._desktop_gpu_device)
        ):
            self._refresh_desktop_gpu_sources()
        busy_path = (
            os.path.join(self._desktop_gpu_device, "gpu_busy_percent")
            if self._desktop_gpu_device is not None
            else None
        )
        return {
            "cpu_watts": self._desktop_cpu.read(),
            "gpu_watts": self._read_watts_from(self._desktop_hwmon),
            "gpu_busy": self._read_gpu_busy_from(busy_path),
            "gpu_clock_mhz": self._hwmon_mhz("freq1_input"),
            "gpu_clock_max_mhz": self._hwmon_mhz("freq1_max"),
            "vram_used_mb": self._vram_mb("mem_info_vram_used"),
            "vram_total_mb": self._vram_mb("mem_info_vram_total"),
        }
