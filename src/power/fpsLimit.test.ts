import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  target: { state: null as any }, notify: () => {}, before: null as any, kept: [] as unknown[], keepWorks: true, profile: true,
  value: 0, writes: [] as unknown[], obeys: true,
}));
vi.mock("./powerTarget", () => ({
  getPowerTarget: () => mocks.target,
  watchPowerTarget: (listener: () => void) => { mocks.notify = listener; return () => {}; },
}));
vi.mock("./tabsApi", () => ({
  getSteamFpsBefore: async () => mocks.before,
  keepSteamFpsBefore: async (kept: unknown) => { mocks.kept.push(kept); return mocks.keepWorks; },
}));
vi.mock("../steam/performanceOwnership", () => ({
  asPanelWrite: (write: () => unknown) => write(), runSteamPerformanceTransaction: (run: () => Promise<unknown>) => run(),
}));
vi.mock("../steam/performanceDiagnostics", () => ({ recordSteamPerformanceDiagnostic: () => {} }));
vi.mock("../steam/performanceRuntime", () => ({ subscribeSteamPerformanceState: () => () => {}, readSteamPerformanceProfile: () => "global" }));
vi.mock("../steam/performanceSettingsRuntime", () => ({ createPerformanceSettingsDeps: () => ({ runningGameId: () => 7 }) }));
vi.mock("../steam/performanceSettings", () => ({
  matchesContext: () => mocks.profile,
  readFpsLimiter: () => ({
    value: mocks.value, options: [30, 40, 60], held: { fps_limit: mocks.value },
    write: async (fps: number) => { mocks.writes.push(fps); if (mocks.obeys) mocks.value = fps; },
    restore: async (held: { fps_limit: number }) => { mocks.writes.push(["restore", held.fps_limit]); mocks.value = held.fps_limit; },
  }),
}));

import { offeredLimit, startFpsLimit } from "./fpsLimit";

const choose = (limit: number | null, chosen = true) => { mocks.target.state = { fps: { chosen, limit } }; mocks.notify(); };
const settle = () => vi.advanceTimersByTimeAsync(0);

describe("fps limit", () => {
  let stop = () => {};
  beforeEach(() => {
    vi.useFakeTimers();
    Object.assign(mocks, { before: null, kept: [], keepWorks: true, profile: true, value: 60, writes: [], obeys: true, target: { state: null } });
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
    expect(mocks.kept).toEqual([{ fps_limit: 60 }]);
    expect(mocks.writes).toEqual([30]);
    choose(null, false); await settle();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mocks.writes).toEqual([30, ["restore", 60]]);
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
