import {
  getLsfgStatus, getMakoStatus, installMako, refreshFrameGenEngine, setLsfgGame,
  type LsfgProfile, type LsfgStatus, type MakoProfile, type MakoStatus,
} from "../api";
import type { Consent } from "../system/productAnalytics";
import { recordUiEvent } from "../system/uiEvents";
import { transitionFrameGen } from "./frameGenTransition";
import { isLosslessBranch, queueLosslessUpdate, readLosslessBranch, steamOnline, switchLosslessBranch, type LosslessBranch } from "./losslessBranch";
import { applyManagedLaunch } from "./managedLaunch";
import { saveMakoProfile } from "./makoProfile";
import { upscalerErrorCode } from "./errorCode";

/**
 * Lossless Scaling 4: the LSFG 4.0 model, run by Mako 5.9+ from the user's Lossless.dll. Steam installs one
 * Lossless Scaling branch at a time and only the default one carries LSFG 4.0, while lsfg-vk (Lossless Scaling 3.1)
 * needs the `lsfg-vk` beta. So the version is global: choosing it in one game moves every game to it.
 */
export type Lossless4Phase = "branch" | "engine" | "download" | "migrate" | "branch3" | "download3" | "migrate3" | "migrateMako4";

const LSFG4_MIN = [5, 9, 0];
const WAIT_MS = 10 * 60_000;
const POLL_MS = 3000;
// A DLL check that keeps giving no answer this long (a busy machine past mako-cli's timeout) proves nothing either way:
// the activation goes ahead and MAKO reports its own fallback if the model does not load.
const NO_ANSWER_MS = 20_000;
const FLOWS = { quality: 1, balanced: 0.75, performance: 0.5, fastest: 0.25 } as const;

export const isNonSteamId = (appid: string) => Number(appid) > 0x7fffffff;

export function makoSupportsLossless4(version: string | null | undefined): boolean {
  const match = /^(\d+)\.(\d+)\.(\d+)$/.exec(version ?? "");
  if (!match) return false;
  const parts = match.slice(1).map(Number);
  for (let index = 0; index < 3; index++) if (parts[index] !== LSFG4_MIN[index]) return parts[index] > LSFG4_MIN[index];
  return true;
}

/** The Mako profile that runs LSFG 4.0 with a game's Lossless Scaling 3.1 settings, when it had any. */
export function lossless4Profile(previous?: LsfgProfile | null): MakoProfile {
  const scale = previous?.flow_scale ?? 0.75;
  const preset = !previous ? "balanced" : previous.flow_manual ? undefined
    : (Object.entries(FLOWS).find(([, value]) => Math.abs(value - scale) < 0.001)?.[0] as keyof typeof FLOWS | undefined);
  return {
    engine: 5, lsfg4: true, enabled: true, mode: "fixed", target_fps: 120, max_multiplier: 3, fg_mode: "balanced", performance: false,
    multiplier: Math.min(5, Math.max(2, previous?.multiplier ?? 2)) as MakoProfile["multiplier"],
    flow: preset ?? "manual", ...(preset ? {} : { flow_scale: scale }),
  };
}

/** The Lossless Scaling 3.1 settings that match a Lossless Scaling 4 profile. */
export function lossless3Profile(profile: MakoProfile, saved?: LsfgProfile | null): Partial<LsfgProfile> {
  const scale = profile.flow === "manual" ? profile.flow_scale ?? 0.75 : FLOWS[profile.flow];
  return { multiplier: profile.multiplier, flow_scale: scale, flow_manual: profile.flow === "manual", performance: saved?.performance ?? true };
}

/** Writes or clears a game's lsfg-vk profile and its launch options, undoing the profile if Steam keeps the old ones. */
async function saveLossless3(appid: string, next: Partial<LsfgProfile> | null, previous: LsfgProfile | null, consent: Consent, restoring = false) {
  const live = Number(appid);
  const result = await setLsfgGame(appid, next);
  let pending = false;
  try {
    const applied = await applyManagedLaunch(appid, live, "lsfg", { env: result.env }, { isNonSteam: isNonSteamId(appid), requireComplete: next !== null, consent, restoring });
    pending = !!applied.pending;
    if (!applied.ok) throw new Error("launch_failed");
  } catch (error) {
    if (!pending || next === null) await setLsfgGame(appid, previous);
    throw error;
  }
}

function aborted(signal?: AbortSignal) {
  if (signal?.aborted) throw new Error("lsfg4_cancelled");
}

/**
 * Leaves this machine able to run Lossless Scaling 4: Steam on the default Lossless Scaling branch, Mako 5.9+,
 * and the DLL Steam downloads holding LSFG 4.0. Waits for Steam's download, which needs Steam online.
 */
export async function prepareLossless4(appid: string, onPhase: (phase: Lossless4Phase) => void, signal?: AbortSignal): Promise<Prepared<MakoStatus>> {
  // Mako first: a failed engine update must not leave Steam on a branch that breaks the games still on 3.1.
  let status = await getMakoStatus(appid, true);
  if (!status.supported) throw new Error("mako_arch");
  if (!status.v5?.installed) {
    onPhase("engine");
    await installMako(5);
    status = await getMakoStatus(appid, true);
  }
  if (!makoSupportsLossless4(status.v5?.version)) {
    onPhase("engine");
    const update = await refreshFrameGenEngine("mako5", true);
    if (update.state !== "updated" && update.state !== "current") throw new Error(update.state === "deferred" ? "lsfg4_engine_deferred" : "lsfg4_engine_failed");
    status = await getMakoStatus(appid, true);
    if (!makoSupportsLossless4(status.v5?.version)) throw new Error("lsfg4_engine_failed");
  }
  aborted(signal);
  const rollback = await joinBranch("public", "branch", onPhase, signal);
  try {
    const started = Date.now();
    let queued = false;
    const silent = silence();
    while (!status.v5?.lsfg4?.ready && !silent(status.v5?.lsfg4?.reason === "mako_unchecked")) {
      aborted(signal);
      if (Date.now() - started > WAIT_MS) {
        recordUiEvent("upscalers", "lsfg4_wait", { reason: status.v5?.lsfg4?.reason ?? null, advice: status.v5?.lsfg4?.branch_advice ?? null }, false);
        throw new Error("lsfg4_timeout");
      }
      // Steam signed out: nothing downloads, say so now instead of after ten minutes.
      if (steamOnline() === false && status.v5?.lsfg4?.reason === "mako_lsfg4_unavailable") throw new Error("lsfg4_offline");
      onPhase("download");
      // A default branch already selected (or joined earlier) can still hold an old build: ask Steam for it once.
      if (!queued && status.v5?.lsfg4?.reason === "mako_lsfg4_unavailable") queued = queueLosslessUpdate();
      await pause(signal);
      status = await getMakoStatus(appid, true);
    }
  } catch (error) {
    await rollback();
    throw error;
  }
  return { status, rollback };
}

/**
 * The way back, also one click: Steam on the `lsfg-vk` beta and lsfg-vk.dll downloaded. Same rules as above: the
 * switch needs Steam online and the download is queued explicitly.
 */
export async function prepareLossless3(onPhase: (phase: Lossless4Phase) => void, signal?: AbortSignal): Promise<Prepared<LsfgStatus>> {
  return prepareLsfgVkBranch(getLsfgStatus, (status) => !!status.dll, onPhase, signal);
}

/**
 * Mako 4.6 Lossless reads LSFG 3.1 from Lossless.dll, which only the `lsfg-vk` beta still carries: same one click as
 * 3.1, with Mako 4.6 installed first so a failed install leaves the branch alone.
 */
export async function prepareMako4(appid: string, onPhase: (phase: Lossless4Phase) => void, signal?: AbortSignal): Promise<Prepared<MakoStatus>> {
  let status = await getMakoStatus(appid, "mako4");
  if (!status.supported) throw new Error("mako_arch");
  if (!status.installed) {
    onPhase("engine");
    await installMako(4);
    status = await getMakoStatus(appid, "mako4");
  }
  if (status.dll_compatible === true) return { status, rollback: async () => {} };
  // No answer on the branch Mako 4.6 needs is not a reason to block someone whose Mako 4.6 already worked.
  if (status.dll_compatible == null) {
    const branch = await readLosslessBranch(1500, signal);
    if (!branch.supported || isLosslessBranch(branch.selected, "lsfg-vk")) return { status, rollback: async () => {} };
  }
  const silent = silence();
  return prepareLsfgVkBranch(() => getMakoStatus(appid, "mako4"), (next) => next.dll_compatible === true || silent(next.dll_compatible == null), onPhase, signal);
}

/** True once `noAnswer` has held for NO_ANSWER_MS in a row. */
function silence(): (noAnswer: boolean) => boolean {
  let since: number | null = null;
  return (noAnswer) => {
    if (!noAnswer) { since = null; return false; }
    since ??= Date.now();
    return Date.now() - since >= NO_ANSWER_MS;
  };
}

async function prepareLsfgVkBranch<T>(read: () => Promise<T>, done: (status: T) => boolean, onPhase: (phase: Lossless4Phase) => void, signal?: AbortSignal): Promise<Prepared<T>> {
  const rollback = await joinBranch("lsfg-vk", "branch3", onPhase, signal);
  let status = await read();
  try {
    const started = Date.now();
    let queued = false;
    while (!done(status)) {
      aborted(signal);
      if (steamOnline() === false) throw new Error("lsfg4_offline");
      if (Date.now() - started > WAIT_MS) throw new Error("lsfg4_timeout");
      onPhase("download3");
      if (!queued) queued = queueLosslessUpdate();
      await pause(signal);
      status = await read();
    }
  } catch (error) {
    await rollback();
    throw error;
  }
  return { status, rollback };
}

/** What a preparation leaves ready, and how to put Steam's branch back if the activation after it fails. */
export interface Prepared<T> { status: T; rollback: () => Promise<void> }

/** A running game would lose its frame generation mid-session when Steam swaps the DLL under it. */
function gameRunning(): boolean {
  const id = (window as unknown as { SteamUIStore?: { MainRunningAppID?: unknown } }).SteamUIStore?.MainRunningAppID;
  return typeof id === "number" && id > 0;
}

async function joinBranch(target: LosslessBranch, phase: Lossless4Phase, onPhase: (phase: Lossless4Phase) => void, signal?: AbortSignal): Promise<() => Promise<void>> {
  const branch = await readLosslessBranch(1500, signal);
  if (!branch.supported || isLosslessBranch(branch.selected, target)) return async () => {};
  if (steamOnline() === false) throw new Error("lsfg4_offline");
  if (gameRunning()) throw new Error("lsfg4_game_running");
  const previous: LosslessBranch | null = isLosslessBranch(branch.selected, "lsfg-vk") ? "lsfg-vk" : isLosslessBranch(branch.selected, "public") ? "public" : null;
  onPhase(phase);
  const rollback = async () => {
    if (!previous) return;
    try { await switchLosslessBranch(15000, undefined, previous); } catch { /* Steam reverts a branch joined offline by itself. */ }
    recordUiEvent("upscalers", "lsfg4_branch_restored", { branch: previous });
  };
  try {
    await switchLosslessBranch(15000, signal, target);
  } catch (error) {
    // Cancelled or timed out after Steam was asked: it may already be on the new branch with no game switched.
    await rollback();
    throw error;
  }
  return rollback;
}

async function pause(signal?: AbortSignal) {
  await new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, POLL_MS);
    signal?.addEventListener("abort", () => { clearTimeout(timer); resolve(); }, { once: true });
  });
}

export interface Migration { moved: number; failed: number; skipped?: number }

/** A game no longer installed keeps its saved profile for when it comes back: skipping it is not a failure. */
function countFailure(result: Migration, error: unknown) {
  if (upscalerErrorCode(error) === "not_installed") result.skipped = (result.skipped ?? 0) + 1;
  else result.failed += 1;
}

/** Moves every other game that uses Lossless Scaling 3.1 (lsfg-vk) to Lossless Scaling 4, one game at a time. */
export async function moveGamesToLossless4(lsfg: LsfgStatus | null, current: string, consent: Consent): Promise<Migration> {
  const result: Migration = { moved: 0, failed: 0 };
  for (const [appid, profile] of Object.entries(lsfg?.profiles ?? {})) {
    if (appid === current || !/^\d{1,20}$/.test(appid)) continue;
    try {
      await transitionFrameGen([
        { apply: async () => { await saveMakoProfile(appid, Number(appid), lossless4Profile(profile), isNonSteamId(appid), { reclaim: true, consent }); },
          restore: async () => { await saveMakoProfile(appid, Number(appid), { enabled: false }, isNonSteamId(appid), { restoring: true, consent }); } },
        { apply: () => saveLossless3(appid, null, profile, consent), restore: () => saveLossless3(appid, profile, null, consent, true) },
      ]);
      result.moved += 1;
    } catch (error) {
      countFailure(result, error);
    }
  }
  recordUiEvent("upscalers", "lsfg4_migrate", { to: 4, ...result }, result.failed === 0, consent);
  return result;
}

/** Moves one Mako game between Lossless Scaling 4 and Mako 4.6 Lossless, keeping its multiplier and flow. */
async function moveMakoGames(appids: string[], current: string, change: (profile: MakoProfile) => MakoProfile | null, to: number, consent: Consent): Promise<Migration> {
  const result: Migration = { moved: 0, failed: 0 };
  for (const appid of appids) {
    if (appid === current || !/^\d{1,20}$/.test(appid)) continue;
    try {
      const profile = (await getMakoStatus(appid)).profiles[appid];
      const next = profile ? change(profile) : null;
      if (!profile || !next) continue;
      await saveMakoProfile(appid, Number(appid), next, isNonSteamId(appid), { consent });
      result.moved += 1;
    } catch (error) {
      countFailure(result, error);
    }
  }
  recordUiEvent("upscalers", "lsfg4_migrate", { to, ...result }, result.failed === 0, consent);
  return result;
}

/** Mako 4.6 Lossless stops generating on the default branch: its games move to Lossless Scaling 4 with the branch. */
export function moveMako4GamesToLossless4(mako: MakoStatus | null, current: string, consent: Consent): Promise<Migration> {
  return moveMakoGames(mako?.mako4_games ?? [], current, (profile) => (profile.engine ?? 4) === 4
    ? { ...profile, engine: 5, lsfg4: true, fg_mode: "balanced", performance: false } : null, 4, consent);
}

/** Choosing Mako 4.6 Lossless puts Steam on the lsfg-vk branch: the Lossless Scaling 4 games move to Mako 4.6 with it. */
export function moveGamesToMako4(mako: MakoStatus | null, current: string, consent: Consent): Promise<Migration> {
  return moveMakoGames(mako?.lsfg4_games ?? [], current, (profile) => profile.lsfg4
    ? { ...profile, engine: 4, lsfg4: false, performance: true } : null, 46, consent);
}

/** Two migrations of one switch, counted as one. */
export function sumMigrations(...results: Migration[]): Migration {
  return results.reduce((sum, next) => ({ moved: sum.moved + next.moved, failed: sum.failed + next.failed, skipped: (sum.skipped ?? 0) + (next.skipped ?? 0) }), { moved: 0, failed: 0 });
}

/** Moves every other game on Lossless Scaling 4 back to Lossless Scaling 3.1 (lsfg-vk). */
export async function moveGamesToLossless3(mako: MakoStatus | null, lsfg: LsfgStatus | null, current: string, consent: Consent): Promise<Migration> {
  const result: Migration = { moved: 0, failed: 0 };
  for (const appid of mako?.lsfg4_games ?? []) {
    if (appid === current || !/^\d{1,20}$/.test(appid)) continue;
    try {
      const profile = (await getMakoStatus(appid)).profiles[appid];
      if (!profile?.lsfg4) continue;
      await transitionFrameGen([
        { apply: () => saveLossless3(appid, lossless3Profile(profile, lsfg?.saved_profiles?.[appid]), null, consent),
          restore: () => saveLossless3(appid, null, null, consent, true) },
        { apply: async () => { await saveMakoProfile(appid, Number(appid), { ...profile, enabled: false }, isNonSteamId(appid), { consent }); },
          restore: async () => { await saveMakoProfile(appid, Number(appid), profile, isNonSteamId(appid), { restoring: true, consent }); } },
      ]);
      result.moved += 1;
    } catch (error) {
      countFailure(result, error);
    }
  }
  recordUiEvent("upscalers", "lsfg4_migrate", { to: 3, ...result }, result.failed === 0, consent);
  return result;
}
