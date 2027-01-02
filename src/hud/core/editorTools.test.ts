import { describe, expect, it, vi, afterEach } from "vitest";

import { addPiece, setLabel, setMetric, setScrim } from "./editor";
import { EXPERIENCE_IDS, GALLERY, GALLERY_IDS, STYLE_IDS } from "./gallery";
import { groupsOf, metricsOf } from "./groups";
import { canMoveLayer, moveLayer, selectionAfterRemoval, setHidden, stepSelection } from "./layers";
import { PALETTE, TEMPLATE_PALETTES, withAlpha } from "./palettes";
import { QUICK_SIZES, nextQuickSize, resizeSize, scaleSizes } from "./resize";
import { applyTemplateStyle, replaceWithTemplate } from "./restyle";
import { animatedSample, createSampleSource } from "./sampleStream";
import { SHARE_PREFIX, decodeLayout, encodeLayout } from "./share";
import type { HudLayout } from "./types";

const stack = (): HudLayout => ({ ...structuredClone(GALLERY.nitido), id: "mine-1", name: "Mío" });
const free = (): HudLayout => ({ id: "f", name: "F", mode: "free", pieces: [] });

afterEach(() => vi.useRealTimers());

describe("resize", () => {
  it("grows and shrinks in proportion to the drawn box and stays in range", () => {
    expect(resizeSize(3, { width: 100, height: 40 }, { dx: 100, dy: 40 })).toBe(6);
    expect(resizeSize(3, { width: 100, height: 40 }, { dx: -50, dy: -20 })).toBe(1.5);
    expect(resizeSize(3, { width: 100, height: 40 }, { dx: -5000, dy: -5000 })).toBe(1);
    expect(resizeSize(15, { width: 10, height: 10 }, { dx: 900, dy: 900 })).toBe(20);
    expect(resizeSize(3, { width: 0, height: 0 }, { dx: 9, dy: 9 })).toBe(3);
  });

  it("walks the quick sizes and wraps", () => {
    expect(nextQuickSize(1)).toBe(QUICK_SIZES[0]);
    expect(nextQuickSize(2.4)).toBe(3);
    expect(nextQuickSize(5.5)).toBe(QUICK_SIZES[0]);
  });

  it("scales every piece at once", () => {
    const scaled = scaleSizes(stack(), 1.5);
    expect(scaled.pieces[1].style.size).toBe(3.8);
    expect(scaleSizes(stack(), 100).pieces.every((p) => p.style.size === 20)).toBe(true);
  });
});

describe("layers", () => {
  it("moves a free piece along the list and refuses at the ends", () => {
    let layout = free();
    for (const metric of ["fps", "low1", "frametime"] as const) layout = addPiece(layout, { kind: "metric", metric }).layout;
    const ids = layout.pieces.map((p) => p.id);
    expect(moveLayer(layout, ids[0], 1).pieces.map((p) => p.id)).toEqual([ids[1], ids[0], ids[2]]);
    expect(canMoveLayer(layout, ids[0], -1)).toBe(false);
    expect(canMoveLayer(layout, ids[2], 1)).toBe(false);
  });

  it("reorders stacked pieces inside their group", () => {
    const layout = stack();
    expect(moveLayer(layout, "fps", 1).pieces[0].id).toBe("low");
  });

  it("hides a piece without losing it, and the overlay skips it", () => {
    const hidden = setHidden(stack(), "cpu", true);
    expect(hidden.pieces.find((p) => p.id === "cpu")?.hidden).toBe(true);
    expect(groupsOf(hidden).flatMap((g) => g.pieces).some((p) => p.id === "cpu")).toBe(false);
    expect(metricsOf(hidden)).not.toContain("cpu_temp");
    expect(setHidden(hidden, "cpu", false).pieces.find((p) => p.id === "cpu")?.hidden).toBeUndefined();
  });

  it("steps through pieces with wrap and picks a neighbour after a removal", () => {
    const layout = stack();
    expect(stepSelection(layout, null, 1)).toBe("fps");
    expect(stepSelection(layout, null, -1)).toBe("bat");
    expect(stepSelection(layout, "bat", 1)).toBe("fps");
    expect(stepSelection(layout, "fps", -1)).toBe("bat");
    expect(stepSelection(free(), null, 1)).toBeNull();
    expect(selectionAfterRemoval(layout, "low")).toBe("frametime");
    expect(selectionAfterRemoval(layout, "bat")).toBe("gpu");
    expect(selectionAfterRemoval({ ...free(), pieces: [layout.pieces[0]] }, "fps")).toBeNull();
  });
});

describe("add next to the selection", () => {
  it("joins the group right after the selected stacked piece", () => {
    const { layout, id } = addPiece(stack(), { kind: "metric", metric: "ram" }, "low");
    expect(layout.pieces.map((p) => p.id).slice(0, 3)).toEqual(["fps", "low", id]);
    expect(layout.pieces[2].group).toBe("line");
  });

  it("lands beside a selected free piece and borrows its look", () => {
    const base = addPiece(free(), { kind: "metric", metric: "fps" }).layout;
    const piece = { ...base.pieces[0], x: 0.4, y: 0.3, style: { ...base.pieces[0].style, size: 5 } };
    const { layout } = addPiece({ ...base, pieces: [piece] }, { kind: "text", text: "Hi" }, "fps-1");
    expect(layout.pieces[1]).toMatchObject({ x: 0.4, y: 0.37 });
    expect(layout.pieces[1].style.size).toBe(5);
  });
});

describe("template style", () => {
  it("keeps a free tape at its chosen size when borrowing a different shape's look", () => {
    const layout = addPiece(free(), { kind: "metric", metric: "cpu_temp", shape: "tape" }).layout;
    const tape = layout.pieces[0];
    tape.y = 0.65;
    tape.style.size = 3;
    for (const id of ["esencial", "fosforo"] as const) {
      const styled = applyTemplateStyle(layout, id).pieces[0];
      expect(styled.style.size).toBe(3);
      expect(styled.y).toBe(0.65);
      expect(styled.style.font).toBe(GALLERY[id].pieces[0].style.font);
    }
  });

  it("restyles every piece and keeps metrics, shapes and positions", () => {
    const before = stack();
    const after = applyTemplateStyle(before, "horizonte");
    expect(after.pieces.map((p) => [p.id, p.metric, p.shape, p.x, p.y, p.group])).toEqual(before.pieces.map((p) => [p.id, p.metric, p.shape, p.x, p.y, p.group]));
    expect(after.pieces.every((p) => p.style.font === "b612")).toBe(true);
    expect(after.pieces[0].style.bg).toBe(GALLERY.horizonte.pieces[0].style.bg);
    expect(after.flow).toBe("column");
    expect(after.gap).toBe(0.4);
    expect(before.pieces[0].style.font).toBe("inter");
  });

  it("as a skin keeps the direction, and the spacing of a template that runs the other way", () => {
    const column = GALLERY.analisis;
    const dressed = applyTemplateStyle(column, "neon", { keepFlow: true });
    expect(GALLERY.neon.flow ?? "row").toBe("row");
    expect(dressed.flow).toBe("column");
    expect(dressed.gap).toBe(column.gap);
    expect(applyTemplateStyle(column, "tactico", { keepFlow: true }).gap).toBe(GALLERY.tactico.gap);
    expect(GALLERY.nixie.pieces.some((piece) => piece.style.labelAbove)).toBe(true);
    expect(applyTemplateStyle(column, "nixie", { keepFlow: true }).pieces.some((piece) => piece.style.labelAbove)).toBe(false);
    expect(applyTemplateStyle(GALLERY.marcador, "nixie", { keepFlow: true }).pieces.some((piece) => piece.style.labelAbove)).toBe(true);
  });

  it("leaves the slant and name tag of plates off bare text, and as a skin turns the figures into the style's plates", () => {
    const edited = applyTemplateStyle(GALLERY.linea, "synthwave");
    expect(GALLERY.synthwave.pieces.some((piece) => piece.style.skew)).toBe(true);
    expect(edited.pieces.every((piece) => piece.shape === "text" && !piece.style.skew && !piece.style.tag)).toBe(true);
    const arena = applyTemplateStyle(GALLERY.esencial, "arena");
    expect(arena.pieces[0].style.color).toBe("#ffffff");
    const skin = applyTemplateStyle(GALLERY.linea, "nixie", { keepFlow: true });
    expect(skin.pieces.every((piece) => piece.shape === "pill")).toBe(true);
    expect(skin.pieces.map((piece) => [piece.metric, piece.x, piece.y])).toEqual(GALLERY.linea.pieces.map((piece) => [piece.metric, piece.x, piece.y]));
    expect(applyTemplateStyle(GALLERY.linea, "nitido", { keepFlow: true }).pieces.every((piece) => piece.shape === "text")).toBe(true);
  });

  it("as a skin keeps every warning colour of the experience", () => {
    for (const experience of EXPERIENCE_IDS) {
      for (const style of STYLE_IDS) {
        const dressed = applyTemplateStyle(GALLERY[experience], style, { keepFlow: true });
        GALLERY[experience].pieces.forEach((piece, index) => {
          if (piece.style.colorRule) expect(dressed.pieces[index].style.colorRule?.stops.length, `${experience}+${style} ${piece.id}`).toBeGreaterThan(0);
        });
      }
    }
    const neon = applyTemplateStyle(GALLERY.esencial, "neon", { keepFlow: true }).pieces[0].style.colorRule!.stops;
    expect(neon.map((stop) => stop.at)).toEqual(GALLERY.esencial.pieces[0].style.colorRule!.stops.map((stop) => stop.at));
  });


  it("brings back the scrim only on the first piece of each group", () => {
    const after = applyTemplateStyle(applyTemplateStyle(stack(), "horizonte"), "nitido");
    expect(after.pieces.map((p) => !!p.style.scrim)).toEqual([true, false, false, false, false, false]);
    expect(applyTemplateStyle(stack(), "horizonte").pieces.some((p) => p.style.scrim)).toBe(false);
  });

  it("keeps a graph's grid only from a template that draws one", () => {
    const graph: HudLayout = { ...free(), pieces: [{ ...addPiece(free(), { kind: "metric", metric: "frametime", shape: "graph" }).layout.pieces[0] }] };
    expect(applyTemplateStyle(graph, "traza").pieces[0].style.grid).toBe("graticule");
    expect(applyTemplateStyle(graph, "fosforo").pieces[0].style.grid).toBeUndefined();
  });

  it("replaces the content with a template and keeps id and name", () => {
    const next = replaceWithTemplate(stack(), "traza");
    expect(next).toMatchObject({ id: "mine-1", name: "Mío", flow: "column" });
    expect(next.pieces).toEqual(GALLERY.traza.pieces);
    expect(next.pieces[0]).not.toBe(GALLERY.traza.pieces[0]);
  });
});

describe("share code", () => {
  it("round-trips a design, accents and all", () => {
    const layout = { ...stack(), name: "Ñandú ★" };
    const code = encodeLayout(layout);
    expect(code.startsWith(SHARE_PREFIX)).toBe(true);
    expect(code).toMatch(/^PDCHUD1:[A-Za-z0-9_-]+$/);
    const result = decodeLayout(`  ${code.slice(0, 20)}\n${code.slice(20)} `, "mine-9");
    expect(result.ok && result.layout).toMatchObject({ id: "mine-9", name: "Ñandú ★", mode: "stack", gap: 2.4 });
    expect(result.ok && result.layout.pieces).toEqual(layout.pieces);
  });

  it("explains why a code is refused", () => {
    const reason = (text: string) => { const r = decodeLayout(text, "x"); return r.ok ? "ok" : r.reason; };
    expect(reason("   ")).toBe("empty");
    expect(reason("hola")).toBe("format");
    expect(reason("PDCHUD2:abc")).toBe("version");
    expect(reason("PDCHUD1:@@@")).toBe("broken");
    expect(reason(`PDCHUD1:${btoa("[1,2]")}`)).toBe("broken");
    expect(reason(`PDCHUD1:${btoa(JSON.stringify({ name: "x", pieces: [] }))}`)).toBe("noPieces");
    expect(reason(`PDCHUD1:${"A".repeat(30000)}`)).toBe("tooBig");
  });

  it("cleans what it imports like the settings file does", () => {
    const dirty = { name: "x".repeat(99), mode: "stack", pieces: [{ id: "a", kind: "metric", metric: "fps", shape: "pill", x: 9, y: 0, style: { size: 99, color: "red" } }, { id: "b", kind: "metric", metric: "warp", shape: "pill" }] };
    const result = decodeLayout(`PDCHUD1:${btoa(JSON.stringify(dirty))}`, "x");
    expect(result.ok && result.layout.name).toHaveLength(40);
    expect(result.ok && result.layout.pieces).toHaveLength(1);
    expect(result.ok && result.layout.pieces[0]).toMatchObject({ x: 1, style: { size: 20, color: "#ffffff" } });
  });
});

describe("palettes and samples", () => {
  it("lifts the palette from the twelve templates", () => {
    expect(Object.keys(TEMPLATE_PALETTES)).toEqual([...GALLERY_IDS]);
    expect(PALETTE.length).toBeGreaterThan(8);
    expect(new Set(PALETTE).size).toBe(PALETTE.length);
    expect(PALETTE.every((c) => /^#[0-9a-f]{6}$/.test(c))).toBe(true);
    expect(withAlpha("#3df56b", 0.5)).toBe("#3df56b80");
  });

  it("moves the sample data and respects missing capabilities", () => {
    const a = animatedSample({}, 3);
    const b = animatedSample({}, 9);
    expect(a.values.fps).not.toBe(b.values.fps);
    expect(a.series.frametime).toHaveLength(60);
    expect(a.series.frametime).not.toEqual(b.series.frametime);
    const none = animatedSample({ fps: false, gpu_temp: false }, 3);
    expect(none.values.fps).toBeNull();
    expect(none.values.gpu_temp).toBeNull();
    expect(none.series.frametime).toEqual([]);
  });

  it("ticks only while someone listens", () => {
    vi.useFakeTimers();
    const source = createSampleSource({}, 100);
    const seen: number[] = [];
    vi.advanceTimersByTime(500);
    expect(seen).toEqual([]);
    const stop = source.subscribe((s) => seen.push(s.at));
    vi.advanceTimersByTime(350);
    expect(seen).toEqual([1, 2, 3]);
    stop();
    vi.advanceTimersByTime(500);
    expect(seen).toHaveLength(3);
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("piece details", () => {
  it("changing the metric drops what belonged to the old one", () => {
    const base = stack();
    const next = setMetric(setLabel(base, "fps", "Mi nombre"), "fps", "cpu_load");
    expect(next.pieces[0]).toMatchObject({ metric: "cpu_load", shape: "text" });
    expect(next.pieces[0].text).toBeUndefined();
    expect(next.pieces[0].style.colorRule).toBeUndefined();
    expect(base.pieces[0].style.colorRule).toBeDefined();
    expect(setMetric(base, "fps", "fps")).toBe(base);
  });

  it("does not substitute CPU load for a temperature chosen in the editor", () => {
    const changed = setMetric(GALLERY.estado, "power", "battery_temp");
    expect(metricsOf(changed, { battery_temp: false })).not.toContain("cpu_load");
    expect(metricsOf(GALLERY.estado, { power: false })).toContain("cpu_load");
  });

  it("names a metric or goes back to its own name", () => {
    const named = setLabel(stack(), "cpu", "Procesador");
    expect(named.pieces.find((p) => p.id === "cpu")?.text).toBe("Procesador");
    expect(setLabel(named, "cpu", "").pieces.find((p) => p.id === "cpu")?.text).toBeUndefined();
  });

  it("sets the scrim on the first piece of the group", () => {
    const base = applyTemplateStyle(stack(), "horizonte");
    const on = setScrim(base, "gpu", true);
    expect(on.pieces.map((p) => !!p.style.scrim)).toEqual([true, false, false, false, false, false, false].slice(0, base.pieces.length));
    expect(setScrim(on, "gpu", false).pieces.some((p) => p.style.scrim)).toBe(false);
  });
});
