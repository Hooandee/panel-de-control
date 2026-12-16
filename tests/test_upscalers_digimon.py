import pytest

from test_upscalers import _service, _write, fake_catalog as fake_catalog, proc as proc, steam as steam
from upscalers import auto_recipes, catalog, ini, recipe_catalog
from upscalers.service import UpscalerError


@pytest.mark.parametrize('mode', ['0', '2'])
def test_digimon_reshade_and_optiscaler_have_separate_proxies(steam, fake_catalog, proc, monkeypatch, mode):
    # GFAD: no native temporal input. ReShade provides FFX, not the injector.
    appid = '1984270'
    name = 'Digimon Story Time Stranger'
    root = steam[1].with_name(name)
    _write(root.parents[1] / f'appmanifest_{appid}.acf',
           f'"AppState" {{ "appid" "{appid}" "name" "{name}" "installdir" "{name}" '
           '"StateFlags" "4" "buildid" "23514637" }')
    _write(root / f'{name}.exe', b'MZ' + bytes(4096))
    monkeypatch.setattr(recipe_catalog.host_platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(recipe_catalog.host_platform, 'machine', lambda: 'x86_64')
    service = _service(steam, fake_catalog, proc)
    recipes = recipe_catalog.for_game(appid)
    selected = recipes.match(appid, 'optiscaler', game_build='23514637')
    assert selected and not recipes.match(appid, 'optiscaler', game_build='1')
    for spec in auto_recipes.assets(selected):
        unpacked = fake_catalog / 'cache' / spec.sha256 / 'unpacked'
        for dep in auto_recipes.dependencies(selected):
            if dep.asset == spec.id:
                for member in dep.files.values():
                    _write(unpacked / member, member)
        _write(unpacked / '.complete', spec.sha256)
    monkeypatch.setitem(catalog.BUILDS, 'fsr-4.1.2-beta', catalog.Build(
        'fsr-4.1.2-beta', 'fsr', '4.1.2', ('rdna2',), 3, 3, archive=catalog.OPTISCALER_BETA, extra_dir='OptiScaler'))
    choice = {'build': 'fsr-4.1.2-beta', 'model': 'lite', 'proxy': 'dxgi.dll'}
    checkpoint = service.begin_scaler_transition(appid)
    other = _write(root / 'DXGI.dll', b'existing ReShade')
    with pytest.raises(UpscalerError, match='dll_conflict'):
        service.install(appid, choice)
    assert other.read_bytes() == b'existing ReShade'
    other.unlink()
    result = service.install(appid, choice)
    service.finish_scaler_transition(appid, checkpoint['token'])
    assert set(result['overrides']) == {'winmm=n,b', 'dxgi=n,b'}
    assert (root / 'winmm.dll').read_bytes() == b'nightly injector'
    assert (root / 'dxgi.dll').read_text() == 'ReShade64.dll'
    assert (root / 'DigimonDLSS.addon64').is_file()
    config = (root / 'ReShade.ini').read_text()
    assert ini.read(config, 'DigimonDLSS.Upscaler') == '2'
    assert ini.read(config, 'DigimonDLSS.Mode') == '1'
    _write(root / 'ReShade.ini', ini.apply(config, {'DigimonDLSS.Mode': mode, 'INPUT.KeyOverlay': '36,0,0,0'}))
    checkpoint = service.begin_scaler_transition(appid)
    service.install(appid, choice)
    service.finish_scaler_transition(appid, checkpoint['token'])
    assert ini.read((root / 'ReShade.ini').read_text(), 'DigimonDLSS.Mode') == mode
    assert ini.read((root / 'ReShade.ini').read_text(), 'INPUT.KeyOverlay') == '36,0,0,0'
    manifest = root.parents[1] / f'appmanifest_{appid}.acf'
    manifest.write_text(manifest.read_text().replace('23514637', '23514638'))
    with pytest.raises(UpscalerError, match='recipe_unsupported'):
        service.install(appid, choice)
    assert (root / 'DigimonDLSS.addon64').is_file()
    manifest.write_text(manifest.read_text().replace('23514638', '23514637'))
    _write(root / 'DigimonDLSS.log', 'FSR dispatch 2 returned: ok')
    with (root / 'ReShade.ini').open('a') as stream:
        stream.write('\n[GENERAL]\nNoDebugInfo=1\n')
    edited = (root / 'ReShade.ini').read_bytes()
    checkpoint = service.begin_scaler_transition(appid)
    service.uninstall(appid)
    service.finish_scaler_transition(appid, checkpoint['token'], rollback=True)
    assert (root / 'ReShade.ini').read_bytes() == edited
    checkpoint = service.begin_scaler_transition(appid)
    service.uninstall(appid)
    service.finish_scaler_transition(appid, checkpoint['token'])
    assert {path.name for path in root.iterdir()} == {f'{name}.exe'}
