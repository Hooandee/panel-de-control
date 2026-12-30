import hashlib
import io
import json
import os
import time
import subprocess
import tarfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from upscalers import mako


def write(path, content=b'x'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(mako.platform, 'machine', lambda: 'x86_64')
    home = tmp_path / 'home'
    library = home / '.steam/steam'
    dll = write(library / 'steamapps/common/Lossless Scaling/Lossless.dll')
    monkeypatch.setattr(mako.games, 'library_paths', lambda home: [library])
    manager = mako.Mako(str(home), tmp_path / 'state')
    archive = tmp_path / 'mako.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD:
            content = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'layer'
            info = tarfile.TarInfo('./' + name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    monkeypatch.setattr(mako, 'ASSET', SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
    cache = SimpleNamespace(ensure=lambda *args: archive)
    calls = []
    def inspect(args, **kwargs):
        calls.append(args)
        kwargs['stdout'].write(b'{"schema_version":1,"compatible":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(mako.subprocess, 'run', inspect)
    monkeypatch.setattr(mako.subprocess, 'Popen', lambda *args, **kwargs: None)
    return manager, cache, dll, calls


def test_install_private_and_apply_preserve_foreign_configuration(setup):
    manager, cache, dll, calls = setup
    foreign = write(manager.home / '.config/mako-render/conf.toml', b'foreign config')
    assert manager.status()['ready'] is False
    manager.install(cache)
    assert manager.status()['installed'] is True
    assert manager.status()['ready'] is False
    result = manager.set_game('123', 'Private game name', {'mode': 'adaptive', 'target_fps': 90, 'max_multiplier': 4})
    assert calls[0][1:] == ['inspect-dll', '--dll', str(dll), '--lsfg']
    config = Path(result['env']['MAKO_CONFIG']).read_text()
    assert 'adaptive = true' in config and 'target_fps = 90' in config
    assert 'scaling_enabled = false' in config and 'scaling_sharpness' not in config
    assert result['env']['MAKO_PROFILE'] == 'pdc-123'
    assert result['wrappers'] == [str(manager.prefix / 'bin/mako-launch')]
    assert foreign.read_bytes() == b'foreign config'
    assert manager.status()['ready'] is True
    assert manager.status()['profiles']['123']['enabled'] is True
    assert not (manager.home / '.local/share/vulkan/implicit_layer.d').exists()


@pytest.mark.parametrize('foreign_name', ['conf.toml', 'launcher.conf', 'vkBasalt.conf'])
@pytest.mark.parametrize('line', [4, 5])
@pytest.mark.parametrize(('appid', 'title'), [('2050650', 'Resident Evil 4'), ('637650', 'Final Fantasy XV')])
def test_private_slot_when_default_profile_is_foreign(setup, monkeypatch, caplog, foreign_name, line, appid, title):
    manager, cache, _, _ = setup
    if line == 5:
        monkeypatch.setattr(mako, 'ASSET5', mako.ASSET)
        monkeypatch.setattr(mako, 'PAYLOAD5', mako.PAYLOAD)
    manager.install(cache, line=line)
    foreign = write(manager.config_root / appid / foreign_name, b'foreign profile')
    assert manager.set_game(appid, title, None)['profile'] is None
    assert foreign.read_bytes() == b'foreign profile'
    result = manager.set_game(appid, title, {'engine': line})
    assert foreign.read_bytes() == b'foreign profile'
    assert f'file={foreign_name} reason=unowned' in caplog.text
    assert Path(result['env']['MAKO_CONFIG']).parent == manager.config_root / f'{appid}-panel'
    assert manager.launcher_summary()['valid'] == 1
    assert manager.set_game(appid, title, None)['profile'] is None
    assert foreign.read_bytes() == b'foreign profile'
    manager.install(cache, line=line, version='4.6.1' if line == 4 else '5.9.1')
    assert manager.set_game(appid, title, {'engine': line})['profile']['engine'] == line


@pytest.mark.parametrize('modified_name', ['conf.toml', 'launcher.conf'])
def test_a_profile_someone_edited_is_kept_beside_the_new_one(setup, caplog, modified_name):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('2050650', 'Resident Evil 4', {})
    edited = Path(result['env']['MAKO_CONFIG']).parent / modified_name
    edited.write_text('external edit')
    assert manager.set_game('2050650', 'Resident Evil 4', {'engine': 4, 'multiplier': 3})['profile']['multiplier'] == 3
    assert edited.with_name(modified_name + '.before-panel').read_text() == 'external edit'
    assert 'external edit' not in edited.read_text()
    assert f'file={modified_name} reason=modified' in caplog.text
    assert not (manager.config_root / '2050650-panel').exists()


def test_re4_alternate_slot_keeps_a_copy_of_a_second_foreign_profile(setup, caplog):
    manager, cache, _, _ = setup
    manager.install(cache)
    original = write(manager.config_root / '2050650' / 'conf.toml', b'first foreign profile')
    alternate = write(manager.config_root / '2050650-panel' / 'launcher.conf', b'second foreign profile')
    assert manager.set_game('2050650', 'Resident Evil 4', {})['profile']['enabled'] is True
    assert original.read_bytes() == b'first foreign profile'
    assert alternate.with_name('launcher.conf.before-panel').read_bytes() == b'second foreign profile'
    assert 'file=launcher.conf reason=unowned' in caplog.text


@pytest.mark.parametrize('foreign_name', ['conf.toml', 'launcher.conf', 'directory', 'dangling_conf'])
@pytest.mark.parametrize('line', [4, 5])
def test_re4_isolates_a_foreign_symlink_without_following_it(setup, monkeypatch, tmp_path, caplog, foreign_name, line):
    manager, cache, _, _ = setup
    if line == 5:
        monkeypatch.setattr(mako, 'ASSET5', mako.ASSET)
        monkeypatch.setattr(mako, 'PAYLOAD5', mako.PAYLOAD)
    manager.install(cache, line=line)
    default = manager.config_root / '2050650'
    if foreign_name == 'directory':
        target = tmp_path / 'foreign_directory'
        write(target / 'conf.toml', b'foreign directory profile')
        default.parent.mkdir(parents=True, exist_ok=True)
        default.symlink_to(target, target_is_directory=True)
        link = default
    else:
        target = tmp_path / foreign_name
        if foreign_name != 'dangling_conf':
            write(target, b'foreign file profile')
        default.mkdir(parents=True)
        link = default / ('launcher.conf' if foreign_name == 'launcher.conf' else 'conf.toml')
        link.symlink_to(target)
    before = target.read_bytes() if target.is_file() else None
    result = manager.set_game('2050650', 'Resident Evil 4', {'engine': line})
    assert Path(result['env']['MAKO_CONFIG']).parent == manager.config_root / '2050650-panel'
    assert 'reason=unowned_symlink' in caplog.text
    assert link.is_symlink()
    assert (target.read_bytes() if target.is_file() else None) == before


def test_re4_never_writes_through_a_symlink(setup, tmp_path):
    manager, cache, _, _ = setup
    manager.install(cache)
    external = tmp_path / 'external'
    external.mkdir()
    manager.config_root.parent.mkdir(parents=True, exist_ok=True)
    manager.config_root.symlink_to(external, target_is_directory=True)
    with pytest.raises(mako.MakoError, match='mako_conflict'):
        manager.set_game('2050650', 'Resident Evil 4', {})
    assert list(external.iterdir()) == []
    manager.config_root.unlink()
    result = manager.set_game('2050650', 'Resident Evil 4', {})
    owned = Path(result['env']['MAKO_CONFIG'])
    original = owned.read_bytes()
    owned.unlink()
    owned.symlink_to(write(external / 'config', b'foreign edit'))
    assert manager.set_game('2050650', 'Resident Evil 4', {})['profile']['enabled'] is True
    assert not owned.is_symlink() and owned.read_bytes() == original
    assert (external / 'config').read_bytes() == b'foreign edit'
    assert original != b'foreign edit'


def test_re4_moves_a_symlink_in_the_alternate_slot_out_of_the_way(setup, tmp_path):
    manager, cache, _, _ = setup
    manager.install(cache)
    write(manager.config_root / '2050650/conf.toml', b'first foreign profile')
    external = tmp_path / 'external'
    write(external / 'conf.toml', b'second foreign profile')
    (manager.config_root / '2050650-panel').symlink_to(external, target_is_directory=True)
    assert manager.set_game('2050650', 'Resident Evil 4', {})['profile']['enabled'] is True
    assert not (manager.config_root / '2050650-panel').is_symlink()
    assert (external / 'conf.toml').read_bytes() == b'second foreign profile'


def test_re4_paused_alternate_profile_keeps_foreign_files_and_reads_its_runtime(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    foreign_config = write(manager.config_root / '2050650' / 'conf.toml', b'foreign config')
    applied = manager.set_game('2050650', 'Resident Evil 4', {})
    assert 'previous_launch' not in applied
    removed = manager.set_game('2050650', 'Resident Evil 4', None)
    assert removed['previous_launch'] == {key: applied[key] for key in ('env', 'wrappers')}
    foreign_launcher = write(manager.config_root / '2050650' / 'launcher.conf', b'foreign launcher')
    assert manager._state()['paused']['2050650']['slot'] == 'panel'
    assert manager.set_game('2050650', 'Resident Evil 4', None)['profile'] is None
    assert manager.set_game('2050650', 'Resident Evil 4', {})['profile']['enabled'] is True
    data = {'schema_version': 5, 'pid': 42, 'process_start_ticks': 7, 'role': 'frame-generation',
            'updated_unix_ms': time.time() * 1000, 'requested': {'name': 'pdc-2050650'},
            'frame_generation_active': True}
    runtime = write(Path(applied['env']['MAKO_CONFIG']).parent / 'runtime-state/state.json', json.dumps(data).encode())
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: path == runtime)
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: (pid, ticks) == (42, 7))
    assert manager.runtime('2050650')['active'] is True
    assert foreign_config.read_bytes() == b'foreign config'
    assert foreign_launcher.read_bytes() == b'foreign launcher'


@pytest.mark.parametrize('config', [{'multiplier': 6}, {'target_fps': 241}, {'max_multiplier': 1}, {'performance': 1}, {'flow': 'random'}, {'mode': 'wrong'}, {'enabled': 'yes'}, {'sharpness': .8}])
def test_reject_bad_config_before_changes(setup, config):
    manager, cache, _, _ = setup
    manager.install(cache)
    with pytest.raises(mako.MakoError, match='mako_options'):
        manager.set_game('123', 'game', config)
    assert manager.status()['profiles'] == {}


def test_inspection_failure_keeps_previous_and_retry_works(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'game', {})
    path = Path(result['env']['MAKO_CONFIG'])
    before = path.read_bytes()
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired('private path', 10)
    monkeypatch.setattr(mako.subprocess, 'run', timeout)
    with pytest.raises(mako.MakoError, match='mako_inspection_timeout'):
        manager.set_game('123', 'game', {'multiplier': 3})
    assert path.read_bytes() == before
    assert manager.status()['profiles']['123']['multiplier'] == 2
    assert 'private path' not in json.dumps(manager.report())


def test_turning_off_a_profile_someone_edited_keeps_the_edits(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'game', {})
    path = Path(result['env']['MAKO_CONFIG'])
    path.write_text('frame_generation_enabled = true\nforeign = 1\n')
    assert manager.set_game('123', 'game', None)['env'] == {}
    assert path.read_text() == 'frame_generation_enabled = false\nforeign = 1\n'
    assert manager.status()['profiles'] == {}


def test_remove_and_reapply_does_not_require_dll(setup):
    manager, cache, dll, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'game', {})
    dll.unlink()
    assert manager.set_game('123', 'game', None)['env'] == {}
    assert 'frame_generation_enabled = false' in Path(result['env']['MAKO_CONFIG']).read_text()
    assert manager.status()['profiles'] == {}


def test_archive_traversal_and_hash_failure_never_install(setup, monkeypatch, tmp_path):
    manager, cache, _, _ = setup
    path = tmp_path / 'evil.tar.xz'
    with tarfile.open(path, 'w:xz') as handle:
        info = tarfile.TarInfo('../escape')
        info.size = 1
        handle.addfile(info, io.BytesIO(b'x'))
    monkeypatch.setattr(mako, 'ASSET', SimpleNamespace(sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    with pytest.raises(mako.MakoError, match='mako_archive'):
        manager.install(SimpleNamespace(ensure=lambda *args: path))
    assert not manager.prefix.exists()
    monkeypatch.setattr(mako, 'ASSET', SimpleNamespace(sha256='0' * 64))
    with pytest.raises(mako.MakoError, match='mako_checksum'):
        manager.install(cache)


def test_runtime_is_observed_bounded_and_reports_no_paths(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'private title', {})
    path = Path(result['env']['MAKO_CONFIG']).parent / 'runtime-state/42-123-frame-generation-1.json'
    data = {'schema_version': 5, 'pid': 42, 'process_start_ticks': 123, 'role': 'frame-generation',
            'updated_unix_ms': 1000000, 'phase': 'applied', 'reason': '/home/private/game',
            'frame_generation_active': True, 'requested': {'name': 'pdc-123', 'multiplier': 3},
            'applied': {'name': 'pdc-123', 'multiplier': 2}, 'pending': {'process_restart': True}, 'error': '/private/error'}
    write(path, json.dumps(data).encode())
    monkeypatch.setattr(mako.time, 'time', lambda: 1000)
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: True)
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    runtime = manager.runtime('123')
    assert runtime['observed'] is True and runtime['active'] is True
    assert runtime['applied']['multiplier'] == 2
    assert runtime['pending']['process_restart'] is True
    report = json.dumps(manager.report())
    assert '/home/' not in report and '/private/' not in report and 'private title' not in report
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: False)
    assert manager.runtime('123')['observed'] is False


def test_dll_replacement_invalidates_compatibility(setup):
    manager, cache, dll, _ = setup
    manager.install(cache)
    manager.set_game('123', 'game', {})
    assert manager.status()['ready'] is True
    dll.write_bytes(b'new unknown dll')
    assert manager.status()['ready'] is False


def test_failed_write_restores_both_files_and_profile(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'game', {})
    path = Path(result['env']['MAKO_CONFIG'])
    before = path.read_bytes()
    original = manager._write
    def failing(path, content):
        if path.name == 'launcher.conf':
            raise OSError('private failure')
        return original(path, content)
    monkeypatch.setattr(manager, '_write', failing)
    with pytest.raises(mako.MakoError, match='mako_write_failed'):
        manager.set_game('123', 'game', {'multiplier': 4})
    assert path.read_bytes() == before
    assert manager.status()['profiles']['123']['multiplier'] == 2
    monkeypatch.setattr(manager, '_write', original)
    assert manager.set_game('123', 'game', {'multiplier': 4})['profile']['multiplier'] == 4


def test_report_rejects_corrupt_values_and_unrecognized_profiles(setup):
    manager, _, _, _ = setup
    manager._save({'profiles': {'123': {'flow': '/private/name', 'multiplier': '/private/secret'},
                               '../../private': {'enabled': True}},
                   'events': [{'at': '/private/time', 'action': '/private/path', 'appid': '/private/name', 'code': '/private/secret'}]})
    assert '/private/' not in json.dumps(manager.report())


def test_unsupported_arch_and_incompatible_dll_are_explicit(setup, monkeypatch):
    manager, cache, _, _ = setup
    monkeypatch.setattr(mako.platform, 'machine', lambda: 'aarch64')
    assert manager.status()['reason'] == 'mako_arch'
    with pytest.raises(mako.MakoError, match='mako_arch'):
        manager.install(cache)
    monkeypatch.setattr(mako.platform, 'machine', lambda: 'x86_64')
    manager.install(cache)
    def incompatible(args, **kwargs):
        kwargs['stdout'].write(b'{"compatible":false}')
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(mako.subprocess, 'run', incompatible)
    with pytest.raises(mako.MakoError, match='mako_dll_incompatible'):
        manager.set_game('123', 'game', {})
    assert manager.status()['profiles'] == {}


def test_config_cli_rejection_leaves_previous_profile(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    result = manager.set_game('123', 'game', {})
    before = Path(result['env']['MAKO_CONFIG']).read_bytes()
    def inspect(args, **kwargs):
        kwargs['stdout'].write(b'{"compatible":true}')
        return SimpleNamespace(returncode=1 if args[1] == 'validate' else 0)
    monkeypatch.setattr(mako.subprocess, 'run', inspect)
    with pytest.raises(mako.MakoError, match='mako_config_invalid'):
        manager.set_game('123', 'game', {'multiplier': 5})
    assert Path(result['env']['MAKO_CONFIG']).read_bytes() == before


def test_install_state_failure_rolls_back_and_allows_retry(setup, monkeypatch):
    manager, cache, _, _ = setup
    original = manager._save
    def fail(state):
        raise OSError('disk error private')
    monkeypatch.setattr(manager, '_save', fail)
    with pytest.raises(mako.MakoError, match='mako_write_failed'):
        manager.install(cache)
    assert not manager.prefix.exists()
    monkeypatch.setattr(manager, '_save', original)
    assert manager.install(cache)['installed'] is True


def test_runtime_resolves_steam_pid_namespace(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    proc = tmp_path / 'proc'
    host = proc / '25985'
    stat = '25985 (game name) ' + ' '.join(['S'] + ['0'] * 18 + ['898084'])
    write(host / 'stat', stat.encode())
    write(host / 'status', b'Name:\tgame\nNSpid:\t25985\t3714\n')
    original_read = Path.read_text
    original_scandir = mako.os.scandir
    monkeypatch.setattr(Path, 'read_text', lambda path, *a, **kw: original_read(
        proc / path.relative_to('/proc') if path.is_relative_to('/proc') else path, *a, **kw))
    monkeypatch.setattr(mako.os, 'scandir', lambda path: original_scandir(proc if str(path) == '/proc' else path))
    data = {'schema_version': 5, 'pid': 3714, 'process_start_ticks': 898084,
            'role': 'frame-generation', 'updated_unix_ms': 1000000,
            'frame_generation_active': True, 'requested': {'name': 'pdc-123'}}
    path = manager.config_root / '123/runtime-state/state.json'
    write(path, json.dumps(data).encode())
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    runtime = manager.runtime('123')
    assert runtime['observed'] is True
    assert runtime['active'] is True
    write(host / 'stat', stat.replace('898084', '898085').encode())
    rejected = manager.runtime('123')
    assert rejected['observed'] is False
    assert rejected['rejections'] == {'process_identity': 1}


@pytest.fixture
def process_tree(tmp_path, monkeypatch):
    proc = tmp_path / 'proc'
    proc.mkdir()
    original_read = Path.read_text
    original_scandir = mako.os.scandir
    scans = []
    monkeypatch.setattr(Path, 'read_text', lambda path, *a, **kw: original_read(
        proc / path.relative_to('/proc') if path.is_relative_to('/proc') else path, *a, **kw))
    def scandir(path):
        if str(path) == '/proc':
            scans.append(True)
            return original_scandir(proc)
        return original_scandir(path)
    monkeypatch.setattr(mako.os, 'scandir', scandir)
    def process(host, nested, ticks):
        write(proc / str(host) / 'stat', (f'{host} (game) ' + ' '.join(['S'] + ['0'] * 18 + [str(ticks)])).encode())
        write(proc / str(host) / 'status', f'NSpid:\t{host}\t{nested}\n'.encode())
    return proc, process, scans


def test_process_namespace_cache_revalidates_and_recovers(setup, process_tree, monkeypatch):
    manager, _, _, _ = setup
    proc, process, scans = process_tree
    clock = [100.0]
    monkeypatch.setattr(mako.time, 'monotonic', lambda: clock[0])
    process(25985, 3714, 898084)
    assert manager._process_matches(3714, 898084)
    assert manager._process_matches(3714, 898084)
    assert not manager._process_matches(99, 898084)
    assert len(scans) == 1
    (proc / '25985/status').unlink()
    assert not manager._process_matches(3714, 898084)
    process(25986, 3714, 898084)
    clock[0] += 2
    assert manager._process_matches(3714, 898084)
    assert len(scans) == 2
    process(25987, 3714, 898084)
    clock[0] += 2
    assert not manager._process_matches(3714, 898084)


def test_direct_process_match_never_scans_namespace(setup, process_tree):
    manager, _, _, _ = setup
    _, process, scans = process_tree
    process(3714, 1, 898084)
    assert manager._process_matches(3714, 898084)
    assert scans == []
    for pid, ticks in ((True, 898084), (3714, True), (-1, 898084), (3714, -1)):
        assert not manager._process_matches(pid, ticks)


@pytest.mark.parametrize('change,locked,reason', [
    ({'schema_version': 4}, True, 'schema_or_role'),
    ({'updated_unix_ms': float('nan')}, True, 'timestamp'),
    ({'requested': {'name': 'pdc-456'}}, True, 'profile'),
    ({}, False, 'writer_unlocked'),
])
def test_runtime_rejections_keep_identity_protections(setup, monkeypatch, change, locked, reason):
    manager, _, _, _ = setup
    data = {'schema_version': 5, 'pid': 3714, 'process_start_ticks': 898084,
            'role': 'frame-generation', 'updated_unix_ms': 1000000,
            'requested': {'name': 'pdc-123'}} | change
    write(manager.config_root / '123/runtime-state/state.json', json.dumps(data).encode())
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: locked)
    def unexpected_lookup(*args):
        pytest.fail('Rejected state must not trigger a process scan')
    monkeypatch.setattr(manager, '_process_matches', unexpected_lookup)
    result = manager.runtime('123')
    last_run = result.pop('last_run', None)
    assert result == {'observed': False, 'active': None, 'rejections': {reason: 1}}
    assert (last_run is not None) == (reason == 'writer_unlocked')


def test_unlocked_writer_reports_that_the_layer_ran_and_ended(setup, monkeypatch):
    manager, _, _, _ = setup
    ended = (time.time() - 90) * 1000
    data = {'schema_version': 5, 'pid': 3714, 'process_start_ticks': 898084, 'role': 'frame-generation',
            'updated_unix_ms': ended, 'requested': {'name': 'pdc-870780'}, 'frame_generation_active': True}
    write(manager.config_root / '870780/runtime-state/state.json', json.dumps(data).encode())
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: False)
    result = manager.runtime('870780')
    assert result['observed'] is False
    assert result['rejections'] == {'writer_unlocked': 1}
    assert result['last_run'] == {'role': 'frame-generation', 'ended_s_ago': pytest.approx(90, abs=3),
                                  'active': True, 'error': False, 'writer_lock': 'released', 'updated_unix_ms': ended}


def test_lock_held_by_another_process_is_not_reported_as_ended(setup, monkeypatch):
    manager, _, _, _ = setup
    data = {'schema_version': 5, 'pid': 3714, 'process_start_ticks': 898084, 'role': 'frame-generation',
            'updated_unix_ms': (time.time() - 30) * 1000, 'requested': {'name': 'pdc-870780'},
            'frame_generation_active': True}
    write(manager.config_root / '870780/runtime-state/state.json', json.dumps(data).encode())
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: False)
    result = manager.runtime('870780')
    assert result['rejections'] == {'process_identity': 1}
    assert 'last_run' not in result
    assert result['last_seen'] == {'role': 'frame-generation', 'active': True, 'error': False,
                                   'writer_lock': 'held', 'process_identity': 'unmatched',
                                   'state_age_s': pytest.approx(30, abs=3)}


def test_runtime_without_state_file_has_no_last_run(setup):
    manager, _, _, _ = setup
    assert 'last_run' not in manager.runtime('870780')


def test_namespace_scan_limit_fails_closed(setup, monkeypatch):
    manager, _, _, _ = setup
    monkeypatch.setattr(manager, '_process_started', lambda pid, ticks: pid != 3714)
    monkeypatch.setattr(manager, '_namespace_pids', lambda pid: [3714] if pid == 10000 else [])
    class Entries:
        def __enter__(self):
            return iter(SimpleNamespace(name=str(pid)) for pid in range(10000, 14097))
        def __exit__(self, *args):
            pass
    monkeypatch.setattr(mako.os, 'scandir', lambda path: Entries())
    assert not manager._process_matches(3714, 898084)


def test_heroic_flatpak_only_exposes_this_profile_and_engine(setup, tmp_path, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    with tarfile.open(tmp_path / 'mako5.tar.xz', 'w:xz') as archive:
        for name in mako.PAYLOAD5:
            data = b'#!/bin/sh\nprintf "%s\\n" "$@"\n' if name.endswith('mako-launch') else b'#!/bin/sh\nexit 0\n'
            info = tarfile.TarInfo('./' + name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    from unittest.mock import patch
    payload = tmp_path / 'mako5.tar.xz'
    with patch.object(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(payload.read_bytes()).hexdigest())):
        manager.install(SimpleNamespace(ensure=lambda *args: payload), line=5)
        result = manager.set_game('2627674104', 'GTA V', {'engine': 5}, flatpak=True)
    profile = Path(result['env']['MAKO_CONFIG']).parent
    monkeypatch.undo()
    command = ['/usr/bin/flatpak', 'run', '--branch=stable', 'com.heroicgameslauncher.hgl', 'heroic://launch/game name']
    def arguments(args):
        return subprocess.check_output(result['wrappers'] + args, text=True).splitlines()
    assert arguments(command) == command[:2] + [
        f'--filesystem={manager.prefix5}:ro', f'--filesystem={profile}:ro',
        f'--filesystem={profile}/runtime-state:create', *command[2:]]
    assert arguments(command[:2] + ['--branch', 'stable'] + command[3:])[2:5] == arguments(command)[2:5]
    assert arguments(['/var/lib/flatpak/exports/bin/com.heroicgameslauncher.hgl', 'game'])[2:5] == arguments(command)[2:5]
    lutris = ['flatpak', 'run', '--env', 'A=1', 'net.lutris.Lutris', 'lutris:rungameid/1']
    assert arguments(lutris) == ['flatpak', 'run', *arguments(command)[2:5], *lutris[2:]]
    # Steam starts a shortcut through its own launchers.
    steam = ['/home/deck/steam-launch-wrapper', '--oom-score-adjust', '900', '--', '/home/deck/reaper', 'SteamLaunch', 'AppId=2627674104', '--']
    assert arguments([*steam, *command]) == [*steam, *arguments(command)]
    assert arguments([*steam, '/var/lib/flatpak/exports/bin/com.heroicgameslauncher.hgl', 'game'])[-1] == 'game'
    assert arguments(['/bin/flatpak', '--user', *command[1:]])[:4] == ['/bin/flatpak', '--user', 'run', arguments(command)[2]]
    # A script that starts the Flatpak by itself finds Panel's first.
    monkeypatch.setenv('XDG_RUNTIME_DIR', str(tmp_path / 'run'))
    assert arguments([*steam, '/home/deck/game.sh']) == [*steam, '/home/deck/game.sh']
    shim = tmp_path / 'run/pdc-flatpak' / profile.name / 'flatpak'
    assert shim.resolve() == Path(result['wrappers'][0]).resolve()
    shown = subprocess.check_output(['bash', '-c', 'exec() { printf "%s\\n" "$@"; exit; }; BASH_ARGV0=$0; . "$0" run net.lutris.Lutris x', str(shim)], text=True).splitlines()
    assert shown == ['/usr/bin/flatpak', 'run', *arguments(command)[2:5], 'net.lutris.Lutris', 'x']
    theirs = tmp_path / 'theirs'
    theirs.write_text('greeting=hi\n')
    script = tmp_path / 'game.sh'
    script.write_text('#!/bin/bash\n/usr/bin/flatpak run net.lutris.Lutris "$greeting x"\n')
    launched = tmp_path / 'mako-launch-env'
    subprocess.run(['bash', '-c', 'exec() { printf "%s" "$BASH_ENV" > "$OUT"; exit; }; . "$0" "$1"', result['wrappers'][0], str(script)],
                   env={**os.environ, 'BASH_ENV': str(theirs), 'OUT': str(launched)}, check=True)
    functions = Path(launched.read_text())
    shown = subprocess.check_output(['bash', '-c', '. "$0"; declare -f /usr/bin/flatpak; echo "$greeting"', str(functions)],
                                    env={**os.environ, 'PDC_BASH_ENV': str(theirs), 'BASH_ENV': ''}, text=True)
    assert str(shim) in shown and shown.endswith('hi\n')
    for args in (['/opt/Heroic', 'game'], ['flatpak', 'list'], [*steam, '/opt/Heroic', 'game']):
        assert arguments(args) == args
    assert manager.set_game('2627674104', 'GTA V', None)['previous_launch']['wrappers'] == result['wrappers']


def test_scaling_only_lets_lossless_scaling_generate(setup, tmp_path, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    # What mako-launch does to any other layer: gates lsfg-vk off and leaves its own directory as the only one.
    (manager.prefix / 'bin/mako-launch').write_text('''#!/bin/bash
[[ ${MAKO_ALLOW_COMPETING_LAYERS:-0} == 1 ]] || export DISABLE_LSFGVK=1
export VK_IMPLICIT_LAYER_PATH=/mako/layers
exec "$@"
''')
    monkeypatch.setattr(manager, '_verify_install', lambda *args, **kwargs: None)
    direct = [str(manager.prefix / 'bin/mako-launch')]
    result = manager.set_game('954740', 'Terminator', {'enabled': False, 'scaling_enabled': True})
    assert result['wrappers'] != direct
    assert manager.status()['lossless_blocked'] == []
    state = json.loads(manager.manifest_path.read_text())
    del state['profiles']['954740']['lossless']
    manager.manifest_path.write_text(json.dumps(state))
    assert manager.status()['lossless_blocked'] == ['954740']
    assert manager.set_game('954740', 'Terminator', {'scaling_enabled': True})['wrappers'] == result['wrappers']
    assert manager.status()['lossless_blocked'] == []
    monkeypatch.undo()
    manifests = manager.home / '.local/share/vulkan/implicit_layer.d'
    runtime = tmp_path / 'run time'
    runtime.mkdir()

    def launched(**env):
        env = {'HOME': str(manager.home), 'PATH': '/usr/bin:/bin', 'XDG_RUNTIME_DIR': str(runtime), **env}
        out = subprocess.check_output([*result['wrappers'], 'env'], env=env, text=True)
        return dict(line.split('=', 1) for line in out.splitlines() if '=' in line)

    assert launched()['VK_IMPLICIT_LAYER_PATH'] == '/mako/layers'
    missing = launched(LSFGVK_PROFILE='pdc-954740')
    assert missing['VK_IMPLICIT_LAYER_PATH'] == '/mako/layers' and missing['DISABLE_LSFGVK'] == '1'
    for name, library in (('', 'liblsfg-vk-layer.so'), ('.x86', 'liblsfg-vk-layer.x86.so')):
        write(manifests / f'VkLayer_LSFGVK_frame_generation{name}.json',
              json.dumps({'layer': {'library_path': f'../../../lib/{library}'}}).encode())
    both = launched(LSFGVK_PROFILE='pdc-954740')
    assert 'DISABLE_LSFGVK' not in both
    layers, _, rest = both['VK_IMPLICIT_LAYER_PATH'].rpartition(':')
    assert rest == '/mako/layers'
    manifest = json.loads((Path(layers) / 'VkLayer_LSFGVK_frame_generation.json').read_text())
    assert manifest['layer']['library_path'] == str(manager.home / '.local/lib/liblsfg-vk-layer.so')


def test_mako_generating_frames_keeps_lossless_scaling_out(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game('954740', 'Terminator', {'enabled': False, 'scaling_enabled': True})
    result = manager.set_game('954740', 'Terminator', {'enabled': True})
    assert result['wrappers'] == [str(manager.prefix / 'bin/mako-launch')]
    assert result['previous_launch']['wrappers'] != result['wrappers']


def test_mako5_installs_beside_mako4_and_needs_no_dll(setup, monkeypatch, tmp_path):
    manager, cache, dll, calls = setup
    manager.install(cache)
    archive = tmp_path / 'mako5.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            content = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
            info = tarfile.TarInfo('./' + name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    monkeypatch.setattr(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
    manager.install(SimpleNamespace(ensure=lambda *args: archive), line=5)
    dll.unlink()
    status = manager.status()
    assert status['installed'] and status['v5'] == {'installed': True, 'ready': True, 'shaders_ready': True,
                                                   'reason': None, 'version': mako.VERSION5}
    assert (manager.prefix5 / 'lib/mako-fg/mako-fg-host').stat().st_mode & 0o111
    result = manager.set_game('7', 'Game', {'engine': 5, 'fg_mode': 'performance', 'flow': 'manual', 'flow_scale': 0.6})
    config = Path(result['env']['MAKO_CONFIG']).read_text()
    assert 'frame_generation_model = "mako-fg"' in config and 'mako_fg_mode = "performance"' in config
    assert 'flow_scale = 0.6' in config and 'performance_mode = false' in config
    assert result['wrappers'] == [str(manager.prefix5 / 'bin/mako-launch')]
    assert not any('inspect-dll' in call for call in calls)
    with pytest.raises(mako.MakoError, match='mako_dll_missing'):
        manager.set_game('8', 'Old', {'engine': 4})


@pytest.mark.parametrize('config', [{'engine': 6}, {'engine': True}, {'fg_mode': 'ultra'}, {'flow': 'manual', 'flow_scale': 0.1}])
def test_mako5_options_are_bounded(setup, config):
    manager, cache, _, _ = setup
    manager.install(cache)
    with pytest.raises(mako.MakoError, match='mako_options'):
        manager.set_game('9', 'Game', config)


def test_mako5_install_falls_back_to_pinned_release_when_lookup_breaks(monkeypatch):
    import http.client
    from upscalers import engine_updates
    from upscalers.service import UpscalerService
    installs, actions = [], []
    manager = SimpleNamespace(status=lambda: {'installed': True, 'v5': {'installed': False}},
                              install=lambda cache, **kwargs: installs.append(kwargs) or 'installed')
    service = SimpleNamespace(mako=manager, cache=object(), logger=None, record_action=lambda *args: actions.append(args))
    def broken(*args):
        raise http.client.IncompleteRead(b'')
    monkeypatch.setattr(engine_updates, 'discover', broken)
    assert UpscalerService.mako_install(service, 5) == 'installed'
    assert installs == [{'line': 5}] and actions[0][2] == 'failed'


def test_mako5_install_falls_back_to_pinned_release_when_the_newest_has_another_layout(monkeypatch):
    from upscalers import engine_updates
    from upscalers.service import UpscalerService
    installs = []
    def install(cache, **kwargs):
        installs.append(kwargs)
        if 'asset' in kwargs:
            raise mako.MakoError('mako_archive')
        return 'installed'
    manager = SimpleNamespace(status=lambda: {'installed': True, 'v5': {'installed': False}}, install=install)
    service = SimpleNamespace(mako=manager, cache=object(), logger=None, record_action=lambda *args: None)
    monkeypatch.setattr(engine_updates, 'discover', lambda *args: {'version': '5.9.0'})
    monkeypatch.setattr(engine_updates, 'prepare', lambda *args: object())
    assert UpscalerService.mako_install(service, 5) == 'installed'
    assert installs[-1] == {'line': 5}


def test_mako5_install_repairs_existing_renderer_without_visual_shader_payload(monkeypatch):
    from upscalers import engine_updates
    from upscalers.service import UpscalerService
    installs = []
    manager = SimpleNamespace(status=lambda: {'installed': True, 'v5': {'installed': True, 'version': '5.5.0', 'shaders_ready': False}},
                              install=lambda cache, **kwargs: installs.append(kwargs) or 'repaired')
    service = SimpleNamespace(mako=manager, cache=object(), logger=None, record_action=lambda *args: None)
    monkeypatch.setattr(engine_updates, 'discover', lambda *args: None)
    assert UpscalerService.mako_install(service, 5) == 'repaired'
    assert installs == [{'line': 5}]


def test_status_answers_while_the_archive_downloads(setup):
    import threading
    manager, cache, _, _ = setup
    answered = []
    def slow_ensure(*args):
        reader = threading.Thread(target=lambda: answered.append(manager.status()['installed']))
        reader.start()
        reader.join(2)
        return cache.ensure(*args)
    manager.install(SimpleNamespace(ensure=slow_ensure))
    assert answered == [False] and manager.status()['installed'] is True


def test_mako4_upgrade_skips_paused_mako5_profiles(setup, monkeypatch, tmp_path):
    manager, cache, _, _ = setup
    manager.install(cache)
    archive = tmp_path / 'mako5.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            info = tarfile.TarInfo('./' + name)
            info.size = 1
            handle.addfile(info, io.BytesIO(b'x'))
    monkeypatch.setattr(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
    manager.install(SimpleNamespace(ensure=lambda *args: archive), line=5)
    manager.set_game('7', 'Game', {'engine': 5})
    manager.set_game('7', 'Game', None)
    validated = []
    def run(args, **kwargs):
        if args[1] == 'validate':
            validated.append(Path(args[3]).read_text())
        kwargs['stdout'].write(b'{"compatible":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(mako.subprocess, 'run', run)
    manager.install(cache, asset=mako.ASSET, version='4.6.1')
    assert manager.status()['version'] == '4.6.1'
    assert not any('mako-fg' in content for content in validated)


@pytest.mark.parametrize('line', [4, 5])
def test_install_replaces_prefix_left_without_install_record(setup, line, monkeypatch):
    manager, cache, _, _ = setup
    if line == 5:
        monkeypatch.setattr(mako, 'ASSET5', mako.ASSET)
        monkeypatch.setattr(mako, 'PAYLOAD5', mako.PAYLOAD)
    prefix = manager.prefix5 if line == 5 else manager.prefix
    write(prefix / 'bin/stale-from-wiped-state')
    assert manager.status()['installed'] is False
    manager.install(cache, line=line)
    assert (manager.status()['v5'] if line == 5 else manager.status())['installed'] is True
    assert not (prefix / 'bin/stale-from-wiped-state').exists()
    assert not [path for path in prefix.parent.iterdir() if path.name.startswith('.mako-')]


def test_install_replaces_a_symlinked_prefix_without_following_it(setup, tmp_path):
    manager, cache, _, _ = setup
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    manager.prefix.parent.mkdir(parents=True)
    manager.prefix.symlink_to(elsewhere)
    assert manager.install(cache)['installed'] is True
    assert not manager.prefix.is_symlink()
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize('version, spawned', [('5.5.0', True), ('5.0.0', False)])
def test_mako5_prepares_fg_shaders_only_when_supported(setup, monkeypatch, tmp_path, version, spawned):
    manager, _, _, _ = setup
    archive = tmp_path / 'mako5.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            content = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
            info = tarfile.TarInfo('./' + name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    asset = SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    launched = []
    monkeypatch.setattr(mako.subprocess, 'Popen', lambda argv, **kwargs: launched.append((argv, kwargs)))
    manager.install(SimpleNamespace(ensure=lambda *args: archive), asset=asset, version=version, line=5)
    if not spawned:
        assert launched == []
        return
    (argv, kwargs), = launched
    assert argv == [str(manager.prefix5 / 'bin/mako-cli'), 'prepare-mako-fg', '--background']
    assert kwargs['start_new_session'] and kwargs['close_fds'] and kwargs['stdout'] is mako.subprocess.DEVNULL
    assert kwargs['env']['HOME'] == str(manager.home)
    assert 'LD_LIBRARY_PATH' not in kwargs['env']


def test_disabling_profile_with_missing_config_keeps_its_launcher_recoverable(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    foreign = write(manager.config_root / '123/conf.toml', b'foreign profile')
    applied = manager.set_game('123', 'game', {})
    config = Path(applied['env']['MAKO_CONFIG'])
    config.unlink()

    manager.set_game('123', 'game', None)
    resumed = manager.set_game('123', 'game', {})

    assert resumed['env']['MAKO_CONFIG'] == str(config)
    assert config.is_file()
    assert foreign.read_bytes() == b'foreign profile'


def _write_runtime(manager, appid, pid=42, ticks=123, updated=1000000, applied=None, slot=None):
    path = manager.config_root / (slot or appid) / f'runtime-state/{pid}-{appid}-frame-generation-1.json'
    write(path, json.dumps({'schema_version': 5, 'pid': pid, 'process_start_ticks': ticks, 'role': 'frame-generation',
                            'updated_unix_ms': updated, 'frame_generation_active': True,
                            'requested': {'name': 'pdc-' + appid}, 'applied': {'name': 'pdc-' + appid, **(applied or {})},
                            'pending': {}}).encode())


def test_runtime_reports_the_profile_the_process_launched_with(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game('123', 'game', {'engine': 4})
    _write_runtime(manager, '123')
    monkeypatch.setattr(mako.time, 'time', lambda: 1000)
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: True)
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    monkeypatch.setattr(manager, '_process_start_unix', lambda ticks: 4e9)
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}


def test_launch_snapshot_survives_edits_and_is_unknown_when_first_seen_after_one(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game('123', 'game', {'engine': 4})
    _write_runtime(manager, '123')
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: True)
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    monkeypatch.setattr(mako.time, 'time', lambda: 1000)
    started = 4e9
    monkeypatch.setattr(manager, '_process_start_unix', lambda ticks: started)
    manager.set_game('123', 'game', {'engine': 4, 'multiplier': 3})
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    started = 1.0
    other = (manager.config_root / '123' / 'launched.json')
    other.unlink()
    assert manager.runtime('123')['launched'] is None


def test_concurrent_launch_snapshots_keep_every_process(setup, monkeypatch):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game('123', 'game', {'engine': 4})
    monkeypatch.setattr(manager, '_process_start_unix', lambda ticks: 4e9)
    write = manager._write

    def slow_write(path, content):
        time.sleep(0.15)
        write(path, content)

    monkeypatch.setattr(manager, '_write', slow_write)
    threads = [threading.Thread(target=manager._launched, args=('123', pid, 7)) for pid in (41, 42)]
    threads[0].start()
    time.sleep(0.05)
    threads[1].start()
    for thread in threads:
        thread.join()
    processes = json.loads((manager.config_root / '123' / 'launched.json').read_text())['processes']
    assert set(processes) == {'41:7', '42:7'}


@pytest.fixture
def observed(setup, monkeypatch, tmp_path):
    manager, cache, _, _ = setup
    manager.install(cache)
    archive = tmp_path / 'mako5.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            content = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
            info = tarfile.TarInfo('./' + name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    monkeypatch.setattr(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
    manager.install(SimpleNamespace(ensure=lambda *args: archive), line=5)
    manager.set_game('123', 'game', {'engine': 4})
    starts = {}
    monkeypatch.setattr(mako.time, 'time', lambda: 1000)
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: True)
    monkeypatch.setattr(manager, '_runtime_locked', lambda path: True)
    monkeypatch.setattr(manager, '_process_start_unix', lambda ticks: starts.get(ticks, 4e9))
    return manager, starts


def test_a_relaunched_process_gets_its_own_snapshot(observed):
    manager, starts = observed
    _write_runtime(manager, '123', pid=42, ticks=123)
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    manager.set_game('123', 'game', {'engine': 5, 'fg_mode': 'performance', 'hdr': False})
    _write_runtime(manager, '123', pid=77, ticks=999, updated=1001000)
    assert manager.runtime('123')['launched'] == {'engine': 5, 'fg_mode': 'performance', 'hdr': False}


def test_runtime_reports_hdr_from_the_launcher_until_a_new_process_starts(observed):
    manager, _ = observed
    _write_runtime(manager, '123')
    assert manager.runtime('123')['launched']['hdr'] is False
    manager.set_game('123', 'game', {'engine': 4, 'hdr': True})
    assert manager.runtime('123')['launched']['hdr'] is False
    _write_runtime(manager, '123', pid=77, ticks=999, updated=1001000)
    assert manager.runtime('123')['launched']['hdr'] is True


def test_runtime_records_a_private_slot_launch_beside_its_own_profile(observed):
    manager, _ = observed
    foreign = write(manager.config_root / '456/launcher.conf', b'foreign launcher')
    manager.set_game('456', 'game', {'engine': 4, 'hdr': True})
    _write_runtime(manager, '456', slot='456-panel')

    assert manager.runtime('456')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': True}
    assert (manager.config_root / '456-panel/launched.json').is_file()
    assert not (manager.config_root / '456/launched.json').exists()
    assert foreign.read_bytes() == b'foreign launcher'


def test_a_process_first_seen_after_an_edit_has_no_snapshot(observed):
    manager, starts = observed
    manager.set_game('123', 'game', {'engine': 5, 'fg_mode': 'performance', 'hdr': False})
    starts[999] = 1.0
    _write_runtime(manager, '123', pid=77, ticks=999)
    assert manager.runtime('123')['launched'] is None


def test_processes_of_the_same_game_keep_separate_snapshots(observed):
    manager, starts = observed
    _write_runtime(manager, '123', pid=42, ticks=123, updated=1000000)
    assert manager.runtime('123')['launched']['engine'] == 4
    manager.set_game('123', 'game', {'engine': 5, 'fg_mode': 'balanced', 'hdr': False})
    _write_runtime(manager, '123', pid=43, ticks=124, updated=1001000)
    assert manager.runtime('123')['launched']['engine'] == 5
    _write_runtime(manager, '123', pid=42, ticks=123, updated=1002000)
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    _write_runtime(manager, '123', pid=43, ticks=124, updated=1003000)
    assert manager.runtime('123')['launched'] == {'engine': 5, 'fg_mode': 'balanced', 'hdr': False}


def test_launch_snapshots_are_bounded(observed):
    manager, starts = observed
    for index in range(7):
        manager.runtime('123')
        _write_runtime(manager, '123', pid=100 + index, ticks=500 + index, updated=1000000 + index)
        manager.runtime('123')
    record = json.loads((manager.config_root / '123' / 'launched.json').read_text())
    assert list(record['processes']) == [f'{100 + index}:{500 + index}' for index in range(3, 7)]


def test_a_snapshot_the_runtime_contradicts_is_not_trusted(observed):
    manager, starts = observed
    _write_runtime(manager, '123', applied={'frame_generation_model': 'mako-fg'})
    assert manager.runtime('123')['launched'] is None
    assert not (manager.config_root / '123' / 'launched.json').exists()
    manager.set_game('123', 'game', {'engine': 5, 'fg_mode': 'balanced', 'hdr': False})
    _write_runtime(manager, '123', pid=43, ticks=124, updated=1001000, applied={'frame_generation_model': 'mako-fg', 'mako_fg_mode': 'performance'})
    assert manager.runtime('123')['launched'] is None
    _write_runtime(manager, '123', pid=44, ticks=125, updated=1002000, applied={'frame_generation_model': 'mako-fg', 'mako_fg_mode': 'balanced'})
    assert manager.runtime('123')['launched'] == {'engine': 5, 'fg_mode': 'balanced', 'hdr': False}


def test_snapshots_from_another_boot_are_ignored(observed, monkeypatch):
    manager, starts = observed
    boot = [100]
    monkeypatch.setattr(manager, '_boot_time', lambda: boot[0])
    _write_runtime(manager, '123')
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    manager.set_game('123', 'game', {'engine': 5, 'fg_mode': 'balanced', 'hdr': False})
    starts[123] = 1.0
    assert manager.runtime('123')['launched'] == {'engine': 4, 'fg_mode': None, 'hdr': False}
    boot[0] = 200
    assert manager.runtime('123')['launched'] is None


def test_process_start_is_boot_time_plus_ticks(monkeypatch):
    stat = 'cpu  1 2 3\nbtime 1700000000\nprocesses 9\n'
    monkeypatch.setattr(mako.Path, 'read_text', lambda self, *args, **kwargs: stat if str(self) == '/proc/stat' else '')
    monkeypatch.setattr(mako.os, 'sysconf', lambda name: 100)
    assert mako.Mako._process_start_unix(2500) == 1700000025
    monkeypatch.setattr(mako.Path, 'read_text', lambda self, *args, **kwargs: 'cpu  1 2 3\n')
    assert mako.Mako._process_start_unix(2500) is None
    monkeypatch.setattr(mako.Path, 'read_text', lambda self, *args, **kwargs: (_ for _ in ()).throw(OSError()))
    assert mako.Mako._process_start_unix(2500) is None


def test_reported_mako_visual_shaders_are_isolated_from_fg_cache(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    archive = tmp_path / 'mako5.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            data = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
            info = tarfile.TarInfo('./' + name)
            info.size = len(data)
            handle.addfile(info, io.BytesIO(data))
    asset = SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    manager.install(SimpleNamespace(ensure=lambda *args: archive), asset=asset, line=5)
    result = manager.set_game('990080', 'Game', {'engine': 5, 'enabled': False,
                                                'shaders_enabled': True, 'shader_effect': 'vibrance'})
    assert result['env']['ENABLE_VKBASALT'] == '1'
    assert manager.set_game('990080', 'Game', {'multiplier': 3})['previous_launch']['env'] == result['env']
    shader_config = Path(result['env']['VKBASALT_CONFIG_FILE'])
    assert shader_config.read_text().splitlines()[-1].endswith('Vibrance.fx"')
    assert 'effects = makoVibrance' in shader_config.read_text()
    assert 'frame_generation_enabled = false' in Path(result['env']['MAKO_CONFIG']).read_text()
    assert manager.status()['profiles']['990080']['shaders_enabled'] is True
    removed = manager.set_game('990080', 'Game', {'shaders_enabled': False})
    assert removed['env'].get('ENABLE_VKBASALT') is None
    assert removed['previous_launch']['env'] == result['env']
    manager.set_game('990080', 'Game', {'engine': 5, 'enabled': True, 'shaders_enabled': True})
    manager.set_game('990080', 'Game', None)
    resumed = manager.set_game('990080', 'Game', {'engine': 5, 'shaders_enabled': True})
    assert resumed['env'] == result['env']


def test_existing_mako5_install_gains_shaders_without_losing_profile(setup, tmp_path):
    manager, _, _, _ = setup
    def archive_for(names, filename):
        archive = tmp_path / filename
        with tarfile.open(archive, 'w:xz') as handle:
            for name in names:
                data = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
                info = tarfile.TarInfo('./' + name)
                info.size = len(data)
                handle.addfile(info, io.BytesIO(data))
        return archive
    old_archive = archive_for(mako.PAYLOAD5_LEGACY, 'old.tar.xz')
    new_archive = archive_for(mako.PAYLOAD5, 'new.tar.xz')
    for archive in (old_archive, new_archive):
        asset = SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
        if archive == old_archive:
            original = mako.PAYLOAD5
            mako.PAYLOAD5 = mako.PAYLOAD5_LEGACY
            try:
                manager.install(SimpleNamespace(ensure=lambda *args: archive), asset=asset, line=5)
            finally:
                mako.PAYLOAD5 = original
            manager.set_game('7', 'Game', {'engine': 5, 'multiplier': 3})
            assert manager.status()['v5']['shaders_ready'] is False
        else:
            manager.install(SimpleNamespace(ensure=lambda *args: archive), asset=asset, line=5)
    assert manager.status()['v5']['shaders_ready'] is True
    assert manager.status()['profiles']['7']['multiplier'] == 3
    assert manager.set_game('7', 'Game', {'shaders_enabled': True})['env']['ENABLE_VKBASALT'] == '1'
    shader = manager.prefix5 / next(iter(mako.SHADER_PAYLOAD))
    shader.unlink()
    manager.install(SimpleNamespace(ensure=lambda *args: new_archive), asset=asset, line=5)
    assert shader.is_file() and manager.status()['profiles']['7']['multiplier'] == 3


def _install_mako5(manager, monkeypatch, tmp_path, version=None):
    archive = tmp_path / 'mako5-lsfg4.tar.xz'
    with tarfile.open(archive, 'w:xz') as handle:
        for name in mako.PAYLOAD5:
            content = b'#!/bin/sh\nexit 0\n' if name.startswith('bin/') else b'payload'
            info = tarfile.TarInfo('./' + name)
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
    monkeypatch.setattr(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
    manager.install(SimpleNamespace(ensure=lambda *args: archive), line=5, version=version)


def _lsfg4_cli(monkeypatch, compatible, advice=None, homes=None):
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        if '--lsfg-model' in args:
            if homes is not None:
                homes.append(kwargs['env']['HOME'])
            kwargs['stdout'].write(json.dumps({'schema_version': 1, 'compatible': compatible, 'tested': None,
                                               'branch_advice': advice}).encode())
            return SimpleNamespace(returncode=0 if compatible else 1)
        kwargs['stdout'].write(b'{"schema_version":1,"compatible":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(mako.subprocess, 'run', run)
    return calls


def test_lossless4_runs_the_lsfg4_model_from_the_users_dll(setup, monkeypatch, tmp_path):
    manager, _, dll, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    homes = []
    calls = _lsfg4_cli(monkeypatch, True, homes=homes)
    assert manager.status(check_lsfg4=True)['v5']['lsfg4'] == {'ready': True, 'reason': None, 'branch_advice': None}
    result = manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True, 'multiplier': 3, 'flow': 'balanced'}, live='4242')
    config = Path(result['env']['MAKO_CONFIG']).read_text()
    assert 'frame_generation_model = "lossless-scaling"' in config and 'lsfg_model = "lsfg-4.0"' in config
    assert 'mako-fg' not in config and 'mako_fg_mode' not in config
    assert f'dll = {json.dumps(str(dll))}' in config and 'multiplier = 3' in config and 'flow_scale = 0.75' in config
    assert result['wrappers'] == [str(manager.prefix5 / 'bin/mako-launch')]
    inspected = [call for call in calls if '--lsfg-model' in call]
    assert inspected[0][1:] == ['inspect-dll', '--dll', str(dll), '--lsfg', '--lsfg-model', 'lsfg-4.0']
    assert homes == [str(manager.home)]
    status = manager.status()
    assert status['profiles']['9']['lsfg4'] is True and status['lsfg4_games'] == ['4242']
    assert status['mako4_games'] == []
    assert 'lsfg4' not in status['v5']


def test_lossless4_refuses_a_dll_without_the_model_and_names_the_branch(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, False, 'public')
    assert manager.status(check_lsfg4=True)['v5']['lsfg4'] == {'ready': False, 'reason': 'mako_lsfg4_unavailable', 'branch_advice': 'public'}
    with pytest.raises(mako.MakoError, match='mako_lsfg4_unavailable'):
        manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})
    assert '9' not in manager.status()['profiles']


def test_status_lists_mako4_games_by_their_live_appid(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, True)
    manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True}, live='4242')
    state = json.loads(manager.manifest_path.read_text())
    state['profiles']['10'] = {**state['profiles']['9'], 'engine': 4, 'lsfg4': False, 'live': '10'}
    state['profiles']['11'] = {**state['profiles']['9'], 'engine': 4, 'lsfg4': False, 'live': '11', 'enabled': False}
    # Mako 4 profiles from older Panel versions carry neither `live` nor `engine`: a Steam game by its appid, a
    # shortcut by its launch identity, which Panel maps back to the shortcut.
    state['profiles']['601150'] = {'enabled': True}
    state['profiles']['99999999999'] = {'enabled': True}
    manager.manifest_path.write_text(json.dumps(state))
    manager.record_games({'99999999999': '3000000000'})
    status = manager.status()
    assert status['lsfg4_games'] == ['4242'] and status['mako4_games'] == ['10', '601150', '3000000000']
    assert manager.has_profile('3000000000') and manager.has_profile('601150') and not manager.has_profile('7')


def test_lossless4_activates_when_the_inspection_gives_no_answer(setup, monkeypatch, tmp_path):
    # A busy machine: mako-cli ran past its timeout and Panel refused LSFG 4.0 as "not available" although the DLL
    # carries it.
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    def run(args, **kwargs):
        if '--lsfg-model' in args:
            kwargs['stderr'].write(b'loading model')
            raise mako.subprocess.TimeoutExpired(args, kwargs['timeout'])
        kwargs['stdout'].write(b'{"schema_version":1,"compatible":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(mako.subprocess, 'run', run)
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['reason'] == 'mako_unchecked'
    inspections = []
    monkeypatch.setattr(mako.subprocess, 'run', lambda args, **kwargs: inspections.append(args) or run(args, **kwargs))
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['reason'] == 'mako_unchecked'
    assert not inspections  # a poll right after a check with no answer does not start another one
    config = Path(manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})['env']['MAKO_CONFIG']).read_text()
    assert 'lsfg_model = "lsfg-4.0"' in config


def test_lossless4_needs_mako_59_and_the_dll(setup, monkeypatch, tmp_path):
    manager, _, dll, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path, version='5.8.0')
    _lsfg4_cli(monkeypatch, True)
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['reason'] == 'mako_update'
    with pytest.raises(mako.MakoError, match='mako_update'):
        manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})
    manager.install(SimpleNamespace(ensure=lambda *args: tmp_path / 'mako5-lsfg4.tar.xz'), line=5, version='5.9.0')
    dll.unlink()
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['reason'] == 'mako_dll_missing'


@pytest.mark.parametrize('config', [{'engine': 4, 'lsfg4': True}, {'engine': 5, 'lsfg4': 'yes'}])
def test_lossless4_options_are_bounded(setup, config):
    manager, _, _, _ = setup
    with pytest.raises(mako.MakoError, match='mako_options'):
        mako._options(config)


def test_lossless4_inspection_runs_as_the_home_owner_with_a_clean_environment(setup, monkeypatch, tmp_path):
    # LSFG 4.0 loads Proton's libvkd3d-shader from the user's Steam library: root must not load it.
    manager, _, dll, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    seen = []
    def run(args, **kwargs):
        seen.append(kwargs)
        kwargs['stdout'].write(b'{"schema_version":1,"compatible":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(mako.subprocess, 'run', run)
    monkeypatch.setattr(mako.os, 'geteuid', lambda: 0)
    monkeypatch.setenv('LD_PRELOAD', '/root/evil.so')
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['ready'] is True
    owner = manager.home.stat()
    assert seen[-1]['user'] == owner.st_uid and seen[-1]['group'] == owner.st_gid and seen[-1]['extra_groups'] == []
    assert seen[-1]['env']['HOME'] == str(manager.home) and 'LD_PRELOAD' not in seen[-1]['env']


def test_lossless4_inspection_is_cached_per_dll(setup, monkeypatch, tmp_path):
    manager, _, dll, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    calls = _lsfg4_cli(monkeypatch, False, 'public')
    manager.status(check_lsfg4=True)
    manager.status(check_lsfg4=True)
    assert sum('--lsfg-model' in call for call in calls) == 1
    write(dll, b'updated by Steam')
    _lsfg4_cli(monkeypatch, True)
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['ready'] is True


def test_lossless4_negative_inspection_expires_while_steam_writes_the_dll(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, False)
    clock = [100.0]
    monkeypatch.setattr(mako.time, 'monotonic', lambda: clock[0])
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['ready'] is False
    calls = _lsfg4_cli(monkeypatch, True)
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['ready'] is False
    clock[0] += mako.LSFG4_NEGATIVE_S + 1
    assert manager.status(check_lsfg4=True)['v5']['lsfg4']['ready'] is True
    clock[0] += 3600
    manager.status(check_lsfg4=True)
    assert sum('--lsfg-model' in call for call in calls) == 1


def test_lossless4_runtime_reports_the_fallback_to_mako_fg(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, True)
    result = manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})
    state = Path(result['env']['MAKO_CONFIG']).parent / 'runtime-state'
    snapshot = {'frame_generation_model': 'lossless-scaling', 'lsfg_model': 'lsfg-4.0', 'multiplier': 2}
    write(state / 'fg.json', json.dumps({
        'schema_version': 5, 'role': 'frame-generation', 'updated_unix_ms': int(time.time() * 1000), 'pid': 1, 'process_start_ticks': 1,
        'requested': {**snapshot, 'frame_generation_model': 'mako-fg', 'name': 'pdc-9'}, 'applied': {**snapshot, 'frame_generation_model': 'mako-fg'},
        'frame_generation_active': True}).encode())
    monkeypatch.setattr(mako.Mako, '_runtime_locked', staticmethod(lambda path: True))
    monkeypatch.setattr(manager, '_process_matches', lambda pid, ticks: True)
    monkeypatch.setattr(mako.Mako, '_process_start_unix', classmethod(lambda cls, ticks: time.time() + 10))
    runtime = manager.runtime('9')
    assert runtime['requested']['lsfg_model'] == 'lsfg-4.0' and runtime['lsfg4_fallback'] is True
    assert runtime['applied']['frame_generation_model'] == 'mako-fg'
    assert runtime['launched'] == {'engine': 5, 'fg_mode': None, 'hdr': False, 'lsfg4': True}
    write(state / 'fg.json', json.dumps({
        'schema_version': 5, 'role': 'frame-generation', 'updated_unix_ms': int(time.time() * 1000), 'pid': 1, 'process_start_ticks': 1,
        'requested': {**snapshot, 'name': 'pdc-9'}, 'applied': snapshot, 'frame_generation_active': True}).encode())
    assert manager.runtime('9')['lsfg4_fallback'] is False


def test_paused_lossless4_profile_keeps_its_engine(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, True)
    manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})
    manager.set_game('9', 'Game', {'enabled': False})
    paused = manager._state()['paused']['9']
    assert paused['engine'] == 5 and paused['lsfg4'] is True


def test_mako4_reports_a_lossless_dll_it_can_no_longer_read(setup, monkeypatch):
    manager, cache, dll, _ = setup
    manager.install(cache)
    calls = []
    def run(args, **kwargs):
        calls.append((args, kwargs.get('env', {}).get('HOME')))
        kwargs['stdout'].write(b'{"schema_version":1,"compatible":false}')
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(mako.subprocess, 'run', run)
    assert 'dll_compatible' not in manager.status()
    assert manager.status(check_mako4=True)['dll_compatible'] is False
    assert manager.status(check_mako4=True)['dll_compatible'] is False
    mako4 = [call for call in calls if str(manager.prefix) in call[0][0]]
    assert len(mako4) == 1 and mako4[0][0][1:] == ['inspect-dll', '--dll', str(dll), '--lsfg'] and mako4[0][1] == str(manager.home)
    dll.unlink()
    assert manager.status(check_mako4=True)['dll_compatible'] is None


def test_lossless4_edits_keep_working_when_steam_reverted_the_branch(setup, monkeypatch, tmp_path):
    manager, _, dll, _ = setup
    _install_mako5(manager, monkeypatch, tmp_path)
    _lsfg4_cli(monkeypatch, True)
    manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True})
    write(dll, b'lsfg-vk branch')
    calls = _lsfg4_cli(monkeypatch, False, 'lsfg-vk')
    config = Path(manager.set_game('9', 'Game', {'multiplier': 3})['env']['MAKO_CONFIG']).read_text()
    assert 'multiplier = 3' in config and 'lsfg_model = "lsfg-4.0"' in config
    manager.set_game('9', 'Game', {'enabled': False})
    manager.set_game('9', 'Game', {'engine': 5, 'lsfg4': True, 'enabled': True})
    assert not any('--lsfg-model' in call for call in calls)
    with pytest.raises(mako.MakoError, match='mako_lsfg4_unavailable'):
        manager.set_game('10', 'Other', {'engine': 5, 'lsfg4': True})


def test_an_edited_profile_survives_turning_the_game_off_and_on_and_every_later_copy(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    conf = Path(manager.set_game('123', 'Game', {'multiplier': 3})['env']['MAKO_CONFIG'])
    conf.write_text(conf.read_text() + '# first\n')
    manager.set_game('123', 'Game', None)
    manager.set_game('123', 'Game', {'multiplier': 2})
    assert 'first' not in conf.read_text()
    conf.write_text('second')
    manager.set_game('123', 'Game', {'multiplier': 4})
    copies = [path.read_text() for path in conf.parent.iterdir() if '.before-panel' in path.name]
    assert len(copies) == 2 and any('first' in text for text in copies) and 'second' in copies


DRIRC = '''<driconf>
  <device driver="anv">
    <application name="Witcher3" executable="witcher3.exe"><option name="force_vk_vendor" value="-1"/></application>
    <!-- <application name="Old" executable="old.exe"><option name="force_vk_vendor" value="-1"/></application> -->
    <application name="Other" executable="other.exe"><option name="anv_assume_full_subgroups" value="16"/></application>
  </device>
  <device driver="nvk"><application name="NMS" executable="NMS.exe"><option name="force_vk_vendor" value="-1"/></application></device>
</driconf>'''


def test_only_the_games_mesa_disguises_on_intel_count(tmp_path, monkeypatch):
    monkeypatch.setattr(mako, 'DRIRC', str(tmp_path))
    assert mako.masked_games() == frozenset()
    (tmp_path / '00-mesa-defaults.conf').write_text(DRIRC)
    (tmp_path / '01-broken.conf').write_text('<driconf>')
    assert mako.masked_games() == {'witcher3.exe'}


def test_mako5_process_sees_the_gpu_the_game_sees(setup, tmp_path):
    from unittest.mock import patch
    manager, cache, _, _ = setup
    manager.install(cache)
    payload = tmp_path / 'mako5.tar.xz'
    with tarfile.open(payload, 'w:xz') as archive:
        for name in mako.PAYLOAD5:
            info = tarfile.TarInfo('./' + name)
            info.size = 17
            archive.addfile(info, io.BytesIO(b'#!/bin/sh\nexit 0\n'))
    with patch.object(mako, 'ASSET5', SimpleNamespace(sha256=hashlib.sha256(payload.read_bytes()).hexdigest())):
        manager.install(SimpleNamespace(ensure=lambda *args: payload), line=5)
        def launch(config, **extra):
            return manager.set_game('42', 'Game', config, **extra)['env'].get('force_vk_vendor')
        assert launch({'engine': 5}) is None and manager.saved_for() == {'42': (False, True)}
        assert launch({'engine': 5}, masked=True) == '-1'
        assert launch({'enabled': False, 'scaling_enabled': True}, masked=True) is None and manager.saved_for() == {'42': (False, False)}
        assert launch({'enabled': True, 'scaling_enabled': False, 'engine': 4}, masked=True) is None
