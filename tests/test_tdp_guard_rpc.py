import asyncio
import importlib
import json
import sys
import time
import types
from dataclasses import replace

import pytest

from device_profiles import DEVICE_TABLE
from pdc_report import client as report_client
from pdc_report import collector as report_collector
from tdp.backend import TDPBackend
from tdp.overshoot import SUSTAIN_S, VERIFY_S, PlatformProfileWatch
from tdp.reconcile import ReconcileMemory
from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult


class FakeBackend(TDPBackend):
    supported = True
    supports_levels = True
    auto_tdp_safe = True
    name = "fake"
    low_battery_hold_strategy = "primary"

    def __init__(self):
        self.set_levels_calls = 0
        self.live_max = 35
        self._levels = {"pl1": 15, "pl2": 15, "pl3": 15}
        self._legacy_levels = None
        self._profile = "custom"

    def get_limits(self):
        return TdpLimits(min_w=5, default_w=15, max_w=35, max_ac_w=35)

    def level_limits(self):
        return {
            "pl1": {"min": 5, "max": 35},
            "pl2": {"min": 5, "max": 42},
            "pl3": {"min": 5, "max": 49},
        }

    def set_tdp(self, watts, ac):
        return self.set_levels(watts, watts, watts, ac)

    def set_levels(self, pl1, pl2, pl3, ac):
        self.set_levels_calls += 1
        self._levels = {
            "pl1": min(int(pl1), self.live_max),
            "pl2": int(pl2),
            "pl3": int(pl3),
        }
        if self._legacy_levels is not None:
            self._legacy_levels = dict(self._levels)
        return TdpResult(pl1, self._levels["pl1"], True, "")

    def read_applied(self):
        return self._levels["pl1"]

    def observe(self):
        surfaces = {
            self.name: {
                "pl1": RailReading(
                    self._levels["pl1"],
                    5,
                    self.live_max,
                ),
                "pl2": RailReading(self._levels["pl2"], 15, 42),
                "pl3": RailReading(self._levels["pl3"], 15, 49),
            },
        }
        if self._legacy_levels is not None:
            surfaces["legacy"] = {
                rail: RailReading(value)
                for rail, value in self._legacy_levels.items()
            }
        return TdpObservation(
            readable=True,
            surfaces=surfaces,
        )

    def set_surface(self, surface, **levels):
        if surface == "armoury":
            self._levels.update(levels)
        elif surface == "legacy":
            if self._legacy_levels is None:
                self._legacy_levels = dict(self._levels)
            self._legacy_levels.update(levels)

    def surface(self, surface):
        levels = (
            self._levels
            if surface == "armoury"
            else self._legacy_levels
        )
        return dict(levels) if levels is not None else None

    def profile_choices(self):
        return ["low-power", "balanced", "performance", "custom"]

    def set_profile(self, mode):
        self._profile = mode
        return True


class FakeFan:
    supported = True
    name = "fake-fan"

    def read_state(self):
        return {
            "supported": True,
            "source": "fake",
            "pwm_max": 255,
            "fans": [],
        }

    def apply_curve_all(self, points):
        pass

    def set_auto(self, points):
        pass

    def restore_auto(self):
        pass


class FakeLowBatteryHoldBackend:
    supported = True
    low_battery_hold_capable = True
    low_battery_hold_strategy = "legion-go-s-83n6"
    name = "ryzenadj-low-battery-hold"
    safety_locked = False

    def __init__(self):
        self.calls = []
        self.active = False
        self.releases = 0
        self.release_ok = True

    def low_battery_level_limits(self, maximum=None):
        maximum = 35 if maximum is None else int(maximum)
        return {
            "pl1": {"min": 5, "max": maximum},
            "pl2": {"min": 15, "max": maximum},
            "pl3": {"min": 20, "max": maximum},
        }

    def hold_levels(self, levels):
        self.calls.append(dict(levels))
        self.active = True
        self.safety_locked = True
        return TdpResult(
            levels["pl1"],
            None,
            True,
            "command accepted (limit readback unavailable)",
        )

    def release_hold(self):
        self.releases += 1
        if not self.release_ok:
            return False
        self.active = False
        self.safety_locked = False
        return True

    def observe_hold(self):
        return TdpObservation(readable=False)

    def diagnostics(self):
        return {"low_battery_hold_active": self.active}


@pytest.fixture
def plugin(tmp_path, monkeypatch):
    fake = types.ModuleType("decky")
    fake.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake.DECKY_USER = "deck"
    logs = {
        "info": [],
        "warning": [],
        "error": [],
        "exception": [],
    }
    fake.logger = types.SimpleNamespace(
        info=lambda *a, **k: logs["info"].append(a),
        warning=lambda *a, **k: logs["warning"].append(a),
        error=lambda *a, **k: logs["error"].append(a),
        exception=lambda *a, **k: logs["exception"].append(a),
    )
    monkeypatch.setitem(sys.modules, "decky", fake)
    import tdp.factory as factory

    monkeypatch.setattr(
        factory,
        "select_backend",
        lambda device, **kw: FakeBackend(),
    )
    import fans.control as fan_control

    monkeypatch.setattr(
        fan_control,
        "select_fan_backend",
        lambda device, **kw: FakeFan(),
    )
    import lifecycle

    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)
    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)
    instance = main.Plugin()
    instance._init()
    instance._test_logs = logs
    instance._tdp_profiles.set_pl1("global", instance._device.tdp_default)
    return instance


def test_stale_generation_never_writes(plugin):
    old = plugin._capture_tdp_command("old")
    plugin._capture_tdp_command("new")
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(old)
    assert plugin._tdp_backend.set_levels_calls == 0
    assert result.detail == "stale-generation"


def test_anatase_external_owner_blocks_guard_correction(plugin):
    plugin._os_id = "anatase"
    plugin._tdp_external_owner = True
    plugin._tdp_profiles.set_pl1("global", 25)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_targets is None
    assert plugin._tdp_status == "unverifiable"
    assert plugin._tdp_reason == "external_owner"


def _set_indeterminate_deck_ppt(plugin, *, with_marker=True):
    from device_profiles import DEVICE_TABLE

    plugin._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "steam_deck_oled"
    )
    plugin._settings["steamdeck_ppt_previous"] = (
        {"slow": 25, "fast": 30} if with_marker else None
    )
    plugin._tdp_backend.configured_tdp_state = lambda _snapshot=None: {
        "status": "unavailable",
        "max_w": None,
        "reason": "bounds_missing",
    }


@pytest.mark.parametrize("with_marker", [True, False])
def test_indeterminate_deck_probe_blocks_command_writes(plugin, with_marker):
    _set_indeterminate_deck_ppt(plugin, with_marker=with_marker)
    plugin._tdp_profiles.set_pl1("global", 25 if with_marker else 15)
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("startup"))

    assert plugin._tdp_backend.set_levels_calls == 0
    assert result.detail == "steamdeck-ppt-probe-pending"


@pytest.mark.parametrize("with_marker", [True, False])
def test_indeterminate_deck_probe_blocks_guard_writes(plugin, with_marker):
    _set_indeterminate_deck_ppt(plugin, with_marker=with_marker)
    plugin._tdp_profiles.set_pl1("global", 25 if with_marker else 15)
    plugin._tdp_backend.set_levels_calls = 0
    _reset_guard_memory(plugin)

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_reason == "steamdeck_ppt_probe_pending"
def test_command_preserves_requested_but_applies_live_target(plugin):
    plugin._tdp_profiles.set_pl1("global", 25)
    plugin._tdp_backend.live_max = 15
    command = plugin._capture_tdp_command("manual")
    result = plugin._execute_tdp_command(command)
    assert result.requested_w == 25
    assert result.applied_w == 15
    assert plugin._tdp_profiles.effective(None)["pl1"] == 25
    assert plugin._tdp_targets.requested["pl1"] == 25
    assert plugin._tdp_targets.target["pl1"] == 15


def test_legion_manual_ac_probe_attempts_once_then_reports_power_limit(
    plugin,
    monkeypatch,
):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    plugin._tdp_backend.probe_live_max_on_ac = True
    plugin._tdp_backend.live_max = 15
    plugin._tdp_backend._levels = {"pl1": 15, "pl2": 15, "pl3": 20}
    plugin._tdp_profiles.set_levels("global", 22, 22, 22)
    original_set_levels = plugin._tdp_backend.set_levels

    def reject_above_live_max(pl1, pl2, pl3, ac):
        original_set_levels(pl1, pl2, pl3, ac)
        return TdpResult(
            pl1,
            15,
            False,
            "write not confirmed: fake/pl1=15; rollback confirmed",
            "target_not_applied",
        )

    monkeypatch.setattr(plugin._tdp_backend, "set_levels", reject_above_live_max)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_targets.requested == {"pl1": 22, "pl2": 22, "pl3": 22}
    assert plugin._tdp_targets.target == {"pl1": 22, "pl2": 22, "pl3": 22}
    assert (plugin._tdp_status, plugin._tdp_reason) == (
        "constrained",
        "power_source_limit",
    )

    for now in (10.0, 10.75, 12.0, 40.0):
        plugin._tdp_guard_tick(now=now)

    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_live_max_probe_is_not_used_for_battery_or_auto_tdp(plugin):
    plugin._tdp_backend.probe_live_max_on_ac = True
    manual_ac = plugin._capture_tdp_command("manual", on_ac=True)

    assert plugin._probe_tdp_live_max(manual_ac) is True
    assert plugin._probe_tdp_live_max(
        replace(manual_ac, on_ac=False),
    ) is False
    assert plugin._probe_tdp_live_max(
        replace(manual_ac, auto_tdp=True),
    ) is False


def test_legion_power_limit_suppresses_scheduled_ac_settle_retries(
    plugin,
    monkeypatch,
):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    monkeypatch.setattr(plugin, "_offload", lambda callback: callback())
    plugin._tdp_backend.probe_live_max_on_ac = True
    plugin._tdp_backend.live_max = 15
    plugin._tdp_backend._levels = {"pl1": 15, "pl2": 15, "pl3": 20}
    plugin._tdp_profiles.set_levels("global", 22, 22, 22)
    original_set_levels = plugin._tdp_backend.set_levels

    def reject_above_live_max(pl1, pl2, pl3, ac):
        original_set_levels(pl1, pl2, pl3, ac)
        return TdpResult(
            pl1,
            15,
            False,
            "write not confirmed: fake/pl1=15; rollback confirmed",
            "target_not_applied",
        )

    monkeypatch.setattr(plugin._tdp_backend, "set_levels", reject_above_live_max)
    plugin._tdp_backend.set_levels_calls = 0
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))
    generation = plugin._tdp_generation

    plugin._reassert_tdp_only(on_ac=True)
    plugin._reassert_tdp_only(on_ac=True)

    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_generation == generation
    assert (plugin._tdp_status, plugin._tdp_reason) == (
        "constrained",
        "power_source_limit",
    )


def test_legion_probe_keeps_backoff_for_platform_profile_failure(
    plugin,
    monkeypatch,
):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    plugin._tdp_backend.probe_live_max_on_ac = True
    plugin._tdp_backend.live_max = 15
    plugin._tdp_profiles.set_levels("global", 22, 22, 22)
    original_set_levels = plugin._tdp_backend.set_levels

    def fail_platform_profile(pl1, pl2, pl3, ac):
        original_set_levels(pl1, pl2, pl3, ac)
        return TdpResult(
            pl1,
            15,
            False,
            "write not confirmed: platform-profile; rollback confirmed",
        )

    monkeypatch.setattr(
        plugin._tdp_backend,
        "set_levels",
        fail_platform_profile,
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert (plugin._tdp_status, plugin._tdp_reason) == (
        "settling",
        "write_rejected",
    )
    assert plugin._tdp_reconcile_memory.failures == 1


def test_guard_recovers_requested_when_live_ceiling_returns(plugin):
    plugin._tdp_profiles.set_pl1("global", 25)
    plugin._tdp_backend.live_max = 15
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))
    assert plugin._tdp_targets.target["pl1"] == 15
    plugin._tdp_backend.live_max = 35
    _reset_guard_memory(plugin)
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    assert plugin._tdp_targets.requested["pl1"] == 25
    assert plugin._tdp_targets.target["pl1"] == 25
    assert plugin._tdp_backend._levels["pl1"] == 25


def test_command_drops_generation_changed_during_observation(
    plugin,
    monkeypatch,
):
    command = plugin._capture_tdp_command("manual")
    original = plugin._tdp_backend.observe

    def observe_and_invalidate():
        observation = original()
        plugin._advance_tdp_generation()
        return observation

    monkeypatch.setattr(
        plugin._tdp_backend,
        "observe",
        observe_and_invalidate,
    )
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(command)
    assert result.detail == "stale-generation"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_named_firmware_mode_does_not_write_rails(plugin):
    plugin._device = replace(plugin._device, firmware_modes=True)
    plugin._settings["firmware_mode"] = "performance"
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("firmware-mode")
    )
    assert plugin._tdp_backend.set_levels_calls == 0
    assert result.detail == "firmware-mode:performance"
    assert plugin._tdp_history[-1]["action"] == "profile"
    assert plugin._tdp_history[-1]["firmware_mode"] == "performance"


def test_named_firmware_mode_releases_active_sidecar_before_applying_profile(
    plugin,
    monkeypatch,
):
    plugin._device = replace(plugin._device, firmware_modes=True)
    plugin._settings["firmware_mode"] = "performance"
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    plugin._low_battery_hold_backend = sidecar
    order = []
    original_release = sidecar.release_hold

    monkeypatch.setattr(
        sidecar,
        "release_hold",
        lambda: order.append("release") or original_release(),
    )
    monkeypatch.setattr(
        plugin._tdp_backend,
        "set_profile",
        lambda mode: order.append(f"profile:{mode}") or True,
    )

    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("firmware-mode")
    )

    assert result.ok is True
    assert order == ["release", "profile:performance"]


def test_named_firmware_mode_stops_when_active_sidecar_cannot_release(plugin):
    plugin._device = replace(plugin._device, firmware_modes=True)
    plugin._settings["firmware_mode"] = "performance"
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    sidecar.release_ok = False
    plugin._low_battery_hold_backend = sidecar

    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("firmware-mode")
    )

    assert result.ok is False
    assert plugin._tdp_backend._profile == "custom"
    assert plugin._tdp_reason == "low_battery_hold_restore_failed"


def test_rejected_firmware_mode_is_reported_and_not_persisted(
    plugin,
    monkeypatch,
):
    plugin._device = replace(plugin._device, firmware_modes=True)
    monkeypatch.setattr(
        plugin._tdp_backend,
        "set_profile",
        lambda mode: False,
    )
    state = asyncio.run(
        plugin.set_tdp_firmware_mode("performance")
    )
    assert state["firmware_mode"] == "custom"
    assert state["ownership"]["status"] == "rejected"
    assert state["ownership"]["reason"] == "firmware_mode_rejected"


def _reset_guard_memory(plugin):
    plugin._tdp_reconcile_memory = ReconcileMemory()


def _enable_auto_session(plugin, setpoint=5):
    plugin._set_current_appid("42")
    plugin._tdp_profiles.set_auto_config("global", 40, setpoint)
    plugin._tdp_profiles.set_auto_tdp("global", True)
    plugin._ensure_auto_session(on_ac=True)


def test_guard_does_not_reconcile_auto_setpoint_while_ui_is_active(plugin):
    _enable_auto_session(plugin)
    plugin._tdp_backend._levels = {"pl1": 7, "pl2": 15, "pl3": 20}
    asyncio.run(plugin.set_ui_active(True))
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_backend._levels["pl1"] == 15


def test_guard_does_not_reconcile_auto_setpoint_while_steam_has_focus(plugin):
    _enable_auto_session(plugin)
    plugin._tdp_backend._levels = {"pl1": 5, "pl2": 5, "pl3": 5}
    queued = plugin._capture_tdp_command("settle-retry")
    plugin._power_reader.read = lambda: {"watts": 6.0, "gpu_busy": 50.0}
    plugin._gamescope_stats.start = lambda: None
    plugin._gamescope_stats.read = lambda: {
        "fps": None,
        "focus": "steam",
        "age_s": None,
        "sample_at": None,
        "available": False,
        "reason": "no_game_focus",
    }

    asyncio.run(plugin._auto_tick())
    plugin._tdp_backend.set_levels_calls = 0
    stale = plugin._execute_tdp_command(queued)
    lifecycle = plugin._execute_tdp_command(
        plugin._capture_tdp_command("lifecycle")
    )
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert stale.detail == "stale-generation"
    assert lifecycle.detail == "auto-ui-active"
    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_backend._levels["pl1"] == 15


def test_focus_floor_repairs_drift_on_a_secondary_surface(plugin):
    _enable_auto_session(plugin)
    plugin._tdp_backend._levels = {"pl1": 5, "pl2": 5, "pl3": 5}
    plugin._tdp_backend._legacy_levels = {"pl1": 5, "pl2": 5, "pl3": 5}
    plugin._power_reader.read = lambda: {"watts": 6.0, "gpu_busy": 50.0}
    plugin._gamescope_stats.start = lambda: None
    plugin._gamescope_stats.read = lambda: {
        "fps": None,
        "focus": "steam",
        "age_s": None,
        "sample_at": None,
        "available": False,
        "reason": "no_game_focus",
    }

    asyncio.run(plugin._auto_tick())
    plugin._tdp_backend._legacy_levels["pl2"] = 14
    plugin._tdp_backend.set_levels_calls = 0
    asyncio.run(plugin._auto_tick())

    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_backend._legacy_levels == {
        "pl1": 15,
        "pl2": 15,
        "pl3": 15,
    }


def test_auto_guard_rechecks_power_source_after_observation(plugin, monkeypatch):
    import main as main_module

    power = {"ac": True}
    monkeypatch.setattr(
        main_module,
        "read_on_ac",
        lambda root="/": power["ac"],
    )
    _enable_auto_session(plugin, setpoint=10)
    plugin._tdp_backend._levels = {"pl1": 20, "pl2": 20, "pl3": 20}
    plugin._tdp_guard_tick(now=10.0)
    original_observe = plugin._tdp_backend.observe

    def observe_then_unplug():
        observation = original_observe()
        power["ac"] = False
        return observation

    monkeypatch.setattr(plugin._tdp_backend, "observe", observe_then_unplug)
    calls = []
    plugin._tdp_backend.apply_auto_targets = lambda targets, ac: calls.append(
        (dict(targets), ac)
    ) or TdpResult(targets["pl1"], targets["pl1"], True, "")

    plugin._tdp_guard_tick(now=10.75)

    assert calls == []


def test_queued_settle_retry_does_not_write_auto_setpoint_during_ui_pause(
    plugin,
):
    _enable_auto_session(plugin)
    plugin._tdp_backend._levels = {"pl1": 7, "pl2": 15, "pl3": 20}
    asyncio.run(plugin.set_ui_active(True))
    command = plugin._capture_tdp_command("settle-retry")
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._execute_tdp_command(command)

    assert result.detail == "auto-ui-active"
    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_backend._levels["pl1"] == 15


def test_guard_lifts_menus_left_at_3_w_with_auto_tdp_on_and_the_qam_open(plugin):
    # Report, Steam Deck: no game, Auto-TDP on, 12 W requested; something else wrote 3 W
    # and the menus crawled for eight minutes with the state still "in_sync".
    plugin._tdp_profiles.set_auto_tdp("global", True)
    asyncio.run(plugin.set_ui_active(True))
    plugin._tdp_backend._levels = {"pl1": 3, "pl2": 3, "pl3": 3}

    for now in (10.0, 10.75, 12.0):
        plugin._tdp_guard_tick(now=now)

    assert plugin._auto_controller is None
    assert plugin._tdp_backend._levels == {"pl1": 15, "pl2": 15, "pl3": 15}


def test_grid_queued_settle_retry_is_blocked_when_qam_opens(plugin):
    plugin._tdp_profiles.set_auto_tdp("global", True)
    command = plugin._capture_tdp_command("settle-retry")
    asyncio.run(plugin.set_ui_active(True))
    plugin._tdp_backend._levels = {"pl1": 7, "pl2": 15, "pl3": 20}
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._execute_tdp_command(command)

    assert result.detail == "auto-ui-active"
    assert plugin._auto_controller is None
    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_backend._levels["pl1"] == 7


def test_guard_ignores_one_shot_spike(plugin):
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_backend._levels["pl1"] = 15
    plugin._tdp_guard_tick(now=10.75)
    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_corrects_confirmed_drift_without_mutating_profile(plugin):
    plugin._tdp_profiles.set_pl1("global", 15)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_backend._levels["pl1"] == 15
    assert plugin._tdp_profiles.effective(None)["pl1"] == 15


def test_game_authoritative_reassert_rewrites_matching_persisted_target(plugin):
    plugin._tdp_backend.authoritative_reassert_s = 15.0
    plugin._tdp_profiles.set_pl1("global", 13)
    plugin._current_appid = "42"
    plugin._execute_tdp_command(plugin._capture_tdp_command("game"))
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=100.0)

    plugin._tdp_guard_tick(now=114.9)
    plugin._tdp_guard_tick(now=115.0)

    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_backend._levels == {"pl1": 13, "pl2": 15, "pl3": 15}
    assert plugin._tdp_profiles.effective("42")["pl1"] == 13
    assert plugin._tdp_history[-1]["action"] == "reassert"
    assert plugin._tdp_history[-1]["write"]["ok"] is True


def test_authoritative_reassert_is_idle_without_running_game(plugin):
    plugin._tdp_backend.authoritative_reassert_s = 15.0
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=100.0)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=115.0)

    assert plugin._tdp_backend.set_levels_calls == 0


def test_low_battery_hold_reasserts_the_selected_global_tdp(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 20, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 19, 23, 27)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=100.0)

    plugin._tdp_guard_tick(now=114.9)
    plugin._tdp_guard_tick(now=115.0)

    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_backend._levels == {"pl1": 19, "pl2": 23, "pl3": 27}
    assert plugin._tdp_profiles.effective(None)["pl1"] == 19


def test_primary_hold_is_not_verified_from_a_stale_in_sync_status(
    plugin,
    monkeypatch,
):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 20, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 20, 23, 27)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    assert plugin._tdp_status == "in_sync"
    plugin._tdp_backend._levels = {"pl1": 15, "pl2": 15, "pl3": 20}

    state = plugin._tdp_state(plugin._tdp_backend.observe())

    assert state["low_battery_hold"]["active"] is False
    assert state["low_battery_hold"]["verified"] is False


def test_low_battery_hold_off_does_not_read_battery_or_add_writes(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: (_ for _ in ()).throw(AssertionError("battery read while disabled")),
    )
    plugin._tdp_profiles.lend("charger")
    plugin._low_battery_watch_at = float("inf")
    plugin._settings["low_battery_tdp_hold"] = False
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=100.0)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=115.0)

    assert plugin._tdp_backend.set_levels_calls == 0


def test_low_battery_hold_setting_is_persisted_and_returned(plugin, monkeypatch):
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 42, "status": "Discharging"},
    )

    state = asyncio.run(plugin.set_low_battery_tdp_hold(True))

    assert plugin._settings["low_battery_tdp_hold"] is True
    assert state["low_battery_hold"] == {
        "available": True,
        "enabled": True,
        "active": False,
        "verified": False,
        "status": "inactive",
        "applied_w": None,
        "reason": "on_ac",
    }


def test_legion_go_s_hold_uses_requested_rails_without_the_firmware_cap(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 19, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 19, 23, 27)
    plugin._tdp_backend.live_max = 15
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=11.9)
    plugin._tdp_guard_tick(now=12.0)

    assert sidecar.calls == [
        {"pl1": 19, "pl2": 23, "pl3": 27},
        {"pl1": 19, "pl2": 23, "pl3": 27},
    ]
    assert plugin._tdp_backend.set_levels_calls == 0


def test_legion_go_s_manual_change_uses_the_hold_route_immediately(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 18, 22, 26)
    plugin._tdp_backend.live_max = 15
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("manual")
    )

    assert result.ok is True
    assert sidecar.calls == [{"pl1": 18, "pl2": 22, "pl3": 26}]
    assert plugin._tdp_backend.set_levels_calls == 0


def test_legion_go_s_hold_respects_boost_rail_floors(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    monkeypatch.setattr(
        plugin._tdp_backend,
        "level_limits",
        lambda: {
            "pl1": {"min": 5, "max": 35},
            "pl2": {"min": 15, "max": 35},
            "pl3": {"min": 20, "max": 35},
        },
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 5, 5, 5)

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert sidecar.calls == [{"pl1": 5, "pl2": 15, "pl3": 20}]


def test_legion_go_s_hold_builds_all_rails_when_primary_only_has_pl1(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    plugin._tdp_backend.supports_levels = False
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 5, 5, 5)

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert sidecar.calls == [{"pl1": 5, "pl2": 15, "pl3": 20}]


def test_legion_go_s_hold_honours_the_existing_battery_ceiling_opt_in(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(
        plugin._tdp_backend,
        "get_limits",
        lambda: TdpLimits(min_w=5, default_w=15, max_w=33, max_ac_w=40),
    )
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["unlock_battery_max"] = True
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 38, 38, 38)

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert sidecar.calls == [{"pl1": 38, "pl2": 38, "pl3": 38}]


def test_legion_go_s_write_only_hold_is_active_without_claiming_verification(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 19, 23, 27)

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))
    state = plugin._tdp_state(plugin._tdp_observation)

    assert state["low_battery_hold"]["active"] is True
    assert state["low_battery_hold"]["verified"] is False
    assert state["low_battery_hold"]["status"] == "unverified"
    assert state["low_battery_hold"]["applied_w"] is None
    assert state["ownership"]["status"] == "unverifiable"


def test_legion_go_s_ac_reapply_restores_hold_before_using_primary(
    plugin,
    monkeypatch,
):
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Charging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_backend.set_levels_calls = 0

    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("ac-change", on_ac=True)
    )

    assert result.ok is True
    assert sidecar.releases == 1
    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_go_s_hold_restores_its_snapshot_when_battery_recovers(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 21, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True

    plugin._tdp_guard_tick(now=10.0)

    assert sidecar.releases == 1
    assert sidecar.active is False


def test_failed_sidecar_restore_blocks_the_primary_guard(plugin, monkeypatch):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    sidecar.release_ok = False
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 21, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)

    assert sidecar.releases == 1
    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_status == "rejected"
    assert plugin._tdp_reason == "low_battery_hold_restore_failed"
    assert plugin._low_battery_hold_recovery_pending is True


def test_failed_sidecar_restore_is_reported_when_toggle_is_disabled(
    plugin,
    monkeypatch,
):
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    sidecar.release_ok = False
    plugin._low_battery_hold_backend = sidecar
    plugin._settings["low_battery_tdp_hold"] = True

    state = asyncio.run(plugin.set_low_battery_tdp_hold(False))

    assert plugin._settings["low_battery_tdp_hold"] is False
    assert state["supported"] is False
    assert state["low_battery_hold"]["enabled"] is False
    assert state["low_battery_hold"]["active"] is False
    assert state["low_battery_hold"]["status"] == "recovery_pending"
    assert state["low_battery_hold"]["verified"] is False


def test_disabling_sidecar_reapplies_the_primary_backend_after_restore(plugin):
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    plugin._low_battery_hold_backend = sidecar
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_backend.set_levels_calls = 0

    state = asyncio.run(plugin.set_low_battery_tdp_hold(False))

    assert sidecar.releases == 1
    assert plugin._tdp_backend.set_levels_calls == 1
    assert state["low_battery_hold"]["enabled"] is False


def test_emergency_handoff_defers_all_power_writers_until_serial_worker(
    plugin,
    monkeypatch,
):
    sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    sidecar.safety_locked = True
    plugin._low_battery_hold_backend = sidecar
    handoffs = []
    monkeypatch.setattr(
        plugin,
        "_restore_hhd_tdp",
        lambda preserve_ownership=False: handoffs.append(preserve_ownership) or True,
    )

    assert plugin._restore_power_handoff(preserve_ownership=True) is None
    assert sidecar.releases == 0
    assert handoffs == []


def test_emergency_handoff_preserves_active_backend_auto_ownership(
    plugin, monkeypatch
):
    releases = []
    plugin._tdp_backend.owns_auto_state = True
    monkeypatch.setattr(
        plugin._tdp_backend,
        "release",
        lambda: releases.append(True) or True,
    )

    assert plugin._restore_power_handoff(preserve_ownership=True) is None
    assert releases == []

    assert plugin._restore_power_handoff() is True
    assert releases == [True]


def test_power_draw_does_not_publish_cached_primary_blocking_readback(plugin):
    plugin._tdp_backend.blocking = True
    plugin._tdp_observation = plugin._tdp_backend.observe()

    power = asyncio.run(plugin.get_power_draw())

    assert power["applied"] is None


def test_failed_common_hold_is_never_reported_as_active(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    monkeypatch.setattr(
        plugin._tdp_backend,
        "set_levels",
        lambda pl1, pl2, pl3, ac: TdpResult(pl1, None, False, "rejected"),
    )
    plugin._settings["low_battery_tdp_hold"] = True

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))
    state = plugin._tdp_state(plugin._tdp_observation)

    assert state["low_battery_hold"]["active"] is False
    assert state["low_battery_hold"]["verified"] is False
    assert state["low_battery_hold"]["status"] == "failed"


@pytest.mark.parametrize("inactive_auto", ("module", "unsafe_backend"))
def test_inactive_auto_intent_does_not_block_low_battery_hold(
    plugin,
    monkeypatch,
    inactive_auto,
):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_auto_tdp("global", True)
    if inactive_auto == "module":
        plugin._settings["disabled_modules"] = ["autoTdp"]
    else:
        plugin._tdp_backend.auto_tdp_safe = False

    decision = plugin._low_battery_hold_decision(on_ac=False)

    assert decision.active is True
    assert decision.reason == "active"


def test_active_auto_control_still_blocks_low_battery_hold(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_auto_tdp("global", True)

    decision = plugin._low_battery_hold_decision(on_ac=False)

    assert decision.active is False
    assert decision.reason == "auto_tdp"


def test_sidecar_rechecks_ac_immediately_before_writing(plugin, monkeypatch):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    command = plugin._capture_tdp_command("manual", on_ac=False)

    result = plugin._execute_tdp_command(command)

    assert sidecar.calls == []
    assert result.detail == "low-battery-hold-condition-changed"


def test_startup_recovers_an_interrupted_low_battery_hold(plugin, monkeypatch):
    recovered = []
    plugin._low_battery_hold_backend = types.SimpleNamespace(
        safety_locked=True,
        recover_runtime_transaction=lambda: recovered.append(True) or {
            "ok": True,
            "detail": "restored",
        },
    )

    async def ownership_is_free():
        return False

    monkeypatch.setattr(plugin, "_prime_tdp_ownership", ownership_is_free)
    monkeypatch.setattr(plugin, "_recover_tdp_runtime_transaction", lambda: True)

    assert asyncio.run(plugin._recover_tdp_startup_state()) is True
    assert recovered == [True]


def test_anatase_defers_sidecar_recovery_while_hhd_owns_tdp(plugin, monkeypatch):
    recovered = []
    plugin._os_id = "anatase"
    plugin._low_battery_hold_backend = types.SimpleNamespace(
        safety_locked=True,
        recover_runtime_transaction=lambda: recovered.append(True) or {
            "ok": True,
            "detail": "restored",
        },
    )
    plugin._low_battery_hold_recovery_pending = True

    async def ownership_is_external():
        plugin._tdp_external_owner = True
        return True

    monkeypatch.setattr(plugin, "_prime_tdp_ownership", ownership_is_external)

    assert asyncio.run(plugin._recover_tdp_startup_state()) is False
    assert recovered == []
    assert plugin._low_battery_hold_recovery_pending is True
    assert plugin._tdp_supported() is False


def test_string_false_does_not_enable_low_battery_hold(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: (_ for _ in ()).throw(AssertionError("invalid bool read battery")),
    )
    plugin._tdp_profiles.lend("charger")
    plugin._low_battery_watch_at = float("inf")
    plugin._settings["low_battery_tdp_hold"] = "false"
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=15.0)

    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_keeps_global_and_game_profiles_independent(plugin):
    plugin._tdp_profiles.set_pl1("global", 18)
    plugin._tdp_profiles.create_game_from_global("42")
    plugin._tdp_profiles.set_pl1("game", 25, appid="42")

    plugin._current_appid = "42"
    plugin._execute_tdp_command(plugin._capture_tdp_command("game"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    assert plugin._tdp_backend._levels["pl1"] == 25
    assert plugin._tdp_profiles.effective("42")["pl1"] == 25
    assert plugin._tdp_profiles.effective(None)["pl1"] == 18

    plugin._current_appid = None
    plugin._advance_tdp_generation()
    plugin._execute_tdp_command(plugin._capture_tdp_command("global"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=20.0)
    plugin._tdp_guard_tick(now=20.75)
    assert plugin._tdp_backend._levels["pl1"] == 18
    assert plugin._tdp_profiles.effective(None)["pl1"] == 18
    assert plugin._tdp_profiles.effective("42")["pl1"] == 25


def test_guard_respects_follow_global_without_losing_stored_game_value(plugin):
    plugin._tdp_profiles.set_pl1("global", 22)
    plugin._tdp_profiles.create_game_from_global("42")
    plugin._tdp_profiles.set_pl1("game", 12, appid="42")
    plugin._tdp_profiles.set_follow_global("42", True)
    plugin._current_appid = "42"

    plugin._execute_tdp_command(plugin._capture_tdp_command("follow-global"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert plugin._tdp_backend._levels["pl1"] == 22
    assert plugin._tdp_profiles.effective("42")["pl1"] == 22
    assert plugin._tdp_profiles.effective(None)["pl1"] == 22
    plugin._tdp_profiles.set_follow_global("42", False)
    assert plugin._tdp_profiles.effective("42")["pl1"] == 12


def test_guard_does_nothing_with_control_off(plugin):
    plugin._settings["tdp_control_enabled"] = False
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=11.0)
    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_does_not_call_full_reapply(plugin, monkeypatch):
    calls = []
    monkeypatch.setattr(
        plugin,
        "_reapply_all",
        lambda *a, **k: calls.append(True),
    )
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    assert calls == []


def test_guard_tick_does_not_change_generation(plugin):
    generation = plugin._tdp_generation
    plugin._tdp_guard_tick(now=10.0)
    assert plugin._tdp_generation == generation


def test_guard_drops_stale_observation_before_writing(plugin, monkeypatch):
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=10.0)
    original = plugin._tdp_backend.observe

    def observe_and_invalidate():
        observation = original()
        plugin._advance_tdp_generation()
        return observation

    monkeypatch.setattr(
        plugin._tdp_backend,
        "observe",
        observe_and_invalidate,
    )
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_guard_tick(now=10.75)
    assert plugin._tdp_backend.set_levels_calls == 0


def test_write_only_guard_drops_stale_generation(plugin):
    class InvalidatingWriteOnly(FakeBackend):
        readback = False

        def observe(self):
            plugin._advance_tdp_generation()
            return TdpObservation(readable=False)

        def set_levels(self, pl1, pl2, pl3, ac):
            self.set_levels_calls += 1
            return TdpResult(pl1, None, True, "")

    plugin._tdp_backend = InvalidatingWriteOnly()
    plugin._tdp_reconcile_memory = ReconcileMemory()
    plugin._tdp_guard_tick(now=0.0)
    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_delay_respects_minimum_correction_interval(
    plugin,
    monkeypatch,
):
    import main as main_module

    plugin._tdp_reconcile_memory = ReconcileMemory(
        pending_signature=(("fake", "pl1", 30, 15),),
        pending_since=99.0,
        last_write_at=99.0,
    )
    monkeypatch.setattr(main_module.time, "monotonic", lambda: 100.0)
    assert plugin._tdp_guard_delay() == 1.0


def test_guard_delay_wakes_when_game_authoritative_reassert_is_due(
    plugin,
    monkeypatch,
):
    import main as main_module

    plugin._tdp_backend.authoritative_reassert_s = 15.0
    plugin._current_appid = "42"
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=100.0)
    monkeypatch.setattr(main_module.time, "monotonic", lambda: 114.0)

    assert plugin._tdp_guard_delay() == 1.0


def test_write_only_guard_uses_backend_heartbeat(plugin):
    class WriteOnly(FakeBackend):
        readback = False
        guard_interval_s = 15.0
        heartbeat_s = 30.0

        def observe(self):
            return TdpObservation(readable=False)

        def set_levels(self, pl1, pl2, pl3, ac):
            self.set_levels_calls += 1
            return TdpResult(pl1, None, True, "")

    plugin._tdp_backend = WriteOnly()
    plugin._tdp_observation = TdpObservation(readable=False)
    plugin._tdp_reconcile_memory = ReconcileMemory()
    plugin._tdp_guard_tick(now=0.0)
    plugin._tdp_guard_tick(now=15.0)
    plugin._tdp_guard_tick(now=29.9)
    plugin._tdp_guard_tick(now=30.0)
    assert plugin._tdp_backend.set_levels_calls == 2


def test_report_contains_tdp_transition_history(plugin, monkeypatch):
    monkeypatch.setattr(
        report_collector,
        "tail_logs",
        lambda *a, **k: [],
    )
    monkeypatch.setattr(
        report_collector,
        "sysfs_snapshot",
        lambda *a, **k: {},
    )
    monkeypatch.setattr(
        report_collector,
        "kernel_logs",
        lambda *a, **k: [],
    )
    monkeypatch.setattr(
        report_collector,
        "build_bundle",
        lambda **kwargs: kwargs,
    )

    def hud_state():
        return {
            "capability": "inactive",
            "applyStatus": "pending",
            "conflict": None,
            "model": {},
            "values": {},
        }

    monkeypatch.setattr(plugin, "_hud_state", hud_state)
    plugin._execute_tdp_command(
        plugin._capture_tdp_command("report-test")
    )
    plugin._powerstation_detector.tdp_active = lambda: True
    bundle = asyncio.run(
        plugin._build_report_bundle(
            ["tdp"],
            "test",
            "/home/deck",
            "handheld",
            {
                "display": {
                    "brightness": {
                        "subscribe_available": False,
                        "set_available": True,
                        "adaptive": True,
                    },
                },
                "qam": {
                    "rendered_count": 8,
                    "rendered_unique_count": 7,
                },
                "steam_performance": {
                    "schema": 1,
                    "current": {
                        "profile": {
                            "status": "request_failed",
                            "running_game_id": "42",
                        },
                    },
                    "events": [],
                },
                "report_kind": "feature",
            },
        )
    )
    assert bundle["kind"] == "feature"
    history = bundle["state"]["tdp_diagnostics"]["history"]
    assert history
    last = history[-1]
    assert {
        "action",
        "scope",
        "write",
        "requested",
        "target",
        "target_reasons",
        "observation",
        "status",
    } <= last.keys()
    diagnostics = bundle["state"]["tdp_diagnostics"]
    assert diagnostics["backend_descriptor"] == plugin._tdp_backend_diagnostics()
    cpu_gpu = bundle["state"]["cpu_gpu_diagnostics"]
    assert set(cpu_gpu) == {"cpu", "gpu", "steamdeck_ppt", "reapply", "resume_hold"}
    assert cpu_gpu["cpu"]["supported"] is False
    assert cpu_gpu["gpu"]["supported"] is False
    assert bundle["state"]["lifecycle_diagnostics"] == plugin._lifecycle.diagnostics()
    assert bundle["state"]["controller_diagnostics"] == (
        plugin._controller_backend.diagnostics()
    )
    assert bundle["state"]["tdp_conflict"]["powerstation_active"] is True
    display = bundle["state"]["display_diagnostics"]
    assert display["frontend"] == {
        "brightness": {
            "subscribe_available": False,
            "set_available": True,
            "adaptive": True,
        },
    }
    assert {"supported", "probe_detail", "wayland_display", "last_apply"} <= (
        display["backend"].keys()
    )
    assert bundle["state"]["launch"]["frontend"]["qam"] == {
        "rendered_count": 8,
        "rendered_unique_count": 7,
    }
    assert bundle["state"]["launch"]["frontend"]["steam_performance"] == {
        "schema": 1,
        "current": {
            "profile": {
                "status": "request_failed",
                "running_game_id": "42",
            },
        },
        "events": [],
    }
    hud = bundle["state"]["hud_diagnostics"]
    assert hud["capability"] == "inactive"


def _values(value):
    """Every leaf of a JSON-like value as text; a substring search would also match
    the appid's digits inside a timing such as 0.000136542."""
    if isinstance(value, dict):
        return [leaf for item in value.values() for leaf in _values(item)]
    if isinstance(value, (list, tuple)):
        return [leaf for item in value for leaf in _values(item)]
    return [str(value)]


def test_report_collects_autotdp_diagnostics_for_an_unrelated_category(
    plugin, monkeypatch
):
    import main as main_module

    monkeypatch.setattr(main_module, "_monotonic", lambda: 100.0)
    monkeypatch.setattr(report_collector, "tail_logs", lambda *a, **k: [])
    monkeypatch.setattr(report_collector, "sysfs_snapshot", lambda *a, **k: {})
    monkeypatch.setattr(report_collector, "kernel_logs", lambda *a, **k: {})
    monkeypatch.setattr(
        report_collector,
        "build_bundle",
        lambda **kwargs: kwargs,
    )
    monkeypatch.setattr(plugin, "_hud_state", lambda: {})

    plugin._set_current_appid("42")
    plugin._tdp_profiles.set_auto_config("game", 60, 15, appid="42")
    plugin._tdp_profiles.set_auto_tdp("game", True, appid="42")
    controller, _created = plugin._ensure_auto_session(on_ac=True)
    decision = controller.step(fps=60, signal_reason="ok", gpu_busy=55)
    plugin._record_auto_status(
        decision,
        {"age_s": 0.2, "focus": "42"},
    )
    plugin._gamescope_stats._apply_line("fps=58")
    plugin._gamescope_stats._apply_line("focus=42")
    asyncio.run(plugin.set_ui_active(True))
    plugin._auto_stats_reader_active = True
    plugin._auto_apply_blocked = True
    plugin._auto_apply_attempts = 2
    plugin._auto_apply_retry_at = 105.0
    for _ in range(6):
        plugin._auto_learning.record("42", 60, True, 15, stable=True)

    bundle = asyncio.run(
        plugin._build_report_bundle(
            ["fans"],
            "The fan page is slow",
            "/home/deck",
            "handheld",
            {},
        )
    )

    auto = bundle["state"]["auto_tdp"]
    assert bundle["categories"] == ["fans"]
    assert auto["schema"] == 1
    assert auto["supported"] is True
    assert auto["enabled"] is True
    assert auto["active"] is True
    assert auto["target_fps"] == 60
    assert auto["ui"]["active"] is True
    assert auto["ui"]["focus_hold"] is False
    assert auto["apply"]["blocked"] is True
    assert auto["apply"]["attempts"] == 2
    assert auto["apply"]["retry_in_s"] == 5.0
    assert auto["signal"]["reader_requested"] is True
    assert auto["signal"]["focus"] == "game"
    assert auto["learning"]["usable"] is True
    assert auto["last_pre_ui"]["reason"] != "ui_active"
    assert auto["last_pre_ui"]["fps"] == 58
    assert "42" not in _values(auto)


def test_autotdp_diagnostics_do_not_reprobe_backend_readiness(plugin):
    plugin._set_current_appid("42")
    plugin._tdp_profiles.set_auto_tdp("game", True, appid="42")
    plugin._ensure_auto_session(on_ac=True)
    calls = 0

    def ready():
        nonlocal calls
        calls += 1
        return True

    plugin._tdp_backend.ready = ready

    diagnostics = plugin._auto_tdp_diagnostics(
        {
            "supports_auto_tdp": True,
            "auto_config": {"enabled": True, "target_fps": 40},
            "auto_limits": {"min": 5, "max": 35, "max_ac": 35},
            "on_ac": True,
        },
        {"auto_tdp": True, "setpoint": 15},
    )

    assert diagnostics["active"] is True
    assert calls == 0


def test_autotdp_diagnostics_include_sanitized_gpu_signal_source(plugin):
    plugin._power_reader.gpu_diagnostics = lambda: {
        "source": "intel_xe_fdinfo",
        "state": "ok",
        "clients": 3,
        "engines": 4,
    }

    diagnostics = plugin._auto_tdp_diagnostics({}, {})

    assert diagnostics["signal"]["gpu_activity"] == {
        "source": "intel_xe_fdinfo",
        "state": "ok",
        "clients": 3,
        "engines": 4,
    }


@pytest.mark.parametrize(
    "on_ac, expected_max",
    [(False, 35), (True, 40)],
)
def test_autotdp_diagnostics_apply_configured_range_to_learning(
    plugin, on_ac, expected_max
):
    plugin._set_current_appid("42")
    plugin._tdp_profiles.set_auto_tdp("game", True, appid="42")
    for _ in range(6):
        plugin._auto_learning.record("42", 60, on_ac, 42, stable=True)

    diagnostics = plugin._auto_tdp_diagnostics(
        {
            "supports_auto_tdp": True,
            "auto_config": {
                "enabled": True,
                "target_fps": 60,
                "min_tdp": 12,
                "max_tdp": 40,
            },
            "auto_limits": {"min": 5, "max": 35, "max_ac": 45},
            "on_ac": on_ac,
        },
        {"auto_tdp": True, "setpoint": 15},
    )

    assert diagnostics["effective_range"] == {"min_w": 12, "max_w": expected_max}
    assert diagnostics["learning"]["candidate_watts"] == expected_max


def test_incomplete_feature_report_keeps_its_kind(plugin, monkeypatch):
    async def fail_bundle(*_args, **_kwargs):
        raise RuntimeError("incomplete")

    captured = {}

    def build_bundle(**kwargs):
        captured.update(kwargs)
        return kwargs

    monkeypatch.setattr(plugin, "_build_report_bundle", fail_bundle)
    monkeypatch.setattr(report_collector, "build_bundle", build_bundle)
    monkeypatch.setattr(
        report_client,
        "submit",
        lambda *_args, **_kwargs: {"ok": True, "code": "PDC-TEST"},
    )

    result = asyncio.run(plugin.submit_report(
        ["themes"],
        "please add this",
        {"report_kind": "feature"},
    ))

    assert result["ok"] is True
    assert captured["kind"] == "feature"
    assert captured["state"] == {
        "auto_tdp": {"schema": 1, "error": "bundle_incomplete"},
    }


def test_cpu_gpu_diagnostics_allowlist_drops_app_identity(plugin):
    class _MaliciousGpu:
        supported = True
        backend = "fake"

        def diagnostics(self):
            return {
                "backend": "fake",
                "supported": True,
                "range": {"min_mhz": 200, "max_mhz": 2000},
                "applied": {"min_mhz": 300, "max_mhz": 1800},
                "appid": "APPID-SECRET",
                "title": "GAME-TITLE-SECRET",
                "raw_sysfs": "/home/alice/secret",
            }

    plugin._gpu_clock = _MaliciousGpu()
    encoded = json.dumps(plugin._cpu_gpu_diagnostics(), sort_keys=True)
    assert "APPID-SECRET" not in encoded
    assert "GAME-TITLE-SECRET" not in encoded
    assert "/home/alice" not in encoded


def test_cpu_gpu_diagnostics_keeps_deck_ppt_probe_failure_reason(plugin):
    plugin._tdp_backend.diagnostics = lambda: {
        "ppt": {"supported": False, "source": None},
        "ppt_reason": "contradictory_labels",
    }

    deck = plugin._cpu_gpu_diagnostics()["steamdeck_ppt"]

    assert deck["probe_reason"] == "contradictory_labels"
    assert deck["overclock"] == {
        "detected": False,
        "max_w": None,
        "source": None,
        "status": "unsupported",
        "reason": None,
    }


def test_confirmed_resume_is_written_to_plugin_log(plugin):
    wakeup = {"value": 10}
    suspended = {"value": 0.0}
    plugin._lifecycle._read_wakeup = lambda: wakeup["value"]
    plugin._lifecycle._read_suspend = lambda: suspended["value"]
    plugin._lifecycle._read_ac = lambda: True
    plugin._lifecycle.check(now=0.0)
    wakeup["value"] = 11
    suspended["value"] = 2.5

    plugin._lifecycle.check(now=2.0)

    lifecycle_logs = [
        args
        for args in plugin._test_logs["info"]
        if args and args[0] == "Lifecycle transition %s"
    ]
    assert lifecycle_logs
    assert json.loads(lifecycle_logs[-1][1]) == {
        "event": "resume_detected",
        "full_delay_seconds": 4.0,
        "suspend_seconds": 2.5,
        "tdp_settle_retries": 3,
    }


def test_controller_dbus_failure_is_written_to_plugin_log(plugin):
    event = {
        "operation": "reset_default",
        "ok": False,
        "reason": "busctl_exit",
        "returncode": 1,
    }

    plugin._log_controller_event(event)

    assert plugin._test_logs["warning"][-1][0] == "Controller transition %s"
    assert json.loads(plugin._test_logs["warning"][-1][1]) == event


def test_backend_diagnostics_explain_selection_without_personal_identifiers(plugin):
    plugin._tdp_backend.probe_trace = ({
        "candidate": "fake",
        "backend": "fake",
        "supported": True,
    },)

    descriptor = plugin._tdp_backend_diagnostics()

    assert descriptor["device_key"] == plugin._device.key
    assert descriptor["generic"] is plugin._device.is_generic
    assert descriptor["backend"] == "fake"
    assert descriptor["supported"] is True
    assert descriptor["readback"] is True
    assert descriptor["rails"] == ["pl1", "pl2", "pl3"]
    assert descriptor["guard_interval_s"] == 2.0
    assert descriptor["read_tolerance_w"] == 0
    assert descriptor["authoritative_reassert_s"] is None
    assert descriptor["low_battery_hold"] == {
        "strategy": "primary",
        "enabled": False,
        "active": False,
        "verified": False,
        "recovery_pending": False,
        "reason": "disabled",
        "battery_percent": None,
        "sidecar": None,
    }
    assert descriptor["limits"]["default"] == 15
    assert descriptor["level_limits"]["pl1"]["max"] == 35
    assert descriptor["probe_trace"][0]["candidate"] == "fake"
    assert descriptor["errors"] == {}
    encoded = json.dumps(descriptor).lower()
    for forbidden in ("appid", "title", "hostname", "serial", "uuid", "/home/"):
        assert forbidden not in encoded


def test_backend_diagnostics_publish_authoritative_reassert_cadence(plugin):
    plugin._tdp_backend.authoritative_reassert_s = 15.0

    descriptor = plugin._tdp_backend_diagnostics()

    assert descriptor["authoritative_reassert_s"] == 15.0


def test_backend_diagnostics_keep_write_only_sidecar_active_but_unverified(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 20, 20, 20)
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    descriptor = plugin._tdp_backend_diagnostics()

    assert descriptor["low_battery_hold"]["active"] is True
    assert descriptor["low_battery_hold"]["verified"] is False


def test_backend_diagnostics_are_logged_once_as_compact_json(plugin):
    plugin._test_logs["info"].clear()

    plugin._log_tdp_backend_diagnostics()

    assert len(plugin._test_logs["info"]) == 1
    fmt, encoded = plugin._test_logs["info"][0]
    assert fmt == "TDP backend %s"
    assert json.loads(encoded)["backend"] == "fake"
    assert "\n" not in encoded


def test_unsupported_backend_diagnostics_use_warning(plugin):
    plugin._tdp_backend.supported = False
    plugin._test_logs["warning"].clear()

    plugin._log_tdp_backend_diagnostics()

    assert plugin._test_logs["warning"][0][0] == "TDP backend %s"


def test_backend_diagnostics_survive_broken_live_limits(plugin, monkeypatch):
    monkeypatch.setattr(
        plugin._tdp_backend,
        "get_limits",
        lambda: (_ for _ in ()).throw(OSError("unreadable")),
    )
    plugin._test_logs["warning"].clear()

    descriptor = plugin._tdp_backend_diagnostics()
    plugin._log_tdp_backend_diagnostics()

    assert descriptor["limits_source"] == "profile_fallback"
    assert descriptor["limits"]["default"] == plugin._device.tdp_default
    assert descriptor["errors"]["limits"] == "OSError"
    assert plugin._test_logs["warning"][0][0] == "TDP backend %s"


def test_transition_records_action_scope_and_write_result(plugin):
    plugin._test_logs["info"].clear()

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    event = plugin._tdp_history[-1]
    assert event["action"] == "apply"
    assert event["scope"] == "global"
    assert event["control_enabled"] is True
    assert event["on_ac"] is True
    assert event["firmware_mode"] == "custom"
    assert event["write"] == {
        "ok": True,
        "applied": event["target"]["pl1"],
        "detail": "",
        "failure_kind": None,
    }
    assert event["target_reasons"]["pl2"] == "live_min"
    assert "appid" not in json.dumps(event).lower()
    fmt, encoded = plugin._test_logs["info"][-1]
    assert fmt == "TDP transition %s"
    assert json.loads(encoded)["action"] == "apply"


def test_backend_diagnostics_include_selected_rail_floors(plugin):
    plugin._tdp_backend._rail_floors = {"pl2": 15, "pl3": 20}

    descriptor = plugin._tdp_backend_diagnostics()

    assert descriptor.get("rail_floors") == {"pl2": 15, "pl3": 20}


def test_backend_can_cap_boost_rails_to_active_battery_max(plugin):
    plugin._tdp_backend.cap_boost_to_active = True
    plugin._tdp_backend.get_limits = lambda: TdpLimits(
        min_w=5,
        default_w=15,
        max_w=33,
        max_ac_w=40,
    )
    plugin._tdp_backend.level_limits = lambda: {
        "pl1": {"min": 5, "max": 40},
        "pl2": {"min": 15, "max": 40},
        "pl3": {"min": 20, "max": 40},
    }

    command = plugin._capture_tdp_command("battery", on_ac=False)

    assert command.safe_bounds == {
        "pl1": {"min": 5, "max": 33},
        "pl2": {"min": 15, "max": 33},
        "pl3": {"min": 20, "max": 33},
    }


def _use_real_steamdeck_backend(plugin, root, slow, fast):
    from device_profiles import DEVICE_TABLE
    from tdp.steamdeck_hwmon import SteamDeckHwmonBackend

    directory = root / "sys/class/hwmon/hwmon7"
    directory.mkdir(parents=True)
    values = {
        "name": "amdgpu",
        "power1_label": "slowPPT",
        "power1_cap": slow * 1_000_000,
        "power1_cap_min": 0,
        "power1_cap_max": 29_000_000,
        "power2_label": "fastPPT",
        "power2_cap": fast * 1_000_000,
        "power2_cap_min": 0,
        "power2_cap_max": 30_000_000,
    }
    for name, value in values.items():
        (directory / name).write_text(str(value))

    plugin._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "steam_deck_lcd"
    )
    plugin._tdp_backend = SteamDeckHwmonBackend(
        TdpLimits(3, 12, 15, 15),
        "steam_deck_lcd",
        root=str(root),
    )
    plugin._settings["steamdeck_ppt_previous"] = None
    return directory


@pytest.mark.parametrize(
    ("slow_ppt", "fast_ppt", "requested", "expected_target", "ceiling"),
    [
        pytest.param(15, 15, (14, 17), (14, 15), 15, id="stock"),
        pytest.param(25, 30, (25, 29), (25, 25), 25, id="overclocked"),
    ],
)
def test_steamdeck_caps_derived_boost_rails_to_the_detected_ceiling(
    plugin,
    tmp_path,
    slow_ppt,
    fast_ppt,
    requested,
    expected_target,
    ceiling,
):
    directory = _use_real_steamdeck_backend(plugin, tmp_path, slow_ppt, fast_ppt)
    plugin._tdp_profiles.set_levels("global", requested[0], *requested)
    plugin._tdp_profiles.set_boost_mode("global", "auto")
    plugin._tdp_profiles.set_pl1("global", requested[0])
    derived = plugin._tdp_profiles.effective(None)
    requested = (derived["pl2"], derived["pl3"])
    expected_target = (min(requested[0], ceiling), min(requested[1], ceiling))

    command = plugin._capture_tdp_command("manual", on_ac=True)
    result = plugin._execute_tdp_command(command)
    state = plugin._tdp_state(plugin._observe_tdp_sync())

    expected_limits = {
        "pl2": {"min": 3, "max": ceiling},
        "pl3": {"min": 3, "max": ceiling},
    }
    requested_levels = dict(zip(("pl2", "pl3"), requested))
    target_levels = dict(zip(("pl2", "pl3"), expected_target))
    assert command.safe_bounds == expected_limits
    assert result.ok is True
    assert plugin._tdp_targets.requested == requested_levels
    assert plugin._tdp_targets.target == target_levels
    assert state["level_limits"] == expected_limits
    assert state["ppt"]["visual_max"] == 30
    for cap_file, watts in zip(("power1_cap", "power2_cap"), expected_target):
        assert (directory / cap_file).read_text().strip() == str(watts * 1_000_000)


@pytest.mark.parametrize(
    ("slow_ppt", "fast_ppt", "requested"),
    [
        pytest.param(15, 15, (14, 17), id="stock"),
        pytest.param(25, 30, (25, 29), id="overclocked"),
    ],
)
def test_steamdeck_custom_boost_rails_reach_the_driver_maximum(
    plugin,
    tmp_path,
    slow_ppt,
    fast_ppt,
    requested,
):
    directory = _use_real_steamdeck_backend(plugin, tmp_path, slow_ppt, fast_ppt)
    plugin._tdp_profiles.set_levels("global", requested[0], *requested)

    command = plugin._capture_tdp_command("manual", on_ac=True)
    result = plugin._execute_tdp_command(command)
    state = plugin._tdp_state(plugin._observe_tdp_sync())

    driver_limits = {"pl2": {"min": 3, "max": 29}, "pl3": {"min": 3, "max": 30}}
    assert command.safe_bounds == driver_limits
    assert result.ok is True
    assert plugin._tdp_targets.target == dict(zip(("pl2", "pl3"), requested))
    assert state["level_limits"] == driver_limits
    assert state["limits"]["max"] == slow_ppt
    for cap_file, watts in zip(("power1_cap", "power2_cap"), requested):
        assert (directory / cap_file).read_text().strip() == str(watts * 1_000_000)


def test_steamdeck_custom_boost_rails_stay_capped_while_auto_tdp_owns_power(plugin, tmp_path):
    _use_real_steamdeck_backend(plugin, tmp_path, 15, 15)
    plugin._tdp_profiles.set_levels("global", 14, 14, 17)
    plugin._tdp_profiles.set_auto_tdp("global", True)

    state = plugin._tdp_state(plugin._observe_tdp_sync())

    assert state["level_limits"] == {"pl2": {"min": 3, "max": 15}, "pl3": {"min": 3, "max": 15}}


def test_confirmed_secondary_rail_floor_is_constrained_without_retry(plugin):
    plugin._tdp_backend._rail_floors = {"pl2": 15, "pl3": 20}
    plugin._tdp_backend.level_limits = lambda: {
        "pl1": {"min": 5, "max": 35},
        "pl2": {"min": 15, "max": 42},
        "pl3": {"min": 20, "max": 49},
    }
    plugin._tdp_backend._levels = {"pl1": 15, "pl2": 15, "pl3": 20}
    plugin._tdp_profiles.set_levels("global", 15, 15, 15)

    result = plugin._execute_tdp_command(
        plugin._capture_tdp_command("manual")
    )

    assert result.ok is True
    assert plugin._tdp_targets.requested == {
        "pl1": 15,
        "pl2": 15,
        "pl3": 15,
    }
    assert plugin._tdp_targets.target == {
        "pl1": 15,
        "pl2": 15,
        "pl3": 20,
    }
    assert plugin._tdp_targets.reasons == {"pl3": "safe_min"}
    assert plugin._tdp_status == "constrained"
    assert plugin._tdp_reconcile_memory.failures == 0
    plugin._tdp_backend.set_levels_calls = 0
    plugin._tdp_guard_tick(now=10.0)
    assert plugin._tdp_backend.set_levels_calls == 0


def test_disabling_control_records_handoff_without_writing(plugin, monkeypatch):
    plugin._tdp_backend.set_levels_calls = 0

    def handoff():
        plugin._tdp_backend._levels["pl1"] = 20
        return True

    monkeypatch.setattr(plugin, "_restore_hhd_tdp", handoff)
    asyncio.run(plugin.set_tdp_control_enabled(False))

    event = plugin._tdp_history[-1]
    assert event["reason"] == "control-disabled"
    assert event["action"] == "release"
    assert event["control_enabled"] is False
    assert event["write"] is None
    assert event["observation"]["surfaces"]["fake"]["pl1"]["applied"] == 20
    assert plugin._tdp_backend.set_levels_calls == 0


def test_disabling_control_reports_pending_release_when_handoff_fails(
    plugin, monkeypatch
):
    monkeypatch.setattr(plugin, "_restore_power_handoff", lambda: False)

    asyncio.run(plugin.set_tdp_control_enabled(False))

    assert plugin._settings["tdp_control_enabled"] is False
    assert plugin._tdp_status == "rejected"
    assert plugin._tdp_reason == "release_failed"
    event = plugin._tdp_history[-1]
    assert event["reason"] == "control-disable-release-failed"
    assert event["status"] == "rejected"


def test_disabling_power_module_reports_pending_release_when_handoff_fails(
    plugin, monkeypatch
):
    monkeypatch.setattr(plugin, "_restore_power_handoff", lambda: False)

    asyncio.run(plugin.set_ui_module("power", True))

    assert plugin._tdp_status == "rejected"
    assert plugin._tdp_reason == "release_failed"
    event = plugin._tdp_history[-1]
    assert event["reason"] == "module-disable-release-failed"
    assert event["status"] == "rejected"


def test_stable_guard_does_not_add_history_or_logs(plugin):
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    history_size = len(plugin._tdp_history)
    plugin._test_logs["info"].clear()

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=12.0)

    assert len(plugin._tdp_history) == history_size
    assert plugin._test_logs["info"] == []


def test_tdp_health_only_reports_recovery_in_same_game_and_power_source(plugin, monkeypatch):
    signals = []
    monkeypatch.setattr(plugin, "_health_signal", signals.append)

    def transition(game, status, ac=True):
        plugin._current_appid = game
        plugin._tdp_status = status
        plugin._record_tdp_transition("manual", action="apply", on_ac=ac)

    transition("1", "settling")
    transition("0", "rejected")
    transition("1", "rejected")
    transition("2", "in_sync")
    transition("2", "rejected")
    transition("2", "in_sync", False)
    transition("2", "rejected", False)
    transition("2", "settling", False)
    transition("2", "in_sync", False)
    assert signals == ["tdp_rejected"] * 4 + ["tdp_recovered"]


def test_rejected_write_warns_and_later_recovery_is_logged(plugin, monkeypatch):
    original = plugin._tdp_backend.set_levels
    monkeypatch.setattr(
        plugin._tdp_backend,
        "set_levels",
        lambda pl1, pl2, pl3, ac: TdpResult(pl1, 15, False, "busy"),
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    rejected = plugin._tdp_history[-1]
    assert rejected["write"]["ok"] is False
    assert rejected["status"] == "settling"
    assert plugin._test_logs["warning"][-1][0] == "TDP transition %s"

    monkeypatch.setattr(plugin._tdp_backend, "set_levels", original)
    plugin._execute_tdp_command(plugin._capture_tdp_command("retry"))

    recovered = plugin._tdp_history[-1]
    assert recovered["write"]["ok"] is True
    assert recovered["status"] in {"in_sync", "constrained"}
    assert plugin._test_logs["info"][-1][0] == "TDP transition %s"


def test_follow_global_transition_uses_scope_without_appid(plugin):
    plugin._tdp_profiles.create_game_from_global("42")
    plugin._tdp_profiles.set_follow_global("42", True)
    plugin._current_appid = "42"

    plugin._execute_tdp_command(plugin._capture_tdp_command("follow-global"))

    event = plugin._tdp_history[-1]
    assert event["scope"] == "game_follow_global"
    assert "appid" not in json.dumps(event).lower()


def test_asus_steam_profile_drift_is_recovered_under_four_seconds(plugin):
    plugin._tdp_backend.set_surface(
        "legacy",
        pl1=15,
        pl2=15,
        pl3=15,
    )
    plugin._tdp_profiles.set_pl1("global", 10)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend.set_surface(
        "armoury",
        pl1=30,
        pl2=42,
        pl3=49,
    )
    plugin._tdp_backend.set_surface(
        "legacy",
        pl1=30,
        pl2=42,
        pl3=49,
    )
    plugin._tdp_guard_tick(now=100.0)
    plugin._tdp_guard_tick(now=100.75)
    assert plugin._tdp_backend.surface("armoury") == {
        "pl1": 10,
        "pl2": 15,
        "pl3": 15,
    }
    assert plugin._tdp_backend.surface("legacy") == {
        "pl1": 10,
        "pl2": 15,
        "pl3": 15,
    }
    assert plugin._tdp_profiles.effective(None)["pl1"] == 10


def test_game_change_invalidates_queued_old_command(plugin):
    plugin._current_appid = "old"
    old = plugin._capture_tdp_command("old-game")
    plugin._current_appid = "new"
    plugin._tdp_profiles.create_game_from_global("new")
    plugin._tdp_profiles.set_pl1("game", 20, appid="new")
    plugin._capture_tdp_command("new-game")
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(old)
    assert result.detail == "stale-generation"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_ac_change_invalidates_queued_old_command(plugin):
    old = plugin._capture_tdp_command("ac", on_ac=True)
    plugin._capture_tdp_command("battery", on_ac=False)
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(old)
    assert result.detail == "stale-generation"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_auto_command_rechecks_power_source_before_backend_ownership(
    plugin, monkeypatch
):
    import main as main_module

    calls = []
    plugin._tdp_backend.apply_auto_targets = lambda targets, ac: calls.append(
        (dict(targets), ac)
    ) or TdpResult(targets["pl1"], targets["pl1"], True, "")
    plugin._tdp_profiles.set_auto_config("global", 40, 18)
    plugin._tdp_profiles.set_auto_tdp("global", True)
    plugin._ensure_auto_session(on_ac=True)
    command = plugin._capture_tdp_command("auto", on_ac=True)
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)

    result = plugin._execute_tdp_command(command)

    assert result.detail == "stale-power-source"
    assert calls == []


def test_firmware_mode_invalidates_queued_custom_command(plugin):
    old = plugin._capture_tdp_command("custom")
    plugin._device = replace(plugin._device, firmware_modes=True)
    plugin._settings["firmware_mode"] = "performance"
    plugin._capture_tdp_command("firmware-mode")
    plugin._tdp_backend.set_levels_calls = 0
    result = plugin._execute_tdp_command(old)
    assert result.detail == "stale-generation"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_only_touches_tdp(plugin, monkeypatch):
    calls = []
    for name in (
        "_apply_charge_limit",
        "_apply_cpu",
        "_apply_gpu_clock",
        "_reapply_fans",
        "_reapply_color",
    ):
        monkeypatch.setattr(
            plugin,
            name,
            lambda name=name: calls.append(name),
        )
    plugin._tdp_backend._levels["pl1"] = 30
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    assert calls == []
    assert plugin._tdp_backend.set_levels_calls == 1


def test_guard_logs_low_battery_threshold_crossings_once(plugin, monkeypatch):
    main_module = sys.modules["main"]
    on_ac = {"value": False}
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": on_ac["value"])
    percent = {"value": 25}
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": percent["value"], "status": "Discharging"},
    )

    def crossings():
        return [
            json.loads(args[1])
            for args in plugin._test_logs["info"]
            if args and args[0] == "Low battery TDP threshold %s"
        ]

    plugin._tdp_guard_tick(now=10.0)
    percent["value"] = 20
    plugin._tdp_guard_tick(now=30.0)
    assert crossings() == []

    plugin._tdp_guard_tick(now=71.0)
    plugin._tdp_guard_tick(now=140.0)
    on_ac["value"] = True
    plugin._tdp_guard_tick(now=210.0)

    logged = crossings()
    assert [entry["below"] for entry in logged] == [True, False]
    entering = logged[0]
    assert entering["battery_percent"] == 20
    assert entering["on_ac"] is False
    assert entering["hold_enabled"] is False
    assert entering["hold_reason"] in {"disabled", "unsupported"}
    assert set(entering["requested"]) >= {"pl1"}
    assert "observation" in entering
    assert logged[1]["on_ac"] is True


def test_resume_and_ac_changes_expedite_a_firmware_handoff_retry(plugin):
    calls = []
    plugin._tdp_backend.expedite_handoff_retry = lambda: calls.append(True)

    plugin._log_lifecycle_event({"event": "resume_detected"})
    plugin._log_lifecycle_event({"event": "ac_changed", "on_ac": True})
    plugin._log_lifecycle_event({"event": "baseline"})

    assert len(calls) == 2


@pytest.mark.parametrize("on_ac", [False, True])
@pytest.mark.parametrize(
    "start_rails, held_rails",
    [
        # Battery drops while 15 W is applied: the rollback fails and "balanced" takes over.
        ((15, 15, 15), {"pl1": 22, "pl2": 18, "pl3": 37}),
        # Panel starts with the rails already pinned: there is nothing to roll back.
        ((25, 25, 30), {"pl1": 25, "pl2": 25, "pl3": 30}),
    ],
)
def test_go_2_83n0_retakes_tdp_when_the_battery_leaves_the_firmware_floor(
    plugin, monkeypatch, tmp_path, start_rails, held_rails, on_ac,
):
    # Report trace, 83N0 on battery: 15 W confirmed at 22 %; from 19 % down every write is
    # dropped and the rails read 25/25/30 in "custom" and 22/18/37 in "balanced".
    from test_tdp_factory import _mk_legion_firmware, _set_fw_current

    from device_quirks import legion_go_2_83n0_firmware_attr_quirks
    from tdp.firmware_attr import FirmwareAttrBackend

    main_module = sys.modules["main"]
    clock = {"now": 1000.0}
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    monkeypatch.setattr("tdp.firmware_attr.time.monotonic", lambda: clock["now"])
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": on_ac)
    battery = {"present": True, "percent": 19, "status": "Discharging"}
    monkeypatch.setattr(plugin._battery, "read", lambda: dict(battery))
    root = str(tmp_path / "root")
    _mk_legion_firmware(root, "83N0", "custom", current=start_rails)
    device = next(profile for profile in DEVICE_TABLE if profile.key == "legion_go_2")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits(min_w=5, default_w=15, max_w=30, max_ac_w=35),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        safety_lock_path=str(tmp_path / "firmware.lock"),
        **legion_go_2_83n0_firmware_attr_quirks(device, root),
    )
    rails = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
    write = backend._write

    def pinned_write(path, value):
        ok = write(path, value)
        if battery["percent"] <= 20:
            pinned = (25, 25, 30) if backend.read_profile() == "custom" else (22, 18, 37)
            for attr, watts in zip(rails, pinned):
                _set_fw_current(root, attr, watts)
        return ok

    backend._write = pinned_write
    plugin._tdp_backend = backend
    plugin._tdp_profiles.set_levels("global", 12, 12, 12)

    def run_for(seconds):
        end = clock["now"] + seconds
        while clock["now"] < end:
            clock["now"] += 1.0
            if backend.safety_locked:
                plugin._recover_tdp_runtime_transaction()
            plugin._tdp_guard_tick(now=clock["now"])
            locked.append(backend.safety_locked)
            supported.append(plugin._tdp_state(plugin._tdp_observation)["supported"])

    locked, supported = [], []
    run_for(1200)
    # The control must not be reported as missing while the firmware refuses.
    assert all(supported)
    held = plugin._tdp_ownership_state(plugin._tdp_observation)
    assert held["applied"] == held_rails
    assert held["low_battery_limited"] is True

    battery["percent"] = 22
    run_for(65)

    assert backend.read_applied() == 12
    freed = plugin._tdp_ownership_state(plugin._tdp_observation)
    assert freed["low_battery_limited"] is False


def test_low_battery_lock_keeps_the_choice_and_names_the_device_limit(plugin, monkeypatch):
    # Legion Go 2 at 20 %: 12 W over 20 W was dropped, the rollback too, and the rails read 25/25/30.
    battery = {"percent": 20}
    monkeypatch.setattr(plugin._battery, "read", lambda: dict(battery))
    backend = plugin._tdp_backend
    monkeypatch.setattr(backend, "low_battery_pins_rails", True, raising=False)
    monkeypatch.setattr(backend, "safety_locked", True, raising=False)
    monkeypatch.setattr(backend, "ready", lambda: False, raising=False)
    plugin._tdp_profiles.set_levels("global", 12, 12, 12)

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("manual-watts"))
    state = plugin._tdp_state(plugin._tdp_observation)

    assert result.ok is False
    assert state["supported"] is True
    assert state["ownership"]["status"] == "rejected"
    assert state["ownership"]["low_battery_limited"] is True
    assert state["ownership"]["target"]["pl1"] == 12

    battery["percent"] = 60
    assert plugin._tdp_state(plugin._tdp_observation)["supported"] is False


@pytest.mark.parametrize("on_ac", [False, True])
def test_go_s_83l3_names_the_low_battery_limit_and_retakes_tdp(plugin, monkeypatch, tmp_path, on_ac):
    # Report traces, 83L3: 8 W confirmed at 22 %; from 20 % down every write reads back
    # 30/15/20 and the firmware accepts them again at 21 %.
    from test_tdp_factory import _mk_legion_firmware, _set_fw_current

    from device_quirks import legion_go_s_83l3_firmware_attr_quirks
    from tdp.firmware_attr import FirmwareAttrBackend

    main_module = sys.modules["main"]
    clock = {"now": 1000.0}
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    monkeypatch.setattr("tdp.firmware_attr.time.monotonic", lambda: clock["now"])
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": on_ac)
    battery = {"present": True, "percent": 20, "status": "Discharging"}
    monkeypatch.setattr(plugin._battery, "read", lambda: dict(battery))
    root = str(tmp_path / "root")
    _mk_legion_firmware(root, "83L3", "custom", current=(8, 8, 8))
    device = next(profile for profile in DEVICE_TABLE if profile.key == "legion_go_s")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits(min_w=5, default_w=15, max_w=30, max_ac_w=33),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        safety_lock_path=str(tmp_path / "firmware.lock"),
        **legion_go_s_83l3_firmware_attr_quirks(device, root),
    )
    write = backend._write

    def pinned_write(path, value):
        ok = write(path, value)
        if battery["percent"] <= 20:
            for attr, watts in zip(("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"), (30, 15, 20)):
                _set_fw_current(root, attr, watts)
        return ok

    backend._write = pinned_write
    plugin._tdp_backend = backend
    plugin._tdp_profiles.set_levels("global", 10, 10, 10)

    def run_for(seconds):
        end = clock["now"] + seconds
        while clock["now"] < end:
            clock["now"] += 1.0
            if backend.safety_locked:
                plugin._recover_tdp_runtime_transaction()
            plugin._tdp_guard_tick(now=clock["now"])

    run_for(1200)
    held = plugin._tdp_ownership_state(plugin._tdp_observation)
    assert held["applied"] == {"pl1": 30, "pl2": 15, "pl3": 20}
    assert held["low_battery_limited"] is True

    battery["percent"] = 21
    run_for(65)

    assert backend.read_applied() == 10
    freed = plugin._tdp_ownership_state(plugin._tdp_observation)
    assert freed["low_battery_limited"] is False


class HiddenLimitBackend(FakeBackend):
    """Readback echoes the last write while the firmware may run its own
    maximum limits underneath, as the Ally X RC72LA does."""

    name = "firmware-attr:asus-armoury"

    def __init__(self, restore_on="any"):
        super().__init__()
        self.hidden = False
        self.restore_on = restore_on
        self.writes = []

    def set_levels(self, pl1, pl2, pl3, ac):
        previous = dict(self._levels)
        result = super().set_levels(pl1, pl2, pl3, ac)
        self.writes.append(dict(self._levels))
        changed = self._levels != previous
        if self.restore_on == "any" or (self.restore_on == "changed" and changed):
            self.hidden = False
        return result


class Meter:
    def __init__(self, backend, overshoot_w=43.0):
        self.backend = backend
        self.overshoot_w = overshoot_w

    def read_watts(self):
        if self.backend.hidden:
            return self.overshoot_w
        return float(self.backend._levels["pl1"])

    def read(self):
        return {"watts": self.read_watts(), "gpu_busy": 90}


ALLY_X = next(profile for profile in DEVICE_TABLE if profile.key == "rog_ally_x")


def start_game(plugin, backend, watts=20):
    plugin._device = ALLY_X
    plugin._tdp_backend = backend
    plugin._power_reader = Meter(backend)
    plugin._tdp_profiles.set_pl1("global", watts)
    plugin._current_appid = "3240220"
    plugin._execute_tdp_command(plugin._capture_tdp_command("game"))
    plugin._tdp_reconcile_memory = ReconcileMemory(last_write_at=0.0)
    backend.writes.clear()


def run(plugin, start, seconds, step=2.0):
    now = start
    while now < start + seconds:
        plugin._tdp_guard_tick(now=now)
        now += step
    return now


def overshoot_logs(plugin):
    return [
        json.loads(args[1])
        for args in plugin._test_logs["info"]
        if args and args[0] == "TDP overshoot %s"
    ]


def test_ally_x_game_peak_survives_opening_panel_but_not_game_exit(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend, watts=30)
    plugin._current_appid = "2417610"
    plugin._power_reader.apu_power_source = lambda: True
    plugin._power_reader.read_watts = lambda: 47.6
    plugin._tdp_guard_tick(now=10.0)
    plugin._ui_active = True
    plugin._power_reader.read_watts = lambda: 49.5
    plugin._tdp_guard_tick(now=12.0)
    plugin._power_reader.read_watts = lambda: 30.1
    power = asyncio.run(plugin.get_power_draw())
    assert power["watts"] == 30.1
    assert power["game_peak"] == {"appid": "2417610", "watts": 47.6, "pl1": 30}
    plugin._set_current_appid(None)
    plugin._set_current_appid("2417610")
    assert "game_peak" not in asyncio.run(plugin.get_power_draw())


def test_game_peak_rejects_an_ambiguous_gpu_sensor(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend, watts=30)
    plugin._power_reader.apu_power_source = lambda: False
    plugin._power_reader.read_watts = lambda: 47.6
    plugin._tdp_guard_tick(now=10.0)
    assert "game_peak" not in asyncio.run(plugin.get_power_draw())


def test_in_sync_rails_with_normal_draw_never_add_writes(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    run(plugin, 10.0, 300.0)
    assert backend.writes == []
    assert overshoot_logs(plugin) == []


def test_hidden_firmware_limit_is_detected_and_restored(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    backend.hidden = True
    now = run(plugin, 10.0, SUSTAIN_S + 6.0)
    assert backend.writes == [{"pl1": 20, "pl2": 20, "pl3": 20}]
    assert plugin._tdp_history[-1]["action"] == "overshoot-rewrite"
    run(plugin, now, 10.0)
    states = [entry["state"] for entry in overshoot_logs(plugin)]
    assert states == ["correcting", "restored"]
    assert plugin._tdp_ownership_state(plugin._tdp_observation)["overshoot"][
        "state"
    ] == "restored"
    assert plugin._tdp_profiles.effective("3240220")["pl1"] == 20


def test_same_value_write_ignored_falls_back_to_a_changed_value(plugin):
    backend = HiddenLimitBackend(restore_on="changed")
    start_game(plugin, backend)
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + VERIFY_S + 10.0)
    assert backend.writes[0] == {"pl1": 20, "pl2": 20, "pl3": 20}
    assert backend.writes[1] == {"pl1": 19, "pl2": 19, "pl3": 19}
    assert backend.writes[2] == {"pl1": 20, "pl2": 20, "pl3": 20}
    assert backend._levels == {"pl1": 20, "pl2": 20, "pl3": 20}
    assert backend.hidden is False
    assert overshoot_logs(plugin)[-1]["state"] == "restored"


def test_a_firmware_that_ignores_the_watts_is_not_nudged_across_a_band(plugin):
    backend = HiddenLimitBackend(restore_on="changed")
    backend.ignores_watts = True
    start_game(plugin, backend)
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + VERIFY_S + 10.0)
    assert backend.writes and {write["pl1"] for write in backend.writes} == {20}


@pytest.mark.parametrize(
    "setup",
    ["no_game", "generic", "desktop", "write_only", "low_target"],
)
def test_ineligible_contexts_never_correct(plugin, setup):
    backend = HiddenLimitBackend()
    start_game(plugin, backend, watts=7 if setup == "low_target" else 20)
    if setup == "no_game":
        plugin._current_appid = None
    elif setup == "generic":
        plugin._device = replace(ALLY_X, is_generic=True)
    elif setup == "desktop":
        plugin._device = replace(ALLY_X, key="desktop_pc")
    elif setup == "write_only":
        backend.readback = False
    backend.hidden = True
    backend.writes.clear()
    run(plugin, 10.0, 120.0)
    corrections = [
        entry for entry in plugin._tdp_history
        if str(entry["action"]).startswith("overshoot-")
    ]
    assert corrections == []
    assert overshoot_logs(plugin) == []


def test_diagnostics_expose_the_monitor_state(plugin):
    backend = HiddenLimitBackend(restore_on="never")
    start_game(plugin, backend)
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + 4.0)
    diagnostics = plugin._tdp_diagnostics()["overshoot"]
    assert diagnostics["correcting"] is True
    assert diagnostics["last"]["target_w"] == 20
    assert diagnostics["last"]["peak_w"] == 43.0


def test_ui_activity_flag_does_not_disable_detection(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    plugin._ui_active = True
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + 6.0)
    assert backend.writes == [{"pl1": 20, "pl2": 20, "pl3": 20}]


def test_restored_notice_expires_even_when_detection_stops(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    backend.hidden = True
    now = run(plugin, 10.0, SUSTAIN_S + 10.0)
    assert plugin._tdp_ownership_state(plugin._tdp_observation)["overshoot"]
    plugin._settings["tdp_control_enabled"] = False
    run(plugin, now, 120.0)
    assert plugin._tdp_ownership_state(plugin._tdp_observation)["overshoot"] is None


def test_correcting_notice_disappears_when_detection_stops(plugin):
    backend = HiddenLimitBackend(restore_on="never")
    start_game(plugin, backend)
    backend.hidden = True
    now = run(plugin, 10.0, SUSTAIN_S + 4.0)
    assert plugin._tdp_ownership_state(plugin._tdp_observation)["overshoot"]
    plugin._settings["tdp_control_enabled"] = False
    run(plugin, now, 30.0)
    assert plugin._tdp_ownership_state(plugin._tdp_observation)["overshoot"] is None


@pytest.mark.parametrize("variant", ["ryzenadj", "rearm_83l3"])
def test_backends_without_physical_evidence_are_left_alone(plugin, variant):
    backend = HiddenLimitBackend()
    if variant == "ryzenadj":
        backend.name = "ryzenadj"
    else:
        backend.name = "firmware-attr:lenovo-wmi-other"
        backend.rearms_on_ignored_writes = True
    start_game(plugin, backend)
    backend.hidden = True
    backend.writes.clear()
    run(plugin, 10.0, 120.0)
    assert backend.writes == []
    assert overshoot_logs(plugin) == []


@pytest.mark.parametrize(("guarded", "expected_writes"), [(True, 1), (False, 0)])
def test_legacy_asus_fallback_is_watched_only_where_it_is_guarded(
    plugin, guarded, expected_writes
):
    backend = HiddenLimitBackend()
    backend.name = "asus-nb-wmi"
    backend.hidden_overshoot_guard = guarded
    start_game(plugin, backend)
    backend.hidden = True
    backend.writes.clear()
    run(plugin, 10.0, SUSTAIN_S + 6.0)
    assert len(backend.writes) == expected_writes
    assert bool(overshoot_logs(plugin)) is guarded


class PolicyBoundBackend(HiddenLimitBackend):
    """Xbox Ally X RC74XA on a kernel without its power limits (#1012): the
    legacy rails echo every write while the firmware ignores them; only a
    thermal policy write before the rails brings them back, as HHD does."""

    name = "asus-nb-wmi"
    hidden_overshoot_guard = True
    thermal_policy_reassert = True
    kernel_power_limits_missing = True

    def __init__(self, policy_ok=True):
        super().__init__(restore_on="never")
        self.policy_ok = policy_ok
        self.policy_writes = 0

    def reassert_thermal_policy(self):
        self.policy_writes += 1
        if not self.policy_ok:
            return {"ok": False, "policy": 0, "detail": "policy write failed"}
        self.restore_on = "any"
        return {"ok": True, "policy": 0, "readback": 0}

    def read_thermal_policy(self):
        return 0


def test_legacy_asus_fallback_reasserts_the_thermal_policy_as_last_step(plugin):
    backend = PolicyBoundBackend()
    start_game(plugin, backend)
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + 3 * VERIFY_S + 10.0)
    assert backend.policy_writes == 1
    assert backend.hidden is False
    logs = overshoot_logs(plugin)
    assert [(entry["state"], entry["method"]) for entry in logs][-2:] == [
        ("correcting", "policy"),
        ("restored", "policy"),
    ]
    assert logs[0]["thermal_policy"] == 0
    assert logs[0]["kernel_power_limits_missing"] is True
    assert logs[0]["applied"] == {"asus-nb-wmi": {"pl1": 20, "pl2": 20, "pl3": 20}}
    policy_logs = [
        args for args in plugin._test_logs["info"]
        if args and args[0] == "TDP overshoot policy %s"
    ]
    assert len(policy_logs) == 1


def test_failed_thermal_policy_write_still_rewrites_and_never_blocks(plugin):
    backend = PolicyBoundBackend(policy_ok=False)
    start_game(plugin, backend)
    backend.hidden = True
    run(plugin, 10.0, SUSTAIN_S + 3 * VERIFY_S + 10.0)
    assert backend.policy_writes == 1
    assert len(backend.writes) == 4
    assert overshoot_logs(plugin)[-1]["state"] == "unresolved"
    assert plugin._tdp_status == "in_sync"


class Profiles:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return (("asus-wmi", self.value),)


@pytest.mark.parametrize(
    ("backend_name", "expected_writes"),
    [("firmware-attr:asus-armoury", 2), ("firmware-attr:lenovo-wmi-other", 0)],
)
def test_platform_profile_change_rewrites_asus_rails_twice(
    plugin, backend_name, expected_writes
):
    backend = HiddenLimitBackend()
    backend.name = backend_name
    start_game(plugin, backend)
    profiles = Profiles("performance")
    plugin._tdp_profile_watch = PlatformProfileWatch(read=profiles)
    now = run(plugin, 10.0, 10.0, step=0.5)
    backend.writes.clear()
    profiles.value = "balanced"
    run(plugin, now, 10.0, step=0.5)
    assert backend.writes == [{"pl1": 20, "pl2": 20, "pl3": 20}] * expected_writes
    if expected_writes:
        assert plugin._tdp_history[-1]["action"] == "profile-reassert"
        change = plugin._tdp_diagnostics()["overshoot"]["profile_change"]
        assert change["to"] == ["balanced"]


@pytest.mark.parametrize("appid", ["3240220", None])
@pytest.mark.report(514)
def test_returning_fans_to_auto_rewrites_asus_rails(plugin, appid):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    plugin._current_appid = appid
    plugin._execute_tdp_command(plugin._capture_tdp_command("global"))
    plugin._tdp_profile_watch = PlatformProfileWatch(read=Profiles("performance"))
    now = run(plugin, 10.0, 10.0, step=0.5)
    backend.writes.clear()
    resets = [now]
    plugin._fan_ctrl = types.SimpleNamespace(
        consume_power_limits_reset=lambda: resets.pop() if resets else None,
    )
    run(plugin, now, 20.0, step=0.5)
    assert backend.writes == [{"pl1": 20, "pl2": 20, "pl3": 20}] * 3
    assert plugin._tdp_diagnostics()["overshoot"]["profile_change"]["cause"] == "fan-auto"


def test_profile_change_outside_a_game_still_restores_the_rails(plugin):
    backend = HiddenLimitBackend()
    start_game(plugin, backend)
    plugin._current_appid = None
    plugin._execute_tdp_command(plugin._capture_tdp_command("global"))
    profiles = Profiles("performance")
    plugin._tdp_profile_watch = PlatformProfileWatch(read=profiles)
    now = run(plugin, 10.0, 10.0, step=0.5)
    backend.writes.clear()
    profiles.value = "low-power"
    run(plugin, now, 10.0, step=0.5)
    assert len(backend.writes) == 2


@pytest.fixture
def legion_cap_writes(plugin, monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    backend = plugin._tdp_backend
    backend.probe_live_max_on_ac = True
    backend.live_max = 15
    backend._levels = {"pl1": 22, "pl2": 18, "pl3": 37}
    plugin._tdp_profiles.set_levels("global", 25, 25, 25)
    original_set_levels = backend.set_levels
    writes = []

    def reject_above_live_max(pl1, pl2, pl3, ac):
        writes.append((pl1, pl2, pl3))
        if pl1 > backend.live_max:
            return TdpResult(
                pl1,
                backend._levels["pl1"],
                False,
                "write not confirmed: fake/pl1!EINVAL; rollback confirmed",
                "live_max_rejected",
            )
        return original_set_levels(pl1, pl2, pl3, ac)

    monkeypatch.setattr(backend, "set_levels", reject_above_live_max)
    return writes


@pytest.mark.parametrize("change", ["generation", "unplug", "shutdown"])
def test_legion_cap_rejection_skips_stale_retry(plugin, monkeypatch, legion_cap_writes, change):
    import main as main_module

    backend = plugin._tdp_backend
    observe = backend.observe

    def observe_during_retry():
        reading = observe()
        if legion_cap_writes:
            monkeypatch.setattr(backend, "observe", observe)
            if change == "generation":
                plugin._advance_tdp_generation()
            elif change == "unplug":
                monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
            else:
                plugin._begin_tdp_shutdown()
        return reading

    monkeypatch.setattr(backend, "observe", observe_during_retry)
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert legion_cap_writes == [(25, 25, 25)]


def test_legion_firmware_cap_rejection_applies_live_max_and_holds(plugin, legion_cap_writes):
    backend = plugin._tdp_backend
    writes = legion_cap_writes

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert not result.ok and result.failure_kind == "live_max_rejected"
    assert (result.requested_w, result.applied_w) == (25, 15)
    assert writes == [(25, 25, 25), (15, 25, 25)]
    assert backend._levels["pl1"] == 15
    assert (plugin._tdp_status, plugin._tdp_reason) == (
        "constrained",
        "power_source_limit",
    )

    for now in (10.0, 10.75, 12.0, 40.0):
        plugin._tdp_guard_tick(now=now)
    assert len(writes) == 2

    backend.live_max = 33
    start = time.monotonic()
    for offset in (100.0, 100.75, 102.0, 130.0):
        plugin._tdp_guard_tick(now=start + offset)
    assert writes[-1] == (25, 25, 25)
    assert backend._levels["pl1"] == 25


def _legion_go_s_capped_on_charger(plugin, monkeypatch, live_max):
    import main as main_module

    sidecar = FakeLowBatteryHoldBackend()
    sidecar.unverified_hold_restore = {"pl1": 15, "pl2": 15, "pl3": 20}
    plugin._low_battery_hold_backend = sidecar
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    backend = plugin._tdp_backend

    def observe():
        levels = backend._levels
        return TdpObservation(
            readable=True,
            surfaces={
                backend.name: {
                    rail: RailReading(levels[rail], 5, live_max[rail])
                    for rail in ("pl1", "pl2", "pl3")
                },
            },
        )

    monkeypatch.setattr(backend, "observe", observe)
    monkeypatch.setattr(backend, "reports_live_max", True, raising=False)
    plugin._tdp_observation = observe()
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._tdp_profiles.set_levels("global", 25, 30, 35)
    backend.set_levels_calls = 0
    return sidecar


def test_legion_go_s_hold_covers_the_firmware_cap_on_the_charger(
    plugin,
    monkeypatch,
):
    sidecar = _legion_go_s_capped_on_charger(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert result.ok is True
    assert sidecar.calls == [{"pl1": 25, "pl2": 30, "pl3": 35}]
    assert plugin._tdp_backend.set_levels_calls == 0


def test_legion_go_s_charger_without_firmware_cap_uses_the_primary_route(
    plugin,
    monkeypatch,
):
    sidecar = _legion_go_s_capped_on_charger(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert sidecar.calls == []
    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_go_s_firmware_cap_hold_stays_off_when_the_setting_is_off(
    plugin,
    monkeypatch,
):
    sidecar = _legion_go_s_capped_on_charger(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )
    plugin._settings["low_battery_tdp_hold"] = False

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual"))

    assert sidecar.calls == []


def _latch_low_battery_hold(plugin, monkeypatch, live_max):
    import main as main_module

    sidecar = _legion_go_s_capped_on_charger(plugin, monkeypatch, live_max)
    monkeypatch.setattr(main_module, "_current_boot_id", lambda: "boot-a")
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    monkeypatch.setattr(
        plugin._battery,
        "read",
        lambda: {"present": True, "percent": 18, "status": "Discharging"},
    )
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=False))
    assert plugin._settings["low_battery_hold_latched_boot"] == "boot-a"
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": True)
    return sidecar


def test_legion_go_s_hold_latched_on_battery_covers_the_cap_on_the_charger(
    plugin,
    monkeypatch,
):
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))

    assert len(sidecar.calls) == 2
    assert plugin._tdp_backend.set_levels_calls == 0


def test_legion_go_s_hold_latched_releases_once_the_firmware_lifts_its_cap(
    plugin,
    monkeypatch,
):
    # The firmware reports its full maxima again within the same boot.
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))

    assert len(sidecar.calls) == 1
    assert sidecar.releases == 1
    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_go_s_hold_latched_without_live_maxima_waits_for_reboot(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )
    monkeypatch.setattr(
        plugin._tdp_backend, "observe", lambda: TdpObservation(readable=False),
    )
    plugin._primary_tdp_live_max_seen = None

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))
    assert len(sidecar.calls) == 2

    monkeypatch.setattr(main_module, "_current_boot_id", lambda: "boot-b")
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))
    assert len(sidecar.calls) == 2
    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_go_s_failed_live_max_read_keeps_the_last_maxima_seen(
    plugin,
    monkeypatch,
):
    import main as main_module

    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )
    monkeypatch.setattr(
        plugin._tdp_backend, "observe", lambda: TdpObservation(readable=False),
    )
    monkeypatch.setattr(main_module, "_current_boot_id", lambda: "boot-b")

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))

    assert len(sidecar.calls) == 2
    assert plugin._tdp_backend.set_levels_calls == 0


def test_legion_go_s_fresh_live_max_read_beats_a_stale_observation(
    plugin,
    monkeypatch,
):
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )
    sidecar.active = False
    sidecar.safety_locked = False
    sidecar.calls.clear()
    backend = plugin._tdp_backend
    plugin._tdp_observation = TdpObservation(
        readable=True,
        surfaces={backend.name: {
            "pl1": RailReading(15, 5, 15),
            "pl2": RailReading(15, 5, 15),
            "pl3": RailReading(20, 5, 20),
        }},
    )

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))

    assert sidecar.calls == []
    assert backend.set_levels_calls == 1


@pytest.mark.parametrize(
    ("hold_enabled", "reports_live_max", "reads"),
    [(True, True, 1), (False, True, 0), (True, False, 0)],
)
def test_live_maxima_are_read_only_when_the_hold_can_use_them(
    plugin, monkeypatch, hold_enabled, reports_live_max, reads,
):
    _legion_go_s_capped_on_charger(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )
    backend = plugin._tdp_backend
    calls = []
    monkeypatch.setattr(backend, "observe", lambda: calls.append(1))
    monkeypatch.setattr(backend, "reports_live_max", reports_live_max, raising=False)
    plugin._settings["low_battery_tdp_hold"] = hold_enabled

    plugin._refresh_primary_tdp_live_max()

    assert len(calls) == reads


def test_legion_go_s_latched_restart_reads_the_firmware_before_holding(
    plugin,
    monkeypatch,
):
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )
    sidecar.active = False
    sidecar.safety_locked = False
    sidecar.calls.clear()
    plugin._primary_tdp_live_max_seen = None
    plugin._tdp_observation = TdpObservation(readable=False)

    plugin._execute_tdp_command(plugin._capture_tdp_command("lifecycle", on_ac=True))

    assert sidecar.calls == []
    assert plugin._tdp_backend.set_levels_calls == 1


def test_legion_go_s_hold_latched_with_partial_maxima_keeps_the_hold(
    plugin,
    monkeypatch,
):
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 15, "pl2": 15, "pl3": 20},
    )
    backend = plugin._tdp_backend
    monkeypatch.setattr(backend, "observe", lambda: TdpObservation(
        readable=True,
        surfaces={backend.name: {
            "pl1": RailReading(15, 5, 40),
            "pl2": RailReading(15, 5, 43),
            "pl3": RailReading(20, 5, None),
        }},
    ))

    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))

    assert len(sidecar.calls) == 2
    assert backend.set_levels_calls == 0


def test_guard_rewrites_the_primary_rails_when_the_hold_releases(
    plugin,
    monkeypatch,
):
    # The release leaves the hold's limits in the SoC while the firmware attributes
    # may already read the target.
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )
    sidecar.active = True
    backend = plugin._tdp_backend
    backend._levels.update({"pl1": 25, "pl2": 30, "pl3": 35})
    _reset_guard_memory(plugin)
    plugin._tdp_observation = backend.observe()

    plugin._tdp_guard_tick(now=500.0)

    assert sidecar.releases == 1
    assert backend.set_levels_calls == 1
    assert plugin._tdp_history[-1]["action"] == "low-battery-hold-released"


def _released_hold_with_primary_in_sync(plugin, monkeypatch):
    sidecar = _latch_low_battery_hold(
        plugin, monkeypatch, {"pl1": 40, "pl2": 43, "pl3": 53},
    )
    sidecar.active = True
    backend = plugin._tdp_backend
    backend._levels.update({"pl1": 25, "pl2": 30, "pl3": 35})
    backend.set_levels_calls = 0
    _reset_guard_memory(plugin)
    plugin._tdp_observation = backend.observe()
    return sidecar, backend


def test_guard_rewrites_after_a_release_tick_that_returned_early(plugin, monkeypatch):
    sidecar, backend = _released_hold_with_primary_in_sync(plugin, monkeypatch)
    download_mode = iter((True, None))
    monkeypatch.setattr(
        plugin, "_hold_for_steam_download_mode",
        lambda command, now: next(download_mode),
    )

    plugin._tdp_guard_tick(now=500.0)
    assert sidecar.releases == 1
    assert backend.set_levels_calls == 0

    plugin._tdp_guard_tick(now=505.0)
    assert backend.set_levels_calls == 1
    assert plugin._tdp_history[-1]["action"] == "low-battery-hold-released"


def test_guard_retries_the_rewrite_when_the_first_one_fails(plugin, monkeypatch):
    sidecar, backend = _released_hold_with_primary_in_sync(plugin, monkeypatch)
    write = backend.set_levels
    outcomes = iter((False, True))

    def flaky_write(pl1, pl2, pl3, ac):
        if next(outcomes):
            return write(pl1, pl2, pl3, ac)
        backend.set_levels_calls += 1
        return TdpResult(pl1, backend._levels["pl1"], False, "write_rejected")

    monkeypatch.setattr(backend, "set_levels", flaky_write)

    plugin._tdp_guard_tick(now=500.0)
    assert sidecar.releases == 1
    assert backend.set_levels_calls == 1

    _reset_guard_memory(plugin)
    plugin._tdp_guard_tick(now=505.0)
    assert backend.set_levels_calls == 2
    assert plugin._tdp_history[-1]["action"] == "low-battery-hold-released"

    _reset_guard_memory(plugin)
    plugin._tdp_guard_tick(now=510.0)
    assert backend.set_levels_calls == 2


def test_guard_rewrites_after_a_command_release_whose_write_failed(plugin, monkeypatch):
    sidecar, backend = _released_hold_with_primary_in_sync(plugin, monkeypatch)
    write = backend.set_levels
    outcomes = iter((False, True))

    def flaky_write(pl1, pl2, pl3, ac):
        if next(outcomes):
            return write(pl1, pl2, pl3, ac)
        backend.set_levels_calls += 1
        return TdpResult(pl1, backend._levels["pl1"], False, "write_rejected")

    monkeypatch.setattr(backend, "set_levels", flaky_write)
    plugin._execute_tdp_command(plugin._capture_tdp_command("manual", on_ac=True))
    assert sidecar.releases == 1
    assert backend.set_levels_calls == 1

    _reset_guard_memory(plugin)
    plugin._tdp_guard_tick(now=500.0)
    assert backend.set_levels_calls == 2
    assert plugin._tdp_history[-1]["action"] == "low-battery-hold-released"


def test_guard_rewrites_the_level_once_after_armada_powerd_restarts(plugin):
    plugin._tdp_profiles.set_pl1("global", 15)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend.set_levels_calls = 0
    restarted = {"pending": True}

    def consume():
        pending, restarted["pending"] = restarted["pending"], False
        return pending

    plugin._fan_ctrl = types.SimpleNamespace(consume_powerd_restart=consume)
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=13.0)
    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_history[-1]["action"] == "powerd-restart-reassert"


@pytest.mark.parametrize("auto_tdp", [False, True])
def test_backend_operation_logs_apply_without_extra_hardware_reads(plugin, monkeypatch, auto_tdp):
    import journal
    events = []
    monkeypatch.setattr(journal, "active", types.SimpleNamespace(
        write=lambda *args, **data: events.append((args, data)),
    ))
    cached = plugin._tdp_observation.as_dict()
    def unexpected_read():
        raise AssertionError("diagnostic hardware probe")
    monkeypatch.setattr(plugin._tdp_backend, "observe", unexpected_read)
    monkeypatch.setattr(plugin._tdp_backend, "read_profile", unexpected_read)
    result = plugin._apply_tdp_targets({"pl1": 20, "pl2": 20, "pl3": 20}, True, auto_tdp)
    assert result.ok
    event = events[-1][1]
    assert event["operation"] == "apply"
    assert event["auto_tdp"] is auto_tdp
    assert event["before_cached"] == cached
    assert event["result"]["applied_w"] == 20
    assert plugin._tdp_backend.set_levels_calls == 1


def test_backend_operation_logs_failed_recovery(plugin, monkeypatch):
    import journal
    events = []
    monkeypatch.setattr(journal, "active", types.SimpleNamespace(
        write=lambda *args, **data: events.append((args, data)),
    ))
    plugin._tdp_backend.safety_locked = True
    plugin._tdp_backend.recover_runtime_transaction = lambda: {"ok": False, "detail": "pending"}
    assert not plugin._recover_tdp_runtime_transaction()
    assert events[-1][0] == ("WARNING", "tdp", "backend_operation")
    assert events[-1][1]["operation"] == "recover"
    assert events[-1][1]["result"]["ok"] is False


def _steam_download_mode_deck(plugin, monkeypatch, fan_service_active=False, handles=None):
    import main
    from tdp.steam_download_mode import SteamDownloadModeHold

    monkeypatch.setattr(main, "_monotonic", lambda: 10.5)
    monkeypatch.setattr(main, "find_session", lambda: None)
    monkeypatch.setattr(main, "download_mode_handles", lambda session: handles)
    monkeypatch.setattr(main, "jupiter_fan_control_active", lambda: fan_service_active)
    plugin._tdp_backend.name = "steamdeck-hwmon"
    plugin._steam_download_hold = SteamDownloadModeHold(6)
    plugin._tdp_profiles.set_pl1("global", 15)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    plugin._tdp_backend.set_levels_calls = 0


def _steam_enters_download_mode(plugin):
    plugin._tdp_backend._levels.update(pl1=6, pl2=6, pl3=6)


def test_guard_leaves_steam_download_mode_tdp_alone(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch)
    _steam_enters_download_mode(plugin)

    for tick in range(6):
        plugin._tdp_guard_tick(now=10.0 + tick)

    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_reason == "steam_download_mode"
    assert plugin._tdp_diagnostics()["steam_download_mode"]["active"] is True
    result = plugin._execute_tdp_command(plugin._capture_tdp_command("reapply"))
    assert not result.ok
    assert plugin._tdp_reason == "steam_download_mode"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_guard_resumes_once_steam_restores_the_limit(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch)
    _steam_enters_download_mode(plugin)
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_backend._levels.update(pl1=15, pl2=15, pl3=15)
    plugin._tdp_guard_tick(now=40.0)

    assert not plugin._steam_download_hold.active
    assert plugin._tdp_write_authorized()
    assert plugin._steam_download_hold.diagnostics()["last"]["held_s"] == 30.0
    assert plugin._steam_download_hold.diagnostics()["last"]["why"] == "rails_changed"


def test_user_tdp_change_wins_over_steam_download_mode(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch)
    _steam_enters_download_mode(plugin)
    plugin._tdp_guard_tick(now=10.0)

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("manual-watts"))

    assert result.ok
    assert not plugin._steam_download_hold.active
    assert plugin._tdp_backend._levels["pl1"] == 15


def test_own_write_at_the_download_limit_never_becomes_a_hold(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch)
    plugin._tdp_profiles.set_pl1("global", 6)
    plugin._execute_tdp_command(plugin._capture_tdp_command("game-change"))
    plugin._tdp_profiles.set_pl1("global", 15)
    _reset_guard_memory(plugin)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert not plugin._steam_download_hold.active
    assert plugin._tdp_backend.set_levels_calls == 1
    assert plugin._tdp_backend._levels["pl1"] == 15


def _ticks_until_reverted(plugin, start=10.0):
    for tick in range(12):
        plugin._tdp_guard_tick(now=start + tick * 0.75)
        if plugin._tdp_backend.set_levels_calls:
            return start + tick * 0.75
    return None


@pytest.mark.parametrize(
    ("fan_service_active", "handles"), [(True, None), (None, None), (False, 0)],
)
def test_unconfirmed_limit_is_written_back_after_a_short_wait(
    plugin, monkeypatch, fan_service_active, handles,
):
    _steam_download_mode_deck(plugin, monkeypatch, fan_service_active, handles)
    _steam_enters_download_mode(plugin)

    reverted_at = _ticks_until_reverted(plugin)

    assert not plugin._steam_download_hold.active
    assert reverted_at is not None and reverted_at >= 15.0
    assert plugin._tdp_backend._levels["pl1"] == 15


def test_handles_win_over_the_fan_service(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch, fan_service_active=True, handles=1)
    _steam_enters_download_mode(plugin)

    assert _ticks_until_reverted(plugin) is None
    assert plugin._steam_download_hold.active


def test_fan_service_stopping_late_still_enters_the_hold(plugin, monkeypatch):
    import main

    _steam_download_mode_deck(plugin, monkeypatch, fan_service_active=True)
    _steam_enters_download_mode(plugin)
    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)
    monkeypatch.setattr(main, "jupiter_fan_control_active", lambda: False)
    plugin._tdp_guard_tick(now=12.0)

    assert plugin._steam_download_hold.active
    assert plugin._tdp_backend.set_levels_calls == 0


def test_our_fan_curve_stopping_the_service_proves_nothing(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch)
    plugin._fan_ctrl = types.SimpleNamespace(owns_jupiter=True)
    _steam_enters_download_mode(plugin)

    assert _ticks_until_reverted(plugin) is not None
    assert not plugin._steam_download_hold.active


def test_leaves_the_hold_when_steam_ends_the_mode_without_restoring(plugin, monkeypatch):
    import main

    _steam_download_mode_deck(plugin, monkeypatch, handles=1)
    _steam_enters_download_mode(plugin)
    plugin._tdp_guard_tick(now=10.0)
    monkeypatch.setattr(main, "download_mode_handles", lambda session: 0)
    plugin._tdp_guard_tick(now=21.0)

    assert not plugin._steam_download_hold.active
    assert plugin._tdp_write_authorized()


def test_other_writers_wait_while_steam_has_not_confirmed(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch, fan_service_active=True)
    _steam_enters_download_mode(plugin)
    plugin._tdp_guard_tick(now=10.0)

    for reason in ("settle-retry", "lifecycle", "reapply"):
        result = plugin._execute_tdp_command(plugin._capture_tdp_command(reason))
        assert not result.ok
    assert plugin._tdp_backend.set_levels_calls == 0
    assert plugin._tdp_backend._levels["pl1"] == 6


def test_writes_before_the_first_guard_tick_respect_steam_download_mode(plugin, monkeypatch):
    _steam_download_mode_deck(plugin, monkeypatch, handles=1)
    _steam_enters_download_mode(plugin)

    result = plugin._execute_tdp_command(plugin._capture_tdp_command("lifecycle"))

    assert not result.ok
    assert plugin._steam_download_hold.active
    assert plugin._tdp_reason == "steam_download_mode"
    assert plugin._tdp_backend.set_levels_calls == 0


def test_no_steam_queries_when_the_plugin_does_not_own_the_tdp(plugin, monkeypatch):
    import main

    _steam_download_mode_deck(plugin, monkeypatch)
    asked = []
    monkeypatch.setattr(main, "download_mode_handles", lambda session: asked.append(1))
    plugin._os_id = "anatase"
    plugin._tdp_external_owner = True
    _steam_enters_download_mode(plugin)

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=12.0)

    assert asked == []
    assert not plugin._steam_download_hold.holding
    assert plugin._tdp_reason == "external_owner"


def test_steam_download_mode_hold_needs_the_deck_backend(plugin, monkeypatch):
    import main
    from tdp.steam_download_mode import SteamDownloadModeHold

    monkeypatch.setattr(main, "jupiter_fan_control_active", lambda: False)
    plugin._steam_download_hold = SteamDownloadModeHold(6)
    plugin._tdp_profiles.set_pl1("global", 15)
    plugin._execute_tdp_command(plugin._capture_tdp_command("initial"))
    _reset_guard_memory(plugin)
    _steam_enters_download_mode(plugin)
    plugin._tdp_backend.set_levels_calls = 0

    plugin._tdp_guard_tick(now=10.0)
    plugin._tdp_guard_tick(now=10.75)

    assert not plugin._steam_download_hold.active
    assert plugin._tdp_backend.set_levels_calls == 1


def test_tdp_state_offers_the_boost_minimums_the_firmware_accepts(plugin, monkeypatch):
    monkeypatch.setattr(
        plugin._tdp_backend,
        "level_limits",
        lambda: {
            "pl1": {"min": 7, "max": 30},
            "pl2": {"min": 7, "max": 36},
            "pl3": {"min": 7, "max": 42},
        },
    )

    limits = asyncio.run(plugin._read_tdp_state())["level_limits"]

    assert limits["pl2"]["min"] == limits["pl3"]["min"] == 15
    assert limits["pl1"]["min"] == 7


@pytest.fixture
def x20_plugin(plugin, tmp_path, monkeypatch):
    """RC74XA with BIOS 303, where only the asus-wmi profile caps the power."""
    import test_tdp_xbox_ally_x_kernel_pending as x20

    root = str(tmp_path / "x20")
    monkeypatch.setattr("tdp.profile_bands.time.sleep", lambda _s: None)
    x20._rc74xa(root)
    (tmp_path / "x20/sys/class/dmi/id/bios_version").write_text("RC74XA.303")
    x20._mk_legacy(root)
    x20._mk_armoury_with_limits(root)
    plugin._tdp_backend = x20._select(root)
    plugin._tdp_profiles.set_pl1("global", 25)
    return plugin, lambda profile: x20._mk_asus_wmi_profile(root, profile), x20._read


def test_watts_in_place_without_their_profile_are_written_until_it_is(x20_plugin):
    plugin, profile_driver, read = x20_plugin
    for rail, path in plugin._tdp_backend._legacy.items():
        with open(path, "w") as handle:
            handle.write("25")
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        with open(plugin._tdp_backend._attr(attr), "w") as handle:
            handle.write("25")
    assert not plugin._execute_tdp_command(plugin._capture_tdp_command("user")).ok
    run(plugin, 10.0, 8.0)
    assert plugin._tdp_status != "in_sync"

    path = profile_driver("balanced")
    run(plugin, time.monotonic() + 1000.0, 10.0)
    assert read(path) == "performance" and plugin._tdp_status == "in_sync"


def test_watts_the_firmware_ignores_are_not_shown_as_applied(x20_plugin):
    plugin, profile_driver, _read = x20_plugin
    profile_driver("balanced")
    plugin._tdp_profiles.set_pl1("global", 7)
    assert plugin._execute_tdp_command(plugin._capture_tdp_command("user")).ok
    observation = plugin._tdp_backend.observe()
    assert plugin._hud_v2_sensors({"tdp"})["tdp"] is None
    state = plugin._tdp_state(observation)
    assert state["applied_w"] is None and state["ownership"]["applied"]["pl1"] is None
    assert asyncio.run(plugin.get_power_draw())["applied"] is None
