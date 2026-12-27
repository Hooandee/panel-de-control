import { addEventListener, removeEventListener } from "@decky/api";
import { adoptSteamTdp, getSteamTdpSync, restoreTdpAfterSteamSync } from "../api";
import { readRunningGame } from "../tdp/runningGame";
import { asPanelWrite, panelIsWriting, runSteamPerformanceTransaction, type PowerSettingsStore } from "./performanceOwnership";
import { createPerformanceSettingsDeps } from "./performanceSettingsRuntime";
import { recordSteamPerformanceDiagnostic } from "./performanceDiagnostics";

const VALUE = "steamos_tdp_limit";
const ENABLED = "steamos_tdp_limit_enabled";
/** Field numbers of those two settings in the message Steam's interface sends for each edit. */
const FIELDS = new Set([22001, 22002]);
const CHOICE_EVENT = "pdc_tdp_choice";
/** Steam sends one edit per step of the slider. */
const EDIT_SETTLE_MS = 600;
/** Steam loads a game's own settings in several notifications. */
const STEAM_SETTLE_MS = 1500;
const CHOICE_SETTLE_MS = 50;
/** SteamOS flattens the rails a moment after its setting changes. */
const RAILS_SETTLE_MS = 400;
const CAPABILITY_RETRY_MS = 5000;
const EDIT_RETRY_MS = 500;
const MAX_PUSHES = 3;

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
  let edit: { appid: string | null } | null = null;
  let choice = true;
  let seen = "";
  let pushes = { target: -1, count: 0 };
  let known: Limits | null = null;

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

  async function settle(): Promise<void> {
    if (!alive) return;
    // Steam drops these from memory while none of its pages shows them.
    known = deps.steamOs() as Limits | null ?? known;
    const limits = known;
    if (!limits) { schedule(edit ? EDIT_RETRY_MS : CAPABILITY_RETRY_MS); return; }
    const { tdp_limit_min: min, tdp_limit_max: max } = limits;
    const store = (window as unknown as { settingsStore?: PowerSettingsStore }).settingsStore;
    if (typeof store?.GetClientSetting !== "function") return;
    const [enabled, setEnabled] = store.GetClientSetting(ENABLED);
    const [value, setValue] = store.GetClientSetting(VALUE);
    if (limits.is_tdp_limit_available !== true || typeof min !== "number" || typeof max !== "number"
      || typeof enabled !== "boolean" || typeof value !== "number") return;

    const edited = edit;
    const now = `${enabled}:${value}`;
    if (!edited && !choice && now === seen) return;
    edit = null;
    choice = false;
    seen = now;
    if (edited) {
      const result = await adoptSteamTdp(enabled ? value : null, edited.appid);
      recordSteamPerformanceDiagnostic("control", { status: result.ok ? "tdp_adopted_from_steam" : "tdp_edit_ignored" });
    }

    const panel = await getSteamTdpSync();
    if (!alive || edit || !panel.active || panel.watts === null || panel.max === null || panel.appid !== runningAppid()) return;
    const target = Math.min(max, Math.max(min, panel.watts));
    const matches = enabled ? value === target : target >= Math.min(max, panel.max);
    if (matches) { pushes = { target, count: 0 }; return; }
    if (pushes.target !== target) pushes = { target, count: 0 };
    if (pushes.count >= MAX_PUSHES) return;
    pushes.count += 1;
    if (!enabled) {
      // While the limit is off Steam answers a new value with the machine's maximum: switch it on and let that land.
      await asPanelWrite(() => setEnabled(true));
      await pause(RAILS_SETTLE_MS);
      if (!alive || edit) return;
    }
    if (value !== target) await asPanelWrite(() => setValue(target));
    recordSteamPerformanceDiagnostic("control", { status: "tdp_shown_in_steam" });
    await pause(RAILS_SETTLE_MS);
    if (alive) await restoreTdpAfterSteamSync();
  }

  const settings = (globalThis as { SteamClient?: { Settings?: SettingsClient } }).SteamClient?.Settings;
  const original = settings?.SetSetting;
  const patched = typeof original !== "function" ? null : function (this: unknown, payload: unknown, ...rest: unknown[]) {
    const field = panelIsWriting() ? null : editedSetting(payload);
    if (alive && field !== null && FIELDS.has(field)) {
      edit = { appid: runningAppid() };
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
    // Another plugin may have wrapped it since: leave its wrapper, ours only passes through.
    if (settings && patched && settings.SetSetting === patched) settings.SetSetting = original;
  };
}
