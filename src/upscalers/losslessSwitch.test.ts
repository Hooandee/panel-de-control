// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getLsfgStatus: vi.fn(), getMakoStatus: vi.fn(), installLsfg: vi.fn(), installMako: vi.fn(), refreshFrameGenEngine: vi.fn(), setLsfgGame: vi.fn() }));
vi.mock("../api", () => api);
const branch = vi.hoisted(() => ({ readLosslessBranch: vi.fn(), switchLosslessBranch: vi.fn(), steamOnline: vi.fn(), queueLosslessUpdate: vi.fn() }));
vi.mock("./losslessBranch", async () => ({ ...(await vi.importActual<object>("./losslessBranch")), ...branch }));
const launch = vi.hoisted(() => ({ applyManagedLaunch: vi.fn() }));
vi.mock("./managedLaunch", () => launch);
const profiles = vi.hoisted(() => ({ saveMakoProfile: vi.fn() }));
vi.mock("./makoProfile", () => profiles);
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

import { convertMakoProfile, findDrift, lossless3Profile, lossless4Profile, makoSupportsLossless4, moveOtherGames, prepareVersion } from "./losslessSwitch";
import { currentSwitch, switchVersion } from "./losslessSwitchRunner";
import type { Lossless4Readiness, MakoProfile, MakoStatus } from "../api";

const ready: Lossless4Readiness = { ready: true, reason: null, branch_advice: null };
const unavailable: Lossless4Readiness = { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: "public" };
const mako = (version: string | null, lsfg4: Lossless4Readiness = ready, extra: Partial<MakoStatus> = {}): MakoStatus => ({
  installed: true, ready: true, supported: true, reason: null, dll: true, foreign: false, version: "4.6.0", profiles: {},
  v5: { installed: version !== null, ready: version !== null, reason: null, version, lsfg4 }, ...extra,
});
const mako4: MakoProfile = { engine: 4, enabled: true, mode: "adaptive", multiplier: 3, target_fps: 85, max_multiplier: 3, flow: "quality", performance: true };

beforeEach(() => {
  vi.useFakeTimers();
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.steamOnline.mockReturnValue(true);
  branch.queueLosslessUpdate.mockReturnValue(true);
  launch.applyManagedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: null });
  api.getLsfgStatus.mockResolvedValue({ installed: true, dll: "/lsfg-vk.dll", profiles: {} });
  profiles.saveMakoProfile.mockResolvedValue(null);
});
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); });

it("knows which Mako 5 builds run LSFG 4.0", () => {
  expect(["5.9.0", "5.10.0", "6.0.0"].map(makoSupportsLossless4)).toEqual([true, true, true]);
  expect(["5.8.9", "5.5.0", "", null].map(makoSupportsLossless4)).toEqual([false, false, false, false]);
});

it("carries a game's settings between Lossless Scaling 3.1, 4 and Mako 4.6", () => {
  expect(lossless4Profile({ name: "pdc-1", multiplier: 6, flow_scale: 0.5, performance: true })).toMatchObject({ engine: 5, lsfg4: true, multiplier: 5, flow: "performance" });
  expect(lossless4Profile({ name: "pdc-1", multiplier: 3, flow_scale: 0.6, flow_manual: true, performance: false })).toMatchObject({ multiplier: 3, flow: "manual", flow_scale: 0.6 });
  expect(lossless3Profile(lossless4Profile({ name: "pdc-1", multiplier: 4, flow_scale: 0.25, performance: false }))).toEqual({ multiplier: 4, flow_scale: 0.25, flow_manual: false, performance: true });
  const lsfg4 = convertMakoProfile(mako4, "lsfg4");
  expect(lsfg4).toMatchObject({ engine: 5, lsfg4: true, mode: "adaptive", target_fps: 85, multiplier: 3, flow: "quality", fg_mode: "balanced", performance: false });
  expect(convertMakoProfile(lsfg4, "mako4")).toMatchObject({ ...mako4, lsfg4: false });
});

it("Lossless Scaling 4: updates Mako, switches to the default branch, queues the download once and waits for the model", async () => {
  api.getMakoStatus
    .mockResolvedValueOnce(mako("5.8.0"))
    .mockResolvedValueOnce(mako("5.9.0"))
    .mockResolvedValueOnce(mako("5.9.0", unavailable))
    .mockResolvedValueOnce(mako("5.9.0", unavailable))
    .mockResolvedValue(mako("5.9.0"));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "updated", version: "5.9.0" });
  const phases: string[] = [];
  const done = prepareVersion("lsfg4", "1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(6000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(api.refreshFrameGenEngine).toHaveBeenCalledWith("mako5", true);
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "public");
  expect(branch.queueLosslessUpdate).toHaveBeenCalledOnce();
  expect(api.getMakoStatus).toHaveBeenCalledWith("1", "lsfg4");
  expect([...new Set(phases)]).toEqual(["engine", "branch", "download"]);
});

it("never touches the branch when Mako cannot be updated", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.8.0"));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "deferred" });
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_engine_deferred");
  expect(branch.readLosslessBranch).not.toHaveBeenCalled();
});

it("Mako 4.6: installs it, switches to lsfg-vk and waits until it reads the DLL", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus
    .mockResolvedValueOnce(mako("5.9.0", ready, { installed: false }))
    .mockResolvedValueOnce(mako("5.9.0", ready, { dll_compatible: false }))
    .mockResolvedValue(mako("5.9.0", ready, { dll_compatible: true }));
  const phases: string[] = [];
  const done = prepareVersion("mako4", "1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(api.installMako).toHaveBeenCalledWith(4);
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
  expect(api.getMakoStatus).toHaveBeenCalledWith("1", "mako4");
  expect([...new Set(phases)]).toEqual(["engine", "branch", "download"]);
});

it("Lossless Scaling 3.1: installs lsfg-vk when missing; already on lsfg-vk with its DLL, nothing to switch", async () => {
  api.getLsfgStatus.mockResolvedValueOnce({ installed: false, dll: "/lsfg-vk.dll", profiles: {} });
  await prepareVersion("lsfg3", "1", () => {});
  expect(api.installLsfg).toHaveBeenCalledOnce();
  expect(branch.readLosslessBranch).not.toHaveBeenCalled();
});

it("Mako 4.6 waits for a definite answer after a switch: a DLL it can't read would leave games without frames", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", ready, { dll_compatible: null }));
  let settled = false;
  const done = prepareVersion("mako4", "1", () => {}).finally(() => { settled = true; });
  await vi.advanceTimersByTimeAsync(30_000);
  expect(settled).toBe(false);
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", ready, { dll_compatible: true }));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBeTypeOf("function");
});

it("finds installed games set up for the branch Steam doesn't have, and nothing on ARM", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getLsfgStatus.mockResolvedValue({ installed: true, dll: null, profiles: { "20": {}, "21": {} } });
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", ready, { mako4_games: ["30"], lsfg4_games: ["40"] }));
  await expect(findDrift((appid) => appid !== "21")).resolves.toEqual({ to: "lsfg4", count: 2 });
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  await expect(findDrift(() => true)).resolves.toEqual({ to: "lsfg3", count: 1 });
  api.getMakoStatus.mockResolvedValue(mako("5.9.0"));
  await expect(findDrift(() => true)).resolves.toBeNull();
  api.getLsfgStatus.mockResolvedValue({ installed: true, arm: true, dll: "/native", profiles: { "20": {} } });
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  await expect(findDrift(() => true)).resolves.toBeNull();
});

it("says the other games weren't checked when they can't be listed, instead of failing the switch", async () => {
  api.getMakoStatus.mockRejectedValue(new Error("busy"));
  await expect(moveOtherGames("lsfg4", "1", null)).resolves.toEqual({ moved: 0, failed: 0, skipped: 0, unchecked: true });
});

it("without a game only brings the other games over", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", ready, { mako4_games: ["30"], profiles: { "30": mako4 } }));
  api.getLsfgStatus.mockResolvedValue({ installed: true, dll: null, profiles: {} });
  await expect(switchVersion("lsfg4", undefined, null, null)).resolves.toEqual({ moved: 1, failed: 0, skipped: 0 });
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("30", 30, expect.objectContaining({ engine: 5, lsfg4: true }), false, { consent: null });
});

it("goes ahead when the DLL check gives no answer: at once on the right branch, after twenty seconds after a switch", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", ready, { dll_compatible: null }));
  await prepareVersion("mako4", "1", () => {});
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();

  api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_unchecked", branch_advice: null }));
  const done = prepareVersion("lsfg4", "1", () => {});
  await vi.advanceTimersByTimeAsync(25_000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "public");
});

it("refuses while Steam is signed out, has no branch API or runs a game, and puts the branch back on timeout or cancel", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", unavailable));
  branch.steamOnline.mockReturnValue(false);
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_offline");
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();

  branch.steamOnline.mockReturnValue(true);
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: null, available: false, supported: false });
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg_branch_unsupported");
  (window as unknown as { SteamUIStore: unknown }).SteamUIStore = { MainRunningAppID: 7 };
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_game_running");
  delete (window as unknown as { SteamUIStore?: unknown }).SteamUIStore;

  // Steam answers the way back: lsfg-vk again on the read after it.
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true }).mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true });
  const phases: string[] = [];
  const timedOut = prepareVersion("lsfg4", "1", (phase) => phases.push(phase)).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(11 * 60_000);
  await expect(timedOut).resolves.toBe("lsfg4_timeout");
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "lsfg-vk");
  expect(phases[phases.length - 1]).toBe("restore");

  branch.switchLosslessBranch.mockRejectedValueOnce(new Error("lsfg_branch_timeout"));
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true }).mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true });
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg_branch_timeout");
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "lsfg-vk");
});

it("says so when Steam stays on the new branch after a failed switch (it went offline meanwhile)", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", unavailable));
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true }).mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValueOnce({ selected: "public", available: true, supported: true }).mockRejectedValue(new Error("lsfg_branch_failed"));
  const done = prepareVersion("lsfg4", "1", () => {}).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(1);
  branch.steamOnline.mockReturnValue(false);
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBe("lsfg4_branch_stuck");
});

it("runs one switch at a time across Panel and publishes its step", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", unavailable));
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus.mockResolvedValueOnce(mako("5.9.0")).mockResolvedValueOnce(mako("5.9.0", unavailable));
  let release: () => void = () => {};
  const first = switchVersion("lsfg4", "1", () => new Promise<void>((resolve) => { release = resolve; }), null);
  await vi.advanceTimersByTimeAsync(3000);
  expect(currentSwitch()).toMatchObject({ version: "lsfg4" });
  await expect(switchVersion("lsfg3", "2", null, null)).rejects.toThrow("lsfg4_busy");
  api.getMakoStatus.mockResolvedValue(mako("5.9.0"));
  await vi.advanceTimersByTimeAsync(3000);
  release();
  await vi.advanceTimersByTimeAsync(1);
  await expect(first).resolves.toEqual({ moved: 0, failed: 0, skipped: 0 });
  expect(currentSwitch()).toBeNull();
});

it("to Lossless Scaling 4: moves the 3.1 and Mako 4.6 games, skips uninstalled ones and counts failures", async () => {
  api.getLsfgStatus.mockResolvedValue({ installed: true, dll: null, profiles: { "1": {}, "20": { name: "pdc-20", multiplier: 3, flow_scale: 0.5, performance: true }, "21": { name: "pdc-21", multiplier: 2, flow_scale: 0.75, performance: true } } });
  api.getMakoStatus.mockImplementation(async (appid?: string) => mako("5.9.0", ready, { mako4_games: ["30", "31"], profiles: appid ? { [appid]: mako4 } : {} }));
  launch.applyManagedLaunch.mockImplementation(async (appid: string) => appid === "21" ? { ok: false, preserved: { env: [], wrappers: [] } } : { ok: true, preserved: { env: [], wrappers: [] } });
  profiles.saveMakoProfile.mockImplementation(async (appid: string) => { if (appid === "31") throw new Error("not_installed"); return null; });
  await expect(moveOtherGames("lsfg4", "1", null)).resolves.toEqual({ moved: 2, failed: 1, skipped: 1 });
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("20", 20, expect.objectContaining({ engine: 5, lsfg4: true, multiplier: 3, flow: "performance" }), false, expect.objectContaining({ reclaim: true }));
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("30", 30, expect.objectContaining({ engine: 5, lsfg4: true, mode: "adaptive", target_fps: 85 }), false, { consent: null });
  // 21 could not drop its lsfg-vk launch options: its new Mako profile is undone.
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("21", 21, { enabled: false }, false, expect.objectContaining({ restoring: true }));
});

it("to Mako 4.6 or 3.1: moves the Lossless Scaling 4 games, shortcuts included", async () => {
  const lsfg4 = convertMakoProfile(mako4, "lsfg4");
  api.getMakoStatus.mockImplementation(async (appid?: string) => mako("5.9.0", ready, { lsfg4_games: ["40", "3000000000"], profiles: appid ? { [appid]: lsfg4 } : {} }));
  await expect(moveOtherGames("mako4", "1", null)).resolves.toEqual({ moved: 2, failed: 0, skipped: 0 });
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("40", 40, expect.objectContaining({ engine: 4, lsfg4: false, multiplier: 3 }), false, { consent: null });
  profiles.saveMakoProfile.mockClear();
  await expect(moveOtherGames("lsfg3", "1", null)).resolves.toEqual({ moved: 2, failed: 0, skipped: 0 });
  expect(api.setLsfgGame).toHaveBeenCalledWith("3000000000", expect.objectContaining({ multiplier: 3, flow_scale: 1 }));
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("3000000000", 3000000000, expect.objectContaining({ enabled: false }), true, { consent: null });
});
