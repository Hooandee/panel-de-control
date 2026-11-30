"""A removal that fails on one file still puts the game's originals back, and the game's settings follow the files."""

import json
import shutil
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

for _name in ("pwd", "fcntl"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from upscalers import auto_recipes, game_config, games, ini, ownership  # noqa: E402
from upscalers.service import UpscalerService, _carry_of  # noqa: E402


def _manifest(target: Path, files: dict, backups: list, **extra) -> None:
    meta = target / games.MANIFEST_DIR
    meta.mkdir(parents=True)
    (meta / "manifest.json").write_text(json.dumps({"files": files, "backups": backups, "dirs": [], **extra}))


def test_a_file_that_fails_to_come_out_is_kept_and_the_backups_still_return(tmp_path):
    (tmp_path / "bad.ini").write_text("changed")
    (tmp_path / "panel.dll").write_text("panel")
    _manifest(tmp_path, {"bad.ini": "0" * 64, "panel.dll": None}, ["dxgi.dll", "bad.ini"], configuration={"bad.ini": {}})
    saved = tmp_path / games.MANIFEST_DIR / "backup" / "dxgi.dll"
    saved.parent.mkdir(parents=True)
    saved.write_text("game dxgi")
    with mock.patch.object(auto_recipes, "restore_configuration", side_effect=auto_recipes.RecipeError("bad_ini")):
        kept = UpscalerService._remove_files(tmp_path)
    assert kept == ["bad.ini"]
    assert not (tmp_path / "panel.dll").exists()
    assert (tmp_path / "dxgi.dll").read_text() == "game dxgi"
    assert (tmp_path / games.MANIFEST_DIR / "manifest.json").exists()


def _luma_install(target: Path, preexisting: list, dirs: list, backups: list | None = None) -> None:
    (target / "Luma" / "Game").mkdir(parents=True, exist_ok=True)
    (target / "Luma" / "Game" / "a.hlsl").write_text("panel")
    (target / "ReShade64.dll").write_text("panel")
    (target / "ReShade.ini").write_text("[Luma]\nSRUserType=2\nEnableHDR=1\n")
    _manifest(target, {"ReShade64.dll": None, "ReShade.ini": "0" * 64, "Luma/Game/a.hlsl": None}, backups or [], dirs=dirs,
              configuration={"ReShade.ini": {"Luma.SRUserType": "2"}}, preexisting=preexisting)


def test_what_reshade_and_luma_wrote_goes_when_the_game_had_none_of_it(tmp_path):
    _luma_install(tmp_path, [], ["Luma", "Luma/Game"])
    (tmp_path / "ReShade.log").write_text("log")
    (tmp_path / "Luma" / "Global").mkdir()
    (tmp_path / "Luma" / "Global" / "x.cso").write_text("cache")
    (tmp_path / "Luma" / "Game" / "y.cso").write_text("cache")
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert list(tmp_path.iterdir()) == []


def test_reshade_files_the_game_already_had_stay(tmp_path):
    _luma_install(tmp_path, ["ReShade.log"], ["Luma/Game"], ["ReShade.ini"])
    (tmp_path / "ReShade.log").write_text("mine")
    (tmp_path / "Luma" / "Global").mkdir()
    (tmp_path / "Luma" / "Global" / "mine.cso").write_text("cache")
    (tmp_path / "Luma" / "Game" / "y.cso").write_text("cache")
    saved = tmp_path / games.MANIFEST_DIR / "backup" / "ReShade.ini"
    saved.parent.mkdir(parents=True)
    saved.write_text("[Luma]\nSRUserType=0\n")
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert (tmp_path / "ReShade.log").read_text() == "mine"
    assert (tmp_path / "Luma" / "Global" / "mine.cso").exists()
    assert not (tmp_path / "Luma" / "Game").exists()
    assert (tmp_path / "ReShade.ini").read_text() == "[Luma]\nSRUserType=0\nEnableHDR=1\n"


def test_panels_binaries_the_game_copied_into_storage_go_and_the_games_own_stay(tmp_path):
    import hashlib
    (tmp_path / "dxgi.dll").write_text("optiscaler")
    storage = tmp_path / "_storage_"
    storage.mkdir()
    (storage / "dxgi.dll").write_text("optiscaler")
    (storage / "steam_api64.dll").write_text("game")
    _manifest(tmp_path, {"dxgi.dll": hashlib.sha256(b"optiscaler").hexdigest()}, [])
    assert UpscalerService._remove_files(tmp_path) == []
    assert not (storage / "dxgi.dll").exists()
    assert (storage / "steam_api64.dll").read_text() == "game"


def test_a_storage_copy_of_the_games_own_dll_stays(tmp_path):
    import hashlib
    (tmp_path / "dxgi.dll").write_text("optiscaler")
    storage = tmp_path / "_storage_"
    storage.mkdir()
    (storage / "dxgi.dll").write_text("game dxgi")
    _manifest(tmp_path, {"dxgi.dll": hashlib.sha256(b"optiscaler").hexdigest()}, [])
    assert UpscalerService._remove_files(tmp_path) == []
    assert (storage / "dxgi.dll").read_text() == "game dxgi"


def test_a_reinstall_keeps_what_luma_wrote_and_only_releases_panels_keys(tmp_path):
    _luma_install(tmp_path, [], ["Luma", "Luma/Game"])
    (tmp_path / "ReShade.log").write_text("log")
    (tmp_path / "Luma" / "Game" / "y.cso").write_text("cache")
    assert UpscalerService._remove_files(tmp_path) == []
    assert (tmp_path / "ReShade.ini").read_text() == "[Luma]\nEnableHDR=1\n"
    assert (tmp_path / "Luma" / "Game" / "y.cso").exists()


def _mod_folder_install(target: Path, dirs: list) -> None:
    (target / "ERSS2").mkdir(exist_ok=True)
    (target / "ERSS2" / "ERSS2Loader.dll").write_text("mod")
    _manifest(target, {"ERSS2/ERSS2Loader.dll": None}, [], dirs=dirs)
    for log in ("ERSS-FG.log", "sl.log", "imgui_ERSS-FG.ini"):
        (target / "ERSS2" / log).write_text("runtime")


def test_a_folder_the_install_created_for_a_mod_goes_with_what_the_mod_wrote_on_a_final_removal(tmp_path):
    _mod_folder_install(tmp_path, ["ERSS2"])
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert list(tmp_path.iterdir()) == []


def test_a_file_the_user_put_in_a_folder_the_install_created_survives_with_its_folder(tmp_path):
    _mod_folder_install(tmp_path, ["ERSS2"])
    (tmp_path / "ERSS2" / "my-preset.toml").write_text("mine")
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert sorted(path.name for path in (tmp_path / "ERSS2").iterdir()) == ["my-preset.toml"]


def _escape(tmp_path: Path, entry: str) -> tuple[Path, Path]:
    game = tmp_path / "game"
    game.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.log").write_text("not panel's")
    _manifest(game, {}, [], dirs=[entry])
    return game, outside


def test_a_manifest_folder_outside_the_game_is_never_touched(tmp_path):
    for entry in (str(tmp_path / "outside"), "../outside", "ERSS2/../../outside"):
        game, outside = _escape(tmp_path, entry)
        manifest = json.loads((game / games.MANIFEST_DIR / "manifest.json").read_text())
        assert _carry_of(game, manifest) == {}
        assert UpscalerService._remove_files(game, final=True) == []
        assert (outside / "x.log").exists()
        shutil.rmtree(game)
        shutil.rmtree(outside)


def test_a_manifest_folder_behind_a_link_is_never_touched(tmp_path):
    game, outside = _escape(tmp_path, "link/inner")
    (outside / "inner").mkdir()
    (outside / "inner" / "x.log").write_text("not panel's")
    try:
        (game / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need privileges here")
    manifest = json.loads((game / games.MANIFEST_DIR / "manifest.json").read_text())
    assert _carry_of(game, manifest) == {}
    assert UpscalerService._remove_files(game, final=True) == []
    assert (outside / "inner" / "x.log").exists()


def test_a_reinstall_keeps_what_the_mod_wrote_and_the_folder_is_carried(tmp_path):
    _mod_folder_install(tmp_path, ["ERSS2"])
    manifest = json.loads((tmp_path / games.MANIFEST_DIR / "manifest.json").read_text())
    assert UpscalerService._remove_files(tmp_path) == []
    assert (tmp_path / "ERSS2" / "sl.log").exists()
    assert not (tmp_path / "ERSS2" / "ERSS2Loader.dll").exists()
    assert _carry_of(tmp_path, manifest)["dirs"] == ["ERSS2"]


def test_a_folder_the_game_already_had_is_never_wiped(tmp_path):
    _mod_folder_install(tmp_path, [])
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert (tmp_path / "ERSS2" / "sl.log").exists()
    assert not (tmp_path / "ERSS2" / "ERSS2Loader.dll").exists()


def _owner(removal):
    owner = UpscalerService.__new__(UpscalerService)
    owner._remove = removal
    return owner


def test_settings_stay_changed_while_the_files_are_still_installed(tmp_path):
    _manifest(tmp_path, {"x.dll": None}, [])
    install = {"target": str(tmp_path), "game_config": [{"state": "set"}]}
    with mock.patch.object(game_config, "restore") as restore:
        _owner(lambda target: ["x.dll"])._drop(install, tmp_path)
    restore.assert_not_called()


def test_settings_go_back_once_the_files_are_out(tmp_path):
    install = {"target": str(tmp_path), "game_config": [{"state": "set"}]}
    with mock.patch.object(game_config, "restore") as restore:
        _owner(lambda target: [])._drop(install, tmp_path)
    restore.assert_called_once_with(install["game_config"])


def _service() -> UpscalerService:
    service = UpscalerService.__new__(UpscalerService)
    service.state = {"games": {}}
    service.scaler_transitions = mock.MagicMock()
    service._managed_configuration = lambda target: {}
    return service


def _install_luma(service: UpscalerService, tmp_path: Path, target: Path) -> None:
    staging = tmp_path / "staging"
    staging.mkdir(exist_ok=True)
    existing = (target / "ReShade.ini").read_text() if (target / "ReShade.ini").exists() else ""
    (staging / "ReShade64.dll").write_text("panel")
    (staging / "ReShade.ini").write_text(ini.apply(existing, {"Luma.SRUserType": "2"}))
    (staging / "a.hlsl").write_text("panel")
    sources = {"ReShade64.dll": staging / "ReShade64.dll", "ReShade.ini": staging / "ReShade.ini", "Luma/Game/a.hlsl": staging / "a.hlsl"}
    with mock.patch.object(ownership, "own_like"):
        service._apply_files(target, sources, "ini", {"ReShade.ini": {"Luma.SRUserType": "2"}})


def _snapshot(target: Path) -> dict:
    return {path.relative_to(target).as_posix(): (path.read_text() if path.is_file() else None) for path in sorted(target.rglob("*"))}


def test_panels_reshade_ini_and_luma_folders_still_go_on_the_final_uninstall_after_a_reinstall(tmp_path):
    service = _service()
    target = tmp_path / "game"
    target.mkdir()
    (target / "game.exe").write_text("exe")
    before = _snapshot(target)
    _install_luma(service, tmp_path, target)
    (target / "ReShade.ini").write_text("[Luma]\nSRUserType=2\nEnableHDR=1\n")
    (target / "Luma" / "Game" / "y.cso").write_text("cache")
    assert service._remove(target) == []
    assert (target / "Luma" / "Game" / "y.cso").exists()
    _install_luma(service, tmp_path, target)
    manifest = json.loads((target / games.MANIFEST_DIR / "manifest.json").read_text())
    assert "ReShade.ini" not in manifest["backups"] and "Luma" in manifest["dirs"]
    (target / "ReShade.ini").write_text("[Luma]\nSRUserType=2\nEnableHDR=0\n")
    assert service._remove(target) == []
    _install_luma(service, tmp_path, target)
    assert service._remove(target, final=True) == []
    assert _snapshot(target) == before
    assert not service.state["carry"]


def test_a_reshade_ini_the_user_had_before_the_first_install_is_never_deleted(tmp_path):
    service = _service()
    target = tmp_path / "game"
    target.mkdir()
    (target / "ReShade.ini").write_text("[Luma]\nEnableHDR=1\n")
    _install_luma(service, tmp_path, target)
    assert service._remove(target) == []
    _install_luma(service, tmp_path, target)
    assert "ReShade.ini" in json.loads((target / games.MANIFEST_DIR / "manifest.json").read_text())["backups"]
    assert service._remove(target, final=True) == []
    assert (target / "ReShade.ini").read_text() == "[Luma]\nEnableHDR=1\n"
    assert not (target / "Luma").exists()
