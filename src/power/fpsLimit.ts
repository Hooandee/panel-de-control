import { useEffect, useState } from "react";
import { asPanelWrite, runSteamPerformanceTransaction } from "../steam/performanceOwnership";
import { recordSteamPerformanceDiagnostic } from "../steam/performanceDiagnostics";
import { readSteamPerformanceProfile, subscribeSteamPerformanceState } from "../steam/performanceRuntime";
import { type FpsLimiter, matchesContext, readFpsLimiter } from "../steam/performanceSettings";
import { createPerformanceSettingsDeps } from "../steam/performanceSettingsRuntime";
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

/** Panel only writes in the profile Steam shares between games; a game's own profile is never touched. */
const writable = () => {
  const running = deps.runningGameId();
  return matchesContext(deps, { scope: "global", runningGameId: running }) ? `${running ?? ""}` : null;
};

/**
 * Keeps Steam's frame limiter at the one chosen for the tab in use. Each change is written once: if the limit is then
 * moved in Steam, it stays there until something else changes here.
 */
export function startFpsLimit(): () => void {
  let alive = true;
  let before: SteamFpsBefore | null | undefined;
  let done = "";
  let tries = 0;
  const idle = () => before === null && getPowerTarget().state?.fps.chosen === false;
  const reconcile = () => {
    if (idle()) done = "";
    else void runSteamPerformanceTransaction(apply).catch(() => { recordSteamPerformanceDiagnostic("control", { status: "fps_failed", control_id: "powerFps" }); });
  };
  const apply = async () => {
    const { state } = getPowerTarget();
    if (!alive || !state) return;
    if (before === undefined) before = await getSteamFpsBefore() ?? null;
    if (!state.fps.chosen && !before) { done = ""; return; }
    const context = writable();
    const limiter = readFpsLimiter(deps);
    if (!alive || context === null || !limiter) return;
    if (!before) {
      const kept = limiter.held;
      // Without the previous one safe on the disk there would be nothing to give back.
      if (!await keepSteamFpsBefore(kept)) return;
      before = kept;
    }
    const wanted = state.fps.chosen ? state.fps.limit : null;
    const goal = wanted === null ? null : offeredLimit(wanted, limiter.options);
    const key = JSON.stringify([context, goal, Object.keys(limiter.held)]);
    const reached = goal === null
      ? Object.entries(limiter.held).every(([name, value]) => !(name in before!) || before![name] === value)
      : limiter.value === goal;
    if (key !== done) { done = key; tries = 0; }
    if (reached || tries >= MAX_TRIES) {
      if (reached) tries = MAX_TRIES;
      if (reached && !state.fps.chosen && await keepSteamFpsBefore(null)) before = null;
      return;
    }
    if (writable() !== context) return;
    tries += 1;
    await asPanelWrite(() => goal === null ? limiter.restore(before!) : limiter.write(goal));
    recordSteamPerformanceDiagnostic("control", { status: goal === null ? "fps_returned" : "fps_requested", control_id: "powerFps" });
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
