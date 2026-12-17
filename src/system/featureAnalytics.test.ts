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
    expect(send).toHaveBeenCalledExactlyOnceWith([["feature_result", "set_auto_tdp_config:rejected", 15000]]);
  } finally { stop(); }
});

it("keeps the final adjustment, distinguishes a rejection and never exports arguments or background calls", async () => {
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
      "set_active_cores:confirmed", "set_active_cores:mismatch", "set_active_cores:confirmed",
      "set_auto_tdp:enable_mismatch", "set_auto_tdp:rejected",
      "set_audio_enabled:enable_configured", "set_audio_enabled:disable_configured", "set_hdr:failed",
    ]);
  } finally {
    stop();
  }
});
