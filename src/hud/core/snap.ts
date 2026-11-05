export interface Box { left: number; top: number; width: number; height: number }

export interface Snap { dx: number; dy: number; guides: { x: number[]; y: number[] } }

/** Screen edges, the safe margin and the middle, as fractions of the screen. */
const SCREEN_LINES = [0, 0.025, 0.5, 0.975, 1];
export const SNAP_THRESHOLD = 0.015;

function axis(start: number, size: number, others: Box[], startOf: (b: Box) => number, sizeOf: (b: Box) => number, threshold: number) {
  const lines = [...SCREEN_LINES, ...others.flatMap((b) => [startOf(b), startOf(b) + sizeOf(b) / 2, startOf(b) + sizeOf(b)])];
  const edges = [start, start + size / 2, start + size];
  let best: { delta: number; line: number } | null = null;
  for (const line of lines) {
    for (const edge of edges) {
      const delta = line - edge;
      if (Math.abs(delta) <= threshold && (!best || Math.abs(delta) < Math.abs(best.delta))) best = { delta, line };
    }
  }
  return best;
}

/** How far to nudge a dragged piece so one of its edges or its centre sits on a nearby line. */
export function snapBox(moving: Box, others: Box[], threshold = SNAP_THRESHOLD): Snap {
  const x = axis(moving.left, moving.width, others, (b) => b.left, (b) => b.width, threshold);
  const y = axis(moving.top, moving.height, others, (b) => b.top, (b) => b.height, threshold);
  return { dx: x?.delta ?? 0, dy: y?.delta ?? 0, guides: { x: x ? [x.line] : [], y: y ? [y.line] : [] } };
}
