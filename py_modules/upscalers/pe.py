"""Graphics API of a Windows executable, read from its PE import tables."""

import re
import struct

_GRAPHICS = {
    "d3d12.dll": "d3d12",
    "d3d11.dll": "d3d11",
    "vulkan-1.dll": "vulkan",
    "dxgi.dll": "dxgi",
}
_IMPORT_DIR = 1
_EXPORT_DIR = 0
_DELAY_IMPORT_DIR = 13
_MAX_DLLS = 512
_MAX_EXPORTS = 4096
_MAX_RESOURCES = 8 * 1024 * 1024
_FIXED_SIGNATURE = struct.pack("<I", 0xFEEF04BD)
_VERSION_TEXT = re.compile(r"\d+(\.\d+){1,3}")
VERSION_KEYS = ("ProductName", "FileDescription", "CompanyName", "OriginalFilename", "FileVersion", "ProductVersion")


class _Image:
    def __init__(self, handle):
        self.handle = handle
        self.sections: list[tuple[int, int, int]] = []

    def read(self, offset: int, size: int) -> bytes:
        self.handle.seek(offset)
        data = self.handle.read(size)
        if len(data) != size:
            raise ValueError("truncated")
        return data

    def offset(self, rva: int) -> int | None:
        for virtual, length, raw in self.sections:
            if virtual <= rva < virtual + length:
                return raw + rva - virtual
        return None

    def string(self, rva: int) -> str | None:
        offset = self.offset(rva)
        if offset is None:
            return None
        self.handle.seek(offset)
        raw = self.handle.read(256).split(b"\0", 1)[0]
        return raw.decode("ascii", "replace").lower()


def imported_dlls(path: str) -> set[str]:
    """Lower-case names of every DLL the image imports, delay-loaded included."""
    with open(path, "rb") as handle:
        image = _Image(handle)
        if image.read(0, 2) != b"MZ":
            raise ValueError("not_pe")
        pe = struct.unpack("<I", image.read(0x3C, 4))[0]
        if image.read(pe, 4) != b"PE\0\0":
            raise ValueError("not_pe")
        sections, optional_size = struct.unpack("<H12xH", image.read(pe + 6, 16))
        optional = pe + 24
        magic = struct.unpack("<H", image.read(optional, 2))[0]
        directories = optional + (112 if magic == 0x20B else 96)
        for index in range(sections):
            header = image.read(optional + optional_size + index * 40, 40)
            virtual_size, virtual, raw_size, raw = struct.unpack("<IIII", header[8:24])
            image.sections.append((virtual, max(virtual_size, raw_size), raw))

        names: set[str] = set()
        for directory, entry_size, name_field in ((_IMPORT_DIR, 20, 12), (_DELAY_IMPORT_DIR, 32, 4)):
            rva, size = struct.unpack("<II", image.read(directories + directory * 8, 8))
            start = image.offset(rva) if rva and size else None
            if start is None:
                continue
            for index in range(_MAX_DLLS):
                entry = image.read(start + index * entry_size, entry_size)
                if not any(entry):
                    break
                name = image.string(struct.unpack("<I", entry[name_field:name_field + 4])[0])
                if name:
                    names.add(name)
        return names


def exported_names(path: str) -> set[str]:
    """Lower-case PE export names, bounded for untrusted or damaged game DLLs."""
    try:
        with open(path, "rb") as handle:
            image = _Image(handle)
            if image.read(0, 2) != b"MZ":
                return set()
            pe = struct.unpack("<I", image.read(0x3C, 4))[0]
            if image.read(pe, 4) != b"PE\0\0":
                return set()
            sections, optional_size = struct.unpack("<H12xH", image.read(pe + 6, 16))
            optional = pe + 24
            magic = struct.unpack("<H", image.read(optional, 2))[0]
            directories = optional + (112 if magic == 0x20B else 96)
            for index in range(sections):
                header = image.read(optional + optional_size + index * 40, 40)
                virtual_size, virtual, raw_size, raw = struct.unpack("<IIII", header[8:24])
                image.sections.append((virtual, max(virtual_size, raw_size), raw))
            rva, size = struct.unpack("<II", image.read(directories + _EXPORT_DIR * 8, 8))
            start = image.offset(rva) if rva and size else None
            if start is None:
                return set()
            directory = image.read(start, 40)
            count, names_rva = struct.unpack_from("<I4xI", directory, 24)
            table = image.offset(names_rva)
            if table is None or count > _MAX_EXPORTS:
                return set()
            pointers = image.read(table, count * 4)
            return {name for index in range(count)
                    if (name := image.string(struct.unpack_from("<I", pointers, index * 4)[0]))}
    except (OSError, ValueError, struct.error):
        return set()


def graphics_apis(path: str) -> list[str]:
    try:
        names = imported_dlls(path)
    except (OSError, ValueError, struct.error):
        return []
    return sorted({api for dll, api in _GRAPHICS.items() if dll in names})


def _resource_section(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            image = _Image(handle)
            if image.read(0, 2) != b"MZ":
                return b""
            pe = struct.unpack("<I", image.read(0x3C, 4))[0]
            if image.read(pe, 4) != b"PE\0\0":
                return b""
            sections, optional_size = struct.unpack("<H12xH", image.read(pe + 6, 16))
            table = pe + 24 + optional_size
            for index in range(sections):
                header = image.read(table + index * 40, 40)
                if header[:5] == b".rsrc":
                    raw_size, raw_offset = struct.unpack("<II", header[16:24])
                    return image.read(raw_offset, min(raw_size, _MAX_RESOURCES))
    except (OSError, ValueError, struct.error):
        pass
    return b""


def fixed_file_version(path: str) -> str:
    """Binary FileVersion (VS_FIXEDFILEINFO) as `a.b.c.d`, or '' when the image has none."""
    raw = _resource_section(path)
    start = 0
    while (index := raw.find(_FIXED_SIGNATURE, start)) >= 0:
        if index % 4 == 0 and index + 16 <= len(raw):
            major_minor, build_revision = struct.unpack("<II", raw[index + 8:index + 16])
            return f"{major_minor >> 16}.{major_minor & 0xFFFF}.{build_revision >> 16}.{build_revision & 0xFFFF}"
        start = index + 1
    return ""


def is_wine_builtin(path: str) -> bool:
    """Wine's placeholder DLLs carry this marker at offset 0x40."""
    try:
        with open(path, "rb") as handle:
            handle.seek(0x40)
            return b"Wine builtin DLL" in handle.read(0x10)
    except OSError:
        return False


def file_version(path: str) -> str:
    """The binary file version when present, else the FileVersion string."""
    return fixed_file_version(path) or version_strings(path).get("FileVersion", "")


def version_strings(path: str) -> dict[str, str]:
    """ProductName and friends from the version resource; only the .rsrc section is read."""
    raw = _resource_section(path)
    found: dict[str, str] = {}
    for key in VERSION_KEYS:
        needle = key.encode("utf-16-le") + b"\0\0"
        start = 0
        while (index := raw.find(needle, start)) >= 6:
            header = index - 6
            _length, value_words, kind = struct.unpack("<HHH", raw[header:index])
            value = index + len(needle)
            value += (-(value - header)) % 4
            if kind in (0, 1) and 0 < value_words < 256:
                text = raw[value:value + value_words * 2].decode("utf-16-le", "replace").rstrip("\0").strip()
                if text and (kind == 1 or _VERSION_TEXT.fullmatch(text)):
                    found[key] = text
                break
            start = index + 1
    return found
