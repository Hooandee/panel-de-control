"""FSR 4 for MHGU Recomp (the Windows build run with Proton) through its engine modules.

The port draws its own FSR 3.1. Huss3A's `fsr4` engine module records AMD's FSR 4 in its place with AMD's
signed Vulkan SDK DLLs. AMD picks the FSR 4 model from the GPU family the Windows driver reports, and under
Proton no driver answers, so Panel adds its own `pdc-gpuinfo` module (built from native/pdc-gpuinfo) that
answers that one query from the GPU RADV reports. Everything Panel adds is listed in a receipt and removed
without touching what the player changed afterwards.
"""

import contextlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from json_store import atomic_json_save

from . import games, ini, ownership
from .assets import AssetError, sha256
from .catalog import Asset

EXE = "mhgurecomp.exe"
MODULES = "engine_modules"
ENABLED = "enabled.txt"
RECEIPT = ".panel-de-control.json"
SETTINGS = "mhgurecomp.ini"
LOG = "log.txt"
FSR4 = "fsr4"
GPUINFO = "pdc-gpuinfo"
GPUINFO_DLL = Path(__file__).resolve().parents[2] / "bin" / "pdc-gpuinfo.dll"
MODULE = Asset("mhgu-fsr4-module-0.1.0", "fsr4-module-0.1.0.zip",
               "d6cf125e73272ef799ea1022997177f39f861f740f692fcc06f8aac8b9ed9107", 32237376,
               ("https://github.com/Huss3A/mhgurecomp-fsr4-module/releases/download/v0.1.0/fsr4-module-0.1.0.zip",))
MODULE_FILES = {
    "fsr4.dll": "782e465788a79fd4bceea75e5a2901019a8b2dda8b3b4f4bfdeed8aba5f46929",
    "amd_fidelityfx_loader_vk.dll": "38a56a01fb3565c0757d9f5c1e4e69de4b65e5f2e5769b323b200dc1f142bab9",
    "amd_fidelityfx_upscaler_vk.dll": "4a7e895af6e0b615d40a84d59eb8c2b1054ad91cdd0c739567940270d51bdab7",
    "AMD-FSR-SDK.txt": "b9396c949a122e62b881c33bd32b79a04a535d414645b04e9f76f414e1ac2c9b",
    "LICENSE.txt": "6ffffbf6e01de31635d8fbbe3515665247c73cf45dff1d8b7accf2c2a6ad9556",
}
QUALITIES = {"native": "NativeAA", "quality": "Quality", "balanced": "Balanced", "performance": "Performance",
             "ultra": "UltraPerformance"}
_INI_KEYS = ("Upscaler.FSR", "Upscaler.Method", "Upscaler.FSRQuality")
_MAX_LOG = 2 * 1024 * 1024
STAGING = ".pdc-"
_CONTEXT = re.compile(r"context (\d+)x(\d+) -> (\d+)x(\d+)")
_MODEL = re.compile(r"\[pdc-gpuinfo\] .*?: family (0x[0-9a-f]+) revision (0x[0-9a-f]+), (.+)$")


class RecompError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def folder(installed) -> Path | None:
    """The port's folder when the shortcut starts its Windows executable."""
    if not installed or not installed.shortcut or not installed.exe:
        return None
    exe = Path(installed.exe)
    exe = exe if exe.is_absolute() else installed.root / exe
    return exe.parent if exe.name.casefold() == EXE else None


def linux_build(installed) -> bool:
    """A shortcut to the port's Linux build: AMD's FSR 4 DLLs only run in the Windows build."""
    if not installed or not installed.shortcut or not installed.native:
        return False
    root = Path(installed.root)
    return (root / "mhgurecomp").is_file() and (root / "mhgugame.so").is_file()


def _check_paths(root: Path) -> None:
    """Panel writes here as root: every path it touches must be a real entry of the port's own folder."""
    real = os.path.realpath(root)
    for path in (root / MODULES, root / SETTINGS, *(root / MODULES / name for name in (FSR4, GPUINFO, ENABLED, RECEIPT))):
        if path.is_symlink() or os.path.commonpath([real, os.path.realpath(path)]) != real:
            raise RecompError("link")


def _receipt(root: Path) -> dict | None:
    try:
        data = json.loads((root / MODULES / RECEIPT).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("version") == 1 else None


def _enabled(root: Path) -> list[str]:
    try:
        text = (root / MODULES / ENABLED).read_bytes().decode("utf-8", "surrogateescape")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines()]


def _settings(root: Path) -> str:
    try:
        return (root / SETTINGS).read_bytes().decode("utf-8", "surrogateescape")
    except OSError:
        return ""


_DIGESTS: dict[tuple, str] = {}


def _digest(path: Path) -> str:
    """The game page reads ~36 MB of AMD DLLs: hash each file once per version on disk."""
    info = path.stat()
    key = (str(path), info.st_size, info.st_mtime_ns, info.st_ino)
    if key not in _DIGESTS:
        if len(_DIGESTS) > 64:
            _DIGESTS.clear()
        _DIGESTS[key] = sha256(path)
    return _DIGESTS[key]


def _files_match(directory: Path, expected: dict[str, str]) -> bool:
    try:
        return bool(expected) and all((directory / name).is_file() and _digest(directory / name) == digest
                                      for name, digest in expected.items())
    except OSError:
        return False


def _gpuinfo_files() -> dict[str, str]:
    return {f"{GPUINFO}.dll": sha256(GPUINFO_DLL)} if GPUINFO_DLL.is_file() else {}


def verdict(root: Path, since: float = 0.0) -> dict:
    """What the last start of the port logged about FSR 4 (log.txt is rewritten at every start)."""
    path = root / LOG
    try:
        if path.stat().st_mtime < since:
            return {"state": "not_run"}
        # The start and the first dispatch are logged at the top; a long session's latest state, at the end.
        with path.open("rb") as handle:
            data = handle.read(_MAX_LOG)
            handle.seek(max(len(data), path.stat().st_size - _MAX_LOG))
            lines = (data + b"\n" + handle.read(_MAX_LOG)).decode("utf-8", "replace").splitlines()
    except OSError:
        return {"state": "not_run"}
    start = max((i for i, line in enumerate(lines) if "[fsr4] starting" in line), default=-1)
    if start < 0:
        return {"state": "not_run"}
    result = {"state": "pending"}
    for line in lines[start:]:
        model = _MODEL.search(line)
        if model:
            result["model"] = model.group(3).strip()
        if "[fsr4]" not in line:
            continue
        if context := _CONTEXT.search(line):
            result["resolution"] = {"render": [int(context[1]), int(context[2])], "output": [int(context[3]), int(context[4])]}
        if "FSR is Off" in line:
            result["state"] = "fsr_off"
        elif "offers no FSR 4" in line:
            result["state"] = "fsr3"
        elif "first FSR 4" in line and "dispatch recorded" in line:
            result["state"] = "active"
            version = re.search(r"first FSR (4\.\d+\.\d+)", line)
            if version:
                result["version"] = version.group(1)
        elif "FSR 3.1 carries on" in line or "steps aside" in line:
            result["state"] = "fsr3"
    return result


def status(installed) -> dict | None:
    if linux_build(installed):
        return {"state": "linux_build"}
    root = folder(installed)
    if root is None:
        return None
    receipt = _receipt(root)
    text = _settings(root)
    quality = next((key for key, value in QUALITIES.items()
                    if (ini.read(text, "Upscaler.FSRQuality") or "").casefold() == value.casefold()), None)
    result = {"state": "off", "quality": quality or "native", "bundled": GPUINFO_DLL.is_file()}
    if receipt is None:
        if not (root / "data" / "exefs").exists() or not (root / "data" / "romfs").exists():
            result["state"] = "no_game_files"
        return result
    enabled = _enabled(root)
    # A plugin update that ships a newer pdc-gpuinfo shows as changed until it is turned on again.
    intact = (FSR4 in enabled and GPUINFO in enabled and enabled.index(GPUINFO) < enabled.index(FSR4)
              and _files_match(root / MODULES / FSR4, MODULE_FILES)
              and _files_match(root / MODULES / GPUINFO, _gpuinfo_files() or receipt.get("gpuinfo") or {}))
    result["state"] = "active" if intact else "changed"
    if (ini.read(text, "Upscaler.FSR") or "").casefold() != "on":
        result["verdict"] = {"state": "fsr_off"}
    else:
        # Panel never changes the port while it runs, so the log is always from a start after the last change.
        result["verdict"] = verdict(root, float(receipt.get("at") or 0))
    return result


def live(installed) -> dict | None:
    """The in-game pill's reading: what the port's log says it upscales with right now."""
    current = status(installed)
    if not current or current["state"] not in ("active", "changed"):
        return None
    seen = current.get("verdict") or {}
    state = seen.get("state")
    if state == "active":
        model = next((name for name in ("Lite", "INT8", "FP8") if name in (seen.get("model") or "")), None)
        provider = {"provider_version": seen.get("version") or "4", "provider_model": model}
    elif state == "fsr3":
        provider = {"provider_version": "3.1", "provider_model": None}
    else:
        return {"result": "not_run", "resolution": None, "fg": None, "fg_toggle": False}
    return {"result": "active", "resolution": seen.get("resolution"), "resolution_source": "log",
            "fg": None, "fg_toggle": False, "fallback": None,
            "provider_family": "fsr", "provider_name": "FSR", **provider,
            "provider_source": "mhgu_log", "provider_confidence": "log_provider"}


def _write_text(path: Path, text: str) -> None:
    ownership.replace_bytes(path, text.encode("utf-8", "surrogateescape"))


def _set_ini(text: str, values: dict[str, str]) -> str:
    """The port's own `Key = value` lines keep their spacing; missing keys are added to their section."""
    present = {key: value for key, value in values.items() if ini.read(text, key) is not None}
    text = ini.replace_existing(text, present)
    missing = {key: value for key, value in values.items() if key not in present}
    return ini.apply(text, missing) if missing else text


def _set_enabled(root: Path, wanted: list[str]) -> list[str]:
    """Put the wanted modules in enabled.txt, ours first; returns the ones Panel added."""
    lines = [line for line in _enabled(root) if line]
    added = [name for name in wanted if name not in lines]
    kept = [line for line in lines if line not in wanted]
    _write_text(root / MODULES / ENABLED, "\n".join([*wanted, *kept]) + "\n")
    return added


def _retire(folder: Path, *known: dict[str, str]) -> None:
    """Take away a module folder Panel made. One holding files Panel didn't put there is set aside, not deleted, so it
    never blocks turning FSR 4 on again."""
    def ours(path: Path) -> bool:
        return path.is_file() and not path.is_symlink() and any(files.get(path.name) == _digest(path) for files in known)

    if all(ours(path) for path in folder.iterdir()):
        shutil.rmtree(folder)
        return
    number = 1
    while os.path.lexists(aside := folder.with_name(f"{folder.name}.old{number if number > 1 else ''}")):
        number += 1
    folder.rename(aside)


def _module_archive(cache, progress, cancelled) -> Path:
    try:
        archive = cache.ensure(MODULE, progress, cancelled)
    except AssetError as error:
        raise RecompError("download" if error.code != "cancelled" else "cancelled") from None
    if sha256(archive) != MODULE.sha256:
        raise RecompError("download")
    return archive


def _stage_module(archive, staging: Path) -> None:
    target = staging / FSR4
    target.mkdir(parents=True)
    with zipfile.ZipFile(archive) as package:
        for name, digest in MODULE_FILES.items():
            with package.open(f"{FSR4}/{name}") as source, (target / name).open("wb") as out:
                shutil.copyfileobj(source, out)
            if sha256(target / name) != digest:
                raise RecompError("download")


def enable(installed, quality: str, cache, progress=lambda _: None, cancelled=lambda: False, proc: str = "/proc",
           home=None) -> None:
    root = folder(installed)
    if root is None:
        raise RecompError("not_recomp")
    if quality not in QUALITIES:
        raise RecompError("quality")
    if not GPUINFO_DLL.is_file():
        raise RecompError("bundle_missing")
    if games.running_under(root, proc):
        raise RecompError("game_running")
    _check_paths(root)
    modules = root / MODULES
    receipt = _receipt(root)
    created = receipt.get("created", []) if receipt else []
    gpuinfo = _gpuinfo_files()
    for name, expected in ((FSR4, MODULE_FILES), (GPUINFO, gpuinfo)):
        if name not in created and (modules / name).exists() and not _files_match(modules / name, expected):
            raise RecompError("foreign_module")
    # Panel's cache and plugin folder are root's: both files are opened before giving up root.
    with contextlib.ExitStack() as opened:
        archive = None
        if not _files_match(modules / FSR4, MODULE_FILES):
            archive = opened.enter_context(_module_archive(cache, progress, cancelled).open("rb"))
        dll = GPUINFO_DLL.read_bytes()
        with ownership.as_owner(home):
            modules.mkdir(exist_ok=True)
            ownership.sweep(modules, STAGING)
            _install(root, modules, receipt, quality, archive, dll, gpuinfo, proc)


def _install(root, modules, receipt, quality, archive, dll, gpuinfo, proc) -> None:
    with tempfile.TemporaryDirectory(prefix=STAGING, dir=modules) as tmp:
        staging = Path(tmp)
        if archive:
            _stage_module(archive, staging)
        (staging / GPUINFO).mkdir()
        (staging / GPUINFO / f"{GPUINFO}.dll").write_bytes(dll)
        if games.running_under(root, proc):
            raise RecompError("game_running")
        _check_paths(root)
        # Read only now: the player may have opened the port and changed its settings during the download.
        text = _settings(root)
        if receipt is None:
            receipt = {"version": 1, "at": 0, "created": [], "enabled_added": [],
                       "ini": {key: ini.read(text, key) for key in _INI_KEYS},
                       "enabled_existed": (modules / ENABLED).is_file()}
        before = receipt.get("gpuinfo") or {}
        for name, known in ((FSR4, (MODULE_FILES,)), (GPUINFO, (before, gpuinfo))):
            if not (staging / name).exists():
                continue
            if name not in receipt["created"] and not (modules / name).exists():
                receipt["created"].append(name)
            if name == GPUINFO:
                receipt["gpuinfo"] = gpuinfo
            receipt["at"] = time.time()
            atomic_json_save(modules / RECEIPT, receipt)
            if (modules / name).exists():
                _retire(modules / name, *known)
            (staging / name).rename(modules / name)
    receipt["enabled_added"] = sorted({*receipt["enabled_added"], *_set_enabled(root, [GPUINFO, FSR4])})
    applied = {"Upscaler.FSR": "On", "Upscaler.Method": "FSR3", "Upscaler.FSRQuality": QUALITIES[quality]}
    _write_text(root / SETTINGS, _set_ini(text, applied))
    receipt["applied"] = applied
    receipt["at"] = time.time()
    atomic_json_save(modules / RECEIPT, receipt)


def disable(installed, proc: str = "/proc", home=None) -> None:
    root = folder(installed)
    if root is None:
        raise RecompError("not_recomp")
    receipt = _receipt(root)
    if receipt is None:
        return
    if games.running_under(root, proc):
        raise RecompError("game_running")
    _check_paths(root)
    with ownership.as_owner(home):
        ownership.sweep(root / MODULES, STAGING)
        _remove(root, receipt)


def _remove(root: Path, receipt: dict) -> None:
    modules = root / MODULES
    lines = [line for line in _enabled(root) if line and line not in receipt.get("enabled_added", ())]
    if not lines and not receipt.get("enabled_existed", True):
        (modules / ENABLED).unlink(missing_ok=True)
    elif (modules / ENABLED).exists():
        _write_text(modules / ENABLED, "\n".join(lines) + "\n" if lines else "")
    expected = {FSR4: MODULE_FILES, GPUINFO: receipt.get("gpuinfo") or {}}
    for name in receipt.get("created", ()):
        if name in expected and (modules / name).exists():
            _retire(modules / name, expected[name])
    text = _settings(root)
    applied = receipt.get("applied") or {}
    original = receipt.get("ini") or {}
    # Keys Panel added keep their place; only FSR itself goes back to the port's default.
    original = {**original, "Upscaler.FSR": original.get("Upscaler.FSR") or "Off"}
    restore = {key: value for key, value in original.items()
               if value is not None and (ini.read(text, key) or "") == applied.get(key)}
    if restore and (root / SETTINGS).is_file():
        _write_text(root / SETTINGS, ini.replace_existing(text, restore))
    (modules / RECEIPT).unlink(missing_ok=True)
