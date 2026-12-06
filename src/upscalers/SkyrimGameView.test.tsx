// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameDetail, SkyrimUpscaling, UpscalersOverview } from "./types";
import type { GameEntry } from "../launch/steamApi";

const state = vi.hoisted(() => ({
  detail: null as unknown, job: null as unknown, nextId: 0,
  skyrimStatus: null as SkyrimUpscaling | null,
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
  getSkyrimUpscalingStatus: vi.fn(async () => state.skyrimStatus),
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
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(async () => ({ compatName: "", launch: "" })), writeLaunchOptions: vi.fn(() => true) }));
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
vi.mock("./FrameGenRow", () => ({ FrameGenRow: ({ renderAdvanced }: any) => <>
  <span>Frame generation</span>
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

import { writeLaunchOptions } from "../launch/steamApi";
import { Navigation } from "@decky/ui";
import { GameView } from "./GameView";
import { addUpscalerMod, configureUpscaler, getUpscalerUserFileCandidates, getSkyrimUpscalingStatus, installUpscaler, removeUpscalerMod } from "../api";
import { releasePage } from "./pageMemory";
import { takePendingReinstall } from "./userFileWatch";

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
  cleanup(); releasePage(); await forgetRequests("489830");
  state.job = null; state.runningGame = null; state.skyrimStatus = null;
  vi.useRealTimers(); vi.clearAllMocks();
});
const forgetRequests = async (appid: string) => {
  const { readInstallJobId, clearInstallRequest } = await import("./jobRunner");
  const id = readInstallJobId(appid);
  if (id) clearInstallRequest(appid, id);
};

const downloads = [
  ["Community Shaders", "https://github.com/community-shaders/skyrim-community-shaders/releases/tag/v2.0.3"],
  ["Upscaling", "https://www.nexusmods.com/skyrimspecialedition/mods/156952"],
  ["SKSE", "https://skse.silverlock.org/"],
  ["Address Library All in One", "https://www.nexusmods.com/skyrimspecialedition/mods/32444?tab=files&file_id=795954"],
  ["up.skyrim.engineFixesMain", "https://www.nexusmods.com/skyrimspecialedition/mods/17230?tab=files&file_id=794484"],
  ["up.skyrim.engineFixesPreloader", "https://www.nexusmods.com/skyrimspecialedition/mods/17230?tab=files&file_id=725261"],
];
const skyrimDetail = (skyrim_upscaling: NonNullable<GameDetail["skyrim_upscaling"]>) => {
  const detail = installed();
  return { ...detail, install: null, analysis: { ...detail.analysis, exe: "SkyrimSE.exe" },
    solutions: { [lite.id]: { effective_api: "d3d11", quality: { owner: "game" } } }, skyrim_upscaling };
};

it.each([
  ["with confirmation", ["skse", "address_library"], ["SKSE", "Address Library All in One"]],
  ["without confirmation", undefined, []],
] as const)("shows six Skyrim downloads and ticks only confirmed components %s", async (_, loaded, confirmed) => {
  state.detail = skyrimDetail({ status: "not_loaded", running: true, missing_dependencies: ["upscaling"],
    ...loaded && { loaded_components: [...loaded] } });
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.skyrim.launch")).toBeNull();
  expect(screen.queryByText("up.skyrim.fsr31")).toBeNull();
  expect(screen.queryByText("up.mod.add")).toBeNull();
  for (const [label, url] of downloads) {
    const row = screen.getByText(label).closest("button")!;
    expect(Boolean(within(row).queryByRole("img", { name: "up.skyrim.loaded" }))).toBe(confirmed.some(item => item === label));
    fireEvent.click(row);
    expect(Navigation.NavigateToExternalWeb).toHaveBeenLastCalledWith(url);
  }
  expect(addUpscalerMod).not.toHaveBeenCalled();
  expect(getUpscalerUserFileCandidates).not.toHaveBeenCalled();
  expect(writeLaunchOptions).not.toHaveBeenCalled();
});

it("lets Skyrim remove a previously imported mod without offering more imports", async () => {
  const skyrim = { ...installed(), skyrim_upscaling: { status: "missing", running: false, missing_dependencies: [] } };
  state.detail = { ...skyrim, mod: { filename: "old-mod.zip", count: 1, files: [], native_dlls: [], applied: true } };
  vi.mocked(removeUpscalerMod).mockResolvedValueOnce({ ...skyrim, mod: null } as GameDetail);
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.userFile.change")).toBeNull();
  expect(screen.queryByText("up.mod.add")).toBeNull();
  expect(screen.queryByText("up.mod.apply")).toBeNull();
  await act(async () => fireEvent.click(screen.getByText("up.userFile.remove")));
  expect(removeUpscalerMod).toHaveBeenCalledWith("489830");
  expect(screen.queryByText("up.userFile.remove")).toBeNull();
});

function expectBefore(first: HTMLElement, second: HTMLElement) {
  expect(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
}

it("puts Skyrim’s shared activation and Advanced controls after the dependencies", async () => {
  const clean = skyrimDetail({ status: "missing", running: false, missing_dependencies: [] });
  state.detail = { ...clean, analysis: { ...clean.analysis, inputs: {} } };
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  const action = screen.getByRole("button", { name: "Activate FSR 4.1.2 Lite" });
  const advanced = screen.getByRole("button", { name: "up.advanced" });
  expectBefore(screen.getByText("up.skyrim.engineFixesPreloader"), action);
  expectBefore(action, screen.getByRole("separator"));
  expectBefore(screen.getByRole("separator"), advanced);
  expect(screen.queryByText("choose DLL engine")).toBeNull();
  expect(screen.queryByText("up.quality.inGame")).toBeNull();
  expect(screen.queryByText("Frame generation")).toBeNull();
  advanced.focus();
  await act(async () => fireEvent.click(advanced));
  expect(screen.getByRole("button", { name: "up.advanced" })).toBe(advanced);
  expect(document.activeElement).toBe(advanced);
  expectBefore(advanced, screen.getByText("choose DLL engine"));
  expectBefore(advanced, screen.getByText("up.quality.inGame"));
  expectBefore(advanced, screen.getByText("Frame generation"));
  expect(screen.queryByText("Tested model")).toBeNull();
  await act(async () => fireEvent.click(screen.getByText("choose DLL engine")));
  expect(screen.queryByText("Activate FSR 4.1.2 Lite")).toBeNull();
  await act(async () => fireEvent.click(advanced));
  await act(async () => fireEvent.click(screen.getByText("Activate FSR 4.1.2 Lite")));
  expect(screen.getByRole("alert").textContent).toContain("Install the missing Skyrim mods");
  expect(installUpscaler).not.toHaveBeenCalled();
  expect(writeLaunchOptions).not.toHaveBeenCalled();
});

it.each([
  [1245620, "Elden Ring"],
  [2050650, "Resident Evil 4"],
])("keeps the normal controls in their shared order for %s (%s)", async (liveAppid, name) => {
  state.detail = { ...installed(), appid: String(liveAppid), name, install: null };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid, name }} />); });
  const action = screen.getByRole("button", { name: "Activate FSR 4.1.1" });
  const advanced = screen.getByRole("button", { name: "up.advanced" });
  expectBefore(screen.getByText("choose DLL engine"), action);
  expectBefore(action, screen.getByText("Frame generation"));
  expectBefore(screen.getByText("Frame generation"), screen.getByRole("separator"));
  expectBefore(screen.getByRole("separator"), advanced);
  expect(screen.queryByText("Community Shaders")).toBeNull();
});

it("activates the tested Skyrim Lite route without a manual DLSS selection", async () => {
  state.detail = skyrimDetail({ status: "not_loaded", running: false, missing_dependencies: [] });
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "up.advanced" })));
  expect(screen.getByText("Tested model")).toBeTruthy();
  expect(screen.queryByText("up.input.activate")).toBeNull();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "up.advanced" })));
  await act(async () => fireEvent.click(screen.getByText("Activate FSR 4.1.2 Lite")));
  expect(installUpscaler).toHaveBeenCalledWith("489830", expect.objectContaining({ build: lite.id, model: "lite" }));
  expectBefore(screen.getByRole("button", { name: "up.advanced" }), screen.getByText("up.phase.download"));
});

it("keeps the explicitly selected Skyrim model when dependencies become available", async () => {
  state.detail = skyrimDetail({ status: "missing", running: false, missing_dependencies: [] });
  const view = await act(async () => render(<GameView {...props} overview={legion} />));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "up.advanced" })));
  await act(async () => fireEvent.click(screen.getByText("change model")));
  expect(screen.getByRole("button", { name: "Activate FSR 4.1.2 Full" })).toBeTruthy();
  state.detail = skyrimDetail({ status: "not_loaded", running: false, missing_dependencies: [] });
  await act(async () => { view.rerender(<GameView {...props} overview={{ ...legion, builds: [...legion.builds] }} />); });
  await act(async () => fireEvent.click(screen.getByText("Activate FSR 4.1.2 Full")));
  expect(installUpscaler).toHaveBeenCalledWith("489830", expect.objectContaining({ build: lite.id, model: "full" }));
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
  const advanced = screen.getByRole("button", { name: "up.advanced" });
  expectBefore(screen.getByText("up.skyrim.engineFixesPreloader"), screen.getByText("up.deactivate"));
  expectBefore(screen.getByText("up.deactivate"), advanced);
  await act(async () => fireEvent.click(screen.getByText("change model")));
  const save = screen.getByText("up.save");
  expectBefore(screen.getByText("up.skyrim.engineFixesPreloader"), save);
  expectBefore(save, advanced);
  await act(async () => fireEvent.click(save));
  expect(installUpscaler).toHaveBeenCalledExactlyOnceWith(appid, expect.objectContaining({ build: beta.id, model: to }));
  expect(configureUpscaler).not.toHaveBeenCalled();
});

it("keeps Skyrim status and its polling out of other games", async () => {
  vi.useFakeTimers();
  state.runningGame = { liveAppid: 777 };
  state.detail = { ...installed(), skyrim_upscaling: { status: "missing", running: false, missing_dependencies: [] } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 777 }} />); });
  expect(screen.queryByText("Community Shaders")).toBeNull();
  expect(screen.getByText("up.mod.add")).toBeTruthy();
  await act(async () => { await vi.advanceTimersByTimeAsync(6_000); });
  expect(getSkyrimUpscalingStatus).not.toHaveBeenCalled();
});

it("refreshes confirmed Skyrim loads while starting and after exit without overlapping or discarding the model", async () => {
  vi.useFakeTimers();
  const stopped: SkyrimUpscaling = { status: "not_loaded", running: false, missing_dependencies: [] };
  const started = { ...stopped, running: true };
  const confirmed = { ...started, loaded_components: ["community_shaders"] };
  state.detail = skyrimDetail(stopped);
  const page = <GameView {...props} overview={legion} />;
  const view = await act(async () => render(page));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "up.advanced" })));
  await act(async () => fireEvent.click(screen.getByText("change model")));
  const advance = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
  const redraw = () => act(async () => view.rerender(<GameView {...props} overview={legion} />));

  await advance(6_000);
  expect(getSkyrimUpscalingStatus).not.toHaveBeenCalled();
  state.runningGame = { liveAppid: 489830 };
  state.skyrimStatus = started;
  await redraw();
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(1);

  state.skyrimStatus = confirmed;
  await advance(2_000);
  expect(screen.getByRole("img", { name: "up.skyrim.loaded" })).toBeTruthy();
  expect(screen.getByText("Activate FSR 4.1.2 Full")).toBeTruthy();

  let finishRead!: (status: SkyrimUpscaling) => void;
  vi.mocked(getSkyrimUpscalingStatus).mockImplementationOnce(() => new Promise(resolve => { finishRead = resolve; }));
  await advance(8_000);
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(3);
  state.runningGame = null;
  state.skyrimStatus = stopped;
  await redraw();
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(3);
  await act(async () => finishRead(confirmed));
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(4);
  expect(screen.queryByRole("img", { name: "up.skyrim.loaded" })).toBeNull();

  await advance(6_000);
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(4);
  state.runningGame = { liveAppid: 489830 };
  state.skyrimStatus = started;
  await redraw();
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(5);
  view.unmount();
  await advance(6_000);
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(5);
});

it.each([
  { status: "loaded", running: true, missing_dependencies: [],
    loaded_components: ["community_shaders", "upscaling", "skse", "address_library", "engine_fixes", "preloader"] },
  { status: "not_loaded", running: true, missing_dependencies: [], loaded_components: [] },
] satisfies SkyrimUpscaling[])("stops polling Skyrim at the end of startup, with or without complete evidence (%j)", async status => {
  vi.useFakeTimers();
  state.runningGame = { liveAppid: 489830 };
  state.detail = skyrimDetail({ status: "not_loaded", running: false, missing_dependencies: [] });
  state.skyrimStatus = status;
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(1);

  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  const calls = vi.mocked(getSkyrimUpscalingStatus).mock.calls.length;
  if (status.loaded_components?.length) expect(calls).toBe(1);
  else expect(calls).toBeGreaterThan(1);
  await act(async () => { await vi.advanceTimersByTimeAsync(6_000); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(calls);
});

it("continues the Skyrim exit check when another read replaces the game detail", async () => {
  vi.useFakeTimers();
  const stopped: SkyrimUpscaling = { status: "not_loaded", running: false, missing_dependencies: [] };
  const stillRunning = { ...stopped, running: true, loaded_components: ["community_shaders"] };
  state.detail = skyrimDetail(stopped);
  state.skyrimStatus = stillRunning;
  state.runningGame = { liveAppid: 489830 };
  const view = await act(async () => render(<GameView {...props} overview={legion} />));

  state.runningGame = null;
  await act(async () => view.rerender(<GameView {...props} overview={legion} />));
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("img", { name: "up.skyrim.loaded" })).toBeTruthy();

  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  state.detail = skyrimDetail({ ...stillRunning });
  state.skyrimStatus = stopped;
  await act(async () => view.rerender(<GameView {...props} overview={{ ...legion, builds: [...legion.builds] }} />));
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(2);

  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(3);
  expect(screen.queryByRole("img", { name: "up.skyrim.loaded" })).toBeNull();
});

it("checks for exit while the backend still sees Skyrim running without Steam reporting it", async () => {
  vi.useFakeTimers();
  const stopped: SkyrimUpscaling = { status: "not_loaded", running: false, missing_dependencies: [] };
  const stillRunning = { ...stopped, running: true, loaded_components: ["community_shaders"] };
  state.detail = skyrimDetail(stillRunning);
  state.skyrimStatus = stillRunning;
  await act(async () => { render(<GameView {...props} overview={legion} />); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(1);

  await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(3);
  expect(screen.getByRole("img", { name: "up.skyrim.loaded" })).toBeTruthy();
  state.skyrimStatus = stopped;
  await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
  expect(screen.queryByRole("img", { name: "up.skyrim.loaded" })).toBeNull();

  const readsOnExit = vi.mocked(getSkyrimUpscalingStatus).mock.calls.length;
  await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
  expect(getSkyrimUpscalingStatus).toHaveBeenCalledTimes(readsOnExit);
});
