// What the e-ink screens read from Steam. Everything here is read-only and tolerant: a missing
// store or a failed request yields an empty value, never an exception in the render loop.

// Steam's stores are untyped globals of the client.
type Loose = any;
const steam = () => globalThis as unknown as { appStore?: Loose; friendStore?: Loose; SteamClient?: Loose };

export interface InkGame {
  appid: string;
  name: string;
  minutes: number;
  minutesTwoWeeks: number;
  lastPlayed: number;
}

export interface InkAchievement {
  name: string;
  description: string;
  /** Share of players who have it, 0..100. */
  rarity: number;
  unlockedAt: number;
  icon: string;
}

export interface InkAchievements {
  done: number;
  total: number;
  /** Not yet unlocked, the most common first: the next ones within reach. */
  next: InkAchievement[];
  /** Unlocked, newest first. */
  recent: InkAchievement[];
}

export interface InkNews {
  appid: string;
  game: string;
  title: string;
  date: number;
}

export interface InkScreenshot {
  appid: string;
  url: string;
  createdAt: number;
  width: number;
  height: number;
}

export interface InkFriends {
  online: number;
  playing: number;
  /** What friends are playing, most popular first. */
  games: { name: string; count: number }[];
}

const NEWS_TTL_MS = 60 * 60_000;
const NEWS_TIMEOUT_MS = 5000;
const NEWS_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?count=3&maxlength=1&feeds=steam_community_announcements&appid=";

export function recentGames(limit = 6, now = Date.now()): InkGame[] {
  try {
    const apps: Loose[] = [...(steam().appStore?.allApps ?? [])];
    return apps
      .filter((app) => app?.app_type === 1 && app.rt_last_time_played > 0 && app.rt_last_time_played * 1000 <= now + 60_000)
      .sort((a, b) => b.rt_last_time_played - a.rt_last_time_played)
      .slice(0, limit)
      .map((app) => ({
        appid: String(app.appid),
        name: String(app.display_name ?? ""),
        minutes: Number(app.minutes_playtime_forever) || 0,
        minutesTwoWeeks: Number(app.minutes_playtime_last_two_weeks) || 0,
        lastPlayed: app.rt_last_time_played * 1000,
      }));
  } catch {
    return [];
  }
}

export interface InkForgotten extends InkGame {
  /** Never launched on this account. */
  never: boolean;
}

const FORGOTTEN_DAYS = 30;

/** One game a day that has waited a month or more (or was never opened), installed ones first; the same all day. */
export function forgottenGame(now = Date.now()): InkForgotten | null {
  try {
    const cutoff = now / 1000 - FORGOTTEN_DAYS * 86400;
    const waiting: Loose[] = [...(steam().appStore?.allApps ?? [])]
      .filter((app) => app?.app_type === 1 && (app.rt_last_time_played ?? 0) < cutoff)
      .sort((a, b) => a.appid - b.appid);
    // Ready to play first; with every installed game played lately, the whole library.
    const installed = waiting.filter((app) => app.local_per_client_data?.installed === true);
    const pool = installed.length ? installed : waiting;
    if (!pool.length) return null;
    const day = Math.floor(now / 86_400_000);
    // A stride coprime-ish with the pool size walks it in an order that does not follow the app ids.
    const app = pool[(day * 7919) % pool.length];
    const last = Number(app.rt_last_time_played) || 0;
    return {
      appid: String(app.appid), name: String(app.display_name ?? ""), minutes: Number(app.minutes_playtime_forever) || 0,
      minutesTwoWeeks: 0, lastPlayed: last * 1000, never: last === 0,
    };
  } catch {
    return null;
  }
}

export function gameName(appid: string): string {
  try {
    return String(steam().appStore?.GetAppOverviewByAppID(Number(appid))?.display_name ?? "");
  } catch {
    return "";
  }
}

export function totalMinutes(): number {
  try {
    return [...(steam().appStore?.allApps ?? [])].reduce((sum: number, app: Loose) => sum + (Number(app?.minutes_playtime_forever) || 0), 0);
  } catch {
    return 0;
  }
}

export async function achievements(appid: string): Promise<InkAchievements | null> {
  try {
    const raw = await steam().SteamClient?.Apps.GetMyAchievementsForApp(String(appid));
    const list: Loose[] = (typeof raw === "string" ? JSON.parse(raw) : raw)?.data?.rgAchievements ?? [];
    if (!list.length) return null;
    const shape = (a: Loose): InkAchievement => ({
      name: String(a.strName ?? ""),
      description: a.bHidden && !a.bAchieved ? "" : String(a.strDescription ?? ""),
      rarity: Number(a.flAchieved) || 0,
      unlockedAt: (Number(a.rtUnlocked) || 0) * 1000,
      icon: String(a.strImage ?? ""),
    });
    const done = list.filter((a) => a.bAchieved);
    return {
      done: done.length,
      total: list.length,
      next: list.filter((a) => !a.bAchieved && !a.bHidden).map(shape).sort((a, b) => b.rarity - a.rarity),
      recent: done.map(shape).sort((a, b) => b.unlockedAt - a.unlockedAt),
    };
  } catch {
    return null;
  }
}

export async function lastScreenshot(): Promise<InkScreenshot | null> {
  try {
    const shot = await steam().SteamClient?.Screenshots.GetLastScreenshotTaken();
    if (!shot?.strUrl) return null;
    return {
      appid: String(shot.nAppID),
      url: `https://steamloopback.host/${String(shot.strUrl).replace(/^\//, "")}`,
      createdAt: (Number(shot.nCreated) || 0) * 1000,
      width: Number(shot.nWidth) || 0,
      height: Number(shot.nHeight) || 0,
    };
  } catch {
    return null;
  }
}

export async function screenshots(limit = 40): Promise<InkScreenshot[]> {
  try {
    const all: Loose[] = (await steam().SteamClient?.Screenshots.GetAllLocalScreenshots()) ?? [];
    return all
      .filter((shot) => shot?.strUrl && !shot.bSpoilers)
      .sort((a, b) => b.nCreated - a.nCreated)
      .slice(0, limit)
      .map((shot) => ({
        appid: String(shot.nAppID),
        url: `https://steamloopback.host/${String(shot.strUrl).replace(/^\//, "")}`,
        createdAt: (Number(shot.nCreated) || 0) * 1000,
        width: Number(shot.nWidth) || 0,
        height: Number(shot.nHeight) || 0,
      }));
  } catch {
    return [];
  }
}

export function friends(): InkFriends {
  try {
    const all: Loose[] = steam().friendStore?.allFriends ?? [];
    const games = new Map<string, number>();
    let online = 0;
    let playing = 0;
    for (const friend of all) {
      const persona = friend?.persona ?? friend?.m_persona;
      if (!persona || !(persona.m_ePersonaState > 0)) continue;
      online += 1;
      if (persona.m_gameid && persona.m_gameid !== "0") {
        playing += 1;
        const name = String(persona.m_strGameExtraInfo || gameName(persona.m_gameid) || "");
        if (name) games.set(name, (games.get(name) ?? 0) + 1);
      }
    }
    return { online, playing, games: [...games].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count) };
  } catch {
    return { online: 0, playing: 0, games: [] };
  }
}

const newsCache = new Map<string, { at: number; items: InkNews[] }>();

/**
 * Official announcements only: third-party feeds arrive in any language and are mostly noise. Says
 * how many of the games it could not ask about, so a paper missing its news can be drawn again.
 */
export async function news(games: InkGame[], now = Date.now()): Promise<{ items: InkNews[]; missing: number }> {
  const lists = await Promise.all(games.map(async (game) => {
    const cached = newsCache.get(game.appid);
    if (cached && now - cached.at < NEWS_TTL_MS) return { items: cached.items, ok: true };
    try {
      // A request that never answers would hold the engine's tick: the page goes up without the news.
      const response = await fetch(NEWS_URL + encodeURIComponent(game.appid), { signal: AbortSignal.timeout(NEWS_TIMEOUT_MS) });
      // Steam busy or broken (429, 500) is not "this game has no announcements": only an answer is
      // worth keeping for the hour, and until one comes the last good one is what the paper prints.
      if (!response.ok) return { items: cached?.items ?? [], ok: false };
      const items: Loose[] = (await response.json())?.appnews?.newsitems ?? [];
      const shaped = items.map((item) => ({ appid: game.appid, game: game.name, title: String(item.title ?? "").trim(), date: (Number(item.date) || 0) * 1000 }))
        .filter((item) => item.title);
      newsCache.set(game.appid, { at: now, items: shaped });
      return { items: shaped, ok: true };
    } catch {
      return { items: cached?.items ?? [], ok: false };
    }
  }));
  return {
    items: lists.flatMap((list) => list.items).sort((a, b) => b.date - a.date),
    missing: lists.filter((list) => !list.ok).length,
  };
}
