import contextlib
import json
import os
import time

import pytest

from upscalers import games, sotc_pc
from upscalers.games import Installed
from upscalers.mhgu_recomp import RecompError

SETTINGS = {"game_dir": "Z:\\games\\CUSA08809", "upscaler": "fsr1", "dlss_mode": "balanced", "neo": True, "volume": "80"}
STAND_IN = b"MZ [pdc-gpuinfo] v1"
SDK = "SOTC FSR: AMD FSR SDK loaded, versions for this GPU: {}; using FSR {}\n"


@pytest.fixture
def port(tmp_path, monkeypatch):
    root = tmp_path / "SotC-PC"
    (root / "bin").mkdir(parents=True)
    (root / "user").mkdir()
    (root / "SotC.exe").write_bytes(b"MZ")
    (root / "bin" / "bb-probe.exe").write_bytes(b"MZ")
    (root / "bin" / sotc_pc.LOADER).write_bytes(b"amd loader")
    (root / "bin" / sotc_pc.UPSCALER).write_bytes(b"amd upscaler")
    (root / "user" / "launcher_settings.json").write_text(json.dumps(SETTINGS))
    dll = tmp_path / "pdc-fsr-loader.dll"
    dll.write_bytes(STAND_IN)
    monkeypatch.setattr(sotc_pc, "STAND_IN", dll)
    proc = tmp_path / "proc"
    proc.mkdir()
    return root, Installed("1", "SotC", root, 4, "SotC.exe", shortcut=True), str(proc)


def _settings(root):
    return json.loads((root / "user" / "launcher_settings.json").read_text())


def _files(root):
    return {path.name: path.read_bytes() for path in (root / "bin").iterdir()}


def test_turning_it_off_leaves_the_port_as_it_was_except_what_the_player_changed(port):
    root, game, proc = port
    before = _files(root)

    sotc_pc.enable(game, "quality", proc)
    assert sotc_pc.status(game)["state"] == "active"
    assert _files(root)[sotc_pc.LOADER] == STAND_IN and _files(root)[sotc_pc.ORIGINAL] == b"amd loader"
    assert _settings(root) == {**SETTINGS, "upscaler": "fsr4", "dlss_mode": "quality", "neo": False}

    sotc_pc.enable(game, "performance", proc)
    (root / "user" / "launcher_settings.json").write_text(json.dumps({**_settings(root), "dlss_mode": "ultra"}))
    sotc_pc.disable(game, proc)

    assert _files(root) == before
    assert _settings(root) == {**SETTINGS, "dlss_mode": "ultra"}
    assert sotc_pc.status(game)["state"] == "off"


def test_a_port_update_shows_as_changed_and_its_new_loader_is_kept(port):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    (root / "bin" / sotc_pc.LOADER).write_bytes(b"newer amd loader")
    assert sotc_pc.status(game)["state"] == "changed"

    sotc_pc.enable(game, "quality", proc)
    assert sotc_pc.status(game)["state"] == "active"
    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"newer amd loader" and sotc_pc.ORIGINAL not in _files(root)

    sotc_pc.enable(game, "quality", proc)
    (root / "bin" / sotc_pc.LOADER).write_bytes(b"even newer")
    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"even newer" and sotc_pc.ORIGINAL not in _files(root)


def test_an_interrupted_activation_can_be_repeated_or_undone(port):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    (root / "bin" / sotc_pc.LOADER).unlink()

    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"amd loader"


@pytest.mark.parametrize("log,state,version", [
    (SDK.format("4.1.2, 3.1.6", "4.1.2") + "SOTC FSR: FSR 4.1.2 upscaling 1280x720 -> 1920x1080 (depth inverted)\n", "active", "4.1.2"),
    (SDK.format("4.1.2, 3.1.6", "4.1.2"), "pending", None),
    (SDK.format("3.1.6, 2.3.4", "3.1.6") + "SOTC FSR: FSR 3.1.6 upscaling 1280x720 -> 1920x1080 (depth inverted)\n", "fsr3", "3.1.6"),
    ("SOTC FSR: no FSR upscaler for this GPU, FSR 1 instead\n", "fsr1", None),
])
def test_only_a_logged_fsr4_upscale_counts_as_working(port, log, state, version):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    (root / "user" / "last_run.log").write_text(log)
    os.utime(root / "user" / "last_run.log", (time.time() + 5,) * 2)

    seen = sotc_pc.status(game)["verdict"]
    assert (seen["state"], seen.get("version")) == (state, version)
    if state == "active":
        assert sotc_pc.live(game)["resolution"] == {"render": [1280, 720], "output": [1920, 1080]}


def test_a_log_from_before_turning_it_on_says_nothing(port):
    root, game, proc = port
    (root / "user" / "last_run.log").write_text("SOTC FSR: FSR 4.1.2 upscaling 1280x720 -> 1920x1080\n")
    os.utime(root / "user" / "last_run.log", (1, 1))
    sotc_pc.enable(game, "quality", proc)
    assert sotc_pc.status(game)["verdict"] == {"state": "not_run"}


def test_it_refuses_links_and_a_port_never_configured(port, tmp_path):
    root, game, proc = port
    settings = root / "user" / "launcher_settings.json"
    settings.unlink()
    assert sotc_pc.status(game)["state"] == "no_game_files"
    with pytest.raises(RecompError, match="no_settings"):
        sotc_pc.enable(game, "quality", proc)
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(SETTINGS))
    settings.symlink_to(outside)
    with pytest.raises(RecompError, match="link"):
        sotc_pc.enable(game, "quality", proc)
    assert json.loads(outside.read_text()) == SETTINGS


def test_the_ports_files_are_only_opened_with_the_owners_permissions(port, monkeypatch):
    root, game, proc = port
    inside = []

    @contextlib.contextmanager
    def as_owner(_home):
        inside.append(True)
        yield
        inside.pop()

    def owned(read):
        def check(path):
            assert inside or path == sotc_pc.STAND_IN, path
            return read(path)
        return check

    monkeypatch.setattr(sotc_pc.ownership, "as_owner", as_owner)
    monkeypatch.setattr(sotc_pc, "_object", owned(sotc_pc._object))
    monkeypatch.setattr(sotc_pc, "_digest", owned(sotc_pc._digest))
    sotc_pc.enable(game, "quality", proc)
    sotc_pc.disable(game, proc)


def test_the_linux_build_is_told_apart(tmp_path):
    game = games.from_hint("1", {"exe": str(tmp_path / "SotC-PC-linux-x86_64.AppImage"), "dir": str(tmp_path), "name": "SotC"})
    assert sotc_pc.status(game) == {"state": "linux_build"}


@pytest.mark.parametrize("failing", [sotc_pc.ORIGINAL, sotc_pc.LOADER, "launcher_settings.json"])
@pytest.mark.parametrize("then", ["enable", "disable"])
def test_amds_loader_survives_a_failed_write_after_panel_updates(port, monkeypatch, failing, then):
    root, game, proc = port
    if failing != sotc_pc.ORIGINAL:
        sotc_pc.enable(game, "quality", proc)
        sotc_pc.STAND_IN.write_bytes(b"MZ [pdc-gpuinfo] v2")
    write = sotc_pc.ownership.replace_bytes

    def full_disk(path, data):
        if path.name == failing:
            raise OSError("no space left")
        write(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(sotc_pc.ownership, "replace_bytes", full_disk)
        with pytest.raises(OSError):
            sotc_pc.enable(game, "performance", proc)
    assert (root / "bin" / sotc_pc.LOADER).is_file()

    if then == "enable":
        sotc_pc.enable(game, "performance", proc)
        assert _files(root)[sotc_pc.ORIGINAL] == b"amd loader" and sotc_pc.status(game)["state"] == "active"
    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"amd loader" and _settings(root)["upscaler"] == SETTINGS["upscaler"]


def test_without_a_receipt_or_the_original_it_never_claims_to_be_off(port):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    (root / "bin" / sotc_pc.RECEIPT).write_text(json.dumps({"version": 1, "at": "x", "applied": [1], "settings": 3}))
    assert sotc_pc.status(game)["state"] == "changed"
    (root / "bin" / sotc_pc.RECEIPT).unlink()
    assert sotc_pc.status(game)["state"] == "changed"

    (root / "bin" / sotc_pc.ORIGINAL).rename(root / "amd")
    with pytest.raises(RecompError, match="no_original"):
        sotc_pc.disable(game, proc)
    (root / "amd").rename(root / "bin" / sotc_pc.ORIGINAL)
    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"amd loader" and sotc_pc.status(game)["state"] == "off"


def test_the_last_sessions_log_is_not_this_one(port):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    log = root / "user" / "last_run.log"
    log.write_text("SOTC FSR: FSR 4.1.2 upscaling 1280x720 -> 1920x1080\n")
    os.utime(log, (time.time() + 5,) * 2)
    assert sotc_pc.live(game)["result"] == "active"
    assert sotc_pc.live(game, since=time.time() + 10)["result"] == "not_run"


def test_a_port_update_is_repaired_without_touching_the_players_settings(port):
    root, game, proc = port
    assert not sotc_pc.repair(game, proc=proc)
    sotc_pc.enable(game, "quality", proc)
    assert not sotc_pc.repair(game, proc=proc)
    (root / "bin" / sotc_pc.LOADER).write_bytes(b"newer amd loader")
    chosen = {**_settings(root), "dlss_mode": "ultra", "upscaler": "fsr1"}
    (root / "user" / "launcher_settings.json").write_text(json.dumps(chosen))

    assert sotc_pc.repair(game, proc=proc)
    assert sotc_pc.status(game)["state"] == "active" and _settings(root) == chosen
    assert _files(root)[sotc_pc.ORIGINAL] == b"newer amd loader"

    sotc_pc.STAND_IN.write_bytes(b"MZ [pdc-gpuinfo] v2")
    assert sotc_pc.repair(game, proc=proc)
    assert _files(root)[sotc_pc.LOADER] == b"MZ [pdc-gpuinfo] v2"
    sotc_pc.disable(game, proc)
    assert _files(root)[sotc_pc.LOADER] == b"newer amd loader"


def test_an_open_port_is_only_repaired_while_it_starts(port):
    root, game, proc = port
    sotc_pc.enable(game, "quality", proc)
    (root / "bin" / sotc_pc.LOADER).write_bytes(b"newer amd loader")
    process = os.path.join(proc, "7")
    os.mkdir(process)
    with open(os.path.join(process, "cmdline"), "w") as handle:
        handle.write(f"{root}/SotC.exe")
    assert not sotc_pc.repair(game, proc=proc)
    assert sotc_pc.repair(game, proc=proc, starting=True)
    assert sotc_pc.status(game)["state"] == "active"
