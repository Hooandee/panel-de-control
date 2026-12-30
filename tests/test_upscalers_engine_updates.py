import http.client
import io
import json
import socket
import tarfile
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from upscalers import engine_updates, lsfg
from upscalers.service import UpscalerService


MANIFEST = b'{"layer": {"library_path": "../../../lib/liblsfg-vk-layer.so"}}'


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(engine_updates, 'fetch', Mock(side_effect=OSError('offline')))


def release(number, **fields):
    filename = f'MAKO-Renderer-v{number}-linux.tar.xz'
    return {'tag_name': f'render-v{number}', 'assets': [{
        'name': filename, 'size': 1024, 'digest': 'sha256:' + 'a' * 64,
        'browser_download_url': f'https://github.com/eugeniosegala/MAKO/releases/download/render-v{number}/{filename}',
    }], **fields}


def test_mako_discovers_latest_stable_same_major(monkeypatch):
    releases = [release('4.6.1'), release('4.8.0'), release('4.9.0', prerelease=True),
                release('4.10.0', draft=True), release('5.0.0'), release('4.6.0')]
    monkeypatch.setattr(engine_updates, 'fetch', lambda *_: json.dumps(releases).encode())
    assert engine_updates.discover('mako', '4.6.0')['version'] == '4.8.0'
    assert engine_updates.discover('mako', '4.8.0') is None


def test_mako_rejects_unverified_or_wrong_origin_assets(monkeypatch):
    no_digest = release('4.7.0')
    no_digest['assets'][0]['digest'] = None
    other_origin = release('4.8.0')
    other_origin['assets'][0]['browser_download_url'] = 'https://example.invalid/mako.tar.xz'
    monkeypatch.setattr(engine_updates, 'fetch', lambda *_: json.dumps([no_digest, other_origin]).encode())
    assert engine_updates.discover('mako', '4.6.0') is None


def test_lsfg_discovery_ignores_prerelease_and_other_major(monkeypatch):
    html = b'<a href="lsfg-vk-2.0.1.tar.xz"><a href="lsfg-vk-2.1.0.tar.xz"><a href="lsfg-vk-3.0.0.tar.xz"><a href="lsfg-vk-2.2.0-rc1.tar.xz">'
    monkeypatch.setattr(engine_updates, 'fetch', lambda *_: html)
    assert engine_updates.discover('lsfg', 'lsfg-vk-2.0.0')['version'] == '2.1.0'
    assert engine_updates.discover('lsfg', '2.1.0') is None


@pytest.fixture
def service(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    proc = tmp_path / 'proc'
    process = proc / '100'
    process.mkdir(parents=True)
    (process / 'environ').write_bytes(b'HOME=/home/test\0')
    (process / 'cmdline').write_bytes(b'/usr/bin/steam\0')
    result = UpscalerService(str(home), str(tmp_path / 'state'), 'rdna2', proc=str(proc))
    old = tmp_path / 'old'
    for name in lsfg.LAYER_FILES:
        path = old / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(MANIFEST if name.endswith('.json') else b'old layer')
    result.lsfg.install(old, 'lsfg-vk-2.0.0')
    result.lsfg.set_game('42', 'Game', {'multiplier': 3})
    return result


def snapshot(service):
    engine = service.lsfg
    return {path: path.read_bytes() for path in [engine.manifest_path, engine.config_path,
            *(engine.local / name for name in lsfg.INSTALLED.values())]}


def candidate(monkeypatch):
    value = {'version': '2.0.1', 'url': 'https://builds.lsfg-vk.dev/lsfg-vk-2.0.1.tar.xz'}
    monkeypatch.setattr(engine_updates, 'discover', Mock(return_value=value))
    return value


def archive():
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w:xz') as handle:
        for name in lsfg.LAYER_FILES:
            content = MANIFEST if name.endswith('.json') else b'new ' + name.encode()
            info = tarfile.TarInfo(name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    return output.getvalue()


def test_check_available_does_not_download_or_change_install(service, monkeypatch):
    candidate(monkeypatch)
    before = snapshot(service)
    assert service.refresh_engine('lsfg') == {'state': 'available', 'version': '2.0.0', 'available': '2.0.1'}
    engine_updates.fetch.assert_not_called()
    assert snapshot(service) == before


def test_current_result_is_cached(service, monkeypatch):
    discovery = Mock(return_value=None)
    monkeypatch.setattr(engine_updates, 'discover', discovery)
    assert service.refresh_engine('lsfg', True) == {'state': 'current', 'version': '2.0.0'}
    service.refresh_engine('lsfg')
    discovery.assert_called_once()


def test_offline_check_retains_installation(service):
    before = snapshot(service)
    assert service.refresh_engine('lsfg', True)['state'] == 'failed'
    assert snapshot(service) == before


def test_failed_download_retains_version_and_profiles(service, monkeypatch):
    candidate(monkeypatch)
    before = snapshot(service)
    result = service.refresh_engine('lsfg', True)
    assert result['state'] == 'failed' and result['version'] == '2.0.0'
    assert snapshot(service) == before


def test_running_game_defers_before_download(service, monkeypatch):
    candidate(monkeypatch)
    service.engine_game_running = lambda: True
    before = snapshot(service)
    assert service.refresh_engine('lsfg', True)['state'] == 'deferred'
    engine_updates.fetch.assert_not_called()
    assert snapshot(service) == before


def test_game_starting_during_download_defers_before_publish(service, monkeypatch):
    candidate(monkeypatch)
    before = snapshot(service)
    def download(*_):
        (Path(service.proc) / '100/environ').write_bytes(b'LSFGVK_PROFILE=pdc-42\0')
        return archive()
    monkeypatch.setattr(engine_updates, 'fetch', download)
    assert service.refresh_engine('lsfg', True)['state'] == 'deferred'
    assert snapshot(service) == before


def test_service_updates_lsfg_and_preserves_profile(service, monkeypatch):
    candidate(monkeypatch)
    monkeypatch.setattr(engine_updates, 'fetch', lambda *_: archive())
    assert service.refresh_engine('lsfg', True) == {'state': 'updated', 'version': '2.0.1'}
    assert service.lsfg.status()['version'] == 'lsfg-vk-2.0.1'
    assert service.lsfg.status()['profiles']['42']['multiplier'] == 3


@pytest.mark.parametrize('engine,number', [('lsfg', 'lsfg-vk-2.1.0'), ('mako', '4.8.0')])
def test_install_rpc_does_not_downgrade_installed_engine(service, monkeypatch, engine, number):
    motor = getattr(service, engine)
    monkeypatch.setattr(motor, 'status', lambda: {'installed': True, 'version': number})
    install = Mock(side_effect=AssertionError('must not replace installed engine'))
    monkeypatch.setattr(motor, 'install', install)
    assert getattr(service, engine + '_install')()['version'] == number
    install.assert_not_called()


def proc_file(service, name, content, pid='100'):
    folder = Path(service.proc) / pid
    folder.mkdir(exist_ok=True)
    (folder / name).write_bytes(content)


def blocker(service, engine):
    with pytest.raises(engine_updates.UpdateError) as error:
        service._ensure_engine_idle(engine)
    assert error.value.code == 'engine_deferred'
    return error.value.blocker


def test_idle_guard_ignores_proton_leftovers_outside_the_engine(service):
    proc_file(service, 'environ', b'SteamAppId=1449560\0')
    proc_file(service, 'cmdline', b'Z:\\steam\\xalia.exe\0')
    proc_file(service, 'maps', b'7f00 r-xp /usr/lib/libc.so.6\n')
    for engine in ('lsfg', 'mako', 'mako5'):
        service._ensure_engine_idle(engine)


def test_idle_guard_defers_when_process_maps_the_engine(service):
    proc_file(service, 'comm', b'mako-fg-host\n')
    proc_file(service, 'maps', f'7f00 r-xp 0 0:0 1 {service.mako.prefix5}/lib/libmako-render.so\n'.encode())
    assert blocker(service, 'mako5') == 'in_use:mako-fg-host'
    service._ensure_engine_idle('mako')


def test_idle_guard_matches_real_path_behind_home_symlink(tmp_path):
    real = tmp_path / 'var/home'
    real.mkdir(parents=True)
    (tmp_path / 'home').symlink_to(real)
    proc = tmp_path / 'proc'
    (proc / '100').mkdir(parents=True)
    (proc / '100/comm').write_bytes(b'mako-fg-host\n')
    service = UpscalerService(str(tmp_path / 'home'), str(tmp_path / 'state'), 'rdna2', proc=str(proc))
    (proc / '100/maps').write_bytes(f'7f00 r-xp {real}/.local/share/panel-de-control/mako/5/lib/libmako-render.so\n'.encode())
    assert blocker(service, 'mako5') == 'in_use:mako-fg-host'


def test_idle_guard_finds_engine_mapped_after_a_huge_maps_prefix(service):
    filler = b'7f00 r-xp 0 0:0 1 /usr/lib/libc.so.6\n' * 140000
    assert len(filler) > 4 * 1024 * 1024
    proc_file(service, 'comm', b'mako-fg-host\n')
    proc_file(service, 'maps', filler + f'7f00 r-xp 0 0:0 1 {service.mako.prefix5}/lib/libmako-render.so\n'.encode())
    assert blocker(service, 'mako5') == 'in_use:mako-fg-host'


def test_idle_guard_matches_whole_path_components(service):
    proc_file(service, 'maps', f'{service.mako.prefix5}0/lib/x.so\n'.encode())
    service._ensure_engine_idle('mako5')


def test_idle_guard_defers_on_lsfg_launch_environment(service):
    proc_file(service, 'environ', b'HOME=/x\0LSFGVK_PROFILE=pdc-42\0')
    assert blocker(service, 'lsfg').startswith('in_use:')
    proc_file(service, 'environ', b'LSFG_PROCESS=pdc-42\0')
    assert blocker(service, 'lsfg').startswith('in_use:')


def test_idle_guard_ignores_compositor_mapping_the_implicit_lsfg_layer(service):
    proc_file(service, 'comm', b'gamescope-wl\n')
    proc_file(service, 'maps', f'7f00 r-xp 0 0:0 1 {service.lsfg.local / lsfg.INSTALLED[lsfg.LAYER_FILES[0]]}\n'.encode())
    service._ensure_engine_idle('lsfg')


def test_idle_guard_defers_on_running_game(service):
    service.engine_game_running = lambda: True
    assert blocker(service, 'mako5') == 'game_running'


def test_idle_guard_defers_when_maps_is_denied(service, monkeypatch):
    import builtins
    real = builtins.open
    def denied(path, *args, **kwargs):
        if str(path).endswith('/maps'):
            raise PermissionError('denied')
        return real(path, *args, **kwargs)
    monkeypatch.setattr(builtins, 'open', denied)
    assert blocker(service, 'mako5') == 'proc_unreadable'


def test_idle_guard_refuses_unavailable_proc(service):
    service.proc += '-missing'
    assert blocker(service, 'mako5') == 'proc_unreadable'


def test_idle_guard_accepts_observed_idle_session(service):
    service._ensure_engine_idle('lsfg')


def test_refresh_reports_deferred_blocker_and_records_it(service, monkeypatch):
    candidate(monkeypatch)
    proc_file(service, 'comm', b'game\n')
    proc_file(service, 'environ', b'LSFGVK_PROFILE=pdc-42\0')
    result = service.refresh_engine('lsfg', True)
    assert result['state'] == 'deferred' and result['blocker'] == 'in_use:game'
    event = service.state['global_actions'][-1]
    assert event['state'] == 'deferred' and event['requested']['blocker'] == 'in_use:game'
    assert '/' not in event['requested']['blocker']


def test_failed_update_reports_code(service, monkeypatch):
    candidate(monkeypatch)
    result = service.refresh_engine('lsfg', True)
    assert result['state'] == 'failed' and result['code']


def test_prepare_skips_download_when_cached_file_matches(monkeypatch, tmp_path):
    import hashlib
    from upscalers.assets import AssetCache
    content = b'archive'
    candidate = {'url': 'https://github.com/eugeniosegala/MAKO/releases/download/render-v4.8.0/a.tar.xz', 'version': '4.8.0',
                 'sha256': hashlib.sha256(content).hexdigest(), 'size': len(content)}
    cache = AssetCache(tmp_path)
    fetch = Mock(return_value=content)
    monkeypatch.setattr(engine_updates, 'fetch', fetch)
    first = engine_updates.prepare('mako', candidate, cache)
    second = engine_updates.prepare('mako', candidate, cache)
    assert fetch.call_count == 1 and first == second


@pytest.mark.parametrize('error', [urllib.error.URLError('down'), socket.timeout('slow'), TimeoutError(), ConnectionResetError(),
                                   http.client.IncompleteRead(b'')])
def test_fetch_network_errors_carry_their_own_code(monkeypatch, error):
    monkeypatch.undo()
    monkeypatch.setattr(engine_updates.urllib.request, 'urlopen', Mock(side_effect=error))
    with pytest.raises(engine_updates.UpdateError) as raised:
        engine_updates.fetch('https://example.invalid/x', 10)
    assert raised.value.code == 'engine_network'


def rate_limited():
    return engine_updates.UpdateError('engine_network')


def mako5_service(service, monkeypatch, installed='5.0.0'):
    from upscalers import mako
    status = {'supported': True, 'installed': True, 'version': installed}
    monkeypatch.setattr(service.mako, 'status', lambda: {'supported': True, 'v5': status})
    monkeypatch.setattr(service.mako, 'install', Mock())
    monkeypatch.setattr(service, '_ensure_engine_idle', Mock())
    monkeypatch.setattr(engine_updates, 'discover', Mock(side_effect=rate_limited()))
    monkeypatch.setattr(engine_updates, 'prepare', Mock(return_value=mako.ASSET5))
    return mako


def test_http_403_is_a_network_error(monkeypatch):
    monkeypatch.undo()
    error = urllib.error.HTTPError('https://api.github.com/x', 403, 'rate limit', {}, None)
    monkeypatch.setattr(engine_updates.urllib.request, 'urlopen', Mock(side_effect=error))
    with pytest.raises(engine_updates.UpdateError) as raised:
        engine_updates.fetch('https://api.github.com/x', 10)
    assert raised.value.code == 'engine_network'


def test_mako5_update_falls_back_to_pinned_release_when_github_is_limited(service, monkeypatch):
    mako = mako5_service(service, monkeypatch)
    assert service.refresh_engine('mako5', True) == {'state': 'updated', 'version': mako.VERSION5}
    prepared = engine_updates.prepare.call_args.args[1]
    assert prepared == {'version': mako.VERSION5, 'url': mako.ASSET5.urls[0], 'sha256': mako.ASSET5.sha256, 'size': mako.ASSET5.size}
    assert service.mako.install.call_args.kwargs['version'] == mako.VERSION5
    assert 'mako5' not in service._engine_checks
    assert any(event['requested'].get('source') == 'pinned' for event in service.state['global_actions'])


def test_mako5_check_reports_pinned_version_and_asks_github_again(service, monkeypatch):
    mako = mako5_service(service, monkeypatch)
    assert service.refresh_engine('mako5') == {'state': 'available', 'version': '5.0.0', 'available': mako.VERSION5}
    service.refresh_engine('mako5')
    assert engine_updates.discover.call_count == 2
    service.mako.install.assert_not_called()


def test_mako5_at_pinned_version_still_fails_when_github_is_limited(service, monkeypatch):
    from upscalers import mako
    mako5_service(service, monkeypatch, installed=mako.VERSION5)
    result = service.refresh_engine('mako5', True)
    assert result['state'] == 'failed' and result['code'] == 'engine_network'
    engine_updates.prepare.assert_not_called()
    service.mako.install.assert_not_called()
