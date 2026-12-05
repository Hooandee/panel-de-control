import { beginScalerTransition, finishScalerTransition, getMakoStatus, type MakoProfile } from "../api";
import { GE_OVERLAP_KEYS, type LaunchReceipt } from "./launchOwnership";
import { applyManagedLaunch } from "./managedLaunch";
import { saveMakoProfile } from "./makoProfile";
import { launchAfterJob } from "./model";
import type { JobGame } from "./jobRunner";
import { recordUiEvent } from "../system/uiEvents";

const switching = new Set<string>();
export const scalerSwitching = (appid: string) => switching.has(appid);
function changed() { if (typeof window !== "undefined") window.dispatchEvent(new Event("pdc-scaler-switch")); }
export function lockScalerSwitch(appid: string): () => void {
  if (switching.has(appid)) throw new Error("busy");
  switching.add(appid); changed();
  return () => { switching.delete(appid); changed(); };
}

/** `previousRemoved`: HelixSR came out when the switch began and a failed switch won't bring it back. */
export interface ScalerTransition { finish: (success: boolean) => Promise<void>; previousRemoved: boolean }
export async function prepareScalerTransition(game: JobGame, direction: "mako" | "installed", required = false, geProtected = false): Promise<ScalerTransition | null> {
  const release = lockScalerSwitch(game.appid);
  let previous: MakoProfile | null = null;
  let token: string | null = null;
  let previousRemoved = false;
  let priorGe: LaunchReceipt["env"] = [];
  let guarded = geProtected;
  const rollback = async () => {
    const failed = (stage: string) => {
      recordUiEvent("upscalers", "scaler_transition_restore", { appid: game.appid, stage }, false);
      throw new Error("transition_restore_failed");
    };
    const restore = await finishScalerTransition(game.appid, token!, true).catch(() => failed("checkpoint"));
    if (restore || guarded || priorGe.length) {
      const env = Object.fromEntries(Object.entries(restore?.env ?? {}).filter((pair): pair is [string, string] => pair[1] !== null
        && !GE_OVERLAP_KEYS.some((key) => key === pair[0])));
      const launch = await applyManagedLaunch(game.appid, game.liveAppid, "upscaler", { env }, {
        isNonSteam: game.isNonSteam, requireComplete: true,
        ...(guarded || priorGe.length ? { rollbackGe: { prior: priorGe, launchUnchanged: !restore } } : {}),
        ...(restore ? { transform: (value: string) => launchAfterJob(value, { ...restore, env: undefined }, "install")?.value ?? null } : {}),
      }).catch(() => failed("launch"));
      if (!launch.ok) failed("launch");
    }
    if (!guarded || previous?.scaling_enabled) {
      await saveMakoProfile(game.appid, game.liveAppid, previous, game.isNonSteam).catch(() => failed("mako"));
    }
    await finishScalerTransition(game.appid, token!, false).catch(() => failed("finalize"));
  };
  try {
    const status = await getMakoStatus(game.appid);
    previous = status.profiles[game.appid] ?? null;
    if (direction === "installed" && !required && !previous?.scaling_enabled && !status.scaler_transition_pending) { release(); return null; }
    const checkpoint = await (geProtected
      ? beginScalerTransition(game.appid, game.liveAppid, game.isNonSteam)
      : beginScalerTransition(game.appid));
    token = checkpoint.token;
    previous = checkpoint.previous_mako;
    previousRemoved = !!checkpoint.helix_removed;
    guarded ||= !!checkpoint.ge_transition;
    priorGe = checkpoint.launch_receipt?.env.filter(({ name }) => GE_OVERLAP_KEYS.some((key) => key === name)
      || name === "FSR4_UPGRADE" || name === "PROTON_FSR4_RDNA3_UPGRADE") ?? [];
    if (checkpoint.recovery) {
      await rollback();
      token = null;
      throw new Error("transition_recovered");
    }
    if (direction === "installed" && previous?.scaling_enabled) await saveMakoProfile(game.appid, game.liveAppid, { scaling_enabled: false }, game.isNonSteam);
    return { previousRemoved, finish: async success => {
      try {
        if (success) {
          try { await finishScalerTransition(game.appid, token!, false); }
          catch {
            try { await rollback(); } catch { throw new Error("transition_restore_failed"); }
            throw new Error(previousRemoved ? "transition_failed_clean" : "transition_failed");
          }
        } else await rollback();
      } catch (error) {
        if (!success) throw new Error("transition_restore_failed");
        throw error;
      } finally { release(); }
    } };
  } catch (error) {
    try { if (token) await rollback(); }
    catch { throw new Error("transition_restore_failed"); }
    finally { release(); }
    throw previousRemoved ? new Error("transition_failed_clean") : error;
  }
}
