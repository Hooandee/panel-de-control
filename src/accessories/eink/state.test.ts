// The queue every change to the faceplate's settings goes through.
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ setPrefs: vi.fn() }));
vi.mock("../../api", () => ({ setEInkPrefs: api.setPrefs, getEInkState: vi.fn() }));
vi.mock("./designs", () => ({ einkDesigns: vi.fn(async () => []) }));

function defer<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve = (value: T) => { void value; };
  const promise = new Promise<T>((settle) => { resolve = settle; });
  return { promise, resolve };
}

let writePrefs: typeof import("./state").writePrefs;

beforeEach(async () => {
  vi.clearAllMocks();
  vi.resetModules();
  ({ writePrefs } = await import("./state"));
});

describe("writing the settings of the faceplate", () => {
  it("writes one after another, in the order they were asked for", async () => {
    const first = defer<{ ok: boolean }>();
    api.setPrefs.mockImplementationOnce(() => first.promise);
    api.setPrefs.mockResolvedValueOnce({ ok: true });

    const one = writePrefs({ notebook: false });
    const two = writePrefs({ follow_game: false });
    await Promise.resolve();
    expect(api.setPrefs, "the second waits for the first to answer").toHaveBeenCalledTimes(1);

    first.resolve({ ok: true });
    await Promise.all([one, two]);
    expect(api.setPrefs.mock.calls.map(([changes]) => changes))
      .toEqual([{ notebook: false }, { follow_game: false }]);
  });

  it("goes on taking writes after one of them fails", async () => {
    api.setPrefs.mockRejectedValueOnce(new Error("no disk"));
    api.setPrefs.mockResolvedValueOnce({ ok: true });
    await expect(writePrefs({ enabled: false })).rejects.toThrow("no disk");
    await expect(writePrefs({ enabled: true })).resolves.toEqual({ ok: true });
  });
});
