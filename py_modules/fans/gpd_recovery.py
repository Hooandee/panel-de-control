"""Load ``gpd_fan`` on the GPD models whose kernel does not bind it by itself."""

import glob
import os
import subprocess
import time

from device_quirks import gpd_fan_board, is_gpd_win_mini_2025


_HWMON = "sys/class/hwmon"
_CHIP_NAME = "gpdfan"
_REQUIRED_NODES = ("fan1_input", "pwm1", "pwm1_enable")
_MAX_PLAUSIBLE_RPM = 10000
RECOVERY_KEYS = frozenset({"gpd_win_mini_2025", "gpd_win_4", "gpd_win_max_3"})


def _read(path: str) -> str:
    try:
        with open(path) as handle:
            return handle.read().strip()
    except OSError:
        return ""


def reads_garbage(directory: str, forced_board: bool = False) -> bool:
    """`gpd_fan` loaded for another board reads the wrong EC registers, such as 65535 rpm.
    On a board the driver doesn't list, no number at all proves just as little."""
    if _read(os.path.join(directory, "name")) != _CHIP_NAME:
        return False
    rpm = _read(os.path.join(directory, "fan1_input"))
    return int(rpm) > _MAX_PLAUSIBLE_RPM if rpm.isdecimal() else forced_board


def gpdfan_abi_complete(root: str = "/", forced_board: bool = False) -> bool:
    pattern = os.path.join(root, _HWMON, "hwmon*")
    for directory in sorted(glob.glob(pattern)):
        if _read(os.path.join(directory, "name")) != _CHIP_NAME or reads_garbage(directory, forced_board):
            continue
        if all(os.path.exists(os.path.join(directory, node)) for node in _REQUIRED_NODES):
            return True
    return False


def _default_run(command: list[str]):
    from controllers.detect import clean_env, resolve_bin

    argv = [resolve_bin(command[0]), *command[1:]]
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=10,
        env=clean_env(),
    )


def _wait_for_abi(check, *, timeout: float = 1.0, interval: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(interval)
    return check()


def ensure_gpd_fan(
    device,
    *,
    root: str = "/",
    run=_default_run,
    wait_for_abi=_wait_for_abi,
) -> dict:
    """Try once and return bounded diagnostics without process output."""
    outcome = {
        "eligible": False,
        "board": None,
        "abi_before": False,
        "attempted": False,
        "exit": None,
        "error": None,
        "abi_after": False,
    }
    board = outcome["board"] = gpd_fan_board(device, root)
    outcome["eligible"] = (
        board is not None
        or getattr(device, "key", None) == "gpd_win_4"
        or is_gpd_win_mini_2025(device, root)
    )
    if not outcome["eligible"]:
        return outcome

    def usable() -> bool:
        return gpdfan_abi_complete(root, forced_board=board is not None)

    outcome["abi_before"] = usable()
    if outcome["abi_before"]:
        outcome["abi_after"] = True
        return outcome

    # modprobe also succeeds, ignoring the board, when the module is already there.
    already_loaded = os.path.isdir(os.path.join(root, "sys/module/gpd_fan"))
    outcome["attempted"] = True
    try:
        result = run(["modprobe", "gpd_fan", *([f"gpd_fan_board={board}"] if board else [])])
        outcome["exit"] = int(getattr(result, "returncode", 0) or 0)
        if outcome["exit"] == 0 and not wait_for_abi(usable):
            if already_loaded:
                outcome["error"] = "already_loaded"
            elif board:
                outcome["error"] = "unusable_board"
                run(["modprobe", "-r", "gpd_fan"])
    except Exception as exc:  # noqa: BLE001 — recovery must never break plugin load
        outcome["error"] = type(exc).__name__

    outcome["abi_after"] = usable()
    return outcome
