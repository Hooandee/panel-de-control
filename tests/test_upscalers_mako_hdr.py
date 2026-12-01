import hashlib
import os
import time
from pathlib import Path

import pytest
from test_upscalers_mako import setup, write
from test_upscalers_mako_update import release
from upscalers import mako

LEGACY = "# Managed by Panel de Control\n"
VALID = LEGACY + "version=1\ndisable_hdr_exposure=1\n"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def legacy_profile(manager, appid="123"):
    launch = manager.set_game(appid, "game", {})
    launcher = Path(launch["env"]["MAKO_LAUNCH_CONFIG"])
    launcher.write_text(LEGACY)
    state = manager._state()
    state["profiles"][appid]["launcher_hash"] = sha(LEGACY)
    manager._save(state)
    return launcher


def test_new_profile_writes_a_launcher_conf_mako_launch_accepts(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launch = manager.set_game("123", "game", {})
    launcher = Path(launch["env"]["MAKO_LAUNCH_CONFIG"])
    assert launcher.read_text() == VALID
    assert manager._state()["profiles"]["123"]["launcher_hash"] == sha(VALID)
    assert manager.launcher_summary() == {"valid": 1, "legacy": 0, "edited": 0, "missing": 0}


def test_legacy_launcher_is_migrated_with_a_coherent_receipt(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launcher = legacy_profile(manager)
    assert manager.launcher_summary()["legacy"] == 1
    assert manager.migrate_launchers() == 1
    assert launcher.read_text() == VALID
    assert manager._state()["profiles"]["123"]["launcher_hash"] == sha(VALID)
    assert manager.migrate_launchers() == 0
    manager.set_game("123", "game", {"multiplier": 3})
    assert manager.status()["profiles"]["123"]["multiplier"] == 3


def test_migrated_profile_survives_a_mako_update(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launcher = legacy_profile(manager)
    manager.migrate_launchers()
    next_cache, asset = release(manager)
    assert manager.install(next_cache, asset=asset, version="4.6.1")["version"] == "4.6.1"
    assert launcher.read_text() == VALID


def test_legacy_launcher_without_migration_still_saves_and_updates(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launcher = legacy_profile(manager)
    next_cache, asset = release(manager)
    manager.install(next_cache, asset=asset, version="4.6.1")
    manager.set_game("123", "game", {"multiplier": 4})
    assert launcher.read_text() == VALID


def test_half_finished_migration_only_updates_the_hash(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launcher = legacy_profile(manager)
    launcher.write_text(VALID)
    assert manager.migrate_launchers() == 0
    assert manager._state()["profiles"]["123"]["launcher_hash"] == sha(VALID)
    assert manager.set_game("123", "game", {"multiplier": 3})["profile"]["multiplier"] == 3


def test_hand_edited_launcher_is_never_overwritten(setup):
    manager, cache, _, _ = setup
    manager.install(cache)
    launcher = legacy_profile(manager)
    launcher.write_text("version=1\ndisable_hdr_exposure=0\n")
    assert manager.migrate_launchers() == 0
    assert launcher.read_text() == "version=1\ndisable_hdr_exposure=0\n"
    assert manager.launcher_summary()["edited"] == 1
    with pytest.raises(mako.MakoError, match="mako_conflict"):
        manager.set_game("123", "game", {"multiplier": 4})
    assert launcher.read_text() == "version=1\ndisable_hdr_exposure=0\n"


def test_foreign_hdr_from_the_official_wrapper(setup):
    manager, _, _, _ = setup
    assert manager.status()["foreign_hdr"] is False
    wrapper = write(manager.home / ".local/bin/mako-run",
                    b"#!/bin/bash\nexport MAKO_DISABLE_HDR_EXPOSURE=0\nexport DXVK_HDR=1\nexec \"$@\"\n")
    status = manager.status()
    assert (status["foreign_hdr"], status["foreign_hdr_source"]) == (True, "wrapper")
    wrapper.write_bytes(b"#!/bin/bash\nexport MAKO_DISABLE_HDR_EXPOSURE=1\nunset DXVK_HDR\nexec \"$@\"\n")
    assert manager.status()["foreign_hdr"] is False


OFFICIAL_WRAPPER = b"""#!/bin/bash
mako_wrapper_profile="${MAKO_PROFILE:-}"
case "$mako_wrapper_profile" in
    'Default')
        export MAKO_DISABLE_HDR_EXPOSURE=1
        unset DXVK_HDR
        ;;
    'FFXV')
        export MAKO_DISABLE_HDR_EXPOSURE=0
        export DXVK_HDR=1
        ;;
    *)
        export MAKO_DISABLE_HDR_EXPOSURE=1
        unset DXVK_HDR
        ;;
esac
exec "$@"
"""


def test_foreign_hdr_in_any_profile_branch_of_the_official_wrapper(setup):
    manager, _, _, _ = setup
    write(manager.home / ".local/bin/mako-run", OFFICIAL_WRAPPER)
    assert manager.status()["foreign_hdr_source"] == "wrapper"
    write(manager.home / ".local/bin/mako-run", OFFICIAL_WRAPPER.replace(b"=0", b"=1"))
    assert manager.status()["foreign_hdr"] is False


def test_launcher_conf_parser_splits_on_newlines_only(setup):
    manager, _, _, _ = setup
    write(manager.home / ".config/mako-render/launcher.conf", b"version=1\r\n\x0bdisable_hdr_exposure=0\r\n")
    assert manager.status()["foreign_hdr"] is False
    write(manager.home / ".config/mako-render/launcher.conf", b"  version=1 \r\n\tdisable_hdr_exposure=0\r\n")
    assert manager.status()["foreign_hdr"] is True


def test_launcher_conf_ignores_the_process_environment(setup, monkeypatch, tmp_path):
    manager, _, _, _ = setup
    other = manager.home / "elsewhere"
    write(other / "mako-render/launcher.conf", b"version=1\ndisable_hdr_exposure=0\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(other))
    assert manager.status()["foreign_hdr"] is False


@pytest.mark.parametrize("content,expected", [
    ("version=1\ndisable_hdr_exposure=0\n", True),
    ("# note\nversion=1\ndisable_hdr_exposure=1\n", False),
    ("disable_hdr_exposure=0\n", False),
    ("version=1\ndisable_hdr_exposure=0\nunknown=1\n", False),
    ("version=1\ndisable_hdr_exposure=0\ndisable_hdr_exposure=1\n", False),
])
def test_foreign_hdr_from_the_user_launcher_conf(setup, content, expected):
    manager, _, _, _ = setup
    write(manager.home / ".config/mako-render/launcher.conf", content.encode())
    status = manager.status()
    assert status["foreign_hdr"] is expected
    assert status["foreign_hdr_source"] == ("launcher_conf" if expected else None)


def test_foreign_hdr_reads_are_bounded(setup):
    manager, _, _, _ = setup
    write(manager.home / ".local/bin/mako-run", b"#" * (mako.MAX_PROBE * 2) + b"\nexport MAKO_DISABLE_HDR_EXPOSURE=0\n")
    assert manager.status()["foreign_hdr"] is False


SDR = ("[2026-12-01 23:07:56] MAKO Renderer: swapchain colour pipeline: format=44; color-space=0; mode=sdr-8-bit; "
       "source=application; transport=rgba8-32-bit; frame-generation=supported")
POLICY = "[2026-12-01 23:07:53] MAKO Renderer: presentation policy: gamescope_wsi=isolated; hdr_exposure=disabled; gamescope_process_hint=present"
INVALID = ("[2026-12-01 23:07:51] mako-launch: ignoring invalid launcher configuration: "
           "/home/deck/.config/panel-de-control/mako/637650/launcher.conf")
HDR = ("[2026-12-01 23:09:10] MAKO Renderer: swapchain colour pipeline: format=64; color-space=1000104008; "
       "mode=hdr10-pq; source=gamescope-normalized; transport=packed-hdr10-32-bit; frame-generation=supported")


def console(manager, *lines):
    path = manager.home / ".local/share/Steam/logs/console-linux.txt"
    write(path, ("noise line\n" + "\n".join(lines) + "\n").encode())
    return path


def epoch(text):
    return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S"))


def test_console_state_reads_the_session_lines(setup):
    manager, _, _, _ = setup
    path = console(manager, POLICY, SDR)
    os.utime(path, (epoch("2026-12-01 23:07:57"),) * 2)
    assert manager.console_state(epoch("2026-12-01 23:07:50")) == {"swapchain_mode": "sdr-8-bit", "hdr_exposure": "disabled"}


def test_console_state_flags_an_ignored_launcher_and_skips_older_sessions(setup):
    manager, _, _, _ = setup
    path = console(manager, INVALID, POLICY, SDR, HDR)
    os.utime(path, (epoch("2026-12-01 23:09:11"),) * 2)
    assert manager.console_state(epoch("2026-12-01 23:07:50")) == {
        "swapchain_mode": "hdr10-pq", "hdr_exposure": "disabled", "launcher_conf_ignored": True}
    assert manager.console_state(epoch("2026-12-01 23:09:00")) == {"swapchain_mode": "hdr10-pq"}
    assert manager.console_state(epoch("2026-12-01 23:30:00")) == {}


def test_console_state_tolerates_a_timezone_skew_and_a_missing_log(setup):
    manager, _, _, _ = setup
    assert manager.console_state(0) == {}
    path = console(manager, POLICY, SDR)
    os.utime(path, (epoch("2026-12-01 23:07:57") + 7200,) * 2)
    assert manager.console_state(epoch("2026-12-01 23:07:50") + 7200)["swapchain_mode"] == "sdr-8-bit"


def test_console_state_ignores_symlinks_and_reads_only_the_tail(setup):
    manager, _, _, _ = setup
    path = console(manager, POLICY, SDR)
    path.rename(path.with_name("real.txt"))
    path.symlink_to(path.with_name("real.txt"))
    assert manager.console_state(0) == {}
    path.unlink()
    write(path, (SDR + "\n").encode() + b"x\n" * mako.CONSOLE_TAIL)
    assert manager.console_state(0) == {}
