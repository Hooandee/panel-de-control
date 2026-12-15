// Runs at plugin scope on the Steam Machine: listens to Steam, asks the director what the e-ink
// faceplate should show, draws it only when its content changed and sends it only when the picture
// differs from the one on the panel. Also keeps the sleep picture current.

import {
  getEInkState, getEInkWeather, pushEInkFrame, setEInkPrefs, setEInkSleepFrame,
  type EInkBlock, type EInkDesign, type EInkKind, type EInkPrefs, type EInkScreen, type EInkState,
} from "../../api";
import { getCurrentLanguage, registerCatalog, translateForLang } from "../../i18n";
import { artCandidates } from "../../ambient/steam/librarySources";
import { designFonts, paintDesign } from "./composer";
import * as data from "./data";
import { chosenDesign, designGeneration, designRefreshS, einkDesigns, photoSources, sceneOf } from "./designs";
import { choose, edition, rotationSlot, type DirectorPrefs, type Moment, type ScreenId } from "./director";
import { digest, pack, toBase64 } from "./frame";
import { createSurface, loadImage, surfaceBits } from "./render/surface";
import { inkFontsReady } from "./render/fonts";
import { leadGame, type InkContext, type Weather } from "./screens";
import { lookTag, paintPage, styleFonts, styleNeedsArt } from "./styles";
import { effectiveStyle, type StylePrefs } from "./styles/choose";
import type { PageId, StandbyFace, StyleId } from "./styles/types";
import { EINK_STRINGS } from "./strings";
import { recordUiDiagnostic } from "../../system/uiDiagnostics";

registerCatalog(EINK_STRINGS);

const TICK_MS = 30_000;
// A page that does not change gets a look for the day, so Surprise never costs a refresh by itself.
const DAY_MS = 86_400_000;
// A breath between the drawings of the strip of looks: they share the thread that draws Steam.
const STRIP_GAP_MS = 16;
const SLEEP_FRAME_MS = 60 * 60_000;
const ACHIEVEMENTS_TTL_MS = 5 * 60_000;
// Art candidates are tried in turn; together they never hold a tick longer than this.
const IMAGE_BUDGET_MS = 3000;
const REPORT_GAP_MS = 10 * 60_000;
// Steam warns ~60 ms before sleeping and logind waits 5 s at most, less than connecting and sending
// take: before Steam's own idle suspend, the sleep picture goes up this long ahead.
const PRESLEEP_S = 120;

function idleSuspendSeconds(): number {
  try {
    const settings = (globalThis as unknown as { settingsStore?: { clientSettings?: { system_idle_suspend_ac_sec?: number } } }).settingsStore;
    return Number(settings?.clientSettings?.system_idle_suspend_ac_sec) || 0;
  } catch {
    return 0;
  }
}

type Loose = Record<string, unknown> & { unregister?: () => void };
const steam = () => globalThis as unknown as {
  SteamClient?: {
    GameSessions?: Record<string, (cb: (...args: unknown[]) => void) => Loose>;
    Input?: Record<string, (cb: (...args: unknown[]) => void) => Loose>;
    User?: Record<string, (cb: (...args: unknown[]) => void) => Loose>;
  };
  SteamUIStore?: { MainRunningAppID?: number; WindowStore?: { GamepadUIMainWindowInstance?: { BrowserWindow?: Window } } };
};

interface Live {
  game: { appid: string; name: string; startedAt: number } | null;
  lastSession: { appid: string; endedAt: number } | null;
  screenshotAt: number | null;
  achievementAt: number | null;
  lastInputAt: number;
  editionShownAt: number | null;
  editionKey: string | null;
  /** A page the user put up by hand, in the very clothes they chose for it, until its turn is over. */
  manual: { screen: ScreenId; until: number; style: StyleId } | null;
}

const live: Live = {
  game: null, lastSession: null, screenshotAt: null, achievementAt: null,
  lastInputAt: Date.now(), editionShownAt: null, editionKey: null, manual: null,
};
const achievementsCache = new Map<string, { at: number; value: data.InkAchievements | null }>();
let wake: (() => void) | null = null;

function trackGame(now: number): void {
  const id = steam().SteamUIStore?.MainRunningAppID ?? 0;
  const appid = id ? String(id) : null;
  if (appid === (live.game?.appid ?? null)) return;
  if (live.game) live.lastSession = { appid: live.game.appid, endedAt: now };
  live.game = appid ? { appid, name: data.gameName(appid), startedAt: now } : null;
  // A screenshot or an achievement belongs to the game it came from.
  live.screenshotAt = null;
  live.achievementAt = null;
}

async function achievementsFor(appid: string | undefined, now: number): Promise<data.InkAchievements | null> {
  if (!appid) return null;
  const cached = achievementsCache.get(appid);
  if (cached && now - cached.at < ACHIEVEMENTS_TTL_MS && !(live.achievementAt && live.achievementAt > cached.at)) return cached.value;
  const value = await data.achievements(appid);
  achievementsCache.set(appid, { at: now, value });
  return value;
}

async function firstImage(urls: string[]): Promise<HTMLImageElement | undefined> {
  const end = Date.now() + IMAGE_BUDGET_MS;
  for (const url of urls) {
    const left = end - Date.now();
    if (left <= 0) break;
    try {
      return await loadImage(url, document, left);
    } catch { /* next candidate */ }
  }
  return undefined;
}

function persona(): string | null {
  try {
    const store = (globalThis as unknown as { friendStore?: { m_FriendsUIFriendStore?: { self?: { persona?: { m_strPlayerName?: string } } } } }).friendStore;
    const name = store?.m_FriendsUIFriendStore?.self?.persona?.m_strPlayerName;
    return name ? String(name).slice(0, 24) : null;
  } catch {
    return null;
  }
}

/** What the user chose about looks, with what an older settings file does not carry filled in. */
export function stylePrefs(prefs: EInkPrefs): StylePrefs & { face: StandbyFace } {
  return { style: prefs.style ?? "surprise", styles: prefs.styles ?? {}, face: prefs.standby_face ?? "round" };
}

/**
 * The look a page goes up in: the user's choice, or the one Surprise wears. Surprise changes
 * clothes when the page itself changes, not on a clock of its own: a page that is pinned, or the
 * picture left for the night, would otherwise cost a refresh every rotation for the same content.
 */
export function styleFor(screen: ScreenId | "sleep", prefs: EInkPrefs, now: number, rotating = false): StyleId {
  // A design of the user's own is not dressed by a look: its pieces carry the faces they were given.
  if (screen === "composer") return "editorial";
  const slot = rotating ? rotationSlot(now, prefs.rotate_minutes) : Math.floor(now / DAY_MS);
  return effectiveStyle(stylePrefs(prefs), screen, slot);
}

export function directorPrefs(prefs: EInkPrefs, design: EInkDesign | null = null): DirectorPrefs {
  // A page with nothing to say waits out of the rotation and cannot stay pinned: the weather without
  // a city, the user's design before there is one or after it was thrown away.
  const rotation = prefs.rotation.filter((screen) =>
    (screen !== "weather" || !!prefs.city) && (screen !== "composer" || !!design));
  return {
    mode: prefs.mode === "composer" && !design ? "auto" : prefs.mode,
    rotation, rotateMinutes: prefs.rotate_minutes, followGame: prefs.follow_game, notebook: prefs.notebook,
    composerRefreshS: designRefreshS(design),
  };
}

function moment(now: number): Moment {
  const date = new Date(now);
  return {
    now, hour: date.getHours(), minute: date.getMinutes(),
    idleMinutes: live.game ? 0 : (now - live.lastInputAt) / 60_000,
    game: live.game ? { appid: live.game.appid, startedAt: live.game.startedAt } : null,
    lastSession: live.lastSession, screenshotAt: live.screenshotAt, achievementAt: live.achievementAt,
    editionShownAt: live.editionShownAt,
    manual: live.manual,
  };
}

/** Everything a screen may read, with the images it needs already decoded. */
export async function buildContext(screen: ScreenId | "sleep", prefs: EInkPrefs, now = Date.now(),
  design: EInkDesign | null = null, style?: StyleId): Promise<InkContext & { complete: boolean }> {
  const lang = getCurrentLanguage();
  const needs = (...ids: (ScreenId | "sleep")[]) => ids.includes(screen);
  const look = style ?? styleFor(screen, prefs, now);
  // A design asks only for what its pieces show: a clock and a line cost nothing to draw, and
  // walking the library of a big account is not free on Steam's own thread.
  const page = screen === "composer" ? design ?? chosenDesign(await einkDesigns(now), prefs) : null;
  const pieces = new Set((page?.blocks ?? []).map((block) => block.type));
  const uses = (...types: EInkBlock["type"][]) => types.some((type) => pieces.has(type));
  const wants = (...types: EInkBlock["type"][]) => !page || uses(...types);
  const recent = wants("cover", "title", "stats", "fortnight") ? data.recentGames(6, now) : [];
  const lastGame = recent.find((g) => g.appid !== live.game?.appid) ?? recent[0] ?? null;
  const shown = live.game?.appid ?? lastGame?.appid;
  const sources = photoSources(page);
  const [weather, news, achievements, latest, rotating] = await Promise.all([
    (needs("newspaper", "weather", "clock", "dashboard") || uses("weather")) && prefs.city ? getEInkWeather().catch(() => null) : null,
    needs("newspaper") ? data.news(recent.slice(0, 4), now) : [],
    needs("game", "achievements") || uses("stats") ? achievementsFor(shown, now) : null,
    needs("notebook") || sources.has("last") ? data.lastScreenshot() : null,
    needs("photos") || sources.has("rotate") ? pickPhoto(now, prefs) : null,
  ]);
  // Each piece shows the picture its own source points at, even with both kinds on the same page.
  const screenshot = needs("photos") ? rotating : latest ?? rotating;
  const lost = needs("forgotten") || uses("forgotten") ? data.forgottenGame(now) : null;
  const unlocked = live.achievementAt && now - live.achievementAt < 10 * 60_000 ? achievements?.recent[0] ?? null : null;
  const images: InkContext["images"] = {};
  if ((needs("game") || uses("cover")) && shown) images.cover = await firstImage(artCandidates(shown, "portrait").map((c) => c.url));
  if (lost) {
    const hero = await firstImage(artCandidates(lost.appid, "hero").map((c) => c.url));
    const art = hero ?? await firstImage(artCandidates(lost.appid, "header").map((c) => c.url));
    // On a design the game of the day has its own slot: the cover beside it is the game being played.
    if (page) images.forgotten = art;
    else if (hero) images.hero = hero;
    else images.cover = art;
  }
  // The paper's headline is about the game of the fortnight: a look that prints a picture behind it
  // prints that game's own art, not whatever happened to be played last.
  if (needs("newspaper") && styleNeedsArt(look, "newspaper")) {
    const lead = leadGame(recent);
    if (lead) {
      images.hero = await firstImage(artCandidates(lead.appid, "hero").map((c) => c.url))
        ?? await firstImage(artCandidates(lead.appid, "header").map((c) => c.url));
    }
  }
  if (needs("notebook", "photos") && screenshot) images.screenshot = await firstImage([screenshot.url]);
  if (sources.size) {
    const shots = { last: latest, rotate: rotating } as const;
    const loaded = await Promise.all([...sources].map(async (source) =>
      [source, shots[source]?.url ? await firstImage([shots[source]!.url]) : undefined] as const));
    images.photos = Object.fromEntries(loaded.filter(([, image]) => image));
  }
  if (needs("achievements")) {
    const icons = unlocked ? [unlocked.icon] : (achievements?.next.slice(0, 3) ?? []).map((a) => a.icon);
    images.icons = (await Promise.all(icons.map((url) => (url ? firstImage([url]) : undefined)))) as HTMLImageElement[];
  }
  const total = wants("bonsai") ? data.totalMinutes() : 0;
  const base = prefs.bonsai.base_minutes ?? total;
  const reading = weather?.reading ?? null;
  return {
    // The forecast is still on its way: draw it again next tick rather than keep a page without it.
    complete: !(weather && !weather.reading && weather.pending),
    now: new Date(now),
    locale: lang,
    t: (key, params) => translateForLang(lang, key, params),
    idle: moment(now).idleMinutes >= 20,
    persona: persona(),
    city: prefs.city?.name ?? null,
    weather: reading as Weather | null,
    game: live.game,
    lastGame,
    recent,
    news,
    friends: needs("newspaper", "dashboard", "steam") || uses("friends") ? data.friends() : { online: 0, playing: 0, games: [] },
    achievements,
    unlocked,
    screenshot,
    forgotten: lost,
    images,
    bonsai: { seed: prefs.bonsai.seed, plantedAt: prefs.bonsai.planted_at * 1000, hours: Math.max(0, total - base) / 60 },
    edition: edition(new Date(now).getHours()),
    design: page,
    style: look,
    face: stylePrefs(prefs).face,
  };
}

async function pickPhoto(now: number, prefs: EInkPrefs): Promise<data.InkScreenshot | null> {
  const shots = await data.screenshots(40);
  if (!shots.length) return null;
  // A new picture each rotation slot, the same one within it.
  return shots[Math.floor(now / (prefs.rotate_minutes * 60_000)) % shots.length];
}

export async function renderScreen(screen: ScreenId | "sleep", prefs: EInkPrefs, now = Date.now(), scale = 1,
  design: EInkDesign | null = null, style?: StyleId): Promise<{ bits: Uint8Array; frame: Uint8Array; complete: boolean;
    design: EInkDesign | null; style: StyleId; face: StandbyFace }> {
  // The sleep picture is one of the pages, drawn in the look of the moment.
  const page: PageId | "composer" = screen !== "sleep" ? screen
    : prefs.sleep === "newspaper" ? "newspaper" : prefs.sleep === "game" ? "game" : "sleep";
  const context = await buildContext(page, prefs, now, design, style);
  // Only the faces this page writes with are decoded; a canvas does not wait for a web font.
  await inkFontsReady(page === "composer" ? designFonts(context.design) : styleFonts(context.style, context.face));
  const surface = createSurface(document, scale);
  if (page === "composer") paintDesign(surface, context);
  else paintPage(surface, context, page);
  const bits = surfaceBits(surface);
  // Which design and which clothes were actually drawn: the caller names the frame after them, so
  // the panel can tell one design, and one look, from another.
  return {
    bits,
    frame: scale === 1 ? pack(bits) : new Uint8Array(0),
    complete: context.complete,
    design: context.design,
    style: context.style,
    face: context.face,
  };
}

/**
 * The same page in several looks, from one gathering of its content. The strip of looks in the menu
 * would otherwise ask Steam for the library, the friends and the screenshots once per look, on the
 * thread that draws its interface; it is also paced, so eight drawings never land in one frame.
 */
export async function renderStyles(screen: ScreenId, prefs: EInkPrefs, styles: readonly StyleId[],
  now = Date.now(), scale = 1, design: EInkDesign | null = null): Promise<{ style: StyleId; bits: Uint8Array }[]> {
  // Gathered for the look that asks for the most: the others simply ignore what they do not use.
  const page = screen as PageId;
  const base = await buildContext(screen, prefs, now, design,
    styles.find((id) => styleNeedsArt(id, page)) ?? styles[0]);
  const drawn: { style: StyleId; bits: Uint8Array }[] = [];
  for (const style of styles) {
    await inkFontsReady(screen === "composer" ? designFonts(base.design) : styleFonts(style, base.face));
    const surface = createSurface(document, scale);
    const context = { ...base, style };
    if (screen === "composer") paintDesign(surface, context);
    else paintPage(surface, context, page);
    drawn.push({ style, bits: surfaceBits(surface) });
    await new Promise((resolve) => setTimeout(resolve, STRIP_GAP_MS));
  }
  return drawn;
}

/** Forgets what the engine believes is on the panel, so the next tick draws the page again. */
export function repaintEInk(): void {
  wake?.();
}

/** Draws a screen now and sends it as the user's choice; resolves to the backend's outcome. */
export async function showOnPanel(screen: ScreenId, prefs: EInkPrefs, kind: EInkKind = "user",
  design: EInkDesign | null = null, style?: StyleId): Promise<string> {
  const page = await renderScreen(screen, prefs, Date.now(), 1, design, style);
  const result = await pushEInkFrame(toBase64(page.frame), kind, sceneOf(screen, page.design, lookTag(page.style, page.face)));
  // In automatic mode the user's pick stays for a rotation slot before the director chooses again,
  // and it stays in the clothes they were shown: the look is part of what they chose.
  if (prefs.mode === "auto") live.manual = { screen, until: Date.now() + prefs.rotate_minutes * 60_000, style: page.style };
  wake?.();
  return result.ok ? result.outcome : "failed";
}

export function startEInkEngine(): () => void {
  let alive = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let running = false;
  let lastKey = "";
  let sleepAt = 0;
  let sleepDigest: string | null = null;
  let sentDigest: string | null = null;
  let lastSleepPref = "";
  const registrations: Loose[] = [];
  let soonPending = false;
  let reportedAt = 0;

  const register = (target: Record<string, (cb: (...args: unknown[]) => void) => Loose> | undefined, name: string,
    cb: (...args: unknown[]) => void) => {
    try {
      const registration = target?.[name]?.(cb);
      if (registration) registrations.push(registration);
    } catch { /* not on this client */ }
  };

  const tick = async () => {
    if (!alive || running) return;
    running = true;
    try {
      const state: EInkState = await getEInkState();
      if (!state.supported) alive = false;
      if (!alive) return;
      const prefs = state.prefs;
      const now = Date.now();
      trackGame(now);
      const libraryMinutes = data.totalMinutes();
      if (prefs.bonsai.base_minutes === null && libraryMinutes > 0) {
        // Planted once the library has loaded: a base of zero would grow the tree all at once.
        void setEInkPrefs({ bonsai: { base_minutes: libraryMinutes } }).catch(() => undefined);
      }
      // Nothing goes to a panel until the user has shown something on it once; with it turned off,
      // not even the sleep picture.
      const active = prefs.enabled && state.remembered;
      if (!active) {
        if (state.sleep_frame) await setEInkSleepFrame(null);
        sleepDigest = null;
        return;
      }
      if (state.official_active) return;
      // Somebody else changed the panel (the sleep picture, the vendor app): put the page back.
      if (sentDigest && !state.pending && state.shown !== sentDigest) lastKey = "";
      const date = new Date(now);
      const editionKey = `${date.toDateString()}-${edition(date.getHours())}`;
      if (live.editionKey !== editionKey) {
        live.editionKey = editionKey;
        live.editionShownAt = null;
      }
      const suspendS = idleSuspendSeconds();
      const nearSleep = suspendS > 0 && prefs.sleep !== "off" && !live.game && (now - live.lastInputAt) / 1000 >= suspendS - PRESLEEP_S;
      const chosen = chosenDesign(await einkDesigns(now), prefs);
      // The design the user put up by hand may have been thrown away since.
      if (live.manual?.screen === "composer" && !chosen) live.manual = null;
      const pick = nearSleep
        ? { screen: "sleep" as const, reason: "presleep", refreshS: 3600 }
        : choose(directorPrefs(prefs, chosen), moment(now));
      const slot = Math.floor(now / (pick.refreshS * 1000));
      // What is drawn depends on the clothes as much as on the page, so they go in the key. Surprise
      // only changes them when the page itself turns, a page put up by hand keeps the ones it was
      // shown in, and the picture for the night keeps one all day. The generation goes in too: a
      // design saved while this frame was being drawn would otherwise never be shown.
      const sleepLook = styleFor("sleep", prefs, now);
      const look = pick.reason === "presleep" ? sleepLook
        : pick.reason === "manual" && live.manual ? live.manual.style
          : styleFor(pick.screen, prefs, now, pick.reason === "rotation");
      const key = [pick.screen, pick.reason, slot, look, live.game?.appid, live.screenshotAt, live.achievementAt,
        designGeneration(), JSON.stringify(prefs)].join("|");
      if (key !== lastKey) {
        const { frame, complete, design, style, face } = await renderScreen(pick.screen, prefs, now, 1, null, look);
        if (!alive || !complete) return;
        const sum = await digest(frame);
        let settled = sum === state.shown;
        if (!settled) {
          const result = await pushEInkFrame(toBase64(frame), "scheduled", sceneOf(pick.screen, design, lookTag(style, face)));
          settled = result.ok && (result.outcome === "queued" || result.outcome === "duplicate");
        }
        if (settled) {
          sentDigest = sum;
          lastKey = key;
          if (pick.reason === "edition" && live.editionShownAt === null) live.editionShownAt = now;
        }
      }
      // The clothes of the stored picture are part of what it is: a look chosen now replaces it
      // right away instead of waiting out the hour, and the hourly turn finds nothing to change.
      const sleepPref = `${prefs.sleep}|${prefs.city?.name ?? ""}|${sleepLook}|${stylePrefs(prefs).face}`;
      if (now - sleepAt >= SLEEP_FRAME_MS || sleepPref !== lastSleepPref || (prefs.sleep === "off") !== !state.sleep_frame) {
        sleepAt = now;
        lastSleepPref = sleepPref;
        if (prefs.sleep === "off") {
          if (state.sleep_frame) await setEInkSleepFrame(null);
          sleepDigest = null;
        } else {
          const { frame } = await renderScreen("sleep", prefs, now, 1, null, sleepLook);
          const sum = await digest(frame);
          if (sum !== sleepDigest || !state.sleep_frame) {
            const result = await setEInkSleepFrame(toBase64(frame));
            if (result.ok) sleepDigest = sum;
          }
        }
      }
    } catch (error) {
      // The backend may be restarting; a drawing bug would repeat every tick, so it is reported now and then.
      if (Date.now() - reportedAt >= REPORT_GAP_MS) {
        reportedAt = Date.now();
        recordUiDiagnostic("frontend", "eink_engine_failed", String(error).slice(0, 160));
      }
    } finally {
      running = false;
      if (alive) {
        clearTimeout(timer);
        // A screenshot or an achievement that arrived during this tick still gets its quick turn.
        timer = setTimeout(() => void tick(), soonPending ? 1500 : TICK_MS);
        soonPending = false;
      }
    }
  };

  const soon = () => {
    if (running) {
      soonPending = true;
      return;
    }
    clearTimeout(timer);
    timer = setTimeout(() => void tick(), 1500);
  };
  wake = () => {
    lastKey = "";
    soon();
  };
  const input = () => { live.lastInputAt = Date.now(); };

  const sessions = steam().SteamClient?.GameSessions;
  register(sessions, "RegisterForScreenshotNotification", () => { live.screenshotAt = Date.now(); soon(); });
  register(sessions, "RegisterForAchievementNotification", (notification) => {
    // Progress updates arrive here too; only an unlock counts.
    const achievement = (notification as { achievement?: { bAchieved?: boolean } } | undefined)?.achievement;
    if (!achievement || achievement.bAchieved === false) return;
    live.achievementAt = Date.now();
    soon();
  });
  register(sessions, "RegisterForAppLifetimeNotifications", () => { trackGame(Date.now()); soon(); });
  register(steam().SteamClient?.Input, "RegisterForControllerInputMessages", input);
  // Back from sleep: put the page up again now rather than at the next tick.
  register(steam().SteamClient?.User, "RegisterForResumeSuspendedGamesProgress", () => { live.lastInputAt = Date.now(); wake?.(); });
  // Keyboard and mouse land in Steam's main window, not in the plugin's context.
  const windows = [window, steam().SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow]
    .filter((w, i, all): w is Window => !!w && all.indexOf(w) === i);
  const events = ["keydown", "pointerdown", "wheel"] as const;
  windows.forEach((w) => events.forEach((name) => w.addEventListener(name, input, { passive: true, capture: true })));

  timer = setTimeout(() => void tick(), 5000);
  return () => {
    alive = false;
    wake = null;
    clearTimeout(timer);
    windows.forEach((w) => events.forEach((name) => w.removeEventListener(name, input, { capture: true })));
    registrations.forEach((registration) => {
      try {
        registration.unregister?.();
      } catch { /* already gone */ }
    });
  };
}

export type { EInkScreen };
