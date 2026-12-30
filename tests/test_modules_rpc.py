import asyncio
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
from tdp_profiles import ProfileStore


def _plugin():
    p = main.Plugin.__new__(main.Plugin)
    p._tdp_profiles = ProfileStore("/nonexistent/tdp.json", 15)
    p._settings = {"disabled_modules": [], "tdp_control_enabled": True, "telemetry_enabled": True}
    p._init = lambda: None
    p._save = p._save_or_retry = lambda: None
    p._reapply_all = lambda on_ac=None: None
    p._sync_sampler = lambda: None
    return p


def test_set_generic_module_persists():
    p = _plugin()
    out = asyncio.run(p.set_ui_module("fans", True))
    assert "fans" in out["disabled"]
    assert p._settings["disabled_modules"] == ["fans"]
    out = asyncio.run(p.set_ui_module("fans", False))
    assert "fans" not in out["disabled"]


def test_set_power_routes_to_tdp_control():
    p = _plugin()
    asyncio.run(p.set_ui_module("power", True))
    assert p._settings["tdp_control_enabled"] is False


def test_set_learning_routes_to_telemetry():
    p = _plugin()
    asyncio.run(p.set_ui_module("learning", True))
    assert p._settings["telemetry_enabled"] is False


def test_unknown_module_is_noop():
    p = _plugin()
    out = asyncio.run(p.set_ui_module("bogus", True))
    assert out["disabled"] == []
    assert p._settings["disabled_modules"] == []


def test_reset_modules_clears_layout_but_keeps_functional_switches():
    # A layout reset re-shows hidden tabs but must not flip TDP control / telemetry.
    p = _plugin()
    p._settings = {"disabled_modules": ["fans", "display"], "tdp_control_enabled": False, "telemetry_enabled": False}
    reapplied = []
    p._reapply_all = lambda on_ac=None: reapplied.append(1)
    out = asyncio.run(p.reset_modules())
    # Layout cleared, but the functional switches stay off, so their folds remain.
    assert set(out["disabled"]) == {"power", "learning"}
    assert p._settings["disabled_modules"] == []
    assert p._settings["tdp_control_enabled"] is False  # untouched
    assert p._settings["telemetry_enabled"] is False    # untouched
    assert len(reapplied) == 1  # a single re-apply, not one per module


def test_get_ui_modules_reports_full_set():
    p = _plugin()
    p._settings = {"disabled_modules": ["display"], "tdp_control_enabled": False, "telemetry_enabled": True}
    out = asyncio.run(p.get_ui_modules())
    assert set(out["disabled"]) == {"display", "power"}
