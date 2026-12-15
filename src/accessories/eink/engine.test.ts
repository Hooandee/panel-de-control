// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EInkBlock, EInkDesign, EInkPrefs } from "../../api";

const api = vi.hoisted(() => ({ weather: vi.fn(async () => ({ reading: null, pending: false })) }));
const steam = vi.hoisted(() => ({
  recentGames: vi.fn((): { appid: string; name: string; minutes: number; minutesTwoWeeks: number; lastPlayed: number }[] => []),
  totalMinutes: vi.fn(() => 1200),
  friends: vi.fn(() => ({ online: 0, playing: 0, games: [] })),
  lastScreenshot: vi.fn(async () => ({ appid: "1", url: "last.jpg", createdAt: 0, width: 16, height: 9 })),
  screenshots: vi.fn(async () => [{ appid: "1", url: "rotate.jpg", createdAt: 0, width: 16, height: 9 }]),
  achievements: vi.fn(async () => null),
  news: vi.fn(async () => ({ items: [], missing: 0 })),
  forgottenGame: vi.fn(() => null),
  gameName: vi.fn(() => ""),
}));

vi.mock("../../api", () => ({
  getEInkState: vi.fn(), getEInkWeather: api.weather, pushEInkFrame: vi.fn(), setEInkPrefs: vi.fn(),
  setEInkSleepFrame: vi.fn(), listEInkDesigns: vi.fn(async () => ({ designs: [] })),
}));
vi.mock("../../i18n", () => ({
  getCurrentLanguage: () => "es", registerCatalog: () => undefined, translateForLang: (_l: string, key: string) => key,
}));
vi.mock("../../system/uiDiagnostics", () => ({ recordUiDiagnostic: vi.fn() }));
// The url says which game's art was asked for, and in which shape.
vi.mock("../../ambient/steam/librarySources", () => ({ artCandidates: (appid: string, kind: string) => [{ url: `${appid}-${kind}.jpg` }] }));
vi.mock("./data", () => steam);
vi.mock("./render/surface", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  // Loading real pictures needs a renderer; what matters here is which one each piece was given.
  loadImage: vi.fn(async (url: string) => ({ url, width: 16, height: 9 })),
}));

import { buildContext, directorPrefs, styleFor } from "./engine";

const prefs = {
  enabled: true, mode: "auto", rotation: ["composer", "weather", "bonsai"], rotate_minutes: 45,
  follow_game: true, notebook: true, sleep: "bonsai", city: { name: "Madrid", lat: 40, lon: -3 },
  design: "a1b2c3d4", bonsai: { seed: 1, planted_at: 1000, base_minutes: 600 },
} as unknown as EInkPrefs;

const design = (blocks: EInkBlock[]): EInkDesign => ({ id: "a1b2c3d4", name: "mine", blocks });

beforeEach(() => vi.clearAllMocks());

describe("what the engine gathers for a design", () => {
  it("leaves the library alone when no piece on the page is about a game", async () => {
    await buildContext("composer", prefs, Date.now(), design([
      { type: "clock", x: 0, y: 0, w: 8, h: 4 }, { type: "line", x: 0, y: 5, w: 8, h: 1 },
    ]));
    expect(steam.recentGames).not.toHaveBeenCalled();
    expect(steam.totalMinutes).not.toHaveBeenCalled();
    expect(steam.friends).not.toHaveBeenCalled();
    expect(api.weather).not.toHaveBeenCalled();
  });

  it("walks it when a piece needs it, and only then", async () => {
    await buildContext("composer", prefs, Date.now(), design([
      { type: "fortnight", x: 0, y: 0, w: 8, h: 4 }, { type: "bonsai", x: 8, y: 0, w: 8, h: 10 },
      { type: "weather", x: 0, y: 10, w: 8, h: 5 }, { type: "friends", x: 8, y: 10, w: 8, h: 5 },
    ]));
    expect(steam.recentGames).toHaveBeenCalled();
    expect(steam.totalMinutes).toHaveBeenCalled();
    expect(steam.friends).toHaveBeenCalled();
    expect(api.weather).toHaveBeenCalled();
  });

  it("gives each screenshot piece its own picture when the page asks for both", async () => {
    const context = await buildContext("composer", prefs, Date.now(), design([
      { type: "photo", x: 0, y: 0, w: 12, h: 10, source: "last" },
      { type: "photo", x: 12, y: 0, w: 12, h: 10, source: "rotate" },
    ]));
    expect(steam.lastScreenshot).toHaveBeenCalled();
    expect(steam.screenshots).toHaveBeenCalled();
    expect(context.images.photos?.last).toMatchObject({ url: "last.jpg" });
    expect(context.images.photos?.rotate).toMatchObject({ url: "rotate.jpg" });
  });

  it("asks for one picture only when the page asks for one source", async () => {
    await buildContext("composer", prefs, Date.now(), design([{ type: "photo", x: 0, y: 0, w: 12, h: 10, source: "rotate" }]));
    expect(steam.lastScreenshot).not.toHaveBeenCalled();
    expect(steam.screenshots).toHaveBeenCalled();
  });

  it("fetches the art of the game the headline is about, and only for a look that prints it", async () => {
    steam.recentGames.mockReturnValue([
      { appid: "7", name: "Lead", minutes: 900, minutesTwoWeeks: 300, lastPlayed: 0 },
      { appid: "9", name: "Other", minutes: 100, minutesTwoWeeks: 20, lastPlayed: 0 },
    ]);
    const poster = await buildContext("newspaper", prefs, Date.now(), null, "poster");
    expect(poster.images.hero, "the fortnight's lead, not the last game played").toMatchObject({ url: "7-hero.jpg" });
    const paper = await buildContext("newspaper", prefs, Date.now(), null, "editorial");
    expect(paper.images.hero).toBeUndefined();
  });

  it("leaves the paper without a picture when no game was played enough to be the headline", async () => {
    steam.recentGames.mockReturnValue([{ appid: "7", name: "Lead", minutes: 900, minutesTwoWeeks: 12, lastPlayed: 0 }]);
    const poster = await buildContext("newspaper", prefs, Date.now(), null, "poster");
    expect(poster.images.hero).toBeUndefined();
  });

  it("still gathers everything for the pages that are not a design", async () => {
    await buildContext("newspaper", prefs);
    expect(steam.recentGames).toHaveBeenCalled();
    expect(steam.totalMinutes).toHaveBeenCalled();
  });
});

describe("the clothes a page goes up in", () => {
  // Noon, so that the hours tried below stay inside the same day.
  const noon = new Date(2026, 11, 14, 12, 0).getTime();
  const surprised = { ...prefs, style: "surprise" as const, styles: {}, rotate_minutes: 45 };

  it("does not change them on a page that is not changing", () => {
    const first = styleFor("newspaper", surprised, noon);
    for (let turn = 1; turn <= 8; turn++) {
      expect(styleFor("newspaper", surprised, noon + turn * 45 * 60_000), "a pinned page costs no refresh")
        .toBe(first);
    }
  });

  it("changes them when the page itself turns", () => {
    const slots = [0, 1, 2, 3].map((turn) => styleFor("bonsai", surprised, noon + turn * 45 * 60_000, true));
    expect(new Set(slots).size, "a new page, a new look").toBeGreaterThan(1);
    slots.forEach((look, i) => { if (i) expect(look).not.toBe(slots[i - 1]); });
  });

  it("keeps the picture of the night in the same clothes all day", () => {
    const hours = [0, 1, 2, 5, 9].map((hour) => styleFor("sleep", surprised, noon + hour * 3600_000));
    expect(new Set(hours).size, "a stored picture rewritten hourly would be a write for nothing").toBe(1);
  });

  it("leaves the user's own designs undressed, whatever the hour", () => {
    expect(styleFor("composer", surprised, noon)).toBe("editorial");
    expect(styleFor("composer", surprised, noon + 3 * 45 * 60_000, true)).toBe("editorial");
  });

  it("still lets a page keep the look it was given, and the one fixed for everything", () => {
    expect(styleFor("clock", { ...surprised, styles: { clock: "retro" } }, noon)).toBe("retro");
    expect(styleFor("clock", { ...surprised, style: "swiss" }, noon, true)).toBe("swiss");
  });
});

describe("what the director is told about designs", () => {
  it("drops the design page while there is none to draw", () => {
    const without = directorPrefs({ ...prefs, mode: "composer" }, null);
    expect(without.mode).toBe("auto");
    expect(without.rotation).not.toContain("composer");
    const with_ = directorPrefs({ ...prefs, mode: "composer" }, design([{ type: "cover", x: 0, y: 0, w: 8, h: 8 }]));
    expect(with_.mode).toBe("composer");
    expect(with_.rotation).toContain("composer");
  });

  it("asks for a new frame by the minute only when the design has a clock or a session on it", () => {
    expect(directorPrefs(prefs, design([{ type: "cover", x: 0, y: 0, w: 8, h: 8 }])).composerRefreshS).toBe(3600);
    expect(directorPrefs(prefs, design([{ type: "clock", x: 0, y: 0, w: 8, h: 4 }])).composerRefreshS).toBe(60);
  });

  it("keeps the weather out of the rotation while no city is chosen", () => {
    expect(directorPrefs({ ...prefs, city: null }, design([])).rotation).not.toContain("weather");
  });
});
