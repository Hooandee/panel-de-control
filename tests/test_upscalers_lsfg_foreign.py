import contextlib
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


@contextlib.contextmanager
def between_disks():
    """Links and renames fail between two folders, as they do when the state and the home are on different disks."""
    rename, link = os.rename, os.link

    def crossing(call):
        def checked(source, target, *, src_dir_fd=None, dst_dir_fd=None, **kwargs):
            if src_dir_fd != dst_dir_fd:
                raise OSError(errno.EXDEV, 'cross-device')
            return call(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd, **kwargs)
        return checked

    with patch.object(os, 'rename', side_effect=crossing(rename)), patch.object(os, 'link', side_effect=crossing(link)):
        yield


def test_a_copy_moves_between_disks_whole_or_not_at_all(reported):
    engine, _ = reported
    with between_disks():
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


LAYER = [(Path('.local') / name).as_posix() for name in lsfg.LAYER_FILES]


@pytest.fixture
def clean(tmp_path):
    engine = lsfg.Lsfg(str(tmp_path / 'home'), tmp_path / 'state', arm=False)
    engine.home.mkdir()
    return engine, payload(tmp_path / 'layer', b'panel')


def write(engine, files):
    for item, content in files.items():
        path = engine.home / item
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def layer(content, names=LAYER):
    return {name: content for name in names}


def at_home(engine):
    return {item: (engine.home / item).read_bytes() for item in engine._tracked() if (engine.home / item).exists()}


def copies(engine):
    root = engine.manifest_path.parent
    return [{item: (Path(row['dir']) / item).read_bytes() for item in row['items']}
            for row in engine._backups(engine._manifest()) if (root / Path(row['dir']).name).is_dir()]


def test_going_back_completes_a_newer_config_with_the_layer_it_needs(clean):
    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    engine.adopt_foreign()
    engine.install(panel, 'lsfg-vk-2.1.0')
    write(engine, {CONFIG: NEW})
    engine.adopt_foreign()
    engine.switch_to_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: NEW}
    assert copies(engine) == [{CONFIG: OLD}]
    engine.switch_to_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD}
    assert copies(engine) == [{CONFIG: NEW}]


def test_the_layer_that_completes_a_return_is_the_last_one_set_aside(clean):
    engine, _ = clean
    for content in (b'one', b'two'):
        write(engine, layer(content))
        engine.adopt_foreign()
    write(engine, layer(b'three'))
    engine.restore_foreign()
    assert copies(engine) == [layer(b'one'), layer(b'three')]
    # Its own tool is removed, and the next one only leaves a config.
    for name in LAYER:
        (engine.home / name).unlink()
    write(engine, {CONFIG: NEW})
    engine.adopt_foreign()
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'three'), CONFIG: NEW}
    assert copies(engine) == [layer(b'one')]


def test_layers_of_two_copies_are_never_mixed(clean):
    engine, _ = clean
    write(engine, {**layer(b'full'), CONFIG: OLD})
    engine.adopt_foreign()
    write(engine, {**layer(b'half', LAYER[:1]), CONFIG: NEW})
    engine.adopt_foreign()
    engine.switch_to_foreign()
    assert at_home(engine) == {**layer(b'half', LAYER[:1]), CONFIG: NEW}
    engine.switch_to_foreign()
    assert at_home(engine) == {**layer(b'full'), CONFIG: OLD}
    assert copies(engine) == [{**layer(b'half', LAYER[:1]), CONFIG: NEW}]
    engine.switch_to_foreign()
    assert at_home(engine) == {**layer(b'half', LAYER[:1]), CONFIG: NEW}
    assert copies(engine) == [{**layer(b'full'), CONFIG: OLD}]


@pytest.mark.parametrize('moved', range(1, 5))
def test_a_return_cut_short_is_finished_by_the_next_one(clean, moved):
    engine, _ = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    engine.adopt_foreign()
    move, calls = lsfg.move_entry, []

    class Cut(BaseException):
        pass

    def cut(*args):
        if len(calls) == moved:
            raise Cut
        calls.append(args)
        move(*args)

    with patch.object(lsfg, 'move_entry', side_effect=cut), pytest.raises(Cut):
        engine.restore_foreign()
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD}
    assert copies(engine) == []


@pytest.mark.parametrize('names', [LAYER, LAYER[:1], LAYER[1:2], LAYER[3:]])
@pytest.mark.parametrize('installed_before', [True, False])
def test_a_layer_another_tool_wrote_can_be_adopted_and_given_back(clean, names, installed_before):
    engine, panel = clean
    if installed_before:
        engine.install(panel, 'lsfg-vk-2.1.0')
        engine.set_game('10', 'Game', {'multiplier': 3})
        assert not engine.status()['foreign']
    write(engine, layer(b'theirs', names))
    assert engine.status()['foreign']
    adopted = engine.adopt_foreign()
    assert not adopted['foreign'] and not adopted['installed']
    ready = engine.install(panel, 'lsfg-vk-2.1.0')
    assert ready['installed'] and not ready['foreign']
    assert list(ready['profiles']) == (['10'] if installed_before else [])
    engine.switch_to_foreign()
    assert at_home(engine) == layer(b'theirs', names)


def test_a_layer_rewritten_after_a_partial_adoption_is_not_a_dead_end(clean):
    engine, panel = clean
    engine.install(panel, 'lsfg-vk-2.1.0')
    write(engine, {LAYER[0]: b'theirs', CONFIG: OLD})
    engine.adopt_foreign()
    write(engine, {LAYER[0]: b'again'})
    assert engine.status()['foreign']
    engine.adopt_foreign()
    assert engine.install(panel, 'lsfg-vk-2.1.0')['installed']
    assert copies(engine) == [{LAYER[0]: b'again'}, {LAYER[0]: b'theirs', CONFIG: OLD}]


def test_removing_panel_leaves_the_other_layer_but_not_panels_config(clean):
    engine, panel = clean
    engine.install(panel, 'lsfg-vk-2.1.0')
    write(engine, {LAYER[0]: b'theirs'})
    engine.uninstall()
    assert at_home(engine) == {LAYER[0]: b'theirs'}


def test_an_unrecorded_layer_equal_to_the_official_one_is_still_accepted(clean):
    engine, panel = clean
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.manifest_path.unlink()
    result = engine.install(panel, 'lsfg-vk-2.1.0')
    assert result['installed'] and not result['foreign']
    assert set(engine.installation['files'].values()) == {'matches_archive'}


def test_reading_the_status_hashes_each_layer_file_once(clean):
    engine, panel = clean
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.status()
    with patch.object(lsfg, 'sha256', side_effect=AssertionError('hashed again')):
        assert not engine.status()['foreign']
    path = engine.home / LAYER[0]
    info = path.stat()
    path.write_bytes(path.read_bytes()[::-1])
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000))
    assert engine.status()['foreign']


def test_adopting_the_same_files_again_keeps_one_copy(clean):
    engine, _ = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    engine.adopt_foreign()
    for content in (NEW, OLD, NEW, NEW, OLD):
        write(engine, {CONFIG: content})
        engine.adopt_foreign()
    assert copies(engine) == [{CONFIG: OLD}, {CONFIG: NEW}, {**layer(b'theirs'), CONFIG: OLD}]
    assert len(list(engine.manifest_path.parent.glob('lsfg-foreign*'))) == 3


def test_a_cut_between_disks_leaves_no_half_file_with_its_final_name(clean):
    engine, _ = clean
    write(engine, {CONFIG: OLD})
    unlink = os.unlink

    class Cut(BaseException):
        pass

    def half(reader, writer):
        writer.write(reader.read(4))
        writer.flush()
        cleanup.start()
        raise Cut

    # Nothing is cleaned up after a power cut either.
    cleanup = patch.object(os, 'unlink', side_effect=Cut)
    with between_disks(), patch.object(shutil, 'copyfileobj', side_effect=half), pytest.raises(Cut):
        engine.adopt_foreign()
    cleanup.stop()
    assert os.unlink is unlink
    assert not engine.status()['foreign_backup'] and at_home(engine) == {CONFIG: OLD}
    with between_disks():
        engine.adopt_foreign()
        assert copies(engine) == [{CONFIG: OLD}]
        engine.restore_foreign()
    assert at_home(engine) == {CONFIG: OLD}
    assert not list(engine.manifest_path.parent.glob('lsfg-foreign*'))


def test_nothing_is_uninstalled_when_the_copy_cannot_come_back(clean, tmp_path):
    engine, panel = clean
    write(engine, {CONFIG: OLD})
    engine.adopt_foreign()
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.set_game('10', 'Game', {'multiplier': 3})
    outside(tmp_path, engine, engine.manifest_path.parent / 'lsfg-foreign' / '.config')
    # Still listed: a folder on the way back is what fails.
    with patch.object(lsfg, 'exists', side_effect=lambda path, root: os.path.lexists(path)):
        before, manifest = at_home(engine), engine.manifest_path.read_bytes()
        with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
            engine.switch_to_foreign()
    assert at_home(engine) == before and engine.manifest_path.read_bytes() == manifest
    assert engine.exchange['state'] == 'refused' and engine.status()['installed']


def _failing(at, error):
    move, calls = lsfg.move_entry, []

    def fail(*args):
        calls.append(args)
        if len(calls) == at:
            raise error
        return move(*args)

    return patch.object(lsfg, 'move_entry', side_effect=fail)


# Panel's four layer files and its config go out, then the other tool's five come in.
@pytest.mark.parametrize('failing', range(1, 11))
def test_a_failed_return_leaves_panels_install_working(clean, failing):
    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    engine.adopt_foreign()
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.set_game('10', 'Game', {'multiplier': 3})
    before, status, backups = at_home(engine), engine.status(), copies(engine)
    with _failing(failing, OSError('disk full')), pytest.raises(OSError, match='disk full'):
        engine.switch_to_foreign()
    assert engine.exchange['state'] == 'undone'
    assert at_home(engine) == before and engine.status() == status and copies(engine) == backups
    assert status['installed'] and '10' in status['profiles']
    assert engine.switch_to_foreign()['cleared'] == ['10']
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD} and copies(engine) == []
    assert not list(engine.manifest_path.parent.glob('lsfg-panel*'))


@pytest.mark.parametrize('cut', range(1, 11))
def test_a_switch_cut_short_is_finished_by_the_next_one(clean, cut):
    class Cut(BaseException):
        pass

    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    engine.adopt_foreign()
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.set_game('10', 'Game', {'multiplier': 3})
    with _failing(cut, Cut()), pytest.raises(Cut):
        engine.switch_to_foreign()
    assert engine.switch_to_foreign()['cleared'] == ['10']
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD} and copies(engine) == []
    assert not list(engine.manifest_path.parent.glob('lsfg-panel*'))


def test_panels_own_config_is_never_kept_as_another_tools(clean):
    engine, panel = clean
    write(engine, {CONFIG: OLD})
    engine.adopt_foreign()
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.manifest_path.write_text('{')
    engine.switch_to_foreign()
    assert at_home(engine)[CONFIG] == OLD and copies(engine) == []

    engine.config_path.write_bytes(lsfg.MARKER.encode() + b'\nversion = 2\n')
    engine.adopt_foreign()
    assert engine.config_path.exists()
    assert [set(row) for row in copies(engine)] == [set(LAYER)]
