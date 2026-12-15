// Every part of the section writes the faceplate's settings through the same queue: the menu, the
// editor and whatever the engine asks for. These are the promises that keeps.
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ setPrefs: vi.fn() }));
vi.mock("../../api", () => ({ setEInkPrefs: api.setPrefs }));

function defer<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve = (value: T) => { void value; };
  const promise = new Promise<T>((settle) => { resolve = settle; });
  return { promise, resolve };
}

let writes: typeof import("./writes");

beforeEach(async () => {
  vi.clearAllMocks();
  vi.resetModules();
  writes = await import("./writes");
});

describe("the settings of the faceplate", () => {
  it("are written one after another, in the order they were asked for", async () => {
    const first = defer<{ ok: boolean }>();
    api.setPrefs.mockImplementationOnce(() => first.promise);
    api.setPrefs.mockResolvedValueOnce({ ok: true });

    const one = writes.writePrefs({ notebook: false });
    const two = writes.writePrefs({ follow_game: false });
    await Promise.resolve();
    expect(api.setPrefs, "the second waits for the first to answer").toHaveBeenCalledTimes(1);
    expect(writes.writesSettled(), "something is being written").toBe(false);

    first.resolve({ ok: true });
    expect((await one).id).toBe(1);
    expect((await two).id).toBe(2);
    expect(api.setPrefs.mock.calls.map(([changes]) => changes))
      .toEqual([{ notebook: false }, { follow_game: false }]);
    expect(writes.writesSettled()).toBe(true);
  });

  it("goes on taking writes after one of them fails", async () => {
    api.setPrefs.mockRejectedValueOnce(new Error("no disk"));
    api.setPrefs.mockResolvedValueOnce({ ok: true });
    await expect(writes.writePrefs({ enabled: false })).rejects.toThrow("no disk");
    await expect(writes.writePrefs({ enabled: true })).resolves.toMatchObject({ id: 2 });
    expect(writes.writesSettled()).toBe(true);
  });

  it("says how many were asked for, so an older answer can be told from the last", async () => {
    api.setPrefs.mockResolvedValue({ ok: true });
    expect(writes.writesAsked()).toBe(0);
    await writes.writePrefs({ enabled: true });
    expect(writes.writesAsked()).toBe(1);
  });
});
