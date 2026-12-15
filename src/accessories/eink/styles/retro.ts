// Retro. The faceplate as a handheld console: a double pixel frame, a title bar in Silkscreen, the
// figures on a seven-segment readout with its unlit digits showing through, bars made of blocks and
// the running text on a terminal face.

import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { Surface } from "../render/surface";
import {
  bonsaiDay, clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, monthsSince,
  noAchievements, paperHeadline, playedMinutes, sessionMs, shownGame, weatherGroup, type InkContext
} from "../screens";
import {
  art, at, BLACK, block, box, type Box, caps, dots, fill, gauge, H, hero, layoutMixed, line,
  type MixedFont, note, onArt, outline, page, paintMixed, pen, rule, W, WHITE, whole,
} from "./kit";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 30;
const PIXEL = at("silkscreen", 400);
const PIXEL_BOLD = at("silkscreen", 700);
const TERM = at("vt323", 400);
const SEG = at("dseg", 700);
const DOT = at("doto", 700);

/** The console's shell: a thick outer frame, a hairline inside it and a title bar across the top. */
function shell(s: Surface, left: string, right: string): Box {
  page(s);
  outline(s, box(6, 6, W - 12, H - 12), 4);
  outline(s, box(14, 14, W - 28, H - 28), 2);
  const bar = box(14, 14, W - 28, 44);
  const a = onArt(s);
  pen(a, BLACK);
  fill(a, bar);
  pen(a, WHITE);
  caps(a, left, bar.x + 14, bar.y + 29, PIXEL_BOLD(14), bar.w * 0.6, "left", 1);
  if (right) caps(a, right, bar.x + bar.w - 14, bar.y + 29, PIXEL(12), bar.w * 0.34, "right", 1);
  return box(M, 76, W - 2 * M, H - 76 - M);
}

/**
 * A seven-segment readout: the unlit digits are laid down first in grey, so the dithering gives the
 * ghost of a display that is only showing some of its segments.
 */
function readout(s: Surface, value: string, r: Box, max = 200): number {
  // Seven segments spell no letters: the unit goes beside the figures, in the console's own face.
  const font: MixedFont = { digits: SEG, rest: TERM, ratio: 0.44 };
  const laid = layoutMixed(s.ink, value, r, font, { align: "left", max, min: 24, anchor: "top" });
  // The unlit segments go down first, pale enough that the dithering leaves only a scatter of dots.
  const a = onArt(s);
  a.ink.save();
  a.ink.fillStyle = "rgb(214,214,214)";
  a.ink.textAlign = "left";
  a.ink.font = SEG(laid.size);
  for (const run of laid.runs) if (run.digits) a.ink.fillText(run.text.replace(/[0-9]/g, "8"), run.x, run.y);
  a.ink.restore();
  paintMixed(s, laid, font);
  return laid.baseline;
}

/** A span of time as a readout would show it: hours and minutes, two digits after the colon. */
function segments(ms: number): string {
  const minutes = Math.max(0, Math.round(ms / 60_000));
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}

/**
 * A label in the console's own voice: pixels, wide tracking, a small square ahead of it. Silkscreen
 * has no degree sign and little else beyond the alphabet, so a label that carries one asks for the
 * terminal face instead.
 */
function tag(s: Surface, value: string, x: number, y: number, width: number, size = 13, font = PIXEL_BOLD): void {
  fill(s, box(x, y - size + 2, size - 4, size - 4));
  caps(s, value, x + size + 2, y, font(size), width - size - 2, "left", 1);
}

/** Weather drawn with blocks, the way a handheld with forty pixels to spare would have drawn it. */
function blockWeather(s: Surface, group: string, x: number, y: number, size: number, day: boolean): void {
  const u = Math.max(3, Math.round(size / 8));
  const put = (cx: number, cy: number, w = 1, h = 1) => fill(s, box(x + cx * u, y + cy * u, w * u, h * u));
  if (group === "clear") {
    if (day) {
      put(-1, -1, 2, 2);
      put(-3, -1, 1, 2);
      put(1, -1, 1, 2);
      put(-1, -3, 2, 1);
      put(-1, 1, 2, 1);
      put(-3, -3);
      put(1, 1);
      put(1, -3);
      put(-3, 1);
    } else {
      put(-2, -3, 3, 1);
      put(-3, -2, 1, 3);
      put(-2, 1, 3, 1);
      put(1, -2, 1, 1);
    }
    return;
  }
  put(-3, -1, 6, 2);
  put(-2, -2, 4, 1);
  put(-1, -3, 2, 1);
  if (group === "rain" || group === "storm") {
    put(-2, 2);
    put(0, 2);
    put(2, 2);
    put(-1, 3);
    put(1, 3);
  } else if (group === "snow") {
    put(-2, 2);
    put(1, 2);
    put(-1, 3);
    put(2, 3);
  } else if (group === "fog") {
    put(-3, 2, 5, 1);
    put(-2, 3, 5, 1);
  }
}

function newspaper(s: Surface, c: InkContext): void {
  const { top, hours: fortnightHours } = fortnight(c);
  const inner = shell(s, c.t("eink.paper.news"), c.edition === "morning" ? c.t("eink.paper.morning") : c.t("eink.paper.evening"));
  const headline = paperHeadline(c);
  block(s, headline, box(inner.x, inner.y + 6, inner.w, 132), TERM, { align: "left", anchor: "top", max: 56, min: 26, maxLines: 3 });
  dots(s, inner.x, inner.y + 150, inner.w, 4, 6);
  tag(s, c.t("eink.paper.week"), inner.x, inner.y + 194, 300);
  readout(s, String(fortnightHours), box(inner.x, inner.y + 206, 200, 92), 92);
  caps(s, c.t(countKey("eink.paper.weekUnit", fortnight(c).hours)), inner.x, inner.y + 322, PIXEL(12), 300, "left", 1);
  const rx = inner.x + 300;
  const rw = inner.x + inner.w - rx;
  tag(s, c.t("eink.paper.top"), rx, inner.y + 194, rw);
  const most = Math.max(1, ...top.map((g) => g.minutesTwoWeeks));
  top.slice(0, 3).forEach((g, i) => {
    const y = inner.y + 220 + i * 38;
    line(s, g.name, rx, y, TERM(24), rw);
    gauge(s, box(rx, y + 8, rw, 12), g.minutesTwoWeeks / most, { style: "blocks", segments: 14, weight: 2 });
  });
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  const inner = shell(s, c.t("eink.bonsai.title"), c.t(`eink.bonsai.stage.${stage}`));
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: inner.x - 10, y: inner.y, w: 320, h: inner.h });
  const rx = inner.x + 320;
  const rw = inner.x + inner.w - rx;
  tag(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), rx, inner.y + 40, rw);
  const day = bonsaiDay(c);
  readout(s, String(day), box(rx, inner.y + 56, rw, 110), 110);
  dots(s, rx, inner.y + 194, rw, 4, 6);
  tag(s, c.t("eink.game.total"), rx, inner.y + 240, rw);
  readout(s, c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }), box(rx, inner.y + 254, rw, 70), 70);
}

function clock(s: Surface, c: InkContext): void {
  const inner = shell(s, c.t("eink.screen.clock"), c.city ?? "");
  readout(s, clockText(c), { ...inner, y: inner.y + 24, w: inner.w, h: 190 }, 190);
  dots(s, inner.x, inner.y + 254, inner.w, 4, 6);
  line(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), inner.x, inner.y + 310, TERM(40), inner.w);
  if (c.weather) {
    const group = weatherGroup(c.weather.code);
    blockWeather(s, group, inner.x + 36, inner.y + 358, 54, c.weather.day);
    line(s, `${Math.round(c.weather.temp)}° ${c.t(`eink.weather.${group}`)}`, inner.x + 90, inner.y + 372, TERM(34), inner.w - 90);
  }
}

function weather(s: Surface, c: InkContext): void {
  if (!c.weather || !c.city) {
    shell(s, c.t("eink.screen.weather"), "");
    return note(s, c.t("eink.weather.noCity"), TERM, 40);
  }
  const group = weatherGroup(c.weather.code);
  const inner = shell(s, c.city, clockText(c));
  readout(s, `${Math.round(c.weather.temp)}°`, box(inner.x, inner.y + 30, 330, 170), 170);
  blockWeather(s, group, inner.x + 450, inner.y + 110, 110, c.weather.day);
  dots(s, inner.x, inner.y + 238, inner.w, 4, 6);
  line(s, c.t(`eink.weather.${group}`), inner.x, inner.y + 298, TERM(48), inner.w);
  tag(s, c.t("eink.weather.range", { high: Math.round(c.weather.high), low: Math.round(c.weather.low) }),
    inner.x, inner.y + 352, inner.w, 24, TERM);
}

function calendar(s: Surface, c: InkContext): void {
  const grid = monthGrid(c);
  const inner = shell(s, dateLine(c, { month: "long" }), String(c.now.getFullYear()));
  const cw = inner.w / 7;
  grid.weekdays.forEach((name, i) => caps(s, name, inner.x + cw * i + cw / 2, inner.y + 22, PIXEL(12), cw, "center", 1));
  rule(s, inner.x, inner.y + 32, inner.w, 2);
  for (let d = 1; d <= grid.days; d++) {
    const cell = grid.offset + d - 1;
    const x = inner.x + (cell % 7) * cw;
    const y = inner.y + 44 + Math.floor(cell / 7) * 56;
    const today = d === grid.today;
    if (today) {
      fill(s, box(x + 4, y, cw - 8, 46));
      pen(s, WHITE);
    }
    hero(s, String(d), box(x + 6, y + 8, cw - 12, 30), DOT, { align: "center", max: 30, min: 18 });
    if (today) pen(s, BLACK);
  }
}

function dashboard(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  const inner = shell(s, c.t("eink.screen.dashboard"), dateLine(c, { day: "numeric", month: "short" }));
  readout(s, clockText(c), box(inner.x, inner.y + 16, 330, 110), 110);
  if (c.weather) {
    readout(s, `${Math.round(c.weather.temp)}°`, box(inner.x + 380, inner.y + 16, inner.w - 380, 110), 110);
    caps(s, c.t(`eink.weather.${weatherGroup(c.weather.code)}`), inner.x + 380, inner.y + 152, PIXEL(12), inner.w - 380, "left", 1);
  }
  caps(s, dateLine(c, { weekday: "long" }), inner.x, inner.y + 152, PIXEL(12), 330, "left", 1);
  dots(s, inner.x, inner.y + 172, inner.w, 4, 6);
  if (shown) {
    tag(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), inner.x, inner.y + 216, inner.w);
    line(s, shown.name, inner.x, inner.y + 256, TERM(34), inner.w);
    const session = sessionMs(c);
    line(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session),
      inner.x, inner.y + 300, TERM(30), 300);
  }
  tag(s, c.t("eink.screen.steam"), inner.x, inner.y + 342, inner.w);
  line(s, `${c.friends.online} ${c.t(countKey("eink.steam.online", c.friends.online))}  ${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`,
    inner.x, inner.y + 382, TERM(30), inner.w);
}

function game(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  if (!shown) {
    shell(s, c.t("eink.screen.game"), "");
    return note(s, c.t("eink.game.none"), TERM, 40);
  }
  const inner = shell(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), c.t("eink.screen.game"));
  if (c.images.cover) art(s, c.images.cover, box(inner.x, inner.y, 168, 250), { focus: [0.5, 0.3], frame: 3 });
  const rx = c.images.cover ? inner.x + 192 : inner.x;
  const rw = inner.x + inner.w - rx;
  block(s, shown.name, box(rx, inner.y, rw, 84), TERM, { align: "left", anchor: "top", max: 44, min: 24, maxLines: 2 });
  const session = sessionMs(c);
  tag(s, session === null ? c.t("eink.game.total") : c.t("eink.game.session"), rx, inner.y + 126, rw);
  // A seven-segment display counts in digits: the session goes up as hours and minutes, not as words.
  readout(s, session === null ? c.t("eink.hours", { h: Math.round(playedMinutes(c) / 60) }) : segments(session),
    box(rx, inner.y + 140, rw, 86), 86);
  const a = c.achievements;
  if (a && a.total > 0) {
    tag(s, c.t("eink.game.achievements"), inner.x, inner.y + 300, inner.w - 120);
    caps(s, `${a.done}/${a.total}`, inner.x + inner.w, inner.y + 300, PIXEL_BOLD(14), 120, "right", 1);
    gauge(s, box(inner.x, inner.y + 316, inner.w, 26), a.done / a.total, { style: "blocks", segments: 20, weight: 2 });
  }
  if (session !== null) caps(s, c.t("eink.hours", { h: hours(c, playedMinutes(c)) }), inner.x, inner.y + 380, PIXEL(13), inner.w, "left", 1);
}

function achievements(s: Surface, c: InkContext): void {
  if (c.unlocked) {
    const inner = shell(s, c.t("eink.ach.new"), shownGame(c)?.name ?? "");
    const icon = c.images.icons?.[0];
    if (icon) whole(s, icon, box(inner.x, inner.y + 20, 150, 150), 3);
    const rx = inner.x + 176;
    const rw = inner.x + inner.w - rx;
    block(s, c.unlocked.name, box(rx, inner.y + 20, rw, 150), TERM, { align: "left", anchor: "center", max: 52, min: 26, maxLines: 3 });
    dots(s, inner.x, inner.y + 204, inner.w, 4, 6);
    block(s, c.unlocked.description, box(inner.x, inner.y + 228, inner.w, 80), TERM, { align: "left", anchor: "top", max: 30, min: 22, maxLines: 2 });
    if (c.unlocked.rarity > 0) tag(s, c.t("eink.ach.rarity", { p: Math.round(c.unlocked.rarity * 10) / 10 }), inner.x, inner.y + 352, inner.w, 14);
    return;
  }
  const a = c.achievements;
  if (!a || !a.next.length) {
    shell(s, c.t("eink.screen.achievements"), "");
    return note(s, noAchievements(c), TERM, 40);
  }
  const inner = shell(s, c.t("eink.ach.title"), shownGame(c)?.name ?? "");
  a.next.slice(0, 3).forEach((item, i) => {
    const y = inner.y + 14 + i * 124;
    line(s, item.name, inner.x, y + 26, TERM(32), inner.w - 110);
    line(s, item.description, inner.x, y + 58, TERM(24), inner.w - 110);
    if (item.rarity > 0) {
      // Silkscreen draws no per cent sign worth reading at this size: the bar underneath says it.
      caps(s, String(Math.round(item.rarity)), inner.x + inner.w, y + 26, PIXEL_BOLD(16), 110, "right", 1);
      gauge(s, box(inner.x, y + 76, inner.w, 16), item.rarity / 100, { style: "blocks", segments: 20, weight: 2 });
    }
    if (i < 2) dots(s, inner.x, y + 104, inner.w, 4, 6);
  });
}

function photos(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  const inner = shell(s, c.t("eink.screen.photos"), clockText(c));
  art(s, image, box(inner.x, inner.y, inner.w, inner.h - 56), { focus: [0.5, 0.5], frame: 3 });
  line(s, gameNameOf(c, c.screenshot.appid), inner.x, inner.y + inner.h - 14, TERM(32), inner.w - 150);
  caps(s, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "short" }).format(c.screenshot.createdAt),
    inner.x + inner.w, inner.y + inner.h - 18, PIXEL(12), 150, "right", 1);
}

function notebook(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  const inner = shell(s, c.t("eink.notebook.title"), c.t("eink.minutes", { m: ago }));
  whole(s, image, box(inner.x, inner.y, inner.w, inner.h - 60), 3);
  line(s, gameNameOf(c, c.screenshot.appid), inner.x, inner.y + inner.h - 16, TERM(34), inner.w);
}

function steam(s: Surface, c: InkContext): void {
  if (c.friends.online === 0) {
    shell(s, c.t("eink.screen.steam"), "");
    return note(s, c.t("eink.steam.quiet"), TERM, 40);
  }
  const inner = shell(s, c.t("eink.screen.steam"), clockText(c));
  tag(s, c.t(countKey("eink.steam.online", c.friends.online)), inner.x, inner.y + 32, 280);
  readout(s, String(c.friends.online), box(inner.x, inner.y + 48, 280, 150), 150);
  tag(s, c.t(countKey("eink.steam.playing", c.friends.playing)), inner.x, inner.y + 232, 280);
  readout(s, String(c.friends.playing), box(inner.x, inner.y + 248, 280, 90), 90);
  const rx = inner.x + 310;
  const rw = inner.x + inner.w - rx;
  tag(s, c.t("eink.steam.games"), rx, inner.y + 32, rw);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 5).forEach((g, i) => {
    const y = inner.y + 70 + i * 54;
    line(s, g.name, rx, y, TERM(26), rw - 44);
    caps(s, String(g.count), inner.x + inner.w, y, PIXEL_BOLD(14), 40, "right", 1);
    gauge(s, box(rx, y + 10, rw, 14), g.count / most, { style: "blocks", segments: 12, weight: 2 });
  });
}

function forgotten(s: Surface, c: InkContext): void {
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  const inner = shell(s, c.t("eink.forgotten.label"), c.t("eink.screen.forgotten"));
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  if (picture) art(s, picture, box(inner.x, inner.y, inner.w, 174), { focus: [0.5, 0.35], frame: 3 });
  block(s, lost.name, box(inner.x, inner.y + 190, inner.w, 74), TERM, { align: "left", anchor: "top", max: 44, min: 24, maxLines: 2 });
  const months = monthsSince(c, lost.lastPlayed);
  if (!lost.never) {
    readout(s, String(months), box(inner.x, inner.y + 272, 130, 68), 68);
    caps(s, c.t(countKey("eink.forgotten.months", months)), inner.x + 146, inner.y + 324, PIXEL_BOLD(14), inner.w - 146, "left", 1);
  } else {
    line(s, c.t("eink.forgotten.never"), inner.x, inner.y + 310, TERM(28), inner.w);
  }
}

/** The console asleep: the tree on the left, the days on the readout, no hour to go stale. */
function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  const inner = shell(s, c.t("eink.sleep.title"), c.t(`eink.bonsai.stage.${stage}`));
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: inner.x - 10, y: inner.y, w: 320, h: inner.h - 40 });
  const rx = inner.x + 320;
  const rw = inner.x + inner.w - rx;
  tag(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), rx, inner.y + 60, rw);
  readout(s, String(bonsaiDay(c)), box(rx, inner.y + 76, rw, 120), 120);
  dots(s, inner.x, inner.y + inner.h - 70, inner.w, 4, 6);
  const last = c.lastGame?.name;
  if (last) line(s, c.t("eink.sleep.last", { game: last }), inner.x, inner.y + inner.h - 24, TERM(28), inner.w);
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const retro: InkStyle = {
  id: "retro",
  fonts: () => ["silkscreen", "vt323", "dseg", "doto"],
  pages: PAGES,
};
