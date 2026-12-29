from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

import steam_class_map

_LOG = logging.getLogger(__name__)

PRISTINE_DIRNAME = "theme-class-pristine"
MARKER_FILENAME = "theme-class-map.json"
_STAGING_PREFIX = ".staging-"
_META = ".pristine.json"
_CSS_LOADER_TABLE = "css_translations.json"
_MAX_CSS_BYTES = 8 * 1024 * 1024


def store_root(receipts_path: Path) -> Path:
    return Path(receipts_path).parent / PRISTINE_DIRNAME


def staging_path(receipts_path: Path, token: str) -> Path:
    return store_root(receipts_path) / f"{_STAGING_PREFIX}{token}"


def marker_path(receipts_path: Path) -> Path:
    return Path(receipts_path).parent / MARKER_FILENAME


def _css_files(tree: Path) -> list[Path]:
    found: list[Path] = []
    for current, directories, files in os.walk(tree, followlinks=False):
        directories[:] = [name for name in directories if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            if name.lower().endswith(".css") and not path.is_symlink():
                found.append(path)
    return sorted(found)


def _read_css(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_CSS_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write_like(path: Path, text: str) -> None:
    metadata = path.stat()
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".class-map-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.chmod(temporary, metadata.st_mode & 0o7777)
        try:
            os.chown(temporary, metadata.st_uid, metadata.st_gid)
        except OSError:
            pass
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def classic_names(themes_root: Path, receipts_path: Path) -> dict[str, str] | None:
    """The class names to write for the Steam last seen: None unless it is a webpack build."""
    if not _read_marker(marker_path(receipts_path)).get("classic"):
        return None
    return steam_class_map.classic_names(themes_root / _CSS_LOADER_TABLE)


def translate_tree(tree: Path, pristine: Path, classic: dict[str, str] | None = None) -> int:
    """Copies every stylesheet to `pristine` untouched, then rewrites the translated ones in place.

    Either the whole tree ends up translated with its pristine copy, or it is left original.
    """
    entries: list[tuple[Path, str, str]] = []
    for path in _css_files(tree):
        original = _read_css(path)
        if original is None:
            continue
        target = pristine / path.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(original, encoding="utf-8", newline="")
        entries.append((path, original, steam_class_map.translate_css(original, classic=classic)))
    rewritten: list[tuple[Path, str]] = []
    try:
        for path, original, translated in entries:
            if translated != original:
                _write_like(path, translated)
                rewritten.append((path, original))
    except OSError:
        for path, original in rewritten:
            try:
                _write_like(path, original)
            except OSError:
                pass
        raise
    return len(rewritten)


def commit_staged(staging: Path, store: Path, theme_name: str, version: str) -> None:
    if not staging.is_dir():
        return
    final = store / theme_name
    backup = store / f"{_STAGING_PREFIX}old-{theme_name}"
    shutil.rmtree(backup, ignore_errors=True)
    (staging / _META).write_text(json.dumps({"version": version}), encoding="utf-8")
    if final.exists():
        os.replace(final, backup)
    os.replace(staging, final)
    shutil.rmtree(backup, ignore_errors=True)


def discard_staged(staging: Path) -> None:
    shutil.rmtree(staging, ignore_errors=True)


def _is_panel_theme(directory: Path) -> bool:
    marker = directory / "panel-theme.json"
    try:
        if directory.is_symlink() or marker.is_symlink() or not marker.is_file():
            return False
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and isinstance(data.get("catalogId"), str) and data.get("schemaVersion") in (1, 2)


def _installed_version(directory: Path) -> str | None:
    try:
        version = json.loads((directory / "theme.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError):
        return None
    return version.removeprefix("v") if isinstance(version, str) else None


def _read_marker(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_marker(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, path)


def _retranslate_theme(
    directory: Path, pristine_dir: Path, version: str | None, classic: dict[str, str] | None,
) -> bool:
    """Rewrites the theme's stylesheets from its pristine copy; false when no safe original exists."""
    meta = _read_marker(pristine_dir / _META)
    pristine_ready = pristine_dir.is_dir() and meta.get("version") == version
    if not pristine_ready:
        shutil.rmtree(pristine_dir, ignore_errors=True)
    files = _css_files(directory)
    changed = False
    seeded = False
    incomplete = False
    for path in files:
        relative = path.relative_to(directory)
        source = pristine_dir / relative
        if pristine_ready and source.is_file():
            original = _read_css(source)
        else:
            current = _read_css(path)
            if current is None or steam_class_map.looks_translated(current):
                incomplete = True
                continue
            original = current
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text(original, encoding="utf-8", newline="")
            seeded = True
        if original is None:
            continue
        translated = steam_class_map.translate_css(original, classic=classic)
        if _read_css(path) != translated:
            _write_like(path, translated)
            changed = True
    if seeded and not pristine_ready and not incomplete:
        pristine_dir.mkdir(parents=True, exist_ok=True)
        (pristine_dir / _META).write_text(json.dumps({"version": version}), encoding="utf-8")
    return changed


def retranslate_installed(themes_root: Path, receipts_path: Path, bundler: str | None = None) -> list[str]:
    """Re-translates Panel-installed themes when the shipped map or Steam's bundler changed; returns the names rewritten.

    Themes Panel did not install are never touched.
    """
    store = store_root(receipts_path)
    marker = marker_path(receipts_path)
    current = steam_class_map.fingerprint()
    state = _read_marker(marker)
    was_classic = state.get("classic") is True
    classic = bundler == "webpack" if bundler in ("webpack", "vite") else was_classic
    pending = [name for name in state.get("pendingReload", []) if isinstance(name, str)]
    if store.is_dir():
        for stale in store.glob(f"{_STAGING_PREFIX}*"):
            shutil.rmtree(stale, ignore_errors=True)
    if current is None or (state.get("fingerprint") == current and classic == was_classic):
        return []
    names = steam_class_map.classic_names(themes_root / _CSS_LOADER_TABLE) if classic else None
    rewritten: list[str] = []
    failed = False
    try:
        entries = sorted(themes_root.iterdir())
    except OSError as error:
        _LOG.warning("Theme class re-translation skipped: cannot list %s (%s)", themes_root, error)
        return []
    for directory in entries:
        if not directory.is_dir() or not _is_panel_theme(directory):
            continue
        try:
            if _retranslate_theme(directory, store / directory.name, _installed_version(directory), names):
                rewritten.append(directory.name)
        except OSError as error:
            _LOG.warning("Theme class re-translation failed for %s (%s)", directory.name, error)
            failed = True
            continue
    if store.is_dir():
        for entry in store.iterdir():
            if entry.is_dir() and not (themes_root / entry.name).is_dir():
                shutil.rmtree(entry, ignore_errors=True)
    _write_marker(marker, {
        "fingerprint": state.get("fingerprint") if failed else current,
        "classic": was_classic if failed else classic,
        "pendingReload": sorted(set(pending) | set(rewritten)),
    })
    return rewritten


def pending_reload(receipts_path: Path) -> list[str]:
    return [name for name in _read_marker(marker_path(receipts_path)).get("pendingReload", []) if isinstance(name, str)]


def acknowledge_reload(receipts_path: Path) -> None:
    marker = marker_path(receipts_path)
    state = _read_marker(marker)
    if state.get("pendingReload"):
        state["pendingReload"] = []
        _write_marker(marker, state)
