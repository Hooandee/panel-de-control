// The user's own designs: what pieces exist, what a new one looks like, the starter templates and
// the short-lived copy of the list the renderer reads (the panel draws far more often than the user
// edits, so the designs are fetched once in a while rather than on every tick).

import { listEInkDesigns, type EInkBlock, type EInkDesign, type EInkPrefs } from "../../api";
import { freeSpot } from "./designGrid";

export type BlockType = EInkBlock["type"];
export type BlockCategory = "text" | "time" | "game" | "image" | "data" | "shape";

export const CATEGORIES: readonly BlockCategory[] = ["text", "time", "game", "image", "data", "shape"];

export const CATEGORY_BLOCKS: Record<BlockCategory, readonly BlockType[]> = {
  text: ["text"],
  time: ["clock", "date", "weather"],
  game: ["cover", "title", "stats", "forgotten"],
  image: ["photo", "bonsai"],
  data: ["friends", "fortnight"],
  shape: ["line", "frame"],
};

/** How big each piece arrives, in grid cells: a shape its content fills without being edited first. */
const SIZES: Record<BlockType, [number, number]> = {
  text: [10, 2], clock: [12, 6], date: [10, 2], weather: [9, 6], cover: [8, 16], title: [12, 4],
  stats: [11, 7], photo: [12, 9], bonsai: [10, 14], friends: [8, 5], fortnight: [7, 5],
  forgotten: [12, 9], line: [10, 1], frame: [10, 6],
};

const OPTIONS: Partial<Record<BlockType, Partial<EInkBlock>>> = {
  text: { text: "", font: "serif", size: "m", align: "left", italic: false },
  date: { format: "long" },
  photo: { source: "last" },
};

/** A new piece of `type`, in the first free place on the page. */
export function newBlock(type: BlockType, blocks: EInkBlock[], text?: string): EInkBlock {
  const [w, h] = SIZES[type];
  const spot = freeSpot(blocks, w, h);
  const options = OPTIONS[type] ?? {};
  return { type, ...spot, w, h, ...options, ...(text !== undefined && type === "text" ? { text } : {}) };
}

export interface DesignTemplate {
  key: "cover" | "minimal" | "station";
  blocks: EInkBlock[];
}

/** Pages to start from: the cover of what you play, a clock to read across the room, your corner. */
export const TEMPLATES: readonly DesignTemplate[] = [
  {
    key: "cover",
    blocks: [
      { type: "cover", x: 0, y: 0, w: 9, h: 20 },
      { type: "title", x: 10, y: 1, w: 13, h: 5 },
      { type: "line", x: 10, y: 7, w: 13, h: 1 },
      { type: "stats", x: 10, y: 8, w: 13, h: 10 },
    ],
  },
  {
    key: "minimal",
    blocks: [
      { type: "clock", x: 1, y: 3, w: 22, h: 10 },
      { type: "date", x: 1, y: 14, w: 22, h: 3 },
    ],
  },
  {
    key: "station",
    blocks: [
      { type: "weather", x: 1, y: 1, w: 10, h: 7 },
      { type: "clock", x: 12, y: 1, w: 11, h: 7 },
      { type: "line", x: 1, y: 8, w: 22, h: 1 },
      { type: "bonsai", x: 1, y: 9, w: 14, h: 10 },
      { type: "fortnight", x: 16, y: 11, w: 7, h: 6 },
    ],
  },
];

export const templateDesign = (template: DesignTemplate, name: string): EInkDesign =>
  ({ id: "", name, blocks: template.blocks.map((block) => ({ ...block })) });

const TTL_MS = 30_000;
let cache: { at: number; designs: EInkDesign[] } | null = null;

/** Drops the copy after an edit, so the next frame is drawn from what was just saved. */
export function forgetEInkDesigns(): void {
  cache = null;
}

export async function einkDesigns(now = Date.now()): Promise<EInkDesign[]> {
  if (cache && now - cache.at < TTL_MS) return cache.designs;
  try {
    const designs = (await listEInkDesigns())?.designs ?? [];
    cache = { at: now, designs };
    return designs;
  } catch {
    return cache?.designs ?? [];
  }
}

/** The design on show: the chosen one, or the first while none has been chosen. */
export function chosenDesign(designs: EInkDesign[], prefs: Pick<EInkPrefs, "design">): EInkDesign | null {
  return designs.find((design) => design.id === prefs.design) ?? designs[0] ?? null;
}
