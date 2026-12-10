import os
from pathlib import Path

import pytest

from test_upscalers import APPID as WITCHER_APPID, _service, steam, fake_catalog, proc  # noqa: F401
from upscalers import game_config, recipe_catalog, recipes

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
    # PDC-Z63N (#1470): RDR2 starts in Vulkan, where FSR 2 with OptiScaler quits the game; DirectX 12 runs.
    original = SYSTEM_XML.read_bytes()
    path = _prefix_settings(rdr2_steam, original)
    service = _service(rdr2_steam, fake_catalog, proc)
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is True
    text = path.read_bytes()
    assert b'<API>kSettingAPI_DX12</API>' in text and text.replace(b'kSettingAPI_DX12', b'kSettingAPI_Vulkan') == original
    assert [entry['state'] for entry in service.game(APPID)['install']['game_config']] == ['set']
    service.install(APPID, {'build': 'fsr-test'})
    service.uninstall(APPID)
    assert path.read_bytes() == original


def test_a_setting_the_user_changed_since_stays_theirs(rdr2_steam, fake_catalog, proc):
    path = _prefix_settings(rdr2_steam, SYSTEM_XML.read_bytes())
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    changed = path.read_bytes().replace(b'kSettingAPI_DX12', b'kSettingAPI_Vulkan').replace(b'<fsr2Index value="0" />', b'<fsr2Index value="1" />')
    path.write_bytes(changed)
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    service.uninstall(APPID)
    assert path.read_bytes() == changed


def test_without_the_games_settings_yet_nothing_is_written(rdr2_steam, fake_catalog, proc):
    # The game writes system.xml on its first launch: before that the page still says how to switch.
    service = _service(rdr2_steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)["recipe_info"]["game_config_matches"] is False
    assert [entry['state'] for entry in service.game(APPID)['install']['game_config']] == ['missing']
    home, game = rdr2_steam
    assert not (game.parents[2] / 'steamapps/compatdata').exists()
    service.uninstall(APPID)


def test_ini_recipe_settings_preserve_line_endings_and_restore_the_owned_key(tmp_path):
    path = tmp_path / "Documents/The Witcher 3/dx12user.settings"
    path.parent.mkdir(parents=True)
    original = b"[PostProcess]\r\nAAMode=6\r\n[Rendering]\r\nAllowDLSS=true\r\n"
    path.write_bytes(original)
    entries = (("Documents/The Witcher 3/dx12user.settings", "Rendering.AllowDLSS", "false"),)

    receipt = game_config.apply(tmp_path, entries)
    assert game_config.matches(tmp_path, entries)
    assert path.read_bytes() == original.replace(b"AllowDLSS=true", b"AllowDLSS=false")
    game_config.restore(receipt)
    assert path.read_bytes() == original
