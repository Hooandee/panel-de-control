from pathlib import Path
from unittest.mock import patch

import pytest

from upscalers import lsfg


def payload(root, content):
    for name in lsfg.LAYER_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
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
    paths = [engine.local / name for name in lsfg.LAYER_FILES]
    paths += [engine.config_path, engine.manifest_path]
    return {path: path.read_bytes() if path.exists() else None for path in paths}


def test_update_preserves_profiles_and_reports_version(installed):
    engine, new = installed
    before = engine._manifest()
    result = engine.install(new, 'new')
    assert result['version'] == 'new'
    assert engine._manifest()['profiles'] == before['profiles']
    assert engine._manifest()['paused'] == before['paused']
    for name in lsfg.LAYER_FILES:
        assert (engine.local / name).read_bytes() == (new / name).read_bytes()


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


@pytest.mark.parametrize('kind', ['modified', 'target_symlink', 'source_symlink'])
def test_refuses_changed_ownership_and_symlinks(installed, kind):
    engine, new = installed
    target = engine.local / lsfg.LAYER_FILES[0]
    source = new / lsfg.LAYER_FILES[0]
    if kind == 'modified':
        target.write_bytes(b'foreign edit')
    else:
        path = target if kind == 'target_symlink' else source
        saved = path.with_suffix('.real')
        path.rename(saved)
        path.symlink_to(saved)
    before = snapshot(engine)
    with pytest.raises(lsfg.LsfgError):
        engine.install(new, 'new')
    assert snapshot(engine) == before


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
    path = engine.local / lsfg.LAYER_FILES[0]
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


def test_parent_symlink_is_refused(installed):
    engine, new = installed
    directory = engine.local / 'lib'
    directory.rename(engine.local / 'real-lib')
    directory.symlink_to(engine.local / 'real-lib')
    before = snapshot(engine)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(new, 'new')
    assert snapshot(engine) == before


def test_adopting_foreign_config_over_owned_install_can_reinstall(installed):
    engine, new = installed
    profiles = engine.status()['profiles']
    engine.config_path.write_bytes(b'version = 2\n# External configuration\n')
    original = {path: content for path, content in snapshot(engine).items() if path != engine.manifest_path}
    engine.adopt_foreign()
    assert not engine.status()['installed']
    engine.install(new, 'new')
    assert engine.status()['profiles'] == profiles
    assert engine.status()['foreign_backup']
    engine.uninstall()
    engine.restore_foreign()
    assert {path: path.read_bytes() for path in original} == original


def test_partial_restore_never_overwrites_the_users_backup(installed):
    engine, new = installed
    original = b'version = 2\n# External configuration\n'
    engine.config_path.write_bytes(original)
    engine.adopt_foreign()
    engine.install(new, 'new')
    engine.uninstall(preserve_profiles=True)
    engine.config_path.write_bytes(b'version = 2\n# New external configuration\n')
    assert engine.restore_foreign()['foreign_backup']
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.adopt_foreign()
    engine.config_path.unlink()
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == original


def test_restore_after_restart_between_adoption_and_install(installed):
    engine, _ = installed
    profiles = engine.status()['profiles']
    engine.config_path.write_bytes(b'version = 2\n# external\n')
    engine.adopt_foreign()
    reopened = lsfg.Lsfg(str(engine.home), engine.manifest_path.parent, arm=False)
    try:
        restored = reopened.switch_to_foreign()
        assert restored['profiles'] == {}
        assert restored['saved_profiles'] == profiles
        assert restored['cleared'] == ['10', '11']
        assert reopened.config_path.read_bytes() == b'version = 2\n# external\n'
    finally:
        reopened.close()


def test_failed_foreign_adoption_restores_originals_and_allows_retry(installed):
    engine, _ = installed
    engine.config_path.write_bytes(b'version = 2\n# External configuration\n')
    before = snapshot(engine)
    move = lsfg.shutil.move

    def fail_second(source, target):
        if source == str(engine.local / lsfg.LAYER_FILES[1]):
            raise OSError('disk error')
        return move(source, target)

    with patch.object(lsfg.shutil, 'move', side_effect=fail_second), pytest.raises(OSError):
        engine.adopt_foreign()
    assert snapshot(engine) == before
    assert engine.adopt_foreign()['foreign_backup']


def test_restore_and_readopt_keep_settings_dormant_by_game(installed):
    engine, new = installed
    with pytest.raises(lsfg.LsfgError, match='lsfg_no_backup'):
        engine.switch_to_foreign()
    engine.set_game('12', 'Other', {'multiplier': 2, 'flow_scale': 0.75, 'performance': False})
    profiles = engine.status()['profiles']
    engine.config_path.write_bytes(b'version = 2\n# External configuration\n')
    engine.adopt_foreign()
    engine.install(new, 'new')
    with patch.object(engine, 'restore_foreign', side_effect=OSError('disk error')):
        with pytest.raises(OSError):
            engine.switch_to_foreign()
    restored = engine.switch_to_foreign()
    assert restored['cleared'] == ['10', '11', '12']
    assert restored['profiles'] == {}
    engine.confirm_clear('10')
    assert engine.switch_to_foreign()['cleared'] == ['11', '12']
    for appid in ('11', '12'):
        engine.confirm_clear(appid)
    engine.adopt_foreign()
    result = engine.install(new, 'new')
    assert result['profiles'] == {}
    assert result['saved_profiles'] == profiles
    assert engine.set_game('10', 'Game', result['saved_profiles']['10'])['profile'] == profiles['10']
    assert '12' not in engine.status()['profiles']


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
    targets = [engine.local / name for name in lsfg.LAYER_FILES]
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
        'partial': 'owned', 'none': 'missing_owned', 'matching_untracked': 'matches_archive',
    }[remaining]


def test_reinstall_reports_untracked_conflict_without_overwriting(tmp_path):
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state', arm=False)
    target = engine.local / lsfg.LAYER_FILES[1]
    target.parent.mkdir(parents=True)
    target.write_bytes(b'unknown library')
    layer = payload(tmp_path / 'archive', b'official')
    before = snapshot(engine)

    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(layer, 'lsfg-vk-2.0.0')

    assert snapshot(engine) == before
    attempt = engine.report()['installation']
    assert attempt['state'] == 'blocked'
    assert attempt['files'][lsfg.LAYER_FILES[1]] == 'untracked_mismatch'


@pytest.mark.parametrize('name', [lsfg.LAYER_FILES[1], lsfg.CONFIG])
def test_install_keeps_external_file_created_during_publish(tmp_path, monkeypatch, name):
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state', arm=False)
    layer = payload(tmp_path / 'archive', b'official')
    target = engine.home / name if name == lsfg.CONFIG else engine.local / name
    link = lsfg.os.link

    def add_external_file(source, destination):
        if destination == target:
            target.write_bytes(b'created by another writer')
        return link(source, destination)

    monkeypatch.setattr(lsfg.os, 'link', add_external_file)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(layer, 'lsfg-vk-2.0.0')

    assert target.read_bytes() == b'created by another writer'
    assert all(content is None for path, content in snapshot(engine).items() if path != target)
    assert engine.report()['installation']['state'] == 'rolled_back'


def test_rollback_keeps_library_replaced_by_another_writer(installed, monkeypatch):
    engine, new = installed
    target = engine.local / lsfg.LAYER_FILES[0]
    next_target = engine.local / lsfg.LAYER_FILES[1]
    external = target.with_name('external.so')
    external.write_bytes(b'other writer published after the first library')
    before = snapshot(engine)
    link = lsfg.os.link

    def fail_link(source, destination, **kwargs):
        if external.exists() and destination == next_target:
            assert target.read_bytes() == (new / lsfg.LAYER_FILES[0]).read_bytes()
            lsfg.os.replace(external, target)
            raise OSError('disk failure')
        return link(source, destination, **kwargs)

    monkeypatch.setattr(lsfg.os, 'link', fail_link)
    with pytest.raises(lsfg.LsfgError):
        engine.install(new, 'new')

    assert snapshot(engine) == {**before, target: b'other writer published after the first library'}
    assert [path.read_bytes() for path in target.parent.glob('.lsfg-recovery-*')] == [before[target]]
    assert engine.report()['installation']['state'] == 'rollback_failed'


def test_update_verifies_library_displaced_at_publish(installed, monkeypatch):
    engine, new = installed
    target = engine.local / lsfg.LAYER_FILES[0]
    replace = lsfg.os.replace
    external = target.with_name('external.so')
    external.write_bytes(b'other writer published during replacement')

    def replace_with_external_change(source, destination):
        if external.exists() and (source == target or destination == target):
            replace(external, target)
        return replace(source, destination)

    monkeypatch.setattr(lsfg.os, 'replace', replace_with_external_change)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(new, 'new')

    assert target.read_bytes() == b'other writer published during replacement'
    assert engine.report()['installation']['files'][lsfg.LAYER_FILES[0]] == 'owned_modified'


def test_repair_does_not_confirm_a_retained_file_changed_during_publish(installed, monkeypatch):
    engine, _ = installed
    archive = payload(engine.home.parent / 'same-version', b'old')
    retained = engine.local / lsfg.LAYER_FILES[0]
    missing = engine.local / lsfg.LAYER_FILES[1]
    missing.unlink()
    manifest = engine.manifest_path.read_bytes()
    link = lsfg.os.link

    def change_retained_file(source, destination, **kwargs):
        link(source, destination, **kwargs)
        if destination == missing:
            retained.write_bytes(b'changed by another writer')

    monkeypatch.setattr(lsfg.os, 'link', change_retained_file)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(archive, 'old')

    assert retained.read_bytes() == b'changed by another writer'
    assert not missing.exists()
    assert engine.manifest_path.read_bytes() == manifest
    assert engine.report()['installation']['state'] == 'rolled_back'


def test_update_keeps_profile_manifest_available_until_commit(installed, monkeypatch):
    engine, new = installed
    previous = engine.manifest_path.read_bytes()
    replace = lsfg.os.replace
    link = lsfg.os.link

    def check_manifest(publish):
        def checked(source, destination, **kwargs):
            if destination == engine.manifest_path:
                assert engine.manifest_path.read_bytes() == previous
            return publish(source, destination, **kwargs)
        return checked

    monkeypatch.setattr(lsfg.os, 'replace', check_manifest(replace))
    monkeypatch.setattr(lsfg.os, 'link', check_manifest(link))
    assert engine.install(new, 'new')['profiles']['10']['multiplier'] == 3


def test_rechecks_layer_parent_after_staging(installed, tmp_path):
    engine, new = installed
    lib = engine.local / 'lib'
    moved = engine.local / 'previous-lib'
    external = tmp_path / 'external-lib'
    external.mkdir()
    target = external / Path(lsfg.LAYER_FILES[0]).name
    target.write_bytes((engine.local / lsfg.LAYER_FILES[0]).read_bytes())

    def change_parent():
        lib.rename(moved)
        lib.symlink_to(external, target_is_directory=True)

    original = target.read_bytes()
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.install(new, 'new', before_commit=change_parent)

    assert target.read_bytes() == original
    assert list(external.iterdir()) == [target]
