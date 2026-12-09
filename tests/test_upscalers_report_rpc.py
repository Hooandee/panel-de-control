import asyncio
import sys

from test_tdp_guard_rpc import plugin


def test_failed_visible_action_records_request_and_error(plugin, monkeypatch):
    from upscalers.service import UpscalerError
    class Service:
        def __init__(self):
            self.events = []
        def record_action(self, *args):
            self.events.append(args)
        def configure(self, appid, choice):
            raise UpscalerError('not_patched')
    service = Service()
    monkeypatch.setattr(plugin, '_init', lambda: None)
    monkeypatch.setattr(plugin, '_upscalers', lambda: service)
    events = []
    monkeypatch.setattr(sys.modules['main'], '_upscalers_journal', lambda *args, **kw: events.append(kw))
    try:
        asyncio.run(plugin._upscalers_call('configure', '42', {'build': 'fsr-test', 'env': 'secret'}))
    except RuntimeError as error:
        assert str(error) == 'not_patched'
    else:
        raise AssertionError('expected refusal')
    assert service.events == [('42', 'configure', 'started', {'build': 'fsr-test'}),
                              ('42', 'configure', 'error', {'build': 'fsr-test'}, 'not_patched')]
    assert events[-1]['appid'] == '42'


def test_report_failure_keeps_separate_running_identities(plugin, monkeypatch):
    async def unavailable(*args):
        raise TimeoutError()
    monkeypatch.setattr(plugin, '_upscalers_call', unavailable)
    monkeypatch.setattr(plugin, '_current_appid', 'backend-key')
    monkeypatch.setattr(plugin, '_current_game_name', 'Backend game', raising=False)
    report = asyncio.run(plugin._upscalers_report({'upscalers': {'status': 'available',
        'running': {'live_appid': '42', 'stable_appid': 'frontend-key', 'name': 'Frontend game', 'env': 'secret'}}}))
    assert report['error'] == 'diagnostics_unavailable'
    assert report['frontend']['running']['live_appid'] == '42'
    assert report['backend_running']['stable_appid'] == 'backend-key'
    assert 'env' not in report['frontend']['running']
    assert 'upscalers' not in plugin._launch_report_state({'upscalers': {'running': 'private'}})['frontend']


def test_report_timeout_keeps_games_read_before_it(plugin, monkeypatch):
    async def slow(method, frontend, budget, partial):
        partial.update({'gpu': 'rdna3', 'games': [{'appid': '526870', 'elapsed_ms': 900}], 'reading': '1934680'})
        raise TimeoutError()
    monkeypatch.setattr(plugin, '_upscalers_call', slow)
    report = asyncio.run(plugin._upscalers_report({'upscalers': {'status': 'available'}}))
    assert report['error'] == 'diagnostics_unavailable'
    assert report['reason'] == 'TimeoutError'
    assert report['games'] == [{'appid': '526870', 'elapsed_ms': 900}]
    assert report['reading'] == '1934680'
    assert report['frontend']['status'] == 'available'


def test_plugin_close_stops_lossless_log_monitor(plugin, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from upscalers.lsfg import Lsfg
    from test_upscalers_lsfg_update import payload
    engine = Lsfg(str(tmp_path / 'home'), tmp_path / 'state')
    engine.install(payload(tmp_path / 'bundle', b'layer'), '2.0.0')
    worker = engine.runtime_log._thread
    events = []
    service = SimpleNamespace(lsfg=engine, cancel=lambda: events.append('cancel'))
    monkeypatch.setattr(plugin, '_upscaler_service', service, raising=False)
    plugin._close_upscalers_sync()
    assert events == ['cancel']
    assert not worker.is_alive()
    engine.status()
    assert not worker.is_alive()


def test_selector_trace_survives_final_bundle_without_private_fields(plugin, monkeypatch, tmp_path):
    from test_steam_cleaner_rpc import stub_other_report_sources
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna2")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    row = {"appid": 3764200, "collection": True, "manifest": True, "local": "missing", "row": "visible"}
    selector = {"complete": False, "compatibility": "ready", "steam_rows": 1, "shortcut_rows": 1, "filtered": 0,
                "no_metadata": 0, "not_game": 0, "recovered": 1, "manifest_rejected": {"not_installed": 2}, "unchecked_shortcuts": 1538,
                "unavailable": {"unifideck_not_installed": 1467}, "compat_ms": 61000,
                "samples": [row], "omissions": [{"appid": 20, "reason": "no_metadata"}]}
    context = {"upscalers": {"status": "available", "selector_status": "observed",
               "selector": {**selector, "folder": "/private/library", "manifest_rejected": {"not_installed": 2, "/private": 1},
                            "unavailable": {"unifideck_not_installed": 1467, "/private/Game": 3},
                            "omissions": [*selector["omissions"], {"appid": 3000000123, "reason": "unreadable"}],
                            "samples": [{**row, "account": "private"}, {**row, "appid": 3000000123}]}}}
    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, context))
    frontend = bundle["state"]["upscalers"]["frontend"]
    assert frontend["selector_status"] == "observed"
    assert frontend["selector"] == selector


def test_slow_selector_inventory_does_not_block_or_queue_more_scans(plugin, monkeypatch):
    import threading
    from upscalers import games

    release = threading.Event()
    calls = []

    def stalled(_home, folders, on_confirmed):
        calls.append(folders)
        on_confirmed(3764200)
        release.wait(3)
        return {"appids": [3764200], "complete": True}

    monkeypatch.setattr(games, "selector_installs", stalled)

    async def read():
        try:
            return await asyncio.gather(*(plugin.get_upscalers_selector_installs(["/library"]) for _ in range(2)))
        finally:
            release.set()

    assert asyncio.run(read()) == [{"appids": [3764200], "complete": False}] * 2
    assert calls == [("/library",)]


def test_lossless_conflict_and_recovery_survive_in_bundle(plugin, monkeypatch, tmp_path):
    import pytest
    from test_steam_cleaner_rpc import stub_other_report_sources
    from test_upscalers_lsfg_update import payload
    from upscalers.lsfg import LAYER_FILES
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna3")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    layer = payload(tmp_path / "archive", b"official")
    monkeypatch.setattr(service.cache, "ensure", lambda *_args: layer)
    library, manifest = (service.lsfg.local / LAYER_FILES[index] for index in (0, 3))

    asyncio.run(plugin.install_lsfg())
    manifest.unlink()
    library.write_bytes(b"external edit")
    with pytest.raises(RuntimeError, match="lsfg_conflict"):
        asyncio.run(plugin.install_lsfg())
    library.write_bytes((layer / LAYER_FILES[0]).read_bytes())
    assert asyncio.run(plugin.install_lsfg())["installed"]

    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, {}))
    report = bundle["state"]["upscalers"]
    conflict, recovery = [event["installation"] for event in report["global_actions"] if "installation" in event][-2:]
    assert conflict["state"] == "blocked"
    assert conflict["files"][LAYER_FILES[0]] == "owned_modified"
    assert recovery["state"] == "done"
    assert recovery["files"][LAYER_FILES[3]] == "missing_owned"
    assert recovery["config_preserved"]


def test_lossless_install_rpc_recreates_missing_toml_and_reports_recovery(plugin, monkeypatch, tmp_path):
    import tomllib
    from test_steam_cleaner_rpc import stub_other_report_sources
    from test_upscalers_lsfg_update import payload
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna3")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    layer = payload(tmp_path / "archive", b"official")
    def inaccessible_cache(*_args):
        raise AssertionError("configuration-only repair accessed the archive cache")

    monkeypatch.setattr(service.cache, "ensure", inaccessible_cache)
    engine = service.lsfg
    engine.install(layer, "lsfg-vk-9.0.0")
    engine.set_game("1", "Game", {"multiplier": 3})
    engine.config_path.unlink()

    assert not asyncio.run(plugin.get_lsfg_status())["installed"]
    status = asyncio.run(plugin.install_lsfg())

    assert status["installed"]
    assert status["version"] == "lsfg-vk-9.0.0"
    assert status["profiles"]["1"]["multiplier"] == 3
    assert tomllib.loads(engine.config_path.read_text())["profile"][0]["multiplier"] == 3
    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, {}))
    actions = bundle["state"]["upscalers"]["global_actions"]
    assert actions[-1]["installation"]["config"] == "recreated"


def test_overlapping_lossless_rpcs_keep_their_own_diagnostics(plugin, monkeypatch, tmp_path):
    import threading

    import pytest
    from test_upscalers_lsfg_update import payload
    from upscalers.lsfg import LAYER_FILES
    from upscalers.service import UpscalerService

    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna3")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    layer = payload(tmp_path / "archive", b"official")
    monkeypatch.setattr(service.cache, "ensure", lambda *_args: layer)
    library, missing = (service.lsfg.local / name for name in LAYER_FILES[:2])
    failed = threading.Event()
    release = threading.Event()
    record_action = service.record_action

    def wait_before_recording_failure(appid, method, state, *args, **kwargs):
        if method == "lsfg_install" and state == "error":
            failed.set()
            assert release.wait(5)
        return record_action(appid, method, state, *args, **kwargs)

    monkeypatch.setattr(service, "record_action", wait_before_recording_failure)

    async def overlapping_installs():
        await plugin.install_lsfg()
        missing.unlink()
        library.write_bytes(b"external edit")
        failure = asyncio.create_task(plugin.install_lsfg())
        try:
            assert await asyncio.to_thread(failed.wait, 5)
            library.write_bytes((layer / LAYER_FILES[0]).read_bytes())
            assert (await plugin.install_lsfg())["installed"]
        finally:
            release.set()
        with pytest.raises(RuntimeError, match="lsfg_conflict"):
            await failure

    asyncio.run(overlapping_installs())
    success, conflict = service.state["global_actions"][-2:]
    assert success["installation"]["files"][LAYER_FILES[1]] == "missing_owned"
    assert conflict["installation"]["files"][LAYER_FILES[0]] == "owned_modified"
