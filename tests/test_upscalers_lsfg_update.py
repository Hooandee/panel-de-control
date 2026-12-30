import json
from pathlib import Path
from unittest.mock import patch

import pytest

from upscalers import lsfg


def payload(root, content):
    for name in lsfg.LAYER_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith('.json'):
            library = 'liblsfg-vk-layer.x86.so' if '.x86.' in name else 'liblsfg-vk-layer.so'
            path.write_text(json.dumps({'file_format_version': '1.1.0', 'build': content.decode(), 'layer': {
                'name': 'VK_LAYER_LSFGVK_frame_generation', 'library_path': f'../../../lib/{library}', 'type': 'GLOBAL',
                'disable_environment': {'DISABLE_LSFGVK': '1'}}}))
        else:
            path.write_bytes(content + name.encode())
    return root


@pytest.fixture
def installed(tmp_path):
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state')
    engine.install(payload(tmp_path / 'old', b'old'), 'old')
    engine.set_game('10', 'Game', {'multiplier': 3})
    engine.set_game('11', 'Paused', {})
    engine.set_game('11', 'Paused', None)
    return engine, payload(tmp_path / 'new', b'new')


def snapshot(engine):
    paths = [engine.local / name for name in lsfg.INSTALLED.values()]
    paths += [engine.config_path, engine.manifest_path]
    return {path: path.read_bytes() if path.exists() else None for path in paths}


def test_update_preserves_profiles_and_reports_version(installed):
    engine, new = installed
    before = engine._manifest()
    result = engine.install(new, 'new')
    assert result['version'] == 'new'
    assert engine._manifest()['profiles'] == before['profiles']
    assert engine._manifest()['paused'] == before['paused']
    for name, target in lsfg.INSTALLED.items():
        content = (engine.local / target).read_bytes()
        assert json.loads(content)['build'] == 'new' if name.endswith('.json') else content == (new / name).read_bytes()


@pytest.mark.parametrize('method', ['_save', '_write_config'])
def test_failure_restores_all_previous_bytes(installed, method):
    engine, new = installed
    if method == '_write_config':
        engine.config_path.unlink()
    before = snapshot(engine)
    original = getattr(engine, method)
    def fail_after_write(*args):
        original(*args)
        raise OSError('disk failure')
    with patch.object(engine, method, side_effect=fail_after_write):
        with pytest.raises(lsfg.LsfgError):
            engine.install(new, 'new')
    assert snapshot(engine) == before


def test_checks_whole_archive_before_writing(installed):
    engine, new = installed
    (new / lsfg.LAYER_FILES[-1]).unlink()
    before = snapshot(engine)
    with pytest.raises(lsfg.LsfgError):
        engine.install(new, 'new')
    assert snapshot(engine) == before


def test_deferral_after_staging_keeps_previous_install(installed):
    engine, new = installed
    before = snapshot(engine)
    def defer():
        assert snapshot(engine) == before
        raise RuntimeError('running')
    with pytest.raises(RuntimeError, match='running'):
        engine.install(new, 'new', before_commit=defer)
    assert snapshot(engine) == before


def test_a_link_inside_the_archive_is_refused(installed):
    engine, new = installed
    source = new / lsfg.LAYER_FILES[0]
    saved = source.with_suffix('.real')
    source.rename(saved)
    source.symlink_to(saved)
    before = snapshot(engine)
    with pytest.raises(lsfg.LsfgError):
        engine.install(new, 'new')
    assert snapshot(engine) == before


def test_a_link_with_the_name_of_a_file_is_replaced_and_never_written_through(installed, tmp_path):
    engine, new = installed
    away = tmp_path / 'away.so'
    away.write_bytes(b'not ours')
    target = engine.local / lsfg.INSTALLED[lsfg.LAYER_FILES[0]]
    target.unlink()
    target.symlink_to(away)
    assert engine.install(new, 'new')['installed']
    assert away.read_bytes() == b'not ours' and not target.is_symlink()


@pytest.mark.parametrize('fail_at', range(1, 6))
def test_publish_failure_restores_replaced_library(installed, fail_at):
    engine, new = installed
    before = snapshot(engine)
    import os
    original = os.replace
    count = 0
    def fail_once(source, destination):
        nonlocal count
        count += 1
        if count == fail_at:
            raise OSError('disk failure')
        return original(source, destination)
    with patch.object(lsfg.os, 'replace', side_effect=fail_once):
        with pytest.raises(lsfg.LsfgError):
            engine.install(new, 'new')
    assert snapshot(engine) == before


def test_failed_first_install_leaves_no_installation(tmp_path):
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state')
    new = payload(tmp_path / 'new', b'new')
    before = snapshot(engine)
    with patch.object(engine, '_write_config', side_effect=OSError('disk failure')):
        with pytest.raises(lsfg.LsfgError):
            engine.install(new, 'new')
    assert snapshot(engine) == before
    assert not list(engine.home.rglob('.lsfg-*'))


def test_update_does_not_truncate_open_library(installed):
    engine, new = installed
    path = engine.local / lsfg.INSTALLED[lsfg.LAYER_FILES[0]]
    old = path.read_bytes()
    with path.open('rb') as existing_handle:
        engine.install(new, 'new')
        assert existing_handle.read() == old
    assert path.read_bytes() != old


def test_profile_change_waits_for_update_and_is_preserved(installed):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    engine, new = installed
    staged = threading.Event()
    release = threading.Event()
    profile_started = threading.Event()
    profile_done = threading.Event()
    def before_commit():
        staged.set()
        assert release.wait(3)
    def change_profile():
        profile_started.set()
        engine.set_game('10', 'Game', {'multiplier': 4})
        profile_done.set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        updating = pool.submit(engine.install, new, 'new', before_commit)
        assert staged.wait(3)
        changing = pool.submit(change_profile)
        assert profile_started.wait(3)
        try:
            assert not profile_done.wait(0.05)
        finally:
            release.set()
        updating.result(timeout=3)
        changing.result(timeout=3)
    assert engine.status()['version'] == 'new'
    assert engine.status()['profiles']['10']['multiplier'] == 4


@pytest.mark.parametrize('when', ['before', 'after_staging'])
def test_a_linked_folder_is_never_followed(installed, tmp_path, when):
    engine, new = installed
    folder = engine.config_path.parent
    away = tmp_path / 'away'

    def link():
        folder.rename(tmp_path / 'moved')
        away.mkdir()
        folder.symlink_to(away, target_is_directory=True)

    if when == 'before':
        link()
    with pytest.raises(lsfg.LsfgError):
        engine.install(new, 'new', before_commit=link if when == 'after_staging' else None)
    assert list(away.iterdir()) == []


def test_update_preserves_existing_config_bytes(installed):
    engine, new = installed
    content = engine.config_path.read_bytes().replace(b'allow_fp16 = true', b'allow_fp16 = false')
    engine.config_path.write_bytes(content)
    engine.install(new, 'new')
    assert engine.config_path.read_bytes() == content


@pytest.mark.parametrize('remaining', ['partial', 'none', 'matching_untracked'])
def test_reinstall_after_layer_removal_keeps_reported_profiles(tmp_path, remaining):
    import json
    import tomllib

    fixture = Path(__file__).parent / 'fixtures/upscalers/lsfg_recovery_profiles.json'
    profiles = json.loads(fixture.read_text())['profiles']
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state', arm=False)
    layer = payload(tmp_path / 'archive', b'official')
    engine.install(layer, 'lsfg-vk-2.0.0')
    for appid, profile in profiles.items():
        engine.set_game(appid, profile['name'], profile, profile['exe'])
    targets = [engine.local / name for name in lsfg.INSTALLED.values()]
    config = engine.config_path.read_bytes()
    if remaining == 'matching_untracked':
        engine.manifest_path.write_text(json.dumps({'files': {}, 'profiles': profiles}))
    for target in targets[1:] if remaining != 'none' else targets:
        target.unlink()
    retained_inode = targets[0].stat().st_ino if remaining != 'none' else None

    assert not engine.status()['installed']
    result = engine.install(layer, 'lsfg-vk-2.0.0')

    assert result['installed']
    assert result['profiles'] == profiles
    assert engine.config_path.read_bytes() == config
    assert {row['name'] for row in tomllib.loads(config.decode())['profile']} == {'pdc-1', 'pdc-2'}
    assert all(target.is_file() for target in targets)
    if retained_inode is not None:
        assert targets[0].stat().st_ino == retained_inode
    attempt = engine.report()['installation']
    assert attempt['state'] == 'done'
    assert attempt['files'][lsfg.LAYER_FILES[0]] == {
        'partial': 'kept', 'none': 'created', 'matching_untracked': 'kept',
    }[remaining]
