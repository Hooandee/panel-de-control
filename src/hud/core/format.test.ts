import { describe, expect, it } from "vitest";

import { defaultColorRule, ruleFor, ruleKind } from "./colorRules";
import { colorFor, formatValue, graphTop, rangeOf } from "./format";
import type { PieceStyle } from "./types";

const base: PieceStyle = { font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true };

describe("overlay value formatting", () => {
  it("never invents a number", () => {
    expect(formatValue("fps", null, "es")).toEqual({ text: "—", unit: "FPS" });
    expect(formatValue("cpu_temp", null, "es").text).toBe("—");
  });

  it("rounds per metric and keeps units", () => {
    expect(formatValue("fps", 59.6, "es")).toEqual({ text: "60", unit: "FPS" });
    expect(formatValue("frametime", 16.666, "es")).toEqual({ text: "16,7", unit: "ms" });
    expect(formatValue("frametime", 16.666, "en").text).toBe("16.7");
    expect(formatValue("gpu_temp", 71.4, "es")).toEqual({ text: "71", unit: "°C" });
    expect(formatValue("ram", 9.13, "en")).toEqual({ text: "9.1", unit: "GB" });
    expect(formatValue("battery_time", 6120, "es")).toEqual({ text: "1:42", unit: "h" });
    expect(formatValue("session", 754, "es")).toEqual({ text: "12:34", unit: "" });
    expect(formatValue("playtime", 45 * 60 + 30, "es")).toEqual({ text: "45", unit: "min" });
    expect(formatValue("playtime", 735 * 60 + 90, "es")).toEqual({ text: "12,2", unit: "h" });
    expect(formatValue("playtime", 150 * 3600 + 3599, "es")).toEqual({ text: "150", unit: "h" });
  });

  it("picks the color of the last stop reached", () => {
    const style = { ...base, colorRule: { stops: [{ at: 0, color: "#ef4444" }, { at: 30, color: "#f59e0b" }, { at: 55, color: "#4ade80" }] } };
    expect(colorFor(style, 40)).toBe("#f59e0b");
    expect(colorFor(style, 90)).toBe("#4ade80");
    expect(colorFor(style, -5)).toBe("#ef4444");
    expect(colorFor(style, null)).toBe("#ffffff");
    expect(colorFor(base, 40)).toBe("#ffffff");
  });

  it.each(["heat", "performance"] as const)("keeps %s colors within the battery temperature scale", (kind) => {
    const colorRule = ruleFor(kind, "battery_temp");
    const style = { ...base, colorRule };
    expect(ruleKind(colorRule)).toBe(kind);
    expect(colorFor(style, 30)).not.toBe(colorFor(style, rangeOf("battery_temp")[1]));
  });

  it("gives every metric a drawable range", () => {
    expect(rangeOf("cpu_load")).toEqual([0, 100]);
    expect(rangeOf("fps")[1]).toBeGreaterThan(0);
  });

  it("scales graphs so a steady line sits low and the 33.3 ms budget fits and spikes still fit", () => {
    expect(graphTop("frametime", [16.7, 16.7, 16.7])).toBe(40);
    expect(graphTop("frametime", [16.7, 50])).toBe(60);
    expect(graphTop("fps", [60, 60])).toBe(120);
    expect(graphTop("cpu_temp", [60])).toBe(100);
    expect(graphTop("power", [])).toBe(40);
  });
});

describe("performance color rule", () => {
  const style = { ...base, colorRule: defaultColorRule("fps") } as PieceStyle;
  it("keeps a 30 fps cap out of the red", () => {
    expect(colorFor(style, 30)).toBe("#fbbf24");
    expect(colorFor(style, 29.4)).toBe("#fbbf24");
  });
  it("is red below 20 and green from 45", () => {
    expect(colorFor(style, 19)).toBe("#f87171");
    expect(colorFor(style, 45)).toBe("#4ade80");
  });
});
