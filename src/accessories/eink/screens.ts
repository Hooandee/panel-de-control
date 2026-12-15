// What a page of the faceplate knows. The content (a clock, the weather, your game) is gathered
// here into an InkContext with every value and picture already resolved, so painting is synchronous
// and cannot fail halfway; how it looks is the business of a style in `styles/`.

import type { EInkDesign } from "../../api";
import type { InkAchievement, InkAchievements, InkForgotten, InkFriends, InkGame, InkNews, InkScreenshot } from "./data";
import { INK_FONT } from "./render/fonts";
import { text, type Surface } from "./render/surface";
import type { StandbyFace, StyleId } from "./styles/types";
import { countKey } from "./strings";

type Img = HTMLImageElement | HTMLCanvasElement;

export interface Weather {
  temp: number;
  code: number;
  day: boolean;
  high: number;
  low: number;
}

export interface InkContext {
  now: Date;
  locale: string;
  t: (key: string, params?: Record<string, string | number>) => string;
  /** Nobody touched the machine for a while: minute-precise content is avoided. */
  idle: boolean;
  persona: string | null;
  city: string | null;
  weather: Weather | null;
  game: { appid: string; name: string; startedAt: number } | null;
  /** The game on show when none runs: the last one played. */
  lastGame: InkGame | null;
  recent: InkGame[];
  news: InkNews[];
  friends: InkFriends;
  achievements: InkAchievements | null;
  unlocked: InkAchievement | null;
  screenshot: InkScreenshot | null;
  forgotten: InkForgotten | null;
  /**
   * The art of the game of the day is kept apart so a design can show it beside the game's own
   * cover, and screenshots are kept by source: a page may hold the latest one and a rotating one.
   */
  images: { cover?: Img; hero?: Img; logo?: Img; screenshot?: Img; forgotten?: Img; icons?: Img[];
    photos?: Partial<Record<"last" | "rotate", Img>> };
  bonsai: { seed: number; plantedAt: number; hours: number };
  edition: "morning" | "evening" | null;
  /** The design the composer screen paints; null on every other screen. */
  design: EInkDesign | null;
  /** The look this page is being painted in, and the clock face the Standby look wears. */
  style: StyleId;
  face: StandbyFace;
}

export const serif = (size: number, weight = 400, italic = false) => `${italic ? "italic " : ""}${weight} ${size}px ${INK_FONT.serif}`;
export const display = (size: number) => `800 ${size}px ${INK_FONT.display}`;
export const sans = (size: number, weight = 700) => `${weight} ${size}px ${INK_FONT.sans}`;

export function hours(c: InkContext, minutes: number): string {
  return new Intl.NumberFormat(c.locale, { maximumFractionDigits: minutes >= 6000 ? 0 : 1 }).format(minutes / 60);
}

export function duration(c: InkContext, ms: number): string {
  const minutes = Math.max(0, Math.round(ms / 60_000));
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? (m ? c.t("eink.hoursMinutes", { h, m }) : c.t("eink.hours", { h })) : c.t("eink.minutes", { m });
}

export function dateLine(c: InkContext, options: Intl.DateTimeFormatOptions): string {
  const value = new Intl.DateTimeFormat(c.locale, options).format(c.now);
  return value.charAt(0).toUpperCase() + value.slice(1);
}

// Steam's own 12/24 h choice, from its friends settings; until it answers, the language decides.
let steamClock24: boolean | undefined;
let listening = false;

export function steamHourCycle(): "h23" | "h12" | undefined {
  if (!listening) {
    listening = true;
    try {
      const friends = (globalThis as unknown as {
        SteamClient?: { FriendSettings?: { RegisterForSettingsChanges?: (callback: (settings: string) => void) => void } };
      }).SteamClient?.FriendSettings;
      friends?.RegisterForSettingsChanges?.((settings) => {
        try {
          const value = (JSON.parse(settings) as { b24HourClock?: unknown }).b24HourClock;
          steamClock24 = typeof value === "boolean" ? value : undefined;
        } catch { /* keep the last answer */ }
      });
    } catch { /* not a Steam client */ }
  }
  return steamClock24 === undefined ? undefined : steamClock24 ? "h23" : "h12";
}

export function clockText(c: InkContext): string {
  return new Intl.DateTimeFormat(c.locale, { hour: "2-digit", minute: "2-digit", hourCycle: steamHourCycle() })
    .format(c.now);
}

export function label(s: Surface, value: string, x: number, y: number, align: CanvasTextAlign = "left", size = 11): void {
  text(s.ink, value.toUpperCase(), x, y, sans(size), align);
}

export function bar(s: Surface, x: number, y: number, w: number, h: number, ratio: number): void {
  const ctx = s.ink;
  ctx.lineWidth = 1.5;
  ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  ctx.fillRect(x + 2, y + 2, Math.max(0, Math.round((w - 4) * Math.min(1, Math.max(0, ratio)))), h - 4);
}

// Weather glyphs, drawn as strokes so they stay crisp at 1 bit. They are painted in whatever colour
// the pen holds, over whatever the page uses as paper, so a black page gets the same sky.
export function weatherGlyph(s: Surface, group: string, x: number, y: number, r: number, day: boolean, paper = "#fff"): void {
  const ctx = s.ink;
  const ink = ctx.fillStyle;
  ctx.lineWidth = Math.max(2, r / 9);
  ctx.lineCap = "round";
  const sun = (cx: number, cy: number, rr: number) => {
    ctx.beginPath();
    if (day) {
      ctx.arc(cx, cy, rr * 0.45, 0, Math.PI * 2);
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        ctx.moveTo(cx + Math.cos(a) * rr * 0.65, cy + Math.sin(a) * rr * 0.65);
        ctx.lineTo(cx + Math.cos(a) * rr * 0.9, cy + Math.sin(a) * rr * 0.9);
      }
      ctx.stroke();
    } else {
      ctx.arc(cx, cy, rr * 0.55, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = paper;
      ctx.beginPath();
      ctx.arc(cx + rr * 0.28, cy - rr * 0.18, rr * 0.48, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = ink;
    }
  };
  // A union of discs: stroke every disc, then fill them all in paper so only the outer edge stays.
  const cloud = (cx: number, cy: number, rr: number) => {
    const discs: [number, number, number][] = [[cx - rr * 0.38, cy + rr * 0.05, rr * 0.32], [cx - rr * 0.05, cy - rr * 0.22, rr * 0.42],
      [cx + rr * 0.38, cy + rr * 0.02, rr * 0.34]];
    const base: [number, number, number, number] = [cx - rr * 0.38, cy + rr * 0.05, rr * 0.76, rr * 0.32];
    ctx.beginPath();
    for (const [dx, dy, dr] of discs) {
      ctx.moveTo(dx + dr, dy);
      ctx.arc(dx, dy, dr, 0, Math.PI * 2);
    }
    ctx.rect(...base);
    ctx.stroke();
    ctx.fillStyle = paper;
    for (const [dx, dy, dr] of discs) {
      ctx.beginPath();
      ctx.arc(dx, dy, dr, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillRect(...base);
    ctx.fillStyle = ink;
  };
  if (group === "clear") return sun(x, y, r);
  if (group === "cloud") {
    sun(x + r * 0.3, y - r * 0.3, r * 0.7);
    return cloud(x - r * 0.1, y + r * 0.15, r);
  }
  cloud(x, y - r * 0.1, r);
  ctx.beginPath();
  for (let i = -1; i <= 1; i++) {
    const bx = x + i * r * 0.35;
    const by = y + r * 0.45;
    if (group === "rain" || group === "storm") {
      ctx.moveTo(bx, by);
      ctx.lineTo(bx - r * 0.12, by + r * 0.35);
    } else if (group === "snow") {
      ctx.moveTo(bx - r * 0.08, by + r * 0.15);
      ctx.lineTo(bx + r * 0.08, by + r * 0.15);
      ctx.moveTo(bx, by + r * 0.07);
      ctx.lineTo(bx, by + r * 0.23);
    } else {
      ctx.moveTo(x - r * 0.6, by + i * r * 0.15 + r * 0.15);
      ctx.lineTo(x + r * 0.6, by + i * r * 0.15 + r * 0.15);
    }
  }
  if (group === "storm") {
    ctx.moveTo(x + r * 0.05, y + r * 0.35);
    ctx.lineTo(x - r * 0.12, y + r * 0.62);
    ctx.lineTo(x + r * 0.08, y + r * 0.62);
    ctx.lineTo(x - r * 0.08, y + r * 0.9);
  }
  ctx.stroke();
}

export function weatherGroup(code: number): string {
  if (code <= 1) return "clear";
  if (code <= 3) return "cloud";
  if (code === 45 || code === 48) return "fog";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code >= 95) return "storm";
  return "rain";
}

/** Which game a page is about: the one running, or the last one played. */
export function shownGame(c: InkContext): { appid: string; name: string } | null {
  return c.game ? { appid: c.game.appid, name: c.game.name } : c.lastGame;
}

/** How long the game on show has been played in total, in minutes. */
export function playedMinutes(c: InkContext): number {
  return c.game ? c.recent.find((g) => g.appid === c.game?.appid)?.minutes ?? 0 : c.lastGame?.minutes ?? 0;
}

export function gameNameOf(c: InkContext, appid: string): string {
  if (c.game?.appid === appid) return c.game.name;
  return c.recent.find((g) => g.appid === appid)?.name ?? c.lastGame?.name ?? "";
}

/** The month as a grid: how many days it has and which cell the first one falls in (Monday first). */
export function monthGrid(c: InkContext): { days: number; offset: number; today: number; weekdays: string[] } {
  const first = new Date(c.now.getFullYear(), c.now.getMonth(), 1);
  const weekdays = Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(c.locale, { weekday: "short" }).format(new Date(2024, 0, 1 + i)).replace(".", "").toUpperCase());
  return {
    days: new Date(c.now.getFullYear(), c.now.getMonth() + 1, 0).getDate(),
    // Monday first, as most of the languages Panel speaks print it.
    offset: (first.getDay() + 6) % 7,
    today: c.now.getDate(),
    weekdays,
  };
}

/** How long the running game has been up, or nothing when none is. */
export function sessionMs(c: InkContext): number | null {
  return c.game ? c.now.getTime() - c.game.startedAt : null;
}

/**
 * The game the paper's headline is about: the most played of the fortnight, and only if it was
 * played long enough to be news. Both the pages and the engine ask for it, so that a look which
 * prints a picture behind the headline prints that game's picture.
 */
export function leadGame(recent: InkGame[]): InkGame | null {
  const first = [...recent].sort((a, b) => b.minutesTwoWeeks - a.minutesTwoWeeks)[0];
  return first && first.minutesTwoWeeks >= 60 ? first : null;
}

/** What the paper's headline says, whichever look prints it. */
export function paperHeadline(c: InkContext): string {
  const lead = leadGame(c.recent);
  return lead
    ? c.t(countKey("eink.paper.lead.played", Math.round(lead.minutesTwoWeeks / 60)), { game: lead.name, h: Math.round(lead.minutesTwoWeeks / 60) })
    : c.t("eink.paper.lead.idle");
}

/** The counted words every look prints, each already in the wording its number calls for. */
export const daysWord = (c: InkContext): string => c.t(countKey("eink.bonsai.days", bonsaiDay(c)));
export const monthsWord = (c: InkContext, months: number): string => c.t(countKey("eink.forgotten.months", months));
export const onlineWord = (c: InkContext): string => c.t(countKey("eink.steam.online", c.friends.online));
export const playingWord = (c: InkContext): string => c.t(countKey("eink.steam.playing", c.friends.playing));
export const fortnightUnit = (c: InkContext): string => c.t(countKey("eink.paper.weekUnit", fortnight(c).hours));
export const friendsLine = (c: InkContext): string =>
  c.t(countKey("eink.paper.friends", c.friends.playing), { n: c.friends.playing });
/** How long a game has been left alone, with the hours on it when there is room for them. */
export const lostLine = (c: InkContext, months: number, minutes: number, short: boolean): string =>
  short ? c.t(countKey("eink.forgotten.sinceShort", months), { n: months })
    : c.t(countKey("eink.forgotten.since", months), { n: months, h: hours(c, minutes) });

/**
 * Why the achievements page has nothing to list. Having them all is worth saying; a game that keeps
 * no achievements, or one Steam knows nothing about, is a different thing and says so.
 */
export function noAchievements(c: InkContext): string {
  const a = c.achievements;
  return c.t(a && a.total > 0 && a.done >= a.total ? "eink.ach.all" : "eink.ach.none");
}

/** How long the tree has been growing, counting the day it was planted as the first. */
export function bonsaiDay(c: InkContext): number {
  return Math.max(1, Math.floor((c.now.getTime() - c.bonsai.plantedAt) / 86_400_000) + 1);
}

/** Whole months since a moment, never fewer than one: how long a game has been left alone. */
export function monthsSince(c: InkContext, at: number): number {
  return Math.max(1, Math.round((c.now.getTime() - at) / (30 * 86_400_000)));
}

/** The games of the fortnight, most played first, the hours they add up to, and the headline's one. */
export function fortnight(c: InkContext): { top: InkGame[]; hours: number; lead: InkGame | null } {
  const top = [...c.recent].sort((a, b) => b.minutesTwoWeeks - a.minutesTwoWeeks).filter((g) => g.minutesTwoWeeks > 0);
  return {
    top,
    hours: Math.round(c.recent.reduce((sum, g) => sum + g.minutesTwoWeeks, 0) / 60),
    lead: leadGame(c.recent),
  };
}

export type { InkGame };
