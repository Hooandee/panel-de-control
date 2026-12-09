import { expect, it } from "vitest";
import { gameUpscalerGuidance, testedDefault } from "./testedDefaults";
import type { BuildInfo, GameDetail } from "./types";

const build: BuildInfo = { id: "fsr-4.1.2-beta", family: "fsr", engine: "optiscaler", version: "4.1.2", available: true,
  supported: true, image: 3, cost: 2, download_bytes: 0, models: ["lite", "full"] };
const legion = { device: "legion_go", gpu: "rdna3", builds: [build] };
const detail: GameDetail = {
  appid: "489830", name: "Skyrim Special Edition", updating: null, history: [], install: null, recipe: true,
  shortcut: false, identity: null, native: false, fg_plan: null,
  analysis: { target: "/game", exe: "/game/SkyrimSE.exe", apis: ["d3d11"], candidates: [], manual: false, anti_cheat: false, foreign: false,
    inputs: { dlss: ["nvngx_dlss.dll"] } },
  solutions: { [build.id]: { effective_api: "d3d11", api_source: "recipe", quality: { owner: "game", reason: null },
    fg_plan: null, blocked_reason: null, dependencies: [], recipe_revision: 1 } },
  skyrim_upscaling: { install_ready: true },
};

it("recommends only the tested Lite model even when Completo is available", () => {
  expect(testedDefault(detail, detail.appid, legion)).toEqual({ mode: "optiscaler", build: build.id, model: "lite" });
  expect(testedDefault(detail, detail.appid, { ...legion, device: "legion_go_s" })).toBeUndefined();
});

it("does not recommend the tested model when its prerequisites are unavailable", () => {
  expect(testedDefault({ ...detail, skyrim_upscaling: { install_ready: false } }, detail.appid, legion)).toBeUndefined();
});

it("does not give a non-Steam shortcut the Skyrim guidance by identifying it as Skyrim", () => {
  const shortcut = { ...detail, appid: "ns:skyrim", shortcut: true,
    identity: { steam_appid: 489830, name: detail.name, source: "manual" } };
  expect(gameUpscalerGuidance(shortcut, shortcut.appid, legion.device)).toBeUndefined();
  expect(testedDefault(shortcut, shortcut.appid, legion)).toBeUndefined();
});
