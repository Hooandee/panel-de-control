import { getMakoStatus, getUpscalerLaunchReceipt, setMakoGame, setUpscalerLaunchReceipt, type MakoProfile } from "../api";
import { getEnv, parse } from "../launch/compose";
import type { LaunchReceipt } from "./launchOwnership";
import { readAppDetails } from "../launch/steamApi";
import { adoptedMakoReceipt, hasMakoLeftover, isMakoWrapper, withoutOrphanMakoEnv } from "./makoLeftover";
import { applyManagedLaunch } from "./managedLaunch";
import { planLaunchOverlay, type LaunchOverlay } from "./launchOwnership";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";

const writing = new Set<string>();
const EMPTY_RECEIPT: LaunchReceipt = { version: 1, env: [], wrappers: { before: [], applied: [], added: [] } };

/** A receipt that claims options none of which are in the launch options any more. */
function staleReceipt(launch: string, receipt: LaunchReceipt, steamAppid?: string): boolean {
  if (receipt.pending || (!receipt.env.length && !receipt.wrappers.added.length)) return false;
  const parsed = parse(launch, steamAppid);
  if (parsed.malformed) return false;
  return receipt.env.every((entry) => getEnv(parsed, entry.name) === null) && receipt.wrappers.added.every((token) => !parsed.wrappers.includes(token));
}
const token = (value: string) => /^[A-Za-z0-9_./:-]+$/.test(value) ? value : "'" + value.replace(/'/g, "'\\''") + "'";

async function adoptOwnMako(appid: string, liveAppid: number, desired: LaunchOverlay, previousLaunch: LaunchOverlay | undefined, steamAppid?: string): Promise<void> {
  const [details, receipt] = await Promise.all([readAppDetails(liveAppid), getUpscalerLaunchReceipt(appid, "mako")]);
  if (!details) return;
  const plan = planLaunchOverlay(details.launch, desired, receipt, [], steamAppid);
  if (!plan || (receipt && !plan.preserved.env.length && !plan.preserved.wrappers.length)) return;
  if (!plan.preserved.env.every((name) => name.startsWith("MAKO_") || (previousLaunch?.env?.VKBASALT_CONFIG_FILE &&
    ["ENABLE_VKBASALT", "VKBASALT_CONFIG_FILE", "VKBASALT_CONFIG_RELOAD"].includes(name))) || !plan.preserved.wrappers.every(isMakoWrapper)) return;
  const adopted = adoptedMakoReceipt(details.launch, appid, previousLaunch ?? { env: desired.env }, steamAppid);
  if (!adopted) return;
  const ok = await setUpscalerLaunchReceipt(appid, "mako", adopted).catch(() => false);
  recordUiEvent("upscalers", "mako_adopt", { appid: liveAppid, env: adopted.env.length, hadReceipt: !!receipt }, ok);
}

function launchOverlay({ env, wrappers }: { env: Record<string, string>; wrappers: string[] }): LaunchOverlay {
  return {
    env: Object.fromEntries(Object.entries(env).map(([name, value]) => [name, token(value)])),
    wrappers: wrappers.map(token),
  };
}

/** `reclaim`: the user asked for Mako here, so options that vanished from the launch options go back in. */
export async function saveMakoProfile(appid: string, liveAppid: number, config: Partial<MakoProfile> | null, isNonSteam = false,
  { reclaim = false, restoreMissing = false, consent = analyticsConsent(), restoring = false }:
  { reclaim?: boolean; restoreMissing?: boolean; consent?: Consent; restoring?: boolean } = {}) {
  if (writing.has(appid)) throw new Error("mako_busy");
  writing.add(appid);
  const steamAppid = isNonSteam ? undefined : String(liveAppid);
  let stage = "status";
  try {
    const status = await getMakoStatus(appid);
    const previous = status?.profiles[appid] ?? null;
    let dropped: LaunchReceipt | null = null;
    let transform: ((launch: string) => string) | undefined;
    if (config) {
      stage = isNonSteam ? "shortcut" : "steam";
      const [details, receipt] = await Promise.all([readAppDetails(liveAppid), getUpscalerLaunchReceipt(appid, "mako")]);
      if (!details && !previous) throw new Error("launch_failed");
      if (details && !previous && hasMakoLeftover(details.launch, receipt, steamAppid)) throw new Error("mako_foreign");
      // Panel's Mako options left the launch options outside Panel (by hand, or Steam reset them): the old receipt
      // would read that as the user's wish and refuse to put them back, even though they are saving Mako again.
      if (details && details.launchKnown !== false && receipt && (reclaim || !previous) && staleReceipt(details.launch, receipt, steamAppid)) {
        await setUpscalerLaunchReceipt(appid, "mako", EMPTY_RECEIPT);
        dropped = receipt;
      }
      const owner = dropped ? null : receipt;
      if (details && withoutOrphanMakoEnv(details.launch, owner, steamAppid) !== details.launch) {
        transform = (launch) => withoutOrphanMakoEnv(launch, owner, steamAppid);
      }
    }
    const patch = config?.scaling_enabled && !previous ? { enabled: false, ...config } : config;
    stage = "profile";
    const result = await setMakoGame(appid, patch);
    stage = "launch";
    let pending = false;
    try {
      const desired = launchOverlay(result);
      if (previous || result.previous_launch) {
        const expected = result.previous_launch ? launchOverlay(result.previous_launch) : undefined;
        await adoptOwnMako(appid, liveAppid, desired, expected, steamAppid);
      }
      const applied = await applyManagedLaunch(appid, liveAppid, "mako", desired, {
        consent, restoring, ...(transform ? { transform } : {}),
        isNonSteam, requireComplete: result.profile !== null, restoreMissing: restoreMissing && config !== null && result.profile !== null,
      });
      pending = !!applied.pending;
      if (!applied.ok) throw new Error("launch_failed");
    } catch (error) {
      if (!pending || config === null || result.profile === null || (config.enabled === false && !previous?.scaling_enabled)) {
        stage = "rollback";
        await setMakoGame(appid, previous);
        if (dropped) await setUpscalerLaunchReceipt(appid, "mako", dropped).catch(() => false);
        stage = "launch";
      }
      throw error;
    }
    return result.profile;
  } catch (error) {
    const reason = upscalerErrorCode(error);
    const code = ["launch_failed", "mako_foreign", "mako_identity_ambiguous", "mako_conflict", "mako_options",
      "mako_missing", "mako_dll_missing", "mako_dll_incompatible", "engine_network"].includes(reason) ? reason : "unknown";
    recordUiEvent("upscalers", "mako_save", { appid: liveAppid, nonSteam: isNonSteam, engine: config?.engine, stage, code }, false);
    throw error;
  } finally {
    writing.delete(appid);
    window.dispatchEvent(new Event("pdc-mako-changed"));
  }
}
