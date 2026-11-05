import { describe, expect, it } from "vitest";

import { GALLERY, GALLERY_IDS, resolveLayout } from "./gallery";
import { METRICS, SHAPES } from "./types";

describe("built-in designs", () => {
  it("are built only from editor pieces", () => {
    for (const id of GALLERY_IDS) {
      const layout = GALLERY[id];
      expect(layout.pieces.length).toBeGreaterThan(0);
      for (const piece of layout.pieces) {
        expect(SHAPES).toContain(piece.shape);
        if (piece.kind === "metric") expect(METRICS).toContain(piece.metric);
        expect(piece.x).toBeGreaterThanOrEqual(0);
        expect(piece.x).toBeLessThanOrEqual(1);
        expect(piece.style.size).toBeGreaterThanOrEqual(1);
        expect(piece.style.size).toBeLessThanOrEqual(20);
      }
      expect(new Set(layout.pieces.map((p) => p.id)).size).toBe(layout.pieces.length);
    }
  });

  it("are the four approved ones", () => {
    expect([...GALLERY_IDS]).toEqual(["cristal", "arcade", "minimo", "telemetria"]);
  });

  it("resolves the active design and falls back to cristal", () => {
    const own = { id: "mine", name: "Mío", mode: "free" as const, pieces: [] };
    const settings = { version: 1 as const, enabled: true, mode: "v2" as const, rateHz: 2, layouts: { mine: own } };
    expect(resolveLayout({ ...settings, active: "gallery:arcade" })).toBe(GALLERY.arcade);
    expect(resolveLayout({ ...settings, active: "mine" })).toBe(own);
    expect(resolveLayout({ ...settings, active: "ghost" })).toBe(GALLERY.cristal);
  });
});
