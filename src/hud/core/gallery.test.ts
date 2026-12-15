import { describe, expect, it } from "vitest";

import { DEFAULT_GALLERY, EXPERIENCE_IDS, GALLERY, GALLERY_IDS, STYLE_IDS, galleryIdOf, successorOf } from "./gallery";
import { resolveLayout } from "./restyle";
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

  it("are the approved ones, and the discreet one is the default", () => {
    expect([...EXPERIENCE_IDS]).toEqual(["esencial", "fluidez", "estado", "marcador", "discreto", "termico", "analisis", "cuadro", "linea", "autonomia", "sesion"]);
    expect(GALLERY.autonomia.pieces.map(p => p.metric)).toEqual(["battery_compact", "battery_power"]);
    expect(GALLERY_IDS.slice(0, EXPERIENCE_IDS.length)).toEqual([...EXPERIENCE_IDS]);
    expect(STYLE_IDS).toHaveLength(GALLERY_IDS.length - EXPERIENCE_IDS.length);
    expect([...GALLERY_IDS]).toEqual([...EXPERIENCE_IDS,
      "nitido", "punto", "cinta", "cristal", "arena", "salpicadero", "sector", "horizonte", "traza", "fosforo", "neon", "orbita",
      "nixie", "segmentos", "hifi", "estudio", "tactico", "mecha", "bolsillo", "suizo", "gala", "caramelo", "revista", "holo",
      "letrero", "synthwave", "visor", "radar", "vintage", "retro", "vapor", "lofi", "cupertino", "material",
    ]);
    expect(DEFAULT_GALLERY).toBe("nitido");
    expect(GALLERY[DEFAULT_GALLERY].pieces.every((piece) => !piece.style.bg)).toBe(true);
  });

  it("send every retired id to a template that exists", () => {
    for (const old of ["margen", "cabina", "boxes", "tacometro", "osciloscopio"]) expect(GALLERY_IDS).toContain(successorOf(old));
    expect(successorOf("constructor")).toBeUndefined();
    expect(galleryIdOf("gallery:cabina")).toBe("horizonte");
    expect(galleryIdOf("gallery:ghost")).toBeNull();
    expect(galleryIdOf("mine-1")).toBeNull();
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

  it("keep something on screen, and their balance, on a machine without battery or TDP", () => {
    const desktop = { battery: false, battery_time: false, battery_power: false, battery_compact: false, tdp: false, power: false };
    for (const id of GALLERY_IDS) {
      const drawn = groupsOf(GALLERY[id], desktop).flatMap((group) => group.pieces);
      expect(drawn.length, id).toBeGreaterThanOrEqual(Math.min(2, GALLERY[id].pieces.length));
      expect(drawn.some((piece) => piece.metric === "battery" || piece.metric === "tdp"), id).toBe(false);
    }
    // The score bug keeps two cells either side of FPS.
    const bug = groupsOf(GALLERY.arena, desktop)[0].pieces.map((piece) => piece.metric);
    expect(bug.indexOf("fps")).toBe(2);
    expect(bug).toHaveLength(5);
  });

  it("resolves the active design and falls back to the default for unknown or removed ids", () => {
    const own = { id: "mine", name: "Mío", mode: "free" as const, pieces: [] };
    const settings = { version: 1 as const, enabled: true, mode: "v2" as const, rateHz: 2, layouts: { mine: own } };
    expect(resolveLayout({ ...settings, active: "gallery:cristal" })).toBe(GALLERY.cristal);
    expect(resolveLayout({ ...settings, active: "gallery:cabina" })).toBe(GALLERY.horizonte);
    expect(resolveLayout({ ...settings, active: "mine" })).toBe(own);
    expect(resolveLayout({ ...settings, active: "ghost" })).toBe(GALLERY.nitido);
    expect(resolveLayout({ ...settings, active: "gallery:vidriera" })).toBe(GALLERY.nitido);
    const dressed = resolveLayout({ ...settings, active: "gallery:fluidez", skin: "neon" });
    expect(dressed.pieces.map((piece) => [piece.metric, piece.shape, piece.x, piece.y])).toEqual(GALLERY.fluidez.pieces.map((piece) => [piece.metric, piece.shape, piece.x, piece.y]));
    expect(dressed.pieces[0].style.font).toBe(GALLERY.neon.pieces[0].style.font);
    expect(resolveLayout({ ...settings, active: "mine", skin: "neon" })).toBe(own);
  });
});

describe("Salpicadero", () => {
  const shown = (caps: Parameters<typeof groupsOf>[1]) => groupsOf(GALLERY.salpicadero, caps).flatMap((g) => g.pieces.map((p) => p.metric));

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

describe("resolveLayout with inherited names", () => {
  it("does not take Object.prototype names for a design id", () => {
    const base = { version: 1 as const, enabled: true, mode: "v2" as const, rateHz: 2, layouts: {} };
    for (const active of ["toString", "constructor", "__proto__"]) expect(resolveLayout({ ...base, active })).toBe(GALLERY[DEFAULT_GALLERY]);
  });
});
