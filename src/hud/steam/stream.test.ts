import { describe, expect, it, vi } from "vitest";

import { HudStream } from "./stream";
import type { HudSnapshot } from "../core/types";

const snap = (fps: number): HudSnapshot => ({ at: 1, appid: 7, values: { fps }, series: { frametime: [], fps: [] }, sources: { fps: "gamescope" } });

describe("overlay snapshot stream", () => {
  it("hands each snapshot to listeners and keeps the latest", async () => {
    let push: ((s: HudSnapshot) => void) | null = null;
    const stream = new HudStream({ listen: (fn) => { push = fn; return () => { push = null; }; }, watch: vi.fn(async () => true) });
    const seen: number[] = [];
    const stop = stream.subscribe((s) => seen.push(s.values.fps ?? -1));
    stream.start();
    push!(snap(45));
    expect(seen).toEqual([]);
    await stream.watch(true, ["fps"]);
    push!(snap(60));
    expect(seen).toEqual([60]);
    expect(stream.latest()?.values.fps).toBe(60);
    stop();
    push!(snap(30));
    expect(seen).toEqual([60]);
    stream.stop();
    expect(push).toBeNull();
  });

  it("asks the backend only when visibility or metrics change", async () => {
    const watch = vi.fn(async () => true);
    const stream = new HudStream({ listen: () => () => undefined, watch });
    await stream.watch(true, ["fps", "cpu_temp"], 7);
    await stream.watch(true, ["cpu_temp", "fps"], 7);
    await stream.watch(true, ["fps"], 7);
    await stream.watch(true, ["fps"], 2416337709);
    await stream.watch(false, []);
    await stream.watch(false, []);
    expect(watch.mock.calls).toEqual([[true, ["cpu_temp", "fps"], 7], [true, ["fps"], 7], [true, ["fps"], 2416337709], [false, [], null]]);
  });

  it("drops the latest snapshot when watching stops", async () => {
    let push: ((s: HudSnapshot) => void) | null = null;
    const stream = new HudStream({ listen: (fn) => { push = fn; return () => undefined; }, watch: async () => true });
    stream.start();
    await stream.watch(true, ["fps"]);
    push!(snap(60));
    await stream.watch(false, []);
    expect(stream.latest()).toBeNull();
  });

  it("retries a watch whose RPC failed instead of deduplicating it", async () => {
    const watch = vi.fn(async () => true).mockRejectedValueOnce(new Error("down"));
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const stream = new HudStream({ listen: () => () => undefined, watch });
    await stream.watch(true, ["fps"], 7);
    await stream.watch(true, ["fps"], 7);
    expect(watch).toHaveBeenCalledTimes(2);
    warn.mockRestore();
  });

  it("reset tells the backend to stop even when nothing was watched", async () => {
    const watch = vi.fn(async () => true);
    const stream = new HudStream({ listen: () => () => undefined, watch });
    await stream.reset();
    expect(watch).toHaveBeenCalledWith(false, [], null);
  });
});
