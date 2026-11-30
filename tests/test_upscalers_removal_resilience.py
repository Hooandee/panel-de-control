"""A removal that fails on one file still puts the game's originals back, and the game's settings follow the files."""

import json
import sys
import types
from pathlib import Path
from unittest import mock

for _name in ("pwd", "fcntl"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from upscalers import auto_recipes, game_config, games  # noqa: E402
from upscalers.service import UpscalerService  # noqa: E402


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
