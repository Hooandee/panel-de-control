import { afterEach, expect, it, vi } from "vitest";
import { applyAnalyticsPreference, startProductAnalytics, type ProductEvent } from "./productAnalytics";
import { observeCommand } from "./featureAnalytics";

afterEach(() => vi.useRealTimers());

it("drops pre-permission commands and late successes and failures across consent and plugin changes", async () => {
  vi.useFakeTimers();
  const send = vi.fn(async (_events: ProductEvent[]) => "queued" as const);
  let stop = startProductAnalytics(async () => true, send);
  const issue = observeCommand("set_hdr", async (fail = false) => {
    if (fail) throw new Error();
    return { ok: true };
  });
  try {
    await issue();
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).not.toHaveBeenCalled();
    const old = [issue(), issue(true)];
    applyAnalyticsPreference(false);
    old.push(issue());
    applyAnalyticsPreference(true);
    await Promise.allSettled(old);
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).not.toHaveBeenCalled();
    const priorMount = issue(true);
    stop();
    stop = startProductAnalytics(async () => true, send);
    await priorMount.catch(() => {});
    await observeCommand("set_auto_tdp_config", async () => ({ ok: false }))();
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).toHaveBeenCalledExactlyOnceWith([["feature_result", "set_auto_tdp_config:rejected", 0, { duration_ms: 0 }]]);
  } finally { stop(); }
});

it("keeps every adjustment, distinguishes a rejection and never exports arguments or background calls", async () => {
  vi.useFakeTimers();
  const send = vi.fn(async (_events: ProductEvent[]) => "queued" as const);
  const stop = startProductAnalytics(async () => true, send);
  try {
    await Promise.resolve();
    const cores = observeCommand("set_active_cores", async (count: number, _scope: string, _game: string) =>
      ({ active_cores: Math.min(count, 6), cores_supported: true }));
    for (const n of [3, 4, 5]) await cores(n, "game", "private");
    await cores(8, "game", "private");
    await cores(6, "game", "private");
    await observeCommand("set_auto_tdp", async (_enabled: boolean) => ({ auto_tdp: false }))(true);
    await observeCommand("set_auto_tdp", async (_enabled: boolean) => ({ auto_tdp: true, ok: false }))(true);
    const audio = observeCommand("set_audio_enabled", async (enabled: boolean) => ({ enabled, active: false }));
    await audio(true);
    await audio(false);
    await observeCommand("set_current_game", async () => "private")();
    await observeCommand("get_cpu_state", async () => "private")();
    const failure = new Error("private");
    await expect(observeCommand("set_hdr", async () => { throw failure; })()).rejects.toBe(failure);
    await vi.advanceTimersByTimeAsync(15000);
    expect(send.mock.calls[0][0].map(([, value]) => value)).toEqual([
      "set_active_cores:confirmed", "set_active_cores:confirmed", "set_active_cores:confirmed", "set_active_cores:mismatch", "set_active_cores:confirmed",
      "set_auto_tdp:enable_mismatch", "set_auto_tdp:rejected",
      "set_audio_enabled:enable_configured", "set_audio_enabled:disable_configured", "set_hdr:failed",
    ]);
  } finally {
    stop();
  }
});


it("measures RPC time and only exports bounded values from real readbacks", async () => {
  vi.useFakeTimers();
  const events: ProductEvent[] = [];
  const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
  try {
    await Promise.resolve();
    await observeCommand("get_tdp_state", async () => ({
      appid: null, unit: "W", global_watts: 10, global_auto_config: { enabled: false },
    }))();
    const watts = observeCommand("set_tdp_watts", async (..._args: unknown[]) => {
      await new Promise(resolve => setTimeout(resolve, 43));
      return { applied_w: 14, requested_w: 18, ok: true, detail: "private" };
    });
    const rpc = watts(15, "global", null, null);
    await vi.advanceTimersByTimeAsync(43);
    await rpc;
    await observeCommand("get_cpu_state", async () => ({ active_cores: 4 }))();
    const cores = observeCommand("set_active_cores", async (count: number) => ({ active_cores: count }));
    await cores(8);
    await cores(129);
    await observeCommand("get_audio_state", async () => ({ enabled: false }))();
    await observeCommand("set_audio_enabled", async (_n: boolean) => ({ enabled: true }))(true);
    await observeCommand("set_hdr", async (_n: boolean) => ({ enabled: true }))(true);
    await vi.advanceTimersByTimeAsync(15000);
    expect(events.map(e => e[3])).toEqual([
      { previous: 10, requested: 15, observed: 14, duration_ms: 43 },
      { previous: 4, requested: 8, observed: 8, duration_ms: 0 },
      { previous: 8, duration_ms: 0 },
      { previous: false, requested: true, observed: true, duration_ms: 0 },
      { duration_ms: 0 },
    ]);
  } finally { stop(); }
});


it("ignores stale polls, wrong scopes, free arguments and malformed readbacks", async () => {
  vi.useFakeTimers();
  const events: ProductEvent[] = [];
  const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
  try {
    await Promise.resolve();
    await observeCommand("get_cpu_state", async () => ({ boost: { enabled: false } }))();
    applyAnalyticsPreference(false);
    applyAnalyticsPreference(true);
    await observeCommand("set_cpu_boost", async (_n: boolean) => ({ boost: { enabled: true } }))(true);
    await observeCommand("get_tdp_state", async () => ({ appid: "other", watts: 7 }))();
    await observeCommand("set_tdp_watts", async (..._args: unknown[]) => ({ applied_w: 3.5 }))(
      "private", "game", "private", "private", { previous: 8 },
    );
    await observeCommand("set_smt", async (_n: unknown) => ({ smt: { enabled: 1 } }))("true");
    await vi.advanceTimersByTimeAsync(15000);
    expect(events.map(e => e[3])).toEqual([
      { requested: true, observed: true, duration_ms: 0 },
      { duration_ms: 0 },
      { duration_ms: 0 },
    ]);
  } finally { stop(); }
});

it("ignores polls throughout overlapping writes, even when they settle last", async () => {
  vi.useFakeTimers();
  const events: ProductEvent[] = [];
  const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
  try {
    await Promise.resolve();
    let release!: () => void;
    const gate = new Promise<void>(resolve => { release = resolve; });
    const first = observeCommand("set_active_cores", async (_n: number) => {
      await gate;
      throw new Error();
    })(4);
    const cores = observeCommand("set_active_cores", async (active_cores: number) => ({ active_cores }));
    await cores(5);
    await observeCommand("get_cpu_state", async () => ({ active_cores: 2 }))();
    await observeCommand("get_audio_state", async () => ({ enabled: true }))();
    await observeCommand("set_audio_enabled", async (enabled: boolean) => ({ enabled }))(false);
    let finish!: () => void;
    const late = observeCommand("get_cpu_state", async () => {
      await new Promise<void>(resolve => { finish = resolve; });
      return { active_cores: 3 };
    })();
    release();
    await expect(first).rejects.toThrow();
    finish();
    await late;
    await cores(6);
    await cores(7);
    await vi.advanceTimersByTimeAsync(15000);
    expect(events.map(e => e[3]?.previous)).toEqual([undefined, true, undefined, undefined, 6]);
  } finally { stop(); }
});

it("keeps stale writes rejected and exports only bounded reasons, even without a snapshot", async () => {
  vi.useFakeTimers();
  const events: ProductEvent[] = [];
  const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
  try {
    await Promise.resolve();
    await observeCommand("get_tdp_state", async () => ({
      appid: "game", unit: "W", follows_global: true, global_watts: 17, global_auto_config: { enabled: false },
    }))();
    await observeCommand("set_tdp_watts", async (..._args: unknown[]) =>
      ({ ok: false, applied_w: 15, detail: "stale-generation" }))(15, "global", null, "game");
    await observeCommand("apply_power_preset", async () => ({ ok: false, detail: "private" }))();
    await vi.advanceTimersByTimeAsync(15000);
    expect(events.map(e => [e[1], e[3]])).toEqual([
      ["set_tdp_watts:rejected", { duration_ms: 0, previous: 17, requested: 15, observed: 15, tdp_reason: "stale-generation" }],
      ["apply_power_preset:rejected", { duration_ms: 0, tdp_reason: "other" }],
    ]);
  } finally { stop(); }
});

it("requires fresh manual watt evidence for the active profile", async () => {
  vi.useFakeTimers();
  const events: ProductEvent[] = [];
  const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
  try {
    await Promise.resolve();
    const watts = observeCommand("set_tdp_watts", async (..._args: unknown[]) => ({ ok: true, applied_w: 11 }));
    const state = { appid: "game", unit: "W", watts: 8, global_watts: 9, has_game_profile: true,
      follows_global: false, auto_config: { enabled: false }, global_auto_config: { enabled: false } };
    const poll = observeCommand("get_tdp_state", async (override: object) => ({ ...state, ...override }));
    const write = () => watts(12, "game", "game", "game");
    await write();
    for (const change of [{ unit: "level" }, { unit: undefined }, { auto_config: { enabled: true } },
      { follows_global: true }, { appid: "other" }, { auto_config: undefined }]) {
      await poll(change);
      await write();
    }
    await poll({});
    await watts(12, "global", null, "game");
    await poll({});
    await write();
    await vi.advanceTimersByTimeAsync(15000);
    expect(events.map(e => e[3])).toEqual([
      ...Array(8).fill({ duration_ms: 0 }),
      { duration_ms: 0, previous: 8, requested: 12, observed: 11 },
    ]);
  } finally { stop(); }
});
