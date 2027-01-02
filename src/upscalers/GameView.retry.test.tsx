// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameDetail, UpscalersOverview, UpscalerJob } from "./types";
import type { GameEntry } from "../launch/steamApi";

const state = vi.hoisted(() => ({ detail: null as unknown, job: null as unknown, nextId: 0, running: null as any, advancedRows: false, frameProps: null as any, verifyPending: undefined as (() => Promise<void>) | undefined, t: (key: string, _params?: Record<string, unknown>) => key }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("./scalerTransition", async (importOriginal) => ({
  ...await importOriginal<typeof import("./scalerTransition")>(),
  prepareScalerTransition: vi.fn(async () => null),
}));
vi.mock("../api", () => ({
  getUpscalerModCandidates: vi.fn(async () => ({ folder: "/home/deck/Downloads", candidates: [] })),
  addUpscalerMod: vi.fn(),
  restoreForeignUpscaler: vi.fn(),
  getUpscalerLaunchReceipt: vi.fn(async () => null),
  removeUpscalerMod: vi.fn(),
  getMakoStatus: vi.fn(async () => ({ profiles: {} })),
  setUpscalerLaunchReceipt: vi.fn(async () => true),
  getUpscalersGame: vi.fn(async () => {
    if (state.detail instanceof Error) throw state.detail;
    return state.detail;
  }),
  setUpscalersExe: vi.fn(),
  setEclipseMod: vi.fn(),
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
  verifyUpscaler: vi.fn(async () => ({ status: "active" })),
  refreshUpscalerWiki: vi.fn(async () => ({ updated: false })),
  recordUpscalerArgs: vi.fn(async () => ({})),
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
vi.mock("../launch/steamApi", () => ({ assignedProton: vi.fn(), movedToWindows: vi.fn(() => false), setWindowsVersion: vi.fn(async () => true), usesProton: (d: { compatName: string }) => d.compatName.includes("proton"), readAppDetails: vi.fn(async () => ({ compatName: "", launch: "" })), writeLaunchOptions: vi.fn(() => true) }));
vi.mock("../launch/useProtonCapabilities", () => ({ useProtonCapabilities: () => ({ status: "loading" }) }));
vi.mock("./CompareView", () => ({ CompareView: () => null, isComparing: () => false }));
vi.mock("./IdentityModal", () => ({ openIdentityModal: vi.fn() }));
vi.mock("./shortcutHint", () => ({ readShortcutHint: vi.fn() }));
vi.mock("./MakoScaling", () => ({ MakoScaling: () => null }));
vi.mock("./AdvancedIni", () => ({ AdvancedIni: () => null }));
vi.mock("./LivePanel", () => ({ DuringPlay: () => null, useUpscalerLive: (_appid: string, playing: boolean, verifyPending?: () => Promise<void>) => {
  state.verifyPending = playing ? verifyPending : undefined;
  return [{ fps: null, render: null, output: null, generating: null, canPause: false }, vi.fn()];
} }));
vi.mock("./WikiFacts", () => ({ WikiFacts: () => null }));
vi.mock("./restartGame", () => ({ restartGame: vi.fn() }));
vi.mock("../navigation/showModal", () => ({ showModal: vi.fn() }));
vi.mock("./FrameGenRow", () => ({ FrameGenRow: (props: any) => { state.frameProps = props; return state.advancedRows ? props.renderAdvanced(null) : null; } }));
vi.mock("./parts", () => {
  const Box = ({ children }: any) => <div>{children}</div>;
  return { Row: Box, Note: Box, Label: Box, ListCard: Box, Notice: Box, Skeleton: () => null, Spinner: () => null,
    Fold: () => null,
    ListRow: ({ label, onPress }: any) => state.advancedRows ? <button onClick={onPress}>{label}</button> : null, SegmentRow: ({ options }: any) => <div>{options.map((o: any) => <span key={o.value}>{o.label}{o.caption && <small>{o.caption}</small>}</span>)}</div>, statusColor: () => "",
    ActionButton: ({ label, onPress, disabled }: any) => <button disabled={disabled} onClick={onPress}>{label}</button> };
});
vi.mock("./ModelPicker", () => ({ ModelPicker: ({ choice, onChange, onPendingChoice, onSpatial, spatial, testedDefault }: any) => <>
  <button onClick={() => onSpatial(true)}>choose Mako</button>
  <button onClick={() => onPendingChoice(true)}>choose DLL engine</button>
  <output data-testid="selected-build" data-spatial={spatial} data-tested-mode={testedDefault?.mode} data-tested-build={testedDefault?.build} data-tested-model={testedDefault?.model}>{choice.build}</output>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.0.2c", quality: "balanced", sharpness: "soft", model: null })}>choose 402</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-4.1.1" })}>choose 411</button>
  <button onClick={() => onChange({ ...choice, build: "fsr-lite", model: null })}>choose Lite</button>
</> }));

import { openFilePicker } from "@decky/api";
import { GameView } from "./GameView";
import { pressUpscalerKeyInGame } from "./gameHotkey";
import { recordUiEvent } from "../system/uiEvents";
import { showModal } from "../navigation/showModal";
import { installUpscaler, configureUpscaler, getMakoStatus, refreshUpscalerWiki, setUpscalersExe, verifyUpscaler } from "../api";
import { readInstallRequest, startInstallJob, trackJob } from "./jobRunner";
import { assignedProton, movedToWindows, readAppDetails, setWindowsVersion } from "../launch/steamApi";
import { cancelPendingInstall, pendingInstall } from "./pendingInstall";
import { releasePage, showGame } from "./pageMemory";
import { pendingGamePicks } from "./pickUserFile";
import { forgetWatchFailure, recordWatchFailure } from "./userFileWatch";

const build = { family: "fsr" as const, image: 1, cost: 1, available: true, supported: true, download_bytes: 100 };
const overview = { preferred: "fsr-4.1.1", gpu: "rdna2", display: [1920, 1200], job: null,
  builds: [{ ...build, id: "fsr-4.1.1", version: "4.1.1" }, { ...build, id: "fsr-4.0.2c", version: "4.0.2c" }] } as UpscalersOverview;
const game = { liveAppid: 777, name: "Stellar Blade", isNonSteam: false, coverUrls: [] } as unknown as GameEntry;
const props = { game, overview, onBack: vi.fn(), onChanged: vi.fn() };
afterEach(() => { state.running = null; state.advancedRows = false; state.t = (key) => key; cleanup(); releasePage(); vi.clearAllMocks(); vi.useRealTimers(); });

it.each([true, false])("retries 402 after remount and download failure (installation removed: %s)", async (removed) => {
  vi.useFakeTimers();
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "native", sharpness: null, fg: "off", fg_route: null } } } as unknown as GameDetail;
  let page: ReturnType<typeof render>;
  await act(async () => { page = render(<GameView {...props} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.1.1");
  await act(async () => { fireEvent.click(screen.getByText("choose 402")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(installUpscaler).toHaveBeenCalledTimes(1);
  const requested = structuredClone(vi.mocked(installUpscaler).mock.calls[0][1]);
  expect(requested.build).toBe("fsr-4.0.2c");
  page!.unmount();
  showGame(null);
  if (removed) state.detail = { ...(state.detail as object), install: null };
  await act(async () => { page = render(<GameView {...props} overview={{ ...overview, job: state.job as UpscalerJob }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  state.job = { ...(state.job as object), state: "error", error: "download_failed" };
  await act(async () => { await vi.advanceTimersByTimeAsync(300); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  await act(async () => { fireEvent.click(screen.getByText("up.retry")); });
  expect(installUpscaler).toHaveBeenNthCalledWith(2, "777", requested);
  expect(recordUiEvent).toHaveBeenCalledWith("upscalers", "retry", expect.objectContaining({
    appid: "777", build: "fsr-4.0.2c", quality: "balanced",
  }), true);
  for (const call of vi.mocked(recordUiEvent).mock.calls) {
    expect(call[2]).not.toHaveProperty("env");
    expect(call[2]).not.toHaveProperty("launchOptions");
  }
  state.job = { ...(state.job as object), state: "done" };
  await act(async () => { await vi.advanceTimersByTimeAsync(300); });
});


it.each([true, false])("clears failed intent after explicit configuration (job still in overview: %s)", async (visibleJob) => {
  vi.useFakeTimers();
  const started = await startInstallJob({ appid: "777", liveAppid: 777, isNonSteam: false },
    { build: "fsr-4.0.2c", quality: "balanced", sharpness: "soft" });
  state.job = { ...started, state: "error", error: "download_failed" };
  await vi.advanceTimersByTimeAsync(300);
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "native", sharpness: null } } };
  await act(async () => { render(<GameView {...props} overview={{ ...overview, job: visibleJob ? state.job as UpscalerJob : null }} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose 411")); });
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.1.1");
  expect(readInstallRequest("777", started.id)).toBeNull();
});


it.each([false, true])("only summarizes model changes when both builds have models (origin has models: %s)", async (hasModels) => {
  state.job = null;
  state.t = (key, params) => key === "up.change.model" ? `${key}: ${params?.from} → ${params?.to}` : key;
  const source = { ...build, id: "source", family: hasModels ? "fsr" : "xess", version: "2", ...(hasModels ? { models: ["full", "lite"] } : {}) };
  const target = { ...build, id: "fsr-lite", version: "4.1.2", models: ["lite"] };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "source", status: "not_run", options: { quality: null, sharpness: null, model: null } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: hasModels ? 779 : 778 }}
    overview={{ ...overview, builds: [source, target] } as UpscalersOverview} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose Lite")); });
  expect(screen.getByText("up.change.version")).toBeTruthy();
  if (hasModels) expect(screen.getByText("up.change.model: up.model.full → up.model.lite")).toBeTruthy();
  else expect(screen.queryByText(/^up.change.model:/)).toBeNull();
});

it.each([
  ["dll", undefined, "4.0.2c", "4.0.2c", "FSR 4.0.2c (up.mode.dll) → FSR 4.0.2c (OptiScaler)"],
  ["optiscaler", "dll", "4.0.2c", "4.0.2c", "FSR 4.0.2c (OptiScaler) → FSR 4.0.2c (up.mode.dll)"],
  ["dll", "optiscaler", "4.0.2c", "4.1.2", "FSR 4.0.2c (up.mode.dll) → FSR 4.1.2 (OptiScaler)"],
  [undefined, "optiscaler", "4.0.2c", "4.1.2", "FSR 4.0.2c → FSR 4.1.2"],
])("distinguishes installation modes in the pending version summary (%s → %s)", async (fromEngine, toEngine, fromVersion, toVersion, expected) => {
  state.job = null;
  state.t = (key, params) => key === "up.change.version" ? `${params?.from} → ${params?.to}` : key;
  const source = { ...build, id: "mode-source", version: fromVersion, engine: fromEngine };
  const target = { ...build, id: "fsr-lite", version: toVersion, engine: toEngine };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "mode-source", status: "not_run", options: { quality: null, sharpness: null, model: null } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 780 }}
    overview={{ ...overview, builds: [source, target] } as UpscalersOverview} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose Lite")); });
  expect(screen.getByText(expected!)).toBeTruthy();
});


it("uses the same game-focus guard for the FPS style button", async () => {
  state.job = null;
  state.running = { appid: "777", liveAppid: 777, name: "Stellar Blade" };
  state.advancedRows = true;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "active", options: { quality: "native", fg: "off" } } };
  await act(async () => { render(<GameView {...props} draft={{ choice: { build: "fsr-4.1.1", quality: "native", fg: "off", sharpness: null }, advanced: true }} />); });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "up.play.fpsStyle" })));
  expect(pressUpscalerKeyInGame).toHaveBeenCalledWith("777", "fps_style");
});

it("keeps the external Helix page free of replacement and inactive installation controls", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { dlss: true }, candidates: [], foreign: true,
    foreign_identity: { engine: "helixsr", variant: "dlss" } }, history: [], install: null };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 781 }} />); });
  expect(screen.queryByTestId("selected-build")).toBeNull();
  expect(screen.queryByText("up.activate")).toBeNull();
  expect(screen.queryByText("up.section.quality")).toBeNull();
  expect(screen.getByText("HelixSR DLSS")).toBeTruthy();
});

it.each([null, [800, 1280], [3840, 2160]])("does not invent game resolution from display %s", async (display) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "native", fg: "off" } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 782 }}
    overview={{ ...overview, display } as UpscalersOverview} />); });
  expect(screen.getByText("up.quality.native")).toBeTruthy();
  expect(screen.queryByText(/^\d+p$/)).toBeNull();
});
it("uses the observed game output for quality captions", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] },
    history: [{ facts: { resolution: { render: [853, 480], output: [1280, 720] } } }],
    install: { build: "fsr-4.1.1", status: "active", options: { quality: "native", fg: "off" } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 783 }} />); });
  expect(screen.getByText("720p")).toBeTruthy();
  expect(screen.getByText("480p")).toBeTruthy();
});

it("refreshes installed Mako status without claiming runtime activity", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  state.t = (key, params) => params?.name ? `${key}: ${params.name}` : key;
  await act(async () => { render(<GameView {...props} />); });
  vi.mocked(getMakoStatus).mockResolvedValueOnce({ profiles: { "777": { scaling_enabled: true } } } as any);
  await act(async () => window.dispatchEvent(new Event("pdc-mako-changed")));
  expect(screen.getByText("up.state.installed: Mako")).toBeTruthy();
  expect(screen.queryByText("up.state.working: Mako")).toBeNull();
});

it("does not offer the previous OptiScaler action while a DLL model is unchosen", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByRole("button", { name: "up.activate" })).toBeTruthy();
  fireEvent.click(screen.getByText("choose DLL engine"));
  expect(screen.queryByRole("button", { name: "up.activate" })).toBeNull();
  expect(screen.queryByText("up.section.quality")).toBeNull();
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.1.1");
});


it.each([undefined, false, true])("shows the Luma prerequisite only when not detected (%s)", async (detected) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    recipe_info: { needs: ["luma", "mod"], luma_detected: detected } };
  await act(async () => { render(<GameView {...props} />); });
  expect(!!screen.queryByText("up.recipe.need.luma")).toBe(!detected);
  // The mod card says it is required; the generic "needs a mod" notice would repeat it.
  expect(screen.queryByText("up.recipe.need.mod")).toBeNull();
  expect(screen.queryByText("up.detect.noinputs")).toBeNull();
});

it("removes the Luma requirement when choosing Mako", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    recipe_info: { needs: ["luma"] } };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.recipe.need.luma")).toBeTruthy();
  fireEvent.click(screen.getByText("choose Mako"));
  expect(screen.queryByText("up.recipe.need.luma")).toBeNull();
});

it.each([undefined, false, true])("announces automatic Luma only when not detected (%s)", async (detected) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    recipe_info: { needs: ["luma"], luma_detected: detected, automatic: ["Luma"] } };
  await act(async () => { render(<GameView {...props} />); });
  expect(!!screen.queryByText("up.recipe.automatic.luma")).toBe(!detected);
  expect(screen.queryByText("up.recipe.need.luma")).toBeNull();
  expect((screen.getByRole("button", { name: "up.activate" }) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(screen.getByText("choose Mako"));
  expect(screen.queryByText("up.recipe.automatic.luma")).toBeNull();
});

it("allows attempting unresolved OptiScaler recipes while leaving Mako independent", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    recipe_info: { needs: ["luma"], blocked: true } };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.recipe.blocked")).toBeTruthy();
  const activate = screen.getByRole("button", { name: "up.activate" }) as HTMLButtonElement;
  expect(activate.disabled).toBe(false);
  await act(async () => { fireEvent.click(activate); });
  expect(installUpscaler).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("choose Mako"));
  expect(screen.queryByText("up.recipe.blocked")).toBeNull();
  expect(screen.queryByText("up.recipe.need.luma")).toBeNull();
});

it("allows applying a selected build despite an unresolved recipe warning", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "native", sharpness: null } },
    recipe_info: { needs: ["luma"], blocked: true } };
  await act(async () => { render(<GameView {...props} />); });
  fireEvent.click(screen.getByText("choose 402"));
  expect((screen.getByRole("button", { name: "up.save" }) as HTMLButtonElement).disabled).toBe(false);
  await act(async () => { fireEvent.click(screen.getByText("up.save")); });
  expect(installUpscaler).toHaveBeenCalledWith("777", expect.objectContaining({ build: "fsr-4.0.2c", quality: "balanced" }));
});


it("offers the bridge build when repairing an older DXGI install", async () => {
  state.job = null;
  const bridge = { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", proxy: "dxgi.dll", status: "pending", repair_build: bridge.id,
      options: { quality: "balanced", fg: "off", optiscaler_release: "stable" } } } as unknown as GameDetail;
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 582010 }}
    overview={{ ...overview, builds: [...overview.builds, bridge] }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe(bridge.id);
  expect(screen.getByText("up.deactivate")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByText("up.repair")); });
  const choice = vi.mocked(installUpscaler).mock.calls[0][1];
  expect(choice).toMatchObject({ build: bridge.id, quality: "balanced" });
  expect(choice.optiscaler_release).toBeUndefined();
});

it.each(["MHW-FSR", "DigimonDLSS"])("does not ask for the internal FSR 3.1 input of %s in the game menu", async (bridge) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { dlss: ["nvngx_dlss.dll"] }, candidates: [] }, history: [],
    recipe_info: { automatic: [bridge], needs: [] }, install: null,
    solutions: { [overview.preferred]: { recommended_input: "fsr31", dependencies: [], quality: { owner: "panel" } } } };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it.each(["optiscaler", "dll", "helixsr", "proton"])("only shows the game input recommendation for OptiScaler (%s)", async (engine) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { xess: ["libxess.dll"] }, candidates: [] }, history: [],
    recipe_info: { recommended_input: "xess", needs: [] }, install: null };
  const selected = { ...build, id: "input-guidance", version: "4.1.2", engine };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 998 }}
    overview={{ ...overview, preferred: selected.id, builds: [selected] } as UpscalersOverview} />); });
  if (engine === "optiscaler") expect(screen.getByText("up.input.recommended")).toBeTruthy();
  else expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it.each([
  [false, true, "FSR 4.1.1 → FSR 4.1.1 Lite"],
  [true, false, "FSR 4.1.1 Lite → FSR 4.1.1"],
])("names both DLL variants in the pending change (%s → %s)", async (sourceLite, targetLite, expected) => {
  state.job = null;
  state.t = (key, params) => key === "up.change.version" ? `${params?.from} → ${params?.to}` : key;
  const source = { ...build, id: "dll-source", engine: "dll", version: "4.1.1", ...(sourceLite ? { models: ["lite"] } : {}) };
  const target = { ...build, id: "fsr-lite", engine: "dll", version: "4.1.1", ...(targetLite ? { models: ["lite"] } : {}) };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: source.id, status: "not_run", options: { quality: null, sharpness: null, model: null } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 790 }}
    overview={{ ...overview, builds: [source, target] } as UpscalersOverview} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose Lite")); });
  expect(screen.getByText(expected)).toBeTruthy();
  expect(screen.queryByText("up.change.model")).toBeNull();
});

it("hides quality only where the game decides it, without blocking the other choices", async () => {
  state.job = null;
  const normal = { effective_api: "d3d12", api_source: "detected", quality: { owner: "panel", reason: null }, fg_plan: { routes: { optiscaler: { input: "optiscaler" } }, route: "optiscaler" }, blocked_reason: null, dependencies: [], recipe_revision: 1 };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    solutions: { "fsr-4.1.1": normal, "fsr-4.0.2c": { ...normal, effective_api: "d3d11", api_source: "recipe", quality: { owner: "game", reason: "recipe" }, fg_plan: null, offered_fg_plan: normal.fg_plan, dependencies: ["luma"], input_reconciled: true } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 798 }} />); });
  expect(screen.getByText("up.section.quality")).toBeTruthy();
  expect(state.frameProps.routes).toHaveProperty("optiscaler");
  await act(async () => fireEvent.click(screen.getByText("choose 402")));
  expect(state.frameProps.routes).toHaveProperty("optiscaler");
  expect(state.frameProps.recommendedRoutes).toEqual({});
  expect(screen.queryByText("up.section.quality")).toBeNull();
  expect(screen.getByText("up.quality.inGame")).toBeTruthy();
  expect(screen.queryByText("up.detect.noinputs")).toBeNull();
  await act(async () => fireEvent.click(screen.getByText("up.activate")));
  expect(installUpscaler).toHaveBeenCalledWith("798", expect.objectContaining({ build: "fsr-4.0.2c", quality: "balanced", fg: "off" }));
});

it("disables incompatible installed FG without rewriting the stored quality", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "balanced", sharpness: "soft", fg: "on", fg_route: "optiscaler" } },
    solutions: { "fsr-4.1.1": { effective_api: "d3d11", api_source: "recipe", quality: { owner: "game", reason: "recipe" }, fg_plan: null, blocked_reason: "dependency_unresolved", dependencies: ["luma"], recipe_revision: 3 } } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 799 }} />); });
  await act(async () => { await state.frameProps.onApplyOptiscaler("off", null); });
  expect(configureUpscaler).toHaveBeenCalledWith("799", { fg: "off" }, null);
});

it.each(["fresh", "draft", "installed"])("applies the recipe recommendation only to a fresh choice: %s", async (mode) => {
  const choice = { build: "fsr-4.1.1", quality: "native" as const, sharpness: null, fg: "off" as const, fg_route: null, model: null };
  state.detail = { preferred: "fsr-4.0.2c", analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: mode === "installed" ? { build: choice.build, status: "not_run", options: choice } : null };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 778 }} draft={mode === "draft" ? { choice, advanced: false } : null} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe(mode === "fresh" ? "fsr-4.0.2c" : "fsr-4.1.1");
});

it("shows the closing launch notice of a job that finished while the page was closed", async () => {
  vi.useFakeTimers();
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  state.job = { id: "closed-page", appid: "791", kind: "install", state: "done", result: { overrides: ["dxgi=n,b"], args: [] } };
  vi.mocked(readAppDetails).mockResolvedValueOnce(null);
  trackJob({ id: "closed-page", appid: "791", kind: "install", state: "running" } as never, { appid: "791", liveAppid: 791, isNonSteam: false });
  await act(async () => { await vi.advanceTimersByTimeAsync(300); });
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 791 }} overview={{ ...overview, job: state.job as UpscalerJob }} />); });
  expect(screen.getByText("up.launch.failed")).toBeTruthy();
});

it("explains a retryable failure that ended while the page was closed", async () => {
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  const failed = { id: "closed-error", appid: "792", kind: "install", state: "error", error: "download_failed", phase: "download", done: 0, total: 0 } as UpscalerJob;
  state.job = failed;
  state.t = (key) => key === "up.error.download_failed" ? "Download failed" : key;
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 792 }} overview={{ ...overview, job: failed }} />); });
  expect(screen.getByText("Download failed")).toBeTruthy();
  expect(screen.getByText("up.retry")).toBeTruthy();
});

it("ignores another game's job progress and cancel control", async () => {
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  const other = { id: "other-game", appid: "1", kind: "install", state: "running", phase: "download", done: 1, total: 10 } as UpscalerJob;
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 793 }} overview={{ ...overview, job: other }} />); });
  expect(screen.queryByText("up.cancel")).toBeNull();
});

it("tells which option to change in the game's own menu", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    recipe_info: { needs: [], game_settings: [{ setting: "FidelityFX Super Resolution 2", value: "No" }] } };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.recipe.gameSetting")).toBeTruthy();
});

it.each([
  { appid: 1151640, input: "dlss", name: "NVIDIA DLSS", dependencies: ["hzd-dlss-unlocker"] },
  { appid: 2420110, input: "fsr31", name: "AMD FSR 3", dependencies: [] },
  { appid: 1174180, input: "fsr2", name: "AMD FSR 2.0", dependencies: [] },
])("puts $name above Activate without marking a different OptiScaler release", async ({ appid, input, name, dependencies }) => {
  state.job = null;
  state.t = (key, params) => key === "up.input.activate" ? String(params?.input) : key;
  const solution = { recommended_input: input, input_reconciled: dependencies.length > 0, dependencies, quality: { owner: "panel" } };
  state.detail = { analysis: { target: "/game", inputs: { [input]: ["/game/input.dll"] }, candidates: [] }, history: [], install: null,
    solutions: { "fsr-4.1.1": solution, "fsr-4.0.2c": solution }, preferred: "fsr-4.1.1",
    recipe_info: { needs: [], game_config: appid === 1174180, game_config_matches: appid === 1174180 } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: appid }}
    overview={{ ...overview, preferred: "fsr-4.0.2c", device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.1.1");
  expect(screen.getByTestId("selected-build").dataset.testedMode).toBeUndefined();
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  const activation = screen.getByRole("button", { name: "up.activate" });
  expect(activation.parentElement?.previousElementSibling?.textContent).toBe(name);
  expect(screen.getAllByText(name)).toHaveLength(1);
  expect(screen.queryByText("up.input.recommended")).toBeNull();
  await act(async () => { fireEvent.click(screen.getByText("choose 402")); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  expect(screen.getAllByText(name)).toHaveLength(1);
  expect((activation as HTMLButtonElement).disabled).toBe(false);
});

it.each([
  { device: "steam_machine", input: ["nvngx_dlss.dll"], dependencies: [], reconciled: false, showHint: false },
  { device: "steam_machine", input: ["nvngx_dlss.dll"], dependencies: ["hzd-dlss-unlocker"], reconciled: false, showHint: false },
  { device: "steam_machine", input: [], dependencies: ["hzd-dlss-unlocker"], reconciled: true, showHint: false },
  { device: "desktop_pc", input: ["nvngx_dlss.dll"], dependencies: ["hzd-dlss-unlocker"], reconciled: true, showHint: true },
])("omits the star without safely matched evidence (%j)", async ({ device, input, dependencies, reconciled, showHint }) => {
  const solution = { recommended_input: "dlss", input_reconciled: reconciled, dependencies, quality: { owner: "panel" } };
  state.detail = { analysis: { target: "/game", inputs: { dlss: input }, candidates: [] }, history: [], install: null,
    solutions: { "fsr-4.1.1": solution }, recipe_info: { needs: [] } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1151640 }}
    overview={{ ...overview, device, gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  expect(!!screen.queryByText("up.input.activate")).toBe(showHint);
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it.each(["draft", "installed", "luma", "failed"])("leaves the player's Forbidden West choice alone after %s", async (mode) => {
  const choice = { build: "fsr-4.0.2c", quality: "balanced" as const, sharpness: null, model: null };
  state.detail = { analysis: { target: "/game", inputs: { fsr31: ["amd_fidelityfx_dx12.dll"] }, candidates: [] }, history: [],
    install: mode === "installed" ? { build: choice.build, options: choice, status: "not_run" } : null,
    recipe_info: { needs: [], luma_detected: mode === "luma" },
    failed_builds: mode === "failed" ? [{ build: "fsr-4.1.1" }] : [] };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 2420110 }}
    draft={mode === "draft" ? { choice, advanced: false } : null}
    overview={{ ...overview, preferred: mode === "failed" ? choice.build : "fsr-4.1.1", device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe(mode === "luma" ? "fsr-4.1.1" : choice.build);
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  expect(!!screen.queryByText("up.input.activate")).toBe(mode !== "installed" && mode !== "luma");
});

it("keeps the DX12 instruction without repeating RDR2's game menu option", async () => {
  state.detail = { analysis: { target: "/game", inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, candidates: [] },
    history: [], install: null, recipe_info: { needs: [], recommended_input: "fsr2" } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }}
    overview={{ ...overview, preferred: "fsr-4.0.2c", device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  expect(screen.getByText("up.notice.rdr2Dx12")).toBeTruthy();
  expect(screen.getAllByText("up.input.activate")).toHaveLength(1);
});

it("keeps the automatic Proton reset after the game outgrows its tested build", async () => {
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  vi.mocked(assignedProton).mockReturnValue("proton_experimental");
  vi.mocked(readAppDetails).mockResolvedValueOnce({ launch: "", compatName: "proton_experimental", compatDisplay: "Proton Experimental", compatPriority: 250 });
  try {
    await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }} />); });
    expect(screen.getByText("up.proton.reset")).toBeTruthy();
    expect(screen.queryByText(/up.proton.tested/)).toBeNull();
  } finally {
    vi.mocked(assignedProton).mockReset();
  }
});

it("shows the tested Proton on RDR2 but respects a manual selection", async () => {
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    tested_proton: { label: "Proton Experimental", tool: "proton_experimental", available: true } };
  vi.mocked(readAppDetails).mockResolvedValue({ launch: "", compatName: "GE-Proton", compatDisplay: "GE-Proton", compatPriority: 250 });
  try {
    await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }} />); });
    expect(screen.getByText(/up.proton.tested/)).toBeTruthy();
    expect(screen.queryByText("up.proton.apply")).toBeNull();
  } finally {
    vi.mocked(readAppDetails).mockResolvedValue({ launch: "", compatName: "", compatDisplay: "" });
  }
});

it("guides RDR2 to DirectX 12 when the recipe declares it but the game configuration is unverified", async () => {
  state.detail = { analysis: { target: "/game", inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, candidates: [] },
    history: [], install: null, recipe_info: { needs: [], game_config: true, game_config_matches: false } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }}
    overview={{ ...overview, device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").dataset.testedMode).toBeUndefined();
  expect(screen.getByText("up.notice.rdr2Dx12")).toBeTruthy();
  expect(screen.getAllByText("up.input.activate")).toHaveLength(1);
});

it("preserves an edited selection when pending verification refreshes the installation", async () => {
  const game = { ...props.game, liveAppid: 1174180 };
  state.running = game;
  const install = { build: "fsr-4.1.1", status: "pending", options: { quality: "native" } };
  const detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install };
  state.detail = detail;
  await act(async () => { render(<GameView {...props} game={game} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose 402")); });
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
  state.detail = { ...detail, install: { ...install, status: "active" } };
  const verify = state.verifyPending!;
  await act(async () => { await verify(); });
  expect(verifyUpscaler).toHaveBeenCalledWith("1174180");
  expect(screen.getByTestId("selected-build").textContent).toBe("fsr-4.0.2c");
});

it("keeps RDR2's preferred Lite selected without borrowing the fallback package's star", async () => {
  const lite = { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
  state.detail = { analysis: { target: "/game", inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, candidates: [] },
    history: [], install: null, recipe_info: { needs: [], game_config: true }, preferred: lite.id };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }}
    overview={{ ...overview, builds: [...overview.builds, lite], device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe(lite.id);
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  expect(screen.getAllByText("up.input.activate")).toHaveLength(1);
});

it.each([
  { appid: 1151640, device: "steam_deck_lcd", gpu: "rdna2", tested: true },
  { appid: 1151640, device: "steam_deck_oled", gpu: "rdna2", tested: false },
  { appid: 1151640, device: "legion_go_s", gpu: "rdna3", tested: true },
  { appid: 2420110, device: "rog_ally", gpu: "rdna3", tested: true },
])("marks Horizon Lite only on tested hardware ($appid, $device)", async ({ appid, device, gpu, tested }) => {
  const lite = { ...build, id: "fsr-4.1.2-beta", version: "4.1.2", models: ["lite", "full"] };
  const zeroDawn = appid === 1151640;
  state.detail = {
    analysis: { target: "/game", inputs: zeroDawn ? { dlss: ["nvngx_dlss.dll"] } : { fsr31: ["amd_fidelityfx_dx12.dll"] }, candidates: [] },
    history: [], install: null, preferred: gpu === "rdna3" ? "fsr-4.1.1" : lite.id, recipe_info: { needs: [] },
    solutions: { [lite.id]: {
      recommended_input: zeroDawn ? "dlss" : "fsr31", input_reconciled: zeroDawn,
      dependencies: zeroDawn ? ["hzd-dlss-unlocker"] : [], quality: { owner: "panel" },
    } },
  };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: appid }}
    overview={{ ...overview, builds: [...overview.builds, lite], device, gpu }} />); });
  const selected = screen.getByTestId("selected-build");
  expect(selected.textContent).toBe(lite.id);
  expect(selected.dataset.testedBuild).toBe(tested ? lite.id : undefined);
  expect(selected.dataset.testedModel).toBe(tested ? "lite" : undefined);
});

it.each([
  { engine: "optiscaler", showDx12: true, inputs: {}, configFailed: true },
  { engine: "dll", showDx12: false, inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, configFailed: false },
  { engine: "mako", showDx12: false, inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, configFailed: false },
] as const)("omits RDR2's FSR selector guidance for $engine when its path does not apply", async ({ engine, showDx12, inputs, configFailed }) => {
  const selected = { ...build, id: "rdr2-build", version: "4.1.1", engine: engine === "dll" ? "dll" as const : "optiscaler" as const };
  state.detail = { analysis: { target: "/game", inputs, candidates: [] }, history: [],
    recipe_info: { needs: [], recommended_input: "fsr2", game_config: configFailed },
    install: configFailed ? { build: selected.id, status: "not_run", options: { quality: "native" },
      game_config: [{ tag: "API", state: "failed" }] } : null };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1174180 }}
    overview={{ ...overview, preferred: selected.id, builds: [selected] }} />); });
  if (engine === "mako") await act(async () => { fireEvent.click(screen.getByText("choose Mako")); });
  expect(!!screen.queryByText("up.notice.rdr2Dx12")).toBe(showDx12);
  expect(screen.queryByText("up.input.activate")).toBeNull();
  expect(screen.queryByText("up.input.recommended")).toBeNull();
});

it.each(["held draft", "manual selection"])("preserves a %s when an active installation is refreshed", async (mode) => {
  let finishWiki!: () => void;
  vi.mocked(refreshUpscalerWiki).mockImplementationOnce(() => new Promise(resolve => {
    finishWiki = () => resolve({ updated: true, fresh: true });
  }));
  const installedChoice = { build: "fsr-4.1.1", quality: "native", sharpness: null };
  const draft = { choice: { build: "fsr-4.0.2c", quality: "balanced" as const, sharpness: null }, advanced: false };
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: installedChoice.build, status: "active", options: installedChoice } };
  const currentGame = { ...game, liveAppid: mode === "held draft" ? 803 : 804 };
  const page = render(<GameView {...props} game={currentGame} draft={mode === "held draft" ? draft : null} />);
  await act(async () => {});
  if (mode === "manual selection") fireEvent.click(screen.getByText("choose 402"));
  expect(screen.getByTestId("selected-build").textContent).toBe(draft.choice.build);

  await act(async () => { finishWiki(); });
  expect(screen.getByTestId("selected-build").textContent).toBe(draft.choice.build);
  await act(async () => { page.rerender(<GameView {...props} game={currentGame}
    overview={{ ...overview, builds: [...overview.builds] }} />); });
  expect(screen.getByTestId("selected-build").textContent).toBe(draft.choice.build);
  fireEvent.click(screen.getByText("up.discard"));
  expect(screen.getByTestId("selected-build").textContent).toBe(installedChoice.build);
});

it("guides RDR2 shortcuts to DirectX 12 without marking the launcher route as tested", async () => {
  state.detail = { shortcut: true, identity: { steam_appid: 1174180 },
    analysis: { target: "/game", apis: ["vulkan"], inputs: { fsr2: ["ffx_fsr2_api_dx12_x64.dll"] }, candidates: [] },
    history: [], install: null, recipe_info: { needs: [], game_config: true } };
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 9803 }}
    overview={{ ...overview, device: "steam_machine", gpu: "rdna3" }} />); });
  expect(screen.getByTestId("selected-build").dataset.testedBuild).toBeUndefined();
  expect(screen.getByText("up.notice.rdr2Dx12")).toBeTruthy();
  expect(screen.getAllByText("up.input.activate")).toHaveLength(1);
  expect((screen.getByRole("button", { name: "up.activate" }) as HTMLButtonElement).disabled).toBe(false);
});

it("keeps the selected spatial scaler when frame generation changes", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("choose Mako")); });
  expect(screen.getByTestId("selected-build").dataset.spatial).toBe("true");
  await act(async () => { state.frameProps.onOptiscaler("off", null); });
  expect(screen.getByTestId("selected-build").dataset.spatial).toBe("true");
});

it.each([
  ["prefix_tool_unavailable", "up.recipe.windowsComponentsTool"],
  [undefined, "up.recipe.windowsComponents"],
])("names the missing Visual C++ runtime for the install error %s", async (error, key) => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "not_run", options: { quality: "native", sharpness: null, fg: "off", fg_route: null } },
    recipe_info: { needs: ["luma"], automatic: ["Luma"], windows_components: "missing", windows_components_error: error } };
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText(key)).toBeTruthy();
});


it.each([
  [1790600, "DBSZ Upscaler 1.4.0"],
  [12210, "DLSS-IV 1.3.0 + FusionFix 5.1.2"],
] as const)("offers removal of standalone %i without claiming OptiScaler is running or offering to replace it", async (liveAppid, name) => {
  const { setEclipseMod } = await import("../api");
  state.advancedRows = true;
  state.t = (key, params) => params?.name ? `${key}: ${params.name}` : key;
  const detail = { analysis: { target: "/game", inputs: {}, foreign: true, candidates: [] }, history: [], install: null,
    eclipse: { state: "active", older: false, url: "https://www.nexusmods.com/dragonballsparkingzero/mods/1551" } };
  state.detail = detail;
  const { getUpscalerLaunchReceipt } = await import("../api");
  vi.mocked(getUpscalerLaunchReceipt).mockImplementation(async (_, owner) => owner === "eclipse"
    ? { version: 1, env: [], wrappers: { before: [], applied: [], added: [] }, recipe: { args: [], overrides: [], command: false } } : null);
  vi.mocked(setEclipseMod).mockResolvedValueOnce({ ...detail, eclipse: { ...detail.eclipse, state: "off" } } as unknown as GameDetail);
  render(<GameView {...props} game={{ ...game, liveAppid }} />);
  const remove = await screen.findByText(`up.deactivate: ${name}`);
  expect(screen.queryByText(/up.state.working/)).toBeNull();
  fireEvent.click(remove);
  expect(await screen.findByText(`up.activate: ${name}`)).toBeTruthy();
  expect(setEclipseMod).toHaveBeenLastCalledWith(String(liveAppid), null);
  vi.mocked(getUpscalerLaunchReceipt).mockResolvedValue(null);
});

it("clears a pending launch receipt when an update hides the mod card", async () => {
  const { getUpscalerLaunchReceipt, setUpscalerLaunchReceipt } = await import("../api");
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null, eclipse: null };
  vi.mocked(getUpscalerLaunchReceipt).mockResolvedValueOnce({
    version: 1, pending: true, env: [], wrappers: { before: [], applied: [], added: [] },
    recipe: { args: ["-dx12"], overrides: ["dxgi=n,b"], command: false },
  });
  await act(async () => { render(<GameView {...props} game={{ ...game, liveAppid: 1790600 }} />); });
  expect(setUpscalerLaunchReceipt).toHaveBeenCalledWith("1790600", "eclipse", {
    version: 1, env: [], wrappers: { before: [], applied: [], added: [] },
  });
});

it("starts the selected upscaler once EnhancedGraphics is installed from the direct download", async () => {
  const { setEclipseMod } = await import("../api");
  state.advancedRows = true;
  state.job = null;
  state.t = (key, params) => params?.name ? `${key}: ${params.name}` : key;
  const detail = { appid: "2186680", analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    eclipse: { state: "off", older: false, direct: true, url: "https://github.com/BradyBrenot/RogueTrader_DLSS" } };
  state.detail = detail;
  vi.mocked(setEclipseMod).mockImplementationOnce(async () => {
    state.detail = { ...detail, eclipse: { ...detail.eclipse, state: "active" } };
    return state.detail as GameDetail;
  });
  render(<GameView {...props} game={{ ...game, liveAppid: 2186680 }} />);
  const enable = await screen.findByText("up.activate: EnhancedGraphics 2.2");
  await act(async () => fireEvent.click(enable));
  expect(setEclipseMod).toHaveBeenCalledWith("2186680", "download");
  expect(installUpscaler).toHaveBeenCalledWith("2186680", expect.objectContaining({ quality: null }));
  state.job = { ...(state.job as object), state: "done" };
});

it("shows Eclipse enabled when Steam reopens the game before the archive finishes installing", async () => {
  const { setEclipseMod } = await import("../api");
  state.advancedRows = true;
  const detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null,
    eclipse: { state: "off", older: false, url: "https://www.nexusmods.com/silenthill2/mods/372?tab=files&file_id=1270" } };
  state.detail = detail;
  const path = "/home/deck/Downloads/ECLIPSE.rar";
  vi.mocked(openFilePicker).mockResolvedValueOnce({ path, realpath: path });
  let finish!: () => void;
  vi.mocked(setEclipseMod).mockImplementationOnce(async () => {
    await new Promise<void>((resolve) => { finish = resolve; });
    state.detail = { ...detail, eclipse: { ...detail.eclipse, state: "active" } };
    return state.detail as unknown as GameDetail;
  });
  const page = render(<GameView {...props} game={game} />);
  fireEvent.click(await screen.findByText("up.eclipse.enable"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  page.unmount();
  render(<GameView {...props} game={game} />);
  await act(async () => { finish(); });
  expect(await screen.findByText("up.eclipse.disable")).toBeTruthy();
});

it.each([["mod_rar_unsupported", false], ["exe_outside", true]])("reports a failed pick (%s) unless it is the refusal Eclipse already shows", async (code, shown) => {
  state.t = (key) => key === "up.error.generic" ? key : `${key}!`;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null };
  recordWatchFailure("777", "eclipse", "mod_rar_unsupported");
  const pick = Promise.reject(new Error(code));
  pick.catch(() => undefined);
  pendingGamePicks.set("777", pick);
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.queryByText(`up.error.${code}!`) !== null).toBe(shown);
  pendingGamePicks.delete("777");
  forgetWatchFailure("777", "eclipse");
});

it("offers the executable picker after Steam lookup fails and preserves the page on cancel", async () => {
  const reported = { ...game, liveAppid: 2124490, name: "SILENT HILL 2" };
  state.detail = new Error("not_installed");
  vi.mocked(openFilePicker).mockRejectedValueOnce(new Error("cancelled"));

  const page = render(<GameView {...props} game={reported} />);
  await screen.findByText("up.error.missingFolder");
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "up.exe.choose" })); });

  expect(openFilePicker).toHaveBeenCalledOnce();
  expect(setUpscalersExe).not.toHaveBeenCalled();
  expect(screen.getByText("up.error.missingFolder")).toBeTruthy();
  page.unmount();
  render(<GameView {...props} game={reported} />);
  expect(await screen.findByRole("button", { name: "up.exe.choose" })).toBeTruthy();
});

it("returns to the recovered game when the picker remounts the panel during the save", async () => {
  const reported = { ...game, liveAppid: 2124490, name: "SILENT HILL 2" };
  const path = "/home/deck/Steam/steamapps/common/SILENT HILL 2/shproto.exe";
  state.detail = new Error("not_installed");
  vi.mocked(openFilePicker).mockResolvedValueOnce({ path, realpath: path });
  let finish!: () => void;
  vi.mocked(setUpscalersExe).mockImplementationOnce(async () => {
    await new Promise<void>((resolve) => { finish = resolve; });
    const detail = { appid: "2124490", analysis: { target: path.replace(/\/[^/]+$/, ""), exe: "shproto.exe", manual: true, inputs: {}, candidates: [] },
      history: [], install: null } as unknown as GameDetail;
    state.detail = detail;
    return detail;
  });

  const page = render(<GameView {...props} game={reported} />);
  const button = await screen.findByRole("button", { name: "up.exe.choose" });
  await act(async () => { fireEvent.click(button); });
  expect(setUpscalersExe).toHaveBeenCalledWith("2124490", path);

  page.unmount();
  render(<GameView {...props} game={reported} />);
  await act(async () => { finish(); });

  expect(await screen.findByTestId("selected-build")).toBeTruthy();
  expect(screen.queryByText("up.error.missingFolder")).toBeNull();
});


it("does not offer Steam executable recovery for a non-Steam shortcut", async () => {
  state.detail = new Error("not_installed");
  render(<GameView {...props} game={{ ...game, liveAppid: 2147483650, isNonSteam: true }} />);
  await screen.findByText("up.error.missingFolder");
  expect(screen.queryByRole("button", { name: "up.exe.choose" })).toBeNull();
});

it("keeps Witcher 3 with OptiScaler and Mako FG free of a combined configuration warning", async () => {
  vi.useFakeTimers();
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "active", options: { quality: "native", fg: "off", fg_route: null } } };
  const witcher = { ...game, liveAppid: 292030, name: "The Witcher 3: Wild Hunt" };
  const launch = "MAKO_PROFILE=pdc-292030 /home/deck/.local/share/panel-de-control/mako/bin/mako-launch %command%";
  const details = vi.mocked(readAppDetails);
  details.mockResolvedValue({ launch, compatName: "", compatDisplay: "" });

  try {
    await act(async () => { render(<GameView {...props} game={witcher} />); });
    expect(screen.getByText("up.state.working")).toBeTruthy();
    expect(recordUiEvent).toHaveBeenCalledWith("upscalers", "launch_mix", { appid: "292030", tools: expect.stringContaining("Mako") });
    expect(screen.queryByText("up.launch.mixed")).toBeNull();

    const reads = details.mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(7500); });
    expect(details).toHaveBeenCalledTimes(reads);
  } finally {
    details.mockResolvedValue({ launch: "", compatName: "", compatDisplay: "" });
  }
});

it("refreshes the launch mix after Lossless is enabled or disabled with the game page open", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [],
    install: { build: "fsr-4.1.1", status: "active", options: { quality: "native", fg: "off", fg_route: null } } };
  const details = vi.mocked(readAppDetails);
  const mako = "MAKO_PROFILE=pdc-777 /home/deck/.local/share/panel-de-control/mako/bin/mako-launch %command%";
  const setLaunch = (launch: string) => details.mockResolvedValue({ launch, compatName: "", compatDisplay: "" });
  setLaunch(mako);

  try {
    await act(async () => { render(<GameView {...props} />); });
    const withMako = { appid: "777", tools: expect.stringMatching(/Mako$/) };
    expect(recordUiEvent).toHaveBeenCalledWith("upscalers", "launch_mix", withMako);

    setLaunch(`LSFGVK_PROFILE=pdc-777 ${mako}`);
    await act(async () => { window.dispatchEvent(new Event("pdc-lsfg-changed")); });
    expect(recordUiEvent).toHaveBeenLastCalledWith("upscalers", "launch_mix", { appid: "777", tools: expect.stringMatching(/Mako, Lossless Scaling$/) });

    setLaunch(mako);
    await act(async () => { window.dispatchEvent(new Event("pdc-lsfg-changed")); });
    expect(recordUiEvent).toHaveBeenLastCalledWith("upscalers", "launch_mix", withMako);
    expect(screen.queryByText("up.launch.mixed")).toBeNull();
  } finally {
    setLaunch("");
  }
});

it("asks about GE ownership before replacing another installation and leaves it in place on cancel", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { dlss: true }, candidates: [], foreign: true }, history: [], install: null };
  await act(async () => { render(<GameView {...props} />); });
  vi.mocked(readAppDetails).mockResolvedValueOnce({ launch: "PROTON_FSR4_UPGRADE=1 %command%", compatName: "", compatDisplay: "" });
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  const calls = vi.mocked(showModal).mock.calls;
  const modal = calls[calls.length - 1]?.[0] as React.ReactElement<{ onCancel: () => void }>;
  expect(modal).toBeTruthy();
  await act(async () => modal.props.onCancel());
  expect(installUpscaler).not.toHaveBeenCalled();
});

it("replaces another tool's OptiScaler with the same button as any other game", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { dlss: true }, candidates: [], foreign: true }, history: [], install: null };
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  expect(installUpscaler).toHaveBeenCalledWith("777", expect.anything());
});

it("waits for the game to finish closing instead of refusing", async () => {
  state.job = null;
  state.detail = { analysis: { target: "/game", inputs: { dlss: true }, candidates: [] }, history: [], install: null };
  vi.mocked(installUpscaler).mockRejectedValueOnce(new Error("running"));
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  expect(pendingInstall("777")).toBeTruthy();
  expect(screen.queryByText(/up\.error\./)).toBeNull();
  cancelPendingInstall("777");
});

it("drops the last job's error when a card starts its own job", async () => {
  vi.useFakeTimers();
  state.detail = { analysis: { target: "/game", inputs: {}, candidates: [] }, history: [], install: null } as unknown as GameDetail;
  const pack = (id: string, over: object) => ({ id, appid: "777", kind: "mhgu_hd", state: "running", phase: "extract", done: 0, total: 0, error: null, ...over }) as unknown as UpscalerJob;
  state.job = pack("hd-1", {});
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { trackJob(state.job as UpscalerJob, { appid: "777", liveAppid: 777, isNonSteam: true }); });
  state.job = pack("hd-1", { state: "error", error: "mhgu_hd_space" });
  await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
  expect(screen.getByText(/up\.error\./)).toBeTruthy();

  state.job = pack("hd-2", {});
  await act(async () => { trackJob(state.job as UpscalerJob, { appid: "777", liveAppid: 777, isNonSteam: true }); });
  await act(async () => { await vi.advanceTimersByTimeAsync(1500); });

  expect(screen.queryByText(/up\.error\./)).toBeNull();
});

const linuxGame = { native: true, analysis: { target: null, inputs: {}, candidates: [] }, history: [], install: null,
  recipe_info: { needs: [], inputs: ["DLSS"], broken: false } } as unknown as GameDetail;

it("offers to move a Linux game to Windows and shows the wait until Steam has it", async () => {
  state.detail = linuxGame;
  vi.mocked(readAppDetails).mockResolvedValue({ compatName: "steamlinuxruntime", compatDisplay: "", launch: "", platforms: ["windows", "linux"], downloadBytes: 26e9 });
  vi.mocked(showModal).mockClear();
  await act(async () => { render(<GameView {...props} />); });
  expect(screen.getByText("up.windows.offer")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  const dialog = vi.mocked(showModal).mock.calls[0][0] as any;
  await act(async () => { await dialog.props.onOK(); });
  expect(setWindowsVersion).toHaveBeenCalledWith(777, true);
  expect(screen.getByText("up.windows.waiting")).toBeTruthy();
  vi.mocked(movedToWindows).mockReturnValueOnce(true);
  await act(async () => { fireEvent.click(screen.getByText("up.bulk.cancel")); });
  expect(setWindowsVersion).toHaveBeenLastCalledWith(777, false);
  expect(screen.queryByText("up.windows.waiting")).toBeNull();
});

it("explains the manual way only when Steam refuses, and offers nothing without a Windows build", async () => {
  state.detail = linuxGame;
  vi.mocked(readAppDetails).mockResolvedValue({ compatName: "steamlinuxruntime", compatDisplay: "", launch: "", platforms: ["linux"] });
  const page = render(<GameView {...props} />);
  await act(async () => {});
  expect(screen.queryByText("up.activate")).toBeNull();
  page.unmount();
  state.detail = { ...linuxGame, recipe_info: null } as unknown as GameDetail;
  vi.mocked(readAppDetails).mockResolvedValue({ compatName: "steamlinuxruntime", compatDisplay: "", launch: "", platforms: ["windows", "linux"] });
  const unknown = render(<GameView {...props} />);
  await act(async () => {});
  expect(screen.queryByText("up.activate")).toBeNull();
  unknown.unmount();
  state.detail = linuxGame;
  vi.mocked(readAppDetails).mockResolvedValue({ compatName: "steamlinuxruntime", compatDisplay: "", launch: "", platforms: ["windows", "linux"] });
  vi.mocked(setWindowsVersion).mockResolvedValueOnce(false);
  vi.mocked(showModal).mockClear();
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  await act(async () => { await (vi.mocked(showModal).mock.calls[0][0] as any).props.onOK(); });
  expect(screen.getByText("up.windows.manual")).toBeTruthy();
});

it("goes back to the Linux page while Steam is still swapping the files", async () => {
  vi.useFakeTimers();
  state.advancedRows = true;
  state.detail = { ...linuxGame, native: false, analysis: { target: "/game", inputs: {}, candidates: [] } } as unknown as GameDetail;
  vi.mocked(readAppDetails).mockResolvedValue({ compatName: "proton_11", compatDisplay: "", launch: "", platforms: ["windows", "linux"] });
  vi.mocked(movedToWindows).mockReturnValue(true);
  await act(async () => { render(<GameView {...props} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.windows.back")); });
  expect(setWindowsVersion).toHaveBeenLastCalledWith(777, false);
  expect(screen.getByText("up.native.title")).toBeTruthy();
  state.detail = linuxGame;
  await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
  expect(screen.getByText("up.windows.offer")).toBeTruthy();
  vi.mocked(movedToWindows).mockReturnValue(false);
});
