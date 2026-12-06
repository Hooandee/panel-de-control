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
const POLL_MS = 2000;
const PROFILE_WAIT_MS = 100;
const PROFILE_WAIT_TRIES = 20;

export interface FpsCapSurface extends FpsCapState {
  /** The limit the toggle would apply now (about 5 % above the target). */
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
  }, [active, refresh, requiresGameProfile, runningGameId, scope, steamProfile, targetFps]);

  // A cap that matched the previous target follows the new one, so raising the
  // target can never leave the game limited below it (which would starve AutoTDP).
  // A global cap on a game card is left alone: following it would create a game
  // profile without the player's confirmation.
  useEffect(() => {
    const previous = previousTarget.current;
    previousTarget.current = targetFps;
    if (!active || previous === targetFps || requiresGameProfile) return;
    const aligned = fpsCapValue(previous, state.options) ?? previous;
    if (!state.capped || state.value === null || state.value !== aligned) return;
    if (syncTimer.current) clearTimeout(syncTimer.current);
    syncTimer.current = setTimeout(() => {
      syncTimer.current = null;
      toggle(true);
    }, 400);
    return () => {
      if (syncTimer.current) {
        clearTimeout(syncTimer.current);
        syncTimer.current = null;
      }
    };
  }, [active, requiresGameProfile, state.capped, state.options, state.value, targetFps, toggle]);

  return {
    ...state,
    suggested: state.available ? fpsCapValue(targetFps, state.options) : null,
    scopeMismatch,
    requiresGameProfile,
    failed,
    busy,
    toggle,
  };
}
