import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from upscalers import UpscalerError, catalog, recipe_catalog
from test_upscalers import _service, _write, proc as proc


APPID = "4162040"
BUILD = "fsr-4.1.2-lite-dll"
EXE = "games/ZenlessZoneZero Game/ZenlessZoneZero.exe"
PROVIDER = "amd_fidelityfx_upscaler_dx12.dll"


@pytest.fixture
def zenless(tmp_path, monkeypatch):
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    monkeypatch.setattr(recipe_catalog.host_platform, "machine", lambda: "x86_64")
    home = tmp_path / "player home"
    steam = home / ".local/share/Steam"
    library = tmp_path / "SD Card Steam Library"
    _write(steam / "steamapps/libraryfolders.vdf", f'"libraryfolders" {{ "0" {{ "path" "{library}" }} }}')
    _write(library / f"steamapps/appmanifest_{APPID}.acf",
           f'"AppState" {{ "appid" "{APPID}" "name" "Zenless Zone Zero" "installdir" "Zenless Zone Zero" "StateFlags" "4" }}')
    game = library / "steamapps/common/Zenless Zone Zero"
    _write(game / "HYP.exe")
    _write(game / EXE, b"MZ" + b"\0" * 64)
    return home, game


@pytest.fixture
def service(zenless, proc, tmp_path):
    service = _service(zenless, tmp_path / "state", proc)
    service.device = "steam_deck_lcd"
    return service


def test_steam_lite_profile_requires_the_game_provider(zenless, service):
    _, game = zenless
    target = game / EXE
    _write(game / "another-folder" / PROVIDER)
    assert BUILD not in service.game(APPID)["recipe_info"]["automatic_builds"]

    _write(target.with_name(PROVIDER))
    assert service.game(APPID)["preferred"] != BUILD
    assert service.game(APPID)["recipe_info"]["automatic_builds"] == [BUILD]
    compatibility = service.compatibility([APPID])[APPID]
    assert "FSR 3.1" in compatibility["inputs"]

    service.set_exe(APPID, "HYP.exe")
    assert service.game(APPID)["analysis"]["exe"] == "HYP.exe"
    assert BUILD not in service.game(APPID)["recipe_info"]["automatic_builds"]

    service.set_exe(APPID, None)
    service.gpu = "rdna3"
    assert BUILD not in service.game(APPID)["recipe_info"]["automatic_builds"]


def test_missing_provider_never_redirects_lite_to_another_folder(zenless, service, tmp_path, monkeypatch):
    _, game = zenless
    provider = _write((game / EXE).with_name(PROVIDER), "original")
    other = _write(game / "another-folder" / PROVIDER, "unrelated")
    monkeypatch.setattr(service.cache, "ensure", lambda *_: _write(tmp_path / PROVIDER, "lite"))
    assert BUILD in service.game(APPID)["recipe_info"]["automatic_builds"]
    checkpoint = service.begin_scaler_transition(APPID)
    provider.unlink()
    with pytest.raises(UpscalerError, match="dll_no_target"):
        service.install(APPID, {"build": BUILD, "confirm_anti_cheat": True})
    assert other.read_text() == "unrelated"
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)


def test_managed_lite_install_changes_only_the_game_provider_and_launch_argv(zenless, service, tmp_path, monkeypatch):
    _, game = zenless
    target = game / EXE
    provider = _write(target.with_name(PROVIDER), "original provider")
    files = {
        _write(target.with_name("amd_fidelityfx_loader_dx12.dll"), "loader"): "loader",
        _write(target.with_name("amd_fidelityfx_framegeneration_dx12.dll"), "frame generation"): "frame generation",
        _write(target.with_name("HoYoKProtect.sys"), "security driver"): "security driver",
        _write(game / "another-folder" / "amd_fidelityfx_dx12.dll", "other provider"): "other provider",
    }
    asset_id = catalog.BUILDS[BUILD].replace[PROVIDER]
    payload = _write(tmp_path / "download" / PROVIDER, "lite provider")
    monkeypatch.setattr(service.cache, "ensure", lambda asset, *_: {asset_id: payload}[asset.id])
    request = {"build": BUILD, "confirm_anti_cheat": True}
    with pytest.raises(UpscalerError, match="anti_cheat"):
        service.install(APPID, {"build": BUILD})
    with pytest.raises(UpscalerError, match="recipe_transaction_required"):
        service.install(APPID, request)
    assert provider.read_text() == "original provider"

    checkpoint = service.begin_scaler_transition(APPID)
    result = service.install(APPID, request)
    service.finish_scaler_transition(APPID, checkpoint["token"])

    assert provider.read_text() == "lite provider"
    assert all(path.read_text() == data for path, data in files.items())
    assert result["files"] == 1
    assert result["overrides"] == []
    assert service.game(APPID)["install"]["exe"] == EXE
    assert service.verify(APPID)["result"] == "not_run"

    options = " ".join(f"{name}={value}" for name, value in result["env"].items())
    config = Path(shlex.split(result["env"]["DXVK_CONFIG_FILE"])[0])
    assert "dxgi.customDeviceId = 7550" in config.read_text()
    command = [
        sys.executable, "-c", "import json, os, sys; print(json.dumps([os.getcwd(), sys.argv[1:]]))",
        "waitforexitandrun", str(game / "HYP.exe"), "-arg", "keep spaces", f"--other={game / 'HYP.exe'}",
    ]
    launch = f"{options} {' '.join(result['wrappers'])} {shlex.join(command + result['args'])}"
    run = subprocess.run(["bash", "-c", launch], cwd=game, check=True, text=True, capture_output=True)
    cwd, args = json.loads(run.stdout)
    assert Path(cwd).resolve() == game.resolve()
    assert args == ["waitforexitandrun", str(target), "-arg", "keep spaces", f"--other={game / 'HYP.exe'}", "-use-d3d12"]

    for launcher, expected in (("HYP.exe", EXE), ("otherHYP.exe", "otherHYP.exe")):
        command[4] = launcher
        launch = f"{options} {' '.join(result['wrappers'])} {shlex.join(command + result['args'])}"
        run = subprocess.run(["bash", "-c", launch], cwd=game, check=True, text=True, capture_output=True)
        _, args = json.loads(run.stdout)
        assert args[1] == expected

    checkpoint = service.begin_scaler_transition(APPID)
    restore = service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    assert restore["wrappers"] == result["wrappers"]
    assert restore["env"] == result["env"]
    service.finish_scaler_transition(APPID, checkpoint["token"])

    service.record_added_args(APPID, result["args"])
    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, request)
    service.record_added_args(APPID, [])
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.uninstall(APPID)["args"] == ["-use-d3d12"]
    assert provider.read_text() == "original provider"
    assert all(path.read_text() == data for path, data in files.items())

    restarted = _service(zenless, tmp_path / "state", service.proc)
    assert restarted.game(APPID)["launch_removal_pending"]
    provider.write_text("updated by Steam")
    assert restarted.uninstall(APPID)["args"] == ["-use-d3d12"]
    assert provider.read_text() == "updated by Steam"
    empty = {"version": 1, "env": [], "wrappers": {"before": [], "applied": [], "added": []}}
    restarted.set_launch_receipt(APPID, "upscaler", {**empty, "pending": True})
    assert restarted.game(APPID)["launch_removal_pending"]
    restarted.set_launch_receipt(APPID, "upscaler", empty)
    assert not restarted.game(APPID).get("launch_removal_pending")
    with pytest.raises(UpscalerError, match="not_patched"):
        restarted.uninstall(APPID)


def test_explicit_launcher_keeps_steam_options_and_only_changes_the_game_provider(zenless, service, tmp_path, monkeypatch):
    _, game = zenless
    provider = _write((game / EXE).with_name(PROVIDER), "original")
    other = _write(game / "another-folder" / PROVIDER, "unrelated")
    asset_id = catalog.BUILDS[BUILD].replace[PROVIDER]
    payload = _write(tmp_path / "download" / PROVIDER, "lite")
    monkeypatch.setattr(service.cache, "ensure", lambda asset, *_: {asset_id: payload}[asset.id])
    service.set_exe(APPID, "HYP.exe")
    result = service.install(APPID, {"build": BUILD, "confirm_anti_cheat": True})
    assert not result.get("wrappers")
    assert provider.read_text() == "lite"
    assert other.read_text() == "unrelated"
    assert service.game(APPID)["install"]["exe"] == "HYP.exe"
