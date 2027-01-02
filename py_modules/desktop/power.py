PRESETS = {
    "silent": (15, 55),
    "balanced": (23, 80),
    "performance": (30, 110),
}

CPU_POLICIES = {
    "silent": "low-power",
    "balanced": "balanced",
    "performance": "performance",
}


class _NoCpuPolicy:
    supported = False

    def state(self):
        return None

    def set(self, mode):
        return {"ok": False, "applied": None}

    def restore(self, target=None):
        return {"ok": True, "applied": None}


def handoff_cpu_ceiling_w(state, boot_id=None) -> int | None:
    """Firmware PL1 captured by a desktop handoff earlier in this boot, so a plugin
    restart never mistakes its own lowered limit for the firmware ceiling."""
    if not isinstance(state, dict) or state.get("version") != 1:
        return None
    boot_id = boot_id or DesktopPowerCoordinator._read_boot_id()
    baseline = state.get("baseline")
    if not boot_id or state.get("boot_id") != boot_id or not isinstance(baseline, dict):
        return None
    cpu_uw = baseline.get("cpu_uw")
    if not isinstance(cpu_uw, dict):
        return None
    watts = {rail: value // 1_000_000 for rail, value in cpu_uw.items()
             if isinstance(value, int) and not isinstance(value, bool)
             and 0 < value // 1_000_000 <= 2000}
    if baseline.get("cpu_method") not in (None, "intel-rapl", "ryzen-smu", "ryzenadj-desktop"):
        return None
    if "stapm" in watts:
        return max(watts["stapm"], watts.get("slow", 0))
    return min(watts.values()) if watts else None


class DesktopPowerCoordinator:
    """Atomic owner for separate CPU package and discrete-GPU power limits."""

    def __init__(
        self,
        cpu_backend,
        gpu_cap,
        cpu_policy=None,
        persisted_state=None,
        persist_state=None,
        boot_id=None,
        device_key=None,
        legacy_device_keys=None,
        firmware_relative=False,
    ) -> None:
        self._cpu = cpu_backend
        self._gpu = gpu_cap
        self._cpu_policy = cpu_policy or _NoCpuPolicy()
        self._persist_state = persist_state
        self._boot_id = boot_id or self._read_boot_id()
        self._device_key = device_key
        self._legacy_device_keys = frozenset(
            key for key in (legacy_device_keys or ()) if isinstance(key, str)
        )
        self._baseline = None
        self._durable_state_reason = None
        self._cpu_owned = False
        self._policy_owned = False
        self._gpu_owned = False
        self._active = False
        self._mode = "free"
        self._targets = {"cpu": None, "gpu": None}
        # Unknown desktops: ranges and presets come from what the CPU and GPU
        # firmware report, never from the Steam Machine's fixed watts.
        self._firmware_relative = bool(firmware_relative)
        self._follow_cpu_baseline()
        self._load_persisted_state(persisted_state)

    @property
    def cpu_backend(self):
        return self._cpu

    def can_replace_cpu_backend(self) -> bool:
        return not self._cpu_owned

    def replace_cpu_backend(self, backend) -> bool:
        if not self.can_replace_cpu_backend():
            return False
        self._cpu = backend
        self._follow_cpu_baseline()
        return True

    def _follow_cpu_baseline(self) -> None:
        if hasattr(self._cpu, "on_rebase"):
            self._cpu.on_rebase = self._rebase_cpu

    def _rebase_cpu(self, raw) -> None:
        """The machine's own CPU values changed while a limit was held: another clock range
        chosen by the user, or other firmware limits after plugging in."""
        if not self._cpu_owned or not raw:
            return
        baseline = {**self._baseline, "cpu_uw": {**(self._baseline.get("cpu_uw") or {}), **raw}}
        if self._valid_baseline(baseline) and self._persist_ownership(baseline):
            self._baseline = baseline

    @staticmethod
    def _read_boot_id():
        try:
            with open("/proc/sys/kernel/random/boot_id") as handle:
                value = handle.read().strip()
        except OSError:
            return None
        return value or None

    @staticmethod
    def _valid_positive_int(value):
        return not isinstance(value, bool) and isinstance(value, int) and value > 0

    @classmethod
    def _valid_baseline(cls, baseline):
        if not isinstance(baseline, dict) or not (
            {"cpu_w", "cpu_policy", "gpu_uw"} <= set(baseline)
            <= {"cpu_w", "cpu_uw", "cpu_method", "cpu_policy", "gpu_uw", "gpu_id"}
        ):
            return False
        cpu_uw = baseline.get("cpu_uw")
        if cpu_uw is not None and not (
            isinstance(cpu_uw, dict) and cpu_uw
            and all(isinstance(k, str) and cls._valid_positive_int(v)
                    for k, v in cpu_uw.items())
        ):
            return False
        cpu_w = baseline.get("cpu_w")
        policy = baseline.get("cpu_policy")
        gpu_uw = baseline.get("gpu_uw")
        return (
            (cpu_w is None or cls._valid_positive_int(cpu_w))
            and (policy is None or isinstance(policy, str) and bool(policy.strip()))
            and (gpu_uw is None or cls._valid_positive_int(gpu_uw))
            and (baseline.get("cpu_method") is None or isinstance(baseline["cpu_method"], str))
            and any(baseline[key] is not None for key in ("cpu_w", "cpu_policy", "gpu_uw"))
        )

    def _payload(self, baseline):
        if baseline is None:
            return None
        return {
            "version": 1,
            "boot_id": self._boot_id,
            "device_key": self._device_key,
            "baseline": dict(baseline),
        }

    def _persist_ownership(self, baseline) -> bool:
        if not callable(self._persist_state):
            return True
        try:
            self._persist_state(self._payload(baseline))
            return True
        except Exception:  # noqa: BLE001
            self._durable_state_reason = "ownership_persist_failed"
            return False

    def _set_baseline(self, baseline) -> None:
        self._baseline = dict(baseline) if baseline is not None else None
        self._cpu_owned = bool(baseline and baseline.get("cpu_w") is not None)
        self._policy_owned = bool(
            baseline and baseline.get("cpu_policy") is not None)
        self._gpu_owned = bool(baseline and baseline.get("gpu_uw") is not None)
        self._active = self._cpu_owned or self._policy_owned or self._gpu_owned

    def _load_persisted_state(self, state) -> None:
        if state is None:
            return
        state_device_key = state.get("device_key") if isinstance(state, dict) else None
        if (
            not isinstance(state, dict)
            or state.get("version") != 1
            or not self._boot_id
            or state.get("boot_id") != self._boot_id
            or (
                state_device_key != self._device_key
                and state_device_key not in self._legacy_device_keys
            )
        ):
            self._durable_state_reason = "ownership_state_stale"
            self._persist_ownership(None)
            return
        baseline = state.get("baseline")
        if not self._valid_baseline(baseline):
            self._durable_state_reason = "ownership_state_invalid"
            return
        if baseline.get("gpu_id") not in (None, getattr(self._gpu, "identity", None)):
            # Another card took its place, and the limit went away with the one that left.
            baseline = {**baseline, "gpu_uw": None, "gpu_id": None}
            if not self._valid_baseline(baseline):
                self._persist_ownership(None)
                return
        self._set_baseline(baseline)
        adopt = getattr(self._cpu, "adopt", None)
        if callable(adopt) and self._cpu_owned and self._available("cpu"):
            adopt(baseline.get("cpu_uw"))

    def _capture_baseline(self, components):
        """The machine's own values for `components`, on top of the ones already captured."""
        baseline = dict(self._baseline or {"cpu_w": None, "cpu_policy": None, "gpu_uw": None})
        for component in components:
            if component == "policy":
                value = baseline["cpu_policy"] = self._cpu_policy.state()
            elif component == "gpu":
                capture = getattr(self._gpu, "capture", None)
                value = baseline["gpu_uw"] = capture() if callable(capture) else None
                if identity := getattr(self._gpu, "identity", None):
                    baseline["gpu_id"] = identity
            else:
                value = self._cpu.read_applied()
                if value is None and getattr(self._cpu, "averaged", False):
                    value = self._cpu_bounds()[1]  # nothing held yet: what is given back is the clock
                baseline["cpu_w"] = value
                baseline["cpu_method"] = getattr(self._cpu, "name", None)
                capture = getattr(self._cpu, "capture_limit_uw", None)
                if callable(capture):
                    raw = capture()
                    if raw is None:
                        return None
                    baseline["cpu_uw"] = raw
            if value is None:
                return None
        return baseline if self._valid_baseline(baseline) else None

    def _available(self, component) -> bool:
        if component == "policy":
            return bool(self._cpu_policy.supported)
        if component == "gpu":
            return bool(self._gpu.supported)
        method = (self._baseline or {}).get("cpu_method")
        return bool(getattr(self._cpu, "supported", False)) and (
            method is None or method == getattr(self._cpu, "name", None))

    def _owned(self) -> set:
        return {name for name, owned in (
            ("cpu", self._cpu_owned), ("policy", self._policy_owned), ("gpu", self._gpu_owned)) if owned}

    def _ensure_ownership(self, components):
        if self._durable_state_reason == "ownership_state_invalid":
            return False, "desktop ownership state invalid"
        if callable(self._persist_state) and (not self._boot_id or not self._device_key):
            return False, "desktop ownership identity unavailable"
        if not all(self._available(component) for component in components):
            return False, "desktop ownership surface unavailable"
        missing = [component for component in components if component not in self._owned()]
        if not missing:
            return True, None
        baseline = self._capture_baseline(missing)
        if baseline is None:
            return False, "desktop baseline unavailable"
        if not self._persist_ownership(baseline):
            return False, "desktop ownership persist failed"
        self._set_baseline(baseline)
        self._durable_state_reason = None
        return True, None

    def _cpu_bounds(self) -> tuple[int, int]:
        if (self._firmware_relative or getattr(self._cpu, "averaged", False)) and getattr(
                self._cpu, "supported", False):
            limits = self._cpu.get_limits()
            return limits.min_w, limits.max_ac_w
        return 4, 30

    def _presets(self, gpu: dict) -> dict:
        if not self._firmware_relative:
            return PRESETS
        cpu_min, cpu_max = self._cpu_bounds()
        gpu_min = gpu.get("min_w")
        gpu_ref = gpu.get("default_w") or gpu.get("max_w")

        def cpu_at(fraction):
            return max(cpu_min, round(cpu_max * fraction))

        def gpu_at(fraction):
            if gpu_min is None or gpu_ref is None:
                return None
            return round(gpu_min + (gpu_ref - gpu_min) * fraction)

        return {
            "silent": (cpu_at(0.5), gpu_at(0.0)),
            "balanced": (cpu_at(0.75), gpu_at(0.5)),
            "performance": (cpu_max, gpu_at(1.0)),
        }

    def state(self) -> dict:
        gpu = self._gpu.state()
        cpu_min, cpu_max = self._cpu_bounds()
        return {
            "supported": bool(
                getattr(self._cpu, "supported", False)
                or self._cpu_policy.supported
                or gpu["supported"]
            ),
            "cpu_supported": bool(getattr(self._cpu, "supported", False)),
            "cpu_averaged": bool(getattr(self._cpu, "averaged", False)),
            "cpu_status": getattr(self._cpu, "status", None),
            "gpu_reason": None if gpu["supported"] else getattr(self._gpu, "reason", None) or "unavailable",
            "cpu_policy_supported": bool(self._cpu_policy.supported),
            "cpu_policy": self._cpu_policy.state(),
            "gpu_supported": bool(gpu["supported"]),
            "mode": self._mode,
            "cpu_w": self._cpu.read_applied() if getattr(self._cpu, "supported", False) else None,
            "gpu_w": gpu["current_w"],
            "cpu_min_w": cpu_min,
            "cpu_max_w": cpu_max,
            "gpu_min_w": gpu["min_w"],
            "gpu_max_w": gpu["max_w"],
            "presets": {
                key: {
                    "cpu_w": cpu if getattr(self._cpu, "supported", False)
                    and not getattr(self._cpu, "averaged", False) else None,
                    "cpu_policy": CPU_POLICIES[key] if self._cpu_policy.supported else None,
                    "gpu_w": gpu_w if gpu["supported"] else None,
                }
                for key, (cpu, gpu_w) in self._presets(gpu).items()
            },
        }

    def diagnostics(self) -> dict:
        details = getattr(self._cpu, "diagnostics", None)
        return {
            **self.state(),
            "cpu_method": getattr(self._cpu, "name", None),
            "cpu_details": details() if callable(details) else None,
            "cpu_probe": list(getattr(self._cpu, "probe_trace", ()) or ()),
            "gpu_method": getattr(self._gpu, "name", None),
            "owned": sorted(self._owned()),
        }

    def apply(self, mode: str) -> dict:
        if mode == "free":
            return self.restore()
        values = self._presets(self._gpu.state()).get(mode)
        if values is None:
            return self._result(False, "unknown desktop power mode")
        return self._apply_preset(*values, mode=mode)

    def apply_custom(self, cpu_w: int | None, gpu_w: int | None) -> dict:
        """Set either limit on its own. None leaves that component exactly as it is, and
        a component that fails never takes the other one down with it."""
        wanted = []
        if cpu_w is not None and getattr(self._cpu, "supported", False):
            low, high = self._cpu_bounds()
            wanted.append(("cpu", max(low, min(high, int(cpu_w)))))
        if gpu_w is not None and self._gpu.supported:
            gpu = self._gpu.state()
            if gpu["min_w"] is None or gpu["max_w"] is None:
                wanted.append(("gpu", None))
            else:
                wanted.append(("gpu", max(gpu["min_w"], min(gpu["max_w"], int(gpu_w)))))
        if not wanted:
            return self._result(False, "desktop power control unavailable")
        failures, applied = [], []
        for component, target in wanted:
            if target is None:
                failures.append("GPU TGP bounds unavailable")
                continue
            owned, detail = self._ensure_ownership([component])
            if owned:
                owned, detail = self._write(component, target)
                if not owned:
                    detail = self._failure_detail(detail, self._restore_owned({component}))
            if owned:
                applied.append(component)
            else:
                failures.append(detail)
        if self._active:
            self._mode = "custom"
        return {**self._result(not failures, "; ".join(failures) or "applied"), "applied": applied}

    def _write(self, component, target) -> tuple[bool, str]:
        self._active = True
        if component == "policy":
            result = self._cpu_policy.set(target)
            return bool(result.get("ok")), "CPU platform profile readback failed"
        if component == "cpu":
            result = self._cpu.set_tdp(int(target), True)
            ok, detail, applied = result.ok, result.detail, result.applied_w
        else:
            result = self._gpu.set_watts(int(target))
            ok, detail, applied = result.get("ok"), result.get("detail", "GPU apply failed"), result.get("applied_w")
        if ok:
            self._targets[component] = target if applied is None else applied
        return bool(ok), detail

    def _result(self, ok, detail) -> dict:
        return {
            "ok": bool(ok), "mode": self._mode,
            "cpu_w": self._cpu.read_applied() if getattr(self._cpu, "supported", False) else None,
            "gpu_w": self._gpu.state()["current_w"],
            "targets": dict(self._targets), "detail": detail,
        }

    def _apply_preset(self, cpu_w: int, gpu_w: int | None, mode: str) -> dict:
        # The profile goes first: changing it can make the firmware rewrite the watts.
        # A measured average is only held when asked for by hand; a mode lets go of it.
        averaged = getattr(self._cpu, "averaged", False)
        if averaged and self._cpu_owned and not self._restore_owned({"cpu"})["ok"]:
            return self._result(False, "desktop power restore failed")
        writes = [(component, target) for component, target in (
            ("policy", CPU_POLICIES[mode]), ("cpu", cpu_w), ("gpu", gpu_w))
            if (self._available(component) or component in self._owned())
            and not (component == "cpu" and averaged)]
        if not writes:
            return self._result(False, "desktop power control unavailable")
        owned, detail = self._ensure_ownership([component for component, _ in writes])
        if not owned:
            return self._result(False, detail)
        for component, target in writes:
            self._mode = mode
            ok, detail = (False, "GPU TGP bounds unavailable") if target is None else self._write(component, target)
            if not ok:
                rollback = self._restore_owned()
                return self._result(False, self._failure_detail(detail, rollback))
        applied = {component for component, _ in writes}
        detail = "applied"
        if "cpu" not in applied:
            detail = ("applied (CPU policy + GPU; CPU watts unavailable)" if "policy" in applied
                      else "applied (GPU only; CPU watts unavailable)")
        elif "gpu" not in applied:
            detail = "applied (CPU only; GPU TGP unavailable)"
        return self._result(True, detail)

    @staticmethod
    def _failure_detail(detail: str, rollback: dict) -> str:
        return detail if rollback["ok"] else f"{detail}; rollback pending"

    def _restore_owned(self, components=None) -> dict:
        """Give back the captured values. A component that does not take its own stays owned,
        so the next attempt still knows what to write."""
        baseline = dict(self._baseline or {})
        pending = self._owned() & set(components or ("cpu", "policy", "gpu"))
        done = {"cpu": True, "policy": True, "gpu": True}
        if "gpu" in pending:
            done["gpu"] = bool(self._gpu.restore(baseline.get("gpu_uw")).get("ok"))
        if "policy" in pending:
            done["policy"] = bool(self._cpu_policy.restore(baseline.get("cpu_policy")).get("ok"))
        if "cpu" in pending:
            done["cpu"] = self._available("cpu") and self._restore_cpu(baseline)
        hardware_ok = all(done.values())
        left = dict(baseline)
        for component, keys in (("cpu", ("cpu_w", "cpu_uw", "cpu_method")),
                                ("policy", ("cpu_policy",)), ("gpu", ("gpu_uw", "gpu_id"))):
            if component in pending and done[component]:
                self._targets[component] = None
                for key in keys:
                    left[key] = None
        left = {key: value for key, value in left.items()
                if value is not None or key in ("cpu_w", "cpu_policy", "gpu_uw")}
        if not any(value is not None for value in left.values()):
            left = None
        cleared = self._persist_ownership(left)
        if cleared:
            self._set_baseline(left)
            if left is None:
                self._mode = "free"
                self._durable_state_reason = None
        return {"ok": hardware_ok and cleared, "cpu_ok": done["cpu"],
                "policy_ok": done["policy"], "gpu_ok": done["gpu"],
                "ownership_ok": cleared if hardware_ok else None}

    def _restore_cpu(self, baseline) -> bool:
        raw = baseline.get("cpu_uw")
        restore_raw = getattr(self._cpu, "restore_limit_uw", None)
        if raw is not None and callable(restore_raw):
            return bool(restore_raw(raw))
        watts = baseline.get("cpu_w")
        return watts is not None and bool(self._cpu.set_tdp(int(watts), True).ok)

    def restore(self) -> dict:
        if self._durable_state_reason == "ownership_state_invalid":
            return {"ok": False, "mode": self._mode, "cpu_w": None,
                    "gpu_w": None, "detail": "desktop ownership state invalid"}
        if not self._active:
            self._mode = "free"
            return {"ok": True, "mode": "free", "cpu_w": None,
                    "gpu_w": None, "detail": "already free"}
        result = self._restore_owned()
        return {"ok": result["ok"], "mode": self._mode,
                "cpu_w": self._cpu.read_applied() if self._cpu.supported else None,
                "gpu_w": self._gpu.state()["current_w"],
                "detail": "restored" if result["ok"] else "desktop power restore failed"}
