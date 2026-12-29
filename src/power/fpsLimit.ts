import { useEffect, useState } from "react";
import { asPanelWrite, runSteamPerformanceTransaction } from "../steam/performanceOwnership";
import { recordSteamPerformanceDiagnostic } from "../steam/performanceDiagnostics";
import { readSteamPerformanceProfile, subscribeSteamPerformanceState } from "../steam/performanceRuntime";
import { type FpsLimiter, matchesContext, readFpsLimiter } from "../steam/performanceSettings";
import { createPerformanceSettingsDeps } from "../steam/performanceSettingsRuntime";
import { readRunningGame } from "../tdp/runningGame";
import { getPowerTarget, watchPowerTarget } from "./powerTarget";
import {
  getSteamFpsBefore, keepSteamFpsBefore, type PowerTabId, setFpsLimit, type SteamFps, type SteamFpsBefore,
} from "./tabsApi";

const POLL_MS = 2000;
const MAX_TRIES = 3;
const deps = createPerformanceSettingsDeps();

let choices = 0;

/** Picking a limit writes it again, also the same one after it was moved in Steam. */
export async function chooseFps(tab: PowerTabId, fps: number, appid: string | null) {
  const state = await setFpsLimit(tab, fps, appid ? "game" : "global", appid);
  if (state?.ruling === tab) choices += 1;
  return state;
}

const same = (one: SteamFps, other: SteamFps) => Object.keys(one).every((name) => one[name] === other[name]);

/**
 * Whether Steam still has what Panel put there: also halfway through a change, or when that change never landed. The
 * settings are written one by one in the order of `written`, so any other mix was chosen in Steam.
 */
const isPanels = (held: SteamFps, { written, from }: SteamFpsBefore[string]) => {
  const names = Object.keys(written);
  if (!from) return same(written, held);
  return [...names, ""].some((_, landed) => names.every((name, at) => held[name] === (at < landed ? written : from)[name]));
};

/** The closest limit Steam offers that does not go above the one asked for. */
export function offeredLimit(fps: number, options: number[]): number {
  if (fps === 0) return 0;
  return [...options].reverse().find((option) => option <= fps) ?? options[0] ?? 0;
}

/**
 * Panel only writes in the profile Steam shares between games; a game's own profile is never touched. Null too while
 * the limit is still the one of the game that just closed.
 */
const writable = (appid: string | null) => {
  const running = deps.runningGameId();
  if ((readRunningGame()?.appid ?? null) !== appid) return null;
  return matchesContext(deps, { scope: "global", runningGameId: running }) ? `${running ?? ""}` : null;
};

/**
 * Keeps Steam's frame limiter at the one chosen for the tab in use. Each change is written once: if the limit is then
 * moved in Steam, it stays there until something else changes here.
 */
export function startFpsLimit(): () => void {
  let alive = true;
  let kept: SteamFpsBefore | undefined;
  let done = "";
  let tries = 0;
  const idle = () => kept !== undefined && !Object.keys(kept).length && getPowerTarget().state?.fps.chosen === false;
  const reconcile = () => {
    if (idle()) done = "";
    else void runSteamPerformanceTransaction(apply).catch(() => { recordSteamPerformanceDiagnostic("control", { status: "fps_failed", control_id: "powerFps" }); });
  };
  const keep = async (next: SteamFpsBefore) => {
    if (!await keepSteamFpsBefore(Object.keys(next).length ? next : null)) return false;
    kept = next;
    return true;
  };
  const apply = async () => {
    const { state } = getPowerTarget();
    if (!alive || !state) return;
    kept ??= Object.fromEntries(Object.entries(await getSteamFpsBefore() ?? {}).filter(([, entry]) => [entry?.before, entry?.written].every((side) => side && typeof side === "object")));
    const giveBack = !state.fps.chosen;
    if (giveBack && !Object.keys(kept).length) { done = ""; return; }
    const context = writable(state.appid);
    const limiter = readFpsLimiter(deps);
    if (!alive || context === null || !limiter) return;
    const { held } = limiter;
    // A screen that is not there waits for its own limit until it comes back.
    const screen = Object.keys(held).sort().join();
    const known = kept[screen];
    const mine = !!known && isPanels(held, known);
    const goal = giveBack || state.fps.limit === null ? null : offeredLimit(state.fps.limit, limiter.options);
    // What was chosen in Steam since is not Panel's to undo.
    const wanted: SteamFps = goal !== null ? { ...limiter.settingsFor(goal), ...held, ...limiter.settingsFor(goal) } : mine ? known.before : held;
    const pending = Object.entries(wanted).filter(([name, value]) => held[name] !== value);
    const key = JSON.stringify([context, giveBack, goal, screen, choices]);
    if (key !== done) { done = key; tries = 0; }
    if (!pending.length) {
      tries = MAX_TRIES;
      if (giveBack && known) {
        const { [screen]: _returned, ...others } = kept;
        await keep(others);
      } else if (mine && known.from) {
        await keep({ ...kept, [screen]: { before: known.before, written: known.written } });
      }
      return;
    }
    if (tries >= MAX_TRIES) return;
    const still = () => {
      const now = getPowerTarget().state;
      return alive && now?.fps.limit === state.fps.limit && now.fps.chosen === state.fps.chosen && writable(state.appid) === context;
    };
    if (goal !== null && !(mine && known.from && same(wanted, known.written))) {
      // Without the previous one safe on the disk there would be nothing to give back.
      if (!await keep({ ...kept, [screen]: { before: mine ? known.before : held, written: wanted, from: held } })) return;
    }
    if (goal === null && mine && pending.length > 1 && !same(known.before, known.written)) {
      if (!await keep({ ...kept, [screen]: { before: known.before, written: known.before, from: held } })) return;
    }
    tries += 1;
    await asPanelWrite(() => limiter.write(Object.fromEntries(pending), still));
    recordSteamPerformanceDiagnostic("control", { status: giveBack ? "fps_returned" : "fps_requested", control_id: "powerFps" });
  };
  const unsubscribe = [watchPowerTarget(reconcile), subscribeSteamPerformanceState(reconcile)];
  const timer = setInterval(reconcile, POLL_MS);
  return () => {
    alive = false;
    clearInterval(timer);
    unsubscribe.forEach((off) => off());
  };
}

export interface FpsLimiterView { limiter: FpsLimiter | null; ownProfile: boolean }

export function useFpsLimiter(): FpsLimiterView {
  const read = (): FpsLimiterView => ({
    limiter: readFpsLimiter(deps), ownProfile: readSteamPerformanceProfile(deps.runningGameId()) === "game",
  });
  const [view, setView] = useState(read);
  useEffect(() => {
    const refresh = () => setView((current) => {
      const next = read();
      const same = current.ownProfile === next.ownProfile && current.limiter?.value === next.limiter?.value
        && current.limiter?.options.join() === next.limiter?.options.join();
      return same ? current : next;
    });
    refresh();
    const unsubscribe = subscribeSteamPerformanceState(refresh);
    const timer = setInterval(refresh, POLL_MS);
    return () => { clearInterval(timer); unsubscribe(); };
  }, []);
  return view;
}
