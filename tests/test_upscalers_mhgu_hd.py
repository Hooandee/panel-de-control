import hashlib
import json
import lzma
import os
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from upscalers import mhgu_hd  # noqa: E402

FILES = {"nativeNX/arc/player/a.arc": b"A" * 5000 + b"armor", "nativeNX/eng/arc/resident_eng.arc": b"menu" * 900}


def _chunk(data: bytes) -> bytes:
    # Inno Setup's chunk: its magic, LZMA2's dictionary byte (16: 1 MiB), then the raw LZMA2 stream.
    raw = lzma.compress(data, format=lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA2, "dict_size": 1 << 20}])
    return b"zlb\x1a" + bytes([16]) + raw


@pytest.fixture
def pack(tmp_path, monkeypatch):
    installer = bytearray(b"MZ" + b"\0" * 300)
    files = []
    for target, data in FILES.items():
        chunk = _chunk(data)
        files.append([target, len(installer), len(chunk), len(data)])
        installer += chunk
    installer += b"tail"
    index = {"installer": {"sha256": hashlib.sha256(installer).hexdigest(), "size": len(installer)}, "files": files}
    index_path = tmp_path / "index.json"
    index_path.write_text(json.dumps(index))
    monkeypatch.setattr(mhgu_hd, "INDEX", index_path)
    mhgu_hd._index.cache_clear()
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    archive = downloads / "MHGU HD Pixel Pack 4.0 Installer.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("MHGU HD Pixel Pack 4.0.exe", bytes(installer))
    monkeypatch.setattr(mhgu_hd, "ZIP_SIZE", archive.stat().st_size)
    monkeypatch.setattr(mhgu_hd, "MARGIN", 0)
    root = tmp_path / "Windows-MHGURecomp"
    (root / "mods").mkdir(parents=True)
    yield {"installer": bytes(installer), "archive": archive, "root": root, "downloads": downloads}
    mhgu_hd._index.cache_clear()


def test_installs_the_files_from_the_zip_and_reads_the_ports_log(pack):
    root = pack["root"]
    (root / "mods" / "load_order.txt").write_text("Mine")
    seen = []

    mhgu_hd.install(root, pack["archive"], lambda done, total: seen.append((done, total)), proc=str(root / "noproc"))

    for target, data in FILES.items():
        assert (root / "mods" / "HDPixelPack" / "romfs" / target).read_bytes() == data
    assert (root / "mods" / "load_order.txt").read_text() == "Mine\nHDPixelPack\n"
    assert seen[-1] == (len(pack["installer"]), len(pack["installer"]))
    assert mhgu_hd.status(root)["state"] == "installed" and mhgu_hd.status(root)["log"] == "not_run"
    (root / "log.txt").write_text("[mods] 1 mod(s) loading\n[mods] HDPixelPack: romfs mods/HDPixelPack/romfs\n")
    assert mhgu_hd.status(root)["log"] == "loaded"
    assert not [p for p in (root / "mods").iterdir() if p.name.startswith(".pdc-hd-")]


def test_a_different_installer_leaves_nothing_behind(pack, tmp_path):
    root = pack["root"]
    changed = bytearray(pack["installer"])
    changed[-1] ^= 1
    exe = tmp_path / "other.exe"
    exe.write_bytes(bytes(changed))

    with pytest.raises(mhgu_hd.PackError, match="mismatch"):
        mhgu_hd.install(root, exe, proc=str(root / "noproc"))

    assert sorted(p.name for p in (root / "mods").iterdir()) == []
    assert mhgu_hd.status(root)["state"] == "off"


def test_removing_restores_the_load_order_and_a_folder_panel_did_not_make_is_kept(pack):
    root = pack["root"]
    (root / "mods" / "load_order.txt").write_text("Mine\n")
    mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))

    mhgu_hd.remove(root, proc=str(root / "noproc"))

    assert sorted(os.listdir(root / "mods")) == ["load_order.txt"]
    assert (root / "mods" / "load_order.txt").read_text() == "Mine\n"
    (root / "mods" / "HDPixelPack").mkdir()
    with pytest.raises(mhgu_hd.PackError, match="foreign"):
        mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))


def test_candidates_are_the_downloads_of_the_packs_exact_size(pack):
    (pack["downloads"] / "partial.zip").write_bytes(b"x" * 10)
    (pack["downloads"] / "MHGU HD Pixel Pack 4.0.exe").write_bytes(pack["installer"])

    found = {Path(c["path"]).name for c in mhgu_hd.candidates([pack["downloads"]])}

    assert found == {"MHGU HD Pixel Pack 4.0 Installer.zip", "MHGU HD Pixel Pack 4.0.exe"}


def test_the_shipped_index_points_inside_the_installer():
    mhgu_hd._index.cache_clear()
    index = mhgu_hd._index()
    size = index["installer"]["size"]
    assert len(index["files"]) > 9000
    assert all(not Path(target).is_absolute() and ".." not in Path(target).parts and 0 < offset and offset + length <= size
               for target, offset, length, _ in index["files"])


def test_staging_left_by_a_restart_mid_extraction_is_swept(pack):
    root = pack["root"]
    orphan = root / "mods" / ".pdc-hd-abc123"
    (orphan / "HDPixelPack").mkdir(parents=True)

    mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))

    assert not orphan.exists()


@pytest.mark.parametrize("order", ["Música HD\r\n".encode("cp1252"), "Mine\n".encode("utf-16"), b"\xef\xbb\xbfMine\r\nOther\r\n"])
def test_the_players_load_order_keeps_every_byte(pack, order):
    root = pack["root"]
    (root / "mods" / "load_order.txt").write_bytes(order)

    mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))
    mhgu_hd.remove(root, proc=str(root / "noproc"))

    assert (root / "mods" / "load_order.txt").read_bytes() == order


def test_a_damaged_download_is_not_offered_again_until_it_changes(pack):
    archive, root = pack["archive"], pack["root"]
    data = bytearray(archive.read_bytes())
    data[len(data) // 2] ^= 0xFF
    archive.write_bytes(data)
    assert mhgu_hd.candidates([pack["downloads"]])

    with pytest.raises(mhgu_hd.PackError, match="mismatch"):
        mhgu_hd.install(root, archive, proc=str(root / "noproc"))

    assert mhgu_hd.candidates([pack["downloads"]]) == []
    os.utime(archive, ns=(1, 1))
    assert mhgu_hd.candidates([pack["downloads"]])


def test_a_failure_while_placing_puts_the_previous_state_back(pack, monkeypatch):
    root, mods = pack["root"], pack["root"] / "mods"
    (mods / "load_order.txt").write_bytes(b"Mine\n")

    def full(path, data):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patched:
        patched.setattr(mhgu_hd.ownership, "replace_bytes", full)
        with pytest.raises(mhgu_hd.PackError, match="space"):
            mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))

    assert os.listdir(mods) == ["load_order.txt"]
    assert mhgu_hd.status(root)["state"] == "off"


def test_the_space_check_counts_whole_clusters(pack, monkeypatch):
    root = pack["root"]
    monkeypatch.setattr(mhgu_hd.os, "statvfs", lambda _: type("Drive", (), {"f_frsize": 128 * 1024})())
    monkeypatch.setattr(mhgu_hd.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 200 * 1024})())

    with pytest.raises(mhgu_hd.PackError, match="space"):
        mhgu_hd.install(root, pack["archive"], proc=str(root / "noproc"))


def test_cancelling_leaves_nothing_behind(pack):
    root, seen = pack["root"], []

    with pytest.raises(mhgu_hd.PackError, match="cancelled"):
        mhgu_hd.install(root, pack["archive"], lambda done, _: seen.append(done), lambda: len(seen) > 3, proc=str(root / "noproc"))

    assert list((root / "mods").iterdir()) == []
