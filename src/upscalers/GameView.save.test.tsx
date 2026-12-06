// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameDetail, UpscalersOverview } from "./types";
import type { GameEntry } from "../launch/steamApi";

const state = vi.hoisted(() => ({ live: { fps: null, render: null, output: null, generating: null, canPause: false, active: false } as any, imageDirty: null as null | ((dirty: boolean) => void), imageSaves: 0, detail: null as unknown, job: null as unknown, nextId: 0, running: null as any, advancedRows: false, frameProps: null as any, t: (key: string, _params?: Record<string, unknown>) => key }));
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
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => state.running }));
vi.mock("./gameHotkey", () => ({ pressUpscalerKeyInGame: vi.fn(async () => ({ pressed: "fps_style" })) }));
vi.mock("../themes/useThemes", () => ({ useThemes: () => ({ cards: [], snapshot: { themes: [] } }) }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(async () => ({ compatName: "", launch: "" })), writeLaunchOptions: vi.fn(() => true) }));
vi.mock("../launch/useProtonCapabilities", () => ({ useProtonCapabilities: () => ({ status: "loading" }) }));
vi.mock("./CompareView", () => ({ CompareView: () => null, isComparing: () => false }));
vi.mock("./IdentityModal", () => ({ openIdentityModal: vi.fn() }));
vi.mock("./shortcutHint", () => ({ readShortcutHint: vi.fn() }));
vi.mock("./MakoScaling", () => ({ MakoScaling: () => null }));
vi.mock("./AdvancedIni", () => ({ AdvancedIni: () => null }));
vi.mock("./LivePanel", () => ({ DuringPlay: () => <span>during-play</span>, useUpscalerLive: () => [state.live, vi.fn()] }));
vi.mock("./ImageControls", async () => {
  const React = await import("react");
  return { ImageControls: React.forwardRef((props: any, ref: any) => {
    React.useImperativeHandle(ref, () => ({ save: async () => { state.imageSaves++; if (props.gameRunning) props.onSavedForNextLaunch?.(); return true; }, discard: () => props.onDirty?.(false) }));
    return <button onClick={() => props.onDirty?.(true)}>change sharpness</button>;
  }) };
});
vi.mock("./WikiFacts", () => ({ WikiFacts: () => null }));
vi.mock("./restartGame", () => ({ restartGame: vi.fn() }));
vi.mock("../navigation/showModal", () => ({ showModal: vi.fn() }));
vi.mock("./FrameGenRow", () => ({ FrameGenRow: (props: any) => { state.frameProps = props; return state.advancedRows ? props.renderAdvanced(null) : null; } }));
vi.mock("./parts", () => {
  const Box = ({ children }: any) => <div>{children}</div>;
  return { Row: Box, Note: Box, Label: Box, ListCard: Box, Notice: Box, Skeleton: () => null, Spinner: () => null,
    Fold: () => null,
    ListRow: ({ label, caption, onPress }: any) => state.advancedRows ? <button onClick={onPress}>{label}{caption && <span>{caption}</span>}</button> : null, SegmentRow: ({ options, onChange }: any) => <div>{options.map((o: any) => <button key={o.value} onClick={() => onChange?.(o.value)}>{o.label}</button>)}</div>, statusColor: () => "",
    ActionButton: ({ label, onPress, disabled }: any) => <button disabled={disabled} onClick={onPress}>{label}</button> };
});
vi.mock("./ModelPicker", () => ({ ModelPicker: ({ choice, onChange, onPendingChoice, onSpatial }: any) => <>
  <button onClick={() => onSpatial(true)}>choose Mako</button>
  <button onClick={() => onPendingChoice(true)}>choose DLL engine</button>
  <output data-testid="selected-build">{choice.build}</output>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.0.2c", quality: "balanced", sharpness: "soft", model: null })}>choose 402</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.1.1" })}>choose 411</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-lite", model: null })}>choose Lite</button>
  <button onClick={() => onChange({ ...choice, model: choice.model === "lite" ? "full" : "lite" })}>change model</button>
</> }));

import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { Navigation } from "@decky/ui";
import { GameView } from "./GameView";
import { addUpscalerMod, configureUpscaler, getUpscalerUserFileCandidates, installUpscaler, removeUpscalerMod } from "../api";
import { releasePage } from "./pageMemory";
import { takePendingReinstall } from "./userFileWatch";

const build = { family: "fsr", image: 1, cost: 1, available: true, supported: true, download_bytes: 100 };
const overview = { preferred: "fsr-4.1.1", gpu: "rdna2", display: [1920, 1200], job: null,
  builds: [{ ...build, id: "fsr-4.1.1", version: "4.1.1" }] } as unknown as UpscalersOverview;
const game = { liveAppid: 777, name: "Remake", isNonSteam: false, coverUrls: [] } as unknown as GameEntry;
const props = { game, overview, onBack: vi.fn(), onChanged: vi.fn() };
const installed = (status = "pending") => ({ analysis: { target: "/game", inputs: { dlss: ["nvngx.dll"] }, candidates: [] }, history: [],
  recipe_info: { recommended_input: "dlss", needs: [] },
  install: { build: "fsr-4.1.1", status, options: { quality: "native", sharpness: null, fg: "off", fg_route: null } } }) as unknown as GameDetail;
afterEach(() => { state.running = null; state.live = { ...state.live, active: false }; state.imageSaves = 0; cleanup(); releasePage(); vi.clearAllMocks(); });

it("saves quality and sharpness with one button", async () => {
  state.detail = installed();
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("change sharpness")); });
  await act(async () => { fireEvent.click(screen.getByText("up.quality.balanced")); });
  expect(screen.getAllByText("up.save")).toHaveLength(1);
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(state.imageSaves).toBe(1);
  expect(configureUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ quality: "balanced" }));
});

it("shows the Vulkan native exhausted correction message instead of the version message", async () => {
  const detail = installed() as any;
  detail.auto_correction = { state: "exhausted", reason: "vulkan_textures" };
  state.detail = detail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.autoCorrection.vulkanExhausted")).toBeTruthy();
  expect(screen.queryByText("up.autoCorrection.exhausted")).toBeNull();
  expect(screen.queryByText("up.autoCorrection.vulkan")).toBeNull();
});

it("keeps the existing exhausted message for version correction reasons", async () => {
  const detail = installed() as any;
  detail.auto_correction = { state: "exhausted", reason: "short_session" };
  state.detail = detail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.autoCorrection.exhausted").textContent).toBe("up.autoCorrection.exhausted");
  expect(screen.queryByText("up.autoCorrection.vulkanExhausted")).toBeNull();
  expect(screen.queryByText("up.autoCorrection.vulkan")).toBeNull();
});

it("keeps the installed frame generation multiplier when saving image settings", async () => {
  const detail = installed() as any;
  state.detail = { ...detail, install: { ...detail.install, options: { ...detail.install.options, fg: "on", fg_route: "game", fg_multiplier: 2 } } };
  await act(async () => { render(<GameView {...props} overview={{ ...overview, gpu: "intel", xemfg_available: true }} />); });
  await act(async () => { state.frameProps.onOptiscaler("on", "optiscaler"); });
  await act(async () => { state.frameProps.onMultiplier(4); });
  await act(async () => { fireEvent.click(screen.getByText("change sharpness")); });
  await act(async () => { fireEvent.click(screen.getByText("up.quality.balanced")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(configureUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ quality: "balanced", fg: "on", fg_route: "game", fg_multiplier: 2 }));
});

it("hands the render size back to the game's own preset", async () => {
  // PDC-XKSZ (#1452)
  state.detail = installed();
  state.advancedRows = true;
  try {
    await act(async () => { render(<GameView {...props} />); });
    await act(async () => { fireEvent.click(screen.getByText("up.quality.balanced")); });
    await act(async () => { fireEvent.click(screen.getByText("up.quality.useGame")); });
    await act(async () => { fireEvent.click(screen.getByText("up.save")); });
    expect(configureUpscaler).toHaveBeenLastCalledWith("777", expect.objectContaining({ quality: null }));
    await act(async () => { fireEvent.click(screen.getByText("up.quality.useGame")); });
    await act(async () => { fireEvent.click(screen.getByText("up.save")); });
    expect(configureUpscaler).toHaveBeenLastCalledWith("777", expect.objectContaining({ quality: "balanced" }));
  } finally {
    state.advancedRows = false;
  }
});

it("does not offer the game's quality where REFramework sets it on exit", async () => {
  state.detail = { ...installed(), recipe_info: { ...installed().recipe_info, quality_on_exit: true } } as unknown as GameDetail;
  state.advancedRows = true;
  try {
    await act(async () => { render(<GameView {...props} />); });
    expect(screen.queryByText("up.quality.useGame")).toBeNull();
  } finally {
    state.advancedRows = false;
  }
});

it.each([["set", false], ["missing", true], ["failed", true], [null, true]] as const)("asks to switch RDR2 to DirectX 12 only while Panel could not (%s)", async (configState, shown) => {
  // PDC-Z63N (#1470): Panel writes RDR2's API itself; before its first launch the game has no settings file yet.
  const detail = installed() as any;
  state.detail = { ...detail, recipe_info: { ...detail.recipe_info, game_config: true, game_config_matches: configState === "set" },
    install: configState ? { ...detail.install, game_config: [{ tag: "API", state: configState }] } : null };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 } as unknown as GameEntry} />); });
  expect(!!screen.queryByText("up.notice.rdr2Dx12")).toBe(shown);
});

it("says a change waits for a restart right under the scaler, also after leaving the page", async () => {
  state.running = { liveAppid: 777 };
  state.detail = installed();
  let page: ReturnType<typeof render>;
  await act(async () => { page = render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("change sharpness")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(screen.getByText("up.live.appliedNext")).toBeTruthy();
  expect(screen.getByText("up.restart.button")).toBeTruthy();
  const notice = screen.getByText("up.live.appliedNext");
  expect(notice.compareDocumentPosition(screen.getByText("during-play")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  page!.unmount();
  releasePage();
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.live.appliedNext")).toBeTruthy();
  state.running = null;
});

it("drops the in-game input hint once the scaler is seen working", async () => {
  state.running = { liveAppid: 777 };
  state.detail = installed();
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.input.recommended")).toBeTruthy();
  cleanup();
  state.live = { ...state.live, active: true };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it("does not ask for DLSS in the game when Luma supplies it", async () => {
  state.running = { liveAppid: 777 };
  const detail = installed();
  state.detail = { ...detail, recipe_info: { ...detail.recipe_info!, automatic: ["Luma"] } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it("hides quality when the game decides it", async () => {
  state.detail = { ...installed(), solution: { quality: { owner: "game" }, recommended_input: null, offered_fg_plan: null, fg_plan: null } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.quality.balanced")).toBeNull();
  expect(screen.getByText("up.quality.inGame")).toBeTruthy();
});

it("locks quality with one line when the game sized itself despite offering XeSS", async () => {
  const detail = installed();
  state.detail = { ...detail, analysis: { ...detail.analysis, inputs: { xess: ["libxess.dll"], fsr31: ["x.dll"] } },
    recipe_info: null, install: { ...detail.install!, quality_check: { result: "ignored", input: "FSR3", ratio: 2 } } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.quality.useInput")).toBeTruthy();
  expect(screen.getByText("up.quality.balanced").closest("div")).toBeTruthy();
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it("hides quality for a game that only offers its own FSR", async () => {
  const detail = installed();
  state.detail = { ...detail, analysis: { ...detail.analysis, inputs: { fsr31: ["x.dll"] } }, recipe_info: null } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.quality.balanced")).toBeNull();
  expect(screen.getByText("up.quality.inGame")).toBeTruthy();
});

it("keeps quality for an FSR-only game once the first launch shows it obeys", async () => {
  const detail = installed();
  state.detail = { ...detail, analysis: { ...detail.analysis, inputs: { fsr31: ["x.dll"] } }, recipe_info: null,
    install: { ...detail.install!, quality_check: { result: "respected", input: "FSR3", ratio: 1 } } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.quality.balanced")).toBeTruthy();
});

it("saves a new version chosen while playing for when the game closes, and keeps it on return", async () => {
  state.running = { liveAppid: 777 };
  state.detail = installed();
  const page = render(<GameView {...props} overview={{ ...overview, builds: [...overview.builds, { ...build, id: "fsr-4.0.2c", version: "4.0.2c" }] } as unknown as UpscalersOverview} />);
  await act(async () => { await Promise.resolve(); });
  await act(async () => { fireEvent.click(screen.getByText("choose 402")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(screen.getByText("up.live.appliedOnExit")).toBeTruthy();
  expect(screen.queryByText("up.save")).toBeNull();
  page.unmount();
  releasePage();
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  expect(screen.getByText("up.live.appliedOnExit")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getAllByText("up.discard")[0]); });
  state.running = null;
});

it("does not send the old OptiScaler release when changing build", async () => {
  state.running = null;
  const detail = installed() as any;
  state.detail = { ...detail, install: { ...detail.install, options: { ...detail.install.options, optiscaler_release: "stable" } } };
  await act(async () => { render(<GameView {...props} overview={{ ...overview, builds: [...overview.builds, { ...build, id: "fsr-4.0.2c", version: "4.0.2c" }] } as unknown as UpscalersOverview} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose 402")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(installUpscaler).toHaveBeenCalledWith("777", expect.not.objectContaining({ optiscaler_release: "stable" }));
});

it("saves a quality chosen while playing a REFramework game for when the game closes", async () => {
  state.running = { liveAppid: 777 };
  const detail = installed();
  state.detail = { ...detail, recipe_info: { ...detail.recipe_info, quality_on_exit: true } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.quality.balanced")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(configureUpscaler).not.toHaveBeenCalled();
  expect(screen.getByText("up.live.appliedOnExit")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByText("up.quality.performance")); });
  expect(screen.getByText("up.save")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getAllByText("up.discard")[0]); });
  state.running = null;
});

it("asks REFramework games to run full screen at the display's resolution", async () => {
  const detail = installed();
  state.detail = { ...detail, recipe_info: { ...detail.recipe_info, quality_on_exit: true } } as unknown as GameDetail;
  const plain = state.t;
  state.t = (key: string, params?: Record<string, unknown>) => params?.size ? `${key} ${params.size}` : key;
  await act(async () => { render(<GameView {...props} overview={{ ...overview, display: [800, 1280] } as unknown as UpscalersOverview} />); });
  expect(screen.getByText("up.recipe.fullResolution 1280x800")).toBeTruthy();
  state.t = plain;
});

it.each([false, true])("only queues the first install while playing if it needs no GE consent (overlap: %s)", async (overlap) => {
  state.running = { liveAppid: 777 };
  state.detail = { analysis: { target: "/game", inputs: { fsr31: ["LiesofP/Binaries/Win64/amd_fidelityfx_dx12.dll"] }, candidates: [] }, history: [],
    recipe_info: null, install: null } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  if (overlap) vi.mocked(readAppDetails).mockResolvedValueOnce({ launch: "PROTON_FSR4_UPGRADE=1 %command%", compatName: "", compatDisplay: "" });
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  expect(installUpscaler).not.toHaveBeenCalled();
  if (overlap) {
    expect(screen.queryByText("up.live.appliedOnExit")).toBeNull();
    expect(screen.getByText("up.error.generic")).toBeTruthy();
  } else {
    expect(screen.getByText("up.live.appliedOnExit")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getAllByText("up.discard")[0]); });
  }
  state.running = null;
});

it("tells a game that needs a separate mod why OptiScaler loaded without upscaling", async () => {
  const detail = installed("loaded");
  state.detail = { ...detail, analysis: { ...detail.analysis, inputs: {} },
    recipe_info: { recommended_input: null, needs: ["mod"], page: "Elden-Ring-(ERSS‐FG)", status: "works" } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.status.loadedNeedsMod")).toBeTruthy();
  expect(screen.queryByText("up.status.loaded")).toBeNull();
});

it("blames the user file version known not to load when OptiScaler loads without upscaling", async () => {
  const detail = installed("loaded");
  state.detail = { ...detail, recipe_info: { recommended_input: null, needs: ["reframework"], user_files: [{ id: "puredark-upscaler-base",
    name: "UpscalerBasePlugin", page_url: "", version: "1.1.2", installed_version: "1.2.0", filename: "UpscalerBasePlugin-502-1-2-0-1734538315.zip", state: "avoid" }] } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getAllByText("up.userFile.avoid").length).toBeGreaterThan(0);
  expect(screen.queryByText("up.status.loaded")).toBeNull();
});

it("reinstalls a game with anti-cheat for a new mod without asking about the anti-cheat again", async () => {
  const { markPendingReinstall } = await import("./userFileWatch");
  const { installUpscaler } = await import("../api");
  const detail = installed();
  state.detail = { ...detail, analysis: { ...detail.analysis, anti_cheat: true } } as unknown as GameDetail;
  markPendingReinstall("777");
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { await Promise.resolve(); });
  expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ confirm_anti_cheat: true }));
});

it("asks again for a signed-only game whose old install has no recorded acceptance", async () => {
  const { installUpscaler } = await import("../api");
  const { markPendingReinstall } = await import("./userFileWatch");
  const detail = installed();
  state.detail = { ...detail, analysis: { ...detail.analysis, anti_cheat: true, anti_cheat_kind: "signed_only" } } as unknown as GameDetail;
  markPendingReinstall("777");
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { await Promise.resolve(); });
  expect(installUpscaler).not.toHaveBeenCalledWith("777", expect.objectContaining({ confirm_anti_cheat: true }));
});

const protonOverview = { ...overview, builds: [
  { ...build, id: "fsr-4.1.1", version: "4.1.1", engine: "optiscaler" },
  { ...build, id: "proton-fsr4", version: "4", engine: "proton" },
] } as unknown as UpscalersOverview;
const forgetRequests = async (appid = "777") => {
  const { readInstallJobId, clearInstallRequest } = await import("./jobRunner");
  const id = readInstallJobId(appid);
  if (id) clearInstallRequest(appid, id);
};
const protonInstalled = (analysis: Record<string, unknown>) => {
  const detail = installed("installed") as any;
  return { ...detail, analysis: { ...detail.analysis, anti_cheat_exempt: ["proton"], ...analysis }, install: { ...detail.install, build: "proton-fsr4", anti_cheat_accepted: false } } as unknown as GameDetail;
};

it("asks for the signed-only confirmation when a Proton install is switched to OptiScaler", async () => {
  await forgetRequests();
  state.detail = protonInstalled({ anti_cheat: true, anti_cheat_kind: "signed_only" });
  await act(async () => { render(<GameView {...props} overview={protonOverview} />); });
  expect(screen.queryByText("up.error.anti_cheat")).toBeNull();
  await act(async () => { fireEvent.click(screen.getByText("choose 411")); });
  expect(screen.getByText("up.error.anti_cheat")).toBeTruthy();
  expect((screen.getByText("up.save") as HTMLButtonElement).disabled).toBe(true);
  await act(async () => { fireEvent.click(screen.getByText("up.error.anti_cheat.confirm")); });
  expect((screen.getByText("up.save") as HTMLButtonElement).disabled).toBe(false);
});

it("never sends the EasyAntiCheat confirmation for a Proton install without showing the warning", async () => {
  const { installUpscaler } = await import("../api");
  const { markPendingReinstall } = await import("./userFileWatch");
  await forgetRequests();
  state.detail = protonInstalled({ anti_cheat: true, anti_cheat_kind: "warn" });
  markPendingReinstall("777");
  await act(async () => { render(<GameView {...props} overview={protonOverview} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose 411")); });
  expect(screen.getByText("up.error.anti_cheat")).toBeTruthy();
  expect(installUpscaler).not.toHaveBeenCalledWith("777", expect.objectContaining({ confirm_anti_cheat: true }));
});

it("saves the native Vulkan switch through the same build installation", async () => {
  const { installUpscaler } = await import("../api");
  await forgetRequests();
  state.advancedRows = true;
  state.detail = { ...installed(), solutions: { "fsr-4.1.1": {
    effective_api: "vulkan", api_source: "recipe", quality: { owner: "panel" }, vulkan_native_available: true,
  } } };
  try {
    await act(async () => { render(<GameView {...props} draft={{ choice: { build: "fsr-4.1.1", quality: "native", sharpness: null }, advanced: true }} />); });
    await act(async () => { fireEvent.click(screen.getByText("up.vulkan.native")); });
    await act(async () => { fireEvent.click(screen.getByText("up.save")); });
    expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ build: "fsr-4.1.1", vulkan_native: true }));
    expect(configureUpscaler).not.toHaveBeenCalled();
  } finally {
    state.advancedRows = false;
  }
});

it("rejects ambiguous Steam options before fast frame generation configuration", async () => {
  state.job = null;
  state.detail = installed();
  await act(async () => { render(<GameView {...props} />); });
  vi.mocked(readAppDetails).mockResolvedValueOnce({ launch: "sh -c 'PROTON_MLFG_UPGRADE=1 %command%'", compatName: "", compatDisplay: "" });
  await expect(state.frameProps.onApplyOptiscaler("on", "optiscaler")).rejects.toThrow("ge_upgrade_unreadable");
  expect(configureUpscaler).not.toHaveBeenCalled();
  expect(installUpscaler).not.toHaveBeenCalled();
});

it.each(["removed", "broken"])("does not display yesterday's repair notice for a %s installation", async (status) => {
  const detail = installed("broken");
  state.detail = {
    ...detail, install: status === "removed" ? null : detail.install,
    auto_repair_attempt: { result: "success", buildid: "410", at: 1 },
  };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.autoRepair.success")).toBeNull();
});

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
