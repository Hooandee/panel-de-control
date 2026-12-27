"""Mods someone put beside a game's executable without Panel: which ones they are, and how to set them aside.

Only files recognised by their own contents or by a name no game uses can be moved. Anything else that looks
injected is listed by its file name and never touched.
"""

import contextlib
import json
import os
import re
import shutil
from pathlib import Path

from . import games, pe, safe_move

NAMES = {"luma": "Luma", "reshade": "ReShade", "optiscaler": "OptiScaler", "helixsr": "HelixSR"}
_RESHADE_LOADERS = ("dxgi.dll", "d3d9.dll", "d3d10.dll", "d3d11.dll", "d3d12.dll", "opengl32.dll", "ReShade64.dll", "ReShade32.dll")
_RESHADE_FILES = ("ReShade.log", "ReShadePreset.ini", "reshade-shaders")
_INJECTED = ("dxgi.dll", "d3d9.dll", "d3d11.dll", "d3d12.dll", "dinput8.dll", "winmm.dll", "version.dll", "wininet.dll", "winhttp.dll")
_PLUGINS = (".asi", ".addon", ".addon32", ".addon64")
_LUMA_MARKERS = re.compile(rb'Luma for "|Luma mod')
_MAX_ADDON = 64 * 1024 * 1024
_MAX_UNKNOWN = 6


class ModsError(Exception):
    pass


def owned_files(root: Path, folders, receipt: Path) -> set[str]:
    """Every file Panel's own receipts claim in this game, as lower-case absolute paths."""
    found: set[str] = set()
    for base, record in [*((folder, folder / games.MANIFEST_DIR / "manifest.json") for folder in folders), (root, receipt)]:
        try:
            data = json.loads(record.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            raise ModsError("unreadable_receipt") from error
        if not isinstance(data, dict):
            raise ModsError("unreadable_receipt")
        for key in ("files", "carried", "owned"):
            found.update(str(base / str(name).replace("\\", "/")).lower() for name in data.get(key) or ())
    return found


def _regular(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def _is_luma_addon(path: Path) -> bool:
    try:
        if path.stat().st_size > _MAX_ADDON:
            return False
        data = path.read_bytes()
    except OSError:
        return False
    return data[:2] == b"MZ" and _LUMA_MARKERS.search(data) is not None


def _is_luma_folder(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    return next(path.glob("*/Luma_*.hlsl"), None) is not None


def _is_reshade_config(path: Path) -> bool:
    if not _regular(path):
        return False
    with path.open("rb") as handle:
        text = handle.read(256 * 1024)
    return b"EffectSearchPaths=" in text and b"[GENERAL]" in text


def scan(target: Path, owned: set[str]) -> list[dict]:
    if target.is_symlink():
        return []
    entries = {entry.name.lower(): entry for entry in sorted(target.iterdir())}

    def ours(path: Path) -> bool:
        key = str(path).lower()
        return key in owned or any(name.startswith(key + "/") for name in owned)

    def outside(names) -> list[Path]:
        found = [entries[name.lower()] for name in names if name.lower() in entries]
        return [path for path in found if not path.is_symlink() and not ours(path)]

    mods: list[dict] = []
    known: set[Path] = set()

    def add(mod_id: str, items: list[Path], removable: bool = True) -> None:
        known.update(items)
        mods.append({"id": mod_id, "name": NAMES[mod_id], "removable": removable, "items": [path.name for path in items]})

    luma = [path for path in entries.values() if path.name.lower().startswith("luma-") and path.suffix.lower() in _PLUGINS
            and _regular(path) and not ours(path) and _is_luma_addon(path)]
    luma += [path for path in outside(("Luma",)) if _is_luma_folder(path)]
    if luma:
        add("luma", luma)

    strings = {path: pe.version_strings(str(path)) for path in outside(dict.fromkeys(_RESHADE_LOADERS + _INJECTED)) if path.is_file()}
    reshade_names = {name.lower() for name in _RESHADE_LOADERS}
    reshade = [path for path, info in strings.items() if path.name.lower() in reshade_names and info.get("ProductName", "").casefold() == "reshade"]
    reshade += [path for path in outside(("ReShade.ini",)) if _is_reshade_config(path)]
    panel_reshade = any(ours(entries[name]) for name in ("reshade.ini", "reshade64.dll") if name in entries)
    if reshade and not panel_reshade:
        add("reshade", reshade + outside(_RESHADE_FILES))
    known.update(reshade)

    if any((target / marker).exists() and not ours(target / marker) for marker in ("helixsr-install.json", "HelixSR-Scaler.files")):
        add("helixsr", [], removable=False)
        known.update(strings)
    else:
        proxies = [path for path in strings if path not in known and path.name.lower() in games.PROXY_NAMES and games.is_optiscaler(path)]
        config = outside(("OptiScaler.ini",))
        if proxies or config:
            add("optiscaler", proxies + outside(games.FOREIGN_ITEMS))

    unknown = [path for path, info in strings.items() if path not in known and "microsoft" not in info.get("CompanyName", "").casefold()]
    unknown += [path for path in entries.values() if path.suffix.lower() in _PLUGINS and _regular(path) and path not in known and not ours(path)]
    mods += [{"id": f"file:{path.name}", "name": path.name, "removable": False, "items": []} for path in unknown[:_MAX_UNKNOWN]]
    return mods


def _files(folder: Path) -> list[Path]:
    return [Path(current) / name for current, folders, names in os.walk(folder)
            for name in (*names, *(child for child in folders if (Path(current) / child).is_symlink()))]


def move(source: Path, source_root: Path, destination: Path, destination_root: Path, items: list[str]) -> list[str]:
    """Move every file under `items`, keeping whatever already sits at the destination. Returns what was kept back."""
    kept = []
    for item in items:
        base = source / item
        for path in (_files(base) if base.is_dir() and not base.is_symlink() else [base]):
            relative = path.relative_to(source)
            try:
                safe_move.move_entry(path, source_root, destination / relative, destination_root, shared_target=True)
            except FileExistsError:
                kept.append(relative.as_posix())
        if base.is_dir() and not base.is_symlink():
            safe_move.prune(base, source_root)
    return kept


def set_aside(target: Path, root: Path, backup: Path, backup_root: Path, items: list[str]) -> None:
    """Move a mod out of the game, all of it or none."""
    try:
        if move(target, root, backup, backup_root, items):
            raise ModsError("busy")
    except (OSError, safe_move.UnsafePath, ModsError):
        with contextlib.suppress(OSError, safe_move.UnsafePath):
            put_back(backup, backup_root, target, root)
        raise


def put_back(backup: Path, backup_root: Path, target: Path, root: Path) -> list[str]:
    try:
        items = sorted(entry.name for entry in backup.iterdir())
    except FileNotFoundError:
        return []
    kept = move(backup, backup_root, target, root, items)
    if not kept:
        shutil.rmtree(backup, ignore_errors=True)
    return kept
