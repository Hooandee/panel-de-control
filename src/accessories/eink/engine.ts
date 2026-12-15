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
  screenOfScene,
} from "./designs";
import {
  edition, plan, rotationSlot, SCREENS, WEATHER_SCREENS,
  type DirectorPrefs, type Moment, type Plan, type ScreenId,
} from "./director";
import { digest, pack, toBase64 } from "./frame";
import { createSurface, loadImage, surfaceBits } from "./render/surface";
import { inkFontsReady } from "./render/fonts";
import { leadGame, type InkContext, type Weather } from "./screens";
import { lookTag, paintPage, styleFonts, styleNeedsArt } from "./styles";
import { effectiveStyle, type StylePrefs } from "./styles/choose";
import { STYLE_IDS, type PageId, type StandbyFace, type StyleId } from "./styles/types";
import { EINK_STRINGS } from "./strings";
import { writePrefs } from "./state";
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
// The backend may still be starting when the plugin loads; each question is bounded.
const BEGIN_RETRY_MS = 3000;
const BEGIN_TIMEOUT_MS = 15_000;
const BEGIN_MAX_MS = 60_000;
// A job still going after this is given up on: an RPC or a fetch can hang for ever.
const TICK_TIMEOUT_MS = 60_000;
const SHOW_TIMEOUT_MS = 30_000;
// A turn asked for by something that just happened: a screenshot, an achievement, a page shown.
const SOON_MS = 1500;
// Steam is still settling when the plugin loads.
const FIRST_TURN_MS = 5000;
// How many turns a page gets to wait for what it is missing before it goes up without it, and how
// long it then waits before being drawn again in case what was missing has arrived.
const INCOMPLETE_TRIES = 3;
const INCOMPLETE_RETRY_MS = 5 * 60_000;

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
 * One job touches the panel at a time. A page the user asks for cancels the turn being drawn; a
 * turn waits while one of theirs is on its way. Every job is given up on if it takes too long, so
 * one call that never answers cannot stop the engine: from then on `signal.aborted` is what tells
 * the job it no longer speaks for the panel.
 */
let job: { abort: AbortController; done: Promise<void>; user: boolean } | null = null;
/** How many pages the user has asked for: an older one no longer speaks for them. */
let shows = 0;

function run(work: (signal: AbortSignal) => Promise<void>, timeoutMs: number,
  { user = false, preempt = false } = {}): Promise<void> {
  if (job && !preempt) return job.done;
  job?.abort.abort();
  const abort = new AbortController();
  let settle = () => undefined as void;
  const mine = { abort, user, done: new Promise<void>((resolve) => { settle = resolve; }) };
  // A job that is given up on frees the panel at once; whatever it is still waiting for is lost.
  const free = () => {
    if (job === mine) job = null;
    settle();
  };
  const bound = setTimeout(() => {
    abort.abort();
    free();
  }, timeoutMs);
  job = mine;
  void work(abort.signal).catch(() => undefined).finally(() => {
    clearTimeout(bound);
    free();
  });
  return mine.done;
}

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
  // What the page asked for and did not get.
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
    // Drawn without what did not arrive, and drawn again next turn rather than left like this.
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
  // A canvas does not wait for a web font, and a page in the fallback type is not the page.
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
  // A page the user is showing is not the engine's to cancel.
  if (!job?.user) job?.abort.abort();
  wake?.();
}

/** Draws a screen now and sends it as the user's choice; resolves to the backend's outcome. */
export async function showOnPanel(screen: ScreenId, prefs: EInkPrefs, kind: EInkKind = "user",
  design: EInkDesign | null = null, style?: StyleId): Promise<string> {
  const mine = ++shows;
  let outcome = "failed";
  await run(async (signal) => {
    const page = await renderScreen(screen, prefs, Date.now(), 1, design, style);
    if (signal.aborted) return;
    const result = await pushEInkFrame(toBase64(page.frame), kind, sceneOf(screen, page.design, lookTag(page.style, page.face)));
    // A frame the backend took is on the panel even if this job was given up on waiting for the
    // answer; only a newer page of theirs speaks for them instead.
    if (!result.ok || shows !== mine) return;
    // Theirs for a rotation slot, in the look they saw, whatever the panel is otherwise set to.
    live.manual = { screen, until: Date.now() + prefs.rotate_minutes * 60_000, style: page.style };
    outcome = result.outcome;
  }, SHOW_TIMEOUT_MS, { user: true, preempt: true });
  wake?.();
  return outcome;
}

/** The page the user last put up by hand, read back from what the backend remembers of it. */
export function manualFrom(push: EInkState["last_push"], rotateMinutes: number, now: number): Live["manual"] {
  if (!push?.ok || push.kind !== "user" || !push.scene) return null;
  const screen = screenOfScene(push.scene) as ScreenId;
  const style = push.scene.split("@")[1]?.split("-")[0] as StyleId | undefined;
  const until = push.at * 1000 + rotateMinutes * 60_000;
  if (now >= until || !SCREENS.includes(screen) || !style || !STYLE_IDS.includes(style)) return null;
  return { screen, until, style };
}

export function startEInkEngine(): () => void {
  let alive = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let lastKey = "";
  let sleepAt = 0;
  let sleepDigest: string | null = null;
  let sentDigest: string | null = null;
  let lastSleepPref = "";
  const registrations: Loose[] = [];
  // The windows whose keyboard, pointer and wheel say somebody is there, and what is sounding in them.
  const events = ["keydown", "pointerdown", "wheel"] as const;
  let windows: Window[] = [];
  let soon = false;
  let reportedAt = 0;
  /** A page drawn without everything it is made of: how often it has been, and when to try again. */
  let waiting: { of: string; tries: number; nextAt: number } | null = null;
  let restored = false;

  const schedule = (ms: number, what: () => void = () => void cycle()) => {
    clearTimeout(timer);
    if (alive) timer = setTimeout(what, ms);
  };

  const cycle = async () => {
    if (!alive) return;
    await run(tick, TICK_TIMEOUT_MS);
    schedule(soon ? SOON_MS : TICK_MS);
    soon = false;
  };

  const register = (target: Record<string, (cb: (...args: unknown[]) => void) => Loose> | undefined, name: string,
    cb: (...args: unknown[]) => void) => {
    try {
      const registration = target?.[name]?.(cb);
      if (registration) registrations.push(registration);
    } catch { /* not on this client */ }
  };

  type Mine = () => boolean;

  /**
   * Draws the page and sends it, unless the panel already holds it. A page that was drawn without
   * everything it is made of waits a few turns for what is missing, counted per page so a clock
   * turning its minute does not start the count over, and goes up as it is after that.
   */
  const draw = async (state: EInkState, prefs: EInkPrefs, now: number, pick: Plan, look: StyleId,
    key: string, mine: Mine): Promise<boolean> => {
    const { frame, complete, design, style, face } = await renderScreen(pick.screen, prefs, now, 1, null, look);
    if (!mine()) return false;
    const of = [pick.screen, look, design ? designRevision(design) : "", live.game?.appid ?? "",
      prefs.city?.name ?? "", prefs.sleep, stylePrefs(prefs).face].join("|");
    if (complete) waiting = null;
    else {
      const tries = waiting?.of === of ? waiting.tries + 1 : 1;
      waiting = { of, tries, nextAt: tries <= INCOMPLETE_TRIES ? 0 : now + INCOMPLETE_RETRY_MS };
      if (tries <= INCOMPLETE_TRIES) return false;
    }
    const sum = await digest(frame);
    if (!mine()) return false;
    let settled = sum === state.shown;
    if (!settled) {
      const result = await pushEInkFrame(toBase64(frame), "scheduled", sceneOf(pick.screen, design, lookTag(style, face)));
      // A page the user showed landed meanwhile: the panel, and the night's picture, are theirs.
      if (!mine()) return false;
      settled = result.ok && (result.outcome === "queued" || result.outcome === "duplicate");
    }
    if (settled) {
      sentDigest = sum;
      // A page that went up short of what it is made of is not settled: it is drawn again later,
      // and only sent if the picture changed, instead of standing until its slot turns.
      if (complete) lastKey = key;
      if (pick.reason === "edition" && live.editionShownAt === null) live.editionShownAt = now;
    }
    return true;
  };

  /** Keeps the picture the panel is left with when the machine sleeps, redrawn when it would differ. */
  const keepSleepFrame = async (state: EInkState, prefs: EInkPrefs, now: number, look: StyleId,
    mine: Mine): Promise<boolean> => {
    const want = `${prefs.sleep}|${prefs.city?.name ?? ""}|${look}|${stylePrefs(prefs).face}`;
    if (now - sleepAt < SLEEP_FRAME_MS && want === lastSleepPref && (prefs.sleep === "off") === !state.sleep_frame) return true;
    // What is stored is only written down once it is stored.
    const kept = () => { sleepAt = now; lastSleepPref = want; return true; };
    if (prefs.sleep === "off") {
      if (state.sleep_frame) {
        const cleared = await setEInkSleepFrame(null);
        if (!mine() || !cleared.ok) return false;
      }
      sleepDigest = null;
      return kept();
    }
    const { frame } = await renderScreen("sleep", prefs, now, 1, null, look);
    if (!mine()) return false;
    const sum = await digest(frame);
    if (!mine()) return false;
    if (sum === sleepDigest && state.sleep_frame) return kept();
    const result = await setEInkSleepFrame(toBase64(frame));
    if (!mine() || !result.ok) return false;
    sleepDigest = sum;
    return kept();
  };

  const tick = async (signal: AbortSignal) => {
    /** Whether this turn still speaks for the panel: another job may have taken it over. */
    const mine = () => alive && !signal.aborted;
    try {
      const state: EInkState = await getEInkState();
      // An answer no longer owed cannot close the engine down: it may be minutes out of date.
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
      // The tree is planted the first time the panel is used, once the library has loaded: a base
      // of zero would grow it all at once.
      if (prefs.bonsai.base_minutes === null) {
        const libraryMinutes = data.totalMinutes();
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
      // The page the user put up by hand outlives a reload of the plugin: the panel is holding it.
      if (!restored) {
        restored = true;
        live.manual ??= manualFrom(state.last_push, prefs.rotate_minutes, now);
      }
      // The design the user put up by hand may have been thrown away since.
      if (live.manual?.screen === "composer" && !chosen) live.manual = null;
      // Somebody is there: a game, something playing, or a page they asked for that has its turn.
      const busy = !!live.game || mediaPlaying(windows) || ambientPlaying()
        || !!(live.manual && now < live.manual.until);
      const pick = plan(directorPrefs(prefs, chosen), moment(now),
        { idleS, suspendS, busy, sleeps: prefs.sleep !== "off" });
      const slot = Math.floor(now / (pick.refreshS * 1000));
      // The look is part of what is drawn, so it joins the key; so does the generation, or a design
      // saved while this frame was drawn would never be shown.
      const sleepLook = styleFor("sleep", prefs, now);
      const look = pick.reason === "presleep" ? sleepLook
        : pick.reason === "manual" && live.manual ? live.manual.style
          : styleFor(pick.screen, prefs, now, pick.reason === "rotation");
      const key = [pick.screen, pick.reason, slot, look, live.game?.appid, live.screenshotAt, live.achievementAt,
        designGeneration(), JSON.stringify(prefs)].join("|");
      const holdOff = !!waiting && now < waiting.nextAt;
      if (key !== lastKey && !holdOff && !await draw(state, prefs, now, pick, look, key, mine)) return;
      if (!await keepSleepFrame(state, prefs, now, sleepLook, mine)) return;
    } catch (error) {
      // A failure that repeats every tick is reported now and then, not on each one.
      if (Date.now() - reportedAt >= REPORT_GAP_MS) {
        reportedAt = Date.now();
        recordUiDiagnostic("frontend", "eink_engine_failed", String(error).slice(0, 160));
      }
    }
  };

  /** Asks for a turn right away: during one, the turn after it. */
  const sooner = () => {
    if (job) soon = true;
    else schedule(SOON_MS);
  };
  wake = () => {
    lastKey = "";
    sooner();
  };
  const input = () => { live.lastInputAt = Date.now(); };

  /** Everything the engine listens to. Only a machine that can have a faceplate hears any of it. */
  const listen = () => {
    const sessions = steam().SteamClient?.GameSessions;
    register(sessions, "RegisterForScreenshotNotification", () => { live.screenshotAt = Date.now(); sooner(); });
    register(sessions, "RegisterForAchievementNotification", (notification) => {
      // Progress updates arrive here too; only an unlock counts.
      const achievement = (notification as { achievement?: { bAchieved?: boolean } } | undefined)?.achievement;
      if (!achievement || achievement.bAchieved === false) return;
      live.achievementAt = Date.now();
      sooner();
    });
    register(sessions, "RegisterForAppLifetimeNotifications", () => { trackGame(Date.now()); sooner(); });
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
    // A question that timed out and one that failed are the same thing: wait, then ask again,
    // waiting longer each time so a backend that is not coming back is not asked every second.
    const again = () => {
      asking = false;
      clearTimeout(bound);
      schedule(wait, () => begin(Math.min(wait * 2, BEGIN_MAX_MS)));
    };
    const bound = setTimeout(() => { if (asking && alive) again(); }, BEGIN_TIMEOUT_MS);
    void getEInkState().then((state) => {
      if (!asking || !alive) return;
      asking = false;
      clearTimeout(bound);
      if (!state?.supported) {
        alive = false;
        return;
      }
      listen();
      schedule(FIRST_TURN_MS);
    }).catch(() => { if (asking && alive) again(); });
  };
  begin(BEGIN_RETRY_MS);

  return () => {
    alive = false;
    wake = null;
    clearTimeout(timer);
    job?.abort.abort();
    forget();
  };
}

export type { EInkScreen };
