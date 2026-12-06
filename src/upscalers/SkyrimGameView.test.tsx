// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameDetail, UpscalersOverview } from "./types";
import type { GameEntry } from "../launch/steamApi";

const state = vi.hoisted(() => ({
  detail: null as unknown, job: null as unknown, nextId: 0, advancedRows: false,
  t: (key: string, _params?: Record<string, unknown>) => key,
}));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("./scalerTransition", async (importOriginal) => ({
  ...await importOriginal<typeof import("./scalerTransition")>(),
  prepareScalerTransition: vi.fn(async () => null),
}));
vi.mock("../api", () => ({
  getUpscalerModCandidates: vi.fn(async () => ({ folder: "/home/deck/Downloads", candidates: [] })),
  addUpscalerMod: vi.fn(),
  removeUpscalerMod: vi.fn(),
  getMakoStatus: vi.fn(async () => ({ profiles: {} })),
  setUpscalerLaunchReceipt: vi.fn(async () => true),
  getUpscalerLaunchReceipt: vi.fn(async () => null),
  getUpscalersGame: vi.fn(async () => state.detail),
  getUpscalersJob: vi.fn(async () => state.job),
  installUpscaler: vi.fn(async (appid: string) => {
    state.job = { id: `ui-retry-${++state.nextId}`, appid, kind: "install", state: "running", phase: "download", done: 0, total: 100 };
    return state.job;
  }),
  configureUpscaler: vi.fn(async (_appid, choice) => {
    const detail = state.detail as any;
    state.detail = { ...detail, install: { ...detail.install, options: choice } };
    return { live: false };
  }),
  refreshUpscalerWiki: vi.fn(async () => ({ updated: false })),
  recordUpscalerArgs: vi.fn(async () => ({})),
  getUpscalerUserFileCandidates: vi.fn(async () => ({ folder: null, candidates: [] })),
}));
vi.mock("@decky/api", () => ({ openFilePicker: vi.fn() }));
vi.mock("@decky/ui", () => ({ Focusable: ({ children }: any) => <div>{children}</div>, Navigation: { NavigateToExternalWeb: vi.fn() }, ConfirmModal: () => null }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: state.t }) }));
vi.mock("../components/CompactBackAction", () => ({ CompactBackAction: () => null }));
vi.mock("../components/GameCover", () => ({ GameCover: () => null }));
vi.mock("../components/sectionBack", () => ({ useSectionBack: () => true }));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => null }));
vi.mock("./gameHotkey", () => ({ pressUpscalerKeyInGame: vi.fn(async () => ({ pressed: "fps_style" })) }));
vi.mock("../themes/useThemes", () => ({ useThemes: () => ({ cards: [], snapshot: { themes: [] } }) }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(async () => ({ compatName: "", launch: "" })), writeLaunchOptions: vi.fn(() => true) }));
vi.mock("../launch/useProtonCapabilities", () => ({ useProtonCapabilities: () => ({ status: "loading" }) }));
vi.mock("./CompareView", () => ({ CompareView: () => null, isComparing: () => false }));
vi.mock("./IdentityModal", () => ({ openIdentityModal: vi.fn() }));
vi.mock("./shortcutHint", () => ({ readShortcutHint: vi.fn() }));
vi.mock("./MakoScaling", () => ({ MakoScaling: () => null }));
vi.mock("./AdvancedIni", () => ({ AdvancedIni: () => null }));
vi.mock("./LivePanel", () => ({
  DuringPlay: () => null, useUpscalerLive: () => [{ active: false }, vi.fn()],
}));
vi.mock("./ImageControls", () => ({ ImageControls: () => null }));
vi.mock("./WikiFacts", () => ({ WikiFacts: () => null }));
vi.mock("./restartGame", () => ({ restartGame: vi.fn() }));
vi.mock("../navigation/showModal", () => ({ showModal: vi.fn() }));
vi.mock("./FrameGenRow", () => ({ FrameGenRow: (props: any) => { return state.advancedRows ? props.renderAdvanced(null) : null; } }));
vi.mock("./parts", () => {
  const Box = ({ children }: any) => <div>{children}</div>;
  return { Row: Box, Note: Box, Label: Box, ListCard: Box, Notice: Box, Skeleton: () => null, Spinner: () => null,
    Fold: () => null,
    ListRow: ({ label, caption, onPress }: any) => state.advancedRows ? <button onClick={onPress}>{label}{caption && <span>{caption}</span>}</button> : null, SegmentRow: ({ options, onChange }: any) => <div>{options.map((o: any) => <button key={o.value} onClick={() => onChange?.(o.value)}>{o.label}</button>)}</div>, statusColor: () => "",
    ActionButton: ({ label, onPress, disabled }: any) => <button disabled={disabled} onClick={onPress}>{label}</button> };
});
vi.mock("./ModelPicker", () => ({ ModelPicker: ({ choice, onChange, onPendingChoice }: any) => <>
  <button onClick={() => onPendingChoice(true)}>choose DLL engine</button>
  <button onClick={() => onChange({ ...choice, model: choice.model === "lite" ? "full" : "lite" })}>change model</button>
</> }));

import { writeLaunchOptions } from "../launch/steamApi";
import { Navigation } from "@decky/ui";
import { GameView } from "./GameView";
import { addUpscalerMod, configureUpscaler, getUpscalerUserFileCandidates, installUpscaler, removeUpscalerMod } from "../api";
import { releasePage } from "./pageMemory";
import { takePendingReinstall } from "./userFileWatch";

const build = { family: "fsr", image: 1, cost: 1, available: true, supported: true, download_bytes: 100 };
const overview = { preferred: "fsr-4.1.1", gpu: "rdna2", display: [1920, 1200], job: null,
  builds: [{ ...build, id: "fsr-4.1.1", version: "4.1.1" }] } as unknown as UpscalersOverview;
const game = { liveAppid: 489830, name: "Skyrim SE", isNonSteam: false, coverUrls: [] } as unknown as GameEntry;
const props = { game, overview, onBack: vi.fn(), onChanged: vi.fn() };
const installed = (status = "pending") => ({ analysis: { target: "/game", inputs: { dlss: ["nvngx.dll"] }, candidates: [] }, history: [],
  recipe_info: { recommended_input: "dlss", needs: [] },
  install: { build: "fsr-4.1.1", status, options: { quality: "native", sharpness: null, fg: "off", fg_route: null } } }) as unknown as GameDetail;
afterEach(() => { cleanup(); releasePage(); vi.clearAllMocks(); });
const forgetRequests = async (appid: string) => {
  const { readInstallJobId, clearInstallRequest } = await import("./jobRunner");
  const id = readInstallJobId(appid);
  if (id) clearInstallRequest(appid, id);
};

it("keeps all six Skyrim downloads manual and shows the copyable SKSE command", async () => {
  const originalTranslate = state.t;
  const translate = vi.fn(originalTranslate);
  state.t = translate;
  const clipboard = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
  const originalCopy = document.execCommand;
  const copy = vi.fn(() => {
    expect(document.querySelector("textarea")?.value).toContain("skse64_loader.exe");
    return true;
  });
  document.execCommand = copy;
  state.detail = { ...installed(), install: null, skyrim_upscaling: { status: "not_loaded", running: true, missing_dependencies: ["skse"] } };
  state.advancedRows = true;
  try {
    await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 489830 }} />); });
    expect(screen.getByText("up.skyrim.notLoaded")).toBeTruthy();
    expect(translate).toHaveBeenCalledWith("up.skyrim.notLoaded", { needs: "SKSE" });
    expect(screen.getByText("up.skyrim.fsr31")).toBeTruthy();
    expect(screen.getByText("up.sub.uses")).toBeTruthy();
    expect(screen.queryByText("up.sub.usesBetter")).toBeNull();
    expect(screen.queryByText("up.mod.add")).toBeNull();
    const command = screen.getByText(/bash -c .*SkyrimSELauncher.exe.*skse64_loader.exe.*%command%/);
    await act(async () => fireEvent.click(screen.getByText("up.skyrim.launch")));
    expect(copy).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull();
    expect(clipboard).not.toHaveBeenCalled();
    copy.mockReturnValueOnce(false);
    await act(async () => fireEvent.click(screen.getByText("up.skyrim.launch")));
    expect(clipboard).toHaveBeenCalledWith(command.textContent);
    expect(screen.getByText("choose DLL engine")).toBeTruthy();
    for (const [label, url] of [
      ["Community Shaders 2.0.3", "https://github.com/community-shaders/skyrim-community-shaders/releases/tag/v2.0.3"],
      ["Upscaling 1.4", "https://www.nexusmods.com/skyrimspecialedition/mods/156952"],
      ["SKSE 2.3.1", "https://skse.silverlock.org/"],
      ["Address Library All in One (1.7.104.0)", "https://www.nexusmods.com/skyrimspecialedition/mods/32444?tab=files&file_id=795954"],
      ["up.skyrim.engineFixesMain", "https://www.nexusmods.com/skyrimspecialedition/mods/17230?tab=files&file_id=794484"],
      ["up.skyrim.engineFixesPreloader", "https://www.nexusmods.com/skyrimspecialedition/mods/17230?tab=files&file_id=725261"],
    ]) {
      fireEvent.click(screen.getByText(label, { exact: false, selector: "button" }));
      expect(Navigation.NavigateToExternalWeb).toHaveBeenLastCalledWith(url);
    }
    expect(addUpscalerMod).not.toHaveBeenCalled();
    expect(getUpscalerUserFileCandidates).not.toHaveBeenCalled();
    expect(writeLaunchOptions).not.toHaveBeenCalled();
  } finally {
    state.t = originalTranslate;
    document.execCommand = originalCopy;
    clipboard.mockRestore();
    state.advancedRows = false;
  }
});

it("lets Skyrim remove a previously imported mod without offering more imports", async () => {
  const skyrim = { ...installed(), skyrim_upscaling: { status: "missing", running: false, missing_dependencies: [] } };
  state.detail = { ...skyrim, mod: { filename: "old-mod.zip", count: 1, files: [], native_dlls: [], applied: true } };
  vi.mocked(removeUpscalerMod).mockResolvedValueOnce({ ...skyrim, mod: null } as GameDetail);
  state.advancedRows = true;
  try {
    await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 489830 }} />); });
    expect(screen.queryByText("up.userFile.change")).toBeNull();
    expect(screen.queryByText("up.mod.add")).toBeNull();
    expect(screen.queryByText("up.mod.apply")).toBeNull();
    expect(screen.queryByText("up.skyrim.optiscaler")).toBeNull();
    await act(async () => fireEvent.click(screen.getByText("up.userFile.remove")));
    expect(removeUpscalerMod).toHaveBeenCalledWith("489830");
    expect(screen.queryByText("up.userFile.remove")).toBeNull();
  } finally {
    state.advancedRows = false;
  }
});

it("activates the tested Skyrim Lite route without a manual DLSS selection", async () => {
  const appid = "489830";
  const lite = { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
  const hardware = { ...overview, gpu: "rdna3", device: "legion_go", builds: [lite] } as UpscalersOverview;
  const detail = installed();
  state.detail = { ...detail, install: null, analysis: { ...detail.analysis, exe: "SkyrimSE.exe" },
    solutions: { [lite.id]: { effective_api: "d3d11", quality: { owner: "game" } } },
    skyrim_upscaling: { status: "not_loaded", running: false, missing_dependencies: [] } };
  await act(async () => { render(<GameView {...props} overview={hardware} game={{ ...game, liveAppid: Number(appid) }} />); });
  expect(screen.getByText("up.skyrim.optiscaler")).toBeTruthy();
  expect(screen.queryByText("up.input.activate")).toBeNull();
  await act(async () => fireEvent.click(screen.getByText("up.activate")));
  expect(installUpscaler).toHaveBeenCalledWith(appid, expect.objectContaining({ build: lite.id, model: "lite" }));
});

it.each([["lite", "full"], ["full", "lite"]] as const)("reinstalls Skyrim once when changing from %s to %s in the same build", async (from, to) => {
  const appid = "489830";
  await forgetRequests(appid);
  takePendingReinstall(appid);
  state.job = null;
  const beta = { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
  const hardware = { ...overview, gpu: "rdna3", device: "legion_go", builds: [beta] } as UpscalersOverview;
  const detail = installed();
  state.detail = { ...detail, install: { ...detail.install, build: beta.id, options: { ...detail.install?.options, model: from } },
    analysis: { ...detail.analysis, exe: "SkyrimSE.exe" },
    solutions: { [beta.id]: { effective_api: "d3d11", quality: { owner: "game" } } },
    skyrim_upscaling: { status: "not_loaded", running: false, missing_dependencies: [] } };
  await act(async () => { render(<GameView {...props} overview={hardware} game={{ ...game, liveAppid: Number(appid) }} />); });
  await act(async () => fireEvent.click(screen.getByText("change model")));
  await act(async () => fireEvent.click(screen.getByText("up.save")));
  expect(installUpscaler).toHaveBeenCalledExactlyOnceWith(appid, expect.objectContaining({ build: beta.id, model: to }));
  expect(configureUpscaler).not.toHaveBeenCalled();
});

it("keeps the previous Skyrim detail out of another game while its detail loads", async () => {
  state.detail = { ...installed(), skyrim_upscaling: { status: "missing", running: false, missing_dependencies: [] } };
  state.advancedRows = true;
  try {
    await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 777 }} />); });
    expect(screen.queryByText("up.skyrim.fsr31")).toBeNull();
    expect(screen.getByText("up.mod.add")).toBeTruthy();
  } finally {
    state.advancedRows = false;
  }
});
