import { DEFAULT_GALLERY, GALLERY, galleryIdOf, type GalleryId } from "./gallery";
import { clonePiece, cloneStyle, groupKey } from "./groups";
import { MAX_LAYOUTS, MAX_PIECES } from "./limits";
import { resolveLayout } from "./restyle";
import type { Anchor, HudLayout, HudPiece, HudSettings, MetricId, PieceStyle, Shape } from "./types";

const MAX_NAME = 40;

export type PieceSpec = { kind: "metric"; metric: MetricId; shape?: Shape } | { kind: "text"; text: string };

export const DEFAULT_STYLE: PieceStyle = {
  font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "soft", label: true, unit: true,
};

const FREE_COLUMNS = [0.03, 0.15, 0.27, 0.39, 0.51, 0.63, 0.75, 0.87];
const FREE_ROWS = [0.04, 0.1, 0.16, 0.22, 0.28, 0.34, 0.4, 0.46, 0.52, 0.58, 0.64, 0.7, 0.76, 0.82, 0.88];
const NEAR_X = 0.08;
const NEAR_Y = 0.05;
const DUPLICATE_OFFSET = 0.02;
const UNMEASURED_STEP = 0.06;
const BESIDE_OFFSET = 0.07;

const clamp = (value: number) => Math.min(1, Math.max(0, value));

export function newId(prefix: string, existing: Iterable<string>): string {
  const taken = new Set(existing);
  let n = 1;
  while (taken.has(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
}

function withLayout(settings: HudSettings, layout: HudLayout): { settings: HudSettings; layoutId: string } | null {
  if (Object.keys(settings.layouts).length >= MAX_LAYOUTS) return null;
  return { settings: { ...settings, active: layout.id, layouts: { ...settings.layouts, [layout.id]: layout } }, layoutId: layout.id };
}

export function forkGallery(settings: HudSettings, id: GalleryId, name: string) {
  // The template in use is copied as it is drawn, with the style it wears.
  const source = settings.active === `gallery:${id}` ? resolveLayout(settings) : GALLERY[id];
  const layoutId = newId("mine-", Object.keys(settings.layouts));
  return withLayout(settings, { id: layoutId, name: name.trim().slice(0, MAX_NAME), mode: source.mode, ...(source.flow ? { flow: source.flow } : {}), ...(source.gap !== undefined ? { gap: source.gap } : {}), pieces: source.pieces.map(clonePiece) });
}

export function editActiveLayout(settings: HudSettings, copyName: (id: GalleryId) => string) {
  const active = settings.layouts[settings.active];
  if (active) return { layout: active, created: false };
  const id = galleryIdOf(settings.active) ?? DEFAULT_GALLERY;
  const fork = forkGallery(settings, id, copyName(id));
  return fork ? { layout: fork.settings.layouts[fork.layoutId], created: true } : null;
}

export function newLayout(settings: HudSettings, name: string) {
  const layoutId = newId("mine-", Object.keys(settings.layouts));
  return withLayout(settings, { id: layoutId, name: name.trim().slice(0, MAX_NAME), mode: "free", pieces: [] });
}

export function deleteLayout(settings: HudSettings, id: string): HudSettings {
  const layouts = { ...settings.layouts };
  delete layouts[id];
  return { ...settings, layouts, active: settings.active === id ? `gallery:${DEFAULT_GALLERY}` : settings.active };
}

export function renameLayout(settings: HudSettings, id: string, name: string): HudSettings {
  const layout = settings.layouts[id];
  if (!layout) return settings;
  return { ...settings, layouts: { ...settings.layouts, [id]: { ...layout, name: name.trim().slice(0, MAX_NAME) || layout.name } } };
}

function freeSpot(pieces: HudPiece[]): { x: number; y: number } {
  for (const y of FREE_ROWS) {
    for (const x of FREE_COLUMNS) {
      if (!pieces.some((piece) => Math.abs(piece.x - x) < NEAR_X && Math.abs(piece.y - y) < NEAR_Y)) return { x, y };
    }
  }
  return { x: FREE_COLUMNS[0], y: FREE_ROWS[0] };
}

/** `near` is the selected piece: a stacked piece joins its group right after it, a free one lands beside it. */
export function addPiece(layout: HudLayout, spec: PieceSpec, near?: string): { layout: HudLayout; id: string } {
  const id = newId(spec.kind === "metric" ? `${spec.metric}-` : "text-", layout.pieces.map((piece) => piece.id));
  if (layout.pieces.length >= MAX_PIECES) return { layout, id: "" };
  const anchorIndex = layout.pieces.findIndex((piece) => piece.id === near);
  const reference = anchorIndex >= 0 ? layout.pieces[anchorIndex] : layout.pieces[layout.pieces.length - 1];
  // A new piece borrows the look of its neighbour, but not its value colors: those belong to that metric.
  const style: PieceStyle = { ...(reference ? cloneStyle(reference.style) : DEFAULT_STYLE) };
  delete style.colorRule;
  const beside = reference && layout.mode === "free" && anchorIndex >= 0 ? { x: reference.x, y: clamp(reference.y + BESIDE_OFFSET) } : null;
  const crowded = beside && layout.pieces.some((piece) => Math.abs(piece.x - beside.x) < NEAR_X / 2 && Math.abs(piece.y - beside.y) < NEAR_Y / 2);
  const place = layout.mode === "stack" && reference
    ? { x: reference.x, y: reference.y, anchor: reference.anchor, group: groupKey(reference).startsWith("anchor:") ? undefined : reference.group }
    : { ...(beside && !crowded ? beside : freeSpot(layout.pieces)), anchor: "tl" as Anchor, group: undefined };
  const piece: HudPiece = spec.kind === "metric"
    ? { id, kind: "metric", metric: spec.metric, shape: spec.shape ?? "text", ...place, style }
    : { id, kind: "text", text: spec.text.slice(0, 60), shape: "text", ...place, style };
  if (piece.group === undefined) delete piece.group;
  const pieces = [...layout.pieces];
  pieces.splice(layout.mode === "stack" && anchorIndex >= 0 ? anchorIndex + 1 : pieces.length, 0, piece);
  return { layout: { ...layout, pieces }, id };
}

function mapPieces(layout: HudLayout, test: (piece: HudPiece) => boolean, change: (piece: HudPiece) => HudPiece): HudLayout {
  return { ...layout, pieces: layout.pieces.map((piece) => (test(piece) ? change(piece) : piece)) };
}

function targets(layout: HudLayout, id: string): (piece: HudPiece) => boolean {
  const piece = layout.pieces.find((candidate) => candidate.id === id);
  if (!piece) return () => false;
  if (layout.mode === "free") return (candidate) => candidate.id === id;
  const key = groupKey(piece);
  return (candidate) => groupKey(candidate) === key;
}

/** How many pieces move together with this one (its whole group while the design stacks them). */
export function movesWith(layout: HudLayout, id: string): number {
  return layout.pieces.filter(targets(layout, id)).length;
}

export function removePiece(layout: HudLayout, id: string): HudLayout {
  return { ...layout, pieces: layout.pieces.filter((piece) => piece.id !== id) };
}

export function duplicatePiece(layout: HudLayout, id: string): { layout: HudLayout; id: string } {
  const index = layout.pieces.findIndex((piece) => piece.id === id);
  if (index < 0 || layout.pieces.length >= MAX_PIECES) return { layout, id: "" };
  const source = layout.pieces[index];
  const copyId = newId(`${id.replace(/-\d+$/, "")}-`, layout.pieces.map((piece) => piece.id));
  const copy = { ...clonePiece(source), id: copyId };
  if (layout.mode === "free") {
    copy.x = clamp(source.x + DUPLICATE_OFFSET);
    copy.y = clamp(source.y + DUPLICATE_OFFSET);
  }
  const pieces = [...layout.pieces];
  pieces.splice(index + 1, 0, copy);
  return { layout: { ...layout, pieces }, id: copyId };
}

export function movePiece(layout: HudLayout, id: string, dx: number, dy: number): HudLayout {
  return mapPieces(layout, targets(layout, id), (piece) => ({ ...piece, x: clamp(piece.x + dx), y: clamp(piece.y + dy) }));
}

export function setAnchor(layout: HudLayout, id: string, anchor: Anchor): HudLayout {
  return mapPieces(layout, targets(layout, id), (piece) => ({ ...piece, anchor }));
}

export function setStyle(layout: HudLayout, id: string, patch: Partial<PieceStyle>): HudLayout {
  return mapPieces(layout, (piece) => piece.id === id, (piece) => ({ ...piece, style: { ...piece.style, ...patch } }));
}

export function setShape(layout: HudLayout, id: string, shape: Shape): HudLayout {
  return mapPieces(layout, (piece) => piece.id === id, (piece) => ({ ...piece, shape }));
}

export function setText(layout: HudLayout, id: string, text: string): HudLayout {
  return mapPieces(layout, (piece) => piece.id === id && piece.kind === "text", (piece) => ({ ...piece, text: text.slice(0, 60) }));
}

export function setMetric(layout: HudLayout, id: string, metric: MetricId): HudLayout {
  if (layout.pieces.find((piece) => piece.id === id)?.metric === metric) return layout;
  return mapPieces(layout, (piece) => piece.id === id && piece.kind === "metric" && piece.metric !== metric, (piece) => {
    const { text: _text, fallback: _fallback, ...rest } = piece;
    const style = { ...piece.style };
    delete style.colorRule;
    return { ...rest, metric, style };
  });
}

/** The name drawn in front of a metric's value; empty goes back to the metric's own. */
export function setLabel(layout: HudLayout, id: string, label: string): HudLayout {
  return mapPieces(layout, (piece) => piece.id === id && piece.kind === "metric", (piece) => {
    const { text: _text, ...rest } = piece;
    return label ? { ...rest, text: label.slice(0, 60) } : rest;
  });
}

/** The shadow plate behind a stacked group is read from its first piece, so that is where it is set. */
export function setScrim(layout: HudLayout, id: string, on: boolean): HudLayout {
  const piece = layout.pieces.find((candidate) => candidate.id === id);
  if (!piece) return layout;
  const first = layout.mode === "stack" ? layout.pieces.find((candidate) => groupKey(candidate) === groupKey(piece)) ?? piece : piece;
  return mapPieces(layout, (candidate) => candidate.id === first.id, (candidate) => {
    const style = { ...candidate.style };
    if (on) style.scrim = true; else delete style.scrim;
    return { ...candidate, style };
  });
}

export function reorder(layout: HudLayout, id: string, delta: -1 | 1): HudLayout {
  const index = layout.pieces.findIndex((piece) => piece.id === id);
  if (index < 0) return layout;
  const key = groupKey(layout.pieces[index]);
  let other = index + delta;
  while (other >= 0 && other < layout.pieces.length && groupKey(layout.pieces[other]) !== key) other += delta;
  if (other < 0 || other >= layout.pieces.length) return layout;
  const pieces = [...layout.pieces];
  [pieces[index], pieces[other]] = [pieces[other], pieces[index]];
  return { ...layout, pieces };
}

/** Going free needs each piece's on-screen anchor point, which only the drawn canvas knows. */
export function setMode(layout: HudLayout, mode: HudLayout["mode"], measured: Record<string, { x: number; y: number }> = {}): HudLayout {
  if (mode === layout.mode) return layout;
  if (mode === "stack") return { ...layout, mode };
  const seen = new Map<string, number>();
  const pieces = layout.pieces.map((piece) => {
    const at = measured[piece.id];
    if (at) return { ...piece, x: clamp(at.x), y: clamp(at.y) };
    const key = groupKey(piece);
    const index = seen.get(key) ?? 0;
    seen.set(key, index + 1);
    return { ...piece, x: clamp(piece.x + index * UNMEASURED_STEP) };
  });
  return { ...layout, mode, pieces };
}
