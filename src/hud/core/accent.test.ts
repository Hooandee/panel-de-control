import { describe, expect, it } from "vitest";

import { accentOf, recolorAccent } from "./accent";
import { GALLERY, GALLERY_IDS } from "./gallery";

describe("design accent", () => {
  it("finds the signature color of every template and repaints it everywhere", () => {
    for (const id of GALLERY_IDS) {
      const layout = GALLERY[id];
      const accent = accentOf(layout)!;
      expect(accent, id).toMatch(/^#[0-9a-f]{6}$/);
      const next = recolorAccent(layout, "#12ab34");
      expect(accentOf(next), id).toBe("#12ab34");
      const painted = JSON.stringify(next.pieces);
      expect(painted.includes(accent), id).toBe(false);
    }
  });

  it("keeps each use's opacity and leaves warning colors alone", () => {
    const salpicadero = GALLERY["salpicadero"];
    expect(accentOf(salpicadero)).toBe("#ff6a1a");
    const next = recolorAccent(salpicadero, "#00aaff");
    const fps = next.pieces.find((piece) => piece.metric === "fps")!;
    expect(fps.style.color).toBe("#00aaff");
    expect(fps.style.colorRule!.stops[0].color).toBe("#e3262f");
    const nixie = recolorAccent(GALLERY["nixie"], "#00aaff").pieces[0].style;
    expect(nixie.bg).toBe("#140b07e6");
  });
});
