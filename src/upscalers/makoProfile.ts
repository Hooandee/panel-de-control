import { getMakoStatus, setMakoGame, type MakoProfile } from "../api";
import { readAppDetails } from "../launch/steamApi";
import { applyManagedLaunch } from "./managedLaunch";
import type { LaunchOverlay } from "./launchOwnership";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";

const writing = new Set<string>();
const token = (value: string) => /^[A-Za-z0-9_./:-]+$/.test(value) ? value : "'" + value.replace(/'/g, "'\\''") + "'";

/** Mako's launch options, while it generates or only scales. */
export const makoLaunch = (overlay: LaunchOverlay, generates = true): LaunchOverlay => ({ ...overlay, generates });

function launchOverlay({ env, wrappers }: { env: Record<string, string>; wrappers: string[] }): LaunchOverlay {
  return {
    env: Object.fromEntries(Object.entries(env).map(([name, value]) => [name, token(value)])),
    wrappers: wrappers.map(token),
  };
}

export async function saveMakoProfile(appid: string, liveAppid: number, config: Partial<MakoProfile> | null, isNonSteam = false,
  { restoreMissing = false, consent = analyticsConsent(), restoring = false, refresh = false, repair = false }:
  { restoreMissing?: boolean; consent?: Consent; restoring?: boolean; refresh?: boolean; repair?: boolean } = {}) {
  if (writing.has(appid)) throw new Error("mako_busy");
  writing.add(appid);
  let stage = "status";
  try {
    const status = await getMakoStatus(appid);
    const previous = status?.profiles[appid] ?? null;
    if (refresh) {
      // An earlier game took a moment: this one may have been changed or turned off meanwhile.
      if (!previous || !status?.broken?.includes(appid)) return previous;
      config = previous;
    }
    if (repair) {
      // As it is now: another part of the page may have turned it off while this was being checked.
      if (!previous || (previous.enabled === false && !previous.scaling_enabled)) return null;
      config = previous;
    }
    if (config && !previous) {
      stage = isNonSteam ? "shortcut" : "steam";
      if (!await readAppDetails(liveAppid)) throw new Error("launch_failed");
    }
    const patch = config?.scaling_enabled && !previous ? { enabled: false, ...config } : config;
    stage = "profile";
    const result = await setMakoGame(appid, patch);
    stage = "launch";
    let pending = false;
    try {
      const applied = await applyManagedLaunch(appid, liveAppid, "mako", makoLaunch(launchOverlay(result), result.profile?.enabled !== false), {
        consent, restoring, refresh,
        isNonSteam, requireComplete: result.profile !== null, restoreMissing: restoreMissing && config !== null && result.profile !== null,
      });
      pending = !!applied.pending;
      if (!applied.ok) throw new Error("launch_failed");
    } catch (error) {
      if (!pending || config === null || result.profile === null || (config.enabled === false && !previous?.scaling_enabled)) {
        stage = "rollback";
        await setMakoGame(appid, previous);
        stage = "launch";
      }
      throw error;
    }
    return result.profile;
  } catch (error) {
    const reason = upscalerErrorCode(error);
    const code = ["launch_failed", "mako_conflict", "mako_options",
      "mako_missing", "mako_dll_missing", "mako_dll_incompatible", "engine_network"].includes(reason) ? reason : "unknown";
    recordUiEvent("upscalers", "mako_save", { appid: liveAppid, nonSteam: isNonSteam, engine: config?.engine, stage, code }, false);
    throw error;
  } finally {
    writing.delete(appid);
    window.dispatchEvent(new Event("pdc-mako-changed"));
  }
}
