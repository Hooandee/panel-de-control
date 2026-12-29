import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

from upscalers import cab, recipe_catalog

REAL = Path('/private/tmp/claude-501/s/851415543961/scratchpad/d3dc/61d57a7a82309cd161a854a6f4619e52.cab')
MEMBER = 'fil3585cb2ea5db13cc0838f8d06b5c9679'


def build(files, method=1, blocks=None):
    """files: {name: bytes}; one folder, MSZIP blocks of at most `blocks` bytes, each deflated against the previous 32 KB."""
    payload = b''.join(files.values())
    step = blocks or 32768
    chunks = [payload[i:i + step] for i in range(0, len(payload), step)]
    data = b''
    history = b''
    for chunk in chunks:
        engine = zlib.compressobj(9, zlib.DEFLATED, -15, zdict=history[-32768:]) if history else zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = b'CK' + engine.compress(chunk) + engine.flush()
        data += struct.pack('<IHH', 0, len(packed), len(chunk)) + packed
        history += chunk
    names, offset = b'', 0
    for name, content in files.items():
        names += struct.pack('<IIHHHH', len(content), offset, 0, 0, 0, 0x20) + name.encode() + b'\0'
        offset += len(content)
    files_offset = 36 + 8
    data_offset = files_offset + len(names)
    folder = struct.pack('<IHH', data_offset, len(chunks), method)
    total = data_offset + len(data)
    header = struct.pack('<4sIIIIIBBHHHHH', b'MSCF', 0, total, 0, files_offset, 0, 3, 1, 1, len(files), 0, 0, 0)
    return header + folder + names + data


def test_multi_block_cabinet_keeps_the_dictionary(tmp_path):
    first = bytes(range(256)) * 40
    second = (first[:3000] + b'tail') * 5
    archive = tmp_path / 'a.cab'
    archive.write_bytes(build({'one': first, 'two': second}, blocks=4096))
    out = tmp_path / 'out'
    assert cab.extract(archive, out) == ['one', 'two']
    assert (out / 'one').read_bytes() == first and (out / 'two').read_bytes() == second


def test_only_requested_members_are_written(tmp_path):
    archive = tmp_path / 'a.cab'
    archive.write_bytes(build({'one': b'1' * 9000, 'two': b'2' * 9000}, blocks=4096))
    cab.extract(archive, tmp_path / 'out', ['two'])
    assert [p.name for p in (tmp_path / 'out').iterdir()] == ['two']
    with pytest.raises(cab.CabError, match='member_missing'):
        cab.extract(archive, tmp_path / 'out', ['three'])


@pytest.mark.parametrize('method', [0, 2, 3])
def test_other_compression_is_rejected(tmp_path, method):
    archive = tmp_path / 'a.cab'
    archive.write_bytes(build({'one': b'data'}, method=method))
    with pytest.raises(cab.CabError, match='unsupported_compression'):
        cab.extract(archive, tmp_path / 'out')


def test_corrupt_cabinets_are_rejected(tmp_path):
    good = build({'one': b'abc' * 5000}, blocks=4096)
    for name, data in {'short': good[:20], 'cut': good[:-5], 'magic': b'XXXX' + good[4:],
                       'flipped': good[:-30] + bytes(b ^ 0xFF for b in good[-30:])}.items():
        archive = tmp_path / f'{name}.cab'
        archive.write_bytes(data)
        with pytest.raises(cab.CabError):
            cab.extract(archive, tmp_path / name)


@pytest.mark.parametrize('name', ['../evil', '/abs', 'a/../../b', 'C:evil', '..\\evil'])
def test_unsafe_names_are_rejected(tmp_path, name):
    archive = tmp_path / 'a.cab'
    archive.write_bytes(build({name: b'x'}))
    with pytest.raises(cab.CabError, match='unsafe_name'):
        cab.extract(archive, tmp_path / 'out')
    assert not (tmp_path / 'evil').exists()


@pytest.mark.skipif(not REAL.is_file(), reason='the Microsoft cabinet is not committed')
def test_real_microsoft_cabinet(tmp_path):
    cab.extract(REAL, tmp_path, [MEMBER])
    assert hashlib.sha256((tmp_path / MEMBER).read_bytes()).hexdigest() == (
        '3e56c1a0867aa04cbca948b3664fcac5d51275865cd044a45a3fd6ce636ee914')


def test_native_compiler_is_scoped_to_linux_games_that_require_it():
    catalog = recipe_catalog.skyrim_linux()
    dependency = catalog.dependencies['d3dcompiler47']
    assert dependency.kind == 'game_files'
    assert dependency.files == {'d3dcompiler_47.dll': MEMBER}
    assert catalog.assets[dependency.asset].format == 'cab'
    linux = recipe_catalog.CATALOG_PATH / 'linux'
    users = [path.stem for path in [*(recipe_catalog.CATALOG_PATH / 'games').glob('*.json'), *linux.glob('[0-9]*.json')]
             if 'd3dcompiler47' in json.loads(path.read_text()).get('linux', {}).get('dependencies', [])]
    assert sorted(users) == ['489830', '582010']
    for appid in users:
        assert 'd3dcompiler_47' in json.loads((linux / f'{appid}.json').read_text())['linux']['native_dlls']
