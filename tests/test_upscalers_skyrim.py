import errno
import json
import os
import struct
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from test_upscalers import APPID as WITCHER_APPID
from test_upscalers import fake_catalog, steam  # noqa: F401

from upscalers import catalog, game_config, games, ini, recipe_catalog, skyrim
from upscalers.service import UpscalerError, UpscalerService

APPID = "489830"
PLUGINS = "Data/SKSE/Plugins"
FEATURE = "Data/Shaders/Features/Upscaling.ini"
BUILD = "fsr-4.1.2-beta"
SETTINGS = f"{PLUGINS}/CommunityShaders/SettingsUser.json"


def _write(path: Path, contents: bytes = b"fixture", *, at: float | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    if at is not None:
        os.utime(path, (at, at))
    return path


def test_skyrim_game_card_distinguishes_files_from_the_current_proton_launch(tmp_path, monkeypatch):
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
    assert status() == {"status": "not_loaded", "missing_dependencies": ["engine_fixes", "address_library"],
                        "running": False, "loaded_components": [], "install_ready": False}
    database_bytes = struct.pack("<5I64s4I", 5, 1, 7, 104, 0, b"SkyrimSE.exe", 8, 0, 1, 0x1000)
    database = _write(game / PLUGINS / "versionlib-1-7-104-0.bin", database_bytes)
    assert status()["missing_dependencies"] == ["engine_fixes"]
    _write(game / "d3dx9_42.dll")
    assert status() == {"status": "not_loaded", "missing_dependencies": [], "running": False, "loaded_components": [], "install_ready": True}

    started = 1_800_000_000
    monkeypatch.setattr(skyrim.os, "sysconf", lambda name: 100)
    _write(proc / "stat", f"btime {started - 1}\n".encode())
    process = proc / "282"
    _write(process / "comm", b"Main\n")
    _write(process / "cmdline", rb"S:\steamapps\common\Skyrim Special Edition\SkyrimSE.exe" + b"\0")
    _write(process / "stat", ("282 (SkyrimSE.exe) S " + "0 " * 18 + "100\n").encode())
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix}/") + b"\0")
    executable_map = os.fsencode(f"100-200 r-xp 0 00:01 1 {game / 'SkyrimSE.exe'}\n")
    preloader_map = os.fsencode(f"200-300 r-xp 0 00:01 2 {game / 'd3dx9_42.dll'}\n")
    _write(process / "maps", executable_map)

    def write_logs(launch, shader_event, log_mtime, *, shaders=True, engine=True, shader_time=None):
        filetime = (launch + 11644473600) * 10_000_000
        shader_time = datetime.fromtimestamp(shader_time if shader_time is not None else launch).strftime("%H:%M:%S")
        skse_plugins = (
            ("plugin CommunityShaders.dll (00000001 CommunityShaders 02000030) loaded correctly (handle 1)\n"
             if shaders else "plugin CommunityShaders.dll (00000001 CommunityShaders 02000030) couldn't load plugin 998 (handle 1)\n")
            + ("plugin EngineFixes.dll (00000001 EngineFixes 07000000) loaded correctly (handle 2)\n" if engine else "")
        )
        _write(logs / "skse64.log", (
            f"SKSE64 runtime: initialize (version = 2.3.1 01070680 {filetime:016X}, os = 6.2 (9200))\n"
            'preloading plugin "EngineFixes"\n'
            f"{skse_plugins}init complete\n"
        ).encode(), at=log_mtime)
        _write(logs / "CommunityShaders.log", (
            f"[{shader_time}.010] [ 372 ] [I] CommunityShaders v2-0-3-0\n"
            f"[{shader_time}.030] [ 372 ] [I] {shader_event}\n"
        ).encode(), at=log_mtime)

    marker = "[Upscaling] Installed hooks"
    write_logs(started - 60, marker, started + 2)
    assert status()["loaded_components"] == []
    write_logs(started + 1, marker, started + 2, shader_time=started - 60)
    assert set(status()["loaded_components"]) == {"skse", "community_shaders", "engine_fixes"}
    write_logs(started + 1, "Loading Feature: 'Upscaling'", started + 2, shaders=False)
    assert set(status()["loaded_components"]) == {"skse", "engine_fixes"}
    for engine_time, address_library in ((started - 1, set()), (started + 1, {"address_library"})):
        _write(logs / "EngineFixes.log", (
            f"[{datetime.fromtimestamp(engine_time).isoformat(sep=' ')}.010][form_caching.h  :208 ][I]: "
            "installed form caching patch\n"
        ).encode(), at=started + 2)
        assert set(status()["loaded_components"]) == {"skse", "engine_fixes"} | address_library
    (logs / "EngineFixes.log").unlink()
    write_logs(started + 1, marker, started + 2, engine=False)
    assert set(status()["loaded_components"]) == {"skse", "community_shaders", "upscaling", "address_library"}
    os.utime(logs / "CommunityShaders.log", (started - 1, started - 1))
    assert set(status()["loaded_components"]) == {"skse", "community_shaders"}
    write_logs(started + 1, marker, started + 2)
    preloader_log = (
        b"skse64 plugin preloader - d3dx9_42\r\n"
        b"exe path: S:\\steamapps\\common\\Skyrim Special Edition\\SkyrimSE.exe\r\n"
        b"loaded into SkyrimSE.exe or SkyrimVR.exe, proxying SkyrimSE d3dx9_42 funcs and registering preload hook\r\n"
        b"success\r\n"
        b"hook triggered, loading skse plugins\r\nloader finished\r\n"
    )
    loaded_without_preloader = {"community_shaders", "upscaling", "skse", "address_library", "engine_fixes"}
    _write(game / "d3dx9_42.log", preloader_log, at=started + 2)
    assert set(status()["loaded_components"]) == loaded_without_preloader
    _write(process / "maps", executable_map + preloader_map)
    _write(game / "d3dx9_42.log", preloader_log, at=started - 1)
    assert set(status()["loaded_components"]) == loaded_without_preloader
    _write(game / "d3dx9_42.log", preloader_log.split(b"hook triggered")[0], at=started + 2)
    assert set(status()["loaded_components"]) == loaded_without_preloader
    _write(game / "d3dx9_42.log", preloader_log, at=started + 2)
    current = status()
    assert current["status"] == "loaded"
    assert set(current["loaded_components"]) == loaded_without_preloader | {"preloader"}
    assert service.diagnose(APPID)["skyrim_upscaling"] == status()

    _write(database, b"wrong file")
    assert set(status()["loaded_components"]) == (loaded_without_preloader - {"address_library"}) | {"preloader"}
    database.unlink()
    assert status()["status"] == "not_loaded"
    _write(database, database_bytes)
    (game / FEATURE).unlink()
    assert status()["status"] == "missing"
    assert set(status()["loaded_components"]) == loaded_without_preloader | {"preloader"}
    _write(game / FEATURE)
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix.parent.parent / 'other/pfx'}") + b"\0")
    assert status()["status"] == "not_loaded"
    assert status()["loaded_components"] == []
    _write(process / "environ", os.fsencode(f"WINEPREFIX={prefix}/") + b"\0")
    (process / "cmdline").unlink()
    assert status()["running"] is False
    assert status()["status"] == "not_loaded"
    assert status()["loaded_components"] == []


@pytest.fixture
def skyrim_install(tmp_path, fake_catalog, steam, monkeypatch):  # noqa: F811
    home, witcher = steam
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    monkeypatch.setattr(recipe_catalog.host_platform, "machine", lambda: "x86_64")
    manifest = home / f".local/share/Steam/steamapps/appmanifest_{APPID}.acf"
    manifest.write_text('"AppState" {"appid" "489830" "name" "Skyrim" "installdir" "Skyrim Special Edition" "StateFlags" "4"}')
    installed = witcher.with_name("Skyrim Special Edition")
    _write(installed / "SkyrimSE.exe", b"MZ" + b"\0" * 8192)
    for name in (FEATURE, "skse64_loader.exe", "skse64_1_7_104.dll", "d3dx9_42.dll", f"{PLUGINS}/EngineFixes.dll",
                 f"{PLUGINS}/CommunityShaders.dll", f"{PLUGINS}/versionlib-1-7-104-0.bin"):
        _write(installed / name)
    monkeypatch.setattr(skyrim.pe, "fixed_file_version", lambda exe: "1.7.104.0")
    monkeypatch.setattr(skyrim, "proton_dependencies", lambda target: [])
    base = catalog.BUILDS["fsr-test"]
    monkeypatch.setitem(catalog.BUILDS, BUILD, replace(
        base, id=BUILD, ini={"Upscalers.Dx11Upscaler": "fsr31_12"},
        models=(("lite", {"FSR.Fsr4GpuSupport": "4"}), ("full", {"FSR.Fsr4GpuSupport": "2"})),
    ))
    monkeypatch.setitem(catalog.BUILDS, "xess", replace(
        base, id="xess", family="xess", ini={"Upscalers.Dx11Upscaler": "xess_12"},
    ))
    return UpscalerService(str(home), str(fake_catalog), "rdna2", proc=str(tmp_path / "proc")), installed


def test_skyrim_switches_models_and_reverts_only_its_settings(skyrim_install, monkeypatch):
    service, installed = skyrim_install
    settings = installed / SETTINGS
    initial = {"Upscaling": {"upscaleMethod": 2, "qualityMode": 3, "upscaleMethodNoDLSS": 2}, "Menu": {"show": True}}
    _write(settings, json.dumps(initial).encode())
    lite = {"build": BUILD, "model": "lite"}

    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, lite)
    applied = json.loads(settings.read_text())
    assert applied == {**initial, "Replace Original Shaders": {"Lighting": False},
                       "Upscaling": {**initial["Upscaling"], "upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0}}
    applied["Upscaling"]["qualityMode"] = 2
    settings.write_text(json.dumps(applied))
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=False)
    assert json.loads(settings.read_text()) == {**initial, "Upscaling": {**initial["Upscaling"], "qualityMode": 2}}

    service.install(APPID, lite)
    service.configure(APPID, {"model": "full"})
    assert json.loads(settings.read_text())["Upscaling"]["upscaleMethod"] == 3
    assert ini.read((installed / "OptiScaler.ini").read_text(), "FSR.Fsr4Model") == "auto"
    service.configure(APPID, {"model": "lite"})
    assert json.loads(settings.read_text())["Upscaling"]["upscaleMethod"] == 3
    manual = json.loads(settings.read_text())
    manual["Upscaling"]["upscaleMethod"] = 1
    settings.write_text(json.dumps(manual))
    service.install(APPID, lite)
    assert json.loads(settings.read_text()) == manual
    service.uninstall(APPID)
    manual["Upscaling"].pop("frameGenerationMode")
    manual.pop("Replace Original Shaders")
    assert json.loads(settings.read_text()) == {**manual, "Upscaling": {**manual["Upscaling"], "qualityMode": 2}}

    settings.unlink()
    service.install(APPID, lite)
    assert json.loads(settings.read_text()) == {
        "Upscaling": {"upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0},
        "Replace Original Shaders": {"Lighting": False},
    }
    service.uninstall(APPID)
    assert not settings.exists()

    result = service.install(APPID, lite)
    assert result["env"]["PDC_LAUNCH_EXE"] == "SkyrimSELauncher.exe:skse64_loader.exe"
    assert Path(result["wrappers"][0]).name == "pdc-launch-exe"
    assert {"dxgi=n,b", "d3dcompiler_47=n,b", "msvcp140=n,b"} <= set(result["overrides"])
    previous = service.game(APPID)["install"]
    settings.write_text("{invalid")
    with pytest.raises(UpscalerError, match="recipe_files_invalid"):
        service.install(APPID, lite)
    assert settings.read_text() == "{invalid"
    assert service.game(APPID)["install"] == previous

    enabled = {"Upscaling": {"upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0},
               "Replace Original Shaders": {"Lighting": False}}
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



@pytest.mark.parametrize(("build", "model", "dx11", "fsr4_model", "gpu_support"), [
    (BUILD, None, "ffx_12", "3", "4"),
    (BUILD, "lite", "ffx_12", "3", "4"),
    (BUILD, "full", "ffx_12", "auto", "2"),
    ("xess", None, "xess_12", None, None),
])
def test_skyrim_configures_the_dlss_input_for_each_optiscaler_build(skyrim_install, build, model, dx11, fsr4_model, gpu_support):
    service, game = skyrim_install
    result = service.install(APPID, {"build": build, "model": model})
    assert result["env"]["PDC_LAUNCH_EXE"] == "SkyrimSELauncher.exe:skse64_loader.exe"
    assert Path(result["wrappers"][0]).name == "pdc-launch-exe"
    assert {"d3dcompiler_47=n,b", "msvcp140=n,b"} <= set(result["overrides"])
    assert json.loads((game / SETTINGS).read_text()) == {
        "Upscaling": {"upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0},
        "Replace Original Shaders": {"Lighting": False},
    }
    values = (game / "OptiScaler.ini").read_text()
    assert ini.read(values, "Upscalers.Dx11Upscaler") == dx11
    assert ini.read(values, "Spoofing.Dxgi") == "true"
    assert ini.read(values, "Spoofing.StreamlineSpoofing") == "true"
    assert ini.read(values, "FSR.Fsr4Model") == fsr4_model
    assert ini.read(values, "FSR.Fsr4GpuSupport") == gpu_support
    checkpoint = service.begin_scaler_transition(APPID)
    assert checkpoint["restore"]["wrappers"] == result["wrappers"]
    service.finish_scaler_transition(APPID, checkpoint["token"])


def test_skyrim_full_checks_dependencies_before_replacing_an_install(skyrim_install):
    service, game = skyrim_install
    service.install(APPID, {"build": BUILD, "model": "lite"})
    original = (game / SETTINGS).read_bytes()
    (game / "skse64_loader.exe").unlink()

    with pytest.raises(UpscalerError, match="skyrim_dependencies"):
        service.install(APPID, {"build": BUILD, "model": "full"})

    assert (game / SETTINGS).read_bytes() == original
    assert service.game(APPID)["install"]["options"]["model"] == "lite"


@pytest.mark.parametrize(("occupied", "requested", "proxy"), [
    ("", None, "winmm.dll"),
    ("WINMM.DLL", None, "version.dll"),
    ("dbghelp.dll", "dbghelp.dll", "winmm.dll"),
])
def test_skyrim_keeps_external_graphics_proxies(skyrim_install, occupied, requested, proxy):
    service, game = skyrim_install
    originals = {"dxgi.dll": b"ReShade", "D3D11.DLL": b"ENB"}
    if occupied:
        originals[occupied] = b"another loader"
    for name, payload in originals.items():
        _write(game / name, payload)

    for _ in range(2):
        result = service.install(APPID, {"build": BUILD, "proxy": requested})
        assert result["overrides"][0] == f"{Path(proxy).stem}=n,b"
        assert (game / proxy).read_bytes() == b"injector"
        assert {name: (game / name).read_bytes() for name in originals} == originals

    assert service.uninstall(APPID)["kept"] == []
    assert not (game / proxy).exists()
    assert {name: (game / name).read_bytes() for name in originals} == originals


@pytest.mark.parametrize("conflict", ["occupied alternatives", "d3d11.dll", "version.dll"])
def test_skyrim_checks_graphics_collisions_before_removing_the_current_install(skyrim_install, fake_catalog, conflict):  # noqa: F811
    service, game = skyrim_install
    service.install(APPID, {"build": BUILD})
    _write(game / "d3d11.dll", b"ENB")
    if conflict == "occupied alternatives":
        _write(game / "winmm.dll", b"external winmm")
        _write(game / "version.dll", b"external version")
    else:
        _write(game / conflict, b"external DLL")
        archive = catalog.ASSETS[catalog.OPTISCALER_ARCHIVE]
        _write(fake_catalog / "cache" / archive.sha256 / "unpacked" / conflict, b"package DLL")
    before = {path: path.read_bytes() for path in game.rglob("*") if path.is_file()}

    with pytest.raises(UpscalerError, match="dll_conflict"):
        service.install(APPID, {"build": BUILD})

    assert {path: path.read_bytes() for path in game.rglob("*") if path.is_file()} == before


def test_skyrim_reinstall_releases_its_old_override_without_deleting_the_replaced_proxy(skyrim_install):
    service, game = skyrim_install
    _write(game / "dxgi.dll", b"ReShade")
    service.install(APPID, {"build": BUILD})
    service.record_added_args(APPID, [], ["winmm=n,b"], [])
    manifest_file = game / games.MANIFEST_DIR / "manifest.json"
    manifest = json.loads(manifest_file.read_text())
    manifest["owned"] = ["winmm.dll"]
    manifest_file.write_text(json.dumps(manifest))
    (game / "winmm.dll").chmod(0o644)
    _write(game / "winmm.dll", b"new external loader")

    result = service.install(APPID, {"build": BUILD, "model": "full"})

    assert result["removed_overrides"] == ["winmm=n,b"]
    assert result["overrides"][0] == "version=n,b"
    assert service.uninstall(APPID)["kept"] == []
    assert (game / "dxgi.dll").read_bytes() == b"ReShade"
    assert (game / "winmm.dll").read_bytes() == b"new external loader"
    assert not (game / "version.dll").exists()


def test_a_non_skyrim_game_keeps_its_dxgi_install_and_ownership_rules(skyrim_install, steam):  # noqa: F811
    service, _ = skyrim_install
    _, witcher = steam
    target = witcher / "bin/x64_dx12"
    dxgi = _write(target / "dxgi.dll", b"original Witcher dxgi")

    result = service.install(WITCHER_APPID, {"build": BUILD, "model": "lite"})

    assert result["overrides"] == ["dxgi=n,b"]
    assert dxgi.read_bytes() == b"injector"
    assert "wrappers" not in result
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4Model") is None
    manifest_file = target / games.MANIFEST_DIR / "manifest.json"
    manifest = json.loads(manifest_file.read_text())
    manifest["owned"] = ["dxgi.dll"]
    manifest_file.write_text(json.dumps(manifest))
    _write(dxgi, b"mod rewrote its own dxgi")
    settings = _write(witcher / SETTINGS, b'{"Upscaling": {"upscaleMethod": 3}}')
    service._game_state(WITCHER_APPID)["install"]["skyrim_settings"] = {
        "exists": True, "section": True, "values": {"upscaleMethod": 1},
    }
    assert service.uninstall(WITCHER_APPID)["kept"] == []
    assert dxgi.read_bytes() == b"original Witcher dxgi"
    assert json.loads(settings.read_text()) == {"Upscaling": {"upscaleMethod": 3}}


def test_a_non_steam_shortcut_identified_as_skyrim_keeps_its_normal_launch(skyrim_install, monkeypatch):
    service, game = skyrim_install
    shortcut_appid = "4089790534"
    found = service._find(APPID)
    assert found is not None
    shortcut = replace(found, appid=shortcut_appid, shortcut=True, exe="SkyrimSE.exe")
    monkeypatch.setattr(service, "_find", lambda appid, *args: shortcut if appid == shortcut_appid else None)
    service.set_identity(shortcut_appid, int(APPID), "Skyrim Special Edition")
    dxgi = _write(game / "dxgi.dll", b"external dxgi")

    result = service.install(shortcut_appid, {"build": BUILD})

    assert result["overrides"] == ["dxgi=n,b"]
    assert dxgi.read_bytes() == b"injector"
    assert "wrappers" not in result
    assert not (game / SETTINGS).exists()
    assert "skyrim_upscaling" not in service.game(shortcut_appid)
    assert not json.loads((game / games.MANIFEST_DIR / "manifest.json").read_text()).get("read_only")
    values = (game / "OptiScaler.ini").read_text()
    assert ini.read(values, "Upscalers.Dx11Upscaler") == "fsr31_12"
    assert ini.read(values, "Spoofing.Dxgi") != "true"
    assert ini.read(values, "FSR.Fsr4Model") is None


def test_a_non_skyrim_rollback_ignores_skyrim_settings(skyrim_install, steam):  # noqa: F811
    service, _ = skyrim_install
    _, witcher = steam
    original = {"Upscaling": {"upscaleMethod": 3}}
    settings = _write(witcher / SETTINGS, json.dumps(original).encode())
    transition = service.begin_scaler_transition(WITCHER_APPID)
    pending = service.scaler_transitions.pending(WITCHER_APPID)
    pending["skyrim_settings"] = {
        "before": {"exists": True, "section": True, "values": {"upscaleMethod": 2}},
        "after": {"upscaleMethod": 3},
    }
    service.scaler_transitions._save(pending)

    service.finish_scaler_transition(WITCHER_APPID, transition["token"], rollback=True)

    assert json.loads(settings.read_text()) == original


def test_skyrim_rollback_requests_launch_cleanup_when_it_only_added_skse(skyrim_install):
    service, game = skyrim_install
    transition = service.begin_scaler_transition(APPID)
    service.install(APPID, {"build": BUILD, "model": "full"})
    service.record_added_args(APPID, [], [], [])

    result = service.finish_scaler_transition(APPID, transition["token"], rollback=True)

    assert result == {"overrides": [], "args": [], "env": {}, "removed_overrides": [], "removed_args": []}
    assert not (game / SETTINGS).exists()


def test_skyrim_installs_staged_dependencies_before_checking_the_game_files(skyrim_install, monkeypatch):
    service, game = skyrim_install
    names = (FEATURE, "skse64_loader.exe", "skse64_1_7_104.dll", "d3dx9_42.dll", f"{PLUGINS}/EngineFixes.dll",
             f"{PLUGINS}/CommunityShaders.dll", f"{PLUGINS}/versionlib-1-7-104-0.bin")
    for name in names:
        (game / name).unlink()
    staging = game.parent / "staged-skyrim"
    seen_assets = {}
    local_catalog = recipe_catalog.skyrim_linux()
    for dependency in local_catalog.dependencies.values():
        if not dependency.id.startswith("skyrim-"):
            continue
        if dependency.kind == "game_files":
            asset = staging / dependency.asset
            for member in dependency.files.values():
                _write(asset / member)
            seen_assets[dependency.asset] = asset
        elif dependency.kind == "user_files":
            recorded = service.user_files.root / dependency.id
            for member in dependency.files.values():
                _write(recorded / "files" / member)
            _write(recorded / "meta.json", json.dumps({"filename": "test.7z", "version": dependency.version,
                                                      "sha256": dependency.sha256}).encode())
    ensure = service.cache.ensure
    monkeypatch.setattr(service.cache, "ensure", lambda asset, *args: seen_assets.get(asset.id) or ensure(asset, *args))

    detail = service.game(APPID)
    assert detail["skyrim_upscaling"]["status"] == "missing"
    assert detail["skyrim_upscaling"]["install_ready"] is True

    checkpoint = service.begin_scaler_transition(APPID)
    result = service.install(APPID, {"build": BUILD, "model": "lite"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert result["env"]["PDC_LAUNCH_EXE"] == "SkyrimSELauncher.exe:skse64_loader.exe"
    assert all((game / name).is_file() for name in names)
    assert json.loads((game / SETTINGS).read_text())["Upscaling"] == {"upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0}

    managed = service.game(APPID)["install"]
    skse = service.user_files.root / "skyrim-skse"
    (skse / "meta.json").unlink()
    checkpoint = service.begin_scaler_transition(APPID)
    with pytest.raises(UpscalerError, match="skyrim_dependencies"):
        service.install(APPID, {"build": BUILD, "model": "full"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.game(APPID)["install"] == managed
    assert (game / "skse64_loader.exe").is_file()

    service.uninstall(APPID)
    assert all(not (game / name).exists() for name in names)
    assert not (game / SETTINGS).exists()



def test_skyrim_configures_native_frame_generation_and_restores_window_mode(skyrim_install):
    service, game = skyrim_install
    prefs = (game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
             / "Skyrim Special Edition/SkyrimPrefs.ini")
    initial = b"[Display]\r\nbFull Screen=1\r\nbBorderless=0\r\niSize W=2560\r\n"
    _write(prefs, initial)
    service.install(APPID, {"build": BUILD, "model": "lite"})

    result = service.configure(APPID, {"fg": "on", "fg_route": "skyrim"})
    assert result["options"]["fg_route"] == "skyrim"
    assert json.loads((game / SETTINGS).read_text())["Upscaling"] == {
        "upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 1, "frameGenerationForceEnable": 1,
    }
    assert prefs.read_bytes() == initial.replace(b"bFull Screen=1", b"bFull Screen=0").replace(b"bBorderless=0", b"bBorderless=1")

    prefs.write_bytes(prefs.read_bytes().replace(b"iSize W=2560", b"iSize W=1920"))
    service.configure(APPID, {"fg": "off", "fg_route": None})
    assert json.loads((game / SETTINGS).read_text())["Upscaling"] == {"upscaleMethod": 3, "qualityMode": 1, "frameGenerationMode": 0}
    assert prefs.read_bytes() == initial.replace(b"iSize W=2560", b"iSize W=1920")

    service.configure(APPID, {"fg": "on", "fg_route": "skyrim"})
    service.uninstall(APPID)
    assert not (game / SETTINGS).exists()
    assert prefs.read_bytes() == initial.replace(b"iSize W=2560", b"iSize W=1920")


def test_skyrim_explicitly_disables_default_frame_generation_in_window_mode(skyrim_install):
    service, game = skyrim_install
    prefs = (game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
             / "Skyrim Special Edition/SkyrimPrefs.ini")
    initial = b"[Display]\nbFull Screen=0\nbBorderless=1\n"
    _write(prefs, initial)
    user_settings = {"Upscaling": {"qualityMode": 3}}
    _write(game / SETTINGS, json.dumps(user_settings).encode())

    service.install(APPID, {"build": BUILD})
    assert json.loads((game / SETTINGS).read_text())["Upscaling"]["frameGenerationMode"] == 0
    assert prefs.read_bytes() == initial
    service.uninstall(APPID)
    assert json.loads((game / SETTINGS).read_text()) == user_settings
    assert prefs.read_bytes() == initial


def test_skyrim_launch_rollback_leaves_an_unmanaged_display_key_alone(skyrim_install):
    service, game = skyrim_install
    prefs = (game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
             / "Skyrim Special Edition/SkyrimPrefs.ini")
    initial = b"[Display]\nbFull Screen=0\nbBorderless=0\n"
    _write(prefs, initial)

    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {"build": BUILD, "fg": "on", "fg_route": "skyrim"})
    assert prefs.read_bytes() == initial.replace(b"bBorderless=0", b"bBorderless=1")
    prefs.write_bytes(prefs.read_bytes().replace(b"bFull Screen=0", b"bFull Screen=1"))

    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert prefs.read_bytes() == initial.replace(b"bFull Screen=0", b"bFull Screen=1")
    assert not (game / SETTINGS).exists()


@pytest.mark.parametrize("failure", ["invalid_encoding", "write_error", "not_regular"])
def test_skyrim_failed_frame_generation_disable_keeps_previous_state(skyrim_install, monkeypatch, failure):
    service, game = skyrim_install
    prefs = (game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
             / "Skyrim Special Edition/SkyrimPrefs.ini")
    initial = b"[Display]\nbFull Screen=1\nbBorderless=0\n"
    _write(prefs, initial)
    user_settings = {"Upscaling": {"frameGenerationMode": 2, "frameGenerationForceEnable": 0}}
    settings = _write(game / SETTINGS, json.dumps(user_settings).encode())
    service.install(APPID, {"build": BUILD, "fg": "on", "fg_route": "skyrim"})
    enabled_prefs = prefs.read_bytes()
    enabled_settings = settings.read_bytes()
    opti_ini = game / "OptiScaler.ini"
    enabled_ini = opti_ini.read_bytes()

    def fail_write(*_args):
        raise OSError("write failed")

    with monkeypatch.context() as patch:
        if failure == "invalid_encoding":
            prefs.write_bytes(b"\x80")
        elif failure == "not_regular":
            prefs.unlink()
            os.mkfifo(prefs)
        else:
            patch.setattr(skyrim, "_write_prefs", fail_write)
        with pytest.raises(UpscalerError, match="recipe_files_invalid"):
            service.configure(APPID, {"fg": "off", "fg_route": None})
        assert settings.read_bytes() == enabled_settings
        assert opti_ini.read_bytes() == enabled_ini
        assert service.game(APPID)["install"]["options"]["fg"] == "on"
        if failure == "not_regular":
            assert prefs.is_fifo()
            prefs.unlink()
        elif failure == "invalid_encoding":
            assert prefs.read_bytes() == b"\x80"
    prefs.write_bytes(enabled_prefs)

    service.configure(APPID, {"fg": "off", "fg_route": None})
    service.uninstall(APPID)
    assert json.loads(settings.read_text()) == user_settings
    assert prefs.read_bytes() == initial


@pytest.mark.parametrize("failure", [
    "prefs_invalid", "prefs_fifo", "prefs_oversized", "settings_invalid", "prefs_write", "remove",
])
def test_skyrim_refuses_partial_uninstall_and_can_retry(skyrim_install, monkeypatch, failure):
    service, game = skyrim_install
    prefs = (game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
             / "Skyrim Special Edition/SkyrimPrefs.ini")
    original_prefs = b"[Display]\nbFull Screen=1\nbBorderless=0\n"
    _write(prefs, original_prefs)
    original_settings = {"Upscaling": {"frameGenerationMode": 2}, "User": {"keep": True}}
    settings = _write(game / SETTINGS, json.dumps(original_settings).encode())
    service.install(APPID, {"build": BUILD, "fg": "on", "fg_route": "skyrim"})
    install = service.game(APPID)["install"]
    proxy = game / install["proxy"]
    before_proxy = proxy.read_bytes()
    manifest = game / games.MANIFEST_DIR / "manifest.json"
    before_manifest = manifest.read_bytes()
    before_prefs = prefs.read_bytes()
    before_settings = settings.read_bytes()

    if failure == "prefs_fifo":
        prefs.unlink()
        os.mkfifo(prefs)
    elif failure == "prefs_invalid":
        prefs.write_bytes(b"\x80")
    elif failure == "prefs_oversized":
        prefs.write_bytes(before_prefs.ljust(game_config.MAX_BYTES + 1, b" "))
    elif failure == "settings_invalid":
        settings.write_bytes(b'{"unfinished":')

    def no_space(*_args):
        raise OSError(errno.ENOSPC, "disk full")

    def refuse_remove(*_args, **_kwargs):
        assert prefs.read_bytes() == original_prefs
        assert json.loads(settings.read_text()) == original_settings
        prefs.write_bytes(original_prefs + b"iSize W=1920\n")
        raise UpscalerError("recipe_files_invalid")

    with monkeypatch.context() as patch:
        if failure == "prefs_write":
            patch.setattr(skyrim, "_write_prefs", no_space)
        elif failure == "remove":
            patch.setattr(service, "_remove", refuse_remove)
        with pytest.raises(UpscalerError, match="recipe_files_invalid"):
            service.uninstall(APPID)
    assert proxy.read_bytes() == before_proxy
    assert manifest.read_bytes() == before_manifest
    assert service.game(APPID)["install"] == install
    if failure == "prefs_fifo":
        assert prefs.is_fifo()
        prefs.unlink()
    elif failure == "prefs_invalid":
        assert prefs.read_bytes() == b"\x80"
    elif failure == "prefs_oversized":
        assert prefs.read_bytes() == before_prefs.ljust(game_config.MAX_BYTES + 1, b" ")
    elif failure == "settings_invalid":
        assert prefs.read_bytes() == before_prefs
        assert settings.read_bytes() == b'{"unfinished":'
    elif failure == "remove":
        assert prefs.read_bytes() == before_prefs + b"iSize W=1920\n"
        original_prefs += b"iSize W=1920\n"
        before_prefs = prefs.read_bytes()
    else:
        assert prefs.read_bytes() == before_prefs
    if failure == "remove":
        assert json.loads(settings.read_text()) == json.loads(before_settings)
    elif failure != "settings_invalid":
        assert settings.read_bytes() == before_settings
    prefs.write_bytes(before_prefs)
    settings.write_bytes(before_settings)

    service.uninstall(APPID)
    assert not proxy.exists()
    assert not manifest.exists()
    assert service.game(APPID)["install"] is None
    assert prefs.read_bytes() == original_prefs
    assert json.loads(settings.read_text()) == original_settings


def test_skyrim_frame_generation_toggle_restores_optiscaler_ini(skyrim_install):
    service, game = skyrim_install
    _write(game.parents[1] / "compatdata/489830/pfx/drive_c/users/steamuser/Documents/My Games"
           / "Skyrim Special Edition/SkyrimPrefs.ini", b"[Display]\nbFull Screen=1\nbBorderless=0\n")
    service.install(APPID, {"build": BUILD, "model": "lite"})
    ini_path = game / "OptiScaler.ini"
    initial = ini_path.read_bytes()

    service.configure(APPID, {"fg": "on", "fg_route": "skyrim"})
    service.configure(APPID, {"fg": "off", "fg_route": None})
    assert ini_path.read_bytes() == initial

    service.configure(APPID, {"fg": "on", "fg_route": "skyrim"})
    ini_path.write_text(ini.apply(ini_path.read_text(), {"Sharpness.Sharpness": "0.70"}))
    manual = ini_path.read_bytes()
    service.configure(APPID, {"fg": "off", "fg_route": None})
    assert ini_path.read_bytes() == manual


@pytest.mark.parametrize("quality", ["native", "performance"])
def test_skyrim_never_writes_quality_ratios_because_community_shaders_owns_quality(skyrim_install, quality):
    service, game = skyrim_install
    service.install(APPID, {"build": BUILD, "model": "lite", "quality": quality, "sharpness": None, "fg": "off"})
    text = (game / "OptiScaler.ini").read_text()
    assert ini.read(text, "QualityOverrides.QualityRatioOverrideEnabled") == "false"
    assert "1.00" not in "".join(line for line in text.splitlines() if "QualityRatio" in line and "Enabled" not in line)

    result = service.configure(APPID, {"quality": quality, "sharpness": "soft"})
    text = (game / "OptiScaler.ini").read_text()
    assert ini.read(text, "QualityOverrides.QualityRatioOverrideEnabled") == "false"
    assert result["options"]["quality"] is None
