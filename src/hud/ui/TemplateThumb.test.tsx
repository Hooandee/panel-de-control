// @vitest-environment happy-dom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GALLERY, GALLERY_IDS } from "../core/gallery";
import { TemplateThumb, cropFor } from "./TemplateThumb";

vi.mock("@decky/api", () => ({ callable: () => () => Promise.resolve([]) }));
const realRect = HTMLElement.prototype.getBoundingClientRect;
const rect = (left: number, top: number, width: number, height: number) => ({ left, top, width, height, right: left + width, bottom: top + height, x: left, y: top, toJSON: () => ({}) }) as DOMRect;

afterEach(() => { cleanup(); HTMLElement.prototype.getBoundingClientRect = realRect; });

describe("TemplateThumb", () => {
  it("draws every piece of the design with the overlay's renderers", () => {
    const { container } = render(<TemplateThumb layout={GALLERY.horizonte} width={200} height={90} capabilities={{}} locale="es" />);
    expect(container.querySelectorAll(".pdc-hud-piece")).toHaveLength(GALLERY.horizonte.pieces.length);
  });

  it("leaves out the pieces whose metric the machine lacks, in every template, and keeps a dash for no data yet", () => {
    const none = { tdp: false, battery: false, battery_time: false, power: false };
    for (const id of GALLERY_IDS) {
      const layout = GALLERY[id];
      const { container, unmount } = render(<TemplateThumb layout={layout} width={200} height={90} capabilities={none} locale="es" />);
      const expected = layout.pieces.filter((piece) => piece.kind !== "metric" || !(piece.metric && piece.metric in none) || piece.fallback).length;
      expect(container.querySelectorAll(".pdc-hud-piece"), id).toHaveLength(expected);
      expect(container.textContent, id).not.toMatch(/TDP|BAT/);
      unmount();
    }
    const withBattery = render(<TemplateThumb layout={GALLERY.nitido} width={200} height={90} capabilities={{ battery: true }} locale="es" source={{ latest: () => ({ at: 0, appid: null, values: { battery: null }, series: { frametime: [], fps: [] }, sources: { fps: "gamescope" } }), subscribe: () => () => undefined }} />);
    expect(withBattery.container.textContent).toContain("—");
  });

  it("zooms to the box the pieces occupy and centers it in the thumbnail", () => {
    // The 768 px wide reference screen; one piece of 40x20 at (100, 50).
    HTMLElement.prototype.getBoundingClientRect = function box(this: HTMLElement) {
      if (this.dataset?.piece !== undefined) return rect(100, 50, 40, 20);
      return rect(0, 0, 768, 480);
    };
    const { container } = render(<TemplateThumb layout={GALLERY.nitido} width={200} height={100} capabilities={{}} locale="es" padding={10} maxScale={10} />);
    const screen = container.firstElementChild!.firstElementChild as HTMLElement;
    // (200-20)/40 = 4.5 wide, (100-20)/20 = 4 high: the smaller wins, so the piece fills the height.
    expect(screen.style.transform).toContain("scale(4)");
    // Centered: x = (200 - 40*4)/2 - 100*4 = -380, y = (100 - 20*4)/2 - 50*4 = -190.
    expect(screen.style.transform).toContain("translate(-380px, -190px)");
  });
});

describe("cropFor", () => {
  const options = { width: 200, height: 100, padding: 10, maxScale: 10, boost: 2, align: "start" as const };

  it("fits a design of the thumbnail's shape whole and centered", () => {
    expect(cropFor({ left: 100, top: 50, right: 140, bottom: 70 }, options)).toEqual({ scale: 4, x: -380, y: -190 });
  });

  it("zooms into a long strip and keeps the side it is anchored to, fading the cut edge", () => {
    // 400x10: whole it would scale to 0.45; boosted, twice that, cut on the right.
    const strip = { left: 20, top: 30, right: 420, bottom: 40 };
    const start = cropFor(strip, options);
    expect(start.scale).toBeCloseTo(0.9);
    expect(start.x).toBeCloseTo(10 - 20 * 0.9);
    expect(start.cut).toEqual({ left: false, right: true });
    expect(cropFor(strip, { ...options, align: "end" }).cut).toEqual({ left: true, right: false });
    expect(cropFor(strip, { ...options, align: "center" }).cut).toEqual({ left: true, right: true });
  });

  it("zooms into a tall column from its top and fades the bottom", () => {
    const column = { left: 0, top: 0, right: 10, bottom: 200 };
    const crop = cropFor(column, options);
    expect(crop.scale).toBeCloseTo(0.8);
    expect(crop.y).toBe(10);
    expect(crop.cut).toEqual({ bottom: true });
  });

  it("never zooms past the limit, nor cuts without a boost", () => {
    expect(cropFor({ left: 0, top: 0, right: 2, bottom: 1 }, { ...options, maxScale: 1.1 }).scale).toBe(1.1);
    expect(cropFor({ left: 20, top: 30, right: 420, bottom: 40 }, { ...options, boost: 1 }).cut).toBeUndefined();
  });
});
