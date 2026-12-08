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

const GRAIN = "repeating-conic-gradient(#ffffff09 0 25%, #00000009 0 50%) 0 0 / 3px 3px";

/** Plain stand-ins for a game picture: graphite for judging light designs, warm grey for judging dark ones. */
/** Fixed backdrop for every thumbnail: cold graphite, a soft light from the upper left, a vignette and a faint blurred band at the horizon. */
export const THUMB_SCENE = [
  "radial-gradient(90% 110% at 85% 10%, #6a4530 0%, transparent 62%)",
  "radial-gradient(80% 100% at 10% 95%, #2c3a55 0%, transparent 65%)",
  "radial-gradient(70% 90% at 45% 55%, #3a2f45 0%, transparent 70%)",
  "radial-gradient(60% 80% at 95% 95%, #24403d 0%, transparent 70%)",
  "radial-gradient(70% 70% at 5% 5%, #3d3328 0%, transparent 70%)",
  "#17181c",
].join(", ");

export const SCENES: Record<SceneId, string> = {
  bright: [GRAIN, "radial-gradient(130% 110% at 50% 45%, transparent 55%, #5a554c33 100%)", "linear-gradient(180deg, #b9b4aa 0%, #aaa59b 100%)"].join(", "),
  dark: [GRAIN, "radial-gradient(130% 110% at 50% 45%, transparent 50%, #00000066 100%)", "linear-gradient(180deg, #2a2d32 0%, #1c1e22 100%)"].join(", "),
};
