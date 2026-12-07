import { GALLERY, GALLERY_IDS } from "./gallery";
import type { HudLayout } from "./types";

/** Design data for the editor: colors lifted from the templates, plates and the stand-in scenes behind the canvas. */

const opaque = (value: string | undefined): value is string => !!value && /^#[0-9a-f]{6}$/i.test(value);

function colorsOf(layout: HudLayout): string[] {
  const seen = new Set<string>();
  for (const piece of layout.pieces) {
    for (const value of [piece.style.color, piece.style.accent, piece.style.tag]) if (opaque(value)) seen.add(value.toLowerCase());
  }
  return [...seen];
}

/** The signature colors of each template, in the order the templates are listed. */
export const TEMPLATE_PALETTES = Object.fromEntries(GALLERY_IDS.map((id) => [id, colorsOf(GALLERY[id])])) as Record<(typeof GALLERY_IDS)[number], string[]>;

/** One flat list for the swatch grid: the first colors of every template, no repeats. */
export const PALETTE: string[] = (() => {
  const picked: string[] = [];
  for (let round = 0; picked.length < 18 && round < 6; round += 1) {
    for (const id of GALLERY_IDS) {
      const color = TEMPLATE_PALETTES[id][round];
      if (color && !picked.includes(color) && picked.length < 18) picked.push(color);
    }
  }
  return picked;
})();

export const PLATES = { glass: "#ffffff26", dark: "#000000a0" } as const;

/** Plates the templates draw behind their readouts, deduplicated. */
export const TEMPLATE_PLATES: string[] = [...new Set(GALLERY_IDS.flatMap((id) => GALLERY[id].pieces.map((piece) => piece.style.bg).filter((bg): bg is string => !!bg && bg !== "#ffffff")))].slice(0, 6);

/** A color with a given opacity, as the 8-digit hex the settings store. */
export function withAlpha(color: string, alpha: number): string {
  const channel = Math.round(Math.min(1, Math.max(0, alpha)) * 255).toString(16).padStart(2, "0");
  return `${color.slice(0, 7)}${channel}`;
}

export type SceneId = "bright" | "dark";

export const SCENES: Record<SceneId, string> = {
  bright: [
    "radial-gradient(120% 70% at 70% 110%, #3f7d4f 0 40%, transparent 41%)",
    "radial-gradient(90% 60% at 20% 105%, #356b44 0 45%, transparent 46%)",
    "radial-gradient(circle at 60% 30%, #fff6d6 0 6%, #ffe6a055 11%, transparent 18%)",
    "linear-gradient(180deg, #8ec9f2 0%, #bfe3f7 45%, #e8f3da 75%, #d7e4b8 100%)",
  ].join(", "),
  dark: [
    "radial-gradient(120% 70% at 70% 110%, #0a1510 0 40%, transparent 41%)",
    "radial-gradient(90% 60% at 20% 105%, #070f0b 0 45%, transparent 46%)",
    "radial-gradient(circle at 60% 34%, #2b3560 0 4%, #1a2140 8%, transparent 16%)",
    "linear-gradient(180deg, #05070d 0%, #0a1020 45%, #0d1626 75%, #060a12 100%)",
  ].join(", "),
};

/** A mid grey that keeps both white and near-black readouts visible in the small shape previews. */
export const PREVIEW_BACKDROP = "linear-gradient(135deg, #59616d, #8c95a1)";
