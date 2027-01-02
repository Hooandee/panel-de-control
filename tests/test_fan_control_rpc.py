"""RPC-level tests for fan-curve control (get_fan_curve_state, set_fan_preset,
set_fan_curve_points, set_fan_auto).

Uses the same Plugin fixture pattern as test_tdp_rpc.py — monkeypatches ``decky``
and reloads ``main`` so we get a real Plugin instance without live hardware.

Two scenarios are tested:
  A) Null backend (no chip found) — RPC calls degrade gracefully.
  B) Fake asus backend (wraps AsusFanCurveBackend with a tmp sysfs root).
"""
import asyncio
import dataclasses
import importlib
import json
import os
import sys
import types
from pathlib import Path

import pytest

from fans.control import AsusFanCurveBackend, NullFanBackend


# ---------------------------------------------------------------------------
# Synthetic hwmon helpers (duplicated from test_fan_control for isolation)
# ---------------------------------------------------------------------------

def _make_asus_chip(root, idx=0):
    d = os.path.join(root, "sys/class/hwmon", f"hwmon{idx}")
    os.makedirs(d, exist_ok=True)
    _w(d, "name", "asus_custom_fan_curve")
    for m in (1, 2):
        for k in range(1, 9):
            _w(d, f"pwm{m}_auto_point{k}_temp", str(40 + k * 5))
            _w(d, f"pwm{m}_auto_point{k}_pwm", str(30 + k * 15))
        _w(d, f"pwm{m}_enable", "2")
    return d


def _w(d, name, val):
    path = os.path.join(d, name)
    with open(path, "w") as f:
        f.write(val)


# ---------------------------------------------------------------------------
# Shared fixture factory
# ---------------------------------------------------------------------------

def _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=None):
    """Bootstrap a Plugin instance with a fake decky module.

    If ``fan_ctrl_override`` is given it is injected as ``_fan_ctrl`` after
    ``_init()``; otherwise the default (NullFanBackend from no hwmon in
    tmp_path) is used.
    """
    fake_decky = types.ModuleType("decky")
    fake_decky.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake_decky.DECKY_USER = "deck"
    fake_decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: None,
        error=lambda *a, **k: None,
    )
    monkeypatch.setitem(sys.modules, "decky", fake_decky)

    import tdp.factory as factory
    from tdp.types import TdpLimits, TdpResult

    class _FakeBackend:
        supported = True
        supports_levels = False
        name = "fake"

        def get_limits(self):
            return TdpLimits(min_w=5, default_w=15, max_w=20, max_ac_w=60)

        def level_limits(self):
            return {}

        def set_tdp(self, w, ac):
            return TdpResult(w, w, True, "")

        def set_levels(self, pl1, pl2, pl3, ac):
            return TdpResult(pl1, pl1, True, "")

        def read_applied(self):
            return 15

    monkeypatch.setattr(factory, "select_backend", lambda device, **kw: _FakeBackend())

    import lifecycle
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)

    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)

    if fan_ctrl_override is not None:
        original_init = main.Plugin._init

        def patched_init(self):
            original_init(self)
            self._fan_ctrl = fan_ctrl_override

        monkeypatch.setattr(main.Plugin, "_init", patched_init)

    return main.Plugin


def _recovered_gpd_fan():
    return types.SimpleNamespace(supported=True, name="generic-pwm")


_COMPLETE_GPD_OUTCOME = {
    "eligible": True,
    "abi_before": False,
    "attempted": True,
    "exit": 0,
    "error": None,
    "abi_after": True,
}


def test_recovery_reselects_existing_fan_factory_after_complete_abi(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)
    main = importlib.import_module("main")
    recovered = _recovered_gpd_fan()
    monkeypatch.setattr(
        main.gpd_recovery,
        "ensure_gpd_fan",
        lambda device: dict(_COMPLETE_GPD_OUTCOME),
    )
    monkeypatch.setattr(
        main.fan_control,
        "select_fan_backend",
        lambda device, **kwargs: recovered,
    )
    plugin = Plugin()
    plugin._init()
    plugin._fan_ctrl = NullFanBackend()

    outcome = plugin._recover_gpd_fan_sync()

    assert plugin._fan_ctrl is recovered
    assert outcome["backend"] == "generic-pwm"
    assert outcome["supported"] is True


def test_supported_fan_backend_skips_gpd_recovery(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)
    main = importlib.import_module("main")
    called = []
    monkeypatch.setattr(
        main.gpd_recovery,
        "ensure_gpd_fan",
        lambda device: called.append(device),
    )
    plugin = Plugin()
    plugin._init()
    plugin._fan_ctrl = _recovered_gpd_fan()

    assert plugin._recover_gpd_fan_sync() is None
    assert called == []


def test_gpd_fan_recovery_is_attempted_only_once_per_plugin_life(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)
    main = importlib.import_module("main")
    outcomes = []

    def incomplete(device):
        outcomes.append(device)
        return {
            **_COMPLETE_GPD_OUTCOME,
            "exit": 1,
            "abi_after": False,
        }

    monkeypatch.setattr(main.gpd_recovery, "ensure_gpd_fan", incomplete)
    plugin = Plugin()
    plugin._init()
    plugin._fan_ctrl = NullFanBackend()

    assert plugin._recover_gpd_fan_sync()["supported"] is False
    assert plugin._recover_gpd_fan_sync() is None
    assert len(outcomes) == 1


def test_incomplete_gpd_abi_keeps_null_backend(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)
    main = importlib.import_module("main")
    incomplete = {**_COMPLETE_GPD_OUTCOME, "exit": 1, "abi_after": False}
    monkeypatch.setattr(
        main.gpd_recovery,
        "ensure_gpd_fan",
        lambda device: dict(incomplete),
    )
    selected = []
    monkeypatch.setattr(
        main.fan_control,
        "select_fan_backend",
        lambda device, **kwargs: selected.append(device),
    )
    plugin = Plugin()
    plugin._init()
    plugin._fan_ctrl = NullFanBackend()
    selected.clear()

    outcome = plugin._recover_gpd_fan_sync()

    assert isinstance(plugin._fan_ctrl, NullFanBackend)
    assert selected == []
    assert outcome["backend"] == "null"
    assert outcome["supported"] is False


def test_gpd_recovery_log_is_compact_and_structured(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)
    main = importlib.import_module("main")
    logs = []
    main.decky.logger = types.SimpleNamespace(
        info=lambda *args: logs.append(("info", args)),
        warning=lambda *args: logs.append(("warning", args)),
        error=lambda *args: logs.append(("error", args)),
    )
    monkeypatch.setattr(
        main.gpd_recovery,
        "ensure_gpd_fan",
        lambda device: dict(_COMPLETE_GPD_OUTCOME),
    )
    monkeypatch.setattr(
        main.fan_control,
        "select_fan_backend",
        lambda device, **kwargs: _recovered_gpd_fan(),
    )
    plugin = Plugin()
    plugin._init()
    plugin._device = types.SimpleNamespace(key="gpd_win_mini_2025")
    plugin._fan_ctrl = NullFanBackend()

    asyncio.run(plugin._recover_gpd_fan())

    level, (fmt, encoded) = logs[-1]
    assert level == "info"
    assert fmt == "GPD fan recovery %s"
    assert "\n" not in encoded
    assert json.loads(encoded)["backend"] == "generic-pwm"
    assert all(
        token not in encoded.casefold()
        for token in ("stdout", "stderr", "/home/", "serial", "hostname")
    )


# ---------------------------------------------------------------------------
# Tests: Null backend (no hwmon — default in tmp_path). The UI hides the editor
# when unsupported, but the RPCs must still degrade without raising.
# ---------------------------------------------------------------------------

class TestFanCurveRpcNull:
    @pytest.fixture
    def Plugin(self, tmp_path, monkeypatch):
        return _make_plugin_fixture(tmp_path, monkeypatch)

    def test_state_supported_false(self, Plugin):
        st = asyncio.run(Plugin().get_fan_curve_state())
        assert st["supported"] is False
        assert st["preset"] == "auto"
        assert {p["id"] for p in st["presets"]} == {"silent", "balanced", "performance"}

    def test_state_reports_a_fan_table_locked_by_secure_boot(self, Plugin, monkeypatch):
        main = importlib.import_module("main")
        assert asyncio.run(Plugin().get_fan_curve_state())["kernel_locked"] is False
        monkeypatch.setattr(main.legion_ec, "fan_table_locked", lambda: True)
        assert asyncio.run(Plugin().get_fan_curve_state())["kernel_locked"] is True

    def test_set_preset_degrades_without_raising(self, Plugin):
        st = asyncio.run(Plugin().set_fan_preset("balanced", "global", None))
        assert st["supported"] is False
        assert st["preset"] == "balanced"  # persisted even though hardware can't apply

    def test_custom_curve_survives_preset_round_trip(self, Plugin):
        report = json.loads((Path(__file__).parent / "data/fan_custom_restore.json").read_text())
        plugin = Plugin()
        custom = asyncio.run(plugin.set_fan_curve_points(report["custom_points"], "global"))
        preset = asyncio.run(plugin.set_fan_preset(report["preset"], "global"))
        assert preset["points"] == report["preset_points"]
        assert preset["custom_points"] == custom["points"]
        restored = asyncio.run(plugin.set_fan_curve_points(preset["custom_points"], "global"))
        assert restored["preset"] == "custom"
        assert restored["points"] == custom["points"]

    def test_fan_follow_global_toggle_keeps_own(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_fan_preset("balanced", "global", None))
        asyncio.run(p.set_current_game("42"))
        asyncio.run(p.set_fan_preset("performance", "game", "42"))  # own
        assert asyncio.run(p.get_fan_curve_state())["preset"] == "performance"
        st = asyncio.run(p.set_fan_follow_global(True, "42"))
        assert st["follows_global"] is True and st["preset"] == "balanced"
        st = asyncio.run(p.set_fan_follow_global(False, "42"))
        assert st["follows_global"] is False and st["preset"] == "performance"

    def test_fan_follow_own_without_profile_seeds_from_global(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_fan_preset("silent", "global", None))
        asyncio.run(p.set_current_game("99"))
        st = asyncio.run(p.set_fan_follow_global(False, "99"))
        assert st["follows_global"] is False
        assert st["has_game_profile"] is True and st["preset"] == "silent"

    def test_suggestion_unsupported_backend(self, Plugin):
        s = asyncio.run(Plugin().get_fan_suggestion("555"))
        assert s["available"] is False
        assert s["reason"] == "unsupported"


class _EcRpmBackend:
    """Stand-in for the Legion EC backend: no hwmon fan, but reads RPM over the EC."""
    supported = True
    name = "legion-go2-ec"

    def read_state(self):
        return {"supported": True, "source": self.name, "pwm_max": 255,
                "fans": [{"key": "fan", "enable": 2, "rpm": 2982, "points": []}]}

    def apply_curve_all(self, points):
        return {"ok": True, "detail": ""}

    def set_auto(self, fan_key=None):
        return {"ok": True, "detail": ""}

    def restore_auto(self):
        return {"ok": True, "detail": ""}


def test_get_fan_state_surfaces_ec_rpm_when_no_hwmon_fan(tmp_path, monkeypatch):
    # Legion Go 2: hwmon exposes no fan, but the control backend reads RPM over the
    # EC. The monitor must surface that real RPM instead of showing nothing.
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=_EcRpmBackend())
    st = asyncio.run(Plugin().get_fan_state())
    assert st["supported"] is True
    assert [f["rpm"] for f in st["fans"]] == [2982]

    def test_set_auto_degrades(self, Plugin):
        st = asyncio.run(Plugin().set_fan_auto("global", None))
        assert st["preset"] == "auto"

    def test_unknown_preset_is_noop(self, Plugin):
        st = asyncio.run(Plugin().set_fan_preset("nonsense", "global", None))
        assert st["preset"] == "auto"


# ---------------------------------------------------------------------------
# Tests: Real AsusFanCurveBackend with synthetic sysfs
# ---------------------------------------------------------------------------

class TestFanCurveRpcAsus:
    @pytest.fixture
    def asus_root(self, tmp_path):
        _make_asus_chip(str(tmp_path))
        return tmp_path

    @pytest.fixture
    def Plugin(self, asus_root, monkeypatch):
        backend = AsusFanCurveBackend(root=str(asus_root))
        assert backend.supported
        return _make_plugin_fixture(asus_root, monkeypatch, fan_ctrl_override=backend)

    def _enables(self, asus_root):
        for hwmon_dir in os.scandir(os.path.join(str(asus_root), "sys/class/hwmon")):
            d = hwmon_dir.path
            return (
                open(os.path.join(d, "pwm1_enable")).read().strip(),
                open(os.path.join(d, "pwm2_enable")).read().strip(),
            )
        return (None, None)

    def test_default_state_is_auto(self, Plugin):
        st = asyncio.run(Plugin().get_fan_curve_state())
        assert st["supported"] is True
        assert st["source"] == "asus_custom_fan_curve"
        assert st["preset"] == "auto"
        assert st["points"] is None

    def test_set_preset_applies_to_all_fans(self, Plugin, asus_root):
        st = asyncio.run(Plugin().set_fan_preset("balanced", "global", None))
        assert st["preset"] == "balanced"
        assert len(st["points"]) == 8
        assert self._enables(asus_root) == ("1", "1")  # both fans manual

    def test_set_custom_points(self, Plugin):
        pts = [[40, 0], [50, 30], [60, 60], [70, 95], [80, 135], [85, 175], [90, 215], [95, 255]]
        st = asyncio.run(Plugin().set_fan_curve_points(pts, "global", None))
        assert st["preset"] == "custom"

    def test_set_auto_returns_fans_to_firmware(self, Plugin, asus_root):
        asyncio.run(Plugin().set_fan_preset("performance", "global", None))
        st = asyncio.run(Plugin().set_fan_auto("global", None))
        assert st["preset"] == "auto"
        assert self._enables(asus_root) == ("2", "2")

    def test_game_scope_creates_profile(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_current_game("123"))
        st = asyncio.run(p.set_fan_preset("silent", "game", "123"))
        assert st["preset"] == "silent"
        assert st["has_game_profile"] is True
        assert st["appid"] == "123"
        assert st["global_preset"] == "auto"  # global untouched

    def _feed_band(self, p, appid):
        # Feed realistic 5 s samples across a 58–82 °C band. The store now DECAYS
        # old dwell with in-game time (~30 min half-life), so weighted dwell tops
        # out below wall-clock dwell — feed ~60 min of real play to clear the
        # 30-min gate. (A single huge-dt sample would just fade itself away.)
        for temp, secs in [(58, 720), (64, 720), (70, 900), (76, 720), (82, 720)]:
            for _ in range(secs // 5):
                p._telemetry.add_sample(
                    appid, {"pl1": 15, "temp_cpu": temp, "temp_gpu": temp - 4}, dt=5.0)

    def test_suggestion_available_with_good_data(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_current_game("555"))
        self._feed_band(p, "555")
        s = asyncio.run(p.get_fan_suggestion("555"))
        assert s["available"] is True
        assert s["reason"] == "ok"
        assert set(s["curves"]) == {"quiet", "balanced", "cool"}
        assert all(len(c) == 8 for c in s["curves"].values())
        assert s["minutes"] >= 30
        assert s["band"]["floor"] <= s["band"]["peak"]

    def test_suggestion_too_few_with_little_data(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_current_game("556"))
        p._telemetry.add_sample("556", {"pl1": 15, "temp_cpu": 60, "temp_gpu": 55}, dt=100)
        s = asyncio.run(p.get_fan_suggestion("556"))
        assert s["available"] is False
        assert s["reason"] == "too_few"
        assert s["minutes"] >= 1

    def test_suggestion_no_game(self, Plugin):
        s = asyncio.run(Plugin().get_fan_suggestion(None))
        assert s["available"] is False
        assert s["reason"] == "no_game"

    def test_suggestion_disabled_when_telemetry_off(self, Plugin):
        p = Plugin()
        asyncio.run(p.set_telemetry_enabled(False))
        s = asyncio.run(p.get_fan_suggestion("555"))
        assert s["available"] is False
        assert s["reason"] == "disabled"

    def test_adaptive_mode_applies_learned_curve_to_hardware(self, Plugin, asus_root):
        # Selecting Adaptive with enough real data drives the learned curve → both
        # fans flip to manual (enable=1), like any applied curve.
        p = Plugin()
        asyncio.run(p.set_current_game("555"))
        self._feed_band(p, "555")
        st = asyncio.run(p.set_fan_adaptive("game", "555"))
        assert st["preset"] == "adaptive"
        assert st["points"] is None  # adaptive stores no points (computed live)
        assert self._enables(asus_root) == ("1", "1")

    def test_adaptive_mode_no_data_stays_firmware_auto(self, Plugin, asus_root):
        # adaptive with no learned data leaves the fans on firmware auto.
        p = Plugin()
        asyncio.run(p.set_current_game("777"))
        st = asyncio.run(p.set_fan_adaptive("game", "777"))
        assert st["preset"] == "adaptive"
        assert self._enables(asus_root) == ("2", "2")

    def test_custom_points_sanitized_before_store(self, Plugin):
        # Drag every point (incl. the hottest) to 0 duty. The backend safety floor
        # must be reflected in the STORED + returned state, not just at apply time —
        # otherwise the UI would show a curve the hardware silently overrides.
        flat_zero = [[40, 0], [50, 0], [60, 0], [70, 0], [80, 0], [85, 0], [90, 0], [95, 0]]
        st = asyncio.run(Plugin().set_fan_curve_points(flat_zero, "global", None))
        assert st["preset"] == "custom"
        assert len(st["points"]) == 8
        assert st["points"][-1][1] >= 76  # hottest point floored, honestly reflected


# ---------------------------------------------------------------------------
# Tests: read-only firmware curve (MSI Claw EC) — write backend unsupported but
# the firmware curve is legible and shown informationally.
# ---------------------------------------------------------------------------

class TestFirmwareCurveReadOnly:
    def _fixture(self, tmp_path, monkeypatch, ec_reader):
        from fans.control import NullFanBackend
        Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=NullFanBackend())
        original_init = Plugin._init

        def patched_init(self):
            original_init(self)
            self._fan_ctrl = NullFanBackend()
            self._ec_curve = ec_reader

        monkeypatch.setattr(Plugin, "_init", patched_init)
        return Plugin

    def test_read_only_curve_surfaced_when_write_unsupported(self, tmp_path, monkeypatch):
        from fans.ec_curve import EcFanCurveReader

        buf = bytearray(256)
        buf[0x6A:0x70] = bytes([50, 60, 70, 80, 88, 88])
        buf[0x73:0x79] = bytes([40, 49, 58, 67, 75, 75])
        reader = EcFanCurveReader(read_bytes=lambda: bytes(buf))
        Plugin = self._fixture(tmp_path, monkeypatch, reader)

        st = asyncio.run(Plugin().get_fan_curve_state())
        assert st["supported"] is False
        assert st["firmware_points"] == [
            {"temp": 50, "pct": 40}, {"temp": 60, "pct": 49}, {"temp": 70, "pct": 58},
            {"temp": 80, "pct": 67}, {"temp": 88, "pct": 75}, {"temp": 88, "pct": 75},
        ]

    def test_no_curve_when_ec_unreadable(self, tmp_path, monkeypatch):
        from fans.ec_curve import EcFanCurveReader

        reader = EcFanCurveReader(read_bytes=lambda: None)
        Plugin = self._fixture(tmp_path, monkeypatch, reader)
        st = asyncio.run(Plugin().get_fan_curve_state())
        assert st["firmware_points"] is None

    def test_no_reader_leaves_state_unchanged(self, tmp_path, monkeypatch):
        Plugin = self._fixture(tmp_path, monkeypatch, None)
        st = asyncio.run(Plugin().get_fan_curve_state())
        assert st["firmware_points"] is None


class _ResetBackend:
    """Records calls; restore_auto returns a configurable ok so the RPC's honest
    reset_ok can be asserted both ways."""
    supported = True
    name = "legion-go-s-ec"

    def __init__(self, release_ok=True, apply_ok=True):
        self.release_ok = release_ok
        self.apply_ok = apply_ok
        self.calls = []

    def read_state(self):
        return {"supported": True, "source": self.name, "pwm_max": 255,
                "fans": [{"key": "fan", "enable": 2, "rpm": 1900, "points": []}]}

    def apply_curve_all(self, points):
        self.calls.append("apply")
        return {"ok": self.apply_ok, "detail": ""}

    def set_auto(self, fan_key=None):
        self.calls.append("set_auto")
        return {"ok": self.release_ok, "detail": ""}

    def restore_auto(self):
        self.calls.append("restore_auto")
        return {"ok": self.release_ok, "detail": ""}


def test_disabling_experimental_keeps_control_when_release_fails(tmp_path, monkeypatch):
    backend = _ResetBackend(release_ok=False)
    backend.supported = False
    backend.experimental = True
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    p._init()
    p._init = lambda: None
    p._settings["fan_experimental"] = True
    replacements = []
    main = sys.modules["main"]
    monkeypatch.setattr(
        main.fan_control,
        "select_fan_backend",
        lambda *a, **k: replacements.append(True),
    )

    st = asyncio.run(p.set_fan_experimental(False))

    assert replacements == []
    assert p._fan_ctrl is backend
    assert st["experimental_enabled"] is True


def test_deck_reset_requires_spin_when_the_curve_requests_it(tmp_path, monkeypatch):
    from fans.software_loop import SteamDeckFanBackend
    from unittest.mock import AsyncMock

    chip = tmp_path / "sys/class/hwmon/hwmon0"
    chip.mkdir(parents=True)
    _w(chip, "name", "steamdeck_hwmon")
    _w(chip, "fan1_target", "0")
    _w(chip, "fan1_input", "0")
    backend = SteamDeckFanBackend(root=str(tmp_path), temp_fn=lambda: 54.1, jupiter_ctl=lambda _: True)
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)()
    asyncio.run(plugin.set_fan_preset("performance", "global", None))
    monkeypatch.setattr(backend, "start", lambda: None)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    state = asyncio.run(plugin.reset_fan_control())
    assert not state["reset_ok"]
    assert state["backend_diagnostics"]["target"] > 3000
    assert state["backend_diagnostics"]["rpm"] == 0
    _w(chip, "fan1_input", "3400")
    assert asyncio.run(plugin.reset_fan_control())["reset_ok"]


def test_reset_fan_control_reports_release_success(tmp_path, monkeypatch):
    backend = _ResetBackend(release_ok=True)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    asyncio.run(p.set_fan_preset("performance", "global", None))
    backend.calls.clear()
    st = asyncio.run(p.reset_fan_control())
    assert "restore_auto" in backend.calls
    assert st["supported"] is True
    assert st["reset_ok"] is True


def test_reset_fan_control_reports_release_failure(tmp_path, monkeypatch):
    # The release did not land — the RPC must say so, never a fake success.
    backend = _ResetBackend(release_ok=False)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    st = asyncio.run(p.reset_fan_control())
    assert st["reset_ok"] is False


class _MalformedResetBackend(_ResetBackend):
    """restore_auto returns a malformed value (no/absent 'ok'). The RPC must not
    read that as success."""

    def __init__(self, ret):
        super().__init__()
        self._ret = ret

    def restore_auto(self):
        self.calls.append("restore_auto")
        return self._ret


@pytest.mark.parametrize("ret", [{}, None, {"detail": "x"}])
def test_reset_fan_control_malformed_release_is_not_success(tmp_path, monkeypatch, ret):
    backend = _MalformedResetBackend(ret)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    st = asyncio.run(Plugin().reset_fan_control())
    assert st["reset_ok"] is False


def test_state_resettable_true_for_software_loop_backend(tmp_path, monkeypatch):
    # A software-loop backend (Deck / EC / generic PWM) can wedge → expose a reset.
    backend = _ResetBackend()
    backend.resettable = True
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    assert asyncio.run(Plugin().get_fan_curve_state())["resettable"] is True


def test_state_resettable_false_for_hardware_curve_backend(tmp_path, monkeypatch):
    # A hardware-curve backend (ASUS/MSI) or Null doesn't wedge → no reset offered.
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch)  # NullFanBackend
    assert asyncio.run(Plugin().get_fan_curve_state())["resettable"] is False


def test_reset_fan_control_reestablishes_the_stored_curve(tmp_path, monkeypatch):
    # After releasing, the reset must re-apply the stored curve (awaited), not just
    # release — otherwise a manual curve would silently drop to firmware auto.
    backend = _ResetBackend(release_ok=True)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    asyncio.run(p.set_fan_preset("performance", "global", None))
    backend.calls.clear()
    asyncio.run(p.reset_fan_control())
    assert "restore_auto" in backend.calls
    assert "apply" in backend.calls  # stored curve re-established


def test_reset_ok_false_when_reapply_refuses(tmp_path, monkeypatch):
    # Released fine, but the stored curve couldn't be re-established → reset_ok must
    # be False, so "Control reiniciado" never shows on a still-wedged fan.
    backend = _ResetBackend(release_ok=True, apply_ok=False)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    asyncio.run(p.set_fan_preset("performance", "global", None))  # a curve profile
    st = asyncio.run(p.reset_fan_control())
    assert st["reset_ok"] is False


class _MalformedReapplyBackend(_ResetBackend):
    def apply_curve_all(self, points):
        self.calls.append("apply")
        return {}  # malformed: no "ok" key


def test_reset_ok_false_when_reapply_malformed(tmp_path, monkeypatch):
    # A malformed re-apply response (no "ok") must not ride an optimistic default.
    backend = _MalformedReapplyBackend(release_ok=True)
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=backend)
    p = Plugin()
    asyncio.run(p.set_fan_preset("performance", "global", None))
    st = asyncio.run(p.reset_fan_control())
    assert st["reset_ok"] is False


def _settle(plugin):
    """Wait for the fan reapply that set_ui_module queued on the serial apply executor."""
    executor = getattr(plugin, "_apply_executor", None)
    if executor is not None:
        executor.submit(lambda: None).result(timeout=10)


class _CountingFan:
    supported = True
    name = "counting"
    _owns_fan = False

    def __init__(self):
        self.restores = 0
        self.curves = 0

    def restore_auto(self):
        self.restores += 1
        return {"ok": True}

    def apply_curve(self, points):
        self.curves += 1
        return {"ok": True}

    def read_state(self):
        return {"fans": []}


def test_disabled_fan_control_releases_once_and_then_stops_writing(tmp_path, monkeypatch):
    fan = _CountingFan()
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=fan)
    plugin = Plugin()
    plugin._init()

    asyncio.run(plugin.set_ui_module("fanControl", True))

    _settle(plugin)
    first = fan.restores
    for _ in range(3):
        plugin._reapply_fans_sync()

    assert first == 1
    assert fan.restores == 1


def test_fan_control_disabled_before_start_is_never_written(tmp_path, monkeypatch):
    fan = _CountingFan()
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=fan)
    plugin = Plugin()
    plugin._init()
    plugin._settings["disabled_modules"] = ["fanControl"]

    plugin._reapply_fans_sync()

    assert fan.restores == 0


def test_reenabling_fan_control_releases_again_on_the_next_disable(tmp_path, monkeypatch):
    fan = _CountingFan()
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=fan)
    plugin = Plugin()
    plugin._init()

    asyncio.run(plugin.set_ui_module("fanControl", True))

    _settle(plugin)
    first = fan.restores
    asyncio.run(plugin.set_ui_module("fanControl", False))
    _settle(plugin)
    asyncio.run(plugin.set_ui_module("fanControl", True))
    _settle(plugin)
    plugin._reapply_fans_sync()

    assert first == 1
    assert fan.restores == 2
    assert plugin._settings["fan_release_pending"] is False


def test_shutdown_leaves_fans_alone_while_fan_control_is_off(tmp_path, monkeypatch):
    fan = _CountingFan()
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=fan)
    plugin = Plugin()
    plugin._init()
    asyncio.run(plugin.set_ui_module("fanControl", True))
    _settle(plugin)
    released = fan.restores

    plugin._perform_shutdown_handoff("unload")

    assert fan.restores == released


def test_release_interrupted_before_a_restart_is_retried_at_start(tmp_path, monkeypatch):
    fan = _CountingFan()
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=fan)
    plugin = Plugin()
    plugin._init()
    plugin._settings["disabled_modules"] = ["fanControl"]
    plugin._settings["fan_release_pending"] = True

    plugin._reapply_fans_sync()
    plugin._reapply_fans_sync()

    assert fan.restores == 1
    assert plugin._settings["fan_release_pending"] is False


def test_a_backend_that_cannot_release_does_not_keep_retrying(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=NullFanBackend())
    plugin = Plugin()
    plugin._init()

    asyncio.run(plugin.set_ui_module("fanControl", True))

    _settle(plugin)

    assert plugin._settings["fan_release_pending"] is False


def test_a_failed_ps5_release_stays_pending(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=NullFanBackend())
    plugin = Plugin()
    plugin._init()
    plugin._ps5_fan = types.SimpleNamespace(release=lambda: {"ok": False})
    plugin._restore_fans_safe = lambda: False

    asyncio.run(plugin.set_ui_module("fanControl", True))

    _settle(plugin)

    assert plugin._settings["fan_release_pending"] is True


def test_a_successful_ps5_release_clears_the_pending_hand_back(tmp_path, monkeypatch):
    Plugin = _make_plugin_fixture(tmp_path, monkeypatch, fan_ctrl_override=NullFanBackend())
    plugin = Plugin()
    plugin._init()
    released = []
    plugin._ps5_fan = types.SimpleNamespace(release=lambda: released.append(1) or {"ok": True})
    plugin._settings["ps5_fan_target_c"] = 70

    asyncio.run(plugin.set_ui_module("fanControl", True))

    _settle(plugin)
    plugin._reapply_fans_sync()

    assert plugin._settings["fan_release_pending"] is False
    assert len(released) == 1


def test_a_curve_dropped_by_a_profile_change_is_written_again(tmp_path, monkeypatch):
    from test_fan_control import _make_asus_chip, _r, _w

    chip = _make_asus_chip(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, AsusFanCurveBackend(str(tmp_path / "root")))()
    asyncio.run(plugin.set_fan_preset("performance", "global"))
    applied = []
    reapply = plugin._reapply_fans_sync
    monkeypatch.setattr(plugin, "_reapply_fans_sync", lambda: applied.append(1) or reapply())

    plugin._restore_lost_fan_curve(now=100.0)
    assert applied == []

    # asus-wmi does this to both fans on every platform profile change.
    for at in (200.0, 205.0, 210.0):
        _w(chip, "pwm1_enable", "2")
        _w(chip, "pwm2_enable", "2")
        plugin._restore_lost_fan_curve(now=at)
    # 205 is right after a loss at 200 and waits 10 s from there on: 210 is left for later.
    assert len(applied) == 2
    plugin._restore_lost_fan_curve(now=215.0)
    assert len(applied) == 3
    assert (_r(chip, "pwm1_enable"), _r(chip, "pwm2_enable")) == ("1", "1")

    asyncio.run(plugin.set_fan_auto("global"))
    plugin._restore_lost_fan_curve(now=5000.0)
    assert _r(chip, "pwm1_enable") == "2"


def test_panels_own_profile_changes_never_delay_the_curve(tmp_path, monkeypatch):
    from tdp import profile_writes
    from test_fan_control import _make_asus_chip, _r, _w

    chip = _make_asus_chip(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, AsusFanCurveBackend(str(tmp_path / "root")))()
    asyncio.run(plugin.set_fan_preset("performance", "global"))

    def lose(at, own):
        _w(chip, "pwm1_enable", "2")
        _w(chip, "pwm2_enable", "2")
        if own:
            profile_writes.note()
        plugin._restore_lost_fan_curve(now=at)
        return _r(chip, "pwm1_enable") == "1"

    assert all(lose(100.0 + step, own=True) for step in range(8))
    assert lose(109.0, own=False)
    # Another program right after: that one does wait, and Panel's own change does not wait for it.
    assert not lose(110.0, own=False)
    assert lose(111.0, own=True)
    assert not lose(112.0, own=False)
    assert lose(114.0, own=False)
    assert plugin._fan_curve_wait_s == 10.0


def test_the_curve_is_back_as_soon_as_a_tdp_command_moved_the_profile(tmp_path, monkeypatch):
    from tdp import profile_writes
    from test_fan_control import _make_asus_chip, _r, _w

    chip = _make_asus_chip(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, AsusFanCurveBackend(str(tmp_path / "root")))()
    asyncio.run(plugin.set_fan_preset("performance", "global"))

    def command(moves_profile):
        _w(chip, "pwm1_enable", "2")
        if moves_profile:
            profile_writes.note()
        return "applied"

    monkeypatch.setattr(plugin, "_run_tdp_command", command)
    assert plugin._execute_tdp_command(True) == "applied" and _r(chip, "pwm1_enable") == "1"
    assert plugin._execute_tdp_command(False) == "applied" and _r(chip, "pwm1_enable") == "2"


def test_a_split_curve_that_could_not_be_recovered_is_tried_again_later(tmp_path, monkeypatch):
    from test_fan_control import _make_asus_chip, _r, _w

    chip = _make_asus_chip(str(tmp_path / "root"))
    backend = AsusFanCurveBackend(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, backend)()
    plugin._init()
    points = [[40, 45], [45, 75], [50, 105], [60, 145], [70, 185], [80, 220], [85, 245], [90, 255]]
    monkeypatch.setattr(plugin._fan_curves, "effective", lambda _appid: {
        "split": True, "split_preset": "custom", "points_by_channel": {"cpu": points, "gpu": points},
    })
    assert plugin._reapply_fans_sync()
    _w(chip, "pwm1_enable", "2")
    _w(chip, "pwm2_enable", "2")
    tries = []
    with monkeypatch.context() as failing:
        failing.setattr(backend, "_table_matches", lambda index, _points: tries.append(index) and False)
        for at in (100.0, 104.0, 105.0, 110.0, 115.0):
            plugin._restore_lost_fan_curve(now=at)
    assert len(tries) == 3  # at 100, then 5 s and 10 s later
    assert _r(chip, "pwm1_enable") == "2"

    plugin._restore_lost_fan_curve(now=135.0)
    assert (_r(chip, "pwm1_enable"), _r(chip, "pwm2_enable")) == ("1", "1")
    plugin._restore_lost_fan_curve(now=1000.0)
    assert plugin._fan_curve_owed is False


def test_the_curve_is_left_to_the_firmware_while_one_of_its_modes_is_on(tmp_path, monkeypatch):
    from tdp import profile_writes
    from test_fan_control import _make_asus_chip, _r, _w

    chip = _make_asus_chip(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, AsusFanCurveBackend(str(tmp_path / "root")))()
    asyncio.run(plugin.set_fan_preset("performance", "global"))
    plugin._device = dataclasses.replace(plugin._device, firmware_modes=True)
    plugin._settings["firmware_mode"] = "performance"
    _w(chip, "pwm1_enable", "2")
    profile_writes.note()
    plugin._restore_lost_fan_curve(now=100.0)
    assert _r(chip, "pwm1_enable") == "2"

    plugin._settings["firmware_mode"] = "custom"
    plugin._restore_lost_fan_curve(now=101.0)
    assert _r(chip, "pwm1_enable") == "1"


def test_a_split_curve_refused_when_first_applied_is_tried_again(tmp_path, monkeypatch):
    from test_fan_control import _make_asus_chip, _r

    chip = _make_asus_chip(str(tmp_path / "root"))
    backend = AsusFanCurveBackend(str(tmp_path / "root"))
    plugin = _make_plugin_fixture(tmp_path, monkeypatch, backend)()
    plugin._init()
    points = [[40, 45], [45, 75], [50, 105], [60, 145], [70, 185], [80, 220], [85, 245], [90, 255]]
    monkeypatch.setattr(plugin._fan_curves, "effective", lambda _appid: {
        "split": True, "split_preset": "custom", "points_by_channel": {"cpu": points, "gpu": points},
    })
    with monkeypatch.context() as failing:
        failing.setattr(backend, "_table_matches", lambda _index, _points: False)
        assert not plugin._reapply_fans_sync()
    assert _r(chip, "pwm1_enable") == "2"

    plugin._restore_lost_fan_curve(now=100.0)
    assert (_r(chip, "pwm1_enable"), _r(chip, "pwm2_enable")) == ("1", "1")
