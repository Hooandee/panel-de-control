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

/** The piece as drawn on this machine: its own metric, its fallback when the sensor is missing, or null when it has nothing to show. */
export function effectivePiece(piece: HudPiece, capabilities: Capabilities | undefined): HudPiece | null {
  if (!isUnsupported(piece, capabilities)) return piece;
  if (!piece.fallback) return null;
  // A color rule is tuned to its own metric's scale and a label override names the missing metric, so the substitute drops both.
  const { fallback, style, text: _label, ...rest } = piece;
  const { colorRule: _rule, ...plain } = style;
  const swapped = { ...rest, metric: fallback, style: plain };
  return isUnsupported(swapped, capabilities) ? null : swapped;
}

/** What is drawn: hidden pieces go, unsupported ones swap to their fallback or go, and a piece paired with one the machine cannot show goes too. */
export function drawnPieces(layout: HudLayout, capabilities?: Capabilities): HudPiece[] {
  const gone = new Set(layout.pieces.filter((piece) => !effectivePiece(piece, capabilities)).map((piece) => piece.id));
  const out: HudPiece[] = [];
  for (const piece of layout.pieces) {
    if (piece.hidden || (piece.pairWith && gone.has(piece.pairWith))) continue;
    const shown = effectivePiece(piece, capabilities);
    if (shown) out.push(shown);
  }
  return out;
}

/** Stack mode lines pieces up in flex groups placed at their first piece; free mode places each piece alone. */
export function groupsOf(source: HudLayout, capabilities?: Capabilities): PieceGroup[] {
  const layout = { ...source, pieces: drawnPieces(source, capabilities) };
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
  for (const piece of drawnPieces(layout, capabilities)) {
    if (piece.kind === "metric" && piece.metric && !LOCAL.has(piece.metric)) metrics.add(piece.metric);
  }
  return [...metrics];
}
