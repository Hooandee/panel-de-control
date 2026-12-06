import os
from pathlib import Path

from upscalers.service import UpscalerService

APPID = "489830"
PLUGINS = "Data/SKSE/Plugins"
FEATURE = "Data/Shaders/Features/Upscaling.ini"


def _write(path: Path, contents: bytes = b"fixture", *, at: float | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    if at is not None:
        os.utime(path, (at, at))
    return path


def test_skyrim_game_card_distinguishes_files_from_the_current_proton_launch(tmp_path, monkeypatch):
    from upscalers import skyrim

    steam = tmp_path / ".local/share/Steam/steamapps"
    _write(steam / f"appmanifest_{APPID}.acf", b'"AppState" {"appid" "489830" "name" "Skyrim" "installdir" "Skyrim Special Edition" "StateFlags" "4"}')
    game = steam / "common/Skyrim Special Edition"
    _write(game / "SkyrimSE.exe", b"MZ" + b"\0" * 64)
    monkeypatch.setattr(skyrim.pe, "fixed_file_version", lambda exe: "1.7.104.0")
    prefix = steam / f"compatdata/{APPID}/pfx"
    logs = prefix / "drive_c/users/steamuser/Documents/My Games/Skyrim Special Edition/SKSE"
    logs.mkdir(parents=True)
    proc = tmp_path / "proc"
    service = UpscalerService(str(tmp_path), str(tmp_path / "state"), "rdna3", proc=str(proc))

    def status():
        return service.game(APPID)["skyrim_upscaling"]

    assert status()["status"] == "missing"
    _write(game / PLUGINS / "CommunityShaders.dll")
    assert status()["status"] == "missing"
    for relative in (FEATURE, "skse64_loader.exe", "skse64_1_7_104.dll", f"{PLUGINS}/EngineFixes.dll"):
        _write(game / relative)
    assert status() == {"status": "not_loaded", "missing_dependencies": ["address_library"], "running": False}
    database = _write(game / PLUGINS / "versionlib-1-7-104-0.bin")
    assert status() == {"status": "not_loaded", "missing_dependencies": [], "running": False}

    started = 1_800_000_000
    monkeypatch.setattr(skyrim.os, "sysconf", lambda name: 100)
    _write(proc / "stat", f"btime {started - 1}\n".encode())
    process = proc / "282"
    _write(process / "comm", b"Main\n")
    _write(process / "cmdline", rb"S:\steamapps\common\Skyrim Special Edition\SkyrimSE.exe" + b"\0")
    _write(process / "stat", ("282 (SkyrimSE.exe) S " + "0 " * 18 + "100\n").encode())
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix}/") + b"\0")
    _write(process / "maps", os.fsencode(f"100-200 r-xp 0 00:01 1 {game / 'SkyrimSE.exe'}\n"))

    def write_logs(launch, cs_marker, log_mtime):
        filetime = (launch + 11644473600) * 10_000_000
        _write(logs / "skse64.log", (
            f"SKSE64 runtime: initialize (version = 2.3.1 01070680 {filetime:016X}, os = 6.2 (9200))\n"
            "plugin CommunityShaders.dll (00000001 CommunityShaders 02000030) loaded correctly (handle 1)\n"
            "plugin EngineFixes.dll (00000001 EngineFixes 07000000) loaded correctly (handle 2)\n"
        ).encode(), at=log_mtime)
        _write(logs / "CommunityShaders.log", cs_marker, at=log_mtime)

    marker = b"[17:00:00.010] [ 372 ] [I] [Upscaling] Installed hooks\n"
    write_logs(started - 60, marker, started + 1)
    assert status()["status"] == "not_loaded"
    write_logs(started + 1, b"[17:00:00.010] [ 372 ] [I] Loading Feature: 'Upscaling'\n", started + 1)
    assert status()["status"] == "not_loaded"
    write_logs(started + 1, marker, started + 1)
    os.utime(logs / "CommunityShaders.log", (started - 1, started - 1))
    assert status()["status"] == "not_loaded"
    write_logs(started + 1, marker, started + 1)
    assert status() == {"status": "loaded", "missing_dependencies": [], "running": True}
    assert service.compatibility([APPID])[APPID]["skyrim_upscaling"] == status()
    assert service.diagnose(APPID)["skyrim_upscaling"] == status()

    database.unlink()
    assert status()["status"] == "not_loaded"
    _write(database)
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix.parent.parent / 'other/pfx'}") + b"\0")
    assert status()["status"] == "not_loaded"
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix}/") + b"\0")
    (process / "cmdline").unlink()
    assert status()["running"] is False
    assert status()["status"] == "not_loaded"
