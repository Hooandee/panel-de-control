"""lsfg-vk: Lossless Scaling's frame generation as a Vulkan layer, for any game.

Panel runs its own copy: another name for the layer, its own folder and its own config, loaded only in the games Panel
launches with it. Other tools install lsfg-vk in one shared place and write over each other; nothing they add, change or
remove there reaches Panel's games, and `DISABLE_LSFGVK` keeps their layer out of them. Everything in Panel's folder is
Panel's, so whatever is missing or damaged is simply written again.

It needs `lsfg-vk.dll` from the user's own copy of Lossless Scaling on Steam (branch `lsfg-vk`); upstream only searches
the main library, so Panel always writes the path it found. Since 2.1.0 a profile picks its model: LSFG 4.0 when that
DLL carries its shaders, or LSFG 3.1. On ARM64 the layer is the user's own v1 build, with Panel's config.
"""

import contextlib
import hashlib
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
from collections.abc import Callable
from pathlib import Path

import device_tree
from . import games, ownership, safe_move
from .lsfg_logs import RuntimeLog
from .lsfg_shared import LAYER_FILES, MARKER, NATIVE_LAYER_FILES, SHARED_CONFIG, LsfgError, SharedLayer

LOSSLESS_APPID = "993090"
DLL_NAME = "lsfg-vk.dll"
NATIVE_DLL_NAME = "Lossless.dll"
LSFG4 = "lsfg-4.0"
LSFG3 = "lsfg-3.1"
# 2.0 rejects any key it doesn't know, `model` included; profiles saved before it ran LSFG 3.1.
MODEL_MIN = (2, 1, 0)
# lsfg-vk-pipeline/src/library.cpp: LSFG 4.0 reads these RT_RCDATA shaders, full and half precision.
LSFG4_RESOURCES = frozenset(range(101, 164))
# lsfg-vk.dll is a few MiB; anything far bigger isn't it, and the whole file is read.
DLL_MAX_BYTES = 64 * 1024 * 1024
# Panel's own folder, under ~/.local, and the names its layer goes by.
PRIVATE = "share/panel-de-control/lsfg-vk"
CONFIG = f".local/{PRIVATE}/conf.toml"
LAYER_NAME = "VK_LAYER_PDC_lossless"
# The loader keeps the first layer of each name it reads, even when its library is for the other architecture and fails.
LAYER_NAME_X86 = f"{LAYER_NAME}_x86"
# Where each file of the lsfg-vk archive goes. The loader only looks for manifests in its own folder.
INSTALLED = {name: f"{PRIVATE}/{Path(name).name}" if name.startswith("lib/")
             else name.replace("VkLayer_LSFGVK_frame_generation", "VkLayer_PDC_lossless") for name in LAYER_FILES}
X86_MANIFEST = next(name for name in LAYER_FILES if name.endswith(".x86.json"))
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
SAVED_LIMIT = 200
# Without gamescope's WSI layer nothing tells gamescope a frame is HDR. Steam still offers HDR to the game on an HDR
# screen (DXVK_HDR=1), whose frames would then show washed out: the two always go together.
LAUNCH_ENV = {"ENABLE_GAMESCOPE_WSI": "0", "DXVK_HDR": "0"}
# NonSteamLaunchers writes ENABLE_GAMESCOPE_WSI=0 inside GE-Proton, after the launch options. Vulkan's loader takes this one first.
# With gamescope's layer, Mesa 26 drops every generated frame unless they are shown in turn, which holds back a game the GPU can barely run.
HDR_ENV = {"ENABLE_GAMESCOPE_WSI": "1", "MESA_VK_WSI_PRESENT_MODE": "fifo",
           "VK_LOADER_LAYERS_ENABLE": "VK_LAYER_FROG_gamescope_wsi_x86_64,VK_LAYER_FROG_gamescope_wsi_x86,VK_LAYER_FROG_gamescope_wsi"}
DISPLAY_ENV = LAUNCH_ENV.keys() | HDR_ENV.keys()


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


class Lsfg(SharedLayer):
    def __init__(self, home: str, state_dir: Path, arm: bool | None = None):
        self.arm = device_tree.is_arm() if arm is None else arm
        self._lock = threading.RLock()
        self.home = Path(home)
        self.local = self.home / ".local"
        self.manifest_path = Path(state_dir) / "lsfg.json"
        self.config_path = self.home / CONFIG
        self.shared_config = self.home / SHARED_CONFIG
        self.runtime_log = RuntimeLog(self.home)
        self.sandbox_logs: dict[str, RuntimeLog] = {}
        self._closed = False
        self.installation: dict = {}
        self.exchange: dict = {}
        self._digests: dict = {}
        self.sandbox_errors: dict[str, str] = {}
        # Whether the screen in use can show HDR; None when it can't be known.
        self.screen_hdr: Callable[[], bool | None] = lambda: None

    # ---- state -------------------------------------------------------------------------------
    def _manifest(self) -> dict:
        try:
            data = json.loads(self.manifest_path.read_text())
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        # `files` is what an earlier Panel installed in the shared place, `private` Panel's own layer.
        for key in ("files", "profiles", "private", "flatpaks"):
            if not isinstance(data.get(key), dict):
                data[key] = {}
        data["profiles"] = {appid: profile for appid, profile in data["profiles"].items() if isinstance(profile, dict)}
        for profile in data["profiles"].values():
            preset = profile.get("flow")
            profile.setdefault("flow_scale", FLOW_PRESETS.get(preset, FLOW_SCALE_DEFAULT))
            # A saved value that matches a preset shows as that preset; any other is the manual one.
            profile.setdefault("flow_manual", profile["flow_scale"] not in FLOW_PRESETS.values())
            # Kept in step so a previous version, which only reads `flow`, still loads the profile.
            profile["flow"] = _nearest_preset(profile["flow_scale"])
        return data

    def _save(self, data: dict) -> None:
        self._write_bytes(self.manifest_path, json.dumps(data, indent=1).encode())

    def native_layer(self) -> bool:
        return all((self.local / f).is_file() for f in NATIVE_LAYER_FILES)

    def _ours(self) -> bool:
        """Whether Panel's layer is whole: every file there, exactly as Panel wrote it."""
        data = self._manifest()
        if self.arm:
            return bool(data.get("native")) and self.native_layer()
        try:
            return all(self._pristine(self.local / target, data["private"].get(name)) for name, target in INSTALLED.items())
        except OSError:
            return False

    def status(self) -> dict:
        with self._lock:
            self._sync()
            self._watch_log()
            dll = find_dll(str(self.home), NATIVE_DLL_NAME if self.arm else DLL_NAME)
            installed = self._ours()
            data = self._manifest()
            return {
                "arm": self.arm,
                "unavailable": "lsfg_arm_no_layer" if self.arm and not self.native_layer() else None,
                "installed": installed,
                "version": data.get("version") if installed else None,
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
        if self._closed or self.arm or not self.config_path.is_file():
            return
        try:
            config = tomllib.loads(self.config_path.read_text())
            settings = config.get("global")
            if isinstance(settings, dict) and settings.get("log_file") == str(self.runtime_log.path):
                if not self.runtime_log.running and self.runtime_log.prepare():
                    self.runtime_log.start()
        except (OSError, ValueError):
            pass

    def log_for(self, appid: str) -> RuntimeLog:
        """The log the game's layer writes: a Flatpak's sandbox only reaches its own."""
        app = self._manifest()["flatpaks"].get(appid)
        return self._sandbox_log(app) if app else self.runtime_log

    def _sandbox_log(self, app: str) -> RuntimeLog:
        return self.sandbox_logs.setdefault(app, RuntimeLog(self.home, path=self._sandbox_config(app).with_name("runtime.log")))

    def report(self) -> dict:
        with self._lock:
            flatpaks = sorted(set(self._manifest()["flatpaks"].values()))
            return {**self.status(), "installation": self.installation, "flatpaks": flatpaks, "flatpak_errors": self.sandbox_errors, "foreign_files": self._foreign_files(),
                    "runtime_log": self.runtime_log.report(), "flatpak_logs": {app: self._sandbox_log(app).report() for app in flatpaks}}

    def close(self):
        self._closed = True
        for log in (self.runtime_log, *self.sandbox_logs.values()):
            log.close()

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

    def _read(self, path: Path) -> bytes | None:
        """A regular file's content, or None. In the user's home it is read with the user's permissions: any folder
        there can become a link at any moment."""
        with ownership.as_owner(None if path == self.manifest_path else self.home):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError:
                return None
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                os.close(fd)
                return None
            with os.fdopen(fd, "rb") as handle:
                return handle.read()

    def _write_bytes(self, path: Path, content: bytes) -> None:
        """Replace `path` whole or not at all. Whatever took its name gives way; its folder is never a link."""
        if path == self.manifest_path:
            self._safe_path(path.parent, path.parent)
            self._replace(path, content)
            return
        self._safe_path(path.parent, self.home)
        try:
            with ownership.as_owner(self.home):
                self._replace(path, content)
        except PermissionError:
            try:
                safe_move.own_folders(path, self.home)
            except safe_move.UnsafePath:
                raise LsfgError("lsfg_conflict") from None
            with ownership.as_owner(self.home):
                self._replace(path, content)

    @staticmethod
    def _replace(path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".lsfg-", dir=path.parent)
        staged = Path(name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                os.fchmod(handle.fileno(), 0o644)
                handle.flush()
                os.fsync(handle.fileno())
            if path.is_dir() and not path.is_symlink():
                path.rename(path.with_name(f"{path.name}.before-panel-{time.time_ns()}"))
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)

    def _unlink(self, path: Path) -> None:
        with ownership.as_owner(None if path == self.manifest_path else self.home):
            path.unlink(missing_ok=True)

    def install_native(self) -> dict:
        """ARM64: drive the user's own v1 layer without touching it; only Panel's config is written."""
        with self._lock:
            if not self.arm or not self.native_layer():
                raise LsfgError("lsfg_arm_no_layer")
            data = self._manifest()
            data.update(native=True, version="native-v1")
            try:
                self._save(data)
                self._sync()
            except OSError as error:
                raise LsfgError("lsfg_write_failed") from error
            return self.status()

    def _payload(self, unpacked: Path) -> dict[str, bytes]:
        """What Panel installs from an lsfg-vk archive: its libraries, and its manifests under Panel's name."""
        contents = {}
        for name in LAYER_FILES:
            source = unpacked / name
            self._safe_path(source, unpacked)
            content = self._read(source) if unpacked == self.local else source.read_bytes() if source.is_file() else None
            if content is None:
                raise LsfgError("lsfg_archive")
            if name.endswith(".json"):
                try:
                    manifest = json.loads(content)
                    layer = manifest["layer"]
                    library = self.local / INSTALLED["lib/" + Path(layer["library_path"]).name]
                except (ValueError, KeyError, TypeError):
                    raise LsfgError("lsfg_archive") from None
                layer.update(name=LAYER_NAME_X86 if name == X86_MANIFEST else LAYER_NAME, library_path=str(library), enable_environment={"PDC_LOSSLESS": "1"},
                             disable_environment={"PDC_LOSSLESS_OFF": "1"})
                content = json.dumps(manifest, indent=2).encode()
            contents[name] = content
        return contents

    def install(self, unpacked: Path, version: str, before_commit=None) -> dict:
        """Panel's layer from an unpacked archive, over whatever is in its folder. A failure puts back what was there."""
        if self.arm:
            raise LsfgError("lsfg_arm_no_layer")
        with self._lock:
            attempt = self.installation = {"state": "checking", "step": "archive", "files": {}}
            before: dict[Path, bytes | None] = {}
            try:
                contents = self._payload(unpacked)
                if before_commit is not None:
                    before_commit()
                attempt["step"] = "layer"
                data = self._manifest()
                targets = {name: self.local / target for name, target in INSTALLED.items()}
                for path in (*targets.values(), self.config_path, self.manifest_path):
                    before[path] = self._read(path)
                for name, path in targets.items():
                    attempt["files"][name] = "kept" if before[path] == contents[name] else "replaced" if before[path] is not None else "created"
                    if before[path] != contents[name]:
                        self._write_bytes(path, contents[name])
                attempt["step"] = "manifest"
                data.update(private={name: hashlib.sha256(content).hexdigest() for name, content in contents.items()}, version=version)
                self._save(data)
                attempt["step"] = "config"
                if self._config_outdated(data):
                    self._write_config(data)
                attempt.update(state="done", step="complete")
            except Exception as error:
                failed = self._put_back(before)
                code = ("lsfg_restore_failed" if failed else "lsfg_write_failed" if isinstance(error, OSError)
                        else getattr(error, "code", type(error).__name__))
                attempt.update(state="rollback_failed" if failed else "rolled_back" if before else "blocked", error=code)
                if failed or isinstance(error, OSError):
                    raise LsfgError(code) from error
                raise
            return self.status()

    def _put_back(self, before: dict[Path, bytes | None]) -> bool:
        failed = False
        for path, content in before.items():
            try:
                if content is None:
                    self._unlink(path)
                elif self._read(path) != content:
                    self._write_bytes(path, content)
            except (OSError, LsfgError):
                failed = True
        return failed

    def _sync(self) -> None:
        """Leave Panel's install as it should be, from what is on this disk: an earlier Panel's layer moves to its own
        folder and a config that is missing, damaged or out of date is written again. One that is fine stays byte for byte."""
        if self._closed:
            return
        try:
            data = self._manifest()
            if (data.get("native") if self.arm else data["files"]) and not self.config_path.exists() and self._shared_ours():
                edited = self._read(self.shared_config)
                if edited is not None and MARKER.encode() in edited:
                    self._write_bytes(self.config_path, edited)
            if not self.arm and not data["private"] and data["files"] and len(self._own_layer(data)) == len(LAYER_FILES):
                self.install(self.local, data.get("version") or "")
                data = {**self._manifest(), "shared_version": data.get("version")}
                self._save(data)
            self._rename_x86(data)
            if (data.get("native") if self.arm else data["private"]) and self._config_outdated(data):
                self._write_config(data)
            else:
                self._write_sandboxes(data)
        except (OSError, LsfgError):
            pass  # tried again on the next read

    def _rename_x86(self, data: dict) -> None:
        """Panel 0.121.0 gave both architectures the same layer name."""
        path = self.local / INSTALLED[X86_MANIFEST]
        digest = data["private"].get(X86_MANIFEST)
        content = self._read(path) if digest else None
        if content is None:
            return
        try:
            manifest = json.loads(content)
            if manifest["layer"]["name"] not in (LAYER_NAME, LAYER_NAME_X86):
                return
            manifest["layer"]["name"] = LAYER_NAME
        except (ValueError, KeyError, TypeError):
            return
        # Also when it was renamed already and only the record of it is missing.
        if hashlib.sha256(json.dumps(manifest, indent=2).encode()).hexdigest() != digest:
            return
        manifest["layer"]["name"] = LAYER_NAME_X86
        renamed = json.dumps(manifest, indent=2).encode()
        if content != renamed:
            self._write_bytes(path, renamed)
        data["private"][X86_MANIFEST] = hashlib.sha256(renamed).hexdigest()
        self._save(data)

    # ---- Flatpak launchers -------------------------------------------------------------------
    def set_flatpak(self, appid: str, app: str | None) -> None:
        """Which Flatpak starts the game, if any. Its sandbox hides Panel's layer: it gets its own copy."""
        with self._lock:
            data = self._manifest()
            if self.arm or data["flatpaks"].get(appid) == app:
                return
            data["flatpaks"].pop(appid, None)
            if app:
                data["flatpaks"][appid] = app
            self._save(data)

    def _sandbox(self, app: str) -> Path:
        """The Flatpak's XDG_DATA_HOME, where its Vulkan loader looks for layers without any extra permission."""
        return self.home / ".var/app" / app / "data"

    def _sandbox_files(self, app: str) -> dict[str, Path]:
        return {name: self._sandbox(app) / Path(target).relative_to("share") for name, target in INSTALLED.items()}

    def _sandbox_config(self, app: str) -> Path:
        return self._sandbox(app) / Path(PRIVATE).relative_to("share") / "conf.toml"

    def _sandbox_dll(self, app: str) -> Path:
        return self._sandbox_config(app).with_name(DLL_NAME)

    def _write_sandboxes(self, data: dict) -> None:
        self.sandbox_errors = {}
        if self.arm or not data["flatpaks"]:
            return
        whole = self._ours()
        for app in sorted(set(data["flatpaks"].values())):
            try:
                if not whole:
                    raise LsfgError("lsfg_missing")
                self._write_sandbox(app, data)
            except (OSError, LsfgError, ValueError, LookupError, TypeError) as error:
                self.sandbox_errors[app] = getattr(error, "code", type(error).__name__)

    def _write_sandbox(self, app: str, data: dict) -> None:
        root = self._sandbox(app).parent
        real = root.resolve()  # the user may keep the app's data in another drive

        def put(path, content):
            # The app can change anything in there: a link of its own must not take Panel out of its folder.
            self._safe_path(real / path.relative_to(root).parent, real)
            if self._read(path) != content:
                with ownership.as_owner(self.home):
                    self._replace(path, content)

        files = self._sandbox_files(app)
        for name, path in files.items():
            digest = data["private"].get(name)
            if name.endswith(".json"):
                manifest = json.loads(self._read(self.local / INSTALLED[name]) or b"{}")
                manifest["layer"]["library_path"] = str(files["lib/" + Path(manifest["layer"]["library_path"]).name])
                put(path, json.dumps(manifest, indent=2).encode())
                continue
            with contextlib.suppress(OSError):
                if self._pristine(path, digest):
                    continue
            put(path, self._read(self.local / INSTALLED[name]) or b"")
        log = self._sandbox_log(app)
        logged = not self._closed and log.prepare()
        if logged:
            log.start()
        config = [f"log_file = {_toml(str(log.path))}\n".encode() if line.startswith(b"log_file") else line
                  for line in (self._read(self.config_path) or b"").splitlines(True)
                  if logged or not line.startswith((b"log_file", b"log_level"))]
        # Not every Flatpak sees Steam's library.
        dll, copy = find_dll(str(self.home)), self._sandbox_dll(app)
        if dll:
            # As the user: a link among their files must not lend root's permission to read.
            with ownership.as_owner(self.home), dll.open("rb") as handle:
                source = os.fstat(handle.fileno())
                if not stat.S_ISREG(source.st_mode) or source.st_size > DLL_MAX_BYTES:
                    raise LsfgError("lsfg_dll")
                try:
                    current = copy.stat()
                    same = (current.st_size, current.st_mtime_ns) == (source.st_size, source.st_mtime_ns)
                except OSError:
                    same = False
                content = None if same else handle.read(DLL_MAX_BYTES)
            if content is not None:
                put(copy, content)
                with ownership.as_owner(self.home):
                    os.utime(copy, ns=(source.st_mtime_ns, source.st_mtime_ns), follow_symlinks=False)
            config = [f"dll = {_toml(str(copy))}\n".encode() if line.startswith(b"dll = ") else line for line in config]
        put(self._sandbox_config(app), b"".join(config))

    def uninstall(self) -> dict:
        with self._lock:
            data = self._manifest()
            if not (data["files"] or data["private"] or data.get("native")):
                return self.status()
            for path in (*(self.local / target for target in INSTALLED.values()), self.config_path):
                self._safe_path(path.parent, self.home)
                if path.is_file() or path.is_symlink():
                    self._unlink(path)
            for app in set(data["flatpaks"].values()):
                for path in (*self._sandbox_files(app).values(), self._sandbox_config(app), self._sandbox_dll(app), self._sandbox_log(app).path):
                    with contextlib.suppress(OSError, LsfgError):
                        root = self._sandbox(app).parent
                        self._safe_path(root.resolve() / path.relative_to(root).parent, root.resolve())
                        self._unlink(path)
            self.retire_shared()
            left = self._manifest()
            kept = {key: left[key] for key in ("foreign_backup",) if key in left}
            self._save(kept)
            return {**self.status(), "cleared": sorted({*data["profiles"], *data.get("paused", [])})}

    # ---- per-game profiles -------------------------------------------------------------------
    def set_game(self, appid: str, name: str, config: dict | None, exe: str | None = None, written: dict | None = None) -> dict:
        """Returns the environment the game's launch options must carry (empty when it is off)."""
        with self._lock:
            # Turning a game off never needs the layer: refusing it would leave Panel's launch options behind.
            if config is not None and not self._ours():
                raise LsfgError("lsfg_missing")
            data = self._manifest()
            paused = [a for a in data.get("paused", []) if a != appid]
            if config is None:
                # A running game still asks for its profile by name: keep it, generating nothing.
                turned_off = data["profiles"].pop(appid, None)
                if turned_off is not None:
                    paused.append(appid)
                    saved = {key: value for key, value in data.get("saved_profiles", {}).items() if key != appid}
                    data["saved_profiles"] = dict([*saved.items(), (appid, turned_off)][-SAVED_LIMIT:])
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
                    **({"hdr": False} if config.get("hdr") is False and not self.arm else {}),
                    "exe": Path(exe).name if exe else None,
                }
                if appid in data.get("saved_profiles", {}):
                    data["saved_profiles"][appid] = data["profiles"][appid]
                if appid in data.get("pending_clear", []):
                    data["pending_clear"].remove(appid)
            data["paused"] = paused[-PAUSED_LIMIT:]
            before = self._read(self.manifest_path)
            try:
                self._save(data)
                if data.get("native") if self.arm else data["private"]:
                    self._write_config(data)
                if config is not None and data["flatpaks"].get(appid) in self.sandbox_errors:
                    raise LsfgError("lsfg_write_failed")
            except (OSError, LsfgError) as error:
                # Saved without its config the game would show as on and generate nothing. Off only needs to be saved.
                if config is not None or appid in self._manifest()["profiles"]:
                    self._put_back({self.manifest_path: before})
                    raise LsfgError(getattr(error, "code", "lsfg_write_failed")) from error
            profile = data["profiles"].get(appid)
        # Out of the lock: reading the screen may take seconds.
        return {"env": self.launch_env(appid, profile, written) if profile else {}, "profile": profile}

    def launch_env(self, appid: str, profile: dict, written: dict | None = None) -> dict:
        """`written` is what the game launches with now: on a screen that can't be read it keeps its way of showing frames."""
        app = self._manifest()["flatpaks"].get(appid)
        config = shlex.quote(str(self._sandbox_config(app) if app else self.config_path))
        if self.arm:
            return {**LAUNCH_ENV, "LSFG_PROCESS": profile_name(appid), "LSFG_CONFIG": config}
        # Another tool's lsfg-vk, of either generation, loads in every game: two would both generate frames.
        hdr = profile.get("hdr") is not False and self.screen_hdr()
        if hdr is None:
            hdr = not LAUNCH_ENV.items() <= (written or {}).items()
        display = HDR_ENV if hdr else LAUNCH_ENV
        return {**display, "PDC_LOSSLESS": "1", "DISABLE_LSFGVK": "1", "DISABLE_LSFG": "1",
                "LSFGVK_PROFILE": profile_name(appid), "LSFGVK_CONFIG": config}

    def _config_outdated(self, data: dict) -> bool:
        """Whether Panel's config has to be written again: missing, cut short, pointing at a Lossless Scaling that is no
        longer there, or with one of Panel's games missing or set to something else. What the user changed in the rest stays."""
        def parse(content: bytes) -> tuple[dict, str | None]:
            config = tomllib.loads(content.decode())
            rows = config.get("game" if self.arm else "profile", [])
            return {row["exe" if self.arm else "name"]: row for row in rows}, config.get("global", {}).get("dll")

        content = self._read(self.config_path)
        if content is None:
            return True
        try:
            written, configured = parse(content)
        except (KeyError, ValueError, TypeError, AttributeError):
            return True
        try:
            wanted, dll = parse(self._render_native_config(data) if self.arm else self._render_config(data))
        except KeyError:
            return False  # a profile that can't be written: trying again would fail the same
        if dll and configured != dll:
            return True
        # LSFG 4.0 is the layer's default: naming another model is what would change it.
        return any(written.get(name, {}).get(key) != value for name, row in wanted.items()
                   for key, value in {**({} if self.arm else {"model": None}), **row}.items())

    def _write_config(self, data: dict) -> None:
        content = self._render_native_config(data) if self.arm else self._render_config(data)
        self._write_bytes(self.config_path, content)
        # A game still launched with an earlier Panel's options reads the shared config, and takes changes live.
        if self._shared_ours() and (self.arm or data.get("shared_version") == data.get("version")):
            try:
                users = self._user_part()[1]
                self._write_bytes(self.shared_config, content + (f"\n{users}".encode() if users else b""))
            except (OSError, LsfgError):
                pass
        self._write_sandboxes(data)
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

    def _render_native_config(self, data: dict) -> bytes:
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
        return ("\n".join(lines) + "\n").encode(errors="replace")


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
