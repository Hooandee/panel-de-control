import { DEFAULT_STYLE, setStyle } from "./editor";
import { GALLERY } from "./gallery";
import type { HudLayout, Shape } from "./types";

export const MIN_SIZE = 1;
export const MAX_SIZE = 20;
/** The sizes the quick-size button walks through, percent of the screen height (small to extra large). */
export const QUICK_SIZES = [1.6, 2.2, 3, 4, 5.5] as const;

const round = (value: number) => Math.round(value * 10) / 10;
const clampSize = (value: number) => Math.min(MAX_SIZE, Math.max(MIN_SIZE, round(value)));

/** A corner handle dragged by (dx, dy) pixels grows or shrinks the piece in proportion to its drawn box. */
export function resizeSize(start: number, box: { width: number; height: number }, drag: { dx: number; dy: number }): number {
  if (box.width <= 0 || box.height <= 0) return start;
  const ratio = 1 + (drag.dx / box.width + drag.dy / box.height) / 2;
  return clampSize(start * Math.max(0.1, ratio));
}

/** The next preset above the current size; past the largest, back to the smallest. */
export function nextQuickSize(size: number): number {
  return QUICK_SIZES.find((preset) => preset > size + 0.05) ?? QUICK_SIZES[0];
}

export function scaleSizes(layout: HudLayout, factor: number): HudLayout {
  return { ...layout, pieces: layout.pieces.map((piece) => ({ ...piece, style: { ...piece.style, size: clampSize(piece.style.size * factor) } })) };
}

export function setSize(layout: HudLayout, id: string, size: number): HudLayout {
  return setStyle(layout, id, { size: clampSize(size) });
}

/** Every piece drawn in the same shape as this one takes its size: a column of pills all alike. */
export function matchSizes(layout: HudLayout, id: string): HudLayout {
  const source = layout.pieces.find((piece) => piece.id === id);
  if (!source) return layout;
  return { ...layout, pieces: layout.pieces.map((piece) => (piece.shape === source.shape && piece.kind === source.kind ? { ...piece, style: { ...piece.style, size: source.style.size } } : piece)) };
}

/** The size the templates give a shape (their median), so «por defecto» reads the same in every design. */
const SHAPE_SIZE: Partial<Record<Shape, number>> = (() => {
  const sizes = new Map<Shape, number[]>();
  for (const layout of Object.values(GALLERY)) for (const piece of layout.pieces) sizes.set(piece.shape, [...(sizes.get(piece.shape) ?? []), piece.style.size]);
  return Object.fromEntries([...sizes].map(([shape, list]) => [shape, [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)]]));
})();

export const defaultSize = (shape: Shape): number => SHAPE_SIZE[shape] ?? DEFAULT_STYLE.size;

export function resetSize(layout: HudLayout, id: string): HudLayout {
  const piece = layout.pieces.find((candidate) => candidate.id === id);
  return piece ? setSize(layout, id, defaultSize(piece.shape)) : layout;
}

export function resetSizes(layout: HudLayout): HudLayout {
  return { ...layout, pieces: layout.pieces.map((piece) => ({ ...piece, style: { ...piece.style, size: clampSize(defaultSize(piece.shape)) } })) };
}
