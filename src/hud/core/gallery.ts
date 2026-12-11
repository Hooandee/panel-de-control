import { PERFORMANCE as PERFORMANCE_STOPS } from "./colorRules";
import type { ColorStop, HudLayout, HudPiece, PieceStyle } from "./types";

/** Curated experiences: what to show and where, chosen for a purpose, each in a look picked for it. They come first
 *  in the quick access menu; any style below can dress one. */
export const EXPERIENCE_IDS = ["esencial", "fluidez", "estado", "marcador", "discreto", "termico", "analisis", "cuadro", "linea", "autonomia", "sesion"] as const;
export type ExperienceId = (typeof EXPERIENCE_IDS)[number];

export const GALLERY_IDS = [
  ...EXPERIENCE_IDS,
  "nitido", "punto", "cinta", "cristal", "arena", "salpicadero",
  "sector", "horizonte", "traza", "fosforo", "neon", "orbita",
  "nixie", "segmentos", "hifi", "estudio", "tactico", "mecha",
  "bolsillo", "suizo", "gala", "caramelo", "revista", "holo",
  "letrero", "synthwave", "visor", "radar", "vintage", "retro", "vapor", "lofi",
  "cupertino", "material",
] as const;
export type GalleryId = (typeof GALLERY_IDS)[number];
/** The looks: every template that is not an experience. */
export const STYLE_IDS = GALLERY_IDS.filter((id) => !(EXPERIENCE_IDS as readonly string[]).includes(id));
export const isExperience = (id: string): id is ExperienceId => (EXPERIENCE_IDS as readonly string[]).includes(id);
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

// Nixie: a row of cold-cathode tubes in the top left corner, each figure glowing orange over its mesh, the name
// printed on the chassis above it.
const NIXIE = { glow: "#ff7a1f", print: "#c89a72", glass: "#140b07e6", dim: "#ff3d12" };
const nixieAt = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "tubes" };
const nixie = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "nixie", size: 3, color: NIXIE.glow, accent: NIXIE.print, bg: NIXIE.glass, radius: 22, finish: "nixie", labelAbove: true, ...look,
});

// Segmentos: one reflective LCD panel in a dark bezel, low on the left, like a calculator or a sports watch. The
// unlit segments show through; the names are printed in plain type beside the figures.
const LCD = { ink: "#1b2216", print: "#3d4934", panel: "#a9b49b", bezel: "#1d201c", low: "#6b1d12" };
const lcdAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "lcd" };
const lcd = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "seg7", size: 2.6, color: LCD.ink, accent: LCD.print, bg: LCD.panel, border: LCD.bezel, radius: 10, finish: "lcd", ...look,
});

// Hi-Fi: the vacuum fluorescent window of a stereo across the top, teal figures glowing behind their mesh, the
// loads as level meters.
const VFD = { glow: "#5ef2d6", label: "#33b9a3", glass: "#041312f2", peak: "#ff6a4a" };
const hifiAt = { x: 0.5, y: 0.025, anchor: "tc" as const, group: "vfd" };
const hifi = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "dots", size: 2.9, color: VFD.glow, accent: VFD.label, bg: VFD.glass, radius: 6, finish: "vfd", ...look });
const vfdLoad = rule({ at: 0, color: VFD.glow }, { at: 90, color: VFD.peak });

// Estudio: brushed aluminium studio gear low on the right, a VU-style needle for the frame rate and a meter for
// the load, black print, the needle red.
const STUDIO = { ink: "#17191b", needle: "#d4261c", metal: "#aeb4bb" };
const studioAt = { x: 0.975, y: 0.965, anchor: "br" as const, group: "rack" };
const studio = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "inter", color: STUDIO.needle, accent: STUDIO.ink, bg: STUDIO.metal, radius: 6, finish: "brushed", ...look });

// Táctico: one panel down the left edge framed by corner brackets, the way a targeting display frames what it tracks;
// off-white figures on a dark backing, olive marks.
const TACTICAL = { white: "#eef0e4", olive: "#b3c271", backing: "#080b07d1", alert: "#ff5b3a" };
const tacticalAt = { x: 0.025, y: 0.22, anchor: "tl" as const, group: "track" };
const tactical = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "mono", size: 2.1, color: TACTICAL.white, accent: TACTICAL.olive, bg: TACTICAL.backing, frame: "brackets", shadow: "soft", ...look,
});

// Mecha: armour plates with cut corners and a hazard stripe along the top, stencilled yellow figures, low on the left.
const MECHA = { yellow: "#ffd400", bone: "#f4f1e6", plate: "#151515f0", red: "#ff3b2f" };
const mechaAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "armor" };
const mecha = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "stencil", size: 2.6, color: MECHA.yellow, accent: MECHA.bone, bg: MECHA.plate, frame: "chamfer", finish: "hazard", ...look,
});

// Bolsillo: the green pixel screen of a pocket console in the top right, dark green ink, chunky bars for the battery.
const POCKET = { ink: "#22341c", print: "#4f6a2a", screen: "#a3b83c", shell: "#3b4a33" };
const pocketAt = { x: 0.975, y: 0.03, anchor: "tr" as const, group: "screen" };
const pocket = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({
  font: "silk", size: 2.2, color: POCKET.ink, accent: POCKET.print, bg: POCKET.screen, border: POCKET.shell, radius: 8, finish: "lcd", ...look,
});

// Suizo: white cells side by side in the top left, black grotesque figures and a red caption over each, nothing else.
const SWISS = { ink: "#111111", red: "#e30613", white: "#ffffff" };
const swissAt = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "grid" };
const swiss = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "inter", size: 2.4, color: SWISS.ink, accent: SWISS.red, bg: SWISS.white, labelAbove: true, ...look });

// Gala: black and gold along the bottom, a fine gold rule around each cell and the figures set in a high-contrast serif.
const GALA = { gold: "#e9cf8f", print: "#b0904f", black: "#0b0a08e6", rule: "#c9a85a80" };
const galaAt = { x: 0.5, y: 0.965, anchor: "bc" as const, group: "gala" };
const gala = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "bodoni", size: 2.6, color: GALA.gold, accent: GALA.print, bg: GALA.black, border: GALA.rule, labelAbove: true, ...look });

// Caramelo: glossy pastel sweets low on the left, one colour per reading, round friendly figures in plum.
const CANDY = { plum: "#3b2a4a", print: "#6d5a7e", pink: "#ffc4d8", mint: "#bff0da", lilac: "#d9ccff", butter: "#ffe9a8", cherry: "#d6245a" };
const candyAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "candy" };
const candy = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "fredoka", size: 2.4, color: CANDY.plum, accent: CANDY.print, radius: 100, finish: "enamel", ...look });

// Revista: a magazine's figures across the top, tall condensed numbers with small tracked captions over them, on the
// soft shade of the top edge.
const revistaAt = { x: 0.025, y: 0.03, anchor: "tl" as const, group: "cover" };
const revista = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "poster", size: 3.2, color: "#ffffff", accent: "#ffffffbf", shadow: "soft", labelAbove: true, ...look });

// Holo: a projected panel down the left, cyan rings that split their edge into two colours as projections do.
const HOLO = { cyan: "#7fe9ff", pale: "#c9f6ff", field: "#061a2fd9", warn: "#ffb347" };
const holoAt = { x: 0.025, y: 0.3, anchor: "tl" as const, group: "holo" };
const holo = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "chakra", size: 2.6, color: HOLO.cyan, accent: HOLO.pale, bg: HOLO.field, radius: 10, finish: "holo", ...look });
const holoLoad = rule({ at: 0, color: HOLO.cyan }, { at: 85, color: HOLO.warn });

// Letrero: a neon sign, each figure inside its own bent tube, cyan for the frame rate and pink for the heat.
const SIGN = { pink: "#ff3fa4", cyan: "#3ff3ff", back: "#12031c59", hot: "#ff5a3c" };
const signAt = { x: 0.975, y: 0.035, anchor: "tr" as const, group: "sign" };
const sign = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "fredoka", size: 2.6, color: SIGN.pink, accent: SIGN.pink, border: SIGN.pink, bg: SIGN.back, radius: 100, finish: "tube", ...look });

// Synthwave: chrome-and-sunset eighties, slanted violet plates edged in magenta along the bottom, figures in sun yellow.
const SYNTH = { sun: "#ffd23f", magenta: "#ff2bd6", night: "#1a0633d9", hot: "#ff4f6d" };
const synthAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "synth" };
const synth = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "orbitron", size: 2.5, color: SYNTH.sun, accent: SYNTH.magenta, bg: SYNTH.night, border: SYNTH.magenta, skew: -12, shadow: "glow", ...look });

// Visor: a helmet display along the top, every reading in its own bracketed frame with the name above it.
const VISOR = { white: "#e8fff5", mint: "#5cffc1", glass: "#02110bb3", alert: "#ff5b3a" };
const visorAt = { x: 0.5, y: 0.03, anchor: "tc" as const, group: "visor" };
const visor = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "mono", size: 2.4, color: VISOR.white, accent: VISOR.mint, bg: VISOR.glass, frame: "brackets", labelAbove: true, ...look });
const visorLoad = rule({ at: 0, color: VISOR.white }, { at: 90, color: VISOR.alert });

// Radar: green phosphor test equipment low on the right, a frame time trace beside round scopes for the loads.
const RADAR = { green: "#7dff9a", dim: "#3fbf5f", screen: "#020a04e6", warn: "#ffd34d" };
const radarAt = { x: 0.975, y: 0.965, anchor: "br" as const, group: "radar" };
const radar = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "mono", size: 2.6, color: RADAR.green, accent: RADAR.dim, bg: RADAR.screen, radius: 100, finish: "crt", shadow: "glow", ...look });
const radarLoad = rule({ at: 0, color: RADAR.green }, { at: 90, color: RADAR.warn });

// Vintage: two instruments of an old radio set, cream faces in brass bezels, serif numerals and a dark needle.
const VINTAGE = { face: "#efe6d2", brass: "#b08a3e", print: "#3a2a1a", needle: "#22160e", red: "#b3261e" };
const vintageAt = { x: 0.975, y: 0.965, anchor: "br" as const, group: "radio" };
const vintage = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "bodoni", color: VINTAGE.needle, accent: VINTAGE.print, bg: VINTAGE.face, tag: VINTAGE.brass, ...look });

// Retro: the raised grey panels of a classic desktop in the top left corner, loads as navy progress blocks.
const RETRO = { grey: "#c3c3c3", ink: "#000000", navy: "#000080", red: "#c00000" };
const retroAt = { x: 0.025, y: 0.035, anchor: "tl" as const, group: "desktop" };
const retro = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "pixel", size: 2.8, color: RETRO.ink, accent: RETRO.navy, bg: RETRO.grey, finish: "bevel", ...look });
const retroLoad = rule({ at: 0, color: RETRO.navy }, { at: 90, color: RETRO.red });

// Vapor: vaporwave pastels on a projected panel, pink figures, aqua names, a column down the right edge.
const VAPOR = { pink: "#ff9ad5", aqua: "#7ef9ff", field: "#2b1055cc", hot: "#ffde59" };
const vaporAt = { x: 0.975, y: 0.25, anchor: "tr" as const, group: "vapor" };
const vapor = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "space", size: 2.6, color: VAPOR.pink, accent: VAPOR.aqua, bg: VAPOR.field, radius: 4, finish: "holo", ...look });

// Lo-fi: cosy cream cards printed on paper at the bottom left, brown figures and terracotta names above them.
const LOFI = { cream: "#f3e9d8", brown: "#4a3426", clay: "#c0785a", warn: "#c0392b" };
const lofiAt = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "lofi" };
const lofi = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "fredoka", size: 2.5, color: LOFI.brown, accent: LOFI.clay, bg: LOFI.cream, radius: 14, finish: "paper", labelAbove: true, ...look });

// Cupertino: a phone's home screen widgets in the top right, dark rounded tiles, the name above the figure in the
// system color of what it measures, every tile the same size.
const IOS = { tile: "#1c1c1ee6", white: "#ffffff", green: "#30d158", orange: "#ff9f0a", blue: "#0a84ff", red: "#ff453a" };
const iosAt = { x: 0.975, y: 0.035, anchor: "tr" as const, group: "widgets" };
const ios = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "inter", size: 2.6, color: IOS.white, bg: IOS.tile, radius: 10, shadow: "soft", labelAbove: true, ...look });

// Material: tonal surfaces of a material theme along the bottom, the frame rate in the primary container, the loads as
// rounded progress bars on the surface container.
const M3 = { primary: "#d0bcff", container: "#4f378b", onContainer: "#eaddff", surface: "#2b2930f2", onSurface: "#e6e0e9", error: "#f2b8b5" };
const m3At = { x: 0.025, y: 0.965, anchor: "bl" as const, group: "m3" };
const m3 = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "inter", size: 2.4, color: M3.onSurface, accent: M3.primary, bg: M3.surface, radius: 28, ...look });
const m3Load = rule({ at: 0, color: M3.primary }, { at: 90, color: M3.error });

// Experiences sit where games leave room: minimap and objectives take the top right, weapons and Steam's toasts the
// bottom right, subtitles the bottom centre. Small ones go top left, strips hug the top or bottom edge, panels the left.
const EDGE = 0.025;
const OK_FPS = rule({ at: 0, color: "#ff5d5d" }, { at: 30, color: "#ffc93d" }, { at: 45, color: "#ffffff" });
const essentialAt = { x: EDGE, y: 0.03, anchor: "tl" as const, group: "essential" };
const fluidAt = { x: EDGE, y: 0.03, anchor: "tl" as const, group: "fluid" };
const statusAt = { x: 0.5, y: 0.025, anchor: "tc" as const, group: "status" };
const scoreAt = { x: 0.5, y: 0.025, anchor: "tc" as const, group: "score" };
const quietAt = { x: EDGE, y: 0.03, anchor: "tl" as const, group: "quiet" };
const thermalAt = { x: EDGE, y: 0.3, anchor: "tl" as const, group: "thermal" };
const analysisAt = { x: EDGE, y: 0.16, anchor: "tl" as const, group: "analysis" };
const clusterAt = { x: 0.5, y: 0.975, anchor: "bc" as const, group: "cluster" };
const lineAt = { x: 0.5, y: 0.975, anchor: "bc" as const, group: "line" };
const quiet = (look: Partial<PieceStyle>): Partial<PieceStyle> => ({ font: "space", size: 1.9, shadow: "soft", opacity: 0.9, accent: "#c9d1d9", ...look });

export const GALLERY: Record<GalleryId, HudLayout> = {
  esencial: {
    id: "gallery:esencial", name: "Esencial", mode: "stack", gap: 1.2,
    pieces: [
      metric("fps", "fps", "text", essentialAt, punto({ size: 3.6, scrim: true, colorRule: OK_FPS })),
    ],
  },
  fluidez: {
    id: "gallery:fluidez", name: "Fluidez", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", fluidAt, sector({ size: 3, unit: false, colorRule: rule({ at: 0, color: "#ff4d4d" }, { at: 30, color: TELEMETRY.white }) }), "FPS"),
      metric("low", "low1", "pill", fluidAt, sector({ size: 2.3, unit: false }), "1%"),
      metric("trace", "frametime", "graph", fluidAt, sector({ size: 2.6, label: false, colorRule: sectorTimes })),
    ],
  },
  autonomia: {
    id: "gallery:autonomia", name: "Autonomía", mode: "stack", gap: 0.15,
    pieces: [
      metric("charge", "battery", "pill", statusAt, cinta({}), undefined, { fallback: "clock" }),
      metric("time", "battery_time", "pill", statusAt, cinta({ label: false }), undefined, { fallback: "session" }),
      metric("watts", "battery_power", "pill", statusAt, cinta({}), "⚡"),
    ],
  },
  sesion: {
    id: "gallery:sesion", name: "Sesión", mode: "stack", gap: 1.3,
    pieces: [
      metric("clock", "clock", "text", quietAt, quiet({ scrim: true })),
      metric("session", "session", "pill", quietAt, cinta({}), "⏱"),
      metric("playtime", "playtime", "pill", quietAt, cinta({}), "Σ"),
    ],
  },
  estado: {
    id: "gallery:estado", name: "Barra de estado", mode: "stack", gap: 0.15,
    pieces: [
      metric("clock", "clock", "pill", statusAt, cinta({ label: false })),
      metric("fps", "fps", "pill", statusAt, cinta({ colorRule: PERFORMANCE, unit: false }), "FPS"),
      metric("temp", "cpu_temp", "pill", statusAt, cinta({ colorRule: rule({ at: 0, color: TICKER.value }, { at: 85, color: "#ff5d5d" }) })),
      metric("power", "power", "pill", statusAt, cinta({}), undefined, { fallback: "cpu_load" }),
      metric("bat", "battery", "pill", statusAt, cinta({ colorRule: rule({ at: 0, color: "#ff5d5d" }, { at: 20, color: TICKER.value }) }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  marcador: {
    id: "gallery:marcador", name: "Marcador", mode: "stack", gap: 0,
    pieces: [
      metric("cpu", "cpu_temp", "pill", scoreAt, arena({ size: 2.3 }), "CPU"),
      metric("fps", "fps", "pill", scoreAt, arena({ size: 2.9, bg: ARENA.white, color: ARENA.ink, unit: false, border: ARENA.red, colorRule: rule({ at: 0, color: ARENA.red }, { at: 30, color: ARENA.ink }) }), "FPS"),
      metric("gpu", "gpu_temp", "pill", scoreAt, arena({ size: 2.3 }), "GPU"),
    ],
  },
  discreto: {
    id: "gallery:discreto", name: "Discreto", mode: "stack", gap: 1.3,
    pieces: [
      metric("clock", "clock", "text", quietAt, quiet({ size: 2.2, label: false, scrim: true })),
      metric("bat", "battery", "text", quietAt, quiet({ colorRule: rule({ at: 0, color: "#ff5d5d" }, { at: 20, color: "#ffffff" }) }), undefined, { fallback: "fps" }),
    ],
  },
  termico: {
    id: "gallery:termico", name: "Térmico", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("cputemp", "cpu_temp", "pill", thermalAt, tactical({ size: 2.6, colorRule: rule({ at: 0, color: TACTICAL.white }, { at: 85, color: TACTICAL.alert }) }), "CPU"),
      metric("cpu", "cpu_load", "bar", thermalAt, tactical({ size: 2.2, color: TACTICAL.olive })),
      metric("gputemp", "gpu_temp", "pill", thermalAt, tactical({ size: 2.6, colorRule: rule({ at: 0, color: TACTICAL.white }, { at: 85, color: TACTICAL.alert }) }), "GPU"),
      metric("gpu", "gpu_load", "bar", thermalAt, tactical({ size: 2.2, color: TACTICAL.olive })),
      metric("fan", "fan", "pill", thermalAt, tactical({ size: 2.2 }), "FAN", { fallback: "power" }),
      metric("tdp", "tdp", "pill", thermalAt, tactical({ size: 2.2 }), "TDP"),
    ],
  },
  analisis: {
    id: "gallery:analisis", name: "Análisis", mode: "stack", flow: "column", gap: 0.4,
    pieces: [
      metric("fps", "fps", "pill", analysisAt, cockpit({ size: 3, unit: false, colorRule: rule({ at: 0, color: COCKPIT.amber }, { at: 30, color: COCKPIT.green }) }), "FPS"),
      metric("trace", "frametime", "graph", analysisAt, cockpit({ size: 2.2, label: false, color: COCKPIT.cyan, grid: "graticule" })),
      metric("low", "low1", "pill", analysisAt, cockpit({ unit: false }), "1%"),
      metric("cpu", "cpu_load", "bar", analysisAt, cockpit({ colorRule: cockpitHeat })),
      metric("gpu", "gpu_load", "bar", analysisAt, cockpit({ colorRule: cockpitHeat })),
      metric("cputemp", "cpu_temp", "pill", analysisAt, cockpit({ colorRule: cockpitHeat }), "CPU"),
      metric("gputemp", "gpu_temp", "pill", analysisAt, cockpit({ colorRule: cockpitHeat }), "GPU"),
      metric("power", "power", "pill", analysisAt, cockpit({}), undefined, { fallback: "vram" }),
      metric("ram", "ram", "pill", analysisAt, cockpit({})),
    ],
  },
  cuadro: {
    id: "gallery:cuadro", name: "Cuadro de mandos", mode: "stack", gap: 0.5,
    pieces: [
      metric("temp", "cpu_temp", "dial", clusterAt, dash({ size: 2.6, colorRule: rule({ at: 30, color: DASH.cream }, { at: 85, color: DASH.red }) }), undefined, { pairWith: "bat" }),
      metric("fps", "fps", "dial", clusterAt, dash({ size: 3.2, colorRule: rule({ at: 0, color: DASH.red }, { at: 30, color: DASH.cream }) })),
      metric("bat", "battery", "dial", clusterAt, dash({ size: 2.6, colorRule: rule({ at: 0, color: DASH.red }, { at: 15, color: DASH.needle }, { at: 25, color: DASH.cream }) }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  linea: {
    id: "gallery:linea", name: "Línea inferior", mode: "stack", gap: 2.2,
    pieces: [
      metric("fps", "fps", "text", lineAt, nitido({ size: 3, scrim: true, colorRule: PERFORMANCE })),
      metric("frametime", "frametime", "text", lineAt, nitido({ size: 2.5, label: false })),
      metric("cpu", "cpu_load", "text", lineAt, nitido({ size: 2.5 })),
      metric("gpu", "gpu_load", "text", lineAt, nitido({ size: 2.5 })),
      metric("temp", "cpu_temp", "text", lineAt, nitido({ size: 2.5 }), "CPU"),
      metric("bat", "battery", "text", lineAt, nitido({ size: 2.5 }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  nitido: {
    id: "gallery:nitido", name: "Minimalista", mode: "stack", gap: 2.4,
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
    id: "gallery:punto", name: "Esquina", mode: "stack", gap: 1.4,
    pieces: [
      metric("low", "low1", "text", puntoAt, punto({ size: 2, opacity: 0.9, unit: false, scrim: true })),
      metric("fps", "fps", "text", puntoAt, punto({ size: 3.2, colorRule: rule({ at: 0, color: "#ff5d5d" }, { at: 30, color: "#ffffff" }) })),
    ],
  },
  cinta: {
    id: "gallery:cinta", name: "Franja", mode: "stack", gap: 0.15,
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
    id: "gallery:arena", name: "Esports", mode: "stack", gap: 0,
    pieces: [
      metric("cpu", "cpu_temp", "pill", arenaAt, arena({})),
      metric("gpu", "gpu_temp", "pill", arenaAt, arena({})),
      metric("fps", "fps", "pill", arenaAt, arena({ size: 3.2, bg: ARENA.white, color: ARENA.ink, unit: false, border: ARENA.red, colorRule: rule({ at: 0, color: ARENA.red }, { at: 30, color: ARENA.ink }) }), "FPS"),
      metric("low", "low1", "pill", arenaAt, arena({ unit: false })),
      metric("bat", "battery", "pill", arenaAt, arena({}), undefined, { fallback: "ram" }),
    ],
  },
  salpicadero: {
    id: "gallery:salpicadero", name: "Velocímetro", mode: "stack", gap: 0.6,
    pieces: [
      metric("temp", "cpu_temp", "dial", dashAt, dash({ size: 2.2, colorRule: rule({ at: 30, color: DASH.cream }, { at: 85, color: DASH.red }) }), undefined, { pairWith: "bat" }),
      metric("fps", "fps", "dial", dashAt, dash({ size: 3.2, colorRule: rule({ at: 0, color: DASH.red }, { at: 30, color: DASH.cream }) })),
      metric("bat", "battery", "dial", dashAt, dash({ size: 2.2, colorRule: rule({ at: 0, color: DASH.red }, { at: 15, color: DASH.needle }, { at: 25, color: DASH.cream }) }), undefined, { fallback: "gpu_temp" }),
    ],
  },
  sector: {
    id: "gallery:sector", name: "Telemetría", mode: "stack", flow: "column", gap: 0,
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
    id: "gallery:horizonte", name: "Cabina de vuelo", mode: "stack", flow: "column", gap: 0.4,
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
    id: "gallery:traza", name: "Osciloscopio", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("trace", "frametime", "graph", scopeAt, scope({ size: 2.6, label: false, unit: false, grid: "graticule" })),
      metric("dt", "frametime", "pill", scopeAt, scope({ size: 2.2 }), "Δt"),
      metric("f", "fps", "pill", scopeAt, scope({ size: 2.2, unit: false }), "f"),
      metric("min", "low1", "pill", scopeAt, scope({ size: 2.2, unit: false }), "min"),
    ],
  },
  fosforo: {
    id: "gallery:fosforo", name: "Terminal", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", terminal, phosphor({ unit: false }), "fps"),
      metric("low", "low1", "pill", terminal, phosphor({ unit: false }), "low"),
      metric("cpu", "cpu_load", "blocks", terminal, phosphor(), "cpu"),
      metric("gpu", "gpu_load", "blocks", terminal, phosphor(), "gpu"),
      metric("bat", "battery", "pill", terminal, phosphor(), "bat", { fallback: "cpu_temp" }),
    ],
  },
  neon: {
    id: "gallery:neon", name: "Neón cian", mode: "stack", gap: 0.8,
    pieces: [
      metric("cpu", "cpu_temp", "pill", neonAt, neon({})),
      metric("gpu", "gpu_temp", "pill", neonAt, neon({})),
      metric("fps", "fps", "pill", neonAt, neon({ size: 3.8, color: NEON.cyan, accent: NEON.magenta, border: NEON.cyanRim })),
    ],
  },
  orbita: {
    id: "gallery:orbita", name: "Anillos", mode: "stack", flow: "column", gap: 0.8,
    pieces: [
      metric("fps", "fps", "ring", orbitAt, orbit({ size: 3.6, unit: false, colorRule: rule({ at: 0, color: ORBIT.hot }, { at: 30, color: ORBIT.white }) }), "FPS"),
      metric("cpu", "cpu_load", "ring", orbitAt, orbit({ colorRule: orbitLoad })),
      metric("gpu", "gpu_load", "ring", orbitAt, orbit({ colorRule: orbitLoad })),
      metric("bat", "battery", "ring", orbitAt, orbit({ colorRule: rule({ at: 0, color: ORBIT.hot }, { at: 20, color: ORBIT.white }) }), undefined, { fallback: "cpu_temp" }),
    ],
  },
  nixie: {
    id: "gallery:nixie", name: "Tubos Nixie", mode: "stack", gap: 0.5,
    pieces: [
      metric("fps", "fps", "pill", nixieAt, nixie({ size: 3.6, unit: false, colorRule: rule({ at: 0, color: NIXIE.dim }, { at: 30, color: NIXIE.glow }) }), "FPS"),
      metric("frametime", "frametime", "pill", nixieAt, nixie({}), "FT"),
      metric("cpu", "cpu_temp", "pill", nixieAt, nixie({}), "CPU"),
    ],
  },
  segmentos: {
    id: "gallery:segmentos", name: "Pantalla LCD", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", lcdAt, lcd({ size: 3.4, unit: false, colorRule: rule({ at: 0, color: LCD.low }, { at: 30, color: LCD.ink }) }), "FPS"),
      metric("frametime", "frametime", "pill", lcdAt, lcd({}), "FT"),
      metric("cpu", "cpu_temp", "pill", lcdAt, lcd({}), "CPU"),
      metric("bat", "battery", "pill", lcdAt, lcd({}), "BAT", { fallback: "gpu_temp" }),
    ],
  },
  hifi: {
    id: "gallery:hifi", name: "Alta fidelidad", mode: "stack", gap: 0.3,
    pieces: [
      metric("cpu", "cpu_load", "blocks", hifiAt, hifi({ colorRule: vfdLoad }), "CPU"),
      metric("fps", "fps", "pill", hifiAt, hifi({ size: 3.4, unit: false }), "FPS"),
      metric("frametime", "frametime", "pill", hifiAt, hifi({}), "FT"),
      metric("gpu", "gpu_load", "blocks", hifiAt, hifi({ colorRule: vfdLoad }), "GPU"),
    ],
  },
  estudio: {
    id: "gallery:estudio", name: "Aluminio", mode: "stack", gap: 0.6,
    pieces: [
      metric("gpu", "gpu_load", "gauge", studioAt, studio({ size: 2.4 })),
      metric("fps", "fps", "dial", studioAt, studio({ size: 3 })),
      metric("cpu", "cpu_temp", "pill", studioAt, studio({ size: 2.2, color: STUDIO.ink })),
    ],
  },
  tactico: {
    id: "gallery:tactico", name: "Mira", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", tacticalAt, tactical({ size: 2.8, unit: false, colorRule: rule({ at: 0, color: TACTICAL.alert }, { at: 30, color: TACTICAL.white }) }), "FPS"),
      metric("low", "low1", "pill", tacticalAt, tactical({ unit: false }), "LOW"),
      metric("frametime", "frametime", "pill", tacticalAt, tactical({}), "FT"),
      metric("cpu", "cpu_temp", "pill", tacticalAt, tactical({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", tacticalAt, tactical({}), "GPU"),
      metric("bat", "battery", "pill", tacticalAt, tactical({}), "BAT", { fallback: "ram" }),
    ],
  },
  mecha: {
    id: "gallery:mecha", name: "Blindado", mode: "stack", gap: 0.5,
    pieces: [
      metric("fps", "fps", "pill", mechaAt, mecha({ size: 3.2, unit: false, colorRule: rule({ at: 0, color: MECHA.red }, { at: 30, color: MECHA.yellow }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", mechaAt, mecha({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", mechaAt, mecha({}), "GPU"),
      metric("tdp", "tdp", "pill", mechaAt, mecha({}), "TDP", { fallback: "ram" }),
    ],
  },
  bolsillo: {
    id: "gallery:bolsillo", name: "Panel digital", mode: "stack", flow: "column", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", pocketAt, pocket({ size: 2.8, unit: false }), "FPS"),
      metric("frametime", "frametime", "pill", pocketAt, pocket({}), "FT"),
      metric("bat", "battery", "blocks", pocketAt, pocket({}), "BAT", { fallback: "cpu_load" }),
    ],
  },
  suizo: {
    id: "gallery:suizo", name: "Tipográfico", mode: "stack", gap: 0,
    pieces: [
      metric("fps", "fps", "pill", swissAt, swiss({ unit: false, colorRule: rule({ at: 0, color: SWISS.red }, { at: 30, color: SWISS.ink }) }), "FPS"),
      metric("low", "low1", "pill", swissAt, swiss({ unit: false })),
      metric("cpu", "cpu_temp", "pill", swissAt, swiss({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", swissAt, swiss({}), "GPU"),
      metric("bat", "battery", "pill", swissAt, swiss({}), "BAT", { fallback: "ram" }),
    ],
  },
  gala: {
    id: "gallery:gala", name: "Negro y oro", mode: "stack", gap: 0,
    pieces: [
      metric("cpu", "cpu_temp", "pill", galaAt, gala({}), "CPU"),
      metric("fps", "fps", "pill", galaAt, gala({ size: 3.4, unit: false }), "FPS"),
      metric("gpu", "gpu_temp", "pill", galaAt, gala({}), "GPU"),
    ],
  },
  caramelo: {
    id: "gallery:caramelo", name: "Caramelos", mode: "stack", gap: 0.7,
    pieces: [
      metric("fps", "fps", "pill", candyAt, candy({ size: 3, bg: CANDY.pink, unit: false, colorRule: rule({ at: 0, color: CANDY.cherry }, { at: 30, color: CANDY.plum }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", candyAt, candy({ bg: CANDY.mint }), "CPU"),
      metric("gpu", "gpu_temp", "pill", candyAt, candy({ bg: CANDY.lilac }), "GPU"),
      metric("bat", "battery", "pill", candyAt, candy({ bg: CANDY.butter }), "BAT", { fallback: "ram" }),
    ],
  },
  revista: {
    id: "gallery:revista", name: "Revista", mode: "stack", gap: 2.6,
    pieces: [
      metric("fps", "fps", "text", revistaAt, revista({ size: 4.6, unit: false, scrim: true, colorRule: PERFORMANCE }), "FPS"),
      metric("frametime", "frametime", "text", revistaAt, revista({}), "FT"),
      metric("cpu", "cpu_temp", "text", revistaAt, revista({}), "CPU"),
      metric("gpu", "gpu_temp", "text", revistaAt, revista({}), "GPU"),
      metric("bat", "battery", "text", revistaAt, revista({}), "BAT", { fallback: "ram" }),
    ],
  },
  holo: {
    id: "gallery:holo", name: "Holograma", mode: "stack", flow: "column", gap: 0.7,
    pieces: [
      metric("fps", "fps", "ring", holoAt, holo({ size: 3.4, unit: false, colorRule: rule({ at: 0, color: HOLO.warn }, { at: 30, color: HOLO.cyan }) }), "FPS"),
      metric("cpu", "cpu_load", "ring", holoAt, holo({ colorRule: holoLoad }), "CPU"),
      metric("gpu", "gpu_load", "ring", holoAt, holo({ colorRule: holoLoad }), "GPU"),
      metric("frametime", "frametime", "pill", holoAt, holo({ size: 2.2 }), "FT"),
    ],
  },
  letrero: {
    id: "gallery:letrero", name: "Neón rosa", mode: "stack", gap: 1,
    pieces: [
      metric("fps", "fps", "pill", signAt, sign({ size: 3, unit: false, color: SIGN.cyan, accent: SIGN.cyan, border: SIGN.cyan, colorRule: rule({ at: 0, color: SIGN.hot }, { at: 30, color: SIGN.cyan }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", signAt, sign({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", signAt, sign({}), "GPU"),
    ],
  },
  synthwave: {
    id: "gallery:synthwave", name: "Neón", mode: "stack", gap: 0.5,
    pieces: [
      metric("fps", "fps", "pill", synthAt, synth({ size: 3.2, unit: false, colorRule: rule({ at: 0, color: SYNTH.hot }, { at: 30, color: SYNTH.sun }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", synthAt, synth({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", synthAt, synth({}), "GPU"),
      metric("bat", "battery", "pill", synthAt, synth({}), "BAT", { fallback: "ram" }),
    ],
  },
  visor: {
    id: "gallery:visor", name: "Militar", mode: "stack", gap: 0.6,
    pieces: [
      metric("cpu", "cpu_load", "pill", visorAt, visor({ colorRule: visorLoad }), "CPU"),
      metric("gpu", "gpu_load", "pill", visorAt, visor({ colorRule: visorLoad }), "GPU"),
      metric("fps", "fps", "pill", visorAt, visor({ size: 3, unit: false, colorRule: rule({ at: 0, color: VISOR.alert }, { at: 30, color: VISOR.white }) }), "FPS"),
      metric("low", "low1", "pill", visorAt, visor({ unit: false }), "1%"),
      metric("frametime", "frametime", "pill", visorAt, visor({}), "FT"),
    ],
  },
  radar: {
    id: "gallery:radar", name: "Radar", mode: "stack", gap: 0.6,
    pieces: [
      metric("trace", "frametime", "graph", radarAt, radar({ radius: 8, size: 2.6, label: false, unit: false, grid: "graticule" })),
      metric("fps", "fps", "ring", radarAt, radar({ size: 3, unit: false, colorRule: rule({ at: 0, color: RADAR.warn }, { at: 30, color: RADAR.green }) }), "FPS"),
      metric("cpu", "cpu_load", "ring", radarAt, radar({ colorRule: radarLoad }), "CPU"),
      metric("gpu", "gpu_load", "ring", radarAt, radar({ colorRule: radarLoad }), "GPU"),
    ],
  },
  vintage: {
    id: "gallery:vintage", name: "Radio antigua", mode: "stack", gap: 0.8,
    pieces: [
      metric("temp", "cpu_temp", "dial", vintageAt, vintage({ size: 2.3, colorRule: rule({ at: 30, color: VINTAGE.print }, { at: 85, color: VINTAGE.red }) }), undefined),
      metric("fps", "fps", "dial", vintageAt, vintage({ size: 3.1, colorRule: rule({ at: 0, color: VINTAGE.red }, { at: 30, color: VINTAGE.print }) })),
    ],
  },
  retro: {
    id: "gallery:retro", name: "Años 90", mode: "stack", flow: "column", gap: 0.3,
    pieces: [
      metric("fps", "fps", "pill", retroAt, retro({ size: 3.2, unit: false, colorRule: rule({ at: 0, color: RETRO.red }, { at: 30, color: RETRO.ink }) }), "FPS"),
      metric("cpu", "cpu_load", "blocks", retroAt, retro({ colorRule: retroLoad }), "CPU"),
      metric("gpu", "gpu_load", "blocks", retroAt, retro({ colorRule: retroLoad }), "GPU"),
      metric("bat", "battery", "pill", retroAt, retro({}), "BAT", { fallback: "cpu_temp" }),
    ],
  },
  vapor: {
    id: "gallery:vapor", name: "Vaporwave", mode: "stack", flow: "column", gap: 0.5,
    pieces: [
      metric("fps", "fps", "pill", vaporAt, vapor({ size: 3.2, unit: false, colorRule: rule({ at: 0, color: VAPOR.hot }, { at: 30, color: VAPOR.pink }) }), "FPS"),
      metric("frametime", "frametime", "pill", vaporAt, vapor({}), "FT"),
      metric("cpu", "cpu_temp", "pill", vaporAt, vapor({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", vaporAt, vapor({}), "GPU"),
    ],
  },
  lofi: {
    id: "gallery:lofi", name: "Papel", mode: "stack", gap: 0.6,
    pieces: [
      metric("fps", "fps", "pill", lofiAt, lofi({ size: 3, unit: false, colorRule: rule({ at: 0, color: LOFI.warn }, { at: 30, color: LOFI.brown }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", lofiAt, lofi({}), "CPU"),
      metric("gpu", "gpu_temp", "pill", lofiAt, lofi({}), "GPU"),
      metric("bat", "battery", "pill", lofiAt, lofi({}), "BAT", { fallback: "ram" }),
    ],
  },
  cupertino: {
    id: "gallery:cupertino", name: "Widgets", mode: "stack", gap: 0.7,
    pieces: [
      metric("fps", "fps", "pill", iosAt, ios({ unit: false, accent: IOS.green, colorRule: rule({ at: 0, color: IOS.red }, { at: 30, color: IOS.white }) }), "FPS"),
      metric("cpu", "cpu_temp", "pill", iosAt, ios({ accent: IOS.orange }), "CPU"),
      metric("gpu", "gpu_temp", "pill", iosAt, ios({ accent: IOS.blue }), "GPU"),
      metric("bat", "battery", "pill", iosAt, ios({ accent: IOS.green, colorRule: rule({ at: 0, color: IOS.red }, { at: 20, color: IOS.white }) }), "BAT", { fallback: "cpu_load" }),
    ],
  },
  material: {
    id: "gallery:material", name: "Tonal", mode: "stack", gap: 0.6,
    pieces: [
      metric("fps", "fps", "pill", m3At, m3({ unit: false, color: M3.onContainer, accent: M3.onContainer, bg: M3.container, colorRule: rule({ at: 0, color: M3.error }, { at: 30, color: M3.onContainer }) }), "FPS"),
      metric("cpu", "cpu_load", "bar", m3At, m3({ color: M3.primary, accent: M3.onSurface, colorRule: m3Load })),
      metric("gpu", "gpu_load", "bar", m3At, m3({ color: M3.primary, accent: M3.onSurface, colorRule: m3Load })),
      metric("temp", "cpu_temp", "pill", m3At, m3({}), "CPU"),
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
