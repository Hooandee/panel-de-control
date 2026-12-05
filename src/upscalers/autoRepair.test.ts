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
  readRunningGame: () => steam.liveAppid === null ? null : { liveAppid: steam.liveAppid },
}));
vi.mock("../launch/steamApi", () => ({
  readAppDetails: vi.fn(async () => ({ launch: steam.launch })),
  writeLaunchOptions: vi.fn((_id: number, value: string) => { steam.launch = value; return true; }),
}));
vi.mock("./scalerTransition", () => ({ prepareScalerTransition: prepare }));

let lifecycle: AbortController;
let job: UpscalerJob | null;
let overview: UpscalersOverview;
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
        job = { id: `repair-${appid}`, appid, kind: "install", state: "running" } as UpscalerJob;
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
    build: "fsr-4.1.1", auto_repair_buildid: "410", quality: "balanced", sharpness: "high", model: "lite", vulkan_native: true, fg: "off", fg_route: null,
  } satisfies UpscalerChoice]]);
  expect(readInstallRequest("10")).not.toHaveProperty("auto_repair_buildid");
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
