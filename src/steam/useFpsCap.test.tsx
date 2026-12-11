// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const runtime = vi.hoisted(() => ({
  profile: vi.fn(),
  subscribe: vi.fn(),
  sync: vi.fn(),
}));
const settings = vi.hoisted(() => ({
  apply: vi.fn(),
  fromControls: vi.fn(),
}));

vi.mock("../tdp/runningGame", () => ({ readRunningGame: vi.fn(() => null) }));
vi.mock("./performanceSettingsRuntime", () => ({
  createPerformanceSettingsDeps: vi.fn(() => ({})),
}));
vi.mock("./performanceSettings", () => ({ readPerformanceSettings: vi.fn(() => []) }));
vi.mock("./performanceRuntime", () => ({
  readSteamPerformanceProfile: runtime.profile,
  subscribeSteamPerformanceState: runtime.subscribe,
  syncSteamPerformanceProfile: runtime.sync,
}));
vi.mock("./fpsCap", () => ({
  EMPTY_FPS_CAP: { available: false, path: null, value: null, options: [], capped: false },
  fpsCapFromControls: settings.fromControls,
  applyFpsCap: settings.apply,
  fpsCapValue: (target: number, options: number[]) => (
    options.includes(target)
      ? target
      : options.filter((value) => value >= target).sort((a, b) => a - b)[0] ?? null
  ),
}));

import { useFpsCap } from "./useFpsCap";

const cap = (value: number) => ({
  available: true,
  path: "legacy" as const,
  value,
  options: [30, 60, 70, 90, 0],
  capped: true,
});

beforeEach(() => {
  vi.useFakeTimers();
  window.localStorage.clear();
  runtime.profile.mockReset().mockReturnValue("game");
  runtime.subscribe.mockReset().mockReturnValue(vi.fn());
  runtime.sync.mockReset();
  settings.apply.mockReset().mockResolvedValue({ status: "request_sent" });
  settings.fromControls.mockReset().mockReturnValue(cap(60));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useFpsCap", () => {
  it("publishes the Steam cap and aligns it to the target on toggle", async () => {
    const { result } = renderHook(() => useFpsCap("game", 42, 60, true));
    expect(result.current).toMatchObject({ available: true, capped: true, value: 60, suggested: 60 });

    await act(async () => {
      result.current.toggle(false);
    });

    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: false, targetFps: 60, scope: "game", runningGameId: 42 }),
    );
  });

  it("follows a target change when the cap was aligned to the old target", async () => {
    const { rerender } = renderHook(
      ({ target }: { target: number }) => useFpsCap("game", 42, target, true),
      { initialProps: { target: 60 } },
    );

    rerender({ target: 70 });
    await act(async () => {
      vi.advanceTimersByTime(400);
    });

    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 70 }),
    );
  });

  it("keeps following after the cap rounded up to an available option", async () => {
    settings.fromControls.mockReturnValue({
      ...cap(80),
      options: [60, 76, 80, 90],
    });
    const { rerender } = renderHook(
      ({ target }: { target: number }) => useFpsCap("game", 42, target, true),
      { initialProps: { target: 77 } },
    );

    rerender({ target: 81 });
    await act(async () => {
      vi.advanceTimersByTime(400);
    });

    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 81 }),
    );
  });

  it("survives a profile refresh during the debounce", async () => {
    let onChange: (() => void) | null = null;
    runtime.subscribe.mockImplementation((callback: () => void) => {
      onChange = callback;
      return vi.fn();
    });
    const { rerender } = renderHook(
      ({ target }: { target: number }) => useFpsCap("game", 42, target, true),
      { initialProps: { target: 60 } },
    );

    rerender({ target: 70 });
    await act(async () => {
      vi.advanceTimersByTime(200);
      onChange?.();
      await Promise.resolve();
    });
    await act(async () => {
      vi.advanceTimersByTime(200);
    });

    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 70 }),
    );
  });

  it("aligns a cap that drifted from the target", async () => {
    settings.fromControls.mockReturnValue(cap(30));
    const { rerender } = renderHook(
      ({ target }: { target: number }) => useFpsCap("game", 42, target, true),
      { initialProps: { target: 60 } },
    );

    await act(async () => {
      vi.advanceTimersByTime(400);
    });
    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 60 }),
    );

    rerender({ target: 70 });
    await act(async () => {
      vi.advanceTimersByTime(400);
    });

    expect(settings.apply).toHaveBeenLastCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 70 }),
    );
  });

  it("asks for a game profile when Steam is on the global profile", () => {
    runtime.profile.mockReturnValue("global");
    const { result } = renderHook(() => useFpsCap("game", 42, 60, true));
    expect(result.current.requiresGameProfile).toBe(true);
    expect(result.current.available).toBe(true);
  });

  it("flags a mismatch when another profile is active", () => {
    runtime.profile.mockReturnValue("game");
    const { result } = renderHook(() => useFpsCap("global", 42, 60, true));
    expect(result.current.scopeMismatch).toBe(true);
  });

  it("creates the game profile when Steam has none yet", () => {
    runtime.profile.mockReturnValue("unknown");
    const { result } = renderHook(() => useFpsCap("game", 42, 60, true));
    expect(result.current.requiresGameProfile).toBe(true);
  });

  it("applies the cap by default on mount", async () => {
    settings.fromControls.mockReturnValue({ ...cap(0), capped: false });
    renderHook(() => useFpsCap("game", 42, 60, true));

    await act(async () => {
      vi.advanceTimersByTime(400);
    });

    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, targetFps: 60 }),
    );
  });

  it("respects a stored off preference", async () => {
    window.localStorage.setItem("pdc.fpsCap.game.42", "off");
    settings.fromControls.mockReturnValue({ ...cap(0), capped: false });
    renderHook(() => useFpsCap("game", 42, 60, true));

    await act(async () => {
      await Promise.resolve();
    });

    expect(settings.apply).not.toHaveBeenCalled();
  });

  it("enables the game profile before writing the cap", async () => {
    let profile: "global" | "game" = "global";
    runtime.profile.mockImplementation(() => profile);
    runtime.sync.mockImplementation(() => {
      profile = "game";
    });
    const { result } = renderHook(() => useFpsCap("game", 42, 60, true));

    await act(async () => {
      result.current.toggle(true);
      await Promise.resolve();
    });

    expect(runtime.sync).toHaveBeenCalledWith("game", 42, true);
    expect(settings.apply).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true, scope: "game", targetFps: 60 }),
    );
  });
});
