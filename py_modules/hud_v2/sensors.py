"""Parsers for /proc sources the overlay reads; the plugin's own readers cover the rest."""

import os


def cpu_load(previous: tuple[int, int] | None, stat_text: str) -> tuple[float | None, tuple[int, int] | None]:
    """Busy percent between two /proc/stat reads; the first read only primes."""
    for line in stat_text.splitlines():
        if line.startswith("cpu "):
            try:
                fields = [int(value) for value in line.split()[1:]]
            except ValueError:
                return None, previous
            idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
            current = (sum(fields), idle)
            if previous is None or current[0] <= previous[0]:
                return None, current
            total = current[0] - previous[0]
            return 100.0 * (total - (current[1] - previous[1])) / total, current
    return None, previous


def ram_used_gib(meminfo_text: str) -> float | None:
    values = {}
    for line in meminfo_text.splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[name] = int(parts[0])
    if "MemTotal" not in values or "MemAvailable" not in values:
        return None
    return (values["MemTotal"] - values["MemAvailable"]) / (1024 * 1024)


_apus: dict[str, bool] = {}


def _is_apu(device: str) -> bool:
    """amdgpu's metrics table names its family in byte 2: 1 is a discrete card, 2 and 3 are APUs.

    Asked once per card: on some kernels reading the table wakes a sleeping one."""
    device = os.path.realpath(device)  # another card can take the same cardN
    if device not in _apus:
        try:
            with open(f"{device}/gpu_metrics", "rb") as handle:
                _apus[device] = handle.read(4)[2] in (2, 3)
        except (OSError, IndexError):
            return False
    return _apus[device]


def vram_used_gib(device: str) -> float:
    """Graphics memory in use, counted as MangoHud does: an APU also keeps textures in shared memory (GTT)."""
    with open(f"{device}/mem_info_vram_used") as handle:
        used = int(handle.read())
    if _is_apu(device):
        try:
            with open(f"{device}/mem_info_gtt_used") as handle:
                used += int(handle.read())
        except (OSError, ValueError):
            pass
    return used / (1024 ** 3)
