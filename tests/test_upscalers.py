import json
import hashlib
import os
import platform
import shlex
import threading
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from upscalers import catalog, games, helixsr, ini, launchers, logread, lsfg, recipe_catalog, recipes
from upscalers.catalog import Asset, Build
from upscalers.service import UpscalerError, UpscalerService

APPID = "292030"
_AUTO_CORRECTION_FG_CASES = json.loads(
    (Path(__file__).parents[1] / "shared/fixtures/upscalers/auto_correction.json").read_text()
)["fg_release_cases"]


def _write(path: Path, data: bytes | str = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


@pytest.fixture
def steam(tmp_path):
    home = tmp_path / "home"
    root = home / ".local/share/Steam"
    _write(root / "steamapps/libraryfolders.vdf", '"libraryfolders"\n{\n "0"\n {\n  "path" "%s"\n }\n}\n' % root)
    _write(root / f"steamapps/appmanifest_{APPID}.acf",
           '"AppState"\n{\n "appid" "%s"\n "name" "Witcher"\n "installdir" "Witcher"\n "StateFlags" "4"\n}\n' % APPID)
    game = root / "steamapps/common/Witcher"
    _write(game / "REDprelauncher.exe", b"MZ" + b"\0" * 64)
    _write(game / "bin/x64_dx12/witcher3.exe", b"MZ" + b"\0" * 4096)
    _write(game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll")
    _write(game / "bin/x64_dx12/nvngx_dlss.dll")
    return home, game


@pytest.fixture
def fake_catalog(monkeypatch, tmp_path):
    def asset(asset_id, filename, content, archive=False, generation=9):
        return Asset(asset_id, filename, hashlib.sha256(content).hexdigest(), len(content), ("http://invalid",), archive,
                     generation=generation)

    archive = asset(catalog.OPTISCALER_ARCHIVE, "opti.7z", b"archive", archive=True)
    nightly = asset(catalog.OPTISCALER_BETA, "opti-nightly.7z", b"nightly archive", archive=True, generation=10)
    extra = asset("extra", "amdxcffx64.dll", b"provider")
    patcher = asset(catalog.OPTIPATCHER, "OptiPatcher.asi", b"patcher")
    assets = {a.id: a for a in (archive, nightly, extra, patcher)}
    builds = {
        "fsr-test": Build("fsr-test", "fsr", "4.1.1", ("rdna2",), 3, 3, assets=("extra",),
                          ini={"FSR.Fsr4Update": "true"}),
        "fsr-later": Build("fsr-later", "fsr", "4.1.2", ("rdna2",), 3, 3, available=False),
    }
    monkeypatch.setattr(catalog, "OPTISCALER_SIGNED", archive.id)
    monkeypatch.setattr(catalog, "ASSETS", assets)
    monkeypatch.setattr(catalog, "BUILDS", builds)

    state = tmp_path / "state"
    unpacked = state / "cache" / archive.sha256 / "unpacked"
    _write(unpacked / "OptiScaler.dll", b"injector")
    _write(unpacked / "OptiScaler.ini", "[FSR]\nFsr4Update=auto\n[Log]\nLogToFile=auto\n[Spoofing]\n; true or false - Default (auto) is true\nDxgi=auto\n")
    _write(unpacked / "amd_fidelityfx_upscaler_dx12.dll", b"sdk")
    _write(unpacked / "D3D12_Optiscaler/D3D12Core.dll", b"core")
    _write(unpacked / "setup_linux.sh", b"junk")
    _write(unpacked / ".complete", archive.sha256)
    nightly_unpacked = state / "cache" / nightly.sha256 / "unpacked"
    _write(nightly_unpacked / "OptiScaler.dll", b"nightly injector")
    _write(nightly_unpacked / "OptiScaler.ini", "[Upscalers]\nDx12Upscaler=auto\n")
    _write(nightly_unpacked / "OptiScaler/helper.dll", b"nightly layout")
    _write(nightly_unpacked / ".complete", nightly.sha256)
    _write(state / "cache" / extra.sha256 / extra.filename, b"provider")
    _write(state / "cache" / patcher.sha256 / patcher.filename, b"patcher")
    return state


def _service(steam, state, proc, search=lambda term: []):
    home, _ = steam
    service = UpscalerService(str(home), str(state), "rdna2", proc=str(proc))
    service.search = search
    return service


@pytest.mark.parametrize("eclipse_first", [False, True])
def test_eclipse_and_optiscaler_have_independent_lifetimes(steam, fake_catalog, proc, eclipse_first):
    home, witcher = steam
    appid = "1903340"
    root = witcher.with_name("Expedition")
    _write(root.parents[1] / f"appmanifest_{appid}.acf",
           f'"AppState" {{ "appid" "{appid}" "name" "Expedition" "installdir" "Expedition" "StateFlags" "4" }}')
    exe = _write(root / "Sandfall/Binaries/Win64/SandFall-Win64-Shipping.exe", b"MZ-original")
    _write(exe.with_name("nvngx_dlss.dll"))
    _write(exe.with_name("amd_fidelityfx_framegeneration_dx12.dll"), b"game fg")
    archive = home / "Eclipse.zip"
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr(exe.name, b"MZ-Eclipse")
    service = _service(steam, fake_catalog, proc)
    if eclipse_first:
        service.set_eclipse(appid, str(archive))
    service.install(appid, {"build": "fsr-test", "proxy": "dxgi.dll", "fg": "on", "fg_route": "game"})
    config = exe.with_name("OptiScaler.ini")
    assert ini.read(config.read_text(), "FrameGen.FGInput") == "fsrfg"
    if not eclipse_first:
        assert service.set_eclipse(appid, str(archive))["eclipse"]["state"] == "active"
    service.configure(appid, {"fg": "on", "fg_route": "optiscaler"})
    assert ini.read(config.read_text(), "FrameGen.FGInput") == "upscaler"
    assert service.game(appid)["eclipse"]["state"] == "active"
    if not eclipse_first:
        service.uninstall(appid)
        assert exe.read_bytes() == b"MZ-Eclipse"
    assert service.set_eclipse(appid, None)["eclipse"]["state"] == "off"
    if eclipse_first:
        assert exe.with_name("dxgi.dll").is_file()
        assert ini.read(config.read_text(), "FrameGen.Enabled") == "true"
        service.uninstall(appid)
    assert exe.read_bytes() == b"MZ-original"


@pytest.fixture
def generic_dx12_recipe(monkeypatch):
    recipe = recipes.Recipe(APPID, exe="bin/x64_dx12/witcher3.exe", args=("--launcher-skip", "-dx12"))
    monkeypatch.setattr(UpscalerService, "_recipe", lambda *_: recipe)


def test_darktide_repairs_install_next_to_shader_cache_builder(steam, fake_catalog, proc, monkeypatch):
    report = json.loads((Path(__file__).parent / "fixtures/upscalers/darktide_shader_cache_1620.json").read_text())
    appid = report["appid"]
    home, witcher = steam
    game = witcher.with_name("Darktide")
    manifest = game.parents[1] / f"appmanifest_{appid}.acf"
    _write(manifest, '"AppState" { "appid" "%s" "name" "%s" "installdir" "%s" "StateFlags" "%s" "buildid" "%s" }'
           % (appid, report["name"], game.name, report["state_flags"], report["build_id"]))
    helper = _write(game / report["game_files"]["exe"])
    executable = _write(game / "binaries/Darktide.exe")
    loader = game / report["game_files"]["loaders"][0]["path"]
    monkeypatch.setattr(games, "_graphics_apis", lambda path: report["game_files"]["apis"] if path == helper else [])
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    service = _service((home, game), fake_catalog, proc)
    choice = {"build": "fsr-test", "proxy": report["install"]["proxy"]}

    service.set_exe(appid, report["game_files"]["exe"])
    service.install(appid, choice)
    assert loader.is_file()
    assert service.diagnose(appid)["log_verdict"] == report["log_verdict"]
    service.set_exe(appid, None)

    assert service.game(appid)["analysis"]["exe"] == executable.relative_to(game).as_posix()
    assert service.game(appid)["install"]["status"] == "broken"
    assert service.diagnose(appid)["target_mismatch"] == {
        "installed": "shader_cache", "selected": "binaries",
    }

    service.install(appid, choice)
    assert not loader.exists()
    assert helper.is_file() and executable.is_file()
    assert executable.with_name(report["install"]["proxy"]).is_file()
    assert service.game(appid)["install"]["status"] == "pending"
    outcome = service.diagnose(appid)
    assert outcome["log_verdict"] == "not_run"
    assert "target_mismatch" not in outcome


def test_witcher_report_keeps_removal_separate_from_reinstalled_files(steam, fake_catalog, proc):
    report = json.loads((Path(__file__).parent / "fixtures/upscalers/witcher_removal_1586.json").read_text())
    home, game = steam
    appid = report["appid"]
    prefix = game.parents[1] / "compatdata" / appid
    (prefix / "pfx").mkdir(parents=True)
    _write(prefix / "version", report["proton_prefix"]["last_proton"])
    game_inputs = report["game_files"]["inputs"]
    for entries in game_inputs.values():
        for item in entries:
            _write(game / item["path"])
    service = _service((home, game), fake_catalog, proc)
    choice = {"build": "fsr-test", "proxy": report["install"]["proxy"]}
    service.set_exe(appid, "bin/x64_dx12/witcher3.exe")
    service.install(appid, choice)
    assert service.uninstall(appid)["kept"] == []

    service.install(appid, choice)
    evidence = next(game for game in service.report()["games"] if game["appid"] == appid)
    removal = evidence["last_removal"]
    assert removal["phase"] == "backend_files_removed"
    assert removal["kept_count"] == 0
    assert removal["loaders"] == []
    assert removal["prefix"] == report["proton_prefix"]
    assert all(removal["inputs"][key] == value for key, value in game_inputs.items())
    assert evidence["game_files"]["loaders"][0]["owner"] == "panel"
    assert evidence["current"]["observed"]["result"] == report["current"]["observed"]["result"]


def test_witcher_removal_recovers_the_unsupported_dlss_selection_from_an_old_install(steam, fake_catalog, proc, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    report = json.loads((Path(__file__).parent / "fixtures/upscalers/witcher_removal_1586.json").read_text())
    settings = report["dx12_settings"]
    _, game = steam
    path = (game.parents[1] / "compatdata" / APPID / "pfx/drive_c/users/steamuser"
            / "Documents/The Witcher 3/dx12user.settings")
    text = "[PostProcess]\r\n" + "".join(f"{key}={value}\r\n" for key, value in settings["after_dlss_and_removal"].items())
    _write(path, text)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test", "proxy": report["install"]["proxy"]})
    install = service.state["games"][APPID]["install"]
    install.update(report["install"], anr=True)
    install.pop("game_config_profile")
    _write(path, text)
    service.uninstall(APPID)
    assert path.read_bytes() == text.replace("AAMode=6", f"AAMode={settings['stock']['AAMode']}").encode()
    assert service.diagnose(APPID)["last_removal"]["game_config_profile"]["state"] == "legacy_recovered"


@pytest.fixture
def dll_catalog(fake_catalog, monkeypatch):
    payload = b"standalone upscaler"
    asset = Asset("dll-test", "amd_fidelityfx_upscaler_dx12.dll", hashlib.sha256(payload).hexdigest(), len(payload), ("http://invalid",))
    monkeypatch.setitem(catalog.ASSETS, asset.id, asset)
    monkeypatch.setitem(catalog.BUILDS, "dll-test", Build("dll-test", "fsr", "4.0.2c", ("rdna2",), 2, 3,
                        replace={asset.filename: asset.id}, engine="dll", way="fsr"))
    _write(Path(fake_catalog) / "cache" / asset.sha256 / asset.filename, payload)
    return fake_catalog


def test_dll_install_preserves_exact_paths_names_and_original_bytes(steam, dll_catalog, proc):
    _, game = steam
    original = game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"
    other = _write(game / "other/AMD_FIDELITYFX_UPSCALER_DX12.DLL", b"other original")
    log = _write(game / "OptiScaler.log", b"unrelated log")
    service = _service(steam, dll_catalog, proc)
    assert service.game(APPID)["analysis"]["dll_targets"] == [original.relative_to(game).as_posix(), other.relative_to(game).as_posix()]
    result = service.install(APPID, {"build": "dll-test"})
    assert result["overrides"] == [] and result["args"] == []
    assert original.read_bytes() == other.read_bytes() == b"standalone upscaler"
    assert not (game / "OptiScaler.ini").exists()
    assert not (original.parent / "dxgi.dll").exists()
    assert service.game(APPID)["install"]["status"] == "not_run"
    assert service.game(APPID)["fg_plan"] is None
    assert service.verify(APPID)["result"] == "not_run"
    assert service.diagnose(APPID)["log_verdict"] == "unverifiable"
    service.uninstall(APPID)
    assert original.read_bytes() == b"x"
    assert other.read_bytes() == b"other original"
    assert log.read_bytes() == b"unrelated log"
    assert not (game / games.MANIFEST_DIR).exists()


def test_dll_reinstall_after_a_game_update_backs_up_the_updated_file(steam, dll_catalog, proc):
    _, game = steam
    relative = "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test"})
    (game / relative).write_bytes(b"updated by game")
    assert service.game(APPID)["install"]["status"] == "broken"
    assert service.verify(APPID)["result"] == "broken"
    assert service.uninstall(APPID)["kept"] == [relative]
    assert (game / relative).read_bytes() == b"updated by game"
    assert (game / games.MANIFEST_DIR / "backup" / relative).read_bytes() == b"x"
    service.install(APPID, {"build": "dll-test"})
    assert (game / games.MANIFEST_DIR / "backup" / relative).read_bytes() == b"updated by game"
    service.uninstall(APPID)
    assert (game / relative).read_bytes() == b"updated by game"
    assert not (game / games.MANIFEST_DIR).exists()


def test_dll_mode_refuses_combined_library_and_symlink_instead_of_renaming(steam, dll_catalog, proc):
    _, game = steam
    original = game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"
    original.unlink()
    combined = _write(original.with_name("amd_fidelityfx_dx12.dll"), b"combined ABI")
    original.symlink_to(combined)
    service = _service(steam, dll_catalog, proc)
    assert service.game(APPID)["analysis"]["dll_targets"] == [combined.relative_to(game).as_posix()]
    with pytest.raises(UpscalerError, match="dll_unsupported"):
        service.install(APPID, {"build": "dll-test"})
    assert combined.read_bytes() == b"combined ABI"


def test_dll_reinstall_restores_original_before_replacing_and_has_no_ini_controls(steam, dll_catalog, proc):
    _, game = steam
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test"})
    service.install(APPID, {"build": "dll-test"})
    with pytest.raises(UpscalerError, match="dll_no_options"):
        service.configure(APPID, {"quality": "balanced"})
    with pytest.raises(UpscalerError, match="not_patched"):
        service.ini_schema(APPID)
    service.uninstall(APPID)
    assert (game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"


def test_dll_legacy_package_renames_loader_preserves_existing_fg_and_restores(steam, dll_catalog, proc, monkeypatch):
    _, game = steam
    folder = game / "bin/x64_dx12"
    provider = folder / "amd_fidelityfx_upscaler_dx12.dll"
    provider.unlink()
    legacy = _write(folder / "AMD_FIDELITYFX_DX12.DLL", b"original combined")
    fg = _write(folder / "amd_fidelityfx_framegeneration_dx12.dll", b"original separate FG")
    build = catalog.BUILDS["dll-test"]
    for name in ("amd_fidelityfx_loader_dx12.dll", "amd_fidelityfx_framegeneration_dx12.dll"):
        payload = name.encode()
        asset = Asset(name, "sdk.7z", hashlib.sha256(payload).hexdigest(), len(payload), ("http://invalid",), member=name)
        monkeypatch.setitem(catalog.ASSETS, name, asset)
        monkeypatch.setitem(build.replace, name, name)
        _write(Path(dll_catalog) / "cache" / asset.sha256 / "unpacked" / name, payload)
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test"})
    assert legacy.read_bytes() == b"amd_fidelityfx_loader_dx12.dll"
    assert provider.read_bytes() == b"standalone upscaler"
    assert fg.read_bytes() == b"original separate FG"
    assert not (folder / "amd_fidelityfx_loader_dx12.dll").exists()
    service.install(APPID, {"build": "dll-test"})
    service.uninstall(APPID)
    assert legacy.read_bytes() == b"original combined"
    assert not provider.exists()
    assert fg.read_bytes() == b"original separate FG"


def test_dll_loader_package_adds_provider_beside_real_loader(steam, dll_catalog, proc, monkeypatch):
    _, game = steam
    folder = game / "bin/x64_dx12"
    provider = folder / "amd_fidelityfx_upscaler_dx12.dll"
    provider.unlink()
    name = "amd_fidelityfx_loader_dx12.dll"
    loader = _write(folder / name, b"old loader")
    payload = b"new loader"
    asset = Asset(name, "sdk.zip", hashlib.sha256(payload).hexdigest(), len(payload), ("http://invalid",), member=name)
    monkeypatch.setitem(catalog.ASSETS, name, asset)
    monkeypatch.setitem(catalog.BUILDS["dll-test"].replace, name, name)
    _write(Path(dll_catalog) / "cache" / asset.sha256 / "unpacked" / name, payload)
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test"})
    assert loader.read_bytes() == payload
    assert provider.read_bytes() == b"standalone upscaler"
    service.uninstall(APPID)
    assert loader.read_bytes() == b"old loader"
    assert not provider.exists()


def test_dll_provider_only_preserves_existing_loader_and_ignores_optiscaler_logs(steam, dll_catalog, proc, monkeypatch):
    _, game = steam
    folder = game / "bin/x64_dx12"
    loader = _write(folder / "AMD_FIDELITYFX_LOADER_DX12.DLL", b"existing compatible loader")
    unrelated_log = _write(game / "OptiScaler.log", b"old log")
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test"})
    assert loader.read_bytes() == b"existing compatible loader"
    monkeypatch.setattr(logread, "read", lambda *args, **kwargs: pytest.fail("DLL mode must not read OptiScaler logs"))
    assert service.live(APPID) == {"result": "not_run", "resolution": None, "fg": None, "fg_toggle": False}
    service.install(APPID, {"build": "dll-test"})
    service.uninstall(APPID)
    assert loader.read_bytes() == b"existing compatible loader"
    assert unrelated_log.read_bytes() == b"old log"
    assert (folder / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"


def test_dll_provider_only_rejects_loader_without_provider_in_its_folder(steam, dll_catalog, proc):
    _, game = steam
    loader = _write(game / "different/amd_fidelityfx_loader_dx12.dll", b"loader without provider")
    service = _service(steam, dll_catalog, proc)
    with pytest.raises(UpscalerError, match="dll_unsupported"):
        service.install(APPID, {"build": "dll-test"})
    assert loader.read_bytes() == b"loader without provider"
    assert (game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"


def test_dll_mode_does_not_remove_optiscaler_when_its_provider_was_not_native(steam, dll_catalog, proc):
    _, game = steam
    folder = game / "bin/x64_dx12"
    (folder / "amd_fidelityfx_upscaler_dx12.dll").unlink()
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    assert service.game(APPID)["analysis"]["dll_targets"] == []
    with pytest.raises(UpscalerError, match="dll_no_target"):
        service.install(APPID, {"build": "dll-test"})
    assert service.game(APPID)["install"]["build"] == "fsr-test"
    assert (folder / "dxgi.dll").read_bytes() == b"injector"
    assert (folder / "OptiScaler.ini").is_file()


def test_dll_mode_can_replace_optiscaler_when_native_provider_is_backed_up(steam, dll_catalog, proc):
    _, game = steam
    folder = game / "bin/x64_dx12"
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    assert service.game(APPID)["analysis"]["dll_targets"] == ["bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"]
    service.install(APPID, {"build": "dll-test"})
    assert service.game(APPID)["install"]["engine"] == "dll"
    assert not (folder / "dxgi.dll").exists()
    service.uninstall(APPID)
    assert (folder / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"


@pytest.fixture
def proc(tmp_path):
    path = tmp_path / "proc"
    path.mkdir()
    return path


def test_ini_apply_replaces_adds_and_creates_sections_keeping_crlf():
    text = "; head\r\n[FSR]\r\nFsr4Update=auto\r\n[Log]\r\nLogToFile=auto\r\n"
    out = ini.apply(text, {"FSR.Fsr4Update": "true", "FSR.Fsr4ForceModel": "2", "Plugins.Load": "true"})
    assert "Fsr4Update=true\r\n" in out
    assert out.index("Fsr4ForceModel=2") < out.index("[Log]")
    assert out.endswith("[Plugins]\r\nLoad=true\r\n")
    assert ini.read(out, "FSR.Fsr4ForceModel") == "2"


def test_analyze_prefers_the_game_exe_over_its_launcher(steam, monkeypatch):
    _, game = steam
    monkeypatch.setattr(games.pe, "graphics_apis", lambda path: ["d3d12"] if path.endswith("witcher3.exe") else [])
    result = games.analyze(game)
    assert result["exe"] == "bin/x64_dx12/witcher3.exe"
    assert result["target"] == str(game / "bin/x64_dx12")
    assert set(result["inputs"]) == {"fsr31", "dlss"}
    assert result["anti_cheat"] is False and result["foreign"] is False


def test_analyze_picks_the_unity_player_over_anti_cheat_and_helper_exes(tmp_path):
    for name in ("AntiCheatExpert/ACE-Service64.exe", "CefView/CefViewWing.exe", "PlatformProcess.exe", "QtWebEngineProcess.exe", "Endfield.exe"):
        _write(tmp_path / name, "x")
    (tmp_path / "Endfield_Data").mkdir()
    result = games.analyze(tmp_path)
    assert result["exe"] == "Endfield.exe"
    assert result["target"] == str(tmp_path)
    assert "AntiCheatExpert/ACE-Service64.exe" not in [c["exe"] for c in result["candidates"]]


def test_halo_protected_bootstrap_alone_is_not_a_graphics_target(tmp_path):
    _write(tmp_path / "start_protected_game.exe", "MZ")
    result = games.analyze(tmp_path)
    assert result["anti_cheat"] and not result["target"]


def test_analyze_breaks_a_tie_for_the_exe_that_creates_the_device(tmp_path, monkeypatch):
    # Elden Ring ships Unity extras (guide, artbook) whose _Data folder scores as much as the game exe.
    for extra in ("AdvGuide/ELDEN RING Adventure Guide", "ArtbookOST/ELDEN RING Digital Artbook & Soundtrack"):
        _write(tmp_path / f"{extra}.exe", "x")
        (tmp_path / f"{extra}_Data").mkdir()
    _write(tmp_path / "Game/start_protected_game.exe", "x")
    with open(tmp_path / "Game/eldenring.exe", "wb") as handle:
        handle.truncate(86_973_008)
    monkeypatch.setattr(games.pe, "graphics_apis", lambda path: ["d3d12", "dxgi"] if path.endswith("eldenring.exe") else [])
    result = games.analyze(tmp_path)
    assert result["exe"] == "Game/eldenring.exe"
    assert result["target"] == str(tmp_path / "Game")


def test_agility_sdk_beside_the_exe_means_d3d12(steam, monkeypatch):
    # RE Engine games (RE4, Requiem, Onimusha) import only d3d11/dxgi and load D3D12 at runtime.
    from upscalers import solution_plan
    _, game = steam
    monkeypatch.setattr(games.pe, "graphics_apis", lambda path: ["d3d11", "dxgi"] if path.endswith("witcher3.exe") else [])
    assert games.analyze(game)["apis"] == ["d3d11", "dxgi"]
    _write(game / "bin/x64_dx12/D3D12/D3D12Core.dll")
    assert games.analyze(game)["apis"] == ["d3d11", "dxgi"], "the Agility SDK alone proves nothing"
    _write(game / "bin/x64_dx12/re_chunk_000.pak")
    result = games.analyze(game)
    assert result["apis"] == ["d3d12", "dxgi"]
    plan = solution_plan.resolve("rdna3", result)
    assert plan["effective_api"] == "d3d12" and plan["fg_plan"]["route"] == "optiscaler"


def test_manual_exe_wins_and_detects_anti_cheat_and_foreign(steam):
    _, game = steam
    _write(game / "EasyAntiCheat/EasyAntiCheat_EOS_Setup.exe")
    _write(game / "OptiScaler.ini", "x")
    result = games.analyze(game, "REDprelauncher.exe")
    assert result["manual"] is True and result["exe"] == "REDprelauncher.exe"
    assert result["anti_cheat"] is True and result["foreign"] is True


def test_install_backs_up_then_uninstall_restores_exactly(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "dxgi.dll", b"original")
    service = _service(steam, fake_catalog, proc)
    service.begin("install", APPID)

    result = service.install(APPID, {"build": "fsr-test", "quality": "balanced", "sharpness": "soft"})

    assert result["overrides"] == ["dxgi=n,b"]
    assert result["args"] == ["--launcher-skip", "-dx12"]
    assert (target / "dxgi.dll").read_bytes() == b"injector"
    assert (target / "amdxcffx64.dll").read_bytes() == b"provider"
    assert (target / "D3D12_Optiscaler/D3D12Core.dll").is_file()
    assert not (target / "setup_linux.sh").exists()
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "FSR.Fsr4Update") == "true"
    assert ini.read(text, "Log.LogToFile") == "true"
    assert ini.read(text, "QualityOverrides.QualityRatioQuality") == "1.70"
    assert ini.read(text, "QualityOverrides.QualityRatioDLAA") == "1.70"
    assert ini.read(text, "Sharpness.Sharpness") == "0.30"
    assert service.overview()["installs"][APPID]["status"] == "pending"

    _write(target / "OptiScaler.log", "OptiScaler v0.9.4\n")
    assert service.uninstall(APPID)["kept"] == []
    assert (target / "dxgi.dll").read_bytes() == b"original"
    assert sorted(p.name for p in target.iterdir()) == [
        "amd_fidelityfx_upscaler_dx12.dll", "dxgi.dll", "nvngx_dlss.dll", "witcher3.exe",
    ]


def test_uninstall_keeps_files_changed_after_install(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    _write(target / "amdxcffx64.dll", b"user replaced it")
    assert service.uninstall(APPID)["kept"] == ["amdxcffx64.dll"]
    assert (target / "amdxcffx64.dll").read_bytes() == b"user replaced it"


def test_refuses_running_updating_foreign_and_unavailable(steam, fake_catalog, proc):
    home, game = steam
    service = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match="unknown_build"):
        service.install(APPID, {"build": "fsr-later"})

    _write(proc / "4242/cmdline", f"Z:{game}/bin/x64_dx12/witcher3.exe".replace("/", "\\"))
    with pytest.raises(UpscalerError, match="running"):
        service.install(APPID, {"build": "fsr-test"})
    (proc / "4242/cmdline").unlink()

    _write(game / "bin/x64_dx12/helixsr-install.json", "{}")
    with pytest.raises(UpscalerError, match="foreign"):
        service.install(APPID, {"build": "fsr-test"})

    manifest = home / f".local/share/Steam/steamapps/appmanifest_{APPID}.acf"
    manifest.write_text(manifest.read_text().replace('"StateFlags" "4"', '"StateFlags" "6"'))
    with pytest.raises(UpscalerError, match="update_pending"):
        service.install(APPID, {"build": "fsr-test"})
    manifest.write_text(manifest.read_text().replace('"StateFlags" "6"', '"StateFlags" "1030"'))
    with pytest.raises(UpscalerError, match="updating"):
        service.install(APPID, {"build": "fsr-test"})


def test_verify_reads_the_log_written_after_install(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    assert service.verify(APPID)["result"] == "not_run"

    log = _write(target / "OptiScaler.log", "[12:00:00.000] [I] OptiScaler v0.9.4\n"
                 "[12:00:01.000] [I] Creating new FSR 3.X/4 upscaler\n")
    future = time.time() + 5
    os.utime(log, (future, future))
    verdict = service.verify(APPID)
    assert verdict["result"] == "active"
    assert verdict["facts"]["upscaler"] == "FSR 3.X/4"
    history = service.game(APPID)["history"]
    assert history[-1]["result"] == "active"


def test_broken_when_a_game_update_removes_the_proxy(steam, fake_catalog, proc):
    _, game = steam
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    (game / "bin/x64_dx12/dxgi.dll").unlink()
    assert service.overview()["installs"][APPID]["status"] == "broken"


def _steam_build(steam, buildid, flags=4):
    manifest = steam[0] / f".local/share/Steam/steamapps/appmanifest_{APPID}.acf"
    _write(manifest, f'''"AppState" {{ "appid" "{APPID}" "name" "Witcher" "installdir" "Witcher"
            "StateFlags" "{flags}" "buildid" "{buildid}" }}''')


def test_auto_repair_is_claimed_once_and_survives_reinstallation_and_restart(steam, fake_catalog, proc):
    _, game = steam
    proxy = game / "bin/x64_dx12/dxgi.dll"
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "100")
    service.install(APPID, {"build": "fsr-test"})
    _steam_build(steam, "200")
    proxy.unlink()
    summary = service.overview()["installs"][APPID]
    assert summary["auto_repair"] is True
    assert summary["auto_repair_buildid"] == "200"

    start = threading.Barrier(2)
    results = []

    def claim():
        start.wait()
        results.append(service.record_auto_repair(APPID, "pending"))

    workers = [threading.Thread(target=claim) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=3)
    assert sorted(results) == [False, True]
    pending = service.game(APPID)["auto_repair_attempt"]
    assert pending == {"buildid": "200", "at": pending["at"], "result": "pending"}
    assert pending["at"] > 0

    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "200"})
    assert proxy.is_file()
    assert "auto_repair_buildid" not in service.game(APPID)["install"]["options"]
    assert service.record_auto_repair(APPID, "success") is True
    service = _service(steam, fake_catalog, proc)
    proxy.unlink()
    summary = service.overview()["installs"][APPID]
    assert summary["auto_repair"] is False
    assert summary["auto_repair_attempt"] == service.game(APPID)["auto_repair_attempt"] == {**pending, "result": "success"}
    assert service.record_auto_repair(APPID, "pending") is False


@pytest.mark.parametrize(("buildid", "flags", "running"), [("", 4, False), ("0", 4, False), ("200", 6, False),
                                                           ("200", 260, False), ("200", 4, True)])
def test_auto_repair_requires_a_closed_game_with_a_complete_steam_build(steam, fake_catalog, proc, buildid, flags, running):
    _, game = steam
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "99")
    service.install(APPID, {"build": "fsr-test"})
    (game / "bin/x64_dx12/dxgi.dll").unlink()
    _steam_build(steam, "100")
    assert service.overview()["installs"][APPID]["auto_repair"] is True

    _steam_build(steam, buildid, flags)
    if running:
        _write(proc / "4242/cmdline", f"{game}/bin/x64_dx12/witcher3.exe")
    assert service.overview()["installs"][APPID]["auto_repair"] is False
    assert service.record_auto_repair(APPID, "pending") is False
    assert "auto_repair_attempt" not in service.game(APPID)


def test_auto_repair_does_not_finish_a_newer_reservation_with_an_old_buildid(steam, fake_catalog, proc):
    _, game = steam
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "99")
    service.install(APPID, {"build": "fsr-test"})
    (game / "bin/x64_dx12/dxgi.dll").unlink()
    _steam_build(steam, "100")
    assert service.record_auto_repair(APPID, "success") is False
    assert service.record_auto_repair(APPID, "pending", "100") is True

    _steam_build(steam, "200")
    assert service.record_auto_repair(APPID, "pending", "100") is False
    assert service.record_auto_repair(APPID, "pending", "200") is True
    assert service.record_auto_repair(APPID, "skipped", "100") is False
    assert service.game(APPID)["auto_repair_attempt"]["buildid"] == "200"

    service = _service(steam, fake_catalog, proc)
    assert service.record_auto_repair(APPID, "pending") is False
    _steam_build(steam, "100")
    assert service.record_auto_repair(APPID, "pending") is False
    _steam_build(steam, "300")
    assert service.record_auto_repair(APPID, "pending") is True


def test_old_auto_repair_reservation_does_not_block_manual_install(steam, fake_catalog, proc):
    _, game = steam
    proxy = game / "bin/x64_dx12/dxgi.dll"
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "99")
    service.install(APPID, {"build": "fsr-test"})
    _steam_build(steam, "100")
    proxy.unlink()
    assert service.record_auto_repair(APPID, "pending", "100") is True

    _steam_build(steam, "200")
    with pytest.raises(UpscalerError, match="update_pending"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    service.install(APPID, {"build": "fsr-test"})
    assert proxy.is_file()
    assert service.record_auto_repair(APPID, "skipped", "100") is True
    assert service.game(APPID)["auto_repair_attempt"]["buildid"] == "100"


def test_auto_repair_preserves_a_manual_reinstall_completed_after_the_claim(steam, fake_catalog, proc):
    _, game = steam
    proxy = game / "bin/x64_dx12/dxgi.dll"
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "99")
    service.install(APPID, {"build": "fsr-test", "quality": "balanced"})
    _steam_build(steam, "100")
    proxy.unlink()
    assert service.record_auto_repair(APPID, "pending", "100") is True

    service.install(APPID, {"build": "fsr-test", "quality": "performance"})
    with pytest.raises(UpscalerError, match="transition_conflict"):
        service.install(APPID, {"build": "fsr-test", "quality": "balanced", "auto_repair_buildid": "100"})
    assert service.game(APPID)["install"]["options"]["quality"] == "performance"


def test_auto_repair_keeps_the_installed_xemfg_multiplier(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    _steam_build(steam, "99")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("rdna2", "intel")))
    service = UpscalerService(str(steam[0]), str(fake_catalog), "intel", proc=str(proc), arc_mfg=True)
    choice = {"build": "fsr-test", "fg": "on", "fg_route": "game"}
    service.install(APPID, {**choice, "fg_multiplier": 4})

    _steam_build(steam, "100")
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100") is True
    service.install(APPID, {**choice, "auto_repair_buildid": "100"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "XeFG.InterpolationCount") == "3"
    assert service.game(APPID)["install"]["options"]["fg_multiplier"] == 4


def test_auto_repair_rechecks_that_the_game_stays_closed_after_download(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    proxy = game / "bin/x64_dx12/dxgi.dll"
    service = _service(steam, fake_catalog, proc)
    _steam_build(steam, "99")
    service.install(APPID, {"build": "fsr-test"})
    _steam_build(steam, "100")
    proxy.unlink()
    assert service.record_auto_repair(APPID, "pending") is True

    fetch = service._fetch_assets

    def open_game(*args):
        assets = fetch(*args)
        _write(proc / "4242/cmdline", f"{game}/bin/x64_dx12/witcher3.exe")
        return assets

    monkeypatch.setattr(service, "_fetch_assets", open_game)
    with pytest.raises(UpscalerError, match="running"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    assert not proxy.exists()


def test_catalog_hashes_are_well_formed_and_every_build_resolves():
    for asset in catalog.ASSETS.values():
        assert len(asset.sha256) == 64 and asset.urls
    for build in catalog.BUILDS.values():
        if build.engine == "proton":
            assert catalog.build_assets(build) == []
        elif build.available:
            if build.engine == "dll":
                assert {asset.id for asset in catalog.build_assets(build)} == set(build.replace.values()) | set(build.legacy_replace.values())
                assert all(asset.id not in {catalog.OPTISCALER_ARCHIVE, catalog.OPTISCALER_BETA} for asset in catalog.build_assets(build))
            else:
                assert catalog.build_assets(build)[0].id == build.archive
                # HelixSR's ZIP is unpacked into the user's folder by helixsr.HelixSR, not by the cache.
                assert catalog.ASSETS[build.archive].archive == (build.engine != "helixsr")
    assert catalog.preferred_build("rdna2") == "fsr-4.1.2-beta"
    assert logread.verdict({"present": False}) == "not_run"


@pytest.mark.parametrize("api, expected", [("Dx12", "ffx"), ("Dx11", "ffx_12"), ("Vulkan", "ffx_12")])
def test_rdna2_411_uses_nightly_with_valve_provider_and_ffx_codes(api, expected):
    build = catalog.BUILDS["fsr-4.1.1-rdna2"]
    assert not build.injector
    assert build.archive == catalog.OPTISCALER_BETA
    assert "nightly-20261204/" in catalog.ASSETS[build.archive].urls[0]
    assert build.extra_dir == "OptiScaler"
    assert build.assets == ("amdxcffx64-4.1.1-valve", "amdxc64-rdna2")
    assert build.ini["FSR.Fsr4GpuSupport"] == "2"
    assert build.ini["Plugins.LoadCustomAmdxc64OnRdna2"] == "true"
    assert not {"FSR.Fsr4Update", "FSR.Fsr4ForceModel"} & build.ini.keys()
    assert ini.read(ini.apply("[FSR]\nUpscalerIndex=0\n", build.ini), "FSR.UpscalerIndex") == "1"
    key = f"Upscalers.{api}Upscaler"
    assert ini.read(ini.apply("", build.ini), key) == expected
    for legacy_id in ("fsr-4.1.1", "fsr-4.0.2c"):
        assert catalog.BUILDS[legacy_id].ini[key] == ("fsr31" if api == "Dx12" else "fsr31_12")


def test_dittosr_uses_official_zip_and_optiscaler_10_custom_provider():
    build = catalog.BUILDS["dittosr-0.7.1"]
    assert build.archive == catalog.OPTISCALER_BETA
    assert build.extra_dir == "OptiScaler"
    assert build.ini == {f"Upscalers.{api}Upscaler": "DittoSR" for api in ("Dx12", "Dx11", "Vulkan")}
    expected = {
        "custom/DittoSR/ffx/amd_fidelityfx_dx12.dll": "DittoSR/build/amd_fidelityfx_dx12.dll",
        "custom/DittoSR/ffx_vk/amd_fidelityfx_vk.dll": "DittoSR/build/amd_fidelityfx_vk.dll",
        "custom/DittoSR/dlss/nvngx.dll": "DittoSR/build/nvngx.dll",
    }
    for destination, member in expected.items():
        asset = catalog.ASSETS[build.replace[destination]]
        assert asset.member == member
        assert asset.sha256 == "bcae6a9dfb095b5c3a081d7eed49c80cc336a80bcab0cc16aa1fa32f28b3cee2"
    assert "custom/DittoSR/LICENSE" in build.replace
    assert "custom/DittoSR/THIRD-PARTY-NOTICES.md" in build.replace
    assert catalog.BUILDS["fsr-3.1"].archive == catalog.OPTISCALER_ARCHIVE


def test_dittosr_install_selects_provider_and_removes_only_its_files(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    beta = Asset(catalog.OPTISCALER_BETA, "opti10.7z", hashlib.sha256(b"v10").hexdigest(), 3,
                 ("http://invalid",), archive=True, generation=10)
    monkeypatch.setitem(catalog.ASSETS, beta.id, beta)
    unpacked = fake_catalog / "cache" / beta.sha256 / "unpacked"
    _write(unpacked / "OptiScaler.dll", b"v10 injector")
    _write(unpacked / "OptiScaler.ini", "[Upscalers]\nDx12Upscaler=auto\nDx11Upscaler=auto\nVulkanUpscaler=auto\n")
    _write(unpacked / "OptiScaler/stock.dll", b"stock")
    _write(unpacked / ".complete", beta.sha256)
    members = {
        "dx12": ("custom/DittoSR/ffx/amd_fidelityfx_dx12.dll", "DittoSR/build/amd_fidelityfx_dx12.dll"),
        "vulkan": ("custom/DittoSR/ffx_vk/amd_fidelityfx_vk.dll", "DittoSR/build/amd_fidelityfx_vk.dll"),
        "dx11": ("custom/DittoSR/dlss/nvngx.dll", "DittoSR/build/nvngx.dll"),
        "license": ("custom/DittoSR/LICENSE", "DittoSR/LICENSE"),
        "notices": ("custom/DittoSR/THIRD-PARTY-NOTICES.md", "DittoSR/THIRD-PARTY-NOTICES.md"),
    }
    archive_path = fake_catalog / "dittosr.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for key, (_, member) in members.items():
            archive.writestr(member, key)
    payload = archive_path.read_bytes()
    replace = {}
    for key, (destination, member) in members.items():
        aid = "dittosr-test-" + key
        asset = Asset(aid, "dittosr.zip", hashlib.sha256(payload).hexdigest(), len(payload),
                      ("http://invalid",), member=member, generation=10)
        monkeypatch.setitem(catalog.ASSETS, aid, asset)
        _write(fake_catalog / "cache" / asset.sha256 / asset.filename, payload)
        replace[destination] = aid
    monkeypatch.setitem(catalog.BUILDS, "dittosr-test", Build(
        "dittosr-test", "dittosr", "0.7.1", ("rdna2",), 2, 1, archive=beta.id,
        extra_dir="OptiScaler", replace=replace, ini={
            "Upscalers.Dx12Upscaler": "DittoSR", "Upscalers.Dx11Upscaler": "DittoSR",
            "Upscalers.VulkanUpscaler": "DittoSR"}))
    foreign = _write(target / "OptiScaler/custom/Other/ffx/other.dll", b"foreign")
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "dittosr-test"})
    for key, (destination, _) in members.items():
        assert (target / "OptiScaler" / destination).read_text() == key
    installed_ini = (target / "OptiScaler.ini").read_text()
    for api in ("Dx12", "Dx11", "Vulkan"):
        assert ini.read(installed_ini, f"Upscalers.{api}Upscaler") == "DittoSR"
    runtime_log = _write(target / "OptiScaler/custom/DittoSR/ffx/dittosr.log", b"DittoSR ran (frame 1)")
    assert foreign.read_bytes() == b"foreign"
    token = service.begin_scaler_transition(APPID)["token"]
    service.uninstall(APPID)
    service.finish_scaler_transition(APPID, token)
    assert not runtime_log.exists()
    assert foreign.read_bytes() == b"foreign"
    for destination, _ in members.values():
        assert not (target / "OptiScaler" / destination).exists()


def test_fsr315_selects_first_provider_without_driver_update():
    build = catalog.BUILDS["fsr-3.1"]
    assert build.version == "3.1.5"
    assert build.archive == catalog.OPTISCALER_ARCHIVE
    configured = ini.apply("[FSR]\nUpscalerIndex=1\nFsr4Update=true\n", build.ini)
    assert ini.read(configured, "FSR.UpscalerIndex") == "0"
    assert ini.read(configured, "FSR.Fsr4Update") == "false"
    assert ini.read(configured, "Upscalers.Dx12Upscaler") == "fsr31"


def test_panel_resolution_prefers_the_internal_panel(tmp_path):
    from upscalers.service import panel_resolution
    for name, status, mode in (("card0-DP-1", "connected", "3840x2160"), ("card0-eDP-1", "connected", "1920x1200"),
                               ("card0-HDMI-A-1", "disconnected", "")):
        _write(tmp_path / name / "status", status + "\n")
        _write(tmp_path / name / "modes", mode + "\n")
    assert panel_resolution(str(tmp_path)) == [1920, 1200]
    assert panel_resolution(str(tmp_path / "missing")) is None


def test_compatibility_flags_games_that_ship_an_upscaler(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    assert service.compatibility([APPID, "999"]) == {APPID: {"native": False, "inputs": ["DLSS", "FSR 3.1"], "preferred": "fsr-4.1.2-beta"}}


def test_log_reader_takes_real_optiscaler_lines(tmp_path):
    log = _write(tmp_path / "OptiScaler.log",
                 "[13:19:00.245658] [W] OptiScaler v0.9.4-final (7534ad0) loaded\n"
                 "[13:19:00.252768] [I] CheckWorkingMode OptiScaler working as dxgi.dll, system dll loaded\n"
                 "[13:19:07.990345] [E] hkD3D12CreateDevice ppDevice is nullptr\n"
                 "[13:21:05.132712] [I] CreateDLSSContext renderWidth: 936, maxWidth: 1440, ratio: 1.5384616\n"
                 "[13:21:05.132848] [I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\n"
                 "[13:21:05.132956] [I] IFeature::SetInitParameters Render Resolution: 936x624, Display Resolution 1440x960, Quality: 1\n")
    facts = logread.read(log.parent)
    assert facts["version"] == "0.9.4-final"
    assert facts["proxy"] == "dxgi.dll"
    assert facts["upscaler"] == "fsr31"
    assert "input" not in facts
    assert facts["initial_resolution"] == {"render": [936, 624], "output": [1440, 960]}
    assert "resolution" not in facts
    assert facts["resolution_source"] == "initialization_only"
    assert facts["errors"] == 1
    assert logread.verdict(facts) == "active"


def without_bundled_recipes(monkeypatch):
    """APPID is Witcher 3, which has a curated recipe on Linux hosts; these tests describe hand-made recipes only."""
    monkeypatch.setattr(recipe_catalog, "bundled", lambda: recipe_catalog.Catalog(1, 0, {}, {}, {}))


def test_recipe_adds_files_dlls_and_args_then_undoes_them(steam, fake_catalog, proc, monkeypatch):
    without_bundled_recipes(monkeypatch)
    _, game = steam
    target = game / "bin/x64_dx12"
    content = b"ref"
    member = Asset("ref", "REF.zip", hashlib.sha256(b"zip").hexdigest(), 3, ("http://invalid",), member="dinput8.dll")
    monkeypatch.setitem(catalog.ASSETS, "ref", member)
    _write(fake_catalog / "cache" / member.sha256 / "unpacked" / "dinput8.dll", content)
    monkeypatch.setattr(recipes, "RECIPES", {APPID: recipes.Recipe(
        APPID, exe="bin/x64_dx12/witcher3.exe", args=("--launcher-skip",),
        files={"dinput8.dll": "ref"}, native_dlls=("dinput8",))})
    service = _service(steam, fake_catalog, proc)

    result = service.install(APPID, {"build": "fsr-test"})
    assert result["overrides"] == ["dxgi=n,b", "dinput8=n,b"]
    assert result["args"] == ["--launcher-skip"]
    assert (target / "dinput8.dll").read_bytes() == content
    assert service.game(APPID)["recipe"] is True

    service.record_added_args(APPID, ["--launcher-skip", "-unknown"])
    removed = service.uninstall(APPID)
    assert removed["args"] == ["--launcher-skip"]
    assert removed["overrides"] == ["dxgi=n,b", "dinput8=n,b"]
    assert not (target / "dinput8.dll").exists()


def test_capture_moves_gamescope_shot_and_keeps_a_few(tmp_path):
    from upscalers import capture

    def fake_run(verb, path):
        Path(path).write_bytes(b"\x89PNG fake")
        return 0, ""

    folder = tmp_path / "compare"
    for index in range(capture.KEEP + 2):
        shot = capture.take(folder, f"s{index}", run=fake_run, scratch=str(tmp_path))
        os.utime(shot, (index, index))
    assert len(list(folder.glob("*.png"))) == capture.KEEP
    assert capture.data_url(shot).startswith("data:image/png;base64,")

    with pytest.raises(capture.CaptureError):
        capture.take(folder, "bad", run=lambda *a: (1, ""), scratch=str(tmp_path))


def test_report_explains_an_install_from_the_bundle_alone(steam, fake_catalog, proc):
    home, game = steam
    root = home / ".local/share/Steam"
    _write(root / "config/config.vdf",
           '"InstallConfigStore" { "Software" { "Valve" { "Steam" { "CompatToolMapping" { "%s" { "name" "proton_experimental" } } } } } }' % APPID)
    _write(root / "userdata/123/config/localconfig.vdf",
           '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" { "%s" { "LaunchOptions" "WINEDLLOVERRIDES=\\"dxgi=n,b\\" %%command%%" } } } } } }' % APPID)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    target = game / "bin/x64_dx12"
    log = _write(target / "OptiScaler.log", "[W] OptiScaler v0.9.4 loaded\n[I] VulkanSpoofing noise\n[E] hkD3D12CreateDevice ppDevice is nullptr\n")
    future = time.time() + 5
    os.utime(log, (future, future))
    (target / "amdxcffx64.dll").write_bytes(b"tampered")
    prefix = root / "steamapps/compatdata" / APPID
    _write(prefix / "version", "11.0-100")
    _write(prefix / "config_info", "11.0-100\n" + str(root / "steamapps/common/Proton 11.0/files/share/fonts") + "/\n")
    _write(root / "steamapps/common/Proton 11.0/version", "1795447021 proton-11.0-3-x86_64\n")

    report = service.report()
    game_report = report["games"][0]
    assert game_report["steam"]["compat_tool"] == "proton_experimental"
    assert game_report["proton_prefix"]["runtime"] == {"tool": "Proton 11.0", "build": "proton-11.0-3-x86_64"}
    assert "launch_options" not in game_report["steam"]
    assert game_report["steam"]["launch_diagnostics"]["command_placeholder"] is True
    assert game_report["steam"]["launch_diagnostics"]["dll_overrides"] == [{"name": "dxgi", "mode": "n,b"}]
    assert game_report["manifest"]["changed"] == ["amdxcffx64.dll"]
    assert game_report["ini"]["FSR.Fsr4Update"] == "true"
    assert game_report["log_verdict"] == "loaded"
    assert any("ppDevice" in line for line in game_report["log_excerpt"])
    assert not any("VulkanSpoofing" in line for line in game_report["log_excerpt"])
    assert "kernel" in report["environment"]


def _shortcuts_vdf(entries: list[dict]) -> bytes:
    def string(key, value):
        return b"\x01" + key.encode() + b"\0" + value.encode() + b"\0"

    def number(key, value):
        return b"\x02" + key.encode() + b"\0" + int(value).to_bytes(4, "little")

    body = b""
    for index, entry in enumerate(entries):
        fields = number("appid", entry["appid"]) + string("AppName", entry["name"]) \
            + string("Exe", entry["exe"]) + string("StartDir", entry["start"])
        body += b"\x00" + str(index).encode() + b"\0" + fields + b"\x08"
    return b"\x00shortcuts\0" + body + b"\x08\x08"


def test_non_steam_shortcut_installs_like_any_game(steam, fake_catalog, proc):
    home, _ = steam
    folder = home / "Games/Cracked Game"
    exe = _write(folder / "bin/game.exe", b"MZ" + b"\0" * 64)
    shortcut_id = 3123456789
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf([
        {"appid": shortcut_id, "name": "Cracked Game", "exe": f'"{exe}"', "start": f'"{folder}"'},
    ]))
    service = _service(steam, fake_catalog, proc)
    detail = service.game(str(shortcut_id))
    assert detail["shortcut"] is True
    assert detail["name"] == "Cracked Game"
    assert detail["analysis"]["exe"] == "bin/game.exe"
    service.install(str(shortcut_id), {"build": "fsr-test"})
    assert (folder / "bin/dxgi.dll").read_bytes() == b"injector"


def test_a_shortcuts_sessions_resolve_its_stable_key_to_the_live_appid(steam, fake_catalog, proc):
    home, _ = steam
    folder = home / "Games/Cracked Game"
    exe = _write(folder / "bin/game.exe", b"MZ" + b"\0" * 64)
    shortcut_id = 3123456789
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf([
        {"appid": shortcut_id, "name": "Cracked  Game", "exe": f'"{exe}"', "start": f'"{folder}"'},
    ]))
    service = _service(steam, fake_catalog, proc)
    service.mark_delay = 0
    service.install(str(shortcut_id), {"build": "fsr-test"})
    assert service.session_injections("ns:cracked game")["optiscaler"]["build"] == "fsr-test"
    service.session_outcome({"appid": "ns:cracked game", "start": "launch", "ended_by": "game_stopped", "outcome": "short",
                             "seconds": 20, "injections": {"optiscaler": {"build": "fsr-test"}},
                             "process": [{"names": ["game.exe"]}]})
    assert [item["build"] for item in service.game(str(shortcut_id))["failed_builds"]] == ["fsr-test"]


def test_clean_name_drops_release_tags():
    from upscalers.identify import clean_name
    assert clean_name("Cyberpunk.2077.v2.13-[FitGirl Repack]") == "Cyberpunk 2077"
    assert clean_name("ELDEN_RING-CODEX (Build 12345)") == "ELDEN RING"


def test_identity_prefers_appid_left_by_the_release(tmp_path):
    from upscalers.identify import identify
    root = tmp_path / "Game"
    _write(root / "bin/steam_emu.ini", "[Settings]\nAppId=1091500\n")
    exe = _write(root / "bin/game.exe", b"MZ")
    result = identify("Whatever [DODI]", root, exe, search=lambda term: pytest.fail("no search needed"))
    assert result["steam_appid"] == 1091500 and result["source"] == "steam_emu.ini"


def test_identity_falls_back_to_store_search_on_the_clean_name(tmp_path):
    from upscalers.identify import identify
    root = tmp_path / "The.Witcher.3.v4.04-GOG"
    exe = _write(root / "witcher3.exe", b"MZ")
    asked = []

    def search(term):
        asked.append(term)
        return [{"id": 999, "name": "Witcher Fan Kit"}, {"id": 292030, "name": "The Witcher 3: Wild Hunt"}]

    result = identify("The Witcher 3 [FitGirl Repack]", root, exe, search=search)
    assert asked[0] == "The Witcher 3"
    assert result["steam_appid"] == 292030 and result["source"] == "store:shortcut"


def test_identity_matches_a_game_sold_as_an_edition():
    from upscalers.identify import best_match
    items = [{"id": 3669870, "name": "CONTROL Resonant"}, {"id": 870780, "name": "CONTROL Ultimate Edition"},
             {"id": 1759150, "name": "Space Control"}]
    assert best_match("Control", items)["id"] == 870780


@pytest.mark.parametrize("name", ["Metro Exodus", "Metro Exodus Enhanced Edition"])
def test_identity_tells_a_game_from_the_edition_sold_apart(name):
    from upscalers.identify import best_match
    items = [{"id": 1, "name": "Metro Exodus Enhanced Edition"}, {"id": 2, "name": "Metro Exodus"}]
    assert best_match(name, items)["name"] == best_match(name, items[::-1])["name"] == name


def test_an_old_store_match_is_looked_up_again_without_losing_it_offline(steam, fake_catalog, proc):
    home, _ = steam
    exe = _write(home / "Games/Control/Control.exe", b"MZ" + b"\0" * 64)
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf([
        {"appid": 3000000001, "name": "Control", "exe": f'"{exe}"', "start": f'"{exe.parent}"'},
    ]))
    service = _service(steam, fake_catalog, proc)
    old = {"steam_appid": 1759150, "name": "Space Control", "source": "store:shortcut", "query": "Control"}
    service.state["games"]["3000000001"] = {"identity": dict(old)}
    asked = []
    service.search = lambda term: asked.append(term) or []
    assert service.game("3000000001")["identity"] == old
    assert service.game("3000000001")["identity"] == old and len(asked) == 1

    service = _service(steam, fake_catalog, proc)
    service.state["games"]["3000000001"] = {"identity": dict(old)}
    service.search = lambda term: [{"id": 870780, "name": "CONTROL Ultimate Edition"}]
    assert service.game("3000000001")["identity"]["steam_appid"] == 870780
    chosen = {"steam_appid": 1759150, "name": "Space Control", "source": "user"}
    service.state["games"]["3000000001"]["identity"] = chosen
    assert service.game("3000000001")["identity"] == chosen


def test_shortcut_identity_applies_the_steam_recipe(steam, fake_catalog, proc, monkeypatch):
    home, _ = steam
    folder = home / "Games/W3"
    exe = _write(folder / "bin/x64_dx12/witcher3.exe", b"MZ" + b"\0" * 64)
    _write(folder / "steam_appid.txt", "292030")
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf([
        {"appid": 3000000001, "name": "W3 GOTY", "exe": f'"{exe}"', "start": f'"{folder}"'},
    ]))
    service = _service(steam, fake_catalog, proc)
    detail = service.game("3000000001")
    assert detail["identity"]["steam_appid"] == 292030
    assert detail["recipe"] is True
    result = service.install("3000000001", {"build": "fsr-test"})
    assert result["args"] == ["--launcher-skip", "-dx12"]


def test_shortcut_hint_covers_shortcuts_missing_from_vdf(steam, fake_catalog, proc, tmp_path):
    home, _ = steam
    native = _write(home / "Downloads/Port-x86_64.appimage", b"ELF")
    windows = _write(home / "Games/Other/game.exe", b"MZ" + b"\0" * 64)
    service = _service(steam, fake_catalog, proc)
    linux = service.game("2953644062", {"exe": f'"{native}"', "dir": "", "name": "Bloodborne"})
    assert linux["native"] is True and linux["analysis"]["target"] is None
    with pytest.raises(UpscalerError, match="native_game"):
        service.install("2953644062", {"build": "fsr-test"})
    win = service.game("2000000001", {"exe": f'"{windows}"', "dir": "", "name": "Other"})
    assert win["native"] is False and win["analysis"]["exe"] == "game.exe"
    assert service.compatibility(["1"]) == {}
    assert "1" not in service.state["games"]


def test_fg_routes_follow_the_wiki_ranking_and_each_generation():
    both = {"dlssg": ["a"], "fsrfg": ["b"], "streamline": ["c"]}
    # Off NVIDIA the game's own FSR FG wins: DLSSG needs spoofing the game may refuse.
    assert catalog.fg_plan("rdna3", both, generation=10, streamline=2)["input"] == "fsrfg"
    assert catalog.fg_plan("nvidia", both, generation=10, streamline=2)["input"] == "dlssg"
    sl2 = {"dlssg": ["a"], "streamline": ["c"]}
    v10 = catalog.fg_plan("rdna3", sl2, generation=10, apis=["d3d12"], streamline=2)
    assert (v10["input"], v10["output"], v10["follows_game"], v10["route"]) == ("dlssg", "fsrfg", True, "game")
    assert catalog.fg_overrides(v10, True)["FrameGen.Enabled"] == "auto"
    assert catalog.fg_plan("rdna3", sl2, generation=9, streamline=2)["input"] == "dlssg"
    # 0.9 cannot read DLSSG through Streamline 1; Nukem's bridge can.
    assert catalog.fg_plan("rdna3", sl2, generation=9, streamline=1)["input"] == "nukems"
    sl1_v10 = catalog.fg_plan("rdna3", sl2, generation=10, streamline=1)
    assert sl1_v10["input"] == "dlssg" and catalog.fg_overrides(sl1_v10, True)["FrameGen.Enabled"] == "true"
    assert catalog.fg_plan("rdna3", {"fsrfg": ["b"]})["input"] == "fsrfg"
    assert catalog.fg_plan("rdna3", {"xefg": ["b"]})["route"] == "optiscaler"
    assert catalog.fg_plan("rdna3", {"xefg": ["b"]}, generation=10)["input"] == "xefg"
    assert catalog.fg_plan("intel", {"xefg": ["b"], "fsrfg": ["c"]}, generation=10)["input"] == "xefg"
    assert catalog.fg_plan("rdna3", {"xefg": ["b"], "fsrfg": ["c"]}, generation=10)["input"] == "fsrfg"


def test_xemfg_multiplier_uses_the_published_xefg_keys_only_on_xefg():
    intel = catalog.fg_plan("intel", {"fsrfg": ["game.dll"]}, generation=9, apis=["d3d12"])
    assert intel["output"] == "xefg"
    assert catalog.fg_overrides(intel, True, multiplier=3)["XeFG.InterpolationCount"] == "2"
    native = catalog.fg_plan("intel", {"xefg": ["libxess_fg.dll"]}, generation=10, apis=["d3d12"])
    assert catalog.fg_overrides(native, True, multiplier=4)["XeFG.OverrideInterpolationCount"] == "3"
    amd = catalog.fg_plan("rdna3", {"fsrfg": ["game.dll"]}, generation=9, apis=["d3d12"])
    assert "XeFG.InterpolationCount" not in catalog.fg_overrides(amd, True)


def test_xemfg_runtime_reports_requested_value_separately_from_device_limit(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    _steam_build(steam, "99")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("rdna2", "intel")))
    service = UpscalerService(str(steam[0]), str(fake_catalog), "intel", proc=str(proc), arc_mfg=True)
    service.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "game", "fg_multiplier": 4})
    _write(target / "OptiScaler.log", (
        "[15:49:22.612234] [I] XeFG_Dx12::CreateSwapchainContext XeFG context created\n"
        "[15:49:22.613035] [I] XeFG_Dx12::CreateSwapchain1Internal Max supported interpolations: 1\n"
        "[15:49:23.396386] [I] XeFG_Dx12::CreateSwapchain1Internal XeFG swapchain created\n"
        "[15:51:10.058021] [I] XeFG_Dx12::Activate SetEnabled: true, result: XEFG_SWAPCHAIN_RESULT_SUCCESS (0)\n"
        "[15:51:10.062280] [I] XeFG_Dx12::Dispatch Interpolation count changed -1 -> 1\n"
    ))

    live = service.live(APPID)
    assert live["xefg_requested_multiplier"] == 4
    assert live["xefg_max_multiplier"] == 2
    assert live["xefg_selected_multiplier"] == 2
    observed = service.diagnose(APPID)["current"]["observed"]
    assert observed["xefg_max_interpolations"] == 1
    assert observed["xefg_selected_interpolations"] == 1
    assert service.report()["games"][0]["current"]["applied"]["options"]["fg_multiplier"] == 4


def test_xemfg_install_configure_and_report_only_for_intel(steam, fake_catalog, proc, monkeypatch, generic_dx12_recipe):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    _steam_build(steam, "99")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("rdna2", "intel")))
    old_intel = UpscalerService(str(steam[0]), str(fake_catalog), "intel", proc=str(proc))
    assert old_intel.overview()["xemfg_available"] is False
    with pytest.raises(UpscalerError, match="xemfg_unavailable"):
        old_intel.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "game", "fg_multiplier": 3})
    intel = UpscalerService(str(steam[0]), str(fake_catalog), "intel", proc=str(proc), arc_mfg=True)
    assert intel.overview()["xemfg_available"] is True
    intel.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "game", "fg_multiplier": 3})
    path = target / "OptiScaler.ini"
    assert ini.read(path.read_text(), "XeFG.InterpolationCount") == "2"
    path.write_text(ini.apply(path.read_text(), {"XeFG.OverrideInterpolationCount": "7"}))
    assert intel.game(APPID)["install"]["options"]["fg_multiplier"] == 3
    assert intel.diagnose(APPID)["current"]["applied"]["ini"]["XeFG.InterpolationCount"] == "2"
    report = intel.report()
    assert report["games"][0]["current"]["applied"]["options"]["fg_multiplier"] == 3
    assert report["games"][0]["current"]["applied"]["ini"]["XeFG.InterpolationCount"] == "2"
    intel.configure(APPID, {"fg": "on", "fg_route": "game", "fg_multiplier": 4})
    assert ini.read(path.read_text(), "XeFG.InterpolationCount") == "3"
    intel.configure(APPID, {"fg": "off"})
    assert ini.read(path.read_text(), "XeFG.InterpolationCount") == "auto"
    assert ini.read(path.read_text(), "XeFG.OverrideInterpolationCount") == "7"
    intel.uninstall(APPID)
    report_fixture = json.loads((Path(__file__).parent / "fixtures/upscalers/xemfg_1453.json").read_text())
    amd = UpscalerService(str(steam[0]), str(fake_catalog), report_fixture["gpu"], proc=str(proc))
    with pytest.raises(UpscalerError, match="xemfg_unavailable"):
        amd.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "game", "fg_multiplier": 3})
    assert not path.exists()


def test_xemfg_does_not_replace_a_later_manual_ini_value(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    _steam_build(steam, "99")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("rdna2", "intel")))
    intel = UpscalerService(str(steam[0]), str(fake_catalog), "intel", proc=str(proc), arc_mfg=True)
    intel.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "game", "fg_multiplier": 3})
    path = target / "OptiScaler.ini"
    path.write_text(ini.apply(path.read_text(), {"XeFG.InterpolationCount": "1"}))
    intel.configure(APPID, {"fg": "off"})
    assert ini.read(path.read_text(), "XeFG.InterpolationCount") == "1"


def test_optifg_is_a_choice_and_never_offered_without_dx12():
    plan = catalog.fg_plan("rdna3", {"fsrfg": ["b"]}, apis=["d3d12"], route="optiscaler")
    assert plan["input"] == "upscaler" and set(plan["routes"]) == {"game", "optiscaler"}
    assert catalog.fg_overrides(plan, True)["OptiFG.HUDFix"] == "true"
    assert catalog.fg_route_plan(plan, "game")["input"] == "fsrfg"
    assert catalog.fg_plan("intel", {}, apis=["vulkan"]) is None
    vulkan = catalog.fg_plan("intel", {"dlssg": ["a"]}, apis=["vulkan"], streamline=2)
    assert vulkan["output"] == "fsrfg" and list(vulkan["routes"]) == ["game"]
    assert catalog.fg_overrides(None, False)["FrameGen.FGInput"] == "nofg"


def test_optiscaler_files_never_count_as_the_games_generator(tmp_path):
    root = tmp_path / "Game"
    _write(root / "game.exe", b"MZ")
    _write(root / "OptiScaler/amd_fidelityfx_framegeneration_dx12.dll", b"v10 bundle")
    _write(root / "libxess_fg.dll", b"ours")
    _write(root / "amd_fidelityfx_upscaler_dx12.dll", b"ours, game had one")
    _write(root / games.MANIFEST_DIR / "manifest.json", json.dumps({
        "files": {"libxess_fg.dll": "", "amd_fidelityfx_upscaler_dx12.dll": ""},
        "backups": ["amd_fidelityfx_upscaler_dx12.dll"]}))
    inputs = games.analyze(root)["inputs"]
    assert "fsrfg" not in inputs and "xefg" not in inputs
    assert inputs["fsr31"] == ["amd_fidelityfx_upscaler_dx12.dll"]


def test_frame_generation_is_written_on_install_and_toggled_after(steam, fake_catalog, proc, generic_dx12_recipe):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, fake_catalog, proc)
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    assert service.game(APPID)["fg_plan"]["input"] == "fsrfg"
    service.install(APPID, {"build": "fsr-test", "fg": "on"})
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "FrameGen.Enabled") == "true"
    assert ini.read(text, "FrameGen.FGInput") == "fsrfg"
    service._game_state(APPID)["install"]["fg_plan"] = {"input": "nukems", "output": "nukems", "source": "game", "experimental": False}
    service.configure(APPID, {"fg": "on", "fg_route": "game"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "FrameGen.FGInput") == "fsrfg"
    service.configure(APPID, {"fg": "on", "fg_route": "optiscaler"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "FrameGen.FGInput") == "upscaler"
    service.configure(APPID, {"fg": "off"})
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "FrameGen.Enabled") == "false"
    assert ini.read(text, "FrameGen.FGOutput") == "nofg"

    log = _write(target / "OptiScaler.log", "[I] FSRFG_Dx12::Activate D3D12_Configure Enabled: true, result: FFX_API_RETURN_OK (0)\n")
    future = time.time() + 5
    os.utime(log, (future, future))
    assert service.live(APPID)["fg"] is True

    log.write_text("[I] FrameGen.FGInput: fsrfg\n")
    os.utime(log, (future, future))
    assert service.live(APPID)["fg"] is None
    log.write_text("[I] FSRFG_Dx12::Deactivate D3D12_Configure Enabled: false, result: FFX_API_RETURN_OK (0)\n")
    os.utime(log, (future, future))
    assert service.live(APPID)["fg"] is False
    log.write_text("[W] XeFGInputs::Redirect OptiScaler's library is missing exports of the game's, not redirecting\n"
                   "[I] XeFGInputs::Hook XeFG passthrough: false\n")
    os.utime(log, (future, future))
    assert service.live(APPID)["fg"] is None
    assert service.live(APPID)["fg_toggle"] is False


def test_beta_build_uses_the_v10_subfolder_layout(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    beta = Asset(catalog.OPTISCALER_BETA, "opti10.7z", hashlib.sha256(b"v10").hexdigest(), 3, ("http://invalid",), archive=True, generation=10)
    monkeypatch.setitem(catalog.ASSETS, catalog.OPTISCALER_BETA, beta)
    monkeypatch.setitem(catalog.BUILDS, "beta", Build(
        "beta", "fsr", "4.1.2", ("rdna2",), 3, 2, assets=("extra",), archive=catalog.OPTISCALER_BETA,
        channel="beta", extra_dir="OptiScaler", ini={"FSR.Fsr4GpuSupport": "4"},
        models=(("lite", {"FSR.Fsr4GpuSupport": "4"}), ("full", {"FSR.Fsr4GpuSupport": "2"}))))
    unpacked = fake_catalog / "cache" / beta.sha256 / "unpacked"
    _write(unpacked / "OptiScaler.dll", b"v10 injector")
    _write(unpacked / "OptiScaler.ini", "[FSR]\nFsr4GpuSupport=auto\n")
    _write(unpacked / "OptiScaler/amd_fidelityfx_upscaler_dx12.dll", b"ffx 4.1.2")
    _write(unpacked / "OptiScaler/Streamlined_fetcher_windows.bat", b"bat")
    _write(unpacked / "setup_linux.sh", b"junk")
    _write(unpacked / ".complete", beta.sha256)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "beta"})
    assert (target / "dxgi.dll").read_bytes() == b"v10 injector"
    assert (target / "OptiScaler/amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"ffx 4.1.2"
    assert (target / "OptiScaler/amdxcffx64.dll").read_bytes() == b"provider"
    assert not (target / "OptiScaler/Streamlined_fetcher_windows.bat").exists()
    # The game's own FFX dll stays untouched in the exe folder.
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4GpuSupport") == "4"
    service.configure(APPID, {"model": "full"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4GpuSupport") == "2"
    service.configure(APPID, {"model": "bogus"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4GpuSupport") == "4"
    service.uninstall(APPID)
    assert not (target / "OptiScaler").exists()


def test_log_reader_understands_optiscaler_10(tmp_path):
    log = _write(tmp_path / "OptiScaler.log",
                 "[00:05:24.702753] [W] OptiScaler v10.0.0-dev (ab379b25) (20261102_120120) loaded\n"
                 "[00:06:04.046244] [I] TryCreateOptiFeature Creating FSR 3.X upscaler feature\n"
                 "[00:06:04.046456] [I] IFeature::SetInitParameters Render Resolution: 936x624, Display Resolution 1440x960, Quality: 1\n")
    facts = logread.read(log.parent)
    assert facts["version"] == "10.0.0-dev"
    assert facts["upscaler"] == "FSR 3.X"
    assert logread.verdict(facts) == "active"


def test_streamline_version_comes_from_any_version_string(monkeypatch):
    monkeypatch.setattr(games.pe, "version_strings", lambda _: {"OriginalFilename": "SHA: 98614dad6 v2.14.1-rc0"})
    assert games.streamline_major(Path("sl.interposer.dll")) == 2
    monkeypatch.setattr(games.pe, "version_strings", lambda _: {"FileVersion": "1.5.0.0"})
    assert games.streamline_major(Path("sl.interposer.dll")) == 1
    monkeypatch.setattr(games.pe, "version_strings", lambda _: {})
    assert games.streamline_major(Path("sl.interposer.dll")) is None


def test_fsr_inputs_are_not_reported_as_dlss(tmp_path):
    log = _write(tmp_path / "OptiScaler.log",
                 "[I] ffxCreateContext_Dx12 context created: 1EE8\n"
                 "[I] CreateDLSSContext renderWidth: 936, maxWidth: 1440, ratio: 1.5384616\n"
                 "[I] FSRFG_Dx12::Activate D3D12_Configure Enabled: true, result: FFX_API_RETURN_OK (0)\n")
    facts = logread.read(log.parent)
    assert facts["input"] == "FSR3" and facts["fg"]


def test_hotkeys_only_reach_a_running_patched_game(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    pressed = []
    service.press = pressed.append
    with pytest.raises(UpscalerError, match="not_patched"):
        service.press_key(APPID, "menu")
    service.install(APPID, {"build": "fsr-test"})
    with pytest.raises(UpscalerError, match="not_running"):
        service.press_key(APPID, "menu")
    assert pressed == []


def test_virtual_key_press_writes_down_and_up(tmp_path, monkeypatch):
    from upscalers import keys
    calls = []
    monkeypatch.setattr(keys.fcntl, "ioctl", lambda fd, req, *a: calls.append(req))
    device = tmp_path / "uinput"
    device.write_bytes(b"")
    keys.press("fg", str(device), sleep=lambda _: None)
    data = device.read_bytes()
    events = [keys._EVENT.unpack_from(data, len(keys._device_blob()) + i * keys._EVENT.size) for i in range(4)]
    assert [(e[2], e[3], e[4]) for e in events] == [(1, 107, 1), (0, 0, 0), (1, 107, 0), (0, 0, 0)]
    assert calls[-2:] == [keys.UI_DEV_CREATE, keys.UI_DEV_DESTROY]
    with pytest.raises(keys.HotkeyError):
        keys.press("nope", str(device))


def test_optifg_counts_as_running_once_its_context_exists(tmp_path):
    lines = ("[I] FrameGen.FGInput: {}\n"
             "[I] FSRFG_Dx12::CreateContext D3D12_CreateContext result: 0\n")
    log = _write(tmp_path / "OptiScaler.log", lines.format("upscaler"))
    assert logread.read(log.parent)["fg"]
    log.write_text(lines.format("fsrfg"))
    facts = logread.read(log.parent)
    assert "fg" not in facts and "fg_input" not in facts and "fg_context" not in facts


def test_the_last_fg_toggle_wins(tmp_path):
    log = _write(tmp_path / "OptiScaler.log",
                 "[I] FrameGen.FGInput: upscaler\n"
                 "[I] FSRFG_Dx12::CreateContext D3D12_CreateContext result: 0\n"
                 "[I] FSRFG_Dx12::Deactivate D3D12_Configure Enabled: false, result: FFX_API_RETURN_OK (0)\n")
    assert logread.read(log.parent)["fg_state"] == "false"


def test_unified_fsr31_dll_counts_as_the_games_frame_generation(tmp_path):
    root = tmp_path / "Game"
    _write(root / "Game.exe", b"MZ")
    _write(root / "amd_fidelityfx_dx12.dll", b"ffx 3.1")
    inputs = games.analyze(root)["inputs"]
    assert inputs["fsr31"] and inputs["fsrfg"]


# ---- Heroic and Lutris shortcuts ------------------------------------------------------------



def test_launcher_shortcuts_are_recognised():
    assert launchers.identify('"flatpak"', 'run com.heroicgameslauncher.hgl --no-gui "heroic://launch?appName=Fortnite&runner=legendary"') == ("heroic", "Fortnite", "legendary")
    assert launchers.identify("/usr/bin/heroic", '"heroic://launch/gog/1207658924"') == ("heroic", "1207658924", "gog")
    assert launchers.identify('"/home/deck/.local/share/heroic/wrappers/legendary-Quail.desktop"', "") == ("heroic", "Quail", "legendary")
    assert launchers.identify('"lutris"', "'lutris:rungameid/42'") == ("lutris", "42", None)
    assert launchers.identify("/home/deck/.local/share/applications/lutris-witcher-3.sh", "") == ("lutris", "slug:witcher-3", None)
    assert launchers.identify("/games/Game.exe", "-dx12") is None


def test_heroic_game_gets_overrides_in_its_own_config(tmp_path):
    home = tmp_path
    game = tmp_path / "Games/Heroic/Quail"
    _write(game / "Binaries/Quail.exe", b"MZ")
    base = home / ".config/heroic"
    _write(base / "legendaryConfig/legendary/installed.json", json.dumps({
        "Quail": {"install_path": str(game), "executable": "Binaries/Quail.exe", "title": "Quail", "platform": "Windows"}}))
    _write(base / "GamesConfig/Quail.json", json.dumps({"Quail": {"enviromentOptions": [
        {"key": "WINEDLLOVERRIDES", "value": "winmm=n,b"}, {"key": "DXVK_HUD", "value": "1"}]}}))
    found = launchers.find(str(home), "heroic", "Quail", "legendary")
    assert found.root == game and found.exe == "Binaries/Quail.exe" and not found.native
    launchers.set_overrides(found, ["dxgi"])
    env = json.loads(found.config.read_text())["Quail"]["enviromentOptions"]
    assert {"key": "WINEDLLOVERRIDES", "value": "winmm=n,b;dxgi=n,b"} in env and {"key": "DXVK_HUD", "value": "1"} in env
    launchers.set_overrides(found, ["dxgi"], remove=True)
    env = json.loads(found.config.read_text())["Quail"]["enviromentOptions"]
    assert {"key": "WINEDLLOVERRIDES", "value": "winmm=n,b"} in env


def test_lutris_game_gets_wine_overrides_in_its_yaml(tmp_path):
    import sqlite3
    home = tmp_path
    data = home / ".local/share/lutris"
    (data / "games").mkdir(parents=True)
    with sqlite3.connect(data / "pga.db") as db:
        db.execute("CREATE TABLE games (id INTEGER, name TEXT, slug TEXT, configpath TEXT)")
        db.execute("INSERT INTO games VALUES (42, 'The Witcher 3', 'witcher-3', 'witcher-3-1700000000')")
    exe = _write(tmp_path / "Games/witcher/bin/x64_dx12/witcher3.exe", b"MZ")
    yml = data / "games/witcher-3-1700000000.yml"
    yml.write_text(f"game:\n  exe: {exe}\n  prefix: /home/deck/Games/witcher\nsystem:\n  env:\n    DXVK_ASYNC: '1'\nwine:\n  version: ge-proton\n")
    found = launchers.find(str(home), "lutris", "42")
    assert found.root == exe.parent and found.exe == "witcher3.exe"
    launchers.set_overrides(found, ["dxgi"])
    text = yml.read_text()
    assert "wine:\n  overrides:\n    dxgi: n,b\n  version: ge-proton" in text and "DXVK_ASYNC: '1'" in text
    launchers.set_overrides(found, ["dxgi"], remove=True)
    assert "overrides" not in yml.read_text() and "version: ge-proton" in yml.read_text()


@pytest.mark.parametrize("theirs", ["dxgi=n;winmm=n,b", "winmm=n,b;dxgi,version=b"])
def test_a_launchers_own_overrides_come_back_as_they_were(tmp_path, theirs):
    path = _write(tmp_path / "Quail.json", json.dumps({"Quail": {"other": 1, "enviromentOptions": [{"key": "WINEDLLOVERRIDES", "value": theirs}]}}))
    game = launchers.LauncherGame("heroic", "Quail", "Quail", tmp_path, "Quail.exe", False, path)

    def modes():
        value = json.loads(path.read_text())["Quail"]["enviromentOptions"][0]["value"]
        return {name: mode for part in value.split(";") for names, mode in [part.split("=")] for name in names.split(",")}

    original = modes()
    before = launchers.set_overrides(game, ["dxgi"])
    assert modes() == {**original, "dxgi": "n,b"}
    launchers.set_overrides(game, ["dxgi"])
    launchers.set_overrides(game, ["dxgi"], remove=True, before=before)
    assert modes() == original and json.loads(path.read_text())["Quail"]["other"] == 1


def test_every_override_the_user_wrote_twice_or_with_a_comment_stays(tmp_path):
    entries = [{"key": "WINEDLLOVERRIDES", "value": "dinput8=n"}, {"key": "A", "value": "1"}, {"key": "WINEDLLOVERRIDES", "value": "dxgi=b"}]
    path = _write(tmp_path / "Quail.json", json.dumps({"Quail": {"enviromentOptions": entries}}))
    game = launchers.LauncherGame("heroic", "Quail", "Quail", tmp_path, "Quail.exe", False, path)
    before = launchers.set_overrides(game, ["dxgi"])
    launchers.set_overrides(game, ["dxgi"], remove=True, before=before)
    assert json.loads(path.read_text())["Quail"]["enviromentOptions"] == entries
    text = "wine:\n  overrides:\n    dxgi: 'disabled' # mine\n    winmm: n\n"
    path = _write(tmp_path / "quail.yml", text)
    game = launchers.LauncherGame("lutris", "1", "Quail", tmp_path, "Quail.exe", False, path)
    before = launchers.set_overrides(game, ["dxgi"])
    launchers.set_overrides(game, ["dxgi"], remove=True, before=before)
    assert sorted(path.read_text().splitlines()) == sorted(text.splitlines())


@pytest.mark.parametrize("content", ["{", "[]", '{"Quail": {"enviromentOptions": "x"}}'])
def test_an_unreadable_heroic_config_is_never_replaced(tmp_path, content):
    path = _write(tmp_path / "Quail.json", content)
    game = launchers.LauncherGame("heroic", "Quail", "Quail", tmp_path, "Quail.exe", False, path)
    with pytest.raises(OSError):
        launchers.set_overrides(game, ["dxgi"])
    assert path.read_text() == content


def test_a_finished_job_can_still_be_read_after_another_one_starts(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    first = service.begin("uninstall", APPID)
    service._update_job(state="done", result={"kept": []})
    second = service.begin("uninstall", APPID)
    assert service.job(first)["state"] == "done" and service.job()["id"] == second
    assert service.job("unknown") is None


def test_heroic_shortcut_installs_with_overrides_in_heroic(steam, fake_catalog, proc):
    home, _ = steam
    game = home / "Games/Heroic/Quail"
    _write(game / "Quail.exe", b"MZ" + b"\0" * 4096)
    base = home / ".var/app/com.heroicgameslauncher.hgl/config/heroic"
    _write(base / "legendaryConfig/legendary/installed.json", json.dumps({
        "Quail": {"install_path": str(game), "executable": "Quail.exe", "title": "Quail", "platform": "Windows"}}))
    hint = {"exe": '"flatpak"', "dir": "", "name": "Quail",
            "opts": 'run com.heroicgameslauncher.hgl --no-gui "heroic://launch?appName=Quail&runner=legendary"'}
    service = _service(steam, fake_catalog, proc)
    detail = service.game("3000000001", hint)
    assert detail["native"] is False and detail["analysis"]["exe"] == "Quail.exe"
    result = service.install("3000000001", {"build": "fsr-test"})
    assert result["overrides"] == [] and result["launcher"] == "heroic"
    assert (game / "dxgi.dll").read_bytes() == b"injector"
    env = json.loads((base / "GamesConfig/Quail.json").read_text())["Quail"]["enviromentOptions"]
    assert env == [{"key": "WINEDLLOVERRIDES", "value": "dxgi=n,b"}]
    removed = service.uninstall("3000000001")
    assert removed["overrides"] == [] and not (game / "dxgi.dll").exists()
    assert json.loads((base / "GamesConfig/Quail.json").read_text())["Quail"]["enviromentOptions"] == []


# ---- lsfg-vk ----------------------------------------------------------------------------------



def _lsfg_bundle(root):
    from test_upscalers_lsfg_update import payload
    payload(root, b"official")
    _write(root / "bin/lsfg-vk-ui", b"ui")
    return root


def test_lsfg_installs_the_layer_and_writes_per_game_profiles(steam, tmp_path):
    home, _ = steam
    library = home / ".local/share/Steam"
    _write(library / "steamapps/appmanifest_993090.acf", '"AppState"\n{\n "appid" "993090"\n}\n')
    dll = _write(library / "steamapps/common/Lossless Scaling/lsfg-vk.dll", b"dll")
    tool = lsfg.Lsfg(str(home), tmp_path / "state")
    status = tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    assert status["installed"] and status["lossless"] and status["dll"] == str(dll)
    assert not (home / ".local/bin/lsfg-vk-ui").exists()
    result = tool.set_game("123", "Game", {"multiplier": 3, "flow": "performance", "performance": True},
                           exe="bin/Game.exe")
    assert result["env"] == {**lsfg.HDR_ENV, "PDC_LOSSLESS": "1", "DISABLE_LSFGVK": "1",
                             "DISABLE_LSFG": "1", "LSFGVK_PROFILE": "pdc-123",
                             "LSFGVK_CONFIG": shlex.quote(str(home / lsfg.CONFIG))}
    config = (home / lsfg.CONFIG).read_text()
    import tomllib
    parsed = tomllib.loads(config)
    assert parsed["global"]["dll"] == str(dll)
    assert parsed["profile"] == [{"name": "pdc-123", "active_in": ["Game.exe"], "multiplier": 3,
                                  "flow_scale": 0.5, "performance_mode": True}]
    assert tool.set_game("123", "Game", None)["env"] == {}
    # The game may still be running with LSFGVK_PROFILE=pdc-123: its profile stays, generating nothing.
    assert tomllib.loads((home / lsfg.CONFIG).read_text())["profile"] == [{"name": "pdc-123", "multiplier": 1}]
    with pytest.raises(lsfg.LsfgError, match="lsfg_invalid"):
        tool.set_game("123", "Game", {"multiplier": 7})
    assert tool.uninstall()["cleared"] == ["123"]
    assert not (home / ".local" / lsfg.INSTALLED[lsfg.LAYER_FILES[0]]).exists() and not (home / lsfg.CONFIG).exists()


def _lsfg_tool(steam, tmp_path):
    home, _ = steam
    library = home / ".local/share/Steam"
    _write(library / "steamapps/appmanifest_993090.acf", '"AppState"\n{\n "appid" "993090"\n}\n')
    _write(library / "steamapps/common/Lossless Scaling/lsfg-vk.dll", b"dll")
    tool = lsfg.Lsfg(str(home), tmp_path / "state")
    tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    return home, tool


def _flow_scale(home):
    import tomllib
    return tomllib.loads((home / lsfg.CONFIG).read_text())["profile"][0]["flow_scale"]


def _pe_with_rcdata(ids):
    """A PE32+ whose resource section lists `ids` under RT_RCDATA, laid out as lsfg-vk reads it."""
    import struct
    data = bytearray(4096)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 64)
    data[64:68] = b"PE\0\0"
    struct.pack_into("<HH", data, 64 + 4, 0x8664, 1)
    struct.pack_into("<H", data, 64 + 20, 240)
    optional = 64 + 24
    struct.pack_into("<H", data, optional, 0x20B)
    struct.pack_into("<II", data, optional + 128, 0x1000, 0x800)
    struct.pack_into("<IIII", data, optional + 240 + 8, 0x1000, 0x1000, 0x800, 512)
    struct.pack_into("<HH", data, 512 + 12, 0, 1)
    struct.pack_into("<II", data, 512 + 16, 10, 0x80000000 | 0x18)
    struct.pack_into("<HH", data, 512 + 0x18 + 12, 0, len(ids))
    for index, ident in enumerate(ids):
        struct.pack_into("<II", data, 512 + 0x18 + 16 + index * 8, ident, 0x80000000)
    return bytes(data)


def test_lsfg_tells_a_dll_with_lsfg4_from_one_without(tmp_path):
    with_4 = _write(tmp_path / "new/lsfg-vk.dll", _pe_with_rcdata([*range(1, 94), *range(101, 164)]))
    without = _write(tmp_path / "old/lsfg-vk.dll", _pe_with_rcdata(list(range(1, 94))))
    assert lsfg.resource_ids(with_4) >= lsfg.LSFG4_RESOURCES
    assert lsfg.has_lsfg4(with_4) and not lsfg.has_lsfg4(without)
    assert not lsfg.has_lsfg4(_write(tmp_path / "junk.dll", b"MZ not a dll")) and not lsfg.has_lsfg4(None)
    # Steam swaps the file in place: a new version is read again.
    with_4.write_bytes(_pe_with_rcdata(list(range(1, 94))) + b"\0")
    assert not lsfg.has_lsfg4(with_4)


def test_lsfg_models_need_2_1_and_an_upgrade_keeps_existing_games_on_3_1(steam, tmp_path):
    import tomllib
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Old", {"multiplier": 2, "performance": True})
    # 2.0 rejects keys it doesn't know: no model, and Lossless Scaling 4 waits for the update.
    assert "model" not in tomllib.loads((home / lsfg.CONFIG).read_text())["profile"][0]
    with pytest.raises(lsfg.LsfgError, match="lsfg_update"):
        tool.set_game("2", "New", {"multiplier": 3, "model": lsfg.LSFG4})
    tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    # 2.1 would otherwise move saved games to LSFG 4.0 by itself.
    assert tomllib.loads((home / lsfg.CONFIG).read_text())["profile"][0]["model"] == lsfg.LSFG3
    tool.set_game("2", "New", {"multiplier": 3, "performance": True, "model": lsfg.LSFG4})
    profiles = {p["name"]: p for p in tomllib.loads((home / lsfg.CONFIG).read_text())["profile"]}
    # LSFG 4.0 is lsfg-vk's default, with its fallback; it has no light variant.
    assert "model" not in profiles["pdc-2"] and profiles["pdc-2"]["performance_mode"] is False
    assert "model" not in tool.status()["profiles"]["1"] and tool.status()["profiles"]["2"]["model"] == lsfg.LSFG4
    with pytest.raises(lsfg.LsfgError, match="lsfg_invalid"):
        tool.set_game("3", "Bad", {"model": "lsfg-5.0"})


def test_lsfg_profile_running_reads_the_game_process_environment(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    assert not service._lsfg_profile_running("123")
    _write(proc / "4242/environ", b"HOME=/home/deck\0LSFGVK_PROFILE=pdc-1234\0")
    _write(proc / "4243/environ", b"HOME=/home/deck\0LSFGVK_PROFILE=pdc-123\0ENABLE_GAMESCOPE_WSI=0\0")
    # Started by an earlier Panel: it reads the shared config, which changes made now don't reach.
    assert not service._lsfg_profile_running("123")
    _write(proc / "4243/environ", b"HOME=/home/deck\0PDC_LOSSLESS=1\0LSFGVK_PROFILE=pdc-123\0")
    _write(proc / "self/environ", b"LSFGVK_PROFILE=pdc-9\0")
    assert service._lsfg_profile_running("123")
    # Another game's profile, or a non-numeric entry, doesn't count.
    assert not service._lsfg_profile_running("9")


def test_lsfg_names_3_1_for_a_layer_an_earlier_panel_already_updated_to_2_1(steam, tmp_path):
    import tomllib
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Old", {"multiplier": 2, "performance": True})
    tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    # What an earlier Panel left: the 2.1 layer with a config that names no model, so lsfg-vk would run 4.0.
    config = home / lsfg.CONFIG
    config.write_text("".join(line for line in config.read_text().splitlines(True) if not line.startswith("model")))
    fresh = lsfg.Lsfg(str(home), tmp_path / "state")
    fresh.status()
    assert tomllib.loads(config.read_text())["profile"][0]["model"] == lsfg.LSFG3


def test_lsfg_keeps_a_line_break_in_a_game_name_inside_its_comment(steam, tmp_path):
    import tomllib
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Bad\n[[profile]]\nname = \"x\"", {"multiplier": 2})
    assert [row["name"] for row in tomllib.loads((home / lsfg.CONFIG).read_text())["profile"]] == ["pdc-1"]


@pytest.mark.parametrize("name", ["Bad\nname", "Bad\x01\x7fname", "Bad\udce9name"])
@pytest.mark.parametrize("arm", [False, True])
def test_lsfg_writes_its_config_again_when_an_earlier_panel_left_it_broken(steam, tmp_path, name, arm):
    import tomllib
    if arm:
        home, _ = steam
        for relative in lsfg.NATIVE_LAYER_FILES:
            _write(home / ".local" / relative, b"native")
        tool = lsfg.Lsfg(str(home), tmp_path / "state", arm=True)
        tool.install_native()
    else:
        home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", name, {"multiplier": 2}, name + ".exe")
    config = home / lsfg.CONFIG
    config.write_text(lsfg.MARKER + "\n# Bad\nname\n")
    lsfg.Lsfg(str(home), tmp_path / "state", arm=arm).status()
    rows = tomllib.loads(config.read_text())["game" if arm else "profile"]
    assert [row["exe" if arm else "name"] for row in rows] == ["pdc-1"]
    # Valid again: later sessions leave it, the user's edits included, byte for byte.
    config.write_text(config.read_text() + "# mine\n")
    lsfg.Lsfg(str(home), tmp_path / "state", arm=arm).status()
    assert config.read_text().endswith("# mine\n")


def test_lsfg_update_repairs_a_broken_config(steam, tmp_path):
    import tomllib
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Game", {"multiplier": 2})
    config = home / lsfg.CONFIG
    config.write_text(lsfg.MARKER + "\n# Bad\nname\n")
    tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    assert tomllib.loads(config.read_text())["profile"][0]["model"] == lsfg.LSFG3


def test_lsfg_reads_the_dll_again_after_a_failed_read(tmp_path, monkeypatch):
    dll = _write(tmp_path / "lsfg-vk.dll", _pe_with_rcdata([*range(1, 94), *range(101, 164)]))
    with monkeypatch.context() as broken:
        broken.setattr(lsfg.Path, "read_bytes", lambda _path: (_ for _ in ()).throw(OSError("EIO")))
        assert not lsfg.has_lsfg4(dll)
    assert lsfg.has_lsfg4(dll)


def test_lsfg_does_not_read_a_huge_file_as_the_dll(tmp_path, monkeypatch):
    dll = _write(tmp_path / "lsfg-vk.dll", _pe_with_rcdata([*range(1, 94), *range(101, 164)]))
    monkeypatch.setattr(lsfg, "DLL_MAX_BYTES", 1024)
    assert lsfg.resource_ids(dll) == frozenset()


def test_lsfg_reports_lsfg4_only_off_arm(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    dll = home / ".local/share/Steam/steamapps/common/Lossless Scaling/lsfg-vk.dll"
    assert tool.status()["lsfg4"] is False
    dll.write_bytes(_pe_with_rcdata([*range(1, 94), *range(101, 164)]))
    assert tool.status()["lsfg4"] is True


def test_lsfg_flow_scale_keeps_the_previous_value_when_untouched(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Game", {"multiplier": 2, "performance": True})
    assert _flow_scale(home) == 0.75
    tool.set_game("1", "Game", {"multiplier": 2, "flow": "fastest", "performance": True})
    assert _flow_scale(home) == 0.25


def test_lsfg_flow_scale_writes_the_chosen_value(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    result = tool.set_game("1", "Game", {"multiplier": 3, "flow_scale": 0.85, "performance": False})
    assert _flow_scale(home) == 0.85
    assert result["profile"]["flow_scale"] == 0.85
    assert tool.status()["profiles"]["1"]["flow_scale"] == 0.85
    tool.set_game("1", "Game", {"multiplier": 3, "flow_scale": 0.333, "performance": False})
    assert _flow_scale(home) == 0.33


def test_lsfg_flow_scale_tells_presets_from_manual_and_remembers_the_manual_value(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    manual = tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": 0.6, "flow_manual": True})["profile"]
    assert (manual["flow_manual"], manual["manual_scale"], _flow_scale(home)) == (True, 0.6, 0.6)
    preset = tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": 1.0, "flow_manual": False, "manual_scale": 0.6})["profile"]
    assert (preset["flow_manual"], preset["manual_scale"], _flow_scale(home)) == (False, 0.6, 1.0)
    assert tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": 0.75})["profile"]["manual_scale"] is None
    # An off-preset value is manual even when the caller did not say so.
    assert tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": 0.4, "flow_manual": False})["profile"]["flow_manual"] is True


def test_lsfg_flow_scale_migrates_a_saved_value_to_a_preset_or_manual(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Game", {"multiplier": 2})
    tool.set_game("2", "Other", {"multiplier": 2})
    data = tool._manifest()
    data["profiles"]["1"].update(flow_scale=0.5)
    data["profiles"]["2"].update(flow_scale=0.65)
    for profile in data["profiles"].values():
        profile.pop("flow_manual")
    tool._save(data)
    profiles = tool.status()["profiles"]
    assert (profiles["1"]["flow_manual"], profiles["2"]["flow_manual"]) == (False, True)


def test_lsfg_flow_scale_accepts_the_lsfg_vk_range_and_nothing_else(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    for edge in (0.25, 1.0):
        tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": edge})
        assert _flow_scale(home) == edge
    for bad in (0.24, 1.01, 0, -1, float("nan"), float("inf"), "0.5", True, None):
        with pytest.raises(lsfg.LsfgError, match="lsfg_invalid"):
            tool.set_game("1", "Game", {"multiplier": 2, "flow_scale": bad})
    assert _flow_scale(home) == 1.0


def test_lsfg_flow_scale_reads_a_profile_saved_with_a_preset(steam, tmp_path):
    home, tool = _lsfg_tool(steam, tmp_path)
    tool.set_game("1", "Game", {"multiplier": 2, "flow": "performance"})
    data = tool._manifest()
    data["profiles"]["1"] = {key: value for key, value in data["profiles"]["1"].items() if key != "flow_scale"}
    data["profiles"]["1"]["flow"] = "quality"
    tool._save(data)
    assert tool.status()["profiles"]["1"]["flow_scale"] == 1.0
    tool.set_game("2", "Other", {"multiplier": 2})
    tool._write_config(tool._manifest())
    import tomllib
    scales = {p["name"]: p["flow_scale"] for p in tomllib.loads((home / lsfg.CONFIG).read_text())["profile"]}
    assert scales == {"pdc-1": 1.0, "pdc-2": 0.75}


class FakeHelix:
    """HelixSR's bridge as the service sees it: install/remove write what the real one writes."""

    def __init__(self, ready=True, exe_folder="bin/x64_dx12"):
        self._ready = ready
        self.calls = []
        self.release = Path("HelixSR-3.2.0")
        self.exe_folder = exe_folder

    def ready(self):
        return self._ready

    def digest(self):
        return None

    def install(self, game):
        self.calls.append(("install",))
        exe = game / self.exe_folder
        _write(exe / "amd_fidelityfx_upscaler_dx12.original.dll", b"game fsr")
        _write(exe / "helixsr-install.json", "{}")
        return {"installed": "fsr", "exe_folder": str(exe), "log_path": str(exe / "helixsr.log")}

    def remove(self, game):
        self.calls.append(("remove",))
        exe = game / self.exe_folder
        for name in ("helixsr-install.json", "amd_fidelityfx_upscaler_dx12.original.dll"):
            (exe / name).unlink(missing_ok=True)
        return {"installed": None}


@pytest.fixture
def helix_catalog(monkeypatch, fake_catalog):
    zipped = Asset(catalog.HELIXSR_ARCHIVE, "HelixSR.zip", "0" * 64, 10, ("http://invalid",), )
    monkeypatch.setitem(catalog.ASSETS, zipped.id, zipped)
    for build in (
        Build("hlx-fsr4", "helixsr", "FSR 4", ("rdna2",), 3, 2, archive=zipped.id, engine="helixsr", way="fsr"),
    ):
        monkeypatch.setitem(catalog.BUILDS, build.id, build)
    return fake_catalog


def test_helixsr_fsr_drop_in_installs_verifies_and_removes(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()

    result = service.install(APPID, {"build": "hlx-fsr4"})

    assert result["overrides"] == []
    assert service.overview()["installs"][APPID]["status"] == "pending"
    detail = service.game(APPID)
    assert detail["analysis"]["foreign"] is False
    assert detail["fg_plan"] is None

    log = _write(target / "HLX_FSR.log", "[10:03:59.458000] [I] HLX-FSR-4 own runtime active: int8p-s-std-k01 (tier 9), output 1280x800, max render 1280x800, flags 0x19\n")
    future = time.time() + 5
    os.utime(log, (future, future))
    verdict = service.verify(APPID)
    assert verdict["result"] == "active"
    assert verdict["facts"]["output"] == [1280, 800]

    _write(target / "helixsr.log", "x\n")
    service.uninstall(APPID)
    assert service.helix.calls[-1] == ("remove",)
    assert not (target / "helixsr.log").exists() and not (target / "HLX_FSR.log").exists()
    assert not (target / games.MANIFEST_DIR).exists()
    assert service.game(APPID)["install"] is None


def test_helixsr_status_breaks_when_its_files_go(steam, helix_catalog, proc):
    _, game = steam
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (game / "bin/x64_dx12/helixsr-install.json").unlink()
    assert service.overview()["installs"][APPID]["status"] == "broken"


def test_helixsr_fsr_needs_the_games_fsr_31(steam, helix_catalog, proc):
    _, game = steam
    (game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll").unlink()
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    with pytest.raises(UpscalerError, match="helixsr_no_fsr"):
        service.install(APPID, {"build": "hlx-fsr4"})


def test_switching_from_helixsr_to_optiscaler_removes_helixsr_first(steam, helix_catalog, proc):
    _, game = steam
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    service.install(APPID, {"build": "fsr-test"})
    assert ("remove",) in service.helix.calls
    assert (game / "bin/x64_dx12/dxgi.dll").read_bytes() == b"injector"


def test_report_explains_a_helixsr_install(steam, helix_catalog, proc):
    _, game = steam
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    log = _write(game / "bin/x64_dx12/HLX_FSR.log", "[10:03:59.458000] [I] HLX-FSR-4 own runtime active: int8p-s-std-k01 (tier 9), output 1280x800, max render 1280x800, flags 0x19\n")
    future = time.time() + 5
    os.utime(log, (future, future))
    report = service.report()
    entry = report["games"][0]
    assert report["helixsr"]["release"] == "HelixSR-3.2.0"
    assert entry["helixsr_files"] is True
    assert entry["log_verdict"] == "active"
    assert "own runtime active" in entry["log_excerpt"][-1]


def test_stellar_blade_demo_removal_keeps_helix_install_release_without_claiming_runtime(steam, helix_catalog, proc):
    report = json.loads((Path(__file__).parent / "fixtures/issue_1177_helix.json").read_text())
    home, other_game = steam
    appid = report["appid"]
    game = other_game.with_name(report["name"])
    _write(game.parents[1] / f"appmanifest_{appid}.acf",
           f'"AppState" {{ "appid" "{appid}" "name" "{game.name}" "installdir" "{game.name}"'
           f' "buildid" "{report["build_id"]}" "StateFlags" "4" }}')
    exe = _write(game / report["game_files"]["exe"], b"MZ" + b"\0" * 4096)
    original = _write(game / report["game_files"]["inputs"]["fsr31"][0]["path"], b"game fsr")
    service = _service((home, game), helix_catalog, proc)
    service.helix = FakeHelix(exe_folder=exe.parent.relative_to(game))
    release = report["helixsr"]["release"]
    service.helix.release = Path(release)
    service.install(appid, report["previous"]["applied"])

    original.write_bytes(b"MZ HLX-FSR-4")
    (exe.parent / "helixsr-install.json").write_text(json.dumps({"files": [original.name]}))
    service.helix = FakeHelix(ready=False)
    service.uninstall(appid)

    assert original.read_bytes() == b"game fsr"
    assert not (exe.parent / "helixsr-install.json").exists()
    bundle_state = service.report()
    entry = next(game for game in bundle_state["games"] if game["appid"] == appid)
    assert entry["install"] is None
    assert entry["previous"]["observed"]["result"] == "not_run"
    assert entry["previous"]["applied"]["helix_release"] == release
    assert bundle_state["helixsr"]["release"] != release


def test_helixsr_fsr_drop_in_never_claims_frame_generation(steam, helix_catalog, proc):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4", "fg": "on"})
    assert service.game(APPID)["install"]["options"]["fg"] == "off"
    assert service.game(APPID)["fg_plan"] is None


def test_lsfg_config_always_has_a_profile(steam, tmp_path):
    import tomllib
    home, _ = steam
    tool = lsfg.Lsfg(str(home), tmp_path / "state")
    tool.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    assert tomllib.loads((home / lsfg.CONFIG).read_text())["profile"] == [{"name": "pdc-none"}]


def test_wiki_recipes_load_and_hand_written_ones_win():
    data = json.loads((Path(recipes.__file__).with_name("recipes_wiki.json")).read_text())
    assert data["source"].startswith("optiscaler-wiki@")
    for appid, entry in data["recipes"].items():
        assert appid.isdecimal()
        assert set(entry) <= {"name", "args", "proxy", "needs", "optipatcher", "status", "inputs", "page", "page_facts"}
        assert set(entry.get("needs", [])) <= set(recipes.NEEDS)
    assert len(data["recipes"]) > 500
    assert recipes.recipe_for("292030").exe == "bin/x64_dx12/witcher3.exe"
    wild_hearts = recipes.recipe_for("1938010")
    assert wild_hearts.proxy == "winmm.dll" and wild_hearts.source.startswith("optiscaler-wiki@")
    assert recipes.recipe_for("2246340").needs == ("reframework",)
    assert recipes.recipe_for("1230530").broken


def test_recipe_proxy_and_args_apply_unless_the_user_picked(steam, fake_catalog, proc, monkeypatch):
    without_bundled_recipes(monkeypatch)
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, proxy="winmm.dll", args=("-dx12",)))
    service = _service(steam, fake_catalog, proc)
    result = service.install(APPID, {"build": "fsr-test"})
    assert result["overrides"] == ["winmm=n,b"] and result["args"] == ["-dx12"]
    info = service.game(APPID)["recipe_info"]
    assert {k: info[k] for k in ("needs", "broken", "proxy", "args")} == {"needs": [], "broken": False, "proxy": "winmm.dll", "args": ["-dx12"]}
    result = service.install(APPID, {"build": "fsr-test", "proxy": "version.dll"})
    assert result["overrides"] == ["version=n,b"]


def test_recipe_keeps_libraries_a_launcher_purges(steam, fake_catalog, proc, monkeypatch):
    # Warframe's launcher purges unknown .dll files at each start but fails on read-only ones.
    without_bundled_recipes(monkeypatch)
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, proxy="winmm.dll", protect_dlls=True))
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    _, game = steam
    target = Path(service.game(APPID)["install"]["target"])
    # The game's own files stay writable, also where Panel's copy replaced one.
    writable = {target / "nvngx_dlss.dll", target / "amd_fidelityfx_upscaler_dx12.dll"}
    ours = [path for path in target.rglob("*.dll") if path not in writable]
    assert {"winmm.dll", "D3D12Core.dll"} <= {path.name for path in ours}
    assert ".pdc-upscaler" in {part for path in ours for part in path.parts}
    assert all(not path.stat().st_mode & 0o222 for path in ours)
    assert all(path.stat().st_mode & 0o200 for path in writable)
    assert (target / "OptiScaler.ini").stat().st_mode & 0o200
    service.uninstall(APPID)
    assert {path.name for path in target.rglob("*.dll")} == {"nvngx_dlss.dll", "amd_fidelityfx_upscaler_dx12.dll"}
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").stat().st_mode & 0o200
    service.install(APPID, {"build": "fsr-test"})
    service.install(APPID, {"build": "fsr-test"})
    assert (target / "winmm.dll").is_file()


def test_protected_install_still_rolls_back_with_its_scaler_transition(steam, fake_catalog, proc, monkeypatch):
    # Read-only libraries must not look like a game update to the rollback.
    without_bundled_recipes(monkeypatch)
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, proxy="winmm.dll", protect_dlls=True))
    service = _service(steam, fake_catalog, proc)
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, {"build": "fsr-test"})
    service.finish_scaler_transition(APPID, checkpoint["token"], True)
    assert service.game(APPID)["install"] is None
    _, game = steam
    assert not list(game.rglob("winmm.dll"))


def test_endfield_recipe_installs_the_d3d12_proxy(steam, fake_catalog, proc, monkeypatch):
    # Under Proton, OptiScaler as dxgi.dll makes Endfield quit seconds after init; d3d12.dll keeps it running.
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, proxy="d3d12.dll"))
    service = _service(steam, fake_catalog, proc)
    result = service.install(APPID, {"build": "fsr-test"})
    assert result["overrides"] == ["d3d12=n,b"]
    _, game = steam
    assert (game / "bin/x64_dx12/d3d12.dll").is_file() and not (game / "bin/x64_dx12/dxgi.dll").exists()


def test_endfield_curated_recipe_launches_in_directx11():
    # FSR 4 only runs through the D3D11 to D3D12 bridge; the Vulkan path falls back to FSR 2.2.
    entry = recipes.recipe_catalog.bundled().match("4732690", "optiscaler", "linux", "x86_64")
    assert entry is not None and entry.exe == "Endfield.exe" and entry.args == ("-force-d3d11",)
    assert "4732690" not in recipes.RECIPES


@pytest.fixture
def proton_catalog(monkeypatch, fake_catalog):
    build = Build("proton-fsr4", "proton", "FSR 4", ("rdna2",), 3, 2, engine="proton")
    monkeypatch.setitem(catalog.BUILDS, build.id, build)
    return fake_catalog


def test_proton_fsr4_only_asks_proton_through_launch_options(steam, proton_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    before = sorted(p.name for p in target.iterdir())
    service = _service(steam, proton_catalog, proc)
    result = service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE"})
    assert result["env"] == {"FSR4_UPGRADE": "1"} and result["overrides"] == []
    assert sorted(p.name for p in target.iterdir()) == before
    assert service.overview()["installs"][APPID]["status"] == "pending"
    assert service.verify(APPID)["result"] == "pending"
    assert service.uninstall(APPID)["env"] == {"FSR4_UPGRADE": None}
    with pytest.raises(UpscalerError, match="proton_env"):
        service.install(APPID, {"build": "proton-fsr4", "env": "LD_PRELOAD"})



def test_guarded_install_can_switch_from_proton_fsr4_to_optiscaler(steam, proton_catalog, proc):
    service = _service(steam, proton_catalog, proc)
    service.install(APPID, {"build": "proton-fsr4", "env": "PROTON_FSR4_UPGRADE"})
    checkpoint = service.begin_scaler_transition(APPID, {"live_appid": int(APPID), "non_steam": False})
    service.begin("install", APPID)
    service.run(service.install, APPID, {"build": "fsr-test"})
    assert service.job()["state"] == "done"
    assert service.job()["result"]["env"] == {"PROTON_FSR4_UPGRADE": None}
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.game(APPID)["install"]["build"] == "fsr-test"


def test_proton_fsr4_needs_the_games_fsr_31(steam, proton_catalog, proc):
    _, game = steam
    (game / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll").unlink()
    service = _service(steam, proton_catalog, proc)
    with pytest.raises(UpscalerError, match="proton_no_fsr"):
        service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE"})


def test_switching_from_optiscaler_to_proton_fsr4_takes_optiscaler_out(steam, proton_catalog, proc):
    _, game = steam
    service = _service(steam, proton_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    result = service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE"})
    assert not (game / "bin/x64_dx12/dxgi.dll").exists()
    assert result["removed_overrides"] == ["dxgi=n,b"]


SAMPLE_INI = """; -------------------------------------------------------
[Upscalers]
; -------------------------------------------------------
; Select Upscaler for Dx12 games
; xess, fsr21, fsr22, ffx (FSR 2.3; 3.1; 4.x), dlss
; Default (auto) is DLSS when capable gpu
Dx12Upscaler=fsr31

[FrameGen]
; Enables Frame Generation
; true or false - Default (auto) is false
Enabled=false

; Selected FG Output
; nofg, fsrfg (needs FFX, or loader), xefg, dlssg - Default (auto) is nofg
FGOutput=nofg

; Older name kept by some builds
; nofg, fsrfg - Default (auto) is nofg
FGLegacy=fsrfg30

[Menu]
; Menu scale
; 0.5 - 2.0 - Default (auto) is 1.0
Scale=auto

; Show the FPS overlay
; true or false - Default (auto) is false
ShowFps=auto
"""


def test_ini_schema_reads_choices_and_defaults_from_optiscalers_comments():
    schema = ini.schema(SAMPLE_INI, managed={"FrameGen.Enabled"})
    sections = {s["name"]: s["keys"] for s in schema}
    fg = {k["key"]: k for k in sections["FrameGen"]}
    assert fg["Enabled"]["choices"] == ["auto", "true", "false"] and fg["Enabled"]["managed"]
    assert fg["FGOutput"]["choices"] == ["auto", "nofg", "fsrfg", "xefg", "dlssg"]
    assert fg["FGOutput"]["default"] == "nofg"
    assert fg["FGLegacy"]["choices"] == ["auto", "nofg", "fsrfg", "fsrfg30"]
    assert sections["Menu"][0]["choices"] is None and sections["Menu"][0]["value"] == "auto"
    assert sections["Menu"][1]["choices"] == ["auto", "true", "false"]
    assert sections["Upscalers"][0]["help"][0] == "Select Upscaler for Dx12 games"


def test_advanced_edits_keep_to_known_keys_and_values(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    (target / "OptiScaler.ini").write_text(SAMPLE_INI + "[Log]\nLogToFile=true\n")
    keys = {f"{s['name']}.{k['key']}": k for s in service.ini_schema(APPID)["sections"] for k in s["keys"]}
    assert keys["Log.LogToFile"]["managed"]
    service.set_ini(APPID, "Menu.ShowFps", "true")
    service.set_ini(APPID, "Menu.Scale", "1.25")
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "Menu.ShowFps") == "true" and ini.read(text, "Menu.Scale") == "1.25"
    for dotted, value, code in (("Menu.ShowFps", "magic", "ini_value"), ("Menu.Nope", "1", "ini_key"),
                                ("FrameGen.FGOutput", "xefg", "ini_managed"), ("Log.LogToFile", "false", "ini_managed"),
                                ("Menu.Scale", "1\n[x]", "ini_value")):
        with pytest.raises(UpscalerError, match=code):
            service.set_ini(APPID, dotted, value)


def test_any_re_engine_game_gets_reframework_and_loses_the_warning(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    reframework = Asset("reframework-nightly", "REFramework.zip", hashlib.sha256(b"rf").hexdigest(), 2,
                        ("http://invalid",), member="dinput8.dll")
    monkeypatch.setitem(catalog.ASSETS, reframework.id, reframework)
    _write(Path(fake_catalog) / "cache" / reframework.sha256 / "unpacked/dinput8.dll", b"reframework")
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, needs=("reframework",)))
    _write(game / "re_chunk_000.pak")
    service = _service(steam, fake_catalog, proc)
    assert service.game(APPID)["recipe_info"]["needs"] == []
    result = service.install(APPID, {"build": "fsr-test"})
    assert (game / "bin/x64_dx12/dinput8.dll").read_bytes() == b"reframework"
    assert sorted(result["overrides"]) == ["dinput8=n,b", "dxgi=n,b"]


def test_another_tools_optiscaler_is_set_aside_and_can_come_back(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "dxgi.dll", b"MZ...OptiScaler build...")
    _write(target / "OptiScaler.ini", "[FSR]\n")
    _write(target / "OptiScaler/amd_fidelityfx_upscaler_dx12.dll", b"x")
    _write(target / "FRAMEGEN_PATCH", "")
    _write(target / "winmm.dll", b"the game's own winmm")
    service = _service(steam, fake_catalog, proc)
    assert service.game(APPID)["analysis"]["foreign"]

    moved = service.adopt_foreign(APPID)
    assert sorted(moved["moved"]) == ["FRAMEGEN_PATCH", "OptiScaler", "OptiScaler.ini", "dxgi.dll"]
    detail = service.game(APPID)
    assert not detail["analysis"]["foreign"] and detail["foreign_backup"]
    assert (target / "winmm.dll").read_bytes() == b"the game's own winmm"
    service.install(APPID, {"build": "fsr-test"})
    with pytest.raises(UpscalerError, match="patched"):
        service.restore_foreign(APPID)
    service.uninstall(APPID)

    service.restore_foreign(APPID)
    assert (target / "dxgi.dll").read_bytes() == b"MZ...OptiScaler build..."
    assert (target / "OptiScaler/amd_fidelityfx_upscaler_dx12.dll").is_file()
    assert service.game(APPID)["foreign_backup"] is None


def test_helixsr_manager_install_is_preserved_until_full_adoption_supported(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"helixsr")
    _write(target / "amd_fidelityfx_upscaler_dx12.original.dll", b"game fsr")
    marker = json.dumps({"helixsr": "1.8.1", "files": ["amd_fidelityfx_upscaler_dx12.dll"]})
    _write(target / "helixsr-install.json", marker)
    service = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match="foreign_helix"):
        service.adopt_foreign(APPID)
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"helixsr"
    assert (target / "amd_fidelityfx_upscaler_dx12.original.dll").read_bytes() == b"game fsr"
    assert (target / "helixsr-install.json").read_text() == marker
    assert not service._game_state(APPID).get("foreign_backup")


def test_a_game_without_a_bundled_recipe_uses_the_live_wiki_by_name(steam, fake_catalog, proc, monkeypatch):
    without_bundled_recipes(monkeypatch)
    monkeypatch.setattr(recipes, "RECIPES", {})
    monkeypatch.setattr(recipes, "WIKI", {})
    service = _service(steam, fake_catalog, proc)
    service.wiki._rows = {"witcher": {"args": ["-dx12"], "needs": ["anti_cheat_off"]}}
    detail = service.game(APPID)
    assert detail["recipe_info"]["needs"] == ["anti_cheat_off"] and detail["recipe_info"]["args"] == ["-dx12"]


def test_unreal_plugin_libraries_deep_in_the_tree_are_found(tmp_path):
    root = tmp_path / "game"
    _write(root / "FSD/Binaries/Win64/FSD-Win64-Shipping.exe", b"MZ" + b"\0" * 4096 + b"ffxFsr2ContextCreate\0")
    _write(root / "FSD/Plugins/Nvidia/DLSS/Binaries/ThirdParty/Win64/nvngx_dlss.dll")
    _write(root / "Engine/Plugins/Runtime/Nvidia/Streamline/Binaries/ThirdParty/Win64/sl.interposer.dll")
    result = games.analyze(root)
    assert result["inputs"]["dlss"] == ["FSD/Plugins/Nvidia/DLSS/Binaries/ThirdParty/Win64/nvngx_dlss.dll"]
    assert "streamline" in result["inputs"]
    assert result["inputs"]["fsr2"] == ["FSD/Binaries/Win64/FSD-Win64-Shipping.exe"]
    # The list only opens the exe when no library says it already; the game page always does.
    assert games.shipped_upscalers(root) == ["DLSS"]


def test_optipatcher_goes_into_optiscalers_plugins_for_games_that_support_it(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    patcher = Asset(catalog.OPTIPATCHER, "OptiPatcher_v0.42.asi", hashlib.sha256(b"op").hexdigest(), 2, ("http://invalid",))
    monkeypatch.setitem(catalog.ASSETS, patcher.id, patcher)
    _write(Path(fake_catalog) / "cache" / patcher.sha256 / patcher.filename, b"op")
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID, optipatcher=True))
    service = _service(steam, fake_catalog, proc)
    assert service.game(APPID)["recipe"] is True
    service.install(APPID, {"build": "fsr-test"})
    target = game / "bin/x64_dx12"
    assert (target / "plugins/OptiPatcher.asi").read_bytes() == b"op"
    assert ini.read((target / "OptiScaler.ini").read_text(), "Plugins.LoadAsiPlugins") == "true"
    service.uninstall(APPID)
    assert not (target / "plugins").exists()


def test_wiki_optipatcher_flag_makes_a_recipe():
    recipe = recipes.from_facts("1", {"optipatcher": True}, "wiki")
    assert recipe is not None and recipe.optipatcher


def test_the_resolver_never_sets_aside_panels_own_install(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    with pytest.raises(UpscalerError, match="still_patched"):
        service.adopt_foreign(APPID)


def test_the_exe_is_only_searched_when_no_library_was_found(tmp_path, monkeypatch):
    root = tmp_path / "game"
    _write(root / "Game.exe", b"MZ" + b"\0" * 64)
    _write(root / "nvngx_dlss.dll")
    monkeypatch.setattr(games, "embedded_upscalers", lambda exe: pytest.fail("must not scan"))
    assert games.shipped_upscalers(root) == ["DLSS"]


def test_the_exe_scan_finds_entry_points_across_read_boundaries_and_caches(tmp_path, monkeypatch):
    exe = tmp_path / "Game.exe"
    needle = b"ffxFsr3UpscalerContextCreate"
    monkeypatch.setattr(games, "_EMBEDDED_CHUNK", 64)
    exe.write_bytes(b"MZ" + b"\0" * 50 + needle + b"\0" * 100 + b"xessD3D12CreateContext")
    assert games.embedded_upscalers(exe) == {"fsr31", "xess"}
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda *a, **k: opened.append(a[0]) or real_open(*a, **k))
    assert games.embedded_upscalers(exe) == {"fsr31", "xess"}
    assert opened == []
    exe.write_bytes(b"MZ" + b"\0" * 300)
    assert games.embedded_upscalers(exe) == set()


def test_files_panel_leaves_in_a_game_belong_to_the_games_owner(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as service_module
    _, game = steam
    target = game / "bin/x64_dx12"
    owned = []
    monkeypatch.setattr(service_module.os, "geteuid", lambda: 0)
    monkeypatch.setattr(service_module.os, "chown", lambda path, uid, gid, follow_symlinks=True: owned.append(Path(path)))
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    for name in ("dxgi.dll", "OptiScaler.ini", "amdxcffx64.dll", "D3D12_Optiscaler", ".pdc-upscaler/manifest.json"):
        assert target / name in owned, name


def test_re_engine_games_move_optiscalers_menu_off_reframeworks_insert(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    reframework = Asset("reframework-nightly", "REFramework.zip", hashlib.sha256(b"rf").hexdigest(), 2,
                        ("http://invalid",), member="dinput8.dll")
    monkeypatch.setitem(catalog.ASSETS, reframework.id, reframework)
    _write(Path(fake_catalog) / "cache" / reframework.sha256 / "unpacked/dinput8.dll", b"reframework")
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(APPID))
    _write(game / "re_chunk_000.pak")
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    assert ini.read((game / "bin/x64_dx12/OptiScaler.ini").read_text(), "Menu.ShortcutKey") == "0x24"
    pressed = []
    service.press = pressed.append
    _write(proc / "77/cmdline", f"{game}/bin/x64_dx12/witcher3.exe")
    service.press_key(APPID, "menu")
    service.press_key(APPID, "fg")
    assert pressed == ["home", "fg"]


def test_a_failed_switch_still_reports_what_the_old_install_left(steam, helix_catalog, proc):
    service = _service(steam, helix_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})

    class Broken(FakeHelix):
        def install(self, game):
            raise helixsr.HelixError("helixsr_failed", "bridge broke")

    service.helix = Broken()
    service.begin("install", APPID)
    service.run(service.install, APPID, {"build": "hlx-fsr4"})
    job = service.job()
    assert job["state"] == "error" and job["leftover"]["removed_overrides"] == ["dxgi=n,b"]
    assert service.game(APPID)["install"] is None



def test_guarded_install_preserves_helixsr_when_download_fails(steam, helix_catalog, proc, monkeypatch):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    record = steam[1] / "bin/x64_dx12/helixsr-install.json"
    before = record.read_bytes()
    checkpoint = service.begin_scaler_transition(APPID, {"live_appid": int(APPID), "non_steam": False})

    def failed(*args, **kwargs):
        raise UpscalerError("download_failed")

    monkeypatch.setattr(service, "_fetch_assets", failed)
    service.begin("install", APPID)
    service.run(service.install, APPID, {"build": "fsr-test"})
    assert service.job()["error"] == "download_failed"
    service.finish_scaler_transition(APPID, checkpoint["token"], True)
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.helix.calls == [("install",)]
    assert record.read_bytes() == before
    assert service.game(APPID)["install"]["build"] == "hlx-fsr4"


def test_guarded_install_can_roll_back_after_helixsr_has_been_replaced(steam, helix_catalog, proc):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    target = steam[1] / "bin/x64_dx12"
    name = "amd_fidelityfx_upscaler_dx12.dll"
    _write(target / name, b"MZ HLX-FSR-4")
    _write(target / "helixsr-install.json", json.dumps({"files": [name]}))
    service.helix = GoneHelix()
    before = {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()}
    checkpoint = service.begin_scaler_transition(APPID, {"live_appid": int(APPID), "non_steam": False})
    service.begin("install", APPID)
    service.run(service.install, APPID, {"build": "fsr-test"})
    assert service.job()["state"] == "done"
    service.finish_scaler_transition(APPID, checkpoint["token"], True)
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()} == before
    assert service.game(APPID)["install"]["build"] == "hlx-fsr4"


def test_helixsr_comes_out_even_when_its_release_is_gone(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"MZ HLX-FSR-4")
    (target / "helixsr-install.json").write_text(json.dumps({"files": ["amd_fidelityfx_upscaler_dx12.dll"]}))
    service.helix = FakeHelix(ready=False)
    service.uninstall(APPID)
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"game fsr"
    assert not (target / "helixsr-install.json").exists()
    assert service.game(APPID)["install"] is None


class GoneHelix(FakeHelix):
    """The game updated its FSR over HelixSR's (or HelixSR Desktop took it out): the bridge no longer sees it."""

    def remove(self, game):
        self.calls.append(("remove",))
        raise helixsr.HelixError("helixsr_failed", "HelixSR is not installed in RESIDENT EVIL 2")


def test_helixsr_already_gone_from_the_game_never_blocks_a_switch(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"updated game fsr")
    service.helix = GoneHelix()

    service.install(APPID, {"build": "fsr-test"})

    assert ("remove",) in service.helix.calls
    assert service.game(APPID)["install"]["build"] == "fsr-test"
    # HelixSR's old backup is never put back over the game's updated FSR, and is kept since it differs from it.
    assert (target / "amd_fidelityfx_upscaler_dx12.original.dll").read_bytes() == b"game fsr"
    assert not (target / "helixsr-install.json").exists()


def test_a_helixsr_dll_the_bridge_no_longer_recognises_is_restored_by_hand(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"MZ ... HLX-FSR-4 own runtime ...")
    (target / "helixsr-install.json").write_text(json.dumps({"files": ["amd_fidelityfx_upscaler_dx12.dll"]}))
    service.helix = GoneHelix()

    service.uninstall(APPID)

    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"game fsr"
    assert not (target / "amd_fidelityfx_upscaler_dx12.original.dll").exists()
    assert service.game(APPID)["install"] is None


def test_helixsr_in_a_game_moved_to_another_library_is_still_removed(steam, helix_catalog, proc, tmp_path):
    _, game = steam
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    install = service.game(APPID)["install"]
    old_root = tmp_path / "old-library" / game.name
    for key in ("target", "helix_file", "log", "exe_folder"):
        install[key] = str(old_root / Path(install[key]).relative_to(game))
    service.state["games"][APPID]["install"] = install
    service.helix.calls.clear()

    service.uninstall(APPID)

    assert service.helix.calls == [("remove",)]
    assert not (game / "bin/x64_dx12/helixsr-install.json").exists()
    assert not (game / "bin/x64_dx12" / games.MANIFEST_DIR).exists()


def test_a_game_updated_after_helixsrs_release_went_keeps_its_update(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"updated game fsr")
    (target / "helixsr-install.json").write_text(json.dumps({"files": ["amd_fidelityfx_upscaler_dx12.dll"]}))
    service.helix = FakeHelix(ready=False)

    service.uninstall(APPID)

    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"updated game fsr"
    assert service.game(APPID)["install"] is None


def test_a_helixsr_dll_with_no_backup_is_never_reported_removed(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"MZ HLX-FSR-4")
    (target / "amd_fidelityfx_upscaler_dx12.original.dll").unlink()
    (target / "helixsr-install.json").write_text(json.dumps({"files": ["amd_fidelityfx_upscaler_dx12.dll"]}))
    service.helix = FakeHelix(ready=False)

    with pytest.raises(UpscalerError, match="helixsr_failed"):
        service.uninstall(APPID)
    assert service.game(APPID)["install"]["build"] == "hlx-fsr4"


def test_helixsr_record_gone_is_uninstalled_without_the_bridge(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (target / "helixsr-install.json").unlink()
    (target / "amd_fidelityfx_upscaler_dx12.dll").write_bytes(b"updated game fsr")
    service.helix.calls.clear()

    service.uninstall(APPID)

    # The bridge still gets a say on the folder Steam runs; with nothing of HelixSR there, nothing changes.
    assert service.helix.calls == [("remove",)]
    assert service.game(APPID)["install"] is None
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"updated game fsr"
    assert not (target / games.MANIFEST_DIR).exists()


def test_other_helixsr_bridge_failures_still_stop_the_removal(steam, helix_catalog, proc):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})

    class Broken(FakeHelix):
        def remove(self, game):
            raise helixsr.HelixError("helixsr_failed", "permission denied")

    service.helix = Broken()
    with pytest.raises(UpscalerError, match="helixsr_failed"):
        service.uninstall(APPID)
    assert service.game(APPID)["install"]["build"] == "hlx-fsr4"


def test_a_recipe_switch_away_from_helixsr_takes_helixsr_out_first(steam, helix_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})

    checkpoint = service.begin_scaler_transition(APPID)

    assert checkpoint["recovery"] is False and checkpoint["restore"] is None
    assert ("remove",) in service.helix.calls
    assert service.game(APPID)["install"] is None
    assert not (target / "helixsr-install.json").exists()
    assert service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True) is None
    assert service.game(APPID)["install"] is None


def test_removal_leaves_overrides_the_user_already_had(steam, fake_catalog, proc):
    _, game = steam
    _write(game / "bin/x64_dx12/dxgi.dll", b"reshade")
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    service.record_added_args(APPID, ["--launcher-skip"], [], [])
    assert service.uninstall(APPID)["overrides"] == []
    service.install(APPID, {"build": "fsr-test"})
    service.record_added_args(APPID, [], ["dxgi=n,b"], [])
    assert service.uninstall(APPID)["overrides"] == ["dxgi=n,b"]


def test_hand_edits_survive_a_repair(steam, fake_catalog, proc):
    _, game = steam
    target = game / "bin/x64_dx12"
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    (target / "OptiScaler.ini").write_text((target / "OptiScaler.ini").read_text() + SAMPLE_INI)
    service.set_ini(APPID, "Menu.ShowFps", "true")
    service.install(APPID, {"build": "fsr-test"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "Menu.ShowFps") == "true"


def test_monster_hunter_wilds_turns_dxgi_spoofing_off_and_still_gets_reframework(tmp_path):
    root = tmp_path / "MonsterHunterWilds"
    _write(root / "re_chunk_000.pak")
    recipe = recipes.with_engine(recipes.recipe_for("2246340"), "2246340", root)
    assert recipe.ini == {"Spoofing.Dxgi": "false", "Menu.ShortcutKey": "0x24"}
    assert recipe.files == {"dinput8.dll": "reframework-nightly"} and recipe.menu_key == "home"


def test_no_quality_leaves_the_games_own_scaling_mode_alone():
    from upscalers.service import _option_overrides
    assert _option_overrides({"quality": None})["QualityOverrides.QualityRatioOverrideEnabled"] == "false"
    forced = _option_overrides({"quality": "ultra"})
    assert forced["QualityOverrides.QualityRatioOverrideEnabled"] == "true"
    assert forced["QualityOverrides.QualityRatioBalanced"] == "3.00"


def test_native_quality_renders_at_screen_resolution():
    from upscalers.service import _option_overrides
    native = _option_overrides({"quality": "native"})
    assert native["QualityOverrides.QualityRatioOverrideEnabled"] == "true"
    assert native["QualityOverrides.QualityRatioPerformance"] == "1.00"


def test_wiki_page_settings_apply_but_panel_keys_and_hand_edits_win(steam, fake_catalog, proc, monkeypatch):
    recipe = recipes.Recipe(APPID, status="works", wiki_settings={"Dxgi": "false", "NoSuchKey": "1"},
                            wiki_suggestions={"HUDFix": "true"})
    monkeypatch.setitem(recipes.RECIPES, APPID, recipe)
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    target = Path(service.game(APPID)["install"]["target"])
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "Spoofing.Dxgi") == "false"
    assert "NoSuchKey" not in text
    assert "Spoofing.Dxgi" not in service.game(APPID)["install"]["managed"]
    service.set_ini(APPID, "Dxgi", "true")
    service.install(APPID, {"build": "fsr-test"})
    assert ini.read((target / "OptiScaler.ini").read_text(), "Spoofing.Dxgi") == "true"
    assert service.game(APPID)["recipe_info"]["suggestions"] == {"HUDFix": "true"}


def test_appimage_shortcut_on_the_desktop_is_a_linux_game_not_the_desktop_folder(steam, fake_catalog, proc):
    home, _ = steam
    desktop = home / "Desktop"
    _write(desktop / "HelixSR/amd_fidelityfx_upscaler_dx12.dll", b"x")
    _write(desktop / "HelixSR/setup/tool.exe", b"MZ" + b"\0" * 64)
    app = _write(desktop / "Uncharted-x86_64.appimage", b"\x7fELF")
    shortcut_id = 2163226583
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf([
        {"appid": shortcut_id, "name": "Uncharted", "exe": f'"{app}"', "start": f'"{desktop}"'},
    ]))
    service = _service(steam, fake_catalog, proc)
    assert service.compatibility([str(shortcut_id)])[str(shortcut_id)] == {"native": True, "inputs": [], "preferred": "fsr-4.1.2-beta"}
    with pytest.raises(UpscalerError):
        service.install(str(shortcut_id), {"build": "fsr-test"})
    assert not (desktop / "HelixSR/setup/dxgi.dll").exists()


def _running(proc, game):
    _write(proc / "4242/cmdline", f"Z:{game}/bin/x64_dx12/witcher3.exe".replace("/", "\\"))


def test_quality_changes_while_running_are_saved_for_the_next_launch(steam, fake_catalog, proc, generic_dx12_recipe):
    home, game = steam
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    target = Path(service.game(APPID)["install"]["target"])
    _running(proc, game)
    result = service.configure(APPID, {"build": "fsr-test", "quality": "performance", "sharpness": "high"})
    assert result["live"] is False
    assert ini.read((target / "OptiScaler.ini").read_text(), "QualityOverrides.QualityRatioOverrideEnabled") == "true"
    with pytest.raises(UpscalerError, match="running"):
        service.configure(APPID, {"build": "fsr-test", "quality": "quality", "sharpness": "soft", "fg": "on"})


def test_reframework_quality_waits_for_the_game_to_close(steam, fake_catalog, proc):
    # REFramework rewrites its config on exit, so a quality written while it runs would be lost.
    _, game = steam
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test", "quality": "quality"})
    service._game_state(APPID)["install"]["reframework_upscaler"] = True
    _running(proc, game)
    with pytest.raises(UpscalerError, match="running"):
        service.configure(APPID, {"build": "fsr-test", "quality": "performance"})
    assert service.configure(APPID, {"build": "fsr-test", "quality": "quality", "sharpness": "high"})["live"] is False


def test_reframework_quality_keeps_the_optiscaler_release(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test", "quality": "quality", "optiscaler_release": "stable"})
    install = service.game(APPID)["install"]
    service._game_state(APPID)["install"]["reframework_upscaler"] = True
    config = _write(Path(install["target"]) / "re2_fw_config.txt", "TemporalUpscaler_UpscaleQuality=2\n")

    result = service.configure(APPID, {"build": "fsr-test", "quality": "performance"})

    assert "TemporalUpscaler_UpscaleQuality=0" in config.read_text()
    assert result["options"]["quality"] == "performance"
    assert result["options"]["optiscaler_release"] == "stable"
    assert service.game(APPID)["install"]["options"] == result["options"]


def test_quality_change_while_running_keeps_the_other_options(steam, fake_catalog, proc):
    home, game = steam
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test", "sharpness": "high"})
    _running(proc, game)
    service.configure(APPID, {"build": "fsr-test", "quality": "balanced", "sharpness": "high"})
    assert service.game(APPID)["install"]["options"] == {
        "quality": "balanced", "sharpness": "high", "fg": "off", "fg_route": None, "model": None}


# ---- OptiScaler generation per game ---------------------------------------------------------

LOADER_INPUTS = {"fsr31": ["bin/x64_dx12/amd_fidelityfx_loader_dx12.dll", "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"]}


def test_ffx_loader_games_get_optiscaler_10_for_xess():
    xess = catalog.for_game(catalog.BUILDS["xess"], LOADER_INPUTS, "intel")
    assert xess.archive == catalog.OPTISCALER_BETA
    assert xess.extra_dir == "OptiScaler"
    assert xess.ini == {"Upscalers.Dx12Upscaler": "xess", "Upscalers.Dx11Upscaler": "xess_12",
                        "Upscalers.VulkanUpscaler": "xess", "FSR.Fsr4GpuSupport": "4"}


def test_other_games_and_builds_keep_their_optiscaler():
    plain = {"fsr31": ["amd_fidelityfx_dx12.dll"]}
    assert catalog.for_game(catalog.BUILDS["xess"], plain, "intel") is catalog.BUILDS["xess"]
    for build_id in ("fsr-4.1.1-rdna2", "fsr-4.0.2c", "fsr-4.1.2-beta", "hlx-fsr4", "proton-fsr4"):
        assert catalog.for_game(catalog.BUILDS[build_id], LOADER_INPUTS, "intel") is catalog.BUILDS[build_id]
    assert catalog.for_game(catalog.BUILDS["fsr-3.1"], LOADER_INPUTS, "rdna3") is catalog.BUILDS["fsr-3.1"]


def test_fsr31_moves_to_optiscaler_10_away_from_amd():
    fsr31 = catalog.for_game(catalog.BUILDS["fsr-3.1"], LOADER_INPUTS, "intel")
    assert fsr31.archive == catalog.OPTISCALER_BETA
    assert "FSR.Fsr4Update" not in fsr31.ini
    assert fsr31.ini["Upscalers.Dx12Upscaler"] == "fsr31"
    assert fsr31.ini["FSR.Fsr4GpuSupport"] == "4"


def test_generation_follows_the_archive_the_install_used():
    from upscalers.service import _generation

    assert _generation({"build": "xess"}) == 9
    assert _generation({"build": "xess", "archive": catalog.OPTISCALER_BETA}) == 10


@pytest.mark.parametrize("build, dx11, vulkan", [("fsr-3.1", "fsr31", "fsr31"), ("xess", "xess_12", "xess")])
def test_dx11_and_vulkan_games_run_the_chosen_upscaler(build, dx11, vulkan):
    ini = catalog.BUILDS[build].ini
    assert (ini["Upscalers.Dx11Upscaler"], ini["Upscalers.VulkanUpscaler"]) == (dx11, vulkan)


def test_fp8_sdk_providers_say_they_may_fall_back_off_rdna4():
    described = {item["id"]: item for item in catalog.describe("rdna3")}
    assert described["fsr-4.1.2-dll"]["may_fallback"] == "3.1.6"
    assert described["fsr-4.1.2-lite-igpu-dll"]["may_fallback"] is None
    assert {item["id"]: item for item in catalog.describe("rdna4")}["fsr-4.1.2-dll"]["may_fallback"] is None


def test_root_files_are_copied_from_optiscalers_subfolder():
    from upscalers.service import _with_root_files
    sources = {"OptiScaler/libxess.dll": "x", "dxgi.dll": "y"}
    assert _with_root_files(sources, "OptiScaler/", ("libxess.dll",))["libxess.dll"] == "x"
    assert "libxess.dll" not in _with_root_files({"dxgi.dll": "y"}, "OptiScaler/", ("libxess.dll",))
    assert _with_root_files({"libxess.dll": "z"}, "", ("libxess.dll",)) == {"libxess.dll": "z"}


@pytest.mark.parametrize("quality,expected", [
    ("native", {"TemporalUpscaler_UseNativeResolution": "true"}),
    ("quality", {"TemporalUpscaler_UseNativeResolution": "false", "TemporalUpscaler_UpscaleQuality": "2"}),
    ("balanced", {"TemporalUpscaler_UseNativeResolution": "false", "TemporalUpscaler_UpscaleQuality": "1"}),
    ("performance", {"TemporalUpscaler_UseNativeResolution": "false", "TemporalUpscaler_UpscaleQuality": "0"}),
    (None, {"TemporalUpscaler_UseNativeResolution": "false", "TemporalUpscaler_UpscaleQuality": "1"}),
])
def test_panel_quality_maps_to_reframeworks_upscaler(quality, expected):
    from upscalers.service import _reframework_upscaler_keys
    keys = _reframework_upscaler_keys({"quality": quality})
    assert keys["TemporalUpscaler_Enabled"] == "true"
    assert {k: v for k, v in keys.items() if k != "TemporalUpscaler_Enabled" and v is not None} == expected


def test_relocation_takes_the_game_folder_not_a_subfolder_with_its_name(tmp_path):
    from upscalers.service import _relocated
    root = tmp_path / "new/steamapps/common/Foo"
    old_target = tmp_path / "old/steamapps/common/Foo/Foo/Binaries/Win64"
    moved = _relocated(old_target / "helixsr-install.json", old_target, root)
    assert moved == root / "Foo/Binaries/Win64/helixsr-install.json"


def test_the_transition_says_when_helixsr_came_out(steam, helix_catalog, proc):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    assert service.begin_scaler_transition(APPID)["helix_removed"] is True
    service.finish_scaler_transition(APPID, service.scaler_transitions.pending(APPID)["token"], rollback=False)
    assert service.begin_scaler_transition(APPID)["helix_removed"] is False


def test_a_switch_that_cannot_start_after_helixsr_came_out_says_so(steam, helix_catalog, proc, monkeypatch):
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})

    def fail(*args, **kwargs):
        raise OSError("disk")

    monkeypatch.setattr(service.scaler_transitions, "begin", fail)
    with pytest.raises(UpscalerError, match="transition_failed_clean"):
        service.begin_scaler_transition(APPID)
    assert service.game(APPID)["install"] is None


def test_relocation_prefers_the_game_steam_runs_over_a_copy_left_behind(tmp_path):
    from upscalers.service import _relocated
    old_target = tmp_path / "old/steamapps/common/Foo/bin"
    root = tmp_path / "new/steamapps/common/Foo"
    for base in (old_target, root / "bin"):
        _write(base / "helixsr-install.json", "{}")
    assert _relocated(old_target / "helixsr-install.json", old_target, root) == root / "bin/helixsr-install.json"
    (root / "bin/helixsr-install.json").unlink()
    assert _relocated(old_target / "helixsr-install.json", old_target, root) == old_target / "helixsr-install.json"


def test_a_missing_record_still_asks_the_bridge_and_accepts_not_installed(steam, helix_catalog, proc):
    _, game = steam
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    (game / "bin/x64_dx12/helixsr-install.json").unlink()
    service.helix = GoneHelix()
    service.uninstall(APPID)
    assert service.helix.calls == [("remove",)]
    assert service.game(APPID)["install"] is None


def _mod_zip(path, members):
    import zipfile
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return path


def test_mod_layout_follows_the_exe_folder():
    from upscalers import user_mods
    assert user_mods.layout(["Game/ERSS-FG.dll", "Game/ERSS2/a.ini"], "Game") == {"ERSS-FG.dll": "Game/ERSS-FG.dll", "ERSS2/a.ini": "Game/ERSS2/a.ini"}
    assert user_mods.layout(["ERSS-FG v4/D3D12.dll", "ERSS-FG v4/ERSS2/a.ini"], "Game") == {"D3D12.dll": "ERSS-FG v4/D3D12.dll", "ERSS2/a.ini": "ERSS-FG v4/ERSS2/a.ini"}
    # A folder the game already has is part of where the mod goes, not a wrapper.
    assert user_mods.layout(["reframework/plugins/x.dll"], "", {"reframework"}) == {"reframework/plugins/x.dll": "reframework/plugins/x.dll"}
    assert user_mods.native_dlls(["D3D12.dll", "ERSS-FG.dll", "ERSS2/dxgi.dll", "dinput8.dll"]) == ["d3d12", "dinput8"]
    # A wrapper around the game's own path, and mods that reach elsewhere in the game.
    assert user_mods.layout(["ELDEN RING/Game/D3D12.dll"], "Game", set(), {"Game", "AdvGuide"}) == {"D3D12.dll": "ELDEN RING/Game/D3D12.dll"}
    with pytest.raises(user_mods.ModError, match="layout"):
        user_mods.layout(["bin/x64/version.dll", "r6/scripts/x.reds"], "bin/x64", set(), {"bin", "r6"})
    with pytest.raises(user_mods.ModError, match="layout"):
        user_mods.layout(["Game/Binaries/Win64/dxgi.dll", "Game/Content/Paks/~mods/x.pak"], "Game/Binaries/Win64", set(), {"Game", "Engine"})


def test_a_users_mod_goes_in_with_optiscaler_and_leaves_with_it(steam, fake_catalog, proc):
    home, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "D3D12.dll", b"game's own")
    archive = _mod_zip(home / "Downloads/ERSS-FG free v4.zip",
                       {"ERSS-FG/D3D12.dll": b"loader", "ERSS-FG/dxgi.dll": b"mod dxgi", "ERSS-FG/ERSS2/ERSS.ini": b"[x]"})
    service = _service(steam, fake_catalog, proc)
    assert service.mod_candidates(APPID)["candidates"][0]["filename"] == "ERSS-FG free v4.zip"
    detail = service.add_mod(APPID, str(archive))
    assert detail["mod"]["count"] == 3 and detail["mod"]["applied"] is False
    assert detail["mod"]["native_dlls"] == ["d3d12", "dxgi"]

    result = service.install(APPID, {"build": "fsr-test"})
    install = service.game(APPID)["install"]
    assert install["proxy"] != "dxgi.dll", "the mod's dxgi.dll keeps its name; OptiScaler moves aside"
    assert (target / install["proxy"]).is_file()
    assert (target / "dxgi.dll").read_bytes() == b"mod dxgi"
    assert (target / "D3D12.dll").read_bytes() == b"loader"
    assert (target / "ERSS2/ERSS.ini").is_file()
    assert {"d3d12", "dxgi"} <= set(install["native_dlls"])
    assert any("d3d12" in override for override in result["overrides"])
    assert service.game(APPID)["mod"]["applied"] is True
    (target / "ERSS2/ERSS.ini").write_bytes(b"[rewritten by the mod]")

    service.uninstall(APPID)
    assert (target / "D3D12.dll").read_bytes() == b"game's own"
    assert not (target / "dxgi.dll").exists() and not (target / "ERSS2").exists()


def test_a_loose_mod_dll_is_installed_and_the_original_is_restored(steam, fake_catalog, proc):
    home, game = steam
    target = game / "bin/x64_dx12"
    original = target / "D3D12.dll"
    _write(original, b"original")
    dll = home / "Downloads/d3d12.dll"
    _write(dll, b"replacement")
    service = _service(steam, fake_catalog, proc)

    assert service.mod_candidates(APPID)["candidates"] == []
    assert service.add_mod(APPID, str(dll))["mod"]["files"] == ["D3D12.dll"]
    service.install(APPID, {"build": "fsr-test"})
    assert original.read_bytes() == b"replacement"
    assert service.game(APPID)["mod"]["applied"] is True

    reserved = home / "Downloads/nvngx_dlss.dll"
    _write(reserved, b"reserved")
    with pytest.raises(UpscalerError, match="mod_conflict"):
        service.add_mod(APPID, str(reserved))
    assert service.game(APPID)["mod"]["applied"] is True

    service.uninstall(APPID)
    assert original.read_bytes() == b"original"
    assert [entry.name for entry in target.iterdir() if entry.name.casefold() == "d3d12.dll"] == ["D3D12.dll"]
    assert dll.read_bytes() == b"replacement"


def test_loose_mod_dll_rechecks_destination_before_install(steam, fake_catalog, proc):
    home, game = steam
    service = _service(steam, fake_catalog, proc)
    service.add_mod(APPID, str(_write(home / "Downloads/custom.dll")))
    protected = _write(home / "protected.dll", b"original")
    link = game / "bin/x64_dx12/CUSTOM.dll"
    link.symlink_to(protected)
    with pytest.raises(UpscalerError, match="dll_conflict"):
        service.install(APPID, {"build": "fsr-test"})
    assert link.is_symlink() and protected.read_bytes() == b"original"


@pytest.mark.parametrize("failure", [OSError, SystemExit])
def test_failed_mod_publication_preserves_the_previous_mod(tmp_path, monkeypatch, failure):
    from upscalers import user_mods

    first = _write(tmp_path / "first.dll", b"first")
    second = _write(tmp_path / "second.dll", b"second")
    store = user_mods.Store(tmp_path / "store")
    previous = store.adopt(APPID, first, tmp_path, tmp_path)
    replace = os.replace

    def fail_publication(source, destination):
        if destination == store.root / APPID:
            monkeypatch.setattr(os, "replace", replace)
            raise failure("publication failed")
        replace(source, destination)

    monkeypatch.setattr(os, "replace", fail_publication)
    with pytest.raises(user_mods.ModError if failure is OSError else SystemExit):
        store.adopt(APPID, second, tmp_path, tmp_path)
    if failure is SystemExit:
        store = user_mods.Store(store.root)
    assert store.status(APPID) == previous
    assert store.sources(APPID)["first.dll"].read_bytes() == b"first"
    assert store.adopt(APPID, second, tmp_path, tmp_path)["filename"] == "second.dll"


def test_loose_mod_dll_refuses_a_destination_symlink(steam, fake_catalog, proc):
    home, game = steam
    dll = _write(home / "Downloads/custom.dll")
    outside = _write(home / "protected.dll", b"original")
    link = game / "bin/x64_dx12/CUSTOM.dll"
    link.symlink_to(outside)
    service = _service(steam, fake_catalog, proc)

    with pytest.raises(UpscalerError, match="^mod_unsafe_archive$"):
        service.add_mod(APPID, str(dll))
    assert link.is_symlink()
    assert outside.read_bytes() == b"original"
    assert service.game(APPID)["mod"] is None


def test_loose_mod_dll_refuses_a_source_symlink(steam, fake_catalog, proc):
    home, _ = steam
    dll = _write(home / "protected.dll")
    link = home / "Downloads/custom.dll"
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(dll)
    service = _service(steam, fake_catalog, proc)

    with pytest.raises(UpscalerError, match="^mod_unreadable$"):
        service.add_mod(APPID, str(link))
    assert service.game(APPID)["mod"] is None


@pytest.mark.parametrize(("change", "code"), [
    ("grow", "too_large"),
    ("symlink", "unreadable"),
    ("parent_link", "unreadable"),
    ("fifo", "unreadable"),
    ("backslash", "unsafe_archive"),
])
def test_loose_mod_dll_checks_the_source_before_copying(tmp_path, monkeypatch, change, code):
    from upscalers import user_mods

    dll = _write(tmp_path / "input" / (r"folder\custom.dll" if change == "backslash" else "custom.dll"), b"initial")
    replacement = _write(tmp_path / "outside" / "custom.dll", b"secret")
    monkeypatch.setattr(user_mods.user_deps, "MAX_MEMBER", len(b"initial"))
    extract = user_mods._extract_all

    def change_source(path, wanted, destination, password, **limits):
        if change == "grow":
            with path.open("ab") as source:
                source.write(b"extra")
        elif change == "symlink":
            path.unlink()
            path.symlink_to(replacement)
        elif change == "parent_link":
            path.parent.rename(tmp_path / "original")
            path.parent.symlink_to(replacement.parent)
        elif change == "fifo":
            path.unlink()
            os.mkfifo(path)
        try:
            extract(path, wanted, destination, password, **limits)
        finally:
            if change == "grow":
                assert all(file.stat().st_size <= len(b"initial") for file in destination.iterdir())

    monkeypatch.setattr(user_mods, "_extract_all", change_source)
    store = user_mods.Store(tmp_path / "store")
    with pytest.raises(user_mods.ModError, match=f"^{code}$"):
        store.adopt(APPID, dll, tmp_path, tmp_path)
    assert store.status(APPID) is None


def test_a_mod_that_overwrites_optiscalers_files_is_refused(steam, fake_catalog, proc):
    home, _ = steam
    archive = _mod_zip(home / "Downloads/bad.zip", {"OptiScaler.ini": b"[x]", "nvngx.dll": b"x"})
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    # Refused when added, before an automatic reinstall could take the working upscaler out.
    with pytest.raises(UpscalerError, match="mod_conflict"):
        service.add_mod(APPID, str(archive))
    assert service.game(APPID)["install"] is not None and service.game(APPID)["mod"] is None


def test_a_mod_archive_escaping_the_game_folder_is_refused(steam, fake_catalog, proc):
    home, _ = steam
    archive = _mod_zip(home / "Downloads/evil.zip", {"../../evil.dll": b"x"})
    service = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match="mod_unsafe_archive"):
        service.add_mod(APPID, str(archive))
    assert service.game(APPID)["mod"] is None


def test_a_new_copy_of_the_mod_with_the_same_name_still_needs_a_reinstall(steam, fake_catalog, proc):
    home, game = steam
    archive = _mod_zip(home / "Downloads/ERSS-FG.zip", {"D3D12.dll": b"v1"})
    service = _service(steam, fake_catalog, proc)
    service.add_mod(APPID, str(archive))
    service.install(APPID, {"build": "fsr-test"})
    assert service.game(APPID)["mod"]["applied"] is True
    _mod_zip(home / "Downloads/ERSS-FG.zip", {"D3D12.dll": b"v2"})
    assert service.add_mod(APPID, str(archive))["mod"]["applied"] is False
    removed = service.remove_mod(APPID)["mod"]
    assert removed["removed"] is True and removed["applied"] is False, "its files stay in the game until the reinstall"


def test_a_mod_download_in_progress_is_reported(steam, fake_catalog, proc):
    home, _ = steam
    _write(home / "Downloads/ERSS-FG-v4.14.1-Release.7z.crdownload", b"x" * 2048)
    service = _service(steam, fake_catalog, proc)
    found = service.mod_candidates(APPID)
    assert found["downloading"] == {"filename": "ERSS-FG-v4.14.1-Release.7z.crdownload", "size": 2048}
    assert found["candidates"] == []


def test_a_password_protected_mod_asks_for_its_password(tmp_path, monkeypatch):
    # ERSS-FG ships as a 7z whose files are all encrypted (7zAES); the password is in its Patreon post.
    import subprocess
    from upscalers import user_mods
    archive = tmp_path / "ERSS-FG-v4.14.1-Release.7z"
    archive.write_bytes(b"7z")
    listing = ("Path = D3D12.dll\nSize = 4\nAttributes = A_ -rw-r--r--\nEncrypted = +\n\n"
               "Path = ERSS2/bin/ffx_cas_x64.dll\nSize = 4\nAttributes = A_ -rw-r--r--\nEncrypted = +\n")
    commands = []

    def run(command, timeout):
        commands.append(command)
        if command[1] == "l":
            return subprocess.CompletedProcess(command, 0, listing.encode(), b"")
        if "-pfree" not in command:
            return subprocess.CompletedProcess(command, 2, b"", b"ERROR: Wrong password : D3D12.dll")
        staging = Path(next(arg for arg in command if arg.startswith("-o"))[2:])
        (staging / "ERSS2/bin").mkdir(parents=True)
        (staging / "D3D12.dll").write_bytes(b"MZ")
        (staging / "ERSS2/bin/ffx_cas_x64.dll").write_bytes(b"MZ")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(user_mods.user_deps, "has_archiver", lambda tool: tool == "7z")
    monkeypatch.setattr(user_mods.user_deps, "run_archiver", run)
    store = user_mods.Store(tmp_path / "store")
    game = tmp_path / "Game"
    game.mkdir()
    with pytest.raises(user_mods.ModError, match="^password$"):
        store.adopt("1245620", archive, tmp_path, game)
    with pytest.raises(user_mods.ModError, match="password_wrong"):
        store.adopt("1245620", archive, tmp_path, game, "nope")
    assert store.adopt("1245620", archive, tmp_path, game, "free")["count"] == 2
    assert all(command[0] == "7z" for command in commands)


def test_erss6_uses_its_own_settings_and_keeps_dxgi(steam, fake_catalog, proc, monkeypatch):
    from upscalers import recipes
    home, game = steam
    target = game / "bin/x64_dx12"
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(
        APPID, mod_settings={"ERSS2/ERSS-FG.toml": {"Renderer.ScalingMode": '"FSR3U"'}},
        mod_frame_generation="ERSS-FG"))
    archive = _mod_zip(home / "Downloads/renamed.zip", {
        "DXGI.dll": b"loader", "ERSS.dll": b"mod", "ERSS/bin/amd_fidelityfx_loader_dx12.dll": b"ffx"})
    service = _service(steam, fake_catalog, proc)
    service.add_mod(APPID, str(archive))
    result = service.install(APPID, {"build": "fsr-test", "proxy": "dxgi.dll"})
    assert set(result["overrides"]) == {"winmm=n,b", "dxgi=n,b"}
    assert (target / "DXGI.dll").read_bytes() == b"loader"
    assert not (target / "ERSS2").exists()
    import tomllib
    config = tomllib.loads((target / "ERSS/ERSS.toml").read_text())
    assert config["Upscale"] == {"Provider": 2, "Quality": 2}
    assert config["FrameGen"]["Provider"] == 2
    settings = target / "ERSS/ERSS.toml"
    settings.write_text("[Upscale]\nProvider=2\nQuality=3\n")
    token = service.begin_scaler_transition(APPID)["token"]
    service.uninstall(APPID)
    service.finish_scaler_transition(APPID, token, rollback=True)
    assert tomllib.loads(settings.read_text())["Upscale"]["Quality"] == 3
    settings.write_text("[Upscale]\nProvider=1\nQuality=0\n[FrameGen]\nProvider=0\n")
    service.install(APPID, {"build": "fsr-test"})
    assert tomllib.loads(settings.read_text()) == {"Upscale": {"Provider": 1, "Quality": 0}, "FrameGen": {"Provider": 0}}
    service.uninstall(APPID)
    assert not (target / "ERSS").exists()


def test_a_recipe_prepares_the_mod_it_needs_without_the_user(steam, fake_catalog, proc, monkeypatch):
    # Elden Ring + ERSS-FG: VC++ runtime in the prefix, anti-cheat launcher swapped, FSR and FSR-FG on in its settings.
    from upscalers import prefix_dependencies, recipes, service as service_module, user_mods
    home, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "ERSS2/ERSS-FG.toml", b'OverlayToggleKey = "Home"\n\n[Renderer]\nScalingMode = "None"\nIsHDR = true\n')
    monkeypatch.setitem(recipes.RECIPES, APPID, recipes.Recipe(
        APPID, mod_launch_exe=("start_protected_game.exe", "eldenring.exe"),
        mod_settings={"ERSS2/ERSS-FG.toml": {"Renderer.ScalingMode": '"FSR3U"', "FrameGeneration.FrameGenMode": "1"}},
        mod_frame_generation="ERSS-FG"))
    monkeypatch.setattr(user_mods.pe, "imported_dlls", lambda path: {"msvcp140.dll", "kernel32.dll"} if path.endswith("ERSS-FG.dll") else set())
    prepared = []
    monkeypatch.setattr(prefix_dependencies, "prepare", lambda home, installed, verbs, *a, **k: prepared.append(tuple(verbs)))
    archive = _mod_zip(home / "Downloads/ERSS-FG.zip", {"D3D12.dll": b"MZ", "ERSS-FG.dll": b"MZ"})
    service = _service(steam, fake_catalog, proc)
    assert service.add_mod(APPID, str(archive))["mod"]["applied"] is False

    result = service.install(APPID, {"build": "fsr-test"})
    assert prepared == [("vcrun2022",)]
    script = home / ".local/share/panel-de-control/bin/pdc-launch-exe"
    assert result["wrappers"] == [str(script)] and result["env"] == {"PDC_LAUNCH_EXE": "start_protected_game.exe:eldenring.exe"}
    assert '"${@/%"$from"/"$to"}"' in script.read_text() and script.stat().st_mode & 0o111
    settings = (target / "ERSS2/ERSS-FG.toml").read_text()
    assert 'ScalingMode="FSR3U"' in settings and "FrameGenMode=1" in settings and "IsHDR = true" in settings
    assert service.overview()["installs"][APPID]["mod_fg"] == "ERSS-FG"

    (target / "ERSS2/ERSS-FG.toml").write_text("rewritten by the mod while playing")
    service.uninstall(APPID)
    assert APPID not in service.overview()["installs"]
    assert (target / "ERSS2/ERSS-FG.toml").read_bytes() == b'OverlayToggleKey = "Home"\n\n[Renderer]\nScalingMode = "None"\nIsHDR = true\n'
    assert not (target / "ERSS-FG.dll").exists()
    assert service_module._launch_result({}) == {}


def test_report_publishes_the_recorded_game_before_the_slow_disk_reads(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test"})
    started, release = threading.Event(), threading.Event()
    real = service.diagnose

    def slow(appid, **kwargs):
        started.set()
        release.wait(5)
        return real(appid, **kwargs)

    monkeypatch.setattr(service, "diagnose", slow)
    partial: dict = {}
    worker = threading.Thread(target=service.report, kwargs={"partial": partial})
    worker.start()
    try:
        assert started.wait(5)
        recorded = partial["games"][0]
        assert recorded["appid"] == APPID and recorded["scanned"] is False
        assert recorded["install"]["build"] == "fsr-test"
        assert recorded["history"][-1]["build"] == "fsr-test"
    finally:
        release.set()
        worker.join(5)
    assert partial["games"][0].get("scanned") is not False
    assert partial["games"][0]["elapsed_ms"] >= 0


def test_user_mod_downloads_are_the_shared_file():
    from upscalers import user_mods
    shared = json.loads((Path(__file__).resolve().parents[1] / "shared" / "upscalers" / "user_mods.json").read_text(encoding="utf-8"))
    assert user_mods.DOWNLOADS == shared
    assert user_mods.DOWNLOADS["1245620"].startswith("https://www.patreon.com/")


def test_user_file_patterns_are_the_shared_file_and_cover_every_mod_page():
    from upscalers import user_mods
    shared = json.loads((Path(__file__).resolve().parents[1] / "shared" / "upscalers" / "user_file_patterns.json").read_text(encoding="utf-8"))
    assert user_mods.PATTERNS == shared
    assert user_mods.PATTERNS["mods"]["1245620"] == ["ERSS"]
    assert user_mods.PATTERNS["user_files"]["puredark-upscaler-base"] == ["UpscalerBase", "PDPerf"]
    assert set(user_mods.PATTERNS["mods"]) <= set(user_mods.DOWNLOADS)


def test_helixsr_installs_when_chosen_even_if_the_recipe_keeps_the_fsr31_library(steam, helix_catalog, proc, monkeypatch):
    _, game = steam
    folder = game / "bin/x64_dx12"
    (folder / "amd_fidelityfx_upscaler_dx12.dll").unlink()
    _write(folder / "amd_fidelityfx_dx12.dll", b"ffx 1.0.1")
    monkeypatch.setitem(recipes.RECIPES, APPID, replace(recipes.recipe_for("2322010", platform="linux", arch="x86_64"), appid=APPID))
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    assert service.helix.calls


def test_helixsr_installs_when_the_legacy_library_is_beyond_the_first_four_fsr31_copies(steam, helix_catalog, proc, monkeypatch):
    _, game = steam
    for index in range(5):
        _write(game / f"a{index}/amd_fidelityfx_upscaler_dx12.dll", b"ffx")
    _write(game / "z/amd_fidelityfx_dx12.dll", b"ffx 1.0.1")
    monkeypatch.setitem(recipes.RECIPES, APPID, replace(recipes.recipe_for("2322010", platform="linux", arch="x86_64"), appid=APPID))
    service = _service(steam, helix_catalog, proc)
    service.helix = FakeHelix()
    service.install(APPID, {"build": "hlx-fsr4"})
    assert service.helix.calls


@pytest.fixture
def silent_anti_cheat(monkeypatch):
    base = recipes.RECIPES.get(APPID) or recipes.Recipe(APPID)
    monkeypatch.setattr(recipes, "RECIPES", {**recipes.RECIPES, APPID: replace(base, anti_cheat=True)})


def test_a_recipe_anti_cheat_asks_the_warning_for_engines_that_change_game_files(steam, proton_catalog, proc, silent_anti_cheat):
    service = _service(steam, proton_catalog, proc)
    assert service.game(APPID)["analysis"]["anti_cheat"] is True
    with pytest.raises(UpscalerError, match="anti_cheat"):
        service.install(APPID, {"build": "fsr-test"})
    service.install(APPID, {"build": "fsr-test", "confirm_anti_cheat": True})


def test_a_recipe_anti_cheat_does_not_block_proton_fsr4_which_writes_nothing(steam, proton_catalog, proc, silent_anti_cheat):
    service = _service(steam, proton_catalog, proc)
    assert "proton" in service.game(APPID)["analysis"]["anti_cheat_exempt"]
    assert service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE"})["env"] == {"FSR4_UPGRADE": "1"}


def test_the_accepted_warning_is_stored_by_every_engine_except_proton(steam, proton_catalog, proc, silent_anti_cheat):
    service = _service(steam, proton_catalog, proc)
    service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE", "confirm_anti_cheat": True})
    assert service.game(APPID)["install"]["anti_cheat_accepted"] is False
    service.uninstall(APPID)
    service.install(APPID, {"build": "fsr-test", "confirm_anti_cheat": True})
    assert service.game(APPID)["install"]["anti_cheat_accepted"] is True


def test_the_accepted_warning_is_stored_by_the_standalone_dll_engine(steam, dll_catalog, proc, silent_anti_cheat):
    service = _service(steam, dll_catalog, proc)
    service.install(APPID, {"build": "dll-test", "confirm_anti_cheat": True})
    assert service.game(APPID)["install"]["anti_cheat_accepted"] is True


def test_file_anti_cheat_does_not_block_proton_fsr4_but_still_asks_for_file_writers(steam, proton_catalog, proc):
    _, game = steam
    _write(game / "EasyAntiCheat/EasyAntiCheat_EOS_Setup.exe", b"MZ")
    service = _service(steam, proton_catalog, proc)
    assert service.game(APPID)["analysis"]["anti_cheat_exempt"] == ["proton"]
    assert service.install(APPID, {"build": "proton-fsr4", "env": "FSR4_UPGRADE"})["env"] == {"FSR4_UPGRADE": "1"}
    with pytest.raises(UpscalerError, match="anti_cheat"):
        service.install(APPID, {"build": "fsr-test"})


def test_diablo_iv_recipe_prefers_proton_fsr4_on_rdna3_and_4_and_lite_on_rdna2():
    recipe = recipes.recipe_for("2344520", platform="linux", arch="x86_64")
    assert recipe.anti_cheat and recipe.recommended_input == "dlss" and recipe.args == ("-dx12",)
    assert recipe.signed_only
    assert [catalog.preferred_build(gpu, recipe) for gpu in ("rdna2", "rdna3", "rdna4")] == [
        "fsr-4.1.1", "proton-fsr4", "proton-fsr4"]


@pytest.mark.parametrize("platform,arch", [("windows", "x86_64"), ("linux", "aarch64")])
def test_a_games_protection_applies_whatever_platform_its_entry_targets(platform, arch):
    recipe = recipes.recipe_for("2344520", platform=platform, arch=arch)
    assert recipe.anti_cheat and recipe.signed_only
    assert recipe.recommended_build is None


REAL_BUILDS = dict(catalog.BUILDS)


def test_signed_only_recipe_lists_every_supported_build_and_recommends_the_signed_fsr_411_on_rdna2():
    recipe = recipes.recipe_for("2344520", platform="linux", arch="x86_64")
    offered = {row["id"] for row in catalog.describe("rdna2", "steam_deck_lcd", recipe) if row["supported"]}
    plain = {row["id"] for row in catalog.describe("rdna2", "steam_deck_lcd") if row["supported"]}
    assert "fsr-4.1.1" in offered and plain <= offered
    assert catalog.preferred_build("rdna2", recipe) == "fsr-4.1.1"


def test_signed_only_install_writes_only_signed_pieces(steam, fake_catalog, proc, monkeypatch):
    _, game = steam
    from test_upscalers_pe_sign import make_pe
    unpacked = Path(fake_catalog) / "cache" / catalog.ASSETS[catalog.OPTISCALER_ARCHIVE].sha256 / "unpacked"
    for name in ("dlssg_to_fsr3_amd_is_better.dll", "fakenvapi.dll"):
        make_pe(unpacked / name, signed=False)
    make_pe(unpacked / "amd_fidelityfx_dx12.dll", signed=True)
    monkeypatch.setitem(catalog.ASSETS, catalog.OPTISCALER_ARCHIVE, replace(catalog.ASSETS[catalog.OPTISCALER_ARCHIVE], signed=True))
    monkeypatch.setitem(catalog.ASSETS, "extra", replace(catalog.ASSETS["extra"], signed=True))
    monkeypatch.setitem(catalog.ASSETS, "loose", replace(catalog.ASSETS["extra"], id="loose", signed=False))
    monkeypatch.setitem(catalog.BUILDS, "unsigned", replace(catalog.BUILDS["fsr-test"], id="unsigned", assets=("loose",)))
    monkeypatch.setitem(catalog.ASSETS, "amdxcffx64-4.1.1", replace(catalog.ASSETS["extra"], id="amdxcffx64-4.1.1"))
    monkeypatch.setitem(catalog.BUILDS, "fsr-4.1.1", REAL_BUILDS["fsr-4.1.1"])
    base = recipes.RECIPES.get(APPID) or recipes.Recipe(APPID)
    monkeypatch.setattr(recipes, "RECIPES", {**recipes.RECIPES, APPID: replace(base, anti_cheat=True, signed_only=True)})
    service = _service(steam, fake_catalog, proc)
    assert service.game(APPID)["preferred"] == "fsr-4.1.1"
    service.install(APPID, {"build": "unsigned", "confirm_anti_cheat": True})
    service.install(APPID, {"build": "fsr-4.1.1", "confirm_anti_cheat": True})
    target = game / "bin/x64_dx12"
    names = {p.name for p in target.iterdir() if p.is_file()}
    assert {"dxgi.dll", "amdxcffx64.dll", "OptiScaler.ini"} <= names
    assert not names & {"dlssg_to_fsr3_amd_is_better.dll", "fakenvapi.dll"}
    assert "amd_fidelityfx_dx12.dll" in names
    assert (target / "amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"x"
    assert (target / "D3D12_Optiscaler/D3D12Core.dll").is_file()
    text = (target / "OptiScaler.ini").read_text()
    assert "Fsr4Update=true" in text and "Fsr4ForceEnableInt8=true" in text and "Dx12Upscaler=fsr31" in text


class _NewerOptiScaler:
    def __init__(self, tag="v0.9.5-final", fail=False):
        self.tag, self.fail, self.resolved = tag, fail, False

    def tracked(self, asset):
        return asset.id == catalog.OPTISCALER_ARCHIVE

    def resolve(self, asset):
        assert not self.fail, "signed_only must not resolve latest"
        self.resolved = True
        return asset

    def version(self, asset):
        return self.tag if self.resolved and self.tracked(asset) else None


def _fsr411_install(steam, fake_catalog, proc, monkeypatch, latest, signed):
    _, game = steam
    monkeypatch.setitem(catalog.ASSETS, catalog.OPTISCALER_ARCHIVE, replace(catalog.ASSETS[catalog.OPTISCALER_ARCHIVE], signed=True))
    monkeypatch.setitem(catalog.ASSETS, "extra", replace(catalog.ASSETS["extra"], signed=True))
    monkeypatch.setitem(catalog.ASSETS, "amdxcffx64-4.1.1", replace(catalog.ASSETS["extra"], id="amdxcffx64-4.1.1"))
    monkeypatch.setitem(catalog.BUILDS, "fsr-4.1.1", REAL_BUILDS["fsr-4.1.1"])
    base = recipes.RECIPES.get(APPID) or recipes.Recipe(APPID)
    monkeypatch.setattr(recipes, "RECIPES", {**recipes.RECIPES, APPID: replace(base, anti_cheat=True, signed_only=signed)})
    service = _service(steam, fake_catalog, proc)
    service.latest = latest
    service.install(APPID, {"build": "fsr-4.1.1", "confirm_anti_cheat": True})
    return (game / "bin/x64_dx12" / "OptiScaler.ini").read_text()


def test_signed_only_recipe_never_resolves_a_newer_optiscaler(steam, fake_catalog, proc, monkeypatch):
    text = _fsr411_install(steam, fake_catalog, proc, monkeypatch, _NewerOptiScaler(fail=True), True)
    assert "Fsr4ForceEnableInt8=true" in text


@pytest.mark.parametrize("tag,expected", [("v0.9.5-final", "Fsr4ForceEnableInt8=1"), ("v0.9.4-final", "Fsr4ForceEnableInt8=true")])
def test_int8_flag_becomes_a_mode_from_optiscaler_095(steam, fake_catalog, proc, monkeypatch, tag, expected):
    text = _fsr411_install(steam, fake_catalog, proc, monkeypatch, _NewerOptiScaler(tag), False)
    assert expected in text


def test_xemfg_reinstall_restores_advanced_editor_value(steam, fake_catalog, proc, monkeypatch):
    home, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "amd_fidelityfx_framegeneration_dx12.dll", b"game fg")
    _steam_build(steam, "99")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("intel",)))
    intel = UpscalerService(str(home), str(fake_catalog), "intel", proc=str(proc), arc_mfg=True)
    choice = {"build": "fsr-test", "fg": "on", "fg_route": "game"}
    intel.install(APPID, {**choice, "fg_multiplier": 3})
    intel.configure(APPID, {"fg": "off"})
    key = "XeFG.InterpolationCount"
    intel.set_ini(APPID, key, "1")

    intel.install(APPID, {**choice, "fg_multiplier": 4})
    assert ini.read((target / "OptiScaler.ini").read_text(), key) == "3"
    intel.configure(APPID, {"fg": "off"})

    assert ini.read((target / "OptiScaler.ini").read_text(), key) == "1"
    assert intel.set_ini(APPID, key, "2")["value"] == "2"


@pytest.mark.parametrize(
    "case", [item for item in _AUTO_CORRECTION_FG_CASES if item["name"].startswith("arc-xefg-")],
    ids=lambda item: item["name"],
)
def test_auto_correction_uses_fg_release_eligibility(steam, fake_catalog, proc, monkeypatch, case):
    from upscalers import logread

    home, game = steam
    for paths in case["input"]["analysis"]["inputs"].values():
        for path in paths:
            _write(game / path, b"game frame generation")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("intel",)))
    service = UpscalerService(str(home), str(fake_catalog), "intel", proc=str(proc),
                              arc_mfg=case["input"]["arc_mfg"])
    service.search = lambda term: []
    options = case["input"]["options"]
    choice = {"build": "fsr-test", "optiscaler_release": "nightly", "fg": "on" if options["fg"] else "off",
              "fg_route": options["fg_route"], "fg_multiplier": options["fg_multiplier"]}
    service.install(APPID, choice)
    if options["fg"]:
        assert service.game(APPID)["install"]["fg_plan"]["output"] == "xefg"
    else:
        assert service.game(APPID)["install"]["fg_plan"] is None

    monkeypatch.setattr(logread, "fallback", lambda *_: {"reason": case["input"]["fallback"]})
    service.session_started(APPID)
    record = {"appid": APPID, "start": "launch", "ended_by": "game_stopped", "seconds": 120,
              "outcome": "normal", "process": [{"names": ["witcher3.exe"]}],
              "injections": service.session_injections(APPID)}
    service.session_outcome(record)
    correction = service.game(APPID).get("auto_correction")
    if case["expected"] is None:
        assert correction is None
    else:
        assert {key: correction[key] for key in ("from", "to", "reason", "state")} == case["expected"]


def test_helixsr_fg_eligibility_uses_effective_release_build(steam, fake_catalog, proc, monkeypatch, generic_dx12_recipe):
    case = next(item for item in _AUTO_CORRECTION_FG_CASES if item["name"] == "helixsr-fg-effective-build")
    home, game = steam
    _write(game / "bin/x64_dx12/nvngx_dlssg.dll", b"game frame generation")
    _write(game / "bin/x64_dx12/sl.interposer.dll", b"streamline")
    monkeypatch.setitem(catalog.BUILDS, "fsr-test", replace(catalog.BUILDS["fsr-test"], gpus=("rdna3",)))
    monkeypatch.setitem(catalog.BUILDS, "fsr-test-v10", replace(catalog.BUILDS["fsr-test"], id="fsr-test-v10",
                                                                  archive=catalog.OPTISCALER_BETA))
    monkeypatch.setattr(catalog, "ANR_BUILDS", {"rdna3": "fsr-test-v10"})
    helix_payload = b"HelixSR fixture"
    monkeypatch.setitem(catalog.ASSETS, catalog.HELIXSR_ARCHIVE,
                        Asset(catalog.HELIXSR_ARCHIVE, "helix.zip", hashlib.sha256(helix_payload).hexdigest(),
                              len(helix_payload), ("http://invalid",)))
    build = catalog.BUILDS["fsr-test"]
    assert catalog.ASSETS[build.archive].generation == case["input"]["base_generation"]
    service = UpscalerService(str(home), str(fake_catalog), "rdna3", proc=str(proc))
    service.search = lambda term: []

    channel_builds = {
        release: catalog.for_install(build, case["input"]["analysis"]["inputs"], "rdna3",
                                     optiscaler_release=release)
        for release in catalog.OPTISCALER_RELEASES
    }
    assert {release: catalog.anr_capable(effective, "rdna3") for release, effective in channel_builds.items()} == case["release_eligibility"]
    assert {release: catalog.ASSETS[effective.archive].generation for release, effective in channel_builds.items()} == case["input"]["effective_generation_by_release"]

    with pytest.raises(UpscalerError, match="helixsr_fg_build"):
        service.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "helixsr-fg",
                                "optiscaler_release": "recommended"})

    class ReachedPayload(Exception):
        pass

    monkeypatch.setattr(service, "_fetch_assets", lambda *args, **kwargs: (_ for _ in ()).throw(ReachedPayload()))
    with pytest.raises(ReachedPayload):
        service.install(APPID, {"build": "fsr-test", "fg": "on", "fg_route": "helixsr-fg",
                                "optiscaler_release": "nightly"})


@pytest.mark.parametrize(("content", "problem"), [(b"", "manifest_empty"), (b"\0" * 512, "manifest_empty"),
                                                  (b'"AppState" {', "manifest_without_folder")])
def test_a_game_with_an_upscaler_survives_a_damaged_steam_manifest(steam, fake_catalog, proc, content, problem):
    _, game = steam
    service = _service(steam, fake_catalog, proc)
    service.install(APPID, {"build": "fsr-test", "proxy": "dxgi.dll"})
    manifest = game.parents[1] / f"appmanifest_{APPID}.acf"
    healthy = manifest.read_bytes()
    manifest.write_bytes(content)

    report = service.game(APPID)
    assert report["install"]["build"] == "fsr-test"
    assert report["analysis"]["target"] == str(game / "bin/x64_dx12")
    lookup = service.diagnose(APPID)["steam_lookup"]
    assert (lookup[problem], lookup["found_install"]) == (1, 1)
    service.install(APPID, {"build": "fsr-test", "proxy": "winmm.dll"})
    assert (game / "bin/x64_dx12/winmm.dll").is_file()
    manifest.unlink()
    _running(proc, game)
    with pytest.raises(UpscalerError, match="running"):
        service.uninstall(APPID)
    assert (game / "bin/x64_dx12/winmm.dll").is_file()
    (proc / "4242/cmdline").unlink()
    manifest.write_bytes(content)

    service.uninstall(APPID)
    assert not (game / "bin/x64_dx12/dxgi.dll").exists()
    restarted = _service(steam, fake_catalog, proc)
    assert restarted.game(APPID)["install"] is None

    manifest.write_bytes(healthy)
    assert "found_install" not in restarted.diagnose(APPID)["steam_lookup"]
    manifest.unlink()
    with pytest.raises(UpscalerError):
        restarted.game(APPID)
