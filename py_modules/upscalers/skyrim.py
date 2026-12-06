"""Read-only status for Skyrim SE's manually installed Community Shaders Upscaling."""

import os
import re
from pathlib import Path

from . import game_config, games, pe

APPID = "489830"
_LOG_DIRECTORY = Path("Documents/My Games/Skyrim Special Edition/SKSE")
_FEATURE = Path("Data/Shaders/Features/Upscaling.ini")
_PLUGINS = Path("Data/SKSE/Plugins")
_SKSE_HEADER = re.compile(rb"SKSE64 runtime: initialize \(version = [\d.]+ ([A-Fa-f0-9]{8}) ([A-Fa-f0-9]{16}),")
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)\.(\d+)")
_EXE = "SkyrimSE.exe"
_FILETIME_EPOCH = 11644473600


def _process_start(proc: Path, root: Path, prefix: Path) -> float | None:
    try:
        boot = next(int(line.split()[1]) for line in (proc / "stat").read_text().splitlines() if line.startswith("btime "))
        ticks_per_second = os.sysconf("SC_CLK_TCK")
        executable = os.fsencode((root / _EXE).resolve())
        wine_prefix = os.fsencode(prefix.resolve())
        starts = []
        for pid in proc.iterdir():
            if not pid.name.isdecimal():
                continue
            try:
                command = games._regular_bytes(pid / "cmdline", 8192).split(b"\0", 1)[0]
                if command.replace(b"\\", b"/").rsplit(b"/", 1)[-1].lower() != os.fsencode(_EXE.lower()):
                    continue
                environment = games._regular_bytes(pid / "environ", 128 * 1024).split(b"\0")
                prefix_value = next((item.partition(b"=")[2] for item in environment if item.startswith(b"WINEPREFIX=")), b"")
                if not prefix_value or os.path.realpath(prefix_value) != wine_prefix:
                    continue
                with (pid / "maps").open("rb") as mappings:
                    if not any(line.rstrip().endswith(b" " + executable) for line in mappings):
                        continue
                fields = (pid / "stat").read_text().rsplit(")", 1)[1].split()
                starts.append(boot + int(fields[19]) / ticks_per_second)
            except (OSError, ValueError, UnicodeError, IndexError):
                continue
        return max(starts, default=None)
    except (OSError, ValueError, StopIteration, IndexError):
        return None


def _loaded(logs: Path, started: float, runtime: tuple[int, ...]) -> bool:
    skse = logs / "skse64.log"
    shaders = logs / "CommunityShaders.log"
    try:
        raw = games._regular_bytes(skse, 256 * 1024, nofollow=True)
        header = _SKSE_HEADER.match(raw)
        if not header:
            return False
        major, minor, build, revision = runtime
        if int(header[1], 16) != (major << 24 | minor << 16 | build << 4 | revision):
            return False
        # SKSE writes a Windows FILETIME in its header even when log mtimes have changed.
        launched = int(header[2], 16) / 10_000_000 - _FILETIME_EPOCH
        if launched < started or shaders.stat().st_mtime < launched:
            return False
        for dll in (b"CommunityShaders.dll", b"EngineFixes.dll"):
            if not re.search(rb"^plugin " + re.escape(dll) + rb" [^\r\n]+ loaded correctly \(handle ", raw, re.MULTILINE):
                return False
        return b"[Upscaling] Installed hooks" in games._regular_bytes(shaders, 512 * 1024, nofollow=True)
    except OSError:
        return False


def status(home: str, installed: games.Installed, proc: str) -> dict | None:
    if installed.appid != APPID or installed.shortcut or installed.native:
        return None
    root = installed.root
    state = {"status": "missing", "missing_dependencies": [], "running": False}
    if not (root / _FEATURE).is_file():
        return state
    state["status"] = "not_loaded"
    match = _VERSION.fullmatch(pe.fixed_file_version(str(root / _EXE)))
    runtime = tuple(map(int, match.groups())) if match else ()
    required = {
        "community_shaders": (root / _PLUGINS / "CommunityShaders.dll",),
        "engine_fixes": (root / _PLUGINS / "EngineFixes.dll",),
        "skse": (root / "skse64_loader.exe",),
    }
    if runtime:
        required["skse"] += (root / ("skse64_" + "_".join(match.groups()[:3]) + ".dll"),)
        required["address_library"] = (root / _PLUGINS / ("versionlib-" + "-".join(match.groups()) + ".bin"),)
    missing = [name for name, paths in required.items() if not all(path.is_file() for path in paths)]
    state["missing_dependencies"] = missing if runtime else [*missing, "runtime"]
    user = game_config.prefix_user(home, installed)
    if user is not None:
        started = _process_start(Path(proc), root, user.parents[2])
        state["running"] = started is not None
        if started is not None and not state["missing_dependencies"] and _loaded(user / _LOG_DIRECTORY, started, runtime):
            state["status"] = "loaded"
    return state
