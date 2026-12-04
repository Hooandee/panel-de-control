import struct

from upscalers import pe


def _string_entry(key, value, kind):
    name = key.encode('utf-16-le') + b'\0\0'
    text = value.encode('utf-16-le') + b'\0\0'
    head = struct.pack('<HHH', 0, len(value) + 1, kind)
    body = head + name
    body += b'\0' * (-len(body) % 4)
    return body + text


def make_pe(path, version=(14, 51, 36247, 0), kind=0):
    fixed = struct.pack('<IIIIII', 0xFEEF04BD, 0x10000, (version[0] << 16) | version[1],
                        (version[2] << 16) | version[3], 0, 0)
    resource = b'\0' * 4 + fixed + _string_entry('FileVersion', '.'.join(map(str, version)), kind) + b'\0' * 8
    header = struct.pack('<8sIIII', b'.rsrc', len(resource), 0x1000, len(resource), 0x200).ljust(40, b'\0')
    dos = bytearray(0x40)
    dos[:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 0x40)
    coff = struct.pack('<HHIIIHH', 0x8664, 1, 0, 0, 0, 240, 0x22)
    body = bytes(dos) + b'PE\0\0' + coff + bytes(240) + header
    path.write_bytes(body.ljust(0x200, b'\0') + resource)
    return path


def test_binary_version_is_read_from_fixed_file_info(tmp_path):
    path = make_pe(tmp_path / 'VC_redist.x64.exe')
    assert pe.fixed_file_version(str(path)) == '14.51.36247.0'
    assert pe.file_version(str(path)) == '14.51.36247.0'


def test_string_with_type_zero_is_accepted_when_it_is_a_version(tmp_path):
    path = make_pe(tmp_path / 'VC_redist.x64.exe')
    assert pe.version_strings(str(path)) == {'FileVersion': '14.51.36247.0'}


def test_regular_string_entries_still_work_and_non_versions_with_type_zero_are_ignored(tmp_path):
    path = make_pe(tmp_path / 'a.exe', kind=1)
    assert pe.version_strings(str(path)) == {'FileVersion': '14.51.36247.0'}
    junk = tmp_path / 'b.exe'
    junk.write_bytes(b'MZ')
    assert pe.version_strings(str(junk)) == {}
    assert pe.file_version(str(junk)) == ''
