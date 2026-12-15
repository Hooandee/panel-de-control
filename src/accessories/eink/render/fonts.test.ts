// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { inkFontsReady } from "./fonts";

interface FakeFonts { load: ReturnType<typeof vi.fn> }

function withFonts(load: FakeFonts["load"]): Document {
  const doc = document.implementation.createHTMLDocument("fonts");
  Object.defineProperty(doc, "fonts", { value: { load }, configurable: true });
  return doc;
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("the faces a page writes with", () => {
  it("does not hold the panel while a face refuses to arrive", async () => {
    const load = vi.fn(() => new Promise<never[]>(() => undefined));
    const ready = inkFontsReady(["inter"], withFonts(load));
    let settled = false;
    void ready.then(() => { settled = true; });
    await vi.advanceTimersByTimeAsync(1000);
    expect(settled, "it waits a little").toBe(false);
    await vi.advanceTimersByTimeAsync(4000);
    await ready;
    expect(settled, "but not for ever").toBe(true);
  });

  it("does not remember a face that failed, so the next page tries it again", async () => {
    const load = vi.fn(async () => { throw new Error("no"); });
    const doc = withFonts(load);
    await inkFontsReady(["fredoka"], doc);
    await inkFontsReady(["fredoka"], doc);
    expect(load.mock.calls.length).toBeGreaterThan(2);
  });

  it("treats a face that matched nothing as one that is not there", async () => {
    const load = vi.fn(async () => []);
    const doc = withFonts(load);
    await inkFontsReady(["archivo"], doc);
    await inkFontsReady(["archivo"], doc);
    expect(load.mock.calls.length, "asked for again instead of cached as loaded").toBe(2);
  });

  it("keeps a face it did decode, and asks for it once", async () => {
    const load = vi.fn(async () => [{}]);
    const doc = withFonts(load);
    await inkFontsReady(["dseg"], doc);
    await inkFontsReady(["dseg"], doc);
    expect(load.mock.calls.length).toBe(1);
  });

  it("is happy on a renderer with no font list at all", async () => {
    const doc = document.implementation.createHTMLDocument("bare");
    await expect(inkFontsReady(["vt323"], doc)).resolves.toBe(true);
  });

  it("says a face did not arrive, so the page can be drawn again instead of in the wrong type", async () => {
    const doc = withFonts(vi.fn(async () => { throw new Error("no"); }));
    expect(await inkFontsReady(["fredoka"], doc)).toBe(false);
    expect(await inkFontsReady(["fredoka"], withFonts(vi.fn(async () => [{}])))).toBe(true);
  });
});
