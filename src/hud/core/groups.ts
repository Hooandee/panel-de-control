import type { Anchor, HudLayout, HudPiece, MetricId } from "./types";

export interface PieceGroup {
  key: string;
  x: number;
  y: number;
  anchor: Anchor;
  pieces: HudPiece[];
}

const LOCAL: ReadonlySet<MetricId> = new Set(["clock"]);

/** Stack mode lines pieces up in flex groups placed at their first piece; free mode places each piece alone. */
export function groupsOf(layout: HudLayout): PieceGroup[] {
  if (layout.mode === "free") {
    return layout.pieces.map((piece) => ({ key: piece.id, x: piece.x, y: piece.y, anchor: piece.anchor, pieces: [piece] }));
  }
  const groups = new Map<string, PieceGroup>();
  for (const piece of layout.pieces) {
    const key = piece.group ?? `anchor:${piece.anchor}`;
    const group = groups.get(key);
    if (group) group.pieces.push(piece);
    else groups.set(key, { key, x: piece.x, y: piece.y, anchor: piece.anchor, pieces: [piece] });
  }
  return [...groups.values()];
}

export function metricsOf(layout: HudLayout): MetricId[] {
  const metrics = new Set<MetricId>();
  for (const piece of layout.pieces) {
    if (piece.kind === "metric" && piece.metric && !LOCAL.has(piece.metric)) metrics.add(piece.metric);
  }
  return [...metrics];
}
