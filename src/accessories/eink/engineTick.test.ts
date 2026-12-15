// @vitest-environment happy-dom
// What the engine does turn after turn, on a clock of our own: what it sends, what it refuses to
// send, and what it does when something else changes the panel while it is drawing.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EInkPrefs, EInkState } from "../../api";

const api = vi.hoisted(() => ({
  state: vi.fn(), push: vi.fn(async () => ({ ok: true, outcome: "queued" })), setPrefs: vi.fn(async () => ({ ok: true })),
  sleepFrame: vi.fn(async () => ({ ok: true })), designs: vi.fn(async () => ({ designs: [] })),
  weather: vi.fn(async () => ({ reading: { temp: 8, code: 2, day: false, high: 12, low: 3 }, pending: false })),
}));
const fonts = vi.hoisted(() => ({ ready: vi.fn(async () => true) }));
const paint = vi.hoisted(() => ({ page: vi.fn(), design: vi.fn() }));

vi.mock("../../api", () => ({
  getEInkState: api.state, getEInkWeather: api.weather, pushEInkFrame: api.push, setEInkPrefs: api.setPrefs,
  setEInkSleepFrame: api.sleepFrame, listEInkDesigns: api.designs,
}));
vi.mock("../../i18n", () => ({
  getCurrentLanguage: () => "es", registerCatalog: () => undefined, translateForLang: (_l: string, key: string) => key,
}));
vi.mock("../../system/uiDiagnostics", () => ({ recordUiDiagnostic: vi.fn() }));
vi.mock("../../ambient/steam/librarySources", () => ({ artCandidates: () => [{ url: "art.jpg" }] }));
vi.mock("./data", () => ({
  recentGames: () => [], totalMinutes: () => 1200, friends: () => ({ online: 0, playing: 0, games: [] }),
  lastScreenshot: async () => null, screenshots: async () => [], achievements: async () => null,
  news: async () => ({ items: [], missing: 0 }), forgottenGame: () => null, gameName: () => "",
}));
// Drawing is somebody else's business here: these tests are about what goes up and when.
vi.mock("./render/fonts", () => ({ inkFontsReady: fonts.ready, INK_FAMILY: {}, INK_FONT: {}, FONT_KEYS: [] }));
vi.mock("./render/surface", () => ({
  createSurface: () => ({ ink: {}, art: {}, usesArt: false, width: 648, height: 480 }),
  surfaceBits: () => new Uint8Array(8),
  loadImage: async (url: string) => ({ url, width: 16, height: 9 }),
}));
vi.mock("./frame", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  digest: vi.fn(async (frame: Uint8Array) => `sum-${frame.length}`),
  pack: (bits: Uint8Array) => bits,
  toBase64: () => "frame",
}));
vi.mock("./styles", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  paintPage: paint.page,
}));
vi.mock("./composer", () => ({ paintDesign: paint.design, designFonts: () => [] }));

import { repaintEInk, showOnPanel, startEInkEngine } from "./engine";

const prefs = (over: Partial<EInkPrefs> = {}): EInkPrefs => ({
  enabled: true, mode: "auto", rotation: ["clock"], rotate_minutes: 45, follow_game: true, notebook: true,
  sleep: "bonsai", city: { name: "Madrid", lat: 40, lon: -3 }, design: null, style: "editorial", styles: {},
  standby_face: "round", bonsai: { seed: 1, planted_at: 1000, base_minutes: 600 }, ...over,
} as unknown as EInkPrefs);

const state = (over: Partial<EInkState> = {}): EInkState => ({
  supported: true, bluetooth: "on", detected: true, remembered: true, rssi: -50, battery: 80, battery_at: 0,
  battery_source: "panel", battery_log: [], probe: "ready", busy_by: null, pending: null, last_push: null,
  writes: { last_hour: 0, last_day: 0 }, sleep_frame: true, shown: null, official_active: false,
  prefs: prefs(), ...over,
} as unknown as EInkState);

const START = new Date(2026, 11, 14, 12, 0, 0).getTime();
let stop: (() => void) | undefined;

/** Lets the engine run its next turn, with every promise it waits on settled. */
const turn = async (ms = 31_000) => {
  await vi.advanceTimersByTimeAsync(ms);
  await vi.advanceTimersByTimeAsync(0);
};

const scenes = () => api.push.mock.calls.map((call) => String((call as unknown as unknown[])[2] ?? ""));
const last = () => scenes()[scenes().length - 1] ?? "";
/** The engine counts idleness from the last key, pad or pointer; this is somebody being there. */
const touch = () => window.dispatchEvent(new Event("pointerdown"));

beforeEach(() => {
  vi.clearAllMocks();
  vi.useFakeTimers();
  vi.setSystemTime(START);
  api.state.mockResolvedValue(state());
  fonts.ready.mockResolvedValue(true);
});

afterEach(() => {
  stop?.();
  stop = undefined;
  vi.useRealTimers();
});

describe("a turn of the engine while something else is changing the panel", () => {
  it("drops the page it was drawing when the user shows one of their own", async () => {
    let release = (value: { ok: boolean; outcome: string }) => { void value; };
    api.push.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    stop = startEInkEngine();
    await turn(6000);
    expect(api.push, "the first turn sends the page it chose").toHaveBeenCalledTimes(1);

    // While that frame is on its way, something else takes the panel.
    repaintEInk();
    release({ ok: true, outcome: "queued" });
    await turn(0);

    // The page it was holding was never recorded as the one up there, so the next turn sends again.
    await turn();
    expect(api.push.mock.calls.length, "the lost turn did not claim the panel").toBeGreaterThan(1);
  });

  it("gives up on a turn that never ends and runs the next one", async () => {
    let release = (value: EInkState) => { void value; };
    // The first answer tells the engine the machine has a faceplate; the turn after it never comes.
    api.state.mockResolvedValueOnce(state());
    api.state.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    stop = startEInkEngine();
    await turn(6000);
    expect(api.push, "the turn is stuck on its first answer").not.toHaveBeenCalled();

    // The turn is given up on, and the next one is lined up as usual.
    await turn(61_000);
    await turn();
    expect(api.state.mock.calls.length, "another turn is running").toBeGreaterThan(1);
    expect(api.push, "and it reaches the panel").toHaveBeenCalled();
    release(state());
  });
});

describe("a page that was drawn without everything it needs", () => {
  it("waits a few turns for what is missing before it goes up anyway", async () => {
    fonts.ready.mockResolvedValue(false);
    stop = startEInkEngine();
    await turn(6000);
    expect(api.push, "not with the wrong type on it").not.toHaveBeenCalled();
    await turn();
    await turn();
    expect(api.push).not.toHaveBeenCalled();
    // A face that never arrives must not keep the panel empty for ever.
    await turn();
    expect(api.push, "after a few tries the page goes up as it is").toHaveBeenCalled();
  });

  it("sends it at once when everything arrived", async () => {
    stop = startEInkEngine();
    await turn(6000);
    expect(api.push).toHaveBeenCalledTimes(1);
  });
});

describe("the page the panel is left holding", () => {
  it("is the picture for the night once nobody has touched the machine for a while", async () => {
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "clock" }) }));
    stop = startEInkEngine();
    await turn(6000);
    touch();
    expect(last(), "the clock while somebody is there").toContain("clock");

    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "and the tree once nobody is").toContain("sleep");
  });

  it("goes back to the page when the machine turned out not to be sleeping", async () => {
    (globalThis as unknown as { settingsStore?: unknown }).settingsStore = {
      clientSettings: { system_idle_suspend_ac_sec: 300 },
    };
    // A page that does not go stale, so what comes back is the page itself.
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "bonsai" }) }));
    stop = startEInkEngine();
    await turn(6000);
    touch();
    expect(last()).toContain("bonsai");

    // Inside the window around Steam's own idle suspend: the picture for the night.
    vi.setSystemTime(START + 240_000);
    await turn();
    expect(last()).toContain("sleep");

    // Long past it and still awake (a download, music): the page comes back instead of the panel
    // keeping the picture for the night all evening.
    vi.setSystemTime(START + 20 * 60_000);
    await turn();
    expect(last()).toContain("bonsai");
    delete (globalThis as unknown as { settingsStore?: unknown }).settingsStore;
  });
});

describe("a machine that cannot have a faceplate", () => {
  it("is never listened to and never draws", async () => {
    api.state.mockResolvedValue(state({ supported: false }));
    const added = vi.spyOn(window, "addEventListener");
    stop = startEInkEngine();
    await turn(60_000);
    expect(api.state, "asked once, and that was all").toHaveBeenCalledTimes(1);
    expect(api.push).not.toHaveBeenCalled();
    expect(added.mock.calls.map(([name]) => name)).not.toContain("keydown");
    added.mockRestore();
  });
});

describe("a page the user puts up by hand", () => {
  it("stays up while a game runs and the panel is pinned to another page", async () => {
    // A game running takes the panel over, pinned page or not, unless the user just chose one.
    (globalThis as unknown as { SteamUIStore?: unknown }).SteamUIStore = { MainRunningAppID: 7 };
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "clock", follow_game: true }) }));
    stop = startEInkEngine();
    await turn(6000);
    expect(last(), "the game is what the panel shows by itself").toContain("game");

    await showOnPanel("steam", prefs({ mode: "clock" }));
    await turn();
    expect(last(), "and the page the user asked for stays up").toContain("steam");
    delete (globalThis as unknown as { SteamUIStore?: unknown }).SteamUIStore;
  });
});
