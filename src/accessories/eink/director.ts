// Decides what the e-ink faceplate shows and when it is worth a refresh. Every refresh costs the
// panel's battery, so the director only asks for one when the picture would actually change, and
// it picks moments: a game starting, a screenshot just taken, an achievement, the morning paper.

export type ScreenId =
  | "newspaper" | "bonsai" | "clock" | "weather" | "calendar" | "dashboard"
  | "game" | "achievements" | "photos" | "notebook" | "steam" | "forgotten" | "composer";

export const SCREENS: readonly ScreenId[] = [
  "newspaper", "bonsai", "clock", "weather", "calendar", "dashboard",
  "game", "achievements", "photos", "notebook", "steam", "forgotten", "composer",
];

/** Screens the rotation can use; game-only screens need a game. */
export const ROTATABLE: readonly ScreenId[] = ["newspaper", "bonsai", "clock", "weather", "calendar", "dashboard", "photos", "steam", "forgotten", "composer"];

/** Screens that paint the weather, so they need a city and the reading is fetched for them. */
export const WEATHER_SCREENS: readonly ScreenId[] = ["newspaper", "weather", "clock", "dashboard"];

export interface DirectorPrefs {
  /** "auto" lets the director choose; any screen id pins it. */
  mode: "auto" | ScreenId;
  rotation: ScreenId[];
  rotateMinutes: number;
  /** While a game runs: the game page, or keep the pinned/rotating screen. */
  followGame: boolean;
  /** A screenshot taken in game goes to the notebook page for this long. */
  notebook: boolean;
  /** What the user's own design costs: only a clock or a live session need every minute. */
  composerRefreshS?: number;
}

export const DEFAULT_PREFS: DirectorPrefs = {
  mode: "auto",
  rotation: ["newspaper", "bonsai", "weather", "calendar", "forgotten"],
  rotateMinutes: 45,
  followGame: true,
  notebook: true,
};

export interface Moment {
  now: number;
  /** Local hour and minute, already in the user's zone. */
  hour: number;
  minute: number;
  /** Minutes since the last physical input on the machine. */
  idleMinutes: number;
  game: { appid: string; startedAt: number } | null;
  lastSession: { appid: string; endedAt: number } | null;
  screenshotAt: number | null;
  achievementAt: number | null;
  /** When the current edition of the paper was first shown; null until this edition goes up. */
  editionShownAt: number | null;
  /** A screen the user just put on the panel keeps it until this time. */
  manual: { screen: ScreenId; until: number } | null;
}

export interface Pick {
  screen: ScreenId;
  /** Why, for the UI ("Jugando", "Edición de la mañana") and the journal. */
  reason: "pinned" | "manual" | "playing" | "screenshot" | "achievement" | "session" | "edition" | "rotation";
  /** How often this screen's content can change while it stays up, in seconds. */
  refreshS: number;
}

const MIN = 60_000;
const SCREENSHOT_MS = 15 * MIN;
const ACHIEVEMENT_MS = 10 * MIN;
const SESSION_MS = 30 * MIN;
const IDLE_MINUTES = 20;
const IDLE_REFRESH_S = 15 * 60;

/** Content that only changes once a minute (a clock) slows down when nobody is looking. */
const ACTIVE_REFRESH_S: Record<ScreenId, number> = {
  newspaper: 6 * 3600, bonsai: 3600, clock: 60, weather: 30 * 60, calendar: 3600, dashboard: 60,
  game: 5 * 60, achievements: 10 * 60, photos: 3600, notebook: 3600, steam: 5 * 60, forgotten: 6 * 3600,
  // A design made of a cover and a few words is as still as a poster; its pieces say otherwise.
  composer: 3600,
};

export function edition(hour: number): "morning" | "evening" | null {
  if (hour >= 6 && hour < 12) return "morning";
  if (hour >= 18 && hour < 23) return "evening";
  return null;
}

function refresh(prefs: DirectorPrefs, screen: ScreenId, idleMinutes: number): number {
  const base = screen === "composer" ? prefs.composerRefreshS ?? ACTIVE_REFRESH_S.composer : ACTIVE_REFRESH_S[screen];
  return idleMinutes >= IDLE_MINUTES ? Math.max(base, IDLE_REFRESH_S) : base;
}

/** What the machine is doing while the director chooses, beyond the moment itself. */
export interface Quiet {
  /** Seconds since the last key, pad or pointer. */
  idleS: number;
  /** Steam's own idle suspend, or 0 where it never sleeps by itself. */
  suspendS: number;
  /** A game, something playing, or a page the user asked for that still has its turn. */
  busy: boolean;
  /** Whether a picture for the night is wanted at all. */
  sleeps: boolean;
}

/** Pages that are wrong a few minutes later, so the panel must not be left holding one. */
const EXPIRING: readonly ScreenId[] = ["clock", "weather", "dashboard", "notebook"];
// A design of the user's own is one of those when its pieces ask to be drawn again this often.
const EXPIRING_S = 300;
// The picture for the night goes up in the minutes around Steam's own idle suspend.
const PRESLEEP_S = 120;
// With nobody around for this long, the panel is left holding a page that does not go stale.
const REST_S = 15 * 60;

const SLEEP: Plan = { screen: "sleep", reason: "presleep", refreshS: 3600 };

/** Whether a page is wrong a few minutes after it is drawn. */
const expires = (screen: ScreenId, composerRefreshS: number): boolean =>
  (screen === "composer" ? composerRefreshS <= EXPIRING_S : EXPIRING.includes(screen));

export type Plan = Pick | { screen: "sleep"; reason: "presleep"; refreshS: number };

/**
 * What the panel shows, counting what the machine is doing: the picture for the night goes up
 * around Steam's own idle suspend, and with nobody around a page that goes stale is replaced by it
 * rather than left on the panel, which a suspend from there has no time to do. A machine that never
 * sleeps by itself, and a page the user pinned by hand, are left as they are.
 */
export function plan(prefs: DirectorPrefs, m: Moment, quiet: Quiet): Plan {
  const asked = choose(prefs, m);
  if (!quiet.sleeps || quiet.busy || quiet.suspendS <= 0) return asked;
  const refreshS = prefs.composerRefreshS ?? ACTIVE_REFRESH_S.composer;
  if (quiet.idleS >= quiet.suspendS - PRESLEEP_S && quiet.idleS <= quiet.suspendS + PRESLEEP_S) return SLEEP;
  const pinned = prefs.mode !== "auto" && expires(prefs.mode, refreshS);
  return quiet.idleS >= REST_S && !pinned && expires(asked.screen, refreshS) ? SLEEP : asked;
}

export function choose(prefs: DirectorPrefs, m: Moment): Pick {
  const pick = (screen: ScreenId, reason: Pick["reason"]): Pick => ({ screen, reason, refreshS: refresh(prefs, screen, m.idleMinutes) });
  if (m.manual && m.now < m.manual.until) return pick(m.manual.screen, "manual");
  if (prefs.mode !== "auto") {
    const followsGame = prefs.followGame && m.game && prefs.mode !== "game" && prefs.mode !== "notebook";
    if (!followsGame) return pick(prefs.mode, "pinned");
  }
  if (m.game && (prefs.followGame || prefs.mode === "auto")) {
    if (prefs.notebook && m.screenshotAt !== null && m.now - m.screenshotAt < SCREENSHOT_MS) return pick("notebook", "screenshot");
    if (m.achievementAt !== null && m.now - m.achievementAt < ACHIEVEMENT_MS) return pick("achievements", "achievement");
    if (prefs.followGame) return pick("game", "playing");
  }
  if (prefs.mode !== "auto") return pick(prefs.mode, "pinned");
  if (m.lastSession && m.now - m.lastSession.endedAt < SESSION_MS) return pick("game", "session");
  const paper = prefs.rotation.includes("newspaper") && edition(m.hour);
  if (paper && (m.editionShownAt === null || m.now - m.editionShownAt < 45 * MIN)) return pick("newspaper", "edition");
  const pool = prefs.rotation.filter((id) => ROTATABLE.includes(id));
  if (!pool.length) return pick("bonsai", "rotation");
  return pick(pool[rotationSlot(m.now, prefs.rotateMinutes) % pool.length], "rotation");
}

/**
 * The rotation slot a moment falls in. The page and the look both change with it, so a page keeps
 * the clothes it went up in instead of changing them at the next tick.
 */
export function rotationSlot(now: number, rotateMinutes: number): number {
  return Math.floor(now / (Math.max(5, rotateMinutes) * MIN));
}

/** When the next frame is due for a screen that stays up, aligned so a clock flips on the minute. */
export function nextRefreshAt(now: number, refreshS: number): number {
  const step = refreshS * 1000;
  return Math.floor(now / step) * step + step;
}
