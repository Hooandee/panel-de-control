import json
import os
from pathlib import Path

import pytest

from upscalers import diagnostics, games, logread
from upscalers.service import UpscalerService


def make_service(tmp_path, log_text, engine='optiscaler', appid='292030'):
    target = tmp_path / 'game'
    target.mkdir()
    (target / 'OptiScaler.log').write_text(log_text)
    service = UpscalerService(str(tmp_path), str(tmp_path / 'state'), 'rdna2')
    install = {'engine': engine, 'target': str(target), 'build': 'fsr-4.1.1', 'installed_at': 1}
    service._game_state(appid)['install'] = install
    return service, install


MHW_LOG = (Path(__file__).parent / 'fixtures/upscalers/mhw_fsr_lite.txt').read_text()


def test_ditto_custom_ffx_is_not_fsr_and_load_is_not_execution(tmp_path):
    service, install = make_service(tmp_path, (
        '[01:32:10.707724] [I] TryCreateOptiFeature Creating FSR 3.X upscaler feature\n'
        '[01:32:10.719936] [I] CustomProviders::Load Loaded custom DittoSR from S:\\game\\OptiScaler\\custom\\DittoSR\\ffx\\amd_fidelityfx_dx12.dll\n'
        '[01:33:12.556350] [I] FeatureProvider_Dx12::ChangeFeature init successful for FSR 3.X, upscaler changed\n'))
    install['build'] = 'dittosr-0.7.1'
    path = Path(install['target']) / 'OptiScaler/custom/DittoSR/ffx/dittosr.log'
    path.parent.mkdir(parents=True)
    loaded = '01:32:10.718 DittoSR 0.7.1 loaded from S:\\game\\OptiScaler\\custom\\DittoSR\\ffx\\\n'
    ran = '01:33:12.568 DittoSR ran (frame 1)\n'
    path.write_text(loaded)
    assert service.live('292030')['result'] == 'loaded'
    path.write_text(loaded + ran)
    os.utime(path, (1, 1))
    assert service.live('292030')['result'] == 'loaded'
    path.write_text(loaded + 'noise\n' * 180000 + '01:33:12.556 dispatch 0: render 852x533 -> 1280x800, jitter -0.4375 0.3889\n' + ran)
    live = service.live('292030')
    assert (live['result'], live['provider_name'], live['provider_version']) == ('active', 'DittoSR', '0.7.1')
    assert live['resolution'] == {'render': [852, 533], 'output': [1280, 800]}
    path.write_text(loaded + ran + loaded)
    assert service.live('292030')['result'] == 'loaded'
    path.write_text(loaded + ran)
    with (Path(install['target']) / 'OptiScaler.log').open('a') as log:
        log.write('[01:35:10.123456] [I] FeatureProvider_Dx12::ChangeFeature init successful for FSR 3.X, upscaler changed\n')
    assert service.live('292030')['result'] == 'loaded'


def test_sparking_reads_current_context_and_frame_generation(tmp_path, monkeypatch):
    service = UpscalerService(str(tmp_path), str(tmp_path / 'state'), 'rdna3')
    game = games.Installed('1790600', 'Sparking', tmp_path, 4)
    monkeypatch.setattr(service, '_find', lambda appid: game)
    path = tmp_path / 'SparkingZERO/Binaries/Win64/Upscaler/Upscaler.log'
    path.parent.mkdir(parents=True)
    context = ('[18:51:57.0] [info] fsr: Created FSR 4.1.2 context for 2880x1620 -> 3840x2160\n'
               '[18:51:57.1] [info] ffxfg: frame generation on\n')
    path.write_text(context)
    os.utime(path, (1, 1))
    service.session_started(game.appid)
    assert service.live(game.appid)['result'] == 'not_patched'
    path.write_text(context)
    live = service.live(game.appid)
    assert live['fg'] and live['resolution']['render'] == [2880, 1620]
    path.write_text(context + '[18:51:58.1] [info] ffxfg: frame generation off\n')
    assert service.live(game.appid)['fg'] is False
    path.write_text(context + '[18:51:59.1] [info] fsr: Destroyed FSR context\n')
    assert service.live(game.appid)['result'] == 'not_patched'


def test_gta_iv_needs_current_helper_and_healthy_injections(tmp_path, monkeypatch):
    service = UpscalerService(str(tmp_path), str(tmp_path / 'state'), 'rdna3')
    game = games.Installed('12210', 'Grand Theft Auto IV', tmp_path, 4)
    monkeypatch.setattr(service, '_find', lambda appid: game)
    path = tmp_path / 'GTAIV/DLSS-IV.log'
    path.parent.mkdir()
    context = ('DLSS-IV build 67a3523 release\n'
               '  host: FSR provider in use: "4.1.2"  (FSR 4, id 0xF5A5CA1E01001002, from amd_fidelityfx_loader_dx12.dll)\n'
               '  host: FSR context ready: 2227x1253 -> 3840x2160, flags 0x39\n  resolve on\n')
    healthy = '  health at frame 11893 (+217327 ms): 9000 injected this session, 300 this period, no faults\n'
    path.write_text(context + healthy)
    os.utime(path, (1, 1))
    service.session_started('12210')
    assert service.live('12210')['result'] == 'not_patched'
    path.write_text(context)
    assert service.live('12210')['result'] == 'not_patched'
    padding = ('x' * 1023 + '\n') * 4200
    path.write_text(context + padding * 2 + healthy)
    live = service.live('12210')
    assert live['result'] == 'active' and live['provider_version'] == '4.1.2'
    assert live['resolution'] == {'render': [2227, 1253], 'output': [3840, 2160]}
    assert not live.get('provider_model')
    with path.open('a') as stream:
        stream.write('  resolve off')
    assert service.live('12210')['result'] == 'not_patched'
    with path.open('a') as stream:
        stream.write('\n  resolve on\n' + healthy)
    assert service.live('12210')['result'] == 'active'
    for stop in ('  host: FSR dispatch failed 1', '  resolve off', healthy.replace('300 this period', '0 this period')):
        path.write_text(context + healthy + padding + stop + '\n' + padding)
        assert service.live('12210')['result'] == 'not_patched'
    path.write_text(context + padding + '  resolve off\n' + padding + healthy)
    assert service.live('12210')['result'] == 'not_patched'


def test_mhw_normal_log_requires_success_after_last_context_and_does_not_infer_lite(tmp_path):
    info = '\n'.join(line for line in MHW_LOG.splitlines() if '[I]' in line)
    service, install = make_service(tmp_path, info, appid='582010')
    path = Path(install['target']) / 'OptiScaler/plugins/MHW-FSR.log'
    assert service.live('582010')['result'] != 'active'
    path.parent.mkdir(parents=True)
    context = '21:32:11.513 [INF] [  556] FSR upscale context created: 1280x720 -> 1920x1080, flags 0x29 (HDR: ON), version 0xf5a5ca1e01001002 (FSR 4.1.2)\n'
    ok = '21:32:25.123 [INF] [  556] FSR(TAA) evaluate #512 ok (0 resets since #256)\n'
    path.write_text(context + ok)
    live = service.live('582010')
    assert live['resolution'] == {'render': [1280, 720], 'output': [1920, 1080]}
    assert live['provider_model'] is None
    for stop in (context, 'game: DLSS/FSR active state -> OFF', '[ERR] evaluate failed',
                 '22:11:12.123 [INF] [  360] MHW-FSR 1.5.1 loaded from S:\\game\\MHW-FSR.asi'):
        path.write_text(context + ok + stop)
        assert service.live('582010')['resolution'] is None
        assert service.live('582010')['result'] != 'active'
    path.write_text(context + ok)
    os.utime(path, (1, 1))
    assert service.live('582010')['resolution'] is None
    assert service.live('582010')['result'] != 'active'


def test_mhw_lite_from_linked_sdk_context(tmp_path):
    service, install = make_service(tmp_path, MHW_LOG, appid='582010')
    live = service.live('582010')
    assert (live['provider_version'], live['provider_model']) == ('4.1.2', 'Lite')
    assert diagnostics.snapshot(install)['observed']['provider_model'] == 'Lite'
    os.utime(Path(install['target']) / 'OptiScaler.log', (1, 1))
    service.session_started('582010', runtime=False)
    assert service.live('582010')['provider_model'] is None


@pytest.mark.parametrize('text', [
    MHW_LOG.partition('FFXFeatureDx12::InitFFX')[0],
    MHW_LOG.replace('INT8 Lite: true', 'INT8 Lite: false'),
    MHW_LOG.replace('1EE8', '0000'),
    MHW_LOG.replace('handle: F4240', 'handle: 000000'),
    MHW_LOG + '\n[E] ffxDispatch_Dx12 failed\n',
    MHW_LOG.replace('Created with upscaling_dx12: DE0F840', 'Created with upscaling_dx12: 0000000'),
    MHW_LOG.replace('::hkIsSupported FP8', '\n[log gap]\n::hkIsSupported FP8'),
    '\n'.join(line for line in MHW_LOG.splitlines() if '[D]' not in line),
    MHW_LOG.replace('Created with upscaling_dx12: DE0F840', 'Failed to create context'),
    MHW_LOG.replace('CreateDLSSContext context created: 1EE8', 'CreateDLSSContext context created: 42'),
    MHW_LOG + '\nCreating new fsr31 upscaler\n',
    MHW_LOG + '\nFFXFeatureDx12::InitFFX _createContext!\n',
    MHW_LOG + '\nffxCreateContext_Dx12 context created: 2ABC\n',
])
def test_mhw_rejects_unconfirmed_or_replaced_lite_context(tmp_path, text):
    service, _ = make_service(tmp_path, text, appid='582010')
    assert service.live('582010')['provider_model'] is None


def test_sdk_drops_old_model_when_backend_switch_is_outside_read_window(tmp_path, monkeypatch):
    monkeypatch.setattr(logread, 'HEAD_BYTES', len(MHW_LOG.encode()) + 1)
    monkeypatch.setattr(logread, 'MAX_BYTES', 128)
    text = MHW_LOG + '\nCreating new fsr31 upscaler\n' + 'frame\n' * 100
    service, _ = make_service(tmp_path, text, appid='582010')
    assert service.live('582010')['provider_model'] is None


def test_mhw_late_first_read_catches_up_without_claiming_unread_frames(tmp_path, monkeypatch):
    monkeypatch.setattr(logread, 'HEAD_BYTES', 4096)
    monkeypatch.setattr(logread, 'MAX_BYTES', 128)
    frame = '[22:24:31.502108] [D] FFXFeatureDx12::EvaluateInternal Dispatch!!\n'
    service, install = make_service(tmp_path, MHW_LOG + frame * 300, appid='582010')
    for _ in range(4):
        state = service.live('582010')
    assert state['provider_model'] == 'Lite'
    with (Path(install['target']) / 'OptiScaler.log').open('a') as stream:
        stream.write(frame * 300 + 'Creating new fsr31 upscaler\n')
    assert service.live('582010')['provider_model'] is None


def test_mhw_recovers_after_noisy_debug_session(tmp_path, monkeypatch):
    monkeypatch.setattr(logread, 'HEAD_BYTES', 4096)
    monkeypatch.setattr(logread, 'MAX_BYTES', 128)
    reload = ''.join(line for line in MHW_LOG.splitlines(keepends=True) if 'VersionDx12' not in line)
    service, _ = make_service(tmp_path, MHW_LOG + '[I] noise\n' * 900 + reload, appid='582010')
    assert service.live('582010')['provider_model'] is None
    assert service.live('582010')['provider_model'] == 'Lite'


def test_mhw_quality_reload_keeps_sdk_version_but_rechecks_model(tmp_path):
    service, install = make_service(tmp_path, MHW_LOG, appid='582010')
    path = Path(install['target']) / 'OptiScaler.log'
    frame = '[22:24:31.502108] [D] FFXFeatureDx12::EvaluateInternal Dispatch!!\n'
    with path.open('a') as stream:
        stream.write(frame * 87000)
    assert service.live('582010')['provider_model'] == 'Lite'
    # OptiScaler reports VersionDx12 once per DLL, not on the second context.
    with path.open('a') as stream:
        stream.write('\n'.join(line.replace('1EE8', '1EE9').replace('INT8: false', 'INT8: true')
                               for line in MHW_LOG.splitlines()[2:] if 'VersionDx12' not in line) + '\n')
    assert service.live('582010')['provider_model'] == 'INT8'
    path.write_text('Creating new fsr31 upscaler\n')
    assert service.live('582010')['provider_model'] is None


@pytest.mark.parametrize(('probe', 'model'), [('FP8', 'FP8'), ('INT8', 'INT8'), ('INT8 RDNA2', 'INT8 RDNA2')])
def test_sdk_prefers_first_supported_model_on_last_probe(tmp_path, probe, model):
    text = MHW_LOG.replace('4.1.2', '4.1.3').replace(f'{probe}: false', f'{probe}: true')
    service, _ = make_service(tmp_path, text, appid='582010')
    live = service.live('582010')
    assert (live['provider_version'], live['provider_model']) == ('4.1.3', model)


def test_live_reports_observed_fsr_family_without_installed_version(tmp_path):
    service, install = make_service(tmp_path,
        'OptiScaler v0.9.4 loaded\nCreating new fsr31 upscaler\n'
        'amdxcffx64.dll loaded\nUpdateProviderEx result: 0\n'
        'Render Resolution: 960x540, Display Resolution 1920x1080\n')
    live = service.live('292030')
    assert live['provider_family'] == 'fsr'
    assert live['provider_name'] == 'FSR'
    assert live['provider_version'] is None
    assert live['provider_confidence'] == 'family_only'
    assert live['provider_source'] == 'optiscaler_log'
    assert live['resolution'] is None
    assert live['resolution_source'] == 'initialization_only'
    assert live['initial_resolution'] == {'render': [960, 540], 'output': [1920, 1080]}
    report = diagnostics.snapshot(install)
    assert report['applied']['build'] == 'fsr-4.1.1'
    assert report['observed']['initial_resolution'] == {'render': [960, 540], 'output': [1920, 1080]}
    assert 'resolution' not in report['observed']
    assert report['observed']['resolution_source'] == 'initialization_only'
    for key in ('provider_family', 'provider_name', 'provider_version', 'provider_source', 'provider_confidence'):
        assert report['observed'][key] == live[key]


@pytest.mark.parametrize('text', [
    'amdxcffx64.dll loaded\nUpdateProviderEx result: 0\n',
    'Creating new /home/private/provider upscaler\n',
    'OptiScaler v4.1.1 loaded\n',
])
def test_live_does_not_infer_provider_from_library_injector_or_unknown_token(tmp_path, text):
    service, _ = make_service(tmp_path, text)
    live = service.live('292030')
    assert live['provider_family'] is None
    assert live['provider_name'] is None
    assert live['provider_version'] is None
    assert live['provider_confidence'] == 'unknown'
    assert '/home/' not in json.dumps(live)


def test_live_stale_provider_is_unknown(tmp_path):
    service, install = make_service(tmp_path, 'Creating new fsr31 upscaler\n')
    install['verification_since'] = 100
    os.utime(tmp_path / 'game/OptiScaler.log', (1, 1))
    assert service.live('292030')['provider_family'] is None


@pytest.mark.parametrize('token,family,name', [
    ('FSR 3.X/4', 'fsr', 'FSR'), ('FSR 4.1.2 Lite', 'fsr', 'FSR'),
    ('DLSS', 'dlss', 'DLSS'), ('XeSS', 'xess', 'XeSS'),
])
def test_observed_family_never_promotes_route_version(tmp_path, token, family, name):
    service, _ = make_service(tmp_path, f'Creating new {token} upscaler\n')
    live = service.live('292030')
    assert live['provider_family'] == family
    assert live['provider_name'] == name
    assert live['provider_version'] is None


def test_latest_unrecognized_route_clears_observed_family(tmp_path):
    service, _ = make_service(tmp_path, 'Creating new fsr31 upscaler\nCreating new unknown upscaler\n')
    assert service.live('292030')['provider_family'] is None


def test_initial_dimensions_do_not_become_live_after_provider_switch(tmp_path):
    service, install = make_service(tmp_path,
        '[I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\n'
        '[I] IFeature::SetInitParameters Render Resolution: 960x540, Display Resolution 1920x1080, Quality: 1\n'
        '[I] init successful for XeSS, upscaler changed\n')
    entry = service._game_state('292030')
    entry['history'] = [{'build': install['build']}]
    live = service.live('292030')
    assert live['provider_family'] == 'xess'
    assert live['resolution'] is None
    assert live['resolution_source'] == 'initialization_only'
    assert live['initial_resolution'] == {'render': [960, 540], 'output': [1920, 1080]}
    verification = service.verify('292030')
    assert 'resolution' not in verification['facts']
    assert verification['facts']['initial_resolution']['render'] == [960, 540]
    assert entry['history'][-1]['facts']['initial_resolution']['render'] == [960, 540]
    assert 'resolution' not in entry['history'][-1]['facts']
    assert diagnostics.snapshot(install)['observed']['initial_resolution']['render'] == [960, 540]


def test_ffxv_quality_change_reports_latest_initialization_without_claiming_runtime_resolution(tmp_path):
    service, _ = make_service(tmp_path,
        '[15:33:00.435185] [I] NVSDK_NGX_D3D11_CreateFeature Creating new FSR 3.X/4 w/Dx12 feature\n'
        '[15:33:00.435277] [I] IFeature::SetInitParameters Render Resolution: 1920x1080, Display Resolution 1920x1080, Quality: 5\n'
        '[15:35:58.891213] [I] NVSDK_NGX_D3D11_CreateFeature Creating new FSR 3.X/4 w/Dx12 feature\n'
        '[15:35:58.891392] [I] IFeature::SetInitParameters Render Resolution: 1440x810, Display Resolution 1920x1080, Quality: 0\n')
    live = service.live('292030')
    assert live['result'] == 'active'
    assert live['resolution'] is None
    assert live['resolution_source'] == 'initialization_only'
    assert live['initial_resolution'] == {'render': [1440, 810], 'output': [1920, 1080]}


def test_missing_or_stale_dimensions_have_no_initial_or_current_readback(tmp_path):
    service, install = make_service(tmp_path,
        'Render Resolution: 960x540, Display Resolution 1920x1080\n')
    install['verification_since'] = 100
    os.utime(tmp_path / 'game/OptiScaler.log', (1, 1))
    for remove in (False, True):
        if remove:
            (tmp_path / 'game/OptiScaler.log').unlink()
        live = service.live('292030')
        assert live['resolution'] is None
        assert live['resolution_source'] == 'unavailable'
        observed = diagnostics.snapshot(install)['observed']
        assert observed['resolution_source'] == 'unavailable'
        assert 'resolution' not in observed
        assert 'initial_resolution' not in observed


def test_upgrade_keeps_legacy_history_dimensions_only_as_initial(tmp_path):
    service, install = make_service(tmp_path, '')
    service._game_state('292030')['history'] = [{
        'build': install['build'], 'result': 'active',
        'facts': {'resolution': {'render': [960, 540], 'output': [1920, 1080]}, 'upscaler': 'XeSS'},
    }]
    service._save()
    reloaded = UpscalerService(str(tmp_path), str(tmp_path / 'state'), 'rdna2')
    facts = reloaded._game_state('292030')['history'][-1]['facts']
    assert 'resolution' not in facts
    assert facts['initial_resolution'] == {'render': [960, 540], 'output': [1920, 1080]}
    assert facts['resolution_source'] == 'initialization_only'
    assert facts['upscaler'] == 'XeSS'
    reloaded._save()
    assert reloaded._load() == reloaded.state


@pytest.mark.parametrize('events,expected', [
    ('ffxCreateContext_Dx12 context created: 1EE8\nCreateDLSSContext renderWidth: 960\nhk_xessD3D11Execute\n', 'XeSS'),
    ('hk_xessD3D11Execute\nffxCreateContext_Dx12 context created: 1EE8\nCreateDLSSContext renderWidth: 960\n', 'FSR3'),
    ('ffxCreateContext_Dx12 context created: 1EE8\nffxFsr2ContextCreate_Dx11 context created: 42\n', 'FSR2'),
    ('hk_xessD3D11Execute\nCreateDLSSContext\n', 'XeSS'),
    ('hk_xessD3D12Execute\nCreateDLSSContext\n', 'XeSS'),
    ('hk_xessVKExecute\nCreateDLSSContext\n', 'XeSS'),
    ('ffxFsr3ContextCreate_Dx12 context created: 42\nCreateDLSSContext\n', 'FSR3'),
])
def test_latest_explicit_input_wins_over_earlier_ffx_context(tmp_path, events, expected):
    service, _ = make_service(tmp_path, events)
    assert service.verify('292030')['facts']['input'] == expected


D3D11_LOG = (
    '[13:20:25.453743] [I] NVSDK_NGX_D3D11_CreateFeature Creating new FSR 3.X w/Dx12 feature\n'
    '[13:20:25.453838] [I] IFeature::SetInitParameters Render Resolution: 752x423, Display Resolution 1280x720, Quality: 3\n'
    '[13:20:26.217677] [I] WithDx12::GetD3D12DeviceFromD3D11 D3D12 interop device created on D3D11 adapter: AMD Custom GPU\n'
)


def test_a_d3d11_game_bridged_to_d3d12_counts_as_running(tmp_path):
    from upscalers import logread
    (tmp_path / logread.LOG_NAME).write_text(D3D11_LOG)
    facts = logread.read(tmp_path)
    assert logread.verdict(facts) == 'active'
    assert 'input' not in facts
    assert facts['initial_resolution'] == {'render': [752, 423], 'output': [1280, 720]}
    assert logread.provider_observation(facts)['provider_family'] == 'fsr'


def test_d3d12_backend_does_not_identify_the_game_input(tmp_path):
    from upscalers import logread
    (tmp_path / logread.LOG_NAME).write_text('[I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\nCreateDLSSContext\n')
    facts = logread.read(tmp_path)
    assert (facts['upscaler'], facts.get('input'), logread.verdict(facts)) == ('fsr31', None, 'active')
    (tmp_path / logread.LOG_NAME).write_text('[I] NVSDK_NGX_D3D11_Init_Ext AppId: 100980011\n')
    assert logread.verdict(logread.read(tmp_path)) == 'loaded'


@pytest.mark.parametrize('before,after,expected', [
    ('', '', None),
    ('[D] hk_xessD3D11Execute\n[D] CreateDLSSContext\n', '', 'XeSS'),
    ('', '[D] hk_xessD3D11Execute\n[D] CreateDLSSContext\n', 'XeSS'),
    ('[D] CreateDLSSContext\n', '', None),
])
def test_d3d11_backend_creation_does_not_identify_the_game_input(tmp_path, before, after, expected):
    from upscalers import logread
    excerpt = (Path(__file__).parent / 'fixtures/upscalers/d3d11_exposure_fallback.log').read_text()
    service, install = make_service(tmp_path, before + excerpt + after)
    entry = service._game_state('292030')
    entry['history'] = [{'build': install['build']}]
    facts = service.verify('292030')['facts']
    assert facts.get('input') == expected
    assert entry['history'][-1]['facts'].get('input') == expected
    assert diagnostics.snapshot(install)['observed'].get('input') == expected
    assert facts['upscaler'] == 'FSR 3.X/4 w/Dx12'
    assert facts['errors'] == 1
    assert logread.verdict(facts) == 'active'


@pytest.mark.parametrize('marker', ['CreateDLSSContext', 'CreateXeSSContext', 'CreateFSR2Context', 'CreateFSR3Context'])
def test_unattributed_context_names_do_not_prove_input(tmp_path, marker):
    service, _ = make_service(tmp_path, f'[D] {marker}\n')
    assert 'input' not in service.verify('292030')['facts']


FSR4_LOG = Path(__file__).parent / 'fixtures/upscalers/fsr4_lite_provider_gow_rdna2.log'


def test_driver_query_in_zero_dawn_does_not_name_the_rendering_provider(tmp_path):
    service, install = make_service(tmp_path,
        'OptiScaler v10.0.0-dev (a1e0e193) loaded\n'
        'Upscaler support - fsr4: int8 lite (forced), dlss: false\n'
        '[I] TryCreateOptiFeature Creating FSR 3.X upscaler feature\n'
        '[I] FSR4DriverDll::QueryProvider amdxcffx64.dll provider for 10000: 4.1.1 *, id: F5A5CA1E81001001, struct version: 2\n'
        '[I] FeatureProvider_Dx12::ChangeFeature Creating new FSR 3.X upscaler\n'
        "[I] FFXFeatureDx12::InitFFX Using OptiScaler auto exposure instead of FSR's\n"
        '[I] FeatureProvider_Dx12::ChangeFeature init successful for FSR 3.X, upscaler changed\n')
    live = service.live('292030')
    assert (live['provider_family'], live['provider_version'], live['provider_model']) == ('fsr', None, None)
    assert live['provider_confidence'] == 'family_only'
    observed = diagnostics.snapshot(install)['observed']
    assert (observed['provider_version'], observed['provider_model']) == (None, None)
    assert observed['fsr4_model'] == 'int8 lite'


@pytest.mark.parametrize('created', ['', '[I] init successful for XeSS, upscaler changed\n'])
def test_fsr4_provider_query_alone_does_not_name_what_runs(tmp_path, created):
    # OptiScaler queries the FSR 4 provider while loading, before (and whether or not) FSR runs.
    service, _ = make_service(tmp_path, FSR4_LOG.read_text() + created)
    live = service.live('292030')
    assert live['provider_version'] is None
    assert live.get('provider_model') is None
    assert live['provider_confidence'] != 'log_provider'


def test_explicit_successful_fsr4_lite_names_version_and_model(tmp_path):
    service, _ = make_service(tmp_path,
        '[I] Creating new FSR 4.1.2 Lite upscaler\n'
        '[I] FeatureProvider_Vk::ChangeFeature init successful for FSR 4.1.2 Lite, upscaler changed\n')
    live = service.live('292030')
    assert (live['provider_version'], live['provider_model'], live['provider_confidence']) == ('4.1.2', 'Lite', 'log_provider')


@pytest.mark.parametrize('tail', [
    '[I] Creating new FSR 3.1 upscaler\n',
    "[I] Creating new FSR 3.X upscaler\n[E] Can't process Vulkan textures!\n",
])
def test_fsr4_provider_is_not_claimed_when_an_older_fsr_runs(tmp_path, tail):
    service, _ = make_service(tmp_path, FSR4_LOG.read_text() + tail)
    assert service.live('292030')['provider_version'] is None


@pytest.mark.parametrize(('scope', 'result', 'tail', 'expected'), [
    (True, 'The operation was successful.', '', '4.1.1'),
    (False, 'The operation was successful.', '', None),
    (True, 'An error occurred that is not further specified.', '', None),
    (True, 'The operation was successful.', '[I] Creating new FSR 3.X upscaler\n', None),
])
def test_only_successful_driver_creation_inside_the_optiscaler_context_confirms_a_version(tmp_path, scope, result, tail, expected):
    service, _ = make_service(tmp_path,
        '[I] FSR4DriverDll::QueryProvider amdxcffx64.dll provider for 10000: 4.1.1 *, id: 1, struct version: 2\n'
        '[I] TryCreateOptiFeature Creating FSR 3.X upscaler feature\n'
        + ('[D] FFXFeatureDx12::InitFFX _createContext!\n' if scope else '')
        + f'[I] FSR4DriverProviderDx12::CreateContext Created driver upscaler context, result: {result}\n'
        + tail)
    live = service.live('292030')
    assert live['provider_version'] == expected
    assert live['provider_model'] is None
