"""Whatever another tool, an update or a cut leaves on disk, every game on Mako can still be turned on, changed and off."""

import json
import shutil
from pathlib import Path

import pytest

from test_upscalers import APPID, _service, fake_catalog, proc, steam
from test_upscalers_mako import setup, write
from upscalers import mako


def folder(manager):
    entry = manager._state()["profiles"].get(APPID) or {}
    return manager._profile_dir(APPID, entry)


def replace_with_link(path, target):
    write(target, b"someone else's")
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)


def replace_with_folder(path):
    path.unlink(missing_ok=True)
    path.mkdir(parents=True, exist_ok=True)


def state(manager, change):
    data = manager._state()
    change(data)
    manager.manifest_path.write_text(json.dumps(data))


BREAKS = {
    "nothing": lambda m, tmp: None,
    "mako_plugin_beside": lambda m, tmp: (write(m.home / ".local/bin/mako-run"), write(m.home / ".config/mako-render/conf.toml", b"other")),
    "config_edited": lambda m, tmp: write(folder(m) / "conf.toml", b"edited"),
    "config_binary": lambda m, tmp: write(folder(m) / "conf.toml", b"\xff\xfe\x00"),
    "config_huge": lambda m, tmp: write(folder(m) / "conf.toml", b"x" * (mako.MAX_JSON + 1)),
    "config_deleted": lambda m, tmp: (folder(m) / "conf.toml").unlink(missing_ok=True),
    "config_is_a_folder": lambda m, tmp: replace_with_folder(folder(m) / "conf.toml"),
    "config_is_a_link": lambda m, tmp: replace_with_link(folder(m) / "conf.toml", tmp / "theirs"),
    "launcher_edited": lambda m, tmp: write(folder(m) / "launcher.conf", b"version=1\n"),
    "profile_is_a_link": lambda m, tmp: replace_with_link(folder(m), tmp / "theirs"),
    "profiles_deleted": lambda m, tmp: shutil.rmtree(m.config_root, ignore_errors=True),
    "engine_file_deleted": lambda m, tmp: (m.prefix / "bin/mako-launch").unlink(missing_ok=True),
    "engine_file_replaced": lambda m, tmp: write(m.prefix / "bin/mako-launch", b"another build"),
    "engine_deleted": lambda m, tmp: shutil.rmtree(m.prefix, ignore_errors=True),
    "engine_is_a_link": lambda m, tmp: (shutil.rmtree(m.prefix, ignore_errors=True), m.prefix.parent.mkdir(parents=True, exist_ok=True), (tmp / "elsewhere").mkdir(exist_ok=True), m.prefix.is_symlink() or m.prefix.symlink_to(tmp / "elsewhere")),
    "state_deleted": lambda m, tmp: m.manifest_path.unlink(missing_ok=True),
    "state_cut": lambda m, tmp: write(m.manifest_path, b'{"files": {"bi'),
    "state_binary": lambda m, tmp: write(m.manifest_path, b"\xff\xfe\x00"),
    "state_wrong_shape": lambda m, tmp: write(m.manifest_path, b'{"files": [], "profiles": null, "paused": 3, "v5": 1}'),
    "record_wrong_shape": lambda m, tmp: state(m, lambda data: data["profiles"].update({APPID: "broken"})),
    "version_unreadable": lambda m, tmp: state(m, lambda data: data.update(version="?")),
}


@pytest.fixture
def service(setup, steam, fake_catalog, proc, monkeypatch):
    manager, cache, _, _ = setup
    result = _service(steam, fake_catalog, proc)
    monkeypatch.setattr(result, "mako", manager)
    monkeypatch.setattr(result.cache, "ensure", cache.ensure)
    yield result
    result.lsfg.close()


def works(manager, result, multiplier):
    config = Path(result["env"]["MAKO_CONFIG"])
    assert f"multiplier = {multiplier}\n" in config.read_text() and "frame_generation_enabled = true" in config.read_text()
    assert not config.is_symlink() and not config.parent.is_symlink()
    assert Path(result["env"]["MAKO_LAUNCH_CONFIG"]).read_text() == mako.LAUNCHER
    assert Path(result["wrappers"][0]).read_bytes().startswith(b"#!")
    assert manager.status()["installed"] and manager.status()["profiles"][APPID]["multiplier"] == multiplier


@pytest.mark.parametrize("broken", BREAKS)
@pytest.mark.parametrize("start", ["never_installed", "installed"])
def test_a_game_can_always_be_turned_on_changed_and_off(service, tmp_path, start, broken):
    manager = service.mako
    if start == "installed":
        service.mako_game(APPID, {"multiplier": 3})
    BREAKS[broken](manager, tmp_path)
    works(manager, service.mako_game(APPID, {"multiplier": 2}), 2)
    BREAKS[broken](manager, tmp_path)
    works(manager, service.mako_game(APPID, {"multiplier": 4}), 4)
    BREAKS[broken](manager, tmp_path)
    off = service.mako_game(APPID, None)
    assert off["env"] == {} and off["wrappers"] == [] and off["profile"] is None
    works(manager, service.mako_game(APPID, {"multiplier": 3}), 3)
    if broken.endswith("_link") and (tmp_path / "theirs").exists():
        assert (tmp_path / "theirs").read_bytes() == b"someone else's"


@pytest.mark.parametrize("broken", BREAKS)
def test_turning_a_game_off_never_needs_a_working_engine(service, tmp_path, monkeypatch, broken):
    service.mako_game(APPID, {"multiplier": 3})
    BREAKS[broken](service.mako, tmp_path)
    monkeypatch.setattr(service.cache, "ensure", lambda *args: pytest.fail("turning off must not download"))
    assert service.mako_game(APPID, None)["env"] == {}


def test_a_failed_save_leaves_what_was_there(service, monkeypatch):
    manager = service.mako
    config = Path(service.mako_game(APPID, {"multiplier": 3})["env"]["MAKO_CONFIG"])
    config.write_text("edited")
    write_file = manager._write

    def fail(path, content):
        if path.name == "launcher.conf":
            raise OSError("disk error")
        write_file(path, content)
    monkeypatch.setattr(manager, "_write", fail)
    with pytest.raises(Exception, match="mako_write_failed"):
        service.mako_game(APPID, {"multiplier": 2})
    assert config.read_text() == "edited"
    monkeypatch.setattr(manager, "_write", write_file)
    works(manager, service.mako_game(APPID, {"multiplier": 2}), 2)


def test_the_scaling_launcher_of_an_earlier_panel_learns_the_private_layer(service):
    manager = service.mako
    service.mako_game(APPID, {"enabled": False, "scaling_enabled": True})
    bridge = folder(manager) / "mako-launch"
    old = bridge.read_text().replace("VkLayer_PDC_lossless", "gone")
    bridge.write_text(old)
    state(manager, lambda data: data["profiles"][APPID].update(bridge_hash=mako.sha256(bridge)))
    manager.migrate_launchers()
    assert "VkLayer_PDC_lossless" in bridge.read_text()
    assert manager._state()["profiles"][APPID]["bridge_hash"] == mako.sha256(bridge)


@pytest.mark.parametrize("gone", ["engine", "launcher", "config", "nothing"])
def test_a_game_whose_launch_options_point_nowhere_is_known(setup, gone):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game(APPID, "Game", {})
    if gone == "engine":
        (manager.prefix / "bin/mako-launch").unlink()
    elif gone != "nothing":
        (folder(manager) / {"launcher": "launcher.conf", "config": "conf.toml"}[gone]).unlink()
    assert manager.status()["broken"] == ([] if gone == "nothing" else [APPID])


@pytest.mark.parametrize("whole", [True, False])
def test_an_update_cut_between_its_two_moves_puts_the_engine_back(setup, whole):
    manager, cache, _, _ = setup
    manager.install(cache)
    manager.set_game(APPID, "Game", {})
    backup = manager.prefix.with_name(".mako-abc-previous")
    manager.prefix.rename(backup)
    if not whole:
        (backup / "bin/mako-cli").write_bytes(b"cut")
    manager.recover_engine()
    assert manager.status()["installed"] is whole


def test_the_copies_of_edited_files_do_not_pile_up(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    for turn in range(9):
        manager.set_game(APPID, "Game", {"multiplier": 2 + turn % 3})
        write(folder(manager) / "conf.toml", b"edited %d" % turn)
    manager.set_game(APPID, "Game", {})
    copies = sorted(folder(manager).glob("conf.toml.before-panel*"))
    assert len(copies) == 1 + mako.KEPT_COPIES and copies[0].read_bytes() == b"edited 0" and copies[-1].read_bytes() == b"edited 8"
