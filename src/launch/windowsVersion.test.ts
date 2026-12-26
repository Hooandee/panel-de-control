// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from "vitest";
import { movedToWindows, setWindowsVersion } from "./steamApi";

const game = { strCompatToolName: "steamlinuxruntime", nCompatToolPriority: 85, vecPlatforms: ["windows", "osx", "linux"] };
let details = { ...game };
const specify = vi.fn((_appid: number, tool: string) => {
  details = { ...details, strCompatToolName: tool || "steamlinuxruntime", nCompatToolPriority: tool ? 250 : 85 };
});

beforeEach(() => {
  details = { ...game };
  specify.mockClear();
  localStorage.clear();
  vi.stubGlobal("SteamClient", { Apps: {
    SpecifyCompatTool: specify,
    RegisterForAppDetails: (_appid: number, callback: (d: typeof details) => void) => { callback(details); return { unregister() {} }; },
  } });
});

it("moves a Linux game to Windows and back", async () => {
  expect(await setWindowsVersion(391220, true)).toBe(true);
  expect(specify).toHaveBeenLastCalledWith(391220, "proton_11");
  expect(movedToWindows(391220)).toBe(true);
  expect(await setWindowsVersion(391220, false)).toBe(true);
  expect(specify).toHaveBeenLastCalledWith(391220, "");
  expect(movedToWindows(391220)).toBe(false);
});

it("leaves a game without a Windows build, and one already on Proton, as they are", async () => {
  details = { ...game, vecPlatforms: ["linux"] };
  expect(await setWindowsVersion(1, true)).toBe(false);
  details = { ...game, strCompatToolName: "proton_experimental", nCompatToolPriority: 250 };
  expect(await setWindowsVersion(1, true)).toBe(true);
  expect(specify).not.toHaveBeenCalled();
  expect(movedToWindows(1)).toBe(false);
});

it("does not undo a tool the player picked afterwards", async () => {
  await setWindowsVersion(391220, true);
  details = { ...details, strCompatToolName: "GE-Proton10-1" };
  specify.mockClear();
  expect(movedToWindows(391220, "GE-Proton10-1")).toBe(false);
  expect(await setWindowsVersion(391220, false)).toBe(true);
  expect(specify).not.toHaveBeenCalled();
});
