import glob
import os
import re

import device_tree
from sysfs import read_int, read_str

_CPU = "sys/devices/system/cpu"


def read_cpu_model(root="/"):
    """The real CPU model string from /proc/cpuinfo ("model name"), with (R)/(TM)/(C)
    trademark noise stripped and whitespace collapsed. Returns None when unreadable.
    Used so the DeviceHeader shows the actual silicon (never a hardcoded guess that
    can drift — e.g. the Legion Go 2 reports "Ryzen Z2 Extreme", not the Ally X's
    "Ryzen AI Z2 Extreme"). Never raises."""
    try:
        with open(os.path.join(root, "proc", "cpuinfo")) as f:
            for line in f:
                if line.startswith("model name"):
                    name = line.split(":", 1)[1]
                    name = re.sub(r"\((?:R|TM|C)\)", "", name)
                    return re.sub(r"\s+", " ", name).strip() or None
    except OSError:
        return None
    return None


def read_cpu_list(path):
    """Read a kernel CPU list such as 0-3,8-11."""
    spec = read_str(path)
    if not spec:
        return None
    cpus = set()
    for part in spec.split(","):
        first, separator, last = part.strip().partition("-")
        if not first.isdecimal() or (separator and not last.isdecimal()):
            return None
        start, end = int(first), int(last or first)
        if end < start:
            return None
        cpus.update(range(start, end + 1))
    return cpus


def read_cpu_info(root="/"):
    """CPU topology + frequency range from sysfs (all static — resolve once). Never
    raises; every field is None when the kernel doesn't expose it (honest 'unknown').
    `cores` = distinct physical cores; `threads` = real logical CPUs (`present`), NOT
    an assumed cores×2 — Lunar Lake (MSI Claw) has no hyperthreading, so threads ==
    cores there."""
    base = os.path.join(root, _CPU)

    core_ids = set()
    for p in glob.glob(os.path.join(base, "cpu[0-9]*", "topology", "core_id")):
        v = read_int(p)
        if v is not None:
            cluster = read_int(os.path.join(os.path.dirname(p), "cluster_id"))
            core_ids.add((cluster or 0, v))
    if not device_tree.is_arm(root):
        max_khz = [v for v in (read_int(os.path.join(base, "cpufreq/policy0/cpuinfo_max_freq")),) if v is not None]
        policies = []
    else:
        max_khz = []
        policies = glob.glob(os.path.join(base, "cpufreq", "policy[0-9]*"))
    for policy in policies:
        value = read_int(os.path.join(policy, "cpuinfo_max_freq"))
        if value is not None:
            max_khz.append(value)
        # cpuinfo_max_freq drops the boost step while boost is off; the tables don't.
        for name in ("scaling_available_frequencies", "scaling_boost_frequencies"):
            max_khz.extend(
                int(item) for item in (read_str(os.path.join(policy, name)) or "").split()
                if item.isdigit()
            )

    present = read_cpu_list(os.path.join(base, "present"))
    return {
        "cores": len(core_ids) or None,
        "threads": len(present) if present is not None else None,
        "base_khz": read_int(os.path.join(base, "cpufreq/policy0/base_frequency")),
        "max_khz": max(max_khz) if max_khz else None,
    }
