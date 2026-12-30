import { cloneColorRule, clonePiece, groupKey } from "./groups";
import { DEFAULT_GALLERY, GALLERY, galleryIdOf, isExperience, type GalleryId } from "./gallery";
import type { HudLayout, HudPiece, HudSettings, PieceStyle } from "./types";

const sameColor = (a: string, b: string) => a.slice(0, 7).toLowerCase() === b.slice(0, 7).toLowerCase();

/** Relative luminance of a #rrggbb colour, 0 (black) to 1 (white). */
function luminance(hex: string): number {
  const value = /^#([0-9a-f]{6})/i.exec(hex)?.[1];
  if (!value) return 1;
  const [r, g, b] = [0, 2, 4].map((at) => parseInt(value.slice(at, at + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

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
 * template's spacing so joined plates stay joined. With `keepFlow` a stack keeps its direction, and takes the
 * template's spacing only when the template runs the same way: a style must not turn a column into a row.
 */
export function applyTemplateStyle(layout: HudLayout, id: GalleryId, { keepFlow = false }: { keepFlow?: boolean } = {}): HudLayout {
  const source = GALLERY[id];
  const scrim = !!source.pieces[0]?.style.scrim;
  const firstOfGroup = new Set<string>();
  const seen = new Set<string>();
  for (const piece of layout.pieces) {
    const key = groupKey(piece);
    if (!seen.has(key)) { seen.add(key); firstOfGroup.add(piece.id); }
  }
  // As a skin, bare figures under a plate style become its plates.
  const plated = keepFlow && source.pieces.some((piece) => piece.shape === "pill") && source.pieces.filter((piece) => piece.shape === "text").length * 2 < source.pieces.length;
  const pieces = layout.pieces.map((piece) => {
    const shape = plated && piece.kind === "metric" && piece.shape === "text" ? "pill" : piece.shape;
    const donor = donorFor({ ...piece, shape }, source.pieces);
    const next = clonePiece(piece);
    next.shape = shape;
    const { label: _label, unit: _unit, colorRule: _rule, grid: _grid, scrim: _scrim, ...look } = donor.style;
    const style: PieceStyle = { ...look, label: piece.style.label, unit: piece.style.unit };
    // A tape is ten em tall, so borrowing a label's font size can push it off the canvas.
    if (layout.mode === "free" && shape === "tape" && donor.shape !== "tape") style.size = piece.style.size;
    if (piece.kind === "metric" && donor.style.colorRule && donor.metric === piece.metric) style.colorRule = cloneColorRule(donor.style.colorRule);
    // A skin keeps the piece's warnings; its resting colour becomes the style's ink.
    else if (keepFlow && piece.style.colorRule) style.colorRule = { stops: piece.style.colorRule.stops.map((stop) => ({ ...stop, color: sameColor(stop.color, piece.style.color) ? look.color ?? stop.color : stop.color })) };
    if (piece.shape === "graph" && donor.style.grid) style.grid = donor.style.grid;
    // Slant and name tag only work on a plate.
    if (next.shape === "text" && donor.shape !== "text") {
      delete style.skew;
      delete style.tag;
      // Ink chosen for a light plate vanishes over the game without it.
      if (donor.style.bg) {
        if (luminance(style.color) < 0.35) style.color = "#ffffff";
        if (style.shadow === "none") style.shadow = "soft";
        if (style.colorRule) style.colorRule = { stops: style.colorRule.stops.map((stop) => (luminance(stop.color) < 0.35 ? { ...stop, color: "#ffffff" } : stop)) };
      }
    }
    // A caption above the figure is too small to read at column size.
    if (keepFlow && (layout.flow ?? "row") === "column" && !piece.style.labelAbove) delete style.labelAbove;
    if (scrim && layout.mode === "stack" && firstOfGroup.has(piece.id)) style.scrim = true;
    next.style = style;
    return next;
  });
  const next: HudLayout = { ...layout, pieces };
  if (layout.mode === "stack" && keepFlow) {
    const plates = pieces.some((piece) => piece.shape !== "text");
    if (plates && (source.flow ?? "row") === (layout.flow ?? "row")) {
      if (source.gap !== undefined) next.gap = source.gap; else delete next.gap;
    }
  } else if (layout.mode === "stack") {
    if (source.flow) next.flow = source.flow; else delete next.flow;
    if (source.gap !== undefined) next.gap = source.gap; else delete next.gap;
  }
  return next;
}

/** Starts the design over from a template, keeping its id and name. */
export function replaceWithTemplate(layout: HudLayout, id: GalleryId): HudLayout {
  const source = GALLERY[id];
  const pieces = source.pieces.map(clonePiece);
  const next: HudLayout = { id: layout.id, name: layout.name, mode: source.mode, pieces };
  if (source.flow) next.flow = source.flow;
  if (source.gap !== undefined) next.gap = source.gap;
  return next;
}

/** The design the settings point at. A template wears the style chosen for it (`skin`), keeping what it shows and where. */
export function resolveLayout(settings: HudSettings): HudLayout {
  const id = galleryIdOf(settings.active);
  if (id) {
    const skin = settings.skin && isExperience(id) ? galleryIdOf(`gallery:${settings.skin}`) : null;
    return skin && skin !== id ? applyTemplateStyle(GALLERY[id], skin, { keepFlow: true }) : GALLERY[id];
  }
  return (Object.prototype.hasOwnProperty.call(settings.layouts, settings.active) ? settings.layouts[settings.active] : undefined) ?? GALLERY[DEFAULT_GALLERY];
}
