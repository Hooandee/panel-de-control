import { beginScalerTransition, finishScalerTransition, getMakoStatus, type MakoProfile } from "../api";
import { SKYRIM_STEAM_APP_ID, SKSE_WRAPPER } from "../launch/compose";
import { GE_OVERLAP_KEYS, type LaunchReceipt } from "./launchOwnership";
import { applyManagedLaunch } from "./managedLaunch";
import { saveMakoProfile } from "./makoProfile";
import { launchAfterJob } from "./model";
import type { JobGame } from "./jobRunner";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";

const switching = new Set<string>();
export const scalerSwitching = (appid: string) => switching.has(appid);
function changed() { if (typeof window !== "undefined") window.dispatchEvent(new Event("pdc-scaler-switch")); }
export function lockScalerSwitch(appid: string): () => void {
  if (switching.has(appid)) throw new Error("busy");
  switching.add(appid); changed();
  return () => { switching.delete(appid); changed(); };
}

/** `previousRemoved`: HelixSR came out when the switch began and a failed switch won't bring it back. */
export interface ScalerTransition { finish: (success: boolean) => Promise<void>; previousRemoved: boolean; detach?: () => void }
type AutomaticTransition = { repairToken?: string; correctionToken?: string; recoveryToken?: string };

/** A change that was left halfway is undone first; then what was asked for goes ahead, without asking for it twice. */
export async function afterRecovery<T>(change: (again: boolean) => Promise<T>): Promise<T> {
  try {
    return await change(false);
  } catch (error) {
    if (upscalerErrorCode(error) !== "transition_recovered") throw error;
    return change(true);
  }
}

export async function prepareScalerTransition(game: JobGame, direction: "mako" | "installed", required = false, geProtected = false, automatic?: AutomaticTransition): Promise<ScalerTransition | null> {
  const release = lockScalerSwitch(game.appid);
  const { consent = analyticsConsent() } = game;
  const rpc = <T>(result: Promise<T>) => automatic ? withUpscalerRpcDeadline(result) : result;
  let previous: MakoProfile | null = null;
  let token: string | null = null;
  let previousRemoved = false;
  let priorGe: LaunchReceipt["env"] = [];
  let guarded = geProtected;
  const rollback = async (recovering = false) => {
    const report = (stage: string) => recordUiEvent("upscalers", "scaler_transition_restore", { appid: game.appid, stage }, false);
    const failed = (stage: string) => {
      report(stage);
      throw new Error("transition_restore_failed");
    };
    const restore = await rpc(finishScalerTransition(game.appid, token!, true)).catch(() => failed("checkpoint"));
    // The game's files changed meanwhile, so the new upscaler stayed: its launch options stay with it.
    if (restore?.kept_current) {
      await rpc(finishScalerTransition(game.appid, token!, false)).catch(() => failed("finalize"));
      return;
    }
    if (restore || guarded || priorGe.length) {
      const env = Object.fromEntries(Object.entries(restore?.env ?? {}).filter((pair): pair is [string, string] => pair[1] !== null
        && !GE_OVERLAP_KEYS.some((key) => key === pair[0])));
      const appid = game.isNonSteam ? undefined : game.appid;
      const modLaunch = appid === SKYRIM_STEAM_APP_ID && (env.PDC_LAUNCH_EXE || restore?.wrappers?.includes(SKSE_WRAPPER));
      const launch = await applyManagedLaunch(game.appid, game.liveAppid, "upscaler", {
        env, ...(modLaunch ? { wrappers: restore?.wrappers } : {}),
      }, {
        isNonSteam: game.isNonSteam, requireComplete: true, boundedRpc: !!automatic, restoring: true, consent,
        ...(guarded || priorGe.length ? { rollbackGe: { prior: priorGe, launchUnchanged: !restore } } : {}),
        ...(restore ? { transform: (value: string) => launchAfterJob(value, { ...restore, env: undefined }, "install", appid)?.value ?? null } : {}),
      }).catch(() => failed("launch"));
      // Options only the user can edit stay as they are; holding the game's files for them would block every later change.
      if (!launch.ok) launch.settled ? report("launch") : failed("launch");
    }
    if (!automatic && (!guarded || previous?.scaling_enabled)) {
      await rpc(saveMakoProfile(game.appid, game.liveAppid, previous, game.isNonSteam, { consent, restoring: true }))
        // On a second attempt the files win: Mako can be turned on again from its own page.
        .catch(() => recovering ? report("mako") : failed("mako"));
    }
    await rpc(finishScalerTransition(game.appid, token!, false)).catch(() => failed("finalize"));
  };
  try {
    const status = automatic?.recoveryToken ? undefined : await rpc(getMakoStatus(game.appid));
    previous = status?.profiles[game.appid] ?? null;
    if (automatic && previous?.scaling_enabled) throw new Error("transition_conflict");
    if (direction === "installed" && !required && !previous?.scaling_enabled && !status?.scaler_transition_pending) { release(); return null; }
    const checkpoint = await rpc(automatic
      ? beginScalerTransition(game.appid, geProtected ? game.liveAppid : null, game.isNonSteam,
        automatic.repairToken ?? null, automatic.recoveryToken ?? null, automatic.correctionToken ?? null)
      : geProtected ? beginScalerTransition(game.appid, game.liveAppid, game.isNonSteam) : beginScalerTransition(game.appid));
    token = checkpoint.token;
    previous = checkpoint.previous_mako;
    previousRemoved = !!checkpoint.helix_removed;
    guarded ||= !!checkpoint.ge_transition;
    priorGe = checkpoint.launch_receipt?.env.filter(({ name }) => GE_OVERLAP_KEYS.some((key) => key === name)
      || name === "FSR4_UPGRADE" || name === "PROTON_FSR4_RDNA3_UPGRADE") ?? [];
    if (checkpoint.recovery) {
      await rollback(true);
      token = null;
      throw new Error("transition_recovered");
    }
    if (!automatic && direction === "installed" && previous?.scaling_enabled) await rpc(saveMakoProfile(game.appid, game.liveAppid, { scaling_enabled: false }, game.isNonSteam, { consent }));
    return { previousRemoved, detach: release, finish: async success => {
      try {
        if (success) {
          try { await rpc(finishScalerTransition(game.appid, token!, false)); }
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
