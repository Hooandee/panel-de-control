import asyncio
import sys
import types

import pytest

if "decky" not in sys.modules:
    decky = types.ModuleType("decky")
    decky.DECKY_PLUGIN_SETTINGS_DIR = "/tmp"
    decky.DECKY_USER_HOME = "/tmp"
    decky.DECKY_USER = "deck"
    decky.logger = types.SimpleNamespace(info=lambda *a, **k: None,
                                         warning=lambda *a, **k: None,
                                         error=lambda *a, **k: None)
    sys.modules["decky"] = decky

import main


def _plugin(shutting_down, error):
    plugin = main.Plugin.__new__(main.Plugin)
    plugin._shutting_down = shutting_down

    async def startup():
        raise error

    plugin._startup = startup
    return plugin


def test_a_shutdown_during_startup_stops_without_a_traceback():
    asyncio.run(_plugin(True, RuntimeError("plugin_shutting_down"))._main())


def test_real_startup_errors_still_surface():
    with pytest.raises(RuntimeError):
        asyncio.run(_plugin(False, RuntimeError("plugin_shutting_down"))._main())
    with pytest.raises(RuntimeError):
        asyncio.run(_plugin(True, RuntimeError("boom"))._main())


def test_startup_retires_older_copies_before_touching_hardware(monkeypatch):
    class HardwareReached(Exception):
        pass

    def hardware():
        raise HardwareReached

    roots = []
    monkeypatch.setattr(main.self_updater, "retire_older_copies", lambda root: roots.append(root) or [])
    plugin = main.Plugin.__new__(main.Plugin)
    plugin._configured_analytics_token = lambda: None
    plugin._start_journal = plugin._init = plugin._ensure_apply_executor = lambda: None
    plugin._monitor_only_power_fans = hardware

    with pytest.raises(HardwareReached):
        asyncio.run(plugin._startup())

    assert roots == [plugin._decky_plugins_root()]
