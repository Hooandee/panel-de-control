import { afterEach, describe, expect, it, vi } from "vitest";

import { recordUiEvent, setUiEventSink } from "./uiEvents";
import { applyAnalyticsPreference, startProductAnalytics, type ProductEvent } from "./productAnalytics";

afterEach(() => {
  setUiEventSink(null);
  vi.useRealTimers();
});

describe("ui events", () => {
  it("keeps a failed launch through rollback and never replays journal timers from disabled activity", async () => {
    vi.useFakeTimers();
    const sent: ProductEvent[] = [];
    setUiEventSink(() => {});
    const stop = startProductAnalytics(async () => true, async batch => { sent.push(...batch); return "queued"; });
    try {
      await Promise.resolve();
      applyAnalyticsPreference(false);
      recordUiEvent("display", "adaptive_readback", {});
      applyAnalyticsPreference(true);
      recordUiEvent("upscalers", "launch", { reason: "unconfirmed" }, false);
      recordUiEvent("upscalers", "launch", { reason: "restored" });
      recordUiEvent("hud", "steam_overlay_level", {});
      recordUiEvent("hud", "steam_overlay_level", {});
      await vi.advanceTimersByTimeAsync(17000);
      expect(sent.map(([name, value]) => [name, value])).toEqual([
        ["operation_failed", "upscalers:launch"], ["operation_succeeded", "hud:steam_overlay_level"],
        ["operation_succeeded", "hud:steam_overlay_level"],
      ]);
    } finally { stop(); }
  });
  it("counts only a completed selector and a checked launch, not an intermediate write", async () => {
    vi.useFakeTimers();
    const sent: ProductEvent[] = [];
    setUiEventSink(() => {});
    const stop = startProductAnalytics(async () => true, async batch => { sent.push(...batch); return "queued"; });
    try {
      await Promise.resolve();
      recordUiEvent("launch", "set_options", { value: "private" });
      recordUiEvent("upscalers", "selector", { compatibility: "pending" });
      await vi.advanceTimersByTimeAsync(1200);
      recordUiEvent("upscalers", "selector", { compatibility: "ready", complete: true });
      recordUiEvent("upscalers", "launch", { reason: "unconfirmed" }, false);
      await vi.advanceTimersByTimeAsync(18000);
      expect(sent.map(([name, value]) => [name, value])).toEqual([
        ["operation_succeeded", "upscalers:selector"], ["operation_failed", "upscalers:launch"],
      ]);
    } finally {
      stop();
    }
  });
  it("does nothing without a sink", () => {
    expect(() => recordUiEvent("display", "brightness", { fraction: 0.5 })).not.toThrow();
  });

  it("sends a dragged slider once, with its last value", () => {
    vi.useFakeTimers();
    const sent: unknown[][] = [];
    setUiEventSink((...args) => sent.push(args));
    recordUiEvent("display", "brightness", { fraction: 0.2 });
    recordUiEvent("display", "brightness", { fraction: 0.5 });
    recordUiEvent("audio", "steam_volume", { fraction: 0.3 }, false);
    vi.advanceTimersByTime(1100);
    expect(sent).toEqual([
      ["display", "brightness", '{"fraction":0.5}', true],
      ["audio", "steam_volume", '{"fraction":0.3}', false],
    ]);
  });
});
