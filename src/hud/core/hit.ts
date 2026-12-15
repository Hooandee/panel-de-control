import type { Box } from "./snap";

/**
 * The piece a press lands on, forgiving to a finger: the smallest piece under it, else the nearest one within `reach`
 * (fractions of the stage, per axis). Small pieces win over the larger ones they sit on.
 */
export function pieceAt(boxes: Record<string, Box>, x: number, y: number, reach: { x: number; y: number }): string | null {
  let best: string | null = null;
  let bestScore = Infinity;
  for (const [id, box] of Object.entries(boxes)) {
    const dx = Math.max(box.left - x, 0, x - (box.left + box.width)) / reach.x;
    const dy = Math.max(box.top - y, 0, y - (box.top + box.height)) / reach.y;
    const distance = Math.hypot(dx, dy);
    if (distance > 1) continue;
    // Inside: the smallest box. Outside: the nearest edge, after any box the press is inside.
    const score = distance === 0 ? box.width * box.height : 10 + distance;
    if (score < bestScore) { bestScore = score; best = id; }
  }
  return best;
}
