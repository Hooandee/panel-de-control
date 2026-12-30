import contextlib
import errno
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from test_upscalers_lsfg_update import payload
from upscalers import lsfg, lsfg_shared

FIXTURE = json.loads((Path(__file__).parent / 'fixtures/issue_2002_lsfg.json').read_text())
OLD = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# before Panel\n'
NEW = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# after Panel\n'
CONFIG = '.config/lsfg-vk/conf.toml'


def set_aside(engine):
    """What an earlier Panel did to take over: every file of the other tool to a copy of its own."""
    data = engine._manifest()
    target = engine._new_backup_dir()
    own = {(Path('.local') / name).as_posix() for name in engine._own_layer(data)}
    items = [item for item, path in engine._tracked().items() if os.path.lexists(path) and item not in own
             and not (item == CONFIG and engine._shared_ours())]
    for item in items:
        (target / item).parent.mkdir(parents=True, exist_ok=True)
        (engine.home / item).rename(target / item)
    copy = {'dir': str(target), 'items': items, 'at': time.time()}
    engine._save(engine._with_backups(data, [copy, *engine._backups(data)]))


def older_panel(engine, archive):
    """An earlier Panel's own install, in the shared place."""
    for name in lsfg.LAYER_FILES:
        path = engine.local / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((archive / name).read_bytes())
    engine.shared_config.parent.mkdir(parents=True, exist_ok=True)
    engine.shared_config.write_text(f'{lsfg.MARKER}\nversion = 2\n[global]\n[[profile]]\nname = "pdc-10"\nmodel = "lsfg-3.1"\n')
    engine._save({**engine._manifest(), 'version': 'lsfg-vk-2.1.0', 'profiles': {'10': {'name': 'Game', 'multiplier': 3}},
                  'files': {name: hashlib.sha256((archive / name).read_bytes()).hexdigest() for name in lsfg.LAYER_FILES}})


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
    engine.shared_config.parent.mkdir(parents=True)
    engine.shared_config.write_bytes(NEW)
    return engine, payload(tmp_path / 'layer', b'layer')


def stored(engine):
    return sorted(path.read_bytes() for path in engine.manifest_path.parent.glob('lsfg-foreign*/' + CONFIG))


def test_reported_lock_no_longer_stops_panel_and_every_copy_can_come_back(reported):
    engine, layer = reported
    assert engine.install(layer, 'lsfg-vk-2.1.0')['installed']
    env = engine.set_game('10', 'Game', {'multiplier': 3})['env']
    assert engine.shared_config.read_bytes() == NEW and stored(engine) == [OLD]
    assert engine.restore_foreign()['foreign_backup']
    assert engine.shared_config.read_bytes() == OLD and stored(engine) == [NEW]
    # Giving the other tool its files back takes nothing from Panel's games.
    status = engine.status()
    assert status['installed'] and engine.launch_env('10', status['profiles']['10']) == env
    assert status['saved_profiles'] == FIXTURE['manifest']['saved_profiles']


def test_going_back_over_newer_files_swaps_them_and_never_drops_one(reported):
    engine, _ = reported
    for current, kept in ((OLD, NEW), (NEW, OLD), (OLD, NEW)):
        engine.restore_foreign()
        assert engine.shared_config.read_bytes() == current
        assert stored(engine) == [kept]


def test_going_back_to_an_identical_config_ends_the_backup(reported):
    engine, _ = reported
    engine.shared_config.write_bytes(OLD)
    assert not engine.restore_foreign()['foreign_backup']
    assert engine.shared_config.read_bytes() == OLD


@pytest.mark.parametrize('failing', [1, 2])
def test_failed_swap_leaves_both_copies_where_they_were(reported, failing):
    engine, _ = reported
    before = engine.manifest_path.read_bytes()
    move, calls = lsfg_shared.move_entry, []

    def fail(source, *args):
        calls.append(source)
        if len(calls) == failing:
            raise OSError('disk error')
        return move(source, *args)

    with patch.object(lsfg_shared, 'move_entry', side_effect=fail), pytest.raises(OSError, match='disk error'):
        engine.restore_foreign()
    assert engine.shared_config.read_bytes() == NEW
    assert stored(engine) == [OLD]
    assert json.loads(engine.manifest_path.read_bytes()) == {**json.loads(before), 'private': {}, 'flatpaks': {}}
    engine.restore_foreign()
    assert engine.shared_config.read_bytes() == OLD
    assert len(list(engine.manifest_path.parent.glob('lsfg-foreign*'))) == 1


def test_backup_without_its_files_is_not_a_successful_return(reported):
    engine, _ = reported
    (engine.manifest_path.parent / 'lsfg-foreign' / CONFIG).unlink()
    assert not engine.status()['foreign_backup']
    with pytest.raises(lsfg.LsfgError, match='lsfg_no_backup'):
        engine.restore_foreign()
    assert engine.shared_config.read_bytes() == NEW


def test_copies_outlive_a_lost_manifest(reported):
    engine, _ = reported
    engine.manifest_path.write_text('{')
    set_aside(engine)
    assert stored(engine) == sorted([OLD, NEW])
    engine.restore_foreign()
    engine.restore_foreign()
    assert engine.shared_config.read_bytes() == OLD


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


@pytest.mark.parametrize('linked', ['.config', '.config/lsfg-vk'])
def test_a_linked_home_folder_is_never_followed(reported, tmp_path, linked):
    engine, _ = reported
    away = outside(tmp_path, engine, engine.home / linked)
    before, manifest, copies = tree(away), engine.manifest_path.read_bytes(), stored(engine)
    with pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.restore_foreign()
    assert (tree(away), engine.manifest_path.read_bytes(), stored(engine)) == (before, manifest, copies)
    assert engine.exchange['state'] == 'refused'


@pytest.mark.parametrize('linked', ['', '.config', '.config/lsfg-vk'])
@pytest.mark.parametrize('same', [False, True])
def test_a_linked_backup_folder_is_never_followed(reported, tmp_path, linked, same):
    engine, _ = reported
    if same:
        engine.shared_config.write_bytes(OLD)
    away = outside(tmp_path, engine, engine.manifest_path.parent / 'lsfg-foreign' / linked)
    before, manifest, current = tree(away), engine.manifest_path.read_bytes(), engine.shared_config.read_bytes()
    with pytest.raises(lsfg.LsfgError):
        engine.restore_foreign()
    assert (tree(away), engine.manifest_path.read_bytes(), engine.shared_config.read_bytes()) == (before, manifest, current)


def test_a_config_that_is_a_link_moves_as_a_link(reported, tmp_path):
    engine, _ = reported
    target = tmp_path / 'dotfiles.toml'
    target.write_bytes(NEW)
    engine.shared_config.unlink()
    engine.shared_config.symlink_to(target)
    set_aside(engine)
    assert not os.path.lexists(engine.shared_config) and target.read_bytes() == NEW
    engine.restore_foreign()
    assert os.readlink(engine.shared_config) == str(target) and target.read_bytes() == NEW


def test_a_folder_swapped_after_the_check_is_refused_and_undone(reported, tmp_path):
    engine, _ = reported
    # Two files, so the swap lands with one of them already moved.
    layer = engine.local / lsfg.LAYER_FILES[0]
    layer.parent.mkdir(parents=True)
    layer.write_bytes(b'theirs')
    data = engine._manifest()
    copy = Path(data['foreign_backup']['dir']) / '.local' / lsfg.LAYER_FILES[0]
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b'older')
    data['foreign_backup']['items'].insert(0, (Path('.local') / lsfg.LAYER_FILES[0]).as_posix())
    engine._save(data)
    manifest, copies, move, moved = engine.manifest_path.read_bytes(), stored(engine), lsfg_shared.move_entry, []

    def swap(*args):
        move(*args)
        moved.append(args)
        if len(moved) == 1:
            moved.append(outside(tmp_path, engine, engine.shared_config.parent))

    with patch.object(lsfg_shared, 'move_entry', side_effect=swap), pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.restore_foreign()
    assert tree(moved[1]) == {'conf.toml': NEW}
    assert layer.read_bytes() == b'theirs' and stored(engine) == copies
    assert engine.manifest_path.read_bytes() == manifest
    assert engine.exchange['state'] == 'undone'


def test_a_folder_swapped_during_the_move_cannot_redirect_it(reported, tmp_path):
    engine, _ = reported
    away = tmp_path / 'outside'
    away.mkdir()
    (away / 'conf.toml').write_bytes(b'not ours')
    folder, rename = engine.shared_config.parent, os.rename

    def swap(*args, **kwargs):
        rename(folder, tmp_path / 'was-here')
        folder.symlink_to(away)
        return rename(*args, **kwargs)

    with patch.object(os, 'rename', side_effect=swap):
        with contextlib.suppress(OSError, lsfg.LsfgError):
            engine.restore_foreign()
    assert tree(away) == {'conf.toml': b'not ours'}


def test_a_file_written_during_the_return_is_not_replaced(reported):
    engine, _ = reported
    engine.shared_config.unlink()
    link = os.link

    def appear(*args, **kwargs):
        engine.shared_config.write_bytes(NEW)
        return link(*args, **kwargs)

    with patch.object(os, 'link', side_effect=appear), pytest.raises(OSError):
        engine.restore_foreign()
    assert engine.shared_config.read_bytes() == NEW and stored(engine) == [OLD]


def test_undo_that_fails_keeps_both_places_on_record(reported):
    engine, _ = reported
    move, calls = lsfg_shared.move_entry, []

    def fail(*args):
        calls.append(args)
        if len(calls) > 1:
            raise OSError('disk error')
        return move(*args)

    with patch.object(lsfg_shared, 'move_entry', side_effect=fail), pytest.raises(lsfg.LsfgError, match='lsfg_restore_failed'):
        engine.restore_foreign()
    assert engine.exchange['state'] == 'incomplete'
    assert stored(engine) == sorted([OLD, NEW])
    engine.restore_foreign()
    engine.restore_foreign()
    assert engine.shared_config.read_bytes() == NEW and stored(engine) == [OLD]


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
    assert engine.shared_config.read_bytes() == OLD and stored(engine) == [NEW]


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
        assert engine.shared_config.read_bytes() == OLD and stored(engine) == [NEW]
        with patch.object(shutil, 'copyfileobj', side_effect=OSError('disk full')), pytest.raises(OSError, match='disk full'):
            engine.restore_foreign()
    assert engine.shared_config.read_bytes() == OLD and stored(engine) == [NEW]


@pytest.mark.parametrize('swapped_at', ['open', 'unlink'])
def test_a_file_swapped_while_it_crosses_disks_is_not_taken(reported, tmp_path, swapped_at):
    engine, _ = reported
    private = tmp_path / 'private.toml'
    private.write_bytes(b'only root reads this')
    private.chmod(0o600)
    manifest, copy, opened, move, moving = engine._manifest(), shutil.copyfileobj, os.open, lsfg_shared.move_entry, []

    def moved(*args):
        moving.append(args)
        return move(*args)

    def swap():
        if private.exists() and moving:
            os.replace(private, engine.shared_config)

    def swap_before_open(path, flags, *args, **kwargs):
        if path == 'conf.toml' and not flags & os.O_CREAT:
            swap()
        return opened(path, flags, *args, **kwargs)

    def swap_after_copy(*args):
        copy(*args)
        swap()

    crossing = OSError(errno.EXDEV, 'cross-device')
    hook = patch.object(os, 'open', side_effect=swap_before_open) if swapped_at == 'open' else patch.object(shutil, 'copyfileobj', side_effect=swap_after_copy)
    with patch.object(os, 'rename', side_effect=crossing), hook, patch.object(lsfg_shared, 'move_entry', side_effect=moved), \
            pytest.raises(lsfg.LsfgError, match='lsfg_conflict'):
        engine.restore_foreign()
    assert engine.shared_config.read_bytes() == b'only root reads this'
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
    set_aside(engine)
    write(engine, {CONFIG: NEW})
    set_aside(engine)
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: NEW}
    assert copies(engine) == [{CONFIG: OLD}]
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD}
    assert copies(engine) == [{CONFIG: NEW}]


def test_the_layer_that_completes_a_return_is_the_last_one_set_aside(clean):
    engine, _ = clean
    for content in (b'one', b'two'):
        write(engine, layer(content))
        set_aside(engine)
    write(engine, layer(b'three'))
    engine.restore_foreign()
    assert copies(engine) == [layer(b'one'), layer(b'three')]
    # Its own tool is removed, and the next one only leaves a config.
    for name in LAYER:
        (engine.home / name).unlink()
    write(engine, {CONFIG: NEW})
    set_aside(engine)
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'three'), CONFIG: NEW}
    assert copies(engine) == [layer(b'one')]


def test_layers_of_two_copies_are_never_mixed(clean):
    engine, _ = clean
    write(engine, {**layer(b'full'), CONFIG: OLD})
    set_aside(engine)
    write(engine, {**layer(b'half', LAYER[:1]), CONFIG: NEW})
    set_aside(engine)
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'half', LAYER[:1]), CONFIG: NEW}
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'full'), CONFIG: OLD}
    assert copies(engine) == [{**layer(b'half', LAYER[:1]), CONFIG: NEW}]
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'half', LAYER[:1]), CONFIG: NEW}
    assert copies(engine) == [{**layer(b'full'), CONFIG: OLD}]


@pytest.mark.parametrize('moved', range(1, 5))
def test_a_return_cut_short_is_finished_by_the_next_one(clean, moved):
    engine, _ = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    set_aside(engine)
    move, calls = lsfg_shared.move_entry, []

    class Cut(BaseException):
        pass

    def cut(*args):
        if len(calls) == moved:
            raise Cut
        calls.append(args)
        move(*args)

    with patch.object(lsfg_shared, 'move_entry', side_effect=cut), pytest.raises(Cut):
        engine.restore_foreign()
    engine.restore_foreign()
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD}
    assert copies(engine) == []


def test_reading_the_status_hashes_each_layer_file_once(clean):
    engine, panel = clean
    engine.install(panel, 'lsfg-vk-2.1.0')
    engine.status()
    with patch.object(lsfg_shared, 'sha256', side_effect=AssertionError('hashed again')):
        assert engine.status()['installed']
    path = engine.local / lsfg.INSTALLED[lsfg.LAYER_FILES[0]]
    info = path.stat()
    path.write_bytes(path.read_bytes()[::-1])
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000))
    assert not engine.status()['installed']


def _failing(at, error):
    move, calls = lsfg_shared.move_entry, []

    def fail(*args):
        calls.append(args)
        if len(calls) == at:
            raise error
        return move(*args)

    return patch.object(lsfg_shared, 'move_entry', side_effect=fail)


@pytest.mark.parametrize('failing', range(1, 6))
def test_a_failed_return_leaves_panels_install_working(clean, failing):
    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    set_aside(engine)
    older_panel(engine, panel)
    backups = copies(engine)
    with _failing(failing, OSError('disk full')), pytest.raises(OSError, match='disk full'):
        engine.restore_foreign()
    assert engine.exchange['state'] == 'undone'
    status = engine.status()
    assert at_home(engine) == {} and copies(engine) == backups
    assert status['installed'] and '10' in status['profiles']
    assert '10' in engine.restore_foreign()['profiles']
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD} and copies(engine) == []


@pytest.mark.parametrize('cut', range(1, 6))
def test_a_switch_cut_short_is_finished_by_the_next_one(clean, cut):
    class Cut(BaseException):
        pass

    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    set_aside(engine)
    older_panel(engine, panel)
    with _failing(cut, Cut()), pytest.raises(Cut):
        engine.restore_foreign()
    assert '10' in engine.restore_foreign()['profiles']
    assert at_home(engine) == {**layer(b'theirs'), CONFIG: OLD} and copies(engine) == []


def test_giving_files_back_keeps_the_games_the_user_added_to_panels_config(clean):
    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    set_aside(engine)
    older_panel(engine, panel)
    mine = b'[[profile]]\nname = "mine"\nmultiplier = 3\n'
    engine.shared_config.write_bytes(engine.shared_config.read_bytes() + mine)
    engine.restore_foreign()
    assert at_home(engine)[CONFIG] == OLD
    assert any(mine in path.read_bytes() for path in engine.manifest_path.parent.glob('lsfg-foreign*/' + CONFIG))


def test_the_shared_layer_stays_while_the_private_one_cannot_be_written(clean):
    engine, panel = clean
    write(engine, {**layer(b'theirs'), CONFIG: OLD})
    set_aside(engine)
    older_panel(engine, panel)
    before = at_home(engine)
    with patch.object(engine, '_sync'), pytest.raises(lsfg.LsfgError, match='lsfg_restore_failed'):
        engine.restore_foreign()
    assert at_home(engine) == before
