import { afterEach, expect, it, vi } from "vitest";
import { startProductAnalytics, trackProductEvent } from "./productAnalytics";

afterEach(() => vi.useRealTimers());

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
