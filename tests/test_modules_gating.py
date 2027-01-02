import sys
import types

if "decky" not in sys.modules:
    _decky = types.ModuleType("decky")
    _decky.DECKY_PLUGIN_SETTINGS_DIR = "/tmp"
    _decky.DECKY_USER = "deck"
    _decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None
    )
    sys.modules["decky"] = _decky

import main
from battery.charge_limit import ChargeLimitBackend
from tdp_profiles import ProfileStore


def _plugin(disabled=None, telemetry=True, tdp_control=True):
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {
        "disabled_modules": list(disabled or []),
        "telemetry_enabled": telemetry,
        "tdp_control_enabled": tdp_control,
    }
    return p


def test_learning_gate_true_when_consumer_present():
    assert _plugin(telemetry=True)._learning_active() is True


def test_learning_gate_false_when_both_consumers_off():
    p = _plugin(disabled=["fans"], tdp_control=False, telemetry=True)
    assert p._learning_active() is False


def test_learning_gate_false_when_telemetry_off():
    assert _plugin(telemetry=False)._learning_active() is False


class _FakeChargeLimit(ChargeLimitBackend):
    supported = True

    def __init__(self):
        self.calls = []

    def get(self):
        return None

    def set(self, p):
        self.calls.append(("set", p))

    def disable(self):
        self.calls.append(("disable",))


def _plugin_cl(disabled=None):
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {
        "disabled_modules": list(disabled or []),
        "tdp_control_enabled": True,
        "telemetry_enabled": True,
        "charge_limit_enabled": True,
        "charge_limit_percent": 80,
    }
    p._charge_limit = _FakeChargeLimit()
    p._battery = types.SimpleNamespace(read=lambda: {})
    return p


def test_charge_limit_never_writes_when_system_disabled():
    p = _plugin_cl(disabled=["system"])
    p._apply_charge_limit()
    assert p._charge_limit.calls == []


def test_charge_limit_never_writes_when_its_module_is_disabled():
    p = _plugin_cl(disabled=["chargeLimit"])
    p._apply_charge_limit()
    assert p._charge_limit.calls == []


def test_pending_charge_limit_candidate_never_writes_when_module_is_disabled():
    p = _plugin_cl(disabled=["chargeLimit"])
    candidate = _FakeChargeLimit()
    p._charge_limit_candidate = candidate

    p._apply_pending_charge_limit_candidate()

    assert candidate.calls == []
    assert p._charge_limit_candidate is None


def test_charge_limit_applied_when_system_enabled():
    p = _plugin_cl()
    p._apply_charge_limit()
    assert ("set", 80) in p._charge_limit.calls


def test_disabling_system_invalidates_old_charge_limit_reconcile_without_writing():
    import asyncio

    p = _plugin_cl()
    p._init = lambda: None
    p._save = p._save_or_retry = lambda: None
    p._sync_sampler = lambda: None
    p._release_gpu_clock = lambda *_: asyncio.sleep(0)
    p._reapply_all = lambda on_ac=None: p._cancel_charge_limit_reconcile(
        "reapply", preserve_candidate=True
    )
    p._charge_limit_generation = 1
    p._charge_limit_reconcile_task = None
    p._charge_limit_history = []
    p._charge_limit_reconciliation = {}
    p._charge_limit_verify_delays = (0.0,)
    old_generation = p._charge_limit_generation

    async def scenario():
        await p.set_ui_module("system", True)
        await p._reconcile_charge_limit(old_generation, "test")

    asyncio.run(scenario())

    assert p._charge_limit_generation > old_generation
    assert p._charge_limit.calls == []
    assert p._charge_limit_reconciliation["status"] == "idle"
    assert p._charge_limit_reconciliation["reason"] == "module_disabled"
    assert p._charge_limit_reconciliation["writes"] == 0


def test_stale_system_disable_does_not_overwrite_new_charge_limit_generation():
    import asyncio

    p = _plugin_cl()
    p._init = lambda: None
    p._save = p._save_or_retry = lambda: None
    p._sync_sampler = lambda: None
    p._charge_limit_generation = 0
    p._charge_limit_reconcile_task = None
    p._charge_limit_history = []
    p._charge_limit_reconciliation = {}
    release_started = asyncio.Event()
    release_gpu = asyncio.Event()

    async def blocked_release(*_):
        release_started.set()
        await release_gpu.wait()

    p._release_gpu_clock = blocked_release
    p._reapply_all = lambda on_ac=None: p._cancel_charge_limit_reconcile(
        "reapply", preserve_candidate=True
    )

    async def scenario():
        stale_disable = asyncio.create_task(p.set_ui_module("system", True))
        await release_started.wait()
        await p.set_ui_module("system", False)
        current_candidate = _FakeChargeLimit()
        p._charge_limit_candidate = current_candidate
        p._publish_charge_limit_reconciliation(
            p._charge_limit_generation,
            "new_generation",
            "scheduled",
            0,
            0,
            None,
            "verification_pending",
        )
        release_gpu.set()
        await stale_disable
        return current_candidate

    current_candidate = asyncio.run(scenario())

    assert p._module_enabled("chargeLimit") is True
    assert p._charge_limit_candidate is current_candidate
    assert p._charge_limit_reconciliation["trigger"] == "new_generation"
    assert p._charge_limit_reconciliation["status"] == "scheduled"


class _FakeToggle:
    def __init__(self, supported=True, max_cores=8):
        self.supported = supported
        self.max_cores = max_cores
        self.calls = []
        self.value = max_cores

    def set(self, v):
        self.calls.append(v)
        self.value = v
        return True

    def active(self):
        return self.value

    def enabled(self):
        return bool(self.value)


def _plugin_cpu(disabled=None):
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {
        "disabled_modules": list(disabled or []),
        "tdp_control_enabled": True,
        "telemetry_enabled": True,
    }
    p._cores = _FakeToggle(max_cores=8)
    p._smt = _FakeToggle()
    p._boost = _FakeToggle()
    return p


def test_cpu_released_to_defaults_when_system_disabled():
    # All cores online, SMT on, boost on — hand the CPU back, don't leave it parked.
    p = _plugin_cpu(disabled=["system"])
    p._apply_cpu()
    assert p._cores.active() == 8
    assert p._smt.enabled() is True
    assert p._boost.enabled() is True
    assert p._cores.calls == []
    assert p._smt.calls == []
    assert p._boost.calls == []


def test_collect_sample_none_when_learning_inactive():
    # Both consumers off → learning blocked → never record, even in a game.
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {"disabled_modules": ["fans"], "tdp_control_enabled": False, "telemetry_enabled": True}
    p._current_appid = "123"
    assert p._collect_sample() is None


def test_disabling_power_module_hands_hhd_back():
    import asyncio

    p = main.Plugin.__new__(main.Plugin)
    p._tdp_profiles = ProfileStore("/nonexistent/tdp.json", 15)
    p._settings = {
        "disabled_modules": [],
        "tdp_control_enabled": True,
        "telemetry_enabled": True,
        "hhd_tdp_prev": True,
    }
    p._init = lambda: None
    p._save = p._save_or_retry = lambda: None
    p._reapply_all = lambda *a, **k: None
    p._sync_sampler = lambda: None

    async def _offload(fn):
        return fn()

    p._offload_call = _offload

    calls = []
    orig = main.controller_hhd.set_tdp_enable
    # Echo the requested value back = HHD confirmed the write.
    main.controller_hhd.set_tdp_enable = lambda v: (calls.append(v), v)[1]
    try:
        res = asyncio.run(p.set_ui_module("power", True))
    finally:
        main.controller_hhd.set_tdp_enable = orig

    assert calls == [True]  # HHD's TDP handed back
    assert p._settings["hhd_tdp_prev"] is None  # confirmed → marker cleared
    assert "power" in res["disabled"]


def test_hhd_restore_keeps_marker_when_hhd_unreachable():
    # HHD down → set_tdp_enable returns None. We must NOT clear hhd_tdp_prev, or we'd
    # lose how to hand control back once HHD returns.
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {"hhd_tdp_prev": True}
    p._save = p._save_or_retry = lambda: None

    orig = main.controller_hhd.set_tdp_enable
    main.controller_hhd.set_tdp_enable = lambda v: None  # unreachable
    try:
        p._restore_hhd_tdp()
    finally:
        main.controller_hhd.set_tdp_enable = orig

    assert p._settings["hhd_tdp_prev"] is True  # kept for a later retry


def test_emergency_hhd_restore_keeps_marker_for_final_handoff():
    p = main.Plugin.__new__(main.Plugin)
    p._settings = {"hhd_tdp_prev": True}
    p._save = p._save_or_retry = lambda: None

    orig = main.controller_hhd.set_tdp_enable
    main.controller_hhd.set_tdp_enable = lambda value: value
    try:
        emergency = p._restore_hhd_tdp(preserve_ownership=True)
        assert emergency is True
        assert p._settings["hhd_tdp_prev"] is True

        final = p._restore_hhd_tdp()
    finally:
        main.controller_hhd.set_tdp_enable = orig

    assert final is True
    assert p._settings["hhd_tdp_prev"] is None


def test_power_handoff_reports_failure_while_hhd_marker_is_pending():
    p = main.Plugin.__new__(main.Plugin)
    p._tdp_profiles = ProfileStore("/nonexistent/tdp.json", 15)
    p._settings = {
        "steamdeck_ppt_previous": None,
        "hhd_tdp_prev": True,
    }
    p._save = p._save_or_retry = lambda: None

    orig = main.controller_hhd.set_tdp_enable
    main.controller_hhd.set_tdp_enable = lambda value: None
    try:
        released = p._restore_power_handoff()
    finally:
        main.controller_hhd.set_tdp_enable = orig

    assert released is False
    assert p._settings["hhd_tdp_prev"] is True
