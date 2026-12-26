"""Apply and undo recipe edits to XML or INI settings without reformatting the file."""

import os
import re
import stat
import threading
from pathlib import Path

from . import ini
from .recipe_catalog import CONFIG_TOKEN, ConfigEntry, ConfigProfile

MAX_BYTES = 512 * 1024
RDR2_SETTINGS = "Documents/Rockstar Games/Red Dead Redemption 2/Settings/system.xml"
SPARKING_SETTINGS = "AppData/Local/SparkingZERO/Saved/Config/Windows/GameUserSettings.ini"
_SPARKING_SCALE = "ScalabilityGroups.sg.ResolutionQuality"
PROFILE_RECEIPT = "game_config_profile"
_write_lock = threading.Lock()


def _element(tag: str, attribute: str | None = None) -> re.Pattern:
    if attribute:
        return re.compile(rf"<{re.escape(tag)}\b[^>]*?\s{re.escape(attribute)}\s*=\s*([\"'])(?P<value>[^\"']{{0,200}})\1")
    return re.compile(rf"<{re.escape(tag)}>(?P<value>[^<]{{0,200}})</{re.escape(tag)}>")


def _in_place(text: str, current: str, entry: ConfigEntry) -> bool:
    return current == entry.value or (entry.off is not None and (
        current != entry.off
        or any(_value(text, other, entry.attribute) not in (None, entry.off) for other in entry.unless)
    ))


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
    temporary = path.with_name(f".{path.name}.pdc")
    with _write_lock:
        original = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(original.st_mode):
            raise OSError("not_a_regular_file")
        # Unlink leftovers before an exclusive open so a stale link can never be followed.
        temporary.unlink(missing_ok=True)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as pending:
                pending.write(text.encode("utf-8"))
                created = os.fstat(fd)
                if (created.st_uid, created.st_gid) != (original.st_uid, original.st_gid):
                    os.fchown(fd, original.st_uid, original.st_gid)
                os.fchmod(fd, stat.S_IMODE(original.st_mode))
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def _protect(path: Path) -> bool:
    mode = stat.S_IMODE(path.stat().st_mode)
    if not mode & 0o222:
        return False
    os.chmod(path, mode & ~0o222)
    return True


def matches(user: Path | None, entries) -> bool:
    if user is None or not entries:
        return False
    for entry in (ConfigEntry(*raw) for raw in entries):
        path = _setting_path(user, entry.file, entry.element)
        text = _read(path) if path else None
        current = _value(text, entry.element, entry.attribute)
        if current is None or not _in_place(text, current, entry):
            return False
    return True


def current(user: Path | None, entries) -> list[dict]:
    """What the game's own file says now: games rewrite it, so the install receipt cannot answer that."""
    found = []
    for entry in (ConfigEntry(*raw) for raw in entries):
        path = _setting_path(user, entry.file, entry.element)
        value = _value(_read(path) if path else None, entry.element, entry.attribute)
        try:
            modified = path.stat().st_mtime if value is not None else None
        except OSError:
            modified = None
        found.append({"tag": entry.element, "value": value[:40] if value is not None else None, "modified": modified})
    return found


def apply(user: Path | None, entries) -> list[dict]:
    records = []
    for entry in (ConfigEntry(*raw) for raw in entries):
        relative, tag, value, attribute = entry.file, entry.element, entry.value, entry.attribute
        record = {"file": relative, "tag": tag, "value": value, "state": "missing"}
        if attribute:
            record["attribute"] = attribute
        records.append(record)
        path = _setting_path(user, relative, tag)
        text = _read(path) if path else None
        before = _value(text, tag, attribute)
        if before is None and (text is None or not entry.persist):
            continue
        record["path"] = str(path)
        if before is None:
            try:
                _write(path, ini.apply(text, {tag: value}))
                record["state"] = "set"
                record["protected"] = _protect(path)
            except OSError:
                record["state"] = "failed"
            continue
        record["before"] = before
        if _in_place(text, before, entry):
            record["state"] = "already"
            continue
        # RDR2 crashes with OptiScaler's FSR 2 input on Vulkan. Check the actual
        # file, not a DX12 receipt that may predate a rebuilt Proton prefix.
        if relative == RDR2_SETTINGS and tag == "fsr2Index" and _value(text, "API") != "kSettingAPI_DX12":
            record["state"] = "failed"
            continue
        try:
            _write(path, _change(text, tag, value, attribute))
            record["state"] = "set"
            if entry.persist:
                record["protected"] = _protect(path)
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
            record.pop("before", None)
            record = {**record, "state": "set", **{key: before[key] for key in ("before", "protected") if key in before}}
        carried.append(record)
    return carried


def _record_key(record: dict) -> tuple | None:
    key = tuple(record.get(field) for field in ("file", "tag", "attribute"))
    return key if all(value is None or isinstance(value, str) for value in key) else None


def _rdr2_receipts(user: Path | None, records: list) -> list:
    """Forget edits lost with the prefix; respect an explicit switch back to Vulkan."""
    owned = [r for r in records if isinstance(r, dict) and r.get("file") == RDR2_SETTINGS and r.get("state") == "set"]
    if not owned or not isinstance(owned[0].get("path"), str):
        return records
    path = Path(owned[0]["path"])
    if not path.is_absolute() or not str(path).endswith("/" + RDR2_SETTINGS):
        return records
    if user is not None and path != user / RDR2_SETTINGS:
        return records
    try:
        path.lstat()
    except FileNotFoundError:
        return [dict(r, state="missing") if r in owned else r for r in records]
    except OSError:
        return records
    if user is None or _value(_read(path), "API") != "kSettingAPI_Vulkan":
        return records
    restore([r for r in owned if r.get("tag") == "fsr2Index" and r.get("attribute") == "value"
             and r.get("value") == "1" and r.get("before") == "0" and r.get("path") == str(path)])
    return [dict(r, state="already") if r in owned else r for r in records]


def refresh(user: Path | None, records: list, entries) -> list:
    known = {_record_key(record): index for index, record in enumerate(records) if isinstance(record, dict)}
    updated = list(_rdr2_receipts(user, records))
    for entry in (ConfigEntry(*raw) for raw in entries):
        index = known.get((entry.file, entry.element, entry.attribute))
        if index is None:
            updated.extend(apply(user, [entry]))
        elif entry.file == RDR2_SETTINGS and entry.element == "API" and updated[index].get("state") == "missing":
            # First launch created system.xml after installation. Once observed,
            # leave any subsequent manual API changes alone.
            updated[index], = apply(user, [entry])
        elif entry.persist and not matches(user, [entry]):
            record, = apply(user, [entry])
            if record["state"] == "set":
                earlier = updated[index]
                if earlier.get("state") == "set":
                    record.pop("before", None)
                    record.update({key: earlier[key] for key in ("before",) if key in earlier})
                    record["protected"] = bool(record.get("protected") or earlier.get("protected"))
                updated[index] = record
        elif entry.off is not None and updated[index].get("state") in ("set", "missing", "failed"):
            record, = apply(user, [entry])
            if record["state"] == "set":
                updated[index] = record
    return updated if updated != records else records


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
        try:
            if current is not None and current == record.get("value"):
                added = "protected" in record and "before" not in record
                _write(path, ini.remove(text, key) if added else _change(text, key, str(record.get("before", "")), attribute))
            if record.get("protected") is True and text is not None:
                os.chmod(path, stat.S_IMODE(path.stat().st_mode) | stat.S_IWUSR)
        except OSError:
            pass


def install(user, entries, profile, previous, automatic, journal) -> dict:
    result = {}
    if automatic and "game_config" in previous:
        records = previous["game_config"]
        records = records if isinstance(records, list) else []
        result["game_config"] = records if profile else refresh(user, records, entries)
    if profile:
        if automatic:
            receipt = previous.get(PROFILE_RECEIPT)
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


def _profile_path(user, entries, saved=None):
    if isinstance(saved, str):
        path = Path(saved)
        if path.is_absolute() and _setting_path(path.parent, path.name, "Section.Key") == path:
            return path
        return None
    if entries:
        return _setting_path(user, entries[0].file, entries[0].element)
    return None


def _profile_values(text, keys):
    return {key: value for key in keys if "." in key
            and (value := ini.read(text, key)) is not None and (CONFIG_TOKEN.fullmatch(value)
            or (key == _SPARKING_SCALE and re.fullmatch(r"\d{1,3}\.\d{1,8}", value)))}


def prepare_sparking(user, journal, pending=None):
    scale = _SPARKING_SCALE
    aa = ("ScalabilityGroups.sg.AntiAliasingQuality", "/Script/SS.SSGameUserSettings.Option_AntiAliasingQuality",
          "/Script/SS.SSGameUserSettings.Option_AntiAliasingQualityVs")
    path = _setting_path(user, SPARKING_SETTINGS, scale)
    if path is None or (text := _read(path)) is None:
        return False
    current = _profile_values(text, [scale, *aa])
    if pending:
        if pending["path"] != str(path):
            return False
        changes = {key: value for key, value in pending["managed"].items()
                   if current.get(key) == pending["before"].get(key)}
        _write_profile(path, text, current, changes)
        return True
    changes = {key: "2" for key in aa if current.get(key) in ("0", "1")}
    if re.fullmatch(r"100(?:\.0+)?", current.get(scale, "")):
        changes[scale] = "75"
    _write_profile(path, text, current, changes, journal)
    return bool(current)


def _write_profile(path: Path, text: str, current: dict, changes: dict, journal=None) -> None:
    changes = {key: value for key, value in changes.items() if key in current and current[key] != value}
    if not changes:
        return
    undo = journal({"path": str(path), "values": {key: current[key] for key in changes}}, changes) if journal else None
    try:
        _write(path, ini.replace_existing(text, changes))
    except OSError:
        if undo:
            undo()
        raise


def apply_profile(user, entries, profile: ConfigProfile, journal=None) -> dict:
    path = _profile_path(user, entries)
    if path is None or (text := _read(path)) is None:
        return {"state": "missing"}
    managed = {entry.element: entry.value for entry in entries}
    before = _profile_values(text, managed)
    key = profile.invalid_key
    if key not in before:
        return {"state": "missing"}
    _write_profile(path, text, before, managed, journal)
    # Never bring back an unsupported selection left over from an older install.
    if before[key] == profile.invalid_value:
        before[key] = managed[key]
    return {"state": "set", "path": str(path), "before": before, "managed": managed,
            "invalid_key": key, "invalid_value": profile.invalid_value}


def restore_profile(user, entries, profile: ConfigProfile | None, receipt, journal=None) -> dict:
    receipt = receipt or {}
    path = _profile_path(user, entries, receipt.get("path"))
    if path is None or (text := _read(path)) is None:
        return {"state": "missing"}
    before = receipt.get("before") or {}
    managed = receipt.get("managed") or {}
    recipe_values = {entry.element: entry.value for entry in entries} | managed
    current = _profile_values(text, recipe_values)
    changes = {key: value for key, value in before.items() if key in current and current[key] == managed.get(key)}
    if _SPARKING_SCALE in before and managed.get(_SPARKING_SCALE) == "75" and re.fullmatch(r"75\.0+", current.get(_SPARKING_SCALE, "")):
        changes[_SPARKING_SCALE] = before[_SPARKING_SCALE]
    key = receipt.get("invalid_key") or (profile.invalid_key if profile else None)
    unsafe_value = receipt.get("invalid_value") or (profile.invalid_value if profile else None)
    if key in recipe_values and unsafe_value is not None and current.get(key) == unsafe_value:
        # An invalid input can change dependent settings as well.
        changes.update({key: value for key, value in before.items() if key in current})
        if changes.get(key) in (None, unsafe_value):
            changes[key] = recipe_values[key]
    _write_profile(path, text, current, changes, journal)
    if before.keys() - current.keys():
        return {"state": "missing"}
    state = "restored" if before else "legacy_recovered" if changes else "unchanged"
    return {"state": state, "before": current, "after": {**current, **changes}}


def rollback_profile(checkpoint: dict) -> None:
    before = checkpoint["before"]
    path = _profile_path(None, (), before.get("path"))
    if path is not None and (text := _read(path)) is not None:
        current = _profile_values(text, before["values"])
        _write_profile(path, text, current, {key: value for key, value in before["values"].items()
                                            if current.get(key) == checkpoint["after"].get(key)})
