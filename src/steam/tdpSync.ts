import { addEventListener, removeEventListener } from "@decky/api";
import { adoptSteamTdp, getSteamTdpSync, prepareSteamTdpRelease, restoreTdpAfterSteamSync } from "../api";
import { readRunningGame } from "../tdp/runningGame";
import { notifySteamTdpAdopted } from "../tdp/steamTdpAdoption";
import { asPanelWrite, panelIsWriting, runSteamPerformanceTransaction, type PowerSettingsStore } from "./performanceOwnership";
import { createPerformanceSettingsDeps, subscribeSteamOsState } from "./performanceSettingsRuntime";
import { recordSteamPerformanceDiagnostic } from "./performanceDiagnostics";

const CHOICE_EVENT = "pdc_tdp_choice";
const VALUE = "steamos_tdp_limit";
const ENABLED = "steamos_tdp_limit_enabled";
/** Field numbers of those two settings in the message Steam's interface sends for each edit. */
const FIELDS = new Set([22001, 22002]);
const EDIT_SETTLE_MS = 600;
/** Steam loads a game's own settings in several notifications. */
const STEAM_SETTLE_MS = 1500;
const CHOICE_SETTLE_MS = 50;
/** SteamOS flattens the rails a moment after its setting changes. */
const RAILS_SETTLE_MS = 400;
/** Doubles up to the last: some systems never answer. */
const CAPABILITY_RETRY_MS = 5000;
const CAPABILITY_RETRY_MAX_MS = 60000;
const EDIT_RETRY_MS = 500;
const MAX_EDIT_RETRIES = 5;
const MAX_PUSHES = 3;

/** Steam's slider as it was before Panel moved it, and as Panel left it. Kept across restarts of Steam. */
const LOAN = "pdc-steam-tdp-loan";

interface Slider { enabled: boolean; value: number }
interface SettingsClient { SetSetting?: (payload: unknown, ...rest: unknown[]) => unknown }
interface Limits { is_tdp_limit_available?: boolean; tdp_limit_min?: number; tdp_limit_max?: number }

/** The setting a one-field edit changes, or null when the message is anything else. */
export function editedSetting(payload: unknown): number | null {
  if (typeof payload !== "string" || payload.length > 64) return null;
  try {
    const bytes = atob(payload);
    let tag = 0;
    for (let i = 0; i < Math.min(bytes.length, 4); i += 1) {
      const byte = bytes.charCodeAt(i);
      tag |= (byte & 127) << (7 * i);
      if (!(byte & 128)) return (tag & 7) === 0 ? tag >> 3 : null;
    }
  } catch { /* Not a settings edit. */ }
  return null;
}

function readLoan(): { before: Slider; shown: Slider } | null {
  try {
    const loan = JSON.parse(localStorage.getItem(LOAN) ?? "null");
    return typeof loan?.before?.value === "number" && typeof loan?.shown?.value === "number" ? loan : null;
  } catch { return null; }
}

function saveLoan(before: Slider, shown: Slider): void {
  localStorage.setItem(LOAN, JSON.stringify({ before: readLoan()?.before ?? before, shown }));
}

/** What to put back, unless someone moved the slider after Panel. */
function takeLoan(now: Slider): Slider | null {
  const loan = readLoan();
  localStorage.removeItem(LOAN);
  return loan && loan.shown.enabled === now.enabled && loan.shown.value === now.value ? loan.before : null;
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function runningAppid(): string | null {
  return readRunningGame()?.appid ?? null;
}

/**
 * One TDP value for Panel and Steam's own slider. An edit made in Steam's interface becomes Panel's setpoint; anything
 * else that moves the slider (a game's stored settings, Panel choosing another value) brings it back to Panel's.
 */
export function startSteamTdpSync(): () => void {
  const deps = createPerformanceSettingsDeps();
  let alive = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let dueAt = Infinity;
  let edit: { appid: string | null; retries: number } | null = null;
  let choice = true;
  let managed = false;
  let seen: Slider | null = null;
  let pushes = { target: -1, count: 0 };
  let capabilityRetry = CAPABILITY_RETRY_MS;
  let limitsKnown = false;
  let unwatchLimits: (() => void) | null = null;

  const schedule = (delay: number, restart = false) => {
    if (!alive || (!restart && dueAt <= Date.now() + delay)) return;
    clearTimeout(timer);
    dueAt = Date.now() + delay;
    timer = setTimeout(() => {
      dueAt = Infinity;
      void runSteamPerformanceTransaction(settle).catch(() => {
        if (alive) recordSteamPerformanceDiagnostic("control", { status: "tdp_sync_failed" });
      });
    }, delay);
  };

  const readSlider = () => {
    const store = (window as unknown as { settingsStore?: PowerSettingsStore }).settingsStore;
    if (typeof store?.GetClientSetting !== "function") return null;
    const [enabled, setEnabled] = store.GetClientSetting(ENABLED);
    const [value, setValue] = store.GetClientSetting(VALUE);
    return typeof enabled === "boolean" && typeof value === "number" ? { enabled, value, setEnabled, setValue } : null;
  };

  async function settle(): Promise<void> {
    if (!alive) return;
    const limits = deps.steamOs() as Limits | null;
    unwatchLimits ??= subscribeSteamOsState(() => { if (!limitsKnown) schedule(STEAM_SETTLE_MS); });
    limitsKnown = !!limits;
    if (!limits) {
      schedule(edit ? EDIT_RETRY_MS : capabilityRetry);
      capabilityRetry = Math.min(CAPABILITY_RETRY_MAX_MS, capabilityRetry * 2);
      return;
    }
    const { tdp_limit_min: min, tdp_limit_max: max } = limits;
    const slider = readSlider();
    if (!slider || limits.is_tdp_limit_available !== true || typeof min !== "number" || typeof max !== "number") return;
    const { enabled, value, setEnabled, setValue } = slider;

    const edited = edit;
    const previous = seen;
    if (!edited && !choice && enabled === previous?.enabled && value === previous.value) return;
    edit = null;
    choice = false;
    seen = { enabled, value };
    if (edited) {
      const result: Awaited<ReturnType<typeof adoptSteamTdp>> = await adoptSteamTdp(enabled ? value : null, edited.appid)
        .catch(() => ({ ok: false, detail: "unreachable" }));
      // The backend may not know yet about the game that just opened.
      if (!result.ok && (result.detail === "unreachable" || (result.detail === "stale-context" && edited.appid === runningAppid()))
        && edited.retries < MAX_EDIT_RETRIES) {
        edit ??= { ...edited, retries: edited.retries + 1 };
        seen = previous;
        schedule(EDIT_RETRY_MS);
        return;
      }
      recordSteamPerformanceDiagnostic("control", { status: result.ok ? "tdp_adopted_from_steam" : "tdp_edit_ignored" });
      if (result.ok) notifySteamTdpAdopted();
      // Chosen for one game, it must not outlive Panel's control as the whole machine's limit.
      if (result.ok && result.scope === "game") saveLoan(previous ?? seen, seen);
      else localStorage.removeItem(LOAN);
    }

    const panel = await getSteamTdpSync();
    if (alive && !edit && panel.release) {
      // Panel has just put the machine's power back: Steam writes its limit again so the chip matches its slider.
      const before = takeLoan(seen) ?? (managed && enabled ? seen : null);
      managed = false;
      if (!before) return;
      await prepareSteamTdpRelease();
      await asPanelWrite(() => setValue(before.value));
      await asPanelWrite(() => setEnabled(before.enabled));
      seen = before;
      recordSteamPerformanceDiagnostic("control", { status: "tdp_returned_to_steam" });
      await pause(RAILS_SETTLE_MS);
      await restoreTdpAfterSteamSync();
      return;
    }
    if (!alive || edit || !panel.active || panel.watts === null || panel.max === null || panel.appid !== runningAppid()) return;
    managed = true;
    const target = Math.min(max, Math.max(min, panel.watts));
    const matches = enabled ? value === target : target >= Math.min(max, panel.max);
    if (matches) { pushes = { target, count: 0 }; return; }
    if (pushes.target !== target) pushes = { target, count: 0 };
    if (pushes.count >= MAX_PUSHES) return;
    pushes.count += 1;
    saveLoan(seen, { enabled: true, value: target });
    if (!enabled) {
      // While the limit is off Steam answers a new value with the machine's maximum: switch it on and let that land.
      await asPanelWrite(() => setEnabled(true));
      await pause(RAILS_SETTLE_MS);
      // Steam keeps a value per game: this one belongs to the game it was read for.
      if (!alive || edit || panel.appid !== runningAppid()) return;
    }
    if (value !== target) await asPanelWrite(() => setValue(target));
    seen = { enabled: true, value: target };
    recordSteamPerformanceDiagnostic("control", { status: "tdp_shown_in_steam" });
    await pause(RAILS_SETTLE_MS);
    if (alive) await restoreTdpAfterSteamSync();
  }

  const settings = (globalThis as { SteamClient?: { Settings?: SettingsClient } }).SteamClient?.Settings;
  const original = settings?.SetSetting;
  const patched = typeof original !== "function" ? null : function (this: unknown, payload: unknown, ...rest: unknown[]) {
    const field = panelIsWriting() ? null : editedSetting(payload);
    if (alive && field !== null && FIELDS.has(field)) {
      edit = { appid: runningAppid(), retries: 0 };
      schedule(EDIT_SETTLE_MS, true);
    }
    return original.call(this, payload, ...rest);
  };
  if (settings && patched) settings.SetSetting = patched;

  const onChoice = () => { choice = true; schedule(CHOICE_SETTLE_MS); };
  addEventListener(CHOICE_EVENT, onChoice);
  let subscription: { unregister?: () => void } | undefined;
  try {
    const system = SteamClient.System as unknown as { RegisterForSettingsChanges(cb: () => void): typeof subscription };
    subscription = system.RegisterForSettingsChanges(() => schedule(STEAM_SETTLE_MS));
  } catch { /* Older clients: Panel's own choices still reach the slider. */ }
  schedule(STEAM_SETTLE_MS);

  return () => {
    alive = false;
    clearTimeout(timer);
    removeEventListener(CHOICE_EVENT, onChoice);
    subscription?.unregister?.();
    unwatchLimits?.();
    const slider = readSlider();
    const before = slider && takeLoan(slider);
    if (before) void asPanelWrite(() => { slider.setValue(before.value); slider.setEnabled(before.enabled); });
    // Another plugin may have wrapped it since: leave its wrapper, ours only passes through.
    if (settings && patched && settings.SetSetting === patched) settings.SetSetting = original;
  };
}
