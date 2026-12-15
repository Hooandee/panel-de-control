// Where the pieces of a design sit. The panel is 648x480 and the grid is 24 x 20, so a cell is a
// round 27 x 24 px: every rectangle lands on whole pixels, which a 1-bit panel needs.

import type { EInkBlock } from "../../api";
import { EINK_HEIGHT, EINK_WIDTH } from "./frame";

export const COLUMNS = 24;
export const ROWS = 20;
export const CELL_W = EINK_WIDTH / COLUMNS;
export const CELL_H = EINK_HEIGHT / ROWS;
/** The backend keeps the same ceiling: a design is a page, not a collage. */
export const MAX_BLOCKS = 24;

export interface Cells {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

const whole = (value: number) => (Number.isFinite(value) ? Math.round(value) : 0);
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

/** The same rules the backend applies: at least one cell, always wholly on the grid. */
export function clampCells(cells: Cells): Cells {
  const w = clamp(whole(cells.w), 1, COLUMNS);
  const h = clamp(whole(cells.h), 1, ROWS);
  return { x: clamp(whole(cells.x), 0, COLUMNS - w), y: clamp(whole(cells.y), 0, ROWS - h), w, h };
}

export function rectOf(cells: Cells): Rect {
  const { x, y, w, h } = clampCells(cells);
  return { x: x * CELL_W, y: y * CELL_H, w: w * CELL_W, h: h * CELL_H };
}

export function moveBlock(block: EInkBlock, dx: number, dy: number): EInkBlock {
  return { ...block, ...clampCells({ ...block, x: block.x + dx, y: block.y + dy }) };
}

/** Grows or shrinks from the top left corner, which stays put. */
export function resizeBlock(block: EInkBlock, dw: number, dh: number): EInkBlock {
  const x = clamp(whole(block.x), 0, COLUMNS - 1);
  const y = clamp(whole(block.y), 0, ROWS - 1);
  return { ...block, x, y, w: clamp(whole(block.w + dw), 1, COLUMNS - x), h: clamp(whole(block.h + dh), 1, ROWS - y) };
}

export function overlap(a: Cells, b: Cells): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/**
 * The first free place for a new piece, reading the grid as a page: left to right, top to bottom.
 * With no room left it goes to the middle, where the user can see it and move it away.
 */
export function freeSpot(blocks: Cells[], w: number, h: number): { x: number; y: number } {
  const size = clampCells({ x: 0, y: 0, w, h });
  for (let y = 0; y <= ROWS - size.h; y++) {
    for (let x = 0; x <= COLUMNS - size.w; x++) {
      const spot = { x, y, w: size.w, h: size.h };
      if (!blocks.some((block) => overlap(spot, block))) return { x, y };
    }
  }
  return { x: Math.floor((COLUMNS - size.w) / 2), y: Math.floor((ROWS - size.h) / 2) };
}

/**
 * The biggest page that fits a box, keeping the panel's shape. A page drawn larger than the box it
 * sits in would spill out of the editor's dialog and over what Steam paints behind it; an unmeasured
 * box (the first frame) gets the panel's own size.
 */
export function fitPage(area: { width: number; height: number }): { width: number; height: number } {
  const scale = Math.min((area.width || EINK_WIDTH) / EINK_WIDTH, (area.height || EINK_HEIGHT) / EINK_HEIGHT);
  return { width: Math.max(1, Math.floor(EINK_WIDTH * scale)), height: Math.max(1, Math.floor(EINK_HEIGHT * scale)) };
}

/** Moves a piece one place along the painting order; the result says where it ended up. */
export function reorder<T>(blocks: T[], index: number, step: number): { blocks: T[]; index: number } {
  const target = index + step;
  if (index < 0 || index >= blocks.length || target < 0 || target >= blocks.length) return { blocks, index };
  const next = [...blocks];
  [next[index], next[target]] = [next[target], next[index]];
  return { blocks: next, index: target };
}
