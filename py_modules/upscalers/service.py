"""Per-game OptiScaler installs: plan, apply with a hashed manifest, verify, undo."""

import copy
from collections import deque
import hashlib
import json
import os
import re
import shutil
import threading
import tempfile
import time
import uuid
import zipfile
from collections import Counter
from collections.abc import Iterable
from contextlib import contextmanager
from functools import cache, partial
from pathlib import Path

from ambient.adapters.known_paths import download_folders
from json_store import atomic_json_save
from shared_reading import SharedReading

from . import solution_plan, auto_recipes, prefix_dependencies, engine_updates, capture, catalog, diagnostics, eclipse, external_mods, game_config, games, helixsr, helixsr_fg, identify, image_settings, ini, keys, latest, launchers, launch_state, logread, lsfg, luma, mako, mhgu_hd, mhgu_recomp, ownership, pe_sign, recipe_catalog, recipes, scaler_transition, skyrim, user_deps, user_mods, wiki
from .assets import AssetCache, AssetError, sha256

HISTORY_LIMIT = 20
# The support report waits four seconds for this section; games stop being read past this point.
REPORT_BUDGET_S = 2.0
_JUNK = {"setup_linux.sh", "setup_windows.bat"}
_GRAPHICS_PROXIES = {"dxgi.dll", "d3d11.dll"}
_ALTERNATE_PROXIES = ("winmm.dll", "version.dll")
_SKYRIM_PROTECTED_PROXIES = _GRAPHICS_PROXIES.union(_ALTERNATE_PROXIES)
_ARCHIVE_DIRS = ("D3D12_Optiscaler",)
_UNSIGNED_HELPERS = frozenset({"dlssg_to_fsr3_amd_is_better.dll"})
_GENERATED = ("OptiScaler.log",)
_MHW_INI = "OptiScaler/plugins/MHW-FSR.ini"
_MHW_OVERRIDES = {"QualityOverrides.QualityRatioOverrideEnabled": "false", "Sharpness.OverrideSharpness": "false", "CAS.Enabled": "false"}
_MHW_LATENCY = "fakenvapi.LowLatencyOutput"
_MHW_PRESETS = {"native": "NativeAA", "quality": "Quality", "balanced": "Balanced", "performance": "Performance"}
_RESHADE_RUNTIME = ("ReShade.log",)


def auto_correction_decision(*, engine, protected, addon, generation, options, failed, fallback,
                             vulkan_native_available, attempted, allowed_releases) -> dict | None:
    if engine != "optiscaler" or protected or addon in ("anr", catalog.HELIXSR_FG_ROUTE):
        return None
    original = {"optiscaler_release": options.get("optiscaler_release") or "recommended",
                "vulkan_native": options.get("vulkan_native") is True}
    if fallback == "vulkan_textures" and vulkan_native_available and not original["vulkan_native"]:
        reason = fallback
        target = {**original, "vulkan_native": True}
    else:
        reason = fallback if fallback in ("fsr3_active", "backend_changed") else "short_session" if failed else None
        release = "stable" if generation >= 10 else "nightly"
        if reason is None or release not in allowed_releases:
            return None
        target = {**original, "optiscaler_release": release}
    if reason in attempted:
        return None
    return {"from": original, "to": target, "reason": reason, "state": "pending"}


def _is_reshade(relative: str) -> bool:
    return relative in ("ReShade.ini", "ReShade64.dll")


def _remove_storage_copies(target: Path, manifest: dict) -> None:
    """RE Engine games copy every library they load into _storage_, Panel's included; a copy identical to what Panel installed goes."""
    storage = target / "_storage_"
    try:
        if not storage.is_dir() or storage.is_symlink():
            return
        for relative, digest in manifest.get("files", {}).items():
            copy = storage / relative.rsplit("/", 1)[-1]
            if digest and copy.is_file() and not copy.is_symlink() and sha256(copy) == digest:
                copy.unlink()
    except OSError:
        pass


def _safe_dir(target: Path, name) -> Path | None:
    """A manifest folder that stays inside the game folder through no link; the manifest sits where the user can edit it."""
    if not isinstance(name, str) or not name or name.startswith(("/", "\\")) or ":" in name:
        return None
    parts = name.replace("\\", "/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    path = target
    for part in parts:
        path = path / part
        if path.is_symlink():
            return None
    try:
        path.resolve().relative_to(target.resolve())
    except (OSError, ValueError):
        return None
    return path


def _valid_dirs(target: Path, names) -> list[str]:
    return [name for name in names if _safe_dir(target, name) is not None]


def _remove_runtime_leftovers(folder: Path) -> None:
    """What a mod writes into the folder Panel created while it runs: logs and ImGui layouts; anything else there is the user's."""
    for path in folder.iterdir():
        name = path.name.lower()
        if (name.endswith(".log") or name.startswith("imgui") and name.endswith(".ini")) and path.is_file() and not path.is_symlink():
            path.unlink()


def _carry_of(target: Path, manifest: dict) -> dict:
    """A reinstall or switch keeps Panel's ReShade.ini and Luma folders; the install that follows must still count them as Panel's."""
    backups = manifest.get("backups", [])
    files = [name for name in {*manifest.get("files", {}), *manifest.get("carried", [])}
             if name == "ReShade.ini" and name not in backups and (target / name).is_file()]
    dirs = [name for name in _valid_dirs(target, manifest.get("dirs", [])) if (target / name).is_dir()]
    if not files and not dirs:
        return {}
    preexisting = manifest.get("preexisting")
    hashes = {name: sha256(target / name) for name in files}
    return {"files": files, "hashes": hashes, "dirs": dirs, **({"preexisting": preexisting} if isinstance(preexisting, list) else {})}


def _remove_luma_caches(target: Path, manifest: dict, owned: set) -> None:
    """Luma compiles shaders into .cso files inside the folder Panel's install created; those and the folders they leave empty go."""
    placed = {*manifest.get("files", {}), *manifest.get("backups", []), *owned}
    for directory in _valid_dirs(target, manifest.get("dirs", [])):
        if directory != "Luma" and not directory.startswith("Luma/"):
            continue
        folder = target / directory
        try:
            if not folder.is_dir() or folder.is_symlink():
                continue
            for shader in folder.rglob("*.cso"):
                if shader.is_file() and not shader.is_symlink() and shader.relative_to(target).as_posix() not in placed:
                    shader.unlink()
            for child in sorted((path for path in folder.rglob("*") if path.is_dir() and not path.is_symlink()),
                                key=lambda path: len(path.parts), reverse=True):
                if not any(child.iterdir()):
                    child.rmdir()
        except OSError:
            pass
# REFramework opens its menu over the game on first launch unless its config says otherwise; handhelds have no
# Insert key to close it, so Panel writes these keys into its config (uninstall puts the old values back).
REFRAMEWORK_CONFIG = "re2_fw_config.txt"
REFRAMEWORK_CLOSED = {"REFrameworkConfig_RememberMenuState": "true", "REFrameworkConfig_MenuOpen": "false"}
_SEEDED = (REFRAMEWORK_CONFIG,)
# REFramework's TemporalUpscaler quality combo: Performance, Balanced, Quality, UltraPerformance.
REFRAMEWORK_QUALITY = {"performance": "0", "balanced": "1", "quality": "2", "ultra": "3"}
REFRAMEWORK_UPSCALER_KEYS = ("TemporalUpscaler_Enabled", "TemporalUpscaler_UseNativeResolution", "TemporalUpscaler_UpscaleQuality")


def _reframework_upscaler_keys(choice: dict) -> dict[str, str | None]:
    """Panel's quality as REFramework's TemporalUpscaler settings: native renders at full size (its DLAA mode)."""
    quality = choice.get("quality")
    if quality == "native":
        return {"TemporalUpscaler_Enabled": "true", "TemporalUpscaler_UseNativeResolution": "true"}
    return {"TemporalUpscaler_Enabled": "true", "TemporalUpscaler_UseNativeResolution": "false",
            "TemporalUpscaler_UpscaleQuality": REFRAMEWORK_QUALITY.get(quality, "1")}


def _with_keys(text: str, values: dict[str, str | None]) -> str:
    """REFramework's flat `key=value` config with these keys set (None removes one); every other line kept."""
    lines, seen = [], set()
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else None
        if key in values:
            if key in seen or values[key] is None:
                continue
            seen.add(key)
            line = f"{key}={values[key]}"
        lines.append(line)
    lines += [f"{key}={value}" for key, value in values.items() if key not in seen and value is not None]
    return "\n".join(lines) + "\n"


def _keys(text: str, names) -> dict[str, str | None]:
    found: dict[str, str | None] = {name: None for name in names}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key.strip() in found:
            found[key.strip()] = value.strip()
    return found
HELIX_MARKER = "helixsr.json"
# Proton's own FSR 4 switch: the official name and the per-GPU names custom builds keep.
PROTON_FSR4_ENVS = ("FSR4_UPGRADE", "PROTON_FSR4_UPGRADE", "PROTON_FSR4_RDNA3_UPGRADE")
# What HelixSR's bridge leaves in the game for each way; gone means a game update or verify removed it.
HELIX_INSTALL_FILE = "helixsr-install.json"


# Native Linux games run without Proton; OptiScaler only hooks Windows executables.
NATIVE_ANALYSIS = {
    "candidates": [], "exe": None, "apis": [], "manual": False, "target": None,
    "inputs": {}, "dll_targets": [], "anti_cheat": False, "anti_cheat_kind": None, "foreign": False, "foreign_identity": None,
}


def _keep_component_attempt(restored: dict, current: dict) -> None:
    """Keep the latest diagnostic without treating a rolled-back transition as installed."""
    attempt = current.get("windows_components")
    if attempt and attempt != restored.get("windows_components"):
        restored["windows_components"] = {**attempt, "game_entry_restored": True}


def _component_error(report: dict, error: prefix_dependencies.DependencyError | OSError) -> str:
    code = getattr(error, "code", type(error).__name__)
    report["error"] = code
    if isinstance(error, prefix_dependencies.DependencyError) and error.detail:
        report["detail"] = str(error.detail)[:300]
    return code


class UpscalerError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.lookup: dict | None = None


def _foreign_kept(record: dict, state_dir: Path) -> bool:
    """Whether the copy of another tool's files holds any of them."""
    backup = Path(record["dir"])
    try:
        return any(external_mods.safe_move.exists(backup / name, state_dir) for name in (*record.get("items", ()), *record.get("swaps", ())))
    except (OSError, external_mods.safe_move.UnsafePath):
        return True


def _external_mods_error(error: Exception) -> UpscalerError:
    return UpscalerError("external_half_moved" if str(error) == "half_moved" else "external_failed")


def panel_resolution(drm: str = "/sys/class/drm") -> list[int] | None:
    """Native mode of the built-in panel (first connected eDP/DSI/LVDS), else any connected output."""
    connected = []
    try:
        names = sorted(os.listdir(drm))
    except OSError:
        return None
    for name in names:
        base = os.path.join(drm, name)
        try:
            with open(os.path.join(base, "status")) as status, open(os.path.join(base, "modes")) as modes:
                if status.read().strip() != "connected":
                    continue
                width, _, height = modes.readline().strip().partition("x")
                mode = [int(width), int(height.rstrip("i"))]
        except (OSError, ValueError):
            continue
        connected.append((not any(kind in name for kind in ("eDP", "DSI", "LVDS")), mode))
    return sorted(connected)[0][1] if connected else None


LAUNCH_SWAP_SCRIPT = """#!/usr/bin/env bash
# Panel de Control: start the game's exe instead of its anti-cheat launcher (PDC_LAUNCH_EXE=launcher.exe:game.exe).
from="${PDC_LAUNCH_EXE%%:*}"
to="${PDC_LAUNCH_EXE#*:}"
if [ -z "$from" ] || [ -z "$to" ] || [ "$from" = "$PDC_LAUNCH_EXE" ]; then exec "$@"; fi
exec "${@/%"$from"/"$to"}"
"""


def _small_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace") \
            if path.is_file() and not path.is_symlink() and path.stat().st_size < 1024 * 1024 else ""
    except OSError:
        return ""


def _launch_result(install: dict) -> dict:
    launch = install.get("launch") if isinstance(install.get("launch"), dict) else None
    return {"env": dict(launch["env"]), "wrappers": list(launch["wrappers"])} if launch else {}


def _overrides(install: dict) -> list[str]:
    """WINEDLLOVERRIDES entries Panel owns for an install: the proxy plus any recipe DLLs."""
    proxy = install.get("proxy", "dxgi.dll")
    names = [*([str(proxy).removesuffix(".dll")] if proxy else []), *install.get("native_dlls", [])]
    return [f"{name}=n,b" for name in dict.fromkeys(names)]


class UpscalerService:
    def __init__(self, home: str, state_dir: str, gpu: str, logger=None, proc: str = "/proc", drm: str = "/sys/class/drm", device: str = "", arc_mfg: bool = False):
        self.home = home
        self.gpu = gpu
        self.arc_mfg = gpu == "intel" and arc_mfg
        self.device = device
        self.logger = logger
        self._unactionable_logged: dict = {}
        self.proc = proc
        self.drm = drm
        self.search = identify.store_search
        self._identity_retried: set[str] = set()
        self.press = keys.press
        self.state_path = Path(state_dir) / "state.json"
        self.cache = AssetCache(Path(state_dir) / "cache", logger=logger)
        self.latest = latest.Resolver(Path(state_dir), logger=logger)
        self._fallbacks: dict[str, str] = {}
        self.lsfg = lsfg.Lsfg(home, Path(state_dir))
        self._lsfg_flatpaks_seen: set[str] = set()
        self._mako_starts: dict[str, tuple] = {}
        self._mesa_masked: frozenset | None = None
        self.mako = mako.Mako(home, Path(state_dir))
        self.lsfg.screen_hdr = self._screen_supports_hdr
        self._screen_seen: tuple[float, bool | None] = (float("-inf"), None)
        self._screen_lock = threading.Lock()
        self._session_wall: dict[str, deque] = {}
        self._correction_starts: dict[str, deque] = {}
        self._helix_fg_logs = helixsr_fg.RuntimeLogs()
        self._helix_fg_session: tuple[str, float, tuple | None] | None = None
        self._engine_lock = threading.RLock()
        self._image_lock = threading.RLock()
        self._state_lock = threading.RLock()
        self.overview = SharedReading(self._read_overview)
        self.mark_delay = MARK_DELAY_S
        self._pending_marks: dict[str, threading.Timer] = {}
        self._engine_checks = {}
        self.engine_game_running = lambda: False
        self.launch_receipts = launch_state.LaunchReceipts(Path(state_dir))
        self._finished_jobs: deque[dict] = deque(maxlen=8)
        self.scaler_transitions = scaler_transition.Checkpoints(Path(state_dir))
        self.correction_trials = scaler_transition.Checkpoints(Path(state_dir) / "correction-trials")
        self.helix = helixsr.HelixSR(home)
        self.wiki = wiki.WikiCache(Path(state_dir))
        self.user_files = user_deps.Store(Path(state_dir) / "user-files")
        self.user_mods = user_mods.Store(Path(state_dir) / "user-mods")
        self.eclipse = eclipse.Store(Path(home) / ".local/share/panel-de-control/eclipse")
        self._eclipse_busy = False
        self._mhgu_busy = False
        self._lock = threading.Lock()
        self._compat: dict[str, tuple[float, bool]] = {}
        self._job: dict | None = None
        self._auto_claims: dict[tuple[str, str, str], float] = {}
        self._steam_file_checks: dict[str, tuple[tuple, bool]] = {}
        self._deferred_corrections: dict[str, dict] = {}
        self._cancel = threading.Event()
        self.state = self._load()
        try:
            self.mako.recover_engine()
            self.mako.migrate_launchers()
        except (OSError, mako.MakoError):
            if logger:
                logger.warning("MAKO action=migrate_launchers code=failed")

    # ---- persistence ---------------------------------------------------------
    def _load(self) -> dict:
        try:
            data = json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            data = {}
        games_state = data.get("games") if isinstance(data, dict) else None
        if isinstance(games_state, dict):
            for entry in games_state.values():
                if not isinstance(entry, dict) or not isinstance(entry.get("history"), list):
                    continue
                for item in entry["history"]:
                    facts = item.get("facts") if isinstance(item, dict) else None
                    if isinstance(facts, dict) and "resolution" in facts and "resolution_source" not in facts:
                        # Older releases persisted initialization dimensions as current resolution.
                        facts.setdefault("initial_resolution", facts.pop("resolution"))
                        facts["resolution_source"] = "initialization_only"
        signatures = data.get("signatures") if isinstance(data, dict) else None
        signatures = {key: item for key, item in (signatures.items() if isinstance(signatures, dict) else ())
                      if ":" in str(key) and isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("signed"), bool)}
        catalog.MEASURED.update(signatures)
        return {"games": games_state if isinstance(games_state, dict) else {}, "signatures": signatures,
                "global_actions": data.get("global_actions", [])[-20:] if isinstance(data, dict) and isinstance(data.get("global_actions"), list) else []}

    def _save(self) -> None:
        with self._state_lock:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json_save(str(self.state_path), self.state)

    def _game_state(self, appid: str) -> dict:
        entry = self.state["games"].setdefault(appid, {})
        entry.setdefault("history", [])
        return entry

    def diagnostic_ini_request(self, appid: str, key: str, value: str) -> dict:
        try:
            _, path = self._ini_path(appid)
            return diagnostics.ini_request(path, key, value)
        except Exception:
            return {"key": str(key)[:120], "value_omitted": True}

    def record_action(self, appid: str, action: str, state: str, requested=None, error=None, *, installation=None) -> None:
        try:
            self._record_action(appid, action, state, requested, error, installation=installation)
        except Exception:
            if self.logger:
                self.logger.warning("Upscaler diagnostic history could not be recorded")

    def _record_action(self, appid: str, action: str, state: str, requested=None, error=None, *, installation=None) -> None:
        global_action = appid == "global"
        entry = {"actions": self.state.get("global_actions", [])} if global_action else self._game_state(str(appid))
        event = {"at": time.time(), "action": action[:60], "state": state,
                 "requested": diagnostics.fields(requested, diagnostics.REQUEST_KEYS)}
        if not global_action:
            event["snapshot"] = diagnostics.snapshot(entry.get("install"))
        if action == "lsfg_restore_foreign":
            try:
                status = self.lsfg.status()
                event["lsfg_profiles"] = {"active": len(status["profiles"]), "saved": len(status["saved_profiles"])}
            except Exception:
                event["lsfg_profiles"] = {"status": "unavailable"}
            if state != "started" and self.lsfg.exchange:
                event["lsfg_exchange"] = dict(self.lsfg.exchange)
        if action == "lsfg_game":
            try:
                profile = self.lsfg.status().get("profiles", {}).get(str(appid))
                event["applied_lsfg"] = {"enabled": profile is not None,
                    **diagnostics.fields(profile, ("multiplier", "flow_scale", "performance"))}
            except Exception:
                event["applied_lsfg"] = {"status": "unavailable"}
        if installation:
            event["installation"] = installation
        if action == "mako_game":
            try:
                profile = self.mako_status(str(appid)).get("profiles", {}).get(str(appid))
                event["applied_mako"] = {"enabled": profile is not None,
                    **diagnostics.fields(profile, ("enabled", "engine", "fg_mode", "mode", "multiplier", "target_fps", "max_multiplier", "flow", "flow_scale", "performance", "scaling_enabled", "scaling_factor", "scaling_sharpness"))}
            except Exception:
                event["applied_mako"] = {"status": "unavailable"}
        job = self.job()
        if job and str(job.get("appid")) == str(appid):
            event["job_id"] = job.get("id")
        if error:
            event["error"] = str(error)[:80]
            if job and str(job.get("appid")) == str(appid) and job.get("detail"):
                detail = diagnostics.error_detail(job["detail"])
                if detail:
                    event["detail"] = detail
        entry["actions"] = [*(entry.get("actions") or []), event][-20:]
        if global_action:
            self.state["global_actions"] = entry["actions"]
        self._save()

    # ---- read side -----------------------------------------------------------
    @staticmethod
    def _mod_frame_generation(appid: str, install: dict) -> str | None:
        recipe = recipes.recipe_for(str(appid)) if install.get("mod") else None
        return recipe.mod_frame_generation if recipe and install.get("mod") else None

    def _read_overview(self) -> dict:
        lines = cache(lambda: games.command_lines(self.proc))
        recovery = {}
        if self.state["games"]:
            recovery = self._reconcile_automatic()
            self._settle_deferred_corrections()
        installs = {}
        for appid, entry in tuple(self.state["games"].items()):
            restore = recovery.get(appid)
            install = entry.get("install") or (restore or {}).get("install")
            if isinstance(install, dict):
                installed = self._find(appid) if not restore and (install.get("game_build") or install.get("engine") == "dll") else None
                status = self._status(install, entry, check_dll=False)
                if installed and self._managed_dll_changed(appid, install, installed, lines):
                    status = "broken"
                attempt = _repair_view(entry, install)
                repair_build = self._auto_repair_build(appid, entry, installed, lines) if status == "broken" and not restore else None
                correction = _correction_view(entry, install)
                installs[appid] = {
                    "build": install.get("build"),
                    "configured_version": catalog.configured_version(install),
                    "proxy": install.get("proxy"),
                    "status": status,
                    "options": install.get("options") or {},
                    "fallback": self._last_fallback(install, entry),
                    "mod_fg": self._mod_frame_generation(appid, install),
                    "auto_repair": repair_build is not None,
                    **({"auto_repair_buildid": repair_build} if repair_build is not None else {}),
                    **({"auto_repair_attempt": attempt} if isinstance(attempt, dict) else {}),
                    **({"auto_correction": correction} if correction is not None else {}),
                    **({"auto_recovery": restore["operation"]} if restore else {}),
                }
        return {
            "gpu": self.gpu,
            "xemfg_available": self.arc_mfg,
            "device": self.device,
            "display": panel_resolution(self.drm),
            "preferred": catalog.preferred_build(self.gpu),
            "anr_build": catalog.anr_build(self.gpu),
            "builds": catalog.describe(self.gpu, self.device),
            "cached": [a.id for a in catalog.ASSETS.values() if self.cache.ready(a)],
            "installs": installs,
            "mhgu_recomp": [appid for appid, entry in self.state["games"].items() if entry.get("mhgu_recomp")],
            "engines": self._engine_summaries(),
            "job": self.job(),
            "helixsr": {"downloaded": self.helix.ready()},
            "catalog_error": catalog.ERROR,
        }

    def _auto_repair_build(self, appid: str, entry: dict, installed: games.Installed | None = None, lines=lambda: None) -> str | None:
        job = self.job() or {}
        if job.get("state") == "running":
            return None
        installed = installed or self._find(appid)
        if installed is None or installed.shortcut or installed.state_flags != games.STATE_FULLY_INSTALLED:
            return None
        install = entry.get("install") or {}
        correction = entry.get("auto_correction") or {}
        if correction.get("state") in ("rollback_pending", "rolling_back") and correction.get("source_at") == install.get("installed_at"):
            return None
        target = _installed_target(install, installed.root)
        if target is None or not _managed_manifest(target):
            return None
        if self._auto_checkpoint(appid) is not None:
            return None
        buildid = installed.build_id
        previous_build = install.get("game_build")
        if (not buildid or not buildid.isdecimal() or not buildid.lstrip("0")
                or not isinstance(previous_build, str) or not previous_build.isdecimal() or not previous_build.lstrip("0")
                or buildid.lstrip("0") == previous_build.lstrip("0") or buildid in entry.get("auto_repair_buildids", ())):
            return None
        return None if games.running_under(installed.root, self.proc, lines()) else buildid

    def _managed_dll_changed(self, appid: str, install: dict, installed: games.Installed, lines=lambda: None) -> bool:
        buildid = installed.build_id
        previous_build = install.get("game_build")
        direct_dll = install.get("engine") == "dll"
        if games.update_state(installed.state_flags):
            return False
        if not direct_dll and (not buildid or not previous_build or buildid == previous_build or installed.shortcut
                               or installed.state_flags != games.STATE_FULLY_INSTALLED):
            return False
        target = _installed_target(install, installed.root)
        if target is None:
            return False
        manifest = _managed_manifest(target)
        if not manifest:
            return False
        stamp = [buildid, install.get("installed_at"), target]
        candidates = []
        storage = target / games.MANIFEST_DIR / "backup"
        names = manifest["files"] if direct_dll else manifest.get("backups", [])
        for name in names:
            path, original = target / name, storage / name
            digest = manifest["files"].get(name)
            if not digest or path.suffix.casefold() != ".dll":
                continue
            try:
                if path.resolve() != path:
                    if direct_dll:
                        return True
                    continue
                if not path.is_file() or (not direct_dll and (original.resolve() != original or not original.is_file())):
                    continue
                info = path.stat()
            except (OSError, RuntimeError):
                continue
            stamp.append((name, digest, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
            candidates.append((path, digest))
        key = tuple(stamp)
        if not candidates:
            return False
        previous = self._steam_file_checks.get(appid)
        if previous is not None and previous[0] == key:
            return previous[1]
        if games.running_under(installed.root, self.proc, lines()):
            return False
        try:
            changed = any(sha256(path) != digest for path, digest in candidates)
        except OSError:
            return False
        self._steam_file_checks[appid] = (key, changed)
        return changed

    def _auto_receipt_matches(self, entry: dict, automatic: dict) -> bool:
        install = entry.get("install") or {}
        if not install or self._status(install, entry, check_dll=False) == "broken":
            return False
        if automatic["kind"] == "repair":
            return install.get("automatic") == automatic
        correction = entry.get("auto_correction") or {}
        if (correction.get("written_at") is None or install.get("installed_at") != correction["written_at"]
                or install.get("build") != correction.get("build")):
            return False
        receipt = install.get("automatic")
        if receipt is not None:
            return receipt == automatic
        options = install.get("options") or {}
        wanted = correction["to" if correction["state"] == "applying" else "from"]
        return all(options.get(key, False if key == "vulkan_native" else "recommended") == value
                   for key, value in wanted.items())

    def _auto_checkpoint(self, appid: str, *, allow_corrupt: bool = False, strict: bool = False) -> dict | None:
        try:
            return self.scaler_transitions.pending(appid)
        except scaler_transition.TransitionError as error:
            code = str(error)
        except AttributeError as error:
            if error.name != "get" or (error.obj is not None and not isinstance(error.obj, (list, str, int, float))):
                raise
            code = "transition_conflict"
        if allow_corrupt and code == "transition_conflict":
            return None
        if strict:
            raise UpscalerError(code) from None
        return {}

    def _guard_auto_checkpoint(self, appid: str, checkpoint: dict | None, automatic: dict | None) -> None:
        if checkpoint is None or checkpoint and checkpoint.get("automatic") == automatic:
            return
        if automatic:
            result = "skipped" if automatic["kind"] == "repair" else "correction_skipped"
            self.record_auto_repair(appid, result, automatic["token"])
        raise UpscalerError("busy")

    @contextmanager
    def _manual_scaler_change(self, appid: str, *, allow_corrupt: bool = False):
        with self._image_lock:
            job = self.job() or {}
            if job.get("appid") == appid and job.get("automatic") and job.get("state") == "running":
                raise UpscalerError("busy")
            self._guard_auto_checkpoint(appid, self._auto_checkpoint(appid, allow_corrupt=allow_corrupt), None)
            yield

    def _reconcile_automatic(self) -> dict:
        recovery = {}
        if not self._image_lock.acquire(blocking=False):
            return recovery
        try:
            job = self.job() or {}
            for appid, entry in tuple(self.state["games"].items()):
                attempt = entry.get("auto_repair_attempt") or {}
                correction = entry.get("auto_correction") or {}
                claims = []
                if attempt.get("result") == "pending":
                    claims.append(("repair", attempt["buildid"]))
                if correction.get("state") in ("applying", "rolling_back"):
                    claims.append(("correction", correction["ticket"]))
                for kind, token in claims:
                    if job.get("state") == "running":
                        continue
                    automatic = {"kind": kind, "token": token}
                    try:
                        checkpoint = self.scaler_transitions.pending(appid)
                        if (time.monotonic() < self._auto_claims.get((appid, kind, token), 0)
                                and not (checkpoint and checkpoint.get("automatic") == automatic and checkpoint.get("launch_failed"))):
                            continue
                        if checkpoint and checkpoint.get("automatic") == automatic:
                            if not checkpoint.get("backend_automatic"):
                                installed = self._find(appid)
                                if (installed is not None and installed.root.resolve() == Path(checkpoint["root"])
                                        and not games.update_state(installed.state_flags)
                                        and not games.running_under(installed.root, self.proc)):
                                    recovery[appid] = {"operation": {**automatic, "shortcut": bool(correction.get("shortcut"))},
                                                       "install": checkpoint["entry"].get("install")}
                                continue
                        trial = (self.correction_trials.pending(appid) if checkpoint is None and kind == "correction"
                                 and correction["state"] == "applying" else None)
                        if trial and trial.get("automatic") == automatic:
                            self.record_auto_repair(appid, "correction_success", token)
                        else:
                            self.record_auto_repair(appid, "skipped" if kind == "repair" else "correction_skipped", token)
                    except (UpscalerError, scaler_transition.TransitionError, prefix_dependencies.DependencyError, OSError, ValueError):
                        if self.logger:
                            self.logger.warning("Pending automatic scaler operation could not recover")
        finally:
            self._image_lock.release()
        return recovery

    def record_auto_repair(self, appid: str, result: str, buildid: str | None = None) -> bool:
        if result not in ("pending", "success", "skipped", "correction_pending", "correction_success", "correction_skipped"):
            return False
        if not self._image_lock.acquire(blocking=False):
            return False
        try:
            if not self._settle_backend_auto_checkpoint(appid, result, buildid):
                return False
            return self._record_auto_result(appid, result, buildid)
        finally:
            self._image_lock.release()

    def _settle_backend_auto_checkpoint(self, appid: str, result: str, token: str | None) -> bool:
        if result in ("pending", "correction_pending"):
            return True
        checkpoint = self._auto_checkpoint(appid)
        if not checkpoint or not checkpoint.get("backend_automatic"):
            return True
        entry = self.state["games"].get(appid) or {}
        if result.startswith("correction_"):
            claim = entry.get("auto_correction") or {}
            automatic = {"kind": "correction", "token": claim.get("ticket")}
            active = claim.get("state") in ("applying", "rolling_back")
        else:
            claim = entry.get("auto_repair_attempt") or {}
            automatic = {"kind": "repair", "token": claim.get("buildid")}
            active = claim.get("result") == "pending"
        if checkpoint.get("automatic") != automatic or not active or token not in (None, automatic["token"]):
            return True
        if (self.job() or {}).get("state") == "running":
            return False
        if result.endswith("success"):
            installed = self._find(appid)
            if installed is None or installed.root.resolve() != Path(checkpoint["root"]) or games.update_state(installed.state_flags):
                return False
            if checkpoint.get("launch_failed") or not self._auto_receipt_matches(entry, automatic):
                return False
            if result == "correction_success" and claim["state"] == "applying":
                self.finish_scaler_transition(appid, checkpoint["token"])
                return True
            if receipt := checkpoint.get("recipe_prefix"):
                prefix_dependencies.finish(receipt, self.proc)
            self.scaler_transitions.clear(appid)
            return True
        return self._restore_automatic(appid, checkpoint)

    def _record_auto_result(self, appid: str, result: str, buildid: str | None) -> bool:
        if result in ("correction_pending", "correction_success", "correction_skipped"):
            return self._record_auto_correction(appid, result, buildid)
        if result not in ("pending", "success", "skipped"):
            return False
        with self._state_lock:
            entry = self.state["games"].get(appid)
            if entry is None:
                return False
            previous = entry.get("auto_repair_attempt")
            if result == "pending":
                install = entry.get("install")
                if not isinstance(install, dict):
                    return False
                installed = self._find(appid)
                candidate = self._auto_repair_build(appid, entry, installed)
                if (candidate is None or (self._status(install, entry, check_dll=False) != "broken"
                                          and not self._managed_dll_changed(appid, install, installed))):
                    return False
                if candidate is None or (buildid is not None and buildid != candidate):
                    return False
                attempted = entry.get("auto_repair_buildids", [])
                entry["auto_repair_buildids"] = [*attempted, candidate]
                entry["auto_repair_attempt"] = {"buildid": candidate, "at": time.time(), "result": "pending",
                                                "source_at": install.get("installed_at")}
                try:
                    self._save()
                except OSError:
                    entry["auto_repair_buildids"] = attempted
                    if previous is None:
                        entry.pop("auto_repair_attempt", None)
                    else:
                        entry["auto_repair_attempt"] = previous
                    raise
            else:
                if not isinstance(previous, dict) or (buildid is not None and buildid != previous.get("buildid")):
                    return False
                if previous.get("result") != "pending":
                    return previous.get("result") == result
                automatic = {"kind": "repair", "token": previous["buildid"]}
                checkpoint = self._auto_checkpoint(appid)
                if checkpoint is not None and (not checkpoint or checkpoint.get("automatic") == automatic):
                    return False
                if result == "success" and (checkpoint or not self._auto_receipt_matches(entry, automatic)):
                    return False
                attempted = entry.get("auto_repair_buildids", [])
                if checkpoint and not self._auto_receipt_matches(entry, automatic):
                    entry["auto_repair_buildids"] = [token for token in attempted if token != previous["buildid"]]
                    entry.pop("auto_repair_attempt")
                else:
                    entry["auto_repair_attempt"] = {**previous, "result": result}
                try:
                    self._save()
                except OSError:
                    entry["auto_repair_buildids"] = attempted
                    entry["auto_repair_attempt"] = previous
                    raise
            claim_key = (appid, "repair", candidate if result == "pending" else previous["buildid"])
            if result == "pending":
                self._auto_claims[claim_key] = time.monotonic() + AUTO_CLAIM_TIMEOUT_S
            else:
                self._auto_claims.pop(claim_key, None)
            return True

    def _correction_context(self, appid: str, entry: dict, install: dict):
        if (install.get("engine", "optiscaler") != "optiscaler" or install.get("anti_cheat_accepted")
                or catalog.installed_fg_provider(install)
                or (install.get("options") or {}).get("fg_route") in catalog.FG_ADDONS):
            return None
        installed = self._find(appid)
        if installed is None or installed.native or installed.state_flags != games.STATE_FULLY_INSTALLED:
            return None
        if not Path(install.get("target", "")).is_relative_to(installed.root):
            return None
        recipe = self._recipe(appid, self._identity(installed, entry), installed)
        if catalog.signed_only(recipe) or (recipe and recipe.anti_cheat):
            return None
        analysis = _recipe_anti_cheat(games.analyze(installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe), recipe)
        if not analysis.get("target") or analysis.get("anti_cheat") or analysis.get("anti_cheat_kind") == "signed_only":
            return None
        return installed, recipe, analysis

    def _record_auto_correction(self, appid: str, result: str, ticket: str | None) -> bool:
        with self._state_lock:
            entry = self.state["games"].get(appid) or {}
            previous = entry.get("auto_correction")
            if not isinstance(previous, dict) or not ticket or ticket != previous.get("ticket"):
                return False
            previous_attempts = entry.get("auto_correction_attempts")
            correction = {**previous}
            state = previous["state"]
            install = entry.get("install") or {}
            if result == "correction_pending" and state in ("pending", "rollback_pending"):
                if (install.get("installed_at") != previous["source_at"] or (self.job() or {}).get("state") == "running"
                        or self._auto_checkpoint(appid) is not None):
                    return False
                context = self._correction_context(appid, entry, install)
                if not context:
                    return False
                installed, _, _ = context
                if ((state == "pending" and installed.build_id != previous["steam_buildid"])
                        or games.running_under(installed.root, self.proc)):
                    return False
                if state == "pending":
                    build, reason = previous["build"], previous["reason"]
                    attempts = previous_attempts or {}
                    if reason in attempts.get(build, ()):
                        return False
                    entry["auto_correction_attempts"] = {**attempts, build: [*attempts.get(build, ()), reason]}
                    correction["state"] = "applying"
                elif correction.get("rollback_failures", 0) <= AUTO_ROLLBACK_RETRIES:
                    correction["state"] = "rolling_back"
                    correction["steam_buildid"] = installed.build_id
            elif state in ("applying", "rolling_back") and result in ("correction_success", "correction_skipped"):
                automatic = {"kind": "correction", "token": ticket}
                checkpoint = self._auto_checkpoint(appid)
                job = self.job() or {}
                writing = job.get("state") == "running" and (state != "rolling_back" or (
                    job.get("appid") == appid and (job.get("automatic") or {}).get("token") == ticket))
                if (checkpoint is not None and (not checkpoint or checkpoint.get("automatic") == automatic)
                        or checkpoint is None and writing):
                    return False
                written = previous.get("written_at")
                if result == "correction_success":
                    if checkpoint or not self._auto_receipt_matches(entry, automatic):
                        return False
                    correction["state"] = "testing" if state == "applying" else "exhausted"
                    if state == "rolling_back":
                        correction["result"] = "exhausted"
                    else:
                        correction["trial_ticket"] = ticket
                elif state == "rolling_back":
                    correction["state"] = "rollback_pending"
                    correction["ticket"] = uuid.uuid4().hex
                    correction["rollback_failures"] = previous.get("rollback_failures", 0) + 1
                elif checkpoint and written is None:
                    correction["state"] = "pending"
                    if previous_attempts:
                        build, reason = previous["build"], previous["reason"]
                        entry["auto_correction_attempts"] = {**previous_attempts, build: [item for item in previous_attempts.get(build, ())
                                                                                       if item != reason]}
                else:
                    correction["state"] = "skipped"
                if written is not None:
                    if install.get("installed_at") == written:
                        correction["source_at"] = written
                    correction.pop("written_at", None)
            else:
                return (result == "correction_success" and state in ("testing", "applied", "exhausted")
                        or result == "correction_skipped" and state == "skipped")
            entry["auto_correction"] = correction
            try:
                self._save()
            except OSError:
                entry["auto_correction"] = previous
                if previous_attempts is None:
                    entry.pop("auto_correction_attempts", None)
                else:
                    entry["auto_correction_attempts"] = previous_attempts
                raise
            claim_key = (appid, "correction", ticket)
            if result == "correction_pending" and correction["state"] in ("applying", "rolling_back"):
                self._auto_claims[claim_key] = time.monotonic() + AUTO_CLAIM_TIMEOUT_S
                return True
            self._auto_claims.pop(claim_key, None)
            if correction["state"] == "exhausted":
                self.correction_trials.clear(appid)
            if correction["state"] != "rollback_pending" or correction.get("rollback_failures", 0) <= AUTO_ROLLBACK_RETRIES:
                return result != "correction_pending"
            if (self.job() or {}).get("state") == "running" or self._auto_checkpoint(appid) is not None:
                return result != "correction_pending"
            context = self._correction_context(appid, entry, install)
            if not context or games.running_under(context[0].root, self.proc):
                return result != "correction_pending"
            try:
                trial = self.correction_trials.pending(appid)
                if (not trial or trial.get("automatic", {}).get("token") != correction.get("trial_ticket")
                        or trial.get("trial_install_at") != install.get("installed_at")
                        or Path(trial["root"]) != context[0].root.resolve()):
                    return result != "correction_pending"
                original = copy.deepcopy(trial["entry"]["install"])
                current_options = install.get("options") or {}
                trial_options = trial["trial_options"].get("options") or {}
                option_changes = {key for key, value in current_options.items() if trial_options.get(key) != value}
                for field in ("options", "edited", "image_overrides"):
                    before = trial["trial_options"].get(field) or {}
                    current = install.get(field) or {}
                    if before != current:
                        original[field] = {key: value for key, value in (original.get(field) or {}).items()
                                           if before.get(key) == current.get(key)}
                        original[field].update({key: value for key, value in current.items() if before.get(key) != value})
                ini_path = Path(original["target"]) / "OptiScaler.ini"
                relative_ini = ini_path.resolve().relative_to(trial["root"]).as_posix()
                ini_snapshot = trial["files"].get(relative_ini)
                if not ini_snapshot or not ini_snapshot["before"]:
                    return result != "correction_pending"
                if option_changes & {"fg", "fg_route", "fg_multiplier"}:
                    installed, recipe, analysis = context
                    solution = solution_plan.resolve(self.gpu, analysis, recipe, _generation(original),
                                                     route=current_options.get("fg_route"))
                    plan = _requested_fg(solution, current_options, self.gpu, self.arc_mfg)
                    original.update(solution=solution, fg_plan=plan)
                if "ini_changes" not in trial:
                    allowed = {**(install.get("edited") or {}), **(install.get("image_overrides") or {})}
                    if option_changes & {"quality", "sharpness"}:
                        allowed.update(_option_overrides(current_options, reset=True))
                    if "model" in option_changes:
                        allowed.update(_model_ini(catalog.BUILDS.get(install["build"]), current_options.get("model"),
                                                  skyrim_upscaling=skyrim.applies_to(context[0])))
                    if option_changes & {"fg", "fg_route", "fg_multiplier"}:
                        allowed.update(catalog.fg_overrides(original["fg_plan"], current_options.get("fg") == "on",
                                                          multiplier=current_options.get("fg_multiplier")))
                    base_ini = _small_text(self.correction_trials._folder(appid) / "files" / ini_snapshot["key"])
                    managed = _managed_keys(original) | _managed_keys(install)
                    supported = {f'{section["name"]}.{key["key"]}': key["choices"]
                                 for section in ini.schema(base_ini) for key in section["keys"]}
                    current_ini = _small_text(self.correction_trials._path(trial, relative_ini))
                    trial["ini_changes"] = {}
                    for section in ini.schema(current_ini):
                        for key in section["keys"]:
                            dotted = f'{section["name"]}.{key["key"]}'
                            value = key["value"]
                            if ini.read(trial["trial_ini"], dotted) != value and (allowed.get(dotted) == value or (
                                    dotted in supported and dotted not in managed and (not supported[dotted] or value in supported[dotted]))):
                                trial["ini_changes"][dotted] = value
                # Files replaced during the trial belong to Steam or the user, not to the restoring checkpoint.
                for relative, item in trial["files"].items():
                    if relative in (relative_ini, trial.get("restoring")) or any(relative.startswith(f"{folder}/") for folder in trial["metadata"]):
                        continue
                    path = self.correction_trials._path(trial, relative)
                    current = self.correction_trials._fingerprint(path)
                    if current != item["expected"] and path.name.casefold() != "optiscaler.log":
                        item["expected"] = current
                        item["preserve"] = True
                self.correction_trials._save(trial)
                observed = self._find(appid)
                if (observed is None or observed.root != context[0].root or observed.build_id != context[0].build_id
                        or observed.state_flags != games.STATE_FULLY_INSTALLED or games.running_under(observed.root, self.proc)):
                    return result != "correction_pending"
                self.correction_trials.finish(appid, trial["token"], True)
                if trial["ini_changes"]:
                    installed, _, _ = context
                    text = image_settings.read(ini_path, installed.root)
                    image_settings.write(ini_path, installed.root, text, ini.apply(text, trial["ini_changes"]))
                    _wrote_ini(original)
                entry["install"] = original
                entry["auto_correction"] = {**correction, "state": "exhausted", "result": "exhausted",
                                            "source_at": original["installed_at"]}
                try:
                    self._save()
                except OSError:
                    entry["install"] = install
                    entry["auto_correction"] = correction
                    raise
                self.correction_trials.clear(appid)
            except (OSError, ValueError, UpscalerError, scaler_transition.TransitionError, image_settings.SettingsError):
                if self.logger:
                    self.logger.warning("Could not restore the original scaler after exhausting rollback attempts")
            return result != "correction_pending"

    @staticmethod
    def _last_fallback(install: dict, entry: dict) -> dict | None:
        """What the last check of this build found: the log of an older game session says nothing about it."""
        history = entry.get("history") or []
        if not history or history[-1].get("build") != install.get("build"):
            return None
        fallen = (history[-1].get("facts") or {}).get("fallback")
        return fallen if isinstance(fallen, dict) else None

    def _engine_summaries(self) -> dict:
        """What Mako and Lossless Scaling do per game, for the list: neither shows up as an install."""
        summaries: dict[str, dict] = {}
        try:
            self._record_mako_games()
            mako_status = self.mako.status()
            owners = mako_status.get("profile_games") or {}
            for key, profile in (mako_status.get("profiles") or {}).items():
                if isinstance(profile, dict):
                    key = owners.get(key, key)
                    engine = 5 if profile.get("engine") == 5 else 4
                    # Following a target FPS, Mako picks the multiplier itself: the saved one belongs to fixed mode.
                    fixed = profile.get("mode") != "adaptive" and type(profile.get("multiplier")) is int
                    multiplier = profile["multiplier"] if fixed else None
                    # Lossless Scaling 4 runs on Mako, but the user picked Lossless: it is listed as Lossless.
                    lsfg4 = engine == 5 and profile.get("lsfg4") is True and bool(profile.get("enabled"))
                    if lsfg4:
                        summaries.setdefault(str(key), {})["lossless"] = {"multiplier": multiplier, "generation": 4}
                    if not lsfg4 or profile.get("scaling_enabled"):
                        summaries.setdefault(str(key), {})["mako"] = {
                            "spatial": bool(profile.get("scaling_enabled")), "fg": bool(profile.get("enabled")) and not lsfg4, "engine": engine,
                            "version": mako.line_version(mako_status, engine), "multiplier": multiplier}
        except Exception as error:  # noqa: BLE001 — the list still shows every scaler install without it
            if self.logger:
                self.logger.info(f"Mako summary unavailable: {type(error).__name__}")
        try:
            lsfg_status = self.lsfg.status()
            # Without LSFG 4.0 in Steam's DLL, or on a layer older than 2.1, lsfg-vk runs 3.1 whatever the profile says.
            runs_lsfg4 = bool(lsfg_status.get("lsfg4")) and lsfg.supports_model(lsfg_status.get("version"))
            for key, profile in (lsfg_status.get("profiles") or {}).items():
                if isinstance(profile, dict):
                    # Lossless Scaling 4 on Mako wins over a leftover lsfg-vk profile (an uninstalled game a switch skipped).
                    summaries.setdefault(str(key), {}).setdefault("lossless", {
                        "multiplier": profile.get("multiplier") if type(profile.get("multiplier")) is int else None,
                        **({"generation": 4} if runs_lsfg4 and profile.get("model") == lsfg.LSFG4 else {})})
        except Exception as error:  # noqa: BLE001
            if self.logger:
                self.logger.info(f"Lossless summary unavailable: {type(error).__name__}")
        return summaries

    def _status(self, install: dict, entry: dict, *, check_dll: bool = True) -> str:
        target = Path(install.get("target", ""))
        if install.get("engine") == "dll":
            if not check_dll:
                manifest = _managed_manifest(target)
                return "not_run" if manifest and all((target / name).is_file() for name in manifest["files"]) else "broken"
            manifest = diagnostics._manifest_check(target)
            return "not_run" if manifest.get("present") and manifest.get("files") and not manifest.get("missing") and not manifest.get("changed") else "broken"
        if install.get("engine") == "proton":
            history = entry.get("history") or []
            return history[-1].get("result", "pending") if history else "pending"
        if install.get("engine") == "helixsr":
            ours = (target / games.MANIFEST_DIR / HELIX_MARKER).is_file()
            if not ours or not Path(install.get("helix_file", "")).is_file():
                return "broken"
            history = entry.get("history") or []
            return history[-1].get("result", "pending") if history else "pending"
        proxy = install.get("proxy") or ""
        if not _all_managed_files_present(target, proxy):
            return "broken"
        options = install.get("options") or {}
        if options.get("fg") == "on" and options.get("fg_route") == catalog.HELIXSR_FG_ROUTE and not helixsr_fg.ready(target):
            return "broken"
        history = entry.get("history") or []
        return history[-1].get("result", "pending") if history else "pending"

    def compatibility(self, appids: list[str], libraries: list | None = None) -> dict[str, dict]:
        """What each game ships (or that it runs natively on Linux), cached by install folder mtime."""
        if libraries is not None:
            games.set_steam_libraries(libraries)
        result = {}
        for appid in appids[:400]:
            installed = self._locate(str(appid))
            if installed is None:
                continue
            if installed.unavailable:
                result[installed.appid] = {"native": False, "inputs": [], "unavailable": installed.unavailable}
                continue
            try:
                stamp = (installed.root.stat().st_mtime, installed.native, installed.build_id)
            except OSError:
                continue
            cached = self._compat.get(installed.appid)
            if cached is None or cached[0] != stamp:
                cached = (stamp, {"native": installed.native,
                                  "inputs": [] if installed.native else games.shipped_upscalers(installed.root)})
                self._compat[installed.appid] = cached
            recipe = self._config_target(recipes.recipe_for(installed.appid, game_build=installed.build_id), installed)
            refused = False
            try:
                automatic = auto_recipes.plan(recipe, installed)
            except auto_recipes.RecipeError:
                automatic, refused = None, True
            result[installed.appid] = {**cached[1], "preferred": catalog.preferred_build(self.gpu, _recommending(recipe, automatic, refused), self.device)}
        if self.logger:
            reasons = Counter(row["unavailable"] for row in result.values() if row.get("unavailable"))
            if dict(reasons) != self._unactionable_logged:
                self._unactionable_logged = dict(reasons)
                if reasons:
                    self.logger.info("Selector shortcuts not actionable: %s", dict(reasons))
        return result

    def _in_use(self, installed: games.Installed | None, target: str) -> bool:
        return games.running_under(installed.root if installed else games.install_root(Path(target)), self.proc)

    def _locate(self, appid: str, lookup: Counter | None = None) -> games.Installed | None:
        entry = self.state["games"].get(appid) or {}
        counts = Counter() if lookup is None else lookup
        installed = games.find_installed(self.home, appid, counts) or games.from_hint(appid, entry.get("shortcut_hint"), self.home)
        if installed is not None:
            return installed
        if not isinstance(entry.get("manual_root"), str) or not isinstance(entry.get("exe"), str):
            return self._locate_by_install(appid, entry, counts)
        root = Path(entry["manual_root"])
        selected = Path(entry["exe"])
        if selected.is_absolute() or self._manual_root_claimed(appid, root):
            counts["manual_claimed"] += 1
            return None
        recovered = games.recover_install(self.home, appid, root / selected, counts)
        if recovered is not None and recovered.root == root:
            counts["found_manual"] += 1
            return recovered
        return None

    def _locate_by_install(self, appid: str, entry: dict, counts: Counter) -> games.Installed | None:
        """Steam still runs a game whose manifest it left damaged on disk. The folder where Panel
        installed a scaler finds it again, so it can still be changed or removed."""
        if not (counts["manifest_invalid"] or counts["manifest_unreadable"]):
            return None
        install = entry.get("install")
        target, exe = (install.get("target"), install.get("exe")) if isinstance(install, dict) else (None, None)
        if isinstance(target, str) and isinstance(exe, str):
            root = next((folder for folder in (Path(target), *Path(target).parents)
                         if folder.parent.name == "common" and folder.parent.parent.name == "steamapps"), None)
            known = {"root": str(root), "exe": exe} if root else None
        else:
            known = entry.get("known_location")
        if not isinstance(known, dict) or Path(known["exe"]).is_absolute() or self._manual_root_claimed(appid, Path(known["root"])):
            return None
        recovered = games.recover_install(self.home, appid, Path(known["root"]) / known["exe"], counts)
        if recovered is None or str(recovered.root) != known["root"]:
            return None
        counts["found_install"] += 1
        if entry.get("known_location") != known:
            with self._state_lock:
                entry["known_location"] = known
        return recovered

    def _manual_root_claimed(self, appid: str, root: Path) -> bool:
        for other, entry in tuple(self.state["games"].items()):
            if other == appid or not isinstance(entry, dict):
                continue
            installed = entry.get("install")
            target = installed.get("target") if isinstance(installed, dict) else None
            if entry.get("manual_root") == str(root) or (isinstance(target, str) and Path(target).is_relative_to(root)):
                return True
        return False

    def _find(self, appid: str, lookup: Counter | None = None) -> games.Installed | None:
        installed = self._locate(appid, lookup)
        return None if installed is None or installed.unavailable else installed

    def _identity(self, installed: games.Installed, entry: dict) -> dict | None:
        """Real game behind a non-Steam shortcut; worked out once, then remembered."""
        if not installed.shortcut or installed.native:
            return None
        cached = entry.get("identity")
        if isinstance(cached, dict) and (not identify.outdated(cached) or installed.appid in self._identity_retried):
            return cached
        exe = installed.root / installed.exe if installed.exe else None
        found = identify.identify(installed.name, installed.root, exe, search=self.search)
        if isinstance(cached, dict) and not found["steam_appid"]:
            self._identity_retried.add(installed.appid)
            return cached
        entry["identity"] = found
        self._save()
        return entry["identity"]

    def _recipe(self, appid: str, identity: dict | None, installed: games.Installed | None = None):
        steam_appid = str(identity.get("steam_appid") or appid) if identity else str(appid)
        live = None
        if installed is not None:
            found = self.wiki.lookup(identity.get("name") if identity else None, installed.name)
            if found:
                live = recipes.from_facts(steam_appid, found, "optiscaler-wiki@live", self.wiki.page_facts(found.get("page")))
        recipe = recipes.recipe_for(steam_appid, live, game_build=installed.build_id if installed else None, local_appid=appid)
        recipe = self._config_target(recipe, installed)
        return recipes.with_engine(recipe, appid, installed.root) if installed else recipe

    def _config_target(self, recipe, installed):
        steam_proton = bool(installed and recipe and recipe.appid == installed.appid
                            and not (installed.native or installed.shortcut or installed.launcher))
        return recipes.for_config_target(recipe, self.gpu, steam_proton=steam_proton)

    def refresh_wiki(self, appid: str | None = None) -> dict:
        result = self.wiki.refresh()
        if appid:
            installed = self._find(str(appid))
            recipe = self._recipe(str(appid), self._identity(installed, self._game_state(str(appid))), installed) if installed else None
            page = self.wiki.refresh_page(recipe.page if recipe else None)
            result = {"updated": result["updated"] or page["updated"], "fresh": result["fresh"] and page["fresh"]}
        return result

    def search_games(self, term: str) -> list[dict]:
        return self.search(identify.clean_name(term) or term)[:8]

    def set_identity(self, appid: str, steam_appid: int | None, name: str | None) -> dict:
        with self._manual_scaler_change(appid):
            entry = self._game_state(appid)
            if steam_appid:
                entry["identity"] = identify.from_override(int(steam_appid), str(name or steam_appid))
            else:
                entry.pop("identity", None)
            self._save()
        return self.game(appid)

    def _skyrim_planned(self, installed, automatic) -> set[str]:
        planned = set()
        if automatic and skyrim.recipe_compatible(installed):
            for dependency in auto_recipes.dependencies(automatic):
                if dependency.kind == "game_files":
                    planned.update(dependency.files)
                elif dependency.kind == "user_files":
                    planned.update(self.user_files.sources(dependency))
        return planned

    def _skyrim_status(self, installed, automatic) -> dict | None:
        status = skyrim.status(self.home, installed, self.proc)
        if status is not None:
            planned = self._skyrim_planned(installed, automatic)
            status["install_ready"] = skyrim.can_enable(installed, _skyrim_available(installed.root, planned))
        return status

    def game(self, appid: str, hint: dict | None = None) -> dict:
        if isinstance(hint, dict) and hint.get("exe"):
            entry = self._game_state(appid)
            clean = {k: str(hint.get(k) or "")[:1024] for k in ("exe", "dir", "name", "opts")}
            if entry.get("shortcut_hint") != clean:
                entry["shortcut_hint"] = clean
                self._save()
        lookup = Counter()
        installed = self._find(appid, lookup)
        if self.logger and appid.isdecimal():
            self.logger.info("Steam library lookup: appid=%s counts=%s", appid, dict(lookup))
        if installed is None:
            error = UpscalerError("not_installed")
            error.lookup = dict(lookup)
            raise error
        entry = self._game_state(appid)
        identity = self._identity(installed, entry)
        recipe = self._recipe(appid, identity, installed)
        analysis = NATIVE_ANALYSIS if installed.native else _recipe_anti_cheat(_dll_route(games.analyze(
            installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe), recipe), recipe)
        install = entry.get("install")
        automatic = repair_build = None
        recipe_info = _recipe_info(recipe)
        if recipe_info and recipe.game_config:
            recipe_info["game_config_matches"] = game_config.matches(games.prefix_user(self.home, installed), recipe.game_config)
        if recipe_info and (installed.native or not analysis.get("inputs", {}).get(recipe_info["recommended_input"])):
            recipe_info["recommended_input"] = None
        if recipe_info and "luma" in recipe_info["needs"]:
            recipe_info["luma_detected"] = luma.detected(installed.root, Path(analysis["target"]) if analysis["target"] else None, recipe.appid)
        if recipe_info:
            if skyrim.applies_to(installed) and recipe.mod_launch_exe:
                recipe_info["mod_launch_exe"] = recipe.mod_launch_exe[1]
            try:
                automatic = auto_recipes.plan(recipe, installed)
                recipe_info["automatic"] = ["Luma"] if automatic and any(d.startswith("luma") for d in getattr(automatic, "dependencies", ("luma",))) else []
                recipe_info["automatic_builds"] = [b.id for b in catalog.BUILDS.values() if b.engine == "optiscaler"] if automatic else []
                bridges = {"mhw-fsr", "digimon-dlss"}.intersection(automatic.dependencies) if automatic else set()
                if bridges:
                    recipe_info["automatic"] = ["MHW-FSR"] if "mhw-fsr" in bridges else ["DigimonDLSS", "ReShade"]
                    recipe_info["automatic_builds"] = [automatic.recommended_build]
                    if (install and install.get("engine", "optiscaler") == "optiscaler"
                            and bridges.difference(install.get("recipe_dependencies") or ())):
                        repair_build = automatic.recommended_build
                recipe_info["user_files"] = auto_recipes.user_files(automatic, self.user_files)
                verbs = skyrim.proton_dependencies(installed.root) if skyrim.applies_to(installed) else auto_recipes.verbs(automatic)
                if verbs:
                    recipe_info["windows_components"] = prefix_dependencies.status(self.home, installed, verbs)["state"]
                    if recipe_info["windows_components"] != "ready" and install and install.get("windows_components_error"):
                        recipe_info["windows_components_error"] = install["windows_components_error"]
                # A missing mod is a warning (recipe_info["needs"]), never a reason to refuse: the user may bring it.
                recipe_info["blocked"] = False
            except auto_recipes.RecipeError:
                repair_build = None
                recipe_info["automatic"] = []
                recipe_info["blocked"] = True
        required, prefer = _signing(recipe, analysis)
        failed = _failed_builds(entry)
        solutions = {}
        for candidate in catalog.BUILDS.values():
            solutions[candidate.id] = _build_solution(self.gpu, analysis, recipe, candidate, automatic,
                                                      bool(recipe_info and recipe_info.get("blocked")))
        selected = solutions.get((install or {}).get("build")) or solution_plan.resolve(self.gpu, analysis, recipe)
        status = None
        if isinstance(install, dict):
            status = self._status(install, entry, check_dll=False)
            if (_recipe_target_mismatch(installed.root, install, analysis, recipe)
                    or self._managed_dll_changed(appid, install, installed)):
                status = "broken"
        attempt = _repair_view(entry, install)
        correction = _correction_view(entry, install)
        upscaling = self._skyrim_status(installed, automatic)
        if upscaling and upscaling["install_ready"]:
            solutions = {key: skyrim.offer_fg(solution) if catalog.BUILDS[key].engine == "optiscaler" else solution
                         for key, solution in solutions.items()}
            if not install or (install.get("engine") or "optiscaler") == "optiscaler":
                selected = solutions.get((install or {}).get("build")) or skyrim.offer_fg(selected)
        mhgu = mhgu_recomp.status(installed)
        self._mhgu_mark(appid, mhgu)
        if mhgu and mhgu["state"] not in ("linux_build", "no_game_files"):
            self._mhgu_sweep(mhgu_recomp.folder(installed))
            mhgu["hd"] = mhgu_hd.status(mhgu_recomp.folder(installed))
        return {
            **({"skyrim_upscaling": upscaling} if upscaling is not None else {}),
            "solution": selected, "solutions": solutions,
            "preferred": catalog.preferred_build(self.gpu, _recommending(recipe, automatic, bool(recipe_info and recipe_info.get("blocked"))),
                                                 self.device, require_signed=required, prefer_signed=prefer, failed=frozenset(failed)),
            "failed_builds": [{**item, "build": build_id} for build_id, item in failed.items()],
            **({"builds": catalog.describe(self.gpu, self.device, recipe, require_signed=required)} if required or catalog.has_luma_dependency(recipe) else {}),
            "appid": appid,
            "name": installed.name,
            "tested_proton": diagnostics.proton_runtime.tested(self.home, installed),
            "updating": games.update_state(installed.state_flags),
            "shortcut": installed.shortcut,
            "native": installed.native,
            "launcher": installed.launcher[0] if installed.launcher else None,
            "identity": identity,
            "analysis": analysis,
            "install": {**install, "configured_version": catalog.configured_version(install), "status": status,
                        **({"repair_build": repair_build} if repair_build else {}),
                        "quality_check": _quality_check(install, _facts(install))} if isinstance(install, dict) else None,
            **({"auto_repair_attempt": attempt} if isinstance(attempt, dict) else {}),
            **({"auto_correction": correction} if correction is not None else {}),
            "history": entry.get("history", [])[-HISTORY_LIMIT:],
            "recipe": recipes.applies(recipe),
            "recipe_info": recipe_info,
            "foreign_backup": {"at": entry["foreign_backup"]["at"]} if isinstance(entry.get("foreign_backup"), dict) else None,
            "external_mods": None if installed.native else self._external_mods(appid, installed, analysis),
            "fg_note": recipe.fg_note if recipe else None,
            "fg_plan": None if installed.native else selected["fg_plan"],
            "mod": self._mod_status(appid, install, Path(analysis["target"]).relative_to(installed.root).as_posix() if analysis["target"] else None),
            "mod_download": user_mods.DOWNLOADS.get(str(appid)),
            "eclipse": self.eclipse.status(installed),
            "mhgu_recomp": mhgu,
        }

    # ---- a mod the user brings for one game --------------------------------
    def _mod_status(self, appid: str, install, target: str | None) -> dict | None:
        status = self.user_mods.status(appid, install=install)
        installed_mod = install.get("mod") if isinstance(install, dict) else None
        if status is None:
            # Removed here, still in the game until the upscaler reinstalls.
            if isinstance(installed_mod, dict):
                return {"filename": installed_mod.get("filename"), "count": 0, "files": [], "native_dlls": [],
                        "applied": False, "removed": True}
            return None
        applied = isinstance(installed_mod, dict) and installed_mod.get("id") == status.get("id")
        hidden = {"id", "target"}
        if status.get("target") != target:
            hidden.add("tested_release")
        return {**{k: v for k, v in status.items() if k not in hidden}, "applied": applied}

    def _mod_target(self, appid: str) -> tuple[Path, Path]:
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        entry = self._game_state(appid)
        recipe = self._recipe(appid, self._identity(installed, entry), installed)
        analysis = games.analyze(installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe)
        if not analysis["target"]:
            raise UpscalerError("no_exe")
        return installed.root, Path(analysis["target"])

    def mod_candidates(self, appid: str) -> dict:
        home = Path(self.home)
        folders = [home / "Downloads", home / "Descargas"]
        folder = next((f for f in folders if f.is_dir()), home)
        return {"folder": str(folder), "candidates": user_mods.candidates(folders), "downloading": user_mods.downloading(folders)}

    def add_mod(self, appid: str, path: str, password: str | None = None) -> dict:
        if password is not None and len(password) > 256:
            raise UpscalerError("mod_password_wrong")
        resolved = self._local_mod_file(path)
        with self._manual_scaler_change(appid):
            self._idle()
            root, target = self._mod_target(appid)
            try:
                self.user_mods.adopt(appid, resolved, root, target, password)
            except user_mods.ModError as error:
                raise UpscalerError(f"mod_{error.code}") from None
            except OSError:
                raise UpscalerError("mod_unreadable") from None
        return self.game(appid)

    def _local_mod_file(self, path: str) -> Path:
        chosen = Path(str(path))
        if chosen.is_symlink():
            raise UpscalerError("mod_unreadable")
        allowed = (Path(self.home).resolve(), Path("/run/media"))
        try:
            resolved = chosen.resolve(strict=True)
        except OSError:
            raise UpscalerError("mod_unreadable") from None
        if not any(resolved.is_relative_to(root) for root in allowed):
            raise UpscalerError("mod_unreadable")
        return resolved

    def set_eclipse(self, appid: str, path: str | None, expected: str | None = None) -> dict:
        if expected is not None and (not isinstance(expected, str) or not expected or path in (None, "download")):
            raise UpscalerError("mod_download_changed")
        with self._lock:
            self._require_idle_locked()
            self._eclipse_busy = True
        try:
            installed = self._find(appid)
            if not installed or installed.native or installed.shortcut or appid not in eclipse.CATALOG:
                raise UpscalerError("not_installed")
            if games.update_state(installed.state_flags):
                raise UpscalerError("updating")
            if games.running_under(installed.root, self.proc):
                raise UpscalerError("game_running")
            if appid in eclipse.STANDALONE and path is not None and (
                    self._game_state(appid).get("install") or self.scaler_transitions.pending(appid)):
                raise UpscalerError("busy")
            try:
                archive = path if path in (None, "download") else self._local_mod_file(path)
            except UpscalerError:
                if expected is not None:
                    raise UpscalerError("mod_download_changed") from None
                raise
            self.eclipse.change(installed, archive, self.home, expected)
            if appid == eclipse.DBSZ:
                try:
                    self._sparking_settings(installed, path is not None)
                except OSError:
                    if path is not None:
                        self.eclipse.change(installed, None, self.home)
                        self._sparking_settings(installed, False)
                    raise UpscalerError("mod_copy") from None
        except user_mods.ModError as error:
            if error.code in ("game_running", "updating"):
                raise UpscalerError(error.code) from None
            if error.code == "rar_unsupported" and "sha256" in eclipse.CATALOG[appid]:
                raise UpscalerError("mod_rar_original") from None
            raise UpscalerError(f"mod_{error.code}") from None
        finally:
            with self._lock:
                self._eclipse_busy = False
        return self.game(appid)

    def set_mhgu_recomp(self, appid: str, quality: str | None) -> dict:
        """FSR 4 in MHGU Recomp on (with that FSR quality) or off (None)."""
        with self._lock:
            self._require_idle_locked()
            self._mhgu_busy = True
        try:
            installed = self._find(appid)
            if mhgu_recomp.folder(installed) is None:
                raise UpscalerError("not_installed")
            try:
                if quality is None:
                    mhgu_recomp.disable(installed, self.proc, self.home)
                else:
                    mhgu_recomp.enable(installed, str(quality), self.cache, proc=self.proc, home=self.home)
            finally:
                self._mhgu_mark(appid, mhgu_recomp.status(installed))
        except mhgu_recomp.RecompError as error:
            if error.code == "game_running":
                raise UpscalerError("game_running") from None
            raise UpscalerError(f"mhgu_{error.code}") from None
        except OSError:
            raise UpscalerError("mhgu_copy") from None
        finally:
            with self._lock:
                self._mhgu_busy = False
        return self.game(appid)

    def _download_folders(self) -> list[Path]:
        home = Path(self.home)
        named = [Path(folder) for folder in download_folders(self.home)]
        return list(dict.fromkeys([*named, home / "Downloads", home / "Descargas", home / "Desktop", home / "Escritorio"]))

    def _mhgu_sweep(self, root: Path) -> None:
        """What a restart in the middle of an install left behind; never the staging of one that just began."""
        with self._lock:
            if self._mhgu_busy or (self._job and self._job.get("state") == "running"):
                return
        with ownership.as_owner(self.home):
            ownership.sweep(root / mhgu_hd.MODS, mhgu_hd.STAGING, 60)
            ownership.sweep(root / mhgu_recomp.MODULES, mhgu_recomp.STAGING, 60)

    def mhgu_hd_candidates(self, appid: str) -> dict:
        return {"candidates": mhgu_hd.candidates(self._download_folders())}

    def mhgu_hd_install(self, appid: str, path: str) -> dict:
        """PixelCover's HD pack into the port's mods, read from the download the user picked up."""
        installed = self._find(appid)
        root = mhgu_recomp.folder(installed)
        if root is None:
            raise UpscalerError("not_installed")
        # Panel runs as root: only a file the watcher found among the user's downloads.
        if path not in {candidate["path"] for candidate in mhgu_hd.candidates(self._download_folders())}:
            raise UpscalerError("mhgu_hd_mismatch")
        self._update_job(phase="extract")
        try:
            with ownership.as_owner(self.home):
                mhgu_hd.install(root, Path(path), lambda done, total: self._update_job(done=done, total=total),
                                self._cancel.is_set, self.proc)
        except mhgu_hd.PackError as error:
            if error.code in ("game_running", "cancelled"):
                raise UpscalerError("running" if error.code == "game_running" else "cancelled") from None
            raise UpscalerError("mhgu_link" if error.code == "link" else f"mhgu_hd_{error.code}") from None
        except OSError:
            raise UpscalerError("mhgu_hd_copy") from None
        return self.game(appid)

    def remove_mhgu_hd(self, appid: str) -> dict:
        with self._lock:
            self._require_idle_locked()
            self._mhgu_busy = True
        try:
            root = mhgu_recomp.folder(self._find(appid))
            if root is None:
                raise UpscalerError("not_installed")
            with ownership.as_owner(self.home):
                mhgu_hd.remove(root, self.proc)
        except mhgu_hd.PackError as error:
            raise UpscalerError({"game_running": "running", "link": "mhgu_link"}.get(error.code, f"mhgu_hd_{error.code}")) from None
        except OSError:
            raise UpscalerError("mhgu_hd_copy") from None
        finally:
            with self._lock:
                self._mhgu_busy = False
        return self.game(appid)

    def _mhgu_mark(self, appid: str, current: dict | None) -> None:
        """The in-game pill finds the port among Panel's installs without reading shortcuts on every overview."""
        on = bool(current and current["state"] in ("active", "changed"))
        entry = self.state["games"].get(appid) or {}
        if on != bool(entry.get("mhgu_recomp")):
            if on:
                self._game_state(appid)["mhgu_recomp"] = True
            else:
                entry.pop("mhgu_recomp", None)
            self._save()

    def _sparking_settings(self, installed, active):
        entry = self._game_state(installed.appid)
        key = "sparking_config"
        receipt = entry.get(key)
        if not active:
            if receipt is not None:
                if receipt and game_config.restore_profile(None, (), None, receipt)["state"] == "missing":
                    return
                del entry[key]
                self._save()
            return
        if receipt is not None and not receipt.get("pending"):
            return

        def remember(before, changes):
            entry[key] = {"path": before["path"], "before": before["values"], "managed": changes, "pending": True}
            self._save()

        if game_config.prepare_sparking(games.prefix_user(self.home, installed), remember, receipt):
            entry.setdefault(key, {}).pop("pending", None)
            self._save()

    def remove_mod(self, appid: str) -> dict:
        with self._manual_scaler_change(appid):
            self._idle()
            self.user_mods.remove(appid)
        return self.game(appid)

    # ---- files only the user can download ---------------------------------
    def _user_dependency(self, dependency_id: str):
        identifier = str(dependency_id)
        source = recipe_catalog.skyrim_linux() if identifier.startswith("skyrim-") else recipe_catalog.bundled()
        dependency = source.dependencies.get(identifier)
        if dependency is None or dependency.kind != "user_files":
            raise UpscalerError("unknown_dependency")
        return dependency

    def user_file_candidates(self, dependency_id: str) -> dict:
        home = Path(self.home)
        folders = [home / "Downloads", home / "Descargas"]
        folder = next((f for f in folders if f.is_dir()), home)
        return {"folder": str(folder), "candidates": user_deps.candidates(self._user_dependency(dependency_id), folders)}

    def add_user_file(self, appid: str, dependency_id: str, path: str) -> dict:
        dependency = self._user_dependency(dependency_id)
        chosen = Path(str(path))
        allowed = (Path(self.home).resolve(), Path("/run/media"))
        try:
            resolved = chosen.resolve(strict=True)
        except OSError:
            raise UpscalerError("user_file_unreadable") from None
        if not any(resolved.is_relative_to(root) for root in allowed):
            raise UpscalerError("user_file_unreadable")
        self._idle()
        try:
            self.user_files.adopt(dependency, resolved)
        except user_deps.UserFileError as error:
            if error.code == "rar_unsupported":
                raise UpscalerError("mod_rar_original" if dependency.sha256 else "mod_rar_unsupported") from None
            raise UpscalerError("user_file_wrong" if error.code in ("missing_files", "ambiguous_files")
                                else "user_file_unreadable") from None
        return self.game(appid)

    def remove_user_file(self, appid: str, dependency_id: str) -> dict:
        self._idle()
        self.user_files.remove(self._user_dependency(dependency_id))
        return self.game(appid)

    def set_exe(self, appid: str, exe: str | None) -> dict:
        self._idle()
        lookup = Counter()
        installed = self._find(appid, lookup)
        recovered_root = None
        if exe is None:
            if installed is None and not (self.state["games"].get(appid) or {}).get("manual_root"):
                raise UpscalerError("not_installed")
            relative = None
        elif installed is None or lookup["found_manual"]:
            if installed is not None:
                path = installed.root / exe
            else:
                path = Path(exe)
            recovered = games.recover_install(self.home, appid, path, lookup)
            if recovered is None or (installed is not None and recovered.root != installed.root):
                error = UpscalerError("invalid_exe")
                error.lookup = dict(lookup)
                raise error
            recovered_root, relative = recovered.root, recovered.exe
        else:
            try:
                root = installed.root.resolve(strict=True)
                resolved = (installed.root / exe).resolve(strict=True)
                relative = resolved.relative_to(root).as_posix()
                if not resolved.is_file() or resolved.suffix.lower() != ".exe":
                    raise ValueError("invalid_exe")
            except (OSError, ValueError, RuntimeError):
                raise UpscalerError("invalid_exe") from None
        with self._manual_scaler_change(appid), self._state_lock:
            if recovered_root is not None and self._manual_root_claimed(appid, recovered_root):
                error = UpscalerError("invalid_exe")
                error.lookup = {**lookup, "manual_claimed": 1}
                raise error
            entry = self._game_state(appid)
            if relative is None:
                entry.pop("exe", None)
            else:
                entry["exe"] = relative
            if recovered_root is None:
                entry.pop("manual_root", None)
            else:
                entry["manual_root"] = str(recovered_root)
            self._save()
        return self.game(appid)

    # ---- jobs ----------------------------------------------------------------
    def job(self, job_id: str | None = None) -> dict | None:
        """The current job or, by its id, one that finished just before another took its place."""
        with self._lock:
            if job_id and (self._job or {}).get("id") != job_id:
                return next((dict(job) for job in self._finished_jobs if job["id"] == job_id), None)
            return dict(self._job) if self._job else None

    def _update_job(self, **fields) -> None:
        with self._lock:
            if self._job is not None:
                self._job.update(fields)

    def begin(self, kind: str, appid: str, choice: dict | None = None) -> str:
        automatic = _auto_operation(choice)
        if automatic:
            self._idle()
        if not self._image_lock.acquire(blocking=not automatic):
            raise UpscalerError("busy")
        try:
            return self._begin(kind, appid, choice)
        finally:
            self._image_lock.release()

    def _require_idle_locked(self) -> None:
        if self._eclipse_busy or self._mhgu_busy or (self._job and self._job.get("state") == "running"):
            raise UpscalerError("busy")

    def _idle(self) -> None:
        """A running install reads the stored user files: they can't change under it."""
        with self._lock:
            self._require_idle_locked()

    def _begin(self, kind: str, appid: str, choice: dict | None = None) -> str:
        automatic = _auto_operation(choice)
        checkpoint = self._auto_checkpoint(appid, allow_corrupt=not automatic and kind == "uninstall", strict=True)
        self._guard_auto_checkpoint(appid, checkpoint, automatic)
        with self._lock:
            self._require_idle_locked()
            if self._job and self._job.get("ge_transition"):
                raise UpscalerError("transition_pending")
            self._cancel.clear()
            if self._job:
                self._finished_jobs.append(self._job)
            self._job = {
                "id": uuid.uuid4().hex[:12], "kind": kind, "appid": appid, "state": "running",
                "phase": "prepare", "done": 0, "total": 0, "error": None, "started": time.time(),
            }
            if automatic:
                self._job["automatic"] = {**automatic, "frontend_transition": checkpoint is not None}
            if kind == "install" and checkpoint and checkpoint.get("ge_transition"):
                self._job["ge_transition"] = checkpoint["ge_transition"]
            return self._job["id"]

    def cancel(self) -> dict | None:
        self._cancel.set()
        return self.job()

    def run(self, operation, *args) -> None:
        appid = str(args[0]) if args else ""
        requested = args[1] if len(args) > 1 and isinstance(args[1], dict) else None
        self._fallbacks = {}
        self.record_action(appid, operation.__name__, "started", requested)
        try:
            result = operation(*args)
            if automatic := _auto_operation(requested):
                with self._state_lock:
                    self._auto_claims[(appid, automatic["kind"], automatic["token"])] = time.monotonic() + AUTO_CLAIM_TIMEOUT_S
            self._update_job(state="done", phase="done", result=result)
        except (UpscalerError, AssetError) as error:
            detail = getattr(error, "detail", "")
            if detail and self.logger:
                self.logger.warning(f"Upscaler job failed: {error.code} ({detail})")
            self._update_job(state="error", error=error.code, detail=detail or None)
        except Exception as error:  # noqa: BLE001
            if self.logger:
                self.logger.warning(f"Upscaler job failed: {type(error).__name__}")
            self._update_job(state="error", error="internal_error")
        finally:
            job = self.job() or {}
            self.record_action(appid, operation.__name__, job.get("state", "unknown"), requested, job.get("error"))

    def begin_scaler_transition(self, appid: str, ge_transition: dict | None = None,
                                auto_repair_buildid: str | None = None, recovery_token: str | None = None,
                                auto_correction_ticket: str | None = None) -> dict:
        with self._image_lock:
            installed = self._find(appid)
            if installed is None:
                raise UpscalerError("not_installed")
            if games.running_under(installed.root, self.proc):
                raise UpscalerError("running")
            if self.job() and self.job().get("state") == "running":
                raise UpscalerError("busy")
            try:
                pending = self.scaler_transitions.pending(appid)
            except scaler_transition.TransitionError as error:
                raise UpscalerError(str(error)) from None
            automatic = _auto_operation({"auto_repair_buildid": auto_repair_buildid, "auto_correction_ticket": auto_correction_ticket})
            if recovery_token and (not pending or (pending.get("automatic") or {}).get("token") != recovery_token):
                raise UpscalerError("transition_token")
            if pending:
                if recovery_token and games.update_state(installed.state_flags):
                    raise UpscalerError("busy")
                if not recovery_token:
                    self._guard_auto_checkpoint(appid, pending, automatic)
                if Path(pending["root"]) != installed.root.resolve():
                    before = self.scaler_transitions.relocate(pending, installed.root)
                    scaler_transition.move_install((self.state["games"].get(appid) or {}).get("install"), before, installed.root)
                    self._save()
                return {"token": pending["token"], "restore": pending["restore"],
                        "previous_mako": pending.get("previous_mako"), "launch_receipt": pending.get("launch_receipt"),
                        "ge_transition": pending.get("ge_transition"), "recovery": True}
            self._guard_auto_repair(appid, auto_repair_buildid, installed.root)
            if auto_correction_ticket:
                correction = self.state["games"].get(appid, {}).get("auto_correction") or {}
                if (correction.get("ticket") != auto_correction_ticket
                        or correction.get("state") not in ("applying", "rolling_back")):
                    raise UpscalerError("transition_conflict")
                self._guard_correction_write(appid, correction, installed)
            if installed.launcher and (ge_transition or automatic):
                raise UpscalerError("transition_unsupported")
            if games.update_state(installed.state_flags):
                raise UpscalerError("updating")
            entry = self._game_state(appid)
            install = entry.get("install")
            helix_removed = _is_helix(install) and ge_transition is None
            if helix_removed:
                # HelixSR comes out before the switch: a failed switch leaves the game's own FSR, not HelixSR.
                entry["previous"] = diagnostics.snapshot(install, excerpt=True)
                try:
                    self._drop(install, installed.root)
                except OSError as error:
                    if self.logger:
                        self.logger.warning(f"HelixSR removal before a switch failed: {type(error).__name__}")
                    raise UpscalerError("helixsr_failed", type(error).__name__) from None
                entry["install"] = None
                self._save()
                install = None
            engine = install.get("engine", "optiscaler") if install else None
            if engine not in (None, "optiscaler", "dll", "proton") and not (ge_transition and engine == "helixsr"):
                raise UpscalerError("transition_unsupported")
            # Another tool's OptiScaler gives way when Panel's goes in; HelixSR's own manager keeps its install.
            if (not install and not helix_removed and not installed.native
                    and (self.game(appid)["analysis"]["foreign_identity"] or {}).get("engine") == "helixsr"):
                raise UpscalerError("foreign")
            restore = {"overrides": _overrides(install) if install.get("engine") != "dll" else [],
                       "args": list(install.get("args", [])),
                       "env": {install["env"]: "1"} if engine == "proton" and install.get("env") else {}} if install and not installed.launcher else None
            if restore is not None and skyrim.applies_to(installed):
                restore.update(_launch_result(install))
            try:
                launch_receipt = self.get_launch_receipt(appid, "upscaler")
                target = install.get("target") if engine in ("optiscaler", "dll") else None
                checkpoint = self.scaler_transitions.begin(appid, installed.root, entry, restore, target,
                                                           self.mako_status(appid).get("profiles", {}).get(appid),
                                                           self._managed_configuration(target) if target else {},
                                                           launch_receipt=launch_receipt,
                                                           ge_transition=ge_transition, automatic=automatic)
                return {**checkpoint, "helix_removed": helix_removed, "launch_receipt": launch_receipt,
                        "ge_transition": ge_transition}
            except (scaler_transition.TransitionError, OSError, ValueError) as error:
                code = str(error) if isinstance(error, scaler_transition.TransitionError) else "transition_conflict"
                if helix_removed:
                    if self.logger:
                        self.logger.warning(f"Switch could not start after HelixSR came out: {code}")
                    code = "transition_failed_clean"
                raise UpscalerError(code) from None

    def _kept_current(self, appid: str) -> dict | None:
        """With an upscaler left in the game, its launch options stay too: the earlier ones would load a second one."""
        return {"kept_current": True} if self._game_state(appid).get("install") else None

    def finish_scaler_transition(self, appid: str, token: str, rollback: bool = False) -> dict | None:
        with self._image_lock:
            installed = self._find(appid)
            if installed is None:
                raise UpscalerError("not_installed")
            if games.running_under(installed.root, self.proc):
                raise UpscalerError("running")
            if self.job() and self.job().get("state") == "running":
                raise UpscalerError("busy")
            try:
                pending = self.scaler_transitions.pending(appid)
                if not pending or pending.get("token") != token or Path(pending["root"]) != installed.root.resolve():
                    raise scaler_transition.TransitionError("transition_token")
                if rollback and pending.get("kept_current"):
                    return self._kept_current(appid)
                if rollback and pending.get("automatic") and games.update_state(installed.state_flags):
                    raise UpscalerError("busy")
                if rollback and "rollback_result" not in pending:
                    current = self._game_state(appid).get("install") or {}
                    prior = pending.get("restore")
                    removed = {"removed_overrides": list(current.get("added_overrides", [])),
                               "removed_args": list(current.get("added_args", [])), "env": _owned_env(current)}
                    skse_added = skyrim.applies_to(installed) and bool(_launch_result(current))
                    pending["rollback_result"] = ({"overrides": [], "args": [], **removed, **(prior or {}),
                                                   "env": {**removed["env"], **(prior or {}).get("env", {})}}
                                                  if not installed.launcher and (prior or any(removed.values()) or skse_added) else None)
                    self.scaler_transitions._save(pending)
                receipt = pending.get("recipe_prefix")
                if pending.get("recipe_dependencies"):
                    receipt = prefix_dependencies.recover_pending(self.home, installed) or receipt
                if rollback and receipt:
                    prefix_dependencies.rollback(receipt, installed.root, self.proc)
                try:
                    checkpoint = self.scaler_transitions.finish(appid, token, rollback)
                except scaler_transition.TransitionError as error:
                    pending = self.scaler_transitions.pending(appid)
                    if not rollback or not pending or str(error) not in ("transition_conflict", "transition_unsafe_path"):
                        raise
                    checkpoint = None
                    if "restoring" in pending:
                        # Cut halfway: the rest goes back and only what somebody changed since stays.
                        checkpoint = self.scaler_transitions.finish(appid, token, True, keep_changed=True)
                if checkpoint is None:
                    # The game replaced files Panel had installed (an update or verify): those are the game's now,
                    # so the change is kept as it is instead of leaving the game stuck between two states.
                    if self.logger:
                        self.logger.warning("Upscaler rollback found game-updated files; keeping the current install")
                    if receipt:
                        prefix_dependencies.finish(receipt, self.proc)
                    # The page still has launch options to settle: it closes this checkpoint once it does.
                    pending.pop("restoring", None)
                    pending["kept_current"] = True
                    self.scaler_transitions._save(pending)
                    return self._kept_current(appid)
                if rollback:
                    if skyrim.applies_to(installed):
                        self._rollback_skyrim(installed, checkpoint)
                    if record := checkpoint.get(game_config.PROFILE_RECEIPT):
                        game_config.rollback_profile(record)
                    if receipt:
                        checkpoint["recipe_prefix"] = receipt
                        self.scaler_transitions._save(checkpoint)
                    if installed.launcher:
                        self._rollback_launcher(installed, self._game_state(appid).get("install"), checkpoint["entry"].get("install"))
                    with self._state_lock:
                        restored = copy.deepcopy(checkpoint["entry"])
                        current = self.state["games"].get(appid, {})
                        _keep_component_attempt(restored, current)
                        for key in ("auto_repair_attempt", "auto_repair_buildids", "auto_correction", "auto_correction_attempts", "foreign_backup"):
                            if key in current:
                                restored[key] = current[key]
                            else:
                                restored.pop(key, None)
                        self.state["games"][appid] = restored
                        self._save()
                    self._return_foreign(appid, (checkpoint["entry"].get("foreign_backup") or {}).get("at"))
                    return checkpoint.get("rollback_result")
                if receipt:
                    prefix_dependencies.finish(receipt, self.proc)

                entry = self._game_state(appid)
                correction = entry.get("auto_correction") or {}
                automatic = pending.get("automatic") or {}
                if ("rollback_result" not in pending and automatic.get("kind") == "correction"
                        and correction.get("state") == "applying" and self._auto_receipt_matches(entry, automatic)):
                    install = entry["install"]
                    pending["trial_install_at"] = install["installed_at"]
                    pending["trial_options"] = {key: install.get(key) for key in ("options", "edited", "image_overrides")}
                    relative_ini = (Path(install["target"]).resolve() / "OptiScaler.ini").relative_to(pending["root"]).as_posix()
                    pending["trial_ini"] = _small_text(self.scaler_transitions._path(pending, relative_ini))
                    self.scaler_transitions._save(pending)
                    self.correction_trials.directory.mkdir(parents=True, exist_ok=True)
                    self.correction_trials.clear(appid)
                    os.replace(self.scaler_transitions._folder(appid), self.correction_trials._folder(appid))
                else:
                    self.scaler_transitions.clear(appid)
                self._clear_ge_transition(appid)
                return None
            except scaler_transition.TransitionError as error:
                raise UpscalerError(str(error)) from None
            except prefix_dependencies.DependencyError as error:
                raise UpscalerError(error.code) from None
            except (OSError, ValueError):
                raise UpscalerError("transition_conflict") from None

    def _clear_ge_transition(self, appid: str) -> None:
        with self._lock:
            if self._job and self._job["appid"] == appid:
                self._job.pop("ge_transition", None)

    # ---- install -------------------------------------------------------------
    def _guard_correction_write(self, appid: str, correction: dict, installed: games.Installed) -> None:
        if self.state["games"].get(appid, {}).get("auto_correction") is not correction:
            raise UpscalerError("transition_conflict")
        current = self._find(appid)
        if (current is None or current.root != installed.root or current.build_id != correction["steam_buildid"]
                or current.state_flags != games.STATE_FULLY_INSTALLED):
            raise UpscalerError("update_pending")
        if games.running_under(current.root, self.proc):
            raise UpscalerError("running")

    def _guard_auto_repair(self, appid: str, buildid: str | None, root: Path | None = None) -> None:
        if buildid is None:
            return
        attempt = self.state["games"].get(appid, {}).get("auto_repair_attempt") or {}
        if attempt.get("result") != "pending" or attempt.get("buildid") != buildid:
            raise UpscalerError("update_pending")
        install = self.state["games"].get(appid, {}).get("install")
        if install and attempt.get("source_at", install.get("installed_at")) != install.get("installed_at"):
            raise UpscalerError("transition_conflict")
        current = self._find(appid)
        if (current is None or current.build_id != buildid or current.state_flags != games.STATE_FULLY_INSTALLED
                or (root is not None and current.root != root)):
            raise UpscalerError("update_pending")
        if games.running_under(current.root, self.proc):
            raise UpscalerError("running")
        if install:
            previous_build = install.get("game_build")
            if (not buildid.isdecimal() or not buildid.lstrip("0")
                    or not isinstance(previous_build, str) or not previous_build.isdecimal() or not previous_build.lstrip("0")
                    or buildid.lstrip("0") == previous_build.lstrip("0")):
                raise UpscalerError("update_pending")
            target = _installed_target(install, current.root)
            if target is None or not _managed_manifest(target):
                raise UpscalerError("transition_conflict")

    def _guard(self, appid: str, confirm_anti_cheat: bool = False, engine: str | None = None) -> tuple[games.Installed, dict, Path]:
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        if installed.native:
            raise UpscalerError("native_game")
        update = games.update_state(installed.state_flags)
        if update:
            raise UpscalerError("updating" if update == "running" else "update_pending")
        if games.running_under(installed.root, self.proc):
            raise UpscalerError("running")
        recipe = self._recipe(appid, self._identity(installed, self._game_state(appid)), installed)
        analysis = _recipe_anti_cheat(_dll_route(games.analyze(installed.root, self._game_state(appid).get("exe"),
                                                              recipe.exe if recipe else installed.exe), recipe), recipe)
        if not analysis["target"]:
            raise UpscalerError("no_exe")
        if analysis["anti_cheat"] and not confirm_anti_cheat and engine not in analysis.get("anti_cheat_exempt", ()):
            raise UpscalerError("anti_cheat")
        return installed, analysis, Path(analysis["target"])

    def _restore_automatic(self, appid: str, checkpoint: dict) -> bool:
        installed = self._find(appid)
        if (installed is None or installed.root.resolve() != Path(checkpoint["root"])
                or games.update_state(installed.state_flags) or games.running_under(installed.root, self.proc)):
            if not checkpoint.get("launch_failed"):
                checkpoint["launch_failed"] = True
                self.scaler_transitions._save(checkpoint)
            return False
        receipt = checkpoint.get("recipe_prefix")
        restored = self.scaler_transitions.finish(appid, checkpoint["token"], True)
        if skyrim.applies_to(installed):
            self._rollback_skyrim(installed, restored)
        with self._state_lock:
            current = self.state["games"].get(appid, {})
            _keep_component_attempt(restored["entry"], current)
            self.state["games"][appid] = restored["entry"]
            self._save()
        if restored.get("recipe_dependencies"):
            receipt = prefix_dependencies.recover_pending(self.home, installed) or receipt
        if receipt:
            prefix_dependencies.rollback(receipt, installed.root, self.proc)
            restored.pop("recipe_prefix", None)
            restored["recipe_dependencies"] = False
            self.scaler_transitions._save(restored)
        if checkpoint.get("backend_automatic"):
            self.scaler_transitions.clear(appid)
            if (self.job() or {}).get("appid") == appid:
                self._update_job(leftover=None)
        return True

    def install(self, appid: str, choice: dict) -> dict:
        before = self._foreign_at(appid)
        try:
            return self._install_as(appid, choice)
        except Exception:
            self._return_foreign(appid, before)
            raise

    def _foreign_at(self, appid: str):
        return (self.state["games"].get(appid, {}).get("foreign_backup") or {}).get("at")

    def _take_over(self, appid: str, installed: games.Installed, analysis: dict) -> dict:
        """Another tool's OptiScaler gives way to Panel's: kept whole, and back in place if this install fails."""
        try:
            self._adopt_foreign(appid)
        except UpscalerError as error:
            raise UpscalerError("foreign") if error.code in ("foreign_helix", "no_foreign", "still_patched") else error
        if self.logger:
            self.logger.info("Another tool's OptiScaler was set aside for Panel's")
        return _dll_route(games.analyze(installed.root, self._game_state(appid).get("exe"), analysis["exe"]),
                          self._recipe(appid, self._game_state(appid).get("identity"), installed))

    def _return_foreign(self, appid: str, before) -> None:
        """Puts back what `_take_over` moved since `before`, when no install of Panel's is there to need its place."""
        if self._foreign_at(appid) in (None, before) or self._game_state(appid).get("install"):
            return
        try:
            self._restore_foreign(appid)
        except (UpscalerError, OSError) as error:
            if self.logger:
                self.logger.warning(f"The OptiScaler set aside could not go back: {getattr(error, 'code', type(error).__name__)}")

    def _install_as(self, appid: str, choice: dict) -> dict:
        automatic = _auto_operation(choice)
        if automatic is None:
            job = self.job() or {}
            if job.get("kind") == "install" and job.get("appid") == appid and job.get("state") == "running" and not job.get("automatic"):
                return self._install(appid, choice)
            with self._manual_scaler_change(appid):
                return self._install(appid, choice)
        with self._image_lock:
            installed = self._find(appid)
            entry = self.state["games"].get(appid) or {}
            if installed is None:
                raise UpscalerError("not_installed")
            if automatic["kind"] == "repair":
                self._guard_auto_repair(appid, automatic["token"], installed.root)
            else:
                correction = entry.get("auto_correction") or {}
                if (correction.get("ticket") != automatic["token"]
                        or correction.get("state") not in ("applying", "rolling_back")):
                    raise UpscalerError("transition_conflict")
                self._guard_correction_write(appid, correction, installed)
            checkpoint = self.scaler_transitions.pending(appid)
            self._guard_auto_checkpoint(appid, checkpoint, automatic)
            if checkpoint is None:
                previous = entry.get("install") or {}
                if not previous or previous.get("engine") in ("proton", "helixsr") or installed.launcher:
                    raise UpscalerError("transition_unsupported")
                target = Path(previous["target"])
                try:
                    self.scaler_transitions.begin(appid, installed.root, entry, None, target,
                                                  configuration=self._managed_configuration(target),
                                                  automatic=automatic, backend_automatic=True)
                except scaler_transition.TransitionError as error:
                    raise UpscalerError(str(error)) from None
                checkpoint = self.scaler_transitions.pending(appid)
            if (Path(checkpoint["root"]) != installed.root.resolve()
                    or (checkpoint["entry"].get("install") or {}).get("installed_at")
                    != (entry.get("install") or {}).get("installed_at")):
                raise UpscalerError("transition_conflict")
        try:
            return self._install(appid, choice, automatic)
        except Exception:
            with self._image_lock:
                checkpoint = self.scaler_transitions.pending(appid)
                if checkpoint and checkpoint.get("automatic") == automatic:
                    self._restore_automatic(appid, checkpoint)
            raise

    def _prepare_components(self, appid, installed, entry, verbs, *, mandatory) -> str | None:
        if not verbs:
            return None
        self._update_job(phase="dependencies")
        checkpoint = self.scaler_transitions.pending(appid)
        if checkpoint is not None:
            checkpoint["recipe_dependencies"] = True
            self.scaler_transitions._save(checkpoint)
        attempts: list[dict] = []
        report = {}
        try:
            receipt = prefix_dependencies.prepare(self.home, installed, verbs, self.logger, self.proc, attempts,
                                                  cancelled=self._cancel.is_set)
        except (prefix_dependencies.DependencyError, OSError) as error:
            code = _component_error(report, error)
            if code in ("running", "cancelled"):
                raise UpscalerError(code) from None
            prefix_dependencies.abandon(self.home, installed, self.proc)
            if checkpoint is not None:
                checkpoint["recipe_dependencies"] = False
                self.scaler_transitions._save(checkpoint)
            if mandatory:
                raise UpscalerError(code) from None
            return code
        finally:
            entry["windows_components"] = report
            report.update(at=time.time(), attempts=attempts[-8:])

        if not receipt:
            return None
        if receipt.get("msvcp140"):
            report["msvcp140"] = str(receipt["msvcp140"])[:40]
        if checkpoint is not None:
            checkpoint["recipe_prefix"] = receipt
            self.scaler_transitions._save(checkpoint)
        try:
            prefix_dependencies.publish(receipt, installed.root, self.proc)
            if checkpoint is None:
                prefix_dependencies.finish(receipt, self.proc)
        except (prefix_dependencies.DependencyError, OSError) as error:
            code = _component_error(report, error)
            if isinstance(error, OSError):
                raise
            raise UpscalerError(code) from None
        return None

    def _install(self, appid: str, choice: dict, automatic_operation: dict | None = None) -> dict:
        if appid in eclipse.STANDALONE and (self.eclipse.directory / appid / "receipt.json").exists():
            raise UpscalerError("dll_conflict")
        correction = None
        if ticket := choice.get("auto_correction_ticket"):
            entry = self.state["games"].get(appid, {})
            correction = entry.get("auto_correction") or {}
            if (correction.get("ticket") != ticket or correction.get("state") not in ("applying", "rolling_back")
                    or correction.get("written_at") is not None or correction.get("build") != choice.get("build")):
                raise UpscalerError("transition_conflict")
            previous = entry.get("install") or {}
            if previous.get("installed_at") != correction["source_at"]:
                raise UpscalerError("transition_conflict")
            context = self._correction_context(appid, entry, previous)
            if not context:
                raise UpscalerError("transition_conflict")
            self._guard_correction_write(appid, correction, context[0])
            patch = correction["to" if correction["state"] == "applying" else "from"]
            changed = {key: value for key, value in patch.items() if correction["from"].get(key) != correction["to"].get(key)}
            if correction["state"] == "rolling_back":
                # Only reverse settings still holding the trial value. A manual change owns its new value.
                options = previous.get("options") or {}
                changed = {key: value for key, value in changed.items() if options.get(key, False if key == "vulkan_native" else "recommended")
                           == correction["to"][key]}
            choice = {**(previous.get("options") or {}), **changed, "build": correction["build"],
                      "proxy": previous.get("proxy")}
        auto_repair_buildid = choice.get("auto_repair_buildid")
        if auto_repair_buildid is not None:
            self._guard_auto_repair(appid, auto_repair_buildid)
            entry = self.state["games"].get(appid, {})
            installed_upscaler = entry.get("install")
            installed = self._find(appid)
            if (not isinstance(installed_upscaler, dict) or installed_upscaler.get("build") != choice.get("build")
                    or (self._status(installed_upscaler, entry, check_dll=False) != "broken"
                        and (installed is None or not self._managed_dll_changed(appid, installed_upscaler, installed)))):
                raise UpscalerError("transition_conflict")
            choice = {**(installed_upscaler.get("options") or {}), "build": installed_upscaler["build"],
                      "proxy": installed_upscaler.get("proxy"), "auto_repair_buildid": auto_repair_buildid}
        build = catalog.BUILDS.get(str(choice.get("build")))
        if build is None or not build.available:
            raise UpscalerError("unknown_build")
        native_requested = choice.get("vulkan_native") is True
        if native_requested and build.engine != "optiscaler":
            raise UpscalerError("native_vulkan_unavailable")
        route = choice.get("fg_route")
        fg_provider = route if choice.get("fg") == "on" and isinstance(route, str) and route in catalog.FG_ADDONS else None
        wants_anr = fg_provider == "anr"
        wants_helix_fg = fg_provider == catalog.HELIXSR_FG_ROUTE
        if build.engine != "optiscaler":
            if fg_provider:
                raise UpscalerError("anr_build" if wants_anr else "helixsr_fg_build")
            choice = {key: value for key, value in choice.items() if key != "optiscaler_release"}

        if self.scaler_transitions.pending(appid) and build.engine not in ("optiscaler", "dll"):
            raise UpscalerError("transition_unsupported")
        if build.engine == "dll":
            return self._install_dll(appid, build, choice)
        if build.engine == "helixsr":
            return self._install_helix(appid, build, choice)
        if build.engine == "proton":
            return self._install_proton(appid, build, choice)
        if choice.get("proxy") and str(choice["proxy"]) not in catalog.PROXIES and not (
                appid == "582010" and choice["proxy"] == "dinput8.dll"):
            raise UpscalerError("invalid_proxy")
        installed, analysis, target = self._guard(appid, bool(choice.get("confirm_anti_cheat")), build.engine)
        skyrim_upscaling = skyrim.applies_to(installed)
        launch = None
        if skyrim_upscaling:
            # Community Shaders sets the render size: OptiScaler's ratio override would pin it to the panel default.
            choice = {**choice, "quality": None}
            if target != installed.root.resolve():
                raise UpscalerError("skyrim_dependencies")
            if choice.get("fg") == "on" and not choice.get("fg_route"):
                choice = {**choice, "fg_route": skyrim.FG_ROUTE}
        entry = self._game_state(appid)
        recipe = self._recipe(appid, self._identity(installed, entry), installed)
        skyrim_lighting = skyrim_upscaling and recipe is not None and (
            recipe.mod_settings.get(skyrim.SETTINGS, {}).get(skyrim.LIGHTING_KEY) == "false")
        if skyrim_upscaling and not skyrim.settings_writable(
                installed.root, _skyrim_fg_enabled(choice), lighting=skyrim_lighting):
            raise UpscalerError("recipe_files_invalid", "SettingsUser.json")
        required, _prefer = _signing(recipe, analysis)
        if correction and (required or analysis.get("anti_cheat")):
            raise UpscalerError("anti_cheat")
        previous = entry.get("install") if isinstance(entry.get("install"), dict) else {}
        previous_options = previous.get("options") or {}
        wants_xefg_v10 = False
        if self.gpu == "intel" and choice.get("fg") == "on":
            nightly_fg = solution_plan.resolve(self.gpu, analysis, recipe, 10, build.engine, route)
            plan = solution_plan.requested_fg(nightly_fg, choice)
            multiplier = choice.get("fg_multiplier")
            arc_mfg = self.arc_mfg and type(multiplier) is int and multiplier in (2, 3, 4)
            wants_xefg_v10 = bool(plan and (plan.get("input") == "xefg" or (plan.get("output") == "xefg" and arc_mfg)))
        release = choice.get("optiscaler_release")
        inherited_release = previous_options.get("optiscaler_release")
        if release not in catalog.OPTISCALER_RELEASES and inherited_release in catalog.OPTISCALER_RELEASES:
            recommended_build = catalog.for_game(build, analysis["inputs"], self.gpu, recipe, require_signed=required)
            keep_release = (previous.get("build") == build.id and not fg_provider and not wants_xefg_v10
                            and catalog.ASSETS[recommended_build.archive].generation < 10)
            release = inherited_release if keep_release else "recommended"
        if release in catalog.OPTISCALER_RELEASES:
            choice = {**choice, "optiscaler_release": release}
        else:
            release = "recommended"

        try:
            effective_build = catalog.for_install(build, analysis["inputs"], self.gpu, recipe, require_signed=required,
                                                  optiscaler_release=release)
            if wants_xefg_v10 and release == "recommended" and not required and catalog.ASSETS[effective_build.archive].generation < 10:
                effective_build = catalog.for_install(build, analysis["inputs"], self.gpu, recipe, optiscaler_release="nightly")
        except catalog.CatalogError as error:
            raise UpscalerError(str(error)) from None
        if fg_provider:
            if required or release == "stable":
                raise UpscalerError("optiscaler_release_unsupported")
            provider_build = effective_build if release == "nightly" else build
            if not catalog.anr_capable(provider_build, self.gpu) or (wants_helix_fg and not catalog.anr_capable(effective_build, self.gpu)):
                raise UpscalerError("anr_build" if wants_anr else "helixsr_fg_build")
        try:
            automatic = auto_recipes.plan(recipe, installed)
        except auto_recipes.RecipeError as error:
            raise UpscalerError(error.code) from None
        if skyrim_upscaling and automatic:
            if not skyrim.recipe_compatible(installed) or (
                    not any(self.user_files.sources(dep) for dep in auto_recipes.dependencies(automatic) if dep.kind == "user_files")
                    and skyrim.can_enable(installed, _skyrim_available(target, ()))):
                automatic = None
            elif not skyrim.can_enable(installed, _skyrim_available(target, self._skyrim_planned(installed, automatic))):
                raise UpscalerError("skyrim_dependencies")
        if automatic and diagnostics._steam_config(self.home, appid).get("launch_diagnostics", {}).get("reshade_redirected"):
            raise UpscalerError("recipe_unsupported")
        if automatic and not self.scaler_transitions.pending(appid):
            raise UpscalerError("recipe_transaction_required")
        mhw = bool(automatic and "mhw-fsr" in automatic.dependencies)
        digimon = bool(automatic and "digimon-dlss" in automatic.dependencies)
        if not (mhw or digimon) and {"mhw-fsr", "digimon-dlss"}.intersection(previous.get("recipe_dependencies") or ()):
            raise UpscalerError("recipe_unsupported")
        if not mhw and choice.get("proxy") == "dinput8.dll":
            raise UpscalerError("invalid_proxy")
        if mhw or digimon:
            if effective_build.id != "fsr-4.1.2-beta" or effective_build.archive != catalog.OPTISCALER_BETA:
                raise UpscalerError("recipe_unsupported")
        if digimon:
            _guard_bridge_files(target, previous, ("winmm.dll", "dxgi.dll", "digimondlss.addon64",
                                                   "amd_fidelityfx_loader_dx12.dll", "amd_fidelityfx_upscaler_dx12.dll",
                                                   "nvngx_dlss.dll"))
            choice = {**choice, "proxy": "winmm.dll", "quality": None}
        if mhw:
            _guard_mhw(target, previous)
            choice = _mhw_choice(choice)
        if wants_xefg_v10 and (required or release == "stable"):
            raise UpscalerError("optiscaler_release_unsupported")
        solution = solution_plan.resolve(self.gpu, analysis, recipe, catalog.ASSETS[effective_build.archive].generation,
                                         build.engine, choice.get("fg_route"), dependencies_ready=bool(automatic))
        if skyrim_upscaling:
            solution = skyrim.offer_fg(solution)
        native_selector = catalog.native_vulkan_selector(effective_build, solution["effective_api"], self.gpu, required) if native_requested else None
        if native_requested and native_selector is None:
            raise UpscalerError("native_vulkan_unavailable")
        _requested_fg(solution, choice, self.gpu, self.arc_mfg)
        edited = previous.get("edited", {}) if previous.get("engine", "optiscaler") == "optiscaler" else {}
        image_overrides = previous.get("image_overrides", {}) if previous.get("engine", "optiscaler") == "optiscaler" else {}
        if image_overrides:
            old_ini = Path(previous["target"]) / "OptiScaler.ini"
            if old_ini.exists() or auto_repair_buildid is None:
                image_overrides = _image_overrides(previous, image_settings.read(old_ini, installed.root))
        def needed(chosen_build, chosen_recipe) -> list[catalog.Asset]:
            result = catalog.build_assets(chosen_build)
            if chosen_recipe:
                result += [catalog.ASSETS[a] for a in dict.fromkeys(chosen_recipe.files.values()) if catalog.ASSETS[a] not in result]
                if chosen_recipe.optipatcher:
                    result.append(catalog.ASSETS[catalog.OPTIPATCHER])
            if wants_anr:
                result.append(catalog.ASSETS[catalog.ANR_FG])
            elif wants_helix_fg:
                result.append(catalog.ASSETS[catalog.HELIXSR_ARCHIVE])
            return result + auto_recipes.assets(automatic)

        # Everything is downloaded before the current install comes out: a failed or cancelled download leaves
        # the game exactly as it was.
        unlocker = bool(automatic and "hzd-dlss-unlocker" in automatic.dependencies)
        self._recover_orphan(target, preserve_proxies=skyrim_upscaling or unlocker)
        if wants_helix_fg:
            _guard_helix_fg_files(target, previous)
        # A signed-only recipe is validated against the catalog's own files: a newer OptiScaler fails to hook the signed FSR 4.
        pinned_only: set[str] = {asset.id for asset in needed(effective_build, recipe)} if required else set()
        if wants_helix_fg:
            pinned_only.add(catalog.HELIXSR_ARCHIVE)
        paths, chosen = self._fetch_assets(needed(effective_build, recipe), pinned_only)
        self._check_signatures(effective_build, needed(effective_build, recipe), paths, chosen)
        # Unsigned helpers nothing needs stay out only when the chosen build itself is signed; an unsigned build goes in whole.
        signed_package = required and catalog.build_signed(effective_build)
        if wants_anr:
            try:
                _anr_sources(paths[catalog.ANR_FG], "")
            except UpscalerError:
                # A newer add-on laid out differently: the catalog's own release, before the game is touched.
                pinned_only.add(catalog.ANR_FG)
                paths, chosen = self._fetch_assets(needed(effective_build, recipe), pinned_only)
                _anr_sources(paths[catalog.ANR_FG], "")
        # Newest release, then the catalog's own, then that one repaired.
        for attempts_left in (2, 1, 0):
            try:
                dependency_sources = auto_recipes.sources(automatic, paths, self.user_files)
                break
            except auto_recipes.RecipeError as failure:
                missing = isinstance(failure, auto_recipes.MissingRecipeFiles)
                outdated = (self._repair_recipe_files(failure.members, chosen, automatic) if missing and attempts_left
                            else {asset.id for asset in auto_recipes.assets(automatic)} - pinned_only)
                if not attempts_left or not (missing or outdated):
                    raise UpscalerError(failure.code) from None
            if outdated:
                pinned_only |= outdated
                paths, chosen = self._fetch_assets(needed(effective_build, recipe), pinned_only)
        provider_payload = {}
        if wants_helix_fg:
            try:
                provider_payload = helixsr_fg.payload(paths[catalog.HELIXSR_ARCHIVE])
            except (OSError, ValueError, zipfile.BadZipFile):
                raise UpscalerError("helixsr_fg_layout") from None
            _guard_helix_fg_files(target, previous)
        mod = self.user_mods.status(appid)
        if mod and mod.get("target") != Path(analysis["target"]).relative_to(installed.root).as_posix():
            raise UpscalerError("mod_moved")
        mod_sources = self.user_mods.sources(appid)
        settings = recipe.mod_settings if mod_sources and recipe else {}
        erss6 = "ERSS2/ERSS-FG.toml" in settings and {
            "dxgi.dll", "erss.dll", "erss/bin/amd_fidelityfx_loader_dx12.dll"
        } <= {name.casefold() for name in mod_sources}
        if erss6:
            # ERSS 6 reserves DXGI and uses different enums: 0 is native AA, 2 is Quality.
            settings = {"ERSS/ERSS.toml": {"Upscale.Provider": "2", "Upscale.Quality": "2", "FrameGen.Provider": "2"}}
        # The mod's settings as the user left them: the old install takes those files away with it.
        kept_settings = {relative: _small_text(target / relative) for relative in settings}
        mhw_seed = None
        if mhw and "mhw-fsr" in (previous.get("recipe_dependencies") or ()) and previous.get("target") == str(target):
            if (target / _MHW_INI).exists():
                mhw_seed = _mhw_settings(target / _MHW_INI, choice)
            output = ini.read(_small_text(target / "OptiScaler.ini"), _MHW_LATENCY)
            if output and output.isascii() and output.isdecimal():
                edited = {**edited, _MHW_LATENCY: output}
        helix_backbuffer = wants_helix_fg and helixsr_fg.needs_backbuffer(recipe)
        hudless_before = previous.get("helix_hudless_before")
        live_hudless = None
        if (helix_backbuffer or hudless_before is not None) and previous.get("target"):
            try:
                text = image_settings.read(Path(previous["target"]) / "OptiScaler.ini", installed.root)
                live_hudless = ini.read(text, helixsr_fg.HUDLESS)
            except image_settings.SettingsError:
                pass
        requested_proxy = str(choice.get("proxy") or _recipe_proxy(recipe) or "dxgi.dll")
        if erss6:
            requested_proxy = "winmm.dll"
        if skyrim_upscaling:
            _validate_skyrim_sources(target, dependency_sources)
            if not skyrim.can_enable(installed, _skyrim_available(target, dependency_sources)):
                raise UpscalerError("skyrim_dependencies")
            mod_settings = {key: value for key, value in (recipe.mod_settings if recipe and mod_sources else {}).items()
                            if key != skyrim.SETTINGS}
            release_asset = catalog.ASSETS[effective_build.archive]
            payload = _archive_sources(paths[effective_build.archive], release_asset.generation)
            if signed_package:
                payload = self._signed_package(payload, target)
            prefix = f"{effective_build.extra_dir}/" if effective_build.extra_dir else ""
            package_names = {*payload, *(prefix + name for name in effective_build.replace),
                             *(prefix + catalog.ASSETS[asset].filename for asset in effective_build.assets)}
            recipe_names = set(recipe.files) if recipe else set()
            if recipe and prefix:
                recipe_names.update(name for name in recipe.optiscaler_root_files if prefix + name in package_names)
            _skyrim_proxy(target, requested_proxy, (*dependency_sources, *package_names, *recipe_names, *mod_settings),
                          mod_sources, previous.get("target") == str(target))
            launch = (self._launch_swap(recipe.mod_launch_exe) if recipe and recipe.mod_launch_exe else
                      {"env": {}, "wrappers": [skyrim.SKSE_WRAPPER]})
        if correction:
            self._guard_correction_write(appid, correction, installed)
        skyrim_overridden = skyrim.overridden(installed.root, previous.get("skyrim_settings")) if skyrim_upscaling else ()
        lighting_overridden = skyrim.overridden(
            installed.root, previous.get("skyrim_lighting"),
            section_name=skyrim.LIGHTING_SECTION, defaults=skyrim.LIGHTING_SETTINGS,
        ) if skyrim_lighting else ()
        if not skyrim_upscaling:
            occupied = _occupied_proxies(target, previous.get("target") == str(target)) if unlocker else set()
            proxy = "dinput8.dll" if mhw else _mod_proxy(requested_proxy, mod_sources, occupied, unlocker)
        if unlocker:
            self._prepare_components(appid, installed, entry, auto_recipes.verbs(automatic), mandatory=True)
        digimon_mode = None
        if digimon and "digimon-dlss" in (previous.get("recipe_dependencies") or ()):
            digimon_mode = ini.read(_small_text(target / "ReShade.ini"), "DigimonDLSS.Mode")
        left = self._replace(appid, entry, installed, auto_repair_buildid)
        # Files the game replaced since (an update) stayed behind with stale backups: those copies go, the game's stay.
        self._recover_orphan(target, preserve_proxies=skyrim_upscaling or unlocker)
        if left is not None:
            analysis = games.analyze(installed.root, entry.get("exe"), analysis["exe"])
        if analysis["foreign"]:
            analysis = self._take_over(appid, installed, analysis)

        recipe = self._recipe(appid, entry.get("identity"), installed)
        build = (catalog.for_game(build, analysis["inputs"], self.gpu, recipe, require_signed=required)
                 if required or (release == "recommended" and not wants_xefg_v10) else effective_build)
        assets = needed(build, recipe)
        if any(asset.id not in paths for asset in assets):
            if required:
                pinned_only |= {asset.id for asset in assets}
            paths, chosen = self._fetch_assets(assets, pinned_only)
            self._check_signatures(build, assets, paths, chosen)
            signed_package = required and catalog.build_signed(build)

        self._update_job(phase="copy")
        archive_asset = catalog.ASSETS[build.archive]
        archive = paths[build.archive]
        sources = _archive_sources(archive, archive_asset.generation)
        base_ini = sources.pop("OptiScaler.ini").read_text(encoding="utf-8", errors="replace")
        injector = sources.pop("OptiScaler.dll")
        if signed_package:
            sources = self._signed_package(sources, target)
        if build.injector:
            injector = paths[build.injector]
        if mhw:
            sources["OptiScaler.asi"] = injector
        elif not skyrim_upscaling:
            sources[proxy] = injector
        prefix = f"{build.extra_dir}/" if build.extra_dir else ""
        for name, asset_id in build.replace.items():
            sources[prefix + name] = paths[asset_id]
        for asset_id in build.assets:
            sources[prefix + catalog.ASSETS[asset_id].filename] = paths[asset_id]
        if recipe:
            for name, asset_id in recipe.files.items():
                sources[name] = paths[asset_id]
            if recipe.optipatcher:
                sources[f"{prefix}plugins/OptiPatcher.asi"] = paths[catalog.OPTIPATCHER]
            sources = _with_root_files(sources, prefix, recipe.optiscaler_root_files)
        extra: dict[str, Path] = {}
        if wants_anr:
            extra.update(_anr_sources(paths[catalog.ANR_FG], prefix))
            sources.update(extra)

        extra.update(dependency_sources)
        sources = {**dependency_sources, **sources}
        if skyrim_upscaling:
            proxy = _skyrim_proxy(target, requested_proxy, (*sources, *mod_settings), mod_sources)
            sources[proxy] = injector
        provider_names = {(helixsr_fg.DIRECTORY / name).as_posix().casefold() for name in provider_payload}
        if provider_names.intersection(name.casefold() for name in sources):
            raise UpscalerError("helixsr_fg_conflict")
        panel_names = {name.casefold() for name in (*sources, "OptiScaler.ini")} | provider_names
        if any(name.casefold() in panel_names for name in mod_sources):
            raise UpscalerError("mod_conflict")
        sources = {**mod_sources, **sources}
        solution = solution_plan.resolve(self.gpu, analysis, recipe, archive_asset.generation, build.engine, choice.get("fg_route"), dependencies_ready=bool(automatic))
        if skyrim_upscaling:
            solution = skyrim.offer_fg(solution)
        fg_plan = _requested_fg(solution, choice, self.gpu, self.arc_mfg)
        wiki_ini = wiki.resolve_settings(base_ini, recipe.wiki_settings) if recipe else {}
        panel = panel_ini(build, recipe, choice, fg_plan, bool(catalog.installed_fg_provider(previous)),
                          skyrim_upscaling=skyrim_upscaling)
        if native_selector:
            panel["Upscalers.VulkanUpscaler"] = native_selector
        picked_archive = chosen[build.archive]
        panel = _int8_for_release(panel, self.latest.version(picked_archive), picked_archive.filename)
        defaults = {**wiki_ini, **edited}
        if helix_backbuffer or hudless_before is not None:
            if live_hudless is None:
                live_hudless = defaults.get(helixsr_fg.HUDLESS, ini.read(base_ini, helixsr_fg.HUDLESS))
            hudless_before = helixsr_fg.backbuffer_override(panel, helix_backbuffer, live_hudless, hudless_before)
        managed = sorted(panel.keys() - _MFG_KEYS)
        for key in _MFG_KEYS & panel.keys():
            if key in defaults:
                base_ini = ini.apply(base_ini, {key: defaults[key]})
        overrides = {**defaults, **panel}
        image_overrides = {k: v for k, v in image_overrides.items() if k in image_settings.MANAGED_SHARPNESS_KEYS and ini.read(base_ini, k) is not None}
        if image_overrides:
            before_image = ini.apply(base_ini, overrides)
            entry["image_settings"] = {"target": str(target / "OptiScaler.ini"),
                                       "original": {k: ini.read(before_image, k) for k in image_overrides},
                                       "applied": dict(image_overrides)}
            overrides.update(image_overrides)
        else:
            entry.pop("image_settings", None)
        if mhw:
            _apply_mhw_overrides(overrides, base_ini)
        components_error = None
        if not unlocker:
            recipe_verbs = skyrim.proton_dependencies(target) if skyrim_upscaling else auto_recipes.verbs(automatic)
            mod_verbs = mod["verbs"] if mod and mod_sources else ()
            windows_verbs = tuple(dict.fromkeys((*recipe_verbs, *mod_verbs)))
            components_error = self._prepare_components(appid, installed, entry, windows_verbs, mandatory=skyrim_upscaling or mhw)
        self._update_job(phase="copy")
        with tempfile.TemporaryDirectory(prefix="recipe-", dir=self.cache.root) as prepared:
            try:
                sources.update(auto_recipes.configured_sources(automatic, target, Path(prepared)))
                if digimon_mode in ("0", "2", "3"):
                    seed = sources["ReShade.ini"]
                    seed.write_text(ini.apply(seed.read_text(encoding="utf-8"), {"DigimonDLSS.Mode": digimon_mode}),
                                    encoding="utf-8")
            except auto_recipes.RecipeError as error:
                raise UpscalerError(error.code) from None
            existing = target / REFRAMEWORK_CONFIG
            reframework = not mhw and recipe and ("reframework-nightly" in recipe.files.values()
                                      or any(n.lower() == "dinput8.dll" for n in recipes._dependency_files(recipe)))
            if reframework and not existing.is_symlink():
                try:
                    current = existing.read_text(encoding="utf-8", errors="replace") if existing.is_file() and existing.stat().st_size < 1024 * 1024 else ""
                except OSError:
                    current = ""
                seed = Path(prepared) / REFRAMEWORK_CONFIG
                seed.write_text(_with_keys(current, {**REFRAMEWORK_CLOSED, **(
                    _reframework_upscaler_keys(choice) if recipe.reframework_upscaler else {})}), encoding="utf-8")
                sources[REFRAMEWORK_CONFIG] = seed
            owned = set(mod_sources)
            if mhw:
                seed = Path(prepared) / "MHW-FSR.ini"
                seed.write_text(mhw_seed or _mhw_settings(sources[_MHW_INI], choice), encoding="utf-8")
                sources[_MHW_INI] = seed
                owned.add(_MHW_INI)
                loader = Path(prepared) / "dinput8.ini"
                loader.write_text("[GlobalSets]\nDontLoadFromDllMain=0\n", encoding="utf-8")
                sources[loader.name] = loader
            for relative, changes in settings.items():
                if skyrim_upscaling and relative == skyrim.SETTINGS:
                    continue
                text = kept_settings.get(relative) or _small_text(target / relative)
                if erss6:
                    repair = mod and (previous.get("mod") or {}).get("id") == mod.get("id")
                    changes = {key: value for key, value in changes.items()
                               if not ((repair or key == "Upscale.Quality") and ini.read(text, key) is not None)}
                seed = Path(prepared) / "mod-settings" / relative
                seed.parent.mkdir(parents=True, exist_ok=True)
                seed.write_text(ini.apply(text, changes), encoding="utf-8")
                sources[relative] = seed
                owned.add(relative)
            if provider_payload:
                _guard_helix_fg_files(target, {})
                directory = Path(prepared) / catalog.HELIXSR_FG_ROUTE
                directory.mkdir()
                for name, content in provider_payload.items():
                    source = directory / name
                    source.write_bytes(content)
                    sources[(helixsr_fg.DIRECTORY / name).as_posix()] = source
            self._guard_auto_repair(appid, auto_repair_buildid, installed.root)
            if correction:
                self._guard_correction_write(appid, correction, installed)
            settings = fg_settings = lighting_settings = None
            try:
                if skyrim_upscaling:
                    declared = recipe.mod_settings.get(skyrim.SETTINGS, {}) if recipe else {}
                    upscaling = {key.removeprefix("Upscaling."): int(value) for key, value in declared.items()
                                 if key.startswith("Upscaling.")}
                    settings = self._apply_skyrim_settings(installed.root, skyrim_overridden, upscaling or None,
                                                           self._record_skyrim)
                    if skyrim_lighting:
                        lighting_settings = self._apply_skyrim_settings(installed.root, lighting_overridden,
                                                                        skyrim.LIGHTING_SETTINGS, self._record_skyrim_lighting,
                                                                        section_name=skyrim.LIGHTING_SECTION)
                    fg_settings = self._set_skyrim_fg(installed, _skyrim_fg_enabled(choice))
                if mod_sources and mod and mod["filename"].lower().endswith(".dll"):
                    name = next(iter(mod_sources))
                    try:
                        if user_mods.dll_target(target, name) != name:
                            raise UpscalerError("dll_conflict", name)
                    except user_mods.ModError:
                        raise UpscalerError("dll_conflict", name) from None
                if unlocker:
                    conflicts = _occupied_proxies(target, False) & {"winmm.dll", proxy}
                    if conflicts:
                        raise UpscalerError("dll_conflict", ", ".join(sorted(conflicts)))
                manifest = self._apply(target, sources, ini.apply(base_ini, overrides),
                                       getattr(automatic, "configuration", {}) if automatic else {}, owned=owned,
                                       protect=bool(recipe and recipe.protect_dlls), preserve_proxies=skyrim_upscaling or unlocker)
            except BaseException:
                if fg_settings:
                    self._restore_skyrim_fg(installed, fg_settings)
                if lighting_settings:
                    skyrim.restore_settings(installed.root, lighting_settings, self._record_skyrim_lighting,
                                            section_name=skyrim.LIGHTING_SECTION)
                if settings:
                    skyrim.restore_settings(installed.root, settings, self._record_skyrim)
                raise

        self._guard_auto_repair(appid, auto_repair_buildid, installed.root)
        if correction:
            self._guard_correction_write(appid, correction, installed)
        now = time.time()
        with self._state_lock:
            entry.get("failed_builds", {}).pop(build.id, None)
        entry["install"] = {
            "build": build.id, "archive": build.archive, "proxy": proxy, "target": str(target), "exe": analysis["exe"],
            "installed_at": now, "options": _clean_options(choice), "solution": solution,
            **({"automatic": automatic_operation} if automatic_operation else {}),
            "native_dlls": sorted({*(recipe.native_dlls if recipe and (not skyrim_upscaling or automatic) else ()),
                                   *user_mods.native_dlls(mod_sources),
                                   *(skyrim.NATIVE_DLLS if skyrim_upscaling else ())}),
            "mod": {"filename": mod.get("filename"), "id": mod.get("id")} if mod and mod_sources else None,
            "launch": launch if skyrim_upscaling else self._launch_swap(recipe.mod_launch_exe) if mod_sources and recipe and recipe.mod_launch_exe else None,
            "anti_cheat_accepted": _anti_cheat_accepted(analysis, choice, build.engine),
            "game_build": installed.build_id,
            "recipe_revision": automatic.revision if automatic else None,
            "recipe_configuration": dict(getattr(automatic, "configuration", {})) if automatic else {},
            "recipe_dependencies": list(automatic.dependencies) if automatic else [],
            "windows_components_error": components_error,
            "components": diagnostics.components([self._component(chosen[asset.id], asset.id in pinned_only) for asset in assets]),
            "fg_plan": fg_plan,
            "mfg_receipt": _mfg_receipt(base_ini, panel),
            **({"helix_hudless_before": hudless_before} if hudless_before is not None else {}),
            "anr": wants_anr,
            **({"fg_provider": fg_provider} if fg_provider else {}),
            "managed": managed,
            "edited": dict(edited),
            "image_overrides": dict(image_overrides),
            "menu_key": recipe.menu_key if recipe else None,
            "reframework_upscaler": bool(recipe and recipe.reframework_upscaler),
            "args": list(recipe.args) if recipe else [],
            "added_args": [],
        }
        fresh = entry["install"]
        if (recipe and recipe.game_config) or (automatic_operation and "game_config" in previous):
            profile = recipe.game_config_profile if recipe else None
            fresh.update(game_config.install(
                games.prefix_user(self.home, installed), recipe.game_config if recipe else (), profile,
                previous, automatic_operation, self._config_journal(appid) if profile else None))
        if settings:
            fresh["skyrim_settings"] = settings
        if lighting_settings:
            fresh["skyrim_lighting"] = lighting_settings
        if fg_settings:
            fresh["skyrim_fg"] = fg_settings
        if correction:
            correction["written_at"] = now
        fresh["added_args"] = [arg for arg in previous.get("added_args", []) if arg in fresh["args"]]
        if "added_overrides" in previous:
            fresh["added_overrides"] = [o for o in previous["added_overrides"] if o in _overrides(fresh)]
        if "added_env" in previous:
            fresh["added_env"] = [k for k in previous["added_env"] if k == fresh.get("env")]
        _wrote_ini(entry["install"])
        entry["history"].append({
            "build": build.id, "proxy": proxy, "at": now, "result": "pending", "exe": analysis["exe"],
            "game_build": installed.build_id, "recipe_revision": automatic.revision if automatic else None,
        })
        entry["history"] = entry["history"][-HISTORY_LIMIT:]
        if installed.launcher:
            try:
                self._launcher_overrides(installed, entry["install"], remove=False)
            except UpscalerError:
                self._remove(target)
                entry["install"] = None
                self._save()
                raise
            self._save()
            return _with_leftovers({"files": len(manifest["files"]), "overrides": [], "args": [],
                                    "launcher": installed.launcher[0]}, left)
        self._save()
        return _with_leftovers({"files": len(manifest["files"]), "overrides": _overrides(entry["install"]),
                                "args": entry["install"]["args"], **_launch_result(entry["install"])}, left)

    def _check_signatures(self, build: catalog.Build, assets: list[catalog.Asset], paths: dict[str, Path],
                          chosen: dict[str, catalog.Asset]) -> None:
        """Measures the Authenticode signature of each downloaded binary and remembers it by sha256; it only
        informs which build is recommended and which unsigned helpers are left out, never what may be installed."""
        changed = False
        for asset in assets:
            path = paths.get(asset.id)
            if path is None:
                continue
            if path.is_dir():
                if asset.id != build.archive:
                    continue
                path = path / "OptiScaler.dll"
            is_pe, signed = pe_sign.inspect(path)
            if not is_pe:
                continue
            sha = chosen[asset.id].sha256
            key = catalog.signature_key(sha, asset.id)
            with self._state_lock:
                if self.state.setdefault("signatures", {}).get(key) != {"id": asset.id, "signed": signed}:
                    self.state["signatures"].pop(key, None)
                    self.state["signatures"][key] = {"id": asset.id, "signed": signed}
                    for stale in list(self.state["signatures"])[:-64]:
                        del self.state["signatures"][stale]
                    changed = True
            catalog.record_signature(asset.id, sha, signed)
        if changed:
            self._save()

    def _signed_package(self, package: dict[str, Path], target: Path) -> dict[str, Path]:
        """The release's own files for a game whose protection closes on unsigned code: what the game already ships
        stays untouched and unsigned helpers nothing needs are left out."""
        kept: dict[str, Path] = {}
        for name, path in package.items():
            if _exists_nocase(target, name):
                continue
            is_pe, signed = pe_sign.inspect(path)
            if is_pe and not signed:
                if Path(name).name.casefold() in _UNSIGNED_HELPERS or Path(name).name.casefold().startswith("fakenvapi."):
                    continue
            kept[name] = path
        return kept

    def session_outcome(self, record: dict) -> None:
        """A launch that ended within the short window, with the game itself seen running and no relaunch right after,
        marks that build for the game; a normal launch with the same build clears it."""
        if not isinstance(record, dict):
            return
        attached = (record.get("start") == "attached" and record.get("ended_by") in ("context_change", "game_stopped")
                    and _game_ran(record) and _correction_session(record))
        if not attached and (record.get("start") != "launch" or record.get("ended_by") != "game_stopped"
                             or record.get("outcome") not in ("short", "normal")):
            return
        key = str(record.get("appid"))
        appid = self._live_appid(key, require_unique=True)
        if key.startswith("ns:") and (appid == key or (_correction_session(record) or {}).get("appid", appid) != appid):
            return
        record = {**record, "appid": appid}
        if attached:
            with self._image_lock:
                # A context switch can precede the end of the actual game process.
                if not self._finish_attached_correction(appid, record):
                    self._deferred_corrections[appid] = record
            return
        self.session_started(appid, runtime=False)
        if record["outcome"] == "short":
            if not _game_ran(record) and not _correction_session(record):
                return
            if self.mark_delay > 0:
                timer = threading.Timer(self.mark_delay, self._fire_mark, (appid, record))
                timer.daemon = True
                with self._state_lock:
                    self._pending_marks[appid] = timer
                timer.start()
                return
        with self._image_lock:
            self._mark_outcome(record)

    def _finish_attached_correction(self, appid: str, record: dict) -> bool:
        entry = self.state["games"].get(appid)
        if not entry or not isinstance(entry.get("install"), dict):
            return True
        installed = self._find(appid)
        if installed is None:
            return True
        if games.running_under(installed.root, self.proc):
            return False
        self._consider_auto_correction(appid, entry, record)
        return True

    def _settle_deferred_corrections(self) -> None:
        if not self._deferred_corrections or not self._image_lock.acquire(blocking=False):
            return
        try:
            for appid, record in tuple(self._deferred_corrections.items()):
                if self._finish_attached_correction(appid, record):
                    self._deferred_corrections.pop(appid, None)
        finally:
            self._image_lock.release()

    def _live_appid(self, key, *, require_unique: bool = False) -> str:
        """Sessions of a non-Steam shortcut arrive under its stable `ns:<name>` key; the installs live under its appid."""
        key = str(key)
        return (games.shortcut_appid(self.home, key, require_unique=require_unique) or key) if key.startswith("ns:") else key

    def session_started(self, appid, *, runtime: bool = True) -> None:
        """A relaunch right after a short session is a restart (RestartAppIfNecessary, a bootstrapper), not a failure."""
        started = time.time()
        self._session_wall.setdefault(str(appid), deque(maxlen=4)).append(started)
        live_appid = self._live_appid(appid, require_unique=runtime)
        if runtime:
            target = None
            if live_appid.isdecimal():
                install = (self.state["games"].get(live_appid) or {}).get("install")
                if isinstance(install, dict) and catalog.installed_fg_provider(install) == catalog.HELIXSR_FG_ROUTE:
                    target = Path(install["target"])
            start = self._helix_fg_logs.begin(target, started)
        with self._state_lock:
            if runtime:
                self._deferred_corrections.pop(live_appid, None)
                self._helix_fg_session = (live_appid, started, start) if live_appid.isdecimal() else None
                self._correction_starts.setdefault(str(appid), deque(maxlen=4)).append(started)
            timer = self._pending_marks.pop(live_appid, None)
        if timer is not None:
            timer.cancel()

    def session_launch_config(self, appid: str) -> None:
        if not appid.isdecimal() or appid not in self.state["games"]:
            return
        try:
            with self._image_lock:
                if (self.job() or {}).get("state") != "running":
                    self._refresh_game_config(appid)
        except Exception as error:  # noqa: BLE001
            if self.logger:
                self.logger.warning("Game config update failed: %s", type(error).__name__)

    def _refresh_game_config(self, appid: str) -> None:
        entry = self.state["games"][appid]
        if appid == eclipse.DBSZ and not self._eclipse_busy:
            game = self._find(appid)
            if game:
                status = self.eclipse.status(game)
                if not status or status["state"] != "changed":
                    self._sparking_settings(game, bool(status and status["state"] == "active"))
        install = entry.get("install") or {}
        removal = (entry.get("last_removal") or {}).get(game_config.PROFILE_RECEIPT) or {}
        pending = removal.get("pending_receipt")
        records = install.get("game_config")
        receipt = install.get(game_config.PROFILE_RECEIPT) or {}
        needs_profile = receipt.get("state") in ("missing", "write_failed")
        # Installs made before the recipe had settings only gain the ones the game would not write itself.
        older = records is None and install.get("recipe_revision") is not None
        if not (pending or isinstance(records, list) or needs_profile or older):
            return
        installed = self._find(appid) if not pending or not pending.get("path") else None
        if pending:
            restored = self._restore_config_profile(appid, installed, {game_config.PROFILE_RECEIPT: pending})
            if not restored or restored.get("pending_receipt"):
                return
            entry["last_removal"][game_config.PROFILE_RECEIPT] = restored
            self._save()
            installed = installed or (self._find(appid) if install else None)
        if not installed or not (recipe := self._recipe(appid, entry.get("identity"), installed)) or not recipe.game_config:
            return
        user = games.prefix_user(self.home, installed)
        if needs_profile and (profile := recipe.game_config_profile):
            install[game_config.PROFILE_RECEIPT] = game_config.apply_profile(user, recipe.game_config, profile)
        elif (isinstance(records, list) or older) and not recipe.game_config_profile:
            entries = [entry for entry in recipe.game_config if entry.persist or not older]
            updated = game_config.refresh(user, records or [], entries)
            if not entries or updated is records:
                return
            install["game_config"] = updated
        else:
            return
        self._save()

    def close_helix_fg_logs(self) -> None:
        self._helix_fg_logs.close()

    def _fire_mark(self, appid: str, record: dict) -> None:
        with self._state_lock:
            if self._pending_marks.get(appid) is not threading.current_thread():
                return
            del self._pending_marks[appid]
        try:
            with self._image_lock:
                self._mark_outcome(record)
        except Exception as error:  # noqa: BLE001
            if self.logger:
                self.logger.warning("Deferred build mark failed: %s", type(error).__name__)

    def _mark_outcome(self, record: dict) -> None:
        appid = str(record.get("appid"))
        injections = record.get("injections") if isinstance(record.get("injections"), dict) else {}
        builds = {str(item.get("build")) for key, item in injections.items()
                  if key in _INJECTED_ENGINES and isinstance(item, dict) and item.get("build")}
        entry = self.state["games"].get(appid)
        if not builds or not isinstance(entry, dict):
            return
        with self._state_lock:
            if record["outcome"] == "normal" or _game_ran(record):
                self._apply_outcome(entry, record, builds)
        self._consider_auto_correction(appid, entry, record)

    def _consider_auto_correction(self, appid: str, entry: dict, record: dict) -> None:
        session = _correction_session(record)
        install = entry.get("install")
        if (not session or not isinstance(install, dict) or session["build"] != install.get("build")
                or session["installed_at"] != install.get("installed_at")):
            return
        previous = entry.get("auto_correction") or {}
        same_receipt = previous.get("source_at") == install.get("installed_at")
        if same_receipt and previous.get("state") in ("applying", "rolling_back", "rollback_pending", "exhausted"):
            return
        testing = same_receipt and previous.get("state") == "testing"
        facts = _correction_log(install, session["started_at"], record.get("seconds"))
        fallback = (logread.fallback(install, facts) or {}).get("reason")
        failed = record.get("outcome") == "short" and record.get("start") == "launch" and _game_ran(record)
        pending = same_receipt and previous.get("state") == "pending"
        if pending and record.get("outcome") == "normal" and not fallback:
            if previous.get("reason") == "short_session" or logread.verdict(facts) == "active":
                with self._state_lock:
                    if entry.get("install") is install and entry.get("auto_correction") is previous:
                        del entry["auto_correction"]
                        self._save()
            return
        if not (failed or fallback or testing):
            return
        context = self._correction_context(appid, entry, install)
        if not context:
            return
        installed, recipe, analysis = context
        if same_receipt and previous.get("steam_buildid") == installed.build_id and previous.get("state") == "pending":
            return
        if testing and previous.get("steam_buildid") == installed.build_id:
            if failed or fallback:
                correction = {**previous, "state": "rollback_pending", "ticket": uuid.uuid4().hex}
            elif (record.get("outcome") == "normal" and previous["reason"] == "short_session") or logread.verdict(facts) == "active":
                correction = {**previous, "state": "applied"}
            else:
                return
        else:
            build = catalog.BUILDS.get(install["build"])
            if build is None or not build.available:
                return
            options = install.get("options") or {}
            route = options.get("fg_route")
            wants_xefg_v10 = False
            if self.gpu == "intel" and options.get("fg") == "on":
                nightly_fg = solution_plan.resolve(self.gpu, analysis, recipe, 10, build.engine, route)
                plan = solution_plan.requested_fg(nightly_fg, options)
                multiplier = options.get("fg_multiplier")
                arc_mfg = self.arc_mfg and type(multiplier) is int and multiplier in (2, 3, 4)
                wants_xefg_v10 = bool(plan and (plan.get("input") == "xefg" or (plan.get("output") == "xefg" and arc_mfg)))
            releases = {}
            for release in catalog.OPTISCALER_RELEASES:
                if release == "stable" and wants_xefg_v10:
                    continue
                try:
                    candidate = catalog.for_install(build, analysis["inputs"], self.gpu, recipe, optiscaler_release=release)
                    generation = catalog.ASSETS[candidate.archive].generation
                    if release == "recommended" and wants_xefg_v10 and generation < 10:
                        candidate = catalog.for_install(build, analysis["inputs"], self.gpu, recipe, optiscaler_release="nightly")
                        generation = catalog.ASSETS[candidate.archive].generation
                    solution = solution_plan.resolve(self.gpu, analysis, recipe, generation, build.engine, route)
                    _requested_fg(solution, options, self.gpu, self.arc_mfg)
                    releases[release] = candidate
                except (catalog.CatalogError, UpscalerError):
                    continue
            effective = releases.get(options.get("optiscaler_release") or "recommended")
            effective_api = solution_plan.resolve(self.gpu, analysis, recipe, _generation(install), build.engine)["effective_api"]
            native = effective and catalog.native_vulkan_selector(effective, effective_api, self.gpu, False)
            attempted = (entry.get("auto_correction_attempts") or {}).get(install["build"], ())
            correction = auto_correction_decision(engine=build.engine, protected=False, addon=None, generation=_generation(install),
                                                  options=options, failed=failed, fallback=fallback, vulkan_native_available=bool(native),
                                                  attempted=attempted, allowed_releases=releases)
            if correction is None:
                return
            correction.update(ticket=uuid.uuid4().hex, build=install["build"], source_at=install["installed_at"],
                              steam_buildid=installed.build_id, shortcut=installed.shortcut)
        with self._state_lock:
            if (self.state["games"].get(appid) is entry and entry.get("install") is install
                    and entry.get("auto_correction") is (previous or None)):
                entry["auto_correction"] = correction
                self._save()
                if correction["state"] == "applied":
                    self.correction_trials.clear(appid)

    def _apply_outcome(self, entry: dict, record: dict, builds: set[str]) -> None:
        marks = entry.setdefault("failed_builds", {})
        install = entry.get("install") if isinstance(entry.get("install"), dict) else {}
        if record["outcome"] == "normal":
            if not builds & set(marks):
                if not marks:
                    entry.pop("failed_builds", None)
                return
            for build_id in builds:
                marks.pop(build_id, None)
        else:
            components = {item.get("id"): item for item in install.get("components", []) if isinstance(item, dict)}
            archive = components.get(install.get("archive")) or {}
            for build_id in builds:
                known = catalog.BUILDS.get(build_id)
                version = catalog.configured_version(install) if build_id == install.get("build") else known.version if known else None
                marks[build_id] = {
                    "version": archive.get("version") or version, "archive": install.get("archive"),
                    "sha256": archive.get("sha256"), "seconds": record.get("seconds"), "at": time.time()}
        if not marks:
            entry.pop("failed_builds", None)
        self._save()

    def _launch_swap(self, swap: tuple[str, str]) -> dict:
        """Panel's launcher that starts the game's exe instead of its anti-cheat launcher, as the mod's author does."""
        script = Path(self.home) / ".local/share/panel-de-control/bin/pdc-launch-exe"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(LAUNCH_SWAP_SCRIPT, encoding="utf-8")
        script.chmod(0o755)
        ownership.own_like(Path(self.home), [script.parent.parent.parent, script.parent.parent, script.parent, script])
        return {"env": {"PDC_LAUNCH_EXE": f"{swap[0]}:{swap[1]}"}, "wrappers": [str(script)]}

    def _fetch_assets(self, assets: list[catalog.Asset], pinned_only=frozenset()) -> tuple[dict[str, Path], dict[str, catalog.Asset]]:
        """Each asset at its newest verified release, falling back to the catalog's own when that one fails."""
        unique = list({asset.id: asset for asset in assets}.values())
        self._fallbacks.update({asset.id: "layout" for asset in unique
                                if asset.id in pinned_only and asset.id != catalog.HELIXSR_ARCHIVE and self.latest.tracked(asset)})
        if any(self.latest.tracked(asset) and asset.id not in pinned_only for asset in unique):
            self._update_job(phase="resolve", total=0, done=0)
        chosen = {asset.id: asset if asset.id in pinned_only else self.latest.resolve(asset) for asset in unique}
        missing = [asset for asset in chosen.values() if not self.cache.ready(asset)]
        total = sum(asset.size for asset in missing)
        if missing:
            self._update_job(phase="download", total=total, done=0)
        paths: dict[str, Path] = {}
        offset = 0
        for pinned in unique:
            asset = chosen[pinned.id]
            base = offset
            progress = (lambda received, base=base: self._update_job(done=base + received)) if asset in missing else (lambda _done: None)
            try:
                paths[pinned.id] = self.cache.ensure(asset, progress, self._cancel.is_set)
            except AssetError as error:
                if asset == pinned or error.code in ("cancelled", "no_space"):
                    raise
                if self.logger:
                    self.logger.warning(f"Newest {pinned.id} failed ({error.code}); using the catalog's release")
                self._fallbacks[pinned.id] = error.code
                chosen[pinned.id] = pinned
                paths[pinned.id] = self.cache.ensure(pinned, progress, self._cancel.is_set)
            if asset in missing:
                offset += asset.size
                self._update_job(done=offset)
        return paths, chosen

    def _repair_recipe_files(self, missing: dict[str, set[str]], chosen: dict[str, catalog.Asset], automatic) -> set[str]:
        """Restore recipe files lost from the cache; returns the assets whose newest release no longer ships them."""
        pinned = {asset.id: asset.sha256 for asset in auto_recipes.assets(automatic)}
        outdated = set()
        for asset_id, members in missing.items():
            asset, result = chosen[asset_id], "repaired"
            try:
                self.cache.repair_missing_members(asset, members, self._cancel.is_set)
            except AssetError as error:
                result = error.code
                if asset.sha256 == pinned[asset_id] or error.code in ("cancelled", "no_space", "unsafe_archive"):
                    raise
                outdated.add(asset_id)
            finally:
                if self.logger:
                    self.logger.warning(
                        "Upscaler recipe files asset=%s release=%s missing=%s first=%s result=%s next=%s", asset_id,
                        self.latest.version(asset) or "catalog", len(members), min(members), result,
                        "catalog_release" if asset_id in outdated else "none")
        return outdated

    def _component(self, asset: catalog.Asset, pinned_only: bool = False) -> dict:
        """Which release went in for a tracked tool: the newest (with its tag) or the catalog's, and why."""
        item = {"id": asset.id, "sha256": asset.sha256}
        if self.latest.tracked(asset):
            if pinned_only and asset.id == catalog.HELIXSR_ARCHIVE:
                version = re.fullmatch(r"HelixSR-(\d+\.\d+\.\d+)\.zip", asset.filename)
                return {**item, "source": "pinned", **({"version": version[1]} if version else {})}
            version = None if pinned_only else self.latest.version(asset)
            item.update({"source": "latest", "version": version} if version else
                        {"source": "pinned", "fallback": self._fallbacks.get(asset.id, "unresolved")})
        return item

    def _install_dll(self, appid: str, build: catalog.Build, choice: dict) -> dict:
        installed, analysis, _target = self._guard(appid, bool(choice.get("confirm_anti_cheat")), build.engine)
        name = "amd_fidelityfx_upscaler_dx12.dll"
        loader = "amd_fidelityfx_loader_dx12.dll"
        framegen = "amd_fidelityfx_framegeneration_dx12.dll"
        legacy = "amd_fidelityfx_dx12.dll"
        if name not in build.replace or set(build.replace) - {name, loader, framegen}:
            raise UpscalerError("dll_unsupported")
        targets = analysis.get("dll_targets", [])
        has_legacy = any(Path(path).name.lower() == legacy for path in targets)
        if set(build.legacy_replace) - {loader, framegen}:
            raise UpscalerError("dll_unsupported")
        entry = self._game_state(appid)
        replacements = dict(build.replace)
        if has_legacy or isinstance(entry.get("install"), dict):
            replacements.update(build.legacy_replace)
        assets = {}
        for destination, asset_id in replacements.items():
            asset = catalog.ASSETS.get(asset_id)
            if asset is None or Path(asset.member or asset.filename).name.lower() != destination or asset.archive:
                raise UpscalerError("dll_unsupported")
            assets[destination] = asset
        if not targets:
            raise UpscalerError("dll_no_target")
        if any(Path(path).name.lower() == legacy for path in targets) and not {loader, framegen} <= assets.keys():
            raise UpscalerError("dll_unsupported")
        provider_dirs = {Path(path).parent for path in targets if Path(path).name.lower() in {name, legacy}}
        if loader not in build.replace and any(Path(path).name.lower() == loader and Path(path).parent not in provider_dirs for path in targets):
            raise UpscalerError("dll_unsupported")
        root = installed.root
        for relative in targets:
            path = root / relative
            siblings = {p.name.lower(): p for p in path.parent.iterdir()}
            checked = [path, siblings.get(name, path.parent / name)]
            if path.name.lower() == legacy:
                checked.append(siblings.get(framegen, path.parent / framegen))
            if any(p.is_symlink() or not p.resolve().is_relative_to(root.resolve()) for p in checked):
                raise UpscalerError("unsafe_folder")
        fetched, _chosen = self._fetch_assets(list(assets.values()))
        downloaded = {destination: fetched[asset.id] for destination, asset in assets.items()}
        if analysis["foreign"] and not isinstance(entry.get("install"), dict):
            analysis = self._take_over(appid, installed, analysis)
        left = self._replace(appid, entry, installed, choice.get("auto_repair_buildid"))
        root = installed.root
        self._recover_orphan(root)
        if (root / games.MANIFEST_DIR).exists():
            raise UpscalerError("dll_conflict")
        if left is not None:
            recipe = self._recipe(appid, self._identity(installed, entry), installed)
            analysis = _dll_route(games.analyze(root, entry.get("exe"), analysis["exe"]), recipe)
            targets = analysis.get("dll_targets", [])
        if not targets:
            raise UpscalerError("dll_no_target")
        provider_dirs = {Path(path).parent for path in targets if Path(path).name.lower() in {name, legacy}}
        if loader not in build.replace and any(Path(path).name.lower() == loader and Path(path).parent not in provider_dirs for path in targets):
            raise UpscalerError("dll_unsupported")
        targets = [path for path in targets if Path(path).name.lower() != loader or loader in build.replace]
        sources = {}
        for relative in targets:
            path = root / relative
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                raise UpscalerError("dll_no_target")
            lower = path.name.lower()
            if lower == legacy:
                if not {loader, framegen} <= downloaded.keys():
                    raise UpscalerError("dll_unsupported")
                sources[relative] = downloaded[loader]
            elif lower in downloaded:
                sources[relative] = downloaded[lower]
            else:
                raise UpscalerError("dll_unsupported")
            siblings = {p.name.lower(): p for p in path.parent.iterdir()}
            provider = siblings.get(name, path.parent / name)
            sources[provider.relative_to(root).as_posix()] = downloaded[name]
            if lower == legacy and framegen not in siblings:
                sources[(path.parent / framegen).relative_to(root).as_posix()] = downloaded[framegen]
        for relative in sources:
            path = root / relative
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise UpscalerError("unsafe_folder")
        self._update_job(phase="copy")
        repair_buildid = choice.get("auto_repair_buildid")
        self._guard_auto_repair(appid, repair_buildid, installed.root)
        self._apply(root, sources, None)
        self._guard_auto_repair(appid, repair_buildid, installed.root)
        now = time.time()
        entry["install"] = {
            "build": build.id, "engine": "dll", "way": "fsr", "proxy": None,
            "target": str(root), "exe": analysis["exe"], "dll_targets": targets, "game_build": installed.build_id,
            "installed_at": now, "options": _clean_options({"fg": "off"}),
            **({"automatic": _auto_operation(choice)} if repair_buildid is not None else {}),
            "native_dlls": [], "fg_plan": None, "args": [], "added_args": [],
            "anti_cheat_accepted": _anti_cheat_accepted(analysis, choice, build.engine),
        }
        entry["history"].append({"build": build.id, "proxy": None, "at": now, "result": "not_run", "exe": analysis["exe"]})
        entry["history"] = entry["history"][-HISTORY_LIMIT:]
        self._save()
        return _with_leftovers({"files": len(sources), "overrides": [], "args": []}, left)

    def _install_helix(self, appid: str, build: catalog.Build, choice: dict) -> dict:
        installed, analysis, target = self._guard(appid, bool(choice.get("confirm_anti_cheat")), build.engine)
        entry = self._game_state(appid)
        if build.way == "fsr" and "fsr31" not in analysis["inputs"]:
            raise UpscalerError("helixsr_no_fsr")
        pinned = catalog.ASSETS[build.archive]
        newest = self.latest.resolve(pinned) if self.helix.ready() else None
        if not self.helix.ready() or (newest and (self.helix.digest() or pinned.sha256) != newest.sha256):
            paths, chosen = self._fetch_assets([pinned])
            self._update_job(phase="unpack")
            try:
                self._helix("unpack", paths[pinned.id], chosen[pinned.id].sha256)
            except UpscalerError:
                if chosen[pinned.id] == pinned:
                    raise
                paths, chosen = self._fetch_assets([pinned], {pinned.id})
                self._helix("unpack", paths[pinned.id], pinned.sha256)
            shutil.rmtree(paths[pinned.id].parent, ignore_errors=True)
        left = self._replace(appid, entry, installed, choice.get("auto_repair_buildid"))
        if left is not None:
            analysis = games.analyze(installed.root, entry.get("exe"), analysis["exe"])
        if analysis["foreign"]:
            analysis = self._take_over(appid, installed, analysis)

        self._update_job(phase="copy")
        try:
            game = self._helix("install", installed.root)
        except UpscalerError:
            self._undo_helix(installed.root, target)
            raise
        exe_folder = Path(game.get("exe_folder") or target)
        options = _clean_options({**choice, "fg": "off"})
        log = Path(game["log_path"]) if game.get("log_path") else exe_folder / "helixsr.log"
        meta = target / games.MANIFEST_DIR
        meta.mkdir(exist_ok=True)
        release = self.helix.release.name
        atomic_json_save(str(meta / HELIX_MARKER), {"way": build.way, "release": release})
        ownership.own_like(target, [meta])

        now = time.time()
        entry["install"] = {
            "build": build.id, "engine": "helixsr", "way": build.way, "helix_release": release,
            "proxy": None,
            "target": str(target), "exe": analysis["exe"], "exe_folder": str(exe_folder), "log": str(log),
            "helix_file": str(log.parent / HELIX_INSTALL_FILE),
            "installed_at": now, "options": options, "native_dlls": [], "fg_plan": None,
            "args": [], "added_args": [],
            "anti_cheat_accepted": _anti_cheat_accepted(analysis, choice, build.engine),
        }
        entry["history"].append({"build": build.id, "proxy": entry["install"]["proxy"], "at": now,
                                 "result": "pending", "exe": analysis["exe"]})
        entry["history"] = entry["history"][-HISTORY_LIMIT:]
        if installed.launcher and _overrides(entry["install"]):
            try:
                self._launcher_overrides(installed, entry["install"], remove=False)
            except UpscalerError:
                self._drop(entry["install"], installed.root)
                entry["install"] = None
                self._save()
                raise
            self._save()
            return _with_leftovers({"files": 0, "overrides": [], "args": [], "launcher": installed.launcher[0]}, left)
        self._save()
        return _with_leftovers({"files": 0, "overrides": _overrides(entry["install"]), "args": []}, left)

    def _install_proton(self, appid: str, build: catalog.Build, choice: dict) -> dict:
        """Proton swaps the game's FSR 3.1 for FSR 4 at launch: nothing is written into the game."""
        env = str(choice.get("env") or "")
        if env not in PROTON_FSR4_ENVS:
            raise UpscalerError("proton_env")
        installed, analysis, target = self._guard(appid, bool(choice.get("confirm_anti_cheat")), build.engine)
        if "fsr31" not in analysis["inputs"]:
            raise UpscalerError("proton_no_fsr")
        if analysis["foreign"]:
            analysis = self._take_over(appid, installed, analysis)
        entry = self._game_state(appid)
        left = self._replace(appid, entry, installed, choice.get("auto_repair_buildid"))
        now = time.time()
        entry["install"] = {
            "build": build.id, "engine": "proton", "env": env, "proxy": None, "target": str(target),
            "exe": analysis["exe"], "installed_at": now, "options": _clean_options({**choice, "fg": "off"}),
            "native_dlls": [], "fg_plan": None, "args": [], "added_args": [],
            "anti_cheat_accepted": _anti_cheat_accepted(analysis, choice, build.engine),
        }
        entry["history"].append({"build": build.id, "proxy": None, "at": now, "result": "pending", "exe": analysis["exe"]})
        entry["history"] = entry["history"][-HISTORY_LIMIT:]
        self._save()
        return _with_leftovers({"files": 0, "overrides": [], "args": [], "env": {env: "1"}}, left)

    def _replace(self, appid: str, entry: dict, installed: games.Installed, auto_repair_buildid: str | None = None) -> dict | None:
        """Take the game's current install out; what it left in the launch options comes back to undo."""
        self._guard_auto_repair(appid, auto_repair_buildid, installed.root)
        old = entry.get("install")
        if not isinstance(old, dict):
            return None
        entry["previous"] = diagnostics.snapshot(old, excerpt=True)
        self._forget_mark(entry, old)
        pending = self.scaler_transitions.pending(appid)
        if _is_helix(old) and pending and pending.get("ge_transition"):
            root = installed.root.resolve()
            old_target = Path(old["target"])
            target = _relocated(old_target, old_target, root)
            record = _relocated(Path(old["helix_file"]), old_target, root)
            log = _relocated(Path(old["log"]), old_target, root)
            if (not record.is_relative_to(root) or not record.is_file() or record.is_symlink()
                    or record.parent.resolve() != record.parent):
                raise UpscalerError("transition_conflict")
            swaps = helixsr.recorded_swaps(record.parent)
            if not swaps:
                raise UpscalerError("transition_conflict")
            paths = [record, record.with_name("helixsr.ini"), log, log.with_name(helixsr.HLX_FSR_LOG)]
            paths.extend(path for pair in swaps for path in pair)
            try:
                with self.scaler_transitions.mutation(target, paths):
                    self._drop(old, root)
            except scaler_transition.TransitionError as error:
                raise UpscalerError(str(error)) from None
            except ValueError:
                raise UpscalerError("transition_conflict") from None
        else:
            self._drop(old, installed.root, preserve_game_config=bool(pending and pending.get("automatic")),
                       preserve_skyrim=skyrim.applies_to(installed))
            if not (pending and pending.get("automatic")):
                restored = self._restore_config_profile(appid, installed, old)
                if restored and restored.get("pending_receipt"):
                    entry["last_removal"] = {**(entry.get("last_removal") or {}), game_config.PROFILE_RECEIPT: restored}
        if old.get("launcher"):
            try:
                self._launcher_overrides(installed, old, remove=True)
            except UpscalerError:
                pass
        entry["install"] = None
        self._save()
        left = {"overrides": [] if old.get("launcher") else _owned_overrides(old),
                "args": list(old.get("added_args", [])), "env": _owned_env(old)}
        # If the new install fails after this point, the error still tells the page what to take out.
        self._update_job(leftover={"removed_overrides": left["overrides"], "removed_args": left["args"], "env": left["env"]})
        return left

    def _recover_orphan(self, target: Path, *, preserve_proxies: bool = False) -> None:
        """Clear what no install claims: an interrupted install, or a removal that kept files the game replaced."""
        meta = target / games.MANIFEST_DIR
        if meta.is_symlink() or not meta.is_dir() or (meta / HELIX_MARKER).exists():
            return
        for entry in self.state.get("games", {}).values():
            install = entry.get("install")
            if isinstance(install, dict) and Path(str(install.get("target", ""))) == target:
                return
        if (meta / "manifest.json").is_file():
            if preserve_proxies:
                self._remove(target, preserve_proxies=True)
            else:
                self._remove(target)
            try:
                failed = json.loads((meta / "manifest.json").read_text()).get("failed")
            except (OSError, ValueError, AttributeError):
                failed = None
            if failed:
                raise UpscalerError("dll_conflict")
            saved_files = []
        else:
            backup = meta / "backup"
            saved_files = [saved for saved in sorted(backup.rglob("*"), reverse=True)
                           if saved.is_file() and not saved.is_symlink()] if backup.is_dir() and not backup.is_symlink() else []
        try:
            # Journaled like every other write: a later rollback must not take this cleanup for someone else's change.
            with self.scaler_transitions.mutation(target, [saved.relative_to(backup) for saved in saved_files]):
                for saved in saved_files:
                    destination = target / saved.relative_to(backup)
                    if not destination.is_symlink() and destination.resolve().is_relative_to(target.resolve()):
                        try:
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            os.replace(saved, destination)
                        except OSError:
                            raise UpscalerError("dll_conflict") from None
                shutil.rmtree(meta, ignore_errors=True)
        except scaler_transition.TransitionError as error:
            raise UpscalerError(str(error)) from None
        if self.logger:
            self.logger.info("Upscaler leftovers from an interrupted or kept install were cleared")

    def _helix(self, method: str, *args):
        try:
            return getattr(self.helix, method)(*args)
        except helixsr.HelixError as error:
            raise UpscalerError(error.code, error.detail) from None

    @staticmethod
    def _apply_skyrim_settings(root: Path, skipped, settings, journal, *, section_name="Upscaling") -> dict:
        try:
            if receipt := skyrim.apply_settings(root, journal, skipped, settings, section_name=section_name):
                return receipt
        except OSError:
            pass
        raise UpscalerError("recipe_files_invalid", "SettingsUser.json")

    def _restore_config_profile(self, appid: str, installed: games.Installed | None, install: dict) -> dict | None:
        if install.get("engine", "optiscaler") != "optiscaler":
            return None
        receipt = install.get(game_config.PROFILE_RECEIPT)
        try:
            has_path = isinstance(receipt, dict) and receipt.get("path")
            recipe = recipes.recipe_for(appid, game_build=installed.build_id) if installed and not has_path else None
            profile = recipe.game_config_profile if recipe else None
            if not receipt and not (profile and self._config_target(recipe, installed).game_config_profile):
                return None
            user = games.prefix_user(self.home, installed) if profile else None
            result = game_config.restore_profile(user, recipe.game_config if profile else (), profile,
                                                 receipt, self._config_journal(appid))
        except Exception:  # noqa: BLE001 — retain the receipt if the file could not be restored
            result = {"state": "write_failed"}
        if result["state"] in ("missing", "write_failed") and isinstance(receipt, dict) and receipt.get("state") == "set":
            result["pending_receipt"] = receipt
        return result

    def _config_journal(self, appid):
        return partial(self._record_game_settings, appid, game_config.PROFILE_RECEIPT)

    def _record_skyrim(self, before: dict, after: dict, field="skyrim_settings"):
        return self._record_game_settings(skyrim.APPID, field, before, after)

    def _record_game_settings(self, appid: str, field: str, before: dict, after: dict):
        checkpoint = self.scaler_transitions.pending(appid)
        if not checkpoint:
            return None
        previous = copy.deepcopy(checkpoint.get(field))
        record = checkpoint.setdefault(field, {"before": {**before, "values": {}}, "after": {}})
        for key, value in before["values"].items():
            record["before"]["values"].setdefault(key, value)
        record["after"].update(after)
        self.scaler_transitions._save(checkpoint)

        def undo():
            if previous is None:
                checkpoint.pop(field)
            else:
                checkpoint[field] = previous
            self.scaler_transitions._save(checkpoint)
        return undo

    def _set_skyrim_fg(self, installed: games.Installed, enabled: bool, previous=None) -> dict:
        try:
            return skyrim.set_fg(installed.root, games.prefix_user(self.home, installed), enabled, previous,
                                 self._record_skyrim, self._record_skyrim_display)
        except (OSError, UnicodeError, RuntimeError):
            raise UpscalerError("recipe_files_invalid", "SkyrimPrefs.ini") from None

    def _record_skyrim_lighting(self, before: dict, after: dict):
        return self._record_skyrim(before, after, "skyrim_lighting")

    def _record_skyrim_display(self, before: dict, after: dict):
        return self._record_skyrim(before, after, "skyrim_display")

    def _restore_skyrim_fg(self, installed: games.Installed, receipt: dict) -> None:
        skyrim.restore_fg(installed.root, games.prefix_user(self.home, installed), receipt,
                          self._record_skyrim, self._record_skyrim_display)

    def _rollback_skyrim(self, installed: games.Installed, checkpoint: dict) -> None:
        if record := checkpoint.get("skyrim_lighting"):
            skyrim.restore_settings(installed.root, record["before"], expected=record["after"],
                                    section_name=skyrim.LIGHTING_SECTION)
        if record := checkpoint.get("skyrim_settings"):
            skyrim.restore_settings(installed.root, record["before"], expected=record["after"])
        if (record := checkpoint.get("skyrim_display")) and (user := games.prefix_user(self.home, installed)):
            skyrim.rollback_display(user, record)

    def _drop(self, install: dict, root: Path, final: bool = False, *, preserve_game_config: bool = False,
              preserve_skyrim: bool = False, keep_foreign_ini: bool = False) -> list[str]:
        """Take an install out of the game, whichever engine put it there."""
        if not _is_helix(install) and install.get("engine") != "proton":
            target = Path(install["target"])
            if preserve_skyrim:
                fg = install.get("skyrim_fg")
                lighting = install.get("skyrim_lighting")
                settings = install.get("skyrim_settings")
                skyrim_install = self._find(skyrim.APPID) if fg else None
                user = games.prefix_user(self.home, skyrim_install) if skyrim_install else None
                try:
                    with skyrim.restoration_journals(root, user, self._record_skyrim,
                                                      self._record_skyrim_lighting, self._record_skyrim_display) as journals:
                        record_settings, record_lighting, record_display = journals
                        if fg:
                            try:
                                skyrim.restore_display(user, fg, record_display)
                            except (OSError, UnicodeError, RuntimeError):
                                raise UpscalerError("recipe_files_invalid", "SkyrimPrefs.ini") from None
                            skyrim.restore_settings(root, fg["settings"], record_settings)
                        if lighting:
                            skyrim.restore_settings(root, lighting, record_lighting, section_name=skyrim.LIGHTING_SECTION)
                        if settings:
                            skyrim.restore_settings(root, settings, record_settings)
                        kept = self._remove(target, final, preserve_proxies=True, keep_foreign_ini=keep_foreign_ini)
                except OSError:
                    raise UpscalerError("recipe_files_invalid", "SettingsUser.json") from None
            else:
                kept = self._remove(target, final, keep_foreign_ini=keep_foreign_ini)
            if not preserve_game_config:
                game_config.restore(install.get("game_config"))
            return kept
        game_config.restore(install.get("game_config"))
        (getattr(self, "state", None) or {}).get("carry", {}).pop(str(install.get("target", "")), None)
        if install.get("engine") == "proton":
            return []
        old_target = Path(install.get("target", ""))
        record = _relocated(Path(install.get("helix_file", "")), old_target, root)
        if not record.is_file():
            # No record: the bridge still decides; "not installed" means nothing of HelixSR is left.
            if self.helix.ready():
                try:
                    self._helix("remove", root)
                except UpscalerError as error:
                    if not helixsr.not_installed(error.detail):
                        raise
            self._log_helix_gone("record_missing")
        elif self.helix.ready():
            try:
                self._helix("remove", root)
            except UpscalerError as error:
                if not helixsr.not_installed(error.detail):
                    raise
                self._restore_helix_by_hand(record.parent, "bridge_not_installed")
        else:
            self._restore_helix_by_hand(record.parent, "release_missing")
        log = _relocated(Path(install.get("log", "")), old_target, root)
        for generated in (log, log.with_name(helixsr.HLX_FSR_LOG)):
            if generated.name and generated.is_file():
                generated.unlink()
        shutil.rmtree(_relocated(old_target / games.MANIFEST_DIR, old_target, root), ignore_errors=True)
        return []

    def _undo_helix(self, root: Path, folder: Path) -> None:
        """A failed install may have swapped DLLs before it failed: the bridge takes them out, else the recorded swaps are undone by hand."""
        try:
            self._helix("remove", root)
            return
        except UpscalerError:
            pass
        try:
            self._restore_helix_by_hand(folder, "install_failed")
        except UpscalerError:
            pass
        except OSError as error:
            if self.logger:
                self.logger.warning(f"HelixSR undo after a failed install: {type(error).__name__}")

    def _restore_helix_by_hand(self, folder: Path, reason: str) -> None:
        if not helixsr.restore_by_hand(folder):
            if self.logger:
                self.logger.warning(f"HelixSR removal by hand left a HelixSR DLL with no backup ({reason})")
            raise UpscalerError("helixsr_failed", "HelixSR's DLL has no backup of the game's file")
        self._log_helix_gone(reason)

    def _log_helix_gone(self, reason: str) -> None:
        if self.logger:
            self.logger.info(f"HelixSR taken out without its bridge ({reason}); Panel's record of it cleared")

    def _apply(self, target: Path, sources: dict[str, Path], ini_text: str | None, configuration=None, owned=(),
               protect: bool = False, *, preserve_proxies: bool = False) -> dict:
        names = [*sources, *(["OptiScaler.ini", *_generated(sources)] if ini_text is not None else [])]
        try:
            with self.scaler_transitions.mutation(target, names, sources=sources, ini_text=ini_text) as automatic:
                return self._apply_files(target, sources, ini_text, configuration, owned, protect, automatic=automatic,
                                         preserve_proxies=preserve_proxies)
        except scaler_transition.TransitionError as error:
            raise UpscalerError(str(error)) from None

    def _apply_files(self, target: Path, sources: dict[str, Path], ini_text: str | None, configuration=None, owned=(),
                     protect: bool = False, *, automatic: bool = False, preserve_proxies: bool = False) -> dict:
        meta = target / games.MANIFEST_DIR
        if meta.is_symlink():
            raise UpscalerError("unsafe_folder")
        backup = meta / "backup"
        meta.mkdir(exist_ok=True)
        # A mod's own files go on uninstall even if the mod rewrote them while running (its ini, its logs).
        manifest: dict = {"files": {}, "backups": [], "dirs": [], "configuration": configuration or {}, "owned": sorted(owned),
                          "incomplete": True}
        carry = (getattr(self, "state", None) or {}).get("carry", {}).get(str(target))
        if isinstance(carry, dict):
            hashes = carry.get("hashes") if isinstance(carry.get("hashes"), dict) else {}
            manifest["carried"] = [name for name in carry.get("files", [])
                                   if name == "ReShade.ini" and (target / name).is_file() and hashes.get(name) == sha256(target / name)]
            manifest["dirs"] = [name for name in _valid_dirs(target, carry.get("dirs", [])) if (target / name).is_dir()]
            if isinstance(carry.get("preexisting"), list):
                manifest["preexisting"] = carry["preexisting"]
            if not manifest["carried"]:
                manifest.pop("carried")
        if ini_text is None:
            manifest["engine"] = "dll"
        elif any(_is_reshade(relative) for relative in sources) and "preexisting" not in manifest:
            manifest["preexisting"] = [name for name in _RESHADE_RUNTIME if (target / name).exists()]
        journal = str(meta / "manifest.json")
        # Every move is journaled before it happens, so a service killed mid-copy leaves a manifest that restores
        # the game's originals instead of mistaking Panel's own files for them on the next attempt.
        staged = meta / ".pdc-write"
        try:
            for relative, source in sources.items():
                manifest["files"][relative] = None
                self._place(target, relative, manifest, backup, journal)
                if automatic:
                    shutil.copyfile(source, staged)
                    os.replace(staged, target / relative)
                else:
                    shutil.copyfile(source, target / relative)
                manifest["files"][relative] = sha256(target / relative)
            if ini_text is not None:
                manifest["files"]["OptiScaler.ini"] = None
                self._place(target, "OptiScaler.ini", manifest, backup, journal)
                ini_path = target / "OptiScaler.ini"
                if automatic:
                    staged.write_text(ini_text, encoding="utf-8")
                    os.replace(staged, ini_path)
                else:
                    ini_path.write_text(ini_text, encoding="utf-8")
            for generated in _generated(sources) if ini_text is not None else ():
                if (target / generated).exists():
                    self._place(target, generated, manifest, backup, journal)
        except BaseException:
            if automatic:
                staged.unlink(missing_ok=True)
            atomic_json_save(journal, manifest)
            if preserve_proxies:
                self._remove_files(target, configuration, preserve_proxies=True)
            else:
                self._remove_files(target, configuration)
            raise
        manifest.pop("incomplete")
        if protect:
            manifest["read_only"] = True
        atomic_json_save(journal, manifest)
        (getattr(self, "state", None) or {}).get("carry", {}).pop(str(target), None)
        ownership.own_like(target, [*(target / f for f in manifest["files"]), *(target / d for d in manifest["dirs"]), meta])
        if protect:
            _read_only_libraries(target, manifest)
        return manifest

    @staticmethod
    def _place(target: Path, relative: str, manifest: dict, backup: Path, journal: str | None = None) -> None:
        destination = target / relative
        for parent in reversed(Path(relative).parents[:-1]):
            if (target / parent).is_symlink():
                # A linked folder in the game would take a mod's file outside it.
                raise UpscalerError("unsafe_folder")
            if not (target / parent).exists():
                manifest["dirs"].append(parent.as_posix())
                if journal:
                    atomic_json_save(journal, manifest)
                (target / parent).mkdir()
        if relative in manifest.get("carried", []) and (destination.is_file() or destination.is_symlink()):
            # Panel's own file from the install this one replaces: nothing of the user's to save.
            if journal:
                atomic_json_save(journal, manifest)
            destination.unlink()
        elif destination.exists() or destination.is_symlink():
            saved = backup / relative
            if relative not in manifest["backups"]:
                manifest["backups"].append(relative)
            if journal:
                atomic_json_save(journal, manifest)
            saved.parent.mkdir(parents=True, exist_ok=True)
            if saved.exists() or saved.is_symlink():
                # The oldest copy is the game's original; whatever sits in the game now came later.
                destination.unlink()
            else:
                os.replace(destination, saved)
        elif journal:
            atomic_json_save(journal, manifest)

    # ---- options, uninstall, verify -----------------------------------------
    def configure(self, appid: str, choice: dict) -> dict:
        with self._manual_scaler_change(appid, allow_corrupt=True):
            return self._configure(appid, choice)

    def _configure(self, appid: str, choice: dict) -> dict:
        entry = self._game_state(appid)
        install = entry.get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        if install.get("engine") == "dll":
            raise UpscalerError("dll_no_options")
        installed = self._find(appid)
        current = install.get("options") or {}
        mhw = "mhw-fsr" in (install.get("recipe_dependencies") or ())
        if mhw:
            choice = _mhw_choice({**current, **choice})
        skyrim_upscaling = installed is not None and skyrim.applies_to(installed) and install.get("engine", "optiscaler") == "optiscaler"
        skyrim_fg_before = skyrim_upscaling and _skyrim_fg_enabled(current)
        if skyrim_upscaling and (skyrim_fg_before or choice.get("fg_route") == skyrim.FG_ROUTE):
            choice = {**current, **choice}
        if skyrim_upscaling:
            choice = {**choice, "quality": None}
        skyrim_fg_after = skyrim_upscaling and _skyrim_fg_enabled(choice)
        if "vulkan_native" in choice and (choice["vulkan_native"] is True) != bool(current.get("vulkan_native")):
            raise UpscalerError("native_vulkan_reinstall")
        if current.get("vulkan_native"):
            choice = {**choice, "vulkan_native": True}
        unchanged = {**current, "build": install.get("build"), "proxy": install.get("proxy")}
        only_disable = (install.get("engine", "optiscaler") == "optiscaler"
                        and current.get("fg") == "on" and choice.get("fg") == "off"
                        and all(key in ("fg", "optiscaler_release") or key in unchanged and value == unchanged[key]
                                for key, value in choice.items()))
        if only_disable and not skyrim_fg_before:
            if self._in_use(installed, install["target"]):
                raise UpscalerError("running")
            path = Path(install["target"]) / "OptiScaler.ini"
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
                fg = catalog.fg_overrides(None, False, bool(catalog.installed_fg_provider(install)))
                if (before := install.get("helix_hudless_before")) is not None:
                    helixsr_fg.backbuffer_override(fg, False, ini.read(text, helixsr_fg.HUDLESS), before)
                path.write_text(ini.apply(text, {**fg, **_mfg_restore(install, text)}), encoding="utf-8")
            except OSError:
                raise UpscalerError("broken") from None
            _wrote_ini(install)
            install.pop("mfg_receipt", None)
            install.pop("helix_hudless_before", None)
            install["options"] = {**current, "fg": "off", **({"fg_multiplier": None} if "fg_multiplier" in current else {})}
            self._save()
            return {"options": install["options"]}
        recipe = None
        solution = None
        if installed and not installed.native and install.get("engine", "optiscaler") == "optiscaler":
            recipe = self._recipe(appid, self._identity(installed, entry), installed)
            analysis = games.analyze(installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe)
            try:
                automatic = auto_recipes.plan(recipe, installed)
            except auto_recipes.RecipeError as error:
                raise UpscalerError(error.code) from None
            solution = solution_plan.resolve(self.gpu, analysis, recipe, _generation(install), route=choice.get("fg_route"),
                                             dependencies_ready=bool(automatic))
            if skyrim_upscaling and (skyrim.can_enable(installed) or skyrim_fg_before):
                solution = skyrim.offer_fg(solution)
        if solution:
            _requested_fg(solution, choice, self.gpu, self.arc_mfg)
        requested_route = choice.get("fg_route")
        provider = catalog.installed_fg_provider(install)
        if choice.get("fg") == "on":
            if requested_route == "anr" and provider != "anr":
                raise UpscalerError("anr_reinstall")
            if requested_route == catalog.HELIXSR_FG_ROUTE and (
                    provider != requested_route or not helixsr_fg.ready(Path(install["target"]))):
                raise UpscalerError("helixsr_fg_reinstall")
        if self._in_use(installed, install["target"]):
            if skyrim_fg_after != skyrim_fg_before:
                raise UpscalerError("running")
            result = self._configure_running(install, choice)
            if solution:
                install["solution"] = solution
                self._save()
            return result
        if _is_helix(install) or install.get("engine") == "proton":
            install["options"] = _clean_options({**choice, "fg": "off"}, current)
            self._save()
            return {"options": install["options"]}
        path = Path(install["target"]) / "OptiScaler.ini"
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raise UpscalerError("broken") from None
        plan = _requested_fg(solution, choice, self.gpu, self.arc_mfg) if solution else install.get("fg_plan")
        if choice.get("fg_multiplier") is not None and not self.arc_mfg:
            raise UpscalerError("xemfg_unavailable")
        fg_plan = catalog.fg_route_plan(plan, choice.get("fg_route"))
        fg = catalog.fg_overrides(fg_plan, choice.get("fg") == "on" and not skyrim_fg_after,
                                  bool(catalog.installed_fg_provider(install)),
                                  choice.get("fg_multiplier"))
        helix_backbuffer = (fg.get("FrameGen.FGNvngxReplacement") == catalog.HELIXSR_FG_PROVIDER
                            and helixsr_fg.needs_backbuffer(recipe))
        hudless_before = install.get("helix_hudless_before")
        if helix_backbuffer or hudless_before is not None:
            current_hudless = ini.read(text, helixsr_fg.HUDLESS)
            hudless_before = helixsr_fg.backbuffer_override(fg, helix_backbuffer, current_hudless, hudless_before)
        restore = _mfg_restore(install, text)
        receipt = _mfg_receipt(text, fg, install.get("mfg_receipt"))
        build = catalog.BUILDS.get(install.get("build", ""))
        model = _model_ini(build, choice.get("model"), skyrim_upscaling=skyrim_upscaling)
        model_changed = model != _model_ini(build, current.get("model"), skyrim_upscaling=skyrim_upscaling)
        scaling_unchanged = all(choice.get(key) == current.get(key) for key in ("quality", "sharpness"))
        option_overrides = {} if skyrim_upscaling and skyrim_fg_after != skyrim_fg_before and scaling_unchanged \
            else _option_overrides(choice, reset=True)
        _write_options(path, text, {**option_overrides, **model, **restore, **fg,
                                    **_image_overrides(install, text)}, choice if mhw else None)
        if skyrim_fg_after != skyrim_fg_before:
            try:
                install["skyrim_fg"] = self._set_skyrim_fg(installed, skyrim_fg_after, install.get("skyrim_fg"))
            except UpscalerError:
                path.write_text(text, encoding="utf-8")
                raise
        install["fg_plan"] = fg_plan
        if solution:
            install["solution"] = solution
        _wrote_ini(install)
        if receipt:
            install["mfg_receipt"] = receipt
        else:
            install.pop("mfg_receipt", None)
        if hudless_before is not None:
            install["helix_hudless_before"] = hudless_before
        else:
            install.pop("helix_hudless_before", None)
        if install.get("reframework_upscaler"):
            config = Path(install["target"]) / REFRAMEWORK_CONFIG
            if config.is_file() and not config.is_symlink():
                config_text = config.read_text(encoding="utf-8", errors="replace")
                config.write_text(_with_keys(config_text, _reframework_upscaler_keys(choice)), encoding="utf-8")
        options = _clean_options(choice, current)
        if options["quality"] != current.get("quality"):
            install["quality_at"] = time.time()
        install["options"] = options
        if model_changed:
            now = time.time()
            install["verification_since"] = now
            entry["history"].append({"build": install["build"], "proxy": install.get("proxy"),
                                     "model": install["options"]["model"], "at": now, "result": "pending"})
            entry["history"] = entry["history"][-HISTORY_LIMIT:]
        self._save()
        return {"options": install["options"]}

    def _configure_running(self, install: dict, choice: dict) -> dict:
        """Quality and sharpness while the game runs: OptiScaler reads its INI only at start, so the change is saved
        for the next launch (the panel offers to restart the game); anything else waits for the game to close."""
        current = _clean_options(install.get("options") or {})
        wanted = _clean_options({**current, **choice}, current)
        # REFramework rewrites its own config on exit, so its upscaler quality can only change with the game closed.
        if _is_helix(install) or install.get("engine") == "proton" or any(
                wanted.get(k) != current.get(k) for k in ("fg", "fg_route", "fg_multiplier", "model")) or (
                install.get("reframework_upscaler") and wanted.get("quality") != current.get("quality")):
            raise UpscalerError("running")
        path = Path(install["target"]) / "OptiScaler.ini"
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raise UpscalerError("broken") from None
        _write_options(path, text, {**_option_overrides(choice, reset=True), **_image_overrides(install, text)},
                       wanted if "mhw-fsr" in (install.get("recipe_dependencies") or ()) else None)
        _wrote_ini(install)
        if wanted.get("quality") != current.get("quality"):
            install["quality_at"] = time.time()
        install["options"] = wanted
        self._save()
        return {"options": install["options"], "live": "mhw-fsr" in (install.get("recipe_dependencies") or ())}

    # ---- another tool's install --------------------------------------------------------------
    def adopt_foreign(self, appid: str) -> dict:
        """Set another tool's OptiScaler or HelixSR aside (kept, restorable) so Panel's can go in cleanly."""
        with self._manual_scaler_change(appid):
            return self._adopt_foreign(appid)

    def _adopt_foreign(self, appid: str) -> dict:
        installed, _analysis, target = self._guard(appid, True)
        entry = self._game_state(appid)
        if isinstance(entry.get("install"), dict):
            raise UpscalerError("still_patched")
        if games.foreign_identity(target)["engine"] == "helixsr":
            raise UpscalerError("foreign_helix")
        items, swaps = games.foreign_items(target), games.helix_swaps(target)
        if not items and not swaps:
            raise UpscalerError("no_foreign")
        state_dir, root = self.state_path.parent, installed.root.resolve()
        folder = target.relative_to(installed.root)
        backup, game = state_dir / "foreign" / str(appid) / str(time.time_ns()), root / folder
        # Everything that will move is on record before the first one does, so an interrupted move stays restorable.
        record = {"dir": str(backup), "target": str(target), "folder": folder.as_posix(), "items": list(items), "swaps": list(swaps), "at": time.time()}
        previous = entry.get("foreign_backup")
        while isinstance(previous, dict) and not _foreign_kept(previous, state_dir):
            previous = previous.get("previous")  # nothing was moved that time
        if previous:
            record["previous"] = previous
        entry["foreign_backup"] = record
        self._save()
        try:
            for name in items:
                external_mods.move(game, root, backup, state_dir, [name])
            for name in swaps:
                if (game / name).exists():
                    external_mods.move(game, root, backup, state_dir, [name])
                external_mods.safe_move.move_entry(game / Path(name).with_suffix(".original.dll").name, root, game / name, root, shared_target=False)
        except (OSError, external_mods.ModsError, external_mods.safe_move.UnsafePath) as error:
            if not _foreign_kept(record, state_dir):
                if previous:
                    entry["foreign_backup"] = previous
                else:
                    entry.pop("foreign_backup", None)
                self._save()
            raise _external_mods_error(error) from None
        return {"moved": [*record["items"], *record["swaps"]]}

    def restore_foreign(self, appid: str) -> dict:
        with self._manual_scaler_change(appid):
            return self._restore_foreign(appid)

    def _restore_foreign(self, appid: str) -> dict:
        entry = self._game_state(appid)
        record = entry.get("foreign_backup")
        if not isinstance(record, dict):
            raise UpscalerError("no_foreign")
        if isinstance(entry.get("install"), dict):
            raise UpscalerError("still_patched")
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        if self._in_use(installed, record["target"]):
            raise UpscalerError("running")
        state_dir, root, backup = self.state_path.parent, installed.root.resolve(), Path(record["dir"])
        safe = external_mods.safe_move
        restored, skipped = [], []
        try:
            # The game may be in another library since; an earlier Panel only wrote down the full path.
            target = root / (record["folder"] if "folder" in record else Path(record["target"]).relative_to(installed.root))
            for name in list(record.get("swaps", [])):
                # Not in the copy: it never left the game, or it is already back.
                if safe.exists(backup / name, state_dir):
                    if safe.exists(target / name, root):
                        safe.move_entry(target / name, root, target / Path(name).with_suffix(".original.dll").name, root, shared_target=False)
                    external_mods.move(backup, state_dir, target, root, [name])
                restored.append(name)
                record["swaps"].remove(name)
            for name in list(record.get("items", [])):
                if safe.exists(backup / name, state_dir) and external_mods.move(backup, state_dir, target, root, [name]):
                    skipped.append(name)
                    continue
                restored.append(name)
                record["items"].remove(name)
        except ValueError:
            raise UpscalerError("not_installed") from None
        except (OSError, external_mods.ModsError, safe.UnsafePath) as error:
            self._save()
            raise _external_mods_error(error) from None
        if skipped:
            # Something new sits where the old file was: the copy stays until that is sorted out.
            self._save()
            return {"restored": restored, "kept": skipped}
        safe.prune(backup, state_dir)
        if record.get("previous"):
            entry["foreign_backup"] = record["previous"]
        else:
            entry.pop("foreign_backup", None)
        self._save()
        return {"restored": restored}

    # ---- mods installed without Panel ------------------------------------------------------------
    def _scan_external_mods(self, appid: str, installed: games.Installed, target: Path) -> list[dict]:
        install = self._game_state(appid).get("install")
        folders = dict.fromkeys([target, installed.root, *([Path(install["target"])] if isinstance(install, dict) and install.get("target") else [])])
        owned = external_mods.owned_files(installed.root, folders, self.eclipse.directory / installed.appid / "receipt.json")
        found = external_mods.scan(target, owned)
        # Nothing is moved through a link, and a game moved to another disk can be one.
        return [{**mod, "removable": False} for mod in found] if installed.root.is_symlink() else found

    def _saved_external_mods(self, appid: str, installed: games.Installed, target: Path) -> list[dict]:
        # The files decide: a removal cut short may have left a record without any, or lost the record.
        records = {record.get("copy"): record for record in self._game_state(appid).get("external_backups", [])}
        folder = target.relative_to(installed.root).as_posix()
        found = [records.get(copy["copy"]) or {**copy, "target": folder} for copy in external_mods.copies(self.state_path.parent, appid)]
        return sorted(found, key=lambda record: record["at"], reverse=True)

    def _external_mods_locked(self, appid: str) -> bool:
        # Panel's OptiScaler can be loading that ReShade or Luma; the DLL and Proton routes never do.
        install = self._game_state(appid).get("install")
        return isinstance(install, dict) and install.get("engine") not in ("dll", "proton")

    def _external_mods(self, appid: str, installed: games.Installed, analysis: dict) -> dict | None:
        if not analysis["target"]:
            return None
        try:
            found = self._scan_external_mods(appid, installed, Path(analysis["target"]))
        except (OSError, external_mods.ModsError) as error:
            if self.logger:
                self.logger.warning("Mods beside the game could not be read: appid=%s error=%s", appid, type(error).__name__)
            found = []
        saved = self._saved_external_mods(appid, installed, Path(analysis["target"]))
        return {"found": [{key: mod[key] for key in ("id", "name", "removable")} for mod in found],
                "saved": [{"id": record["id"], "copy": record["copy"], "name": external_mods.NAMES[record["id"]], "at": record["at"],
                           "restorable": not installed.root.is_symlink()} for record in saved],
                "locked": self._external_mods_locked(appid)}

    def remove_external_mod(self, appid: str, mod_id: str) -> dict:
        """Set aside a mod Panel didn't install. The copy is kept until it is put back."""
        with self._manual_scaler_change(appid):
            self._idle()
            installed, _analysis, target = self._guard(appid, True)
            if self._external_mods_locked(appid):
                raise UpscalerError("external_locked")
            try:
                mod = next((mod for mod in self._scan_external_mods(appid, installed, target) if mod["id"] == mod_id and mod["removable"]), None)
            except (OSError, external_mods.ModsError):
                raise UpscalerError("external_failed") from None
            if mod is None:
                raise UpscalerError("external_missing")
            entry, state_dir = self._game_state(appid), self.state_path.parent
            name = f"{mod_id}-{time.time_ns()}"
            try:
                backup = external_mods.copy_folder(state_dir, appid, name)
            except external_mods.ModsError:
                raise UpscalerError("external_failed") from None
            record = {"id": mod_id, "copy": name, "items": mod["items"], "target": target.relative_to(installed.root).as_posix(), "at": time.time()}
            # Recorded before anything moves, so an interrupted removal can still be undone.
            entry.setdefault("external_backups", []).append(record)
            self._save()
            try:
                external_mods.set_aside(target, installed.root, backup, state_dir, mod["items"])
            except (OSError, external_mods.ModsError, external_mods.safe_move.UnsafePath) as error:
                if not external_mods.safe_move.exists(backup, state_dir):
                    entry["external_backups"].remove(record)
                    self._save()
                raise _external_mods_error(error) from None
            return {"id": mod_id, "removed": mod["items"]}

    def restore_external_mod(self, appid: str, copy: str) -> dict:
        with self._manual_scaler_change(appid):
            self._idle()
            installed, _analysis, target = self._guard(appid, True)
            if self._external_mods_locked(appid):
                raise UpscalerError("external_locked")
            record = next((record for record in self._saved_external_mods(appid, installed, target) if record.get("copy") == copy), None)
            if record is None:
                raise UpscalerError("external_missing")
            try:
                state_dir = self.state_path.parent
                backup = external_mods.copy_folder(state_dir, appid, copy)
                kept = external_mods.put_back(backup, state_dir, installed.root / record["target"], installed.root, record["items"])
            except (OSError, external_mods.ModsError, external_mods.safe_move.UnsafePath) as error:
                raise _external_mods_error(error) from None
            if kept:
                # Something new sits where those files were: their copy stays.
                raise UpscalerError("external_conflict")
            entry = self._game_state(appid)
            entry["external_backups"] = [other for other in entry.get("external_backups", []) if other is not record]
            self._save()
            return {"id": record["id"]}

    def _image_target(self, appid: str, writing: bool = False):
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        if installed.native:
            raise UpscalerError("not_supported")
        if writing:
            if (self.job() or {}).get("state") == "running":
                raise UpscalerError("busy")
            update = games.update_state(installed.state_flags)
            if update:
                raise UpscalerError("updating" if update == "running" else "update_pending")
        entry = self._game_state(appid)
        install = entry.get("install")
        owned = isinstance(install, dict) and install.get("engine", "optiscaler") == "optiscaler"
        # OptiScaler reads its INI only at start and never writes it while running, so Panel's own install can take
        # a new value for the next launch; another tool's files wait for the game to close.
        if writing and not owned and games.running_under(installed.root, self.proc):
            raise UpscalerError("running")
        if isinstance(install, dict) and not owned:
            raise UpscalerError("not_supported")
        if owned:
            target = Path(install["target"])
        else:
            analysis = games.analyze(installed.root, entry.get("exe"), installed.exe)
            if not analysis.get("target"):
                raise UpscalerError("unsupported_layout")
            target = Path(analysis["target"])
        text = image_settings.read(target / "OptiScaler.ini", installed.root)
        helix = False
        if not owned:
            identity = games.foreign_identity(target)
            if identity["engine"] != "helixsr" or identity["variant"] != "dlss" or identity["manifest_error"]:
                raise UpscalerError("unsupported_layout")
            if "HelixSR Scaler" not in text or "HelixSR.Int8" not in image_settings.values(text):
                raise UpscalerError("unsupported_layout")
            providers = ("HelixSR/helixsr.dll", "HelixSR-fsrfg/amd_fidelityfx_dx12.dll")
            if not any((target / name).is_file() and not (target / name).is_symlink()
                       and not (target / name).parent.is_symlink() for name in providers):
                raise UpscalerError("unsupported_layout")
            helix = True
        return installed.root, target / "OptiScaler.ini", text, helix, owned

    def image_settings(self, appid: str) -> dict:
        with self._image_lock:
            try:
                _, path, text, helix, _ = self._image_target(appid)
                receipt = self._game_state(appid).get("image_settings", {})
                return image_settings.state(text, helix, receipt.get("target") == str(path) and bool(receipt.get("applied")))
            except (UpscalerError, image_settings.SettingsError) as error:
                reason = error.code if isinstance(error, UpscalerError) else str(error)
                return {"supported": False, "sharpness": None, "int8": None, "managed": False, "reason": reason}

    def set_image_settings(self, appid: str, values: dict) -> dict:
        with self._manual_scaler_change(appid):
            try:
                root, path, text, helix, owned = self._image_target(appid, True)
                changes = image_settings.changes(values, image_settings.state(text, helix, False), text)
                entry = self._game_state(appid)
                previous = entry.get("image_settings")
                receipt = json.loads(json.dumps(previous)) if isinstance(previous, dict) and previous.get("target") == str(path) else {
                    "target": str(path), "original": {}, "applied": {}}
                current = image_settings.values(text)
                for key, value in changes.items():
                    if key not in receipt["original"] or current.get(key) != receipt["applied"].get(key):
                        receipt["original"][key] = current[key]
                    receipt["applied"][key] = value
                previous_overrides = entry["install"].get("image_overrides") if owned else None
                entry["image_settings"] = receipt
                if owned:
                    entry["install"]["image_overrides"] = dict(receipt["applied"])
                try:
                    self._save()
                    image_settings.write(path, root, text, ini.apply(text, changes))
                    if owned:
                        _wrote_ini(entry["install"])
                except Exception:
                    if image_settings.read(path, root) == text:
                        if previous is None:
                            entry.pop("image_settings", None)
                        else:
                            entry["image_settings"] = previous
                        if owned:
                            if previous_overrides is None:
                                entry["install"].pop("image_overrides", None)
                            else:
                                entry["install"]["image_overrides"] = previous_overrides
                        self._save()
                    raise
                return self.image_settings(appid)
            except image_settings.SettingsError as error:
                raise UpscalerError(str(error)) from None

    def restore_image_settings(self, appid: str) -> dict:
        with self._manual_scaler_change(appid):
            try:
                root, path, text, _, owned = self._image_target(appid, True)
                entry = self._game_state(appid)
                receipt = entry.get("image_settings")
                if not isinstance(receipt, dict) or receipt.get("target") != str(path):
                    raise UpscalerError("image_settings_changed")
                image_settings.write(path, root, text, image_settings.restored(text, receipt))
                if owned:
                    _wrote_ini(entry["install"])
                previous_overrides = entry["install"].get("image_overrides") if owned else None
                entry.pop("image_settings", None)
                if owned:
                    entry["install"].pop("image_overrides", None)
                try:
                    self._save()
                except Exception:
                    entry["image_settings"] = receipt
                    if owned and previous_overrides is not None:
                        entry["install"]["image_overrides"] = previous_overrides
                    raise
                return self.image_settings(appid)
            except image_settings.SettingsError as error:
                raise UpscalerError(str(error)) from None

    # ---- advanced: every OptiScaler.ini key ---------------------------------------------------
    def _ini_path(self, appid: str) -> tuple[dict, Path]:
        install = self._game_state(appid).get("install")
        if not isinstance(install, dict) or install.get("engine") in ("proton", "helixsr", "dll"):
            raise UpscalerError("not_patched")
        return install, Path(install["target"]) / "OptiScaler.ini"

    def ini_schema(self, appid: str) -> dict:
        install, path = self._ini_path(appid)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raise UpscalerError("broken") from None
        return {"sections": ini.schema(text, _managed_keys(install))}

    def set_ini(self, appid: str, dotted: str, value: str) -> dict:
        with self._manual_scaler_change(appid):
            return self._set_ini(appid, dotted, value)

    def _set_ini(self, appid: str, dotted: str, value: str) -> dict:
        """One key the user changed by hand; Panel's own keys stay Panel's so it never overwrites a choice silently."""
        install, path = self._ini_path(appid)
        value = str(value).strip()
        if not value or len(value) > 200 or any(c in value for c in "\r\n[]"):
            raise UpscalerError("ini_value")
        text = path.read_text(encoding="utf-8", errors="replace")
        if "." not in str(dotted):
            # A bare `Key` as the OptiScaler wiki writes it; only taken when the installed INI has exactly one.
            dotted = next(iter(wiki.resolve_settings(text, {str(dotted): value})), str(dotted))
        section, _, key = str(dotted).partition(".")
        entry = next((k for s in ini.schema(text) if s["name"] == section for k in s["keys"] if k["key"] == key), None)
        if entry is None:
            raise UpscalerError("ini_key")
        if dotted in _managed_keys(install):
            raise UpscalerError("ini_managed")
        if entry["choices"] and value not in entry["choices"]:
            raise UpscalerError("ini_value")
        path.write_text(ini.apply(text, {dotted: value}), encoding="utf-8")
        install.setdefault("edited", {})[dotted] = value
        _wrote_ini(install)
        self._save()
        return {"key": dotted, "value": value}

    def uninstall(self, appid: str) -> dict:
        with self._manual_scaler_change(appid, allow_corrupt=True):
            return self._uninstall(appid)

    def _uninstall(self, appid: str) -> dict:
        entry = self._game_state(appid)
        install = entry.get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        installed = self._find(appid)
        if self._in_use(installed, install["target"]):
            raise UpscalerError("running")
        self._update_job(phase="restore")
        if _is_helix(install) and installed is None:
            raise UpscalerError("not_installed")
        entry["previous"] = diagnostics.snapshot(install, excerpt=True)
        try:
            final = self.scaler_transitions.pending(appid) is None
        except scaler_transition.TransitionError:
            final = False
        self._forget_mark(entry, install)
        # A standalone removal inside a transition can still roll back from its checkpoint.
        # Digimon's own ReShade seed otherwise survives once the addon rewrites it.
        if "digimon-dlss" in (install.get("recipe_dependencies") or ()):
            final = True
        self._removal_failures = []
        kept = self._drop(install, installed.root if installed else Path(install["target"]), final,
                          preserve_skyrim=appid == skyrim.APPID and (installed is None or skyrim.applies_to(installed)),
                          keep_foreign_ini=True)
        if install.get("launcher") and installed:
            try:
                self._launcher_overrides(installed, install, remove=True)
            except UpscalerError:
                # The launcher's config moved or went away: nothing left there to undo.
                pass
            result = {"kept": kept, "overrides": [], "args": [], "launcher": install["launcher"][0]}
        else:
            result = {"kept": kept, "overrides": _owned_overrides(install), "args": install.get("added_args", [])}
        if install.get("engine") == "proton":
            result["env"] = _owned_env(install)
        if self._removal_failures:
            result["failed"] = self._removal_failures
        # A later install must not overwrite the observation made before the UI clears the Steam options.
        removal = {"at": time.time(), "phase": "backend_files_removed", "kept_count": len(kept)}
        previous = (entry.get("last_removal") or {}).get(game_config.PROFILE_RECEIPT) or {}
        settings = self._restore_config_profile(appid, installed, install)
        if previous.get("pending_receipt") and not (settings or {}).get("pending_receipt"):
            settings = previous
        if settings:
            removal[game_config.PROFILE_RECEIPT] = settings
        if installed and not installed.native:
            try:
                analysis = games.analyze(installed.root, install.get("exe"), installed.exe)
                files = diagnostics.game_files(installed, analysis, [])
                removal.update(loaders=files["loaders"], inputs=files["inputs"],
                               prefix=diagnostics.proton_prefix(self.home, appid))
            except Exception as error:  # noqa: BLE001 — observation must not interrupt removal
                removal["observation_error"] = type(error).__name__
        entry["last_removal"] = removal
        entry["install"] = None
        self._save()
        return result

    def _forget_mark(self, entry: dict, install: dict) -> None:
        with self._state_lock:
            marks = entry.get("failed_builds")
            if isinstance(marks, dict):
                marks.pop(install.get("build"), None)
                if not marks:
                    entry.pop("failed_builds", None)

    def _launcher_overrides(self, installed: games.Installed, install: dict, remove: bool) -> None:
        """Heroic/Lutris keep their own per-game environment; Steam's launch options never reach Wine."""
        game = launchers.find(self.home, *installed.launcher) if installed.launcher else None
        if game is None:
            raise UpscalerError("launcher_missing")
        dlls = [o.split("=", 1)[0] for o in _overrides(install)]
        first = not remove and "launcher_before" not in install
        install["launcher"] = list(installed.launcher)
        try:
            if first:
                with ownership.as_owner(self.home):
                    install["launcher_before"] = launchers.plan_overrides(game, dlls)[1]
                self._save()
            with ownership.as_owner(self.home):
                before = launchers.set_overrides(game, dlls, remove=remove, before=install.get("launcher_before"))
            if first:
                install["launcher_before"] = before
        except OSError:
            raise UpscalerError("launcher_write") from None

    def _rollback_launcher(self, installed: games.Installed, current: dict | None, previous: dict | None) -> None:
        for install, remove in ((current, True), (previous, False)):
            if not install or not _overrides(install):
                continue
            try:
                self._launcher_overrides(installed, dict(install), remove=remove)
            except UpscalerError as error:
                # The game's files are already back; the launcher may be gone or read-only.
                if self.logger:
                    self.logger.warning("Upscaler rollback launcher=%s remove=%s code=%s", installed.launcher[0], remove, error.code)

    def record_added_args(self, appid: str, args: list[str], overrides: list[str] | None = None,
                          env: list[str] | None = None) -> dict:
        """Remember what Panel itself added to the launch options, so removal never strips the user's own."""
        install = self._game_state(appid).get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        install["added_args"] = [a for a in install.get("args", []) if a in args or a in install.get("added_args", [])]
        if overrides is not None:
            install["added_overrides"] = [o for o in _overrides(install) if o in overrides or o in install.get("added_overrides", [])]
        if env is not None:
            install["added_env"] = [k for k in {*env, *install.get("added_env", [])} if k == install.get("env")]
        self._save()
        return {"added_args": install["added_args"]}

    def _managed_configuration(self, target) -> dict:
        for appid, entry in self.state.get("games", {}).items():
            install = entry.get("install")
            if install and install.get("target") == str(target):
                identity = entry.get("identity") or {}
                return auto_recipes.installed_configuration(install, identity.get("steam_appid") or appid)
        return {}

    def _remove(self, target: Path, final: bool = False, *, preserve_proxies: bool = False, keep_foreign_ini: bool = False) -> list[str]:
        try:
            manifest = json.loads((target / games.MANIFEST_DIR / "manifest.json").read_text())
        except (OSError, ValueError):
            manifest = {}
        names = [*manifest.get("files", {}), *manifest.get("backups", []),
                 *(_generated(manifest.get("files", {})) if manifest.get("engine") != "dll" else ())]
        failures: list[str] = []
        try:
            with self.scaler_transitions.mutation(target, names) as automatic:
                kept = self._remove_files(target, self._managed_configuration(target), final, preserve_updated_owned=automatic,
                                          preserve_proxies=preserve_proxies, keep_foreign_ini=keep_foreign_ini, failures=failures)
            self._removal_failures = failures
            carries = getattr(self, "state", {}).setdefault("carry", {})
            carry = {} if final or kept or not manifest else _carry_of(target, manifest)
            if carry:
                carries[str(target)] = carry
            else:
                carries.pop(str(target), None)
            return kept
        except auto_recipes.RecipeError as error:
            raise UpscalerError(error.code) from None
        except (OSError, UnicodeError):
            raise UpscalerError("recipe_files_invalid") from None
        except scaler_transition.TransitionError as error:
            raise UpscalerError(str(error)) from None

    @staticmethod
    def _remove_files(target: Path, configuration=None, final: bool = False, *, preserve_updated_owned: bool = False,
                      preserve_proxies: bool = False, keep_foreign_ini: bool = False, failures: list[str] | None = None) -> list[str]:
        meta = target / games.MANIFEST_DIR
        try:
            manifest = json.loads((meta / "manifest.json").read_text())
        except (OSError, ValueError):
            return []
        configuration = manifest.get("configuration", configuration or {})
        kept = []
        failed: list[str] = [] if failures is None else failures  # files a disk error left behind
        backups = set(manifest.get("backups", []))
        owned = set(manifest.get("owned", []))
        foreign_scaler = keep_foreign_ini and manifest.get("engine") != "dll" and _foreign_scaler(target, manifest.get("files", {}))
        for relative, digest in manifest.get("files", {}).items():
            try:
                path = target / relative
                if not path.is_file():
                    continue
                if relative == "OptiScaler.ini" and foreign_scaler:
                    continue  # goes with the OptiScaler another tool put there: it may hold its settings
                if digest is None and relative in backups and not (meta / "backup" / relative).exists():
                    continue
                protected_proxy = (preserve_proxies and manifest.get("engine") != "dll"
                                   and relative.casefold() in _SKYRIM_PROTECTED_PROXIES)
                owned_and_removable = (relative in owned and not protected_proxy
                                       and (not preserve_updated_owned or relative not in backups))
                if digest is None or owned_and_removable or sha256(path) == digest or (relative in _SEEDED and relative not in backups):
                    path.unlink()
                elif final and relative in configuration and relative not in backups:
                    # Final removal of a file Panel created to seed its keys: what is left is what the tool wrote while it ran.
                    path.unlink()
                elif relative in configuration:
                    auto_recipes.restore_configuration(path, meta / "backup" / relative, configuration[relative])
                elif relative in _SEEDED:
                    # REFramework rewrote its config while installed: only the keys Panel set go back to the user's.
                    saved = meta / "backup" / relative
                    original = saved.read_text(encoding="utf-8", errors="replace") if saved.is_file() else ""
                    current = path.read_text(encoding="utf-8", errors="replace")
                    path.write_text(_with_keys(current, _keys(original, (*REFRAMEWORK_CLOSED, *REFRAMEWORK_UPSCALER_KEYS))), encoding="utf-8")
                    saved.unlink(missing_ok=True)
                else:
                    kept.append(relative)
            except (OSError, UnicodeError):
                kept.append(relative)
                failed.append(relative)
            except (ValueError, UpscalerError, auto_recipes.RecipeError):
                kept.append(relative)
        _remove_storage_copies(target, manifest)
        for generated in _generated(manifest.get("files", {})) if manifest.get("engine") != "dll" else ():
            try:
                if (target / generated).is_file() and generated not in manifest.get("backups", []):
                    (target / generated).unlink()
            except OSError:
                pass
        carried = manifest.get("carried", [])
        if final:
            for name in carried:
                try:
                    if name not in manifest.get("files", {}) and name not in backups and (target / name).is_file() and not (target / name).is_symlink():
                        (target / name).unlink()
                except OSError:
                    pass
        if "preexisting" in manifest and (carried or manifest.get("engine") != "dll" and any(_is_reshade(name) for name in manifest.get("files", {}))):
            for name in _RESHADE_RUNTIME:
                try:
                    if name not in manifest["preexisting"] and name not in manifest.get("files", {}) and name not in backups                             and (target / name).is_file() and not (target / name).is_symlink():
                        (target / name).unlink()
                except OSError:
                    pass
        if final:
            _remove_luma_caches(target, manifest, owned)
        for directory in _valid_dirs(target, manifest.get("dirs", [])):
            # ANR FG writes a log per launch beside its provider.
            if directory.endswith(f"custom/{catalog.ANR_PROVIDER}/dlssg"):
                try:
                    for log in (target / directory).glob("nr_fg-*.log"):
                        log.unlink(missing_ok=True)
                except OSError:
                    pass
        for relative in manifest.get("backups", []):
            saved = meta / "backup" / relative
            try:
                if saved.exists() and not (target / relative).exists():
                    os.replace(saved, target / relative)
                    if manifest.get("read_only"):
                        _set_writable(target / relative, True)
            except OSError:
                failed.append(relative)
                if relative not in kept:
                    kept.append(relative)
        for directory in sorted(_valid_dirs(target, manifest.get("dirs", [])), key=len, reverse=True):
            try:
                created = target / directory
                if final and not any(name.startswith(directory + "/") for name in kept):
                    _remove_runtime_leftovers(created)
                created.rmdir()
            except OSError:
                pass
        if not kept:
            shutil.rmtree(meta, ignore_errors=True)
        elif failed or manifest.get("failed"):
            # An I/O error is not the game having changed a file: the backup folder must outlive it.
            manifest["failed"] = failed
            if not failed:
                manifest.pop("failed")
            try:
                atomic_json_save(str(meta / "manifest.json"), manifest)
            except OSError:
                pass
        return kept

    def capture_frame(self, appid: str) -> dict:
        """Grab the running game's frame for the comparison and label it with what is installed."""
        install = self._game_state(appid).get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        installed = self._find(appid)
        if installed is None or not games.running_under(installed.root, self.proc):
            raise UpscalerError("not_running")
        name = f"{appid}-{int(time.time() * 1000)}"
        try:
            path = capture.take(self.state_path.parent / "compare", name)
        except capture.CaptureError as error:
            raise UpscalerError(error.code) from None
        facts = _facts(install)
        return {
            "id": name,
            "build": install.get("build"),
            "resolution": facts.get("resolution"),
            "upscaler": facts.get("upscaler"),
            "image": capture.data_url(path),
        }

    def live(self, appid: str) -> dict:
        """Read-only look at the log while the game runs; never touches history."""
        starts = self._session_wall.get(appid)
        since = starts[-1] if starts else None
        if appid in eclipse.STANDALONE and since is not None:
            game = self._find(appid)
            if game and not (game.shortcut or game.native or game.launcher):
                reader = logread.sparking_live if appid == eclipse.DBSZ else logread.dlss_iv_live
                if observed := reader(game.root, since):
                    return observed
        if (self.state["games"].get(appid) or {}).get("mhgu_recomp"):
            if observed := mhgu_recomp.live(self._find(appid)):
                return observed
        install = self._game_state(appid).get("install")
        if not isinstance(install, dict):
            return {"result": "not_patched"}
        if install.get("engine") == "dll":
            return {"result": self._status(install, self._game_state(appid)), "resolution": None, "fg": None, "fg_toggle": False}
        facts = _facts(install, since)
        blind = bool(facts.get("fg_blind"))
        generating: bool | None = None
        if not blind and "fg_state" in facts:
            generating = facts["fg_state"] == "true" and bool(facts.get("fg"))
        elif not blind and facts.get("fg"):
            generating = True
        options = install.get("options") or {}
        addon = catalog.installed_fg_provider(install)
        fg_provider_state = None
        if addon == "anr" and options.get("fg") == "on" and options.get("fg_route") == "anr":
            folder = Path(install["target"]) / "OptiScaler" / "custom" / catalog.ANR_PROVIDER / "dlssg"
            generating = logread.anr_generating(folder, time.time())
        if options.get("fg") == "on" and options.get("fg_route") == catalog.HELIXSR_FG_ROUTE:
            generating, blind = None, True
            if addon == catalog.HELIXSR_FG_ROUTE:
                session = self._helix_fg_session
                since = max(session[1], diagnostics.verification_since(install) or 0) if session and session[0] == appid else None
                fg_provider_state = self._helix_fg_logs.state(appid, Path(install["target"]), since, session[2] if session else None)
        if appid == skyrim.APPID and options.get("fg") == "on" and options.get("fg_route") == skyrim.FG_ROUTE:
            installed = self._find(appid)
            generating = skyrim.frame_generation_live(self.home, installed, self.proc) if installed else None
            blind = True
        return {"result": _verdict(install, facts), "resolution": facts.get("resolution"),
                "initial_resolution": facts.get("initial_resolution"),
                "resolution_source": facts.get("resolution_source", "unavailable"), "fg": generating, "fg_toggle": not blind,
                **({"fg_provider_state": fg_provider_state} if fg_provider_state else {}),
                "xefg_requested_multiplier": options.get("fg_multiplier"),
                "xefg_max_multiplier": facts["xefg_max_interpolations"] + 1 if "xefg_max_interpolations" in facts else None,
                "xefg_selected_multiplier": facts["xefg_selected_interpolations"] + 1 if "xefg_selected_interpolations" in facts else None,
                "fallback": facts.get("fallback"),
                **logread.provider_observation(facts if install.get("engine", "optiscaler") == "optiscaler" else {})}

    # ---- lsfg-vk -----------------------------------------------------------------------------
    def _engine_roots(self, engine: str) -> list[str]:
        if engine == "mako5":
            roots = [str(self.mako.prefix5)]
        elif engine == "mako":
            roots = [str(self.mako.prefix)]
        else:
            roots = [str(self.lsfg.local / name) for name in lsfg.INSTALLED.values()]
        return list(dict.fromkeys([*roots, *(os.path.realpath(root) for root in roots)]))

    @staticmethod
    def _uses_root(text: str, roots: list[str]) -> bool:
        for root in roots:
            start = text.find(root)
            while start != -1:
                end = start + len(root)
                if end == len(text) or text[end] in "/\n \0":
                    return True
                start = text.find(root, end)
        return False

    @staticmethod
    def _read_proc_text(path, limit: int) -> str:
        try:
            with open(path, "rb") as handle:
                return handle.read(limit).decode("utf-8", "replace")
        except OSError:
            return ""

    @classmethod
    def _maps_use_root(cls, path, roots: list[str]) -> bool:
        with open(path, "rb") as handle:
            for line in handle:
                if cls._uses_root(line.decode("utf-8", "replace"), roots):
                    return True
        return False

    @staticmethod
    def _proc_comm(process) -> str:
        try:
            return (process / "comm").read_text(errors="replace").strip()[:32] or "unknown"
        except OSError:
            return "unknown"

    def _ensure_engine_idle(self, engine: str):
        if self.engine_game_running():
            raise engine_updates.UpdateError("engine_deferred", "game_running")
        roots = self._engine_roots(engine)
        try:
            entries = list(Path(self.proc).iterdir())
            uid = Path(self.home).stat().st_uid
        except OSError as error:
            raise engine_updates.UpdateError("engine_deferred", "proc_unreadable") from error
        seen = False
        for process in entries:
            if not process.name.isdecimal():
                continue
            try:
                if process.stat().st_uid != uid:
                    continue
                seen = True
                texts = []
                if engine == "lsfg":
                    # The implicit layer is mapped by every Vulkan client, so only Panel's launch variables prove a Lossless game.
                    texts.append(self._read_proc_text(process / "environ", 65536))
                    if any(item.startswith(("LSFGVK_PROFILE=pdc-", "LSFG_PROCESS=pdc-")) for item in texts[0].split("\0")):
                        raise engine_updates.UpdateError("engine_deferred", "in_use:" + self._proc_comm(process))
                    continue
                texts.append(self._read_proc_text(process / "cmdline", 16384))
                try:
                    mapped = self._maps_use_root(process / "maps", roots)
                except (FileNotFoundError, ProcessLookupError):
                    mapped = False
                except PermissionError as error:
                    raise engine_updates.UpdateError("engine_deferred", "proc_unreadable") from error
                try:
                    texts.append(os.readlink(process / "exe"))
                except OSError:
                    pass
                if mapped or any(self._uses_root(text, roots) for text in texts):
                    raise engine_updates.UpdateError("engine_deferred", "in_use:" + self._proc_comm(process))
            except OSError:
                continue
        if not seen:
            raise engine_updates.UpdateError("engine_deferred", "proc_unreadable")

    @staticmethod
    def _pinned_engine(engine, current):
        pinned = {"mako": (mako.VERSION, mako.ASSET), "mako5": (mako.VERSION5, mako.ASSET5)}.get(engine)
        if engine == "lsfg" and catalog.LSFG_ARCHIVE in catalog.ASSETS:
            pinned = (catalog.LSFG_ARCHIVE.removeprefix("lsfg-vk-"), catalog.ASSETS[catalog.LSFG_ARCHIVE])
        if pinned is None or engine_updates.version(pinned[0]) <= engine_updates.version(current):
            return None
        asset = pinned[1]
        return {"version": pinned[0], "url": asset.urls[0], "sha256": asset.sha256, "size": asset.size}

    def refresh_engine(self, engine: str, apply: bool = False) -> dict:
        if engine not in ("mako", "mako5", "lsfg") or type(apply) is not bool:
            raise UpscalerError("engine_unknown")
        with self._engine_lock:
            status = self.mako.status() if engine == "mako" else {**self.mako.status()["v5"], "supported": self.mako.status()["supported"]} if engine == "mako5" else self.lsfg.status()
            current = status.get("version") or (mako.VERSION if engine == "mako" else mako.VERSION5 if engine == "mako5" else catalog.LSFG_ARCHIVE.removeprefix("lsfg-vk-"))
            current = current.removeprefix("lsfg-vk-")
            result = {"state": "current", "version": current}
            if engine == "lsfg" and status.get("arm") or engine != "lsfg" and not status.get("supported"):
                return {**result, "state": "unmanaged"}
            try:
                source = None
                cached = self._engine_checks.get(engine)
                if cached is None or cached[0] + 60 < time.monotonic() or cached[1] != current:
                    try:
                        candidate = engine_updates.discover("mako" if engine == "mako5" else engine, current)
                    except engine_updates.UpdateError as error:
                        candidate = self._pinned_engine(engine, current) if error.code in ("engine_network", "engine_metadata") else None
                        if candidate is None:
                            raise
                        source = "pinned"
                        self.record_action("global", "engine_check_" + engine, "done", {"build": current, "value": candidate["version"], "source": source, **error.http})
                        if self.logger:
                            self.logger.warning("Upscaler engine=%s current=%s discovery=%s using pinned=%s %s", engine, current, error.code, candidate["version"], _http_log(error.http))
                    else:
                        source = "latest"
                        self._engine_checks[engine] = (time.monotonic(), current, candidate)
                        self.record_action("global", "engine_check_" + engine, "done", {"build": current, "value": candidate["version"] if candidate else current, "source": source})
                        if self.logger:
                            self.logger.info("Upscaler engine=%s current=%s available=%s", engine, current, candidate["version"] if candidate else "none")
                else:
                    candidate = cached[2]
                    source = "latest"
                if not candidate:
                    return result
                result.update(state="available", available=candidate["version"])
                if not apply or not status.get("installed"):
                    return result
                self._ensure_engine_idle(engine)
                self.record_action("global", "engine_update_" + engine, "started", {"build": candidate["version"], "source": source})
                asset = engine_updates.prepare("mako" if engine == "mako5" else engine, candidate, self.cache)
                if engine in ("mako", "mako5"):
                    self.mako.install(self.cache, asset=asset, version=candidate["version"], before_commit=lambda: self._ensure_engine_idle(engine),
                                      line=5 if engine == "mako5" else 4, require_installed=True)
                else:
                    with tempfile.TemporaryDirectory(prefix="lsfg-update-", dir=self.cache.root) as temp:
                        unpacked = Path(temp)
                        engine_updates.unpack_lsfg(self.cache.file(asset), unpacked, lsfg.LAYER_FILES)
                        self.lsfg.install(unpacked, "lsfg-vk-" + candidate["version"], before_commit=lambda: self._ensure_engine_idle(engine))
                self._engine_checks.pop(engine, None)
                self.record_action("global", "engine_update_" + engine, "done", {"build": candidate["version"], "source": source})
                return {"state": "updated", "version": candidate["version"]}
            except Exception as error:
                code = getattr(error, "code", "engine_check_failed")
                if code == "mako_not_installed":
                    return result
                if code == "engine_deferred":
                    blocker = str(getattr(error, "blocker", None) or "unknown")
                    self.record_action("global", "engine_update_" + engine, "deferred", {"build": current, "blocker": blocker, "source": source}, code)
                    if self.logger:
                        self.logger.info("Upscaler engine=%s update deferred blocker=%s", engine, blocker)
                    return {**result, "state": "deferred", "blocker": blocker}
                code = str(code)
                http = getattr(error, "http", None) or {}
                self.record_action("global", "engine_update_" + engine, "failed", {"build": current, "source": source, **http}, code)
                if self.logger:
                    self.logger.warning("Upscaler engine=%s update failed code=%s %s", engine, code, _http_log(http))
                return {**result, "state": "failed", "code": code}

    def _record_lsfg_flatpaks(self, status: dict) -> None:
        """Once per run: games an earlier Panel turned on without knowing a Flatpak launcher starts them."""
        for appid in status["profiles"]:
            if appid not in self._lsfg_flatpaks_seen and appid.isdecimal() and int(appid) >= games.STEAM_APPID_LIMIT:
                self._lsfg_flatpaks_seen.add(appid)
                installed = self._find(appid)
                if installed and installed.flatpak:
                    self.lsfg.set_flatpak(appid, installed.flatpak)

    def lsfg_status(self, fresh: bool = False) -> dict:
        if fresh:
            # Behind a read already under way, which may still be of the screen before this one.
            with self._screen_lock:
                self._screen_seen = (float("-inf"), None)
        status = self.lsfg.status()
        self._record_lsfg_flatpaks(status)
        outdated = self._lsfg_outdated_launch(status)
        if status["installed"] and not outdated and self.lsfg.shared_left() and self._lsfg_shared_unused(status):
            try:
                self.lsfg.retire_shared()
            except (OSError, lsfg.LsfgError) as error:
                if self.logger:
                    self.logger.warning(f"lsfg-vk shared files not removed: {type(error).__name__}")
        return {**status, "outdated_launch": outdated, "hdr_screen": self.lsfg.screen_hdr() if status["profiles"] and not status["arm"] else False}

    def _screen_supports_hdr(self) -> bool | None:
        # The overlay asks all the time while a game runs, when nothing acts on the answer.
        keep = 60 if self.engine_game_running() else mako.HDR_CACHE_S
        with self._screen_lock:
            at, value = self._screen_seen
            if time.monotonic() - at > keep:
                value = mako.screen_supports_hdr(self.home)
                self._screen_seen = (time.monotonic(), value)
            return value

    def _launch_receipt(self, appid: str, owner: str) -> tuple[dict, dict[str, str]]:
        try:
            shared = self.get_launch_receipt(appid, "generator")
            if shared is not None:
                written = shared.get("parts", {}).get(owner, {}).get("env", {})
                if shared.get("pending"):
                    # Cut before Steam's answer: what was being written is only in the variables, not in any part.
                    written = {**written, **{row["name"]: row["applied"] for row in shared["env"]}}
                return shared, written
            receipt = self.get_launch_receipt(appid, owner) or {}
        except UpscalerError:
            return {}, {}
        return receipt, {row["name"]: row["applied"] for row in receipt.get("env", [])}

    def _lsfg_outdated_launch(self, status: dict) -> dict[str, dict]:
        """Games whose launch options an earlier Panel wrote, with the variables they need now: half of those that hide
        HDR look washed out on an HDR screen, and the shared layer they ask for is anybody's. None for a game turned off whose
        options still ask for its profile."""
        profile_vars = {"LSFGVK_PROFILE", "LSFG_PROCESS"}
        outdated = {appid: {} for appid in dict.fromkeys([*status["paused"], *status["pending_clear"]])
                    if appid not in status["profiles"] and profile_vars & self._launch_receipt(appid, "lsfg")[1].keys()}
        if not status["installed"]:
            return outdated
        config = "LSFG_CONFIG" if status["arm"] else "LSFGVK_CONFIG"
        for appid, profile in status["profiles"].items():
            receipt, written = self._launch_receipt(appid, "lsfg")
            env = self.lsfg.launch_env(appid, profile, written)
            if profile_vars & written.keys() and (receipt.get("pending") or written.get(config) != env[config]
                                                  or any(written.get(name) != env.get(name) for name in lsfg.DISPLAY_ENV)):
                outdated[appid] = env
        return outdated

    def _lsfg_shared_unused(self, status: dict) -> bool:
        """Whether every Lossless game is known to launch with Panel's own layer, and none is running."""
        return not self.engine_game_running() and all(
            {"LSFGVK_PROFILE", "LSFG_PROCESS"} & self._launch_receipt(appid, "lsfg")[1].keys() for appid in status["profiles"])

    def lsfg_install(self, origin=None) -> dict:
        with self._engine_lock:
            self.lsfg.installation = {}
            try:
                return self._install_lsfg()
            except lsfg.LsfgError as error:
                raise UpscalerError(error.code) from None
            finally:
                if origin is not None and self.lsfg.installation:
                    origin["installation"] = self.lsfg.installation

    def _install_lsfg(self) -> dict:
        status = self.lsfg.status()
        if status["installed"]:
            return status
        if self.lsfg.arm:
            return self.lsfg.install_native()
        asset = catalog.ASSETS[catalog.LSFG_ARCHIVE]
        try:
            unpacked = self.cache.ensure(asset, lambda _done: None, lambda: False)
            try:
                return self.lsfg.install(unpacked, asset.id)
            except lsfg.LsfgError as error:
                if error.code != "lsfg_archive":
                    raise
                return self.lsfg.install(self.cache.unpack_again(asset), asset.id)
        except AssetError as error:
            raise UpscalerError(error.code) from None

    def lsfg_restore_foreign(self) -> dict:
        try:
            return self.lsfg.restore_foreign()
        except lsfg.LsfgError as error:
            raise UpscalerError(error.code) from None

    def lsfg_uninstall(self) -> dict:
        return self.lsfg.uninstall()

    def lsfg_game(self, appid: str, config: dict | None) -> dict:
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        exe = installed.exe
        if config is not None and not installed.native:
            entry = self._game_state(appid)
            recipe = self._recipe(appid, self._identity(installed, entry), installed)
            exe = games.analyze(installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe)["exe"]
        if config is not None and not self.lsfg.status()["installed"]:
            self.lsfg_install()
        try:
            if config is not None:
                self.lsfg.set_flatpak(appid, installed.flatpak)
            result = self.lsfg.set_game(appid, installed.name, config, exe, self._launch_receipt(appid, "lsfg")[1])
        except lsfg.LsfgError as error:
            raise UpscalerError(error.code) from None
        # lsfg-vk reloads its config live: only a game started without this profile needs a restart.
        return {**result, "running": self._lsfg_profile_running(appid)} if result.get("env") else result

    def _lsfg_profile_running(self, appid: str) -> bool:
        """Whether a process of this user carries the game's lsfg-vk profile in its environment. Never on ARM: the
        native v1 layer isn't known to reload its config live."""
        if self.lsfg.arm:
            return False
        wanted = {f"LSFGVK_PROFILE={lsfg.profile_name(appid)}", "PDC_LOSSLESS=1"}
        try:
            uid = Path(self.home).stat().st_uid
            entries = list(Path(self.proc).iterdir())
        except OSError:
            return False
        for process in entries:
            try:
                if process.name.isdecimal() and process.stat().st_uid == uid:
                    if wanted <= set(self._read_proc_text(process / "environ", 65536).split("\0")):
                        return True
            except OSError:
                continue
        return False

    @staticmethod
    def _shortcut_launch_identity(installed: games.Installed) -> str:
        root = installed.root.resolve()
        exe = str((root / installed.exe).resolve()) if installed.exe else None
        identity = json.dumps([str(root), exe, installed.launcher], separators=(",", ":"))
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    def _launch_owner(self, appid: str, *, mako_profile: bool = False, claim: bool = True) -> str:
        installed = self._find(appid)
        if installed is None or not installed.shortcut:
            return appid
        digest = self._shortcut_launch_identity(installed)
        own = self.state["games"].get(appid) or {}
        known = own.get("launch_identity")
        if own.get("launch_identity_shared") and not known:
            return appid
        if known and not self._identity_held_elsewhere(appid, known):
            # Its game changed folder: the profile and the launch options written for it are still under the first one.
            digest = known
        if known != digest and self._identity_held_elsewhere(appid, digest):
            # Several shortcuts on one emulator or launcher: the first keeps the shared identity, the others are
            # told apart by their own shortcut id from then on.
            if claim:
                self._game_state(appid)["launch_identity_shared"] = digest
                self._save()
            return appid
        if claim:
            entry = self._game_state(appid)
            if entry.get("launch_identity") != digest:
                entry["launch_identity"] = digest
                self._save()
        return str(int(digest[:16], 16)) if mako_profile else "ns:" + digest

    def _identity_held_elsewhere(self, appid: str, digest: str) -> bool:
        for previous, entry in self.state["games"].items():
            if previous == appid or entry.get("launch_identity") != digest:
                continue
            # Only a shortcut still in shortcuts.vdf: a remembered hint of a removed one is the same game re-added.
            other = games.find_installed(self.home, previous)
            if other is not None and other.shortcut and not other.unavailable:
                return True
        return False

    def mako_status(self, appid: str | None = None, check: str | None = None) -> dict:
        """`check` inspects Lossless.dll for one line: "lsfg4" (LSFG 4.0 on Mako 5) or "mako4" (Mako 4.6)."""
        self._record_mako_games()
        status = self.mako.status(**({f"check_{check}": True} if check in ("lsfg4", "mako4") else {}))
        status = {**status, "broken": self._mako_broken(status)}
        if appid is None:
            return status
        try:
            pending_transition = self.scaler_transitions.pending(appid) is not None
        except scaler_transition.TransitionError:
            pending_transition = True
        status = {**status, "scaler_transition_pending": pending_transition}
        key = self._launch_owner(appid, mako_profile=True, claim=False)
        profiles = dict(status.get("profiles", {}))
        if key != appid and key in profiles:
            profiles[appid] = profiles.pop(key)
        if key != appid:
            status["broken"] = [appid if owner == key else owner for owner in status["broken"]]
        blocked = [appid if owner == key else owner for owner in status.get("lossless_blocked", [])]
        return {**status, "profiles": profiles, "lossless_blocked": blocked}

    def _mako_broken(self, status: dict) -> list[str]:
        """Games on Mako whose launch options can't work until saved again: files gone from this disk, or a Flatpak launcher
        an earlier Panel didn't know starts them. On Mako 5, also the ones Mesa hides the GPU's vendor from."""
        broken, live = list(status.get("broken", [])), status.get("profile_games", {})
        for key, (bridged, mako5) in self.mako.saved_for().items() if live else ():
            game = live.get(key)
            if not game or key in broken:
                continue
            unbridged = not bridged and int(game) >= games.STEAM_APPID_LIMIT
            written = self._launch_receipt(game, "mako")[1] if mako5 and self.gpu == "intel" else {}
            if not unbridged and "MAKO_PROFILE" not in written:
                continue
            # Kept with the executable it was read for: one chosen meanwhile never gets the answer of another.
            chosen = (self.state["games"].get(game) or {}).get("exe")
            known = self._mako_starts.get(game)
            if known is None or known[0] != chosen:
                installed = self._find(game)
                if installed is None:
                    continue
                known = self._mako_starts[game] = (chosen, bool(installed.flatpak), self.gpu == "intel" and self._mako_exe(game, installed)[1])
            _, flatpak, masked = known
            if unbridged and flatpak or "MAKO_PROFILE" in written and masked != ("force_vk_vendor" in written):
                broken.append(key)
        return broken

    def mako_install(self, line: int = 4, origin: dict | None = None, *, repair: bool = False) -> dict:
        """`origin`, when given, receives the installed build and where it came from. `repair` replaces a damaged one."""
        origin = origin if origin is not None else {}
        if line not in (4, 5):
            raise UpscalerError("mako_options")
        status = self.mako.status()
        line_status = status["v5"] if line == 5 else status
        if not repair and line_status["installed"] and (line != 5 or line_status.get("shaders_ready", False)):
            origin["build"] = line_status.get("version")
            return status
        try:
            if line == 5:
                # MAKO 5 always starts from the newest published 5.x; the pinned release covers a failed lookup.
                candidate = asset = None
                try:
                    candidate = engine_updates.discover("mako", mako.VERSION5)
                    if candidate:
                        asset = engine_updates.prepare("mako", candidate, self.cache)
                except Exception as error:  # network or metadata failures (http.client errors included) fall back to the pinned release
                    http = getattr(error, "http", None) or {}
                    self.record_action("global", "engine_check_mako5", "failed", {"build": mako.VERSION5, **http}, getattr(error, "code", "engine_check_failed"))
                    if self.logger:
                        self.logger.warning("Upscaler engine=mako5 install discovery=%s %s", getattr(error, "code", "engine_check_failed"), _http_log(http))
                if asset:
                    try:
                        result = self.mako.install(self.cache, asset=asset, version=candidate["version"], line=5)
                        origin.update(build=candidate["version"], source="latest")
                        return result
                    except mako.MakoError as error:  # a newer 5.x laid out differently: the pinned release still installs
                        self.record_action("global", "engine_check_mako5", "failed", {"build": mako.VERSION5}, error.code)
            result = self.mako.install(self.cache, line=line)
            origin.update(build=mako.VERSION5 if line == 5 else mako.VERSION, source="pinned")
            return result
        except (AssetError, mako.MakoError) as error:
            raise UpscalerError(error.code) from None

    def mako5_install(self, origin: dict | None = None) -> dict:
        return self.mako_install(5, origin)

    def _mako_exe(self, appid: str, installed) -> tuple[str | None, bool]:
        """The game's executable, and whether Mesa hides the GPU's vendor from it or from another one the game may start."""
        if installed.native:
            return installed.exe, False
        entry = self._game_state(appid)
        recipe = self._recipe(appid, self._identity(installed, entry), installed)
        analysis = games.analyze(installed.root, entry.get("exe"), (recipe.exe if recipe else None) or installed.exe)
        found = [analysis["exe"], *(candidate["exe"] for candidate in analysis["candidates"])]
        return analysis["exe"], any(re.split(r"[\\/]", exe)[-1].casefold() in self._mesa_masked_games() for exe in found if exe)

    def _mesa_masked_games(self) -> frozenset:
        if self._mesa_masked is None:
            self._mesa_masked = mako.masked_games() if self.gpu == "intel" else frozenset()
        return self._mesa_masked

    def mako_game(self, appid: str, config: dict | None) -> dict:
        installed = self._find(appid)
        if installed is None:
            raise UpscalerError("not_installed")
        exe, masked = self._mako_exe(appid, installed) if config is not None else (installed.exe, False)
        self._mako_starts.pop(appid, None)

        def save():
            return self.mako.set_game(self._launch_owner(appid, mako_profile=True), installed.name, config, exe, flatpak=bool(installed.flatpak), live=appid, masked=masked)
        try:
            try:
                return save()
            except mako.MakoError as error:
                if error.code not in ("mako_damaged", "mako_not_installed"):
                    raise
                profiles = self.mako.status()["profiles"]
                engine = (config or {}).get("engine") or (profiles.get(self._launch_owner(appid, mako_profile=True)) or {}).get("engine", 4)
                self.mako_install(5 if engine == 5 else 4, repair=True)
                return save()
        except mako.MakoError as error:
            raise UpscalerError(error.code) from None

    def _record_mako_games(self) -> None:
        """Once per run: names the game of Mako profiles saved before they recorded it, so every later read (moving
        games between Lossless Scaling branches, the HUD) can find them by the game's own id."""
        if getattr(self, "_mako_games_recorded", False):
            return
        owners = {str(int(entry["launch_identity"][:16], 16)): game for game, entry in list(self.state["games"].items())
                  if isinstance(entry, dict) and isinstance(entry.get("launch_identity"), str) and re.fullmatch(r"[0-9a-f]{64}", entry["launch_identity"])}
        self.mako.record_games(owners)
        self._mako_games_recorded = True

    def mako_has_profile(self, appid: str) -> bool:
        self._record_mako_games()
        return self.mako.has_profile(appid)

    def mako_runtime(self, appid: str) -> dict:
        try:
            key = self._launch_owner(appid, mako_profile=True, claim=False)
            runtime = self.mako.runtime(key)
            line = self.mako.profile_line(key) or (
                5 if (runtime.get("applied") or {}).get("frame_generation_model") == "mako-fg" else 4)
            return {**runtime, "engine": line, "version": self.mako.line_version(line)}
        except mako.MakoError as error:
            raise UpscalerError(error.code) from None

    def get_launch_receipt(self, appid: str, owner: str) -> dict | None:
        try:
            return self.launch_receipts.get(self._launch_owner(appid, claim=False), owner)
        except ValueError as error:
            raise UpscalerError(str(error)) from None

    def set_launch_receipt(self, appid: str, owner: str, receipt: dict | None) -> bool:
        try:
            return self.launch_receipts.set(self._launch_owner(appid), owner, receipt)
        except ValueError as error:
            raise UpscalerError(str(error)) from None

    def press_key(self, appid: str, action: str) -> dict:
        """OptiScaler hotkeys for devices without a keyboard; only while the game runs."""
        install = self._game_state(appid).get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        if install.get("engine") == "dll":
            raise UpscalerError("dll_no_options")
        installed = self._find(appid)
        if installed is None or not games.running_under(installed.root, self.proc):
            raise UpscalerError("not_running")
        try:
            self.press(install.get("menu_key") or action if action == "menu" else action)
        except keys.HotkeyError as error:
            raise UpscalerError(str(error)) from None
        return {"pressed": action}

    def verify(self, appid: str) -> dict:
        entry = self._game_state(appid)
        install = entry.get("install")
        if not isinstance(install, dict):
            raise UpscalerError("not_patched")
        facts = _facts(install)
        result = _verdict(install, facts)
        if self._status(install, entry) == "broken":
            result = "broken"
        history = entry.get("history") or []
        if history and history[-1].get("build") == install.get("build") and result != "not_run":
            history[-1]["result"] = result
            history[-1]["facts"] = {k: facts[k] for k in ("upscaler", "input", "fg", "resolution", "initial_resolution", "resolution_source", "version", "fallback") if k in facts}
            self._save()
        return {"result": result, "facts": facts}

    def diagnose(self, appid: str, deadline: float | None = None, progress: dict | None = None) -> dict:
        progress = progress if progress is not None else {}
        appid = str(appid)
        entry = self.state["games"].get(appid, {})
        lookup = Counter()
        progress["reading_step"] = "steam_lookup"
        installed = self._find(appid, lookup)
        progress["reading_step"] = "game_report"
        report = diagnostics.game_report(self.home, appid, entry, installed, deadline)
        report["steam_lookup"] = dict(lookup)
        report["image_settings"] = self.image_settings(appid)
        report["solution"] = diagnostics.solution((entry.get("install") or {}).get("solution"))
        try:
            profile_key = self._launch_owner(appid, mako_profile=True, claim=False)
            if profile_key in self.mako.status().get("profiles", {}):
                report["mako_profile"] = profile_key
        except UpscalerError as error:
            report["mako_reason"] = error.code
        progress["reading_step"] = "analysis"
        recipe = self._recipe(appid, entry.get("identity"), installed)
        report["current_solution"] = None
        if installed:
            analysis = NATIVE_ANALYSIS if installed.native else games.analyze(
                installed.root, entry.get("exe"), recipe.exe if recipe else installed.exe)
            if mismatch := _recipe_target_mismatch(installed.root, entry.get("install"), analysis, recipe):
                report["target_mismatch"] = mismatch
            if standalone := self.eclipse.status(installed):
                report["standalone_mod"] = {"state": standalone["state"], "game_newer_than_tested": standalone["older"],
                                            "tested_build": str(eclipse.CATALOG[appid]["build"])}
            automatic = None
            try:
                automatic = auto_recipes.plan(recipe, installed)
                blocked = False
            except auto_recipes.RecipeError:
                blocked = True
            if (upscaling := self._skyrim_status(installed, automatic)) is not None:
                report["skyrim_upscaling"] = upscaling
            build = catalog.BUILDS.get((entry.get("install") or {}).get("build"))
            current = (_build_solution(self.gpu, analysis, recipe, build, automatic, blocked) if build else
                       solution_plan.resolve(self.gpu, analysis, recipe))
            report["current_solution"] = diagnostics.solution(current)
            owned = []
            # OptiScaler keeps its manifest beside the executable, the DLL route in the game root.
            for folder in dict.fromkeys(f for f in (analysis.get("target"), str(installed.root)) if f):
                try:
                    owned += list(json.loads((Path(folder) / games.MANIFEST_DIR / "manifest.json").read_text()).get("files", {}))
                except (OSError, ValueError, TypeError, AttributeError):
                    continue
            if not installed.native:
                progress["reading_step"] = "game_files"
                report["game_files"] = diagnostics.game_files(installed, analysis, owned)
                report["external_mods"] = self._external_mods(appid, installed, analysis)
                progress["reading_step"] = "proton_prefix"
                report["proton_prefix"] = diagnostics.proton_prefix(self.home, appid)
                if appid in ("1174180", "12210"):
                    progress["reading_step"] = "rockstar_launcher"
                    user = games.prefix_user(self.home, installed)
                    report["rockstar_launcher"] = diagnostics.rockstar_launcher(user)
                    report["rockstar_crash"] = diagnostics.rockstar_crash(user) if appid == "1174180" else None
                    report["running"] = games.running_under(installed.root, self.proc)
                if recipe and recipe.game_config:
                    report["game_config_now"] = game_config.current(games.prefix_user(self.home, installed), recipe.game_config)
                progress["reading_step"] = "game_crash"
                report["game_crash"] = diagnostics.game_crash(self.home, appid)
        progress["reading_step"] = "recipe"
        info = _recipe_info(recipe)
        report["recipe"] = diagnostics.fields(info, ("status", "broken", "linux", "optipatcher", "proxy", "declined_proxy", "dll_blocked"))
        mod = self.user_mods.status(appid)
        if mod:
            report["mod"] = {"count": mod["count"], "native_dlls": mod["native_dlls"],
                             "applied": ((entry.get("install") or {}).get("mod") or {}).get("id") == mod.get("id")}
        if info:
            report["recipe"]["needs"] = [str(item)[:80] for item in info.get("needs", [])[:16]]
            report["recipe"]["inputs"] = [str(item)[:40] for item in info.get("inputs", [])[:16]]
            report["recipe"].update(
                appid=recipe.appid, revision=recipe.catalog_revision, catalog_version=recipe.catalog_version,
                file=f"game-recipes/games/{recipe.appid}.json" if recipe.dependencies else None,
                dependencies=list(recipe.dependencies), required_args=list(recipe.args),
            )
            if installed:
                try:
                    automatic = auto_recipes.plan(recipe, installed)
                    analysis = games.analyze(installed.root, entry.get("exe"), recipe.exe or installed.exe)
                    report["recipe"]["blocked"] = auto_recipes.unresolved(recipe, analysis, automatic)
                    report["recipe"]["user_files"] = [
                        diagnostics.fields(item, ("id", "version", "installed_version", "filename", "state"))
                        for item in auto_recipes.user_files(automatic, self.user_files)
                    ]
                    if automatic:
                        report["recipe"]["prefix"] = prefix_dependencies.status(self.home, installed, auto_recipes.verbs(automatic))
                        report["recipe"]["prefix"]["last_install"] = diagnostics.windows_components(entry.get("windows_components"))
                    if "luma" in recipe.needs:
                        report["recipe"]["luma_detected"] = luma.detected(installed.root, Path(analysis["target"]) if analysis["target"] else None, recipe.appid)
                except (auto_recipes.RecipeError, prefix_dependencies.DependencyError) as error:
                    report["recipe"].update(blocked=True, error=error.code)
        return report

    def report(self, context=None, budget_s: float = REPORT_BUDGET_S, partial: dict | None = None) -> dict:
        """Fills `partial` as it goes, so a caller that stops waiting still sends what was read."""
        started = time.monotonic()
        result = partial if partial is not None else {}
        context = diagnostics.frontend_context(context)
        job = self.job()
        result.update({
            "gpu": self.gpu, "device": self.device, "frontend": context,
            "job": diagnostics.with_job_reference(diagnostics.fields(job, ("id", "appid", "kind", "state", "phase", "done", "total", "error", "started")), "id"),
            "global_actions": diagnostics.report_actions(self.state.get("global_actions")),
            "games": [],
        })
        result["steam_libraries"] = games.library_summary(self.home)
        touched = [(appid, entry) for appid, entry in self.state["games"].items()
                   if isinstance(entry.get("install"), dict) or entry.get("history") or entry.get("exe")
                   or entry.get("actions") or entry.get("identity")]

        def last_touched(item):
            appid, entry = item
            return max([event.get("at", 0) for event in [*entry.get("history", []), *entry.get("actions", [])]]
                       + [self.launch_receipts.changed(key) for key in (appid, f"ns:{entry.get('launch_identity')}")])

        touched.sort(key=last_touched, reverse=True)
        priority = [str(value) for value in ((context.get("running") or {}).get("live_appid"),
                    (job or {}).get("appid")) if value is not None]
        appids = list(dict.fromkeys([*priority, *(appid for appid, _ in touched)]))[:12]
        # Publish the stored records before any per-game I/O can spend the scan budget.
        records = result["games"]
        for appid in appids:
            try:
                records.append(diagnostics.recorded_state(appid, self.state["games"].get(appid, {})))
            except Exception:  # noqa: BLE001 — the full read below still runs
                records.append({"appid": appid, "scanned": False})
        for index, appid in enumerate(appids):
            if index and time.monotonic() - started > budget_s:
                result["games_skipped"] = appids[index:]
                break
            game_started = time.monotonic()
            result["reading"] = appid
            try:
                report = self.diagnose(appid, deadline=started + budget_s, progress=result)
            except Exception as error:
                report = {**records[index], "error": type(error).__name__}
            report["elapsed_ms"] = round((time.monotonic() - game_started) * 1000)
            records[index] = report
        sections = (
            # What the user was offered on this GPU, so a "not supported" complaint shows what Panel showed.
            ("builds", lambda: [diagnostics.fields(row, ("id", "supported", "may_fallback"))
                                for row in catalog.describe(self.gpu, self.device) if row.get("available")]),
            ("environment", diagnostics.environment),
            ("cached_assets", lambda: [a.id for a in catalog.ASSETS.values() if self.cache.ready(a)]),
            ("lsfg", self.lsfg.report),
            ("mako", self.mako.report),
            ("helixsr", lambda: {"downloaded": self.helix.ready(), "release": self.helix.release.name}),
        )
        for key, read in sections:
            result["reading"] = key
            try:
                result[key] = read()
            except Exception as error:
                result[key] = {"error": type(error).__name__}
        result["reading"] = "mako_launchers"
        if time.monotonic() - started > budget_s:
            result["mako_launchers"] = {"status": "skipped_budget"}
        else:
            try:
                result["mako_launchers"] = diagnostics.mako_launchers(self.home)
            except Exception as error:
                result["mako_launchers"] = {"error": type(error).__name__}
        result.pop("reading", None)
        result.pop("reading_step", None)
        result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
        return result

    def session_injections(self, appid) -> dict:
        """Which scalers Panel had configured for the game, as read when its session started."""
        key = str(appid)
        appid = self._live_appid(key, require_unique=True)
        with self._state_lock:
            starts = self._correction_starts.get(key)
            started = starts.popleft() if starts else None
            if starts is not None and not starts:
                del self._correction_starts[key]
        summaries = self._engine_summaries()
        found = dict(summaries.get(key) or summaries.get(appid) or {})
        install = (self.state["games"].get(appid) or {}).get("install")
        if isinstance(install, dict):
            options = install.get("options") if isinstance(install.get("options"), dict) else {}
            found["optiscaler" if install.get("engine", "optiscaler") == "optiscaler" else str(install.get("engine"))[:20]] = {
                "build": install.get("build"), "proxy": install.get("proxy"), "fg": options.get("fg"),
                "quality": options.get("quality")}
            if "optiscaler" in found and started is not None and isinstance(install.get("installed_at"), (int, float)):
                found["optiscaler"].update(started_at=started, installed_at=install["installed_at"], appid=appid)
        return found

    def session_live_appid(self, appid) -> str:
        return self._live_appid(appid, require_unique=True)

    def session_lsfg_cursor(self, appid):
        return self.lsfg.log_for(appid).cursor()

    def session_lsfg_window(self, appid, start, end):
        return self.lsfg.log_for(appid).window(start, end, appid)

    def session_mako_runtime(self, appid) -> dict:
        starts = self._session_wall.get(str(appid))
        since = starts.popleft() if starts else None
        try:
            runtime = self.mako_runtime(appid)
            key = self._launch_owner(appid, mako_profile=True, claim=False)
        except UpscalerError:
            return {}
        if since is not None and self.mako.profile_line(key) is not None:
            runtime = {**runtime, **self.mako.console_state(since)}
        return runtime

    def support_state(self) -> dict:
        mako_status = self.mako.status()
        return {
            "gpu": self.gpu,
            "hdr_screen": self._screen_supports_hdr(),
            "mako": {key: mako_status[key] for key in ("installed", "ready", "reason", "v5", "profiles", "foreign_hdr", "foreign_hdr_source", "display_hdr")
                     if key in mako_status} | {"launcher_conf": self.mako.launcher_summary(), "hdr_option": self.mako.hdr_summary()},
            "installs": {
                appid: {
                    "build": entry["install"].get("build"),
                    "engine": entry["install"].get("engine", "optiscaler"),
                    "dll_targets": entry["install"].get("dll_targets", []),
                    "proxy": entry["install"].get("proxy"),
                    "exe": entry["install"].get("exe"),
                    "options": entry["install"].get("options"),
                    "last": (entry.get("history") or [{}])[-1].get("result"),
                }
                for appid, entry in self.state["games"].items()
                if isinstance(entry.get("install"), dict)
            },
        }


def _http_log(http: dict) -> str:
    return " ".join(f"{key}={http[key]}" for key in ("http_status", "rate_remaining", "rate_reset_s") if key in http)


_ALWAYS_MANAGED = {
    *catalog.BASE_INI,
    "QualityOverrides.QualityRatioOverrideEnabled", "Sharpness.OverrideSharpness", "Sharpness.Sharpness",
    "FrameGen.Enabled", "FrameGen.FGInput", "FrameGen.FGOutput", "OptiFG.HUDFix",
    *(f"QualityOverrides.QualityRatio{m}" for m in ("DLAA", "UltraQuality", "Quality", "Balanced", "Performance", "UltraPerformance")),
}


def _managed_keys(install: dict) -> set[str]:
    build = catalog.BUILDS.get(str(install.get("build")))
    model_keys = {k for _, keys in (build.models if build else ()) for k in keys}
    managed = set(install.get("managed", ())) - _MFG_KEYS
    receipt = install.get("mfg_receipt")
    if isinstance(receipt, dict) and receipt.get("key") in _MFG_KEYS:
        managed.add(receipt["key"])
    return {*_ALWAYS_MANAGED, *managed, *(build.ini if build else {}), *model_keys}


def _owned_overrides(install: dict) -> list[str]:
    """Overrides Panel added; installs from before this was recorded own all of theirs."""
    return list(install["added_overrides"]) if "added_overrides" in install else _overrides(install)


def _owned_env(install: dict) -> dict:
    if install.get("engine") != "proton":
        return {}
    if "added_env" in install and install["env"] not in install["added_env"]:
        return {}
    return {install["env"]: None}


def _int8_for_release(panel: dict, tag: str | None, filename: str) -> dict:
    """OptiScaler 0.9.5 turned Fsr4ForceEnableInt8 from a boolean into a mode (1 = INT8); a boolean no longer enables it."""
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", tag or "")
    version = latest.stable_optiscaler_version(filename) or (tuple(map(int, match.groups())) if match else None)
    if version and version >= (0, 9, 5) and panel.get("FSR.Fsr4ForceEnableInt8") == "true":
        return {**panel, "FSR.Fsr4ForceEnableInt8": "1"}
    return panel


def _with_leftovers(result: dict, left: dict | None) -> dict:
    """Launch-option entries the replaced install added and the new one does not reuse."""
    if not left:
        return result
    result["removed_overrides"] = [o for o in left["overrides"] if o not in result.get("overrides", [])]
    result["removed_args"] = [a for a in left["args"] if a not in result.get("args", [])]
    stale = {k: v for k, v in left["env"].items() if k not in result.get("env", {})}
    if stale:
        result["env"] = {**stale, **result.get("env", {})}
    return result


def _read_only_libraries(target: Path, manifest: dict) -> None:
    """Panel's own libraries and the game's backed-up originals, which a purging launcher would also delete.

    A library Panel put over one of the game's stays writable: the game's updater may still need to replace it.
    """
    backup = target / games.MANIFEST_DIR / "backup"
    paths = [target / name for name in manifest["files"] if name not in manifest["backups"]]
    if backup.is_dir() and not backup.is_symlink():
        paths += backup.rglob("*")
    for path in paths:
        if path.suffix.lower() == ".dll":
            _set_writable(path, False)


def _set_writable(path: Path, writable: bool) -> None:
    try:
        if path.is_file() and not path.is_symlink():
            mode = path.stat().st_mode
            path.chmod(mode | 0o200 if writable else mode & ~0o222)
    except OSError:
        pass


def _dll_route(analysis: dict, recipe) -> dict:
    """The analysis without the FSR 3.1 library a recipe says must stay the game's own."""
    if not recipe or recipe.legacy_ffx_swap:
        return analysis
    targets = analysis.get("dll_targets", [])
    kept = [path for path in targets if Path(path).name.lower() != "amd_fidelityfx_dx12.dll"]
    return analysis if len(kept) == len(targets) else {**analysis, "dll_targets": kept, "dll_blocked": "recipe_legacy_ffx"}


def _recommending(recipe, automatic, refused: bool):
    """What may recommend a build: the catalog entry a dependency plan resolved, or a recipe with nothing to install."""
    return automatic or (recipe if recipe and not recipe.dependencies and not refused else None)


def _recipe_anti_cheat(analysis: dict, recipe) -> dict:
    """A recipe's anti-cheat the files don't show; Proton builds write nothing into the game and skip the warning."""
    if catalog.signed_only(recipe) and analysis.get("anti_cheat_kind") != "signed_only":
        analysis = {**analysis, "anti_cheat_kind": "signed_only"}
    if recipe and recipe.anti_cheat and not analysis["anti_cheat"]:
        analysis = {**analysis, "anti_cheat": True, "anti_cheat_kind": analysis.get("anti_cheat_kind") or "warn"}
    return {**analysis, "anti_cheat_exempt": ["proton"]} if analysis["anti_cheat"] else analysis


_INJECTED_ENGINES = frozenset({"optiscaler", "dll", "helixsr"})
AUTO_CLAIM_TIMEOUT_S = 120
AUTO_ROLLBACK_RETRIES = 3
MARK_DELAY_S = 30


def _installed_target(install: dict, root: Path) -> Path | None:
    target = Path(install.get("target", ""))
    try:
        canonical_root = root.resolve()
        if target.is_relative_to(root):
            canonical_target = canonical_root / target.relative_to(root)
        elif target.is_relative_to(canonical_root):
            canonical_target = target
        else:
            return None
        return canonical_target if target.resolve() == canonical_target else None
    except (OSError, RuntimeError):
        return None


def _recipe_target_mismatch(root: Path, install, analysis: dict, recipe) -> dict | None:
    if (not isinstance(install, dict) or install.get("engine", "optiscaler") != "optiscaler"
            or not recipe or not recipe.exe or analysis["exe"] != recipe.exe or analysis["manual"]):
        return None
    installed = _installed_target(install, root)
    selected = _installed_target({"target": analysis["target"]}, root)
    if installed is None or selected is None or installed == selected:
        return None
    root = root.resolve()
    return {"installed": installed.relative_to(root).as_posix(), "selected": selected.relative_to(root).as_posix()}


def _read_managed_manifest(target: Path) -> dict | None:
    try:
        path = target / games.MANIFEST_DIR / "manifest.json"
        if path.is_symlink() or path.parent.is_symlink():
            return None
        manifest = json.loads(path.read_text())
        return manifest if isinstance(manifest, dict) and not manifest.get("incomplete") else None
    except (OSError, ValueError):
        return None


def _safe_managed_name(name) -> bool:
    return isinstance(name, str) and bool(Path(name).parts) and not Path(name).is_absolute() and ".." not in Path(name).parts


def _managed_manifest(target: Path) -> dict | None:
    manifest = _read_managed_manifest(target)
    if manifest is None:
        return None
    files, backups = manifest.get("files"), manifest.get("backups", [])
    if (not isinstance(files, dict) or not files or not isinstance(backups, list)
            or not all(_safe_managed_name(name) for name in (*files, *backups))
            or not all(digest is None and name == "OptiScaler.ini"
                       or isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
                       for name, digest in files.items())):
        return None
    return manifest


def _skyrim_available(target: Path, planned):
    target = target.resolve()
    manifest = _managed_manifest(target) or {}
    managed = manifest.get("files", {})
    backups = set(manifest.get("backups", ()))

    def present(path: Path) -> bool:
        name = path.as_posix()
        if name in planned:
            return True
        current = target / path
        backup = target / games.MANIFEST_DIR / "backup" / path
        if name in backups and backup.is_file() and backup.resolve() == backup:
            return True
        if not current.is_file() or current.resolve() != current.absolute():
            return False
        if name not in managed:
            return True
        return sha256(current) != managed[name]

    return present


def _validate_skyrim_sources(target: Path, sources: dict[str, Path]) -> None:
    try:
        for name, source in sources.items():
            destination = target / name
            if (not _safe_managed_name(name) or destination.resolve() != destination or
                    any(parent.exists() and not parent.is_dir() for parent in destination.parents if parent.is_relative_to(target))):
                raise UpscalerError("unsafe_folder")
            if (destination.exists() and not destination.is_file()) or not source.is_file() or source.resolve() != source.absolute():
                raise UpscalerError("recipe_files_invalid")
    except (OSError, ValueError, RuntimeError):
        raise UpscalerError("recipe_files_invalid") from None


def _foreign_scaler(target: Path, files: dict) -> bool:
    """Whether an OptiScaler another tool put there sits beside, or in place of, Panel's own files."""
    def foreign(name: str) -> bool:
        path = target / name
        try:
            return path.is_file() and (name not in files or files[name] is not None and sha256(path) != files[name]) and games.is_optiscaler(path)
        except OSError:
            return False
    return any(foreign(name) for name in games.PROXY_NAMES)


def _generated(files):
    ditto_logs = [f"OptiScaler/custom/DittoSR/{folder}/dittosr.log"
                  for folder, dll in (("ffx", "amd_fidelityfx_dx12.dll"), ("ffx_vk", "amd_fidelityfx_vk.dll"), ("dlss", "nvngx.dll"))
                  if f"OptiScaler/custom/DittoSR/{folder}/{dll}" in files]
    if ditto_logs:
        return (*_GENERATED, *ditto_logs)
    if "DigimonDLSS.addon64" in files:
        return (*_GENERATED, "DigimonDLSS.log")
    return (*_GENERATED, "OptiScaler/plugins/MHW-FSR.log") if _MHW_INI in files else _GENERATED


def _guard_mhw(target: Path, previous: dict) -> None:
    graphics = _small_text(target / "graphics_option.ini").lstrip("\ufeff")
    if any(ini.read(graphics, key) is None for key in ("GraphicsOption.DirectX12Enable", "GraphicsOption.NVIDIA DLSS")):
        raise UpscalerError("prefix_unavailable")
    _guard_bridge_files(target, previous, ("dinput8.dll", "dinput8.ini", "optiscaler.asi"))


def _guard_bridge_files(target: Path, previous: dict, names: tuple[str, ...]) -> None:
    manifest = (_managed_manifest(target) or {}) if previous.get("target") == str(target) else {}
    for path in target.iterdir():
        if path.name.casefold() not in names:
            continue
        digest = manifest.get("files", {}).get(path.name)
        if not digest or path.is_symlink() or not path.is_file() or sha256(path) != digest:
            raise UpscalerError("dll_conflict", path.name)


def _mhw_choice(choice: dict) -> dict:
    # MHW-FSR controls the render size and cannot go below 50%.
    quality = choice.get("quality") or "quality"
    if quality == "ultra":
        quality = "performance"
    if quality not in _MHW_PRESETS:
        raise UpscalerError("recipe_unsupported")
    return {**choice, "quality": quality, "model": choice.get("model") or "lite"}


def _mhw_settings(path: Path, choice: dict) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise UpscalerError("broken")
    return ini.apply(path.read_text(encoding="utf-8"), {
        "FSR.QualityPreset": _MHW_PRESETS[choice["quality"]],
        "FSR.Fsr4Model": "Standard" if choice["model"] == "full" else "Lite",
        "FSR.Sharpness": f"{catalog.SHARPNESS.get(choice.get('sharpness'), 0.33) or 0:.2f}",
        "General.ShowOSD": "0",
    })


def _apply_mhw_overrides(changes: dict, text: str) -> None:
    changes.update(_MHW_OVERRIDES)
    # Auto selects LatencyFleX 2, which stalls MHW for ~217 ms on repeated context resets.
    # Use the limiter-only backend unless the player picked a specific output.
    output = changes.get(_MHW_LATENCY, ini.read(text, _MHW_LATENCY))
    if output is None or output.lower() == "auto":
        changes[_MHW_LATENCY] = "7"


def _write_options(path: Path, text: str, changes: dict, mhw_choice: dict | None) -> None:
    plugin = path.parent / _MHW_INI
    if mhw_choice:
        if plugin.parent.is_symlink() or plugin.parent.parent.is_symlink():
            raise UpscalerError("broken")
        _apply_mhw_overrides(changes, text)
    settings = _mhw_settings(plugin, mhw_choice) if mhw_choice else None
    path.write_text(ini.apply(text, changes), encoding="utf-8")
    if settings is not None:
        try:
            with tempfile.TemporaryDirectory(dir=plugin.parent) as temp:
                staged = Path(temp) / plugin.name
                staged.write_text(settings, encoding="utf-8")
                ownership.own_like(path.parent, [staged])
                os.replace(staged, plugin)
        except OSError:
            path.write_text(text, encoding="utf-8")
            raise UpscalerError("broken") from None


def _occupied_proxies(target: Path, replacing: bool) -> set[str]:
    manifest = (_managed_manifest(target) or {}) if replacing else {}
    # A previous install may still be covering the game's DLL, which will return when it is removed.
    occupied = {name.casefold() for name in manifest.get("backups", [])}
    candidates = {*games.PROXY_NAMES, *_GRAPHICS_PROXIES}
    for path in target.iterdir():
        name = path.name.casefold()
        if name not in candidates or name in occupied:
            continue
        digest = manifest.get("files", {}).get(path.name)
        try:
            if digest and not path.is_symlink() and path.is_file() and sha256(path) == digest:
                continue
        except OSError:
            pass
        occupied.add(name)

    return occupied


def _mod_proxy(requested: str, mods: Iterable[str], occupied: set[str], unlocker: bool) -> str:
    unavailable = occupied | {name.casefold() for name in mods}
    if unlocker:
        if "winmm.dll" in unavailable:
            raise UpscalerError("dll_conflict", "winmm.dll")
        unavailable.update(("winmm.dll", "d3d12.dll"))
    if requested.casefold() not in unavailable:
        return requested
    for name in games.PROXY_NAMES:
        if name != "d3d12.dll" and name not in unavailable:
            return name
    raise UpscalerError("mod_conflict")


def _skyrim_proxy(target: Path, requested: str, package: Iterable[str], mods: Iterable[str],
                  replacing: bool = False) -> str:
    mod_names = {name.casefold() for name in mods}
    payload = {name.casefold() for name in package} | mod_names
    occupied = _occupied_proxies(target, replacing)
    graphics = _GRAPHICS_PROXIES & occupied
    conflicts = _SKYRIM_PROTECTED_PROXIES & occupied & payload
    if conflicts:
        raise UpscalerError("dll_conflict", ", ".join(sorted(conflicts)))
    unavailable = occupied | payload
    if requested in _ALTERNATE_PROXIES and requested not in unavailable:
        return requested
    if graphics or requested in occupied or requested in _ALTERNATE_PROXIES:
        for name in _ALTERNATE_PROXIES:
            if name not in unavailable:
                return name
        raise UpscalerError("dll_conflict", ", ".join(_ALTERNATE_PROXIES))
    if requested in mod_names:
        for name in games.PROXY_NAMES:
            if name not in unavailable and name != "d3d12.dll":
                return name
        raise UpscalerError("mod_conflict")
    return requested


def _all_managed_files_present(target: Path, proxy: str) -> bool:
    if not _safe_managed_name(proxy) or not (target / proxy).is_file() or not (target / "OptiScaler.ini").is_file():
        return False
    manifest = _read_managed_manifest(target)
    if manifest is None:
        return False
    if "files" not in manifest:
        return True
    files = manifest["files"]
    return (isinstance(files, dict) and proxy in files
            and all(_safe_managed_name(name) and (target / name).is_file() for name in files))


def _auto_operation(choice: dict | None) -> dict | None:
    if choice:
        for kind, key in (("repair", "auto_repair_buildid"), ("correction", "auto_correction_ticket")):
            token = choice.get(key)
            if isinstance(token, str) and token:
                return {"kind": kind, "token": token}
    return None


def _repair_view(entry: dict, install: dict | None) -> dict | None:
    attempt = entry.get("auto_repair_attempt")
    if not isinstance(attempt, dict) or not isinstance(install, dict):
        return None
    if attempt.get("result") == "success" and install.get("automatic") != {"kind": "repair", "token": attempt.get("buildid")}:
        return None
    return {key: attempt[key] for key in ("buildid", "at", "result")}


def _correction_view(entry: dict, install: dict | None) -> dict | None:
    correction = entry.get("auto_correction")
    if not isinstance(correction, dict) or not isinstance(install, dict) or install.get("build") != correction.get("build"):
        return None
    at = install.get("installed_at")
    if at is None or at not in (correction.get("source_at"), correction.get("written_at")):
        return None
    return {key: correction[key] for key in ("from", "to", "reason", "state", "ticket", "shortcut")}


def _correction_session(record: dict) -> dict | None:
    injections = record.get("injections")
    session = injections.get("optiscaler") if isinstance(injections, dict) else None
    if (isinstance(session, dict) and session.get("build")
            and all(isinstance(session.get(key), (int, float)) for key in ("started_at", "installed_at"))
            and session["installed_at"] <= session["started_at"]):
        return session
    return None


def _correction_log(install: dict, started: float, seconds) -> dict:
    if not isinstance(seconds, (int, float)):
        return {}
    facts = logread.read(Path(install["target"]), since=max(started, diagnostics.verification_since(install) or 0))
    # OptiScaler timestamps its header in whole seconds. A late write can follow the stop notification.
    if (not facts.get("stale") and started - 2 <= facts.get("started", 0) <= started + seconds + 2
            and started <= facts.get("modified", 0) <= started + seconds + 2):
        return facts
    return {}


def _game_ran(record: dict) -> bool:
    probes = record.get("process")
    return isinstance(probes, list) and any(isinstance(item, dict) and item.get("names") for item in probes)


def _signing(recipe, analysis: dict) -> tuple[bool, bool]:
    """(required, preferred): a curated recipe or a protection that closes on unsigned code requires signed builds;
    a plain anti-cheat only makes them the recommended ones."""
    kind = analysis.get("anti_cheat_kind")
    return bool(catalog.signed_only(recipe) or kind == "signed_only"), kind in ("warn", "signed_only")


def _anti_cheat_accepted(analysis: dict, choice: dict, engine: str) -> bool:
    return bool(analysis.get("anti_cheat") and choice.get("confirm_anti_cheat") and engine not in analysis.get("anti_cheat_exempt", ()))


def _failed_builds(entry: dict) -> dict[str, dict]:
    marks = entry.get("failed_builds")
    return {build_id: item for build_id, item in marks.items() if isinstance(item, dict)} if isinstance(marks, dict) else {}


def _recipe_proxy(recipe) -> str | None:
    return recipe.proxy if recipe and recipe.proxy in catalog.PROXIES else None


def _recipe_info(recipe) -> dict | None:
    if not recipe:
        return None
    proxy = _recipe_proxy(recipe)
    return {"needs": list(recipe.needs), "broken": recipe.broken, "proxy": proxy, "args": list(recipe.args),
            # A wiki proxy Panel cannot place: the first suspect when OptiScaler loads idle.
            "declined_proxy": recipe.proxy if recipe.proxy and not proxy else None,
            "dll_blocked": None if recipe.legacy_ffx_swap else "recipe_legacy_ffx",
            "status": recipe.status, "inputs": list(recipe.inputs), "linux": recipe.linux, "optipatcher": recipe.optipatcher,
            "page": recipe.page, "settings": dict(recipe.wiki_settings), "suggestions": dict(recipe.wiki_suggestions),
            "recommended_input": recipe.recommended_input,
            "game_settings": [{"setting": setting, "value": value} for setting, value in getattr(recipe, "game_settings", ())],
            "game_config": bool(getattr(recipe, "game_config", ())),
            "game_fsr_mako": bool(recipe.game_config_profile and recipe.recommended_input in ("fsr31", "fsr2")
                                  and recipe.quality_owner == "game" and not recipe.optiscaler_fg),
            "anr_settings": [{"setting": setting, "value": value} for setting, value in getattr(recipe, "anr_settings", ())],
            # REFramework rewrites its own config when the game closes: its quality only changes with the game closed.
            "quality_on_exit": bool(getattr(recipe, "reframework_upscaler", False)),
            # OptiScaler's old menu (OverlayMenu=false) never draws its FPS counter. REFramework games run its overlay menu
            # instead, but without Dxgi spoofing that overlay never hooks the swapchain, so it has no counter either.
            "fps_counter": not (getattr(recipe, "reframework_upscaler", False)
                                or str(recipe.ini.get("Menu.OverlayMenu", "")).lower() == "false"
                                or str(recipe.wiki_settings.get("OverlayMenu", "")).lower() == "false")}


def _relocated(path: Path, old_target: Path, root: Path) -> Path:
    """`path` under the game's current folder when the game moved to another library."""
    # The game folder, not a same-named subfolder (UE games: Foo/Foo/Binaries).
    folders = [ancestor for ancestor in (old_target, *old_target.parents) if ancestor.name == root.name]
    folder = next((ancestor for ancestor in folders if ancestor.parent.name == "common"), folders[-1] if folders else None)
    if folder is None or not path.is_relative_to(folder):
        return path
    current = root / path.relative_to(folder)
    return current if current.exists() or not path.exists() else path


def _is_helix(install: dict | None) -> bool:
    return isinstance(install, dict) and install.get("engine") == "helixsr"


def _quality_check(install: dict, facts: dict) -> dict | None:
    """Whether the game asked OptiScaler for its render size, the only way the chosen quality reaches it.

    Judged from the first launch after the quality last changed: the context's render size against the ratio
    Panel wrote. Games that size themselves keep their own ratio."""
    ratio = catalog.QUALITY_RATIOS.get((install.get("options") or {}).get("quality") or "")
    seen = facts.get("initial_resolution")
    if ratio is None or not seen or facts.get("stale") or install.get("engine", "optiscaler") != "optiscaler" or _is_helix(install):
        return None
    # The log's clock has whole seconds: a launch in the same second as the change still counts.
    if facts.get("started") is None or float(install.get("quality_at") or install.get("installed_at") or 0) > float(facts["started"]) + 1:
        return None
    render, output = seen["render"][0], seen["output"][0]
    if render <= 0 or output <= 0:
        return None
    observed = output / render
    return {"result": "respected" if abs(observed - ratio) <= ratio * 0.04 else "ignored",
            "input": facts.get("input"), "ratio": round(observed, 2)}


def _facts(install: dict, session_start: float | None = None) -> dict:
    if install.get("engine") in ("proton", "dll"):
        return {"present": False, "unverifiable": True}
    if _is_helix(install):
        return helixsr.read_install_log(install)
    since = diagnostics.verification_since(install)
    if session_start is not None:
        since = max(session_start, since or 0)
    facts = logread.read(Path(install["target"]), since=since)
    if fallen := logread.fallback(install, facts):
        facts["fallback"] = fallen
    return facts


def _verdict(install: dict, facts: dict) -> str:
    if install.get("engine") == "dll":
        return "not_run"
    if install.get("engine") == "proton":
        return "pending"
    return helixsr.verdict(facts) if _is_helix(install) else logread.verdict(facts)


def _requested_fg(solution, choice, gpu=None, arc_mfg=False):
    plan = solution_plan.requested_fg(solution, choice)
    if choice.get("fg") == "on" and plan is None:
        raise UpscalerError("fg_route_unavailable")
    multiplier = choice.get("fg_multiplier")
    if multiplier is not None and (type(multiplier) is not int or multiplier not in (2, 3, 4)
                                   or choice.get("fg") != "on" or gpu != "intel" or not arc_mfg
                                   or not plan or plan.get("output") != "xefg"):
        raise UpscalerError("xemfg_unavailable")
    return plan


_MFG_KEYS = {"XeFG.InterpolationCount", "XeFG.OverrideInterpolationCount"}


def _mfg_receipt(text: str, changes: dict[str, str], previous: dict | None = None) -> dict | None:
    for key in _MFG_KEYS:
        if key in changes:
            old = (previous.get("before") if previous and previous.get("key") == key
                   and ini.read(text, key) == previous.get("written") else ini.read(text, key))
            return {"key": key, "before": old, "written": changes[key]}
    return None


def _mfg_restore(install: dict, text: str) -> dict[str, str]:
    receipt = install.get("mfg_receipt")
    if not isinstance(receipt, dict) or receipt.get("key") not in _MFG_KEYS:
        return {}
    key = receipt["key"]
    before = receipt.get("before")
    return {key: before if isinstance(before, str) else "auto"} if ini.read(text, key) == receipt.get("written") else {}


def _exists_nocase(root: Path, relative: str) -> bool:
    current = root
    for part in relative.split("/"):
        try:
            current = next((item for item in current.iterdir() if item.name.casefold() == part.casefold()), None)
        except OSError:
            return False
        if current is None:
            return False
    return True


def _with_root_files(sources: dict, prefix: str, names) -> dict:
    """OptiScaler files a recipe also needs beside the exe, copied from the build's own folder."""
    result = dict(sources)
    for name in names:
        if prefix and prefix + name in result and name not in result:
            result[name] = result[prefix + name]
    return result


def _build_solution(gpu, analysis, recipe, build, automatic, blocked):
    required, _prefer = _signing(recipe, analysis)
    effective = catalog.for_game(build, analysis.get("inputs", {}), gpu, recipe, require_signed=required)
    generation = catalog.ASSETS[effective.archive].generation if effective.archive else 9
    result = solution_plan.resolve(gpu, analysis, recipe, generation, build.engine, dependencies_ready=bool(automatic))
    if build.engine == "optiscaler" and blocked:
        result["blocked_reason"] = "recipe_unresolved"
    if not blocked and catalog.native_vulkan_selector(effective, result["effective_api"], gpu, required):
        result["vulkan_native_available"] = True
    return result


def _generation(install: dict | None) -> int:
    install = install or {}
    build = catalog.BUILDS.get(str(install.get("build")))
    archive = catalog.ASSETS.get(str(install.get("archive") or (build.archive if build else "")))
    return archive.generation if archive else 9


def _archive_sources(archive: Path, generation: int) -> dict[str, Path]:
    """Files of an unpacked OptiScaler release keyed by where they go relative to the exe folder."""
    sources: dict[str, Path] = {}
    for item in archive.iterdir():
        if item.is_file() and item.name not in _JUNK and not item.name.startswith(("!", ".")):
            sources[item.name] = item
    folders = ("OptiScaler",) if generation >= 10 else _ARCHIVE_DIRS
    for directory in folders:
        for item in (archive / directory).rglob("*"):
            if item.is_file() and item.suffix.lower() != ".bat":
                sources[item.relative_to(archive).as_posix()] = item
    return sources


def _guard_helix_fg_files(target: Path, previous: dict) -> None:
    owned = {}
    if previous.get("target") == str(target) and catalog.installed_fg_provider(previous) == catalog.HELIXSR_FG_ROUTE:
        record = target / games.MANIFEST_DIR / "manifest.json"
        if not record.parent.is_symlink() and not record.is_symlink():
            try:
                manifest = json.loads(record.read_text())
                files = manifest.get("files")
                owned = files if isinstance(files, dict) else {}
            except (OSError, ValueError, AttributeError):
                pass
    for name in helixsr_fg.FILES:
        relative = helixsr_fg.DIRECTORY / name
        path = target / relative
        if path.is_symlink() or any((target / parent).is_symlink() for parent in relative.parents):
            raise UpscalerError("helixsr_fg_conflict")
        if path.exists() and (not path.is_file() or not owned.get(relative.as_posix())
                              or sha256(path) != owned[relative.as_posix()]):
            raise UpscalerError("helixsr_fg_conflict")


def _anr_sources(unpacked: Path, prefix: str) -> dict[str, Path]:
    """ANR's provider folder as OptiScaler 10 finds it: `custom/<provider>/dlssg/` next to OptiScaler.dll."""
    root = unpacked / catalog.ANR_PROVIDER
    if not (root / "dlssg" / "nvngx_dlssg.dll").is_file():
        raise UpscalerError("anr_layout")
    return {f"{prefix}custom/{catalog.ANR_PROVIDER}/{item.relative_to(root).as_posix()}": item
            for item in root.rglob("*") if item.is_file()}


def _wrote_ini(install: dict) -> None:
    """What Panel just left in OptiScaler.ini, so a report can tell a later rewrite (the game, OptiScaler's own
    menu, the user) from a setting Panel never saved."""
    written = diagnostics.ini_values(Path(install["target"]) / "OptiScaler.ini", install.get("edited"))
    install["ini_written"] = None if written.get("missing") else {"at": time.time(), "values": written}


def _clean_options(choice: dict, installed_options: dict | None = None) -> dict:
    quality = choice.get("quality")
    sharpness = choice.get("sharpness")
    release = (choice if installed_options is None else installed_options).get("optiscaler_release")
    return {
        **({"optiscaler_release": release} if release in catalog.OPTISCALER_RELEASES else {}),
        "quality": quality if quality in catalog.QUALITY_RATIOS else None,
        "sharpness": sharpness if sharpness in catalog.SHARPNESS else None,
        "fg": "on" if choice.get("fg") == "on" else "off",
        "fg_route": choice.get("fg_route") if choice.get("fg_route") in ("game", "optiscaler", skyrim.FG_ROUTE, *catalog.FG_ADDONS) else None,
        **({"fg_multiplier": choice.get("fg_multiplier") if type(choice.get("fg_multiplier")) is int and choice.get("fg_multiplier") in (2, 3, 4) else None}
           if "fg_multiplier" in choice else {}),
        "model": choice.get("model") if isinstance(choice.get("model"), str) and choice.get("model") else None,
        **({"vulkan_native": True} if choice.get("vulkan_native") is True else {}),
    }


def _skyrim_fg_enabled(choice: dict) -> bool:
    return choice.get("fg") == "on" and choice.get("fg_route") == skyrim.FG_ROUTE


def _image_overrides(install: dict, text: str) -> dict:
    if not install.get("image_overrides"):
        return {}
    return {key: value for key in image_settings.MANAGED_SHARPNESS_KEYS if (value := ini.read(text, key)) is not None}


def _model_ini(build, model, *, skyrim_upscaling: bool = False) -> dict[str, str]:
    values = catalog.model_overrides(build, model)
    if skyrim_upscaling and build and build.id == skyrim.FSR4_BUILD:
        values["FSR.Fsr4Model"] = "3" if values.get("FSR.Fsr4GpuSupport") == "4" else "auto"
    return values


def panel_ini(build, recipe, choice: dict, fg_plan, anr_files: bool = False, *,
              skyrim_upscaling: bool = False) -> dict[str, str]:
    """The OptiScaler.ini keys Panel owns for this install, in the order they are written."""
    recipe_ini = recipe.ini if recipe else {}
    if skyrim_upscaling and build.id != skyrim.FSR4_BUILD:
        # Keep the selected scaler's DX11 backend on builds that don't use Skyrim's FSR 4 bridge.
        recipe_ini = {key: value for key, value in recipe_ini.items() if key != "Upscalers.Dx11Upscaler"}
    return {
        **catalog.BASE_INI, **build.ini, **recipe_ini, **_option_overrides(choice),
        **({"Plugins.LoadAsiPlugins": "true"} if recipe and recipe.optipatcher else {}),
        **_model_ini(build, choice.get("model"), skyrim_upscaling=skyrim_upscaling),
        **catalog.fg_overrides(fg_plan, choice.get("fg") == "on" and (fg_plan or {}).get("source") != skyrim.FG_ROUTE,
                               anr_files, choice.get("fg_multiplier")),
    }


def _option_overrides(choice: dict, reset: bool = False) -> dict[str, str]:
    options = _clean_options(choice)
    overrides: dict[str, str] = {}
    ratio = catalog.QUALITY_RATIOS.get(options["quality"] or "")
    if ratio is not None:
        overrides["QualityOverrides.QualityRatioOverrideEnabled"] = "true"
        # DLAA is the game's native-AA mode: without it the chosen quality never applies there.
        for mode in ("DLAA", "UltraQuality", "Quality", "Balanced", "Performance", "UltraPerformance"):
            overrides[f"QualityOverrides.QualityRatio{mode}"] = f"{ratio:.2f}"
    else:
        overrides["QualityOverrides.QualityRatioOverrideEnabled"] = "false"
    sharpness = catalog.SHARPNESS.get(options["sharpness"] or "")
    if sharpness is not None:
        overrides["Sharpness.OverrideSharpness"] = "true"
        overrides["Sharpness.Sharpness"] = f"{sharpness:.2f}"
    elif reset or options["sharpness"] == "off":
        overrides["Sharpness.OverrideSharpness"] = "false"
    return overrides
