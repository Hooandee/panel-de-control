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
  installUpscaler: vi.fn(async () => {
    state.job = { id: `ui-retry-${++state.nextId}`, appid: "777", kind: "install", state: "running", phase: "download", done: 0, total: 100 };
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
vi.mock("@decky/ui", () => ({ Focusable: ({ children }: any) => <div>{children}</div>, Navigation: {}, ConfirmModal: () => null }));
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
    Fold: ({ label, onToggle }: any) => state.advancedRows ? <button onClick={onToggle}>{label}</button> : null,
    PickerButton: ({ label, value, options, onChange, disabled }: any) => <label>{label}
      <select aria-label={label} value={value} onChange={(event) => onChange(event.target.value)} disabled={disabled}>
        {options.map((option: any) => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
    </label>,
    ListRow: ({ label, onPress }: any) => state.advancedRows ? <button onClick={onPress}>{label}</button> : null, SegmentRow: ({ options, onChange }: any) => <div>{options.map((o: any) => <button key={o.value} onClick={() => onChange?.(o.value)}>{o.label}</button>)}</div>, statusColor: () => "",
    ActionButton: ({ label, onPress, disabled }: any) => <button disabled={disabled} onClick={onPress}>{label}</button> };
});
vi.mock("./ModelPicker", () => ({ ModelPicker: ({ choice, onChange, onPendingChoice, onSpatial }: any) => <>
  <button onClick={() => onSpatial(true)}>choose Mako</button>
  <button onClick={() => onPendingChoice(true)}>choose DLL engine</button>
  <output data-testid="selected-build">{choice.build}</output>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.0.2c", quality: "balanced", sharpness: "soft", model: null })}>choose 402</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.1.1" })}>choose 411</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-lite", model: null })}>choose Lite</button>
</> }));

import { readAppDetails } from "../launch/steamApi";
import { GameView } from "./GameView";
import { configureUpscaler, installUpscaler } from "../api";
import { releasePage } from "./pageMemory";

const build = { family: "fsr" as const, image: 1, cost: 1, available: true, supported: true, download_bytes: 100 };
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
const forgetRequests = async () => {
  const { readInstallJobId, clearInstallRequest } = await import("./jobRunner");
  const id = readInstallJobId("777");
  if (id) clearInstallRequest("777", id);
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

it("saves an OptiScaler release change through a same-build reinstall from Advanced", async () => {
  await forgetRequests();
  state.advancedRows = true;
  state.detail = installed();
  try {
    await act(async () => { render(<GameView {...props} />); });
    expect(screen.queryByLabelText("up.optiscalerRelease.title")).toBeNull();
    await act(async () => { fireEvent.click(screen.getByText("up.advanced")); });
    const picker = screen.getByLabelText("up.optiscalerRelease.title") as HTMLSelectElement;
    expect(picker.value).toBe("recommended");
    expect(Array.from(picker.options, (option) => option.value)).toEqual(["recommended", "stable", "nightly"]);
    await act(async () => { fireEvent.change(picker, { target: { value: "nightly" } }); });
    await act(async () => { fireEvent.click(screen.getByText("up.save")); });
    expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ build: "fsr-4.1.1", optiscaler_release: "nightly" }));
    expect(configureUpscaler).not.toHaveBeenCalled();
  } finally {
    state.advancedRows = false;
    await forgetRequests();
  }
});

it("shows the receipt version and XeFG route until changing back to Recommended", async () => {
  await forgetRequests();
  state.advancedRows = true;
  const translate = state.t;
  state.t = (key, params) => key === "up.optiscalerRelease.installed" ? String(params?.version) : key;
  const detail = installed();
  const proposed = { quality: { owner: "panel" }, fg_plan: null, offered_fg_plan: null };
  const xefg = { input: "xefg", output: "xefg", source: "game" };
  state.detail = { ...detail, solutions: { "fsr-4.1.1": proposed }, install: {
    ...detail.install, archive: "optiscaler-10-nightly", configured_version: "4.1.2",
    components: [{ id: "optiscaler-10-nightly", version: "nightly-20261205" }],
    solution: { ...proposed, offered_fg_plan: { route: "game", routes: { game: xefg } } },
    options: { ...detail.install?.options, optiscaler_release: "nightly" },
  } };
  try {
    await act(async () => { render(<GameView {...props} />); });
    await act(async () => { fireEvent.click(screen.getByText("up.advanced")); });
    const picker = screen.getByLabelText("up.optiscalerRelease.title") as HTMLSelectElement;
    expect(picker.value).toBe("nightly");
    expect(screen.getByText("nightly-20261205")).toBeTruthy();
    expect(state.frameProps.routes.game).toMatchObject(xefg);
    await act(async () => { fireEvent.change(picker, { target: { value: "recommended" } }); });
    expect(state.frameProps.routes.game).toBeUndefined();
    expect(screen.getByText("nightly-20261205")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByText("up.save")); });
    expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ optiscaler_release: "recommended" }));
    expect(configureUpscaler).not.toHaveBeenCalled();
  } finally {
    state.t = translate;
    state.advancedRows = false;
    await forgetRequests();
  }
});

it.each(["anr", "helixsr-fg"] as const)("keeps the Nightly build when enabling %s from its applied plan", async (route) => {
  await forgetRequests();
  const detail = installed();
  const applied = { quality: { owner: "panel" }, offered_fg_plan: { routes: { [route]: { source: route } } } };
  state.detail = { ...detail, install: { ...detail.install, build: "fsr-3.1", solution: applied,
    options: { ...detail.install?.options, optiscaler_release: "nightly", model: "full" } } };
  const builds = [
    { ...build, id: "fsr-3.1", version: "3.1.5", engine: "optiscaler" as const, anr: false },
    { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", engine: "optiscaler" as const, anr: true },
  ];
  vi.mocked(installUpscaler).mockRejectedValueOnce(new Error("stop_after_request"));
  await act(async () => { render(<GameView {...props} overview={{ ...overview, builds, anr_build: "fsr-4.1.2-beta" }} />); });
  await act(async () => { await expect(state.frameProps.onApplyOptiscaler("on", route)).rejects.toThrow("stop_after_request"); });
  expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({
    build: "fsr-3.1", model: "full", optiscaler_release: "nightly", fg: "on", fg_route: route,
  }));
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
