import { beforeEach, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ details: {} as any, detail: {} as any, moved: true }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("../api", () => ({
  getUpscalersGame: vi.fn(async () => { if (state.detail instanceof Error) throw state.detail; return state.detail; }),
  getUpscalersOverview: vi.fn(async () => ({ gpu: "rdna3", device: "x", preferred: "fsr-4.1.1", builds: [{ id: "fsr-4.1.1", engine: "optiscaler" }] })),
}));
vi.mock("../launch/steamApi", () => ({
  movedToWindows: () => state.moved,
  readAppDetails: vi.fn(async () => state.details),
  setWindowsVersion: vi.fn(async () => true),
  usesProton: (d: any) => d.compatName.includes("proton"),
}));
vi.mock("./pendingInstall", () => ({ cancelPendingInstall: vi.fn(), queueForWindowsVersion: vi.fn() }));

import { setWindowsVersion } from "../launch/steamApi";
import { cancelPendingInstall } from "./pendingInstall";
import { backToLinux, windowsState } from "./windowsVersion";

const game = { appid: "777", liveAppid: 777 } as any;
const windows = { native: false, updating: null, preferred: null, analysis: { target: "/game", inputs: {}, anti_cheat: false } };

beforeEach(() => {
  vi.clearAllMocks();
  state.moved = true;
  state.details = { compatName: "proton_11" };
  state.detail = windows;
});

it.each([
  ["Steam is still downloading", { ...windows, updating: "running" }, { state: "waiting" }],
  ["the folder still holds the Linux build", { ...windows, native: true }, { state: "waiting" }],
  ["the Windows build is ready", windows, { state: "ready", choice: expect.objectContaining({ build: "fsr-4.1.1" }) }],
  ["it carries an anti-cheat nobody accepted", { ...windows, analysis: { ...windows.analysis, anti_cheat: true } }, { state: "over", code: "anti_cheat" }],
  ["there is no executable to use", { ...windows, analysis: { ...windows.analysis, target: null } }, { state: "over", code: "no_exe", unsure: true }],
])("reads the wait when %s", async (_case, detail, expected) => {
  state.detail = detail;
  expect(await windowsState(game)).toEqual(expected);
});

it("ends the wait when the game is gone or back on Linux", async () => {
  state.detail = new Error("not_installed");
  expect(await windowsState(game)).toEqual({ state: "over", code: null, unsure: true });
  state.details = { compatName: "steamlinuxruntime" };
  expect(await windowsState(game)).toEqual({ state: "over", code: null });
});

it("cancels without touching a Proton the player had chosen", async () => {
  state.moved = false;
  expect(await backToLinux(game)).toBe(true);
  expect(cancelPendingInstall).toHaveBeenCalledWith("777");
  expect(setWindowsVersion).not.toHaveBeenCalled();
});
