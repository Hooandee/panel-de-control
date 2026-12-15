import { rangeOf } from "./format";
import { cloneColorRule } from "./groups";
import { isFrameMargin, type ColorStop, type MetricId } from "./types";

const GREEN = "#4ade80";
const AMBER = "#fbbf24";
const RED = "#f87171";

export const PERFORMANCE: ColorStop[] = [{ at: 0, color: RED }, { at: 20, color: AMBER }, { at: 45, color: GREEN }];
export const HEAT: ColorStop[] = [{ at: 0, color: "#7dd3fc" }, { at: 75, color: AMBER }, { at: 88, color: RED }];
const FRAME: ColorStop[] = [{ at: 0, color: GREEN }, { at: 25, color: AMBER }, { at: 40, color: RED }];
const LOAD: ColorStop[] = [{ at: 0, color: GREEN }, { at: 70, color: AMBER }, { at: 90, color: RED }];
const CHARGE: ColorStop[] = [{ at: 0, color: RED }, { at: 15, color: AMBER }, { at: 30, color: GREEN }];

const batteryScale = rangeOf("battery_temp")[1] / 100;
const batteryStops = (stops: ColorStop[]) => stops.map(({ at, color }) => ({ at: Math.round(at * batteryScale), color }));
const BATTERY_HEAT = batteryStops(HEAT);
const BATTERY_LOAD = batteryStops(LOAD);

/** Value colors a piece gets when «color by value» is switched on. */
export function defaultColorRule(metric: MetricId): { stops: ColorStop[] } {
  const stops = metric === "fps" || metric === "low1" ? PERFORMANCE
    : metric === "frametime" ? FRAME
    : metric === "battery_temp" ? BATTERY_HEAT
    : metric === "cpu_temp" || metric === "gpu_temp" ? HEAT
    : metric === "battery" || metric === "battery_compact" ? CHARGE
    : isFrameMargin(metric) ? [{ at: -100, color: RED }, { at: 0, color: GREEN }]
    : LOAD;
  return cloneColorRule({ stops });
}

export type RuleKind = "off" | "performance" | "heat";

const THERMAL: ReadonlySet<MetricId> = new Set(["cpu_temp", "gpu_temp"]);
const sameStops = (a: ColorStop[], b: ColorStop[]) => a.length === b.length && a.every((stop, i) => stop.at === b[i].at && stop.color === b[i].color);

/** Which of the three choices a piece's value colors amount to. */
export function ruleKind(rule: { stops: ColorStop[] } | undefined): RuleKind {
  if (!rule) return "off";
  return sameStops(rule.stops, HEAT) || sameStops(rule.stops, BATTERY_HEAT) ? "heat" : "performance";
}

/** «Performance» fits the metric (red is bad for FPS, red is hot for a load); temperatures use the load scale there, since «Heat» is their own. */
export function ruleFor(kind: RuleKind, metric: MetricId): { stops: ColorStop[] } | undefined {
  if (kind === "off") return undefined;
  if (metric === "battery_temp") return cloneColorRule({ stops: kind === "heat" ? BATTERY_HEAT : BATTERY_LOAD });
  if (kind === "heat") return cloneColorRule({ stops: HEAT });
  return defaultColorRule(THERMAL.has(metric) ? "cpu_load" : metric);
}
