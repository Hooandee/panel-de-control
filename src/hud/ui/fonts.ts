import barlow from "@fontsource/barlow-condensed/files/barlow-condensed-latin-600-italic.woff2";
import b612 from "@fontsource/b612-mono/files/b612-mono-latin-700-normal.woff2";
import inter from "@fontsource/inter/files/inter-latin-700-normal.woff2";
import monoGreek from "@fontsource/jetbrains-mono/files/jetbrains-mono-greek-700-normal.woff2";
import mono from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2";
import michroma from "@fontsource/michroma/files/michroma-latin-400-normal.woff2";
import orbitron from "@fontsource/orbitron/files/orbitron-latin-700-normal.woff2";
import space from "@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2";
import pixel from "@fontsource/vt323/files/vt323-latin-400-normal.woff2";
import poster from "@fontsource/big-shoulders-display/files/big-shoulders-display-latin-800-normal.woff2";
import bodoni from "@fontsource/bodoni-moda/files/bodoni-moda-latin-600-normal.woff2";
import chakra from "@fontsource/chakra-petch/files/chakra-petch-latin-600-normal.woff2";
import dots from "@fontsource/doto/files/doto-latin-800-normal.woff2";
import seg7 from "@fontsource/dseg7-classic/files/dseg7-classic-latin-700-italic.woff2";
import fredoka from "@fontsource/fredoka/files/fredoka-latin-600-normal.woff2";
import nixie from "@fontsource/nixie-one/files/nixie-one-latin-400-normal.woff2";
import stencil from "@fontsource/saira-stencil-one/files/saira-stencil-one-latin-400-normal.woff2";
import silk from "@fontsource/silkscreen/files/silkscreen-latin-400-normal.woff2";

import type { FontId } from "../core/types";

interface Face { family: string; src: string; weight: number; style?: "italic"; range?: string }

const FACES: Face[] = [
  { family: "PdcHud Inter", src: inter, weight: 700 },
  { family: "PdcHud Space", src: space, weight: 700 },
  { family: "PdcHud Orbitron", src: orbitron, weight: 700 },
  { family: "PdcHud Pixel", src: pixel, weight: 400 },
  { family: "PdcHud Mono", src: mono, weight: 700 },
  // Δ for the scope readouts; the Latin subset has no Greek.
  { family: "PdcHud Mono", src: monoGreek, weight: 700, range: "U+0394" },
  { family: "PdcHud B612", src: b612, weight: 700 },
  { family: "PdcHud Barlow", src: barlow, weight: 600, style: "italic" },
  { family: "PdcHud Michroma", src: michroma, weight: 400 },
  { family: "PdcHud Seg7", src: seg7, weight: 700, style: "italic" },
  { family: "PdcHud Dots", src: dots, weight: 800 },
  { family: "PdcHud Silk", src: silk, weight: 400 },
  { family: "PdcHud Chakra", src: chakra, weight: 600 },
  { family: "PdcHud Fredoka", src: fredoka, weight: 600 },
  { family: "PdcHud Bodoni", src: bodoni, weight: 600 },
  { family: "PdcHud Poster", src: poster, weight: 800 },
  { family: "PdcHud Stencil", src: stencil, weight: 400 },
  { family: "PdcHud Nixie", src: nixie, weight: 400 },
];

export const FONT_FAMILY: Record<FontId, string> = {
  inter: "'PdcHud Inter', 'Motiva Sans', sans-serif",
  space: "'PdcHud Space', 'Motiva Sans', sans-serif",
  orbitron: "'PdcHud Orbitron', 'Motiva Sans', sans-serif",
  pixel: "'PdcHud Pixel', monospace",
  mono: "'PdcHud Mono', monospace",
  b612: "'PdcHud B612', monospace",
  barlow: "'PdcHud Barlow', 'Motiva Sans', sans-serif",
  michroma: "'PdcHud Michroma', 'Motiva Sans', sans-serif",
  seg7: "'PdcHud Seg7', 'PdcHud Mono', monospace",
  dots: "'PdcHud Dots', monospace",
  silk: "'PdcHud Silk', monospace",
  chakra: "'PdcHud Chakra', 'Motiva Sans', sans-serif",
  fredoka: "'PdcHud Fredoka', 'Motiva Sans', sans-serif",
  bodoni: "'PdcHud Bodoni', serif",
  poster: "'PdcHud Poster', 'Motiva Sans', sans-serif",
  stencil: "'PdcHud Stencil', 'Motiva Sans', sans-serif",
  nixie: "'PdcHud Nixie', serif",
};

/** The one weight and slant each embedded face ships with; asking for another would make the browser fake it. */
export const FONT_WEIGHT: Record<FontId, number> = {
  inter: 700, space: 700, orbitron: 700, pixel: 400, mono: 700, b612: 700, barlow: 600, michroma: 400,
  seg7: 700, dots: 800, silk: 400, chakra: 600, fredoka: 600, bodoni: 600, poster: 800, stencil: 400, nixie: 400,
};
export const FONT_STYLE: Partial<Record<FontId, "italic">> = { barlow: "italic", seg7: "italic" };

/**
 * Faces that only draw figures well set their labels and units in another one, as the real thing prints them beside
 * the display: segments have no letters, Michroma crushes the degree and percent signs.
 */
export const COMPANION: Partial<Record<FontId, FontId>> = { michroma: "inter", seg7: "inter" };

const STYLE_ID = "pdc-hud-v2-fonts";

const FONT_CSS = FACES
  .map((face) => `@font-face{font-family:'${face.family}';src:url(${face.src}) format('woff2');font-weight:${face.weight};font-style:${face.style ?? "normal"};${face.range ? `unicode-range:${face.range};` : ""}font-display:block;}`)
  .join("");

/**
 * Steam's windows outlive the plugin: after an update the sheet an older build left is still there, so it is
 * rewritten when the faces changed, or the new ones would fall back until Steam restarts.
 */
export function ensureFonts(doc: Document): void {
  const current = doc.getElementById(STYLE_ID);
  if (current) {
    if (current.textContent !== FONT_CSS) current.textContent = FONT_CSS;
    return;
  }
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = FONT_CSS;
  doc.head.appendChild(style);
}
