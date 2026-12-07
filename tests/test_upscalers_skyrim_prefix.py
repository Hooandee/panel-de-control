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


def test_skyrim_requests_only_missing_vc_runtime(tmp_path):
    for name in skyrim.VC_DLLS:
        make_pe(tmp_path / f'{name}.dll')
    assert skyrim.proton_dependencies(tmp_path) == []
    (tmp_path / 'vcruntime140_1.dll').unlink()
    assert skyrim.proton_dependencies(tmp_path) == ['vcrun2022']


@pytest.mark.parametrize('appid', ['1462040', '489830'])
def test_no_game_requests_the_winetricks_compiler(tmp_path, steam_game, appid):
    game, windows = steam_game(appid)
    make_pe(windows / 'system32/d3dcompiler_47.dll', version=(10, 0, 19041, 1))
    assert pd.status(str(tmp_path), game, (_COMPILER,))['dependencies'] == [
        {'id': 'unsupported', 'state': 'unknown'},
    ]
    with pytest.raises(pd.DependencyError, match='prefix_unsupported'):
        pd.prepare(str(tmp_path), game, (_COMPILER,))
