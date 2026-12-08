import { PERFORMANCE as PERFORMANCE_STOPS } from "./colorRules";
import type { ColorStop, HudLayout, HudPiece, HudSettings, PieceStyle } from "./types";

export const GALLERY_IDS = [
  "nitido", "punto", "cinta", "cristal", "arena", "salpicadero",
  "sector", "horizonte", "traza", "fosforo", "neon", "orbita",
] as const;
export type GalleryId = (typeof GALLERY_IDS)[number];
export const DEFAULT_GALLERY: GalleryId = "nitido";

/** Templates that were renamed or replaced, so a saved choice lands on its closest successor. Mirrored in py_modules/hud_v2/model.py. */
const LEGACY: Readonly<Record<string, GalleryId>> = {
  margen: "nitido", cabina: "horizonte", boxes: "sector", tacometro: "salpicadero", osciloscopio: "traza",
};

export function successorOf(id: string): GalleryId | undefined {
  return Object.prototype.hasOwnProperty.call(LEGACY, id) ? LEGACY[id] : undefined;
}

const style = (overrides: Partial<PieceStyle>): PieceStyle => ({
  font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true, ...overrides,
});

type Spot = Pick<HudPiece, "x" | "y" | "anchor"> & { group?: string };

const metric = (id: string, metricId: HudPiece["metric"], shape: HudPiece["shape"], at: Spot, look: Partial<PieceStyle>, label?: string, links: Pick<HudPiece, "fallback" | "pairWith"> = {}): HudPiece => ({
  id, kind: "metric", metric: metricId, shape, ...at, ...(label ? { text: label } : {}), ...links, style: style(look),
});

const rule = (...stops: ColorStop[]) => ({ stops });

const PERFORMANCE = rule(...PERFORMANCE_STOPS);

// Nítido: one line of white figures centred in the top margin, clear of the corner most games keep for their own HUD.
const nitidoAt = { x: 0.5, y: 0.025, anchor: "tc" as const, group: "line" };
const nitido = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ size: 2.5, shadow: "soft", accent: "#ffffff", ...look });

// Punto: one figure in the corner. White while the game runs well, red only when it does not.
const puntoAt = { x: 0.975, y: 0.03, anchor: "tr" as const, group: "dot" };
const punto = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "space", shadow: "soft", lower: true, ...look });

// Cinta: a ticker along the top edge, hairline gaps between the cells so the game shows through.
const TICKER = { cell: "#0a0e13c2", value: "#eef2f5", label: "#8a9aa8" };
const cintaAt = { x: 0.5, y: 0.025, anchor: "tc" as const, group: "ticker" };
const cinta = (look: Partial<PieceStyle> = {}): Partial<PieceStyle> => ({ font: "mono", size: 1.9, color: TICKER.value, accent: TICKER.label, bg: TICKER.cell, ...look });

// Cristal: floating capsules of lit glass. The tint is dark enough to keep white text over a bright sky.
const cristalAt = { x: 0.975, y: 0.03, anchor: "tr" as const, group: "glass" };
const cristal = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "space", size: 2.2, color: "#ffffff", accent: "#e6ecf5", bg: "#1b243366", radius: 100, finish: "glass", ...look,
});

// Arena: an esports score bug along the bottom edge, below the game's own bars. Slanted navy plates with red tags, the FPS cell inverted in the middle.
const ARENA = { navy: "#0e1433eb", red: "#ff1f4b", white: "#f6f7fb", ink: "#0e1433" };
const arenaAt = { x: 0.5, y: 0.965, anchor: "bc" as const, group: "bug" };
const arena = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "barlow", size: 2.6, color: ARENA.white, bg: ARENA.navy, tag: ARENA.red, accent: ARENA.white, skew: -14, shadow: "soft", ...look,
});

// Salpicadero: a car's instrument cluster, the big FPS dial between two smaller ones. Red sits where trouble is.
const DASH = { cream: "#ece6d8", needle: "#ff6a1a", red: "#e3262f", face: "#0b0c0ee6", bezel: "#ece6d840" };
const dashAt = { x: 0.5, y: 0.965, anchor: "bc" as const, group: "cluster" };
const dash = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "michroma", color: DASH.needle, accent: DASH.cream, bg: DASH.face, border: DASH.bezel, ...look });

// Sector: race telemetry on one carbon plate down the right edge. Frame time is colored like sector times: purple best, green good, yellow slow.
const TELEMETRY = { carbon: "#111316e8", white: "#f2f3f4", yellow: "#ffd400", purple: "#a35cff", green: "#2fd36b", grey: "#b6bbc1" };
const sectorAt = { x: 0.975, y: 0.2, anchor: "tr" as const, group: "tower" };
const sector = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "barlow", size: 2.4, color: TELEMETRY.white, accent: TELEMETRY.yellow, bg: TELEMETRY.carbon, radius: 4, ...look });
const sectorTimes = rule({ at: 0, color: TELEMETRY.purple }, { at: 8.4, color: TELEMETRY.green }, { at: 17.5, color: TELEMETRY.yellow });

// Horizonte: a flight display. Green is nominal, cyan names things, magenta is a target, amber a caution.
const COCKPIT = { green: "#3df56b", cyan: "#3fd8f2", magenta: "#f24bd6", amber: "#ffb020", plate: "#000000b8", hairline: "#3fd8f259" };
const cockpit = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "b612", size: 1.8, color: COCKPIT.green, accent: COCKPIT.cyan, bg: COCKPIT.plate, border: COCKPIT.hairline, ...look,
});
const cockpitHeat = rule({ at: 0, color: COCKPIT.green }, { at: 75, color: COCKPIT.amber });
const cockpitCharge = rule({ at: 0, color: COCKPIT.amber }, { at: 20, color: COCKPIT.green });
const pfd = { x: 0.025, y: 0.22, anchor: "tl" as const, group: "pfd" };

// Traza: a lab scope, the frame time trace on a graticule with measurement readouts under it.
const SCOPE = { teal: "#2be3c0", plate: "#050807cc" };
const scopeAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "scope" };
const scope = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "mono", color: SCOPE.teal, accent: SCOPE.teal, bg: SCOPE.plate, radius: 6, ...look });

// Fósforo: an amber phosphor terminal on dark CRT glass with scanlines; labels burn hotter than the values.
const PHOSPHOR = { amber: "#ffb238", label: "#ffd98a", plate: "#080602f0", rim: "#ffb23840" };
const terminal = { x: 0.975, y: 0.03, anchor: "tr" as const, group: "term" };
const phosphor = (look: Partial<PieceStyle> = {}): Partial<PieceStyle> => ({
  font: "pixel", size: 3.6, color: PHOSPHOR.amber, accent: PHOSPHOR.label, bg: PHOSPHOR.plate, border: PHOSPHOR.rim, radius: 5, shadow: "glow", lower: true, finish: "crt", ...look,
});

// Neón: tubes of light on a dark backing, synthwave magenta and cyan.
const NEON = { magenta: "#ff3ea5", cyan: "#2de2e6", violet: "#b07cff", backing: "#0c0520c7", rim: "#ff3ea573", cyanRim: "#2de2e673" };
const neonAt = { x: 0.975, y: 0.965, anchor: "br" as const, group: "sign" };
const neon = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "orbitron", size: 2.8, color: NEON.violet, accent: NEON.magenta, bg: NEON.backing, border: NEON.rim, radius: 100, shadow: "glow", ...look,
});

// Órbita: a column of rings down the right edge, quiet white tracks that fill with the load and warm up near the limit.
const ORBIT = { white: "#f4f6f8", warm: "#ffb547", hot: "#ff5a4f", disc: "#0b0f14b3" };
const orbitAt = { x: 0.975, y: 0.3, anchor: "tr" as const, group: "rings" };
const orbit = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "space", size: 3, color: ORBIT.white, accent: ORBIT.white, bg: ORBIT.disc, radius: 100, ...look });
const orbitLoad = rule({ at: 0, color: ORBIT.white }, { at: 75, color: ORBIT.warm }, { at: 92, color: ORBIT.hot });

export const GALLERY: Record<GalleryId, HudLayout> = {
  nitido: {
    id: "gallery:nitido", name: "Nítido", mode: "stack", gap: 2.4,
    pieces: [
      metric("fps", "fps", "text", nitidoAt, nitido({ size: 3.4, scrim: true, colorRule: PERFORMANCE })),
      metric("low", "low1", "text", nitidoAt, nitido({ unit: false })),
      metric("frametime", "frametime", "text", nitidoAt, nitido({ label: false })),
      metric("cpu", "cpu_temp", "text", nitidoAt, nitido({})),
      metric("gpu", "gpu_temp", "text", nitidoAt, nitido({})),
      metric("bat", "battery", "text", nitidoAt, nitido({})),
    ],
  },
  punto: {
    id: "gallery:punto", name: "Punto", mode: "stack", gap: 1.4,
    pieces: [
      metric("low", "low1", "text", puntoAt, punto({ size: 2, opacity: 0.9, unit: false, scrim: true })),
      metric("fps", "fps", "text", puntoAt, punto({ size: 3.2, colorRule: rule({ at: 0, color: "#ff5d5d" }, { at: 30, color: "#ffffff" }) })),
    ],
  },
  cinta: {
    id: "gallery:cinta", name: "Cinta", mode: "stack", gap: 0.15,
    pieces: [
      metric("fps", "fps", "pill", cintaAt, cinta({ colorRule: PERFORMANCE, unit: false }), "FPS"),
      metric("low", "low1", "pill", cintaAt, cinta({ unit: false })),
      metric("frametime", "frametime", "pill", cintaAt, cinta({}), "FT"),
      metric("cpu", "cpu_load", "pill", cintaAt, cinta({})),
      metric("gpu", "gpu_load", "pill", cintaAt, cinta({})),
      metric("cputemp", "cpu_temp", "pill", cintaAt, cinta({}), "CPU"),
      metric("gputemp", "gpu_temp", "pill", cintaAt, cinta({}), "GPU"),
      metric("tdp", "tdp", "pill", cintaAt, cinta({})),
      metric("bat", "battery", "pill", cintaAt, cinta({})),
      metric("clock", "clock", "pill", cintaAt, cinta({ label: false })),
    ],
  },
  cristal: {
    id: "gallery:cristal", name: "Cristal", mode: "stack", flow: "column", gap: 0.7,
    pieces: [
      metric("fps", "fps", "pill", cristalAt, cristal({ size: 3.2 })),
      metric("frametime", "frametime", "pill", cristalAt, cristal({ label: false })),
      metric("cpu", "cpu_temp", "pill", cristalAt, cristal({})),
      metric("gpu", "gpu_temp", "pill", cristalAt, cristal({})),
      metric("bat", "battery", "pill", cristalAt, cristal({})),
    ],
  },
  arena: {
    id: "gallery:arena", name: "Arena", mode: "stack", gap: 0,
    pieces: [
      metric("cpu", "cpu_temp", "pill", arenaAt, arena({})),
      metric("gpu", "gpu_temp", "pill", arenaAt, arena({})),
      metric("fps", "fps", "pill", arenaAt, arena({ size: 3.2, bg: ARENA.white, color: ARENA.ink, unit: false, border: ARENA.red, colorRule: rule({ at: 0, color: ARENA.red }, { at: 30, color: ARENA.ink }) }), "FPS"),
      metric("low", "low1", "pill", arenaAt, arena({ unit: false })),
      metric("bat", "battery", "pill", arenaAt, arena({}), undefined, { fallback: "ram" }),
    ],
  },
  salpicadero: {
    id: "gallery:salpicadero", name: "Salpicadero", mode: "stack", gap: 0.6,
    pieces: [
      metric("temp", "cpu_temp", "dial", dashAt, dash({ size: 2.2, colorRule: rule({ at: 30, color: DASH.cream }, { at: 85, color: DASH.red }) }), undefined, { pairWith: "bat" }),
      metric("fps", "fps", "dial", dashAt, dash({ size: 3.2, colorRule: rule({ at: 0, color: DASH.red }, { at: 30, color: DASH.cream }) })),
      metric("bat", "battery", "dial", dashAt, dash({ size: 2.2, colorRule: rule({ at: 0, color: DASH.red }, { at: 15, color: DASH.needle }, { at: 25, color: DASH.cream }) }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  sector: {
    id: "gallery:sector", name: "Sector", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", sectorAt, sector({ size: 3.2, unit: false }), "FPS"),
      metric("trace", "frametime", "graph", sectorAt, sector({ size: 3.2, label: false, colorRule: sectorTimes })),
      metric("cpu", "cpu_load", "bar", sectorAt, sector({ size: 2.6, accent: TELEMETRY.grey, color: TELEMETRY.yellow })),
      metric("gpu", "gpu_load", "bar", sectorAt, sector({ size: 2.6, accent: TELEMETRY.grey, color: TELEMETRY.yellow })),
      metric("temp", "cpu_temp", "pill", sectorAt, sector({ size: 2.6 })),
      metric("bat", "battery", "pill", sectorAt, sector({ size: 2.6 }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  horizonte: {
    id: "gallery:horizonte", name: "Horizonte", mode: "stack", flow: "column", gap: 0.4,
    pieces: [
      metric("fps", "fps", "tape", pfd, cockpit({ size: 2, colorRule: rule({ at: 0, color: COCKPIT.amber }, { at: 30, color: COCKPIT.green }) })),
      metric("low", "low1", "pill", pfd, cockpit({ unit: false }), "LOW"),
      metric("frametime", "frametime", "pill", pfd, cockpit({}), "FT"),
      metric("cpu", "cpu_temp", "pill", pfd, cockpit({ colorRule: cockpitHeat })),
      metric("gpu", "gpu_temp", "pill", pfd, cockpit({ colorRule: cockpitHeat })),
      metric("tdp", "tdp", "pill", pfd, cockpit({ color: COCKPIT.magenta })),
      metric("bat", "battery", "pill", pfd, cockpit({ colorRule: cockpitCharge })),
    ],
  },
  traza: {
    id: "gallery:traza", name: "Traza", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("trace", "frametime", "graph", scopeAt, scope({ size: 2.6, label: false, unit: false, grid: "graticule" })),
      metric("dt", "frametime", "pill", scopeAt, scope({ size: 2.2 }), "Δt"),
      metric("f", "fps", "pill", scopeAt, scope({ size: 2.2, unit: false }), "f"),
      metric("min", "low1", "pill", scopeAt, scope({ size: 2.2, unit: false }), "min"),
    ],
  },
  fosforo: {
    id: "gallery:fosforo", name: "Fósforo", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", terminal, phosphor({ unit: false }), "fps"),
      metric("low", "low1", "pill", terminal, phosphor({ unit: false }), "low"),
      metric("cpu", "cpu_load", "blocks", terminal, phosphor(), "cpu"),
      metric("gpu", "gpu_load", "blocks", terminal, phosphor(), "gpu"),
      metric("bat", "battery", "pill", terminal, phosphor(), "bat", { fallback: "cpu_temp" }),
    ],
  },
  neon: {
    id: "gallery:neon", name: "Neón", mode: "stack", gap: 0.8,
    pieces: [
      metric("cpu", "cpu_temp", "pill", neonAt, neon({})),
      metric("gpu", "gpu_temp", "pill", neonAt, neon({})),
      metric("fps", "fps", "pill", neonAt, neon({ size: 3.8, color: NEON.cyan, accent: NEON.magenta, border: NEON.cyanRim })),
    ],
  },
  orbita: {
    id: "gallery:orbita", name: "Órbita", mode: "stack", flow: "column", gap: 0.8,
    pieces: [
      metric("fps", "fps", "ring", orbitAt, orbit({ size: 3.6, unit: false, colorRule: rule({ at: 0, color: ORBIT.hot }, { at: 30, color: ORBIT.white }) }), "FPS"),
      metric("cpu", "cpu_load", "ring", orbitAt, orbit({ colorRule: orbitLoad })),
      metric("gpu", "gpu_load", "ring", orbitAt, orbit({ colorRule: orbitLoad })),
      metric("bat", "battery", "ring", orbitAt, orbit({ colorRule: rule({ at: 0, color: ORBIT.hot }, { at: 20, color: ORBIT.white }) }), undefined, { fallback: "cpu_temp" }),
    ],
  },
};

/** The template an `active` value points at, retired ids read as their successor; null for an own design or an unknown id. */
export function galleryIdOf(active: string): GalleryId | null {
  if (!active.startsWith("gallery:")) return null;
  const raw = active.slice("gallery:".length);
  const id = successorOf(raw) ?? raw;
  return (GALLERY_IDS as readonly string[]).includes(id) ? (id as GalleryId) : null;
}

export function resolveLayout(settings: HudSettings): HudLayout {
  const id = galleryIdOf(settings.active);
  if (id) return GALLERY[id];
  return (Object.prototype.hasOwnProperty.call(settings.layouts, settings.active) ? settings.layouts[settings.active] : undefined) ?? GALLERY[DEFAULT_GALLERY];
}
