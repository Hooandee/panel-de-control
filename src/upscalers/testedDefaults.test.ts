import { describe, expect, it } from "vitest";
import { detectedGameInput, gameUpscalerGuidance, initialBuild, testedDefault } from "./testedDefaults";
import type { BuildInfo, GameDetail, UpscalersOverview } from "./types";

const lite: BuildInfo = { id: "fsr-4.1.2-beta", family: "fsr", version: "4.1.2", available: true, supported: true,
  image: 3, cost: 2, download_bytes: 0, models: ["lite", "full"] };
const dll: BuildInfo = { ...lite, id: "fsr-4.1.2-lite-dll", engine: "dll", models: ["lite"], dll_names: ["amd_fidelityfx_upscaler_dx12.dll"] };
const hardware = { device: "steam_deck_lcd", gpu: "rdna2", builds: [lite, dll], preferred: lite.id, display: [1920, 1080] } as UpscalersOverview;
const detail = { analysis: { target: "/game", inputs: { fsr31: ["amd_fidelityfx_upscaler_dx12.dll"] },
  dll_targets: ["amd_fidelityfx_upscaler_dx12.dll"] }, history: [], install: null } as unknown as GameDetail;

describe("historical profiles", () => {
  it("matches the tested DLL target and prefers it on a fresh install", () => {
    const profile = testedDefault(detail, "3764200", hardware);
    expect(profile).toEqual({ mode: "dll", build: dll.id, model: "lite" });
    expect(initialBuild("fsr-3.1", profile)).toEqual({ build: dll.id, model: "lite" });
    expect(testedDefault({ ...detail, analysis: { ...detail.analysis, dll_targets: [] } }, "3764200", hardware)).toBeUndefined();
    expect(initialBuild("fsr-4.1.1", profile, true)).toEqual({ build: "fsr-4.1.1", model: null });
  });

  it("marks a resolved Luma route without instructing the player to turn on DLSS", () => {
    const device = { ...hardware, device: "steam_machine", gpu: "rdna3" };
    const solution = { input_reconciled: true, dependencies: ["luma-mrf"], effective_api: "d3d11" } as NonNullable<GameDetail["solution"]>;
    const luma = { ...detail, solutions: { [lite.id]: solution } };
    const guide = gameUpscalerGuidance(luma, "2679460", device.device)!;
    expect(testedDefault(luma, "2679460", device)).toEqual({ mode: "optiscaler", build: lite.id, model: "lite" });
    expect(detectedGameInput(guide, luma, lite)).toBeNull();
    expect(testedDefault(detail, "2679460", device)).toBeUndefined();
    expect(testedDefault(luma, "2679460", device, null, true)).toBeUndefined();
  });

  it("selects the verified build and its full model when the user's mod is ready", () => {
    const device = { ...hardware, device: "legion_go_s", gpu: "rdna3" };
    const re4 = { ...detail, solutions: { [lite.id]: { effective_api: "d3d12", dependencies: ["puredark-upscaler-base"] } },
      recipe_info: { user_files: [{ id: "puredark-upscaler-base", state: "ready", version: "1.1.2", installed_version: "1.1.2" }] } } as unknown as GameDetail;
    expect(testedDefault(detail, "2050650", device)).toBeUndefined();
    const profile = testedDefault(re4, "2050650", device);
    expect(profile).toEqual({ mode: "optiscaler", build: lite.id, model: "full" });
    expect(initialBuild("fsr-4.1.1", profile)).toEqual({ build: lite.id, model: "full" });
    expect(initialBuild(lite.id, profile, true)).toEqual({ build: lite.id, model: null });
  });

  it("marks spatial Mako only at the tested output on the matching device", () => {
    const device = { ...hardware, device: "rog_ally", gpu: "rdna3" };
    const profile = testedDefault(detail, "292030", device, [1920, 1080]);
    expect(profile).toEqual({ mode: "mako", render: [1280, 720] });
    expect(initialBuild(lite.id, profile)).toEqual({ build: lite.id, model: null });
    expect(testedDefault(detail, "292030", device, null)).toBeUndefined();
    expect(testedDefault(detail, "292030", device, [1280, 720])).toBeUndefined();
    expect(testedDefault(detail, "292030", hardware, [1920, 1080])).toBeUndefined();
  });
});

it("ties the historical Fremont fallback to the OptiScaler release that shipped it", () => {
  const older = { ...lite, id: "fsr-4.1.1", version: "4.1.1", models: [] };
  const device = { ...hardware, device: "steam_machine", gpu: "rdna3", builds: [older, lite] };
  const withRelease = (version: string) => ({ ...detail, install: { build: older.id, archive: "optiscaler-0.9.4",
    status: "active", components: [{ id: "optiscaler-0.9.4", version }] } }) as GameDetail;
  expect(testedDefault(detail, "2420110", device)).toBeUndefined();
  expect(testedDefault(withRelease("0.9.4-final"), "2420110", device)).toBeUndefined();
  const previous = testedDefault(withRelease("v0.9.5-final"), "2420110", device);
  expect(previous).toEqual({ mode: "optiscaler", build: older.id, model: null });
});

it("recommends the Legion Go Skyrim route with DLSS and installed dependencies, unless the active session lacks Upscaling", () => {
  const legion = { ...hardware, device: "legion_go", gpu: "rdna3" };
  const skyrim = { ...detail, analysis: { ...detail.analysis, exe: "/game/SkyrimSE.exe", inputs: { dlss: ["nvngx_dlss.dll"] } },
    solutions: { [lite.id]: { effective_api: "d3d11", api_source: "recipe",
      quality: { owner: "game", reason: null }, fg_plan: null, blocked_reason: null, dependencies: [], recipe_revision: 1 } },
    skyrim_upscaling: { status: "loaded", running: true, missing_dependencies: [] } } satisfies GameDetail;
  expect(testedDefault(skyrim, "489830", legion)).toEqual({ mode: "optiscaler", build: lite.id, model: "lite" });
  expect(testedDefault({ ...skyrim, skyrim_upscaling: { status: "not_loaded", running: false, missing_dependencies: [] } },
    "489830", legion)).toEqual({ mode: "optiscaler", build: lite.id, model: "lite" });
  expect(testedDefault({ ...skyrim, skyrim_upscaling: { status: "not_loaded", running: true, missing_dependencies: [] } },
    "489830", legion)).toBeUndefined();
  expect(testedDefault(skyrim, "489830", hardware)).toBeUndefined();
  expect(testedDefault({ ...skyrim, analysis: detail.analysis }, "489830", legion)).toBeUndefined();
  expect(testedDefault({ ...skyrim, skyrim_upscaling: { status: "not_loaded", running: true, missing_dependencies: ["skse"] } },
    "489830", legion)).toBeUndefined();
});
