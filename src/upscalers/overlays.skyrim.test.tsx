// @vitest-environment happy-dom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({ findSP: () => window }));
vi.mock("@decky/api", () => ({ routerHook: {}, callable: () => vi.fn().mockResolvedValue(null) }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, args?: { profile?: string }) => ({
  "up.overlay.profile": `Perfil ${args?.profile}`,
  "up.fg.pick.skyrim": "FSR FG (Community Shaders)",
  "up.overlay.generating": "Generando frames",
  "up.overlay.configured": "Configurado",
}[key] ?? key) }) }));
vi.mock("../platform/overGameComposition", () => ({ OverGameComposition: () => null }));
vi.mock("../platform/qamSurface", () => ({ subscribeQamSurface: () => () => {} }));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => ({ liveAppid: 489830 }) }));
vi.mock("./gameInFront", () => ({ useGameInFront: () => true }));
vi.mock("./useOverlayLive", () => ({ useOverlayLive: vi.fn() }));

import { useOverlayLive } from "./useOverlayLive";
import { InGameBadge, publishOverview, writeInGameMode } from "./overlays";

beforeEach(() => {
  publishOverview({ builds: [{ id: "fsr-4.1.2-beta", family: "fsr", version: "4.1.2", models: ["lite", "full"], engine: "optiscaler" }],
    installs: { "489830": { build: "fsr-4.1.2-beta", status: "active", options: { model: "lite", fg: "on", fg_route: "skyrim" } } } } as never);
  writeInGameMode("always");
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

it.each([true, null])("shows the preset beside the separate Community Shaders FG pill when FG telemetry is %s", (fg) => {
  const running = { live: { result: "active", fg, provider_name: "FSR" as const, provider_source: "optiscaler_log" as const,
    provider_confidence: "family_only" as const }, lossless: null, makoName: null, makoSpatial: null,
  makoMultiplier: null, makoResolutionWarning: false };
  vi.mocked(useOverlayLive).mockReturnValue(running);
  const { rerender } = render(<InGameBadge />);
  const scalerPill = screen.getByText("FSR").parentElement;
  const fgPill = screen.getByText("FSR FG (Community Shaders)").parentElement;
  expect(scalerPill?.textContent).toBe("FSRPerfil 4.1.2 Lite");
  expect(fgPill?.textContent).toBe(`FSR FG (Community Shaders)${fg ? "Generando frames" : "Configurado"}`);
  expect(scalerPill?.parentElement).toBe(fgPill?.parentElement);

  vi.mocked(useOverlayLive).mockReturnValue({ ...running, live: { result: "active", fg } });
  rerender(<InGameBadge />);
  expect(screen.getByText("OptiScaler")).toBeTruthy();
  expect(screen.queryByText("Perfil 4.1.2 Lite")).toBeNull();
});
