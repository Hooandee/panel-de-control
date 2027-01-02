import { getMakoStatus, setMakoGame, type MakoProfile } from "../api";
import { readAppDetails } from "../launch/steamApi";
import { applyManagedLaunch } from "./managedLaunch";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import type { LaunchOverlay } from "./launchOwnership";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";

const writing = new Set<string>();
const token = (value: string) => /^[A-Za-z0-9_./:-]+$/.test(value) ? value : "'" + value.replace(/'/g, "'\\''") + "'";

const launchOverlay = ({ env, wrappers, profile }: Awaited<ReturnType<typeof setMakoGame>>): LaunchOverlay => ({
  env: Object.fromEntries(Object.entries(env).map(([name, value]) => [name, token(value)])),
  wrappers: wrappers.map(token), generates: profile?.enabled !== false,
});

export const makoActive = (profile: MakoProfile | null | undefined) => !!profile && (profile.enabled !== false || !!profile.scaling_enabled);

/** `"stored"` saves the game's profile again as it is by then, so one turned off meanwhile stays off. */
export async function saveMakoProfile(appid: string, liveAppid: number, wanted: Partial<MakoProfile> | null | "stored", isNonSteam = false,
  { restoreMissing = false, consent = analyticsConsent(), restoring = false, refresh = false, unfinished = false, cancelled }:
  { restoreMissing?: boolean; consent?: Consent; restoring?: boolean; refresh?: boolean; unfinished?: boolean; cancelled?: () => boolean } = {}) {
  if (writing.has(appid)) throw new Error("mako_busy");
  writing.add(appid);
  let stage = "status";
  try {
    const status = await (refresh ? withUpscalerRpcDeadline(getMakoStatus(appid)) : getMakoStatus(appid));
    const previous = status?.profiles[appid] ?? null;
    const config = wanted === "stored" ? previous : wanted;
    if (wanted === "stored" && (!previous || (refresh && !unfinished && !status.broken?.includes(appid)))) return null;
    if (cancelled?.()) throw new Error("launch_failed");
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
      const applied = await applyManagedLaunch(appid, liveAppid, "mako", launchOverlay(result), {
        consent, restoring, refresh, ...(refresh ? { boundedRpc: true, cancelled } : {}),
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
    recordUiEvent("upscalers", "mako_save", { appid: liveAppid, nonSteam: isNonSteam, engine: wanted === "stored" ? undefined : wanted?.engine, stage, code }, false);
    throw error;
  } finally {
    writing.delete(appid);
    window.dispatchEvent(new Event("pdc-mako-changed"));
  }
}
