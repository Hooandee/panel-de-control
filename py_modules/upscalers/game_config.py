"""Apply and undo recipe edits to XML or INI settings without reformatting the file."""

import os
import re
import tempfile
from pathlib import Path

from . import ini, ownership
from .recipe_catalog import CONFIG_TOKEN, ConfigEntry, ConfigProfile

MAX_BYTES = 512 * 1024
PROFILE_RECEIPT = "game_config_profile"


def _element(tag: str, attribute: str | None = None) -> re.Pattern:
    if attribute:
        return re.compile(rf"<{re.escape(tag)}\b[^>]*?\s{re.escape(attribute)}\s*=\s*([\"'])(?P<value>[^\"']{{0,200}})\1")
    return re.compile(rf"<{re.escape(tag)}>(?P<value>[^<]{{0,200}})</{re.escape(tag)}>")


def _in_place(current: str, value: str, off: str | None) -> bool:
    return current == value or (off is not None and current != off)


def _value(text: str | None, key: str, attribute: str | None = None) -> str | None:
    if text is None:
        return None
    if "." in key:
        return ini.read(text, key)
    if match := _element(key, attribute).search(text):
        return match["value"]
    return None


def _change(text: str, key: str, value: str, attribute: str | None = None) -> str:
    if "." in key:
        return ini.replace_existing(text, {key: value})
    match = _element(key, attribute).search(text)
    start, end = match.span("value")
    return text[:start] + value + text[end:]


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
    for relative, tag, value, attribute, off in (ConfigEntry(*entry) for entry in entries):
        path = _setting_path(user, relative, tag)
        current = _value(_read(path), tag, attribute) if path else None
        if current is None or not _in_place(current, value, off):
            return False
    return True


def apply(user: Path | None, entries) -> list[dict]:
    records = []
    for relative, tag, value, attribute, off in (ConfigEntry(*entry) for entry in entries):
        record = {"file": relative, "tag": tag, "value": value, "state": "missing"}
        if attribute:
            record["attribute"] = attribute
        records.append(record)
        path = _setting_path(user, relative, tag)
        text = _read(path) if path else None
        before = _value(text, tag, attribute)
        if before is None:
            continue
        record.update(before=before, path=str(path))
        if _in_place(before, value, off):
            record["state"] = "already"
            continue
        try:
            _write(path, _change(text, tag, value, attribute))
            record["state"] = "set"
        except OSError:
            record["state"] = "failed"
    return records


def carry(previous, records: list[dict]) -> list[dict]:
    """Keep the original value when a reinstall finds Panel's own edit."""
    earlier = {_record_key(record): record for record in previous or ()
               if isinstance(record, dict) and record.get("state") == "set"}
    carried = []
    for record in records:
        before = earlier.get(_record_key(record))
        if record["state"] == "already" and before and before.get("path") == record.get("path"):
            record = {**record, "state": "set", "before": before.get("before", "")}
        carried.append(record)
    return carried


def _record_key(record: dict) -> tuple | None:
    key = tuple(record.get(field) for field in ("file", "tag", "attribute"))
    return key if all(value is None or isinstance(value, str) for value in key) else None


def new_entries(records: list, entries) -> list[ConfigEntry]:
    known = {_record_key(record) for record in records if isinstance(record, dict)}
    return [entry for entry in (ConfigEntry(*raw) for raw in entries)
            if (entry.file, entry.element, entry.attribute) not in known]


def restore(records) -> None:
    for record in records or ():
        if not isinstance(record, dict) or record.get("state") != "set" or not record.get("path") or _record_key(record) is None:
            continue
        path = Path(record["path"])
        key = str(record.get("tag"))
        if "." in key and _setting_path(path.parent, path.name, key) != path:
            continue
        text = _read(path)
        attribute = record.get("attribute")
        current = _value(text, key, attribute)
        if current is None or current != record.get("value"):
            continue
        try:
            _write(path, _change(text, key, str(record.get("before", "")), attribute))
        except OSError:
            pass


def profile_receipt(data: dict, profile: ConfigProfile):
    return data.get(PROFILE_RECEIPT) or data.get(profile.legacy_receipt)


def install(user, entries, profile, previous, automatic, journal) -> dict:
    result = {}
    if automatic and "game_config" in previous:
        records = previous["game_config"]
        records = records if isinstance(records, list) else []
        added = new_entries(records, entries) if not profile else ()
        result["game_config"] = records + apply(user, added)
    if profile:
        if automatic:
            receipt = profile_receipt(previous, profile)
        else:
            try:
                receipt = apply_profile(user, entries, profile, journal)
            except OSError:
                receipt = {"state": "write_failed"}
        if receipt:
            result[PROFILE_RECEIPT] = receipt
    elif entries and not automatic:
        result["game_config"] = carry(previous.get("game_config"), apply(user, entries))
    return result


def _read_profile(user, entries):
    if not entries:
        return None
    path = _setting_path(user, entries[0].file, entries[0].element)
    if path and (text := _read(path)) is not None:
        managed = {entry.element: entry.value for entry in entries}
        current = {key: value for key in managed
                   if (value := ini.read(text, key)) is not None and CONFIG_TOKEN.fullmatch(value)}
        return path, text, managed, current
    return None


def _write_profile(path: Path, text: str, current: dict, changes: dict, journal=None) -> None:
    changes = {key: value for key, value in changes.items() if key in current and current[key] != value}
    if not changes:
        return
    undo = journal({"values": {key: current[key] for key in changes}}, changes) if journal else None
    try:
        _write(path, ini.replace_existing(text, changes))
    except OSError:
        if undo:
            undo()
        raise


def apply_profile(user, entries, profile: ConfigProfile, journal=None) -> dict:
    data = _read_profile(user, entries)
    if data is None:
        return {"state": "missing"}
    path, text, managed, before = data
    key = profile.invalid_key
    if key not in before:
        return {"state": "missing"}
    _write_profile(path, text, before, managed, journal)
    # Never bring back an unsupported selection left over from an older install.
    if before[key] == profile.invalid_value:
        before[key] = managed[key]
    return {"state": "set", "before": before, "managed": managed}


def restore_profile(user, entries, profile: ConfigProfile, receipt, journal=None) -> dict:
    data = _read_profile(user, entries)
    if data is None:
        return {"state": "missing"}
    path, text, recipe_values, current = data
    before = (receipt or {}).get("before") or {}
    managed = (receipt or {}).get("managed") or {}
    changes = {key: value for key, value in before.items() if key in current and current[key] == managed.get(key)}
    key, unsafe_value = profile.invalid_key, profile.invalid_value
    if current.get(key) == unsafe_value:
        # An invalid input can change dependent settings as well.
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
