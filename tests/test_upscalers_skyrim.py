import json
import os
from dataclasses import replace

import pytest
from pathlib import Path

from test_upscalers import fake_catalog, steam  # noqa: F401

from upscalers import catalog, skyrim
from upscalers.service import UpscalerError, UpscalerService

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
    assert status() == {"status": "not_loaded", "missing_dependencies": ["engine_fixes", "address_library"], "running": False}
    database = _write(game / PLUGINS / "versionlib-1-7-104-0.bin")
    assert status()["missing_dependencies"] == ["engine_fixes"]
    _write(game / "d3dx9_42.dll")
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


def test_skyrim_lite_selects_dlss_and_reverts_only_its_setting(tmp_path, fake_catalog, steam, monkeypatch):  # noqa: F811
    home, installed = steam
    proc = tmp_path / "proc"
    manifest = home / ".local/share/Steam/steamapps/appmanifest_292030.acf"
    manifest.with_name("appmanifest_489830.acf").write_text(manifest.read_text().replace("292030", APPID))
    manifest.unlink()
    _write(installed / "SkyrimSE.exe", b"MZ" + b"\0" * 8192)
    for name in (FEATURE, "skse64_loader.exe", "skse64_1_7_104.dll", "d3dx9_42.dll", f"{PLUGINS}/EngineFixes.dll",
                 f"{PLUGINS}/CommunityShaders.dll", f"{PLUGINS}/versionlib-1-7-104-0.bin"):
        _write(installed / name)
    monkeypatch.setattr(skyrim.pe, "fixed_file_version", lambda exe: "1.7.104.0")
    monkeypatch.setattr(skyrim, "proton_dependencies", lambda target: [])
    build = "fsr-4.1.2-beta"
    catalog.BUILDS[build] = replace(catalog.BUILDS["fsr-test"], id=build)
    settings = installed / PLUGINS / "CommunityShaders/SettingsUser.json"
    initial = {"Upscaling": {"upscaleMethod": 2, "qualityMode": 3, "upscaleMethodNoDLSS": 2}, "Menu": {"show": True}}
    _write(settings, json.dumps(initial).encode())
    service = UpscalerService(str(home), str(fake_catalog), "rdna2", proc=str(proc))
    lite = {"build": build, "model": "lite"}

    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, lite)
    applied = json.loads(settings.read_text())
    assert applied == {**initial, "Upscaling": {**initial["Upscaling"], "upscaleMethod": 3, "qualityMode": 1}}
    applied["Upscaling"]["qualityMode"] = 2
    settings.write_text(json.dumps(applied))
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=False)
    assert json.loads(settings.read_text()) == {**initial, "Upscaling": {**initial["Upscaling"], "qualityMode": 2}}

    service.install(APPID, lite)
    service.configure(APPID, {"model": "full"})
    assert json.loads(settings.read_text())["Upscaling"]["upscaleMethod"] == 2
    service.configure(APPID, {"model": "lite"})
    assert json.loads(settings.read_text())["Upscaling"]["upscaleMethod"] == 3
    manual = json.loads(settings.read_text())
    manual["Upscaling"]["upscaleMethod"] = 1
    settings.write_text(json.dumps(manual))
    service.install(APPID, lite)
    assert json.loads(settings.read_text()) == manual
    service.uninstall(APPID)
    assert json.loads(settings.read_text()) == {**manual, "Upscaling": {**manual["Upscaling"], "qualityMode": 2}}

    settings.unlink()
    service.install(APPID, lite)
    assert json.loads(settings.read_text()) == {"Upscaling": {"upscaleMethod": 3, "qualityMode": 1}}
    service.uninstall(APPID)
    assert not settings.exists()

    result = service.install(APPID, lite)
    assert result["wrappers"] == [skyrim.SKSE_WRAPPER]
    assert {"dxgi=n,b", "d3dcompiler_47=n,b", "msvcp140=n,b"} <= set(result["overrides"])
    previous = service.game(APPID)["install"]
    settings.write_text("{invalid")
    with pytest.raises(UpscalerError, match="recipe_files_invalid"):
        service.install(APPID, lite)
    assert settings.read_text() == "{invalid"
    assert service.game(APPID)["install"] == previous

    enabled = {"Upscaling": {"upscaleMethod": 3, "qualityMode": 1}}
    settings.write_text(json.dumps(enabled))
    checkpoint = service.begin_scaler_transition(APPID)
    with monkeypatch.context() as patched:
        def no_space(path, data):
            raise OSError("no space")
        patched.setattr(skyrim, "atomic_json_save", no_space)
        with pytest.raises(UpscalerError, match="recipe_files_invalid"):
            service.install(APPID, lite)
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    assert json.loads(settings.read_text()) == enabled
    assert service.game(APPID)["install"]["options"]["model"] == "lite"
