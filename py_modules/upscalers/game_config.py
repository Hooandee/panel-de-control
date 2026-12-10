"""Recipe settings inside the Proton prefix, put back while they still hold what Panel wrote."""

import os
import re
import tempfile
from pathlib import Path

from . import games, ini, ownership

MAX_BYTES = 512 * 1024
USER = "pfx/drive_c/users/steamuser"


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


def _value(text: str | None, key: str) -> str | None:
    if text is None:
        return None
    if "." in key:
        return ini.read(text, key)
    if match := _element(key).search(text):
        return match[2]
    return None


def _change(text: str, key: str, value: str) -> str:
    if "." in key:
        return ini.apply(text, {key: value})
    match = _element(key).search(text)
    return text[:match.start(2)] + value + text[match.end(2):]


def _setting_path(user: Path | None, relative: str, key: str) -> Path | None:
    if user is None:
        return None
    path = user / relative
    if "." not in key:
        return path
    try:
        if not path.exists() and relative.startswith("Documents/"):
            path = user / ("My " + relative)
        resolved = path.resolve()
        if not path.is_symlink() and resolved.is_relative_to(user.resolve()):
            return resolved
    except (OSError, RuntimeError):
        pass
    return None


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
        path = _setting_path(user, relative, tag)
        if not path or _value(_read(path), tag) != value:
            return False
    return True


def apply(user: Path | None, entries) -> list[dict]:
    records = []
    for relative, tag, value in entries:
        record = {"file": relative, "tag": tag, "value": value, "state": "missing"}
        records.append(record)
        path = _setting_path(user, relative, tag)
        text = _read(path) if path else None
        before = _value(text, tag)
        if before is None:
            continue
        record.update(before=before, path=str(path))
        if before == value:
            record["state"] = "already"
            continue
        try:
            _write(path, _change(text, tag, value))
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
        key = str(record.get("tag"))
        if "." in key and _setting_path(path.parent, path.name, key) != path:
            continue
        text = _read(path)
        current = _value(text, key)
        # The user (or the game) changed it since: theirs now.
        if current is None or current != record.get("value"):
            continue
        try:
            _write(path, _change(text, key, str(record.get("before", ""))))
        except OSError:
            pass


def _read_profile(user, entries):
    if not entries:
        return None
    file, first_key, _ = entries[0]
    path = _setting_path(user, file, first_key)
    if path and (text := _read(path)) is not None:
        managed = {key: value for relative, key, value in entries if relative == file}
        current = {key: value for key in managed
                   if (value := _value(text, key)) is not None and re.fullmatch(r"[A-Za-z0-9_+-]{1,32}", value)}
        return path, text, managed, current
    return None


def _write_profile(path: Path, text: str, current: dict, changes: dict, journal=None) -> None:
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


def apply_profile(user, entries, unsafe_selection, journal=None) -> dict:
    """Set a profile's related INI values in one write and retain their original selection."""
    data = _read_profile(user, entries)
    if data is None:
        return {"state": "missing"}
    path, text, managed, before = data
    key, unsafe_value = unsafe_selection
    if key not in before or key not in managed:
        return {"state": "missing"}
    _write_profile(path, text, before, managed, journal)
    # Never bring back an unsupported selection left over from an older install.
    if before.get(key) == unsafe_value:
        before[key] = managed[key]
    return {"state": "set", "before": before, "managed": managed}


def restore_profile(user, entries, unsafe_selection, receipt, journal=None) -> dict:
    data = _read_profile(user, entries)
    if data is None:
        return {"state": "missing"}
    path, text, recipe_values, current = data
    before = (receipt or {}).get("before") or {}
    managed = (receipt or {}).get("managed") or {}
    changes = {key: value for key, value in before.items() if key in current and current[key] == managed.get(key)}
    key, unsafe_value = unsafe_selection
    if key in recipe_values and current.get(key) == unsafe_value:
        # A stale selection can have changed its other scaler values. Use the actual snapshot
        # when available; an old receipt without it can only recover the input.
        changes.update({key: value for key, value in before.items() if key in current})
        if changes.get(key) in (None, unsafe_value):
            changes[key] = recipe_values[key]
    _write_profile(path, text, current, changes, journal)
    state = "restored" if before else "legacy_recovered" if changes else "unchanged"
    return {"state": state, "before": current, "after": {**current, **changes}}


def rollback_profile(user, entries, checkpoint: dict) -> None:
    if data := _read_profile(user, entries):
        path, text, _, current = data
        _write_profile(path, text, current, {key: value for key, value in checkpoint["before"]["values"].items()
                                            if current.get(key) == checkpoint["after"].get(key)})
