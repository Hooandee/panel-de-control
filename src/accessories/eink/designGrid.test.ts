import { describe, expect, it } from "vitest";

import type { EInkBlock } from "../../api";
import { CELL_H, CELL_W, COLUMNS, ROWS, clampCells, fitPage, freeSpot, moveBlock, overlap, rectOf, reorder, resizeBlock } from "./designGrid";

const block = (over: Partial<EInkBlock> = {}): EInkBlock => ({ type: "clock", x: 0, y: 0, w: 4, h: 2, ...over });

describe("the grid a design is laid out on", () => {
  it("covers the panel exactly, with whole pixels in every cell", () => {
    expect([CELL_W, CELL_H]).toEqual([27, 24]);
    expect(rectOf({ x: COLUMNS - 2, y: ROWS - 1, w: 2, h: 1 })).toEqual({ x: 594, y: 456, w: 54, h: 24 });
  });

  it("pulls anything off the grid back onto it, and never below one cell", () => {
    expect(clampCells({ x: -5, y: 40, w: 0, h: 99 })).toEqual({ x: 0, y: 0, w: 1, h: 20 });
    expect(clampCells({ x: 22, y: 0, w: 6, h: 2 })).toEqual({ x: 18, y: 0, w: 6, h: 2 });
    expect(clampCells({ x: Number.NaN, y: 3.4, w: 2, h: 2 })).toMatchObject({ x: 0, y: 3 });
  });

  it("moves and resizes in whole cells, stopping at the edges", () => {
    expect(moveBlock(block(), -1, -1)).toMatchObject({ x: 0, y: 0 });
    expect(moveBlock(block({ x: 19 }), 2, 0)).toMatchObject({ x: 20 });
    expect(resizeBlock(block({ x: 20 }), 10, 0)).toMatchObject({ x: 20, w: 4 });
    expect(resizeBlock(block(), -9, -9)).toMatchObject({ w: 1, h: 1 });
    expect(resizeBlock(block(), 1, 1)).toMatchObject({ w: 5, h: 3 });
  });

  it("drops a new piece in the first free place, reading the page", () => {
    expect(freeSpot([], 6, 3)).toEqual({ x: 0, y: 0 });
    expect(freeSpot([{ x: 0, y: 0, w: 12, h: 3 }], 6, 3)).toEqual({ x: 12, y: 0 });
    expect(freeSpot([{ x: 0, y: 0, w: COLUMNS, h: 4 }], 6, 3)).toEqual({ x: 0, y: 4 });
    // A full page still accepts a piece: in the middle, where it can be seen and moved.
    expect(freeSpot([{ x: 0, y: 0, w: COLUMNS, h: ROWS }], 6, 2)).toEqual({ x: 9, y: 9 });
  });

  it("never draws the page bigger than the room it was given", () => {
    const panel = { width: 648, height: 480 };
    expect(fitPage(panel)).toEqual(panel);
    expect(fitPage({ width: 0, height: 0 })).toEqual(panel);
    for (const area of [{ width: 400, height: 900 }, { width: 2000, height: 300 }, { width: 700, height: 460 }]) {
      const page = fitPage(area);
      expect(page.width).toBeLessThanOrEqual(area.width);
      expect(page.height).toBeLessThanOrEqual(area.height);
      expect(page.width / page.height).toBeCloseTo(648 / 480, 1);
    }
  });

  it("knows when two pieces share paper", () => {
    expect(overlap({ x: 0, y: 0, w: 4, h: 4 }, { x: 4, y: 0, w: 4, h: 4 })).toBe(false);
    expect(overlap({ x: 0, y: 0, w: 4, h: 4 }, { x: 3, y: 3, w: 4, h: 4 })).toBe(true);
  });

  it("walks a piece along the painting order and follows it", () => {
    expect(reorder(["a", "b", "c"], 0, 1)).toEqual({ blocks: ["b", "a", "c"], index: 1 });
    expect(reorder(["a", "b", "c"], 2, 1)).toEqual({ blocks: ["a", "b", "c"], index: 2 });
    expect(reorder(["a", "b", "c"], 0, -1).index).toBe(0);
  });
});
