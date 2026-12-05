import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../system/pdcStorage", () => ({
  readString: () => null,
  writeString: vi.fn(),
  onPrefsHealed: vi.fn(),
}));
vi.mock("../api", () => ({
  getUiModules: vi.fn().mockResolvedValue({ disabled: [] }),
  setUiModule: vi.fn(),
}));

import { setUiModule } from "../api";
import { getDisabled, setModuleDisabled } from "./modules";

describe("TDP master switch", () => {
  afterEach(async () => {
    vi.mocked(setUiModule).mockReset();
    vi.mocked(setUiModule).mockResolvedValueOnce({ disabled: [] });
    await setModuleDisabled("power", false);
    vi.mocked(setUiModule).mockReset();
  });

  it("shares an in-flight handoff and accepts a subsequent retry", async () => {
    const rpc = vi.mocked(setUiModule);
    rpc.mockResolvedValue({ disabled: [] });
    const activate = setModuleDisabled("power", true);
    const click = setModuleDisabled("power", true);

    expect(rpc).toHaveBeenCalledTimes(1);
    expect(await activate).toBe(false);
    expect(await click).toBe(false);

    rpc.mockResolvedValueOnce({ disabled: ["power"] });
    expect(await setModuleDisabled("power", true)).toBe(true);
    expect(getDisabled()).toContain("power");
    expect(rpc).toHaveBeenCalledTimes(2);
  });

  it("settles the handoff before requesting control back", async () => {
    const rpc = vi.mocked(setUiModule);
    let release!: (result: { disabled: string[] }) => void;
    rpc.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    rpc.mockResolvedValue({ disabled: [] });

    const handoff = setModuleDisabled("power", true);
    const regain = setModuleDisabled("power", false);

    expect(rpc).toHaveBeenCalledTimes(1);
    expect(getDisabled()).not.toContain("power");
    release({ disabled: ["power"] });
    expect(await handoff).toBe(true);
    expect(await regain).toBe(true);
    expect(rpc).toHaveBeenNthCalledWith(2, "power", false);
    expect(getDisabled()).not.toContain("power");
  });
  it("uses the last of three alternating requests", async () => {
    const rpc = vi.mocked(setUiModule);
    rpc.mockResolvedValueOnce({ disabled: ["power"] });
    await setModuleDisabled("power", true);
    rpc.mockClear();
    rpc.mockResolvedValueOnce({ disabled: [] });
    rpc.mockResolvedValueOnce({ disabled: ["power"] });
    rpc.mockResolvedValueOnce({ disabled: [] });

    const enable = setModuleDisabled("power", false);
    const disable = setModuleDisabled("power", true);
    const enableAgain = setModuleDisabled("power", false);

    expect(await Promise.all([enable, disable, enableAgain])).toEqual([true, true, true]);
    expect(rpc.mock.calls).toEqual([["power", false], ["power", true], ["power", false]]);
    expect(getDisabled()).not.toContain("power");
  });
});
