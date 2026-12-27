import errno
import json
import os
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from test_upscalers_lsfg_update import installed, payload
from upscalers import lsfg

FIXTURE = json.loads((Path(__file__).parent / 'fixtures/issue_2002_lsfg.json').read_text())
OLD = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# before Panel\n'
NEW = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# after Panel\n'
CONFIG = '.config/lsfg-vk/conf.toml'


@pytest.fixture
def reported(tmp_path):
    """The other tool rewrote its config after Panel had put the first one aside, and was then removed."""
    state = tmp_path / 'state'
    backup = state / 'lsfg-foreign'
    (backup / CONFIG).parent.mkdir(parents=True)
    (backup / CONFIG).write_bytes(OLD)
    manifest = json.loads(json.dumps(FIXTURE['manifest']))
    manifest['foreign_backup']['dir'] = str(backup)
    (state / 'lsfg.json').write_text(json.dumps(manifest))
    engine = lsfg.Lsfg(str(tmp_path / 'home'), state, arm=False)
    engine.config_path.parent.mkdir(parents=True)
    engine.config_path.write_bytes(NEW)
    assert {key: engine.status()[key] for key in FIXTURE['status']} == FIXTURE['status']
    return engine, payload(tmp_path / 'layer', b'layer')


def stored(engine):
    return sorted(path.read_bytes() for path in engine.manifest_path.parent.glob('lsfg-foreign*/' + CONFIG))


def test_reported_lock_can_be_adopted_and_every_copy_comes_back(reported):
    engine, layer = reported
    adopted = engine.adopt_foreign()
    assert not adopted['foreign'] and adopted['foreign_backup']
    assert adopted['saved_profiles'] == FIXTURE['manifest']['saved_profiles']
    assert engine.install(layer, 'lsfg-vk-2.1.0')['installed']
    assert stored(engine) == sorted([OLD, NEW])
    assert engine.switch_to_foreign()['foreign_backup']
    assert engine.config_path.read_bytes() == NEW
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == OLD
    assert stored(engine) == [NEW]
    assert engine.status()['saved_profiles'] == FIXTURE['manifest']['saved_profiles']


def test_going_back_over_newer_files_swaps_them_and_never_drops_one(reported):
    engine, _ = reported
    for current, kept in ((OLD, NEW), (NEW, OLD), (OLD, NEW)):
        engine.switch_to_foreign()
        assert engine.config_path.read_bytes() == current
        assert stored(engine) == [kept]


def test_going_back_to_an_identical_config_ends_the_backup(reported):
    engine, _ = reported
    engine.config_path.write_bytes(OLD)
    assert not engine.switch_to_foreign()['foreign_backup']
    assert engine.config_path.read_bytes() == OLD


@pytest.mark.parametrize('failing', [1, 2])
def test_failed_swap_leaves_both_copies_where_they_were(reported, failing):
    engine, _ = reported
    before = engine.manifest_path.read_bytes()
    move, calls = lsfg.move_entry, []

    def fail(source, *args):
        calls.append(source)
        if len(calls) == failing:
            raise OSError('disk error')
        return move(source, *args)

    with patch.object(lsfg, 'move_entry', side_effect=fail), pytest.raises(OSError, match='disk error'):
        engine.restore_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert stored(engine) == [OLD]
    assert json.loads(engine.manifest_path.read_bytes()) == json.loads(before)
    engine.restore_foreign()
    assert engine.config_path.read_bytes() == OLD
    assert len(list(engine.manifest_path.parent.glob('lsfg-foreign*'))) == 1


def test_backup_without_its_files_is_not_a_successful_return(reported):
    engine, _ = reported
    (engine.manifest_path.parent / 'lsfg-foreign' / CONFIG).unlink()
    assert not engine.status()['foreign_backup']
    with pytest.raises(lsfg.LsfgError, match='lsfg_no_backup'):
        engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert engine.adopt_foreign()['foreign_backup']


def test_copies_outlive_a_lost_manifest(reported):
    engine, _ = reported
    engine.manifest_path.write_text('{')
    engine.adopt_foreign()
    assert stored(engine) == sorted([OLD, NEW])
    engine.switch_to_foreign()
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == OLD


def test_adopting_a_rewritten_config_keeps_panels_own_layer_and_profiles(installed):
    engine, _ = installed
    before = engine.status()
    engine.config_path.write_bytes(NEW)
    engine.adopt_foreign()
    assert engine.repair_config()['installed']
    assert engine.status()['profiles'] == before['profiles']
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert not any((engine.local / name).exists() for name in lsfg.LAYER_FILES)


def test_report_tells_which_files_clash_and_who_wrote_them(reported):
    engine, _ = reported
    report = engine.report()['foreign_files']
    config = report['present'][CONFIG]
    assert config['writer'] == 'decky-lsfg-vk' and config['modified'] > 0
    assert report['backups'] == [{'items': [CONFIG], 'clashing': [CONFIG]}]
    engine.restore_foreign()
    assert engine.exchange == {'action': 'restore', 'state': 'done', 'returned': [CONFIG], 'set_aside': [CONFIG]}


def outside(tmp_path, engine, folder):
    """Swap one of the folders on the way for a link to a place outside its root."""
    away = tmp_path / 'outside'
    folder.rename(away)
    folder.symlink_to(away)
    return away


def tree(root):
    return {path.relative_to(root).as_posix(): os.readlink(path) if path.is_symlink() else path.read_bytes()
            for path in root.rglob('*') if path.is_symlink() or path.is_file()}


@pytest.mark.parametrize('action', ['adopt_foreign', 'restore_foreign'])
@pytest.mark.parametrize('linked', ['.config', '.config/lsfg-vk'])
def test_a_linked_home_folder_is_never_followed(reported, tmp_path, action, linked):
    engine, _ = reported
    away = outside(tmp_path, engine, engine.home / linked)
    before, manifest, copies = tree(away), engine.manifest_path.read_bytes(), stored(engine)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        getattr(engine, action)()
    assert (tree(away), engine.manifest_path.read_bytes(), stored(engine)) == (before, manifest, copies)
    assert engine.exchange['state'] == 'refused'


@pytest.mark.parametrize('linked', ['', '.config', '.config/lsfg-vk'])
@pytest.mark.parametrize('same', [False, True])
def test_a_linked_backup_folder_is_never_followed(reported, tmp_path, linked, same):
    engine, _ = reported
    if same:
        engine.config_path.write_bytes(OLD)
    away = outside(tmp_path, engine, engine.manifest_path.parent / 'lsfg-foreign' / linked)
    before, manifest, current = tree(away), engine.manifest_path.read_bytes(), engine.config_path.read_bytes()
    with pytest.raises(lsfg.LsfgError):
        engine.restore_foreign()
    assert (tree(away), engine.manifest_path.read_bytes(), engine.config_path.read_bytes()) == (before, manifest, current)


def test_a_config_that_is_a_link_moves_as_a_link(reported, tmp_path):
    engine, _ = reported
    target = tmp_path / 'dotfiles.toml'
    target.write_bytes(NEW)
    engine.config_path.unlink()
    engine.config_path.symlink_to(target)
    engine.adopt_foreign()
    assert not os.path.lexists(engine.config_path) and target.read_bytes() == NEW
    engine.switch_to_foreign()
    assert os.readlink(engine.config_path) == str(target) and target.read_bytes() == NEW


@pytest.mark.parametrize('action', ['adopt_foreign', 'restore_foreign'])
def test_a_folder_swapped_after_the_check_is_refused_and_undone(reported, tmp_path, action):
    engine, _ = reported
    # Two files, so the swap lands with one of them already moved.
    layer = engine.local / lsfg.LAYER_FILES[0]
    layer.parent.mkdir(parents=True)
    layer.write_bytes(b'theirs')
    data = engine._manifest()
    if action == 'restore_foreign':
        copy = Path(data['foreign_backup']['dir']) / '.local' / lsfg.LAYER_FILES[0]
        copy.parent.mkdir(parents=True)
        copy.write_bytes(b'older')
        data['foreign_backup']['items'].insert(0, (Path('.local') / lsfg.LAYER_FILES[0]).as_posix())
    engine._save(data)
    manifest, copies, move, moved = engine.manifest_path.read_bytes(), stored(engine), lsfg.move_entry, []

    def swap(*args):
        move(*args)
        moved.append(args)
        if len(moved) == 1:
            moved.append(outside(tmp_path, engine, engine.config_path.parent))

    with patch.object(lsfg, 'move_entry', side_effect=swap), pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        getattr(engine, action)()
    assert tree(moved[1]) == {'conf.toml': NEW}
    assert layer.read_bytes() == b'theirs' and stored(engine) == copies
    assert engine.manifest_path.read_bytes() == manifest
    assert engine.exchange['state'] == 'undone'


def test_a_folder_swapped_during_the_move_cannot_redirect_it(reported, tmp_path):
    engine, _ = reported
    away = tmp_path / 'outside'
    away.mkdir()
    (away / 'conf.toml').write_bytes(b'not ours')
    folder, rename = engine.config_path.parent, os.rename

    def swap(*args, **kwargs):
        rename(folder, tmp_path / 'was-here')
        folder.symlink_to(away)
        return rename(*args, **kwargs)

    with patch.object(lsfg.os, 'rename', side_effect=swap):
        engine.adopt_foreign()
    assert tree(away) == {'conf.toml': b'not ours'}
    assert stored(engine) == sorted([OLD, NEW])


def test_a_file_written_during_the_return_is_not_replaced(reported):
    engine, _ = reported
    engine.config_path.unlink()
    link = os.link

    def appear(*args, **kwargs):
        engine.config_path.write_bytes(NEW)
        return link(*args, **kwargs)

    with patch.object(lsfg.os, 'link', side_effect=appear), pytest.raises(OSError):
        engine.restore_foreign()
    assert engine.config_path.read_bytes() == NEW and stored(engine) == [OLD]


def test_undo_that_fails_keeps_both_places_on_record(reported):
    engine, _ = reported
    move, calls = lsfg.move_entry, []

    def fail(*args):
        calls.append(args)
        if len(calls) > 1:
            raise OSError('disk error')
        return move(*args)

    with patch.object(lsfg, 'move_entry', side_effect=fail), pytest.raises(lsfg.LsfgError, match='lsfg_restore_failed'):
        engine.restore_foreign()
    assert engine.exchange['state'] == 'incomplete'
    assert stored(engine) == sorted([OLD, NEW])
    engine.restore_foreign()
    engine.restore_foreign()
    assert engine.config_path.read_bytes() == NEW and stored(engine) == [OLD]


@pytest.mark.parametrize('record', [
    {'dir': '{outside}', 'items': [CONFIG]},
    {'dir': '{state}/lsfg-foreign/../../outside', 'items': [CONFIG]},
    {'dir': '{state}/lsfg-foreign', 'items': ['../../outside/' + CONFIG, '{outside}/' + CONFIG]},
])
def test_manifest_paths_cannot_leave_their_folders(reported, tmp_path, record):
    engine, _ = reported
    away = tmp_path / 'outside' / CONFIG
    away.parent.mkdir(parents=True)
    away.write_bytes(b'not ours')
    def fill(text):
        return text.format(outside=tmp_path / 'outside', state=engine.manifest_path.parent)

    data = engine._manifest()
    data['foreign_backup'] = {'dir': fill(record['dir']), 'items': [fill(item) for item in record['items']]}
    engine._save(data)
    engine.restore_foreign()
    assert away.read_bytes() == b'not ours'
    assert engine.config_path.read_bytes() == OLD and stored(engine) == [NEW]


def test_a_copy_moves_between_disks_whole_or_not_at_all(reported):
    engine, _ = reported
    crossing = OSError(errno.EXDEV, 'cross-device')
    with patch.object(lsfg.os, 'rename', side_effect=crossing), patch.object(lsfg.os, 'link', side_effect=crossing):
        engine.restore_foreign()
        assert engine.config_path.read_bytes() == OLD and stored(engine) == [NEW]
        with patch.object(shutil, 'copyfileobj', side_effect=OSError('disk full')), pytest.raises(OSError, match='disk full'):
            engine.restore_foreign()
    assert engine.config_path.read_bytes() == OLD and stored(engine) == [NEW]


@pytest.mark.parametrize('swapped_at', ['open', 'unlink'])
def test_a_file_swapped_while_it_crosses_disks_is_not_taken(reported, tmp_path, swapped_at):
    engine, _ = reported
    private = tmp_path / 'private.toml'
    private.write_bytes(b'only root reads this')
    private.chmod(0o600)
    manifest, copy, opened = engine._manifest(), shutil.copyfileobj, os.open

    def swap():
        if private.exists():
            os.replace(private, engine.config_path)

    def swap_before_open(path, flags, *args, **kwargs):
        if path == 'conf.toml' and not flags & os.O_CREAT:
            swap()
        return opened(path, flags, *args, **kwargs)

    def swap_after_copy(*args):
        copy(*args)
        swap()

    crossing = OSError(errno.EXDEV, 'cross-device')
    hook = patch.object(os, 'open', side_effect=swap_before_open) if swapped_at == 'open' else patch.object(shutil, 'copyfileobj', side_effect=swap_after_copy)
    with patch.object(os, 'rename', side_effect=crossing), hook, pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.adopt_foreign()
    assert engine.config_path.read_bytes() == b'only root reads this'
    assert stored(engine) == [OLD]
    assert engine._manifest() == manifest
    assert engine.exchange['state'] == 'undone'
