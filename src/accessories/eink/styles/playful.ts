// Juguetón. Everything is round: cards with soft corners, numbers set in Fredoka and labels that
// sit on black stickers. The friendliest of the looks, and the only one that lets a page smile.

import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { Surface } from "../render/surface";
import {
  bonsaiDay, clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, monthsSince,
  noAchievements, paperHeadline, playedMinutes, sessionMs, shownGame, weatherGlyph, weatherGroup,
  type InkContext,
} from "../screens";
import {
  artRounded, at, BLACK, block, box, type Box, caps, gauge, H, hero, line, note, onArt, outline, star,
  page, pen, rounded, W, WHITE, whole,
} from "./kit";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 30;
const ROUND = at("fredoka", 600);
const SOFT = at("fredoka", 500);
const R = 30;

/** A card: a soft rounded box with a firm keyline, the shape everything on these pages lives in. */
function card(s: Surface, r: Box, weight = 3): Box {
  outline(s, r, weight, R);
  return { x: r.x + 22, y: r.y + 18, w: r.w - 44, h: r.h - 36 };
}

/** A sticker: a black pill with the words knocked out of it. */
function sticker(s: Surface, r: Box, value: string, size = 15): void {
  const a = onArt(s);
  pen(a, BLACK);
  rounded(a.ink, r, r.h / 2);
  a.ink.fill();
  pen(a, WHITE);
  caps(a, value, r.x + r.w / 2, r.y + r.h / 2 + size * 0.36, at("fredoka", 600)(size), r.w - 24, "center", 1);
}

/** A blob: a filled circle with a figure reversed out of it. */
function blob(s: Surface, cx: number, cy: number, radius: number, value: string, max = 120): void {
  const a = onArt(s);
  pen(a, BLACK);
  a.ink.beginPath();
  a.ink.arc(cx, cy, radius, 0, Math.PI * 2);
  a.ink.fill();
  pen(a, WHITE);
  hero(a, value, box(cx - radius * 0.82, cy - radius * 0.62, radius * 1.64, radius * 1.24), ROUND, { align: "center", max, min: 20 });
}

function title(s: Surface, c: InkContext, left: string, right?: string): void {
  caps(s, left, M + 6, 50, ROUND(16), W - 2 * M - 200, "left", 1);
  caps(s, right ?? dateLine(c, { day: "numeric", month: "long" }), W - M - 6, 50, SOFT(16), 220, "right", 1);
}

function newspaper(s: Surface, c: InkContext): void {
  const { top, hours: fortnightHours } = fortnight(c);
  page(s);
  title(s, c, c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"));
  const headline = paperHeadline(c);
  const head = card(s, box(M, 70, W - 2 * M, 200));
  block(s, headline, head, ROUND, { align: "left", anchor: "center", max: 52, min: 22, maxLines: 3 });
  const half = (W - 2 * M - 20) / 2;
  const left = card(s, box(M, 288, half, 162));
  caps(s, c.t("eink.paper.week"), left.x, left.y + 20, SOFT(14), left.w, "left", 1);
  hero(s, c.t("eink.hours", { h: fortnightHours }), box(left.x, left.y + 32, left.w, 78), ROUND, { align: "left", max: 78, min: 26 });
  const right = box(M + half + 20, 288, half, 162);
  card(s, right);
  caps(s, c.t("eink.paper.top"), right.x + 22, right.y + 38, SOFT(14), right.w - 44, "left", 1);
  const most = Math.max(1, ...top.map((g) => g.minutesTwoWeeks));
  top.slice(0, 2).forEach((g, i) => {
    const y = right.y + 62 + i * 44;
    line(s, g.name, right.x + 22, y + 18, SOFT(20), right.w - 44);
    gauge(s, box(right.x + 22, y + 26, right.w - 44, 10), g.minutesTwoWeeks / most, { style: "rounded", weight: 2 });
  });
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  const day = bonsaiDay(c);
  page(s);
  title(s, c, c.t("eink.bonsai.title"));
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 0, y: 62, w: 340, h: H - 62 });
  const r = box(354, 76, W - M - 354, 300);
  const inner = card(s, r);
  caps(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), inner.x, inner.y + 22, SOFT(14), inner.w, "left", 1);
  hero(s, String(day), box(inner.x, inner.y + 34, inner.w, 132), ROUND, { align: "center", max: 132, min: 50 });
  sticker(s, box(inner.x, inner.y + 184, inner.w, 44), c.t(`eink.bonsai.stage.${stage}`));
  caps(s, c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }), inner.x + inner.w / 2, inner.y + 258, SOFT(18), inner.w, "center", 1);
}

function clock(s: Surface, c: InkContext): void {
  page(s);
  title(s, c, c.city ?? c.t("eink.screen.clock"));
  const inner = card(s, box(M, 70, W - 2 * M, 252));
  hero(s, clockText(c), inner, ROUND, { align: "center", max: 220, min: 80 });
  sticker(s, box(M + 40, 348, W - 2 * M - 80, 56), dateLine(c, { weekday: "long", day: "numeric", month: "long" }), 22);
  if (c.weather) {
    const group = weatherGroup(c.weather.code);
    weatherGlyph(s, group, M + 54, 442, 24, c.weather.day);
    line(s, `${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${group}`)}`, M + 94, 452, SOFT(26), W - 2 * M - 120);
  }
}

function weather(s: Surface, c: InkContext): void {
  page(s);
  if (!c.weather || !c.city) return note(s, c.t("eink.weather.noCity"), ROUND, 36);
  const group = weatherGroup(c.weather.code);
  title(s, c, c.city, clockText(c));
  blob(s, 186, 234, 136, `${Math.round(c.weather.temp)}°`, 150);
  const inner = card(s, box(354, 98, W - M - 354, 272));
  weatherGlyph(s, group, inner.x + inner.w / 2, inner.y + 84, 66, c.weather.day);
  caps(s, c.t(`eink.weather.${group}`), inner.x + inner.w / 2, inner.y + 192, ROUND(24), inner.w, "center", 1);
  caps(s, c.t("eink.weather.range", { high: Math.round(c.weather.high), low: Math.round(c.weather.low) }),
    inner.x + inner.w / 2, inner.y + 232, SOFT(18), inner.w, "center", 1);
  sticker(s, box(M + 56, 396, 260, 48), dateLine(c, { weekday: "long" }), 18);
}

function calendar(s: Surface, c: InkContext): void {
  const grid = monthGrid(c);
  page(s);
  title(s, c, dateLine(c, { month: "long" }), String(c.now.getFullYear()));
  const cw = (W - 2 * M) / 7;
  const gy = 86;
  grid.weekdays.forEach((name, i) => caps(s, name, M + cw * i + cw / 2, gy, SOFT(13), cw, "center", 1));
  for (let d = 1; d <= grid.days; d++) {
    const cell = grid.offset + d - 1;
    const cx = M + (cell % 7) * cw + cw / 2;
    const cy = gy + 44 + Math.floor(cell / 7) * 56;
    if (d === grid.today) {
      blob(s, cx, cy - 8, 25, String(d), 30);
      continue;
    }
    hero(s, String(d), box(cx - cw / 2, cy - 24, cw, 32), SOFT, { align: "center", max: 28, min: 18 });
  }
}

function dashboard(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  title(s, c, c.t("eink.screen.dashboard"), c.city ?? undefined);
  const half = (W - 2 * M - 20) / 2;
  const left = card(s, box(M, 70, half, 170));
  hero(s, clockText(c), left, ROUND, { align: "center", max: 120, min: 44 });
  const right = card(s, box(M + half + 20, 70, half, 170));
  if (c.weather) {
    hero(s, `${Math.round(c.weather.temp)}°`, { ...right, h: right.h - 30 }, ROUND, { align: "center", max: 110, min: 40 });
    caps(s, c.t(`eink.weather.${weatherGroup(c.weather.code)}`), right.x + right.w / 2, right.y + right.h, SOFT(15), right.w, "center", 1);
  } else {
    // Without a city the second card is the date: the day alone reads as a stray number.
    hero(s, String(c.now.getDate()), { ...right, h: right.h - 30 }, ROUND, { align: "center", max: 110, min: 40 });
    caps(s, dateLine(c, { month: "long" }), right.x + right.w / 2, right.y + right.h, SOFT(15), right.w, "center", 1);
  }
  const wide = card(s, box(M, 258, W - 2 * M, 192));
  if (shown) {
    caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), wide.x, wide.y + 20, SOFT(14), wide.w - 200, "left", 1);
    block(s, shown.name, box(wide.x, wide.y + 34, wide.w - 210, 96), ROUND, { align: "left", anchor: "center", max: 40, min: 20, maxLines: 2 });
  }
  const session = sessionMs(c);
  blob(s, wide.x + wide.w - 72, wide.y + 78, 72,
    session === null ? c.t("eink.hours", { h: Math.round(playedMinutes(c) / 60) }) : duration(c, session), 52);
  caps(s, `${c.friends.online} ${c.t(countKey("eink.steam.online", c.friends.online))}`, wide.x, wide.y + 158, SOFT(16), wide.w - 200, "left", 1);
}

function game(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s);
  if (!shown) return note(s, c.t("eink.game.none"), ROUND, 36);
  title(s, c, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"));
  if (c.images.cover) artRounded(s, c.images.cover, box(M, 72, 190, 282), R, { focus: [0.5, 0.3], frame: 3 });
  const rx = c.images.cover ? M + 214 : M;
  const rw = W - M - rx;
  block(s, shown.name, box(rx, 78, rw, 104), ROUND, { align: "left", anchor: "top", max: 46, min: 20, maxLines: 2 });
  const session = sessionMs(c);
  caps(s, session === null ? c.t("eink.game.total") : c.t("eink.game.session"), rx, 222, SOFT(14), rw, "left", 1);
  hero(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session),
    box(rx, 232, rw, 94), ROUND, { align: "left", max: 94, min: 30 });
  const a = c.achievements;
  if (a && a.total > 0) {
    const bar = card(s, box(M, 368, W - 2 * M, 84), 3);
    caps(s, c.t("eink.game.achievements"), bar.x, bar.y + 20, SOFT(14), bar.w - 120, "left", 1);
    caps(s, `${a.done}/${a.total}`, bar.x + bar.w, bar.y + 20, ROUND(18), 120, "right", 1);
    gauge(s, box(bar.x, bar.y + 30, bar.w, 20), a.done / a.total, { style: "rounded", weight: 3 });
  } else {
    sticker(s, box(M, 384, W - 2 * M, 52), shown.name, 20);
  }
}

function achievements(s: Surface, c: InkContext): void {
  page(s);
  if (c.unlocked) {
    title(s, c, c.t("eink.ach.new"));
    const icon = c.images.icons?.[0];
    if (icon) artRounded(s, icon, box(M, 86, 176, 176), R, { frame: 3 });
    else {
      const a = onArt(s);
      pen(a, BLACK);
      a.ink.beginPath();
      a.ink.arc(M + 88, 174, 88, 0, Math.PI * 2);
      a.ink.fill();
      pen(a, WHITE);
      star(a, M + 88, 174, 52);
    }
    const rx = M + 206;
    const rw = W - M - rx;
    block(s, c.unlocked.name, box(rx, 92, rw, 160), ROUND, { align: "left", anchor: "center", max: 52, min: 22, maxLines: 3 });
    const bottom = card(s, box(M, 286, W - 2 * M, 164));
    block(s, c.unlocked.description, box(bottom.x, bottom.y + 10, bottom.w, 70), SOFT, { align: "left", anchor: "top", max: 24, min: 18, maxLines: 2 });
    if (c.unlocked.rarity > 0) sticker(s, box(bottom.x, bottom.y + 92, bottom.w, 44), c.t("eink.ach.rarity", { p: Math.round(c.unlocked.rarity * 10) / 10 }));
    return;
  }
  const a = c.achievements;
  if (!a || !a.next.length) return note(s, noAchievements(c), ROUND, 36);
  title(s, c, c.t("eink.ach.title"), shownGame(c)?.name);
  a.next.slice(0, 3).forEach((item, i) => {
    const r = box(M, 72 + i * 128, W - 2 * M, 118);
    const inner = card(s, r);
    if (item.rarity > 0) blob(s, r.x + r.w - 62, r.y + 59, 44, `${Math.round(item.rarity)}`, 40);
    const w = inner.w - (item.rarity > 0 ? 120 : 0);
    block(s, item.name, box(inner.x, inner.y, w, 48), ROUND, { align: "left", anchor: "top", max: 32, min: 20, maxLines: 1 });
    line(s, item.description, inner.x, inner.y + 68, SOFT(19), w);
  });
}

function photos(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s);
  artRounded(s, image, box(M, 36, W - 2 * M, 316), R, { focus: [0.5, 0.5], frame: 3 });
  sticker(s, box(M, 374, W - 2 * M - 160, 52), gameNameOf(c, c.screenshot.appid), 20);
  caps(s, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "long" }).format(c.screenshot.createdAt),
    W - M, 408, SOFT(17), 150, "right", 1);
}

function notebook(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  page(s);
  title(s, c, c.t("eink.notebook.title"), c.t("eink.minutes", { m: ago }));
  whole(s, image, box(M, 70, W - 2 * M, 304), 3);
  sticker(s, box(M, 396, W - 2 * M, 54), gameNameOf(c, c.screenshot.appid), 22);
}

function steam(s: Surface, c: InkContext): void {
  page(s);
  if (c.friends.online === 0) return note(s, c.t("eink.steam.quiet"), ROUND, 36);
  title(s, c, c.t("eink.screen.steam"), clockText(c));
  blob(s, 176, 222, 130, String(c.friends.online), 130);
  caps(s, c.t(countKey("eink.steam.online", c.friends.online)), 176, 398, ROUND(22), 300, "center", 1);
  const inner = card(s, box(340, 80, W - M - 340, 290));
  caps(s, c.t("eink.steam.games"), inner.x, inner.y + 18, SOFT(14), inner.w, "left", 1);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 4).forEach((g, i) => {
    const y = inner.y + 44 + i * 56;
    line(s, g.name, inner.x, y + 18, SOFT(21), inner.w - 44);
    caps(s, String(g.count), inner.x + inner.w, y + 18, ROUND(17), 40, "right", 1);
    gauge(s, box(inner.x, y + 26, inner.w, 12), g.count / most, { style: "rounded", weight: 2 });
  });
  sticker(s, box(340, 394, W - M - 340, 48), `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, 19);
}

function forgotten(s: Surface, c: InkContext): void {
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  page(s);
  title(s, c, c.t("eink.forgotten.label"));
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  if (picture) artRounded(s, picture, box(M, 70, W - 2 * M, 212), R, { focus: [0.5, 0.35], frame: 3 });
  const months = monthsSince(c, lost.lastPlayed);
  const wide = lost.never ? W - 2 * M : W - 2 * M - 150;
  block(s, lost.name, box(M, 304, wide, 76), ROUND, { align: "left", anchor: "center", max: 46, min: 20, maxLines: 2 });
  if (!lost.never) blob(s, W - M - 66, 342, 66, String(months), 62);
  sticker(s, box(M, 398, wide, 50), lost.never ? c.t("eink.forgotten.never") : c.t(countKey("eink.forgotten.months", months)), 19);
}

function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s);
  title(s, c, c.t("eink.sleep.title"), c.t(`eink.bonsai.stage.${stage}`));
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 0, y: 62, w: 340, h: H - 130 });
  const inner = card(s, box(354, 86, W - M - 354, 230));
  caps(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), inner.x, inner.y + 22, SOFT(14), inner.w, "left", 1);
  hero(s, String(bonsaiDay(c)), box(inner.x, inner.y + 34, inner.w, 130), ROUND, { align: "center", max: 130, min: 48 });
  const last = c.lastGame?.name;
  if (last) sticker(s, box(M, 376, W - 2 * M, 54), c.t("eink.sleep.last", { game: last }), 20);
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const playful: InkStyle = {
  id: "playful",
  fonts: () => ["fredoka"],
  pages: PAGES,
};
