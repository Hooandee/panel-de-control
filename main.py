import asyncio
import contextlib
import copy
import glob
import importlib
import inspect
import json
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from collections import deque
from concurrent.futures import (
    CancelledError as FutureCancelledError,
    ThreadPoolExecutor,
    TimeoutError as FutureTimeoutError,
    wait as wait_futures,
)
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

import decky

# py_modules/ is on sys.path → import TOP-LEVEL (never `from py_modules.x import`).
# First plugin import: puts py_modules ahead of system packages with the same name.
import pdc_import_paths  # noqa: F401
import bytecode_cache
import auto_tdp
from auto_tdp_learning import AutoTdpLearningStore
import decky_socket_guard
import plugin_copies
import device_registry
import device_tree
import game_freeze
import theme_hltb
import theme_protondb
from gamescope_perf import GamescopePerf, sockets as gamescope_perf_sockets, supports_perf_stats as gamescope_supports_perf_stats
from user_session import UserSession, spawn_args
from pdc_platform.user_session import find_session
from gamescope_stats import GamescopeStats
import osinfo
import pdc_platform as platform_support
import journal
import game_force_close
import journal_context
import pulse
import steam_ui_runaway
import self_updater
import steam_class_map
import connect_client
import release_channels
import release_signature
import theme_access
import theme_keeps
import theme_activation
import theme_channels
import theme_class_translation
import theme_health
import theme_packages
import theme_remote
import theme_storage
import theme_transport
from version import read_version
from json_store import atomic_json_save
from accessories.jsaux_pixel import transport as pixel_transport
from accessories.jsaux_pixel.runtime import Runtime as PixelRuntime
from settings_store import SettingsStore
import theme_artwork
import theme_groups
from tdp import factory as tdp_factory
from tdp.backend import NullBackend
from tdp.diagnostics import run_operation as trace_tdp_operation
from tdp.extra_range import extra_tdp_max_ac, is_strix_halo, with_extra
from tdp.low_battery_hold import LOW_BATTERY_PERCENT, decide_hold
from tdp.measured_power import MeasuredLimitWatch
from tdp import powerstation as powerstation_conflict
from tdp import profile_writes
from tdp import steamos_manager as steamos_manager_conflict
from tdp.steam_download_mode import (
    SteamDownloadModeHold,
    download_mode_handles,
    read_download_mode_limit,
)
from fans.software_loop import jupiter_fan_control_active
from tdp import suggest as tdp_suggest
from tdp.reconcile import (
    CONFIRM_S,
    MIN_CORRECTION_S,
    ReconcileMemory,
    after_apply,
    build_targets,
    decide,
    rail_bounds,
)
from tdp.overshoot import (
    NUDGE,
    POLICY,
    HiddenOvershootMonitor,
    PlatformProfileWatch,
    nudged_target,
    read_platform_profiles,
)
from tdp.types import (
    TDP_REQUEST_MIN_W,
    RailReading,
    TdpLimits,
    TdpObservation,
    TdpResult,
)
from tdp_profiles import AUTO_RANGE_UNSET, ProfileStore
from power_ownership import OwnershipConflict, PowerOwnershipStore, validate_steam_settings
from power_presets import PowerPresetStore
from lifecycle import MIN_SUSPEND_S, LifecycleManager, read_on_ac, read_suspend_time
from fans.hwmon import FanReader, extract_apu_shared_temps, extract_cpu_gpu_temps
from fans import control as fan_control
from fans import legion_ec
from fans import oxp_ec
from fans import expose as fan_expose
from fans import gpd_recovery
from fans import presets as fan_presets
from fans import suggest as fan_suggest
import fan_curves
from fan_curves import FanCurveStore
from launch import tools as launch_tools
from launch import proton_caps
from launch import custom_vars as launch_custom_vars
from display.color_store import ColorStore, sanitize_calibration, sanitize_color
from display.gamescope import GamescopeColorBackend, run_gamescopectl
from display.oled_look import oled_look_for
from display.const import NATIVE as COLOR_NATIVE, FIELDS as COLOR_FIELDS, CALIBRATION as COLOR_CALIBRATION
from display.night_store import NightStore
from display.night import is_night_active
from display import presets as color_presets
from display.hdr import HdrBackend
from display.input_wake import InputWake
from display.screen_sleep import ScreenSleep
from gpu.clock import select_gpu_clock
from gpu.profiles import GpuProfileStore
from gpu.power_cap import AmdGpuPowerCap
from power.reader import PowerReader
from power.rapl import RaplPackagePower, package_energy_user_readable as rapl_user_readable
from desktop.mode import (
    effective_desktop_mode,
    migrate_desktop_defaults,
    normalize_desktop_settings,
    recognised_desktop_migration_pending,
)
from desktop.power import DesktopPowerCoordinator, handoff_cpu_ceiling_w
from desktop.fan_store import DesktopFanStore
from desktop.cpu_policy import DesktopCpuPolicy
from desktop.board_fans import BoardFanDriver
from fans.ps5_target import FIRMWARE_DEFAULT_C as PS5_FAN_DEFAULT_C, MIN_C as PS5_FAN_MIN_C, Ps5FanTarget, clamp_target
from ps5.console import Ps5Console
from ps5.firmware_io import FirmwareIo
from ps5.led import is_animated as ps5_led_animated
from ps5.thermal import THRESHOLD_DEFAULT_C as PS5_GUARD_DEFAULT_C, clamp_threshold
from battery.reader import BatteryReader
from battery.observation import observe_before_apply, worth_logging
from battery.charge_limit import (
    NullChargeLimit,
    SteamDeckChargeLimit,
    SysfsChargeLimit,
    select_charge_limit,
)
from audio.eq_store import EqStore
from audio.pipewire import PipeWireEq
from audio.profile_store import AudioProfileStore
from audio import presets as audio_presets
from audio import safe as audio_safe
from audio import tone as audio_tone
from cpu.info import read_cpu_info, read_cpu_model
from cpu.controls import CoreControl, SmtControl, select_boost
from cpu.gpd_win5 import GpdWin5Cores, GpdWin5Coordinator, select_core_control
from cpu.coordinator import CpuCoordinator, CpuCoordinatorResult
from cpu.frequency import NullCpuFrequency, select_cpu_frequency
from cpu.profiles import CpuProfileStore
from cpu.sleep_guard import SleepCoreGuard
from telemetry.store import TelemetryStore
from telemetry.sampler import TelemetrySampler
from controllers import detect as controller_detect
from controllers import hhd as controller_hhd
from controllers import conflict as controller_conflict
from controllers import factory as controller_factory
from controllers import legion_boot
from controllers import mute_key
from controllers.store import RemapStore
from controllers.dbus import IpDbus
from sysfs import read_int, read_str
from mangohud.store import HudStore
from mangohud import detect as mangohud_detect
from mangohud import config as mangohud_config
from mangohud import pdc_metrics as mangohud_pdc
from mangohud import ownership as mangohud_ownership
from mangohud.apply import apply_hud, clear_presets, reload_sessions
from mangohud.coordinator import HudClosed, HudCoordinator, HudStale
from mangohud.observations import TimedValue, fresh_value
from ambient.rpc import AmbientRpc
from hud_v2 import sensors as hud_v2_sensors
from hud_v2.rpc import HudV2Rpc
from steam_cleaner import SteamCleanerError, SteamCleanerService
from steam_cleaner.media import measure_screenshot_paths
from upscalers import UpscalerError, UpscalerService
from upscalers import diagnostics as upscaler_diagnostics
from upscalers import eclipse as upscaler_eclipse
from upscalers import game_session as upscaler_game_session
from upscalers import games as upscaler_games
from upscalers.lsfg import supports_model as lsfg_supports_model
from upscalers import user_mods as upscaler_mods
from upscalers.service import REPORT_BUDGET_S as UPSCALER_REPORT_BUDGET_S
from kiosk.controller import KioskController
from remote_access import RemoteAccess
from steam_inventory_compat import SteamInventoryCompat
from kiosk.rpc import plugin_dispatch, public_rpc_methods
from kiosk import steam_game as kiosk_steam_game
from kiosk import vitals as kiosk_vitals
from kiosk.bridge import READS as kiosk_bridge_reads, BridgeError, SteamBridge

# Report collector: the app slug (routes to the right GitHub repo, server-side) and the
# collector endpoint. The URL is set to the deployed Vercel service; overridable via
# env for testing. The plugin only POSTs here; it can never read a report back.
_REPORT_APP = "panel-de-control"
_REPORT_SERVICE_URL = os.environ.get(
    "PDC_REPORT_URL", "https://bug-collector-khaki.vercel.app/api/report"
)
_SUPPORT_SAMPLE_INTERVAL_S = 30
_SCREEN_LEASE_S = 15.0
_ECO_INPUT_POLL_S = 0.25
_ECO_INPUT_REPORT_S = 1.0
_ECO_RESCAN_S = 5.0
_SCREEN_WAKE_RETRY_S = 2.0
_ECO_INPUT_EVENT = "pdc_eco_input"
# Below the silence that turns the screen off, so a gamepad in use is never probed.
_ECO_SILENCE_CHECK_S = 20
_TDP_CHOICE_EVENT = "pdc_tdp_choice"
_RIVAL_REFRESH_S = 300.0
_HHD_TDP_POLL_S = 15.0
_HHD_TDP_MISSES = 3
# SteamOS writes its limit about 0.4 s after the setting changes, later on a busy machine.
_STEAM_RELEASE_S = 5.0
_POWER_BACK_RETRY_S = 30.0
_RESTART_S = 60.0
_SUPPORT_CONTEXT_INTERVAL_S = 900
_SUPPORT_AFTER_ACTION_S = 5
_ENGINE_UPDATE_DELAY_S = 60
_ENGINE_UPDATE_RETRY_S = 600
_ENGINE_UPDATE_MAX_RETRIES = 18
_ENGINE_RETRY_CODES = frozenset({"engine_network", "engine_metadata"})
_CHARGER_NOTICE_SNOOZE_S = 7 * 24 * 3600
_CHARGER_NOTICE_TTL_S = 24 * 3600
_STEAM_CLASS_BRIDGE_FIELDS: tuple[tuple[str, str, type], ...] = (
    ("clstamp", "clstamp", str),
    ("entries", "entries", int),
    ("aliases", "aliases", int),
    ("stable_clstamp", "stableClstamp", str),
    ("beta_clstamp", "betaClstamp", str),
    ("classes_seen", "classesSeen", int),
    ("classes_known", "classesKnown", int),
    ("covers_steam", "coversSteam", bool),
)

# Stable fields only: live readings would make every refresh look like a change.
# tests/test_journal_sections.py requires an entry for every section.
_SUPPORT_SECTIONS: dict[str, tuple[tuple[str, tuple[str, ...] | None], ...]] = {
    "power": (
        ("get_tdp_state", (
            "tdp_control_enabled", "backend", "firmware_mode", "boost_mode", "watts",
            "global_watts", "has_game_profile", "follows_global", "auto_config",
            "global_auto_config", "low_battery_hold.enabled", "charger_unstable.visible",
            "kernel_support.visible",
            "gpu_level", "global_gpu_level", "game_power_owner",
        )),
        ("get_tdp_conflict", ("hhd_present", "hhd_managing", "powerstation_active", "steamos_manager_active")),
    ),
    "system": (
        ("get_cpu_state", ("smt", "boost", "active_cores", "has_game_profile")),
        ("get_gpu_clock", ("manual", "configured_min", "configured_max", "status", "has_game_profile", "game_power_owner")),
        ("get_eco_state", ("enabled", "tdp_min_w", "screen_off", "screen_asleep")),
        ("get_battery_state", ("charge_limit",)),
        ("get_console_state", ("led.active", "guard.enabled", "guard.threshold", "guard.alarm", "guard.active")),
    ),
    "display": (
        ("get_color_state", (
            "active_preset", "saturation", "temperature", "contrast", "gamma", "hue", "black",
            "vibrance", "oled_look", "has_game_profile",
        )),
    ),
    "fans": (
        ("get_fan_curve_state", (
            "preset", "global_preset", "bias", "source", "experimental_enabled", "has_game_profile",
            "split", "split_available", "split_preset", "channels", "points_by_channel",
            "target_temp.target", "target_temp.other_controller", "backend_diagnostics",
            "board_fans.enabled", "board_fans.control_off", "board_fans.loaded",
            "board_fans.loaded_by_panel",
        )),
    ),
    "audio": (
        ("get_audio_state", ("enabled", "preset", "route", "bass", "loudness", "balance", "has_game_profile")),
    ),
    "mandos": (
        ("_safe_controller_config", ("manager", "manager_version", "buttons", "has_game_profile", "boot_recovery")),
    ),
    "hud": (
        ("get_hud_state", (
            "capability", "applyStatus", "conflict", "model.enabled", "model.layout",
            "model.position", "model.items", "unavailableMetrics",
        )),
        ("_support_hud_v2_state", None),
    ),
    "params": (("_support_launch_state", None),),
    "cleaner": (("_steam_cleaner_diagnostics", ("phase", "interrupted", "persistence_error")),),
    "upscalers": (("_support_upscalers_state", None),),
    "ambient": (("_support_ambient_state", None),),
    "accessories": (
        ("_accessories_report_state", (
            "supported", "present", "detected", "probe", "busy_by", "port", "bus_port", "strong_supply", "scene", "options", "showing",
            "brightness", "pwm", "power", "night", "night_active", "game_scene", "game_options", "alerts",
            "on_suspend", "suspended", "last_upload", "writes", "usb_driver", "handshake",
        )),
    ),
    "themes": (
        ("_theme_report_diagnostics", (
            "early_themes", "installed", "other_active_themes", "other_active_targets", "activation_phase",
            "activation_quarantined",
            "recent_failures", "health", "catalog", "channels",
        )),
        ("_support_custom_artwork", None),
        ("_support_duo_artwork", None),
        ("_support_vida_artwork", None),
        ("_support_theme_groups", None),
        ("_support_theme_storage", None),
        ("_support_steam_inventory", None),
        ("_support_steam_class_map", None),
    ),
    "settings": (("_support_settings_state", None),),
}

# How often the audio EQ watcher checks the active output route (headphones vs speakers)
# to re-apply the per-route curve with the QAM closed.
_AUDIO_POLL_S = 4
_AUDIO_RECHECK_S = 60
_OVERSHOOT_BACKENDS = frozenset(
    ("firmware-attr:asus-armoury", "firmware-attr:lenovo-wmi-other")
)
_OVERSHOOT_VIEW_STALE_S = 10.0
_MEASURED_REASSERTS = 1
_MEASURED_SOURCE_RECHECK_S = 60.0
_MEASURED_EXTERNAL_HOLD_S = 60.0
_TAKE_CONTROL_ATTEMPTS = 4
_PROFILE_REASSERT_BACKENDS = frozenset(("firmware-attr:asus-armoury",))
_LOW_BATTERY_WATCH_S = 60.0
_UNDONE_RETRY_S = 5.0
_UNDONE_RETRY_MAX_S = 300.0
_AUDIO_RETRY_MAX_S = 60
_NIGHT_TICK_S = 30  # how often the night-mode clock checks for a schedule-edge crossing
_THEME_SHUTDOWN_TIMEOUT_S = 2.0
_SHUTDOWN_DRAIN_TIMEOUT_S = 0.4  # Leave most of Decky's five-second grace for hardware handoff.
bytecode_cache.keep_main(sys._getframe().f_code, __file__)
_DECKY_SOCKET_GUARD = decky_socket_guard.install(log=decky.logger)
_RPC_CONTEXT_UNSET = object()
_monotonic = time.monotonic
_HUD_OBSERVATION_MAX_AGE_S = 3.0
_MIN_HUD_REFRESH_S = 1.0
# Every value refresh is a mangohudctl reload, and mangoapp re-parses its whole config
# on a control thread while the render thread draws it. Continuous sensor readings
# (power draw, fan speed, battery) are therefore republished far less often than
# applied state (TDP, profile, toggles) or a reading that just became available.
_MIN_HUD_SENSOR_REFRESH_S = 10.0
_HUD_SENSOR_METRICS = frozenset((
    "pdc_power", "pdc_fan_rpm", "pdc_bat_power", "pdc_bat_time",
))
_HUD_REDETECT_S = 15.0
_HUD_UNOBSERVED_BACKOFF_S = 60.0
_HUD_BATTERY_METRICS = frozenset(("pdc_bat_health", "pdc_bat_power", "pdc_bat_time"))
_HUD_RELOAD_MAX_ATTEMPTS = 4
_TDP_BACKEND_REPROBE_S = 30.0
_TDP_STORAGE_MIGRATION_RETRY_S = 30.0
_AUTO_APPLY_RETRY_DELAYS_S = (2.0, 8.0, 30.0)
_PS5_RIVAL_PLUGINS = ("PS5 Hardware Control",)
_PS5_RIVAL_RECHECK_S = 60.0
_PS5_CONSOLE_TICK_S = 3.0
# Firmware light animations play once; replay them so they keep moving.
_PS5_LED_REPLAY_S = 6.0
_PS5_LED_RETRY_MAX_S = 300.0
_PS5_GPU_SAMPLE_S = 30.0
_PS5_GPU_LOG_GAP_S = 600.0
_CHARGE_LIMIT_VERIFY_DELAYS = (2.0, 8.0, 20.0)
_FULL_CHARGE_ONCE_SECONDS = 24 * 60 * 60
_FULL_CHARGE_ONCE_POLL_S = 30.0
_ROG_CHARGE_LIMIT_PROFILES = frozenset({
    "rog_ally",
    "rog_ally_x",
    "rog_xbox_ally",
    "rog_xbox_ally_x",
    "rog_xbox_ally_x20",
})
# After a resume: pulse samples every 2 s and marks each re-apply step for this long.
_RESUME_WINDOW_S = 60.0
# Switching cores off or pinning the GPU clock seconds after a resume can freeze the
# machine; both wait this long after waking.
_RESUME_HOLD_S = 30.0

_STEAM_DECK_PROFILES = frozenset({
    "steam_deck_lcd",
    "steam_deck_oled",
})

# A TDP change the user makes here wins over Steam's download mode.
_USER_TDP_REASONS = frozenset({
    "manual-watts", "manual-levels", "preset", "boost-mode", "firmware-mode",
    "follow-global", "auto-toggle", "take-control", "control-enabled",
    "battery-ceiling", "cooler-ceiling", "experimental-ac-ceiling",
    "low-battery-hold-toggle", "low-battery-hold-toggle-off",
    "manual-gpu-link", "manual-gpu-level", "manual-auto-restore", "auto-config",
    "firmware-mode-rollback",
})

_FAN_CURVE_WAIT_S = 5.0
_FAN_CURVE_MAX_WAIT_S = 300.0
_FAN_CURVE_LOST_AGAIN_S = 600.0

# "custom" = our TDP owns the rails, vs a named platform_profile mode.
_CUSTOM_MODE = "custom"
_STABLE_THEME_VERSION = re.compile(
    r"^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)$"
)
_SAFE_THEME_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_OFFICIAL_THEME_CHANNEL = theme_remote.OfficialThemeChannel(
    pages_base_url="https://hooandee.github.io/panel-de-control",
    catalog_path="themes/v1/catalog.json",
)
_THEME_CATALOG_CACHE_FILE = "theme-catalog-cache.json"
_THEME_EARLY_CACHE_FILE = "theme-early-cache.json"
_THEME_CHANNELS_FILE = "theme-channels.json"
_THEME_RELEASES_FILE = "theme-releases.json"
_CONNECT_ORIGIN = "https://connect.hooandee.dev"
_CONNECT_SECOND_ORIGIN = "https://link.hooandee.dev"
_CONNECT_LINK_ENDS = frozenset({"cancelled", "closed", "gone", "expired", "failed"})
_CONNECT_SESSION_FILE = "connect-session.json"
_THEME_ACCESS_FILE = "theme-access.json"
_THEME_KEEPS_FILE = "theme-keeps.json"
_THEME_COPIES_DIR = "theme-copies"
_THEME_EXTENSION_RECEIPTS_FILE = "theme-extension-receipts.json"
_THEME_STORAGE_DIR = "theme-storage"
_THEME_EARLY_INSTALLS_FILE = "theme-early-installs.json"
_THEME_ACTIVATION_RECOVERY_FILE = "theme-activation-recovery.json"
_THEME_FAILURE_OPERATIONS = frozenset({
    "recovering", "installing", "uninstalling", "activating", "deactivating", "saving",
    "cleaning", "restoring",
})
_THEME_FAILURE_CODE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
# CSS Loader's own target categories; anything else a theme author typed is counted as "other".
_THEME_TARGETS = frozenset({
    "system-wide", "home", "library", "store", "keyboard", "preset", "snippet", "background",
    "font", "fonts", "desktop", "hero", "friends", "settings", "quick access", "downloads",
    "lock screen", "notifications", "game page", "other",
})
_THEME_FAILURE_MESSAGE_CHARS = 240
_THEME_FAILURE_HISTORY = 5
_UI_DIAGNOSTIC_AREA = re.compile(r"^(cleaner|proton|media|frontend|themes)$")
_UI_DIAGNOSTIC_HISTORY = 20
_UI_EVENT_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_THEME_FOLDER_SCAN_LIMIT = 200
_THEME_MANIFEST_SCAN_BYTES = 256 * 1024


_THEME_PACKAGE_REASON = re.compile(r"[A-Za-z][A-Za-z ,'-]{2,79}")


def _theme_package_reason(error: Exception) -> str:
    """The package check's fixed sentence, cut before any detail such as a file name."""
    text = str(error).split(":", 1)[0].strip()
    return text if _THEME_PACKAGE_REASON.fullmatch(text) else ""


@dataclass(frozen=True)
class _TdpCommand:
    generation: int
    backend: object
    reason: str
    logical_requested: dict
    requested: dict
    safe_bounds: dict
    primary_rail: str
    on_ac: bool
    auto_tdp: bool
    ppt_probe_pending: bool
    gpu_level: int | None = None


@dataclass(frozen=True)
class _ChargeLimitProbe:
    backend: str
    reason: Literal[
        "matched",
        "backend_recovered",
        "no_candidate",
        "wrong_class",
        "unreadable",
        "write_rejected",
        "confirmation_failed",
        "stale",
    ]
    readback: int | None = None
    confirmed: int | None = None
    write_attempted: bool = False

    @property
    def ok(self) -> bool:
        return self.reason in ("matched", "backend_recovered")

    @property
    def observed(self) -> int | None:
        return self.confirmed if self.confirmed is not None else self.readback

    @property
    def action(self) -> Literal["hold", "write", "unavailable"]:
        if self.write_attempted:
            return "write"
        return "hold" if self.ok else "unavailable"


def _now_minutes() -> int:
    t = datetime.now()
    return t.hour * 60 + t.minute


_KIOSK_STOP_TIMEOUT_S = 1.5
# The kiosk polls for frame rate; without a poll for this long, the gamescope reader is
# released again unless Auto-TDP still needs it.
_KIOSK_FPS_HOLD_S = 10.0


async def _emit_to_frontend(event: str, *args) -> None:
    emit = getattr(decky, "emit", None)
    if emit is None:
        raise BridgeError("unsupported")
    await emit(event, *args)


def _remote_access_journal(level: str, event: str, **fields) -> None:
    diary = journal.active
    if diary is not None:
        diary.write(level, "remote_access", event, **fields)


def _plugin_dir() -> str:
    return getattr(decky, "DECKY_PLUGIN_DIR", "") or os.path.dirname(os.path.abspath(__file__))


def _current_boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id") as source:
            return source.read().strip() or None
    except OSError:
        return None


def _rail_live_max(observation, surface):
    """Live maxima of all three rails, or None: a partial reading is unknown."""
    rails = (getattr(observation, "surfaces", None) or {}).get(surface, {})
    maxima = {
        rail: int(reading.max_w)
        for rail in ("pl1", "pl2", "pl3")
        if (reading := rails.get(rail)) is not None and reading.max_w is not None
    }
    return maxima if len(maxima) == 3 else None


def _user_home() -> str:
    return getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")


_UPSCALERS_LOCK = threading.Lock()


def _snapshot_partial(partial: dict) -> dict:
    """What the upscaler report read before its wait ran out; the reading thread may still be adding to it."""
    snapshot = dict(partial)
    if isinstance(snapshot.get("games"), list):
        snapshot["games"] = list(snapshot["games"])
    return snapshot


def _upscalers_journal(level: str, event: str, **fields) -> None:
    diary = journal.active
    if diary is not None:
        diary.write(level, "upscalers", event, **fields)


def _kiosk_journal(level: str, event: str, **fields) -> None:
    diary = journal.active
    if diary is not None:
        diary.write(level, "kiosk", event, **fields)


_PIXEL_BUILD_LOCK = threading.Lock()


def _accessories_journal(level: str, event: str, **fields) -> None:
    diary = journal.active
    if diary is not None:
        diary.write(level, "accessories", event, **fields)


DEFAULTS = {
    # Unit of the saved power values: "W" on PC, "level" on ARM.
    "tdp_unit": "W",
    "kiosk_enabled": False,
    "kiosk_brightness": None,
    "duo_artwork": {},
    "vida_artwork": {},
    "developer_options": False,
    "remote_access_enabled": False,
    # Persisted settings keys go here; SettingsStore merges these over stored values.
    # (Per-game TDP profiles live in their own store, tdp_profiles.py.)
    # One-time-migration flags: SettingsStore drops keys not in DEFAULTS, so these MUST
    # be declared here or the migration re-runs every load and clobbers the new stores.
    "_potencia_scope_migrated": False,
    "_deck_ppt_scope_migrated": False,
    "_cpu_scope_migrated": False,
    "_gpu_scope_migrated": False,
    "_hdr_scope_migrated": False,
    "_desktop_defaults_migrated": False,
    # Manual opt-in for generic Linux desktops. Validated desktop hardware such as
    # Fremont enables the topology automatically, but still starts in pass-through.
    "desktop_mode_enabled": False,
    "_desktop_pc_seeded": False,
    "_desktop_pc_prev_tdp_control": None,
    "desktop_power_mode": "free",
    "desktop_cpu_w": 23,
    "desktop_gpu_w": 80,
    "desktop_prev_tdp_control": None,
    "desktop_power_handoff": None,
    "steam_slider_loans": {},
    "fremont_fan_handoff_pending": False,
    "auto_tdp": False,
    # Learn from usage (local-only telemetry powering fan-curve suggestions). Opt-out:
    # when False the sampler never runs — nothing is read or written during play.
    "telemetry_enabled": True,
    # Opt-in: raise the on-battery TDP ceiling to the firmware/charger max. Default
    # off (we cap battery below the firmware max for battery life); the user accepts
    # the drain when enabling. The firmware itself allows the same max either way.
    "unlock_battery_max": False,
    "cooler_boost": False,
    "experimental_tdp_unlock": False,
    # Master switch: when False we stop writing the TDP rails and Potencia drops to
    # monitor-only, handing TDP to another tool.
    "tdp_control_enabled": True,
    "low_battery_tdp_hold": False,
    # Modules the user turned off in the customization editor (generic ids only;
    # power/learning are folded from tdp_control_enabled/telemetry_enabled).
    "disabled_modules": [],
    # One-time notices (SettingsStore drops keys not in DEFAULTS).
    "seen_tdp_conflict_takeover": False,
    "hide_tdp_steamos_card": False,
    "seen_autotdp_notice": False,
    "charger_notice_dismissed_at": None,
    "kernel_support_notice_dismissed": False,
    # HHD's tdp_enable saved when we take control, to restore later. None = never took it.
    "hhd_tdp_prev": None,
    # Unload hands TDP back to HHD, so the player's choice of Panel is kept apart.
    "hhd_tdp_takeover": False,
    "steamdeck_ppt_previous": None,
    "cpu_managed": False,
    # HDR output on/off (only meaningful on HDR-capable panels — see device.hdr).
    "hdr_enabled": False,
    # Battery charge limit: when enabled, cap charging at `charge_limit_percent`
    # (protects battery longevity). Disabled → firmware default (100%).
    "charge_limit_enabled": False,
    "charge_limit_percent": 80,
    "charge_limit_chosen": None,
    # Turned off in Panel and not confirmed yet. Only then is an on/off limit written off.
    "charge_limit_off_pending": False,
    "low_battery_hold_latched_boot": None,
    "charge_limit_full_once_until": None,
    "charge_limit_full_once_restore_pending": False,
    # CPU controls default to full performance (SMT + boost on) — the stock state.
    "smt_enabled": True,
    "boost_enabled": True,
    # Active physical cores. None = all cores (stock); an int caps the count.
    "active_cores": None,
    # GPU clock window (MHz). manual=False → leave the GPU on auto (we don't touch
    # it); True → pin/limit to [min,max]. min/max None until the user sets them.
    "gpu_clock_manual": False,
    "gpu_clock_min": None,
    "gpu_clock_max": None,
    "gpu_handoff_pending": False,
    "cpu_frequency_handoff": None,
    # Download mode (low power while a game downloads unattended): TDP→min, boost
    # off, ambient screen dim. `eco_brightness` = the pre-eco brightness % to wake
    # back to. Both restored/derived on exit; eco_enabled is a pure override.
    "eco_enabled": False,
    "eco_brightness": 40,
    # Opt-in experimental fan control on devices whose only channel is an unofficial
    # EC interface (Legion Go S). Default off → read-only monitor; on → EC curve
    # control with the RPM cap + temp guardian harness. The user accepts the risk.
    "fan_experimental": False,
    "board_fan_driver": False,
    "board_fan_module": None,
    "board_fan_control_off": False,
    "fan_release_pending": False,
    # PlayStation 5 fan target (°C) for the firmware autoservo; None = untouched.
    "ps5_fan_target_c": None,
    # PlayStation 5 light preset (None = untouched) and thermal guard / overheat beep.
    "ps5_led_preset": None,
    "ps5_guard_enabled": True,
    "ps5_guard_threshold": PS5_GUARD_DEFAULT_C,
    "ps5_alarm_enabled": False,
    # Set while the thermal guard holds the fan, so a crash cannot leave it pinned.
    "ps5_guard_holding": False,
    # Firmware performance mode (Legion Go original). "custom" = our TDP; a named mode
    # hands power+fan+LED to the firmware. Device-global; ignored where unsupported.
    "firmware_mode": "custom",
    # Audio EQ (Sonido): opt-in. Off = we never create the PipeWire EQ sink, audio is
    # untouched. On → the effective per-route/per-game curve is applied. The curves
    # themselves live in their own store (audio.json).
    "audio_eq_enabled": False,
    # Frontend UI preferences, mirrored here so they survive a reboot (the
    # frontend's localStorage cache does not). Opaque string map.
    "ui_prefs": {},
    # Launch-options pill usage counts ({pill_id: times applied}) → the editor
    # surfaces the ones you use most. Durable so it survives a reboot.
    "launch_usage": {},
    # User-defined launch variables (env NAME=VALUE / game args), reusable across
    # games. The library is global; the on/off is per-game (in Steam's string).
    "custom_launch_vars": [],
    "hud_managed_path": None,
}


class _HealthInbox:
    """One bounded worker-to-loop handoff per consent period."""

    def __init__(self, drain):
        self.loop = asyncio.get_running_loop()
        self.drain = drain
        self.lock = threading.Lock()
        self.pending = []

    def post(self, signal, event="health_signal"):
        with self.lock:
            if len(self.pending) >= 32 or (self.pending and self.pending[-1][:2] == (signal, event)):
                return
            self.pending.append((signal, event, time.time()))
            if len(self.pending) == 1:
                try:
                    self.loop.call_soon_threadsafe(self.drain, self)
                except RuntimeError:
                    self.pending.clear()


def _power_source() -> str:
    return "charger" if read_on_ac() else "battery"


def _machine_id() -> str:
    return "/".join(read_str(f"/sys/class/dmi/id/{field}") or "" for field in ("sys_vendor", "product_name", "board_name"))


class Plugin(AmbientRpc, HudV2Rpc):
    _analytics_disabled = False
    _tdp_yielded = False
    _tdp_chosen_at = {}
    _tdp_own_since = {}
    _hhd_retaken = False
    _steam_releasing = False
    _steam_release_max = None
    _power_unread = False
    _panel_left = None
    _mute_key = None
    _fan_curve_restored_at = float("-inf")
    _fan_curve_retry_at = 0.0
    _fan_curve_wait_s = _FAN_CURVE_WAIT_S
    _fan_curve_profile_writes = 0
    _fan_curve_owed = False  # dropped and not written again yet
    _panel_shown = None  # the power source where the chip has already shown Panel's watts
    _gpu_window_written = None
    _hhd_tdp_managed = False
    _hhd_tdp_due_at = 0.0
    _hhd_tdp_misses = 0
    _analytics_allowed = None
    _analytics_pending_disable = False
    _analytics_setting_lock = None
    _analytics_loop = None
    _health_inbox = None
    _analytics_start = None
    _health_timer = None
    _health_pending = None
    _deferred_analytics = None
    _tdp_alert = None
    _analytics_task: asyncio.Task | None = None
    _product_analytics = None

    # Re-fit + re-apply the learned fan curve every this-many collected in-game
    # samples. The sampler ticks every 5 s only while in-game, so 360 × 5 s ≈ 30 min
    # of ACTUAL play — matching the telemetry histogram's ~30 min decay half-life so
    # the curve tracks the current thermal "zone" without explicit zone detection.
    _REAPPLY_EVERY_TICKS = 360

    # Calibration preview auto-reverts to the saved value after this many seconds
    # unless the user confirms — the "changing screen resolution" safety pattern.
    _COLOR_REVERT_SECS = 15

    # Lazy, idempotent init called at the top of EVERY RPC method and _main.
    # RPC can be invoked before _main finishes; without this, methods AttributeError
    # on a half-built instance and the UI hangs on its spinner.
    def _init(self) -> None:
        if getattr(self, "_ready", False):
            return
        self._store = SettingsStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "state.json")
        )
        self._device = device_registry.detect()
        defaults = DEFAULTS
        legacy_flip_settings = {}
        if self._capped_ryzenadj_max() is not None:
            legacy_flip_settings = {
                "flip_ds_tdp_control_enabled": "tdp_control_enabled",
                "flip_ds_low_battery_tdp_hold": "low_battery_tdp_hold",
            }
            defaults = {**DEFAULTS, **dict.fromkeys(legacy_flip_settings)}
        self._settings = self._store.load(defaults)
        migrated_flip_settings = False
        for legacy, setting in legacy_flip_settings.items():
            value = self._settings.pop(legacy)
            if isinstance(value, bool):
                self._settings[setting] = value
                migrated_flip_settings = True
        self._kiosk = KioskController(
            plugin_dispatch(self),
            public_rpc_methods(self),
            journal=_kiosk_journal,
            enabled=bool(self._settings.get("kiosk_enabled")),
            art=lambda appid, kind: kiosk_steam_game.art_file(_user_home(), appid, kind),
            brightness=self._settings.get("kiosk_brightness"),
        )
        self._kiosk_bridge = SteamBridge(_emit_to_frontend)
        self._remote_access = RemoteAccess(
            _plugin_dir(),
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "remote-access"),
            _remote_access_journal,
            login_user=getattr(decky, "DECKY_USER", None),
        )
        self._kiosk_fps_at = None
        self._os_id = osinfo.read_os_id()
        self._os_name = osinfo.read_os_name()
        self._platform = platform_support.describe(self._os_id)
        self._hhd_tdp_client = platform_support.select_hhd_tdp_client(
            self._os_id,
            controller_hhd,
        )
        self._tdp_external_owner = None if self._os_id == "anatase" else False
        desktop_settings_changed = normalize_desktop_settings(self._settings)
        low_battery_setting_changed = not isinstance(
            self._settings.get("low_battery_tdp_hold"),
            bool,
        )
        if low_battery_setting_changed:
            self._settings["low_battery_tdp_hold"] = False
        self._desktop_recognition_migration_pending = (
            not self._monitor_only_power_fans()
            and recognised_desktop_migration_pending(self._settings, self._device)
        )
        self._desktop_recognition_migration_last_attempt = float("-inf")
        self._desktop_recognition_migration_last_failure = None
        if (
            migrate_desktop_defaults(self._settings, self._device)
            or migrated_flip_settings
            or desktop_settings_changed
            or low_battery_setting_changed
        ):
            self._store.save(self._settings)
        self._tdp_profiles = ProfileStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "tdp_profiles.json"),
            default_watts=self._device.tdp_default or 15,
            legacy_auto_key="flip_ds_auto_tdp" if self._capped_ryzenadj_max() is not None else None,
            machine=_machine_id(),
            on_late_read=self._recall_tdp_moments,
        )
        self._tdp_chosen_at, self._tdp_own_since = {}, {}
        self._power_ownership = PowerOwnershipStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "power_ownership.json")
        )
        self._auto_learning = AutoTdpLearningStore(
            os.path.join(
                decky.DECKY_PLUGIN_SETTINGS_DIR,
                "auto_tdp_learning.json",
            ),
            required_samples=6,
        )
        self._power_presets = PowerPresetStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "power_presets.json"))
        # One-time migration: auto-TDP and GPU clock used to be flat global settings.
        # Seed them into the global Potencia profile so they take part in per-game scope.
        if not self._settings.get("_potencia_scope_migrated"):
            if self._settings.get("auto_tdp"):
                self._tdp_profiles.set_auto_tdp("global", True)
            if self._settings.get("gpu_clock_manual"):
                self._tdp_profiles.set_gpu_clock(
                    "global", True,
                    self._settings.get("gpu_clock_min") or 0,
                    self._settings.get("gpu_clock_max") or 0)
            self._settings["_potencia_scope_migrated"] = True
            self._store.save(self._settings)
        self._gpu_profiles = GpuProfileStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "gpu_profiles.json")
        )
        if not self._settings.get("_gpu_scope_migrated"):
            legacy_global = self._tdp_profiles.gpu_clock(None)
            if legacy_global.get("manual"):
                self._gpu_profiles.set_clock(
                    "global", True, legacy_global.get("min"), legacy_global.get("max")
                )
            for appid in self._tdp_profiles.list_games():
                legacy_profile = self._tdp_profiles.game_profile(appid) or {}
                legacy_gpu = legacy_profile.get("gpu")
                if not isinstance(legacy_gpu, dict):
                    if (
                        not self._tdp_profiles.is_following_global(appid)
                        and not self._gpu_profiles.has_game(appid)
                    ):
                        self._gpu_profiles.set_clock(
                            "game", False, 0, 0, appid=appid
                        )
                    continue
                self._gpu_profiles.set_clock(
                    "game",
                    bool(legacy_gpu.get("manual")),
                    legacy_gpu.get("min") or 0,
                    legacy_gpu.get("max") or 0,
                    appid=appid,
                )
                if self._tdp_profiles.is_following_global(appid):
                    self._gpu_profiles.set_follow_global(appid, True)
            self._tdp_profiles.drop_legacy_gpu_clocks()
            self._settings["_gpu_scope_migrated"] = True
            self._store.save(self._settings)
        self._tdp_backend = tdp_factory.select_backend(
            self._device,
            os_id=self._os_id,
            desktop_ceiling_hint_w=handoff_cpu_ceiling_w(
                self._settings.get("desktop_power_handoff")),
        )
        self._reset_power_values_on_unit_change()
        self._low_battery_hold_backend = (
            tdp_factory.select_low_battery_hold_backend(self._device)
        )
        self._low_battery_hold_last_write_at = None
        self._low_battery_watch_at = 0.0
        self._low_battery_below = None
        self._battery_charge_low = False
        self._low_battery_hold_cached_reassert_s = None
        self._low_battery_hold_last_failure = None
        self._primary_tdp_live_max_seen = None
        self._tdp_rewrite_after_hold_release = False
        self._low_battery_hold_recovery_pending = bool(
            getattr(self._low_battery_hold_backend, "safety_locked", False)
        )
        self._steamdeck_ppt_history = deque(maxlen=32)
        self._steamdeck_ppt_last_failure = None
        self._steamdeck_ppt_recovery_blocked = False
        if (
            self._device.key in _STEAM_DECK_PROFILES
            and not self._settings.get("_deck_ppt_scope_migrated")
        ):
            self._tdp_profiles.migrate_deck_ppt_stable()
            self._settings["_deck_ppt_scope_migrated"] = True
            self._store.save(self._settings)
        self._gpu_power_cap = AmdGpuPowerCap(device_key=self._device.key)
        self._desktop_power = DesktopPowerCoordinator(
            self._tdp_backend,
            self._gpu_power_cap,
            DesktopCpuPolicy(),
            persisted_state=self._settings.get("desktop_power_handoff"),
            persist_state=self._persist_desktop_power_state,
            device_key=self._device.key,
            firmware_relative=self._device.key == "desktop_pc",
            legacy_device_keys=(
                {"generic"}
                if self._desktop_recognition_migration_pending
                else None
            ),
        )
        self._capped_tdp_owner_confirmed = False
        self._powerstation_detector = powerstation_conflict.Detector()
        self._steamos_manager_detector = steamos_manager_conflict.Detector(self._run_capture)
        self._tdp_profile_sanitize_pending = False
        self._tdp_profile_sanitize_max = None
        self._tdp_storage_migration_retry_at = 0.0
        # Preserve durable intent while a dynamic hardware ceiling is unreadable.
        if not self._monitor_only_power_fans():
            _lim = self._profile_storage_limits()
            if _lim is None:
                self._tdp_profile_sanitize_pending = True
                self._tdp_storage_migration_retry_at = (
                    _monotonic() + _TDP_STORAGE_MIGRATION_RETRY_S
                )
            else:
                self._sanitize_tdp_profiles(self._tdp_request_min(), _lim.max_ac_w)
        # Which daemon owns the controller (HHD / InputPlumber / none). Detected
        # once — the resident daemon doesn't change at runtime. Probe never raises.
        self._controller = controller_detect.detect()
        # Cooperative controller remap: per-scope overrides store (global + per-game,
        # InputPlumber only — we own its remap) + the busctl dbus driver, both owned by
        # the InputPlumber backend. The factory picks ONE backend (HHD REST / IP dbus /
        # none). `_last_controller_overrides` gates the game-change re-apply so we only
        # touch the daemon when the effective profile actually changes.
        self._controller_backend = controller_factory.select_controller_backend(
            self._controller,
            RemapStore(os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR,
                                    "deck_paddles.json" if self._device.key in ("steam_deck_oled", "steam_deck_lcd")
                                    else "controller_remap.json")),
            IpDbus(event_cb=self._log_controller_event, version=self._controller.get("version")),
            self._device,
        )
        self._controller_action_inflight = False
        self._last_controller_overrides = None
        self._fan_reader = FanReader(
            desktop=self._desktop_mode_on(), device_key=self._device.key)
        # temp_fn feeds the software-loop backends (Steam Deck / Legion Go 2) the
        # live driving temp; hardware-curve backends (ASUS/MSI) ignore it.
        self._fan_ctrl = self._select_fan_backend()
        board_module = self._settings.get("board_fan_module")
        self._board_fans = (
            BoardFanDriver(owned=(board_module,) if isinstance(board_module, str) else ())
            if self._device.key == "desktop_pc" else None
        )
        ps5_io = FirmwareIo() if self._device.key == "playstation_5" else None
        self._ps5_fan = Ps5FanTarget(io=ps5_io) if ps5_io else None
        self._ps5_console = Ps5Console(io=ps5_io) if ps5_io else None
        self._ps5_console_task = None
        self._ps5_led_replayed_at = 0.0
        self._ps5_gpu_sampled_at = 0.0
        self._ps5_guard_release_pending = False
        self._ps5_led_retry_at = 0.0
        self._ps5_led_attempts = 0
        self._ps5_gpu_logged_at = -_PS5_GPU_LOG_GAP_S
        self._ps5_gpu_limit = {"samples": 0, "over_limit": 0, "last_over": None}
        # True only on a device with an opt-in experimental EC fan channel (Legion
        # Go S / OneXPlayer Apex). DMI-only check (no EC I/O) → the UI shows the
        # experimental toggle.
        try:
            self._fan_experimental_available = any(
                b.eligible for b in fan_control.experimental_ec_backends(root="/"))
        except Exception:  # noqa: BLE001 — availability probe must never break load
            self._fan_experimental_available = False
        # MSI Claw only: the firmware fan curve is read-only-legible in the EC even
        # though the write backend is unsupported. Surface it as an informational
        # curve. Other devices get None (no EC dependency).
        self._ec_curve = fan_control.select_firmware_curve_reader(self._device)
        # Read-only EC RPM fallback for kernels whose driver publishes no hwmon fan node.
        self._ec_rpm = legion_ec.select_legion_rpm_reader(self._device)
        self._fan_curves = FanCurveStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "fan_curves.json")
        )
        self._fan_apply_confirmed = False
        self._desktop_fans = DesktopFanStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "desktop_fans.json")
        )
        self._color = ColorStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "color.json")
        )
        # One-time migration: HDR on/off used to be a flat global setting; fold it into
        # the global color profile so it participates in per-game scope.
        if not self._settings.get("_hdr_scope_migrated"):
            if self._settings.get("hdr_enabled"):
                self._color.set_hdr("global", True)
            self._settings["_hdr_scope_migrated"] = True
            self._store.save(self._settings)
        # Intel/Xe needs gamescope composition forced for a color look to show in-game
        # (the LUT isn't carried by the HW color pipeline as it is on AMD); ARM display
        # controllers keep the same forced path until their plane pipeline is proven.
        self._color_backend = GamescopeColorBackend(
            force_composite=(self._device.vendor == "intel" or self._device.arch == "arm")
        )
        decky.logger.info(
            "color: supported=%s (%s)",
            self._color_backend.supported, self._color_backend.probe_detail,
        )
        # Sonido: system audio EQ. Per-game + per output route (speaker/headphone),
        # applied via a PipeWire filter-chain sink. Opt-in — the sink is only created
        # when audio_eq_enabled. Backend is probe-gated (UI hidden without PipeWire).
        self._audio_eq = EqStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "audio.json")
        )
        self._audio = PipeWireEq(name=self._device.display_name)
        self._audio_profiles = AudioProfileStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "audio_profiles.json")
        )
        # Calibration safety: a change previews live but auto-reverts to the saved
        # value after _COLOR_REVERT_SECS unless confirmed (so a mis-drag to an
        # illegible screen self-heals even if the QAM closes). None = nothing pending.
        self._color_preview = None
        self._color_preview_target = None
        self._color_revert_task = None
        self._color_revert_deadline = None
        # Night mode: a scheduled warm shift on top of the calibration; _night_loop
        # re-applies on a schedule edge so it works with the QAM closed.
        self._night = NightStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "night.json")
        )
        self._night_task = None
        self._night_applied = False
        # Bounded startup task that re-asserts the display look once gamescope is ready.
        self._display_wait_task = None
        # HDR output on/off (gamescope). State lives in settings (hdr_enabled); gated to
        # HDR-capable panels with gamescope.
        self._hdr_backend = HdrBackend(run_gamescopectl)
        self._hdr_lock = threading.Lock()
        self._screen_sleep = ScreenSleep()
        self._input_wake = InputWake()
        self._screen_lease_at = 0.0
        self._screen_lock = asyncio.Lock()
        self._screen_want = False
        self._eco_watch_task = None
        self._eco_input_at = 0.0
        self._eco_hears_gamepad = False
        # In-game performance overlay (MangoHud). Single global model; applied by
        # writing ~/.config/MangoHud/presets.conf, which Steam reads per overlay level.
        self._hud = HudStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "hud.json")
        )
        self._hud_home = (
            getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        )
        try:
            hud_home_stat = os.stat(self._hud_home)
            self._hud_owner = (hud_home_stat.st_uid, hud_home_stat.st_gid)
        except OSError:
            self._hud_owner = None
        self._hud_managed_path = self._trusted_hud_path(
            self._settings.get("hud_managed_path")
        )
        self._power_reader = PowerReader()
        self._rapl_power = RaplPackagePower()
        self._gamescope_stats = GamescopeStats()
        self._gamescope_perf = GamescopePerf(
            app_id=self._gamescope_focus_app,
            skip_connectors=lambda: {c} if (c := self._kiosk.secondary_connector()) else set(),
            env=controller_detect.clean_env,
            wrap=self._native_frame_helper,
            retain_s=10.0,
        )
        self._auto_stats_reader_active = False
        self._hud_v2_cpu_lock = threading.Lock()
        self._battery = BatteryReader()
        self._charge_limit = select_charge_limit(self._device)
        self._follow_system_charge_limit()
        self._charge_limit_last_apply = None
        self._charge_limit_failures = 0
        self._charge_limit_verify_delays = _CHARGE_LIMIT_VERIFY_DELAYS
        self._charge_limit_generation = 0
        self._charge_limit_resume_current = None
        self._charge_limit_reconcile_task = None
        self._charge_limit_apply_tasks = set()
        self._charge_limit_candidate = None
        self._charge_limit_full_once_task = None
        self._charge_limit_full_once_status = (
            "pending"
            if self._charge_limit_full_once_deadline() is not None
            else "inactive"
        )
        self._charge_limit_history = deque(maxlen=8)
        self._charge_limit_reconciliation = {
            "generation": 0,
            "trigger": None,
            "status": "idle",
            "checks": 0,
            "writes": 0,
            "readback": None,
            "reason": "not_scheduled",
            "history": [],
        }
        self._smt = SmtControl()
        self._boost = select_boost()
        self._cores = (
            CoreControl(read_only=True) if self._monitor_only_power_fans() else select_core_control()
        )
        self._cpu_frequency = self._build_cpu_frequency_control()
        self._cpu_coordinator = self._make_cpu_coordinator()
        self._cpu_generation = 0
        self._cpu_last_result = None
        self._undone_restores = {}
        self._undone_suspend_time = None
        self._undone_quiet_until = 0.0
        self._cpu_history = deque(maxlen=32)
        self._cpu_mutation_lock = asyncio.Lock()
        self._cpu_shutdown = False
        self._cpu_profiles = CpuProfileStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "cpu_profiles.json"))
        # One-time migration: SMT / boost / active cores used to be flat global settings.
        if not self._settings.get("_cpu_scope_migrated"):
            self._cpu_profiles.set_smt("global", bool(self._settings.get("smt_enabled", True)))
            self._cpu_profiles.set_boost("global", bool(self._settings.get("boost_enabled", True)))
            n = self._settings.get("active_cores")
            if n is not None:
                self._cpu_profiles.set_cores("global", int(n))
            self._settings["_cpu_scope_migrated"] = True
            self._store.save(self._settings)
        self._gpu_clock = select_gpu_clock(self._device)
        self._gpu_generation = 0
        self._gpu_requested = None
        self._gpu_last_result = None
        self._gpu_last_failure = None
        self._gpu_history = deque(maxlen=16)
        self._gpu_rpc_pending = 0
        self._gpu_rpc_profile_snapshot = None
        self._gpu_reapply_pending = False
        self._gpu_mutation_lock = asyncio.Lock()
        self._gpu_shutdown = False
        self._gpu_owned = bool(self._settings.get("gpu_handoff_pending"))
        self._gpu_releasing = None
        self._gpu_manual_inflight = 0
        self._reapply_generation = 0
        self._last_reapply_trigger = None
        # Topology + freq range are static — read once (only SMT/boost state is live).
        # Read after topology discovery: Linux hides the core_id of offline CPUs.
        # The Win 5 retains its passively observed map for the current boot.
        self._cpu_info = read_cpu_info()
        self._cores.restore_offline()
        # Real silicon name (static) shown in the DeviceHeader instead of the hardcoded
        # table chip; read once here like _cpu_info. None on generic or when unreadable.
        self._chip = (
            read_cpu_model()
            if not self._device.is_generic and self._device.arch != "arm"
            else None
        )
        self._current_appid = None
        self._game_power_peak = {}
        self._current_game_name = None  # display name of the running game (for the HUD)
        # HUD (MangoHud) plugin-state metrics: the presets.conf path + the shown pdc
        # ids, cached by _apply_hud so the auto loop can re-bake fresh values each tick
        # without re-scanning /proc. _pdc_written = the last baked values, so a tick
        # whose values are unchanged skips the presets.conf rewrite (no churn).
        self._pdc_presets_path = None
        self._hud_generation = 0
        self._hud_shutdown = False
        self._hud_coordinator = HudCoordinator(self._hud_generation)
        self._hud_sessions = ()
        self._hud_reload_pending = ()
        self._hud_reload_attempt = 0
        self._hud_reload_retry_at = 0.0
        self._hud_conflict = None
        self._hud_last_publish_at = float("-inf")
        self._hud_redetect_at = float("-inf")
        self._hud_value_publish_count = 0
        self._hud_redetect_count = 0
        self._hud_redetect_recovered = 0
        self._hud_last_delivery = "unknown"
        self._hud_unobserved_reloads = 0
        self._hud_reload_via_proc_cwd = False
        self._hud_observe_after = float("-inf")
        self._hud_power_source = None
        self._pdc_active_ids = []
        self._pdc_locale = "es"
        self._pdc_written = {}
        self._pdc_preview_values = {}
        self._pdc_refresh_failed = False
        self._hud_apply_status = None
        self._tdp_generation = 0
        self._tdp_targets = None
        self._measured_watch = MeasuredLimitWatch()
        self._measured_verdict = None
        self._measured_exceeded = 0
        self._measured_history = deque(maxlen=12)
        self._measured_external_writer = None
        self._measured_hold_until = 0.0
        self._tdp_observation = TdpObservation(
            readable=bool(getattr(self._tdp_backend, "readback", True)),
        )
        self._tdp_observation_at = float("-inf")
        self._tdp_reconcile_memory = ReconcileMemory()
        self._tdp_last_written = None
        self._steam_download_hold = SteamDownloadModeHold(
            read_download_mode_limit()
            if self._device.key in _STEAM_DECK_PROFILES
            else None
        )
        self._tdp_overshoot = HiddenOvershootMonitor()
        self._tdp_status = (
            "settling" if self._tdp_supported() else "unsupported"
        )
        self._tdp_reason = ""
        self._tdp_reprobe_at = 0.0
        self._tdp_probe_lock = asyncio.Lock()
        self._tdp_backend_used = False
        self._tdp_backend_history = deque(maxlen=8)
        self._tdp_conflict_persistent = False
        self._tdp_rival_plugins = []
        self._tdp_rival_refresh_at = None
        self._steam_release_until = 0.0
        self._tdp_handing_back = False
        self._power_look = self._tdp_observation, None
        self._power_own_shown = None
        self._power_back_retry_at = 0.0
        self._found_without_control = not self._tdp_control_on()
        self._power_half_written = bool(getattr(self._tdp_backend, "safety_locked", False))
        self._recall_tdp_moments()
        self._steam_tdp_announced = None
        self._tdp_history = deque(maxlen=32)
        self._tdp_guard_task = None
        self._tdp_shutdown = False
        self._lifecycle = LifecycleManager(apply_cb=self._reapply_all,
                                            reassert_cb=self._reassert_tdp_only,
                                            event_cb=self._log_lifecycle_event)
        self._auto_task = None
        self._auto_controller = None
        self._auto_context = None
        self._auto_setpoint = None
        self._auto_seed_source = None
        self._auto_seed_watts = None
        self._auto_last_sample_at = None
        self._auto_applied = False
        self._auto_apply_blocked = False
        self._auto_apply_attempts = 0
        self._auto_apply_retry_at = 0.0
        self._auto_apply_exhausted = False
        self._auto_ui_hold_watts = None
        self._auto_focus_hold_active = False
        self._auto_status = {
            "state": "paused",
            "reason": "no_game",
            "setpoint": None,
            "fps": None,
            "target_fps": None,
            "signal_age_s": None,
            "focus": None,
            "seed_source": None,
            "seed_watts": None,
            "held_watts": None,
        }
        self._auto_history = deque(maxlen=32)
        self._auto_transitions = deque(maxlen=32)
        self._auto_last_pre_ui = None
        self._auto_last_tick_at = None
        self._auto_last_error = None
        # Audio EQ output-route watcher: last applied route + its loop task.
        self._audio_task = None
        self._audio_route_last = None
        self._audio_cleanup_pending = True
        self._audio_runtime_expected = False
        self._audio_shutdown = False
        self._shutting_down = False
        self._offload_futures = set()
        self._audio_apply_failures = 0
        self._audio_watch_resume_at = 0.0
        self._audio_settled_until = 0.0
        self._audio_last_apply = None
        self._test_sample = None
        self._ui_active = False
        self._telemetry = TelemetryStore(
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "telemetry.json")
        )
        # count in-game samples toward the periodic adaptive re-fit.
        self._reapply_ticks = 0
        # Whether the adaptive curve has been driven THIS session (per game). Lets the
        # mid-session drive fire the moment `enough_data` flips true instead of waiting
        # for the next ~30 min re-fit. Reset on game change (and on sampler (re)start).
        self._adaptive_applied = False
        # Last adaptive curve actually driven to hardware — the anti-churn baseline for
        # the periodic re-fit (adaptive stores no points, so we track it here).
        self._last_adaptive_points = None
        self._sampler = TelemetrySampler(
            self._telemetry, self._collect_sample, on_sample=self._on_sample_collected
        )
        # Host tools the launch-option pills depend on (lsfg/mangohud/gamemode/…) +
        # distro. Static for the session; detected once. Never raises. Decky runs as
        # root, so detection must look under the real user's home, not root's.
        self._launch_tools = launch_tools.detect_tools(
            home=getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        )
        self._theme_remote_service = self._new_theme_remote_service()
        self._theme_accepting_work = True
        self._ready = True

    def _save(self) -> None:
        self._store.save(self._settings)

    def _save_or_retry(self) -> None:
        """The guard saves it when there is room."""
        if not self._store.save_or_keep(self._settings):
            decky.logger.error("Settings not saved yet")

    def _persist_desktop_power_state(self, state) -> None:
        previous = copy.deepcopy(self._settings.get("desktop_power_handoff"))
        self._settings["desktop_power_handoff"] = copy.deepcopy(state)
        try:
            self._save()
        except Exception:
            self._settings["desktop_power_handoff"] = previous
            raise

    def _recover_recognised_desktop_migration(self) -> bool:
        if not getattr(self, "_desktop_recognition_migration_pending", False):
            return True
        now = time.monotonic()
        last_attempt = getattr(
            self,
            "_desktop_recognition_migration_last_attempt",
            float("-inf"),
        )
        if now - last_attempt < 5.0:
            return False
        self._desktop_recognition_migration_last_attempt = now
        result = self._desktop_power.restore()
        if not result.get("ok"):
            self._desktop_recognition_migration_last_failure = result.get(
                "detail",
                "unknown",
            )
            decky.logger.warning(
                "Recognised-device desktop handoff restore remains pending: %s",
                self._desktop_recognition_migration_last_failure,
            )
            return False
        if migrate_desktop_defaults(self._settings, self._device):
            self._save()
        self._desktop_recognition_migration_pending = False
        self._desktop_recognition_migration_last_failure = None
        decky.logger.info("Restored generic desktop handoff before device migration")
        return True

    async def _ensure_recognised_desktop_migration(self) -> bool:
        if not getattr(self, "_desktop_recognition_migration_pending", False):
            return True
        return bool(
            await self._offload_call(self._recover_recognised_desktop_migration)
        )

    # ---- RPC methods (referenced by name from src/api.ts) -------------------
    async def get_version(self) -> str:
        self._init()
        return read_version()

    def _ensure_steam_cleaner_executor(self):
        executor = getattr(self, "_steam_cleaner_executor", None)
        if executor is None:
            executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="steam-cleaner")
            self._steam_cleaner_executor = executor
        return executor

    async def _get_steam_cleaner(self):
        if getattr(self, "_shutting_down", False) or getattr(self, "_steam_cleaner_closed", False):
            raise RuntimeError("closed")
        service = getattr(self, "_steam_cleaner", None)
        if service is not None:
            return service
        future = getattr(self, "_steam_cleaner_init_future", None)
        if future is None:
            home = getattr(decky, "DECKY_USER_HOME", None)
            if not isinstance(home, str) or not os.path.isabs(home):
                raise RuntimeError("steam_home_unavailable")
            future = self._ensure_steam_cleaner_executor().submit(
                self._invoke_steam_cleaner,
                lambda: SteamCleanerService(
                    home,
                    logger=decky.logger,
                    state_dir=os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "steam_cleaner"),
                ),
            )
            self._steam_cleaner_init_future = future
        service = await asyncio.shield(asyncio.wrap_future(future))
        if getattr(self, "_steam_cleaner_closed", False):
            raise RuntimeError("closed")
        self._steam_cleaner = service
        return service

    @staticmethod
    def _invoke_steam_cleaner(operation, *args):
        try:
            return operation(*args)
        except SteamCleanerError as error:
            code = error.code
            if not isinstance(code, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", code):
                code = "internal_error"
            raise RuntimeError(code) from None
        except Exception:  # noqa: BLE001
            decky.logger.warning("Steam cleaner operation failed: internal_error")
            raise RuntimeError("internal_error") from None

    async def _offload_steam_cleaner(self, method, *args):
        service = await self._get_steam_cleaner()
        active = getattr(self, "_steam_cleaner_future", None)
        if active is not None and not active.done():
            raise RuntimeError("busy")
        executor = self._ensure_steam_cleaner_executor()
        future = executor.submit(self._invoke_steam_cleaner, getattr(service, method), *args)
        self._steam_cleaner_future = future
        # Cancelling a QAM await must not hide a worker that can still delete files.
        return await asyncio.shield(asyncio.wrap_future(future))

    async def get_steam_cleaner_state(self) -> dict:
        self._init()
        service = await self._get_steam_cleaner()
        return self._invoke_steam_cleaner(service.get_state)

    async def scan_steam_cleaner(self) -> dict:
        self._init()
        return await self._offload_steam_cleaner("inventory")

    async def prepare_steam_cleaner(self, scan_id: str, entry_ids: list[str], force_entry_ids: list[str] | None = None) -> dict:
        self._init()
        return await self._offload_steam_cleaner("prepare", scan_id, entry_ids, force_entry_ids)

    async def execute_steam_cleaner(self, plan_id: str, confirm_compatdata: bool = False) -> dict:
        self._init()
        return await self._offload_steam_cleaner("execute", plan_id, confirm_compatdata)

    async def cancel_steam_cleaner(self) -> dict:
        self._init()
        service = await self._get_steam_cleaner()
        return self._invoke_steam_cleaner(service.cancel)

    async def get_proton_cleaner_state(self) -> dict:
        self._init()
        service = await self._get_steam_cleaner()
        return self._invoke_steam_cleaner(service.get_proton_state)

    async def scan_proton_cleaner(self) -> dict:
        self._init()
        return await self._offload_steam_cleaner("inventory_proton")

    async def prepare_proton_cleaner(self, scan_id: str, entry_ids: list[str]) -> dict:
        self._init()
        return await self._offload_steam_cleaner("prepare_proton", scan_id, entry_ids)

    async def execute_proton_cleaner(self, plan_id: str) -> dict:
        self._init()
        return await self._offload_steam_cleaner("execute_proton", plan_id)

    async def measure_steam_screenshot_paths(self, paths: list[str]) -> dict:
        self._init()
        home = getattr(decky, "DECKY_USER_HOME", None)
        if not isinstance(home, str) or not os.path.isabs(home):
            return {}
        return await asyncio.get_running_loop().run_in_executor(
            None,
            measure_screenshot_paths,
            home,
            paths,
        )

    async def record_steam_media_event(
        self, event: str, operation_id: str, count: int = 0, errors: int = 0,
        source: str = "none", reason: str = "none",
    ) -> bool:
        self._init()
        service = await self._get_steam_cleaner()
        return await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: service.record_media_event(event, operation_id, count, errors, source, reason),
        )

    async def _steam_cleaner_diagnostics(self) -> dict:
        try:
            from pdc_report import collector as report_collector
            service = await self._get_steam_cleaner()
            return report_collector.steam_cleaner_snapshot(service.diagnostics())
        except Exception:  # noqa: BLE001
            return {"error": "diagnostics_unavailable"}

    def _close_steam_cleaner_sync(self) -> None:
        if getattr(self, "_steam_cleaner_closed", False):
            return
        self._steam_cleaner_closed = True
        executor = getattr(self, "_steam_cleaner_executor", None)
        service = getattr(self, "_steam_cleaner", None)
        try:
            pending = getattr(self, "_steam_cleaner_init_future", None)
            if service is None and pending is not None:
                service = pending.result()
                self._steam_cleaner = service
            if service is not None:
                service.close()
        except Exception:  # noqa: BLE001
            decky.logger.warning("Steam cleaner close failed: internal_error")
        finally:
            if executor is not None:
                executor.shutdown(wait=True, cancel_futures=True)
                self._steam_cleaner_executor = None

    def _upscalers(self) -> UpscalerService:
        if getattr(self, "_upscalers_closed", False):
            raise RuntimeError("closed")
        with _UPSCALERS_LOCK:
            return getattr(self, "_upscaler_service", None) or self._create_upscalers()

    def _create_upscalers(self) -> UpscalerService:
        chip = self._chip or self._device.chip
        gpu = device_registry.gpu_facts(self._device.vendor, chip, "/")
        service = UpscalerService(
            _user_home(),
            os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "upscalers"),
            gpu["generation"],
            logger=decky.logger, device=self._device.key,
            arc_mfg=device_registry.intel_arc_mfg(gpu["pci"]),
        )
        service.engine_game_running = lambda: bool(getattr(self, "_current_appid", None))
        self._upscaler_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="upscalers")
        self._upscaler_service = service
        return service

    async def _upscalers_call(self, method: str, *args):
        self._init()
        loop = asyncio.get_running_loop()
        service = await loop.run_in_executor(None, self._upscalers)
        actions = {"configure", "set_identity", "set_exe", "record_added_args", "refresh_wiki", "set_ini",
                   "verify", "capture_frame", "add_mod", "remove_mod", "set_eclipse", "set_mhgu_recomp", "remove_mhgu_hd", "lsfg_install", "lsfg_restore_foreign",
                   "adopt_foreign", "restore_foreign", "remove_external_mod", "restore_external_mod", "lsfg_uninstall", "lsfg_game", "mako_install", "mako5_install", "mako_game", "press_key", "set_image_settings", "restore_image_settings", "begin_scaler_transition", "finish_scaler_transition"}
        tracked = method in actions
        appid = str(args[0]) if args and args[0] is not None else "global"
        requested = upscaler_diagnostics.fields(args[1] if len(args) > 1 else None, upscaler_diagnostics.REQUEST_KEYS)
        if method in ("set_eclipse", "add_mod") and len(args) > 1 and str(args[1]).lower().endswith(".rar"):
            if method == "set_eclipse" and "package_root" in upscaler_eclipse.CATALOG.get(appid, {}):
                requested["source"] = "rar_pinned"
            else:
                try:
                    reader = await loop.run_in_executor(None, upscaler_mods.archive_reader, Path(args[1]))
                except upscaler_mods.ModError:
                    reader = "unsupported"
                requested["source"] = f"rar_{reader}"
        elif method == "set_ini" and len(args) > 2:
            requested = await loop.run_in_executor(None, lambda: service.diagnostic_ini_request(appid, args[1], args[2]))
        elif method == "lsfg_game":
            requested["enabled"] = len(args) > 1 and args[1] is not None
        elif method == "set_mhgu_recomp":
            requested["quality"] = str(args[1])[:16] if len(args) > 1 and args[1] is not None else None
        elif method == "mako_game" and (len(args) <= 1 or args[1] is None):
            requested.update(enabled=False, scaling_enabled=False)
        elif method == "set_image_settings" and len(args) > 1 and isinstance(args[1], dict):
            requested = {}
            if args[1].get("int8") in ("auto", "on", "off"):
                requested["int8"] = args[1]["int8"]
            sharpness = args[1].get("sharpness")
            if isinstance(sharpness, dict):
                if type(sharpness.get("enabled")) is bool:
                    requested["enabled"] = sharpness["enabled"]
                value = sharpness.get("value")
                if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1:
                    requested["value"] = value
        elif method == "press_key" and len(args) > 1:
            requested = {"key_action": str(args[1])[:40]}
        if tracked:
            await loop.run_in_executor(None, lambda: service.record_action(appid, method, "started", requested))
        origin: dict = {}

        def invoke():
            if method in ("mako_install", "mako5_install"):
                return service.mako_install(5 if method == "mako5_install" else 4, origin)
            operation = getattr(service, method)
            if method == "lsfg_install":
                return operation(*args, origin=origin)
            return operation(*args)

        try:
            result = await loop.run_in_executor(None, invoke)
        except Exception as error:
            code = error.code if isinstance(error, UpscalerError) else type(error).__name__
            if tracked:
                detail = {"installation": origin["installation"]} if "installation" in origin else {}
                await loop.run_in_executor(None, lambda: service.record_action(appid, method, "error", requested, code, **detail))
            lookup = getattr(error, "lookup", None)
            _upscalers_journal("WARNING", "refused", action=method, appid=appid, code=code,
                               **({"lookup": lookup} if lookup else {}))
            if isinstance(error, UpscalerError):
                raise RuntimeError(error.code) from None
            raise
        if tracked:
            installation = origin.pop("installation", None)
            requested = {**requested, **origin}
            detail = {"installation": installation} if installation else {}
            await loop.run_in_executor(None, lambda: service.record_action(appid, method, "done", requested, **detail))
            _upscalers_journal("INFO", "action_done", action=method, appid=appid)
        return result

    async def _upscalers_job(self, kind: str, appid: str, method: str, *args) -> dict:
        inbox = self._health_inbox
        self._init()
        loop = asyncio.get_running_loop()
        service = await loop.run_in_executor(None, self._upscalers)
        try:
            choice = args[0] if kind == "install" and args and isinstance(args[0], dict) else None
            if choice and (choice.get("auto_repair_buildid") or choice.get("auto_correction_ticket")):
                await loop.run_in_executor(None, service.begin, kind, appid, choice)
            else:
                await loop.run_in_executor(None, service.begin, kind, appid)
        except UpscalerError as error:
            code = error.code
            await loop.run_in_executor(None, lambda: service.record_action(appid, kind, "refused", args[0] if args else None, code))
            _upscalers_journal("WARNING", "refused", action=kind, appid=appid, code=code)
            raise RuntimeError(code) from None
        _upscalers_journal("INFO", "job_started", action=kind, appid=appid, job_id=(service.job() or {}).get("id"))

        def work() -> None:
            service.run(getattr(service, method), appid, *args)
            job = service.job() or {}
            level = "INFO" if job.get("state") == "done" else "WARNING"
            _upscalers_journal(level, kind, appid=appid, state=job.get("state"), error=job.get("error"),
                               job_id=job.get("id"), requested=upscaler_diagnostics.fields(args[0] if args else None, upscaler_diagnostics.REQUEST_KEYS))
            transient = kind == "install" and job.get("error") in (
                "running", "busy", "transition_recovered", "transition_pending", "download_failed", "updating",
            )
            # Health signals speak of the upscaler itself; other jobs report their failure on their own card.
            if kind in ("install", "uninstall") and not transient and job.get("state") == "error" and job.get("error") not in ("cancelled", "canceled"):
                signal = {"running": "scaler_game_running", "transition_conflict": "scaler_transition_conflict"}.get(
                    job.get("error"), "scaler_install_failed" if kind == "install" else "scaler_uninstall_failed")
                if inbox is not None:
                    inbox.post(signal)

        self._upscaler_executor.submit(work)
        return service.job() or {}

    async def get_upscalers_overview(self) -> dict:
        return await self._upscalers_call("overview")

    async def record_auto_repair(self, appid: str, result: str, buildid: str | None = None) -> bool:
        return await self._upscalers_call("record_auto_repair", str(appid), result, buildid)

    async def get_upscalers_selector_installs(self, libraries: list | None = None) -> dict:
        folders = tuple(path for path in (libraries[:32] if isinstance(libraries, list) else ()) if isinstance(path, str))
        pending = getattr(self, "_selector_inventory", None)
        if pending is None or pending[1].done():
            loop = asyncio.get_running_loop()
            confirmed: set[int] = set()
            task = loop.run_in_executor(None, upscaler_games.selector_installs, _user_home(), folders,
                                        lambda appid: loop.call_soon_threadsafe(confirmed.add, appid))
            self._selector_inventory = (folders, task, confirmed)
        else:
            previous_folders, task, confirmed = pending
            if previous_folders != folders:
                return {"appids": [], "complete": False}
        # A disconnected mount can stall a filesystem call in the kernel. Never queue a second scan behind it.
        done, _ = await asyncio.wait({task}, timeout=0.6)
        return task.result() if done else {"appids": sorted(confirmed), "complete": False}

    async def get_upscalers_compat(self, appids: list[str], libraries: list | None = None) -> dict:
        folders = libraries if isinstance(libraries, list) else None
        return await self._upscalers_call("compatibility", [str(a) for a in (appids or [])], folders)

    async def search_upscaler_games(self, term: str) -> list:
        return await self._upscalers_call("search_games", str(term)[:120])

    async def set_upscaler_identity(self, appid: str, steam_appid: int | None = None, name: str | None = None) -> dict:
        result = await self._upscalers_call("set_identity", str(appid), steam_appid, name)
        _upscalers_journal("INFO", "identity", appid=str(appid), steam_appid=steam_appid)
        return result

    async def get_upscalers_game(self, appid: str, hint: dict | None = None) -> dict:
        return await self._upscalers_call("game", str(appid), hint if isinstance(hint, dict) else None)

    async def get_upscaler_user_file_candidates(self, dependency_id: str) -> dict:
        return await self._upscalers_call("user_file_candidates", str(dependency_id))

    async def add_upscaler_user_file(self, appid: str, dependency_id: str, path: str) -> dict:
        result = await self._upscalers_call("add_user_file", str(appid), str(dependency_id), str(path))
        _upscalers_journal("INFO", "user_file", appid=str(appid), dependency=str(dependency_id))
        return result

    async def remove_upscaler_user_file(self, appid: str, dependency_id: str) -> dict:
        result = await self._upscalers_call("remove_user_file", str(appid), str(dependency_id))
        _upscalers_journal("INFO", "user_file_removed", appid=str(appid), dependency=str(dependency_id))
        return result

    async def get_upscaler_mod_candidates(self, appid: str) -> dict:
        return await self._upscalers_call("mod_candidates", str(appid))

    async def set_upscaler_eclipse_mod(self, appid: str, path: str | None, expected: str | None = None) -> dict:
        if expected is not None:
            return await self._upscalers_call("set_eclipse", str(appid), path, expected)
        return await self._upscalers_call("set_eclipse", str(appid), path)

    async def set_upscaler_mhgu_recomp(self, appid: str, quality: str | None) -> dict:
        return await self._upscalers_call("set_mhgu_recomp", str(appid), quality)

    async def get_upscaler_mhgu_hd_candidates(self, appid: str) -> dict:
        return await self._upscalers_call("mhgu_hd_candidates", str(appid))

    async def install_upscaler_mhgu_hd(self, appid: str, path: str) -> dict:
        return await self._upscalers_job("mhgu_hd", str(appid), "mhgu_hd_install", str(path))

    async def remove_upscaler_mhgu_hd(self, appid: str) -> dict:
        return await self._upscalers_call("remove_mhgu_hd", str(appid))

    async def add_upscaler_mod(self, appid: str, path: str, password: str | None = None) -> dict:
        result = await self._upscalers_call("add_mod", str(appid), str(path), str(password) if password else None)
        _upscalers_journal("INFO", "mod", appid=str(appid), files=(result.get("mod") or {}).get("count"))
        return result

    async def remove_upscaler_mod(self, appid: str) -> dict:
        result = await self._upscalers_call("remove_mod", str(appid))
        _upscalers_journal("INFO", "mod_removed", appid=str(appid))
        return result

    async def set_upscalers_exe(self, appid: str, exe: str | None = None) -> dict:
        result = await self._upscalers_call("set_exe", str(appid), exe)
        _upscalers_journal("INFO", "exe", appid=str(appid), manual=exe is not None)
        return result

    async def install_upscaler(self, appid: str, choice: dict) -> dict:
        return await self._upscalers_job("install", str(appid), "install", dict(choice or {}))

    async def record_upscaler_args(self, appid: str, args: list[str], overrides: list[str] | None = None,
                                   env: list[str] | None = None) -> dict:
        return await self._upscalers_call("record_added_args", str(appid), [str(a) for a in (args or [])],
                                          None if overrides is None else [str(o) for o in overrides],
                                          None if env is None else [str(k) for k in env])

    async def begin_scaler_transition(self, appid: str, ge_live_appid: int | None = None, ge_non_steam: bool = False,
                                     auto_repair_buildid: str | None = None, recovery_token: str | None = None,
                                     auto_correction_ticket: str | None = None) -> dict:
        ge_transition = None
        if ge_live_appid is not None:
            if type(ge_live_appid) is not int or not 0 < ge_live_appid <= 0xFFFFFFFF:
                raise RuntimeError("transition_conflict")
            ge_transition = {"live_appid": ge_live_appid, "non_steam": bool(ge_non_steam)}
        if any(value is not None for value in (auto_repair_buildid, recovery_token, auto_correction_ticket)):
            return await self._upscalers_call("begin_scaler_transition", str(appid), ge_transition,
                                             auto_repair_buildid, recovery_token, auto_correction_ticket)
        return await self._upscalers_call("begin_scaler_transition", str(appid), ge_transition)

    async def finish_scaler_transition(self, appid: str, token: str, rollback: bool = False) -> dict | None:
        return await self._upscalers_call("finish_scaler_transition", str(appid), str(token), bool(rollback))

    async def uninstall_upscaler(self, appid: str) -> dict:
        return await self._upscalers_job("uninstall", str(appid), "uninstall")

    async def configure_upscaler(self, appid: str, choice: dict) -> dict:
        result = await self._upscalers_call("configure", str(appid), dict(choice or {}))
        _upscalers_journal("INFO", "configure", appid=str(appid), **result.get("options", {}))
        return result

    async def refresh_upscaler_wiki(self, appid: str | None = None) -> dict:
        result = await self._upscalers_call("refresh_wiki", str(appid) if appid else None)
        if result.get("updated") or not result.get("fresh"):
            _upscalers_journal("INFO", "wiki_refresh", **result)
        return result

    async def get_upscaler_image_settings(self, appid: str) -> dict:
        return await self._upscalers_call("image_settings", str(appid))

    async def set_upscaler_image_settings(self, appid: str, values: dict) -> dict:
        result = await self._upscalers_call("set_image_settings", str(appid), values)
        _upscalers_journal("INFO", "image_settings", appid=str(appid), settings=result)
        return result

    async def restore_upscaler_image_settings(self, appid: str) -> dict:
        result = await self._upscalers_call("restore_image_settings", str(appid))
        _upscalers_journal("INFO", "image_settings_restored", appid=str(appid), settings=result)
        return result

    async def get_upscaler_ini(self, appid: str) -> dict:
        return await self._upscalers_call("ini_schema", str(appid))

    async def set_upscaler_ini(self, appid: str, key: str, value: str) -> dict:
        result = await self._upscalers_call("set_ini", str(appid), str(key), str(value))
        _upscalers_journal("INFO", "ini_set", appid=str(appid), key=result["key"])
        return result

    async def verify_upscaler(self, appid: str) -> dict:
        inbox = self._health_inbox
        result = await self._upscalers_call("verify", str(appid))
        _upscalers_journal("INFO", "verify", appid=str(appid), result=result.get("result"))
        if inbox is self._health_inbox and result.get("result") in ("broken", "loaded", "active"):
            self._health_signal("scaler_" + result["result"])
        return result

    async def capture_upscaler_frame(self, appid: str) -> dict:
        result = await self._upscalers_call("capture_frame", str(appid))
        _upscalers_journal("INFO", "capture", appid=str(appid), build=result.get("build"))
        return result

    async def get_upscaler_live(self, appid: str) -> dict:
        result = await self._upscalers_call("live", str(appid))
        self._kiosk_fps_at = time.monotonic()
        await self._apply_stats_reader()
        fps = self._gamescope_perf.fps()
        return {**result, "fps": round(fps, 1) if fps is not None else None}

    async def refresh_framegen_engine(self, engine: str, apply: bool = False) -> dict:
        return await self._upscalers_call("refresh_engine", engine, apply)

    async def get_lsfg_status(self, fresh: bool = False) -> dict:
        return await self._upscalers_call("lsfg_status", fresh)

    async def install_lsfg(self) -> dict:
        result = await self._upscalers_call("lsfg_install")
        _upscalers_journal("INFO", "lsfg_install", installed=result.get("installed"), dll=bool(result.get("dll")))
        return result

    async def restore_foreign_lsfg(self) -> dict:
        result = await self._upscalers_call("lsfg_restore_foreign")
        _upscalers_journal("INFO", "lsfg_restore_foreign", backup=result.get("foreign_backup"))
        return result

    async def adopt_foreign_upscaler(self, appid: str) -> dict:
        result = await self._upscalers_call("adopt_foreign", str(appid))
        _upscalers_journal("INFO", "adopt_foreign", appid=str(appid), moved=",".join(result["moved"])[:300])
        return result

    async def restore_foreign_upscaler(self, appid: str) -> dict:
        result = await self._upscalers_call("restore_foreign", str(appid))
        _upscalers_journal("INFO", "restore_foreign", appid=str(appid), restored=",".join(result["restored"])[:300])
        return result

    async def remove_external_upscaler_mod(self, appid: str, mod_id: str) -> dict:
        result = await self._upscalers_call("remove_external_mod", str(appid), str(mod_id))
        _upscalers_journal("INFO", "remove_external_mod", appid=str(appid), mod=result["id"], items=len(result["removed"]))
        return result

    async def restore_external_upscaler_mod(self, appid: str, copy: str) -> dict:
        result = await self._upscalers_call("restore_external_mod", str(appid), str(copy))
        _upscalers_journal("INFO", "restore_external_mod", appid=str(appid), mod=result["id"])
        return result

    async def uninstall_lsfg(self) -> dict:
        result = await self._upscalers_call("lsfg_uninstall")
        _upscalers_journal("INFO", "lsfg_uninstall")
        return result

    async def set_lsfg_game(self, appid: str, config: dict | None = None) -> dict:
        result = await self._upscalers_call("lsfg_game", str(appid), config)
        _upscalers_journal("INFO", "lsfg_game", appid=str(appid), profile=result.get("profile"))
        return result

    async def get_mako_status(self, appid: str | None = None, check: str | None = None) -> dict:
        return await self._upscalers_call("mako_status", str(appid) if appid is not None else None,
                                          check if check in ("lsfg4", "mako4") else None)

    async def install_mako(self, line: int = 4) -> dict:
        return await self._upscalers_call("mako5_install" if line == 5 else "mako_install")

    async def set_mako_game(self, appid: str, config: dict | None = None) -> dict:
        return await self._upscalers_call("mako_game", str(appid), config)

    async def get_mako_runtime(self, appid: str) -> dict:
        return await self._upscalers_call("mako_runtime", str(appid))

    async def get_upscaler_launch_receipt(self, appid: str, owner: str) -> dict | None:
        return await self._upscalers_call("get_launch_receipt", str(appid), owner)

    async def set_upscaler_launch_receipt(self, appid: str, owner: str, receipt: dict | None = None) -> bool:
        return await self._upscalers_call("set_launch_receipt", str(appid), owner, receipt)

    async def press_upscaler_key(self, appid: str, action: str) -> dict:
        result = await self._upscalers_call("press_key", str(appid), str(action))
        _upscalers_journal("INFO", "key", appid=str(appid), action=str(action))
        return result

    async def get_upscalers_job(self, job_id: str | None = None) -> dict | None:
        service = getattr(self, "_upscaler_service", None)
        return service.job(job_id) if service is not None else None

    async def cancel_upscalers_job(self) -> dict | None:
        service = getattr(self, "_upscaler_service", None)
        job = service.cancel() if service is not None else None
        if job:
            await asyncio.get_running_loop().run_in_executor(None, lambda: service.record_action(str(job.get("appid")), "cancel", "requested"))
            _upscalers_journal("INFO", "cancel_requested", appid=job.get("appid"), job_id=job.get("id"))
        return job

    async def _upscalers_report(self, context=None) -> dict:
        frontend = upscaler_diagnostics.frontend_context(context.get("upscalers") if isinstance(context, dict) else None)
        backend = {"source": "current_game", "stable_appid": str(getattr(self, "_current_appid", "") or "")[:160],
                   "name": str(getattr(self, "_current_game_name", "") or "")[:160]}
        partial: dict = {}
        try:
            result = await asyncio.wait_for(self._upscalers_call("report", frontend, UPSCALER_REPORT_BUDGET_S, partial), timeout=4)
        except Exception as error:  # noqa: BLE001
            result = {**_snapshot_partial(partial), "error": "diagnostics_unavailable", "reason": type(error).__name__, "frontend": frontend}
        return {**result, "backend_running": backend}

    async def diagnose_upscaler(self, appid: str) -> dict:
        return await self._upscalers_call("diagnose", str(appid))

    async def _support_upscalers_state(self) -> dict:
        service = getattr(self, "_upscaler_service", None)
        return await asyncio.to_thread(service.support_state) if service is not None else {"loaded": False}

    def _close_upscalers_sync(self) -> None:
        self._upscalers_closed = True
        service = getattr(self, "_upscaler_service", None)
        if service is not None:
            service.cancel()
            service.lsfg.close()
            if close_helix_fg_logs := getattr(service, "close_helix_fg_logs", None):
                close_helix_fg_logs()
        executor = getattr(self, "_upscaler_executor", None)
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
            self._upscaler_executor = None
        tracker = getattr(self, "_game_sessions", None)
        if tracker is not None:
            try:
                tracker.close()
            except Exception as error:  # noqa: BLE001 — diagnostics never block unload
                decky.logger.warning("Game session close failed: %s", type(error).__name__)
        sessions = getattr(self, "_game_session_executor", None)
        if sessions is not None:
            sessions.shutdown(wait=False)

    async def get_launch_tools(self) -> dict:
        self._init()
        return dict(self._launch_tools)

    async def get_kiosk_state(self) -> dict:
        return await self._kiosk.refresh()

    async def kiosk_steam(self, action: str, args: list | None = None) -> dict:
        try:
            result = await self._kiosk_bridge.call(str(action), list(args or []))
        except BridgeError as error:
            _kiosk_journal("WARNING", "steam_action_failed", action=str(action)[:40], error=str(error))
            return {"ok": False, "error": str(error)}
        return {"ok": True, "result": result}

    async def kiosk_steam_result(self, request_id: int, ok: bool, result=None) -> bool:
        return self._kiosk_bridge.resolve(int(request_id), bool(ok), result)

    async def get_kiosk_live(self) -> dict:
        self._kiosk_fps_at = time.monotonic()
        await self._apply_stats_reader()
        fps = self._gamescope_perf.fps()
        if fps is not None:
            reason = "ok"
        else:
            focus_reason = self._gamescope_stats.peek().get("reason")
            reason = focus_reason if focus_reason not in (None, "ok") else "fps_unavailable"
        return {
            "fps": round(fps, 1) if fps is not None else None,
            "reason": reason,
            **await self.get_kiosk_session(),
        }

    async def get_kiosk_session(self) -> dict:
        since = getattr(self, "_current_appid_at", None)
        playing_s = (
            round(time.monotonic() - since)
            if self._current_appid is not None and since is not None
            else None
        )
        return {"playing_s": playing_s, "appid": self._current_appid}

    async def get_kiosk_vitals(self) -> dict:
        self._init()

        def read() -> dict:
            battery = self._battery.read()
            rpms = self._fan_reader.fan_rpms()
            temps = [t for t in (self._fan_reader.driving_temps() or ()) if t is not None]
            return {
                **kiosk_vitals.read(),
                "watts": battery.get("power_now_w"),
                "charging": battery.get("status") == "Charging",
                "fan_rpm": max(rpms) if rpms else None,
                "celsius": max(temps) if temps else None,
            }

        return await asyncio.to_thread(read)

    async def set_kiosk_screen_off(self, off: bool) -> dict:
        return await self._kiosk.set_screen_off(bool(off))

    async def get_kiosk_game(self, appid: str) -> dict:
        name = await asyncio.to_thread(kiosk_steam_game.game_name, _user_home(), str(appid))
        return {"appid": str(appid), "name": name}

    def _kiosk_report_state(self) -> dict:
        kiosk = getattr(self, "_kiosk", None)
        if kiosk is None:
            return {"available": False}
        return {**kiosk.state(), "rpc_calls": {name: int(count) for name, (count, _spent) in kiosk.rpc_calls().items()}}

    async def get_kiosk_brightness(self) -> dict:
        return {"value": await self._kiosk.brightness()}

    async def set_kiosk_brightness(self, value: float, persist: bool = True) -> dict:
        applied = await self._kiosk.set_brightness(float(value))
        if applied is not None and persist:
            self._settings["kiosk_brightness"] = applied
            self._save()
        return {"value": applied}

    async def set_kiosk_enabled(self, enabled: bool) -> dict:
        self._settings["kiosk_enabled"] = bool(enabled)
        self._save()
        return await self._kiosk.set_enabled(bool(enabled))

    def _developer_options_on(self) -> bool:
        return bool(self._settings.get("developer_options"))

    def _artwork_support(self, store: str) -> dict:
        records = theme_artwork.records(self._settings.get(theme_artwork.STORES[store]))
        return {"configured_games": sum(key != "0" for key in records), "general_configured": "0" in records}

    def _support_duo_artwork(self) -> dict:
        return self._artwork_support("duo")

    def _support_vida_artwork(self) -> dict:
        return self._artwork_support("vida")

    async def get_duo_artwork(self) -> dict:
        return await self.get_theme_artwork("duo")

    async def set_duo_artwork(self, app_id: int, artwork: dict | None) -> dict:
        return await self.set_theme_artwork("duo", app_id, artwork)

    async def get_theme_artwork(self, store: str) -> dict:
        self._init()
        if store not in theme_artwork.STORES:
            return {}
        return theme_artwork.records(self._settings.get(theme_artwork.STORES[store]))

    async def set_theme_artwork(self, store: str, app_id: int, artwork: dict | None) -> dict:
        self._init()
        if store not in theme_artwork.STORES:
            return {"ok": False, "error": "invalid_store"}
        if isinstance(app_id, bool) or not isinstance(app_id, int) or not 0 <= app_id < 2**32:
            return {"ok": False, "error": "invalid_app"}
        try:
            value = theme_artwork.normalize(artwork, general=app_id == 0) if artwork is not None else None
        except ValueError as error:
            return {"ok": False, "error": str(error)}
        key = theme_artwork.STORES[store]
        previous = self._settings.get(key, {})
        updated = theme_artwork.records(previous)
        if value is None:
            updated.pop(str(app_id), None)
        else:
            if str(app_id) not in updated and len(updated) >= 4096:
                return {"ok": False, "error": "limit_reached"}
            updated[str(app_id)] = value
        self._settings[key] = updated
        try:
            self._save()
        except Exception:
            self._settings[key] = previous
            decky.logger.exception("Theme artwork persistence failed (%s)", store)
            return {"ok": False, "error": "save_failed"}
        return {"ok": True}

    def _support_theme_groups(self) -> dict:
        return theme_groups.summary(self._settings.get("theme_groups"))

    async def get_theme_groups(self, account: str) -> list:
        self._init()
        if not theme_groups.valid_account(account):
            return []
        return theme_groups.store(self._settings.get("theme_groups")).get(account, [])

    async def set_theme_groups(self, account: str, groups: list) -> dict:
        self._init()
        if not theme_groups.valid_account(account) or not isinstance(groups, list):
            return {"ok": False, "error": "invalid_request"}
        previous = self._settings.get("theme_groups", {})
        updated = theme_groups.store(previous)
        if account not in updated and len(updated) >= theme_groups.MAX_ACCOUNTS:
            return {"ok": False, "error": "limit_reached"}
        updated[account] = theme_groups.records(groups)
        self._settings["theme_groups"] = updated
        try:
            self._save()
        except Exception:
            self._settings["theme_groups"] = previous
            decky.logger.exception("Theme groups persistence failed")
            return {"ok": False, "error": "save_failed"}
        return {"ok": True, "groups": updated[account]}

    async def get_tab_master_tabs(self, account: str) -> list:
        self._init()
        if not theme_groups.valid_account(account):
            return []
        return theme_groups.read_tab_master(Path(decky.DECKY_PLUGIN_SETTINGS_DIR).parent, account)

    async def get_developer_options(self) -> bool:
        self._init()
        return self._developer_options_on()

    async def set_developer_options(self, enabled: bool) -> bool:
        self._init()
        self._settings["developer_options"] = bool(enabled)
        if not enabled:
            self._settings["remote_access_enabled"] = False
            await self._remote_access.set_enabled(False)
        self._save()
        return self._developer_options_on()

    async def get_remote_access_state(self) -> dict:
        self._init()
        return self._remote_access.state()

    async def set_remote_access_enabled(self, enabled: bool) -> dict:
        self._init()
        enabled = bool(enabled) and self._developer_options_on()
        self._settings["remote_access_enabled"] = enabled
        self._save()
        return await self._remote_access.set_enabled(enabled)

    async def open_remote_access_pairing(self) -> dict:
        self._init()
        return await self._remote_access.open_pairing()

    async def close_remote_access_pairing(self) -> dict:
        self._init()
        return await self._remote_access.close_pairing()

    async def answer_remote_access_pairing(self, accept: bool) -> dict:
        self._init()
        return await self._remote_access.answer_pairing(bool(accept))

    async def forget_remote_access_keys(self) -> dict:
        self._init()
        return self._remote_access.forget_keys()

    async def _stop_remote_access(self) -> None:
        remote = getattr(self, "_remote_access", None)
        if remote is None:
            return
        try:
            await asyncio.wait_for(remote.shutdown(), _KIOSK_STOP_TIMEOUT_S)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Remote access shutdown incomplete: %s", error)

    async def _stop_kiosk(self) -> None:
        task = getattr(self, "_kiosk_task", None)
        if task is not None:
            task.cancel()
        kiosk = getattr(self, "_kiosk", None)
        if kiosk is None:
            return
        try:
            await asyncio.wait_for(kiosk.shutdown(), _KIOSK_STOP_TIMEOUT_S)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Kiosk shutdown incomplete: %s", error)

    def _game_freezer(self) -> game_freeze.GameFreezer:
        freezer = getattr(self, "_freezer", None)
        if freezer is None:
            freezer = game_freeze.GameFreezer(
                schedule=asyncio.get_running_loop().call_later,
                cancel=lambda handle: handle.cancel(),
                on_change=self._game_freeze_changed,
                ledger=game_freeze.LEDGER,
            )
            self._freezer = freezer
        return freezer

    def _game_freeze_changed(self, event: str, fields: dict) -> None:
        decky.logger.info("Game %s (%s, %s processes)", event, fields.get("appid"), fields.get("processes"))
        diary = journal.active
        if diary is not None:
            diary.write("INFO", "games", event, **fields)

    def _freeze_unsupported(self) -> bool:
        # Validated on x86 handhelds only: on ARM the game runs under FEX and its process tree is unverified.
        if getattr(self, "_freeze_on_arm", None) is None:
            self._freeze_on_arm = device_tree.is_arm()
        return self._freeze_on_arm

    async def pause_theme_game(self, appid, ms) -> bool:
        """A theme's menus are over the running game: it freezes until `ms` from now (game_freeze), renewed by
        calling again. Shortcut ids come as decimal strings."""
        self._init()
        if self._freeze_unsupported():
            return False
        try:
            return self._game_freezer().pause(appid, ms)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Game freeze failed (%s)", type(error).__name__)
            return False

    async def resume_theme_game(self) -> None:
        freezer = getattr(self, "_freezer", None)
        if freezer is not None:
            freezer.resume()

    async def hold_theme_games(self, appids, ms) -> dict:
        """The background games a theme keeps frozen to switch between them, renewed by calling again; an empty
        list thaws them. `memory` tells the theme whether another game fits."""
        self._init()
        if self._freeze_unsupported():
            return {"supported": False, "frozen": [], "memory": None}
        try:
            frozen = self._game_freezer().hold(appids, ms)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Game hold failed (%s)", type(error).__name__)
            frozen = []
        return {"supported": True, "frozen": [str(appid) for appid in frozen], "memory": game_freeze.available_memory()}

    async def get_theme_protondb(self, appid) -> dict:
        """ProtonDB's rating for a theme's details: its API answers only its own site (CORS)."""
        self._init()
        lookup = getattr(self, "_protondb", None)
        if lookup is None:
            lookup = theme_protondb.ProtonDbLookup(theme_protondb.cache_path(decky.DECKY_PLUGIN_SETTINGS_DIR))
            self._protondb = lookup
        try:
            result = await asyncio.to_thread(lookup.lookup, appid)
        except Exception as error:  # noqa: BLE001
            result = {"result": "unavailable", "code": type(error).__name__}
        if result.get("result") == "unavailable":
            decky.logger.warning("ProtonDB lookup failed (%s)", result.get("code"))
            diary = journal.active
            if diary is not None:
                diary.write("WARNING", "themes", "protondb_unavailable", code=result.get("code"))
        return result

    async def get_theme_hltb(self, appid, name) -> dict:
        """How Long to Beat for a theme's details: Steam's client cannot reach howlongtobeat.com (CORS)."""
        self._init()
        lookup = getattr(self, "_hltb", None)
        if lookup is None:
            lookup = theme_hltb.HltbLookup(theme_hltb.cache_path(decky.DECKY_PLUGIN_SETTINGS_DIR))
            self._hltb = lookup
        try:
            result = await asyncio.to_thread(lookup.lookup, appid, name)
        except Exception as error:  # noqa: BLE001
            result = {"result": "unavailable", "code": type(error).__name__}
        if result.get("result") == "unavailable":
            decky.logger.warning("HLTB lookup failed (%s)", result.get("code"))
            diary = journal.active
            if diary is not None:
                diary.write("WARNING", "themes", "hltb_unavailable", code=result.get("code"))
        return result

    async def get_proton_caps(self, compat_name: str = "") -> dict:
        """Which launch-option vars the installed Proton build supports."""
        self._init()
        home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        capabilities = proton_caps.detect_capabilities(compat_name, home=home)
        fsr_envs = [env for env in capabilities["envs"] if "FSR4" in env]
        decky.logger.info(
            "Proton capabilities: tool=%r found=%s fsr4=%s",
            compat_name, capabilities["found"], fsr_envs,
        )
        return capabilities

    async def get_launch_usage(self) -> dict:
        self._init()
        usage = self._settings.get("launch_usage")
        return dict(usage) if isinstance(usage, dict) else {}

    async def bump_launch_usage(self, ids: list) -> bool:
        """Increment the apply-count for each given pill id (drives the Frecuentes row)."""
        self._init()
        usage = self._settings.get("launch_usage")
        usage = dict(usage) if isinstance(usage, dict) else {}
        for pid in ids or []:
            if isinstance(pid, str):
                usage[pid] = int(usage.get(pid, 0)) + 1
        self._settings["launch_usage"] = usage
        self._save()
        return True

    async def get_custom_launch_vars(self) -> list:
        """The reusable launch-variable library (shape-coerced)."""
        self._init()
        return launch_custom_vars.coerce_custom_vars(self._settings.get("custom_launch_vars"))

    async def set_custom_launch_vars(self, vars: list) -> list:
        """Persist the whole library; return the stored (coerced) list."""
        self._init()
        clean = launch_custom_vars.coerce_custom_vars(vars)
        self._settings["custom_launch_vars"] = clean
        self._save()
        return clean

    async def get_ui_prefs(self) -> dict:
        self._init()
        prefs = self._settings.get("ui_prefs")
        return dict(prefs) if isinstance(prefs, dict) else {}

    async def set_ui_prefs(self, updates: dict) -> bool:
        # A None value removes that key.
        self._init()
        prefs = self._settings.get("ui_prefs")
        # Copy: an unset key aliases the shared DEFAULTS dict; never mutate it.
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        if isinstance(updates, dict):
            for key, value in updates.items():
                if value is None:
                    prefs.pop(str(key), None)
                else:
                    prefs[str(key)] = str(value)
        self._settings["ui_prefs"] = prefs
        self._save()
        return True

    async def get_ui_modules(self) -> dict:
        """The user-disabled module set (generic ids + power/learning folded from
        their native settings). The frontend derives the effective state."""
        self._init()
        return {"disabled": self._user_disabled_all()}

    async def set_ui_module(self, module_id: str, disabled: bool) -> dict:
        """Persist a module state and reconcile affected runtime ownership."""
        self._init()
        if self._module_monitor_only(module_id):
            return {"disabled": self._user_disabled_all()}
        disabled = bool(disabled)
        if module_id == "power" and self._capped_ryzenadj_max() is not None:
            await self.set_tdp_control_enabled(not disabled)
            self._sync_sampler()
            return {"disabled": self._user_disabled_all()}
        fans_were_on = self._module_enabled("fanControl")
        charge_generation = None
        if module_id in self._MODULE_SETTING:
            charge_generation = self._cancel_charge_limit_reconcile(
                "module_changed",
                preserve_candidate=not (
                    disabled and module_id in ("system", "chargeLimit")
                ),
            )
            self._settings[self._MODULE_SETTING[module_id]] = not disabled
        elif module_id in self._GENERIC_MODULES:
            charge_generation = self._cancel_charge_limit_reconcile(
                "module_changed",
                preserve_candidate=not (
                    disabled and module_id in ("system", "chargeLimit")
                ),
            )
            cur = set(self._disabled_modules())
            cur.add(module_id) if disabled else cur.discard(module_id)
            self._settings["disabled_modules"] = sorted(cur)
        else:
            return {"disabled": self._user_disabled_all()}  # unknown id → no-op
        if disabled and module_id in ("system", "chargeLimit"):
            self._clear_charge_limit_full_once()
        if fans_were_on and not self._module_enabled("fanControl"):
            self._settings["fan_release_pending"] = True
        release_requested = (
            dict(targets.requested)
            if module_id == "power"
            and disabled
            and (targets := getattr(self, "_tdp_targets", None)) is not None
            else {}
        )
        if module_id == "power":
            self._tdp_handing_back = disabled
        self._save_or_retry()
        if (
            module_id == "power"
            and not disabled
            and self._retired_experimental_tdp_unlock()
        ):
            activated = await self.set_tdp_control_enabled(True)
            if not activated:
                if self._tdp_control_on():
                    await self.set_tdp_control_enabled(False)
                self._sync_sampler()
                return {"disabled": self._user_disabled_all()}
        if module_id == "chargeLimit":
            if not self._module_enabled("chargeLimit"):
                self._publish_charge_limit_handoff(charge_generation)
                await self._drain_charge_limit_writes()
            else:
                await self._apply_charge_limit_intent(charge_generation)
            self._sync_sampler()
            return {"disabled": self._user_disabled_all()}
        if module_id == "power":
            if not disabled:
                self._tdp_yielded = False
        early_release = None
        if module_id == "power" and disabled and self._power_uses_levels():
            # The level's ceilings must be gone before the CPU window and GPU clock
            # re-apply on the same nodes, or they would adopt them as their baseline.
            early_release = bool(await self._offload_call(self._restore_power_handoff))
        self._reapply_all()
        if module_id == "power" and not disabled:
            await self._take_tdp_if_hhd_manages()
        if module_id == "system" and disabled:
            self._publish_charge_limit_handoff(self._charge_limit_generation)
            await self._release_gpu_clock("module-disabled")
            await self._drain_charge_limit_writes()
        # Turning the power module off = stepping aside; hand HHD's TDP back, same
        # as set_tdp_control_enabled(False). Otherwise no manager drives the TDP.
        if module_id == "power" and disabled:
            released = (
                early_release
                if early_release is not None
                else bool(await self._offload_call(self._restore_power_handoff))
            )
            if hasattr(self, "_tdp_backend"):
                self._remember_tdp_observation(
                    await self._offload_call(self._observe_tdp_sync)
                )
                self._tdp_targets = None
                self._tdp_status = "unverifiable" if released else "rejected"
                self._tdp_reason = "module_disabled" if released else "release_failed"
                self._record_tdp_transition(
                    (
                        "module-disabled"
                        if released
                        else "module-disable-release-failed"
                    ),
                    action="release",
                    requested=release_requested,
                )
        self._sync_sampler()  # learning may have (un)gained a consumer
        return {"disabled": self._user_disabled_all()}

    async def reset_modules(self) -> dict:
        """Reset the customization layout. Leaves the functional switches (TDP control,
        telemetry) as-is; a visual reset must not silently re-enable them."""
        self._init()
        self._cancel_charge_limit_reconcile(
            "module_reset", preserve_candidate=True
        )
        self._settings["disabled_modules"] = []
        self._save()
        self._reapply_all()
        self._sync_sampler()
        return {"disabled": self._user_disabled_all()}

    async def check_update(self, force: bool = False) -> dict:
        self._init()
        inbox = self._health_inbox
        result = await asyncio.to_thread(self_updater.check, force)
        if inbox is self._health_inbox and isinstance(result, dict) and not result.get("cached"):
            if result.get("error") and not getattr(self, "_update_check_failed", False):
                self._health_signal("panel_update_check_failed")
            self._update_check_failed = bool(result.get("error"))
        return result

    async def install_update(self) -> dict:
        self._init()
        inbox = self._health_inbox
        result = await asyncio.to_thread(self_updater.install)
        if inbox is self._health_inbox and isinstance(result, dict) and result.get("message") != "no_asset":
            self._health_signal("panel_update_staged" if result.get("ok") else "panel_update_install_failed")
        return result

    async def _retire_older_copies(self) -> None:
        for older in await asyncio.to_thread(self_updater.retire_older_copies, self._decky_plugins_root()):
            decky.logger.warning("Older copy retired: v%s in %s", older["version"], older["folder"])

    async def restart_loader(self) -> None:
        # Fire-and-forget: restarts Decky to load the just-installed files.
        self_updater.restart_loader()

    def _themes_root(self) -> Path:
        decky_home = os.environ.get("DECKY_HOME")
        if decky_home:
            return Path(decky_home) / "themes"
        user_home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        return Path(user_home) / "homebrew" / "themes"

    def _decky_plugins_root(self) -> Path:
        return self._themes_root().parent / "plugins"

    def _theme_receipts_path(self) -> Path:
        return Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / _THEME_EXTENSION_RECEIPTS_FILE

    def _theme_storage(self) -> theme_storage.ThemeStorage:
        store = getattr(self, "_theme_storage_store", None)
        if store is None:
            store = theme_storage.ThemeStorage(Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / _THEME_STORAGE_DIR)
            self._theme_storage_store = store
        return store

    def _support_theme_storage(self) -> dict:
        return {"storage": self._theme_storage().summary()}

    def _theme_activation_recovery_path(self) -> Path:
        return Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / _THEME_ACTIVATION_RECOVERY_FILE

    def _theme_report_diagnostics(self) -> dict:
        activation = self._theme_activation_recovery_path()
        inventory = self._installed_theme_inventory()
        return {
            # Up front so the diary's bounded section snapshot never cuts it off.
            "early_themes": [theme["name"] for theme in inventory["installed"] if theme["early"]],
            "transactions": theme_packages.theme_transaction_diagnostics(self._themes_root()),
            "activation_phase": theme_activation.theme_activation_phase(activation),
            "activation_quarantined": activation.with_name(f"{activation.name}.quarantined").exists(),
            "recent_failures": [
                {key: entry[key] for key in ("operation", "code", "count")}
                for entry in self._theme_failures()
            ],
            "unreadable_theme_folders": self._unreadable_theme_folders(),
            **inventory,
            "health": self._theme_health_summary(),
            "catalog": self._theme_catalog_summary(),
            "channels": self._theme_channels().diagnostics(),
        }

    def _theme_catalog_summary(self) -> dict:
        try:
            return self._remote_themes().diagnostics()
        except Exception as error:  # noqa: BLE001
            return {"unavailable": type(error).__name__}

    def _theme_health_summary(self) -> dict:
        try:
            return {
                "folders": theme_health.summary(theme_health.scan(self._themes_root())),
                "cleanup": theme_health.undo_state(self._themes_root()),
                "panel": theme_health.internal_panel_mode(),
            }
        except Exception as error:  # noqa: BLE001
            return {"unavailable": type(error).__name__}

    def _installed_theme_inventory(self) -> dict:
        """Hooandee themes by name; other themes and CSS Loader profiles can carry personal names,
        so they are only counted, grouped by the CSS Loader target they declare."""
        installed = []
        other_active = 0
        other_targets: dict[str, int] = {}
        early_installs = self._theme_early_installs()
        try:
            folders = sorted(entry for entry in self._themes_root().iterdir() if entry.is_dir())
        except OSError:
            folders = []

        def read_json(path: Path):
            try:
                if path.stat().st_size > _THEME_MANIFEST_SCAN_BYTES:
                    return None
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            return value if isinstance(value, dict) else None

        for folder in folders[:_THEME_FOLDER_SCAN_LIMIT]:
            manifest = read_json(folder / "theme.json")
            if manifest is None:
                continue
            config = read_json(folder / "config_USER.json") or {}
            active = config.get("active") is True
            if not (folder / "panel-theme.json").is_file():
                other_active += active
                if active:
                    target = manifest.get("target")
                    key = target.strip().lower() if isinstance(target, str) else ""
                    key = key if key in _THEME_TARGETS else "other"
                    other_targets[key] = other_targets.get(key, 0) + 1
                continue
            installed.append({
                "name": str(manifest.get("name", ""))[:80],
                "version": str(manifest.get("version", ""))[:32],
                "active": active,
                "runtime": (folder / "panel-extension.js").is_file(),
                "early": early_installs.get(str(manifest.get("name", ""))) == manifest.get("version"),
                "sections": {
                    key: value
                    for key, value in config.items()
                    if isinstance(key, str) and key.startswith("Estilizar ") and isinstance(value, str)
                },
            })
        return {
            "installed": installed,
            "other_active_themes": other_active,
            "other_active_targets": other_targets,
        }

    def _installed_theme_versions(self) -> dict[str, str]:
        versions = {theme["name"]: theme["version"] for theme in self._installed_theme_inventory()["installed"]}
        unmarked = theme_packages.unmarked_gallery_version(Path(self._themes_root()))
        if unmarked:
            versions["Hooandee Gallery"] = unmarked
        return {name: version.removeprefix("v") for name, version in versions.items()}

    def _theme_early_installs(self) -> dict[str, str]:
        """Installed theme name to the early version it was installed as."""
        try:
            value = json.loads((Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / _THEME_EARLY_INSTALLS_FILE).read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(value, dict):
            return {}
        return {name: version for name, version in value.items() if isinstance(version, str)}

    def _remember_prepared_theme(self, result: dict, *, early: bool) -> None:
        if result.get("ok") and isinstance(result.get("transaction"), str):
            if getattr(self, "_prepared_themes", None) is None:
                self._prepared_themes: dict[str, tuple[str, str, bool]] = {}
            self._prepared_themes[result["transaction"]] = (str(result.get("theme_name", "")), str(result.get("version", "")), early)

    def _record_committed_theme(self, transaction: str) -> None:
        theme = (getattr(self, "_prepared_themes", None) or {}).pop(transaction, None)
        if theme is None:
            return
        name, version, early = theme
        if journal.active is not None:
            journal.active.write("INFO", "themes", "installed", theme=name, version=version, early=early)
        installs = self._theme_early_installs()
        if early:
            installs[name] = version
        elif installs.pop(name, None) is None:
            return
        try:
            atomic_json_save(os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, _THEME_EARLY_INSTALLS_FILE), installs)
        except OSError as error:
            journal.write_failed(_THEME_EARLY_INSTALLS_FILE, name, error)

    def _unreadable_theme_folders(self) -> int:
        unreadable = 0
        try:
            folders = [entry for entry in self._themes_root().iterdir() if entry.is_dir()]
        except OSError:
            return 0
        for folder in folders[:_THEME_FOLDER_SCAN_LIMIT]:
            manifest = folder / "theme.json"
            if not manifest.is_file():
                continue
            try:
                readable = manifest.stat().st_size <= _THEME_MANIFEST_SCAN_BYTES and isinstance(
                    json.loads(manifest.read_text(encoding="utf-8")), dict
                )
            except (OSError, ValueError):
                readable = False
            unreadable += not readable
        return unreadable

    def _theme_failures(self) -> deque:
        failures = getattr(self, "_theme_failure_history", None)
        if failures is None:
            failures = deque(maxlen=_THEME_FAILURE_HISTORY)
            self._theme_failure_history = failures
        return failures

    def _ui_diagnostics(self) -> deque:
        entries = getattr(self, "_ui_diagnostic_history", None)
        if entries is None:
            entries = deque(maxlen=_UI_DIAGNOSTIC_HISTORY)
            self._ui_diagnostic_history = entries
        return entries

    def _ui_diagnostics_snapshot(self) -> list[dict]:
        return [{key: entry[key] for key in ("area", "code", "count")} for entry in self._ui_diagnostics()]

    def _configured_analytics_token(self) -> str | None:
        if self._analytics_disabled or os.getenv("PDC_ANALYTICS_OPT_IN", "1") != "1":
            return None
        token = os.getenv("PDC_POSTHOG_PROJECT_TOKEN", "__PDC_PROJECT_TOKEN__")
        return token if re.fullmatch(r"phc_[a-zA-Z0-9_-]+", token) else None

    def _analytics_token(self) -> str | None:
        return self._configured_analytics_token() if self._analytics_allowed else None

    def _analytics_lock(self):
        if self._analytics_setting_lock is None:
            self._analytics_setting_lock = asyncio.Lock()
        return self._analytics_setting_lock

    def _enable_analytics(self):
        if self._configured_analytics_token() and not self._analytics_allowed:
            self._update_check_failed = False
            self._tdp_alert = None
            self._analytics_loop = asyncio.get_running_loop()
            self._health_inbox = _HealthInbox(self._drain_health)
            self._analytics_allowed = True

    async def freeze_lost_copies(self) -> dict:
        """Called by the interface as it starts, which proves Decky routes to this process."""
        outcome = await asyncio.to_thread(plugin_copies.freeze_older_copies)
        if outcome:
            decky.logger.warning("Older Panel copies still running: %s", json.dumps(outcome, sort_keys=True))
            if "frozen_with_lock" in outcome.values():
                pixel_transport.discard_lock()
            self._reapply_all()
        return {str(pid): result for pid, result in outcome.items()}

    async def product_analytics_enabled(self) -> bool:
        if self._analytics_allowed is None and self._configured_analytics_token():
            async with self._analytics_lock():
                if self._analytics_allowed is None:
                    marker = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "analytics-disabled"
                    try:
                        await asyncio.to_thread(marker.lstat)
                    except FileNotFoundError:
                        self._enable_analytics()
                        from analytics_queue import AnalyticsQueue
                        queue = AnalyticsQueue(marker.parent)
                        if await asyncio.to_thread(queue.path.is_dir):
                            token = self._analytics_token()
                            if token and self._analytics_task is None:
                                self._analytics_task = asyncio.create_task(
                                    self._deliver_product_events(token, [], time.time())
                                )
                    except OSError:
                        return False
                    else:
                        self._analytics_allowed = False
        return self._analytics_token() is not None

    async def product_analytics_pending_disable(self) -> bool:
        return self._analytics_pending_disable

    async def set_product_analytics(self, enabled: bool) -> bool:
        if type(enabled) is not bool:
            raise ValueError("invalid_preference")
        async with self._analytics_lock():
            marker = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "analytics-disabled"
            if not enabled:
                self._analytics_allowed = False
                self._stop_analytics()
                self._analytics_pending_disable = True
                from analytics_queue import AnalyticsQueue
                try:
                    await asyncio.to_thread(marker.touch, mode=0o600)
                finally:
                    await asyncio.to_thread(AnalyticsQueue(marker.parent).clear)
            else:
                if not self._configured_analytics_token():
                    return False
                if self._analytics_allowed is False or await asyncio.to_thread(os.path.lexists, marker):
                    from analytics_queue import AnalyticsQueue
                    await asyncio.to_thread(AnalyticsQueue(marker.parent).clear)
                await asyncio.to_thread(marker.unlink, missing_ok=True)
                self._enable_analytics()
                # Cancellation before the first coroutine step skips its finally block.
                if self._analytics_task is not None and self._analytics_task.cancelled():
                    self._analytics_task = None
            self._analytics_pending_disable = False
            return self._analytics_token() is not None

    def _health_signal(self, signal: str, event: str = "health_signal") -> None:
        inbox = self._health_inbox
        if inbox is not None:
            inbox.post(signal, event)

    def _drain_health(self, inbox):
        if inbox is not self._health_inbox:
            return
        with inbox.lock:
            pending, inbox.pending = inbox.pending, []
        for signal, event, observed_at in pending:
            self._queue_health(signal, observed_at, event)

    def _queue_health(self, signal: str, observed_at: float | None = None, event: str = "health_signal") -> None:
        if self._analytics_disabled or not self._analytics_loop:
            return
        if self._health_pending is None:
            self._health_pending = []
            self._health_timer = self._analytics_loop.call_later(2, self._flush_health)
        pending = self._health_pending
        if len(pending) < 32 and (event == "game_context" or not pending or pending[-1][:2] != (event, signal)):
            pending.append((event, signal, observed_at if observed_at is not None else time.time()))
        if signal == "panel_update_staged" and self._health_timer:
            self._health_timer.cancel()
            self._flush_health()

    def _flush_health(self) -> None:
        self._health_timer = None
        if self._analytics_task is not None or not self._health_pending:
            return
        now = time.time()
        events = [[event, key, round((now - at) * 1000)]
                  for event, key, at in self._health_pending]
        self._health_pending = None
        self._queue_product_events(events)

    async def record_product_events(self, events: list) -> str:
        if not await self.product_analytics_enabled():
            return "disabled"
        return self._queue_product_events(events)

    def _queue_product_events(self, events: list) -> str:
        token = self._analytics_token()
        if not token or not isinstance(events, list) or not 0 < len(events) <= 32:
            return "disabled"
        if self._analytics_task is not None:
            if self._deferred_analytics is None:
                self._deferred_analytics = (events, time.time())
                return "queued"
            return "busy"
        self._analytics_task = asyncio.create_task(self._deliver_product_events(token, events, time.time()))
        return "queued"

    async def _deliver_product_events(self, token: str, events: list, now: float) -> None:
        def load():
            from product_analytics import start
            return start(decky.DECKY_PLUGIN_SETTINGS_DIR, token, self._themes_root(),
                         getattr(getattr(self, "_device", None), "key", None),
                         getattr(self, "_running_version", None),
                         getattr(getattr(self, "_store", None), "missing_at_load", False))

        try:
            if self._product_analytics is None:
                self._product_analytics = await asyncio.to_thread(load)
            if not events:
                self._product_analytics.sender.wake()
                return
            await self._product_analytics.deliver(events, now)
        except Exception:
            if self._product_analytics is None:
                self._analytics_disabled = True
        finally:
            self._analytics_task = None
            if self._health_pending and not self._health_timer and not self._analytics_disabled:
                self._flush_health()
            if self._analytics_task is None and self._deferred_analytics:
                pending, at = self._deferred_analytics
                self._deferred_analytics = None
                if self._analytics_token() == token:
                    self._analytics_task = asyncio.create_task(self._deliver_product_events(token, pending, at))

    async def record_ui_event(self, area: str, action: str, detail: str = "", ok: bool = True) -> bool:
        diary = journal.active
        if diary is None:
            return False
        area = area if isinstance(area, str) and _UI_EVENT_NAME.match(area) else "unknown"
        action = action if isinstance(action, str) and _UI_EVENT_NAME.match(action) else "unknown"
        diary.write("INFO" if ok else "WARNING", "ui", action, area=area,
                    detail=" ".join(str(detail).split())[:400], ok=bool(ok))
        return True

    async def record_ui_diagnostic(self, area: str, code: str, detail: str = "") -> bool:
        area = area if isinstance(area, str) and _UI_DIAGNOSTIC_AREA.match(area) else "unknown"
        code = code if isinstance(code, str) and _THEME_FAILURE_CODE.match(code) else "unknown"
        detail = " ".join(str(detail).split())[:_THEME_FAILURE_MESSAGE_CHARS]
        entries = self._ui_diagnostics()
        entry = {"area": area, "code": code, "detail": detail}
        if entries and {key: entries[-1][key] for key in entry} == entry:
            entries[-1]["count"] += 1
            return True
        entries.append({**entry, "count": 1})
        decky.logger.warning(
            "UI diagnostic %s",
            json.dumps(entry, separators=(",", ":"), ensure_ascii=False),
        )
        return True

    async def record_theme_failure(self, operation: str, code: str, message: str) -> bool:
        operation = operation if operation in _THEME_FAILURE_OPERATIONS else "unknown"
        code = code if isinstance(code, str) and _THEME_FAILURE_CODE.match(code) else "unknown"
        message = " ".join(str(message).split())[:_THEME_FAILURE_MESSAGE_CHARS]
        failures = self._theme_failures()
        entry = {"operation": operation, "code": code, "message": message}
        if failures and {key: failures[-1][key] for key in entry} == entry:
            failures[-1]["count"] += 1
            return True
        failures.append({**entry, "count": 1})
        decky.logger.warning(
            "Theme operation failed %s",
            json.dumps(entry, separators=(",", ":"), ensure_ascii=False),
        )
        return True

    def _remote_themes(self) -> theme_remote.ThemeRemoteService:
        service = getattr(self, "_theme_remote_service", None)
        if service is None:
            service = self._new_theme_remote_service()
            self._theme_remote_service = service
        return service

    def _new_theme_remote_service(self) -> theme_remote.ThemeRemoteService:
        channel = _OFFICIAL_THEME_CHANNEL
        transport = theme_transport.ThemeHttpTransport(
            channel.pages_base_url, logger=decky.logger,
            stopping=lambda: not getattr(self, "_theme_accepting_work", True),
        )
        cache = theme_remote.ThemeCatalogCacheStore(
            os.path.join(
                decky.DECKY_PLUGIN_SETTINGS_DIR,
                _THEME_CATALOG_CACHE_FILE,
            )
        )
        return theme_remote.ThemeRemoteService(
            channel,
            transport=transport,
            runtime_versions=lambda: theme_remote.ThemeRuntimeVersions(
                panel=read_version(),
            ),
            cache=cache,
            early_cache=theme_remote.ThemeCatalogCacheStore(
                os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, _THEME_EARLY_CACHE_FILE)
            ),
            cache_error_logger=lambda error_name: decky.logger.warning(
                "Theme catalog cache unavailable (%s)",
                error_name,
            ),
        )

    async def check_theme_releases(
        self,
        force: bool = False,
    ) -> dict:
        self._init()
        if not isinstance(force, bool):
            return {
                "status": "recoverable-failure",
                "code": "invalid_descriptor",
                "retryable": False,
            }

        def discover() -> dict:
            return self._remote_themes().check_releases(force)

        try:
            return await self._offload_theme_call(discover)
        except theme_packages.ThemePackageError as error:
            return {
                "status": "recoverable-failure",
                "code": error.code,
                "retryable": False,
            }
        except Exception as error:  # noqa: BLE001
            decky.logger.error(
                "Remote theme discovery failed: %s",
                type(error).__name__,
            )
            return {
                "status": "recoverable-failure",
                "code": "invalid_descriptor",
                "retryable": True,
            }

    async def prepare_remote_theme_install(
        self,
        theme_id: str,
        expected_version: str,
    ) -> dict:
        self._init()
        if (
            not isinstance(theme_id, str)
            or _SAFE_THEME_ID.fullmatch(theme_id) is None
        ):
            return {"ok": False, "code": "unsupported_theme", "theme_id": theme_id}
        if (
            not isinstance(expected_version, str)
            or _STABLE_THEME_VERSION.fullmatch(expected_version) is None
        ):
            return {"ok": False, "code": "invalid_descriptor", "theme_id": theme_id}

        def prepare() -> dict:
            if self._theme_channels().lists(theme_id):
                raise theme_remote.ThemeRemoteError("publication_changed", "The signed list decides for this theme")
            service = self._remote_themes()
            return service.prepare_install(
                theme_id,
                expected_version,
                self._themes_root(),
                self._theme_receipts_path(),
            )

        inbox = self._health_inbox
        try:
            result = await self._offload_theme_call(prepare)
            self._remember_prepared_theme(result, early=False)
            return result
        except theme_packages.ThemePackageError as error:
            # The package checks' own sentence names the cause (PDC-TM74: a bare unsafe_archive did not).
            reason = _theme_package_reason(error)
            decky.logger.warning("Remote theme prepare rejected (%s: %s)", error.code, reason)
            return {"ok": False, "code": error.code, "theme_id": theme_id, "reason": reason}
        except theme_remote.ThemeRemoteError as error:
            decky.logger.warning("Remote theme prepare rejected (%s)", error.code)
            if error.code == "publication_changed" and inbox is self._health_inbox:
                self._health_signal("theme_publication_changed")
            return {"ok": False, "code": error.code, "theme_id": theme_id}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Remote theme prepare failed: %s", type(error).__name__)
            return {"ok": False, "code": "install_failed", "theme_id": theme_id}

    async def check_theme_early(self, force: bool = False) -> dict:
        self._init()
        if not isinstance(force, bool):
            return {"status": "recoverable-failure", "code": "invalid_descriptor", "retryable": False}
        try:
            return await self._offload_theme_call(lambda: self._remote_themes().check_early(force))
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Early theme discovery failed: %s", type(error).__name__)
            return {"status": "recoverable-failure", "code": "invalid_descriptor", "retryable": True}

    def _theme_channels(self) -> theme_channels.ThemeChannelService:
        service = getattr(self, "_theme_channel_service", None)
        if service is None:
            settings = decky.DECKY_PLUGIN_SETTINGS_DIR
            base = _OFFICIAL_THEME_CHANNEL.pages_base_url
            service = self._theme_channel_service = theme_channels.ThemeChannelService(
                base,
                transport=theme_transport.ThemeHttpTransport(base, logger=decky.logger),
                remote=self._remote_themes(),
                connect=connect_client.ConnectClient(
                    _CONNECT_ORIGIN, os.path.join(settings, _CONNECT_SESSION_FILE), second=_CONNECT_SECOND_ORIGIN,
                ),
                choices=release_channels.ChannelChoices(os.path.join(settings, _THEME_CHANNELS_FILE)),
                newest=release_channels.NewestList(
                    os.path.join(settings, _THEME_RELEASES_FILE), base, release_signature.RELEASE_KEYS,
                ),
                record=theme_access.AccessRecord(os.path.join(settings, _THEME_ACCESS_FILE)),
                keeps=theme_keeps.ThemeKeeps(os.path.join(settings, _THEME_KEEPS_FILE), os.path.join(settings, _THEME_COPIES_DIR)),
                panel_version=read_version,
                installed=self._installed_theme_versions,
            )
        return service

    async def _connect_call(self, action: str, call) -> dict:
        self._init()
        try:
            answer = await self._offload_channel_call(lambda: call(self._theme_channels())) or {}
            # Asked every few seconds while the person is on their phone: only the end of it is worth a line.
            if answer.get("linked") is not False:
                decky.logger.info("Connect %s ok%s", action, f" ({answer['access']})" if "access" in answer else "")
            return {"ok": True, **answer}
        except connect_client.ConnectError as error:
            decky.logger.info("Connect %s refused (%s, reference %s)", action, error.code, error.reference)
            return {"ok": False, "code": error.code, "retryAfter": error.retry_after}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Connect %s failed: %s", action, type(error).__name__)
            return {"ok": False, "code": "unavailable", "retryAfter": None}

    async def check_theme_channels(self, force: bool = False) -> dict:
        self._init()
        try:
            answer = await self._offload_channel_call(lambda: self._theme_channels().check(force is True))
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme channel check failed: %s", type(error).__name__)
            return {"status": "unavailable", "code": "invalid_descriptor"}
        # Apart, so a Connect that does not answer never holds the themes back.
        executor = getattr(self, "_theme_channel_executor", None)
        if executor is not None:
            executor.submit(self._theme_channels().close_pending)
        return answer

    async def review_theme_access(self) -> bool:
        """Whether the early builds on this device may stay. True when the answer may have changed."""
        self._init()
        try:
            return await self._offload_channel_call(lambda: self._theme_channels().review())
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme access review failed: %s", type(error).__name__)
            return False

    async def set_theme_channel(self, theme_id: str, channel: str) -> dict:
        self._init()
        if not isinstance(theme_id, str) or not isinstance(channel, str):
            return {"ok": False, "code": "invalid_descriptor"}
        try:
            await self._offload_theme_call(lambda: self._theme_channels().choose(theme_id, channel))
            return {"ok": True}
        except (ValueError, OSError) as error:
            decky.logger.warning("Theme channel not saved: %s", type(error).__name__)
            return {"ok": False, "code": "invalid_descriptor"}

    async def prepare_channel_theme_install(self, theme_id: str, expected_version: str) -> dict:
        """Installs the build the theme's channel points at, from Pages or, when it is early, from Connect."""
        self._init()
        if (
            not isinstance(theme_id, str) or _SAFE_THEME_ID.fullmatch(theme_id) is None
            or not isinstance(expected_version, str) or _STABLE_THEME_VERSION.fullmatch(expected_version) is None
        ):
            return {"ok": False, "code": "invalid_descriptor"}
        try:
            result, early = await self._offload_channel_call(lambda: self._theme_channels().prepare_install(
                theme_id, expected_version, self._themes_root(), self._theme_receipts_path(),
            ))
            self._remember_prepared_theme(result, early=early)
            return result
        except theme_packages.ThemePackageError as error:
            reason = _theme_package_reason(error)
            decky.logger.warning("Channel theme install rejected (%s: %s)", error.code, reason)
            return {"ok": False, "code": error.code, "reason": reason}
        except theme_remote.ThemeRemoteError as error:
            decky.logger.warning(
                "Channel theme install rejected (%s, reference %s)",
                error.code, getattr(error.__cause__, "reference", None),
            )
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Channel theme install failed: %s", type(error).__name__)
            return {"ok": False, "code": "install_failed"}

    async def get_connect_access(self, theme_id: str) -> dict:
        if not isinstance(theme_id, str) or _SAFE_THEME_ID.fullmatch(theme_id) is None:
            return {"ok": False, "code": "unsupported_theme"}
        return await self._connect_call("access", lambda channels: {"access": channels.access(theme_id)})

    async def start_connect_link(self) -> dict:
        self._init()
        name = getattr(self._device, "display_name", None) or "Panel de Control"
        return await self._connect_call("link", lambda channels: channels.start_link(name))

    async def check_connect_link(self, user_code: str) -> dict:
        return await self._connect_call("link", lambda channels: {"linked": channels.finish_link(user_code)})

    async def cancel_connect_link(self, reason: str, user_code: str) -> dict:
        reason = reason if reason in _CONNECT_LINK_ENDS else "gone"

        def cancel(channels):
            ended = channels.cancel_link(reason, user_code)
            if ended is not None:
                decky.logger.info("Connect link ended (%s after %s s, %s checks)", ended["reason"], ended["seconds"], ended["checks"])
            return {"linked": False}

        return await self._connect_call("link", cancel)

    async def unlink_connect(self) -> dict:
        return await self._connect_call("unlink", lambda channels: channels.unlink())

    async def early_theme_archive_folder(self) -> str:
        """Where the zip picker opens: the user's Downloads folder, else their home."""
        home = decky.DECKY_USER_HOME
        downloads = os.path.join(home, "Downloads")
        return downloads if os.path.isdir(downloads) else home

    async def prepare_early_theme_install(self, archive_path: str, catalog_id: str | None = None) -> dict:
        """Installs a theme zip the user picked, only if it is byte for byte a published early build."""
        self._init()
        if not isinstance(archive_path, str) or not archive_path or len(archive_path) > 4096:
            return {"ok": False, "code": "invalid_archive"}
        if catalog_id is not None and (
            not isinstance(catalog_id, str) or _SAFE_THEME_ID.fullmatch(catalog_id) is None
        ):
            return {"ok": False, "code": "unsupported_theme"}

        def prepare() -> dict:
            return self._remote_themes().prepare_early_install(
                archive_path,
                self._themes_root(),
                self._theme_receipts_path(),
                catalog_id=catalog_id,
                accepts=self._theme_channels().accepts,
            )

        try:
            result = await self._offload_theme_call(prepare)
            decky.logger.info("Early theme prepared (%s %s)", result.get("catalogId"), result.get("version"))
            self._remember_prepared_theme(result, early=True)
            return result
        except theme_packages.ThemePackageError as error:
            reason = _theme_package_reason(error)
            decky.logger.warning("Early theme install rejected (%s: %s)", error.code, reason)
            return {"ok": False, "code": error.code, "reason": reason}
        except theme_remote.ThemeRemoteError as error:
            decky.logger.warning("Early theme install rejected (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Early theme install failed: %s", type(error).__name__)
            return {"ok": False, "code": "install_failed"}

    async def commit_theme_install(self, transaction: str) -> dict:
        self._init()
        try:
            result = await self._offload_theme_call(lambda: theme_packages.commit_theme_install(
                transaction,
                self._themes_root(),
                receipts_path=self._theme_receipts_path(),
            ))
            if result.get("ok"):
                self._record_committed_theme(transaction)
            return result
        except theme_packages.ThemePackageError as error:
            decky.logger.warning("Theme package commit rejected (%s): %s", error.code, error)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme package commit failed: %s", error)
            return {"ok": False, "code": "commit_failed"}

    async def discard_theme_extension_receipt(self, catalog_id: str) -> dict:
        self._init()
        if (
            not isinstance(catalog_id, str)
            or _SAFE_THEME_ID.fullmatch(catalog_id) is None
        ):
            return {"ok": False, "code": "unsupported_theme"}
        try:
            return await self._offload_theme_call(
                lambda: theme_packages.discard_orphaned_theme_receipt(
                    catalog_id,
                    self._themes_root(),
                    self._theme_receipts_path(),
                )
            )
        except theme_packages.ThemePackageError as error:
            decky.logger.warning("Theme receipt discard rejected (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.warning(
                "Theme receipt discard failed (%s)",
                type(error).__name__,
            )
            return {"ok": False, "code": "discard_failed"}

    async def rollback_theme_install(self, transaction: str) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(lambda: theme_packages.rollback_theme_install(
                transaction,
                self._themes_root(),
                receipts_path=self._theme_receipts_path(),
            ))
        except theme_packages.ThemePackageError as error:
            decky.logger.error("Theme package rollback rejected (%s): %s", error.code, error)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme package rollback failed: %s", error)
            return {"ok": False, "code": "rollback_failed"}

    async def get_theme_install_recoveries(self) -> dict:
        self._init()
        try:
            recoveries = await self._offload_theme_call(
                lambda: theme_packages.recover_theme_transactions(
                    self._themes_root(),
                    receipts_path=self._theme_receipts_path(),
                )
            )
            return {"ok": True, "code": "ready", "recoveries": recoveries}
        except theme_packages.ThemePackageError as error:
            decky.logger.error("Theme package recovery blocked (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme package recovery inspection failed: %s", error)
            return {"ok": False, "code": "recovery_failed"}

    async def acknowledge_theme_install_rollback(self, transaction: str) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_packages.acknowledge_theme_rollback(
                    transaction,
                    self._themes_root(),
                    receipts_path=self._theme_receipts_path(),
                )
            )
        except theme_packages.ThemePackageError as error:
            decky.logger.error("Theme rollback acknowledgement rejected (%s): %s", error.code, error)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme rollback acknowledgement failed: %s", error)
            return {"ok": False, "code": "acknowledgement_failed"}

    async def begin_theme_activation(self, snapshot: dict) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_activation.begin_theme_activation(
                    snapshot,
                    self._theme_activation_recovery_path(),
                )
            )
        except theme_activation.ThemeActivationJournalError as error:
            decky.logger.warning("Theme activation journal rejected (%s): %s", error.code, error)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme activation journal failed: %s", type(error).__name__)
            return {"ok": False, "code": "journal_failed"}

    async def get_theme_activation_recovery(self) -> dict:
        self._init()
        try:
            recovery = await self._offload_theme_call(
                lambda: theme_activation.get_theme_activation_recovery(
                    self._theme_activation_recovery_path(),
                )
            )
            return {"ok": True, "code": "ready", "recovery": recovery}
        except theme_activation.ThemeActivationJournalError as error:
            decky.logger.error("Theme activation recovery blocked (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme activation recovery failed: %s", type(error).__name__)
            return {"ok": False, "code": "recovery_failed"}

    async def settle_theme_activation(self, transaction: str) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_activation.mark_theme_activation_settled(
                    transaction,
                    self._theme_activation_recovery_path(),
                )
            )
        except theme_activation.ThemeActivationJournalError as error:
            decky.logger.error("Theme activation settlement rejected (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme activation settlement failed: %s", type(error).__name__)
            return {"ok": False, "code": "settlement_failed"}

    async def acknowledge_theme_activation(self, transaction: str) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_activation.acknowledge_theme_activation(
                    transaction,
                    self._theme_activation_recovery_path(),
                )
            )
        except theme_activation.ThemeActivationJournalError as error:
            decky.logger.error("Theme activation acknowledgement rejected (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Theme activation acknowledgement failed: %s", type(error).__name__)
            return {"ok": False, "code": "acknowledgement_failed"}

    async def list_theme_extensions(self) -> list[dict]:
        self._init()
        try:
            receipts = await self._offload_theme_call(
                lambda: theme_packages.list_theme_extensions(
                    self._themes_root(),
                    self._theme_receipts_path(),
                )
            )
            return [
                {
                    "catalogId": receipt["catalogId"],
                    "cssLoaderName": receipt["cssLoaderName"],
                    "version": receipt["version"],
                    "abiVersion": receipt["abiVersion"],
                    "sha256": receipt["sha256"],
                }
                for receipt in receipts
            ]
        except Exception as error:
            decky.logger.warning(
                "Theme extension inventory unavailable (%s)",
                type(error).__name__,
            )
            raise RuntimeError("extension_unavailable") from None

    async def get_theme_patch_labels(self, catalog_id: str, css_loader_name: str) -> dict:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_packages.theme_patch_labels(
                    self._themes_root(),
                    catalog_id,
                    css_loader_name,
                )
            )
        except Exception as error:  # noqa: BLE001
            decky.logger.warning(
                "Theme patch labels unavailable (%s)",
                type(error).__name__,
            )
            return {}

    async def get_theme_actions(self, catalog_id: str, css_loader_name: str) -> list:
        self._init()
        try:
            return await self._offload_theme_call(
                lambda: theme_packages.theme_actions(
                    self._themes_root(),
                    catalog_id,
                    css_loader_name,
                )
            )
        except Exception as error:  # noqa: BLE001
            decky.logger.warning(
                "Theme actions unavailable (%s)",
                type(error).__name__,
            )
            return []

    async def load_theme_extension(self, catalog_id: str, version: str) -> dict:
        self._init()
        if (
            not isinstance(catalog_id, str)
            or _SAFE_THEME_ID.fullmatch(catalog_id) is None
            or not isinstance(version, str)
            or _STABLE_THEME_VERSION.fullmatch(version) is None
        ):
            raise RuntimeError("extension_unavailable")
        try:
            return await self._offload_theme_call(
                lambda: theme_packages.load_theme_extension(
                    catalog_id,
                    version,
                    self._themes_root(),
                    self._theme_receipts_path(),
                )
            )
        except Exception as error:
            decky.logger.warning(
                "Theme extension load rejected (%s)",
                type(error).__name__,
            )
            raise RuntimeError("extension_unavailable") from None

    async def get_theme_storage(self, catalog_id: str, key: str) -> dict:
        """A theme runtime's durable value; a failed read is an error, never an empty value."""
        self._init()
        try:
            value = await self._offload_theme_call(lambda: self._theme_storage().get(catalog_id, key))
            return {"ok": True, "value": value}
        except theme_storage.ThemeStorageError as error:
            decky.logger.warning("Theme storage read failed (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Theme storage read failed (%s)", type(error).__name__)
            return {"ok": False, "code": "read_failed"}

    async def set_theme_storage(self, catalog_id: str, key: str, value: str) -> dict:
        self._init()
        try:
            await self._offload_theme_call(lambda: self._theme_storage().set(catalog_id, key, value))
            return {"ok": True}
        except theme_storage.ThemeStorageError as error:
            decky.logger.warning("Theme storage write rejected (%s)", error.code)
            return {"ok": False, "code": error.code}
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Theme storage write failed (%s)", type(error).__name__)
            return {"ok": False, "code": "write_failed"}

    async def force_close_game(self, appid) -> dict:
        """Last resort after Steam's TerminateApp left a game running: TERM, then KILL, its reaper tree only."""
        self._init()
        try:
            with self._game_freezer().closing(appid):
                result = await asyncio.to_thread(game_force_close.force_close, appid)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Force close failed (%s)", type(error).__name__)
            result = {"result": "failed", "code": type(error).__name__}
        diary = journal.active
        if diary is not None:
            level = "INFO" if result.get("result") in ("terminated", "not_found") else "WARNING"
            diary.write(level, "games", "force_close", **result)
        return result

    async def get_theme_health(self) -> dict:
        self._init()
        root = self._themes_root()

        def read() -> dict:
            return {
                "folders": theme_health.scan(root),
                "panel": theme_health.internal_panel_mode(),
                "undo": theme_health.undo_state(root),
            }

        return await self._offload_theme_call(read)

    async def set_aside_theme_leftovers(self, disabled: list) -> dict:
        self._init()
        try:
            result = await self._offload_theme_call(
                lambda: theme_health.set_aside(self._themes_root(), disabled)
            )
        except (theme_health.ThemeHealthError, theme_packages.ThemePackageError) as error:
            decky.logger.warning("Theme cleanup refused (%s)", error.code)
            return {"ok": False, "code": error.code}
        if result["failed"]:
            decky.logger.warning("Theme cleanup could not move %d folders", len(result["failed"]))
        return {"ok": True, **result}

    async def restore_theme_cleanup(self) -> dict:
        self._init()
        try:
            result = await self._offload_theme_call(
                lambda: theme_health.restore(self._themes_root())
            )
        except (theme_health.ThemeHealthError, theme_packages.ThemePackageError) as error:
            decky.logger.warning("Theme cleanup undo refused (%s)", error.code)
            return {"ok": False, "code": error.code}
        if result["kept"]:
            decky.logger.warning("Theme cleanup undo kept %d folders set aside", len(result["kept"]))
        return {"ok": True, **result}

    async def acknowledge_theme_cleanup_undo(self) -> dict:
        self._init()
        try:
            await self._offload_theme_call(lambda: theme_health.forget_reenabled(self._themes_root()))
        except (theme_health.ThemeHealthError, theme_packages.ThemePackageError) as error:
            decky.logger.warning("Theme cleanup undo acknowledgement refused (%s)", error.code)
            return {"ok": False, "code": error.code}
        return {"ok": True}

    async def get_theme_device_profile_key(self) -> str | None:
        profile = getattr(self, "_device", None)
        return profile.key if profile is not None and not profile.is_generic else None

    async def get_device(self) -> dict:
        self._init()
        d = asdict(self._device)
        if isinstance(getattr(self, "_controller_backend", None), controller_factory.DeckBackend):
            d["selective_paddles"] = True
        # Show the REAL silicon name (cached in _init) rather than the hardcoded table
        # value, which can drift per unit/variant (e.g. Legion Go 2 = "Ryzen Z2
        # Extreme", not the Ally X's "Ryzen AI Z2 Extreme"). Falls back to the table
        # chip when the kernel exposes nothing.
        if self._chip:
            d["chip"] = self._chip
        # GPU generation for upscaler gating in Parámetros (FSR4 = rdna3/rdna4).
        gpu = device_registry.gpu_facts(self._device.vendor, d["chip"], "/")
        d["gpu_gen"] = gpu["generation"]
        d["gpu_source"] = gpu["source"]
        d["gpu_pci"] = gpu["pci"]
        return d

    def _desktop_mode_on(self) -> bool:
        return effective_desktop_mode(
            self._device, self._settings.get("desktop_mode_enabled") is True)

    def _desktop_power_active(self) -> bool:
        return bool(
            self._desktop_mode_on()
            and self._settings.get("desktop_power_mode") != "free"
        )

    def _ensure_desktop_tdp_ownership(self) -> bool:
        backend = getattr(self, "_controller_backend", None)
        if getattr(backend, "manager", None) != controller_detect.HHD:
            return True
        hhd_client = getattr(self, "_hhd_tdp_client", controller_hhd)
        try:
            current = hhd_client.current_tdp_enable()
        except Exception:  # noqa: BLE001
            return False
        if current is False:
            if getattr(self, "_os_id", None) == "anatase":
                self._tdp_external_owner = False
            return True
        if current is not True:
            if getattr(self, "_os_id", None) == "anatase":
                self._tdp_external_owner = True
            return False
        previous = self._settings.get("hhd_tdp_prev")
        if previous is None:
            self._settings["hhd_tdp_prev"] = True
            try:
                self._save()
            except Exception:  # noqa: BLE001
                self._settings["hhd_tdp_prev"] = None
                return False
        try:
            released = hhd_client.set_tdp_enable(False) is False
            if getattr(self, "_os_id", None) == "anatase":
                self._tdp_external_owner = not released
            return released
        except Exception:  # noqa: BLE001
            if getattr(self, "_os_id", None) == "anatase":
                self._tdp_external_owner = True
            return False

    def _suspend_handheld_tdp_for_desktop(self) -> None:
        requested = (
            dict(self._tdp_targets.requested)
            if getattr(self, "_tdp_targets", None) is not None
            else {}
        )
        self._settings["tdp_control_enabled"] = False
        self._advance_tdp_generation()
        self._tdp_targets = None
        self._tdp_status = "unverifiable"
        self._tdp_reason = "desktop_mode"
        record = getattr(self, "_record_tdp_transition", None)
        if callable(record):
            record(
                "desktop-mode",
                action="release",
                requested=requested,
            )

    def _desktop_state(self) -> dict:
        power = self._desktop_power.state()
        return {
            "enabled": self._desktop_mode_on(),
            "automatic": bool(getattr(self._device, "desktop_mode", False)),
            "manual_enabled": self._settings.get("desktop_mode_enabled") is True,
            "migration_pending": bool(
                getattr(self, "_desktop_recognition_migration_pending", False)
            ),
            "migration_failure": getattr(
                self,
                "_desktop_recognition_migration_last_failure",
                None,
            ),
            "power": power,
        }

    async def get_desktop_state(self) -> dict:
        self._init()
        await self._ensure_recognised_desktop_migration()
        state = self._desktop_state()
        reader = getattr(self, "_power_reader", None)
        state["telemetry"] = (
            await self._offload_call(lambda: reader.read_desktop(self._device.key))
            if state["enabled"] and reader is not None else None
        )
        cpu_info = getattr(self, "_cpu_info", None)
        state["cpu"] = dict(cpu_info) if isinstance(cpu_info, dict) else None
        return state

    async def retry_desktop_migration(self) -> dict:
        self._init()
        self._desktop_recognition_migration_last_attempt = float("-inf")
        await self._ensure_recognised_desktop_migration()
        return await self.get_desktop_state()

    async def set_desktop_mode_enabled(self, enabled: bool) -> dict:
        """Opt a generic Linux PC into the desktop topology, reversibly.

        Validated desktops stay automatic. Enabling first steps the APU-oriented TDP
        loop aside; disabling restores both desktop domains before restoring the
        previous handheld TDP preference.
        """
        self._init()
        await self._ensure_recognised_desktop_migration()
        if (
            getattr(self._device, "desktop_mode", False)
            or not getattr(self._device, "is_generic", False)
        ):
            return self._desktop_state()
        enabled = enabled is True
        current = self._settings.get("desktop_mode_enabled") is True
        if enabled == current:
            return self._desktop_state()
        if enabled:
            previous_settings = copy.deepcopy(self._settings)
            self._settings["desktop_prev_tdp_control"] = self._tdp_control_on()
            self._settings["desktop_power_mode"] = "free"
            self._settings["desktop_mode_enabled"] = True
            self._suspend_handheld_tdp_for_desktop()
            try:
                self._save()
            except Exception:  # noqa: BLE001
                self._settings.clear()
                self._settings.update(previous_settings)
                return self._desktop_state()
            await self._offload_call(self._restore_power_handoff)
        else:
            restored = await self._offload_call(self._desktop_power.restore)
            if not restored.get("ok"):
                return self._desktop_state()
            previous_settings = copy.deepcopy(self._settings)
            self._settings["desktop_power_mode"] = "free"
            self._settings["desktop_mode_enabled"] = False
            previous = self._settings.get("desktop_prev_tdp_control")
            self._settings["desktop_prev_tdp_control"] = None
            if isinstance(previous, bool):
                applied = await self.set_tdp_control_enabled(previous)
                if applied is not previous:
                    self._settings.clear()
                    self._settings.update(previous_settings)
                    self._save()
                    return self._desktop_state()
            else:
                self._save()
                await self._offload_call(self._restore_power_handoff)
        fan_reader = getattr(self, "_fan_reader", None)
        if fan_reader is not None:
            fan_reader.set_desktop(self._desktop_mode_on())
        if enabled:
            return self._desktop_state()
        self._save()
        return self._desktop_state()

    async def set_desktop_power_mode(self, mode: str) -> dict:
        self._init()
        await self._ensure_recognised_desktop_migration()
        if getattr(self, "_desktop_recognition_migration_pending", False):
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop migration pending"}
        if not self._desktop_mode_on():
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop mode disabled"}
        mode = str(mode)
        if mode != "free" and not await self._offload_call(
            self._ensure_desktop_tdp_ownership
        ):
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop TDP ownership unavailable"}
        result = await self._offload_call(lambda: self._desktop_power.apply(mode))
        if result.get("ok"):
            self._settings["desktop_power_mode"] = mode
            self._settings["tdp_control_enabled"] = False
            self._save()
            if mode == "free" and not await self._offload_call(
                self._restore_power_handoff
            ):
                return {**result, "ok": False, "detail": "desktop handoff pending"}
        return result

    async def set_desktop_power_limits(self, cpu_w: int, gpu_w: int) -> dict:
        self._init()
        await self._ensure_recognised_desktop_migration()
        if getattr(self, "_desktop_recognition_migration_pending", False):
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop migration pending"}
        if not self._desktop_mode_on():
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop mode disabled"}
        if (
            isinstance(cpu_w, bool)
            or not isinstance(cpu_w, int)
            or isinstance(gpu_w, bool)
            or not isinstance(gpu_w, int)
        ):
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "invalid desktop power limits"}
        if not await self._offload_call(self._ensure_desktop_tdp_ownership):
            return {"ok": False, "mode": "free", "cpu_w": None, "gpu_w": None,
                    "detail": "desktop TDP ownership unavailable"}
        result = await self._offload_call(
            lambda: self._desktop_power.apply_custom(cpu_w, gpu_w))
        if result.get("ok"):
            applied_cpu = result.get("cpu_w")
            applied_gpu = result.get("gpu_w")
            self._settings["desktop_cpu_w"] = int(
                cpu_w if applied_cpu is None else applied_cpu)
            self._settings["desktop_gpu_w"] = int(
                gpu_w if applied_gpu is None else applied_gpu)
            self._settings["desktop_power_mode"] = "custom"
            self._settings["tdp_control_enabled"] = False
            self._save()
        return result

    # ---- Report collector -------------------------------------------------
    async def submit_report(self, categories=None, text: str = "", context=None) -> dict:
        """Collect a redacted diagnostic bundle and send it to the collector
        service. Write-only: the plugin can never read a report back. `context` is
        optional frontend-only diagnostics (e.g. a launch report's running-game
        snapshot). Falls back to saving the bundle on disk if the network send fails.
        Returns {ok, code, issue_url} or {ok:false, error, saved_path}."""
        self._init()
        home, hostname = await asyncio.to_thread(self._redact_ids)
        try:
            bundle = await self._build_report_bundle(categories, text, home, hostname, context)
        except Exception as e:  # noqa: BLE001
            decky.logger.error("report bundle failed: %s", e)
            bundle = await asyncio.to_thread(
                self._assemble_report, categories, text, home, hostname, context,
            )
            bundle["error"] = "bundle_incomplete"
        return await asyncio.to_thread(self._send_report, bundle)

    @staticmethod
    def _send_report(bundle: dict) -> dict:
        from pdc_report import client

        res = client.submit(_REPORT_SERVICE_URL, bundle)
        if res.get("ok"):
            decky.logger.info("report sent: %s", res.get("code"))
            return {"ok": True, "code": res["code"], "issue_url": res.get("issue_url")}
        path = client.save_local(getattr(decky, "DECKY_PLUGIN_LOG_DIR", "."), bundle)
        decky.logger.warning(
            "report send failed (%s); saved to %s", res.get("error"), path
        )
        return {"ok": False, "error": res.get("error", "unknown"), "saved_path": path}

    @staticmethod
    def _report_kind(context) -> str:
        if isinstance(context, dict) and context.get("report_kind") == "feature":
            return "feature"
        return "bug"

    def _redact_ids(self):
        """(home, hostname) used to scrub PII from the bundle. Guarded."""
        home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        try:
            import socket

            hostname = socket.gethostname()
        except Exception:  # noqa: BLE001
            hostname = None
        # A distro's stock hostname names no one, and scrubbing it would mangle its own
        # service names ("armada-pwm" on Armada OS).
        stock = {"localhost", "steamdeck", str(getattr(self, "_os_id", "") or "").lower()}
        if hostname and hostname.lower() in stock:
            hostname = None
        return home, hostname

    async def _build_report_bundle(self, categories, text, home, hostname, context=None) -> dict:
        """Gather every diagnostic piece (device, live state, stores, logs) and hand
        it to the collector for assembly + redaction. Each state fetch is guarded so
        a single failing subsystem never blocks the report."""
        loop = asyncio.get_running_loop()
        report_collector = await asyncio.to_thread(importlib.import_module, "pdc_report.collector")

        async def _safe(coro):
            try:
                return await coro
            except Exception:  # noqa: BLE001
                return {}

        hud_diagnostics = await _safe(
            self._hud_call(
                lambda: self._hud_report_diagnostics(self._hud_state(), context)
            )
        )
        tdp_state = await _safe(self.get_tdp_state())
        power_state = await _safe(self.get_power_draw())
        try:
            auto_tdp_diagnostics = self._auto_tdp_diagnostics(
                tdp_state,
                power_state,
            )
        except Exception as error:  # noqa: BLE001
            auto_tdp_diagnostics = {
                "schema": 1,
                "error": type(error).__name__,
            }
        states = {
            "device": await _safe(self.get_device()),
            "tdp": tdp_state,
            "tdp_diagnostics": self._tdp_diagnostics(),
            "auto_tdp": auto_tdp_diagnostics,
            "lifecycle_diagnostics": self._lifecycle.diagnostics(),
            "tdp_conflict": await _safe(self.get_tdp_conflict()),
            "fan_curve": await _safe(self.get_fan_curve_state()),
            "fan_monitor": await _safe(self.get_fan_state()),
            "battery": await _safe(self.get_battery_state()),
            "cpu": await _safe(self.get_cpu_state()),
            "color": await _safe(self.get_color_state()),
            "display_diagnostics": await _safe(
                self._offload_call(lambda: self._display_diagnostics(context))
            ),
            "gpu": await _safe(self.get_gpu_clock()),
            "console": await _safe(self.get_console_state()),
            "cpu_gpu_diagnostics": self._cpu_gpu_diagnostics(),
            # get_controller_config can block (HHD localhost HTTP / busctl spawn) →
            # run it off the event loop, unlike the cheap sysfs reads above.
            "controller": await loop.run_in_executor(None, self._safe_controller_config),
            "controller_diagnostics": self._controller_backend.diagnostics(),
            "power": power_state,
            "eco": await _safe(self.get_eco_state()),
            "audio": await _safe(self.get_audio_state()),
            "audio_diag": await _safe(self._offload_call(self._audio.diagnostics)),
            "hud_diagnostics": hud_diagnostics,
            # Detected tools + current game + the frontend's running-game snapshot.
            "launch": self._launch_report_state(context),
            "steam_cleaner": await self._steam_cleaner_diagnostics(),
            "upscalers": await self._upscalers_report(context),
            "ambient": self.ambient_diagnostics(),
            "accessories": await _safe(self._accessories_report_state()),
            "themes": self._with_theme_display(
                await _safe(self._offload_theme_call(self._theme_report_diagnostics)), context
            ),
            "ui_diagnostics": self._ui_diagnostics_snapshot(),
            "kiosk": self._kiosk_report_state(),
        }
        logs = await asyncio.to_thread(
            report_collector.tail_logs,
            getattr(decky, "DECKY_PLUGIN_LOG_DIR", ""), home=home, hostname=hostname
        )
        if self._report_kind(context) == "bug":
            steam_home = home or getattr(decky, "DECKY_USER_HOME", None)
            cef_paths = [
                os.path.join(steam_home, ".local", "share", "Steam", "logs", name)
                for name in ("cef_log.txt", "cef_log.previous.txt")
            ] if steam_home else []
            if steam_home:
                theme_log_dir = os.path.join(steam_home, ".local", "share", "Steam", "logs")
                try:
                    states["theme_lines"] = await loop.run_in_executor(
                        None, lambda: report_collector.theme_diagnostic_lines(theme_log_dir)
                    )
                except Exception:  # noqa: BLE001
                    states["theme_lines"] = {"schema": 1, "files": [], "lines": []}
            try:
                states["frontend_crash"] = await loop.run_in_executor(
                    None,
                    lambda: report_collector.frontend_crash_diagnostics(cef_paths),
                )
            except Exception:  # noqa: BLE001
                states["frontend_crash"] = {
                    "schema": 1,
                    "status": "unavailable",
                    "files": [],
                    "crash_detected": False,
                    "plugin_load_error": False,
                    "plugin_load_errors": [],
                    "signals": [],
                }
        # Bounded filesystem listing of the raw sysfs support surfaces (fan/temp
        # chips, vendor WMI attributes, battery/charge nodes, ACPI-call + modules)
        # so an unrecognised device is diagnosable from what actually exists.
        snapshot = await loop.run_in_executor(
            None, lambda: self._report_sysfs_snapshot(home, hostname))
        # dmesg/journalctl are blocking subprocess calls (up to a few seconds each);
        # run them off the event loop so the auto-TDP loop and other RPCs don't stall.
        kernel = await loop.run_in_executor(
            None,
            lambda: report_collector.kernel_logs(
                self._run_capture,
                extra=report_collector.controller_daemon_cmds(
                    self._controller_backend.manager
                ),
                home=home,
                hostname=hostname,
            ),
        )
        return await asyncio.to_thread(
            self._assemble_report, categories, text, home, hostname, context,
            states=states, logs=logs, kernel=kernel, sysfs=snapshot,
        )

    def _assemble_report(self, categories, text, home, hostname, context, *, states=None, **diagnostics) -> dict:
        from pdc_report import collector

        if states is None:
            states = {"auto_tdp": {"schema": 1, "error": "bundle_incomplete"}}
            diagnostics = {"environment": {}, "capabilities": {}, "stores": {}, "logs": []}
        else:
            diagnostics.update(
                environment=self._report_environment(context),
                capabilities=collector.capabilities_from(states),
                stores=self._report_stores(),
                journal=self._journal_report(),
            )
        if self._analytics_token():
            try:
                from product_analytics import report_reference
                client = self._product_analytics
                reference = client.support_ref if client else report_reference(decky.DECKY_PLUGIN_SETTINGS_DIR)
                if reference:
                    diagnostics["environment"]["support_ref"] = reference
                    delivery = client.last_delivery if client else None
                    if delivery:
                        diagnostics["environment"]["analytics_last_session"] = delivery[0]
                        diagnostics["environment"]["analytics_environment"] = delivery[1]
            except Exception:
                pass
        return collector.build_bundle(
            app=_REPORT_APP,
            categories=categories,
            text=text,
            kind=self._report_kind(context),
            report_ui=context.get("report_ui") if isinstance(context, dict) else None,
            state=states,
            home=home,
            hostname=hostname,
            **diagnostics,
        )

    @staticmethod
    def _hud_steam_overlay_diagnostics(context) -> dict | None:
        if not isinstance(context, dict):
            return None
        hud = context.get("hud")
        overlay = hud.get("steam_overlay") if isinstance(hud, dict) else None
        if not isinstance(overlay, dict):
            return None

        def level(value):
            return (
                value
                if isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value <= 4
                else None
            )

        raw_level = level(overlay.get("raw_level"))
        raw_to_ui = {0: 0, 4: 1, 1: 2, 2: 3, 3: 4}
        resolver = overlay.get("resolver")
        if resolver not in {"global", "module", "unavailable"}:
            resolver = "unavailable"
        service_state = overlay.get("service_state")
        if (
            not isinstance(service_state, int)
            or isinstance(service_state, bool)
            or service_state not in {0, 1, 2}
        ):
            service_state = None
        show_over_steam = overlay.get("show_over_steam")
        if not isinstance(show_over_steam, bool):
            show_over_steam = None

        activation = overlay.get("last_activation")
        activation = activation if isinstance(activation, dict) else {}
        outcome = activation.get("outcome")
        if outcome not in {
            "not_attempted",
            "already_visible",
            "confirmed",
            "unavailable",
            "exception",
            "readback_timeout",
            "readback_mismatch",
        }:
            outcome = "unavailable"
        deactivation = overlay.get("last_deactivation")
        deactivation = deactivation if isinstance(deactivation, dict) else {}
        hide_outcome = deactivation.get("outcome")
        if hide_outcome not in {
            "not_attempted",
            "already_hidden",
            "confirmed",
            "unavailable",
            "exception",
            "readback_timeout",
            "readback_mismatch",
        }:
            hide_outcome = "not_attempted"
        return {
            "snapshot_status": "available" if raw_level is not None else "unavailable",
            "resolver": resolver,
            "settings_available": overlay.get("settings_available") is True,
            "read_available": raw_level is not None,
            "write_available": overlay.get("write_available") is True,
            "raw_level": raw_level,
            "ui_level": raw_to_ui.get(raw_level),
            "master_enabled": None if raw_level is None else raw_level != 0,
            "service_state": service_state,
            "show_over_steam": show_over_steam,
            "last_activation": {
                "outcome": outcome,
                "before_level": level(activation.get("before_level")),
                "requested_level": level(activation.get("requested_level")),
                "observed_level": level(activation.get("observed_level")),
            },
            "last_deactivation": {
                "outcome": hide_outcome,
                "before_level": level(deactivation.get("before_level")),
                "observed_level": level(deactivation.get("observed_level")),
            },
        }

    def _hud_report_diagnostics(self, state, context=None) -> dict:
        state = state if isinstance(state, dict) else {}
        model = state.get("model")
        model = model if isinstance(model, dict) else {}
        raw_items = model.get("items")
        items = (
            [item for item in raw_items if isinstance(item, dict)]
            if isinstance(raw_items, list)
            else []
        )
        metric_ids = [
            item.get("id")
            for item in items
            if item.get("kind") == "metric"
            and item.get("id") in mangohud_config.METRIC_CATALOG
        ]
        values = state.get("values")
        values = values if isinstance(values, dict) else {}
        colors = model.get("colors")
        colors = colors if isinstance(colors, dict) else {}
        conflict = getattr(self, "_hud_conflict", None)
        conflict = conflict if isinstance(conflict, dict) else {}
        diagnostics = {
            "capability": state.get("capability"),
            "apply_status": state.get("applyStatus"),
            "enabled": bool(model.get("enabled")),
            "layout": model.get("layout"),
            "position": model.get("position"),
            "item_count": len(items),
            "metric_ids": metric_ids,
            "fps_colors_split": (
                colors["fpsLabel"] != colors["fps"]
                if "fps" in metric_ids and "fpsLabel" in colors and "fps" in colors
                else None
            ),
            "pdc_metric_ids": [
                metric_id for metric_id in metric_ids
                if metric_id in mangohud_config.PDC_IDS
            ],
            "live_value_ids": sorted(
                metric_id for metric_id in values
                if metric_id in mangohud_config.PDC_IDS
            ),
            "custom_text_count": sum(item.get("kind") == "text" for item in items),
            "separator_count": sum(item.get("kind") == "separator" for item in items),
            "typography": {
                "font_size": model.get("fontSize"),
                "font_size_secondary": model.get("fontSizeSecondary"),
                "font_scale": model.get("fontScale"),
                "no_small_font": bool(model.get("noSmallFont")),
            },
            "managed_path_present": bool(getattr(self, "_hud_managed_path", None)),
            "managed_session_count": len(getattr(self, "_hud_sessions", ())),
            "reload_pending_count": len(getattr(self, "_hud_reload_pending", ())),
            "reload_attempt": int(getattr(self, "_hud_reload_attempt", 0)),
            "value_publish_count": int(getattr(self, "_hud_value_publish_count", 0)),
            "redetect_count": int(getattr(self, "_hud_redetect_count", 0)),
            "redetect_recovered": int(getattr(self, "_hud_redetect_recovered", 0)),
            "reload_delivery": getattr(self, "_hud_last_delivery", "unknown"),
            "unobserved_reloads": int(getattr(self, "_hud_unobserved_reloads", 0)),
            "power_source": getattr(self, "_hud_power_source", None),
            "cpu_temp_sources": self._fan_reader.cpu_temp_sources(),
            "conflict": bool(state.get("conflict") or conflict),
            "conflict_reason": conflict.get("reason"),
            "shutdown": bool(getattr(self, "_hud_shutdown", False)),
        }
        steam_overlay = self._hud_steam_overlay_diagnostics(context)
        if steam_overlay is not None:
            diagnostics["steam_overlay"] = steam_overlay
        return diagnostics

    def _display_diagnostics(self, context) -> dict:
        diagnostics = getattr(self._color_backend, "diagnostics", None)
        if callable(diagnostics):
            backend = diagnostics()
        else:
            backend = {
                "supported": bool(self._color_backend.supported),
                "probe_detail": getattr(self._color_backend, "probe_detail", ""),
                "wayland_display": None,
                "last_apply": None,
            }
        frontend = {}
        if isinstance(context, dict):
            display = context.get("display")
            brightness = display.get("brightness") if isinstance(display, dict) else None
            if isinstance(brightness, dict):
                frontend = {
                    "brightness": {
                        "subscribe_available": bool(
                            brightness.get("subscribe_available", False)
                        ),
                        "set_available": bool(brightness.get("set_available", False)),
                    },
                }
                for key in ("adaptive_available", "adaptive"):
                    if isinstance(brightness.get(key), bool):
                        frontend["brightness"][key] = brightness[key]
        screen = self._screen_sleep
        hdr = getattr(getattr(self, "_hdr_backend", None), "last_transition", None)
        if hdr:
            backend = {**backend, "hdr": hdr}
        return {"backend": backend, "frontend": frontend,
                "screen_off": {"supported": screen.supported, "asleep": screen.asleep,
                               "detail": screen.detail, "gamescope": screen.version}}

    @staticmethod
    def _with_theme_display(themes, context):
        if not isinstance(themes, dict) or not isinstance(context, dict):
            return themes
        result = dict(themes)
        for source, target, limit in (("theme_display", "display", 16), ("theme_surface", "surface", 24)):
            values = context.get(source)
            if not isinstance(values, dict):
                continue
            sanitized = {}
            for key, value in values.items():
                if source == "theme_surface" and key == "navigation":
                    continue
                if not isinstance(key, str) or len(key) > 32:
                    continue
                if isinstance(value, bool) or value is None:
                    sanitized[key] = value
                elif isinstance(value, (int, float)) and math.isfinite(value):
                    sanitized[key] = round(float(value), 3)
                if len(sanitized) >= limit:
                    break
            if source == "theme_surface" and isinstance(values.get("navigation"), dict):
                navigation = values["navigation"]
                allowed = {
                    "route": {"home", "steamweb", "externalweb", "store", "other"},
                    "expected": {"blank", "store", "community", "http", "other"},
                    "requested": {"blank", "store", "community", "http", "other"},
                    "loaded": {"blank", "store", "community", "http", "other"},
                    "browser": {"missing", "unready", "ready", "unknown"},
                }
                snapshot = {
                    key: value if isinstance(value := navigation.get(key), str) and value in choices else None
                    for key, choices in allowed.items()
                }
                snapshot["loading"] = navigation.get("loading") if isinstance(navigation.get("loading"), bool) else None
                history = navigation.get("history")
                history = history if isinstance(history, dict) else {}
                snapshot["history"] = {
                    key: value if type(value := history.get(key)) is int and 0 <= value <= 2147483647 else None
                    for key in ("index", "entries", "initial", "final")
                }
                error = navigation.get("error")
                snapshot["error"] = error if type(error) is int and -2147483648 <= error <= 2147483647 else None
                sanitized["navigation"] = snapshot
            result[target] = sanitized
        return result

    def _launch_report_state(self, context) -> dict:
        """Launch-options triage: tools, current game, custom-var count, and the
        frontend snapshot. Never raises."""
        try:
            tools = dict(self._launch_tools) if isinstance(self._launch_tools, dict) else {}
        except Exception:  # noqa: BLE001
            tools = {}
        try:
            n_custom = len(launch_custom_vars.coerce_custom_vars(self._settings.get("custom_launch_vars")))
        except Exception:  # noqa: BLE001
            n_custom = 0
        frontend = dict(context) if isinstance(context, dict) else {}
        frontend.pop("hud", None)
        frontend.pop("theme_display", None)
        frontend.pop("theme_surface", None)
        frontend.pop("upscalers", None)
        frontend.pop("steam_client_layout", None)
        return {
            "tools": tools,
            "current_appid": self._current_appid,
            "custom_var_count": n_custom,
            "frontend": frontend,
        }

    def _safe_controller_config(self) -> dict:
        try:
            config = self._controller_backend.get_config()
        except Exception:  # noqa: BLE001
            config = {}
        if getattr(self, "_controller_boot_result", None):
            return {**config, "boot_recovery": self._controller_boot_result}
        return config

    def _run_capture(self, cmd) -> str | None:
        """Run a diagnostic command and return its stdout (or None). Root + a clean
        env (the frozen runtime's LD_LIBRARY_PATH breaks system binaries). Guarded."""
        from decky_diagnostics import capture_command
        return capture_command(cmd, env=controller_detect.clean_env())

    # Steam client settings that change Big Picture's layout (a Home theme broke for
    # many users with Home → «Fondo ampliado» = `library_home_big_art` on, and no
    # bundle said so). Mirrors `src/report/steamClientLayout.ts`.
    _STEAM_LAYOUT_SETTINGS = (
        "library_home_big_art",
        "library_display_size",
        "library_low_perf_mode",
        "library_low_bandwidth_mode",
        "library_disable_community_content",
        "show_store_content_on_home",
    )

    @classmethod
    def _steam_client_layout(cls, context) -> dict:
        """Allowlisted layout settings from the frontend, booleans/finite ints only;
        anything else (text, NaN, unknown keys) is dropped or nulled."""
        raw = context.get("steam_client_layout") if isinstance(context, dict) else None
        if not isinstance(raw, dict):
            return {"status": "not_provided", "settings": {}}
        settings = raw.get("settings")
        if raw.get("status") != "captured" or not isinstance(settings, dict):
            return {"status": "unavailable", "settings": {}}
        result = {}
        for key in cls._STEAM_LAYOUT_SETTINGS:
            if key not in settings:
                continue
            value = settings[key]
            if isinstance(value, bool):
                result[key] = value
            elif isinstance(value, (int, float)) and math.isfinite(value) and float(value).is_integer() \
                    and abs(value) < 1000:
                result[key] = int(value)
            else:
                result[key] = None
        return {"status": "captured", "settings": result}

    def _report_environment(self, context=None) -> dict:
        """Host identity + versions. Serials are deliberately NOT read (and any
        serial-like field is scrubbed downstream)."""
        from pdc_report import collector as report_collector
        os_name = self._os_name
        kernel = None
        try:
            u = os.uname()
            kernel = f"{u.sysname} {u.release}"
        except Exception:  # noqa: BLE001
            pass
        home = getattr(decky, "DECKY_USER_HOME", None)
        try:
            steam_client = report_collector.steam_client_diagnostics(
                os.path.join(home, ".local", "share", "Steam") if home else None
            )
        except Exception:  # noqa: BLE001
            steam_client = {"status": "unavailable", "branch": "unknown", "version": None}
        try:
            plugins = report_collector.decky_plugins(str(self._decky_plugins_root()))
        except Exception:  # noqa: BLE001
            plugins = {"status": "unavailable", "plugins": [], "related": [], "truncated": False}
        try:
            utc_offset = time.localtime().tm_gmtoff // 60
        except Exception:  # noqa: BLE001
            utc_offset = None
        return {
            "plugin_version": read_version(),
            "utc_offset": utc_offset,
            "decky_version": getattr(decky, "DECKY_VERSION", None),
            "device_key": getattr(self._device, "key", None),
            "product_name": read_str("/sys/class/dmi/id/product_name"),
            "product_family": read_str("/sys/class/dmi/id/product_family"),
            "board_name": read_str("/sys/class/dmi/id/board_name"),
            "os": os_name,
            "platform": dict(self._platform),
            "kernel": kernel,
            "steam_client": steam_client,
            "steam_client_layout": self._steam_client_layout(context),
            "decky_plugins": plugins,
        }

    def _report_stores(self) -> dict:
        """The persisted JSON stores (settings + per-game profiles/curves + learned
        telemetry). Private hardware recovery snapshots are excluded. All stores
        are bounded in size; telemetry self-caps at 50 games."""
        base = decky.DECKY_PLUGIN_SETTINGS_DIR

        def _rj(name):
            try:
                with open(os.path.join(base, name)) as f:
                    return json.load(f)
            except Exception:  # noqa: BLE001
                return None

        report_settings = dict(self._settings)
        report_settings.pop("cpu_frequency_handoff", None)
        report_settings.pop("desktop_power_handoff", None)
        return {
            "settings": report_settings,
            "tdp_profiles": _rj("tdp_profiles.json"),
            "gpu_profiles": _rj("gpu_profiles.json"),
            "cpu_profiles": _rj("cpu_profiles.json"),
            "fan_curves": _rj("fan_curves.json"),
            "desktop_fans": _rj("desktop_fans.json"),
            "color": _rj("color.json"),
            "audio": _rj("audio.json"),
            "controller_remap": _rj("controller_remap.json"),
            "deck_paddles": _rj("deck_paddles.json"),
            "telemetry": _rj("telemetry.json"),
        }

    # ---- Mandos (controller manager + conflict) ----------------------------
    # One backend per device (factory), mirroring the TDP backend: each RPC is a
    # one-line delegation, no per-manager if/elif here. The config carries
    # manager / manager_version / supported so the UI needs a single round-trip.
    # get_config / set_button / reset spawn busctl (InputPlumber) or hit HHD's local
    # HTTP — blocking work that must stay off the event loop (a busctl stall while the
    # daemon re-grabs the pad would freeze the QAM). All offloaded via _offload_call.
    async def get_controller_config(self) -> dict:
        self._init()
        if isinstance(self._controller_backend, controller_factory.DeckBackend):
            return await self._offload_controller_action_call(self._sync_deck_paddles)
        return await self._offload_call(
            lambda: self._controller_backend.get_config(self._current_appid))

    async def set_controller_button(self, source: str, targets: list,
                                    scope: str = "global", appid=None) -> dict:
        """Remap one extra button in the global or current game profile."""
        self._init()
        if isinstance(self._controller_backend, controller_factory.DeckBackend):
            return await self._edit_deck_paddles(scope, appid, source=source, targets=targets)
        scope = self._resolve_scope(scope, appid)  # game+no-appid → global; pins _current_appid
        if scope is None:
            return await self._offload_call(
                lambda: self._controller_backend.get_config(self._current_appid))
        return await self._change_remap(
            lambda: self._controller_backend.set_button(source, targets, scope, appid))

    async def _change_remap(self, change):
        cfg = await self._offload_call(change)
        self._last_controller_overrides = self._controller_backend.effective_overrides(
            self._current_appid)
        self._sync_mute_key()
        return cfg

    async def _change_deck_paddles(self, change, allowed):
        cfg = await self._offload_controller_action_call(
            lambda: change() if self._module_enabled("mandos") and allowed()
            else self._controller_backend.get_config(self._current_appid))
        self._sync_mute_key()
        return cfg

    async def _edit_deck_paddles(self, scope, appid, **edit):
        return await self._change_deck_paddles(
            lambda: self._controller_backend.edit(self._current_appid, scope, appid, **edit),
            lambda: scope in ("global", "game"))

    def _sync_mute_key(self) -> None:
        watch = self._mute_key
        needed = (not self._shutting_down and self._module_enabled("mandos")
                  and mute_key.wanted(self._controller_backend.effective_overrides(self._current_appid)))
        if needed == (watch is not None):
            return
        if watch is not None:
            watch.stop.set()
        self._mute_key = mute_key.MuteKey() if needed else None
        if needed:
            self._mute_key.start()

    async def set_controller_follow_global(self, follow: bool, appid) -> dict:
        """Toggle a game between its own remap and following the global one, keeping
        its stored overrides (never deletes). Seeds from global on "use own" if it has
        none, then re-applies the now-effective profile (InputPlumber only)."""
        self._init()
        if isinstance(self._controller_backend, controller_factory.DeckBackend):
            return await self._change_deck_paddles(
                lambda: self._controller_backend.follow(str(appid), bool(follow)),
                lambda: appid is not None and str(appid) == self._current_appid)
        if appid is not None:
            appid = str(appid)
            self._set_current_appid(appid)
            if not follow and not self._controller_backend.has_game(appid):
                self._controller_backend.create_game_from_global(appid)  # already sets follow_global=False
            else:
                self._controller_backend.set_follow_global(appid, bool(follow))
            self._reapply_controller()
        return await self._offload_call(
            lambda: self._controller_backend.get_config(self._current_appid))

    async def set_controller_setting(self, field: str, value: str) -> dict:
        """Change a controller setting on HHD (mode / paddles_as; no-op on others)."""
        self._init()
        return await self._offload_call(
            lambda: self._controller_backend.set_setting(field, value))

    async def run_controller_action(self, action: str) -> dict:
        """Run a bounded hardware action and return its independent confirmation state."""
        self._init()
        if getattr(self, "_controller_action_inflight", False):
            config = await self._offload_call(
                lambda: self._controller_backend.get_config(self._current_appid)
            )
            return {
                "action": action,
                "outcome": "busy",
                "accepted": None,
                "reason": "action_in_progress",
                "config": config,
            }
        self._controller_action_inflight = True
        try:
            result = await self._offload_controller_action_call(
                lambda: self._controller_backend.run_action(action)
            )
            config = await self._offload_call(
                lambda: self._controller_backend.get_config(self._current_appid)
            )
            return {**result, "config": config}
        finally:
            self._controller_action_inflight = False

    async def reset_controller(self, scope: str = "global", appid=None) -> dict:
        """Reset a scope's remap to the device default."""
        self._init()
        if isinstance(self._controller_backend, controller_factory.DeckBackend):
            return await self._edit_deck_paddles(scope, appid, reset=True)
        scope = self._resolve_scope(scope, appid)
        if scope is None:
            return await self._offload_call(
                lambda: self._controller_backend.get_config(self._current_appid))
        return await self._change_remap(
            lambda: self._controller_backend.reset(scope, appid))

    def _sync_deck_paddles(self):
        backend = self._controller_backend
        try:
            backend.sync(self._current_appid, self._module_enabled("mandos") and not self._shutting_down)
        except Exception:
            decky.logger.exception("Could not reconcile Deck shortcuts")
        return backend.get_config(self._current_appid)

    def _start_legion_controller_recovery(self):
        if (
            self._device.key == "legion_go_2" and self._os_id == "steamos"
            and isinstance(self._controller_backend, controller_factory.IpBackend)
            and self._module_enabled("mandos") and self._support_clock() < 90
        ):
            self._controller_boot_task = asyncio.create_task(self._recover_legion_controller())

    async def _recover_legion_controller(self) -> None:
        def allowed():
            return (
                not self._shutting_down and self._current_appid is None
                and self._module_enabled("mandos") and self._support_clock() < 90
            )

        try:
            await asyncio.sleep(max(0, 30 - self._support_clock()))
            result = await legion_boot.recover(allowed)
            if result == "composite_returned" and not self._shutting_down:
                self._last_controller_overrides = None
                self._reapply_controller()
        except Exception as error:  # noqa: BLE001
            result = type(error).__name__
        self._controller_boot_result = result
        self._log_controller_event({
            "operation": "boot_recovery", "result": result,
            "ok": result in ("present", "skipped", "composite_returned"),
        })

    def _reapply_controller(self) -> None:
        """On a game change, load the effective InputPlumber profile for the running
        game — but only when it DIFFERS from what's already loaded, so the common case
        (following global, or the same profile) never touches the daemon and can't
        race its own re-grab on game launch. Offloaded (dbus + YAML subprocess). No-op
        on HHD/none (effective_overrides returns None)."""
        self._sync_mute_key()
        backend = self._controller_backend
        if isinstance(backend, controller_factory.DeckBackend):
            if not self._shutting_down:
                self._submit_offloaded(self._ensure_controller_action_executor(), self._sync_deck_paddles)
            return
        if not self._module_enabled("mandos"):
            return
        ov = self._controller_backend.effective_overrides(self._current_appid)
        if ov is None or ov == self._last_controller_overrides:
            return
        # No remaps configured and none ever applied this session → leave the daemon
        # untouched (don't reset it to default just because a game launched).
        if not ov and self._last_controller_overrides is None:
            return
        appid = self._current_appid

        def apply():
            if self._controller_backend.apply_effective(appid):
                self._last_controller_overrides = ov

        self._offload(apply)

    # ---- Ajustes: per-game profile overview --------------------------------
    def _scoped_stores(self):
        """Every store that keeps per-game profiles, all sharing list_games/forget_game
        (the controller backend no-ops when it's not InputPlumber). HudStore is
        left out: it belongs to the HUD worker and goes through _hud_call."""
        return (self._tdp_profiles, self._fan_curves, self._color, self._cpu_profiles,
                self._gpu_profiles,
                self._audio_eq, self._controller_backend)

    def _game_profile_row(self, appid: str) -> dict:
        """A game's per-section profiles for the overview — RAW own values (what the user
        set), not the effective/global-inherited ones. A section is included only when
        the game's own profile actually DIFFERS from global (a bare scope-toggle that
        just copied global isn't 'configured'); `follows_global` marks a
        configured-but-inactive one."""
        row = {"appid": appid}
        if self._tdp_profiles.differs_from_global(appid):
            tp = self._tdp_profiles.game_profile(appid)
            row["tdp"] = {
                "unit": getattr(self._tdp_backend, "unit", "W"),
                "pl1": int(tp.get("pl1", 0)),
                "auto": bool(tp.get("auto_tdp")),
                "target_fps": int(tp["auto_target_fps"]),
                "initial_tdp": int(tp["auto_initial_tdp"]),
                "min_tdp": tp["auto_min_tdp"],
                "max_tdp": tp["auto_max_tdp"],
                "follows_global": self._tdp_profiles.is_following_global(appid),
            }
            if tp.get("gpu_level") is not None:
                row["tdp"]["gpu_level"] = int(tp["gpu_level"])
        if self._gpu_profiles.differs_from_global(appid):
            gp = self._gpu_profiles.game_profile(appid)
            row["gpu"] = {
                "manual": bool(gp.get("manual")),
                "min": gp.get("min"),
                "max": gp.get("max"),
                "follows_global": self._gpu_profiles.is_following_global(appid),
            }
        if self._fan_curves.differs_from_global(appid):
            row["fan"] = {"preset": self._fan_curves.game_profile(appid).get("preset", "auto"),
                          "follows_global": self._fan_curves.is_following_global(appid)}
        if self._color.differs_from_global(appid):
            cp = self._color.game_profile(appid)
            row["color"] = {"saturation": int(cp.get("saturation", 100)),
                            "calibrated": any(cp.get(f) != COLOR_NATIVE[f] for f in COLOR_CALIBRATION),
                            "hdr": bool(cp.get("hdr")),
                            "follows_global": self._color.is_following_global(appid)}
        if self._cpu_profiles.differs_from_global(appid):
            up = self._cpu_profiles.game_profile(appid)
            row["cpu"] = {"smt": bool(up.get("smt", True)),
                          "boost": bool(up.get("boost", True)),
                          "cores": up.get("cores"),
                          "frequency": dict(up.get("frequency") or {}),
                          "follows_global": self._cpu_profiles.is_following_global(appid)}
        if self._controller_backend.differs_from_global(appid):
            row["mandos"] = {"count": len(self._controller_backend.game_profile(appid)),
                             "follows_global": self._controller_backend.is_following_global(appid)}
        if self._audio_eq.differs_from_global(appid):
            row["audio"] = {"follows_global": self._audio_eq.is_following_global(appid)}
        return row

    def _hud_profile_rows(self) -> dict:
        """HudStore is owned by the HUD worker: only call this through _hud_call."""
        rows = {}
        for appid in self._hud.list_games():
            if self._hud.differs_from_global(appid):
                rows[appid] = {"enabled": bool(self._hud.game_profile(appid).get("enabled")),
                               "follows_global": self._hud.is_following_global(appid)}
        return rows

    async def list_game_profiles(self) -> list:
        """Every game with a per-game profile that differs from global in ANY section, for
        the Ajustes overview. The frontend resolves names + formats the summaries (i18n)."""
        self._init()
        appids = set()
        for store in self._scoped_stores():
            appids.update(store.list_games())
        try:
            hud_rows = await self._hud_call(self._hud_profile_rows)
        except RuntimeError:  # HUD worker restarting: list the other sections
            hud_rows = {}
        appids.update(hud_rows)
        rows = []
        for appid in sorted(appids):
            row = self._game_profile_row(appid)
            if appid in hud_rows:
                row["hud"] = hud_rows[appid]
            rows.append(row)
        return [r for r in rows if len(r) > 1]  # drop games whose every section == global

    async def reset_game_profiles(self, appid) -> list:
        """Forget a game's per-section profiles across every store → it reverts to
        global. Re-applies if it's the running game. Returns the refreshed list."""
        self._init()
        appid = str(appid)
        # HUD first: if its worker is restarting, nothing has been forgotten yet.
        await self._hud_call(lambda: self._hud.forget_game(appid))
        for store in self._scoped_stores():
            if isinstance(store, controller_factory.DeckBackend):
                await self._offload_controller_action_call(lambda store=store: store.forget_game(appid))
            elif store is self._color:
                await self._offload_call(lambda: self._color.forget_game(appid))
            else:
                store.forget_game(appid)
        if appid == self._current_appid:
            self._reapply_all()
        return await self.list_game_profiles()

    async def get_controller_conflict(self) -> dict:
        self._init()
        hhd_present = self._controller_backend.manager == controller_detect.HHD
        # Only read HHD state when HHD is the active manager (its API is local).
        state = await asyncio.to_thread(self._hhd_tdp_client.read_state) if hhd_present else None
        out = controller_conflict.assess(state, await asyncio.to_thread(self._tdp_supported))
        out["hhd_present"] = hhd_present
        return out

    def _steamdeck_ppt_supported(self) -> bool:
        capability = getattr(self._tdp_backend, "ppt_capability", None)
        if not callable(capability):
            return False
        try:
            return bool(capability().get("supported"))
        except Exception:  # noqa: BLE001
            return False

    def _steamdeck_overclock_state(self) -> dict:
        configured_state = getattr(
            self._tdp_backend,
            "configured_tdp_state",
            None,
        )
        if not callable(configured_state):
            return {
                "detected": False,
                "max_w": None,
                "source": None,
                "status": "unsupported",
                "reason": None,
            }
        baseline = self._settings.get("steamdeck_ppt_previous")
        source = "handoff" if baseline is not None else "live"
        try:
            configured = configured_state(baseline)
        except Exception as error:  # noqa: BLE001
            return {
                "detected": False,
                "max_w": None,
                "source": None,
                "status": "unavailable",
                "reason": type(error).__name__,
            }
        if not isinstance(configured, dict):
            configured = {}
        status = configured.get("status")
        ceiling = configured.get("max_w")
        valid_ceiling = (
            status == "overclocked"
            and isinstance(ceiling, int)
            and not isinstance(ceiling, bool)
        )
        reason = configured.get("reason")
        if status not in {"overclocked", "stock", "unavailable"} or (
            status == "overclocked" and not valid_ceiling
        ):
            status = "unavailable"
            ceiling = None
            reason = reason or "invalid_state"
        detected = status == "overclocked"
        return {
            "detected": detected,
            "max_w": int(ceiling) if detected else None,
            "source": source if detected else None,
            "status": status,
            "reason": reason,
        }

    def _record_steamdeck_ppt(self, action, ok, reason=None) -> None:
        history = getattr(self, "_steamdeck_ppt_history", None)
        if history is None:
            history = deque(maxlen=32)
            self._steamdeck_ppt_history = history
        event = {
            "at": round(time.monotonic(), 3),
            "action": action,
            "ok": bool(ok),
            "reason": reason,
        }
        history.append(event)
        if not ok:
            self._steamdeck_ppt_last_failure = event
        decky.logger.info(
            "Steam Deck PPT transition %s",
            json.dumps(event, sort_keys=True, separators=(",", ":")),
        )

    def _write_steamdeck_ppt_back(self, marker) -> bool:
        restore = getattr(self._tdp_backend, "restore_ppt", None)
        if not callable(restore):
            self._steamdeck_ppt_recovery_blocked = True
            self._record_steamdeck_ppt("restore", False, "backend_unavailable")
            return False
        try:
            result = restore(marker)
        except Exception as error:  # noqa: BLE001
            self._steamdeck_ppt_recovery_blocked = True
            self._record_steamdeck_ppt("restore", False, type(error).__name__)
            return False
        if not result.ok:
            self._steamdeck_ppt_recovery_blocked = True
            self._record_steamdeck_ppt("restore", False, result.reason or "restore_failed")
            return False
        return True

    def _restore_steamdeck_ppt(self, preserve_ownership=False) -> bool:
        marker = self._settings.get("steamdeck_ppt_previous")
        if marker is None:
            return True
        store = self._tdp_profiles
        if not store.readable():
            return False
        source = self._kept_source()
        if store.power_tracked and not store.owes(source):
            self._drop_steamdeck_ppt()
            return True
        own = (store.loan(source) or {}).get("own")
        if own:
            marker = dict(zip(("slow", "fast"), own[1:]))
        # In a game Steam manages, the rails are already Steam's.
        if not self._steam_owns_game_power() and not self._write_steamdeck_ppt_back(marker):
            return False
        if preserve_ownership:
            self._steamdeck_ppt_recovery_blocked = False
            self._steamdeck_ppt_last_failure = None
            self._record_steamdeck_ppt("restore", True)
            return True
        marker = dict(marker)
        self._settings["steamdeck_ppt_previous"] = None
        try:
            self._save()
        except Exception as error:  # noqa: BLE001
            self._settings["steamdeck_ppt_previous"] = marker
            self._steamdeck_ppt_recovery_blocked = True
            self._record_steamdeck_ppt(
                "restore", False, f"persist_{type(error).__name__}"
            )
            return False
        self._steamdeck_ppt_recovery_blocked = False
        self._steamdeck_ppt_last_failure = None
        self._record_steamdeck_ppt("restore", True)
        return True

    def _steamdeck_ppt_probe_pending(self, overclock=None) -> bool:
        if self._device.key not in _STEAM_DECK_PROFILES:
            return False
        state = overclock or self._steamdeck_overclock_state()
        return state["status"] in {"unavailable", "unsupported"}

    def _restore_steamdeck_startup_ppt(self) -> bool:
        if self._tdp_profiles.power_borrowed:
            source, reading, rails = self._look_at_power()
            if self._chosen_since_return_began(source, reading, rails):
                self._settle_power(source)
        return self._restore_steamdeck_ppt(
            preserve_ownership=self._steamdeck_ppt_probe_pending()
        )

    def _prepare_steamdeck_ppt(self, command):
        advanced = "pl3" in command.requested
        if not self._steamdeck_ppt_supported():
            if advanced and callable(getattr(self._tdp_backend, "ppt_capability", None)):
                return "capability_unavailable"
            return None
        if advanced:
            if getattr(self, "_steamdeck_ppt_recovery_blocked", False):
                if (self._settings.get("steamdeck_ppt_previous") is None
                        or not self._restore_steamdeck_ppt(preserve_ownership=True)):
                    failure = getattr(self, "_steamdeck_ppt_last_failure", None) or {}
                    return failure.get("reason", "recovery_blocked")
            if self._settings.get("steamdeck_ppt_previous") is None:
                snapshot = self._tdp_backend.capture_ppt()
                if not isinstance(snapshot, dict):
                    self._record_steamdeck_ppt("capture", False, "snapshot_unavailable")
                    return "snapshot_unavailable"
                validate = getattr(self._tdp_backend, "validate_ppt_snapshot", None)
                if not callable(validate) or not validate(snapshot):
                    self._record_steamdeck_ppt("capture", False, "snapshot_invalid")
                    return "snapshot_invalid"
                self._settings["steamdeck_ppt_previous"] = dict(snapshot)
                try:
                    self._save()
                except Exception as error:  # noqa: BLE001
                    self._settings["steamdeck_ppt_previous"] = None
                    # No write occurred. A later request must capture and persist anew.
                    reason = f"snapshot_persist_{type(error).__name__}"
                    self._record_steamdeck_ppt("capture", False, reason)
                    return reason
                self._record_steamdeck_ppt("capture", True)
            return None
        if self._settings.get("steamdeck_ppt_previous") is not None:
            if not self._restore_steamdeck_ppt():
                failure = getattr(self, "_steamdeck_ppt_last_failure", None) or {}
                return failure.get("reason", "restore_failed")
        return None

    def _release_tdp_hardware(self, preserve_ownership=False) -> bool | None:
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        if preserve_ownership and sidecar is not None and (
            self._low_battery_sidecar_active()
            or getattr(sidecar, "safety_locked", False)
        ):
            return None
        if not self._release_low_battery_hold():
            return False
        backend = getattr(self, "_tdp_backend", None)
        if preserve_ownership and backend is not None and (
            getattr(backend, "owns_auto_state", False)
            or getattr(backend, "safety_locked", False)
        ):
            return None
        release = getattr(backend, "release", None)
        try:
            backend_released = bool(trace_tdp_operation(
                backend, "release", release,
            )) if callable(release) else True
        except Exception:  # noqa: BLE001
            backend_released = False
        if not backend_released:
            return False
        return (
            self._restore_steamdeck_ppt(preserve_ownership=True)
            if preserve_ownership
            else self._restore_steamdeck_ppt()
        )

    # ---- What Panel owes the machine, for each place it keeps a power ------
    def _keeps_power_per_source(self) -> bool:
        return bool(getattr(self._tdp_backend, "power_per_source", False))

    def _kept_source(self) -> str:
        """Where the power now in the chip is kept: one place for both sources in most machines."""
        return _power_source() if self._keeps_power_per_source() else "charger"

    def _look_at_power(self) -> tuple:
        """The power source, what the chip shows and the machine's rails, None when they cannot be told."""
        source, observation = self._kept_source(), self._observe_tdp_sync()
        rails, reading = self._machine_power_rails(observation), self._power_reading(observation)
        self._power_look = observation, rails
        if self._kept_source() != source:
            self._power_unread = True  # the charger moved: it could be either's
            return source, None, None
        return source, reading, rails

    def _power_reading(self, observation) -> list | None:
        rails = observation.surfaces.get(self._tdp_backend.name, {})
        reading = {rail: reading.applied_w for rail, reading in rails.items()}
        return [self._tdp_backend.read_profile(), reading] if any(reading.values()) else None

    def _own_power(self, source) -> tuple | None:
        store = self._tdp_profiles
        here = (store.loan(source) or {}).get("own"), store.seen(source)
        elsewhere = [loan.get("own") for name, loan in store.loans.items() if store.owes(name)]
        own = next(filter(None, (*here, *elsewhere, *map(store.seen, ("charger", "battery")))), None)
        return tuple(own) if own else self._tdp_backend.factory_power()

    def _chosen_since_return_began(self, source, reading, rails) -> bool:
        """Whether someone chose the power in the chip. A return stopped halfway leaves each limit as Panel's or the
        machine's own, and SteamOS may have lifted them all meanwhile."""
        store = self._tdp_profiles
        loan = store.loan(source) or {}
        panel = loan.get("panel")
        if not store.owes(source) or panel is None or reading is None:
            return False
        if reading[0] not in (None, panel[0], loan.get("mode"), loan.get("panel_mode")):
            return True
        if any(rails and list(rails) == other.get("own") for name, other in store.loans.items() if name != source):
            return False  # some firmware takes along what the other source had
        rails_of = ("pl1", "pl2", "pl3")
        own, in_custom = (dict(zip(rails_of, known or ())) for known in (self._own_power(source), loan.get("in_custom")))
        written = self._tdp_last_written or {}
        return any(
            watts not in (None, own.get(rail), in_custom.get(rail), written.get(rail), panel[1].get(rail, watts))
            for rail, watts in reading[1].items()
        ) and not (
            (loan.get("giving") or not loan.get("own")) and self._steam_lifted_power(None) is not False
        )

    def _begin_return(self) -> bool:
        """Noted before anything is written: stopped halfway, what the chip shows tells whether it is still Panel's.
        False: someone has chosen another power, which stays."""
        store = self._tdp_profiles
        if not store.power_borrowed:
            return True
        self._note_power_left_behind()
        source, reading, rails = self._look_at_power()
        if self._chosen_since_return_began(source, reading, rails):
            self._tdp_backend.disown()
            self._settle_power(source)
            return False
        if store.owes(source):
            store.lend(source, giving=True, panel=store.loan(source).get("panel") or reading)
        return True

    def _give_power_back(self) -> bool:
        """Not every backend restores the power it found, so it is written here when still missing."""
        if getattr(self, "_tdp_backend", None) is None:
            return True
        store, source = self._tdp_profiles, self._kept_source()
        if self._tdp_yielded or not store.owes(source):
            return True
        loan = store.loan(source)
        if not self._write_power_back(source, self._own_power(source), loan.get("mode")):
            if self._kept_source() == source:
                self._power_back_retry_at = time.monotonic() + _POWER_BACK_RETRY_S
            return False
        self._note_power_back(source)
        return True

    def _note_power_back(self, source) -> None:
        store, observation = self._tdp_profiles, self._observe_tdp_sync()
        rails = self._machine_power_rails(observation)
        if self._kept_source() != source:
            return
        if self._awaits_charger_limits(source, observation):
            store.lend(source, giving=True, panel=self._power_reading(observation))
            return
        own = rails or self._own_power(source)
        if own:
            store.see(source, own)
            store.give_back(source, own, store.loan(source).get("mode"), _current_boot_id())
        else:
            store.settle(source)
        self._panel_left = None
        if not store.power_borrowed:
            self._drop_steamdeck_ppt()

    def _settle_power(self, *sources) -> None:
        self._tdp_profiles.settle(*sources)
        if not self._tdp_profiles.power_borrowed:
            self._panel_left = None
            self._drop_steamdeck_ppt()

    def _awaits_charger_limits(self, source, observation) -> bool:
        """The firmware raises its limits a while after the charger is plugged in."""
        limits = observation.surfaces.get(self._tdp_backend.name, {})
        return _power_source() == "charger" and any(
            limits[rail].max_w is not None and limits[rail].max_w < watts
            for rail, watts in zip(("pl1", "pl2", "pl3"), self._own_power(source) or ()) if rail in limits
        )

    def _write_power_back(self, source, rails, firmware_profile=None) -> bool:
        backend = self._tdp_backend
        if getattr(backend, "unit", "W") != "W":
            return True
        if not self._game_power_write_allowed():
            return False  # Steam's while that game runs: owed until it closes
        current, panel_mode = backend.read_profile(), (self._tdp_profiles.loan(source) or {}).get("panel_mode")
        if current not in (None, _CUSTOM_MODE, panel_mode):
            # Someone chose this mode since; written again it also lifts a cap Panel left in the chip.
            return not self._tdp_rewrite_after_hold_release or bool(backend.set_profile(current))
        # The rails go first: a named mode refuses them, and Panel's would be waiting in the custom one.
        named = firmware_profile not in (None, _CUSTOM_MODE)
        in_custom = named and (self._tdp_profiles.loan(source) or {}).get("in_custom")
        # From one named mode to another, the custom one was never touched.
        untouched = named and not in_custom and current not in (None, _CUSTOM_MODE)
        written = untouched or self._write_rails_back(source, in_custom or rails)
        if in_custom and not written:
            self._write_rails_back(source, in_custom)  # the last chance: a named mode takes no rails
        if self._kept_source() != source:
            return False
        if named:
            if backend.set_profile(firmware_profile):
                return bool(backend.disown())
            if firmware_profile in backend.profile_choices():
                return False  # its watts alone are not the mode it had
        return written and bool(backend.disown())

    def _write_rails_back(self, source, rails) -> bool:
        backend, in_chip = self._tdp_backend, self._machine_power_rails(self._observe_tdp_sync())
        if self._kept_source() != source:
            return False
        in_place = in_chip == tuple(rails or ()) and backend.read_profile() in (None, _CUSTOM_MODE)
        if not rails or (not self._tdp_rewrite_after_hold_release and in_place):
            return True
        mode = "estable" if len(set(rails)) == 1 else "custom"
        found = dict(zip(("pl1", "pl2", "pl3"), rails))
        levels = {**found, **backend.physical_levels({**found, "mode": mode})}
        result = self._apply_tdp_targets(levels, _power_source() == "charger", False, giving_back=source)
        decky.logger.info("TDP power given back ok=%s power=%s", result.ok, list(rails))
        return bool(result.ok and (result.applied_w is not None or not (backend.readback and backend.tells_power)))

    def _note_rails_in_custom(self, source, rails) -> bool:
        store = self._tdp_profiles
        try:
            if store.owes(source) and not store.loan(source).get("in_custom"):
                store.lend(source, needed=True, in_custom=rails)
        except OSError:
            return False
        return True

    def _note_source_crossed(self, source) -> None:
        """The charger moved during a write: Panel's watts may be in both sources, or in part of each."""
        store, now = self._tdp_profiles, self._kept_source()
        if now == source or not store.power_borrowed:
            return
        _source, reading, rails = self._look_at_power()
        self._power_half_written = True
        untouched = self._untouched_rails(now, rails)
        if not store.owes(now):
            self._owe_unseen_source(now, untouched, rails and reading)
        self._panel_left = now, None

    def _untouched_rails(self, source, rails) -> list | None:
        """What the chip shows, when neither Panel's writes nor the other power source can have left it there."""
        loans = self._tdp_profiles.loans
        others = [loan for name, loan in loans.items() if name != source]
        panels = {watts for loan in loans.values() for watts in (loan.get("panel") or (None, {}))[1].values()}
        written = self._watts_before_start if self._tdp_last_written is None else self._tdp_last_written.values()
        if not rails or written is None:
            return None
        # Some firmware takes along what the other source had, as far as each limit goes.
        taken = [{*panels, *written, *(loan["own"][rail] for loan in others if loan.get("own"))} for rail in range(3)]
        left_there = any if self._power_half_written else all
        return None if left_there(
            any(ours in (watts, top) and watts >= ours for watts in theirs - {None})
            for ours, theirs, top in zip(rails, taken, self._power_tops())
        ) else list(rails)

    def _owe_unseen_source(self, source, own=None, panel=None) -> None:
        """Panel's watts reached a power source before Panel could note what it had: an earlier look knows better."""
        store = self._tdp_profiles
        own = own or store.seen(source)
        mode = next((loan.get("mode") for loan in store.loans.values()), None)
        store.settle(source)
        store.lend(source, own=list(own) if own else None, mode=mode, panel=panel)
        self._panel_shown = None

    def _track_panel_power(self, observation) -> None:
        """Some firmware keeps one power for the charger and another for the battery: Panel's stays in the one left behind."""
        source = self._kept_source()
        if self._panel_left and self._panel_left[0] == source:
            self._panel_left = source, self._power_reading(observation)
            if self._machine_power_rails(observation):
                self._panel_shown = source

    def _note_power_left_behind(self) -> None:
        store, here = self._tdp_profiles, self._kept_source()
        if self._power_own_shown != here:
            self._power_own_shown = None
        if self._panel_left and self._panel_left[0] != here:
            source, reading = self._panel_left
            if store.owes(source):
                store.lend(source, panel=reading)  # unread, it is still Panel's
            self._panel_left = None
        owed = [store.loan(source) for source in store.loans if store.owes(source)]
        if owed and self._keeps_power_per_source() and not store.owes(here) and not self._power_own_shown:
            source, reading, _rails = self._look_at_power()
            if reading and any(reading == loan.get("panel") for loan in owed):
                self._owe_unseen_source(source, panel=reading)
            elif reading:
                self._power_own_shown = source  # from here on, the same watts as Panel's are someone's choice

    def _finish_power_back(self) -> None:
        """With Panel out of the way: returns what is still owed where the machine is now."""
        store, now = self._tdp_profiles, time.monotonic()
        store.save_pending()
        self._note_power_left_behind()
        source, reading, rails = self._look_at_power()
        trusted = self._machine_power_trusted()
        loan = store.loan(source)
        if not store.owes(source):
            if rails and trusted:
                store.see(source, rails)
            if loan and rails != tuple(loan["own"]) and not self._steam_release_until and self._steam_lifted_power(None):
                store.settle(source)  # someone's maximum: SteamOS only answers after being announced
            return
        if now < max(self._steam_release_until, self._power_back_retry_at) or self._tdp_yielded or self._desktop_power_active():
            return
        # Written again unseen, it could undo what someone else chooses.
        if (loan.get("giving") and self._power_unread) or (
            not trusted and reading and self._chosen_since_return_began(source, reading, rails)
        ):
            return
        if loan.get("giving") and loan.get("own") and rails and self._awaits_charger_limits(source, self._observe_tdp_sync()):
            return
        if self._tdp_control_on():
            self._settle_machine_power(True, read_on_ac())
        else:
            self._restore_power_handoff()

    def _restore_power_handoff(self, preserve_ownership=False) -> bool | None:
        try:
            return self._hand_power_back(preserve_ownership)
        finally:
            self._tdp_handing_back = False

    def _hand_power_back(self, preserve_ownership) -> bool | None:
        if self._capped_ryzenadj_max() is not None:
            backend = self._tdp_backend
            if not getattr(backend, "has_capped_transaction", False):
                return True
            if preserve_ownership and backend.safety_locked:
                return None
            if not self._capped_tdp_owner_clear():
                decky.logger.warning("FLIP 1S DS TDP release deferred: conflicting manager")
                return False
            return bool(trace_tdp_operation(backend, "release", backend.release))
        if self._monitor_only_power_fans():
            return True
        store = self._tdp_profiles
        if not preserve_ownership:
            self._begin_return()  # before the release, which moves the power by itself
        hardware_released = self._release_tdp_hardware(preserve_ownership)
        if hardware_released is not True:
            if hardware_released is False:
                if self._low_battery_sidecar_active() or getattr(self._tdp_backend, "safety_locked", False):
                    # These still have to move the power by themselves.
                    self._forget_return_began()
                else:
                    self._power_back_retry_at = time.monotonic() + _POWER_BACK_RETRY_S
            return hardware_released
        if preserve_ownership:
            return self._restore_hhd_tdp(preserve_ownership=True)
        to_hhd = self._settings.get("hhd_tdp_prev") is True
        given_back = self._give_power_back()
        if not self._restore_hhd_tdp():
            return False
        if to_hhd and not given_back:
            store.settle()  # the power is Handheld Daemon's to set now
        return given_back or to_hhd

    def _forget_return_began(self) -> None:
        source = self._kept_source()
        if self._tdp_profiles.owes(source):
            self._tdp_profiles.lend(source, giving=None, panel=None)

    # ---- TDP conflict + master switch --------------------------------------
    def _game_power_ownership_supported(self):
        return (
            getattr(getattr(self, "_device", None), "key", None)
            in ("steam_deck_lcd", "steam_deck_oled")
            and getattr(getattr(self, "_tdp_backend", None), "name", None) == "steamdeck-hwmon"
            and getattr(getattr(self, "_gpu_clock", None), "backend", None) == "amdgpu"
            and bool(getattr(getattr(self, "_gpu_clock", None), "supported", False))
        )

    def _game_power_ownership_has_context(self):
        store = getattr(self, "_power_ownership", None)
        if store is None or getattr(getattr(self, "_device", None), "key", None) not in (
            "steam_deck_lcd", "steam_deck_oled",
        ):
            return False
        state = store.state()
        return state["observed"] or state["explicit_owner"] is not None

    def _game_power_owner_state(self):
        store = getattr(self, "_power_ownership", None)
        state = store.state() if store is not None else {
            "context_appid": getattr(self, "_current_appid", None),
            "revision": 0, "observed": False, "steam_profile": None,
            "explicit_owner": None, "owner": "pdc",
            "write_allowed": True, "reason": "unobserved_legacy",
        }
        supported = self._game_power_ownership_supported()
        if not self._tdp_device_allows_control():
            state.update(owner=None, write_allowed=False, reason="monitor_only")
        elif not supported:
            if self._game_power_ownership_has_context():
                state.update(write_allowed=False, reason="ownership_capability_lost")
            else:
                state.update(owner="pdc", write_allowed=True, reason="unsupported_ownership")
        return {**state, "supported": supported,
                "reset_pending": getattr(self, "_game_power_reset", None) is not None}

    def _steam_powers_game(self, appid, own_profile):
        """For a game that is no longer the running one. `own_profile`: whether it had its own in Steam."""
        if appid is None or not self._game_power_ownership_supported():
            return False
        return (self._power_ownership.explicit_owner(appid) or ("steam" if own_profile else "pdc")) == "steam"

    def _steam_owns_game_power(self):
        """Settled on Steam, not just forbidden to Panel while something else finishes."""
        return (
            self._tdp_device_allows_control()
            and not getattr(self, "_game_power_context_transition", False)
            and getattr(self, "_game_power_reset", None) is None
            and self._game_power_owner_state()["owner"] == "steam"
        )

    def _game_power_write_allowed(self):
        return (
            self._tdp_device_allows_control()
            and not getattr(self, "_game_power_context_transition", False)
            and getattr(self, "_game_power_reset", None) is None
            and self._game_power_owner_state()["write_allowed"]
        )

    def _game_power_owned_by_steam(self):
        state = self._game_power_owner_state()
        return (
            self._current_appid is not None
            and state["supported"] and state["owner"] == "steam"
        )

    async def get_game_power_owner(self):
        self._init()
        return self._game_power_owner_state()

    def _clear_game_power_reset(self):
        pending = getattr(self, "_game_power_reset", None)
        self._game_power_reset = None
        if pending is not None:
            pending["timer"].cancel()
        return pending

    async def abort_game_power_reset(self, token):
        self._init()
        pending = getattr(self, "_game_power_reset", None)
        if pending is None or pending["token"] != token:
            return {**self._game_power_owner_state(), "ok": True, "detail": "reset_inactive"}
        self._clear_game_power_reset()
        if pending["appid"] == self._current_appid and self._game_power_write_allowed():
            try:
                tdp_result = await self._apply_tdp_now("game-power-reset-abort")
                if pending["appid"] != self._current_appid:
                    return {**self._game_power_owner_state(), "ok": False, "detail": "stale_context"}
                profile = (
                    self._gpu_profiles.clock(self._current_appid)
                    if self._module_enabled("system") and not self._frequency_managed_by_power()
                    else {"manual": False, "min": None, "max": None}
                )
                manual = bool(profile.get("manual"))
                requested = {"mode": "manual" if manual else "auto",
                             "min_mhz": profile.get("min"), "max_mhz": profile.get("max")}
                generation = self._next_gpu_generation()
                gpu_result = await self._offload_call(
                    lambda: self._run_gpu_clock(requested, auto=not manual, generation=generation)
                )
                self._record_gpu_clock_transition(gpu_result, "reset_abort")
                if not getattr(tdp_result, "ok", False) or not gpu_result.get("ok"):
                    return {**self._game_power_owner_state(), "ok": False, "detail": "reset_restore_failed"}
            except Exception as error:
                decky.logger.warning("Game power reset restoration failed: %s", type(error).__name__)
                return {**self._game_power_owner_state(), "ok": False, "detail": "reset_restore_failed"}
        self._record_tdp_transition("game-power-reset-abort", action="reset_abort")
        return {**self._game_power_owner_state(), "ok": True, "detail": ""}

    async def _expire_game_power_reset(self, token):
        pending = getattr(self, "_game_power_reset", None)
        if pending is not None and pending["token"] == token:
            decky.logger.warning("Game power reset timed out appid=%s", pending["appid"])
            await self.abort_game_power_reset(token)

    async def begin_game_power_reset(self, appid, expected_revision):
        self._init()
        appid = str(appid) if appid is not None else None
        state = self._game_power_owner_state()
        detail = (
            "reset_in_progress" if state["reset_pending"] or getattr(self, "_game_power_context_transition", False) else
            "unsupported_ownership" if not state["supported"] else
            "stale_context" if appid != self._current_appid else
            "stale_revision" if type(expected_revision) is not int or expected_revision != state["revision"] else
            "unresolved_owner" if state["owner"] not in ("pdc", "steam") else ""
        )
        if detail:
            return {**state, "ok": False, "detail": detail}
        token = secrets.token_urlsafe(24)
        timer = asyncio.get_running_loop().call_later(
            15, lambda: asyncio.create_task(self._expire_game_power_reset(token))
        )
        pending = {"token": token, "timer": timer, "appid": appid,
                   "revision": expected_revision, "owner": state["owner"],
                   "explicit_owner": state["explicit_owner"], "deadline": time.monotonic() + 15}
        self._game_power_reset = pending
        self._advance_tdp_generation()
        self._next_gpu_generation()
        self._reset_auto_session("power_reset")
        try:
            await self._drain_offloaded()
        except Exception:
            await self.abort_game_power_reset(token)
            raise
        if getattr(self, "_game_power_reset", None) is not pending:
            return {**self._game_power_owner_state(), "ok": False, "detail": "stale_context"}
        self._record_tdp_transition("game-power-reset-begin", action="reset_begin")
        return {**self._game_power_owner_state(), "ok": True, "detail": "", "token": token}

    async def finish_game_power_reset(self, token, steam_settings):
        self._init()
        pending = getattr(self, "_game_power_reset", None)
        if pending is None or pending["token"] != token:
            return {**self._game_power_owner_state(), "ok": False, "detail": "reset_inactive"}
        snapshots = []
        try:
            snapshot = validate_steam_settings(steam_settings)
            baseline = await self._offload_call(self._capture_game_power_baseline)
            current = self._game_power_owner_state()
            if (
                getattr(self, "_game_power_reset", None) is not pending
                or self._current_appid != pending["appid"]
                or current["revision"] != pending["revision"]
                or time.monotonic() >= pending["deadline"]
            ):
                raise OwnershipConflict("stale_context")
            if baseline is None or not current["supported"]:
                raise ValueError("baseline-required")
            if pending["owner"] == "pdc":
                snapshots = [(store, copy.deepcopy(store._data))
                             for store in (self._tdp_profiles, self._gpu_profiles)]
                self._save_game_power_baseline(pending["appid"], baseline)
                if pending["explicit_owner"] == "pdc":
                    self._power_ownership.set_owner(
                        pending["appid"], "pdc", pending["revision"], steam_settings=snapshot
                    )
        except Exception as error:  # Hardware readback failures must release the reset gate.
            rollback_ok = self._restore_game_power_profiles(snapshots)
            restored = await self.abort_game_power_reset(token)
            decky.logger.warning("Game power reset failed: %s", type(error).__name__)
            return {**self._game_power_owner_state(), "ok": False,
                    "detail": getattr(error, "reason", str(error)), "rollback_ok": rollback_ok,
                    "restore_ok": restored["ok"]}
        self._clear_game_power_reset()
        self._tdp_targets = None
        self._tdp_reconcile_memory = ReconcileMemory()
        self._record_tdp_transition("game-power-reset-finish", action="reset_finish")
        return {**self._game_power_owner_state(), "ok": True, "detail": ""}

    def _capture_game_power_baseline(self):
        if (
            self._device.key not in ("steam_deck_lcd", "steam_deck_oled")
            or self._tdp_backend.name != "steamdeck-hwmon"
            or getattr(self._gpu_clock, "backend", None) != "amdgpu"
            or self._settings.get("eco_enabled")
        ):
            return None
        ppt = self._tdp_backend.capture_ppt()
        gpu = self._gpu_clock.capture_state()
        if not isinstance(ppt, dict) or not isinstance(gpu, dict):
            return None
        slow, fast = ppt.get("slow"), ppt.get("fast")
        window = gpu.get("window")
        if (
            type(slow) is not int or type(fast) is not int
            or not 3 <= slow <= 29 or not slow <= fast <= 30
            or gpu.get("level") not in ("auto", "manual")
            or not isinstance(window, (tuple, list)) or len(window) != 2
            or any(type(value) is not int for value in window)
            or not 0 < window[0] <= window[1]
        ):
            return None
        return {"slow": slow, "fast": fast, "gpu": dict(gpu)}

    def _save_game_power_baseline(self, appid, baseline):
        scope = "global" if appid is None else "game"
        profile = copy.deepcopy(
            (self._tdp_profiles.game_profile(appid) if appid is not None else None)
            or self._tdp_profiles._data["global"]
        )
        profile.update(
            pl1=baseline["slow"], mode="custom", off2=0,
            off3=baseline["fast"] - baseline["slow"], auto_tdp=False,
        )
        profile.pop("follow_global", None)
        self._tdp_profiles._set_profile(scope, appid, profile)
        gpu = baseline["gpu"]
        self._gpu_profiles.set_clock(
            scope, gpu["level"] == "manual", *gpu["window"], appid=appid
        )

    def _restore_game_power_profiles(self, snapshots):
        restored = True
        for store, snapshot in snapshots:
            store._data = snapshot
            try:
                store._save()
            except OSError:
                restored = False
                decky.logger.warning("Power ownership baseline rollback failed")
        return restored

    async def set_game_power_owner(self, appid, owner, expected_revision, steam_settings=None):
        self._init()
        state = self._game_power_owner_state()
        if state["reset_pending"]:
            return {**state, "ok": False, "detail": "reset_in_progress"}
        if not state["supported"]:
            return {**state, "ok": False, "detail": "unsupported_ownership"}
        if appid is None or str(appid) != self._current_appid:
            return {**state, "ok": False, "detail": "stale_context"}
        if type(expected_revision) is not int or expected_revision != state["revision"]:
            return {**state, "ok": False, "detail": "stale_revision"}
        if owner not in ("steam", "pdc"):
            return {**state, "ok": False, "detail": "invalid_owner"}
        if steam_settings is not None:
            try:
                steam_settings = validate_steam_settings(steam_settings)
            except ValueError:
                return {**state, "ok": False, "detail": "invalid_steam_settings"}
        capture_baseline = owner == "pdc" and state["explicit_owner"] != "pdc"
        self._game_power_context_transition = True
        self._advance_tdp_generation()
        self._next_gpu_generation()
        self._reset_auto_session("power_owner_changed")
        snapshots = []
        try:
            await self._drain_offloaded()
            if capture_baseline:
                baseline = await self._offload_call(self._capture_game_power_baseline)
                if baseline is None:
                    return {**self._game_power_owner_state(), "ok": False,
                            "detail": "baseline-required"}
                current = self._game_power_owner_state()
                if current["context_appid"] != str(appid) or current["revision"] != expected_revision:
                    return {**current, "ok": False, "detail": "stale_context"}
                snapshots = [
                    (store, copy.deepcopy(store._data))
                    for store in (self._tdp_profiles, self._gpu_profiles)
                ]
                self._save_game_power_baseline(str(appid), baseline)
            if steam_settings is None:
                state = self._power_ownership.set_owner(appid, owner, expected_revision)
            else:
                state = self._power_ownership.set_owner(
                    appid, owner, expected_revision, steam_settings=steam_settings
                )
            if owner == "steam" and self._gpu_release_required():
                previous_marker = self._settings.get("gpu_handoff_pending", False)
                self._settings["gpu_handoff_pending"] = False
                try:
                    self._save()
                except OSError:
                    self._settings["gpu_handoff_pending"] = previous_marker
                    raise
                self._gpu_owned = False
        except (OwnershipConflict, OSError, ValueError) as error:
            rollback_ok = self._restore_game_power_profiles(snapshots)
            decky.logger.warning("Power ownership change failed: %s", type(error).__name__)
            return {**self._game_power_owner_state(), "ok": False,
                    "detail": getattr(error, "reason", "ownership_save_failed"),
                    "rollback_ok": rollback_ok}
        finally:
            self._game_power_context_transition = False
        self._tdp_targets = None
        self._tdp_reconcile_memory = ReconcileMemory()
        self._tdp_status, self._tdp_reason = "unverifiable", "game_power_owner"
        self._record_tdp_transition("game-power-owner", action="ownership")
        if owner == "steam":
            await self._announce_tdp_choice()
        return {**self._game_power_owner_state(), "ok": True, "detail": ""}

    async def update_game_steam_setting(self, appid, expected_revision, control_id, value):
        self._init()
        if getattr(self, "_game_power_reset", None) is not None:
            return {**self._game_power_owner_state(), "ok": False, "detail": "reset_in_progress"}
        if not self._game_power_ownership_supported():
            return {**self._game_power_owner_state(), "ok": False, "detail": "unsupported_ownership"}
        if appid is None or str(appid) != self._current_appid:
            return {**self._game_power_owner_state(), "ok": False, "detail": "stale_context"}
        try:
            await self._offload_call(lambda: self._power_ownership.set_steam_setting(
                appid, expected_revision, control_id, value
            ))
        except (OwnershipConflict, OSError, ValueError) as error:
            decky.logger.warning("Steam setting intent save failed: %s", type(error).__name__)
            return {**self._game_power_owner_state(), "ok": False,
                    "detail": getattr(error, "reason", "steam_setting_save_failed")}
        self._record_tdp_transition("game-steam-setting", action="intent_saved")
        return {**self._game_power_owner_state(), "ok": True, "detail": ""}

    def _steam_download_mode_active(self) -> bool:
        hold = getattr(self, "_steam_download_hold", None)
        return bool(hold is not None and hold.holding)

    def _tdp_owner_reason(self) -> str:
        return (
            "steam_download_mode"
            if self._steam_download_mode_active()
            else "external_owner"
        )

    def _capped_tdp_owner_clear(self) -> bool:
        self._capped_tdp_owner_confirmed = (
            self._powerstation_detector.capped_managers_clear(
                lambda: controller_hhd.read_state(timeout=0.5)
            )
        )
        return self._capped_tdp_owner_confirmed

    def _tdp_write_authorized(self) -> bool:
        return (
            not self._steam_download_mode_active()
            and self._game_power_write_allowed()
            and (getattr(self, "_os_id", None) != "anatase"
                 or self._tdp_external_owner is False)
            and (self._capped_ryzenadj_max() is None or self._capped_tdp_owner_confirmed)
        )

    async def _prime_tdp_ownership(self) -> bool | None:
        if self._capped_ryzenadj_max() is not None:
            await self._offload_call(self._capped_tdp_owner_clear)
        if self._os_id != "anatase":
            return False
        hhd_present = self._hhd_present()
        if not hhd_present:
            self._tdp_external_owner = False
            return False
        managing = await self._offload_call(
            self._hhd_tdp_client.current_tdp_enable
        )
        self._tdp_external_owner = managing is not False
        return managing

    async def _recover_tdp_startup_state(self) -> bool:
        managing = await self._prime_tdp_ownership()
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        sidecar_locked = bool(getattr(sidecar, "safety_locked", False))
        if sidecar_locked:
            if self._os_id == "anatase" and managing is not False:
                self._low_battery_hold_recovery_pending = True
                self._low_battery_hold_last_failure = "external_owner"
                decky.logger.warning(
                    "Interrupted low-battery TDP hold recovery deferred: external owner"
                )
                return False
            sidecar_recovered = await self._offload_call(
                self._recover_low_battery_hold_transaction
            )
            self._low_battery_hold_recovery_pending = not sidecar_recovered
            self._low_battery_hold_last_failure = (
                None if sidecar_recovered else "restore_failed"
            )
            if not sidecar_recovered:
                return False
        if self._os_id != "anatase" or managing is False:
            primary_recovered = await self._offload_call(
                self._recover_tdp_runtime_transaction
            )
            return primary_recovered
        if not getattr(self._tdp_backend, "safety_locked", False):
            return True
        reason = "external owner" if managing is True else "ownership unconfirmed"
        decky.logger.warning(
            "Interrupted TDP transaction recovery deferred: %s",
            reason,
        )
        return False

    def _recover_low_battery_hold_transaction(self) -> bool:
        backend = getattr(self, "_low_battery_hold_backend", None)
        if backend is None or not getattr(backend, "safety_locked", False):
            return True
        recover = getattr(backend, "recover_runtime_transaction", None)
        if not callable(recover):
            return False
        try:
            result = trace_tdp_operation(backend, "recover_hold", recover)
        except Exception as error:  # noqa: BLE001
            decky.logger.error(
                "Interrupted low-battery TDP hold recovery failed: %s",
                type(error).__name__,
            )
            return False
        ok = bool(isinstance(result, dict) and result.get("ok"))
        detail = result.get("detail") if isinstance(result, dict) else "invalid response"
        log = decky.logger.info if ok else decky.logger.warning
        log("Interrupted low-battery TDP hold recovery: %s", detail)
        return ok

    async def get_tdp_conflict(self) -> dict:
        """External managers and observed service presence, not exclusive ownership."""
        self._init()
        hhd_present = self._hhd_present()
        hhd_call = (
            self._offload_call(self._hhd_tdp_client.current_tdp_enable)
            if hhd_present
            else asyncio.sleep(0, result=False)
        )
        plugins, managing, powerstation, steamos_manager = await asyncio.gather(
            self._offload_call(self._read_tdp_rival_plugins),
            hhd_call,
            self._offload_call(self._powerstation_detector.tdp_active),
            self._offload_call(self._steamos_manager_detector.active)
            if self._device.key == "rog_ally"
            else asyncio.sleep(0, result=False),
        )
        self._tdp_rival_plugins = plugins
        if self._os_id == "anatase":
            self._tdp_external_owner = (
                managing is not False if hhd_present else False
            )
        return {
            "hhd_present": hhd_present,
            "hhd_managing": bool(managing),
            "powerstation_active": bool(powerstation),
            "steamos_manager_active": steamos_manager,
            "plugins": plugins,
        }

    async def take_tdp_control(self) -> dict:
        """Hand HHD's TDP module over to us (reversible), saving its previous value.
        ok only when the echo confirms it's off."""
        self._init()
        self._hhd_retaken = False
        if self._capped_ryzenadj_max() is not None:
            return {"ok": False, "hhd_managing": False,
                    "detail": "Disable other TDP managers before enabling Panel"}
        await self._ensure_recognised_desktop_migration()
        if getattr(self, "_desktop_recognition_migration_pending", False):
            managing = await self._offload_call(
                self._hhd_tdp_client.current_tdp_enable
            )
            return {
                "ok": False,
                "hhd_managing": bool(managing),
                "detail": "desktop migration pending",
            }
        if not await self._probe_tdp_backend(force=True):
            prev = await self._offload_call(
                self._hhd_tdp_client.current_tdp_enable
            )
            return {
                "ok": False,
                "hhd_managing": bool(prev),
                "detail": "tdp backend readback unavailable",
            }
        # HHD's REST client is blocking urllib — keep it off the loop.
        prev = await self._offload_call(self._hhd_tdp_client.current_tdp_enable)
        if prev is None:
            if self._os_id == "anatase":
                self._tdp_external_owner = True
            return {"ok": False, "hhd_managing": False}
        if prev and self._settings.get("hhd_tdp_prev") is None:
            self._settings["hhd_tdp_prev"] = True
            try:
                self._save()
            except Exception:  # noqa: BLE001
                self._settings["hhd_tdp_prev"] = None
                return {"ok": False, "hhd_managing": True}
        applied = await self._offload_call(
            lambda: self._hhd_tdp_client.set_tdp_enable(False)
        )
        if applied is not False:
            if self._os_id == "anatase":
                self._tdp_external_owner = True
            return {"ok": False, "hhd_managing": bool(applied)}
        if self._os_id == "anatase":
            self._tdp_external_owner = False
        if self._low_battery_hold_recovery_pending:
            recovered = await self._offload_call(
                self._recover_low_battery_hold_transaction
            )
            self._low_battery_hold_recovery_pending = not recovered
            self._low_battery_hold_last_failure = (
                None if recovered else "restore_failed"
            )
        else:
            recovered = True
        result = (
            await self._apply_take_control()
            if recovered
            else TdpResult(
                self._tdp_profiles.effective(self._current_appid)["pl1"],
                None,
                False,
                "low-battery-hold-recovery-failed",
            )
        )
        if not result.ok:
            hardware_released = await self._offload_call(
                self._release_tdp_hardware
            )
            if not hardware_released:
                return {
                    "ok": False,
                    "hhd_managing": False,
                    "detail": f"{result.detail}; hardware restore pending",
                }
            restore = await self._offload_call(self._restore_hhd_tdp_status)
            managing = restore.get("hhd_managing")
            if managing is None:
                managing = False
            if managing:
                self._tdp_profiles.settle()  # the power is Handheld Daemon's to set now
            if restore.get("ok"):
                detail = result.detail
            elif restore.get("hardware_ok"):
                detail = f"{result.detail}; HHD marker clear pending"
            else:
                detail = f"{result.detail}; HHD restore pending"
            return {
                "ok": False,
                "hhd_managing": bool(managing),
                "detail": detail,
            }
        self._remember_hhd_takeover(True)
        return {"ok": True, "hhd_managing": False}

    async def _apply_take_control(self):
        # A newer apply (startup, game change) can supersede this one; handing the
        # TDP back to HHD for that would leave Panel locked out until the next load.
        for _ in range(_TAKE_CONTROL_ATTEMPTS):
            result = await self._apply_tdp_now("take-control")
            if result.detail != "stale-generation":
                break
        return result

    def _remember_hhd_takeover(self, taken: bool) -> None:
        if self._settings.get("hhd_tdp_takeover") is taken:
            return
        self._settings["hhd_tdp_takeover"] = taken
        try:
            self._save()
        except Exception:  # noqa: BLE001
            decky.logger.warning("HHD takeover choice not saved")

    async def _resume_hhd_takeover(self) -> bool:
        if self._settings.get("hhd_tdp_takeover") is True:
            return await self._take_tdp_if_hhd_manages()
        return False

    async def _take_tdp_if_hhd_manages(self) -> bool:
        """Whether it was tried, not whether it worked."""
        if not self._tdp_control_on() or not self._hhd_present():
            return False
        try:
            managing = await self._offload_call(self._hhd_tdp_client.current_tdp_enable)
            if managing is not True:
                return False
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("HHD TDP state unavailable: %s", type(error).__name__)
            return False
        try:
            result = await self.take_tdp_control()
            decky.logger.info("HHD TDP takeover ok=%s", result.get("ok"))
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("HHD TDP takeover failed: %s", type(error).__name__)
        return True

    def _restore_hhd_tdp_status(self, preserve_ownership=False) -> dict:
        """Return HHD to its previous tdp_enable if we took it. Idempotent. Clears the
        marker only once the write confirms, so a failed hand-back is retried later."""
        prev = self._settings.get("hhd_tdp_prev")
        if prev is None or self._monitor_only_power_fans():
            return {
                "ok": True,
                "hardware_ok": True,
                "hhd_managing": None,
                "marker_cleared": True,
            }
        try:
            hhd_client = getattr(self, "_hhd_tdp_client", controller_hhd)
            echoed = hhd_client.set_tdp_enable(bool(prev))
            if echoed != bool(prev):
                if getattr(self, "_os_id", None) == "anatase":
                    self._tdp_external_owner = True
                return {
                    "ok": False,
                    "hardware_ok": False,
                    "hhd_managing": echoed if isinstance(echoed, bool) else None,
                    "marker_cleared": False,
                }
            if getattr(self, "_os_id", None) == "anatase":
                self._tdp_external_owner = bool(prev)
            if preserve_ownership:
                return {
                    "ok": True,
                    "hardware_ok": True,
                    "hhd_managing": bool(echoed),
                    "marker_cleared": False,
                }
            self._settings["hhd_tdp_prev"] = None
            try:
                self._save()
            except Exception:  # noqa: BLE001
                self._settings["hhd_tdp_prev"] = prev
                return {
                    "ok": False,
                    "hardware_ok": True,
                    "hhd_managing": bool(echoed),
                    "marker_cleared": False,
                }
            return {
                "ok": True,
                "hardware_ok": True,
                "hhd_managing": bool(echoed),
                "marker_cleared": True,
            }
        except Exception:  # noqa: BLE001
            return {
                "ok": False,
                "hardware_ok": False,
                "hhd_managing": None,
                "marker_cleared": False,
            }

    def _restore_hhd_tdp(self, preserve_ownership=False) -> bool:
        return bool(
            self._restore_hhd_tdp_status(preserve_ownership).get("ok")
        )

    def _restore_hhd_after_tdp_route_loss(self):
        if self._monitor_only_power_fans() or self._settings.get("hhd_tdp_prev") is None:
            return None
        self._remember_hhd_takeover(False)
        previous = self._settings.get("tdp_control_enabled", True)
        self._settings["tdp_control_enabled"] = False
        try:
            self._save()
        except Exception as error:  # noqa: BLE001
            self._settings["tdp_control_enabled"] = previous
            return {
                "ok": False,
                "hardware_ok": False,
                "marker_cleared": False,
                "error": type(error).__name__,
            }
        return self._restore_hhd_tdp_status()

    async def get_tdp_control_enabled(self) -> bool:
        self._init()
        await self._ensure_recognised_desktop_migration()
        return self._tdp_control_on()

    async def set_tdp_control_enabled(self, enabled: bool) -> bool:
        """OFF = stop writing rails and hand HHD back (step aside). ON = re-assert
        our setpoint."""
        self._init()
        if not self._tdp_device_allows_control():
            return False
        enabled = bool(enabled)
        capped = self._capped_ryzenadj_max() is not None
        if enabled and capped and not await self._offload_call(self._capped_tdp_owner_clear):
            decky.logger.warning("FLIP 1S DS TDP enable blocked: another manager is active or unconfirmed")
            return False
        if enabled:
            await self._ensure_recognised_desktop_migration()
            if getattr(self, "_desktop_recognition_migration_pending", False):
                return False
            if capped and self._tdp_backend.safety_locked:
                if not await self._offload_call(self._recover_tdp_runtime_transaction):
                    return False
            if not await self._probe_tdp_backend(force=True):
                return False
            if self._low_battery_hold_recovery_pending:
                if not self._tdp_write_authorized():
                    return False
                recovered = await self._offload_call(
                    self._recover_low_battery_hold_transaction
                )
                self._low_battery_hold_recovery_pending = not recovered
                self._low_battery_hold_last_failure = (
                    None if recovered else "restore_failed"
                )
                if not recovered:
                    return False
        self._tdp_handing_back = not enabled
        self._settings["tdp_control_enabled"] = enabled
        self._save_or_retry()
        if not enabled:
            self._remember_hhd_takeover(False)
            requested = (
                dict(self._tdp_targets.requested)
                if self._tdp_targets is not None
                else {}
            )
            self._advance_tdp_generation()
            released = bool(
                await self._offload_call(self._restore_power_handoff)
            )
            if self._power_uses_levels():
                self._apply_cpu()
                self._apply_gpu_clock()
            self._remember_tdp_observation(
                await self._offload_call(self._observe_tdp_sync)
            )
            self._tdp_targets = None
            self._tdp_status = "unverifiable" if released else "rejected"
            self._tdp_reason = "control_disabled" if released else "release_failed"
            self._record_tdp_transition(
                (
                    "control-disabled"
                    if released
                    else "control-disable-release-failed"
                ),
                action="release",
                requested=requested,
            )
        else:
            if self._retired_experimental_tdp_unlock():
                retired = await self._retire_experimental_tdp_unlock_or_disable()
                if not retired.get("ok"):
                    return False
            else:
                if self._power_uses_levels():
                    self._apply_cpu()
                    self._apply_gpu_clock()
                result = await self._apply_tdp_now("control-enabled")
                if capped and not result.ok:
                    decky.logger.warning("FLIP 1S DS TDP enable failed: %s", result.detail)
                    await self.set_tdp_control_enabled(False)
                    return False
        return enabled

    async def set_seen_autotdp_notice(self, seen: bool) -> bool:
        self._init()
        self._settings["seen_autotdp_notice"] = bool(seen)
        self._save()
        return bool(seen)

    async def set_seen_tdp_conflict_takeover(self, seen: bool) -> bool:
        self._init()
        self._settings["seen_tdp_conflict_takeover"] = bool(seen)
        self._save()
        return bool(seen)

    async def set_hide_tdp_steamos_card(self, hidden: bool) -> bool:
        self._init()
        self._settings["hide_tdp_steamos_card"] = bool(hidden)
        self._save()
        return bool(hidden)

    async def dismiss_kernel_support_notice(self) -> bool:
        self._init()
        self._settings["kernel_support_notice_dismissed"] = True
        self._save()
        return True

    def _kernel_support_state(self) -> dict | None:
        if not getattr(self._tdp_backend, "kernel_power_limits_missing", False):
            return None
        return {
            "visible": not self._settings.get("kernel_support_notice_dismissed", False),
        }

    async def dismiss_charger_notice(self) -> bool:
        self._init()
        self._settings["charger_notice_dismissed_at"] = time.time()
        self._save()
        return True

    def _charger_unstable_state(self, now: float | None = None) -> dict | None:
        lifecycle = getattr(self, "_lifecycle", None)
        episode = lifecycle.diagnostics().get("ac_unstable") if lifecycle is not None else None
        if not episode:
            return None
        now = time.time() if now is None else now
        dismissed_at = self._settings.get("charger_notice_dismissed_at")
        snoozed = (
            isinstance(dismissed_at, (int, float))
            and now - dismissed_at < _CHARGER_NOTICE_SNOOZE_S
        )
        return {
            "visible": not snoozed and now - episode["last_at"] < _CHARGER_NOTICE_TTL_S,
            "started_at": episode["started_at"],
            "last_at": episode["last_at"],
            "transitions": episode["transitions"],
        }

    # ---- Fans (read-only monitor) ------------------------------------------
    def _read_fans(self) -> dict:
        """hwmon fan/temp reading, with EC-readable RPM merged in for devices that
        expose NO hwmon fan (Legion Go 2 reads RPM over the EC). Shared by the
        monitor RPC and the telemetry sampler so both see the real RPM, not an empty
        list. Honest: a value only appears when actually readable. Never raises."""
        state = self._fan_reader.read()
        if not state["fans"]:
            try:
                hw = self._fan_ctrl.read_state()
                ec_fans = [{"label": f.get("key", "fan"), "rpm": rpm, "percent": None}
                           for f in hw.get("fans", []) if (rpm := f.get("rpm")) is not None]
                if ec_fans:
                    state = {**state, "supported": True, "fans": ec_fans}
            except Exception:  # noqa: BLE001
                pass
        # Some kernels load lenovo_wmi_other but publish no hwmon fan node — read the
        # RPM straight from the EC so the monitor still shows the fan.
        if not state["fans"] and self._ec_rpm is not None:
            try:
                rpm = self._ec_rpm.read_rpm()
                if rpm is not None and rpm > 0:
                    state = {**state, "supported": True,
                             "fans": [{"label": "fan", "rpm": rpm, "percent": None}]}
            except Exception:  # noqa: BLE001
                pass
        return state

    async def get_fan_state(self) -> dict:
        self._init()
        return await self._offload_call(self._read_fans)

    def _driving_temp(self):
        """Live driving temperature (max of CPU/GPU) for software-loop backends.
        Never raises; returns None if no temp is readable."""
        try:
            pair = self._fan_reader.driving_temps()
            cpu, gpu = pair if pair is not None else extract_cpu_gpu_temps(self._fan_reader.read())
            vals = [t for t in (cpu, gpu) if t is not None]
            return max(vals) if vals else None
        except Exception:  # noqa: BLE001
            return None

    # ---- Fan-curve control (global + per-game, persisted) -------------------
    def _recover_gpd_fan_sync(self):
        if self._monitor_only_power_fans() or getattr(self, "_gpd_fan_recovery_done", False):
            return None
        self._gpd_fan_recovery_done = True
        if bool(getattr(self._fan_ctrl, "supported", False)):
            return None

        outcome = gpd_recovery.ensure_gpd_fan(self._device)
        if outcome["eligible"] and outcome["abi_after"]:
            try:
                self._fan_ctrl = self._select_fan_backend()
            except Exception as exc:  # noqa: BLE001 — retain firmware-auto/null
                outcome["error"] = type(exc).__name__

        return {
            **outcome,
            "backend": getattr(self._fan_ctrl, "name", "null"),
            "supported": bool(getattr(self._fan_ctrl, "supported", False)),
        }

    async def _recover_gpd_fan(self) -> None:
        if (
            getattr(self._fan_ctrl, "supported", False)
            or getattr(self._device, "key", None) not in gpd_recovery.RECOVERY_KEYS
        ):
            return
        try:
            outcome = await self._offload_call(self._recover_gpd_fan_sync)
        except Exception as exc:  # noqa: BLE001 — startup must continue
            decky.logger.warning("GPD fan recovery error=%s", type(exc).__name__)
            return
        if outcome is None or not outcome["eligible"]:
            return
        encoded = json.dumps(outcome, sort_keys=True, separators=(",", ":"))
        log = decky.logger.info if outcome["supported"] else decky.logger.warning
        log("GPD fan recovery %s", encoded)

    def _fans_owned_by_panel(self) -> bool:
        # With fan control off, another tool may own the fans; only a release still
        # pending from the switch-off may write them.
        if self._monitor_only_power_fans():
            return False
        settings = getattr(self, "_settings", None)
        return (
            settings is None
            or self._module_enabled("fanControl")
            or settings.get("fan_release_pending") is True
        )

    def _select_fan_backend(self, experimental=None):
        if experimental is None:
            experimental = bool(self._settings.get("fan_experimental", False))
        return fan_control.select_fan_backend(
            self._device, temp_fn=self._driving_temp, experimental=experimental,
            board_control=self._settings.get("board_fan_control_off") is not True)

    def _board_fan_state(self) -> dict:
        driver = getattr(self, "_board_fans", None)
        if driver is None:
            return {"supported": False}
        # A driver the system loads itself is driven by the curve until the user turns the
        # toggle off, so the toggle follows the fan backend actually in use.
        opted_out = self._settings.get("board_fan_control_off") is True
        controlled = not opted_out and (
            self._settings.get("board_fan_driver") is True
            or getattr(getattr(self, "_fan_ctrl", None), "name", None) == "generic-pwm"
        )
        return {**driver.state(), "supported": True, "enabled": controlled,
                "control_off": opted_out}

    def _set_board_fans_sync(self, enabled: bool, only: str | None = None) -> dict:
        driver = self._board_fans
        if self._fans_owned_by_panel():
            try:
                released = self._fan_ctrl.restore_auto()
                released_ok = not isinstance(released, dict) or bool(released.get("ok", True))
            except Exception:  # noqa: BLE001
                released_ok = False
        else:
            released_ok = True
        if enabled:
            self._settings["board_fan_control_off"] = False
            state = driver.load(only)
        elif released_ok:
            self._settings["board_fan_control_off"] = True
            state = driver.unload()
        else:
            # Unloading under a fan still in manual mode would strand it at its
            # last duty with no driver to move it again.
            state = driver.release_failed()
        reader = getattr(self, "_fan_reader", None)
        if reader is not None:
            reader.invalidate()
        self._fan_ctrl = self._select_fan_backend()
        self._reapply_fans_sync()
        decky.logger.info("Board fan driver %s", json.dumps(
            {**state, "backend": getattr(self._fan_ctrl, "name", "null")},
            sort_keys=True, separators=(",", ":")))
        return state

    # Models whose fan EC map is unknown: a report loads ec_sys read-only for one
    # dump so the registers can be matched against known OneXPlayer layouts.
    _REPORT_EC_PROBE_KEYS = frozenset({"onexplayer_3"})

    def _report_sysfs_snapshot(self, home, hostname) -> dict:
        from pdc_report import collector as report_collector
        probe = None
        if (getattr(getattr(self, "_device", None), "key", None) in self._REPORT_EC_PROBE_KEYS
                and not os.path.exists("/sys/kernel/debug/ec/ec0/io")
                and not os.path.isdir("/sys/module/ec_sys")):
            probe = {"loaded_for_report": False, "unloaded": None}
            probe["loaded_for_report"] = self._run_modprobe(["ec_sys"])
        try:
            snapshot = report_collector.sysfs_snapshot(home=home, hostname=hostname)
        finally:
            if probe and probe["loaded_for_report"]:
                probe["unloaded"] = self._run_modprobe(["-r", "ec_sys"])
        if probe is not None and isinstance(snapshot.get("ec"), dict):
            snapshot["ec"]["report_probe"] = probe
        return snapshot

    @staticmethod
    def _run_modprobe(args) -> bool:
        from controllers.detect import clean_env, resolve_bin
        try:
            return subprocess.run([resolve_bin("modprobe"), *args], check=False,
                                  capture_output=True, timeout=5,
                                  env=clean_env()).returncode == 0
        except Exception:  # noqa: BLE001
            return False

    async def set_board_fan_enabled(self, enabled: bool) -> dict:
        """Opt in to loading the motherboard's fan driver (desktop PCs only)."""
        self._init()
        if getattr(self, "_board_fans", None) is None:
            return {"supported": False}
        enabled = enabled is True
        state = await self._offload_call(lambda: self._set_board_fans_sync(enabled))
        self._settings["board_fan_driver"] = bool(
            state["channels"] > 0 and (enabled or state["loaded_by_panel"]))
        self._settings["board_fan_module"] = (
            self._board_fans.active_module if self._settings["board_fan_driver"] else None
        )
        self._save()
        self._ensure_fan_loop()
        return await self._offload_call(self._board_fan_state)

    def _ps5_fan_state(self) -> dict:
        return {
            **self._ps5_fan.state(),
            "target": self._settings.get("ps5_fan_target_c"),
            "other_controller": self._ps5_rival_plugin(),
            "guard_active": bool(getattr(self, "_ps5_console", None) and self._ps5_console.guard.active),
            "diagnostics": self._ps5_fan.diagnostics(),
        }

    def _ps5_rival_plugin(self) -> str | None:
        """Another Decky plugin that also writes the PS5 fan target and GPU clock."""
        now = _monotonic()
        cached = getattr(self, "_ps5_rival_cache", None)
        if cached is not None and now - cached[0] < _PS5_RIVAL_RECHECK_S:
            return cached[1]
        from decky_diagnostics import decky_plugins
        names = {plugin["name"] for plugin in decky_plugins(str(self._decky_plugins_root()))["plugins"]}
        rival = next((name for name in _PS5_RIVAL_PLUGINS if name in names), None)
        self._ps5_rival_cache = (now, rival)
        return rival

    def _log_ps5_fan(self, reason: str, target, result: dict) -> None:
        log = decky.logger.info if result["ok"] else decky.logger.warning
        log("PS5 fan target %s", json.dumps(
            {"reason": reason, "target": target, **result}, sort_keys=True, separators=(",", ":")))

    def _reapply_ps5_fan_sync(self) -> None:
        target = self._settings.get("ps5_fan_target_c")
        self._ps5_fan_pending = False
        self._ps5_led_pending = not self._reapply_ps5_led_sync()
        if getattr(self, "_ps5_fan", None) is None:
            return
        console = getattr(self, "_ps5_console", None)
        guarding = bool(console and console.guard.active)
        if target is None and self._settings.get("ps5_guard_holding") is True and not guarding:
            result = self._ps5_fan.release()
            self._log_ps5_console("guard_recovered", {"ok": result["ok"], "fan": result})
            if result["ok"]:
                self._set_ps5_guard_holding(False)
            self._ps5_fan_pending = not result["ok"]
            return
        if target is None:
            return
        if self._module_enabled("fanControl") and not guarding:
            result = self._ps5_fan.apply(target)
            self._log_ps5_fan("reapply", target, result)
            self._ps5_fan_pending = not result["ok"]
            if result["ok"]:
                self._set_ps5_guard_holding(False)

    def _apply_user_ps5_fan_target_sync(self, target) -> dict:
        # Runs on the executor after any queued console tick, so the guard state it
        # sees is the one the fan write races against.
        console = getattr(self, "_ps5_console", None)
        if console is not None and console.guard.active:
            self._settings["ps5_fan_target_c"] = target
            self._save()
            result = {"ok": True, "detail": "deferred_guard"}
            self._log_ps5_fan("user_deferred", target, result)
            return result
        result = self._ps5_fan.release() if target is None else self._ps5_fan.apply(target)
        self._log_ps5_fan("user", target, result)
        if result["ok"]:
            self._settings["ps5_fan_target_c"] = target
            self._settings["ps5_guard_holding"] = False
            self._save()
        return result

    def _set_ps5_guard_holding(self, holding: bool) -> None:
        if self._settings.get("ps5_guard_holding") is not holding:
            self._settings["ps5_guard_holding"] = holding
            self._save()

    def _reapply_ps5_led_sync(self) -> bool:
        console = getattr(self, "_ps5_console", None)
        preset = self._settings.get("ps5_led_preset")
        if console is None or preset is None or not self._module_enabled("system"):
            return True
        result = console.led.apply(preset)
        self._log_ps5_led_change("led_reapply", result)
        if result["detail"] == "not_ready":
            return False
        if result["detail"] == "unknown_preset":
            # The driver may still be registering its presets: forget only on a second miss.
            self._ps5_led_missing = getattr(self, "_ps5_led_missing", 0) + 1
            if self._ps5_led_missing < 2:
                return False
            self._ps5_led_missing = 0
            self._forget_ps5_led_preset()
            return True
        self._ps5_led_missing = 0
        return result["ok"]

    def _log_ps5_led_change(self, event: str, result: dict) -> None:
        # Retries repeat the same outcome; log only when it changes.
        key = (event, result["ok"], result["detail"], result.get("preset"))
        if key != getattr(self, "_ps5_led_logged", None):
            self._ps5_led_logged = key
            self._log_ps5_console(event, result)

    def _forget_ps5_led_preset(self) -> None:
        # A kernel update can rename or drop presets; keep the light as it is.
        self._settings["ps5_led_preset"] = None
        self._save()

    def _log_ps5_console(self, event: str, fields: dict) -> None:
        log = decky.logger.info if fields.get("ok", True) else decky.logger.warning
        log("PS5 console %s %s", event, json.dumps(fields, sort_keys=True, separators=(",", ":"), default=str))

    def _ps5_console_state(self) -> dict:
        console = self._ps5_console
        temps = self._ps5_console_temps()
        return {
            "supported": True,
            "temps": temps,
            "led": {
                "supported": console.led.supported,
                "presets": [
                    {"id": preset, "animated": ps5_led_animated(preset)}
                    for preset in console.led.presets()
                ],
                "active": self._settings.get("ps5_led_preset"),
                "pending": getattr(self, "_ps5_led_pending", False),
                "last": getattr(self, "_ps5_led_user_result", None),
            },
            "guard": {
                "enabled": self._settings.get("ps5_guard_enabled") is True,
                "threshold": self._settings.get("ps5_guard_threshold", PS5_GUARD_DEFAULT_C),
                "effective_threshold": self._ps5_guard_threshold(),
                "blocked": None if self._module_enabled("fanControl") else "fan_module_off",
                "alarm": self._settings.get("ps5_alarm_enabled") is True,
                "alarm_supported": console.buzzer_supported,
                "active": console.guard.active,
                "fan_held": bool(console.guard.active and self._ps5_fan and self._ps5_fan.read() == PS5_FAN_MIN_C),
                "fan_supported": bool(self._ps5_fan and self._ps5_fan.supported),
                "last_beep": console.last_beep,
            },
            "io": console.io.diagnostics(),
            "diagnostics": {
                "guard_episodes": list(console.guard.episodes),
                "peak_c": console.guard.peak_celsius,
                "gpu_limit": dict(self._ps5_gpu_limit),
                "fan_retries": getattr(self, "_ps5_fan_retries", 0),
                "fan_pending": getattr(self, "_ps5_fan_pending", False),
                "guard_release_pending": getattr(self, "_ps5_guard_release_pending", False),
                "light_pending": getattr(self, "_ps5_led_pending", False),
                "other_controller": self._ps5_rival_plugin(),
            },
        }

    def _ps5_console_temps(self) -> dict:
        try:
            apu = self._driving_temp()
        except Exception:  # noqa: BLE001
            apu = None
        return {"apu": apu, "ssd": self._ps5_console.ssd_celsius()}

    async def get_console_state(self) -> dict:
        """PlayStation 5 extras for Sistema: light, temperatures and thermal guard."""
        self._init()
        if getattr(self, "_ps5_console", None) is None:
            return {"supported": False}
        return await self._offload_call(self._ps5_console_state)

    async def set_console_led(self, preset) -> dict:
        self._init()
        console = getattr(self, "_ps5_console", None)
        if console is None:
            return {"supported": False}
        if not isinstance(preset, str):
            return {**await self._offload_call(self._ps5_console_state), "ok": False, "detail": "invalid_value"}
        def apply():
            outcome = console.led.apply(preset)
            self._ps5_led_user_result = outcome
            if outcome["ok"]:
                self._ps5_led_pending = False
                self._ps5_led_attempts = 0
                self._ps5_led_missing = 0
                self._settings["ps5_led_preset"] = preset
                self._ps5_led_replayed_at = _monotonic()
            return outcome

        result = await self._offload_call(apply)
        self._log_ps5_console("led", result)
        if result["ok"]:
            self._save()
        return {**await self._offload_call(self._ps5_console_state), "ok": result["ok"], "detail": result["detail"]}

    async def set_thermal_guard(self, enabled=None, threshold=None, alarm=None) -> dict:
        self._init()
        if getattr(self, "_ps5_console", None) is None:
            return {"supported": False}
        if isinstance(enabled, bool):
            self._settings["ps5_guard_enabled"] = enabled
        if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
            self._settings["ps5_guard_threshold"] = clamp_threshold(threshold)
        if isinstance(alarm, bool):
            self._settings["ps5_alarm_enabled"] = alarm
        self._save()
        self._log_ps5_console("guard_settings", {
            "enabled": self._settings["ps5_guard_enabled"],
            "threshold": self._settings["ps5_guard_threshold"],
            "alarm": self._settings["ps5_alarm_enabled"],
        })
        self._start_ps5_console_loop()
        return await self._offload_call(self._ps5_console_state)

    def _start_ps5_console_loop(self) -> None:
        if getattr(self, "_ps5_console", None) is None or getattr(self, "_shutting_down", False):
            return
        task = getattr(self, "_ps5_console_task", None)
        if task is not None and not task.done():
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._ps5_console_task = asyncio.create_task(self._ps5_console_loop())

    def _stop_ps5_console_loop(self) -> None:
        task = getattr(self, "_ps5_console_task", None)
        self._ps5_console_task = None
        if task is not None:
            task.cancel()

    async def _ps5_console_loop(self) -> None:
        failures = 0
        while True:
            await asyncio.sleep(_PS5_CONSOLE_TICK_S)
            try:
                await self._offload_call(self._ps5_console_tick)
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                failures += 1
                if failures in (1, 10, 100):
                    decky.logger.warning(
                        "PS5 console tick failed error=%s count=%d", type(error).__name__, failures)

    def _ps5_guard_threshold(self) -> int:
        # A fan target at or above the guard limit would keep the APU there, so the
        # guard would engage and release forever: it starts above the target instead.
        threshold = self._settings.get("ps5_guard_threshold", PS5_GUARD_DEFAULT_C)
        target = self._settings.get("ps5_fan_target_c") or PS5_FAN_DEFAULT_C
        return max(threshold, target + 5)

    def _sample_ps5_gpu_limit(self, now: float) -> None:
        """With a manual GPU limit on, record whether the live clock stays under it
        and what the CPU was doing, so a report shows if the boost override happens."""
        if not getattr(self._gpu_clock, "supported", False):
            return
        diagnostics = self._gpu_clock.diagnostics()
        applied, hardware = diagnostics.get("applied") or {}, diagnostics.get("range") or {}
        limit, ceiling = applied.get("max_mhz"), hardware.get("max_mhz")
        current = diagnostics.get("current_mhz")
        if limit is None or ceiling is None or current is None or limit >= ceiling:
            return
        stats = self._ps5_gpu_limit
        stats["samples"] += 1
        if current <= limit:
            return
        stats["over_limit"] += 1
        stats["last_over"] = {
            "gpu_mhz": current,
            "limit_mhz": limit,
            "cpu_khz": read_int("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq"),
            "boost": self._gpu_limit_overridden_by_boost(),
        }
        if now - self._ps5_gpu_logged_at >= _PS5_GPU_LOG_GAP_S:
            self._ps5_gpu_logged_at = now
            self._log_ps5_console("gpu_over_limit", {"ok": False, **stats["last_over"]})

    def _ps5_console_tick(self) -> None:
        console = self._ps5_console
        fan = self._ps5_fan
        settings = self._settings
        fan_ready = bool(fan and fan.supported and self._module_enabled("fanControl"))
        threshold = self._ps5_guard_threshold()
        step = console.guard.step(
            self._ps5_console_temps()["apu"],
            threshold=threshold,
            guard=fan_ready and settings.get("ps5_guard_enabled") is True,
            alarm=settings.get("ps5_alarm_enabled") is True,
        )
        if step.engage:
            self._set_ps5_guard_holding(True)
            self._ps5_rehold_logged = None
            result = fan.apply(PS5_FAN_MIN_C)
            self._log_ps5_console("guard_engaged", {
                "ok": result["ok"], "apu_c": console.guard.last_celsius, "threshold": threshold, "fan": result,
            })
        elif console.guard.active and (held := fan.read()) != PS5_FAN_MIN_C:
            self._set_ps5_guard_holding(True)
            result = fan.apply(PS5_FAN_MIN_C)
            key = ("guard_rehold", result["ok"], result["detail"], held)
            if key != getattr(self, "_ps5_rehold_logged", None):
                self._ps5_rehold_logged = key
                self._log_ps5_console("guard_rehold", {"ok": result["ok"], "found_c": held, "fan": result})
        if step.release or (self._ps5_guard_release_pending and not console.guard.active):
            target = settings.get("ps5_fan_target_c")
            result = fan.apply(target) if target is not None and fan_ready else fan.release()
            if step.release or result["ok"]:
                self._log_ps5_console("guard_released", {
                    "ok": result["ok"], "apu_c": console.guard.last_celsius, "fan": result,
                })
            self._ps5_guard_release_pending = not result["ok"]
            self._ps5_rehold_logged = None
            if result["ok"]:
                self._set_ps5_guard_holding(False)
        system_on = self._module_enabled("system")
        if step.beep and system_on:
            self._log_ps5_console("overheat_beep", {
                "ok": console.beep(), "apu_c": console.guard.last_celsius, "threshold": threshold,
            })
        now = _monotonic()
        if now - self._ps5_gpu_sampled_at >= _PS5_GPU_SAMPLE_S:
            self._ps5_gpu_sampled_at = now
            self._sample_ps5_gpu_limit(now)
        if system_on and getattr(self, "_ps5_led_pending", False) and now >= self._ps5_led_retry_at:
            self._ps5_led_pending = not self._reapply_ps5_led_sync()
            self._ps5_led_attempts = 0 if not self._ps5_led_pending else min(self._ps5_led_attempts + 1, 8)
            self._ps5_led_retry_at = now + min(_PS5_LED_RETRY_MAX_S, _PS5_CONSOLE_TICK_S * 2 ** self._ps5_led_attempts)
        preset = settings.get("ps5_led_preset")
        if system_on and preset and ps5_led_animated(preset) and not console.guard.active and now - self._ps5_led_replayed_at >= _PS5_LED_REPLAY_S:
            self._ps5_led_replayed_at = now
            result = console.led.replay(preset)
            if result["detail"] == "not_ready":
                pass
            elif result["detail"] == "unknown_preset":
                self._log_ps5_led_change("led_replay", result)
                self._ps5_led_pending = True
            else:
                self._log_ps5_led_change("led_replay", result)

    def _schedule_ps5_fan_retry(self) -> None:
        # The ICC link may not be up when Panel starts or resumes, and the driver probe
        # resets the target to 80 °C: retry until the console confirms the saved one.
        if not getattr(self, "_ps5_fan_pending", False):
            self._ps5_fan_retries = 0
            return
        attempt = getattr(self, "_ps5_fan_retries", 0)
        if attempt >= len(_AUTO_APPLY_RETRY_DELAYS_S):
            return
        self._ps5_fan_retries = attempt + 1
        previous = getattr(self, "_ps5_fan_retry_handle", None)
        if previous is not None:
            previous.cancel()
        self._ps5_fan_retry_handle = asyncio.get_running_loop().call_later(
            _AUTO_APPLY_RETRY_DELAYS_S[attempt],
            lambda: self._offload(self._reapply_ps5_fan_sync, done=self._schedule_ps5_fan_retry),
        )

    async def set_fan_target_temp(self, celsius) -> dict:
        """PlayStation 5: firmware autoservo target (°C); None returns the firmware default."""
        self._init()
        fan = getattr(self, "_ps5_fan", None)
        if fan is None:
            return {"supported": False}
        if celsius is not None and (isinstance(celsius, bool) or not isinstance(celsius, (int, float))):
            result = {"ok": False, "detail": "invalid_value"}
        elif not self._module_enabled("fanControl"):
            result = {"ok": False, "detail": "module_disabled"}
        else:
            target = None if celsius is None else clamp_target(celsius)
            result = await self._offload_call(lambda: self._apply_user_ps5_fan_target_sync(target))
        return {
            **await self._offload_call(self._ps5_fan_state),
            "ok": result["ok"],
            "detail": result["detail"],
        }

    def _restore_board_fans(self) -> None:
        if (getattr(self, "_board_fans", None) is None
                or self._settings.get("board_fan_driver") is not True
                or self._settings.get("board_fan_control_off") is True):
            return
        module = self._settings.get("board_fan_module")
        self._offload(
            lambda: self._set_board_fans_sync(True, module if isinstance(module, str) else None),
            done=self._ensure_fan_loop,
        )

    def _reapply_fans(self) -> None:
        """Push the effective fan curve off the event loop (Steam Deck's software-loop
        backend spawns a blocking systemctl). `done` (re)starts the curve loop on the
        event loop after the apply took ownership — race-free (see _ensure_fan_loop)."""
        self._offload(self._reapply_fans_sync, done=self._after_fan_reapply)

    def _restore_lost_fan_curve(self, now=None) -> None:
        """Write the curve again when the driver dropped it. Each loss soon after the last one waits
        longer, so Panel does not fight another program over the fans. Losses that follow Panel's own
        profile writes are no fight: written again at once, without counting."""
        now = _monotonic() if now is None else now
        lost = getattr(self._fan_ctrl, "curve_lost", None)
        own = profile_writes.count() != self._fan_curve_profile_writes
        if not callable(lost) or (now < self._fan_curve_retry_at and not own):
            return
        if not self._module_enabled("fanControl") or self._firmware_mode() != _CUSTOM_MODE:
            return
        if not lost() and not self._fan_curve_owed:
            return
        if own:
            decky.logger.info("Fan curve dropped by Panel's own profile change: writing it again")
            self._reapply_fans_sync()
            return
        again = now - self._fan_curve_restored_at < _FAN_CURVE_LOST_AGAIN_S
        self._fan_curve_wait_s = min(self._fan_curve_wait_s * 2, _FAN_CURVE_MAX_WAIT_S) if again else _FAN_CURVE_WAIT_S
        self._fan_curve_restored_at, self._fan_curve_retry_at = now, now + self._fan_curve_wait_s
        decky.logger.info("Fan curve not in place: writing it again (next check in %ss)", self._fan_curve_wait_s)
        self._reapply_fans_sync()

    def _after_fan_reapply(self) -> None:
        self._ensure_fan_loop()
        self._ps5_fan_retries = 0
        self._schedule_ps5_fan_retry()

    def _ensure_fan_loop(self) -> None:
        """Start a software-loop backend's periodic curve loop ON the event loop.
        Applies run off-loop (worker thread, no loop) where the backend's own start()
        no-ops — so the loop that re-evaluates the curve against live temperature (and
        enforces the high-temp guardian) would never run. Call after an apply has taken
        fan ownership (race-free via _offload's `done`). No-op for backends without a
        loop and when not driving (auto mode)."""
        ctrl = self._fan_ctrl
        starter = getattr(ctrl, "start", None)
        if callable(starter) and getattr(ctrl, "_owns_fan", False):
            try:
                starter()
            except Exception as error:  # noqa: BLE001 — starting the loop must never break an RPC
                self._log_fan_transition("loop_start_failed", ok=False, error=type(error).__name__)

    def _reapply_fans_sync(self) -> bool:
        """Apply the effective fan profile for the current game (or global). Returns
        whether the intended state was established (the apply/release reported ok) so
        callers that care — the reset — don't claim success on a refused re-apply.

        - auto      -> firmware control.
        - adaptive  -> drive the LEARNED curve (computed live from telemetry): the
                       balanced fit biased by the scope's silence↔cool dial. When
                       there isn't enough real data yet, fall back to firmware auto
                       (never fabricate a curve) — the card shows the learning state.
        - preset/custom -> write the stored 8-point curve to all fans.

        Guarded: a bad fan apply must never brick load.
        """
        self._fan_curve_profile_writes = profile_writes.count()
        if self._monitor_only_power_fans():
            return True
        try:
            self._reapply_ps5_fan_sync()
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("PS5 fan target reapply error=%s", type(error).__name__)
        if not self._module_enabled("fanControl"):
            # Fan control disabled: hand the fans back once and stop writing, so another
            # tool (CoolerControl, fancontrol) keeps what it sets afterwards.
            if self._settings.get("fan_release_pending") is not True:
                return True
            released = self._restore_fans_safe()
            if released:
                self._settings["fan_release_pending"] = False
                self._save()
            self._fan_apply_confirmed = False
            self._log_fan_transition("module_disabled", ok=bool(released))
            return released
        try:
            hw_state = self._fan_ctrl.read_state()
            if self._desktop_mode_on() and hw_state.get("independent"):
                profile = self._desktop_fans.effective(self._current_appid)
                ok = True
                for channel in ("system", "gpu"):
                    channel_profile = profile[channel]
                    channel_hw = next(
                        (fan for fan in hw_state.get("fans", []) if fan.get("key") == channel), {})
                    if not channel_hw.get("controllable", False):
                        continue
                    if channel_profile["preset"] == "auto" or not channel_profile["points"]:
                        result = self._fan_ctrl.set_auto(channel)
                    else:
                        if not self._arm_fremont_fan_handoff_marker():
                            ok = False
                            continue
                        result = self._fan_ctrl.set_curve(channel, channel_profile["points"])
                    ok = bool(result.get("ok")) and ok
                self._log_fan_transition("desktop_channels", ok=ok, profile=profile)
                return ok and self._sync_fremont_fan_handoff_marker()
            profile = self._fan_curves.effective(self._current_appid)
            if profile.get("split") and self._fan_split_available():
                return self._reapply_split_fans_sync(profile)
            preset = profile["preset"]
            points = None
            if preset == "adaptive":
                points = self._adaptive_curve_points(self._current_appid)
                if points is None:
                    mode = "adaptive_learning_auto"
                    res = self._fan_ctrl.set_auto(None)  # not enough data → firmware auto
                else:
                    mode = "adaptive_curve"
                    if not self._arm_fremont_fan_handoff_marker():
                        self._log_fan_transition(mode, ok=False, detail="handoff_marker")
                        return False
                    self._fan_curve_owed = True
                    res = self._fan_ctrl.apply_curve_all(points)
            elif preset == "auto" or not profile["points"]:
                mode = "auto"
                res = self._fan_ctrl.set_auto(None)
            else:
                mode = "curve"
                points = profile["points"]
                if not self._arm_fremont_fan_handoff_marker():
                    self._log_fan_transition(mode, ok=False, detail="handoff_marker")
                    return False
                self._fan_curve_owed = True
                res = self._fan_ctrl.apply_curve_all(points)
            # A malformed response (None / {} / no "ok") is not success, so reset_ok
            # can't ride a bad re-apply.
            confirmed = bool(res.get("ok")) if isinstance(res, dict) else False
            self._fan_apply_confirmed = confirmed
            self._fan_curve_owed = points is not None and not confirmed
            self._log_fan_transition(
                mode,
                ok=confirmed,
                preset=preset,
                points=points,
                detail=res.get("detail") if isinstance(res, dict) else "invalid_response",
            )
            return confirmed and self._sync_fremont_fan_handoff_marker()
        except Exception as error:  # noqa: BLE001
            self._fan_apply_confirmed = False
            self._sync_fremont_fan_handoff_marker()
            self._log_fan_transition("apply_failed", ok=False, error=type(error).__name__)
            return False

    def _fan_split_available(self) -> bool:
        return getattr(self._fan_ctrl, "split_available", False) is True

    def _reapply_split_fans_sync(self, profile: dict) -> bool:
        """Per-channel ("por separado") apply: each fan gets its own table, verified whole.
        Any channel failing returns BOTH fans to firmware auto (done by the backend)."""
        split_preset = profile.get("split_preset", "auto")
        by_channel = profile.get("points_by_channel")
        if split_preset == "auto" or not by_channel:
            mode = "split_auto"
            res = self._fan_ctrl.set_auto(None)
            by_channel = None
        else:
            mode = "split_curve"
            self._fan_curve_owed = True
            res = self._fan_ctrl.apply_curves(by_channel)
        confirmed = bool(res.get("ok")) if isinstance(res, dict) else False
        self._fan_apply_confirmed = confirmed
        self._fan_curve_owed = by_channel is not None and not confirmed
        self._log_fan_transition(
            mode,
            ok=confirmed,
            preset=split_preset,
            points_by_channel=by_channel,
            channels=list(by_channel) if by_channel else None,
            failed_channels=res.get("failed_channels") if isinstance(res, dict) else None,
            detail=res.get("detail") if isinstance(res, dict) else "invalid_response",
        )
        return confirmed and self._sync_fremont_fan_handoff_marker()

    def _log_fan_transition(self, mode: str, *, ok: bool, **fields) -> None:
        if getattr(self._fan_ctrl, "supported", True) is False:
            return
        event = {
            "mode": mode,
            "ok": ok,
            "backend": getattr(self._fan_ctrl, "name", type(self._fan_ctrl).__name__),
            "appid": self._current_appid,
            **{key: value for key, value in fields.items() if value is not None},
        }
        log = decky.logger.info if ok else decky.logger.warning
        log("Fan transition %s", json.dumps(event, sort_keys=True, separators=(",", ":"), default=str))

    def _adaptive_curve_points(self, appid):
        """The learned curve to drive in adaptive mode for *appid* (or None if there
        isn't enough real data yet). Balanced fit biased by the scope's silence↔cool
        dial, sanitized. Never raises; never fabricates a curve without data."""
        sugg = self._fan_suggestion(appid)
        if not sugg["available"] or not sugg["curves"]:
            return None
        bias = self._fan_curves.adaptive_bias(appid)
        pts = fan_suggest.biased_curve(sugg["curves"], bias)
        return [list(p) for p in pts]

    def _fan_curve_state(self, hw_state=None) -> dict:
        hw_state = hw_state if hw_state is not None else self._fan_ctrl.read_state()
        effective = self._fan_curves.effective(self._current_appid)
        # When idle (no game) the effective profile IS the global one — skip the
        # second store read.
        global_curve = effective if self._current_appid is None else self._fan_curves.effective(None)
        # A device that can't be controlled but exposes its firmware curve (MSI Claw)
        # shows it read-only, as [{temp, pct}]. Never activates when a write backend
        # is present; None everywhere else (the reader is cached, static config).
        firmware_points = None
        if not hw_state.get("supported") and self._ec_curve is not None:
            curve = self._ec_curve.read_curve()
            if curve:
                firmware_points = [{"temp": t, "pct": p} for t, p in curve]
        state = {
            "supported": hw_state.get("supported", False),
            "resettable": bool(getattr(self._fan_ctrl, "resettable", False)),
            "firmware_points": firmware_points,
            "source": hw_state.get("source"),
            "pwm_max": hw_state.get("pwm_max", 255),
            "preset": effective["preset"],
            "points": effective["points"],
            "custom_points": effective.get("custom_points"),
            "bias": effective.get("bias", 0),
            "global_preset": global_curve["preset"],
            "global_points": global_curve["points"],
            "has_game_profile": (self._current_appid is not None
                                 and self._fan_curves.has_game(self._current_appid)),
            "follows_global": self._fan_curves.is_following_global(self._current_appid),
            "appid": self._current_appid,
            "presets": [{"id": pid, "points": pts}
                        for pid, pts in fan_presets.RESOLVED.items()],
            # Experimental EC control (Legion Go S): available = device has the
            # unofficial channel; enabled = the user opted in.
            "experimental_available": getattr(self, "_fan_experimental_available", False),
            "experimental_enabled": bool(self._settings.get("fan_experimental", False)),
            "os_name": self._os_name,
            # OneXPlayer Apex on SteamOS: the kernel lacks the oxpec fan driver (it
            # lands in a newer kernel). Flag it so the UI can say control will work
            # once SteamOS updates — and offer the opt-in EC path meanwhile.
            "kernel_pending": self._fan_kernel_pending(),
            "kernel_locked": not hw_state.get("supported", False) and legion_ec.fan_table_locked(),
            # Active firmware mode governing the fan; None = custom / no firmware modes.
            "firmware_mode": (fw if (fw := self._firmware_mode()) != _CUSTOM_MODE else None),
            "has_firmware_modes": bool(self._firmware_choices()),
            "device_key": getattr(self._device, "key", None),
        }
        if getattr(self, "_board_fans", None) is not None:
            state["board_fans"] = self._board_fan_state()
        backend_diagnostics = getattr(self._fan_ctrl, "diagnostics", None)
        if callable(backend_diagnostics):
            try:
                state["backend_diagnostics"] = backend_diagnostics() or None
            except Exception as error:  # noqa: BLE001
                state["backend_diagnostics"] = {"error": type(error).__name__}
        if getattr(self, "_ps5_fan", None) is not None:
            state["target_temp"] = self._ps5_fan_state()
        if self._desktop_mode_on() and hw_state.get("independent"):
            profile = self._desktop_fans.effective(self._current_appid)
            hardware = {fan.get("key"): fan for fan in hw_state.get("fans", [])}
            state["independent"] = True
            state["channels"] = [
                {
                    "key": key,
                    "preset": profile[key]["preset"],
                    "points": profile[key]["points"],
                    "sensor": hardware.get(key, {}).get("sensor"),
                    "rpm": hardware.get(key, {}).get("rpm"),
                    "max_rpm": hardware.get(key, {}).get("max_rpm"),
                    "controllable": bool(hardware[key].get("controllable", False)),
                }
                for key in ("system", "gpu")
                if key in hardware
            ]
        else:
            state["independent"] = False
            state["channels"] = []
            split_available = self._fan_split_available()
            state["split_available"] = split_available
            state["split"] = False
            if split_available:
                split = self._fan_curves.split_state(self._current_appid)
                state["split"] = split is not None
                if split is not None:
                    split_preset, by_channel = split
                    state["preset"] = split_preset
                    state["split_preset"] = split_preset
                    state["points_by_channel"] = by_channel
                    state["custom_points_by_channel"] = effective.get("custom_points_by_channel")
                    state["channels"] = [
                        {"key": key, "preset": split_preset,
                         "points": (by_channel or {}).get(key)}
                        for key in fan_curves.CHANNELS
                    ]
        return state

    def _fan_kernel_pending(self) -> bool:
        if getattr(self._device, "key", None) != "onexplayer_apex":
            return False
        if "steamos" not in (self._os_name or "").lower():
            return False
        return not oxp_ec.oxpec_hwmon_present()

    async def _fan_curve_state_offloop(self) -> dict:
        return await self._offload_call(self._fan_curve_state)

    async def get_fan_curve_state(self) -> dict:
        self._init()
        return await self._fan_curve_state_offloop()

    def _desktop_fan_mutation_lock(self):
        lock = getattr(self, "_desktop_fan_rpc_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._desktop_fan_rpc_lock = lock
        return lock

    async def _commit_desktop_fan_mutation(self, mutate) -> dict:
        async with self._desktop_fan_mutation_lock():
            checkpoint = self._desktop_fans.checkpoint()
            mutate()
            applied = await self._offload_call(self._reapply_fans_sync)
            rollback_ok = None
            if not applied:
                self._desktop_fans.restore_checkpoint(checkpoint)
                rollback_ok = await self._offload_call(self._reapply_fans_sync)
            self._ensure_fan_loop()
            state = await self._fan_curve_state_offloop()
            state["apply_ok"] = bool(applied)
            if rollback_ok is not None:
                state["rollback_ok"] = bool(rollback_ok)
            return state

    async def set_desktop_fan_curve(self, channel: str, preset: str,
                                    points=None, scope: str = "global", appid=None) -> dict:
        self._init()
        if not self._desktop_mode_on() or channel not in ("system", "gpu"):
            return await self._fan_curve_state_offloop()
        hardware = self._fan_ctrl.read_state()
        channel_hw = next(
            (fan for fan in hardware.get("fans", []) if fan.get("key") == channel), {})
        if not channel_hw.get("controllable", False):
            return await self._fan_curve_state_offloop()
        if preset in fan_presets.RESOLVED:
            resolved_points = [list(point) for point in fan_presets.RESOLVED[preset]]
        elif preset == "custom" and isinstance(points, list) and points:
            resolved_points = [list(point) for point in fan_control.sanitize_curve(points)]
        elif preset == "auto":
            resolved_points = None
        else:
            return await self._fan_curve_state_offloop()
        resolved_scope = self._resolve_scope(scope, appid)
        if resolved_scope is None:
            return await self._fan_curve_state_offloop()
        return await self._commit_desktop_fan_mutation(lambda: self._desktop_fans.set_channel(
            resolved_scope, channel, preset, resolved_points, appid))

    async def set_desktop_fan_follow_global(self, follow: bool, appid) -> dict:
        self._init()
        if appid is not None:
            appid = str(appid)
            def mutate():
                if not follow and not self._desktop_fans.has_game(appid):
                    self._desktop_fans.create_game_from_global(appid)
                self._desktop_fans.set_follow_global(appid, bool(follow))
            return await self._commit_desktop_fan_mutation(mutate)
        return await self._fan_curve_state_offloop()

    async def set_fan_experimental(self, enabled: bool) -> dict:
        """Opt in/out of experimental EC fan control. Backend I/O runs off-loop."""
        self._init()
        enabled = bool(enabled)
        swapped = await self._offload_call(lambda: self._swap_fan_backend(enabled))
        if swapped:
            self._settings["fan_experimental"] = enabled
            self._store.save(self._settings)
            self._ensure_fan_loop()
        return await self._fan_curve_state_offloop()

    def _swap_fan_backend(self, enabled: bool) -> bool:
        """Release the current backend, rebuild it, and re-apply the effective curve."""
        active_experimental = bool(getattr(self._fan_ctrl, "experimental", False))
        if active_experimental or getattr(self._fan_ctrl, "supported", False):
            try:
                released = self._fan_ctrl.restore_auto()
            except Exception:  # noqa: BLE001
                released = None
            if not enabled and active_experimental and (
                not isinstance(released, dict) or not bool(released.get("ok"))
            ):
                return False
        self._fan_ctrl = self._select_fan_backend(experimental=enabled)
        self._reapply_fans_sync()
        return True

    async def set_fan_follow_global(self, follow: bool, appid) -> dict:
        """Toggle a game between its own fan curve and following the global one, keeping
        its stored curve (never deletes). Seeds from global on "use own" if it has none."""
        self._init()
        if appid is not None:
            appid = str(appid)
            self._set_current_appid(appid)
            if not follow and not self._fan_curves.has_game(appid):
                self._fan_curves.create_game_from_global(appid)
            self._fan_curves.set_follow_global(appid, bool(follow))
            self._reapply_fans()
        return await self._fan_curve_state_offloop()

    async def set_fan_preset(self, preset: str, scope: str, appid=None) -> dict:
        self._init()
        if preset not in fan_presets.PRESETS:
            decky.logger.warning("Fan request ignored: unknown preset %r", preset)
            return await self._fan_curve_state_offloop()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._fan_curve_state_offloop()
        if self._fan_split_scope(resolved, appid):
            self._fan_curves.set_split_preset(resolved, preset, fan_presets.RESOLVED[preset], appid)
        else:
            self._fan_curves.set_preset(resolved, preset, fan_presets.RESOLVED[preset], appid)
        self._reapply_fans()
        return await self._fan_curve_state_offloop()

    async def set_fan_adaptive(self, scope: str, appid=None) -> dict:
        """Select the Adaptive (learned) curve mode. Choosing this IS the opt-in to
        auto-learning for this scope: the learner now drives + re-fits the curve."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None or self._fan_split_scope(resolved, appid):
            return await self._fan_curve_state_offloop()  # adaptive only exists joined
        self._fan_curves.set_adaptive(resolved, appid)
        # Re-arm the mid-session drive, then drive the learned curve now (also sets the
        # anti-churn baseline so the periodic re-fit doesn't needlessly re-drive).
        self._adaptive_applied = False
        self._last_adaptive_points = None
        self._maybe_drive_adaptive_fan_curve()
        self._reapply_fans()  # covers the no-data case (firmware auto) honestly
        return await self._fan_curve_state_offloop()

    async def set_fan_adaptive_bias(self, bias: int, scope: str, appid=None) -> dict:
        """Set the silence↔cool bias of the Adaptive mode (also selects it). Drives
        the biased learned curve so the hardware reflects the dial immediately."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None or self._fan_split_scope(resolved, appid):
            return await self._fan_curve_state_offloop()
        self._fan_curves.set_adaptive_bias(resolved, bias, appid)
        # A new bias changes the target curve → reset the anti-churn baseline and drive.
        self._last_adaptive_points = None
        self._maybe_drive_adaptive_fan_curve()
        self._reapply_fans()
        return await self._fan_curve_state_offloop()

    def _fan_split_scope(self, resolved_scope, appid) -> bool:
        """Whether a write to this scope is per-channel (profile split AND the hardware can)."""
        return self._fan_split_available() and self._fan_curves.is_split_scope(resolved_scope, appid)

    async def set_fan_split(self, split: bool, scope: str, appid=None) -> dict:
        """Joined <-> per-channel ("Juntos / Por separado"). Only where the backend exposes
        independent channels; both channels start from the current curve, and going back keeps
        the joined curve untouched."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None or not self._fan_split_available():
            return await self._fan_curve_state_offloop()
        seed = None
        if split and self._fan_curves.effective(appid if resolved == "game" else None).get("preset") == "adaptive":
            seed = self._adaptive_curve_points(appid if resolved == "game" else None) \
                or [list(p) for p in fan_presets.RESOLVED["balanced"]]
        self._fan_curves.set_split(resolved, bool(split), seed, appid)
        self._reapply_fans()
        return await self._fan_curve_state_offloop()

    async def set_fan_curve_points(self, points: list, scope: str, appid=None, channel=None) -> dict:
        self._init()
        if not isinstance(points, list) or not points:
            return await self._fan_curve_state_offloop()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._fan_curve_state_offloop()
        # Store the SANITIZED curve (8 points, monotonic, hot-point safety floor) —
        # the same transform applied at write time — so the persisted/returned state
        # reflects what the hardware will actually run. Never show a curve we override.
        safe_points = [list(p) for p in fan_control.sanitize_curve(points)]
        if self._fan_split_scope(resolved, appid):
            if channel in fan_curves.CHANNELS:
                self._fan_curves.set_split_custom(resolved, channel, safe_points, appid)
            else:
                self._fan_curves.set_split_custom_both(resolved, safe_points, appid)
        else:
            self._fan_curves.set_custom(resolved, safe_points, appid)
        self._reapply_fans()
        return await self._fan_curve_state_offloop()

    async def set_fan_auto(self, scope: str, appid=None) -> dict:
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._fan_curve_state_offloop()
        if self._fan_split_scope(resolved, appid):
            self._fan_curves.set_split_auto(resolved, appid)
        else:
            self._fan_curves.set_auto(resolved, appid)
        self._reapply_fans()
        return await self._fan_curve_state_offloop()

    async def reset_fan_control(self) -> dict:
        """Recover a wedged software-loop fan control: hand the fan back to firmware
        (off the event loop), then re-establish the stored curve and read the state
        back. `reset_ok` reflects whether the release actually landed — a malformed or
        failed response is not success."""
        self._init()
        try:
            ctrl = self._fan_ctrl
            res = await self._offload_call(getattr(ctrl, "release_for_reset", ctrl.restore_auto))
            released = bool(res.get("ok")) if isinstance(res, dict) else False
        except Exception:  # noqa: BLE001
            released = False
        # Re-establish the stored curve off-loop, then restart the curve loop, before
        # reading the state back. reset_ok requires BOTH the release and the re-apply.
        reapplied = await self._offload_call(self._reapply_fans_sync)
        self._ensure_fan_loop()
        ctrl = self._fan_ctrl
        confirm = getattr(ctrl, "reset_confirmed", None) if getattr(ctrl, "owns_jupiter", False) else None
        if released and reapplied and callable(confirm):
            for attempt in range(5):
                if await self._offload_call(confirm) and ctrl is self._fan_ctrl:
                    break
                if attempt < 4:
                    await asyncio.sleep(0.5)
            else:
                reapplied = False
        state = await self._fan_curve_state_offloop()
        state["reset_ok"] = released and bool(reapplied)
        return state

    # ---- Fan-curve suggestion (suggestion brain over local telemetry) -------
    def _fan_suggestion(self, appid=None) -> dict:
        """Suggest a fan curve fit to a game's observed temperature band (sync core).

        Per-game only (the band is learned per game). Degrades honestly:
        - telemetry opted out  -> available False, reason "disabled"
        - device can't write    -> available False, reason "unsupported"
        - not enough/varied data -> available False, reason from enough_data
        Never raises. Shared by the RPC and the proactive auto-apply path.
        """
        key = str(appid) if appid is not None else self._current_appid

        def unavail(reason):
            return {"available": False, "curves": None, "band": None,
                    "minutes": 0, "seconds": 0, "reason": reason,
                    "target_minutes": fan_suggest.MIN_MINUTES,
                    "target_seconds": fan_suggest._MIN_SECONDS}

        # Device-can't-write is checked first: an unsupported device returns
        # "unsupported" (card stays silent) rather than nudging "turn on learning".
        if not self._fan_ctrl.supported:  # cheap property — no sysfs/EC read
            return unavail("unsupported")
        if not self._learning_active():
            return unavail("disabled")
        if key is None:
            return unavail("no_game")
        try:
            hist = self._telemetry.temp_histogram(key)
            total = sum(hist.values()) if hist else 0
            # Floor (not round) so `minutes` can't show the 30-min target while the
            # honest gate is still `too_few` (round(1770/60)=30 would lie). The FE
            # derives the progress bar + "min left" from raw `seconds` anyway.
            minutes = int(total // 60)
            ok, reason = fan_suggest.enough_data(hist)
            # Compute the candidate the moment there's ANY real observed dwell, so the
            # UI can show a live green preview while learning. Gated on total>0 so the
            # no_data verdict never carries a curve (no graph beside "start playing").
            # `available` (=ok) still gates applying — never apply without enough data.
            band = curves = None
            if total > 0:
                band = fan_suggest.band(hist)
                curves = {name: [list(p) for p in pts]
                          for name, pts in fan_suggest.suggest_curves(band).items()}
            return {"available": ok, "reason": reason, "minutes": minutes,
                    "seconds": total, "target_minutes": fan_suggest.MIN_MINUTES,
                    "target_seconds": fan_suggest._MIN_SECONDS, "band": band, "curves": curves}
        except Exception:  # noqa: BLE001
            return unavail("error")

    async def get_fan_suggestion(self, appid=None) -> dict:
        self._init()
        return self._fan_suggestion(appid)

    def _drive_adaptive_fan_curve(self, *, reapply: bool) -> None:
        """Drive the learned curve when the effective mode is Adaptive.

        Adaptive is a stateless MODE — it stores no points; the curve is computed
        live from telemetry here. Choosing the mode IS the opt-in, so the only guards
        are: a game is running and the effective curve is Adaptive. Never overrides a
        preset/custom/auto profile (that mode simply isn't Adaptive → we return).

        - reapply=False (mode selected / game entry): mark applied so the per-tick
          watcher can stop recomputing every 5 s. `_reapply_fans` does the actual
          hardware write on these paths.
        - reapply=True  (periodic ~30 min re-fit): recompute and re-drive the hardware
          only when the fit shifted appreciably (anti-churn vs the last driven curve).

        Cheap O(1) guards (running game + adaptive mode) run FIRST so the histogram is
        never walked otherwise. Never raises; never applies a fabricated curve."""
        try:
            appid = self._current_appid
            if appid is None or not self._fan_curves.is_adaptive(appid):
                return
            points = self._adaptive_curve_points(appid)
            if points is None:
                return  # not enough real data yet → firmware auto stays
            if reapply and not fan_suggest.curve_changed(self._last_adaptive_points, points):
                return  # nothing worth re-driving → no thermal/eMMC churn
            self._last_adaptive_points = points
            self._reapply_fans()  # push the (re)computed curve to the hardware
            self._adaptive_applied = True  # per-session watcher can stop now
        except Exception:  # noqa: BLE001
            pass

    def _maybe_drive_adaptive_fan_curve(self) -> None:
        """On selecting Adaptive / entering a game (or mid-session once enough data
        lands), compute and drive the learned curve to the hardware."""
        self._drive_adaptive_fan_curve(reapply=False)

    def _maybe_reapply_adaptive_fan_curve(self) -> None:
        """Periodically (every ~30 min of play) re-fit and re-drive the adaptive
        curve so it follows the game's RECENT thermal pattern (the histogram decays)."""
        self._drive_adaptive_fan_curve(reapply=True)

    # ---- Telemetry ----------------------------------------------------------
    def _collect_sample(self):
        """Build one telemetry sample from live readers.

        Returns (appid, sample_dict) while in-game, or None when idle.
        Never raises; any error degrades to None (no sample recorded).
        """
        if not self._learning_active():
            return None
        if self._ui_active or self._auto_focus_hold_active:
            return None
        try:
            # Snapshot the appid once: this method now runs on a worker thread
            # (via asyncio.to_thread) and spans a ~120 ms gpu_busy burst + fan
            # I/O, during which an event-loop RPC could reassign _current_appid.
            # Reading it once keeps the guard, the setpoint, and the returned
            # appid consistent so a sample is never mislabelled across a game
            # switch (telemetry honesty).
            appid = self._current_appid
            if appid is None:
                return None
            auto_context = self._auto_context
            auto_active = self._auto_runtime_active()
            auto_setpoint = self._auto_setpoint
            tdp_generation = self._tdp_generation
            pl1 = (
                auto_setpoint
                if auto_active
                else self._effective_levels(appid)[0]["pl1"]
            )

            pr = self._power_reader.read()
            fan = self._read_fans()  # includes EC RPM on devices without a hwmon fan
            if appid != self._current_appid:
                return None
            if tdp_generation != self._tdp_generation:
                return None
            if auto_active and (
                auto_context != self._auto_context
                or auto_setpoint != self._auto_setpoint
            ):
                return None

            # CPU / GPU temps — prefer labels "CPU" / "GPU", fall back to position
            temp_cpu, temp_gpu = extract_cpu_gpu_temps(fan)

            # Max RPM across all fans (None if no fans)
            fans = fan.get("fans") or []
            fan_rpms = [f["rpm"] for f in fans if f.get("rpm") is not None]
            fan_rpm = max(fan_rpms) if fan_rpms else None

            # boost = was the chip boosting at this PL1 (draw > PL1 + deadband)?
            # 1.0/0.0/None; its per-bin average = the honest "power-limited here?"
            # signal the learned band reads (tdp/suggest._satisfied).
            watts = pr.get("watts")
            boosting = auto_tdp.is_boosting(watts, pl1)
            boost = None if boosting is None else (1.0 if boosting else 0.0)

            sample = {
                "pl1": pl1,
                "watts": watts,
                "gpu_busy": pr.get("gpu_busy"),
                "boost": boost,
                "temp_cpu": temp_cpu,
                "temp_gpu": temp_gpu,
                "fan_rpm": fan_rpm,
            }
            return (appid, sample)
        except Exception:  # noqa: BLE001
            return None

    def _on_sample_collected(self, result) -> None:
        """Sampler callback after each stored sample (re-apply cadence).

        *result* is the (appid, sample) tuple that was stored, or None when idle.
        Idle ticks don't count — the counter reflects real play time. Every
        _REAPPLY_EVERY_TICKS in-game samples (~30 min) trigger a learned re-fit.

        While the effective mode is Adaptive and we have NOT yet driven the learned
        curve this session, try the gated drive on every in-game tick — so the moment
        `enough_data` flips true mid-session the curve lands immediately instead of
        waiting up to ~30 min for the next re-fit tick. The cheap O(1) mode guard runs
        first (in `_drive_adaptive_fan_curve`), and once driven the flag stops the
        suggestion from being recomputed every 5 s (only the 30-min re-fit runs).
        """
        if result is None:
            return
        if not self._adaptive_applied:
            self._maybe_drive_adaptive_fan_curve()  # gated; sets _adaptive_applied on success
        self._reapply_ticks += 1
        if self._reapply_ticks >= self._REAPPLY_EVERY_TICKS:
            self._reapply_ticks = 0
            self._maybe_reapply_adaptive_fan_curve()

    async def get_telemetry(self, appid=None) -> dict:
        self._init()
        key = str(appid) if appid is not None else self._current_appid
        if key is None:
            return {"samples_n": 0, "by_pl1": {}, "recent": []}
        return self._telemetry.aggregate(key)

    async def reset_telemetry(self) -> bool:
        """Wipe ALL learned usage data (TDP + fan) — start from scratch. Does NOT
        touch the user's manual TDP/fan profiles. The live windows are cleared too so
        the loop doesn't carry stale signal into the freshly-empty model."""
        self._init()
        self._telemetry.clear()
        self._auto_learning.reset()
        self._reset_auto_session("learning_reset")
        return True

    def _start_sampler(self) -> None:
        """Start the telemetry sampler and reset the ~30 min re-apply cadence so it
        aligns to when learning actually (re)begins — otherwise toggling telemetry
        mid-game would let `_reapply_ticks` drift out of phase with real dwell."""
        self._reapply_ticks = 0
        self._sampler.start()

    def _sync_sampler(self) -> None:
        """Start the sampler iff learning is effectively active (enabled AND a consumer
        — Power or Fans — is on), else stop it. Called when module state changes."""
        if getattr(self, "_sampler", None) is None:
            return
        if self._learning_active():
            self._start_sampler()
        else:
            self._sampler.stop()

    async def get_telemetry_enabled(self) -> bool:
        self._init()
        return bool(self._settings.get("telemetry_enabled", True))

    async def set_telemetry_enabled(self, enabled: bool) -> bool:
        """Opt out of (or back into) usage learning. Off stops the sampler so
        nothing is read or written during play; on resumes it."""
        self._init()
        enabled = bool(enabled)
        self._settings["telemetry_enabled"] = enabled
        self._save()
        self._sync_sampler()  # honours the Power/Fans dependency (also flushes on stop)
        return enabled

    async def get_learning_status(self) -> dict:
        """Capability + opt-in snapshot for the persistent learning banner (shown
        under the DeviceHeader). Reports what THIS device can actually learn:
        `tdp_supported` = a real TDP write backend exists; `fan_supported` = the
        device can WRITE fan curves (Null backends read-only → False). The banner
        combines these with the live running game (read on the frontend) to say —
        honestly — what is being learned, or that learning is paused when
        telemetry is off. Never claims to learn something this device can't."""
        self._init()
        return {
            "telemetry_enabled": bool(self._settings.get("telemetry_enabled", True)),
            "tdp_supported": await asyncio.to_thread(self._tdp_supported),
            "fan_supported": bool(self._fan_ctrl.supported),
            "auto_tdp_active": bool(
                self._current_appid is not None
                and self._module_enabled("autoTdp")
                and self._tdp_profiles.auto_tdp(self._current_appid)
                and await asyncio.to_thread(self._auto_tdp_supported)
            ),
        }

    async def get_unlock_battery_max(self) -> bool:
        self._init()
        return bool(self._settings.get("unlock_battery_max", False))

    async def set_unlock_battery_max(self, enabled: bool) -> bool:
        """Opt in/out of using the firmware max on battery. Re-applies TDP so the
        new ceiling (and any re-clamp of the current setpoint) takes effect now."""
        self._init()
        enabled = bool(enabled)
        self._settings["unlock_battery_max"] = enabled
        self._save()
        await self._apply_tdp_now("battery-ceiling")
        return enabled

    async def get_cooler_boost(self) -> bool:
        self._init()
        return bool(self._settings.get("cooler_boost", False))

    async def set_cooler_boost(self, enabled: bool) -> bool:
        """Opt in/out of the GPD Win 5 cooler-attached ceiling. Re-applies TDP so the
        new ceiling (and any re-clamp of the current setpoint) takes effect now."""
        self._init()
        enabled = bool(enabled)
        was_enabled = self._settings.get("cooler_boost", False) is True
        self._settings["cooler_boost"] = enabled
        self._save()
        if was_enabled and not enabled:
            # Otherwise a value set for the cooler would stay on as extra.
            self._sanitize_tdp_profiles(
                self._tdp_request_min(), self._safe_limits().max_ac_w
            )
        await self._apply_tdp_now("cooler-ceiling")
        return enabled

    async def get_experimental_tdp_unlock(self) -> bool:
        self._init()
        return bool(
            self._device.experimental_tdp_max_ac
            and self._settings.get("experimental_tdp_unlock") is True
        )

    def _retired_experimental_tdp_unlock(self) -> bool:
        return bool(
            self._device.key == "gpd_win_mini_2025"
            and self._device.experimental_tdp_max_ac is None
            and self._settings.get("experimental_tdp_unlock") is True
        )

    async def set_experimental_tdp_unlock(self, enabled: bool) -> dict:
        """Opt into a charger-only ceiling above the manufacturer range."""
        self._init()
        previous = (
            await self.get_experimental_tdp_unlock()
            or self._retired_experimental_tdp_unlock()
        )
        enabled = bool(enabled is True and self._device.experimental_tdp_max_ac)
        if enabled == previous:
            return {"enabled": previous, "ok": True, "detail": "unchanged"}
        if previous and not enabled and not self._tdp_control_on():
            return {
                "enabled": True,
                "ok": False,
                "detail": "TDP control disabled",
            }
        if enabled:
            self._settings["experimental_tdp_unlock"] = True
            try:
                self._save()
            except Exception as error:  # noqa: BLE001
                self._settings["experimental_tdp_unlock"] = previous
                return {
                    "enabled": previous,
                    "ok": False,
                    "detail": f"persist failed: {type(error).__name__}",
                }
        else:
            self._settings["experimental_tdp_unlock"] = False
            backend_was_supported = bool(self._tdp_backend.supported)
            recover = getattr(self._tdp_backend, "recover_safe_range", None)
            if callable(recover):
                recover()
        result = await self._apply_tdp_now("experimental-ac-ceiling")
        safe_reclamp_confirmed = bool(
            result.ok
            and result.applied_w is not None
            and self._safe_limits().min_w <= result.applied_w <= self._safe_limits().max_ac_w
        )
        if result.ok and (enabled or safe_reclamp_confirmed):
            if not enabled:
                try:
                    self._save()
                except Exception as error:  # noqa: BLE001
                    self._settings["experimental_tdp_unlock"] = previous
                    return {
                        "enabled": previous,
                        "ok": False,
                        "detail": f"persist failed: {type(error).__name__}",
                    }
                if not backend_was_supported and self._tdp_backend.supported:
                    self._start_tdp_guard_loop()
            return {"enabled": enabled, "ok": True, "detail": result.detail}
        self._settings["experimental_tdp_unlock"] = previous
        if enabled:
            try:
                self._save()
            except Exception as error:  # noqa: BLE001
                self._settings["experimental_tdp_unlock"] = True
                return {
                    "enabled": True,
                    "ok": False,
                    "detail": (
                        f"{result.detail}; rollback persist failed: "
                        f"{type(error).__name__}"
                    ),
                }
        detail = result.detail
        if not enabled and result.ok:
            detail = (
                f"{detail}; safe ceiling unconfirmed"
                if detail
                else "safe ceiling unconfirmed"
            )
        return {"enabled": previous, "ok": False, "detail": detail}

    async def _retire_experimental_tdp_unlock_or_disable(self) -> dict:
        result = await self.set_experimental_tdp_unlock(False)
        if not result.get("ok"):
            await self.set_tdp_control_enabled(False)
        return result

    # ---- Auto-TDP loop ------------------------------------------------------
    def _auto_target_max_fps(self):
        value = getattr(self._device, "display_refresh_hz", None)
        return int(value) if value is not None else None

    def _auto_config(self, appid):
        config = self._tdp_profiles.auto_config(appid)
        maximum = self._auto_target_max_fps()
        if maximum is None or config["target_fps"] <= maximum:
            return config
        return {**config, "target_fps": maximum}

    def _reported_auto_config(self, appid):
        config = self._auto_config(appid)
        if config.get("enabled") and not self._auto_tdp_supported():
            return {**config, "enabled": False}
        return config

    async def _sync_auto_stats_reader(self, active):
        self._auto_stats_reader_active = bool(active)
        await self._apply_stats_reader()

    def _native_frame_helper(self, argv: list[str]):
        # Started through the session's systemd so it runs the system python natively: launched
        # from the plugin it would run under the same x86 emulation as the plugin on ARM.
        session = self._kiosk.session()
        if session is None:
            return None
        return spawn_args(session, [
            "systemd-run", "--user", "--pipe", "--quiet", "--collect", "/usr/bin/python3", *argv[1:],
        ])

    def _gamescope_focus_app(self) -> int | None:
        focus = self._gamescope_stats.focus()
        if focus == "steam":
            return None
        try:
            # gamescope prints the uint32 id with %i: non-Steam shortcuts (high bit set) come negative.
            focused = int(focus) & 0xFFFFFFFF if focus else 0
        except ValueError:
            focused = 0
        if focused:
            return focused
        current = getattr(self, "_current_appid", None)
        if current and str(current).isdigit():
            return int(current)
        return self._hud_v2_live_appid

    def _kiosk_wants_fps(self) -> bool:
        now = time.monotonic()
        return any(
            polled is not None and now - polled < _KIOSK_FPS_HOLD_S
            for polled in (getattr(self, "_kiosk_fps_at", None), getattr(self, "_pixel_fps_at", None))
        )

    async def _apply_stats_reader(self):
        kiosk = self._kiosk_wants_fps()
        perf_wanted = kiosk or self._hud_v2_needs_frames()
        if perf_wanted:
            self._gamescope_perf.start()
        elif getattr(self, "_perf_reader_running", False):
            await asyncio.to_thread(self._gamescope_perf.stop)
        self._perf_reader_running = perf_wanted
        wanted = bool(getattr(self, "_auto_stats_reader_active", False)) or perf_wanted
        if wanted == getattr(self, "_stats_reader_running", False):
            return
        self._stats_reader_running = wanted
        if wanted:
            self._gamescope_stats.start()
        else:
            await asyncio.to_thread(self._gamescope_stats.stop)

    def _release_stats_readers_sync(self) -> None:
        if getattr(self, "_perf_reader_running", False) and not self._kiosk_wants_fps():
            self._gamescope_perf.stop()
            self._perf_reader_running = False
        if getattr(self, "_stats_reader_running", False) and not getattr(self, "_auto_stats_reader_active", False):
            if not getattr(self, "_perf_reader_running", False):
                self._gamescope_stats.stop()
                self._stats_reader_running = False

    def _start_auto_loop(self) -> None:
        if self._auto_task is not None and not self._auto_task.done():
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return  # no event loop in tests — skip task creation safely
        self._reset_auto_session("starting")
        self._auto_task = asyncio.create_task(self._auto_loop())

    def _stop_auto_loop(self) -> None:
        if self._auto_task is not None:
            self._auto_task.cancel()
            self._auto_task = None
        stats = getattr(self, "_gamescope_stats", None)
        if stats is not None:
            stats.stop()
        self._auto_stats_reader_active = False
        self._stats_reader_running = False

    def _reset_auto_session(self, reason="inactive") -> None:
        stats = getattr(self, "_gamescope_stats", None)
        if stats is not None:
            stats.clear()
        if (
            getattr(self, "_auto_controller", None) is not None
            and hasattr(self, "_tdp_generation")
        ):
            self._advance_tdp_generation()
        self._auto_controller = None
        self._auto_context = None
        self._auto_setpoint = None
        self._auto_seed_source = None
        self._auto_seed_watts = None
        self._auto_last_sample_at = None
        self._auto_applied = False
        self._auto_apply_blocked = False
        self._auto_apply_attempts = 0
        self._auto_apply_retry_at = 0.0
        self._auto_apply_exhausted = False
        self._auto_focus_hold_active = False
        self._auto_last_pre_ui = None
        if reason != "config_changed":
            self._auto_ui_hold_watts = None
        config = self._auto_config(self._current_appid)
        status = {
            "state": "paused",
            "reason": reason,
            "setpoint": None,
            "fps": None,
            "target_fps": config["target_fps"],
            "signal_age_s": None,
            "focus": None,
            "seed_source": None,
            "seed_watts": None,
            "held_watts": (
                self._auto_ui_hold_watts if self._ui_active else None
            ),
        }
        if (
            hasattr(self, "_auto_history")
            and getattr(self, "_auto_status", None) != status
        ):
            event = {"at": round(_monotonic(), 3), **status}
            self._auto_history.append(event)
            if hasattr(self, "_auto_transitions"):
                self._auto_transitions.append(event)
        self._auto_status = status

    def _ensure_auto_session(self, on_ac=None, observation=None):
        ac = read_on_ac() if on_ac is None else bool(on_ac)
        config = self._auto_config(self._current_appid)
        minimum, active = self._auto_effective_range(
            self._current_appid, ac, observation
        )
        context = (
            self._current_appid,
            config["target_fps"],
            config["initial_tdp"],
            ac,
            minimum,
            active,
        )
        if self._auto_controller is not None and self._auto_context == context:
            return self._auto_controller, False
        if self._auto_controller is not None:
            self._advance_tdp_generation()
        learned = None
        if self._learning_active():
            learned = self._auto_learning.seed(
                self._current_appid,
                config["target_fps"],
                ac,
                minimum,
                active,
            )
        initial = learned["watts"] if learned is not None else config["initial_tdp"]
        self._auto_controller = auto_tdp.AutoTdpController(
            initial_w=initial,
            min_w=minimum,
            max_w=active,
            target_fps=config["target_fps"],
        )
        self._auto_context = context
        self._auto_setpoint = self._auto_controller.setpoint
        self._auto_seed_source = "learned" if learned is not None else "initial"
        self._auto_seed_watts = self._auto_controller.setpoint
        self._auto_applied = False
        self._auto_apply_blocked = False
        self._auto_apply_attempts = 0
        self._auto_apply_retry_at = 0.0
        self._auto_apply_exhausted = False
        self._auto_status = {
            **self._auto_controller.snapshot().as_dict(),
            "reason": f"{self._auto_seed_source}_seed",
            "signal_age_s": None,
            "focus": None,
            "seed_source": self._auto_seed_source,
            "seed_watts": self._auto_seed_watts,
            "held_watts": (
                self._auto_ui_hold_watts if self._ui_active else None
            ),
        }
        return self._auto_controller, True

    def _auto_runtime_active(self):
        return bool(
            self._auto_controller is not None
            and self._auto_setpoint is not None
            and self._current_appid is not None
            and self._auto_control_active()
        )

    def _auto_control_active(self):
        return bool(
            not self._settings.get("eco_enabled")
            and self._module_enabled("autoTdp")
            and self._tdp_profiles.auto_tdp(self._current_appid)
            and self._firmware_mode() == _CUSTOM_MODE
            and self._auto_tdp_supported()
            and self._tdp_control_on()
            and self._tdp_write_authorized()
        )

    def _auto_ui_blocks_tdp_write(self, reason):
        reason = str(reason)
        if reason in ("auto-ui-floor", "auto-focus-floor", "auto-game-exit"):
            return False
        if reason == "guard" and self._current_appid is None:
            return False
        responsive_hold = self._ui_active or self._auto_focus_hold_active
        return bool(
            responsive_hold
            and (
                reason.startswith("auto-")
                or (
                    reason in ("guard", "settle-retry", "lifecycle", "reapply")
                    and (
                        self._auto_runtime_active()
                        or (
                            self._current_appid is None
                            and self._auto_control_active()
                        )
                    )
                )
            )
        )

    def _auto_context_is_current(self, controller, context, appid):
        return bool(
            self._auto_identity_is_current(controller, context, appid)
            and bool(context[3]) == read_on_ac()
        )

    def _auto_identity_is_current(self, controller, context, appid):
        return bool(
            controller is self._auto_controller
            and context == self._auto_context
            and appid == self._current_appid
        )

    def _auto_apply_confirmed(self, result, setpoint):
        if result.ok and result.applied_w is None and self._measured_route_active():
            return True
        if not result.ok or result.applied_w is None:
            return False
        tolerance = max(
            0,
            int(getattr(self._tdp_backend, "read_tolerance_w", 0)),
        )
        return abs(int(result.applied_w) - int(setpoint)) <= tolerance

    def _auto_observation_confirmed(self, observation, setpoint):
        tolerance = max(
            0,
            int(getattr(self._tdp_backend, "read_tolerance_w", 0)),
        )
        confirm = getattr(
            self._tdp_backend,
            "auto_observation_confirmed",
            None,
        )
        if callable(confirm):
            try:
                return bool(confirm(observation, setpoint, tolerance))
            except Exception:  # noqa: BLE001
                return False
        if self._measured_route_active():
            verdict = self._measured_verdict
            return verdict is None or verdict.state != "exceeded"
        if not callable(getattr(self._tdp_backend, "observe", None)):
            primary = observation.surfaces.get(self._tdp_backend.name, {})
            reading = primary.get(getattr(self._tdp_backend, "primary_rail", "pl1"))
            return bool(
                reading is not None
                and reading.applied_w is not None
                and abs(int(reading.applied_w) - int(setpoint)) <= tolerance
            )
        command = self._capture_tdp_command(
            "auto-confirm",
            bump=False,
            auto_watts=setpoint,
        )
        targets = build_targets(
            command.requested,
            command.safe_bounds,
            observation,
        )
        seen = set()
        for rails in observation.surfaces.values():
            for rail, reading in rails.items():
                expected = targets.target.get(rail)
                if expected is None:
                    continue
                if (
                    reading.applied_w is None
                    or abs(int(reading.applied_w) - expected) > tolerance
                ):
                    return False
                seen.add(rail)
        if set(targets.target) - seen:
            return False
        return True

    def _auto_observed_primary_watts(self, observation):
        primary = observation.surfaces.get(self._tdp_backend.name, {})
        rail = getattr(self._tdp_backend, "primary_rail", "pl1")
        reading = primary.get(rail)
        if reading is None or reading.applied_w is None:
            return None
        return int(reading.applied_w)

    def _accept_auto_apply(self, result, controller, ac):
        if self._auto_apply_confirmed(result, controller.setpoint):
            return controller
        if not (
            result.ok
            and result.applied_w is not None
            and self._tdp_status == "constrained"
            and self._tdp_reason in ("live_min", "live_max")
        ):
            return None
        constrained, _created = self._ensure_auto_session(
            ac,
            observation=self._tdp_observation,
        )
        if self._auto_apply_confirmed(result, constrained.setpoint):
            return constrained
        return None

    def _confirm_auto_apply(self, controller):
        controller.confirm_apply()
        self._auto_setpoint = controller.setpoint
        self._auto_applied = True
        self._clear_auto_apply_failure()

    def _clear_auto_apply_failure(self):
        self._auto_apply_blocked = False
        self._auto_apply_attempts = 0
        self._auto_apply_retry_at = 0.0
        self._auto_apply_exhausted = False

    def _schedule_auto_apply_retry(self):
        if self._auto_apply_attempts >= len(_AUTO_APPLY_RETRY_DELAYS_S):
            self._auto_apply_exhausted = True
            self._auto_apply_retry_at = (
                _monotonic() + _AUTO_APPLY_RETRY_DELAYS_S[-1]
            )
            self._auto_apply_blocked = True
            return
        index = self._auto_apply_attempts
        self._auto_apply_retry_at = (
            _monotonic() + _AUTO_APPLY_RETRY_DELAYS_S[index]
        )
        self._auto_apply_attempts += 1
        self._auto_apply_exhausted = False
        self._auto_apply_blocked = True

    def _restart_auto_for_power_source(self, on_ac):
        self._reset_auto_session("power_source_changed")
        self._ensure_auto_session(
            on_ac,
            observation=self._tdp_observation,
        )

    async def _recover_auto_apply(self, controller, context, appid, ac, reading):
        if self._ui_active:
            self._hold_auto_session("ui_active", reading)
            return
        if reading.get("reason") != "ok":
            decision = controller.pause(
                reading.get("reason", "fps_unavailable")
            )
            self._auto_setpoint = decision.setpoint
            self._record_auto_status(decision, reading)
            return
        if _monotonic() < self._auto_apply_retry_at:
            decision = controller.pause("apply_retry_wait")
            self._auto_setpoint = decision.setpoint
            self._record_auto_status(decision, reading)
            return

        observation = await self._read_tdp_observation()
        if not self._auto_identity_is_current(controller, context, appid):
            return
        if self._ui_active:
            self._hold_auto_session("ui_active", reading)
            return
        current_ac = read_on_ac()
        if current_ac != ac:
            self._restart_auto_for_power_source(current_ac)
            return
        if not self._auto_context_is_current(controller, context, appid):
            return
        if self._auto_observation_confirmed(observation, controller.setpoint):
            self._confirm_auto_apply(controller)
            decision = controller.pause("apply_recovered")
            self._record_auto_status(decision, reading)
            return
        if self._auto_apply_exhausted:
            self._auto_apply_retry_at = (
                _monotonic() + _AUTO_APPLY_RETRY_DELAYS_S[-1]
            )
            decision = controller.pause("apply_unconfirmed")
            self._auto_setpoint = decision.setpoint
            self._record_auto_status(decision, reading)
            return

        result = await self._apply_tdp_now(
            "auto-retry",
            on_ac=ac,
            auto_guard=(controller, context, appid),
        )
        if not self._auto_context_is_current(controller, context, appid):
            return
        if self._ui_active:
            self._hold_auto_session("ui_active", reading)
            return
        accepted = self._accept_auto_apply(result, controller, ac)
        if accepted is not None:
            self._confirm_auto_apply(accepted)
            decision = accepted.pause("apply_recovered")
            self._record_auto_status(decision, reading)
            return
        self._schedule_auto_apply_retry()
        decision = controller.pause(
            "apply_unconfirmed" if result.ok else "apply_failed"
        )
        self._auto_setpoint = decision.setpoint
        self._record_auto_status(decision, reading)

    async def _apply_auto_seed(self, reason, on_ac=None):
        """Apply an explicit starting point before the first trustworthy FPS sample.

        Enable, configuration and lifecycle actions may do this one write; autonomous
        adjustments remain gated on a fresh, focused Gamescope reading in `_auto_tick`.
        """
        controller = self._auto_controller
        context = self._auto_context
        appid = self._current_appid
        if controller is None or context is None or appid is None:
            return await self._apply_tdp_now(reason, on_ac=on_ac)
        if self._ui_active:
            self._hold_auto_session("ui_active")
            return TdpResult(controller.setpoint, None, False, "auto-ui-active")
        ac = read_on_ac() if on_ac is None else bool(on_ac)
        result = await self._apply_tdp_now(
            reason,
            on_ac=ac,
            auto_guard=(controller, context, appid),
        )
        if not self._auto_identity_is_current(controller, context, appid):
            return result
        if self._ui_active:
            self._hold_auto_session("ui_active")
            return result
        current_ac = read_on_ac()
        if current_ac != ac:
            self._restart_auto_for_power_source(current_ac)
            return result
        if not self._auto_context_is_current(controller, context, appid):
            return result
        accepted = self._accept_auto_apply(result, controller, ac)
        if accepted is not None:
            self._confirm_auto_apply(accepted)
            return result
        decision = controller.pause(
            "apply_unconfirmed" if result.ok else "apply_failed"
        )
        self._schedule_auto_apply_retry()
        self._auto_setpoint = decision.setpoint
        self._record_auto_status(decision, {})
        return result

    def _record_auto_status(self, decision, reading):
        status = {
            **decision.as_dict(),
            "signal_age_s": reading.get("age_s"),
            "focus": reading.get("focus"),
            "seed_source": self._auto_seed_source,
            "seed_watts": self._auto_seed_watts,
            "held_watts": (
                self._auto_ui_hold_watts
                if self._ui_active or self._auto_focus_hold_active
                else None
            ),
        }
        previous = getattr(self, "_auto_status", None)
        transition_fields = (
            "state",
            "reason",
            "setpoint",
            "target_fps",
            "focus",
            "seed_source",
            "seed_watts",
        )
        transitioned = previous is None or any(
            previous.get(field) != status.get(field)
            for field in transition_fields
        )
        if transitioned:
            decky.logger.info(
                "Auto-TDP transition %s",
                json.dumps(
                    {
                        **{field: status.get(field) for field in transition_fields},
                        "fps": status.get("fps"),
                        "signal_age_s": status.get("signal_age_s"),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            )
            self._auto_transitions.append({
                "at": round(_monotonic(), 3),
                **status,
            })
        if previous != status:
            self._auto_history.append({
                "at": round(_monotonic(), 3),
                **status,
            })
        self._auto_status = status
        return status

    def _hold_auto_session(self, reason, reading=None):
        controller = getattr(self, "_auto_controller", None)
        if controller is None:
            return self._auto_status
        decision = controller.hold(reason)
        self._auto_setpoint = decision.setpoint
        if reading is None:
            current = getattr(self, "_auto_status", {})
            reading = {
                "age_s": current.get("signal_age_s"),
                "focus": current.get("focus"),
            }
        return self._record_auto_status(decision, reading)

    def _auto_draw_w(self, power):
        """APU draw comparable with the setpoint, or None when it is not one."""
        if getattr(self._tdp_backend, "unit", "W") != "W":
            return None
        source = getattr(self._power_reader, "apu_power_source", None)
        if not callable(source):
            return None
        try:
            return power.get("watts") if source() else None
        except OSError:
            return None

    async def _auto_tick(self):
        async def inactive(reason):
            await self._sync_auto_stats_reader(False)
            self._reset_auto_session(reason)
            return self._auto_status

        if self._current_appid is None:
            return await inactive("no_game")
        if self._settings.get("eco_enabled"):
            return await inactive("eco_active")
        if not self._module_enabled("autoTdp"):
            return await inactive("module_disabled")
        if not self._tdp_profiles.auto_tdp(self._current_appid):
            return await inactive("disabled")
        if self._firmware_mode() != _CUSTOM_MODE:
            return await inactive("firmware_mode")
        if not await asyncio.to_thread(self._auto_tdp_supported):
            return await inactive("tdp_unsupported")
        if not self._tdp_control_on():
            return await inactive("control_disabled")
        if not self._tdp_write_authorized():
            return await inactive(self._tdp_owner_reason())

        await self._sync_auto_stats_reader(True)

        ac = read_on_ac()
        controller, _created = self._ensure_auto_session(
            ac,
            observation=self._tdp_observation,
        )
        context = self._auto_context
        appid = self._current_appid
        if self._ui_active:
            return self._hold_auto_session("ui_active")
        power = await asyncio.to_thread(self._power_reader.read)
        if not self._auto_identity_is_current(controller, context, appid):
            return self._auto_status
        if self._ui_active:
            return self._hold_auto_session("ui_active")
        live_ac = read_on_ac()
        if live_ac != ac:
            self._restart_auto_for_power_source(live_ac)
            return self._auto_status
        if not self._auto_context_is_current(controller, context, appid):
            return self._auto_status
        controller, _created = self._ensure_auto_session(
            ac,
            observation=self._tdp_observation,
        )
        context = self._auto_context
        appid = self._current_appid
        reading = self._gamescope_stats.read()
        if self._ui_active:
            return self._hold_auto_session("ui_active", reading)
        focus_lost = (
            reading.get("reason") == "no_game_focus"
            and reading.get("focus") in (None, "steam")
        )
        if focus_lost:
            if not self._auto_focus_hold_active:
                self._set_auto_focus_hold(True)
            decision = controller.step(
                fps=None,
                signal_reason="no_game_focus",
                gpu_busy=power.get("gpu_busy"),
            )
            self._auto_setpoint = decision.setpoint
            self._record_auto_status(decision, reading)
            if (
                self._auto_apply_blocked
                and _monotonic() < self._auto_apply_retry_at
            ):
                return self._auto_status
            await self._apply_auto_responsive_floor("no_game_focus", reading)
            return self._auto_status
        if self._auto_focus_hold_active:
            self._set_auto_focus_hold(False)
        self._auto_ui_hold_watts = None
        sample_at = reading.get("sample_at")
        if self._auto_apply_blocked:
            await self._recover_auto_apply(
                controller,
                context,
                appid,
                ac,
                reading,
            )
            return self._auto_status
        if (
            reading.get("reason") == "ok"
            and sample_at is not None
            and sample_at == self._auto_last_sample_at
        ):
            return self._auto_status
        if reading.get("reason") == "fps_stale" and controller.awaiting_sample():
            return self._auto_status
        if reading.get("reason") == "ok":
            self._auto_last_sample_at = sample_at
        decision = controller.step(
            fps=reading.get("fps"),
            signal_reason=reading.get("reason", "fps_unavailable"),
            gpu_busy=power.get("gpu_busy"),
            draw_w=self._auto_draw_w(power),
        )
        self._auto_setpoint = decision.setpoint
        self._record_auto_status(decision, reading)
        if not self._auto_context_is_current(controller, context, appid):
            return self._auto_status
        if self._ui_active:
            return self._hold_auto_session("ui_active", reading)
        if (
            decision.reason == "probe_stable"
            and self._learning_active()
            and not self._measured_route_active()
        ):
            try:
                recorded = self._auto_learning.record(
                    appid,
                    decision.target_fps,
                    ac,
                    decision.setpoint,
                    stable=True,
                )
            except Exception as error:  # noqa: BLE001
                recorded = False
                decky.logger.warning(
                    "Auto-TDP learning write failed: %s",
                    type(error).__name__,
                )
            if not recorded:
                decky.logger.warning("Auto-TDP learning observation was not saved")
        should_apply = decision.changed or (
            reading.get("reason") == "ok" and not self._auto_applied
        )
        if not should_apply:
            return self._auto_status
        live_ac = read_on_ac()
        if live_ac != ac:
            self._restart_auto_for_power_source(live_ac)
            return self._auto_status
        if self._ui_active:
            return self._hold_auto_session("ui_active", reading)
        result = await self._apply_tdp_now(
            "auto-start" if not self._auto_applied else "auto-step",
            on_ac=ac,
            auto_guard=(controller, context, appid),
        )
        if not self._auto_context_is_current(controller, context, appid):
            return self._auto_status
        if self._ui_active:
            return self._hold_auto_session("ui_active", reading)
        accepted = self._accept_auto_apply(result, controller, ac)
        if accepted is not None:
            self._confirm_auto_apply(accepted)
            return self._auto_status

        rejected = controller.reject_apply(
            "apply_unconfirmed" if result.ok else "apply_failed"
        )
        self._auto_setpoint = rejected.setpoint
        self._schedule_auto_apply_retry()
        self._record_auto_status(rejected, reading)
        if rejected.changed:
            await self._apply_tdp_now(
                "auto-rollback",
                on_ac=ac,
                auto_guard=(controller, context, appid),
            )
        return self._auto_status

    async def _auto_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(2)
                self._offer_pdc_refresh()
                await self._measured_power_tick()
                await self._auto_tick()
                await self._announce_tdp_choice()
                self._auto_last_tick_at = _monotonic()
                self._auto_last_error = None
            except asyncio.CancelledError:
                return
            except Exception as error:  # noqa: BLE001
                self._auto_last_error = {
                    "phase": "tick",
                    "type": type(error).__name__,
                }
                await self._sync_auto_stats_reader(False)
                self._reset_auto_session(f"error:{type(error).__name__}")

    # ---- Power draw + auto-TDP RPCs -----------------------------------------
    async def get_power_draw(self) -> dict:
        self._init()
        pr = await asyncio.to_thread(self._power_reader.read)
        auto = bool(
            self._tdp_profiles.auto_tdp(self._current_appid)
            and await asyncio.to_thread(self._auto_tdp_supported)
        )
        ac = await asyncio.to_thread(read_on_ac)
        setpoint = (
            self._auto_setpoint
            if self._auto_runtime_active()
            else self._effective_levels(self._current_appid, ac)[0]["pl1"]
        )
        observation_backend = self._tdp_observation_backend()
        if getattr(observation_backend, "blocking", False):
            observation = self._tdp_observation
            applied = None
        else:
            observation = await asyncio.to_thread(self._observe_tdp_sync)
            primary = observation.surfaces.get(observation_backend.name, {})
            primary_rail = getattr(observation_backend, "primary_rail", "pl1")
            primary_reading = primary.get(primary_rail)
            applied = self._confirmed_watts(primary_reading)
        peak = self._game_power_peak.get("sample")
        return {
            "watts": pr["watts"],
            **({"game_peak": peak} if peak else {}),
            "gpu_busy": pr["gpu_busy"],
            "auto_tdp": auto,
            "setpoint": setpoint,
            "applied": applied,
            # Polled every second, so the UI can refresh the slider ceiling the moment
            # the charger is plugged or unplugged.
            "on_ac": ac,
            "ownership": self._tdp_ownership_state(observation),
            "auto": dict(self._auto_status),
        }

    async def set_auto_tdp(
        self, enabled: bool, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        auto_tdp = (
            self._auto_tdp_supported()
            and self._tdp_profiles.auto_tdp(self._current_appid)
        )
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {"auto_tdp": auto_tdp, "ok": False}
        if not self._auto_tdp_supported():
            return {"auto_tdp": False}
        if not self._tdp_control_on():
            return {"auto_tdp": auto_tdp, "ok": False}
        if not self._game_power_write_allowed():
            if scope == "global":
                self._tdp_profiles.set_auto_tdp("global", bool(enabled))
                return {"auto_tdp": self._tdp_profiles.auto_tdp(None)}
            return {"auto_tdp": auto_tdp, "ok": False}
        self._note_tdp_choice(scope, appid)
        self._clear_eco()
        self._tdp_yielded = False
        before = self._tdp_profiles.auto_tdp(self._current_appid)
        self._tdp_profiles.set_auto_tdp(scope, bool(enabled), appid=appid)
        after = self._tdp_profiles.auto_tdp(self._current_appid)
        if before != after:
            self._reset_auto_session("enabled" if after else "disabled")
        if after and self._current_appid is not None:
            self._ensure_auto_session(
                read_on_ac(),
                observation=self._tdp_observation,
            )
            if self._ui_active:
                await self._apply_auto_ui_floor()
            else:
                await self._apply_auto_seed("auto-toggle")
        elif self._current_appid is None:
            await self._apply_tdp_now("auto-ui-floor" if after else "manual-auto-restore")
        else:
            await self._apply_tdp_now("manual-auto-restore" if before else "auto-toggle")
        return {"auto_tdp": self._tdp_profiles.auto_tdp(None if scope == "global" else appid)}

    async def set_auto_tdp_config(
        self,
        target_fps: int,
        initial_tdp: int,
        scope: str = "global",
        appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
        min_tdp=AUTO_RANGE_UNSET,
        max_tdp=AUTO_RANGE_UNSET,
    ) -> dict:
        self._init()
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {**await self._read_tdp_state(), "ok": False}
        if scope == "game" and not self._game_power_write_allowed():
            return {**await self._read_tdp_state(), "ok": False}
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return {**await self._read_tdp_state(), "ok": False}
        limits = self._auto_request_limits()
        previous = self._tdp_profiles.auto_config(
            None if resolved == "global" else appid
        )

        def endpoint(value, key):
            if value is AUTO_RANGE_UNSET:
                return previous[key]
            if value is None:
                return None
            try:
                return max(limits.min_w, min(int(value), limits.max_ac_w))
            except (TypeError, ValueError, OverflowError):
                return previous[key]

        minimum = endpoint(min_tdp, "min_tdp")
        maximum = endpoint(max_tdp, "max_tdp")
        if minimum is not None and maximum is not None and minimum > maximum:
            return self._tdp_state(await self._read_tdp_observation())
        try:
            requested_initial = int(initial_tdp)
        except (TypeError, ValueError, OverflowError):
            requested_initial = self._tdp_profiles.auto_config(
                None if resolved == "global" else appid
            )["initial_tdp"]
        initial = max(limits.min_w, min(requested_initial, limits.max_ac_w))
        try:
            requested_target = int(target_fps)
        except (TypeError, ValueError, OverflowError):
            requested_target = self._auto_config(
                None if resolved == "global" else appid
            )["target_fps"]
        maximum_fps = self._auto_target_max_fps()
        target = (
            min(requested_target, maximum_fps)
            if maximum_fps is not None
            else requested_target
        )
        self._tdp_yielded = False
        self._tdp_profiles.set_auto_config(
            resolved,
            target,
            initial,
            appid=appid,
            min_tdp=minimum,
            max_tdp=maximum,
        )
        applies_to_current = (
            resolved == "global"
            and (
                self._current_appid is None
                or self._tdp_profiles.is_following_global(self._current_appid)
            )
        ) or (
            resolved == "game"
            and appid is not None
            and str(appid) == self._current_appid
        )
        if applies_to_current and self._game_power_write_allowed():
            self._reset_auto_session("config_changed")
            if (
                self._current_appid is not None
                and self._tdp_profiles.auto_tdp(self._current_appid)
                and self._auto_tdp_supported()
            ):
                self._ensure_auto_session(
                    read_on_ac(),
                    observation=self._tdp_observation,
                )
                if self._ui_active:
                    await self._apply_auto_ui_floor()
                else:
                    await self._apply_auto_seed("auto-config")
            elif self._current_appid is None and self._auto_control_active():
                await self._apply_tdp_now("auto-ui-floor")
        return self._tdp_state(await self._read_tdp_observation())

    def _auto_responsive_hold_active(self, reason, reading=None):
        if reason == "ui_active":
            return self._ui_active
        if reason == "no_game_focus":
            current = reading if reading is not None else self._gamescope_stats.read()
            return bool(
                self._auto_focus_hold_active
                and current.get("reason") == reason
                and current.get("focus") in (None, "steam")
            )
        return False

    def _set_auto_focus_hold(self, active):
        active = bool(active)
        if active == self._auto_focus_hold_active:
            return
        self._auto_focus_hold_active = active
        if not active:
            self._auto_ui_hold_watts = None
        self._advance_tdp_generation()

    async def _apply_auto_responsive_floor(self, reason, reading=None):
        if (
            not self._auto_responsive_hold_active(reason, reading)
            or not self._auto_runtime_active()
        ):
            return
        if reason == "ui_active":
            self._hold_auto_session(reason, reading)
        controller = self._auto_controller
        context = self._auto_context
        appid = self._current_appid
        generation = self._tdp_generation
        self._auto_applied = False
        observation = await self._read_tdp_observation()
        if (
            not self._auto_responsive_hold_active(reason)
            or generation != self._tdp_generation
            or not self._auto_context_is_current(controller, context, appid)
            or not self._auto_runtime_active()
        ):
            return
        observed = self._auto_observed_primary_watts(observation)
        floor = self._auto_responsive_floor(appid, read_on_ac(), observation)
        _minimum, maximum = self._auto_effective_range(appid, read_on_ac(), observation)
        if observed is None:
            self._auto_ui_hold_watts = None
            if reason == "ui_active":
                self._hold_auto_session(reason, reading)
            else:
                self._record_auto_status(controller.snapshot(), reading or {})
            return
        current = max(
            int(controller.setpoint),
            int(observed) if observed is not None else int(controller.setpoint),
        )
        hold_watts = max(floor, min(current, maximum))
        confirmed = self._auto_observation_confirmed(observation, hold_watts)
        self._auto_ui_hold_watts = hold_watts if confirmed else None
        if not confirmed:
            apply_reason = (
                "auto-focus-floor"
                if reason == "no_game_focus"
                else "auto-ui-floor"
            )
            result = await self._apply_tdp_now(
                apply_reason,
                auto_guard=(controller, context, appid),
                auto_watts=hold_watts,
            )
            if (
                not self._auto_responsive_hold_active(reason)
                or not self._auto_context_is_current(controller, context, appid)
                or not self._auto_runtime_active()
            ):
                if reason == "no_game_focus":
                    self._set_auto_focus_hold(False)
                return
            confirmed = bool(
                result.ok
                and self._auto_observation_confirmed(
                    self._tdp_observation,
                    hold_watts,
                )
            )
            if confirmed:
                self._auto_ui_hold_watts = hold_watts
                self._clear_auto_apply_failure()
            else:
                self._auto_ui_hold_watts = None
                self._schedule_auto_apply_retry()
        elif confirmed:
            self._clear_auto_apply_failure()
        if reason == "ui_active":
            self._hold_auto_session(reason, reading)
        else:
            self._record_auto_status(controller.snapshot(), reading or {})

    async def _apply_auto_ui_floor(self):
        await self._apply_auto_responsive_floor("ui_active")

    async def set_ui_active(self, enabled: bool) -> bool:
        self._init()
        active = bool(enabled)
        changed = active != self._ui_active
        activated = active and not self._ui_active
        if activated:
            signal = self._gamescope_stats.diagnostics()
            pre_ui = dict(self._auto_status)
            pre_ui["at"] = round(_monotonic(), 3)
            for target, source in (
                ("fps", "fps"),
                ("signal_age_s", "sample_age_s"),
                ("focus", "focus"),
                ("pending_min_fps", "pending_min_fps"),
            ):
                value = signal.get(source)
                if value is not None:
                    pre_ui[target] = value
            self._auto_last_pre_ui = pre_ui
        if changed:
            self._gamescope_stats.clear()
        self._ui_active = active
        if activated and self._auto_controller is not None:
            self._advance_tdp_generation()
            await self._apply_auto_ui_floor()
        elif activated:
            self._auto_ui_hold_watts = None
        elif not active and not self._auto_focus_hold_active:
            self._auto_ui_hold_watts = None
            if self._auto_status.get("held_watts") is not None:
                self._auto_status = {**self._auto_status, "held_watts": None}
        if (
            changed
            and self._tdp_menu_rail_floors()
            and not self._auto_runtime_active()
        ):
            self._schedule_tdp_apply("menu-floor")
        return self._ui_active

    # ---- TDP helpers + RPCs -------------------------------------------------
    def _profile_storage_limits(self, extra=True):
        """Authorised durable range, or None while a dynamic ceiling is unreadable."""
        def extended(limits):
            return with_extra(limits, self._device) if extra else limits

        if self._device.key == "gpd_win_mini_2025":
            return extended(TdpLimits.from_profile(self._device))
        if self._device.key in _STEAM_DECK_PROFILES:
            overclock = self._steamdeck_overclock_state()
            if overclock["status"] in {"unavailable", "unsupported"}:
                return None
            return self._limits(overclock, extra=extra)
        if self._device.key != "rog_flow_z13":
            return self._limits(extra=extra)
        limits = TdpLimits.from_profile(self._device)
        cooler_max = self._device.cooler_max
        if cooler_max and self._settings.get("cooler_boost", False):
            limits = limits.with_cooler(cooler_max)
        return extended(limits)

    def _sanitize_tdp_profiles(self, min_w: int, max_w: int) -> None:
        try:
            changed = self._tdp_profiles.sanitize(min_w, max_w)
        except OSError:
            self._tdp_profile_sanitize_pending = True
            pending = getattr(self, "_tdp_profile_sanitize_max", None)
            self._tdp_profile_sanitize_max = max_w if pending is None else min(pending, max_w)
            self._tdp_storage_migration_retry_at = max(
                self._tdp_storage_migration_retry_at,
                _monotonic() + _TDP_STORAGE_MIGRATION_RETRY_S,
            )
            decky.logger.warning(
                "Stored TDP profile correction deferred after write failure"
            )
            return
        self._tdp_profile_sanitize_pending = False
        self._tdp_profile_sanitize_max = None
        if changed:
            decky.logger.info("Corrected out-of-range stored TDP profiles")

    def _retry_tdp_storage_migrations(self) -> None:
        if not self._tdp_profile_sanitize_pending:
            self._tdp_storage_migration_retry_at = 0.0
            return
        if _monotonic() < self._tdp_storage_migration_retry_at:
            return
        limits = self._profile_storage_limits()
        if limits is None:
            self._tdp_storage_migration_retry_at = (
                _monotonic() + _TDP_STORAGE_MIGRATION_RETRY_S
            )
            return
        pending_max = getattr(self, "_tdp_profile_sanitize_max", None)
        self._sanitize_tdp_profiles(
            self._tdp_request_min(),
            limits.max_ac_w if pending_max is None else min(pending_max, limits.max_ac_w),
        )
        if not self._tdp_profile_sanitize_pending:
            self._tdp_storage_migration_retry_at = 0.0

    def _safe_limits(self, overclock=None):
        return self._limits(overclock, extra=False)

    def _limits(self, overclock=None, *, extra=True):
        """Manual TDP limits after opt-ins, a detected Deck SlowPPT ceiling and, on the
        charger, the extra range the firmware may refuse."""
        # Chokepoint for the battery-unlock preference. Ignore it where the firmware
        # enforces the battery cap (Ally/Ally X) — the write would be refused, so the
        # reported ceiling must not claim the extra either.
        unlock = (bool(self._settings.get("unlock_battery_max", False))
                  and not self._device.charger_only_extra)
        lim = self._tdp_backend.get_limits().unlocked(unlock)
        cooler_max = self._device.cooler_max
        if cooler_max and self._settings.get("cooler_boost", False):
            lim = (lim.with_ac_max(cooler_max) if getattr(self._device, "cooler_charger_only", False)
                   else lim.with_cooler(cooler_max))
        experimental_max = self._device.experimental_tdp_max_ac
        if experimental_max and self._settings.get("experimental_tdp_unlock") is True:
            lim = lim.with_ac_max(experimental_max)
        overclock = overclock or self._steamdeck_overclock_state()
        configured_max = overclock["max_w"]
        if configured_max is not None:
            ceiling = max(lim.max_ac_w, configured_max)
            lim = TdpLimits(
                lim.min_w,
                lim.default_w,
                ceiling,
                ceiling,
            )
        if extra and not self._desktop_mode_on():
            lim = with_extra(
                lim,
                self._device,
                getattr(self._tdp_backend, "manual_write_max_ac", None) or 0,
            )
        return lim

    def _automatic_limits(self, limits=None):
        """Limits for automatic control and presets, excluding unsafe opt-ins."""
        limits = self._safe_limits() if limits is None else limits
        manual_cooler = bool(
            getattr(self._device, "cooler_charger_only", False)
            and self._device.cooler_max
            and self._settings.get("cooler_boost", False)
        )
        if not manual_cooler and not (
            self._device.experimental_tdp_max_ac
            and self._settings.get("experimental_tdp_unlock") is True
        ):
            return limits
        max_ac = max(limits.max_w, min(limits.max_ac_w, self._device.tdp_max_charger))
        return TdpLimits(
            limits.min_w,
            limits.default_w,
            limits.max_w,
            max_ac,
        )

    def _auto_request_limits(self):
        return self._automatic_limits(self._profile_storage_limits(extra=False))

    def _auto_effective_range(self, appid, on_ac, observation=None):
        limits = self._auto_power_limits(observation)
        active = self._active_max(limits, on_ac)
        config = self._auto_config(appid)
        minimum = config["min_tdp"]
        maximum = config["max_tdp"]
        return (
            max(limits.min_w, min(minimum, active)) if minimum is not None else limits.min_w,
            max(limits.min_w, min(maximum, active)) if maximum is not None else active,
        )

    def _auto_responsive_floor(self, appid, on_ac, observation=None):
        minimum, maximum = self._auto_effective_range(appid, on_ac, observation)
        return max(minimum, min(self._auto_request_limits().default_w, maximum))

    def _auto_power_limits(self, observation=None):
        limits = self._automatic_limits()
        primary_rail = getattr(self._tdp_backend, "primary_rail", "pl1")
        get_level_limits = getattr(self._tdp_backend, "auto_level_limits", None)
        level_limits = (
            get_level_limits()
            if callable(get_level_limits)
            else self._tdp_backend.level_limits()
        )
        rail = level_limits.get(primary_rail, {})
        minimum = max(limits.min_w, int(rail.get("min", limits.min_w)))
        rail_max = int(rail.get("max", limits.max_ac_w))
        if observation is not None:
            live = observation.surfaces.get(
                self._tdp_backend.name,
                {},
            ).get(primary_rail)
            if live is not None and live.min_w is not None:
                minimum = max(minimum, int(live.min_w))
            if live is not None and live.max_w is not None:
                rail_max = min(rail_max, int(live.max_w))
        rail_max = max(minimum, rail_max)
        maximum = max(minimum, min(limits.max_w, rail_max))
        maximum_ac = max(maximum, min(limits.max_ac_w, rail_max))
        default = max(minimum, min(limits.default_w, maximum_ac))
        return TdpLimits(minimum, default, maximum, maximum_ac)

    def _effective_levels(self, appid=None, on_ac=None, limits=None):
        """Clamped {pl1,pl2,pl3} for a scope at the active (on_ac) ceiling, plus the
        ceiling. Single source for every loop/RPC that needs the applied setpoint."""
        limits = limits or self._limits()
        ac = read_on_ac() if on_ac is None else on_ac
        active = self._active_max(limits, ac)
        effective = self._tdp_profiles.effective(appid)
        ll = self._cap_level_limits(
            self._tdp_backend.level_limits(),
            active,
            self._manual_boost(effective, appid),
            safe_max=self._safe_active_max(ac),
            pl1=effective["pl1"],
        )
        levels = self._clamp_levels(effective, limits, active, ll)
        if self._settings.get("eco_enabled"):
            # Download mode: force every rail to the device minimum, overriding any
            # profile/scope (this is the single chokepoint every RPC + reapply reads).
            # Clamp through the rail floors so the reported levels equal what the
            # firmware actually accepts (a rail's own min may be > min_w).
            m = limits.min_w
            levels = self._clamp_levels({"pl1": m, "pl2": m, "pl3": m}, limits, active, ll)
        return levels, active, ac

    def _manual_boost(self, effective: dict, appid=None) -> bool:
        return effective.get("mode") == "custom" and not (
            self._tdp_profiles.auto_tdp(appid) and self._auto_tdp_supported()
        )

    def _safe_active_max(self, ac: bool) -> int | None:
        """None when the device has no manual extra range."""
        if extra_tdp_max_ac(self._device) is None or self._desktop_mode_on():
            return None
        return self._active_max(self._safe_limits(), ac)

    def _cap_level_limits(
        self,
        ll: dict,
        active_max: int,
        manual_boost: bool = False,
        safe_max: int | None = None,
        pl1: int | None = None,
    ) -> dict:
        out = {}
        cap_boost = bool(
            getattr(self._tdp_backend, "cap_boost_to_active", False)
        ) and not (
            manual_boost
            and getattr(self._tdp_backend, "manual_boost_to_driver_max", False)
        )
        boost_cap = active_max if safe_max is None else min(active_max, safe_max)
        for key, b in ll.items():
            if key == "pl1" or cap_boost:
                hi = min(b["max"], active_max if key == "pl1" else boost_cap)
                out[key] = {"min": min(b["min"], hi), "max": hi}
            else:
                out[key] = {"min": b["min"], "max": b["max"]}
        # A manual request in the extra range lifts every rail up to it, and only to it.
        if safe_max is not None and pl1 is not None and int(pl1) > safe_max:
            reach = min(int(pl1), active_max)
            for bound in out.values():
                bound["max"] = max(bound["max"], reach)
        return out

    @staticmethod
    def _with_live_boost_minimums(bounds: dict, readings: dict) -> dict:
        """Bounds to show: the firmware can publish a boost minimum above the profile's."""
        out = {rail: dict(bound) for rail, bound in bounds.items()}
        for rail in ("pl2", "pl3"):
            live = getattr(readings.get(rail), "min_w", None)
            if rail in out and live is not None:
                out[rail]["min"] = min(out[rail]["max"], max(out[rail]["min"], live))
        return out

    def _clamp_levels(self, eff: dict, lim, active_max: int, ll: dict) -> dict:
        def clamp(value, key):
            b = ll.get(key)
            lo = b["min"] if b else lim.min_w
            hi = b["max"] if b else active_max
            return max(lo, min(int(value), hi))

        return {"pl1": clamp(eff["pl1"], "pl1"),
                "pl2": clamp(eff["pl2"], "pl2"),
                "pl3": clamp(eff["pl3"], "pl3")}

    def _active_max(self, limits, ac: bool) -> int:
        return limits.max_ac_w if ac else limits.max_w

    def _tdp_request_min(self) -> int:
        backend = getattr(self, "_tdp_backend", None)
        if getattr(backend, "unit", None) == "level":
            return int(backend.get_limits().min_w)
        return TDP_REQUEST_MIN_W

    def _clamp_tdp_request(self, watts, active_max: int) -> int:
        return max(
            self._tdp_request_min(),
            min(int(watts), int(active_max)),
        )

    def _clamp_requested_levels(
        self,
        effective: dict,
        active_max: int,
        level_limits: dict,
    ) -> dict:
        def clamp(rail):
            ceiling = level_limits.get(rail, {}).get("max", active_max)
            return max(self._tdp_request_min(), min(int(effective[rail]), int(ceiling)))

        return {rail: clamp(rail) for rail in ("pl1", "pl2", "pl3")}

    # ---- Learned TDP band ---------------------------------------------------
    def _tdp_learned_info(self, appid=None) -> dict:
        """Display-facing learned-band info for a game (honest reasons).

        reason ∈ {disabled, no_game, no_data, too_few, one_level, ok}. The band
        fields are None unless ``enough``. ``minutes`` = total in-game dwell learned.
        """
        def unavail(reason):
            return {"floor": None, "ceil": None, "seed": None,
                    "observed_lo": None, "observed_hi": None,
                    "enough": False, "reason": reason, "minutes": 0,
                    "target_minutes": tdp_suggest.MIN_MINUTES}

        if not self._learning_active():
            return unavail("disabled")
        key = str(appid) if appid is not None else self._current_appid
        if key is None:
            return unavail("no_game")
        try:
            by_pl1 = self._telemetry.aggregate(key)["by_pl1"]
            band = tdp_suggest.learned_band(by_pl1)
            minutes = round(sum(r["seconds"] for r in by_pl1.values()) / 60) if by_pl1 else 0
            safe = self._auto_request_limits()
            for field in ("floor", "ceil", "seed"):
                if band.get(field) is not None:
                    band[field] = max(safe.min_w, min(int(band[field]), safe.max_ac_w))
            return {**band, "minutes": minutes, "target_minutes": tdp_suggest.MIN_MINUTES}
        except Exception:  # noqa: BLE001
            return unavail("error")

    def _auto_scope(self) -> str:
        """The TDP profile scope the auto machinery writes to. Only the game scope when
        the running game has its OWN profile; a game that follows global is tuned via the
        global profile it inherits, so the loop never silently detaches it (which would
        flip follow_global off and mint a per-game profile with no user action)."""
        appid = self._current_appid
        if appid is not None and not self._tdp_profiles.is_following_global(appid):
            return "game"
        return "global"

    # ---- off-loop dispatch --------------------------------------------------
    # Any subprocess/HTTP-backed apply (gamescopectl, systemctl, ryzenadj, …) MUST
    # run through one of these so a wedged tool can't stall the event loop that
    # drives the auto-TDP loop + every QAM RPC. The single-worker executor (created
    # in _main) serialises applies → no race on shared state (e.g. the color LUT
    # file). No executor / no loop (unit tests) → run inline (behaviour preserved).
    def _ensure_apply_executor(self):
        executor = getattr(self, "_apply_executor", None)
        if executor is None:
            if getattr(self, "_shutting_down", False):
                raise RuntimeError("plugin_shutting_down")
            executor = ThreadPoolExecutor(max_workers=1)
            self._apply_executor = executor
        return executor

    def _ensure_controller_action_executor(self):
        executor = getattr(self, "_controller_action_executor", None)
        if executor is None:
            if getattr(self, "_shutting_down", False):
                raise RuntimeError("plugin_shutting_down")
            executor = ThreadPoolExecutor(max_workers=1)
            self._controller_action_executor = executor
        return executor

    def _submit_offloaded(self, executor, fn):
        future = executor.submit(fn)
        tracked = getattr(self, "_offload_futures", None)
        if tracked is not None:
            tracked.add(future)
            future.add_done_callback(tracked.discard)
        return future

    def _offload(self, fn, done=None):
        """Fire-and-forget a blocking apply off the event loop. Guards fn on both
        paths so a raise can't kill the caller nor leak an unretrieved-future log.

        `done` (optional) runs ON the event loop AFTER fn finishes — use it to start
        work that depends on state fn just set (e.g. a re-assert loop that needs the
        apply to have taken fan ownership first), race-free. It must be safe to run
        on the loop; it is guarded like fn."""
        if getattr(self, "_shutting_down", False):
            return

        def guarded():
            if getattr(self, "_shutting_down", False):
                return
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass

        def run_done(*_):
            if getattr(self, "_shutting_down", False):
                return
            try:
                done()
            except Exception:  # noqa: BLE001
                pass

        ex = getattr(self, "_apply_executor", None)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is None:
            guarded()
            if done is not None:
                run_done()
        else:
            ex = self._ensure_apply_executor()
            fut = asyncio.wrap_future(
                self._submit_offloaded(ex, guarded), loop=loop
            )
            if done is not None:
                fut.add_done_callback(run_done)

    async def _offload_call(self, fn):
        """Run a blocking call off the event loop and return its result (awaited).
        Falls back to a default worker thread when the serial executor isn't up yet
        (before _main / after shutdown) so blocking work — systemctl, EC writes — never
        lands on the loop."""
        if getattr(self, "_shutting_down", False):
            raise RuntimeError("plugin_shutting_down")
        ex = getattr(self, "_apply_executor", None)
        if ex is None:
            ex = self._ensure_apply_executor()
        loop = asyncio.get_running_loop()

        def guarded_call():
            if getattr(self, "_shutting_down", False):
                raise RuntimeError("plugin_shutting_down")
            return fn()

        return await asyncio.wrap_future(
            self._submit_offloaded(ex, guarded_call), loop=loop
        )

    async def _offload_controller_action_call(self, fn):
        if getattr(self, "_shutting_down", False):
            raise RuntimeError("plugin_shutting_down")
        executor = self._ensure_controller_action_executor()
        loop = asyncio.get_running_loop()

        def guarded_call():
            if getattr(self, "_shutting_down", False):
                raise RuntimeError("plugin_shutting_down")
            return fn()

        return await asyncio.wrap_future(
            self._submit_offloaded(executor, guarded_call),
            loop=loop,
        )

    async def _offload_channel_call(self, fn):
        """Waiting for the release list or Connect must not hold the worker every other theme call shares."""
        return await self._offload_theme_call(fn, executor="_theme_channel_executor")

    async def _offload_theme_call(self, fn, *, allow_stopping: bool = False, executor: str = "_theme_executor"):
        if not allow_stopping and not getattr(self, "_theme_accepting_work", True):
            raise theme_packages.ThemePackageError(
                "lifecycle_stopping",
                "Theme service is stopping",
            )
        ex = getattr(self, executor, None)
        if ex is None:
            return await asyncio.to_thread(fn)
        return await asyncio.get_running_loop().run_in_executor(ex, fn)

    def _begin_theme_shutdown(self) -> None:
        self._theme_accepting_work = False
        service = getattr(self, "_theme_remote_service", None)
        if service is not None:
            service.close()

    async def _drain_offloaded(self):
        """Wait for the queued off-loop applies to finish (a no-op runs after them on
        the single-worker executor). Use before reading back hardware state that a
        fire-and-forget apply just changed, so the readback isn't stale."""
        ex = getattr(self, "_apply_executor", None)
        if ex is None:
            return
        loop = asyncio.get_running_loop()
        await asyncio.wrap_future(
            self._submit_offloaded(ex, lambda: None), loop=loop
        )

    def _cancel_queued_offloads(self) -> None:
        for future in tuple(getattr(self, "_offload_futures", ())):
            if not future.running():
                future.cancel()

    def _drain_offloaded_sync(self, timeout_s=None) -> bool:
        ex = getattr(self, "_apply_executor", None)
        if ex is None:
            return True
        try:
            ex.submit(lambda: None).result(timeout=timeout_s)
            return True
        except FutureTimeoutError:
            return False
        except Exception:  # noqa: BLE001
            return False

    def _firmware_choices(self) -> list:
        """Firmware performance modes the device exposes, or [] when it has none."""
        return self._tdp_backend.profile_choices() if self._device.firmware_modes else []

    def _firmware_mode(self) -> str:
        """Selected firmware performance mode on a device that exposes them
        ('low-power'/'balanced'/'performance'), else 'custom' (our TDP owns the rails)."""
        if not self._device.firmware_modes:
            return _CUSTOM_MODE
        return self._settings.get("firmware_mode") or _CUSTOM_MODE

    def _exit_firmware_mode(self) -> None:
        """A manual TDP action (slider / boost offsets) returns control to our TDP."""
        if self._firmware_mode() != _CUSTOM_MODE:
            self._settings["firmware_mode"] = _CUSTOM_MODE
            self._save()

    def _seed_tdp_from_hardware(self) -> None:
        try:
            if self._tdp_supported() and self._firmware_mode() == _CUSTOM_MODE:
                self._mirror_machine_power(self._observe_tdp_sync())
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("TDP seed skipped: %s", type(error).__name__)

    def _mirror_machine_power(self, observation) -> None:
        store = self._tdp_profiles
        if (
            not store.seed_pending
            or store.owes(self._kept_source())
            or self._desktop_mode_on()
            or self._settings.get("eco_enabled")
            or self._low_battery_sidecar_active()
            or time.monotonic() < self._steam_release_until
            or not self._machine_power_trusted()
        ):
            return
        rails = self._machine_power_rails(observation)
        if rails is None:
            return
        store.see(self._kept_source(), rails)
        if store.mirror_machine_power(*self._within_limits(rails)):
            decky.logger.info(
                "TDP machine power %s",
                json.dumps({"backend": self._tdp_backend.name, "power": rails}, sort_keys=True, separators=(",", ":")),
            )

    def _machine_power_trusted(self) -> bool:
        # The firmware caps power on low battery and may keep that cap after the
        # battery recovers; neither is the machine's own power.
        battery = self._battery.read() or {}
        if battery.get("present") is False:
            return True
        percent = battery.get("percent")
        latched = self._settings.get("low_battery_hold_latched_boot")
        return not (
            (isinstance(percent, (int, float)) and percent <= LOW_BATTERY_PERCENT)
            or (latched and latched == _current_boot_id())
        )

    def _borrow_machine_power(self) -> bool:
        """Remember, before Panel's first write, the power the machine gets back afterwards.
        False: it could not be read whole, and writing now would lose the rest."""
        self._note_power_left_behind()
        store, boot, source = self._tdp_profiles, _current_boot_id(), self._kept_source()
        loan = store.loan(source) or {}
        owed, doubted = store.owes(source), loan.get("doubted_boot")
        if owed and not loan.get("own") and not doubted and self._panel_shown != source:
            untouched = self._untouched_rails(source, self._look_at_power()[2])
            if self._power_unread:
                return False
            if untouched:
                store.lend(source, needed=True, own=untouched)
        if owed and not (doubted and boot and doubted != boot):
            _source, reading, rails = self._look_at_power() if loan.get("giving") else (source, None, None)
            if not self._chosen_since_return_began(source, reading, rails):
                store.lend(source, needed=True, giving=None, panel=None)
                self._panel_left = self._panel_left or (source, None)
                return self._kept_source() == source
            owed = False
        mode = self._tdp_backend.read_profile() or self._tdp_backend.read_profile()  # one read can fail
        trusted, seen = self._machine_power_trusted(), store.seen(source)
        rails, reading, sure = seen, None, seen is not None
        if not self._low_battery_sidecar_active() and (trusted or not seen):
            _source, reading, rails = self._look_at_power()
            if self._power_unread or self._kept_source() != source:
                return False
            sure = trusted and rails is not None
        others = [other for name, other in store.loans.items() if name != source and store.owes(name)]
        if reading and any(other.get("panel") is None for other in others) and not self._untouched_rails(source, rails):
            rails, sure = seen, True  # Panel's watts are in what it shows: an earlier look knows better
        returned = loan if loan.get("back_at") and time.monotonic() < self._steam_release_until and (
            list(rails or ()) in (list(loan["own"]), loan.get("in_custom")) or self._steam_lifted_power(self._steam_release_max) is not False
        ) else None
        if returned:
            rails, sure = returned["own"], True  # what the chip shows now is SteamOS lifting its limit
        if rails is None and not self._tdp_backend.machine_power_known():
            rails = (self._limits().default_w,) * 3  # what the backend puts back over a placeholder
        if store.seed_pending:
            if rails:
                store.mirror_machine_power(*self._within_limits(rails))
        elif rails and (owed or not store.power_tracked) and (
            (self._tdp_backend.factory_power() is not None and (owed or not self._found_without_control)) or self._panel_would_leave(rails)
        ):
            rails = None  # Panel's own watts, written again at boot by whoever showed them
        profile = next((other["mode"] for other in (*others, returned) if other and other.get("mode")), None)
        store.lend(
            source, needed=True, own=list(rails) if rails else None, mode=profile or mode,
            doubted_boot=None if sure and rails and store.power_tracked else boot,
            panel=None, giving=None, back_at=None, panel_mode=None, in_custom=(returned or {}).get("in_custom"),
        )
        self._panel_left, self._panel_shown = (source, None), None
        return self._kept_source() == source

    def _remember_machine_power(self) -> bool:
        try:
            return self._borrow_machine_power()
        except OSError as error:
            decky.logger.error("TDP machine power not saved: %s", type(error).__name__)
            return False

    def _drop_steamdeck_ppt(self) -> None:
        if self._settings.get("steamdeck_ppt_previous") is not None:
            self._settings["steamdeck_ppt_previous"] = None
            self._save_or_retry()

    def _machine_power_rails(self, observation) -> tuple[int, int, int] | None:
        backend = self._tdp_backend
        if getattr(backend, "unit", "W") != "W":
            top = self._limits().max_w  # levels are ceilings: untouched means uncapped
            return top, top, top
        if not getattr(backend, "readback", True) or not backend.machine_power_known():
            return None
        rails = observation.surfaces.get(backend.name, {})
        # Some kernels leave the boost limits in the older interface.
        elsewhere = {rail: reading for surface in observation.surfaces.values() for rail, reading in surface.items()}
        rails = {**{rail: elsewhere[rail] for rail in backend.level_limits() if rail in elsewhere}, **rails}

        def applied(rail):
            reading = rails.get(rail)
            value = reading.applied_w if reading is not None else backend.told_rails.get(rail)
            return value if isinstance(value, int) and value > 0 else None

        # A backend leaves out or empties a limit it fails to read. Zero is a reading: not set yet.
        told = {rail for rail, reading in rails.items() if reading.applied_w is not None}
        missing = {*rails, *backend.level_limits()} - told
        self._power_unread = bool(
            backend.tells_power and not backend.withholds_reading
            and (missing or backend.partial_read or not (told or observation.readable))
        )
        sustained = applied("pl1") or applied(getattr(backend, "primary_rail", "pl1"))
        if sustained is None or self._power_unread:
            return None
        pl2 = applied("pl2") or sustained
        return sustained, pl2, applied("pl3") or pl2

    def _panel_would_leave(self, rails) -> bool:
        """Whether these are the watts an earlier version of Panel writes for the global profile."""
        levels = self._effective_levels(None)[0]
        chosen = self._tdp_profiles.effective(None)["pl1"]
        return rails[0] == chosen and all(watts in (levels[rail], chosen) for rail, watts in zip(("pl2", "pl3"), rails[1:]))

    def _within_limits(self, rails) -> tuple[int, int, int]:
        """The machine's own power as a profile of Panel's can hold it."""
        limits = self._limits()
        rail_limits = self._tdp_backend.level_limits() or {}

        def within_rail(rail, value):
            ceiling = (rail_limits.get(rail) or {}).get("max")
            return min(value, ceiling) if isinstance(ceiling, int) else value

        return (
            max(limits.min_w, min(rails[0], self._active_max(limits, read_on_ac()))),
            within_rail("pl2", rails[1]),
            within_rail("pl3", rails[2]),
        )

    def _panel_picks_power(self, appid) -> bool:
        return bool(
            self._settings.get("eco_enabled")
            or self._firmware_mode() != _CUSTOM_MODE
            or (self._module_enabled("autoTdp") and self._auto_tdp_supported() and self._tdp_profiles.auto_tdp(appid))
        )

    def _tdp_mirrors_machine(self, appid=_RPC_CONTEXT_UNSET) -> bool:
        appid = self._current_appid if appid is _RPC_CONTEXT_UNSET else appid
        return self._tdp_profiles.mirrors_machine(appid) and not self._panel_picks_power(appid)

    def _tdp_idle_reason(self, on_ac=None) -> str | None:
        if self._low_battery_sidecar_active() or self._tdp_rewrite_after_hold_release:
            return None  # a cap Panel set is still in the chip: the regular path lifts it
        if self._tdp_yielded:
            self._tdp_yielded = bool(self._read_tdp_rivals())
        if self._tdp_yielded:
            # Two managers rewriting each other plays worse than either value alone.
            return "yielded_to_plugin"
        if (
            self._tdp_mirrors_machine()
            and (
                not self._tdp_profiles.owes(self._kept_source())
                or self._tdp_profiles.loan(self._kept_source()).get("panel")
            )
            and not self._low_battery_hold_decision(on_ac).active
        ):
            return "awaiting_first_choice"
        return None

    def _settle_machine_power(self, applied, on_ac) -> None:
        if (
            not applied
            or not self._tdp_profiles.owes(self._kept_source())
            or time.monotonic() < max(self._steam_release_until, self._power_back_retry_at)
            or not self._tdp_mirrors_machine()
            or self._low_battery_sidecar_active()
            or self._low_battery_hold_decision(on_ac).active
        ):
            return
        if self._begin_return() and not (self._release_tdp_hardware() is True and self._give_power_back()):
            self._power_back_retry_at = time.monotonic() + _POWER_BACK_RETRY_S

    def _monitor_only_power_fans(self) -> bool:
        return getattr(getattr(self, "_device", None), "monitor_only_power_fans", False) is True

    def _capped_ryzenadj_max(self) -> int | None:
        return getattr(getattr(self, "_device", None), "capped_ryzenadj_max_w", None)

    def _reject_over_capped_tdp(self, watts: int) -> dict | None:
        ceiling = self._capped_ryzenadj_max()
        if ceiling is None:
            return None
        if type(watts) is not int:
            detail = "tdp-watts-must-be-an-integer"
        elif watts > ceiling:
            detail = f"tdp-request-exceeds-{ceiling}w-ceiling"
        else:
            return None
        return {"requested_w": watts, "applied_w": None, "ok": False, "detail": detail}

    def _tdp_device_allows_control(self) -> bool:
        return not self._monitor_only_power_fans() or self._capped_ryzenadj_max() is not None

    def _tdp_control_on(self) -> bool:
        """Master switch: whether we're allowed to write the TDP rails at all."""
        return self._tdp_device_allows_control() and bool(self._settings.get("tdp_control_enabled", True))

    def _reset_power_values_on_unit_change(self) -> None:
        """Saved power values are watts on PC and performance levels on ARM; a value
        saved in one unit must never be replayed as the other."""
        unit = getattr(self._tdp_backend, "unit", "W")
        if not getattr(self._tdp_backend, "supported", False):
            return
        if self._settings.get("tdp_unit", "W") == unit:
            return
        try:
            self._tdp_profiles.reset()
            self._power_presets.reset()
            self._auto_learning.reset()
            self._settings["tdp_unit"] = unit
            self._store.save(self._settings)
            decky.logger.info("Power values reset for unit change to %s", unit)
        except Exception as exc:  # noqa: BLE001
            decky.logger.warning("Power value reset failed: %s", type(exc).__name__)

    def _power_uses_levels(self) -> bool:
        return getattr(getattr(self, "_tdp_backend", None), "unit", None) == "level"

    def _gpu_level_available(self) -> bool:
        return self._power_uses_levels() and bool(
            getattr(self._tdp_backend, "gpu_level_supported", False)
        )

    def _split_gpu_target(self, auto_level, limits, active, on_ac=False):
        """GPU level for the next write, or None to keep the GPU on the CPU level.

        Eco wants both at the floor, so it never splits. Under Auto the GPU keeps the
        distance the player set from the CPU level, inside the player's Auto range."""
        if not self._gpu_level_available() or self._settings.get("eco_enabled"):
            return None
        stored = self._tdp_profiles.gpu_level(self._current_appid)
        if stored is None:
            return None
        if auto_level is not None:
            cpu_level = self._tdp_profiles.effective(self._current_appid)["pl1"]
            low, high = self._auto_effective_range(
                self._current_appid, on_ac, self._tdp_observation,
            )
            return max(int(low), min(int(auto_level) + stored - int(cpu_level), int(high)))
        return max(int(limits.min_w), min(int(stored), int(active)))

    def _reported_gpu_level(self, appid):
        if not self._gpu_level_available():
            return None
        return self._tdp_profiles.gpu_level(appid)

    def _power_gpu_level(self):
        if getattr(self._tdp_backend, "split_gpu_level", None) is not None:
            applied = getattr(self._tdp_backend, "applied_split_gpu_level", None)
            return None if applied is None else int(applied)
        observation = getattr(self, "_tdp_observation", None)
        surface = observation.surfaces.get(self._tdp_backend.name) if observation else None
        reading = (surface or {}).get("pl1")
        return None if reading is None else reading.applied_w

    _GPU_SPLIT_REASSERT_S = 10.0

    def _gpu_split_reassert_due(self, now) -> bool:
        """A foreign write to the split GPU cap leaves the CPU level readable but the readback
        unknown, which reconcile would hold forever; reassert it, at most every 10 s."""
        drifted = getattr(self._tdp_backend, "split_gpu_drifted", None)
        if not callable(drifted):
            return False
        last = getattr(self, "_gpu_split_reassert_at", None)
        if last is not None and now - last < self._GPU_SPLIT_REASSERT_S:
            return False
        try:
            if not drifted():
                return False
        except Exception:  # noqa: BLE001
            return False
        self._gpu_split_reassert_at = now
        return True

    def _frequency_managed_by_power(self) -> bool:
        """On ARM the performance level owns the same cpufreq/devfreq ceilings that the
        CPU window and GPU clock controls write, so only one of them may drive them."""
        backend = getattr(self, "_tdp_backend", None)
        return bool(
            getattr(backend, "unit", None) == "level"
            and getattr(backend, "supported", False)
            and self._tdp_control_on()
            and self._module_enabled("power")
        )

    # ---- Module enable/disable ---------------------------------------------
    # autoTdp/fanControl cascade from their tab (all); learning needs a consumer (any).
    # MIRROR of REQUIRES in src/customize/moduleLogic.ts — keep the two in sync.
    _MODULE_REQUIRES = {
        "autoTdp": ("all", ("power",)),
        "fanControl": ("all", ("fans",)),
        "chargeLimit": ("all", ("system",)),
        "learning": ("any", ("power", "fans")),
    }
    _GENERIC_MODULES = (
        "system",
        "display",
        "fans",
        "mandos",
        "autoTdp",
        "fanControl",
        "chargeLimit",
    )
    # Modules backed by a pre-existing boolean setting instead of disabled_modules
    # (setting True = module enabled). Single source of truth per concept.
    _MODULE_SETTING = {"power": "tdp_control_enabled", "learning": "telemetry_enabled"}

    def _disabled_modules(self) -> list:
        v = self._settings.get("disabled_modules")
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []

    def _module_user_disabled(self, mid: str) -> bool:
        """Whether the user turned this module off (before cascade/dependency)."""
        setting = self._MODULE_SETTING.get(mid)
        if setting is not None:
            return not bool(self._settings.get(setting, True))
        return mid in self._disabled_modules()

    def _module_monitor_only(self, mid: str) -> bool:
        if mid in ("power", "autoTdp"):
            return not self._tdp_device_allows_control()
        return mid == "fanControl" and self._monitor_only_power_fans()

    def _module_enabled(self, mid: str) -> bool:
        """Effective state: user flag AND requirements (cascade = all, dependency = any)."""
        if self._module_monitor_only(mid):
            return False
        if self._module_user_disabled(mid):
            return False
        req = self._MODULE_REQUIRES.get(mid)
        if not req:
            return True
        mode, ids = req
        checks = [self._module_enabled(d) for d in ids]
        return any(checks) if mode == "any" else all(checks)

    def _learning_active(self) -> bool:
        """Learning runs only when enabled AND it has a consumer (Power or Fans)."""
        return self._module_enabled("learning")

    def _user_disabled_all(self) -> list:
        """The user-disabled set (for the UI), folding the native-setting modules in."""
        out = list(self._disabled_modules())
        for mid in self._MODULE_SETTING:
            if self._module_user_disabled(mid):
                out.append(mid)
        return out

    def _capture_tdp_command(
        self,
        reason,
        on_ac=None,
        bump=True,
        auto_watts=None,
    ):
        backend = self._tdp_backend
        self._tdp_profiles.readable()  # or the command would carry the model's default
        ac = read_on_ac() if on_ac is None else bool(on_ac)
        overclock = self._steamdeck_overclock_state()
        limits = self._limits(overclock)
        active = self._active_max(limits, ac)
        logical_requested = self._tdp_profiles.effective(self._current_appid)
        requested_auto_watts = None
        if auto_watts is not None and self._auto_runtime_active():
            requested_auto_watts = int(auto_watts)
        elif self._auto_runtime_active():
            requested_auto_watts = int(self._auto_setpoint)
        elif self._current_appid is None and self._auto_control_active():
            requested_auto_watts = self._auto_responsive_floor(
                None,
                ac,
                self._tdp_observation,
            )
        if requested_auto_watts is not None:
            logical_requested = {
                "pl1": requested_auto_watts,
                "pl2": requested_auto_watts,
                "pl3": requested_auto_watts,
                "mode": "estable",
            }
        auto_active = requested_auto_watts is not None
        gpu_level = self._split_gpu_target(requested_auto_watts, limits, active, ac)
        if self._settings.get("eco_enabled"):
            minimum = limits.min_w
            logical_requested = {
                "pl1": minimum,
                "pl2": minimum,
                "pl3": minimum,
                "mode": "estable",
            }
        select_levels = getattr(
            backend,
            "auto_physical_levels" if auto_active else "physical_levels",
            None,
        )
        if auto_active and not callable(select_levels):
            select_levels = getattr(backend, "physical_levels", None)
        if callable(select_levels):
            requested = select_levels(logical_requested)
        elif getattr(backend, "supports_levels", False):
            requested = {
                rail: int(logical_requested[rail])
                for rail in ("pl1", "pl2", "pl3")
            }
        else:
            requested = {"pl1": int(logical_requested["pl1"])}
        get_level_limits = getattr(
            backend,
            "auto_level_limits" if auto_active else "level_limits",
            None,
        )
        if auto_active and not callable(get_level_limits):
            get_level_limits = getattr(backend, "level_limits", None)
        safe = self._cap_level_limits(
            get_level_limits(),
            active,
            not auto_active and self._manual_boost(logical_requested, self._current_appid),
            safe_max=self._safe_active_max(ac),
            pl1=logical_requested["pl1"],
        )
        for rail in requested:
            safe.setdefault(
                rail,
                {"min": limits.min_w, "max": active},
            )
        if self._tdp_menu_context():
            for rail, floor in self._tdp_menu_rail_floors().items():
                bound = safe.get(rail)
                if bound is not None:
                    bound["min"] = min(bound["max"], max(bound["min"], floor))
        if bump:
            self._advance_tdp_generation()
        return _TdpCommand(
            generation=self._tdp_generation,
            backend=backend,
            reason=str(reason),
            logical_requested={
                rail: int(logical_requested[rail])
                for rail in ("pl1", "pl2", "pl3")
            },
            requested={
                rail: int(requested[rail])
                for rail in requested
            },
            safe_bounds=safe,
            primary_rail=getattr(backend, "primary_rail", "pl1"),
            on_ac=ac,
            auto_tdp=auto_active,
            ppt_probe_pending=self._steamdeck_ppt_probe_pending(overclock),
            gpu_level=gpu_level,
        )

    def _tdp_menu_rail_floors(self) -> dict:
        floors = getattr(self._tdp_backend, "menu_rail_floors", None)
        return dict(floors) if isinstance(floors, dict) else {}

    def _tdp_menu_context(self) -> bool:
        return self._current_appid is None or bool(self._ui_active)

    def _advance_tdp_generation(self):
        self._tdp_generation += 1
        self._tdp_reconcile_memory = ReconcileMemory(
            drift_times=self._tdp_reconcile_memory.drift_times,
        )

    def _observe_tdp_sync(self):
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        observe_hold = getattr(sidecar, "observe_hold", None)
        if self._low_battery_sidecar_active() and callable(observe_hold):
            return observe_hold()
        observe = getattr(self._tdp_backend, "observe", None)
        if callable(observe):
            return observe()
        applied = self._tdp_backend.read_applied()
        surfaces = {}
        if applied is not None:
            surfaces[self._tdp_backend.name] = {
                "pl1": RailReading(applied),
            }
        return TdpObservation(readable=True, surfaces=surfaces)

    def _tdp_observation_backend(self):
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        return sidecar if self._low_battery_sidecar_active() else self._tdp_backend

    def _remember_tdp_observation(self, observation):
        self._tdp_observation = observation
        self._tdp_observation_at = _monotonic()
        self._remember_primary_tdp_live_max(observation)
        return observation

    def _apply_tdp_targets(self, target, on_ac, auto_tdp, giving_back=None):
        if not self._game_power_write_allowed():
            return TdpResult(target.get("pl1", 0), None, False, "game-power-owner")
        if self._capped_ryzenadj_max() is not None:
            if not self._tdp_control_on() or not self._capped_tdp_owner_clear() or not self._tdp_write_authorized():
                return TdpResult(target.get("pl1", 0), None, False, "tdp-ownership-unconfirmed")
        if self._panel_left and not giving_back and self._panel_left[0] != self._kept_source():
            return TdpResult(target.get("pl1", 0), None, False, "power-source-changed")
        self._tdp_backend_used = True
        source = giving_back or self._kept_source()
        self._tdp_backend.read_power_source, self._tdp_backend.writing_to = _power_source, source
        apply_targets = getattr(
            self._tdp_backend,
            "give_back_targets" if giving_back else "apply_auto_targets" if auto_tdp else "apply_targets",
            None,
        )
        if auto_tdp and not callable(apply_targets):
            apply_targets = getattr(self._tdp_backend, "apply_targets", None)
        self._tdp_last_written = dict(target)
        self._tdp_backend.note_rails_in_custom = None if giving_back else (lambda rails: self._note_rails_in_custom(source, rails))

        def apply():
            if callable(apply_targets):
                return apply_targets(target, on_ac)
            primary_rail = getattr(self._tdp_backend, "primary_rail", "pl1")
            primary = target[primary_rail]
            return self._tdp_backend.set_levels(
                target.get("pl1", primary),
                target.get("pl2", primary),
                target.get("pl3", target.get("pl2", primary)),
                on_ac,
            )

        result = trace_tdp_operation(
            self._tdp_backend, "apply", apply,
            target=target, on_ac=on_ac, auto_tdp=auto_tdp,
            observation_before=self._tdp_observation.as_dict(),
        )
        if self._kept_source() != source:
            self._note_source_crossed(source)
        elif getattr(result, "ok", False):
            self._tdp_rewrite_after_hold_release = self._power_half_written = False
        return result

    @staticmethod
    def _probe_tdp_live_max(command):
        return bool(
            command.on_ac
            and not command.auto_tdp
            and getattr(command.backend, "probe_live_max_on_ac", False)
        )

    def _tdp_live_max_probe_failed_safely(self, result):
        detail = result.detail or ""
        return bool(
            not result.ok
            and getattr(result, "failure_kind", None)
            in ("target_not_applied", "live_max_rejected")
            and not getattr(self._tdp_backend, "safety_locked", False)
            and detail.startswith("write not confirmed")
            and ("; rollback confirmed" in detail or "; firmware holds rails" in detail)
        )

    def _apply_within_rejected_live_max(self, command, probe_live_max, result):
        if not (
            probe_live_max
            and getattr(result, "failure_kind", None) == "live_max_rejected"
            and self._tdp_live_max_probe_failed_safely(result)
        ):
            return
        bounded = build_targets(
            command.requested,
            command.safe_bounds,
            self._observe_tdp_sync(),
        )
        if (
            command.on_ac != read_on_ac()
            or self._tdp_shutdown
            or command.generation != self._tdp_generation
            or command.backend is not self._tdp_backend
            or not self._tdp_write_authorized()
            or self._auto_ui_blocks_tdp_write(command.reason)
        ):
            return
        return self._apply_tdp_targets(bounded.target, command.on_ac, command.auto_tdp)

    def _execute_tdp_command(self, command):
        writes = profile_writes.count()
        try:
            return self._run_tdp_command(command)
        finally:
            if profile_writes.count() != writes and not self._tdp_shutdown:
                try:
                    self._restore_lost_fan_curve()
                except Exception:
                    decky.logger.exception("Could not write the fan curve again after a profile change")

    def _run_tdp_command(self, command):
        if self._capped_ryzenadj_max() is not None and self._tdp_control_on():
            self._capped_tdp_owner_clear()
        logical_watts = command.logical_requested["pl1"]
        rejected = self._reject_over_capped_tdp(logical_watts)
        if rejected:
            self._tdp_status, self._tdp_reason = "rejected", rejected["detail"]
            self._tdp_targets = None
            return TdpResult(logical_watts, None, False, self._tdp_reason)
        if not self._game_power_write_allowed():
            return TdpResult(logical_watts, None, False, "game-power-owner")
        released = (
            self._steam_download_hold.release(_monotonic())
            if command.reason in _USER_TDP_REASONS
            else None
        )
        if released is not None:
            self._journal_steam_download_mode(released, self._tdp_observation, {})
        elif command.reason not in _USER_TDP_REASONS:
            self._hold_for_steam_download_mode(command, _monotonic())
        if self._tdp_shutdown:
            return TdpResult(
                logical_watts,
                None,
                False,
                "tdp-shutdown",
            )
        if command.generation != self._tdp_generation:
            return TdpResult(
                logical_watts,
                None,
                False,
                "stale-generation",
            )
        if self._auto_ui_blocks_tdp_write(command.reason):
            return TdpResult(
                logical_watts,
                None,
                False,
                "auto-ui-active",
            )
        if command.backend is not self._tdp_backend:
            return TdpResult(
                logical_watts,
                None,
                False,
                "stale-backend",
            )
        if self._low_battery_hold_recovery_pending:
            self._tdp_status = "rejected"
            self._tdp_reason = "low_battery_hold_recovery_pending"
            return TdpResult(
                logical_watts,
                None,
                False,
                "low-battery-hold-recovery-pending",
            )
        if self._tdp_low_battery_locked():
            observation = self._remember_tdp_observation(self._observe_tdp_sync())
            self._tdp_targets = build_targets(
                command.requested, command.safe_bounds, observation,
            )
            self._tdp_status, self._tdp_reason = "rejected", "low_battery"
            result = TdpResult(
                logical_watts,
                self._tdp_backend.read_applied(),
                False,
                "low-battery-firmware-limit",
            )
            self._record_tdp_transition(
                command.reason,
                action="blocked",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if not self._tdp_supported():
            self._tdp_status, self._tdp_reason = "unsupported", ""
            result = TdpResult(
                logical_watts,
                None,
                False,
                "tdp-unsupported",
            )
            self._record_tdp_transition(
                command.reason,
                action="apply",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if not self._tdp_control_on():
            self._tdp_status = "unverifiable"
            self._tdp_reason = "control_disabled"
            return TdpResult(
                logical_watts,
                None,
                True,
                "tdp-control-disabled",
            )
        if command.ppt_probe_pending:
            self._tdp_status = "rejected"
            self._tdp_reason = "steamdeck_ppt_probe_pending"
            result = TdpResult(
                logical_watts,
                None,
                False,
                "steamdeck-ppt-probe-pending",
            )
            self._record_tdp_transition(
                command.reason,
                action="blocked",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if not self._tdp_write_authorized():
            self._tdp_status = "unverifiable"
            self._tdp_reason = self._tdp_owner_reason()
            self._tdp_targets = None
            self._remember_tdp_observation(self._observe_tdp_sync())
            result = TdpResult(
                logical_watts,
                self._tdp_backend.read_applied(),
                False,
                "tdp-ownership-unconfirmed",
            )
            self._record_tdp_transition(
                command.reason,
                action="blocked",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if command.reason in _USER_TDP_REASONS:
            self._tdp_yielded = False
        idle = self._tdp_idle_reason(command.on_ac)
        if idle is not None:
            self._hold_tdp_untouched(idle)
            result = TdpResult(
                logical_watts,
                self._tdp_backend.read_applied(),
                idle == "awaiting_first_choice",
                idle,
            )
            self._record_tdp_transition(
                command.reason,
                action="hold",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if not self._remember_machine_power():
            self._tdp_status, self._tdp_reason = "rejected", "machine_power_unreadable"
            moved = command.on_ac != read_on_ac()
            return TdpResult(logical_watts, None, False, "stale-power-source" if moved else "machine-power-unreadable")
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        mode = self._firmware_mode()
        if mode != _CUSTOM_MODE:
            if sidecar is not None and not self._release_low_battery_hold():
                self._tdp_status = "rejected"
                self._tdp_reason = "low_battery_hold_restore_failed"
                return TdpResult(
                    logical_watts,
                    None,
                    False,
                    "low-battery-hold-restore-failed",
                )
            self._tdp_backend_used = True
            self._tdp_profiles.lend(self._kept_source(), panel_mode=mode)
            if not trace_tdp_operation(
                self._tdp_backend, "set_profile",
                lambda: self._tdp_backend.set_profile(mode), target={"profile": mode},
            ):
                self._tdp_status = "rejected"
                self._tdp_reason = "firmware_mode_rejected"
                self._tdp_targets = None
                self._remember_tdp_observation(self._observe_tdp_sync())
                result = TdpResult(
                    logical_watts,
                    self._tdp_backend.read_applied(),
                    False,
                    f"firmware-mode-rejected:{mode}",
                )
                self._record_tdp_transition(
                    command.reason,
                    action="profile",
                    result=result,
                    on_ac=command.on_ac,
                    requested=command.requested,
                )
                return result
            # Letting go must not bring back an earlier Panel mode, taken by the backend for the machine's.
            self._tdp_backend.disown()
            self._tdp_status = "unverifiable"
            self._tdp_reason = "firmware_mode"
            self._tdp_targets = None
            self._remember_tdp_observation(self._observe_tdp_sync())
            result = TdpResult(
                logical_watts,
                self._tdp_backend.read_applied(),
                True,
                f"firmware-mode:{mode}",
            )
            self._record_tdp_transition(
                command.reason,
                action="profile",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        if sidecar is not None:
            self._refresh_primary_tdp_live_max()
            hold = self._low_battery_hold_decision(command.on_ac)
            if hold.active:
                result = self._apply_low_battery_sidecar(
                    command,
                    time.monotonic(),
                )
                if command.generation != self._tdp_generation:
                    return TdpResult(
                        logical_watts,
                        result.applied_w,
                        False,
                        "stale-generation",
                    )
                return TdpResult(
                    logical_watts,
                    result.applied_w,
                    result.ok,
                    result.detail,
                )
            if not self._release_low_battery_hold():
                self._tdp_status = "rejected"
                self._tdp_reason = "low_battery_hold_restore_failed"
                return TdpResult(
                    logical_watts,
                    None,
                    False,
                    "low-battery-hold-restore-failed",
                )
        ppt_failure = self._prepare_steamdeck_ppt(command)
        if ppt_failure is not None:
            self._tdp_status = "rejected"
            self._tdp_reason = "steamdeck_ppt_restore"
            result = TdpResult(
                logical_watts,
                self._tdp_backend.read_applied(),
                False,
                f"steamdeck-ppt:{ppt_failure}",
            )
            self._record_tdp_transition(
                command.reason,
                action="ppt-prepare",
                result=result,
                on_ac=command.on_ac,
                requested=command.requested,
            )
            return result
        common_hold = (
            self._low_battery_hold_decision(command.on_ac)
            if sidecar is None
            else None
        )
        if command.generation != self._tdp_generation:
            return TdpResult(
                logical_watts,
                None,
                False,
                "stale-generation",
            )
        split_gpu = getattr(self._tdp_backend, "set_split_gpu_level", None)
        if callable(split_gpu):
            split_gpu(command.gpu_level)
        before = self._observe_tdp_sync()
        if command.generation != self._tdp_generation:
            return TdpResult(
                logical_watts,
                None,
                False,
                "stale-generation",
            )
        probe_live_max = self._probe_tdp_live_max(command)
        targets = build_targets(
            command.requested,
            command.safe_bounds,
            before,
            probe_live_max=probe_live_max,
        )
        if bool(command.on_ac) != read_on_ac():
            return TdpResult(
                logical_watts,
                None,
                False,
                "stale-power-source",
            )
        if self._auto_ui_blocks_tdp_write(command.reason):
            return TdpResult(
                logical_watts,
                None,
                False,
                "auto-ui-active",
            )
        result = self._apply_tdp_targets(
            targets.target,
            command.on_ac,
            command.auto_tdp,
        )
        retry = self._apply_within_rejected_live_max(command, probe_live_max, result)
        if retry is not None:
            # The original request was rejected even if the bounded retry succeeded.
            result = TdpResult(
                result.requested_w, retry.applied_w, False,
                f"{result.detail}; bounded retry: {'ok' if retry.ok else retry.detail}",
                result.failure_kind if retry.ok else "bounded_retry_failed",
            )
        after = self._observe_tdp_sync()
        if command.generation != self._tdp_generation:
            return TdpResult(
                logical_watts,
                result.applied_w,
                False,
                "stale-generation",
                failure_kind=getattr(result, "failure_kind", None),
            )
        outcome = after_apply(
            targets,
            after,
            self._tdp_reconcile_memory,
            time.monotonic(),
            result.ok,
            getattr(self._tdp_backend, "read_tolerance_w", 0),
            write_only=not getattr(
                self._tdp_backend,
                "readback",
                True,
            ),
            heartbeat_s=getattr(
                self._tdp_backend,
                "heartbeat_s",
                None,
            ),
            probe_live_max=(
                probe_live_max
                and self._tdp_live_max_probe_failed_safely(result)
            ),
        )
        self._tdp_targets = targets
        self._remember_tdp_observation(after)
        self._track_panel_power(after)
        self._tdp_reconcile_memory = outcome.memory
        self._tdp_status = outcome.status
        self._tdp_reason = outcome.reason
        self._tdp_conflict_persistent = outcome.conflict_persistent
        self._remember_low_battery_primary_result(common_hold, result)
        self._settle_machine_power(result.ok, command.on_ac)
        self._record_tdp_transition(
            command.reason,
            action="apply",
            result=result,
            on_ac=command.on_ac,
            requested=command.requested,
        )
        return TdpResult(
            logical_watts,
            result.applied_w,
            result.ok,
            result.detail,
            failure_kind=getattr(result, "failure_kind", None),
        )

    async def _apply_tdp_now(
        self,
        reason,
        on_ac=None,
        auto_guard=None,
        auto_watts=None,
    ):
        ui_floor = reason in ("auto-ui-floor", "auto-focus-floor")
        if auto_guard is not None and self._ui_active and not ui_floor:
            return TdpResult(
                int(getattr(self, "_auto_setpoint", 0) or 0),
                None,
                False,
                "auto-ui-active",
            )
        await self._ensure_recognised_desktop_migration()
        if auto_guard is not None and not self._auto_context_is_current(*auto_guard):
            return TdpResult(
                int(getattr(self, "_auto_setpoint", 0) or 0),
                None,
                False,
                "stale-auto-context",
            )
        if auto_guard is not None and self._ui_active and not ui_floor:
            return TdpResult(
                int(getattr(self, "_auto_setpoint", 0) or 0),
                None,
                False,
                "auto-ui-active",
            )
        if getattr(self, "_desktop_recognition_migration_pending", False):
            requested = self._tdp_profiles.effective(self._current_appid)
            return TdpResult(
                int(requested["pl1"]),
                None,
                False,
                "desktop migration pending",
            )
        if self._tdp_shutdown:
            requested = self._tdp_profiles.effective(
                self._current_appid,
            )
            return TdpResult(
                int(requested["pl1"]),
                None,
                False,
                "tdp-shutdown",
            )
        if auto_guard is not None and not self._auto_context_is_current(*auto_guard):
            return TdpResult(
                int(getattr(self, "_auto_setpoint", 0) or 0),
                None,
                False,
                "stale-auto-context",
            )
        command = self._capture_tdp_command(
            reason,
            on_ac,
            auto_watts=auto_watts,
        )
        result = await self._offload_call(
            lambda: self._execute_tdp_command(command)
        )
        if auto_guard is None:
            await self._announce_tdp_choice()
        return result

    def _schedule_tdp_apply(self, reason, on_ac=None):
        if self._tdp_shutdown:
            return
        if (
            reason == "settle-retry"
            and (read_on_ac() if on_ac is None else bool(on_ac))
            and self._tdp_reconcile_memory.live_limit_signature is not None
        ):
            return
        current = self._resume_work_current() if reason in ("lifecycle", "settle-retry") else None
        command = self._capture_tdp_command(reason, on_ac)

        def apply():
            if current is None or current():
                self._execute_tdp_command(command)

        self._offload(apply)

    def _low_battery_hold_strategy(self):
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        if sidecar is not None:
            active = self._low_battery_sidecar_active()
            if self._low_battery_hold_recovery_pending or not sidecar.supported or (
                getattr(sidecar, "safety_locked", False) and not active
            ):
                return None
            return getattr(sidecar, "low_battery_hold_strategy", None)
        backend = self._tdp_backend
        strategy = getattr(backend, "low_battery_hold_strategy", None)
        if not strategy or not backend.supported or not getattr(backend, "readback", True):
            return None
        if getattr(backend, "safety_locked", False):
            return None
        ready = getattr(backend, "ready", None)
        if callable(ready):
            try:
                if not ready():
                    return None
            except Exception:  # noqa: BLE001
                return None
        return strategy

    def _low_battery_hold_capability_strategy(self):
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        if sidecar is not None:
            configured = getattr(sidecar, "low_battery_hold_strategy", None)
            if configured and (
                getattr(sidecar, "low_battery_hold_capable", False)
                or getattr(sidecar, "supported", False)
                or getattr(sidecar, "safety_locked", False)
            ):
                return configured
            return None
        backend = self._tdp_backend
        configured = getattr(backend, "low_battery_hold_strategy", None)
        if (
            configured
            and backend.supported
            and getattr(backend, "readback", True)
        ):
            return configured
        return None

    def _low_battery_hold_decision(self, on_ac=None):
        enabled = self._settings.get("low_battery_tdp_hold") is True
        strategy = (
            self._low_battery_hold_strategy()
            if enabled
            else self._low_battery_hold_capability_strategy()
        )
        ac = read_on_ac() if on_ac is None else bool(on_ac)
        battery = self._battery.read() if enabled and strategy and not ac else {}
        firmware_capped = bool(
            enabled
            and strategy
            and (ac or (battery.get("percent") or 0) > LOW_BATTERY_PERCENT)
            and self._primary_tdp_firmware_capped(ac)
        )
        decision = decide_hold(
            strategy=strategy,
            enabled=enabled,
            battery=battery,
            on_ac=ac,
            control_enabled=self._tdp_control_on(),
            write_authorized=self._tdp_write_authorized(),
            custom_mode=self._firmware_mode() == _CUSTOM_MODE,
            auto_tdp=self._auto_control_active(),
            firmware_capped=firmware_capped,
        )
        if decision.active:
            self._remember_low_battery_latch()
        return decision

    def _remember_low_battery_latch(self):
        boot = _current_boot_id()
        if boot and self._settings.get("low_battery_hold_latched_boot") != boot:
            self._settings["low_battery_hold_latched_boot"] = boot
            self._save()

    def _primary_tdp_firmware_capped(self, on_ac):
        cap = getattr(
            getattr(self, "_low_battery_hold_backend", None),
            "unverified_hold_restore",
            None,
        )
        if not cap:
            return False
        requested = self._effective_levels(self._current_appid, on_ac)[0]
        if int(requested.get("pl1", 0)) <= cap["pl1"]:
            return False
        live_max = self._primary_tdp_live_max_seen
        if live_max:
            # The firmware may lift its low-battery cap within the same boot: the last
            # live maxima it reported decide; only without them does the latch decide.
            return all(live_max[rail] <= int(watts) for rail, watts in cap.items())
        boot = _current_boot_id()
        return bool(boot and self._settings.get("low_battery_hold_latched_boot") == boot)

    def _remember_primary_tdp_live_max(self, observation):
        live_max = _rail_live_max(observation, self._tdp_backend.name)
        if live_max:
            self._primary_tdp_live_max_seen = live_max

    def _refresh_primary_tdp_live_max(self):
        # While the ryzenadj hold drives the SoC, only the firmware attributes still
        # show whether the low-battery cap is in force. Worker threads only.
        if not (
            self._settings.get("low_battery_tdp_hold") is True
            and getattr(self._low_battery_hold_backend, "unverified_hold_restore", None)
            and getattr(self._tdp_backend, "reports_live_max", False)
        ):
            return
        try:
            observation = self._tdp_backend.observe()
        except Exception:  # noqa: BLE001
            return
        self._remember_primary_tdp_live_max(observation)

    def _remember_low_battery_primary_result(self, hold, result):
        if hold is None:
            return
        if not hold.active:
            self._low_battery_hold_last_failure = None
            return
        if result is None:
            return
        self._low_battery_hold_cached_reassert_s = hold.reassert_s
        self._low_battery_hold_last_failure = None if result.ok else (
            result.detail or "write_rejected"
        )

    def _low_battery_sidecar_active(self):
        backend = getattr(self, "_low_battery_hold_backend", None)
        diagnostics = getattr(backend, "diagnostics", None)
        if not callable(diagnostics):
            return False
        try:
            return bool(diagnostics().get("low_battery_hold_active"))
        except Exception:  # noqa: BLE001
            return False

    def _release_low_battery_hold(self):
        backend = getattr(self, "_low_battery_hold_backend", None)
        was_active = self._low_battery_sidecar_active()
        needs_release = backend is not None and (
            was_active or getattr(backend, "safety_locked", False)
        )
        if not needs_release:
            self._low_battery_hold_last_write_at = None
            return True
        if not self._tdp_write_authorized():
            self._low_battery_hold_recovery_pending = True
            self._low_battery_hold_last_failure = "external_owner"
            return False
        release = getattr(backend, "release_hold", None)
        try:
            restored = bool(trace_tdp_operation(
                backend, "release_hold", release,
            )) if callable(release) else False
        except Exception:  # noqa: BLE001
            restored = False
        if restored:
            self._low_battery_hold_last_write_at = None
            self._low_battery_hold_recovery_pending = False
            self._low_battery_hold_last_failure = None
            if was_active:
                # The hold's limits stay in the SoC while the firmware attributes it
                # never touched may already read the target: rewrite them once.
                self._tdp_rewrite_after_hold_release = True
        else:
            self._low_battery_hold_recovery_pending = True
            self._low_battery_hold_last_failure = "restore_failed"
        return restored

    def _guard_low_battery_sidecar(self, command, hold, now):
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        if sidecar is None:
            return False
        if not hold.active:
            if self._low_battery_sidecar_active():
                decky.logger.info(
                    "Low-battery TDP hold releasing reason=%s battery=%s",
                    hold.reason,
                    hold.battery_percent,
                )
            if not self._release_low_battery_hold():
                self._tdp_status = "rejected"
                self._tdp_reason = "low_battery_hold_restore_failed"
                return True
            return False
        last_write = self._low_battery_hold_last_write_at
        if last_write is not None and now - last_write < float(hold.reassert_s):
            return True
        self._apply_low_battery_sidecar(command, now)
        return True

    def _apply_low_battery_sidecar(self, command, now):
        sidecar = self._low_battery_hold_backend
        current = self._low_battery_hold_decision()
        self._low_battery_hold_cached_reassert_s = current.reassert_s
        if not current.active:
            restored = self._release_low_battery_hold()
            self._tdp_status = "unverifiable" if restored else "rejected"
            self._tdp_reason = (
                "low_battery_hold_condition_changed"
                if restored
                else "low_battery_hold_restore_failed"
            )
            return TdpResult(
                command.logical_requested["pl1"],
                None,
                False,
                "low-battery-hold-condition-changed",
            )
        self._low_battery_hold_last_write_at = now
        sidecar_limits = getattr(sidecar, "low_battery_level_limits", None)
        limits = self._limits()
        active_max = self._active_max(limits, bool(command.on_ac))
        bounds = (
            sidecar_limits(active_max)
            if callable(sidecar_limits)
            else {}
        )
        for rail in ("pl1", "pl2", "pl3"):
            bounds.setdefault(
                rail,
                command.safe_bounds.get(
                    rail,
                    {"min": limits.min_w, "max": limits.max_w},
                ),
            )
        targets = build_targets(
            command.logical_requested,
            bounds,
            TdpObservation(readable=False),
        )
        result = trace_tdp_operation(
            sidecar, "hold", lambda: sidecar.hold_levels(targets.target),
            target=targets.target, on_ac=command.on_ac,
        )
        self._tdp_targets = targets
        if result.ok:
            observe_hold = getattr(sidecar, "observe_hold", None)
            observation = (
                observe_hold()
                if callable(observe_hold)
                else TdpObservation(readable=False)
            )
            self._remember_tdp_observation(observation)
            self._tdp_reconcile_memory = ReconcileMemory(last_write_at=now)
            self._low_battery_hold_recovery_pending = False
            self._low_battery_hold_last_failure = None
        else:
            self._low_battery_hold_recovery_pending = bool(
                getattr(sidecar, "safety_locked", False)
            )
            self._low_battery_hold_last_failure = result.detail
            self._remember_tdp_observation(self._observe_tdp_sync())
        if result.ok and observation.readable:
            self._tdp_status = "in_sync"
            self._tdp_reason = "low_battery_hold"
        elif result.ok:
            self._tdp_status = "unverifiable"
            self._tdp_reason = "low_battery_hold_unverified"
        else:
            self._tdp_status = "rejected"
            self._tdp_reason = "low_battery_hold_failed"
        self._record_tdp_transition(
            "low-battery-hold",
            action="reassert",
            result=result,
            on_ac=command.on_ac,
            requested=command.logical_requested,
        )
        return result

    def _watch_low_battery_threshold(self, now, command, hold):
        if now < self._low_battery_watch_at:
            return
        self._low_battery_watch_at = now + _LOW_BATTERY_WATCH_S
        try:
            percent = int(self._battery.read().get("percent"))
        except (TypeError, ValueError):
            percent = None
        charge_low = percent is not None and percent <= LOW_BATTERY_PERCENT
        if (
            self._battery_charge_low
            and not charge_low
            and getattr(self._tdp_backend, "low_battery_pins_rails", False)
        ):
            self._expedite_handoff_retry()
            self._tdp_reconcile_memory = ReconcileMemory(
                drift_times=self._tdp_reconcile_memory.drift_times,
            )
        self._battery_charge_low = charge_low
        below = charge_low and not command.on_ac
        previous, self._low_battery_below = self._low_battery_below, below
        if below == bool(previous):
            return
        read_profile = getattr(self._tdp_backend, "read_profile", None)
        decky.logger.info(
            "Low battery TDP threshold %s",
            json.dumps(
                {
                    "below": below,
                    "battery_percent": percent,
                    "on_ac": command.on_ac,
                    "hold_enabled": hold.enabled,
                    "hold_active": hold.active,
                    "hold_reason": hold.reason,
                    "backend": getattr(self._tdp_backend, "name", None),
                    "platform_profile": read_profile() if callable(read_profile) else None,
                    "requested": dict(command.logical_requested),
                    "observation": self._tdp_observation.as_dict(),
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
        )

    def _tdp_low_battery_locked(self) -> bool:
        """The firmware refused both a write and its rollback because the charge is low.
        The backend is locked until it lets go, but the machine still supports TDP."""
        backend = self._tdp_backend
        if not (
            getattr(backend, "low_battery_pins_rails", False)
            and getattr(backend, "safety_locked", False)
        ):
            return False
        percent = self._battery.read().get("percent")
        return percent is not None and int(percent) <= LOW_BATTERY_PERCENT

    def _expedite_handoff_retry(self):
        expedite = getattr(self._tdp_backend, "expedite_handoff_retry", None)
        if callable(expedite):
            expedite()

    def _tdp_authoritative_reassert_s(self, hold=None):
        cadences = []
        if self._current_appid is not None:
            cadence = getattr(
                self._tdp_backend,
                "authoritative_reassert_s",
                None,
            )
            if cadence is not None:
                cadences.append(float(cadence))
        if hold is not None and hold.reassert_s is not None:
            cadences.append(float(hold.reassert_s))
        return min(cadences) if cadences else None

    def _platform_profile_watch(self):
        watch = getattr(self, "_tdp_profile_watch", None)
        if watch is None:
            watch = self._tdp_profile_watch = PlatformProfileWatch()
        return watch

    def _consume_powerd_restart(self) -> bool:
        consume = getattr(getattr(self, "_fan_ctrl", None), "consume_powerd_restart", None)
        try:
            return bool(consume()) if callable(consume) else False
        except Exception:  # noqa: BLE001
            return False

    def _mark_fan_power_limits_reset(self) -> None:
        consume = getattr(getattr(self, "_fan_ctrl", None), "consume_power_limits_reset", None)
        at = consume() if callable(consume) else None
        if at is not None:
            self._platform_profile_watch().mark(at, "fan-auto")

    def _profile_reassert_eligible(self, command, hold, status):
        backend = self._tdp_backend
        return bool(
            getattr(backend, "name", None) in _PROFILE_REASSERT_BACKENDS
            and getattr(backend, "readback", True)
            and not self._device.is_generic
            and self._device.key not in ("desktop_pc", "steam_machine")
            and not command.auto_tdp
            and not self._auto_runtime_active()
            and not hold.active
            and status in ("in_sync", "constrained")
        )

    def _overshoot_monitor(self):
        monitor = getattr(self, "_tdp_overshoot", None)
        if monitor is None:
            monitor = self._tdp_overshoot = HiddenOvershootMonitor()
        return monitor

    def _overshoot_eligible(self, command, hold, status):
        backend = self._tdp_backend
        return bool(
            status in ("in_sync", "constrained")
            and self._current_appid is not None
            and not command.auto_tdp
            and not self._auto_runtime_active()
            and not hold.active
            and not self._device.is_generic
            and self._device.key not in ("desktop_pc", "steam_machine")
            and (
                getattr(backend, "name", None) in _OVERSHOOT_BACKENDS
                or getattr(backend, "hidden_overshoot_guard", False)
            )
            and getattr(backend, "readback", True)
            and not getattr(backend, "rearms_on_ignored_writes", False)
        )

    def _overshoot_context(self, observation):
        backend = self._tdp_backend
        read_policy = getattr(backend, "read_thermal_policy", None)
        return {
            "applied": {
                surface: {rail: reading.applied_w for rail, reading in rails.items()}
                for surface, rails in observation.surfaces.items()
            },
            "thermal_policy": read_policy() if callable(read_policy) else None,
            "platform_profiles": [value for _path, value in read_platform_profiles() or ()],
            "kernel_power_limits_missing": bool(
                getattr(backend, "kernel_power_limits_missing", False)
            ),
        }

    def _apply_overshoot_correction(self, method, command, targets, observation):
        if method == POLICY:
            decky.logger.info(
                "TDP overshoot policy %s",
                json.dumps(
                    self._tdp_backend.reassert_thermal_policy(),
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            )
        if method == NUDGE and not self._tdp_backend.ignores_watts:
            nudged = nudged_target(
                targets.target,
                rail_bounds(command.safe_bounds, observation),
            )
            if nudged is not None:
                self._apply_tdp_targets(nudged, command.on_ac, command.auto_tdp)
        return self._apply_tdp_targets(
            targets.target,
            command.on_ac,
            command.auto_tdp,
        )

    def _guard_hidden_overshoot(self, now, command, hold, outcome, targets, observation):
        monitor = self._overshoot_monitor()
        before = monitor.last
        watts = None
        eligible = self._overshoot_eligible(command, hold, outcome.status)
        if eligible:
            reader = getattr(self, "_power_reader", None)
            # A game switch replaces the container, so an in-flight sample
            # cannot leak into the next session (even for the same appid).
            session = self._game_power_peak
            game = self._current_appid
            menu = self._tdp_menu_context()
            watts = reader.read_watts() if reader is not None else None
            # Reuse the guard's paired readback even when the QAM is closed.
            pl1 = observation.surfaces.get(command.backend.name, {}).get("pl1")
            source = getattr(reader, "apu_power_source", None)
            if (
                not menu and not self._tdp_menu_context() and command.primary_rail == "pl1"
                and pl1 and pl1.applied_w is not None and pl1.applied_w > 0
                and isinstance(watts, (int, float)) and math.isfinite(watts)
                and watts > session.get("sample", {}).get("watts", 0)
                and command.generation == self._tdp_generation
                and callable(source)
            ):
                try:
                    if source():
                        session["sample"] = {"appid": game, "watts": watts, "pl1": pl1.applied_w}
                except OSError:
                    pass  # A disappearing sensor must not interrupt TDP reconciliation.
        method = monitor.observe(
            now,
            self._current_appid,
            watts,
            targets.target,
            eligible,
            policy_capable=bool(
                getattr(self._tdp_backend, "thermal_policy_reassert", False)
            ),
        )
        if monitor.last != before and monitor.last is not None:
            decky.logger.info(
                "TDP overshoot %s",
                json.dumps(
                    {
                        **monitor.last,
                        "target": dict(targets.target),
                        "measured_w": watts,
                        "backend": getattr(self._tdp_backend, "name", None),
                        "on_ac": command.on_ac,
                        **self._overshoot_context(observation),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            )
        if method is None:
            return None
        if bool(command.on_ac) != read_on_ac():
            return None
        return method, self._apply_overshoot_correction(
            method,
            command,
            targets,
            observation,
        )

    def _tdp_guard_tick(self, now=None):
        if self._store.unsaved:
            self._save_or_retry()
        if not self._game_power_write_allowed():
            self._tdp_status, self._tdp_reason = "unverifiable", "game_power_owner"
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        now = time.monotonic() if now is None else float(now)
        self._watch_steams_answer()
        self._tdp_overshoot_clock = now
        self._mark_fan_power_limits_reset()
        profile_reassert_due = (
            getattr(self._tdp_backend, "name", None) in _PROFILE_REASSERT_BACKENDS
            and self._platform_profile_watch().observe(now)
        )
        if self._tdp_shutdown:
            return
        if self._low_battery_hold_recovery_pending:
            self._tdp_status = "rejected"
            self._tdp_reason = "low_battery_hold_recovery_pending"
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        if not self._tdp_supported():
            self._tdp_status, self._tdp_reason = "unsupported", ""
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        if self._capped_ryzenadj_max() is not None and self._tdp_control_on():
            self._capped_tdp_owner_clear()
        command = self._capture_tdp_command("guard", bump=False)
        rejected = self._reject_over_capped_tdp(command.logical_requested["pl1"])
        if rejected:
            self._tdp_status, self._tdp_reason = "rejected", rejected["detail"]
            self._tdp_targets = None
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        if self._tdp_control_on() and self._tdp_write_authorized():
            idle = self._tdp_idle_reason()
            if idle is not None:
                self._hold_tdp_untouched(idle)
                return
            if not self._remember_machine_power():
                return
        if self._low_battery_sidecar_active():
            self._refresh_primary_tdp_live_max()
        hold = self._low_battery_hold_decision()
        self._low_battery_hold_cached_reassert_s = hold.reassert_s
        self._watch_low_battery_threshold(now, command, hold)
        if self._guard_low_battery_sidecar(command, hold, now):
            return
        if not self._tdp_control_on():
            self._tdp_status = "unverifiable"
            self._tdp_reason = "control_disabled"
            self._tdp_reconcile_memory = ReconcileMemory()
            self._finish_power_back()
            return
        if command.ppt_probe_pending:
            self._tdp_status = "rejected"
            self._tdp_reason = "steamdeck_ppt_probe_pending"
            self._tdp_targets = None
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        deck_observation = self._hold_for_steam_download_mode(command, now)
        if deck_observation is True:
            return
        if not self._tdp_write_authorized():
            self._tdp_status = "unverifiable"
            self._tdp_reason = "external_owner"
            self._tdp_targets = None
            self._tdp_reconcile_memory = ReconcileMemory()
            self._remember_tdp_observation(deck_observation or self._observe_tdp_sync())
            return
        if self._firmware_mode() != _CUSTOM_MODE:
            self._tdp_status = "unverifiable"
            self._tdp_reason = "firmware_mode"
            self._tdp_reconcile_memory = ReconcileMemory()
            return
        if self._auto_ui_blocks_tdp_write("guard"):
            self._tdp_reconcile_memory = ReconcileMemory(
                drift_times=self._tdp_reconcile_memory.drift_times,
            )
            self._remember_tdp_observation(self._observe_tdp_sync())
            return
        observation = deck_observation or self._observe_tdp_sync()
        if command.generation != self._tdp_generation:
            return
        probe_live_max = self._probe_tdp_live_max(command)
        targets = build_targets(
            command.requested,
            command.safe_bounds,
            observation,
            probe_live_max=probe_live_max,
        )
        outcome = decide(
            targets,
            observation,
            self._tdp_reconcile_memory,
            now,
            getattr(self._tdp_backend, "read_tolerance_w", 0),
            write_only=not getattr(
                self._tdp_backend,
                "readback",
                True,
            ),
            heartbeat_s=getattr(
                self._tdp_backend,
                "heartbeat_s",
                None,
            ),
            authoritative_reassert_s=self._tdp_authoritative_reassert_s(hold),
            unmet=self._tdp_backend.targets_unmet(targets.target),
        )
        action = (
            "reassert"
            if outcome.action == "apply"
            and outcome.reason == "periodic_reassert"
            else outcome.action
        )
        result = None
        if command.generation != self._tdp_generation:
            return
        if self._auto_ui_blocks_tdp_write(command.reason):
            return
        if (
            outcome.action == "apply"
            and outcome.status == "drift"
            and outcome.conflict_persistent
            and (rivals := self._read_tdp_rivals(fresh=True))
        ):
            self._tdp_yielded = True
            # What the machine had is the other manager's business now: nothing of Panel's goes back over it.
            self._tdp_backend.disown()
            self._settle_power()
            self._tdp_conflict_persistent = True
            self._hold_tdp_untouched("yielded_to_plugin")
            self._record_tdp_transition(
                "guard", action="yield", on_ac=command.on_ac, requested=command.requested,
            )
            decky.logger.warning("TDP yielded to %s after repeated rewrites", ", ".join(rivals))
            return
        if outcome.reason == "read_unavailable" and self._tdp_rival_plugins:
            # Without readback a fight cannot be seen, and a write every few seconds would be one.
            due = self._tdp_rival_refresh_at
            if due is None or (outcome.action == "apply" and now >= due):
                self._tdp_rival_refresh_at = now + _RIVAL_REFRESH_S
            if due is None or now < due:
                outcome = replace(outcome, action="hold")
        if outcome.action != "apply" and self._consume_powerd_restart():
            action = "powerd-restart-reassert"
            outcome = replace(outcome, action="apply")
        if outcome.action != "apply" and self._tdp_rewrite_after_hold_release:
            action = "low-battery-hold-released"
            outcome = replace(outcome, action="apply")
        if outcome.action != "apply" and self._gpu_split_reassert_due(now):
            action = "gpu-split-reassert"
            outcome = replace(outcome, action="apply")
        correction = None
        if (
            outcome.action != "apply"
            and profile_reassert_due
            and self._profile_reassert_eligible(command, hold, outcome.status)
            and bool(command.on_ac) == read_on_ac()
        ):
            decky.logger.info(
                "TDP profile reassert %s",
                json.dumps(
                    {
                        "change": self._platform_profile_watch().last_change,
                        "target": dict(targets.target),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            )
            correction = (
                "profile",
                self._apply_tdp_targets(
                    targets.target,
                    command.on_ac,
                    command.auto_tdp,
                ),
            )
            action = "profile-reassert"
            outcome = replace(outcome, action="apply")
        if outcome.action != "apply":
            correction = self._guard_hidden_overshoot(
                now,
                command,
                hold,
                outcome,
                targets,
                observation,
            )
            if correction is not None:
                action = f"overshoot-{correction[0]}"
                outcome = replace(outcome, action="apply")
        if outcome.action == "apply":
            if correction is not None:
                result = correction[1]
            else:
                if bool(command.on_ac) != read_on_ac():
                    return
                result = self._apply_tdp_targets(
                    targets.target,
                    command.on_ac,
                    command.auto_tdp,
                )
                self._apply_within_rejected_live_max(
                    command, probe_live_max, result,
                )
            after = self._observe_tdp_sync()
            if command.generation != self._tdp_generation:
                return
            outcome = after_apply(
                targets,
                after,
                outcome.memory,
                now,
                result.ok,
                getattr(self._tdp_backend, "read_tolerance_w", 0),
                write_only=not getattr(
                    self._tdp_backend,
                    "readback",
                    True,
                ),
                heartbeat_s=getattr(
                    self._tdp_backend,
                    "heartbeat_s",
                    None,
                ),
                probe_live_max=(
                    probe_live_max
                    and self._tdp_live_max_probe_failed_safely(result)
                ),
            )
            observation = after
        if command.generation != self._tdp_generation:
            return
        self._tdp_targets = targets
        self._remember_tdp_observation(observation)
        self._track_panel_power(observation)
        self._tdp_reconcile_memory = outcome.memory
        self._tdp_status = outcome.status
        self._tdp_reason = outcome.reason
        self._tdp_conflict_persistent = outcome.conflict_persistent
        self._remember_low_battery_primary_result(hold, result)
        self._settle_machine_power(
            result.ok if result is not None else outcome.status in ("in_sync", "constrained"), command.on_ac,
        )
        self._record_tdp_transition(
            "guard",
            action=action,
            result=result,
            on_ac=command.on_ac,
            requested=command.requested,
        )

    def _hold_tdp_untouched(self, reason) -> None:
        self._tdp_status = "unverifiable"
        self._tdp_reason = reason
        self._tdp_targets = None
        self._tdp_reconcile_memory = ReconcileMemory()
        observation = self._observe_tdp_sync()
        self._remember_tdp_observation(observation)
        if reason == "awaiting_first_choice":
            self._finish_power_back()
            self._mirror_machine_power(observation)

    def _hold_for_steam_download_mode(self, command, now):
        """True while Steam's download mode owns the TDP (this tick writes nothing);
        otherwise the observation it read on the Deck, or None elsewhere."""
        hold = self._steam_download_hold
        if hold.limit_w is None or self._tdp_backend.name != "steamdeck-hwmon":
            return None
        if not hold.holding and not self._tdp_write_authorized():
            return None
        observation = self._observe_tdp_sync()
        if command.generation != self._tdp_generation:
            return True
        target = build_targets(
            command.requested, command.safe_bounds, observation,
        ).target
        transition = hold.step(
            observation, target, self._tdp_last_written, now,
            self._steam_download_signal,
        )
        if transition is not None:
            self._journal_steam_download_mode(transition, observation, target)
        if not hold.holding:
            return observation
        self._tdp_status = "unverifiable" if hold.active else "settling"
        self._tdp_reason = "steam_download_mode"
        self._tdp_targets = None
        self._tdp_reconcile_memory = ReconcileMemory()
        self._remember_tdp_observation(observation)
        return True

    def _steam_download_signal(self) -> tuple[bool | None, str | None]:
        """Whether Steam's download mode is on: steamos-manager's open handles first,
        then SteamOS's fan service, which it stops for the mode (our own fan curve
        stops it too, which proves nothing)."""
        session = find_session()
        handles = download_mode_handles(UserSession(*session) if session else None)
        if handles is not None:
            return handles > 0, "handles"
        if getattr(self._fan_ctrl, "owns_jupiter", False):
            return None, None
        running = jupiter_fan_control_active()
        return (None if running is None else not running), "fan_service"

    def _journal_steam_download_mode(self, transition, observation, target):
        details = {
            "transition": transition,
            "observation": observation.as_dict(),
            "target": dict(target),
            "game": self._current_appid,
            **self._steam_download_hold.diagnostics(),
        }
        decky.logger.info(
            "Steam download mode %s",
            json.dumps(details, sort_keys=True, separators=(",", ":")),
        )
        diary = journal.active
        if diary is not None:
            diary.write(
                "WARNING" if transition == "unconfirmed" else "INFO",
                "tdp", f"steam_download_mode_{transition}",
                observation=journal.compact_event(details["observation"]),
                target=details["target"], game=details["game"],
                source=details["source"], last=details["last"],
            )

    def _tdp_guard_delay(self):
        if not self._tdp_backend.supported:
            return _TDP_BACKEND_REPROBE_S
        now = time.monotonic()
        interval = max(
            0.05,
            float(getattr(self._tdp_backend, "guard_interval_s", 2.0)),
        )
        due = []
        memory = self._tdp_reconcile_memory
        if memory.pending_since is not None:
            ready_at = memory.pending_since + CONFIRM_S
            if memory.last_write_at is not None:
                ready_at = max(
                    ready_at,
                    memory.last_write_at + MIN_CORRECTION_S,
                )
            due.append(ready_at)
        if memory.next_retry_at > now:
            due.append(memory.next_retry_at)
        reassert_s = self._low_battery_hold_cached_reassert_s
        if self._current_appid is not None:
            primary_reassert = getattr(
                self._tdp_backend,
                "authoritative_reassert_s",
                None,
            )
            if primary_reassert is not None:
                reassert_s = (
                    float(primary_reassert)
                    if reassert_s is None
                    else min(float(primary_reassert), float(reassert_s))
                )
        if reassert_s is not None and memory.last_write_at is not None:
            due.append(memory.last_write_at + float(reassert_s))
        if not due:
            return interval
        return max(0.05, min(interval, min(due) - now))

    async def _tdp_guard_loop(self):
        while True:
            try:
                await asyncio.sleep(self._tdp_guard_delay())
                try:
                    await self._restore_undone_choices(time.monotonic())
                except Exception:
                    decky.logger.exception("CPU and GPU choices check failed")
                await self._offload_call(self._restore_lost_fan_curve)
                if not self._tdp_backend.supported:
                    await self._probe_tdp_backend()
                    continue
                await self._guard_tdp()
                if not await self._offload_call(self._tdp_supported):
                    await self._probe_tdp_backend()
            except asyncio.CancelledError:
                return
            except Exception:
                decky.logger.exception("TDP guard tick failed")

    async def _guard_tdp(self) -> None:
        yielded = self._tdp_yielded
        await self._offload_call(self._tdp_guard_tick)
        if self._tdp_yielded and not yielded and not self._hhd_retaken:
            # The user had already chosen Panel over a Handheld Daemon that started later. Switched on again, it stays.
            self._hhd_retaken = await self._resume_hhd_takeover()

    def _start_tdp_guard_loop(self):
        lifecycle = getattr(self, "_lifecycle", None)
        if (
            not self._tdp_device_allows_control()
            or self._tdp_shutdown
            or self._tdp_guard_task is not None
            or getattr(lifecycle, "_task", None) is None
        ):
            return
        self._tdp_guard_task = asyncio.create_task(
            self._tdp_guard_loop()
        )

    def _stop_tdp_guard_loop(self):
        if self._tdp_guard_task is not None:
            self._tdp_guard_task.cancel()
            self._tdp_guard_task = None

    def _begin_tdp_shutdown(self):
        if self._tdp_shutdown:
            return
        self._tdp_shutdown = True
        self._stop_tdp_guard_loop()
        self._stop_auto_loop()
        if getattr(self, "_lifecycle", None) is not None:
            self._lifecycle.stop()
        self._advance_tdp_generation()

    def _reapply_tdp(self, on_ac=None):
        self._init()
        command = self._capture_tdp_command("reapply", on_ac)
        return self._execute_tdp_command(command)

    def _tdp_scope_label(self):
        if self._current_appid is None:
            return "global"
        if self._tdp_profiles.is_following_global(self._current_appid):
            return "game_follow_global"
        return "game"

    def _tdp_health(self, event):
        scope = (self._current_appid, event["scope"], event["on_ac"])
        if self._tdp_alert and self._tdp_alert[0] != scope:
            self._tdp_alert = None
        alert = ("tdp_conflict" if event["conflict_persistent"] else
                 "tdp_rejected" if event["status"] == "rejected" else None)
        if alert and (scope, alert) != self._tdp_alert:
            self._health_signal(alert)
            self._tdp_alert = (scope, alert)
        elif self._tdp_alert and not alert and event["status"] == "in_sync":
            self._health_signal("tdp_recovered")
            self._tdp_alert = None

    def _record_tdp_transition(
        self,
        reason,
        *,
        action,
        result=None,
        on_ac=None,
        requested=None,
    ):
        current_requested = (
            dict(self._tdp_targets.requested)
            if self._tdp_targets is not None
            else dict(requested or {})
        )
        current_target = (
            dict(self._tdp_targets.target)
            if self._tdp_targets is not None
            else {}
        )
        target_reasons = (
            dict(self._tdp_targets.reasons)
            if self._tdp_targets is not None
            else {}
        )
        fingerprint = {
            "generation": self._tdp_generation,
            "reason": reason,
            "action": action,
            "scope": self._tdp_scope_label(),
            "control_enabled": self._tdp_control_on(),
            "on_ac": read_on_ac() if on_ac is None else bool(on_ac),
            "firmware_mode": self._firmware_mode(),
            "status": self._tdp_status,
            "status_reason": self._tdp_reason,
            "requested": current_requested,
            "target": current_target,
            "target_reasons": target_reasons,
            "observation": self._tdp_observation.as_dict(),
            "conflict_persistent": self._tdp_conflict_persistent,
            "failures": self._tdp_reconcile_memory.failures,
            "write": (
                None
                if result is None
                else {
                    "ok": bool(result.ok),
                    "applied": result.applied_w,
                    "detail": result.detail,
                    "failure_kind": getattr(result, "failure_kind", None),
                }
            ),
        }
        if self._gpu_level_available():
            fingerprint["gpu_level"] = self._tdp_backend.split_gpu_level
        self._tdp_health(fingerprint)
        if self._tdp_history:
            previous_full = self._tdp_history[-1]
            previous = {
                key: value
                for key, value in previous_full.items()
                if key != "at"
            }
            if previous == fingerprint:
                return
            stable_keys = (
                "scope",
                "control_enabled",
                "on_ac",
                "firmware_mode",
                "status",
                "status_reason",
                "requested",
                "target",
                "target_reasons",
                "observation",
                "conflict_persistent",
                "failures",
            )
            if (
                reason == "guard"
                and action == "hold"
                and result is None
                and all(
                    previous_full.get(key) == fingerprint[key]
                    for key in stable_keys
                )
            ):
                return
        event = {
            "at": round(time.monotonic(), 3),
            **fingerprint,
        }
        previous_event = self._tdp_history[-1] if self._tdp_history else None
        self._tdp_history.append(event)
        self._journal_external_tdp_write(event, previous_event)
        encoded = json.dumps(
            event,
            sort_keys=True,
            separators=(",", ":"),
        )
        warning = (
            self._tdp_status in ("rejected", "unsupported")
            or self._tdp_conflict_persistent
            or (result is not None and not result.ok)
        )
        log = decky.logger.warning if warning else decky.logger.info
        log("TDP transition %s", encoded)

    def _reassert_tdp_only(self, on_ac=None) -> None:
        """Settle-retry callback: re-assert only the power rails off the loop, winning the
        firmware's post-transition reset without re-running the full re-apply each time."""
        self._schedule_tdp_apply("settle-retry", on_ac)

    def _reapply_all(self, on_ac=None, *, tdp_reason="lifecycle") -> None:
        """Lifecycle callback: re-assert TDP, the fan curve, the charge limit and the
        CPU controls (resume/AC — firmware may drop these across a suspend)."""
        # A context change (resume, AC/DC, game change, eco) invalidates any
        # unconfirmed calibration preview — drop it and cancel its revert timer so a
        # stale preview can't leak onto the new context (nor a dangling timer fire).
        self._reapply_generation = int(getattr(self, "_reapply_generation", 0)) + 1
        self._last_reapply_trigger = "lifecycle_or_context"
        if self._current_appid is not None and self._auto_control_active():
            self._ensure_auto_session(
                on_ac,
                observation=self._tdp_observation,
            )
        if getattr(self, "_desktop_recognition_migration_pending", False):
            self._offload(self._recover_recognised_desktop_migration)
        self._drop_color_preview()
        charge_generation = self._cancel_charge_limit_reconcile(
            "reapply",
            preserve_candidate=not getattr(self, "_shutting_down", False),
            resume_current=self._resume_work_current(),
        )
        charge_limit_candidate_pending = (
            getattr(self, "_charge_limit_candidate", None) is not None
        )
        charge_limit_managed = self._module_enabled("chargeLimit")

        def apply_charge_limit():
            if self._charge_limit_intent_current(charge_generation):
                self._apply_charge_limit(charge_generation)

        def schedule_charge_limit_reconcile():
            if self._charge_limit_intent_current(charge_generation):
                self._schedule_charge_limit_reconcile("reapply_all")

        if (
            charge_limit_managed
            and (
                bool(getattr(self._charge_limit, "supported", False))
                or charge_limit_candidate_pending
            )
        ):
            self._offload(
                apply_charge_limit,
                done=schedule_charge_limit_reconcile,
            )
        elif (
            charge_limit_managed
            and self._charge_limit_late_probe_eligible()
        ):
            schedule_charge_limit_reconcile()
        # After a resume, every hardware step goes through the serial executor behind a
        # synced pulse mark: a freeze names the step that was running.
        mark = self._resume_step_marker()
        mark("cpu")
        if getattr(self, "_passive_sleep_cleanup_pending", False):
            self._offload(self._retire_sleep_core_guard)
        self._apply_cpu()
        mark("gpu")
        self._apply_gpu_clock()
        mark("tdp")
        self._schedule_tdp_apply(tdp_reason, on_ac)
        if self._desktop_mode_on():
            self._offload(self._reapply_desktop_power)
        # Stepped aside: retry a pending HHD hand-back (no-op while we control / no marker).
        if not self._tdp_control_on() and not self._desktop_power_active():
            self._offload(self._restore_power_handoff)
        mark("fans")
        self._reapply_fans()   # self-offloading
        # HDR before color: switching the HDR mode can drop the loaded LUT, so re-assert
        # HDR first and load the color look after (both self-offloading, FIFO executor).
        mark("hdr")
        self._reapply_hdr()
        mark("color")
        self._reapply_color()
        mark("audio")
        self._reapply_audio()  # self-offloading; no-op when the EQ is disabled
        mark("done")
        self._reapply_controller()  # diff-gated; no-op unless the effective remap changed
        # Re-assert the overlay when mangoapp comes up on its independent serial worker.
        self._schedule_hud_apply()

    def _reapply_desktop_power(self) -> None:
        mode = str(self._settings.get("desktop_power_mode", "free"))
        if mode == "free":
            self._desktop_power.apply("free")
            self._restore_power_handoff()
            return
        if not self._ensure_desktop_tdp_ownership():
            decky.logger.warning("Desktop power reapply blocked: HHD still owns TDP")
            return
        if mode == "custom":
            self._desktop_power.apply_custom(
                self._settings.get("desktop_cpu_w", 23),
                self._settings.get("desktop_gpu_w", 80))
        elif mode in ("silent", "balanced", "performance"):
            self._desktop_power.apply(mode)

    # ---- Battery + charge limit --------------------------------------------
    def _record_charge_limit_apply(
        self, action, requested, ok, attempts, before=None
    ) -> None:
        try:
            readback = self._charge_limit.get()
        except Exception:  # noqa: BLE001
            readback = None
        event = {
            "action": action,
            "requested": requested,
            "ok": bool(ok),
            "readback": readback,
            "attempts": attempts,
        }
        previous = getattr(self, "_charge_limit_last_apply", None)
        self._charge_limit_last_apply = event
        notable = before is not None and worth_logging(
            before,
            requested,
            bool(getattr(self._charge_limit, "adjustable", True)),
        )
        if before is not None:
            event = {**event, "before": before}
        if action == "full_once":
            self._charge_limit_full_once_status = (
                "active" if ok else "failed"
            )
        if ok and action == "disable" and self._settings.get("charge_limit_off_pending"):
            self._settings["charge_limit_off_pending"] = False
            self._save()
        if ok:
            self._charge_limit_failures = 0
            if notable or self._charge_limit_last_apply != previous:
                decky.logger.info(
                    "Charge limit transition %s",
                    json.dumps(event, sort_keys=True, separators=(",", ":")),
                )
            return
        self._charge_limit_failures = (
            getattr(self, "_charge_limit_failures", 0) + 1
        )
        if (
            self._charge_limit_failures
            & (self._charge_limit_failures - 1)
            == 0
        ):
            decky.logger.warning(
                "Charge limit transition %s",
                json.dumps(event, sort_keys=True, separators=(",", ":")),
            )

    def _charge_limit_apply_current(self, generation) -> bool:
        current = getattr(self, "_charge_limit_resume_current", None)
        return (
            self._module_enabled("chargeLimit")
            and not getattr(self, "_shutting_down", False)
            and (
                generation is None
                or (generation == self._charge_limit_generation and (current is None or current()))
            )
        )

    def _apply_charge_limit_operation(
        self, action, requested, operation, generation=None
    ) -> None:
        if not self._charge_limit_apply_current(generation):
            return
        before = observe_before_apply(self._charge_limit, self._battery, read_on_ac)
        if not self._charge_limit_apply_current(generation):
            return
        attempts = 1
        result = operation()
        if not self._charge_limit_apply_current(generation):
            return
        if result is False:
            attempts = 2
            result = operation()
        if not self._charge_limit_apply_current(generation):
            return
        self._record_charge_limit_apply(
            action,
            requested,
            bool(result),
            attempts,
            before,
        )

    def _apply_charge_limit(self, generation=None) -> None:
        if not self._charge_limit_apply_current(generation):
            return
        self._apply_selected_charge_limit(generation)
        self._apply_pending_charge_limit_candidate(generation)

    def _charge_limit_operation_for(self, backend):
        if self._charge_limit_full_once_lifting():
            if bool(getattr(backend, "adjustable", True)):
                _, maximum = backend.range()
                return (
                    "full_once",
                    maximum,
                    lambda: backend.set(maximum),
                )
            return "full_once", None, backend.disable
        if bool(self._settings.get("charge_limit_enabled", False)):
            requested = self._charge_limit_requested_percent()
            return "set", requested, lambda: backend.set(requested)
        return "disable", None, backend.disable

    def _charge_limit_full_once_deadline(self) -> float | None:
        raw = self._settings.get("charge_limit_full_once_until")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        deadline = float(raw)
        return deadline if math.isfinite(deadline) and deadline > 0 else None

    def _charge_limit_full_once_available(self) -> bool:
        backend = self._charge_limit
        if not (
            self._module_enabled("chargeLimit")
            and bool(getattr(backend, "supported", False))
            and bool(self._settings.get("charge_limit_enabled", False))
        ):
            return False
        if not bool(getattr(backend, "adjustable", True)):
            return True
        _, maximum = backend.range()
        return maximum >= 100

    def _charge_limit_full_once_active(self) -> bool:
        return (
            self._charge_limit_full_once_deadline() is not None
            and self._charge_limit_full_once_available()
        )

    def _charge_limit_full_once_restore_pending(self) -> bool:
        return (
            self._charge_limit_full_once_deadline() is not None
            and bool(self._settings.get("charge_limit_full_once_restore_pending"))
        )

    def _charge_limit_full_once_lifting(self) -> bool:
        deadline = self._charge_limit_full_once_deadline()
        return (
            deadline is not None
            and deadline > time.time()
            and not self._charge_limit_full_once_restore_pending()
        )

    def _stop_charge_limit_full_once_monitor(self) -> None:
        task = getattr(self, "_charge_limit_full_once_task", None)
        self._charge_limit_full_once_task = None
        if task is None or task.done():
            return
        try:
            current = asyncio.current_task()
        except RuntimeError:
            current = None
        if task is not current:
            task.cancel()

    def _clear_charge_limit_full_once(self) -> None:
        self._settings["charge_limit_full_once_until"] = None
        self._settings["charge_limit_full_once_restore_pending"] = False
        self._charge_limit_full_once_status = "inactive"
        self._stop_charge_limit_full_once_monitor()

    def _complete_charge_limit_full_once(self, reason: str) -> None:
        self._clear_charge_limit_full_once()
        self._save()
        decky.logger.info("Full charge once finished: %s", reason)

    def _follow_system_charge_limit(self):
        backend = self._charge_limit
        chosen = self._settings.get("charge_limit_chosen")
        if chosen is None:
            chosen = bool(self._settings.get("charge_limit_enabled"))
            self._settings["charge_limit_chosen"] = chosen
            self._save()
        if chosen:
            return
        if not (backend.supported and backend.adjustable):
            return
        try:
            current = backend.get()
            low, high = backend.range()
        except Exception:  # noqa: BLE001
            return
        if not isinstance(current, int):
            return
        enabled = low <= current < high
        percent = current if enabled else self._settings.get("charge_limit_percent", 80)
        if (
            self._settings.get("charge_limit_enabled") == enabled
            and self._settings.get("charge_limit_percent") == percent
        ):
            return
        self._settings["charge_limit_enabled"] = enabled
        self._settings["charge_limit_percent"] = percent
        self._save()

    def _charge_limit_requested_percent(self) -> int:
        if self._charge_limit_full_once_lifting():
            _, maximum = self._charge_limit.range()
            return int(maximum)
        return int(self._settings.get("charge_limit_percent", 80))

    async def _finish_charge_limit_full_once(
        self,
        reason: str,
        expected_deadline: float | None = None,
    ) -> None:
        deadline = self._charge_limit_full_once_deadline()
        if deadline is None or (
            expected_deadline is not None and deadline != expected_deadline
        ):
            return
        generation = self._cancel_charge_limit_reconcile(reason)
        self._settings["charge_limit_full_once_restore_pending"] = True
        self._charge_limit_full_once_status = "pending"
        self._save()
        if not (
            self._module_enabled("chargeLimit")
            and bool(self._settings.get("charge_limit_enabled", False))
        ):
            self._clear_charge_limit_full_once()
            self._save()
            return
        previous_apply = getattr(self, "_charge_limit_last_apply", None)
        await self._apply_charge_limit_intent(generation)
        if self._charge_limit_full_once_deadline() != deadline:
            return
        last_apply = getattr(self, "_charge_limit_last_apply", None)
        restored = (
            last_apply is not previous_apply
            and isinstance(last_apply, dict)
            and last_apply.get("action") == "set"
            and bool(last_apply.get("ok"))
        )
        if restored:
            self._complete_charge_limit_full_once(reason)
            return
        self._charge_limit_full_once_status = "failed"
        self._save()
        self._start_charge_limit_full_once_monitor()

    async def _check_charge_limit_full_once(self) -> None:
        deadline = self._charge_limit_full_once_deadline()
        if deadline is None:
            return
        if self._charge_limit_full_once_restore_pending():
            await self._finish_charge_limit_full_once(
                "full_once_restore_retry",
                deadline,
            )
            return
        if deadline <= time.time():
            await self._finish_charge_limit_full_once(
                "full_once_expired",
                deadline,
            )
            return
        battery = await self._offload_call(self._battery.read)
        if self._charge_limit_full_once_deadline() != deadline:
            return
        percent = battery.get("percent") if isinstance(battery, dict) else None
        status = (
            str(battery.get("status", "")).strip().lower()
            if isinstance(battery, dict)
            else ""
        )
        numeric_percent = (
            float(percent)
            if isinstance(percent, (int, float)) and not isinstance(percent, bool)
            else None
        )
        full = numeric_percent is not None and numeric_percent >= 100
        full = full or (
            status == "full"
            and (numeric_percent is None or numeric_percent >= 99)
        )
        if full:
            await self._finish_charge_limit_full_once(
                "full_once_complete",
                deadline,
            )
            return
        if getattr(self, "_charge_limit_full_once_status", None) == "failed":
            generation = self._cancel_charge_limit_reconcile(
                "full_once_retry"
            )
            await self._apply_charge_limit_intent(generation)

    async def _charge_limit_full_once_loop(self, deadline: float) -> None:
        failures = 0
        first_check = True
        while self._charge_limit_full_once_deadline() == deadline:
            restore_pending = self._charge_limit_full_once_restore_pending()
            remaining = deadline - time.time()
            if not (first_check and restore_pending) and (
                restore_pending or remaining > 0
            ):
                await asyncio.sleep(
                    _FULL_CHARGE_ONCE_POLL_S
                    if restore_pending
                    else min(_FULL_CHARGE_ONCE_POLL_S, remaining)
                )
            first_check = False
            try:
                await self._check_charge_limit_full_once()
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                failures += 1
                if failures & (failures - 1) == 0:
                    decky.logger.warning(
                        "Full charge once battery poll failed: %s",
                        error,
                    )

    def _start_charge_limit_full_once_monitor(self) -> None:
        raw_deadline = self._settings.get("charge_limit_full_once_until")
        deadline = self._charge_limit_full_once_deadline()
        if deadline is None:
            if raw_deadline is not None:
                self._clear_charge_limit_full_once()
                self._save()
            return
        if not self._charge_limit_full_once_available():
            if (
                self._module_enabled("chargeLimit")
                and bool(self._settings.get("charge_limit_enabled", False))
                and self._charge_limit_late_probe_eligible()
            ):
                return
            self._clear_charge_limit_full_once()
            self._save()
            return
        task = getattr(self, "_charge_limit_full_once_task", None)
        if task is not None and not task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._charge_limit_full_once_loop(deadline))
        self._charge_limit_full_once_task = task

        def finished(done):
            if self._charge_limit_full_once_task is done:
                self._charge_limit_full_once_task = None
            if not done.cancelled():
                done.exception()

        task.add_done_callback(finished)

    def _apply_selected_charge_limit(self, generation=None) -> None:
        backend = self._charge_limit
        if not backend.supported:
            return
        action, requested, operation = self._charge_limit_operation_for(
            backend
        )
        if not backend.adjustable and (
            (action == "disable" and not self._settings.get("charge_limit_off_pending"))
            or (action == "set" and self._settings.get("charge_limit_chosen") is False
                and not self._charge_limit_full_once_restore_pending())
        ):
            return  # Nobody chose it in Panel: it is the system's or the BIOS's own choice.
        self._apply_charge_limit_operation(
            action,
            requested,
            operation,
            generation,
        )

    def _apply_pending_charge_limit_candidate(self, generation=None) -> None:
        candidate = getattr(self, "_charge_limit_candidate", None)
        if candidate is None:
            return
        if not self._charge_limit_apply_current(generation):
            if (
                not self._module_enabled("chargeLimit")
                and self._charge_limit_candidate is candidate
            ):
                self._charge_limit_candidate = None
            return
        try:
            if candidate is self._charge_limit:
                return
            if not getattr(candidate, "supported", False):
                return
            _, _, operation = self._charge_limit_operation_for(candidate)
            if not self._charge_limit_apply_current(generation):
                return
            applied = operation()
            if (
                applied is False
                and self._charge_limit_apply_current(generation)
            ):
                operation()
        finally:
            if (
                self._charge_limit_apply_current(generation)
                and self._charge_limit_candidate is candidate
            ):
                self._charge_limit_candidate = None

    def _charge_limit_generation_current(self, generation) -> bool:
        return (
            self._charge_limit_intent_current(generation)
            and bool(self._settings.get("charge_limit_enabled", False))
        )

    def _charge_limit_intent_current(self, generation) -> bool:
        return generation is not None and self._charge_limit_apply_current(generation)

    def _charge_limit_late_probe_eligible(self) -> bool:
        key = getattr(self._device, "key", "")
        return (
            key in _ROG_CHARGE_LIMIT_PROFILES
            or key in _STEAM_DECK_PROFILES
        )

    def _cancel_charge_limit_reconcile(
        self, reason, preserve_candidate=False, resume_current=None
    ) -> int:
        self._charge_limit_generation = int(
            getattr(self, "_charge_limit_generation", 0)
        ) + 1
        self._charge_limit_resume_current = resume_current
        if not preserve_candidate:
            self._charge_limit_candidate = None
        task = getattr(self, "_charge_limit_reconcile_task", None)
        self._charge_limit_reconcile_task = None
        if task is not None and not task.done():
            task.cancel()
        self._publish_charge_limit_reconciliation(
            self._charge_limit_generation,
            None,
            "cancelled",
            0,
            0,
            None,
            reason,
        )
        return self._charge_limit_generation

    def _publish_charge_limit_reconciliation(
        self,
        generation,
        trigger,
        status,
        checks,
        writes,
        readback,
        reason,
    ) -> None:
        self._charge_limit_reconciliation = {
            "generation": generation,
            "trigger": trigger,
            "status": status,
            "checks": checks,
            "writes": writes,
            "readback": readback,
            "reason": reason,
            "history": list(getattr(self, "_charge_limit_history", ())),
        }

    def _publish_charge_limit_handoff(self, generation, reason="module_disabled") -> None:
        self._charge_limit_candidate = None
        self._publish_charge_limit_reconciliation(
            generation,
            None,
            "idle",
            0,
            0,
            None,
            reason,
        )

    async def _drain_charge_limit_writes(self) -> None:
        # The serial barrier guarantees no PdC charge write after the handoff RPC returns.
        await self._offload_call(lambda: None)

    def _schedule_charge_limit_reconcile(self, trigger) -> None:
        generation = self._cancel_charge_limit_reconcile(
            "rescheduled", resume_current=getattr(self, "_charge_limit_resume_current", None),
        )
        active = (
            self._module_enabled("chargeLimit")
            and bool(self._settings.get("charge_limit_enabled", False))
        )
        if (
            active
            and bool(getattr(self._charge_limit, "supported", False))
            and not bool(getattr(self._charge_limit, "adjustable", True))
        ):
            self._publish_charge_limit_reconciliation(
                generation,
                trigger,
                "unverifiable",
                0,
                0,
                None,
                "fixed_threshold",
            )
            return
        eligible = (
            active
            and bool(getattr(self._charge_limit, "adjustable", True))
            and (
                bool(getattr(self._charge_limit, "supported", False))
                or self._charge_limit_late_probe_eligible()
            )
        )
        if not eligible:
            self._charge_limit_reconciliation["trigger"] = trigger
            self._charge_limit_reconciliation["status"] = "idle"
            self._charge_limit_reconciliation["reason"] = "not_applicable"
            return
        self._publish_charge_limit_reconciliation(
            generation,
            trigger,
            "scheduled",
            0,
            0,
            None,
            "verification_pending",
        )
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._charge_limit_reconciliation["status"] = "idle"
            self._charge_limit_reconciliation["reason"] = "no_event_loop"
            return
        task = loop.create_task(
            self._reconcile_charge_limit(generation, trigger)
        )
        self._charge_limit_reconcile_task = task

        def finished(done):
            if self._charge_limit_reconcile_task is done:
                self._charge_limit_reconcile_task = None
            if not done.cancelled():
                done.exception()

        task.add_done_callback(finished)

    async def _reprobe_charge_limit(
        self, generation, requested
    ) -> _ChargeLimitProbe:
        current = self._charge_limit
        candidate = await self._offload_call(
            lambda: select_charge_limit(self._device)
        )
        backend = getattr(candidate, "name", "unsupported")
        if not self._charge_limit_generation_current(generation):
            return _ChargeLimitProbe(backend, "stale")
        if not getattr(candidate, "supported", False):
            return _ChargeLimitProbe(backend, "no_candidate")
        if type(candidate) is not type(current):
            device_key = getattr(self._device, "key", "")
            allowed_late_probe = (
                type(current) is NullChargeLimit
                and (
                    (
                        device_key in _ROG_CHARGE_LIMIT_PROFILES
                        and type(candidate) is SysfsChargeLimit
                    )
                    or (
                        device_key in _STEAM_DECK_PROFILES
                        and type(candidate)
                        in (SteamDeckChargeLimit, SysfsChargeLimit)
                    )
                )
            )
            if not allowed_late_probe:
                return _ChargeLimitProbe(backend, "wrong_class")
        readback = await self._offload_call(candidate.get)
        if not self._charge_limit_generation_current(generation):
            return _ChargeLimitProbe(backend, "stale", readback)
        if readback is None:
            return _ChargeLimitProbe(backend, "unreadable")
        if readback != requested:
            pending = candidate
            self._charge_limit_candidate = pending

            try:
                def write_candidate_if_current():
                    if not self._charge_limit_generation_current(generation):
                        return None
                    return candidate.set(requested)

                applied = await self._offload_call(write_candidate_if_current)
                if not self._charge_limit_generation_current(generation):
                    return _ChargeLimitProbe(
                        backend, "stale", readback, write_attempted=True
                    )
                if not applied:
                    return _ChargeLimitProbe(
                        backend,
                        "write_rejected",
                        readback,
                        write_attempted=True,
                    )
                confirmed = await self._offload_call(candidate.get)
                if not self._charge_limit_generation_current(generation):
                    return _ChargeLimitProbe(
                        backend,
                        "stale",
                        readback,
                        confirmed,
                        write_attempted=True,
                    )
                if confirmed != requested:
                    return _ChargeLimitProbe(
                        backend,
                        "confirmation_failed",
                        readback,
                        confirmed,
                        True,
                    )
            finally:
                if (
                    self._charge_limit_intent_current(generation)
                    and self._charge_limit_candidate is pending
                ):
                    self._charge_limit_candidate = None
            result = _ChargeLimitProbe(
                backend,
                "backend_recovered",
                readback,
                confirmed,
                True,
            )
        else:
            result = _ChargeLimitProbe(
                backend,
                "matched",
                readback,
                readback,
            )
        self._charge_limit = candidate
        self._start_charge_limit_full_once_monitor()
        return result

    async def _reconcile_charge_limit(self, generation, trigger) -> None:
        if not self._charge_limit_generation_current(generation):
            return
        checks = 0
        writes = 0
        last_readback = None
        status = "confirmed"
        reason = "matched"
        started = asyncio.get_running_loop().time()
        for check, delay in enumerate(self._charge_limit_verify_delays, 1):
            remaining = started + delay - asyncio.get_running_loop().time()
            if remaining > 0:
                await asyncio.sleep(remaining)
            if not self._charge_limit_generation_current(generation):
                return
            requested = self._charge_limit_requested_percent()
            readback = await self._offload_call(self._charge_limit.get)
            if not self._charge_limit_generation_current(generation):
                return
            checks += 1
            if readback is None:
                reprobe = await self._reprobe_charge_limit(
                    generation, requested
                )
                if not self._charge_limit_generation_current(generation):
                    return
                last_readback = reprobe.observed
                if reprobe.write_attempted:
                    writes += 1
                if reprobe.ok:
                    status = (
                        "recovered"
                        if reprobe.write_attempted
                        else "confirmed"
                    )
                else:
                    status = "failed"
                reason = reprobe.reason
                event_readback = reprobe.readback
                action = reprobe.action
                ok = reprobe.ok
                backend = reprobe.backend
            else:
                last_readback = readback
                event_readback = readback
                action = "hold"
                ok = readback == requested
                backend = getattr(
                    self._charge_limit, "name", "unsupported"
                )
            if readback is not None and readback != requested:
                action = "write"
                writes += 1

                def write_if_current():
                    if not self._charge_limit_generation_current(generation):
                        return None
                    return self._charge_limit.set(requested)

                applied = await self._offload_call(write_if_current)
                if not self._charge_limit_generation_current(generation):
                    return
                last_readback = await self._offload_call(self._charge_limit.get)
                if not self._charge_limit_generation_current(generation):
                    return
                ok = bool(applied) and last_readback == requested
                status = "recovered" if ok else "failed"
                reason = "mismatch_corrected" if ok else "write_unconfirmed"
            elif readback is not None:
                status = "confirmed"
                reason = "matched"
            if self._charge_limit_full_once_active():
                if ok and self._charge_limit_full_once_restore_pending():
                    self._complete_charge_limit_full_once(
                        "full_once_restore_reconciled"
                    )
                else:
                    self._charge_limit_full_once_status = (
                        "active" if ok else "failed"
                    )
            event = {
                "trigger": trigger,
                "check": check,
                "requested": requested,
                "readback": event_readback,
                "action": action,
                "ok": ok,
                "backend": backend,
                "reason": reason,
            }
            self._charge_limit_history.append(event)
            self._publish_charge_limit_reconciliation(
                generation,
                trigger,
                status,
                checks,
                writes,
                last_readback,
                reason,
            )

    def _charge_limit_unconfirmed(self) -> bool:
        last = getattr(self, "_charge_limit_last_apply", None) or {}
        return (
            not self._charge_limit.supported
            and getattr(self._charge_limit, "name", None) == "qcom-battmgr"
            and bool(self._settings.get("charge_limit_enabled"))
            and last.get("action") == "set" and last.get("ok") is False
            and last.get("requested") == self._settings.get("charge_limit_percent")
        )

    def _charge_limit_state(self) -> dict:
        lo, hi = self._charge_limit.range()
        supported = bool(self._charge_limit.supported)
        managed = self._module_enabled("chargeLimit") and supported
        enabled = bool(self._settings.get("charge_limit_enabled", False))
        full_charge_once_active = self._charge_limit_full_once_active()
        if managed and not self._charge_limit.adjustable and not full_charge_once_active:
            capping = self._charge_limit.capping()
            enabled = enabled if capping is None else capping
        percent = (
            int(self._settings.get("charge_limit_percent", 80))
            if self._charge_limit.adjustable else self._charge_limit.fixed_percent
        )
        applied_percent = None
        if managed and enabled:
            actual = self._charge_limit.get()
            if actual is not None:
                applied_percent = actual
        firmware_mode = getattr(self._charge_limit, "active", None)
        return {
            "backend": getattr(self._charge_limit, "name", "unsupported"),
            "limit_unconfirmed": self._charge_limit_unconfirmed() and self._module_enabled("chargeLimit"),
            "firmware_mode": firmware_mode() if callable(firmware_mode) else None,
            "supported": supported,
            "adjustable": self._charge_limit.adjustable,
            "managed": managed,
            "enabled": enabled,
            "percent": percent,
            "applied_percent": applied_percent,
            "min": lo,
            "max": hi,
            "last_apply": (
                dict(self._charge_limit_last_apply)
                if getattr(self, "_charge_limit_last_apply", None) is not None
                else None
            ),
            "reconciliation": dict(self._charge_limit_reconciliation),
            "full_charge_once": {
                "available": enabled and self._charge_limit_full_once_available(),
                "active": full_charge_once_active,
                "status": (
                    getattr(
                        self,
                        "_charge_limit_full_once_status",
                        "pending",
                    )
                    if full_charge_once_active
                    else "inactive"
                ),
                "expires_at": (
                    self._charge_limit_full_once_deadline()
                    if full_charge_once_active
                    else None
                ),
            },
        }

    async def get_battery_state(self) -> dict:
        self._init()
        battery = await asyncio.to_thread(self._battery.read)
        # Single AC-online source (same one every TDP clamp uses).
        battery["ac_online"] = await asyncio.to_thread(read_on_ac)
        return {
            "battery": battery,
            # Not the serial apply executor: a slow charge_types read would
            # queue TDP, fan and CPU writes behind it.
            "charge_limit": await asyncio.to_thread(self._charge_limit_state),
        }

    def _build_cpu_frequency_control(self):
        if self._monitor_only_power_fans():
            return NullCpuFrequency("monitor_only")
        return select_cpu_frequency(
            persisted_state=self._settings.get("cpu_frequency_handoff"),
            persist_state=self._persist_cpu_frequency_state,
        )

    def _persist_cpu_frequency_state(self, state) -> None:
        previous = copy.deepcopy(self._settings.get("cpu_frequency_handoff"))
        self._settings["cpu_frequency_handoff"] = copy.deepcopy(state)
        try:
            self._save()
        except Exception:
            self._settings["cpu_frequency_handoff"] = previous
            raise

    def _cpu_intent(self) -> dict:
        profiles = getattr(self, "_cpu_profiles", None)
        if profiles is not None:
            intent = profiles.effective(getattr(self, "_current_appid", None))
            if self._frequency_managed_by_power():
                intent = {
                    **intent,
                    "frequency": {"manual": False, "min_khz": None, "max_khz": None},
                }
            return intent
        return {
            "smt": True,
            "boost": True,
            "cores": None,
            "frequency": {"manual": False, "min_khz": None, "max_khz": None},
        }

    def _on_gpd_win5(self) -> bool:
        return isinstance(getattr(self, "_cores", None), GpdWin5Cores)

    def _make_cpu_coordinator(self):
        factory = GpdWin5Coordinator if self._on_gpd_win5() else CpuCoordinator
        controls = (self._cores, self._smt, self._boost, self._cpu_frequency)
        coordinator = factory(*controls)
        coordinator._controls_identity = tuple(id(control) for control in controls)
        return coordinator

    def _ensure_cpu_coordinator(self):
        if not hasattr(self, "_cpu_frequency"):
            self._cpu_frequency = NullCpuFrequency()
        if not getattr(self._cpu_frequency, "supported", False):
            try:
                recovered = self._build_cpu_frequency_control()
            except Exception:  # noqa: BLE001
                recovered = None
            if recovered is not None and recovered.supported:
                self._cpu_frequency = recovered
                self._cpu_recovery_reapply_pending = True
        coordinator = getattr(self, "_cpu_coordinator", None)
        controls = (self._cores, self._smt, self._boost, self._cpu_frequency)
        if coordinator is None or getattr(coordinator, "_controls_identity", None) != tuple(
            id(control) for control in controls
        ):
            coordinator = self._make_cpu_coordinator()
            self._cpu_coordinator = coordinator
        return coordinator

    def _next_cpu_generation(self) -> int:
        self._cpu_generation = int(getattr(self, "_cpu_generation", 0)) + 1
        return self._cpu_generation

    def _cpu_scope_label(self) -> str:
        appid = getattr(self, "_current_appid", None)
        if appid is None:
            return "global"
        if self._cpu_profiles.is_following_global(appid):
            return "game_follow_global"
        return "game_own"

    def _record_cpu_result(self, result, trigger) -> None:
        if result.generation != getattr(self, "_cpu_generation", 0):
            return
        self._cpu_last_result = result
        history = getattr(self, "_cpu_history", None)
        if history is None:
            history = deque(maxlen=32)
            self._cpu_history = history
        event = {
            "at": round(time.monotonic(), 3),
            "trigger": trigger,
            "generation": result.generation,
            "scope": self._cpu_scope_label(),
            "ok": result.ok,
            "status": result.status,
            "error_code": result.error_code,
            "error_type": result.error_type,
            "rollback": result.rollback,
        }
        recovery = getattr(result, "recovery", None)
        if recovery:
            event["recovery"] = {
                key: recovery[key]
                for key in ("attempted", "recovered", "boost", "delay_ms", "retry_reason", "retry")
                if recovery.get(key) is not None
            }
        if recovery or (
            not result.ok and (result.error_code or "").startswith("frequency_")
        ):
            try:
                failure = self._cpu_frequency_failure_diagnostic(
                    recovery["first_failure"] if recovery
                    else self._cpu_frequency.diagnostics().get("last_failure")
                )
                if failure and (
                    recovery or result.error_code == f"frequency_{failure['reason']}"
                ):
                    event["frequency_failure"] = failure
            except Exception:  # noqa: BLE001
                pass
        history.append(event)
        log = decky.logger.info if result.ok else decky.logger.warning
        log("CPU transition %s", json.dumps(event, sort_keys=True, separators=(",", ":")))

    def _run_cpu_apply(
        self, intent, generation, enabled=None,
        preserve_frequency_ownership=False, resume_current=None,
    ):
        if self._monitor_only_power_fans():
            return CpuCoordinatorResult(
                False, "unsupported", generation,
                {"attempted": False, "ok": None}, "monitor_only",
            )
        if generation != getattr(self, "_cpu_generation", 0):
            return CpuCoordinatorResult(
                False,
                "rejected",
                generation,
                {"attempted": False, "ok": None},
                "stale_generation",
            )
        if enabled is None:
            enabled = self._module_enabled("system")
        coordinator = self._ensure_cpu_coordinator()
        self._cpu_recovery_reapply_pending = False
        scoped_args = {}
        if isinstance(coordinator, GpdWin5Coordinator):
            scoped_args["is_current"] = lambda: generation == self._cpu_generation and (
                resume_current is None or resume_current()
            )
            if not self._ensure_gpd_sleep_guard() and enabled:
                return CpuCoordinatorResult(False, "failed", generation,
                                            {"attempted": False, "ok": None}, "sleep_guard_unavailable")
        result = coordinator.apply(
            intent,
            generation,
            enabled=bool(enabled),
            eco=bool(self._settings.get("eco_enabled", False)),
            preserve_frequency_ownership=preserve_frequency_ownership,
            resume_current=resume_current,
            **scoped_args,
        )
        boost_off = bool(
            enabled and self._boost.supported and not self._boost.enabled()
            and (self._settings.get("eco_enabled") or not intent.get("boost", True))
        )
        if not isinstance(coordinator, GpdWin5Coordinator):
            self._guard_sleep_with_cpu_limited(boost_off)
        guard = getattr(self, "_sleep_core_guard", None)
        if guard is not None:
            guard.mark_boost_off(boost_off)
        return result

    def _retire_sleep_core_guard(self) -> None:
        if not getattr(self, "_passive_sleep_cleanup_pending", False):
            return
        # Older versions removed the runtime files on unload without reloading systemd.
        guard = SleepCoreGuard()
        self._passive_sleep_cleanup_pending = not guard.remove(force_reload=True)
        if self._passive_sleep_cleanup_pending:
            decky.logger.warning("Sleep core guard cleanup pending: %s", guard.last_error)

    def _ensure_gpd_sleep_guard(self):
        guard = getattr(self, "_sleep_core_guard", None)
        if guard is None:
            guard = self._sleep_core_guard = SleepCoreGuard(gpd_win5=True)
        return guard.ready or guard.ensure()

    def _guard_sleep_with_cpu_limited(self, boost_off=False) -> None:
        """Keep offline physical cores, SMT siblings or a switched off boost safe before sleep."""
        if getattr(self, "_cpu_shutdown", False):
            return
        cores = getattr(self, "_cores", None)
        smt = getattr(self, "_smt", None)
        limited = smt_off = False
        try:
            if getattr(cores, "supported", False):
                limited = cores.active() < cores.max_cores
        except Exception:  # noqa: BLE001
            pass
        try:
            if getattr(smt, "supported", False):
                smt_off = not smt.enabled()
        except Exception:  # noqa: BLE001
            pass
        if not (limited or smt_off or boost_off):
            return
        guard = getattr(self, "_sleep_core_guard", None)
        if guard is None:
            guard = SleepCoreGuard()
            self._sleep_core_guard = guard
        if not guard.ready and not guard.ensure():
            decky.logger.warning("Sleep core guard not installed: %s", guard.last_error)

    async def _apply_cpu_awaited(self, intent=None, enabled=None, trigger="rpc"):
        generation = self._next_cpu_generation()
        selected = intent if intent is not None else self._cpu_intent()
        selected = self._hold_cores_after_resume(
            selected, allow_cores=trigger == "set_cores", allow_smt=trigger == "set_smt",
        )
        if self._on_gpd_win5() and trigger in ("set_cores", "set_smt"):
            selected = {**selected, "_manual_topology": trigger.removeprefix("set_")}
        result = await self._offload_call(
            lambda: self._run_cpu_apply(selected, generation, enabled)
        )
        if generation == self._cpu_generation:
            self._cpu_managed = self._cpu_differs_from_stock(selected) or not result.ok
            self._record_cpu_result(result, trigger)
        return result

    def _may_restore_undone(self, control: str, now: float) -> bool:
        """Each repeat waits twice as long: never a writing contest with another tool."""
        last, wait = self._undone_restores.get(control, (-math.inf, 0.0))
        if now < last + wait:
            return False
        recent = now - last < 2 * _UNDONE_RETRY_MAX_S
        self._undone_restores[control] = (
            now, min(_UNDONE_RETRY_MAX_S, wait * 2) if recent else _UNDONE_RETRY_S,
        )
        return True

    def _undone_guard_ready(self, now: float) -> bool:
        """This loop can wake before the lifecycle notices a resume and starts its hold."""
        seen, slept = self._undone_suspend_time, read_suspend_time()
        self._undone_suspend_time = slept
        if slept is not None and seen is not None and slept - seen >= MIN_SUSPEND_S:
            self._undone_quiet_until = now + _RESUME_HOLD_S
        return now >= self._undone_quiet_until and not self._resume_hold_active()

    def _boost_must_stay_off(self) -> bool:
        """Steam has no control for boost, so if it comes back on the user did not ask."""
        return bool(
            not getattr(self, "_cpu_shutdown", False)
            and getattr(self._boost, "supported", False)
            and not self._cpu_intent().get("boost", True)
            and self._module_enabled("system")
            and not self._monitor_only_power_fans()
            and not self._cpu_mutation_lock.locked()
        )

    def _switch_boost_back_off(self, generation, current) -> None:
        """Only boost: applying the whole CPU profile wakes and parks cores in the middle of a game."""
        if generation == self._cpu_generation and current():
            decky.logger.info("CPU boost switched back off ok=%s", self._boost.set(False))

    def _gpu_window_to_keep(self) -> tuple[int, int] | None:
        chosen = self._gpu_profiles.clock(self._current_appid)
        if (
            not chosen.get("manual")
            or None in (chosen.get("min"), chosen.get("max"))
            or self._gpu_shutdown
            or not self._module_enabled("system")
            or self._frequency_managed_by_power()
            or not self._game_power_write_allowed()
            or self._gpu_mutation_lock.locked()
            or self._gpu_manual_inflight
        ):
            return None
        return int(chosen["min"]), int(chosen["max"])

    def _gpu_window_released(self, window) -> bool:
        """Only a GPU back in automatic: a different fixed window is someone's choice."""
        clock = self._gpu_clock
        return bool(clock.supported and window != clock.get_range() and clock.is_automatic())

    async def _restore_undone_choices(self, now: float) -> None:
        """SteamOS can switch boost back on (#749) or release the GPU (#607) behind Panel."""
        if not self._undone_guard_ready(now):
            return
        boost, window = self._boost_must_stay_off(), self._gpu_window_to_keep()
        if not boost and window is None:
            return
        boost_on, gpu_released = await self._offload_call(lambda: (
            boost and self._boost.enabled(),
            window is not None and self._gpu_window_released(window),
        ))
        if boost_on and self._boost_must_stay_off() and self._may_restore_undone("boost", now):
            if (self._cpu_intent().get("frequency") or {}).get("manual"):
                self._apply_cpu("boost_restored")  # switching boost makes the kernel forget the chosen window
            else:
                generation, current = self._cpu_generation, self._resume_work_current()
                await self._offload_call(lambda: self._switch_boost_back_off(generation, current))
        if (
            gpu_released
            and self._gpu_window_to_keep() == window
            and self._may_restore_undone("gpu", now)
        ):
            self._apply_gpu_clock()

    async def _release_cpu_controls(self, trigger) -> bool:
        self._init()
        if self._monitor_only_power_fans():
            return True
        result = None
        async with self._cpu_mutation_lock:
            for attempt in range(1, 4):
                result = await self._apply_cpu_awaited(
                    enabled=False,
                    trigger=f"{trigger}-{attempt}",
                )
                recovery_pending = (
                    self._settings.get("cpu_frequency_handoff") is not None
                    and not self._cpu_frequency.supported
                )
                if result.ok and not recovery_pending:
                    return True
        decky.logger.error(
            "CPU handoff failed after retries trigger=%s error=%s",
            trigger,
            getattr(result, "error_code", None),
        )
        return False

    def _release_cpu_controls_sync(
        self, trigger, preserve_frequency_ownership=False
    ) -> bool:
        self._init()
        if self._monitor_only_power_fans():
            return True
        if self._cpu_left_to_others():
            return True
        result = None
        for attempt in range(1, 4):
            generation = self._next_cpu_generation()
            result = self._run_cpu_apply(
                self._cpu_intent(), generation, enabled=False,
                preserve_frequency_ownership=preserve_frequency_ownership,
            )
            self._record_cpu_result(result, f"{trigger}-{attempt}")
            recovery_pending = (
                self._settings.get("cpu_frequency_handoff") is not None
                and not self._cpu_frequency.supported
            )
            if result.ok and not recovery_pending:
                self._cpu_managed = False
                return True
        decky.logger.error(
            "CPU handoff failed after retries trigger=%s error=%s",
            trigger,
            getattr(result, "error_code", None),
        )
        return False

    def _cpu_differs_from_stock(self, intent) -> bool:
        if self._settings.get("cpu_frequency_handoff") is not None:
            return True
        return self._module_enabled("system") and (
            bool(self._settings.get("eco_enabled"))
            or not intent.get("smt", True)
            or not intent.get("boost", True)
            or intent.get("cores") is not None
            or bool((intent.get("frequency") or {}).get("manual"))
        )

    @property
    def _cpu_managed(self) -> bool:
        """Kept on disk: a Panel that was killed still has its own limits to lift."""
        return self._settings.get("cpu_managed") is True

    @_cpu_managed.setter
    def _cpu_managed(self, managed) -> None:
        if self._cpu_managed != bool(managed):
            self._settings["cpu_managed"] = bool(managed)
            try:
                self._save()
            except OSError as error:  # a full disk must not stop a release halfway
                decky.logger.warning("CPU ownership not saved: %s", type(error).__name__)

    def _cpu_left_to_others(self) -> bool:
        """With TDP control off or yielded and the CPU settings as shipped there is nothing of the
        user's to restore, and writing full SMT/boost would undo another tool's choice."""
        return not (
            (self._tdp_control_on() and not self._tdp_yielded)
            or self._cpu_managed
            or self._cpu_differs_from_stock(self._cpu_intent())
        )

    def _apply_cpu(self, trigger="reapply") -> None:
        if self._monitor_only_power_fans() or getattr(self, "_cpu_shutdown", False):
            return
        if self._cpu_left_to_others():
            return
        generation = self._next_cpu_generation()
        current = self._resume_work_current()
        intent = self._hold_cores_after_resume(self._cpu_intent())
        holder = {}
        differs = self._cpu_differs_from_stock(intent)
        self._cpu_managed = differs or self._cpu_managed

        def apply():
            if current():
                holder["result"] = self._run_cpu_apply(intent, generation, resume_current=current)

        def record():
            result = holder.get("result")
            if result is not None and current():
                if generation == self._cpu_generation:
                    self._cpu_managed = differs or not result.ok
                self._record_cpu_result(result, trigger)

        self._offload(apply, done=record)

    def _clear_eco(self) -> None:
        """Manual control taken → exit download mode and restore the normal TDP/boost
        state. Brightness is NOT touched here (FE-only; the persistent controller
        stops driving it and the user keeps whatever they set)."""
        self._eco_request_generation = getattr(self, "_eco_request_generation", 0) + 1
        if self._settings.get("eco_enabled"):
            self._settings["eco_enabled"] = False
            self._save()
            self._reapply_all()

    def _eco_state(self) -> dict:
        return {
            "enabled": bool(self._settings.get("eco_enabled", False)),
            "tdp_min_w": self._limits().min_w,
            "tdp_unit": getattr(self._tdp_backend, "unit", "W"),
            "affects_tdp": self._tdp_backend.supported and (
                self._tdp_control_on() if self._capped_ryzenadj_max() is not None
                else not self._monitor_only_power_fans()
            ),
            "affects_boost": not self._monitor_only_power_fans() and self._boost.supported,
            # The brightness % to wake back to (pre-eco snapshot).
            "wake_brightness": int(self._settings.get("eco_brightness", 40)),
            "screen_off": self._screen_sleep.supported,
            "screen_asleep": self._screen_sleep.asleep,
            "input_idle_s": self._eco_input_idle(),
        }

    def _eco_input_idle(self) -> int | None:
        """Seconds without raw input, or None while this watch cannot vouch for the gamepad."""
        task = self._eco_watch_task
        if task is None or task.done():
            return None
        idle = int(time.monotonic() - self._eco_input_at)
        return idle if idle < _ECO_SILENCE_CHECK_S or self._eco_hears_gamepad else None

    async def get_eco_state(self) -> dict:
        self._init()
        self._screen_lease_at = time.monotonic()
        if not self._screen_sleep.supported:
            await asyncio.to_thread(self._screen_sleep.probe)
        if self._settings.get("eco_enabled"):
            self._start_eco_watch()
        return self._eco_state()

    async def set_eco_screen(self, asleep: bool) -> dict:
        """Download mode's panel power, only while download mode is on. A sleep that cannot be
        confirmed is undone so the panel never stays dark unproven."""
        self._init()
        if asleep and not self._settings.get("eco_enabled"):
            return {"ok": False, "asleep": self._screen_sleep.asleep}
        self._screen_lease_at = time.monotonic()
        ok = await self._apply_screen(bool(asleep), "frontend")
        if asleep and not ok:
            await self._apply_screen(False, "sleep_unconfirmed")
        return {"ok": ok, "asleep": self._screen_sleep.asleep}

    async def _apply_screen(self, asleep: bool, reason: str, source: str | None = None) -> bool:
        """The latest request wins, so a wake arriving while a sleep is in flight is never lost."""
        self._screen_want = asleep
        async with self._screen_lock:
            want, screen = self._screen_want, self._screen_sleep
            ok = True
            if want != screen.asleep:
                ok = await asyncio.to_thread(screen.set, want)
                diary = journal.active
                if diary is not None:
                    diary.write("INFO" if ok else "WARNING", "display",
                                "screen_sleep" if want else "screen_wake", ok=ok, reason=reason,
                                detail=screen.detail, **({"source": source} if source else {}))
            return ok and want == asleep

    def _start_eco_watch(self) -> None:
        if self._eco_watch_task is None or self._eco_watch_task.done():
            self._eco_input_at = time.monotonic()
            self._eco_watch_task = asyncio.create_task(self._eco_watch())

    async def _eco_watch(self) -> None:
        """Lights the panel on the first raw input and tells the frontend at once; idleness is
        Steam's call (it reads every control, this watch may not). Also the panel's way back
        when download mode ends or Steam's UI stops renewing the lease, retrying failed wakes."""
        watch, screen = self._input_wake, self._screen_sleep
        opened_at = reported_at = float("-inf")
        check_gamepads = False
        reported: dict[str, int] = {}
        try:
            while True:
                eco = bool(self._settings.get("eco_enabled"))
                if screen.asleep and (not eco or time.monotonic() - self._screen_lease_at > _SCREEN_LEASE_S):
                    if not await self._apply_screen(False, "lease_expired" if eco else "eco_disabled"):
                        await asyncio.sleep(_SCREEN_WAKE_RETRY_S)
                    continue
                if not eco:
                    return
                if time.monotonic() - opened_at >= _ECO_RESCAN_S:
                    # Controllers come and go (Bluetooth, docks, Steam recreating nodes).
                    await asyncio.to_thread(watch.open)
                    opened_at = time.monotonic()
                    check_gamepads = True
                source = await asyncio.to_thread(watch.wait, _ECO_INPUT_POLL_S)
                if check_gamepads:
                    # Once the controllers just found had a chance to send something.
                    check_gamepads = False
                    self._eco_hears_gamepad = (
                        source is None
                        and time.monotonic() - self._eco_input_at >= _ECO_SILENCE_CHECK_S
                        and await asyncio.to_thread(watch.hears_gamepad)
                    )
                if source is None:
                    continue
                self._eco_input_at = time.monotonic()
                woke = screen.asleep
                if woke:
                    await self._apply_screen(False, "input", source)
                if woke or time.monotonic() - reported_at >= _ECO_INPUT_REPORT_S:
                    reported_at = time.monotonic()
                    reported[source] = reported.get(source, 0) + 1
                    try:
                        await _emit_to_frontend(_ECO_INPUT_EVENT)
                    except Exception:  # noqa: BLE001 - the frontend still has Steam's signal
                        pass
        finally:
            diary = journal.active
            if reported and diary is not None:
                try:
                    # As values, not keys: report redaction only cleans values.
                    diary.write("INFO", "eco", "input_sources",
                                reported=[{"source": name, "count": count} for name, count in reported.items()])
                except Exception:  # noqa: BLE001
                    pass
            await asyncio.to_thread(watch.close)

    async def _eco_performance_readback(self) -> dict:
        try:
            return await asyncio.wait_for(asyncio.to_thread(pulse.performance_sample), timeout=0.5)
        except Exception as error:  # noqa: BLE001
            return {"error": type(error).__name__}

    async def set_eco(self, enabled: bool, current_brightness: int) -> dict:
        """Toggle download mode. On enable, snapshot the current brightness (to wake
        back to) and apply the override (TDP min + boost off) via _reapply_all; on
        disable, drop the override and re-apply the normal profile/boost."""
        self._init()
        # Snapshot the wake brightness only if it's a real reading (> 0). The FE may
        # pass 0 while brightness is still loading; storing 0 would restore the screen
        # to black on exit (unrecoverable from the card). Keep the previous value then.
        if enabled and int(current_brightness) > 0:
            self._settings["eco_brightness"] = int(current_brightness)
        self._note_tdp_choice()
        diary = journal.active
        generation = getattr(self, "_eco_request_generation", 0) + 1
        self._eco_request_generation = generation
        before_enabled = bool(self._settings.get("eco_enabled", False))
        before = await self._eco_performance_readback() if diary is not None else None
        if generation != self._eco_request_generation:
            return self._eco_state()
        self._settings["eco_enabled"] = bool(enabled)
        self._save()
        self._tdp_yielded = False
        self._reapply_all()
        if enabled:
            self._start_eco_watch()
        else:
            await self._apply_screen(False, "eco_disabled")
        await self._drain_offloaded()
        if diary is not None:
            after = await self._eco_performance_readback()
            try:
                diary.write("INFO", "eco", "transition_readback", before_enabled=before_enabled,
                            enabled=bool(self._settings.get("eco_enabled", False)),
                            before=before, after=after)
            except Exception:  # noqa: BLE001
                pass
        return self._eco_state()

    # ---- HUD (MangoHud overlay) --------------------------------------------
    def _detect_hud(self) -> dict:
        sessions = (
            mangohud_detect.detect_sessions(
                home=self._hud_home,
                uid=self._hud_owner[0],
            )
            if self._hud_owner is not None
            else ()
        )
        supported = tuple(
            session
            for session in sessions
            if session.presets_supported
            and self._trusted_hud_path(session.presets_path) is not None
        )
        paths = {self._trusted_hud_path(session.presets_path) for session in supported}
        paths.discard(None)
        ambiguous = len(paths) > 1
        presets_path = (
            next(iter(paths))
            if len(paths) == 1
            else mangohud_detect.presets_path({}, self._hud_home)
        )
        return {
            "running": bool(sessions),
            "supported": bool(supported) and not ambiguous,
            "presetsPath": presets_path,
            "sessions": supported,
            "ambiguous": ambiguous,
        }

    def _trusted_hud_path(self, path):
        if not isinstance(path, str) or not path:
            return None
        home = os.path.realpath(self._hud_home)
        candidate = os.path.realpath(path)
        try:
            if os.path.commonpath((home, candidate)) != home or candidate == home:
                return None
        except ValueError:
            return None
        return candidate

    def _remember_hud_path(self, path) -> None:
        safe_path = self._trusted_hud_path(path)
        if path is not None and safe_path is None:
            raise OSError("MangoHud presets path is outside the trusted user home")
        previous = self._settings.get("hud_managed_path")
        if previous == safe_path:
            self._hud_managed_path = safe_path
            return
        self._settings["hud_managed_path"] = safe_path
        try:
            self._save()
        except Exception as exc:
            self._settings["hud_managed_path"] = previous
            raise OSError("Could not persist the managed MangoHud presets path") from exc
        self._hud_managed_path = safe_path

    def _hud_model(self) -> dict:
        """The HUD model the running game applies: its own, or the global one."""
        return self._hud.effective(self._current_appid)

    def _hud_unavailable_metrics(self) -> tuple:
        """MangoHud rows that would read a constant 0 W on this machine: Intel handhelds have
        no GPU power sensor, and their CPU power needs the root-only RAPL counter. Generic
        and desktop hosts may carry a discrete GPU MangoHud does read, so they keep both."""
        device = self._device
        if getattr(device, "vendor", "amd") != "intel" or getattr(device, "is_generic", False) \
                or getattr(device, "key", "") == "desktop_pc":
            return ()
        if rapl_user_readable():
            return ("gpu_power",)
        return ("gpu_power", "cpu_power")

    def _hud_state(self, *, cap=None, model=None) -> dict:
        cap = self._detect_hud() if cap is None else cap
        model = self._hud_model() if model is None else model
        capability = (
            "ambiguous" if cap.get("ambiguous")
            else "ready" if cap["supported"]
            else "unsupported" if cap["running"]
            else "inactive"
        )
        if cap.get("ambiguous"):
            apply_status = "ambiguous"
        elif not model["enabled"]:
            apply_status = (
                self._hud_apply_status
                if self._hud_apply_status in ("conflict", "failed", "pending")
                else "disabled"
            )
        elif capability == "inactive":
            apply_status = "pending"
        elif capability == "unsupported":
            apply_status = "unavailable"
        else:
            apply_status = self._hud_apply_status or "pending"
        return {
            "capability": capability,
            "applyStatus": apply_status,
            "conflict": (
                {
                    "path": self._hud_conflict["path"],
                    "expectedHash": self._hud_conflict["expectedHash"],
                    "actualHash": self._hud_conflict["actualHash"],
                }
                if self._hud_conflict is not None
                else None
            ),
            "model": model,
            "values": dict(self._pdc_preview_values),
            "unavailableMetrics": list(self._hud_unavailable_metrics()),
            "appid": self._current_appid,
            "followsGlobal": self._hud.is_following_global(self._current_appid),
            "hasGameProfile": (
                self._current_appid is not None
                and self._hud.has_game(self._current_appid)
            ),
        }

    def _record_hud_conflict(self, path, conflict) -> None:
        safe_path = self._trusted_hud_path(path)
        shown_path = (
            os.path.relpath(safe_path, self._hud_home)
            if safe_path is not None
            else "presets.conf"
        )
        self._hud_conflict = {
            "managedPath": safe_path,
            "path": shown_path,
            "reason": conflict.reason,
            "expectedHash": conflict.expected_hash,
            "actualHash": conflict.actual_hash,
        }
        self._hud_apply_status = "conflict"

    def _request_hud_reload(self, snapshot, *, reset_backoff, confirm=True) -> bool:
        snapshot = tuple(snapshot)
        if reset_backoff:
            self._hud_reload_attempt = 0
        elif self._hud_reload_attempt >= _HUD_RELOAD_MAX_ATTEMPTS:
            self._hud_reload_pending = ()
            self._hud_reload_retry_at = 0.0
            return False
        result = reload_sessions(
            snapshot,
            observe=(
                confirm
                and not self._hud_shutdown
                and _monotonic() >= self._hud_observe_after
            ),
            via_proc_cwd=self._hud_reload_via_proc_cwd,
        )
        self._note_hud_delivery(getattr(result, "delivery", "unknown"))
        pending = set(result.pending)
        self._hud_reload_pending = tuple(
            session
            for session in snapshot
            if (session.pid, session.starttime) in pending
            and mangohud_detect.session_alive(session)
        )
        complete = (
            bool(snapshot)
            and not self._hud_reload_pending
            and len(result.requested) == len(snapshot)
        )
        if complete:
            self._hud_reload_attempt = 0
            self._hud_reload_retry_at = 0.0
            return True
        if self._hud_reload_pending:
            delays = (1.0, 2.0, 4.0)
            self._hud_reload_attempt += 1
            if self._hud_reload_attempt >= _HUD_RELOAD_MAX_ATTEMPTS:
                self._hud_reload_pending = ()
                self._hud_reload_retry_at = 0.0
            else:
                delay = delays[min(self._hud_reload_attempt - 1, len(delays) - 1)]
                self._hud_reload_retry_at = _monotonic() + delay
        return False

    def _note_hud_delivery(self, delivery) -> None:
        if delivery == "unknown":
            return
        previous = self._hud_last_delivery
        self._hud_last_delivery = delivery
        if delivery == "observed_proc_cwd":
            self._hud_reload_via_proc_cwd = True
        elif delivery == "observed":
            self._hud_reload_via_proc_cwd = False
        if delivery != "unobserved":
            if previous == "unobserved":
                decky.logger.info("HUD reload delivery recovered: %s", delivery)
            return
        self._hud_unobserved_reloads += 1
        # Stop paying the confirmation wait on every publish; check again later.
        self._hud_observe_after = _monotonic() + _HUD_UNOBSERVED_BACKOFF_S
        if previous != "unobserved":
            decky.logger.warning(
                "HUD reload delivery: %s",
                json.dumps({
                    "delivery": delivery,
                    "unobserved": self._hud_unobserved_reloads,
                    "sessions": len(self._hud_sessions),
                }),
            )

    def _reload_mangoapp(self, sessions=None, *, confirm=True) -> bool:
        snapshot = tuple(self._hud_sessions if sessions is None else sessions)
        return self._request_hud_reload(snapshot, reset_backoff=True, confirm=confirm)

    def _retry_pending_hud_reload(self) -> bool:
        if not self._hud_reload_pending:
            return True
        if _monotonic() < self._hud_reload_retry_at:
            return False
        return self._request_hud_reload(
            self._hud_reload_pending,
            reset_backoff=False,
            confirm=False,
        )

    def _apply_hud(self, *, cap=None, model=None, replace_conflict=False) -> None:
        """Reflect the saved model to presets.conf (Steam reads it per overlay level).
        pdc plugin-state metrics are baked into their `custom_text` line as
        "<label> <value>": Steam's mangoapp does not run `exec` commands (only the label
        would show), so we bake a value snapshot here (it refreshes on re-apply / the
        auto loop, then reloaded through mangohudctl). We never write Steam's own live
        config. When off: clear presets.conf. No-op when the overlay isn't supported."""
        cap = self._detect_hud() if cap is None else cap
        model = self._hud_model() if model is None else model
        if not model["enabled"]:
            managed_path = self._hud_managed_path or cap["presetsPath"]
            self._hud_power_source = None
            self._pdc_presets_path = None
            self._pdc_active_ids = []
            self._pdc_written = {}
            self._pdc_preview_values = {}
            try:
                cleared = clear_presets(
                    managed_path,
                    owner=self._hud_owner,
                    trusted_root=self._hud_home,
                    raise_conflict=True,
                )
            except mangohud_ownership.HudOwnershipConflict as conflict:
                self._record_hud_conflict(managed_path, conflict)
                return
            if not cleared:
                self._hud_apply_status = "failed"
                return
            self._hud_conflict = None
            try:
                self._remember_hud_path(None)
            except OSError:
                self._hud_apply_status = "failed"
                return
            if (
                cap["supported"]
                and cap["running"]
                and not self._reload_mangoapp(cap["sessions"], confirm=False)
            ):
                self._hud_apply_status = "pending"
            else:
                self._hud_apply_status = "disabled"
            self._hud_sessions = ()
            return
        if not cap["supported"]:
            self._pdc_active_ids = []
            self._pdc_preview_values = {}
            self._hud_apply_status = (
                "ambiguous"
                if cap.get("ambiguous")
                else "pending" if not cap["running"] else "unavailable"
            )
            return
        if not all(
            mangohud_detect.session_alive(session)
            for session in cap["sessions"]
        ):
            self._pdc_active_ids = []
            self._pdc_preview_values = {}
            self._hud_apply_status = "pending"
            return
        # Cache the presets path + active ids for the auto loop's re-bake (no /proc rescan).
        if (
            self._hud_managed_path is not None
            and self._hud_managed_path != cap["presetsPath"]
        ):
            try:
                cleared = clear_presets(
                    self._hud_managed_path,
                    owner=self._hud_owner,
                    trusted_root=self._hud_home,
                    raise_conflict=True,
                )
            except mangohud_ownership.HudOwnershipConflict as conflict:
                self._record_hud_conflict(self._hud_managed_path, conflict)
                return
            if not cleared:
                self._hud_apply_status = "failed"
                return
            try:
                self._remember_hud_path(None)
            except OSError:
                self._hud_apply_status = "failed"
                return
        self._pdc_presets_path = cap["presetsPath"]
        self._hud_sessions = tuple(cap["sessions"])
        self._pdc_locale = model.get("locale", "es")
        self._pdc_active_ids = mangohud_config.enabled_pdc_ids(model)
        if "pdc_power" not in self._pdc_active_ids:
            self._hud_power_source = None
        values = self._pdc_values()
        self._pdc_preview_values = values
        try:
            apply_hud(
                model,
                cap["presetsPath"],
                values,
                owner=self._hud_owner,
                replace_conflict=replace_conflict,
                trusted_root=self._hud_home,
                omit=self._hud_unavailable_metrics(),
            )
        except mangohud_ownership.HudOwnershipConflict as conflict:
            self._record_hud_conflict(cap["presetsPath"], conflict)
            return
        except OSError:
            self._pdc_written = {}
            self._hud_apply_status = "failed"
            return
        try:
            self._remember_hud_path(cap["presetsPath"])
        except OSError:
            clear_presets(
                cap["presetsPath"],
                owner=self._hud_owner,
                trusted_root=self._hud_home,
            )
            self._pdc_written = {}
            self._hud_apply_status = "failed"
            return
        self._pdc_written = values
        self._hud_last_publish_at = _monotonic()
        self._hud_conflict = None
        if self._reload_mangoapp(cap["sessions"]):
            self._hud_apply_status = "reload_requested"
        else:
            self._hud_apply_status = "written"

    # ---- HUD plugin-state metrics (pdc_*, baked into custom_text) -----------
    def _read_pdc_sources(self) -> dict:
        """Pre-read the sysfs-backed sources the active pdc metrics need (power, fans,
        battery, charge limit, GPU clock). Called off the event loop by the auto tick so
        the periodic refresh never blocks it; only reads what the shown metrics require."""
        active = set(self._pdc_active_ids)
        src = {}

        def observed(reader, confirmed):
            try:
                value = reader()
                is_confirmed = bool(confirmed(value))
            except Exception:  # noqa: BLE001
                return TimedValue(None, _monotonic(), False)
            return TimedValue(value, _monotonic(), is_confirmed)

        if "pdc_power" in active:
            src["power"] = observed(
                self._hud_package_power,
                lambda value: isinstance(value.get("watts"), (int, float)),
            )
        if "pdc_fan_rpm" in active:
            src["fans"] = observed(
                self._read_fans,
                lambda value: any(
                    isinstance(fan.get("rpm"), (int, float))
                    for fan in value.get("fans", [])
                ),
            )
        if active & _HUD_BATTERY_METRICS:
            src["battery"] = observed(
                self._battery.read,
                lambda value: bool(value.get("present")),
            )
        if "pdc_charge" in active:
            src["charge"] = observed(
                self._charge_limit_state,
                lambda value: (
                    not value.get("enabled")
                    or isinstance(value.get("applied_percent"), (int, float))
                ),
            )
        if "pdc_gpu_clock" in active:
            src["gpu_clock"] = observed(
                self._gpu_clock_state,
                lambda value: (
                    not value.get("manual")
                    or (
                        isinstance(value.get("applied_min"), (int, float))
                        and isinstance(value.get("applied_max"), (int, float))
                    )
                ),
            )
        if "pdc_tdp" in active and self._tdp_supported():
            if getattr(self._tdp_backend, "blocking", False):
                observation = self._tdp_observation
                src["tdp"] = TimedValue(
                    observation,
                    self._tdp_observation_at,
                    bool(observation.readable),
                )
            else:
                src["tdp"] = observed(
                    self._observe_tdp_sync,
                    lambda value: bool(value.readable),
                )
        return src

    def _primary_applied_w(self, observation):
        backend = self._tdp_observation_backend()
        primary = (
            observation.surfaces.get(backend.name, {})
            if getattr(observation, "readable", False)
            else {}
        )
        reading = primary.get(getattr(backend, "primary_rail", "pl1"))
        return self._confirmed_watts(reading)

    def _confirmed_watts(self, reading):
        """Unknown as well where the firmware ignores the watts: there they read back as written."""
        if reading is None or getattr(self._tdp_observation_backend(), "ignores_watts", False):
            return None
        return reading.applied_w

    def _hud_v2_framegen(self, app: int) -> dict | None:
        """The frame generator Panel runs in the focused game, for the HUD's multiplier and base FPS pieces.

        Mako reports what its running process applies; lsfg-vk only has the saved profile. Never creates the upscaler
        service: without it there is no Panel frame generation to describe. Cached for 2 s per game."""
        cached = getattr(self, "_hud_v2_framegen_cache", None)
        now = time.monotonic()
        if cached and cached[0] == app and now - cached[1] < 2:
            return cached[2]
        result = None
        service = getattr(self, "_upscaler_service", None)
        if service is not None and app:
            try:
                # Resolving a game's Mako owner reads shortcuts.vdf: only for a game that has a Mako profile at all.
                runtime = service.mako_runtime(str(app)) if service.mako_has_profile(str(app)) else {}
                applied = runtime.get("applied") or {}
                if runtime.get("observed") and runtime.get("active") and applied.get("frame_generation_enabled"):
                    model = applied.get("frame_generation_model")
                    lsfg = applied.get("lsfg_model")
                    name = "MAKO FG" if model == "mako-fg" else "LSFG 4.0" if lsfg == "lsfg-4.0" else "LSFG 3.1"
                    multiplier = applied.get("multiplier")
                    # Adaptive Mako changes the multiplier on the fly and does not publish it: name the model only.
                    fixed = not applied.get("adaptive") and type(multiplier) in (int, float)
                    result = {"model": name, "multiplier": int(multiplier) if fixed else None}
                else:
                    lsfg = service.lsfg.status()
                    profile = (lsfg.get("profiles") or {}).get(str(app))
                    # Only Panel's own lsfg-vk with its DLL there (Steam on the lsfg-vk branch) generates for the profile.
                    if lsfg.get("installed") and lsfg.get("dll") and isinstance(profile, dict) and type(profile.get("multiplier")) is int:
                        # LSFG 4.0 needs lsfg-vk 2.1 and a DLL that carries it; otherwise lsfg-vk falls back to 3.1.
                        lsfg4 = profile.get("model") == "lsfg-4.0" and lsfg.get("lsfg4") and lsfg_supports_model(lsfg.get("version"))
                        result = {"model": "LSFG 4.0" if lsfg4 else "LSFG 3.1", "multiplier": profile["multiplier"]}
            except Exception:  # noqa: BLE001 — the HUD draws a dash rather than failing its whole snapshot
                result = None
        self._hud_v2_framegen_cache = (app, now, result)
        return result

    def _hud_v2_tdp_capable(self) -> bool:
        return bool(self._tdp_supported())

    def _hud_v2_has_gamescope(self) -> bool:
        """Positive answers are kept per set of gamescope sockets (a restart can bring a newer protocol); a miss is probed again."""
        found = tuple(gamescope_perf_sockets("/"))
        cached = getattr(self, "_hud_v2_gamescope_probe", None)
        if cached is not None and cached[0] == found and cached[1]:
            return True
        supported = bool(found) and gamescope_supports_perf_stats("/")
        self._hud_v2_gamescope_probe = (found, supported)
        return supported

    def _hud_v2_sensors(self, wanted: set) -> dict:
        """Live readings for the overlay; runs on a worker thread and reads only what is shown."""
        out: dict = {}

        def attempt(fn):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass

        if wanted & {"cpu_temp", "gpu_temp", "fan"}:
            def fans():
                state = self._read_fans()
                out["cpu_temp"], out["gpu_temp"] = extract_apu_shared_temps(state)
                rpms = [f["rpm"] for f in state.get("fans") or [] if f.get("rpm") is not None]
                out["fan"] = max(rpms) if rpms else None
            attempt(fans)
        if "gpu_load" in wanted:
            attempt(lambda: out.__setitem__("gpu_load", self._power_reader.read_gpu_busy()))
        if "power" in wanted:
            attempt(lambda: out.__setitem__("power", self._hud_package_power().get("watts")))
        if "battery_temp" in wanted:
            attempt(lambda: out.__setitem__("battery_temp", self._battery.read_temperature_c()))
        if wanted & {"battery", "battery_time", "battery_power", "battery_compact"}:
            def battery():
                state = self._battery.read()
                out["battery"] = state.get("percent")
                out["battery_compact"] = state.get("percent")
                out["battery_status"] = state.get("status")
                watts = state.get("power_now_w")
                out["battery_power"] = abs(watts) if watts is not None else None
                out["battery_time"] = state.get("eta_seconds")
            attempt(battery)
        if "cpu_load" in wanted:
            def cpu():
                with open("/proc/stat") as handle, self._hud_v2_cpu_lock:
                    load, self._hud_v2_cpu_prev = hud_v2_sensors.cpu_load(
                        getattr(self, "_hud_v2_cpu_prev", None), handle.read()
                    )
                out["cpu_load"] = load
            attempt(cpu)
        if "ram" in wanted:
            def ram():
                with open("/proc/meminfo") as handle:
                    out["ram"] = hud_v2_sensors.ram_used_gib(handle.read())
            attempt(ram)
        if "vram" in wanted:
            def vram():
                for path in sorted(glob.glob("/sys/class/drm/card*/device/mem_info_vram_used")):
                    out["vram"] = hud_v2_sensors.vram_used_gib(os.path.dirname(path))
                    return
            attempt(vram)
        if "tdp" in wanted and self._tdp_supported():
            def tdp():
                if getattr(self._tdp_backend, "blocking", False):
                    fresh = _monotonic() - self._tdp_observation_at <= 10.0
                    observation = self._tdp_observation if fresh else None
                else:
                    observation = self._observe_tdp_sync()
                out["tdp"] = self._primary_applied_w(observation) if observation is not None else None
            attempt(tdp)
        return out

    def _fresh_pdc_source(self, extras, key, fallback):
        if key not in extras:
            return fallback()
        sample = extras[key]
        if not isinstance(sample, TimedValue):
            return sample
        value = fresh_value(
            sample,
            _monotonic(),
            _HUD_OBSERVATION_MAX_AGE_S,
        )
        return {} if value is None else value

    def _hud_package_power(self) -> dict:
        reading = self._power_reader.read()
        if isinstance(reading.get("watts"), (int, float)):
            self._hud_power_source = "amdgpu"
            return reading
        watts = self._rapl_power.read()
        self._hud_power_source = "rapl" if watts is not None else None
        return {**reading, "watts": watts}

    def _pdc_snapshot(self, active_ids, extras=None) -> dict:
        """Gather the live plugin state the active pdc metrics need. Only computes what
        the shown metrics require; the sysfs-backed sources come pre-read in `extras`
        (falling back to a direct read for the one-off seed). Honest: unavailable sources
        stay None and format to a dash."""
        extras = extras or {}
        appid = self._current_appid
        snap = {}
        if self._tdp_supported():
            if "pdc_eco" in active_ids:
                snap["eco"] = bool(self._settings.get("eco_enabled"))
            if "pdc_tdp" in active_ids:
                snap["auto"] = (
                    self._auto_tdp_supported()
                    and self._tdp_profiles.auto_tdp(appid)
                )
                observation = self._fresh_pdc_source(
                    extras,
                    "tdp",
                    lambda: None,
                )
                snap["applied"] = self._primary_applied_w(observation)
                snap["tdp_unit"] = getattr(self._tdp_backend, "unit", "W")
                if self._gpu_level_available():
                    snap["gpu_level"] = self._tdp_backend.applied_split_gpu_level
            if "pdc_auto_tdp" in active_ids:
                snap["auto_tdp"] = (
                    self._auto_tdp_supported()
                    and self._tdp_profiles.auto_tdp(appid)
                )
            if "pdc_tdp_learn" in active_ids:
                snap["learn"] = self._tdp_learned_info(appid)
        if self._fan_ctrl.supported and "pdc_fan" in active_ids:
            prof = self._fan_curves.effective(appid)
            snap["fan_mode"] = prof.get("split_preset") if prof.get("split") else prof.get("preset")
            snap["fan_confirmed"] = self._fan_apply_confirmed
            snap["fan_learning"] = (self._fan_curves.is_adaptive(appid)
                                    and not self._fan_suggestion(appid)["available"])
        if "pdc_fan_rpm" in active_ids:
            fans = self._fresh_pdc_source(extras, "fans", self._read_fans)
            snap["fan_rpms"] = [
                f.get("rpm") for f in fans.get("fans", []) if f.get("rpm") is not None
            ]
        if "pdc_profile" in active_ids:
            snap["appid"] = appid
            snap["profile_name"] = self._current_game_name if appid is not None else None
        if "pdc_power" in active_ids:
            power = self._fresh_pdc_source(
                extras,
                "power",
                self._hud_package_power,
            )
            snap["watts"] = power.get("watts")
        if "pdc_charge" in active_ids:
            cl = self._fresh_pdc_source(
                extras,
                "charge",
                self._charge_limit_state,
            )
            snap["charge_supported"] = bool(cl.get("supported"))
            snap["charge_enabled"] = bool(cl.get("enabled"))
            snap["charge_confirmed"] = isinstance(
                cl.get("applied_percent"),
                (int, float),
            )
            snap["charge_percent"] = cl.get("applied_percent")
        if _HUD_BATTERY_METRICS.intersection(active_ids):
            bat = self._fresh_pdc_source(
                extras,
                "battery",
                self._battery.read,
            )
            snap["bat_health"] = bat.get("health_percent")
            snap["bat_status"] = bat.get("status")
            snap["bat_watts"] = bat.get("power_now_w")
            snap["bat_eta_s"] = bat.get("eta_seconds")
        if "pdc_smt" in active_ids:
            snap["smt_supported"] = self._smt.supported
            snap["smt_on"] = self._smt.enabled() if self._smt.supported else None
        if "pdc_boost" in active_ids:
            snap["boost_supported"] = self._boost.supported
            snap["boost_on"] = self._boost.enabled() if self._boost.supported else None
        if "pdc_cores" in active_ids:
            snap["cores_active"] = self._cores.active() if self._cores.supported else None
            snap["cores_max"] = self._cores.max_cores
        if "pdc_gpu_clock" in active_ids:
            gc = self._fresh_pdc_source(
                extras,
                "gpu_clock",
                self._gpu_clock_state,
            )
            snap["gpu_clock_supported"] = bool(gc.get("supported"))
            snap["gpu_clock_manual"] = bool(gc.get("manual"))
            snap["gpu_clock_min"] = gc.get("applied_min")
            snap["gpu_clock_max"] = gc.get("applied_max")
            snap["gpu_clock_confirmed"] = (
                isinstance(gc.get("applied_min"), (int, float))
                and isinstance(gc.get("applied_max"), (int, float))
            )
        if "pdc_model" in active_ids:
            snap["model_name"] = self._device.display_name
        return snap

    def _pdc_values(self, extras=None) -> dict:
        """The baked value string for each active pdc metric (id -> value; the label is
        emitted separately in config.py). Reads the sysfs sources it needs (or reuses a
        pre-read `extras`); honest dash for anything unavailable. Empty when no pdc
        metric is shown."""
        active = self._pdc_active_ids
        if not active:
            return {}
        if extras is None:
            extras = self._read_pdc_sources()
        snap = self._pdc_snapshot(active, extras)
        return {
            mid: mangohud_pdc.render(mid, snap, self._pdc_locale)
            or mangohud_pdc.DASH
            for mid in active
        }

    def _hud_redetect_due(self) -> bool:
        return (
            self._hud_apply_status == "pending"
            and _monotonic() >= self._hud_redetect_at
        )

    def _hud_session_check_due(self) -> bool:
        return bool(self._hud_sessions) and _monotonic() >= self._hud_redetect_at

    def _hud_sessions_restarted(self) -> bool:
        # A restarted mangoapp (Bazzite restarts it around games) may read another presets file: follow it
        # whatever the HUD shows, not only when it carries Panel's own metrics.
        if not self._hud_session_check_due():
            return False
        if self._hud_sessions_gone():
            return True
        self._hud_redetect_at = _monotonic() + _HUD_REDETECT_S
        return False

    def _hud_sessions_gone(self) -> bool:
        return bool(self._hud_sessions) and not any(
            mangohud_detect.session_alive(session) for session in self._hud_sessions
        )

    def _redetect_hud_sessions(self) -> bool:
        """Find a mangoapp that started after the last apply (late session start or a
        restarted mangoapp) and re-apply to it. Returns True when a re-apply ran."""
        self._hud_redetect_at = _monotonic() + _HUD_REDETECT_S
        model = self._hud_model()
        if not model["enabled"]:
            return False
        self._hud_redetect_count += 1
        cap = self._detect_hud()
        if not cap["supported"]:
            return False
        self._apply_hud(cap=cap, model=model)
        if self._hud_apply_status == "reload_requested":
            self._hud_redetect_recovered += 1
            decky.logger.info(
                "HUD reattached to mangoapp: %s",
                json.dumps({
                    "status": self._hud_apply_status,
                    "sessions": len(self._hud_sessions),
                    "attempts": self._hud_redetect_count,
                }),
            )
        return True

    def _hud_values_due(self, values, now) -> bool:
        elapsed = now - self._hud_last_publish_at
        changed = {
            metric_id
            for metric_id in set(values) | set(self._pdc_written)
            if values.get(metric_id) != self._pdc_written.get(metric_id)
        }
        appeared = any(
            self._pdc_written.get(metric_id) in (None, mangohud_pdc.DASH)
            for metric_id in changed
        )
        if changed - _HUD_SENSOR_METRICS or appeared:
            return elapsed >= _MIN_HUD_REFRESH_S
        return elapsed >= _MIN_HUD_SENSOR_REFRESH_S

    def _refresh_pdc_metrics_sync(self) -> None:
        if self._hud_redetect_due() and self._redetect_hud_sessions():
            return
        if self._hud_reload_pending:
            self._hud_apply_status = (
                "reload_requested"
                if self._retry_pending_hud_reload()
                else "written"
            )
        if self._hud_sessions_restarted() and self._redetect_hud_sessions():
            return
        if not self._pdc_active_ids or not self._pdc_presets_path:
            return
        extras = self._read_pdc_sources()
        values = self._pdc_values(extras)
        if values == self._pdc_written:
            return
        now = _monotonic()
        if not self._hud_values_due(values, now):
            return
        model = self._hud_model()
        if model["enabled"]:
            self._pdc_preview_values = values
            try:
                apply_hud(
                    model,
                    self._pdc_presets_path,
                    values,
                    owner=self._hud_owner,
                    trusted_root=self._hud_home,
                    omit=self._hud_unavailable_metrics(),
                )
            except mangohud_ownership.HudOwnershipConflict as conflict:
                self._record_hud_conflict(self._pdc_presets_path, conflict)
                return
            except OSError:
                self._hud_apply_status = "failed"
                raise
            self._hud_value_publish_count += 1
            if self._reload_mangoapp():
                self._pdc_written = values
                self._hud_last_publish_at = now
                self._hud_apply_status = "reload_requested"
            else:
                self._pdc_written = values
                self._hud_last_publish_at = now
                self._hud_apply_status = "written"

    async def _refresh_pdc_metrics(self) -> None:
        """Refresh changed pdc values through the isolated HUD worker."""
        if (
            not self._hud_reload_pending
            and (not self._pdc_active_ids or not self._pdc_presets_path)
        ):
            return
        if self._hud_shutdown:
            return
        future = self._hud_coordinator.submit_latest(
            self._hud_generation,
            self._refresh_pdc_metrics_sync,
        )
        try:
            await asyncio.wrap_future(future, loop=asyncio.get_running_loop())
        except (HudClosed, HudStale):
            if not self._hud_shutdown:
                raise

    def _finish_offered_pdc_refresh(self, future) -> None:
        try:
            future.result()
        except (FutureCancelledError, HudClosed, HudStale):
            return
        except Exception as error:  # noqa: BLE001
            if not self._pdc_refresh_failed:
                decky.logger.warning(
                    "HUD metric refresh failed: %s",
                    type(error).__name__,
                )
            self._pdc_refresh_failed = True
            return
        if self._pdc_refresh_failed:
            decky.logger.info("HUD metric refresh recovered")
        self._pdc_refresh_failed = False

    def _offer_pdc_refresh(self) -> None:
        if (
            self._hud_shutdown
            or (
                not self._hud_reload_pending
                and not self._hud_redetect_due()
                and not self._hud_session_check_due()
                and (not self._pdc_active_ids or not self._pdc_presets_path)
            )
        ):
            return
        future = self._hud_coordinator.submit_latest(
            self._hud_generation,
            self._refresh_pdc_metrics_sync,
        )
        future.add_done_callback(self._finish_offered_pdc_refresh)

    async def _hud_call(self, fn):
        if self._hud_shutdown or getattr(self, "_shutting_down", False):
            raise RuntimeError("plugin_shutting_down")
        future = self._hud_coordinator.call(self._hud_generation, fn)
        try:
            return await asyncio.wrap_future(
                future,
                loop=asyncio.get_running_loop(),
            )
        except (HudClosed, HudStale) as error:
            raise RuntimeError("plugin_shutting_down") from error

    def _schedule_hud_apply(self) -> None:
        if self._hud_shutdown:
            return
        self._hud_coordinator.submit_latest(
            self._hud_generation,
            self._apply_hud,
        )

    def _pixel_runtime(self) -> PixelRuntime:
        runtime = getattr(self, "_pixel", None)
        if runtime is not None:
            return runtime
        with _PIXEL_BUILD_LOCK:
            runtime = getattr(self, "_pixel", None)
            if runtime is not None:
                return runtime
            self._init()
            runtime = PixelRuntime(
                settings_dir=decky.DECKY_PLUGIN_SETTINGS_DIR,
                device_key=getattr(getattr(self, "_device", None), "key", None),
                user_home=_user_home(),
                user=getattr(decky, "DECKY_USER", None) or "deck",
                log=_accessories_journal,
                context_source=self._pixel_context,
            )
            self._pixel = runtime
        return runtime

    def _pixel_context(self) -> dict:
        appid = getattr(self, "_current_appid", None)
        game = None
        if appid:
            game = {"appid": appid, "name": getattr(self, "_current_game_name", None),
                    "started_at": self._pixel_game_started(appid)}
        readings: dict = {}
        perf = getattr(self, "_gamescope_perf", None)
        fps = perf.fps() if perf is not None and self._pixel_runtime().wants_fps(playing=bool(appid)) else None
        if fps is not None:
            readings["fps"] = fps
        reader = getattr(self, "_fan_reader", None)
        if reader is not None:
            try:
                rpms = reader.fan_rpms()
            except Exception:  # noqa: BLE001
                rpms = None
            if rpms:
                readings["fan_rpm"] = max(rpms)
        return {"game": game, "metrics": readings}

    async def retry_accessory_probe(self) -> dict:
        return await self._pixel_call(self._pixel_runtime().retry_probe)

    async def pause_jsaux_app(self) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().pause_official_app)

    async def list_accessory_drawings(self) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().list_drawings)

    async def load_accessory_drawing(self, drawing_id) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().load_drawing, str(drawing_id))

    async def save_accessory_drawing(self, drawing) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().save_drawing, dict(drawing or {}))

    async def delete_accessory_drawing(self, drawing_id) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().delete_drawing, str(drawing_id))

    async def read_accessory_image(self, path) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().read_image, str(path))

    async def search_accessory_cities(self, query, language="es") -> dict:
        return await asyncio.to_thread(self._pixel_runtime().search_cities, str(query or "")[:60], str(language or "es")[:5])

    async def locate_accessory_city(self) -> dict:
        result = await asyncio.to_thread(self._pixel_runtime().locate_city)
        _accessories_journal("INFO", "locate_city", found=result.get("city") is not None)
        return result

    def _pixel_game_started(self, appid) -> int | None:
        since = getattr(self, "_current_appid_at", None)
        cached = getattr(self, "_pixel_started", None)
        if cached and cached[0] == (appid, since):
            return cached[1]
        started = round(time.time() - (time.monotonic() - since)) if since is not None else None
        self._pixel_started = ((appid, since), started)
        return started

    async def accessory_event(self, name, data=None) -> bool:
        return await asyncio.to_thread(self._pixel_runtime().notify, str(name), dict(data) if isinstance(data, dict) else None)

    def _start_pixel_fps_keeper(self) -> None:
        async def keep() -> None:
            wanted = False
            while not getattr(self, "_shutting_down", False):
                now_wanted = self._pixel_runtime().wants_fps(playing=bool(getattr(self, "_current_appid", None)))
                if now_wanted:
                    self._pixel_fps_at = time.monotonic()
                elif wanted:
                    self._pixel_fps_at = None
                if now_wanted or wanted:
                    await self._apply_stats_reader()
                wanted = now_wanted
                await asyncio.sleep(3)

        self._pixel_fps_task = asyncio.create_task(keep())

    async def _pixel_call(self, fn, *args) -> dict:
        try:
            return {"ok": True, **await asyncio.to_thread(fn, *args)}
        except ValueError as error:
            return {"ok": False, "error": str(error)}

    async def get_accessories_state(self) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().state)

    async def _accessories_report_state(self) -> dict:
        """The panel's state for logs and reports: no shared scene catalog, and the weather city
        reduced to whether one is set, since it is where the user lives."""
        state = await self.get_accessories_state()

        def private(options):
            if not isinstance(options, dict) or "city" not in options:
                return options
            return {**options, "city": bool(options.get("city"))}

        return {key: private(value) if key in ("options", "game_options", "shown_options") else value
                for key, value in state.items() if key != "catalog"}

    async def set_accessory_scene(self, scene_id, options=None) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_scene, str(scene_id), dict(options or {}))

    async def set_accessory_language(self, language) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_language, str(language or ""))

    async def set_accessory_brightness(self, percent) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_brightness, int(percent))

    async def set_accessory_game_scene(self, scene_id=None, options=None) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_game_scene, str(scene_id) if scene_id else None,
                                      dict(options) if isinstance(options, dict) else None)

    async def set_accessory_alerts(self, prefs) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_alerts, dict(prefs or {}))

    async def set_accessory_on_suspend(self, mode) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_on_suspend, str(mode))

    async def accessory_suspend(self) -> dict:
        return await self._pixel_call(self._pixel_runtime().suspend)

    async def accessory_resume(self) -> dict:
        return await self._pixel_call(self._pixel_runtime().resume)

    async def compose_accessory_layout(self, layout, place=None) -> dict:
        return await self._pixel_call(self._pixel_runtime().compose, dict(layout or {}),
                                      place if isinstance(place, int) else None)

    async def get_accessory_stickers(self) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().sticker_book)

    async def get_accessory_pet(self) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().pet_state)

    async def accessory_pet_action(self, kind) -> dict:
        try:
            return {"ok": True, **await asyncio.to_thread(self._pixel_runtime().pet_action, str(kind))}
        except ValueError as error:
            _accessories_journal("WARNING", "pet_action_rejected", error=str(error))
            return {"ok": False, "error": str(error)}

    async def rename_accessory_pet(self, name) -> dict:
        return await asyncio.to_thread(self._pixel_runtime().rename_pet, str(name or ""))

    async def set_accessory_night(self, night) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_night, dict(night or {}))

    async def set_accessory_power(self, on) -> dict:
        return await self._pixel_call(self._pixel_runtime().set_power, bool(on))

    async def preview_accessory_scene(self, scene_id, options=None) -> dict:
        return await self._pixel_call(self._pixel_runtime().preview, str(scene_id), dict(options or {}))

    async def _stop_pixel(self) -> None:
        task = getattr(self, "_pixel_fps_task", None)
        if task is not None:
            task.cancel()
        runtime = getattr(self, "_pixel", None)
        if runtime is not None:
            await asyncio.to_thread(runtime.stop)

    async def get_hud_state(self) -> dict:
        self._init()
        def refresh_pending_state():
            model = self._hud_model()
            if model["enabled"] and self._hud_apply_status in (
                "pending",
                "unavailable",
                "ambiguous",
            ):
                cap = self._detect_hud()
                if cap["supported"]:
                    self._apply_hud(cap=cap, model=model)
                return self._hud_state(cap=cap, model=model)
            return self._hud_state(model=model)

        return await self._hud_call(refresh_pending_state)

    def _apply_hud_state(self, model) -> dict:
        cap = self._detect_hud()
        self._apply_hud(cap=cap, model=model)
        return self._hud_state(cap=cap, model=model)

    def _save_apply_hud_state(self, model, scope="global", appid=None) -> dict:
        self._hud.set_model(scope, appid, model)
        return self._apply_hud_state(self._hud_model())

    def _hud_scope_is_current(self, scope, appid, context_appid) -> bool:
        return self._scope_context_is_current(scope, appid, context_appid)

    async def set_hud_config(
        self, model: dict, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        def save():
            if self._is_late_own_hud_edit(scope, appid):
                # The user edited this game's own HUD and the game closed before
                # the debounced write landed: keep the edit, apply nothing.
                self._hud.set_model("game", appid, model)
                return self._hud_state()
            if not self._hud_scope_is_current(scope, appid, context_appid):
                return self._hud_state()
            return self._save_apply_hud_state(model, scope, appid)
        return await self._hud_call(save)

    def _is_late_own_hud_edit(self, scope, appid) -> bool:
        return (
            scope == "game"
            and appid is not None
            and str(appid) != self._current_appid
            and self._hud.has_game(str(appid))
            and not self._hud.is_following_global(str(appid))
        )

    async def set_hud_enabled(self, enabled: bool) -> dict:
        """Turn the HUD of the scope the running game applies on or off."""
        self._init()
        def save_apply_state():
            model = self._hud_model()
            model["enabled"] = bool(enabled)
            own = not self._hud.is_following_global(self._current_appid)
            return self._save_apply_hud_state(
                model, "game" if own else "global", self._current_appid if own else None
            )
        return await self._hud_call(save_apply_state)

    async def reset_hud(
        self, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        def reset():
            if not self._hud_scope_is_current(scope, appid, context_appid):
                return self._hud_state()
            return self._save_apply_hud_state(
                mangohud_config.DEFAULT_MODEL, scope, appid
            )
        return await self._hud_call(reset)

    async def set_hud_follow_global(
        self, follow: bool, appid, context_appid=_RPC_CONTEXT_UNSET
    ) -> dict:
        """Toggle a game between its own HUD and the global one, keeping its stored
        model. Seeds from global the first time it uses its own."""
        self._init()
        def toggle():
            if appid is None or not self._hud_scope_is_current("game", appid, context_appid):
                return self._hud_state()
            self._hud.set_follow(str(appid), bool(follow))
            return self._apply_hud_state(self._hud_model())
        return await self._hud_call(toggle)

    async def list_hud_games(self) -> list:
        """Games that apply their own HUD (for the "HUD" badge in Parámetros)."""
        self._init()
        return await self._hud_call(lambda: sorted(self._hud.own_hud_games()))

    async def reload_hud(self) -> dict:
        """Re-bake presets.conf now with fresh pdc values and reload mangoapp."""
        self._init()
        return await self._hud_call(
            lambda: self._apply_hud_state(self._hud_model())
        )

    def _resolve_hud_conflict_sync(self, action) -> dict:
        if action not in ("keep_external", "use_pdc"):
            raise ValueError("Unknown HUD conflict action")
        conflict = self._hud_conflict
        if conflict is None or conflict["managedPath"] is None:
            return self._hud_state()
        path = conflict["managedPath"]
        if action == "keep_external":
            model = self._hud.disable_all()
            mangohud_ownership.relinquish_managed(
                path,
                trusted_root=self._hud_home,
            )
            self._remember_hud_path(None)
            self._pdc_presets_path = None
            self._hud_sessions = ()
            self._hud_reload_pending = ()
            self._pdc_active_ids = []
            self._pdc_written = {}
            self._pdc_preview_values = {}
            self._hud_conflict = None
            self._hud_apply_status = "disabled"
            return self._hud_state(model=self._hud_model())

        cap = self._detect_hud()
        if not cap["supported"] or cap["presetsPath"] != path:
            self._hud_apply_status = (
                "ambiguous" if cap.get("ambiguous") else "pending"
            )
            return self._hud_state(cap=cap)
        model = self._hud_model()
        self._apply_hud(cap=cap, model=model, replace_conflict=True)
        return self._hud_state(cap=cap, model=model)

    async def resolve_hud_conflict(self, action: str) -> dict:
        self._init()
        return await self._hud_call(
            lambda: self._resolve_hud_conflict_sync(action)
        )

    def _cpu_state(self) -> dict:
        self._ensure_cpu_coordinator()
        if (
            getattr(self, "_cpu_recovery_reapply_pending", False)
            and not getattr(self, "_cpu_shutdown", False)
        ):
            self._cpu_recovery_reapply_pending = False
            self._apply_cpu()
        info = self._cpu_info
        monitor_only = self._monitor_only_power_fans()
        if monitor_only:
            topology = self._cores.topology()
        else:
            topology = {
                "cores": self._cores.max_cores if self._on_gpd_win5() else info["cores"],
                "active_cores": self._cores.active() if self._cores.supported else None,
            }
        frequency_profile = self._cpu_profiles.effective(self._current_appid)["frequency"]
        try:
            frequency_diagnostics = self._cpu_frequency.diagnostics()
        except Exception:  # noqa: BLE001
            frequency_diagnostics = {
                "supported": False,
                "reason": "diagnostics_failed",
                "policy_state": [],
            }
        frequency_range = self._cpu_frequency.get_range()
        policy_state = frequency_diagnostics.get("policy_state") or []
        applied_minimum = min(
            (row["applied_min_khz"] for row in policy_state if row.get("applied_min_khz") is not None),
            default=None,
        )
        applied_maximum = max(
            (row["applied_max_khz"] for row in policy_state if row.get("applied_max_khz") is not None),
            default=None,
        )
        last_result = getattr(self, "_cpu_last_result", None)
        frequency_status = (
            "unsupported"
            if not self._cpu_frequency.supported
            else last_result.status if last_result is not None
            else "configured" if frequency_profile["manual"]
            else "automatic"
        )
        return {
            # Real silicon name (same source as get_device) so the CpuCard and the
            # DeviceHeader never show two different CPU names on the same screen.
            "chip": self._chip or self._device.chip,
            "threads": info["threads"],
            "base_khz": info["base_khz"],
            "max_khz": info["max_khz"],
            "smt": {"supported": not monitor_only and self._smt.supported,
                    "enabled": self._smt.enabled()},
            "boost": {"supported": not monitor_only and self._boost.supported,
                      "enabled": self._boost.enabled()},
            # Active physical cores (None max = feature unavailable on this device).
            "cores_supported": self._cores.supported,
            "max_cores": self._cores.max_cores,
            **topology,
            "frequency": {
                "supported": self._cpu_frequency.supported,
                "managed_by_power": self._frequency_managed_by_power(),
                "backend": frequency_diagnostics.get("backend", "unsupported"),
                "manual": bool(frequency_profile["manual"]),
                "range_min_khz": frequency_range[0] if frequency_range else None,
                "range_max_khz": frequency_range[1] if frequency_range else None,
                "requested_min_khz": frequency_profile.get("min_khz"),
                "requested_max_khz": frequency_profile.get("max_khz"),
                "applied_min_khz": applied_minimum,
                "applied_max_khz": applied_maximum,
                "status": frequency_status,
                "reason": (
                    last_result.error_code
                    if last_result is not None and not last_result.ok
                    else frequency_diagnostics.get("reason")
                ),
                "epoch": frequency_diagnostics.get("epoch", 0),
                "policy_state": policy_state,
            },
            "follows_global": self._cpu_profiles.is_following_global(self._current_appid),
            "has_game_profile": (self._current_appid is not None
                                 and self._cpu_profiles.has_game(self._current_appid)),
        }

    async def get_cpu_state(self) -> dict:
        self._init()
        return self._cpu_state()

    def _cpu_profile_candidate(self, scope, appid) -> dict:
        if scope == "global":
            source = self._cpu_profiles.effective(None)
        elif scope == "game" and appid is not None:
            appid = str(appid)
            source = self._cpu_profiles.game_profile(appid) or self._cpu_profiles.effective(None)
        else:
            raise ValueError("invalid CPU profile scope")
        return {
            **source,
            "frequency": dict(source["frequency"]),
        }

    def _scope_context_is_current(self, scope, appid, context_appid) -> bool:
        if context_appid is not _RPC_CONTEXT_UNSET:
            context = str(context_appid) if context_appid is not None else None
            if context != self._current_appid:
                self._journal_ignored("stale_game_context", scope=scope, appid=appid,
                                      context=context, current=self._current_appid)
                return False
        current = scope == "global" or (
            scope == "game"
            and appid is not None
            and str(appid) == self._current_appid
        )
        if not current:
            self._journal_ignored("scope_not_current", scope=scope, appid=appid,
                                  current=self._current_appid)
        return current

    def _journal_ignored(self, reason: str, **fields) -> None:
        diary = journal.active
        if diary is None:
            return
        caller = sys._getframe(2).f_code.co_name
        if caller.startswith("_"):
            caller = sys._getframe(3).f_code.co_name
        diary.write("WARNING", "rpc", "ignored", call=caller, reason=reason, **fields)

    def _game_session_tracker(self):
        tracker = getattr(self, "_game_sessions", None)
        if tracker is not None:
            return tracker
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="game-session")
        self._game_session_executor = executor

        def service_call(name, default):
            def call(*args):
                service = getattr(self, "_upscaler_service", None)
                return getattr(service, name)(*args) if service is not None else default
            return call

        def probe(appid):
            return upscaler_game_session.process_summary(
                game_force_close.process_table(), appid, game_force_close.game_tree)

        def emit(record):
            decky.logger.info("GAME_SESSION %s", json.dumps(record, sort_keys=True, separators=(",", ":"), default=str))
            _upscalers_journal("INFO", "game_session", **record)
            service = getattr(self, "_upscaler_service", None)
            if service is not None:
                try:
                    service.session_outcome(record)
                except Exception as error:  # noqa: BLE001 — a mark never hides the session
                    decky.logger.warning("Session outcome failed: %s", type(error).__name__)

        def submit(job):
            try:
                executor.submit(job)
            except RuntimeError:
                pass

        def submit_later(delay, job):
            timer = threading.Timer(delay, lambda: submit(job))
            timer.daemon = True
            timer.start()
            return timer

        tracker = upscaler_game_session.GameSessions(
            injections=service_call("session_injections", None), runtime=service_call("session_mako_runtime", {}),
            probe=probe, emit=emit, submit=submit, submit_later=submit_later,
            on_start=service_call("session_started", None),
            on_launch=service_call("session_launch_config", None),
            resolve=service_call("session_live_appid", None), log_cursor=service_call("session_lsfg_cursor", None),
            log_window=service_call("session_lsfg_window", {"status": "service_unavailable"}))
        self._game_sessions = tracker
        return tracker

    def _track_game_session(self, previous, current, launch=False) -> None:
        try:
            inbox = self._health_inbox
            self._game_session_tracker().transition(previous, current, launch, signal=inbox.post if inbox else None)
        except Exception as error:  # noqa: BLE001 — diagnostics never break a game context change
            decky.logger.warning("Game session tracking failed: %s", type(error).__name__)

    def _set_current_appid(self, appid, launch=False) -> None:
        current = str(appid) if appid is not None else None
        if current == getattr(self, "_current_appid", None):
            return
        self._clear_game_power_reset()
        stats = getattr(self, "_gamescope_stats", None)
        if stats is not None:
            stats.clear()
        ownership = getattr(self, "_power_ownership", None)
        if ownership is not None:
            was_observed = ownership.state()["observed"]
            if was_observed:
                ownership.observe(current, "unknown")
            else:
                ownership.set_context(current)
            self._advance_tdp_generation()
        previous = getattr(self, "_current_appid", None)
        self._game_power_peak = {}
        self._current_appid = current
        self._current_appid_at = time.monotonic()
        if (previous is None) != (current is None):
            self._health_signal("entered" if current is not None else "left", "game_context")
        self._track_game_session(previous, current, launch)
        if getattr(self, "_auto_controller", None) is not None:
            self._reset_auto_session("context_changed")
        self._next_gpu_generation()

    def _cpu_scope_is_current(
        self, scope, appid, context_appid=_RPC_CONTEXT_UNSET
    ) -> bool:
        return (not self._monitor_only_power_fans()
                and self._scope_context_is_current(scope, appid, context_appid))

    def _exit_eco_for_cpu(self) -> None:
        self._eco_request_generation = getattr(self, "_eco_request_generation", 0) + 1
        if self._settings.get("eco_enabled"):
            self._settings["eco_enabled"] = False
            self._save()
            self._schedule_tdp_apply("eco-exit-cpu")

    async def _rollback_cpu_store_failure(
        self, previous_intent, previous_data, error, trigger
    ) -> None:
        self._cpu_profiles._data = previous_data
        rollback = await self._apply_cpu_awaited(
            previous_intent,
            trigger=f"{trigger}_rollback",
        )
        failure = CpuCoordinatorResult(
            False,
            "failed" if rollback.ok else "partial",
            rollback.generation,
            {"attempted": True, "ok": rollback.ok},
            "store_write_failed" if rollback.ok else "store_write_failed_rollback_failed",
            type(error).__name__,
            rollback.frequency_status,
        )
        self._record_cpu_result(failure, trigger)

    async def _set_gpd_topology(self, field, value, scope, appid):
        intent = self._cpu_profile_candidate(scope, appid)
        previous_data = copy.deepcopy(self._cpu_profiles._data)

        def persist():
            setter = self._cpu_profiles.set_cores if field == "cores" else self._cpu_profiles.set_smt
            try:
                setter(scope, value, appid=appid)
            except Exception:
                self._cpu_profiles._data = previous_data
                raise

        self._exit_eco_for_cpu()
        await self._apply_cpu_awaited(
            {**intent, field: value, "_persist_topology": persist}, trigger=f"set_{field}"
        )

    async def set_active_cores(
        self, count: int, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._cpu_shutdown:
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if not self._cpu_scope_is_current(scope, appid, context_appid):
                return self._cpu_state()
            if self._on_gpd_win5():
                await self._set_gpd_topology("cores", int(count), scope, appid)
                return self._cpu_state()
            self._cpu_profiles.set_cores(scope, int(count), appid=appid)
            intent = self._cpu_profile_candidate(scope, appid)
            self._exit_eco_for_cpu()
            await self._apply_cpu_awaited(intent, trigger="set_cores")
        return self._cpu_state()

    async def set_cpu_follow_global(self, follow: bool, appid) -> dict:
        """Toggle a game between its own CPU controls and following the
        global ones, keeping its stored values (never deletes). Seeds from global on use-own."""
        self._init()
        if self._cpu_shutdown:
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if appid is not None:
                appid = str(appid)
                if not self._cpu_scope_is_current("game", appid):
                    return self._cpu_state()
                previous_intent = copy.deepcopy(
                    self._cpu_profiles.effective(appid)
                )
                previous_data = copy.deepcopy(self._cpu_profiles._data)
                candidate = (
                    self._cpu_profiles.effective(None)
                    if follow
                    else self._cpu_profiles.game_profile(appid) or self._cpu_profiles.effective(None)
                )
                result = await self._apply_cpu_awaited(candidate, trigger="scope_change")
                if result.ok and result.generation == self._cpu_generation:
                    try:
                        if not follow and not self._cpu_profiles.has_game(appid):
                            self._cpu_profiles.create_game_from_global(appid)
                        else:
                            self._cpu_profiles.set_follow_global(appid, bool(follow))
                    except Exception as error:  # noqa: BLE001
                        await self._rollback_cpu_store_failure(
                            previous_intent,
                            previous_data,
                            error,
                            "scope_change_store",
                        )
        return self._cpu_state()

    async def set_cpu_frequency(
        self, min_khz: int, max_khz: int, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._cpu_shutdown or self._frequency_managed_by_power():
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if not self._cpu_scope_is_current(scope, appid, context_appid):
                return self._cpu_state()
            intent = self._cpu_profile_candidate(scope, appid)
            previous_intent = copy.deepcopy(intent)
            previous_data = copy.deepcopy(self._cpu_profiles._data)
            frequency = {
                "manual": True,
                "min_khz": int(min_khz),
                "max_khz": int(max_khz),
            }
            intent["frequency"] = frequency
            self._exit_eco_for_cpu()
            result = await self._apply_cpu_awaited(intent, trigger="set_frequency")
            if result.ok and result.generation == self._cpu_generation:
                try:
                    self._cpu_profiles.set_frequency(
                        scope, frequency["min_khz"], frequency["max_khz"], appid=appid
                    )
                except Exception as error:  # noqa: BLE001
                    await self._rollback_cpu_store_failure(
                        previous_intent,
                        previous_data,
                        error,
                        "set_frequency_store",
                    )
        return self._cpu_state()

    async def set_cpu_frequency_auto(
        self, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._cpu_shutdown:
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if not self._cpu_scope_is_current(scope, appid, context_appid):
                return self._cpu_state()
            intent = self._cpu_profile_candidate(scope, appid)
            previous_intent = copy.deepcopy(intent)
            previous_data = copy.deepcopy(self._cpu_profiles._data)
            intent["frequency"] = {
                "manual": False,
                "min_khz": None,
                "max_khz": None,
            }
            result = await self._apply_cpu_awaited(intent, trigger="set_frequency_auto")
            if result.ok and result.generation == self._cpu_generation:
                try:
                    self._cpu_profiles.set_frequency_auto(scope, appid=appid)
                except Exception as error:  # noqa: BLE001
                    await self._rollback_cpu_store_failure(
                        previous_intent,
                        previous_data,
                        error,
                        "set_frequency_auto_store",
                    )
        return self._cpu_state()

    def _gpu_scope_label(self, appid=None) -> str:
        current = self._current_appid if appid is None else appid
        if current is None:
            return "global"
        if self._gpu_profiles.is_following_global(current):
            return "game_follow_global"
        return "game_own"

    def _next_gpu_generation(self) -> int:
        self._gpu_generation = int(getattr(self, "_gpu_generation", 0)) + 1
        return self._gpu_generation

    def _run_gpu_clock(
        self, requested, *, auto=False, generation=None,
        preserve_ownership=False, letting_go=False,
    ) -> dict:
        generation = (
            self._next_gpu_generation()
            if generation is None
            else int(generation)
        )
        error_code = None
        error_type = None
        marker_acquired = False
        previous_applied = None
        try:
            steam_owned = letting_go and self._steam_owns_game_power()
            if not steam_owned and not self._game_power_write_allowed():
                ok = False
                error_code = "game_power_owner"
            elif generation != self._gpu_generation:
                ok = False
                error_code = "stale_context"
            elif not self._gpu_clock.supported:
                ok = False
                error_code = "unsupported"
            elif auto:
                # A window Steam set for its game is not Panel's to lift.
                ok = (steam_owned and not self._gpu_window_is_panels()) or bool(self._gpu_clock.set_auto())
                if not ok:
                    error_code = "write_rejected"
                    if not self._settings.get("gpu_handoff_pending") and not self._gpu_clock.is_automatic():
                        self._settings["gpu_handoff_pending"] = True
                        self._save()
                elif not preserve_ownership:
                    self._settings["gpu_handoff_pending"] = False
                    try:
                        self._save()
                    except Exception as exc:  # noqa: BLE001
                        self._settings["gpu_handoff_pending"] = True
                        ok = False
                        error_code = "handoff_marker_clear_failed"
                        error_type = type(exc).__name__
            else:
                lo, hi = int(requested["min_mhz"]), int(requested["max_mhz"])
                previous_applied = self._gpu_clock.get()
                if not self._settings.get("gpu_handoff_pending"):
                    self._settings["gpu_handoff_pending"] = True
                    try:
                        self._save()
                        marker_acquired = True
                    except Exception as exc:  # noqa: BLE001
                        self._settings["gpu_handoff_pending"] = False
                        ok = False
                        error_code = "handoff_marker_persist_failed"
                        error_type = type(exc).__name__
                if error_code is None:
                    wrote = bool(self._gpu_clock.set(lo, hi))
                    applied = self._gpu_clock.get()
                    ok = wrote and applied == (lo, hi)
                    if ok:
                        self._gpu_window_written = lo, hi
                    if not wrote:
                        error_code = "write_rejected"
                    elif applied != (lo, hi):
                        error_code = "readback_mismatch"
        except Exception as exc:  # noqa: BLE001
            ok = False
            error_code = "exception"
            error_type = type(exc).__name__
        try:
            applied = self._gpu_clock.get()
        except Exception:  # noqa: BLE001
            applied = None
        if not auto and not ok and marker_acquired and applied == previous_applied:
            self._settings["gpu_handoff_pending"] = False
            try:
                self._save()
            except Exception as exc:  # noqa: BLE001
                self._settings["gpu_handoff_pending"] = True
                error_code = "handoff_marker_clear_failed"
                error_type = type(exc).__name__
        return {
            "generation": generation,
            "requested": requested,
            "applied": (
                {"min_mhz": int(applied[0]), "max_mhz": int(applied[1])}
                if applied else None
            ),
            "ok": ok,
            "status": "applied" if ok else ("unsupported" if error_code == "unsupported" else "rejected"),
            "error_code": error_code,
            "error_type": error_type,
            "preserve_ownership": bool(preserve_ownership),
        }

    def _record_gpu_clock_transition(self, result, trigger, scope=None) -> None:
        if result["generation"] != getattr(self, "_gpu_generation", 0):
            return
        self._gpu_last_result = dict(result)
        if result["ok"] and result.get("preserve_ownership"):
            self._gpu_owned = True
        elif result["ok"]:
            self._gpu_owned = result["requested"].get("mode") == "manual"
        elif self._settings.get("gpu_handoff_pending"):
            self._gpu_owned = True
        if not result["ok"]:
            self._gpu_last_failure = dict(result)
        event = {
            "at": round(time.monotonic(), 3),
            "trigger": trigger,
            "generation": result["generation"],
            "scope": scope or self._gpu_scope_label(),
            "requested": result["requested"],
            "applied": result["applied"],
            "ok": result["ok"],
            "status": result["status"],
            "error_code": result["error_code"],
            "error_type": result["error_type"],
        }
        history = getattr(self, "_gpu_history", None)
        if history is None:
            history = deque(maxlen=16)
            self._gpu_history = history
        history.append(event)
        log = decky.logger.info if result["ok"] else decky.logger.warning
        log("GPU frequency transition %s", json.dumps(event, sort_keys=True, separators=(",", ":")))

    def _apply_gpu_clock(self) -> None:
        """Re-assert the GPU clock window when manual (cleared to auto after suspend).
        When not manual we leave the GPU alone (don't fight other tools). Guarded."""
        if not self._game_power_write_allowed():
            return
        if getattr(self, "_gpu_shutdown", False):
            return
        if getattr(self, "_gpu_rpc_pending", 0) > 0:
            current = self._gpu_profiles.clock(self._current_appid)
            if current != getattr(self, "_gpu_rpc_profile_snapshot", None):
                self._next_gpu_generation()
            self._gpu_reapply_pending = True
            return
        try:
            system_enabled = self._module_enabled("system")
            g = (
                self._gpu_profiles.clock(self._current_appid)
                if system_enabled and not self._frequency_managed_by_power()
                else {"manual": False, "min": None, "max": None}
            )
            if not self._gpu_clock.supported:
                return
            if not g.get("manual"):
                if (
                    (not self._gpu_release_required() and self._gpu_manual_inflight == 0)
                    or self._gpu_releasing == self._gpu_generation
                ):
                    return
                requested = {"mode": "auto", "min_mhz": None, "max_mhz": None}
                self._gpu_requested = requested
                holder = {}
                # Numbered now, so the window of the next game wins over this release.
                generation = self._gpu_releasing = self._next_gpu_generation()

                def release():
                    holder["result"] = self._run_gpu_clock(requested, auto=True, generation=generation)

                def record_release():
                    if self._gpu_releasing == generation:
                        self._gpu_releasing = None
                    result = holder.get("result")
                    if result is not None:
                        self._record_gpu_clock_transition(result, "context_auto")

                self._offload(release, done=record_release)
                return
            lo, hi = g.get("min"), g.get("max")
            if lo is not None and hi is not None:
                requested = {"mode": "manual", "min_mhz": int(lo), "max_mhz": int(hi)}
                if self._resume_hold_active():
                    self._note_resume_hold("gpu", requested=f"{lo}-{hi}")
                    return
                self._gpu_requested = requested
                holder = {}
                self._gpu_manual_inflight += 1
                # Numbered now, so a choice made while this waits its turn wins.
                generation = self._next_gpu_generation()
                current = self._resume_work_current()

                def apply():
                    if current():
                        holder["result"] = self._run_gpu_clock(requested, generation=generation)

                def record():
                    self._gpu_manual_inflight = max(
                        0, self._gpu_manual_inflight - 1
                    )
                    result = holder.get("result")
                    if result is not None:
                        self._record_gpu_clock_transition(result, "reapply")

                self._offload(apply, done=record)
        except Exception as exc:  # noqa: BLE001
            generation = self._next_gpu_generation()
            result = {
                "generation": generation,
                "requested": getattr(self, "_gpu_requested", None),
                "applied": None,
                "ok": False,
                "status": "rejected",
                "error_code": "exception",
                "error_type": type(exc).__name__,
            }
            self._record_gpu_clock_transition(result, "reapply")

    # ---- After a resume ----------------------------------------------------------
    def _resume_work_current(self):
        """A worker can run on wake before the lifecycle poll updates the token."""
        token = getattr(self, "_resume_token", None)
        baseline = read_suspend_time()

        def current():
            now = read_suspend_time()
            return token == getattr(self, "_resume_token", None) and (
                baseline is None or (now is not None and now - baseline < MIN_SUSPEND_S)
            )

        return current

    def _in_resume_window(self) -> bool:
        resumed = getattr(self, "_resume_at", None)
        return resumed is not None and time.monotonic() - resumed < _RESUME_WINDOW_S

    def _resume_step_marker(self):
        if not self._in_resume_window():
            return lambda step: None
        token = getattr(self, "_resume_token", 0)
        return lambda step: self._queue_pulse_mark(f"reapply:{step}", token)

    def _queue_pulse_mark(self, step, token) -> None:
        """Synced on the serial executor, so it lands on disk before the write queued next."""
        self._offload(lambda: self._pulse_mark(step, token=token))

    def _on_resume_detected(self, suspend_seconds) -> None:
        self._resume_token = int(getattr(self, "_resume_token", 0)) + 1
        self._resume_at = time.monotonic()
        self._support_resume_pending = True
        beat = getattr(self, "_pulse", None)
        if beat is not None:
            try:
                beat.burst(_RESUME_WINDOW_S)
            except Exception:  # noqa: BLE001
                pass
        self._pulse_mark("resume", sync=False, suspend_s=suspend_seconds, token=self._resume_token)
        self._start_resume_hold(self._resume_token)

    def _hold_cores_after_resume(
        self, intent: dict, *, allow_cores=False, allow_smt=False,
    ) -> dict:
        """Hold automatic restrictions; an explicit choice overrides only its field."""
        if not self._resume_hold_active():
            return intent
        context = (getattr(self, "_current_appid", None), self._cpu_scope_label())
        if getattr(self, "_resume_hold_override_context", None) != context:
            self._resume_hold_overrides = set()
            self._resume_hold_override_context = context
        overrides = self._resume_hold_overrides
        if allow_cores:
            overrides.add("cores")
        if allow_smt:
            overrides.add("smt")
        selected = dict(intent)
        if intent.get("cores") is not None and "cores" not in overrides:
            self._note_resume_hold("cores", requested=intent["cores"])
            selected["cores"] = None
        if intent.get("smt") is False and "smt" not in overrides:
            self._note_resume_hold("smt", requested=False)
            selected["smt"] = True
        return selected

    def _resume_hold_active(self) -> bool:
        return getattr(self, "_resume_hold_token", None) is not None

    def _start_resume_hold(self, token) -> None:
        """Automatic CPU restrictions and manual GPU clocks wait after resume."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._resume_hold_token = token
        self._resume_hold_noted = set()
        self._resume_hold_overrides = set()
        self._resume_hold_override_context = None
        loop.call_later(_RESUME_HOLD_S, self._release_resume_hold, token)

    def _note_resume_hold(self, what, **detail) -> None:
        noted = getattr(self, "_resume_hold_noted", None)
        if noted is None or what in noted:
            return
        noted.add(what)
        self._log_resume_hold("held", what=what, **detail)
        self._pulse_mark(f"hold:{what}", sync=False, token=self._resume_hold_token)

    def _log_resume_hold(self, action, **detail) -> None:
        event = {"action": action, "token": getattr(self, "_resume_token", 0), **detail}
        history = getattr(self, "_resume_hold_history", None)
        if history is None:
            history = deque(maxlen=8)
            self._resume_hold_history = history
        history.append({"at": round(time.time(), 1), **event})
        decky.logger.info("Resume hold %s", json.dumps(event, sort_keys=True, separators=(",", ":")))

    def _release_resume_hold(self, token) -> None:
        if getattr(self, "_resume_hold_token", None) != token:
            return
        overrides = getattr(self, "_resume_hold_overrides", None) or set()
        held = sorted(set(getattr(self, "_resume_hold_noted", None) or ()) - overrides)
        self._resume_hold_token = None
        self._resume_hold_noted = None
        self._resume_hold_overrides = None
        self._resume_hold_override_context = None
        if getattr(self, "_shutting_down", False):
            return
        self._log_resume_hold("released", held=held)
        if not held:
            return
        cpu_fields = [field for field in ("cores", "smt") if field in held]
        if cpu_fields:
            for field in cpu_fields:
                self._queue_pulse_mark(f"release:{field}", token)
            self._apply_cpu()
        if "gpu" in held:
            self._queue_pulse_mark("release:gpu", token)
            self._apply_gpu_clock()
        self._queue_pulse_mark("release:done", token)

    def _resume_hold_diagnostics(self) -> dict:
        guard = getattr(self, "_sleep_core_guard", None)
        return {
            "active": self._resume_hold_active(),
            "hold_s": _RESUME_HOLD_S,
            "overridden": sorted(getattr(self, "_resume_hold_overrides", None) or ()),
            "history": list(getattr(self, "_resume_hold_history", ())),
            "sleep_core_guard": guard.diagnostics() if guard is not None else None,
        }

    async def _release_gpu_clock(self, trigger) -> bool:
        self._init()
        lock = getattr(self, "_gpu_mutation_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._gpu_mutation_lock = lock
        async with lock:
            return await self._release_gpu_clock_unlocked(trigger)

    def _gpu_window_is_panels(self) -> bool:
        clock = self._gpu_profiles.clock(None)  # after a restart only the saved one is known
        ours = self._gpu_window_written or (clock["manual"] and (clock["min"], clock["max"]))
        return self._gpu_clock.get() == ours

    def _gpu_release_required(self) -> bool:
        return not self._monitor_only_power_fans() and bool(
            getattr(self, "_gpu_owned", False)
            or self._settings.get("gpu_handoff_pending", False)
        )

    async def _release_gpu_clock_unlocked(self, trigger) -> bool:
        if not self._gpu_release_required():
            return True
        gpu_clock = getattr(self, "_gpu_clock", None)
        if gpu_clock is None or not gpu_clock.supported:
            return False
        requested = {"mode": "auto", "min_mhz": None, "max_mhz": None}
        self._gpu_requested = requested
        result = None
        for attempt in range(1, 4):
            result = await self._offload_call(
                lambda: self._run_gpu_clock(requested, auto=True, letting_go=True)
            )
            self._record_gpu_clock_transition(result, f"{trigger}-{attempt}")
            if result["ok"]:
                return True
        decky.logger.error(
            "GPU handoff failed after retries trigger=%s error=%s",
            trigger,
            result.get("error_code") if result else None,
        )
        return False

    def _release_gpu_clock_sync(self, trigger, preserve_ownership=False) -> bool:
        self._init()
        if not self._gpu_release_required():
            return True
        gpu_clock = getattr(self, "_gpu_clock", None)
        if gpu_clock is None or not gpu_clock.supported:
            return False
        requested = {"mode": "auto", "min_mhz": None, "max_mhz": None}
        self._gpu_requested = requested
        result = None
        for attempt in range(1, 4):
            result = self._run_gpu_clock(
                requested,
                auto=True,
                preserve_ownership=preserve_ownership,
                letting_go=True,
            )
            self._record_gpu_clock_transition(result, f"{trigger}-{attempt}")
            if result["ok"]:
                return True
        decky.logger.error(
            "GPU handoff failed after retries trigger=%s error=%s",
            trigger,
            result.get("error_code") if result else None,
        )
        return False

    def _capture_gpu_hardware_state(self):
        capture = getattr(self._gpu_clock, "capture_state", None)
        if not callable(capture):
            return None
        try:
            return capture()
        except Exception:  # noqa: BLE001
            return None

    async def _rollback_gpu_store_failure(
        self, requested, previous_data, previous_hardware,
        previous_marker, previous_owned, error, trigger, scope
    ) -> None:
        self._gpu_profiles._data = previous_data
        restore = getattr(self._gpu_clock, "restore_state", None)
        self._settings["gpu_handoff_pending"] = True
        self._gpu_owned = True
        conservative_marker_ready = requested.get("mode") == "manual"
        if not conservative_marker_ready:
            try:
                self._save()
                conservative_marker_ready = True
            except Exception:  # noqa: BLE001
                released = bool(
                    await self._offload_call(self._gpu_clock.set_auto)
                )
                self._settings["gpu_handoff_pending"] = not released
                self._gpu_owned = not released
                rollback_ok = False
        if conservative_marker_ready:
            rollback_ok = bool(
                await self._offload_call(lambda: restore(previous_hardware))
            ) if callable(restore) else False
            if rollback_ok:
                self._settings["gpu_handoff_pending"] = bool(previous_marker)
                self._gpu_owned = bool(previous_owned)
                try:
                    self._save()
                except Exception:  # noqa: BLE001
                    self._settings["gpu_handoff_pending"] = True
                    self._gpu_owned = True
                    rollback_ok = False
        try:
            applied = self._gpu_clock.get()
        except Exception:  # noqa: BLE001
            applied = None
        failure = {
            "generation": self._gpu_generation,
            "requested": requested,
            "applied": (
                {"min_mhz": int(applied[0]), "max_mhz": int(applied[1])}
                if applied else None
            ),
            "ok": False,
            "status": "rejected",
            "error_code": (
                "store_write_failed" if rollback_ok
                else "store_write_failed_rollback_failed"
            ),
            "error_type": type(error).__name__,
            "rollback": {
                "ok": rollback_ok,
                "status": "restored" if rollback_ok else "failed",
                "error_code": None if rollback_ok else "hardware_or_marker_restore_failed",
            },
        }
        self._gpu_requested = requested
        self._record_gpu_clock_transition(failure, trigger, scope)

    def _gpu_limit_overridden_by_boost(self) -> bool:
        # ps5-gpufreq: while ps5-cpufreq runs a boost clock the SMU takes the GPU clock
        # back to its 2230 MHz ceiling, ignoring the devfreq window.
        if getattr(self._device, "key", None) != "playstation_5":
            return False
        try:
            return bool(self._boost.supported and self._boost.enabled())
        except Exception:  # noqa: BLE001
            return False

    def _gpu_clock_state(self) -> dict:
        g = self._gpu_profiles.clock(self._current_appid)
        global_clock = self._gpu_profiles.clock(None)
        rng = self._gpu_clock.get_range()
        cur = self._gpu_clock.get()
        steam_owned = self._game_power_owned_by_steam()
        steam_readback_available = False
        if steam_owned:
            snapshot = self._capture_gpu_hardware_state()
            snapshot = snapshot if isinstance(snapshot, dict) else {}
            window = snapshot.get("window")
            valid_window = (
                isinstance(window, (tuple, list)) and len(window) == 2
                and all(type(value) is int for value in window)
                and 0 < window[0] <= window[1]
            )
            level = snapshot.get("level")
            steam_readback_available = valid_window and level in ("auto", "manual")
            if steam_readback_available:
                cur = tuple(window)
                g = {"manual": level == "manual", "min": cur[0], "max": cur[1]}
        gmin, gmax = g.get("min"), g.get("max")
        requested = getattr(self, "_gpu_requested", None)
        last = getattr(self, "_gpu_last_result", None)
        if steam_owned:
            requested = None
            last = {"status": "unverifiable", "error_code": "steam_owned"}
        applied_min, applied_max = cur if cur else (None, None)
        managed = self._frequency_managed_by_power()
        return {
            "game_power_owner": self._game_power_owner_state(),
            "display_source": "steam_live" if steam_readback_available else "saved",
            "steam_readback_available": steam_readback_available,
            "appid": self._current_appid,
            "global_manual": bool(global_clock.get("manual")),
            "global_min": global_clock.get("min"),
            "global_max": global_clock.get("max"),
            "supported": self._gpu_clock.supported,
            "managed_by_power": managed,
            "power_level": self._power_gpu_level() if managed else None,
            "power_level_split": bool(
                managed and getattr(self._tdp_backend, "applied_split_gpu_level", None) is not None
            ),
            "manual": bool(g.get("manual")),
            "cpu_boost_overrides": self._gpu_limit_overridden_by_boost(),
            "range_min": rng[0] if rng else None,
            "range_max": rng[1] if rng else None,
            "levels": (
                self._gpu_clock.levels() if callable(getattr(self._gpu_clock, "levels", None)) else None
            ),
            # Stored per-scope window when set; else the live/full range for the sliders.
            "min": gmin if gmin is not None else (applied_min if cur else (rng[0] if rng else None)),
            "max": gmax if gmax is not None else (applied_max if cur else (rng[1] if rng else None)),
            "configured_min": gmin if g.get("manual") else None,
            "configured_max": gmax if g.get("manual") else None,
            "requested_min": requested.get("min_mhz") if requested else None,
            "requested_max": requested.get("max_mhz") if requested else None,
            "applied_min": applied_min,
            "applied_max": applied_max,
            "generation": last.get("generation") if last else 0,
            "status": last.get("status") if last else (
                "auto" if self._gpu_clock.supported else "unsupported"
            ),
            "reason": last.get("error_code") if last else None,
            "follows_global": (
                False if steam_owned else self._gpu_profiles.is_following_global(self._current_appid)
            ),
            "has_game_profile": (
                self._current_appid is not None
                and self._gpu_profiles.has_game(self._current_appid)
            ),
        }

    @staticmethod
    def _diagnostic_window(value):
        if not isinstance(value, dict):
            return None
        return {
            "min_mhz": value.get("min_mhz"),
            "max_mhz": value.get("max_mhz"),
        }

    @staticmethod
    def _cpu_frequency_failure_diagnostic(value):
        if not isinstance(value, dict):
            return None
        identity_fields = {
            "path", "driver", "related_cpus", "hardware_min_khz",
            "hardware_max_khz", "affected_cpus", "missing",
        }
        policies = value.get("policies") or []
        return {
            "reason": value.get("reason"),
            **({"boost": value["boost"]} if value.get("boost") is not None else {}),
            "requested": list(value["requested"]) if value.get("requested") else None,
            "policies": [{
                "name": policy.get("name"),
                "driver": policy.get("driver"),
                **{
                    key: policy[key] for key in ("amd_pstate_max", "writes")
                    if policy.get(key) is not None
                },
                **{
                    key: list(policy[key]) if policy.get(key) else None
                    for key in ("hardware_bounds", "target", "applied")
                },
                "identity_changed_fields": [
                    field for field in policy.get("identity_changed_fields", ())
                    if field in identity_fields
                ],
            } for policy in policies[:32]],
            "policies_omitted": (
                value.get("policies_omitted", 0) + max(0, len(policies) - 32)
            ),
        }

    def _cpu_gpu_diagnostics(self) -> dict:
        """Allowlisted CPU/GPU/PPT diagnostics for private reports.

        Deliberately excludes application identifiers, titles and raw sysfs/command
        output. Each producer is isolated so one broken backend cannot block reports.
        """
        try:
            raw_cpu = self._cpu_frequency.diagnostics()
            policies = []
            for policy in raw_cpu.get("policy_state", ()):
                policies.append({
                    "name": policy.get("name"),
                    "cpus": list(policy.get("cpus") or ()),
                    "driver": policy.get("driver"),
                    "hardware_min_khz": policy.get("hardware_min_khz"),
                    "hardware_max_khz": policy.get("hardware_max_khz"),
                    "applied_min_khz": policy.get("applied_min_khz"),
                    "applied_max_khz": policy.get("applied_max_khz"),
                })
            last_cpu = getattr(self, "_cpu_last_result", None)
            cpu = {
                "backend": raw_cpu.get("backend"),
                "supported": bool(raw_cpu.get("supported")),
                "reason": raw_cpu.get("reason"),
                "durable_state_reason": raw_cpu.get("durable_state_reason"),
                "handoff_pending": self._settings.get("cpu_frequency_handoff") is not None,
                "epoch": raw_cpu.get("epoch"),
                "requested": raw_cpu.get("requested"),
                "owned": bool(raw_cpu.get("owned")),
                "drivers": list(raw_cpu.get("drivers") or ()),
                "policies": policies,
                "last_failure": self._cpu_frequency_failure_diagnostic(
                    raw_cpu.get("last_failure")
                ),
                "last_result": ({
                    "generation": last_cpu.generation,
                    "ok": last_cpu.ok,
                    "status": last_cpu.status,
                    "error_code": last_cpu.error_code,
                    "error_type": last_cpu.error_type,
                    "frequency_status": last_cpu.frequency_status,
                    "rollback": last_cpu.rollback,
                } if last_cpu is not None else None),
                "history": list(getattr(self, "_cpu_history", ())),
            }
        except Exception as exc:  # noqa: BLE001
            cpu = {
                "backend": None,
                "supported": False,
                "error_type": type(exc).__name__,
            }

        try:
            diagnostics = getattr(self._gpu_clock, "diagnostics", None)
            raw_gpu = diagnostics() if callable(diagnostics) else {}
            operation = raw_gpu.get("last_operation") or None
            selection = []
            for candidate in raw_gpu.get("selection") or ():
                selection.append({
                    "backend": candidate.get("backend"),
                    "supported": bool(candidate.get("supported")),
                    "range_available": bool(candidate.get("range_available")),
                    "applied_available": bool(candidate.get("applied_available")),
                    "reason": candidate.get("reason"),
                })
            gpu = {
                "backend": raw_gpu.get("backend", getattr(self._gpu_clock, "backend", None)),
                "supported": bool(raw_gpu.get("supported", self._gpu_clock.supported)),
                "range": self._diagnostic_window(raw_gpu.get("range")),
                "applied": self._diagnostic_window(raw_gpu.get("applied")),
                "last_operation": ({
                    "action": operation.get("action"),
                    "requested": self._diagnostic_window(operation.get("requested")),
                    "applied": self._diagnostic_window(operation.get("applied")),
                    "ok": bool(operation.get("ok")),
                    "reason": operation.get("reason"),
                } if operation else None),
                "selection": selection,
                "owned": bool(getattr(self, "_gpu_owned", False)),
                "handoff_pending": bool(self._settings.get("gpu_handoff_pending")),
                "last_result": getattr(self, "_gpu_last_result", None),
                "last_failure": getattr(self, "_gpu_last_failure", None),
                "history": list(getattr(self, "_gpu_history", ())),
            }
        except Exception as exc:  # noqa: BLE001
            gpu = {"backend": None, "supported": False, "error_type": type(exc).__name__}

        try:
            backend_diagnostics = getattr(self._tdp_backend, "diagnostics", None)
            raw_ppt = backend_diagnostics() if callable(backend_diagnostics) else {}
            capability = raw_ppt.get("ppt") or {}
            tdp_state = self._tdp_ownership_state(self._tdp_observation)
            deck_ppt = {
                "supported": bool(capability.get("supported")),
                "source": capability.get("source"),
                "slow": capability.get("slow"),
                "fast": capability.get("fast"),
                "visual_max": capability.get("visual_max"),
                "probe_reason": raw_ppt.get("ppt_reason"),
                "overclock": self._steamdeck_overclock_state(),
                "requested": tdp_state.get("requested"),
                "applied": tdp_state.get("applied"),
                "status": tdp_state.get("status"),
                "reason": tdp_state.get("reason"),
                "recovery_blocked": bool(getattr(self, "_steamdeck_ppt_recovery_blocked", False)),
                "previous": self._settings.get("steamdeck_ppt_previous"),
                "last_failure": getattr(self, "_steamdeck_ppt_last_failure", None),
                "history": list(getattr(self, "_steamdeck_ppt_history", ())),
            }
        except Exception as exc:  # noqa: BLE001
            deck_ppt = {"supported": False, "error_type": type(exc).__name__}

        cpu_last = getattr(self, "_cpu_last_result", None)
        gpu_last = getattr(self, "_gpu_last_result", None)
        reapply = {
            "generation": int(getattr(self, "_reapply_generation", 0)),
            "trigger": getattr(self, "_last_reapply_trigger", None),
            "cpu": ({
                "generation": cpu_last.generation,
                "status": cpu_last.status,
                "ok": cpu_last.ok,
            } if cpu_last is not None else None),
            "gpu": ({
                "generation": gpu_last.get("generation"),
                "status": gpu_last.get("status"),
                "ok": gpu_last.get("ok"),
            } if gpu_last else None),
            "tdp": {
                "generation": int(getattr(self, "_tdp_generation", 0)),
                "status": getattr(self, "_tdp_status", None),
                "pending": getattr(self._tdp_reconcile_memory, "pending_since", None) is not None,
            },
        }
        try:
            resume_hold = self._resume_hold_diagnostics()
        except Exception as exc:  # noqa: BLE001
            resume_hold = {"error_type": type(exc).__name__}
        return {
            "cpu": cpu, "gpu": gpu, "steamdeck_ppt": deck_ppt, "reapply": reapply,
            "resume_hold": resume_hold,
        }

    async def get_gpu_clock(self) -> dict:
        self._init()
        return self._gpu_clock_state()

    def _gpu_global_profile_is_inactive(self, scope):
        return (
            scope == "global"
            and self._current_appid is not None
            and not self._gpu_profiles.is_following_global(self._current_appid)
        )

    async def set_gpu_follow_global(self, follow: bool, appid) -> dict:
        self._init()
        if not self._game_power_write_allowed():
            return self._gpu_clock_state()
        if self._gpu_shutdown or not self._module_enabled("system"):
            return self._gpu_clock_state()
        async with self._gpu_mutation_lock:
            if appid is None:
                return self._gpu_clock_state()
            appid = str(appid)
            if not self._scope_context_is_current("game", appid, appid):
                return self._gpu_clock_state()
            previous_data = copy.deepcopy(self._gpu_profiles._data)
            previous_hardware = self._capture_gpu_hardware_state()
            previous_marker = bool(self._settings.get("gpu_handoff_pending"))
            previous_owned = bool(getattr(self, "_gpu_owned", False))
            candidate = (
                self._gpu_profiles.clock(None)
                if follow
                else self._gpu_profiles.game_profile(appid) or self._gpu_profiles.clock(None)
            )
            manual = (
                bool(candidate.get("manual"))
                and candidate.get("min") is not None
                and candidate.get("max") is not None
            )
            requested = (
                {
                    "mode": "manual",
                    "min_mhz": int(candidate["min"]),
                    "max_mhz": int(candidate["max"]),
                }
                if manual
                else {"mode": "auto", "min_mhz": None, "max_mhz": None}
            )
            self._gpu_requested = requested
            generation = self._next_gpu_generation()
            if self._gpu_rpc_pending == 0:
                self._gpu_rpc_profile_snapshot = dict(
                    self._gpu_profiles.clock(self._current_appid)
                )
            self._gpu_rpc_pending += 1
            try:
                result = await self._offload_call(
                    lambda: self._run_gpu_clock(
                        requested, auto=not manual, generation=generation
                    )
                )
                if result["ok"] and result["generation"] == self._gpu_generation:
                    try:
                        if not follow and not self._gpu_profiles.has_game(appid):
                            self._gpu_profiles.create_game_from_global(appid)
                        else:
                            self._gpu_profiles.set_follow_global(appid, bool(follow))
                    except Exception as error:  # noqa: BLE001
                        await self._rollback_gpu_store_failure(
                            requested,
                            previous_data,
                            previous_hardware,
                            previous_marker,
                            previous_owned,
                            error,
                            "scope_change_store",
                            "game_follow_global" if follow else "game_own",
                        )
                        return self._gpu_clock_state()
                self._record_gpu_clock_transition(
                    result,
                    "scope_change",
                    "game_follow_global" if follow else "game_own",
                )
            finally:
                self._gpu_rpc_pending -= 1
                if self._gpu_rpc_pending == 0:
                    self._gpu_rpc_profile_snapshot = None
                    if self._gpu_reapply_pending:
                        self._gpu_reapply_pending = False
                        self._apply_gpu_clock()
        return self._gpu_clock_state()

    async def set_gpu_clock(
        self, min_mhz: int, max_mhz: int, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if (
            self._gpu_shutdown
            or not self._module_enabled("system")
            or self._frequency_managed_by_power()
        ):
            return self._gpu_clock_state()
        async with self._gpu_mutation_lock:
            if self._gpu_shutdown or not self._module_enabled("system"):
                return self._gpu_clock_state()
            if not self._scope_context_is_current(scope, appid, context_appid):
                return self._gpu_clock_state()
            if getattr(self, "_game_power_reset", None) is not None:
                return self._gpu_clock_state()
            if not self._game_power_write_allowed() or self._gpu_global_profile_is_inactive(scope):
                if scope == "global":
                    self._gpu_profiles.set_clock("global", True, min_mhz, max_mhz)
                return self._gpu_clock_state()
            return await self._set_gpu_clock_unlocked(min_mhz, max_mhz, scope, appid)

    async def _set_gpu_clock_unlocked(
        self, min_mhz: int, max_mhz: int, scope: str = "global", appid=None
    ) -> dict:
        self._init()
        previous_data = copy.deepcopy(self._gpu_profiles._data)
        previous_hardware = self._capture_gpu_hardware_state()
        previous_marker = bool(self._settings.get("gpu_handoff_pending"))
        previous_owned = bool(getattr(self, "_gpu_owned", False))
        requested = {"mode": "manual", "min_mhz": int(min_mhz), "max_mhz": int(max_mhz)}
        self._gpu_requested = requested
        generation = self._next_gpu_generation()
        if self._gpu_rpc_pending == 0:
            self._gpu_rpc_profile_snapshot = dict(
                self._gpu_profiles.clock(self._current_appid)
            )
        self._gpu_rpc_pending += 1
        try:
            result = await self._offload_call(
                lambda: self._run_gpu_clock(requested, generation=generation)
            )
            if result["ok"] and result["generation"] == self._gpu_generation:
                try:
                    self._gpu_profiles.set_clock(
                        scope, True, int(min_mhz), int(max_mhz), appid=appid
                    )
                except Exception as error:  # noqa: BLE001
                    await self._rollback_gpu_store_failure(
                        requested,
                        previous_data,
                        previous_hardware,
                        previous_marker,
                        previous_owned,
                        error,
                        "set_manual_store",
                        "global" if scope == "global" else "game_own",
                    )
                    return self._gpu_clock_state()
            self._record_gpu_clock_transition(
                result, "set_manual", "global" if scope == "global" else "game_own"
            )
        finally:
            self._gpu_rpc_pending -= 1
            if self._gpu_rpc_pending == 0:
                self._gpu_rpc_profile_snapshot = None
                if self._gpu_reapply_pending:
                    self._gpu_reapply_pending = False
                    self._apply_gpu_clock()
        return self._gpu_clock_state()

    async def set_gpu_clock_auto(
        self, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._gpu_shutdown or not self._module_enabled("system"):
            return self._gpu_clock_state()
        async with self._gpu_mutation_lock:
            if self._gpu_shutdown or not self._module_enabled("system"):
                return self._gpu_clock_state()
            if not self._scope_context_is_current(scope, appid, context_appid):
                return self._gpu_clock_state()
            if getattr(self, "_game_power_reset", None) is not None:
                return self._gpu_clock_state()
            if not self._game_power_write_allowed() or self._gpu_global_profile_is_inactive(scope):
                if scope == "global":
                    self._gpu_profiles.set_clock("global", False, 0, 0)
                return self._gpu_clock_state()
            return await self._set_gpu_clock_auto_unlocked(scope, appid)

    async def _set_gpu_clock_auto_unlocked(
        self, scope: str = "global", appid=None
    ) -> dict:
        self._init()
        previous_data = copy.deepcopy(self._gpu_profiles._data)
        previous_hardware = self._capture_gpu_hardware_state()
        previous_marker = bool(self._settings.get("gpu_handoff_pending"))
        previous_owned = bool(getattr(self, "_gpu_owned", False))
        requested = {"mode": "auto", "min_mhz": None, "max_mhz": None}
        self._gpu_requested = requested
        generation = self._next_gpu_generation()
        if self._gpu_rpc_pending == 0:
            self._gpu_rpc_profile_snapshot = dict(
                self._gpu_profiles.clock(self._current_appid)
            )
        self._gpu_rpc_pending += 1
        try:
            result = await self._offload_call(
                lambda: self._run_gpu_clock(
                    requested, auto=True, generation=generation
                )
            )
            if result["ok"] and result["generation"] == self._gpu_generation:
                try:
                    self._gpu_profiles.set_clock(scope, False, 0, 0, appid=appid)
                except Exception as error:  # noqa: BLE001
                    await self._rollback_gpu_store_failure(
                        requested,
                        previous_data,
                        previous_hardware,
                        previous_marker,
                        previous_owned,
                        error,
                        "set_auto_store",
                        "global" if scope == "global" else "game_own",
                    )
                    return self._gpu_clock_state()
            self._record_gpu_clock_transition(
                result, "set_auto", "global" if scope == "global" else "game_own"
            )
        finally:
            self._gpu_rpc_pending -= 1
            if self._gpu_rpc_pending == 0:
                self._gpu_rpc_profile_snapshot = None
                if self._gpu_reapply_pending:
                    self._gpu_reapply_pending = False
                    self._apply_gpu_clock()
        return self._gpu_clock_state()

    async def set_smt(
        self, enabled: bool, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._cpu_shutdown:
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if not self._cpu_scope_is_current(scope, appid, context_appid):
                return self._cpu_state()
            if self._on_gpd_win5():
                await self._set_gpd_topology("smt", bool(enabled), scope, appid)
                return self._cpu_state()
            self._cpu_profiles.set_smt(scope, bool(enabled), appid=appid)
            intent = self._cpu_profile_candidate(scope, appid)
            self._exit_eco_for_cpu()
            await self._apply_cpu_awaited(intent, trigger="set_smt")
        return self._cpu_state()

    async def set_cpu_boost(
        self, enabled: bool, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if self._cpu_shutdown:
            return self._cpu_state()
        async with self._cpu_mutation_lock:
            if not self._cpu_scope_is_current(scope, appid, context_appid):
                return self._cpu_state()
            self._cpu_profiles.set_boost(scope, bool(enabled), appid=appid)
            intent = self._cpu_profile_candidate(scope, appid)
            self._exit_eco_for_cpu()
            await self._apply_cpu_awaited(intent, trigger="set_boost")
        return self._cpu_state()

    async def set_charge_limit(self, enabled: bool, percent: int | None) -> dict:
        """Enable/disable the charge cap and set its threshold. Persists, applies via
        readback, and returns the resulting charge_limit block. `percent` is None for a
        firmware limit that does not say where it stops."""
        self._init()
        forget = not enabled and self._charge_limit_unconfirmed()
        self._clear_charge_limit_full_once()
        generation = self._cancel_charge_limit_reconcile(
            "new_intent",
            preserve_candidate=not forget and not getattr(self, "_shutting_down", False),
        )
        lo, hi = self._charge_limit.range()
        if percent is None or not self._charge_limit.adjustable:
            percent = self._settings.get("charge_limit_percent", 80)
        percent = max(lo, min(hi, int(percent)))
        self._settings["charge_limit_enabled"] = bool(enabled)
        self._settings["charge_limit_percent"] = percent
        self._settings["charge_limit_chosen"] = not forget
        self._settings["charge_limit_off_pending"] = not enabled and not forget
        self._save()
        if forget or not self._module_enabled("chargeLimit"):
            self._publish_charge_limit_handoff(generation, "limit_forgotten" if forget else "module_disabled")
            return self._charge_limit_state()
        apply_task = asyncio.create_task(
            self._apply_charge_limit_intent(generation)
        )
        self._charge_limit_apply_tasks.add(apply_task)

        def finished(done):
            self._charge_limit_apply_tasks.discard(done)
            if not done.cancelled():
                done.exception()

        apply_task.add_done_callback(finished)
        await asyncio.shield(apply_task)
        return await self._offload_call(self._charge_limit_state)

    async def set_charge_limit_full_once(self, enabled: bool) -> dict:
        self._init()
        if not bool(enabled):
            deadline = self._charge_limit_full_once_deadline()
            if deadline is not None:
                await self._finish_charge_limit_full_once(
                    "full_once_cancelled",
                    deadline,
                )
            return await self._offload_call(self._charge_limit_state)
        if not self._charge_limit_full_once_available():
            return await self._offload_call(self._charge_limit_state)

        self._stop_charge_limit_full_once_monitor()
        self._settings["charge_limit_full_once_until"] = (
            time.time() + _FULL_CHARGE_ONCE_SECONDS
        )
        self._settings["charge_limit_full_once_restore_pending"] = False
        self._charge_limit_full_once_status = "pending"
        self._save()
        generation = self._cancel_charge_limit_reconcile("full_once_started")
        await self._apply_charge_limit_intent(generation)
        self._start_charge_limit_full_once_monitor()
        return await self._offload_call(self._charge_limit_state)

    async def _apply_charge_limit_intent(self, generation) -> None:
        await self._offload_call(
            lambda: (
                self._apply_charge_limit(generation)
                if self._charge_limit_intent_current(generation)
                else None
            )
        )
        if self._charge_limit_intent_current(generation):
            self._schedule_charge_limit_reconcile("set_charge_limit")

    # ---- Pantalla (panel color via gamescope) -------------------------------
    def _reapply_color(self) -> None:
        """Push the color apply off the event loop (gamescopectl can stall on a wedged
        compositor). No executor / no loop → inline."""
        self._offload(self._reapply_color_sync)

    def _reapply_color_sync(self) -> None:
        """Push the effective color to gamescope. No-op when unsupported. Guarded.
        Applied in HDR mode too — it colors all composited/SDR content; a native-HDR
        game (direct scanout) is simply out of the LUT's reach, no handling needed."""
        if not self._module_enabled("display"):
            return
        try:
            if self._color_backend.supported:
                color = self._effective_color()
                ok = self._color_backend.apply(color)
                self._log_display_transition("color", ok=bool(ok), color=color,
                                             night=self._night_is_active(),
                                             result=getattr(self._color_backend, "_last_apply", None))
        except Exception as error:  # noqa: BLE001
            self._log_display_transition("color", ok=False, error=type(error).__name__)

    def _log_display_transition(self, kind: str, *, ok: bool, **fields) -> None:
        """Startup re-asserts the same look dozens of times; only changes are logged."""
        event = {"kind": kind, "ok": ok, **{key: value for key, value in fields.items() if value is not None}}
        last = getattr(self, "_display_logged", {})
        if last.get(kind) == event:
            return
        self._display_logged = {**last, kind: event}
        log = decky.logger.info if ok else decky.logger.warning
        log("Display transition %s", json.dumps(event, sort_keys=True, separators=(",", ":"), default=str))

    async def _await_display_backend(self, attempts=30, interval=5.0,
                                     reasserts=40, reassert_interval=3.0) -> None:
        """Re-assert the color/HDR look at startup over a short window. gamescope drops a
        look loaded while it is still bringing up the session, so applying once at load
        isn't enough — whether gamescope wasn't up yet when we loaded (cold boot) or it
        was up but still initialising (fast/manual reboot). First wait (bounded) for the
        socket to answer, then re-apply every few seconds across the session-bringup
        window, and finally start the night loop. On a host with no gamescope (desktop)
        it just stays native."""
        try:
            for _ in range(attempts):
                if await self._offload_call(lambda: self._color_backend.supported):
                    break
                await asyncio.sleep(interval)
            else:
                return  # gamescope never came up (desktop) — nothing to apply
            for i in range(reasserts):
                await self._offload_call(self._reapply_color_sync)
                self._reapply_hdr()
                if i < reasserts - 1:
                    await asyncio.sleep(reassert_interval)
            self._start_night_loop()
        except asyncio.CancelledError:
            pass

    def _display_color(self) -> dict:
        """What the UI reflects: saved effective + the unconfirmed preview. Excludes the
        night-mode shift, so the Temperature slider keeps showing the user's own value."""
        eff = self._color.effective(self._current_appid)
        if self._color_preview is not None:
            eff = {**eff, **self._color_preview}
        return eff

    def _effective_color(self) -> dict:
        """What is pushed to hardware: the displayed color + the night-mode warm shift."""
        eff = self._display_color()
        n = self._night.get()
        if self._night_is_active(n):
            eff = {**eff, "temperature": min(100, eff.get("temperature", 0) + n["warmth"])}
        return eff

    def _night_is_active(self, n=None) -> bool:
        n = n if n is not None else self._night.get()
        return is_night_active(
            _now_minutes(), n["enabled"], n["schedule_enabled"], n["start"], n["end"]
        )

    def _color_state(self) -> dict:
        eff = self._display_color()
        preset_keys = color_presets.preset_keys(self._device)
        preview_target = self._color_preview_target
        if self._color_preview is None:
            revert_remaining = None
        elif self._color_revert_deadline is None:
            revert_remaining = self._COLOR_REVERT_SECS
        else:
            revert_remaining = max(
                0, int(self._color_revert_deadline - time.monotonic() + 0.999)
            )
        return {
            "supported": self._color_backend.supported,
            **{f: eff[f] for f in COLOR_FIELDS},
            "global_saturation": self._color.effective(None)["saturation"],
            "has_game_profile": (self._current_appid is not None
                                 and self._color.has_game(self._current_appid)),
            "follows_global": self._color.is_following_global(self._current_appid),
            "appid": self._current_appid,
            # The per-model "OLED look" preset (None on a real OLED → UI hides the card).
            "oled_look": oled_look_for(self._device),
            "panel": self._device.panel,
            # True when a color look costs a bit of extra power here (Intel forces
            # gamescope composition) → the UI shows an honest, device-named note.
            "perf_cost": getattr(self._color_backend, "force_composite", False),
            "device_name": self._device.display_name,
            # Calibration preview pending confirmation (auto-reverts) + its window.
            "preview": self._color_preview is not None,
            "revert_seconds": self._COLOR_REVERT_SECS,
            "revert_remaining": revert_remaining,
            "preview_scope": preview_target[0] if preview_target else None,
            "preview_appid": preview_target[1] if preview_target else None,
            "presets": preset_keys,
            "active_preset": self._active_preset(preset_keys),
        }

    def _active_preset(self, keys) -> str:
        """The look key the color actually shown for the current scope matches, or None.
        Compares the effective color (so a per-game saturation override that hides the
        look's saturation correctly reads as custom, not a false match)."""
        cur = self._display_color()
        for key in keys:
            preset = color_presets.resolve_preset(self._device, key)
            full = self._color._clean_global(preset or {})  # same merge+clamp apply uses
            if all(cur[f] == full[f] for f in COLOR_FIELDS):
                return key
        return None

    async def get_color_state(self) -> dict:
        self._init()
        return await self._offload_call(self._color_state)

    def _color_context_is_current(
        self, scope, appid, context_appid
    ) -> bool:
        return (
            context_appid is _RPC_CONTEXT_UNSET
            or self._scope_context_is_current(scope, appid, context_appid)
        )

    async def _save_look(self, change) -> None:
        """Save in turn with every other writer of the store. The calibration waiting for an answer goes only once the
        disk took its replacement: until then it can still be undone."""
        preview = self._color_preview
        await self._offload_call(change)
        if self._color_preview is preview:
            self._drop_color_preview()
        self._reapply_color()

    async def apply_color_preset(
        self, key: str, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """Apply a look to the given scope (native = reset that scope). Saved directly."""
        self._init()
        if not self._color_context_is_current(scope, appid, context_appid):
            return await self._offload_call(self._color_state)
        preset = dict(COLOR_NATIVE) if key == "native" else color_presets.resolve_preset(self._device, key)
        if preset is not None:
            await self._save_look(lambda: self._color.apply_preset(scope, preset, appid=appid))
        return await self._offload_call(self._color_state)

    async def set_saturation(
        self, value: int, scope: str, appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if not self._color_context_is_current(scope, appid, context_appid):
            return await self._offload_call(self._color_state)
        await self._offload_call(lambda: self._color.set_saturation(scope, int(value), appid=appid))
        self._reapply_color()
        return await self._offload_call(self._color_state)

    async def set_color_follow_global(
        self, follow: bool, appid, context_appid=_RPC_CONTEXT_UNSET
    ) -> dict:
        """Toggle a game between its own color profile and the global one, keeping its
        stored values. Seeds from global on "use own" if it has none."""
        self._init()
        if not self._color_context_is_current("game", appid, context_appid):
            return await self._offload_call(self._color_state)
        if appid is not None:
            appid = str(appid)
            self._set_current_appid(appid)

            def select_profile():
                if not follow and not self._color.has_game(appid):
                    self._color.create_game_from_global(appid)
                else:
                    self._color.set_follow_global(appid, bool(follow))

            # Serialize profile ownership with the HDR confirmation that can activate it.
            await self._offload_call(select_profile)
            self._reapply_hdr()
            self._reapply_color()
        return await self._offload_call(self._color_state)

    async def preview_calibration(
        self, calibration: dict, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """Apply color live without saving and arm the auto-revert timer."""
        self._init()
        if not self._color_context_is_current(scope, appid, context_appid):
            return await self._offload_call(self._color_state)
        target_appid = str(appid) if scope == "game" and appid is not None else None
        target = None if context_appid is _RPC_CONTEXT_UNSET else (scope, target_appid)
        if (
            self._color_preview is not None
            and self._color_preview_target is not None
            and self._color_preview_target != target
        ):
            return await self._offload_call(self._color_state)
        # Empty/malformed payload → nothing to preview: don't arm a revert timer or
        # show a confirm bar with nothing to confirm.
        sanitize = (
            sanitize_color
            if context_appid is not _RPC_CONTEXT_UNSET
            else sanitize_calibration
        )
        self._color_preview = sanitize(calibration) or None
        if self._color_preview is not None:
            self._color_preview_target = target
            self._reapply_color()
            self._arm_color_revert()
        else:
            self._drop_color_preview()
            self._reapply_color()
        return await self._offload_call(self._color_state)

    async def set_calibration(
        self, calibration: dict, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """Confirm the pending color for a scope."""
        self._init()
        if not self._color_context_is_current(scope, appid, context_appid):
            return await self._offload_call(self._color_state)
        target_appid = str(appid) if scope == "game" and appid is not None else None
        if (
            self._color_preview is not None
            and self._color_preview_target is not None
            and self._color_preview_target != (scope, target_appid)
        ):
            return await self._offload_call(self._color_state)
        if context_appid is _RPC_CONTEXT_UNSET:
            await self._save_look(
                lambda: self._color.set_calibration(scope, appid, **sanitize_calibration(calibration)))
        else:
            await self._save_look(lambda: self._color.set_color(scope, calibration, appid=appid))
        return await self._offload_call(self._color_state)

    def _arm_color_revert(self) -> None:
        self._cancel_color_revert()
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return  # no event loop (tests) — the FE countdown still guards the UI
        self._color_revert_deadline = time.monotonic() + self._COLOR_REVERT_SECS
        self._color_revert_task = asyncio.create_task(self._color_revert_after())

    def _cancel_color_revert(self) -> None:
        if self._color_revert_task is not None:
            self._color_revert_task.cancel()
            self._color_revert_task = None
        self._color_revert_deadline = None

    def _drop_color_preview(self) -> None:
        self._cancel_color_revert()
        self._color_preview = None
        self._color_preview_target = None

    async def _color_revert_after(self) -> None:
        try:
            await asyncio.sleep(self._COLOR_REVERT_SECS)
            self._do_color_revert()
        except asyncio.CancelledError:
            pass

    def _do_color_revert(self) -> None:
        """Drop the unconfirmed preview and re-apply the saved color."""
        self._color_preview = None
        self._color_preview_target = None
        self._color_revert_task = None
        self._color_revert_deadline = None
        self._reapply_color()

    async def discard_calibration(
        self, context_appid=_RPC_CONTEXT_UNSET
    ) -> dict:
        self._init()
        if not self._color_context_is_current("global", None, context_appid):
            return await self._offload_call(self._color_state)
        self._drop_color_preview()
        self._reapply_color()
        return await self._offload_call(self._color_state)

    async def apply_oled_look(
        self, scope: str = "global", appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """One-tap: apply this model's OLED-look preset (calibration + saturation) to the
        given scope. No-op on OLED panels (no preset). Saved directly."""
        self._init()
        if not self._color_context_is_current(scope, appid, context_appid):
            return await self._offload_call(self._color_state)
        look = oled_look_for(self._device)
        if look is not None:
            await self._save_look(lambda: self._color.apply_preset(scope, look, appid=appid))
        return await self._offload_call(self._color_state)

    async def reset_color(
        self, scope="global", appid=None, context_appid=_RPC_CONTEXT_UNSET
    ) -> dict:
        self._init()
        if scope not in ("global", "game"):
            context_appid = scope
            scope = "global"
            if not self._color_context_is_current(scope, appid, context_appid):
                return await self._offload_call(self._color_state)
        elif context_appid is not _RPC_CONTEXT_UNSET:
            if not self._color_context_is_current(scope, appid, context_appid):
                return await self._offload_call(self._color_state)
            return await self.preview_calibration(
                dict(COLOR_NATIVE), scope, appid, context_appid
            )
        await self._save_look(self._color.reset)
        return await self._offload_call(self._color_state)

    # ---- Night mode (scheduled warm shift) ----------------------------------
    def _night_state(self) -> dict:
        n = self._night.get()
        return {
            "supported": self._color_backend.supported,
            **n,
            "active": self._night_is_active(n),
        }

    async def get_night_state(self) -> dict:
        self._init()
        return await self._offload_call(self._night_state)

    async def set_night(self, patch: dict) -> dict:
        """Update night-mode settings (any subset) and re-apply at once."""
        self._init()
        p = patch if isinstance(patch, dict) else {}
        self._night.set(
            warmth=p.get("warmth"), enabled=p.get("enabled"),
            schedule_enabled=p.get("schedule_enabled"),
            start=p.get("start"), end=p.get("end"),
        )
        self._night_applied = self._night_is_active()
        self._start_night_loop()  # idempotent — (re)start if it hadn't come up yet
        self._reapply_color()
        return await self._offload_call(self._night_state)

    def _start_night_loop(self) -> None:
        if not self._color_backend.supported:
            return  # nothing to apply a warm shift to on this host
        if self._night_task is not None and not self._night_task.done():
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return  # no running event loop → skip task creation
        self._night_applied = self._night_is_active()
        self._night_task = asyncio.create_task(self._night_loop())

    def _stop_night_loop(self) -> None:
        if self._night_task is not None:
            self._night_task.cancel()
            self._night_task = None

    async def _night_loop(self) -> None:
        """Re-apply only when the active state crosses a schedule edge."""
        try:
            while True:
                await asyncio.sleep(_NIGHT_TICK_S)
                active = self._night_is_active()
                if active != self._night_applied:
                    self._night_applied = active
                    self._reapply_color()
        except asyncio.CancelledError:
            pass

    # ---- HDR output ----------------------------------------------------------
    def _hdr_supported(self) -> bool:
        return self._device.hdr and self._color_backend.supported

    def _hdr_state(self) -> dict:
        return {
            "supported": self._hdr_supported(),
            "enabled": self._color.hdr(self._current_appid),  # per-game (own or global)
            "follows_global": self._color.is_following_global(self._current_appid),
        }

    def _schedule_hdr_retry(self, appid, enabled, retries=2):
        if not retries or appid != self._current_appid:
            return

        def retry():
            if appid == self._current_appid and self._color.hdr(appid) == enabled:
                self._reapply_hdr(retries - 1)
                self._reapply_color()

        asyncio.get_running_loop().call_later(2, retry)

    def _reapply_hdr(self, retries=2) -> None:
        if not self._device.hdr:
            return
        current = self._current_appid
        pending = None

        def apply():
            nonlocal pending
            pending = self._reapply_hdr_sync()

        def done():
            if pending is not None:
                self._schedule_hdr_retry(current, pending, retries)

        self._offload(apply, done)

    def _reapply_hdr_sync(self, explicit_appid=_RPC_CONTEXT_UNSET) -> bool | None:
        """Return the requested output mode only if a temporary transition needs retrying."""
        try:
            with self._hdr_lock:
                current = self._current_appid
                enabled = self._color.hdr(current)
                temporary = current is not None and not self._color.hdr(None)
                ok = None
                if self._hdr_supported():
                    ok = self._hdr_backend.reconcile(
                        enabled, explicit=explicit_appid == current, temporary=temporary,
                    )
                    if ok is not None:
                        self._log_display_transition("hdr", ok=ok, enabled=enabled)
                if enabled and temporary and not ok:
                    return True
                if not enabled and self._hdr_backend.restore_pending:
                    return False
        except Exception as error:  # noqa: BLE001
            self._log_display_transition("hdr", ok=False, error=type(error).__name__)
        return None

    async def get_hdr_state(self) -> dict:
        self._init()
        return await self._offload_call(self._hdr_state)

    async def set_hdr(self, patch: dict, scope: str = "global", appid=None) -> dict:
        """Apply an explicit HDR choice, even when Panel did not enable HDR."""
        self._init()
        p = patch if isinstance(patch, dict) else {}
        current = self._current_appid
        if "enabled" not in p:
            return await self._offload_call(self._hdr_state)
        enabled = bool(p["enabled"])

        def persist_and_apply():
            if scope == "game" and current is not None and str(appid) == current and enabled:
                with self._hdr_lock:
                    if self._current_appid != current or not self._hdr_supported():
                        return
                    ok = self._hdr_backend.reconcile(
                        True, explicit=True, temporary=not self._color.hdr(None),
                    )
                    self._log_display_transition("hdr", ok=ok, enabled=True)
                    if ok:
                        self._color.set_hdr(scope, True, appid=appid)
                    elif not self._color.hdr(current):
                        # The toggle stays off. Cancel a write whose scanout was lost.
                        self._hdr_backend.reconcile(False)
                        if self._hdr_backend.restore_pending:
                            return False
                return
            self._color.set_hdr(scope, enabled, appid=appid)
            if scope != "game" or str(appid) == self._current_appid:
                return self._reapply_hdr_sync(current)

        pending = await self._offload_call(persist_and_apply)
        if pending is not None:
            self._schedule_hdr_retry(current, pending)
        # Then re-assert the color look — gamescope can drop the loaded LUT on a mode switch.
        self._reapply_color()
        return await self._offload_call(self._hdr_state)

    async def _read_applied(self):
        # Only subprocess-backed backends (ryzenadj fallback) need the executor;
        # sysfs reads (firmware-attr/intel/deck) and acpi-alib (None) are cheap inline.
        b = self._tdp_backend
        if getattr(b, "blocking", False):
            return await self._offload_call(b.read_applied)
        return b.read_applied()

    async def _read_tdp_observation(self):
        return self._remember_tdp_observation(
            await self._offload_call(self._observe_tdp_sync)
        )

    async def _read_tdp_state(self):
        observation = await self._read_tdp_observation()
        return await self._offload_call(
            lambda: self._tdp_state(observation)
        )

    async def get_tdp_state(self) -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        await self._ensure_recognised_desktop_migration()
        await self._retry_delayed_tdp_recovery()
        await self._probe_tdp_backend()
        return await self._read_tdp_state()

    async def set_low_battery_tdp_hold(self, enabled: bool) -> dict:
        self._init()
        available = bool(self._low_battery_hold_capability_strategy())
        self._settings["low_battery_tdp_hold"] = bool(enabled) and available
        self._save()
        if self._settings["low_battery_tdp_hold"]:
            await self._apply_tdp_now("low-battery-hold-toggle")
            await self._offload_call(self._tdp_guard_tick)
        else:
            restored = await self._offload_call(self._release_low_battery_hold)
            if not restored:
                self._tdp_status = "rejected"
                self._tdp_reason = "low_battery_hold_restore_failed"
            elif self._low_battery_hold_backend is not None:
                await self._apply_tdp_now("low-battery-hold-toggle-off")
            else:
                self._low_battery_hold_last_failure = None
                self._low_battery_hold_cached_reassert_s = None
        return await self._read_tdp_state()

    def _tdp_targets_match_observation(self, observation, backend) -> bool:
        targets = self._tdp_targets
        if targets is None or self._tdp_status != "in_sync":
            return False
        readings = observation.surfaces.get(backend.name, {})
        tolerance = int(getattr(backend, "read_tolerance_w", 0))
        for rail, target in targets.target.items():
            reading = readings.get(rail)
            applied = reading.applied_w if reading is not None else None
            if applied is None or abs(int(applied) - int(target)) > tolerance:
                return False
        return bool(targets.target)

    def _tdp_state(self, observation) -> dict:
        overclock = self._steamdeck_overclock_state()
        limits = self._limits(overclock)
        safe_limits = self._safe_limits(overclock)
        levels, active, ac = self._effective_levels(
            self._current_appid,
            limits=limits,
        )
        global_levels, _active, _ac = self._effective_levels(
            None,
            ac,
            limits=limits,
        )
        auto_limits = self._auto_power_limits(observation)
        auto_request_limits = self._auto_request_limits()
        eff = self._tdp_profiles.effective(self._current_appid)
        safe_active = self._safe_active_max(ac)
        ll = self._cap_level_limits(
            self._tdp_backend.level_limits(),
            active,
            self._manual_boost(eff, self._current_appid),
            safe_max=safe_active,
            pl1=eff["pl1"],
        )
        geff = self._tdp_profiles.effective(None)
        requested_levels = self._clamp_requested_levels(eff, active, ll)
        global_requested_levels = self._clamp_requested_levels(
            geff,
            active,
            self._cap_level_limits(
                self._tdp_backend.level_limits(),
                active,
                self._manual_boost(geff, None),
                safe_max=safe_active,
                pl1=geff["pl1"],
            ),
        )
        observation_backend = self._tdp_observation_backend()
        primary = observation.surfaces.get(observation_backend.name, {})
        primary_rail = getattr(observation_backend, "primary_rail", "pl1")
        primary_reading = primary.get(primary_rail)
        applied_w = self._confirmed_watts(primary_reading)
        limit_w = primary_reading.applied_w if primary_reading is not None else None
        steam_owned = self._game_power_owned_by_steam()
        steam_readback_available = steam_owned and limit_w is not None
        if steam_owned:
            slow, fast = primary.get("pl2"), primary.get("pl3")
            live_slow = slow.applied_w if slow is not None else None
            live_fast = fast.applied_w if fast is not None else None
            if live_slow is not None and live_fast is not None:
                levels = {"pl1": live_slow, "pl2": live_slow, "pl3": live_fast}
                requested_levels = dict(levels)
                eff = {**eff, "mode": "estable" if live_slow == live_fast else "custom"}
        ppt_capability = getattr(self._tdp_backend, "ppt_capability", None)
        ppt = ppt_capability() if callable(ppt_capability) else None
        if ppt is not None:
            slow = primary.get("pl2")
            fast = primary.get("pl3")
            ppt = {
                **ppt,
                "requested": {"slow": levels["pl2"], "fast": levels["pl3"]},
                "applied": {
                    "slow": slow.applied_w if slow is not None else None,
                    "fast": fast.applied_w if fast is not None else None,
                },
            }
        low_battery_hold = self._low_battery_hold_decision(ac)
        hold_available = bool(self._low_battery_hold_capability_strategy())
        hold_enabled = (
            self._settings.get("low_battery_tdp_hold") is True
            and hold_available
        )
        sidecar_active = self._low_battery_sidecar_active()
        hold_verified = self._tdp_targets_match_observation(
            observation,
            observation_backend,
        )
        hold_active = (
            low_battery_hold.active
            and not self._low_battery_hold_recovery_pending
            and (
                sidecar_active
                and not self._low_battery_hold_last_failure
                if self._low_battery_hold_backend is not None
                else hold_verified
            )
        )
        return {
            "supported": self._tdp_supported() or self._tdp_low_battery_locked(),
            "auto_supported": self._auto_tdp_supported(),
            "backend": self._tdp_backend.name,
            "recovery_pending": (
                self._tdp_delayed_recovery_pending()
                or self._low_battery_hold_recovery_pending
            ),
            "request_min": self._tdp_request_min(),
            "unit": getattr(self._tdp_backend, "unit", "W"),
            "level_frequencies": (
                self._tdp_backend.level_table()
                if callable(getattr(self._tdp_backend, "level_table", None))
                else None
            ),
            "limits": {"min": safe_limits.min_w, "default": safe_limits.default_w,
                       "max": safe_limits.max_w, "max_ac": safe_limits.max_ac_w},
            "manual_max_ac": limits.max_ac_w,
            "extra_needs_accessory": (
                is_strix_halo(self._device) and limits.max_ac_w > safe_limits.max_ac_w
            ),
            "auto_limits": {
                "min": auto_limits.min_w,
                "default": auto_limits.default_w,
                "max": auto_limits.max_w,
                "max_ac": auto_limits.max_ac_w,
            },
            "auto_request_limits": {
                "min": auto_request_limits.min_w,
                "default": auto_request_limits.default_w,
                "max": auto_request_limits.max_w,
                "max_ac": auto_request_limits.max_ac_w,
            },
            "overclock": overclock,
            "on_ac": ac,
            "appid": self._current_appid,
            "has_game_profile": (self._current_appid is not None
                                 and self._tdp_profiles.has_game(self._current_appid)),
            # Whether this game is applying the global profile (no own value, or its own
            # is toggled to follow global). Powers the "usa el global / usa el propio" UI.
            "follows_global": (
                False if steam_owned else self._tdp_profiles.is_following_global(self._current_appid)
            ),
            "watts": limit_w if steam_readback_available else self._clamp_tdp_request(eff["watts"], active),
            "display_source": "steam_live" if steam_readback_available else "saved",
            "steam_readback_available": steam_readback_available,
            "global_watts": self._clamp_tdp_request(
                geff["watts"],
                active,
            ),
            "gpu_level_supported": self._gpu_level_available(),
            "gpu_level": self._reported_gpu_level(self._current_appid),
            "global_gpu_level": self._reported_gpu_level(None),
            "applied_w": applied_w,
            "primary_rail": primary_rail,
            "ppt": ppt,
            "supports_auto_tdp": self._auto_tdp_supported(),
            "supports_advanced": ("pl2" in ll or "pl3" in ll),
            "level_limits": self._with_live_boost_minimums(
                self._cap_level_limits(
                    self._tdp_backend.level_limits(),
                    self._active_max(safe_limits, ac),
                    self._manual_boost(eff, self._current_appid),
                ),
                primary,
            ),
            "levels": levels,
            "requested_levels": requested_levels,
            "boost_mode": eff["mode"],
            "global_levels": global_levels,
            "global_requested_levels": global_requested_levels,
            "global_boost_mode": geff["mode"],
            "auto_config": self._reported_auto_config(self._current_appid),
            "global_auto_config": self._reported_auto_config(None),
            "auto_target_max_fps": self._auto_target_max_fps(),
            # The learned band for this game (powers the separate TDP suggestion card).
            # The battery↔performance dial that picks a value inside it is now LOCAL UI
            # state — applying it is a fixed manual setpoint, not a loop parameter.
            "learned": self._tdp_learned_info(self._current_appid),
            "presets": self._tdp_presets(self._automatic_limits(safe_limits)),
            # Selectable firmware performance modes; empty on devices without them.
            "firmware_modes": self._firmware_choices(),
            "firmware_mode": self._firmware_mode(),
            "low_battery_hold": {
                "available": hold_available,
                "enabled": hold_enabled,
                "active": hold_active,
                "verified": hold_active and hold_verified,
                "status": (
                    "recovery_pending"
                    if self._low_battery_hold_recovery_pending
                    else "verified" if hold_active and hold_verified
                    else "unverified" if hold_active
                    else "failed" if (
                        self._low_battery_hold_last_failure
                        and (
                            self._low_battery_hold_backend is not None
                            or low_battery_hold.active
                        )
                    ) or (
                        low_battery_hold.active
                        and self._tdp_status == "rejected"
                    )
                    else "inactive"
                ),
                "applied_w": applied_w if hold_active and hold_verified else None,
                "reason": self._low_battery_hold_last_failure or low_battery_hold.reason,
            },
            "ownership": self._tdp_ownership_state(observation),
            # Master switch + one-time-notice flags (durable across reboot; the
            # frontend gates monitor-only mode + the first-run modals off these).
            "game_power_owner": self._game_power_owner_state(),
            "tdp_control_enabled": self._tdp_control_on(),
            "seen_autotdp_notice": bool(self._settings.get("seen_autotdp_notice", False)),
            "seen_tdp_conflict_takeover": bool(
                self._settings.get("seen_tdp_conflict_takeover", False)),
            "hide_tdp_steamos_card": bool(
                self._settings.get("hide_tdp_steamos_card", False)),
            "charger_unstable": self._charger_unstable_state(),
            "kernel_support": self._kernel_support_state(),
        }

    def _tdp_ownership_state(self, observation):
        requested = (
            dict(self._tdp_targets.requested)
            if self._tdp_targets is not None
            else {}
        )
        target = (
            dict(self._tdp_targets.target)
            if self._tdp_targets is not None
            else {}
        )
        applied = {}
        observation_backend = self._tdp_observation_backend()
        primary = observation.surfaces.get(observation_backend.name, {})
        for rail, reading in primary.items():
            applied[rail] = self._confirmed_watts(reading)
        low_battery_locked = self._tdp_low_battery_locked()
        return {
            "status": "rejected" if low_battery_locked else self._tdp_status,
            "reason": "low_battery" if low_battery_locked else self._tdp_reason,
            "requested": requested,
            "target": target,
            "applied": applied,
            "surfaces": observation.as_dict()["surfaces"],
            "conflict_persistent": self._tdp_conflict_persistent,
            "failures": self._tdp_reconcile_memory.failures,
            "game_owner": self._game_power_owner_state(),
            "handoff_required": self._os_id == "anatase",
            "external_owner": self._tdp_external_owner,
            "overshoot": self._overshoot_view(),
            "menu_floor": bool(self._tdp_menu_rail_floors()) and self._tdp_menu_context(),
            "low_battery_limited": low_battery_locked or (
                self._battery_charge_low
                and bool(getattr(self._tdp_backend, "low_battery_pins_rails", False))
            ),
        }

    def _overshoot_clock(self):
        return getattr(self, "_tdp_overshoot_clock", None) or time.monotonic()

    def _overshoot_view(self):
        monitor = self._overshoot_monitor()
        last = monitor.last
        clock = self._overshoot_clock()
        if (
            last is None
            or self._current_appid is None
            or monitor.observed_at is None
            or clock - monitor.observed_at > _OVERSHOOT_VIEW_STALE_S
        ):
            return None
        age = clock - float(last["at"])
        if last["state"] == "restored" and age > 90.0:
            return None
        return {
            "state": last["state"],
            "target_w": last["target_w"],
            "peak_w": last["peak_w"],
            "age_s": round(age, 1),
        }

    @staticmethod
    def _auto_focus_kind(focus):
        if focus is None:
            return None
        return "steam" if focus == "steam" else "game"

    def _auto_report_event(self, event, now):
        if not isinstance(event, dict):
            return None
        out = {
            key: event.get(key)
            for key in (
                "state",
                "reason",
                "setpoint",
                "fps",
                "target_fps",
                "signal_age_s",
                "seed_source",
                "seed_watts",
                "held_watts",
                "pending_min_fps",
            )
        }
        out["focus"] = self._auto_focus_kind(event.get("focus"))
        try:
            out["age_s"] = round(max(0.0, now - float(event["at"])), 3)
        except (KeyError, TypeError, ValueError, OverflowError):
            out["age_s"] = None
        return out

    def _auto_tdp_diagnostics(self, tdp_state, power_state):
        tdp_state = tdp_state if isinstance(tdp_state, dict) else {}
        power_state = power_state if isinstance(power_state, dict) else {}
        now = _monotonic()
        status = dict(getattr(self, "_auto_status", {}) or {})
        config = tdp_state.get("auto_config")
        config = config if isinstance(config, dict) else {}
        auto_limits = tdp_state.get("auto_limits")
        auto_limits = auto_limits if isinstance(auto_limits, dict) else {}
        ownership = tdp_state.get("ownership")
        ownership = ownership if isinstance(ownership, dict) else {}
        enabled = config.get("enabled")
        if enabled is None:
            enabled = power_state.get("auto_tdp")
        supported = tdp_state.get("supports_auto_tdp")
        if supported is None:
            supported = tdp_state.get("auto_supported")

        transitions = [
            self._auto_report_event(event, now)
            for event in list(getattr(self, "_auto_transitions", ()))
        ]
        transitions = [event for event in transitions if event is not None]
        samples = [
            self._auto_report_event(event, now)
            for event in list(getattr(self, "_auto_history", ()))
        ]
        samples = [event for event in samples if event is not None]
        last_pre_ui = self._auto_report_event(
            getattr(self, "_auto_last_pre_ui", None),
            now,
        )
        if last_pre_ui is None:
            last_pre_ui = next(
                (
                    event
                    for event in reversed(samples)
                    if event.get("reason") != "ui_active"
                ),
                None,
            )

        stats_diagnostics = getattr(self._gamescope_stats, "diagnostics", None)
        signal = stats_diagnostics() if callable(stats_diagnostics) else {}
        signal = dict(signal) if isinstance(signal, dict) else {}
        signal["reader_requested"] = bool(self._auto_stats_reader_active)
        gpu_diagnostics = getattr(self._power_reader, "gpu_diagnostics", None)
        gpu_activity = gpu_diagnostics() if callable(gpu_diagnostics) else None
        if isinstance(gpu_activity, dict):
            signal["gpu_activity"] = gpu_activity
        signal_source = last_pre_ui if status.get("reason") == "ui_active" else status
        if signal_source:
            signal["focus"] = self._auto_focus_kind(signal_source.get("focus"))
            if signal.get("fps") is None:
                signal["fps"] = signal_source.get("fps")
            if signal.get("sample_age_s") is None:
                signal["sample_age_s"] = signal_source.get("signal_age_s")

        on_ac = tdp_state.get("on_ac")
        active_max = auto_limits.get("max_ac") if on_ac else auto_limits.get("max")
        minimum = auto_limits.get("min")
        configured_minimum = config.get("min_tdp")
        configured_maximum = config.get("max_tdp")
        if minimum is not None and active_max is not None:
            if configured_minimum is not None:
                minimum = max(minimum, min(configured_minimum, active_max))
            if configured_maximum is not None:
                active_max = max(
                    auto_limits.get("min"),
                    min(configured_maximum, active_max),
                )
        try:
            learning = self._auto_learning.diagnostics(
                self._current_appid,
                config.get("target_fps") or status.get("target_fps") or 40,
                bool(on_ac),
                minimum if minimum is not None else 0,
                active_max if active_max is not None else minimum or 0,
            )
        except Exception as error:  # noqa: BLE001
            learning = {"error": type(error).__name__}
        learning = {
            "enabled": bool(self._settings.get("telemetry_enabled", True)),
            "active": bool(self._learning_active()),
            "seed_source": status.get("seed_source"),
            "seed_watts": status.get("seed_watts"),
            **learning,
        }

        game_present = self._current_appid is not None
        module_enabled = self._module_enabled("autoTdp")
        profile_enabled = bool(enabled)
        firmware_custom = self._firmware_mode() == _CUSTOM_MODE
        control_enabled = self._tdp_control_on()
        write_authorized = self._tdp_write_authorized()
        eco_clear = not bool(self._settings.get("eco_enabled"))
        eligible = bool(
            game_present
            and module_enabled
            and profile_enabled
            and firmware_custom
            and control_enabled
            and write_authorized
            and eco_clear
            and supported
        )
        task = getattr(self, "_auto_task", None)
        last_tick = getattr(self, "_auto_last_tick_at", None)
        retry_at = float(getattr(self, "_auto_apply_retry_at", 0.0) or 0.0)
        blocked = bool(getattr(self, "_auto_apply_blocked", False))
        active = bool(
            getattr(self, "_auto_controller", None) is not None
            and self._auto_setpoint is not None
            and eligible
        )

        return {
            "schema": 1,
            "supported": supported,
            "enabled": enabled,
            "eligible": eligible,
            "active": active,
            "state": status.get("state"),
            "reason": status.get("reason"),
            "target_fps": status.get("target_fps") or config.get("target_fps"),
            "fps": status.get("fps"),
            "signal_age_s": status.get("signal_age_s"),
            "setpoint_w": status.get("setpoint", power_state.get("setpoint")),
            "applied_w": tdp_state.get("applied_w", power_state.get("applied")),
            "on_ac": on_ac,
            "profile_scope": (
                "global"
                if not game_present
                else "follow_global"
                if tdp_state.get("follows_global")
                else "game"
            ),
            "configured": {
                "target_fps": config.get("target_fps"),
                "initial_tdp_w": config.get("initial_tdp"),
                "min_tdp_w": config.get("min_tdp"),
                "max_tdp_w": config.get("max_tdp"),
            },
            "effective_range": {"min_w": minimum, "max_w": active_max},
            "gates": {
                "game_present": game_present,
                "module_enabled": module_enabled,
                "profile_enabled": profile_enabled,
                "firmware_custom": firmware_custom,
                "control_enabled": control_enabled,
                "write_authorized": write_authorized,
                "eco_clear": eco_clear,
            },
            "signal": signal,
            "apply": {
                "confirmed": bool(getattr(self, "_auto_applied", False)),
                "blocked": blocked,
                "attempts": int(getattr(self, "_auto_apply_attempts", 0)),
                "retry_in_s": round(max(0.0, retry_at - now), 3) if blocked else 0.0,
                "exhausted": bool(
                    getattr(self, "_auto_apply_exhausted", False)
                ),
                "tdp_status": ownership.get("status"),
                "tdp_reason": ownership.get("reason"),
            },
            "ui": {
                "active": bool(self._ui_active),
                "focus_hold": bool(self._auto_focus_hold_active),
                "held_watts": status.get("held_watts"),
            },
            "learning": learning,
            "task": {
                "alive": bool(task is not None and not task.done()),
                "last_tick_age_s": (
                    round(max(0.0, now - float(last_tick)), 3)
                    if last_tick is not None
                    else None
                ),
                "last_error": getattr(self, "_auto_last_error", None),
            },
            "last_pre_ui": last_pre_ui,
            "transitions": transitions,
            "samples": samples,
        }

    def _tdp_diagnostics(self):
        return {
            "generation": self._tdp_generation,
            "backend": self._tdp_backend.name,
            "backend_descriptor": self._tdp_backend_diagnostics(),
            "backend_history": list(self._tdp_backend_history),
            "desktop_recognition_migration": {
                "pending": bool(
                    getattr(self, "_desktop_recognition_migration_pending", False)
                ),
                "last_failure": getattr(
                    self,
                    "_desktop_recognition_migration_last_failure",
                    None,
                ),
            },
            "history": list(self._tdp_history),
            "menu_rail_floors": {
                "floors": self._tdp_menu_rail_floors(),
                "active": self._tdp_menu_context(),
            },
            "overshoot": {
                **self._overshoot_monitor().as_dict(),
                "profile_change": self._platform_profile_watch().last_change,
            },
            "measured_power": {
                "capable": self._measured_power_capable(),
                "active": self._measured_route_active(),
                "verdict": (
                    self._measured_verdict.as_dict()
                    if self._measured_verdict is not None
                    else None
                ),
                "exceeded": list(self._measured_history),
                "external_writer": self._measured_external_writer,
            },
            "auto": {
                "status": dict(self._auto_status),
                "history": list(self._auto_history),
            },
            "steam_download_mode": self._steam_download_hold.diagnostics(),
            "steamdeck_ppt": {
                "previous": self._settings.get("steamdeck_ppt_previous"),
                "overclock": self._steamdeck_overclock_state(),
                "recovery_blocked": bool(
                    getattr(self, "_steamdeck_ppt_recovery_blocked", False)
                ),
                "last_failure": getattr(self, "_steamdeck_ppt_last_failure", None),
                "history": list(getattr(self, "_steamdeck_ppt_history", ())),
            },
        }

    @staticmethod
    def _probe_tdp_candidate(candidate) -> dict:
        probe = getattr(candidate, "probe", None)
        if not callable(probe):
            return {"ready": bool(candidate.supported), "error": None}
        try:
            return {"ready": bool(probe()), "error": None}
        except Exception as error:  # noqa: BLE001
            decky.logger.warning(
                "TDP backend probe failed (%s): %s",
                candidate.name,
                type(error).__name__,
            )
            return {"ready": False, "error": type(error).__name__}

    def _record_tdp_backend_transition(
        self,
        previous,
        probe,
        release,
        replacement,
        replacement_probe,
        outcome,
        handoff=None,
    ) -> None:
        event = {
            "at": round(time.monotonic(), 3),
            "previous": previous.name,
            "probe": dict(probe),
            "release": release,
            "selected": replacement.name if replacement is not None else None,
            "selection_trace": [
                dict(item)
                for item in getattr(replacement, "probe_trace", ())
            ],
            "replacement_probe": replacement_probe,
            "outcome": outcome,
            "handoff": handoff,
        }
        last = self._tdp_backend_history[-1] if self._tdp_backend_history else None
        if last is not None and all(
            last.get(key) == value for key, value in event.items() if key != "at"
        ):
            last["repeats"] = last.get("repeats", 0) + 1
            last["last_at"] = event["at"]
            return
        self._tdp_backend_history.append(event)
        log = decky.logger.info if outcome == "reselected" else decky.logger.warning
        log(
            "TDP backend transition %s",
            json.dumps(event, sort_keys=True, separators=(",", ":")),
        )

    def _replace_unviable_tdp_backend(self, previous, probe) -> bool:
        if getattr(previous, "safety_locked", False):
            recovered = self._recover_tdp_backend_if_owned()
            if recovered:
                retry = self._probe_tdp_candidate(previous)
                if retry["ready"]:
                    self._tdp_status = "settling"
                    self._tdp_reason = ""
                    self._record_tdp_backend_transition(
                        previous,
                        retry,
                        None,
                        previous,
                        retry,
                        "recovered",
                    )
                    return True
            self._tdp_status = "unsupported"
            self._tdp_reason = "recovery_pending"
            self._record_tdp_backend_transition(
                previous, probe, None, None, None, "recovery_pending"
            )
            return False
        not_honored = bool(getattr(previous, "measured_not_honored", False))
        selection_ready = getattr(previous, "selection_ready", None)
        if callable(selection_ready) and not not_honored:
            try:
                route_viable = bool(selection_ready())
            except Exception as error:  # noqa: BLE001
                route_viable = False
                decky.logger.warning(
                    "TDP route viability check failed (%s): %s",
                    previous.name,
                    type(error).__name__,
                )
            if route_viable:
                self._tdp_status = "unsupported"
                self._tdp_reason = "temporarily_unready"
                self._record_tdp_backend_transition(
                    previous,
                    probe,
                    None,
                    None,
                    None,
                    "temporarily_unready",
                )
                return False
        if self._tdp_backend_used and not not_honored and not getattr(
            previous,
            "reselection_safe_after_use",
            False,
        ):
            self._tdp_status = "unsupported"
            self._tdp_reason = "backend_in_use"
            handoff = self._restore_hhd_after_tdp_route_loss()
            if handoff is not None and not handoff.get("ok"):
                self._tdp_status = "rejected"
                self._tdp_reason = "handoff_failed"
            self._record_tdp_backend_transition(
                previous,
                probe,
                None,
                None,
                None,
                "backend_in_use",
                handoff,
            )
            return False
        if not self._desktop_power.can_replace_cpu_backend():
            self._tdp_status = "unverifiable"
            self._tdp_reason = "desktop_power_owned"
            self._record_tdp_backend_transition(
                previous, probe, None, None, None, "desktop_power_owned"
            )
            return False
        release = getattr(previous, "release", None)
        released = True
        release_error = None
        if callable(release):
            try:
                released = bool(trace_tdp_operation(previous, "release_replace", release))
            except Exception as error:  # noqa: BLE001
                released = False
                release_error = type(error).__name__
                decky.logger.warning(
                    "TDP backend release failed (%s): %s",
                    previous.name,
                    release_error,
                )
        release_result = {"ok": released}
        if release_error is not None:
            release_result["error"] = release_error
        if not released:
            self._tdp_status = "rejected"
            self._tdp_reason = "release_failed"
            self._record_tdp_backend_transition(
                previous,
                probe,
                release_result,
                None,
                None,
                "release_failed",
            )
            return False
        self._tdp_backend_used = False
        self._advance_tdp_generation()
        self._tdp_targets = None
        self._tdp_observation = TdpObservation(
            readable=bool(getattr(previous, "readback", True)),
        )
        self._tdp_observation_at = float("-inf")
        self._tdp_conflict_persistent = False
        selection_error = None
        try:
            replacement = tdp_factory.select_backend(
                self._device,
                os_id=self._os_id,
                desktop_ceiling_hint_w=handoff_cpu_ceiling_w(
                    self._settings.get("desktop_power_handoff")),
            )
        except Exception as error:  # noqa: BLE001
            selection_error = type(error).__name__
            decky.logger.warning(
                "TDP backend selection failed: %s",
                selection_error,
            )
            replacement = NullBackend("backend selection failed")
            replacement.probe_trace = ({
                "candidate": "factory",
                "backend": None,
                "supported": False,
                "error": selection_error,
            },)
        self._desktop_power.replace_cpu_backend(replacement)
        self._tdp_backend = replacement
        self._reset_power_values_on_unit_change()
        self._tdp_observation = TdpObservation(
            readable=bool(getattr(replacement, "readback", True)),
        )
        self._tdp_observation_at = float("-inf")
        self._tdp_conflict_persistent = False
        if not self._recover_tdp_backend_if_owned():
            self._tdp_status = "unsupported"
            self._tdp_reason = "recovery_pending"
            self._record_tdp_backend_transition(
                previous,
                probe,
                release_result,
                replacement,
                None,
                "recovery_pending",
            )
            return False
        replacement_probe = self._probe_tdp_candidate(replacement)
        ready = replacement_probe["ready"]
        if ready:
            self._tdp_status = "settling"
            self._tdp_reason = ""
            outcome = "reselected"
        else:
            self._tdp_status = "unsupported"
            if selection_error is not None:
                self._tdp_reason = "selection_failed"
                outcome = "selection_failed"
            else:
                self._tdp_reason = "readback_unavailable"
                outcome = "replacement_unready"
        handoff = None if ready else self._restore_hhd_after_tdp_route_loss()
        if handoff is not None and not handoff.get("ok"):
            self._tdp_status = "rejected"
            self._tdp_reason = "handoff_failed"
        self._record_tdp_backend_transition(
            previous,
            probe,
            release_result,
            replacement,
            replacement_probe,
            outcome,
            handoff,
        )
        return ready

    async def _probe_tdp_backend(self, *, force: bool = False) -> bool:
        if not self._tdp_device_allows_control():
            return False
        async with self._tdp_probe_lock:
            backend = self._tdp_backend
            now = _monotonic()
            if not force and now < self._tdp_reprobe_at:
                return False
            probe = getattr(backend, "probe", None)
            if (
                callable(probe)
                and not force
                and not getattr(backend, "probe_pending", True)
            ):
                return bool(backend.supported)
            probe_result = await self._offload_call(
                lambda: self._probe_tdp_candidate(backend)
            )
            if probe_result["ready"]:
                self._tdp_reprobe_at = 0.0
                return True
            ready = bool(await self._offload_call(
                lambda: self._replace_unviable_tdp_backend(
                    backend,
                    probe_result,
                )
            ))
            self._tdp_reprobe_at = (
                0.0 if ready else now + _TDP_BACKEND_REPROBE_S
            )
            self._start_tdp_guard_loop()
            return ready

    def _tdp_delayed_recovery_pending(self) -> bool:
        return bool(
            self._os_id == "bazzite"
            and self._device.key == "legion_go_2"
            and self._tdp_backend.name == "firmware-attr:lenovo-wmi-other"
            and getattr(self._tdp_backend, "safety_locked", False)
        )

    async def _retry_delayed_tdp_recovery(self) -> bool:
        if not self._tdp_delayed_recovery_pending():
            return False
        recovered = bool(
            await self._offload_call(self._recover_tdp_runtime_transaction)
        )
        if recovered:
            self._advance_tdp_generation()
            self._tdp_targets = None
            self._tdp_status = "settling"
            self._tdp_reason = ""
            self._start_tdp_guard_loop()
        return recovered

    def _recover_tdp_runtime_transaction(self) -> bool:
        if not getattr(self._tdp_backend, "safety_locked", False):
            return True
        recover = getattr(self._tdp_backend, "recover_runtime_transaction", None)
        if not callable(recover):
            return True
        try:
            backend = self._tdp_backend
            backend.read_power_source = _power_source
            if self._capped_ryzenadj_max() is not None and (
                not getattr(backend, "has_capped_transaction", False)
                or not self._capped_tdp_owner_clear()
            ):
                decky.logger.warning("FLIP 1S DS TDP recovery deferred: ownership unconfirmed")
                return False
            result = trace_tdp_operation(
                self._tdp_backend, "recover", recover,
                recovery_owner={
                    "status": "unknown",
                    "source": "not_observed_for_recovery",
                    "runtime_external_owner": self._tdp_external_owner,
                } if (
                    self._device.key == "legion_go_2"
                    and backend.name == "firmware-attr:lenovo-wmi-other"
                ) else None,
            )
        except Exception as error:  # noqa: BLE001
            decky.logger.error(
                "Interrupted TDP transaction recovery failed: %s",
                type(error).__name__,
            )
            return False
        ok = bool(isinstance(result, dict) and result.get("ok"))
        log = decky.logger.info if ok else decky.logger.warning
        detail = result.get("detail") if isinstance(result, dict) else "invalid response"
        log("Interrupted TDP transaction recovery: %s", detail)
        return ok

    def _recover_tdp_backend_if_owned(self) -> bool:
        if not getattr(self._tdp_backend, "safety_locked", False):
            return True
        if not self._tdp_write_authorized():
            return False
        return self._recover_tdp_runtime_transaction()

    def _tdp_supported(self) -> bool:
        if getattr(self, "_low_battery_hold_recovery_pending", False):
            return False
        if not self._tdp_backend.supported:
            return False
        ready = getattr(self._tdp_backend, "ready", None)
        if not callable(ready):
            return True
        try:
            return bool(ready())
        except Exception:  # noqa: BLE001
            return False

    def _auto_tdp_supported(self) -> bool:
        if not self._tdp_supported():
            return False
        if (
            getattr(self._tdp_backend, "readback", True)
            and getattr(self._tdp_backend, "auto_tdp_safe", True)
            and getattr(self._tdp_backend, "auto_tdp_supported", True)
        ):
            return True
        return self._measured_power_capable()

    def _measured_power_capable(self) -> bool:
        backend = self._tdp_backend
        if not getattr(backend, "measured_verification", False):
            return False
        if getattr(backend, "measured_not_honored", False):
            return False
        if self._device.is_generic or self._device.key in ("desktop_pc", "steam_machine"):
            return False
        now = _monotonic()
        checked_at = getattr(self, "_measured_power_source_at", None)
        if (
            getattr(self, "_measured_power_source", None) is None
            or checked_at is None
            or now - checked_at >= _MEASURED_SOURCE_RECHECK_S
        ):
            try:
                self._measured_power_source = bool(self._power_reader.apu_power_source())
            except Exception:  # noqa: BLE001
                self._measured_power_source = False
            self._measured_power_source_at = now
        return self._measured_power_source

    def _measured_route_active(self) -> bool:
        return bool(
            self._measured_power_capable()
            and not getattr(self._tdp_backend, "readback", True)
        )

    def _reset_measured_watch(self, target, now):
        self._measured_watch.reset(target, now)
        self._measured_exceeded = 0

    async def _measured_power_tick(self) -> None:
        now = _monotonic()
        backend = self._tdp_backend
        generation = self._tdp_generation
        targets = self._tdp_targets
        target = targets.target.get("pl1") if targets is not None else None
        if (
            self._current_appid is None
            or target is None
            or not self._measured_route_active()
            or not self._tdp_supported()
        ):
            self._reset_measured_watch(None, now)
            self._measured_verdict = None
            return
        if now < self._measured_hold_until:
            return
        if self._measured_watch.target_w != int(target):
            self._reset_measured_watch(target, now)
        watts = await asyncio.to_thread(self._power_reader.read_watts)
        if self._tdp_backend is not backend or self._tdp_generation != generation:
            self._reset_measured_watch(None, now)
            return
        verdict = self._measured_watch.feed(watts, now)
        self._measured_verdict = verdict
        if verdict.state == "within_limit":
            self._measured_exceeded = 0
            return
        if verdict.state != "exceeded":
            return
        self._measured_exceeded += 1
        event = {
            "at": round(now, 3),
            "backend": backend.name,
            "episode": self._measured_exceeded,
            **verdict.as_dict(),
        }
        self._measured_history.append(event)
        decky.logger.warning(
            "TDP limit exceeded by measured power %s",
            json.dumps(event, sort_keys=True, separators=(",", ":")),
        )
        if self._measured_exceeded <= _MEASURED_REASSERTS:
            self._measured_watch.reset(target, now)
            await self._apply_tdp_now("measured-reassert")
            return
        async with self._tdp_probe_lock:
            if (
                self._tdp_backend is not backend
                or self._tdp_generation != generation
                or self._current_appid is None
                or not self._tdp_control_on()
                or not self._measured_route_active()
            ):
                self._reset_measured_watch(None, _monotonic())
                return
            left = await self._offload_call(lambda: self._leave_route_not_honored(backend))
            self._reset_measured_watch(target, _monotonic())
            if left:
                self._start_tdp_guard_loop()

    def _external_tdp_writer(self) -> str | None:
        try:
            if self._powerstation_detector.tdp_active():
                return "powerstation"
        except Exception:  # noqa: BLE001
            pass
        if not self._hhd_present():
            return None
        try:
            return "hhd" if self._hhd_tdp_client.current_tdp_enable() else None
        except Exception:  # noqa: BLE001
            return None

    def _leave_route_not_honored(self, backend) -> bool:
        self._measured_exceeded = 0
        writer = self._external_tdp_writer()
        self._measured_external_writer = writer
        if writer is not None:
            self._measured_hold_until = _monotonic() + _MEASURED_EXTERNAL_HOLD_S
            self._tdp_reason = f"external_writer:{writer}"
            return False
        verdict = self._measured_verdict
        detail = json.dumps(
            verdict.as_dict() if verdict is not None else {},
            sort_keys=True,
            separators=(",", ":"),
        )
        if not tdp_factory.mark_route_not_honored(self._device, backend.name, detail):
            return False
        backend.measured_not_honored = True
        ready = self._replace_unviable_tdp_backend(
            backend,
            {"ready": False, "error": "limit_not_honored"},
        )
        if getattr(self._tdp_backend, "measured_not_honored", False):
            self._tdp_reason = "limit_not_honored"
        return ready

    def _tdp_backend_diagnostics(self):
        errors = {}
        try:
            limits = self._limits()
            limit_values = {
                "min": limits.min_w,
                "default": limits.default_w,
                "max": limits.max_w,
                "max_ac": limits.max_ac_w,
            }
            limits_source = "backend"
        except Exception as exc:  # noqa: BLE001
            errors["limits"] = type(exc).__name__
            limit_values = {
                "min": self._device.tdp_min,
                "default": self._device.tdp_default,
                "max": self._device.tdp_max,
                "max_ac": self._device.tdp_max_charger,
            }
            limits_source = "profile_fallback"
        try:
            level_limits = self._tdp_backend.level_limits()
        except Exception as exc:  # noqa: BLE001
            errors["level_limits"] = type(exc).__name__
            level_limits = {}
        backend_diagnostics = getattr(self._tdp_backend, "diagnostics", None)
        try:
            backend_detail = backend_diagnostics() if callable(backend_diagnostics) else {}
        except Exception as exc:  # noqa: BLE001
            errors["backend_diagnostics"] = type(exc).__name__
            backend_detail = {}
        try:
            levels = self._tdp_backend.physical_levels(
                self._tdp_profiles.effective(None)
            )
            rails = sorted(levels)
        except Exception as exc:  # noqa: BLE001
            errors["rails"] = type(exc).__name__
            rails = []
        hold = self._low_battery_hold_decision()
        sidecar = getattr(self, "_low_battery_hold_backend", None)
        sidecar_diagnostics = getattr(sidecar, "diagnostics", None)
        if sidecar is None:
            sidecar_detail = None
        else:
            try:
                details = sidecar_diagnostics() if callable(sidecar_diagnostics) else {}
            except Exception as exc:  # noqa: BLE001
                details = {"diagnostics_error": type(exc).__name__}
            sidecar_detail = {
                "backend": getattr(sidecar, "name", "unknown"),
                "supported": bool(getattr(sidecar, "supported", False)),
                **details,
            }
        observation_backend = sidecar if sidecar is not None else self._tdp_backend
        hold_verified = self._tdp_targets_match_observation(
            self._tdp_observation,
            observation_backend,
        )
        hold_active = (
            hold.active
            and not self._low_battery_hold_recovery_pending
            and (
                self._low_battery_sidecar_active()
                and not self._low_battery_hold_last_failure
                if sidecar is not None
                else hold_verified
            )
        )
        return {
            "device_key": self._device.key,
            "generic": bool(self._device.is_generic),
            "vendor": self._device.vendor,
            "backend": self._tdp_backend.name,
            "supported": self._tdp_supported(),
            "readback": bool(getattr(self._tdp_backend, "readback", True)),
            "primary_rail": getattr(self._tdp_backend, "primary_rail", "pl1"),
            "rails": rails,
            "guard_interval_s": float(
                getattr(self._tdp_backend, "guard_interval_s", 0.0)
            ),
            "heartbeat_s": getattr(self._tdp_backend, "heartbeat_s", None),
            "authoritative_reassert_s": getattr(
                self._tdp_backend,
                "authoritative_reassert_s",
                None,
            ),
            "low_battery_hold": {
                "strategy": self._low_battery_hold_capability_strategy(),
                "enabled": self._settings.get("low_battery_tdp_hold") is True,
                "active": hold_active,
                "verified": hold_active and hold_verified,
                "recovery_pending": self._low_battery_hold_recovery_pending,
                "reason": self._low_battery_hold_last_failure or hold.reason,
                "battery_percent": hold.battery_percent,
                "sidecar": sidecar_detail,
            },
            "read_tolerance_w": int(
                getattr(self._tdp_backend, "read_tolerance_w", 0)
            ),
            "limits": limit_values,
            "limits_source": limits_source,
            "level_limits": level_limits,
            "backend_detail": backend_detail,
            "rail_floors": dict(
                getattr(self._tdp_backend, "_rail_floors", {}) or {}
            ),
            "probe_trace": [
                dict(item)
                for item in getattr(self._tdp_backend, "probe_trace", ())
            ],
            "errors": errors,
        }

    def _log_tdp_backend_diagnostics(self):
        descriptor = self._tdp_backend_diagnostics()
        encoded = json.dumps(
            descriptor,
            sort_keys=True,
            separators=(",", ":"),
        )
        log = (
            decky.logger.info
            if descriptor["supported"] and not descriptor["errors"]
            else decky.logger.warning
        )
        log("TDP backend %s", encoded)

    def _tdp_presets(self, limits) -> dict:
        """Quick-preset watts for the arc's preset buttons. Curated per-model values
        (device profile) when present, else derived from the rail limits. Clamped to
        the rail so a preset can never sit above the active ceiling."""
        p = self._device.tdp_presets
        if len(p) == 4:
            quiet, balanced, turbo, turbo_ac = p
        else:
            quiet, balanced = limits.min_w, limits.default_w
            turbo, turbo_ac = limits.max_w, limits.max_ac_w
        return {"quiet": limits.clamp(quiet), "balanced": limits.clamp(balanced),
                "turbo": limits.clamp(turbo), "turbo_ac": limits.clamp(turbo_ac)}

    def _resolve_scope(self, scope, appid):
        """Normalize scope/appid; returns scope or None if invalid."""
        if scope not in ("global", "game"):
            self._journal_ignored("invalid_scope", scope=scope, appid=appid)
            return None
        if scope == "game" and appid is None:
            return "global"
        if scope == "game" and appid is not None:
            self._set_current_appid(appid)
        return scope

    @staticmethod
    def _apply_result(res) -> dict:
        response = {"requested_w": res.requested_w, "applied_w": res.applied_w,
                    "ok": res.ok, "detail": res.detail}
        if getattr(res, "failure_kind", None):
            response["failure_kind"] = res.failure_kind
        return response

    async def set_tdp_watts(
        self, watts: int, scope: str, appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        rejected = self._reject_over_capped_tdp(watts)
        if rejected is not None:
            return rejected
        if (
            context_appid is not _RPC_CONTEXT_UNSET and scope != "global"
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": "stale-context"}
        if not self._tdp_control_on():
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": "tdp-control-disabled"}
        if scope == "game" and not self._game_power_write_allowed():
            return {"requested_w": watts, "applied_w": None, "ok": False, "detail": "game-power-owner"}
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": f"unknown scope: {scope}"}
        self._note_tdp_choice(resolved, appid)
        return await self._choose_tdp_watts(watts, resolved, appid)

    async def _choose_tdp_watts(self, watts, scope, appid) -> dict:
        if self._game_power_write_allowed():
            self._clear_eco()  # manual TDP change exits download mode (after scope is valid)
        self._keep_tdp_watts(watts, scope, appid)
        return self._apply_result(await self._apply_tdp_now("manual-watts"))

    def _keep_tdp_watts(self, watts, scope, appid, *, on_charger=False) -> None:
        """Kept even while the chip can't take it. `on_charger`: kept as the charger's, whatever powers it now."""
        if self._game_power_write_allowed():
            self._exit_firmware_mode()  # moving the slider means "I want custom"
        active = self._active_max(self._limits(), on_charger or read_on_ac())
        self._tdp_profiles.set_pl1(scope, self._clamp_tdp_request(watts, active), appid=appid)

    def _manages_tdp_in_watts(self, *, later=False) -> bool:
        """`later`: also while Panel does not power the game, or it is not known yet."""
        return (
            bool(getattr(self._tdp_backend, "supported", False))
            and getattr(self._tdp_backend, "unit", "W") == "W"
            and self._tdp_control_on()
            and (later or self._game_power_write_allowed())
            and not self._tdp_yielded
        )

    def _shares_tdp_with_steam(self) -> bool:
        return self._manages_tdp_in_watts() and not self._tdp_mirrors_machine()

    def _steam_tdp_sync_state(self) -> dict:
        """`watts` is None while Panel picks the power by itself: Steam's slider is left alone.
        `release`: Panel manages no power now, so Steam's slider goes back to how Panel found it.
        `steams_profile`: the game's own profile, when it came from Steam."""
        appid = self._current_appid
        # SteamOS writes what its slider shows: before Panel notes the machine's power, that would replace it.
        active = self._shares_tdp_with_steam() and self._tdp_write_authorized() and self._tdp_profiles.holds_power(self._kept_source())
        if self._game_power_write_allowed():
            release = not self._tdp_control_on() or self._tdp_yielded or self._tdp_mirrors_machine()
        else:
            release = self._steam_owns_game_power()
        # Steam answers by writing its limit again, which has to land after what Panel gives back.
        release = release and not getattr(self, "_tdp_handing_back", False)
        state = {
            "active": active, "appid": appid, "watts": None, "max": None, "release": release,
            "steams_profile": self._tdp_profiles.steams_game_profile(appid),
        }
        if not active:
            return state
        levels, maximum, on_ac = self._effective_levels(appid)
        state.update(
            watts=None if self._panel_picks_power(appid) else int(levels["pl1"]),
            max=int(min(maximum, self._active_max(self._safe_limits(), on_ac))),
        )
        return state

    async def get_steam_tdp_sync(self) -> dict:
        self._init()
        state = await asyncio.to_thread(self._steam_tdp_sync_state)
        self._steam_tdp_announced = state  # what the slider acts on: any later change is announced
        return state

    async def get_steam_slider_loans(self) -> dict:
        self._init()
        loans = self._settings.get("steam_slider_loans")
        return loans if isinstance(loans, dict) else {}

    async def keep_steam_slider_loans(self, loans) -> bool:
        """How Steam's slider was before Panel moved it. Steam's own storage loses it if Steam restarts right after.
        False: not on the disk yet, so the slider has to wait."""
        self._init()
        if not isinstance(loans, dict):
            return False
        self._settings["steam_slider_loans"] = loans
        return self._store.save_or_keep(self._settings)

    async def adopt_steam_tdp(
        self, watts, context_appid=None, game_only=False, age_s=0.0, left_behind=False,
    ) -> dict:
        """`watts` None: the user turned Steam's limit off. `game_only`: in the game's own Steam profile;
        None while Steam does not say, so it goes wherever the game takes its power from.
        `age_s`: how long ago it was moved. `left_behind`: in a game that has closed or opened since."""
        self._init()
        if game_only is False and self._tdp_own_since.get(str(context_appid), 0.0) > time.monotonic() - age_s:
            # The game still followed the global power when this was moved.
            return await self._keep_steam_tdp_left_behind(watts, None, False, age_s)
        appid, moved_at = self._current_appid, time.monotonic() - age_s
        if context_appid != appid:
            if left_behind:
                return await self._keep_steam_tdp_left_behind(watts, context_appid, game_only, age_s)
            return {"ok": False, "detail": "stale-context"}
        # Steam's download mode does not count here: its power is also a value the user can
        # pick, and choosing watts ends it.
        store = self._tdp_profiles
        ownership = self._game_power_owner_state()
        owner = ownership["owner"]
        later = (owner == "steam" and game_only is False) or (owner == "unresolved" and not game_only)
        # The global slider, moved in a game given to Steam: Panel's once the game closes.
        past_the_game = later and owner == ownership["explicit_owner"]
        target = self._steam_edit_target(appid, game_only, past_the_game)
        if self._tdp_chosen_since(moved_at, target):
            return {"ok": False, "detail": "superseded"}
        # Edited in the global profile: the one the game got from Steam no longer counts.
        applies = None if game_only is False and store.steams_game_profile(appid) is not None else appid
        managed, holding, unchosen = await asyncio.to_thread(lambda: (
            self._manages_tdp_in_watts(later=later), self._tdp_idle_reason() is None, self._tdp_mirrors_machine(applies),
        ))
        if self._current_appid != appid:
            return await self._keep_steam_tdp_left_behind(watts, appid, game_only, time.monotonic() - moved_at)
        if self._game_power_owner_state()["owner"] != owner:
            return {"ok": False, "detail": "stale-context"}
        if self._tdp_chosen_since(moved_at, target):
            return {"ok": False, "detail": "superseded"}
        managed = managed and self._tdp_control_on() and not self._tdp_yielded
        game_only = game_only and appid is not None
        if not managed or (unchosen and (later or (game_only and not holding))):
            return {"ok": False, "detail": "inactive"}
        unlimited = watts is None
        watts = self._steam_tdp_watts(watts)
        rejected = self._reject_over_capped_tdp(watts)
        if rejected is not None:
            return rejected
        if unchosen and not game_only:
            self._leave_steams_game_profile(appid, moved_at)
            return await self._take_machine_power_from_steam(watts, holding)
        if later or self._game_power_write_allowed():
            self._clear_eco()
        with store.saved_together():
            if game_only:
                store.enter_steams_game_profile(appid)
            elif game_only is False:
                self._leave_steams_game_profile(appid, moved_at)
            self._note_tdp_choice("global" if target is None else "game", target, moved_at)
            scope = self._end_auto_tdp_for(target)
            # Without a limit there is none on either power source.
            self._keep_tdp_watts(watts, scope, target, on_charger=unlimited)
        if scope == "global" and not later:
            await self._offload_call(lambda: self._leave_named_mode_for_steam(watts))
        return {**self._apply_result(await self._apply_tdp_now("manual-watts")), "scope": scope}

    def _steam_tdp_watts(self, watts) -> int:
        # The extra range past the maker's maximum is only for watts asked of Panel.
        maximum = self._active_max(self._safe_limits(), True)
        return maximum if watts is None else min(int(watts), maximum)

    def _note_tdp_choice(self, scope=None, appid=None, now=None) -> None:
        """Without a scope it counts for every profile."""
        profile = str(appid) if scope == "game" and appid is not None else scope
        now = now or time.monotonic()
        self._tdp_chosen_at = {**self._tdp_chosen_at, profile: now}
        if profile not in (None, "global") and self._tdp_profiles.is_following_global(profile):
            self._tdp_own_since = {**self._tdp_own_since, profile: now}
        self._tdp_profiles.note_chosen_at(_current_boot_id(), self._tdp_chosen_at, self._tdp_own_since)

    def _tdp_chosen_since(self, moment, target) -> bool:
        return any(self._tdp_chosen_at.get(profile, 0.0) > moment for profile in (None, target or "global"))

    def _leave_steams_game_profile(self, appid, moved_at) -> None:
        self._tdp_profiles.leave_steams_game_profile(appid, keep=self._tdp_chosen_at.get(str(appid), 0.0) > moved_at)

    def _steam_edit_target(self, appid, game_only, past_the_game):
        """The game whose profile an edit made in Steam belongs to, or None for the global one."""
        store = self._tdp_profiles
        if appid is None or past_the_game:
            return None
        if game_only is False and store.steams_game_profile(appid) is not None:
            return None
        return appid if game_only or not store.is_following_global(appid) else None

    def _end_auto_tdp_for(self, target) -> str:
        store, scope = self._tdp_profiles, "global" if target is None else "game"
        running = store.auto_tdp(self._current_appid)
        if store.auto_tdp(target):
            store.set_auto_tdp(scope, False, appid=target)
        if running and not store.auto_tdp(self._current_appid):
            self._reset_auto_session("disabled")
        return scope

    async def _keep_steam_tdp_left_behind(self, watts, appid, game_only, age_s) -> dict:
        """For the profile it was moved in, never for the one that applies now."""
        store, moved_at = self._tdp_profiles, time.monotonic() - age_s
        watts = self._steam_tdp_watts(watts)
        managed = await asyncio.to_thread(self._manages_tdp_in_watts, later=True)
        steams = self._steam_powers_game(appid, game_only)
        target = self._steam_edit_target(appid, game_only, steams)
        if self._tdp_chosen_since(moved_at, target):
            return {"ok": False, "detail": "superseded"}
        if (
            self._reject_over_capped_tdp(watts) is not None
            or (steams and game_only is not False)
            or (target is None and store.mirrors_machine(None))
            or not (managed and self._tdp_control_on() and not self._tdp_yielded)
        ):
            return {"ok": False, "detail": "inactive"}
        with store.saved_together():
            if game_only and appid is not None:
                store.enter_steams_game_profile(appid)
            elif game_only is False:
                self._leave_steams_game_profile(appid, moved_at)
            scope = self._end_auto_tdp_for(target)
            store.set_pl1(scope, self._clamp_tdp_request(watts, self._active_max(self._limits(), True)), appid=target)
        return {**self._apply_result(await self._apply_tdp_now("steam-sync")), "scope": scope}

    def _steam_rails(self, watts) -> tuple:
        return (self._clamp_tdp_request(watts, self._active_max(self._limits(), True)),) * 3

    def _owe_steams_choice(self, rails) -> None:
        """The firmware mode found before does not count any more either."""
        store = self._tdp_profiles
        for owed in filter(store.owes, store.loans):
            store.lend(owed, own=list(rails), mode=None, doubted_boot=None)

    def _leave_named_mode_for_steam(self, watts) -> None:
        """SteamOS cannot write its limit in a named mode: back in it, the chip would not match Steam's slider."""
        store = self._tdp_profiles
        modes = [loan.get("mode") for source, loan in store.loans.items() if store.owes(source)]
        if modes and _CUSTOM_MODE not in modes and self._tdp_backend.read_profile() == _CUSTOM_MODE:
            self._tdp_backend.disown()
            self._owe_steams_choice(self._steam_rails(watts))

    async def _take_machine_power_from_steam(self, watts, holding) -> dict:
        """Nothing chosen in Panel: what the user picks in Steam is the machine's power, for Panel to leave behind."""
        store, source, rails = self._tdp_profiles, self._kept_source(), self._steam_rails(watts)
        if holding:
            await self._offload_call(self._tdp_backend.disown)
            if not store.seed_pending or not self._tdp_control_on():
                return {"ok": False, "detail": "superseded"}
            self._owe_steams_choice(rails)
        else:
            store.forget_returned()
        store.see(source, rails)
        store.mirror_machine_power(*self._within_limits(rails))
        if not holding:
            return {"ok": False, "detail": "inactive"}
        return self._apply_result(await self._apply_tdp_now("steam-sync"))

    async def leave_steam_game_profile(self, appid, keep=False, seen=None) -> bool:
        """The user switched the game's own profile off in Steam: back to the global power, unless Panel's was
        chosen after that (`keep`, or no longer the one `seen` when that was decided)."""
        self._init()
        keep = keep or (seen is not None and seen != self._tdp_profiles.steams_game_profile(appid))
        if appid != self._current_appid or not self._tdp_profiles.leave_steams_game_profile(appid, keep):
            return False
        if await asyncio.to_thread(self._manages_tdp_in_watts):
            await self._apply_tdp_now("steam-sync")
        return True

    async def prepare_steam_tdp_release(self, steam_max=None, steam_watts=None) -> bool:
        """SteamOS rewrites the rails when its limit goes back: that is not the machine's own power."""
        self._init()
        self._steam_release_until, self._steam_release_max = time.monotonic() + _STEAM_RELEASE_S, steam_max
        if not self._steam_releasing:
            await self._offload_call(lambda: self._expect_steams_answer(steam_max, steam_watts))
        self._steam_releasing = True
        return True

    def _expect_steams_answer(self, steam_max, steam_watts) -> None:
        """Watts picked elsewhere since Panel gave the power back are the ones to put back after SteamOS answers."""
        store, (source, reading, rails) = self._tdp_profiles, self._look_at_power()
        if store.owes(source):
            return
        loan = store.loan(source) or {}
        own, mode = loan.get("own") or store.seen(source), loan.get("mode") or (reading and reading[0])
        if (
            rails and rails != (steam_watts,) * 3  # SteamOS may write its slider late
            and reading[0] in (None, _CUSTOM_MODE) and self._steam_lifted_power(steam_max) is False
            and (own is None or rails != tuple(own))
        ):
            own, mode = rails, None
        if own:
            store.give_back(source, own, mode, _current_boot_id(), steam_max)

    def _recall_tdp_moments(self) -> None:
        """What the profiles' file tells about before this start, once it can be read."""
        store = self._tdp_profiles
        chosen_at, own_since = store.chosen_at(_current_boot_id())
        self._tdp_chosen_at, self._tdp_own_since = {**chosen_at, **self._tdp_chosen_at}, {**own_since, **self._tdp_own_since}
        self._watts_before_start = None if self._settings.get("eco_enabled") else store.known_watts()
        self._resume_steam_release()

    def _resume_steam_release(self) -> None:
        """Stopped before SteamOS answered: its maximum may be in the chip, or about to be."""
        store, now = self._tdp_profiles, time.monotonic()
        for source, loan in store.loans.items():
            if not loan.get("back_at"):
                continue
            boot, at = loan["back_at"]
            if boot == _current_boot_id() and 0 <= now - at < _RESTART_S:
                self._steam_release_until, self._steam_release_max = now + _STEAM_RELEASE_S, loan.get("steam_max")
            else:
                store.settle(source)

    def _power_tops(self) -> list:
        readings = self._power_look[0].surfaces.get(self._tdp_backend.name, {})
        return [readings[rail].max_w if rail in readings else None for rail in ("pl1", "pl2", "pl3")]

    def _steam_lifted_power(self, steam_max) -> bool | None:
        """SteamOS answers its limit going off with the machine's maximum on every rail, each as far as it goes.
        Any other power is someone's choice."""
        observation, rails = self._power_look
        readings, tops = observation.surfaces.get(self._tdp_backend.name, {}), self._power_tops()
        partial = [readings[rail].applied_w if rail in readings else None for rail in ("pl1", "pl2", "pl3")]
        if rails is None and (all(partial) or not any(partial)):
            return None  # not known: looked at again later
        primary = readings.get(self._tdp_backend.primary_rail)
        limits = self._safe_limits()
        # Steam keeps the charger's maximum on battery too.
        maximums = {steam_max, limits.max_ac_w, self._active_max(limits, read_on_ac()), primary and primary.max_w} - {None}
        lifted = any(
            all(watts in (None, min(maximum, top or maximum)) for watts, top in zip(rails or partial, tops))
            for maximum in maximums
        )
        return lifted and (rails is not None or None)

    def _watch_steams_answer(self) -> None:
        if self._tdp_control_on() and not self._tdp_mirrors_machine():
            return
        if time.monotonic() < self._steam_release_until:
            self._undo_steams_answer(self._steam_release_max)
        elif self._steam_release_until:
            self._undo_steams_answer(self._steam_release_max)  # it may have answered since the last look
            self._forget_returned()

    def _forget_returned(self) -> None:
        """SteamOS will not answer any more. On a power source the machine has left since, it may have: that is still owed."""
        store, here, top = self._tdp_profiles, self._kept_source(), self._steam_release_max
        self._steam_release_until = 0.0
        for source, loan in store.loans.items():
            if source != here and top and not store.owes(source):
                panel = [_CUSTOM_MODE if loan.get("mode") else None, dict.fromkeys(("pl1", "pl2", "pl3"), top)]
                store.lend(source, back_at=None, giving=True, panel=panel)
        store.forget_returned()

    def _undo_steams_answer(self, steam_max) -> dict:
        """With no limit SteamOS leaves the machine at its maximum, not at the power it had. It answers once: from
        there on any power is someone's choice."""
        store, (source, reading, rails) = self._tdp_profiles, self._look_at_power()
        loan, owed = store.loan(source) or {}, store.owes(source)
        own, mode = loan.get("own") or store.seen(source), loan.get("mode")
        lifted = self._steam_lifted_power(steam_max)
        if not own or lifted is False or (rails and not owed and rails == tuple(own)):
            return {"ok": False, "detail": "inactive"}
        # Until it is confirmed, the machine is owed that power again.
        before = [_CUSTOM_MODE if mode else None, dict(zip(("pl1", "pl2", "pl3"), own))]
        store.lend(source, own=list(own), mode=mode, back_at=None, giving=True, panel=reading if rails else before)
        if lifted is None or not self._give_power_back():
            return {"ok": False, "detail": "inactive"}
        self._forget_returned()
        return {"ok": True}

    async def restore_tdp_after_steam_sync(self, steam_limited=False, steam_max=None) -> dict:
        """Moving Steam's slider makes SteamOS flatten the rails to one value: put Panel's
        back at once instead of counting it as another manager fighting us."""
        self._init()
        self._steam_releasing = False
        state = await asyncio.to_thread(self._steam_tdp_sync_state)
        mirrors = self._game_power_write_allowed() and self._tdp_mirrors_machine() and not self._tdp_yielded
        if state["release"] and (mirrors or not self._tdp_control_on()):
            if steam_limited:
                self._forget_returned()  # its limit stays on, so there is no maximum to undo
                return {"ok": False, "detail": "inactive"}
            if time.monotonic() >= self._steam_release_until:
                return {"ok": False, "detail": "inactive"}
            return await self._offload_call(lambda: self._undo_steams_answer(steam_max))
        elif not state["active"]:
            return {"ok": False, "detail": "inactive"}
        self._tdp_reconcile_memory = replace(self._tdp_reconcile_memory, drift_times=())
        return self._apply_result(await self._apply_tdp_now("steam-sync"))

    async def _announce_tdp_choice(self) -> None:
        try:
            state = await asyncio.to_thread(self._steam_tdp_sync_state)
            if state == self._steam_tdp_announced:
                return
            self._steam_tdp_announced = state
            await _emit_to_frontend(_TDP_CHOICE_EVENT)
        except Exception:  # noqa: BLE001
            self._steam_tdp_announced = None

    async def set_gpu_level(
        self, level, scope: str, appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """ARM: cap the GPU on its own level, or link it back to the CPU level (None)."""
        self._init()
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {"requested_w": level, "applied_w": None, "ok": False,
                    "detail": "stale-context"}
        if not self._gpu_level_available():
            return {"requested_w": level, "applied_w": None, "ok": False,
                    "detail": "gpu-level-unsupported"}
        if not self._tdp_control_on():
            return {"requested_w": level, "applied_w": None, "ok": False,
                    "detail": "tdp-control-disabled"}
        if scope == "game" and not self._game_power_write_allowed():
            return {"requested_w": level, "applied_w": None, "ok": False, "detail": "game-power-owner"}
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return {"requested_w": level, "applied_w": None, "ok": False,
                    "detail": f"unknown scope: {scope}"}
        if self._game_power_write_allowed():
            self._clear_eco()
        if self._game_power_write_allowed():
            self._exit_firmware_mode()
        clamped = None
        if level is not None:
            active = self._active_max(self._limits(), read_on_ac())
            clamped = self._clamp_tdp_request(level, active)
        self._tdp_profiles.set_gpu_level(resolved, clamped, appid=appid)
        decky.logger.info(
            "GPU level %s for %s", "linked" if clamped is None else clamped, resolved,
        )
        res = await self._apply_tdp_now(
            "manual-gpu-link" if clamped is None else "manual-gpu-level"
        )
        return self._apply_result(res)

    async def set_tdp_follow_global(
        self, follow: bool, appid, context_appid=_RPC_CONTEXT_UNSET
    ) -> dict:
        """Toggle a game between its own TDP profile and following the global one,
        keeping its stored values (never deletes). Re-applies and returns full state."""
        self._init()
        if not self._tdp_control_on() or not self._game_power_write_allowed():
            return await self._read_tdp_state()
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(
                "game", appid, context_appid
            )
        ):
            return await self._read_tdp_state()
        if appid is not None:
            self._note_tdp_choice("game", appid)
            self._clear_eco()
            appid = str(appid)
            self._set_current_appid(appid)
            # "Use own" on a game with no profile yet: seed it from the current global so
            # there's an editable starting value (nothing is ever deleted).
            if not follow and not self._tdp_profiles.has_game(appid):
                self._tdp_profiles.create_game_from_global(appid)
            self._tdp_profiles.set_follow_global(appid, bool(follow))
            self._reset_auto_session("scope_changed")
            if (
                self._tdp_profiles.auto_tdp(self._current_appid)
                and self._auto_tdp_supported()
            ):
                self._ensure_auto_session(
                    read_on_ac(),
                    observation=self._tdp_observation,
                )
                await self._apply_auto_seed("follow-global")
            else:
                await self._apply_tdp_now("follow-global")
        return await self._read_tdp_state()

    async def set_tdp_firmware_mode(self, mode: str) -> dict:
        """Select a firmware performance mode (Legion Go original). 'low-power' /
        'balanced' / 'performance' hand power + fan + LED to the firmware; 'custom'
        returns control to our TDP slider. Device-global. Returns the fresh TDP state."""
        self._init()
        if not self._game_power_write_allowed():
            return await self.get_tdp_state()
        if not self._device.firmware_modes:
            return await self.get_tdp_state()
        valid = set(self._firmware_choices()) | {_CUSTOM_MODE}
        if mode not in valid:
            return await self.get_tdp_state()
        self._note_tdp_choice()
        self._clear_eco()
        previous = self._firmware_mode()
        self._settings["firmware_mode"] = mode
        result = await self._apply_tdp_now("firmware-mode")
        if result.ok:
            self._save()
        else:
            self._settings["firmware_mode"] = previous
            await self._apply_tdp_now("firmware-mode-rollback")
            self._tdp_status = "rejected"
            self._tdp_reason = "firmware_mode_rejected"
        return await self.get_tdp_state()

    async def set_tdp_levels(
        self, off2: int, off3: int, scope: str, appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        self._init()
        if (
            context_appid is not _RPC_CONTEXT_UNSET and scope != "global"
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {"requested_w": 0, "applied_w": None, "ok": False,
                    "detail": "stale-context"}
        if not self._tdp_control_on():
            return {"requested_w": 0, "applied_w": None, "ok": False,
                    "detail": "tdp-control-disabled"}
        if scope == "game" and not self._game_power_write_allowed():
            return {"requested_w": 0, "applied_w": None, "ok": False, "detail": "game-power-owner"}
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return {"requested_w": 0, "applied_w": None, "ok": False,
                    "detail": f"unknown scope: {scope}"}
        if self._game_power_write_allowed():
            self._clear_eco()
        if self._game_power_write_allowed():
            self._exit_firmware_mode()
        self._note_tdp_choice(resolved, appid)
        self._tdp_profiles.set_offsets(resolved, off2, off3, appid=appid)
        res = await self._apply_tdp_now("manual-levels")
        # requested_w/applied_w reflect resulting sustained pl1 (readback), not the offsets
        return self._apply_result(res)

    async def set_tdp_boost_mode(
        self, mode: str, scope: str, appid=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """Set the boost behaviour (estable/auto/custom) for a scope and re-apply.
        Returns the full new state so the UI updates the segmented control + rails in
        ONE round-trip (the frontend does setTdp with it), avoiding a transient
        mode/rails mismatch."""
        self._init()
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return await self._read_tdp_state()
        if scope == "game" and not self._game_power_write_allowed():
            return await self._read_tdp_state()
        resolved = self._resolve_scope(scope, appid)
        if resolved is not None:  # invalid scope → no-op (never from the UI)
            if self._game_power_write_allowed():
                self._clear_eco()
            self._tdp_profiles.set_boost_mode(resolved, mode, appid=appid)
            await self._apply_tdp_now("boost-mode")
        return await self._read_tdp_state()

    def _preset_wclamp(self):
        lim = (
            self._automatic_limits(self._profile_storage_limits(extra=False))
            if self._device.key == "gpd_win_mini_2025"
            else self._automatic_limits()
        )
        return self._tdp_request_min(), lim.max_ac_w

    async def get_power_presets(self) -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        return self._power_presets.state()

    async def create_power_preset(self, watts: int, icon: str, boost=None, name="") -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        lo, hi = self._preset_wclamp()
        return self._power_presets.create(
            watts, icon, boost, name=name, min_w=lo, max_w=hi
        )

    async def update_power_preset(self, cid: str, watts: int, icon: str, boost=None, name="") -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        lo, hi = self._preset_wclamp()
        return self._power_presets.update(
            cid, watts, icon, boost, name=name, min_w=lo, max_w=hi
        )

    async def delete_power_preset(self, cid: str) -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        return self._power_presets.delete(cid)

    async def move_power_preset(self, cid: str, direction: int) -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        return self._power_presets.move(cid, direction)

    async def set_power_preset_hidden(self, cid: str, hidden: bool) -> dict:
        self._init()
        self._retry_tdp_storage_migrations()
        return self._power_presets.set_hidden(cid, bool(hidden))

    async def apply_power_preset(
        self, watts: int, scope: str, appid=None, boost=None,
        context_appid=_RPC_CONTEXT_UNSET,
    ) -> dict:
        """Apply a preset atomically: sustained watts (+ optional boost mode/offsets) in
        one re-apply. Mirrors set_tdp_watts' guards. boost=None leaves boost untouched."""
        self._init()
        rejected = self._reject_over_capped_tdp(watts)
        if rejected is not None:
            return rejected
        if (
            context_appid is not _RPC_CONTEXT_UNSET
            and not self._scope_context_is_current(scope, appid, context_appid)
        ):
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": "stale-context"}
        if not self._tdp_control_on():
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": "tdp-control-disabled"}
        if scope == "game" and not self._game_power_write_allowed():
            return {"requested_w": watts, "applied_w": None, "ok": False, "detail": "game-power-owner"}
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return {"requested_w": watts, "applied_w": None, "ok": False,
                    "detail": f"unknown scope: {scope}"}
        if self._game_power_write_allowed():
            self._clear_eco()
        if self._game_power_write_allowed():
            self._exit_firmware_mode()
        limits = self._automatic_limits()
        active = self._active_max(limits, read_on_ac())
        requested = self._clamp_tdp_request(watts, active)
        self._note_tdp_choice(resolved, appid)
        self._tdp_profiles.apply_preset(resolved, requested, boost, appid=appid)
        res = await self._apply_tdp_now("preset")
        return self._apply_result(res)

    async def create_game_profile(self, appid) -> None:
        self._init()
        self._tdp_profiles.create_game_from_global(appid)
        self._set_current_appid(appid)

    async def set_current_game(
        self, appid, name=None, steam_profile=_RPC_CONTEXT_UNSET
    ) -> dict:
        self._init()
        next_appid = str(appid) if appid is not None else None
        next_name = str(name) if (appid is not None and name) else None
        launch = next_appid is not None and self._current_appid is None and getattr(self, "_game_idle_reported", False)
        if next_appid is None:
            self._game_idle_reported = True
        leaving_game = self._current_appid is not None and next_appid is None
        if not self._game_power_ownership_supported() and not self._game_power_ownership_has_context():
            steam_profile = _RPC_CONTEXT_UNSET
        if steam_profile is not _RPC_CONTEXT_UNSET:
            if steam_profile not in ("active", "inactive", "unknown"):
                raise ValueError("invalid_steam_profile")
            before = self._power_ownership.state()
            self._game_power_context_transition = True
            try:
                self._set_current_appid(next_appid, launch)
                after = self._power_ownership.observe(next_appid, steam_profile)
                if before != after:
                    self._advance_tdp_generation()
                    self._next_gpu_generation()
                    self._reset_auto_session("power_observation_changed")
            finally:
                self._game_power_context_transition = False
        if (
            next_appid is not None
            and next_appid == self._current_appid
            and next_name != self._current_game_name
            and steam_profile is _RPC_CONTEXT_UNSET
        ):
            self._current_game_name = next_name
            await self._refresh_pdc_metrics()
            return await self.get_tdp_state()
        self._set_current_appid(next_appid, launch)
        self._current_game_name = next_name
        self._reset_auto_session("context_changed")
        self._reapply_ticks = 0        # fresh ~30 min re-fit window for the new game
        self._adaptive_applied = False  # re-arm the mid-session adaptive drive for this game
        self._last_adaptive_points = None  # anti-churn baseline resets with the game
        self._maybe_drive_adaptive_fan_curve()
        self._reapply_all(
            tdp_reason=(
                "auto-game-exit"
                if leaving_game and self._auto_control_active()
                else "lifecycle"
            )
        )
        # The TDP re-apply is off-loop; wait for it so the returned state's hardware
        # readback (applied_w) reflects the new game, not the previous setpoint.
        await self._drain_offloaded()
        return await self.get_tdp_state()

    def _sync_fremont_fan_handoff_marker(self) -> bool:
        if getattr(getattr(self, "_device", None), "key", None) != "steam_machine":
            return True
        required = bool(getattr(self._fan_ctrl, "handoff_required", False))
        previous = self._settings.get("fremont_fan_handoff_pending") is True
        if required == previous:
            return True
        self._settings["fremont_fan_handoff_pending"] = required
        try:
            self._save()
            return True
        except Exception:  # noqa: BLE001
            self._settings["fremont_fan_handoff_pending"] = previous
            return False

    def _arm_fremont_fan_handoff_marker(self) -> bool:
        if getattr(getattr(self, "_device", None), "key", None) != "steam_machine":
            return True
        if self._settings.get("fremont_fan_handoff_pending") is True:
            return True
        self._settings["fremont_fan_handoff_pending"] = True
        try:
            self._save()
            return True
        except Exception:  # noqa: BLE001
            self._settings["fremont_fan_handoff_pending"] = False
            return False

    def _recover_fremont_fan_handoff(self) -> bool:
        if (
            getattr(getattr(self, "_device", None), "key", None) != "steam_machine"
            or self._settings.get("fremont_fan_handoff_pending") is not True
        ):
            return True
        recover = getattr(self._fan_ctrl, "recover_pending_release", None)
        if not callable(recover):
            return False
        try:
            result = recover()
        except Exception:  # noqa: BLE001
            return False
        if not isinstance(result, dict) or not result.get("ok"):
            return False
        previous = self._settings["fremont_fan_handoff_pending"]
        self._settings["fremont_fan_handoff_pending"] = False
        try:
            self._save()
            return True
        except Exception:  # noqa: BLE001
            self._settings["fremont_fan_handoff_pending"] = previous
            return False

    def _restore_fans_safe(self) -> bool:
        if (
            getattr(getattr(self, "_device", None), "key", None) == "steam_machine"
            and self._settings.get("fremont_fan_handoff_pending") is True
        ):
            return self._recover_fremont_fan_handoff()
        released = True
        try:
            console = getattr(self, "_ps5_console", None)
            if getattr(self, "_ps5_fan", None) is not None and (
                self._settings.get("ps5_fan_target_c") is not None
                or getattr(self, "_ps5_guard_release_pending", False)
                or (console is not None and console.guard.active)
            ):
                released = bool(self._ps5_fan.release()["ok"])
                if console is not None and released:
                    console.guard.force_release("handoff")
                    self._ps5_guard_release_pending = False
                    self._set_ps5_guard_holding(False)
        except Exception:  # noqa: BLE001
            released = False
        try:
            # NullFanBackend never held a fan, so there is nothing for it to hand back.
            if getattr(getattr(self, "_fan_ctrl", None), "supported", False):
                result = self._fan_ctrl.restore_auto()
                released = released and bool(
                    isinstance(result, dict) and result.get("ok")
                )
        except Exception:  # noqa: BLE001
            released = False
        marker_saved = self._sync_fremont_fan_handoff_marker()
        return released and marker_saved

    def _restore_desktop_power_safe(self) -> bool:
        if self._monitor_only_power_fans():
            return True
        try:
            coordinator = getattr(self, "_desktop_power", None)
            if coordinator is None:
                return True
            result = coordinator.restore()
            return bool(result.get("ok")) if isinstance(result, dict) else False
        except Exception:  # noqa: BLE001
            return False

    def _restore_hud_safe(self) -> None:
        try:
            cap = self._detect_hud()
            managed_path = self._hud_managed_path or cap["presetsPath"]
            if clear_presets(
                managed_path,
                owner=self._hud_owner,
                trusted_root=self._hud_home,
            ):
                self._remember_hud_path(None)
                if cap["supported"] and cap["running"]:
                    self._reload_mangoapp(cap["sessions"])
        except Exception:  # noqa: BLE001
            pass

    def _release_game_hdr(self) -> None:
        lock = getattr(self, "_hdr_lock", None)
        if lock is not None and lock.acquire(blocking=False):
            try:
                self._hdr_backend.reconcile(False)
            except Exception:
                decky.logger.warning("Could not release game HDR")
            finally:
                lock.release()

    def _restore_color_safe(self) -> None:
        """Clear any applied color LUT when Panel is disabled or uninstalled."""
        try:
            cb = getattr(self, "_color_backend", None)
            if cb is not None and cb.supported:
                cb.apply(dict(COLOR_NATIVE))
        except Exception:  # noqa: BLE001
            pass

    # ---- Sonido: audio EQ ---------------------------------------------------
    def _current_route(self) -> str:
        try:
            return self._audio.current_route()
        except Exception:  # noqa: BLE001
            return "speaker"

    def _effective_audio(self, route) -> dict:
        return self._audio_eq.effective(self._current_appid, route)

    def _reapply_audio(self) -> None:
        """Apply the effective EQ off the event loop (rewrites a conf + restarts the
        filter-chain service). Only offloads when the EQ is enabled — disabling tears the
        sink down explicitly, so a disabled EQ needs no work on resume/game change."""
        if self._audio_shutdown or not self._settings.get("audio_eq_enabled"):
            return
        self._offload(self._reapply_audio_sync)

    def _log_audio_transition(self, action: str, **fields) -> None:
        decky.logger.info(
            "Audio transition %s",
            json.dumps({"action": action, **fields}, sort_keys=True, separators=(",", ":")),
        )

    def _record_audio_apply_failure(self, detail) -> None:
        reason = detail.get("reason")
        if not self._audio_apply_failures or reason != (self._audio_last_apply or {}).get("reason"):
            if reason == "target_link_not_confirmed":
                self._health_signal("audio_eq_link_unconfirmed")
                if detail.get("mono_bluetooth_link"):
                    self._health_signal("audio_eq_link_bluetooth_mono")
            elif reason == "target_link_retry_exhausted":
                self._health_signal("audio_eq_link_exhausted")
            elif reason != "service_restart_backoff":
                self._health_signal("audio_eq_apply_failed")
        self._audio_last_apply = dict(detail)
        self._audio_apply_failures += 1
        if (
            self._audio_apply_failures
            & (self._audio_apply_failures - 1)
            == 0
        ):
            decky.logger.warning(
                "audio EQ apply rejected: %s",
                json.dumps(detail, sort_keys=True, separators=(",", ":")),
            )

    def _reapply_audio_sync(self) -> None:
        with self._audio_probe():
            self._reapply_audio_reads()

    def _reapply_audio_reads(self) -> None:
        try:
            if not self._settings.get("audio_eq_enabled"):
                return
            route = self._current_route()
            setting = self._effective_audio(route)
            gains, bass = self._guarded_gains(route, setting["gains"], setting["bass"])
            applied = self._audio.set_gains(
                gains, bass, setting["loudness"], setting["balance"]
            )
            if not applied:
                diagnostics = getattr(self._audio, "apply_diagnostics", None)
                detail = diagnostics() if callable(diagnostics) else {"ok": False}
                self._record_audio_apply_failure(detail)
            else:
                if self._audio_apply_failures:
                    self._health_signal("audio_eq_reapplied")
                    self._log_audio_transition("recovered", failures=self._audio_apply_failures)
                self._audio_apply_failures = 0
                self._audio_runtime_expected = True
                diagnostics = getattr(self._audio, "apply_diagnostics", None)
                self._audio_last_apply = (
                    diagnostics()
                    if callable(diagnostics)
                    else {"ok": True}
                )
                if not self._audio_last_apply.get("unchanged"):
                    self._log_audio_transition(
                        "apply", route=route, downstream=self._audio_last_apply.get("downstream")
                    )
        except Exception as e:  # noqa: BLE001
            self._record_audio_apply_failure({
                "ok": False,
                "reason": "exception",
                "error": type(e).__name__,
            })

    def _guarded_gains(self, route, gains, bass):
        if route == "speaker" and self._settings.get("speaker_guard_enabled", True):
            key = getattr(self._device, "key", None)
            gains = audio_safe.clamp_gains(gains, audio_safe.band_ceilings(key))
            bass = audio_safe.clamp_bass(bass, audio_safe.bass_ceiling(key))
        return gains, bass

    def _start_audio_loop(self) -> None:
        if self._audio_task is not None and not self._audio_task.done():
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return  # no event loop in tests — skip task creation safely
        self._audio_task = asyncio.create_task(self._audio_loop())

    async def _stop_audio_loop(self) -> None:
        task = self._audio_task
        self._audio_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    def _audio_check(self) -> dict | None:
        """Off-loop probe for the watcher: active route + confirmed EQ ownership. None while nothing has changed."""
        changed = getattr(self._audio, "changed", None)
        if callable(changed) and not changed() and _monotonic() < self._audio_settled_until:
            return None
        with self._audio_probe():
            return self._audio_check_reads()

    def _audio_probe(self):
        probe = getattr(self._audio, "probe", None)
        return probe() if callable(probe) else contextlib.nullcontext()

    def _audio_check_reads(self) -> dict:
        active = self._audio.is_active()
        if active:
            sync_state = getattr(self._audio, "sync_state", None)
            active = not callable(sync_state) or sync_state() is True
        volume = None
        if active and journal.active is not None:
            eq_volume = getattr(self._audio, "eq_volume", None)
            volume = eq_volume() if callable(eq_volume) else None
        return {"route": self._current_route(), "active": active, "volume": volume}

    def _journal_audio_volume(self, volume) -> None:
        diary = journal.active
        previous = getattr(self, "_audio_volume_seen", None)
        self._audio_volume_seen = volume
        if diary is not None and volume is not None and previous is not None and volume != previous:
            diary.write("INFO", "audio", "volume_seen", sink="eq", before=previous, after=volume)

    async def _audio_loop(self) -> None:
        """While the EQ is enabled, keep it live with the QAM closed: re-apply when the
        output route changes (headphones ↔ speakers, each keeps its own curve) OR when our
        sink is no longer the default (WirePlumber re-picked the physical device on
        resume/hotplug → the effect silently dropped). The full probe spawns several tools, so
        a settled output is only probed again when the sound server announces a change."""
        while True:
            try:
                await asyncio.sleep(_AUDIO_POLL_S)
                enabled = bool(self._settings.get("audio_eq_enabled"))
                supported = enabled and self._audio.is_supported()
                if not enabled or not supported:
                    if self._audio_runtime_expected:
                        self._audio_cleanup_pending = True
                    self._audio_runtime_expected = False
                    self._audio_route_last = None
                    self._audio_settled_until = 0.0
                    if self._audio_cleanup_pending:
                        await self._offload_call(self._restore_audio_safe)
                    continue
                self._audio_runtime_expected = True
                now = _monotonic()
                failures = self._audio_apply_failures
                if failures and now < self._audio_watch_resume_at:
                    continue
                probe = await self._offload_call(self._audio_check)
                if probe is None:
                    continue
                self._journal_audio_volume(probe.get("volume"))
                self._audio_settled_until = 0.0
                if not probe["active"] or probe["route"] != self._audio_route_last:
                    self._log_audio_transition(
                        "watch", route=probe["route"], previous=self._audio_route_last,
                        active=probe["active"], test=self._test_sample is not None,
                    )
                    self._audio_route_last = probe["route"]
                    self._reapply_audio()
                elif not failures:
                    self._audio_settled_until = now + _AUDIO_RECHECK_S
                self._audio_watch_resume_at = now + min(
                    _AUDIO_RETRY_MAX_S, _AUDIO_POLL_S * 2 ** min(failures, 5)
                )
            except asyncio.CancelledError:
                break
            except Exception as error:  # noqa: BLE001
                decky.logger.warning("Audio watch failed: %s: %s", type(error).__name__, error)

    def _restore_audio_safe(self) -> None:
        """Remove the EQ sink and restore the previous default output so a
        disabled/uninstalled plugin leaves the audio untouched. Guarded."""
        try:
            if getattr(self, "_audio", None) is not None:
                cleaned = self._audio.teardown()
                self._audio_cleanup_pending = cleaned is not True
                self._audio_runtime_expected = False
                diagnostics = self._audio.apply_diagnostics()
                if isinstance(diagnostics, dict):
                    self._audio_last_apply = dict(diagnostics)
        except Exception as error:  # noqa: BLE001
            self._audio_cleanup_pending = True
            self._audio_last_apply = {
                "ok": False,
                "reason": "exception",
                "error": type(error).__name__,
            }

    def _audio_state(self) -> dict:
        with self._audio_probe():
            return self._audio_state_reads()

    def _audio_state_reads(self) -> dict:
        route = self._current_route()
        eff = self._effective_audio(route)
        apply_diagnostics = getattr(self._audio, "apply_diagnostics", None)
        active = getattr(self._audio, "is_active", None)
        last_apply = getattr(self, "_audio_last_apply", None)
        if last_apply is None and callable(apply_diagnostics):
            last_apply = apply_diagnostics()
        return {
            "supported": self._audio.is_supported(),
            "enabled": bool(self._settings.get("audio_eq_enabled", False)),
            "active": bool(active()) if callable(active) else False,
            "last_apply": dict(last_apply) if isinstance(last_apply, dict) else None,
            "route": route,
            "appid": self._current_appid,
            "follows_global": self._audio_eq.is_following_global(self._current_appid),
            "has_game_profile": (self._current_appid is not None
                                 and self._audio_eq.has_game(self._current_appid)),
            "preset": eff["preset"],
            "gains": eff["gains"],
            "bass": eff["bass"],
            "loudness": eff["loudness"],
            "balance": eff["balance"],
            "test_playing": self._audio.is_test_playing(),
            "test_sample": self._test_sample if self._audio.is_test_playing() else None,
            "test_samples": audio_tone.sample_ids(),
            "presets": audio_presets.list_presets(getattr(self._device, "key", None)),
            "profiles": self._audio_profiles.list(),
            "device_name": self._device.display_name,
            "guard": bool(self._settings.get("speaker_guard_enabled", True)),
            "safe_limits": audio_safe.safe_limits(getattr(self._device, "key", None)),
        }

    async def get_audio_state(self) -> dict:
        self._init()
        return await self._offload_call(self._audio_state)

    async def set_audio_enabled(self, enabled: bool) -> dict:
        self._init()
        self._settings["audio_eq_enabled"] = bool(enabled)
        self._store.save(self._settings)
        self._log_audio_transition("enabled" if enabled else "disabled")
        if enabled:
            self._reapply_audio()
        else:
            self._audio_cleanup_pending = True
            self._audio_runtime_expected = False
            self._offload(self._restore_audio_safe)
        return await self._offload_call(self._audio_state)

    async def set_speaker_guard(self, enabled: bool) -> dict:
        self._init()
        self._settings["speaker_guard_enabled"] = bool(enabled)
        self._store.save(self._settings)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def _audio_route_for_write(self, expected_route=None):
        route = await self._offload_call(self._current_route)
        if expected_route is not None and expected_route != route:
            return None
        return route

    async def apply_audio_preset(
        self, preset: str, scope: str = "global", appid=None, expected_route=None
    ) -> dict:
        """Apply a preset to the active route for the given scope. device_tuned resolves
        to the per-machine speaker correction (flat on headphones)."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        setting = audio_presets.resolve_preset(getattr(self._device, "key", None), preset, route)
        self._audio_eq.set_setting(resolved, route, setting, appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def set_audio_band(
        self, index: int, gain: float, scope: str, appid=None, expected_route=None
    ) -> dict:
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_band(resolved, route, int(index), float(gain), appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def set_audio_bands(
        self, gains: list, scope: str, appid=None, expected_route=None
    ) -> dict:
        """Replace all 10 band gains for the active route (drag-commit of the whole curve)."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_bands(resolved, route, gains, appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def set_audio_loudness(
        self, on: bool, scope: str, appid=None, expected_route=None
    ) -> dict:
        """Toggle volume leveling (compression) for the active route — dialogue stays
        audible without loud peaks blasting; also protects small speakers."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_loudness(resolved, route, bool(on), appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def set_audio_balance(
        self, value: int, scope: str, appid=None, expected_route=None
    ) -> dict:
        """Set the L/R balance (-100..100) for the active route. Applies instantly — it
        only offsets the downstream pin, no filter-chain restart."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_balance(resolved, route, int(value), appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def save_audio_profile(self, name: str) -> dict:
        """Save the active route's current curve + bass as a named, reusable profile."""
        self._init()
        route = await self._offload_call(self._current_route)
        eff = self._effective_audio(route)
        self._audio_profiles.save(name, eff["gains"], eff["bass"])
        return await self._offload_call(self._audio_state)

    async def apply_audio_profile(
        self, name: str, scope: str, appid=None, expected_route=None
    ) -> dict:
        """Apply a saved profile's curve + bass to the active route for the given scope."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        prof = self._audio_profiles.get(name)
        if resolved is None or prof is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_bands(resolved, route, prof["gains"], appid=appid)
        self._audio_eq.set_bass(resolved, route, prof["bass"], appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def delete_audio_profile(self, name: str) -> dict:
        self._init()
        self._audio_profiles.delete(name)
        return await self._offload_call(self._audio_state)

    async def set_audio_test(self, playing: bool, sample: str = "full") -> dict:
        self._init()
        if playing:
            self._offload(lambda: self._start_audio_test_sync(sample))
        else:
            self._test_sample = None
            self._log_audio_transition("test_stop")
            self._offload(self._audio.stop_test)
        return await self._offload_call(self._audio_state)

    def _start_audio_test_sync(self, sample: str) -> None:
        try:
            if sample not in audio_tone.sample_ids():
                sample = "full"
            name = f"pdc_test_{sample}_{audio_tone.CACHE_TAG}.wav"
            path = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, name)
            if not os.path.exists(path):
                audio_tone.write_wav(path, audio_tone.render(sample))
            self._audio.start_test(path)
            self._test_sample = sample
            self._log_audio_transition("test_start", sample=sample)
        except Exception as e:  # noqa: BLE001
            self._test_sample = None
            self._log_audio_transition("test_failed", error=type(e).__name__)

    async def set_audio_curve(
        self, gains: list, bass: int, scope: str, appid=None, expected_route=None
    ) -> dict:
        """Set the EQ gains and the bass-enhancement amount together in one apply (the tone
        sliders drive both — the Graves slider engages the bass enhancer)."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.set_bands(resolved, route, gains, appid=appid)
        self._audio_eq.set_bass(resolved, route, int(bass), appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def set_audio_follow_global(self, follow: bool, appid) -> dict:
        self._init()
        if appid is not None:
            appid = str(appid)
            if not follow and not self._audio_eq.has_game(appid):
                self._audio_eq.create_game_from_global(appid)
            self._audio_eq.set_follow_global(appid, bool(follow))
            self._set_current_appid(appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    async def reset_audio(
        self, scope: str = "global", appid=None, expected_route=None
    ) -> dict:
        """Flatten the active route's EQ for the given scope."""
        self._init()
        resolved = self._resolve_scope(scope, appid)
        if resolved is None:
            return await self._offload_call(self._audio_state)
        route = await self._audio_route_for_write(expected_route)
        if route is None:
            return await self._offload_call(self._audio_state)
        self._audio_eq.reset(resolved, route, appid=appid)
        self._reapply_audio()
        return await self._offload_call(self._audio_state)

    # ---- lifecycle ----------------------------------------------------------
    def _log_controller_event(self, event) -> None:
        encoded = json.dumps(event, sort_keys=True, separators=(",", ":"))
        log = decky.logger.info if event.get("ok") else decky.logger.warning
        log("Controller transition %s", encoded)

    def _log_lifecycle_event(self, event) -> None:
        # The black box keeps the last transitions' names: a freeze right after a resume.
        recent = getattr(self, "_lifecycle_recent", None) or []
        self._lifecycle_recent = [*recent, {"t": round(time.time(), 1), "event": event.get("event")}][-4:]
        if event.get("event") == "resume_detected":
            self._on_resume_detected(event.get("suspend_seconds"))
            self._reset_auto_session("resume")
        if event.get("event") in ("resume_detected", "ac_changed"):
            self._expedite_handoff_retry()
        encoded = json.dumps(event, sort_keys=True, separators=(",", ":"))
        log = (
            decky.logger.warning
            if event.get("event") in ("apply_failed", "poll_failed")
            else decky.logger.info
        )
        log("Lifecycle transition %s", encoded)

    def _support_steam_class_map(self) -> dict:
        return {
            **steam_class_map.describe(),
            "retranslated": getattr(self, "_class_map_retranslated", None),
            "frontend": getattr(self, "_steam_class_bridge_report", None),
        }

    async def get_steam_class_map(self) -> dict | None:
        return await self._offload_call(steam_class_map.raw)

    async def record_steam_class_bridge(self, report: dict) -> bool:
        if not isinstance(report, dict):
            return False
        bundler = report.get("bundler")
        recorded: dict[str, object] = {"bundler": bundler if bundler in ("vite", "webpack", "unknown") else "unknown"}
        for field, key, kind in _STEAM_CLASS_BRIDGE_FIELDS:
            value = report.get(key)
            recorded[field] = value if isinstance(value, kind) else None
        self._steam_class_bridge_report = recorded
        return True

    async def get_theme_class_map_reload(self, bundler: str | None = None) -> dict:
        self._init()
        try:
            rewritten = await self._offload_theme_call(lambda: self._retranslate_installed_themes(bundler))
            if rewritten:
                decky.logger.info("Re-translated %s theme(s) for a %s build of Steam", len(rewritten), bundler)
            names = await self._offload_theme_call(
                lambda: theme_class_translation.pending_reload(self._theme_receipts_path())
            )
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Theme class map reload state unavailable: %s", error)
            return {"ok": False, "themes": []}
        return {"ok": True, "themes": names}

    async def acknowledge_theme_class_map_reload(self) -> dict:
        self._init()
        try:
            await self._offload_theme_call(
                lambda: theme_class_translation.acknowledge_reload(self._theme_receipts_path())
            )
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Theme class map reload acknowledgement failed: %s", error)
            return {"ok": False}
        return {"ok": True}

    def _retranslate_installed_themes(self, bundler: str | None = None) -> list[str]:
        root = self._themes_root()
        with theme_packages.theme_mutation_lock(root):
            return theme_class_translation.retranslate_installed(root, self._theme_receipts_path(), bundler)

    def _support_steam_inventory(self) -> dict:
        service = getattr(self, "_steam_inventory_compat", None)
        return service.state() if service is not None else {"status": "stopped"}

    def _start_steam_inventory_compat(self) -> None:
        if getattr(self, "_shutting_down", False) or getattr(self, "_steam_inventory_compat", None) is not None:
            return

        def report(event: dict) -> None:
            if journal.active is not None:
                journal.active.write("INFO", "steam_inventory", "compatibility", **event)

        self._steam_inventory_compat = SteamInventoryCompat(journal=report)
        self._steam_inventory_compat.start()

    async def _stop_steam_inventory_compat(self) -> None:
        service = getattr(self, "_steam_inventory_compat", None)
        if service is not None:
            await service.stop()

    async def _main(self) -> None:
        try:
            await self._startup()
        except RuntimeError as error:
            # Decky can stop a second instance while it is still starting.
            if str(error) != "plugin_shutting_down" or not getattr(self, "_shutting_down", False):
                raise
            decky.logger.info("Startup stopped: plugin is shutting down")

    async def _startup(self) -> None:
        if self._configured_analytics_token():
            self._analytics_start = asyncio.create_task(self.product_analytics_enabled())
        self._start_journal()
        self._init()
        # Single-worker executor for subprocess-backed applies (gamescopectl /
        # systemctl / ryzenadj) → keeps them off the event loop AND serialised.
        # Created here (not _init) so unit tests that never call _main run inline.
        self._ensure_apply_executor()
        try:
            woken = self._game_freezer().recover()
            if woken:
                decky.logger.warning("Woke %s game processes an earlier run left frozen", woken)
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Frozen game recovery failed (%s)", type(error).__name__)
        await self._retire_older_copies()
        if self._monitor_only_power_fans():
            self._passive_sleep_cleanup_pending = True
            await self._offload_call(self._retire_sleep_core_guard)
        elif self._on_gpd_win5():
            if not await self._offload_call(self._ensure_gpd_sleep_guard):
                decky.logger.warning("GPD sleep guard migration pending")
        await self._offload_call(self._recover_recognised_desktop_migration)
        await self._recover_tdp_startup_state()
        await self._probe_tdp_backend(force=True)
        await self._offload_call(self._seed_tdp_from_hardware)
        if self._tdp_control_on() and self._retired_experimental_tdp_unlock():
            retired = await self._retire_experimental_tdp_unlock_or_disable()
            if not retired.get("ok"):
                decky.logger.warning(
                    "Retired experimental TDP ceiling remains pending: %s",
                    retired.get("detail"),
                )
        self._theme_executor = ThreadPoolExecutor(max_workers=1)
        self._theme_channel_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="theme-channels")
        self._theme_accepting_work = True
        try:
            # Made once here, before two workers could each make their own.
            await self._offload_theme_call(self._theme_channels)
            recovered = await self._offload_theme_call(
                lambda: theme_packages.recover_theme_transactions(
                    self._themes_root(),
                    receipts_path=self._theme_receipts_path(),
                )
            )
            if recovered:
                decky.logger.warning(
                    "Rolled back %s interrupted theme transaction(s)", len(recovered)
                )
            quarantine = await self._offload_theme_call(
                lambda: theme_packages.theme_transaction_diagnostics(self._themes_root())
            )
            if quarantine["quarantined"]:
                decky.logger.warning(
                    "Theme transactions kept in quarantine: %s (last: %s)",
                    quarantine["quarantined"],
                    (quarantine["last_quarantine"] or {}).get("reason"),
                )
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Interrupted theme recovery failed: %s", error)
        try:
            self._class_map_retranslated = await self._offload_theme_call(self._retranslate_installed_themes)
            if self._class_map_retranslated:
                decky.logger.info("Re-translated %s theme(s) for the Steam class map", len(self._class_map_retranslated))
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Theme class map translation failed: %s", error)
        device = getattr(self, "_device", None)
        decky.logger.info(
            "Panel de Control v%s loaded (euid=%s device=%s arch=%s socket_guard=%s)",
            read_version(),
            os.geteuid(),
            getattr(device, "key", None),
            getattr(device, "arch", None),
            _DECKY_SOCKET_GUARD,
        )
        self._log_tdp_backend_diagnostics()
        # Legion Go S hides its fan sensor unless lenovo_wmi_other is loaded with
        # expose_all_fans=Y — enable it (idempotent, no-op elsewhere, never raises).
        if not self._monitor_only_power_fans() and fan_expose.ensure_fan_sensor():
            decky.logger.info("Legion fan sensor exposed (lenovo_wmi_other)")
        await self._recover_gpd_fan()
        if getattr(self, "_ps5_console", None) is not None:
            rival = await self._offload_call(self._ps5_rival_plugin)
            if rival:
                self._log_ps5_console("other_controller", {"ok": False, "plugin": rival})
        self._start_ps5_console_loop()
        self._restore_board_fans()
        if getattr(self, "_fan_reader", None) is not None:
            self._fan_reader.invalidate()
        await self._offload_call(self._recover_fremont_fan_handoff)
        await self._prime_tdp_ownership()
        await self._resume_hhd_takeover()
        try:
            if self._settings.get("steamdeck_ppt_previous") is not None:
                await self._offload_call(self._restore_steamdeck_startup_ppt)
            self._reapply_all()
            self._start_charge_limit_full_once_monitor()
            self._lifecycle.start()
            self._start_tdp_guard_loop()
            self._start_night_loop()
            # Re-assert the look across gamescope's session bringup, when a single apply
            # doesn't stick (see _await_display_backend). Always runs, not just cold boot.
            self._display_wait_task = asyncio.create_task(self._await_display_backend())
            # Auto-TDP is per-game: the loop always runs and each tick gates on the current
            # game's effective auto_tdp (holds when off), so it activates for a game that
            # has it on without waiting for the QAM.
            self._start_auto_loop()
            self._start_audio_loop()
            self._start_support_watch()
            self._start_legion_controller_recovery()
            self._start_engine_updates()
            # Built off the loop: it reads the catalog, the library and the pet from disk.
            await asyncio.to_thread(self._pixel_runtime)
            self._pixel_runtime().start()
            if self._pixel_runtime().supported:
                self._start_pixel_fps_keeper()
            self._start_steam_inventory_compat()
            self._kiosk_task = asyncio.create_task(self._kiosk.supervise())
            if self._developer_options_on() and self._settings.get("remote_access_enabled"):
                await self._remote_access.set_enabled(True)
            if self._learning_active():
                self._start_sampler()
        except Exception as e:  # noqa: BLE001
            decky.logger.error("TDP startup failed: %s", e)

    def _stop_analytics(self) -> None:
        self._health_inbox = None
        if self._analytics_start:
            self._analytics_start.cancel()
            self._analytics_start = None
        self._analytics_loop = None
        self._health_pending = None
        self._deferred_analytics = None
        if self._health_timer:
            self._health_timer.cancel()
            self._health_timer = None
        if self._analytics_task is not None:
            self._analytics_task.cancel()
        if self._product_analytics is not None:
            self._product_analytics.close()
        self._product_analytics = None

    async def _unload(self) -> None:
        started = time.monotonic()
        self._analytics_disabled = True
        self._stop_analytics()

        def stage(name):
            decky.logger.info(
                "Shutdown stage unload:%s at=%dms", name, (time.monotonic() - started) * 1000,
            )

        decky.logger.info("Shutdown stage unload:begin")
        self._shutdown_hardware("unload")
        stage("prepared")
        if getattr(self, "_screen_sleep", None) is not None:
            if self._eco_watch_task is not None:
                self._eco_watch_task.cancel()
            await self._apply_screen(False, "unload")
            stage("screen")
        await self._stop_kiosk()
        stage("kiosk")
        await self._stop_pixel()
        stage("accessories")
        await self._stop_remote_access()
        stage("remote")
        await self._stop_steam_inventory_compat()
        stage("inventory")
        decky.logger.info("Panel de Control unloaded")
        self._stop_journal()

    def _start_journal(self) -> None:
        self._running_version = read_version()
        if journal.active is not None:
            return
        runtime_dir = getattr(decky, "DECKY_PLUGIN_RUNTIME_DIR", "")
        if not runtime_dir:
            return
        try:
            diary = journal.Journal(os.path.join(runtime_dir, "logs"))
            diary.start()
            handler = journal.JournalHandler(diary)
            decky.logger.addHandler(handler)
            self._journal_handler = handler
            self._journal_restore_handlers = journal.queue_logger_handlers(decky.logger)
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Journal unavailable: %s", error)
            return
        journal.active = diary
        self._loop_watchdog = journal.LoopWatchdog(diary, signal=self._health_signal)
        self._loop_watchdog_task = asyncio.get_running_loop().create_task(self._loop_watchdog.beat())
        self._loop_watchdog.start()
        diary.write(
            "INFO",
            "session",
            "start",
            version=self._running_version,
            decky=os.environ.get("DECKY_VERSION"),
        )

        startup = self._analytics_start

        def on_unclean(end):
            diary.write("WARNING", "session", "previous_unclean_end", **end)
            signal = "previous_unclean_reboot" if end.get("system_rebooted") else "previous_unclean_end"

            def after_read(task):
                if task is self._analytics_start and not task.cancelled() and task.result():
                    self._queue_health(signal)

            if startup:
                startup.get_loop().call_soon_threadsafe(startup.add_done_callback, after_read)

        self._pulse = pulse.Pulse(
            diary.directory,
            context=self._pulse_context,
            recent=diary.latest,
            lifecycle=lambda: getattr(self, "_lifecycle_recent", None) or [],
            on_unclean=on_unclean,
            on_sample=self._watch_steam_interface(diary),
        )
        self._pulse.start()

    @staticmethod
    def _watch_steam_interface(diary):
        detector = steam_ui_runaway.RunawayDetector(steam_ui_runaway.game_has_window)

        def on_sample(sample):
            evidence = detector.observe(sample)
            if evidence is None:
                return
            process = evidence.pop("process")
            diary.write("WARNING", "steam_ui", "runaway", **evidence)
            diary.write("WARNING", "steam_ui", "restarted", result=steam_ui_runaway.restart_interface(process))

        return on_sample

    def _pulse_mark(self, step, *, sync=True, **detail) -> None:
        beat = getattr(self, "_pulse", None)
        if beat is None:
            return
        try:
            beat.mark(step, sync=sync, **detail)
        except Exception:  # noqa: BLE001 - diagnostics never block an apply
            pass

    def _stop_pulse(self) -> None:
        beat, self._pulse = getattr(self, "_pulse", None), None
        if beat is not None:
            beat.stop()

    @staticmethod
    def _support_clock() -> float:
        # A cached pre-sleep sample must age while the machine is suspended.
        return time.monotonic() + (read_suspend_time() or 0.0)

    def _pulse_context(self) -> dict:
        sample = getattr(self, "_support_last_sample", None) or {}
        return {
            "game": self._current_appid,
            "themes": getattr(self, "_support_active_themes", None),
            "eco_enabled": bool(self._settings.get("eco_enabled", False)),
            "support_sample_age_s": (
                round(max(0.0, self._support_clock() - sample["sampled_at_boot"]), 1)
                if sample.get("sampled_at_boot") is not None else None
            ),
            # Panel's own eco screen-off; the sample's `screen` is the kernel's DPMS readback.
            "screen_asleep": getattr(getattr(self, "_screen_sleep", None), "asleep", None),
            "tdp_reason": getattr(self, "_tdp_reason", None) or None,
            **{key: sample.get(key) for key in (
                "tdp_w", "w", "cpu_c", "gpu_c", "rpm", "ac", "bat", "energy_now_mwh", "battery_status",
            )},
        }

    @staticmethod
    def _journal_report() -> dict | None:
        diary = journal.active
        if diary is None:
            return None
        try:
            report = journal.collect(diary.directory)
        except Exception as error:  # noqa: BLE001
            return {"schema": 1, "error": type(error).__name__}
        report["dropped"] = diary.dropped
        report["write_failures"] = diary.write_failures
        try:
            report["pulse"] = pulse.report(diary.directory)
        except Exception as error:  # noqa: BLE001
            report["pulse"] = {"schema": 1, "error": type(error).__name__}
        return report

    def _start_support_watch(self) -> None:
        if journal.active is None:
            return
        task = getattr(self, "_support_task", None)
        if task is not None and not task.done():
            return
        self._support_task = asyncio.create_task(self._support_watch_loop())

    def _start_engine_updates(self) -> None:
        task = getattr(self, "_engine_update_task", None)
        if task is not None and not task.done():
            return
        self._engine_update_task = asyncio.create_task(self._engine_update_loop())

    def _installed_mako_engines(self) -> list:
        status = self._upscalers().mako.status()
        engines = []
        if status.get("v5", {}).get("installed"):
            engines.append("mako5")
        if status.get("installed"):
            engines.append("mako")
        return engines

    async def _engine_update_loop(self) -> None:
        try:
            await asyncio.sleep(_ENGINE_UPDATE_DELAY_S)
            pending = await asyncio.to_thread(self._installed_mako_engines)
            for attempt in range(_ENGINE_UPDATE_MAX_RETRIES + 1):
                waiting = []
                for engine in pending:
                    try:
                        if await asyncio.to_thread(self._upscalers().engine_game_running):
                            waiting.append(engine)
                            continue
                        result = await asyncio.to_thread(self._upscalers().refresh_engine, engine, True)
                        state = result.get("state")
                    except Exception as error:  # noqa: BLE001
                        decky.logger.warning("Engine update %s failed: %s", engine, error)
                        continue
                    if state == "deferred" or (state == "failed" and result.get("code") in _ENGINE_RETRY_CODES):
                        waiting.append(engine)
                pending = waiting
                if not pending or attempt == _ENGINE_UPDATE_MAX_RETRIES:
                    return
                await asyncio.sleep(_ENGINE_UPDATE_RETRY_S)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Engine updates stopped: %s", error)

    @staticmethod
    def _plugin_paths() -> tuple[str, str]:
        home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        homebrew = os.path.join(home, "homebrew")
        return os.path.join(homebrew, "plugins"), os.path.join(homebrew, "settings", "loader.json")

    def _read_support_context(self) -> dict:
        return journal_context.context_snapshot(*self._plugin_paths(), self._run_capture)

    def _read_tdp_rival_plugins(self) -> list[str]:
        inventory = journal_context.plugin_inventory(*self._plugin_paths())
        return journal_context.tdp_plugins(journal_context.rivals(inventory, []))

    def _read_tdp_rivals(self, fresh=False) -> list[str]:
        """Everyone else set to manage the TDP right now."""
        self._tdp_rival_plugins = self._read_tdp_rival_plugins()
        return [*self._tdp_rival_plugins, *(["Handheld Daemon"] if self._hhd_manages_tdp(fresh) else [])]

    def _hhd_present(self) -> bool:
        return self._hhd_tdp_managed or self._controller_backend.manager == controller_detect.HHD

    def _hhd_manages_tdp(self, fresh=False) -> bool:
        # Started after Panel, it only shows when asked, and only a fight is reason to ask.
        if not (fresh or self._hhd_present()):
            return False
        now = time.monotonic()
        if not fresh and now < self._hhd_tdp_due_at:
            return self._hhd_tdp_managed
        managing = self._hhd_tdp_client.current_tdp_enable()
        self._hhd_tdp_due_at = now + _HHD_TDP_POLL_S
        self._hhd_tdp_misses = self._hhd_tdp_misses + 1 if managing is None else 0
        # A missed answer (the daemon restarting) is not a daemon that let go.
        if managing is not None or self._hhd_tdp_misses >= _HHD_TDP_MISSES:
            self._hhd_tdp_managed = managing is True
        return self._hhd_tdp_managed

    async def _support_sample(self) -> dict:
        power = await self.get_power_draw()
        gpu_mhz = None
        if self._current_appid and power.get("gpu_busy") is not None:
            gpu_mhz = await asyncio.to_thread(self._power_reader.busy_clock_mhz)
        fans = await self.get_fan_state()
        cpu_c, gpu_c = extract_cpu_gpu_temps(fans)
        rpms = [fan.get("rpm") for fan in (fans.get("fans") or []) if isinstance(fan, dict)]
        try:
            battery = await asyncio.to_thread(self._battery.read) or {}
        except Exception:  # noqa: BLE001
            battery = {}
        watts = power.get("watts")
        return {
            "game": self._current_appid,
            "ac": power.get("on_ac"),
            "tdp_w": power.get("applied"),
            "set_w": power.get("setpoint"),
            "control": (power.get("ownership") or {}).get("status"),
            "w": round(watts, 1) if isinstance(watts, (int, float)) else None,
            "gpu_busy": power.get("gpu_busy"),
            "gpu_mhz": gpu_mhz,
            "cpu_c": cpu_c,
            "gpu_c": gpu_c,
            "rpm": rpms[0] if rpms else None,
            "fan_rpms": rpms,
            "bat": battery.get("percent"),
            "energy_now_mwh": battery.get("energy_now_mwh"),
            "battery_status": battery.get("status"),
        }

    async def _journal_support_sample(self, diary) -> dict | None:
        self._support_resume_pending = False
        start = read_suspend_time()
        sample = await self._support_sample()
        counters = await asyncio.to_thread(journal_context.sleep_counters)
        end = read_suspend_time()
        # The AC and battery reads can straddle a suspend. Keep the last complete pair.
        if start is not None and end is not None and abs(end - start) > 0.001:
            self._support_resume_pending = True
            return None
        if counters["ac"] is not sample["ac"]:
            sample["ac"] = None
        previous = getattr(self, "_support_last_sample", None)
        current = {
            **sample, "sampled_at_boot": time.monotonic() + (end or 0.0), "suspended": end,
            "themes": getattr(self, "_support_active_themes", None), "counters": counters,
        }
        self._support_last_sample = current
        if previous is not None:
            interval = journal_context.sleep_interval(previous, current)
            if interval:
                diary.write("INFO", "state", "sleep_interval", **interval)
        return sample

    def _journal_after_action(self) -> None:
        self._support_refresh_due = time.monotonic() + _SUPPORT_AFTER_ACTION_S

    async def _support_watch_loop(self) -> None:
        watcher = journal_context.StateWatcher()
        loop = asyncio.get_running_loop()
        next_context = 0.0
        diary = journal.active
        if diary is None:
            return
        last_context, last_sections, last_themes = await loop.run_in_executor(
            None,
            lambda: (
                journal.last_record(diary.directory, "context"),
                journal.merged_sections(diary.directory),
                journal.last_record(diary.directory, "themes"),
            ),
        )
        theme_folders = journal_context.ThemeFolderWatcher(last_themes)
        rescan_themes = True
        while not self._shutting_down:
            diary = journal.active
            if diary is None:
                return
            try:
                refresh_due = getattr(self, "_support_refresh_due", None)
                if refresh_due is not None and time.monotonic() >= refresh_due:
                    self._support_refresh_due = None
                    next_context = 0.0
                if time.monotonic() >= next_context:
                    next_context = time.monotonic() + _SUPPORT_CONTEXT_INTERVAL_S
                    context = await loop.run_in_executor(None, self._read_support_context)
                    self._support_context = context
                    self._tdp_rival_plugins = journal_context.tdp_plugins(context["rivals"])
                    if journal_context.needs_snapshot(last_context, context, ("plugins", "services", "rivals")):
                        changes = journal_context.context_changes(last_context, context)
                        diary.write("INFO", "context", "snapshot", **context, **({"changes": changes} if changes else {}))
                        last_context = {"t": time.time(), **context}
                    sections = await self._support_section_states()
                    rescan_themes = True
                    if journal_context.needs_snapshot(last_sections, {}, (), now=time.time()):
                        diary.write("INFO", "sections", "snapshot", sections=sections)
                        last_sections = {"t": time.time(), "sections": sections}
                    else:
                        changed = journal_context.section_changes(last_sections.get("sections"), sections)
                        changed = {
                            name: state for name, state in changed.items()
                            if journal_context.canonical(state)
                            != journal_context.canonical(last_sections["sections"].get(name))
                        }
                        if changed:
                            diary.write("INFO", "sections", "changed", sections=changed)
                            last_sections = {"t": time.time(), "sections": {**last_sections["sections"], **changed}}
                await self._journal_theme_folders(diary, theme_folders, rescan_themes)
                rescan_themes = False
                sample = await self._journal_support_sample(diary)
                if sample is not None and (signal := watcher.gpu_signal(sample)):
                    diary.write("INFO", "state", signal, **sample)
                    self._health_signal(signal)
                reason = watcher.observe(sample, time.time()) if sample is not None else None
                if reason is not None:
                    diary.write("INFO", "state", reason, **sample)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                diary.write("WARNING", "state", "sample_failed", error=type(error).__name__)
            await self._support_pause()

    def _support_theme_folders(self, force: bool) -> dict | None:
        """Hooandee theme folders, rescanned only when the themes folder changed (one stat
        per sample), with the section refresh or while a change awaits confirmation."""
        root = self._themes_root()
        try:
            stamp = os.stat(root).st_mtime_ns
        except OSError:
            stamp = None
        if not force and stamp == getattr(self, "_support_themes_stamp", False):
            return None
        self._support_themes_stamp = stamp
        return journal_context.hooandee_theme_folders(root)

    async def _journal_theme_folders(self, diary, watcher, rescan: bool) -> None:
        """Settings lost on a restart showed no trace of theme folders coming and going."""
        try:
            # The theme executor runs installs one at a time: never scans half an update.
            folders = await self._offload_theme_call(lambda: self._support_theme_folders(rescan or watcher.pending))
        except Exception:  # noqa: BLE001 - stopping, or the folder is unreadable
            return
        found = watcher.observe(folders) if folders is not None else None
        if found is not None:
            message, event = found
            diary.write("WARNING" if event["removed"] else "INFO", "themes", message, **event)

    async def _support_pause(self) -> None:
        deadline = time.monotonic() + _SUPPORT_SAMPLE_INTERVAL_S
        while time.monotonic() < deadline:
            if getattr(self, "_support_resume_pending", False):
                self._support_resume_pending = False
                return
            refresh_due = getattr(self, "_support_refresh_due", None)
            if refresh_due is not None and time.monotonic() >= refresh_due:
                return
            await asyncio.sleep(1.0)

    def _support_launch_state(self) -> dict:
        return {
            "custom_vars": len(launch_custom_vars.coerce_custom_vars(self._settings.get("custom_launch_vars"))),
            "games_with_options": len(self._settings.get("launch_usage") or {}),
        }

    @staticmethod
    def _support_custom_artwork() -> dict:
        home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        return journal_context.custom_artwork(os.path.join(home, ".local", "share", "Steam", "userdata"))

    def _support_ambient_state(self) -> dict:
        state = self.ambient_diagnostics()
        for live in ("events", "indexed", "queueLength", "shareActive", "mediaServer", "themeImages", "musicEnabled"):
            state.pop(live, None)
        if isinstance(state.get("setup"), dict):
            state["setup"] = {k: v for k, v in state["setup"].items() if k != "volume"}
        return state

    def _support_settings_state(self) -> dict:
        prefs = self._settings.get("ui_prefs")
        prefs = prefs if isinstance(prefs, dict) else {}
        return {
            "language": prefs.get("panel-de-control-lang"),
            "qam_layout": prefs.get("pdc:qamLayout"),
            "disabled_modules": self._settings.get("disabled_modules"),
            "telemetry_enabled": self._settings.get("telemetry_enabled"),
            "fan_experimental": self._settings.get("fan_experimental"),
            "desktop_mode_enabled": self._settings.get("desktop_mode_enabled"),
            "kiosk_enabled": self._settings.get("kiosk_enabled"),
            "kiosk_brightness": self._settings.get("kiosk_brightness"),
            "developer_options": self._developer_options_on(),
            "remote_access": self._remote_access.diagnostics(),
        }

    async def _support_call(self, name: str):
        method = getattr(self, name)
        if inspect.iscoroutinefunction(method):
            return await method()
        if name == "_theme_report_diagnostics":
            return await self._offload_theme_call(method)
        return await asyncio.get_running_loop().run_in_executor(None, method)

    async def _support_section_states(self) -> dict:
        states = {}
        for section, sources in _SUPPORT_SECTIONS.items():
            summary: dict = {}
            for getter, fields in sources:
                try:
                    value = journal_context.pick_fields(await self._support_call(getter), fields)
                except Exception as error:  # noqa: BLE001
                    value = {"unavailable": type(error).__name__}
                if len(sources) == 1 and isinstance(value, dict):
                    summary.update(value)
                else:
                    summary[getter.removeprefix("_").removeprefix("get_")] = value
            if section == "themes":
                self._support_active_themes = journal_context.active_themes({"themes": summary})
            states[section] = journal_context.bounded(journal.compact_event(summary))
        return states

    def _journal_external_tdp_write(self, event: dict, previous: dict | None) -> None:
        diary = journal.active
        drift = ("external_drift", "surface_mismatch")
        if diary is None or event.get("status_reason") not in drift:
            return
        if previous is not None and previous.get("status_reason") in drift:
            return
        context = getattr(self, "_support_context", None) or {}
        diary.write(
            "WARNING",
            "tdp",
            "external_write",
            reason=event["status_reason"],
            requested=event.get("requested"),
            observation=journal.compact_event(event.get("observation")),
            game=self._current_appid,
            rivals=context.get("rivals", []),
        )

    def _stop_journal(self) -> None:
        diary = journal.active
        if diary is None:
            return
        journal.active = None
        watchdog = getattr(self, "_loop_watchdog", None)
        if watchdog is not None:
            watchdog.stop()
        task = getattr(self, "_loop_watchdog_task", None)
        if task is not None:
            task.cancel()
        diary.write("INFO", "session", "stop")
        restore = getattr(self, "_journal_restore_handlers", None)
        if restore is not None:
            restore()
        handler = getattr(self, "_journal_handler", None)
        if handler is not None:
            decky.logger.removeHandler(handler)
        diary.stop(timeout=1.0)

    def _prepare_shutdown(self) -> None:
        self._cancel_charge_limit_reconcile("shutdown")
        self._stop_charge_limit_full_once_monitor()
        self._shutting_down = True
        self._stop_mute_key()
        if task := getattr(self, "_controller_boot_task", None):
            task.cancel()
        if not getattr(self, "_hud_shutdown", False):
            self._hud_shutdown = True
            self._hud_generation = int(getattr(self, "_hud_generation", 0)) + 1
            coordinator = getattr(self, "_hud_coordinator", None)
            if coordinator is not None:
                coordinator.close(self._hud_generation, self._restore_hud_safe)
        self._cpu_shutdown = True
        self._gpu_shutdown = True
        self._next_cpu_generation()
        self._next_gpu_generation()
        self._begin_theme_shutdown()
        self._begin_tdp_shutdown()
        self._cancel_color_revert()
        wait_task = getattr(self, "_display_wait_task", None)
        if wait_task is not None:
            wait_task.cancel()
            self._display_wait_task = None
        self._stop_night_loop()
        self._stop_ps5_console_loop()
        self._audio_shutdown = True
        close_audio = getattr(getattr(self, "_audio", None), "close", None)
        if callable(close_audio):
            close_audio()
        audio_task = getattr(self, "_audio_task", None)
        self._audio_task = None
        if audio_task is not None:
            audio_task.cancel()
        support_task = getattr(self, "_support_task", None)
        self._support_task = None
        if support_task is not None:
            support_task.cancel()
        engine_task = getattr(self, "_engine_update_task", None)
        self._engine_update_task = None
        if engine_task is not None:
            engine_task.cancel()
        if getattr(self, "_sampler", None) is not None:
            self._sampler.stop()
        self._cancel_queued_offloads()
        self._ambient_stop()
        self._hud_v2_stop()
        self._close_steam_cleaner_sync()
        self._close_upscalers_sync()

    def _perform_shutdown_handoff(
        self, stage: str, preserve_recovery=False
    ) -> None:
        fans_released = (
            self._restore_fans_safe() if self._fans_owned_by_panel() else True
        )
        desktop_power_released = self._restore_desktop_power_safe()
        self._restore_color_safe()
        decky.logger.info("Shutdown stage %s:peripheral-handoff-attempted", stage)
        decky.logger.info(
            "Shutdown stage %s:fan-handoff ok=%s",
            stage,
            fans_released,
        )
        decky.logger.info(
            "Shutdown stage %s:desktop-power-handoff ok=%s",
            stage,
            desktop_power_released,
        )
        cpu_released = (
            self._release_cpu_controls_sync(
                stage, preserve_frequency_ownership=True
            )
            if preserve_recovery
            else self._release_cpu_controls_sync(stage)
        )
        decky.logger.info(f"Shutdown stage {stage}:cpu-handoff ok=%s", cpu_released)
        guard = getattr(self, "_sleep_core_guard", None)
        if cpu_released and guard is not None:
            guard.remove(reload=False)
        gpu_released = (
            self._release_gpu_clock_sync(stage, preserve_ownership=True)
            if preserve_recovery
            else self._release_gpu_clock_sync(stage)
        )
        decky.logger.info(f"Shutdown stage {stage}:gpu-handoff ok=%s", gpu_released)
        power_released = (
            self._restore_power_handoff(preserve_ownership=True)
            if preserve_recovery
            else self._restore_power_handoff()
        )
        power_status = (
            "deferred"
            if power_released is None
            else "complete" if power_released
            else "failed"
        )
        decky.logger.info(
            f"Shutdown stage {stage}:power-handoff status=%s",
            power_status,
        )

        # Audio may wait for an activation in progress. Restore cooling and power first.
        self._restore_audio_safe()

        # HDR readback may stall when Gamescope is exiting. Restore cooling and power first.
        if not preserve_recovery:
            self._release_game_hdr()

    def _defer_shutdown_handoff(self, stage: str, remove_fan_conf: bool = False) -> bool:
        executor = getattr(self, "_apply_executor", None)
        if executor is None:
            return False

        def finish():
            self._perform_shutdown_handoff(stage)
            if remove_fan_conf:
                fan_expose.remove_conf()
            decky.logger.info("Shutdown stage %s:deferred-complete", stage)

        try:
            executor.submit(finish)
            return True
        except Exception:  # noqa: BLE001
            decky.logger.exception("Shutdown stage %s:deferred-submit-failed", stage)
            return False

    def _handoff_after_drain_timeout(
        self, stage: str, remove_fan_conf: bool = False
    ) -> None:
        self._perform_shutdown_handoff(
            f"{stage}-emergency", preserve_recovery=True
        )
        if remove_fan_conf:
            fan_expose.remove_conf()
        self._defer_shutdown_handoff(
            f"{stage}-final", remove_fan_conf=remove_fan_conf
        )
        self._shutdown_apply_executor(cancel_futures=False)

    def _shutdown_apply_executor(self, cancel_futures: bool = True) -> None:
        ex = getattr(self, "_apply_executor", None)
        if ex is not None:
            try:
                ex.shutdown(wait=False, cancel_futures=cancel_futures)
            except TypeError:
                ex.shutdown(wait=False)
            self._apply_executor = None

    def _stop_mute_key(self) -> None:
        if self._mute_key is not None:
            self._mute_key.stop.set()
            self._mute_key = None

    def _shutdown_controller_action_executor(self) -> None:
        backend = getattr(self, "_controller_backend", None)
        if isinstance(backend, controller_factory.DeckBackend):
            closer = threading.Thread(target=backend.close, daemon=True)
            closer.start()
            closer.join(timeout=1.5)
            if closer.is_alive():
                decky.logger.warning("Deck shortcut shutdown still pending")
        executor = getattr(self, "_controller_action_executor", None)
        if executor is not None:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                executor.shutdown(wait=False)
            self._controller_action_executor = None

    def _finish_theme_shutdown_sync(self) -> None:
        executor = getattr(self, "_theme_executor", None)

        def recover() -> list[dict]:
            return theme_packages.recover_theme_transactions(
                self._themes_root(),
                receipts_path=self._theme_receipts_path(),
            )

        stuck = False
        try:
            if executor is None:
                recovered = recover()
            else:
                pending = executor.submit(recover)
                wait_futures([pending], timeout=_THEME_SHUTDOWN_TIMEOUT_S)
                # Still queued: the worker waits for the network, and the next start rolls back what is left.
                stuck = pending.cancel()
                recovered = [] if stuck else pending.result()
                if stuck:
                    decky.logger.warning("Theme worker still busy: pending rollback left for the next start")
            if recovered:
                decky.logger.warning("Rolled back %s pending theme transaction(s)", len(recovered))
        except Exception as error:  # noqa: BLE001
            decky.logger.error("Pending theme rollback failed: %s", error)
        finally:
            self._shutdown_theme_executor(wait=not stuck)

    def _shutdown_theme_executor(self, wait: bool = True) -> None:
        channels = getattr(self, "_theme_channel_executor", None)
        if channels is not None:
            channels.shutdown(wait=False, cancel_futures=True)
            self._theme_channel_executor = None
        ex = getattr(self, "_theme_executor", None)
        if ex is not None:
            ex.shutdown(wait=wait)
            self._theme_executor = None

    def _shutdown_hardware(self, stage: str) -> None:
        """Decky can stop the event loop at the first suspension."""
        # Ahead of anything that can block or fail: after an uninstall nobody else would wake a frozen game.
        try:
            if getattr(self, "_freezer", None) is not None:
                self._freezer.shut()
        except Exception as error:  # noqa: BLE001
            decky.logger.warning("Game thaw failed (%s)", type(error).__name__)
        self._stop_pulse()
        self._prepare_shutdown()
        uninstall = stage == "uninstall"
        try:
            drained = self._drain_offloaded_sync(_SHUTDOWN_DRAIN_TIMEOUT_S)
            if drained:
                decky.logger.info("Shutdown stage %s:drained", stage)
                self._perform_shutdown_handoff(stage)
                if uninstall:
                    fan_expose.remove_conf()
                self._shutdown_apply_executor()
            else:
                decky.logger.warning("Shutdown stage %s:drain-timeout", stage)
                self._handoff_after_drain_timeout(stage, remove_fan_conf=uninstall)
        finally:
            self._shutdown_controller_action_executor()
            self._finish_theme_shutdown_sync()

    async def _uninstall(self) -> None:
        decky.logger.info("Shutdown stage uninstall:begin")
        self._shutdown_hardware("uninstall")
        await self._stop_pixel()
        await self._stop_steam_inventory_compat()
        decky.logger.info("Panel de Control uninstalled")
        self._stop_journal()


journal.trace_calls(
    Plugin,
    untraced=frozenset({
        "set_ui_active", "set_current_game", "set_ui_prefs", "kiosk_steam_result", "set_eco_screen",
        "get_accessories_state", "preview_accessory_scene", "list_accessory_drawings", "load_accessory_drawing",
        "get_theme_storage", "set_theme_storage", "force_close_game", "pause_theme_game", "resume_theme_game",
        "hold_theme_games",
    }),
    automatic=frozenset({"load_theme_extension"}),
    hidden_arguments=frozenset({
        "submit_report", "set_aside_theme_leftovers", "add_upscaler_mod", "set_upscaler_eclipse_mod", "prepare_early_theme_install",
        "commit_theme_install", "rollback_theme_install", "acknowledge_theme_install_rollback",
        "begin_theme_activation", "settle_theme_activation", "acknowledge_theme_activation",
        "save_accessory_drawing", "accessory_event",
        # Weather options carry the user's city.
        "set_accessory_scene", "set_accessory_game_scene", "search_accessory_cities",
    }),
    untraced_when={"kiosk_steam": lambda args: bool(args) and str(args[0]) in kiosk_bridge_reads},
)
