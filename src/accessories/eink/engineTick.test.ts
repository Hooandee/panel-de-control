// @vitest-environment happy-dom
// What the engine does turn after turn, on a clock of our own: what it sends, what it refuses to
// send, and what it does when something else changes the panel while it is drawing.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EInkDesign, EInkPrefs, EInkState } from "../../api";

const api = vi.hoisted(() => ({
  state: vi.fn(), push: vi.fn(async () => ({ ok: true, outcome: "queued" })),
  setPrefs: vi.fn(async (_changes: Record<string, unknown>) => ({ ok: true })),
  sleepFrame: vi.fn(async () => ({ ok: true })), designs: vi.fn(async (): Promise<{ designs: unknown[] }> => ({ designs: [] })),
  weather: vi.fn(async () => ({ reading: { temp: 8, code: 2, day: false, high: 12, low: 3 }, pending: false })),
}));
const fonts = vi.hoisted(() => ({ ready: vi.fn(async () => true) }));
const sums = vi.hoisted(() => ({ digest: vi.fn(async (frame: Uint8Array) => `sum-${frame.length}`) }));
const paint = vi.hoisted(() => ({ page: vi.fn(), design: vi.fn() }));
const ambient = vi.hoisted(() => ({ playing: vi.fn(() => false) }));

vi.mock("../../api", () => ({
  getEInkState: api.state, getEInkWeather: api.weather, pushEInkFrame: api.push, setEInkPrefs: api.setPrefs,
  setEInkSleepFrame: api.sleepFrame, listEInkDesigns: api.designs,
}));
vi.mock("../../i18n", () => ({
  getCurrentLanguage: () => "es", registerCatalog: () => undefined, translateForLang: (_l: string, key: string) => key,
}));
vi.mock("../../system/uiDiagnostics", () => ({ recordUiDiagnostic: vi.fn() }));
vi.mock("../../ambient/steam/librarySources", () => ({ artCandidates: () => [{ url: "art.jpg" }] }));
vi.mock("../../ambient/ui/useAmbient", () => ({ ambientPlaying: ambient.playing }));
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
  digest: sums.digest,
  pack: (bits: Uint8Array) => bits,
  toBase64: () => "frame",
}));
vi.mock("./styles", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  paintPage: paint.page,
}));
vi.mock("./composer", () => ({ paintDesign: paint.design, designFonts: () => [] }));

type Engine = typeof import("./engine");
let engine: Engine;
let writes: typeof import("./state");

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

/** A promise this test settles by hand, to hold a turn exactly where it waits. */
function defer<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve = (value: T) => { void value; };
  const promise = new Promise<T>((settle) => { resolve = settle; });
  return { promise, resolve };
}

/** Lets the engine run its next turn, with every promise it waits on settled. */
const turn = async (ms = 31_000) => {
  await vi.advanceTimersByTimeAsync(ms);
  await vi.advanceTimersByTimeAsync(0);
};

const scenes = () => api.push.mock.calls.map((call) => String((call as unknown as unknown[])[2] ?? ""));
const last = () => scenes()[scenes().length - 1] ?? "";
/** The engine counts idleness from the last key, pad or pointer; this is somebody being there. */
const touch = () => window.dispatchEvent(new Event("pointerdown"));

beforeEach(async () => {
  vi.clearAllMocks();
  vi.useFakeTimers();
  vi.setSystemTime(START);
  api.state.mockResolvedValue(state());
  fonts.ready.mockResolvedValue(true);
  ambient.playing.mockReturnValue(false);
  sums.digest.mockImplementation(async (frame: Uint8Array) => `sum-${frame.length}`);
  // What the engine remembers of a session (a page put up by hand, the last key pressed) lives as
  // long as the module does: every test starts with one of its own.
  vi.resetModules();
  engine = await import("./engine");
  writes = await import("./state");
});

afterEach(() => {
  delete (globalThis as unknown as { settingsStore?: unknown }).settingsStore;
  stop?.();
  stop = undefined;
  vi.useRealTimers();
});

describe("a turn of the engine while something else is changing the panel", () => {
  it("never sends the page it was drawing once the user has shown one of their own", async () => {
    // The turn is held after it has drawn its page and before it would send it.
    const held = defer<string>();
    sums.digest.mockImplementationOnce(() => held.promise);
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.push, "it has drawn, and is about to send").not.toHaveBeenCalled();

    // The user shows a page of their own while that one is still in the engine's hands.
    await engine.showOnPanel("steam", prefs());
    expect(api.push).toHaveBeenCalledTimes(1);
    expect(last()).toContain("steam");

    // The turn that was overtaken finishes: nothing of it reaches the panel, and it does not store
    // a picture for the night on the way out either.
    held.resolve("sum-8");
    await turn(0);
    expect(api.push.mock.calls.length, "only what the user asked for went up").toBe(1);
    expect(api.sleepFrame, "and the rest of that turn was dropped too").not.toHaveBeenCalled();
  });

  it("gives up on a turn that never ends, and that turn no longer owns anything", async () => {
    // The first answer says the machine has a faceplate; the turn after it never comes back.
    const stuck = defer<EInkState>();
    api.state.mockResolvedValueOnce(state());
    api.state.mockImplementationOnce(() => stuck.promise);
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.state, "the turn is stuck on its first answer").toHaveBeenCalledTimes(2);
    expect(api.push).not.toHaveBeenCalled();

    // It is given up on and the next turn takes over, while the stuck one is still running.
    await turn(61_000);
    await turn();
    expect(api.push, "the turn that took over reaches the panel").toHaveBeenCalled();
    const sent = api.push.mock.calls.length;
    const turns = api.state.mock.calls.length;

    // The one that was given up on finishes at last: it must not send, and must not line up a turn
    // of its own on top of the one that is already running.
    const held = defer<EInkState>();
    api.state.mockImplementationOnce(() => held.promise);
    await turn();
    stuck.resolve(state());
    await turn(0);
    expect(api.push.mock.calls.length, "nothing of the lost turn reached the panel").toBe(sent);

    // While a turn is held, the lost one finishing does not start another.
    const asked = api.state.mock.calls.length;
    await turn();
    expect(api.state.mock.calls.length, "one turn at a time").toBe(asked);
    expect(api.state.mock.calls.length).toBeGreaterThan(turns);
    held.resolve(state());
    await turn(0);
  });
});

describe("an answer the engine is no longer waiting for", () => {
  it("cannot close down the engine that took over", async () => {
    // The backend was restarting when this turn asked, and answers long after it was given up on.
    const lost = defer<EInkState>();
    api.state.mockResolvedValueOnce(state());
    api.state.mockImplementationOnce(() => lost.promise);
    stop = engine.startEInkEngine();
    await turn(6000);
    await turn(61_000);
    await turn();
    const drawn = api.push.mock.calls.length;
    expect(drawn, "the turn that took over is drawing").toBeGreaterThan(0);

    lost.resolve(state({ supported: false }));
    await turn(0);
    await turn();
    expect(api.push.mock.calls.length, "and goes on drawing").toBeGreaterThan(drawn);
  });

  it("does not let a page the user showed cost the panel its picture for the night", async () => {
    const held = defer<{ ok: boolean; outcome: string }>();
    api.push.mockImplementationOnce(() => held.promise);
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.push, "the turn's frame is on its way").toHaveBeenCalledTimes(1);

    // The user shows a page of their own while that frame is in flight.
    await engine.showOnPanel("steam", prefs());
    held.resolve({ ok: true, outcome: "queued" });
    await turn(0);
    expect(api.sleepFrame, "the turn stopped where it was told to").not.toHaveBeenCalled();
  });

  it("gives up on a page of the user's that never goes out, instead of holding the engine for ever", async () => {
    const never = defer<{ ok: boolean; outcome: string }>();
    stop = engine.startEInkEngine();
    await turn(6000);
    const drawn = api.push.mock.calls.length;

    api.push.mockImplementationOnce(() => never.promise);
    const showing = engine.showOnPanel("steam", prefs());
    await turn(0);
    await turn();
    expect(api.push.mock.calls.length, "the engine waits while it is on its way").toBe(drawn + 1);

    // It never comes back: after its bound the engine is let go of and carries on by itself.
    await vi.advanceTimersByTimeAsync(31_000);
    expect(await showing).toBe("failed");
    await turn();
    expect(api.push.mock.calls.length, "the engine is drawing again").toBeGreaterThan(drawn + 1);

    // And what it has to say when it finally answers changes nothing.
    const after = api.push.mock.calls.length;
    never.resolve({ ok: true, outcome: "queued" });
    await turn(0);
    expect(api.push.mock.calls.length).toBe(after);
  });

  it("never sends a page of the user's whose drawing outlasted its bound", async () => {
    const slow = defer<boolean>();
    stop = engine.startEInkEngine();
    await turn(6000);

    fonts.ready.mockImplementationOnce(() => slow.promise);
    const showing = engine.showOnPanel("steam", prefs());
    await vi.advanceTimersByTimeAsync(31_000);
    expect(await showing).toBe("failed");
    await turn();

    const sent = api.push.mock.calls.length;
    slow.resolve(true);
    await turn(0);
    expect(api.push.mock.calls.length, "the late drawing is dropped").toBe(sent);
  });

  it("is still theirs after the plugin is loaded again", async () => {
    // The engine starts with no memory of the session; the backend remembers what it last sent.
    api.state.mockResolvedValue(state({
      prefs: prefs({ mode: "auto", rotation: ["clock"] }),
      last_push: { at: (START - 60_000) / 1000, ok: true, kind: "user", fast: true, scene: "steam@swiss" },
    }));
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(last(), "the page they put up holds the rest of its turn").toContain("steam");
  });

  it("is not cancelled by the engine forgetting what is on the panel", async () => {
    // Throwing a design away while a page of theirs is still being drawn: the engine forgets what
    // it believes is up there, which is not a reason to drop what the user asked for.
    const drawing = defer<boolean>();
    stop = engine.startEInkEngine();
    await turn(6000);
    const sent = api.push.mock.calls.length;
    fonts.ready.mockImplementationOnce(() => drawing.promise);
    const showing = engine.showOnPanel("steam", prefs());
    await turn(0);

    engine.repaintEInk();
    drawing.resolve(true);
    expect(await showing, "the page they asked for was not given up on").toBe("queued");
    expect(api.push.mock.calls.length, "and it reached the panel").toBe(sent + 1);

    // And it still holds its turn: the engine does not take the panel back.
    await turn();
    expect(last()).toContain("steam");
  });

  it("stays on the panel when the answer comes back after its bound", async () => {
    const slow = defer<{ ok: boolean; outcome: string }>();
    stop = engine.startEInkEngine();
    await turn(6000);
    api.push.mockImplementationOnce(() => slow.promise);
    const showing = engine.showOnPanel("steam", prefs());
    await vi.advanceTimersByTimeAsync(31_000);
    expect(await showing, "nothing is promised about a frame still in flight").toBe("failed");

    // The backend took it after all: it is on the panel, so it is theirs for its turn.
    slow.resolve({ ok: true, outcome: "queued" });
    await turn(0);
    await turn();
    expect(last(), "the engine does not draw over it").toContain("steam");
  });

  it("holds the engine back while a page the user asked for is on its way", async () => {
    const theirs = defer<{ ok: boolean; outcome: string }>();
    stop = engine.startEInkEngine();
    await turn(6000);
    const drawn = api.push.mock.calls.length;

    api.push.mockImplementationOnce(() => theirs.promise);
    const showing = engine.showOnPanel("steam", prefs());
    await turn(0);
    await turn();
    expect(api.push.mock.calls.length, "nothing automatic goes out over it").toBe(drawn + 1);

    theirs.resolve({ ok: true, outcome: "queued" });
    await showing;
  });
});

describe("the tree the panel grows", () => {
  it("is measured through the same queue as every other setting", async () => {
    const held = defer<{ ok: boolean }>();
    api.setPrefs.mockImplementationOnce(() => held.promise as Promise<never>);
    api.state.mockResolvedValue(state({ prefs: prefs({ bonsai: { seed: 1, planted_at: 1000, base_minutes: null } }) }));

    // Something else is being written when the engine first finds the library.
    const first = writes.writePrefs({ enabled: true });
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.setPrefs, "the measure waits its turn").toHaveBeenCalledTimes(1);

    held.resolve({ ok: true });
    await first;
    await turn(0);
    expect(api.setPrefs.mock.calls.map(([changes]) => changes))
      .toEqual([{ enabled: true }, { bonsai: { base_minutes: 1200 } }]);
  });
});

describe("a page that was drawn without everything it needs", () => {
  it("waits a few turns for what is missing before it goes up anyway", async () => {
    fonts.ready.mockResolvedValue(false);
    stop = engine.startEInkEngine();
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
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.push).toHaveBeenCalledTimes(1);
  });

  it("starts the count over when the page is drawn from something else", async () => {
    // The same page, but with another city on it: it is not the drawing that kept failing.
    fonts.ready.mockResolvedValue(false);
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "weather" }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    await turn();
    await turn();
    expect(api.push).not.toHaveBeenCalled();

    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "weather", city: { name: "Vigo", detail: "", lat: 42, lon: -8 } }) }));
    await turn();
    expect(api.push, "the new page gets its own few tries").not.toHaveBeenCalled();
    await turn();
    await turn();
    await turn();
    expect(api.push).toHaveBeenCalled();
  });

  it("draws it again later instead of leaving it standing until its slot turns", async () => {
    // The backend answers with the frame it was given, as it does on the machine.
    let shown: string | null = null;
    api.push.mockImplementation(async () => { shown = "sum-8"; return { ok: true, outcome: "queued" }; });
    api.state.mockImplementation(async () => state({ prefs: prefs({ mode: "newspaper" }), shown }));
    fonts.ready.mockResolvedValue(false);
    stop = engine.startEInkEngine();
    for (let tries = 0; tries < 4; tries++) await turn(tries ? 31_000 : 6000);
    expect(api.push, "it goes up short of what it is made of").toHaveBeenCalledTimes(1);

    // The paper is pinned, so its slot lasts six hours: what gets it drawn again is that it was
    // never settled. It is left alone for a few minutes first.
    const drawn = paint.page.mock.calls.length;
    await turn(31_000);
    expect(paint.page.mock.calls.length, "and is left alone in the meantime").toBe(drawn);
    await turn(6 * 60_000);
    expect(paint.page.mock.calls.length, "the paper does not stand there until the evening").toBeGreaterThan(drawn);
  });

  it("counts the tries of the page it is drawing, not of the engine", async () => {
    // A clock turns its minute every turn, so its key changes while the page itself does not. The
    // count has to follow the page, or a source that keeps failing would never time out.
    fonts.ready.mockResolvedValue(false);
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "clock" }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    for (let minute = 1; minute <= 3; minute++) {
      vi.setSystemTime(START + minute * 61_000);
      await turn();
    }
    expect(api.push, "the fourth try goes up although every turn fell in a new minute").toHaveBeenCalled();
  });
});

describe("the page the panel is left holding", () => {
  /** A machine that does suspend by itself, with the moment it would do it far from these turns. */
  const sleepsByItself = (seconds = 3600) => {
    (globalThis as unknown as { settingsStore?: unknown }).settingsStore = {
      clientSettings: { system_idle_suspend_ac_sec: seconds },
    };
  };

  it("is the picture for the night once nobody has touched the machine for a while", async () => {
    sleepsByItself();
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["clock"] }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    expect(last(), "the clock while somebody is there").toContain("clock");

    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "and the tree once nobody is").toContain("sleep");
  });

  it("is the page itself on a machine that never sleeps by itself", async () => {
    // Steam's idle suspend turned off: nothing is going to take the panel away, so a clock on a
    // desk goes on being a clock.
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["clock"] }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "the clock stays").toContain("clock");
  });

  it("is the page the user pinned, stale or not", async () => {
    sleepsByItself();
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "clock" }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "they asked for a clock: they get a clock").toContain("clock");
  });

  it("stays as it is while the user's own page still has its turn", async () => {
    sleepsByItself();
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["clock"] }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    await engine.showOnPanel("clock", prefs({ mode: "auto" }));

    // Nobody around, but the page they asked for still holds its turn: it is not taken from them.
    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "no picture for the night over their page").toContain("clock");
  });

  it("stays as it is while something is playing", async () => {
    sleepsByItself();
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["clock"] }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    // Steam's own video, or Panel's music: a media element that is sounding is somebody being there.
    const song = window.document.createElement("audio");
    Object.defineProperties(song, {
      paused: { value: false }, ended: { value: false }, readyState: { value: 4 },
    });
    window.document.body.appendChild(song);

    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "the clock, not the tree").toContain("clock");
    song.remove();

    vi.setSystemTime(START + 32 * 60_000);
    await turn();
    expect(last(), "and the tree once the music stops").toContain("sleep");
  });

  it("stays as it is while Panel's own player is sounding, which the page cannot see", async () => {
    sleepsByItself();
    ambient.playing.mockReturnValue(true);
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["clock"] }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();

    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "its audio never joins the page, so it has to be asked").toContain("clock");

    ambient.playing.mockReturnValue(false);
    vi.setSystemTime(START + 32 * 60_000);
    await turn();
    expect(last()).toContain("sleep");
  });

  it("counts a design with an hour on it as a page that goes stale", async () => {
    sleepsByItself();
    const design = { id: "a1b2c3d4", name: "mine", blocks: [{ type: "clock", x: 0, y: 0, w: 8, h: 4 }] } as unknown as EInkDesign;
    api.designs.mockResolvedValue({ designs: [design] });
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "auto", rotation: ["composer"], design: design.id }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    touch();
    expect(last()).toContain("composer");

    vi.setSystemTime(START + 16 * 60_000);
    await turn();
    expect(last(), "a design that tells the time is not left on the panel either").toContain("sleep");
  });

  it("goes back to the page when the machine turned out not to be sleeping", async () => {
    (globalThis as unknown as { settingsStore?: unknown }).settingsStore = {
      clientSettings: { system_idle_suspend_ac_sec: 300 },
    };
    // A page that does not go stale, so what comes back is the page itself.
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "bonsai" }) }));
    stop = engine.startEInkEngine();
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
    stop = engine.startEInkEngine();
    await turn(60_000);
    expect(api.state, "asked once, and that was all").toHaveBeenCalledTimes(1);
    expect(api.push).not.toHaveBeenCalled();
    expect(added.mock.calls.map(([name]) => name)).not.toContain("keydown");
    added.mockRestore();
  });

  it("keeps asking while the backend has not answered, and starts when it does", async () => {
    // The first question never comes back, the second fails, the third says yes.
    api.state.mockImplementationOnce(() => defer<EInkState>().promise);
    api.state.mockRejectedValueOnce(new Error("backend starting"));
    stop = engine.startEInkEngine();
    await turn(1000);
    expect(api.state, "one question in flight, bounded").toHaveBeenCalledTimes(1);

    // The bound passes: it waits before asking again rather than asking on the spot.
    await turn(15_100);
    expect(api.state, "a question that timed out waits its turn like one that failed").toHaveBeenCalledTimes(1);
    await turn(3100);
    expect(api.state).toHaveBeenCalledTimes(2);

    await turn(70_000);
    expect(api.push, "and once the answer is yes the panel is drawn").toHaveBeenCalled();
  });

  it("stops listening if the faceplate stops being supported", async () => {
    const removed = vi.spyOn(window, "removeEventListener");
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(api.push).toHaveBeenCalled();

    api.state.mockResolvedValue(state({ supported: false }));
    await turn();
    expect(removed.mock.calls.map(([name]) => name), "the keyboard is let go of too").toContain("keydown");
    const asked = api.state.mock.calls.length;
    await turn(120_000);
    expect(api.state.mock.calls.length, "and no turn runs after that").toBe(asked);
    removed.mockRestore();
  });
});

describe("a page the user puts up by hand", () => {
  it("stays up while a game runs and the panel is pinned to another page", async () => {
    // A game running takes the panel over, pinned page or not, unless the user just chose one.
    (globalThis as unknown as { SteamUIStore?: unknown }).SteamUIStore = { MainRunningAppID: 7 };
    api.state.mockResolvedValue(state({ prefs: prefs({ mode: "clock", follow_game: true }) }));
    stop = engine.startEInkEngine();
    await turn(6000);
    expect(last(), "the game is what the panel shows by itself").toContain("game");

    await engine.showOnPanel("steam", prefs({ mode: "clock" }));
    await turn();
    expect(last(), "and the page the user asked for stays up").toContain("steam");
    delete (globalThis as unknown as { SteamUIStore?: unknown }).SteamUIStore;
  });
});
