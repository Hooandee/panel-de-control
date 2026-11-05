import type { ColorStop, MetricId } from "./types";

const GREEN = "#4ade80";
const AMBER = "#fbbf24";
const RED = "#f87171";

export const PERFORMANCE: ColorStop[] = [{ at: 0, color: RED }, { at: 30, color: AMBER }, { at: 50, color: GREEN }];
export const HEAT: ColorStop[] = [{ at: 0, color: "#7dd3fc" }, { at: 75, color: AMBER }, { at: 88, color: RED }];
const FRAME: ColorStop[] = [{ at: 0, color: GREEN }, { at: 25, color: AMBER }, { at: 40, color: RED }];
const LOAD: ColorStop[] = [{ at: 0, color: GREEN }, { at: 70, color: AMBER }, { at: 90, color: RED }];
const CHARGE: ColorStop[] = [{ at: 0, color: RED }, { at: 15, color: AMBER }, { at: 30, color: GREEN }];

/** Value colors a piece gets when «color by value» is switched on. */
export function defaultColorRule(metric: MetricId): { stops: ColorStop[] } {
  const stops = metric === "fps" || metric === "low1" ? PERFORMANCE
    : metric === "frametime" ? FRAME
    : metric === "cpu_temp" || metric === "gpu_temp" ? HEAT
    : metric === "battery" ? CHARGE
    : LOAD;
  return { stops: stops.map((stop) => ({ ...stop })) };
}
