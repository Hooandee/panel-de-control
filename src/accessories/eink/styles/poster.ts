// Póster. A picture bled to all four edges with a band of giant condensed capitals over it, the way
// a film poster carries its title. Where there is no picture, the type becomes the poster: Big
// Shoulders stacked to fill the sheet, with a line of Instrument Serif for contrast.

import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { FontAt, Surface } from "../render/surface";
import {
  bonsaiDay, clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, monthsSince,
  noAchievements, playedMinutes, sessionMs, shownGame, weatherGlyph, weatherGroup, type InkContext
} from "../screens";
import {
  art, artFill, at, BLACK, block, box, type Box, caps, fill, gauge, H, hero, line, note, onArt,
  outline, overArtLine, page, pen, rule, W, WHITE, whole,
} from "./kit";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 30;
const TITLE = at("shoulders", 800);
const SUB = at("shoulders", 600);
const QUOTE = at("instrument", 400);
const LABEL = at("inter", 700);

/** The band a poster carries its title in: black over the picture, with the words knocked out. */
function band(s: Surface, r: Box, title: string, kicker: string, foot: string, font: FontAt = TITLE, footRight = ""): void {
  // Painted on the art layer: that is where the words can be white and the bed black.
  const a = onArt(s);
  pen(a, BLACK);
  fill(a, r);
  pen(a, WHITE);
  const inner = { x: r.x + M, y: r.y + 14, w: r.w - 2 * M, h: r.h - 28 };
  if (kicker) caps(a, kicker, inner.x, inner.y + 14, LABEL(13), inner.w);
  const titleTop = inner.y + (kicker ? 22 : 0);
  const titleHeight = inner.h - (kicker ? 22 : 0) - (foot ? 30 : 0);
  block(a, title, { x: inner.x, y: titleTop, w: inner.w, h: titleHeight }, font, { align: "left", anchor: "center", max: 86, min: 24, maxLines: 2 });
  // Two things at the foot of a band sit at its two ends; nothing joins them.
  const footWidth = footRight ? inner.w * 0.55 : inner.w;
  if (foot) caps(a, foot, inner.x, r.y + r.h - 18, LABEL(13), footWidth);
  if (footRight) caps(a, footRight, inner.x + inner.w, r.y + r.h - 18, LABEL(13), inner.w - footWidth - 12, "right");
}

/** A sheet with no picture on it: the words themselves are the poster. */
function sheet(s: Surface, kicker: string, title: string, foot: string): void {
  page(s);
  caps(s, kicker, M, 56, LABEL(14), W - 2 * M);
  rule(s, M, 68, W - 2 * M, 4);
  block(s, title.toUpperCase(), box(M, 88, W - 2 * M, 300), TITLE, { align: "left", anchor: "center", max: 180, min: 40, maxLines: 3 });
  rule(s, M, 400, W - 2 * M, 4);
  if (foot) line(s, foot, M, 448, QUOTE(34), W - 2 * M);
}

function newspaper(s: Surface, c: InkContext): void {
  const { hours: fortnightHours, lead } = fortnight(c);
  const headline = lead ? lead.name : c.t("eink.paper.lead.idle");
  const picture = c.images.hero ?? c.images.cover;
  page(s);
  if (picture) {
    // The picture is the poster; the headline runs across a band at its foot.
    coverArt(s, picture, box(0, 0, W, H));
    band(s, box(0, H - 196, W, 196), headline,
      c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"),
      c.t("eink.paper.week"), TITLE, c.t("eink.hours", { h: fortnightHours }));
    return;
  }
  sheet(s, c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"), headline,
    c.t("eink.hours", { h: fortnightHours }));
}

/** Art across the whole sheet, with a hairline so the page has an edge even on a pale picture. */
function coverArt(s: Surface, image: NonNullable<InkContext["images"]["cover"]>, r: Box, focus: [number, number] = [0.5, 0.35]): void {
  art(s, image, r, { focus });
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  const day = bonsaiDay(c);
  page(s);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 60, y: -28, w: 528, h: 470 });
  band(s, box(0, H - 168, W, 168), `${day} ${c.t(countKey("eink.bonsai.days", bonsaiDay(c)))}`, c.t("eink.bonsai.title"),
    c.t(`eink.bonsai.stage.${stage}`), TITLE, c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }));
}

function clock(s: Surface, c: InkContext): void {
  page(s);
  caps(s, c.city ?? c.t("eink.screen.clock"), M, 54, LABEL(14), W - 2 * M - 200);
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), W - M, 54, LABEL(14), 260, "right");
  rule(s, M, 66, W - 2 * M, 4);
  hero(s, clockText(c), box(M, 78, W - 2 * M, 262), TITLE, { align: "center", max: 300, min: 100 });
  rule(s, M, 356, W - 2 * M, 4);
  if (c.weather) {
    const group = weatherGroup(c.weather.code);
    weatherGlyph(s, group, M + 36, 420, 30, c.weather.day);
    line(s, `${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${group}`)}`, M + 82, 434, QUOTE(42), W - 2 * M - 120);
  } else {
    line(s, dateLine(c, { year: "numeric", month: "long" }), M, 434, QUOTE(42), W - 2 * M);
  }
}

function weather(s: Surface, c: InkContext): void {
  if (!c.weather || !c.city) {
    page(s);
    return note(s, c.t("eink.weather.noCity"), QUOTE, 40);
  }
  const group = weatherGroup(c.weather.code);
  page(s);
  caps(s, c.city, M, 54, LABEL(14), W - 2 * M - 180);
  caps(s, clockText(c), W - M, 54, LABEL(14), 160, "right");
  rule(s, M, 66, W - 2 * M, 4);
  hero(s, `${Math.round(c.weather.temp)}°`, box(M, 82, 380, 250), TITLE, { align: "left", max: 290, min: 90 });
  weatherGlyph(s, group, 520, 200, 86, c.weather.day);
  rule(s, M, 348, W - 2 * M, 4);
  line(s, c.t(`eink.weather.${group}`), M, 404, QUOTE(52), W - 2 * M);
  caps(s, c.t("eink.weather.range", { high: Math.round(c.weather.high), low: Math.round(c.weather.low) }), W - M, 450, LABEL(16), 300, "right");
}

function calendar(s: Surface, c: InkContext): void {
  const grid = monthGrid(c);
  page(s);
  caps(s, String(c.now.getFullYear()), M, 54, LABEL(14), 200);
  caps(s, dateLine(c, { weekday: "long" }), W - M, 54, LABEL(14), 260, "right");
  rule(s, M, 66, W - 2 * M, 4);
  block(s, dateLine(c, { month: "long" }).toUpperCase(), box(M, 78, W - 2 * M, 150), TITLE, { align: "left", anchor: "center", max: 150, min: 40, maxLines: 1 });
  const cw = (W - 2 * M) / 7;
  const gy = 262;
  grid.weekdays.forEach((name, i) => caps(s, name, M + cw * i + cw / 2, gy, LABEL(12), cw, "center"));
  rule(s, M, gy + 10, W - 2 * M, 2);
  // Only the week around today: a poster shows one thing, not a whole month.
  const weekStart = grid.today - ((grid.offset + grid.today - 1) % 7);
  for (let i = 0; i < 7; i++) {
    const day = weekStart + i;
    if (day < 1 || day > grid.days) continue;
    const x = M + cw * i;
    if (day === grid.today) {
      fill(s, box(x + 2, gy + 24, cw - 4, 110));
      pen(s, WHITE);
    }
    hero(s, String(day), box(x + 8, gy + 44, cw - 16, 72), TITLE, { align: "center", max: 72, min: 22 });
    if (day === grid.today) pen(s, BLACK);
  }
  rule(s, M, 420, W - 2 * M, 4);
  caps(s, dateLine(c, { day: "numeric", month: "long", year: "numeric" }), M, 456, LABEL(15), W - 2 * M);
}

function dashboard(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  caps(s, c.city ?? c.t("eink.screen.dashboard"), M, 54, LABEL(14), W - 2 * M - 200);
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), W - M, 54, LABEL(14), 280, "right");
  rule(s, M, 66, W - 2 * M, 4);
  hero(s, clockText(c), box(M, 80, 372, 170), TITLE, { align: "left", max: 190, min: 60 });
  if (c.weather) {
    hero(s, `${Math.round(c.weather.temp)}°`, box(430, 80, W - M - 430, 150), TITLE, { align: "right", max: 150, min: 50 });
    caps(s, c.t(`eink.weather.${weatherGroup(c.weather.code)}`), W - M, 248, LABEL(14), 220, "right");
  }
  rule(s, M, 272, W - 2 * M, 4);
  if (shown) {
    const session = sessionMs(c);
    caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), M, 310, LABEL(13), W - 2 * M - 220);
    block(s, shown.name, box(M, 322, W - 2 * M - 230, 76), SUB, { align: "left", anchor: "top", max: 46, min: 20, maxLines: 2 });
    line(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session),
      W - M, 356, QUOTE(46), 220, "right");
  }
  rule(s, M, 412, W - 2 * M, 2);
  caps(s, `${c.friends.online} ${c.t(countKey("eink.steam.online", c.friends.online))}`, M, 452, LABEL(15), (W - 2 * M) * 0.5);
  caps(s, `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, W - M, 452, LABEL(15), (W - 2 * M) * 0.45, "right");
}

function game(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  if (!shown) return note(s, c.t("eink.game.none"), QUOTE, 40);
  const session = sessionMs(c);
  const value = session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session);
  const picture = c.images.cover;
  if (picture) {
    coverArt(s, picture, box(0, 0, W, H), [0.5, 0.28]);
    band(s, box(0, H - 208, W, 208), shown.name, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"),
      session === null ? c.t("eink.game.total") : c.t("eink.game.session"), TITLE, value);
    return;
  }
  sheet(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), shown.name, value);
}

function achievements(s: Surface, c: InkContext): void {
  page(s);
  if (c.unlocked) {
    const icon = c.images.icons?.[0];
    if (icon) whole(s, icon, box(W / 2 - 92, 86, 184, 184), 3);
    caps(s, c.t("eink.ach.new"), M, 54, LABEL(14), W - 2 * M);
    rule(s, M, 66, W - 2 * M, 4);
    band(s, box(0, H - 164, W, 164), c.unlocked.name, "",
      c.unlocked.rarity > 0 ? c.t("eink.ach.rarity", { p: Math.round(c.unlocked.rarity * 10) / 10 }) : "");
    return;
  }
  const a = c.achievements;
  if (!a || !a.next.length) return note(s, noAchievements(c), QUOTE, 40);
  caps(s, c.t("eink.ach.title"), M, 54, LABEL(14), W - 2 * M - 200);
  caps(s, shownGame(c)?.name ?? "", W - M, 54, LABEL(14), 260, "right");
  rule(s, M, 66, W - 2 * M, 4);
  const next = a.next[0];
  block(s, next.name.toUpperCase(), box(M, 84, W - 2 * M, 184), TITLE, { align: "left", anchor: "center", max: 120, min: 34, maxLines: 2 });
  line(s, next.description, M, 316, QUOTE(30), W - 2 * M);
  rule(s, M, 342, W - 2 * M, 4);
  if (next.rarity > 0) {
    caps(s, c.t("eink.ach.rarity", { p: Math.round(next.rarity) }), M, 382, LABEL(14), W - 2 * M);
    gauge(s, box(M, 396, W - 2 * M, 22), next.rarity / 100, { weight: 3 });
  }
  if (a.total > 0) caps(s, `${a.done}/${a.total}`, W - M, 456, LABEL(16), 200, "right");
}

function photos(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  coverArt(s, image, box(0, 0, W, H), [0.5, 0.5]);
  // A poster signs its picture in a corner instead of covering it with a band.
  artFill(s, box(0, H - 76, W, 76), BLACK);
  overArtLine(s, gameNameOf(c, c.screenshot.appid).toUpperCase(), M, H - 28, SUB(44), W - 2 * M - 180);
  overArtLine(s, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "long" }).format(c.screenshot.createdAt),
    W - M, H - 30, LABEL(16), 180, "right");
}

function notebook(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  page(s);
  coverArt(s, image, box(0, 0, W, 352), [0.5, 0.5]);
  outline(s, box(0, 0, W, 352), 3);
  caps(s, c.t("eink.notebook.title"), M, 392, LABEL(14), 240);
  block(s, gameNameOf(c, c.screenshot.appid).toUpperCase(), box(M, 402, W - 2 * M - 180, 56), TITLE,
    { align: "left", anchor: "center", max: 54, min: 22, maxLines: 1 });
  line(s, c.t("eink.minutes", { m: ago }), W - M, 444, QUOTE(40), 180, "right");
}

function steam(s: Surface, c: InkContext): void {
  page(s);
  if (c.friends.online === 0) return note(s, c.t("eink.steam.quiet"), QUOTE, 40);
  caps(s, c.t("eink.screen.steam"), M, 54, LABEL(14), 300);
  caps(s, clockText(c), W - M, 54, LABEL(14), 160, "right");
  rule(s, M, 66, W - 2 * M, 4);
  hero(s, String(c.friends.online), box(M, 76, 320, 210), TITLE, { align: "left", max: 230, min: 80 });
  line(s, c.t(countKey("eink.steam.online", c.friends.online)), M + 4, 330, QUOTE(46), 330);
  const rx = 376;
  const rw = W - M - rx;
  caps(s, c.t("eink.steam.games"), rx, 110, LABEL(13), rw);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 4).forEach((g, i) => {
    const y = 142 + i * 52;
    line(s, g.name.toUpperCase(), rx, y + 16, SUB(26), rw - 46);
    caps(s, String(g.count), W - M, y + 16, LABEL(16), 40, "right");
    gauge(s, box(rx, y + 24, rw, 8), g.count / most, { weight: 2 });
  });
  rule(s, M, 368, W - 2 * M, 4);
  caps(s, `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, W - M, 452, LABEL(18), 400, "right");
}

function forgotten(s: Surface, c: InkContext): void {
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  const months = monthsSince(c, lost.lastPlayed);
  const foot = lost.never ? c.t("eink.forgotten.never") : `${months} ${c.t(countKey("eink.forgotten.months", months))}`;
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  page(s);
  if (picture) {
    coverArt(s, picture, box(0, 0, W, H), [0.5, 0.35]);
    band(s, box(0, H - 200, W, 200), lost.name, c.t("eink.forgotten.label"), foot);
    return;
  }
  sheet(s, c.t("eink.forgotten.label"), lost.name, foot);
}

/** The sleeping poster: the tree bled to the edges, with its age in the band. */
function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 70, y: -40, w: 510, h: 450 });
  const last = c.lastGame?.name;
  band(s, box(0, H - 164, W, 164), `${bonsaiDay(c)} ${c.t(countKey("eink.bonsai.days", bonsaiDay(c)))}`, c.t("eink.sleep.title"),
    last ? c.t("eink.sleep.last", { game: last }) : c.t(`eink.bonsai.stage.${stage}`));
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const poster: InkStyle = {
  id: "poster",
  fonts: () => ["shoulders", "instrument", "inter"],
  // The paper is a poster here: it wants the art of the very game its headline is about.
  needsArt: ["newspaper"],
  pages: PAGES,
};
