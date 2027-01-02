// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getLsfgStatus: vi.fn(), getMakoStatus: vi.fn(), installLsfg: vi.fn(), installMako: vi.fn(), refreshFrameGenEngine: vi.fn(), setLsfgGame: vi.fn() }));
vi.mock("../api", () => api);
const branch = vi.hoisted(() => ({ readLosslessBranch: vi.fn(), switchLosslessBranch: vi.fn(), steamOnline: vi.fn(), queueLosslessUpdate: vi.fn() }));
vi.mock("./losslessBranch", async () => ({ ...(await vi.importActual<object>("./losslessBranch")), ...branch }));
const launch = vi.hoisted(() => ({ applyManagedLaunch: vi.fn(), confirmed: vi.fn() }));
vi.mock("./managedLaunch", () => launch);
const steam = vi.hoisted(() => ({ readAppDetails: vi.fn(), writeLaunchOptions: vi.fn() }));
vi.mock("../launch/steamApi", () => steam);
const profiles = vi.hoisted(() => ({ saveMakoProfile: vi.fn() }));
vi.mock("./makoProfile", () => profiles);
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

import { losslessProfile, lsfgSupportsModel, mako4Profile, moveOtherGames, keepLosslessLaunch, prepareVersion, refreshLosslessLaunch } from "./losslessSwitch";
import { withLosslessLaunch } from "./losslessProfile";
import { currentSwitch, switchVersion } from "./losslessSwitchRunner";
import type { LsfgProfile, LsfgStatus, MakoProfile, MakoStatus } from "../api";

const mako = (extra: Partial<MakoStatus> = {}): MakoStatus => ({
  installed: true, ready: true, supported: true, reason: null, dll: true, foreign: false, version: "4.6.0", profiles: {}, ...extra,
});
const lsfg = (extra: Partial<LsfgStatus> = {}): LsfgStatus => ({
  installed: true, lossless: true, version: "lsfg-vk-2.1.0", dll: "/lsfg-vk.dll", lsfg4: true, profiles: {}, ...extra,
});
const mako4: MakoProfile = { engine: 4, enabled: true, mode: "adaptive", multiplier: 3, target_fps: 85, max_multiplier: 3, flow: "quality", performance: true };
// Lossless Scaling 4 as an earlier Panel set it up, on Mako 5.9.
const onMako: MakoProfile = { ...mako4, engine: 5, lsfg4: true, fg_mode: "balanced", performance: false };

beforeEach(() => {
  vi.useFakeTimers();
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  branch.steamOnline.mockReturnValue(true);
  branch.queueLosslessUpdate.mockReturnValue(true);
  launch.applyManagedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  launch.confirmed.mockResolvedValue(true);
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: null });
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako());
  profiles.saveMakoProfile.mockResolvedValue(null);
  steam.readAppDetails.mockResolvedValue({ launch: "" });
});
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); });

it("knows which lsfg-vk builds pick a model", () => {
  expect(["2.1.0", "lsfg-vk-2.1.0", "2.10.0", "3.0.0"].map(lsfgSupportsModel)).toEqual([true, true, true, true]);
  expect(["2.0.0", "lsfg-vk-2.0.9", "", null].map(lsfgSupportsModel)).toEqual([false, false, false, false]);
});

it("carries a game's settings off Lossless Scaling 4 on Mako and from Mako 5 to Mako 4.6", () => {
  expect(losslessProfile(onMako)).toEqual({ multiplier: 3, flow_scale: 1, flow_manual: false, performance: true });
  expect(losslessProfile({ ...onMako, flow: "manual", flow_scale: 0.6 }, { name: "pdc-1", multiplier: 2, flow_scale: 0.5, performance: false })).toEqual({ multiplier: 3, flow_scale: 0.6, flow_manual: true, performance: false });
  expect(mako4Profile({ ...mako4, engine: 5, fg_mode: "quality", performance: false })).toMatchObject({ ...mako4, lsfg4: false });
  // lsfg-vk has no adaptive mode: the top multiplier stays.
  expect(losslessProfile({ ...onMako, mode: "adaptive", multiplier: 2, max_multiplier: 4 })).toMatchObject({ multiplier: 4 });
});

it("Lossless Scaling 4: updates lsfg-vk to 2.1, switches to lsfg-vk, queues the download once and waits for LSFG 4.0", async () => {
  api.getLsfgStatus
    .mockResolvedValueOnce(lsfg({ version: "lsfg-vk-2.0.0", lsfg4: false }))
    .mockResolvedValueOnce(lsfg({ version: "lsfg-vk-2.0.0", lsfg4: false }))
    .mockResolvedValueOnce(lsfg({ lsfg4: false }))
    .mockResolvedValueOnce(lsfg({ lsfg4: false }))
    .mockResolvedValueOnce(lsfg({ lsfg4: false }))
    .mockResolvedValue(lsfg());
  api.refreshFrameGenEngine.mockResolvedValue({ state: "updated", version: "2.1.0" });
  const phases: string[] = [];
  const done = prepareVersion("lsfg4", "1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(6000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(api.refreshFrameGenEngine).toHaveBeenCalledWith("lsfg", true);
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
  expect(branch.queueLosslessUpdate).toHaveBeenCalledOnce();
  expect([...new Set(phases)]).toEqual(["engine", "branch", "download"]);
});

it("never touches the branch when lsfg-vk cannot be updated", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ version: "lsfg-vk-2.0.0", lsfg4: false }));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "deferred" });
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_engine_deferred");
  expect(branch.readLosslessBranch).not.toHaveBeenCalled();
});

it("Mako 4.6: installs it, switches to lsfg-vk and waits until it reads the DLL", async () => {
  api.getMakoStatus
    .mockResolvedValueOnce(mako({ installed: false }))
    .mockResolvedValueOnce(mako({ dll_compatible: false }))
    .mockResolvedValue(mako({ dll_compatible: true }));
  const phases: string[] = [];
  const done = prepareVersion("mako4", "1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(api.installMako).toHaveBeenCalledWith(4);
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
  expect(api.getMakoStatus).toHaveBeenCalledWith("1", "mako4");
  expect([...new Set(phases)]).toEqual(["engine", "branch", "download"]);
});

it("Lossless Scaling 3.1: installs lsfg-vk when missing, needs no update, and with its DLL there switches nothing", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  api.getLsfgStatus.mockResolvedValueOnce(lsfg({ installed: false })).mockResolvedValue(lsfg({ version: "lsfg-vk-2.0.0", lsfg4: false }));
  await prepareVersion("lsfg3", "1", () => {});
  expect(api.installLsfg).toHaveBeenCalledOnce();
  expect(api.refreshFrameGenEngine).not.toHaveBeenCalled();
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("on ARM prepares the native layer with Steam offline and on the default branch", async () => {
  branch.steamOnline.mockReturnValue(false);
  api.getLsfgStatus.mockResolvedValue(lsfg({ arm: true, installed: false, version: null, dll: "/Lossless.dll", lsfg4: false }));
  await expect(prepareVersion("lsfg3", "1", () => {})).resolves.toBeTypeOf("function");
  expect(api.installLsfg).toHaveBeenCalledOnce();
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("moves Steam off the default branch even when a DLL left from lsfg-vk passes the check", async () => {
  await expect(prepareVersion("lsfg4", "1", () => {})).resolves.toBeTypeOf("function");
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
});

it("on lsfg-vk with a DLL still without LSFG 4.0: asks Steam for the update, then goes ahead and lsfg-vk runs 3.1 meanwhile", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  api.getLsfgStatus.mockResolvedValue(lsfg({ lsfg4: false }));
  let settled = false;
  const done = prepareVersion("lsfg4", "1", () => {}).finally(() => { settled = true; });
  await vi.advanceTimersByTimeAsync(10_000);
  expect(settled).toBe(false);
  expect(branch.queueLosslessUpdate).toHaveBeenCalledOnce();
  await vi.advanceTimersByTimeAsync(15_000);
  await expect(done).resolves.toBeTypeOf("function");
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("Mako 4.6 waits for a definite answer after a switch, and goes ahead at once on the right branch", async () => {
  api.getMakoStatus.mockResolvedValue(mako({ dll_compatible: null }));
  let settled = false;
  const done = prepareVersion("mako4", "1", () => {}).finally(() => { settled = true; });
  await vi.advanceTimersByTimeAsync(30_000);
  expect(settled).toBe(false);
  api.getMakoStatus.mockResolvedValue(mako({ dll_compatible: true }));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBeTypeOf("function");

  branch.switchLosslessBranch.mockClear();
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  api.getMakoStatus.mockResolvedValue(mako({ dll_compatible: null }));
  await prepareVersion("mako4", "1", () => {});
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("refuses while Steam is signed out, has no branch API or runs a game, and puts the branch back on timeout or cancel", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ dll: null, lsfg4: false }));
  branch.steamOnline.mockReturnValue(false);
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_offline");
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();

  branch.steamOnline.mockReturnValue(true);
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: null, available: false, supported: false });
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg_branch_unsupported");
  (window as unknown as { SteamUIStore: unknown }).SteamUIStore = { MainRunningAppID: 7 };
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg4_game_running");
  delete (window as unknown as { SteamUIStore?: unknown }).SteamUIStore;

  // Steam answers the way back: public again on the read after it.
  const phases: string[] = [];
  const timedOut = prepareVersion("lsfg4", "1", (phase) => phases.push(phase)).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(11 * 60_000);
  await expect(timedOut).resolves.toBe("lsfg4_timeout");
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "public");
  expect(phases[phases.length - 1]).toBe("restore");

  branch.switchLosslessBranch.mockRejectedValueOnce(new Error("lsfg_branch_timeout"));
  await expect(prepareVersion("lsfg4", "1", () => {})).rejects.toThrow("lsfg_branch_timeout");
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "public");
});

it("says so when Steam stays on the new branch after a failed switch (it went offline meanwhile)", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ dll: null, lsfg4: false }));
  branch.readLosslessBranch.mockResolvedValueOnce({ selected: "public", available: true, supported: true }).mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValueOnce({ selected: "lsfg-vk", available: true, supported: true }).mockRejectedValue(new Error("lsfg_branch_failed"));
  const done = prepareVersion("lsfg4", "1", () => {}).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(1);
  branch.steamOnline.mockReturnValue(false);
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toBe("lsfg4_branch_stuck");
});

it("runs one switch at a time across Panel and publishes its step", async () => {
  api.getLsfgStatus.mockResolvedValueOnce(lsfg()).mockResolvedValueOnce(lsfg()).mockResolvedValue(lsfg({ lsfg4: false }));
  let release: () => void = () => {};
  const first = switchVersion("lsfg4", "1", () => new Promise<void>((resolve) => { release = resolve; }), null);
  await vi.advanceTimersByTimeAsync(3000);
  expect(currentSwitch()).toMatchObject({ version: "lsfg4" });
  await expect(switchVersion("lsfg3", "2", async () => {}, null)).rejects.toThrow("lsfg4_busy");
  api.getLsfgStatus.mockResolvedValue(lsfg());
  await vi.advanceTimersByTimeAsync(3000);
  release();
  await vi.advanceTimersByTimeAsync(1);
  await expect(first).resolves.toEqual({ moved: 0, failed: 0, skipped: 0 });
  expect(currentSwitch()).toBeNull();
});

it("says the other games weren't checked when they can't be listed, instead of failing the switch", async () => {
  api.getMakoStatus.mockRejectedValue(new Error("busy"));
  await expect(moveOtherGames("1", null)).resolves.toEqual({ moved: 0, failed: 0, skipped: 0, unchecked: true });
});

it("moves the games on Lossless Scaling 4 through Mako to lsfg-vk's, shortcuts included, skipping uninstalled ones", async () => {
  api.getMakoStatus.mockImplementation(async (appid?: string) => mako({ lsfg4_games: ["1", "40", "41", "3000000000"], profiles: appid ? { [appid]: onMako } : {} }));
  launch.applyManagedLaunch.mockImplementation(async (appid: string) => { if (appid === "41") throw new Error("not_installed"); return { ok: true, preserved: { env: [], wrappers: [] } }; });
  await expect(moveOtherGames("1", null)).resolves.toEqual({ moved: 2, failed: 0, skipped: 1, to: "lsfg4" });
  expect(api.setLsfgGame).toHaveBeenCalledWith("40", { multiplier: 3, flow_scale: 1, flow_manual: false, performance: true, model: "lsfg-4.0" });
  expect(api.setLsfgGame).not.toHaveBeenCalledWith("1", expect.anything());
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("3000000000", 3000000000, expect.objectContaining({ enabled: false }), true, { consent: null, restoring: false });
  // 41 could not take its lsfg-vk launch options: its Mako profile stays as it was.
  expect(profiles.saveMakoProfile).not.toHaveBeenCalledWith("41", 41, expect.anything(), false, expect.anything());
});

it("moves them to Mako 4.6 Lossless, which reads the same branch, when Panel's lsfg-vk can't take them", async () => {
  api.getMakoStatus.mockImplementation(async (appid?: string) => mako({ lsfg4_games: ["40"], profiles: appid ? { [appid]: onMako } : {} }));
  api.getLsfgStatus.mockResolvedValue(lsfg({ version: "lsfg-vk-2.0.0" }));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "deferred" });
  await expect(moveOtherGames("1", null)).resolves.toEqual({ moved: 1, failed: 0, skipped: 0, to: "mako4" });
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("40", 40, expect.objectContaining({ engine: 4, lsfg4: false, multiplier: 3 }), false, { consent: null, restoring: false });
});

it("leaves those games alone when neither lsfg-vk nor Mako 4.6 can run them", async () => {
  api.getMakoStatus.mockResolvedValue(mako({ supported: false, lsfg4_games: ["40"] }));
  api.getLsfgStatus.mockResolvedValue(lsfg({ version: "lsfg-vk-2.0.0" }));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "deferred" });
  await expect(moveOtherGames("1", null)).resolves.toEqual({ moved: 0, failed: 1, skipped: 0 });
  expect(profiles.saveMakoProfile).not.toHaveBeenCalled();
});

it("keeps an lsfg-vk profile a migrated game already had when its move is undone", async () => {
  const existing: LsfgProfile = { name: "pdc-40", multiplier: 4, flow_scale: 0.5, performance: false };
  api.getMakoStatus.mockImplementation(async (appid?: string) => mako({ lsfg4_games: ["40"], profiles: appid ? { [appid]: onMako } : {} }));
  api.getLsfgStatus.mockResolvedValue(lsfg({ profiles: { "40": existing } }));
  profiles.saveMakoProfile.mockRejectedValueOnce(new Error("mako_conflict"));
  await expect(moveOtherGames("1", null)).resolves.toMatchObject({ moved: 0, failed: 1 });
  expect(api.setLsfgGame).toHaveBeenLastCalledWith("40", existing);
});

it("hides HDR in the games left washed out, retrying what Steam refused and never while a game runs", async () => {
  const env = { ENABLE_GAMESCOPE_WSI: "0", DXVK_HDR: "0", LSFGVK_PROFILE: "pdc-1" };
  const written = () => launch.applyManagedLaunch.mock.calls.map(call => call[0]);
  api.getLsfgStatus.mockResolvedValue(lsfg({ outdated_launch: { "1": env, "2": env } }));
  launch.applyManagedLaunch.mockResolvedValueOnce({ ok: false, preserved: { env: [], wrappers: [] } });
  vi.stubGlobal("SteamUIStore", { MainRunningAppID: 7 });
  const refreshed = refreshLosslessLaunch(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(600_000);
  expect(written()).toEqual([]);
  vi.unstubAllGlobals();
  await vi.advanceTimersByTimeAsync(60_000);
  expect(written()).toEqual(["1", "2"]);
  await vi.advanceTimersByTimeAsync(60_000);
  await refreshed;
  expect(written()).toEqual(["1", "2", "1"]);
  expect(launch.applyManagedLaunch.mock.calls[0][3]).toEqual({ env });
  // lsfg-vk's own config may carry the user's edits: saving the profile would write it again.
  expect(api.setLsfgGame).not.toHaveBeenCalled();
});

it("clears the options of a game whose profile is gone, even next to parameters of the user", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ outdated_launch: { "3776406476": {} } }));
  await refreshLosslessLaunch(new AbortController().signal);
  expect(launch.applyManagedLaunch).toHaveBeenCalledWith("3776406476", 3776406476, "lsfg", { env: {} },
    expect.objectContaining({ isNonSteam: true, requireComplete: false, restoring: true, refresh: true }));
});

it("lets the shortcuts an earlier Panel left without starting start again, and touches no other", async () => {
  const options: Record<number, string> = { 3776406476: "%command% run com.heroicgameslauncher.hgl", 3888026043: "%command% -dx12", 3000000001: "A=1 %command% run app", 292030: "%command% -novid" };
  steam.readAppDetails.mockImplementation(async (appid: number) => ({ launch: options[appid] }));
  steam.writeLaunchOptions.mockReturnValue(true);
  api.getLsfgStatus.mockResolvedValue(lsfg({ saved_profiles: Object.fromEntries(["3776406476", "3000000001", "292030"].map((appid) => [appid, { name: `pdc-${appid}`, multiplier: 2, flow_scale: 1, performance: false }])) }));
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "3888026043": { ...mako4, enabled: false } } }));
  await refreshLosslessLaunch(new AbortController().signal);
  expect(steam.writeLaunchOptions.mock.calls).toEqual([[3776406476, "run com.heroicgameslauncher.hgl", true, true], [3888026043, "-dx12", true, true]]);
});

it("never writes an old answer over a change the user makes meanwhile", async () => {
  const old = { ENABLE_GAMESCOPE_WSI: "0", DXVK_HDR: "0", LSFGVK_PROFILE: "pdc-1" };
  const order: string[] = [];
  let answer!: (status: LsfgStatus) => void;
  api.getLsfgStatus.mockResolvedValueOnce(lsfg({ outdated_launch: { "1": old } }))
    .mockImplementationOnce(() => new Promise(resolve => { answer = resolve; }));
  launch.applyManagedLaunch.mockImplementation(async () => { order.push("refresh"); return { ok: true, preserved: { env: [], wrappers: [] } }; });
  const refreshed = refreshLosslessLaunch(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(0);
  const manual = withLosslessLaunch("1", async () => { order.push("user"); });
  await expect(withLosslessLaunch("2", async () => "other game")).resolves.toBe("other game");
  await vi.advanceTimersByTimeAsync(0);
  answer(lsfg({ outdated_launch: { "1": old } }));
  await Promise.all([refreshed, manual]);
  expect(order).toEqual(["refresh", "user"]);
});

it("saves again the games on Mako whose launcher is gone, by the shortcut's own id, and only once", async () => {
  api.getMakoStatus.mockResolvedValue(mako({ broken: ["12345678901234567890"], profile_games: { "12345678901234567890": "3776406476" }, profiles: { "12345678901234567890": mako4 } }));
  const refreshed = refreshLosslessLaunch(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(600_000);
  await refreshed;
  expect(profiles.saveMakoProfile).toHaveBeenCalledExactlyOnceWith("3776406476", 3776406476, "stored", true, expect.objectContaining({ restoreMissing: true }));
});

it("looks at the launch options again when the screen in use gains or loses HDR, and at nothing else it reports", async () => {
  const display = { is_primary: true, is_enabled: true, is_hdr_capable: false };
  let changed!: () => void;
  const unregister = vi.fn();
  // Steam may not know its screens yet when Panel starts.
  const GetState = vi.fn(async () => ({ displays: [display] })).mockRejectedValueOnce(new Error("not ready"));
  vi.stubGlobal("SystemDisplayManagerStore", { GetState });
  vi.stubGlobal("SteamClient", { System: { DisplayManager: { RegisterForStateChanges: (call: () => void) => { changed = call; return { unregister }; } } } });
  const env = { ENABLE_GAMESCOPE_WSI: "1", LSFGVK_PROFILE: "pdc-1" };
  const stop = new AbortController();
  keepLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(60_000);
  const reads = api.getLsfgStatus.mock.calls.length;
  changed();
  await vi.advanceTimersByTimeAsync(60_000);
  expect(api.getLsfgStatus).toHaveBeenCalledTimes(reads);
  api.getLsfgStatus.mockResolvedValue(lsfg({ outdated_launch: { "1": env } }));
  display.is_hdr_capable = true;
  changed();
  changed();
  await vi.advanceTimersByTimeAsync(60_000);
  expect(launch.applyManagedLaunch).toHaveBeenCalledExactlyOnceWith("1", 1, "lsfg", { env }, expect.objectContaining({ refresh: true }));
  stop.abort();
  expect(unregister).toHaveBeenCalledOnce();
  vi.unstubAllGlobals();
});

it("still refreshes the launch options on a Steam that reports no screens", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ outdated_launch: { "1": { LSFGVK_PROFILE: "pdc-1" } } }));
  const stop = new AbortController();
  keepLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  expect(launch.applyManagedLaunch).toHaveBeenCalledOnce();
  stop.abort();
});

it("tries again while the screen in use can't be read, and soon after a game closes", async () => {
  const env = { LSFGVK_PROFILE: "pdc-1" };
  api.getLsfgStatus.mockResolvedValue(lsfg({ hdr_screen: null }));
  const stop = new AbortController();
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  vi.stubGlobal("SteamUIStore", { MainRunningAppID: 7 });
  api.getLsfgStatus.mockResolvedValue(lsfg({ hdr_screen: true, outdated_launch: { "1": env } }));
  await vi.advanceTimersByTimeAsync(120_000);
  expect(launch.applyManagedLaunch).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
  await vi.advanceTimersByTimeAsync(5000);
  expect(launch.applyManagedLaunch).toHaveBeenCalledOnce();
  stop.abort();
});

it("rewrites a game it already refreshed once the variables it needs change", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ hdr_screen: null, outdated_launch: { "1": { DXVK_HDR: "0" } } }));
  const stop = new AbortController();
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  api.getLsfgStatus.mockResolvedValue(lsfg({ hdr_screen: true, outdated_launch: { "1": { ENABLE_GAMESCOPE_WSI: "1" } } }));
  await vi.advanceTimersByTimeAsync(60_000);
  expect(launch.applyManagedLaunch.mock.calls.map((call) => call[3].env)).toEqual([{ DXVK_HDR: "0" }, { ENABLE_GAMESCOPE_WSI: "1" }]);
  stop.abort();
});

it("stops reading shortcuts and installs nothing once cancelled", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ installed: false, profiles: { "1": {} as LsfgProfile }, saved_profiles: { "3000000000": {} as LsfgProfile, "3000000001": {} as LsfgProfile } }));
  const stop = new AbortController();
  steam.readAppDetails.mockImplementation(async () => { stop.abort(); return { launch: "" }; });
  await refreshLosslessLaunch(stop.signal);
  expect(steam.readAppDetails).toHaveBeenCalledOnce();
  expect(api.installLsfg).not.toHaveBeenCalled();
});

it("leaves no abort listener behind while it waits for a game to close", async () => {
  vi.stubGlobal("SteamUIStore", { MainRunningAppID: 7 });
  const stop = new AbortController();
  const added = vi.spyOn(stop.signal, "addEventListener");
  const removed = vi.spyOn(stop.signal, "removeEventListener");
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(60_000);
  expect(added.mock.calls.length - removed.mock.calls.length).toBe(1);
  stop.abort();
  vi.unstubAllGlobals();
});

it("cancels a write that is already on its way when the refresh is cancelled or a game starts", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ outdated_launch: { "1": { DXVK_HDR: "0" } } }));
  const stop = new AbortController();
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(0);
  const { cancelled } = launch.applyManagedLaunch.mock.calls[0][4];
  expect(cancelled()).toBe(false);
  vi.stubGlobal("SteamUIStore", { MainRunningAppID: 7 });
  expect(cancelled()).toBe(true);
  vi.unstubAllGlobals();
  stop.abort();
  expect(cancelled()).toBe(true);
});

it("looks for a Mako shortcut by its own id, not by its profile's", async () => {
  api.getMakoStatus.mockResolvedValue(mako({ profile_games: { "12345678901234567890": "3776406476" }, profiles: { "12345678901234567890": mako4 } }));
  await refreshLosslessLaunch(new AbortController().signal);
  expect(steam.readAppDetails).toHaveBeenCalledWith(3776406476, 1200, false);
});

it("refreshes on the first screen it can read when an earlier read failed", async () => {
  const GetState = vi.fn(async () => ({ displays: [{ is_primary: true, is_enabled: true, is_hdr_capable: true }] })).mockRejectedValueOnce(new Error("not ready"));
  vi.stubGlobal("SystemDisplayManagerStore", { GetState });
  vi.stubGlobal("SteamClient", { System: { DisplayManager: { RegisterForStateChanges: () => ({}) } } });
  const stop = new AbortController();
  keepLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  const reads = api.getLsfgStatus.mock.calls.length;
  await vi.advanceTimersByTimeAsync(6000);
  expect(api.getLsfgStatus.mock.calls.length).toBeGreaterThan(reads);
  expect(api.getLsfgStatus).toHaveBeenLastCalledWith(true);
  stop.abort();
  vi.unstubAllGlobals();
});

it("never writes launch options Steam only has in its cache", async () => {
  steam.readAppDetails.mockImplementation(async (_appid: number, _timeout?: number, cache = true) => cache ? { launch: "%command% -old" } : null);
  steam.writeLaunchOptions.mockReturnValue(true);
  api.getLsfgStatus.mockResolvedValue(lsfg({ saved_profiles: { "3000000000": {} as LsfgProfile } }));
  const stop = new AbortController();
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  expect(steam.writeLaunchOptions).not.toHaveBeenCalled();
  stop.abort();
});

it("comes back to a shortcut it could not read after repairing the layer", async () => {
  const profile = {} as LsfgProfile;
  api.getLsfgStatus.mockResolvedValueOnce(lsfg({ installed: false, profiles: { "1": profile }, saved_profiles: { "3000000000": profile } }))
    .mockResolvedValue(lsfg({ saved_profiles: { "3000000000": profile } }));
  api.installLsfg.mockResolvedValue(lsfg());
  steam.readAppDetails.mockResolvedValueOnce(null).mockResolvedValue({ launch: "%command% run app" });
  steam.writeLaunchOptions.mockReturnValue(true);
  const refreshed = refreshLosslessLaunch(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(60_000);
  await refreshed;
  expect(steam.writeLaunchOptions).toHaveBeenCalledExactlyOnceWith(3000000000, "run app", true, true);
});

it("asks Steam for nothing by a launch identity whose game is unknown", async () => {
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "12345678901234567890": mako4 } }));
  await refreshLosslessLaunch(new AbortController().signal);
  expect(steam.readAppDetails).not.toHaveBeenCalled();
});

it("does not replace the layer under a game that has just started", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ installed: false, profiles: { "1": {} as LsfgProfile }, saved_profiles: { "3000000000": {} as LsfgProfile } }));
  steam.readAppDetails.mockImplementation(async () => { vi.stubGlobal("SteamUIStore", { MainRunningAppID: 7 }); return { launch: "" }; });
  const stop = new AbortController();
  void refreshLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  expect(api.installLsfg).not.toHaveBeenCalled();
  stop.abort();
  vi.unstubAllGlobals();
});

it("finishes a Mako game cut short after its files were put back", async () => {
  const key = "12345678901234567890", game = "3776406476";
  const broken = mako({ broken: [key], profile_games: { [key]: game }, profiles: { [key]: mako4 } });
  api.getMakoStatus.mockResolvedValueOnce(broken).mockResolvedValue({ ...broken, broken: [] });
  profiles.saveMakoProfile.mockRejectedValueOnce(new Error("launch_failed")).mockResolvedValue(mako4);
  const refreshed = refreshLosslessLaunch(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(120_000);
  await refreshed;
  expect(profiles.saveMakoProfile).toHaveBeenCalledTimes(2);
  expect(profiles.saveMakoProfile).toHaveBeenLastCalledWith(game, Number(game), "stored", true, expect.objectContaining({ unfinished: true }));
});

const connectScreens = (display: object) => {
  let changed!: () => void;
  vi.stubGlobal("SystemDisplayManagerStore", { GetState: async () => ({ displays: [display] }) });
  vi.stubGlobal("SteamClient", { System: { DisplayManager: { RegisterForStateChanges: (call: () => void) => { changed = call; return {}; } } } });
  return () => changed();
};

it("looks at a new screen even while an earlier question never gets its answer", async () => {
  const display = { is_primary: true, is_enabled: true, is_hdr_capable: false };
  const changed = connectScreens(display);
  const env = { ENABLE_GAMESCOPE_WSI: "1" };
  api.getLsfgStatus.mockReturnValueOnce(new Promise(() => {})).mockResolvedValue(lsfg({ outdated_launch: { "1": env } }));
  const stop = new AbortController();
  keepLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  display.is_hdr_capable = true;
  changed();
  await vi.advanceTimersByTimeAsync(10_000);
  expect(launch.applyManagedLaunch).toHaveBeenCalledWith("1", 1, "lsfg", { env }, expect.anything());
  stop.abort();
  vi.unstubAllGlobals();
});

it("asks again when Steam does not say yet whether a new screen has HDR", async () => {
  const display: { is_enabled: boolean; is_hdr_capable?: boolean } = { is_enabled: true, is_hdr_capable: false };
  const changed = connectScreens(display);
  const stop = new AbortController();
  keepLosslessLaunch(stop.signal);
  await vi.advanceTimersByTimeAsync(1000);
  const reads = api.getLsfgStatus.mock.calls.length;
  delete display.is_hdr_capable;
  changed();
  await vi.advanceTimersByTimeAsync(7000);
  display.is_hdr_capable = true;
  await vi.advanceTimersByTimeAsync(7000);
  expect(api.getLsfgStatus.mock.calls.length).toBeGreaterThan(reads);
  stop.abort();
  vi.unstubAllGlobals();
});
