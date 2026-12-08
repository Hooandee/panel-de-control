// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";

import { resolveGameArt } from "./gameArt";

function stubImages(works: (url: string) => boolean, asked: string[]) {
  class FakeImage {
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    naturalWidth = 10;
    set src(url: string) {
      asked.push(url);
      queueMicrotask(() => (works(url) ? this.onload?.() : this.onerror?.()));
    }
  }
  vi.stubGlobal("Image", FakeImage);
}

afterEach(() => vi.unstubAllGlobals());

describe("game art", () => {
  it("falls through to the next kind of art when there is no hero", async () => {
    const asked: string[] = [];
    stubImages((url) => url.endsWith("/header.jpg"), asked);
    expect(await resolveGameArt(111)).toBe("https://steamloopback.host/assets/111/header.jpg");
    expect(asked[0]).toContain("library_hero.jpg");
  });

  it("gives null when nothing loads, and tries again next time", async () => {
    const asked: string[] = [];
    stubImages(() => false, asked);
    expect(await resolveGameArt(222)).toBeNull();
    const before = asked.length;
    expect(await resolveGameArt(222)).toBeNull();
    expect(asked.length).toBeGreaterThan(before);
  });
});
