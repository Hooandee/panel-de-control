import { recordUiEvent } from "../system/uiEvents";

export interface LosslessBranchState {
  selected: string | null;
  available: boolean;
  supported: boolean;
}

interface Details {
  strSelectedBeta?: string;
  vecBetas?: { strName?: string }[];
  eAppUpdateError?: number;
}

interface Downloads { QueueAppUpdate?: (appid: number, remoteClientId: string) => unknown }

/**
 * Whether Steam is signed in to its servers: false, true, or null when unknown. A branch joined while signed out is
 * dropped at the next sign-in and nothing downloads meanwhile, so the switch needs Steam online.
 */
export function steamOnline(): boolean | null {
  const cm = (window as unknown as { App?: { cm?: { m_bLoggedOn?: unknown } } }).App?.cm;
  return typeof cm?.m_bLoggedOn === "boolean" ? cm.m_bLoggedOn : null;
}

/**
 * Joining a branch only marks Lossless Scaling "Update Required"; Steam may leave it unqueued indefinitely.
 * Queues the download the way the library's Update button does, for this machine (remote client "0"): without that
 * argument Steam ignores the request for an update it has delayed. Needs Steam online.
 */
export function queueLosslessUpdate(): boolean {
  const downloads = (window as unknown as { SteamClient?: { Downloads?: Downloads } }).SteamClient?.Downloads;
  if (typeof downloads?.QueueAppUpdate !== "function") return false;
  try {
    void Promise.resolve(downloads.QueueAppUpdate(APPID, "0")).catch(() => {});
    return true;
  } catch {
    return false;
  }
}

interface Apps {
  RegisterForAppDetails?: (appid: number, callback: (details: Details) => void) => { unregister?: () => void };
  JoinAppContentBeta?: (appid: number, branch: string) => unknown;
}

const APPID = 993090;
/** lsfg-vk needs the `lsfg-vk` beta (lsfg-vk.dll, LSFG 3.1 only); Lossless Scaling 4 needs the default branch. */
export type LosslessBranch = "lsfg-vk" | "public";
/** Steam lists its default branch as "public" and its own Betas page opts out of a beta by joining "". */
export const isLosslessBranch = (selected: string | null | undefined, branch: LosslessBranch) =>
  branch === "public" ? selected === "public" || selected === "" : selected === branch;
const unknownState = (supported: boolean): LosslessBranchState => ({ selected: null, available: false, supported });

function observe(change: boolean, timeoutMs: number, signal?: AbortSignal, BRANCH: LosslessBranch = "lsfg-vk"): Promise<LosslessBranchState> {
  const apps = (window as unknown as { SteamClient?: { Apps?: Apps } }).SteamClient?.Apps;
  const supported = typeof apps?.RegisterForAppDetails === "function" && typeof apps.JoinAppContentBeta === "function";
  if (!apps || typeof apps.RegisterForAppDetails !== "function" || (change && !supported)) {
    if (change) recordUiEvent("upscalers", "lsfg_branch_failed", { appid: APPID, branch: BRANCH, error: "lsfg_branch_unsupported" }, false);
    return change ? Promise.reject(new Error("lsfg_branch_unsupported")) : Promise.resolve(unknownState(false));
  }
  return new Promise((resolve, reject) => {
    let done = false;
    let requested = false;
    let handle: { unregister?: () => void } | undefined;
    const cleanupHandle = () => {
      const current = handle;
      handle = undefined;
      try { current?.unregister?.(); } catch { /* Steam may already have disposed the subscription. */ }
    };
    const finish = (state?: LosslessBranchState, error?: string) => {
      if (done) return;
      done = true;
      window.clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
      cleanupHandle();
      if (change) {
        if (error) recordUiEvent("upscalers", "lsfg_branch_failed", { appid: APPID, branch: BRANCH, error }, false);
        else recordUiEvent("upscalers", "lsfg_branch_confirmed", { appid: APPID, branch: BRANCH, requested, queued: requested && queueLosslessUpdate() });
      }
      if (error) reject(new Error(error));
      else resolve(state ?? unknownState(supported));
    };
    const abort = () => finish(undefined, "lsfg_branch_cancelled");
    const timer = window.setTimeout(() => finish(undefined, change ? "lsfg_branch_timeout" : undefined), timeoutMs);
    if (signal?.aborted) { abort(); return; }
    signal?.addEventListener("abort", abort, { once: true });
    try {
      handle = apps.RegisterForAppDetails!(APPID, (details) => {
        if (done || !details || typeof details.strSelectedBeta !== "string") return;
        const state: LosslessBranchState = {
          selected: details.strSelectedBeta,
          available: Array.isArray(details.vecBetas) && details.vecBetas.some((beta) => beta.strName === "lsfg-vk"),
          supported,
        };
        if (!change) { finish(state); return; }
        if (requested && details.eAppUpdateError) { finish(undefined, "lsfg_branch_update_failed"); return; }
        if (isLosslessBranch(state.selected, BRANCH)) { finish(state); return; }
        if (requested) return;
        if (!Array.isArray(details.vecBetas)) return;
        if (BRANCH === "lsfg-vk" && !state.available) { finish(undefined, "lsfg_branch_unavailable"); return; }
        requested = true;
        recordUiEvent("upscalers", "lsfg_branch_requested", { appid: APPID, branch: BRANCH });
        try {
          const result = apps.JoinAppContentBeta!(APPID, BRANCH === "public" ? "" : BRANCH);
          if (result === false) finish(undefined, "lsfg_branch_failed");
          else if (result && typeof (result as PromiseLike<unknown>).then === "function") {
            void Promise.resolve(result).catch(() => finish(undefined, "lsfg_branch_failed"));
          }
        } catch { finish(undefined, "lsfg_branch_failed"); }
      });
      if (done) cleanupHandle();
    } catch { finish(undefined, change ? "lsfg_branch_failed" : undefined); }
  });
}

export function readLosslessBranch(timeoutMs = 1500, signal?: AbortSignal): Promise<LosslessBranchState> {
  return observe(false, timeoutMs, signal);
}

export function switchLosslessBranch(timeoutMs = 15000, signal?: AbortSignal, branch: LosslessBranch = "lsfg-vk"): Promise<LosslessBranchState> {
  return observe(true, timeoutMs, signal, branch);
}

/** Calls `changed` each time Steam's selected Lossless Scaling branch changes, wherever it was changed from. */
export function watchLosslessBranch(changed: () => void): () => void {
  const apps = (window as unknown as { SteamClient?: { Apps?: Apps } }).SteamClient?.Apps;
  if (typeof apps?.RegisterForAppDetails !== "function") return () => {};
  let last: string | undefined;
  let handle: { unregister?: () => void } | undefined;
  try {
    handle = apps.RegisterForAppDetails(APPID, (details) => {
      if (!details || typeof details.strSelectedBeta !== "string" || details.strSelectedBeta === last) return;
      const first = last === undefined;
      last = details.strSelectedBeta;
      if (!first) changed();
    });
  } catch { /* nothing to watch */ }
  return () => { try { handle?.unregister?.(); } catch { /* already disposed */ } };
}
