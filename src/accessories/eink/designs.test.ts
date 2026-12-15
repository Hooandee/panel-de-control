import { describe, expect, it, vi } from "vitest";

import type { EInkDesign } from "../../api";

const api = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock("../../api", () => ({ listEInkDesigns: api.list }));

import {
  chosenDesign, designGeneration, designRefreshS, designRevision, einkDesigns, forgetEInkDesigns,
  newBlock, photoSources, sceneOf, TEMPLATES, templateDesign,
} from "./designs";

const design = (id: string, blocks: EInkDesign["blocks"] = []): EInkDesign => ({ id, name: id, blocks });

describe("the designs a user keeps", () => {
  it("tells one design from another, and one edit from the next", () => {
    const first = design("a1b2c3d4", [{ type: "clock", x: 0, y: 0, w: 6, h: 3 }]);
    const moved = { ...first, blocks: [{ ...first.blocks[0], x: 1 }] };
    expect(sceneOf("composer", first)).toBe(`composer:a1b2c3d4:${designRevision(first)}`);
    expect(sceneOf("composer", first)).not.toBe(sceneOf("composer", moved));
    expect(sceneOf("composer", { ...first, id: "ffffffff" })).not.toBe(sceneOf("composer", first));
    // The journal keeps 40 characters of a scene's name.
    expect(sceneOf("composer", first).length).toBeLessThanOrEqual(40);
    expect(sceneOf("clock", null)).toBe("clock");
    expect(sceneOf("composer", null)).toBe("composer");
    // The name is not painted: renaming a design does not make it a different picture.
    expect(designRevision({ ...first, name: "another name" })).toBe(designRevision(first));
  });

  it("only asks for a frame every minute when something on the page moves by the minute", () => {
    expect(designRefreshS(design("a", [{ type: "cover", x: 0, y: 0, w: 8, h: 8 }]))).toBe(3600);
    expect(designRefreshS(design("a", [{ type: "date", x: 0, y: 0, w: 8, h: 2 }]))).toBe(3600);
    expect(designRefreshS(design("a", [{ type: "clock", x: 0, y: 0, w: 8, h: 4 }]))).toBe(60);
    expect(designRefreshS(design("a", [{ type: "stats", x: 0, y: 0, w: 8, h: 6 }]))).toBe(60);
    expect(designRefreshS(null)).toBe(3600);
  });

  it("knows which screenshots a page is asking for", () => {
    const page = design("a", [
      { type: "photo", x: 0, y: 0, w: 6, h: 4, source: "last" },
      { type: "photo", x: 6, y: 0, w: 6, h: 4, source: "rotate" },
      { type: "line", x: 0, y: 5, w: 12, h: 1 },
    ]);
    expect([...photoSources(page)].sort()).toEqual(["last", "rotate"]);
    expect([...photoSources(design("a", [{ type: "photo", x: 0, y: 0, w: 6, h: 4 }]))]).toEqual(["last"]);
    expect(photoSources(null).size).toBe(0);
  });

  it("drops a list fetched before an edit instead of putting it back in the cache", async () => {
    let release = (value: { designs: EInkDesign[] }) => { void value; };
    api.list.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    const before = designGeneration();
    const inFlight = einkDesigns();
    forgetEInkDesigns();
    expect(designGeneration()).toBeGreaterThan(before);
    release({ designs: [design("a1b2c3d4")] });
    await inFlight;
    api.list.mockResolvedValueOnce({ designs: [design("a1b2c3d4"), design("ffffffff")] });
    // The stale list never became the cache: the next reader asks again and gets what was saved.
    expect(await einkDesigns()).toHaveLength(2);
  });

  it("shows the chosen design, or the first one while none is chosen", () => {
    const list = [design("a1b2c3d4"), design("ffffffff")];
    expect(chosenDesign(list, { design: "ffffffff" })?.id).toBe("ffffffff");
    expect(chosenDesign(list, { design: null })?.id).toBe("a1b2c3d4");
    expect(chosenDesign(list, { design: "00000000" })?.id).toBe("a1b2c3d4");
    expect(chosenDesign([], { design: "a1b2c3d4" })).toBeNull();
  });

  it("starts every template and every new piece inside the grid", () => {
    for (const template of TEMPLATES) {
      const made = templateDesign(template, "name");
      expect(made.id).toBe("");
      for (const block of made.blocks) {
        expect(block.x + block.w).toBeLessThanOrEqual(24);
        expect(block.y + block.h).toBeLessThanOrEqual(20);
      }
    }
    const first = newBlock("clock", []);
    expect(newBlock("text", [first], "hola")).toMatchObject({ type: "text", text: "hola" });
    expect(newBlock("text", [first]).y).toBeGreaterThanOrEqual(0);
  });
});
