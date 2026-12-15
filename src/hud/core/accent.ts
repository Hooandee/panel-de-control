import type { HudLayout, HudPiece, PieceStyle } from "./types";

/** The color fields a design paints with; a rule's stops follow the accent too, but never decide it. */
const FIELDS = ["color", "accent", "tag", "border", "bg"] as const satisfies readonly (keyof PieceStyle)[];
const SCORED = ["color", "accent", "tag", "border"] as const;

const rgbOf = (color: string | undefined): string | null => (color && /^#[0-9a-f]{6}/i.test(color) ? color.slice(0, 7).toLowerCase() : null);

function chroma(rgb: string): number {
  const channels = [1, 3, 5].map((at) => parseInt(rgb.slice(at, at + 2), 16) / 255);
  return Math.max(...channels) - Math.min(...channels);
}

/** The design's signature color: the most used saturated color among its pieces, or its most used color when every
 *  color is grey (a white design recolors its white). Warning colors that only live in rules never count. */
export function accentOf(layout: HudLayout): string | null {
  const uses = new Map<string, number>();
  for (const piece of layout.pieces) for (const field of SCORED) {
    const rgb = rgbOf(piece.style[field]);
    if (rgb) uses.set(rgb, (uses.get(rgb) ?? 0) + 1);
  }
  const ranked = [...uses].sort((a, b) => b[1] - a[1]);
  return (ranked.find(([rgb]) => chroma(rgb) >= 0.25) ?? ranked[0])?.[0] ?? null;
}

/** Repaints the accent everywhere it appears, rule stops included, each use keeping its own opacity. A picker that
 *  slides through greys names the color it last painted as `from`, since the design's own pick may move to another. */
export function recolorAccent(layout: HudLayout, to: string, from: string | null = accentOf(layout)): HudLayout {
  const target = rgbOf(to);
  if (!from || !target || from === target) return layout;
  const source = rgbOf(from);
  const swap = (color: string) => (rgbOf(color) === source ? target + color.slice(7) : color);
  const repaint = (piece: HudPiece): HudPiece => {
    const style: PieceStyle = { ...piece.style };
    for (const field of FIELDS) if (style[field]) (style[field] as string) = swap(style[field] as string);
    if (style.colorRule) style.colorRule = { ...style.colorRule, stops: style.colorRule.stops.map((stop) => ({ ...stop, color: swap(stop.color) })) };
    return { ...piece, style };
  };
  return { ...layout, pieces: layout.pieces.map(repaint) };
}
