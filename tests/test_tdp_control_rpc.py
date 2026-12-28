"""RPC-level coverage for the TDP control master switch + HHD take/release:
the conflict readout, taking control from HHD (reversible, saving the previous
value), the master switch gating every TDP write, and restoring HHD on release
/ teardown.
"""
import asyncio
import importlib
import json
import sys
import types

import pytest

from device_profiles import DEVICE_TABLE
from pdc_report import collector as report_collector
from tdp.backend import NullBackend
from tdp.factory import select_backend as real_select_backend
from tdp.types import TdpLimits, TdpResult


class FakeBackend:
    told_rails = {}
    tells_power = withholds_reading = False  # reads nothing until it is written to
    can_hold = staticmethod(lambda rails: True)
    supported = True
    supports_levels = True
    name = "fake"

    def factory_power(self):
        return None

    def machine_power_known(self):
        return True

    def read_profile(self):
        return None

    def __init__(self):
        self.set_levels_calls = 0
        self.release_calls = 0
        self.release_ok = True
        self._applied = None

    def get_limits(self):
        return TdpLimits(min_w=5, default_w=15, max_w=35, max_ac_w=35)

    def level_limits(self):
        return {"pl1": {"min": 5, "max": 35}}

    def set_levels(self, pl1, pl2, pl3, ac):
        self.set_levels_calls += 1
        self._applied = pl1
        return TdpResult(pl1, pl1, True, "")

    def read_applied(self):
        return self._applied

    def release(self):
        self.release_calls += 1
        return self.release_ok


class FakeFan:
    supported = True
    name = "fake-fan"

    def read_state(self):
        return {"supported": True, "source": "fake", "pwm_max": 255, "fans": []}

    def apply_curve_all(self, points):
        pass

    def set_auto(self, points):
        pass

    def restore_auto(self):
        pass


class FakeHHD:
    """Stand-in for the controllers.hhd module functions."""
    def __init__(self, value=True):
        self.value = value

    def set(self, v):
        self.value = v

    def current_tdp_enable(self, root="/"):
        return self.value

    def set_tdp_enable(self, enabled, root="/"):
        self.value = bool(enabled)
        return self.value


@pytest.fixture
def Plugin(tmp_path, monkeypatch):
    fake = types.ModuleType("decky")
    fake.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake.DECKY_USER = "deck"
    fake.logger = types.SimpleNamespace(info=lambda *a, **k: None,
                                        warning=lambda *a, **k: None,
                                        error=lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "decky", fake)
    import tdp.factory as factory
    monkeypatch.setattr(factory, "select_backend", lambda device, **kw: FakeBackend())
    import fans.control as fan_control
    monkeypatch.setattr(fan_control, "select_fan_backend", lambda device, **kw: FakeFan())
    import lifecycle
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)
    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)
    return main.Plugin


def test_profile_storage_limits_ignore_temporary_flow_firmware_ceiling(Plugin):
    plugin = Plugin.__new__(Plugin)
    plugin._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "rog_flow_z13"
    )
    plugin._settings = {"cooler_boost": False, "unlock_battery_max": False}
    plugin._tdp_backend = types.SimpleNamespace(
        get_limits=lambda: TdpLimits(5, 20, 42, 42),
    )

    assert plugin._safe_limits().max_ac_w == 42
    assert plugin._profile_storage_limits().max_ac_w == 120
    assert plugin._profile_storage_limits(extra=False).max_ac_w == 65
    assert plugin._auto_request_limits().max_ac_w == 65


def test_dynamic_backend_readiness_controls_published_tdp_support(Plugin):
    plugin = Plugin.__new__(Plugin)
    plugin._tdp_backend = types.SimpleNamespace(supported=True, ready=lambda: False)

    assert plugin._tdp_supported() is False

    plugin._tdp_backend.ready = lambda: True
    assert plugin._tdp_supported() is True


def _plugin_with_unready_backend(Plugin):
    plugin = Plugin()
    plugin._init()
    backend = plugin._tdp_backend
    backend.probe = lambda: False
    return plugin, backend


def test_backend_probe_errors_are_reported_without_escaping(Plugin):
    backend = FakeBackend()

    def broken_probe():
        raise OSError("sysfs disappeared")

    backend.probe = broken_probe

    assert Plugin._probe_tdp_candidate(backend) == {
        "ready": False,
        "error": "OSError",
    }


def test_force_probe_reselects_safe_backend_atomically(Plugin, monkeypatch):
    import main as main_mod

    plugin, failed = _plugin_with_unready_backend(Plugin)
    failed.reselection_safe_after_use = True
    plugin._tdp_backend_used = True
    plugin._tdp_status = "applied"
    plugin._tdp_reason = "old-route"
    replacement = FakeBackend()
    replacement.name = "fallback"
    queued = plugin._capture_tdp_command("queued-before-reselection")
    queued_result = []
    during_selection = []
    calls = []
    selections = []

    async def controlled_offload(fn):
        result = fn()
        calls.append(True)
        if len(calls) == 2:
            queued_result.append(plugin._execute_tdp_command(queued))
        return result

    def select_replacement(device, **kwargs):
        assert failed.release_calls == 1
        during_selection.append(
            plugin._capture_tdp_command("during-reselection")
        )
        selections.append((device.key, kwargs))
        return replacement

    plugin._offload_call = controlled_offload
    monkeypatch.setattr(main_mod.tdp_factory, "select_backend", select_replacement)
    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is True
    assert plugin._tdp_backend is replacement
    assert plugin._desktop_power._cpu is replacement
    assert failed.release_calls == 1
    assert failed.set_levels_calls == 0
    assert queued_result[0].detail == "stale-generation"
    assert plugin._execute_tdp_command(during_selection[0]).detail == "stale-backend"
    assert selections == [(plugin._device.key, {"os_id": plugin._os_id,
                                                "desktop_ceiling_hint_w": None})]
    assert plugin._tdp_status == "settling"
    assert plugin._tdp_reason == ""
    assert plugin._tdp_targets is None
    transition = plugin._tdp_backend_history[-1]
    assert transition["selected"] == "fallback"
    assert transition["outcome"] == "reselected"
    assert transition["release"] == {"ok": True}


@pytest.mark.parametrize(
    ("condition", "reason", "status"),
    (
        ("recovery", "recovery_pending", "unsupported"),
        ("temporary", "temporarily_unready", "unsupported"),
        ("desktop", "desktop_power_owned", "unverifiable"),
        ("release", "release_failed", "rejected"),
    ),
)
def test_force_probe_keeps_backend_when_reselection_is_unsafe(
    Plugin,
    monkeypatch,
    condition,
    reason,
    status,
):
    import main as main_mod

    plugin, backend = _plugin_with_unready_backend(Plugin)
    if condition == "recovery":
        backend.safety_locked = True
        backend.recover_runtime_transaction = lambda: {
            "ok": False,
            "detail": "still locked",
        }
    elif condition == "temporary":
        backend.selection_ready = lambda: True
    elif condition == "desktop":
        plugin._desktop_power._active = True
    else:
        def broken_release():
            raise OSError("restore failed")

        backend.release = broken_release
    selections = []
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: selections.append(True) or FakeBackend(),
    )

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert plugin._tdp_backend is backend
    assert backend.release_calls == 0
    assert selections == []
    assert plugin._tdp_reason == reason
    assert plugin._tdp_status == status


def test_failed_runtime_recovery_is_retried_by_the_next_probe(Plugin):
    plugin = Plugin()
    plugin._init()
    backend = plugin._tdp_backend
    backend.safety_locked = True
    backend.probe = lambda: not backend.safety_locked
    attempts = []

    def recover():
        attempts.append(True)
        if len(attempts) == 1:
            return {"ok": False, "detail": "temporary failure"}
        backend.safety_locked = False
        return {"ok": True, "detail": "recovered"}

    backend.recover_runtime_transaction = recover

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert plugin._tdp_reason == "recovery_pending"
    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is True
    assert plugin._tdp_backend is backend
    assert attempts == [True, True]


@pytest.mark.parametrize("reselection_safe", (False, True))
def test_route_loss_returns_previous_hhd_owner_without_double_writer(
    Plugin,
    fake_hhd,
    monkeypatch,
    reselection_safe,
):
    import main as main_mod

    plugin, backend = _plugin_with_unready_backend(Plugin)
    backend.reselection_safe_after_use = reselection_safe
    plugin._tdp_backend_used = True
    plugin._settings["hhd_tdp_prev"] = True
    plugin._settings["tdp_control_enabled"] = True
    fake_hhd.set(False)
    selections = []
    replacement = NullBackend("no viable route")
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: selections.append(True) or replacement,
    )

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert plugin._tdp_backend is (replacement if reselection_safe else backend)
    assert len(selections) == int(reselection_safe)
    assert plugin._settings["tdp_control_enabled"] is False
    assert plugin._settings["hhd_tdp_prev"] is None
    assert fake_hhd.value is True
    assert plugin._tdp_backend_history[-1]["handoff"]["ok"] is True


def test_locked_replacement_keeps_hhd_disabled_until_recovery(
    Plugin,
    fake_hhd,
    monkeypatch,
):
    import main as main_mod

    plugin, _failed = _plugin_with_unready_backend(Plugin)
    plugin._settings["hhd_tdp_prev"] = True
    fake_hhd.set(False)
    replacement = FakeBackend()
    replacement.safety_locked = True
    replacement.probe = lambda: False
    replacement.recover_runtime_transaction = lambda: {
        "ok": False,
        "detail": "still locked",
    }
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: replacement,
    )

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert plugin._tdp_backend is replacement
    assert plugin._tdp_reason == "recovery_pending"
    assert plugin._settings["hhd_tdp_prev"] is True
    assert fake_hhd.value is False


def test_selection_failure_installs_diagnostic_null_backend(
    Plugin,
    monkeypatch,
):
    import main as main_mod

    plugin, failed = _plugin_with_unready_backend(Plugin)

    def fail_selection(*_args, **_kwargs):
        raise OSError("factory failed")

    monkeypatch.setattr(main_mod.tdp_factory, "select_backend", fail_selection)

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert failed.release_calls == 1
    assert isinstance(plugin._tdp_backend, NullBackend)
    assert plugin._desktop_power._cpu is plugin._tdp_backend
    assert plugin._tdp_reason == "selection_failed"
    assert plugin._tdp_backend_history[-1]["outcome"] == "selection_failed"
    assert plugin._tdp_backend_history[-1]["selection_trace"] == [{
        "candidate": "factory",
        "backend": None,
        "supported": False,
        "error": "OSError",
    }]


def test_concurrent_backend_probes_perform_one_reselection(Plugin, monkeypatch):
    import main as main_mod

    plugin, failed = _plugin_with_unready_backend(Plugin)
    replacement = FakeBackend()
    replacement.name = "fallback"
    selections = []

    async def yielding_offload(fn):
        await asyncio.sleep(0)
        return fn()

    plugin._offload_call = yielding_offload
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: selections.append(True) or replacement,
    )

    async def probe_twice():
        return await asyncio.gather(
            plugin._probe_tdp_backend(force=True),
            plugin._probe_tdp_backend(force=True),
        )

    assert asyncio.run(probe_twice()) == [True, True]
    assert failed.release_calls == 1
    assert len(selections) == 1


def test_backend_guard_follows_route_loss_and_autonomous_recovery(
    Plugin,
    monkeypatch,
):
    import main as main_mod

    plugin, _failed = _plugin_with_unready_backend(Plugin)
    plugin._lifecycle._task = object()
    replacement = FakeBackend()
    replacement.name = "fallback"
    replacements = iter((NullBackend("not ready yet"), replacement))
    monkeypatch.setattr(main_mod, "_TDP_BACKEND_REPROBE_S", 0.001)
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: next(replacements),
    )

    async def wait_for_recovery():
        assert await plugin._probe_tdp_backend(force=True) is False
        guard = plugin._tdp_guard_task
        assert guard is not None
        for _ in range(50):
            if plugin._tdp_backend is replacement:
                same_guard = plugin._tdp_guard_task is guard
                plugin._stop_tdp_guard_loop()
                return same_guard
            await asyncio.sleep(0.005)
        return False

    assert asyncio.run(wait_for_recovery()) is True


def test_unavailable_backend_reselection_is_rate_limited(Plugin, monkeypatch):
    import main as main_mod

    plugin = Plugin()
    plugin._init()
    plugin._tdp_backend = NullBackend("no viable route")
    now = [100.0]
    selections = []
    monkeypatch.setattr(main_mod, "_monotonic", lambda: now[0])
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: selections.append(True)
        or NullBackend("still unavailable"),
    )

    assert asyncio.run(plugin._probe_tdp_backend()) is False
    assert asyncio.run(plugin._probe_tdp_backend()) is False
    assert len(selections) == 1

    now[0] += 30.0

    assert asyncio.run(plugin._probe_tdp_backend()) is False
    assert len(selections) == 2


def test_bazzite_legion_go_2_recovers_a_startup_lock_after_sysfs_appears(
    Plugin,
    tmp_path,
):
    lock_path = (
        tmp_path
        / "run/panel-de-control/firmware-lenovo-wmi-other.lock"
    )
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text(
        json.dumps({
            "state": "transaction_pending",
            "detail": "firmware transaction pending",
            "snapshot": {
                "firmware-attr:lenovo-wmi-other/pl1": 12,
                "firmware-attr:lenovo-wmi-other/pl2": 18,
                "firmware-attr:lenovo-wmi-other/pl3": 24,
            },
            "profile": "balanced",
        }),
        encoding="utf-8",
    )
    device = next(
        profile for profile in DEVICE_TABLE if profile.key == "legion_go_2"
    )
    backend = real_select_backend(
        device,
        root=str(tmp_path),
        ryzenadj_resolve=lambda: "/bin/true",
        os_id="bazzite",
    )
    assert backend.name == "firmware-attr:lenovo-wmi-other"
    assert backend.supported is False
    assert backend.safety_locked is True

    plugin = Plugin()
    plugin._init()
    plugin._device = device
    plugin._os_id = "bazzite"
    plugin._tdp_backend = backend
    assert plugin._recover_tdp_runtime_transaction() is False

    attributes = (
        tmp_path
        / "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes"
    )
    for name in ("ppt_pl1_spl",):
        path = attributes / name
        path.mkdir(parents=True)
        (path / "current_value").write_text("30", encoding="utf-8")
        (path / "min_value").write_text("5", encoding="utf-8")
        (path / "max_value").write_text("35", encoding="utf-8")

    first_state = asyncio.run(plugin.get_tdp_state())
    assert first_state["supported"] is False
    assert first_state["recovery_pending"] is True
    assert lock_path.exists()
    assert (attributes / "ppt_pl1_spl/current_value").read_text() == "30"

    for name in ("ppt_pl2_sppt", "ppt_pl3_fppt"):
        path = attributes / name
        path.mkdir(parents=True)
        (path / "current_value").write_text("30", encoding="utf-8")
        (path / "min_value").write_text("5", encoding="utf-8")
        (path / "max_value").write_text("35", encoding="utf-8")

    second_state = asyncio.run(plugin.get_tdp_state())
    assert second_state["supported"] is False
    assert second_state["recovery_pending"] is True
    assert lock_path.exists()
    for name in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        assert (attributes / name / "current_value").read_text() == "30"

    profile_dir = (
        tmp_path
        / "sys/class/platform-profile/platform-profile-0"
    )
    profile_dir.mkdir(parents=True)
    (profile_dir / "name").write_text(
        "lenovo-wmi-gamezone",
        encoding="utf-8",
    )
    (profile_dir / "profile").write_text("performance", encoding="utf-8")
    plugin._lifecycle._task = object()

    async def recover():
        state = await plugin.get_tdp_state()
        guard_started = plugin._tdp_guard_task is not None
        plugin._stop_tdp_guard_loop()
        return state, guard_started

    state, guard_started = asyncio.run(recover())

    assert state["supported"] is True
    assert state["backend"] == "firmware-attr:lenovo-wmi-other"
    assert state["recovery_pending"] is False
    assert guard_started is True
    assert not lock_path.exists()
    assert (attributes / "ppt_pl1_spl/current_value").read_text() == "12\n"
    assert (attributes / "ppt_pl2_sppt/current_value").read_text() == "18\n"
    assert (attributes / "ppt_pl3_fppt/current_value").read_text() == "24\n"
    assert (profile_dir / "profile").read_text() == "balanced\n"


@pytest.fixture
def fake_hhd(monkeypatch):
    import main as main_mod
    fh = FakeHHD()
    monkeypatch.setattr(main_mod.controller_hhd, "current_tdp_enable", fh.current_tdp_enable)
    monkeypatch.setattr(main_mod.controller_hhd, "set_tdp_enable", fh.set_tdp_enable)
    return fh


# ---------------------------------------------------------------------------
# Conflict readout
# ---------------------------------------------------------------------------

def test_conflict_reports_hhd_managing(Plugin, fake_hhd):
    import main as main_mod
    p = Plugin()
    p._init()
    p._controller_backend.manager = main_mod.controller_detect.HHD
    fake_hhd.set(True)
    out = asyncio.run(p.get_tdp_conflict())
    assert out == {
        "hhd_present": True,
        "hhd_managing": True,
        "powerstation_active": False,
        "steamos_manager_active": False,
        "plugins": [],
    }


def _anatase_plugin(Plugin, monkeypatch):
    import main as main_mod

    monkeypatch.setattr(main_mod.osinfo, "read_os_id", lambda: "anatase")
    monkeypatch.setattr(main_mod.osinfo, "read_os_name", lambda: "Anatase")
    plugin = Plugin()
    plugin._init()
    plugin._tdp_profiles.set_pl1("global", 15)
    return plugin, main_mod


def test_anatase_selects_isolated_hhd_power_client_and_reports_platform(
    Plugin,
    monkeypatch,
):
    from pdc_platform import anatase_hhd

    plugin, _main_mod = _anatase_plugin(Plugin, monkeypatch)

    assert plugin._hhd_tdp_client is anatase_hhd
    assert plugin._report_environment()["platform"] == {
        "id": "anatase",
        "support_tier": "first-class",
    }


def test_anatase_blocks_tdp_until_hhd_ownership_is_known(Plugin, monkeypatch):
    plugin, _main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._reapply_tdp()

    assert result.ok is False
    assert result.detail == "tdp-ownership-unconfirmed"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_anatase_hhd_owner_blocks_tdp_writes(Plugin, monkeypatch):
    plugin, main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._controller_backend.manager = main_mod.controller_detect.HHD
    plugin._hhd_tdp_client = FakeHHD(True)

    asyncio.run(plugin._prime_tdp_ownership())
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._reapply_tdp()

    assert plugin._tdp_external_owner is True
    assert result.detail == "tdp-ownership-unconfirmed"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_anatase_without_hhd_allows_direct_backend(Plugin, monkeypatch):
    plugin, _main_mod = _anatase_plugin(Plugin, monkeypatch)

    asyncio.run(plugin._prime_tdp_ownership())
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._reapply_tdp()

    assert plugin._tdp_external_owner is False
    assert result.ok is True
    assert plugin._tdp_backend.set_levels_calls == 1


def test_anatase_startup_relinquishes_stale_ownership_without_recovery_write(
    Plugin,
    monkeypatch,
):
    plugin, main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._controller_backend.manager = main_mod.controller_detect.HHD
    plugin._hhd_tdp_client = FakeHHD(True)
    events = []
    backend = types.SimpleNamespace(
        safety_locked=True,
        recover_runtime_transaction=lambda: events.append("recover")
        or {"ok": True, "detail": "recovered"},
    )

    def relinquish():
        events.append("relinquish")
        backend.safety_locked = False
        return {"ok": True, "detail": "stale ownership relinquished"}

    backend.relinquish_ownership = relinquish
    plugin._tdp_backend = backend

    async def direct(fn):
        return fn()

    plugin._offload_call = direct

    assert asyncio.run(plugin._recover_tdp_startup_state()) is True
    assert plugin._tdp_external_owner is True
    assert events == ["relinquish"]


def test_anatase_startup_keeps_recovery_locked_when_hhd_is_unreadable(
    Plugin,
    monkeypatch,
):
    plugin, main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._controller_backend.manager = main_mod.controller_detect.HHD
    plugin._hhd_tdp_client = FakeHHD(None)
    events = []
    plugin._tdp_backend = types.SimpleNamespace(
        name="locked",
        supported=True,
        safety_locked=True,
        probe=lambda: False,
        relinquish_ownership=lambda: events.append("relinquish"),
        recover_runtime_transaction=lambda: events.append("recover"),
    )

    async def direct(fn):
        return fn()

    plugin._offload_call = direct

    assert asyncio.run(plugin._recover_tdp_startup_state()) is False
    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is False
    assert plugin._tdp_external_owner is True
    assert events == []


def test_anatase_startup_recovers_when_hhd_confirms_disabled(
    Plugin,
    monkeypatch,
):
    plugin, main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._controller_backend.manager = main_mod.controller_detect.HHD
    plugin._hhd_tdp_client = FakeHHD(False)
    events = []
    plugin._tdp_backend = types.SimpleNamespace(
        safety_locked=True,
        recover_runtime_transaction=lambda: events.append("recover")
        or {"ok": True, "detail": "recovered"},
    )

    async def direct(fn):
        return fn()

    plugin._offload_call = direct

    assert asyncio.run(plugin._recover_tdp_startup_state()) is True
    assert plugin._tdp_external_owner is False
    assert events == ["recover"]


def test_non_anatase_startup_preserves_runtime_recovery(Plugin):
    plugin = Plugin()
    plugin._init()
    plugin._os_id = "bazzite"
    events = []
    plugin._tdp_backend = types.SimpleNamespace(
        safety_locked=True,
        recover_runtime_transaction=lambda: events.append("recover")
        or {"ok": True, "detail": "recovered"},
    )

    async def direct(fn):
        return fn()

    plugin._offload_call = direct

    assert asyncio.run(plugin._recover_tdp_startup_state()) is True
    assert events == ["recover"]


def test_anatase_takeover_unlocks_tdp_only_after_hhd_confirms(
    Plugin,
    monkeypatch,
):
    plugin, main_mod = _anatase_plugin(Plugin, monkeypatch)
    plugin._controller_backend.manager = main_mod.controller_detect.HHD
    hhd = FakeHHD(True)
    plugin._hhd_tdp_client = hhd
    asyncio.run(plugin._prime_tdp_ownership())
    plugin._tdp_backend.set_levels_calls = 0

    result = asyncio.run(plugin.take_tdp_control())

    assert result == {"ok": True, "hhd_managing": False}
    assert plugin._tdp_external_owner is False
    assert hhd.value is False
    assert plugin._tdp_backend.set_levels_calls == 1


def test_conflict_no_hhd_present(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    # Default test backend manager is NONE → we never poke HHD's API.
    out = asyncio.run(p.get_tdp_conflict())
    assert out["hhd_present"] is False
    assert out["hhd_managing"] is False


def test_conflict_reports_active_powerstation_tdp_interface(Plugin):
    p = Plugin()
    p._init()
    p._powerstation_detector.tdp_active = lambda: True

    out = asyncio.run(p.get_tdp_conflict())

    assert out["powerstation_active"] is True


# ---------------------------------------------------------------------------
# Take / release control (reversible, saves previous value)
# ---------------------------------------------------------------------------

def test_take_and_restore_hands_hhd_back(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)
    out = asyncio.run(p.take_tdp_control())
    assert out["ok"] is True
    assert fake_hhd.value is False                 # HHD's TDP handed to us
    assert p._settings["hhd_tdp_prev"] is True     # remembered for restore
    p._restore_hhd_tdp()
    assert fake_hhd.value is True                  # restored
    assert p._settings["hhd_tdp_prev"] is None


def test_take_never_disables_hhd_when_no_viable_backend_remains(
    Plugin,
    fake_hhd,
    monkeypatch,
):
    import main as main_mod

    p = Plugin()
    p._init()
    probes = []
    p._tdp_backend.probe = lambda: probes.append(True) or False
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "select_backend",
        lambda *_args, **_kwargs: NullBackend("no viable route"),
    )
    fake_hhd.set(True)

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is True
    assert fake_hhd.value is True
    assert p._settings["hhd_tdp_prev"] is None
    assert probes == [True]


def test_take_restores_hhd_immediately_when_first_panel_apply_fails(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)

    async def failed_apply(_reason):
        return TdpResult(20, None, False, "probe lost")

    p._apply_tdp_now = failed_apply

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is True
    assert fake_hhd.value is True
    assert p._settings["hhd_tdp_prev"] is None


def test_take_survives_being_superseded_by_the_startup_apply(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)
    apply_now = p._apply_tdp_now
    calls = []

    async def superseded_once(reason):
        calls.append(reason)
        if len(calls) == 1:
            return TdpResult(13, None, False, "stale-generation")
        return await apply_now(reason)

    p._apply_tdp_now = superseded_once

    out = asyncio.run(p.take_tdp_control())

    assert out == {"ok": True, "hhd_managing": False}
    assert fake_hhd.value is False
    assert p._settings["hhd_tdp_takeover"] is True


def test_failed_take_keeps_hhd_off_until_backend_release_succeeds(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    p._tdp_backend.release_ok = False
    fake_hhd.set(True)

    async def failed_apply(_reason):
        return TdpResult(20, None, False, "firmware transaction pending")

    p._apply_tdp_now = failed_apply

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is False
    assert "hardware restore pending" in out["detail"]
    assert fake_hhd.value is False
    assert p._settings["hhd_tdp_prev"] is True
    assert p._tdp_backend.release_calls == 1


def test_failed_apply_reports_hhd_restored_from_an_existing_marker(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    p._settings["hhd_tdp_prev"] = True
    fake_hhd.set(False)

    async def failed_apply(_reason):
        return TdpResult(20, None, False, "probe lost")

    p._apply_tdp_now = failed_apply

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is True
    assert fake_hhd.value is True
    assert p._settings["hhd_tdp_prev"] is None


def test_failed_marker_clear_keeps_recovery_marker_and_reports_hhd_active(
    Plugin,
    fake_hhd,
):
    p = Plugin()
    p._init()
    p._settings["hhd_tdp_prev"] = True
    fake_hhd.set(False)
    p._save = lambda: (_ for _ in ()).throw(OSError("disk full"))

    async def failed_apply(_reason):
        return TdpResult(20, None, False, "probe lost")

    p._apply_tdp_now = failed_apply

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is True
    assert "marker clear pending" in out["detail"]
    assert fake_hhd.value is True
    assert p._settings["hhd_tdp_prev"] is True


def test_failed_hhd_restore_reports_last_confirmed_owner_without_guessing(
    Plugin,
    fake_hhd,
    monkeypatch,
):
    import main as main_mod

    p = Plugin()
    p._init()
    fake_hhd.set(True)
    responses = iter((False, None))

    def set_tdp_enable(enabled):
        response = next(responses)
        if response is not None:
            fake_hhd.set(response)
        return response

    monkeypatch.setattr(main_mod.controller_hhd, "set_tdp_enable", set_tdp_enable)

    async def failed_apply(_reason):
        return TdpResult(20, None, False, "probe lost")

    p._apply_tdp_now = failed_apply

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is False
    assert "HHD restore pending" in out["detail"]
    assert fake_hhd.value is False
    assert p._settings["hhd_tdp_prev"] is True


def test_take_blocked_by_desktop_migration_reports_live_hhd_owner(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    p._desktop_recognition_migration_pending = True
    p._desktop_recognition_migration_last_attempt = 0.0
    p._desktop_power.restore = lambda: {
        "ok": False,
        "detail": "surface unavailable",
    }
    fake_hhd.set(True)

    out = asyncio.run(p.take_tdp_control())

    assert out["ok"] is False
    assert out["hhd_managing"] is True
    assert out["detail"] == "desktop migration pending"


def test_take_when_hhd_unreachable_is_honest(Plugin, monkeypatch):
    import main as main_mod
    monkeypatch.setattr(main_mod.controller_hhd, "current_tdp_enable",
                        lambda root="/": None)
    p = Plugin()
    p._init()
    out = asyncio.run(p.take_tdp_control())
    assert out["ok"] is False
    assert p._settings["hhd_tdp_prev"] is None


def test_take_does_not_overwrite_saved_prev(Plugin, fake_hhd):
    # Already off (someone else) → don't record False as the value to restore to.
    p = Plugin()
    p._init()
    p._settings["hhd_tdp_prev"] = True   # a prior take is already remembered
    fake_hhd.set(False)
    asyncio.run(p.take_tdp_control())
    assert p._settings["hhd_tdp_prev"] is True   # unchanged


def test_take_does_not_apply_when_hhd_refuses_to_release(Plugin, monkeypatch):
    import main as main_mod

    p = Plugin()
    p._init()
    monkeypatch.setattr(main_mod.controller_hhd, "current_tdp_enable", lambda: True)
    monkeypatch.setattr(
        main_mod.controller_hhd,
        "set_tdp_enable",
        lambda enabled: True,
    )
    before = p._tdp_backend.set_levels_calls

    out = asyncio.run(p.take_tdp_control())

    assert out == {"ok": False, "hhd_managing": True}
    assert p._settings["hhd_tdp_prev"] is True
    assert p._tdp_backend.set_levels_calls == before


def test_take_retries_marker_persistence_before_disabling_hhd(
    Plugin, fake_hhd, monkeypatch
):
    p = Plugin()
    p._init()
    real_save = p._save
    saves = 0

    def fail_first_save():
        nonlocal saves
        saves += 1
        if saves == 1:
            raise OSError("disk full")
        return real_save()

    monkeypatch.setattr(p, "_save", fail_first_save)
    before = p._tdp_backend.set_levels_calls

    first = asyncio.run(p.take_tdp_control())

    assert first == {"ok": False, "hhd_managing": True}
    assert fake_hhd.value is True
    assert p._settings["hhd_tdp_prev"] is None
    assert p._tdp_backend.set_levels_calls == before

    second = asyncio.run(p.take_tdp_control())

    assert second == {"ok": True, "hhd_managing": False}
    assert fake_hhd.value is False
    assert p._settings["hhd_tdp_prev"] is True


def test_restore_noop_when_never_taken(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)
    p._restore_hhd_tdp()
    assert fake_hhd.value is True          # untouched — nothing to restore
    assert p._settings["hhd_tdp_prev"] is None


def test_power_handoff_releases_backend_before_external_owners(Plugin):
    plugin = Plugin()
    plugin._init()
    events = []
    plugin._tdp_backend.release = lambda: events.append("backend") or True
    plugin._restore_steamdeck_ppt = lambda preserve_ownership=False: (
        events.append("steamdeck") or True
    )
    plugin._restore_hhd_tdp = lambda preserve_ownership=False: (
        events.append("hhd") or True
    )

    assert plugin._restore_power_handoff() is True
    assert events == ["backend", "steamdeck", "hhd"]


def test_power_handoff_stops_before_hhd_if_backend_restore_fails(Plugin):
    plugin = Plugin()
    plugin._init()
    external = []
    plugin._tdp_backend.release_ok = False
    plugin._restore_steamdeck_ppt = lambda preserve_ownership=False: (
        external.append("steamdeck") or True
    )
    plugin._restore_hhd_tdp = lambda preserve_ownership=False: (
        external.append("hhd") or True
    )

    assert plugin._restore_power_handoff() is False
    assert plugin._tdp_backend.release_calls == 1
    assert external == []


# ---------------------------------------------------------------------------
# Master switch gating
# ---------------------------------------------------------------------------

def test_reapply_noop_when_control_disabled(Plugin):
    p = Plugin()
    p._init()
    p._settings["tdp_control_enabled"] = False
    p._tdp_backend.set_levels_calls = 0
    res = p._reapply_tdp()
    assert p._tdp_backend.set_levels_calls == 0
    assert res.ok is True
    assert res.detail == "tdp-control-disabled"


def test_reapply_writes_when_control_enabled(Plugin):
    p = Plugin()
    p._init()
    p._tdp_profiles.set_pl1("global", 15)
    p._tdp_backend.set_levels_calls = 0
    p._reapply_tdp()
    assert p._tdp_backend.set_levels_calls == 1


def test_set_tdp_watts_noop_when_control_disabled(Plugin):
    p = Plugin()
    p._init()
    p._settings["tdp_control_enabled"] = False
    p._tdp_backend.set_levels_calls = 0
    out = asyncio.run(p.set_tdp_watts(20, "global"))
    assert out["ok"] is False
    assert p._tdp_backend.set_levels_calls == 0


def test_stale_game_tdp_rpc_cannot_retarget_active_game(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("game-b")
    before = p._tdp_backend.set_levels_calls

    result = asyncio.run(
        p.set_tdp_watts(20, "game", "game-a", "game-a")
    )

    assert result["ok"] is False
    assert result["detail"] == "stale-context"
    assert p._current_appid == "game-b"
    assert p._tdp_backend.set_levels_calls == before
    assert p._tdp_profiles.has_game("game-a") is False


def test_a_global_edit_outlives_the_game_it_was_made_in(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("game-b")

    assert asyncio.run(p.set_tdp_watts(20, "global", None, "game-a"))["ok"] is True
    asyncio.run(p.set_tdp_levels(3, 2, "global", None, "game-a"))

    state = asyncio.run(p.get_tdp_state())
    assert state["global_watts"] == 20
    assert state["global_boost_mode"] == "custom"
    assert p._current_appid == "game-b"


def test_set_tdp_levels_noop_when_control_disabled(Plugin):
    p = Plugin()
    p._init()
    p._settings["tdp_control_enabled"] = False
    p._tdp_backend.set_levels_calls = 0
    out = asyncio.run(p.set_tdp_levels(5, 10, "global"))
    assert out["ok"] is False
    assert p._tdp_backend.set_levels_calls == 0


def test_set_auto_tdp_noop_when_control_disabled(Plugin):
    p = Plugin()
    p._init()
    p._settings["tdp_control_enabled"] = False
    p._tdp_backend.set_levels_calls = 0
    asyncio.run(p.set_auto_tdp(True, "global"))
    assert p._tdp_backend.set_levels_calls == 0


# ---------------------------------------------------------------------------
# Master-switch RPC: OFF restores HHD, ON re-applies our setpoint
# ---------------------------------------------------------------------------

def test_set_control_enabled_off_restores_hhd(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)
    asyncio.run(p.take_tdp_control())
    assert fake_hhd.value is False
    assert asyncio.run(p.set_tdp_control_enabled(False)) is False
    assert fake_hhd.value is True                 # handed back on release
    assert p._settings["tdp_control_enabled"] is False


def test_set_control_enabled_off_invalidates_queued_write(Plugin):
    p = Plugin()
    p._init()
    queued = p._capture_tdp_command("queued")
    asyncio.run(p.set_tdp_control_enabled(False))
    p._tdp_backend.set_levels_calls = 0
    result = p._execute_tdp_command(queued)
    assert result.detail == "stale-generation"
    assert p._tdp_backend.set_levels_calls == 0


def test_set_control_enabled_on_reapplies(Plugin):
    p = Plugin()
    p._init()
    p._tdp_profiles.set_pl1("global", 15)
    p._settings["tdp_control_enabled"] = False
    p._tdp_backend.set_levels_calls = 0
    assert asyncio.run(p.set_tdp_control_enabled(True)) is True
    assert p._tdp_backend.set_levels_calls == 1


def test_report_961_external_setpoint_respects_existing_master_switch(Plugin):
    """Synthetic report semantics; fake backend does not validate Ally hardware."""
    from test_tdp_guard_rpc import FakeBackend as ObservedBackend
    plugin = Plugin()
    plugin._init()
    plugin._tdp_backend = ObservedBackend()
    plugin._os_id = "bazzite"
    plugin._settings["tdp_control_enabled"] = True
    plugin._tdp_profiles.set_auto_tdp("global", False)
    plugin._tdp_profiles.set_pl1("global", 15)
    plugin._reapply_tdp()
    backend = plugin._tdp_backend
    assert backend.read_applied() == 15

    # Model the external manager's 30 W write without going through Panel's RPC.
    backend._levels = {"pl1": 30, "pl2": 31, "pl3": 32}
    before = backend.set_levels_calls
    now = importlib.import_module("main").time.monotonic() + 10
    plugin._tdp_guard_tick(now=now)
    plugin._tdp_guard_tick(now=now + 1)
    assert backend.set_levels_calls == before + 1
    assert backend.read_applied() == 15

    assert asyncio.run(plugin.set_tdp_control_enabled(False)) is False
    backend._levels = {"pl1": 30, "pl2": 31, "pl3": 32}
    before = backend.set_levels_calls
    plugin._tdp_guard_tick(now=now + 10)
    plugin._tdp_guard_tick(now=now + 11)
    result = asyncio.run(plugin.set_tdp_watts(20, "global"))
    assert result["ok"] is False
    plugin._reapply_tdp()
    assert backend.set_levels_calls == before
    assert backend.read_applied() == 30
    assert plugin._tdp_profiles.effective(None)["pl1"] == 15
    assert not plugin._tdp_profiles.auto_tdp(None)

    assert asyncio.run(plugin.set_tdp_control_enabled(True)) is True
    assert backend.read_applied() == 15
    assert backend.set_levels_calls == before + 1


def test_get_control_enabled_default_true(Plugin):
    p = Plugin()
    assert asyncio.run(p.get_tdp_control_enabled()) is True


# ---------------------------------------------------------------------------
# Persisted "seen" flags (durable across reboot; CEF localStorage is not)
# ---------------------------------------------------------------------------

def test_seen_flag_setters_persist(Plugin):
    p = Plugin()
    p._init()
    assert asyncio.run(p.set_seen_autotdp_notice(True)) is True
    assert asyncio.run(p.set_seen_tdp_conflict_takeover(True)) is True
    assert p._settings["seen_autotdp_notice"] is True
    assert p._settings["seen_tdp_conflict_takeover"] is True
    # a fresh instance reading the same store sees them
    p2 = Plugin()
    p2._init()
    assert p2._settings["seen_autotdp_notice"] is True
    assert p2._settings["seen_tdp_conflict_takeover"] is True


def test_tdp_state_exposes_control_and_seen_flags(Plugin):
    p = Plugin()
    p._init()
    st = asyncio.run(p.get_tdp_state())
    # Defaults: control on, notices unseen.
    assert st["tdp_control_enabled"] is True
    assert st["seen_autotdp_notice"] is False
    assert st["seen_tdp_conflict_takeover"] is False
    # They track the persisted settings.
    p._settings["tdp_control_enabled"] = False
    p._settings["seen_autotdp_notice"] = True
    p._settings["seen_tdp_conflict_takeover"] = True
    st = asyncio.run(p.get_tdp_state())
    assert st["tdp_control_enabled"] is False
    assert st["seen_autotdp_notice"] is True
    assert st["seen_tdp_conflict_takeover"] is True


# ---------------------------------------------------------------------------
# Lifecycle restore: hand HHD back
# ---------------------------------------------------------------------------

def test_unload_restores_hhd(Plugin, fake_hhd):
    p = Plugin()
    p._init()
    fake_hhd.set(True)
    asyncio.run(p.take_tdp_control())
    assert fake_hhd.value is False
    asyncio.run(p._unload())
    assert fake_hhd.value is True


def test_report_environment_names_the_steam_client_channel(Plugin, monkeypatch, tmp_path):
    import main as main_mod

    package = tmp_path / ".local" / "share" / "Steam" / "package"
    package.mkdir(parents=True)
    (package / "beta").write_text("steamdeck_publicbeta")
    (package / "steam_client_steamdeck_publicbeta_ubuntu12.manifest").write_text(
        '"ubuntu12"\n{\n\t"version"\t\t"1790000000"\n}\n'
    )
    monkeypatch.setattr(main_mod.decky, "DECKY_USER_HOME", str(tmp_path), raising=False)
    plugin = Plugin()
    plugin._init()

    assert plugin._report_environment()["steam_client"] == {
        "status": "captured",
        "branch": "beta",
        "version": 1790000000,
    }


def test_report_environment_lists_installed_decky_plugins(Plugin, monkeypatch, tmp_path):
    import main as main_mod

    other = tmp_path / "homebrew" / "plugins" / "PowerTools"
    other.mkdir(parents=True)
    (other / "plugin.json").write_text('{"name": "PowerTools"}')
    (other / "package.json").write_text('{"version": "2.0.3"}')
    monkeypatch.delenv("DECKY_HOME", raising=False)
    monkeypatch.setattr(main_mod.decky, "DECKY_USER_HOME", str(tmp_path), raising=False)
    plugin = Plugin()
    plugin._init()

    assert plugin._report_environment()["decky_plugins"]["plugins"] == [
        {"name": "PowerTools", "version": "2.0.3"},
    ]


def test_report_environment_survives_a_failing_plugin_listing(Plugin, monkeypatch):
    def boom(_root):
        raise RuntimeError("listing")

    monkeypatch.setattr(report_collector, "decky_plugins", boom)
    plugin = Plugin()
    plugin._init()

    assert plugin._report_environment()["decky_plugins"]["status"] == "unavailable"


def test_report_environment_survives_a_failing_steam_client_probe(Plugin, monkeypatch):
    def boom(_root):
        raise RuntimeError("probe")

    monkeypatch.setattr(report_collector, "steam_client_diagnostics", boom)
    plugin = Plugin()
    plugin._init()

    assert plugin._report_environment()["steam_client"]["status"] == "unavailable"


def test_repeated_identical_backend_transition_is_logged_once(Plugin, monkeypatch):
    import main as main_mod

    plugin = Plugin()
    plugin._init()
    warnings = []
    monkeypatch.setattr(main_mod.decky.logger, "warning", lambda *a, **k: warnings.append(a))
    unsupported = FakeBackend()
    unsupported.name = "unsupported"
    probe = {"ready": False, "error": None}
    for _ in range(3):
        plugin._record_tdp_backend_transition(
            unsupported, probe, {"ok": True}, unsupported, probe, "replacement_unready",
        )
    transitions = [a for a in warnings if a and a[0] == "TDP backend transition %s"]
    assert len(transitions) == 1
    history = list(plugin._tdp_backend_history)
    assert history[-1]["repeats"] == 2

    plugin._record_tdp_backend_transition(
        unsupported, probe, {"ok": True}, unsupported, probe, "recovery_pending",
    )
    transitions = [a for a in warnings if a and a[0] == "TDP backend transition %s"]
    assert len(transitions) == 2


def _hhd_plugin(Plugin):
    import main as main_mod

    p = Plugin()
    p._init()
    p._controller_backend.manager = main_mod.controller_detect.HHD
    return p


def test_startup_takes_tdp_back_from_hhd_after_the_player_chose_panel(Plugin, fake_hhd):
    p = _hhd_plugin(Plugin)
    fake_hhd.set(True)
    assert asyncio.run(p.take_tdp_control())["ok"] is True
    p._restore_hhd_tdp()
    assert fake_hhd.value is True

    rebooted = _hhd_plugin(Plugin)
    asyncio.run(rebooted._resume_hhd_takeover())

    assert fake_hhd.value is False


def test_startup_leaves_hhd_alone_when_the_player_never_took_control(Plugin, fake_hhd):
    p = _hhd_plugin(Plugin)
    fake_hhd.set(True)

    asyncio.run(p._resume_hhd_takeover())

    assert fake_hhd.value is True


def test_turning_panel_tdp_off_forgets_the_takeover(Plugin, fake_hhd):
    p = _hhd_plugin(Plugin)
    fake_hhd.set(True)
    asyncio.run(p.take_tdp_control())
    asyncio.run(p.set_tdp_control_enabled(False))
    assert fake_hhd.value is True

    rebooted = _hhd_plugin(Plugin)
    asyncio.run(rebooted._resume_hhd_takeover())

    assert fake_hhd.value is True


@pytest.mark.parametrize("taken_before", (True, False))
def test_choosing_panel_again_takes_the_tdp_back_from_hhd(Plugin, monkeypatch, taken_before):
    p, main_mod = _anatase_plugin(Plugin, monkeypatch)
    p._controller_backend.manager = main_mod.controller_detect.HHD
    hhd = p._hhd_tdp_client = FakeHHD(True)

    async def scenario():
        await p._prime_tdp_ownership()
        if taken_before:
            await p.take_tdp_control()
        await p.set_ui_module("power", True)
        assert hhd.value is True
        await p.set_ui_module("power", False)

    asyncio.run(scenario())

    assert hhd.value is False
    assert p._tdp_write_authorized()
    assert p._tdp_reason != "external_owner"


def _flap_charger(p, start, changes, step=20.0):
    ac = {"v": True}
    p._lifecycle._read_ac = lambda: ac["v"]
    p._lifecycle._read_wakeup = lambda: 0
    p._lifecycle._apply = lambda _on_ac: None
    p._lifecycle._reassert = lambda _on_ac: None
    p._lifecycle.check(now=start)
    t = start
    for _ in range(changes):
        t += step
        ac["v"] = not ac["v"]
        p._lifecycle.check(now=t)
    return t


def test_stable_charger_shows_no_notice(Plugin):
    p = Plugin()
    p._init()
    assert p._charger_unstable_state(now=100.0) is None


def test_unstable_charger_notice_shows_and_dismiss_snoozes_it(Plugin, monkeypatch):
    p = Plugin()
    p._init()
    last = _flap_charger(p, 1_000.0, 6)
    state = p._charger_unstable_state(now=last + 1)
    assert state == {
        "visible": True,
        "started_at": last,
        "last_at": last,
        "transitions": 6,
    }
    monkeypatch.setattr(sys.modules[type(p).__module__].time, "time", lambda: last + 2)
    assert asyncio.run(p.dismiss_charger_notice()) is True
    assert p._charger_unstable_state(now=last + 3)["visible"] is False
    p2 = Plugin()
    p2._init()
    assert p2._settings["charger_notice_dismissed_at"] == last + 2
    week = 7 * 24 * 3600
    later = _flap_charger(p, last + week, 6)
    assert p._charger_unstable_state(now=later + 1)["visible"] is True


def test_kernel_support_notice_follows_the_backend_and_stays_dismissed(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend.kernel_power_limits_missing = False
    assert p._kernel_support_state() is None

    p._tdp_backend.kernel_power_limits_missing = True
    assert p._kernel_support_state() == {"visible": True}
    assert asyncio.run(p.dismiss_kernel_support_notice()) is True
    assert p._kernel_support_state() == {"visible": False}

    p2 = Plugin()
    p2._init()
    p2._tdp_backend.kernel_power_limits_missing = True
    assert p2._kernel_support_state() == {"visible": False}


def test_unstable_charger_notice_expires_after_a_quiet_day(Plugin):
    p = Plugin()
    p._init()
    last = _flap_charger(p, 1_000.0, 6)
    assert p._charger_unstable_state(now=last + 24 * 3600)["visible"] is False


@pytest.mark.parametrize(
    ("key", "trace"),
    (
        ("onexplayer_f1", ["asus", "lenovo", "msi", "ryzenadj", "ryzenadj_unverified"]),
        ("onexplayer_apex", ["ryzenadj", "ryzenadj_unverified"]),
    ),
)
def test_onexplayer_unreadable_ryzenadj_hands_over_to_unconfirmed_writes(
    Plugin,
    tmp_path,
    monkeypatch,
    key,
    trace,
):
    import main as main_mod

    binary = tmp_path / "ryzenadj"
    binary.write_text(
        "#!/bin/sh\n"
        "echo 'Unable to get memory access' >&2\n"
        "exit 255\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    (tmp_path / "proc/acpi").mkdir(parents=True)
    (tmp_path / "proc/acpi/call").write_text("not called", encoding="utf-8")
    device = next(
        profile for profile in DEVICE_TABLE if profile.key == key
    )

    def select(device, **kwargs):
        return real_select_backend(
            device,
            root=str(tmp_path),
            ryzenadj_resolve=lambda: str(binary),
            os_id=kwargs.get("os_id"),
        )

    plugin = Plugin()
    plugin._init()
    plugin._device = device
    plugin._os_id = "bazzite"
    plugin._tdp_backend = select(device, os_id="bazzite")
    plugin._tdp_backend_used = True
    assert plugin._tdp_backend.name == "ryzenadj"
    monkeypatch.setattr(main_mod.tdp_factory, "select_backend", select)

    assert asyncio.run(plugin._probe_tdp_backend(force=True)) is True

    assert plugin._tdp_backend.name == "ryzenadj-unverified"
    transition = plugin._tdp_backend_history[-1]
    assert transition["previous"] == "ryzenadj"
    assert transition["selected"] == "ryzenadj-unverified"
    assert transition["outcome"] == "reselected"
    assert [item["candidate"] for item in transition["selection_trace"]] == trace


def _measured_plugin(Plugin, tmp_path, monkeypatch, *, key="onexplayer_apex", amdgpu=1,
                     os_id="cachyos", info="exit 255"):
    import main as main_mod
    from tdp import factory as factory_mod

    binary = tmp_path / "ryzenadj"
    binary.write_text(
        f'#!/bin/sh\nif [ "$1" = "-i" ]; then {info}; fi\n', encoding="utf-8",
    )
    binary.chmod(0o755)
    (tmp_path / "proc/acpi").mkdir(parents=True)
    (tmp_path / "proc/acpi/call").write_text("0x0", encoding="utf-8")
    device = next(profile for profile in DEVICE_TABLE if profile.key == key)

    def select(device, **kwargs):
        return real_select_backend(
            device,
            root=str(tmp_path),
            ryzenadj_resolve=lambda: str(binary),
            os_id=kwargs.get("os_id"),
        )

    real_mark = factory_mod.mark_route_not_honored
    monkeypatch.setattr(main_mod.tdp_factory, "select_backend", select)
    monkeypatch.setattr(
        main_mod.tdp_factory,
        "mark_route_not_honored",
        lambda device, name, detail: real_mark(device, name, detail, root=str(tmp_path)),
    )
    plugin = Plugin()
    plugin._init()
    plugin._device = device
    plugin._os_id = os_id
    plugin._tdp_backend = select(device, os_id=os_id)
    assert asyncio.run(plugin._probe_tdp_backend(force=True))
    watts = {"value": 70.0}
    plugin._power_reader = types.SimpleNamespace(
        read=lambda: {"watts": watts["value"], "gpu_busy": 90},
        read_watts=lambda: watts["value"],
        apu_power_source=lambda: amdgpu == 1,
    )
    plugin._measured_power_source = None
    return plugin, watts


def test_f1pro_auto_leaves_starting_watts_when_ryzenadj_cannot_read_limits(Plugin, tmp_path, monkeypatch):
    from gamescope_stats import GamescopeStats

    p, watts = _measured_plugin(
        Plugin, tmp_path, monkeypatch, key="onexplayer_f1pro", os_id="anatase",
        info="echo 'CPU Family: Strix Point'; echo 'SMU BIOS Interface Version: 20'; exit 251",
    )
    watts["value"] = 5.0
    assert p._tdp_backend.manual_write_max_ac == 40
    assert p._tdp_backend.get_limits().max_ac_w == 30
    p._current_appid = "123"
    p._tdp_profiles.set_auto_tdp("game", True, appid="123")
    p._tdp_profiles.set_auto_config("game", 60, 5, appid="123")
    stats = GamescopeStats(clock=lambda: 100.0)
    stats._apply_line("fps=32.442955")
    stats._apply_line("focus=123")
    stats.start = lambda: None
    p._gamescope_stats = stats
    status = asyncio.run(p._auto_tick())
    assert status["reason"] == "fps_below_target"
    assert p._auto_setpoint > 5
    assert p._measured_route_active()
    p._measured_power_source = None
    p._power_reader.apu_power_source = lambda: False
    assert not p._auto_tdp_supported()


def test_measured_route_offers_auto_tdp_only_with_a_single_apu_source(
    Plugin, tmp_path, monkeypatch,
):
    plugin, _watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    assert plugin._tdp_backend.name == "ryzenadj-unverified"
    assert plugin._auto_tdp_supported() is True

    plugin._measured_power_source = None
    plugin._power_reader.apu_power_source = lambda: False
    assert plugin._auto_tdp_supported() is False


def test_measured_route_is_not_offered_on_generic_hardware(Plugin, tmp_path, monkeypatch):
    from device_profiles import GENERIC

    plugin, _watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    plugin._device = GENERIC
    assert plugin._measured_power_capable() is False


def test_measured_overshoot_reasserts_then_leaves_the_route(Plugin, tmp_path, monkeypatch):
    import main as main_mod

    plugin, watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    clock = [100.0]
    monkeypatch.setattr(main_mod, "_monotonic", lambda: clock[0])
    applied = []

    async def apply_now(reason, **_kwargs):
        applied.append(reason)
        return TdpResult(30, None, True, "")

    plugin._apply_tdp_now = apply_now
    plugin._current_appid = 1234
    plugin._tdp_targets = types.SimpleNamespace(target={"pl1": 30})

    async def run(seconds):
        end = clock[0] + seconds
        while clock[0] < end:
            await plugin._measured_power_tick()
            clock[0] += 2.0

    asyncio.run(run(16))
    assert applied == ["measured-reassert"]
    assert plugin._tdp_backend.name == "ryzenadj-unverified"

    asyncio.run(run(16))
    assert plugin._tdp_backend.name == "acpi-alib"
    assert plugin._tdp_backend_history[-1]["outcome"] == "reselected"
    assert (
        tmp_path
        / "run/panel-de-control/route-ryzenadj-unverified-onexplayer_apex.not-honored"
    ).exists()
    assert plugin._tdp_diagnostics()["measured_power"]["exceeded"][0]["average_w"] == 70.0


def test_measured_watch_survives_periodic_reasserts_of_the_same_target(
    Plugin, tmp_path, monkeypatch,
):
    import main as main_mod

    plugin, watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    watts["value"] = 8.0
    clock = [100.0]
    monkeypatch.setattr(main_mod, "_monotonic", lambda: clock[0])
    plugin._current_appid = 1234

    async def run():
        for i in range(10):
            if i % 3 == 0:
                plugin._tdp_targets = types.SimpleNamespace(target={"pl1": 8})
            await plugin._measured_power_tick()
            clock[0] += 2.0

    asyncio.run(run())
    assert plugin._measured_verdict.state == "within_limit"


def test_measured_power_within_limit_keeps_the_route(Plugin, tmp_path, monkeypatch):
    import main as main_mod

    plugin, watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    watts["value"] = 29.0
    clock = [100.0]
    monkeypatch.setattr(main_mod, "_monotonic", lambda: clock[0])
    plugin._current_appid = 1234
    plugin._tdp_targets = types.SimpleNamespace(target={"pl1": 30})

    async def run():
        for _ in range(20):
            await plugin._measured_power_tick()
            clock[0] += 2.0

    asyncio.run(run())
    assert plugin._measured_verdict.state == "within_limit"
    assert plugin._tdp_backend.name == "ryzenadj-unverified"
    assert plugin._measured_history == type(plugin._measured_history)(maxlen=12)


def test_last_route_not_honored_keeps_tdp_and_reports_it(Plugin, tmp_path, monkeypatch):
    import main as main_mod

    plugin, _watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    (tmp_path / "proc/acpi/call").unlink()
    clock = [100.0]
    monkeypatch.setattr(main_mod, "_monotonic", lambda: clock[0])

    async def apply_now(reason, **_kwargs):
        return TdpResult(30, None, True, "")

    plugin._apply_tdp_now = apply_now
    plugin._current_appid = 1234
    plugin._tdp_targets = types.SimpleNamespace(target={"pl1": 30})

    async def run():
        for _ in range(20):
            await plugin._measured_power_tick()
            clock[0] += 2.0

    asyncio.run(run())
    assert plugin._tdp_backend.name == "ryzenadj-unverified"
    assert plugin._tdp_backend.measured_not_honored is True
    assert plugin._tdp_reason == "limit_not_honored"
    assert plugin._tdp_supported() is True
    assert plugin._auto_tdp_supported() is False


def test_guard_reprobe_recovers_strict_ryzenadj_after_read_loss(Plugin, tmp_path):
    binary = tmp_path / "ryzenadj"
    binary.write_text(
        "#!/bin/sh\n"
        "if [ \"$1\" = \"-i\" ]; then\n"
        "  printf '| STAPM LIMIT | 28.000 | stapm-limit |\\n'\n"
        "  printf '| PPT LIMIT FAST | 28.000 | fast-limit |\\n'\n"
        "  printf '| PPT LIMIT SLOW | 28.000 | slow-limit |\\n'\n"
        "fi\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    device = next(p for p in DEVICE_TABLE if p.key == "onexplayer_superx")
    backend = real_select_backend(
        device, root=str(tmp_path), ryzenadj_resolve=lambda: str(binary),
    )
    assert backend.probe() is True
    assert backend.set_tdp(28, ac=True).ok is True
    binary.chmod(0o644)
    assert backend.set_tdp(30, ac=True).ok is False

    plugin = Plugin()
    plugin._init()
    plugin._device = device
    plugin._tdp_backend = backend
    plugin._tdp_backend_used = True
    assert plugin._tdp_supported() is False

    binary.chmod(0o755)
    assert asyncio.run(plugin._probe_tdp_backend()) is True
    assert plugin._tdp_backend is backend
    assert plugin._tdp_supported() is True


def _measured_run(plugin, main_mod, monkeypatch, start=100.0):
    clock = [start]
    monkeypatch.setattr(main_mod, "_monotonic", lambda: clock[0])

    async def apply_now(reason, **_kwargs):
        return TdpResult(30, None, True, "")

    plugin._apply_tdp_now = apply_now
    plugin._current_appid = 1234
    plugin._tdp_targets = types.SimpleNamespace(target={"pl1": 30})

    def run(seconds):
        async def go():
            end = clock[0] + seconds
            while clock[0] < end:
                await plugin._measured_power_tick()
                clock[0] += 2.0
        asyncio.run(go())

    return run


def test_measured_exceed_count_resets_when_the_game_ends(Plugin, tmp_path, monkeypatch):
    import main as main_mod

    plugin, _watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    run = _measured_run(plugin, main_mod, monkeypatch)
    run(16)
    assert plugin._measured_exceeded == 1

    plugin._current_appid = None
    run(2)
    plugin._current_appid = 1234
    run(16)

    assert plugin._measured_exceeded == 1
    assert plugin._tdp_backend.name == "ryzenadj-unverified"


def test_external_writer_is_reported_instead_of_marking_the_route(
    Plugin, tmp_path, monkeypatch,
):
    import main as main_mod

    plugin, _watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    monkeypatch.setattr(plugin, "_external_tdp_writer", lambda: "hhd")
    run = _measured_run(plugin, main_mod, monkeypatch)

    run(34)

    assert plugin._tdp_backend.name == "ryzenadj-unverified"
    assert plugin._tdp_reason == "external_writer:hhd"
    assert plugin._tdp_diagnostics()["measured_power"]["external_writer"] == "hhd"
    episodes = len(plugin._measured_history)
    run(50)
    assert len(plugin._measured_history) == episodes
    assert not list((tmp_path / "run/panel-de-control").glob("route-*.not-honored"))


def test_backend_swapped_during_the_power_read_is_never_marked(
    Plugin, tmp_path, monkeypatch,
):
    import main as main_mod

    plugin, watts = _measured_plugin(Plugin, tmp_path, monkeypatch)
    run = _measured_run(plugin, main_mod, monkeypatch)
    run(16)
    other = FakeBackend()

    def read_and_swap():
        plugin._tdp_backend = other
        return watts["value"]

    plugin._power_reader.read_watts = read_and_swap
    run(16)

    assert plugin._tdp_backend is other
    assert not list((tmp_path / "run/panel-de-control").glob("route-*.not-honored"))



@pytest.mark.parametrize("presence", [True, False, None])
def test_ally_conflict_reports_steamos_service_without_changing_control(Plugin, presence):
    plugin = Plugin()
    plugin._init()
    plugin._device = next(item for item in DEVICE_TABLE if item.key == "rog_ally")
    plugin._steamos_manager_detector.active = lambda: presence
    settings_before = dict(plugin._settings)
    owner_before = getattr(plugin, "_tdp_external_owner", None)
    result = asyncio.run(plugin.get_tdp_conflict())
    assert result["steamos_manager_active"] is presence
    assert plugin._settings == settings_before
    assert getattr(plugin, "_tdp_external_owner", None) == owner_before
    assert plugin._tdp_backend.set_levels_calls == 0


@pytest.mark.parametrize("device", ["steam_deck_lcd", "steam_deck_oled", "rog_ally_x"])
def test_other_devices_do_not_probe_steamos_service(Plugin, device):
    plugin = Plugin()
    plugin._init()
    plugin._device = next(item for item in DEVICE_TABLE if item.key == device)

    def unexpected_probe():
        pytest.fail("SteamOS Manager probe escaped RC71L scope")

    plugin._steamos_manager_detector.active = unexpected_probe
    result = asyncio.run(plugin.get_tdp_conflict())
    assert result["steamos_manager_active"] is False


def test_report_environment_records_steam_layout_settings_redacted(Plugin):
    """A theme broke for many users with Home → «Fondo ampliado» on and the bundle never
    said so: the layout-affecting Steam settings ride in environment, booleans/enums only."""
    plugin = Plugin()
    plugin._init()

    env = plugin._report_environment({
        "steam_client_layout": {
            "status": "captured",
            "settings": {
                "library_home_big_art": True,
                "library_low_perf_mode": False,
                "library_display_size": 2,
                "show_store_content_on_home": "secret text",
                "unlisted_setting": True,
                "library_low_bandwidth_mode": float("nan"),
            },
        },
    })

    assert env["steam_client_layout"] == {
        "status": "captured",
        "settings": {
            "library_home_big_art": True,
            "library_low_perf_mode": False,
            "library_display_size": 2,
            "show_store_content_on_home": None,
            "library_low_bandwidth_mode": None,
        },
    }


@pytest.mark.parametrize("context", [None, {}, {"steam_client_layout": "junk"},
                                     {"steam_client_layout": {"status": "x" * 200}}])
def test_report_environment_marks_missing_steam_layout(Plugin, context):
    plugin = Plugin()
    plugin._init()

    layout = plugin._report_environment(context)["steam_client_layout"]

    assert layout["status"] in {"not_provided", "unavailable"}
    assert layout["settings"] == {}


def test_launch_frontend_does_not_duplicate_steam_layout(Plugin):
    plugin = Plugin()
    plugin._init()

    frontend = plugin._launch_report_state({"steam_client_layout": {"status": "captured"}})["frontend"]

    assert "steam_client_layout" not in frontend


def test_hide_steamos_card_persists_and_reaches_the_state(Plugin):
    p = Plugin()
    p._init()
    assert asyncio.run(p.get_tdp_state())["hide_tdp_steamos_card"] is False
    assert asyncio.run(p.set_hide_tdp_steamos_card(True)) is True
    assert asyncio.run(p.get_tdp_state())["hide_tdp_steamos_card"] is True
    p2 = Plugin()
    p2._init()
    assert p2._settings["hide_tdp_steamos_card"] is True
    assert asyncio.run(p2.get_tdp_state())["tdp_control_enabled"] is True
    assert asyncio.run(p2.set_hide_tdp_steamos_card(False)) is False
