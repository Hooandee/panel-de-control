import { describe, expect, it } from "vitest";

import { DEFAULT_GALLERY, GALLERY, GALLERY_IDS, resolveLayout } from "./gallery";
import { groupsOf } from "./groups";
import { METRICS, SHAPES } from "./types";

const SAFE = 0.025;

describe("built-in designs", () => {
  it("are built only from editor pieces", () => {
    for (const id of GALLERY_IDS) {
      const layout = GALLERY[id];
      expect(layout.id).toBe(`gallery:${id}`);
      expect(layout.pieces.length).toBeGreaterThan(0);
      expect(layout.pieces.length).toBeLessThanOrEqual(40);
      for (const piece of layout.pieces) {
        expect(SHAPES).toContain(piece.shape);
        if (piece.kind === "metric") expect(METRICS).toContain(piece.metric);
        expect(piece.style.size).toBeGreaterThanOrEqual(1);
        expect(piece.style.size).toBeLessThanOrEqual(20);
      }
      expect(new Set(layout.pieces.map((p) => p.id)).size).toBe(layout.pieces.length);
    }
  });

  it("are the six approved ones, and the first is the default", () => {
    expect([...GALLERY_IDS]).toEqual(["margen", "cabina", "boxes", "fosforo", "tacometro", "osciloscopio"]);
    expect(DEFAULT_GALLERY).toBe("margen");
    expect(GALLERY[DEFAULT_GALLERY]).toBeDefined();
  });

  it("start inside the safe margins and away from the middle of the screen", () => {
    for (const id of GALLERY_IDS) {
      for (const group of groupsOf(GALLERY[id])) {
        expect(group.x).toBeGreaterThanOrEqual(SAFE);
        expect(group.x).toBeLessThanOrEqual(1 - SAFE);
        expect(group.y).toBeGreaterThanOrEqual(SAFE);
        expect(group.y).toBeLessThanOrEqual(1 - SAFE);
        const centred = Math.abs(group.x - 0.5) < 0.2 && Math.abs(group.y - 0.5) < 0.2;
        expect(centred).toBe(false);
      }
    }
  });

  it("keep their colors in the design data: every piece reads from its own palette", () => {
    for (const id of GALLERY_IDS) {
      for (const piece of GALLERY[id].pieces) {
        for (const color of [piece.style.color, piece.style.bg, piece.style.border, piece.style.accent, piece.style.tag]) {
          if (color) expect(color).toMatch(/^#[0-9a-f]{6}([0-9a-f]{2})?$/);
        }
      }
    }
  });

  it("gives each design its memorable element", () => {
    const shapes = (id: (typeof GALLERY_IDS)[number]) => GALLERY[id].pieces.map((piece) => piece.shape);
    expect(shapes("cabina")).toContain("tape");
    expect(shapes("fosforo")).toContain("blocks");
    expect(shapes("tacometro")).toContain("dial");
    expect(GALLERY.boxes.pieces.every((piece) => piece.style.skew === -12)).toBe(true);
    expect(GALLERY.osciloscopio.pieces.some((piece) => piece.style.grid === "graticule")).toBe(true);
    expect(GALLERY.margen.pieces[0].style.colorRule).toBeDefined();
    expect(GALLERY.margen.pieces.slice(1).every((piece) => !piece.style.colorRule)).toBe(true);
  });

  it("resolves the active design and falls back to the default for unknown or removed ids", () => {
    const own = { id: "mine", name: "Mío", mode: "free" as const, pieces: [] };
    const settings = { version: 1 as const, enabled: true, mode: "v2" as const, rateHz: 2, layouts: { mine: own } };
    expect(resolveLayout({ ...settings, active: "gallery:cabina" })).toBe(GALLERY.cabina);
    expect(resolveLayout({ ...settings, active: "mine" })).toBe(own);
    expect(resolveLayout({ ...settings, active: "ghost" })).toBe(GALLERY.margen);
    expect(resolveLayout({ ...settings, active: "gallery:cristal" })).toBe(GALLERY.margen);
  });
});

describe("Fósforo", () => {
  it("is a dark glass plate with labels brighter than the values' glow", () => {
    for (const piece of GALLERY.fosforo.pieces) {
      expect(piece.style.shadow).toBe("glow");
      const alpha = parseInt(piece.style.bg!.slice(7, 9), 16) / 255;
      expect(alpha).toBeGreaterThanOrEqual(0.9);
      expect(piece.style.accent).toBeDefined();
      expect(piece.style.accent).not.toBe(piece.style.color);
    }
  });
});

describe("Tacómetro", () => {
  const shown = (caps: Parameters<typeof groupsOf>[1]) => groupsOf(GALLERY.tacometro, caps).flatMap((g) => g.pieces.map((p) => p.metric));

  it("with every sensor draws temperature, FPS and battery", () => {
    expect(shown({})).toEqual(["cpu_temp", "fps", "battery"]);
  });

  it("without a battery the right dial reads GPU temperature", () => {
    expect(shown({ battery: false })).toEqual(["cpu_temp", "fps", "gpu_temp"]);
  });

  it("without a battery or GPU temperature only the central dial stays, so it remains symmetric", () => {
    expect(shown({ battery: false, gpu_temp: false })).toEqual(["fps"]);
  });
});
