import asyncio
import importlib
import pathlib
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def Plugin(tmp_path, monkeypatch):
    """Pattern for unit-testing RPC methods off-device. main.py imports `decky` at
    top level and reads decky.DECKY_PLUGIN_SETTINGS_DIR, so inject a fake `decky`
    module pointing settings at a tmp dir BEFORE importing main. Async methods are
    driven with asyncio.run() (no pytest-asyncio needed)."""
    fake = types.ModuleType("decky")
    fake.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake.DECKY_USER = "deck"
    fake.logger = types.SimpleNamespace(
        info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None
    )
    monkeypatch.setitem(sys.modules, "decky", fake)
    monkeypatch.syspath_prepend(str(ROOT))
    main = importlib.reload(importlib.import_module("main"))
    return main.Plugin


@pytest.mark.parametrize("consent,token", [("0", "phc_test"), ("1", "phx_personal"), ("1", "")])
def test_analytics_respects_override_and_requires_project_token(Plugin, monkeypatch, tmp_path, consent, token):
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", consent)
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", token)
    plugin = Plugin()
    assert not asyncio.run(plugin.product_analytics_enabled())
    assert asyncio.run(plugin.record_product_events([["section_viewed", "power", 0]])) == "disabled"
    assert not (tmp_path / "analytics-id").exists()
    assert not asyncio.run(plugin.set_product_analytics(False))
    assert not asyncio.run(plugin.set_product_analytics(True))
    monkeypatch.delenv("PDC_ANALYTICS_OPT_IN", raising=False)
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    assert not asyncio.run(Plugin().product_analytics_enabled())


def test_analytics_startup_recovers_without_public_empty_batch(Plugin, tmp_path, monkeypatch):
    from unittest.mock import Mock

    import product_analytics
    from analytics_queue import AnalyticsQueue

    async def exercise():
        plugin = Plugin()
        monkeypatch.setattr(plugin, "_configured_analytics_token", lambda: True)
        sender = Mock()
        client = types.SimpleNamespace(sender=sender)
        monkeypatch.setattr(product_analytics, "start", lambda *args: client)
        queue = AnalyticsQueue(tmp_path)
        queue.append([{"event": "operation_failed", "timestamp": "2026-01-01T10:00:00Z",
                       "properties": {}}], 1000)
        assert await plugin.product_analytics_enabled()
        await plugin._analytics_task
        sender.wake.assert_called_once_with()
        assert await plugin.record_product_events([]) == "disabled"

    asyncio.run(exercise())


def test_direct_opt_in_after_restart_purges_revoked_data(Plugin, tmp_path, monkeypatch):
    from analytics_queue import AnalyticsQueue

    async def exercise():
        plugin = Plugin()
        monkeypatch.setattr(plugin, "_configured_analytics_token", lambda: True)
        queue = AnalyticsQueue(tmp_path)
        queue.append([{"event": "operation_failed", "timestamp": "2026-01-01T10:00:00Z",
                       "properties": {}}], 1000)
        (tmp_path / "analytics-disabled").touch()
        queue.active.mkdir()
        stray = queue.path / "stray.bin"
        stray.touch()
        assert await plugin.set_product_analytics(True)
        assert list(queue.path.iterdir()) == [stray]
        assert queue.peek(1001) is None

    asyncio.run(exercise())


def test_analytics_preference_and_worker_burst_do_not_block_decky(Plugin, monkeypatch):
    import threading
    from pathlib import Path
    from unittest.mock import Mock

    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    original = Path.lstat
    reads = []

    def observe(path):
        reads.append(threading.current_thread())
        return original(path)

    async def exercise():
        plugin = Plugin()
        monkeypatch.setattr(Path, "lstat", observe)
        assert all(await asyncio.gather(*(plugin.product_analytics_enabled() for _ in range(8))))
        assert len(reads) == 1 and reads[0] != threading.current_thread()
        loop = asyncio.get_running_loop()
        wake = Mock(wraps=loop.call_soon_threadsafe)
        monkeypatch.setattr(loop, "call_soon_threadsafe", wake)
        for _ in range(500):
            plugin._health_signal("loop_blocked")
        assert wake.call_count == 1
        assert not await plugin.set_product_analytics(False)
        assert await plugin.set_product_analytics(True)
        send = Mock()
        monkeypatch.setattr(plugin, "_queue_product_events", send)
        plugin._health_signal("panel_update_staged")
        await asyncio.sleep(0)
        assert [e[1] for e in send.call_args.args[0]] == ["panel_update_staged"]

    asyncio.run(exercise())


def test_failed_opt_out_can_be_retried_without_reenabling(Plugin, monkeypatch, tmp_path):
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    async def exercise():
        plugin = Plugin()
        assert await plugin.product_analytics_enabled()
        with monkeypatch.context() as patch:
            def no_space(*args, **kwargs):
                raise OSError("disk full")

            patch.setattr(type(tmp_path), "touch", no_space)
            with pytest.raises(OSError):
                await plugin.set_product_analytics(False)
        assert not await plugin.product_analytics_enabled()
        assert await plugin.product_analytics_pending_disable()
        assert not await plugin.set_product_analytics(False)
        assert not await plugin.product_analytics_pending_disable()
        assert not await Plugin().product_analytics_enabled()

    asyncio.run(exercise())


def test_cached_failure_is_not_new_activity_after_opt_in(Plugin, monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    updater = sys.modules["main"].self_updater
    monkeypatch.setattr(updater, "_cache", None)
    monkeypatch.setattr(updater, "_http_get", Mock(side_effect=OSError()))
    monkeypatch.setattr(updater, "_redirect_target", Mock(side_effect=OSError()))

    async def exercise():
        plugin = Plugin()
        monkeypatch.setattr(plugin, "_init", lambda: None)
        signal = Mock()
        monkeypatch.setattr(plugin, "_health_signal", signal)
        assert not await plugin.set_product_analytics(False)
        assert (await plugin.check_update())["error"]
        signal.reset_mock()
        assert await plugin.set_product_analytics(True)
        assert (await plugin.check_update())["error"]
        signal.assert_not_called()
        assert (await plugin.check_update(force=True))["error"]
        signal.assert_called_once_with("panel_update_check_failed")

    asyncio.run(exercise())


def test_update_finishing_after_opt_in_does_not_replay_disabled_activity(Plugin, monkeypatch):
    import threading
    from unittest.mock import Mock

    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    started, release = threading.Event(), threading.Event()

    def install():
        started.set()
        assert release.wait(3)
        return {"ok": True}

    async def exercise():
        plugin = Plugin()
        send = Mock()
        monkeypatch.setattr(plugin, "_init", lambda: None)
        monkeypatch.setattr(plugin, "_queue_product_events", send)
        monkeypatch.setattr(sys.modules["main"].self_updater, "install", install)
        assert not await plugin.set_product_analytics(False)
        task = asyncio.create_task(plugin.install_update())
        try:
            assert await asyncio.to_thread(started.wait, 1)
            assert await plugin.set_product_analytics(True)
        finally:
            release.set()
        assert (await task)["ok"]
        await asyncio.sleep(0)
        send.assert_not_called()
        assert (await plugin.install_update())["ok"]
        await asyncio.sleep(0)
        assert send.call_args.args[0][0][1] == "panel_update_staged"

    asyncio.run(exercise())


def test_analytics_reenable_after_cancelling_before_first_delivery(Plugin, monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    async def exercise():
        plugin = Plugin()
        assert await plugin.record_product_events([["section_viewed", "power", 0]]) == "queued"
        assert not await plugin.set_product_analytics(False)
        assert await plugin.set_product_analytics(True)
        client = AsyncMock()
        plugin._product_analytics = client
        fresh = [["section_viewed", "settings", 0]]
        assert await plugin.record_product_events(fresh) == "queued"
        await asyncio.sleep(0)
        client.deliver.assert_awaited_once()
        assert client.deliver.await_args.args[0] == fresh

    asyncio.run(exercise())


def test_analytics_default_and_persistent_opt_out_cancel_pending_work(Plugin, monkeypatch):
    monkeypatch.delenv("PDC_ANALYTICS_OPT_IN", raising=False)
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    async def exercise():
        plugin = Plugin()
        assert await plugin.product_analytics_enabled()
        plugin._analytics_task = asyncio.create_task(asyncio.sleep(60))
        plugin._analytics_loop = asyncio.get_running_loop()
        plugin._queue_health("theme_viewport_gap", 1)
        assert not await plugin.set_product_analytics(False)
        assert plugin._analytics_task.cancelled()
        assert not plugin._health_pending
        restarted = Plugin()
        assert not await restarted.product_analytics_enabled()
        assert await restarted.record_product_events([["section_viewed", "home", 0]]) == "disabled"
        assert await restarted.set_product_analytics(True)
        assert await Plugin().product_analytics_enabled()

    asyncio.run(exercise())


def test_report_links_only_opted_in_installation_to_filtered_events(Plugin, monkeypatch, tmp_path):
    import hashlib
    import json
    from unittest.mock import AsyncMock

    import product_analytics

    plugin = Plugin()
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    def report():
        return plugin._assemble_report([], "private", "/home/deck", "host", {})["environment"]

    assert asyncio.run(plugin.product_analytics_enabled())
    early = report()
    for theme in ("hooandee-duo", "hooandee-vida", "private"):
        folder = tmp_path / theme
        folder.mkdir()
        (folder / "panel-theme.json").write_text(json.dumps({"catalogId": theme}))
        (folder / "theme.json").write_text(json.dumps({"version": "0.9.0" if theme == "hooandee-duo" else "private"}))
        (folder / "config_USER.json").write_text(json.dumps({"active": theme != "hooandee-vida"}))
    send = AsyncMock()
    plugin._product_analytics = product_analytics.Analytics(tmp_path, send, tmp_path)
    asyncio.run(plugin._product_analytics.deliver([["section_viewed", "themes", 0]], 1700000000))
    props = send.await_args.args[0][0]["properties"]
    assert props["active_themes"] == ["hooandee-duo"]
    assert props["active_theme_versions"] == ["hooandee-duo@0.9.0"]
    assert props["installed_themes"] == ["hooandee-duo", "hooandee-vida"]
    assert "private" not in json.dumps(props)

    assert early["support_ref"] == report()["support_ref"] == props["support_ref"]
    assert "analytics_last_session" not in early
    assert report()["analytics_last_session"] == "session_" + hashlib.sha256(props["$session_id"].encode()).hexdigest()[:32]
    assert props["$session_id"] not in json.dumps(report())
    assert report()["analytics_environment"] == props["environment"]
    assert props["themes_observed_at"] >= send.await_args.args[0][0]["timestamp"]
    assert props["$set"]["active_themes"] == ["hooandee-duo"]
    asyncio.run(plugin._product_analytics.deliver([["section_viewed", "power", 0]], 1700000001))
    navigation = send.await_args.args[0][0]["properties"]
    assert navigation["section"] == "power"
    assert not {"$set", "installed_themes", "themes_observed_at", "active_theme_versions"} & navigation.keys()
    for theme in ("hooandee-duo", "hooandee-vida"):
        (tmp_path / theme / "config_USER.json").write_text(json.dumps({"active": theme == "hooandee-vida"}))
    asyncio.run(plugin._product_analytics.deliver([["theme_activated", "hooandee-vida", 0]], 1700000002))
    assert send.await_args.args[0][0]["properties"]["$set"]["active_themes"] == ["hooandee-vida"]
    (tmp_path / "hooandee-vida/config_USER.json").write_text('{"active": false}')
    asyncio.run(plugin._product_analytics.deliver([["theme_deactivated", "hooandee-vida", 0]], 1700000003))
    assert send.await_args.args[0][0]["properties"]["$set"]["active_themes"] == []
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "0")
    assert "support_ref" not in report()
    assert "analytics_last_session" not in report()


def test_staged_update_without_journal_reports_loaded_version(Plugin, monkeypatch, tmp_path):
    from unittest.mock import AsyncMock
    import product_analytics

    main = sys.modules["main"]
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    monkeypatch.setattr(main, "read_version", lambda: "0.111.0")
    send = AsyncMock()
    monkeypatch.setattr(product_analytics, "start", lambda directory, token, themes, device, version, first:
                        product_analytics.Analytics(tmp_path, send, running_version=version))

    async def exercise():
        plugin = Plugin()
        plugin._start_journal()
        assert await plugin.product_analytics_enabled()
        monkeypatch.setattr(product_analytics, "read_version", lambda: "0.111.1")
        plugin._health_signal("panel_update_staged")
        await asyncio.sleep(0)
        await plugin._analytics_task
        assert send.await_args.args[0][0]["properties"]["app_version"] == "0.111.0"

    asyncio.run(exercise())


def test_staged_update_flushes_before_restart_and_keeps_observation_time(Plugin, monkeypatch):
    import time
    from unittest.mock import Mock

    async def exercise():
        plugin = Plugin()
        plugin._analytics_loop = asyncio.get_running_loop()
        send = Mock()
        monkeypatch.setattr(plugin, "_queue_product_events", send)
        plugin._queue_health("loop_blocked", time.time() - 6)
        plugin._queue_health("loop_recovered")
        plugin._queue_health("loop_blocked")
        plugin._queue_health("loop_blocked")
        for state in ("entered", "left", "entered"):
            plugin._queue_health(state, event="game_context")
        plugin._queue_health("panel_update_staged")
        events = send.call_args.args[0]
        assert [event[1] for event in events] == [
            "loop_blocked", "loop_recovered", "loop_blocked", "entered", "left", "entered", "panel_update_staged"
        ]
        assert events[0][2] - events[1][2] >= 5999

    asyncio.run(exercise())


def test_health_during_send_is_bounded_and_keeps_navigation_session(Plugin, monkeypatch, tmp_path):
    import product_analytics

    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    async def exercise():
        plugin = Plugin()
        batches = []

        async def send(batch):
            batches.append(batch)
            if len(batches) == 1:
                for _ in range(500):
                    plugin._queue_health("tdp_rejected")
                plugin._queue_health("private")
                plugin._health_timer.cancel()
                plugin._flush_health()

        plugin._analytics_loop = asyncio.get_running_loop()
        plugin._product_analytics = product_analytics.Analytics(tmp_path, send, device="legion_go_s")
        await plugin.record_product_events([["section_viewed", "power", 0]])
        await plugin._analytics_task
        if plugin._analytics_task:
            await plugin._analytics_task
        await plugin.record_product_events([["section_viewed", "home", 12000]])
        await plugin._analytics_task
        assert [len(batch) for batch in batches] == [1, 1, 1]
        assert batches[1][0]["properties"]["signal"] == "tdp_rejected"
        assert batches[1][0]["properties"]["device_profile"] == "legion_go_s"
        assert batches[0][0]["properties"]["$set"]["name"].startswith("Legion Go S · ")
        assert "$set" not in batches[1][0]["properties"]
        assert len({batch[0]["properties"]["$session_id"] for batch in batches}) == 1

    asyncio.run(exercise())


def test_analytics_init_does_not_block_other_rpcs(Plugin, monkeypatch):
    import threading

    import product_analytics

    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    release = threading.Event()
    started = threading.Event()

    def blocked(directory, token, themes, device, running_version, first_start):
        started.set()
        assert release.wait(3)
        raise OSError("no access")

    monkeypatch.setattr(product_analytics, "start", blocked)

    async def exercise():
        plugin = Plugin()
        assert await plugin.product_analytics_enabled()
        assert not started.is_set()
        assert await plugin.record_product_events([["section_viewed", "power", 0]]) == "queued"
        loading = plugin._analytics_task
        try:
            assert await asyncio.to_thread(started.wait, 1)
            assert not loading.done()
            assert await plugin.get_version()
        finally:
            release.set()
        await loading
        assert not await plugin.product_analytics_enabled()
        assert await plugin.get_version()

    asyncio.run(exercise())


def test_stalled_analytics_cannot_accumulate_tasks_or_delay_unload(Plugin, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")

    async def exercise():
        plugin = Plugin()
        entered = asyncio.Event()

        async def stalled(events, now):
            entered.set()
            await asyncio.Event().wait()

        closed = asyncio.Event()
        plugin._product_analytics = types.SimpleNamespace(deliver=stalled, close=closed.set)
        for name in ("_shutdown_hardware", "_stop_journal"):
            monkeypatch.setattr(plugin, name, Mock())
        for name in ("_stop_kiosk", "_stop_pixel", "_stop_remote_access", "_stop_steam_inventory_compat"):
            monkeypatch.setattr(plugin, name, AsyncMock())
        events = [["section_viewed", "themes", 0]]
        await plugin.record_product_events(events)
        await asyncio.wait_for(entered.wait(), 1)
        delivery = plugin._analytics_task
        assert await plugin.record_product_events(events) == "queued"
        for _ in range(500):
            assert await plugin.record_product_events(events) == "busy"
        assert await plugin.get_version()
        await asyncio.wait_for(plugin._unload(), 1)
        # The mocked shutdown hooks may all finish without yielding to the cancelled task.
        await asyncio.sleep(0)
        assert plugin._analytics_task is None
        assert delivery.cancelled()
        assert closed.is_set()
        assert await plugin.record_product_events(events) == "disabled"

    asyncio.run(exercise())


def test_offline_report_save_runs_outside_rpc_loop(Plugin, monkeypatch):
    import threading
    from unittest.mock import AsyncMock
    from pdc_report import client

    plugin = Plugin()
    monkeypatch.setattr(plugin, "_init", lambda: None)
    monkeypatch.setattr(plugin, "_build_report_bundle", AsyncMock(return_value={}))
    monkeypatch.setattr(client, "submit", lambda *_: {"ok": False, "error": "offline"})
    rpc_thread = threading.get_ident()

    def save(*args):
        assert threading.get_ident() != rpc_thread
        return "saved.json"

    monkeypatch.setattr(client, "save_local", save)
    result = asyncio.run(plugin.submit_report())
    assert result == {"ok": False, "error": "offline", "saved_path": "saved.json"}


def test_get_version_returns_package_version(Plugin):
    import json
    pkg = json.loads((ROOT / "package.json").read_text())
    p = Plugin()
    assert asyncio.run(p.get_version()) == pkg["version"]


def test_get_device_returns_detected_profile(Plugin, monkeypatch):
    import device_registry
    import main
    from device_profiles import DEVICE_TABLE
    ally_x = next(p for p in DEVICE_TABLE if p.key == "rog_ally_x")
    monkeypatch.setattr(device_registry, "detect", lambda product_name=None: ally_x)
    # get_device surfaces the REAL silicon name (read_cpu_model → /proc/cpuinfo),
    # falling back to the profile's table chip when the kernel exposes nothing. Pin
    # the reader off so the test is host-independent: a CI runner reports its own CPU
    # (e.g. "AMD EPYC 7763"), which would otherwise fail this assertion.
    monkeypatch.setattr(main, "read_cpu_model", lambda: None)
    p = Plugin()
    dev = asyncio.run(p.get_device())
    assert dev["key"] == "rog_ally_x"
    assert dev["display_name"] == "ROG Ally X"
    assert dev["chip"] == "AMD Z1 Extreme"
    assert dev["vendor"] == "amd"
    assert dev["tdp_max"] == 25
    assert dev["tdp_max_charger"] == 30
    assert dev["is_generic"] is False
    assert dev["experimental"] is False


def test_get_device_surfaces_experimental_flag(Plugin, monkeypatch):
    import device_registry
    import main
    from device_profiles import DEVICE_TABLE
    apex = next(p for p in DEVICE_TABLE if p.key == "onexplayer_apex")
    monkeypatch.setattr(device_registry, "detect", lambda product_name=None: apex)
    monkeypatch.setattr(main, "read_cpu_model", lambda: None)
    dev = asyncio.run(Plugin().get_device())
    assert dev["key"] == "onexplayer_apex"
    assert dev["experimental"] is True
    assert dev["is_generic"] is False


def test_theme_device_key_uses_only_the_loaded_profile(Plugin, monkeypatch):
    from device_profiles import DEVICE_TABLE, GENERIC

    def unexpected_init():
        pytest.fail("theme profile lookup must not initialize the plugin")

    plugin = Plugin()
    monkeypatch.setattr(plugin, "_init", unexpected_init)

    assert asyncio.run(plugin.get_theme_device_profile_key()) is None

    plugin._device = next(profile for profile in DEVICE_TABLE if profile.key == "onexplayer_apex")
    assert asyncio.run(plugin.get_theme_device_profile_key()) == "onexplayer_apex"

    plugin._device = GENERIC
    assert asyncio.run(plugin.get_theme_device_profile_key()) is None


def test_get_device_hides_unvalidated_experimental_ac_unlock(Plugin, monkeypatch):
    import device_registry
    import main
    from device_profiles import DEVICE_TABLE

    mini = next(p for p in DEVICE_TABLE if p.key == "gpd_win_mini_2025")
    monkeypatch.setattr(device_registry, "detect", lambda product_name=None: mini)
    monkeypatch.setattr(main, "read_cpu_model", lambda: None)

    dev = asyncio.run(Plugin().get_device())

    assert dev["tdp_max_charger"] == 35
    assert dev["experimental_tdp_max_ac"] is None


def test_telemetry_enabled_default_true(Plugin):
    p = Plugin()
    assert asyncio.run(p.get_telemetry_enabled()) is True


def test_set_telemetry_enabled_persists(Plugin):
    p = Plugin()
    assert asyncio.run(p.set_telemetry_enabled(False)) is False
    assert asyncio.run(p.get_telemetry_enabled()) is False
    # Persisted across a fresh Plugin instance (same settings dir).
    p2 = Plugin()
    assert asyncio.run(p2.get_telemetry_enabled()) is False
    asyncio.run(p2.set_telemetry_enabled(True))
    assert asyncio.run(Plugin().get_telemetry_enabled()) is True


def test_ui_prefs_default_empty(Plugin):
    assert asyncio.run(Plugin().get_ui_prefs()) == {}


def test_set_ui_prefs_persists(Plugin):
    p = Plugin()
    asyncio.run(p.set_ui_prefs({"panel-de-control-lang": "en", "pdc:valueToast:enabled": "1"}))
    prefs = asyncio.run(p.get_ui_prefs())
    assert prefs == {"panel-de-control-lang": "en", "pdc:valueToast:enabled": "1"}
    # Survives a fresh Plugin instance (same settings dir) → survives a reboot.
    assert asyncio.run(Plugin().get_ui_prefs()) == prefs


def test_set_ui_prefs_none_removes_key(Plugin):
    p = Plugin()
    asyncio.run(p.set_ui_prefs({"pdc:layout": "{}"}))
    asyncio.run(p.set_ui_prefs({"pdc:layout": None}))
    assert asyncio.run(p.get_ui_prefs()) == {}


def test_set_ui_prefs_coerces_value_to_string(Plugin):
    p = Plugin()
    asyncio.run(p.set_ui_prefs({"k": 1}))
    assert asyncio.run(p.get_ui_prefs()) == {"k": "1"}


def test_set_ui_prefs_does_not_mutate_defaults(Plugin):
    import main
    asyncio.run(Plugin().set_ui_prefs({"k": "v"}))
    assert main.DEFAULTS["ui_prefs"] == {}
