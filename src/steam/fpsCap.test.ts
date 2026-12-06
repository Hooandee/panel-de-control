import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  getGamePowerOwner: vi.fn(),
  updateGameSteamSetting: vi.fn(),
}));
vi.mock("../tdp/runningGame", () => ({ readRunningGame: vi.fn(() => null) }));
vi.mock("./performanceSettingsRuntime", () => ({
  createPerformanceSettingsDeps: vi.fn(() => ({})),
}));
vi.mock("./performanceDiagnostics", () => ({
  recordSteamPerformanceDiagnostic: vi.fn(),
}));
vi.mock("./performanceSettings", () => ({
  readPerformanceSettings: vi.fn(),
  writePerformanceSetting: vi.fn(),
}));

import { getGamePowerOwner, updateGameSteamSetting } from "../api";
import { readPerformanceSettings, writePerformanceSetting } from "./performanceSettings";
import { applyFpsCap, fpsCapFromControls, fpsCapValue } from "./fpsCap";

const options = (values: number[], value: number) => ({
  id: "legacyFrameRate",
  kind: "options" as const,
  value,
  options: values.map((item) => ({ value: item, label: String(item) })),
});
const legacy = (value: number, values: number[] = [15, 30, 60, 90, 0]) => [options(values, value)];
const app = (value: number) => [
  { id: "appFrameRate", kind: "options" as const, value, options: [30, 40, 60].map((item) => ({ value: item, label: String(item) })) },
];
const appDisabled = () => [{ id: "disableFrameLimit", kind: "toggle" as const, value: true }];

const read = vi.mocked(readPerformanceSettings);
const write = vi.mocked(writePerformanceSetting);
const owner = vi.mocked(getGamePowerOwner);
const update = vi.mocked(updateGameSteamSetting);

beforeEach(() => {
  vi.clearAllMocks();
  write.mockResolvedValue({ status: "request_sent" });
  update.mockResolvedValue({ ok: true } as never);
  owner.mockResolvedValue({ supported: false } as never);
});

describe("fpsCapFromControls", () => {
  it("reads the legacy limit and treats 0 as uncapped", () => {
    expect(fpsCapFromControls(legacy(60) as never)).toMatchObject({
      available: true, path: "legacy", value: 60, capped: true,
    });
    expect(fpsCapFromControls(legacy(0) as never)).toMatchObject({
      available: true, path: "legacy", capped: false,
    });
  });

  it("reads the app frame rate, and the disabled toggle", () => {
    expect(fpsCapFromControls(app(40) as never)).toMatchObject({
      available: true, path: "app", value: 40, capped: true,
    });
    expect(fpsCapFromControls(appDisabled() as never)).toMatchObject({
      available: true, path: "app", value: null, capped: false,
    });
    expect(fpsCapFromControls([])).toMatchObject({ available: false });
  });
});

describe("fpsCapValue", () => {
  it("targets 5 % above and rounds up to the next available option", () => {
    expect(fpsCapValue(60, [30, 60, 63, 90])).toBe(63);
    expect(fpsCapValue(60, [30, 60, 90])).toBe(90);
    expect(fpsCapValue(70, [30, 60, 90, 120])).toBe(90);
  });

  it("refuses a limit below the target or an invalid target", () => {
    expect(fpsCapValue(70, [30, 60, 0])).toBeNull();
    expect(fpsCapValue(0, [30, 60])).toBeNull();
    expect(fpsCapValue(Number.NaN, [30, 60])).toBeNull();
  });
});

describe("applyFpsCap", () => {
  const optionsFor = { enabled: true, targetFps: 55, scope: "game" as const, runningGameId: 42 };

  it("aligns the legacy limit to the target", async () => {
    read.mockReturnValue(legacy(30) as never);

    const result = await applyFpsCap(optionsFor);

    expect(result).toMatchObject({ status: "request_sent", value: 60 });
    expect(write).toHaveBeenCalledWith({}, { scope: "game", runningGameId: 42 }, "legacyFrameRate", 60);
  });

  it("turns the legacy limit off with 0", async () => {
    read.mockReturnValue(legacy(60) as never);

    const result = await applyFpsCap({ ...optionsFor, enabled: false });

    expect(result).toMatchObject({ status: "request_sent", value: 0 });
    expect(write).toHaveBeenCalledWith({}, { scope: "game", runningGameId: 42 }, "legacyFrameRate", 0);
  });

  it("enables the app frame limit before writing its target", async () => {
    read.mockReturnValueOnce(appDisabled() as never).mockReturnValue(app(40) as never);

    const result = await applyFpsCap({ ...optionsFor, targetFps: 40 });

    expect(result).toMatchObject({ status: "request_sent", value: 60 });
    expect(write).toHaveBeenNthCalledWith(1, {}, { scope: "game", runningGameId: 42 }, "disableFrameLimit", false);
    expect(write).toHaveBeenNthCalledWith(2, {}, { scope: "game", runningGameId: 42 }, "appFrameRate", 60);
  });

  it("reports unsupported when no option can hold the target", async () => {
    read.mockReturnValue(legacy(30, [15, 30, 0]) as never);

    expect(await applyFpsCap({ ...optionsFor, targetFps: 90 })).toEqual({ status: "unsupported" });
    expect(write).not.toHaveBeenCalled();
  });

  it("reports unavailable when Steam exposes no frame-rate control", async () => {
    read.mockReturnValue([]);

    expect(await applyFpsCap(optionsFor)).toEqual({ status: "unavailable" });
  });

  it("records the setting when PDC owns the game profile", async () => {
    read.mockReturnValue(legacy(30) as never);
    owner.mockResolvedValue({
      supported: true, context_appid: "42", explicit_owner: "pdc", revision: 5,
    } as never);

    await applyFpsCap({ ...optionsFor, appid: "42" });

    expect(update).toHaveBeenCalledWith("42", 5, "legacyFrameRate", 60);
  });

  it("does not record when Steam owns the profile", async () => {
    read.mockReturnValue(legacy(30) as never);
    owner.mockResolvedValue({
      supported: true, context_appid: "42", explicit_owner: "steam", revision: 5,
    } as never);

    await applyFpsCap({ ...optionsFor, appid: "42" });

    expect(update).not.toHaveBeenCalled();
    expect(write).toHaveBeenCalled();
  });

  it("fails closed when the write is rejected", async () => {
    read.mockReturnValue(legacy(30) as never);
    write.mockResolvedValue({ status: "context_mismatch" } as never);

    expect(await applyFpsCap(optionsFor)).toEqual({ status: "failed" });
  });
});
