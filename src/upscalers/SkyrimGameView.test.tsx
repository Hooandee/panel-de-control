// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameDetail, UpscalersOverview } from "./types";
import type { GameEntry } from "../launch/steamApi";

const state = vi.hoisted(() => ({
  detail: null as unknown, job: null as unknown, nextId: 0,
  runningGame: null as { liveAppid: number } | null,
  t: (key: string, params?: { name?: string }) => {
    if (key === "up.activate") return "Activate " + params?.name;
    if (key === "up.error.skyrim_dependencies") return "Install the missing Skyrim mods";
    if (key === "up.model.full") return "Full";
    return key;
  },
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
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => state.runningGame }));
vi.mock("./gameHotkey", () => ({ pressUpscalerKeyInGame: vi.fn(async () => ({ pressed: "fps_style" })) }));
vi.mock("../themes/useThemes", () => ({ useThemes: () => ({ cards: [], snapshot: { themes: [] } }) }));
vi.mock("../launch/steamApi", () => ({ movedToWindows: vi.fn(() => false), readAppDetails: vi.fn(async () => ({ compatName: "", launch: "" })), writeLaunchOptions: vi.fn(() => true) }));
vi.mock("../launch/useProtonCapabilities", () => ({ useProtonCapabilities: () => ({ status: "loading" }) }));
vi.mock("./CompareView", () => ({ CompareView: () => null, isComparing: () => false }));
vi.mock("./IdentityModal", () => ({ openIdentityModal: vi.fn() }));
vi.mock("./shortcutHint", () => ({ readShortcutHint: vi.fn() }));
vi.mock("./MakoScaling", () => ({ MakoScaling: () => null }));
vi.mock("./AdvancedIni", () => ({ AdvancedIni: () => null }));
vi.mock("./LivePanel", () => ({
  DuringPlay: () => null, useUpscalerLive: () => [{ active: false, fps: null, render: null, output: null }, vi.fn()],
}));
vi.mock("./ImageControls", () => ({ ImageControls: () => null }));
vi.mock("./WikiFacts", () => ({ WikiFacts: () => null }));
vi.mock("./restartGame", () => ({ restartGame: vi.fn() }));
vi.mock("../navigation/showModal", () => ({ showModal: vi.fn() }));
vi.mock("./FrameGenRow", () => ({ FrameGenRow: ({ renderAdvanced, routes, onApplyOptiscaler, installedRoute, canConfigureModFg }: any) => <>
  <span>Frame generation</span>
  {routes.skyrim && <button disabled={!canConfigureModFg} onClick={() => void onApplyOptiscaler(
    installedRoute === "skyrim" ? "off" : "on", installedRoute === "skyrim" ? null : "skyrim",
  )}>{installedRoute === "skyrim" ? "Turn off Skyrim FG" : "Configure Skyrim FG"}</button>}
  {renderAdvanced?.(null)}
</> }));
vi.mock("./parts", () => {
  const Box = ({ children }: any) => <div>{children}</div>;
  return { Row: Box, Note: Box, Label: Box, ListCard: Box, Notice: Box, Skeleton: () => null, Spinner: () => null,
    Fold: ({ label, open, onToggle }: any) => <button aria-expanded={open} onClick={onToggle}>{label}</button>,
    ListRow: ({ label, caption, detail, onPress }: any) => <button onClick={onPress}>{label}{detail}{caption && <span>{caption}</span>}</button>, SegmentRow: ({ options, onChange }: any) => <div>{options.map((o: any) => <button key={o.value} onClick={() => onChange?.(o.value)}>{o.label}</button>)}</div>, statusColor: () => "",
    ActionButton: ({ label, onPress, disabled }: any) => <button disabled={disabled} onClick={onPress}>{label}</button> };
});
vi.mock("./ModelPicker", () => ({ ModelPicker: ({ choice, onChange, onPendingChoice, testedDefault }: any) => <>
  {testedDefault && <span>Tested model</span>}
  <button onClick={() => onPendingChoice(true)}>choose DLL engine</button>
  <button onClick={() => onChange({ ...choice, model: choice.model === "lite" ? "full" : "lite" })}>change model</button>
</> }));

import { Navigation } from "@decky/ui";
import { GameView } from "./GameView";
import { configureUpscaler, getUpscalerUserFileCandidates, installUpscaler } from "../api";
import { releasePage } from "./pageMemory";
import { cancelUserFileWatch } from "./userFileWatch";

const build = { family: "fsr", image: 1, cost: 1, available: true, supported: true, download_bytes: 100 };
const overview = { preferred: "fsr-4.1.1", gpu: "rdna2", display: [1920, 1200], job: null,
  builds: [{ ...build, id: "fsr-4.1.1", version: "4.1.1" }] } as unknown as UpscalersOverview;
const lite = { ...build, engine: "optiscaler" as const, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
const legion = { ...overview, gpu: "rdna3", device: "legion_go", builds: [...overview.builds, lite] } as UpscalersOverview;
const game = { liveAppid: 489830, name: "Skyrim SE", isNonSteam: false, coverUrls: [] } as unknown as GameEntry;
const props = { game, overview, onBack: vi.fn(), onChanged: vi.fn() };
const installed = (status = "pending") => ({ analysis: { target: "/game", inputs: { dlss: ["nvngx.dll"] }, candidates: [] }, history: [],
  recipe_info: { recommended_input: "dlss", needs: [] },
  install: { build: "fsr-4.1.1", status, options: { quality: "native", sharpness: null, fg: "off", fg_route: null } } }) as unknown as GameDetail;
afterEach(async () => {
  cleanup(); cancelUserFileWatch(); releasePage(); await forgetRequests("489830");
  state.job = null; state.runningGame = null;
  vi.useRealTimers(); vi.clearAllMocks();
});
const forgetRequests = async (appid: string) => {
  const { readInstallJobId, clearInstallRequest } = await import("./jobRunner");
  const id = readInstallJobId(appid);
  if (id) clearInstallRequest(appid, id);
};

const route = { source: "skyrim", input: "fsrfg", output: "fsrfg", experimental: false };
const fgPlan = { ...route, route: "skyrim", routes: { skyrim: route } };
const userFiles = [{ id: "skyrim-skse", name: "SKSE", state: "missing", version: "2.3.1",
  page_url: "https://skse.silverlock.org/", download_url: "https://skse.silverlock.org/download" }];

function skyrimDetail(hasInstall = false, missing = true) {
  const detail = installed();
  return { ...detail, appid: "489830", preferred: lite.id, install: hasInstall ? {
    ...detail.install, build: lite.id, options: { ...detail.install?.options, model: "lite" },
  } : null, analysis: { ...detail.analysis, exe: "SkyrimSE.exe" },
  recipe_info: { ...detail.recipe_info, mod_launch_exe: "skse64_loader.exe", user_files: userFiles.map(file => ({ ...file, state: missing ? "missing" : "ready" })) },
  solutions: { [lite.id]: { effective_api: "d3d11", quality: { owner: "game" }, offered_fg_plan: fgPlan, fg_plan: fgPlan } },
  skyrim_upscaling: { install_ready: !missing } };
}

it("uses the common file download and offers generation before opening Advanced", async () => {
  state.detail = skyrimDetail();
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  expect(screen.getByRole("button", { name: /SKSE/ })).toBeTruthy();
  expect(screen.getByText("Frame generation")).toBeTruthy();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Configure Skyrim FG" }).disabled).toBe(true);
  expect(screen.getByRole("button", { name: "up.advanced" }).getAttribute("aria-expanded")).toBe("false");
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  expect(Navigation.NavigateToExternalWeb).toHaveBeenLastCalledWith(userFiles[0].download_url);
  expect(getUpscalerUserFileCandidates).toHaveBeenCalledWith(userFiles[0].id);
  expect(installUpscaler).not.toHaveBeenCalled();
});

it("activates the Lite model from the common game card with a single press", async () => {
  state.detail = skyrimDetail(false, false);
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Activate FSR 4.1.2 Lite" })); });
  expect(installUpscaler).toHaveBeenCalledExactlyOnceWith("489830", expect.objectContaining({ build: lite.id, model: "lite" }));
});

it("uses configure for the mod's frame generation after activation", async () => {
  state.detail = skyrimDetail(true, false);
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  await act(async () => { fireEvent.click(screen.getByText("Configure Skyrim FG")); });
  expect(configureUpscaler).toHaveBeenCalledWith("489830", expect.objectContaining({ fg: "on", fg_route: "skyrim" }), null);
  await act(async () => { fireEvent.click(screen.getByText("Turn off Skyrim FG")); });
  expect(configureUpscaler).toHaveBeenLastCalledWith("489830", expect.objectContaining({ fg: "off", fg_route: null }), null);
  expect(installUpscaler).not.toHaveBeenCalled();
});
