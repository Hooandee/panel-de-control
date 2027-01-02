import type { PowerTabId, PowerTabValues } from "./power/tabsApi";
import { notifyPowerOwnershipChanged } from "./tdp/powerOwnershipInvalidation";
import type { LevelFrequencies, PowerUnit } from "./tdp/unit";
import { callable as deckyCallable } from "@decky/api";
import { observeCommand } from "./system/featureAnalytics";
import { analyticsConsent, type BatchStatus, type ProductEvent } from "./system/productAnalytics";
import type { LaunchTools } from "./launch/catalog";
import type { CleanerPlan, CleanerResult, CleanerState } from "./cleaner/types";
import type { ProtonPlan, ProtonResult, ProtonState } from "./cleaner/protonTypes";
import { UPSCALERS_OVERVIEW_EVENT } from "./upscalers/types";
import type { AutoRepairResult, GameDetail, IniSection, UpscalerChoice, UpscalerJob, UpscalersOverview, VerifyResult } from "./upscalers/types";

const callable: typeof deckyCallable = <Args extends unknown[] = [], Result = void>(route: string) =>
  observeCommand(route, deckyCallable<Args, Result>(route));

// callable<[arg types], ReturnType>("exact_backend_method_name")
// Names must match the Python `async def` on the Plugin class exactly.
export const getVersion = callable<[], string>("get_version");
export const freezeLostCopies = callable<[], Record<string, string>>("freeze_lost_copies");

export const getSteamCleanerState = callable<[], CleanerState>("get_steam_cleaner_state");
export const scanSteamCleaner = callable<[], CleanerState>("scan_steam_cleaner");
export const prepareSteamCleaner = callable<[
  scanId: string, entryIds: string[], forceEntryIds?: string[],
], CleanerPlan>("prepare_steam_cleaner");
export const executeSteamCleaner = callable<[
  planId: string, confirmCompatdata: boolean,
], CleanerResult>("execute_steam_cleaner");
export const cancelSteamCleaner = callable<[], CleanerState>("cancel_steam_cleaner");
export const measureSteamScreenshotPaths = callable<[
  paths: string[],
], Record<string, number | null>>("measure_steam_screenshot_paths");
export type SteamMediaEvent = "scan_started" | "scan_completed" | "scan_failed" | "scan_cancelled" | "cleanup_started" | "cleanup_completed" | "cleanup_failed";
export type SteamMediaSource = "none" | "screenshots" | "recordings" | "clips" | "measurement";
export type SteamMediaReason = "none" | "steam_rejected" | "invalid_response" | "item_changed" | "active_recording" | "steam_api_error" | "invalid_item" | "measurement_failed" | "section_closed";
export const recordSteamMediaEvent = callable<[
  event: SteamMediaEvent, operationId: string, count: number, errors: number,
  source: SteamMediaSource, reason: SteamMediaReason,
], boolean>("record_steam_media_event");
export const getProtonCleanerState = callable<[], ProtonState>("get_proton_cleaner_state");
export const scanProtonCleaner = callable<[], ProtonState>("scan_proton_cleaner");
export const prepareProtonCleaner = callable<[
  scanId: string, entryIds: string[],
], ProtonPlan>("prepare_proton_cleaner");
export const executeProtonCleaner = callable<[
  planId: string,
], ProtonResult>("execute_proton_cleaner");

export const prepareRemoteThemeInstall = callable<[
  themeId: string,
  expectedVersion: string,
], unknown>("prepare_remote_theme_install");
export const checkThemeReleases = callable<[force: boolean], unknown>("check_theme_releases");
export const checkThemeEarly = callable<[force: boolean], unknown>("check_theme_early");
export const prepareEarlyThemeInstall = callable<[archivePath: string, catalogId?: string], unknown>("prepare_early_theme_install");
export const prepareChannelThemeInstall = callable<[themeId: string, expectedVersion: string], unknown>("prepare_channel_theme_install");
export const checkThemeChannels = callable<[force: boolean], unknown>("check_theme_channels");
export const reviewThemeAccess = callable<[], unknown>("review_theme_access");
export const setThemeChannel = callable<[themeId: string, channel: string], unknown>("set_theme_channel");
export const getConnectAccess = callable<[themeId: string], unknown>("get_connect_access");
export const startConnectLink = callable<[], unknown>("start_connect_link");
export const checkConnectLink = callable<[], unknown>("check_connect_link");
export const cancelConnectLink = callable<[], unknown>("cancel_connect_link");
export const unlinkConnect = callable<[], unknown>("unlink_connect");
export const earlyThemeArchiveFolder = callable<[], string>("early_theme_archive_folder");
export const listThemeExtensions = callable<[], unknown>("list_theme_extensions");
export const getThemeHealth = callable<[], unknown>("get_theme_health");
export const setAsideThemeLeftovers = callable<[disabled: string[]], unknown>("set_aside_theme_leftovers");
export const restoreThemeCleanup = callable<[], unknown>("restore_theme_cleanup");
export const acknowledgeThemeCleanupUndo = callable<[], unknown>("acknowledge_theme_cleanup_undo");
export const getThemePatchLabels = callable<[
  catalogId: string,
  cssLoaderName: string,
], unknown>("get_theme_patch_labels");
export const getThemeActions = callable<[
  catalogId: string,
  cssLoaderName: string,
], unknown>("get_theme_actions");
export const loadThemeExtension = callable<[
  catalogId: string,
  version: string,
], unknown>("load_theme_extension");
export const getThemeStorage = callable<[catalogId: string, key: string], unknown>("get_theme_storage");
export const setThemeStorage = callable<[
  catalogId: string,
  key: string,
  value: string,
], unknown>("set_theme_storage");
export const forceCloseGame = callable<[appid: string], unknown>("force_close_game");
export const commitThemeInstall = callable<[transaction: string], unknown>("commit_theme_install");
export const discardThemeExtensionReceipt = callable<[catalogId: string], unknown>(
  "discard_theme_extension_receipt",
);
export const rollbackThemeInstall = callable<[transaction: string], unknown>("rollback_theme_install");
export const getThemeInstallRecoveries = callable<[], unknown>("get_theme_install_recoveries");
export const acknowledgeThemeInstallRollback = callable<[transaction: string], unknown>(
  "acknowledge_theme_install_rollback",
);
export const getSteamClassMap = callable<[], unknown>("get_steam_class_map");
export const getThemeClassMapReload = callable<[bundler: string], unknown>("get_theme_class_map_reload");
export const acknowledgeThemeClassMapReload = callable<[], unknown>("acknowledge_theme_class_map_reload");
export const recordSteamClassBridge = callable<[report: Record<string, unknown>], boolean>(
  "record_steam_class_bridge",
);
export const recordUiDiagnostic = callable<[
  area: string, code: string, detail: string,
], boolean>("record_ui_diagnostic");
export const productAnalyticsEnabled = callable<[], boolean>("product_analytics_enabled");
export const productAnalyticsPendingDisable = callable<[], boolean>("product_analytics_pending_disable");
export const setProductAnalytics = callable<[enabled: boolean], boolean>("set_product_analytics");
export const recordProductEvents = callable<[events: ProductEvent[]], BatchStatus>("record_product_events");
export const recordUiEvent = callable<[
  area: string, action: string, detail: string, ok: boolean,
], boolean>("record_ui_event");
export const recordThemeFailure = callable<[
  operation: string, code: string, message: string,
], boolean>("record_theme_failure");
export const beginThemeActivation = callable<[snapshot: unknown], unknown>("begin_theme_activation");
export const getThemeActivationRecovery = callable<[], unknown>("get_theme_activation_recovery");
export const settleThemeActivation = callable<[transaction: string], unknown>("settle_theme_activation");
export const acknowledgeThemeActivation = callable<[transaction: string], unknown>(
  "acknowledge_theme_activation",
);

// Detected host tools (lsfg/mangohud/gamemode/…) + distro for the launch-options
// pills. LaunchTools is defined in the pure catalog module (no @decky import).
export type { LaunchTools };
export const getLaunchTools = callable<[], LaunchTools>("get_launch_tools");
// Launch-option capabilities detected from the game's installed Proton build.
// `found` false means native/non-Steam/missing, so no Proton options are offered.
export interface ProtonCaps {
  envs: string[];
  found: boolean;
}
export const getProtonCaps = callable<[compatName: string], ProtonCaps>("get_proton_caps");
export interface KioskState {
  supported: boolean;
  available: boolean;
  reason: string;
  enabled: boolean;
  running: boolean;
  mechanism: string | null;
  last_error: string | null;
}
export const getKioskState = callable<[], KioskState>("get_kiosk_state");
export const setKioskEnabled = callable<[enabled: boolean], KioskState>("set_kiosk_enabled");
export const kioskSteamResult = callable<[requestId: number, ok: boolean, result: unknown], boolean>("kiosk_steam_result");
// Pill usage counts ({pill_id: times applied}) → the editor surfaces the most-used.
export const getLaunchUsage = callable<[], Record<string, number>>("get_launch_usage");
export const bumpLaunchUsage = callable<[ids: string[]], boolean>("bump_launch_usage");
// User-defined launch-variable library (env / game args). set_* returns the stored
// (shape-coerced) list.
import type { CustomVarDef } from "./launch/customVars";
export type { CustomVarDef };
export const getCustomLaunchVars = callable<[], CustomVarDef[]>("get_custom_launch_vars");
export const setCustomLaunchVars = callable<[vars: CustomVarDef[]], CustomVarDef[]>("set_custom_launch_vars");

// Durable mirror of the frontend's localStorage prefs (a null value removes a key).
export const getUiPrefs = callable<[], Record<string, string>>("get_ui_prefs");
export const setUiPrefs = callable<[Record<string, string | null>], boolean>("set_ui_prefs");

// Durable module enable/disable state. `disabled` = the user-disabled set (generic
// ids + power/learning folded in). set_ui_module returns the fresh set after applying.
export const getUiModules = callable<[], { disabled: string[] }>("get_ui_modules");
export const setUiModule = callable<[string, boolean], { disabled: string[] }>("set_ui_module");
export const resetUiModules = callable<[], { disabled: string[] }>("reset_modules");

export interface DeviceInfo {
  key: string;
  selective_paddles?: boolean;
  display_name: string;
  chip: string;
  vendor: string;
  arch?: "x86" | "arm";
  tdp_min: number;
  tdp_default: number;
  tdp_max: number;
  tdp_max_charger: number;
  is_generic: boolean;
  monitor_only_power_fans?: boolean;
  capped_ryzenadj_max_w?: number | null;
  // When true, the shell shows the experimental marker for this recognised model.
  experimental: boolean;
  cooler_max: number | null;
  // The cooler ceiling is charger-only and never reaches presets or Auto-TDP.
  cooler_charger_only?: boolean;
  experimental_tdp_max_ac: number | null;
  // GPU generation ("rdna2"|"rdna3"|"rdna35"|"rdna4"|"intel"|"unknown") for the
  // launch-options upscaler gating (FSR4 = rdna3/rdna4).
  gpu_gen: string;
  // When true, the charger headroom (tdp_max_charger above tdp_max) is only reachable
  // with the charger connected — the firmware caps the sustained limit on battery. Hide
  // the "raise on battery" toggle; the arc shows the locked charger segment instead.
  charger_only_extra: boolean;
  display_refresh_hz?: number | null;
  desktop_mode?: boolean;
}

export const getDevice = callable<[], DeviceInfo>("get_device");
export const getThemeDeviceProfileKey = callable<[], string | null>("get_theme_device_profile_key");

export type DesktopPowerMode = "free" | "silent" | "balanced" | "performance" | "custom";
export interface DesktopTelemetry {
  cpu_watts: number | null;
  gpu_watts: number | null;
  gpu_busy: number | null;
  gpu_clock_mhz: number | null;
  gpu_clock_max_mhz: number | null;
  vram_used_mb: number | null;
  vram_total_mb: number | null;
}
export interface DesktopPowerState {
  supported: boolean;
  cpu_supported: boolean;
  cpu_policy_supported: boolean;
  cpu_policy: string | null;
  gpu_supported: boolean;
  mode: DesktopPowerMode;
  cpu_w: number | null;
  gpu_w: number | null;
  cpu_min_w: number;
  cpu_max_w: number;
  gpu_min_w: number | null;
  gpu_max_w: number | null;
  presets: Record<string, {
    cpu_w: number | null;
    cpu_policy: string | null;
    gpu_w: number | null;
  }>;
}
export interface DesktopState {
  enabled: boolean;
  automatic: boolean;
  manual_enabled: boolean;
  migration_pending: boolean;
  migration_failure: string | null;
  power: DesktopPowerState;
  telemetry: DesktopTelemetry | null;
  cpu: Record<string, unknown> | null;
}
export interface DesktopApplyResult {
  ok: boolean;
  mode: DesktopPowerMode;
  cpu_w: number | null;
  gpu_w: number | null;
  detail: string;
}
export const getDesktopState = callable<[], DesktopState>("get_desktop_state");
export const retryDesktopMigration = callable<[], DesktopState>("retry_desktop_migration");
export const setDesktopModeEnabled = callable<[enabled: boolean], DesktopState>("set_desktop_mode_enabled");
export const setDesktopPowerMode = callable<[mode: DesktopPowerMode], DesktopApplyResult>("set_desktop_power_mode");
export const setDesktopPowerLimits = callable<[cpuW: number, gpuW: number], DesktopApplyResult>("set_desktop_power_limits");

// Generic (unrecognised) or experimental (recognised, unconfirmed): both drive the
// header badge and the Ajustes note.
export const isUnvalidated = (d: DeviceInfo): boolean => d.is_generic || d.experimental;

export interface TdpLimits {
  min: number;
  default: number;
  max: number;
  max_ac: number;
}

export interface AutoTdpConfig {
  enabled: boolean;
  target_fps: number;
  initial_tdp: number;
  min_tdp: number | null;
  max_tdp: number | null;
}

export type AutoTdpMode = "warming" | "holding" | "optimizing" | "recovering" | "paused";

export interface AutoTdpLive {
  state: AutoTdpMode;
  reason: string;
  setpoint: number | null;
  fps: number | null;
  target_fps: number | null;
  signal_age_s: number | null;
  focus: string | null;
  seed_source: "initial" | "learned" | null;
  seed_watts: number | null;
  held_watts: number | null;
}

export interface LevelBound {
  min: number;
  max: number;
}

export interface Levels {
  pl1: number;
  pl2: number;
  pl3: number;
}

export type TdpOwnershipStatus =
  | "in_sync"
  | "constrained"
  | "settling"
  | "drift"
  | "rejected"
  | "unverifiable"
  | "unsupported";

export interface TdpRailReading {
  applied: number | null;
  min: number | null;
  max: number | null;
}

export interface TdpOwnership {
  status: TdpOwnershipStatus;
  reason: string;
  requested: Partial<Levels>;
  target: Partial<Levels>;
  applied: Partial<Record<keyof Levels, number | null>>;
  surfaces: Record<string, Partial<Record<keyof Levels, TdpRailReading>>>;
  conflict_persistent: boolean;
  failures: number;
  overshoot?: TdpOvershoot | null;
  menu_floor?: boolean;
  low_battery_limited?: boolean;
}

export interface TdpOvershoot {
  state: "correcting" | "restored" | "unresolved";
  target_w: number;
  peak_w: number;
  age_s: number;
}

// Boost behaviour: how the SPPT/FPPT rails relate to the sustained PL1.
//   estable — flat (SPPT = FPPT = PL1), the default; "what you set is what it draws".
//   auto    — managed headroom (SPPT ≈ 1.2x, FPPT ≈ 1.4x), clamped to firmware max.
//   custom  — explicit additive margins (the offset sliders).
export type BoostMode = "estable" | "auto" | "custom";

export interface SteamDeckPptState {
  supported: boolean;
  source: "sysfs" | "compatibility_override" | null;
  slow: LevelBound | null;
  fast: LevelBound | null;
  visual_max: number;
  requested: { slow: number; fast: number };
  applied: { slow: number | null; fast: number | null };
}

export interface LowBatteryTdpHoldState {
  available: boolean;
  enabled: boolean;
  active: boolean;
  verified: boolean;
  status: "inactive" | "verified" | "unverified" | "failed" | "recovery_pending";
  applied_w: number | null;
  reason: string;
}

export interface TdpState {
  display_source?: "steam_live" | "saved";
  steam_readback_available?: boolean;
  game_power_owner?: GamePowerOwnerState;
  supported: boolean;
  // "level" on ARM: values are performance levels, never watts.
  unit?: PowerUnit;
  level_frequencies?: Record<string, LevelFrequencies> | null;
  auto_supported?: boolean;
  backend: string;
  recovery_pending?: boolean;
  request_min?: number;
  // Safe range; manual requests may go past it up to manual_max_ac on the charger.
  limits: TdpLimits;
  manual_max_ac?: number;
  extra_needs_accessory?: boolean;
  auto_limits: TdpLimits;
  auto_request_limits: TdpLimits;
  overclock?: {
    detected: boolean;
    max_w: number | null;
    source: "live" | "handoff" | null;
    status: "overclocked" | "stock" | "unavailable" | "unsupported";
    reason: string | null;
  };
  on_ac: boolean;
  appid: string | null;
  has_game_profile: boolean;
  // True when this game applies the global profile (no own value, or its own is toggled
  // to follow global). Its stored values are never deleted.
  follows_global: boolean;
  watts: number;
  global_watts: number;
  // ARM: the GPU can take its own level; null while it follows the CPU level (`watts`).
  gpu_level_supported?: boolean;
  gpu_level?: number | null;
  global_gpu_level?: number | null;
  applied_w: number | null;
  primary_rail?: "pl1" | "pl2" | "pl3";
  ppt?: SteamDeckPptState | null;
  supports_auto_tdp: boolean;
  supports_advanced: boolean;
  level_limits: { pl1?: LevelBound; pl2?: LevelBound; pl3?: LevelBound };
  levels: Levels;
  requested_levels?: Levels;
  boost_mode: BoostMode;
  global_levels: Levels;
  global_requested_levels?: Levels;
  global_boost_mode: BoostMode;
  auto_config: AutoTdpConfig;
  global_auto_config: AutoTdpConfig;
  auto_target_max_fps?: number | null;
  // The learned TDP band for the current game (honest reasons when not enough data).
  learned: TdpLearned;
  // Quick-preset watts for the arc buttons (curated per-model or derived from limits).
  presets: TdpPresets;
  // Firmware performance modes (e.g. low-power/balanced/performance/custom); empty
  // hides the selector. firmware_mode is the active one ("custom" = our TDP slider).
  firmware_modes: string[];
  firmware_mode: string;
  low_battery_hold: LowBatteryTdpHoldState;
  ownership: TdpOwnership;
  // Master switch: when false we stop writing rails → Potencia drops to monitor-only.
  tdp_control_enabled: boolean;
  // One-time full-screen notices already shown (durable across reboot).
  seen_autotdp_notice: boolean;
  seen_tdp_conflict_takeover: boolean;
  // The user closed the "Stop controlling TDP" card; Panel keeps control.
  hide_tdp_steamos_card: boolean;
  // AC kept dropping and coming back; null while power has been steady.
  charger_unstable: ChargerUnstable | null;
  // The kernel has asus-armoury but no power limits for this board yet, so TDP runs
  // through the legacy path; null once the kernel supports it.
  kernel_support: KernelSupport | null;
}

export interface KernelSupport {
  visible: boolean;
}

export interface ChargerUnstable {
  visible: boolean;
  started_at: number;
  last_at: number;
  transitions: number;
}

export interface TdpPresets {
  quiet: number;
  balanced: number;
  turbo: number;    // on battery
  turbo_ac: number; // on charger
}

export interface TdpLearned {
  floor: number | null;
  ceil: number | null;
  seed: number | null;
  observed_lo: number | null;
  observed_hi: number | null;
  enough: boolean;
  // disabled | no_game | no_data | too_few | one_level | error | ok
  reason: string;
  minutes: number;
  target_minutes: number;
}

export interface TdpApplyResult {
  requested_w: number;
  applied_w: number | null;
  ok: boolean;
  detail: string;
}

// Profile scope shared by the TDP and fan-curve features (and the ProfileSelector
// that both reuse).
export type Scope = "global" | "game";
export type TdpScope = Scope;

export interface FanInfo {
  label: string;
  rpm: number | null; // null = speed unknown this read (e.g. a sensor glitch)
  percent: number | null;
  max_rpm?: number | null;
  channel?: "system" | "gpu";
  // No tachometer: only the commanded duty is known (device-tree pwm-fan).
  duty_only?: boolean;
}

export interface TempInfo {
  label: string;
  celsius: number;
}

export interface FanState {
  supported: boolean;
  fans: FanInfo[];
  temps: TempInfo[];
  desktop?: true;
  device_key?: string | null;
}

export const getFanState = callable<[], FanState>("get_fan_state");

export const getTdpState = callable<[], TdpState>("get_tdp_state");
export const setLowBatteryTdpHold = callable<[enabled: boolean], TdpState>(
  "set_low_battery_tdp_hold",
);
export const setTdpWatts = callable<[watts: number, scope: TdpScope, appid: string | null, contextAppid: string | null], TdpApplyResult>("set_tdp_watts");
export const setGpuLevel = callable<[level: number | null, scope: TdpScope, appid: string | null, contextAppid: string | null], TdpApplyResult>("set_gpu_level");
export const createGameProfile = callable<[appid: string], void>("create_game_profile");
export type SteamPowerProfile = "active" | "inactive" | "unknown";
export type GamePowerOwner = "steam" | "pdc";
export interface GamePowerOwnerState {
  supported?: boolean;
  reset_pending?: boolean;
  context_appid: string | null;
  revision: number;
  observed: boolean;
  steam_profile: SteamPowerProfile | null;
  explicit_owner: GamePowerOwner | null;
  owner: GamePowerOwner | "unresolved" | null;
  write_allowed: boolean;
  reason: string;
  steam_settings?: Record<string, number | boolean>;
}
export interface GamePowerOwnerResult extends GamePowerOwnerState {
  ok: boolean;
  detail?: string | null;
}
export const getGamePowerOwner = callable<[], GamePowerOwnerState>("get_game_power_owner");
export interface SteamTdpSync {
  active: boolean;
  appid: string | null;
  /** Null while Panel picks the power by itself. */
  watts: number | null;
  max: number | null;
  /** Panel manages no power now: Steam's slider goes back to how Panel found it. */
  release: boolean;
  /** The game's own profile in Panel, when it came from an edit in Steam's. */
  steams_profile: Record<string, unknown> | null;
}
export const leaveSteamGameProfile = callable<[appid: string, keep: boolean, seen: unknown], boolean>("leave_steam_game_profile");
export const getSteamTdpSync = callable<[], SteamTdpSync>("get_steam_tdp_sync");
export const adoptSteamTdp = callable<[watts: number | null, contextAppid: string | null, gameOnly: boolean | null, age_s: number, left_behind: boolean], { ok: boolean; detail?: string; scope?: TdpScope }>("adopt_steam_tdp");
/** How Steam's TDP slider was before Panel moved it, for each set of Steam settings. */
export const getSteamSliderLoans = callable<[], Record<string, unknown>>("get_steam_slider_loans");
export const keepSteamSliderLoans = callable<[loans: object], boolean>("keep_steam_slider_loans");
export const prepareSteamTdpRelease = callable<[steam_max?: number, steam_watts?: number], boolean>("prepare_steam_tdp_release");
export const restoreTdpAfterSteamSync = callable<[steam_limited?: boolean, steam_max?: number], { ok: boolean }>("restore_tdp_after_steam_sync");
const requestGamePowerOwner = callable<[appid: string, owner: GamePowerOwner, expected_revision: number, steam_settings?: Record<string, number | boolean>], GamePowerOwnerResult>("set_game_power_owner");
const requestGameSteamSetting = callable<[appid: string, expected_revision: number, id: string, value: number | boolean], GamePowerOwnerResult>("update_game_steam_setting");
export async function setGamePowerOwner(...args: Parameters<typeof requestGamePowerOwner>): Promise<GamePowerOwnerResult> {
  const result = await requestGamePowerOwner(...args);
  if (result.ok) notifyPowerOwnershipChanged(result);
  return result;
}
export async function updateGameSteamSetting(...args: Parameters<typeof requestGameSteamSetting>): Promise<GamePowerOwnerResult> {
  const result = await requestGameSteamSetting(...args);
  if (result.ok) notifyPowerOwnershipChanged(result);
  return result;
}
const requestBeginGamePowerReset = callable<[appid: string | null, expected_revision: number], GamePowerOwnerResult & { token?: string }>("begin_game_power_reset");
const requestFinishGamePowerReset = callable<[token: string, steam_settings: Record<string, number | boolean>], GamePowerOwnerResult>("finish_game_power_reset");
const requestAbortGamePowerReset = callable<[token: string], GamePowerOwnerResult>("abort_game_power_reset");
export async function beginGamePowerReset(...args: Parameters<typeof requestBeginGamePowerReset>) {
  const result = await requestBeginGamePowerReset(...args);
  if (result.ok) notifyPowerOwnershipChanged(result);
  return result;
}
export async function abortGamePowerReset(...args: Parameters<typeof requestAbortGamePowerReset>) {
  const result = await requestAbortGamePowerReset(...args);
  if (result.ok) notifyPowerOwnershipChanged(result);
  return result;
}
export async function finishGamePowerReset(...args: Parameters<typeof requestFinishGamePowerReset>): Promise<GamePowerOwnerResult> {
  const result = await requestFinishGamePowerReset(...args);
  if (result.ok) notifyPowerOwnershipChanged(result);
  return result;
}
export const setCurrentGame = callable<[appid: string | null, name?: string | null, steam_profile?: SteamPowerProfile], TdpState>("set_current_game");
export const setTdpLevels = callable<[off2: number, off3: number, scope: TdpScope, appid: string | null, contextAppid: string | null], TdpApplyResult>("set_tdp_levels");
// Sets the boost mode; returns the full new TDP state so the UI updates the segmented
// control + rails in one round-trip.
export const setTdpBoostMode = callable<[mode: BoostMode, scope: TdpScope, appid: string | null, contextAppid: string | null], TdpState>("set_tdp_boost_mode");
// Firmware performance mode (Legion Go original). Device-global; returns fresh state.
export const setTdpFirmwareMode = callable<[mode: string], TdpState>("set_tdp_firmware_mode");

// Toggle a game between its own TDP profile and following the global one (never deletes
// the game's stored values). Returns the full new state.
export const setTdpFollowGlobal = callable<[follow: boolean, appid: string | null, contextAppid: string | null], TdpState>("set_tdp_follow_global");

// User power-preset library: quick-apply chips beyond the 3 built-ins, plus a full-screen
// manager. Stores order/hidden/custom; built-in watts come from TdpState.presets.
export interface PowerPresetBoost { mode: BoostMode; off2: number; off3: number }
export interface PowerPresetCustom { watts: number; icon: string; name: string; boost: PowerPresetBoost | null }
export interface PowerPresetState {
  order: string[];
  hidden: string[];
  custom: Record<string, PowerPresetCustom>;
}

export const getPowerPresets = callable<[], PowerPresetState>("get_power_presets");
export const createPowerPreset =
  callable<[watts: number, icon: string, boost: PowerPresetBoost | null, name: string], PowerPresetState>("create_power_preset");
export const updatePowerPreset =
  callable<[cid: string, watts: number, icon: string, boost: PowerPresetBoost | null, name: string], PowerPresetState>("update_power_preset");
export const deletePowerPreset = callable<[cid: string], PowerPresetState>("delete_power_preset");
export const movePowerPreset = callable<[cid: string, direction: number], PowerPresetState>("move_power_preset");
export const setPowerPresetHidden = callable<[cid: string, hidden: boolean], PowerPresetState>("set_power_preset_hidden");
export const applyPowerPreset =
  callable<[watts: number, scope: TdpScope, appid: string | null, boost: PowerPresetBoost | null, contextAppid: string | null], TdpApplyResult>("apply_power_preset");

export interface PowerDraw {
  game_peak?: { appid: string; watts: number; pl1: number };
  watts: number | null;
  gpu_busy: number | null;
  auto_tdp: boolean;
  setpoint: number | null;
  // Live PL1 the firmware actually holds (reflects download mode + external HHD/Steam
  // changes + chip clamp). null when the backend can't read it back.
  applied: number | null;
  // Live charger state, polled every second so the UI can refresh the slider ceiling
  // (battery vs charger) the instant the charger is plugged or unplugged.
  on_ac: boolean;
  ownership: TdpOwnership;
  auto: AutoTdpLive;
}

export const getPowerDraw = callable<[], PowerDraw>("get_power_draw");
export const setAutoTdp = callable<[enabled: boolean, scope: TdpScope, appid: string | null, contextAppid: string | null], { auto_tdp: boolean; ok?: false }>("set_auto_tdp");
export const setAutoTdpConfig = callable<[
  targetFps: number,
  initialTdp: number,
  scope: TdpScope,
  appid: string | null,
  contextAppid: string | null,
  minTdp?: number | null,
  maxTdp?: number | null,
], TdpState>("set_auto_tdp_config");
// Signals Steam/QAM visibility so Auto-TDP can hold its controller setpoint while
// temporarily applying the device default within the user's automatic range.
export const setUiActive = callable<[enabled: boolean], boolean>("set_ui_active");

// ---- TDP control / conflict take-over -------------------------------------
// The backend finds both the system daemons and the plugins that manage the TDP.
export const getTdpConflict =
  callable<[], {
    hhd_present: boolean;
    hhd_managing: boolean;
    powerstation_active: boolean;
    steamos_manager_active?: boolean | null;
    plugins?: string[];
  }>("get_tdp_conflict");
// Hand HHD's TDP module over to us (reversible; saves its previous value).
export const takeTdpControl =
  callable<[], { ok: boolean; hhd_managing: boolean }>("take_tdp_control");
// The TDP master switch (get/set_tdp_control_enabled) is driven via the module
// editor now (power module → set_ui_module), so it has no dedicated frontend binding.
// One-time-notice flags (durable, backend-persisted).
export const setSeenAutotdpNotice =
  callable<[seen: boolean], boolean>("set_seen_autotdp_notice");
export const setSeenTdpConflictTakeover =
  callable<[seen: boolean], boolean>("set_seen_tdp_conflict_takeover");
export const setHideTdpSteamosCard =
  callable<[hidden: boolean], boolean>("set_hide_tdp_steamos_card");
export const dismissChargerNotice = callable<[], boolean>("dismiss_charger_notice");
export const dismissKernelSupportNotice = callable<[], boolean>("dismiss_kernel_support_notice");

export type FanScope = Scope;
// "adaptive" = the learned curve (computed live from telemetry). Choosing it IS
// the opt-in to auto-learning for that scope.
export type FanPreset = "auto" | "adaptive" | "silent" | "balanced" | "performance" | "custom";

export interface FanPresetDef {
  id: "silent" | "balanced" | "performance";
  points: [number, number][];
}

export interface FanCurveState {
  supported: boolean;
  // Software-loop backends can wedge → the UI offers a reset; hardware-curve can't.
  resettable: boolean;
  source: string | null;
  pwm_max: number;
  // Read-only firmware curve (MSI Claw): the device can't be controlled but its
  // firmware fan curve is legible over the EC and shown informationally. Non-null
  // only when unsupported; null everywhere else.
  firmware_points: { temp: number; pct: number }[] | null;
  preset: FanPreset;
  points: [number, number][] | null;
  custom_points?: [number, number][] | null;
  // Silence↔cool bias for the adaptive mode (-100..100, 0 otherwise).
  bias: number;
  global_preset: FanPreset;
  global_points: [number, number][] | null;
  has_game_profile: boolean;
  // True when this game applies the global fan curve (no own, or toggled to follow).
  follows_global: boolean;
  appid: string | null;
  presets: FanPresetDef[];
  // Experimental EC fan control (Legion Go S): available = the device has the
  // unofficial channel; enabled = the user opted in. When available && !enabled the
  // control card shows the opt-in toggle instead of the editor.
  experimental_available: boolean;
  experimental_enabled: boolean;
  // Set only by reset_fan_control: whether the release to firmware actually landed.
  reset_ok?: boolean;
  // Host OS name (PRETTY_NAME) for the honest "curve not available on this OS"
  // message; null when unreadable.
  os_name: string | null;
  // Active firmware performance mode (Legion Go original) governing the fan, e.g.
  // "performance"; null when in custom / the device has no firmware modes.
  firmware_mode: string | null;
  // True when the device exposes firmware modes at all (even in custom) — the fan
  // can't be curve-controlled here; a TDP mode governs it.
  has_firmware_modes: boolean;
  // OneXPlayer Apex on SteamOS: the running kernel lacks the fan driver (it ships in
  // a newer kernel), so control will start working once SteamOS updates. Drives an
  // honest note; meanwhile the experimental EC path is offered.
  kernel_pending?: boolean;
  // Legion Go original with Secure Boot on: the kernel refuses the only fan-control path.
  kernel_locked?: boolean;
  device_key?: string | null;
  independent?: boolean;
  // Desktop PCs: the independent channels. With `split` (ASUS): one entry per fan
  // (cpu = pwm1, gpu = pwm2) carrying its own curve.
  channels?: Array<DesktopFanChannel | SplitFanChannel>;
  // The hardware exposes two independent tables (ASUS) -> "Juntos / Por separado" is offered.
  split_available?: boolean;
  // Per-channel mode is active (always false when !split_available).
  split?: boolean;
  split_preset?: Exclude<FanPreset, "adaptive">;
  points_by_channel?: Record<SplitFanKey, [number, number][]> | null;
  custom_points_by_channel?: Record<SplitFanKey, [number, number][]> | null;
  apply_ok?: boolean;
  rollback_ok?: boolean;
  board_fans?: BoardFanState;
  target_temp?: FanTargetState;
}

// PlayStation 5: the firmware drives the fan to hold a target temperature.
export interface FanTargetState {
  supported: boolean;
  celsius: number | null;
  target: number | null;
  min: number;
  max: number;
  default: number;
  presets: { id: "quiet" | "balanced" | "cool" | "max"; celsius: number }[];
  other_controller?: string | null;
  guard_active?: boolean;
  ok?: boolean;
  detail?: string;
}

// Desktop PCs: opt-in loading of the motherboard's fan driver.
export interface BoardFanState {
  supported: boolean;
  enabled?: boolean;
  available?: string[];
  loaded?: string[];
  loaded_by_panel?: string[];
  channels?: number;
  control_off?: boolean;
  last?: { action: string; ok: boolean; channels: number; detail: string } | null;
}

export type SplitFanKey = "cpu" | "gpu";

export interface SplitFanChannel {
  key: SplitFanKey;
  preset: Exclude<FanPreset, "adaptive">;
  points: [number, number][] | null;
}

export interface DesktopFanChannel {
  key: "system" | "gpu";
  preset: Exclude<FanPreset, "adaptive">;
  points: [number, number][] | null;
  sensor: string | null;
  rpm: number | null;
  max_rpm: number | null;
  controllable: boolean;
}

// Learning on/off (get/set_telemetry_enabled) is driven via the module editor now
// (learning module → set_ui_module), so it has no dedicated frontend binding.
// Wipe all learned usage data (start from scratch). Doesn't touch manual profiles.
export const resetTelemetry = callable<[], boolean>("reset_telemetry");

// Capability + opt-in snapshot for the persistent learning banner. Reports what
// THIS device can actually learn (no fan tag if it can't write curves).
export interface LearningStatus {
  telemetry_enabled: boolean;
  tdp_supported: boolean;
  fan_supported: boolean;
  auto_tdp_active?: boolean;
}

export const getLearningStatus = callable<[], LearningStatus>("get_learning_status");

export const getUnlockBatteryMax = callable<[], boolean>("get_unlock_battery_max");
export const setUnlockBatteryMax = callable<[enabled: boolean], boolean>("set_unlock_battery_max");
export const getCoolerBoost = callable<[], boolean>("get_cooler_boost");
export const setCoolerBoost = callable<[enabled: boolean], boolean>("set_cooler_boost");
export const getExperimentalTdpUnlock = callable<[], boolean>("get_experimental_tdp_unlock");
export interface ExperimentalTdpUnlockResult {
  enabled: boolean;
  ok: boolean;
  detail: string;
}
export const setExperimentalTdpUnlock = callable<
  [enabled: boolean],
  ExperimentalTdpUnlockResult
>("set_experimental_tdp_unlock");

export const getFanCurveState = callable<[], FanCurveState>("get_fan_curve_state");
// Opt in/out of experimental EC fan control (Legion Go S). Returns the fresh state.
export const setFanExperimental =
  callable<[enabled: boolean], FanCurveState>("set_fan_experimental");
export const resetFanControl = callable<[], FanCurveState>("reset_fan_control");
export interface ConsoleLightPreset {
  id: string;
  animated: boolean;
}

export interface ConsoleState {
  supported: boolean;
  temps?: { apu: number | null; ssd: number | null };
  led?: {
    supported: boolean;
    presets: ConsoleLightPreset[];
    active: string | null;
    pending: boolean;
    last: { ok: boolean; preset: string; detail: string } | null;
  };
  guard?: {
    enabled: boolean;
    threshold: number;
    effective_threshold: number;
    blocked: "fan_module_off" | null;
    alarm: boolean;
    alarm_supported: boolean;
    active: boolean;
    fan_held: boolean;
    fan_supported: boolean;
    last_beep: string | null;
  };
  ok?: boolean;
  detail?: string;
}

export const getConsoleState = callable<[], ConsoleState>("get_console_state");
export const setConsoleLed = callable<[preset: string], ConsoleState>("set_console_led");
export const setThermalGuard =
  callable<[enabled: boolean | null, threshold: number | null, alarm: boolean | null], ConsoleState>("set_thermal_guard");
export const setFanTargetTemp =
  callable<[celsius: number | null], FanTargetState>("set_fan_target_temp");
export const setBoardFanEnabled =
  callable<[enabled: boolean], BoardFanState>("set_board_fan_enabled");
export const setFanPreset =
  callable<[preset: FanPreset, scope: FanScope, appid: string | null], FanCurveState>("set_fan_preset");
export const setFanFollowGlobal =
  callable<[follow: boolean, appid: string | null], FanCurveState>("set_fan_follow_global");
export const setFanCurvePoints =
  callable<[points: [number, number][], scope: FanScope, appid: string | null, channel?: SplitFanKey | null],
    FanCurveState>("set_fan_curve_points");
// Joined <-> per-channel ("Juntos / Por separado"); only where `split_available`.
export const setFanSplit =
  callable<[split: boolean, scope: FanScope, appid: string | null], FanCurveState>("set_fan_split");
export const setFanCurveAuto =
  callable<[scope: FanScope, appid: string | null], FanCurveState>("set_fan_auto");
// Adaptive (learned) mode. Selecting it drives the learned curve (or firmware auto
// until enough data). The bias variant sets the silence↔cool dial for the mode.
export const setFanAdaptive =
  callable<[scope: FanScope, appid: string | null], FanCurveState>("set_fan_adaptive");
export const setFanAdaptiveBias =
  callable<[bias: number, scope: FanScope, appid: string | null], FanCurveState>("set_fan_adaptive_bias");
export const setDesktopFanCurve =
  callable<[channel: "system" | "gpu", preset: Exclude<FanPreset, "adaptive">,
            points: [number, number][] | null, scope: FanScope, appid: string | null], FanCurveState>("set_desktop_fan_curve");
export const setDesktopFanFollowGlobal =
  callable<[follow: boolean, appid: string | null], FanCurveState>("set_desktop_fan_follow_global");

// Fan-curve suggestion fit to a game's observed temperature band.
export interface FanSuggestion {
  available: boolean;
  // ok | disabled | unsupported | no_game | no_data | too_few | flat | error
  reason: string;
  minutes: number;
  target_minutes: number;
  // Raw in-game dwell (and target), so the UI derives the learning bar + "min left"
  // honestly at the round-up boundary rather than from rounded minutes.
  seconds: number;
  target_seconds: number;
  band: { floor: number; typical: number; high: number; peak: number } | null;
  curves: { quiet: [number, number][]; balanced: [number, number][]; cool: [number, number][] } | null;
}

export const getFanSuggestion =
  callable<[appid: string | null], FanSuggestion>("get_fan_suggestion");

// ---- Battery (Sistema) ----------------------------------------------------
// Every field is nullable: the device may not expose it, and we don't fabricate a
// value (a hidden stat beats a wrong one).
export interface BatteryInfo {
  present: boolean;
  percent: number | null;
  // Charging | Discharging | Full | Not charging | Unknown
  status: string | null;
  health_percent: number | null;
  cycle_count: number | null;
  energy_now_mwh: number | null;
  energy_full_mwh: number | null;
  energy_full_design_mwh: number | null;
  power_now_w: number | null;
  eta_seconds: number | null;
  ac_online: boolean | null;
}

export interface ChargeLimit {
  limit_unconfirmed?: boolean;
  backend: string;
  supported: boolean;
  // false = firmware-controlled on/off cap (no slider — e.g. Lenovo conservation)
  adjustable: boolean;
  managed: boolean;
  enabled: boolean;
  percent: number;
  applied_percent: number | null;
  min: number;
  max: number;
  full_charge_once: {
    available: boolean;
    active: boolean;
    status: "inactive" | "pending" | "active" | "failed";
    expires_at: number | null;
  };
}

export interface BatteryState {
  battery: BatteryInfo;
  charge_limit: ChargeLimit;
}

export const getBatteryState = callable<[], BatteryState>("get_battery_state");
export const setChargeLimit =
  callable<[enabled: boolean, percent: number], ChargeLimit>("set_charge_limit");
export const setChargeLimitFullOnce =
  callable<[enabled: boolean], ChargeLimit>("set_charge_limit_full_once");

// ---- CPU (Sistema) --------------------------------------------------------
export interface CpuToggle {
  supported: boolean;
  enabled: boolean;
}

export type CpuFrequencyStatus =
  | "automatic"
  | "configured"
  | "applied"
  | "clamped"
  | "failed"
  | "partial"
  | "unsupported";

export interface CpuFrequencyPolicyState {
  name: string;
  cpus: number[];
  driver: string | null;
  hardware_min_khz: number;
  hardware_max_khz: number;
  applied_min_khz: number | null;
  applied_max_khz: number | null;
}

export interface CpuFrequencyState {
  supported: boolean;
  managed_by_power?: boolean;
  backend: string;
  manual: boolean;
  range_min_khz: number | null;
  range_max_khz: number | null;
  requested_min_khz: number | null;
  requested_max_khz: number | null;
  applied_min_khz: number | null;
  applied_max_khz: number | null;
  status: CpuFrequencyStatus;
  reason: string | null;
  epoch: number;
  policy_state: CpuFrequencyPolicyState[];
}

export interface CpuState {
  chip: string;
  cores: number | null;
  threads: number | null;
  base_khz: number | null;
  max_khz: number | null;
  smt: CpuToggle;
  boost: CpuToggle;
  // Active physical cores. cores_supported=false → the control is hidden.
  cores_supported: boolean;
  max_cores: number | null;
  active_cores: number | null;
  active_threads?: number | null;
  core_threads?: { present: number; online: number }[] | null;
  frequency: CpuFrequencyState;
  follows_global: boolean;
  has_game_profile: boolean;
}

export const getCpuState = callable<[], CpuState>("get_cpu_state");
export const setSmt = callable<[enabled: boolean, scope: TdpScope, appid: string | null, contextAppid: string | null], CpuState>("set_smt");
export const setCpuBoost = callable<[enabled: boolean, scope: TdpScope, appid: string | null, contextAppid: string | null], CpuState>("set_cpu_boost");
export const setActiveCores = callable<[count: number, scope: TdpScope, appid: string | null, contextAppid: string | null], CpuState>("set_active_cores");
export const setCpuFrequency = callable<[minKhz: number, maxKhz: number, scope: TdpScope, appid: string | null, contextAppid: string | null], CpuState>("set_cpu_frequency");
export const setCpuFrequencyAuto = callable<[scope: TdpScope, appid: string | null, contextAppid: string | null], CpuState>("set_cpu_frequency_auto");
export const setCpuFollowGlobal = callable<[follow: boolean, appid: string | null], CpuState>("set_cpu_follow_global");

// ---- Download mode (low power) --------------------------------------------
export interface EcoState {
  enabled: boolean;
  tdp_min_w: number;
  tdp_unit?: PowerUnit;
  affects_boost: boolean;
  affects_tdp?: boolean;
  // Brightness % to wake back to (the pre-eco snapshot).
  wake_brightness: number;
  // gamescope can switch the internal panel off (otherwise: black layer + minimum brightness).
  screen_off: boolean;
  screen_asleep: boolean;
}

export interface EcoScreenResult {
  ok: boolean;
  asleep: boolean;
}

export const getEcoState = callable<[], EcoState>("get_eco_state");
export const setEco = callable<[enabled: boolean, current_brightness: number], EcoState>("set_eco");
export const setEcoScreen = callable<[asleep: boolean], EcoScreenResult>("set_eco_screen");

// ── Self-updater — append to src/api.ts (it already imports { callable } from "@decky/api") ──

export interface UpdateInfo {
  current: string;
  latest: string;
  has_update: boolean;
  notes: string;
  download_url: string;
  error: string;
}

export interface InstallResult {
  ok: boolean;
  needs_restart: boolean;
  message: string;
}

export const checkUpdate = callable<[force: boolean], UpdateInfo>("check_update");
export const installUpdate = callable<[], InstallResult>("install_update");
export const restartLoader = callable<[], void>("restart_loader");

// ---- Pantalla (panel color via gamescope) ---------------------------------
export interface ColorPreset {
  saturation: number;   // 0..200, 100 neutral
  temperature: number;  // -100 cool .. +100 warm, 0 neutral
  contrast: number;     // -100 flat .. +100 punchy, 0 neutral
  gamma: number;        // -100 dark .. +100 bright midtones, 0 neutral
  hue: number;          // -100 .. +100 tint rotation, 0 neutral
  black: number;        // -100 deepen .. +100 lift black point, 0 neutral
  gain_r: number;       // 50..150, 100 = 1.0
  gain_g: number;
  gain_b: number;
  vibrance: number;     // -100 mute .. +100 boost, 0 neutral
}

export type Calibration = Omit<ColorPreset, "saturation">;

export interface ColorState extends ColorPreset {
  // False when the host has no gamescope color control → UI shows an honest note.
  supported: boolean;
  global_saturation: number;
  has_game_profile: boolean;
  follows_global: boolean;
  appid: string | null;
  // The one-tap per-model "OLED look" preset, or null on a real OLED panel.
  oled_look: ColorPreset | null;
  panel: string; // "lcd" | "oled"
  // A color change is previewed live but pending confirmation — it
  // auto-reverts to the saved value after `revert_seconds` unless confirmed.
  preview: boolean;
  revert_seconds: number;
  revert_remaining?: number | null;
  preview_scope?: Scope | null;
  preview_appid?: string | null;
  // True when an active look costs a bit of extra power on this device (Intel forces
  // gamescope composition so the look shows in-game) → the UI notes it (by name).
  perf_cost: boolean;
  device_name: string;
  // One-tap balanced looks available on this panel (native first) and the one the
  // active scope currently matches (null = a custom look).
  presets: string[];
  active_preset: string | null;
}

export interface GpuClockState {
  display_source?: "steam_live" | "saved";
  steam_readback_available?: boolean;
  game_power_owner?: GamePowerOwnerState;
  appid?: string | null;
  global_manual?: boolean;
  global_min?: number | null;
  global_max?: number | null;
  supported: boolean;
  managed_by_power?: boolean;
  // ARM: the Power level capping the GPU while Power owns its clock.
  power_level?: number | null;
  power_level_split?: boolean;
  manual: boolean;
  // PS5: the CPU boost makes the firmware ignore the GPU limit.
  cpu_boost_overrides?: boolean;
  range_min: number | null;
  range_max: number | null;
  // Discrete frequencies (MHz) on table-driven GPUs; null when any MHz value is valid.
  levels?: number[] | null;
  min: number | null;
  max: number | null;
  configured_min: number | null;
  configured_max: number | null;
  requested_min: number | null;
  requested_max: number | null;
  applied_min: number | null;
  applied_max: number | null;
  generation: number;
  status: "auto" | "applied" | "rejected" | "unsupported";
  reason: string | null;
  follows_global: boolean;
  has_game_profile: boolean;
}

export const getGpuClock = callable<[], GpuClockState>("get_gpu_clock");
export const setGpuClock =
  callable<[min_mhz: number, max_mhz: number, scope: TdpScope, appid: string | null, contextAppid: string | null], GpuClockState>("set_gpu_clock");
export const setGpuClockAuto = callable<[scope: TdpScope, appid: string | null, contextAppid: string | null], GpuClockState>("set_gpu_clock_auto");
export const setGpuFollowGlobal =
  callable<[follow: boolean, appid: string | null], GpuClockState>("set_gpu_follow_global");

export const getColorState = callable<[], ColorState>("get_color_state");
export const setSaturation =
  callable<[value: number, scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("set_saturation");
export const setColorFollowGlobal =
  callable<[follow: boolean, appid: string | null, contextAppid: string | null], ColorState>("set_color_follow_global");
export const previewCalibration =
  callable<[color: ColorPreset, scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("preview_calibration");
export const setCalibration =
  callable<[color: ColorPreset, scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("set_calibration");
export const discardCalibration =
  callable<[contextAppid: string | null], ColorState>("discard_calibration");
export const applyOledLook = callable<[scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("apply_oled_look");
export const previewOledLook = callable<[scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("preview_oled_look");
export const resetColor =
  callable<[scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("reset_color");
// Apply a balanced full-color look to a scope ("native" = back to the panel's own look).
export const applyColorPreset =
  callable<[key: string, scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("apply_color_preset");
export const previewColorPreset =
  callable<[key: string, scope: Scope, appid: string | null, contextAppid: string | null], ColorState>("preview_color_preset");

// ---- Night mode (scheduled warm shift) ------------------------------------
export interface NightState {
  supported: boolean;
  warmth: number;            // 0..100, added-warmth in temperature units
  enabled: boolean;          // master on/off
  schedule_enabled: boolean; // while enabled: true = by time window, false = always
  start: number;             // window start, minute-of-day (0..1439)
  end: number;               // window end, minute-of-day
  active: boolean;           // whether the warm shift is applied right now
}

export interface NightPatch {
  warmth?: number;
  enabled?: boolean;
  schedule_enabled?: boolean;
  start?: number;
  end?: number;
}

export const getNightState = callable<[], NightState>("get_night_state");
export const setNight = callable<[patch: NightPatch], NightState>("set_night");

// ---- HDR output -----------------------------------------------------------
// On/off only: HDR content scans out directly, so its color can't be tuned from here.
export interface HdrState {
  supported: boolean;   // HDR-capable panel + gamescope present
  enabled: boolean;
  // Per-game via the shared color scope: true when this game follows the global HDR.
  follows_global: boolean;
}

export interface HdrPatch {
  enabled?: boolean;
}

export const getHdrState = callable<[], HdrState>("get_hdr_state");
export const setHdr = callable<[patch: HdrPatch, scope: Scope, appid: string | null], HdrState>("set_hdr");

// ---- Mandos (controller manager) ------------------------------------------
export type ControllerTarget = { gamepad: string } | { key: string };

export interface RemapButton {
  // The InputPlumber source capability (e.g. "LeftPaddle1") — used when remapping.
  source: string;
  // The literal silkscreen label printed on the device (e.g. "Y1", "M2"),
  // device-correct from the backend's per-device table. NOT translated.
  label: string;
  // The current override, or null = still at the device default.
  target: ControllerTarget[] | null;
}

export interface ControllerConfig {
  // Which resident daemon owns the gamepad (we cooperate with it, never grab).
  manager: "hhd" | "inputplumber" | "none";
  selective?: boolean;
  apply_failed?: boolean;
  manager_version: string | null;
  supported: boolean;
  // "remap" = per-button editor (InputPlumber); "settings" = mode/paddles (HHD).
  kind: "remap" | "settings" | "none";
  // remap (InputPlumber)
  // Whether we have a known button map for this model. When false,
  // `buttons` is empty and the UI shows an honest "not calibrated" note.
  device_known?: boolean;
  extra_buttons?: boolean;
  builtin_controls?: boolean;
  // A button left at its default is lost by the emulated gamepad (read live).
  unmapped_dropped?: boolean;
  buttons?: RemapButton[];
  gamepad_targets?: string[];
  key_targets?: string[];
  // Per-game scope (InputPlumber): whether the running game follows the global
  // remap, and whether it has its own saved profile — drive the scope tab.
  follows_global?: boolean;
  has_game_profile?: boolean;
  // settings (HHD)
  device_key?: string;
  mode?: string | null;
  mode_options?: string[];
  paddles_as?: string | null;
  paddles_options?: string[];
  // AYANEO 3 removable controller modules. Absent on every other model.
  magic_modules?: MagicModulesState;
}

export type ControllerAction = "eject_left" | "eject_right" | "eject_both";
export type ControllerActionOutcome = "confirmed" | "unverifiable" | "unavailable" | "failed" | "busy";
export type MagicModuleState = "connected" | "disconnected" | "ejecting" | "activating" | "paused" | "unknown";

export interface MagicModulesState {
  supported: boolean;
  source: "hhd";
  left: MagicModuleState;
  right: MagicModuleState;
  power?: boolean | null;
  busy: boolean;
}

export interface ControllerActionResult {
  action: ControllerAction;
  outcome: ControllerActionOutcome;
  accepted: boolean | null;
  reason?: string;
  modules?: MagicModulesState;
  config: ControllerConfig;
}

// ---- Report collector ----------------------------------------------------
// Write-only: the plugin can only SEND a report. On success the backend returns a
// short code the user can quote; on failure it saved the bundle locally.
export interface ReportResult {
  ok: boolean;
  code?: string;
  issue_url?: string | null;
  error?: string;
  saved_path?: string | null;
}

// `context` carries frontend-only diagnostics the backend can't see (e.g. the
// running game's launch-options string + Proton caps for a "launch" report).
export const submitReport =
  callable<[categories: string[], text: string, context: Record<string, unknown>], ReportResult>(
    "submit_report",
  );

export const getControllerConfig = callable<[], ControllerConfig>("get_controller_config");
export const setControllerButton =
  callable<[source: string, targets: ControllerTarget[], scope: Scope, appid: string | null], ControllerConfig>(
    "set_controller_button");
export const setControllerFollowGlobal =
  callable<[follow: boolean, appid: string], ControllerConfig>("set_controller_follow_global");
export const setControllerSetting =
  callable<[field: string, value: string], ControllerConfig>("set_controller_setting");
export const resetController =
  callable<[scope: Scope, appid: string | null], ControllerConfig>("reset_controller");
export const runControllerAction =
  callable<[action: ControllerAction], ControllerActionResult>("run_controller_action");

// ---- Ajustes: per-game profile overview -----------------------------------
// One row per game that has a stored per-game profile in any section (raw own values).
export interface GameProfileRow {
  appid: string;
  /** The tabs where the game applies watts or a frame limit of its own. */
  power?: {
    has_battery: boolean;
    tabs: Array<{ tab: PowerTabId; threshold: number } & Partial<Pick<PowerTabValues, "tdp" | "fps">>>;
  };
  tdp?: {
    unit?: PowerUnit;
    pl1: number;
    gpu_level?: number | null;
    auto: boolean;
    target_fps: number;
    initial_tdp: number;
    min_tdp: number | null;
    max_tdp: number | null;
    follows_global: boolean;
  };
  fan?: { preset: string; follows_global: boolean };
  color?: { saturation: number; calibrated: boolean; hdr: boolean; follows_global: boolean };
  cpu?: {
    smt: boolean;
    boost: boolean;
    cores: number | null;
    frequency?: { manual?: boolean; min_khz?: number | null; max_khz?: number | null };
    follows_global: boolean;
  };
  gpu?: { manual: boolean; min: number | null; max: number | null; follows_global: boolean };
  mandos?: { count: number; follows_global: boolean };
  audio?: { follows_global: boolean };
  hud?: { enabled: boolean; follows_global: boolean };
}
export const listGameProfiles = callable<[], GameProfileRow[]>("list_game_profiles");
export const resetGameProfiles =
  callable<[appid: string], GameProfileRow[]>("reset_game_profiles");

// ---- HUD (in-game MangoHud overlay) ----------------------------------------
import type { HudModel, HudState } from "./mangohud/model";
export type { HudModel, HudState } from "./mangohud/model";

export const getHudState = callable<[], HudState>("get_hud_state");
export const setHudConfig = callable<
  [model: HudModel, scope: Scope, appid: string | null, contextAppid: string | null],
  HudState
>("set_hud_config");
export const resetHud = callable<
  [scope: Scope, appid: string | null, contextAppid: string | null],
  HudState
>("reset_hud");
export const setHudFollowGlobal = callable<
  [follow: boolean, appid: string, contextAppid: string | null],
  HudState
>("set_hud_follow_global");
export const listHudGames = callable<[], string[]>("list_hud_games");
export const reloadHud = callable<[], HudState>("reload_hud");
export const resolveHudConflict =
  callable<[action: "keep_external" | "use_pdc"], HudState>("resolve_hud_conflict");

// ---- Sonido: audio EQ ----------------------------------------------------
export interface AudioPresetDef {
  id: string;
  tuned?: boolean;
}
export interface AudioProfile {
  name: string;
  gains: number[];
  bass: number;
}
export interface AudioState {
  supported: boolean;
  enabled: boolean;
  active: boolean;
  last_apply: {
    ok: boolean;
    reason?: string;
    error?: string;
  } | null;
  route: "speaker" | "headphone";
  appid: string | null;
  follows_global: boolean;
  has_game_profile: boolean;
  preset: string;
  gains: number[];
  bass: number;
  loudness: boolean;
  balance: number;
  test_playing: boolean;
  test_sample: string | null;
  test_samples: string[];
  presets: AudioPresetDef[];
  profiles: AudioProfile[];
  device_name: string;
  guard: boolean;
  safe_limits: { bands: number[]; bass: number };
}
export const getAudioState = callable<[], AudioState>("get_audio_state");
export const setSpeakerGuard = callable<[enabled: boolean], AudioState>("set_speaker_guard");
export const setAudioEnabled = callable<[enabled: boolean], AudioState>("set_audio_enabled");
export const applyAudioPreset =
  callable<[preset: string, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("apply_audio_preset");
export const setAudioBand =
  callable<[index: number, gain: number, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("set_audio_band");
export const setAudioBands =
  callable<[gains: number[], scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("set_audio_bands");
export const setAudioFollowGlobal =
  callable<[follow: boolean, appid: string | null], AudioState>("set_audio_follow_global");
export const resetAudio =
  callable<[scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("reset_audio");
export const setAudioCurve =
  callable<[gains: number[], bass: number, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("set_audio_curve");
export const setAudioLoudness =
  callable<[on: boolean, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("set_audio_loudness");
export const setAudioBalance =
  callable<[value: number, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("set_audio_balance");
export const setAudioTest =
  callable<[playing: boolean, sample: string], AudioState>("set_audio_test");
export const saveAudioProfile = callable<[name: string], AudioState>("save_audio_profile");
export const applyAudioProfile =
  callable<[name: string, scope: Scope, appid: string | null, expectedRoute: AudioState["route"] | null], AudioState>("apply_audio_profile");
export const deleteAudioProfile = callable<[name: string], AudioState>("delete_audio_profile");

export interface RemoteAccessKey {
  fingerprint: string;
  comment: string;
}
export interface RemoteAccessState {
  supported: boolean;
  enabled: boolean;
  running: boolean;
  port: number;
  user: string | null;
  addresses: string[];
  keys: RemoteAccessKey[];
  pairing: {
    port: number;
    expires_in: number;
    pending: { fingerprint: string; comment: string; peer: string } | null;
  } | null;
  error: string | null;
}
export const getDeveloperOptions = callable<[], boolean>("get_developer_options");
export const setDeveloperOptions = callable<[enabled: boolean], boolean>("set_developer_options");
export const getRemoteAccessState = callable<[], RemoteAccessState>("get_remote_access_state");
export const setRemoteAccessEnabled = callable<[enabled: boolean], RemoteAccessState>("set_remote_access_enabled");
export const openRemoteAccessPairing = callable<[], RemoteAccessState>("open_remote_access_pairing");
export const closeRemoteAccessPairing = callable<[], RemoteAccessState>("close_remote_access_pairing");
export const answerRemoteAccessPairing = callable<[accept: boolean], RemoteAccessState>("answer_remote_access_pairing");
export const forgetRemoteAccessKeys = callable<[], RemoteAccessState>("forget_remote_access_keys");

export interface AccessorySceneMeta {
  id: string;
  category: string;
  labelKey: string;
  options: string[];
}
export interface NightSchedule {
  enabled: boolean;
  from: string;
  to: string;
}
export interface AccessoriesState {
  ok?: boolean;
  error?: string;
  supported: boolean;
  enabled: boolean;
  present: boolean;
  detected: boolean;
  probe: "idle_no_scene" | "not_found" | "no_tty" | "busy" | "open_failed" | "not_a_panel" | "connected";
  usb_driver: string | null;
  handshake: string | null;
  port: string | null;
  bus_port: string | null;
  strong_supply: boolean | null;
  busy_by: string | null;
  scene: string | null;
  options: Record<string, unknown>;
  brightness: number;
  pwm: number | null;
  power: boolean;
  night: NightSchedule;
  night_active: boolean;
  game_scene: string | null;
  game_options?: Record<string, unknown>;
  showing: string | null;
  shown_options?: Record<string, unknown>;
  last_layout?: { blocks?: unknown[] } | null;
  refused?: boolean;
  alerts: { achievements: boolean };
  on_suspend: "off" | "pet";
  speedrun_paused?: boolean;
  suspended: boolean;
  catalog: AccessorySceneMeta[];
}
export interface PixelFrames {
  ok?: boolean;
  error?: string;
  palette: number[][];
  frames: string[];
  delays: number[];
  firmwareAnimation: number | null;
  ready?: boolean;
}
export const getAccessoriesState = callable<[], AccessoriesState>("get_accessories_state");
export const setAccessoryScene = callable<[sceneId: string, options: Record<string, unknown>], AccessoriesState>("set_accessory_scene");
export const setAccessoryLanguage = callable<[language: string], AccessoriesState>("set_accessory_language");
export const setAccessoryBrightness = callable<[percent: number], AccessoriesState>("set_accessory_brightness");
export const setAccessoryPower = callable<[on: boolean], AccessoriesState>("set_accessory_power");
export const previewAccessoryScene = callable<[sceneId: string, options: Record<string, unknown>], PixelFrames>("preview_accessory_scene");
export interface ComposedLayout extends PixelFrames {
  blocks: Record<string, unknown>[];
  boxes: { x: number; y: number; w: number; h: number }[];
  mode: "static" | "animated" | "clock" | "live";
}
export const composeAccessoryLayout = callable<[layout: { blocks: unknown[] }, place: number | null], ComposedLayout>("compose_accessory_layout");
export const getAccessoryStickers = callable<[], { palette: Record<string, number[]>; stickers: Record<string, string[][]> }>("get_accessory_stickers");
export const accessoryEvent = callable<[name: string, data: Record<string, unknown>], boolean>("accessory_event");
export interface WeatherCity {
  name: string;
  detail: string;
  lat: number;
  lon: number;
}
export const searchAccessoryCities = callable<[query: string, language: string], { cities: WeatherCity[] }>("search_accessory_cities");
export const locateAccessoryCity = callable<[], { city: WeatherCity | null }>("locate_accessory_city");
export interface DrawingSummary {
  id: string;
  name: string;
  frames: number;
  fps: number;
  thumb: string;
}
export const listAccessoryDrawings = callable<[], { drawings: DrawingSummary[] }>("list_accessory_drawings");
export const saveAccessoryDrawing = callable<[drawing: { id?: string; name: string; frames: string[]; fps: number }], { ok: boolean; id?: string; error?: string }>("save_accessory_drawing");
export const deleteAccessoryDrawing = callable<[id: string], { ok: boolean }>("delete_accessory_drawing");
export const readAccessoryImage = callable<[path: string], { ok: boolean; mime?: string; data?: string; error?: string }>("read_accessory_image");
export const loadAccessoryDrawing = callable<[id: string], { ok: boolean; id?: string; name?: string; frames?: string[]; fps?: number }>("load_accessory_drawing");
export const retryAccessoryProbe = callable<[], { ok: boolean }>("retry_accessory_probe");
export const pauseJsauxApp = callable<[], { ok: boolean }>("pause_jsaux_app");
export const setAccessoryNight = callable<[night: NightSchedule], AccessoriesState>("set_accessory_night");
export const setAccessoryGameScene = callable<[sceneId: string | null, options?: Record<string, unknown>], AccessoriesState>("set_accessory_game_scene");
export interface PetNeeds {
  hunger: number;
  energy: number;
  fun: number;
  love: number;
}
export interface PetState {
  name: string;
  needs: PetNeeds;
  traits: Record<string, number>;
  asleep: boolean;
  favourite: string | null;
  age_days: number;
  achievements: number;
  usual_hours: [number, number] | null;
}
export type PetAction = "feed" | "play" | "pet" | "sleep" | "wake";
export const getAccessoryPet = callable<[], PetState>("get_accessory_pet");
export const accessoryPetAction = callable<[kind: PetAction], { ok: boolean; reaction?: string; pet?: PetState; error?: string }>("accessory_pet_action");
export const renameAccessoryPet = callable<[name: string], PetState>("rename_accessory_pet");
export const setAccessoryOnSuspend = callable<[mode: "off" | "pet"], AccessoriesState>("set_accessory_on_suspend");
export const accessorySuspend = callable<[], AccessoriesState>("accessory_suspend");
export const accessoryResume = callable<[], AccessoriesState>("accessory_resume");
export const setAccessoryAlerts = callable<[prefs: { achievements: boolean }], AccessoriesState>("set_accessory_alerts");
export const getDuoArtwork = callable<[], Record<string, import("./themes/artwork").GameArtwork>>("get_duo_artwork");
export const getThemeGroups = callable<[account: string], unknown[]>("get_theme_groups");
export const setThemeGroups = callable<[account: string, groups: unknown[]], { ok: boolean; error?: string; groups?: unknown[] }>("set_theme_groups");
export const getTabMasterTabs = callable<[account: string], unknown[]>("get_tab_master_tabs");
export const setDuoArtwork = callable<[number, import("./themes/artwork").GameArtwork | null], { ok: boolean; error?: string }>("set_duo_artwork");
export const getThemeArtwork = callable<[store: import("./themes/artwork").ThemeArtworkStore], Record<string, import("./themes/artwork").GameArtwork>>("get_theme_artwork");
export const setThemeArtwork = callable<[store: import("./themes/artwork").ThemeArtworkStore, appId: number, artwork: import("./themes/artwork").GameArtwork | null], { ok: boolean; error?: string }>("set_theme_artwork");

export interface SelectorInventory { appids: number[]; complete: boolean; rejected?: Record<string, number>; unavailable_libraries?: number }
export const getUpscalersSelectorInstalls = callable<[libraries: string[]], SelectorInventory>("get_upscalers_selector_installs");
const readUpscalersOverview = callable<[], UpscalersOverview>("get_upscalers_overview");
let overviewRequest = 0;
let latestOverviewRequest = 0;

export async function getUpscalersOverview(): Promise<UpscalersOverview> {
  const request = ++overviewRequest;
  const overview = await readUpscalersOverview();
  if (request > latestOverviewRequest) {
    latestOverviewRequest = request;
    window.dispatchEvent(new CustomEvent(UPSCALERS_OVERVIEW_EVENT, { detail: overview }));
  }
  return overview;
}

export const recordAutoRepair = callable<[appid: string, result: AutoRepairResult, buildid?: string], boolean>("record_auto_repair");
export interface GameCompat { native: boolean; inputs: string[]; preferred?: string; unavailable?: string }
export const getUpscalersCompat = callable<[appids: string[], libraries?: string[]], Record<string, GameCompat>>("get_upscalers_compat");
export const searchUpscalerGames = callable<[term: string], { id: number; name: string }[]>("search_upscaler_games");
export const setUpscalerIdentity = callable<[appid: string, steamAppid: number | null, name: string | null], GameDetail>("set_upscaler_identity");
export const getUpscalersGame = callable<[appid: string, hint?: import("./upscalers/shortcutHint").ShortcutHint | null], GameDetail>("get_upscalers_game");
export const getUpscalerUserFileCandidates = callable<[dependencyId: string], { folder: string; candidates: import("./upscalers/types").UserFileCandidate[] }>("get_upscaler_user_file_candidates");
export const addUpscalerUserFile = callable<[appid: string, dependencyId: string, path: string], GameDetail>("add_upscaler_user_file");
export const removeUpscalerUserFile = callable<[appid: string, dependencyId: string], GameDetail>("remove_upscaler_user_file");
export const getUpscalerModCandidates = callable<[appid: string], { folder: string; candidates: { path: string; filename: string; size: number; modified?: string; identity?: string }[]; downloading?: { filename: string; size: number } | null }>("get_upscaler_mod_candidates");
export const addUpscalerMod = callable<[appid: string, path: string, password?: string], GameDetail>("add_upscaler_mod");
export const setEclipseMod = callable<[appid: string, path: string | null, expected?: string], GameDetail>("set_upscaler_eclipse_mod");
export const setMhguRecomp = callable<[appid: string, quality: import("./upscalers/types").Quality | null], GameDetail>("set_upscaler_mhgu_recomp");
export const removeUpscalerMod = callable<[appid: string], GameDetail>("remove_upscaler_mod");
export const setUpscalersExe = callable<[appid: string, exe: string | null], GameDetail>("set_upscalers_exe");
export const getMhguHdCandidates = callable<[appid: string], { candidates: { path: string; filename: string; size: number; modified?: string }[] }>("get_upscaler_mhgu_hd_candidates");
export const installMhguHd = callable<[appid: string, path: string], UpscalerJob>("install_upscaler_mhgu_hd");
export const removeMhguHd = callable<[appid: string], GameDetail>("remove_upscaler_mhgu_hd");
export const installUpscaler = callable<[appid: string, choice: UpscalerChoice], UpscalerJob>("install_upscaler");
export const recordUpscalerArgs = callable<[appid: string, args: string[], overrides?: string[], env?: string[]], { added_args: string[] }>("record_upscaler_args");
export const beginScalerTransition = callable<[appid: string, geLiveAppid?: number | null, geNonSteam?: boolean, autoRepairBuildid?: string | null, recoveryToken?: string | null, autoCorrectionTicket?: string | null], { token: string; restore: UpscalerJob["result"] | null; recovery: boolean; previous_mako: MakoProfile | null; helix_removed?: boolean; launch_receipt?: import("./upscalers/launchOwnership").LaunchReceipt | null; ge_transition?: UpscalerJob["ge_transition"] }>("begin_scaler_transition");
export const finishScalerTransition = callable<[appid: string, token: string, rollback: boolean], UpscalerJob["result"] | null>("finish_scaler_transition");
export const uninstallUpscaler = callable<[appid: string], UpscalerJob>("uninstall_upscaler");
const configureRpc = deckyCallable<[appid: string, choice: UpscalerChoice | { fg: "off" }], { options: UpscalerChoice; live?: boolean }>("configure_upscaler");
const configureObserved = observeCommand("configure_upscaler", configureRpc);
export function configureUpscaler(appid: string, choice: UpscalerChoice | { fg: "off" }, consent = analyticsConsent()) {
  return (consent === analyticsConsent() ? configureObserved : configureRpc)(appid, choice);
}
export const refreshUpscalerWiki = callable<[appid?: string], { updated: boolean; fresh: boolean }>("refresh_upscaler_wiki");
export interface UpscalerImageSettings {
  supported: boolean;
  sharpness: { enabled: boolean | null; value: number | null } | null;
  int8: "auto" | "on" | "off" | null;
  managed: boolean;
  reason?: string;
}
export interface UpscalerImagePatch {
  sharpness?: { enabled: boolean; value: number };
  int8?: "auto" | "on" | "off";
}
export const getUpscalerImageSettings = callable<[appid: string], UpscalerImageSettings>("get_upscaler_image_settings");
export const setUpscalerImageSettings = callable<[appid: string, values: UpscalerImagePatch], UpscalerImageSettings>("set_upscaler_image_settings");
export const restoreUpscalerImageSettings = callable<[appid: string], UpscalerImageSettings>("restore_upscaler_image_settings");
export const getUpscalerIni = callable<[appid: string], { sections: IniSection[] }>("get_upscaler_ini");
export const setUpscalerIni = callable<[appid: string, key: string, value: string], { key: string; value: string }>("set_upscaler_ini");
export const getUpscalerLive = callable<[appid: string], {
  result: string;
  resolution?: { render: number[]; output: number[] } | null;
  initial_resolution?: { render: number[]; output: number[] } | null;
  resolution_source?: "initialization_only" | "dispatch" | "unavailable";
  fg?: boolean | null; fg_toggle?: boolean; fg_provider_state?: "prepared" | "loaded";
  fps?: number | null; fallback?: import("./upscalers/types").ScalerFallback | null;
  xefg_requested_multiplier?: number | null; xefg_max_multiplier?: number | null; xefg_selected_multiplier?: number | null;
  provider_family?: "fsr" | "dlss" | "xess" | "dittosr" | null;
  provider_name?: "FSR" | "DLSS" | "XeSS" | "DittoSR" | null;
  provider_version?: string | null; provider_model?: string | null;
  provider_source?: "optiscaler_log" | "dlss_iv_log" | "dbsz_log" | "dittosr_log" | "mhgu_log" | "unavailable";
  provider_confidence?: "log_provider" | "family_only" | "unknown";
}>("get_upscaler_live");
/** The frame generation model an lsfg-vk profile runs; profiles saved before lsfg-vk 2.1 ran LSFG 3.1. */
export type LsfgModel = "lsfg-4.0" | "lsfg-3.1";
export interface LsfgProfile { name: string; multiplier: 2 | 3 | 4 | 5 | 6; flow_scale: number; flow_manual?: boolean; manual_scale?: number | null; performance: boolean; model?: LsfgModel; /** Whether the game may show its HDR; on unless it says otherwise. */ hdr?: boolean }
export interface EngineUpdate { state: "current" | "available" | "updated" | "deferred" | "failed" | "unmanaged"; version: string; available?: string; blocker?: string; code?: string }
export const refreshFrameGenEngine = callable<[engine: "mako" | "mako5" | "lsfg", apply?: boolean], EngineUpdate>("refresh_framegen_engine");
export interface LsfgStatus { arm?: boolean; unavailable?: string | null; version?: string | null; installed: boolean; foreign_backup?: boolean; cleared?: string[]; pending_clear?: string[]; lossless: boolean; dll: string | null; /** lsfg-vk.dll carries LSFG 4.0. */ lsfg4?: boolean; profiles: Record<string, LsfgProfile>; saved_profiles?: Record<string, LsfgProfile>; /** Games whose launch options an earlier Panel wrote, with the variables they need now. */ outdated_launch?: Record<string, Record<string, string>> }
export const restoreForeignLsfg = callable<[], LsfgStatus>("restore_foreign_lsfg");
export const adoptForeignUpscaler = callable<[appid: string], { moved: string[] }>("adopt_foreign_upscaler");
export const removeExternalUpscalerMod = callable<[appid: string, modId: string], { id: string; removed: string[] }>("remove_external_upscaler_mod");
export const restoreExternalUpscalerMod = callable<[appid: string, copy: string], { id: string }>("restore_external_upscaler_mod");
export const restoreForeignUpscaler = callable<[appid: string], { restored: string[] }>("restore_foreign_upscaler");
export const getLsfgStatus = callable<[], LsfgStatus>("get_lsfg_status");
export const installLsfg = callable<[], LsfgStatus>("install_lsfg");
/** `running`: a process already carries this game's profile, so lsfg-vk picks the change up without a restart. */
export const setLsfgGame = callable<[appid: string, config: Partial<LsfgProfile> | null], { env: Record<string, string>; profile: LsfgProfile | null; running?: boolean }>("set_lsfg_game");
export type MakoFgMode = "quality" | "balanced" | "performance" | "extra-performance";
export interface MakoProfile { enabled?: boolean; engine?: 4 | 5; lsfg4?: boolean; fg_mode?: MakoFgMode; flow_scale?: number; scaling_enabled?: boolean; scaling_factor?: number; scaling_sharpness?: number; shaders_enabled?: boolean; shader_effect?: "vibrance" | "clarity" | "sepia" | "monochrome"; hdr?: boolean; name?: string; mode: "fixed" | "adaptive"; multiplier: 2 | 3 | 4 | 5; target_fps: number; max_multiplier: 2 | 3 | 4 | 5; flow: "quality" | "balanced" | "performance" | "fastest" | "manual"; performance: boolean }
export interface MakoStatus { /** Games whose launch options point to something that is no longer there. */ broken?: string[]; profile_games?: Record<string, string>; scaler_transition_pending?: boolean; spatial_ready?: boolean; installed: boolean; ready: boolean; supported: boolean; reason: string | null; dll: boolean; foreign: boolean; display_hdr?: boolean; foreign_hdr?: boolean; foreign_hdr_source?: "wrapper" | "launcher_conf" | null; version: string | null; v5?: { installed: boolean; ready: boolean; shaders_ready?: boolean; reason: string | null; version: string | null; lsfg4?: Lossless4Readiness }; profiles: Record<string, MakoProfile>; lsfg4_games?: string[]; mako4_games?: string[]; /** Scaling-only games an earlier Panel saved with launch options that shut lsfg-vk out. */ lossless_blocked?: string[]; /** Mako 4.6 can still read LSFG 3.1 from the installed Lossless.dll; only when asked for. */ dll_compatible?: boolean | null }
/** Whether the user's Lossless.dll carries LSFG 4.0 for the installed MAKO 5 line; only filled when asked for. */
export interface Lossless4Readiness { ready: boolean; reason: "mako_arch" | "mako_not_installed" | "mako_update" | "mako_dll_missing" | "mako_lsfg4_unavailable" | "mako_unchecked" | null; branch_advice: string | null }
/** `check` inspects Lossless.dll for one line: "lsfg4" (LSFG 4.0 on Mako 5) or "mako4" (Mako 4.6). */
export const getMakoStatus = callable<[appid?: string, check?: "lsfg4" | "mako4"], MakoStatus>("get_mako_status");
export const installMako = callable<[line?: 4 | 5], MakoStatus>("install_mako");
interface MakoLaunch { env: Record<string, string>; wrappers: string[] }
export const setMakoGame = callable<[appid: string, config: Partial<MakoProfile> | null], MakoLaunch & {
  profile: MakoProfile | null;
  previous_launch?: MakoLaunch;
}>("set_mako_game");
export const getMakoRuntime = callable<[appid: string], { observed: boolean; active?: boolean | null; scaling_active?: boolean; spatial_resolution?: { render: [number, number]; output: [number, number] } | null; spatial_methods?: { requested_method?: string; active_method?: string }; scaling_inactive_reason?: "gamescope-presentation-target-no-headroom" | null; role?: string; requested?: Record<string, number | boolean | string>; applied?: Record<string, number | boolean | string>; pending?: Partial<Record<"frame_generation_private" | "spatial_private" | "swapchain_recreation" | "process_restart", boolean>>; error?: string | null; version?: string | null; engine?: 4 | 5; lsfg4_fallback?: boolean; launched?: { engine: 4 | 5; fg_mode: MakoFgMode | null; hdr?: boolean; lsfg4?: boolean } | null }>("get_mako_runtime");
export const getUpscalerLaunchReceipt = callable<[appid: string, owner: string], import("./upscalers/launchOwnership").LaunchReceipt | null>("get_upscaler_launch_receipt");
export const setUpscalerLaunchReceipt = callable<[appid: string, owner: string, receipt: import("./upscalers/launchOwnership").LaunchReceipt], boolean>("set_upscaler_launch_receipt");
export type UpscalerKey = "menu" | "fg" | "fps" | "fps_style";
export const pressUpscalerKey = callable<[appid: string, action: UpscalerKey], { pressed: string }>("press_upscaler_key");
export const captureUpscalerFrame = callable<[appid: string], import("./upscalers/CompareView").Shot>("capture_upscaler_frame");
export const verifyUpscaler = callable<[appid: string], VerifyResult>("verify_upscaler");
export const getUpscalersJob = callable<[jobId?: string], UpscalerJob | null>("get_upscalers_job");
export const cancelUpscalersJob = callable<[], UpscalerJob | null>("cancel_upscalers_job");
// A theme's menus over the running game freeze it meanwhile (py_modules/game_freeze.py).
export const pauseThemeGame = callable<[appid: string, ms: number], boolean>("pause_theme_game");
export const holdThemeGames = callable<[appids: string[], ms: number], unknown>("hold_theme_games");
export const resumeThemeGame = callable<[], void>("resume_theme_game");
export const getThemeHltb = callable<[appid: string, name: string], unknown>("get_theme_hltb");
export const getThemeProtonDb = callable<[appid: string], unknown>("get_theme_protondb");
