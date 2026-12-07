import { useCallback, useEffect, useRef, useState } from "react";

import { readRunningGame } from "../tdp/runningGame";
import {
  EMPTY_FPS_CAP,
  applyFpsCap,
  fpsCapFromControls,
  fpsCapValue,
  type FpsCapState,
} from "./fpsCap";
import { readPerformanceSettings } from "./performanceSettings";
import { createPerformanceSettingsDeps } from "./performanceSettingsRuntime";
import {
  readSteamPerformanceProfile,
  subscribeSteamPerformanceState,
  syncSteamPerformanceProfile,
} from "./performanceRuntime";

const deps = createPerformanceSettingsDeps();
const PREF_PREFIX = "pdc.fpsCap";
const POLL_MS = 2000;

function readPref(key: string): boolean {
  try {
    return window.localStorage.getItem(key) !== "off";
  } catch {
    return true;
  }
}

function writePref(key: string, enabled: boolean): void {
  try {
    window.localStorage.setItem(key, enabled ? "on" : "off");
  } catch {
    /* storage unavailable */
  }
}
const PROFILE_WAIT_MS = 100;
const PROFILE_WAIT_TRIES = 20;

export interface FpsCapSurface extends FpsCapState {
  /** The player wants the cap managed here (on by default). */
  enabled: boolean;
  /** The limit the toggle would apply now (the target, or the next Steam option). */
  suggested: number | null;
  /** Steam's active profile is not the one this card edits. */
  scopeMismatch: boolean;
  /** Steam uses the global profile; enabling must create this game's profile first. */
  requiresGameProfile: boolean;
  /** The last write failed or Steam could not switch to the game profile. */
  failed: boolean;
  busy: boolean;
  toggle: (enabled: boolean) => void;
}

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Live view of the Steam profile's FPS limit, plus a toggle that aligns it to the target. */
export function useFpsCap(
  scope: "global" | "game",
  runningGameId: number | null,
  targetFps: number,
  active: boolean,
): FpsCapSurface {
  const [state, setState] = useState<FpsCapState>(EMPTY_FPS_CAP);
  const [steamProfile, setSteamProfile] = useState<"global" | "game" | "unknown">("unknown");
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const prefKey = `${PREF_PREFIX}.${scope}.${runningGameId ?? "global"}`;
  const [wanted, setWanted] = useState(() => readPref(prefKey));
  const wantedRef = useRef(wanted);
  wantedRef.current = wanted;

  useEffect(() => {
    setWanted(readPref(prefKey));
  }, [prefKey]);
  const previousTarget = useRef(targetFps);
  const syncTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(() => {
    if (!active) {
      setState(EMPTY_FPS_CAP);
      setSteamProfile("unknown");
      return;
    }
    try {
      setSteamProfile(readSteamPerformanceProfile(runningGameId));
      setState(fpsCapFromControls(readPerformanceSettings(deps)));
    } catch {
      setState(EMPTY_FPS_CAP);
      setSteamProfile("unknown");
    }
  }, [active, runningGameId]);

  useEffect(() => {
    if (!active) {
      setState(EMPTY_FPS_CAP);
      setSteamProfile("unknown");
      return;
    }
    refresh();
    const timer = setInterval(refresh, POLL_MS);
    const unsubscribe = subscribeSteamPerformanceState(refresh);
    return () => {
      clearInterval(timer);
      unsubscribe();
    };
  }, [active, refresh]);

  // "unknown" is also "no game profile yet": Steam reports the global profile
  // as current for a shortcut that never had its own profile. Either way the
  // game-scope write needs the per-game profile created first.
  const requiresGameProfile = scope === "game" && steamProfile !== "game";
  const scopeMismatch = scope !== "game" && steamProfile === "game";

  const toggle = useCallback((enabled: boolean) => {
    writePref(prefKey, enabled);
    setWanted(enabled);
    if (!active) return;
    const game = readRunningGame();
    setBusy(true);
    setFailed(false);
    void (async () => {
      try {
        let writeScope = steamProfile === "unknown" ? scope : steamProfile;
        if (enabled && requiresGameProfile) {
          syncSteamPerformanceProfile("game", runningGameId, true);
          let switched = false;
          for (let attempt = 0; attempt < PROFILE_WAIT_TRIES; attempt++) {
            if (readSteamPerformanceProfile(runningGameId) === "game") {
              switched = true;
              break;
            }
            await wait(PROFILE_WAIT_MS);
          }
          if (!switched) {
            setFailed(true);
            return;
          }
          writeScope = "game";
        }
        const result = await applyFpsCap({
          enabled,
          targetFps,
          scope: writeScope,
          runningGameId,
          appid: game && game.liveAppid === runningGameId ? game.appid : null,
        });
        if (result.status === "failed" || result.status === "unsupported") {
          setFailed(true);
        }
      } finally {
        setBusy(false);
        refresh();
      }
    })();
  }, [active, prefKey, refresh, requiresGameProfile, runningGameId, scope, steamProfile, targetFps]);

  const stateRef = useRef(state);
  stateRef.current = state;
  const requiresRef = useRef(requiresGameProfile);
  requiresRef.current = requiresGameProfile;
  const activeRef = useRef(active);
  activeRef.current = active;
  const toggleRef = useRef(toggle);
  toggleRef.current = toggle;

  const lastSync = useRef<{ target: number; at: number } | null>(null);

  // While the cap is on it is managed: a target change re-applies it after the
  // slider settles. The timer only depends on the target, so the profile poll
  // cannot cancel it, and it re-checks the live state when it fires.
  useEffect(() => {
    const previous = previousTarget.current;
    previousTarget.current = targetFps;
    if (syncTimer.current) {
      clearTimeout(syncTimer.current);
      syncTimer.current = null;
    }
    if (!activeRef.current || previous === targetFps || requiresRef.current) return;
    if (!stateRef.current.capped) return;
    syncTimer.current = setTimeout(() => {
      syncTimer.current = null;
      if (!activeRef.current || requiresRef.current) return;
      const latest = stateRef.current;
      const desired = fpsCapValue(targetFps, latest.options);
      if (!latest.capped || desired === null || latest.value === desired) return;
      lastSync.current = { target: targetFps, at: Date.now() };
      toggleRef.current(true);
    }, 400);
  }, [active, targetFps]);

  // The cap is managed by default: on mount, a target change or any drift, the
  // stored limit is aligned with the target (creating the per-game profile when
  // Steam is still on the global one). A 10 s guard keeps a rejected write from
  // spinning.
  useEffect(() => {
    if (!active || !wanted || busy || scopeMismatch) return;
    if (!state.available) return;
    const desired = fpsCapValue(targetFps, state.options);
    const needsProfile = requiresRef.current;
    if (
      !needsProfile
      && (desired === null || (state.capped && state.value === desired))
    ) return;
    const now = Date.now();
    const last = lastSync.current;
    if (last && last.target === targetFps && now - last.at < 10000) return;
    lastSync.current = { target: targetFps, at: now };
    if (syncTimer.current) {
      clearTimeout(syncTimer.current);
      syncTimer.current = null;
    }
    toggleRef.current(true);
  }, [active, wanted, busy, scopeMismatch, requiresGameProfile, state, targetFps]);

  useEffect(() => () => {
    if (syncTimer.current) {
      clearTimeout(syncTimer.current);
      syncTimer.current = null;
    }
  }, []);

  return {
    ...state,
    enabled: wanted,
    suggested: state.available ? fpsCapValue(targetFps, state.options) : null,
    scopeMismatch,
    requiresGameProfile,
    failed,
    busy,
    toggle,
  };
}
