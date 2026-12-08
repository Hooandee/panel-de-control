import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getHudState: vi.fn(),
  visible: vi.fn(async () => ({})),
  hidden: vi.fn(async () => ({})),
  mode: "v2" as "v2" | "classic",
  loaded: false,
  release: null as (() => void) | null,
}));

vi.mock("../api", () => ({ getHudState: mocks.getHudState }));
vi.mock("./steamOverlay", () => ({ steamOverlay: { ensureFullHudVisible: mocks.visible, ensureHudHidden: mocks.hidden } }));
vi.mock("../hud/ui/useHudRuntime", () => ({
  getHudRuntime: () => ({
    whenLoaded: () => new Promise<void>((resolve) => { mocks.release = () => { mocks.loaded = true; resolve(); }; if (mocks.loaded) resolve(); }),
    snapshot: () => ({ state: mocks.loaded ? { settings: { mode: mocks.mode } } : null }),
  }),
}));

import { noteHudScope, resetHudGameSyncForTest, syncSteamOverlayForGame } from "./hudGameSync";

describe("syncSteamOverlayForGame with HUD v2 selected", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.loaded = true;
    resetHudGameSyncForTest();
  });

  it("never raises or lowers Steam's level, even for a game with its own classic profile", async () => {
    mocks.mode = "v2";
    noteHudScope(true);
    mocks.getHudState.mockResolvedValue({ model: { enabled: true }, followsGlobal: false });
    await syncSteamOverlayForGame();
    expect(mocks.visible).not.toHaveBeenCalled();
    expect(mocks.hidden).not.toHaveBeenCalled();
  });

  it("still follows the game's HUD in classic mode", async () => {
    mocks.mode = "classic";
    mocks.getHudState.mockResolvedValue({ model: { enabled: true }, followsGlobal: false });
    await syncSteamOverlayForGame();
    expect(mocks.visible).toHaveBeenCalledTimes(1);
  });
});

describe("syncSteamOverlayForGame before the HUD settings have loaded", () => {
  it("waits for the mode instead of treating it as classic", async () => {
    mocks.mode = "v2";
    mocks.loaded = false;
    resetHudGameSyncForTest();
    noteHudScope(true);
    mocks.getHudState.mockResolvedValue({ model: { enabled: true }, followsGlobal: false });
    const pending = syncSteamOverlayForGame();
    await Promise.resolve();
    expect(mocks.getHudState).not.toHaveBeenCalled();
    mocks.release!();
    await pending;
    expect(mocks.visible).not.toHaveBeenCalled();
  });
});
