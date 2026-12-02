// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  accessoryEvent: vi.fn(async (_kind: string, _payload: Record<string, unknown>) => true),
  getAccessoriesState: vi.fn(async () => ({ supported: true })),
  readRunningGame: vi.fn(),
  sendGameInfo: vi.fn(async (_appid: string, _live: number, _portrait?: string | null) => true),
  recordAmbientEvent: vi.fn(async (_kind: string, _detail: string) => true),
}));
vi.mock("../api", () => ({ accessoryEvent: mocks.accessoryEvent, getAccessoriesState: mocks.getAccessoriesState }));
vi.mock("../tdp/runningGame", () => ({ readRunningGame: mocks.readRunningGame }));
vi.mock("./gameInfo", () => ({ PORTRAIT_W: 36, sendGameInfo: mocks.sendGameInfo }));
vi.mock("../ambient/steam/rpc", () => ({ recordAmbientEvent: mocks.recordAmbientEvent }));

import { logoBox, startAccessoryArtWatcher } from "./gameArt";

describe("logoBox", () => {
  it("fits a wide logo to the panel width and centres it", () => {
    const box = logoBox(640, 160);
    expect(box.w).toBeCloseTo(64 * 0.9);
    expect(box.x).toBeCloseTo((64 - box.w) / 2);
    expect(box.y).toBeCloseTo((54 - box.h) / 2);
  });

  it("keeps a tall logo inside the height", () => {
    const box = logoBox(300, 400);
    expect(box.h).toBeCloseTo(54 * 0.6);
    expect(box.w).toBeLessThan(64);
  });
});

const ROOT = "https://steamloopback.host/assets";
const HASH = "35c4a38067592e934fbb389098eccb0d8a8de000";

describe("art watcher", () => {
  const requested: string[] = [];
  let serves: (url: string) => "ok" | "fail" | "hang";
  let stop: (() => void) | null = null;

  beforeEach(() => {
    vi.useFakeTimers();
    requested.length = 0;
    Object.values(mocks).forEach((mock) => mock.mockClear());
    mocks.readRunningGame.mockReturnValue({ appid: "1245620", liveAppid: 1245620, name: "Game" });
    class FakeImage {
      naturalWidth = 640;
      naturalHeight = 360;
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      set src(url: string) {
        if (!url) return;
        requested.push(url);
        const outcome = serves(url);
        if (outcome === "hang") return;
        queueMicrotask(() => (outcome === "ok" ? this.onload?.() : this.onerror?.()));
      }
    }
    vi.stubGlobal("Image", FakeImage);
    const ctx = { drawImage: vi.fn(), getImageData: (_x: number, _y: number, w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) }) };
    const create = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation(((tag: string) =>
      tag === "canvas" ? ({ width: 0, height: 0, getContext: () => ctx } as unknown as HTMLCanvasElement) : create(tag)) as typeof document.createElement);
    Object.assign(globalThis, {
      appStore: { GetAppOverviewByAppID: (id: number) => ({ appid: id }) },
      appDetailsStore: {
        GetHeroImagesForAppId: () => ({ rgHeroImages: [`https://shared.steamstatic.com/store_item_assets/steam/apps/1245620/${HASH}/library_hero.jpg`] }),
        GetLogoImagesForAppId: () => ({ rgLogoImages: [] }),
      },
    });
  });

  afterEach(() => {
    stop?.();
    stop = null;
    delete (globalThis as { appStore?: unknown }).appStore;
    delete (globalThis as { appDetailsStore?: unknown }).appDetailsStore;
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const run = async (ms = 0) => {
    stop = startAccessoryArtWatcher();
    await vi.advanceTimersByTimeAsync(ms);
  };

  it("composes the hero from its hashed path when the flat path is a 404", async () => {
    serves = (url) => (url.endsWith("/library_hero.jpg") && !url.includes(HASH) ? "fail" : "ok");
    await run();
    expect(requested).toContain(`${ROOT}/1245620/${HASH}/library_hero.jpg`);
    expect(mocks.accessoryEvent).toHaveBeenCalledWith("game_art", expect.objectContaining({ appid: "1245620" }));
    expect(requested).not.toContain(`${ROOT}/1245620/library_hero.jpg`);
  });

  it("asks for the portrait again while Steam has not cached it, then sends it", async () => {
    let portraitReady = false;
    serves = (url) => (/library_600x900|library_capsule/.test(url) && !portraitReady ? "fail" : "ok");
    await run();
    expect(mocks.sendGameInfo).toHaveBeenCalledTimes(1);
    expect(mocks.sendGameInfo.mock.calls[0][2]).toBeFalsy();
    portraitReady = true;
    await vi.advanceTimersByTimeAsync(3000);
    expect(mocks.sendGameInfo).toHaveBeenCalledTimes(2);
    expect(mocks.sendGameInfo.mock.calls[1][2]).toEqual(expect.any(String));
  });

  it("falls to the next candidate when an image load hangs", async () => {
    serves = (url) => (url.includes(HASH) ? "hang" : "ok");
    await run(5000);
    await vi.advanceTimersByTimeAsync(0);
    expect(requested).toContain(`${ROOT}/1245620/library_hero.jpg`);
    expect(mocks.accessoryEvent).toHaveBeenCalledWith("game_art", expect.objectContaining({ appid: "1245620" }));
  });

  it("journals once per session which art was used, naming no shortcut", async () => {
    serves = () => "ok";
    mocks.readRunningGame.mockReturnValue({ appid: "my-shortcut", liveAppid: 3000000000, name: "My Shortcut" });
    await run(9000);
    expect(mocks.recordAmbientEvent).toHaveBeenCalledTimes(1);
    const [kind, detail] = mocks.recordAmbientEvent.mock.calls[0];
    expect(kind).toBe("game_art");
    expect(JSON.parse(detail)).toMatchObject({ appid: "shortcut", art: "hero_logo", art_origin: "plain", portrait: "portrait" });
    expect(detail).not.toContain("Shortcut");
  });

  it("starts a new session when the running game switches without a gap", async () => {
    serves = () => "ok";
    await run(3000);
    expect(mocks.recordAmbientEvent).toHaveBeenCalledTimes(1);
    mocks.sendGameInfo.mockClear();
    mocks.readRunningGame.mockReturnValue({ appid: "2", liveAppid: 2, name: "B" });
    await vi.advanceTimersByTimeAsync(3000);
    expect(mocks.sendGameInfo).toHaveBeenCalledWith("2", 2, expect.any(String));
    expect(mocks.recordAmbientEvent).toHaveBeenCalledTimes(2);
    expect(JSON.parse(mocks.recordAmbientEvent.mock.calls[1][1])).toMatchObject({ appid: 2 });
  });

  it("stops reloading art after repeated delivery failures", async () => {
    serves = () => "ok";
    mocks.accessoryEvent.mockResolvedValue(false);
    await run(3000 * 12);
    expect(mocks.accessoryEvent).toHaveBeenCalledTimes(5);
    mocks.accessoryEvent.mockResolvedValue(true);
  });

  it("stops reloading the portrait after repeated game info failures", async () => {
    serves = () => "ok";
    mocks.sendGameInfo.mockResolvedValue(false);
    await run(3000 * 12);
    expect(mocks.sendGameInfo).toHaveBeenCalledTimes(5);
    mocks.sendGameInfo.mockResolvedValue(true);
  });
});
