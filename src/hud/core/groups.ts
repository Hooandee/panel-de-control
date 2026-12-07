import type { Anchor, Capabilities, HudLayout, HudPiece, MetricId } from "./types";

export interface PieceGroup {
  key: string;
  x: number;
  y: number;
  anchor: Anchor;
  flow: "row" | "column";
  /** Percent of the screen height between pieces. */
  gap: number;
  pieces: HudPiece[];
}

export const DEFAULT_GAP = 0.8;

const LOCAL: ReadonlySet<MetricId> = new Set(["clock"]);

/**
 * The machine has no sensor for the piece's metric (`false`, not merely no value yet): the piece is not drawn.
 * An empty capability map, or a metric it does not name, means nothing is known to be missing.
 */
export function isUnsupported(piece: HudPiece, capabilities: Capabilities | undefined): boolean {
  return piece.kind === "metric" && !!piece.metric && capabilities?.[piece.metric] === false;
}

/** Stack mode lines pieces up in flex groups placed at their first piece; free mode places each piece alone. */
export function groupsOf(source: HudLayout, capabilities?: Capabilities): PieceGroup[] {
  const skipped = (piece: HudPiece) => piece.hidden || isUnsupported(piece, capabilities);
  const layout = source.pieces.some(skipped) ? { ...source, pieces: source.pieces.filter((piece) => !skipped(piece)) } : source;
  const flow = layout.flow ?? "row";
  const gap = layout.gap ?? DEFAULT_GAP;
  if (layout.mode === "free") {
    return layout.pieces.map((piece) => ({ key: piece.id, x: piece.x, y: piece.y, anchor: piece.anchor, flow, gap, pieces: [piece] }));
  }
  const groups = new Map<string, PieceGroup>();
  for (const piece of layout.pieces) {
    const key = piece.group ?? `anchor:${piece.anchor}`;
    const group = groups.get(key);
    if (group) group.pieces.push(piece);
    else groups.set(key, { key, x: piece.x, y: piece.y, anchor: piece.anchor, flow, gap, pieces: [piece] });
  }
  return [...groups.values()];
}

export function metricsOf(layout: HudLayout, capabilities?: Capabilities): MetricId[] {
  const metrics = new Set<MetricId>();
  for (const piece of layout.pieces) {
    if (piece.hidden || isUnsupported(piece, capabilities)) continue;
    if (piece.kind === "metric" && piece.metric && !LOCAL.has(piece.metric)) metrics.add(piece.metric);
  }
  return [...metrics];
}
