import { describe, expect, it } from "vitest";

import { snapBox } from "./snap";

const box = (left: number, top: number, width = 0.1, height = 0.05) => ({ left, top, width, height });

describe("piece magnet", () => {
  it("pulls a nearby edge onto the screen margin", () => {
    const snap = snapBox(box(0.033, 0.3), [], 0.015);
    expect(snap.dx).toBeCloseTo(-0.008);
    expect(snap.guides.x).toEqual([0.025]);
  });

  it("centres on the screen middle", () => {
    const snap = snapBox(box(0.44, 0.6), [], 0.015);
    expect(snap.dx).toBeCloseTo(0.01);
    expect(snap.guides.x).toEqual([0.5]);
  });

  it("lines up with another piece", () => {
    const snap = snapBox(box(0.3, 0.208), [box(0.6, 0.2)], 0.015);
    expect(snap.dy).toBeCloseTo(-0.008);
    expect(snap.guides.y).toEqual([0.2]);
  });

  it("leaves the piece alone when nothing is close", () => {
    expect(snapBox(box(0.3, 0.3), [box(0.7, 0.7)])).toEqual({ dx: 0, dy: 0, guides: { x: [], y: [] } });
  });

  it("lets a piece stand a small gap away from another instead of pulling it flush", () => {
    // 0.01 below a piece that ends at 0.25: closer than the old 1.5 % pull, far from any line at a few pixels.
    expect(snapBox(box(0.3, 0.26), [box(0.3, 0.2)]).dy).toBe(0);
  });

  it("repeats the gap its neighbours keep", () => {
    // Two pills 0.012 apart; a third dropped near that gap under the second takes it exactly.
    const snap = snapBox(box(0.3, 0.3245), [box(0.3, 0.2), box(0.3, 0.262)]);
    expect(snap.dy).toBeCloseTo(-0.0005);
    expect(snap.guides.y[0]).toBeCloseTo(0.324);
  });

  it("takes a threshold per axis", () => {
    expect(snapBox(box(0.033, 0.3), [], { x: 0.01, y: 0.001 }).dx).toBeCloseTo(-0.008);
    expect(snapBox(box(0.033, 0.3), [], { x: 0.001, y: 0.01 }).dx).toBe(0);
  });
});
