import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LaunchReceipt } from "./launchOwnership";
import { applyAnalyticsPreference, startProductAnalytics, type ProductEvent } from "../system/productAnalytics";
import { setUiEventSink } from "../system/uiEvents";

vi.mock("./scalerTransition", async () => ({ ...(await vi.importActual<object>("./scalerTransition")), prepareScalerTransition: vi.fn(async () => null) }));
const state = { launch: "", job: null as unknown, receipt: null as LaunchReceipt | null };
vi.mock("../api", () => ({
  getUpscalersGame: vi.fn(async () => ({})),
  getUpscalersJob: vi.fn(async () => state.job),
  installUpscaler: vi.fn(async () => state.job),
  recordUpscalerArgs: vi.fn(async () => ({})),
  getUpscalerLaunchReceipt: vi.fn(async () => state.receipt),
  setUpscalerLaunchReceipt: vi.fn(async (_appid: string, _owner: string, receipt: LaunchReceipt) => { state.receipt = structuredClone(receipt); return true; }),
}));
vi.mock("../launch/steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: state.launch })),
  writeLaunchOptions: vi.fn((_id: number, value: string) => { state.launch = value; return true; }),
}));

import { prepareScalerTransition } from "./scalerTransition";
import { needsGeFrameGenInstall, onJobUpdate, readInstallRequest, resumeGeInstall, startInstallJob, takeJobNotice, trackJob, waitForJobCompletion, type JobUpdate } from "./jobRunner";
import { transitionFrameGen } from "./frameGenTransition";
import { getUpscalersJob, installUpscaler } from "../api";
import { readAppDetails } from "../launch/steamApi";
import type { UpscalerChoice, UpscalerJob } from "./types";

const game = { appid: "1", liveAppid: 1, isNonSteam: false };
beforeEach(() => { state.receipt = null; });

it.each(["download_failed", "cancelled"])("restores the prior generator only after the installation reports %s", async (error) => {
  vi.useFakeTimers();
  const id = `fg-transition-${error}`;
  state.job = { id, appid: "1", kind: "install", state: "running" };
  let priorEnabled = true;
  let settled = false;
  const transition = transitionFrameGen([
    { apply: async () => { priorEnabled = false; }, restore: async () => { priorEnabled = true; } },
    { apply: async () => {
      const started = await startInstallJob(game, { build: "fsr", quality: "native", sharpness: null });
      await waitForJobCompletion(started.id);
    }, restore: async () => {} },
  ]).then(() => { settled = true; }, () => { settled = true; });
  await vi.advanceTimersByTimeAsync(60_000);
  expect(settled).toBe(false);
  expect(priorEnabled).toBe(false);
  state.job = { ...(state.job as object), state: "error", error };
  await vi.advanceTimersByTimeAsync(300);
  await transition;
  expect(priorEnabled).toBe(true);
  vi.useRealTimers();
});

it("waits for launch confirmation and rejects when launch application fails", async () => {
  vi.useFakeTimers();
  state.job = { id: "fg-launch-fail", appid: "1", kind: "install", state: "running" };
  const started = await startInstallJob(game, { build: "fsr", quality: "native", sharpness: null });
  let outcome = "pending";
  const completed = waitForJobCompletion(started.id).then(() => { outcome = "done"; }, () => { outcome = "rejected"; });
  let release!: (value: Awaited<ReturnType<typeof readAppDetails>>) => void;
  vi.mocked(readAppDetails).mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
  state.job = { ...(state.job as object), state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
  await vi.advanceTimersByTimeAsync(300);
  expect(outcome).toBe("pending");
  release(null);
  await vi.advanceTimersByTimeAsync(0);
  await completed;
  expect(outcome).toBe("rejected");
  vi.useRealTimers();
});

it("completes a generator transition after the matching job and launch write finish", async () => {
  vi.useFakeTimers();
  state.launch = "%command%";
  state.job = { id: "fg-launch-success", appid: "1", kind: "install", state: "running" };
  const started = await startInstallJob(game, { build: "fsr", quality: "native", sharpness: null });
  let complete = false;
  const waiting = waitForJobCompletion(started.id).then(() => { complete = true; });
  await vi.advanceTimersByTimeAsync(300);
  expect(complete).toBe(false);
  state.job = { ...(state.job as object), state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
  await vi.advanceTimersByTimeAsync(300);
  await waiting;
  expect(complete).toBe(true);
  expect(state.launch).toContain("dxgi=n,b");
  vi.useRealTimers();
});

describe("jobRunner", () => {
  afterEach(() => vi.useRealTimers());

  it.each(["three failed status reads", "a different job id"])("keeps following a manual job after %s", async (interruption) => {
    vi.useFakeTimers();
    const id = `manual-${interruption}`;
    const manual: UpscalerJob = { id, appid: "1", kind: "uninstall", state: "running",
      phase: "download", done: 0, total: 1, error: null };
    state.job = manual;
    const updates: JobUpdate[] = [];
    const stop = onJobUpdate((update) => updates.push(update));
    trackJob(manual, game);
    let outcome = "waiting";
    const completion = waitForJobCompletion(id).then(() => { outcome = "done"; }, (error) => { outcome = error.message; });

    if (interruption === "three failed status reads") {
      vi.mocked(getUpscalersJob)
        .mockRejectedValueOnce(new Error("offline"))
        .mockRejectedValueOnce(new Error("offline"))
        .mockRejectedValueOnce(new Error("offline"));
      await vi.advanceTimersByTimeAsync(750);
    } else {
      state.job = { ...manual, id: `${id}-replacement` };
      await vi.advanceTimersByTimeAsync(250);
    }
    expect(outcome).toBe("waiting");
    expect(updates.some((update) => update.finished)).toBe(false);

    state.job = { ...manual, state: "done", result: { launcher: "heroic" } };
    await vi.advanceTimersByTimeAsync(1000);
    await completion;
    expect(outcome).toBe("done");
    expect(updates.find((update) => update.finished)?.job).toMatchObject({ id, state: "done" });
    stop();
  });

  it("stops waiting for a manual job nobody knows about any more", async () => {
    vi.useFakeTimers();
    const manual: UpscalerJob = { id: "manual-gone", appid: "1", kind: "uninstall", state: "running",
      phase: "download", done: 0, total: 1, error: null };
    state.job = null;
    trackJob(manual, game);
    const completion = expect(waitForJobCompletion(manual.id)).rejects.toThrow("job_replaced");
    await vi.advanceTimersByTimeAsync(1000);
    await completion;
    expect(getUpscalersJob).toHaveBeenCalledWith(manual.id);
  });

  it("lets a later manual status read finish while an earlier read is hanging", async () => {
    vi.useFakeTimers();
    const manual: UpscalerJob = { id: "manual-late-read", appid: "1", kind: "uninstall", state: "running",
      phase: "download", done: 0, total: 1, error: null };
    state.job = manual;
    let release!: (job: UpscalerJob | null) => void;
    vi.mocked(getUpscalersJob).mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    const finished: JobUpdate[] = [];
    const stop = onJobUpdate((update) => { if (update.job.id === manual.id && update.finished) finished.push(update); });
    trackJob(manual, game);
    let outcome = "waiting";
    const completion = waitForJobCompletion(manual.id).then(() => { outcome = "done"; }, (error) => { outcome = error.message; });

    await vi.advanceTimersByTimeAsync(250);
    expect(getUpscalersJob).toHaveBeenCalled();
    state.job = { ...manual, state: "done", result: { launcher: "heroic" } };
    await vi.advanceTimersByTimeAsync(250);
    await completion;
    expect(outcome).toBe("done");
    expect(finished).toHaveLength(1);

    release(manual);
    await Promise.resolve();
    await Promise.resolve();
    expect(finished).toHaveLength(1);
    stop();
  });

  it.each([
    ["three failed status reads", "job_status_unavailable"],
    ["a different job id", "job_replaced"],
  ] as const)("abandons an automatic job after %s", async (interruption, error) => {
    vi.useFakeTimers();
    const id = `automatic-${interruption}`;
    const automatic: UpscalerJob = { id, appid: "1", kind: "install", state: "running",
      phase: "download", done: 0, total: 1, error: null,
      automatic: { kind: "repair", token: "repair-ticket" } };
    state.job = automatic;
    const updates: JobUpdate[] = [];
    const stop = onJobUpdate((update) => updates.push(update));
    trackJob(automatic, game);

    if (interruption === "three failed status reads") {
      vi.mocked(getUpscalersJob)
        .mockRejectedValueOnce(new Error("offline"))
        .mockRejectedValueOnce(new Error("offline"))
        .mockRejectedValueOnce(new Error("offline"));
      await vi.advanceTimersByTimeAsync(750);
    } else {
      state.job = { ...automatic, id: `${id}-replacement` };
      await vi.advanceTimersByTimeAsync(250);
    }
    expect(updates.find((update) => update.finished)?.job).toMatchObject({ id, state: "error", error });
    stop();
  });

  it("writes launch options when the job ends, with nobody watching", async () => {
    vi.useFakeTimers();
    state.launch = "";
    state.job = { id: "a", appid: "1", kind: "install", state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
    trackJob({ id: "a", appid: "1", kind: "install", state: "running" } as never, game);
    await vi.advanceTimersByTimeAsync(300);
    expect(state.launch).toContain("dxgi=n,b");
  });

  it("takes the old install's entries out when a switch fails midway", async () => {
    vi.useFakeTimers();
    state.launch = 'WINEDLLOVERRIDES="dxgi=n,b" %command%';
    state.job = { id: "b", appid: "1", kind: "install", state: "error", error: "helixsr_failed",
      leftover: { removed_overrides: ["dxgi=n,b"], removed_args: [], env: {} } };
    const updates: unknown[] = [];
    const stop = onJobUpdate((u) => updates.push(u));
    trackJob({ id: "b", appid: "1", kind: "install", state: "running" } as never, game);
    await vi.advanceTimersByTimeAsync(300);
    stop();
    expect(state.launch).not.toContain("dxgi");
    expect(updates).toHaveLength(1);
  });
});

it("keeps custom Proton variables and Mako arguments through a completed install", async () => {
  vi.useFakeTimers();
  const original = 'FSR4_UPGRADE="custom" ~/.local/bin/mako-run --preset quality %command% -dx12';
  state.launch = original;
  state.job = { id: "owned-custom", appid: "1", kind: "install", state: "done", result: { overrides: [], args: [], env: { FSR4_UPGRADE: "1" } } };
  trackJob({ id: "owned-custom", appid: "1", kind: "install", state: "running" } as never, game);
  await vi.advanceTimersByTimeAsync(300);
  expect(state.launch).toBe(original);
  expect(state.receipt?.env).toEqual([]);
  vi.useRealTimers();
});

it("removes only the confirmed owned env on uninstall, retaining later user edits", async () => {
  vi.useFakeTimers();
  state.launch = "%command% -dx12";
  state.job = { id: "owned-install", appid: "1", kind: "install", state: "done", result: { overrides: [], args: [], env: { FSR4_UPGRADE: "1" } } };
  trackJob({ id: "owned-install", appid: "1", kind: "install", state: "running" } as never, game);
  await vi.advanceTimersByTimeAsync(300);
  expect(state.receipt?.env).toEqual([{ name: "FSR4_UPGRADE", before: null, applied: "1" }]);
  state.launch = state.launch.replace("FSR4_UPGRADE=1", 'FSR4_UPGRADE="custom"');
  state.job = { id: "owned-uninstall", appid: "1", kind: "uninstall", state: "done", result: { overrides: [], args: [], env: { FSR4_UPGRADE: null } } };
  trackJob({ id: "owned-uninstall", appid: "1", kind: "uninstall", state: "running" } as never, game);
  await vi.advanceTimersByTimeAsync(300);
  expect(state.launch).toBe('FSR4_UPGRADE="custom" %command% -dx12');
  vi.useRealTimers();
});


it("retains the exact install request through remount and error, then clears it on success", async () => {
  vi.useFakeTimers();
  const requested: UpscalerChoice = { build: "fsr-4.0.2c", quality: "balanced", sharpness: "soft", model: null,
    fg: "off", fg_route: null, confirm_anti_cheat: true, env: "TEST=1" };
  const expected = { ...requested };
  const target = { appid: "retry-game", liveAppid: 99, isNonSteam: true };
  state.job = { id: "retry-a", appid: target.appid, kind: "install", state: "running" };
  const started = await startInstallJob(target, requested);
  requested.build = "fsr-4.1.1";
  trackJob(started, target);
  expect(readInstallRequest(target.appid, started.id)).toEqual(expected);
  const returned = readInstallRequest(target.appid)!;
  returned.build = "xess";
  state.job = { ...started, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  expect(readInstallRequest(target.appid, started.id)).toEqual(expected);
  state.job = { ...started, id: "retry-b", state: "running" };
  const retried = await startInstallJob(target, readInstallRequest(target.appid, started.id)!);
  expect(installUpscaler).toHaveBeenLastCalledWith(target.appid, expected);
  expect(readInstallRequest(target.appid, started.id)).toBeNull();
  state.job = { ...retried, state: "done" };
  await vi.advanceTimersByTimeAsync(300);
  expect(readInstallRequest(target.appid)).toBeNull();
  vi.useRealTimers();
});

it("isolates games and invalidates a request when an unrelated replacement job starts", async () => {
  vi.useFakeTimers();
  const first = { appid: "first", liveAppid: 100, isNonSteam: false };
  const second = { appid: "second", liveAppid: 101, isNonSteam: false };
  const choice: UpscalerChoice = { build: "fsr-4.0.2c", quality: "native", sharpness: null };
  state.job = { id: "first-a", appid: first.appid, kind: "install", state: "running" };
  const a = await startInstallJob(first, choice);
  state.job = { ...a, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  state.job = { ...a, id: "second-a", appid: second.appid, state: "running" };
  const b = await startInstallJob(second, choice);
  state.job = { ...b, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  expect(readInstallRequest(first.appid, a.id)).toEqual(choice);
  expect(readInstallRequest(second.appid, a.id)).toBeNull();
  const replacement = { ...a, id: "first-b", kind: "uninstall" as const };
  trackJob(replacement, first);
  expect(readInstallRequest(first.appid)).toBeNull();
  expect(readInstallRequest(second.appid, b.id)).toEqual(choice);
  state.job = { ...replacement, state: "done" };
  await vi.advanceTimersByTimeAsync(300);
  vi.useRealTimers();
});


it("does not clear a newer request when the old job finishes writing launch options", async () => {
  vi.useFakeTimers();
  const target = { appid: "late-finish", liveAppid: 102, isNonSteam: false };
  const firstChoice: UpscalerChoice = { build: "fsr-4.0.2c", quality: "native", sharpness: null };
  const secondChoice = { ...firstChoice, build: "xess" };
  state.job = { id: "late-a", appid: target.appid, kind: "install", state: "running" };
  const first = await startInstallJob(target, firstChoice);
  let finish!: (value: Awaited<ReturnType<typeof readAppDetails>>) => void;
  vi.mocked(readAppDetails).mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
  state.job = { ...first, state: "done", result: { overrides: [], args: [] } };
  await vi.advanceTimersByTimeAsync(300);
  state.job = { ...first, id: "late-b", state: "running" };
  const second = await startInstallJob(target, secondChoice);
  finish(null);
  await Promise.resolve();
  await Promise.resolve();
  expect(readInstallRequest(target.appid, second.id)).toEqual(secondChoice);
  state.job = { ...second, state: "done" };
  await vi.advanceTimersByTimeAsync(300);
  expect(readInstallRequest(target.appid)).toBeNull();
  vi.useRealTimers();
});

it("keeps a closing launch notice for a page opened later, once, until the game's next job", async () => {
  vi.useFakeTimers();
  const target = { appid: "unseen-notice", liveAppid: 103, isNonSteam: false };
  state.job = { id: "unseen-a", appid: target.appid, kind: "install", state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
  vi.mocked(readAppDetails).mockResolvedValueOnce(null);
  trackJob({ id: "unseen-a", appid: target.appid, kind: "install", state: "running" } as never, target);
  await vi.advanceTimersByTimeAsync(300);
  expect(takeJobNotice(target.appid)).toEqual({ key: "up.launch.failed", params: { value: expect.stringContaining("dxgi=n,b") } });
  expect(takeJobNotice(target.appid)).toBeNull();
  vi.mocked(readAppDetails).mockResolvedValueOnce(null);
  state.job = { id: "unseen-b", appid: target.appid, kind: "install", state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
  trackJob({ id: "unseen-b", appid: target.appid, kind: "install", state: "running" } as never, target);
  await vi.advanceTimersByTimeAsync(300);
  trackJob({ id: "unseen-c", appid: target.appid, kind: "uninstall", state: "running" } as never, target);
  expect(takeJobNotice(target.appid)).toBeNull();
  state.job = { id: "unseen-c", appid: target.appid, kind: "uninstall", state: "done" };
  await vi.advanceTimersByTimeAsync(300);
  vi.useRealTimers();
});

describe("GE-Proton ownership", () => {
  const request: UpscalerChoice = { build: "fsr-4.1.1", quality: "native", sharpness: null, fg: "on" };

  it("keeps the original permission through preflight, polling and launch write", async () => {
    vi.useFakeTimers();
    const send = vi.fn(async () => "queued" as const);
    const stop = startProductAnalytics(async () => true, send);
    setUiEventSink(() => {});
    try {
      await Promise.resolve();
      state.launch = "%command%";
      state.job = { id: "late-install", appid: game.appid, kind: "install", state: "running" };
      const pending = startInstallJob(game, request);
      applyAnalyticsPreference(false);
      applyAnalyticsPreference(true);
      const job = await pending;
      state.job = { ...job, state: "done", result: { overrides: [], args: [] } };
      await vi.advanceTimersByTimeAsync(18000);
      expect(send).not.toHaveBeenCalled();
    } finally { setUiEventSink(null); stop(); vi.useRealTimers(); }
  });

  it.each(["prefix_unavailable", "prefix_install_failed"])("keeps FSR failures and identifies %s", async error => {
    vi.useFakeTimers();
    const events: ProductEvent[] = [];
    const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
    try {
      await Promise.resolve();
      state.launch = "%command%";
      state.job = { id: error, appid: game.appid, kind: "install", state: "running" };
      const job = await startInstallJob(game, { ...request, build: "fsr-4.1.2-beta", fg: "off" });
      state.job = { ...job, state: "error", error };
      await vi.advanceTimersByTimeAsync(16000);
      expect(events.map(([event, value]) => [event, value])).toEqual([
        ["feature_result", "fsr4:failed"], ["operation_failed", `upscalers:${error}`],
      ]);
    } finally { stop(); vi.useRealTimers(); }
  });

  it("distinguishes a conflict, a cancellation and a completed FSR 4 + FG install without sending the game", async () => {
    vi.useFakeTimers();
    const events: ProductEvent[] = [];
    const stop = startProductAnalytics(async () => true, async batch => { events.push(...batch); return "queued"; });
    try {
      await Promise.resolve();
      await expect(startInstallJob(game, request)).rejects.toThrow("ge_upgrade_conflict");
      await expect(startInstallJob(game, request, async () => false)).rejects.toThrow("ge_upgrade_cancelled");
      state.launch = "%command%";
      state.job = { id: "feature-install", appid: game.appid, kind: "install", state: "running" };
      const job = await startInstallJob(game, request);
      state.job = { ...job, state: "done", result: { launcher: true } };
      await vi.advanceTimersByTimeAsync(16000);
      expect(events.map(([event, value]) => [event, value])).toEqual([
        ["feature_result", "fsr4_fg:ge_conflict"], ["feature_result", "fsr4_fg:cancelled"],
        ["feature_result", "fsr4_fg:configured"],
      ]);
    } finally {
      stop();
      vi.useRealTimers();
    }
  });

  beforeEach(() => {
    vi.clearAllMocks();
    state.launch = 'PROTON_FSR4_UPGRADE="1" PROTON_MLFG_UPGRADE=false PROTON_STREAMLINE_UPGRADE=1 %command% --keep';
  });

  it("keeps the existing GE-Proton owners unless the user explicitly replaces them", async () => {
    state.job = { id: "ge-default", appid: "1", kind: "install", state: "running" };
    await expect(startInstallJob(game, request)).rejects.toThrow("ge_upgrade_conflict");
    expect(installUpscaler).not.toHaveBeenCalled();
    const confirm = vi.fn(async () => false);
    await expect(startInstallJob(game, request, confirm)).rejects.toThrow("ge_upgrade_cancelled");
    expect(confirm).toHaveBeenCalledWith(["PROTON_FSR4_UPGRADE", "PROTON_MLFG_UPGRADE"]);
    expect(installUpscaler).not.toHaveBeenCalled();
    expect(state.launch).toContain('PROTON_FSR4_UPGRADE="1" PROTON_MLFG_UPGRADE=false PROTON_STREAMLINE_UPGRADE=1');
  });

  it("leaves Streamline alone and does not ask when both overlapping settings are explicitly disabled", async () => {
    state.launch = `PROTON_FSR4_UPGRADE="0" PROTON_MLFG_UPGRADE='' PROTON_STREAMLINE_UPGRADE=1 %command%`;
    state.job = { id: "ge-streamline-only", appid: "1", kind: "install", state: "running" };
    const confirm = vi.fn(async () => true);
    await startInstallJob(game, request, confirm);
    expect(confirm).not.toHaveBeenCalled();
    expect(installUpscaler).toHaveBeenCalledOnce();
  });

  it.each([null, "missing-property", "sh -c 'PROTON_MLFG_UPGRADE=1 %command%'"])("blocks installation and fast configure when Steam options cannot be read safely (%s)", async (launch) => {
    state.job = { id: "ge-unreadable", appid: "1", kind: "install", state: "running" };
    if (launch === null || launch === "missing-property") {
      const details = launch === null ? null : { launch: "", launchKnown: false, compatName: "", compatDisplay: "" } as const;
      vi.mocked(readAppDetails).mockResolvedValueOnce(details).mockResolvedValueOnce(details);
    } else state.launch = launch;
    await expect(startInstallJob(game, request)).rejects.toThrow("ge_upgrade_unreadable");
    await expect(needsGeFrameGenInstall(game, true)).rejects.toThrow("ge_upgrade_unreadable");
    expect(installUpscaler).not.toHaveBeenCalled();
  });

  it("ignores GE-like arguments after the Steam command", async () => {
    state.launch = "%command% --note PROTON_MLFG_UPGRADE=1";
    expect(await needsGeFrameGenInstall(game, true)).toBe(false);
  });

  it.each(["fsr-4.1.1", "fsr-4.1.2-dll"])("rolls back %s when GE activates during download", async (build) => {
    vi.useFakeTimers();
    try {
      state.launch = "%command%";
      state.job = { id: `ge-during-${build}`, appid: "1", kind: "install", state: "running" };
      const finish = vi.fn(async () => {});
      vi.mocked(prepareScalerTransition).mockImplementationOnce(async (_game, _direction, required) =>
        required ? { finish, previousRemoved: false } : null);
      const job = await startInstallJob(game, { ...request, build });
      const outcome = waitForJobCompletion(job.id).then(() => "done", () => "error");
      state.launch = "PROTON_FSR4_UPGRADE=1 %command%";
      state.job = { ...job, state: "done", result: { overrides: [], args: [] } };
      await vi.advanceTimersByTimeAsync(300);
      expect(await outcome).toBe("error");
      expect(finish).toHaveBeenCalledWith(false);
      expect(state.launch).toBe("PROTON_FSR4_UPGRADE=1 %command%");
    } finally {
      vi.useRealTimers();
    }
  });

  it("recovers a guarded job when the frontend loses its confirmation", async () => {
    vi.useFakeTimers();
    try {
      state.launch = "PROTON_FSR4_UPGRADE=1 %command%";
      const job = { id: "ge-reattached", appid: "1", kind: "install", state: "done", ge_transition: { live_appid: 1, non_steam: false }, result: { overrides: ["dxgi=n,b"], args: [] } } as const;
      state.job = job;
      vi.mocked(prepareScalerTransition).mockRejectedValueOnce(new Error("transition_recovered"));
      await resumeGeInstall();
      const outcome = waitForJobCompletion(job.id).then(() => "done", () => "error");
      await vi.advanceTimersByTimeAsync(300);
      expect(await outcome).toBe("error");
      expect(prepareScalerTransition).toHaveBeenCalledWith(game, "installed", true);
      expect(state.launch).toBe("PROTON_FSR4_UPGRADE=1 %command%");
    } finally {
      vi.useRealTimers();
    }
  });

  it.each([
    ["rollback succeeds", undefined, "transition_interrupted"],
    ["rollback fails", new Error("transition_restore_failed"), "transition_restore_failed"],
  ])("reports a resumed install after %s", async (_name, failure, code) => {
    vi.useFakeTimers();
    try {
      const job = { id: `ge-resumed-${code}`, appid: "1", kind: "install", state: "running", ge_transition: { live_appid: 1, non_steam: false } } as const;
      state.job = { ...job, state: "done" } as never;
      const finish = vi.fn(async () => { if (failure) throw failure; });
      vi.mocked(prepareScalerTransition).mockResolvedValueOnce({ finish, previousRemoved: false });
      const updates: Array<{ job: { state: string; error?: string }; notice: { key: string } | null; finished?: boolean }> = [];
      const stop = onJobUpdate((update) => { if (update.job.id === job.id && update.finished) updates.push(update as never); });
      await resumeGeInstall();
      await vi.advanceTimersByTimeAsync(300);
      stop();
      expect(finish).toHaveBeenCalledWith(false);
      expect(updates[0].job).toMatchObject({ state: "error", error: code });
      expect(updates[0].notice).toEqual({ key: `up.error.${code}` });
    } finally {
      vi.useRealTimers();
    }
  });

  it("leaves the previous GE receipt in place when a repair reports leftover launch options", async () => {
    vi.useFakeTimers();
    try {
      state.launch = "PROTON_FSR4_UPGRADE=0 %command%";
      state.receipt = { version: 1, env: [{ name: "PROTON_FSR4_UPGRADE", before: "1", applied: "0" }], wrappers: { before: [], applied: [], added: [] } };
      state.job = { id: "ge-repair", appid: "1", kind: "install", state: "running" };
      const finish = vi.fn(async () => {});
      vi.mocked(prepareScalerTransition).mockResolvedValueOnce({ finish, previousRemoved: false });
      const job = await startInstallJob(game, request);
      const outcome = waitForJobCompletion(job.id).catch(() => undefined);
      state.job = { ...job, state: "error", error: "copy_failed", leftover: { env: {}, removed_overrides: [], removed_args: [] } };
      await vi.advanceTimersByTimeAsync(300);
      await outcome;
      expect(finish).toHaveBeenCalledWith(false);
      expect(state.launch).toBe("PROTON_FSR4_UPGRADE=0 %command%");
      expect(state.receipt?.env).toEqual([{ name: "PROTON_FSR4_UPGRADE", before: "1", applied: "0" }]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("uses a reversible receipt for explicit replacement and keeps later edits", async () => {
    vi.useFakeTimers();
    try {
      state.job = { id: "ge-confirmed", appid: "1", kind: "install", state: "running" };
      const job = await startInstallJob(game, request, async () => true);
      const completed = waitForJobCompletion(job.id);
      state.job = { ...job, state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
      await vi.advanceTimersByTimeAsync(300);
      await completed;
      expect(state.launch).toContain("PROTON_FSR4_UPGRADE=0 PROTON_MLFG_UPGRADE=0 PROTON_STREAMLINE_UPGRADE=1");
      expect(state.receipt?.env).toEqual([
        { name: "PROTON_FSR4_UPGRADE", before: '"1"', applied: "0" },
        { name: "PROTON_MLFG_UPGRADE", before: "false", applied: "0" },
      ]);

      state.launch = state.launch.replace("PROTON_MLFG_UPGRADE=0", "PROTON_MLFG_UPGRADE=manual");
      const uninstall = { id: "ge-remove", appid: "1", kind: "uninstall", state: "running" } as const;
      trackJob(uninstall as never, game);
      state.job = { ...uninstall, state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
      await vi.advanceTimersByTimeAsync(300);
      expect(state.launch).toContain('PROTON_FSR4_UPGRADE="1" PROTON_MLFG_UPGRADE=manual PROTON_STREAMLINE_UPGRADE=1');
    } finally {
      vi.useRealTimers();
    }
  });
});
