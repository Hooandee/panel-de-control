// What a look is: a face for every page of the faceplate, and the fonts those pages write with.

import type { ScreenId } from "../director";
import type { FontKey } from "../render/fonts";
import type { Surface } from "../render/surface";
import type { InkContext } from "../screens";

export type StyleId = "standby" | "negative" | "swiss" | "poster" | "retro" | "playful" | "editorial";

/** The clock face the Standby look wears; the other looks ignore it. */
export type StandbyFace = "round" | "condensed" | "serif" | "segments";

export const STYLE_IDS: readonly StyleId[] = ["standby", "negative", "swiss", "poster", "retro", "playful", "editorial"];
export const STANDBY_FACES: readonly StandbyFace[] = ["round", "condensed", "serif", "segments"];

/** Every page a style paints. The composer's own designs are not one of them: the user lays those out. */
export type PageId = Exclude<ScreenId, "composer"> | "sleep";

export const PAGE_IDS: readonly PageId[] = [
  "newspaper", "bonsai", "clock", "weather", "calendar", "dashboard",
  "game", "achievements", "photos", "notebook", "steam", "forgotten", "sleep",
];

export type Painter = (s: Surface, c: InkContext) => void;

export interface InkStyle {
  id: StyleId;
  /** The families its pages write with, for the face in use: only these are decoded before drawing. */
  fonts: (face: StandbyFace) => readonly FontKey[];
  /**
   * Pages this look paints over a picture that their content alone would not ask for. The engine
   * only fetches that art for the looks that use it, so the paper costs nothing in the others.
   */
  needsArt?: readonly PageId[];
  pages: Record<PageId, Painter>;
}
