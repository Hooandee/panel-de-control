import {
  getLsfgStatus, getMakoStatus, installMako, refreshFrameGenEngine, setLsfgGame,
  type LsfgProfile, type LsfgStatus, type MakoProfile,
} from "../api";
import type { Consent } from "../system/productAnalytics";
import { recordUiEvent } from "../system/uiEvents";
import { upscalerErrorCode } from "./errorCode";
import { transitionFrameGen } from "./frameGenTransition";
import { isLosslessBranch, queueLosslessUpdate, readLosslessBranch, steamOnline, switchLosslessBranch, type LosslessBranch } from "./losslessBranch";
import { applyManagedLaunch } from "./managedLaunch";
import { saveMakoProfile } from "./makoProfile";

/**
 * Steam installs one Lossless Scaling branch at a time, and each option that reads it needs a given one: Lossless
 * Scaling 4 (LSFG 4.0 on Mako 5.9) the default branch; Mako 4.6 Lossless and Lossless Scaling 3.1 (lsfg-vk) the
 * `lsfg-vk` beta, whose Lossless.dll still carries LSFG 3.1. So picking one is global: Panel switches the branch and
 * moves the games that relied on the other one.
 */
export type LosslessVersion = "lsfg4" | "mako4" | "lsfg3";
export type SwitchPhase = "engine" | "branch" | "download" | "migrate" | "restore";
export interface SwitchState { version: LosslessVersion; phase: SwitchPhase | null }
export interface Migration { moved: number; failed: number; skipped: number }

const BRANCH: Record<LosslessVersion, LosslessBranch> = { lsfg4: "public", mako4: "lsfg-vk", lsfg3: "lsfg-vk" };
const LSFG4_MIN = [5, 9, 0];
const WAIT_MS = 10 * 60_000;
const POLL_MS = 3000;
// A DLL check that keeps giving no answer (a busy machine past mako-cli's timeout) proves nothing either way: after
// this long the switch goes ahead, and MAKO reports its own fallback if the model does not load.
const NO_ANSWER_MS = 20_000;
const FLOWS = { quality: 1, balanced: 0.75, performance: 0.5, fastest: 0.25 } as const;
const noop = async () => {};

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

/**
 * A Mako profile moved to Lossless Scaling 4 or Mako 4.6: mode, multiplier and flow stay; the light model takes each
 * engine's default, since Lossless Scaling 4 has no switch for it.
 */
export function convertMakoProfile(profile: MakoProfile, to: "lsfg4" | "mako4"): MakoProfile {
  return to === "lsfg4"
    ? { ...profile, enabled: true, engine: 5, lsfg4: true, fg_mode: profile.fg_mode ?? "balanced", performance: false }
    : { ...profile, enabled: true, engine: 4, lsfg4: false, performance: true };
}

/** Writes or clears a game's lsfg-vk profile and its launch options, undoing the profile if Steam keeps the old ones. */
async function saveLossless3(appid: string, next: Partial<LsfgProfile> | null, previous: LsfgProfile | null, consent: Consent, restoring = false) {
  const result = await setLsfgGame(appid, next);
  let pending = false;
  try {
    const applied = await applyManagedLaunch(appid, Number(appid), "lsfg", { env: result.env }, { isNonSteam: isNonSteamId(appid), requireComplete: next !== null, consent, restoring });
    pending = !!applied.pending;
    if (!applied.ok) throw new Error("launch_failed");
  } catch (error) {
    if (!pending || next === null) await setLsfgGame(appid, previous);
    throw error;
  }
}

/** Whether this machine runs `version` now; "unknown" when the DLL check gave no answer. */
async function readiness(version: LosslessVersion, appid: string): Promise<"ready" | "waiting" | "unknown"> {
  if (version === "lsfg3") return (await getLsfgStatus()).dll ? "ready" : "waiting";
  const status = await getMakoStatus(appid, version);
  if (version === "lsfg4") return status.v5?.lsfg4?.ready ? "ready" : status.v5?.lsfg4?.reason === "mako_unchecked" ? "unknown" : "waiting";
  return status.dll_compatible === true ? "ready" : status.dll_compatible == null ? "unknown" : "waiting";
}

/** The Mako line `version` runs, installed (and for Lossless Scaling 4 updated to 5.9) before Steam's branch moves. */
async function prepareEngine(version: LosslessVersion, appid: string, onPhase: (phase: SwitchPhase) => void) {
  if (version === "lsfg3") return;
  let status = await getMakoStatus(appid);
  if (!status.supported) throw new Error("mako_arch");
  if (version === "mako4") {
    if (!status.installed) { onPhase("engine"); await installMako(4); }
    return;
  }
  if (!status.v5?.installed) {
    onPhase("engine");
    await installMako(5);
    status = await getMakoStatus(appid);
  }
  if (makoSupportsLossless4(status.v5?.version)) return;
  onPhase("engine");
  const update = await refreshFrameGenEngine("mako5", true);
  if (update.state !== "updated" && update.state !== "current") throw new Error(update.state === "deferred" ? "lsfg4_engine_deferred" : "lsfg4_engine_failed");
  if (!makoSupportsLossless4((await getMakoStatus(appid)).v5?.version)) throw new Error("lsfg4_engine_failed");
}

/** A running game would lose its frame generation mid-session when Steam swaps the DLL under it. */
function gameRunning(): boolean {
  const id = (window as unknown as { SteamUIStore?: { MainRunningAppID?: unknown } }).SteamUIStore?.MainRunningAppID;
  return typeof id === "number" && id > 0;
}

const pause = () => new Promise<void>((resolve) => setTimeout(resolve, POLL_MS));

/**
 * Puts Steam on `target` and returns how to put the previous branch back; `noop` when Steam was already there. The
 * way back throws `lsfg4_branch_stuck` when Steam stays on `target` (it went offline meanwhile): no game was switched,
 * so the user has to know.
 */
async function joinBranch(target: LosslessBranch, onPhase: (phase: SwitchPhase) => void): Promise<() => Promise<void>> {
  const branch = await readLosslessBranch();
  // Without Steam's branch API nothing would ever arrive: say so instead of waiting.
  if (!branch.supported) throw new Error("lsfg_branch_unsupported");
  if (isLosslessBranch(branch.selected, target)) return noop;
  if (steamOnline() === false) throw new Error("lsfg4_offline");
  if (gameRunning()) throw new Error("lsfg4_game_running");
  const previous: LosslessBranch | null = isLosslessBranch(branch.selected, "lsfg-vk") ? "lsfg-vk" : isLosslessBranch(branch.selected, "public") ? "public" : null;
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
    await switchLosslessBranch(15000, undefined, target);
  } catch (error) {
    // Cancelled or timed out after Steam was asked: it may already be on the new branch with no game switched.
    await rollback();
    throw error;
  }
  return rollback;
}

/**
 * Leaves this machine able to run `version`: its Mako line, Steam on its branch and the DLL Steam downloads for it,
 * which needs Steam online. Returns how to put the branch back if activating the game afterwards fails.
 */
export async function prepareVersion(version: LosslessVersion, appid: string, onPhase: (phase: SwitchPhase) => void): Promise<() => Promise<void>> {
  // The engine first: a failed install must not leave Steam on a branch that breaks the other games.
  await prepareEngine(version, appid, onPhase);
  let state = await readiness(version, appid);
  if (state === "ready") return noop;
  const rollback = await joinBranch(BRANCH[version], onPhase);
  // Already on the right branch with a check that gives no answer: nothing to wait for.
  if (state === "unknown" && rollback === noop) return noop;
  try {
    const started = Date.now();
    let silentSince: number | null = null;
    let queued = false;
    while (state !== "ready") {
      if (state === "unknown") {
        silentSince ??= Date.now();
        if (Date.now() - silentSince >= NO_ANSWER_MS) break;
      } else silentSince = null;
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

/** Moves one game to `to`; false when it no longer uses the version it was listed under. */
async function moveGame(appid: string, from: LosslessVersion, to: LosslessVersion, lsfg: LsfgStatus, consent: Consent): Promise<boolean> {
  const saveMako = async (profile: Partial<MakoProfile>, options: { reclaim?: boolean; restoring?: boolean } = {}) => {
    await saveMakoProfile(appid, Number(appid), profile, isNonSteamId(appid), { consent, ...options });
  };
  if (from === "lsfg3") {
    const profile = lsfg.profiles[appid];
    await transitionFrameGen([
      { apply: () => saveMako(lossless4Profile(profile), { reclaim: true }), restore: () => saveMako({ enabled: false }, { restoring: true }) },
      { apply: () => saveLossless3(appid, null, profile, consent), restore: () => saveLossless3(appid, profile, null, consent, true) },
    ]);
    return true;
  }
  const profile = (await getMakoStatus(appid)).profiles[appid];
  if (!profile || !!profile.lsfg4 !== (from === "lsfg4")) return false;
  if (to === "lsfg3") {
    await transitionFrameGen([
      { apply: () => saveLossless3(appid, lossless3Profile(profile, lsfg.saved_profiles?.[appid]), null, consent), restore: () => saveLossless3(appid, null, null, consent, true) },
      { apply: () => saveMako({ ...profile, enabled: false }), restore: () => saveMako(profile, { restoring: true }) },
    ]);
  } else {
    await saveMako(convertMakoProfile(profile, to));
  }
  return true;
}

/**
 * Moves every other game that relied on the branch `to` replaced: to Lossless Scaling 4 go the Lossless Scaling 3.1
 * and Mako 4.6 games, to either of those the Lossless Scaling 4 games. A game that isn't installed keeps its profile
 * and counts as skipped, not failed.
 */
export async function moveOtherGames(to: LosslessVersion, current: string, consent: Consent): Promise<Migration> {
  const [mako, lsfg] = await Promise.all([getMakoStatus(), getLsfgStatus()]);
  const games: [string, LosslessVersion][] = to === "lsfg4"
    ? [...Object.keys(lsfg.profiles).map((id): [string, LosslessVersion] => [id, "lsfg3"]), ...(mako.mako4_games ?? []).map((id): [string, LosslessVersion] => [id, "mako4"])]
    : (mako.lsfg4_games ?? []).map((id): [string, LosslessVersion] => [id, "lsfg4"]);
  const result: Migration = { moved: 0, failed: 0, skipped: 0 };
  for (const [appid, from] of games) {
    if (appid === current || !/^\d{1,20}$/.test(appid)) continue;
    try {
      if (await moveGame(appid, from, to, lsfg, consent)) result.moved += 1;
    } catch (error) {
      if (upscalerErrorCode(error) === "not_installed") result.skipped += 1;
      else result.failed += 1;
    }
  }
  if (games.length) recordUiEvent("upscalers", "lsfg4_migrate", { to, ...result }, result.failed === 0, consent);
  return result;
}

let running: SwitchState | null = null;
const watchers = new Set<() => void>();
const publish = (state: SwitchState | null) => { running = state; watchers.forEach((watch) => watch()); };

/** The switch in progress anywhere in Panel, for every game page to show and wait for. */
export const currentSwitch = () => running;
export function watchSwitch(watch: () => void): () => void {
  watchers.add(watch);
  return () => void watchers.delete(watch);
}

/**
 * The whole switch, one at a time across Panel: prepare `version`, `activate` this game (the branch goes back if it
 * fails), then move the games that relied on the other branch. It outlives the page that started it, so closing the
 * menu while Steam downloads doesn't undo it.
 */
export async function switchVersion(version: LosslessVersion, appid: string, activate: () => Promise<void>, consent: Consent): Promise<Migration> {
  if (running) throw new Error("lsfg4_busy");
  const onPhase = (phase: SwitchPhase) => publish({ version, phase });
  publish({ version, phase: null });
  try {
    const rollback = await prepareVersion(version, appid, onPhase);
    try {
      await activate();
    } catch (error) {
      await rollback();
      throw error;
    }
    onPhase("migrate");
    return await moveOtherGames(version, appid, consent);
  } finally {
    publish(null);
  }
}
