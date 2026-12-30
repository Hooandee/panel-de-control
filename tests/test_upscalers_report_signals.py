import asyncio
import json
import time
import urllib.error
from pathlib import Path
from unittest.mock import Mock

import pytest

from test_tdp_guard_rpc import plugin
from upscalers import engine_updates


def _steam_home(tmp_path):
    home = tmp_path / "home"
    apps = home / ".local/share/Steam/userdata/1000/config"
    apps.mkdir(parents=True)
    panel = "MAKO_PROFILE=pdc-10 /home/deck/homebrew/panel-de-control/mako/10/bin/mako-launch %command%"
    foreign = "/home/deck/mako/mako-run %command%"
    (apps / "localconfig.vdf").write_text(
        '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n"apps"\n{\n'
        f'"10"\n{{\n"LaunchOptions" "{panel}"\n}}\n'
        f'"20"\n{{\n"LaunchOptions" "{foreign}"\n}}\n'
        '"30"\n{\n"LaunchOptions" "-dx11 %command%"\n}\n'
        '"2000000000"\n{\n"LaunchOptions" ""\n}\n'
        '}\n}\n}\n}\n}\n'
    )
    return home


def test_eclipse_report_identifies_rar_reader_without_filename(plugin, monkeypatch, tmp_path):
    from test_steam_cleaner_rpc import stub_other_report_sources
    from upscalers import user_mods
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    service = UpscalerService(str(_steam_home(tmp_path)), str(tmp_path / "state"), "rdna3")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    monkeypatch.setattr(service, "set_eclipse", Mock(return_value={}))
    monkeypatch.setattr(user_mods, "archive_reader", lambda path: "bsdtar")
    path = "/var/home/deck/Descargas/private-mod.rar"
    asyncio.run(plugin.set_upscaler_eclipse_mod("2124490", path))
    service.set_eclipse.assert_called_once_with("2124490", path)
    asyncio.run(plugin.set_upscaler_eclipse_mod("2124490", path, "private-identity"))
    service.set_eclipse.assert_called_with("2124490", path, "private-identity")
    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, {}))
    rendered = json.dumps(bundle)
    assert "rar_bsdtar" in rendered and "private-mod" not in rendered and "private-identity" not in rendered


def test_unsupported_rar_reaches_the_user_and_the_report(plugin, monkeypatch, tmp_path):
    from upscalers import user_mods
    from upscalers.service import UpscalerError, UpscalerService

    service = UpscalerService(str(_steam_home(tmp_path)), str(tmp_path / "state"), "rdna3")
    actions = []
    monkeypatch.setattr(service, "record_action", lambda *args, **_: actions.append(args[1:]))
    monkeypatch.setattr(service, "add_mod", Mock(side_effect=UpscalerError("mod_rar_unsupported")))
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    monkeypatch.setattr(user_mods.user_deps, "rar_reader", lambda: None)
    with pytest.raises(Exception, match="mod_rar_unsupported"):
        asyncio.run(plugin.add_upscaler_mod("1245620", "/home/deck/Downloads/mod.rar"))
    assert [action[1] for action in actions] == ["started", "error"]
    assert actions[0][2]["source"] == "rar_unsupported" and actions[1][3] == "mod_rar_unsupported"


def test_bundle_carries_the_mako_diagnostic_signals(plugin, monkeypatch, tmp_path):
    from test_steam_cleaner_rpc import stub_other_report_sources
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    delattr(plugin, "_report_environment")
    plugins = tmp_path / "homebrew" / "plugins"
    for folder, name, version in (("Mako", "MAKO - Frame Generation", "1.2.3"), ("decky-lsfg-vk", "Decky LSFG-VK", "0.4.0"),
                                  ("Decky-Framegen", "Decky-Framegen", "0.9.1"), ("PowerTools", "PowerTools", "2.0")):
        (plugins / folder).mkdir(parents=True)
        (plugins / folder / "plugin.json").write_text(json.dumps({"name": name}))
        (plugins / folder / "package.json").write_text(json.dumps({"version": version}))
    monkeypatch.setattr(plugin, "_decky_plugins_root", lambda: plugins)
    monkeypatch.setattr(time, "localtime", lambda: time.struct_time((2026, 1, 1, 12, 0, 0, 3, 1, 0, "CET", 3600)))

    service = UpscalerService(str(_steam_home(tmp_path)), str(tmp_path / "state"), "rdna2")
    service.record_action("global", "mako5_install", "done", {"build": "5.1.0", "source": "pinned"})
    service.record_action("global", "engine_check_mako5", "failed",
                          {"build": "5.1.0", "http_status": 403, "rate_remaining": 0, "rate_reset_s": 1800}, "engine_network")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    fixture = json.loads((Path(__file__).parent / "fixtures/issue_1651_anr.json").read_text())
    live_appid = int(fixture["appid"])
    context = {"upscalers": {"status": "available", "frame_gen_row": {
        "appid": live_appid, "anr_offered": False,
        "engine": "mako5", "label": "Mako 5.1", "installed": "5.1.0", "available": "5.2.0", "phase": "checking",
        "message": "up.engine.updateFailed", "foreign_notice": True, "observed_at": 1700000000,
        "path": "/home/deck/private"}}}

    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, context))

    assert bundle["environment"]["utc_offset"] == 60
    assert {"name": "mako", "version": "1.2.3"} in bundle["environment"]["decky_plugins"]["related"]
    assert {"name": "lsfg-vk", "version": "0.4.0"} in bundle["environment"]["decky_plugins"]["related"]
    assert {"name": "framegen", "version": "0.9.1"} in bundle["environment"]["decky_plugins"]["related"]
    assert len(bundle["environment"]["decky_plugins"]["related"]) == 3
    upscalers = bundle["state"]["upscalers"]
    actions = {event["action"]: event for event in upscalers["global_actions"]}
    assert actions["mako5_install"]["requested"] == {"build": "5.1.0", "source": "pinned"}
    assert actions["engine_check_mako5"]["requested"]["rate_reset_s"] == 1800
    assert upscalers["frontend"]["frame_gen_row"] == {
        "appid": live_appid, "anr_offered": False,
        "engine": "mako5", "label": "Mako 5.1", "installed": "5.1.0", "available": "5.2.0", "phase": "checking",
        "message": "up.engine.updateFailed", "foreign_notice": True, "observed_at": 1700000000}
    assert upscalers["mako_launchers"] == {
        "status": "ok", "unreadable": 0, "counts": {"panel": 1, "foreign": 1, "none": 2},
        "games": [{"appid": 20, "family": "mako-run"}, {"appid": 10, "family": "panel"}]}
    rendered = json.dumps([bundle["environment"]["decky_plugins"]["related"], upscalers["frontend"]["frame_gen_row"],
                           upscalers["mako_launchers"], list(actions.values())])
    assert "/home" not in rendered and str(tmp_path) not in rendered and "homebrew" not in rendered


def test_rate_limit_state_reaches_the_diary_and_the_log(tmp_path, monkeypatch):
    from upscalers.service import UpscalerService
    from test_upscalers_engine_updates import mako5_service

    reset = int(time.time()) + 600
    headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(reset)}
    error = urllib.error.HTTPError("https://api.github.com/x", 403, "limit", headers, None)
    monkeypatch.setattr(engine_updates.urllib.request, "urlopen", Mock(side_effect=error))
    try:
        engine_updates.fetch("https://api.github.com/x", 10)
    except engine_updates.UpdateError as raised:
        http = raised.http
    assert http["http_status"] == 403 and http["rate_remaining"] == 0 and 590 <= http["rate_reset_s"] <= 600

    home = tmp_path / "home"
    home.mkdir()
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna2")
    service.logger = Mock()
    mako5_service(service, monkeypatch)
    monkeypatch.setattr(engine_updates, "discover", Mock(side_effect=engine_updates.UpdateError("engine_network", http=http)))
    service.refresh_engine("mako5")
    event = next(e for e in service.state["global_actions"] if e["action"] == "engine_check_mako5")
    assert event["requested"]["http_status"] == 403 and event["requested"]["rate_remaining"] == 0
    assert event["requested"]["source"] == "pinned"
    assert "http_status=403 rate_remaining=0" in service.logger.warning.call_args.args[-1]


def test_update_events_name_the_installed_version_and_origin(tmp_path, monkeypatch):
    from upscalers.service import UpscalerService
    from test_upscalers_engine_updates import mako5_service

    home = tmp_path / "home"
    home.mkdir()
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna2")
    mako = mako5_service(service, monkeypatch)
    service.refresh_engine("mako5", True)
    events = {e["state"]: e["requested"] for e in service.state["global_actions"] if e["action"] == "engine_update_mako5"}
    assert events["started"] == {"build": mako.VERSION5, "source": "pinned"}
    assert events["done"] == {"build": mako.VERSION5, "source": "pinned"}


def test_mako_install_done_event_carries_version_and_origin(plugin, monkeypatch, tmp_path):
    from upscalers.service import UpscalerService

    home = tmp_path / "home"
    home.mkdir()
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna2")
    status = {"supported": True, "installed": False, "version": None, "v5": {"installed": False, "version": None}}
    monkeypatch.setattr(service.mako, "status", lambda: status)
    monkeypatch.setattr(service.mako, "install", Mock(return_value=status))
    monkeypatch.setattr(engine_updates, "discover", Mock(side_effect=engine_updates.UpdateError("engine_network", http={"http_status": 403})))
    monkeypatch.setattr(plugin, "_init", lambda: None)
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    asyncio.run(plugin._upscalers_call("mako5_install"))
    from upscalers import mako
    events = [e for e in service.state["global_actions"] if e["action"] in ("mako5_install", "engine_check_mako5")]
    assert [e["requested"] for e in events if e["action"] == "mako5_install" and e["state"] == "done"] == [{"build": mako.VERSION5, "source": "pinned"}]
    assert next(e for e in events if e["action"] == "engine_check_mako5")["requested"]["http_status"] == 403


def test_launcher_scan_tells_unreadable_from_empty_and_reads_each_file_once(tmp_path, monkeypatch):
    from steam_cleaner import vdf
    from upscalers import diagnostics

    home = _steam_home(tmp_path)
    broken = home / ".local/share/Steam/userdata/2000/config"
    broken.mkdir(parents=True)
    (broken / "localconfig.vdf").write_text('"a" "1"\n"A" "2"\n')
    reads = []
    real = vdf.read_text
    monkeypatch.setattr(vdf, "read_text", lambda path: reads.append(str(path)) or real(path))
    result = diagnostics.mako_launchers(str(home))
    assert result["status"] == "partial" and result["unreadable"] == 1 and result["counts"]["panel"] == 1
    diagnostics._steam_config(str(home), "10")
    diagnostics.mako_launchers(str(home))
    assert len([path for path in reads if "/1000/" in path]) == 1

    (home / ".local/share/Steam/userdata/1000/config/localconfig.vdf").write_text("{")
    assert diagnostics.mako_launchers(str(home))["status"] == "unreadable"
    assert diagnostics.mako_launchers(str(tmp_path / "nothing")) == {
        "status": "ok", "unreadable": 0, "counts": {"panel": 0, "foreign": 0, "none": 0}, "games": []}


def test_launcher_scan_is_skipped_when_the_report_budget_is_spent(tmp_path):
    from upscalers.service import UpscalerService

    home = tmp_path / "home"
    home.mkdir()
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna2")
    assert service.report(None, budget_s=-1)["mako_launchers"] == {"status": "skipped_budget"}


def test_report_shows_the_lossless_files_another_tool_left(plugin, monkeypatch, tmp_path):
    from test_upscalers_lsfg_foreign import set_aside
    from test_steam_cleaner_rpc import stub_other_report_sources
    from upscalers.service import UpscalerService

    stub_other_report_sources(plugin, monkeypatch)
    home = _steam_home(tmp_path)
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna3")
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    monkeypatch.setattr(plugin, "_init", lambda: None)
    config = service.lsfg.shared_config
    config.parent.mkdir(parents=True)
    config.write_text('# decky-lsfg-vk\ndll = "/home/private-user/Lossless.dll"\n')
    set_aside(service.lsfg)
    config.write_text('# decky-lsfg-vk again\ndll = "/home/private-user/Lossless.dll"\n')
    asyncio.run(plugin.restore_foreign_lsfg())
    bundle = asyncio.run(plugin._build_report_bundle(["upscalers"], "", str(tmp_path), None, {}))
    state = bundle["state"]["upscalers"]
    item = ".config/lsfg-vk/conf.toml"
    assert state["lsfg"]["foreign_files"]["present"][item]["writer"] == "decky-lsfg-vk"
    assert state["lsfg"]["foreign_files"]["backups"] == [{"items": [item], "clashing": [item]}]
    assert state["global_actions"][-1]["lsfg_exchange"] == {
        "action": "restore", "state": "done", "returned": [item], "set_aside": [item]}
    assert "private-user" not in json.dumps(bundle)
