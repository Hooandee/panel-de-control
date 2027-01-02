import io
import json
import os
import zipfile
from pathlib import Path

import pytest

from upscalers import assets, eclipse, games, user_mods


def direct_install(store, game, archive, monkeypatch):
    recipe = eclipse.CATALOG[game.appid]
    monkeypatch.setitem(recipe, "size", archive.stat().st_size)
    monkeypatch.setattr(eclipse.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(games, "find_installed", lambda home, appid: game)
    monkeypatch.setattr(assets.urllib.request, "urlopen", lambda req, **kw: io.BytesIO(archive.read_bytes()))
    assert store.status(game)["direct"]
    store.change(game, "download", store.directory.parent)


def retry_removal(store, game, settings, monkeypatch):
    unlink = Path.unlink

    def interrupt(path, *args, **kwargs):
        if path == settings:
            raise OSError("interrupted removal")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with pytest.raises(OSError, match="interrupted removal"):
            store.disable(game)
    eclipse.Store(store.directory).disable(game)


def test_gta_iv_pairs_pinned_archives_and_restores_quality(tmp_path, monkeypatch):
    root = tmp_path / "game"
    target = root / "GTAIV"
    target.mkdir(parents=True)
    (target / "GTAIV.exe").write_bytes(b"steam")
    game = games.Installed("12210", "", root, 4, build_id="14009960")
    store = eclipse.Store(tmp_path / "state")
    mod = tmp_path / "mod.zip"
    fusion = tmp_path / "fusion.zip"
    with zipfile.ZipFile(mod, "w") as out:
        out.writestr(r"plugins\DLSS-IV.cfg", b"[UPSCALING]\r\nupscaler = -1\r\nquality = 1\r\n")
        out.writestr(r"plugins\DLSS-IV.asi", b"mod")
    with zipfile.ZipFile(fusion, "w") as out:
        out.writestr("plugins/GTAIV.EFLC.FusionFix.asi", b"fusion")
        out.writestr("dinput8.dll", b"loader")
        out.writestr("update/texture", b"texture")
    monkeypatch.setitem(eclipse.CATALOG[game.appid], "sha256", eclipse.sha256(mod))
    verify = eclipse._verified_asset
    monkeypatch.setattr(eclipse, "_verified_asset",
                        lambda directory, asset: fusion if asset.id == "fusionfix" else verify(directory, asset))
    other = target / "Plugins"
    other.mkdir()
    with pytest.raises(user_mods.ModError, match="conflict"):
        store.enable(game, mod)
    other.rmdir()
    direct_install(store, game, mod, monkeypatch)
    settings = target / "plugins/DLSS-IV.cfg"
    assert b"upscaler = 1\r\n" in settings.read_bytes()
    assert (target / "d3d9.cfg").read_text().splitlines() == ["[MAIN]", "API=1"]
    assert (target / "update/texture").read_bytes() == b"texture"
    settings.write_bytes(settings.read_bytes().replace(b"quality = 1", b"quality = 2"))
    (target / "DLSS-IV.log").write_text("running")
    assert store.status(game)["state"] == "active"
    (target / "d3d9.cfg").write_text("API=1\n# custom")
    retry_removal(store, game, target / "d3d9.cfg", monkeypatch)
    assert list(target.iterdir()) == [target / "GTAIV.exe"]
    store.enable(game, mod)
    assert b"quality = 2" in settings.read_bytes()
    (target / "dinput8.dll").write_bytes(b"other loader")
    (target / "DLSS-IV.prev.log").write_bytes(b"log")
    (target / "plugins/custom.asi").write_bytes(b"external")
    store.disable(game)
    assert (target / "plugins/custom.asi").read_bytes() == b"external"
    assert (target / "dinput8.dll").read_bytes() == b"other loader"
    assert not (target / "DLSS-IV.prev.log").exists()


def test_rogue_trader_requires_initialized_prefix_and_keeps_user_mod_settings(tmp_path, monkeypatch):
    root = tmp_path / "steamapps/common/Warhammer 40,000 Rogue Trader"
    root.mkdir(parents=True)
    (root / "WH40KRT.exe").write_bytes(b"steam")
    game = games.Installed("2186680", "", root, 4, build_id="27392449")
    store = eclipse.Store(tmp_path / "state")
    archive = tmp_path / "EnhancedGraphics.zip"
    with zipfile.ZipFile(archive, "w") as out:
        for member in ("Info.json", "EnhancedGraphics.dll", "EnhancedGraphics_Native.dll"):
            out.writestr("EnhancedGraphics/" + member, b"mod")
    monkeypatch.setitem(eclipse.CATALOG[game.appid], "sha256", eclipse.sha256(archive))
    dll = tmp_path / "nvngx_dlss.dll"
    dll.write_bytes(b"nvidia")
    monkeypatch.setattr(eclipse, "_rogue_dlss", lambda directory: dll)
    with pytest.raises(user_mods.ModError, match="layout"):
        store.enable(game, archive)
    manager = tmp_path / ("steamapps/compatdata/2186680/pfx/drive_c/users/steamuser/AppData/LocalLow/"
                          "Owlcat Games/Warhammer 40000 Rogue Trader/UnityModManager")
    manager.mkdir(parents=True)
    (manager / "UnityModManager.dll").write_bytes(b"game")
    mod = manager / "EnhancedGraphics"
    mod.mkdir()
    with pytest.raises(user_mods.ModError, match="conflict"):
        store.enable(game, archive)
    mod.rmdir()
    direct_install(store, game, archive, monkeypatch)
    assert (mod / "nvngx_dlss.dll").read_bytes() == (root / "nvngx.dll").read_bytes() == b"nvidia"
    assert (mod / "EnhancedGraphics.dll").read_bytes() == b"mod"
    (mod / "Settings.xml").write_bytes(b"balanced")
    (mod / "EnhancedGraphics.dll.8179.cache").write_bytes(b"mod")
    assert store.status(game)["state"] == "active"
    retry_removal(store, game, mod / "Settings.xml", monkeypatch)
    assert not mod.exists() and not (root / "nvngx.dll").exists()
    store.enable(game, archive)
    assert (mod / "Settings.xml").read_bytes() == b"balanced"
    moved = tmp_path / "sd/steamapps/common" / root.name
    moved.parent.mkdir(parents=True)
    root.rename(moved)
    store.disable(games.Installed("2186680", "", moved, 4, build_id=game.build_id))
    assert not (moved / "nvngx.dll").exists() and not mod.exists()
    moved.rename(root)
    store.enable(game, archive)
    (mod / "EnhancedGraphics.dll").write_bytes(b"user update")
    store.disable(game)
    assert (mod / "EnhancedGraphics.dll").read_bytes() == b"user update"


def test_dbsz_standalone_refuses_existing_proxy_and_preserves_user_files(tmp_path, monkeypatch):
    root = tmp_path / "game"
    target = root / "SparkingZERO/Binaries/Win64"
    target.mkdir(parents=True)
    (target / "SparkingZERO-Win64-Shipping.exe").write_bytes(b"steam")
    game = games.Installed("1790600", "", root, 4, build_id="26908194")
    store = eclipse.Store(tmp_path / "state")
    archive = tmp_path / "dbsz.zip"
    recipe = eclipse.CATALOG[game.appid]
    with zipfile.ZipFile(archive, "w") as out:
        for member in recipe["files"]:
            out.writestr(member, b"mod")
    with pytest.raises(user_mods.ModError, match="layout"):
        store.enable(game, archive)
    monkeypatch.setitem(recipe, "sha256", eclipse.sha256(archive))
    for name in ("DXGI.dll", "upSCALER", "winmm.dll"):
        other = target / name
        other.write_bytes(b"external")
        with pytest.raises(user_mods.ModError, match="conflict"):
            store.enable(game, archive)
        assert other.read_bytes() == b"external"
        other.unlink()
    store.enable(game, archive)
    assert (target / "dxgi.dll").read_bytes() == b"mod"
    assert (target / "Upscaler/amd_fidelityfx_upscaler_dx12.dll").read_bytes() == b"mod"
    settings = target / "Upscaler/Upscaler.ini"
    assert "Fsr4ForceInt8=1" in settings.read_text()
    settings.write_text("[Upscaler]\nEnableFrameGen=1\n")
    assert store.status(game)["state"] == "active"
    extra = settings.with_name("custom.ini")
    extra.write_bytes(b"personal")
    settings.with_name("Upscaler.log").write_text("runtime")
    retry_removal(store, game, settings, monkeypatch)
    assert not (target / "dxgi.dll").exists()
    assert list(extra.parent.iterdir()) == [extra]
    assert extra.read_bytes() == b"personal"
    extra.unlink()
    extra.parent.rmdir()
    store.enable(game, archive)
    assert "EnableFrameGen=1" in settings.read_text()
    # PDC-BYPA (#1954): the public build moved past the tested one and the option vanished.
    updated = games.Installed("1790600", "", root, 4, build_id="27320902")
    assert store.status(updated)["state"] == "changed"
    store.disable(updated)
    assert not settings.parent.exists()
    assert (store.status(updated)["state"], store.status(updated)["older"]) == ("off", True)
    store.enable(updated, archive)
    assert store.status(updated)["state"] == "active"
    assert "EnableFrameGen=1" in settings.read_text()
    store.disable(updated)
    assert not settings.parent.exists()


@pytest.mark.parametrize("appid,tested,current", [
    ("1790600", "26908194", "27320902"), ("2186680", "27392449", "27628873"), ("12210", "14009960", "14009961"),
])
def test_standalone_mod_survives_a_game_update_but_not_an_older_or_unknown_build(tmp_path, monkeypatch, appid, tested, current):
    monkeypatch.setitem(eclipse.CATALOG[appid], "build", int(tested))
    store = eclipse.Store(tmp_path / "state")

    def status(build):
        return store.status(games.Installed(appid, "", tmp_path / "game", 4, build_id=build))

    assert (status(tested)["state"], status(tested)["older"]) == ("off", False)
    assert (status(current)["state"], status(current)["older"]) == ("off", True)
    assert status(current)["direct"] == status(tested)["direct"]
    assert status(str(int(tested) - 1)) is None and status("") is None


@pytest.mark.parametrize("appid,files", [
    ("1091500", ["archive/pc/mod/optimization.archive", "engine/config/platform/pc/rendering.ini"]),
    ("3751260", ["Dawnwalker/Binaries/Win64/Dawnwalker.exe", "Dawnwalker/Content/Paks/Dawnwalker-Windows_0_p.pak"]),
])
@pytest.mark.parametrize("retry", [False, True])
def test_steam_edition_variant_roundtrip(tmp_path, monkeypatch, appid, files, retry):
    root = tmp_path / "game"
    cyberpunk = appid == "1091500"
    exe = root / ("bin/x64/Cyberpunk2077.exe" if cyberpunk else files[0])
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"steam")
    prefix = "v1/Cyberpunk 2077" if cyberpunk else "For Licence/Mod-Dyn-Res-On-60FPS/The Blood of Dawnwalker"
    archive = tmp_path / "mod.zip"
    with zipfile.ZipFile(archive, "w") as out:
        for path in files:
            out.writestr(f"{prefix}/{path}", b"selected")
            out.writestr(f"Other/{path}", b"wrong")
        if cyberpunk:
            out.writestr(f"{prefix}/bin/x64/Cyberpunk2077.exe", b"2.5 only")
    monkeypatch.setitem(eclipse.CATALOG[appid], "sha256", eclipse.sha256(archive))
    store = eclipse.Store(tmp_path / "state")
    game = games.Installed(appid, "", root, 4, build_id="27201887" if cyberpunk else "26580083")
    expected = None
    if retry:
        expected = user_mods.candidates([tmp_path])[0]["identity"]
        extract = eclipse.user_deps._extract

        def verify_snapshot(snapshot, *args, **kwargs):
            assert snapshot != archive
            assert list(store.directory.rglob("*.zip")) == [snapshot]
            return extract(snapshot, *args, **kwargs)

        monkeypatch.setattr(eclipse.user_deps, "_extract", verify_snapshot)
    store.enable(game, archive, expected=expected)
    assert all((root / path).read_bytes() == b"selected" for path in files)
    if cyberpunk:
        assert exe.read_bytes() == b"steam"
    store.disable(game)
    assert exe.read_bytes() == b"steam"
    assert list(p for p in root.rglob("*") if p.is_file()) == [exe]


@pytest.fixture
def setup_game(tmp_path):
    root = tmp_path / "game"
    exe = root / "Sandfall/Binaries/Win64/SandFall-Win64-Shipping.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"original")
    paks = root / "Sandfall/Content/Paks"
    paks.mkdir(parents=True)
    installed = games.Installed("1903340", "Expedition 33", root, 4, build_id="99999999")
    archive = tmp_path / "Eclipse.zip"
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr("Eclipse/" + exe.relative_to(root).as_posix(), b"modified")
        out.writestr("Eclipse/Sandfall/Content/Paks/Performance.pak", b"pak")
    return eclipse.Store(tmp_path / "state"), installed, exe, paks / "Performance.pak", archive


def test_retry_service_forwards_identity_and_rejects_missing_file(setup_game, monkeypatch):
    from upscalers.service import UpscalerError, UpscalerService

    store, game, exe, pak, archive = setup_game
    home = archive.parent
    service = UpscalerService(str(home), str(home / "service"), "rdna3")
    monkeypatch.setattr(service, "_find", lambda appid: game)
    monkeypatch.setattr(service, "eclipse", store)
    monkeypatch.setattr(eclipse.os, "geteuid", lambda: 1000)
    expected = user_mods.candidates([home])[0]["identity"]
    archive.write_bytes(b"changed")
    with pytest.raises(UpscalerError, match="mod_download_changed"):
        service.set_eclipse(game.appid, str(archive), expected)
    archive.unlink()
    with pytest.raises(UpscalerError, match="mod_download_changed"):
        service.set_eclipse(game.appid, str(archive), expected)
    assert exe.read_bytes() == b"original" and not pak.exists()


def test_retry_rejects_replaced_download_even_with_same_size_and_mtime(setup_game, monkeypatch, capsys):
    store, game, exe, pak, archive = setup_game
    expected = user_mods.candidates([archive.parent])[0]["identity"]
    replacement = archive.with_suffix(".new")
    replacement.write_bytes(archive.read_bytes())
    os.utime(replacement, ns=(archive.stat().st_atime_ns, archive.stat().st_mtime_ns))
    replacement.replace(archive)
    request = [str(store.directory), game.appid, str(game.root), game.build_id, True, str(archive), expected]
    monkeypatch.setattr(eclipse.sys, "stdin", io.StringIO(json.dumps(request)))
    monkeypatch.setattr(eclipse.os, "geteuid", lambda: 1000)
    eclipse.worker()
    assert capsys.readouterr().out.strip() == "download_changed"
    assert exe.read_bytes() == b"original" and not pak.exists()


@pytest.mark.parametrize("kind", ["directory", "symlink", "in_place"])
def test_retry_refuses_changed_source_before_listing(setup_game, monkeypatch, kind):
    store, game, exe, pak, archive = setup_game
    expected = user_mods.candidates([archive.parent])[0]["identity"]
    if kind == "in_place":
        original_open = Path.open

        def mutate_on_copy(path, *args, **kwargs):
            if path.name == archive.name and path != archive:
                with original_open(archive, "ab") as stream:
                    stream.write(b"changed")
            return original_open(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", mutate_on_copy)
    else:
        original = archive.rename(archive.with_suffix(".original"))
        if kind == "directory":
            archive.mkdir()
        else:
            archive.symlink_to(original)
    monkeypatch.setattr(eclipse, "_layout", lambda *_: pytest.fail("unexpected listing"))
    with pytest.raises(user_mods.ModError, match="download_changed"):
        store.enable(game, archive, expected=expected)
    assert exe.read_bytes() == b"original" and not pak.exists()
    assert not list(store.directory.iterdir())


def test_retry_lists_and_extracts_one_private_snapshot(setup_game, monkeypatch):
    store, game, exe, pak, archive = setup_game
    expected = user_mods.candidates([archive.parent])[0]["identity"]
    layout = eclipse._layout
    snapshots = []

    def replace_after_listing(root, snapshot, recipe):
        assert snapshot != archive and snapshot.parent.stat().st_mode & 0o077 == 0
        snapshots.append(snapshot)
        mapping = layout(root, snapshot, recipe)
        archive.write_bytes(b"replaced")
        return mapping

    monkeypatch.setattr(eclipse, "_layout", replace_after_listing)
    store.enable(game, archive, expected=expected)
    assert (exe.read_bytes(), pak.read_bytes()) == (b"modified", b"pak")
    assert len(snapshots) == 1 and not snapshots[0].exists()


def test_enable_on_newer_build_and_restore(setup_game):
    store, game, exe, pak, archive = setup_game
    assert store.status(game)["older"]
    assert store.status(game)["url"] == "https://www.nexusmods.com/clairobscurexpedition33/mods/498?tab=files&file_id=3856"
    store.enable(game, archive)
    assert store.status(game)["state"] == "active"
    assert (exe.read_bytes(), pak.read_bytes()) == (b"modified", b"pak")
    store.disable(game)
    assert exe.read_bytes() == b"original"
    assert not pak.exists()
    assert store.status(game)["state"] == "off"


@pytest.mark.parametrize("reason", ["game_running", "updating"])
def test_steam_changes_during_extraction_abort_before_first_write(setup_game, monkeypatch, reason):
    from dataclasses import replace

    store, game, exe, pak, archive = setup_game
    unpack = user_mods._extract_all

    def unpack_then_launch_or_update(*args):
        unpack(*args)
        current = replace(game, build_id="100000000") if reason == "updating" else game
        monkeypatch.setattr(games, "find_installed", lambda home, appid: current)
        monkeypatch.setattr(games, "running_under", lambda root: reason == "game_running")

    monkeypatch.setattr(user_mods, "_extract_all", unpack_then_launch_or_update)
    with pytest.raises(user_mods.ModError, match=reason):
        store.enable(game, archive, str(game.root.parent))
    assert exe.read_bytes() == b"original"
    assert not pak.exists()
    assert store.status(game)["state"] == "off"


def test_preserves_steam_update(setup_game):
    store, game, exe, pak, archive = setup_game
    store.enable(game, archive)
    exe.write_bytes(b"steam update")
    assert store.status(game)["state"] == "changed"
    store.disable(game)
    assert exe.read_bytes() == b"steam update"
    assert not pak.exists()


def test_restore_after_interrupted_install_and_update_with_linked_home(setup_game, tmp_path):
    import json
    from dataclasses import replace

    _, game, exe, pak, archive = setup_game
    home = tmp_path / "home"
    home.symlink_to(tmp_path, target_is_directory=True)
    store = eclipse.Store(home / "state")
    store.enable(game, archive)
    receipt = home / "state" / game.appid / "receipt.json"
    data = json.loads(receipt.read_text())
    data["complete"] = False
    for item in data["files"].values():
        item.pop("stamp")
    receipt.write_text(json.dumps(data))
    store.disable(replace(game, build_id="100000000"))
    assert exe.read_bytes() == b"original"
    assert not pak.exists()


def test_restore_recreates_missing_original_directory(setup_game):
    store, game, exe, _, archive = setup_game
    store.enable(game, archive)
    exe.unlink()
    exe.parent.rmdir()
    store.disable(game)
    assert exe.read_bytes() == b"original"


def test_updated_depot_can_ship_identical_bytes(setup_game):
    from dataclasses import replace

    store, game, exe, pak, archive = setup_game
    store.enable(game, archive)
    for path in (exe, pak):
        updated = path.with_suffix(".updated")
        updated.write_bytes(path.read_bytes())
        updated.replace(path)
    store.disable(replace(game, build_id="100000000"))
    assert exe.read_bytes() == b"modified"
    assert pak.read_bytes() == b"pak"


def test_old_full_install_on_packs_only_build_needs_restoration(setup_game, monkeypatch):
    store, game, exe, pak, archive = setup_game
    store.enable(game, archive)
    monkeypatch.setitem(eclipse.CATALOG[game.appid], "packs_only_builds", [game.build_id])
    assert store.status(game)["state"] == "changed"
    store.disable(game)
    store.enable(game, archive)
    assert store.status(game)["state"] == "active"
    assert exe.read_bytes() == b"original"
    assert pak.is_file()


def test_library_copy_and_update_preserve_steam_files_and_remove_carried_mod(setup_game):
    import shutil
    from dataclasses import replace

    store, game, exe, pak, archive = setup_game
    store.enable(game, archive)
    moved = replace(game, root=game.root.with_name("library2"), build_id="100000000")
    shutil.copytree(game.root, moved.root)
    shutil.rmtree(game.root)
    updated = moved.root / exe.relative_to(game.root)
    updated.write_bytes(b"steam update")
    store.disable(moved)
    assert updated.read_bytes() == b"steam update"
    assert not (moved.root / pak.relative_to(game.root)).exists()


@pytest.mark.parametrize("build,expected", [("24975580", b"steam"), ("20951841", b"eclipse")])
def test_mafia_uses_the_verified_payload_for_its_build(tmp_path, build, expected):
    root = tmp_path / "Mafia The Old Country"
    exe = root / "MafiaTheOldCountry/Binaries/Win64/MafiaTheOldCountry.exe"
    pak = root / "MafiaTheOldCountry/Content/Paks/pakchunk0-Windows_0_p.pak"
    exe.parent.mkdir(parents=True)
    pak.parent.mkdir(parents=True)
    exe.write_bytes(b"steam")
    archive = tmp_path / "Eclipse.zip"
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr(str(exe.relative_to(root)), b"eclipse")
        out.writestr(str(pak.relative_to(root)), b"pak")
    game = games.Installed("1941540", "Mafia", root, 4, build_id=build)
    store = eclipse.Store(tmp_path / "state")
    store.enable(game, archive)
    assert exe.read_bytes() == expected
    assert pak.read_bytes() == b"pak"
    store.disable(game)
    assert exe.read_bytes() == b"steam"
    assert not pak.exists()


def test_rejects_wrong_game_before_writing(setup_game):
    store, game, exe, _, archive = setup_game
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr("AnotherGame.exe", b"wrong")
    with pytest.raises(user_mods.ModError):
        store.enable(game, archive)
    assert exe.read_bytes() == b"original"


def test_rollback_keeps_unrelated_files_and_all_originals(setup_game, monkeypatch):
    store, game, exe, pak, archive = setup_game
    pak.write_bytes(b"old pack")
    scaler = exe.with_name("OptiScaler.dll")
    scaler.write_bytes(b"unrelated")
    replace = eclipse._replace

    def fail_on_second_write(source, target, *args):
        if target == pak:
            raise OSError("disk full")
        replace(source, target, *args)

    monkeypatch.setattr(eclipse, "_replace", fail_on_second_write)
    with pytest.raises(OSError):
        store.enable(game, archive)
    assert (exe.read_bytes(), pak.read_bytes(), scaler.read_bytes()) == (b"original", b"old pack", b"unrelated")
    assert store.status(game)["state"] == "off"


def test_backup_must_verify_before_restoring(setup_game):
    store, game, exe, _, archive = setup_game
    store.enable(game, archive)
    backup = store.directory / game.appid / "0"
    backup.write_bytes(b"broken backup")
    with pytest.raises(user_mods.ModError):
        store.disable(game)
    assert exe.read_bytes() == b"modified"
    assert backup.exists()


def test_wuchang_adds_three_paks_without_an_executable(tmp_path):
    root = tmp_path / "Wuchang"
    packs = root / "Project_Plague/Content/Paks"
    packs.mkdir(parents=True)
    game = games.Installed("2277560", "Wuchang", root, 4, build_id="19447727")
    archive = tmp_path / "Wuchang Eclipse.zip"
    with zipfile.ZipFile(archive, "w") as out:
        for extension in ("pak", "utoc", "ucas"):
            out.writestr("Eclipse/Performance." + extension, extension.encode())
    store = eclipse.Store(tmp_path / "state")
    store.enable(game, archive)
    assert len(list(packs.iterdir())) == 3
    assert not store.status(game)["older"]
    store.disable(game)
    store.disable(game)
    assert not list(packs.iterdir())


def test_pinned_community_package_only_installs_selected_variant(setup_game, monkeypatch):
    store, game, exe, pak, archive = setup_game
    member = pak.relative_to(game.root).as_posix()
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr("Steam/" + member, b"steam pak")
        out.writestr("Alternative/" + member, b"other pak")
    recipe = {"package_root": "Steam", "files": [member], "anchor": exe.relative_to(game.root).as_posix(),
              "download_url": "https://example.org/Eclipse.zip", "build": 1, "sha256": eclipse.sha256(archive)}
    monkeypatch.setitem(eclipse.CATALOG, game.appid, recipe)
    store.enable(game, archive)
    assert pak.read_bytes() == b"steam pak"
    assert exe.read_bytes() == b"original"
    store.disable(game)
    with zipfile.ZipFile(archive, "a") as out:
        out.writestr("another.txt", b"changed")
    with pytest.raises(user_mods.ModError):
        store.enable(game, archive)
    assert not pak.exists()


def test_direct_worker_recovers_after_interruption_bad_hash_and_cache_damage(setup_game, monkeypatch, capsys):
    store, game, exe, pak, archive = setup_game
    member = pak.relative_to(game.root).as_posix()
    url = "https://file.steamdeckbase.org/Eclipse_Mods/test.zip"
    payload = archive.read_bytes()
    recipe = {"package_root": "Eclipse", "files": [member], "anchor": exe.relative_to(game.root).as_posix(),
              "download_url": url, "build": 1, "sha256": eclipse.sha256(archive), "size": len(payload)}
    monkeypatch.setitem(eclipse.CATALOG, game.appid, recipe)
    monkeypatch.setattr(eclipse.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(assets, "BACKOFF_S", (0,))
    requests = []
    resumed = io.BytesIO(payload[20:])
    resumed.status = 206
    responses = iter([io.BytesIO(b"x" * len(payload)), io.BytesIO(payload[:20]), resumed, io.BytesIO(payload)])

    def fetch(request, **kwargs):
        assert request.full_url == url
        requests.append(request.get_header("Range"))
        return next(responses)

    def run_worker():
        request = [str(store.directory), game.appid, str(game.root), game.build_id, True, "download"]
        monkeypatch.setattr(eclipse.sys, "stdin", io.StringIO(json.dumps(request)))
        eclipse.worker()
        return capsys.readouterr().out.strip()

    monkeypatch.setattr(assets.urllib.request, "urlopen", fetch)
    assert run_worker() == "download"
    assert store.status(game)["state"] == "off" and not pak.exists()
    assert run_worker() == ""
    assert requests == [None, None, "bytes=20-"]
    assert pak.read_bytes() == b"pak"
    store.disable(game)
    cached = store.directory / "cache" / recipe["sha256"] / "test.zip"
    cached.write_bytes(b"x" * len(payload))
    assert run_worker() == ""
    assert cached.read_bytes() == payload and pak.read_bytes() == b"pak"
    store.disable(game)
    cached.unlink()
    cached.symlink_to(exe)
    assert run_worker() == "layout"
    assert exe.read_bytes() == b"original" and not pak.exists()


def test_direct_only_for_pinned_supported_catalog_entries(tmp_path, monkeypatch):
    store = eclipse.Store(tmp_path / "state")
    monkeypatch.setattr(eclipse.user_deps, "has_archiver", lambda tool: tool == "7zz")
    monkeypatch.setattr(eclipse.user_deps, "supports_rar", lambda tool: True)
    supported = {"12210", "2186680", "1091500", "3751260", "292030", "2358720", "3634520", "2623190"}
    for appid, recipe in eclipse.CATALOG.items():
        game = games.Installed(appid, "", tmp_path, 4, build_id=str(recipe["build"]))
        assert store.status(game)["direct"] == (appid in supported)
    recipe = eclipse.CATALOG["3751260"]
    game = games.Installed("3751260", "", tmp_path, 4, build_id="99999999")
    assert not store.status(game)["direct"]
    game = games.Installed("3751260", "", tmp_path, 4, build_id=str(recipe["build"]))
    with monkeypatch.context() as patch:
        patch.setattr(eclipse.user_deps, "has_archiver", lambda tool: tool == "bsdtar")
        assert not store.status(game)["direct"]
    with monkeypatch.context() as patch:
        patch.setattr(eclipse.user_deps, "supports_rar", lambda tool: False)
        assert not store.status(game)["direct"]
        for appid in ("3634520", "2623190"):
            other = games.Installed(appid, "", tmp_path, 4, build_id=str(eclipse.CATALOG[appid]["build"]))
            assert not store.status(other)["direct"]
    for key, value in (("download_url", "https://github.com.invalid/test.zip"), ("sha256", ""), ("size", 0)):
        with monkeypatch.context() as patch:
            patch.setitem(recipe, key, value)
            assert not store.status(game)["direct"]
            with pytest.raises(user_mods.ModError, match="layout"):
                store.enable(game, "download")


def test_report_says_a_standalone_mod_is_offered_on_a_newer_game_build(tmp_path, monkeypatch):
    from upscalers.service import UpscalerService

    exe = tmp_path / "game/SparkingZERO/Binaries/Win64/SparkingZERO-Win64-Shipping.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    game = games.Installed("1790600", "", tmp_path / "game", 4, build_id="27320902")
    service = UpscalerService(str(tmp_path), str(tmp_path / "service"), "rdna4")
    monkeypatch.setattr(service, "_find", lambda *_args: game)
    assert service.diagnose("1790600")["standalone_mod"] == {
        "state": "off", "game_newer_than_tested": True, "tested_build": "26908194"}


def test_a_pinned_rar_this_system_cannot_open_asks_for_a_reader_not_for_another_archive(tmp_path, monkeypatch):
    from upscalers.service import UpscalerError, UpscalerService
    appid = "3751260"
    home = tmp_path / "home"
    exe = home / "game" / eclipse.CATALOG[appid]["anchor"]
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"steam")
    archive = home / "mod.rar"
    archive.write_bytes(b"Rar!")
    monkeypatch.setitem(eclipse.CATALOG[appid], "sha256", eclipse.sha256(archive))
    monkeypatch.setattr(eclipse.user_deps, "rar_reader", lambda: None)
    service = UpscalerService(str(home), str(tmp_path / "state"), "rdna3", proc=str(tmp_path / "proc"))
    monkeypatch.setattr(service, "_find", lambda *_: games.Installed(appid, "", home / "game", 4, build_id="26580083"))
    with pytest.raises(UpscalerError) as error:
        service.set_eclipse(appid, str(archive))
    assert error.value.code == "mod_rar_original"
