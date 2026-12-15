// Runs at plugin scope on the Steam Machine: listens to Steam, asks the director what the e-ink
// faceplate should show, draws it only when its content changed and sends it only when the picture
// differs from the one on the panel. Also keeps the sleep picture current.

import {
  getEInkState, getEInkWeather, pushEInkFrame, setEInkSleepFrame,
  type EInkBlock, type EInkDesign, type EInkKind, type EInkPrefs, type EInkScreen, type EInkState,
} from "../../api";
import { getCurrentLanguage, registerCatalog, translateForLang } from "../../i18n";
import { artCandidates } from "../../ambient/steam/librarySources";
import { ambientPlaying } from "../../ambient/ui/useAmbient";
import { designFonts, paintDesign } from "./composer";
import * as data from "./data";
import {
  chosenDesign, designGeneration, designRefreshS, designRevision, einkDesigns, photoSources, sceneOf,
} from "./designs";
import { choose, edition, rotationSlot, WEATHER_SCREENS, type DirectorPrefs, type Moment, type ScreenId } from "./director";
import { digest, pack, toBase64 } from "./frame";
import { createSurface, loadImage, surfaceBits } from "./render/surface";
import { inkFontsReady } from "./render/fonts";
import { leadGame, type InkContext, type Weather } from "./screens";
import { lookTag, paintPage, styleFonts, styleNeedsArt } from "./styles";
import { effectiveStyle, type StylePrefs } from "./styles/choose";
import type { PageId, StandbyFace, StyleId } from "./styles/types";
import { EINK_STRINGS } from "./strings";
import { writePrefs } from "./writes";
import { recordUiDiagnostic } from "../../system/uiDiagnostics";

registerCatalog(EINK_STRINGS);

const TICK_MS = 30_000;
// A page that does not change gets a look for the day, so Surprise never costs a refresh by itself.
const DAY_MS = 86_400_000;
const SLEEP_FRAME_MS = 60 * 60_000;
const ACHIEVEMENTS_TTL_MS = 5 * 60_000;
// Art candidates are tried in turn; together they never hold a tick longer than this.
const IMAGE_BUDGET_MS = 3000;
const REPORT_GAP_MS = 10 * 60_000;
// The backend may still be starting when the plugin loads: ask again until it answers, each
// question bounded so one that never comes back does not leave the engine waiting for ever.
const BEGIN_RETRY_MS = 3000;
const BEGIN_TIMEOUT_MS = 15_000;
const BEGIN_MAX_MS = 60_000;
// A tick that is still going after this is given up on: an RPC or a fetch can hang for ever.
const TICK_TIMEOUT_MS = 60_000;
// The same for a page the user asked for: the engine waits for it, so it cannot wait for ever.
const SHOW_TIMEOUT_MS = 30_000;
// How many turns a page gets to wait for what it is missing before it goes up without it.
const INCOMPLETE_TRIES = 3;
// With nobody around for this long, the panel is left holding a page that does not go stale.
const REST_S = 15 * 60;
/** Pages that are wrong a few minutes later, so the panel must not be left holding one. */
const EXPIRING: readonly ScreenId[] = ["clock", "weather", "dashboard", "notebook"];
// A design of the user's own is one of those when its pieces ask to be drawn again this often.
const EXPIRING_S = 300;
// Steam warns ~60 ms before sleeping and logind waits 5 s at most, less than a connection and a
// send take, so the sleep picture goes up this long before Steam's own idle suspend.
const PRESLEEP_S = 120;

/** Whether anything is sounding or playing in Steam's windows: somebody is there after all. */
function mediaPlaying(windows: readonly Window[]): boolean {
  return windows.some((w) => {
    try {
      return [...w.document.querySelectorAll<HTMLMediaElement>("audio,video")]
        .some((element) => !element.paused && !element.ended && element.readyState > 2);
    } catch {
      return false;
    }
  });
}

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
/**
 * Bumped whenever what is on the panel changes from outside a tick: the user showing a page, a wake,
 * or a tick that took so long it was given up on. A tick that started before the bump drops what it
 * drew instead of sending a page that is already out of date and claiming the panel holds it.
 */
let generation = 0;
/** How many pages the user asked for are on their way: nothing automatic goes out over them. */
let userPush = 0;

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
function stylePrefs(prefs: EInkPrefs): StylePrefs & { face: StandbyFace } {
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
  // A page with nothing to say waits out of the rotation and cannot stay pinned.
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
  // A design asks only for what its pieces show: walking a big library is not free on Steam's thread.
  const page = screen === "composer" ? design ?? chosenDesign(await einkDesigns(now), prefs) : null;
  const pieces = new Set((page?.blocks ?? []).map((block) => block.type));
  const uses = (...types: EInkBlock["type"][]) => types.some((type) => pieces.has(type));
  const wants = (...types: EInkBlock["type"][]) => !page || uses(...types);
  const recent = wants("cover", "title", "stats", "fortnight") ? data.recentGames(6, now) : [];
  const lastGame = recent.find((g) => g.appid !== live.game?.appid) ?? recent[0] ?? null;
  const shown = live.game?.appid ?? lastGame?.appid;
  const sources = photoSources(page);
  const [weather, news, achievements, latest, rotating] = await Promise.all([
    (needs(...WEATHER_SCREENS) || uses("weather")) && prefs.city ? getEInkWeather().catch(() => null) : null,
    needs("newspaper") ? data.news(recent.slice(0, 4), now) : { items: [], missing: 0 },
    needs("game", "achievements") || uses("stats") ? achievementsFor(shown, now) : null,
    needs("notebook") || sources.has("last") ? data.lastScreenshot() : null,
    needs("photos") || sources.has("rotate") ? pickPhoto(now, prefs) : null,
  ]);
  // Each piece shows the picture its own source points at, even with both kinds on the same page.
  const screenshot = needs("photos") ? rotating : latest ?? rotating;
  const lost = needs("forgotten") || uses("forgotten") ? data.forgottenGame(now) : null;
  const unlocked = live.achievementAt && now - live.achievementAt < 10 * 60_000 ? achievements?.recent[0] ?? null : null;
  const images: InkContext["images"] = {};
  // What the page asked for and did not get: it is drawn all the same, and drawn again next turn.
  const missing: string[] = news.missing ? ["news"] : [];
  if ((needs("game") || uses("cover")) && shown) {
    images.cover = await firstImage(artCandidates(shown, "portrait").map((c) => c.url));
    if (!images.cover) missing.push("cover");
  }
  if (lost) {
    const hero = await firstImage(artCandidates(lost.appid, "hero").map((c) => c.url));
    const art = hero ?? await firstImage(artCandidates(lost.appid, "header").map((c) => c.url));
    // On a design the game of the day has its own slot: the cover beside it is the game being played.
    if (page) images.forgotten = art;
    else if (hero) images.hero = hero;
    else images.cover = art;
  }
  // The headline is about the game of the fortnight, so the picture behind it is that game's.
  if (needs("newspaper") && styleNeedsArt(look, "newspaper")) {
    const lead = leadGame(recent);
    if (lead) {
      images.hero = await firstImage(artCandidates(lead.appid, "hero").map((c) => c.url))
        ?? await firstImage(artCandidates(lead.appid, "header").map((c) => c.url));
      if (!images.hero) missing.push("hero");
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
    // The forecast on its way, the news that did not answer, the art that did not decode: the page
    // is drawn without them, and drawn again next turn rather than left like this on the panel.
    complete: !(weather && !weather.reading && weather.pending) && !missing.length,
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
    news: news.items,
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
  // Only the faces this page writes with are decoded; a canvas does not wait for a web font. A page
  // drawn in the fallback type is not the page: it is drawn again rather than sent like that.
  const fonts = await inkFontsReady(page === "composer" ? designFonts(context.design) : styleFonts(context.style, context.face));
  const surface = createSurface(document, scale);
  if (page === "composer") paintDesign(surface, context);
  else paintPage(surface, context, page);
  const bits = surfaceBits(surface);
  // The caller names the frame after what was drawn, to tell one design, and one look, from another.
  return {
    bits,
    frame: scale === 1 ? pack(bits) : new Uint8Array(0),
    complete: context.complete && fonts,
    design: context.design,
    style: context.style,
    face: context.face,
  };
}

/** Forgets what the engine believes is on the panel, so the next tick draws the page again. */
export function repaintEInk(): void {
  generation += 1;
  wake?.();
}

/** Draws a screen now and sends it as the user's choice; resolves to the backend's outcome. */
export async function showOnPanel(screen: ScreenId, prefs: EInkPrefs, kind: EInkKind = "user",
  design: EInkDesign | null = null, style?: StyleId): Promise<string> {
  generation += 1;
  userPush += 1;
  let waiting = true;
  /** The engine is held back while this is on its way, so it is let go of exactly once. */
  const done = () => {
    if (!waiting) return false;
    waiting = false;
    userPush -= 1;
    generation += 1;
    wake?.();
    return true;
  };
  let bound: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<null>((resolve) => { bound = setTimeout(() => resolve(null), SHOW_TIMEOUT_MS); });
  const sending = (async () => {
    const page = await renderScreen(screen, prefs, Date.now(), 1, design, style);
    if (!waiting) return null;
    const result = await pushEInkFrame(toBase64(page.frame), kind, sceneOf(screen, page.design, lookTag(page.style, page.face)));
    return { page, result };
  })();
  // A render or a call that never answers would hold the engine back for ever: it is given up on,
  // and what it has to say when it finally speaks is no longer listened to.
  sending.catch(() => undefined);
  try {
    const sent = await Promise.race([sending, timeout]);
    if (sent === null || !waiting) return "failed";
    // The pick holds for a rotation slot, in the look it was shown in, whatever the panel is set to:
    // a page pinned, or a game running, must not take the panel back a second later.
    live.manual = { screen, until: Date.now() + prefs.rotate_minutes * 60_000, style: sent.page.style };
    return sent.result.ok ? sent.result.outcome : "failed";
  } finally {
    clearTimeout(bound);
    done();
  }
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
  // The windows whose keyboard, pointer and wheel say somebody is there, and what is sounding in them.
  const events = ["keydown", "pointerdown", "wheel"] as const;
  let windows: Window[] = [];
  let soonPending = false;
  let reportedAt = 0;
  /** How many turns in a row a page has been drawn without everything it is made of. */
  let waiting: { of: string; tries: number } | null = null;
  // Whose turn it is. A turn that was given up on keeps running, but it no longer owns anything:
  // it cannot hand the turn on to a third one, and it cannot touch the panel.
  let turn = 0;
  let turnId = 0;
  const watchdogs = new Set<ReturnType<typeof setTimeout>>();

  /** Lines up the next turn. Only the turn that still owns this one may do it. */
  const hand = (id: number) => {
    if (turn !== id) return;
    turn = 0;
    running = false;
    if (!alive) return;
    clearTimeout(timer);
    // A screenshot or an achievement that arrived during this turn still gets its quick turn.
    timer = setTimeout(() => void tick(), soonPending ? 1500 : TICK_MS);
    soonPending = false;
  };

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
    const id = ++turnId;
    turn = id;
    const mark = generation;
    /**
     * Whether this turn still speaks for the panel: it may have been given up on, overtaken, or a
     * page the user asked for may be on its way, which is theirs and not to be drawn over.
     */
    const mine = () => alive && turn === id && generation === mark && userPush === 0;
    // One await that never answers would stop the engine for good: the turn is given up on and the
    // next one runs, while the generation makes sure the lost one can no longer touch the panel.
    const watchdog = setTimeout(() => {
      watchdogs.delete(watchdog);
      if (!alive || turn !== id) return;
      generation += 1;
      hand(id);
      recordUiDiagnostic("frontend", "eink_engine_stuck", `tick over ${TICK_TIMEOUT_MS} ms`);
    }, TICK_TIMEOUT_MS);
    watchdogs.add(watchdog);
    try {
      const state: EInkState = await getEInkState();
      // An answer this turn is no longer owed cannot close the engine down: a turn that was given
      // up on may come back long after, with a backend that was restarting when it was asked.
      if (!mine()) return;
      if (!state.supported) {
        alive = false;
        // Nothing to listen to on a machine that turned out not to have a faceplate.
        forget();
        return;
      }
      const prefs = state.prefs;
      const now = Date.now();
      trackGame(now);
      // Nothing goes to a panel until the user has shown something on it once.
      const active = prefs.enabled && state.remembered;
      if (!active) {
        if (state.sleep_frame && mine()) await setEInkSleepFrame(null);
        if (mine()) sleepDigest = null;
        return;
      }
      if (state.official_active) return;
      // Walking the whole library is only worth it for a panel that is being used; the tree is
      // planted the first time it is, so it does not start growing while the plate sits in its box.
      if (prefs.bonsai.base_minutes === null) {
        const libraryMinutes = data.totalMinutes();
        // Planted once the library has loaded: a base of zero would grow the tree all at once.
        if (libraryMinutes > 0) void writePrefs({ bonsai: { base_minutes: libraryMinutes } }).catch(() => undefined);
      }
      // Somebody else changed the panel (the sleep picture, the vendor app): put the page back.
      if (sentDigest && !state.pending && state.shown !== sentDigest) lastKey = "";
      const date = new Date(now);
      const editionKey = `${date.toDateString()}-${edition(date.getHours())}`;
      if (live.editionKey !== editionKey) {
        live.editionKey = editionKey;
        live.editionShownAt = null;
      }
      const suspendS = idleSuspendSeconds();
      const idleS = (now - live.lastInputAt) / 1000;
      const chosen = chosenDesign(await einkDesigns(now), prefs);
      if (!mine()) return;
      // The design the user put up by hand may have been thrown away since.
      if (live.manual?.screen === "composer" && !chosen) live.manual = null;
      /**
       * Somebody is there after all: a game, music or a video playing, or a page they asked for
       * that still has its turn. Both the picture for the night and the rest that puts it up early
       * ask the same question, so neither takes the panel from under them.
       */
      const busy = !!live.game || mediaPlaying(windows) || ambientPlaying()
        || !!(live.manual && now < live.manual.until);
      // The picture for the night goes up in the minutes around Steam's own idle suspend. If the
      // machine does not sleep after all (a download, music), the window closes and the page comes
      // back rather than the panel keeping the tree all evening.
      const nearSleep = suspendS > 0 && prefs.sleep !== "off" && !busy
        && idleS >= suspendS - PRESLEEP_S && idleS <= suspendS + PRESLEEP_S;
      // Nobody is around: a page that goes stale (a clock, the weather, a design with an hour on
      // it) must not be what the panel is left holding, since a suspend from here rarely has time
      // to replace it. Measured on a Steam Machine: a send over an open link takes ~3 s, which fits
      // logind's 5 s, but finding and connecting to the panel first takes 4.7 to 7.9 s, which does
      // not.
      // A page the user pinned by hand is their choice, stale or not: a machine on a desk showing
      // the time is a clock, and a machine that never sleeps by itself is never about to.
      const pinned = prefs.mode !== "auto"
        && (prefs.mode === "composer" ? designRefreshS(chosen) <= EXPIRING_S : EXPIRING.includes(prefs.mode));
      const resting = !busy && prefs.sleep !== "off" && suspendS > 0 && !pinned && idleS >= REST_S;
      const asked = choose(directorPrefs(prefs, chosen), moment(now));
      const stale = asked.screen === "composer" ? designRefreshS(chosen) <= EXPIRING_S : EXPIRING.includes(asked.screen);
      const pick = nearSleep || (resting && stale)
        ? { screen: "sleep" as const, reason: "presleep", refreshS: 3600 }
        : asked;
      const slot = Math.floor(now / (pick.refreshS * 1000));
      // The look is part of what is drawn, so it joins the key; so does the generation, or a design
      // saved while this frame was drawn would never be shown.
      const sleepLook = styleFor("sleep", prefs, now);
      const look = pick.reason === "presleep" ? sleepLook
        : pick.reason === "manual" && live.manual ? live.manual.style
          : styleFor(pick.screen, prefs, now, pick.reason === "rotation");
      const key = [pick.screen, pick.reason, slot, look, live.game?.appid, live.screenshotAt, live.achievementAt,
        designGeneration(), JSON.stringify(prefs)].join("|");
      if (key !== lastKey) {
        const { frame, complete, design, style, face } = await renderScreen(pick.screen, prefs, now, 1, null, look);
        // A turn that was overtaken or given up on leaves no trace: not on the panel, and not in
        // what the engine remembers about it either.
        if (!mine()) return;
        // A page drawn without its weather, its news or the face it writes with is drawn again next
        // turn instead of being frozen on the panel until the slot turns; a source that never
        // answers still gets its page up after a few tries. The count belongs to the page being
        // drawn, not to the engine: the clock turning its minute must not start it over.
        const of = [pick.screen, look, design ? designRevision(design) : "", live.game?.appid ?? "",
          prefs.city?.name ?? "", prefs.sleep, stylePrefs(prefs).face].join("|");
        if (complete) waiting = null;
        else {
          waiting = waiting?.of === of ? { of, tries: waiting.tries + 1 } : { of, tries: 1 };
          if (waiting.tries <= INCOMPLETE_TRIES) return;
        }
        const sum = await digest(frame);
        if (!mine()) return;
        let settled = sum === state.shown;
        if (!settled) {
          const result = await pushEInkFrame(toBase64(frame), "scheduled", sceneOf(pick.screen, design, lookTag(style, face)));
          // A page the user showed, or a wake, landed while this one was on its way: what went up
          // is theirs. This turn claims nothing, and goes no further: the picture for the night it
          // was about to store is theirs to choose too.
          if (!mine()) return;
          settled = result.ok && (result.outcome === "queued" || result.outcome === "duplicate");
        }
        if (settled) {
          sentDigest = sum;
          lastKey = key;
          if (pick.reason === "edition" && live.editionShownAt === null) live.editionShownAt = now;
        }
      }
      // The look is part of the stored picture: choosing another replaces it without waiting the hour.
      const sleepPref = `${prefs.sleep}|${prefs.city?.name ?? ""}|${sleepLook}|${stylePrefs(prefs).face}`;
      if (now - sleepAt >= SLEEP_FRAME_MS || sleepPref !== lastSleepPref || (prefs.sleep === "off") !== !state.sleep_frame) {
        // What was stored is only written down once it is stored, so a turn that was given up on
        // halfway does not leave the engine believing the panel has a picture for the night.
        const kept = () => { sleepAt = now; lastSleepPref = sleepPref; };
        if (prefs.sleep === "off") {
          if (state.sleep_frame) {
            const cleared = await setEInkSleepFrame(null);
            if (!mine() || !cleared.ok) return;
          }
          sleepDigest = null;
          kept();
        } else {
          const { frame } = await renderScreen("sleep", prefs, now, 1, null, sleepLook);
          if (!mine()) return;
          const sum = await digest(frame);
          if (!mine()) return;
          if (sum === sleepDigest && state.sleep_frame) {
            kept();
          } else {
            const result = await setEInkSleepFrame(toBase64(frame));
            if (!mine() || !result.ok) return;
            sleepDigest = sum;
            kept();
          }
        }
      }
    } catch (error) {
      // A failure that repeats every tick is reported now and then, not on each one.
      if (Date.now() - reportedAt >= REPORT_GAP_MS) {
        reportedAt = Date.now();
        recordUiDiagnostic("frontend", "eink_engine_failed", String(error).slice(0, 160));
      }
    } finally {
      clearTimeout(watchdog);
      watchdogs.delete(watchdog);
      hand(id);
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

  /** Everything the engine listens to. Only a machine that can have a faceplate hears any of it. */
  const listen = () => {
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
    windows = [window, steam().SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow]
      .filter((w, i, all): w is Window => !!w && all.indexOf(w) === i);
    windows.forEach((w) => events.forEach((name) => w.addEventListener(name, input, { passive: true, capture: true })));
  };

  const forget = () => {
    windows.forEach((w) => events.forEach((name) => w.removeEventListener(name, input, { capture: true })));
    windows = [];
    registrations.forEach((registration) => {
      try {
        registration.unregister?.();
      } catch { /* already gone */ }
    });
    registrations.length = 0;
  };

  /**
   * The engine listens to nothing until the backend says this machine can have a faceplate. The
   * answer may take a while, or never come: each question is given a bound of its own and asked
   * again, further apart each time, for as long as the section is loaded.
   */
  const begin = (wait: number) => {
    let asking = true;
    const bound = setTimeout(() => {
      if (!asking || !alive) return;
      asking = false;
      watchdogs.delete(bound);
      again();
    }, BEGIN_TIMEOUT_MS);
    watchdogs.add(bound);
    // A question that timed out and one that failed are the same thing: wait, then ask again,
    // waiting longer each time so a backend that is not coming back is not asked every second.
    const again = () => { timer = setTimeout(() => begin(Math.min(wait * 2, BEGIN_MAX_MS)), wait); };
    const settle = () => {
      asking = false;
      clearTimeout(bound);
      watchdogs.delete(bound);
    };
    void getEInkState().then((state) => {
      if (!asking || !alive) return;
      settle();
      if (!state?.supported) {
        alive = false;
        return;
      }
      listen();
      timer = setTimeout(() => void tick(), 5000);
    }).catch(() => {
      if (!asking || !alive) return;
      settle();
      again();
    });
  };
  begin(BEGIN_RETRY_MS);

  return () => {
    alive = false;
    wake = null;
    clearTimeout(timer);
    // A watchdog of this engine must not outlive it: it would count out a turn of the next one.
    watchdogs.forEach((pending) => clearTimeout(pending));
    watchdogs.clear();
    forget();
  };
}

export type { EInkScreen };
