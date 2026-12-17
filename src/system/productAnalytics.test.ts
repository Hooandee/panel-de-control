import { afterEach, expect, it, vi } from "vitest";
import contract from "../../shared/contracts/analytics/v1.json";
import { TABS } from "../customize/manifest";
import { applyAnalyticsPreference, saveAnalyticsPreference, startProductAnalytics, trackProductEvent } from "./productAnalytics";

afterEach(() => vi.useRealTimers());

it("stays closed after failed writes and ignores late saves and initial reads", async () => {
  vi.useFakeTimers();
  const send = vi.fn(async () => "queued" as const);
  let resolve!: (active: boolean) => void;
  const stop = startProductAnalytics(() => new Promise(done => { resolve = done; }), send);
  try {
    await expect(saveAnalyticsPreference(false, async () => true)).rejects.toThrow();
    resolve(true);
    await Promise.resolve();
    trackProductEvent("section_viewed", "home");
    const stale = saveAnalyticsPreference(true, async () => true);
    await expect(saveAnalyticsPreference(false, async () => { throw new Error("offline"); })).rejects.toThrow();
    await stale;
    trackProductEvent("section_viewed", "themes");
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).not.toHaveBeenCalled();
    await saveAnalyticsPreference(true, async () => true);
    trackProductEvent("section_viewed", "power");
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).toHaveBeenCalledExactlyOnceWith([["section_viewed", "power", 15000]]);
  } finally { stop(); }
});

it("discards queued and disabled activity even when re-enabled before the first flush", async () => {
  vi.useFakeTimers();
  const send = vi.fn(async () => "queued" as const);
  const stop = startProductAnalytics(async () => true, send);
  await Promise.resolve();
  trackProductEvent("section_viewed", "home");
  applyAnalyticsPreference(false);
  trackProductEvent("section_viewed", "power");
  applyAnalyticsPreference(true);
  trackProductEvent("section_viewed", "themes");
  await vi.advanceTimersByTimeAsync(16000);
  expect(send).toHaveBeenCalledExactlyOnceWith([["section_viewed", "themes", 15000]]);
  stop();
});

it("covers the panel's registered tabs and every event category", () => {
  expect(contract.values.section).toEqual(expect.arrayContaining(TABS.map((tab) => tab.id)));
  expect(Object.keys(contract.values)).toEqual(expect.arrayContaining(Object.values(contract.events)));
});

it("recovers on new activity without replaying a failed batch or polling", async () => {
  vi.useFakeTimers();
  const send = vi.fn(async () => "queued" as const).mockRejectedValueOnce(new Error("offline"));
  const stop = startProductAnalytics(async () => true, send);
  try {
    await Promise.resolve();
    trackProductEvent("section_viewed", "home");
    await vi.advanceTimersByTimeAsync(60000);
    expect(send).toHaveBeenCalledOnce();
    expect(vi.getTimerCount()).toBe(0);
    trackProductEvent("section_viewed", "themes");
    await vi.advanceTimersByTimeAsync(15000);
    expect(send).toHaveBeenLastCalledWith([["section_viewed", "themes", 15000]]);
  } finally {
    stop();
  }
});

it("ignores an earlier mount's late permission check and cleanup", async () => {
  vi.useFakeTimers();
  let resolve!: (active: boolean) => void;
  const check = new Promise<boolean>((done) => { resolve = done; });
  const stale = vi.fn();
  const stopOld = startProductAnalytics(() => check, stale);
  trackProductEvent("section_viewed", "home");
  await vi.advanceTimersByTimeAsync(15000);
  const send = vi.fn(async () => "queued" as const);
  const stop = startProductAnalytics(async () => true, send);
  try {
    resolve(true);
    await vi.advanceTimersByTimeAsync(0);
    stopOld();
    trackProductEvent("section_viewed", "themes");
    await vi.advanceTimersByTimeAsync(15000);
    expect(stale).not.toHaveBeenCalled();
    expect(send).toHaveBeenCalledOnce();
  } finally {
    stop();
  }
});
