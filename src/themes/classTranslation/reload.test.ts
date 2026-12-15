import { afterEach, describe, expect, it, vi } from "vitest";
import { configureClassMapReloadHost, createClassMapReload } from "./reload";

describe("class map reload host", () => {
  let release: (() => void) | undefined;
  afterEach(() => release?.());

  it("reads the pending theme names and ignores malformed answers", async () => {
    const pending = vi.fn()
      .mockResolvedValueOnce({ ok: true, themes: ["A", "", 3, "B"] })
      .mockResolvedValueOnce({ ok: false });
    release = configureClassMapReloadHost({ pending, acknowledge: vi.fn(async () => ({ ok: true })) });
    const reload = createClassMapReload();

    await expect(reload.pending()).resolves.toEqual(["A", "B"]);
    await expect(reload.pending()).resolves.toEqual([]);
  });

  it("reports nothing pending without a configured host", async () => {
    await expect(createClassMapReload().pending()).resolves.toEqual([]);
  });
});
