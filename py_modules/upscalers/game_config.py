"""Settings a recipe sets in the game's own config file inside its Proton prefix, undone on removal.

One XML element's text per entry (`<API>kSettingAPI_Vulkan</API>`): written in place so the rest of the file stays
byte for byte, and only put back while it still holds what Panel wrote.
"""

import os
import re
import tempfile
from pathlib import Path

from . import games, ini, ownership

MAX_BYTES = 512 * 1024
USER = "pfx/drive_c/users/steamuser"
WITCHER_APPID = "292030"
_WITCHER_AA = "PostProcess.AAMode"
_WITCHER_DLSS = "Rendering.AllowDLSS"
_WITCHER_FSR_QUALITY = "PostProcess.FSR2Quality"
_WITCHER_SETTINGS = (_WITCHER_AA, _WITCHER_DLSS, _WITCHER_FSR_QUALITY, "PostProcess.DLSSQuality")
_WITCHER_FSR = "5"
_WITCHER_DLSS_MODE = "6"
_WITCHER_QUALITIES = {"native": "1", "quality": "2", "balanced": "3", "performance": "4"}


def prefix_user(home: str, installed: games.Installed) -> Path | None:
    """The prefix's user folder Steam uses for this game: beside the game when an old library left another."""
    if installed.shortcut or installed.native or not installed.appid.isdecimal():
        return None
    found = [library / "steamapps/compatdata" / installed.appid for library in games.library_paths(home)]
    found = [compat for compat in found if (compat / "pfx").is_dir() and not (compat / "pfx").is_symlink()]
    beside = [compat for compat in found if Path(installed.root).is_relative_to(compat.parent.parent.parent)]
    chosen = beside if len(beside) == 1 else found
    return chosen[0] / USER if len(chosen) == 1 else None


def _element(tag: str) -> re.Pattern:
    return re.compile(rf"(<{re.escape(tag)}>)([^<]{{0,200}})(</{re.escape(tag)}>)")


def _read(path: Path) -> str | None:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        # Bytes, not text mode: the game's CRLF line ends stay as they are.
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(text.encode("utf-8"))
            pending.close()
            temporary.chmod(path.stat().st_mode & 0o777)
            os.replace(temporary, path)
            ownership.own_like(path.parent, [path])
        finally:
            temporary.unlink(missing_ok=True)


def matches(user: Path | None, entries) -> bool:
    if user is None or not entries:
        return False
    for relative, tag, value in entries:
        text = _read(user / relative)
        match = _element(tag).search(text) if text is not None else None
        if not match or match[2] != value:
            return False
    return True


def apply(user: Path | None, entries) -> list[dict]:
    records = []
    for relative, tag, value in entries:
        record = {"file": relative, "tag": tag, "value": value, "state": "missing"}
        records.append(record)
        path = user / relative if user else None
        text = _read(path) if path else None
        match = _element(tag).search(text) if text is not None else None
        if not match:
            continue
        record.update(before=match[2], path=str(path))
        if match[2] == value:
            record["state"] = "already"
            continue
        try:
            _write(path, text[:match.start(2)] + value + text[match.end(2):])
            record["state"] = "set"
        except OSError:
            record["state"] = "failed"
    return records


def carry(previous, records: list[dict]) -> list[dict]:
    """A reinstall that left Panel's earlier edit in place finds it as `already`: the user's original value stays the one to put back."""
    earlier = {(record.get("file"), record.get("tag")): record for record in previous or ()
               if isinstance(record, dict) and record.get("state") == "set"}
    carried = []
    for record in records:
        before = earlier.get((record["file"], record["tag"]))
        if record["state"] == "already" and before and before.get("path") == record.get("path"):
            record = {**record, "state": "set", "before": before.get("before", "")}
        carried.append(record)
    return carried


def restore(records) -> None:
    for record in records or ():
        if not isinstance(record, dict) or record.get("state") != "set" or not record.get("path"):
            continue
        path = Path(record["path"])
        text = _read(path)
        match = _element(str(record.get("tag"))).search(text) if text is not None else None
        # The user (or the game) changed it since: theirs now.
        if not match or match[2] != record.get("value"):
            continue
        try:
            _write(path, text[:match.start(2)] + str(record.get("before", "")) + text[match.end(2):])
        except OSError:
            pass


def _witcher_path(user: Path | None) -> Path | None:
    if user is None:
        return None
    try:
        root = user.resolve()
        if root != user.parents[2].resolve() / USER.removeprefix("pfx/"):
            return None
    except (OSError, RuntimeError):
        return None
    for folder in ("Documents", "My Documents"):
        candidate = user / folder / "The Witcher 3/dx12user.settings"
        try:
            path = candidate.resolve()
        except (OSError, RuntimeError):
            continue
        if path.is_relative_to(root) and not candidate.is_symlink() and path.is_file():
            return path
    return None


def _witcher_values(text: str) -> dict[str, str]:
    return {key: value for key in _WITCHER_SETTINGS
            if (value := ini.read(text, key)) in ("0", "1", "2", "3", "4", "5", "6", "7", "true", "false")}


def _write_witcher(path: Path, text: str, current: dict, changes: dict, journal=None) -> None:
    changes = {key: value for key, value in changes.items() if key in current and current[key] != value}
    if not changes:
        return
    undo = journal({"values": {key: current[key] for key in changes}}, changes) if journal else None
    try:
        _write(path, ini.apply(text, changes))
    except OSError:
        if undo:
            undo()
        raise


def apply_witcher_fsr(user: Path | None, quality: str | None, journal=None) -> dict:
    """Keep ANR's DLSS-G feature separate from the unsupported spatial DLSS selection."""
    path = _witcher_path(user)
    text = _read(path) if path else None
    if text is None:
        return {"state": "missing"}
    before = _witcher_values(text)
    if _WITCHER_AA not in before or _WITCHER_DLSS not in before:
        return {"state": "missing"}
    managed = {_WITCHER_AA: _WITCHER_FSR, _WITCHER_DLSS: "false"}
    if _WITCHER_FSR_QUALITY in before and quality in _WITCHER_QUALITIES:
        managed[_WITCHER_FSR_QUALITY] = _WITCHER_QUALITIES[quality]
    _write_witcher(path, text, before, managed, journal)
    # A legacy install can already have made the menu select DLSS. Never bring that broken mode back.
    if before[_WITCHER_AA] == _WITCHER_DLSS_MODE:
        before[_WITCHER_AA] = _WITCHER_FSR
    return {"state": "set", "before": before, "managed": managed}


def restore_witcher(user: Path | None, receipt: dict | None, journal=None) -> dict:
    path = _witcher_path(user)
    text = _read(path) if path else None
    if text is None:
        return {"state": "missing"}
    current = _witcher_values(text)
    before = (receipt or {}).get("before") or {}
    managed = (receipt or {}).get("managed") or {}
    changes = {key: value for key, value in before.items() if key in managed and current.get(key) == managed[key]}
    if current.get(_WITCHER_AA) == _WITCHER_DLSS_MODE:
        # If DLSS is still selected, restore the captured scaler values too. Old receipts only give
        # us enough evidence to recover the selection, so leave their quality settings alone.
        changes.update({key: value for key, value in before.items() if key != _WITCHER_DLSS})
        changes.setdefault(_WITCHER_AA, _WITCHER_FSR)
    _write_witcher(path, text, current, changes, journal)
    state = "restored" if before else "legacy_recovered" if changes else "unchanged"
    return {"state": state, "before": current, "after": {**current, **changes}}


def rollback_witcher(user: Path | None, checkpoint: dict) -> None:
    path = _witcher_path(user)
    text = _read(path) if path else None
    if text is not None:
        current = _witcher_values(text)
        _write_witcher(path, text, current, {key: value for key, value in checkpoint["before"]["values"].items()
                                           if current.get(key) == checkpoint["after"].get(key)})
