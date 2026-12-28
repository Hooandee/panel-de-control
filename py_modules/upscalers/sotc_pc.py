"""FSR 4 for Shadow of the Colossus PC (the Windows build run with Proton).

The port ships AMD's FSR 4 SDK DLLs and its own "AMD FSR 4.1" option, but AMD picks the model from the GPU family the
Windows driver reports, and under Proton no driver answers: most GPUs stay on FSR 3.1. Panel puts its stand-in
(native/pdc-fsr-loader) where the port loads AMD's loader, keeps the original beside it, and selects FSR 4 in the
port's settings. A receipt lists the changes, and turning it off only undoes what is still Panel's.
"""

import json
import os
import re
import time
from pathlib import Path

from json_store import atomic_json_save

from . import games, ownership
from .assets import sha256
from .mhgu_recomp import RecompError

EXE = "sotc.exe"
APPIMAGE = re.compile(r"sotc-pc.*\.appimage$", re.IGNORECASE)
LOADER = "amd_fidelityfx_loader_vk.dll"
ORIGINAL = "amd_fidelityfx_loader_vk.amd.dll"
UPSCALER = "amd_fidelityfx_upscaler_vk.dll"
RECEIPT = ".panel-de-control.json"
STAND_IN = Path(__file__).resolve().parents[2] / "bin" / "pdc-fsr-loader.dll"
QUALITIES = {"native": "dlaa", "quality": "quality", "balanced": "balanced", "performance": "performance",
             "ultra": "ultra"}
_MAX_LOG = 2 * 1024 * 1024
_VERSION = re.compile(r"SOTC FSR: AMD FSR SDK loaded, .*; using FSR (\d+(?:\.\d+)*)")
_UPSCALING = re.compile(r"SOTC FSR: .*?(\d+(?:\.\d+)+) upscaling (\d+)x(\d+) -> (\d+)x(\d+)")
_MODEL = re.compile(r"\[pdc-gpuinfo\] .*?: family 0x[0-9a-f]+ revision 0x[0-9a-f]+, (.+)$")


def folder(installed) -> Path | None:
    """The port's folder when the shortcut starts its Windows launcher."""
    if not installed or not installed.shortcut or not installed.exe:
        return None
    exe = Path(installed.exe)
    exe = exe if exe.is_absolute() else installed.root / exe
    return exe.parent if exe.name.casefold() == EXE and (exe.parent / "bin" / "bb-probe.exe").is_file() else None


def linux_build(installed) -> bool:
    """A shortcut to the port's AppImage: AMD's FSR 4 DLLs only run in the Windows build."""
    return bool(installed and installed.shortcut and installed.exe and APPIMAGE.match(Path(installed.exe).name))


def _settings_file(root: Path) -> Path:
    return root / "user" / "launcher_settings.json"


def _check_paths(root: Path) -> None:
    """Panel writes here as root: every path it touches must be a real entry of the port's own folder."""
    real = os.path.realpath(root)
    settings = _settings_file(root)
    for path in (root / "bin", settings.parent, settings, *(root / "bin" / name for name in (LOADER, ORIGINAL, RECEIPT))):
        if path.is_symlink() or os.path.commonpath([real, os.path.realpath(path)]) != real:
            raise RecompError("link")


def _object(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _receipt(root: Path) -> dict | None:
    data = _object(root / "bin" / RECEIPT)
    return data if data and data.get("version") == 1 else None


def _digest(path: Path) -> str | None:
    try:
        return sha256(path)
    except OSError:
        return None


def verdict(root: Path, since: float = 0.0) -> dict:
    """What the last start of the port logged about FSR (last_run.log is a new file at every start)."""
    path = root / "user" / "last_run.log"
    try:
        if path.stat().st_mtime < since:
            return {"state": "not_run"}
        # The SDK is logged at the top; a change of upscaler or resolution during a long session, at the end.
        with path.open("rb") as handle:
            data = handle.read(_MAX_LOG)
            handle.seek(max(len(data), path.stat().st_size - _MAX_LOG))
            lines = (data + b"\n" + handle.read(_MAX_LOG)).decode("utf-8", "replace").splitlines()
    except OSError:
        return {"state": "not_run"}
    result = {"state": "pending"}
    for line in lines:
        if model := _MODEL.search(line):
            result["model"] = model.group(1).strip()
        elif "SOTC FSR:" not in line:
            continue
        elif sdk := _VERSION.search(line):
            if not sdk[1].startswith("4."):
                result.update(state="fsr3", version=sdk[1])
        elif scaled := _UPSCALING.search(line):
            result.update(state="active" if scaled[1].startswith("4.") else "fsr3", version=scaled[1], resolution={
                "render": [int(scaled[2]), int(scaled[3])], "output": [int(scaled[4]), int(scaled[5])]})
        elif "FSR 1 instead" in line or "super resolution off" in line:
            result = {"state": "fsr1"}
    return result


def status(installed) -> dict | None:
    if linux_build(installed):
        return {"state": "linux_build"}
    root = folder(installed)
    if root is None:
        return None
    settings = _object(_settings_file(root))
    receipt = _receipt(root)
    quality = next((key for key, value in QUALITIES.items() if value == (settings or {}).get("dlss_mode")), "quality")
    result = {"state": "off", "quality": quality, "bundled": STAND_IN.is_file()}
    if receipt is None:
        if not (settings or {}).get("game_dir"):
            result["state"] = "no_game_files"
        return result
    # The port's updater puts AMD's loader back, and a newer Panel ships a newer stand-in: both show as changed.
    intact = (_digest(root / "bin" / LOADER) == (_digest(STAND_IN) or receipt.get("stand_in"))
              and _digest(root / "bin" / ORIGINAL) == receipt.get("original"))
    result["state"] = "active" if intact else "changed"
    if (settings or {}).get("upscaler") != "fsr4":
        result["verdict"] = {"state": "fsr_off"}
    else:
        result["verdict"] = verdict(root, float(receipt.get("at") or 0))
    return result


def live(installed) -> dict | None:
    """The in-game pill's reading: what the port's log says it upscales with right now."""
    current = status(installed)
    if not current or current["state"] not in ("active", "changed"):
        return None
    seen = current.get("verdict") or {}
    if seen.get("state") not in ("active", "fsr3"):
        return {"result": "not_run", "resolution": None, "fg": None, "fg_toggle": False}
    model = next((name for name in ("Lite", "INT8", "FP8") if name in (seen.get("model") or "")), None)
    return {"result": "active", "resolution": seen.get("resolution"), "resolution_source": "log",
            "fg": None, "fg_toggle": False, "fallback": None, "provider_family": "fsr", "provider_name": "FSR",
            "provider_version": seen.get("version"), "provider_model": model if seen["state"] == "active" else None,
            "provider_source": "sotc_log", "provider_confidence": "log_provider"}


def _write_settings(root: Path, settings: dict) -> None:
    ownership.replace_bytes(_settings_file(root), json.dumps(settings, indent=2, ensure_ascii=False).encode())


def enable(installed, quality: str, proc: str = "/proc", home=None) -> None:
    root = folder(installed)
    if root is None:
        raise RecompError("not_recomp")
    if quality not in QUALITIES:
        raise RecompError("quality")
    if not STAND_IN.is_file():
        raise RecompError("bundle_missing")
    if games.running_under(root, proc):
        raise RecompError("game_running")
    # The plugin folder is root's; everything in the port's folder is read and written with its owner's permissions, so
    # a link swapped in at any moment can't make Panel read or replace someone else's file.
    stand_in, digest = STAND_IN.read_bytes(), _digest(STAND_IN)
    with ownership.as_owner(home):
        _install(root, quality, stand_in, digest)


def _install(root: Path, quality: str, stand_in: bytes, digest: str) -> None:
    _check_paths(root)
    settings = _object(_settings_file(root))
    if not settings:
        raise RecompError("no_settings")
    loader, original = root / "bin" / LOADER, root / "bin" / ORIGINAL
    receipt = _receipt(root)
    # Whatever isn't Panel's under the loader's name is the port's current one, also after it updated itself.
    source = loader if _digest(loader) not in (None, digest, (receipt or {}).get("stand_in")) else original
    if not source.is_file() or not (root / "bin" / UPSCALER).is_file():
        raise RecompError("old_port")
    # PS4 Pro mode keeps its own render size, so FSR 4 would only add its cost.
    applied = {"upscaler": "fsr4", "dlss_mode": QUALITIES[quality], "neo": False}
    previous = (receipt or {}).get("settings") or {key: settings.get(key) for key in applied}
    atomic_json_save(root / "bin" / RECEIPT, {
        "version": 1, "at": time.time(), "original": _digest(source), "stand_in": digest,
        "settings": previous, "applied": applied})
    if source == loader:
        os.replace(loader, original)
    ownership.replace_bytes(loader, stand_in)
    _write_settings(root, {**settings, **applied})


def disable(installed, proc: str = "/proc", home=None) -> None:
    root = folder(installed)
    if root is None:
        raise RecompError("not_recomp")
    if games.running_under(root, proc):
        raise RecompError("game_running")
    digest = _digest(STAND_IN)
    with ownership.as_owner(home):
        _remove(root, digest)


def _remove(root: Path, digest: str | None) -> None:
    _check_paths(root)
    receipt = _receipt(root)
    if receipt is None:
        return
    loader, original = root / "bin" / LOADER, root / "bin" / ORIGINAL
    ours = _digest(loader) in (None, digest, receipt.get("stand_in"))
    if ours and original.is_file():
        os.replace(original, loader)
    elif not ours and _digest(original) == receipt.get("original"):
        original.unlink()
    settings = _object(_settings_file(root))
    if settings:
        applied, before = receipt.get("applied") or {}, receipt.get("settings") or {}
        for key in [key for key in applied if settings.get(key) == applied[key]]:
            if before.get(key) is None:
                settings.pop(key)
            else:
                settings[key] = before[key]
        _write_settings(root, settings)
    (root / "bin" / RECEIPT).unlink(missing_ok=True)
