"""Durable checkpoints for managed scaler changes awaiting launch confirmation."""

import contextlib
import copy
import hashlib
import json
import logging
import os
import shutil
import stat
import time
import uuid
from pathlib import Path

from json_store import atomic_json_save

from .games import MANIFEST_DIR


LOG = logging.getLogger("panel.upscalers.transition")


class TransitionError(Exception):
    pass


# Files the game, OptiScaler, ReShade/Luma or REFramework rewrite while running. A change there is the game
# playing, not someone tampering with the checkpoint: it never blocks a commit, a rollback or the next change.
VOLATILE = frozenset({
    "optiscaler.log", "optiscaler.ini", "reshade.ini", "reshade.log", "reshade64.log",
    "re2_fw_config.txt", "re2_framework_log.txt", "re2_framework_log.prev.txt",
})


def _volatile(relative):
    return Path(relative).name.lower() in VOLATILE or Path(relative).as_posix().lower() in (
        "optiscaler/plugins/mhw-fsr.ini", "optiscaler/plugins/mhw-fsr.log", "erss/erss.toml")


def move_install(install, before, root):
    """Point an install's record at the folder its game is in now. `before`: the ways its old one was written."""
    if not isinstance(install, dict) or not isinstance(install.get("target"), str):
        return
    for old in before:
        with contextlib.suppress(ValueError):
            install["target"] = str(Path(root) / Path(install["target"]).relative_to(old))
            return


class Checkpoints:
    def __init__(self, directory):
        self.directory = Path(directory) / "scaler-transitions"

    def _folder(self, appid):
        if self.directory.is_symlink():
            raise TransitionError("transition_unsafe_path")
        return self.directory / hashlib.sha256(str(appid).encode()).hexdigest()

    def _load(self, appid):
        folder = self._folder(appid)
        try:
            data = {} if folder.is_symlink() else json.loads((folder / "checkpoint.json").read_text())
        except FileNotFoundError:
            return None
        except ValueError:
            data = {}
        except OSError:
            raise TransitionError("transition_conflict") from None
        if self._usable(data) and data["appid"] == str(appid):
            return data
        # Nothing can be restored from it, and while it stays the game's upscaler can't be changed.
        self._quarantine(folder)
        return None

    @staticmethod
    def _usable(data):
        return (isinstance(data, dict) and all(isinstance(data.get(key), str) for key in ("appid", "token", "root"))
                and all(isinstance(data.get(key), dict) for key in ("files", "directories", "entry"))
                and isinstance(data.get("metadata"), list)
                and all(isinstance(item, dict) and {"before", "expected", "key"} <= item.keys() for item in data["files"].values()))

    def relocate(self, data, root):
        """The game moved to another library with the change half done: its files, by relative path, are the same."""
        before = [data["root"], data.get("root_alias", data["root"])]
        data["moved"] = True
        data.update(root=str(Path(root).resolve(strict=True)), root_alias=str(Path(root).absolute()))
        move_install(data["entry"].get("install"), before, root)
        self._save(data)
        return before

    def _save(self, data):
        atomic_json_save(str(self._folder(data["appid"]) / "checkpoint.json"), data)

    @staticmethod
    def _path(data, relative):
        root = Path(data["root"])
        part = Path(relative)
        if part.is_absolute() or not part.parts or any(p in ("..", ".") for p in part.parts):
            raise TransitionError("transition_unsafe_path")
        path = root / part
        if not path.is_relative_to(root):
            raise TransitionError("transition_unsafe_path")
        for candidate in (root, *[root.joinpath(*part.parts[:i]) for i in range(1, len(part.parts) + 1)]):
            if candidate.is_symlink():
                raise TransitionError("transition_unsafe_path")
        return path

    @staticmethod
    def _fingerprint(path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise TransitionError("transition_unsafe_path")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return {"sha256": digest.hexdigest(), "mode": stat.S_IMODE(info.st_mode) & 0o777, "uid": info.st_uid, "gid": info.st_gid}

    def _metadata_files(self, data):
        paths = set()
        for relative in data["metadata"]:
            folder = self._path(data, relative)
            if not folder.exists():
                continue
            if not folder.is_dir():
                raise TransitionError("transition_unsafe_path")
            for parent, dirs, files in os.walk(folder, followlinks=False):
                for name in [*dirs, *files]:
                    path = Path(parent) / name
                    rel = path.relative_to(data["root"]).as_posix()
                    self._path(data, rel)
                    if path.is_file():
                        paths.add(rel)
                    if len(paths) > 2048:
                        raise TransitionError("transition_too_large")
        return paths

    def _verify(self, data):
        if self._metadata_files(data) - data["files"].keys():
            raise TransitionError("transition_conflict")
        for relative, saved in data["files"].items():
            current = self._fingerprint(self._path(data, relative))
            if current != saved["expected"]:
                if not _volatile(relative):
                    raise TransitionError("transition_conflict")
                if data.get("moved"):
                    # It may already have been there: the rest goes back and this one stays.
                    saved["preserve"] = True
                saved["expected"] = current

    def _rebaseline(self, data):
        """Accept what is on disk now: a later rollback still returns every captured file to its `before`."""
        for relative in self._metadata_files(data) - data["files"].keys():
            data["files"][relative] = {"before": None, "expected": None, "key": hashlib.sha256(relative.encode()).hexdigest()}
        for item_path, item in data["files"].items():
            item["expected"] = self._fingerprint(self._path(data, item_path))

    def _capture(self, data, paths):
        for relative in sorted(set(paths)):
            path = self._path(data, relative)
            if relative in data["files"]:
                continue
            if len(data["files"]) >= 2048:
                raise TransitionError("transition_too_large")
            before = self._fingerprint(path)
            key = hashlib.sha256(relative.encode()).hexdigest()
            if before is not None:
                saved = self._folder(data["appid"]) / "files" / key
                if saved.is_symlink() or saved.parent.is_symlink():
                    raise TransitionError("transition_unsafe_path")
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, saved)
                if self._fingerprint(path) != before or self._fingerprint(saved)["sha256"] != before["sha256"]:
                    raise TransitionError("transition_conflict")
            data["files"][relative] = {"before": before, "expected": before, "key": key}
            for parent in path.parents:
                if parent == Path(data["root"]):
                    break
                name = parent.relative_to(data["root"]).as_posix()
                data["directories"].setdefault(name, parent.is_dir())
        self._save(data)

    def begin(self, appid, root, entry, restore, target=None, previous_mako=None, configuration=(), *, launch_receipt=None, ge_transition=None, automatic=None, backend_automatic=False):
        if self._load(appid) is not None:
            raise TransitionError("transition_pending")
        folder = self._folder(appid)
        if folder.exists():
            self._quarantine(folder)
        root_alias = str(Path(root).absolute())
        root = Path(root).resolve(strict=True)
        self.directory.mkdir(parents=True, exist_ok=True)
        folder.mkdir(mode=0o700)
        data = {"appid": str(appid), "token": uuid.uuid4().hex, "root": str(root), "root_alias": root_alias, "entry": copy.deepcopy(entry),
                "restore": copy.deepcopy(restore), "previous_mako": copy.deepcopy(previous_mako), "files": {}, "directories": {}, "metadata": []}
        data.update(launch_receipt=launch_receipt, ge_transition=ge_transition)
        if automatic:
            data.update(automatic=automatic, backend_automatic=backend_automatic)
        try:
            self._save(data)
            manual = automatic is None
            if target is not None and manual and not self._managed(target, root):
                # The game was moved, reinstalled or cleaned: there is nothing of Panel's to put back.
                LOG.warning("Scaler checkpoint without the previous install: its folder or record is gone")
                target = None
            if target is not None:
                target = Path(target).resolve(strict=True)
                relative = (target / MANIFEST_DIR).relative_to(root).as_posix()
                self._path(data, relative)
                data["metadata"].append(relative)
                manifest_path = self._path(data, relative + "/manifest.json")
                manifest = json.loads(manifest_path.read_text())
                paths = self._metadata_files(data)
                backups = manifest.get("backups", [])
                repair = automatic and automatic["kind"] == "repair"
                # A person asked for this change: files another tool or an update replaced are saved as they are now.
                for name, digest in manifest.get("files", {}).items():
                    path = self._path(data, (target / name).relative_to(root).as_posix())
                    current = self._fingerprint(path)
                    if current is None:
                        if not repair and not manual:
                            raise TransitionError("transition_conflict")
                    elif not manual and digest is not None and current["sha256"] != digest and name not in configuration and not _volatile(name):
                        original = self._path(data, relative + "/backup/" + name) if repair and name in backups else None
                        if original is None or not original.is_file():
                            raise TransitionError("transition_conflict")
                    paths.add(path.relative_to(root).as_posix())
                for name in backups:
                    paths.add((target / name).relative_to(root).as_posix())
                for name in ("OptiScaler.log",):
                    paths.add((target / name).relative_to(root).as_posix())
                self._capture(data, paths)
            return {"token": data["token"], "restore": data["restore"], "previous_mako": data["previous_mako"], "recovery": False}
        except BaseException:
            shutil.rmtree(folder)
            raise

    @staticmethod
    def _managed(target, root):
        try:
            target = Path(target).resolve(strict=True)
            manifest = json.loads((target / MANIFEST_DIR / "manifest.json").read_text())
            return target.is_relative_to(root) and isinstance(manifest, dict) and isinstance(manifest.get("files", {}), dict)
        except (OSError, ValueError):
            return False

    def pending(self, appid):
        return self._load(appid)

    @contextlib.contextmanager
    def mutation(self, target, names, *, sources=None, ini_text=None):
        original_target = Path(target).absolute()
        target = original_target.resolve()
        matches = []
        if self.directory.exists():
            for folder in self.directory.iterdir():
                if folder.name.startswith("."):
                    if folder.name.startswith(".discard-") and not folder.is_symlink():
                        shutil.rmtree(folder, ignore_errors=True)
                    continue
                try:
                    data = {} if folder.is_symlink() else json.loads((folder / "checkpoint.json").read_text())
                except (OSError, ValueError):
                    data = {}
                if not self._usable(data):
                    self._quarantine(folder)
                    continue
                if original_target.is_relative_to(Path(data.get("root_alias", data["root"]))) or target.is_relative_to(Path(data["root"])):
                    if not target.is_relative_to(Path(data["root"])):
                        raise TransitionError("transition_unsafe_path")
                    matches.append(data)
        if not matches:
            yield False
            return
        if len(matches) != 1:
            raise TransitionError("transition_conflict")
        data = matches[0]
        try:
            self._verify(data)
        except TransitionError:
            self._rebaseline(data)
        meta = (target / MANIFEST_DIR).relative_to(data["root"]).as_posix()
        if meta not in data["metadata"]:
            data["metadata"].append(meta)
        paths = {(target / name).relative_to(data["root"]).as_posix() for name in names}
        self._capture(data, paths | self._metadata_files(data))
        automatic = bool(data.get("automatic"))
        if automatic:
            hashes = {}
            for relative in paths:
                name = self._path(data, relative).relative_to(target).as_posix()
                if sources is not None and name in sources:
                    hashes[relative] = self._fingerprint(sources[name])["sha256"]
                elif sources is None:
                    saved = data["files"].get(meta + "/backup/" + name, {}).get("expected")
                    hashes[relative] = saved["sha256"] if saved else None
                else:
                    hashes[relative] = hashlib.sha256(ini_text.encode("utf-8")).hexdigest() if name == "OptiScaler.ini" and ini_text is not None else None
            data["mutating"] = hashes
            self._save(data)
        try:
            yield automatic
        finally:
            self._record_mutation(data)

    def _record_mutation(self, data, interrupted=False):
        metadata = self._metadata_files(data)
        for relative in metadata - data["files"].keys():
            data["files"][relative] = {"before": None, "expected": None, "key": hashlib.sha256(relative.encode()).hexdigest()}
            for parent in self._path(data, relative).parents:
                if parent == Path(data["root"]):
                    break
                data["directories"].setdefault(parent.relative_to(data["root"]).as_posix(), False)
        mutating = data.pop("mutating", {})
        for relative, item in data["files"].items():
            current = self._fingerprint(self._path(data, relative))
            if interrupted and current != item["expected"]:
                if relative not in mutating and relative not in metadata and not any(
                        relative.startswith(folder + "/") for folder in data["metadata"]):
                    continue
                # A non-journal file modified to a value the interrupted operation could not write belongs to the game.
                if (relative in mutating and current is not None and current["sha256"] != mutating[relative]
                        and not _volatile(relative)):
                    item["preserve"] = True
            item["expected"] = current
        self._save(data)

    def finish(self, appid, token, rollback, *, keep_changed=False):
        """`keep_changed` always completes a rollback: a file that is no longer what Panel left there is kept as it is."""
        data = self._load(appid)
        if not data or data.get("token") != token:
            raise TransitionError("transition_token")
        if not rollback and "restoring" in data:
            raise TransitionError("transition_pending")
        if rollback:
            if "mutating" in data:
                self._record_mutation(data, interrupted=True)
            pending = data.pop("restoring", None)
            changed = pending is not None
            if keep_changed:
                self._settle(data)
            elif pending is not None:
                if not isinstance(pending, str) or pending not in data["files"]:
                    raise TransitionError("transition_conflict")
                item = data["files"][pending]
                current = self._fingerprint(self._path(data, pending))
                if current != item["before"] and current != item["expected"]:
                    raise TransitionError("transition_conflict")
                item["expected"] = current
            if not keep_changed:
                self._verify(data)
            for relative, item in data["files"].items():
                if item.get("preserve"):
                    continue
                path = self._path(data, relative)
                before = item["before"]
                if before == item["expected"]:
                    continue
                # One path is in flight. Its progress can be saved with the intent for the next path.
                data["restoring"] = relative
                self._save(data)
                if before is None:
                    if self._fingerprint(path) != item["expected"]:
                        raise TransitionError("transition_conflict")
                    path.unlink()
                else:
                    source = self._folder(appid) / "files" / item["key"]
                    if not source.is_file() or source.is_symlink() or source.parent.is_symlink():
                        raise TransitionError("transition_conflict")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    temp = path.with_name(".pdc-restore-" + uuid.uuid4().hex)
                    try:
                        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as out, source.open("rb") as copy:
                            shutil.copyfileobj(copy, out)
                            out.flush()
                            info = os.fstat(out.fileno())
                            # A card or drive without Unix permissions refuses both, and its files have no others.
                            with contextlib.suppress(PermissionError):
                                if (info.st_uid, info.st_gid) != (before["uid"], before["gid"]):
                                    os.fchown(out.fileno(), before["uid"], before["gid"])
                            with contextlib.suppress(PermissionError):
                                os.fchmod(out.fileno(), before["mode"] & 0o777)
                        if self._fingerprint(temp)["sha256"] != before["sha256"] or self._fingerprint(path) != item["expected"]:
                            raise TransitionError("transition_conflict")
                        os.replace(temp, path)
                    finally:
                        temp.unlink(missing_ok=True)
                item["expected"] = before
                data.pop("restoring")
                changed = True
            if changed:
                self._save(data)
            for relative, existed in sorted(data["directories"].items(), key=lambda pair: len(pair[0]), reverse=True):
                if not existed:
                    try:
                        self._path(data, relative).rmdir()
                    except (OSError, TransitionError):
                        pass
        return data

    def _settle(self, data):
        kept = 0
        for relative, item in data["files"].items():
            try:
                current = self._fingerprint(self._path(data, relative))
                source = self._folder(data["appid"]) / "files" / item["key"]
                restorable = item["before"] is None or (source.is_file() and not source.is_symlink() and not source.parent.is_symlink()
                                                         and self._fingerprint(source)["sha256"] == item["before"]["sha256"])
            except (TransitionError, OSError):
                current, restorable = None, False
            if current == item["before"] and restorable:
                item["expected"] = current
            elif current != item["expected"] or not restorable:
                item["preserve"] = True
                kept += 1
        if kept:
            LOG.warning("Scaler rollback kept %s changed files", kept)

    def clear(self, appid):
        self._discard(self._folder(appid))

    def _quarantine(self, folder):
        """Out of the way without losing the game's own files copied in it, if there are any."""
        if folder.is_symlink() or not (folder / "files").is_dir():
            # Interrupted between creating the folder and its first save, or while clearing it.
            self._discard(folder)
            return
        LOG.warning("Unreadable scaler checkpoint set aside")
        os.replace(folder, folder.with_name(f".unreadable-{time.time_ns()}"))

    def _discard(self, folder):
        """Rename first, so an interrupted removal never leaves a half checkpoint behind."""
        if folder.is_symlink():
            folder.unlink()
            return
        if not folder.exists():
            return
        trash = folder.with_name(f".discard-{uuid.uuid4().hex}")
        os.replace(folder, trash)
        if trash.is_dir():
            shutil.rmtree(trash, ignore_errors=True)
        else:
            trash.unlink(missing_ok=True)
