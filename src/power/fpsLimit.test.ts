import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  target: { state: null as any }, notify: () => {}, before: null as any, kept: [] as unknown[], keepWorks: true, profile: true,
  value: 0, writes: [] as unknown[], obeys: true, screen: "fps_limit", game: "7", halfway: () => {},
  held: null as null | Record<string, number | boolean>,
}));
vi.mock("./powerTarget", () => ({
  getPowerTarget: () => mocks.target,
  watchPowerTarget: (listener: () => void) => { mocks.notify = listener; return () => {}; },
}));
vi.mock("./tabsApi", () => ({
  getSteamFpsBefore: async () => mocks.before,
  setFpsLimit: async () => mocks.target.state,
  keepSteamFpsBefore: async (kept: unknown) => { mocks.kept.push(kept); return mocks.keepWorks; },
}));
vi.mock("../steam/performanceOwnership", () => ({
  asPanelWrite: (write: () => unknown) => write(), runSteamPerformanceTransaction: (run: () => Promise<unknown>) => run(),
}));
vi.mock("../tdp/runningGame", () => ({ readRunningGame: () => ({ appid: mocks.game }) }));
vi.mock("../steam/performanceDiagnostics", () => ({ recordSteamPerformanceDiagnostic: () => {} }));
vi.mock("../steam/performanceRuntime", () => ({ subscribeSteamPerformanceState: () => () => {}, readSteamPerformanceProfile: () => "global" }));
vi.mock("../steam/performanceSettingsRuntime", () => ({ createPerformanceSettingsDeps: () => ({ runningGameId: () => 7 }) }));
vi.mock("../steam/performanceSettings", () => ({
  matchesContext: () => mocks.profile,
  readFpsLimiter: () => (mocks.held ? {
    value: mocks.held.free ? 0 : mocks.held.fps, options: [30, 40, 45, 60], held: { ...mocks.held },
    settingsFor: (fps: number) => (fps === 0 ? { free: true } : { fps, free: false }),
    write: async (settings: Record<string, number | boolean>) => { if (mocks.obeys) Object.assign(mocks.held!, settings); return true; },
  } : {
    value: mocks.value, options: [30, 40, 60], held: { [mocks.screen]: mocks.value },
    settingsFor: (fps: number) => ({ [mocks.screen]: fps }),
    write: async (settings: Record<string, number>, still: () => boolean) => {
      mocks.halfway();
      if (!still()) return false;
      const fps = settings[mocks.screen];
      mocks.writes.push(fps);
      if (mocks.obeys) mocks.value = fps;
      return true;
    },
  }),
}));

import { chooseFps, offeredLimit, startFpsLimit } from "./fpsLimit";

const choose = (limit: number | null, chosen = true) => { mocks.target.state = { appid: "7", fps: { chosen, limit } }; mocks.notify(); };
const settle = () => vi.advanceTimersByTimeAsync(0);

describe("fps limit", () => {
  let stop = () => {};
  beforeEach(() => {
    vi.useFakeTimers();
    Object.assign(mocks, { before: null, kept: [], keepWorks: true, profile: true, value: 60, writes: [], obeys: true, screen: "fps_limit", game: "7", halfway: () => {}, held: null, target: { state: null } });
    stop = startFpsLimit();
  });
  afterEach(() => { stop(); vi.useRealTimers(); });

  it("never goes above the limit asked for unless there is nothing lower", () => {
    expect([0, 45, 60, 20].map((fps) => offeredLimit(fps, [30, 40, 60]))).toEqual([0, 40, 60, 30]);
  });

  it("does nothing until a limit is chosen", async () => {
    choose(null, false);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(mocks.writes).toEqual([]);
    expect(mocks.kept).toEqual([]);
  });

  it("keeps Steam's own limit first, writes once and gives it back", async () => {
    choose(30); await settle();
    expect(mocks.kept).toEqual([{ fps_limit: { before: { fps_limit: 60 }, written: { fps_limit: 30 }, from: { fps_limit: 60 } } }]);
    expect(mocks.writes).toEqual([30]);
    choose(null, false); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.writes).toEqual([30, 60]);
    expect(mocks.kept[mocks.kept.length - 1]).toBeNull();
  });

  it("writes nothing when Steam's limit could not be kept", async () => {
    mocks.keepWorks = false;
    choose(30); await settle();
    expect(mocks.writes).toEqual([]);
  });

  it("leaves a limit moved in Steam alone until something changes here", async () => {
    choose(30); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    mocks.value = 60;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(mocks.writes).toEqual([30]);
    choose(40); await settle();
    expect(mocks.writes).toEqual([30, 40]);
  });

  it("gives back only what Steam still has as Panel left it", async () => {
    choose(30); await settle();
    mocks.value = 40;
    choose(null, false); await settle();
    expect(mocks.writes).toEqual([30]);
    expect(mocks.kept[mocks.kept.length - 1]).toBeNull();
  });

  it("gives each screen its own limit back when that screen is there", async () => {
    choose(30); await settle();
    Object.assign(mocks, { screen: "fps_limit_external", value: 40 });
    choose(30); await settle();
    choose(null, false); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.value).toBe(40);
    expect(mocks.kept[mocks.kept.length - 1]).toMatchObject({ fps_limit: { before: { fps_limit: 60 }, written: { fps_limit: 30 } } });
    const saves = mocks.kept.length;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(mocks.kept).toHaveLength(saves);
    Object.assign(mocks, { screen: "fps_limit", value: 30 });
    await vi.advanceTimersByTimeAsync(4_000);
    expect(mocks.value).toBe(60);
    expect(mocks.kept[mocks.kept.length - 1]).toBeNull();
  });

  it("never gives a game the limit of the one before", async () => {
    mocks.game = "8";
    choose(30); await settle();
    expect(mocks.writes).toEqual([]);
  });

  it("gives Steam's own limit back after a change Steam did not take", async () => {
    choose(30); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    mocks.obeys = false;
    choose(40);
    await vi.advanceTimersByTimeAsync(10_000);
    mocks.obeys = true;
    choose(null, false); await settle();
    expect(mocks.value).toBe(60);
  });

  it("keeps the limit chosen in Steam when it only had it switched off before", async () => {
    mocks.held = { fps: 120, free: true };
    choose(30); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.held).toEqual({ fps: 30, free: false });
    Object.assign(mocks.held, { fps: 45 });
    choose(null, false); await settle();
    expect(mocks.held).toEqual({ fps: 45, free: false });
  });

  it("tells what was picked in Steam from a change of its own that is halfway", async () => {
    mocks.held = { fps: 60, free: true };
    choose(30); await settle();
    Object.assign(mocks.held, { free: false, fps: 60 });
    choose(null, false); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.held).toEqual({ free: false, fps: 60 });
  });

  it("does not take a limit picked in Steam for its own way back", async () => {
    mocks.held = { fps: 60, free: false };
    choose(30); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    choose(0); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.held).toEqual({ fps: 30, free: true });
    mocks.obeys = false;
    choose(null, false); await settle();
    Object.assign(mocks.held!, { fps: 30, free: false });
    mocks.obeys = true;
    await vi.advanceTimersByTimeAsync(4_000);
    expect(mocks.held).toEqual({ fps: 30, free: false });
  });

  it("writes the same limit again when it is picked again", async () => {
    choose(30); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    mocks.value = 60;
    await vi.advanceTimersByTimeAsync(10_000);
    mocks.target.state = { ...mocks.target.state, ruling: "charger" };
    await chooseFps("battery", 30, null);
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.value).toBe(60);
    await chooseFps("charger", 30, null);
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.value).toBe(30);
  });

  it("stops when the game's own Steam profile comes on halfway", async () => {
    mocks.halfway = () => { mocks.profile = false; };
    choose(30); await settle();
    expect(mocks.writes).toEqual([]);
  });

  it("gives up after a few tries and never writes in a game's own profile", async () => {
    mocks.obeys = false;
    choose(30);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(mocks.writes).toEqual([30, 30, 30]);
    mocks.profile = false;
    choose(40);
    await vi.advanceTimersByTimeAsync(5_000);
    expect(mocks.writes).toHaveLength(3);
  });
});
