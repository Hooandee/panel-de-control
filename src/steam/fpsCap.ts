import { getGamePowerOwner, updateGameSteamSetting } from "../api";
import { readRunningGame } from "../tdp/runningGame";
import { createPerformanceSettingsDeps } from "./performanceSettingsRuntime";
import {
  readPerformanceSettings,
  writePerformanceSetting,
  type PerformanceSettingControl,
} from "./performanceSettings";
import { recordSteamPerformanceDiagnostic } from "./performanceDiagnostics";
import type { SteamPerformanceComponentId } from "./performanceSurface";

export type FpsCapPath = "legacy" | "app";
export type FpsCapStatus =
  | "request_sent"
  | "unchanged"
  | "unavailable"
  | "unsupported"
  | "failed";

export interface FpsCapState {
  available: boolean;
  path: FpsCapPath | null;
  /** Active limit in FPS. 0 means "no limit" on the legacy path; null when unknown. */
  value: number | null;
  options: number[];
  capped: boolean;
}

export const EMPTY_FPS_CAP: FpsCapState = {
  available: false,
  path: null,
  value: null,
  options: [],
  capped: false,
};

const MAX_OPTIONS = 1000;

function optionValues(control: PerformanceSettingControl): number[] {
  if (control.kind === "options") return control.options.map((option) => option.value);
  if (control.kind !== "slider") return [];
  const steps = Math.floor((control.max - control.min) / control.step) + 1;
  if (steps <= 0 || steps > MAX_OPTIONS) return [];
  return Array.from({ length: steps }, (_, index) => control.min + index * control.step);
}

/**
 * Reads the frame-rate control the Steam profile exposes.
 *
 * SteamOS has two shapes: the legacy per-profile FPS limit (`legacyFrameRate`,
 * 0 = unlimited) and the newer app target frame rate, which only exists while
 * `disableFrameLimit` is off.
 */
export function fpsCapFromControls(controls: PerformanceSettingControl[]): FpsCapState {
  const legacy = controls.find((control) => control.id === "legacyFrameRate");
  if (legacy && legacy.kind !== "action" && legacy.kind !== "toggle") {
    const options = optionValues(legacy);
    return {
      available: options.length > 0,
      path: "legacy",
      value: legacy.value,
      options,
      capped: legacy.value > 0,
    };
  }
  const app = controls.find((control) => control.id === "appFrameRate");
  if (app && app.kind !== "action" && app.kind !== "toggle") {
    const options = optionValues(app);
    return {
      available: options.length > 0,
      path: "app",
      value: app.value,
      options,
      capped: true,
    };
  }
  const disable = controls.find((control) => control.id === "disableFrameLimit");
  if (disable && disable.kind === "toggle" && disable.value === true) {
    return { available: true, path: "app", value: null, options: [], capped: false };
  }
  return EMPTY_FPS_CAP;
}

/** The cap sits a little above the target so the probe always sees real headroom. */
export const FPS_CAP_HEADROOM = 0.05;

/**
 * Picks the limit for a target: at least 5 % above it, rounded up to the next
 * available option. A cap at (or below) the target would leave the game pinned
 * to the ceiling, where a 1 FPS dip looks like a deficit, and a cap below it
 * would make the target unreachable and push AutoTDP to maximum power.
 */
export function fpsCapValue(target: number, options: number[]): number | null {
  if (!Number.isFinite(target) || target <= 0) return null;
  const usable = [...new Set(options.filter((value) => value > 0))].sort((a, b) => a - b);
  if (!usable.length) return null;
  const wanted = Math.ceil(target * (1 + FPS_CAP_HEADROOM));
  const atOrAbove = usable.find((value) => value >= wanted);
  if (atOrAbove !== undefined) return atOrAbove;
  const aboveTarget = usable.find((value) => value > target);
  if (aboveTarget !== undefined) return aboveTarget;
  return usable.includes(target) ? target : null;
}

async function ownsProfile(appid: string): Promise<boolean> {
  try {
    const state = await getGamePowerOwner();
    return (
      state.supported === true
      && state.context_appid === appid
      && state.explicit_owner === "pdc"
    );
  } catch {
    return false;
  }
}

export interface ApplyFpsCapOptions {
  enabled: boolean;
  targetFps: number;
  scope: "global" | "game";
  runningGameId: number | null;
  appid?: string | null;
}

export async function applyFpsCap(
  options: ApplyFpsCapOptions,
): Promise<{ status: FpsCapStatus; value?: number | null }> {
  const { enabled, targetFps, scope, runningGameId } = options;
  try {
    const deps = createPerformanceSettingsDeps();
    const context = { scope, runningGameId };
    let state = fpsCapFromControls(readPerformanceSettings(deps));
    if (!state.available) {
      recordSteamPerformanceDiagnostic("fps_cap", { status: "unavailable" });
      return { status: "unavailable" };
    }
    const appid = options.appid ?? (scope === "game" ? readRunningGame()?.appid ?? null : null);
    const managed = scope === "game" && appid !== null && (await ownsProfile(appid));
    const record = async (id: SteamPerformanceComponentId, value: number | boolean) => {
      if (!managed || appid === null) return;
      const state = await getGamePowerOwner();
      if (
        state.supported !== true
        || state.context_appid !== appid
        || state.explicit_owner !== "pdc"
      ) return;
      await updateGameSteamSetting(appid, state.revision, id, value);
    };
    const write = async (id: SteamPerformanceComponentId, value: number | boolean) => {
      const result = await writePerformanceSetting(deps, context, id, value);
      if (result.status !== "request_sent" && result.status !== "unchanged") {
        throw new Error(result.status);
      }
      return result.status;
    };

    if (!enabled) {
      if (state.path === "legacy") {
        if (!state.options.includes(0)) return { status: "unsupported" };
        await record("legacyFrameRate", 0);
        const status = await write("legacyFrameRate", 0);
        recordSteamPerformanceDiagnostic("fps_cap", { status, enabled: false });
        return { status, value: 0 };
      }
      await record("disableFrameLimit", true);
      const status = await write("disableFrameLimit", true);
      recordSteamPerformanceDiagnostic("fps_cap", { status, enabled: false });
      return { status, value: null };
    }

    if (state.path === "legacy") {
      const value = fpsCapValue(targetFps, state.options);
      if (value === null) return { status: "unsupported" };
      await record("legacyFrameRate", value);
      const status = await write("legacyFrameRate", value);
      recordSteamPerformanceDiagnostic("fps_cap", { status, enabled: true, value });
      return { status, value };
    }

    if (!state.capped) {
      await record("disableFrameLimit", false);
      await write("disableFrameLimit", false);
      state = fpsCapFromControls(readPerformanceSettings(deps));
    }
    const value = fpsCapValue(targetFps, state.options);
    if (value === null) return { status: "unsupported" };
    await record("appFrameRate", value);
    const status = await write("appFrameRate", value);
    recordSteamPerformanceDiagnostic("fps_cap", { status, enabled: true, value });
    return { status, value };
  } catch {
    recordSteamPerformanceDiagnostic("fps_cap", { status: "failed" });
    return { status: "failed" };
  }
}
