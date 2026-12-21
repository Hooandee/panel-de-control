#!/usr/bin/env python3
"""Build py_modules/upscalers/mhgu_hd_pack.json from PixelCover's MHGU HD Pixel Pack 4.0 installer.

Usage: build-mhgu-hd-index.py <installer.exe> <innoextract-output-dir>

The output dir comes from `innoextract --collisions rename` (a 1.10 development build: 1.9 can't read Inno Setup
6.4). Inno Setup stores every file in its own LZMA2 chunk, so the index only records where each chunk starts:
Panel then reads the installer straight out of the user's download without running or unpacking it, and checks the
whole installer's SHA-256 before it puts anything in place.
"""

import hashlib
import json
import lzma
import mmap
import sys
from pathlib import Path

MAGIC = b"zlb\x1a"
TEXTURES = "app/HD Textures v4/romfs"
UI = "app/HD UI v4/romfs"
# The HD UI variant for Xbox-style buttons with HD icons; innoextract numbers the installer's components in order.
UI_VARIANT = "$4"
# loc/arc/resident.arc is picked by the installer's language; the port runs the game in English.
LOC = "#HDUI\\English"


def chunk(m, offset: int, end: int) -> bytes:
    prop = m[offset + 4]
    dict_size = (2 | (prop & 1)) << (prop // 2 + 11)
    decoder = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA2, "dict_size": dict_size}])
    return decoder.decompress(m[offset + 5:end])


def wanted(root: Path) -> dict[str, Path]:
    files: dict[str, tuple[int, Path]] = {}
    for base, priority_of in ((root / TEXTURES, lambda _name: 1), (root / UI, None)):
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            relative = path.relative_to(base).as_posix()
            if priority_of:
                files[relative] = (1, path)
                continue
            name = path.name
            if UI_VARIANT in name:
                target, priority = relative.split(UI_VARIANT)[0], 3
            elif name.endswith(LOC):
                target, priority = relative.split("#")[0], 3
            elif "$" in name or "#" in name:
                continue
            else:
                target, priority = relative, 2
            if files.get(target, (0,))[0] < priority:
                files[target] = (priority, path)
    return {target: path for target, (_priority, path) in files.items()}


def main(installer: str, extracted: str) -> None:
    with open(installer, "rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as m:
        starts = []
        found = m.find(MAGIC)
        while found != -1:
            starts.append(found)
            found = m.find(MAGIC, found + 1)
        chunks: dict[str, tuple[int, int, int]] = {}
        for offset, end in zip(starts, [*starts[1:], len(m)]):
            try:
                data = chunk(m, offset, end)
            except lzma.LZMAError:
                continue
            chunks.setdefault(hashlib.sha256(data).hexdigest(), (offset, end - offset, len(data)))
        digest = hashlib.sha256()
        for start in range(0, len(m), 1 << 24):
            digest.update(m[start:start + (1 << 24)])
        files = []
        for target, path in sorted(wanted(Path(extracted)).items()):
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            if sha not in chunks:
                raise SystemExit(f"no chunk holds {target}")
            files.append([target, *chunks[sha]])
        index = {"installer": {"sha256": digest.hexdigest(), "size": len(m)}, "files": files}
    out = Path(__file__).resolve().parents[1] / "py_modules" / "upscalers" / "mhgu_hd_pack.json"
    out.write_text(json.dumps(index, separators=(",", ":")) + "\n")
    print(f"{len(files)} files -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
