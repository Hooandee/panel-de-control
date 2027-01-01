"""Uncompressed RAR5 archives, for systems without a tool that writes them."""

import struct
import zlib


def _vint(value):
    out = bytearray()
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _header(body):
    body = _vint(len(body)) + body
    return struct.pack("<I", zlib.crc32(body)) + body


def rar5(files, dictionary=0, declared=None):
    """`dictionary` is the RAR5 size exponent: 128 KB << dictionary. `declared` lies about the unpacked size."""
    out = b"Rar!\x1a\x07\x01\x00" + _header(b"\x01\x00\x00")
    for name, data in files.items():
        encoded = name.encode()
        out += _header(b"\x02\x02" + _vint(len(data)) + b"\x04" + _vint(len(data) if declared is None else declared) + _vint(0o100644)
                       + struct.pack("<I", zlib.crc32(data)) + _vint(dictionary << 10) + b"\x01"
                       + _vint(len(encoded)) + encoded) + data
    return out + _header(b"\x05\x00\x00")
