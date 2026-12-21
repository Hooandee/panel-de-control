import type { Capabilities, HudSnapshot, MetricId } from "./types";

const VALUES: Record<MetricId, number> = {
  battery_compact: 68, fps_per_watt: 3.3, margin_30: 16.6, margin_40: 8.3, margin_60: 0,
  fps: 60, low1: 52, frametime: 16.7, cpu_load: 42, gpu_load: 88, cpu_temp: 64, gpu_temp: 71, battery_temp: 34, tdp: 15,
  power: 14.2, battery: 68, battery_time: 6120, battery_power: 18.3, ram: 9.1, vram: 2, fan: 3200, clock: 0, date: 0, session: 754, playtime: 44_820, fg_mult: 2, fg_base: 30,
};

const WAVE = [16.6, 16.8, 16.5, 16.7, 17.1, 16.6, 16.7, 24.8, 16.9, 16.6, 16.7, 16.5, 16.8, 16.6, 17.0, 16.7];

/** Example data for previews; metrics the machine cannot read stay empty so the preview never promises them. */
export function sampleSnapshot(capabilities: Capabilities): HudSnapshot {
  const values: HudSnapshot["values"] = {};
  for (const [metric, value] of Object.entries(VALUES) as [MetricId, number][]) {
    values[metric] = capabilities[metric] === false ? null : value;
  }
  const frames = capabilities.fps !== false;
  return {
    at: 0,
    appid: null,
    values,
    batteryDetail: { status: "Discharging", seconds: 6120 },
    framegen: { model: "LSFG 4.0" },
    series: { frametime: frames ? [...WAVE, ...WAVE] : [], fps: frames ? WAVE.map((ms) => 1000 / ms) : [] },
    sources: { fps: frames ? "gamescope" : "missing" },
  };
}
