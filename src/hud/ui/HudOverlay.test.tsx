// @vitest-environment happy-dom
import { act, cleanup, render } from "@testing-library/react";
import { Profiler, useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GALLERY } from "../core/gallery";
import type { HudSettings, HudSnapshot } from "../core/types";
import { HudRuntime } from "../steam/runtime";
import { HudStream } from "../steam/stream";
import { HudOverlay } from "./HudOverlay";
import { setHudRuntime } from "./useHudRuntime";

const platform = vi.hoisted(() => ({ composition: null as number | null, canDraw: true }));

vi.mock("@decky/ui", () => ({ findSP: () => window }));
vi.mock("../../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string) => key }) }));
vi.mock("../../platform/overGameComposition", () => ({
  UIComposition: { Notification: 1, Overlay: 2 },
  canDrawOverGames: () => platform.canDraw,
  OverGameComposition: ({ level }: { level: number }) => {
    useEffect(() => {
      platform.composition = level;
      return () => { platform.composition = null; };
    }, [level]);
    return null;
  },
}));

const settings = (overrides: Partial<HudSettings> = {}): HudSettings => ({
  version: 1, enabled: true, mode: "v2", active: "gallery:nitido", rateHz: 2, layouts: {}, ...overrides,
});

function setup(game: { appid: string; liveAppid: number } | null, s: HudSettings = settings(), capabilities: Record<string, boolean> = { fps: true }) {
  let push: ((snapshot: HudSnapshot) => void) | null = null;
  const watch = vi.fn(async () => true);
  const stream = new HudStream({ listen: (fn) => { push = fn; return () => undefined; }, watch });
  let listener: ((g: { appid: string; liveAppid: number } | null) => void) | null = null;
  const sessions = { current: () => game as never, subscribe: (fn: (g: never) => void) => { listener = fn as never; return () => undefined; } };
  let focusListener: ((steamInFront: boolean) => void) | null = null;
  const runtime = new HudRuntime({
    gameSessions: sessions,
    focus: { subscribe: (fn) => { focusListener = fn; return () => undefined; } },
    stream,
    rpc: { getState: async () => ({ settings: s, capabilities, fpsSource: "gamescope" }), save: async (next) => next },
  });
  runtime.start();
  watch.mockClear();
  runtime.adopt({ settings: s, capabilities, fpsSource: "gamescope" });
  setHudRuntime(runtime);
  return { runtime, watch, setSteamInFront: (front: boolean) => focusListener?.(front), push: (snapshot: HudSnapshot) => push?.(snapshot), setGame: (g: { appid: string; liveAppid: number } | null) => listener?.(g as never) };
}

const snapshot = (fps: number | null): HudSnapshot => ({ at: 1, appid: 7, values: { fps, frametime: 16.7, cpu_temp: 70, tdp: 15 }, series: { frametime: [16, 17, 16], fps: [60] }, sources: { fps: "gamescope" } });

it("hides and restores the active HUD without the menu, resetting on the next game", async () => {
  const saved = settings({ shortcut: "Ctrl+Shift+H" });
  const { runtime, setGame, setSteamInFront } = setup({ appid: "7", liveAppid: 7 }, saved);
  render(<HudOverlay />);
  await act(async () => undefined);
  const piece = () => document.querySelector('#pdc-hud-v2 [data-piece="fps"]');
  expect(piece()).toBeTruthy();
  const press = () => act(async () => { runtime.toggleShortcut(7); });
  await press();
  expect(piece()).toBeNull();
  expect(runtime.snapshot().state?.settings).toEqual(saved);
  await press();
  expect(piece()).toBeTruthy();
  await act(async () => setSteamInFront(true));
  await press();
  await act(async () => setSteamInFront(false));
  expect(piece()).toBeTruthy();
  await press();
  await act(async () => setGame({ appid: "8", liveAppid: 8 }));
  await press();
  expect(piece()).toBeTruthy();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  setHudRuntime(null);
  document.getElementById("pdc-hud-v2")?.remove();
  platform.canDraw = true;
});

describe("custom overlay", () => {
  it("draws nothing and asks for nothing without a game", () => {
    const { watch } = setup(null);
    render(<HudOverlay />);
    expect(document.getElementById("pdc-hud-v2")?.childElementCount ?? 0).toBe(0);
    expect(platform.composition).toBeNull();
    expect(watch).not.toHaveBeenCalled();
  });

  it("draws over the game and watches the design's metrics", async () => {
    const { watch } = setup({ appid: "7", liveAppid: 7 });
    render(<HudOverlay />);
    await act(async () => undefined);
    expect(platform.composition).toBe(1);
    expect(watch).toHaveBeenCalledWith(true, ["battery", "cpu_temp", "fps", "frametime", "gpu_temp", "low1"], 7);
  });

  it("draws no piece for a metric the machine lacks, and asks the backend only for the rest", async () => {
    const { watch } = setup({ appid: "7", liveAppid: 7 }, settings(), { fps: true, battery: false, cpu_temp: false });
    render(<HudOverlay />);
    await act(async () => undefined);
    const host = document.getElementById("pdc-hud-v2")!;
    expect(host.querySelector('[data-piece="bat"]')).toBeNull();
    expect(host.querySelector('[data-piece="cpu"]')).toBeNull();
    expect(host.querySelector('[data-piece="fps"]')).not.toBeNull();
    expect(watch).toHaveBeenLastCalledWith(true, ["fps", "frametime", "gpu_temp", "low1"], 7);
  });

  it("recovers a temperature missing at launch and stops probing once it appears", async () => {
    vi.useFakeTimers();
    const layout = { ...GALLERY.esencial, id: "mine", pieces: [
      ...GALLERY.esencial.pieces, { ...GALLERY.esencial.pieces[0], id: "bat", metric: "battery_temp" as const },
    ] };
    const s = settings({ active: "mine", layouts: { mine: layout } });
    const { runtime, watch } = setup({ appid: "7", liveAppid: 7 }, s, { battery_temp: true });
    await runtime.whenLoaded();
    runtime.adopt({ settings: s, capabilities: { battery_temp: false }, fpsSource: "gamescope" });
    const refresh = vi.spyOn(runtime, "refreshCapabilities");
    render(<HudOverlay />);
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(watch).toHaveBeenLastCalledWith(true, ["battery_temp", "fps"], 7);
    expect(document.querySelector('#pdc-hud-v2 [data-piece="bat"]')).not.toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("changing design in game updates the watch without hiding it first", async () => {
    const { runtime, watch } = setup({ appid: "7", liveAppid: 7 });
    render(<HudOverlay />);
    await act(async () => undefined);
    await act(async () => runtime.adopt({ settings: settings({ active: "gallery:horizonte" }), capabilities: { fps: true }, fpsSource: "gamescope" }));
    expect(watch.mock.calls.map((call) => (call as unknown[])[0])).toEqual([true, true]);
    expect(watch).toHaveBeenLastCalledWith(true, ["battery", "cpu_temp", "fps", "frametime", "gpu_temp", "low1", "tdp"], 7);
  });

  it("keeps sampling efficiency while hidden so unplugging can reveal it", async () => {
    const original = GALLERY.esencial.pieces[0];
    const layout = { ...GALLERY.esencial, id: "mine", pieces: [
      { ...original, metric: "fps_per_watt" as const },
      { ...original, id: "paired", metric: "clock" as const, pairWith: original.id },
    ] };
    const { watch, push } = setup({ appid: "7", liveAppid: 7 }, settings({ active: "mine", layouts: { mine: layout } }));
    render(<HudOverlay />);
    await act(async () => undefined);
    const host = document.getElementById("pdc-hud-v2")!;
    expect(host.querySelector(".pdc-hud-piece")).toBeNull();
    act(() => push({ ...snapshot(60), values: { fps_per_watt: 3.8 } }));
    expect(host.querySelector("[data-value]")?.textContent).toBe("3,8");
    expect(host.querySelector('[data-piece="paired"]')).not.toBeNull();
    act(() => push({ ...snapshot(60), values: { fps_per_watt: null } }));
    expect(host.querySelector(".pdc-hud-piece")).toBeNull();
    expect(watch).toHaveBeenLastCalledWith(true, ["fps_per_watt"], 7);
  });

  it("steps aside while Steam's own menus are in front of the game", async () => {
    const { watch, setSteamInFront } = setup({ appid: "7", liveAppid: 7 });
    render(<HudOverlay />);
    await act(async () => undefined);
    await act(async () => setSteamInFront(true));
    expect(platform.composition).toBeNull();
    expect(watch).toHaveBeenLastCalledWith(false, [], null);
    await act(async () => setSteamInFront(false));
    expect(platform.composition).toBe(1);
    expect(watch).toHaveBeenLastCalledWith(true, ["battery", "cpu_temp", "fps", "frametime", "gpu_temp", "low1"], 7);
  });

  it("stops watching when the game ends", async () => {
    const { watch, setGame } = setup({ appid: "7", liveAppid: 7 });
    render(<HudOverlay />);
    await act(async () => undefined);
    await act(async () => setGame(null));
    expect(watch).toHaveBeenLastCalledWith(false, [], null);
    expect(platform.composition).toBeNull();
  });

  it("updates values without re-rendering and shows a dash with no data", async () => {
    const { push } = setup({ appid: "7", liveAppid: 7 });
    const commits = vi.fn();
    render(<Profiler id="hud" onRender={commits}><HudOverlay /></Profiler>);
    await act(async () => undefined);
    const before = commits.mock.calls.length;
    act(() => push(snapshot(59.6)));
    const host = document.getElementById("pdc-hud-v2")!;
    expect(host.querySelector('[data-piece="fps"] [data-value]')?.textContent).toBe("60");
    act(() => push(snapshot(null)));
    expect(host.querySelector('[data-piece="fps"] [data-value]')?.textContent).toBe("—");
    expect(commits.mock.calls.length).toBe(before);
  });

  it("never offers anything the controller could focus", async () => {
    setup({ appid: "7", liveAppid: 7 }, settings({ active: "gallery:traza" }));
    render(<HudOverlay />);
    await act(async () => undefined);
    const host = document.getElementById("pdc-hud-v2")!;
    expect(host.querySelectorAll(".pdc-hud-piece").length).toBe(GALLERY.traza.pieces.length);
    expect(host.querySelector("[tabindex], button, input, a")).toBeNull();
    expect(host.style.pointerEvents).toBe("none");
  });

  it("stays off when the classic overlay is chosen or Steam cannot draw over games", async () => {
    const { watch } = setup({ appid: "7", liveAppid: 7 }, settings({ mode: "classic" }));
    render(<HudOverlay />);
    await act(async () => undefined);
    expect(watch).not.toHaveBeenCalled();
    cleanup();
    platform.canDraw = false;
    const second = setup({ appid: "7", liveAppid: 7 });
    render(<HudOverlay />);
    await act(async () => undefined);
    expect(second.watch).not.toHaveBeenCalled();
  });
});
