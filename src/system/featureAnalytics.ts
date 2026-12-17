import contract from "../../shared/contracts/analytics/v1.json";
import { analyticsConsent, trackProductEvent } from "./productAnalytics";
import { upscalerErrorCode } from "../upscalers/errorCode";

const commands = new Set(contract.values.feature);

export function scalerFeature(choice: unknown, fallback: string) {
  if (!choice || typeof choice !== "object") return fallback;
  const { build, fg } = choice as Record<string, unknown>;
  if (typeof build === "string" && build.startsWith("fsr-4")) return fg === "on" ? "fsr4_fg" : "fsr4";
  return fg === "on" ? "frame_generation" : fallback;
}

export function scalerFailure(code: string) {
  switch (code) {
    case "ge_upgrade_conflict": return "ge_conflict";
    case "ge_upgrade_unreadable": return "launch_unreadable";
    case "ge_upgrade_cancelled": case "cancelled": case "canceled": return "cancelled";
    case "running": case "game_running": return "game_running";
    case "busy": return "busy";
    case "transition_failed": case "transition_failed_clean": case "transition_conflict": return "transition_failed";
    default: return "failed";
  }
}

function outcome(route: string, args: unknown[], response: unknown) {
  if (!response || typeof response !== "object") return "returned";
  const state = response as Record<string, unknown>;
  if (state.ok === false) return "rejected";
  if (route === "set_active_cores") {
    if (state.cores_supported === false) return "unsupported";
    return state.active_cores === args[0] ? "confirmed" : "mismatch";
  }
  if (route === "set_auto_tdp" || route === "set_audio_enabled" || route === "set_cpu_boost" || route === "set_smt") {
    const toggle = (route === "set_cpu_boost" ? state.boost : state.smt) as { enabled?: boolean } | undefined;
    const observed = route === "set_auto_tdp" ? state.auto_tdp : route === "set_audio_enabled" ? state.enabled : toggle?.enabled;
    // PipeWire applies the saved preference asynchronously.
    const success = route === "set_audio_enabled" ? "configured" : "confirmed";
    return `${args[0] ? "enable" : "disable"}_${observed === args[0] ? success : "mismatch"}`;
  }
  if (route === "set_auto_tdp_config") {
    const config = (args[2] === "global" ? state.global_auto_config : state.auto_config) as Record<string, unknown> | undefined;
    return config && config.target_fps === args[0] && config.initial_tdp === args[1]
      && (args[5] === undefined || config.min_tdp === args[5]) && (args[6] === undefined || config.max_tdp === args[6])
      ? "confirmed" : "mismatch";
  }
  if (route === "configure_upscaler" && state.options) return "configured";
  return state.ok === true ? "confirmed" : "returned";
}

export function observeCommand<A extends unknown[], R>(route: string, call: (...args: A) => Promise<R>) {
  if (!commands.has(route)) return call;
  return (...args: A) => {
    const consent = analyticsConsent();
    const pending = call(...args);
    if (!consent) return pending;
    const feature = route === "configure_upscaler" ? scalerFeature(args[1], route) : route;
    void pending.then(
      response => trackProductEvent("feature_result", `${feature}:${outcome(route, args, response)}`, consent),
      error => {
        const code = route === "configure_upscaler" ? upscalerErrorCode(error) : "";
        if (code !== "anr_reinstall" && code !== "helixsr_fg_reinstall") {
          trackProductEvent("feature_result", `${feature}:${scalerFailure(code)}`, consent);
        }
      },
    ).catch(() => {});
    return pending;
  };
}
