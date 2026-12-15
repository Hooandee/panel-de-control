// Paints a design the user composed. Each piece draws itself inside its rectangle on the grid,
// borrowing the typography of the stock pages so a page made of pieces still belongs to the family.

import type { EInkBlock, EInkDesign } from "../../api";
import { rectOf, type Rect } from "./designGrid";
import { EINK_WIDTH } from "./frame";
import { bonsaiStage, drawBonsai } from "./render/bonsai";
import { INK_FAMILY, type FontKey } from "./render/fonts";
import { cover, ellipsize, fitSize, text, wrap, type FontAt, type Surface } from "./render/surface";
import {
  bar, clockText, dateLine, display, duration, fortnight, hours, label, sans, serif, weatherGlyph,
  weatherGroup, type InkContext,
} from "./screens";
import { countKey } from "./strings";

const PAD = 6;
const MIN_SIZE = 11;
const LEADING = 1.2;
const NAMED_SIZE: Record<string, number> = { s: 15, m: 22, l: 34, xl: 52 };

/** The paper a piece writes on: its cell rectangle, less a margin so neighbours never touch. */
function inset(r: Rect, pad = PAD): Rect {
  return { x: r.x + pad, y: r.y + pad, w: Math.max(6, r.w - 2 * pad), h: Math.max(6, r.h - 2 * pad) };
}

/**
 * The faces a piece of text can take: the three of the paper look and the signature face of each
 * of the other looks, so a page of your own can be set in any of them.
 */
export type TextFace = NonNullable<EInkBlock["font"]>;

const FACES: Record<Exclude<TextFace, "serif" | "display" | "sans">, { key: FontKey; weight: number }> = {
  round: { key: "unbounded", weight: 700 },
  heavy: { key: "archivo", weight: 400 },
  grotesk: { key: "grotesk", weight: 700 },
  condensed: { key: "shoulders", weight: 800 },
  elegant: { key: "instrument", weight: 400 },
  pixel: { key: "silkscreen", weight: 400 },
  terminal: { key: "vt323", weight: 400 },
  soft: { key: "fredoka", weight: 600 },
};

export const TEXT_FACES: readonly TextFace[] = ["serif", "display", "sans", ...Object.keys(FACES) as Exclude<TextFace, "serif" | "display" | "sans">[]];

/** Literata is the only face in the ink set with a true italic, so only the serif slants. */
function fontOf(block: Pick<EInkBlock, "font" | "italic">): FontAt {
  if (block.font === "display") return (size) => display(size);
  if (block.font === "sans") return (size) => sans(size, 700);
  const face = block.font && block.font !== "serif" ? FACES[block.font] : null;
  if (face) return (size) => `${face.weight} ${size}px ${INK_FAMILY[face.key]}`;
  return (size) => serif(size, 400, block.italic === true);
}

/** The families a design writes with: the paper three, plus whatever face its own pieces chose. */
export function designFonts(design: EInkDesign | null): readonly FontKey[] {
  const keys = new Set<FontKey>(["literata", "bodoni", "inter"]);
  for (const block of design?.blocks ?? []) {
    const face = block.font && block.font !== "serif" && block.font !== "display" && block.font !== "sans" ? FACES[block.font] : null;
    if (face) keys.add(face.key);
  }
  return [...keys];
}

interface Lines {
  lines: string[];
  leading: number;
  size: number;
  /** Every word fit: nothing was wrapped away or cut with an ellipsis. */
  whole: boolean;
}

const tidy = (value: string) => value.trim().replace(/\s+/g, " ");

function layout(ctx: CanvasRenderingContext2D, value: string, fontAt: FontAt, r: Rect, size: number): Lines {
  ctx.font = fontAt(size);
  const leading = Math.max(size, Math.round(size * LEADING));
  const lines = wrap(ctx, value, r.w, Math.max(1, Math.floor(r.h / leading)));
  return { lines, leading, size, whole: lines.join(" ") === tidy(value) };
}

/** The largest size at which the whole text fits the box, down to a size still worth reading. */
function fitLayout(ctx: CanvasRenderingContext2D, value: string, fontAt: FontAt, r: Rect, max = Infinity): Lines {
  for (let size = Math.min(Math.round(r.h), max); size > MIN_SIZE; size -= Math.max(1, Math.round(size / 24))) {
    const tried = layout(ctx, value, fontAt, r, size);
    if (tried.whole) return tried;
  }
  return layout(ctx, value, fontAt, r, MIN_SIZE);
}

function paintLines(s: Surface, box: Rect, laid: Lines, fontAt: FontAt, align: CanvasTextAlign): void {
  const x = align === "center" ? box.x + box.w / 2 : align === "right" ? box.x + box.w : box.x;
  const top = box.y + Math.max(0, (box.h - laid.lines.length * laid.leading) / 2) + laid.size * 0.82;
  laid.lines.forEach((line, i) => text(s.ink, line, x, top + i * laid.leading, fontAt(laid.size), align));
}

type Written = Pick<EInkBlock, "font" | "italic" | "size" | "align">;

function write(s: Surface, r: Rect, value: string, block: Written, max = Infinity): void {
  if (!value) return;
  const box = inset(r);
  const fontAt = fontOf(block);
  const named = block.size && block.size !== "fit" ? NAMED_SIZE[block.size] : null;
  const laid = named === null
    ? fitLayout(s.ink, value, fontAt, box, max)
    : layout(s.ink, value, fontAt, box, Math.min(named, Math.round(box.h)));
  paintLines(s, box, laid, fontAt, block.align ?? "left");
}

/** Art always fills its rectangle, cropped around the interesting part, inside a hairline frame. */
function paintArt(s: Surface, image: NonNullable<InkContext["images"]["cover"]>, r: Rect, focus: [number, number] = [0.5, 0.35]): void {
  cover(s, image, r.x, r.y, r.w, r.h, focus);
  s.ink.lineWidth = 2;
  s.ink.strokeRect(r.x + 1, r.y + 1, r.w - 2, r.h - 2);
}

/** What a piece says when the thing it shows is not there yet: small, quiet, never shouting. */
function note(s: Surface, c: InkContext, r: Rect, key: string): void {
  write(s, r, c.t(key), { font: "serif", italic: true, size: "fit", align: "center" }, 20);
}

// Pieces ------------------------------------------------------------------------------------------

function paintWeather(s: Surface, c: InkContext, r: Rect): void {
  if (!c.weather) return note(s, c, r, "eink.weather.noCity");
  const ctx = s.ink;
  const box = inset(r);
  const group = weatherGroup(c.weather.code);
  const glyph = Math.min(box.h * 0.32, box.w * 0.22);
  weatherGlyph(s, group, box.x + glyph, box.y + box.h * 0.36, glyph, c.weather.day);
  const left = box.x + glyph * 2 + 10;
  const degrees = `${Math.round(c.weather.temp)}°`;
  const size = fitSize(ctx, degrees, display, Math.max(20, box.x + box.w - left), Math.round(box.h * 0.64), 16);
  text(ctx, degrees, left, box.y + size * 0.85, display(size), "left");
  const small = Math.max(MIN_SIZE, Math.min(20, Math.round(box.h * 0.15)));
  ctx.font = serif(small, 400, true);
  text(ctx, ellipsize(ctx, c.t(`eink.weather.${group}`), box.w), box.x, box.y + box.h - 2, serif(small, 400, true), "left");
}

function shownGame(c: InkContext): { appid: string; name: string } | null {
  return c.game ? { appid: c.game.appid, name: c.game.name } : c.lastGame;
}

function paintStats(s: Surface, c: InkContext, r: Rect): void {
  const game = shownGame(c);
  if (!game) return note(s, c, r, "eink.game.none");
  const ctx = s.ink;
  const box = inset(r);
  const minutes = c.game
    ? c.recent.find((entry) => entry.appid === c.game?.appid)?.minutes ?? 0
    : c.lastGame?.minutes ?? 0;
  const rows: { key: string; value: string }[] = [];
  if (c.game) rows.push({ key: "eink.game.session", value: duration(c, c.now.getTime() - c.game.startedAt) });
  rows.push({ key: "eink.game.total", value: c.t("eink.hours", { h: hours(c, minutes) }) });
  const achievements = c.achievements && c.achievements.total > 0 ? c.achievements : null;
  const height = box.h / (rows.length + (achievements ? 1 : 0));
  rows.forEach((row, i) => {
    const y = box.y + i * height;
    label(s, c.t(row.key), box.x, y + Math.min(13, height * 0.3));
    const size = Math.max(14, Math.min(44, Math.round(height * 0.52)));
    text(ctx, row.value, box.x, y + height * 0.92, display(size));
  });
  if (!achievements) return;
  const y = box.y + rows.length * height;
  label(s, c.t("eink.game.achievements"), box.x, y + Math.min(13, height * 0.3));
  text(ctx, `${achievements.done}/${achievements.total}`, box.x + box.w, y + Math.min(13, height * 0.3), sans(11), "right");
  bar(s, box.x, y + Math.min(22, height * 0.42), box.w, Math.max(8, Math.min(16, height * 0.28)), achievements.done / achievements.total);
}

function paintFriends(s: Surface, c: InkContext, r: Rect): void {
  if (c.friends.online === 0) return note(s, c, r, "eink.steam.quiet");
  const ctx = s.ink;
  const box = inset(r);
  const count = String(c.friends.online);
  const size = fitSize(ctx, count, display, box.w, Math.round(box.h * 0.5), 16);
  ctx.font = display(size);
  const countWidth = ctx.measureText(count).width;
  const small = Math.max(MIN_SIZE, Math.min(18, Math.round(box.h * 0.16)));
  const word = c.t(countKey("eink.steam.online", c.friends.online));
  ctx.font = serif(small, 400, true);
  // In a narrow piece the word goes under the number rather than being cut down to "co…".
  const beside = countWidth + 10 + ctx.measureText(word).width <= box.w;
  const baseline = box.y + size * 0.85;
  text(ctx, count, box.x, baseline, display(size), "left");
  let y = baseline;
  if (beside) {
    text(ctx, word, box.x + countWidth + 10, baseline, serif(small, 400, true), "left");
  } else {
    y = baseline + small * 1.2;
    text(ctx, ellipsize(ctx, word, box.w), box.x, y, serif(small, 400, true), "left");
  }
  const line = `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`;
  ctx.font = sans(small, 500);
  text(ctx, ellipsize(ctx, line, box.w), box.x, Math.min(box.y + box.h - 2, y + small * 1.6), sans(small, 500), "left");
}

function paintFortnight(s: Surface, c: InkContext, r: Rect): void {
  const ctx = s.ink;
  const box = inset(r);
  const played = Math.round(c.recent.reduce((sum, game) => sum + game.minutesTwoWeeks, 0) / 60);
  const small = Math.max(MIN_SIZE, Math.min(13, Math.round(box.h * 0.14)));
  label(s, c.t("eink.paper.week"), box.x, box.y + small, "left", small);
  const top = box.y + small + 4;
  const size = fitSize(ctx, String(played), display, box.w, Math.round((box.h - small) * 0.6), 18);
  text(ctx, String(played), box.x, top + size * 0.85, display(size));
  const unit = Math.max(MIN_SIZE, Math.min(16, Math.round(box.h * 0.13)));
  ctx.font = serif(unit, 400, true);
  const rest = { ...box, y: top + size + 2, h: Math.max(unit, box.y + box.h - (top + size + 2)) };
  wrap(ctx, c.t(countKey("eink.paper.weekUnit", fortnight(c).hours)), rest.w, Math.max(1, Math.floor(rest.h / (unit * 1.2))))
    .forEach((line, i) => text(ctx, line, rest.x, rest.y + unit + i * unit * 1.2, serif(unit, 400, true), "left"));
}

function paintForgotten(s: Surface, c: InkContext, r: Rect): void {
  const game = c.forgotten;
  if (!game) return note(s, c, r, "eink.game.none");
  const art = c.images.forgotten;
  const artH = art ? Math.round(r.h * 0.6) : 0;
  if (art) paintArt(s, art, { ...r, h: artH });
  const below = { x: r.x, y: r.y + artH, w: r.w, h: Math.max(16, r.h - artH) };
  const box = inset(below);
  const small = Math.max(MIN_SIZE, Math.min(13, Math.round(box.h * 0.22)));
  label(s, c.t("eink.forgotten.label"), box.x, box.y + small, "left", small);
  const name = { x: box.x, y: box.y + small + 3, w: box.w, h: Math.max(14, box.h - small - 3) };
  paintLines(s, name, fitLayout(s.ink, game.name, display, name), display, "left");
}

function paintLine(s: Surface, r: Rect, block: EInkBlock): void {
  if (block.w >= block.h) s.ink.fillRect(r.x + 2, Math.round(r.y + r.h / 2 - 1), Math.max(2, r.w - 4), 2);
  else s.ink.fillRect(Math.round(r.x + r.w / 2 - 1), r.y + 2, 2, Math.max(2, r.h - 4));
}

// The page ----------------------------------------------------------------------------------------

function paintBlock(s: Surface, c: InkContext, r: Rect, block: EInkBlock): void {
  const game = shownGame(c);
  switch (block.type) {
    case "text":
      return write(s, r, block.text ?? "", block);
    case "clock":
      return write(s, r, clockText(c), { font: "display", size: "fit", align: "center" });
    case "date":
      return write(s, r, dateLine(c, block.format === "short"
        ? { day: "numeric", month: "short" }
        : { weekday: "long", day: "numeric", month: "long" }), { font: "serif", size: "fit", align: "center" });
    case "weather":
      return paintWeather(s, c, r);
    case "cover":
      return c.images.cover ? paintArt(s, c.images.cover, r, [0.5, 0.3]) : note(s, c, r, "eink.game.none");
    case "title":
      return game ? write(s, r, game.name, { font: "display", size: "fit", align: "left" }) : note(s, c, r, "eink.game.none");
    case "stats":
      return paintStats(s, c, r);
    case "photo": {
      const picture = c.images.photos?.[block.source === "rotate" ? "rotate" : "last"] ?? c.images.screenshot;
      return picture ? paintArt(s, picture, r, [0.5, 0.5]) : note(s, c, r, "eink.notebook.title");
    }
    case "bonsai":
      return drawBonsai(s, { seed: c.bonsai.seed, stage: bonsaiStage(c.bonsai.hours), month: c.now.getMonth(), ...r });
    case "friends":
      return paintFriends(s, c, r);
    case "fortnight":
      return paintFortnight(s, c, r);
    case "forgotten":
      return paintForgotten(s, c, r);
    case "line":
      return paintLine(s, r, block);
    case "frame":
      s.ink.lineWidth = 2;
      return s.ink.strokeRect(r.x + 2, r.y + 2, Math.max(2, r.w - 4), Math.max(2, r.h - 4));
  }
}

export function paintDesign(s: Surface, c: InkContext, design: EInkDesign | null = c.design): void {
  if (!design?.blocks.length) return note(s, c, { x: 0, y: 180, w: EINK_WIDTH, h: 120 }, "eink.design.empty");
  for (const block of design.blocks) {
    const r = rectOf(block);
    // Both layers are clipped to the piece's own cells: text that grew, a cover that crops and the
    // bonsai's foliage all stop at its edge instead of writing over its neighbours.
    for (const layer of [s.ink, s.art]) {
      layer.save();
      layer.beginPath();
      layer.rect(r.x, r.y, r.w, r.h);
      layer.clip();
    }
    try {
      paintBlock(s, c, r, block);
    } finally {
      s.ink.restore();
      s.art.restore();
    }
  }
}
