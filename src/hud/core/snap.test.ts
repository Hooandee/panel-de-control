import { describe, expect, it } from "vitest";

import { snapBox } from "./snap";

const box = (left: number, top: number, width = 0.1, height = 0.05) => ({ left, top, width, height });

describe("piece magnet", () => {
  it("pulls a nearby edge onto the screen margin", () => {
    const snap = snapBox(box(0.033, 0.3), []);
    expect(snap.dx).toBeCloseTo(-0.008);
    expect(snap.guides.x).toEqual([0.025]);
  });

  it("centres on the screen middle", () => {
    const snap = snapBox(box(0.44, 0.6), []);
    expect(snap.dx).toBeCloseTo(0.01);
    expect(snap.guides.x).toEqual([0.5]);
  });

  it("lines up with another piece", () => {
    const snap = snapBox(box(0.3, 0.208), [box(0.6, 0.2)]);
    expect(snap.dy).toBeCloseTo(-0.008);
    expect(snap.guides.y).toEqual([0.2]);
  });

  it("leaves the piece alone when nothing is close", () => {
    expect(snapBox(box(0.3, 0.3), [box(0.7, 0.7)])).toEqual({ dx: 0, dy: 0, guides: { x: [], y: [] } });
  });
});
