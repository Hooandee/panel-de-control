"""Mods someone put beside a game's executable without Panel: which ones they are, and how to set them aside.

Only files recognised by their own contents or by a name no game uses can be moved. Anything else that looks
injected is listed by its file name and never touched.
"""

import contextlib
import json
import os
import re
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
COPIES = "external-mods"
_COPY_NAME = re.compile(r"[a-z]+-[0-9]+")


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
    listing = sorted(target.iterdir())

    def ours(path: Path) -> bool:
        key = str(path).lower()
        return key in owned or any(name.startswith(key + "/") for name in owned)

    def outside(names) -> list[Path]:
        # Two names that differ only in case can live side by side.
        found = [path for name in dict.fromkeys(map(str.lower, names)) for path in listing if path.name.lower() == name]
        return [path for path in found if not path.is_symlink() and not ours(path)]

    mods: list[dict] = []
    known: set[Path] = set()

    def add(mod_id: str, items: list[Path], removable: bool = True) -> None:
        known.update(items)
        mods.append({"id": mod_id, "name": NAMES[mod_id], "removable": removable, "items": [path.name for path in items]})

    luma = [path for path in listing if path.name.lower().startswith("luma-") and path.suffix.lower() in _PLUGINS
            and _regular(path) and not ours(path) and _is_luma_addon(path)]
    luma += [path for path in outside(("Luma",)) if _is_luma_folder(path)]
    if luma:
        add("luma", luma)

    strings = {path: pe.version_strings(str(path)) for path in outside(_RESHADE_LOADERS + _INJECTED + games.PROXY_NAMES) if path.is_file()}
    reshade_names = {name.lower() for name in _RESHADE_LOADERS}
    reshade = [path for path, info in strings.items() if path.name.lower() in reshade_names and info.get("ProductName", "").casefold() == "reshade"]
    reshade += [path for path in outside(("ReShade.ini",)) if _is_reshade_config(path)]
    panel_reshade = any(ours(path) for path in listing if path.name.lower() in ("reshade.ini", "reshade64.dll"))
    if reshade and not panel_reshade:
        add("reshade", reshade + outside(_RESHADE_FILES))
    known.update(reshade)

    if any((target / marker).exists() and not ours(target / marker) for marker in ("helixsr-install.json", "HelixSR-Scaler.files")):
        add("helixsr", [], removable=False)
        known.update(strings)
    else:
        proxies = [path for path in strings if path not in known and path.name.lower() in games.PROXY_NAMES and games.is_optiscaler(path)]
        proxies += [path for path in outside(("OptiScaler.asi",)) if _regular(path) and games.is_optiscaler(path)]
        config = outside(("OptiScaler.ini",))
        if proxies or config:
            add("optiscaler", proxies + outside(games.FOREIGN_ITEMS))

    unknown = [path for path, info in strings.items() if path not in known and "microsoft" not in info.get("CompanyName", "").casefold()]
    unknown += [path for path in listing if path.suffix.lower() in _PLUGINS and _regular(path) and path not in known and not ours(path)]
    mods += [{"id": f"file:{path.name}", "name": path.name, "removable": False, "items": []} for path in unknown[:_MAX_UNKNOWN]]
    return mods


def copy_folder(state_dir: Path, appid: str, name) -> Path:
    """Where a removed mod waits, built only from parts checked here: the state file is not trusted with a path."""
    if not re.fullmatch(r"[0-9A-Za-z_-]+", str(appid)) or not isinstance(name, str) or not _COPY_NAME.fullmatch(name):
        raise ModsError("unsafe_copy")
    return state_dir / COPIES / str(appid) / name


def copies(state_dir: Path, appid: str) -> list[dict]:
    """The copies with something in them, as far as their own folders tell."""
    found = []
    with contextlib.suppress(OSError):
        for folder in (state_dir / COPIES / str(appid)).iterdir():
            mod_id, _, taken = folder.name.partition("-")
            if _COPY_NAME.fullmatch(folder.name) and mod_id in NAMES and not folder.is_symlink():
                items = sorted(path.name for path in folder.iterdir() if not safe_move.is_partial(path.name))
                found += [{"id": mod_id, "copy": folder.name, "items": items, "at": int(taken) / 1e9}] if items else []
    return found


def _check_copy(backup: Path, state_dir: Path) -> None:
    copies = state_dir / COPIES
    if ".." in backup.parts or copies not in backup.parents:
        raise ModsError("unsafe_copy")
    if any(path.is_symlink() for path in (backup, *backup.parents) if path == copies or copies in path.parents):
        raise ModsError("unsafe_copy")


def _files(source: Path, root: Path, items: list[str]) -> list[Path]:
    found = []
    for item in items:
        if item in ("", ".", "..") or Path(item).name != item:
            raise ModsError("unsafe_item")
        files = safe_move.files_under(source / item, root)
        found += [Path(item)] if files is None else [Path(item) / name for name in files]
    return found


def move(source: Path, source_root: Path, destination: Path, destination_root: Path, items: list[str]) -> list[str]:
    """Move every file under `items`, all of them or none. Returns the one whose place was already taken, if any."""
    moved = []
    try:
        for relative in _files(source, source_root, items):
            safe_move.move_entry(source / relative, source_root, destination / relative, destination_root, shared_target=True)
            moved.append(relative)
    except (OSError, safe_move.UnsafePath) as error:
        stranded = False
        for moved_file in moved:
            try:
                safe_move.move_entry(destination / moved_file, destination_root, source / moved_file, source_root, shared_target=True)
            except (OSError, safe_move.UnsafePath):
                stranded = True
        for item in items:
            safe_move.prune(destination / item, destination_root)
        if stranded:
            raise ModsError("half_moved") from error
        if isinstance(error, FileExistsError):
            return [relative.as_posix()]
        raise
    for item in items:
        safe_move.prune(source / item, source_root)
    return []


def set_aside(target: Path, root: Path, backup: Path, state_dir: Path, items: list[str]) -> None:
    """Move a mod out of the game, all of it or none."""
    _check_copy(backup, state_dir)
    try:
        if move(target, root, backup, state_dir, items):
            raise ModsError("busy")
    except (OSError, safe_move.UnsafePath, ModsError):
        with contextlib.suppress(OSError, safe_move.UnsafePath, ModsError):
            _return(backup, state_dir, target, root, _present(backup, state_dir, items))
            safe_move.prune(backup, state_dir)
        raise


def _present(backup: Path, state_dir: Path, items: list[str]) -> list[str]:
    return [item for item in items if safe_move.exists(backup / item, state_dir)]


def _other_case(target: Path, relative: Path, own: list[str]) -> bool:
    """Whether another file has the name with other capitals: Windows games take both for the same one."""
    for part in relative.parts:
        if not (target / part).exists():
            names = os.listdir(target) if target.is_dir() else []
            return any(name.lower() == part.lower() and name not in own for name in names)
        target /= part
    return False


def put_back(backup: Path, state_dir: Path, target: Path, root: Path, items: list[str]) -> list[str]:
    """Return what was set aside, all of it or none. A file that isn't part of it stays in the copy."""
    _check_copy(backup, state_dir)
    present = _present(backup, state_dir, items)
    if not present:
        raise ModsError("copy_missing")
    files = _files(backup, state_dir, present)
    there = [relative for relative in files if safe_move.exists(target / relative, root)]
    taken = [relative for relative in files if relative not in there and _other_case(target, relative, items)]
    taken += [relative for relative in there if not safe_move.same_file(backup / relative, state_dir, target / relative, root)]
    if taken:
        return [relative.as_posix() for relative in taken]
    for relative in there:
        # A move cut short leaves the file on both sides.
        safe_move.remove(backup / relative, state_dir)
    return _return(backup, state_dir, target, root, _present(backup, state_dir, items))


def _return(backup: Path, state_dir: Path, target: Path, root: Path, items: list[str]) -> list[str]:
    kept = move(backup, state_dir, target, root, items)
    if not kept:
        safe_move.prune(backup, state_dir)
    return kept
