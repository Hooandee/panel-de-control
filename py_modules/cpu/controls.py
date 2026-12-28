import glob
import os
import re
from collections import defaultdict

import device_tree
from cpu.info import read_cpu_list
from sysfs import can_write, read_int, read_str, write_str

_CPU = "sys/devices/system/cpu"


class SmtControl:
    """Simultaneous multi-threading via `cpu/smt/control` (on/off/forceoff/
    notsupported/notimplemented). Generic across AMD/Intel. Writing needs root; set() reads back
    to confirm."""

    def __init__(self, root="/"):
        self._path = os.path.join(root, _CPU, "smt", "control")
        val = read_str(self._path)
        self.supported = val in ("on", "off") and can_write(self._path)

    def get(self):
        return read_str(self._path) if self.supported else None

    def enabled(self):
        return self.get() == "on"

    def set(self, enabled):
        if not self.supported:
            return False
        if not write_str(self._path, "on" if enabled else "off"):
            return False
        return self.enabled() == bool(enabled)


class _Boost:
    supported = False

    def enabled(self):
        return False

    def set(self, enabled):
        return False


class NullBoost(_Boost):
    """No CPU-boost interface on this device."""


class AmdBoost(_Boost):
    """AMD/acpi-cpufreq global boost: `cpu/cpufreq/boost` (1=on, 0=off)."""

    def __init__(self, root="/"):
        self._path = os.path.join(root, _CPU, "cpufreq", "boost")
        # Gate on a successful READ (not mere existence) so an unreadable node isn't
        # mis-reported as boost-off, matching SmtControl.
        self.supported = read_int(self._path) is not None

    def enabled(self):
        return read_int(self._path) == 1

    def set(self, enabled):
        if not self.supported:
            return False
        if not write_str(self._path, 1 if enabled else 0):
            return False
        return self.enabled() == bool(enabled)


class IntelBoost(_Boost):
    """Intel P-state turbo: `cpu/intel_pstate/no_turbo` (INVERTED — no_turbo=0 means
    boost ON)."""

    def __init__(self, root="/"):
        self._path = os.path.join(root, _CPU, "intel_pstate", "no_turbo")
        self.supported = read_int(self._path) is not None

    def enabled(self):
        return read_int(self._path) == 0

    def set(self, enabled):
        if not self.supported:
            return False
        if not write_str(self._path, 0 if enabled else 1):
            return False
        return self.enabled() == bool(enabled)


def select_boost(root="/"):
    """Pick the CPU-boost strategy: AMD cpufreq/boost, else Intel no_turbo, else Null."""
    for backend in (AmdBoost(root), IntelBoost(root)):
        if backend.supported:
            return backend
    return NullBoost()


class CoreControl:
    """Number of active PHYSICAL cores via `cpuN/online`. Cores are grouped by
    `topology/core_id` (SMT siblings share one), so this counts/keeps whole cores,
    independent of the SMT toggle. cpu0 has no `online` node (the kernel forbids
    offlining it) → its core is always kept, so the minimum is 1 core.

    Writing needs root. `set()` reads the result back: if the kernel clamps a write,
    the reported active count reflects reality, not the request."""

    def __init__(self, root="/", *, read_only=False):
        self._base = os.path.join(root, _CPU)
        self._known_core_ids = {}
        self._found_offline = []
        if read_only:
            self._cores = {}
            self.max_cores = None
            self.supported = False
            return
        self._arm = device_tree.is_arm(root)
        # The kernel drops the topology and frequency policy of an offline CPU, so all of
        # them are online until `restore_offline`.
        self._found_offline = self._online_all_present()
        # {core_id: [cpu_index, ...]} ordered by core_id (lowest = kept first).
        self._cores = self._map()
        self.max_cores = len(self._cores) or None
        # Toggleable only if there's more than one core AND at least one online node
        # to write (cpu0-only trees expose nothing to change).
        self.supported = bool(self.max_cores and self.max_cores > 1
                              and any(map(can_write, glob.glob(
                                  os.path.join(self._base, "cpu[0-9]*", "online")))))

    def restore_offline(self):
        """Leave the CPUs that were offline at start as whoever limited them wanted."""
        if self._found_offline:
            self.topology()
        for path in self._found_offline:
            write_str(path, 0)
        self._found_offline = []

    def topology(self):
        """Observe physical groups and live threads without onlining any CPU."""
        online = read_cpu_list(os.path.join(self._base, "online"))
        if online is None:
            return dict(cores=None, active_cores=None, active_threads=None, core_threads=None)
        present = read_cpu_list(os.path.join(self._base, "present"))
        tracked = (present or set()) | online

        # The kernel removes topology attributes from offline CPUs. Retain only
        # identities we have read for CPUs that are still present.
        known = {cpu: core for cpu, core in self._known_core_ids.items() if cpu in tracked}
        for cpu in online - known.keys():
            path = os.path.join(self._base, f"cpu{cpu}", "topology")
            identity = tuple(
                read_int(os.path.join(path, name))
                for name in ("physical_package_id", "die_id", "cluster_id", "core_id")
            )
            core_id = identity[-1]
            if core_id is not None and core_id >= 0:
                known[cpu] = identity
        self._known_core_ids = known

        groups = defaultdict(set)
        for cpu, core in known.items():
            groups[core].add(cpu)
        rows = [
            {"present": len(group), "online": len(group & online)}
            for group in sorted(groups.values(), key=min)
        ]
        active_known = online <= known.keys()
        all_present_known = active_known and present == known.keys()
        return {
            "cores": len(rows) if all_present_known else None,
            "active_cores": sum(row["online"] > 0 for row in rows) if active_known else None,
            "active_threads": len(online),
            "core_threads": rows if active_known else None,
        }

    def _online_all_present(self):
        """Write 1 to every offlined cpuN/online node (cpu0 has none — always online)."""
        offline = [p for p in glob.glob(os.path.join(self._base, "cpu[0-9]*", "online")) if read_int(p) == 0]
        for path in offline:
            write_str(path, 1)
        return offline

    def _map(self):
        if not self._arm:
            by_core = {}
            for p in glob.glob(os.path.join(self._base, "cpu[0-9]*", "topology", "core_id")):
                match = re.search(r"cpu(\d+)", p)
                cid = read_int(p)
                if match and cid is not None:
                    by_core.setdefault(cid, []).append(int(match.group(1)))
            return dict(sorted(by_core.items()))
        capacity = {}
        m = {}
        for p in glob.glob(os.path.join(self._base, "cpu[0-9]*", "topology", "core_id")):
            match = re.search(r"cpu(\d+)", p)
            cid = read_int(p)
            if match and cid is not None:
                idx = int(match.group(1))
                cluster = read_int(os.path.join(self._base, f"cpu{idx}", "topology", "cluster_id"))
                m.setdefault((cluster or 0, cid), []).append(idx)
                cap = read_int(os.path.join(self._base, f"cpu{idx}", "cpu_capacity"))
                if cap is not None:
                    capacity[idx] = cap
        cores = sorted(m.values(), key=min)
        if capacity:
            # big.LITTLE: keep cpu0's core (it cannot go offline), then the most
            # capable cores, so a lower count sheds the weakest cores first.
            first = [c for c in cores if 0 in c]
            rest = sorted((c for c in cores if 0 not in c),
                          key=lambda c: (-max(capacity.get(i, 0) for i in c), min(c)))
            cores = first + rest
        return dict(enumerate(cores))

    def _online_path(self, idx):
        return os.path.join(self._base, f"cpu{idx}", "online")

    def _is_online(self, idx):
        v = read_int(self._online_path(idx))
        return True if v is None else v == 1  # no node (cpu0) => always online

    def active(self):
        """Count physical cores with at least one online logical CPU."""
        return sum(1 for idxs in self._cores.values()
                   if any(self._is_online(i) for i in idxs))

    def set(self, n):
        if not self.supported:
            return False
        n = max(1, min(self.max_cores, int(n)))  # always keep cpu0's core
        for pos, idxs in enumerate(self._cores.values()):
            want_on = pos < n
            for i in idxs:
                write_str(self._online_path(i), 1 if want_on else 0)  # cpu0 no-node write no-ops
        return self.active() == n
