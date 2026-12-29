"""lsfg-vk: Lossless Scaling's frame generation as a Vulkan layer, for any game.

The layer is implicit: once installed it loads everywhere and only acts when a profile is picked,
by `LSFGVK_PROFILE` (the profile's name, which Panel puts in the game's launch options) or by
`active_in`, which matches binary, .exe or process names, never a Steam appid. It needs `lsfg-vk.dll` from the
user's own copy of Lossless Scaling on Steam (branch `lsfg-vk`); upstream only searches the main
library, so Panel always writes the path it found. Panel owns the layer files it installed and the
config file it wrote, and leaves another tool's install or config alone.

Since 2.1.0 a profile picks its model: LSFG 4.0 when that DLL carries its shaders, or LSFG 3.1.
"""

import contextlib
import json
import math
import os
import re
import tempfile
import threading
import time
import shlex
import stat
import struct
import tomllib
from pathlib import Path

import device_tree
from . import games, ownership
from .assets import sha256
from .lsfg_logs import RuntimeLog
from .safe_move import UnsafePath, check_move, exists, files_under, move_entry, prune, remove, same_file

LOSSLESS_APPID = "993090"
DLL_NAME = "lsfg-vk.dll"
# ARM64 has no downloadable build: Panel only drives a native v1 layer the user already installed.
NATIVE_DLL_NAME = "Lossless.dll"
NATIVE_LAYER_FILES = (
    "lib/liblsfg-vk.so",
    "share/vulkan/implicit_layer.d/VkLayer_LS_frame_generation.json",
)
LAYER_FILES = (
    "lib/liblsfg-vk-layer.so",
    "lib/liblsfg-vk-layer.x86.so",
    "share/vulkan/implicit_layer.d/VkLayer_LSFGVK_frame_generation.json",
    "share/vulkan/implicit_layer.d/VkLayer_LSFGVK_frame_generation.x86.json",
)
LSFG4 = "lsfg-4.0"
LSFG3 = "lsfg-3.1"
# 2.0 rejects any key it doesn't know, `model` included; profiles saved before it ran LSFG 3.1.
MODEL_MIN = (2, 1, 0)
# lsfg-vk-pipeline/src/library.cpp: LSFG 4.0 reads these RT_RCDATA shaders, full and half precision.
LSFG4_RESOURCES = frozenset(range(101, 164))
# lsfg-vk.dll is a few MiB; anything far bigger isn't it, and the whole file is read.
DLL_MAX_BYTES = 64 * 1024 * 1024
CONFIG = ".config/lsfg-vk/conf.toml"
MARKER = "# Managed by Panel de Control"
# Another tool's files, next to the manifest; one numbered folder per set.
BACKUP_DIR = "lsfg-foreign"
# Where Panel's own config and layer wait while another tool's come back; never one of the copies.
PANEL_CONFIG = "lsfg-panel.toml"
PANEL_LAYER = "lsfg-panel-layer"
MULTIPLIERS = (2, 3, 4, 5, 6)
# lsfg-vk rejects a flow_scale outside 0.25-1.0 (lsfg-vk-config/src/config.cpp); its own default is 1.0.
FLOW_SCALE_MIN = 0.25
FLOW_SCALE_MAX = 1.0
# What Panel pre-selects for a profile it creates: lighter than lsfg-vk's own 1.0 for handheld GPUs.
FLOW_SCALE_DEFAULT = 0.75
# Profiles saved before the free value kept one of these names.
FLOW_PRESETS = {"quality": 1.0, "balanced": 0.75, "performance": 0.5, "fastest": 0.25}
# lsfg-vk rejects a config without any [[profile]] and then fails every present (the game freezes).
PLACEHOLDER = "pdc-none"
PAUSED_LIMIT = 50
# Without gamescope's WSI layer nothing tells gamescope a frame is HDR. Steam still offers HDR to the game on an HDR
# screen (DXVK_HDR=1), whose frames would then show washed out: the two always go together.
LAUNCH_ENV = {"ENABLE_GAMESCOPE_WSI": "0", "DXVK_HDR": "0"}


class LsfgError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def find_dll(home: str, name: str = DLL_NAME) -> Path | None:
    for library in games.library_paths(home):
        candidate = library / "steamapps/common/Lossless Scaling" / name
        if candidate.is_file():
            return candidate
    return None


def resource_ids(path: Path) -> frozenset:
    """The RT_RCDATA ids in a PE32+ DLL, read the way lsfg-vk reads them; empty when it isn't one.
    Raises OSError or MemoryError when it can't be read."""
    if path.stat().st_size > DLL_MAX_BYTES:
        return frozenset()
    data = path.read_bytes()
    try:
        def u16(at):
            return struct.unpack_from("<H", data, at)[0]

        def u32(at):
            return struct.unpack_from("<I", data, at)[0]

        pe = u32(0x3C)
        if data[:2] != b"MZ" or data[pe:pe + 4] != b"PE\0\0" or u16(pe + 24) != 0x20B:
            return frozenset()
        rva = u32(pe + 24 + 128)  # the resource table: data directory 2 of a PE32+ optional header
        sections = pe + 24 + u16(pe + 20)
        root = None
        for index in range(u16(pe + 6)):
            vsize, vaddress, _, offset = struct.unpack_from("<IIII", data, sections + index * 40 + 8)
            if vaddress <= rva <= vaddress + vsize:
                root = rva - vaddress + offset
                break
        if root is None:
            return frozenset()

        def entries(directory):
            count = u16(directory + 12) + u16(directory + 14)
            return [struct.unpack_from("<II", data, directory + 16 + index * 8) for index in range(count)]

        rcdata = next((offset for ident, offset in entries(root) if ident == 10 and offset & 0x80000000), None)
        if rcdata is None:
            return frozenset()
        return frozenset(ident for ident, _ in entries(root + (rcdata & 0x7FFFFFFF)) if not ident & 0x80000000)
    except struct.error:
        return frozenset()


_LSFG4_CHECKS: dict = {}


def has_lsfg4(path: Path | None) -> bool:
    """Whether `path` carries LSFG 4.0's shaders; read once per file version, since Steam swaps it in place."""
    if path is None:
        return False
    try:
        info = path.stat()
        key = (str(path), info.st_size, info.st_mtime_ns)
        if key not in _LSFG4_CHECKS:
            carried = LSFG4_RESOURCES <= resource_ids(path)
            _LSFG4_CHECKS.clear()
            _LSFG4_CHECKS[key] = carried
        return _LSFG4_CHECKS[key]
    except (OSError, MemoryError):
        # Not an answer about this file version: the next call reads it again.
        return False


def supports_model(version) -> bool:
    match = re.fullmatch(r"(?:lsfg-vk-)?(\d+)\.(\d+)\.(\d+)", str(version or ""))
    return bool(match) and tuple(map(int, match.groups())) >= MODEL_MIN


def lossless_installed(home: str) -> bool:
    return any((library / f"steamapps/appmanifest_{LOSSLESS_APPID}.acf").is_file() for library in games.library_paths(home))


def _home_item(name: str) -> str:
    return (Path(".local") / name).as_posix()


class Lsfg:
    def __init__(self, home: str, state_dir: Path, arm: bool | None = None):
        self.arm = device_tree.is_arm() if arm is None else arm
        self._lock = threading.RLock()
        self.home = Path(home)
        self.local = self.home / ".local"
        self.manifest_path = Path(state_dir) / "lsfg.json"
        self.config_path = self.home / CONFIG
        self.runtime_log = RuntimeLog(self.home)
        self._closed = False
        self._config_synced = False
        self.installation: dict = {}
        self.exchange: dict = {}
        self._digests: dict = {}

    # ---- state -------------------------------------------------------------------------------
    def _manifest(self) -> dict:
        try:
            data = json.loads(self.manifest_path.read_text())
        except (OSError, ValueError):
            return {"files": {}, "profiles": {}}
        data.setdefault("files", {})
        data.setdefault("profiles", {})
        for profile in data["profiles"].values():
            preset = profile.get("flow")
            profile.setdefault("flow_scale", FLOW_PRESETS.get(preset, FLOW_SCALE_DEFAULT))
            # A saved value that matches a preset shows as that preset; any other is the manual one.
            profile.setdefault("flow_manual", profile["flow_scale"] not in FLOW_PRESETS.values())
            # Kept in step so a previous version, which only reads `flow`, still loads the profile.
            profile["flow"] = _nearest_preset(profile["flow_scale"])
        return data

    def _own(self, path: Path) -> None:
        """Files in the user's home, and the folders made for them, stay the user's: Decky runs this as root."""
        ownership.own_with_parents(self.home, path)

    def _save(self, data: dict, publish=None) -> None:
        self._write_bytes(self.manifest_path, json.dumps(data, indent=1).encode(), publish)

    def native_layer(self) -> bool:
        return all((self.local / f).is_file() for f in NATIVE_LAYER_FILES)

    def _ours(self) -> bool:
        if self.arm:
            return bool(self._manifest().get("native")) and self.native_layer()
        files = self._manifest()["files"]
        return all(f in files and (self.local / f).is_file() for f in LAYER_FILES)

    def _foreign(self) -> bool:
        """Another tool's layer or config: Panel reads it but never writes over it."""
        layer = not self.arm and self._foreign_layer()
        try:
            return layer or self._foreign_config()
        except OSError:
            return layer

    def _foreign_layer(self) -> bool:
        """Any layer file Panel didn't write, or that changed since."""
        files = self._manifest()["files"]
        for name in LAYER_FILES:
            if name in files and not files[name]:
                continue  # recorded without a hash: nothing to compare it with
            try:
                if os.path.lexists(self.local / name) and not self._pristine(self.local / name, files.get(name)):
                    return True
            except OSError:
                continue
        return False

    def _pristine(self, path: Path, digest: str | None) -> bool:
        """Whether `path` is the file with that hash. Read once per file version: every status asks."""
        info = path.lstat()
        if not digest or not stat.S_ISREG(info.st_mode):
            return False
        version = info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        known = self._digests.get(path)
        if known is None or known[0] != version:
            known = self._digests[path] = version, sha256(path)
        return known[1] == digest

    def _foreign_config(self) -> bool:
        if not self.config_path.is_file():
            return self.config_path.exists() or self.config_path.is_symlink()
        try:
            with self.config_path.open(encoding="utf-8", errors="replace") as config:
                return config.readline().rstrip("\r\n") != MARKER
        except FileNotFoundError:
            return False

    def status(self) -> dict:
        with self._lock:
            self._sync_config()
            self._watch_log()
            dll = find_dll(str(self.home), NATIVE_DLL_NAME if self.arm else DLL_NAME)
            installed = self._ours() and (self.arm or self.config_path.is_file())
            data = self._manifest()
            return {
                "arm": self.arm,
                "unavailable": "lsfg_arm_no_layer" if self.arm and not self.native_layer() else None,
                "installed": installed,
                "version": data.get("version") if installed else None,
                "foreign": self._foreign(),
                "lossless": lossless_installed(str(self.home)),
                "dll": str(dll) if dll else None,
                # Off ARM only: the native v1 layer has no LSFG 4.0.
                "lsfg4": not self.arm and has_lsfg4(dll),
                "profiles": data["profiles"],
                "saved_profiles": data.get("saved_profiles", {}),
                "paused": data.get("paused", []),
                "foreign_backup": bool(self._backups(data)),
                "pending_clear": data.get("pending_clear", []),
            }

    def _watch_log(self):
        if self._closed or self.arm or self._foreign() or not self.config_path.is_file():
            return
        try:
            config = tomllib.loads(self.config_path.read_text())
            settings = config.get("global")
            if isinstance(settings, dict) and settings.get("log_file") == str(self.runtime_log.path):
                if not self.runtime_log.running and self.runtime_log.prepare():
                    self.runtime_log.start()
        except (OSError, ValueError):
            pass

    def report(self) -> dict:
        with self._lock:
            return {**self.status(), "installation": self.installation, "foreign_files": self._foreign_files(), "runtime_log": self.runtime_log.report()}

    def close(self):
        self._closed = True
        self.runtime_log.close()

    # ---- layer -------------------------------------------------------------------------------
    def _safe_path(self, path: Path, root: Path) -> None:
        if path != root and root not in path.parents:
            raise LsfgError("lsfg_conflict")
        current = path
        while True:
            if current.is_symlink():
                raise LsfgError("lsfg_conflict")
            if current == root:
                break
            current = current.parent

    def _check_write_path(self, path: Path) -> None:
        root = self.manifest_path.parent if path == self.manifest_path else self.home
        self._safe_path(path, root)

    def _write_bytes(self, path: Path, content: bytes, publish=None) -> None:
        staged = self._stage_bytes(path, content)
        try:
            (publish or os.replace)(staged, path)
        finally:
            staged.unlink(missing_ok=True)

    def _stage_bytes(self, path: Path, content: bytes) -> Path:
        self._check_write_path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".lsfg-", dir=path.parent)
        staged = Path(name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
            staged.chmod(0o644)
            if self.home in path.parents:
                self._own(staged)
            return staged
        except Exception:
            staged.unlink(missing_ok=True)
            raise

    def _installation_files(self, data: dict, archive: dict) -> dict:
        files = self.installation["files"]
        for relative, expected in archive.items():
            target = self.local / relative
            try:
                self._safe_path(target, self.home)
            except LsfgError:
                files[relative] = "unsafe_path"
                raise
            recorded = data["files"].get(relative)
            if not target.exists():
                files[relative] = "missing_owned" if recorded else "missing"
            elif not target.is_file():
                files[relative] = "not_regular"
                raise LsfgError("lsfg_conflict")
            else:
                digest = sha256(target)
                if recorded and digest == recorded:
                    files[relative] = "owned"
                elif digest == expected:
                    files[relative] = "matches_archive"
                elif recorded:
                    files[relative] = "owned_modified"
                    raise LsfgError("lsfg_conflict")
                else:
                    files[relative] = "untracked_mismatch"
                    raise LsfgError("lsfg_foreign" if self._foreign() else "lsfg_conflict")
        return files.copy()

    def _check_config(self) -> bool:
        self._safe_path(self.config_path, self.home)
        if self._foreign_config():
            raise LsfgError("lsfg_foreign")
        return self.config_path.is_file()

    def install_native(self) -> dict:
        """ARM64: adopt the user's own v1 layer without touching it; only Panel's config is written."""
        with self._lock:
            if not self.arm or not self.native_layer():
                raise LsfgError("lsfg_arm_no_layer")
            data = self._manifest()
            self._safe_path(self.manifest_path, self.manifest_path.parent)
            preserve_config = self._check_config() and bool(data.get("native"))
            data.update(native=True, version="native-v1")
            try:
                self._save(data)
                if not preserve_config:
                    self._write_config(data)
            except OSError as error:
                raise LsfgError("lsfg_write_failed") from error
            return self.status()

    @staticmethod
    def _identity(path: Path) -> tuple | None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns

    @staticmethod
    def _displace(path: Path, *, keep_original: bool = False) -> Path:
        fd, name = tempfile.mkstemp(prefix=".lsfg-recovery-", dir=path.parent)
        os.close(fd)
        moved = Path(name)
        try:
            if keep_original:
                moved.unlink()
                os.link(path, moved, follow_symlinks=False)
            else:
                os.replace(path, moved)
        except OSError:
            moved.unlink(missing_ok=True)
            raise
        return moved

    def _rollback(self, published: dict, displaced: dict) -> bool:
        failed = False
        for path in reversed(displaced | published):
            try:
                self._check_write_path(path)
                current = self._identity(path)
                if path == self.manifest_path and path in displaced:
                    backup = displaced[path]
                    if current is None or current == published.get(path):
                        os.replace(backup, path)
                    elif current == self._identity(backup):
                        backup.unlink()
                    else:
                        failed = True
                    continue
                if current is not None and current == published.get(path):
                    moved = self._displace(path)
                    if self._identity(moved) == current:
                        moved.unlink()
                    else:
                        # Keep a concurrent replacement even if it arrived just before the rename.
                        os.link(moved, path, follow_symlinks=False)
                        moved.unlink()
                if path in displaced:
                    os.link(displaced[path], path, follow_symlinks=False)
                    displaced[path].unlink()
                elif self._identity(path) is not None:
                    failed = True
            except (OSError, LsfgError):
                failed = True
        return failed

    def repair_config(self) -> dict | None:
        with self._lock:
            if not self.arm and not self.config_path.exists() and self._ours():
                return self.install(None, None)
        return None

    def install(self, unpacked: Path | None, version: str | None, before_commit=None) -> dict:
        if self.arm:
            raise LsfgError("lsfg_arm_no_layer")
        with self._lock:
            attempt = self.installation = {"state": "checking", "step": "config", "files": {}}
            staged = {}
            published = {}
            displaced = {}
            known = {}

            def publish(source: Path, target: Path) -> None:
                relative = target.relative_to(self.local).as_posix() if self.local in target.parents else None
                try:
                    self._check_write_path(target)
                except LsfgError:
                    if relative:
                        attempt["files"][relative] = "unsafe_path"
                    raise
                replace_manifest = target == self.manifest_path and target in known
                if target in known:
                    old = displaced[target] = self._displace(target, keep_original=replace_manifest)
                    if not stat.S_ISREG(old.lstat().st_mode) or sha256(old) != known[target]:
                        if relative:
                            attempt["files"][relative] = "owned_modified"
                        raise LsfgError("lsfg_conflict")
                identity = self._identity(source)
                try:
                    if replace_manifest:
                        os.replace(source, target)
                    else:
                        os.link(source, target)
                except FileExistsError:
                    if relative:
                        attempt["files"][relative] = "appeared"
                    raise LsfgError("lsfg_conflict") from None
                published[target] = identity

            try:
                preserve_config = self._check_config()
                attempt["config"] = "present" if preserve_config else "missing"
                attempt["step"] = "manifest"
                self._safe_path(self.manifest_path, self.manifest_path.parent)
                if self.manifest_path.is_file():
                    known[self.manifest_path] = sha256(self.manifest_path)
                data = self._manifest()
                had_installation = bool(data["files"] or data["profiles"])
                attempt["step"] = "archive"
                recorded = data["files"]
                if unpacked is None:
                    files = {relative: recorded[relative] for relative in LAYER_FILES}
                else:
                    files = {}
                    for relative in LAYER_FILES:
                        source = unpacked / relative
                        self._safe_path(source, unpacked)
                        if not source.is_file():
                            raise LsfgError("lsfg_archive")
                        files[relative] = sha256(source)
                attempt["step"] = "layer"
                plan = self._installation_files(data, files)
                for relative, state in plan.items():
                    if state == "matches_archive" or (state == "owned" and files[relative] == recorded[relative]):
                        continue
                    if unpacked is None:
                        raise LsfgError("lsfg_conflict")
                    target = self.local / relative
                    staged[relative] = self._stage_bytes(target, (unpacked / relative).read_bytes())
                    if files[relative] != sha256(staged[relative]):
                        raise LsfgError("lsfg_archive")
                if before_commit is not None:
                    before_commit()
                attempt["step"] = "publish"
                for relative, source in staged.items():
                    target = self.local / relative
                    if plan[relative] == "owned":
                        known[target] = data["files"][relative]
                    publish(source, target)
                if unpacked is not None:
                    data.update(files=files, version=version)
                    self._save(data, publish)
                # 2.1 runs LSFG 4.0 for a profile that names no model: the 3.1 ones get theirs.
                upgraded = preserve_config and self._config_outdated(data)
                if not preserve_config or upgraded:
                    if preserve_config:
                        known[self.config_path] = sha256(self.config_path)
                    attempt["step"] = "publish_config"
                    self._write_config(data, publish)
                    attempt["config"] = "upgraded" if preserve_config else "recreated" if had_installation else "created"
                attempt["step"] = "verify"
                if not self._check_config():
                    attempt["config"] = "missing"
                    raise LsfgError("lsfg_conflict")
                for relative, expected in files.items():
                    target = self.local / relative
                    self._safe_path(target, self.home)
                    if not target.is_file() or sha256(target) != expected:
                        attempt["files"][relative] = "changed_during_install"
                        raise LsfgError("lsfg_conflict")
                attempt.update(state="done", step="complete", config_preserved=preserve_config and not upgraded,
                               retained=sorted(files.keys() - staged.keys()))
            except Exception as error:
                failed = self._rollback(published, displaced)
                code = ("lsfg_restore_failed" if failed else "lsfg_write_failed" if isinstance(error, OSError)
                        else getattr(error, "code", type(error).__name__))
                attempt.update(state="rollback_failed" if failed else "rolled_back" if published or displaced else "blocked",
                               error=code)
                if failed or isinstance(error, OSError):
                    raise LsfgError(code) from error
                raise
            else:
                for path in displaced.values():
                    path.unlink(missing_ok=True)
            finally:
                for path in staged.values():
                    path.unlink(missing_ok=True)
            return self.status()

    def uninstall(self, *, preserve_profiles=False) -> dict:
        with self._lock:
            data = self._manifest()
            installed = bool(data["files"] or data.get("native"))
            if not installed and not (preserve_profiles and (data["profiles"] or data.get("paused"))):
                return self.status()
            for relative in self._own_layer(data):
                (self.local / relative).unlink()
            if installed and self.config_path.is_file() and not self._foreign_config():
                self.config_path.unlink()
            self._save(self._uninstalled(data, preserve_profiles))
            # Games whose launch options still ask for a Panel profile that no longer exists.
            return {**self.status(), "cleared": sorted({*data["profiles"], *data.get("paused", [])})}

    def _own_layer(self, data: dict) -> list[str]:
        """The installed files that are still the ones Panel wrote."""
        return [relative for relative, digest in data["files"].items()
                if (self.local / relative).is_file() and (not digest or sha256(self.local / relative) == digest)]

    @staticmethod
    def _uninstalled(data: dict, preserve_profiles: bool) -> dict:
        kept = data.get("foreign_backup")
        remaining = {"files": {}, "profiles": {}, **({"foreign_backup": kept} if kept else {})}
        if preserve_profiles:
            # Steam launch options are cleared. Keep preferences separate from active profiles.
            remaining["saved_profiles"] = {**data.get("saved_profiles", {}), **data["profiles"]}
            remaining["pending_clear"] = sorted({*data["profiles"], *data.get("paused", []), *data.get("pending_clear", [])})
        return remaining

    # ---- another tool's lsfg-vk --------------------------------------------------------------
    def _tracked(self) -> dict[str, Path]:
        paths = [] if self.arm else [self.local / name for name in LAYER_FILES]
        return {path.relative_to(self.home).as_posix(): path for path in (*paths, self.config_path)}

    @staticmethod
    def _recorded(data: dict) -> dict[str, dict]:
        record = data.get("foreign_backup") or {}
        rows = [record, *record.get("older", [])] if record else []
        return {Path(str(row.get("dir"))).name: row for row in rows}

    def _backups(self, data: dict) -> list[dict]:
        """The copies set aside that are still on disk, the one to go back to first. Folders the manifest lost come last.

        The manifest only gives the order: the folders are always Panel's own next to it, and the items the tracked files."""
        root = self.manifest_path.parent
        rows = self._recorded(data)
        names = [*rows, *sorted(path.name for path in root.glob(BACKUP_DIR + "*"))]
        stored = []
        for name in dict.fromkeys(names):
            if not re.fullmatch(re.escape(BACKUP_DIR) + r"(-\d+)?", name):
                continue
            at = rows.get(name, {}).get("at")
            stored.append({"dir": str(root / name), "items": [item for item in self._tracked() if exists(root / name / item, root)],
                           "at": at if type(at) in (int, float) else 0})
        return [row for row in stored if row["items"]]

    @staticmethod
    def _with_backups(data: dict, backups: list[dict]) -> dict:
        data = {key: value for key, value in data.items() if key != "foreign_backup"}
        if backups:
            first, *older = backups
            data["foreign_backup"] = {**first, **({"older": older} if older else {})}
        return data

    def _new_backup_dir(self) -> Path:
        index = 1
        while True:
            path = self.manifest_path.parent / (BACKUP_DIR if index == 1 else f"{BACKUP_DIR}-{index}")
            if not path.is_symlink() and not any(os.path.lexists(path / item) for item in self._tracked()):
                return path
            index += 1

    def _ends(self, source: Path, target: Path) -> tuple[Path, Path, Path, Path]:
        state = self.manifest_path.parent
        return (source, state if state in source.parents else self.home, target, state if state in target.parents else self.home)

    def _move(self, source: Path, target: Path) -> None:
        source, source_root, target, target_root = self._ends(source, target)
        try:
            move_entry(source, source_root, target, target_root, target_root == self.home)
        except UnsafePath:
            raise LsfgError("lsfg_conflict") from None

    def _check_moves(self, action: str, moves: list[tuple[Path, Path]], **items) -> None:
        self.exchange = {"action": action, "state": "refused", **items}
        try:
            for move in moves:
                check_move(*self._ends(*move))
        except UnsafePath:
            raise LsfgError("lsfg_conflict") from None

    def _exchange(self, action: str, data: dict, pending: dict, moves: list[tuple[Path, Path]], **items) -> None:
        self._check_moves(action, moves, **items)
        self.exchange["state"] = "started"
        # Both places are on record before the first move, so an interrupted one loses track of nothing.
        self._save(pending)
        done = []
        try:
            for source, target in moves:
                self._move(source, target)
                done.append((source, target))
        except (OSError, LsfgError) as error:
            try:
                for source, target in reversed(done):
                    self._move(target, source)
            except (OSError, LsfgError):
                self.exchange["state"] = "incomplete"
                raise LsfgError("lsfg_restore_failed") from error
            self.exchange["state"] = "undone"
            self._save(data)
            raise
        self.exchange["state"] = "done"

    def adopt_foreign(self) -> dict:
        """Set another tool's layer and config aside, restorable, so Panel's own can go in."""
        with self._lock:
            self.exchange = {}
            if not self._foreign():
                raise LsfgError("lsfg_not_foreign")
            data = self._manifest()
            paths = {item: path for item, path in self._tracked().items()
                     if os.path.lexists(path) and not self._panels(item, data)}
            items = list(paths)
            backup = self._new_backup_dir()
            retained = {name: digest for name, digest in data["files"].items()
                        if _home_item(name) not in items}
            backups = self._backups(data)
            added = {"dir": str(backup), "items": items, "at": time.time()}
            pending = self._with_backups({**data, "files": retained}, [added, *backups])
            pending.pop("native", None)
            self._exchange("adopt", data, pending, [(path, backup / item) for item, path in paths.items()],
                           returned=[], set_aside=items)
            self._drop_repeated(pending, added, backups)
            return self.status()

    def _panels(self, item: str, data: dict) -> bool:
        if item == CONFIG:
            return not self._foreign_config()
        return self._pristine(self.home / item, data["files"].get(Path(item).relative_to(".local").as_posix()))

    def _drop_repeated(self, data: dict, added: dict, backups: list[dict]) -> None:
        """Forget the earlier copies that hold exactly what `added` does. The adoption is already done: a failure keeps them."""
        root = self.manifest_path.parent
        folder = Path(added["dir"])
        try:
            for row in backups:
                other = Path(row["dir"])
                if row["items"] != added["items"] or not all(same_file(folder / item, root, other / item, root) for item in added["items"]):
                    continue
                for item in row["items"]:
                    remove(other / item, root)
                prune(other, root)
            self._save(self._with_backups(data, self._backups(data)))
        except (OSError, UnsafePath, LsfgError):
            pass

    def switch_to_foreign(self) -> dict:
        with self._lock:
            self.exchange = {}
            data = self._manifest()
            if not self._backups(data):
                if data.get("pending_clear"):
                    return {**self.status(), "cleared": data["pending_clear"]}
                raise LsfgError("lsfg_no_backup")
            remaining = self._uninstalled(data, preserve_profiles=True)
            return {**self._bring_back(data, remaining, self._own_layer(data)), "cleared": remaining["pending_clear"]}

    def confirm_clear(self, appid: str) -> None:
        with self._lock:
            data = self._manifest()
            if appid in data.get("pending_clear", []):
                data["pending_clear"].remove(appid)
                self._save(data)

    def _return_plan(self, data: dict, leaving: list[str]) -> dict:
        """What comes back and what it replaces. The first copy goes first; what neither it nor the home has comes from
        the last copy set aside with it. The layer's files only make sense together: they come from one copy, and
        replace every one in place."""
        backups = self._backups(data)
        root = self.manifest_path.parent
        aside = self._new_backup_dir()
        recorded = self._recorded(data)
        own = {_home_item(name) for name in leaving}
        present = [item for item, path in self._tracked().items() if item not in own and os.path.lexists(path)]
        plan = {"same": [], "returned": [], "set_aside": [], "backups": backups, "aside": aside, "moves": []}
        out, back = plan["moves"], []
        out += [(self.local / name, root / PANEL_LAYER / name) for name in leaving]
        if CONFIG in present and not self._foreign_config():
            present.remove(CONFIG)
            out.append((self.config_path, root / PANEL_CONFIG))
        for group in ([item for item in self._tracked() if item != CONFIG], [CONFIG]):
            here = [item for item in present if item in group]
            rows = [row for row in backups if any(item in group for item in row["items"])]
            if not rows:
                continue

            def came_back(row):
                """Files an interrupted return had already moved out of this copy."""
                listed = recorded.get(Path(row["dir"]).name, {}).get("items") or []
                return [item for item in here if item in listed and item not in row["items"]]

            row = next((row for row in rows if came_back(row)), rows[0] if rows[0] is backups[0] else None)
            if row is None:
                if here:
                    continue
                row = max(rows, key=lambda row: row["at"])
            moved = came_back(row)
            replaced = [item for item in here if item not in moved]
            items = [item for item in row["items"] if item in group]
            folder = Path(row["dir"])
            plan["returned"] += items
            if items == replaced and all(same_file(folder / item, root, self.home / item, self.home) for item in items):
                plan["same"] += [folder / item for item in items]
                continue
            plan["set_aside"] += replaced
            out += [(self.home / item, aside / item) for item in replaced]
            back += [(folder / item, self.home / item) for item in items]
        out += back
        return plan

    def restore_foreign(self) -> dict:
        """Put the first copy back. Files written since take its place in the backup, last in line."""
        with self._lock:
            self.exchange = {}
            data = self._manifest()
            if not self._backups(data):
                raise LsfgError("lsfg_no_backup")
            if self._ours():
                raise LsfgError("lsfg_installed")
            return self._bring_back(data, data, [])

    def _bring_back(self, data: dict, remaining: dict, leaving: list[str]) -> dict:
        """Swap what is in place, `leaving` included, for the first copy. `remaining` is the manifest once it is done."""
        plan = self._return_plan(data, leaving)
        root = self.manifest_path.parent
        replaced = [{"dir": str(plan["aside"]), "items": plan["set_aside"], "at": time.time()}] if plan["set_aside"] else []
        self._drop_panel_files(root)
        # Panel's files stay on record until they are gone: cut short, none of them passes for another tool's.
        pending = self._with_backups({**remaining, "files": data["files"]}, [*plan["backups"], *replaced])
        self._exchange("restore", data, pending, plan["moves"], returned=plan["returned"], set_aside=plan["set_aside"])
        try:
            for path in plan["same"]:
                remove(path, root)
            # The other tool is already back: what can't be deleted now goes with the next return.
            with contextlib.suppress(OSError):
                self._drop_panel_files(root)
        except UnsafePath:
            raise LsfgError("lsfg_conflict") from None
        for row in plan["backups"]:
            prune(Path(row["dir"]), root)
        self._save(self._with_backups(remaining, self._backups(pending)))
        return self.status()

    @staticmethod
    def _drop_panel_files(root: Path) -> None:
        layer = root / PANEL_LAYER
        if exists(root / PANEL_CONFIG, root):
            remove(root / PANEL_CONFIG, root)
        if exists(layer, root):
            for name in files_under(layer, root) or ():
                remove(layer / name, root)
            prune(layer, root)

    def _foreign_files(self) -> dict:
        tracked = self._tracked()
        others = {} if self.arm else {_home_item(name): self.local / name for name in NATIVE_LAYER_FILES}
        owned = {_home_item(name): digest for name, digest in self._manifest()["files"].items()}
        present = {}
        for item, path in {**tracked, **others}.items():
            try:
                info = path.lstat()
                row = present[item] = {"uid": info.st_uid, "size": info.st_size, "modified": info.st_mtime}
                if not stat.S_ISREG(info.st_mode):
                    row["kind"] = "symlink" if stat.S_ISLNK(info.st_mode) else "other"
                elif path == self.config_path:
                    with path.open("rb") as config:
                        head = config.read(4096)
                    row["writer"] = "panel" if head.startswith(MARKER.encode()) else "decky-lsfg-vk" if b"decky-lsfg-vk" in head else "unknown"
                elif item in tracked:
                    row["writer"] = "panel" if sha256(path) == owned.get(item) else "unknown"
            except FileNotFoundError:
                continue
            except OSError as error:
                present[item] = {"error": type(error).__name__}
        return {"present": present, "backups": [
            {"items": row["items"], "clashing": [item for item in row["items"] if os.path.lexists(self.home / item)]}
            for row in self._backups(self._manifest())]}

    # ---- per-game profiles -------------------------------------------------------------------
    def set_game(self, appid: str, name: str, config: dict | None, exe: str | None = None) -> dict:
        """Returns the environment the game's launch options must carry (empty when it is off)."""
        with self._lock:
            ours, foreign = self._ours(), self._foreign_config()
            # Turning a game off never needs the layer or the config: refusing it would leave Panel's launch options behind.
            if config is not None and (foreign or not ours):
                raise LsfgError("lsfg_missing" if not ours else "lsfg_foreign")
            data = self._manifest()
            paused = [a for a in data.get("paused", []) if a != appid]
            if config is None:
                # A running game still asks for its profile by name: keep it, generating nothing.
                if data["profiles"].pop(appid, None) is not None:
                    paused.append(appid)
            else:
                multiplier = int(config.get("multiplier", 2))
                flow_scale = _flow_scale(config)
                model = config.get("model", LSFG3)
                if multiplier not in MULTIPLIERS or flow_scale is None or model not in (LSFG4, LSFG3) or (model == LSFG4 and self.arm):
                    raise LsfgError("lsfg_invalid")
                # An older layer would run LSFG 3.1 under the Lossless Scaling 4 name.
                if model == LSFG4 and not supports_model(data.get("version")):
                    raise LsfgError("lsfg_update")
                manual = bool(config.get("flow_manual")) or flow_scale not in FLOW_PRESETS.values()
                data["profiles"][appid] = {
                    "name": str(name or appid)[:80],
                    "multiplier": multiplier,
                    "flow": _nearest_preset(flow_scale),
                    "flow_scale": flow_scale,
                    "flow_manual": manual,
                    "manual_scale": flow_scale if manual else _flow_scale({"flow_scale": config.get("manual_scale")}),
                    "performance": bool(config.get("performance", True)),
                    # Without one a profile is LSFG 3.1, as every profile saved before lsfg-vk 2.1.
                    **({"model": LSFG4} if model == LSFG4 else {}),
                    **({"hdr": True} if config.get("hdr") is True and not self.arm else {}),
                    "exe": Path(exe).name if exe else None,
                }
                if appid in data.get("saved_profiles", {}):
                    data["saved_profiles"][appid] = data["profiles"][appid]
                if appid in data.get("pending_clear", []):
                    data["pending_clear"].remove(appid)
            data["paused"] = paused[-PAUSED_LIMIT:]
            self._save(data)
            if ours and not foreign:
                self._write_config(data)
            if appid not in data["profiles"]:
                env = {}
            elif self.arm:
                env = {**LAUNCH_ENV, "LSFG_PROCESS": profile_name(appid),
                       "LSFG_CONFIG": shlex.quote(str(self.config_path))}
            else:
                env = self.launch_env(appid, data["profiles"][appid])
            return {"env": env, "profile": data["profiles"].get(appid)}

    def launch_env(self, appid: str, profile: dict) -> dict:
        # With HDR the session's own variables stand: Steam offers it to the game only while the screen shows it.
        return {**({} if profile.get("hdr") else LAUNCH_ENV), "LSFGVK_PROFILE": profile_name(appid),
                "LSFGVK_CONFIG": shlex.quote(str(self.config_path))}

    def _config_outdated(self, data: dict) -> bool:
        """Whether Panel's config has to be written again: it isn't valid TOML (an earlier Panel let a line break in a
        game's name through), or lsfg-vk ≥ 2.1 would run LSFG 4.0 for a 3.1 profile because it names no model."""
        try:
            written = {row.get("name"): row for row in tomllib.loads(self.config_path.read_text(encoding="utf-8")).get("profile", [])
                       if isinstance(row, dict)}
        except ValueError:
            return True
        if not supports_model(data.get("version")):
            return False
        return any(written.get(profile_name(appid), {}).get("model") != LSFG3
                   for appid, profile in data["profiles"].items() if profile.get("model") != LSFG4)

    def _sync_config(self) -> None:
        """Once per session: a layer an earlier Panel updated to 2.1 kept a config without models, so its 3.1 games ran
        LSFG 4.0. Only then, or when it isn't valid TOML, is Panel's config written again from its profiles; otherwise
        it stays byte for byte. A failed check is retried on the next read."""
        if self._config_synced or self._closed:
            return
        try:
            if self._ours() and not self._foreign() and self.config_path.is_file():
                data = self._manifest()
                if self._config_outdated(data):
                    self._write_config(data)
            self._config_synced = True
        except (OSError, LsfgError):
            pass

    def _write_config(self, data: dict, publish=None) -> None:
        if publish is None and self._foreign_config():
            raise LsfgError("lsfg_foreign")
        if self.arm:
            return self._write_native_config(data)
        self._write_bytes(self.config_path, self._render_config(data), publish)
        if publish is None:
            self._watch_log()

    def _render_config(self, data: dict) -> bytes:
        dll = find_dll(str(self.home))
        lines = [MARKER, "version = 2", "", "[global]", "allow_fp16 = true"]
        if not self._closed and self.runtime_log.prepare():
            lines += ["log_level = \"info\"", f"log_file = {_toml(str(self.runtime_log.path))}"]
        if dll:
            lines.append(f"dll = {_toml(str(dll))}")
        for appid in data.get("paused", []):
            if appid not in data["profiles"]:
                lines += ["", "[[profile]]", "name = " + _toml(profile_name(appid)), "multiplier = 1"]
        if not data["profiles"] and not data.get("paused"):
            lines += ["", "[[profile]]", "name = " + _toml(PLACEHOLDER)]
        models = supports_model(data.get("version"))
        for appid, profile in sorted(data["profiles"].items()):
            lines += ["", "# " + _comment(profile['name']), "[[profile]]", "name = " + _toml(profile_name(appid))]
            if profile.get("exe"):
                lines.append(f"active_in = [{_toml(profile['exe'])}]")
            lsfg4 = profile.get("model") == LSFG4
            # LSFG 4.0 is lsfg-vk's own default, which falls back to 3.1 instead of failing if Steam ever brings back
            # a DLL without it; 3.1 is named, or 2.1 would move those games to 4.0.
            if models and not lsfg4:
                lines.append(f"model = {_toml(LSFG3)}")
            lines += [
                f"multiplier = {profile['multiplier']}",
                f"flow_scale = {profile['flow_scale']}",
                # LSFG 4.0 has no light variant.
                f"performance_mode = {'true' if profile['performance'] and not lsfg4 else 'false'}",
            ]
        return ("\n".join(lines) + "\n").encode(errors="replace")

    def _write_native_config(self, data: dict) -> None:
        dll = find_dll(str(self.home), NATIVE_DLL_NAME)
        lines = [MARKER, "version = 1", "", "[global]"]
        if dll:
            lines.append(f"dll = {_toml(str(dll))}")
        lines.append("no_fp16 = false")
        for appid, profile in sorted(data["profiles"].items()):
            lines += [
                "", "# " + _comment(profile['name']), "[[game]]", "exe = " + _toml(profile_name(appid)),
                f"multiplier = {profile['multiplier']}",
                f"flow_scale = {profile['flow_scale']}",
                f"performance_mode = {'true' if profile['performance'] else 'false'}",
            ]
        self._write_bytes(self.config_path, ("\n".join(lines) + "\n").encode(errors="replace"))


def profile_name(appid: str) -> str:
    """Spaceless so `LSFGVK_PROFILE=` needs no quoting in Steam's launch options."""
    return f"pdc-{appid}"


def _flow_scale(config: dict) -> float | None:
    """`flow_scale` wins; a legacy preset name still works; neither means Panel's default. None when out of lsfg-vk's range."""
    if "flow_scale" in config:
        value = config["flow_scale"]
    elif "flow" in config:
        value = FLOW_PRESETS.get(config["flow"])
    else:
        value = FLOW_SCALE_DEFAULT
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    value = round(float(value), 2)
    return value if FLOW_SCALE_MIN <= value <= FLOW_SCALE_MAX else None


def _nearest_preset(scale: float) -> str:
    return min(FLOW_PRESETS, key=lambda name: abs(FLOW_PRESETS[name] - scale))


def _comment(value: str) -> str:
    """A game name on one comment line: a line break in a shortcut's name would start a TOML line of its own, and TOML
    allows no control character in a comment."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(value)).split())


def _toml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
