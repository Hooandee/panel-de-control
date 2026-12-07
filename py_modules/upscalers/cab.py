"""Pure-Python reader for single-cabinet MSZIP archives (the Windows SDK installer payloads)."""

import os
import struct
import zlib
from pathlib import Path, PurePosixPath

MAX_CABINET = 64 * 1024 * 1024
MAX_FOLDER = 128 * 1024 * 1024
MAX_FILES = 1024
MAX_FOLDERS = 64
_HEADER = struct.Struct("<4sIIIIIBBHHHHH")
_FOLDER = struct.Struct("<IHH")
_FILE = struct.Struct("<IIHHHH")
_DATA = struct.Struct("<IHH")
_RESERVE_PRESENT = 0x4
_COMPRESSION = {0: "none", 2: "Quantum", 3: "LZX"}
_WINDOW = 32768


class CabError(Exception):
    pass


def _name(raw: bytes) -> str:
    try:
        name = raw.decode("utf-8").replace("\\", "/")
    except UnicodeDecodeError:
        raise CabError("unsafe_name") from None
    path = PurePosixPath(name)
    if (not name or name.startswith("/") or ":" in name or "\0" in name
            or any(part in ("", ".", "..") for part in name.split("/")) or path.as_posix() != name):
        raise CabError("unsafe_name")
    return name


def _folder_data(data: bytes, offset: int, blocks: int, data_reserve: int) -> bytes:
    output = bytearray()
    for _ in range(blocks):
        if offset + _DATA.size + data_reserve > len(data):
            raise CabError("truncated")
        _checksum, stored, expanded = _DATA.unpack_from(data, offset)
        offset += _DATA.size + data_reserve
        block = data[offset:offset + stored]
        offset += stored
        if len(block) != stored or block[:2] != b"CK" or not 0 < expanded <= _WINDOW:
            raise CabError("corrupt")
        engine = zlib.decompressobj(-15, zdict=bytes(output[-_WINDOW:])) if output else zlib.decompressobj(-15)
        try:
            produced = engine.decompress(block[2:], expanded + 1)
        except zlib.error:
            raise CabError("corrupt") from None
        if len(produced) != expanded or not engine.eof:
            raise CabError("corrupt")
        output += produced
        if len(output) > MAX_FOLDER:
            raise CabError("too_large")
    return bytes(output)


def extract(archive: Path, destination: Path, members=None) -> list[str]:
    """Write `members` (every file when None) under `destination`; only MSZIP folders are supported."""
    try:
        if os.path.getsize(archive) > MAX_CABINET:
            raise CabError("too_large")
        data = Path(archive).read_bytes()
    except OSError:
        raise CabError("unreadable") from None
    if len(data) < _HEADER.size:
        raise CabError("not_a_cabinet")
    (signature, _r1, size, _r2, files_offset, _r3, _minor, major, folders, files, flags, _set, _index) = _HEADER.unpack_from(data)
    if signature != b"MSCF" or major != 1 or not _HEADER.size < size <= len(data):
        raise CabError("not_a_cabinet")
    data = data[:size]
    if flags & 0x3 or not 0 < folders <= MAX_FOLDERS or not 0 < files <= MAX_FILES:
        raise CabError("unsupported_cabinet")
    position = _HEADER.size
    folder_reserve = data_reserve = 0
    if flags & _RESERVE_PRESENT:
        if position + 4 > len(data):
            raise CabError("truncated")
        header_reserve, folder_reserve, data_reserve = struct.unpack_from("<HBB", data, position)
        position += 4 + header_reserve
    table = []
    for _ in range(folders):
        if position + _FOLDER.size + folder_reserve > len(data):
            raise CabError("truncated")
        start, blocks, kind = _FOLDER.unpack_from(data, position)
        position += _FOLDER.size + folder_reserve
        method = kind & 0xF
        if method != 1:
            raise CabError(f"unsupported_compression_{_COMPRESSION.get(method, method)}")
        table.append((start, blocks))
    position = files_offset
    entries = []
    for _ in range(files):
        if position + _FILE.size > len(data):
            raise CabError("truncated")
        length, start, folder, _date, _time, _attributes = _FILE.unpack_from(data, position)
        end = data.find(b"\0", position + _FILE.size)
        if end < 0 or folder >= folders:
            raise CabError("corrupt")
        entries.append((_name(data[position + _FILE.size:end]), length, start, folder))
        position = end + 1
    wanted = None if members is None else set(members)
    chosen = [entry for entry in entries if wanted is None or entry[0] in wanted]
    if wanted is not None and {entry[0] for entry in chosen} != wanted:
        raise CabError("member_missing")
    root = Path(destination).resolve()
    cache: dict[int, bytes] = {}
    written = []
    for name, length, start, folder in chosen:
        if folder not in cache:
            cache.clear()
            cache[folder] = _folder_data(data, table[folder][0], table[folder][1], data_reserve)
        content = cache[folder][start:start + length]
        if len(content) != length:
            raise CabError("corrupt")
        target = (root / name).resolve()
        if not target.is_relative_to(root):
            raise CabError("unsafe_name")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        written.append(name)
    return written
