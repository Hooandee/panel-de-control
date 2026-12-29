import type { SteamOverlayDiagnostics } from "../mangohud/steamOverlay";
import { steamPerformanceDiagnostics } from "../steam/performanceDiagnostics";
import { steamClientLayoutReport } from "./steamClientLayout";

export const REPORT_CATEGORIES = [
  "tdp",
  "auto_tdp",
  "cpu_gpu",
  "hud",
  "fans",
  "display",
  "controllers",
  "battery",
  "system",
  "audio",
  "launch",
  "upscalers",
  "themes",
  "ui",
  "ambient",
  "accessories",
  "other",
] as const;

export const REPORT_UI_SURFACE = "steam_qam";

export type ReportCategory = (typeof REPORT_CATEGORIES)[number];
export type ReportKind = "bug" | "feature";

export function toggleCategory(
  selected: ReportCategory[],
  id: ReportCategory,
): ReportCategory[] {
  return selected.includes(id)
    ? selected.filter((x) => x !== id)
    : [...selected, id];
}

export function canSubmit(_selected: ReportCategory[], text: string): boolean {
  return text.trim().length > 0;
}

interface DisplayApi {
  RegisterForBrightnessChanges?: unknown;
  SetBrightness?: unknown;
}

export function displayReportContext(
  selected: ReportCategory[],
  display: unknown,
  adaptive?: { available?: boolean; enabled?: boolean },
): Record<string, unknown> {
  if (!selected.includes("display") && !selected.includes("system")) return {};
  const api = (display ?? {}) as DisplayApi;
  return {
    display: {
      brightness: {
        subscribe_available:
          typeof api.RegisterForBrightnessChanges === "function",
        set_available: typeof api.SetBrightness === "function",
        ...(typeof adaptive?.available === "boolean" ? { adaptive_available: adaptive.available } : {}),
        ...(adaptive?.available && typeof adaptive.enabled === "boolean" ? { adaptive: adaptive.enabled } : {}),
      },
    },
  };
}

export function buildReportContext(
  selected: ReportCategory[],
  display: unknown,
  launch: Record<string, unknown>,
  qam: object,
  kind: ReportKind = "bug",
  steamOverlay?: SteamOverlayDiagnostics,
  themeDisplay?: Record<string, unknown>,
  themeSurface?: Record<string, unknown>,
  adaptive?: { available?: boolean; enabled?: boolean },
): Record<string, unknown> {
  const steamPerformance = steamPerformanceDiagnostics();
  return {
    ...(themeDisplay ? { theme_display: themeDisplay } : {}),
    ...(themeSurface ? { theme_surface: themeSurface } : {}),
    ...launch,
    ...displayReportContext(selected, display, adaptive),
    ...(selected.includes("hud") && steamOverlay
      ? { hud: { steam_overlay: steamOverlay } }
      : {}),
    qam,
    ...(steamPerformance ? { steam_performance: steamPerformance } : {}),
    steam_client_layout: steamClientLayoutReport(),
    report_ui: { surface: REPORT_UI_SURFACE },
    report_kind: kind,
  };
}
