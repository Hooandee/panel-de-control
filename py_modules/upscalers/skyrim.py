"""Status and reversible settings for Skyrim SE’s Community Shaders Upscaling."""

import json
import os
import re
from pathlib import Path

from json_store import atomic_json_save

from . import game_config, games, ownership, pe

APPID = "489830"
SKSE_WRAPPER = """bash -c 'exec "${@/SkyrimSELauncher.exe/skse64_loader.exe}"' --"""
VC_DLLS = ("msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait", "vcomp140", "vcruntime140", "vcruntime140_1")
NATIVE_DLLS = (*VC_DLLS, "d3dcompiler_47")


_LOG_DIRECTORY = Path("Documents/My Games/Skyrim Special Edition/SKSE")
_FEATURE = Path("Data/Shaders/Features/Upscaling.ini")
_PLUGINS = Path("Data/SKSE/Plugins")
_SETTINGS = _PLUGINS / "CommunityShaders/SettingsUser.json"
_LITE_SETTINGS = {"upscaleMethod": 3, "qualityMode": 1}
_SKSE_HEADER = re.compile(rb"SKSE64 runtime: initialize \(version = [\d.]+ ([A-Fa-f0-9]{8}) ([A-Fa-f0-9]{16}),")
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)\.(\d+)")
_EXE = "SkyrimSE.exe"
_FILETIME_EPOCH = 11644473600


def proton_dependencies(root: Path) -> list[str]:
    """A native app-local runtime takes precedence over the Proton prefix."""
    def native(name):
        path = str(root / (name + ".dll"))
        return "" if pe.is_wine_builtin(path) else pe.fixed_file_version(path)

    required = []
    if not all(native(name) for name in VC_DLLS) or tuple(map(int, native("msvcp140").split("."))) < (14, 51):
        required.append("vcrun2022")
    if not native("d3dcompiler_47"):
        required.append("d3dcompiler_47")
    return required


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


def _dependencies(root: Path) -> tuple[tuple[int, ...], list[str]]:
    match = _VERSION.fullmatch(pe.fixed_file_version(str(root / _EXE)))
    runtime = tuple(map(int, match.groups())) if match else ()
    required = {
        "community_shaders": (root / _PLUGINS / "CommunityShaders.dll",),
        "engine_fixes": (root / _PLUGINS / "EngineFixes.dll", root / "d3dx9_42.dll"),
        "skse": (root / "skse64_loader.exe",),
    }
    if runtime:
        required["skse"] += (root / ("skse64_" + "_".join(match.groups()[:3]) + ".dll"),)
        required["address_library"] = (root / _PLUGINS / ("versionlib-" + "-".join(match.groups()) + ".bin"),)
    missing = [name for name, paths in required.items() if not all(path.is_file() for path in paths)]
    return runtime, missing if runtime else [*missing, "runtime"]


def lite_requested(build: str | None, model: str | None) -> bool:
    return build == "fsr-4.1.2-beta" and model in (None, "lite")


def can_enable(installed: games.Installed) -> bool:
    return (installed.appid == APPID and not installed.shortcut and not installed.native
            and (installed.root / _FEATURE).is_file() and not _dependencies(installed.root)[1])


def _settings(root: Path):
    root = root.resolve()
    path = root / _SETTINGS
    try:
        if path.resolve() != path or any(parent.is_symlink() for parent in (path, *path.parents) if parent.is_relative_to(root)):
            return None
        exists = path.exists()
        limit = 1024 * 1024
        raw = games._regular_bytes(path, limit, nofollow=True) if exists else b"{}"
        if len(raw) > limit:
            return None
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("Upscaling", {}), dict):
            return path, exists, data
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def settings_writable(root: Path) -> bool:
    state = _settings(root)
    if state is None:
        return False
    path, exists, data = state
    section = data.get("Upscaling", {})
    parent = next((parent for parent in path.parents if parent.is_dir()), None)
    return (all(key not in section or type(section[key]) is int for key in _LITE_SETTINGS)
            and parent is not None and os.access(parent, os.W_OK)
            and (not exists or os.access(path, os.W_OK)))


def _change(root, find, put, journal=None, *, clean=None):
    state = _settings(root)
    if state is None:
        return None
    path, exists, data = state
    section = data.get("Upscaling")
    values = data.setdefault("Upscaling", {})
    original = {key: values.get(key) for key in put}
    if find is None and any(key in values and type(values[key]) is not int for key in put):
        return None
    changes = {key: value for key, value in put.items()
               if value != original[key] and (find is None or type(original[key]) is type(find[key]) and original[key] == find[key])}
    if changes:
        undo_record = journal({"exists": exists, "section": section is not None,
                               "values": {key: original[key] for key in changes}}, changes) if journal else None
        for key, value in changes.items():
            if value is None:
                values.pop(key, None)
            else:
                values[key] = value
        if not values and clean and not clean["section"]:
            data.pop("Upscaling", None)
        try:
            if not data and clean and not clean["exists"]:
                path.unlink(missing_ok=True)
            else:
                atomic_json_save(path, data)
                ownership.own_like_ancestor(path)
        except OSError:
            if undo_record:
                undo_record()
            raise
    return {"exists": exists, "section": section is not None, "values": original}


def overridden(root: Path, receipt: dict | None) -> set[str]:
    state = _settings(root) if receipt else None
    if not receipt:
        return set()
    values = state[2].get("Upscaling", {}) if state else {}
    return set(receipt.get("skipped", ())) | {key for key in receipt["values"] if values.get(key) != _LITE_SETTINGS[key]}


def apply_settings(root: Path, journal, skip=()) -> dict | None:
    receipt = _change(root, None, {key: value for key, value in _LITE_SETTINGS.items() if key not in skip}, journal)
    return {**receipt, "skipped": sorted(skip)} if receipt is not None else None


def restore_settings(root: Path, receipt: dict, journal=None, *, expected=None) -> None:
    expected = _LITE_SETTINGS if expected is None else expected
    _change(root, expected, receipt["values"], journal, clean=receipt)


def status(home: str, installed: games.Installed, proc: str) -> dict | None:
    if installed.appid != APPID or installed.shortcut or installed.native:
        return None
    root = installed.root
    state = {"status": "missing", "missing_dependencies": [], "running": False}
    if not (root / _FEATURE).is_file():
        return state
    state["status"] = "not_loaded"
    runtime, state["missing_dependencies"] = _dependencies(root)
    user = game_config.prefix_user(home, installed)
    if user is not None:
        started = _process_start(Path(proc), root, user.parents[2])
        state["running"] = started is not None
        if started is not None and not state["missing_dependencies"] and _loaded(user / _LOG_DIRECTORY, started, runtime):
            state["status"] = "loaded"
    return state
