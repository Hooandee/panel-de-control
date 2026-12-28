"""Black box for hard freezes. A frozen device loses the last minutes of the system
journal (journald syncs every few minutes) and of Panel's own diary (flushed, not
synced), so a forced reboot leaves no trace of how the machine died.

Every few seconds a small file is rewritten and fsynced with the last samples of
memory pressure, GPU load, the Steam client's memory and Panel's last diary lines.
A clean stop marks it; at the next start an unmarked file is set aside as the
record of an unclean end.
"""
from __future__ import annotations

import collections
import functools
import glob
import json
import os
import threading
import time
from typing import Any, Callable

_FILE = "pulse.json"
_UNCLEAN_PREFIX = "pulse-unclean-"
_KEEP_UNCLEAN = 4
_MAX_FILE_BYTES = 24_000
_STOP_WAIT_S = 0.5
_MAX_SCREENS = 4
_LIFECYCLE_KEPT = 4
_LIFECYCLE_EVENT_CHARS = 40
# Steps marked around hardware writes (resume re-apply): the last one names the write a
# freeze interrupted. Each mark is synced before the write it announces starts.
_MARKS_KEPT = 16
_MARK_STEP_CHARS = 40
_MARK_DETAIL_KEYS = 6
_MARK_DETAIL_CHARS = 48
_WATCHED_PROCESSES = ("steamwebhelper", "steam", "gamescope", "gamescope-wl", "python3", "PluginLoader", "Panel de Contro")


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def boot_id(root: str = "/") -> str | None:
    value = _read(os.path.join(root, "proc/sys/kernel/random/boot_id"))
    return value.strip() if value else None


def _meminfo(root: str) -> dict:
    text = _read(os.path.join(root, "proc/meminfo")) or ""
    values = {}
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[name] = int(parts[0]) // 1024
    return {
        "total_mb": values.get("MemTotal"),
        "avail_mb": values.get("MemAvailable"),
        "swap_free_mb": values.get("SwapFree"),
        "swap_total_mb": values.get("SwapTotal"),
    }


def _pressure(root: str, resource: str) -> float | None:
    text = _read(os.path.join(root, "proc/pressure", resource)) or ""
    for line in text.splitlines():
        if line.startswith("some "):
            for field in line.split():
                if field.startswith("avg10="):
                    try:
                        return float(field[6:])
                    except ValueError:
                        return None
    return None


def _number(path: str) -> int | None:
    value = _read(path)
    try:
        return int(value.strip()) if value else None
    except ValueError:
        return None


def _gpu(root: str) -> dict | None:
    for device in sorted(glob.glob(os.path.join(root, "sys/class/drm/card*/device"))):
        busy = _number(os.path.join(device, "gpu_busy_percent"))
        if busy is None:
            continue
        vram = _number(os.path.join(device, "mem_info_vram_used"))
        vram_total = _number(os.path.join(device, "mem_info_vram_total"))
        gtt = _number(os.path.join(device, "mem_info_gtt_used"))
        level = (_read(os.path.join(device, "power_dpm_force_performance_level")) or "").strip()
        return {
            "busy": busy,
            # "manual" = a pinned clock window (Panel or Steam), which the kernel restores on resume.
            "level": level[:16] or None,
            "vram_mb": vram // 1048576 if vram is not None else None,
            "vram_total_mb": vram_total // 1048576 if vram_total is not None else None,
            "gtt_mb": gtt // 1048576 if gtt is not None else None,
        }
    return None


def _screens(root: str) -> dict | None:
    """Kernel DPMS of each connected display ("On"/"Off"): gamescope switches the panel
    through DRM, so this is the screen's real state whoever turned it off."""
    screens = {}
    for connector in sorted(glob.glob(os.path.join(root, "sys/class/drm/card*-*"))):
        if (_read(os.path.join(connector, "status")) or "").strip() != "connected":
            continue
        state = (_read(os.path.join(connector, "dpms")) or "").strip()
        name = os.path.basename(connector).split("-", 1)[-1]
        screens[name[:24]] = state[:8] or None
        if len(screens) >= _MAX_SCREENS:
            break
    return screens or None


def _process_stats(root: str) -> dict[int, tuple[str, list[str]]]:
    """Name and stat fields after it, by pid. Reading every process is the costliest part of a sample."""
    stats = {}
    for entry in sorted(glob.glob(os.path.join(root, "proc/[0-9]*"))):
        head, end, rest = (_read(os.path.join(entry, "stat")) or "").rpartition(")")
        if end and "(" in head:
            stats[int(os.path.basename(entry))] = head.split("(", 1)[1], rest.split()
    return stats


def _processes(stats: dict) -> dict:
    page_kb = os.sysconf("SC_PAGE_SIZE") // 1024
    usage: dict[str, dict] = {}
    for name, fields in stats.values():
        if name not in _WATCHED_PROCESSES or len(fields) < 22:
            continue
        slot = usage.setdefault(name, {"n": 0, "rss_mb": 0})
        slot["n"] += 1
        slot["rss_mb"] += int(fields[21]) * page_kb // 1024
    return usage


class ProcessSampler:
    def __init__(self, root: str = "/", *, clock=time.monotonic, ticks_per_second=None):
        self.root = root
        self.clock = clock
        self.hz = ticks_per_second or os.sysconf("SC_CLK_TCK")
        self.previous: dict = {}
        self.previous_at: float | None = None

    def sample(self, stats: dict | None = None) -> dict:
        if stats is None:
            stats = _process_stats(self.root)
        now = self.clock()
        elapsed = now - self.previous_at if self.previous_at is not None else None
        current = {}
        names = {}
        rows = []
        for pid, (raw_name, fields) in list(stats.items())[:4096]:
            try:
                born, ticks = int(fields[19]), int(fields[11]) + int(fields[12])
            except (ValueError, IndexError):
                continue
            name = raw_name if raw_name in (*_WATCHED_PROCESSES, "MainThread", "wineserver") else "other"
            current[pid] = (born, ticks)
            names[pid] = name
            previous = self.previous.get(pid)
            if elapsed is None or elapsed <= 0 or previous is None or previous[0] != born:
                continue
            delta = ticks - previous[1]
            if delta < 0:
                continue
            rows.append({"pid": pid, "name": name, "cpu_pct": round(delta / self.hz / elapsed * 100, 1)})
        self.previous, self.previous_at = current, now
        top = sorted((row for row in rows if row["cpu_pct"] > 0), key=lambda row: row["cpu_pct"], reverse=True)[:5]
        for row in top:
            row["steam_appid"] = None
            try:
                with open(os.path.join(self.root, "proc", str(row["pid"]), "environ"), "rb") as handle:
                    env = handle.read(65536)
                stat = _read(os.path.join(self.root, "proc", str(row["pid"]), "stat")) or ""
                try:
                    born = int(stat[stat.rindex(")") + 2:].split()[19])
                except (ValueError, IndexError):
                    continue
                if born != current[row["pid"]][0]:
                    continue
                for field in env.split(b"\0")[:-1]:
                    key, _, value = field.partition(b"=")
                    if key == b"SteamAppId" and value.isdigit() and 0 < len(value) <= 20 and int(value) > 0:
                        row["steam_appid"] = value.decode("ascii")
                        break
            except OSError:
                pass
        return {
            "interval_s": round(elapsed, 3) if elapsed is not None and elapsed > 0 else None,
            "cpu_basis": "one_logical_cpu",
            "observed": len(current),
            "truncated": len(stats) > 4096,
            "top_cpu": top,
            "known_cpu_pct": {
                name: round(sum(row["cpu_pct"] for row in rows if row["name"] == name), 1)
                if len(stats) <= 4096 and any(row["name"] == name for row in rows)
                and sum(row["name"] == name for row in rows) == sum(value == name for value in names.values()) else None
                for name in _WATCHED_PROCESSES
            },
            "panel_cpu_pct": next((row["cpu_pct"] for row in rows if row["pid"] == os.getpid()), None),
        }


def performance_sample(root: str = "/") -> dict:
    base = os.path.join(root, "sys/devices/system/cpu/cpufreq")
    clocks = [_number(os.path.join(path, "scaling_cur_freq")) for path in sorted(glob.glob(os.path.join(base, "policy*")))[:256]]
    clocks = [value for value in clocks if value is not None]
    caps = []
    for chip in sorted(glob.glob(os.path.join(root, "sys/class/hwmon/hwmon*")))[:32]:
        name = (_read(os.path.join(chip, "name")) or "").strip()[:32]
        for path in sorted(glob.glob(os.path.join(chip, "power*_cap")))[:4]:
            value = _number(path)
            if value is not None:
                caps.append({"chip": name, "rail": os.path.basename(path), "uw": value})
            if len(caps) >= 8:
                break
        if len(caps) >= 8:
            break
    return {
        # Kernel's online CPU list ("0-3,6"): cores switched off across a suspend show here.
        "cpus_online": (_read(os.path.join(root, "sys/devices/system/cpu/online")) or "").strip()[:32] or None,
        "boost": _number(os.path.join(base, "boost")),
        "cpu_khz": {"min": min(clocks), "max": max(clocks)} if clocks else None,
        "power_caps_uw": caps,
    }


def system_sample(root: str = "/", stats: dict | None = None) -> dict:
    loadavg = (_read(os.path.join(root, "proc/loadavg")) or "").split()
    uptime = (_read(os.path.join(root, "proc/uptime")) or "").split()
    return {
        "up": float(uptime[0]) if uptime else None,
        "load1": float(loadavg[0]) if loadavg else None,
        **_meminfo(root),
        "psi_mem": _pressure(root, "memory"),
        "psi_io": _pressure(root, "io"),
        "psi_cpu": _pressure(root, "cpu"),
        "gpu": _gpu(root),
        "screen": _screens(root),
        "proc": _processes(_process_stats(root) if stats is None else stats),
        "smt_active": {"0": False, "1": True}.get(
            (_read(os.path.join(root, "sys/devices/system/cpu/smt/active")) or "").strip()
        ),
        "performance": performance_sample(root),
    }


def _full_sample(processes: ProcessSampler) -> dict:
    stats = _process_stats(processes.root)
    return {**system_sample(processes.root, stats), "process_cpu": processes.sample(stats)}


def _encode(payload: dict) -> str:
    """Oldest samples go first until the file fits: it is rewritten and synced every few
    seconds for as long as Panel runs."""
    samples = list(payload.get("samples") or [])
    while True:
        text = json.dumps({**payload, "samples": samples}, separators=(",", ":"), default=str)
        if len(text) <= _MAX_FILE_BYTES or not samples:
            return text
        samples = samples[1:]


def _write_synced(path: str, payload: dict) -> None:
    temporary = f"{path}.tmp"
    text = _encode(payload)
    with open(temporary, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


class Pulse:
    def __init__(
        self,
        directory: str,
        *,
        context: Callable[[], dict] | None = None,
        recent: Callable[[], list] | None = None,
        lifecycle: Callable[[], list] | None = None,
        on_unclean: Callable[[dict], None] | None = None,
        on_sample: Callable[[dict], None] | None = None,
        sample: Callable[[], dict] | None = None,
        interval_s: float = 10.0,
        keep: int = 12,
        clock: Callable[[], float] = time.time,
        current_boot: Callable[[], str | None] = boot_id,
    ) -> None:
        self.directory = directory
        self._context = context
        self._recent = recent
        self._lifecycle = lifecycle
        self._on_unclean = on_unclean
        self._on_sample = on_sample
        self._sample = sample or functools.partial(_full_sample, ProcessSampler())
        self._interval_s = interval_s
        self._samples: collections.deque = collections.deque(maxlen=keep)
        self._clock = clock
        self._boot = current_boot()
        self._started = clock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._write_lock = threading.Lock()
        self._marks: collections.deque = collections.deque(maxlen=_MARKS_KEPT)
        self._wake = threading.Event()
        self._fast_until = 0.0
        self._fast_interval_s = interval_s
        self.write_failures = 0

    @property
    def path(self) -> str:
        return os.path.join(self.directory, _FILE)

    def set_aside_previous(self) -> dict | None:
        """Keeps the previous run's file when it ended without a clean stop and
        returns how it ended."""
        previous = _load(self.path)
        if previous is None or previous.get("stopped") or self._still_running(previous):
            return None
        try:
            end = summarize_unclean(previous, self._boot)
            name = f"{_UNCLEAN_PREFIX}{int(end['last_t'] or previous.get('started') or self._clock())}.json"
            _write_synced(os.path.join(self.directory, name), {**previous, "end": end})
            os.remove(self.path)
        except Exception:  # noqa: BLE001
            self.write_failures += 1
            return None
        _prune(self.directory)
        return end

    def _still_running(self, previous: dict) -> bool:
        """Decky can start a second instance while the first is still alive: its live
        file is not an unclean end."""
        pid = previous.get("pid")
        if previous.get("boot") != self._boot or not isinstance(pid, int) or pid == os.getpid():
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass
        return True

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._run, name="pdc-pulse", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Called from the event loop while Decky unloads: waits briefly, never on a
        slow disk."""
        self._stop.set()
        self._wake.set()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(_STOP_WAIT_S)
        self._persist(stopped=True, wait_s=_STOP_WAIT_S)

    def mark(self, step: str, *, sync: bool = True, **detail: Any) -> None:
        """Records a step. sync=True (worker threads, right before a hardware write)
        persists before returning; from the event loop pass sync=False and the pulse
        thread writes it at once, without sampling."""
        entry: dict[str, Any] = {"t": round(self._clock(), 2), "step": str(step)[:_MARK_STEP_CHARS]}
        for key, value in list(detail.items())[:_MARK_DETAIL_KEYS]:
            entry[str(key)[:24]] = value if isinstance(value, (bool, int, float)) or value is None else str(value)[:_MARK_DETAIL_CHARS]
        self._marks.append(entry)
        if sync:
            self._persist(stopped=False)
        else:
            self._wake.set()

    def burst(self, seconds: float, interval_s: float = 2.0) -> None:
        """Samples every interval_s for the next seconds (after a resume, a freeze
        within seconds is otherwise dated to a 10 s window)."""
        self._fast_until = max(self._fast_until, self._clock() + seconds)
        self._fast_interval_s = min(self._interval_s, interval_s)
        self._wake.set()

    def _next_wait(self) -> float:
        return self._fast_interval_s if self._clock() < self._fast_until else self._interval_s

    def tick(self) -> None:
        try:
            sample = {"t": round(self._clock(), 1), **self._sample()}
        except Exception as error:  # noqa: BLE001
            sample = {"t": round(self._clock(), 1), "error": type(error).__name__}
        if self._context is not None:
            try:
                sample["ctx"] = self._context()
            except Exception:  # noqa: BLE001
                pass
        self._samples.append(sample)
        self._persist(stopped=False)
        if self._on_sample is not None and not self._stop.is_set():
            try:
                self._on_sample(sample)
            except Exception:  # noqa: BLE001
                pass

    def _persist(self, *, stopped: bool, wait_s: float = -1) -> None:
        payload: dict[str, Any] = {
            "boot": self._boot,
            "pid": os.getpid(),
            "started": round(self._started, 1),
            "interval_s": self._interval_s,
            "stopped": stopped,
            "samples": list(self._samples),
            "marks": list(self._marks),
        }
        if self._recent is not None:
            try:
                payload["recent"] = self._recent()
            except Exception:  # noqa: BLE001
                pass
        if self._lifecycle is not None:
            try:
                payload["lifecycle"] = lifecycle_tail(self._lifecycle())
            except Exception:  # noqa: BLE001
                pass
        if not self._write_lock.acquire(timeout=wait_s):
            self.write_failures += 1
            return
        try:
            if not stopped and self._stop.is_set():
                return
            os.makedirs(self.directory, exist_ok=True)
            _write_synced(self.path, payload)
        except Exception:  # noqa: BLE001
            self.write_failures += 1
        finally:
            self._write_lock.release()

    def _run(self) -> None:
        end = self.set_aside_previous()
        if end is not None and self._on_unclean is not None:
            try:
                self._on_unclean(end)
            except Exception:  # noqa: BLE001
                self.write_failures += 1
        sample_due = True
        while True:
            if sample_due:
                self.tick()
            else:
                self._persist(stopped=False)
            deadline = time.monotonic() + self._next_wait()
            woke = self._wake.wait(max(0.0, deadline - time.monotonic()))
            self._wake.clear()
            if self._stop.is_set():
                return
            sample_due = not woke or time.monotonic() >= deadline


def lifecycle_tail(events: list) -> list:
    """The last lifecycle transitions as time and event name only: details live in the diary."""
    tail = []
    for event in list(events or [])[-_LIFECYCLE_KEPT:]:
        if isinstance(event, dict):
            tail.append({"t": event.get("t"), "event": str(event.get("event"))[:_LIFECYCLE_EVENT_CHARS]})
    return tail


def _load(path: str) -> dict | None:
    text = _read(path)
    if not text:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _unclean_files(directory: str) -> list[str]:
    return sorted(glob.glob(os.path.join(directory, f"{_UNCLEAN_PREFIX}*.json")))


def _prune(directory: str) -> None:
    for path in _unclean_files(directory)[:-_KEEP_UNCLEAN]:
        try:
            os.remove(path)
        except OSError:
            pass


def summarize_unclean(previous: dict, current_boot: str | None) -> dict:
    samples = previous.get("samples") or []
    last = samples[-1] if samples else {}
    return {
        "started": previous.get("started"),
        "last_t": last.get("t"),
        "ran_s": round(last["t"] - previous["started"], 1)
        if isinstance(last.get("t"), (int, float)) and isinstance(previous.get("started"), (int, float))
        else None,
        "system_rebooted": previous.get("boot") != current_boot if previous.get("boot") and current_boot else None,
        "last": last,
        "lifecycle": lifecycle_tail(previous["lifecycle"]) if isinstance(previous.get("lifecycle"), list) else None,
        "marks": list(previous["marks"])[-_MARKS_KEPT:] if isinstance(previous.get("marks"), list) else None,
    }


def report(directory: str) -> dict:
    """The live black box plus every kept unclean end, for the report bundle."""
    unclean = []
    for path in _unclean_files(directory):
        previous = _load(path)
        if previous is not None:
            unclean.append({**(previous.get("end") or {}), "samples": previous.get("samples"),
                            "recent": previous.get("recent")})
    return {"schema": 1, "current": _load(os.path.join(directory, _FILE)), "unclean": unclean}
