import { describe, expect, it } from "vitest";

import { drawGraph, refsOf } from "./graphDraw";

function recorder() {
  const curves: number[][] = [];
  const texts: string[] = [];
  const gradient = { addColorStop: () => undefined };
  const context = new Proxy({} as Record<string, unknown>, {
    get: (_, name) => {
      if (name === "bezierCurveTo") return (...args: number[]) => curves.push(args);
      if (name === "fillText") return (text: string) => texts.push(text);
      if (name === "createLinearGradient") return () => gradient;
      return () => undefined;
    },
    set: () => true,
  }) as unknown as CanvasRenderingContext2D;
  return { context, curves, texts };
}

const look = { color: "#fff", base: "#fff", font: "sans-serif", ratio: 1.5, fontPx: 10, graticule: false, refs: refsOf("frametime"), top: 40 };

describe("graph drawing", () => {
  it("never draws the curve above or below the samples, so a hitch keeps its height", () => {
    const { context, curves } = recorder();
    const points = [16, 16, 16, 55, 16, 16, 16];
    drawGraph(context, 300, 90, points, { ...look, top: 66 });
    // Control points of the monotone cubic stay between the two samples they join: nothing overshoots the spike.
    const yOf = (value: number) => 89 - Math.ceil(Math.max(2, Math.round(2.4)) * 1.5) - (value / 66) * (89 - 2 * Math.ceil(Math.max(2, Math.round(2.4)) * 1.5));
    const spike = yOf(55);
    for (const [, c1y, , c2y] of curves.slice(0, 6)) {
      expect(Math.min(c1y, c2y)).toBeGreaterThanOrEqual(spike - 0.001);
    }
  });

  it("labels both frame budgets when they fit and skips the ones above the scale", () => {
    const wide = recorder();
    drawGraph(wide.context, 300, 90, [16, 17, 16], look);
    expect(wide.texts).toEqual(["16.7", "33.3"]);
    const low = recorder();
    drawGraph(low.context, 300, 90, [16, 17, 16], { ...look, top: 20 });
    expect(low.texts).toEqual(["16.7"]);
  });

  it("has budget lines for fps but none for a load", () => {
    expect(refsOf("fps").map((ref) => ref.label)).toEqual(["30", "60"]);
    expect(refsOf("cpu_load")).toEqual([]);
  });
});
