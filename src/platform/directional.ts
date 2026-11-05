export type Direction = "up" | "down" | "left" | "right";

export interface MapPoint {
  code: string;
  x: number;
  y: number;
}

const VECTORS: Record<Direction, [number, number]> = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };

/**
 * The next point when the d-pad is pressed: the closest one inside a 60° cone of the direction,
 * with points far off the axis penalised so a press feels like "the one over there".
 * Null means nothing lies that way, so focus can leave the map.
 */
export function nextPoint(from: MapPoint, points: readonly MapPoint[], direction: Direction): string | null {
  const [vx, vy] = VECTORS[direction];
  let best: string | null = null;
  let bestScore = Infinity;
  for (const point of points) {
    if (point.code === from.code) continue;
    const dx = point.x - from.x;
    const dy = point.y - from.y;
    const along = dx * vx + dy * vy;
    if (along <= 0) continue;
    const across = Math.abs(dx * vy - dy * vx);
    if (across > along * Math.tan(Math.PI / 3)) continue;
    const score = along + across * 2.2;
    if (score < bestScore) {
      bestScore = score;
      best = point.code;
    }
  }
  return best;
}

/** Dot radius that keeps 3 stations visible and 3000 stations from swallowing Europe. */
