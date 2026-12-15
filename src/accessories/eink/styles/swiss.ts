// Suizo. A twelve column grid, everything hung from the left, numbers set enormous in Space Grotesk
// and sections marked with thick rules and a two digit index. No ornament: the grid is the design.

import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { Surface } from "../render/surface";
import {
  bonsaiDay, clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, monthsSince,
  noAchievements, paperHeadline, playedMinutes, sessionMs, shownGame, weatherGlyph, weatherGroup,
  type InkContext,
} from "../screens";
import {
  art, at, bigClock, block, box, caps, fill, gauge, H, hero, line, note, page, rule, W, whole,
} from "./kit";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 32;
// Twelve columns with a 16 px gutter across the usable width.
const COLS = 12;
const GUTTER = 16;
const COL = (W - 2 * M - GUTTER * (COLS - 1)) / COLS;
const col = (start: number) => M + start * (COL + GUTTER);
const span = (n: number) => n * COL + (n - 1) * GUTTER;

const DISPLAY = at("grotesk", 700);
const TEXT = at("grotesk", 500);
const LABEL = at("inter", 700);
const BODY = at("inter", 500);

/** The head of every page: an index, the page's name, the date, and a 6 px rule under them. */
function head(s: Surface, c: InkContext, index: string, name: string): void {
  caps(s, index, M, 50, LABEL(13), 60);
  caps(s, name, M + 64, 50, LABEL(13), span(6));
  caps(s, dateLine(c, { day: "numeric", month: "short", year: "numeric" }), W - M, 50, LABEL(13), span(5), "right");
  rule(s, M, 62, W - 2 * M, 6);
}

/** A figure hung from the left of the grid with its name in capitals above it. */
function datum(s: Surface, label: string, value: string, x: number, y: number, width: number, height: number, max = 160): number {
  caps(s, label, x, y, LABEL(13), width);
  return hero(s, value, box(x, y + 10, width, height), DISPLAY, { align: "left", max, min: 22, anchor: "top" }).bottom;
}

function newspaper(s: Surface, c: InkContext): void {
  const { top, hours: fortnightHours } = fortnight(c);
  page(s);
  head(s, c, "01", c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"));
  const headline = paperHeadline(c);
  block(s, headline, box(col(0), 92, span(8), 168), DISPLAY, { align: "left", anchor: "top", max: 52, min: 22, maxLines: 3 });
  rule(s, M, 282, span(8), 2);
  const news = c.news.slice(0, 2);
  news.forEach((item, i) => {
    const y = 316 + i * 84;
    caps(s, item.game, col(0), y, LABEL(12), span(8));
    block(s, item.title, box(col(0), y + 10, span(8), 50), BODY, { align: "left", anchor: "top", max: 20, min: 18, maxLines: 2 });
  });
  if (!news.length) block(s, c.t("eink.paper.noNews"), box(col(0), 316, span(8), 80), BODY, { align: "left", anchor: "top", max: 20, min: 18, maxLines: 3 });
  const rx = col(8);
  datum(s, c.t("eink.paper.week"), c.t("eink.hours", { h: fortnightHours }), rx, 92, span(4), 92, 92);
  rule(s, rx, 236, span(4), 2);
  caps(s, c.t("eink.paper.top"), rx, 272, LABEL(12), span(4));
  const most = Math.max(1, ...top.map((g) => g.minutesTwoWeeks));
  top.slice(0, 3).forEach((gameEntry, i) => {
    const y = 300 + i * 54;
    line(s, gameEntry.name, rx, y, TEXT(18), span(4));
    gauge(s, box(rx, y + 10, span(4), 12), gameEntry.minutesTwoWeeks / most, { weight: 2 });
  });
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s);
  head(s, c, "02", c.t("eink.bonsai.title"));
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: col(0) - 20, y: 86, w: span(6) + 40, h: H - 110 });
  const rx = col(7);
  const day = bonsaiDay(c);
  datum(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), String(day), rx, 106, span(5), 130, 130);
  rule(s, rx, 268, span(5), 6);
  caps(s, c.t(`eink.bonsai.stage.${stage}`), rx, 312, LABEL(20), span(5));
  datum(s, c.t("eink.game.total"), c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }), rx, 350, span(5), 70, 70);
}

function clock(s: Surface, c: InkContext): void {
  page(s);
  head(s, c, "03", c.city ?? c.t("eink.screen.clock"));
  // The hour owns the grid: hung from the left margin, as tall as the sheet allows.
  bigClock(s, clockText(c), box(M, 76, W - 2 * M, 300), { digits: DISPLAY, rest: DISPLAY }, { align: "left", gap: 20 });
  rule(s, M, 392, W - 2 * M, 6);
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), M, 434, LABEL(24), span(7));
  if (c.weather) {
    caps(s, `${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${weatherGroup(c.weather.code)}`)}`,
      W - M, 434, LABEL(18), span(5), "right");
  }
}

function weather(s: Surface, c: InkContext): void {
  page(s);
  if (!c.weather || !c.city) return note(s, c.t("eink.weather.noCity"), TEXT, 34);
  const group = weatherGroup(c.weather.code);
  head(s, c, "04", c.city);
  hero(s, `${Math.round(c.weather.temp)}°`, box(M, 92, span(7), 212), DISPLAY, { align: "left", max: 230, min: 70, anchor: "top" });
  weatherGlyph(s, group, col(8) + 90, 190, 80, c.weather.day);
  rule(s, M, 336, W - 2 * M, 6);
  caps(s, c.t(`eink.weather.${group}`), M, 390, LABEL(28), span(6));
  caps(s, c.t("eink.weather.range", { high: Math.round(c.weather.high), low: Math.round(c.weather.low) }), W - M, 390, LABEL(22), span(5), "right");
  caps(s, clockText(c), W - M, 430, LABEL(14), span(3), "right");
}

function calendar(s: Surface, c: InkContext): void {
  const grid = monthGrid(c);
  page(s);
  head(s, c, "05", `${dateLine(c, { month: "long" })} ${c.now.getFullYear()}`);
  const cw = (W - 2 * M) / 7;
  const gy = 104;
  grid.weekdays.forEach((name, i) => caps(s, name, M + cw * i, gy, LABEL(12), cw - 8));
  rule(s, M, gy + 12, W - 2 * M, 3);
  for (let d = 1; d <= grid.days; d++) {
    const cell = grid.offset + d - 1;
    const x = M + (cell % 7) * cw;
    const y = gy + 28 + Math.floor(cell / 7) * 58;
    if (d === grid.today) {
      fill(s, box(x - 6, y - 2, cw - 6, 50));
      s.ink.fillStyle = "#fff";
    }
    hero(s, String(d), box(x, y, cw - 18, 40), DISPLAY, { align: "left", max: 36, min: 20, anchor: "top" });
    if (d === grid.today) s.ink.fillStyle = "#000";
  }
}

function dashboard(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  head(s, c, "06", c.t("eink.screen.dashboard"));
  datum(s, c.city ?? c.t("eink.screen.clock"), clockText(c), M, 100, span(7), 120, 120);
  if (c.weather) datum(s, c.t(`eink.weather.${weatherGroup(c.weather.code)}`), `${Math.round(c.weather.temp)}°`, col(8), 100, span(4), 120, 120);
  rule(s, M, 268, W - 2 * M, 6);
  if (shown) {
    caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), M, 308, LABEL(13), span(7));
    block(s, shown.name, box(M, 320, span(7), 70), TEXT, { align: "left", anchor: "top", max: 32, min: 18, maxLines: 2 });
    const session = sessionMs(c);
    caps(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session), M, 432, LABEL(24), span(7));
  }
  datum(s, c.t("eink.screen.steam"), String(c.friends.online), col(8), 308, span(4), 86, 86);
  caps(s, `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, col(8), 432, LABEL(14), span(4));
}

function game(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  if (!shown) return note(s, c.t("eink.game.none"), TEXT, 34);
  head(s, c, "07", c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"));
  if (c.images.cover) art(s, c.images.cover, box(M, 92, span(3), 286), { focus: [0.5, 0.3], frame: 2 });
  const rx = c.images.cover ? col(3) : M;
  const rw = c.images.cover ? span(9) : span(12);
  block(s, shown.name, box(rx, 92, rw, 106), DISPLAY, { align: "left", anchor: "top", max: 44, min: 20, maxLines: 2 });
  rule(s, rx, 214, rw, 3);
  const session = sessionMs(c);
  datum(s, session === null ? c.t("eink.game.total") : c.t("eink.game.session"),
    session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session), rx, 240, rw, 88, 88);
  const a = c.achievements;
  if (a && a.total > 0) {
    caps(s, c.t("eink.game.achievements"), rx, 384, LABEL(13), rw - 120);
    caps(s, `${a.done}/${a.total}`, W - M, 384, LABEL(16), 120, "right");
    gauge(s, box(rx, 398, rw, 20), a.done / a.total, { weight: 3 });
  }
  if (session !== null) caps(s, c.t("eink.hours", { h: hours(c, playedMinutes(c)) }), rx, 448, LABEL(14), rw);
}

function achievements(s: Surface, c: InkContext): void {
  page(s);
  if (c.unlocked) {
    head(s, c, "08", c.t("eink.ach.new"));
    const icon = c.images.icons?.[0];
    if (icon) whole(s, icon, box(M, 100, 180, 180), 2);
    const rx = col(3);
    block(s, c.unlocked.name, box(rx, 100, span(9), 110), DISPLAY, { align: "left", anchor: "top", max: 48, min: 22, maxLines: 2 });
    block(s, c.unlocked.description, box(rx, 222, span(9), 58), BODY, { align: "left", anchor: "top", max: 20, min: 18, maxLines: 2 });
    rule(s, M, 320, W - 2 * M, 6);
    if (c.unlocked.rarity > 0) datum(s, c.t("eink.ach.title"), `${Math.round(c.unlocked.rarity * 10) / 10}%`, M, 356, span(6), 80, 80);
    return;
  }
  const a = c.achievements;
  if (!a || !a.next.length) return note(s, noAchievements(c), TEXT, 34);
  head(s, c, "08", c.t("eink.ach.title"));
  a.next.slice(0, 3).forEach((item, i) => {
    const y = 96 + i * 120;
    caps(s, String(i + 1).padStart(2, "0"), M, y + 10, LABEL(13), span(2));
    // Steam has no global stats for some games: an empty share shows nothing at all.
    if (item.rarity > 0) hero(s, `${Math.round(item.rarity)}%`, box(M, y + 18, span(2), 60), DISPLAY, { align: "left", max: 58, min: 22, anchor: "top" });
    block(s, item.name, box(col(2), y, span(10), 54), TEXT, { align: "left", anchor: "top", max: 32, min: 20, maxLines: 1 });
    line(s, item.description, col(2), y + 84, BODY(19), span(10));
    rule(s, M, y + 100, W - 2 * M, i === 0 ? 3 : 2);
  });
}

function photos(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  art(s, image, box(M, 92, W - 2 * M, 296), { focus: [0.5, 0.5], frame: 2 });
  head(s, c, "09", c.t("eink.screen.photos"));
  caps(s, gameNameOf(c, c.screenshot.appid), M, 428, LABEL(24), span(8));
  caps(s, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "long" }).format(c.screenshot.createdAt),
    W - M, 428, LABEL(16), span(4), "right");
}

function notebook(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  head(s, c, "10", c.t("eink.notebook.title"));
  whole(s, image, box(M, 88, span(9), 300), 2);
  const rx = col(9);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  datum(s, c.t("eink.notebook.title"), c.t("eink.minutes", { m: ago }), rx, 100, span(3), 76, 76);
  rule(s, rx, 206, span(3), 3);
  block(s, gameNameOf(c, c.screenshot.appid), box(rx, 230, span(3), 150), TEXT, { align: "left", anchor: "top", max: 28, min: 18, maxLines: 4 });
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), M, 424, LABEL(16), span(9));
}

function steam(s: Surface, c: InkContext): void {
  page(s);
  if (c.friends.online === 0) return note(s, c.t("eink.steam.quiet"), TEXT, 34);
  head(s, c, "11", c.t("eink.screen.steam"));
  datum(s, c.t(countKey("eink.steam.online", c.friends.online)), String(c.friends.online), M, 100, span(5), 180, 180);
  rule(s, M, 318, span(5), 6);
  datum(s, c.t(countKey("eink.steam.playing", c.friends.playing)), String(c.friends.playing), M, 350, span(5), 90, 90);
  const rx = col(6);
  const rw = span(6);
  caps(s, c.t("eink.steam.games"), rx, 104, LABEL(13), rw);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 5).forEach((g, i) => {
    const y = 136 + i * 62;
    line(s, g.name, rx, y + 18, TEXT(20), rw - 56);
    caps(s, String(g.count), W - M, y + 18, LABEL(18), 50, "right");
    gauge(s, box(rx, y + 28, rw, 12), g.count / most, { weight: 2 });
  });
}

function forgotten(s: Surface, c: InkContext): void {
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  page(s);
  head(s, c, "12", c.t("eink.forgotten.label"));
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  if (picture) art(s, picture, box(M, 92, span(7), 230), { focus: [0.5, 0.35], frame: 2 });
  const rx = picture ? col(7) : M;
  const rw = picture ? span(5) : span(12);
  const months = monthsSince(c, lost.lastPlayed);
  if (!lost.never) {
    datum(s, c.t(countKey("eink.forgotten.months", months)), String(months), rx, 100, rw, 110, 110);
  }
  block(s, lost.name, box(M, 342, W - 2 * M, 72), DISPLAY, { align: "left", anchor: "top", max: 44, min: 20, maxLines: 1 });
  rule(s, M, 420, W - 2 * M, 6);
  caps(s, c.t("eink.hours", { h: hours(c, lost.minutes) }), M, 456, LABEL(16), W - 2 * M);
}

/** The sleeping sheet: the tree on the grid, with the days it has been growing beside it. */
function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s);
  caps(s, c.t("eink.sleep.title"), M, 50, LABEL(13), span(6));
  caps(s, c.t("eink.bonsai.title"), W - M, 50, LABEL(13), span(5), "right");
  rule(s, M, 62, W - 2 * M, 6);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: col(0) - 20, y: 86, w: span(6) + 40, h: H - 150 });
  const rx = col(7);
  datum(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), String(bonsaiDay(c)), rx, 110, span(5), 130, 130);
  rule(s, rx, 272, span(5), 6);
  caps(s, c.t(`eink.bonsai.stage.${stage}`), rx, 314, LABEL(20), span(5));
  rule(s, M, 388, W - 2 * M, 2);
  const last = c.lastGame?.name;
  if (last) line(s, c.t("eink.sleep.last", { game: last }), M, 434, TEXT(22), W - 2 * M);
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const swiss: InkStyle = {
  id: "swiss",
  fonts: () => ["grotesk", "inter"],
  pages: PAGES,
};
