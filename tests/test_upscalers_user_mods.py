import hashlib
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from rar_fixture import rar5
from test_upscalers import _service, fake_catalog, proc, steam  # noqa: F401
from upscalers import user_mods


@pytest.mark.parametrize("formats,reader", [(b"0 ... 7z 7z", "bsdtar"), (b"0 ... Rar5  rar r00", "bsdtar"),
                                             (b"0 ... Rar5  rar r00\n 0   D     40305 Rar5", "7z")])
def test_silent_hill_rar_uses_a_capable_reader_for_both_steps(tmp_path, monkeypatch, formats, reader):
    archive = tmp_path / "ECLIPSE_Mod_Steam_Deck_Silent_Hill_2.rar"
    archive.touch()
    member = "Silent Hill 2/SHProto/Content/Paks/SHProto-Windows_0_p.pak"
    monkeypatch.setattr(user_mods.user_deps, "has_archiver", lambda tool: tool in ("bsdtar", "7z"))

    def run(args, timeout):
        if args[1] == "i":
            return subprocess.CompletedProcess(args, 0, formats)
        assert args[0] == reader
        if args[1] in ("l", "-tvf"):
            listing = f"Path = {member}\nSize = 3" if reader == "7z" else f"-rw-r--r-- 0 0 0 3 jul 2 2025 {member}"
            return subprocess.CompletedProcess(args, 0, listing.encode())
        destination = args[4][2:] if reader == "7z" else args[args.index("-C") + 1]
        target = Path(destination) / member
        target.parent.mkdir(parents=True)
        target.write_bytes(b"pak")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(user_mods.user_deps, "run_archiver", run)
    user_mods.user_deps.supports_rar.cache_clear()
    try:
        assert user_mods._readable(archive) == [member]
        user_mods._extract_all(archive, {"game.pak": member}, tmp_path / "files")
        assert (tmp_path / "files/game.pak").read_bytes() == b"pak"
    finally:
        user_mods.user_deps.supports_rar.cache_clear()


def _without_rar(monkeypatch, tools):
    user_mods.user_deps.supports_rar.cache_clear()
    monkeypatch.setattr(user_mods.user_deps, "has_archiver", lambda tool: tool in tools)

    def run(args, timeout):
        if args[0] == "bsdtar":
            (Path(args[args.index("-C") + 1]) / "mod.pak").write_bytes(b"pak")
            return subprocess.CompletedProcess(args, 0, b"", b"")
        if args[1] == "i":
            return subprocess.CompletedProcess(args, 0, b"0 ... 7z 7z", b"")
        return subprocess.CompletedProcess(args, 2, b"", b"Cannot open the file as archive")

    monkeypatch.setattr(user_mods.user_deps, "run_archiver", run)


def test_rar_without_any_capable_tool_says_so(tmp_path, monkeypatch):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(b"Rar!")
    _without_rar(monkeypatch, {"7z"})
    with pytest.raises(user_mods.ModError, match="rar_unsupported"):
        user_mods._readable(archive)
    with pytest.raises(user_mods.user_deps.UserFileError, match="rar_unsupported"):
        user_mods.user_deps._extract(archive, {"mod.pak": "mod.pak"}, tmp_path / "out")


@pytest.fixture
def only_libarchive(monkeypatch):
    """Bazzite: 7-Zip built without the RAR codec, no bsdtar, and the libarchive every Fedora has."""
    deps = user_mods.user_deps
    deps.supports_rar.cache_clear()
    deps.has_libarchive.cache_clear()
    monkeypatch.setattr(deps, "has_archiver", lambda tool: tool in ("7z", "python3"))
    monkeypatch.setattr(deps, "supports_rar", lambda tool: False)
    if not deps.has_libarchive():
        pytest.skip("libarchive is not installed")
    yield deps
    deps.has_libarchive.cache_clear()


def test_rar_opens_through_the_system_library_without_bsdtar(tmp_path, only_libarchive):
    archive = tmp_path / "mod.rar"
    files = {"Mod ñ [1]/Content/Paks/mod_P.pak": b"pak" * 1000, "Mod ñ [1]/game.exe": b"MZ"}
    archive.write_bytes(rar5(files))
    wanted = {"mod.pak": "Mod ñ [1]/Content/Paks/mod_P.pak"}

    assert user_mods._readable(archive) == list(files)
    user_mods._extract_all(archive, wanted, tmp_path / "files")
    assert (tmp_path / "files/mod.pak").read_bytes() == b"pak" * 1000

    assert only_libarchive._members(archive) == [(name, len(data)) for name, data in files.items()]
    only_libarchive._extract(archive, wanted, tmp_path / "unpacked")
    assert (tmp_path / "unpacked/mod.pak").read_bytes() == b"pak" * 1000


def test_rar_the_system_library_cannot_open_is_told_apart_from_a_damaged_one(tmp_path, only_libarchive):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"mod.pak": b"pak"}, dictionary=10))
    with pytest.raises(user_mods.ModError, match="rar_unsupported"):
        user_mods._readable(archive)
    archive.write_bytes(rar5({"mod.pak": b"pak" * 1000})[:500])
    with pytest.raises(user_mods.ModError, match="unreadable"):
        user_mods._readable(archive)


def test_rar_that_holds_more_than_it_declares_stops_at_the_limit(tmp_path, only_libarchive, monkeypatch):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"mod.pak": b"pak" * 1_000_000}, declared=10))
    assert user_mods._readable(archive) == ["mod.pak"]
    staging = tmp_path / "staging"
    staging.mkdir()
    for limits in ({"max_member": 1000}, {"max_member": 10**9}):
        monkeypatch.setattr(only_libarchive, "MAX_TOTAL", 1000)
        done = only_libarchive.run_archiver(
            only_libarchive.extract_command("libarchive", archive, staging, ["mod.pak"], **limits), 30)
        assert done.returncode and only_libarchive.extract_failure(done) == "too_large"
        assert not list(staging.iterdir())
    with pytest.raises(user_mods.ModError, match="too_large"):
        user_mods._extract_all(archive, {"mod.pak": "mod.pak"}, tmp_path / "files", max_member=1000)


@pytest.mark.parametrize("name", ["a\u2028b.pak", "a\u2029b.pak", "a\x85b.pak", "a\rb.pak", "a\x1cb.pak", "a\nb.pak", " a.pak", ""])
def test_rar_name_that_breaks_the_listing_is_refused(tmp_path, only_libarchive, name):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"ok.pak": b"pak", name: b"hidden"}))
    with pytest.raises(user_mods.ModError, match="unreadable"):
        user_mods._readable(archive)
    with pytest.raises(OSError):
        only_libarchive._members(archive)


def test_listing_line_that_is_not_understood_is_an_error(tmp_path, monkeypatch):
    archive = tmp_path / "mod.rar"
    archive.touch()
    monkeypatch.setattr(user_mods, "archive_reader", lambda path: "bsdtar")
    listing = b"-rw-r--r-- 0 0 0 3 jul 2 2025 ok.pak\nhidden.pak\n"
    monkeypatch.setattr(user_mods.user_deps, "run_archiver",
                        lambda args, timeout: subprocess.CompletedProcess(args, 0, listing, b""))
    with pytest.raises(user_mods.ModError, match="unreadable"):
        user_mods._readable(archive)


def test_rar_is_not_written_through_a_link_already_in_the_folder(tmp_path, only_libarchive):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"Mod/mod.pak": b"pak"}))
    staging, outside = tmp_path / "staging", tmp_path / "outside"
    staging.mkdir()
    outside.mkdir()
    (staging / "Mod").symlink_to(outside)
    done = only_libarchive.run_archiver(
        only_libarchive.extract_command("libarchive", archive, staging, ["Mod/mod.pak"], max_member=1000), 30)
    assert done.returncode and not list(outside.iterdir())


def test_rar_member_outside_the_folder_is_refused(tmp_path, only_libarchive):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"../escaped.pak": b"pak"}))
    with pytest.raises(user_mods.ModError, match="unsafe_archive"):
        user_mods._readable(archive)
    with pytest.raises(only_libarchive.UserFileError, match="unreadable"):
        only_libarchive._extract(archive, {"x.pak": "../escaped.pak"}, tmp_path / "a/b")
    assert not list(tmp_path.rglob("escaped.pak"))


def test_dependency_rar_skips_a_7zip_without_rar_support(tmp_path, monkeypatch):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(b"Rar!")
    _without_rar(monkeypatch, {"7z", "bsdtar"})
    user_mods.user_deps._extract(archive, {"mod.pak": "mod.pak"}, tmp_path / "out")
    assert (tmp_path / "out/mod.pak").read_bytes() == b"pak"


def test_rar_member_shorter_than_declared_is_refused(tmp_path, only_libarchive):
    archive = tmp_path / "mod.rar"
    archive.write_bytes(rar5({"mod.exe": b"pak"}, declared=8000))
    with pytest.raises(user_mods.ModError, match="unreadable"):
        user_mods._extract_all(archive, {"game.exe": "mod.exe"}, tmp_path / "files")
    assert not (tmp_path / "files/game.exe").exists()


def test_seven_zip_unpacks_only_the_wanted_members_of_a_dependency(tmp_path, monkeypatch):
    archive = tmp_path / "plugin.rar"
    archive.touch()
    member = "Plugin [1]/mod.dll"
    commands = []

    def run(args, timeout):
        commands.append(args)
        target = Path(next(arg for arg in args if arg.startswith("-o"))[2:]) / member
        target.parent.mkdir(parents=True)
        target.write_bytes(b"dll")
        return subprocess.CompletedProcess(args, 0, b"", b"")

    monkeypatch.setattr(user_mods.user_deps, "rar_reader", lambda: "7z")
    monkeypatch.setattr(user_mods.user_deps, "run_archiver", run)
    user_mods.user_deps._extract(archive, {"mod.dll": member}, tmp_path / "out")
    assert commands[0][-4:] == ["-spd", "--", str(archive.resolve()), member]


@pytest.mark.parametrize("digest,code", [(None, "mod_rar_unsupported"), ("0" * 64, "mod_rar_original")])
def test_a_dependency_rar_this_system_cannot_open_says_so(steam, fake_catalog, proc, tmp_path, monkeypatch, digest, code):  # noqa: F811
    service = _service(steam, fake_catalog, proc)
    chosen = steam[0] / "plugin.rar"
    chosen.touch()

    def adopt(*_):
        raise user_mods.user_deps.UserFileError("rar_unsupported")

    monkeypatch.setattr(service, "_user_dependency", lambda _id: SimpleNamespace(sha256=digest))
    monkeypatch.setattr(service.user_files, "adopt", adopt)
    with pytest.raises(Exception, match=code):
        service.add_user_file("10", "plugin", str(chosen))


APPID = "1245620"
FILES = {
    "D3D12.dll": 521216,
    "ERSS-FG.dll": 14648832,
    "ERSSReShadeStub.addon": 455168,
    "ERSS2/bin/amd_fidelityfx_framegeneration_dx12.dll": 38245640,
    "ERSS2/bin/amd_fidelityfx_loader_dx12.dll": 25864,
    "ERSS2/bin/amd_fidelityfx_upscaler_dx12.dll": 22348552,
}
HEADER = "# Version: 4.14.1-0 (86498e0) Release"


@pytest.fixture
def stored_mod(tmp_path, monkeypatch):
    store = user_mods.Store(tmp_path / "store")
    root = store.root / APPID
    for name, size in FILES.items():
        path = root / "files" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            handle.write(b"MZ")
            handle.truncate(size)
    (root / "meta.json").write_text(json.dumps({
        "filename": "ERSS-FG.7z", "target": "Game", "id": "archive@1", "files": sorted(FILES),
        "verbs": ["vcrun2022"],
    }))
    monkeypatch.setattr(user_mods.pe, "imported_dlls", lambda path: {"msvcp140.dll"})
    return store, root / "files"


@pytest.mark.parametrize("from_resource", [True, False])
def test_recognizes_erss_release_from_the_original_binary(stored_mod, monkeypatch, from_resource):
    store, files = stored_mod
    if from_resource:
        monkeypatch.setattr(user_mods.pe, "version_strings", lambda path: {"ProductVersion": "4.14.1.0"})
    else:
        with (files / "ERSS-FG.dll").open("r+b") as handle:
            handle.seek(256)
            handle.write(b"\0" + b"86498e0" + b"\0")
    assert store.status(APPID)["tested_release"] == "erss-fg-4.14.1"


def test_requires_erss_package_files_at_the_observed_sizes(stored_mod, monkeypatch):
    store, files = stored_mod
    monkeypatch.setattr(user_mods.pe, "version_strings", lambda path: {"FileVersion": "4.14.1.0"})
    (files / "D3D12.dll").write_bytes(b"different DLL")
    assert "tested_release" not in store.status(APPID)


def test_erss_filename_and_package_shape_do_not_identify_the_release(stored_mod):
    store, _ = stored_mod
    assert "tested_release" not in store.status(APPID)


def test_recognizes_runtime_header_only_for_the_same_installed_mod(stored_mod, tmp_path):
    store, files = stored_mod
    target = tmp_path / "game" / "Game"
    receipt = target / ".pdc-upscaler" / "manifest.json"
    receipt.parent.mkdir(parents=True)
    dll = target / "ERSS-FG.dll"
    dll.write_bytes((files / dll.name).read_bytes())
    digest = hashlib.sha256(dll.read_bytes()).hexdigest()
    receipt.write_text(json.dumps({"owned": [dll.name], "files": {dll.name: digest}}))
    config = target / "ERSS2" / "ERSS-FG.toml"
    config.parent.mkdir()
    config.write_text(HEADER + "\n[Renderer]\nScalingMode = \"FSR3U\"\n")
    after_install = config.stat().st_mtime
    install = {"target": str(target), "installed_at": after_install - 1, "mod": {"id": "archive@1"}}

    assert store.status(APPID, install=install)["tested_release"] == "erss-fg-4.14.1"
    assert "tested_release" not in store.status(APPID, install={**install, "mod": {"id": "another archive"}})

    os.utime(config, (after_install - 2, after_install - 2))
    assert "tested_release" not in store.status(APPID, install=install)

    os.utime(config, (after_install, after_install))
    with dll.open("r+b") as handle:
        handle.seek(32)
        handle.write(b"different")
    assert "tested_release" not in store.status(APPID, install=install)


def test_requires_the_visual_cpp_dependency_from_the_erss_binary(stored_mod, monkeypatch):
    store, _ = stored_mod
    monkeypatch.setattr(user_mods.pe, "imported_dlls", lambda path: {"kernel32.dll"})
    monkeypatch.setattr(user_mods.pe, "version_strings", lambda path: {"FileVersion": "4.14.1"})
    assert "tested_release" not in store.status(APPID)
