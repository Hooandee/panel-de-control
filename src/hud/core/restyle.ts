import { GALLERY, type GalleryId } from "./gallery";
import type { HudLayout, HudPiece, PieceStyle } from "./types";

const copy = (piece: HudPiece): HudPiece => ({
  ...piece, style: { ...piece.style, ...(piece.style.colorRule ? { colorRule: { stops: piece.style.colorRule.stops.map((stop) => ({ ...stop })) } } : {}) },
});

/** The template piece a piece borrows its look from: same metric and shape, then same shape, then same metric, then the template's body piece. */
function donorFor(piece: HudPiece, template: HudPiece[]): HudPiece {
  const exact = template.find((donor) => donor.metric === piece.metric && donor.shape === piece.shape);
  const shape = template.find((donor) => donor.shape === piece.shape);
  const metric = piece.kind === "metric" ? template.find((donor) => donor.metric === piece.metric) : undefined;
  return exact ?? shape ?? metric ?? template[Math.min(1, template.length - 1)];
}

/**
 * Restyles every piece with a template's font, palette, plates and shadows while keeping what
 * each piece shows (metric, shape, text) and where it sits. Stacked designs also take the
 * template's spacing so joined plates stay joined.
 */
export function applyTemplateStyle(layout: HudLayout, id: GalleryId): HudLayout {
  const source = GALLERY[id];
  const scrim = !!source.pieces[0]?.style.scrim;
  const firstOfGroup = new Set<string>();
  const seen = new Set<string>();
  for (const piece of layout.pieces) {
    const key = piece.group ?? `anchor:${piece.anchor}`;
    if (!seen.has(key)) { seen.add(key); firstOfGroup.add(piece.id); }
  }
  const pieces = layout.pieces.map((piece) => {
    const donor = donorFor(piece, source.pieces);
    const next = copy(piece);
    const { label: _label, unit: _unit, colorRule: _rule, grid: _grid, scrim: _scrim, ...look } = donor.style;
    const style: PieceStyle = { ...look, label: piece.style.label, unit: piece.style.unit };
    if (piece.kind === "metric" && donor.style.colorRule && donor.metric === piece.metric) style.colorRule = { stops: donor.style.colorRule.stops.map((stop) => ({ ...stop })) };
    if (piece.shape === "graph" && donor.style.grid) style.grid = donor.style.grid;
    if (scrim && layout.mode === "stack" && firstOfGroup.has(piece.id)) style.scrim = true;
    next.style = style;
    return next;
  });
  const next: HudLayout = { ...layout, pieces };
  if (layout.mode === "stack") {
    if (source.flow) next.flow = source.flow; else delete next.flow;
    if (source.gap !== undefined) next.gap = source.gap; else delete next.gap;
  }
  return next;
}

/** Starts the design over from a template, keeping its id and name. */
export function replaceWithTemplate(layout: HudLayout, id: GalleryId): HudLayout {
  const source = GALLERY[id];
  const pieces = source.pieces.map(copy);
  const next: HudLayout = { id: layout.id, name: layout.name, mode: source.mode, pieces };
  if (source.flow) next.flow = source.flow;
  if (source.gap !== undefined) next.gap = source.gap;
  return next;
}
