"""Status and reversible settings for Skyrim SE’s Community Shaders Upscaling."""

import json
import os
import re
import struct
import tempfile
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from json_store import atomic_json_save

from . import game_config, games, ini, ownership, pe

APPID = "489830"
RECIPE_RUNTIME = (1, 7, 104, 0)
FG_ROUTE = "skyrim"
FSR4_BUILD = "fsr-4.1.2-beta"
SKSE_WRAPPER = """bash -c 'exec "${@/SkyrimSELauncher.exe/skse64_loader.exe}"' --"""
VC_DLLS = ("msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait", "vcomp140", "vcruntime140", "vcruntime140_1")
MIN_VC_RUNTIME = (14, 51)
NATIVE_DLLS = (*VC_DLLS, "d3dcompiler_47")


_LOG_DIRECTORY = Path("Documents/My Games/Skyrim Special Edition/SKSE")
_FEATURE = Path("Data/Shaders/Features/Upscaling.ini")
_PLUGINS = Path("Data/SKSE/Plugins")
SETTINGS = (_PLUGINS / "CommunityShaders/SettingsUser.json").as_posix()
LIGHTING_SECTION = "Replace Original Shaders"
LIGHTING_KEY = f"{LIGHTING_SECTION}.Lighting"
LIGHTING_SETTINGS = {"Lighting": False}
_DLSS_SETTINGS = {"upscaleMethod": 3, "qualityMode": 1}
_FG_SETTINGS = {"frameGenerationMode": 1, "frameGenerationForceEnable": 1}
_WINDOW_SETTINGS = {"Display.bFull Screen": "0", "Display.bBorderless": "1"}
_PREFS = _LOG_DIRECTORY.parent / "SkyrimPrefs.ini"
_SKSE_HEADER = re.compile(rb"SKSE64 runtime: initialize \(version = [\d.]+ ([A-Fa-f0-9]{8}) ([A-Fa-f0-9]{16}),")
_SHADERS_TIME = re.compile(rb"\[(\d\d):(\d\d):(\d\d)\.(\d{3})\]")
_SHADERS_LOG_HEAD = 512 * 1024
_FG_PROXY_ATTEMPT = b"[I] [Frame Generation] Frame Generation enabled, using D3D12 proxy"
_FG_PROXY_READY = re.compile(rb"\[I\] \[DX12SwapChain\] Set color space to (?:SDR \(sRGB\)|HDR10 \(PQ/BT\.2020\))")
_FG_FAILURE = re.compile(
    rb"\[Frame Generation\] FidelityFX DLLs are not loaded, skipping proxy"
    rb"|\[FidelityFX\] Failed to (?:create (?:swap chain|frame generation) context|configure frame generation|dispatch frame generation)!"
)
_ENGINE_FIXES_RELOCATION = re.compile(
    rb"^\[([\d-]{10} [\d:.]{12})\]\[form_caching\.h[^\r\n]+\]\[I\]: installed form caching patch\r?$",
    re.MULTILINE,
)
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)\.(\d+)")
_EXE = "SkyrimSE.exe"
_PRELOADER = "d3dx9_42.dll"
_FILETIME_EPOCH = 11644473600


def _native_version(root: Path, name: str) -> str:
    path = root / (name + ".dll")
    return pe.fixed_file_version(str(path)) if path.is_file() and not path.is_symlink() and not pe.is_wine_builtin(str(path)) else ""


def vc_runtime_ready(root: Path) -> bool:
    versions = [_native_version(root, name) for name in VC_DLLS]
    return all(versions) and tuple(map(int, versions[0].split("."))) >= MIN_VC_RUNTIME


def proton_dependencies(root: Path) -> list[str]:
    """A native app-local runtime takes precedence over the Proton prefix."""
    required = []
    if not vc_runtime_ready(root):
        required.append("vcrun2022")
    if not _native_version(root, "d3dcompiler_47"):
        required.append("d3dcompiler_47")
    return required


def _running_skyrim(proc: Path, root: Path, prefix: Path) -> tuple[float, bool] | None:
    try:
        boot = next(int(line.split()[1]) for line in (proc / "stat").read_text().splitlines() if line.startswith("btime "))
        ticks_per_second = os.sysconf("SC_CLK_TCK")
        executable = os.fsencode((root / _EXE).resolve())
        preloader = os.fsencode((root / _PRELOADER).resolve())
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
                mappings = games._regular_bytes(pid / "maps", 2 * 1024 * 1024)
                matching = [fields for line in mappings.split(b"\n")[:-1]
                            if len(fields := line.split(None, 5)) == 6 and fields[5] in (executable, preloader)]
                if not any(fields[5] == executable for fields in matching):
                    continue
                mapped_preloader = any(fields[5] == preloader and b"x" in fields[1] for fields in matching)
                fields = (pid / "stat").read_text().rsplit(")", 1)[1].split()
                starts.append((boot + int(fields[19]) / ticks_per_second, mapped_preloader))
            except (OSError, ValueError, UnicodeError, IndexError):
                continue
        return max(starts, default=None)
    except (OSError, ValueError, StopIteration, IndexError):
        return None


def _current_log(path: Path, started: float, limit: int, *, tail: bool = False) -> tuple[bytes, float]:
    try:
        modified = path.stat().st_mtime
        if modified >= started:
            return games._regular_bytes(path, limit, nofollow=True, tail=tail), modified
    except OSError:
        pass
    return b"", 0


def _address_library(root: Path, runtime: tuple[int, ...]) -> Path:
    return root / _PLUGINS / ("versionlib-" + "-".join(map(str, runtime)) + ".bin")


def _address_library_matches(path: Path, runtime: tuple[int, ...]) -> bool:
    try:
        header = games._regular_bytes(path, 256)
        format_version, *game_version = struct.unpack_from("<5I", header)
        if tuple(game_version) != runtime:
            return False
        # Version 5 stores one 32-bit RVA per ID. Version 2 compresses each entry.
        if format_version == 5:
            pointer_size, data_format, addresses = struct.unpack_from("<3I", header, 84)
            return pointer_size == 8 and data_format == 0 and addresses > 0 and path.stat().st_size >= 96 + 4 * addresses
        if format_version == 2:
            name_length, = struct.unpack_from("<I", header, 20)
            pointer_size, addresses = struct.unpack_from("<2I", header, 24 + name_length)
            return pointer_size == 8 and addresses > 0 and path.stat().st_size >= 32 + name_length + addresses
    except (OSError, struct.error):
        pass
    return False


def _community_shaders_log(logs: Path, launched: float) -> bytes:
    raw, modified = _current_log(logs / "CommunityShaders.log", launched, _SHADERS_LOG_HEAD)
    if not (log_time := _SHADERS_TIME.match(raw)):
        return b""
    hour, minute, second, millis = map(int, log_time.groups())
    try:
        local_time = datetime.fromtimestamp(launched)
        opened = local_time.replace(hour=hour, minute=minute, second=second, microsecond=millis * 1000)
        if opened < local_time:
            opened += timedelta(days=1)
        return raw if opened.timestamp() <= modified else b""
    except (ValueError, OverflowError, OSError):
        return b""


def _installed_upscaling_hooks(logs: Path, launched: float) -> bool:
    return re.search(
        rb"^\[[^\r\n]+\] \[I\] \[Upscaling\] Installed hooks\r?$",
        _community_shaders_log(logs, launched), re.MULTILINE,
    ) is not None


def frame_generation_live(home: str, installed: games.Installed, proc: str) -> bool | None:
    user = game_config.prefix_user(home, installed) if applies_to(installed) else None
    process = _running_skyrim(Path(proc), installed.root, user.parents[2]) if user is not None else None
    if process is None:
        return None
    logs = user / _LOG_DIRECTORY
    raw = _community_shaders_log(logs, process[0])
    _, attempt, after_attempt = raw.rpartition(_FG_PROXY_ATTEMPT)
    # Negotiating the format happens before creating the proxy buffers and can succeed on its own.
    if not attempt or not _FG_PROXY_READY.search(after_attempt) or _FG_FAILURE.search(after_attempt):
        return None
    if len(raw) > _SHADERS_LOG_HEAD:
        tail, _ = _current_log(logs / "CommunityShaders.log", process[0], 64 * 1024, tail=True)
        if _FG_FAILURE.search(tail):
            return None
    return True


def _engine_fixes_used_address_library(logs: Path, started: float) -> bool:
    raw, modified = _current_log(logs / "EngineFixes.log", started, 256 * 1024)
    if not (patch := _ENGINE_FIXES_RELOCATION.search(raw)):
        return False
    try:
        return started <= datetime.fromisoformat(patch[1].decode("ascii")).timestamp() <= modified
    except (ValueError, OverflowError, OSError):
        return False


def _loaded_components(root: Path, logs: Path, process: tuple[float, bool], runtime: tuple[int, ...]) -> set[str]:
    started, preloader_mapped = process
    loaded = set()
    raw, modified = _current_log(logs / "skse64.log", started, 256 * 1024)
    if runtime and (header := _SKSE_HEADER.match(raw)):
        major, minor, build, revision = runtime
        # SKSE writes a Windows FILETIME in its header even when log mtimes have changed.
        launched = int(header[2], 16) / 10_000_000 - _FILETIME_EPOCH
        if started <= launched <= modified and int(header[1], 16) == (major << 24 | minor << 16 | build << 4 | revision):
            if b"init complete" in raw.splitlines():
                loaded.add("skse")
            for name, dll in (("community_shaders", rb"CommunityShaders\.dll"), ("engine_fixes", rb"EngineFixes\.dll")):
                if re.search(rb"^plugin " + dll + rb" [^\r\n]+ loaded correctly \(handle \d+\)\r?$", raw, re.MULTILINE):
                    loaded.add(name)
            if "community_shaders" in loaded and _installed_upscaling_hooks(logs, launched):
                loaded.add("upscaling")

    # Both success messages follow REL relocation lookups against the runtime database.
    if (runtime and ("upscaling" in loaded or _engine_fixes_used_address_library(logs, started))
            and _address_library_matches(_address_library(root, runtime), runtime)):
        loaded.add("address_library")

    if preloader_mapped:
        log, _ = _current_log(root / "d3dx9_42.log", started, 128 * 1024)
        if (log.startswith(b"skse64 plugin preloader - d3dx9_42")
                and b"hook triggered, loading skse plugins" in log.splitlines()):
            loaded.add("preloader")
    return loaded


def _dependencies(root: Path, present=None) -> tuple[tuple[int, ...], list[str]]:
    present = present or (lambda path: (root / path).is_file())
    match = _VERSION.fullmatch(pe.fixed_file_version(str(root / _EXE)))
    runtime = tuple(map(int, match.groups())) if match else ()
    required = {
        "community_shaders": (root / _PLUGINS / "CommunityShaders.dll",),
        "engine_fixes": (root / _PLUGINS / "EngineFixes.dll", root / _PRELOADER),
        "skse": (root / "skse64_loader.exe",),
    }
    if runtime:
        required["skse"] += (root / ("skse64_" + "_".join(match.groups()[:3]) + ".dll"),)
        required["address_library"] = (_address_library(root, runtime),)
    missing = [name for name, paths in required.items() if not all(present(path.relative_to(root)) for path in paths)]
    return runtime, missing if runtime else [*missing, "runtime"]


def applies_to(installed: games.Installed) -> bool:
    return installed.appid == APPID and not installed.shortcut and not installed.native


def recipe_compatible(installed: games.Installed) -> bool:
    return pe.fixed_file_version(str(installed.root / _EXE)) == ".".join(map(str, RECIPE_RUNTIME))


def can_enable(installed: games.Installed, present=None) -> bool:
    root = installed.root
    present = present or (lambda path: (root / path).is_file())
    return applies_to(installed) and present(_FEATURE) and not _dependencies(root, present)[1]


def _settings(root: Path):
    root = root.resolve()
    path = root / SETTINGS
    try:
        if path.resolve() != path or any(parent.is_symlink() for parent in (path, *path.parents) if parent.is_relative_to(root)):
            return None
        limit = 1024 * 1024
        try:
            raw = games._regular_bytes(path, limit, nofollow=True)
            exists = True
        except FileNotFoundError:
            raw, exists = b"{}", False
        if len(raw) > limit:
            return None
        data = json.loads(raw)
        if isinstance(data, dict):
            return path, exists, data
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def settings_writable(root: Path, fg_enabled: bool = False, *, lighting: bool = False) -> bool:
    state = _settings(root)
    if state is None:
        return False
    path, exists, data = state
    section = data.get("Upscaling", {})
    original_shaders = data.get(LIGHTING_SECTION, {})
    if not isinstance(section, dict) or (lighting and (
            not isinstance(original_shaders, dict)
            or ("Lighting" in original_shaders and type(original_shaders["Lighting"]) is not bool))):
        return False
    parent = next((parent for parent in path.parents if parent.is_dir()), None)
    keys = (*_DLSS_SETTINGS, *(_FG_SETTINGS if fg_enabled else ("frameGenerationMode",)))
    return (all(key not in section or type(section[key]) is int for key in keys)
            and parent is not None and os.access(parent, os.W_OK)
            and (not exists or os.access(path, os.W_OK)))


def _change(root, find, put, journal=None, *, clean=None, section_name="Upscaling"):
    state = _settings(root)
    if state is None:
        return None
    path, exists, data = state
    section = data.get(section_name, {})
    if not isinstance(section, dict):
        return None
    had_section = section_name in data
    values = data.setdefault(section_name, {})
    original = {key: values.get(key) for key in put}
    if find is None and any(key in values and type(values[key]) is not type(value) for key, value in put.items()):
        return None
    changes = {key: value for key, value in put.items()
               if not _same_value(value, original[key]) and (find is None or _same_value(original[key], find[key]))}
    if changes:
        undo_record = journal({"exists": exists, "section": had_section,
                               "values": {key: original[key] for key in changes}}, changes) if journal else None
        for key, value in changes.items():
            if value is None:
                values.pop(key, None)
            else:
                values[key] = value
        if not values and clean and not clean["section"]:
            data.pop(section_name, None)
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
    return {"exists": exists, "section": had_section, "values": original}


def _same_value(left, right) -> bool:
    return type(left) is type(right) and left == right


def overridden(root: Path, receipt: dict | None, *, section_name="Upscaling", defaults=None) -> set[str]:
    if not receipt:
        return set()
    state = _settings(root)
    values = state[2].get(section_name, {}) if state else {}
    if not isinstance(values, dict):
        values = {}
    written = receipt.get("written", _DLSS_SETTINGS if defaults is None else defaults)
    return set(receipt.get("skipped", ())) | {key for key, value in written.items() if not _same_value(values.get(key), value)}


def apply_settings(root: Path, journal, skip=(), settings=None, *, section_name="Upscaling") -> dict | None:
    values = _DLSS_SETTINGS if settings is None else settings
    written = {key: value for key, value in values.items() if key not in skip}
    receipt = _change(root, None, written, journal, section_name=section_name)
    return {**receipt, "skipped": sorted(skip), "written": written} if receipt is not None else None


def restore_settings(root: Path, receipt: dict, journal=None, *, expected=None, section_name="Upscaling") -> None:
    expected = receipt.get("written", _DLSS_SETTINGS) if expected is None else expected
    if _change(root, expected, receipt["values"], journal, clean=receipt, section_name=section_name) is None:
        raise OSError("invalid Community Shaders settings")


def offer_fg(solution: dict) -> dict:
    route = {"input": "fsrfg", "output": "fsrfg", "source": FG_ROUTE, "follows_game": True, "experimental": True}
    def add(plan):
        routes = {**(plan or {}).get("routes", {}), FG_ROUTE: route}
        return {**(plan or {**route, "route": FG_ROUTE}), "routes": routes}
    return {**solution, "fg_plan": add(solution["fg_plan"]), "offered_fg_plan": add(solution["offered_fg_plan"])}


def _prefs_path(user: Path) -> Path:
    path = user / _PREFS
    if path.resolve() != user.resolve() / _PREFS:
        raise OSError("unsafe SkyrimPrefs.ini")
    return path


def _prefs_text(path: Path) -> tuple[bool, str]:
    limit = game_config.MAX_BYTES
    try:
        raw = games._regular_bytes(path, limit, nofollow=True)
    except FileNotFoundError:
        return False, ""
    if len(raw) > limit:
        raise OSError("SkyrimPrefs.ini exceeds size limit")
    return True, raw.decode("utf-8")


def _write_prefs(path: Path, text: str, existed: bool) -> None:
    if not existed and text.strip() in ("", "[Display]"):
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(text.encode("utf-8"))
            pending.close()
            if path.exists():
                temporary.chmod(path.stat().st_mode & 0o777)
            os.replace(temporary, path)
            ownership.own_like_ancestor(path)
        finally:
            temporary.unlink(missing_ok=True)


def _remove_pref(text: str, dotted: str) -> str:
    section, key = dotted.split(".", 1)
    lines = text.splitlines(keepends=True)
    inside = False
    for index, line in enumerate(lines):
        if line.strip().startswith("["):
            inside = line.strip() == f"[{section}]"
        if inside and line.partition("=")[0].strip() == key:
            del lines[index]
            break
    return "".join(lines)


def _change_prefs(user: Path, find, put, journal=None, *, clean=None) -> dict:
    path = _prefs_path(user)
    existed, text = _prefs_text(path)
    original = {key: ini.read(text, key) for key in put}
    changes = {key: value for key, value in put.items()
               if value != original[key] and (find is None or find[key] == original[key])}
    if changes:
        undo_record = journal({"exists": existed, "values": {key: original[key] for key in changes}}, changes) if journal else None
        edited = ini.apply(text, {key: value for key, value in changes.items() if value is not None})
        for key, value in changes.items():
            if value is None:
                edited = _remove_pref(edited, key)
        try:
            _write_prefs(path, edited, clean["exists"] if clean else True)
        except OSError:
            if undo_record:
                undo_record()
            raise
    return {"exists": existed, "values": original}


def set_fg(root: Path, user: Path | None, enabled: bool, previous=None, journal=None, display_journal=None) -> dict:
    display = (previous or {}).get("display")
    prior = (previous or {}).get("settings")
    if (enabled or display) and user is None:
        raise OSError("no Skyrim Proton prefix")
    with restoration_journals(root, user, journal, None, display_journal) as records:
        record_settings, _, record_display = records
        if enabled and display is None:
            display = _change_prefs(user, None, _WINDOW_SETTINGS, record_display)
        if not enabled:
            restore_display(user, {"display": display}, record_display)
            display = None
            force = "frameGenerationForceEnable"
            if prior and force in prior["values"]:
                restore_settings(root, {**prior, "values": {force: prior["values"][force]}}, record_settings)
        settings = apply_settings(root, record_settings, settings=_FG_SETTINGS if enabled else {"frameGenerationMode": 0})
        if settings is None:
            raise OSError("invalid Community Shaders settings")
    if prior:
        settings["exists"] = prior["exists"]
        settings["section"] = prior["section"]
        for key, current in settings["values"].items():
            if key in prior["values"] and _same_value(current, prior["written"][key]):
                settings["values"][key] = prior["values"][key]
    return {"settings": settings, "display": display}


def restore_display(user: Path | None, receipt: dict, journal=None) -> None:
    if user is not None and (display := receipt["display"]):
        _change_prefs(user, _WINDOW_SETTINGS, display["values"], journal, clean=display)


def restore_fg(root: Path, user: Path | None, receipt: dict, journal=None, display_journal=None) -> None:
    restore_display(user, receipt, display_journal)
    restore_settings(root, receipt["settings"], journal)


@contextmanager
def restoration_journals(root: Path, user: Path | None, settings, lighting, display):
    with ExitStack() as rollback:
        def tracked(journal, restore):
            def record(before, after):
                undo_record = journal(before, after) if journal else None
                active = True

                def undo():
                    nonlocal active
                    active = False
                    if undo_record:
                        undo_record()

                def compensate():
                    if active:
                        restore(before, after, journal)

                rollback.callback(compensate)
                return undo
            return record

        def restore_upscaling(before, after, journal):
            restore_settings(root, before, journal, expected=after)

        def restore_lighting(before, after, journal):
            restore_settings(root, before, journal, expected=after, section_name=LIGHTING_SECTION)

        def restore_window(before, after, journal):
            _change_prefs(user, after, before["values"], journal, clean=before)

        yield (
            tracked(settings, restore_upscaling),
            tracked(lighting, restore_lighting),
            tracked(display, restore_window),
        )
        rollback.pop_all()


def rollback_display(user: Path, record: dict) -> None:
    _change_prefs(user, record["after"], record["before"]["values"], clean=record["before"])


def status(home: str, installed: games.Installed, proc: str) -> dict | None:
    if not applies_to(installed):
        return None
    root = installed.root
    ups_present = (root / _FEATURE).is_file()
    state = {"status": "not_loaded" if ups_present else "missing", "missing_dependencies": [],
             "running": False, "loaded_components": []}
    user = game_config.prefix_user(home, installed)
    process = _running_skyrim(Path(proc), root, user.parents[2]) if user is not None else None
    if ups_present or process is not None:
        runtime, missing = _dependencies(root)
        if ups_present:
            state["missing_dependencies"] = missing
    if process is not None:
        loaded = _loaded_components(root, user / _LOG_DIRECTORY, process, runtime)
        state["running"] = True
        state["loaded_components"] = sorted(loaded)
        if ups_present and not missing and {"community_shaders", "upscaling", "skse", "engine_fixes"} <= loaded:
            state["status"] = "loaded"
    return state
