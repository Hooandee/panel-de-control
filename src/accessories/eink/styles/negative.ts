// Negativo. The page is black and the words are white, set in a grotesque heavy enough to hold at
// one bit: all the weight of the panel goes into the type. Pictures are cut into blocks with a
// white keyline, and a strip here and there flips back to black on white to mark the beat.

import { bonsaiStage, drawBonsai } from "../render/bonsai";
import type { Surface } from "../render/surface";
import {
  bonsaiDay, clockText, dateLine, duration, fortnight, gameNameOf, hours, monthGrid, monthsSince,
  noAchievements, paperHeadline, playedMinutes, sessionMs, shownGame, weatherGlyph, weatherGroup,
  type InkContext,
} from "../screens";
import {
  art, at, BLACK, block, box, caps, fill, gauge, H, hero, line, note, page, pen, plate, reversed,
  rule, W, WHITE, whole,
} from "./kit";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 30;
const HEAVY = at("archivo", 400);
const LABEL = at("inter", 700);
const BODY = at("inter", 500);

/** The head of a page: a tracked label on the left, another on the right, and a thick white rule. */
function head(s: Surface, left: string, right: string): void {
  caps(s, left, M, 48, LABEL(13), (W - 2 * M) * 0.56);
  if (right) caps(s, right, W - M, 48, LABEL(13), (W - 2 * M) * 0.4, "right");
  rule(s, M, 62, W - 2 * M, 4);
}

function newspaper(s: Surface, c: InkContext): void {
  const { hours: fortnightHours } = fortnight(c);
  page(s, BLACK);
  head(s, c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain"),
    c.edition === "morning" ? c.t("eink.paper.morning") : c.edition === "evening" ? c.t("eink.paper.evening") : c.t("eink.paper.special"));
  const headline = paperHeadline(c);
  block(s, headline, box(M, 84, W - 2 * M, 212), HEAVY, { align: "left", anchor: "top", max: 62, min: 22, maxLines: 4 });
  const news = c.news[0];
  if (news) {
    caps(s, news.game, M, 330, LABEL(12), W - 2 * M);
    block(s, news.title, box(M, 342, W - 2 * M, 54), BODY, { align: "left", anchor: "top", max: 21, min: 18, maxLines: 2 });
  }
  reversed(s, box(0, H - 76, W, 76), () => {
    caps(s, c.t("eink.paper.week"), M, H - 44, LABEL(12), 196);
    hero(s, c.t("eink.hours", { h: fortnightHours }), box(M + 206, H - 64, 120, 50), HEAVY, { align: "left", max: 42, min: 20 });
    if (c.friends.playing > 0) caps(s, c.t(countKey("eink.paper.friends", c.friends.playing), { n: c.friends.playing }), W - M, H - 36, LABEL(12), 268, "right");
  });
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s, BLACK);
  // The tree is drawn in ink on paper, so it gets a white block of its own to grow in.
  const pot = box(0, 0, 352, H);
  pen(s, WHITE);
  fill(s, pot);
  pen(s, BLACK);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: -16, y: 8, w: 376, h: H - 16 });
  pen(s, WHITE);
  const rx = 390;
  const rw = W - M - rx;
  caps(s, c.t("eink.bonsai.title"), rx, 92, LABEL(13), rw);
  const day = bonsaiDay(c);
  hero(s, String(day), box(rx, 108, rw, 150), HEAVY, { align: "left", max: 150, min: 56 });
  caps(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), rx, 292, LABEL(14), rw);
  rule(s, rx, 312, rw, 4);
  caps(s, c.t(`eink.bonsai.stage.${stage}`), rx, 350, LABEL(16), rw);
  caps(s, c.t("eink.hours", { h: Math.floor(c.bonsai.hours) }), rx, 382, LABEL(14), rw);
}

function clock(s: Surface, c: InkContext): void {
  page(s, BLACK);
  head(s, c.city ?? c.t("eink.screen.clock"), c.weather ? `${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${weatherGroup(c.weather.code)}`)}` : "");
  hero(s, clockText(c), box(M, 92, W - 2 * M, 212), HEAVY, { align: "center", max: 230, min: 80 });
  reversed(s, box(0, H - 112, W, 112), () => {
    block(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), box(M, H - 96, W - 2 * M, 60), HEAVY,
      { align: "center", anchor: "center", max: 46, min: 20, maxLines: 1 });
    if (c.idle) caps(s, c.t("eink.clock.slow"), W / 2, H - 20, LABEL(12), W - 2 * M, "center");
  });
}

function weather(s: Surface, c: InkContext): void {
  page(s, BLACK);
  if (!c.weather || !c.city) return note(s, c.t("eink.weather.noCity"), HEAVY, 36);
  const group = weatherGroup(c.weather.code);
  head(s, c.city, clockText(c));
  weatherGlyph(s, group, 150, 240, 96, c.weather.day, BLACK);
  hero(s, `${Math.round(c.weather.temp)}°`, box(282, 110, W - M - 282, 190), HEAVY, { align: "right", max: 190, min: 60 });
  caps(s, c.t(`eink.weather.${group}`), W - M, 346, LABEL(22), W - M - 282, "right");
  reversed(s, box(0, H - 86, W, 86), () => {
    caps(s, c.t("eink.weather.range", { high: Math.round(c.weather!.high), low: Math.round(c.weather!.low) }), M, H - 36, LABEL(22), W - 2 * M);
  });
}

function calendar(s: Surface, c: InkContext): void {
  const grid = monthGrid(c);
  page(s, BLACK);
  head(s, dateLine(c, { month: "long" }), String(c.now.getFullYear()));
  const cw = (W - 2 * M) / 7;
  const ch = 54;
  const gy = 112;
  grid.weekdays.forEach((name, i) => caps(s, name, M + cw * i + cw / 2, gy, LABEL(12), cw, "center"));
  for (let d = 1; d <= grid.days; d++) {
    const cell = grid.offset + d - 1;
    const cx = M + (cell % 7) * cw + cw / 2;
    const cy = gy + 20 + Math.floor(cell / 7) * ch;
    const today = d === grid.today;
    if (today) {
      pen(s, WHITE);
      fill(s, box(cx - cw / 2 + 3, cy, cw - 6, ch - 8));
      pen(s, BLACK);
    }
    hero(s, String(d), box(cx - cw / 2, cy + 4, cw, ch - 18), at("inter", today ? 700 : 500), { align: "center", max: 30, min: 18 });
    if (today) pen(s, WHITE);
  }
}

function dashboard(s: Surface, c: InkContext): void {
  const game = shownGame(c);
  page(s, BLACK);
  hero(s, clockText(c), box(M, 44, 300, 136), HEAVY, { align: "left", max: 136, min: 48 });
  caps(s, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), M, 212, LABEL(14), 320);
  if (c.weather) {
    hero(s, `${Math.round(c.weather.temp)}°`, box(360, 44, W - M - 360, 120), HEAVY, { align: "right", max: 120, min: 40 });
    caps(s, `${c.t(`eink.weather.${weatherGroup(c.weather.code)}`)}  ${c.city ?? ""}`, W - M, 212, LABEL(14), W - M - 360, "right");
  }
  rule(s, M, 236, W - 2 * M, 4);
  if (game) {
    caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), M, 278, LABEL(13), 340);
    block(s, game.name, box(M, 292, 340, 88), HEAVY, { align: "left", anchor: "top", max: 36, min: 18, maxLines: 2 });
    const session = sessionMs(c);
    caps(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session), M, 410, LABEL(20), 340);
  }
  reversed(s, box(392, 262, W - M - 392, 158), () => {
    caps(s, c.t("eink.screen.steam"), 414, 296, LABEL(13), W - M - 414);
    hero(s, String(c.friends.online), box(414, 306, W - M - 414 - 10, 70), HEAVY, { align: "left", max: 70, min: 26 });
    caps(s, `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, 414, 404, LABEL(13), W - M - 414);
  });
}

function game(s: Surface, c: InkContext): void {
  const shown = shownGame(c);
  page(s, BLACK);
  if (!shown) return note(s, c.t("eink.game.none"), HEAVY, 36);
  if (c.images.cover) art(s, c.images.cover, box(M, M, 196, 294), { focus: [0.5, 0.3], frame: 3 });
  const rx = c.images.cover ? M + 220 : M;
  const rw = W - M - rx;
  caps(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), rx, 54, LABEL(13), rw);
  block(s, shown.name, box(rx, 66, rw, 126), HEAVY, { align: "left", anchor: "top", max: 46, min: 20, maxLines: 3 });
  const session = sessionMs(c);
  caps(s, session === null ? c.t("eink.game.total") : c.t("eink.game.session"), rx, 232, LABEL(13), rw);
  hero(s, session === null ? c.t("eink.hours", { h: hours(c, playedMinutes(c)) }) : duration(c, session),
    box(rx, 244, rw, 84), HEAVY, { align: "left", max: 84, min: 28 });
  const a = c.achievements;
  reversed(s, box(0, H - 110, W, 110), () => {
    if (a && a.total > 0) {
      caps(s, c.t("eink.game.achievements"), M, H - 74, LABEL(13), 300);
      caps(s, `${a.done}/${a.total}`, W - M, H - 74, LABEL(17), 180, "right");
      gauge(s, box(M, H - 58, W - 2 * M, 26), a.done / a.total, { weight: 3, style: "blocks", segments: 16 });
    } else {
      caps(s, c.t("eink.game.total"), M, H - 66, LABEL(13), W - 2 * M);
      hero(s, c.t("eink.hours", { h: hours(c, playedMinutes(c)) }), box(M, H - 56, W - 2 * M, 40), HEAVY, { align: "left", max: 38, min: 20 });
    }
  });
}

function achievements(s: Surface, c: InkContext): void {
  page(s, BLACK);
  if (c.unlocked) {
    head(s, c.t("eink.ach.new"), shownGame(c)?.name ?? "");
    const icon = c.images.icons?.[0];
    if (icon) whole(s, icon, box(M, 108, 170, 170), 3);
    const rx = M + 196;
    const rw = W - M - rx;
    block(s, c.unlocked.name, box(rx, 110, rw, 166), HEAVY, { align: "left", anchor: "center", max: 54, min: 22, maxLines: 3 });
    reversed(s, box(0, H - 112, W, 112), () => {
      block(s, c.unlocked!.description, box(M, H - 96, W - 2 * M, 54), BODY, { align: "left", anchor: "top", max: 22, min: 18, maxLines: 2 });
      if (c.unlocked!.rarity > 0) caps(s, c.t("eink.ach.rarity", { p: Math.round(c.unlocked!.rarity * 10) / 10 }), M, H - 22, LABEL(13), W - 2 * M);
    });
    return;
  }
  const a = c.achievements;
  if (!a || !a.next.length) return note(s, noAchievements(c), HEAVY, 36);
  head(s, c.t("eink.ach.title"), shownGame(c)?.name ?? "");
  a.next.slice(0, 3).forEach((item, i) => {
    const y = 92 + i * 124;
    block(s, item.name, box(M, y, W - 2 * M - 120, 56), HEAVY, { align: "left", anchor: "top", max: 34, min: 20, maxLines: 1 });
    line(s, item.description, M, y + 86, BODY(19), W - 2 * M - 120);
    if (item.rarity > 0) {
      hero(s, `${Math.round(item.rarity)}%`, box(W - M - 110, y, 110, 54), HEAVY, { align: "right", max: 48, min: 20 });
      gauge(s, box(W - M - 110, y + 68, 110, 16), item.rarity / 100, { weight: 2, style: "blocks", segments: 8 });
    }
    if (i < 2) rule(s, M, y + 102, W - 2 * M, 2);
  });
}

function photos(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s, BLACK);
  art(s, image, box(0, 0, W, H - 92), { focus: [0.5, 0.5] });
  caps(s, c.t("eink.photo.taken", { game: gameNameOf(c, c.screenshot.appid) }), M, H - 54, LABEL(20), W - 2 * M - 150);
  caps(s, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "short" }).format(c.screenshot.createdAt),
    W - M, H - 54, LABEL(16), 150, "right");
}

function notebook(s: Surface, c: InkContext): void {
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  page(s, BLACK);
  caps(s, c.t("eink.notebook.title"), M, 48, LABEL(13), W - 2 * M - 180);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  caps(s, c.t("eink.notebook.ago", { m: ago }), W - M, 48, LABEL(13), 220, "right");
  whole(s, image, box(M, 68, W - 2 * M, 300), 3);
  block(s, gameNameOf(c, c.screenshot.appid), box(M, 388, W - 2 * M, 64), HEAVY, { align: "left", anchor: "center", max: 44, min: 20, maxLines: 1 });
}

function steam(s: Surface, c: InkContext): void {
  page(s, BLACK);
  if (c.friends.online === 0) return note(s, c.t("eink.steam.quiet"), HEAVY, 36);
  head(s, c.t("eink.screen.steam"), clockText(c));
  hero(s, String(c.friends.online), box(M, 84, 300, 196), HEAVY, { align: "left", max: 196, min: 70 });
  caps(s, c.t(countKey("eink.steam.online", c.friends.online)), M, 316, LABEL(22), 300);
  const rx = 352;
  const rw = W - M - rx;
  caps(s, c.t("eink.steam.games"), rx, 104, LABEL(13), rw);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 4).forEach((g, i) => {
    const y = 134 + i * 56;
    line(s, g.name, rx, y + 18, LABEL(19), rw - 54);
    caps(s, String(g.count), W - M, y + 18, LABEL(19), 48, "right");
    gauge(s, box(rx, y + 26, rw, 10), g.count / most, { weight: 2, style: "blocks", segments: 14 });
  });
  reversed(s, box(0, H - 76, W, 76), () => {
    caps(s, `${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, M, H - 32, LABEL(22), W - 2 * M);
  });
}

function forgotten(s: Surface, c: InkContext): void {
  const lost = c.forgotten;
  if (!lost) return bonsai(s, c);
  page(s, BLACK);
  const picture = c.images.hero ?? c.images.forgotten ?? c.images.cover;
  if (picture) {
    art(s, picture, box(0, 0, W, 268), { focus: [0.5, 0.35] });
    // A white bar across the picture carries the label, as a sticker would.
    plate(s, box(0, 212, 430, 56));
    pen(s, BLACK);
    caps(s, c.t("eink.forgotten.label"), M, 248, LABEL(14), 430 - M - 12);
    pen(s, WHITE);
  } else {
    caps(s, c.t("eink.forgotten.label"), M, 100, LABEL(14), W - 2 * M);
  }
  block(s, lost.name, box(M, 296, W - 2 * M, 100), HEAVY, { align: "left", anchor: "top", max: 54, min: 20, maxLines: 2 });
  const months = monthsSince(c, lost.lastPlayed);
  const foot = lost.never ? c.t("eink.forgotten.never") : c.t(countKey("eink.forgotten.sinceShort", months), { n: months });
  block(s, foot, box(M, 404, W - 2 * M, 54), BODY, { align: "left", anchor: "top", max: 22, min: 18, maxLines: 2 });
}

/** What the panel keeps while the machine sleeps: the tree, not an hour that will be wrong by then. */
function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  page(s, BLACK);
  const pot = box(0, 0, 332, H);
  pen(s, WHITE);
  fill(s, pot);
  pen(s, BLACK);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: -20, y: 16, w: 372, h: H - 32 });
  pen(s, WHITE);
  const rx = 372;
  const rw = W - M - rx;
  caps(s, c.t("eink.sleep.title"), rx, 104, LABEL(14), rw);
  hero(s, String(bonsaiDay(c)), box(rx, 120, rw, 136), HEAVY, { align: "left", max: 136, min: 50 });
  caps(s, c.t(countKey("eink.bonsai.days", bonsaiDay(c))), rx, 288, LABEL(14), rw);
  rule(s, rx, 308, rw, 4);
  caps(s, c.t(`eink.bonsai.stage.${stage}`), rx, 346, LABEL(16), rw);
  const last = c.lastGame?.name;
  if (last) block(s, c.t("eink.sleep.last", { game: last }), box(rx, 372, rw, 70), BODY, { align: "left", anchor: "top", max: 20, min: 18, maxLines: 3 });
}

const PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements, photos, notebook, steam, forgotten, sleep,
};

export const negative: InkStyle = {
  id: "negative",
  fonts: () => ["archivo", "inter"],
  pages: PAGES,
};
