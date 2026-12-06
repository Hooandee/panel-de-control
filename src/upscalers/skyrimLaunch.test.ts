import { afterEach, beforeEach, expect, it, vi } from "vitest";
import guide from "../../game-recipes/guides/489830.json";
import { parse, serialize } from "../launch/compose";
import { beginScalerTransition, finishScalerTransition, getUpscalersGame, installUpscaler, setUpscalerLaunchReceipt, type MakoProfile } from "../api";
import { startInstallJob, trackJob, waitForJobCompletion } from "./jobRunner";
import { planLaunchOverlay, type LaunchReceipt } from "./launchOwnership";
import { applyManagedLaunch } from "./managedLaunch";
import { saveMakoProfile } from "./makoProfile";
import type { GameDetail, SkyrimUpscaling, UpscalerChoice, UpscalerJob } from "./types";

const state = { launch: "", launchKnown: true, job: null as UpscalerJob | null, receipt: null as LaunchReceipt | null };
vi.mock("../api", () => ({
  beginScalerTransition: vi.fn(async () => ({ token: "snapshot", recovery: false, previous_mako: null })),
  finishScalerTransition: vi.fn(async () => null),
  getMakoStatus: vi.fn(async () => ({ profiles: {} })),
  getUpscalersGame: vi.fn(),
  getUpscalersJob: vi.fn(async () => state.job),
  getUpscalerLaunchReceipt: vi.fn(async () => state.receipt),
  installUpscaler: vi.fn(async () => state.job),
  recordUpscalerArgs: vi.fn(async () => ({})),
  setUpscalerLaunchReceipt: vi.fn(async (_appid: string, _owner: string, receipt: LaunchReceipt) => {
    state.receipt = structuredClone(receipt);
    return true;
  }),
}));
vi.mock("../launch/steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: state.launch, launchKnown: state.launchKnown })),
  writeLaunchOptions: vi.fn((_id: number, value: string) => { state.launch = value; return true; }),
}));
vi.mock("./makoProfile", () => ({ saveMakoProfile: vi.fn(async () => null) }));

const game = { appid: "489830", liveAppid: 489830, isNonSteam: false };
const skse = guide.launch.replace(/ %command%$/, "");
const original = 'DXVK_HUD=fps WINEDLLOVERRIDES="dxgi=n,b" mangohud %command% -novid';
const unifideck = "%command% gog:foo USER_ARG=bar";
const change = { overrides: ["winmm=n,b"], wrappers: [skse] };
const ready: SkyrimUpscaling = { status: "not_loaded", running: false, missing_dependencies: [] };
const missing: SkyrimUpscaling = { status: "missing", running: false, missing_dependencies: [] };
const missingSkse: SkyrimUpscaling = { ...ready, missing_dependencies: ["skse"] };
const choice = (build: string, model?: string): UpscalerChoice => ({ build, model, quality: null, sharpness: null });

function describeGame(skyrim_upscaling: SkyrimUpscaling | undefined, appid = game.appid) {
  vi.mocked(getUpscalersGame).mockResolvedValue({ appid, skyrim_upscaling } as GameDetail);
}

function job(id: string, appid = game.appid): UpscalerJob {
  return { id, appid, kind: "install", state: "running", phase: "prepare", done: 0, total: 0, error: null };
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.useFakeTimers();
  state.launch = original;
  state.launchKnown = true;
  state.job = null;
  state.receipt = null;
  describeGame(ready);
});
afterEach(() => vi.useRealTimers());

it.each([
  ["fsr-4.1.2-beta", "lite", false],
  ["fsr-4.1.2-beta", "full", false],
  ["fsr-4.1.2-beta", "full", true],
  ["fsr-3.1", undefined, false],
] as const)("keeps launch ownership through installing and removing %s %s (existing SKSE: %s)", async (build, model, preexisting) => {
  const initial = preexisting ? original.replace("%command%", guide.launch) : original;
  state.launch = initial;
  for (const attempt of ["install", "reinstall"]) {
    state.job = job(`${build}-${model}-${preexisting}-${attempt}`);
    const started = await startInstallJob(game, choice(build, model));
    const completed = waitForJobCompletion(started.id);
    state.job = { ...started, state: "done", result: change };
    await vi.advanceTimersByTimeAsync(300);
    await completed;
    expect(state.launch).toBe(`DXVK_HUD=fps WINEDLLOVERRIDES="dxgi,winmm=n,b" mangohud ${guide.launch} -novid`);
    expect(state.receipt?.wrappers.added).toEqual(preexisting ? [] : [skse]);
  }
  expect(beginScalerTransition).toHaveBeenCalledTimes(2);

  state.launch += " -custom";
  const removal: UpscalerJob = { ...job(`${build}-${model}-${preexisting}-remove`), kind: "uninstall", state: "done", result: { overrides: change.overrides } };
  state.job = removal;
  trackJob(removal, game);
  const completed = waitForJobCompletion(removal.id);
  await vi.advanceTimersByTimeAsync(300);
  await completed;
  expect(state.launch).toBe(`${initial} -custom`);
});

it.each([
  ["fsr-4.1.2-beta", "lite", missing, "", "skyrim_dependencies"],
  ["fsr-4.1.2-beta", "full", missingSkse, "", "skyrim_dependencies"],
  ["fsr-3.1", undefined, ready, "sh -c 'something custom' %command% && other", "skyrim_launch_conflict"],
  ["fsr-4.1.2-beta", "full", ready, unifideck, "skyrim_launch_conflict"],
] as const)("rejects %s %s before changing files when Skyrim's launch cannot be prepared", async (build, model, mod, launch, error) => {
  describeGame(mod);
  state.launch = launch;
  state.job = job(`rejected-${build}-${model}`);
  const starting = startInstallJob(game, choice(build, model));
  await starting.then(async (started) => {
    state.job = { ...started, state: "done", result: {} };
    await vi.advanceTimersByTimeAsync(300);
  }, () => undefined);
  await expect(starting).rejects.toThrow(error);
  expect(installUpscaler).not.toHaveBeenCalled();
  expect(state.launch).toBe(launch);
});

it.each([
  [game, "proton-fsr4", missing],
  [{ ...game, appid: "ns:skyrim", isNonSteam: true }, "fsr-3.1", missing],
  [{ ...game, appid: "489831", liveAppid: 489831 }, "fsr-3.1", missing],
  [game, "fsr-3.1", undefined],
] as const)("keeps the existing installation path outside Steam Skyrim OptiScaler (%j, %s)", async (target, build, mod) => {
  describeGame(mod, target.appid);
  state.job = job(`control-${target.appid}-${build}`, target.appid);
  const started = await startInstallJob(target, choice(build));
  const completed = waitForJobCompletion(started.id);
  state.job = { ...started, state: "done", result: {} };
  await vi.advanceTimersByTimeAsync(300);
  await completed;
  expect(beginScalerTransition).not.toHaveBeenCalled();
  expect(state.launch).toBe(original);
});

it("restores the previous Skyrim launch wrapper after the next install fails", async () => {
  const restore = { ...change, args: ["-prior"] };
  vi.mocked(finishScalerTransition).mockResolvedValueOnce(restore);
  state.job = job("skyrim-rollback");
  const started = await startInstallJob(game, choice("fsr-3.1"));
  const completed = waitForJobCompletion(started.id).catch((error: unknown) => error);
  state.job = { ...started, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  expect(await completed).toEqual(new Error("download_failed"));
  expect(state.launch).toBe(`DXVK_HUD=fps WINEDLLOVERRIDES="dxgi,winmm=n,b" mangohud ${guide.launch} -novid -prior`);
  expect(state.receipt?.wrappers.added).toEqual([skse]);
  expect(finishScalerTransition).toHaveBeenLastCalledWith(game.appid, "snapshot", false);
});

it("leaves rollback options for other games on their existing path", async () => {
  const target = { appid: "489831", liveAppid: 489831, isNonSteam: false };
  vi.mocked(finishScalerTransition).mockResolvedValueOnce({ overrides: ["winmm=n,b"], wrappers: ["armada-game-launch"] });
  state.job = job("control-rollback", target.appid);
  const started = await startInstallJob(target, choice("fsr-4.1.2-beta", "full"));
  const completed = waitForJobCompletion(started.id).catch((error: unknown) => error);
  state.job = { ...started, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  expect(await completed).toEqual(new Error("download_failed"));
  expect(state.launch).toBe('DXVK_HUD=fps WINEDLLOVERRIDES="dxgi,winmm=n,b" mangohud %command% -novid');
});

it("places other wrappers outside the exact SKSE command and leaves user arguments in place", () => {
  const launch = `  ${guide.launch} gog:foo USER_ARG=bar  `;
  const overlay = planLaunchOverlay(launch, { wrappers: ["mangohud"] }, null, [], game.appid);
  expect(overlay?.value).toBe(`mangohud ${guide.launch} gog:foo USER_ARG=bar`);
  expect(planLaunchOverlay(overlay!.value, {}, overlay!.receipt, [], game.appid)?.value).toBe(`${guide.launch} gog:foo USER_ARG=bar`);
});

it.each([
  guide.launch.replace("bash -c", "bash\t-c"),
  guide.launch.replace("bash -c", "bash  -c"),
  guide.launch.replace("bash -c", "notbash -c"),
  guide.launch.replace("skse64_loader.exe", "other.exe"),
  guide.launch.replace("-- %command%", "-- mangohud %command%"),
  `${guide.launch} && other`,
])("keeps a lookalike or compound launch read-only: %s", (launch) => {
  expect(parse(launch, game.appid).malformed).toBe(true);
  expect(serialize(parse(launch, game.appid))).toBe(launch);
  expect(planLaunchOverlay(launch, { wrappers: [skse] }, null, [], game.appid)).toBeNull();
});

it("preserves main's serialization and no-op whitespace without SKSE", () => {
  const launch = "   gamemoderun\t%command%    --user  ";
  expect(serialize(parse(launch))).toBe("gamemoderun %command% --user");
  expect(planLaunchOverlay(launch, { wrappers: ["gamemoderun"] })?.value).toBe(launch);
  expect(serialize(parse("  wrapper %command% gog:foo  VAR=value   -user "))).toBe("wrapper %command% gog:foo VAR=value -user");
  expect(serialize(parse(unifideck, game.appid))).toBe("gog:foo USER_ARG=bar");
});


it("keeps copied SKSE options read-only in a different Steam game", async () => {
  state.launch = guide.launch;
  expect(parse(state.launch).malformed).toBe(true);
  expect(serialize(parse(state.launch))).toBe(guide.launch);
  const managed = await applyManagedLaunch("489831", 489831, "mako", { wrappers: ["mangohud"] });
  expect(managed.ok).toBe(false);
  expect(state.launch).toBe(guide.launch);
});

it("rolls back instead of writing Steam options that became unreadable after preflight", async () => {
  state.job = job("skyrim-unreadable-launch");
  const started = await startInstallJob(game, choice("fsr-3.1"));
  const completed = waitForJobCompletion(started.id).catch((error: unknown) => error);
  state.launchKnown = false;
  state.job = { ...started, state: "done", result: change };
  await vi.advanceTimersByTimeAsync(300);
  expect(await completed).toEqual(new Error("transition_failed"));
  expect(state.launch).toBe(original);
  expect(finishScalerTransition).toHaveBeenNthCalledWith(1, game.appid, "snapshot", true);
});


it("removes a provisional SKSE wrapper after a receipt failure and keeps the user's existing override", async () => {
  const initial = original.replace("dxgi=n,b", "dxgi,winmm=n,b");
  state.launch = initial;
  state.job = job("skyrim-pending-receipt");
  vi.mocked(setUpscalerLaunchReceipt).mockImplementationOnce(async (_appid, _owner, receipt) => {
    state.receipt = structuredClone(receipt);
    return true;
  }).mockResolvedValueOnce(false);
  vi.mocked(finishScalerTransition).mockResolvedValueOnce({ overrides: [], args: [], env: {} });
  const started = await startInstallJob(game, choice("fsr-3.1"));
  const completed = waitForJobCompletion(started.id).catch((error: unknown) => error);
  state.job = { ...started, state: "done", result: change };
  await vi.advanceTimersByTimeAsync(300);
  expect(await completed).toEqual(new Error("transition_failed"));
  expect(state.launch).toBe(initial);
  expect(state.receipt?.wrappers.added).toEqual([]);
});


it("leaves Unifideck launch options alone if they appear after preflight", async () => {
  state.job = job("skyrim-unifideck-launch");
  const started = await startInstallJob(game, choice("fsr-3.1"));
  const completed = waitForJobCompletion(started.id).catch((error: unknown) => error);
  state.launch = unifideck;
  state.job = { ...started, state: "done", result: change };
  await vi.advanceTimersByTimeAsync(300);
  expect(await completed).toEqual(new Error("transition_failed"));
  expect(state.launch).toBe(unifideck);
  expect(state.receipt).toBeNull();
  expect(finishScalerTransition).toHaveBeenNthCalledWith(1, game.appid, "snapshot", true);
});


it("recovers a manual FSR 3.1 installation and restores the original Mako profile after Decky reloads", async () => {
  const previous = { enabled: true, scaling_enabled: true, mode: "fixed", multiplier: 3, target_fps: 60,
    max_multiplier: 3, flow: "balanced", performance: false } satisfies MakoProfile;
  let protectedLaunch: UpscalerJob["ge_transition"];
  vi.mocked(beginScalerTransition).mockImplementationOnce(async (_appid, liveAppid, isNonSteam) => {
    if (liveAppid != null) protectedLaunch = { live_appid: liveAppid, non_steam: !!isNonSteam };
    return { token: "snapshot", restore: null, recovery: false, previous_mako: previous, ge_transition: protectedLaunch };
  }).mockImplementationOnce(async () => ({ token: "snapshot", restore: null, recovery: true,
    previous_mako: previous, ge_transition: protectedLaunch }));
  vi.mocked(finishScalerTransition).mockResolvedValueOnce({ overrides: [], args: [], env: {} });
  const initial = original.replace("dxgi=n,b", "dxgi,winmm=n,b");
  state.launch = initial;
  state.job = job("skyrim-decky-reload");
  vi.mocked(installUpscaler).mockImplementationOnce(async () => {
    state.job = { ...state.job!, ge_transition: protectedLaunch };
    return state.job;
  });
  const started = await startInstallJob(game, choice("fsr-3.1"));
  expect(saveMakoProfile).toHaveBeenNthCalledWith(1, game.appid, game.liveAppid, { scaling_enabled: false }, false);

  const provisional = planLaunchOverlay(initial, { wrappers: [skse] }, null, [], game.appid)!;
  state.launch = provisional.value;
  state.receipt = { ...provisional.receipt, pending: true };
  state.job = { ...started, state: "done", result: change };
  vi.clearAllTimers();
  vi.resetModules();
  const reloaded = await import("./jobRunner");
  const finished: UpscalerJob[] = [];
  const stop = reloaded.onJobUpdate(({ finished: done, job }) => { if (done) finished.push(job); });
  await reloaded.resumeGeInstall();
  await vi.advanceTimersByTimeAsync(300);
  stop();

  expect(state.launch).toBe(initial);
  expect(state.receipt?.wrappers.added).toEqual([]);
  expect(finished).toEqual([expect.objectContaining({ state: "error", error: "transition_recovered" })]);
  expect(saveMakoProfile).toHaveBeenNthCalledWith(2, game.appid, game.liveAppid, previous, false);
  expect(finishScalerTransition).toHaveBeenNthCalledWith(1, game.appid, "snapshot", true);
  expect(finishScalerTransition).toHaveBeenNthCalledWith(2, game.appid, "snapshot", false);
});
