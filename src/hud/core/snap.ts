export interface Box { left: number; top: number; width: number; height: number }

export interface Snap { dx: number; dy: number; guides: { x: number[]; y: number[] } }

/** Screen edges, the safe margin and the middle, as fractions of the screen. */
const SCREEN_LINES = [0, 0.025, 0.5, 0.975, 1];
/** How close an edge must come to a line to land on it, as a fraction of the screen; the stage passes a few pixels instead. */
export const SNAP_THRESHOLD = 0.006;

type Side = { start: (b: Box) => number; size: (b: Box) => number; crossStart: (b: Box) => number; crossSize: (b: Box) => number };
const X: Side = { start: (b) => b.left, size: (b) => b.width, crossStart: (b) => b.top, crossSize: (b) => b.height };
const Y: Side = { start: (b) => b.top, size: (b) => b.height, crossStart: (b) => b.left, crossSize: (b) => b.width };

const overlaps = (a: Box, b: Box, side: Side) =>
  side.crossStart(a) < side.crossStart(b) + side.crossSize(b) && side.crossStart(b) < side.crossStart(a) + side.crossSize(a);

/** The gaps already used between neighbours side by side on this axis: a piece can repeat one of them. */
function gapsOf(others: Box[], side: Side): number[] {
  const gaps = new Set<number>();
  for (const a of others) {
    for (const b of others) {
      const gap = side.start(b) - (side.start(a) + side.size(a));
      if (a !== b && gap > 0.001 && gap < 0.2 && overlaps(a, b, side)) gaps.add(Math.round(gap * 10000) / 10000);
    }
  }
  return [...gaps];
}

function axis(moving: Box, others: Box[], side: Side, threshold: number) {
  const start = side.start(moving), size = side.size(moving);
  // Each candidate says where the moving piece's start would go, and which line to draw.
  const candidates: { at: number; line: number }[] = [];
  const edges = [0, size / 2, size];
  for (const line of [...SCREEN_LINES, ...others.flatMap((b) => [side.start(b), side.start(b) + side.size(b) / 2, side.start(b) + side.size(b)])]) {
    for (const edge of edges) candidates.push({ at: line - edge, line });
  }
  const gaps = gapsOf(others, side);
  for (const b of others.filter((other) => overlaps(moving, other, side))) {
    for (const gap of gaps) {
      candidates.push({ at: side.start(b) + side.size(b) + gap, line: side.start(b) + side.size(b) + gap });
      candidates.push({ at: side.start(b) - gap - size, line: side.start(b) - gap });
    }
  }
  let best: { delta: number; line: number } | null = null;
  for (const { at, line } of candidates) {
    const delta = at - start;
    if (Math.abs(delta) <= threshold && (!best || Math.abs(delta) < Math.abs(best.delta))) best = { delta, line };
  }
  return best;
}

/**
 * How far to nudge a dragged piece so an edge or its centre sits on a nearby line, or so it keeps the same gap to a
 * neighbour as other pieces keep between them. The threshold is per axis, so it stays a few pixels on any stage.
 */
export function snapBox(moving: Box, others: Box[], threshold: number | { x: number; y: number } = SNAP_THRESHOLD): Snap {
  const t = typeof threshold === "number" ? { x: threshold, y: threshold } : threshold;
  const x = axis(moving, others, X, t.x);
  const y = axis(moving, others, Y, t.y);
  return { dx: x?.delta ?? 0, dy: y?.delta ?? 0, guides: { x: x ? [x.line] : [], y: y ? [y.line] : [] } };
}
