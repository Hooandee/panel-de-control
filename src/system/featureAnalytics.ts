import contract from "../../shared/contracts/analytics/v1.json";
import { analyticsConsent, trackProductEvent, type FeatureMetrics } from "./productAnalytics";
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

function tdpReason(response: unknown) {
  const { detail, failure_kind } = response as { detail?: unknown; failure_kind?: unknown };
  if (typeof detail === "string") {
    if (detail.includes("rollback failed")) return "rollback_failed";
    if (detail.startsWith("firmware write circuit open")) return "firmware_locked";
    if (detail.startsWith("firmware recovery retry pending") || detail === "firmware ownership recovery pending") {
      return "firmware_recovery_pending";
    }
  }
  if (typeof failure_kind === "string") return failure_kind;
  if (typeof detail !== "string") return "other";
  return detail.startsWith("write not confirmed") ? "write_unconfirmed" : detail;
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

type Scalar = number | boolean | undefined;
function scalar(value: unknown): Scalar {
  return typeof value === "number" || typeof value === "boolean" ? value : undefined;
}

function readValue(route: string, response: unknown): Scalar {
  if (!response || typeof response !== "object") return;
  const state = response as Record<string, unknown>;
  switch (route) {
    case "set_tdp_watts": return scalar(state.applied_w);
    case "set_active_cores": return state.cores_supported === false ? undefined : scalar(state.active_cores);
    case "set_auto_tdp": return scalar(state.auto_tdp);
    case "set_audio_enabled": return scalar(state.enabled);
    case "set_cpu_boost":
    case "set_smt": {
      const toggle = (route === "set_cpu_boost" ? state.boost : state.smt) as { supported?: boolean; enabled?: unknown } | undefined;
      return toggle?.supported === false ? undefined : scalar(toggle?.enabled);
    }
    default: return undefined;
  }
}

const READING_TTL_MS = 10_000;
type Snapshot = (route: string, args: unknown[]) => Scalar;
function snapshot(source: string, response: unknown): Snapshot | undefined {
  if (!response || typeof response !== "object") return;
  const state = response as Record<string, unknown>;
  if (state.ok === false) return;
  if (source === "get_tdp_state") {
    const { appid, unit } = state;
    const watts = scalar(state.watts);
    const globalWatts = scalar(state.global_watts);
    const auto = scalar((state.auto_config as { enabled?: unknown })?.enabled);
    const globalAuto = scalar((state.global_auto_config as { enabled?: unknown })?.enabled);
    return (route, [, scope, target, context]) => {
      if (unit !== "W" || context !== appid) return;
      // applied_w describes the active profile, not necessarily the edited one.
      const global = scope === "global" && target === null && (appid === null ||
        (typeof appid === "string" && appid !== "" && state.follows_global === true));
      const game = scope === "game" && typeof appid === "string" && appid !== "" && target === appid
        && state.has_game_profile === true && state.follows_global === false;
      if (!global && !game) return;
      const enabled = global ? globalAuto : auto;
      if (route === "set_auto_tdp") return enabled;
      if (enabled !== false || state.display_source === "steam_live") return;
      return global ? globalWatts : watts;
    };
  }
  const values = new Map<string, Scalar>();
  for (const [command, reading] of sources) {
    if (reading === source) values.set(command, readValue(command, state));
  }
  return route => values.get(route);
}

const sources = new Map([
  ["set_active_cores", "get_cpu_state"], ["set_smt", "get_cpu_state"], ["set_cpu_boost", "get_cpu_state"],
  ["set_tdp_watts", "get_tdp_state"], ["set_auto_tdp", "get_tdp_state"],
  ["set_audio_enabled", "get_audio_state"],
]);
const polls = new Set(sources.values());
interface Reading { consent: symbol; at: number; read?: Snapshot }
interface Origin { generation: number; pending: number; reading?: Reading }
const origins = new Map<string, Origin>(Array.from(polls, name => [name, { generation: 0, pending: 0 }]));

export function observeCommand<A extends unknown[], R>(route: string, call: (...args: A) => Promise<R>) {
  const poll = origins.get(route);
  const source = sources.get(route);
  const origin = source ? origins.get(source) : undefined;
  const tracked = commands.has(route);
  const reset = /^(set_current_game|set_cpu_follow_global|set_tdp_.*|set_auto_tdp_config|apply_power_preset|set_audio_follow_global)$/.test(route);
  if (!tracked && !poll && !reset) return call;
  const affected = origin ? [origin] : reset ? [...origins.values()] : [];
  return (...args: A) => {
    const consent = analyticsConsent();
    const start = consent ? performance.now() : 0;
    const pending = call(...args);
    if (poll) {
      if (!consent || poll.pending) return pending;
      const generation = ++poll.generation;
      void pending.then(response => {
        if (analyticsConsent() === consent && poll.generation === generation) {
          poll.reading = { consent, at: start, read: snapshot(route, response) };
        }
      }).catch(() => {});
      return pending;
    }
    const last = origin?.reading;
    const exclusive = origin?.pending === 0;
    for (const item of affected) {
      item.generation++;
      item.pending++;
      item.reading = undefined;
    }
    const generation = origin?.generation;
    if (affected.length) {
      const finish = (response?: unknown) => {
        for (const item of affected) item.pending--;
        if (consent && analyticsConsent() === consent && exclusive && origin && origin.generation === generation
          && source && source !== "get_tdp_state") {
          origin.reading = { consent, at: start, read: snapshot(source, response) };
        }
      };
      void pending.then(finish, () => finish()).catch(() => {});
    }
    if (!tracked || !consent) return pending;
    const previous = last && last.consent === consent && start - last.at < READING_TTL_MS ? last.read?.(route, args) : undefined;
    const feature = route === "configure_upscaler" ? scalerFeature(args[1], route) : route;
    function report(result: string, response?: unknown) {
      const metrics: FeatureMetrics = { duration_ms: Math.min(120000, Math.max(0, Math.round(performance.now() - start))) };
      if (result === "rejected" && (route === "set_tdp_watts" || route === "apply_power_preset")) {
        metrics.tdp_reason = tdpReason(response);
      }
      if (source && (source !== "get_tdp_state" || (previous !== undefined && origin?.generation === generation))) {
        metrics.previous = previous;
        metrics.requested = scalar(args[0]);
        metrics.observed = readValue(route, response);
      }
      trackProductEvent("feature_result", `${feature}:${result}`, consent, metrics);
    }
    void pending.then(
      response => report(outcome(route, args, response), response),
      error => {
        const code = route === "configure_upscaler" ? upscalerErrorCode(error) : "";
        if (code !== "anr_reinstall" && code !== "helixsr_fg_reinstall") report(scalerFailure(code));
      },
    ).catch(() => {});
    return pending;
  };
}
