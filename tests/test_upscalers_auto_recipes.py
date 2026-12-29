import logging
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_upscalers import steam as steam, fake_catalog as fake_catalog, dll_catalog as dll_catalog, proc as proc, _service, APPID
from upscalers import auto_recipes, catalog, latest, prefix_dependencies, recipes
from upscalers.assets import AssetError
from upscalers.service import UpscalerError


@pytest.fixture
def automatic(steam, fake_catalog, proc, monkeypatch, tmp_path):
    service = _service(steam, fake_catalog, proc)
    selected = SimpleNamespace(revision=1, dependencies=('luma-test',))
    monkeypatch.setattr(auto_recipes, 'plan', lambda recipe, installed: selected)
    monkeypatch.setattr(auto_recipes, 'assets', lambda selected: [])
    addon = tmp_path / 'addon'
    addon.write_bytes(b'addon')
    monkeypatch.setattr(auto_recipes, 'sources', lambda selected, paths, store=None: {'Luma-test.addon': addon})
    monkeypatch.setattr(auto_recipes, 'verbs', lambda selected: ('vcrun2022',))
    calls = []
    receipt = {'state': 'prepared'}
    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda *args, **kwargs: receipt)
    monkeypatch.setattr(prefix_dependencies, 'publish', lambda *args: (calls.append('publish'), receipt.update(state='published')))
    monkeypatch.setattr(prefix_dependencies, 'rollback', lambda *args: (calls.append('rollback'), receipt.update(state='rolled_back')))
    monkeypatch.setattr(prefix_dependencies, 'finish', lambda *args: calls.append('finish'))
    monkeypatch.setattr(prefix_dependencies, 'recover_pending', lambda *args: receipt)
    return service, calls, receipt


def test_requires_checkpoint_before_changing_files(automatic, steam):
    service, calls, _ = automatic
    with pytest.raises(UpscalerError, match='recipe_transaction_required'):
        service.install(APPID, {'build': 'fsr-test'})
    assert calls == []
    assert not list(steam[1].rglob('Luma-test.addon'))


def test_recipe_files_and_prefix_committed_after_launch(automatic, steam):
    service, calls, _ = automatic
    checkpoint = service.begin_scaler_transition(APPID)
    result = service.install(APPID, {'build': 'fsr-test'})
    assert result['overrides']
    assert calls == ['publish']
    assert list(steam[1].rglob('Luma-test.addon'))
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert calls == ['publish', 'finish']
    assert service._game_state(APPID)['install']['recipe_dependencies'] == ['luma-test']


def test_failed_launch_restores_files_prefix_and_cleans_on_confirmation(automatic, steam):
    service, calls, receipt = automatic
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert calls == ['publish', 'rollback']
    assert not list(steam[1].rglob('Luma-test.addon'))
    assert service._game_state(APPID).get('install') is None
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert calls == ['publish', 'rollback', 'finish']


def test_existing_verified_prefix_needs_no_transaction(automatic, monkeypatch):
    service, calls, _ = automatic
    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda *args, **kwargs: None)
    monkeypatch.setattr(prefix_dependencies, 'recover_pending', lambda *args: None)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert calls == []


def test_a_missing_mod_warns_but_never_blocks_the_install(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, needs=('mod',)))
    service.install(APPID, {'build': 'fsr-test'})
    assert service._game_state(APPID)['install']['build'] == 'fsr-test'
    info = service.game(APPID)['recipe_info']
    assert 'mod' in info['needs'] and info['blocked'] is False


def test_report_distinguishes_applied_and_current_game_build(steam, fake_catalog, proc, monkeypatch):
    from dataclasses import replace
    service = _service(steam, fake_catalog, proc)
    original = service._find(APPID)
    current = replace(original, build_id='100')
    monkeypatch.setattr(service, '_find', lambda appid, lookup=None: current)
    service.install(APPID, {'build': 'fsr-test'})
    current = replace(original, build_id='200')
    report = service.diagnose(APPID)
    assert report['build_id'] == '200'
    assert report['install']['game_build'] == '100'
    assert report['history'][-1]['game_build'] == '100'


def test_report_preserves_luma_dependency_id_without_raw_configuration():
    from upscalers import diagnostics
    report = diagnostics._report_install({'recipe_dependencies': ['luma-ff7', 'vcrun2022', '../private'],
                                          'env': {'TOKEN': 'private'}, 'edited': {'Secret': 'value'}})
    assert report['recipe_dependencies'] == ['luma-ff7', 'vcrun2022']
    assert 'env' not in report and 'edited' not in report


@pytest.fixture
def configured(automatic, monkeypatch):
    service, _, _ = automatic
    selected = SimpleNamespace(revision=1, dependencies=('luma-test',),
                               configuration={'ReShade.ini': {'Luma.SRUserType': '2'}})
    monkeypatch.setattr(auto_recipes, 'plan', lambda recipe, installed: selected)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    service.finish_scaler_transition(APPID, checkpoint['token'])
    target = Path(service._game_state(APPID)['install']['target'])
    return service, target


def test_runtime_config_survives_legacy_upgrade_and_rollback(configured, monkeypatch):
    import json
    from test_upscalers_scaler_transition import files
    service, target = configured
    manifest = target / '.pdc-upscaler' / 'manifest.json'
    data = json.loads(manifest.read_text())
    data.pop('configuration')
    install = service._game_state(APPID)['install']
    configuration = install.pop('recipe_configuration')
    selected = SimpleNamespace(revision=3, configuration=configuration, dependencies=('luma-test',))
    assert data['files']['ReShade.ini'] == '954a89a301786d4491f1c8795effd46f137a212410034262b9487833f930ce35'
    catalog = auto_recipes.recipe_catalog.bundled()
    original_match = catalog.match
    monkeypatch.setattr(type(catalog), 'match', lambda self, *args, **kwargs: selected if len(args) == 2 else original_match(*args, **kwargs))
    manifest.write_text(json.dumps(data))
    runtime = '[Luma]\nSRUserType=2\n[Luma Advanced]\nShader#008DE6E3=1\n'
    (target / 'ReShade.ini').write_text(runtime)
    before = files(target)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    assert (target / 'ReShade.ini').read_text() == runtime
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(target) == before
    service.finish_scaler_transition(APPID, checkpoint['token'])


def test_runtime_config_released_without_erasing_other_keys(configured):
    service, target = configured
    (target / 'ReShade.ini').write_text('[Luma]\nSRUserType=2\nOther=7\n[Luma Advanced]\nShader#ABC=1\n')
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    assert (target / 'ReShade.ini').read_text() == '[Luma]\nOther=7\n[Luma Advanced]\nShader#ABC=1\n'
    assert not (target / '.pdc-upscaler').exists()
    service.finish_scaler_transition(APPID, checkpoint['token'])


def test_a_replaced_dll_comes_back_with_the_mutable_config(configured):
    from test_upscalers_scaler_transition import files

    service, target = configured
    (target / 'ReShade.ini').write_text('[Luma]\nSRUserType=2\nShader=1\n')
    (target / 'dxgi.dll').write_bytes(b'external dll')
    before = files(target)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(target) == before


def test_config_the_game_rewrote_after_checkpoint_never_blocks(configured):
    service, target = configured
    checkpoint = service.begin_scaler_transition(APPID)
    (target / 'ReShade.ini').write_text('[Luma]\nSRUserType=1\n')
    service.uninstall(APPID)
    assert (target / 'ReShade.ini').read_text() == '[Luma]\nSRUserType=1\n'
    assert service.scaler_transitions.pending(APPID)['token'] == checkpoint['token']
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert not service.scaler_transitions.pending(APPID)


def test_user_owned_value_is_not_reset_on_removal(configured):
    service, target = configured
    text = '[Luma]\nSRUserType=1\nOther=5\n'
    (target / 'ReShade.ini').write_text(text)
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    assert (target / 'ReShade.ini').read_text() == text
    service.finish_scaler_transition(APPID, checkpoint['token'])



def test_switch_to_dll_preserves_runtime_keys_and_rollback(configured, dll_catalog):
    from test_upscalers_scaler_transition import files
    service, target = configured
    runtime = '[Luma]\nSRUserType=2\n[Luma Advanced]\nShader#ABC=1\n'
    (target / 'ReShade.ini').write_text(runtime)
    root = service._find(APPID).root
    before = files(root)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'dll-test'})
    assert (target / 'ReShade.ini').read_text() == '[Luma]\n[Luma Advanced]\nShader#ABC=1\n'
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(root) == before
    service.finish_scaler_transition(APPID, checkpoint['token'])



def test_remake_marks_reshade_tutorial_done_and_takes_it_back(tmp_path):
    from types import SimpleNamespace
    from upscalers import auto_recipes, recipe_catalog
    selected = recipe_catalog.bundled().match('1462040', 'optiscaler', 'linux', 'amd64')
    changes = selected.configuration['ReShade.ini']
    assert changes == {'Luma.SRUserType': '2', 'OVERLAY.TutorialProgress': '4'}
    game, staging = tmp_path / 'game', tmp_path / 'staging'
    game.mkdir(), staging.mkdir()
    original = '[Luma]\nSRUserType=0\n'
    (game / 'ReShade.ini').write_text(original)
    (game / 'backup.ini').write_text(original)
    prepared = auto_recipes.configured_sources(SimpleNamespace(configuration={'ReShade.ini': changes}), game, staging)
    configured = prepared['ReShade.ini'].read_text()
    assert 'TutorialProgress=4' in configured and 'SRUserType=2' in configured
    (game / 'ReShade.ini').write_text(configured)
    auto_recipes.restore_configuration(game / 'ReShade.ini', game / 'backup.ini', changes)
    restored = (game / 'ReShade.ini').read_text()
    assert 'TutorialProgress' not in restored and 'SRUserType=0' in restored


def test_ffxv_skips_dx11_warning_and_restores_third_party_reshade_settings(tmp_path):
    from upscalers import auto_recipes, recipe_catalog
    selected = recipe_catalog.bundled().match('637650', 'optiscaler', 'linux', 'x86_64')
    game, staging = tmp_path / 'game', tmp_path / 'staging'
    game.mkdir(), staging.mkdir()
    original = ('[Luma]\nSRUserType=0\nSkipAPICompatibilityCheck=0\n'
                '[GENERAL]\nEffectSearchPaths=.\\\n[OVERLAY]\nTutorialProgress=0\n')
    (game / 'ReShade.ini').write_text(original)
    (game / 'backup.ini').write_text(original)
    prepared = auto_recipes.configured_sources(selected, game, staging)
    configured = prepared['ReShade.ini'].read_text()
    assert 'SkipAPICompatibilityCheck=1' in configured
    assert '[GENERAL]\nEffectSearchPaths=.\\\n' in configured
    assert (game / 'ReShade.ini').read_text() == original

    (game / 'ReShade.ini').write_text(configured + '[APP]\nPresets=1\n')
    auto_recipes.restore_configuration(game / 'ReShade.ini', game / 'backup.ini', selected.configuration['ReShade.ini'])
    assert (game / 'ReShade.ini').read_text() == original + '[APP]\nPresets=1\n'


def test_recipe_without_proton_prerequisites_never_touches_the_prefix(automatic, steam, monkeypatch):
    service, calls, _ = automatic
    monkeypatch.setattr(auto_recipes, 'verbs', lambda selected: ())
    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda *args: (_ for _ in ()).throw(AssertionError('no prefix')))
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    assert list(steam[1].rglob('Luma-test.addon'))
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert calls == []


def test_windows_components_that_fail_do_not_stop_the_install(automatic, steam, monkeypatch):
    service, calls, _ = automatic

    def failing(*args, **kwargs):
        args[-1].append({'via': 'flatpak', 'result': 'prefix_install_failed', 'detail': 'protontricks (ERROR): no Proton'})
        raise prefix_dependencies.DependencyError('prefix_install_failed')

    monkeypatch.setattr(prefix_dependencies, 'prepare', failing)
    monkeypatch.setattr(prefix_dependencies, 'abandon', lambda *args: calls.append('abandon'))
    monkeypatch.setattr(prefix_dependencies, 'status', lambda *args: {'state': 'missing', 'dependencies': []})
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    assert list(steam[1].rglob('Luma-test.addon'))
    assert service._game_state(APPID)['install']['windows_components_error'] == 'prefix_install_failed'
    assert service.game(APPID)['recipe_info']['windows_components'] == 'missing'
    record = service._game_state(APPID)['windows_components']
    assert record['error'] == 'prefix_install_failed' and record['attempts'][0]['detail'] == 'protontricks (ERROR): no Proton'
    from upscalers import diagnostics
    assert diagnostics.windows_components(record)['attempts'] == [{'via': 'flatpak', 'result': 'prefix_install_failed', 'detail': 'protontricks (ERROR): no Proton'}]
    service.finish_scaler_transition(APPID, checkpoint['token'])
    assert calls == ['abandon']


@pytest.mark.parametrize('reason', ['running', 'cancelled'])
def test_a_game_or_cancellation_that_starts_mid_install_still_stops_it(automatic, monkeypatch, reason):
    service, _, _ = automatic

    def running(*args, **kwargs):
        if reason == 'cancelled':
            service.cancel()
            assert kwargs['cancelled']()
        raise prefix_dependencies.DependencyError(reason)

    monkeypatch.setattr(prefix_dependencies, 'prepare', running)
    service.begin_scaler_transition(APPID)
    with pytest.raises(UpscalerError, match=reason):
        service.install(APPID, {'build': 'fsr-test'})


def test_an_abandoned_staging_is_removed_and_one_in_use_is_left(tmp_path, monkeypatch):
    from upscalers.games import Installed
    library = tmp_path / 'Steam'
    root = library / 'steamapps/common/Game'
    root.mkdir(parents=True)
    compat = library / 'steamapps/compatdata/1462040'
    (compat / 'pfx').mkdir(parents=True)
    transaction = compat.parent / '.pdc-dependencies-1462040'
    (transaction / 'compat/pfx').mkdir(parents=True)
    (transaction / 'receipt.json').write_text(json.dumps({'appid': '1462040', 'compatdata': str(compat), 'transaction': str(transaction),
                                                          'dependencies': ['vcrun2022'], 'state': 'failed', 'verified': False}))
    game = Installed('1462040', 'Game', root, 4)
    monkeypatch.setattr(prefix_dependencies.games, 'library_paths', lambda home: [library])
    monkeypatch.setattr(prefix_dependencies.games, 'running_under', lambda *args: False)
    proc = tmp_path / 'proc'
    proc.mkdir()

    def busy(*args):
        raise prefix_dependencies.DependencyError('prefix_process_running')

    with monkeypatch.context() as patched:
        patched.setattr(prefix_dependencies, '_guard_transaction', busy)
        prefix_dependencies.abandon(str(tmp_path), game, str(proc))
        assert transaction.exists()
    prefix_dependencies.abandon(str(tmp_path), game, str(proc))
    assert not transaction.exists() and (compat / 'pfx').is_dir()


@pytest.mark.parametrize("gpu,proton", [("intel", True), ("rdna3", False), ("unknown", True)])
def test_horizon_unlocker_only_applies_to_amd_steam_proton(gpu, proton):
    recipe = recipes.recipe_for("1151640", platform="linux", arch="x86_64")
    targeted = recipes.for_config_target(recipe, gpu, steam_proton=proton)
    assert not targeted.dependencies and not targeted.native_dlls
    assert "Spoofing.Dxgi" not in targeted.ini
    assert targeted.recommended_input is None


def test_forbidden_west_uses_native_fsr_without_zero_dawn_loader():
    recipe = recipes.recipe_for("2420110", platform="linux", arch="x86_64")
    assert recipe.exe == "HorizonForbiddenWest.exe"
    assert recipe.recommended_input == "fsr31" and recipe.effective_api == "d3d12"
    assert not recipe.dependencies and not recipe.native_dlls


@pytest.fixture
def horizon_unlocker(steam, fake_catalog, proc, monkeypatch):
    from dataclasses import replace
    from upscalers import recipe_catalog

    appid = '1151640'
    service = _service(steam, fake_catalog, proc)
    installed = replace(service._find(APPID), appid=appid, name='Horizon Zero Dawn Complete Edition')
    monkeypatch.setattr(service, '_find', lambda *args: installed)
    monkeypatch.setattr(recipe_catalog.host_platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(recipe_catalog.host_platform, 'machine', lambda: 'x86_64')
    game = installed.root
    (game / 'HorizonZeroDawn.exe').write_bytes(b'MZ' + b'\0' * 4096)
    (game / 'nvngx_dlss.dll').write_bytes(b'shipped DLSS')

    matched = recipe_catalog.bundled().match(appid, 'optiscaler')
    asset, = auto_recipes.assets(matched)
    payload = service.cache.unpacked(asset)
    payload.mkdir(parents=True)
    (payload / '.complete').write_text(asset.sha256)
    (payload / 'winmm.dll').write_bytes(b'upstream DLL')
    (payload / 'unused.dll').write_bytes(b'unused')
    calls = []
    def prepare(home, installed, verbs, *args, **kwargs):
        calls.append(verbs)
        return {'state': 'prepared'}

    monkeypatch.setattr(prefix_dependencies, 'prepare', prepare)
    monkeypatch.setattr(prefix_dependencies, 'publish', lambda *args: calls.append('publish'))
    monkeypatch.setattr(prefix_dependencies, 'rollback', lambda *args: calls.append('rollback'))
    monkeypatch.setattr(prefix_dependencies, 'finish', lambda *args: calls.append('finish'))
    return service, appid, game, calls


def test_horizon_unlocker_installs_and_rolls_back_as_a_managed_recipe(horizon_unlocker):
    from upscalers import games

    service, appid, game, calls = horizon_unlocker
    checkpoint = service.begin_scaler_transition(appid)
    result = service.install(appid, {'build': 'fsr-test', 'proxy': 'winmm.dll'})
    assert result['overrides'] == ['dxgi=n,b', 'winmm=n,b']
    assert (game / 'winmm.dll').read_bytes() == b'upstream DLL'
    assert (game / 'dxgi.dll').read_bytes() == b'injector'
    assert 'Dxgi=false' in (game / 'OptiScaler.ini').read_text()
    assert not (game / 'unused.dll').exists()
    assert (game / 'nvngx_dlss.dll').read_bytes() == b'shipped DLSS'
    service.record_added_args(appid, [], ['winmm=n,b'])
    result = service.finish_scaler_transition(appid, checkpoint['token'], True)
    assert result['removed_overrides'] == ['winmm=n,b']
    assert not (game / 'winmm.dll').exists()
    assert not (game / 'dxgi.dll').exists()
    assert not (game / games.MANIFEST_DIR).exists()
    assert calls == [('vcrun2022',), 'publish', 'rollback']


def test_horizon_refuses_existing_winmm_before_install(horizon_unlocker):
    service, appid, game, calls = horizon_unlocker
    previous = game / 'WiNmM.dll'
    previous.write_bytes(b'user winmm')
    service.begin_scaler_transition(appid)
    with pytest.raises(UpscalerError, match='dll_conflict'):
        service.install(appid, {'build': 'fsr-test'})
    assert previous.read_bytes() == b'user winmm'
    assert not calls
    assert not (game / 'dxgi.dll').exists()


def test_horizon_preserves_a_loader_added_while_preparing_the_prefix(horizon_unlocker, monkeypatch):
    service, appid, game, _ = horizon_unlocker
    foreign = game / 'WinMM.dll'
    monkeypatch.setattr(prefix_dependencies, 'publish', lambda *_: foreign.write_bytes(b'other'))
    checkpoint = service.begin_scaler_transition(appid)
    with pytest.raises(UpscalerError, match='dll_conflict'):
        service.install(appid, {'build': 'fsr-test'})
    service.finish_scaler_transition(appid, checkpoint['token'], True)
    assert foreign.read_bytes() == b'other'
    assert not (game / 'dxgi.dll').exists()


def test_horizon_reports_when_every_alternative_proxy_is_occupied(horizon_unlocker):
    from upscalers import games
    from test_upscalers_scaler_transition import files

    service, appid, game, calls = horizon_unlocker
    for name in games.PROXY_NAMES:
        if name != 'winmm.dll':
            (game / name.upper()).write_bytes(b'user DLL')
    before = files(game)
    service.begin_scaler_transition(appid)
    with pytest.raises(UpscalerError, match='mod_conflict'):
        service.install(appid, {'build': 'fsr-test', 'proxy': 'winmm.dll'})
    assert files(game) == before
    assert not calls


def test_horizon_reuses_its_proxy_and_skips_foreign_alias(horizon_unlocker):
    service, appid, game, _ = horizon_unlocker
    (game / 'DXGI.dll').write_bytes(b'user DXGI')
    first = service.begin_scaler_transition(appid)
    assert service.install(appid, {'build': 'fsr-test'})['overrides'] == ['version=n,b', 'winmm=n,b']
    service.finish_scaler_transition(appid, first['token'])

    second = service.begin_scaler_transition(appid)
    choice = {'build': 'fsr-test', 'proxy': 'winmm.dll'}
    assert service.install(appid, choice)['overrides'] == ['version=n,b', 'winmm=n,b']
    assert (game / 'DXGI.dll').read_bytes() == b'user DXGI'
    service.finish_scaler_transition(appid, second['token'])

    service.begin_scaler_transition(appid)
    assert service.install(appid, choice)['overrides'] == ['version=n,b', 'winmm=n,b']


@pytest.mark.parametrize('has_prior', [False, True])
def test_horizon_runtime_failure_leaves_existing_install_in_place_and_allows_retry(horizon_unlocker, monkeypatch, has_prior):
    from test_upscalers_scaler_transition import files

    service, appid, game, calls = horizon_unlocker
    if has_prior:
        service.gpu = 'unknown'
        service.install(appid, {'build': 'fsr-test'})
        service.gpu = 'rdna2'
    before = files(game)
    before_install = service._game_state(appid).get('install')
    first = service.begin_scaler_transition(appid)

    def fail(*args, **kwargs):
        raise prefix_dependencies.DependencyError('prefix_install_failed')

    with monkeypatch.context() as patched:
        patched.setattr(prefix_dependencies, 'prepare', fail)
        patched.setattr(prefix_dependencies, 'abandon', lambda *args: calls.append('abandon'))
        with pytest.raises(UpscalerError, match='prefix_install_failed'):
            service.install(appid, {'build': 'fsr-test'})
        assert files(game) == before
        assert service._game_state(appid).get('install') == before_install
        assert calls == ['abandon']
    service.finish_scaler_transition(appid, first['token'], True)
    service.finish_scaler_transition(appid, first['token'])

    service.begin_scaler_transition(appid)
    assert service.install(appid, {'build': 'fsr-test'})['overrides'] == ['dxgi=n,b', 'winmm=n,b']


def test_horizon_rejects_two_spellings_before_touching_game(horizon_unlocker):
    from test_upscalers_scaler_transition import files

    service, appid, game, calls = horizon_unlocker
    (game / 'winmm.dll').write_bytes(b'one')
    (game / 'WINMM.dll').write_bytes(b'two')
    if sum(path.name.casefold() == 'winmm.dll' for path in game.iterdir()) != 2:
        pytest.skip('requires a case-sensitive filesystem')
    before = files(game)
    service.begin_scaler_transition(appid)
    with pytest.raises(UpscalerError, match='dll_conflict'):
        service.install(appid, {'build': 'fsr-test'})
    assert files(game) == before
    assert not calls


def test_horizon_refuses_a_linked_cache_with_a_valid_marker(horizon_unlocker):
    service, appid, game, calls = horizon_unlocker
    selected = auto_recipes.plan(service._recipe(appid, None, service._find(appid)), service._find(appid))
    asset, = auto_recipes.assets(selected)
    payload = service.cache.unpacked(asset)
    outside = payload.rename(payload.with_name('outside'))
    payload.symlink_to(outside)
    with pytest.raises(auto_recipes.RecipeError, match='recipe_files_invalid'):
        auto_recipes.sources(selected, {asset.id: payload})
    service.begin_scaler_transition(appid)
    with pytest.raises(AssetError, match='unsafe_archive'):
        service.install(appid, {'build': 'fsr-test'})
    assert not calls and not (game / 'winmm.dll').exists()


def test_horizon_repairs_only_the_asset_with_a_missing_recipe_member(horizon_unlocker, monkeypatch):
    service, appid, game, calls = horizon_unlocker
    selected = auto_recipes.plan(service._recipe(appid, None, service._find(appid)), service._find(appid))
    asset, = auto_recipes.assets(selected)
    payload = service.cache.unpacked(asset)
    (payload / 'winmm.dll').unlink()
    repairs = []
    fetches = []
    original_fetch = service._fetch_assets

    def fetch(*args):
        fetches.append(args)
        return original_fetch(*args)

    def repair(affected_asset, members, cancelled):
        assert not (game / 'dxgi.dll').exists()
        assert not calls
        repairs.append((affected_asset.id, members))
        (payload / 'winmm.dll').write_bytes(b'upstream DLL')

    monkeypatch.setattr(service, '_fetch_assets', fetch)
    monkeypatch.setattr(service.cache, 'repair_missing_members', repair, raising=False)
    service.begin_scaler_transition(appid)
    assert service.install(appid, {'build': 'fsr-test'})['overrides'] == ['dxgi=n,b', 'winmm=n,b']
    assert repairs == [(asset.id, {'winmm.dll'})]
    assert len(fetches) == 1


# Files luma-ue asks for that Luma latest-897 no longer ships (PDC-FGHU, #1949).
LUMA_UE_GONE = {
    'Luma/Unreal Engine/Ashen_DepthDesaturation_0x5D8168DF.ps_5_0.hlsl',
    'Luma/Unreal Engine/Ashen_PostProcess_0x0E11A2AB.ps_5_0.hlsl',
    'Luma/Unreal Engine/TheAscent_HUD_0x67F5B2A7.ps_5_0.hlsl',
    'Luma/Unreal Engine/TheAscent_Overlay_0x9F7FC5A3.ps_5_0.hlsl',
    'Luma/Unreal Engine/TheAscent_SwapchainCopy_0xCB51E127.ps_5_0.hlsl',
    'Luma/Unreal Engine/includes/Common.hlsl',
    'Luma/Unreal Engine/includes/GameCBuffers.hlsl',
    'Luma/Unreal Engine/includes/Settings.hlsl',
}


@pytest.fixture
def terminator(steam, fake_catalog, proc, monkeypatch):
    """Terminator: Resistance with Luma latest-897 resolved as the newest release, as in PDC-FGHU."""
    import hashlib
    import zipfile
    from dataclasses import replace
    from upscalers import recipe_catalog

    appid = '954740'
    service = _service(steam, fake_catalog, proc)
    installed = replace(service._find(APPID), appid=appid, name='Terminator: Resistance', build_id='7881686')
    monkeypatch.setattr(service, '_find', lambda *args: installed)
    monkeypatch.setattr(recipe_catalog.host_platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(recipe_catalog.host_platform, 'machine', lambda: 'x86_64')
    exe = installed.root / 'Terminator/Binaries/Win64/Terminator-Win64-Shipping.exe'
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b'MZ' + b'\0' * 4096)
    monkeypatch.setattr(prefix_dependencies, 'prepare', lambda *args, **kwargs: {'state': 'prepared'})
    for name in ('publish', 'rollback', 'finish'):
        monkeypatch.setattr(prefix_dependencies, name, lambda *args: None)

    selected = recipe_catalog.bundled().match(appid, 'optiscaler', game_build='7881686')
    pinned, = auto_recipes.assets(selected)
    monkeypatch.setitem(latest.TRACKS, pinned.id, catalog.Track('Filoppi/Luma-Framework', r'Luma-Unreal_Engine\.zip', False))
    luma, = (item for item in auto_recipes.dependencies(selected) if item.kind == 'game_files')
    members = set(luma.files.values())
    assert LUMA_UE_GONE <= members

    archive = exe.parents[4] / 'newest.zip'
    with zipfile.ZipFile(archive, 'w') as out:
        for member in members - LUMA_UE_GONE:
            out.writestr(member, b'newest')
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    newest = replace(pinned, sha256=digest, size=archive.stat().st_size)
    service.cache.file(newest).parent.mkdir(parents=True)
    archive.rename(service.cache.file(newest))
    resolve = service.latest.resolve
    monkeypatch.setattr(service.latest, 'resolve', lambda asset: newest if asset.id == pinned.id else resolve(asset))

    def seed_pinned(files):
        root = service.cache.unpacked(pinned)
        for member in files:
            (root / member).parent.mkdir(parents=True, exist_ok=True)
            (root / member).write_bytes(b'pinned')
        (root / '.complete').write_text(pinned.sha256)

    return service, appid, exe.parent, pinned, members, seed_pinned


def test_a_newer_luma_without_the_recipe_files_installs_the_catalog_release(terminator, caplog):
    service, appid, target, pinned, members, seed_pinned = terminator
    seed_pinned(members)
    service.logger = logging.getLogger('upscalers')
    with caplog.at_level(logging.INFO):
        service.begin_scaler_transition(appid)
        service.install(appid, {'build': 'fsr-test'})
    assert (target / 'Luma/Unreal Engine/includes/Common.hlsl').read_bytes() == b'pinned'
    assert (target / 'Luma-Unreal Engine.addon').read_bytes() == b'pinned'
    component = next(item for item in service.state['games'][appid]['install']['components'] if item['id'] == pinned.id)
    assert component == {'id': pinned.id, 'sha256': pinned.sha256, 'source': 'pinned', 'fallback': 'layout'}
    assert 'missing=8' in caplog.text and 'result=recipe_files_invalid next=catalog_release' in caplog.text


def test_the_catalog_release_is_repaired_when_its_own_cache_lost_a_file(terminator, monkeypatch):
    service, appid, target, pinned, members, seed_pinned = terminator
    lost = 'Luma/Unreal Engine/includes/Common.hlsl'
    seed_pinned(members - {lost})
    repair = service.cache.repair_missing_members

    def repair_pinned(asset, wanted, cancelled):
        if asset.sha256 != pinned.sha256:
            return repair(asset, wanted, cancelled)
        assert wanted == {lost}
        seed_pinned(wanted)

    monkeypatch.setattr(service.cache, 'repair_missing_members', repair_pinned)
    service.begin_scaler_transition(appid)
    service.install(appid, {'build': 'fsr-test'})
    assert (target / lost).read_bytes() == b'pinned'


def test_a_catalog_release_without_the_recipe_files_is_not_reported_as_an_unpack_failure(terminator, monkeypatch):
    service, appid, target, pinned, members, seed_pinned = terminator
    seed_pinned(members - LUMA_UE_GONE)
    monkeypatch.setattr(service.cache, '_download', lambda *args: None)
    unpack = service.cache._unpack

    def unpack_pinned(asset, destination=None):
        if asset.sha256 != pinned.sha256:
            return unpack(asset, destination)
        destination.mkdir()

    monkeypatch.setattr(service.cache, '_unpack', unpack_pinned)
    service.begin_scaler_transition(appid)
    with pytest.raises((UpscalerError, AssetError), match='recipe_files_invalid'):
        service.install(appid, {'build': 'fsr-test'})
    assert [path.name for path in target.iterdir()] == ['Terminator-Win64-Shipping.exe']
