"""Identify a Proton installation without retaining paths or command lines."""

import os
import re
import stat
from pathlib import Path

from . import games

# Local Steam game builds verified in play. A moving Steam channel is not a version pin.
_STABLE = ("proton_11", "Proton 11.0", "proton-11.0-3-x86_64", "Proton 11.0-3")
_EXPERIMENTAL = ("proton_experimental", "Proton - Experimental", "experimental-11.0-20261209-x86_64",
                 "Proton Experimental · 2026-12-09")
_TESTED = {
    ("1174180", "13773296"): _EXPERIMENTAL,
    ("2050650", "22377325"): _EXPERIMENTAL,
    ("582010", "15539686"): _STABLE,
    ("12210", "14009960"): _STABLE,
    ("1790600", "26908194"): _STABLE,
    ("2186680", "27392449"): _STABLE,
    ("1151640", "8040161"): _STABLE,
    ("1984270", "23514637"): _STABLE,
    ("1245620", "25827938"): _STABLE,
}


def tested(home: str, installed: games.Installed) -> dict | None:
    record = _TESTED.get((installed.appid, installed.build_id))
    if not record or installed.native or installed.shortcut or installed.launcher:
        return None
    tool, folder, build, label = record
    roots = [library / "steamapps/common" / folder for library in games.library_paths(home)]
    found = [root for root in roots if (root / "proton").is_file()]
    available = len(found) == 1 and (describe(found[0]) or {}).get("build") == build
    return {"tool": tool, "label": label, "available": available}


def describe(root: Path) -> dict | None:
    if not root.is_absolute() or ".." in root.parts or root.parent.name not in ("common", "compatibilitytools.d"):
        return None
    if not re.fullmatch(r"(?:GE-)?Proton[\w. ()+-]{0,64}", root.name, re.I):
        return None
    result = {"tool": root.name}
    try:
        with open(root / "version", "rb", opener=lambda p, flags: os.open(
                p, flags | os.O_NONBLOCK | os.O_NOFOLLOW)) as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return result
            line = stream.read(128).decode("ascii").strip()
    except (OSError, ValueError):
        return result
    match = re.fullmatch(r"(?:\d+ )?((?:experimental|proton|GE-Proton|hotfix|bleeding-edge)[\w.+-]{1,80})", line, re.I)
    if match:
        result["build"] = match[1]
    return result


def from_prefix(compat: Path) -> dict | None:
    # config_info records the fonts directory, not the build at the time of launch.
    try:
        with (compat / "config_info").open("rb") as stream:
            stream.readline(128)
            fonts = stream.readline(4096).decode().strip()
    except (OSError, ValueError):
        return None
    suffix = "/files/share/fonts/"
    return describe(Path(fonts[:-len(suffix)])) if fonts.endswith(suffix) else None


def from_command(argv: tuple[str, ...]) -> dict | None:
    for script, verb in zip(argv, argv[1:]):
        if script.endswith("/proton") and verb in ("waitforexitandrun", "run"):
            return describe(Path(script).parent)
    return None
