// Which look a page wears. The user may fix one for everything, fix one for a single page, or leave
// it on Surprise, where the faceplate changes its clothes as often as it changes its page.

import type { ScreenId } from "../director";
import { STYLE_IDS, type StyleId } from "./types";

export interface StylePrefs {
  /** "surprise" lets the panel rotate the look; any id pins it. */
  style: "surprise" | StyleId;
  /** A look fixed for one page only; it wins over the global one. */
  styles?: Partial<Record<ScreenId, StyleId>>;
}

// Three apart on a ring of seven: consecutive slots never land on the same look, and the walk
// visits all seven before repeating one.
const STEP = 3;

/** The look Surprise wears in a given rotation slot: the same all through the slot, never twice in a row. */
export function surpriseStyle(slot: number): StyleId {
  const n = STYLE_IDS.length;
  const index = ((Math.trunc(slot) % n) + n) % n;
  return STYLE_IDS[(index * STEP) % n];
}

export function isStyleId(value: unknown): value is StyleId {
  return typeof value === "string" && STYLE_IDS.includes(value as StyleId);
}

/** The look a page is painted in: its own if it has one, the fixed one, else the Surprise of this slot. */
export function effectiveStyle(prefs: StylePrefs, screen: ScreenId | "sleep", slot: number): StyleId {
  const pinned = screen === "sleep" ? undefined : prefs.styles?.[screen];
  if (isStyleId(pinned)) return pinned;
  if (isStyleId(prefs.style)) return prefs.style;
  return surpriseStyle(slot);
}
