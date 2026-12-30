// @vitest-environment happy-dom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ findSP: () => window }));
vi.mock("@decky/api", () => ({ routerHook: {}, callable: () => vi.fn().mockResolvedValue(null) }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, args?: { provider?: string; profile?: string }) =>
  key === "up.overlay.active" ? `${args?.provider} active` : key === "up.overlay.profile" ? `Profile ${args?.profile}` : key }) }));
vi.mock("../platform/overGameComposition", () => ({ OverGameComposition: () => null }));
vi.mock("../platform/qamSurface", () => ({ subscribeQamSurface: () => () => {} }));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => ({ liveAppid: 1462040 }) }));
vi.mock("./gameInFront", () => ({ useGameInFront: () => true }));
vi.mock("./useOverlayLive", () => ({ useOverlayLive: vi.fn() }));
import { useOverlayLive } from "./useOverlayLive";
import { InGameBadge, publishOverview, writeInGameMode } from "./overlays";

beforeEach(() => {
  publishOverview({ builds: [], installs: {} } as never);
  writeInGameMode("always");
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5", makoSpatial: null, makoMultiplier: null, makoResolutionWarning: true });
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });
it("renders the warning without an OptiScaler badge and removes it when resolved", () => {
  const { rerender } = render(<InGameBadge />);
  const warning = screen.getByText("up.overlay.makoResolution");
  expect(warning.parentElement?.style.opacity).toBe("0.92");
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5", makoSpatial: null, makoMultiplier: null, makoResolutionWarning: false });
  rerender(<InGameBadge />);
  expect(screen.queryByText("up.overlay.makoResolution")).toBeNull();
});
it("respects the disabled in-game pill setting", () => {
  writeInGameMode("off");
  render(<InGameBadge />);
  expect(screen.getByText("up.overlay.makoResolution").parentElement?.style.opacity).toBe("0");
});

it("shows DLSS-IV's actual provider and Mako together without an OptiScaler install", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", provider_source: "dlss_iv_log", provider_name: "FSR",
    provider_version: "4.1.2", provider_confidence: "log_provider", resolution: { render: [2227, 1253], output: [3840, 2160] } },
    lossless: null, makoName: "Mako 5.5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: 2 });
  render(<InGameBadge />);
  expect(screen.getByText("FSR 4.1.2").parentElement?.textContent).toContain("1253p → 2160p");
  expect(screen.getByText("Mako 5.5 ×2")).toBeTruthy();
});

it("shows Sparking's FSR and live frame generation without OptiScaler", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", provider_source: "dbsz_log", provider_name: "FSR",
    provider_version: "4.1.2", provider_confidence: "log_provider", fg: true, resolution: { render: [2880, 1620], output: [3840, 2160] } },
    lossless: null, makoName: null, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("FSR 4.1.2").parentElement?.textContent).toContain("1620p → 2160p");
  expect(screen.getByText("FSR FG").parentElement?.textContent).toContain("up.overlay.generating");
});

it("names Mako without a multiplier when it follows a target FPS", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5.9", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: "adaptive" });
  render(<InGameBadge />);
  expect(screen.getByText("Mako 5.9").parentElement?.textContent).toContain("up.overlay.generating");
});

it("shows confirmed Mako generation without an OptiScaler install", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: 2 });
  const { rerender } = render(<InGameBadge />);
  expect(screen.getByText("Mako 5 ×2").parentElement?.textContent).toContain("up.overlay.generating");
  expect(screen.getByText("Mako 5 ×2").parentElement?.parentElement?.style.opacity).toBe("0.92");
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  rerender(<InGameBadge />);
  expect(screen.queryByText("Mako 5 ×2")).toBeNull();
});
it.each([true, false])("shows the observed family when the log only proves a family (build listed: %s)", (listed) => {
  publishOverview({ builds: listed ? [{ id: "fsr-4.1.2-beta", family: "fsr", version: "4.1.2", models: ["lite", "full"], engine: "optiscaler" }] : [],
    installs: { "1462040": { build: "fsr-4.1.2-beta", status: "active", options: { model: "lite" } } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", resolution: { render: [960, 540], output: [1920, 1080] }, provider_name: "FSR", provider_version: null, provider_source: "optiscaler_log", provider_confidence: "family_only" }, lossless: null, makoName: "Mako 5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("FSR").parentElement?.textContent).toContain("540p → 1080p");
  expect(screen.queryByText("FSR active")).toBeNull();
  expect(!!screen.queryByText("Profile 4.1.2 Lite")).toBe(listed);
  expect(screen.queryByText("FSR 4.1.2 Lite")).toBeNull();
  expect(screen.queryByText("FSR 4.1.1")).toBeNull();
  expect(screen.queryByText("up.overlay.configured")).toBeNull();
});

it("shows the confirmed provider version and model when they differ from the package", () => {
  publishOverview({ builds: [{ id: "fsr-4.1.1", family: "fsr", version: "4.1.1", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-4.1.1", status: "active", options: {} } } } as never);
  const state = { makoName: "Mako 5", live: { result: "active", provider_name: "FSR" as const, provider_version: "4.1.2", provider_model: "INT8", provider_source: "optiscaler_log" as const, provider_confidence: "log_provider" as const }, lossless: null, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null };
  vi.mocked(useOverlayLive).mockReturnValue(state);
  const { rerender } = render(<InGameBadge />);
  expect(screen.getByText("FSR 4.1.2 INT8")).toBeTruthy();
  expect(screen.queryByText("Profile 4.1.1")).toBeNull();
  expect(screen.queryByText("up.overlay.configured")).toBeNull();
  vi.mocked(useOverlayLive).mockReturnValue({ ...state, live: { ...state.live, provider_source: "unavailable" } });
  rerender(<InGameBadge />);
  expect(screen.getByText("OptiScaler")).toBeTruthy();
  expect(screen.queryByText("up.overlay.configured")).toBeNull();
  vi.mocked(useOverlayLive).mockReturnValue({ ...state, live: { ...state.live,
    fallback: { requested: "FSR 4", observed: "FSR 3.1", reason: "backend_changed" } } });
  rerender(<InGameBadge />);
  expect(screen.getByText("up.fallback.line")).toBeTruthy();
  expect(screen.queryByText("FSR 4.1.2 INT8")).toBeNull();
});
it("names an initialized FSR 3 provider instead of the configured FSR 4 profile", () => {
  publishOverview({ builds: [{ id: "fsr-4.1.1", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-4.1.1", status: "active", options: {} } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: {
    result: "active", provider_family: "fsr", provider_name: "FSR", provider_version: "3.1.4",
    provider_source: "optiscaler_log", provider_confidence: "log_provider",
    fallback: { requested: "FSR 4", observed: "FSR 3.1.4", reason: "fsr3_active" },
  }, lossless: null, makoName: null, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("up.fallback.fsr3Active")).toBeTruthy();
  expect(screen.queryByText("Profile 4.1.2")).toBeNull();
});

it("keeps the configured label recorded for an older installed archive", () => {
  publishOverview({ builds: [{ id: "fsr-4.1.1", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-4.1.1", configured_version: "4.1.1", status: "active", options: {} } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: {
    result: "active", provider_family: "fsr", provider_name: "FSR", provider_version: null,
    provider_source: "optiscaler_log", provider_confidence: "family_only",
  }, lossless: null, makoName: null, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("Profile 4.1.1")).toBeTruthy();
  expect(screen.queryByText("FSR 4.1.1")).toBeNull();
});

it("keeps Lossless configuration separate from confirmed Mako generation", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ makoName: "Mako 5", live: null, makoSpatial: null, lossless: { name: "Game", multiplier: 2, flow_scale: 0.75, performance: true }, makoResolutionWarning: false, makoMultiplier: 2 });
  render(<InGameBadge />);
  expect(screen.getByText("Lossless Scaling ×2 · up.lsfg.flowScale 75 %").parentElement?.textContent).toContain("up.overlay.configured");
  expect(screen.getByText("Mako 5 ×2").parentElement?.textContent).toContain("up.overlay.generating");
});
it("shows observed spatial dimensions without any installed badge or frame generation", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ makoName: "Mako 5", live: null, lossless: null, makoMultiplier: null,
    makoResolutionWarning: false, makoSpatial: { render: [1280, 720], output: [1920, 1080] } });
  const { rerender } = render(<InGameBadge />);
  expect(screen.getByText("1280×720 → 1920×1080").parentElement?.textContent).toBe("Mako 51280×720 → 1920×1080");
  expect(screen.getByText("Mako 5").parentElement?.parentElement?.style.opacity).toBe("0.92");
  expect(screen.queryByText("up.overlay.generating")).toBeNull();
  vi.mocked(useOverlayLive).mockReturnValue({ makoName: "Mako 5", live: null, lossless: null, makoMultiplier: null,
    makoResolutionWarning: false, makoSpatial: null });
  rerender(<InGameBadge />);
  expect(screen.queryByText("1280×720 → 1920×1080")).toBeNull();
});
it.each([
  ["xess", undefined, "XeSS"],
  ["dlss", "DLSS", "DLSS"],
])("names the provider the log observes when it is not the installed one (%s)", (family, name, shown) => {
  publishOverview({ builds: [{ id: "fsr-build", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-build", status: "active", options: {} } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", provider_family: family as "xess" | "dlss", provider_name: name as "DLSS" | undefined, provider_version: null, provider_source: "optiscaler_log" }, lossless: null, makoName: "Mako 5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText(shown)).toBeTruthy();
  expect(screen.queryByText("FSR 4.1.2")).toBeNull();
  expect(screen.queryByText("Profile 4.1.2")).toBeNull();
});
it("separates the selected profile when older logs only identify the provider family", () => {
  publishOverview({ builds: [{ id: "fsr-build", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-build", status: "active", options: {} } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", provider_family: "fsr", provider_name: "FSR", provider_version: null, provider_source: "optiscaler_log" }, lossless: null, makoName: "Mako 5", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("FSR")).toBeTruthy();
  expect(screen.getByText("Profile 4.1.2")).toBeTruthy();
});
it("does not present an unloaded scaler as working beside an active Lossless", () => {
  publishOverview({ builds: [{ id: "fsr-build", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-build", status: "active", options: {} } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ makoName: "Mako 5", live: null, lossless: { name: "Game", multiplier: 2, flow_scale: 0.75, performance: true }, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("Lossless Scaling ×2 · up.lsfg.flowScale 75 %")).toBeTruthy();
  expect(screen.queryByText("FSR 4.1.2")).toBeNull();
});
it("names Lossless Scaling 4 when the lsfg-vk profile runs LSFG 4.0", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ makoName: null, live: null, lossless: { name: "Game", multiplier: 3, flow_scale: 0.5, performance: false, model: "lsfg-4.0" }, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });
  render(<InGameBadge />);
  expect(screen.getByText("Lossless Scaling 4 ×3 · up.lsfg.flowScale 50 %")).toBeTruthy();
});


it.each(["prepared", "loaded"] as const)("shows HelixSR-FG as %s without claiming generic OptiScaler generation", (stage) => {
  publishOverview({ builds: [{ id: "fsr-4.1.2-beta", family: "fsr", version: "4.1.2", engine: "optiscaler" }],
    installs: { "1462040": { build: "fsr-4.1.2-beta", status: "active", options: { fg: "on", fg_route: "helixsr-fg" } } } } as never);
  vi.mocked(useOverlayLive).mockReturnValue({ live: { result: "active", fg: true, fg_provider_state: stage }, lossless: null,
    makoName: null, makoSpatial: null, makoResolutionWarning: false, makoMultiplier: null });

  render(<InGameBadge />);

  expect(screen.getByText("up.fg.pick.helixsr-fg").parentElement?.textContent)
    .toContain(stage === "loaded" ? "up.overlay.fgLoaded" : "up.overlay.fgPrepared");
  expect(screen.queryByText("up.overlay.generating")).toBeNull();
});

it("names Lossless Scaling 4 when Mako runs LSFG 4.0, and Mako after a fallback to MAKO FG", () => {
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5.9", makoFgName: "Lossless Scaling 4", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: 2 });
  const { rerender } = render(<InGameBadge />);
  expect(screen.getByText("Lossless Scaling 4 ×2")).toBeTruthy();
  expect(screen.queryByText("Mako 5.9 ×2")).toBeNull();
  vi.mocked(useOverlayLive).mockReturnValue({ live: null, lossless: null, makoName: "Mako 5.9", makoSpatial: null, makoResolutionWarning: false, makoMultiplier: 2 });
  rerender(<InGameBadge />);
  expect(screen.getByText("Mako 5.9 ×2")).toBeTruthy();
});
