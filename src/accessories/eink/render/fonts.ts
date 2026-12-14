import bodoni from "@fontsource/bodoni-moda/files/bodoni-moda-latin-800-normal.woff2";
import inter500 from "@fontsource/inter/files/inter-latin-500-normal.woff2";
import inter700 from "@fontsource/inter/files/inter-latin-700-normal.woff2";
import literata from "@fontsource/literata/files/literata-latin-400-normal.woff2";
import literataItalic from "@fontsource/literata/files/literata-latin-400-italic.woff2";
import literataBold from "@fontsource/literata/files/literata-latin-700-normal.woff2";

import { ensureDocumentStyle } from "../../../system/documentStyle";

// Literata was drawn for e-readers; Bodoni for mastheads and big numerals; Inter for labels.
export const INK_FONT = {
  serif: "'PdcInk Literata', serif",
  display: "'PdcInk Bodoni', serif",
  sans: "'PdcInk Inter', sans-serif",
} as const;

interface Face { family: string; src: string; weight: number; style?: "italic" }

const FACES: Face[] = [
  { family: "PdcInk Literata", src: literata, weight: 400 },
  { family: "PdcInk Literata", src: literataItalic, weight: 400, style: "italic" },
  { family: "PdcInk Literata", src: literataBold, weight: 700 },
  { family: "PdcInk Bodoni", src: bodoni, weight: 800 },
  { family: "PdcInk Inter", src: inter500, weight: 500 },
  { family: "PdcInk Inter", src: inter700, weight: 700 },
];

const CSS = FACES
  .map((f) => `@font-face{font-family:'${f.family}';src:url(${f.src}) format('woff2');font-weight:${f.weight};font-style:${f.style ?? "normal"};font-display:block;}`)
  .join("");

let ready: Promise<void> | null = null;

/** A canvas does not wait for a web font: every face is loaded before the first frame is drawn. */
export function inkFontsReady(doc: Document = document): Promise<void> {
  if (!ready) {
    ensureDocumentStyle(doc, "pdc-eink-fonts", CSS);
    ready = Promise.all(FACES.map((f) => doc.fonts.load(`${f.style ?? "normal"} ${f.weight} 16px '${f.family}'`)))
      .then(() => undefined)
      .catch((error) => { ready = null; throw error; });
  }
  return ready;
}
