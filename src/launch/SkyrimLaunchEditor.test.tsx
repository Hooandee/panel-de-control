// @vitest-environment happy-dom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useLaunchEditor } from "./useLaunchEditor";
import { writeLaunchOptions, type GameEntry } from "./steamApi";

const skseLaunch = vi.hoisted(() => 'bash -c \'exec "${@/SkyrimSELauncher.exe/skse64_loader.exe}"\' -- %command%');

vi.mock("./steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: skseLaunch, compatName: "", compatDisplay: "" })),
  writeLaunchOptions: vi.fn(() => true),
}));
vi.mock("../api", () => ({ getLaunchUsage: vi.fn(async () => ({})), bumpLaunchUsage: vi.fn(async () => undefined) }));
vi.mock("@decky/api", () => ({ toaster: { toast: vi.fn() } }));
vi.mock("../i18n", () => ({ translate: (key: string) => key }));
afterEach(() => { cleanup(); vi.useRealTimers(); vi.clearAllMocks(); });

it.each([489830, 292030])("edits a literal SKSE launch only for the Skyrim Steam app (%i)", async liveAppid => {
  vi.useFakeTimers();
  const game: GameEntry = {
    liveAppid, stableKey: String(liveAppid), instanceKey: String(liveAppid), name: "Game",
    isNonSteam: false, coverUrls: [], lastPlayed: 0, playtime: 0,
  };
  const { result } = renderHook(() => useLaunchEditor(game));
  await act(async () => {});
  expect(result.current.malformed).toBe(liveAppid !== 489830);
  expect(writeLaunchOptions).not.toHaveBeenCalled();
  if (liveAppid === 489830) {
    act(() => result.current.set("mangohud", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(510); });
    expect(writeLaunchOptions).toHaveBeenCalledWith(liveAppid, "mangohud " + skseLaunch, false, true);
    expect(result.current.malformed).toBe(false);
  }
});
