import json

import pytest

from test_upscalers import APPID, _service, _write, fake_catalog as fake_catalog, proc as proc, steam as steam
from upscalers import external_mods
from upscalers.service import UpscalerError

RESHADE_INI = "[GENERAL]\nEffectSearchPaths=.\\reshade-shaders\\Shaders\n"


@pytest.fixture
def modded(steam, monkeypatch):
    _, game = steam
    target = game / "bin/x64_dx12"
    _write(target / "Luma-Witcher.addon", b'MZ...Luma for "Witcher" is developed by someone')
    _write(target / "Luma/Global/Luma_Copy_PS.hlsl", "shader")
    _write(target / "Luma/Global/cache.cso", "compiled")
    _write(target / "dxgi.dll", b"MZ reshade")
    _write(target / "ReShade.ini", RESHADE_INI)
    _write(target / "reshade-shaders/Shaders/a.fx", "fx")
    _write(target / "winmm.dll", b"MZ something else")
    _write(target / "version.dll", b"MZ system copy")
    products = {"dxgi.dll": {"ProductName": "ReShade"}, "version.dll": {"CompanyName": "Microsoft Corporation"}}
    monkeypatch.setattr(external_mods.pe, "version_strings", lambda path: products.get(path.rsplit("/", 1)[-1], {}))
    return target


def _tree(target):
    return {path.relative_to(target).as_posix(): path.read_bytes() for path in target.rglob("*") if path.is_file()}


def _found(service):
    return {mod["id"]: mod["removable"] for mod in service.game(APPID)["external_mods"]["found"]}


def test_lists_what_it_recognises_and_shows_the_rest_without_removal(steam, fake_catalog, proc, modded):
    assert _found(_service(steam, fake_catalog, proc)) == {"luma": True, "reshade": True, "file:winmm.dll": False}


def test_removing_keeps_a_copy_that_comes_back_whole(steam, fake_catalog, proc, modded):
    service = _service(steam, fake_catalog, proc)
    before = _tree(modded)
    service.remove_external_mod(APPID, "luma")
    assert not (modded / "Luma").exists() and not (modded / "Luma-Witcher.addon").exists()
    assert (modded / "dxgi.dll").is_file() and (modded / "winmm.dll").is_file()
    detail = service.game(APPID)["external_mods"]
    assert detail["saved"] == [{"id": "luma", "name": "Luma"}] and "luma" not in _found(service)

    restarted = _service(steam, fake_catalog, proc)
    restarted.restore_external_mod(APPID, "luma")
    assert _tree(modded) == before
    assert restarted.game(APPID)["external_mods"]["saved"] == []


def test_leftovers_without_a_loader_are_recognised(steam, fake_catalog, proc, modded):
    (modded / "Luma-Witcher.addon").unlink()
    (modded / "dxgi.dll").unlink()
    service = _service(steam, fake_catalog, proc)
    assert {"luma", "reshade"} <= {key for key, removable in _found(service).items() if removable}


@pytest.mark.parametrize("mod_id", ["file:winmm.dll", "optiscaler", "../x"])
def test_unidentified_files_cannot_be_removed(steam, fake_catalog, proc, modded, mod_id):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    with pytest.raises(UpscalerError, match="external_missing"):
        service.remove_external_mod(APPID, mod_id)
    assert _tree(modded) == before


def test_files_panel_installed_are_never_listed(steam, fake_catalog, proc, modded):
    _write(modded / ".pdc-upscaler/manifest.json", json.dumps({"files": {
        "Luma-Witcher.addon": "h", "Luma/Global/Luma_Copy_PS.hlsl": "h", "dxgi.dll": "h", "ReShade.ini": "h", "winmm.dll": "h"}}))
    service = _service(steam, fake_catalog, proc)
    assert _found(service) == {}
    (modded / ".pdc-upscaler/manifest.json").write_text("{broken")
    assert _found(service) == {}
    with pytest.raises(UpscalerError, match="external_failed"):
        service.remove_external_mod(APPID, "luma")


@pytest.mark.parametrize("engine,locked", [("dll", False), ("optiscaler", True), (None, True)])
def test_only_panels_own_injector_locks_removal(steam, fake_catalog, proc, modded, engine, locked):
    service = _service(steam, fake_catalog, proc)
    service._game_state(APPID)["install"] = {"engine": engine, "build": "fsr-test", "target": str(modded), "options": {}}
    assert service._external_mods_locked(APPID) is locked
    if locked:
        with pytest.raises(UpscalerError, match="external_locked"):
            service.remove_external_mod(APPID, "luma")
    else:
        service.remove_external_mod(APPID, "luma")
        assert not (modded / "Luma").exists()


def test_a_failed_removal_leaves_the_game_as_it_was(steam, fake_catalog, proc, modded, monkeypatch):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    real, calls = external_mods.safe_move.move_entry, []

    def failing(source, *args, **kwargs):
        calls.append(source)
        if len(calls) == 3:
            raise OSError("disk full")
        return real(source, *args, **kwargs)

    monkeypatch.setattr(external_mods.safe_move, "move_entry", failing)
    with pytest.raises(UpscalerError, match="external_failed"):
        service.remove_external_mod(APPID, "luma")
    assert _tree(modded) == before
    assert service.game(APPID)["external_mods"]["saved"] == []


def test_putting_back_never_overwrites_a_newer_file(steam, fake_catalog, proc, modded):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    _write(modded / "Luma-Witcher.addon", b"newer")
    with pytest.raises(UpscalerError, match="external_conflict"):
        service.restore_external_mod(APPID, "luma")
    assert (modded / "Luma-Witcher.addon").read_bytes() == b"newer"
    assert service.game(APPID)["external_mods"]["saved"]


def test_a_linked_folder_is_not_followed(steam, fake_catalog, proc, modded, tmp_path):
    outside = tmp_path / "outside"
    _write(outside / "Global/Luma_Copy_PS.hlsl", "mine")
    external_mods.shutil.rmtree(modded / "Luma")
    (modded / "Luma-Witcher.addon").unlink()
    (modded / "Luma").symlink_to(outside)
    assert "luma" not in _found(_service(steam, fake_catalog, proc))


def test_another_optiscaler_can_be_removed_but_helixsr_keeps_its_own_installer(steam, fake_catalog, proc, modded):
    _write(modded / "winmm.dll", b"MZ...OptiScaler build...")
    _write(modded / "OptiScaler.ini", "[FSR]\n")
    service = _service(steam, fake_catalog, proc)
    assert _found(service)["optiscaler"] is True
    _write(modded / "helixsr-install.json", json.dumps({"files": []}))
    found = _found(service)
    assert found["helixsr"] is False and "optiscaler" not in found


def test_running_game_is_refused(steam, fake_catalog, proc, modded, monkeypatch):
    from upscalers import games
    monkeypatch.setattr(games, "running_under", lambda *args: True)
    service = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match="running"):
        service.remove_external_mod(APPID, "luma")
