import {
  getLsfgStatus, getMakoStatus, installLsfg, installMako, refreshFrameGenEngine,
  type LsfgModel, type LsfgProfile, type LsfgStatus, type MakoProfile,
} from "../api";
import { shortcutLaunch } from "../launch/compose";
import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { watchScreenHdr } from "../steam/screenHdr";
import type { Consent } from "../system/productAnalytics";
import { recordUiEvent } from "../system/uiEvents";
import { upscalerErrorCode } from "./errorCode";
import { transitionFrameGen } from "./frameGenTransition";
import { isLosslessBranch, queueLosslessUpdate, readLosslessBranch, steamOnline, switchLosslessBranch, type LosslessBranch } from "./losslessBranch";
import { applyManagedLaunch, confirmed } from "./managedLaunch";
import { saveLosslessProfile, withLosslessLaunch } from "./losslessProfile";
import { saveMakoProfile } from "./makoProfile";
import { withUpscalerRpcDeadline } from "./rpcDeadline";

/**
 * Every option that reads the user's Lossless Scaling needs its `lsfg-vk` beta: Lossless Scaling 4 and 3.1 (lsfg-vk,
 * whose lsfg-vk.dll carries both models since 2.1) and Mako 4.6 Lossless (its Lossless.dll). Picking one puts Steam
 * there and moves the games an earlier Panel set up with Lossless Scaling 4 on Mako 5.9, which needed the default branch.
 */
export type LosslessVersion = "lsfg4" | "mako4" | "lsfg3";
export type SwitchPhase = "engine" | "branch" | "download" | "migrate" | "restore";
/** `unchecked`: the other games could not even be listed. */
export interface Migration { moved: number; failed: number; skipped: number; unchecked?: boolean; to?: "lsfg4" | "mako4" }

/** The Steam branch every option reads Lossless Scaling from. */
export const LOSSLESS_BRANCH: LosslessBranch = "lsfg-vk";
export const MODEL: Record<"lsfg4" | "lsfg3", LsfgModel> = { lsfg4: "lsfg-4.0", lsfg3: "lsfg-3.1" };
// lsfg-vk reads a profile's `model` from 2.1.0 on.
const MODEL_MIN = [2, 1, 0];
const WAIT_MS = 10 * 60_000;
const POLL_MS = 3000;
// With Steam on the right branch but a DLL still without LSFG 4.0, the update gets this long to arrive; after it,
// lsfg-vk runs 3.1 meanwhile and the game's page says so.
const LSFG4_GRACE_MS = 20_000;
const FLOWS = { quality: 1, balanced: 0.75, performance: 0.5, fastest: 0.25 } as const;
const noop = async () => {};

export const isNonSteamId = (appid: string) => Number(appid) > 0x7fffffff;

export function lsfgSupportsModel(version: string | null | undefined): boolean {
  const match = /^(?:lsfg-vk-)?(\d+)\.(\d+)\.(\d+)$/.exec(version ?? "");
  if (!match) return false;
  const parts = match.slice(1).map(Number);
  for (let index = 0; index < 3; index++) if (parts[index] !== MODEL_MIN[index]) return parts[index] > MODEL_MIN[index];
  return true;
}

/**
 * The lsfg-vk settings that match a Mako profile, for a game moved off Lossless Scaling 4 on Mako 5.9. lsfg-vk has no
 * adaptive mode: an adaptive profile keeps its top multiplier.
 */
export function losslessProfile(profile: MakoProfile, saved?: LsfgProfile | null): Partial<LsfgProfile> {
  const scale = profile.flow === "manual" ? profile.flow_scale ?? 0.75 : FLOWS[profile.flow];
  const multiplier = profile.mode === "adaptive" ? profile.max_multiplier ?? profile.multiplier : profile.multiplier;
  return { multiplier, flow_scale: scale, flow_manual: profile.flow === "manual", performance: saved?.performance ?? true };
}

/** A Mako 5 profile moved to Mako 4.6: mode, multiplier and flow stay; the light model takes Mako 4.6's default. */
export const mako4Profile = (profile: MakoProfile): MakoProfile => ({ ...profile, enabled: true, engine: 4, lsfg4: false, performance: true });

/**
 * Whether this machine runs `version` now. "unknown": the DLL check gave no answer (Mako 4.6), or lsfg-vk.dll is there
 * without LSFG 4.0, which lsfg-vk then replaces with 3.1.
 */
async function readiness(version: LosslessVersion, appid: string): Promise<"ready" | "waiting" | "unknown"> {
  if (version !== "mako4") {
    const lsfg = await getLsfgStatus();
    if (version === "lsfg3" || lsfg.lsfg4) return lsfg.dll ? "ready" : "waiting";
    return lsfg.dll ? "unknown" : "waiting";
  }
  const status = await getMakoStatus(appid, version);
  return status.dll_compatible === true ? "ready" : status.dll_compatible == null ? "unknown" : "waiting";
}

/**
 * Panel's lsfg-vk, installed, and new enough to pick a model when `model` is asked for. Returns whether it reads the
 * DLL from Steam's `lsfg-vk` branch: ARM's native layer doesn't.
 */
async function prepareLsfg(model: boolean, onPhase: (phase: SwitchPhase) => void): Promise<boolean> {
  const lsfg = await getLsfgStatus();
  if (!lsfg.installed) { onPhase("engine"); await installLsfg(); }
  if (lsfg.arm) return false;
  if (!model || lsfgSupportsModel((await getLsfgStatus()).version)) return true;
  onPhase("engine");
  const update = await refreshFrameGenEngine("lsfg", true);
  if (update.state !== "updated" && update.state !== "current") throw new Error(update.state === "deferred" ? "lsfg4_engine_deferred" : "lsfg4_engine_failed");
  if (!lsfgSupportsModel((await getLsfgStatus()).version)) throw new Error("lsfg4_engine_failed");
  return true;
}

/** The engine `version` runs, installed before Steam's branch moves. Returns whether it needs that branch. */
async function prepareEngine(version: LosslessVersion, appid: string, onPhase: (phase: SwitchPhase) => void): Promise<boolean> {
  if (version !== "mako4") return prepareLsfg(version === "lsfg4", onPhase);
  const status = await getMakoStatus(appid);
  if (!status.supported) throw new Error("mako_arch");
  if (!status.installed) { onPhase("engine"); await installMako(4); }
  return true;
}

/** A running game would lose its frame generation mid-session when Steam swaps the DLL under it. */
function gameRunning(): boolean {
  const id = (window as unknown as { SteamUIStore?: { MainRunningAppID?: unknown } }).SteamUIStore?.MainRunningAppID;
  return typeof id === "number" && id > 0;
}

const pause = () => new Promise<void>((resolve) => setTimeout(resolve, POLL_MS));

/**
 * Puts Steam on the `lsfg-vk` branch and returns how to put the previous one back; `noop` when Steam was already
 * there. The way back throws `lsfg4_branch_stuck` when Steam stays (it went offline meanwhile): no game was switched,
 * so the user has to know.
 */
async function joinBranch(onPhase: (phase: SwitchPhase) => void): Promise<() => Promise<void>> {
  const branch = await readLosslessBranch();
  // Without Steam's branch API nothing would ever arrive: say so instead of waiting.
  if (!branch.supported) throw new Error("lsfg_branch_unsupported");
  if (isLosslessBranch(branch.selected, LOSSLESS_BRANCH)) return noop;
  if (steamOnline() === false) throw new Error("lsfg4_offline");
  if (gameRunning()) throw new Error("lsfg4_game_running");
  const previous: LosslessBranch | null = isLosslessBranch(branch.selected, "public") ? "public" : null;
  onPhase("branch");
  const rollback = async () => {
    if (!previous) return;
    onPhase("restore");
    try { await switchLosslessBranch(15000, undefined, previous); } catch { /* read back below */ }
    const restored = isLosslessBranch((await readLosslessBranch()).selected, previous);
    recordUiEvent("upscalers", "lsfg4_branch_restored", { branch: previous }, restored);
    if (!restored) throw new Error("lsfg4_branch_stuck");
  };
  try {
    await switchLosslessBranch(15000, undefined, LOSSLESS_BRANCH);
  } catch (error) {
    // Cancelled or timed out after Steam was asked: it may already be on the new branch with no game switched.
    await rollback();
    throw error;
  }
  return rollback;
}

/**
 * Leaves this machine able to run `version`: its engine, Steam on the `lsfg-vk` branch and the DLL Steam downloads
 * for it, which needs Steam online. Returns how to put the branch back if activating the game afterwards fails.
 */
export async function prepareVersion(version: LosslessVersion, appid: string, onPhase: (phase: SwitchPhase) => void): Promise<() => Promise<void>> {
  // The engine first: a failed install must not leave Steam on a branch that breaks the other games.
  if (!await prepareEngine(version, appid, onPhase)) return noop;
  let state = await readiness(version, appid);
  // A DLL left from the other branch can pass the check: what decides is the branch Steam is on.
  if (state === "ready" && !await onOtherBranch()) return noop;
  const rollback = await joinBranch(onPhase);
  // Mako 4.6 already on the right branch with a check that gives no answer: nothing to wait for.
  if (state === "unknown" && rollback === noop && version === "mako4") return noop;
  try {
    const started = Date.now();
    let queued = false;
    while (state !== "ready") {
      if (state === "unknown" && version === "lsfg4" && Date.now() - started >= LSFG4_GRACE_MS) break;
      // Signed out of Steam nothing downloads: say so now instead of after ten minutes.
      if (steamOnline() === false) throw new Error("lsfg4_offline");
      if (Date.now() - started > WAIT_MS) {
        recordUiEvent("upscalers", "lsfg4_wait", { version, state }, false);
        throw new Error("lsfg4_timeout");
      }
      onPhase("download");
      // The right branch already selected can still hold an old build: ask Steam for it once.
      if (!queued) queued = queueLosslessUpdate();
      await pause();
      state = await readiness(version, appid);
    }
  } catch (error) {
    await rollback();
    throw error;
  }
  return rollback;
}

/** Whether Steam is on the default branch, where none of the Lossless options reads its DLL. */
async function onOtherBranch(): Promise<boolean> {
  const branch = await readLosslessBranch();
  return branch.supported && isLosslessBranch(branch.selected, "public");
}

/**
 * Moves one game off Lossless Scaling 4 on Mako 5.9: to lsfg-vk's, or to Mako 4.6 Lossless when Panel's lsfg-vk can't
 * take it. False when the game no longer uses Lossless Scaling 4 on Mako.
 */
async function moveGame(appid: string, to: "lsfg4" | "mako4", lsfg: LsfgStatus, consent: Consent): Promise<boolean> {
  const profile = (await getMakoStatus(appid)).profiles[appid];
  if (!profile?.lsfg4) return false;
  const saveMako = async (next: Partial<MakoProfile>, restoring = false) => { await saveMakoProfile(appid, Number(appid), next, isNonSteamId(appid), { consent, restoring }); };
  if (to === "mako4") {
    await saveMako(mako4Profile(profile));
    return true;
  }
  const previous = lsfg.profiles[appid] ?? null;
  const saveLossless = async (next: Partial<LsfgProfile> | null, before: LsfgProfile | null, restoring = false) => { await saveLosslessProfile(appid, Number(appid), next, before, isNonSteamId(appid), { consent, restoring }); };
  await transitionFrameGen([
    { apply: () => saveLossless({ ...losslessProfile(profile, previous ?? lsfg.saved_profiles?.[appid]), model: MODEL.lsfg4 }, previous), restore: () => saveLossless(previous, null, true) },
    { apply: () => saveMako({ ...profile, enabled: false }), restore: () => saveMako(profile, true) },
  ]);
  return true;
}

const REFRESH_MS = 60_000;
// After a game closes the next one may start at once.
const GAME_MS = 5000;
const REFRESH_TRIES = 5;

/** An earlier Panel left shortcuts starting with %command% after turning a generator off, and Steam doesn't start them. */
async function unblockShortcuts(appids: string[], signal: AbortSignal): Promise<boolean> {
  let left = false;
  // A Mako profile whose game is unknown is listed by its 64-bit launch identity, which is nobody's id in Steam.
  for (const appid of appids.filter((id) => isNonSteamId(id) && Number(id) <= 0xffffffff)) {
    if (signal.aborted) return false;
    await withLosslessLaunch(appid, async () => {
      const details = await readAppDetails(Number(appid), 1200, false).catch(() => null);
      if (signal.aborted || gameRunning() || !details || details.launchKnown === false) { left = true; return; }
      const launch = shortcutLaunch(details.launch);
      if (launch === details.launch) return;
      const ok = writeLaunchOptions(Number(appid), launch, true, true) && await confirmed(Number(appid), launch);
      recordUiEvent("upscalers", "shortcut_unblocked", { appid }, ok);
      if (!ok) left = true;
    });
  }
  return !left;
}

// Saving the profile puts its files back, so a game cut short before its launch options no longer counts as broken.
const unfinishedMako = new Set<string>();

/** Games on Mako whose launch options point to files that are gone: without their launcher they don't even start. */
async function repairMakoGames(signal: AbortSignal, done: Set<string>): Promise<boolean> {
  const status = await withUpscalerRpcDeadline(getMakoStatus()).catch(() => null);
  if (!status || signal.aborted) return false;
  let left = !await unblockShortcuts(Object.keys(status.profiles).map((key) => status.profile_games?.[key] ?? key), signal);
  for (const key of new Set([...status.broken ?? [], ...unfinishedMako])) {
    const appid = status.profile_games?.[key];
    if (!appid || !status.profiles[key] || done.has(`mako:${appid}`)) continue;
    if (signal.aborted || gameRunning()) return false;
    const ok = await saveMakoProfile(appid, Number(appid), "stored", isNonSteamId(appid), {
      restoreMissing: true, refresh: true, unfinished: unfinishedMako.has(key), consent: null, cancelled: () => signal.aborted || gameRunning(),
    }).then(() => true, () => false);
    if (ok) unfinishedMako.delete(key); else unfinishedMako.add(key);
    recordUiEvent("upscalers", "mako_launch_refreshed", { appid }, ok);
    if (ok) done.add(`mako:${appid}`); else left = true;
  }
  return !left;
}

/**
 * Brings the games an earlier Panel set up to what they need now, and leaves no options in a game turned off. Waits while
 * a game runs and tries again if Steam isn't ready.
 */
export async function refreshLosslessLaunch(signal: AbortSignal): Promise<void> {
  const done = new Set<string>();
  for (let tries = 0; tries < REFRESH_TRIES && !signal.aborted;) {
    if (!gameRunning()) {
      tries++;
      let status = await withUpscalerRpcDeadline(getLsfgStatus(true)).catch(() => null);
      let left = !status || !await unblockShortcuts(Object.keys(status.saved_profiles ?? {}), signal);
      if (!signal.aborted && !gameRunning() && status && !status.installed && !status.unavailable && Object.keys(status.profiles).length) {
        // Another tool took the shared layer an earlier Panel used: its games get Panel's own.
        const repaired = await installLsfg().then((next) => next.installed, () => false);
        recordUiEvent("upscalers", "lsfg_repaired", { games: Object.keys(status.profiles).length }, repaired);
        status = repaired ? await withUpscalerRpcDeadline(getLsfgStatus()).catch(() => null) : status;
        left ||= !repaired || !status;
      }
      // Nobody could tell which screen this is: its games may need another way of showing frames.
      if (status?.hdr_screen === null) left = true;
      for (const [appid, listed] of Object.entries(status?.outdated_launch ?? {})) {
        if (done.has(appid + JSON.stringify(listed))) continue;
        // Read again: an earlier game took a moment, and this one may have been changed meanwhile.
        const result = await withLosslessLaunch(appid, async () => {
          const env = (await withUpscalerRpcDeadline(getLsfgStatus()).catch(() => null))?.outdated_launch?.[appid];
          if (!env || signal.aborted || gameRunning()) return null;
          const off = !Object.keys(env).length;
          const applied = await applyManagedLaunch(appid, Number(appid), "lsfg", { env }, { isNonSteam: isNonSteamId(appid), requireComplete: !off, restoring: off, refresh: true, boundedRpc: true, cancelled: () => signal.aborted || gameRunning() });
          if (applied.ok) done.add(appid + JSON.stringify(env));
          return applied;
        });
        if (signal.aborted) return;
        if (result) recordUiEvent("upscalers", "lsfg_launch_refreshed", { appid, hdr_screen: status?.hdr_screen ?? null }, result.ok);
        if (!result?.ok) left = true;
      }
      if (await repairMakoGames(signal, done) && !left) return;
    }
    if (signal.aborted) return;
    await new Promise<void>((resolve) => {
      const wake = () => { clearTimeout(timer); signal.removeEventListener("abort", wake); resolve(); };
      const timer = setTimeout(wake, gameRunning() ? GAME_MS : REFRESH_MS);
      signal.addEventListener("abort", wake);
    });
  }
}

/** Refreshes them when Panel starts and when the screen in use becomes one with or without HDR, which decides how a game shows its frames. */
export function keepLosslessLaunch(signal: AbortSignal): void {
  let current = new AbortController();
  let running: Promise<void> = Promise.resolve();
  const start = () => {
    current.abort();
    const { signal: own } = current = new AbortController();
    running = running.then(() => refreshLosslessLaunch(own)).catch(() => undefined);
  };
  signal.addEventListener("abort", () => current.abort(), { once: true });
  start();
  watchScreenHdr(signal, () => {
    start();
    window.dispatchEvent(new Event("pdc-screen-changed"));
  });
}

/** Where the games on Lossless Scaling 4 through Mako go: lsfg-vk, or Mako 4.6 when Panel's lsfg-vk can't run it. */
async function migrationTarget(): Promise<"lsfg4" | "mako4" | null> {
  try {
    await prepareLsfg(true, () => {});
    return "lsfg4";
  } catch {
    try {
      const mako = await getMakoStatus();
      if (!mako.supported) return null;
      if (!mako.installed) await installMako(4);
      return "mako4";
    } catch {
      return null;
    }
  }
}

/**
 * Moves every other game set up with Lossless Scaling 4 on Mako 5.9 to lsfg-vk's, which reads the branch Steam is now
 * on; when Panel's lsfg-vk can't (an update that can't run now), to Mako 4.6 Lossless, which reads
 * it too. A game that isn't installed keeps its profile and counts as skipped, not failed; its page offers to move it.
 */
export async function moveOtherGames(current: string, consent: Consent): Promise<Migration> {
  let games: string[], lsfg: LsfgStatus;
  try {
    const [mako, status] = await Promise.all([getMakoStatus(), getLsfgStatus()]);
    games = (mako.lsfg4_games ?? []).filter((appid) => /^\d{1,20}$/.test(appid) && appid !== current);
    lsfg = status;
  } catch {
    return { moved: 0, failed: 0, skipped: 0, unchecked: true };
  }
  const result: Migration = { moved: 0, failed: 0, skipped: 0 };
  if (!games.length) return result;
  const to = await migrationTarget();
  if (!to) {
    // Neither engine available: they stay as they are, each with its own way back on its page.
    result.failed = games.length;
    recordUiEvent("upscalers", "lsfg4_migrate", { ...result, to: "none" }, false, consent);
    return result;
  }
  for (const appid of games) {
    try {
      if (await moveGame(appid, to, lsfg, consent)) result.moved += 1;
    } catch (error) {
      if (upscalerErrorCode(error) === "not_installed") result.skipped += 1;
      else result.failed += 1;
    }
  }
  recordUiEvent("upscalers", "lsfg4_migrate", { ...result, to }, result.failed === 0, consent);
  return { ...result, to };
}
