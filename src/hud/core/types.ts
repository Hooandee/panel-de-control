/** Mirrors shared/contracts/hud: py_modules/hud_v2/model.py normalizes every saved design. */
export const METRICS = [
  "fps", "low1", "frametime", "cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "tdp", "power",
  "battery", "battery_time", "ram", "vram", "fan", "clock", "date", "session", "playtime",
] as const;
export type MetricId = (typeof METRICS)[number];

export const SHAPES = ["text", "pill", "ring", "bar", "graph", "gauge", "tape", "blocks", "dial"] as const;
export type Shape = (typeof SHAPES)[number];

/** Surface treatment of a plate: lit glass, or a CRT screen with scanlines. */
export const FINISHES = ["glass", "crt"] as const;
export type Finish = (typeof FINISHES)[number];

export type Anchor = "tl" | "tr" | "bl" | "br" | "tc" | "bc";
export type FontId = "inter" | "space" | "orbitron" | "pixel" | "mono" | "b612" | "barlow" | "michroma";

export interface ColorStop { at: number; color: string }

export interface PieceStyle {
  font: FontId;
  /** Percent of the screen height. */
  size: number;
  color: string;
  bg?: string;
  border?: string;
  opacity: number;
  /** Pixels at an 800 px tall screen, scaled with the screen. */
  radius: number;
  shadow: "none" | "soft" | "glow";
  label: boolean;
  unit: boolean;
  /** Label and unit color; the value color when unset. */
  accent?: string;
  /** Fill of a label block drawn in front of the value; the label text then takes `accent`. */
  tag?: string;
  /** Slant of the plate in degrees (text stays upright). With `border` it draws an accent bar on the plate's left edge. */
  skew?: number;
  /** Scale drawn behind a graph. */
  grid?: "none" | "graticule";
  /** A soft dark gradient behind the whole group, fading out downward and at both ends. Read from the group's first piece. */
  scrim?: boolean;
  /** Labels and units in lowercase. */
  lower?: boolean;
  /** Surface of the plate, drawn over `bg`. Read from the group's first piece when the group shares one plate. */
  finish?: Finish;
  colorRule?: { stops: ColorStop[] };
}

export interface HudPiece {
  id: string;
  kind: "metric" | "text";
  metric?: MetricId;
  /** Text of a text piece; on a metric piece it replaces the metric's label. */
  text?: string;
  shape: Shape;
  x: number;
  y: number;
  anchor: Anchor;
  group?: string;
  /** Kept in the design but not drawn over the game. */
  hidden?: boolean;
  /** Metric drawn instead when the machine has no sensor for `metric`. */
  fallback?: MetricId;
  /** Id of a piece this one is drawn with: it goes when that piece has nothing to show, so a symmetric design stays symmetric. */
  pairWith?: string;
  style: PieceStyle;
}

export interface HudLayout {
  id: string;
  name: string;
  mode: "stack" | "free";
  /** Direction a stack group lines its pieces up in; rows by default. */
  flow?: "row" | "column";
  /** Space between the pieces of a stack group, percent of the screen height. */
  gap?: number;
  pieces: HudPiece[];
}

export interface HudSettings {
  version: 1;
  enabled: boolean;
  mode: "v2" | "classic";
  active: string;
  rateHz: number;
  layouts: Record<string, HudLayout>;
}

export interface HudSnapshot {
  at: number;
  appid: number | null;
  values: Partial<Record<MetricId, number | null>>;
  series: { frametime: number[]; fps: number[] };
  sources: { fps: "gamescope" | "missing" };
}

export type Capabilities = Partial<Record<MetricId, boolean>>;

export interface HudState {
  settings: HudSettings;
  capabilities: Capabilities;
  fpsSource: "gamescope" | "missing";
}
