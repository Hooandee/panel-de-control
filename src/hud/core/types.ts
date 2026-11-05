/** Mirrors shared/contracts/hud: py_modules/hud_v2/model.py normalizes every saved design. */
export const METRICS = [
  "fps", "low1", "frametime", "cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "tdp", "power",
  "battery", "battery_time", "ram", "vram", "fan", "clock", "session",
] as const;
export type MetricId = (typeof METRICS)[number];

export const SHAPES = ["text", "pill", "ring", "bar", "graph", "gauge"] as const;
export type Shape = (typeof SHAPES)[number];

export type Anchor = "tl" | "tr" | "bl" | "br" | "tc" | "bc";
export type FontId = "inter" | "space" | "orbitron" | "pixel" | "mono";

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
  colorRule?: { stops: ColorStop[] };
}

export interface HudPiece {
  id: string;
  kind: "metric" | "text";
  metric?: MetricId;
  text?: string;
  shape: Shape;
  x: number;
  y: number;
  anchor: Anchor;
  group?: string;
  style: PieceStyle;
}

export interface HudLayout {
  id: string;
  name: string;
  mode: "stack" | "free";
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
