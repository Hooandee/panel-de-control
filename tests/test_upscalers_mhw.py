import pytest

from test_upscalers import _service, _write, fake_catalog as fake_catalog, proc as proc, steam as steam
from upscalers import auto_recipes, catalog, diagnostics, ini, prefix_dependencies, recipe_catalog
from upscalers.service import UpscalerError


@pytest.fixture
def world(steam, fake_catalog, proc, monkeypatch):
    # The bundled DLSS 1.1.13 cannot supply an OptiScaler input.
    root = steam[1].with_name('Monster Hunter World')
    _write(root.parents[1] / 'appmanifest_582010.acf',
           '"AppState" { "appid" "582010" "name" "Monster Hunter: World" "installdir" "Monster Hunter World" '
           '"StateFlags" "4" "buildid" "15539686" }')
    _write(root / 'MonsterHunterWorld.exe', b'MZ' + bytes(4096))
    _write(root / 'nvngx_dlss.dll', b'1.1.13')
    _write(root / 'graphics_option.ini', '[GraphicsOption]\r\nResolution=1920x1080\r\nNVIDIA DLSS=Off\r\nDirectX12Enable=Off\r\n')
    monkeypatch.setattr(recipe_catalog.host_platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(recipe_catalog.host_platform, 'machine', lambda: 'x86_64')
    service = _service(steam, fake_catalog, proc)
    local = recipe_catalog.for_game('582010')
    selected = local.match('582010', 'optiscaler', game_build='15539686')
    assert selected and selected.recommended_build == 'fsr-4.1.2-beta'
    assert not local.match('582010', 'optiscaler', game_build='15539687')
    for spec in auto_recipes.assets(selected):
        unpacked = fake_catalog / 'cache' / spec.sha256 / 'unpacked'
        for dep in auto_recipes.dependencies(selected):
            if dep.asset == spec.id:
                for member in dep.files.values():
                    _write(unpacked / member.replace('/', '\\'), '[FSR]\nQualityPreset=NativeAA\nFsr4Model=Auto\n' if member.endswith('.ini') else member)
        _write(unpacked / '.complete', spec.sha256)
    monkeypatch.setitem(catalog.BUILDS, 'fsr-4.1.2-beta', catalog.Build(
        'fsr-4.1.2-beta', 'fsr', '4.1.2', ('rdna2',), 3, 3, archive=catalog.OPTISCALER_BETA, extra_dir='OptiScaler'))
    verbs = []
    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda home, game, required, *args, **kwargs: verbs.extend(required))
    return service, root, verbs


@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"])
def test_world_installs_bridge_and_restores_only_owned_settings(world, bom):
    service, root, verbs = world
    graphics = root / 'graphics_option.ini'
    graphics.write_bytes(bom + graphics.read_bytes())
    checkpoint = service.begin_scaler_transition('582010')
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'quality', 'model': 'lite'}
    result = service.install('582010', choice)
    service.finish_scaler_transition('582010', checkpoint['token'])
    assert verbs == ['vcrun2022']
    assert (root / 'd3dcompiler_47.dll').is_file()
    assert set(result['overrides']) == {'dinput8=n,b', 'd3dcompiler_47=n,b'}
    assert (root / 'OptiScaler.asi').read_bytes() == b'nightly injector'
    assert (root / 'dinput8.dll').read_text() == 'dinput8.dll'
    assert not (root / 'dxgi.dll').exists()
    assert not (root / 're2_fw_config.txt').exists()
    assert ini.read((root / 'OptiScaler.ini').read_text(), 'Log.LogLevel') == '2'
    assert ini.read((root / 'OptiScaler.ini').read_text(), 'Plugins.LoadAsiPlugins') == 'true'
    assert ini.read((root / 'OptiScaler.ini').read_text(), 'fakenvapi.LowLatencyOutput') == '7'
    plugin = root / 'OptiScaler/plugins/MHW-FSR.ini'
    assert plugin.with_suffix('.asi').is_file()
    assert ini.read(plugin.read_text(), 'FSR.QualityPreset') == 'Quality'
    assert ini.read(plugin.read_text(), 'FSR.Fsr4Model') == 'Lite'
    assert graphics.read_text().count('[GraphicsOption]') == 1
    assert 'NVIDIA DLSS=On' in graphics.read_text() and 'DirectX12Enable=On' in graphics.read_text()
    graphics.write_bytes(graphics.read_bytes().replace(b'1920x1080', b'1280x720'))
    assert diagnostics.snapshot(service._game_state('582010')['install'])['applied']['mhw_graphics']['GraphicsOption.NVIDIA DLSS'] == 'On'
    service.configure('582010', {**choice, 'quality': 'balanced', 'sharpness': 'high'})
    assert ini.read(plugin.read_text(), 'FSR.QualityPreset') == 'Balanced'
    assert ini.read(plugin.read_text(), 'FSR.Sharpness') == '0.60'
    assert ini.read((root / 'OptiScaler.ini').read_text(), 'Sharpness.OverrideSharpness') == 'false'
    assert service.configure('582010', {**choice, 'quality': 'ultra'})['options']['quality'] == 'performance'
    plugin.with_suffix('.log').write_text('session')
    checkpoint = service.begin_scaler_transition('582010')
    service.uninstall('582010')
    service.finish_scaler_transition('582010', checkpoint['token'])
    assert not plugin.with_suffix('.log').exists()
    assert not (root / 'dinput8.ini').exists() and not (root / 'd3dcompiler_47.dll').exists()
    assert not (plugin.parent / 'MHW-FSR-LICENSE.txt').exists()
    assert not plugin.exists() and not (root / 'dinput8.dll').exists() and not (root / 'OptiScaler.asi').exists()
    assert graphics.read_bytes() == bom + b'[GraphicsOption]\r\nResolution=1280x720\r\nNVIDIA DLSS=Off\r\nDirectX12Enable=Off\r\n'


def test_world_reconfigures_legacy_auto_latency_but_respects_manual_output(world):
    service, root, _ = world
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'quality', 'model': 'lite'}
    token = service.begin_scaler_transition('582010')['token']
    service.install('582010', choice)
    service.finish_scaler_transition('582010', token)
    path = root / 'OptiScaler.ini'
    key = 'fakenvapi.LowLatencyOutput'
    path.write_text(ini.apply(path.read_text(), {key: 'auto'}))
    service.configure('582010', {**choice, 'quality': 'balanced'})
    assert ini.read(path.read_text(), key) == '7'
    service.set_ini('582010', key, '3')
    service.configure('582010', choice)
    assert ini.read(path.read_text(), key) == '3'


@pytest.mark.parametrize('manual', [False, True])
def test_world_repair_keeps_custom_plugin_settings(world, manual):
    service, root, _ = world
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'quality', 'model': 'lite'}
    plugin = root / 'OptiScaler/plugins/MHW-FSR.ini'
    config = root / 'OptiScaler.ini'
    key = 'fakenvapi.LowLatencyOutput'
    for quality in ('quality', 'balanced'):
        checkpoint = service.begin_scaler_transition('582010')
        service.install('582010', {**choice, 'quality': quality})
        service.finish_scaler_transition('582010', checkpoint['token'])
        if quality == 'quality':
            service.set_ini('582010', key, '3')
            if manual:
                config.write_text(ini.apply(config.read_text(), {key: '4'}))
            plugin.write_text(plugin.read_text() + '\n[Keys]\nToggle=F10\n')
    assert ini.read(config.read_text(), key) == ('4' if manual else '3')
    assert ini.read(plugin.read_text(), 'Keys.Toggle') == 'F10'
    assert ini.read(plugin.read_text(), 'FSR.QualityPreset') == 'Balanced'


def test_world_repairs_legacy_dxgi_and_can_roll_back_before_steam_confirms(world, monkeypatch):
    service, root, _ = world
    appid = '582010'
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'balanced', 'model': 'lite', 'proxy': 'dxgi.dll'}
    with monkeypatch.context() as legacy:
        legacy.setattr(service, '_recipe', lambda *args, **kwargs: None)
        service.install(appid, choice)
    old = (root / 'dxgi.dll').read_bytes()
    graphics = (root / 'graphics_option.ini').read_bytes()
    assert service.game(appid)['install']['status'] == 'pending'
    assert service.game(appid)['install']['repair_build'] == choice['build']
    for rollback in (True, False):
        token = service.begin_scaler_transition(appid)['token']
        result = service.install(appid, choice)
        assert set(result['overrides']) == {'dinput8=n,b', 'd3dcompiler_47=n,b'}
        assert not (root / 'dxgi.dll').exists()
        service.finish_scaler_transition(appid, token, rollback=rollback)
        if rollback:
            assert (root / 'dxgi.dll').read_bytes() == old
            assert (root / 'graphics_option.ini').read_bytes() == graphics
            assert not (root / 'dinput8.dll').exists()
            assert not (root / 'd3dcompiler_47.dll').exists()
            assert not list((root / 'OptiScaler/plugins').glob('MHW-FSR*'))
            assert service.game(appid)['install']['repair_build'] == choice['build']
    assert 'repair_build' not in service.game(appid)['install']
    assert ini.read((root / 'OptiScaler/plugins/MHW-FSR.ini').read_text(), 'FSR.QualityPreset') == 'Balanced'


def test_world_preserves_existing_loader(world):
    service, root, verbs = world
    loader = _write(root / 'DINPUT8.dll', b'other loader')
    service.begin_scaler_transition('582010')
    with pytest.raises(UpscalerError, match='dll_conflict'):
        service.install('582010', {'build': 'fsr-4.1.2-beta'})
    assert loader.read_bytes() == b'other loader' and not verbs


@pytest.mark.parametrize("automatic", [False, True])
def test_world_reports_failed_prerequisites_after_rollback(world, monkeypatch, automatic):
    service, root, _ = world

    def fail(home, installed, verbs, logger, proc, attempts, **kwargs):
        attempts.extend([
            {'via': 'flatpak', 'result': 'prefix_install_failed', 'detail': 'regedit.exe returned status 139'},
            {'via': 'steam-redist', 'result': 'prefix_install_failed', 'detail': 'steam_redist_failed:245'},
        ])
        raise prefix_dependencies.DependencyError('prefix_install_failed', 'steam_redist_failed:245')

    prepare = prefix_dependencies.prepare
    monkeypatch.setattr(prefix_dependencies, 'prepare', fail)
    checkpoint = service.begin_scaler_transition('582010')
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'quality'}
    service.begin('install', '582010', choice)
    service.run(service.install, '582010', choice)
    assert service.job()['error'] == 'prefix_install_failed'
    service.finish_scaler_transition('582010', checkpoint['token'], rollback=True)
    report = next(game for game in service.report()['games'] if game['appid'] == '582010')
    last = report['recipe']['prefix']['last_install']
    assert last['error'] == 'prefix_install_failed'
    assert last['attempts'][-1]['detail'] == 'steam_redist_failed:245'
    assert not (root / 'dinput8.dll').exists()

    service.finish_scaler_transition('582010', checkpoint['token'])
    monkeypatch.setattr(prefix_dependencies, 'prepare', prepare)
    checkpoint = service.begin_scaler_transition('582010')
    service.install('582010', choice)
    if automatic:
        assert service._restore_automatic('582010', service.scaler_transitions.pending('582010'))
    else:
        service.finish_scaler_transition('582010', checkpoint['token'], rollback=True)
    report = next(game for game in service.report()['games'] if game['appid'] == '582010')
    retry = report['recipe']['prefix']['last_install']
    assert retry['at'] > last['at']
    assert retry['error'] is None and retry['game_entry_restored'] is True
    assert not (root / 'dinput8.dll').exists()


@pytest.mark.parametrize("failure,expected", [
    (prefix_dependencies.DependencyError('prefix_readback_failed'), 'prefix_readback_failed'),
    (PermissionError('/private/path'), 'PermissionError'),
])
def test_world_reports_prefix_publish_failure(world, monkeypatch, failure, expected):
    service, _, _ = world

    def fail(*args):
        raise failure

    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda *args, **kwargs: {'state': 'prepared'})
    monkeypatch.setattr(prefix_dependencies, 'publish', fail)
    service.begin_scaler_transition('582010')
    choice = {'build': 'fsr-4.1.2-beta', 'quality': 'quality'}
    service.begin('install', '582010', choice)
    service.run(service.install, '582010', choice)
    report = next(game for game in service.report()['games'] if game['appid'] == '582010')
    last = report['recipe']['prefix']['last_install']
    assert last['error'] == expected
    assert '/private/path' not in str(last)


def test_world_first_run_before_preparing_dependencies(world):
    service, root, verbs = world
    (root / 'graphics_option.ini').unlink()
    service.begin_scaler_transition('582010')
    with pytest.raises(UpscalerError, match='prefix_unavailable'):
        service.install('582010', {'build': 'fsr-4.1.2-beta'})
    assert not verbs
