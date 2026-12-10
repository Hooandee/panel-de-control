import os
from pathlib import Path

from test_upscalers import APPID, _service, steam, fake_catalog, proc  # noqa: F401
from upscalers import recipes

SYSTEM_XML = Path(__file__).parent / 'fixtures/upscalers/rdr2_system.xml'
SETTINGS = 'Documents/Rockstar Games/Red Dead Redemption 2/Settings/system.xml'


def _prefix_settings(steam, text):
    home, game = steam
    library = game.parents[2]
    path = library / 'steamapps/compatdata' / APPID / 'pfx/drive_c/users/steamuser' / SETTINGS
    path.parent.mkdir(parents=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


def _rdr2_recipe(monkeypatch):
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, game_config=(
        (SETTINGS, 'API', 'kSettingAPI_DX12'),
        (SETTINGS, 'fsr2Index', '1', 'value', '0'),
    )))


def test_install_switches_red_dead_to_directx12_and_uninstall_puts_vulkan_back(steam, fake_catalog, proc, monkeypatch):
    # PDC-Z63N (#1470): RDR2 starts in Vulkan, where FSR 2 with OptiScaler quits the game; DirectX 12 runs.
    _rdr2_recipe(monkeypatch)
    original = SYSTEM_XML.read_bytes()
    path = _prefix_settings(steam, original)
    service = _service(steam, fake_catalog, proc)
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


def test_a_setting_the_user_changed_since_stays_theirs(steam, fake_catalog, proc, monkeypatch):
    _rdr2_recipe(monkeypatch)
    path = _prefix_settings(steam, SYSTEM_XML.read_bytes())
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    changed = path.read_bytes().replace(b'kSettingAPI_DX12', b'kSettingAPI_Vulkan').replace(b'<fsr2Index value="1" />', b'<fsr2Index value="0" />')
    path.write_bytes(changed)
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    service.uninstall(APPID)
    assert path.read_bytes() == changed


def test_without_the_games_settings_yet_nothing_is_written(steam, fake_catalog, proc, monkeypatch):
    # The game writes system.xml on its first launch: before that the page still says how to switch.
    _rdr2_recipe(monkeypatch)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    assert [entry['state'] for entry in service.game(APPID)['install']['game_config']] == ['missing', 'missing']
    home, game = steam
    assert not (game.parents[2] / 'steamapps/compatdata').exists()
    service.uninstall(APPID)


def test_missing_fsr2_attribute_is_reported_without_creating_it(steam, fake_catalog, proc, monkeypatch):
    _rdr2_recipe(monkeypatch)
    original = SYSTEM_XML.read_bytes().replace(b'    <fsr2Index value="0" />\r\n', b'')
    path = _prefix_settings(steam, original)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.game(APPID)['install']
    assert [entry['state'] for entry in install['game_config']] == ['set', 'missing']
    assert b'<fsr2Index' not in path.read_bytes()
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_existing_fsr2_mode_is_preserved_and_counts_as_matching(steam, fake_catalog, proc, monkeypatch):
    _rdr2_recipe(monkeypatch)
    original = SYSTEM_XML.read_bytes().replace(b'<fsr2Index value="0" />', b'<fsr2Index value="3" />')
    path = _prefix_settings(steam, original)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    install = service.game(APPID)['install']
    record = next(entry for entry in install['game_config'] if entry.get('attribute') == 'value')
    assert (record['state'], record['before']) == ('already', '3')
    assert path.read_bytes() == original.replace(b'<API>kSettingAPI_Vulkan</API>', b'<API>kSettingAPI_DX12</API>')
    assert service.game(APPID)['recipe_info']['game_config_matches'] is True
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_user_switching_fsr2_mode_after_install_keeps_it_on_uninstall(steam, fake_catalog, proc, monkeypatch):
    _rdr2_recipe(monkeypatch)
    path = _prefix_settings(steam, SYSTEM_XML.read_bytes())
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    path.write_bytes(path.read_bytes().replace(b'<fsr2Index value="1" />', b'<fsr2Index value="2" />'))
    assert service.game(APPID)['recipe_info']['game_config_matches'] is True
    service.uninstall(APPID)
    assert b'<fsr2Index value="2" />' in path.read_bytes()


def test_attribute_match_requires_whitespace_before_attribute_name(tmp_path):
    path = tmp_path / 'system.xml'
    path.write_text('<fsr2Index data-value="9" value="0" />')
    from upscalers.game_config import apply, matches
    entry = (str(path.name), 'fsr2Index', '1', 'value', '0')
    record = apply(tmp_path, [entry])[0]
    assert record['state'] == 'set'
    assert path.read_text() == '<fsr2Index data-value="9" value="1" />'
    assert matches(tmp_path, [entry])


def test_a_corrupt_saved_attribute_is_skipped_on_restore(tmp_path):
    from upscalers.game_config import restore
    path = tmp_path / 'system.xml'
    path.write_text('<fsr2Index value="1" />')
    restore([{'state': 'set', 'path': str(path), 'tag': 'fsr2Index', 'attribute': 123, 'value': '1'}])
    assert path.read_text() == '<fsr2Index value="1" />'


def test_an_automatic_update_adds_fsr2_to_an_install_made_with_the_older_recipe(tmp_path):
    from upscalers.game_config import add_new, apply, restore
    original = SYSTEM_XML.read_bytes().replace(b'<API>kSettingAPI_DX12</API>', b'<API>kSettingAPI_Vulkan</API>')
    path = tmp_path / SETTINGS
    path.parent.mkdir(parents=True)
    path.write_bytes(original)
    older = apply(tmp_path, [(SETTINGS, 'API', 'kSettingAPI_DX12')])
    records = add_new(tmp_path, older, [(SETTINGS, 'API', 'kSettingAPI_DX12'), (SETTINGS, 'fsr2Index', '1', 'value', '0')])
    assert [(record['tag'], record['state']) for record in records] == [('API', 'set'), ('fsr2Index', 'set')]
    assert b'<fsr2Index value="1" />' in path.read_bytes()
    restore(records)
    assert path.read_bytes() == original


def _f37u_install(steam, fake_catalog, proc, monkeypatch, fsr2='0'):
    """RDR2 as PDC-F37U (#1665) left it: installed with the recipe that only switched the API, `fsr2Index` still off."""
    import json
    report = json.loads((Path(__file__).parent / 'fixtures/upscalers/rdr2_pdc_f37u.json').read_text())
    original = SYSTEM_XML.read_bytes().replace(b'<fsr2Index value="0" />', f'<fsr2Index value="{fsr2}" />'.encode())
    path = _prefix_settings(steam, original)
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, game_config=((SETTINGS, 'API', 'kSettingAPI_DX12'),)))
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    recorded = [{key: entry[key] for key in ('tag', 'value', 'before', 'state')} for entry in service.game(APPID)['install']['game_config']]
    assert recorded == report['install']['game_config']
    _rdr2_recipe(monkeypatch)
    return service, path, original


def test_launching_an_install_from_the_older_recipe_turns_fsr2_on_without_reinstalling(steam, fake_catalog, proc, monkeypatch):
    service, path, original = _f37u_install(steam, fake_catalog, proc, monkeypatch)
    service.session_started(APPID)
    assert b'<fsr2Index value="1" />' in path.read_bytes()
    records = service.game(APPID)['install']['game_config']
    assert [(record['tag'], record['state'], record['before']) for record in records] == [
        ('API', 'set', 'kSettingAPI_Vulkan'), ('fsr2Index', 'set', '0')]
    service.session_started(APPID)
    assert len(service.game(APPID)['install']['game_config']) == 2
    service.uninstall(APPID)
    assert path.read_bytes() == original.replace(b'<API>kSettingAPI_DX12</API>', b'<API>kSettingAPI_Vulkan</API>')


def test_launching_keeps_an_fsr2_mode_the_user_already_picked(steam, fake_catalog, proc, monkeypatch):
    service, path, _ = _f37u_install(steam, fake_catalog, proc, monkeypatch, fsr2='2')
    service.session_started(APPID)
    assert b'<fsr2Index value="2" />' in path.read_bytes()
    assert service.game(APPID)['install']['game_config'][-1]['state'] == 'already'
