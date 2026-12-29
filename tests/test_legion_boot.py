import asyncio
from types import SimpleNamespace

import pytest

from controllers import legion_boot


# InputPlumber 0.78.0, 83N0. The final detection after resume is not a failure.
DETECTED = "Detected Legion Go 2 Controller"
FAILED = """Detected Legion Go 2 Controller
Failed running device hidraw://hidraw1: "InputError occurred running source device: hidapi error: hid_read_timeout: unexpected poll error (device disconnected)"
CompositeDevice stopped: /org/shadowblip/InputPlumber/CompositeDevice0
Detected Legion Go 2 Controller
CompositeDevice stopped: /org/shadowblip/InputPlumber/CompositeDevice0
Unable to create initialized UdevDevice for /dev/input/event17 after 80 attempts.
Unable to create initialized UdevDevice for /dev/input/js1 after 80 attempts."""
MANAGER = "/org/shadowblip/InputPlumber/Manager\n"
READY = (MANAGER + "/org/shadowblip/InputPlumber/CompositeDevice0\n"
         "/org/shadowblip/InputPlumber/devices/target/gamepad1\n")


def replay(tmp_path, trees, journal=FAILED, product="61eb", allowed=lambda: True):
    usb = tmp_path / "3-1"
    usb.mkdir(exist_ok=True)
    (usb / "idVendor").write_text("17ef\n")
    (usb / "idProduct").write_text(product + "\n")
    restarts = []
    last_tree = trees[-1]
    trees = iter(trees)

    def run(args, timeout):
        if args[0] == "journalctl":
            output = journal if isinstance(journal, str) else next(journal)
        elif args[0] == "busctl":
            output = next(trees, last_tree)
        elif args[0] == "systemctl":
            restarts.append(args)
            output = ""
        else:
            raise AssertionError(args)
        return SimpleNamespace(returncode=0, stdout=output)

    result = asyncio.run(legion_boot.recover(allowed, run=run, usb_root=tmp_path,
                                            marker=tmp_path / "attempt", delay=0))
    return result, restarts


@pytest.fixture(autouse=True)
def steam_idle(monkeypatch):
    monkeypatch.setattr(legion_boot, "process_table", lambda: {1: SimpleNamespace(argv=("steam",))})


def test_missing_composite_after_failed_rediscovery(tmp_path):
    log = iter([FAILED.split("Unable")[0], FAILED])
    partial = MANAGER + "/org/shadowblip/InputPlumber/CompositeDevice0\n"
    result, calls = replay(tmp_path, [partial, MANAGER, MANAGER, MANAGER, MANAGER, READY], log)
    assert calls == [["systemctl", "try-restart", "inputplumber.service"]]
    assert result == "composite_returned"


@pytest.mark.parametrize("trees,journal,product", [
    ([READY], FAILED, "61eb"),
    ([MANAGER, READY], FAILED, "61eb"),
    ([MANAGER], FAILED + "\n" + DETECTED, "61eb"),
    ([MANAGER], FAILED.split("Unable")[0], "61eb"),
    ([MANAGER], FAILED.removeprefix(DETECTED), "61eb"),
    ([MANAGER], FAILED, "61ee"),
    ([""], FAILED, "61eb"),
    ([MANAGER + "/org/shadowblip/InputPlumber/CompositeDevice0\n"], FAILED, "61eb"),
])
def test_no_restart_if_recovered_ambiguous_or_fps(tmp_path, trees, journal, product):
    assert not replay(tmp_path, trees, journal, product)[1]


def test_game_started_during_check(tmp_path, monkeypatch):
    monkeypatch.setattr(legion_boot, "process_table", lambda: {2: SimpleNamespace(argv=("reaper", "SteamLaunch"))})
    assert not replay(tmp_path, [MANAGER])[1]


def test_no_repeat_when_service_does_not_restore_gamepad(tmp_path):
    result, calls = replay(tmp_path, [MANAGER, MANAGER, MANAGER])
    assert result == "not_verified" and len(calls) == 1
    assert not replay(tmp_path, [MANAGER])[1]
