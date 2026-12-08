import { describe, expect, it, vi } from "vitest";

import type { HudState } from "../core/types";
import { HudRuntime } from "./runtime";
import { HudStream } from "./stream";

const state: HudState = { settings: { version: 1, enabled: true, mode: "v2", active: "gallery:cristal", rateHz: 2, layouts: {} }, capabilities: {}, fpsSource: "gamescope" };

function build(overrides: { watch?: () => Promise<boolean>; getState?: () => Promise<HudState> } = {}) {
  const unlisten = vi.fn();
  const watch = vi.fn(overrides.watch ?? (async () => true));
  const runtime = new HudRuntime({
    gameSessions: { current: () => null, subscribe: () => () => undefined },
    stream: new HudStream({ listen: () => unlisten, watch }),
    rpc: { getState: overrides.getState ?? (async () => state), save: async (next) => next },
  });
  return { runtime, watch, unlisten };
}

describe("HudRuntime", () => {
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
});
