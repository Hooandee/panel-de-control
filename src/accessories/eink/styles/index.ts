// The looks the faceplate can wear. A page is content (what it says) plus a style (how it says it):
// every style paints every page, so any of the two can change without touching the other.

import type { FontKey } from "../render/fonts";
import type { Surface } from "../render/surface";
import type { InkContext } from "../screens";
import { editorial } from "./editorial";
import { negative } from "./negative";
import { playful } from "./playful";
import { poster } from "./poster";
import { retro } from "./retro";
import { standby } from "./standby";
import { swiss } from "./swiss";
import { STYLE_IDS, type InkStyle, type PageId, type StandbyFace, type StyleId } from "./types";

export const STYLES: Record<StyleId, InkStyle> = { standby, negative, swiss, poster, retro, playful, editorial };

export const styleOf = (id: StyleId): InkStyle => STYLES[id] ?? editorial;

/** The families a page about to be painted writes with, and nothing else. */
export function styleFonts(id: StyleId, face: StandbyFace): readonly FontKey[] {
  return styleOf(id).fonts(face);
}

/**
 * How a look is named when a frame is filed. The Standby look is a different page on each of its
 * clock faces, so the face belongs to its name: without it the panel would call two drawings one.
 */
export const lookTag = (id: StyleId, face: StandbyFace): string => (id === "standby" ? `${id}-${face}` : id);

/** Whether this look paints that page over a picture the page's own content would not ask for. */
export function styleNeedsArt(id: StyleId, page: PageId): boolean {
  return (styleOf(id).needsArt ?? []).includes(page);
}

/** Paints a page in the look its context carries. */
export function paintPage(s: Surface, c: InkContext, page: PageId): void {
  styleOf(c.style).pages[page](s, c);
}

export { STYLE_IDS };
export type { InkStyle, PageId, StandbyFace, StyleId };
