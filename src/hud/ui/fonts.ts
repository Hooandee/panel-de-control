import barlow from "@fontsource/barlow-condensed/files/barlow-condensed-latin-600-italic.woff2";
import b612 from "@fontsource/b612-mono/files/b612-mono-latin-700-normal.woff2";
import inter from "@fontsource/inter/files/inter-latin-700-normal.woff2";
import monoGreek from "@fontsource/jetbrains-mono/files/jetbrains-mono-greek-700-normal.woff2";
import mono from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2";
import michroma from "@fontsource/michroma/files/michroma-latin-400-normal.woff2";
import orbitron from "@fontsource/orbitron/files/orbitron-latin-700-normal.woff2";
import space from "@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2";
import pixel from "@fontsource/vt323/files/vt323-latin-400-normal.woff2";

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
};

/** The one weight and slant each embedded face ships with; asking for another would make the browser fake it. */
export const FONT_WEIGHT: Record<FontId, number> = { inter: 700, space: 700, orbitron: 700, pixel: 400, mono: 700, b612: 700, barlow: 600, michroma: 400 };
export const FONT_STYLE: Partial<Record<FontId, "italic">> = { barlow: "italic" };

const STYLE_ID = "pdc-hud-v2-fonts";

export function ensureFonts(doc: Document): void {
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = FACES
    .map((face) => `@font-face{font-family:'${face.family}';src:url(${face.src}) format('woff2');font-weight:${face.weight};font-style:${face.style ?? "normal"};${face.range ? `unicode-range:${face.range};` : ""}font-display:block;}`)
    .join("");
  doc.head.appendChild(style);
}
