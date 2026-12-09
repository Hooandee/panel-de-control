"""Settings a recipe sets in the game's own config file inside its Proton prefix, undone on removal.

One XML element's text or attribute per entry: written in place so the rest of the file stays byte for byte, and only
put back while it still holds what Panel wrote.
"""

import os
import re
from pathlib import Path

from . import games, ownership
from .recipe_catalog import ConfigEntry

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


def _element(tag: str, attribute: str | None = None) -> re.Pattern:
    if attribute:
        return re.compile(rf"(<{re.escape(tag)}\b[^>]*?\s){re.escape(attribute)}\s*=\s*([\"'])([^\"']{{0,200}})\2")
    return re.compile(rf"(<{re.escape(tag)}>)([^<]{{0,200}})(</{re.escape(tag)}>)")


def _attribute_ok(record: dict) -> bool:
    """A saved record's `attribute` is a string or absent; anything else is skipped, never raised on."""
    return record.get("attribute") is None or isinstance(record.get("attribute"), str)


def _in_place(current: str, value: str, off: str | None) -> bool:
    """With `off`, any value but `off` is a mode the user already picked and counts as in place."""
    return current == value or (off is not None and current != off)


def _group(attribute: str | None) -> int:
    """Regex group holding the value: the attribute pattern has an extra group for its quote."""
    return 3 if attribute else 2


def _read(path: Path) -> str | None:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        # Bytes, not text mode: the game's CRLF line ends stay as they are.
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write(path: Path, text: str) -> None:
    temporary = path.with_name(f".{path.name}.pdc")
    temporary.write_bytes(text.encode("utf-8"))
    os.chmod(temporary, path.stat().st_mode & 0o777)
    os.replace(temporary, path)
    ownership.own_like(path.parent, [path])


def matches(user: Path | None, entries) -> bool:
    if user is None or not entries:
        return False
    for relative, tag, value, attribute, off in (ConfigEntry(*entry) for entry in entries):
        text = _read(user / relative)
        match = _element(tag, attribute).search(text) if text is not None else None
        if not match or not _in_place(match[_group(attribute)], value, off):
            return False
    return True


def apply(user: Path | None, entries) -> list[dict]:
    records = []
    for relative, tag, value, attribute, off in (ConfigEntry(*entry) for entry in entries):
        record = {"file": relative, "tag": tag, "value": value, "state": "missing"}
        if attribute:
            record["attribute"] = attribute
        records.append(record)
        path = user / relative if user else None
        text = _read(path) if path else None
        match = _element(tag, attribute).search(text) if text is not None else None
        if not match:
            continue
        record.update(before=match[_group(attribute)], path=str(path))
        if _in_place(record["before"], value, off):
            record["state"] = "already"
            continue
        try:
            group = _group(attribute)
            _write(path, text[:match.start(group)] + value + text[match.end(group):])
            record["state"] = "set"
        except OSError:
            record["state"] = "failed"
    return records


def carry(previous, records: list[dict]) -> list[dict]:
    """A reinstall that left Panel's earlier edit in place finds it as `already`: the user's original value stays the one to put back."""
    earlier = {(record.get("file"), record.get("tag"), record.get("attribute")): record for record in previous or ()
               if isinstance(record, dict) and record.get("state") == "set" and _attribute_ok(record)}
    carried = []
    for record in records:
        before = earlier.get((record["file"], record["tag"], record.get("attribute")))
        if record["state"] == "already" and before and before.get("path") == record.get("path"):
            record = {**record, "state": "set", "before": before.get("before", "")}
        carried.append(record)
    return carried


def add_new(user: Path | None, records, entries) -> list:
    """Keeps what an earlier install recorded and applies only the entries a newer recipe added since."""
    records = records if isinstance(records, list) else []
    known = {(record.get("file"), record.get("tag"), record.get("attribute")) for record in records if isinstance(record, dict)}
    added = [entry for entry in (ConfigEntry(*raw) for raw in entries)
             if (entry.file, entry.element, entry.attribute) not in known]
    return list(records) + (apply(user, added) if added else [])


def restore(records) -> None:
    for record in records or ():
        if not isinstance(record, dict) or record.get("state") != "set" or not record.get("path") or not _attribute_ok(record):
            continue
        path = Path(record["path"])
        text = _read(path)
        attribute = record.get("attribute")
        match = _element(str(record.get("tag")), attribute).search(text) if text is not None else None
        # The user (or the game) changed it since: theirs now.
        if not match or match[_group(attribute)] != record.get("value"):
            continue
        try:
            group = _group(attribute)
            _write(path, text[:match.start(group)] + str(record.get("before", "")) + text[match.end(group):])
        except OSError:
            pass
