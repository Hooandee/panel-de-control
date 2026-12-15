import { sampleSnapshot } from "./sample";
import type { Capabilities, HudSnapshot, MetricId } from "./types";

export interface SampleSource {
  latest(): HudSnapshot | null;
  subscribe(listener: (snapshot: HudSnapshot) => void): () => void;
}

const HISTORY = 60;
const SWING: Partial<Record<MetricId, [number, number]>> = {
  fps: [6, 0.35], low1: [5, 0.3], cpu_load: [18, 0.25], gpu_load: [8, 0.3], cpu_temp: [4, 0.07], gpu_temp: [4, 0.06], battery_temp: [1, 0.03],
  power: [2.5, 0.3], tdp: [0, 0], ram: [0.4, 0.05], vram: [0.2, 0.05], fan: [300, 0.08], battery: [0, 0],
};

/** Frame time in ms at a given tick: a steady rhythm with a hitch now and then, so graphs and tapes have something to show. */
const frameTime = (tick: number): number => 16.7 + 1.4 * Math.sin(tick * 0.55) + 0.6 * Math.sin(tick * 1.9) + (tick % 29 === 0 ? 9 : 0);

/** A believable reading of the machine at `tick`; metrics it cannot read stay empty. */
export function animatedSample(capabilities: Capabilities, tick: number): HudSnapshot {
  const base = sampleSnapshot(capabilities);
  const values = { ...base.values };
  for (const [metric, [amount, speed]] of Object.entries(SWING) as [MetricId, [number, number]][]) {
    const value = values[metric];
    if (typeof value === "number") values[metric] = Math.round((value + amount * Math.sin(tick * speed + metric.length)) * 10) / 10;
  }
  const frames = capabilities.fps !== false;
  const times = Array.from({ length: HISTORY }, (_, index) => frameTime(tick - HISTORY + 1 + index));
  if (frames) {
    values.frametime = Math.round(times[times.length - 1] * 10) / 10;
    values.fps = Math.round(1000 / times[times.length - 1]);
    if (values.fps_per_watt != null && values.battery_power) values.fps_per_watt = values.fps / values.battery_power;
    for (const target of [30, 40, 60] as const) {
      const metric = `margin_${target}` as const;
      if (values[metric] != null) values[metric] = 1000 / target - values.frametime;
    }
  }
  return {
    ...base,
    at: tick,
    values,
    series: { frametime: frames ? times : [], fps: frames ? times.map((ms) => 1000 / ms) : [] },
  };
}

/** Example data that keeps moving, pushed to the pieces without React ever rendering; it only runs while something listens. */
export function createSampleSource(capabilities: Capabilities, intervalMs = 250): SampleSource {
  const listeners = new Set<(snapshot: HudSnapshot) => void>();
  let tick = 0;
  let timer: ReturnType<typeof setInterval> | null = null;
  let current = animatedSample(capabilities, tick);
  return {
    latest: () => current,
    subscribe(listener) {
      listeners.add(listener);
      if (!timer) {
        timer = setInterval(() => {
          tick += 1;
          current = animatedSample(capabilities, tick);
          for (const callback of listeners) callback(current);
        }, intervalMs);
      }
      return () => {
        listeners.delete(listener);
        if (!listeners.size && timer) {
          clearInterval(timer);
          timer = null;
        }
      };
    },
  };
}
