// What the paper does when Steam will not answer about a game's announcements.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const announcement = (title: string) => ({
  appnews: { newsitems: [{ title, date: 1_700_000_000 }] },
});

const game = { appid: "7", name: "Lead", minutes: 100, minutesTwoWeeks: 100, lastPlayed: 0 };
let news: typeof import("./data").news;

beforeEach(async () => {
  vi.resetModules();
  ({ news } = await import("./data"));
});

afterEach(() => { vi.unstubAllGlobals(); });

describe("the announcements of a game", () => {
  it("keeps an answer for the hour and asks again after it", async () => {
    const fetched = vi.fn(async () => ({ ok: true, json: async () => announcement("Patch 1") }));
    vi.stubGlobal("fetch", fetched);
    const first = await news([game], 1000);
    expect(first.items.map((item) => item.title)).toEqual(["Patch 1"]);
    expect(first.missing).toBe(0);

    await news([game], 1000 + 60_000);
    expect(fetched, "asked once within the hour").toHaveBeenCalledTimes(1);
    await news([game], 1000 + 2 * 3600_000);
    expect(fetched).toHaveBeenCalledTimes(2);
  });

  it("does not take Steam being busy for a game without announcements", async () => {
    const answers = [
      { ok: true, json: async () => announcement("Patch 1") },
      { ok: false, status: 429, json: async () => ({}) },
    ];
    vi.stubGlobal("fetch", vi.fn(async () => answers.shift() ?? { ok: false, status: 500, json: async () => ({}) }));

    await news([game], 1000);
    // An hour later the answer is a 429: the last good one is what the paper prints, and the page
    // says it is missing something so it is drawn again rather than frozen without the news.
    const later = await news([game], 1000 + 2 * 3600_000);
    expect(later.items.map((item) => item.title)).toEqual(["Patch 1"]);
    expect(later.missing).toBe(1);

    // And the failure was not kept: the next turn asks again instead of printing nothing for an hour.
    const again = await news([game], 1000 + 2 * 3600_000 + 1000);
    expect(again.missing).toBe(1);
    expect(again.items.map((item) => item.title)).toEqual(["Patch 1"]);
  });

  it("says nothing is missing when a game simply has no announcements", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({ appnews: { newsitems: [] } }) })));
    const answer = await news([game], 1000);
    expect(answer.items).toEqual([]);
    expect(answer.missing).toBe(0);
  });
});
