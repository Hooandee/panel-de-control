import asyncio
import dataclasses
import importlib
import os
import sys
import threading
import types

import pytest

from power.reader import PowerReader
from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult

_FAKE_POWER = {"watts": 13.1, "gpu_busy": 49}


def _device_with_experimental_tdp_unlock():
    from device_profiles import DEVICE_TABLE

    device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    return dataclasses.replace(device, experimental_tdp_max_ac=55)


class FakeBackend:
    supported = True
    supports_levels = True
    name = "fake"

    def __init__(self):
        self._applied = None
        self._levels = None
        self.live_max = 60
        self.set_levels_calls = 0

    def get_limits(self):
        return TdpLimits(min_w=5, default_w=15, max_w=20, max_ac_w=60)

    def level_limits(self):
        return {"pl1": {"min": 5, "max": 60},
                "pl2": {"min": 5, "max": 40},
                "pl3": {"min": 5, "max": 50}}

    def set_tdp(self, watts, ac):
        self._applied = watts
        return TdpResult(watts, watts, True, "")

    def set_levels(self, pl1, pl2, pl3, ac):
        self.set_levels_calls += 1
        self._applied = min(pl1, self.live_max)
        self._levels = (self._applied, pl2, pl3)
        return TdpResult(pl1, self._applied, True, "")

    def read_applied(self):
        return self._applied

    def observe(self):
        if self._applied is None:
            return TdpObservation(
                readable=True,
                surfaces={
                    self.name: {
                        "pl1": RailReading(None, 5, self.live_max),
                        "pl2": RailReading(None, 5, 40),
                        "pl3": RailReading(None, 5, 50),
                    },
                },
            )
        pl2 = self._levels[1] if self._levels else self._applied
        pl3 = self._levels[2] if self._levels else self._applied
        return TdpObservation(
            readable=True,
            surfaces={
                self.name: {
                    "pl1": RailReading(
                        self._applied,
                        5,
                        self.live_max,
                    ),
                    "pl2": RailReading(pl2, 5, 40),
                    "pl3": RailReading(pl3, 5, 50),
                },
            },
        )

    _profile = "custom"

    def profile_choices(self):
        return ["low-power", "balanced", "performance", "custom"]

    def read_profile(self):
        return self._profile

    def set_profile(self, mode):
        if mode in self.profile_choices():
            self._profile = mode
            return True
        return False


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
    import lifecycle
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)
    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)
    return main.Plugin


def _use_gpd_win_mini(monkeypatch):
    import main as main_module
    from device_profiles import DEVICE_TABLE

    device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    monkeypatch.setattr(main_module.device_registry, "detect", lambda *_a, **_k: device)
    monkeypatch.setattr(
        FakeBackend,
        "get_limits",
        lambda _self: TdpLimits(20, 20, 35, 35),
    )
    monkeypatch.setattr(FakeBackend, "level_limits", lambda _self: {})
    return main_module


def test_get_tdp_state_shape(Plugin):
    st = asyncio.run(Plugin().get_tdp_state())
    assert st["supported"] is True and st["backend"] == "fake"
    assert st["limits"] == {"min": 5, "default": 15, "max": 20, "max_ac": 60}
    assert st["overclock"] == {
        "detected": False,
        "max_w": None,
        "source": None,
        "status": "unsupported",
        "reason": None,
    }
    assert st["request_min"] == 3
    assert "on_ac" in st and "watts" in st and "applied_w" in st
    assert "global_watts" in st and isinstance(st["global_watts"], int)
    assert st["requested_levels"] == {"pl1": 10, "pl2": 10, "pl3": 10}
    assert st["global_requested_levels"] == {"pl1": 10, "pl2": 10, "pl3": 10}
    # Presets fall back to the rail limits when the profile carries none, clamped
    # to [min, max_ac].
    assert st["presets"] == {"quiet": 5, "balanced": 15, "turbo": 20, "turbo_ac": 60}


def test_tdp_state_exposes_requested_target_and_applied(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend.live_max = 15
    asyncio.run(p.set_tdp_watts(25, "global"))
    st = asyncio.run(p.get_tdp_state())
    own = st["ownership"]
    assert own["requested"]["pl1"] == 25
    assert own["target"]["pl1"] == 15
    assert own["applied"]["pl1"] == 15
    assert own["status"] == "constrained"
    assert own["reason"] == "live_max"


def test_tdp_state_surfaces_are_structured(Plugin):
    p = Plugin()
    st = asyncio.run(p.get_tdp_state())
    assert isinstance(st["ownership"]["surfaces"], dict)
    assert "external_change" not in st


def test_set_tdp_watts_global_clamps_persists_applies(Plugin):
    p = Plugin()
    res = asyncio.run(p.set_tdp_watts(99, "global"))
    assert res["ok"] is True and res["applied_w"] == 60  # clamped to max_ac_w on charger
    st = asyncio.run(p.get_tdp_state())
    assert st["watts"] == 60
    # survives reload (persisted)
    assert asyncio.run(Plugin().get_tdp_state())["watts"] == 60


def test_manual_request_below_hardware_min_is_preserved_and_constrained(Plugin):
    p = Plugin()

    result = asyncio.run(p.set_tdp_watts(3, "global"))
    state = asyncio.run(p.get_tdp_state())

    assert result == {"requested_w": 3, "applied_w": 5, "ok": True, "detail": ""}
    assert state["global_watts"] == 3
    assert state["global_requested_levels"] == {"pl1": 3, "pl2": 3, "pl3": 3}
    assert state["global_levels"] == {"pl1": 5, "pl2": 5, "pl3": 5}
    assert state["ownership"]["requested"]["pl1"] == 3
    assert state["ownership"]["target"]["pl1"] == 5
    assert state["ownership"]["applied"]["pl1"] == 5
    assert state["ownership"]["status"] == "constrained"


def test_gpd_win_mini_keeps_a_low_request_below_the_firmware_floor(
    Plugin,
    monkeypatch,
):
    _use_gpd_win_mini(monkeypatch)
    p = Plugin()

    result = asyncio.run(p.set_tdp_watts(3, "global"))
    state = asyncio.run(p.get_tdp_state())

    assert result["requested_w"] == 3
    assert state["request_min"] == 3
    assert state["limits"]["min"] == 20
    assert state["global_watts"] == 3


def test_gpd_win_mini_keeps_a_persisted_low_request(Plugin, monkeypatch):
    legacy = Plugin()
    asyncio.run(legacy.set_tdp_watts(3, "global"))
    _use_gpd_win_mini(monkeypatch)

    migrated = Plugin()
    state = asyncio.run(migrated.get_tdp_state())

    assert state["global_watts"] == 3
    assert migrated._tdp_profiles.effective(None)["pl1"] == 3


def test_gpd_win_mini_keeps_durable_limits_when_backend_is_unavailable(
    Plugin,
    monkeypatch,
):
    from tdp.backend import NullBackend

    legacy = Plugin()
    legacy._init()
    legacy._tdp_profiles.set_levels("global", 35, 35, 35)
    legacy._tdp_profiles.set_levels("game", 3, 3, 3, appid="low")
    main_module = _use_gpd_win_mini(monkeypatch)
    monkeypatch.setattr(
        main_module.tdp_factory,
        "select_backend",
        lambda *_a, **_k: NullBackend("temporarily unavailable"),
    )

    migrated = Plugin()
    migrated._init()

    assert migrated._profile_storage_limits() == TdpLimits(20, 20, 35, 40)
    assert migrated._tdp_profiles.effective(None)["pl1"] == 35
    assert migrated._tdp_profiles.game_profile("low")["pl1"] == 3


def test_stored_request_above_the_manual_ceiling_retries_after_write_failure(
    Plugin,
    monkeypatch,
):
    import scoped_store

    legacy = Plugin()
    legacy._init()
    legacy._tdp_profiles.set_levels("global", 55, 55, 55)
    main_module = _use_gpd_win_mini(monkeypatch)
    original_save = scoped_store.atomic_json_save
    blocked = True
    clock = [0.0]

    monkeypatch.setattr(main_module, "_monotonic", lambda: clock[0])

    def flaky_save(path, data):
        if blocked and path.endswith("tdp_profiles.json"):
            raise OSError("disk unavailable")
        return original_save(path, data)

    monkeypatch.setattr(scoped_store, "atomic_json_save", flaky_save)
    migrated = Plugin()
    migrated._init()
    assert migrated._tdp_profiles.effective(None)["pl1"] == 40

    blocked = False
    clock[0] += main_module._TDP_STORAGE_MIGRATION_RETRY_S
    asyncio.run(migrated.get_tdp_state())

    reloaded = Plugin()
    reloaded._init()
    assert reloaded._tdp_profiles.effective(None)["pl1"] == 40


def test_manual_request_below_policy_floor_is_normalized_to_three(Plugin):
    p = Plugin()

    result = asyncio.run(p.set_tdp_watts(1, "global"))

    assert result["requested_w"] == 3
    assert asyncio.run(p.get_tdp_state())["global_watts"] == 3


def test_manual_request_below_hardware_min_survives_reload(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(3, "global"))

    reloaded = Plugin()

    assert asyncio.run(reloaded.get_tdp_state())["global_watts"] == 3


def test_per_game_profile_overrides_global(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(20, "global"))
    asyncio.run(p.create_game_profile("42"))
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_tdp_watts(10, "game", "42"))
    st = asyncio.run(p.get_tdp_state())
    assert st["watts"] == 10
    assert st["global_watts"] == 20
    asyncio.run(p.set_current_game(None))
    assert asyncio.run(p.get_tdp_state())["watts"] == 20


def test_follow_global_toggle_applies_and_keeps_own(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(20, "global"))
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_tdp_watts(10, "game", "42"))   # game's own value
    assert asyncio.run(p.get_tdp_state())["watts"] == 10
    st = asyncio.run(p.set_tdp_follow_global(True, "42"))  # follow global
    assert st["follows_global"] is True and st["watts"] == 20
    st = asyncio.run(p.set_tdp_follow_global(False, "42"))  # back to own, restored
    assert st["follows_global"] is False and st["watts"] == 10


def test_follow_own_on_game_without_profile_seeds_from_global(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(18, "global"))
    asyncio.run(p.set_current_game("99"))            # no own profile yet
    st = asyncio.run(p.set_tdp_follow_global(False, "99"))  # "use own" seeds from global
    assert st["follows_global"] is False
    assert st["has_game_profile"] is True
    assert st["watts"] == 18


def test_set_tdp_watts_game_without_appid_falls_back_to_global(Plugin):
    p = Plugin()
    res = asyncio.run(p.set_tdp_watts(20, "game", None))  # appid missing
    assert res["ok"] is True  # did not raise
    assert asyncio.run(p.get_tdp_state())["global_watts"] == 20


def test_set_tdp_watts_unknown_scope_does_not_raise(Plugin):
    res = asyncio.run(Plugin().set_tdp_watts(15, "bogus"))
    assert res["ok"] is False and "unknown scope" in res["detail"]


def _force_legion(monkeypatch):
    import device_registry
    from device_profiles import DEVICE_TABLE
    legion = next(d for d in DEVICE_TABLE if d.key == "legion_go")
    monkeypatch.setattr(device_registry, "detect", lambda *a, **k: legion)


def test_firmware_modes_exposed_only_on_capable_device(Plugin, monkeypatch):
    _force_legion(monkeypatch)
    st = asyncio.run(Plugin().get_tdp_state())
    assert st["firmware_modes"] == ["low-power", "balanced", "performance", "custom"]
    assert st["firmware_mode"] == "custom"  # default: our TDP owns the rails


def test_firmware_modes_absent_on_normal_device(Plugin):
    st = asyncio.run(Plugin().get_tdp_state())  # generic detected device
    assert st["firmware_modes"] == []
    assert st["firmware_mode"] == "custom"


def test_set_firmware_mode_selects_and_persists(Plugin, monkeypatch):
    _force_legion(monkeypatch)
    p = Plugin()
    st = asyncio.run(p.set_tdp_firmware_mode("performance"))
    assert st["firmware_mode"] == "performance"
    # persists across reload (device-global setting) and is re-asserted on startup
    _force_legion(monkeypatch)
    assert asyncio.run(Plugin().get_tdp_state())["firmware_mode"] == "performance"


def test_moving_slider_leaves_firmware_mode(Plugin, monkeypatch):
    _force_legion(monkeypatch)
    p = Plugin()
    asyncio.run(p.set_tdp_firmware_mode("low-power"))
    asyncio.run(p.set_tdp_watts(15, "global"))
    assert asyncio.run(p.get_tdp_state())["firmware_mode"] == "custom"


def test_set_firmware_mode_rejects_unknown(Plugin, monkeypatch):
    _force_legion(monkeypatch)
    p = Plugin()
    st = asyncio.run(p.set_tdp_firmware_mode("turbo"))
    assert st["firmware_mode"] == "custom"  # unchanged


def test_state_exposes_advanced_fields(Plugin):
    st = asyncio.run(Plugin().get_tdp_state())
    assert st["supports_advanced"] is True
    assert st["level_limits"]["pl2"] == {"min": 5, "max": 40}  # uncapped (active_max=60 > 40)
    assert st["boost_mode"] == "estable"  # fresh profile is flat by default
    assert set(st["levels"]) == {"pl1", "pl2", "pl3"}
    assert "global_levels" in st and "global_boost_mode" in st


def test_set_tdp_levels_goes_manual_and_clamps(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(20, "global"))      # pl1 = 20, still estable
    res = asyncio.run(p.set_tdp_levels(8, 4, "global"))  # SPPT +8, FPPT +4
    assert res["ok"] is True
    st = asyncio.run(p.get_tdp_state())
    assert st["boost_mode"] == "custom"
    assert st["levels"]["pl2"] == 28 and st["levels"]["pl3"] == 32


def test_set_tdp_levels_clamps_to_rail_max(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(20, "global"))
    asyncio.run(p.set_tdp_levels(40, 40, "global"))  # 20+40=60 -> pl2 clamps to 40
    st = asyncio.run(p.get_tdp_state())
    # pl3: 20+40+40=100 -> clamped to rail max 50
    assert st["levels"]["pl2"] == 40 and st["levels"]["pl3"] == 50


def test_set_tdp_boost_mode_switches(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(20, "global"))
    asyncio.run(p.set_tdp_levels(8, 4, "global"))
    assert asyncio.run(p.get_tdp_state())["boost_mode"] == "custom"
    # back to flat: rails collapse to PL1
    st = asyncio.run(p.set_tdp_boost_mode("estable", "global"))
    assert st["boost_mode"] == "estable"
    assert st["levels"]["pl2"] == 20 and st["levels"]["pl3"] == 20
    # auto: managed headroom
    st = asyncio.run(p.set_tdp_boost_mode("auto", "global"))
    assert st["boost_mode"] == "auto" and st["levels"]["pl2"] == 24  # round(20*1.2)


def test_set_tdp_watts_preserves_custom_margins(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(17, "global"))
    asyncio.run(p.set_tdp_levels(8, 4, "global"))   # custom: pl2=25, pl3=29
    asyncio.run(p.set_tdp_watts(22, "global"))      # raise pl1, keep margins
    st = asyncio.run(p.get_tdp_state())
    assert st["boost_mode"] == "custom"
    assert st["levels"]["pl2"] == 30 and st["levels"]["pl3"] == 34


def test_set_tdp_levels_unknown_scope_does_not_raise(Plugin):
    res = asyncio.run(Plugin().set_tdp_levels(8, 4, "bogus"))
    assert res["ok"] is False and "unknown scope" in res["detail"]


def test_set_tdp_boost_mode_unknown_scope_is_noop_state(Plugin):
    # Invalid scope is a no-op but must still return a valid TdpState (the frontend
    # applies the result via setTdp), not an error dict that would corrupt the UI.
    st = asyncio.run(Plugin().set_tdp_boost_mode("estable", "bogus"))
    assert "supported" in st and "levels" in st and "limits" in st


def test_battery_ceiling_caps_pl1_not_boost_rails(Plugin, monkeypatch):
    import main as main_module
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": False)
    p = Plugin()
    res = asyncio.run(p.set_tdp_watts(99, "global"))
    assert res["applied_w"] == 20  # PL1 clamped to battery max, not charger 60
    st = asyncio.run(p.get_tdp_state())
    assert st["on_ac"] is False
    assert st["watts"] == 20
    assert st["level_limits"]["pl1"]["max"] == 20  # PL1 (sustained) capped to battery
    # Boost rails keep their firmware max so the additive SPPT/FPPT offsets are still
    # movable above PL1 (the bug: at PL1=max they collapsed to a 0-width range).
    assert st["level_limits"]["pl2"]["max"] == 40
    assert st["level_limits"]["pl3"]["max"] == 50


def test_battery_state_caps_requested_rails_to_their_current_bounds(Plugin, monkeypatch):
    import main as main_module

    on_ac = True
    monkeypatch.setattr(main_module, "read_on_ac", lambda root="/": on_ac)
    p = Plugin()
    asyncio.run(p.set_tdp_watts(60, "global"))
    asyncio.run(p.set_tdp_levels(25, 25, "global"))

    on_ac = False
    state = asyncio.run(p.get_tdp_state())

    assert state["global_watts"] == 20
    assert state["global_requested_levels"] == {
        "pl1": 20,
        "pl2": 40,
        "pl3": 50,
    }


# --- auto-TDP RPC tests -------------------------------------------------------

@pytest.fixture
def PluginWithPower(Plugin, monkeypatch):
    """Plugin fixture with a deterministic fake PowerReader."""
    import main as main_module
    fake_pr = types.SimpleNamespace(read=lambda: dict(_FAKE_POWER))
    # Patch _init so it installs our fake reader, then call _init normally.
    original_init = main_module.Plugin._init

    def patched_init(self):
        original_init(self)
        self._power_reader = fake_pr

    monkeypatch.setattr(main_module.Plugin, "_init", patched_init)
    return main_module.Plugin


def test_get_power_draw_has_all_keys(PluginWithPower):
    p = PluginWithPower()
    r = asyncio.run(p.get_power_draw())
    assert set(r.keys()) == {"watts", "gpu_busy", "auto_tdp", "setpoint", "applied",
                             "on_ac", "ownership", "auto"}
    assert r["ownership"] == asyncio.run(p.get_tdp_state())["ownership"]
    assert r["auto"]["state"] == "paused"


def test_get_power_draw_values(PluginWithPower):
    p = PluginWithPower()
    r = asyncio.run(p.get_power_draw())
    assert r["watts"] == 13.1
    assert r["gpu_busy"] == 49
    assert r["auto_tdp"] is False  # default off
    assert isinstance(r["setpoint"], int)  # effective clamped pl1
    assert r["applied"] is None or isinstance(r["applied"], int)  # live firmware PL1


def test_set_auto_tdp_true_returns_correct_shape(PluginWithPower):
    p = PluginWithPower()
    res = asyncio.run(p.set_auto_tdp(True))
    assert res == {"auto_tdp": True}


def test_set_auto_tdp_false_returns_correct_shape(PluginWithPower):
    p = PluginWithPower()
    asyncio.run(p.set_auto_tdp(True))
    res = asyncio.run(p.set_auto_tdp(False))
    assert res == {"auto_tdp": False}


def test_set_auto_tdp_persists_across_rpc_calls(PluginWithPower):
    p = PluginWithPower()
    asyncio.run(p.set_auto_tdp(True))
    r = asyncio.run(p.get_power_draw())
    assert r["auto_tdp"] is True


def test_get_power_draw_auto_tdp_false_by_default(PluginWithPower):
    p = PluginWithPower()
    r = asyncio.run(p.get_power_draw())
    assert r["auto_tdp"] is False


# --- telemetry RPC tests -------------------------------------------------------

def test_get_telemetry_no_game_returns_empty_shape(Plugin):
    p = Plugin()
    r = asyncio.run(p.get_telemetry())
    assert set(r.keys()) == {"samples_n", "by_pl1", "recent"}
    assert r["samples_n"] == 0
    assert r["by_pl1"] == {}
    assert r["recent"] == []


def test_get_telemetry_with_explicit_appid_unknown_returns_empty(Plugin):
    p = Plugin()
    r = asyncio.run(p.get_telemetry(appid="99999"))
    assert r["samples_n"] == 0


def test_collect_sample_returns_none_without_game(Plugin):
    p = Plugin()
    p._init()
    assert p._collect_sample() is None


def test_collect_sample_returns_tuple_with_game(Plugin, monkeypatch):
    import main as main_module
    import types

    fake_pr = types.SimpleNamespace(read=lambda: {"watts": 11.0, "gpu_busy": 60})
    fake_fan = types.SimpleNamespace(read=lambda: {
        "supported": True,
        "fans": [{"label": "cpu_fan", "rpm": 1800, "percent": 50}],
        "temps": [
            {"label": "CPU", "celsius": 52.0},
            {"label": "GPU", "celsius": 48.0},
        ],
    })

    original_init = main_module.Plugin._init

    def patched_init(self):
        original_init(self)
        self._power_reader = fake_pr
        self._fan_reader = fake_fan

    monkeypatch.setattr(main_module.Plugin, "_init", patched_init)

    p = main_module.Plugin()
    p._init()
    p._current_appid = "42"
    result = p._collect_sample()
    assert result is not None
    appid, sample = result
    assert appid == "42"
    assert sample["pl1"] is not None
    assert sample["watts"] == 11.0
    assert sample["gpu_busy"] == 60
    assert sample["temp_cpu"] == pytest.approx(52.0)
    assert sample["temp_gpu"] == pytest.approx(48.0)
    assert sample["fan_rpm"] == 1800


def test_collect_sample_uses_live_auto_tdp_without_mutating_saved_profile(
    Plugin, monkeypatch
):
    import main as main_module
    import types

    fake_pr = types.SimpleNamespace(read=lambda: {"watts": 12.0, "gpu_busy": 70})
    fake_fan = types.SimpleNamespace(read=lambda: {"fans": [], "temps": []})
    original_init = main_module.Plugin._init

    def patched_init(self):
        original_init(self)
        self._power_reader = fake_pr
        self._fan_reader = fake_fan

    monkeypatch.setattr(main_module.Plugin, "_init", patched_init)

    p = main_module.Plugin()
    p._init()
    p._current_appid = "42"
    p._tdp_profiles.set_pl1("game", 20, appid="42")
    p._tdp_profiles.set_auto_tdp("game", True, appid="42")
    p._ensure_auto_session(on_ac=True)
    p._auto_controller.setpoint = 14
    p._auto_setpoint = 14

    _, sample = p._collect_sample()

    assert sample["pl1"] == 14
    assert p._tdp_profiles.effective("42")["pl1"] == 20


def test_collect_sample_discards_game_switch_during_sensor_io(Plugin):
    p = Plugin()
    p._init()
    p._current_appid = "42"
    started = threading.Event()
    release = threading.Event()

    def blocked_power_read():
        started.set()
        release.wait(timeout=2)
        return {"watts": 12.0, "gpu_busy": 70}

    p._power_reader.read = blocked_power_read
    result = []
    thread = threading.Thread(target=lambda: result.append(p._collect_sample()))
    thread.start()
    assert started.wait(timeout=1)
    p._current_appid = "99"
    release.set()
    thread.join(timeout=2)

    assert result == [None]


def test_collect_sample_discards_auto_setpoint_change_during_sensor_io(Plugin):
    p = Plugin()
    p._init()
    p._current_appid = "42"
    p._tdp_profiles.set_auto_tdp("game", True, appid="42")
    p._ensure_auto_session(on_ac=True)
    p._auto_setpoint = 16
    started = threading.Event()
    release = threading.Event()

    def blocked_power_read():
        started.set()
        release.wait(timeout=2)
        return {"watts": 18.0, "gpu_busy": 70}

    p._power_reader.read = blocked_power_read
    result = []
    thread = threading.Thread(target=lambda: result.append(p._collect_sample()))
    thread.start()
    assert started.wait(timeout=1)
    p._auto_setpoint = 18
    release.set()
    thread.join(timeout=2)

    assert result == [None]


def test_collect_sample_skips_auto_focus_floor(Plugin):
    p = Plugin()
    p._init()
    p._current_appid = "42"
    p._tdp_profiles.set_auto_tdp("game", True, appid="42")
    p._ensure_auto_session(on_ac=True)
    p._auto_focus_hold_active = True

    assert p._collect_sample() is None


def test_get_telemetry_aggregates_after_collect(Plugin, monkeypatch):
    import main as main_module
    import types

    fake_pr = types.SimpleNamespace(read=lambda: {"watts": 13.0, "gpu_busy": 75})
    fake_fan = types.SimpleNamespace(read=lambda: {
        "supported": True,
        "fans": [{"label": "cpu_fan", "rpm": 2000, "percent": 60}],
        "temps": [
            {"label": "CPU", "celsius": 55.0},
            {"label": "GPU", "celsius": 50.0},
        ],
    })

    original_init = main_module.Plugin._init

    def patched_init(self):
        original_init(self)
        self._power_reader = fake_pr
        self._fan_reader = fake_fan

    monkeypatch.setattr(main_module.Plugin, "_init", patched_init)

    p = main_module.Plugin()
    p._init()
    p._current_appid = "42"
    # Manually collect a sample into the store (bypasses asyncio)
    result = p._collect_sample()
    assert result is not None
    appid, sample = result
    p._telemetry.add_sample(appid, sample, dt=5.0)

    agg = asyncio.run(p.get_telemetry())
    assert agg["samples_n"] == 1
    assert len(agg["recent"]) == 1


def test_get_state_never_adopts_external_tdp(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(15, "global"))
    p._tdp_backend._applied = 30
    asyncio.run(p.get_tdp_state())
    asyncio.run(p.get_tdp_state())
    assert p._tdp_profiles.effective(None)["pl1"] == 15


def test_opening_qam_state_never_writes_hardware(Plugin):
    p = Plugin()
    asyncio.run(p.set_tdp_watts(15, "global"))
    p._tdp_backend.set_levels_calls = 0
    asyncio.run(p.get_tdp_state())
    asyncio.run(p.get_tdp_state())
    assert p._tdp_backend.set_levels_calls == 0


def test_cooler_boost_raises_ceiling_on_win5(Plugin):
    from device_registry import detect
    p = Plugin()
    p._init()
    p._device = detect(product_name="G1618-05")  # gpd_win5, cooler_max=75
    p._tdp_backend.get_limits = lambda: TdpLimits(5, 25, 55, 55)
    p._tdp_backend.level_limits = lambda: {
        "pl1": {"min": 5, "max": 75},
        "pl2": {"min": 5, "max": 75},
        "pl3": {"min": 5, "max": 75},
    }
    p._tdp_backend.cap_boost_to_active = True

    assert p._safe_limits().max_w == 55 and p._safe_limits().max_ac_w == 55
    assert asyncio.run(p.get_tdp_state())["level_limits"] == {
        "pl1": {"min": 5, "max": 55},
        "pl2": {"min": 5, "max": 55},
        "pl3": {"min": 5, "max": 55},
    }
    asyncio.run(p.set_cooler_boost(True))
    assert p._safe_limits().max_w == 75 and p._safe_limits().max_ac_w == 75  # cooler on
    assert asyncio.run(p.get_tdp_state())["level_limits"] == {
        "pl1": {"min": 5, "max": 75},
        "pl2": {"min": 5, "max": 75},
        "pl3": {"min": 5, "max": 75},
    }
    asyncio.run(p.set_cooler_boost(False))
    assert p._safe_limits().max_w == 55


def test_cooler_boost_ignored_when_device_has_no_cooler(Plugin):
    p = Plugin()
    p._init()  # detected device is generic → cooler_max None
    asyncio.run(p.set_cooler_boost(True))
    assert p._limits().max_w == 20  # unchanged


def test_gpd_win_mini_does_not_offer_unvalidated_experimental_ceiling(Plugin):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._tdp_backend.get_limits = lambda: TdpLimits(20, 20, 35, 35)

    assert p._safe_limits() == TdpLimits(20, 20, 35, 35)
    assert asyncio.run(p.get_experimental_tdp_unlock()) is False

    result = asyncio.run(p.set_experimental_tdp_unlock(True))

    assert result == {"enabled": False, "ok": True, "detail": "unchanged"}
    assert p._safe_limits() == TdpLimits(20, 20, 35, 35)


def test_retired_gpd_unlock_is_not_forgotten_while_control_is_disabled(Plugin):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result == {
        "enabled": True,
        "ok": False,
        "detail": "TDP control disabled",
    }
    assert p._settings["experimental_tdp_unlock"] is True


def test_retired_gpd_unlock_is_cleared_only_after_safe_reapply(Plugin, monkeypatch):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    saves = []
    monkeypatch.setattr(p, "_save", lambda: saves.append(True))

    async def apply_safe(*_args, **_kwargs):
        return TdpResult(35, 35, True, "confirmed")

    monkeypatch.setattr(p, "_apply_tdp_now", apply_safe)

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result == {"enabled": False, "ok": True, "detail": "confirmed"}
    assert p._settings["experimental_tdp_unlock"] is False
    assert saves == [True]


def test_retired_gpd_unlock_survives_unconfirmed_safe_reapply(Plugin, monkeypatch):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True

    async def apply_unconfirmed(*_args, **_kwargs):
        return TdpResult(35, None, True, "applied (limit readback unavailable)")

    monkeypatch.setattr(p, "_apply_tdp_now", apply_unconfirmed)

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result["enabled"] is True
    assert result["ok"] is False
    assert "safe ceiling unconfirmed" in result["detail"]
    assert p._settings["experimental_tdp_unlock"] is True


def test_enabling_control_retires_gpd_unlock_after_safe_reapply(Plugin, monkeypatch):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    async def probe(*_args, **_kwargs):
        return True

    async def apply_safe(*_args, **_kwargs):
        return TdpResult(35, 35, True, "confirmed")

    monkeypatch.setattr(p, "_probe_tdp_backend", probe)
    monkeypatch.setattr(p, "_apply_tdp_now", apply_safe)

    assert asyncio.run(p.set_tdp_control_enabled(True)) is True
    assert p._settings["experimental_tdp_unlock"] is False


def test_enabling_control_rolls_back_when_gpd_reclamp_is_unconfirmed(
    Plugin,
    monkeypatch,
):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    async def probe(*_args, **_kwargs):
        return True

    async def apply_unconfirmed(*_args, **_kwargs):
        return TdpResult(35, None, True, "applied (limit readback unavailable)")

    monkeypatch.setattr(p, "_probe_tdp_backend", probe)
    monkeypatch.setattr(p, "_apply_tdp_now", apply_unconfirmed)
    monkeypatch.setattr(p, "_restore_power_handoff", lambda: True)

    assert asyncio.run(p.set_tdp_control_enabled(True)) is False
    assert p._settings["tdp_control_enabled"] is False
    assert p._settings["experimental_tdp_unlock"] is True


def test_ui_power_activation_uses_guarded_gpd_reclamp(Plugin, monkeypatch):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    async def probe(*_args, **_kwargs):
        return True

    async def apply_unconfirmed(*_args, **_kwargs):
        return TdpResult(35, None, True, "applied (limit readback unavailable)")

    monkeypatch.setattr(p, "_probe_tdp_backend", probe)
    monkeypatch.setattr(p, "_apply_tdp_now", apply_unconfirmed)
    monkeypatch.setattr(p, "_restore_power_handoff", lambda: True)

    state = asyncio.run(p.set_ui_module("power", False))

    assert "power" in state["disabled"]
    assert p._settings["tdp_control_enabled"] is False
    assert p._settings["experimental_tdp_unlock"] is True


def test_ui_power_activation_stays_off_when_gpd_backend_is_not_ready(
    Plugin,
    monkeypatch,
):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    async def probe(*_args, **_kwargs):
        return False

    monkeypatch.setattr(p, "_probe_tdp_backend", probe)
    monkeypatch.setattr(p, "_restore_power_handoff", lambda: True)

    state = asyncio.run(p.set_ui_module("power", False))

    assert "power" in state["disabled"]
    assert p._settings["tdp_control_enabled"] is False
    assert p._settings["experimental_tdp_unlock"] is True


def test_backend_without_auto_tdp_rejects_but_keeps_stored_auto(PluginWithPower):
    p = PluginWithPower()
    p._init()
    p._tdp_backend.auto_tdp_supported = False
    p._tdp_profiles.set_auto_tdp("global", True)

    result = asyncio.run(p.set_auto_tdp(True))
    state = asyncio.run(p.get_tdp_state())
    power = asyncio.run(p.get_power_draw())

    assert result == {"auto_tdp": False}
    assert p._tdp_profiles.auto_tdp(None) is True
    assert state["supports_auto_tdp"] is False
    assert state["auto_config"]["enabled"] is False
    assert state["global_auto_config"]["enabled"] is False
    assert power["auto_tdp"] is False


def test_gpd_win_mini_corrupt_string_false_never_unlocks_55w(Plugin):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._tdp_backend.get_limits = lambda: TdpLimits(20, 20, 35, 35)
    p._settings["experimental_tdp_unlock"] = "false"

    assert asyncio.run(p.get_experimental_tdp_unlock()) is False
    assert p._safe_limits() == TdpLimits(20, 20, 35, 35)


def test_gpd_win_mini_upgrade_normalizes_legacy_low_profile_intent(Plugin):
    from device_profiles import DEVICE_TABLE

    p = Plugin()
    p._init()
    p._device = next(
        profile for profile in DEVICE_TABLE if profile.key == "gpd_win_mini_2025"
    )
    p._tdp_backend.get_limits = lambda: TdpLimits(20, 20, 35, 35)
    p._tdp_backend.level_limits = lambda: {}
    p._tdp_profiles.set_levels("global", 10, 10, 10)

    storage = p._profile_storage_limits()
    changed = p._tdp_profiles.sanitize(storage.min_w, storage.max_ac_w)

    assert storage.min_w == 20
    assert changed is True
    assert p._tdp_profiles.effective(None)["pl1"] == 20
    assert p._effective_levels(None, on_ac=True)[0]["pl1"] == 20


def test_failed_experimental_disable_keeps_unlock_visibly_active(Plugin, monkeypatch):
    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    p._settings["experimental_tdp_unlock"] = True
    saves = []
    monkeypatch.setattr(p, "_save", lambda: saves.append(True))

    async def fail_apply(*_args, **_kwargs):
        return TdpResult(35, 55, False, "readback mismatch")

    monkeypatch.setattr(p, "_apply_tdp_now", fail_apply)

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result == {
        "enabled": True,
        "ok": False,
        "detail": "readback mismatch",
    }
    assert p._settings["experimental_tdp_unlock"] is True
    assert saves == []


def test_successful_experimental_disable_restarts_guard_after_runtime_lock_recovery(
    Plugin,
    monkeypatch,
):
    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    p._settings["experimental_tdp_unlock"] = True
    p._tdp_backend.supported = False
    p._tdp_backend.recover_safe_range = lambda: setattr(
        p._tdp_backend,
        "supported",
        True,
    ) or True
    starts = []
    monkeypatch.setattr(p, "_start_tdp_guard_loop", lambda: starts.append(True))

    async def apply_safe(*_args, **_kwargs):
        return TdpResult(35, 35, True, "")

    monkeypatch.setattr(p, "_apply_tdp_now", apply_safe)

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result["ok"] is True
    assert result["enabled"] is False
    assert starts == [True]


def test_failed_experimental_enable_reports_durable_unlock_if_rollback_save_fails(
    Plugin,
    monkeypatch,
):
    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    saves = 0

    def save():
        nonlocal saves
        saves += 1
        if saves == 2:
            raise OSError("disk unavailable")

    async def fail_apply(*_args, **_kwargs):
        return TdpResult(55, 35, False, "readback mismatch")

    monkeypatch.setattr(p, "_save", save)
    monkeypatch.setattr(p, "_apply_tdp_now", fail_apply)

    result = asyncio.run(p.set_experimental_tdp_unlock(True))

    assert result["enabled"] is True
    assert result["ok"] is False
    assert "rollback persist failed" in result["detail"]
    assert p._settings["experimental_tdp_unlock"] is True


def test_experimental_disable_requires_panel_ownership_to_confirm_safe_ceiling(Plugin):
    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    p._settings["experimental_tdp_unlock"] = True
    p._settings["tdp_control_enabled"] = False

    result = asyncio.run(p.set_experimental_tdp_unlock(False))

    assert result == {
        "enabled": True,
        "ok": False,
        "detail": "TDP control disabled",
    }
    assert p._settings["experimental_tdp_unlock"] is True


def test_experimental_unlock_keeps_automation_and_presets_at_base_ceiling(
    Plugin,
    monkeypatch,
):
    import main

    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    p._tdp_backend.get_limits = lambda: TdpLimits(20, 20, 35, 35)
    p._settings["experimental_tdp_unlock"] = True

    assert p._limits() == TdpLimits(20, 20, 35, 55)
    assert p._automatic_limits() == TdpLimits(20, 20, 35, 35)
    assert p._preset_wclamp() == (3, 35)
    assert max(p._tdp_presets(p._automatic_limits()).values()) == 35

    monkeypatch.setattr(main, "read_on_ac", lambda: True)
    result = asyncio.run(p.apply_power_preset(55, "global"))
    assert result["requested_w"] == 35
    assert p._tdp_profiles.effective(None)["pl1"] == 35


def test_manual_experimental_request_requires_ac(Plugin, monkeypatch):
    import main

    p = Plugin()
    p._init()
    p._device = _device_with_experimental_tdp_unlock()
    p._tdp_backend.get_limits = lambda: TdpLimits(20, 20, 35, 35)
    p._settings["experimental_tdp_unlock"] = True

    monkeypatch.setattr(main, "read_on_ac", lambda: False)
    battery = asyncio.run(p.set_tdp_watts(55, "global"))
    assert battery["requested_w"] == 35

    monkeypatch.setattr(main, "read_on_ac", lambda: True)
    charger = asyncio.run(p.set_tdp_watts(55, "global"))
    assert charger["requested_w"] == 55


def test_external_read_does_not_detach_a_follow_global_game(Plugin):
    p = Plugin()
    p._current_appid = "g"
    asyncio.run(p.set_tdp_watts(20, "game", "g"))
    asyncio.run(p.set_tdp_follow_global(True, "g"))
    assert p._tdp_profiles.is_following_global("g") is True
    p._tdp_backend._applied = 30
    asyncio.run(p.get_tdp_state())
    assert p._tdp_profiles.is_following_global("g") is True


def test_auto_config_rpc_is_scoped_and_exposed_in_tdp_state(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    asyncio.run(p.set_auto_tdp_config(45, 18, "global", None, "42"))
    asyncio.run(p.set_auto_tdp_config(60, 22, "game", "42", "42"))

    state = asyncio.run(p.get_tdp_state())

    assert state["global_auto_config"] == {
        "enabled": False,
        "target_fps": 45,
        "initial_tdp": 18,
        "min_tdp": None,
        "max_tdp": None,
    }
    assert state["auto_config"] == {
        "enabled": False,
        "target_fps": 60,
        "initial_tdp": 22,
        "min_tdp": None,
        "max_tdp": None,
    }


def test_auto_range_rpc_preserves_legacy_arguments_and_resets_explicit_null(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    asyncio.run(p.set_auto_tdp_config(40, 25, "game", "42", "42", 12, 35))
    state = asyncio.run(p.set_auto_tdp_config(45, 26, "game", "42", "42"))
    assert state["auto_config"]["min_tdp"] == 12
    assert state["auto_config"]["max_tdp"] == 35
    state = asyncio.run(p.set_auto_tdp_config(45, 26, "game", "42", "42", None))
    assert state["auto_config"]["min_tdp"] is None
    assert state["auto_config"]["max_tdp"] == 35
    state = asyncio.run(p.set_auto_tdp_config(45, 26, "game", "42", "42", None, None))
    assert state["auto_config"]["max_tdp"] is None


def test_auto_range_rpc_keeps_charger_intent_through_battery_and_live_limits(Plugin, monkeypatch):
    p = Plugin()
    p._init()
    monkeypatch.setattr(sys.modules["main"], "read_on_ac", lambda: False)
    p._tdp_backend.live_max = 12
    state = asyncio.run(p.set_auto_tdp_config(40, 32, "global", None, None, 25, 40))
    assert state["auto_config"]["initial_tdp"] == 32
    assert state["auto_config"]["min_tdp"] == 25
    assert state["auto_config"]["max_tdp"] == 40
    assert state["auto_request_limits"] == {"min": 5, "default": 15, "max": 20, "max_ac": 60}
    assert state["auto_limits"]["max_ac"] == 12


def test_auto_range_rpc_validates_static_bounds_and_rejects_inverted_range(Plugin):
    p = Plugin()
    p._init()
    state = asyncio.run(p.set_auto_tdp_config(40, 99, "global", None, None, 1, 99))
    assert state["auto_config"]["initial_tdp"] == 60
    assert state["auto_config"]["min_tdp"] == 5
    assert state["auto_config"]["max_tdp"] == 60
    before = state["auto_config"]
    state = asyncio.run(p.set_auto_tdp_config(50, 30, "global", None, None, 40, 20))
    assert state["auto_config"] == before


@pytest.mark.parametrize("initial, learned, minimum, maximum, expected", [
    (5, None, 12, 25, 12),
    (35, None, 12, 25, 25),
    (15, 8, 12, 25, 12),
    (15, 35, 12, 25, 25),
])
def test_auto_session_clamps_initial_and_learned_seeds_to_requested_range(
    Plugin, initial, learned, minimum, maximum, expected,
):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, initial, min_tdp=minimum, max_tdp=maximum)
    if learned is not None:
        for _ in range(12):
            p._auto_learning.record("42", 40, True, learned, stable=True)
    controller, _ = p._ensure_auto_session(True, p._tdp_backend.observe())
    assert controller.setpoint == expected
    assert p._auto_status["seed_watts"] == expected
    assert (controller.min_w, controller.max_w) == (12, 25)
    assert p._tdp_profiles.auto_config(None)["initial_tdp"] == initial


def test_auto_session_restores_requested_range_after_firmware_limit(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 32, min_tdp=25, max_tdp=40)
    p._tdp_backend.live_max = 12
    limited, _ = p._ensure_auto_session(False, p._tdp_backend.observe())
    assert (limited.min_w, limited.max_w, limited.setpoint) == (12, 12, 12)
    p._tdp_backend.live_max = 60
    restored, _ = p._ensure_auto_session(True, p._tdp_backend.observe())
    assert (restored.min_w, restored.max_w, restored.setpoint) == (25, 40, 32)
    assert p._tdp_profiles.auto_config(None)["min_tdp"] == 25


def test_auto_target_is_clamped_to_the_known_internal_panel_refresh(Plugin):
    from dataclasses import replace

    p = Plugin()
    p._init()
    p._device = replace(p._device, display_refresh_hz=60)

    state = asyncio.run(p.set_auto_tdp_config(120, 15, "global"))

    assert state["auto_target_max_fps"] == 60
    assert state["auto_config"]["target_fps"] == 60


def test_auto_config_rpc_rejects_a_stale_game_context(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")

    state = asyncio.run(
        p.set_auto_tdp_config(60, 22, "game", "99", "42")
    )

    assert state["auto_config"]["target_fps"] == 40
    assert p._tdp_profiles.has_game("99") is False


def test_auto_session_prefers_reliable_learning_and_keeps_profile_immutable(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_pl1("global", 10)
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)
    for _ in range(6):
        p._auto_learning.record("42", 40, True, 19, stable=True)

    control, created = p._ensure_auto_session(on_ac=True)
    command = p._capture_tdp_command("auto-test", on_ac=True)

    assert created is True
    assert control.setpoint == 19
    assert command.logical_requested["pl1"] == 19
    assert p._tdp_profiles.effective(None)["pl1"] == 10
    assert p._tdp_profiles.auto_config(None)["initial_tdp"] == 16


def test_auto_session_uses_the_backend_pl1_range(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend.level_limits = lambda: {
        "pl1": {"min": 8, "max": 30},
        "pl2": {"min": 5, "max": 40},
    }
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 5)
    p._tdp_profiles.set_auto_tdp("global", True)

    control, _created = p._ensure_auto_session(on_ac=True)
    state = asyncio.run(p.get_tdp_state())

    assert control.min_w == 8
    assert control.max_w == 30
    assert control.setpoint == 8
    assert state["auto_limits"] == {
        "min": 8,
        "default": 15,
        "max": 20,
        "max_ac": 30,
    }


def test_auto_limits_follow_the_backend_primary_rail(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend.primary_rail = "pl2"
    p._tdp_backend.level_limits = lambda: {
        "pl1": {"min": 8, "max": 10},
        "pl2": {"min": 6, "max": 17},
    }
    p._set_current_appid("42")

    control, _created = p._ensure_auto_session(on_ac=True)

    assert control.min_w == 6
    assert control.max_w == 17


def test_auto_tdp_is_not_offered_on_an_unverifiable_backend(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend.auto_tdp_safe = False

    state = asyncio.run(p.get_tdp_state())

    assert state["supported"] is True
    assert state["auto_supported"] is False


def test_auto_loop_start_does_not_open_gamescope_stats_until_needed(Plugin):
    p = Plugin()
    p._init()
    starts = []
    p._gamescope_stats.start = lambda: starts.append(True)

    async def exercise():
        p._start_auto_loop()
        await asyncio.sleep(0)
        p._stop_auto_loop()

    asyncio.run(exercise())

    assert starts == []


def test_auto_tick_owns_gamescope_stats_only_during_an_active_session(Plugin):
    p = Plugin()
    p._init()
    calls = []

    class Stats:
        def start(self):
            calls.append("start")

        def stop(self):
            calls.append("stop")

        def clear(self):
            pass

        def read(self, expected_appid=None):
            return {
                "fps": 40.0,
                "focus": expected_appid,
                "age_s": 0.0,
                "sample_at": 1.0,
                "available": True,
                "reason": "ok",
            }

    p._gamescope_stats = Stats()
    p._power_reader.read = lambda: {"watts": 12.0, "gpu_busy": 70.0}
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_tdp("global", True)

    asyncio.run(p._auto_tick())
    asyncio.run(p._auto_tick())
    p._tdp_profiles.set_auto_tdp("global", False)
    asyncio.run(p._auto_tick())

    assert calls == ["start", "stop"]


def test_auto_tick_uses_the_real_xe_reader_to_qualify_gameplay(Plugin, tmp_path):
    root = str(tmp_path)
    fdinfo = os.path.join(root, "proc/100/fdinfo/3")
    os.makedirs(os.path.dirname(fdinfo), exist_ok=True)

    def write_fdinfo(busy, total):
        with open(fdinfo, "w") as handle:
            handle.write(
                "drm-driver:\txe\n"
                "drm-pdev:\t0000:00:02.0\n"
                "drm-client-id:\t7\n"
                f"drm-cycles-rcs:\t{busy}\n"
                f"drm-total-cycles-rcs:\t{total}\n"
            )

    write_fdinfo(100, 1_000)
    p = Plugin()
    p._init()
    p._settings["telemetry_enabled"] = False
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 60, 17)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._power_reader = PowerReader(root=root)
    p._power_reader._intel_gpu._cache_s = 0
    sample_at = 0

    def read_stats(expected_appid=None):
        nonlocal sample_at
        sample_at += 1
        return {
            "fps": 60.0,
            "focus": expected_appid or "42",
            "age_s": 0.0,
            "sample_at": sample_at,
            "available": True,
            "reason": "ok",
        }

    p._gamescope_stats.read = read_stats
    controller, _created = p._ensure_auto_session(on_ac=True)
    controller._qualification_s = 0
    controller._low_load_qualification_s = 0
    controller._warmup_s = 0

    asyncio.run(p._auto_tick())
    assert p._auto_status["reason"] == "awaiting_gameplay"

    write_fdinfo(700, 2_000)
    asyncio.run(p._auto_tick())

    assert p._auto_status["reason"] == "building_stability"


def test_auto_tick_does_not_block_event_loop_while_stopping_stats(Plugin):
    p = Plugin()
    p._init()
    release = threading.Event()

    class Stats:
        def stop(self):
            release.wait(timeout=0.75)

        def clear(self):
            pass

    p._gamescope_stats = Stats()
    p._auto_stats_reader_active = True

    async def exercise():
        loop = asyncio.get_running_loop()
        loop.call_later(0.02, release.set)
        started = loop.time()
        await p._auto_tick()
        return loop.time() - started

    elapsed = asyncio.run(exercise())

    assert elapsed < 0.2


def test_auto_tick_pauses_on_missing_fps_without_repeated_backend_writes(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_pl1("global", 10)
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._gamescope_stats.read = lambda expected_appid=None: {
        "fps": None,
        "focus": "42",
        "age_s": 7.0,
        "sample_at": 100.0,
        "available": False,
        "reason": "fps_stale",
    }
    p._power_reader.read = lambda: {"watts": 12.0, "gpu_busy": 70.0}
    p._tdp_backend.set_levels_calls = 0

    asyncio.run(p._auto_tick())
    first_calls = p._tdp_backend.set_levels_calls
    asyncio.run(p._auto_tick())

    assert first_calls == 0
    assert p._tdp_backend.set_levels_calls == first_calls
    assert p._auto_status["state"] == "paused"
    assert p._auto_status["reason"] == "fps_stale"
    assert p._tdp_profiles.effective(None)["pl1"] == 10


def test_auto_tick_pauses_when_hardware_is_owned_elsewhere_without_sampling(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_tdp("global", True)
    p._os_id = "anatase"
    p._tdp_external_owner = True
    power_reads = []
    p._power_reader.read = lambda: power_reads.append(True)

    asyncio.run(p._auto_tick())

    assert power_reads == []
    assert p._auto_status["state"] == "paused"
    assert p._auto_status["reason"] == "external_owner"


def test_auto_learning_respects_telemetry_opt_out_for_seed_and_record(
    Plugin, monkeypatch
):
    p = Plugin()
    p._init()
    p._settings["telemetry_enabled"] = False
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)
    monkeypatch.setattr(
        p._auto_learning,
        "seed",
        lambda *_args: (_ for _ in ()).throw(AssertionError("seeded")),
    )

    control, _created = p._ensure_auto_session(on_ac=True)

    assert control.setpoint == 16

    class StableDecision:
        setpoint = 16
        target_fps = 40
        reason = "probe_stable"
        changed = False

        @staticmethod
        def as_dict():
            return {
                "setpoint": 16,
                "state": "holding",
                "reason": "probe_stable",
                "changed": False,
                "fps": 40.0,
                "target_fps": 40,
            }

    control.step = lambda **_kwargs: StableDecision()
    p._auto_applied = True
    p._gamescope_stats.read = lambda expected_appid=None: {
        "fps": 40.0,
        "focus": "42",
        "age_s": 0,
        "sample_at": 100,
        "available": True,
        "reason": "ok",
    }
    p._power_reader.read = lambda: {"watts": 16.0, "gpu_busy": 80.0}
    monkeypatch.setattr(
        p._auto_learning,
        "record",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("recorded")
        ),
    )

    asyncio.run(p._auto_tick())


@pytest.mark.parametrize(
    ("verdict_state", "average_w", "expected_records"),
    [
        ("within_limit", 16.0, 1),
        ("exceeded", 30.0, 0),
    ],
)
def test_measured_route_learning_gated_by_watchdog_verdict(
    Plugin, monkeypatch, verdict_state, average_w, expected_records,
):
    from tdp.measured_power import MeasuredVerdict

    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)

    control, _created = p._ensure_auto_session(on_ac=True)

    class StableDecision:
        setpoint = 16
        target_fps = 40
        reason = "probe_stable"
        changed = False

        @staticmethod
        def as_dict():
            return {
                "setpoint": 16,
                "state": "holding",
                "reason": "probe_stable",
                "changed": False,
                "fps": 40.0,
                "target_fps": 40,
            }

    control.step = lambda **_kwargs: StableDecision()
    p._auto_applied = True
    p._gamescope_stats.read = lambda expected_appid=None: {
        "fps": 40.0,
        "focus": "42",
        "age_s": 0,
        "sample_at": 100,
        "available": True,
        "reason": "ok",
    }
    p._power_reader.read = lambda: {"watts": 16.0, "gpu_busy": 80.0}
    monkeypatch.setattr(p, "_measured_route_active", lambda: True)
    p._measured_verdict = MeasuredVerdict(
        state=verdict_state,
        target_w=16,
        average_w=average_w,
        samples=5,
    )
    learned = []
    monkeypatch.setattr(
        p._auto_learning,
        "record",
        lambda *args, **kwargs: learned.append((args, kwargs)),
    )

    asyncio.run(p._auto_tick())

    assert len(learned) == expected_records
    if expected_records:
        assert learned[0][0][:4] == ("42", 40, True, 16)


def test_unconfirmed_auto_apply_pauses_without_learning(Plugin, monkeypatch):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._gamescope_stats.read = lambda expected_appid=None: {
        "fps": 40.0,
        "focus": "42",
        "age_s": 0,
        "sample_at": 100,
        "available": True,
        "reason": "ok",
    }
    p._power_reader.read = lambda: {"watts": 16.0, "gpu_busy": 80.0}
    p._tdp_backend.set_levels = lambda pl1, pl2, pl3, ac: TdpResult(
        pl1, None, True, "write accepted without readback"
    )
    learned = []
    monkeypatch.setattr(
        p._auto_learning,
        "record",
        lambda *_args, **_kwargs: learned.append(True),
    )

    asyncio.run(p._auto_tick())

    assert p._auto_status["state"] == "paused"
    assert p._auto_status["reason"] == "apply_unconfirmed"
    assert learned == []


def test_auto_tick_uses_each_fps_sample_only_once(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 16)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._gamescope_stats.read = lambda expected_appid=None: {
        "fps": 30.0,
        "focus": "42",
        "age_s": 2.0,
        "sample_at": 100.0,
        "available": True,
        "reason": "ok",
    }
    p._power_reader.read = lambda: {"watts": 16.0, "gpu_busy": 90.0}
    p._tdp_backend.set_levels_calls = 0

    first = asyncio.run(p._auto_tick())
    first_calls = p._tdp_backend.set_levels_calls
    second = asyncio.run(p._auto_tick())

    assert first["reason"] == "fps_dip"
    assert second == first
    assert p._auto_setpoint == 16
    assert first_calls == 1
    assert p._tdp_backend.set_levels_calls == first_calls


def test_auto_session_reset_keeps_one_diagnostic_transition(Plugin):
    p = Plugin()
    p._init()

    p._reset_auto_session("fps_reader_error")
    first_size = len(p._auto_history)
    p._reset_auto_session("fps_reader_error")

    assert first_size == 1
    assert len(p._auto_history) == first_size
    assert p._auto_history[-1]["reason"] == "fps_reader_error"


def test_editing_global_auto_config_does_not_restart_an_owned_game_session(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("game", 60, 22, appid="42")
    p._tdp_profiles.set_auto_tdp("game", True, appid="42")
    control, _created = p._ensure_auto_session(on_ac=True)

    asyncio.run(p.set_auto_tdp_config(45, 18, "global", None, "42"))

    assert p._auto_controller is control
    assert p._auto_controller.target_fps == 60
    assert p._auto_setpoint == 22


def test_follow_global_switches_to_the_new_auto_seed_before_applying(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 45, 18)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._tdp_profiles.set_auto_config("game", 60, 22, appid="42")
    p._tdp_profiles.set_auto_tdp("game", True, appid="42")
    p._ensure_auto_session(on_ac=True)

    state = asyncio.run(p.set_tdp_follow_global(True, "42", "42"))

    assert state["auto_config"]["target_fps"] == 45
    assert p._auto_controller.target_fps == 45
    assert p._tdp_backend._levels[0] == 18


def test_auto_runtime_flattens_hidden_boost_rails(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_boost_mode("global", "auto")
    p._tdp_profiles.set_auto_config("global", 40, 18)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._ensure_auto_session(on_ac=True)

    command = p._capture_tdp_command("auto-flat", on_ac=True)

    assert command.logical_requested == {"pl1": 18, "pl2": 18, "pl3": 18}


def test_auto_runtime_uses_auto_backend_route_only(Plugin):
    p = Plugin()
    p._init()
    calls = []
    backend = p._tdp_backend

    def apply_targets(targets, ac):
        calls.append(("manual", dict(targets)))
        return backend.set_levels(
            targets["pl1"],
            targets.get("pl2", targets["pl1"]),
            targets.get("pl3", targets["pl1"]),
            ac,
        )

    def apply_auto_targets(targets, ac):
        calls.append(("auto", dict(targets)))
        return backend.set_levels(
            targets["pl1"],
            targets.get("pl2", targets["pl1"]),
            targets.get("pl3", targets["pl1"]),
            ac,
        )

    backend.apply_targets = apply_targets
    backend.apply_auto_targets = apply_auto_targets

    manual = p._capture_tdp_command("manual", on_ac=True)
    assert manual.auto_tdp is False
    assert p._execute_tdp_command(manual).ok

    p._set_current_appid("42")
    p._tdp_profiles.set_auto_config("global", 40, 18)
    p._tdp_profiles.set_auto_tdp("global", True)
    p._ensure_auto_session(on_ac=True)
    automatic = p._capture_tdp_command("auto", on_ac=True)
    assert automatic.auto_tdp is True
    assert p._execute_tdp_command(automatic).ok

    assert [route for route, _targets in calls] == ["manual", "auto"]


def test_auto_confirmation_delegates_to_backend_full_surface_contract(Plugin):
    p = Plugin()
    p._init()
    p._tdp_backend._applied = 18
    p._tdp_backend._levels = (18, 18, 18)
    calls = []
    p._tdp_backend.auto_observation_confirmed = (
        lambda observation, setpoint, tolerance: calls.append(
            (observation, setpoint, tolerance)
        )
        or False
    )
    observation = p._tdp_backend.observe()

    assert p._auto_observation_confirmed(observation, 18) is False
    assert calls == [(observation, 18, 0)]


def test_game_entry_applies_auto_initial_tdp_before_returning(Plugin):
    p = Plugin()
    p._init()
    p._tdp_profiles.set_pl1("global", 10)
    p._tdp_profiles.set_auto_config("global", 40, 18)
    p._tdp_profiles.set_auto_tdp("global", True)

    asyncio.run(p.set_current_game("42"))

    assert p._tdp_backend._levels[0] == 18


def test_resume_detection_invalidates_auto_session(Plugin):
    p = Plugin()
    p._init()
    p._set_current_appid("42")
    p._tdp_profiles.set_auto_tdp("global", True)
    p._ensure_auto_session(on_ac=True)

    p._log_lifecycle_event({"event": "resume_detected"})

    assert p._auto_controller is None
    assert p._auto_status["reason"] == "resume"


def test_auto_config_invalid_initial_tdp_is_safely_normalized(Plugin):
    p = Plugin()
    p._init()

    state = asyncio.run(p.set_auto_tdp_config(40, "invalid", "global"))

    assert state["global_auto_config"]["initial_tdp"] == 10


def _profile(key):
    from device_profiles import DEVICE_TABLE

    return next(profile for profile in DEVICE_TABLE if profile.key == key)


def _plugin_on(Plugin, key, limits, write_max_ac=200):
    p = Plugin()
    p._init()
    p._device = _profile(key)
    p._tdp_backend.get_limits = lambda: limits
    p._tdp_backend.manual_write_max_ac = write_max_ac
    return p


@pytest.mark.parametrize("reason", ["lifecycle", "settle-retry"])
def test_sleep_discards_queued_tdp_reapply_and_accepts_fresh_one(Plugin, monkeypatch, reason):
    p = Plugin()
    p._init()
    import main
    suspended = 0.0
    monkeypatch.setattr(main, "read_suspend_time", lambda: suspended)
    blocker = threading.Event()

    async def scenario():
        nonlocal suspended
        p._offload(blocker.wait)
        try:
            p._schedule_tdp_apply(reason, True)
            suspended = 42.6
        finally:
            blocker.set()
        await p._offload_call(lambda: None)
        assert p._tdp_backend.set_levels_calls == 0
        p._schedule_tdp_apply(reason, True)
        await p._offload_call(lambda: None)
        assert p._tdp_backend.set_levels_calls == 1

    asyncio.run(scenario())


def test_manual_extra_range_is_charger_only_and_kept_out_of_automation(Plugin, monkeypatch):
    import main

    p = _plugin_on(Plugin, "rog_ally_x", TdpLimits(7, 17, 25, 30))

    assert p._limits() == TdpLimits(7, 17, 25, 40)
    assert p._safe_limits() == TdpLimits(7, 17, 25, 30)
    assert p._automatic_limits() == TdpLimits(7, 17, 25, 30)
    assert p._preset_wclamp() == (3, 30)

    monkeypatch.setattr(main, "read_on_ac", lambda: True)
    assert asyncio.run(p.set_tdp_watts(40, "global"))["requested_w"] == 40
    monkeypatch.setattr(main, "read_on_ac", lambda: False)
    assert asyncio.run(p.set_tdp_watts(40, "global"))["requested_w"] == 25


def test_tdp_state_separates_the_safe_range_from_the_manual_one(Plugin):
    p = _plugin_on(Plugin, "rog_ally_x", TdpLimits(7, 17, 25, 30))
    state = asyncio.run(p.get_tdp_state())

    assert state["limits"]["max_ac"] == 30
    assert state["manual_max_ac"] == 40
    assert state["extra_needs_accessory"] is False
    assert state["presets"]["turbo_ac"] == 30


def test_strix_halo_extra_range_asks_for_the_accessory(Plugin):
    p = _plugin_on(Plugin, "onexplayer_apex", TdpLimits(5, 20, 55, 80))
    state = asyncio.run(p.get_tdp_state())

    assert state["limits"]["max_ac"] == 80
    assert state["manual_max_ac"] == 120
    assert state["extra_needs_accessory"] is True


def test_steam_deck_has_no_manual_extra_range(Plugin):
    p = _plugin_on(Plugin, "steam_deck_lcd", TdpLimits(3, 12, 15, 15))
    state = asyncio.run(p.get_tdp_state())

    assert state["manual_max_ac"] == state["limits"]["max_ac"]


def test_no_extra_range_past_what_the_backend_writes(Plugin):
    p = _plugin_on(Plugin, "gpd_win_mini_2025", TdpLimits(20, 20, 35, 35), write_max_ac=35)
    state = asyncio.run(p.get_tdp_state())

    assert state["manual_max_ac"] == 35


def test_gpd_win_mini_requests_start_at_three_watts(Plugin):
    p = _plugin_on(Plugin, "gpd_win_mini_2025", TdpLimits(20, 20, 35, 35))

    assert p._preset_wclamp() == (3, 35)


def _ally_x_rails():
    return {"pl1": {"min": 7, "max": 30},
            "pl2": {"min": 7, "max": 36},
            "pl3": {"min": 7, "max": 42}}


def test_rails_keep_their_safe_ceilings_inside_the_safe_range(Plugin):
    p = _plugin_on(Plugin, "rog_ally_x", TdpLimits(7, 17, 25, 30))

    charger = p._cap_level_limits(_ally_x_rails(), 40, True, 30, 20)
    battery = p._cap_level_limits(_ally_x_rails(), 25, True, 25, 20)

    assert charger == _ally_x_rails()
    assert battery["pl1"]["max"] == 25 and battery["pl2"]["max"] == 36


def test_an_extra_request_lifts_the_rails_only_up_to_itself(Plugin):
    p = _plugin_on(Plugin, "rog_ally_x", TdpLimits(7, 17, 25, 30))

    ll = p._cap_level_limits(_ally_x_rails(), 40, True, 30, 38)

    assert {rail: bound["max"] for rail, bound in ll.items()} == {"pl1": 38, "pl2": 38, "pl3": 42}


def test_boost_capped_to_the_active_ceiling_stays_at_the_safe_one(Plugin):
    p = _plugin_on(Plugin, "aokzoe_a1x", TdpLimits(4, 18, 30, 30))
    p._tdp_backend.cap_boost_to_active = True
    rails = {"pl1": {"min": 4, "max": 30}, "pl2": {"min": 4, "max": 36}, "pl3": {"min": 4, "max": 42}}

    ll = p._cap_level_limits(rails, 40, False, 30, 30)

    assert ll["pl2"]["max"] == 30 and ll["pl3"]["max"] == 30


def test_turning_the_cooler_off_brings_its_watts_back_to_the_safe_ceiling(Plugin, monkeypatch):
    import main

    monkeypatch.setattr(main, "read_on_ac", lambda: True)
    p = _plugin_on(Plugin, "onexplayer_apex", TdpLimits(5, 20, 55, 80))
    asyncio.run(p.set_cooler_boost(True))
    asyncio.run(p.set_tdp_watts(110, "global"))
    assert p._tdp_profiles.effective(None)["pl1"] == 110

    asyncio.run(p.set_cooler_boost(False))

    assert p._tdp_profiles.effective(None)["pl1"] == 80


def test_a_failed_cooler_correction_retries_with_the_safe_ceiling(Plugin, monkeypatch):
    import main
    import scoped_store

    monkeypatch.setattr(main, "read_on_ac", lambda: True)
    p = _plugin_on(Plugin, "onexplayer_apex", TdpLimits(5, 20, 55, 80))
    asyncio.run(p.set_cooler_boost(True))
    asyncio.run(p.set_tdp_watts(110, "global"))
    original_save = scoped_store.atomic_json_save
    blocked = [True]

    def flaky_save(path, data):
        if blocked[0] and path.endswith("tdp_profiles.json"):
            raise OSError("disk unavailable")
        return original_save(path, data)

    monkeypatch.setattr(scoped_store, "atomic_json_save", flaky_save)
    asyncio.run(p.set_cooler_boost(False))
    blocked[0] = False
    p._tdp_storage_migration_retry_at = 0.0
    p._retry_tdp_storage_migrations()

    assert p._tdp_profiles.effective(None)["pl1"] == 80


def test_set_auto_tdp_keeps_saved_choice_while_auto_is_unavailable(
    PluginWithPower, monkeypatch,
):
    p = PluginWithPower()
    asyncio.run(p.set_auto_tdp(True))
    monkeypatch.setattr(p, "_auto_tdp_supported", lambda: False)

    assert asyncio.run(p.set_auto_tdp(True)) == {"auto_tdp": False}
    assert p._tdp_profiles.auto_tdp(p._current_appid) is True

    monkeypatch.setattr(p, "_auto_tdp_supported", lambda: True)
    assert asyncio.run(p.get_power_draw())["auto_tdp"] is True


def test_the_black_box_sees_the_last_lifecycle_events_and_the_eco_screen(Plugin):
    p = Plugin()
    p._init()
    for name in ("baseline", "ac_changed", "ac_stable", "resume_detected", "ac_changed"):
        p._log_lifecycle_event({"event": name, "on_ac": True})

    assert [entry["event"] for entry in p._lifecycle_recent] == ["ac_changed", "ac_stable", "resume_detected", "ac_changed"]
    p._screen_sleep.asleep = True
    assert p._pulse_context()["screen_asleep"] is True
    p._tdp_reason = "steam_download_mode"
    assert p._pulse_context()["tdp_reason"] == "steam_download_mode"


def test_hooandee_theme_folders_coming_and_going_reach_the_diary(Plugin, tmp_path, monkeypatch):
    import json
    import time

    import journal_context

    themes = tmp_path / "homebrew" / "themes"
    duo = themes / "Duo"
    duo.mkdir(parents=True)
    (duo / "theme.json").write_text(json.dumps({"name": "Hooandee Duo"}))
    (duo / "panel-theme.json").write_text("{}")
    monkeypatch.setenv("DECKY_HOME", str(tmp_path / "homebrew"))
    written = []
    diary = types.SimpleNamespace(write=lambda *args, **fields: written.append((args, fields)))
    p = Plugin()
    p._init()
    watcher = journal_context.ThemeFolderWatcher({"t": time.time(), "current": {"Duo": "Hooandee Duo"}})

    asyncio.run(p._journal_theme_folders(diary, watcher, True))
    asyncio.run(p._journal_theme_folders(diary, watcher, False))
    assert written == []

    for item in duo.iterdir():
        item.unlink()
    duo.rmdir()
    asyncio.run(p._journal_theme_folders(diary, watcher, False))
    asyncio.run(p._journal_theme_folders(diary, watcher, False))

    assert written == [(("WARNING", "themes", "folders_changed"), {
        "before": 1, "after": 0, "added": [], "removed": [{"folder": "Duo", "name": "Hooandee Duo"}], "current": {},
    })]


def test_force_close_game_reaches_the_diary(Plugin, monkeypatch):
    import game_force_close
    import journal

    calls = []
    written = []
    monkeypatch.setattr(
        game_force_close, "force_close",
        lambda appid: calls.append(appid) or {"result": "killed", "appid": 4049170, "processes": 4, "killed": 1},
    )
    monkeypatch.setattr(journal, "active", types.SimpleNamespace(write=lambda *args, **fields: written.append((args, fields))))
    p = Plugin()
    p._init()

    assert asyncio.run(p.force_close_game("4049170"))["result"] == "killed"
    assert calls == ["4049170"]
    assert written == [(("WARNING", "games", "force_close"), {"result": "killed", "appid": 4049170, "processes": 4, "killed": 1})]


def test_storage_rpcs_answer_with_codes_instead_of_raising(Plugin, tmp_path, monkeypatch):
    import decky

    monkeypatch.setattr(decky, "DECKY_PLUGIN_SETTINGS_DIR", str(tmp_path))
    p = Plugin()
    p._init()

    assert asyncio.run(p.set_theme_storage("hooandee-duo", "pdc.hybrid.dock.v1", "{}")) == {"ok": True}
    assert asyncio.run(p.get_theme_storage("hooandee-duo", "pdc.hybrid.dock.v1")) == {"ok": True, "value": "{}"}
    assert asyncio.run(p.get_theme_storage("hooandee-duo", "missing")) == {"ok": True, "value": None}
    assert asyncio.run(p.set_theme_storage("hooandee-duo", "big", "x" * (128 * 1024 + 1))) == {"ok": False, "code": "too_large"}
    (tmp_path / "theme-storage" / "hooandee-bubble.json").write_text("{broken")
    assert asyncio.run(p.get_theme_storage("hooandee-bubble", "layout")) == {"ok": False, "code": "corrupt"}


def test_pulse_retains_last_battery_sample_across_reboot_in_report(Plugin, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    import pulse
    from pdc_report import collector

    p = Plugin()
    p._init()
    p.get_power_draw = AsyncMock(return_value={"on_ac": True})
    p.get_fan_state = AsyncMock(return_value={})
    read = Mock(return_value={"percent": 8, "energy_now_mwh": 4180, "status": "Charging"})
    p._battery = types.SimpleNamespace(read=read)
    p._support_last_sample = asyncio.run(p._support_sample())
    monkeypatch.setattr(sys.modules["main"], "read_suspend_time", lambda: 0.0)
    p._support_last_sample["sampled_at_boot"] = p._support_clock()
    monkeypatch.setattr(sys.modules["main"], "read_suspend_time", lambda: 2943.948)
    beat = pulse.Pulse(str(tmp_path), sample=dict, context=p._pulse_context, current_boot=lambda: "a")
    beat.tick()
    beat.tick()
    read.assert_called_once()
    pulse.Pulse(str(tmp_path), current_boot=lambda: "b").set_aside_previous()
    bundle = collector.build_bundle(
        app="pdc", categories=["battery"], text="", environment={}, capabilities={}, state={}, stores={}, logs=[],
        journal={"pulse": pulse.report(str(tmp_path))}, home="/home/deck")
    ctx = bundle["journal"]["pulse"]["unclean"][-1]["last"]["ctx"]
    assert (ctx["bat"], ctx["energy_now_mwh"], ctx["battery_status"], ctx["ac"]) == (8, 4180, "Charging", True)
    assert ctx["support_sample_age_s"] >= 2943.9
    read.side_effect = OSError()
    p._support_last_sample = asyncio.run(p._support_sample())
    assert p._pulse_context()["energy_now_mwh"] is None


def test_sleep_interval_survives_report_without_counting_a_reboot_or_mixed_read(Plugin, tmp_path, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    import journal
    from pdc_report import collector

    module = sys.modules["main"]
    p = Plugin()
    p._init()
    p.get_power_draw = AsyncMock(return_value={"on_ac": False})
    p.get_fan_state = AsyncMock(return_value={})
    p._battery = types.SimpleNamespace(read=Mock(return_value={
        "percent": 93, "energy_now_mwh": 70000, "status": "Discharging",
    }))
    p._support_active_themes = ["Hooandee Duo 0.8.1"]
    suspended = 0.0
    usb = tmp_path / "sys/class/power_supply/port"
    usb.mkdir(parents=True)
    (usb / "type").write_text("USB")
    (usb / "online").write_text("0")
    counters = module.journal_context.sleep_counters
    monkeypatch.setattr(module.journal_context, "sleep_counters", lambda: counters(str(tmp_path)))
    monkeypatch.setattr(module, "read_suspend_time", lambda: suspended)
    diary = journal.Journal(str(tmp_path))
    diary.start()

    async def collect():
        nonlocal suspended
        await p._journal_support_sample(diary)
        await p._journal_support_sample(diary)
        suspended += 2943.948
        p._battery.read.return_value = {"percent": 93, "energy_now_mwh": 69700, "status": "Discharging"}
        await p._journal_support_sample(diary)
        await p._journal_support_sample(diary)

        def cross_sleep():
            nonlocal suspended
            suspended += 0.125
            return {"percent": 3, "energy_now_mwh": 1}

        suspended += 600
        p._battery.read.side_effect = cross_sleep
        await p._journal_support_sample(diary)
        assert p._pulse_context()["bat"] == 93
        p._battery.read.side_effect = None
        (usb / "online").write_text("1")
        p.get_power_draw.return_value = {"on_ac": True}
        await p._journal_support_sample(diary)
        (usb / "online").write_text("invalid")
        p.get_power_draw.return_value = {"on_ac": False}
        suspended += 600
        await p._journal_support_sample(diary)
        assert p._pulse_context()["ac"] is None
        suspended = 0
        await p._journal_support_sample(diary)

    try:
        asyncio.run(collect())
    finally:
        diary.stop()
    bundle = collector.build_bundle(
        app="pdc", categories=["battery"], text="", environment={}, capabilities={}, state={}, stores={}, logs=[],
        journal=journal.collect(str(tmp_path)), home="/home/deck")
    first, charged, unknown = [row for row in bundle["journal"]["recent"] if row["m"] == "sleep_interval"]
    assert first["suspend_s"] == 2943.948
    assert first["before"]["energy_now_mwh"] == 70000
    assert first["after"]["energy_now_mwh"] == 69700
    assert first["before"]["themes"] == ["Hooandee Duo 0.8.1"]
    assert first["interval_avg_w"] == pytest.approx(0.367, abs=0.002)
    assert charged["after"]["ac"] is True and charged["interval_avg_w"] is None
    assert unknown["after"]["ac"] is None and unknown["interval_avg_w"] is None


def test_pulse_keeps_active_duo_when_the_artwork_section_overflows(Plugin, monkeypatch):
    from unittest.mock import AsyncMock

    module = sys.modules["main"]
    p = Plugin()
    p._init()
    monkeypatch.setattr(module, "_SUPPORT_SECTIONS", {"themes": module._SUPPORT_SECTIONS["themes"]})
    inventory = {"installed": [
        {"name": "Hooandee Duo", "version": "0.8.1", "active": True},
        {"name": "Hooandee Eclipse", "version": "0.9", "active": False},
    ]}
    p._support_call = AsyncMock(side_effect=lambda name: (
        inventory if name == "_theme_report_diagnostics" else {"configured_games": list(range(600))}
    ))
    states = asyncio.run(p._support_section_states())
    assert "truncated" in states["themes"]
    assert p._pulse_context()["themes"] == ["Hooandee Duo 0.8.1"]
    inventory["installed"][0]["active"] = False
    asyncio.run(p._support_section_states())
    assert p._pulse_context()["themes"] == []
