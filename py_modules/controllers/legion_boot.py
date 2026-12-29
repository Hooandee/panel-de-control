"""One early-boot recovery for a lost Legion Go 2 InputPlumber composite."""
import asyncio
from pathlib import Path

from controllers.dbus import SVC, _run
from game_force_close import process_table

BASE = "/org/shadowblip/InputPlumber"


def _failed_discovery(log):
    # A disconnect alone also happens on healthy boots. The second detection
    # must itself have stopped, followed by exhausted udev retries.
    current = log.rsplit("Starting InputPlumber v", 1)[-1]
    detections = current.rsplit("Detected Legion Go 2 Controller", 2)
    if len(detections) != 3:
        return False
    _, first, second = detections
    lost = first.partition("hid_read_timeout: unexpected poll error (device disconnected)")[2]
    return ("CompositeDevice stopped:" in lost
            and "after 80 attempts" in second.partition("CompositeDevice stopped:")[2])


def _gamepad_mode(root):
    for vendor in root.glob("*/idVendor"):
        if vendor.read_text().strip() == "17ef" and vendor.with_name("idProduct").read_text().strip() == "61eb":
            return True
    return False


def _tree(run):
    result = run(["busctl", "tree", "--list", SVC], timeout=2)
    if not result or result.returncode or BASE + "/Manager" not in result.stdout.splitlines():
        return "unknown"
    composite = BASE + "/CompositeDevice" in result.stdout
    if composite and BASE + "/devices/target/gamepad" in result.stdout:
        return "present"
    if composite or BASE + "/devices/target/" in result.stdout:
        return "partial"
    return "absent"


async def recover(allowed, *, run=_run, usb_root=Path("/sys/bus/usb/devices"),
                  marker=Path("/run/pdc-legion-controller-attempt"), delay=3):
    def check():
        if not allowed() or marker.exists() or not _gamepad_mode(usb_root):
            return "skipped"
        state = _tree(run)
        if state != "absent":
            return state
        log = run(["journalctl", "-b", "-u", "inputplumber.service", "-n", "200",
                   "--no-pager", "-o", "cat"], timeout=3)
        if not log or log.returncode or not _failed_discovery(log.stdout):
            return "unconfirmed"
        return "missing"

    def restart():
        processes = process_table()
        if not processes or any("SteamLaunch" in p.argv for p in processes.values()):
            return "game_or_unknown"
        if not _gamepad_mode(usb_root) or _tree(run) != "absent" or not allowed():
            return "skipped"
        marker.touch(exist_ok=False)
        result = run(["systemctl", "try-restart", "inputplumber.service"], timeout=8)
        return "requested" if result and not result.returncode else "restart_failed"

    for _ in range(10):
        state = await asyncio.to_thread(check)
        if state == "missing":
            break
        if state not in ("unconfirmed", "partial", "unknown"):
            return state
        await asyncio.sleep(2 * delay)
    else:
        return state
    await asyncio.sleep(delay)
    result = await asyncio.to_thread(restart)
    if result != "requested":
        return result
    for _ in range(4):
        await asyncio.sleep(delay)
        if await asyncio.to_thread(_tree, run) == "present":
            return "composite_returned"
    return "not_verified"
