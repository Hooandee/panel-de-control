import os
import sys
from pathlib import Path
import pytest
from upscalers import diagnostics, prefix_dependencies as pd
from upscalers.games import Installed

QHQW_LAST_INSTALL = {'at': 1796087276.26, 'error': 'prefix_tool_unavailable',
                     'attempts': [{'via': 'flatpak-setup', 'result': 'prefix_tool_unavailable'}]}
VERBS = ('vcrun2022', 'msvcrt40')


@pytest.mark.skipif(os.name != 'posix', reason='Wine needs a linked stderr on Linux')
def test_prerequisite_stderr_stays_linked_while_wine_runs():
    # GE-Proton10-34 exits 245 when its inherited stderr is an unlinked file.
    command = [sys.executable, '-c', 'import os, sys; print("installer", file=sys.stderr); '
               'sys.exit(245 if not os.fstat(2).st_nlink else 1)']
    with pytest.raises(pd.DependencyError) as error:
        pd._execute(command, {}, os.getuid(), os.getgid(), 10)
    assert error.value.exit_code == 1
    assert error.value.detail == 'installer'


@pytest.fixture
def context(tmp_path, monkeypatch):
    library = tmp_path / 'Steam'
    root = library / 'steamapps/common/Game'
    root.mkdir(parents=True)
    compat = library / 'steamapps/compatdata/1462040'
    (compat / 'pfx/drive_c/windows/system32').mkdir(parents=True)
    (compat / 'pfx/user.reg').write_text('original')
    proton = library / 'steamapps/common/Proton 9.0/proton'
    proton.parent.mkdir(parents=True)
    proton.write_text('')
    redist = library / pd._REDIST_DIR
    redist.mkdir(parents=True)
    for arch in ('x64', 'x86'):
        (redist / f'VC_redist.{arch}.exe').write_bytes(b'MZ')
    monkeypatch.setattr(pd.games, 'library_paths', lambda home: [library])
    monkeypatch.setattr(pd.games, 'steam_roots', lambda home: [library])
    monkeypatch.setattr(pd.games, 'running_under', lambda *args: False)
    monkeypatch.setattr(pd, '_guard_transaction', lambda *args: None)
    monkeypatch.setattr(pd, '_session', lambda home, proc: (1000, 1000, {'HOME': str(tmp_path), 'DISPLAY': ':1', 'PATH': '/usr/bin'}))
    monkeypatch.setattr(pd.shutil, 'which', lambda *args, **kwargs: None)
    monkeypatch.setattr(pd, '_game_proton', lambda home, appid: (proton, True))

    def no_flatpak(*args):
        raise pd.DependencyError('prefix_tool_unavailable', 'no_flatpak')
    monkeypatch.setattr(pd, '_tool', no_flatpak)
    versions = {'redist': '14.51.36247.0', 'prefix': '14.51.36247.0'}

    def version_strings(path):
        return {'FileVersion': versions['redist'] if 'VC_redist' in path else versions['prefix']}
    monkeypatch.setattr(pd.pe, 'version_strings', version_strings)
    return tmp_path, Installed('1462040', 'Game', root, 4), compat, proton, versions


def fake_proton(calls, codes=None):
    def execute(command, env, uid, gid, timeout, capture=False, ok_codes=(0,)):
        calls.append((command, dict(env), timeout, ok_codes))
        arch = 'x64' if 'x64' in command[2] else 'x86'
        code = (codes or {}).get(arch, 0)
        if code not in ok_codes:
            error = pd.DependencyError('prefix_install_failed', 'wine: boom')
            error.exit_code = code
            raise error
        pfx = Path(env['STEAM_COMPAT_DATA_PATH']) / 'pfx/drive_c/windows'
        for name in ('system32/msvcp140.dll', 'system32/vcruntime140.dll', 'syswow64/msvcrt40.dll'):
            (pfx / name).parent.mkdir(parents=True, exist_ok=True)
            (pfx / name).write_bytes(b'MZruntime')
    return execute


def test_report_without_protontricks_now_explains_itself_and_installs_from_steam(context, monkeypatch):
    home, game, compat, proton, _ = context
    assert diagnostics.windows_components(QHQW_LAST_INSTALL)['attempts'] == [{'via': 'flatpak-setup', 'result': 'prefix_tool_unavailable'}]
    calls, trace = [], []
    monkeypatch.setattr(pd, '_execute', fake_proton(calls))
    receipt = pd.prepare(str(home), game, VERBS, trace=trace)
    assert receipt['verified'] is True
    assert [(item['via'], item['result']) for item in trace] == [
        ('flatpak-setup', 'prefix_tool_unavailable'), ('native', 'prefix_tool_unavailable'),
        ('steam-redist-x86', 'ok'), ('steam-redist', 'ok')]
    assert receipt['msvcp140'] == '14.51.36247.0'
    assert trace[0]['detail'] == 'no_flatpak' and trace[1]['detail'] == 'no_native'
    pd.publish(receipt, game.root)
    pd.finish(receipt)
    assert pd.status(str(home), game, VERBS)['state'] == 'ready'
    assert pd.status(str(home), game, VERBS)['msvcp140'] == '14.51.36247.0'


def test_steam_redist_runs_with_the_games_proton_inside_the_staged_prefix(context, monkeypatch):
    home, game, compat, proton, _ = context
    calls = []
    monkeypatch.setattr(pd, '_execute', fake_proton(calls))
    receipt = pd.prepare(str(home), game, VERBS)
    first = calls[0]
    assert first[0][:2] == [str(proton), 'run'] and first[0][3:] == ['/install', '/quiet', '/norestart']
    assert first[0][2].endswith('VC_redist.x64.exe') and calls[1][0][2].endswith('VC_redist.x86.exe')
    assert first[1]['STEAM_COMPAT_DATA_PATH'] == str(Path(receipt['transaction']) / 'compat')
    assert first[1]['STEAM_COMPAT_CLIENT_INSTALL_PATH'] == str(compat.parent.parent.parent)
    assert first[2] == pd._REDIST_TIMEOUT_S and 3010 in first[3]
    assert (compat / 'pfx/user.reg').read_text() == 'original'


def test_old_steam_redist_is_refused_before_touching_the_prefix(context, monkeypatch):
    home, game, compat, _, versions = context
    versions['redist'] = '14.38.33135.0'
    calls, trace = [], []
    monkeypatch.setattr(pd, '_execute', fake_proton(calls))
    with pytest.raises(pd.DependencyError) as error:
        pd.prepare(str(home), game, VERBS, trace=trace)
    assert (error.value.code, error.value.detail) == ('prefix_tool_unavailable', 'steam_redist_old')
    assert calls == [] and trace[-1] == {'via': 'steam-redist', 'result': 'prefix_tool_unavailable', 'detail': 'steam_redist_old'}
    assert not (compat.parent / '.pdc-dependencies-1462040').exists()


def test_missing_steam_redist_is_reported(context, monkeypatch):
    home, game, compat, _, _ = context
    for path in (compat.parent.parent.parent / pd._REDIST_DIR).glob('*.exe'):
        path.unlink()
    with pytest.raises(pd.DependencyError) as error:
        pd.prepare(str(home), game, VERBS)
    assert error.value.detail == 'steam_redist_missing'


def test_failed_installer_records_exit_code_and_leaves_live_prefix(context, monkeypatch):
    home, game, compat, _, _ = context
    trace = []
    monkeypatch.setattr(pd, '_execute', fake_proton([], {'x64': 5}))
    with pytest.raises(pd.DependencyError) as error:
        pd.prepare(str(home), game, VERBS, trace=trace)
    assert error.value.detail.startswith('steam_redist_failed:5')
    assert trace[-1]['via'] == 'steam-redist' and trace[-1]['detail'].startswith('steam_redist_failed:5')
    assert (compat / 'pfx/user.reg').read_text() == 'original'


def test_prefix_whose_runtime_stays_old_is_not_accepted(context, monkeypatch):
    home, game, compat, _, versions = context
    monkeypatch.setattr(pd, '_execute', fake_proton([]))
    versions['prefix'] = '14.29.30133.0'
    with pytest.raises(pd.DependencyError, match='prefix_readback_failed'):
        pd.prepare(str(home), game, VERBS)
    assert not pd._verify(compat / 'pfx', VERBS)


def test_detail_reaches_the_report():
    record = {'at': 1.0, 'error': 'prefix_tool_unavailable', 'detail': 'steam_redist_missing', 'msvcp140': '14.51.36247.0',
              'attempts': [{'via': 'native', 'result': 'prefix_tool_unavailable', 'detail': 'no_native'}]}
    shown = diagnostics.windows_components(record)
    assert shown['detail'] == 'steam_redist_missing' and shown['attempts'][0]['detail'] == 'no_native'
    assert shown['msvcp140'] == '14.51.36247.0'


def make_tool(library, folder):
    script = library / 'steamapps/common' / folder / 'proton'
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text('')
    return script


def write_mapping(library, entries):
    config = library / 'config'
    config.mkdir(parents=True, exist_ok=True)
    body = ''.join(f'"{key}" {{ "name" "{name}" }}\n' for key, name in entries.items())
    (config / 'config.vdf').write_text(
        f'"InstallConfigStore" {{ "Software" {{ "Valve" {{ "Steam" {{ "CompatToolMapping" {{\n{body}}} }} }} }} }}')


def write_config_info(library, appid, folder):
    directory = library / 'steamapps/compatdata' / appid
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'config_info').write_text(f'{folder}\n{library}/steamapps/common/{folder}/files/share/fonts/\n')


def test_game_proton_resolution_order(tmp_path, monkeypatch):
    library = tmp_path / 'Steam'
    monkeypatch.setattr(pd.games, 'library_paths', lambda home: [library])
    monkeypatch.setattr(pd.games, 'steam_roots', lambda home: [library])
    monkeypatch.setattr(pd.proton_caps, 'SYSTEM_COMPAT_DIRS', ())
    monkeypatch.setattr(pd.proton_caps, '_steam_roots', lambda home: [str(library)])
    old, new = make_tool(library, 'Proton 9.0'), make_tool(library, 'Proton 11.0')
    home = str(tmp_path)
    assert pd._game_proton(home, '1') == (None, False)
    write_mapping(library, {'0': 'proton_9'})
    assert pd._game_proton(home, '1') == (None, False)
    write_mapping(library, {'1': 'proton_9'})
    assert pd._game_proton(home, '1') == (old, True)
    write_mapping(library, {'0': 'proton_9'})
    write_config_info(library, '1', 'Proton 11.0')
    assert pd._game_proton(home, '1') == (new, True)
    write_mapping(library, {'0': 'proton_9', '1': 'proton_9'})
    assert pd._game_proton(home, '1') == (old, True)
    write_mapping(library, {'0': 'proton_9'})
    (library / 'steamapps/common/Proton 11.0/proton').unlink()
    assert pd._game_proton(home, '1') == (None, True)


def test_wine_builtin_msvcp140_does_not_count_as_the_runtime(context):
    _, _, compat, _, _ = context
    system32 = compat / 'pfx/drive_c/windows/system32'
    (compat / 'pfx/drive_c/windows/syswow64').mkdir(parents=True)
    builtin = b'MZ' + b'\0' * 62 + b'Wine builtin DLL' + b'\0' * 16
    for name in ('msvcp140.dll', 'vcruntime140.dll'):
        (system32 / name).write_bytes(builtin)
    (compat / 'pfx/drive_c/windows/syswow64/msvcrt40.dll').write_bytes(builtin)
    assert not pd._verify(compat / 'pfx', ('vcrun2022',))
    assert pd._msvcp140_text(compat / 'pfx') == ''
    assert pd._verify(compat / 'pfx', ('msvcrt40',))
    (system32 / 'msvcp140.dll').write_bytes(b'MZruntime')
    (system32 / 'vcruntime140.dll').write_bytes(b'MZruntime')
    assert pd._verify(compat / 'pfx', ('vcrun2022',))


def test_steam_redist_aborts_when_a_previous_attempt_still_holds_the_prefix(context, monkeypatch):
    home, game, compat, _, _ = context
    calls = []
    monkeypatch.setattr(pd, '_execute', fake_proton(calls))

    def busy(*args):
        raise pd.DependencyError('prefix_process_running', 'process=wineserver; match=environment')
    monkeypatch.setattr(pd, '_guard_transaction', busy)
    monkeypatch.setattr(pd, '_PROCESS_SETTLE_S', 0.0)
    with pytest.raises(pd.DependencyError) as error:
        pd.prepare(str(home), game, VERBS)
    assert error.value.detail.startswith('steam_redist_prefix_busy') and calls == []
