import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ Router: {} }));

import { createGameSessionPort } from "./gameSessions";

describe("game session port", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    delete (globalThis as { SteamClient?: unknown }).SteamClient;
  });

  it("notifies once per game change after a lifetime event", () => {
    vi.useFakeTimers();
    let handler: (() => void) | undefined;
    const unregister = vi.fn();
    (globalThis as { SteamClient?: unknown }).SteamClient = {
      GameSessions: { RegisterForAppLifetimeNotifications: (cb: () => void) => { handler = cb; return { unregister }; } },
    };
    let game: { appid: string; liveAppid: number; name: string } | null = null;
    const seen: (string | null)[] = [];
    const stop = createGameSessionPort(() => game).subscribe((g) => seen.push(g?.appid ?? null));
    game = { appid: "730", liveAppid: 730, name: "CS2" };
    handler?.();
    handler?.();
    vi.advanceTimersByTime(500);
    game = null;
    handler?.();
    vi.advanceTimersByTime(500);
    expect(seen).toEqual(["730", null]);
    stop();
    expect(unregister).toHaveBeenCalled();
  });

  it("reports a new live id even when the shortcut keeps the same profile key", () => {
    vi.useFakeTimers();
    let game = { appid: "shortcut:test", liveAppid: 2000000001, name: "Test" };
    const seen: number[] = [];
    const stop = createGameSessionPort(() => game).subscribe((g) => { if (g) seen.push(g.liveAppid); });
    game = { ...game, liveAppid: 2000000002 };
    vi.advanceTimersByTime(10000);
    expect(seen).toEqual([2000000002]);
    stop();
  });

  it("reports a new session when the same game restarts before the router settles", () => {
    vi.useFakeTimers();
    let notify!: (event: { unAppID: number; bRunning: boolean }) => void;
    vi.stubGlobal("SteamClient", { GameSessions: {
      RegisterForAppLifetimeNotifications: (cb: typeof notify) => { notify = cb; },
    } });
    const game = { appid: "730", liveAppid: 730, name: "CS2" };
    const seen: (number | null)[] = [];
    const stop = createGameSessionPort(() => game).subscribe((g) => seen.push(g?.liveAppid ?? null));
    notify({ unAppID: 999, bRunning: false });
    vi.advanceTimersByTime(500);
    expect(seen).toEqual([]);
    notify({ unAppID: 730, bRunning: false });
    notify({ unAppID: 730, bRunning: true });
    vi.advanceTimersByTime(500);
    expect(seen).toEqual([730]);
    stop();
  });

  it("falls back to polling without Steam events", () => {
    vi.useFakeTimers();
    let game: { appid: string; liveAppid: number; name: string } | null = null;
    const seen: (string | null)[] = [];
    const stop = createGameSessionPort(() => game).subscribe((g) => seen.push(g?.appid ?? null));
    game = { appid: "1", liveAppid: 1, name: "x" };
    vi.advanceTimersByTime(5000);
    expect(seen).toEqual(["1"]);
    stop();
  });
});
