// Periódico: the look the faceplate was born with. A paper page — Literata for the running text,
// Bodoni for the mastheads and the big numerals, Inter for the small capitals — ruled into columns.

import { EINK_HEIGHT as H, EINK_WIDTH as W } from "../frame";
import { bonsaiStage, drawBonsai } from "../render/bonsai";
import { contain, cover, ellipsize, fitSize, rule, text, wrap, type Surface } from "../render/surface";
import {
  bar, bonsaiDay, clockText, dateLine, display, duration, fortnight, gameNameOf, hours, label, monthsSince,
  noAchievements, sans, serif, weatherGlyph, weatherGroup, type InkContext
} from "../screens";
import { countKey } from "../strings";
import type { InkStyle, PageId, Painter } from "./types";

const M = 22;

/** Small caps strip at the top: date on the left, the page's name on the right. */
function folio(s: Surface, c: InkContext, right: string): void {
  const ctx = s.ink;
  rule(ctx, M, 12, W - M);
  text(ctx, dateLine(c, { weekday: "long", day: "numeric", month: "long" }).toUpperCase(), M, 28, sans(11));
  ctx.font = sans(11);
  text(ctx, ellipsize(ctx, right.toUpperCase(), W / 2 - M), W - M, 28, sans(11), "right");
  rule(ctx, M, 36, W - M);
}

function lines(s: Surface, rows: string[], x: number, y: number, font: string, leading: number, align: CanvasTextAlign = "left"): number {
  rows.forEach((row, i) => text(s.ink, row, x, y + i * leading, font, align));
  return y + rows.length * leading;
}

function newspaper(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const edition = c.edition === "morning" ? c.t("eink.paper.morning") : c.edition === "evening" ? c.t("eink.paper.evening") : c.t("eink.paper.special");
  folio(s, c, edition);
  const masthead = c.persona ? c.t("eink.paper.masthead", { name: c.persona }) : c.t("eink.paper.mastheadPlain");
  const size = fitSize(ctx, masthead, display, W - 2 * M, 76, 36);
  text(ctx, masthead, W / 2, 50 + size * 0.82, display(size), "center");
  const top = 58 + size * 0.95;
  rule(ctx, M, top, W - M, 3);
  rule(ctx, M, top + 5, W - M);
  text(ctx, c.t("eink.paper.tagline"), W / 2, top + 23, serif(14, 400, true), "center");
  rule(ctx, M, top + 31, W - M);

  const colY = top + 44;
  const leftW = 372 - M;
  const lead = [...c.recent].sort((a, b) => b.minutesTwoWeeks - a.minutesTwoWeeks)[0];
  const headline = lead && lead.minutesTwoWeeks >= 60
    ? c.t(countKey("eink.paper.lead.played", Math.round(lead.minutesTwoWeeks / 60)), { game: lead.name, h: Math.round(lead.minutesTwoWeeks / 60) })
    : c.t("eink.paper.lead.idle");
  ctx.font = serif(24, 700);
  let y = lines(s, wrap(ctx, headline, leftW, 2), M, colY + 20, serif(24, 700), 28);
  y += 6;
  label(s, c.t("eink.paper.news"), M, y + 8);
  rule(ctx, M, y + 14, M + leftW);
  y += 32;
  const items = c.news.slice(0, 3);
  if (!items.length) {
    ctx.font = serif(14, 400, true);
    lines(s, wrap(ctx, c.t("eink.paper.noNews"), leftW, 3), M, y, serif(14, 400, true), 19);
  }
  for (const item of items) {
    if (y > H - 70) break;
    ctx.font = sans(10);
    text(ctx, ellipsize(ctx, item.game.toUpperCase(), leftW), M, y, sans(10));
    ctx.font = serif(14);
    y = lines(s, wrap(ctx, item.title, leftW, 2), M, y + 17, serif(14), 18) + 8;
  }

  const rx = 392;
  const rw = W - M - rx;
  ctx.fillRect(rx - 10, colY, 1, H - 40 - colY);
  label(s, c.t("eink.paper.week"), rx, colY + 8);
  const twoWeeks = c.recent.reduce((sum, g) => sum + g.minutesTwoWeeks, 0);
  text(ctx, String(Math.round(twoWeeks / 60)), rx, colY + 64, display(58));
  ctx.font = serif(13, 400, true);
  lines(s, wrap(ctx, c.t(countKey("eink.paper.weekUnit", fortnight(c).hours)), rw, 2), rx, colY + 84, serif(13, 400, true), 16);
  label(s, c.t("eink.paper.top"), rx, colY + 122);
  rule(ctx, rx, colY + 128, W - M);
  const top3 = [...c.recent].sort((a, b) => b.minutesTwoWeeks - a.minutesTwoWeeks).filter((g) => g.minutesTwoWeeks > 0).slice(0, 3);
  const most = Math.max(1, ...top3.map((g) => g.minutesTwoWeeks));
  top3.forEach((game, i) => {
    const gy = colY + 148 + i * 38;
    ctx.font = serif(13, 700);
    text(ctx, ellipsize(ctx, game.name, rw - 62), rx, gy, serif(13, 700));
    text(ctx, duration(c, game.minutesTwoWeeks * 60_000), W - M, gy, sans(11), "right");
    bar(s, rx, gy + 6, rw, 9, game.minutesTwoWeeks / most);
  });
  if (c.friends.playing > 0) {
    ctx.font = serif(13, 400, true);
    lines(s, wrap(ctx, c.t(countKey("eink.paper.friends", c.friends.playing), { n: c.friends.playing }), rw, 2), rx, H - 56, serif(13, 400, true), 16);
  }
  rule(ctx, M, H - 34, W - M);
  const foot = c.weather && c.city
    ? `${c.city}  ${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${weatherGroup(c.weather.code)}`)}`
    : dateLine(c, { year: "numeric", month: "long", day: "numeric" });
  text(ctx, foot, W / 2, H - 14, sans(12, 500), "center");
}

function bonsai(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 0, y: 10, w: 410, h: H - 10 });
  const ctx = s.ink;
  const rx = 420;
  const rw = W - M - rx;
  rule(ctx, rx, 40, W - M);
  text(ctx, c.t("eink.bonsai.title"), rx, 86, display(36));
  text(ctx, c.t(`eink.bonsai.stage.${stage}`).toUpperCase(), rx, 112, sans(12));
  rule(ctx, rx, 128, W - M);
  const day = bonsaiDay(c);
  text(ctx, c.t("eink.bonsai.day", { n: day }), rx, 178, display(44));
  ctx.font = serif(15, 400, true);
  lines(s, wrap(ctx, c.t("eink.bonsai.care", { h: Math.floor(c.bonsai.hours) }), rw, 3), rx, 210, serif(15, 400, true), 20);
  rule(ctx, rx, H - 60, W - M);
  text(ctx, dateLine(c, { weekday: "long", day: "numeric", month: "long" }), rx, H - 36, serif(14));
}

function clock(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  folio(s, c, c.t("eink.screen.clock"));
  const time = clockText(c);
  const size = fitSize(ctx, time, display, W - 2 * M, 230, 120);
  text(ctx, time, W / 2, 112 + size * 0.72, display(size), "center");
  const date = dateLine(c, { weekday: "long", day: "numeric", month: "long" });
  text(ctx, date, W / 2, H - 92, serif(26, 400, true), "center");
  if (c.weather) {
    const group = weatherGroup(c.weather.code);
    weatherGlyph(s, group, W / 2 - 60, H - 46, 16, c.weather.day);
    text(ctx, `${Math.round(c.weather.temp)}°  ${c.t(`eink.weather.${group}`)}`, W / 2 - 34, H - 40, sans(16, 500));
  }
  if (c.idle) text(ctx, c.t("eink.clock.slow"), W / 2, H - 12, sans(10, 500), "center");
}

function weather(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  folio(s, c, c.t("eink.screen.weather"));
  if (!c.city || !c.weather) {
    ctx.font = serif(22, 400, true);
    lines(s, wrap(ctx, c.t("eink.weather.noCity"), W - 160, 3), W / 2, H / 2, serif(22, 400, true), 30, "center");
    return;
  }
  const group = weatherGroup(c.weather.code);
  const size = fitSize(ctx, c.city, display, W - 2 * M, 54, 26);
  text(ctx, c.city, M, 56 + size, display(size));
  weatherGlyph(s, group, 170, 280, 90, c.weather.day);
  text(ctx, `${Math.round(c.weather.temp)}°`, 600, 320, display(170), "right");
  text(ctx, c.t(`eink.weather.${group}`), 600, 360, serif(30, 400, true), "right");
  rule(ctx, M, H - 70, W - M);
  text(ctx, c.t("eink.weather.range", { high: Math.round(c.weather.high), low: Math.round(c.weather.low) }), M, H - 36, sans(20, 500));
  text(ctx, clockText(c), W - M, H - 36, sans(20, 500), "right");
}

function calendar(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  folio(s, c, c.t("eink.screen.calendar"));
  const month = dateLine(c, { month: "long" });
  text(ctx, month, M, 100, display(52));
  text(ctx, String(c.now.getFullYear()), W - M, 100, display(52), "right");
  const first = new Date(c.now.getFullYear(), c.now.getMonth(), 1);
  const days = new Date(c.now.getFullYear(), c.now.getMonth() + 1, 0).getDate();
  // Monday first, as most of the languages Panel speaks print it.
  const offset = (first.getDay() + 6) % 7;
  const cw = (W - 2 * M) / 7;
  const ch = 50;
  const gy = 150;
  const names = Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(c.locale, { weekday: "short" }).format(new Date(2024, 0, 1 + i)).replace(".", "").toUpperCase());
  names.forEach((name, i) => text(ctx, name, M + cw * i + cw / 2, gy - 14, sans(12), "center"));
  rule(ctx, M, gy - 6, W - M);
  for (let d = 1; d <= days; d++) {
    const cell = offset + d - 1;
    const cx = M + (cell % 7) * cw + cw / 2;
    const cy = gy + Math.floor(cell / 7) * ch + 34;
    if (d === c.now.getDate()) {
      ctx.beginPath();
      ctx.arc(cx, cy - 9, 21, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#fff";
      text(ctx, String(d), cx, cy, serif(24, 700), "center");
      ctx.fillStyle = "#000";
    } else {
      text(ctx, String(d), cx, cy, serif(24, cell % 7 >= 5 ? 700 : 400), "center");
    }
  }
}

function gameCard(s: Surface, c: InkContext, x: number, y: number, w: number, h: number): void {
  const ctx = s.ink;
  if (c.images.cover) {
    cover(s, c.images.cover, x, y, w, h, [0.5, 0.3]);
    ctx.lineWidth = 2;
    ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
  }
}

function game(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const playing = c.game;
  const shown = playing ? { appid: playing.appid, name: playing.name } : c.lastGame;
  folio(s, c, playing ? c.t("eink.game.playing") : c.t("eink.game.lastSession"));
  if (!shown) {
    text(ctx, c.t("eink.game.none"), W / 2, H / 2, serif(22, 400, true), "center");
    return;
  }
  gameCard(s, c, M, 52, 250, H - 52 - M);
  const rx = M + 250 + 24;
  const rw = W - M - rx;
  const name = shown.name || "";
  ctx.font = display(40);
  const size = fitSize(ctx, name, display, rw, 44, 26);
  ctx.font = display(size);
  let y = lines(s, wrap(ctx, name, rw, 3), rx, 52 + size, display(size), size * 1.05) + 10;
  rule(ctx, rx, y, W - M);
  y += 26;
  if (playing) {
    label(s, c.t("eink.game.session"), rx, y);
    text(ctx, duration(c, c.now.getTime() - playing.startedAt), rx, y + 42, display(38));
    y += 66;
  }
  const minutes = playing ? (c.recent.find((g) => g.appid === playing.appid)?.minutes ?? 0) : (c.lastGame?.minutes ?? 0);
  label(s, c.t("eink.game.total"), rx, y);
  text(ctx, c.t("eink.hours", { h: hours(c, minutes) }), rx, y + 34, display(30));
  y += 58;
  if (c.achievements && c.achievements.total > 0) {
    label(s, c.t("eink.game.achievements"), rx, y);
    text(ctx, `${c.achievements.done}/${c.achievements.total}`, W - M, y, sans(11), "right");
    bar(s, rx, y + 8, rw, 14, c.achievements.done / c.achievements.total);
    const next = c.achievements.next[0];
    if (next && y + 70 < H) {
      ctx.font = serif(14, 700);
      text(ctx, ellipsize(ctx, next.name, rw), rx, y + 48, serif(14, 700));
      ctx.font = serif(12, 400, true);
      const detail = next.rarity > 0 ? c.t("eink.ach.rarity", { p: Math.round(next.rarity) }) : next.description;
      lines(s, wrap(ctx, detail, rw, 2), rx, y + 66, serif(12, 400, true), 15);
    }
  }
}

function achievementsPage(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const shown = c.game ?? c.lastGame;
  folio(s, c, shown?.name ?? c.t("eink.screen.achievements"));
  if (c.unlocked) {
    text(ctx, c.t("eink.ach.new"), W / 2, 92, display(40), "center");
    const icon = c.images.icons?.[0];
    if (icon) contain(s, icon, W / 2 - 80, 120, 160, 160);
    ctx.font = serif(28, 700);
    lines(s, wrap(ctx, c.unlocked.name, W - 120, 2), W / 2, 324, serif(28, 700), 34, "center");
    ctx.font = serif(16, 400, true);
    lines(s, wrap(ctx, c.unlocked.description, W - 140, 2), W / 2, 392, serif(16, 400, true), 21, "center");
    if (c.unlocked.rarity > 0) text(ctx, c.t("eink.ach.rarity", { p: Math.round(c.unlocked.rarity * 10) / 10 }), W / 2, H - 22, sans(12, 500), "center");
    return;
  }
  text(ctx, c.t("eink.ach.title"), M, 86, display(40));
  const list = c.achievements?.next.slice(0, 3) ?? [];
  if (!list.length) {
    text(ctx, noAchievements(c), W / 2, H / 2, serif(20, 400, true), "center");
    return;
  }
  list.forEach((a, i) => {
    const y = 112 + i * 118;
    const icon = c.images.icons?.[i];
    if (icon) cover(s, icon, M, y, 96, 96);
    ctx.lineWidth = 1.5;
    ctx.strokeRect(M + 0.5, y + 0.5, 95, 95);
    const x = M + 112;
    const w = W - M - x;
    ctx.font = serif(19, 700);
    text(ctx, ellipsize(ctx, a.name, w), x, y + 22, serif(19, 700));
    ctx.font = serif(13);
    lines(s, wrap(ctx, a.description, w, 2), x, y + 44, serif(13), 17);
    // Steam has no global stats for some games: no bar rather than a row of zeros.
    if (a.rarity > 0) {
      bar(s, x, y + 76, w - 70, 12, a.rarity / 100);
      text(ctx, `${Math.round(a.rarity)} %`, W - M, y + 87, sans(13), "right");
    }
  });
}

function photos(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const image = c.images.screenshot;
  if (!image || !c.screenshot) return game(s, c);
  cover(s, image, 0, 0, W, H - 44);
  rule(ctx, 0, H - 44, W, 2);
  const name = c.t("eink.photo.taken", { game: gameNameOf(c, c.screenshot.appid) });
  ctx.font = serif(16, 700);
  text(ctx, ellipsize(ctx, name, W - 2 * M - 160), M, H - 16, serif(16, 700));
  text(ctx, new Intl.DateTimeFormat(c.locale, { day: "numeric", month: "short", year: "numeric" }).format(c.screenshot.createdAt),
    W - M, H - 16, sans(12, 500), "right");
}

function notebook(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const image = c.images.screenshot;
  folio(s, c, `${c.t("eink.notebook.title")}  ${c.screenshot ? gameNameOf(c, c.screenshot.appid) : ""}`.trim());
  if (!image || !c.screenshot) {
    s.ink.clearRect(0, 0, W, H);
    s.ink.fillStyle = "#fff";
    s.ink.fillRect(0, 0, W, H);
    s.ink.fillStyle = "#000";
    return game(s, c);
  }
  contain(s, image, M, 46, W - 2 * M, H - 46 - 30);
  const ago = Math.max(0, Math.round((c.now.getTime() - c.screenshot.createdAt) / 60_000));
  text(ctx, c.t("eink.notebook.ago", { m: ago }), W / 2, H - 10, serif(13, 400, true), "center");
}

function steamPage(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  folio(s, c, c.t("eink.screen.steam"));
  if (c.friends.online === 0) {
    text(ctx, c.t("eink.steam.quiet"), W / 2, H / 2, serif(22, 400, true), "center");
    return;
  }
  text(ctx, String(c.friends.online), M, 150, display(110));
  const ow = ctx.measureText(String(c.friends.online)).width;
  text(ctx, c.t(countKey("eink.steam.online", c.friends.online)), M + ow + 12, 150, serif(22, 400, true));
  text(ctx, String(c.friends.playing), M, 270, display(110));
  const pw = ctx.measureText(String(c.friends.playing)).width;
  text(ctx, c.t(countKey("eink.steam.playing", c.friends.playing)), M + pw + 12, 270, serif(22, 400, true));
  const rx = 360;
  const rw = W - M - rx;
  label(s, c.t("eink.steam.games"), rx, 70);
  rule(ctx, rx, 76, W - M);
  const most = Math.max(1, ...c.friends.games.map((g) => g.count));
  c.friends.games.slice(0, 6).forEach((g, i) => {
    const y = 104 + i * 58;
    ctx.font = serif(15, 700);
    text(ctx, ellipsize(ctx, g.name, rw - 36), rx, y, serif(15, 700));
    text(ctx, String(g.count), W - M, y, sans(13), "right");
    bar(s, rx, y + 8, rw, 10, g.count / most);
  });
}

function dashboard(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  folio(s, c, c.t("eink.screen.dashboard"));
  const mid = W / 2;
  ctx.fillRect(mid, 50, 1, H - 70);
  rule(ctx, M, 262, W - M);
  text(ctx, clockText(c), (M + mid) / 2, 160, display(96), "center");
  text(ctx, dateLine(c, { weekday: "long", day: "numeric" }), (M + mid) / 2, 204, serif(18, 400, true), "center");
  if (c.weather) {
    const group = weatherGroup(c.weather.code);
    weatherGlyph(s, group, mid + 80, 150, 50, c.weather.day);
    text(ctx, `${Math.round(c.weather.temp)}°`, W - M, 176, display(72), "right");
    text(ctx, c.city ?? "", W - M, 214, sans(13, 500), "right");
  } else {
    text(ctx, String(c.now.getDate()), (mid + W - M) / 2, 170, display(110), "center");
    text(ctx, dateLine(c, { month: "long", year: "numeric" }), (mid + W - M) / 2, 210, serif(18, 400, true), "center");
  }
  const shown = c.game ?? c.lastGame;
  if (shown) {
    label(s, c.game ? c.t("eink.game.playing") : c.t("eink.game.lastSession"), M, 292);
    ctx.font = serif(22, 700);
    lines(s, wrap(ctx, shown.name, mid - M - 16, 2), M, 322, serif(22, 700), 26);
    if (c.game) text(ctx, duration(c, c.now.getTime() - c.game.startedAt), M, H - 34, display(34));
  }
  label(s, c.t("eink.screen.steam"), mid + 18, 292);
  text(ctx, String(c.friends.online), mid + 18, 370, display(64));
  text(ctx, `${c.t(countKey("eink.steam.online", c.friends.online))}  ${c.friends.playing} ${c.t(countKey("eink.steam.playing", c.friends.playing))}`, mid + 18, 404, sans(13, 500));
}

function forgotten(s: Surface, c: InkContext): void {
  const ctx = s.ink;
  const game = c.forgotten;
  if (!game) return bonsai(s, c);
  const art = c.images.hero ?? c.images.cover;
  if (art) cover(s, art, 0, 0, W, 300, [0.5, 0.35]);
  rule(ctx, 0, 300, W, 3);
  label(s, c.t("eink.forgotten.label"), M, 330);
  ctx.font = display(40);
  const size = fitSize(ctx, game.name, display, W - 2 * M, 44, 24);
  ctx.font = display(size);
  const y = lines(s, wrap(ctx, game.name, W - 2 * M, 2), M, 334 + size, display(size), size * 1.05);
  const months = monthsSince(c, game.lastPlayed);
  const line = game.never
    ? c.t("eink.forgotten.never")
    : game.minutes >= 60
      ? c.t(countKey("eink.forgotten.since", months), { n: months, h: hours(c, game.minutes) })
      : c.t(countKey("eink.forgotten.sinceShort", months), { n: months });
  ctx.font = serif(17, 400, true);
  lines(s, wrap(ctx, line, W - 2 * M, 2), M, Math.min(H - 30, y + 14), serif(17, 400, true), 22);
}

function sleep(s: Surface, c: InkContext): void {
  const stage = bonsaiStage(c.bonsai.hours);
  drawBonsai(s, { seed: c.bonsai.seed, stage, month: c.now.getMonth(), x: 120, y: 10, w: 408, h: 360 });
  const ctx = s.ink;
  rule(ctx, M, 384, W - M);
  text(ctx, c.t("eink.sleep.title"), W / 2, 424, display(30), "center");
  const last = c.lastGame?.name;
  if (last) text(ctx, c.t("eink.sleep.last", { game: last }), W / 2, 456, serif(15, 400, true), "center");
}

export const EDITORIAL_PAGES: Record<PageId, Painter> = {
  newspaper, bonsai, clock, weather, calendar, dashboard, game, achievements: achievementsPage,
  photos, notebook, steam: steamPage, forgotten, sleep,
};

export const editorial: InkStyle = {
  id: "editorial",
  fonts: () => ["literata", "bodoni", "inter"],
  pages: EDITORIAL_PAGES,
};
