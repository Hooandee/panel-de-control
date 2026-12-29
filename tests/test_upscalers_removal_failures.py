"""A removal that hit an I/O error never loses the game's originals; carried files and HelixSR undo stay honest."""

import ast
import json
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

for _name in ("pwd", "fcntl"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from upscalers import game_config, games, helixsr, ini, ownership, recipes, user_mods  # noqa: E402
from upscalers.service import UpscalerError, UpscalerService  # noqa: E402


def _manifest(target: Path, files: dict, backups: list, **extra) -> None:
    meta = target / games.MANIFEST_DIR
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "manifest.json").write_text(json.dumps({"files": files, "backups": backups, "dirs": [], **extra}))


def _service() -> UpscalerService:
    service = UpscalerService.__new__(UpscalerService)
    service.state = {"games": {}}
    service.logger = None
    service.scaler_transitions = mock.MagicMock()
    service._managed_configuration = lambda target: {}
    return service


def _owner(removal) -> UpscalerService:
    owner = UpscalerService.__new__(UpscalerService)
    owner._remove = removal
    return owner


def _backup_install(target: Path) -> Path:
    (target / "dxgi.dll").write_text("panel")
    _manifest(target, {"dxgi.dll": None}, ["dxgi.dll"])
    saved = target / games.MANIFEST_DIR / "backup" / "dxgi.dll"
    saved.parent.mkdir(parents=True)
    saved.write_text("game dxgi")
    return saved


def _failing_unlink(name: str):
    real = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.name == name:
            raise PermissionError("locked")
        return real(self, *args, **kwargs)

    return unlink


def test_settings_go_back_even_when_a_file_was_kept(tmp_path):
    install = {"target": str(tmp_path), "game_config": [{"state": "set"}]}
    with mock.patch.object(game_config, "restore") as restore:
        assert _owner(lambda *_, **__: ["x.dll"])._drop(install, tmp_path) == ["x.dll"]
    restore.assert_called_once_with(install["game_config"])


def test_a_refused_removal_leaves_the_settings_changed(tmp_path):
    install = {"target": str(tmp_path), "game_config": [{"state": "set"}]}

    def refuse(*_, **__):
        raise UpscalerError("recipe_files_invalid")

    with mock.patch.object(game_config, "restore") as restore, pytest.raises(UpscalerError):
        _owner(refuse)._drop(install, tmp_path)
    restore.assert_not_called()


def test_a_file_that_failed_with_an_error_is_recorded_apart_from_one_the_game_changed(tmp_path):
    (tmp_path / "changed.ini").write_text("game's")
    saved = _backup_install(tmp_path)
    path = tmp_path / games.MANIFEST_DIR / "manifest.json"
    data = json.loads(path.read_text())
    data["files"]["changed.ini"] = "0" * 64
    path.write_text(json.dumps(data))
    with mock.patch.object(Path, "unlink", _failing_unlink("dxgi.dll")):
        kept = UpscalerService._remove_files(tmp_path)
    assert sorted(kept) == ["changed.ini", "dxgi.dll"]
    assert json.loads(path.read_text())["failed"] == ["dxgi.dll"]
    assert saved.exists()


def test_a_reinstall_over_a_removal_that_failed_keeps_the_backup_and_refuses(tmp_path):
    saved = _backup_install(tmp_path)
    service = _service()
    with mock.patch.object(Path, "unlink", _failing_unlink("dxgi.dll")):
        assert service._remove(tmp_path) == ["dxgi.dll"]
        with pytest.raises(UpscalerError) as error:
            service._recover_orphan(tmp_path)
    assert error.value.code == "dll_conflict"
    assert saved.read_text() == "game dxgi"
    assert (tmp_path / "dxgi.dll").read_text() == "panel"


def test_a_removal_that_only_kept_what_the_game_changed_is_still_cleared_on_reinstall(tmp_path):
    (tmp_path / "changed.ini").write_text("game's")
    _manifest(tmp_path, {"changed.ini": "0" * 64}, [])
    service = _service()
    assert service._remove(tmp_path) == ["changed.ini"]
    service._recover_orphan(tmp_path)
    assert not (tmp_path / games.MANIFEST_DIR).exists()
    assert (tmp_path / "changed.ini").read_text() == "game's"


def test_an_unrestorable_backup_keeps_the_folder_when_clearing_an_interrupted_install(tmp_path):
    meta = tmp_path / games.MANIFEST_DIR
    (meta / "backup").mkdir(parents=True)
    (meta / "backup" / "dxgi.dll").write_text("game dxgi")
    with mock.patch("upscalers.service.os.replace", side_effect=OSError("busy")), pytest.raises(UpscalerError) as error:
        _service()._recover_orphan(tmp_path)
    assert error.value.code == "dll_conflict"
    assert (meta / "backup" / "dxgi.dll").exists()


def test_a_missing_or_broken_shared_json_leaves_the_module_importable():
    assert user_mods._shared("does-not-exist.json") == {}
    with mock.patch.object(Path, "read_text", return_value="{broken"):
        assert user_mods._shared("user_mods.json") == {}
    with mock.patch.object(Path, "read_text", return_value="[1]"):
        assert user_mods._shared("user_mods.json") == {}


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


@pytest.mark.parametrize("carry", [{"files": ["ReShade.ini"], "hashes": {"ReShade.ini": "0" * 64}, "dirs": []},
                                   {"files": ["ReShade.ini"], "dirs": []}])
def test_a_stale_carry_never_deletes_a_reshade_ini_the_user_made(tmp_path, carry):
    service = _service()
    target = tmp_path / "game"
    target.mkdir()
    (target / "ReShade.ini").write_text("[Luma]\nmine=1\n")
    service.state["carry"] = {str(target): carry}
    _install_luma(service, tmp_path, target)
    assert "ReShade.ini" in json.loads((target / games.MANIFEST_DIR / "manifest.json").read_text())["backups"]
    assert service._remove(target, final=True) == []
    assert (target / "ReShade.ini").read_text() == "[Luma]\nmine=1\n"


def test_dropping_another_engine_forgets_the_carry(tmp_path):
    owner = _owner(lambda *_, **__: [])
    owner.state = {"carry": {str(tmp_path): {"files": ["ReShade.ini"]}}}
    owner._drop({"target": str(tmp_path), "engine": "proton"}, tmp_path)
    assert owner.state["carry"] == {}


def test_a_failed_helix_undo_is_logged(tmp_path):
    service = _service()
    service.logger = mock.MagicMock()
    service._helix = mock.MagicMock(side_effect=UpscalerError("helixsr_failed"))
    with mock.patch.object(helixsr, "restore_by_hand", return_value=False) as restore:
        service._undo_helix(tmp_path, tmp_path)
    restore.assert_called_once_with(tmp_path)
    assert "no backup" in service.logger.warning.call_args[0][0]


def test_luma_caches_go_on_the_final_removal_of_an_install_without_a_preexisting_record(tmp_path):
    (tmp_path / "Luma" / "Game").mkdir(parents=True)
    (tmp_path / "Luma" / "Game" / "a.hlsl").write_text("panel")
    (tmp_path / "Luma" / "Game" / "y.cso").write_text("cache")
    (tmp_path / "ReShade64.dll").write_text("panel")
    _manifest(tmp_path, {"ReShade64.dll": None, "Luma/Game/a.hlsl": None}, [], dirs=["Luma", "Luma/Game"])
    assert UpscalerService._remove_files(tmp_path, final=True) == []
    assert list(tmp_path.iterdir()) == []


def test_service_only_asks_for_recipes_of_the_engines_recipe_for_understands():
    source = (Path(__file__).resolve().parents[1] / "py_modules" / "upscalers" / "service.py").read_text(encoding="utf-8")
    calls = [node for node in ast.walk(ast.parse(source))
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "recipe_for"]
    assert calls
    for call in calls:
        for keyword in call.keywords:
            if keyword.arg == "engine":
                assert isinstance(keyword.value, ast.Constant) and keyword.value.value in ("optiscaler", "dll")
    assert recipes.recipe_for.__kwdefaults__["engine"] == "optiscaler"
