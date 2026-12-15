// The toolkit every look paints with. A style says where things go and in which face; the pieces
// that make a 1-bit page readable from across the room (a datum as big as its box allows, tracked
// labels, solid bars, art that always fills its frame) live here so they behave the same everywhere.

import { EINK_HEIGHT, EINK_WIDTH } from "../frame";
import { INK_FAMILY, type FontKey } from "../render/fonts";
import { contain, cover, ellipsize, text, wrap, type FontAt, type Surface } from "../render/surface";

export const W = EINK_WIDTH;
export const H = EINK_HEIGHT;
export const BLACK = "#000";
export const WHITE = "#fff";

export interface Box { x: number; y: number; w: number; h: number }

export const box = (x: number, y: number, w: number, h: number): Box => ({ x, y, w, h });
export const inset = (r: Box, p: number, py = p): Box => ({ x: r.x + p, y: r.y + py, w: r.w - 2 * p, h: r.h - 2 * py });

/** A face at a weight, as the `(size) => font` the fitting helpers take. */
export const at = (key: FontKey, weight: number): FontAt => (size) => `${weight} ${Math.max(1, Math.round(size))}px ${INK_FAMILY[key]}`;
export const italicAt = (key: FontKey, weight: number): FontAt => (size) => `italic ${weight} ${Math.max(1, Math.round(size))}px ${INK_FAMILY[key]}`;

/** Paints the whole page and leaves the pen in the opposite colour: a style starts by choosing one. */
export function page(s: Surface, paper: string = WHITE): void {
  const ink = paper === BLACK ? WHITE : BLACK;
  s.ink.fillStyle = paper;
  s.ink.fillRect(0, 0, W, H);
  s.ink.fillStyle = ink;
  s.ink.strokeStyle = ink;
  s.ink.lineWidth = 2;
}

/**
 * The colour the pen is writing with, as one of the two the panel has. A canvas gives back what it
 * was given in its own words ("#000000"), so the answer is normalised rather than compared raw.
 */
export const penOf = (s: Surface): string => (String(s.ink.fillStyle).toLowerCase().startsWith("#f") ? WHITE : BLACK);

/** The colour behind the pen. */
export const paperOf = (s: Surface): string => (penOf(s) === WHITE ? BLACK : WHITE);

export function pen(s: Surface, colour: string): void {
  s.ink.fillStyle = colour;
  s.ink.strokeStyle = colour;
}

/**
 * A plate of the colour the pen holds, with whatever is drawn on it in the other one: the strip of
 * paper on a page of ink, or the black band on a white page. The pen is left as it was found.
 */
export function reversed(s: Surface, r: Box, draw: () => void, radius = 0): void {
  const before = penOf(s);
  fill(s, r, radius);
  pen(s, before === WHITE ? BLACK : WHITE);
  try {
    draw();
  } finally {
    pen(s, before);
  }
}

// Shapes -----------------------------------------------------------------------------------------

export function rounded(ctx: CanvasRenderingContext2D, r: Box, radius: number): void {
  const rad = Math.max(0, Math.min(radius, r.w / 2, r.h / 2));
  ctx.beginPath();
  ctx.moveTo(r.x + rad, r.y);
  ctx.arcTo(r.x + r.w, r.y, r.x + r.w, r.y + r.h, rad);
  ctx.arcTo(r.x + r.w, r.y + r.h, r.x, r.y + r.h, rad);
  ctx.arcTo(r.x, r.y + r.h, r.x, r.y, rad);
  ctx.arcTo(r.x, r.y, r.x + r.w, r.y, rad);
  ctx.closePath();
}

export function fill(s: Surface, r: Box, radius = 0): void {
  if (radius <= 0) {
    s.ink.fillRect(Math.round(r.x), Math.round(r.y), Math.round(r.w), Math.round(r.h));
    return;
  }
  rounded(s.ink, r, radius);
  s.ink.fill();
}

export function outline(s: Surface, r: Box, weight = 2, radius = 0): void {
  const ctx = s.ink;
  ctx.lineWidth = weight;
  const half = weight / 2;
  const inner = { x: r.x + half, y: r.y + half, w: r.w - weight, h: r.h - weight };
  if (radius <= 0) {
    ctx.strokeRect(inner.x, inner.y, inner.w, inner.h);
    return;
  }
  rounded(ctx, inner, radius);
  ctx.stroke();
}

/** A horizontal rule of `weight` px; the thick ones are what hold a grid together at this size. */
export function rule(s: Surface, x: number, y: number, w: number, weight = 2): void {
  s.ink.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.max(1, Math.round(weight)));
}

export function column(s: Surface, x: number, y: number, h: number, weight = 2): void {
  s.ink.fillRect(Math.round(x), Math.round(y), Math.max(1, Math.round(weight)), Math.round(h));
}

/** A five-pointed star, drawn as a path: no face this panel ships carries the glyph. */
export function star(s: Surface, cx: number, cy: number, radius: number): void {
  const ctx = s.ink;
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const angle = -Math.PI / 2 + (i * Math.PI) / 5;
    const reach = i % 2 === 0 ? radius : radius * 0.42;
    const x = cx + Math.cos(angle) * reach;
    const y = cy + Math.sin(angle) * reach;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  ctx.fill();
}

export function dots(s: Surface, x: number, y: number, w: number, size = 3, gap = 5): void {
  for (let i = x; i < x + w; i += size + gap) s.ink.fillRect(Math.round(i), Math.round(y), size, size);
}

// Text -------------------------------------------------------------------------------------------

interface Metrics { ascent: number; descent: number }

function metrics(ctx: CanvasRenderingContext2D, value: string, font: string): Metrics {
  ctx.font = font;
  const m = ctx.measureText(value || "0");
  const size = Number(/(\d+(?:\.\d+)?)px/.exec(font)?.[1] ?? 16);
  // A canvas without real font metrics (a test renderer) still gets a usable box.
  const ascent = m.actualBoundingBoxAscent || size * 0.72;
  const descent = m.actualBoundingBoxDescent || size * 0.2;
  return { ascent, descent };
}

/** How far a line of text reaches above and below its baseline, with a fallback for a bare renderer. */
export const metricsOf = (ctx: CanvasRenderingContext2D, value: string, font: string): { ascent: number; descent: number } =>
  metrics(ctx, value, font);

export const inkWidth = (ctx: CanvasRenderingContext2D, value: string, font: string): number => {
  ctx.font = font;
  return ctx.measureText(value).width;
};

/** The biggest size at which one line of `value` fits the box both ways. */
export function fitOne(ctx: CanvasRenderingContext2D, value: string, font: FontAt, r: Box, max: number, min: number): number {
  for (let size = Math.round(max); size > min; size -= Math.max(1, Math.round(size / 40))) {
    const f = font(size);
    ctx.font = f;
    if (ctx.measureText(value).width > r.w) continue;
    const { ascent, descent } = metrics(ctx, value, f);
    if (ascent + descent <= r.h) return size;
  }
  return min;
}

export interface HeroOptions {
  /** Ceiling for the size; the box is the real limit. */
  max?: number;
  min?: number;
  align?: CanvasTextAlign;
  /** Where the glyphs sit in the box: centred by default, `top` hangs them from its top edge. */
  anchor?: "center" | "top" | "bottom";
}

/** The one big datum of a page: as large as its box allows, never a pixel outside it. */
export function hero(s: Surface, value: string, r: Box, font: FontAt, options: HeroOptions = {}): { size: number; width: number; bottom: number } {
  const ctx = s.ink;
  const { max = r.h * 1.4, min = 18, align = "left", anchor = "center" } = options;
  const size = fitOne(ctx, value, font, r, max, min);
  const f = font(size);
  const { ascent, descent } = metrics(ctx, value, f);
  const top = anchor === "top" ? r.y : anchor === "bottom" ? r.y + r.h - ascent - descent : r.y + (r.h - ascent - descent) / 2;
  const x = align === "center" ? r.x + r.w / 2 : align === "right" ? r.x + r.w : r.x;
  const width = text(ctx, value, x, top + ascent, f, align);
  return { size, width, bottom: top + ascent + descent };
}

// Figures with a unit --------------------------------------------------------------------------

/**
 * What a seven-segment face can honestly draw. Checked against the DSEG7 Classic file this plugin
 * ships: it carries the ten digits, the colon, the point and the dash, and has no comma, per cent
 * or slash — a character it lacks is drawn by the fallback family in the middle of the figure.
 */
const SEGMENTABLE = /^[0-9:.-]+$/;
const SEGMENT_TOKEN = /([0-9][0-9:.,-]*)/;

/**
 * Splits a value into runs of figures and runs of everything else ("68,8 h" → "68,8" and "h").
 * A run keeps whether the words were written apart from the figures: "68,8 h" is given room to
 * breathe, "8°" is not.
 */
export function digitRuns(value: string): { text: string; digits: boolean; apart: boolean }[] {
  const parts = value.split(SEGMENT_TOKEN).filter((part) => part !== "");
  return parts
    .map((part, i) => {
      // A decimal comma would break the figure in two: on a readout the point is the separator.
      const figure = part.replace(/,/g, ".");
      const digits = SEGMENTABLE.test(figure);
      return { text: digits ? figure : part.trim(), digits, apart: /^\s/.test(part) || /\s$/.test(parts[i - 1] ?? "") };
    })
    .filter((run) => run.text !== "");
}

/**
 * A face for the figures and another for the words beside them. A seven-segment display has no
 * letters worth reading: its units are set in the style's own face, smaller, on the same baseline.
 */
export interface MixedFont { digits: FontAt; rest: FontAt; ratio?: number }

export interface Laid {
  size: number;
  restSize: number;
  baseline: number;
  width: number;
  /** Where each run is drawn and how big: a degree sits high and a little larger, as a degree does. */
  runs: { text: string; digits: boolean; x: number; y: number; size: number }[];
}

/** A degree is not a word: it rides on the shoulder of the figure instead of sitting beside it. */
const DEGREE = /^°+$/;

export function layoutMixed(ctx: CanvasRenderingContext2D, value: string, r: Box, font: MixedFont, options: HeroOptions = {}): Laid {
  const { max = r.h * 1.4, min = 18, align = "left", anchor = "center" } = options;
  const parts = digitRuns(value);
  // Nothing to tell apart (one face for both, all figures or no figure at all): one run, one size.
  const uniform = font.rest === font.digits || parts.every((p) => p.digits) || !parts.some((p) => p.digits);
  const runs = uniform ? [{ text: value.trim(), digits: parts.some((p) => p.digits), apart: false }] : parts;
  const ratio = uniform ? 1 : font.ratio ?? 0.34;
  const tall = runs[0]?.digits ? font.digits : font.rest;
  const widths = (size: number) => {
    const restSize = uniform ? size : Math.max(14, Math.round(size * ratio));
    const gap = uniform ? 0 : Math.max(3, Math.round(size * 0.09));
    let width = 0;
    const placed = runs.map((run, i) => {
      const own = run.digits ? size : DEGREE.test(run.text) ? Math.max(16, Math.round(size * 0.5)) : restSize;
      const x = width + (i > 0 && run.apart ? gap : 0);
      ctx.font = run.digits ? font.digits(own) : font.rest(own);
      width = x + ctx.measureText(run.text).width;
      return { ...run, x, size: own };
    });
    return { restSize, width, placed };
  };
  let size = min;
  for (let candidate = Math.round(max); candidate > min; candidate -= Math.max(1, Math.round(candidate / 40))) {
    const { width } = widths(candidate);
    const { ascent, descent } = metrics(ctx, runs[0]?.text ?? "0", tall(candidate));
    if (width <= r.w && ascent + descent <= r.h) {
      size = candidate;
      break;
    }
  }
  const { restSize, width, placed } = widths(size);
  const { ascent, descent } = metrics(ctx, runs[0]?.text ?? "0", tall(size));
  const top = anchor === "top" ? r.y : anchor === "bottom" ? r.y + r.h - ascent - descent : r.y + (r.h - ascent - descent) / 2;
  const origin = align === "center" ? r.x + (r.w - width) / 2 : align === "right" ? r.x + r.w - width : r.x;
  const baseline = top + ascent;
  return {
    size,
    restSize,
    baseline,
    width,
    runs: placed.map((run) => ({
      ...run,
      x: origin + run.x,
      y: !run.digits && DEGREE.test(run.text) ? baseline - ascent * 0.42 : baseline,
    })),
  };
}

export function paintMixed(s: Surface, laid: Laid, font: MixedFont): void {
  for (const run of laid.runs) {
    text(s.ink, run.text, run.x, run.y, run.digits ? font.digits(run.size) : font.rest(run.size), "left");
  }
}

/** The one big figure of a page, with its unit beside it in a face that can spell it. */
export function mixed(s: Surface, value: string, r: Box, font: MixedFont, options: HeroOptions = {}): Laid {
  const laid = layoutMixed(s.ink, value, r, font, options);
  paintMixed(s, laid, font);
  return laid;
}

/**
 * The hour as the whole page. It is set as large as the width allows; a face too wide to reach
 * `least` of the height on one line puts the minutes under the hours rather than shrinking.
 */
export function bigClock(s: Surface, time: string, r: Box, font: MixedFont,
  options: { align?: CanvasTextAlign; least?: number; max?: number; min?: number; gap?: number } = {}): void {
  const { align = "center", least = H * 0.4, max = 320, min = 90, gap = 22 } = options;
  // In English the minutes bring "PM" along, which is a word, not a figure: it goes beside them in
  // the same face but a third of the size, even where both faces of the pair are the same one.
  const paired: MixedFont = font.rest === font.digits
    ? { digits: font.digits, rest: (size) => font.digits(size), ratio: font.ratio ?? 0.34 }
    : font;
  const at = time.indexOf(":");
  const parts = at > 0 ? [time.slice(0, at), time.slice(at + 1)] : [];
  const single = layoutMixed(s.ink, time, r, paired, { align, max, min });
  if (!parts.length || metricsOf(s.ink, "0", paired.digits(single.size)).ascent >= least) {
    paintMixed(s, single, paired);
    return;
  }
  const tall = (r.h - gap) / 2;
  const boxes = parts.map((_, i) => ({ ...r, y: r.y + i * (tall + gap), h: tall }));
  const size = Math.min(...parts.map((part, i) => layoutMixed(s.ink, part, boxes[i], paired, { align, max: max + 20, min }).size));
  parts.forEach((part, i) => mixed(s, part, boxes[i], paired, { align, max: size, min: size }));
}

/** Several lines that fill their box: the size comes down until every word is inside it. */
export function block(s: Surface, value: string, r: Box, font: FontAt, options: HeroOptions & { leading?: number; maxLines?: number } = {}): number {
  const ctx = s.ink;
  const { max = r.h, min = 18, align = "left", anchor = "top", leading = 1.08, maxLines = 4 } = options;
  let chosen = { size: min, lines: [value] as string[] };
  for (let size = Math.round(max); size > min; size -= Math.max(1, Math.round(size / 30))) {
    ctx.font = font(size);
    const room = Math.max(1, Math.min(maxLines, Math.floor(r.h / (size * leading))));
    const lines = wrap(ctx, value, r.w, room);
    if (lines.join(" ") === value.trim().replace(/\s+/g, " ") && lines.length * size * leading <= r.h) {
      chosen = { size, lines };
      break;
    }
  }
  if (chosen.size === min) {
    ctx.font = font(min);
    chosen = { size: min, lines: wrap(ctx, value, r.w, Math.max(1, Math.min(maxLines, Math.floor(r.h / (min * leading))))) };
  }
  const { size, lines } = chosen;
  const step = size * leading;
  const { ascent } = metrics(ctx, lines[0] ?? "", font(size));
  const height = (lines.length - 1) * step + ascent;
  const top = anchor === "center" ? r.y + (r.h - height) / 2 : anchor === "bottom" ? r.y + r.h - height : r.y;
  const x = align === "center" ? r.x + r.w / 2 : align === "right" ? r.x + r.w : r.x;
  lines.forEach((line, i) => text(ctx, line, x, top + ascent + i * step, font(size), align));
  return top + ascent + (lines.length - 1) * step + size * 0.3;
}

/** One line, cut with an ellipsis if it will not fit: never a word hanging over the edge. */
export function line(s: Surface, value: string, x: number, y: number, font: string, width: number, align: CanvasTextAlign = "left"): number {
  const ctx = s.ink;
  ctx.font = font;
  return text(ctx, ellipsize(ctx, value, width), x, y, font, align);
}

/**
 * A small label in capitals with letters spread apart. Drawn letter by letter: the tracking is the
 * same on every renderer, and at 12 px it is what tells a label from a datum.
 */
export function caps(s: Surface, value: string, x: number, y: number, font: string, width: number, align: CanvasTextAlign = "left", spacing = 1.6): number {
  const ctx = s.ink;
  ctx.font = font;
  const letters = [...value.toUpperCase()];
  const widthOf = (chars: string[]) => chars.reduce((sum, ch) => sum + ctx.measureText(ch).width + spacing, 0) - spacing;
  let shown = letters;
  if (widthOf(shown) > width) {
    while (shown.length > 1 && widthOf([...shown, "…"]) > width) shown = shown.slice(0, -1);
    shown = [...shown, "…"];
  }
  const total = widthOf(shown);
  let cursor = align === "center" ? x - total / 2 : align === "right" ? x - total : x;
  ctx.textAlign = "left";
  for (const ch of shown) {
    ctx.fillText(ch, cursor, y);
    cursor += ctx.measureText(ch).width + spacing;
  }
  return total;
}

/** What a page says when the thing it shows is not there yet: centred, calm, never shouting. */
export function note(s: Surface, value: string, font: FontAt, max = 30): void {
  block(s, value, box(70, H / 2 - 80, W - 140, 160), font, { align: "center", anchor: "center", max, min: 18, maxLines: 3 });
}

// Data -------------------------------------------------------------------------------------------

export interface BarOptions { style?: "solid" | "blocks" | "rounded"; weight?: number; segments?: number }

/** A proportion, as a filled track: solid with a frame, in blocks, or a rounded pill. */
export function gauge(s: Surface, r: Box, ratio: number, options: BarOptions = {}): void {
  const { style = "solid", weight = 2, segments = 12 } = options;
  const value = Math.min(1, Math.max(0, ratio));
  if (style === "blocks") {
    const gap = Math.max(2, Math.round(r.w / (segments * 7)));
    const cell = (r.w + gap) / segments;
    const lit = Math.round(value * segments);
    for (let i = 0; i < segments; i++) {
      const cellBox = { x: r.x + i * cell, y: r.y, w: cell - gap, h: r.h };
      if (i < lit) fill(s, cellBox);
      else outline(s, cellBox, Math.max(1, weight - 1));
    }
    return;
  }
  const radius = style === "rounded" ? r.h / 2 : 0;
  outline(s, r, weight, radius);
  // A thin bar still has to show what it holds: the margin never eats the whole track.
  const inner = inset(r, Math.max(1, Math.min(weight + 2, Math.floor((Math.min(r.h, r.w) - 2) / 2))));
  if (inner.w <= 0 || inner.h <= 0) return;
  const filled = { ...inner, w: Math.max(0, inner.w * value) };
  if (filled.w > 0) fill(s, filled, style === "rounded" ? filled.h / 2 : 0);
}

/** A ring: the share filled clockwise from the top, for the looks that prefer a dial to a bar. */
export function dial(s: Surface, cx: number, cy: number, radius: number, ratio: number, weight = 10): void {
  const ctx = s.ink;
  const value = Math.min(1, Math.max(0, ratio));
  ctx.lineWidth = Math.max(2, weight / 3);
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, Math.PI * 2);
  ctx.stroke();
  const sweep = value * Math.PI * 2;
  // A sliver shorter than the stroke is thicker than it is long: it would read as a nick, not a share.
  if (sweep * radius < weight) return;
  ctx.beginPath();
  ctx.arc(cx, cy, radius - weight / 2 - 3, -Math.PI / 2, -Math.PI / 2 + sweep);
  ctx.lineWidth = weight;
  ctx.stroke();
  ctx.lineWidth = 2;
}

// Pictures ---------------------------------------------------------------------------------------

type Picture = CanvasImageSource & { width: number; height: number };

/**
 * The ink layer only darkens what is under it, so a picture on a page of ink would be swallowed by
 * it: wherever art goes, the ink is lifted first.
 */
function lift(s: Surface, r: Box, radius = 0): void {
  const before = penOf(s);
  pen(s, WHITE);
  fill(s, r, radius);
  pen(s, before);
}

/** Art always fills its box, cropped around what matters; an optional keyline holds it to the page. */
export function art(s: Surface, image: Picture, r: Box, options: { focus?: [number, number]; frame?: number } = {}): void {
  lift(s, r);
  cover(s, image, r.x, r.y, r.w, r.h, options.focus ?? [0.5, 0.35]);
  if (options.frame) outline(s, r, options.frame);
}

/** Art with the corners taken off: the picture is clipped to a rounded box before it is drawn. */
export function artRounded(s: Surface, image: Picture, r: Box, radius: number, options: { focus?: [number, number]; frame?: number } = {}): void {
  lift(s, r, radius);
  s.art.save();
  rounded(s.art, r, radius);
  s.art.clip();
  cover(s, image, r.x, r.y, r.w, r.h, options.focus ?? [0.5, 0.35]);
  s.art.restore();
  if (options.frame) outline(s, r, options.frame, radius);
}

/** The picture entire, centred in its box; the keyline goes around the picture, not around the box. */
export function whole(s: Surface, image: Picture, r: Box, frame = 0): void {
  const at = contain(s, image, r.x, r.y, r.w, r.h);
  lift(s, at);
  if (frame) outline(s, { x: at.x - frame, y: at.y - frame, w: at.w + 2 * frame, h: at.h + 2 * frame }, frame);
}

/**
 * Text that has to read over a photo. The ink layer can only darken, so the words are written in
 * white on the art layer itself, where they knock the picture out instead of disappearing into it.
 */
export function overArt(s: Surface, value: string, x: number, y: number, font: string, align: CanvasTextAlign = "left"): void {
  const ctx = s.art;
  ctx.save();
  ctx.fillStyle = WHITE;
  ctx.font = font;
  ctx.textAlign = align;
  ctx.fillText(value, x, y);
  ctx.restore();
  s.usesArt = true;
}

/**
 * A view of the page whose pen writes on the art layer. The ink layer can only darken what is under
 * it, so anything that has to come out white over a picture — a knocked-out title, a black band with
 * white words — is drawn here, where white is a colour like any other.
 */
export function onArt(s: Surface): Surface {
  s.usesArt = true;
  return { ...s, ink: s.art };
}

/** Turns a box into plain paper whatever lies under it, and leaves the pen as it found it. */
export function plate(s: Surface, r: Box, radius = 0): void {
  const before = penOf(s);
  clearArt(s, r);
  pen(s, WHITE);
  fill(s, r, radius);
  pen(s, before);
}

/** The same, cut to the width it is given: a long game name never runs off the picture. */
export function overArtLine(s: Surface, value: string, x: number, y: number, font: string, width: number, align: CanvasTextAlign = "left"): void {
  s.ink.font = font;
  overArt(s, ellipsize(s.ink, value, width), x, y, font, align);
}

/** Paints a plate on the art layer itself: the bed a knocked-out title needs to read over a photo. */
export function artFill(s: Surface, r: Box, colour: string): void {
  const ctx = s.art;
  ctx.save();
  ctx.fillStyle = colour;
  ctx.fillRect(r.x, r.y, r.w, r.h);
  ctx.restore();
  s.usesArt = true;
}

/** Clears a box of the art layer, so a plate drawn on it reads as paper rather than as photo. */
export const clearArt = (s: Surface, r: Box): void => artFill(s, r, WHITE);

/** Keeps every mark a painter makes inside `r`: a title that grew never writes over its neighbour. */
export function within(s: Surface, r: Box, draw: () => void): void {
  for (const layer of [s.ink, s.art]) {
    layer.save();
    layer.beginPath();
    layer.rect(r.x, r.y, r.w, r.h);
    layer.clip();
  }
  try {
    draw();
  } finally {
    s.ink.restore();
    s.art.restore();
  }
}
