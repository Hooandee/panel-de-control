// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ getMakoStatus: vi.fn(), getUpscalerLaunchReceipt: vi.fn(), setMakoGame: vi.fn(), readAppDetails: vi.fn(), applyManagedLaunch: vi.fn(), setUpscalerLaunchReceipt: vi.fn() }));
vi.mock("../api", () => api);
vi.mock("../launch/steamApi", () => api);
vi.mock("./managedLaunch", () => api);
import { saveMakoProfile } from "./makoProfile";
import { setUiEventSink } from "../system/uiEvents";
const previous = { enabled: true, scaling_enabled: true, scaling_factor: 1.5, scaling_sharpness: 0.3, mode: "fixed", multiplier: 3, target_fps: 120, max_multiplier: 3, flow: "quality", performance: false };
beforeEach(() => {
  vi.resetAllMocks();
  api.getMakoStatus.mockResolvedValue({ profiles: { "1": previous } });
  api.setMakoGame.mockResolvedValue({ profile: previous, env: { MAKO_CONFIG: "/home/deck/test config" }, wrappers: ["/home/deck/mako-launch"] });
  api.applyManagedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
});
it("keeps launch ownership when only frame generation is disabled", async () => {
  await saveMakoProfile("1", 1, { enabled: false });
  expect(api.setMakoGame).toHaveBeenCalledWith("1", { enabled: false });
  expect(api.applyManagedLaunch).toHaveBeenCalledWith("1", 1, "mako", expect.objectContaining({ env: { MAKO_CONFIG: "'/home/deck/test config'" }, wrappers: ["/home/deck/mako-launch"] }), { isNonSteam: false, requireComplete: true, restoreMissing: false, consent: null, restoring: false, refresh: false });
});
it("restores both parts of the profile when the launch change fails", async () => {
  api.applyManagedLaunch.mockResolvedValue({ ok: false, pending: false });
  await expect(saveMakoProfile("1", 1, { scaling_sharpness: 0.9 })).rejects.toThrow("launch_failed");
  expect(api.setMakoGame).toHaveBeenLastCalledWith("1", previous);
});
it("reports a missing shortcut before Mako activation without logging the launch command", async () => {
  const sink = vi.fn();
  setUiEventSink(sink);
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.readAppDetails.mockResolvedValue(null);
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  try {
    await expect(saveMakoProfile("2627674104", 2627674104, { enabled: true, engine: 5 }, true)).rejects.toThrow("launch_failed");
  } finally {
    setUiEventSink(null);
  }
  expect(api.setMakoGame).not.toHaveBeenCalled();
  expect(sink).toHaveBeenCalledWith("upscalers", "mako_save", JSON.stringify({
    appid: 2627674104, nonSteam: true, engine: 5, stage: "shortcut", code: "launch_failed",
  }), false);
});
it("retains pending launch recovery instead of rolling back an activation blindly", async () => {
  api.applyManagedLaunch.mockResolvedValue({ ok: false, pending: true });
  await expect(saveMakoProfile("1", 1, { scaling_enabled: true })).rejects.toThrow("launch_failed");
  expect(api.setMakoGame).toHaveBeenCalledTimes(1);
});
it("creates spatial-only profiles without accidentally enabling frame generation", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch: "MANGOHUD=1 %command% -dx12" });
  await saveMakoProfile("1", 1, { scaling_enabled: true, scaling_sharpness: 0.4 });
  expect(api.setMakoGame).toHaveBeenCalledWith("1", { enabled: false, scaling_enabled: true, scaling_sharpness: 0.4 });
});
it.each([
  ["turned off", {}, null],
  ["left without scaling or frames", { "1": { ...previous, enabled: false, scaling_enabled: false } }, { ...previous, enabled: false, scaling_enabled: false }],
  ["changed", { "1": { ...previous, multiplier: 2 } }, { ...previous, multiplier: 2 }],
])("putting the launch options back never turns on again a game %s meanwhile", async (_case, profiles, saved) => {
  api.getMakoStatus.mockResolvedValue({ profiles, broken: [] });
  await saveMakoProfile("1", 1, "stored", false, { restoreMissing: true, consent: null });
  if (saved) expect(api.setMakoGame).toHaveBeenCalledExactlyOnceWith("1", saved);
  else expect(api.setMakoGame).not.toHaveBeenCalled();
});
it("a repair in the background leaves alone a game already working by then", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: { "1": previous }, broken: [] });
  await saveMakoProfile("1", 1, "stored", false, { refresh: true, consent: null });
  expect(api.setMakoGame).not.toHaveBeenCalled();
});

it.each([["status", 0], ["profile", 1]])("leaves the launch options alone when the refresh is cancelled during the %s step", async (step, saves) => {
  let cancelled = false;
  const stored = { profiles: { "1": previous }, broken: ["1"] };
  api.getMakoStatus.mockImplementation(async () => { cancelled ||= step === "status"; return stored; });
  api.setMakoGame.mockImplementation(async () => { cancelled = true; return { profile: previous, env: {}, wrappers: [] }; });
  api.applyManagedLaunch.mockImplementation(async (...args) => ({ ok: !args[4].cancelled?.(), preserved: { env: [], wrappers: [] } }));
  await expect(saveMakoProfile("1", 1, "stored", false, { refresh: true, cancelled: () => cancelled })).rejects.toThrow("launch_failed");
  expect(api.applyManagedLaunch).toHaveBeenCalledTimes(saves);
});
