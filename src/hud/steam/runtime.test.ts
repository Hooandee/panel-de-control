import { describe, expect, it, vi } from "vitest";

import type { HudState } from "../core/types";
import { HudRuntime, type HudRpcPort } from "./runtime";
import { HudStream } from "./stream";

const state: HudState = { settings: { version: 1, enabled: true, mode: "v2", active: "gallery:cristal", rateHz: 2, layouts: {} }, capabilities: {}, fpsSource: "gamescope" };

function build(overrides: Partial<HudRpcPort> & { watch?: () => Promise<boolean> } = {}) {
  let onGame: (game: unknown) => void = () => undefined;
  const unlisten = vi.fn();
  const watch = vi.fn(overrides.watch ?? (async () => true));
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: (listener) => { onGame = listener as never; return () => undefined; } },
    stream: new HudStream({ listen: () => unlisten, watch }),
    rpc: { getState: overrides.getState ?? (async () => state), save: overrides.save ?? (async (next) => next) },
  });
  return { runtime, watch, unlisten, startGame: (game: unknown) => onGame(game) };
}

describe("HudRuntime", () => {
  it("keeps the confirmed shortcut when both saving and reading back fail", async () => {
    const offline = vi.fn().mockRejectedValue(new Error("offline"));
    const { runtime } = build({ getState: offline, save: offline });
    runtime.adopt({ ...state, settings: { ...state.settings, shortcut: "Pad:L4+R4" } });
    expect(await runtime.setShortcut("F10")).toBe(false);
    expect(runtime.snapshot().state?.settings.shortcut).toBe("Pad:L4+R4");
  });

  it("switches backend sampling off on start and exposes the first load", async () => {
    const { runtime, watch } = build();
    runtime.start();
    expect(watch).toHaveBeenCalledWith(false, [], null);
    await runtime.whenLoaded();
    expect(runtime.snapshot().state).toEqual(state);
  });

  it("waits for the backend to stop watching before the stream goes away", async () => {
    let release!: (ok: boolean) => void;
    const { runtime, unlisten, watch } = build();
    runtime.start();
    await runtime.stream.watch(true, ["fps"], null);
    watch.mockImplementation(() => new Promise<boolean>((resolve) => { release = resolve; }));
    const stopped = runtime.stop();
    expect(watch).toHaveBeenLastCalledWith(false, [], null);
    expect(unlisten).not.toHaveBeenCalled();
    release(true);
    await stopped;
    expect(unlisten).toHaveBeenCalledOnce();
  });

  it("reports a failed first load and clears it once the state arrives", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const getState = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(state);
    const { runtime } = build({ getState });
    await runtime.reload();
    expect(runtime.snapshot()).toMatchObject({ state: null, loadFailed: true });
    await runtime.reload();
    expect(runtime.snapshot()).toMatchObject({ state, loadFailed: false });
  });

  it("retries a failed first load with backoff and stops when unloaded", async () => {
    vi.useFakeTimers();
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const getState = vi.fn().mockRejectedValueOnce(new Error("offline")).mockRejectedValueOnce(new Error("offline")).mockResolvedValue(state);
    const { runtime } = build({ getState });
    runtime.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(runtime.snapshot().loadFailed).toBe(true);
    await vi.advanceTimersByTimeAsync(3000);
    expect(getState).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(10000);
    expect(runtime.snapshot()).toMatchObject({ state, loadFailed: false });
    vi.useRealTimers();
  });

  it("does not retry after stop", async () => {
    vi.useFakeTimers();
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const getState = vi.fn().mockRejectedValue(new Error("offline"));
    const { runtime } = build({ getState });
    runtime.start();
    await vi.advanceTimersByTimeAsync(0);
    await runtime.stop();
    await vi.advanceTimersByTimeAsync(60000);
    expect(getState).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it("shows a hidden HUD on the next session of the same game", async () => {
    const saved = { ...state, settings: { ...state.settings, shortcut: "F10" } };
    const { runtime, startGame } = build({ getState: async () => saved });
    const game = { appid: "7", liveAppid: 7, name: "test" };
    runtime.start();
    await runtime.whenLoaded();
    startGame(game);
    runtime.toggleShortcut(7);
    expect(runtime.snapshot().hiddenByShortcut).toBe(true);
    startGame(game);
    expect(runtime.snapshot().hiddenByShortcut).toBe(false);
    await runtime.stop();
  });

  it("refreshes capabilities when a game starts without touching the settings being saved", async () => {
    const fresh: HudState = { ...state, capabilities: { fps: true } as never, fpsSource: "gamescope" };
    const getState = vi.fn().mockResolvedValueOnce(state).mockResolvedValue(fresh);
    const { runtime, startGame } = build({ getState });
    runtime.start();
    await runtime.whenLoaded();
    const edited = { ...state.settings, rateHz: 4 as const };
    void runtime.save(edited);
    startGame({ appid: "7", liveAppid: 7, name: "x" });
    await vi.waitFor(() => expect(runtime.snapshot().state?.capabilities).toEqual({ fps: true }));
    expect(runtime.snapshot().state?.settings.rateHz).toBe(4);
  });
});
