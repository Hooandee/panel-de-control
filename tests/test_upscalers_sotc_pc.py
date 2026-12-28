import contextlib
import json
import os
import time

import pytest

from upscalers import sotc_pc
from upscalers.games import Installed
from upscalers.mhgu_recomp import RecompError

SETTINGS = {"game_dir": "Z:\\games\\CUSA08809", "upscaler": "fsr1", "dlss_mode": "balanced", "neo": True, "volume": "80"}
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
    dll.write_bytes(b"stand-in")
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
    assert _files(root)[sotc_pc.LOADER] == b"stand-in" and _files(root)[sotc_pc.ORIGINAL] == b"amd loader"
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
    game = Installed("1", "SotC", tmp_path, 4, str(tmp_path / "SotC-PC-linux-x86_64.AppImage"), shortcut=True, native=True)
    assert sotc_pc.status(game) == {"state": "linux_build"}
