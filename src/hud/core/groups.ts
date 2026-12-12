import { DEFAULT_GAP } from "./limits";
import type { Anchor, Capabilities, HudLayout, HudPiece, MetricId, PieceStyle } from "./types";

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

/** Pieces stacked together share this key: their named group, else the corner they hang from. */
export const groupKey = (piece: HudPiece): string => piece.group ?? `anchor:${piece.anchor}`;

type Rule = NonNullable<PieceStyle["colorRule"]>;

export const cloneColorRule = (rule: Rule): Rule => ({ stops: rule.stops.map((stop) => ({ ...stop })) });

export const cloneStyle = (style: PieceStyle): PieceStyle => ({
  ...style, ...(style.colorRule ? { colorRule: cloneColorRule(style.colorRule) } : {}),
});

export const clonePiece = (piece: HudPiece): HudPiece => ({ ...piece, style: cloneStyle(piece.style) });

const LOCAL: ReadonlySet<MetricId> = new Set(["clock", "date"]);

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
export function drawnPieces(layout: HudLayout, capabilities?: Capabilities, missingReading?: MetricId): HudPiece[] {
  const gone = new Set<string>();
  const candidates: HudPiece[] = [];
  for (const piece of layout.pieces) {
    const shown = effectivePiece(piece, capabilities);
    if (!shown || (missingReading && shown.metric === missingReading)) gone.add(piece.id);
    else if (!piece.hidden) candidates.push(shown);
  }
  return candidates.filter(piece => !piece.pairWith || !gone.has(piece.pairWith));
}

/** Stack mode lines pieces up in flex groups placed at their first piece; free mode places each piece alone. */
export function groupsOf(source: HudLayout, capabilities?: Capabilities, missingReading?: MetricId): PieceGroup[] {
  const layout = { ...source, pieces: drawnPieces(source, capabilities, missingReading) };
  const flow = layout.flow ?? "row";
  const gap = layout.gap ?? DEFAULT_GAP;
  if (layout.mode === "free") {
    return layout.pieces.map((piece) => ({ key: piece.id, x: piece.x, y: piece.y, anchor: piece.anchor, flow, gap, pieces: [piece] }));
  }
  const groups = new Map<string, PieceGroup>();
  for (const piece of layout.pieces) {
    const key = groupKey(piece);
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
