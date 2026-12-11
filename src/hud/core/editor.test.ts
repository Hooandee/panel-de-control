import { describe, expect, it } from "vitest";

import {
  addPiece, deleteLayout, duplicatePiece, forkGallery, movePiece, movesWith, newLayout,
  removePiece, renameLayout, reorder, setAnchor, setMode, setShape, setStyle,
} from "./editor";
import { GALLERY } from "./gallery";
import { MAX_LAYOUTS, MAX_PIECES } from "./limits";
import { groupsOf } from "./groups";
import { resolveLayout } from "./restyle";
import type { HudLayout, HudSettings } from "./types";

const settings = (overrides: Partial<HudSettings> = {}): HudSettings => ({
  version: 1, enabled: true, mode: "v2", active: "gallery:nitido", rateHz: 2, layouts: {}, ...overrides,
});
const free = (): HudLayout => ({ id: "l", name: "L", mode: "free", pieces: [] });

describe("HUD editor operations", () => {
  it("copies a built-in design instead of editing it", () => {
    const result = forkGallery(settings(), "nitido", "Mi Cristal")!;
    const copy = result.settings.layouts[result.layoutId];
    expect(result.settings.active).toBe(result.layoutId);
    expect(copy.name).toBe("Mi Cristal");
    expect(copy.pieces).toEqual(GALLERY.nitido.pieces);
    expect(copy.pieces).not.toBe(GALLERY.nitido.pieces);
    expect(copy.pieces[0].style).not.toBe(GALLERY.nitido.pieces[0].style);
  });

  it("stops at the design limit", () => {
    const layouts = Object.fromEntries(Array.from({ length: MAX_LAYOUTS }, (_, i) => [`m${i}`, { ...free(), id: `m${i}` }]));
    expect(forkGallery(settings({ layouts }), "nitido", "x")).toBeNull();
    expect(newLayout(settings({ layouts }), "x")).toBeNull();
  });

  it("copies an experience with the style it wears", () => {
    const worn = forkGallery(settings({ active: "gallery:termico", skin: "segmentos" }), "termico", "x")!;
    const copy = worn.settings.layouts[worn.layoutId];
    expect(copy.pieces.map((piece) => piece.style.font)).toEqual(resolveLayout({ ...settings(), active: "gallery:termico", skin: "segmentos" }).pieces.map((piece) => piece.style.font));
    expect(copy.pieces[0].style.font).not.toBe(GALLERY.termico.pieces[0].style.font);
    expect(copy.flow).toBe(GALLERY.termico.flow);
  });

  it("deleting the active design falls back to a built-in one", () => {
    const made = newLayout(settings(), "Mío")!;
    const after = deleteLayout(made.settings, made.layoutId);
    expect(after.layouts[made.layoutId]).toBeUndefined();
    expect(after.active).toBe("gallery:nitido");
  });

  it("renames within the length limit", () => {
    const made = newLayout(settings(), "Mío")!;
    expect(renameLayout(made.settings, made.layoutId, "  " + "x".repeat(60)).layouts[made.layoutId].name).toHaveLength(40);
  });

  it("in free mode new pieces land on free spots and borrow the last piece's look", () => {
    let layout = free();
    layout = addPiece(layout, { kind: "metric", metric: "fps", shape: "pill" }).layout;
    layout = setStyle(layout, layout.pieces[0].id, { font: "orbitron", color: "#ff0000" });
    const added = addPiece(layout, { kind: "metric", metric: "cpu_temp", shape: "text" });
    const [a, b] = added.layout.pieces;
    expect([a.x, a.y]).not.toEqual([b.x, b.y]);
    expect(b.style.font).toBe("orbitron");
    expect(b.style.color).toBe("#ff0000");
    expect(b.id).toBe(added.id);
  });

  it("in stack mode new pieces join the last group", () => {
    const base = { ...GALLERY.nitido, pieces: [...GALLERY.nitido.pieces] };
    const { layout } = addPiece(base, { kind: "text", text: "GG" });
    expect(groupsOf(layout)).toHaveLength(1);
    expect(layout.pieces[layout.pieces.length - 1].text).toBe("GG");
  });

  it("refuses more than the piece limit", () => {
    let layout = free();
    for (let i = 0; i < MAX_PIECES; i++) layout = addPiece(layout, { kind: "text", text: `${i}` }).layout;
    expect(addPiece(layout, { kind: "text", text: "one too many" }).layout).toBe(layout);
  });

  it("moves stay on screen; in stack mode the whole group moves", () => {
    let layout = addPiece(free(), { kind: "metric", metric: "fps", shape: "text" }).layout;
    layout = movePiece(layout, layout.pieces[0].id, 5, -5);
    expect([layout.pieces[0].x, layout.pieces[0].y]).toEqual([1, 0]);
    const arcade = movePiece(GALLERY.nitido, "cpu", 0, 0.1);
    expect(new Set(arcade.pieces.map((p) => p.y)).size).toBe(1);
    expect(arcade.pieces[0].y).toBeCloseTo(0.125);
    expect(movesWith(GALLERY.nitido, "cpu")).toBe(GALLERY.nitido.pieces.length);
    expect(movesWith(layout, layout.pieces[0].id)).toBe(1);
  });

  it("duplicates next to the original and removes cleanly", () => {
    let layout = addPiece(free(), { kind: "metric", metric: "fps", shape: "text" }).layout;
    const dup = duplicatePiece(layout, layout.pieces[0].id);
    expect(dup.layout.pieces).toHaveLength(2);
    expect(dup.layout.pieces[1].x).toBeCloseTo(layout.pieces[0].x + 0.02);
    layout = removePiece(dup.layout, dup.id);
    expect(layout.pieces).toHaveLength(1);
  });

  it("reorders inside a group and changes shape and anchor", () => {
    const moved = reorder(GALLERY.nitido, "low", -1);
    expect(moved.pieces.map((p) => p.id).slice(0, 2)).toEqual(["low", "fps"]);
    expect(reorder(GALLERY.nitido, "fps", -1)).toBe(GALLERY.nitido);
    expect(setShape(GALLERY.nitido, "fps", "ring").pieces[0].shape).toBe("ring");
    const anchored = setAnchor(GALLERY.nitido, "cpu", "br");
    expect(new Set(anchored.pieces.map((p) => p.anchor))).toEqual(new Set(["br"]));
  });

  it("switching free and stack keeps every piece and style", () => {
    const measured = Object.fromEntries(GALLERY.nitido.pieces.map((p, i) => [p.id, { x: 0.025 + i * 0.1, y: 0.035 }]));
    const asFree = setMode(GALLERY.nitido, "free", measured);
    expect(asFree.pieces.map((p) => p.x)).toEqual(GALLERY.nitido.pieces.map((_, i) => 0.025 + i * 0.1));
    const back = setMode(asFree, "stack");
    expect(back.pieces.map((p) => p.style)).toEqual(GALLERY.nitido.pieces.map((p) => p.style));
    expect(back.pieces).toHaveLength(GALLERY.nitido.pieces.length);
    expect(setMode(setMode(back, "free"), "stack").pieces).toHaveLength(GALLERY.nitido.pieces.length);
  });
});
