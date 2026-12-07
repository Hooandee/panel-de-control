// @vitest-environment happy-dom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { GALLERY } from "../core/gallery";
import { TemplateThumb } from "./TemplateThumb";

const realRect = HTMLElement.prototype.getBoundingClientRect;
const rect = (left: number, top: number, width: number, height: number) => ({ left, top, width, height, right: left + width, bottom: top + height, x: left, y: top, toJSON: () => ({}) }) as DOMRect;

afterEach(() => { cleanup(); HTMLElement.prototype.getBoundingClientRect = realRect; });

describe("TemplateThumb", () => {
  it("draws every piece of the design with the overlay's renderers", () => {
    const { container } = render(<TemplateThumb layout={GALLERY.cabina} width={200} height={90} capabilities={{}} locale="es" />);
    expect(container.querySelectorAll(".pdc-hud-piece")).toHaveLength(GALLERY.cabina.pieces.length);
  });

  it("zooms to the box the pieces occupy and centers it in the thumbnail", () => {
    // The 768 px wide reference screen; one piece of 40x20 at (100, 50).
    HTMLElement.prototype.getBoundingClientRect = function box(this: HTMLElement) {
      if (this.dataset?.piece !== undefined) return rect(100, 50, 40, 20);
      return rect(0, 0, 768, 480);
    };
    const { container } = render(<TemplateThumb layout={GALLERY.margen} width={200} height={100} capabilities={{}} locale="es" padding={10} maxScale={10} />);
    const screen = container.firstElementChild!.firstElementChild as HTMLElement;
    // (200-20)/40 = 4.5 wide, (100-20)/20 = 4 high: the smaller wins, so the piece fills the height.
    expect(screen.style.transform).toContain("scale(4)");
    // Centered: x = (200 - 40*4)/2 - 100*4 = -380, y = (100 - 20*4)/2 - 50*4 = -190.
    expect(screen.style.transform).toContain("translate(-380px, -190px)");
  });
});
