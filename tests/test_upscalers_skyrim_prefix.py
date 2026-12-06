from pathlib import Path

import pytest

from test_upscalers_pe_version import make_pe
from upscalers import prefix_dependencies as pd, skyrim
from upscalers.games import Installed

_COMPILER = 'd3dcompiler_47'
_BUILTIN = b'MZ' + bytes(62) + b'Wine builtin DLL'


@pytest.fixture
def steam_game(tmp_path):
    def create(appid):
        steamapps = tmp_path / '.local/share/Steam/steamapps'
        root = steamapps / 'common' / appid
        root.mkdir(parents=True)
        windows = steamapps / 'compatdata' / appid / 'pfx/drive_c/windows'
        (windows / 'system32').mkdir(parents=True)
        return Installed(appid, 'Game', root, 4), windows

    return create


def test_skyrim_requests_only_missing_native_runtimes(tmp_path):
    for name in skyrim.VC_DLLS:
        make_pe(tmp_path / f'{name}.dll')
    assert skyrim.proton_dependencies(tmp_path) == [_COMPILER]
    compiler = make_pe(tmp_path / f'{_COMPILER}.dll', version=(10, 0, 19041, 1))
    assert skyrim.proton_dependencies(tmp_path) == []
    compiler.write_bytes(_BUILTIN)
    assert skyrim.proton_dependencies(tmp_path) == [_COMPILER]
    (tmp_path / 'vcruntime140_1.dll').unlink()
    assert skyrim.proton_dependencies(tmp_path) == ['vcrun2022', _COMPILER]


def test_builtin_compiler_cannot_satisfy_skyrim_prefix_status(tmp_path, steam_game, monkeypatch):
    game, windows = steam_game('489830')
    compiler = windows / 'system32/d3dcompiler_47.dll'
    compiler.write_bytes(_BUILTIN)
    with monkeypatch.context() as versioned_builtin:
        versioned_builtin.setattr(pd.pe, 'fixed_file_version', lambda path: '10.0.19041.1')
        assert pd.status(str(tmp_path), game, (_COMPILER,))['state'] == 'missing'
    make_pe(compiler, version=(10, 0, 19041, 1))
    assert pd.status(str(tmp_path), game, (_COMPILER,))['state'] == 'ready'


def test_other_games_cannot_request_skyrims_compiler(tmp_path, steam_game):
    game, windows = steam_game('1462040')
    make_pe(windows / 'system32/d3dcompiler_47.dll', version=(10, 0, 19041, 1))
    assert pd.status(str(tmp_path), game, (_COMPILER,))['dependencies'] == [
        {'id': 'unsupported', 'state': 'unknown'},
    ]
    with pytest.raises(pd.DependencyError, match='prefix_unsupported'):
        pd.prepare(str(tmp_path), game, (_COMPILER,))


def test_skyrim_compiler_is_staged_and_published(tmp_path, steam_game, monkeypatch):
    game, windows = steam_game('489830')
    proc = tmp_path / 'proc'
    proc.mkdir()
    compiler = windows / 'system32/d3dcompiler_47.dll'
    compiler.write_bytes(_BUILTIN)
    monkeypatch.setattr(pd, '_session', lambda home, proc: (pd.os.getuid(), pd.os.getgid(),
                                                         {'HOME': home, 'DISPLAY': ':1'}))
    monkeypatch.setattr(pd, '_tool', lambda *args: '/usr/bin/flatpak')
    monkeypatch.setattr(pd, '_runtime_paths', lambda *args: [])

    def execute(command, env, uid, gid, timeout):
        assert command[-3:] == ['489830', '-q', _COMPILER]
        staged = Path(env['STEAM_COMPAT_DATA_PATH'])
        make_pe(staged / 'pfx/drive_c/windows/system32/d3dcompiler_47.dll', version=(10, 0, 19041, 1))

    monkeypatch.setattr(pd, '_execute', execute)
    receipt = pd.prepare(str(tmp_path), game, (_COMPILER,), proc=str(proc))
    assert compiler.read_bytes() == _BUILTIN
    pd.publish(receipt, game.root, proc=str(proc))
    assert pd.pe.fixed_file_version(str(compiler)) == '10.0.19041.1'


def test_skyrim_requires_all_seven_native_vc_dlls_at_the_tested_version(tmp_path, steam_game):
    skyrim_game, windows = steam_game('489830')
    for name in skyrim.VC_DLLS:
        make_pe(windows / 'system32' / f'{name}.dll', version=(14, 44, 35211, 0))
    assert pd.status(str(tmp_path), skyrim_game, ('vcrun2022',))['state'] == 'missing'

    for name in skyrim.VC_DLLS:
        make_pe(windows / 'system32' / f'{name}.dll')
    (windows / 'system32/vcomp140.dll').write_bytes(_BUILTIN)
    assert pd.status(str(tmp_path), skyrim_game, ('vcrun2022',))['state'] == 'missing'

    make_pe(windows / 'system32/vcomp140.dll')
    assert pd.status(str(tmp_path), skyrim_game, ('vcrun2022',))['state'] == 'ready'


def test_existing_prefix_verbs_keep_their_readback(tmp_path, steam_game):
    game, windows = steam_game('1462040')
    make_pe(windows / 'system32/msvcp140.dll', version=(14, 44, 35211, 0))
    (windows / 'system32/vcruntime140.dll').write_bytes(b'MZruntime')
    (windows / 'syswow64').mkdir()
    (windows / 'syswow64/msvcrt40.dll').write_bytes(_BUILTIN)
    assert pd.status(str(tmp_path), game, ('vcrun2022', 'msvcrt40'))['state'] == 'ready'
