"""Whatever another tool, an update or a cut leaves on disk, every game can still be turned on, changed and turned off."""

import hashlib
import json
import os
import shutil
import tomllib
from types import SimpleNamespace

import pytest

from test_upscalers import APPID, _service, fake_catalog, proc, steam
from test_upscalers_lsfg_update import payload
from upscalers import catalog, launchers, lsfg
from upscalers.service import UpscalerError

DECKY_V1 = 'version = 1\n\n[global]\n\n[[game]]\nexe = "decky-lsfg-vk"\nmultiplier = 2\n'
DECKY_V2 = 'version = 2\n\n[global]\n\n[[profile]]\nname = "decky-lsfg-vk"\nmultiplier = 2\n'


def shared(engine, content, config):
    """What another tool, or an earlier Panel, leaves where every lsfg-vk is installed."""
    for name in lsfg.LAYER_FILES:
        path = engine.local / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content + name.encode())
    engine.shared_config.parent.mkdir(parents=True, exist_ok=True)
    engine.shared_config.write_text(config)


def each(engine):
    return [engine.local / name for name in lsfg.INSTALLED.values()]


def older_panel(engine, archive):
    """An earlier Panel's install: the official files in the shared place, recorded in its manifest."""
    import hashlib
    files = {}
    for name in lsfg.LAYER_FILES:
        path = engine.local / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((archive / name).read_bytes())
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    engine.shared_config.parent.mkdir(parents=True, exist_ok=True)
    engine.shared_config.write_text(f'{lsfg.MARKER}\nversion = 2\n\n[global]\nallow_fp16 = false\n\n[[profile]]\nname = "pdc-{APPID}"\n'
                                    'model = "lsfg-3.1"\nmultiplier = 3\nflow_scale = 0.75\nperformance_mode = true\n')
    engine.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    engine.manifest_path.write_text(json.dumps({"files": files, "version": "lsfg-vk-2.1.0", "profiles": {
        APPID: {"name": "Game", "multiplier": 3, "flow_scale": 0.75, "flow_manual": False, "performance": True}}}))


BREAKS = {
    "nothing": lambda e: None,
    "decky_v1_beside": lambda e: shared(e, b"other", DECKY_V1),
    "decky_v2_beside": lambda e: shared(e, b"other", DECKY_V2),
    "shared_rubbish": lambda e: shared(e, b"\x00", "[[["),
    "config_deleted": lambda e: e.config_path.unlink(missing_ok=True),
    "config_emptied": lambda e: e.config_path.exists() and e.config_path.write_text(""),
    "config_other_format": lambda e: e.config_path.exists() and e.config_path.write_text(DECKY_V1),
    "config_binary": lambda e: e.config_path.exists() and e.config_path.write_bytes(b"\xff\xfe\x00"),
    "config_without_the_game": lambda e: e.config_path.exists() and e.config_path.write_text(DECKY_V2),
    "config_is_a_folder": lambda e: (e.config_path.unlink(missing_ok=True), e.config_path.mkdir(parents=True)),
    "library_deleted": lambda e: each(e)[0].unlink(missing_ok=True),
    "library_truncated": lambda e: each(e)[0].exists() and each(e)[0].write_bytes(b""),
    "library_replaced": lambda e: each(e)[1].exists() and each(e)[1].write_bytes(b"another build"),
    "library_is_a_link": lambda e: (each(e)[0].unlink(missing_ok=True), each(e)[0].parent.mkdir(parents=True, exist_ok=True), each(e)[0].symlink_to("/dev/null")),
    "manifest_deleted": lambda e: each(e)[2].unlink(missing_ok=True),
    "everything_deleted": lambda e: shutil.rmtree(e.home / ".local/share/panel-de-control", ignore_errors=True),
    "state_deleted": lambda e: e.manifest_path.unlink(missing_ok=True),
    "state_cut": lambda e: e.manifest_path.exists() and e.manifest_path.write_text('{"files": {"li'),
    "state_wrong_shape": lambda e: e.manifest_path.parent.mkdir(parents=True, exist_ok=True) or e.manifest_path.write_text('{"files": [], "profiles": null, "private": 3}'),
}
STARTS = ("never_installed", "installed", "older_panel", "older_panel_overwritten")


@pytest.fixture
def service(steam, fake_catalog, proc, tmp_path, monkeypatch):
    result = _service(steam, fake_catalog, proc)
    archive = payload(tmp_path / "archive", b"official")
    monkeypatch.setitem(catalog.ASSETS, catalog.LSFG_ARCHIVE, SimpleNamespace(id=catalog.LSFG_ARCHIVE))
    monkeypatch.setattr(result.cache, "ensure", lambda *args: archive)
    monkeypatch.setattr(result.cache, "unpack_again", lambda *args: archive)
    result.archive = archive
    yield result
    result.lsfg.close()


def prepare(service, start):
    engine = service.lsfg
    if start == "installed":
        service.lsfg_game(APPID, {"multiplier": 3})
    elif start.startswith("older_panel"):
        older_panel(engine, service.archive)
        if start.endswith("overwritten"):
            shared(engine, b"other", DECKY_V1)
    return engine


def works(engine, result, multiplier):
    env = result["env"]
    assert env["PDC_LOSSLESS"] == env["DISABLE_LSFGVK"] == "1" and env["LSFGVK_CONFIG"] == str(engine.config_path)
    row = next(row for row in tomllib.loads(engine.config_path.read_text())["profile"] if row["name"] == env["LSFGVK_PROFILE"])
    assert row["multiplier"] == multiplier
    for name in lsfg.LAYER_FILES[2:]:
        layer = json.loads((engine.local / lsfg.INSTALLED[name]).read_text())["layer"]
        assert layer["name"] == (lsfg.LAYER_NAME_X86 if name == lsfg.X86_MANIFEST else lsfg.LAYER_NAME) and layer["enable_environment"] == {"PDC_LOSSLESS": "1"}
        assert os.path.isfile(layer["library_path"]) and not os.path.islink(layer["library_path"])
    assert engine.status()["installed"]


@pytest.mark.parametrize("broken", BREAKS)
@pytest.mark.parametrize("start", STARTS)
def test_a_game_can_always_be_turned_on_changed_and_off(service, start, broken):
    engine = prepare(service, start)
    BREAKS[broken](engine)
    works(engine, service.lsfg_game(APPID, {"multiplier": 2}), 2)
    BREAKS[broken](engine)
    works(engine, service.lsfg_game(APPID, {"multiplier": 4}), 4)
    BREAKS[broken](engine)
    assert service.lsfg_game(APPID, None) == {"env": {}, "profile": None}
    works(engine, service.lsfg_game(APPID, {"multiplier": 3}), 3)


@pytest.mark.parametrize("broken", BREAKS)
def test_turning_a_game_off_never_needs_a_working_install(service, monkeypatch, broken):
    engine = prepare(service, "installed")
    BREAKS[broken](engine)
    monkeypatch.setattr(service.cache, "ensure", lambda *args: pytest.fail("turning off must not download"))
    assert service.lsfg_game(APPID, None)["env"] == {}


@pytest.mark.parametrize("config", [DECKY_V1, DECKY_V2, "[[["])
def test_nothing_of_another_tool_is_read_changed_or_removed(service, config):
    engine = service.lsfg
    shared(engine, b"other", config)
    paths = [engine.local / name for name in lsfg.LAYER_FILES] + [engine.shared_config]
    before = [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths]
    service.lsfg_game(APPID, {"multiplier": 2})
    service.lsfg_status()
    service.lsfg_game(APPID, None)
    service.lsfg_uninstall()
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths] == before


def receipt(env):
    return {"version": 1, "env": [{"name": name, "before": None, "applied": value} for name, value in env.items()],
            "wrappers": {"before": [], "applied": [], "added": []}}


def test_an_earlier_install_moves_by_itself_and_leaves_the_shared_place_once_no_game_uses_it(service, monkeypatch):
    engine = prepare(service, "older_panel")
    monkeypatch.setattr(service.cache, "ensure", lambda *args: pytest.fail("it is already on this disk"))
    service.set_launch_receipt(APPID, "lsfg", receipt({"LSFGVK_PROFILE": f"pdc-{APPID}", "LSFGVK_CONFIG": str(engine.shared_config), "DXVK_HDR": "0"}))
    status = service.lsfg_status()
    assert status["installed"] and status["version"] == "lsfg-vk-2.1.0"
    # The user's own edit moves with it.
    assert tomllib.loads(engine.config_path.read_text())["global"]["allow_fp16"] is False
    env = status["outdated_launch"][APPID]
    assert env["LSFGVK_CONFIG"] == str(engine.config_path)
    # Until Steam has the new options the game still reads the shared config, live changes included.
    service.lsfg_game(APPID, {"multiplier": 4})
    assert tomllib.loads(engine.shared_config.read_text())["profile"][0]["multiplier"] == 4
    service.set_launch_receipt(APPID, "lsfg", receipt(env))
    assert service.lsfg_status()["outdated_launch"] == {}
    assert not engine.shared_config.exists() and not any((engine.local / name).exists() for name in lsfg.LAYER_FILES)
    works(engine, service.lsfg_game(APPID, {"multiplier": 2}), 2)


def test_the_shared_place_is_kept_while_a_game_runs_or_its_launch_options_are_unknown(service, monkeypatch):
    engine = prepare(service, "older_panel")
    service.lsfg_status()
    assert engine.shared_config.exists()
    env = service.lsfg_game(APPID, {"multiplier": 2})["env"]
    service.set_launch_receipt(APPID, "lsfg", receipt(env))
    monkeypatch.setattr(service, "engine_game_running", lambda: True)
    service.lsfg_status()
    assert engine.shared_config.exists()


def test_a_config_follows_lossless_scaling_to_another_library(service):
    engine = prepare(service, "installed")
    moved = engine.home / ".local/share/Steam/steamapps/common/Lossless Scaling/lsfg-vk.dll"
    moved.parent.mkdir(parents=True, exist_ok=True)
    moved.write_bytes(b"dll")
    found = lsfg.find_dll(str(engine.home))
    assert found and engine.status()["dll"] == str(found)
    assert tomllib.loads(engine.config_path.read_text())["global"]["dll"] == str(found)


@pytest.mark.parametrize("failing", range(1, 7))
def test_a_disk_error_leaves_the_previous_install_working_and_the_next_try_succeeds(service, monkeypatch, failing):
    engine = prepare(service, "installed")
    paths = [*each(engine), engine.config_path, engine.manifest_path]
    before = [path.read_bytes() for path in paths]
    newer = payload(service.archive.parent / "newer", b"newer")
    replace, calls = os.replace, []

    def fail(source, target):
        calls.append(target)
        if len(calls) == failing:
            raise OSError("disk error")
        return replace(source, target)

    monkeypatch.setattr(lsfg.os, "replace", fail)
    if failing < 6:
        with pytest.raises(lsfg.LsfgError, match="lsfg_write_failed"):
            engine.install(newer, "lsfg-vk-2.1.1")
        assert [path.read_bytes() for path in paths] == before
    assert engine.install(newer, "lsfg-vk-2.1.1")["installed"]


def without_games(engine):
    data = json.loads(engine.manifest_path.read_text())
    engine.manifest_path.write_text(json.dumps({**data, "profiles": {}}))


def test_retiring_the_shared_install_keeps_the_layer_another_tools_config_runs_on(service):
    engine = prepare(service, "older_panel")
    engine.shared_config.write_text(DECKY_V2)
    without_games(engine)
    service.lsfg_status()
    assert engine.shared_config.read_text() == DECKY_V2
    assert all((engine.local / name).exists() for name in lsfg.LAYER_FILES)
    assert not engine.shared_left()


@pytest.mark.parametrize("config_back", [True, False])
def test_retiring_the_shared_install_gives_back_what_panel_had_set_aside(service, config_back):
    engine = prepare(service, "older_panel")
    copy = engine.manifest_path.parent / "lsfg-foreign"
    for name in lsfg.LAYER_FILES:
        path = copy / ".local" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"theirs")
    path = copy / lsfg.SHARED_CONFIG
    path.parent.mkdir(parents=True)
    path.write_text(DECKY_V2)
    if not config_back:
        engine.shared_config.write_text(DECKY_V1)
    without_games(engine)
    service.lsfg_status()
    assert all((engine.local / name).read_bytes() == b"theirs" for name in lsfg.LAYER_FILES)
    assert engine.shared_config.read_text() == (DECKY_V2 if config_back else DECKY_V1)
    assert service.lsfg_status()["foreign_backup"] is not config_back


@pytest.mark.parametrize("broken", ["fifo", "global = 3"])
def test_a_config_that_cannot_be_read_is_written_again(service, broken):
    engine = prepare(service, "installed")
    service.lsfg_game(APPID, {"multiplier": 2})
    if broken == "fifo":
        engine.config_path.unlink()
        os.mkfifo(engine.config_path)
    else:
        engine.config_path.write_text(broken)
    service.lsfg_status()
    assert tomllib.loads(engine.config_path.read_text())["profile"]


HEROIC = "com.heroicgameslauncher.hgl"


@pytest.mark.parametrize("exe,options,app", [
    ('"flatpak"', f'run {HEROIC} --no-gui "heroic://launch?appName=Quail&runner=legendary"', HEROIC),
    ("/usr/bin/flatpak", "run --branch=stable --arch=x86_64 --command=lutris net.lutris.Lutris lutris:rungameid/1", "net.lutris.Lutris"),
    ("/usr/bin/flatpak", "run --branch stable --command lutris net.lutris.Lutris lutris:rungameid/1", "net.lutris.Lutris"),
    ("/usr/bin/flatpak", "run --talk-name org.freedesktop.Notifications --filesystem /home/deck/.local/share net.lutris.Lutris", "net.lutris.Lutris"),
    (f"/var/lib/flatpak/exports/bin/{HEROIC}", "x", HEROIC),
    ("/usr/bin/flatpak", f'PDC_LOSSLESS=1 DXVK_HDR=0 %command% run {HEROIC} --no-gui "heroic://launch"', HEROIC),
    ("/usr/bin/heroic", '"heroic://launch/gog/1"', None),
    ("/home/deck/flatpak-games/run game.name.here.exe", "", None),
])
def test_the_flatpak_a_shortcut_starts(exe, options, app):
    assert launchers.flatpak_app(exe, options) == app


def test_a_script_written_by_a_launcher_names_its_flatpak(tmp_path):
    script = tmp_path / "lutris-game.sh"
    script.write_text("#!/bin/bash\nexec flatpak run net.lutris.Lutris lutris:rungameid/3\n")
    assert launchers.flatpak_app(f'"{script}"', "") == "net.lutris.Lutris"


def test_a_game_started_by_a_flatpak_gets_the_layer_inside_its_sandbox(service):
    engine = prepare(service, "installed")
    engine.set_flatpak(APPID, HEROIC)
    env = service.lsfg.set_game(APPID, "Game", {"multiplier": 3})["env"]
    data = engine.home / ".var/app" / HEROIC / "data"
    config = data / "panel-de-control/lsfg-vk/conf.toml"
    assert env["LSFGVK_CONFIG"] == str(config)
    assert env["MESA_VK_WSI_PRESENT_MODE"] == "fifo"
    assert "MESA_VK_WSI_PRESENT_MODE" not in service.lsfg.set_game(APPID, "Game", {"multiplier": 3, "hdr": False})["env"]
    assert tomllib.loads(config.read_text())["profile"][0]["multiplier"] == 3
    log = data / "panel-de-control/lsfg-vk/runtime.log"
    assert tomllib.loads(config.read_text())["global"]["log_file"] == str(log)
    start = service.session_lsfg_cursor(APPID)
    log.write_text(f"Using profile with name 'pdc-{APPID}'\n")
    assert service.session_lsfg_window(APPID, start, service.session_lsfg_cursor(APPID))["profile_selected"] is True
    assert engine.report()["flatpak_logs"][HEROIC]["lines"]
    for name in ("", ".x86"):
        layer = json.loads((data / f"vulkan/implicit_layer.d/VkLayer_PDC_lossless{name}.json").read_text())["layer"]
        assert layer["library_path"].startswith(str(data)) and os.path.isfile(layer["library_path"])
    # Deleted, damaged or outdated: the next read puts it back.
    config.unlink()
    (data / "panel-de-control/lsfg-vk/liblsfg-vk-layer.so").write_bytes(b"")
    engine.status()
    assert config.is_file() and (data / "panel-de-control/lsfg-vk/liblsfg-vk-layer.so").stat().st_size
    engine.uninstall()
    assert not [path for path in data.rglob("*") if path.is_file()]


def test_a_flatpak_game_an_earlier_panel_turned_on_gets_its_options_again(service, monkeypatch):
    prepare(service, "installed")
    game = str(2**31 + 5)
    service.set_launch_receipt(game, "lsfg", receipt(service.lsfg.set_game(game, "Game", {"multiplier": 2})["env"]))
    monkeypatch.setattr(service, "_find", lambda appid: SimpleNamespace(flatpak=HEROIC, shortcut=False))
    assert HEROIC in service.lsfg_status()["outdated_launch"][game]["LSFGVK_CONFIG"]


def test_a_link_left_by_the_app_never_takes_panel_out_of_its_folder(service, tmp_path):
    engine = prepare(service, "installed")
    outside = tmp_path / "outside"
    outside.mkdir()
    data = engine.home / ".var/app" / HEROIC / "data"
    data.mkdir(parents=True)
    (data / "vulkan").symlink_to(outside, target_is_directory=True)
    engine.set_flatpak(APPID, HEROIC)
    with pytest.raises(lsfg.LsfgError):
        engine.set_game(APPID, "Game", {"multiplier": 2})
    assert not list(outside.iterdir()) and engine.status()["profiles"][APPID]["multiplier"] == 3


def test_a_full_disk_leaves_the_game_as_it_was(service, monkeypatch):
    engine = prepare(service, "installed")
    engine.set_game(APPID, "Game", {"multiplier": 2})
    monkeypatch.setattr(engine, "_write_config", lambda data: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(lsfg.LsfgError, match="lsfg_write_failed"):
        engine.set_game(APPID, "Game", {"multiplier": 4})
    assert engine._manifest()["profiles"][APPID]["multiplier"] == 2


def test_turning_a_game_on_again_finds_what_it_had(service):
    engine = prepare(service, "installed")
    engine.set_game(APPID, "Game", {"multiplier": 4, "hdr": False})
    engine.set_game(APPID, "Game", None)
    saved = engine.status()["saved_profiles"][APPID]
    assert saved["multiplier"] == 4 and engine.set_game(APPID, "Game", saved)["env"]["DXVK_HDR"] == "0"


@pytest.mark.parametrize("name", ["share/vulkan/implicit_layer.d/VkLayer_PDC_lossless.json", "share/panel-de-control/lsfg-vk/liblsfg-vk-layer.so"])
def test_a_file_of_the_layer_gone_never_stops_a_game_started_by_a_flatpak(service, name):
    engine = prepare(service, "installed")
    engine.set_flatpak(APPID, HEROIC)
    engine.set_game(APPID, "Game", {"multiplier": 2})
    (engine.local / name).unlink()
    assert not engine.status()["installed"]
    assert engine.set_game(APPID, "Game", None)["env"] == {}


def test_a_broken_flatpak_never_stops_the_games_of_another(service):
    engine = prepare(service, "installed")
    (engine.home / ".var/app").mkdir(parents=True)
    (engine.home / ".var/app" / HEROIC).write_text("not a folder")
    engine.set_flatpak("7", HEROIC)
    engine.set_flatpak(APPID, "net.lutris.Lutris")
    engine.set_game("7", "Other", None)
    assert engine.set_game(APPID, "Game", {"multiplier": 2})["env"]
    assert engine.report()["flatpak_errors"].keys() == {HEROIC}


def test_games_the_user_added_to_an_earlier_panels_config_stay_working(service, monkeypatch):
    engine = prepare(service, "older_panel")
    monkeypatch.setattr(service.cache, "ensure", lambda *args: pytest.fail("it is already on this disk"))
    with engine.shared_config.open("a") as config:
        config.write('\n[[ profile ]]\nname = "Mine"\nactive_in = ["mine.exe"]\nmultiplier = 4\n')
    service.set_launch_receipt(APPID, "lsfg", receipt({"LSFGVK_PROFILE": f"pdc-{APPID}", "LSFGVK_CONFIG": str(engine.shared_config), "DXVK_HDR": "0"}))
    env = service.lsfg_status()["outdated_launch"][APPID]
    service.lsfg_game(APPID, {"multiplier": 4})
    service.set_launch_receipt(APPID, "lsfg", receipt(env))
    service.lsfg_status()
    config = tomllib.loads(engine.shared_config.read_text())
    assert [(row["name"], row["multiplier"]) for row in config["profile"]] == [("Mine", 4)]
    assert config["global"] and not engine.shared_config.read_text().startswith(lsfg.MARKER)
    # They run on the layer Panel had put there.
    assert all((engine.local / name).is_file() for name in lsfg.LAYER_FILES)
    works(engine, service.lsfg_game(APPID, {"multiplier": 2}), 2)


def test_a_folder_where_the_config_goes_is_set_aside_whole(service):
    engine = prepare(service, "installed")
    engine.config_path.unlink()
    engine.config_path.mkdir()
    (engine.config_path / "mine").write_text("x")
    service.lsfg_status()
    assert engine.config_path.is_file()
    assert [path.read_text() for path in engine.config_path.parent.glob("conf.toml.before-panel-*/mine")] == ["x"]


@pytest.mark.parametrize("key", ["multiplier", "model", "flow_scale"])
def test_a_config_that_says_something_else_is_written_again(service, key):
    engine = prepare(service, "installed")
    text = engine.config_path.read_text()
    changed = "\n".join(f"{key} = 1" if row.startswith(key) else row for row in text.splitlines())
    engine.config_path.write_text(changed)
    assert changed != text.rstrip()
    service.lsfg_status()
    assert engine.config_path.read_text() == text


def test_turning_a_game_off_is_only_done_once_saved(service, monkeypatch):
    engine = prepare(service, "installed")
    with monkeypatch.context() as full:
        full.setattr(engine, "_save", lambda data: (_ for _ in ()).throw(OSError(28, "no space")))
        with pytest.raises(UpscalerError, match="lsfg_write_failed"):
            service.lsfg_game(APPID, None)
    assert APPID in service.lsfg_status()["profiles"]
    assert service.lsfg_game(APPID, None)["env"] == {}


@pytest.mark.parametrize("cut", [False, True])
def test_the_two_architectures_never_share_a_layer_name(service, monkeypatch, cut):
    # Vulkan's loader drops the second layer of a name: with the 32-bit one read first, 64-bit programs got none.
    engine = prepare(service, "installed")
    engine.set_flatpak(APPID, HEROIC)
    engine.set_game(APPID, "Game", {"multiplier": 2})
    places = [engine.local / "share", engine.home / ".var/app" / HEROIC / "data"]
    manifests = [[folder / f"vulkan/implicit_layer.d/VkLayer_PDC_lossless{arch}.json" for arch in ("", ".x86")] for folder in places]

    def names():
        return [[json.loads(path.read_text())["layer"]["name"] for path in pair] for pair in manifests]

    assert all(len(set(pair)) == 2 for pair in names())
    # As 0.121.0 left it: the next read puts it right, without a download.
    path = manifests[0][1]
    old = json.loads(path.read_text())
    old["layer"]["name"] = lsfg.LAYER_NAME
    for _, x86 in manifests:
        x86.write_text(json.dumps(old, indent=2))
    state = json.loads(engine.manifest_path.read_text())
    state["private"][lsfg.X86_MANIFEST] = hashlib.sha256(path.read_bytes()).hexdigest()
    engine.manifest_path.write_text(json.dumps(state))
    if cut:
        with monkeypatch.context() as full:
            full.setattr(engine, "_save", lambda data: (_ for _ in ()).throw(OSError(28, "No space left on device")))
            engine.status()
    assert engine.status()["installed"]
    assert all(len(set(pair)) == 2 for pair in names())


def test_a_32_bit_layer_the_user_renamed_keeps_its_name(service):
    engine = prepare(service, "installed")
    path = engine.local / "share/vulkan/implicit_layer.d/VkLayer_PDC_lossless.x86.json"
    manifest = json.loads(path.read_text())
    manifest["layer"]["name"] = lsfg.LAYER_NAME
    state = json.loads(engine.manifest_path.read_text())
    state["private"][lsfg.X86_MANIFEST] = hashlib.sha256(json.dumps(manifest, indent=2).encode()).hexdigest()
    engine.manifest_path.write_text(json.dumps(state))
    manifest["layer"]["name"] = "VK_LAYER_custom"
    path.write_text(json.dumps(manifest, indent=2))
    engine.status()
    assert json.loads(path.read_text())["layer"]["name"] == "VK_LAYER_custom"

