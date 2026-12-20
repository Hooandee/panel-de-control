import hashlib
import os
import time
import zipfile
from pathlib import Path

import pytest

from upscalers import mhgu_recomp
from upscalers.games import Installed

INI = "[Upscaler]\n; Temporal upscaling\nFSR = Off\n\nMethod = FSR3\n\nFSRQuality = NativeAA\n\nSharpness = 0.8\n\n[Graphics]\nDrawDistance = 1\n"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def port(tmp_path, monkeypatch):
    root = tmp_path / "Windows-MHGURecomp"
    (root / "data" / "exefs").mkdir(parents=True)
    (root / "data" / "romfs").mkdir()
    (root / "mhgurecomp.exe").write_bytes(b"MZ")
    (root / "mhgurecomp.ini").write_text(INI)
    files = {name: f"{name} bytes".encode() for name in mhgu_recomp.MODULE_FILES}
    archive = tmp_path / "fsr4.zip"
    with zipfile.ZipFile(archive, "w") as package:
        for name, data in files.items():
            package.writestr(f"fsr4/{name}", data)
    monkeypatch.setattr(mhgu_recomp, "MODULE_FILES", {name: _digest(data) for name, data in files.items()})
    monkeypatch.setattr(mhgu_recomp, "MODULE", mhgu_recomp.MODULE.__class__(
        "test", archive.name, _digest(archive.read_bytes()), archive.stat().st_size, ("https://example.invalid/x.zip",)))
    dll = tmp_path / "bin" / "pdc-gpuinfo.dll"
    dll.parent.mkdir()
    dll.write_bytes(b"gpuinfo")
    monkeypatch.setattr(mhgu_recomp, "GPUINFO_DLL", dll)

    class Cache:
        def ensure(self, asset, progress, cancelled):
            return archive

    game = Installed("123", "MHGU Recomp", root, 4, "mhgurecomp.exe", shortcut=True)
    proc = tmp_path / "proc"
    proc.mkdir()
    return root, game, Cache(), str(proc)


def test_enable_keeps_the_players_modules_and_ini_spacing_and_disable_puts_them_back(port):
    root, game, cache, proc = port
    (root / "engine_modules").mkdir()
    (root / "engine_modules" / "enabled.txt").write_text("steam-friends\n")

    mhgu_recomp.enable(game, "quality", cache, proc=proc)

    assert (root / "engine_modules" / "enabled.txt").read_text().splitlines() == ["pdc-gpuinfo", "fsr4", "steam-friends"]
    text = (root / "mhgurecomp.ini").read_text()
    assert "FSR = On\n" in text and "FSRQuality = Quality\n" in text and "Sharpness = 0.8" in text
    status = mhgu_recomp.status(game)
    assert status["state"] == "active" and status["quality"] == "quality"

    # The player changes the quality in the game's own menu after Panel set it.
    (root / "mhgurecomp.ini").write_text(text.replace("FSRQuality = Quality", "FSRQuality = Performance"))
    mhgu_recomp.disable(game, proc=proc)

    assert (root / "engine_modules" / "enabled.txt").read_text().splitlines() == ["steam-friends"]
    assert not (root / "engine_modules" / "fsr4").exists() and not (root / "engine_modules" / "pdc-gpuinfo").exists()
    text = (root / "mhgurecomp.ini").read_text()
    assert "FSR = Off\n" in text and "FSRQuality = Performance\n" in text
    assert mhgu_recomp.status(game)["state"] == "off"


def test_a_fresh_port_is_left_as_it_was(port):
    root, game, cache, proc = port

    mhgu_recomp.enable(game, "performance", cache, proc=proc)
    assert (root / "engine_modules" / "enabled.txt").stat().st_mode & 0o777 == 0o644
    mhgu_recomp.disable(game, proc=proc)

    assert list((root / "engine_modules").iterdir()) == []
    assert (root / "mhgurecomp.ini").read_text() == INI


def test_a_module_folder_panel_did_not_put_there_is_left_alone(port):
    root, game, cache, proc = port
    (root / "engine_modules" / "fsr4").mkdir(parents=True)
    (root / "engine_modules" / "fsr4" / "fsr4.dll").write_bytes(b"someone else's build")

    with pytest.raises(mhgu_recomp.RecompError) as error:
        mhgu_recomp.enable(game, "quality", cache, proc=proc)

    assert error.value.code == "foreign_module"
    assert (root / "engine_modules" / "fsr4" / "fsr4.dll").read_bytes() == b"someone else's build"
    assert (root / "mhgurecomp.ini").read_text() == INI


def test_a_module_the_player_installed_survives_a_quality_change(port):
    root, game, cache, proc = port
    (root / "engine_modules" / "fsr4").mkdir(parents=True)
    for name, digest in mhgu_recomp.MODULE_FILES.items():
        (root / "engine_modules" / "fsr4" / name).write_bytes(f"{name} bytes".encode())
    mhgu_recomp.enable(game, "quality", cache, proc=proc)
    (root / "engine_modules" / "fsr4" / "fsr4.dll").write_bytes(b"the player's newer build")

    with pytest.raises(mhgu_recomp.RecompError) as error:
        mhgu_recomp.enable(game, "performance", cache, proc=proc)

    assert error.value.code == "foreign_module"
    assert (root / "engine_modules" / "fsr4" / "fsr4.dll").read_bytes() == b"the player's newer build"


def test_fsr_goes_back_off_when_the_ini_had_no_such_key(port):
    root, game, cache, proc = port
    (root / "mhgurecomp.ini").write_text("[Graphics]\nDrawDistance = 1\n")

    mhgu_recomp.enable(game, "quality", cache, proc=proc)
    mhgu_recomp.disable(game, proc=proc)

    assert "FSR=Off" in (root / "mhgurecomp.ini").read_text().replace(" ", "")


def test_a_linked_modules_folder_is_never_written_through(port, tmp_path):
    root, game, cache, proc = port
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (root / "engine_modules").symlink_to(elsewhere)

    with pytest.raises(mhgu_recomp.RecompError) as error:
        mhgu_recomp.enable(game, "quality", cache, proc=proc)

    assert error.value.code == "foreign_module"
    assert list(elsewhere.iterdir()) == []


def test_verdict_reads_only_the_last_start_after_the_install(port):
    root, _, _, _ = port
    log = root / "log.txt"
    log.write_text("[fsr4] starting (port 0.23.2)\n[fsr4] first FSR 4.1.2 dispatch recorded\n"
                   "[fsr4] starting (port 0.23.2)\n"
                   "[pdc-gpuinfo] AMD Ryzen Z1 Extreme (RADV PHOENIX) (device 0x15bf): family 0x96 revision 0x1, FSR 4 Lite (RDNA 3 APU)\n"
                   "[fsr4] this loader offers no FSR 4 (4.x) upscaler on this GPU\n")
    assert mhgu_recomp.verdict(root) == {"state": "fsr3", "model": "FSR 4 Lite (RDNA 3 APU)"}

    log.write_text("[fsr4] starting (port 0.23.2)\n[fsr4] first FSR 4.1.2 dispatch recorded\n")
    assert mhgu_recomp.verdict(root) == {"state": "active", "version": "4.1.2"}

    old = time.time() - 3600
    os.utime(log, (old, old))
    assert mhgu_recomp.verdict(root, since=time.time()) == {"state": "not_run"}


def test_the_linux_build_is_told_apart(tmp_path):
    (tmp_path / "mhgurecomp").write_bytes(b"\x7fELF")
    (tmp_path / "mhgugame.so").write_bytes(b"\x7fELF")
    game = Installed("123", "MHGU Recomp", tmp_path, 4, None, shortcut=True, native=True)
    assert mhgu_recomp.status(game) == {"state": "linux_build"}
    assert mhgu_recomp.folder(game) is None


def test_the_pill_names_what_the_port_logged(port):
    root, game, cache, proc = port
    mhgu_recomp.enable(game, "quality", cache, proc=proc)
    (root / "log.txt").write_text(
        "[fsr4] starting (port 0.23.2)\n"
        "[pdc-gpuinfo] AMD Ryzen Z1 Extreme (RADV PHOENIX) (device 0x15bf): family 0x96 revision 0x1, FSR 4 Lite (RDNA 3 APU)\n"
        "[fsr4] FSR 4.1.2 context 1280x720 -> 1920x1080 created in 32 ms\n"
        "[fsr4] first FSR 4.1.2 dispatch recorded\n")

    seen = mhgu_recomp.live(game)
    assert (seen["provider_version"], seen["provider_model"]) == ("4.1.2", "Lite")
    assert seen["resolution"] == {"render": [1280, 720], "output": [1920, 1080]}

    (root / "log.txt").write_text("[fsr4] starting (port 0.23.2)\n[fsr4] this loader offers no FSR 4 (4.x) upscaler on this GPU\n")
    assert mhgu_recomp.live(game)["provider_version"] == "3.1"
