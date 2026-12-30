// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  getHudState: vi.fn(),
  reloadHud: vi.fn(),
  resolveHudConflict: vi.fn(),
  resetHud: vi.fn(),
  setHudConfig: vi.fn(),
  setHudFollowGlobal: vi.fn(),
}));

const running = vi.hoisted(() => ({
  game: null as { appid: string; liveAppid: number; name: string } | null,
}));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => running.game }));
vi.mock("./hudGameSync", () => ({ noteHudScope: vi.fn(), syncSteamOverlayForGame: vi.fn(async () => undefined) }));

import {
  getHudState, reloadHud, resolveHudConflict, resetHud, setHudConfig, setHudFollowGlobal,
} from "../api";
import { syncSteamOverlayForGame } from "./hudGameSync";
import { DEFAULT_MODEL, HudState } from "./model";
import { useHud, useHudValues } from "./useHud";
import { setUiEventSink } from "../system/uiEvents";
import { startProductAnalytics, type ProductEvent } from "../system/productAnalytics";

const state = (
  model = DEFAULT_MODEL,
  game: { appid: string | null; followsGlobal: boolean } = { appid: null, followsGlobal: true },
): HudState => ({
  capability: "inactive",
  applyStatus: model.enabled ? "pending" : "disabled",
  conflict: null,
  model,
  values: {},
  appid: game.appid,
  followsGlobal: game.followsGlobal,
  hasGameProfile: !game.followsGlobal,
});

async function settle() {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

async function renderHud() {
  const hook = renderHook(() => useHud());
  await settle();
  return hook;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}

describe("useHud coordination", () => {
  it("does not confirm a save that merged the requested FPS colors", async () => {
    const { result } = await renderHud();
    vi.mocked(setHudConfig).mockResolvedValueOnce(state());
    act(() => result.current.setModel({ ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, fpsLabel: "ff00ff" } }));
    await act(async () => { await vi.advanceTimersByTimeAsync(750); });
    expect(result.current.saveStatus).toBe("error");
  });

  it("does not claim a save the backend dropped because the game changed", async () => {
    const { result } = await renderHud();
    vi.mocked(setHudConfig).mockResolvedValueOnce(state(DEFAULT_MODEL, { appid: "123", followsGlobal: true }));
    act(() => result.current.setModel({ ...DEFAULT_MODEL, fontSize: 40 }));
    await act(async () => { await vi.advanceTimersByTimeAsync(750); });
    expect(result.current.saveStatus).toBe("idle");
  });

  it("keeps a failed save visible when resolving a conflict finishes after it", async () => {
    const { result } = await renderHud();
    const pending = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(pending.promise.then(() => { throw new Error("disk"); }));
    vi.mocked(resolveHudConflict).mockResolvedValue(state());
    act(() => result.current.setModel({ ...DEFAULT_MODEL, fontSize: 40 }));
    await act(async () => { await vi.advanceTimersByTimeAsync(750); });
    act(() => result.current.resolveConflict("use_pdc"));
    pending.resolve(state());
    await settle();
    await settle();
    expect(resolveHudConflict).toHaveBeenCalledOnce();
    expect(result.current.saveStatus).toBe("error");
  });

  it("confirms a resolved conflict after an edit that was stored during it", async () => {
    const { result } = await renderHud();
    vi.mocked(setHudConfig).mockResolvedValueOnce({ ...state(), applyStatus: "conflict" });
    vi.mocked(resolveHudConflict).mockResolvedValue(state());
    act(() => result.current.setModel({ ...DEFAULT_MODEL, fontSize: 40 }));
    act(() => result.current.resolveConflict("use_pdc"));
    await settle();
    await settle();
    expect(resolveHudConflict).toHaveBeenCalled();
    expect(result.current.saveStatus).toBe("saved");
  });

  it.each(["mismatch", "rejection"])("records a late FPS %s without marking the new edit as failed", async failure => {
    const journal = vi.fn();
    setUiEventSink(journal);
    try {
      const { result } = await renderHud();
      const pending = deferred<HudState>();
      vi.mocked(setHudConfig).mockReturnValueOnce(pending.promise.then(remote => {
        if (failure === "rejection") throw new Error("failed");
        return remote;
      }));
      act(() => result.current.setModel({ ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, fpsLabel: "ff00ff" } }));
      await act(async () => { await vi.advanceTimersByTimeAsync(750); });
      act(() => result.current.setModel(DEFAULT_MODEL));
      pending.resolve(state());
      await settle();
      expect(result.current.saveStatus).not.toBe("error");
      await act(async () => { await vi.advanceTimersByTimeAsync(1100); });
      expect(journal).toHaveBeenCalledExactlyOnceWith("hud", "fps_colors_readback", expect.any(String), false);
      expect(result.current.saveStatus).not.toBe("error");
    } finally { setUiEventSink(null); }
  });

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    vi.mocked(getHudState).mockResolvedValue(state());
    vi.mocked(setHudConfig).mockImplementation(async (model) => state(model));
    vi.mocked(reloadHud).mockResolvedValue(state());
    vi.mocked(resolveHudConflict).mockResolvedValue(state());
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    running.game = null;
  });

  it("coalesces edits and persists only the latest complete model", async () => {
    const { result } = await renderHud();

    const first = { ...DEFAULT_MODEL, fontSize: 30 };
    const latest = { ...first, offsetX: 12 };
    act(() => result.current.setModel(first));
    act(() => result.current.setModel(latest));
    await act(async () => {
      vi.advanceTimersByTime(700);
      await Promise.resolve();
    });

    expect(setHudConfig).toHaveBeenCalledTimes(1);
    expect(setHudConfig).toHaveBeenCalledWith(latest, "global", null, null);
    expect(result.current.state?.model).toEqual(latest);
  });

  it("reports a collapsed FPS palette once without disclosing colours", async () => {
    const sent: ProductEvent[] = [];
    const journal = vi.fn();
    setUiEventSink(journal);
    const stop = startProductAnalytics(async () => true, async batch => { sent.push(...batch); return "queued"; });
    try {
      const { result, unmount } = await renderHud();
      vi.mocked(setHudConfig).mockResolvedValueOnce(state());
      for (const fpsLabel of ["ff00aa", "ff00ff"]) {
        act(() => result.current.setModel({ ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, fpsLabel } }));
      }
      unmount();
      await act(async () => { await vi.advanceTimersByTimeAsync(18000); });
      expect(journal).toHaveBeenCalledExactlyOnceWith("hud", "fps_colors_readback",
        JSON.stringify({ requested_split: true, returned_split: false, apply_status: "disabled" }), false);
      expect(sent.map(([name, value]) => [name, value])).toEqual([["operation_failed", "hud:fps_colors_readback"]]);
    } finally {
      stop();
      setUiEventSink(null);
    }
  });

  it("keeps one request in flight and replaces the queued model with the latest edit", async () => {
    const firstRequest = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(firstRequest.promise);
    const { result } = await renderHud();

    const first = { ...DEFAULT_MODEL, fontSize: 30 };
    act(() => result.current.setModel(first));
    act(() => vi.advanceTimersByTime(700));
    await settle();

    const intermediate = { ...first, offsetX: 8 };
    const latest = { ...intermediate, offsetX: 18 };
    act(() => result.current.setModel(intermediate));
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();

    expect(setHudConfig).toHaveBeenCalledTimes(1);

    firstRequest.resolve(state(first));
    await settle();

    expect(setHudConfig).toHaveBeenCalledTimes(2);
    expect(setHudConfig).toHaveBeenLastCalledWith(latest, "global", null, null);
  });

  it("reports a stalled save without overlapping the underlying RPC", async () => {
    const stalled = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(stalled.promise);
    const { result } = await renderHud();

    const first = { ...DEFAULT_MODEL, fontSize: 30 };
    act(() => result.current.setModel(first));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    const latest = { ...first, offsetX: 18 };
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();

    expect(setHudConfig).toHaveBeenCalledTimes(1);
    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(setHudConfig).toHaveBeenCalledTimes(1);
    expect(result.current.saveStatus).toBe("error");
    expect(result.current.state?.model).toEqual(latest);

    stalled.resolve(state(first));
    await settle();

    expect(setHudConfig).toHaveBeenCalledTimes(2);
    expect(setHudConfig).toHaveBeenLastCalledWith(latest, "global", null, null);
  });

  it("does not overlap polls after the visible timeout", async () => {
    const stalled = deferred<HudState>();
    vi.mocked(getHudState).mockReturnValue(stalled.promise);
    await renderHud();

    await act(async () => {
      vi.advanceTimersByTime(12000);
      await Promise.resolve();
    });

    expect(getHudState).toHaveBeenCalledTimes(1);

    stalled.resolve(state());
    await settle();
    act(() => vi.advanceTimersByTime(4000));
    await settle();

    expect(getHudState).toHaveBeenCalledTimes(2);
  });

  it("ignores a stalled save that settles after its timeout", async () => {
    const stalled = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(stalled.promise);
    const { result } = await renderHud();

    const old = { ...DEFAULT_MODEL, fontSize: 20 };
    act(() => result.current.setModel(old));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
    });

    const latest = { ...old, fontSize: 44 };
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    expect(result.current.state?.model).toEqual(latest);

    stalled.resolve(state(old));
    await settle();

    expect(result.current.state?.model).toEqual(latest);
  });

  it("enables using the latest unsaved style instead of racing a stale debounce", async () => {
    const { result } = await renderHud();

    const styled = { ...DEFAULT_MODEL, offsetY: 28 };
    act(() => result.current.setModel(styled));
    act(() => result.current.setEnabled(true));
    await settle();
    act(() => vi.advanceTimersByTime(300));

    expect(setHudConfig).toHaveBeenCalledTimes(1);
    expect(setHudConfig).toHaveBeenCalledWith({ ...styled, enabled: true }, "global", null, null);
  });

  it("reports a reload failure instead of announcing success", async () => {
    vi.mocked(reloadHud).mockRejectedValueOnce(new Error("reload failed"));
    const { result } = await renderHud();

    act(() => result.current.reload());
    await settle();

    expect(result.current.reloadStatus).toBe("error");
  });

  it("does not overlap manual commands after the visible timeout", async () => {
    const stalled = deferred<HudState>();
    vi.mocked(reloadHud).mockReturnValueOnce(stalled.promise);
    const { result } = await renderHud();

    act(() => result.current.reload());
    await settle();
    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
    });
    act(() => result.current.reload());

    expect(reloadHud).toHaveBeenCalledTimes(1);
    expect(result.current.reloadStatus).toBe("error");

    stalled.resolve(state());
    await settle();
    act(() => result.current.reload());
    await settle();

    expect(reloadHud).toHaveBeenCalledTimes(2);
  });

  it.each(["rejection", "mismatch"])("keeps a save %s visible after a successful reload", async failure => {
    const pending = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(pending.promise);
    const { result } = await renderHud();
    act(() => result.current.setModel({ ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, fpsLabel: "ff00ff" } }));
    act(() => vi.advanceTimersByTime(750));
    expect(setHudConfig).toHaveBeenCalledOnce();
    act(() => result.current.reload());
    if (failure === "rejection") pending.reject(new Error("failed"));
    else pending.resolve(state());
    await settle();

    expect(result.current.reloadStatus).toBe("ok");
    expect(result.current.state?.model).toEqual(DEFAULT_MODEL);
    expect(result.current.saveStatus).toBe("error");
  });

  it("preserves a newer edit when a save fails during reload", async () => {
    const pending = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(pending.promise);
    const { result } = await renderHud();
    act(() => result.current.setModel({ ...DEFAULT_MODEL, fontSize: 30 }));
    act(() => vi.advanceTimersByTime(750));
    act(() => result.current.reload());
    const latest = { ...DEFAULT_MODEL, fontSize: 44 };
    act(() => result.current.setModel(latest));
    pending.reject(new Error("failed"));
    await settle();

    expect(result.current.state?.model).toEqual(latest);
    expect(result.current.saveStatus).toBe("idle");
    expect(result.current.reloadStatus).toBe("idle");
    await act(async () => { await vi.advanceTimersByTimeAsync(750); });
    expect(setHudConfig).toHaveBeenLastCalledWith(latest, "global", null, null);
    expect(result.current.saveStatus).toBe("saved");
  });

  it("waits for the latest persistence before reloading MangoHud", async () => {
    const saveRequest = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(saveRequest.promise);
    const { result } = await renderHud();

    const latest = { ...DEFAULT_MODEL, offsetY: 16 };
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    act(() => result.current.reload());
    await settle();

    expect(reloadHud).not.toHaveBeenCalled();

    saveRequest.resolve(state(latest));
    await settle();

    expect(reloadHud).toHaveBeenCalledTimes(1);
    expect(result.current.saveStatus).toBe("saved");
  });

  it("drains a queued save before acquiring the manual command slot", async () => {
    const firstRequest = deferred<HudState>();
    const latestRequest = deferred<HudState>();
    vi.mocked(setHudConfig)
      .mockReturnValueOnce(firstRequest.promise)
      .mockReturnValueOnce(latestRequest.promise);
    const { result } = await renderHud();

    const first = { ...DEFAULT_MODEL, fontSize: 30 };
    act(() => result.current.setModel(first));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    const latest = { ...first, offsetX: 18 };
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    act(() => result.current.reload());

    firstRequest.resolve({ ...state(first), applyStatus: "failed" });
    await settle();

    expect(result.current.saveStatus).toBe("saving");
    expect(result.current.state?.model).toEqual(latest);
    expect(setHudConfig).toHaveBeenCalledTimes(2);
    expect(setHudConfig).toHaveBeenLastCalledWith(latest, "global", null, null);
    expect(reloadHud).not.toHaveBeenCalled();

    latestRequest.resolve(state(latest));
    await settle();

    expect(reloadHud).toHaveBeenCalledTimes(1);
    expect(result.current.saveStatus).toBe("saved");
  });

  it("waits for the latest persistence before resolving an ownership conflict", async () => {
    const saveRequest = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(saveRequest.promise);
    const { result } = await renderHud();

    const latest = { ...DEFAULT_MODEL, offsetY: 16 };
    act(() => result.current.setModel(latest));
    act(() => vi.advanceTimersByTime(700));
    await settle();
    act(() => result.current.resolveConflict("use_pdc"));
    await settle();

    expect(resolveHudConflict).not.toHaveBeenCalled();

    saveRequest.resolve(state(latest));
    await settle();

    expect(resolveHudConflict).toHaveBeenCalledWith("use_pdc");
  });

  it("does not let an older poll replace a newer local edit", async () => {
    const oldPoll = deferred<HudState>();
    vi.mocked(getHudState)
      .mockResolvedValueOnce(state())
      .mockReturnValueOnce(oldPoll.promise);
    const { result } = await renderHud();

    act(() => vi.advanceTimersByTime(4000));
    const latest = { ...DEFAULT_MODEL, fontSize: 44 };
    act(() => result.current.setModel(latest));
    await act(async () => {
      oldPoll.resolve(state({ ...DEFAULT_MODEL, fontSize: 12 }));
      await Promise.resolve();
    });

    expect(result.current.state?.model).toEqual(latest);
  });

  it("publishes live values without replacing the editor state on every poll", async () => {
    const initial = { ...state(), values: { pdc_tdp: "15W" } } as HudState;
    const refreshed = { ...state(), values: { pdc_tdp: "16W" } } as HudState;
    const cleared = state();
    vi.mocked(getHudState)
      .mockResolvedValueOnce(initial)
      .mockResolvedValueOnce(refreshed)
      .mockResolvedValueOnce(cleared);

    const { result } = renderHook(() => ({
      controller: useHud(),
      values: useHudValues(),
    }));
    await settle();
    const editorState = result.current.controller.state;

    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.values.pdc_tdp).toBe("16W");
    expect(result.current.controller.state).toBe(editorState);

    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.values.pdc_tdp).toBeUndefined();
    expect(result.current.controller.state).toBe(editorState);
  });

  it("still replaces editor state when a control status changes", async () => {
    const initial = state();
    const failed = { ...state(), applyStatus: "failed" } as HudState;
    vi.mocked(getHudState)
      .mockResolvedValueOnce(initial)
      .mockResolvedValueOnce(failed);

    const { result } = await renderHud();
    const editorState = result.current.state;

    await act(async () => {
      vi.advanceTimersByTime(4000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.state).not.toBe(editorState);
    expect(result.current.state?.applyStatus).toBe("failed");
  });

  it("flushes the latest debounced model when the section unmounts", async () => {
    const { result, unmount } = await renderHud();

    const latest = { ...DEFAULT_MODEL, fontScale: 1.35 };
    act(() => result.current.setModel(latest));
    act(() => unmount());

    expect(setHudConfig).toHaveBeenCalledWith(latest, "global", null, null);
  });

  it("queues the latest unmounted model behind an in-flight request", async () => {
    const firstRequest = deferred<HudState>();
    vi.mocked(setHudConfig).mockReturnValueOnce(firstRequest.promise);
    const { result, unmount } = await renderHud();

    const first = { ...DEFAULT_MODEL, fontScale: 1.1 };
    act(() => result.current.setModel(first));
    act(() => vi.advanceTimersByTime(700));
    await settle();

    const latest = { ...first, fontScale: 1.4 };
    act(() => result.current.setModel(latest));
    act(() => unmount());
    expect(setHudConfig).toHaveBeenCalledTimes(1);

    firstRequest.resolve(state(first));
    await settle();

    expect(setHudConfig).toHaveBeenCalledTimes(2);
    expect(setHudConfig).toHaveBeenLastCalledWith(latest, "global", null, null);
  });

  describe("per-game scope", () => {
    const game = { appid: "ns:cube a", liveAppid: 777, name: "Cube A" };

    it("does not compare a closing game's colours against the global HUD", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }));
      vi.mocked(setHudConfig).mockResolvedValueOnce(state());
      const journal = vi.fn();
      setUiEventSink(journal);
      try {
        const { result } = await renderHud();
        act(() => result.current.setModel({ ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, fpsLabel: "ff00ff" } }));
        await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
        expect(setHudConfig).toHaveBeenCalledOnce();
        expect(journal).not.toHaveBeenCalled();
      } finally {
        setUiEventSink(null);
      }
    });

    it("shows the global tab for a game that follows global and edits go to global", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: true }));
      const { result } = await renderHud();
      expect(result.current.scope).toBe("global");

      const edited = { ...DEFAULT_MODEL, fontSize: 31 };
      act(() => result.current.setModel(edited));
      await act(async () => {
        vi.advanceTimersByTime(700);
        await Promise.resolve();
      });
      expect(setHudConfig).toHaveBeenCalledWith(edited, "global", null, game.appid);
    });

    it("selects the game tab and saves edits to that game's own HUD", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }));
      const { result } = await renderHud();
      expect(result.current.scope).toBe("game");

      const edited = { ...DEFAULT_MODEL, enabled: true };
      act(() => result.current.setEnabled(true));
      await settle();
      expect(setHudConfig).toHaveBeenCalledWith(edited, "game", game.appid, game.appid);
    });

    it("switching to the game tab asks the backend to stop following global", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: true }));
      vi.mocked(setHudFollowGlobal).mockResolvedValue(
        state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }),
      );
      const { result } = await renderHud();
      await act(async () => {
        result.current.onScope("game");
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(setHudFollowGlobal).toHaveBeenCalledWith(false, game.appid, game.appid);
      expect(result.current.scope).toBe("game");
    });

    it("re-syncs Steam's overlay level after switching between Global and Game", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: true }));
      vi.mocked(setHudFollowGlobal).mockResolvedValue(
        state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }),
      );
      const { result } = await renderHud();
      await act(async () => {
        result.current.onScope("game");
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(syncSteamOverlayForGame).toHaveBeenCalled();
    });

    it("resets only the scope being edited", async () => {
      running.game = game;
      vi.mocked(getHudState).mockResolvedValue(state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }));
      vi.mocked(resetHud).mockResolvedValue(
        state(DEFAULT_MODEL, { appid: game.appid, followsGlobal: false }),
      );
      const { result } = await renderHud();
      await act(async () => {
        result.current.reset();
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(resetHud).toHaveBeenCalledWith("game", game.appid, game.appid);
    });
  });
});
