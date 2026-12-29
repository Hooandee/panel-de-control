import { useEffect, useState } from "react";
import { asPanelWrite, runSteamPerformanceTransaction } from "../steam/performanceOwnership";
import { recordSteamPerformanceDiagnostic } from "../steam/performanceDiagnostics";
import { readSteamPerformanceProfile, subscribeSteamPerformanceState } from "../steam/performanceRuntime";
import { type FpsLimiter, matchesContext, readFpsLimiter } from "../steam/performanceSettings";
import { createPerformanceSettingsDeps } from "../steam/performanceSettingsRuntime";
import { readRunningGame } from "../tdp/runningGame";
import { getPowerTarget, watchPowerTarget } from "./powerTarget";
import { getSteamFpsBefore, keepSteamFpsBefore, type SteamFpsBefore } from "./tabsApi";

const POLL_MS = 2000;
const MAX_TRIES = 3;
const deps = createPerformanceSettingsDeps();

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
    kept ??= await getSteamFpsBefore() ?? {};
    const giveBack = !state.fps.chosen;
    if (giveBack && !Object.keys(kept).length) { done = ""; return; }
    const context = writable(state.appid);
    const limiter = readFpsLimiter(deps);
    if (!alive || context === null || !limiter) return;
    const { held } = limiter;
    let wanted: Record<string, number | boolean>;
    const goal = giveBack || state.fps.limit === null ? null : offeredLimit(state.fps.limit, limiter.options);
    if (goal === null) {
      // Only what still is as Panel left it: anything else was chosen in Steam since.
      wanted = Object.fromEntries(Object.entries(kept)
        .filter(([name, { written }]) => name in held && held[name] === written).map(([name, { before }]) => [name, before]));
    } else {
      wanted = limiter.settingsFor(goal);
    }
    const pending = Object.entries(wanted).filter(([name, value]) => held[name] !== value);
    const key = JSON.stringify([context, giveBack, goal, Object.keys(held)]);
    if (key !== done) { done = key; tries = 0; }
    if (!pending.length) {
      tries = MAX_TRIES;
      // A setting this screen does not show waits for the screen it was changed on.
      if (giveBack && Object.keys(kept).some((name) => name in held)) {
        await keep(Object.fromEntries(Object.entries(kept).filter(([name]) => !(name in held))));
      }
      return;
    }
    if (tries >= MAX_TRIES) return;
    const still = () => {
      const now = getPowerTarget().state;
      return alive && now?.fps.limit === state.fps.limit && now.fps.chosen === state.fps.chosen && writable(state.appid) === context;
    };
    if (goal !== null) {
      const next = { ...kept };
      for (const [name, value] of pending) {
        const known = kept[name];
        next[name] = { before: known && known.written === held[name] ? known.before : held[name], written: value };
      }
      // Without the previous one safe on the disk there would be nothing to give back.
      if (!await keep(next)) return;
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
