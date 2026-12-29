import { SHAPES, type HudPiece, type MetricId, type Shape } from "./types";

export type MetricGroupId = "performance" | "temperature" | "power" | "system";

export const METRIC_GROUPS: { id: MetricGroupId; metrics: MetricId[] }[] = [
  { id: "performance", metrics: ["fps", "low1", "frametime", "margin_30", "margin_40", "margin_60", "fg_mult", "fg_base", "cpu_load", "gpu_load"] },
  { id: "temperature", metrics: ["cpu_temp", "gpu_temp", "battery_temp", "fan"] },
  { id: "power", metrics: ["tdp", "power", "battery", "battery_time", "battery_power", "battery_compact", "fps_per_watt"] },
  { id: "system", metrics: ["ram", "vram", "clock", "date", "session", "playtime"] },
];

/** The shape a metric is first added with: the one that reads best for it. */
export const FIRST_SHAPE: Partial<Record<MetricId, Shape>> = {
  battery_compact: "pill", fps_per_watt: "pill", margin_30: "pill", margin_40: "pill", margin_60: "pill",
  fps: "pill", fg_mult: "pill", fg_base: "pill", frametime: "graph", cpu_temp: "ring", gpu_temp: "ring", battery_temp: "ring", cpu_load: "bar", gpu_load: "bar", battery: "ring",
};

/** A text piece has no value to draw, and the generator piece reads as words ("LSFG 4.0 ×2"): both only take the two text shapes. */
export const shapesFor = (piece: Pick<HudPiece, "kind" | "metric">): readonly Shape[] => (piece.kind === "metric" && piece.metric !== "fg_mult" ? SHAPES : ["text", "pill"]);
