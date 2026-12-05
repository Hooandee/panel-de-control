// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { getUpscalersOverview } from "../api";
import { readInstallRequest } from "./jobRunner";
import type { UpscalerChoice, UpscalerJob, UpscalersOverview } from "./types";

const { rpc, steam, prepare } = vi.hoisted(() => ({
  rpc: vi.fn(),
  steam: { liveAppid: null as number | null, launch: "%command%" },
  prepare: vi.fn(),
}));
vi.mock("@decky/api", () => ({ callable: (name: string) => (...args: unknown[]) => rpc(name, ...args) }));
vi.mock("../tdp/runningGame", () => ({
  readRunningGame: () => steam.liveAppid === null ? null : { appid: String(steam.liveAppid), liveAppid: steam.liveAppid },
}));
vi.mock("../launch/steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: steam.launch })),
  writeLaunchOptions: vi.fn((_id: number, value: string) => { steam.launch = value; return true; }),
}));
vi.mock("./scalerTransition", () => ({ prepareScalerTransition: prepare }));

let lifecycle: AbortController;
let job: UpscalerJob | null;
let overview: UpscalersOverview;
let generation = 0;
const attempts = new Map<string, string>();

async function startRepair(): Promise<void> {
  const { startAutoRepair } = await import("./autoRepair");
  startAutoRepair(lifecycle.signal);
}

const advance = () => vi.advanceTimersByTimeAsync(300);
const installs = () => rpc.mock.calls.filter(([name]) => name === "install_upscaler").map(([, appid, choice]) => [appid, choice]);
const broken = { build: "fsr-4.1.1", proxy: "dxgi", status: "broken", options: { quality: "balanced", sharpness: "high", model: "lite", vulkan_native: true }, auto_repair: true, auto_repair_buildid: "410" } as const;

beforeEach(() => {
  vi.useFakeTimers();
  generation += 1;
  lifecycle = new AbortController();
  job = null;
  overview = {
    gpu: "rdna3", display: null, preferred: "fsr-4.1.1", builds: [], cached: [],
    installs: { "10": broken, "20": { ...broken, build: "fsr-4.0.2c" } }, job: null,
  };
  steam.liveAppid = null;
  steam.launch = "%command%";
  attempts.clear();
  prepare.mockReset().mockResolvedValue(null);
  rpc.mockReset().mockImplementation(async (name: string, appid: string, arg: unknown, buildid?: string) => {
    switch (name) {
      case "get_upscalers_overview": return overview;
      case "record_auto_repair": {
        if (buildid !== "410") return false;
        if (arg === "pending" ? attempts.has(appid) : attempts.get(appid) !== "pending") return false;
        attempts.set(appid, String(arg));
        return true;
      }
      case "get_upscalers_game": return {};
      case "get_upscaler_launch_receipt": return null;
      case "set_upscaler_launch_receipt": return true;
      case "record_upscaler_args": return {};
      case "install_upscaler":
        job = { id: `repair-${generation}-${appid}`, appid, kind: "install", state: "running" } as UpscalerJob;
        return job;
      case "get_upscalers_job": return job;
      default: throw new Error(`Unexpected RPC: ${name}`);
    }
  });
});
afterEach(() => {
  lifecycle.abort();
  vi.useRealTimers();
});

it("reserves each published repair once and waits for the real installer result before starting the next game", async () => {
  await startRepair();
  await getUpscalersOverview();
  await getUpscalersOverview();
  await advance();
  expect([...attempts]).toEqual([["10", "pending"]]);
  expect(installs()).toEqual([["10", {
    build: "fsr-4.1.1", proxy: "dxgi", auto_repair_buildid: "410", quality: "balanced", sharpness: "high", model: "lite", vulkan_native: true, fg: "off", fg_route: null,
  } satisfies UpscalerChoice]]);
  expect(readInstallRequest("10")).toBeNull();
  job = { ...job!, state: "done", result: { overrides: ["dxgi=n,b"] } };
  await advance();
  expect(installs().map(([appid]) => appid)).toEqual(["10", "20"]);
  expect(steam.launch).toContain('WINEDLLOVERRIDES="dxgi=n,b"');
  expect([...attempts]).toEqual([["10", "success"], ["20", "pending"]]);
  job = { ...job!, state: "error", error: "download_failed" };
  await advance();
  expect([...attempts]).toEqual([["10", "success"], ["20", "skipped"]]);
  expect(installs().map(([appid]) => appid)).toEqual(["10", "20"]);
});

it("keeps games open and rejected reservations untouched", async () => {
  steam.liveAppid = 10;
  attempts.set("20", "skipped");
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect([...attempts]).toEqual([["20", "skipped"]]);
  expect(installs()).toEqual([]);
});

it("skips a GE-Proton repair that needs confirmation", async () => {
  overview = { ...overview, installs: { "10": { ...broken, build: "fsr-4-proton" } } };
  steam.launch = "PROTON_FSR4_UPGRADE=1 %command%";
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect([...attempts]).toEqual([["10", "skipped"]]);
  expect(installs()).toEqual([]);
});

it("discovers missing files after plugin startup without opening Escaladores", async () => {
  overview = { ...overview, installs: {} };
  await startRepair();
  await advance();
  overview = { ...overview, installs: { "10": broken } };
  await vi.advanceTimersByTimeAsync(60_000);
  expect(installs().map(([appid]) => appid)).toEqual(["10"]);
});

it("preserves the recorded settings, including an explicit null and the existing proxy", async () => {
  overview = { ...overview, installs: { "10": { ...broken, proxy: "winmm", options: {
    quality: null, sharpness: null, fg: "on", fg_route: "optiscaler", fg_multiplier: 3,
    optiscaler_release: "nightly", model: "full", vulkan_native: false,
  } } } };
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect(installs()).toEqual([["10", {
    build: "fsr-4.1.1", proxy: "winmm", auto_repair_buildid: "410", quality: null, sharpness: null,
    fg: "on", fg_route: "optiscaler", fg_multiplier: 3, optiscaler_release: "nightly",
    model: "full", vulkan_native: false,
  }]]);
});

it("lets the replacement finish before repairing remaining games", async () => {
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect(installs().map(([appid]) => appid)).toEqual(["10"]);
  job = { ...job!, id: "manual", appid: "30" };
  overview = { ...overview, job };
  await advance();
  expect(attempts.has("20")).toBe(false);
  job = { ...job, state: "done" };
  overview = { ...overview, job };
  await vi.advanceTimersByTimeAsync(60_000);
  expect(installs().map(([appid]) => appid)).toEqual(["10", "20"]);
});

it("recovers launch finalization when the install reply was lost after the backend created the job", async () => {
  const ordinary = rpc.getMockImplementation()!;
  rpc.mockImplementation(async (name: string, ...args: unknown[]) => {
    if (name !== "install_upscaler") return ordinary(name, ...args);
    await ordinary(name, ...args);
    job = { ...job!, state: "done", automatic: { kind: "repair", token: "410" }, result: { overrides: ["dxgi=n,b"] } } as UpscalerJob;
    throw new Error("transport");
  });
  overview = { ...overview, installs: { "10": broken } };
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect(steam.launch).toContain("dxgi=n,b");
  expect(attempts.get("10")).toBe("success");
  expect(installs()).toHaveLength(1);
});

it("resumes finalization of a job started by the previous plugin lifecycle", async () => {
  attempts.set("10", "pending");
  job = { id: "original", appid: "10", kind: "install", state: "done", automatic: { kind: "repair", token: "410" }, result: { overrides: ["dxgi=n,b"] } } as UpscalerJob;
  overview = { ...overview, installs: { "10": { ...broken, auto_repair: false, auto_repair_attempt: { buildid: "410", result: "pending", at: 1 } } }, job };
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect(steam.launch).toContain("dxgi=n,b");
  expect(attempts.get("10")).toBe("success");
  expect(installs()).toEqual([]);
});

it("stops polling jobs that no longer exist while continuing other repairs", async () => {
  await startRepair();
  await getUpscalersOverview();
  await advance();
  expect(installs().map(([appid]) => appid)).toEqual(["10"]);
  job = null;
  await vi.advanceTimersByTimeAsync(60_000);
  expect(installs().map(([appid]) => appid)).toEqual(["10", "20"]);
});

it("starts waiting again after the backend loses the job status replies", async () => {
  const ordinary = rpc.getMockImplementation()!;
  await startRepair();
  await advance();
  rpc.mockImplementation((name: string, ...args: unknown[]) => name === "get_upscalers_job"
    ? new Promise(() => undefined) : ordinary(name, ...args));
  await vi.advanceTimersByTimeAsync(20_000);
  rpc.mockImplementation(ordinary);
  job = null;
  await vi.advanceTimersByTimeAsync(60_000);
  expect(installs().map(([appid]) => appid)).toEqual(["10", "20"]);
});

it("checks again when the game closes after the first overview", async () => {
  steam.liveAppid = 10;
  overview = { ...overview, installs: { "10": { ...broken, auto_repair: false } } };
  await startRepair();
  await advance();
  expect(installs()).toEqual([]);
  steam.liveAppid = null;
  await vi.advanceTimersByTimeAsync(8_000);
  overview = { ...overview, installs: { "10": broken } };
  await vi.advanceTimersByTimeAsync(35_000);
  expect(installs().map(([appid]) => appid)).toEqual(["10"]);
});

it("addresses an orphaned checkpoint by its exact token without reinstalling", async () => {
  overview = { ...overview, installs: { "10": { ...broken, auto_repair: false,
    auto_recovery: { kind: "repair", token: "410", shortcut: false },
  } } };
  prepare.mockRejectedValue(new Error("transition_recovered"));
  await startRepair();
  await advance();
  expect(prepare).toHaveBeenCalledWith(
    { appid: "10", liveAppid: 10, isNonSteam: false }, "installed", true, false,
    { recoveryToken: "410" },
  );
  expect(installs()).toEqual([]);
});

it("does not poll the full inventory periodically during a game", async () => {
  steam.liveAppid = 10;
  overview = { ...overview, installs: {} };
  await startRepair();
  await advance();
  const reads = () => rpc.mock.calls.filter(([name]) => name === "get_upscalers_overview").length;
  expect(reads()).toBe(1);
  await vi.advanceTimersByTimeAsync(120_000);
  expect(reads()).toBe(1);
});

it("leaves a completed checkpoint with a lost final response to receipt reconciliation", async () => {
  attempts.set("10", "pending");
  prepare.mockRejectedValue(new Error("transition_token"));
  job = { id: "finalized", appid: "10", kind: "install", state: "done",
    automatic: { kind: "repair", token: "410", frontend_transition: true }, result: { overrides: ["dxgi=n,b"] },
  } as UpscalerJob;
  overview = { ...overview, installs: { "10": { ...broken, auto_repair: false, auto_repair_attempt: {
    buildid: "410", result: "pending", at: 1,
  } } }, job };
  await startRepair();
  await advance();
  expect(attempts.get("10")).toBe("pending");
  expect(steam.launch).toBe("%command%");
  expect(installs()).toEqual([]);
});
