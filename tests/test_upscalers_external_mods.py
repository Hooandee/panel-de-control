import json
import errno
import os
import shutil
from pathlib import Path

import pytest

from test_upscalers import APPID, _service, _write, fake_catalog as fake_catalog, proc as proc, steam as steam
from upscalers import external_mods, games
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


def _put_back(service, copy=None):
    return service.restore_external_mod(APPID, copy or service._game_state(APPID)["external_backups"][-1].get("copy"))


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
    assert [(saved["id"], saved["name"]) for saved in detail["saved"]] == [("luma", "Luma")] and "luma" not in _found(service)

    restarted = _service(steam, fake_catalog, proc)
    _put_back(restarted)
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


def test_nothing_moves_while_another_job_is_changing_games(steam, fake_catalog, proc, modded):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    copy, before = service.game(APPID)["external_mods"]["saved"][0]["copy"], _tree(modded)
    service._eclipse_busy = True
    for change in (lambda: service.remove_external_mod(APPID, "reshade"), lambda: service.restore_external_mod(APPID, copy)):
        with pytest.raises(UpscalerError, match="busy"):
            change()
    assert _tree(modded) == before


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
    now = _tree(modded)
    with pytest.raises(UpscalerError, match="external_conflict"):
        _put_back(service)
    assert _tree(modded) == now
    assert service.game(APPID)["external_mods"]["saved"]


def test_every_copy_of_a_mod_removed_twice_can_be_put_back(steam, fake_catalog, proc, modded):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    _write(modded / "Luma-Witcher.addon", b'MZ...Luma for "Witcher" is developed by someone, again')
    service.remove_external_mod(APPID, "luma")
    newest, oldest = service.game(APPID)["external_mods"]["saved"]
    assert newest["at"] >= oldest["at"]
    _put_back(service, oldest["copy"])
    assert _tree(modded) == before
    assert [saved["copy"] for saved in service.game(APPID)["external_mods"]["saved"]] == [newest["copy"]]


def test_a_mod_can_be_put_back_on_a_disk_without_hard_links(steam, fake_catalog, proc, modded, monkeypatch):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)

    def refuse(*_args, **_kwargs):
        raise PermissionError(errno.EPERM, "no hard links here")

    monkeypatch.setattr(external_mods.safe_move.os, "link", refuse)
    service.remove_external_mod(APPID, "luma")
    _put_back(service)
    assert _tree(modded) == before


def test_a_linked_folder_is_not_followed(steam, fake_catalog, proc, modded, tmp_path):
    outside = tmp_path / "outside"
    _write(outside / "Global/Luma_Copy_PS.hlsl", "mine")
    shutil.rmtree(modded / "Luma")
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


@pytest.mark.parametrize("name", [*games.PROXY_NAMES, "OptiScaler.asi"])
def test_another_optiscaler_goes_under_any_of_its_names(steam, fake_catalog, proc, modded, monkeypatch, name):
    monkeypatch.setattr(external_mods.pe, "version_strings", lambda path: {})
    _write(modded / name, b"MZ...OptiScaler build...")
    _write(modded / "OptiScaler.ini", "[FSR]\n")
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "optiscaler")
    assert not (modded / name).exists() and not (modded / "OptiScaler.ini").exists()


@pytest.mark.parametrize("folder", ["D3D12_Optiscaler", "D3D12_OptiScaler"])
def test_another_optiscaler_goes_and_comes_back_with_its_folders(steam, fake_catalog, proc, modded, folder):
    _write(modded / "winmm.dll", b"MZ...OptiScaler build...")
    _write(modded / "OptiScaler.ini", "[FSR]\n")
    _write(modded / folder / "D3D12Core.dll", b"MZ agility")
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "optiscaler")
    assert not (modded / folder).exists() and not (modded / "winmm.dll").exists()
    _put_back(service)
    assert _tree(modded) == before


def test_a_failed_removal_leaves_no_trace(steam, fake_catalog, proc, modded, monkeypatch):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    real, calls = external_mods.safe_move.move_entry, []

    def fail_second(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise OSError(errno.EIO, "disk")
        return real(*args, **kwargs)

    monkeypatch.setattr(external_mods.safe_move, "move_entry", fail_second)
    with pytest.raises(UpscalerError, match="external_failed"):
        service.remove_external_mod(APPID, "luma")
    assert _tree(modded) == before
    assert not service._game_state(APPID)["external_backups"]
    assert not list((service.state_path.parent / "external-mods").rglob("luma-*"))


def test_putting_back_is_all_or_none(steam, fake_catalog, proc, modded, monkeypatch):
    service, original = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    removed, real, calls = _tree(modded), external_mods.safe_move.move_entry, []

    def fail_second(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise OSError(errno.ENOSPC, "disk full")
        return real(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(external_mods.safe_move, "move_entry", fail_second)
        with pytest.raises(UpscalerError, match="external_failed"):
            _put_back(service)
    assert _tree(modded) == removed
    _put_back(service)
    assert _tree(modded) == original


def test_a_file_that_appears_while_putting_back_undoes_the_rest(steam, fake_catalog, proc, modded, monkeypatch):
    service, original = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    removed, copy, real, late = _tree(modded), _tree(_copy_of(service)), external_mods.safe_move.move_entry, []

    def appear(source, source_root, target, *args, **kwargs):
        late.append(target)
        if len(late) == 2:
            _write(target, "newer")
        real(source, source_root, target, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(external_mods.safe_move, "move_entry", appear)
        with pytest.raises(UpscalerError, match="external_conflict"):
            _put_back(service)
    newer = late[1]
    assert newer.read_text() == "newer"
    assert _tree(_copy_of(service)) == copy
    newer.unlink()
    external_mods.safe_move.prune(newer.parent, modded)
    assert _tree(modded) == removed
    _put_back(service)
    assert _tree(modded) == original


@pytest.mark.parametrize("name, there", [("dxgi.dll", "DXGI.DLL"), ("shaders/Fx/a.fx", "shaders/FX")])
def test_putting_back_sees_a_newer_file_with_other_capitals(tmp_path, monkeypatch, name, there):
    state, game = tmp_path / "state", tmp_path / "game"
    backup, folder = state / external_mods.COPIES / "1" / "reshade-1", (game / there).parent
    _write(backup / name, b"MZ reshade")
    folder.mkdir(parents=True)
    listdir = os.listdir  # the disk running the test may not tell capitals apart
    monkeypatch.setattr(external_mods.os, "listdir", lambda path=".": [Path(there).name] if path == folder else listdir(path))
    assert external_mods.put_back(backup, state, game, tmp_path, [name.split("/")[0]]) == [name]
    assert (backup / name).exists() and not (game / name).exists()


def test_a_return_cut_between_two_folders_that_differ_in_case_can_be_finished(tmp_path):
    (tmp_path / "case").touch()
    if (tmp_path / "CASE").exists():
        pytest.skip("this disk does not tell capitals apart")
    state, game = tmp_path / "state", tmp_path / "game"
    backup = state / external_mods.COPIES / "1" / "reshade-1"
    _write(game / "Luma" / "a.hlsl", b"1")
    _write(backup / "luma" / "b.hlsl", b"2")
    assert external_mods.put_back(backup, state, game, tmp_path, ["Luma", "luma"]) == []
    assert (game / "luma" / "b.hlsl").exists() and (game / "Luma" / "a.hlsl").exists()


def test_folders_that_differ_only_in_case_go_together(tmp_path, monkeypatch):
    _write(tmp_path / "OptiScaler.ini", "[FSR]\n")
    (tmp_path / "D3D12_OptiScaler").mkdir()
    both = [tmp_path / "D3D12_OptiScaler", tmp_path / "D3D12_Optiscaler"]
    monkeypatch.setattr(type(tmp_path), "iterdir", lambda folder: iter([tmp_path / "OptiScaler.ini", *both]))
    [mod] = external_mods.scan(tmp_path, set())
    assert {path.name for path in both} <= set(mod["items"])


def test_running_game_is_refused(steam, fake_catalog, proc, modded, monkeypatch):
    from upscalers import games
    monkeypatch.setattr(games, "running_under", lambda *args: True)
    service = _service(steam, fake_catalog, proc)
    with pytest.raises(UpscalerError, match="running"):
        service.remove_external_mod(APPID, "luma")


def _copy_of(service, mod_id="luma"):
    return next((service.state_path.parent / "external-mods" / APPID).glob(f"{mod_id}-*"))


def _after_the_move(monkeypatch, action):
    real = external_mods.move

    def moved(*args, **kwargs):
        result = real(*args, **kwargs)
        action()
        return result

    monkeypatch.setattr(external_mods, "move", moved)


@pytest.mark.parametrize("swapped", ["copy", "parent"])
@pytest.mark.parametrize("moment", ["before", "after_move"])
def test_a_copy_swapped_for_a_link_never_reaches_another_folder(steam, fake_catalog, proc, modded, tmp_path, monkeypatch, swapped, moment):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    copy = _copy_of(service)
    link = copy if swapped == "copy" else copy.parent
    outside = tmp_path / "outside"
    witness = _write((outside if swapped == "copy" else outside / copy.name) / "Luma/witness.txt", "mine")

    def swap():
        link.rename(tmp_path / "moved-away")
        link.symlink_to(outside)

    if moment == "before":
        swap()
        with pytest.raises(UpscalerError, match="external_(failed|missing)"):
            _put_back(service)
        assert not (modded / "Luma").exists()
    else:
        _after_the_move(monkeypatch, swap)
        _put_back(service)
    assert witness.read_text() == "mine"


@pytest.mark.parametrize("name", ["../../user-mods/1", "..", "", "/etc", "luma-1/../../../user-mods/1", None])
def test_a_copy_outside_its_folder_is_refused(steam, fake_catalog, proc, modded, name):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    other = _write(service.state_path.parent / "user-mods/1/Luma/other.txt", "keep")
    record = service._game_state(APPID)["external_backups"][0]
    record.update(copy=name, dir=str(other.parents[1]))
    before = _tree(service.state_path.parent), _tree(modded)
    with pytest.raises(UpscalerError, match="external_missing"):
        _put_back(service)
    assert (_tree(service.state_path.parent), _tree(modded)) == before


@pytest.mark.parametrize("backup", ["external-mods", "external-mods/../user-mods/1", "user-mods/1", "../outside"])
def test_nothing_is_set_aside_outside_the_copies_folder(tmp_path, backup):
    game, state = tmp_path / "game", tmp_path / "state"
    _write(game / "Luma/a.hlsl")
    state.mkdir()
    with pytest.raises(external_mods.ModsError):
        external_mods.set_aside(game, game, state / backup, state, ["Luma"])
    assert (game / "Luma/a.hlsl").is_file() and not any(state.iterdir())


def test_a_file_that_appears_in_the_copy_is_kept(steam, fake_catalog, proc, modded, monkeypatch):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    copy = _copy_of(service)
    _after_the_move(monkeypatch, lambda: _write(copy / "extra.txt", "late"))
    _put_back(service)
    assert (copy / "extra.txt").read_text() == "late" and _tree(modded) == before


def test_a_round_trip_leaves_no_empty_copy_behind(steam, fake_catalog, proc, modded):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    copy = _copy_of(service)
    _put_back(service)
    assert not copy.exists() and _tree(modded) == before


def test_a_lost_copy_is_not_reported_as_put_back(steam, fake_catalog, proc, modded):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    shutil.rmtree(_copy_of(service))
    with pytest.raises(UpscalerError, match="external_missing"):
        _put_back(service)


@pytest.mark.parametrize("cut_at", [1, 2, 3])
@pytest.mark.parametrize("returning", [False, True])
def test_a_move_cut_between_both_names_can_still_be_finished(steam, fake_catalog, proc, modded, monkeypatch, returning, cut_at):
    class PowerCut(BaseException):
        pass

    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    if returning:
        service.remove_external_mod(APPID, "luma")
    real, calls = external_mods.safe_move.os.unlink, []

    def unlink(name, *args, **kwargs):
        calls.append(name)
        if len(calls) == cut_at:
            raise PowerCut
        return real(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(external_mods.safe_move.os, "unlink", unlink)
        with pytest.raises(PowerCut):
            _put_back(service) if returning else service.remove_external_mod(APPID, "luma")

    restarted = _service(steam, fake_catalog, proc)
    for saved in restarted.game(APPID)["external_mods"]["saved"]:
        _put_back(restarted, saved["copy"])
    assert _tree(modded) == before
    assert restarted.game(APPID)["external_mods"]["saved"] == []


def test_a_copy_whose_record_was_lost_can_be_put_back(steam, fake_catalog, proc, modded):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    service._game_state(APPID).pop("external_backups")
    [saved] = service.game(APPID)["external_mods"]["saved"]
    _put_back(service, saved["copy"])
    assert _tree(modded) == before
    assert service.game(APPID)["external_mods"]["saved"] == []


def test_removal_is_not_offered_in_a_game_folder_that_is_a_link(steam, fake_catalog, proc, modded, tmp_path):
    _, game = steam
    game.rename(tmp_path / "moved")
    game.symlink_to(tmp_path / "moved")
    assert not any(_found(_service(steam, fake_catalog, proc)).values())


@pytest.mark.parametrize("leftover", [".lsfg-move-1", "Luma/.lsfg-move-1"])
def test_a_copy_cut_short_is_neither_offered_nor_put_in_the_game(steam, fake_catalog, proc, modded, leftover):
    service, before = _service(steam, fake_catalog, proc), _tree(modded)
    service.remove_external_mod(APPID, "luma")
    copy = _copy_of(service)
    _write(copy / leftover, "half")
    _put_back(service)
    assert _tree(modded) == before
    assert service.game(APPID)["external_mods"]["saved"] == []


def test_a_saved_mod_waits_while_the_game_folder_is_a_link(steam, fake_catalog, proc, modded, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.remove_external_mod(APPID, "luma")
    game = steam[1]
    game.rename(tmp_path / "moved")
    assert not game.exists()
    game.symlink_to(tmp_path / "moved")
    assert [saved["restorable"] for saved in service.game(APPID)["external_mods"]["saved"]] == [False]


def test_a_mod_left_between_two_folders_is_reported(tmp_path, monkeypatch):
    state, game = tmp_path / "state", tmp_path / "game"
    copy = state / external_mods.COPIES / APPID / "reshade-1"
    names = ["ReShade.ini", "ReShadePreset.ini"]
    game.mkdir()
    for name in names:
        _write(copy / name, b"old")
    move_entry = external_mods.safe_move.move_entry

    def interrupted(source, *args, **kwargs):
        if source.name == names[1]:
            (game / source.name).write_bytes(b"new")
        if source.parent == game:
            raise OSError(errno.ENOSPC, "No space left on device")
        move_entry(source, *args, **kwargs)

    monkeypatch.setattr(external_mods.safe_move, "move_entry", interrupted)
    with pytest.raises(external_mods.ModsError, match="half_moved"):
        external_mods.put_back(copy, state, game, game, names)


def test_a_mod_left_half_moved_is_said_and_can_be_finished(steam, fake_catalog, proc, modded, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    before = _tree(modded)
    service.remove_external_mod(APPID, "luma")
    move_entry, moves = external_mods.safe_move.move_entry, []

    def disk_full(*args, **kwargs):
        moves.append(args[0])
        if len(moves) > 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        move_entry(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(external_mods.safe_move, "move_entry", disk_full)
        with pytest.raises(UpscalerError, match="external_half_moved"):
            _put_back(service)
    _put_back(service)
    assert _tree(modded) == before
