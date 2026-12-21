// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getLsfgStatus: vi.fn(), getMakoStatus: vi.fn(), installMako: vi.fn(), refreshFrameGenEngine: vi.fn(), setLsfgGame: vi.fn() }));
vi.mock("../api", () => api);
const branch = vi.hoisted(() => ({ readLosslessBranch: vi.fn(), switchLosslessBranch: vi.fn() }));
vi.mock("./losslessBranch", async () => ({ ...(await vi.importActual<object>("./losslessBranch")), ...branch }));
const launch = vi.hoisted(() => ({ applyManagedLaunch: vi.fn() }));
vi.mock("./managedLaunch", () => launch);
const profiles = vi.hoisted(() => ({ saveMakoProfile: vi.fn() }));
vi.mock("./makoProfile", () => profiles);
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

import { lossless3Profile, lossless4Profile, makoSupportsLossless4, moveGamesToLossless3, moveGamesToLossless4, moveGamesToMako4, moveMako4GamesToLossless4, prepareLossless3, prepareLossless4, prepareMako4 } from "./lossless4";
import type { Lossless4Readiness, LsfgStatus, MakoStatus } from "../api";

const ready: Lossless4Readiness = { ready: true, reason: null, branch_advice: null };
const mako = (version: string | null, lsfg4: Lossless4Readiness = ready): MakoStatus => ({
  installed: false, ready: false, supported: true, reason: null, dll: true, foreign: false, version: null, profiles: {},
  v5: { installed: version !== null, ready: version !== null, reason: null, version, lsfg4 },
});

beforeEach(() => {
  vi.useFakeTimers();
  branch.readLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  launch.applyManagedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: null });
  profiles.saveMakoProfile.mockResolvedValue(null);
});
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); });

it("knows which Mako 5 builds run LSFG 4.0", () => {
  expect(["5.9.0", "5.10.0", "6.0.0"].map(makoSupportsLossless4)).toEqual([true, true, true]);
  expect(["5.8.9", "5.5.0", "", null].map(makoSupportsLossless4)).toEqual([false, false, false, false]);
});

it("carries a game's Lossless Scaling 3.1 settings over to 4 and back", () => {
  expect(lossless4Profile({ name: "pdc-1", multiplier: 6, flow_scale: 0.5, performance: true })).toMatchObject({ engine: 5, lsfg4: true, multiplier: 5, flow: "performance" });
  expect(lossless4Profile({ name: "pdc-1", multiplier: 3, flow_scale: 0.6, flow_manual: true, performance: false })).toMatchObject({ multiplier: 3, flow: "manual", flow_scale: 0.6 });
  expect(lossless4Profile()).toMatchObject({ multiplier: 2, flow: "balanced", performance: false });
  expect(lossless3Profile(lossless4Profile({ name: "pdc-1", multiplier: 4, flow_scale: 0.25, performance: false }))).toEqual({ multiplier: 4, flow_scale: 0.25, flow_manual: false, performance: true });
});

it("switches Steam to the default branch, updates Mako and waits for Steam's download", async () => {
  api.getMakoStatus
    .mockResolvedValueOnce(mako("5.8.0", { ready: false, reason: "mako_update", branch_advice: null }))
    .mockResolvedValueOnce(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: "public" }))
    .mockResolvedValueOnce(mako("5.9.0"));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "updated", version: "5.9.0" });
  const phases: string[] = [];
  const done = prepareLossless4("1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toMatchObject({ status: { v5: { version: "5.9.0", lsfg4: ready } } });
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "public");
  expect(api.refreshFrameGenEngine).toHaveBeenCalledWith("mako5", true);
  expect(api.getMakoStatus).toHaveBeenCalledWith("1", true);
  expect(phases).toEqual(["engine", "branch", "download"]);
});

it("installs Mako 5 when missing and leaves the branch alone when it is already the default", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus.mockResolvedValueOnce(mako(null)).mockResolvedValueOnce(mako("5.9.0"));
  await prepareLossless4("1", () => {});
  expect(api.installMako).toHaveBeenCalledWith(5);
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
  expect(api.refreshFrameGenEngine).not.toHaveBeenCalled();
});

it("gives up after ten minutes without the model instead of waiting forever", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: "public" }));
  const done = prepareLossless4("1", () => {});
  const failed = expect(done).rejects.toThrow("lsfg4_timeout");
  await vi.advanceTimersByTimeAsync(10 * 60_000 + 6000);
  await failed;
});

it("stops waiting when the row goes away", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_dll_missing", branch_advice: null }));
  const controller = new AbortController();
  const done = prepareLossless4("1", () => {}, controller.signal);
  const failed = expect(done).rejects.toThrow("lsfg4_cancelled");
  await vi.advanceTimersByTimeAsync(100);
  controller.abort();
  await vi.advanceTimersByTimeAsync(3000);
  await failed;
});

it("does not report Mako 5.9 ready when the update is deferred", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.8.0"));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "deferred", version: "5.8.0", blocker: "game_running" });
  await expect(prepareLossless4("1", () => {})).rejects.toThrow("lsfg4_engine_deferred");
});

it("moves every other Lossless Scaling 3.1 game to 4 and counts the ones it could not", async () => {
  const lsfg = { profiles: { "1": { multiplier: 2 }, "20": { multiplier: 3, flow_scale: 1 }, "30": { multiplier: 2, flow_scale: 0.75 } } } as unknown as LsfgStatus;
  profiles.saveMakoProfile.mockImplementation(async (appid: string, _live: number, config: { lsfg4?: boolean }) => {
    if (appid === "30" && config.lsfg4) throw new Error("mako_conflict");
    return null;
  });
  await expect(moveGamesToLossless4(lsfg, "1", null)).resolves.toEqual({ moved: 1, failed: 1 });
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith("20", 20, expect.objectContaining({ lsfg4: true, multiplier: 3, flow: "quality" }), false, expect.anything());
  expect(api.setLsfgGame).toHaveBeenCalledWith("20", null);
  expect(api.setLsfgGame).not.toHaveBeenCalledWith("30", null);
  expect(profiles.saveMakoProfile).not.toHaveBeenCalledWith("1", expect.anything(), expect.anything(), expect.anything(), expect.anything());
});

it("undoes a game's Mako profile when its Lossless Scaling 3.1 launch options cannot be removed", async () => {
  launch.applyManagedLaunch.mockResolvedValue({ ok: false, preserved: { env: [], wrappers: [] } });
  const lsfg = { profiles: { "20": { multiplier: 3, flow_scale: 0.75 } } } as unknown as LsfgStatus;
  await expect(moveGamesToLossless4(lsfg, "1", null)).resolves.toEqual({ moved: 0, failed: 1 });
  expect(profiles.saveMakoProfile).toHaveBeenLastCalledWith("20", 20, { enabled: false }, false, expect.objectContaining({ restoring: true }));
});

it("moves Lossless Scaling 4 games back to 3.1, shortcuts included", async () => {
  const shortcut = String(0x80000001);
  const profile = { ...lossless4Profile(), multiplier: 4 as const };
  api.getMakoStatus.mockResolvedValue({ ...mako("5.9.0"), profiles: { [shortcut]: profile } });
  const status = { ...mako("5.9.0"), lsfg4_games: ["1", shortcut] };
  await expect(moveGamesToLossless3(status, null, "1", null)).resolves.toEqual({ moved: 1, failed: 0 });
  expect(api.setLsfgGame).toHaveBeenCalledWith(shortcut, expect.objectContaining({ multiplier: 4, flow_scale: 0.75 }));
  expect(launch.applyManagedLaunch).toHaveBeenCalledWith(shortcut, 0x80000001, "lsfg", expect.anything(), expect.objectContaining({ isNonSteam: true }));
  expect(profiles.saveMakoProfile).toHaveBeenCalledWith(shortcut, 0x80000001, expect.objectContaining({ enabled: false, lsfg4: true }), true, expect.anything());
});

it("refuses at once while Steam is signed out: a branch joined offline is dropped and nothing downloads", async () => {
  (window as unknown as { App?: unknown }).App = { cm: { m_bLoggedOn: false } };
  api.getMakoStatus.mockResolvedValue(mako("5.9.0"));
  try {
    await expect(prepareLossless4("1", () => {})).rejects.toThrow("lsfg4_offline");
    expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
    branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
    api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: null }));
    await expect(prepareLossless4("1", () => {})).rejects.toThrow("lsfg4_offline");
  } finally {
    delete (window as unknown as { App?: unknown }).App;
  }
});

it("queues Steam's download once when the default branch still holds an old build", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  const queue = vi.fn();
  (window as unknown as { SteamClient?: unknown }).SteamClient = { Downloads: { QueueAppUpdate: queue } };
  api.getMakoStatus
    .mockResolvedValueOnce(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: null }))
    .mockResolvedValueOnce(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: null }))
    .mockResolvedValueOnce(mako("5.9.0"));
  try {
    const done = prepareLossless4("1", () => {});
    await vi.advanceTimersByTimeAsync(6000);
    await done;
    expect(queue).toHaveBeenCalledExactlyOnceWith(993090, "0");
  } finally {
    delete (window as unknown as { SteamClient?: unknown }).SteamClient;
  }
});

it("goes back to the lsfg-vk beta in one step and waits for lsfg-vk.dll", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  const lsfgStatus = vi.mocked((await import("../api")).getLsfgStatus);
  lsfgStatus.mockResolvedValueOnce({ dll: null } as never).mockResolvedValueOnce({ dll: "/lsfg-vk.dll" } as never);
  const phases: string[] = [];
  const done = prepareLossless3((phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toMatchObject({ status: { dll: "/lsfg-vk.dll" } });
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
  expect(phases).toEqual(["branch3", "download3"]);
});


it("never touches the branch when Mako cannot be updated", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.8.0"));
  api.refreshFrameGenEngine.mockResolvedValue({ state: "failed", version: "5.8.0", code: "engine_network" });
  await expect(prepareLossless4("1", () => {})).rejects.toThrow("lsfg4_engine_failed");
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("puts Steam back on the previous branch when the download never arrives or is cancelled", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_lsfg4_unavailable", branch_advice: "public" }));
  const controller = new AbortController();
  const done = prepareLossless4("1", () => {}, controller.signal);
  const failed = expect(done).rejects.toThrow("lsfg4_cancelled");
  await vi.advanceTimersByTimeAsync(100);
  controller.abort();
  await vi.advanceTimersByTimeAsync(3000);
  await failed;
  expect(branch.switchLosslessBranch).toHaveBeenNthCalledWith(1, 15000, expect.any(AbortSignal), "public");
  expect(branch.switchLosslessBranch).toHaveBeenNthCalledWith(2, 15000, undefined, "lsfg-vk");
});

it("hands back a rollback for when activating the game fails after the switch", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0"));
  const { rollback } = await prepareLossless4("1", () => {});
  await rollback();
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "lsfg-vk");
});

it("refuses to swap the DLL under a running game", async () => {
  api.getMakoStatus.mockResolvedValue(mako("5.9.0"));
  (window as unknown as { SteamUIStore?: unknown }).SteamUIStore = { MainRunningAppID: 883710 };
  try {
    await expect(prepareLossless4("1", () => {})).rejects.toThrow("lsfg4_game_running");
    expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
  } finally {
    delete (window as unknown as { SteamUIStore?: unknown }).SteamUIStore;
  }
});


it("does not count a game that is no longer installed as a failed switch", async () => {
  const lsfg = { profiles: { "20": { multiplier: 2, flow_scale: 0.75 }, "30": { multiplier: 2, flow_scale: 0.75 } } } as unknown as LsfgStatus;
  profiles.saveMakoProfile.mockImplementation(async (appid: string) => { if (appid === "20") throw new Error("not_installed"); return null; });
  await expect(moveGamesToLossless4(lsfg, "1", null)).resolves.toEqual({ moved: 1, failed: 0, skipped: 1 });
});

it("prepares Mako 4.6 Lossless: installs it, switches to lsfg-vk and waits until Mako 4.6 reads the DLL", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.switchLosslessBranch.mockResolvedValue({ selected: "lsfg-vk", available: true, supported: true });
  api.getMakoStatus
    .mockResolvedValueOnce({ ...mako("5.9.0"), installed: false })
    .mockResolvedValueOnce({ ...mako("5.9.0"), installed: true, dll_compatible: false })
    .mockResolvedValueOnce({ ...mako("5.9.0"), installed: true, dll_compatible: false })
    .mockResolvedValueOnce({ ...mako("5.9.0"), installed: true, dll_compatible: true });
  const phases: string[] = [];
  const done = prepareMako4("1", (phase) => phases.push(phase));
  await vi.advanceTimersByTimeAsync(3000);
  await expect(done).resolves.toMatchObject({ status: { dll_compatible: true } });
  expect(api.installMako).toHaveBeenCalledWith(4);
  expect(branch.switchLosslessBranch).toHaveBeenCalledWith(15000, undefined, "lsfg-vk");
  expect(phases).toEqual(["engine", "branch3", "download3"]);
});

it("leaves the branch alone when Mako 4.6 already reads the DLL", async () => {
  api.getMakoStatus.mockResolvedValue({ ...mako("5.9.0"), installed: true, dll_compatible: true });
  await expect(prepareMako4("1", () => {})).resolves.toMatchObject({ status: { dll_compatible: true } });
  expect(branch.readLosslessBranch).not.toHaveBeenCalled();
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("moves Mako 4.6 Lossless games to Lossless Scaling 4 and back, keeping multiplier and flow", async () => {
  const mako4 = { engine: 4, enabled: true, mode: "fixed", multiplier: 3, target_fps: 120, max_multiplier: 3, flow: "quality", performance: true } as const;
  api.getMakoStatus.mockImplementation(async (appid: string) => ({ ...mako("5.9.0"), profiles: { [appid]: appid === "30" ? mako4 : { ...mako4, engine: 5, lsfg4: true } } }));
  await expect(moveMako4GamesToLossless4({ ...mako("5.9.0"), mako4_games: ["1", "30"] }, "1", null)).resolves.toEqual({ moved: 1, failed: 0 });
  expect(profiles.saveMakoProfile).toHaveBeenLastCalledWith("30", 30, expect.objectContaining({ engine: 5, lsfg4: true, multiplier: 3, flow: "quality", performance: false }), false, { consent: null });
  await expect(moveGamesToMako4({ ...mako("5.9.0"), lsfg4_games: ["40"] }, "1", null)).resolves.toEqual({ moved: 1, failed: 0 });
  expect(profiles.saveMakoProfile).toHaveBeenLastCalledWith("40", 40, expect.objectContaining({ engine: 4, lsfg4: false, multiplier: 3, flow: "quality" }), false, { consent: null });
});

it("goes ahead with Lossless Scaling 4 when the DLL check keeps giving no answer", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus.mockResolvedValue(mako("5.9.0", { ready: false, reason: "mako_unchecked", branch_advice: null }));
  const done = prepareLossless4("1", () => {});
  await vi.advanceTimersByTimeAsync(25_000);
  await expect(done).resolves.toMatchObject({ status: { v5: { lsfg4: { reason: "mako_unchecked" } } } });
});

it("does not block a Mako 4.6 user already on lsfg-vk when its DLL check gives no answer", async () => {
  api.getMakoStatus.mockResolvedValue({ ...mako("5.9.0"), installed: true, dll_compatible: null });
  await expect(prepareMako4("1", () => {})).resolves.toMatchObject({ status: { dll_compatible: null } });
  expect(api.getMakoStatus).toHaveBeenCalledWith("1", "mako4");
  expect(branch.switchLosslessBranch).not.toHaveBeenCalled();
});

it("puts the branch back when the switch is cancelled after Steam was asked", async () => {
  branch.readLosslessBranch.mockResolvedValue({ selected: "public", available: true, supported: true });
  branch.switchLosslessBranch.mockRejectedValueOnce(new Error("lsfg_branch_cancelled")).mockResolvedValue({ selected: "public", available: true, supported: true });
  api.getMakoStatus.mockResolvedValue({ ...mako("5.9.0"), installed: true, dll_compatible: false });
  await expect(prepareMako4("1", () => {})).rejects.toThrow("lsfg_branch_cancelled");
  expect(branch.switchLosslessBranch).toHaveBeenLastCalledWith(15000, undefined, "public");
});
