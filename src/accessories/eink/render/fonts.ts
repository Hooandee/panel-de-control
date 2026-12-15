// The faces the faceplate writes with. One family per look, each with only the weights a 1-bit
// panel can hold: hairlines break below poster size, so the text weights are 500 and up.
// A page loads the families its style uses and no more, so putting up a clock does not decode a
// dozen fonts on Steam's own thread.

import archivo from "@fontsource/archivo-black/files/archivo-black-latin-400-normal.woff2";
import shoulders600 from "@fontsource/big-shoulders-display/files/big-shoulders-display-latin-600-normal.woff2";
import shoulders800 from "@fontsource/big-shoulders-display/files/big-shoulders-display-latin-800-normal.woff2";
import bodoni from "@fontsource/bodoni-moda/files/bodoni-moda-latin-800-normal.woff2";
import doto from "@fontsource/doto/files/doto-latin-700-normal.woff2";
import dseg from "@fontsource/dseg7-classic/files/dseg7-classic-latin-700-normal.woff2";
import fredoka500 from "@fontsource/fredoka/files/fredoka-latin-500-normal.woff2";
import fredoka600 from "@fontsource/fredoka/files/fredoka-latin-600-normal.woff2";
import instrument from "@fontsource/instrument-serif/files/instrument-serif-latin-400-normal.woff2";
import inter500 from "@fontsource/inter/files/inter-latin-500-normal.woff2";
import inter700 from "@fontsource/inter/files/inter-latin-700-normal.woff2";
import literata from "@fontsource/literata/files/literata-latin-400-normal.woff2";
import literataItalic from "@fontsource/literata/files/literata-latin-400-italic.woff2";
import literataBold from "@fontsource/literata/files/literata-latin-700-normal.woff2";
import silkscreen from "@fontsource/silkscreen/files/silkscreen-latin-400-normal.woff2";
import silkscreenBold from "@fontsource/silkscreen/files/silkscreen-latin-700-normal.woff2";
import grotesk500 from "@fontsource/space-grotesk/files/space-grotesk-latin-500-normal.woff2";
import grotesk700 from "@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2";
import unbounded from "@fontsource/unbounded/files/unbounded-latin-700-normal.woff2";
import vt323 from "@fontsource/vt323/files/vt323-latin-400-normal.woff2";

import { ensureDocumentStyle } from "../../../system/documentStyle";

export type FontKey =
  | "literata" | "bodoni" | "inter"
  | "unbounded" | "shoulders" | "instrument" | "dseg" | "archivo" | "grotesk"
  | "silkscreen" | "vt323" | "doto" | "fredoka";

interface Face { src: string; weight: number; style?: "italic" }
interface Family { family: string; faces: Face[] }

const FAMILIES: Record<FontKey, Family> = {
  // Literata was drawn for e-readers; Bodoni for mastheads and big numerals; Inter for labels.
  literata: { family: "PdcInk Literata", faces: [{ src: literata, weight: 400 }, { src: literataItalic, weight: 400, style: "italic" }, { src: literataBold, weight: 700 }] },
  bodoni: { family: "PdcInk Bodoni", faces: [{ src: bodoni, weight: 800 }] },
  inter: { family: "PdcInk Inter", faces: [{ src: inter500, weight: 500 }, { src: inter700, weight: 700 }] },
  unbounded: { family: "PdcInk Unbounded", faces: [{ src: unbounded, weight: 700 }] },
  shoulders: { family: "PdcInk Shoulders", faces: [{ src: shoulders600, weight: 600 }, { src: shoulders800, weight: 800 }] },
  instrument: { family: "PdcInk Instrument", faces: [{ src: instrument, weight: 400 }] },
  dseg: { family: "PdcInk Dseg", faces: [{ src: dseg, weight: 700 }] },
  archivo: { family: "PdcInk Archivo", faces: [{ src: archivo, weight: 400 }] },
  grotesk: { family: "PdcInk Grotesk", faces: [{ src: grotesk500, weight: 500 }, { src: grotesk700, weight: 700 }] },
  silkscreen: { family: "PdcInk Silkscreen", faces: [{ src: silkscreen, weight: 400 }, { src: silkscreenBold, weight: 700 }] },
  vt323: { family: "PdcInk Vt323", faces: [{ src: vt323, weight: 400 }] },
  doto: { family: "PdcInk Doto", faces: [{ src: doto, weight: 700 }] },
  fredoka: { family: "PdcInk Fredoka", faces: [{ src: fredoka500, weight: 500 }, { src: fredoka600, weight: 600 }] },
};

export const FONT_KEYS = Object.keys(FAMILIES) as FontKey[];

/** The CSS family of each face, quoted and with its fallback, ready to go in a `font` shorthand. */
export const INK_FAMILY = Object.fromEntries(FONT_KEYS.map((key) => {
  const generic = key === "literata" || key === "bodoni" || key === "instrument" ? "serif"
    : key === "silkscreen" || key === "vt323" || key === "doto" || key === "dseg" ? "monospace" : "sans-serif";
  return [key, `'${FAMILIES[key].family}', ${generic}`];
})) as Record<FontKey, string>;

/** The three faces of the paper look, kept under their old names for the pages that write with them. */
export const INK_FONT = {
  serif: INK_FAMILY.literata,
  display: INK_FAMILY.bodoni,
  sans: INK_FAMILY.inter,
} as const;

/** Everything the paper look needs: the default, so a caller that names nothing still draws. */
const EDITORIAL_FONTS: readonly FontKey[] = ["literata", "bodoni", "inter"];

const loaded = new Map<FontKey, Promise<void>>();

/** How long a face gets to decode before the page is drawn without it. The panel waits for nobody. */
const LOAD_MS = 4000;

function loadFamily(key: FontKey, doc: Document): Promise<void> {
  const cached = loaded.get(key);
  if (cached) return cached;
  const { family, faces } = FAMILIES[key];
  const css = faces
    .map((f) => `@font-face{font-family:'${family}';src:url(${f.src}) format('woff2');font-weight:${f.weight};font-style:${f.style ?? "normal"};font-display:block;}`)
    .join("");
  ensureDocumentStyle(doc, `pdc-eink-font-${key}`, css);
  const fonts = doc.fonts;
  if (!fonts?.load) return Promise.resolve();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const job = Promise.race([
    Promise.all(faces.map((f) => fonts.load(`${f.style ?? "normal"} ${f.weight} 16px '${family}'`))).then((matched) => {
      // load() keeps its word even when it matched nothing: an empty list is a face that is not there.
      if (matched.some((list) => !list?.length)) throw new Error(`no face decoded for ${key}`);
    }),
    new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error(`font ${key} timed out`)), LOAD_MS); }),
  ])
    .then(() => undefined)
    // A face that failed or hung is not remembered as loaded: the next page tries it again.
    .catch((error) => { loaded.delete(key); throw error; })
    .finally(() => clearTimeout(timer));
  loaded.set(key, job);
  return job;
}

/**
 * A canvas does not wait for a web font, so every face a page writes with is decoded before it is
 * drawn — but never at the cost of the page: a face that fails or hangs leaves the page to be drawn
 * in the fallback of its family, and is tried again the next time something asks for it. Says
 * whether every face arrived, so a page drawn in the wrong type can be drawn again.
 */
export function inkFontsReady(keys: readonly FontKey[] = EDITORIAL_FONTS, doc: Document = document): Promise<boolean> {
  return Promise.allSettled(keys.map((key) => loadFamily(key, doc)))
    .then((results) => results.every((result) => result.status === "fulfilled"));
}
