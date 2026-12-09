import type { MetricId, PieceStyle } from "./types";

export const DASH = "—";

const UNITS: Record<MetricId, string> = {
  fps: "FPS", low1: "FPS", frametime: "ms", cpu_load: "%", gpu_load: "%", cpu_temp: "°C", gpu_temp: "°C",
  tdp: "W", power: "W", battery: "%", battery_time: "h", ram: "GB", vram: "GB", fan: "RPM", clock: "", date: "", session: "",
};

export const LABELS: Record<MetricId, string> = {
  fps: "", low1: "1%", frametime: "", cpu_load: "CPU", gpu_load: "GPU", cpu_temp: "CPU", gpu_temp: "GPU",
  tdp: "TDP", power: "PWR", battery: "BAT", battery_time: "BAT", ram: "RAM", vram: "VRAM", fan: "FAN", clock: "", date: "", session: "",
};

const RANGES: Record<MetricId, [number, number]> = {
  fps: [0, 120], low1: [0, 120], frametime: [0, 50], cpu_load: [0, 100], gpu_load: [0, 100],
  cpu_temp: [30, 100], gpu_temp: [30, 100], tdp: [0, 30], power: [0, 40], battery: [0, 100],
  battery_time: [0, 6 * 3600], ram: [0, 16], vram: [0, 8], fan: [0, 6000], clock: [0, 1], date: [0, 1], session: [0, 1],
};

const DECIMALS: Partial<Record<MetricId, number>> = { frametime: 1, ram: 1, vram: 1 };

function clock(totalSeconds: number, withHours: boolean): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  return withHours ? `${hours}:${String(minutes).padStart(2, "0")}` : hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`
    : `${minutes}:${String(rest).padStart(2, "0")}`;
}

export function formatValue(metric: MetricId, value: number | null | undefined, locale: string): { text: string; unit: string } {
  const unit = UNITS[metric];
  if (value === null || value === undefined || !Number.isFinite(value)) return { text: DASH, unit };
  if (metric === "battery_time") return { text: clock(value, true), unit };
  if (metric === "session") return { text: clock(value, false), unit };
  const digits = DECIMALS[metric] ?? 0;
  const text = new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false }).format(value);
  return { text, unit };
}

export function colorFor(style: PieceStyle, value: number | null | undefined): string {
  const stops = style.colorRule?.stops;
  if (!stops?.length || value === null || value === undefined) return style.color;
  let color = stops[0].color;
  for (const stop of stops) if (value >= stop.at) color = stop.color;
  return color;
}

export function rangeOf(metric: MetricId): [number, number] {
  return RANGES[metric];
}

export function fraction(metric: MetricId, value: number | null | undefined): number {
  if (value === null || value === undefined || !Number.isFinite(value)) return 0;
  const [low, high] = RANGES[metric];
  return Math.min(1, Math.max(0, (value - low) / (high - low)));
}

/** Past two 60 FPS frames, so the 33.3 ms budget line sits inside the plot and a steady 16.7 ms trace stays in its lower half. */
const FRAMETIME_FLOOR = 40;

export function graphTop(metric: MetricId, points: number[]): number {
  const base = metric === "frametime" ? FRAMETIME_FLOOR : RANGES[metric][1];
  const peak = points.length ? Math.max(...points) * 1.2 : 0;
  return Math.max(base, peak);
}
