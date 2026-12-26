import json
import os
import time
from dataclasses import replace
from pathlib import Path
from threading import Event, Thread

import pytest

from test_upscalers import APPID as WITCHER_APPID, _service, steam, fake_catalog, proc  # noqa: F401
from test_tdp_guard_rpc import plugin  # noqa: F401
from upscalers import diagnostics, game_config, recipe_catalog, recipes

APPID = "1174180"
SYSTEM_XML = Path(__file__).parent / 'fixtures/upscalers/rdr2_system.xml'
SETTINGS = 'Documents/Rockstar Games/Red Dead Redemption 2/Settings/system.xml'


def _prefix_settings(steam, text):
    home, game = steam
    library = game.parents[2]
    path = library / 'steamapps/compatdata' / APPID / 'pfx/drive_c/users/steamuser' / SETTINGS
    path.parent.mkdir(parents=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


@pytest.fixture
def rdr2_steam(steam, monkeypatch):
    _, game = steam
    old = game.parents[1] / f"appmanifest_{WITCHER_APPID}.acf"
    old.with_name(f"appmanifest_{APPID}.acf").write_text(old.read_text().replace(WITCHER_APPID, APPID))
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    monkeypatch.setattr(recipe_catalog.host_platform, "machine", lambda: "x86_64")
    monkeypatch.delitem(recipes.WIKI, APPID, raising=False)
    return steam


def test_install_switches_red_dead_to_directx12_and_uninstall_puts_vulkan_back(rdr2_steam, fake_catalog, proc):
    original = SYSTEM_XML.read_bytes()
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is True
    text = path.read_bytes()
    expected = original.replace(b'<API>kSettingAPI_Vulkan</API>', b'<API>kSettingAPI_DX12</API>')
    expected = expected.replace(b'<fsr2Index value="0" />', b'<fsr2Index value="1" />')
    assert text == expected
    assert b'<dlssIndex value="0" />' in text
    assert [entry['state'] for entry in service.game(APPID)['install']['game_config']] == ['set', 'set']
    service.install(APPID, {'build': 'fsr-test'})
    install = service.game(APPID)['install']
    fsr_record = next(entry for entry in install['game_config'] if entry.get('attribute') == 'value')
    assert (fsr_record['state'], fsr_record['before']) == ('set', '0')
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_the_report_says_what_the_game_file_holds_now(rdr2_steam, fake_catalog, proc):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    path.write_bytes(path.read_bytes().replace(b'<fsr2Index value="1" />', b'<fsr2Index value="0" />'))
    reports = path.parents[4] / "AppData/Local/Rockstar Games/Red Dead Redemption 2/CrashLogs/reports"
    reports.mkdir(parents=True)
    (reports / "89e1cd80.dmp").write_bytes(b"account token")
    os.utime(reports / "89e1cd80.dmp", (time.time() - 60, time.time() - 60))
    old = reports / "old.dmp"
    old.write_bytes(b"")
    os.utime(old, (0, 0))

    report = service.diagnose(APPID)
    assert [(entry["tag"], entry["value"]) for entry in report["game_config_now"]] == [("API", "kSettingAPI_DX12"), ("fsr2Index", "0")]
    assert report["game_config_now"][0]["modified"] == path.stat().st_mtime
    assert report["rockstar_crash"] == {"at": round((reports / "89e1cd80.dmp").stat().st_mtime), "recent": 1}
    assert report["running"] is False
    assert "account token" not in json.dumps(report)
    path.unlink()
    assert [entry["value"] for entry in service.diagnose(APPID)["game_config_now"]] == [None, None]


def test_a_setting_the_user_changed_since_stays_theirs(rdr2_steam, fake_catalog, proc):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    changed = path.read_bytes().replace(b'kSettingAPI_DX12', b'kSettingAPI_Vulkan').replace(b'<fsr2Index value="1" />', b'<fsr2Index value="0" />')
    path.write_bytes(changed)
    service.session_launch_config(APPID)
    assert path.read_bytes() == changed
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    service.uninstall(APPID)
    assert path.read_bytes() == changed


@pytest.mark.parametrize("rebuilt", [False, True])
def test_rdr2_first_settings_after_install_enable_dx12_before_fsr(rdr2_steam, fake_catalog, proc, rebuilt):
    service = _service(rdr2_steam, fake_catalog, proc)
    original = SYSTEM_XML.read_bytes()
    if rebuilt:
        path = _prefix_settings(rdr2_steam, original)
    service.install(APPID, {'build': 'fsr-test'})
    if rebuilt:
        path.unlink()
        service.session_launch_config(APPID)
        path.write_bytes(original)
    else:
        path = _prefix_settings(rdr2_steam, original)
    service.session_launch_config(APPID)
    assert b'<API>kSettingAPI_DX12</API>' in path.read_bytes()
    assert b'<fsr2Index value="1" />' in path.read_bytes()
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_switch_to_vulkan_undoes_only_panels_fsr2(rdr2_steam, fake_catalog, proc):
    original = SYSTEM_XML.read_bytes()
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    path.write_bytes(path.read_bytes().replace(b'kSettingAPI_DX12', b'kSettingAPI_Vulkan'))
    service.session_launch_config(APPID)
    assert path.read_bytes() == original
    manual = original.replace(b'kSettingAPI_Vulkan', b'kSettingAPI_DX12').replace(b'fsr2Index value="0"', b'fsr2Index value="1"')
    path.write_bytes(manual)
    service.uninstall(APPID)
    assert path.read_bytes() == manual


def test_without_the_games_settings_yet_nothing_is_written(rdr2_steam, fake_catalog, proc):
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    assert [entry['state'] for entry in service.game(APPID)['install']['game_config']] == ['missing', 'missing']
    home, game = rdr2_steam
    assert not (game.parents[2] / 'steamapps/compatdata').exists()
    service.uninstall(APPID)


def test_missing_fsr2_attribute_is_reported_without_creating_it(rdr2_steam, fake_catalog, proc):
    original = SYSTEM_XML.read_bytes().replace(b'    <fsr2Index value="0" />\r\n', b'')
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.game(APPID)['install']
    assert [entry['state'] for entry in install['game_config']] == ['set', 'missing']
    assert b'<fsr2Index' not in path.read_bytes()
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_existing_fsr2_mode_is_preserved_and_counts_as_matching(rdr2_steam, fake_catalog, proc):
    original = SYSTEM_XML.read_bytes().replace(b'<fsr2Index value="0" />', b'<fsr2Index value="3" />')
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.game(APPID)['install']
    record = next(entry for entry in install['game_config'] if entry.get('attribute') == 'value')
    assert (record['state'], record['before']) == ('already', '3')
    assert path.read_bytes() == original.replace(b'<API>kSettingAPI_Vulkan</API>', b'<API>kSettingAPI_DX12</API>')
    assert service.game(APPID)['recipe_info']['game_config_matches'] is True
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_user_switching_fsr2_mode_after_install_keeps_it_on_uninstall(rdr2_steam, fake_catalog, proc):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    path.write_bytes(path.read_bytes().replace(b'<fsr2Index value="1" />', b'<fsr2Index value="2" />'))
    assert service.game(APPID)['recipe_info']['game_config_matches'] is True
    service.uninstall(APPID)
    assert b'<fsr2Index value="2" />' in path.read_bytes()


def test_attribute_match_requires_whitespace_before_attribute_name(tmp_path):
    path = tmp_path / 'system.xml'
    path.write_text('<fsr2Index data-value="9" value="0" />')
    entry = (str(path.name), 'fsr2Index', '1', 'value', '0')
    record = game_config.apply(tmp_path, [entry])[0]
    assert record['state'] == 'set'
    assert path.read_text() == '<fsr2Index data-value="9" value="1" />'
    assert game_config.matches(tmp_path, [entry])


def test_a_corrupt_saved_attribute_is_skipped_on_restore(tmp_path):
    path = tmp_path / 'system.xml'
    path.write_text('<fsr2Index value="1" />')
    game_config.restore([{'state': 'set', 'path': str(path), 'tag': 'fsr2Index', 'attribute': 123, 'value': '1'}])
    assert path.read_text() == '<fsr2Index value="1" />'


def test_an_automatic_update_adds_fsr2_to_an_install_made_with_the_older_recipe(tmp_path):
    original = SYSTEM_XML.read_bytes().replace(b'<API>kSettingAPI_DX12</API>', b'<API>kSettingAPI_Vulkan</API>')
    path = tmp_path / SETTINGS
    path.parent.mkdir(parents=True)
    path.write_bytes(original)
    recipe = recipes.recipe_for(APPID, platform="linux", arch="x86_64")
    older = game_config.apply(tmp_path, recipe.game_config[:1])
    records = game_config.install(tmp_path, recipe.game_config, None, {"game_config": older}, True, None)["game_config"]
    assert [(record['tag'], record['state']) for record in records] == [('API', 'set'), ('fsr2Index', 'set')]
    assert b'<fsr2Index value="1" />' in path.read_bytes()
    game_config.restore(records)
    assert path.read_bytes() == original


@pytest.mark.parametrize("fsr2, expected, state", [('0', '1', 'set'), ('2', '2', 'already')])
def test_launching_an_older_install_only_enables_inactive_fsr2(rdr2_steam, fake_catalog, proc, monkeypatch, fsr2, expected, state):
    report = json.loads((Path(__file__).parent / 'fixtures/upscalers/rdr2_1665.json').read_text())
    original = SYSTEM_XML.read_bytes().replace(b'<fsr2Index value="0" />', f'<fsr2Index value="{fsr2}" />'.encode())
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    current = service._recipe

    def older(*args, **kwargs):
        recipe = current(*args, **kwargs)
        return replace(recipe, game_config=tuple(entry for entry in recipe.game_config if entry.element == 'API'))

    monkeypatch.setattr(service, '_recipe', older)
    service.install(APPID, {'build': 'fsr-test'})
    recorded = [{key: entry[key] for key in ('tag', 'value', 'before', 'state')} for entry in service.game(APPID)['install']['game_config']]
    assert recorded == report['install']['game_config']
    monkeypatch.setattr(service, '_recipe', current)
    service.session_launch_config(APPID)
    assert f'<fsr2Index value="{expected}" />'.encode() in path.read_bytes()
    records = service.game(APPID)['install']['game_config']
    assert [(record['tag'], record['state'], record['before']) for record in records] == [
        ('API', 'set', 'kSettingAPI_Vulkan'), ('fsr2Index', state, fsr2)]
    service.session_launch_config(APPID)
    assert len(service.game(APPID)['install']['game_config']) == 2
    service.uninstall(APPID)
    assert path.read_bytes() == original.replace(b'<API>kSettingAPI_DX12</API>', b'<API>kSettingAPI_Vulkan</API>')


def test_ini_recipe_settings_preserve_line_endings_and_restore_the_owned_key(tmp_path):
    path = tmp_path / "Documents/game.settings"
    path.parent.mkdir(parents=True)
    original = b"[PostProcess]\r\nAAMode=6\r\n[Rendering]\r\nAllowDLSS=true\r\n"
    path.write_bytes(original)
    entries = (("Documents/game.settings", "Rendering.AllowDLSS", "false"),)

    receipt = game_config.apply(tmp_path, entries)
    assert game_config.matches(tmp_path, entries)
    assert path.read_bytes() == original.replace(b"AllowDLSS=true", b"AllowDLSS=false")
    game_config.restore(receipt)
    assert path.read_bytes() == original


@pytest.mark.parametrize("other", ["dlssIndex", "xessIndex"])
def test_launch_keeps_another_scaler_selected(rdr2_steam, fake_catalog, proc, other):
    xml = SYSTEM_XML.read_bytes()
    xml = xml.replace(b'<dlssIndex value="0" />', f'<{other} value="2"/>'.encode())
    path = _prefix_settings(rdr2_steam, xml)
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.state["games"][APPID]["install"]
    install["game_config"] = install["game_config"][:1]
    original = xml.replace(b'kSettingAPI_Vulkan', b'kSettingAPI_DX12')
    path.write_bytes(original)

    service.session_launch_config(APPID)

    assert path.read_bytes() == original
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is True


def test_real_launch_retries_fsr2_if_the_game_wrote_it_back_off(rdr2_steam, fake_catalog, proc):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    path.write_bytes(path.read_bytes().replace(b'<fsr2Index value="1" />', b'<fsr2Index value="0" />'))

    service.session_launch_config(APPID)

    assert b'<fsr2Index value="1" />' in path.read_bytes()
    assert len(service.state["games"][APPID]["install"]["game_config"]) == 2
    service.uninstall(APPID)
    assert path.read_bytes() == SYSTEM_XML.read_bytes()


@pytest.fixture
def older_rdr2_install(rdr2_steam, fake_catalog, proc, plugin):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.state["games"][APPID]["install"]
    install["game_config"] = install["game_config"][:1]
    path.write_bytes(path.read_bytes().replace(b'<fsr2Index value="1" />', b'<fsr2Index value="0" />'))
    plugin._upscaler_service = service
    return service, path


def test_attaching_to_an_open_game_does_not_write_its_config(plugin, older_rdr2_install):
    _, path = older_rdr2_install
    before = path.read_bytes()
    plugin._set_current_appid(APPID)
    plugin._game_session_executor.submit(lambda: None).result()
    assert path.read_bytes() == before


def test_launch_context_does_not_wait_for_game_config_io(plugin, older_rdr2_install):
    service, path = older_rdr2_install
    returned = Event()

    def launch():
        plugin._set_current_appid(APPID, True)
        returned.set()

    thread = Thread(target=launch)
    try:
        with service._image_lock:
            thread.start()
            assert returned.wait(2)
            assert b'<fsr2Index value="0" />' in path.read_bytes()
    finally:
        thread.join(5)
    plugin._game_session_executor.submit(lambda: None).result()
    assert b'<fsr2Index value="1" />' in path.read_bytes()


def test_observation_failure_cannot_leave_an_install_after_removal(rdr2_steam, fake_catalog, proc, monkeypatch):
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})

    def unreadable(*args):
        raise RuntimeError("observation failed after removal")

    with monkeypatch.context() as patch:
        patch.setattr(diagnostics, "game_files", unreadable)
        service.uninstall(APPID)

    assert service.game(APPID)["install"] is None
    assert service.state["games"][APPID]["last_removal"]["observation_error"] == "RuntimeError"


def test_config_write_reuses_stale_temporary_name_and_keeps_file_metadata(tmp_path):
    path = tmp_path / "system.xml"
    path.write_text("<Setting>off</Setting>")
    path.chmod(0o640)
    before = path.stat()
    other = tmp_path / "untouched"
    other.write_text("untouched")
    path.with_name(".system.xml.pdc").symlink_to(other)
    receipt = game_config.apply(tmp_path, [("system.xml", "Setting", "on")])
    assert receipt[0]["state"] == "set"
    assert other.read_text() == "untouched"
    assert sorted(file.name for file in tmp_path.iterdir()) == ["system.xml", "untouched"]
    after = path.stat()
    assert (after.st_uid, after.st_gid, after.st_mode) == (before.st_uid, before.st_gid, before.st_mode)


def test_sparking_recovers_only_unmodified_settings_after_interruption(tmp_path):
    path = tmp_path / game_config.SPARKING_SETTINGS
    path.parent.mkdir(parents=True)
    path.write_text("[ScalabilityGroups]\nsg.ResolutionQuality=100\nsg.AntiAliasingQuality=0\n")
    receipt = {}

    def interrupt(before, managed):
        receipt.update(path=before["path"], before=before["values"], managed=managed, pending=True)
        raise InterruptedError

    with pytest.raises(InterruptedError):
        game_config.prepare_sparking(tmp_path, interrupt)
    path.write_text(path.read_text().replace("=100", "=58"))
    assert game_config.prepare_sparking(tmp_path, interrupt, receipt)
    assert path.read_text() == "[ScalabilityGroups]\nsg.ResolutionQuality=58\nsg.AntiAliasingQuality=2\n"


@pytest.mark.parametrize("scale,expected", [("58", "58"), ("75.000000", "100")])
def test_sparking_only_changes_incompatible_settings_and_respects_later_edits(tmp_path, scale, expected):
    path = tmp_path / game_config.SPARKING_SETTINGS
    path.parent.mkdir(parents=True)
    path.write_text("[ScalabilityGroups]\nsg.ResolutionQuality=100\nsg.AntiAliasingQuality=1\n"
                    "[/Script/SS.SSGameUserSettings]\nOption_AntiAliasingQuality=0\nOption_AntiAliasingQualityVs=3\n")
    saved = {}
    game_config.prepare_sparking(tmp_path, lambda before, after: saved.update(
        path=before["path"], before=before["values"], managed=after))
    assert "sg.ResolutionQuality=75" in path.read_text()
    assert "sg.AntiAliasingQuality=2" in path.read_text()
    assert "Option_AntiAliasingQuality=2" in path.read_text()
    assert "Option_AntiAliasingQualityVs=3" in path.read_text()
    path.write_text(path.read_text().replace("=75", "=" + scale))
    game_config.restore_profile(tmp_path, (), None, saved)
    assert f"sg.ResolutionQuality={expected}" in path.read_text()
    assert "sg.AntiAliasingQuality=1" in path.read_text()
    assert "Option_AntiAliasingQuality=0" in path.read_text()


OCTOPATH = "921570"
ENGINE_INI = Path(__file__).parent / "fixtures/upscalers/octopath_engine.ini"


def _octopath(tmp_path):
    entries = recipe_catalog.bundled().match(OCTOPATH, engine="optiscaler", platform="linux", arch="x86_64").game_config
    path = tmp_path / entries[0].file
    path.parent.mkdir(parents=True)
    path.write_bytes(ENGINE_INI.read_bytes())
    path.chmod(0o644)
    return entries, path


def test_luma_antialiasing_is_added_protected_and_fully_undone(tmp_path):
    entries, path = _octopath(tmp_path)
    records = game_config.apply(tmp_path, entries)
    assert game_config.matches(tmp_path, entries)
    assert path.read_bytes().endswith(
        b"[SystemSettings]\r\nr.DefaultFeature.AntiAliasing=2\r\nr.PostProcessAAQuality=4\r\n")
    assert path.stat().st_mode & 0o777 == 0o444
    again = game_config.carry(records, game_config.apply(tmp_path, entries))
    game_config.restore(again)
    assert path.read_bytes() == ENGINE_INI.read_bytes()
    assert path.stat().st_mode & 0o777 == 0o644


def test_a_game_that_dropped_the_luma_antialiasing_gets_it_back(tmp_path):
    entries, path = _octopath(tmp_path)
    records = game_config.apply(tmp_path, entries)
    path.chmod(0o644)
    path.write_bytes(ENGINE_INI.read_bytes())
    records = game_config.refresh(tmp_path, records, entries)
    assert game_config.matches(tmp_path, entries)
    assert game_config.refresh(tmp_path, records, entries) is records
    game_config.restore(records)
    assert path.read_bytes() == ENGINE_INI.read_bytes()
    assert path.stat().st_mode & 0o200


def test_antialiasing_the_user_had_already_set_is_put_back(tmp_path):
    entries, path = _octopath(tmp_path)
    mine = b"[SystemSettings]\r\nr.PostProcessAAQuality=0\r\nr.ScreenPercentage=80\r\n"
    path.write_bytes(mine)
    records = game_config.apply(tmp_path, entries)
    assert b"r.PostProcessAAQuality=4\r\n" in path.read_bytes()
    game_config.restore(records)
    assert path.read_bytes() == mine


def test_luma_antialiasing_waits_for_the_first_launch_to_create_the_file(tmp_path):
    entries, path = _octopath(tmp_path)
    path.unlink()
    records = game_config.apply(tmp_path, entries)
    assert {record["state"] for record in records} == {"missing"}
    path.write_bytes(ENGINE_INI.read_bytes())
    game_config.refresh(tmp_path, records, entries)
    assert game_config.matches(tmp_path, entries)
