import type { HudLayout, HudPiece, HudSettings, PieceStyle } from "./types";

export const GALLERY_IDS = ["cristal", "arcade", "minimo", "telemetria"] as const;
export type GalleryId = (typeof GALLERY_IDS)[number];

const style = (overrides: Partial<PieceStyle>): PieceStyle => ({
  font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true, ...overrides,
});

const metric = (id: string, metricId: HudPiece["metric"], shape: HudPiece["shape"], at: Pick<HudPiece, "x" | "y" | "anchor"> & { group?: string }, look: Partial<PieceStyle>): HudPiece => ({
  id, kind: "metric", metric: metricId, shape, ...at, style: style(look),
});

const PERFORMANCE = { stops: [{ at: 0, color: "#f87171" }, { at: 30, color: "#fbbf24" }, { at: 50, color: "#4ade80" }] };
const HEAT = { stops: [{ at: 0, color: "#7dd3fc" }, { at: 75, color: "#fbbf24" }, { at: 88, color: "#f87171" }] };

const glass: Partial<PieceStyle> = { font: "space", bg: "#ffffff26", border: "#ffffff47", radius: 14, shadow: "soft" };
const cristalAt = { x: 0.025, y: 0.035, anchor: "tl" as const, group: "main" };

const arcadeAt = { x: 0.5, y: 0.014, anchor: "tc" as const, group: "bar" };
const arcade = (color: string): Partial<PieceStyle> => ({ font: "pixel", size: 1.6, color, shadow: "glow" });

const minimoAt = { x: 0.975, y: 0.035, anchor: "tr" as const, group: "corner" };

export const GALLERY: Record<GalleryId, HudLayout> = {
  cristal: {
    id: "gallery:cristal", name: "Cristal", mode: "stack",
    pieces: [
      metric("fps", "fps", "pill", cristalAt, { ...glass, size: 4.2, label: false }),
      metric("frametime", "frametime", "graph", cristalAt, { ...glass, size: 2.4 }),
      metric("temp", "cpu_temp", "ring", cristalAt, { ...glass, size: 2, color: "#7dd3fc" }),
      metric("tdp", "tdp", "ring", cristalAt, { ...glass, size: 2, color: "#fda4af" }),
    ],
  },
  arcade: {
    id: "gallery:arcade", name: "Arcade", mode: "stack",
    pieces: [
      metric("fps", "fps", "text", arcadeAt, { ...arcade("#fffb7a"), size: 2.4 }),
      metric("cpu", "cpu_load", "text", arcadeAt, arcade("#ff4fd8")),
      metric("temp", "cpu_temp", "text", arcadeAt, arcade("#5ff7ff")),
      metric("bat", "battery", "text", arcadeAt, arcade("#ff4fd8")),
      metric("clock", "clock", "text", arcadeAt, arcade("#5ff7ff")),
    ],
  },
  minimo: {
    id: "gallery:minimo", name: "Mínimo", mode: "stack",
    pieces: [
      metric("fps", "fps", "text", minimoAt, { font: "mono", size: 2.2, shadow: "soft", label: false, unit: false, colorRule: PERFORMANCE }),
      metric("batring", "battery", "ring", minimoAt, { size: 1.3, shadow: "soft", label: false, unit: false }),
      metric("bat", "battery", "text", minimoAt, { font: "mono", size: 2.2, shadow: "soft", label: false }),
    ],
  },
  telemetria: {
    id: "gallery:telemetria", name: "Telemetría", mode: "free",
    pieces: [
      metric("fps", "fps", "gauge", { x: 0.5, y: 0.965, anchor: "bc" }, { font: "orbitron", size: 3.4, shadow: "soft", colorRule: PERFORMANCE }),
      metric("cpu", "cpu_load", "bar", { x: 0.405, y: 0.875, anchor: "br" }, { font: "orbitron", size: 1.3, color: "#22d3ee", shadow: "soft" }),
      metric("gpu", "gpu_load", "bar", { x: 0.405, y: 0.94, anchor: "br" }, { font: "orbitron", size: 1.3, color: "#a3e635", shadow: "soft" }),
      metric("temp", "cpu_temp", "bar", { x: 0.595, y: 0.875, anchor: "bl" }, { font: "orbitron", size: 1.3, color: "#7dd3fc", shadow: "soft", colorRule: HEAT }),
      metric("bat", "battery", "bar", { x: 0.595, y: 0.94, anchor: "bl" }, { font: "orbitron", size: 1.3, color: "#a3e635", shadow: "soft" }),
    ],
  },
};

export function resolveLayout(settings: HudSettings): HudLayout {
  const { active } = settings;
  if (active.startsWith("gallery:")) {
    const id = active.slice("gallery:".length) as GalleryId;
    if ((GALLERY_IDS as readonly string[]).includes(id)) return GALLERY[id];
  }
  return settings.layouts[active] ?? GALLERY.cristal;
}
