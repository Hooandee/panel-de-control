// Reposo XL. One datum, as large as the glass allows, the way a phone looks on a bedside table:
// either a single figure bled to the edges or two widgets side by side, each with a number of its
// own. The face decides the letters: round, condensed, serif or seven-segment.

import type { FontKey } from "../render/fonts";
import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { FontAt, Surface } from "../render/surface";
import {
  clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, playedMinutes, sessionMs,
  shownGame, weatherGlyph, weatherGroup, type InkContext,
} from "../screens";
import {
  art, artFill, at, block, box, type Box, caps, dial, fill, fitOne, gauge, H, hero, type HeroOptions,
  inset, line, metricsOf, mixed, note, outline, overArt, overArtLine, page, rule, W, whole, within,
} from "./kit";
import type { InkStyle, PageId, Painter, StandbyFace } from "./types";

const M = 28;

interface Face {
  /** The figures: a clock, a temperature, a count. */
  big: FontAt;
  /** Words at display size. */
  word: FontAt;
  /** The segment face can only draw figures; the rest of a value goes in `word` beside them. */
  segmented?: true;
  keys: readonly FontKey[];
}

const LABEL = at("inter", 700);
const SMALL = at("inter", 500);

// DSEG7 has digits and little else, so with the segment face the words are set in Inter.
const FACES: Record<StandbyFace, Face> = {
  round: { big: at("unbounded", 700), word: at("unbounded", 700), keys: ["unbounded", "inter"] },
  condensed: { big: at("shoulders", 800), word: at("shoulders", 800), keys: ["shoulders", "inter"] },
  serif: { big: at("instrument", 400), word: at("instrument", 400), keys: ["instrument", "inter"] },
  segments: { big: at("dseg", 700), word: at("inter", 700), segmented: true, keys: ["dseg", "inter"] },
};

const faceOf = (c: InkContext): Face => FACES[c.face] ?? FACES.round;

/**
 * A figure in the chosen face. On the segment face the units and the words that go with it ("h",
 * "min", the degree) are set in Inter beside the digits, on the same baseline: a seven-segment
 * display spells no letters worth reading.
 */
function figure(s: Surface, value: string, r: Box, f: Face, options: HeroOptions = {}): number {
  if (!f.segmented) return hero(s, value, r, f.big, options).bottom;
  return mixed(s, value, r, { digits: f.big, rest: f.word, ratio: 0.36 }, options).baseline;
}

/** The strip of capitals along the top: where you are on the left, what this page is on the right. */
function top(s: Surface, left: string, right: string): void {
  caps(s, left, M, 52, LABEL(13), (W - 2 * M) * 0.55);
  if (right) caps(s, right, W - M, 52, LABEL(13), (W - 2 * M) * 0.42, "right");
}

/** A widget: a rounded keyline with its name in small capitals and its own number inside. */
function widget(s: Surface, r: Box, title: string, draw: (inner: Box) => void): void {
  outline(s, r, 2, 26);
  const inner = inset(r, 22, 18);
  if (title) caps(s, title, inner.x, inner.y + 14, LABEL(13), inner.w);
  within(s, inset(r, 6), () => draw({ x: inner.x, y: inner.y + (title ? 28 : 0), w: inner.w, h: inner.h - (title ? 28 : 0) }));
}

const temp = (c: InkContext) => `${Math.round(c.weather?.temp ?? 0)}°`;

function clock(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  page(s);
  top(s, c.city ?? c.t("eink.screen.clock"), c.weather ? `${temp(c)}  ${c.t(`eink.weather.${weatherGroup(c.weather.code)}`)}` : "");
  // The hour is the whole page: as large as the glass allows. A face too wide to reach that size on
  // one line puts the minutes under the hours instead of shrinking.
  const time = clockText(c);
  const area = box(20, 68, W - 40, 306);
  const single = fitOne(s.ink, time, f.big, area, 320, 90);
  const parts = time.split(":");
  if (metricsOf(s.ink, time, f.big(single)).ascent >= H * 0.4 || parts.length !== 2) {
    figure(s, time, area, f, { align: "center", max: single, min: 90 });
  } else {
    // Hours over minutes, both the same size, with air between them so they read as two lines.
    const gap = 22;
    const tall = (area.h - gap) / 2;
    const widest = parts[0].length >= parts[1].length ? parts[0] : parts[1];
    const size = fitOne(s.ink, widest, f.big, { ...area, h: tall }, 340, 90);
    parts.forEach((part, i) => hero(s, part, { ...area, y: area.y + i * (tall + gap), h: tall }, f.big,
      { align: "center", max: size, min: size }));
  }
  rule(s, M, 392, W - 2 * M, 2);
  block(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), box(M, 406, W - 2 * M, 48), f.word,
    { align: "center", anchor: "top", max: 40, min: 20, maxLines: 1 });
}

function weather(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  page(s);
  if (!c.weather || !c.city) return note(s, c.t("eink.weather.noCity"), f.word, 40);
  const group = weatherGroup(c.weather.code);
  top(s, c.city, clockText(c));
  const half = (W - 2 * M - 16) / 2;
  const left = box(M, 76, half, H - 76 - M);
  const right = box(M + half + 16, 76, half, H - 76 - M);
  widget(s, left, c.t("eink.weather.now"), (inner) => {
    figure(s, temp(c), { ...inner, h: inner.h - 54 }, f, { align: "center", max: 190, min: 60 });
    caps(s, c.t(`eink.weather.${group}`), inner.x + inner.w / 2, inner.y + inner.h - 10, LABEL(17), inner.w, "center");
  });
  widget(s, right, dateLine(c, { weekday: "long", day: "numeric" }), (inner) => {
    weatherGlyph(s, group, inner.x + inner.w / 2, inner.y + inner.h * 0.42, Math.min(inner.w, inner.h) * 0.36, c.weather!.day);
    const range = `${Math.round(c.weather!.high)}°  ${Math.round(c.weather!.low)}°`;
    figure(s, range, box(inner.x, inner.y + inner.h - 78, inner.w, 70), f, { align: "center", max: 70, min: 28 });
  });
}

function calendar(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const grid = monthGrid(c);
  page(s);
  top(s, String(c.now.getFullYear()), "");
  figure(s, String(grid.today), box(M, 74, 330, 290), f, { align: "center", max: 300, min: 120 });
  const rx = 392;
  block(s, dateLine(c, { weekday: "long" }), box(rx, 110, W - M - rx, 120), f.word, { align: "left", anchor: "center", max: 68, min: 24, maxLines: 2 });
  rule(s, rx, 248, W - M - rx, 3);
  block(s, dateLine(c, { month: "long" }), box(rx, 266, W - M - rx, 70), f.word, { align: "left", anchor: "center", max: 44, min: 20, maxLines: 1 });
  // The week this day sits in, as seven marks with today filled in.
  const cell = (W - 2 * M) / 7;
  const weekStart = grid.today - ((grid.offset + grid.today - 1) % 7);
  for (let i = 0; i < 7; i++) {
    const day = weekStart + i;
    const cx = M + cell * i + cell / 2;
    if (day === grid.today) {
      s.ink.beginPath();
      s.ink.arc(cx, H - 60, 26, 0, Math.PI * 2);
      s.ink.fill();
    }
    caps(s, grid.weekdays[i], cx, H - 86, LABEL(12), cell, "center");
    if (day >= 1 && day <= grid.days) {
      const inside = day === grid.today;
      if (inside) s.ink.fillStyle = "#fff";
      hero(s, String(day), box(cx - cell / 2, H - 76, cell, 34), at("inter", 700), { align: "center", max: 26, min: 16 });
      if (inside) s.ink.fillStyle = "#000";
    }
  }
}

function dashboard(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const game = shownGame(c);
  page(s);
  const half = (W - 2 * M - 16) / 2;
  widget(s, box(M, M, half, 212), c.city ?? "", (inner) => {
    figure(s, clockText(c), inner, f, { align: "center", max: 150, min: 48 });
  });
  widget(s, box(M + half + 16, M, half, 212), c.weather ? c.t(`eink.weather.${weatherGroup(c.weather.code)}`) : dateLine(c, { month: "long" }), (inner) => {
    if (c.weather) figure(s, temp(c), inner, f, { align: "center", max: 150, min: 48 });
    else figure(s, String(c.now.getDate()), inner, f, { align: "center", max: 150, min: 48 });
  });
  const wide = box(M, M + 228, W - 2 * M, H - 2 * M - 228);
  widget(s, wide, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), (inner) => {
    if (!game) {
      caps(s, c.t("eink.game.none"), inner.x, inner.y + 40, LABEL(18), inner.w);
      return;
    }
    const session = sessionMs(c);
    const value = session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session);
    const numberWidth = Math.min(inner.w * 0.42, 230);
    block(s, game.name, box(inner.x, inner.y, inner.w - numberWidth - 20, inner.h), f.word, { align: "left", anchor: "center", max: 44, min: 20, maxLines: 2 });
    figure(s, value, box(inner.x + inner.w - numberWidth, inner.y, numberWidth, inner.h), f, { align: "right", max: 74, min: 24 });
  });
}

function game(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const shown = shownGame(c);
  page(s);
  if (!shown) return note(s, c.t("eink.game.none"), f.word, 40);
  const artW = 236;
  if (c.images.cover) art(s, c.images.cover, box(0, 0, artW, H), { focus: [0.5, 0.3] });
  else {
    fill(s, box(0, 0, artW, H));
    s.ink.fillStyle = "#fff";
    block(s, shown.name, box(20, 40, artW - 40, H - 80), f.word, { align: "left", anchor: "center", max: 54, min: 20, maxLines: 4 });
    s.ink.fillStyle = "#000";
  }
  const rx = artW + 34;
  const rw = W - M - rx;
  caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), rx, 52, LABEL(13), rw);
  block(s, shown.name, box(rx, 68, rw, 104), f.word, { align: "left", anchor: "top", max: 46, min: 20, maxLines: 2 });
  const session = sessionMs(c);
  caps(s, session === null ? c.t("eink.game.total") : c.t("eink.game.session"), rx, 212, LABEL(13), rw);
  figure(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session),
    box(rx, 224, rw, 120), f, { align: "left", max: 112, min: 34 });
  const a = c.achievements;
  if (a && a.total > 0) {
    caps(s, c.t("eink.game.achievements"), rx, 388, LABEL(13), rw - 110);
    caps(s, `${a.done}/${a.total}`, W - M, 388, LABEL(15), 110, "right");
    gauge(s, box(rx, 404, rw, 22), a.done / a.total, { style: "rounded" });
  } else if (session !== null) {
    caps(s, c.t("eink.game.total"), rx, 388, LABEL(13), rw - 140);
    caps(s, c.t("eink.hours", { h: hours(c, playedMinutes(c)) }), W - M, 388, LABEL(15), 140, "right");
  }
}

function achievements(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  page(s);
  if (c.unlocked) {
    const icon = c.images.icons?.[0];
    if (icon) whole(s, icon, box(M, 128, 200, 200), 3);
    else {
      outline(s, box(M, 128, 200, 200), 3);
      figure(s, "★", box(M, 128, 200, 200), f, { align: "center", max: 120, min: 40 });
    }
    const rx = M + 230;
    const rw = W - M - rx;
    caps(s, c.t("eink.ach.new"), rx, 108, LABEL(14), rw);
    block(s, c.unlocked.name, box(rx, 128, rw, 150), f.word, { align: "left", anchor: "center", max: 56, min: 22, maxLines: 3 });
    if (c.unlocked.rarity > 0) {
      rule(s, rx, 294, rw, 3);
      caps(s, c.t("eink.ach.rarity", { p: Math.round(c.unlocked.rarity * 10) / 10 }), rx, 326, LABEL(14), rw);
    }
    return;
  }
  const a = c.achievements;
  if (!a || a.total === 0) return note(s, c.t("eink.ach.none"), f.word, 40);
  top(s, c.t("eink.ach.title"), shownGame(c)?.name ?? "");
  const cx = 168;
  const cy = 258;
  dial(s, cx, cy, 128, a.done / a.total, 16);
  figure(s, `${Math.round((a.done / a.total) * 100)}%`, box(cx - 96, cy - 54, 192, 108), f, { align: "center", max: 86, min: 28 });
  caps(s, `${a.done}/${a.total}`, cx, cy + 92, LABEL(14), 192, "center");
  const rx = 340;
  const rw = W - M - rx;
  const next = a.next.slice(0, 2);
  next.forEach((item, i) => {
    const y = 112 + i * 148;
    caps(s, item.rarity > 0 ? `${Math.round(item.rarity)} %` : c.t("eink.ach.title"), rx, y, LABEL(13), rw);
    block(s, item.name, box(rx, y + 14, rw, 92), f.word, { align: "left", anchor: "top", max: 38, min: 20, maxLines: 2 });
    if (i === 0) rule(s, rx, y + 122, rw, 2);
  });
}

function steam(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  page(s);
  if (c.friends.online === 0) return note(s, c.t("eink.steam.quiet"), f.word, 40);
  top(s, c.t("eink.screen.steam"), clockText(c));
  figure(s, String(c.friends.online), box(M, 74, 352, 268), f, { align: "left", max: 268, min: 90 });
  caps(s, c.t("eink.steam.online"), M + 4, 390, LABEL(22), 352);
  const rx = 406;
  const rw = W - M - rx;
  outline(s, box(rx, 74, rw, 268), 2, 26);
  figure(s, String(c.friends.playing), box(rx + 16, 110, rw - 32, 150), f, { align: "center", max: 150, min: 48 });
  caps(s, c.t("eink.steam.playing"), rx + rw / 2, 300, LABEL(16), rw - 32, "center");
  const first = c.friends.games[0];
  if (first) caps(s, first.name, rx, 390, LABEL(15), rw);
}

function newspaper(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const { hours: fortnightHours, lead } = fortnight(c);
  page(s);
  top(s, c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"),
    c.edition === "morning" ? c.t("eink.paper.morning") : c.edition === "evening" ? c.t("eink.paper.evening") : c.t("eink.paper.special"));
  const headline = lead
    ? c.t("eink.paper.lead.played", { game: lead.name, h: Math.round(lead.minutesTwoWeeks / 60) })
    : c.t("eink.paper.lead.idle");
  block(s, headline, box(M, 84, W - 2 * M, 236), f.word, { align: "left", anchor: "center", max: 76, min: 26, maxLines: 4 });
  rule(s, M, 340, W - 2 * M, 3);
  caps(s, c.t("eink.paper.week"), M, 374, LABEL(13), 240);
  figure(s, c.t("eink.hours", { h: fortnightHours }), box(M, 384, 240, 68), f, { align: "left", max: 68, min: 26 });
  if (lead) {
    caps(s, c.t("eink.paper.top"), W - M, 374, LABEL(13), W - 2 * M - 270, "right");
    line(s, lead.name, W - M, 428, f.word(26), W - 2 * M - 270, "right");
  }
}

function bonsai(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const stage = bonsaiStage(c.bonsai.hours);
  page(s);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: -10, y: 0, w: 376, h: H });
  const rx = 372;
  const rw = W - M - rx;
  caps(s, c.t("eink.bonsai.title"), rx, 96, LABEL(13), rw);
  const day = Math.max(1, Math.floor((c.now.getTime() - c.bonsai.plantedAt) / 86_400_000) + 1);
  figure(s, String(day), box(rx, 112, rw, 164), f, { align: "left", max: 164, min: 60 });
  caps(s, c.t("eink.bonsai.days"), rx, 306, LABEL(15), rw);
  rule(s, rx, 328, rw, 3);
  caps(s, c.t(`eink.bonsai.stage.${stage}`), rx, 364, LABEL(16), rw);
  caps(s, c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }), rx, 396, LABEL(14), rw);
}

function photos(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  art(s, image, box(0, 0, W, H), { focus: [0.5, 0.5] });
  // The hour is knocked out of the picture itself: on this panel the ink layer can only darken.
  artFill(s, box(0, H - 152, W, 152), "#000");
  const time = clockText(c);
  s.ink.font = f.big(104);
  const width = Math.min(s.ink.measureText(time).width, W * 0.56);
  overArt(s, time, M, H - 44, f.big(104));
  const right = W - M;
  const room = right - (M + width + 28);
  overArtLine(s, c.t("eink.photo.taken", { game: gameNameOf(c, c.screenshot.appid) }), right, H - 86, LABEL(17), room, "right");
  overArtLine(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }).toUpperCase(), right, H - 50, LABEL(13), room, "right");
}

function notebook(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  caps(s, c.t("eink.notebook.title"), M, 46, LABEL(13), W - 2 * M);
  whole(s, image, box(M, 62, W - 2 * M, 300), 2);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  block(s, gameNameOf(c, c.screenshot.appid), box(M, 380, W - 2 * M - 180, 70), f.word, { align: "left", anchor: "center", max: 46, min: 20, maxLines: 2 });
  figure(s, c.t("eink.minutes", { m: ago }), box(W - M - 170, 380, 170, 70), f, { align: "right", max: 54, min: 22 });
}

function forgotten(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  page(s);
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  if (picture) art(s, picture, box(0, 0, W, 288), { focus: [0.5, 0.35] });
  else rule(s, 0, 286, W, 2);
  fill(s, box(0, 288, W, H - 288));
  s.ink.fillStyle = "#fff";
  s.ink.strokeStyle = "#fff";
  caps(s, c.t("eink.forgotten.label"), M, 326, LABEL(13), W - 2 * M - 160);
  const months = Math.max(1, Math.round((c.now.getTime() - lost.lastPlayed) / (30 * 86_400_000)));
  const wide = lost.never ? W - 2 * M : W - 2 * M - 170;
  block(s, lost.name, box(M, 338, wide, 110), f.word, { align: "left", anchor: "top", max: 52, min: 20, maxLines: 2 });
  if (!lost.never) {
    figure(s, String(months), box(W - M - 150, 326, 150, 86), f, { align: "right", max: 86, min: 30 });
    caps(s, c.t("eink.forgotten.months"), W - M, 442, LABEL(12), 190, "right");
  }
  s.ink.fillStyle = "#000";
  s.ink.strokeStyle = "#000";
}

function sleep(s: Surface, c: InkContext): void {
  const f = faceOf(c);
  page(s);
  outline(s, box(M, M, W - 2 * M, H - 2 * M), 2, 30);
  caps(s, c.t("eink.sleep.title"), W / 2, 104, LABEL(14), W - 4 * M, "center");
  figure(s, clockText(c), box(2 * M, 128, W - 4 * M, 200), f, { align: "center", max: 220, min: 80 });
  const last = c.lastGame?.name;
  rule(s, 2 * M, 356, W - 4 * M, 2);
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), W / 2, 394, LABEL(14), W - 4 * M, "center");
  if (last) line(s, c.t("eink.sleep.last", { game: last }), W / 2, 430, SMALL(19), W - 4 * M - 20, "center");
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const standby: InkStyle = {
  id: "standby",
  fonts: (face) => (FACES[face] ?? FACES.round).keys,
  pages: PAGES,
};
