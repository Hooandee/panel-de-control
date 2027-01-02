import { toaster } from "@decky/api";
import { getGamePowerOwner, updateGameSteamSetting } from "../api";
import { translate } from "../i18n";
import { readRunningGame } from "../tdp/runningGame";
import { createPerformanceSettingsDeps } from "./performanceSettingsRuntime";
import { acceptsValue, keepsSetting, readPerformanceSettings, writePerformanceSetting } from "./performanceSettings";
import { readSteamPerformanceProfile, resolveSteamPerformanceStore } from "./performanceRuntime";
import { recordSteamPerformanceDiagnostic } from "./performanceDiagnostics";

let transaction: Promise<unknown> = Promise.resolve();
export function runSteamPerformanceTransaction<T>(operation: () => Promise<T>): Promise<T> {
  const next = transaction.then(operation, operation);
  transaction = next.catch(() => undefined);
  return next;
}

let panelWrites = 0;
/** Marks what `write` sends to Steam's settings as Panel's, so it is not read as the user moving Steam's slider. */
export function asPanelWrite<T>(write: () => T): T {
  panelWrites += 1;
  try { return write(); } finally { panelWrites -= 1; }
}
export function panelIsWriting(): boolean { return panelWrites > 0; }

export interface PowerSettingsStore {
  GetClientSetting: (name: string) => [unknown, (value: number | boolean) => unknown];
}

async function reapplyPowerSettings(stableAppid: string | null, liveAppid: number | null, alive: () => boolean): Promise<boolean> {
  const sameContext = () => {
    const current = readRunningGame();
    return alive() && (current?.appid ?? null) === stableAppid && (current?.liveAppid ?? null) === liveAppid;
  };
  if (!sameContext()) return false;
  const state = await getGamePowerOwner();
  if (!sameContext() || state.context_appid !== stableAppid || state.owner !== "steam"
    || state.supported !== true) return false;
  const capabilities = createPerformanceSettingsDeps().steamOs() as Record<string, unknown> | null;
  const store = (globalThis as unknown as { window?: { settingsStore?: PowerSettingsStore } }).window?.settingsStore;
  if (!capabilities || typeof store?.GetClientSetting !== "function") return false;
  let requested = false;
  for (const [capability, valueKey, enabledKey] of [
    ["is_tdp_limit_available", "steamos_tdp_limit", "steamos_tdp_limit_enabled"],
    ["is_manual_gpu_clock_available", "steamos_manual_gpu_clock_hz", "steamos_manual_gpu_clock_enabled"],
  ]) {
    if (!sameContext()) return requested;
    if (capabilities[capability] !== true) continue;
    const [enabled, setEnabled] = store.GetClientSetting(enabledKey);
    const [value, setValue] = store.GetClientSetting(valueKey);
    if (typeof enabled !== "boolean" || typeof setEnabled !== "function") continue;
    const validValue = typeof value === "number" && Number.isFinite(value) && Number.isInteger(value) && value > 0;
    if (enabled && (!validValue || typeof setValue !== "function")) continue;
    if (validValue && typeof setValue === "function") {
      if (!sameContext()) return requested;
      await asPanelWrite(() => setValue(value));
      requested = true;
    }
    if (!sameContext()) return requested;
    await asPanelWrite(() => setEnabled(enabled));
    requested = true;
  }
  if (requested) recordSteamPerformanceDiagnostic("control", { status: "steam_power_reapply_requested" });
  return requested;
}

export async function reapplyResetPowerSettings(stableAppid: string | null, liveAppid: number | null, isCurrent: () => boolean): Promise<boolean> {
  const sameContext = () => {
    const current = readRunningGame();
    return isCurrent() && (current?.appid ?? null) === stableAppid && (current?.liveAppid ?? null) === liveAppid;
  };
  if (!sameContext()) return false;
  const state = await getGamePowerOwner();
  if (!sameContext() || state.context_appid !== stableAppid || !state.reset_pending || state.supported !== true) return false;
  const capabilities = createPerformanceSettingsDeps().steamOs() as Record<string, unknown> | null;
  const store = (globalThis as unknown as { window?: { settingsStore?: PowerSettingsStore } }).window?.settingsStore;
  if (!capabilities || typeof store?.GetClientSetting !== "function") return false;
  const setters: Array<(value: boolean) => unknown> = [];
  for (const [capability, key] of [
    ["is_tdp_limit_available", "steamos_tdp_limit_enabled"],
    ["is_manual_gpu_clock_available", "steamos_manual_gpu_clock_enabled"],
  ]) {
    if (typeof capabilities[capability] !== "boolean") return false;
    if (capabilities[capability] === false) continue;
    const [enabled, setEnabled] = store.GetClientSetting(key);
    if (typeof enabled !== "boolean" || typeof setEnabled !== "function") return false;
    setters.push(setEnabled);
  }
  if (!setters.length) return false;
  for (const setEnabled of setters) {
    if (!sameContext()) return false;
    await asPanelWrite(() => setEnabled(false));
  }
  if (!sameContext()) return false;
  recordSteamPerformanceDiagnostic("control", { status: "steam_power_reset_requested" });
  return true;
}

export async function reapplySteamPowerSettings(stableAppid: string, liveAppid: number): Promise<boolean> {
  try { return await reapplyPowerSettings(stableAppid, liveAppid, () => true); }
  catch { recordSteamPerformanceDiagnostic("control", { status: "steam_power_reapply_failed" }); return false; }
}

const RESTORE_ATTEMPTS = 5;
const RESTORE_PAUSE_MS = 60_000;

interface ControlTrack {
  saved: number | boolean;
  /** Read in Steam with the saved value. Only then is a later difference somebody's choice. */
  confirmed: boolean;
  /** Writes to Steam, or saves of `chosen`, that have not landed. */
  attempts: number;
  /** When the last of them went out: after a pause there is another round. */
  tried?: number;
  chosen?: number | boolean;
  /** The player already knows `chosen` could not be saved. */
  warned?: boolean;
}

const tracks = new Map<string, ControlTrack>();
/** What was read before no longer proves that Steam has the saved values: they have to be read again. */
export function forgetSteamReadings(): void { tracks.clear(); }

/**
 * Each saved value is restored when the game, its owner, its Steam profile, the screen or that saved value changes, and
 * when its control comes back. Display controls are left alone outside the built-in screen.
 * Once it has been read back from Steam, a later difference is a choice made in Steam's own menu and replaces it.
 * Without that proof nothing is saved.
 */
export function startSteamPerformanceOwnership(): () => void {
  let alive = true;
  let pending = false;
  let enteredOwner: string | null = null;
  let trackedOwner: string | null = null;
  const restoreAgain = () => { trackedOwner = null; forgetSteamReadings(); };
  restoreAgain();
  const deps = createPerformanceSettingsDeps();
  const reconcile = () => {
    if (!alive || pending) return;
    pending = true;
    void runSteamPerformanceTransaction(async () => {
      const game = readRunningGame();
      if (!alive || !game) { enteredOwner = null; restoreAgain(); return; }
      const sameContext = () => {
        const current = readRunningGame();
        return alive && current?.appid === game.appid && current.liveAppid === game.liveAppid;
      };
      const state = await getGamePowerOwner().catch((error) => { restoreAgain(); throw error; });
      if (!sameContext() || state.context_appid !== game.appid || state.reset_pending) { restoreAgain(); return; }
      const ownerKey = `${game.appid}:${game.liveAppid}:${state.owner}`;
      if (state.owner === "steam") {
        restoreAgain();
        if (enteredOwner !== ownerKey && await reapplyPowerSettings(game.appid, game.liveAppid, () => alive)) enteredOwner = ownerKey;
        return;
      }
      enteredOwner = ownerKey;
      if (state.explicit_owner !== "pdc"
        || state.supported !== true) { restoreAgain(); return; }
      const profile = readSteamPerformanceProfile(game.liveAppid);
      if (profile !== "game") restoreAgain();
      if (profile === "unknown") return;
      if (profile === "global") {
        const store = resolveSteamPerformanceStore();
        if (typeof store?.SetGameSpecificProfileEnabled !== "function") return;
        store.SetGameSpecificProfileEnabled(true);
        recordSteamPerformanceDiagnostic("control", { status: "profile_reapply_requested" });
        return;
      }
      if (trackedOwner !== ownerKey) { tracks.clear(); trackedOwner = ownerKey; }
      const controls = readPerformanceSettings(deps).filter(({ id }) => keepsSetting(deps, id));
      for (const id of tracks.keys()) if (!controls.some((control) => control.id === id)) tracks.delete(id);
      let revision = state.revision;
      for (const control of controls) {
        if (!sameContext()) return;
        // Another screen may have been plugged in during the previous write.
        if (!keepsSetting(deps, control.id)) { tracks.delete(control.id); continue; }
        const saved = state.steam_settings?.[control.id];
        if (control.kind === "action" || saved === undefined) continue;
        let track = tracks.get(control.id);
        if (!track || track.saved !== saved) {
          track = { saved, confirmed: false, attempts: 0 };
          tracks.set(control.id, track);
        }
        if (control.value === saved) {
          Object.assign(track, { confirmed: true, attempts: 0, chosen: undefined });
          continue;
        }
        // Steam had to move a value the control no longer offers.
        if (track.confirmed && !acceptsValue(control, saved)) { tracks.delete(control.id); continue; }
        if (track.confirmed && track.chosen !== control.value) { Object.assign(track, { chosen: control.value, attempts: 0, warned: false }); continue; }
        if (track.attempts >= RESTORE_ATTEMPTS) {
          if (Date.now() - track.tried! < RESTORE_PAUSE_MS) continue;
          track.attempts = 0;
        }
        track.tried = Date.now();
        if (!track.confirmed) {
          const result = await writePerformanceSetting(deps, { scope: "game", runningGameId: game.liveAppid }, control.id, saved);
          if (result.status === "request_sent" || result.status === "failed") track.attempts += 1;
          recordSteamPerformanceDiagnostic("control", { status: `reconcile_${result.status}`, control_id: control.id });
          continue;
        }
        track.attempts += 1;
        const result = await updateGameSteamSetting(game.appid, revision, control.id, control.value);
        recordSteamPerformanceDiagnostic("control", { status: result.ok ? "steam_choice_saved" : "steam_choice_rejected", control_id: control.id });
        if (!result.ok) {
          // Something else was saved first: with its revision this one goes in.
          if (result.detail === "stale_revision") { track.attempts -= 1; revision = result.revision; }
          else if (result.detail === "steam_setting_save_failed" && track.attempts >= RESTORE_ATTEMPTS && !track.warned) {
            track.warned = true;
            toaster.toast({ title: translate("steam.performance.title"), body: translate("steam.performance.writeFailed") });
          }
          continue;
        }
        revision = result.revision;
        tracks.set(control.id, { saved: control.value, confirmed: true, attempts: 0 });
      }
    }).catch(() => {
      if (alive) recordSteamPerformanceDiagnostic("control", { status: "ownership_unavailable" });
    }).finally(() => { pending = false; });
  };
  const timer = setInterval(reconcile, 2000);
  reconcile();
  return () => { alive = false; clearInterval(timer); };
}
