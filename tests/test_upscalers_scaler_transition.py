import copy
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from test_upscalers import APPID, _service, _write, dll_catalog, fake_catalog, proc, steam
from upscalers import games, launchers
from upscalers.scaler_transition import TransitionError
from upscalers.service import UpscalerError


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_checkpoint_restores_exact_managed_files_ini_and_state(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    install = service.state['games'][APPID]['install']
    target = Path(install['target'])
    _write(target / 'OptiScaler.ini', '[Custom]\nPrecise=0.375\n')
    install['edited'] = {'Custom.Precise': '0.375'}
    install['image_overrides'] = {'Sharpening.Sharpness': '0.375'}
    service.state['games'][APPID]['install']['args'] = ['-dx11']
    service.record_added_args(APPID, ['-dx11'], ['dxgi=n,b'], [])
    before = files(steam[1])
    entry = copy.deepcopy(service.state['games'][APPID])
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    result = service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert result['overrides'] == ['dxgi=n,b']
    assert files(steam[1]) == before
    assert service.state['games'][APPID] == entry
    assert service.begin_scaler_transition(APPID)['recovery'] is True
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.scaler_transitions.pending(APPID) is None


def test_new_dll_install_rollback_restores_original_bytes_and_cleanup(steam, dll_catalog, proc):
    service = _service(steam, dll_catalog, proc)
    before = files(steam[1])
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'dll-test'})
    service.state['games'][APPID]['install']['added_args'] = ['-test']
    result = service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert result['removed_args'] == ['-test']
    assert result['overrides'] == []
    assert files(steam[1]) == before
    service.finish_scaler_transition(APPID, checkpoint['token'], False)



def test_detached_ge_job_keeps_the_checkpoint_and_previous_receipt_until_rollback(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    before = files(steam[1])
    receipt = {'version': 1, 'env': [{'name': 'PROTON_FSR4_UPGRADE', 'before': '1', 'applied': '0'}],
               'wrappers': {'before': [], 'applied': [], 'added': []}}
    service.set_launch_receipt(APPID, 'upscaler', receipt)
    identity = {'live_appid': int(APPID), 'non_steam': False}
    checkpoint = service.begin_scaler_transition(APPID, identity)
    job = service.begin('install', APPID)
    service.run(service.install, APPID, {'build': 'fsr-test', 'quality': 'performance'})
    assert service.job()['id'] == job
    assert service.job()['state'] == 'done'
    assert service.job()['ge_transition'] == identity
    with pytest.raises(UpscalerError, match='transition_pending'):
        service.begin('install', APPID)
    pending = service.begin_scaler_transition(APPID)
    assert pending['recovery']
    assert pending['token'] == checkpoint['token']
    assert pending['launch_receipt'] == receipt
    service.finish_scaler_transition(APPID, pending['token'], True)
    assert files(steam[1]) == before
    assert service.job()['ge_transition'] == identity
    service.finish_scaler_transition(APPID, pending['token'], False)
    assert 'ge_transition' not in service.job()
    assert service.scaler_transitions.pending(APPID) is None


def test_commit_keeps_new_install(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    after = files(steam[1])
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert files(steam[1]) == after
    assert service.state['games'][APPID]['install']['build'] == 'fsr-test'


def test_pending_checkpoint_survives_service_restart(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    before = files(steam[1])
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    restarted = _service(steam, fake_catalog, proc)
    recovery = restarted.begin_scaler_transition(APPID)
    assert recovery['recovery'] is True
    assert recovery['token'] == checkpoint['token']
    restarted.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(steam[1]) == before


def test_rollback_over_an_external_change_keeps_it_and_releases_the_game(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    _write(target / 'dxgi.dll', b'external replacement')
    assert service.finish_scaler_transition(APPID, checkpoint['token'], True) is None
    assert (target / 'dxgi.dll').read_bytes() == b'external replacement'
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert not service.scaler_transitions.pending(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    # The upscaler that stays needs its own launch options: the page must not put the earlier ones back.
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    _write(target / 'dxgi.dll', b'updated again')
    assert service.finish_scaler_transition(APPID, checkpoint['token'], True) == {'kept_current': True}
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.state['games'][APPID]['install']


def test_changed_owned_binary_rejected_before_an_automatic_correction(steam, fake_catalog, proc):
    # Nobody asked for an automatic change, so a file that is not Panel's any more stops it.
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    entry = service.state['games'][APPID]
    target = Path(entry['install']['target'])
    _write(target / 'dxgi.dll', b'not ours')
    with pytest.raises(TransitionError, match='transition_conflict'):
        service.scaler_transitions.begin(APPID, steam[1], entry, None, target, automatic={'kind': 'correction', 'token': 'x'})
    assert (target / 'dxgi.dll').read_bytes() == b'not ours'


@pytest.mark.parametrize('name', ['../../outside.dll', '/tmp/outside.dll'])
def test_manifest_path_traversal_rejected(steam, fake_catalog, proc, name):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    path = target / games.MANIFEST_DIR / 'manifest.json'
    data = json.loads(path.read_text())
    data['files'][name] = None
    path.write_text(json.dumps(data))
    with pytest.raises(UpscalerError, match='transition_(unsafe_path|conflict)'):
        service.begin_scaler_transition(APPID)


def test_helixsr_of_its_own_manager_and_running_games_rejected(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    target = steam[1] / 'bin/x64_dx12'
    _write(target / 'helixsr-install.json', b'{}')
    with pytest.raises(UpscalerError, match='foreign'):
        service.begin_scaler_transition(APPID)
    (target / 'helixsr-install.json').unlink()
    monkeypatch.setattr(games, 'running_under', lambda *args: True)
    with pytest.raises(UpscalerError, match='running'):
        service.begin_scaler_transition(APPID)


def test_new_optiscaler_rollback_preserves_unrelated_files(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    before = files(steam[1])
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test'})
    service.state['games'][APPID]['install']['args'] = ['-dx11']
    service.record_added_args(APPID, ['-dx11'], ['dxgi=n,b'], [])
    external = _write(steam[1] / 'unrelated-user-file', b'keep')
    result = service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert result['removed_overrides'] == ['dxgi=n,b']
    assert result['removed_args'] == ['-dx11']
    assert files(steam[1]) == {**before, 'unrelated-user-file': b'keep'}
    assert external.read_bytes() == b'keep'
    assert service.finish_scaler_transition(APPID, checkpoint['token'], True) == result
    service.finish_scaler_transition(APPID, checkpoint['token'], False)


def test_symlink_added_after_removal_is_not_followed(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    external = _write(tmp_path / 'external', b'keep')
    (target / 'dxgi.dll').symlink_to(external)
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert external.read_bytes() == b'keep'
    assert (target / 'dxgi.dll').is_symlink()
    assert service.scaler_transitions.pending(APPID) is None


def test_partial_restore_failure_keeps_recoverable_checkpoint(steam, fake_catalog, proc, monkeypatch):
    from upscalers import scaler_transition
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    before = files(steam[1])
    checkpoint = service.begin_scaler_transition(APPID)
    service.uninstall(APPID)
    replace = scaler_transition.os.replace
    failed = False
    def fail_once(source, target):
        nonlocal failed
        if '.pdc-restore-' in str(source) and str(target).endswith('OptiScaler.ini') and not failed:
            failed = True
            raise OSError('disk failure')
        return replace(source, target)
    monkeypatch.setattr(scaler_transition.os, 'replace', fail_once)
    with pytest.raises(UpscalerError, match='transition_conflict'):
        service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert service.scaler_transitions.pending(APPID)
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(steam[1]) == before
    service.finish_scaler_transition(APPID, checkpoint['token'], False)


@pytest.mark.parametrize('undo', (True, False))
def test_fsr4_through_proton_gives_way_and_comes_back(steam, fake_catalog, proc, undo):
    service = _service(steam, fake_catalog, proc)
    before = files(steam[1])
    entry = service._game_state(APPID)
    entry['install'] = {'build': 'proton-fsr4', 'engine': 'proton', 'env': 'PROTON_FSR4_UPGRADE', 'proxy': None,
                        'target': str(steam[1]), 'args': [], 'added_args': [], 'native_dlls': [], 'installed_at': 1.0}
    prior = copy.deepcopy(entry['install'])
    checkpoint = service.begin_scaler_transition(APPID)
    assert checkpoint['restore'] == {'overrides': [], 'args': [], 'env': {'PROTON_FSR4_UPGRADE': '1'}}
    service.uninstall(APPID)
    result = service.finish_scaler_transition(APPID, checkpoint['token'], undo)
    if undo:
        assert result['env'] == {'PROTON_FSR4_UPGRADE': '1'}
        service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.state['games'][APPID]['install'] == (prior if undo else None)
    assert files(steam[1]) == before
    assert service.scaler_transitions.pending(APPID) is None


@pytest.mark.parametrize('missing', (False, True))
def test_a_change_in_another_launchers_game_goes_back_whole(steam, fake_catalog, proc, monkeypatch, missing):
    service = _service(steam, fake_catalog, proc)
    installed = replace(service._find(APPID), launcher=('heroic', 'Quail', 'legendary'))
    monkeypatch.setattr(service, '_find', lambda _appid: installed)
    overrides, gone = set(), []

    def write(_game, dlls, remove=False, before=None):
        overrides.difference_update(dlls) if remove else overrides.update(dlls)
        return {}
    monkeypatch.setattr(launchers, 'find', lambda *_args: None if gone else object())
    monkeypatch.setattr(launchers, 'plan_overrides', lambda *_args: ('', {}))
    monkeypatch.setattr(launchers, 'set_overrides', write)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    assert overrides
    before, applied = files(steam[1]), set(overrides)
    checkpoint = service.begin_scaler_transition(APPID)
    assert checkpoint['restore'] is None
    service.uninstall(APPID)
    assert not overrides
    gone[:] = [True] * missing
    # Steam's launch options were never used here: the page has nothing to put back in them.
    assert service.finish_scaler_transition(APPID, checkpoint['token'], True) is None
    assert files(steam[1]) == before
    assert overrides == (set() if missing else applied)
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.scaler_transitions.pending(APPID) is None


def test_recovery_preserves_original_mako_profile_and_waits_for_job(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    profile = {'enabled': True, 'scaling_enabled': True, 'multiplier': 3, 'scaling_sharpness': 0.35}
    monkeypatch.setattr(service, 'mako_status', lambda appid: {'profiles': {appid: profile}})
    checkpoint = service.begin_scaler_transition(APPID)
    profile['enabled'] = False
    service._job = {'state': 'running'}
    with pytest.raises(UpscalerError, match='busy'):
        service.begin_scaler_transition(APPID)
    with pytest.raises(UpscalerError, match='busy'):
        service.finish_scaler_transition(APPID, checkpoint['token'], True)
    restarted = _service(steam, fake_catalog, proc)
    recovery = restarted.begin_scaler_transition(APPID)
    assert recovery['previous_mako']['enabled'] is True
    assert recovery['previous_mako']['multiplier'] == 3
    assert recovery['recovery'] is True


def test_status_exposes_pending_recovery_after_restart(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    checkpoint = service.begin_scaler_transition(APPID)
    restarted = _service(steam, fake_catalog, proc)
    assert restarted.mako_status(APPID)['scaler_transition_pending'] is True
    restarted.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert restarted.mako_status(APPID)['scaler_transition_pending'] is True
    restarted.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert restarted.mako_status(APPID)['scaler_transition_pending'] is False


def test_rollback_survives_a_cut_after_replacing_and_another_after_unlinking(steam, fake_catalog, proc, monkeypatch):
    from upscalers import scaler_transition

    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test', 'proxy': 'winmm.dll', 'quality': 'balanced'})
    service.record_added_args(APPID, [], ['winmm=n,b'])
    target = steam[1] / 'bin/x64_dx12'
    before = files(steam[1])
    entry = copy.deepcopy(service.state['games'][APPID])
    checkpoint = service.begin_scaler_transition(APPID, {'live_appid': int(APPID), 'non_steam': False})
    token = checkpoint['token']
    service.install(APPID, {'build': 'fsr-test', 'quality': 'performance'})
    _write(steam[1] / 'unrelated-user-file', b'keep')

    class Interrupted(BaseException):
        pass

    replace = scaler_transition.os.replace
    unlink = Path.unlink

    def stop_after_replace(source, destination):
        replace(source, destination)
        if Path(destination) == target / 'winmm.dll':
            raise Interrupted()

    def stop_after_unlink(path, *args, **kwargs):
        unlink(path, *args, **kwargs)
        if path == target / 'dxgi.dll':
            raise Interrupted()

    with monkeypatch.context() as first_cut:
        first_cut.setattr(scaler_transition.os, 'replace', stop_after_replace)
        with pytest.raises(Interrupted):
            service.finish_scaler_transition(APPID, token, True)
    assert (target / 'winmm.dll').read_bytes() == b'injector'

    restarted = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match='transition_pending'):
        restarted.finish_scaler_transition(APPID, token, False)
    with monkeypatch.context() as second_cut:
        second_cut.setattr(Path, 'unlink', stop_after_unlink)
        with pytest.raises(Interrupted):
            restarted.finish_scaler_transition(APPID, token, True)
    assert not (target / 'dxgi.dll').exists()

    restarted = _service(steam, fake_catalog, proc)
    result = restarted.finish_scaler_transition(APPID, token, True)
    assert result['overrides'] == ['winmm=n,b']
    assert files(steam[1]) == {**before, 'unrelated-user-file': b'keep'}
    assert restarted.state['games'][APPID] == entry
    assert restarted.finish_scaler_transition(APPID, token, True) == result
    assert files(steam[1]) == {**before, 'unrelated-user-file': b'keep'}
    restarted.finish_scaler_transition(APPID, token, False)
    assert restarted.scaler_transitions.pending(APPID) is None


def test_pending_restore_never_replaces_external_bytes_at_that_path(steam, fake_catalog, proc, monkeypatch):
    from upscalers import scaler_transition

    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test', 'proxy': 'winmm.dll'})
    target = steam[1] / 'bin/x64_dx12'
    checkpoint = service.begin_scaler_transition(APPID, {'live_appid': int(APPID), 'non_steam': False})
    token = checkpoint['token']
    service.install(APPID, {'build': 'fsr-test'})
    replace = scaler_transition.os.replace

    class Interrupted(BaseException):
        pass

    def stop_after_replace(source, destination):
        replace(source, destination)
        if Path(destination) == target / 'winmm.dll':
            raise Interrupted()

    with monkeypatch.context() as cut:
        cut.setattr(scaler_transition.os, 'replace', stop_after_replace)
        with pytest.raises(Interrupted):
            service.finish_scaler_transition(APPID, token, True)
    external = _write(target / 'winmm.dll', b'external update')

    restarted = _service(steam, fake_catalog, proc)
    restarted.finish_scaler_transition(APPID, token, True)
    restarted.finish_scaler_transition(APPID, token, False)
    assert external.read_bytes() == b'external update'
    assert restarted.state['games'][APPID]['install']['proxy'] == 'winmm.dll'
    assert restarted.scaler_transitions.pending(APPID) is None


GE = {'live_appid': int(APPID), 'non_steam': False}


@pytest.mark.parametrize('ge', [None, GE])
def test_failed_download_after_a_removal_that_kept_files_rolls_back(steam, fake_catalog, proc, monkeypatch, ge):
    # From a report: the removal kept files another tool had replaced, then the next install's download failed.
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    _write(target / 'dxgi.dll', b'other tool')
    assert service.uninstall(APPID)['kept'] == ['dxgi.dll']
    before = files(steam[1])
    checkpoint = service.begin_scaler_transition(APPID, ge)

    def no_network(*args, **kwargs):
        raise UpscalerError('download_failed')
    with monkeypatch.context() as offline:
        offline.setattr(service, '_fetch_assets', no_network)
        with pytest.raises(UpscalerError, match='download_failed'):
            service.install(APPID, {'build': 'fsr-test'})
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(steam[1]) == before
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.scaler_transitions.pending(APPID) is None
    service.install(APPID, {'build': 'fsr-test'})
    assert service.state['games'][APPID]['install']['build'] == 'fsr-test'


def test_ge_protected_rollback_over_an_external_change_does_not_lock_the_game(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    checkpoint = service.begin_scaler_transition(APPID, GE)
    service.uninstall(APPID)
    _write(target / 'dxgi.dll', b'external replacement')
    assert service.finish_scaler_transition(APPID, checkpoint['token'], True) is None
    # The page restarted before the launch options went back: the next change picks it up and can still close it.
    recovery = _service(steam, fake_catalog, proc).begin_scaler_transition(APPID)
    assert recovery['recovery'] and recovery['ge_transition'] == GE
    assert service.finish_scaler_transition(APPID, recovery['token'], True) is None
    service.finish_scaler_transition(APPID, recovery['token'], False)
    assert service.scaler_transitions.pending(APPID) is None
    assert (target / 'dxgi.dll').read_bytes() == b'external replacement'


@pytest.mark.parametrize('change', [b'other OptiScaler', None])
def test_a_file_replaced_by_another_tool_does_not_block_a_manual_change(steam, fake_catalog, proc, change):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    if change is None:
        (target / 'dxgi.dll').unlink()
    else:
        _write(target / 'dxgi.dll', change)
    before = files(steam[1])
    entry = copy.deepcopy(service.state['games'][APPID])

    checkpoint = service.begin_scaler_transition(APPID, GE)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'performance'})
    service.finish_scaler_transition(APPID, checkpoint['token'], True)
    assert files(steam[1]) == before
    assert service.state['games'][APPID] == entry
    service.finish_scaler_transition(APPID, checkpoint['token'], False)

    checkpoint = service.begin_scaler_transition(APPID, GE)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'performance'})
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.game(APPID)['install']['status'] != 'broken'
    assert (target / 'dxgi.dll').read_bytes() != change
    # What the other tool left is the user's: removing Panel's puts it back.
    service.uninstall(APPID)
    assert ((target / 'dxgi.dll').read_bytes() if (target / 'dxgi.dll').exists() else None) == change


def test_a_restore_cut_halfway_over_an_external_change_can_still_be_closed(steam, fake_catalog, proc, monkeypatch):
    from upscalers import scaler_transition

    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test', 'proxy': 'winmm.dll'})
    target = Path(service.state['games'][APPID]['install']['target'])
    token = service.begin_scaler_transition(APPID)['token']
    service.install(APPID, {'build': 'fsr-test'})
    replace = scaler_transition.os.replace

    class Interrupted(BaseException):
        pass

    def stop_after_replace(source, destination):
        replace(source, destination)
        if Path(destination) == target / 'winmm.dll':
            raise Interrupted()

    with monkeypatch.context() as cut:
        cut.setattr(scaler_transition.os, 'replace', stop_after_replace)
        with pytest.raises(Interrupted):
            service.finish_scaler_transition(APPID, token, True)
    external = _write(target / 'winmm.dll', b'external update')
    service.finish_scaler_transition(APPID, token, True)
    service.finish_scaler_transition(APPID, token, False)
    assert service.scaler_transitions.pending(APPID) is None
    assert external.read_bytes() == b'external update'


@pytest.mark.parametrize('proxy', ['dxgi.dll', 'winmm.dll'])
def test_another_tools_optiscaler_is_set_aside_with_its_settings(steam, fake_catalog, proc, proxy):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    (target / 'dxgi.dll').unlink()
    theirs = {proxy: b'MZ OptiScaler of another tool', 'OptiScaler.ini': b'[Upscalers]\nDx12Upscaler=xess\n'}
    for name, content in theirs.items():
        _write(target / name, content)
    token = service.begin_scaler_transition(APPID)['token']
    kept = service.uninstall(APPID)['kept']
    # Either way the page knows there is something to set aside.
    assert kept or service.game(APPID)['analysis']['foreign']
    assert set(service.adopt_foreign(APPID)['moved']) >= set(theirs)
    service.finish_scaler_transition(APPID, token, False)
    assert not any((target / name).exists() for name in theirs)
    service.restore_foreign(APPID)
    assert {name: (target / name).read_bytes() for name in theirs} == theirs


def test_every_optiscaler_set_aside_can_be_put_back(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    service.uninstall(APPID)
    for content in (b'MZ OptiScaler first', b'MZ OptiScaler second'):
        _write(target / 'dxgi.dll', content)
        service.adopt_foreign(APPID)
    for content in (b'MZ OptiScaler second', b'MZ OptiScaler first'):
        service.restore_foreign(APPID)
        assert (target / 'dxgi.dll').read_bytes() == content
        (target / 'dxgi.dll').unlink()
    assert service.game(APPID)['foreign_backup'] is None


def test_a_removal_that_could_not_put_the_games_file_back_says_so(steam, dll_catalog, proc, monkeypatch):
    from upscalers import service as module

    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {'build': 'dll-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    replace = module.os.replace

    def disk_error(source, destination):
        if '/backup/' in str(source):
            raise OSError('I/O error')
        replace(source, destination)

    with monkeypatch.context() as broken:
        broken.setattr(module.os, 'replace', disk_error)
        result = service.uninstall(APPID)
    assert result['failed'] and set(result['failed']) <= set(result['kept'])
    assert not (target / result['failed'][0]).exists()


def test_a_read_only_disk_is_reported_even_when_nothing_can_be_noted_there(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as module

    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    unlink, save = Path.unlink, module.atomic_json_save

    def read_only(path, *args, **kwargs):
        if path == target / 'dxgi.dll':
            raise OSError('read-only')
        unlink(path, *args, **kwargs)

    def cannot_save(path, *args, **kwargs):
        if str(target) in str(path):
            raise OSError('read-only')
        return save(path, *args, **kwargs)

    with monkeypatch.context() as broken:
        broken.setattr(Path, 'unlink', read_only)
        broken.setattr(module, 'atomic_json_save', cannot_save)
        assert service.uninstall(APPID)['failed'] == ['dxgi.dll']


def test_an_adoption_that_moved_nothing_keeps_the_earlier_copy(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as module

    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    service.uninstall(APPID)
    _write(target / 'dxgi.dll', b'MZ OptiScaler first')
    service.adopt_foreign(APPID)
    _write(target / 'dxgi.dll', b'MZ OptiScaler second')

    def refuse(*args):
        raise OSError('busy')

    with monkeypatch.context() as broken:
        broken.setattr(module.external_mods, 'move', refuse)
        with pytest.raises(UpscalerError, match='external_failed'):
            service.adopt_foreign(APPID)
    service.adopt_foreign(APPID)
    service.restore_foreign(APPID)
    (target / 'dxgi.dll').unlink()
    service.restore_foreign(APPID)
    assert (target / 'dxgi.dll').read_bytes() == b'MZ OptiScaler first'


def _checkpoint(service, content):
    path = service.scaler_transitions._folder(APPID) / 'checkpoint.json'
    path.write_bytes(content)


def _remove_record(service, target):
    (target / games.MANIFEST_DIR / 'manifest.json').unlink()


LEFTOVERS = {
    'nothing': lambda service, target: None,
    'checkpoint_cut': lambda service, target: _checkpoint(service, b'{"appid": "2'),
    'checkpoint_binary': lambda service, target: _checkpoint(service, b'\xff\xfe'),
    'checkpoint_wrong_shape': lambda service, target: _checkpoint(service, b'[]'),
    'checkpoint_of_another_game': lambda service, target: _checkpoint(service, json.dumps({'appid': '1', 'token': 'x', 'root': '/', 'files': {}, 'directories': {}, 'entry': {}, 'metadata': []}).encode()),
    'copies_deleted': lambda service, target: shutil.rmtree(service.scaler_transitions._folder(APPID) / 'files'),
    'file_replaced': lambda service, target: _write(target / 'dxgi.dll', b'another tool'),
    'file_deleted': lambda service, target: (target / 'dxgi.dll').unlink(),
    'record_deleted': _remove_record,
    'record_cut': lambda service, target: _write(target / games.MANIFEST_DIR / 'manifest.json', b'{"files": {'),
}


@pytest.mark.parametrize('ge', [None, GE])
@pytest.mark.parametrize('leftover', LEFTOVERS)
def test_a_change_left_half_done_never_stops_the_next_one(steam, fake_catalog, proc, leftover, ge):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target'])
    service.begin_scaler_transition(APPID, ge)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'performance'})
    LEFTOVERS[leftover](service, target)

    restarted = _service(steam, fake_catalog, proc)
    checkpoint = restarted.begin_scaler_transition(APPID, ge)
    if checkpoint['recovery']:
        restarted.finish_scaler_transition(APPID, checkpoint['token'], True)
        restarted.finish_scaler_transition(APPID, checkpoint['token'], False)
        checkpoint = restarted.begin_scaler_transition(APPID, ge)
    assert checkpoint['recovery'] is False
    restarted.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    restarted.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert restarted.scaler_transitions.pending(APPID) is None
    assert restarted.game(APPID)['install']['status'] != 'broken'


@pytest.mark.parametrize('leftover', ['file_replaced', 'file_deleted', 'record_deleted', 'record_cut'])
def test_a_change_starts_over_whatever_is_left_of_the_previous_install(steam, fake_catalog, proc, leftover):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    LEFTOVERS[leftover](service, Path(service.state['games'][APPID]['install']['target']))
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {'build': 'fsr-test', 'quality': 'performance'})
    service.finish_scaler_transition(APPID, checkpoint['token'], False)
    assert service.game(APPID)['install']['status'] != 'broken'


def test_a_game_moved_to_another_library_halfway_is_still_restored(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    before = files(steam[1])
    token = service.begin_scaler_transition(APPID)['token']
    service.uninstall(APPID)
    moved = steam[1].with_name('Moved')
    found = replace(service._find(APPID), root=moved)
    steam[1].rename(moved)
    monkeypatch.setattr(service, '_find', lambda *args, **kwargs: found)
    assert service.begin_scaler_transition(APPID)['token'] == token
    service.finish_scaler_transition(APPID, token, True)
    assert files(moved) == before


def _another_tools(target):
    _write(target / 'dxgi.dll', b'MZ...OptiScaler build...')
    _write(target / 'OptiScaler.ini', '[FSR]\n')


def test_another_tools_optiscaler_gives_way_in_one_step_and_comes_back_if_it_fails(steam, fake_catalog, proc, monkeypatch):
    target = steam[1] / 'bin/x64_dx12'
    _another_tools(target)
    before = files(steam[1])
    service = _service(steam, fake_catalog, proc)
    with monkeypatch.context() as broken:
        broken.setattr(games, 'analyze', _fail_after_adoption(service, games.analyze))
        with pytest.raises(UpscalerError, match='disk_full'):
            service.install(APPID, {'build': 'fsr-test'})
    assert files(steam[1]) == before
    service.install(APPID, {'build': 'fsr-test'})
    assert service.game(APPID)['install']['status'] != 'broken' and service.game(APPID)['foreign_backup']
    service.uninstall(APPID)
    service.restore_foreign(APPID)
    assert files(steam[1]) == before


def _fail_after_adoption(service, analyze):
    def wrapped(*args, **kwargs):
        if service._foreign_at(APPID):
            raise UpscalerError('disk_full')
        return analyze(*args, **kwargs)
    return wrapped


def test_undoing_the_change_puts_another_tools_optiscaler_back(steam, fake_catalog, proc):
    _another_tools(steam[1] / 'bin/x64_dx12')
    before = files(steam[1])
    service = _service(steam, fake_catalog, proc)
    token = service.begin_scaler_transition(APPID)['token']
    service.install(APPID, {'build': 'fsr-test'})
    for _ in range(2):
        service.finish_scaler_transition(APPID, token, True)
        assert files(steam[1]) == before
    service.finish_scaler_transition(APPID, token, False)
    assert service.game(APPID)['foreign_backup'] is None


def test_a_stray_file_beside_the_checkpoints_does_not_stop_installs(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    _write(service.scaler_transitions.directory / 'stray', b'x')
    service.install(APPID, {'build': 'fsr-test'})
    assert service.state['games'][APPID]['install']


@pytest.mark.parametrize('content', [b'{"appid": "2', b'[]'])
def test_an_unreadable_checkpoint_keeps_the_games_own_files(steam, fake_catalog, proc, content):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    for _ in range(5):
        service.begin_scaler_transition(APPID)
        copies = files(service.scaler_transitions._folder(APPID) / 'files')
        _checkpoint(service, content)
        service = _service(steam, fake_catalog, proc)
        assert service.scaler_transitions.pending(APPID) is None
    kept = sorted(service.scaler_transitions.directory.glob('.unreadable-*'))
    assert copies and len(kept) == 5 and all(files(folder / 'files') == copies for folder in kept)


def test_a_game_moved_halfway_can_still_be_changed_and_removed(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    before = files(steam[1])
    service.install(APPID, {'build': 'fsr-test'})
    token = service.begin_scaler_transition(APPID)['token']
    moved = steam[1].with_name('Moved')
    found = replace(service._find(APPID), root=moved)
    steam[1].rename(moved)
    monkeypatch.setattr(service, '_find', lambda *args, **kwargs: found)
    service.begin_scaler_transition(APPID)
    assert Path(service.state['games'][APPID]['install']['target']).is_relative_to(moved)
    service.finish_scaler_transition(APPID, token, True)
    service.finish_scaler_transition(APPID, token, False)
    assert Path(service.state['games'][APPID]['install']['target']).is_relative_to(moved)
    service.uninstall(APPID)
    assert files(moved) == before


def test_an_adoption_cut_by_a_power_loss_comes_back_whole(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as module

    target = steam[1] / 'bin/x64_dx12'
    _another_tools(target)
    before = files(steam[1])
    service, move, calls = _service(steam, fake_catalog, proc), module.external_mods.move, []

    def cut(*args):
        if calls:
            raise KeyboardInterrupt
        calls.append(args)
        return move(*args)

    with monkeypatch.context() as broken:
        broken.setattr(module.external_mods, 'move', cut)
        with pytest.raises(KeyboardInterrupt):
            service.adopt_foreign(APPID)
    assert files(steam[1]) != before
    restarted = _service(steam, fake_catalog, proc)
    restarted.restore_foreign(APPID)
    assert files(steam[1]) == before


def test_a_damaged_copy_does_not_stop_the_rollback(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {'build': 'fsr-test'})
    token = service.begin_scaler_transition(APPID)['token']
    service.uninstall(APPID)
    for saved in (service.scaler_transitions._folder(APPID) / 'files').iterdir():
        saved.write_bytes(b'damaged')
    service.finish_scaler_transition(APPID, token, True)
    service.finish_scaler_transition(APPID, token, False)
    assert service.scaler_transitions.pending(APPID) is None
    assert not any(content == b'damaged' for content in files(steam[1]).values())


def test_a_config_already_in_the_new_library_is_kept(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    token = service.begin_scaler_transition(APPID)['token']
    service.install(APPID, {'build': 'fsr-test'})
    target = Path(service.state['games'][APPID]['install']['target']).relative_to(steam[1])
    moved = steam[1].with_name('Moved')
    found = replace(service._find(APPID), root=moved)
    steam[1].rename(moved)
    _write(moved / target / 'OptiScaler.ini', '[Theirs]\n')
    monkeypatch.setattr(service, '_find', lambda *args, **kwargs: found)
    service.begin_scaler_transition(APPID)
    service.finish_scaler_transition(APPID, token, True)
    assert (moved / target / 'OptiScaler.ini').read_text() == '[Theirs]\n'


def test_the_modes_a_launcher_had_are_on_record_before_its_config_changes(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    installed = replace(service._find(APPID), launcher=('heroic', 'Quail', 'legendary'))
    monkeypatch.setattr(service, '_find', lambda _appid: installed)
    monkeypatch.setattr(launchers, 'find', lambda *_args: object())
    monkeypatch.setattr(launchers, 'plan_overrides', lambda *_args: ('', {'dxgi': 'b'}))
    seen = []
    monkeypatch.setattr(launchers, 'set_overrides', lambda *_args, **_kwargs: seen.append(json.loads(service.state_path.read_text())['games'][APPID]['install']['launcher_before']))
    service.install(APPID, {'build': 'fsr-test', 'quality': 'balanced'})
    assert seen == [{'dxgi': 'b'}]
