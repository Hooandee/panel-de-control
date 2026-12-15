import { reorder } from "./editor";
import type { HudLayout } from "./types";

/** Free designs stack pieces by list order; stacked ones only reorder inside their own group. */
export function moveLayer(layout: HudLayout, id: string, delta: -1 | 1): HudLayout {
  if (layout.mode === "stack") return reorder(layout, id, delta);
  const index = layout.pieces.findIndex((piece) => piece.id === id);
  const target = index + delta;
  if (index < 0 || target < 0 || target >= layout.pieces.length) return layout;
  const pieces = [...layout.pieces];
  [pieces[index], pieces[target]] = [pieces[target], pieces[index]];
  return { ...layout, pieces };
}

export function canMoveLayer(layout: HudLayout, id: string, delta: -1 | 1): boolean {
  return moveLayer(layout, id, delta) !== layout;
}

export function setHidden(layout: HudLayout, id: string, hidden: boolean): HudLayout {
  return { ...layout, pieces: layout.pieces.map((piece) => {
    if (piece.id !== id || !!piece.hidden === hidden) return piece;
    const { hidden: _old, ...rest } = piece;
    return hidden ? { ...rest, hidden: true } : rest;
  }) };
}

/** The piece before or after `id` in list order, wrapping around; the first one when nothing is selected. */
export function stepSelection(layout: HudLayout, id: string | null, step: -1 | 1): string | null {
  const count = layout.pieces.length;
  if (!count) return null;
  const index = layout.pieces.findIndex((piece) => piece.id === id);
  if (index < 0) return layout.pieces[step > 0 ? 0 : count - 1].id;
  return layout.pieces[(index + step + count) % count].id;
}

/** What to select once `id` is gone: its neighbour, or nothing for an empty design. */
export function selectionAfterRemoval(layout: HudLayout, id: string): string | null {
  const index = layout.pieces.findIndex((piece) => piece.id === id);
  const rest = layout.pieces.filter((piece) => piece.id !== id);
  return rest.length ? rest[Math.min(Math.max(index, 0), rest.length - 1)].id : null;
}
