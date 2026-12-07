import { PERFORMANCE as PERFORMANCE_STOPS } from "./colorRules";
import type { ColorStop, HudLayout, HudPiece, HudSettings, PieceStyle } from "./types";

export const GALLERY_IDS = ["margen", "cabina", "boxes", "fosforo", "tacometro", "osciloscopio"] as const;
export type GalleryId = (typeof GALLERY_IDS)[number];
export const DEFAULT_GALLERY: GalleryId = "margen";

const style = (overrides: Partial<PieceStyle>): PieceStyle => ({
  font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true, ...overrides,
});

type Spot = Pick<HudPiece, "x" | "y" | "anchor"> & { group?: string };

const metric = (id: string, metricId: HudPiece["metric"], shape: HudPiece["shape"], at: Spot, look: Partial<PieceStyle>, label?: string): HudPiece => ({
  id, kind: "metric", metric: metricId, shape, ...at, ...(label ? { text: label } : {}), style: style(look),
});

const rule = (...stops: ColorStop[]) => ({ stops });

const PERFORMANCE = rule(...PERFORMANCE_STOPS);

// Margen: the readout lives in the margin, white with a tight dark edge; only the FPS digits take a color.
const margenAt = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "line" };
const margen = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ size: 2.4, opacity: 0.88, shadow: "crisp", ...look });

// Cabina: primary flight display. Green is nominal, cyan names things, magenta is a target, amber a caution.
const COCKPIT = { green: "#3df56b", cyan: "#3fd8f2", magenta: "#f24bd6", amber: "#ffb020", plate: "#000000b8", hairline: "#3fd8f259" };
const cockpit = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "b612", size: 1.9, color: COCKPIT.green, accent: COCKPIT.cyan, bg: COCKPIT.plate, border: COCKPIT.hairline, ...look,
});
const cockpitHeat = rule({ at: 0, color: COCKPIT.green }, { at: 75, color: COCKPIT.amber });
const cockpitCharge = rule({ at: 0, color: COCKPIT.amber }, { at: 20, color: COCKPIT.green });
const cockpitRow = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "windows" };
const cockpitTape = { x: 0.025, y: 0.1, anchor: "tl" as const, group: "tape" };

// Boxes: motorsport timing tower. Frametime is colored like sector times, by threshold.
const TIMING = { carbon: "#15171a", white: "#f4f5f6", yellow: "#ffd21a", purple: "#9b4dff", green: "#2fd06b" };
const timingSector = rule({ at: 0, color: TIMING.purple }, { at: 8.4, color: TIMING.green }, { at: 17.5, color: TIMING.yellow });
const tower = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "tower" };
const timing = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "barlow", size: 2.8, shadow: "soft", color: TIMING.carbon, bg: TIMING.white, tag: TIMING.carbon, accent: TIMING.white, skew: -12, unit: false, ...look,
});

// Fósforo: amber phosphor terminal.
const PHOSPHOR = { amber: "#ffb238", plate: "#0a0703cc" };
const terminal = { x: 0.975, y: 0.03, anchor: "tr" as const, group: "term" };
const phosphor = (look: Partial<PieceStyle> = {}): Partial<PieceStyle> => ({
  font: "pixel", size: 3.6, color: PHOSPHOR.amber, bg: PHOSPHOR.plate, radius: 5, shadow: "glow", lower: true, ...look,
});

// Tacómetro: car instrument cluster. The red zone sits at the low end, where low FPS is the danger.
const CLUSTER = { white: "#f2f2ee", needle: "#ff5a1f", red: "#e0262b", face: "#0e0f11d9", rim: "#f2f2ee33" };
const clusterAt = { x: 0.025, y: 0.975, anchor: "bl" as const, group: "cluster" };
const cluster = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "michroma", color: CLUSTER.needle, accent: CLUSTER.white, bg: CLUSTER.face, border: CLUSTER.rim, ...look,
});

// Osciloscopio: lab scope, a frametime trace on a graticule with measurement readouts under it.
const SCOPE = { teal: "#2be3c0", plate: "#050807cc" };
const scopeAt = { x: 0.975, y: 0.965, anchor: "br" as const, group: "scope" };
const scope = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "mono", color: SCOPE.teal, accent: SCOPE.teal, bg: SCOPE.plate, radius: 6, ...look,
});

export const GALLERY: Record<GalleryId, HudLayout> = {
  margen: {
    id: "gallery:margen", name: "Margen", mode: "stack", gap: 2.4,
    pieces: [
      metric("fps", "fps", "text", margenAt, margen({ size: 3.4, accent: "#ffffff", colorRule: PERFORMANCE })),
      metric("low", "low1", "text", margenAt, margen({ unit: false })),
      metric("frametime", "frametime", "text", margenAt, margen({ label: false })),
      metric("cpu", "cpu_temp", "text", margenAt, margen({})),
      metric("gpu", "gpu_temp", "text", margenAt, margen({})),
      metric("bat", "battery", "text", margenAt, margen({})),
    ],
  },
  cabina: {
    id: "gallery:cabina", name: "Cabina", mode: "stack", gap: 0.5,
    pieces: [
      metric("low", "low1", "pill", cockpitRow, cockpit({ unit: false }), "LOW"),
      metric("frametime", "frametime", "pill", cockpitRow, cockpit({}), "FT"),
      metric("cpu", "cpu_temp", "pill", cockpitRow, cockpit({ colorRule: cockpitHeat })),
      metric("gpu", "gpu_temp", "pill", cockpitRow, cockpit({ colorRule: cockpitHeat })),
      metric("tdp", "tdp", "pill", cockpitRow, cockpit({ color: COCKPIT.magenta })),
      metric("bat", "battery", "pill", cockpitRow, cockpit({ colorRule: cockpitCharge })),
      metric("fps", "fps", "tape", cockpitTape, cockpit({ size: 2.2, colorRule: rule({ at: 0, color: COCKPIT.amber }, { at: 30, color: COCKPIT.green }) })),
    ],
  },
  boxes: {
    id: "gallery:boxes", name: "Boxes", mode: "stack", flow: "column", gap: 0.35,
    pieces: [
      metric("fps", "fps", "pill", tower, timing({ border: TIMING.yellow }), "FPS"),
      metric("low", "low1", "pill", tower, timing({}), "1%"),
      metric("frametime", "frametime", "pill", tower, timing({ bg: TIMING.carbon, tag: TIMING.white, accent: TIMING.carbon, color: TIMING.white, colorRule: timingSector, unit: true }), "FT"),
      metric("cpu", "cpu_temp", "pill", tower, timing({ unit: true })),
      metric("gpu", "gpu_temp", "pill", tower, timing({ unit: true })),
      metric("tdp", "tdp", "pill", tower, timing({ unit: true })),
      metric("bat", "battery", "pill", tower, timing({ unit: true })),
    ],
  },
  fosforo: {
    id: "gallery:fosforo", name: "Fósforo", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", terminal, phosphor({ unit: false }), "fps"),
      metric("low", "low1", "pill", terminal, phosphor({ unit: false }), "low"),
      metric("cpu", "cpu_load", "blocks", terminal, phosphor(), "cpu"),
      metric("gpu", "gpu_load", "blocks", terminal, phosphor(), "gpu"),
      metric("bat", "battery", "pill", terminal, phosphor(), "bat"),
    ],
  },
  tacometro: {
    id: "gallery:tacometro", name: "Tacómetro", mode: "stack", gap: 0.8,
    pieces: [
      metric("temp", "cpu_temp", "gauge", clusterAt, cluster({ size: 2.4, radius: 100, colorRule: rule({ at: 0, color: CLUSTER.white }, { at: 80, color: CLUSTER.needle }, { at: 90, color: CLUSTER.red }) })),
      metric("fps", "fps", "dial", clusterAt, cluster({ size: 3, colorRule: rule({ at: 0, color: CLUSTER.red }, { at: 30, color: CLUSTER.white }) })),
      metric("bat", "battery", "gauge", clusterAt, cluster({ size: 2.4, radius: 100, colorRule: rule({ at: 0, color: CLUSTER.red }, { at: 15, color: CLUSTER.needle }, { at: 30, color: CLUSTER.white }) })),
    ],
  },
  osciloscopio: {
    id: "gallery:osciloscopio", name: "Osciloscopio", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("trace", "frametime", "graph", scopeAt, scope({ size: 2.6, label: false, unit: false, grid: "graticule" })),
      metric("dt", "frametime", "pill", scopeAt, scope({ size: 2.2 }), "Δt"),
      metric("f", "fps", "pill", scopeAt, scope({ size: 2.2, unit: false }), "f"),
      metric("min", "low1", "pill", scopeAt, scope({ size: 2.2, unit: false }), "min"),
    ],
  },
};

export function resolveLayout(settings: HudSettings): HudLayout {
  const { active } = settings;
  if (active.startsWith("gallery:")) {
    const id = active.slice("gallery:".length) as GalleryId;
    if ((GALLERY_IDS as readonly string[]).includes(id)) return GALLERY[id];
  }
  return settings.layouts[active] ?? GALLERY[DEFAULT_GALLERY];
}
