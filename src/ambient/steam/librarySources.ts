interface Overview {
  installed?: boolean;
  appid?: number;
  app_type?: number;
  local_per_client_data?: { installed?: boolean };
  display_name?: string;
  rt_last_time_played?: number;
}

const APP_TYPE_GAME = 1;
const MAX_GAMES = 60;

export function soundtrackGames() {
  try {
    const store = (globalThis as unknown as { collectionStore?: { allAppsCollection?: { allApps?: Overview[] } } }).collectionStore;
    return (store?.allAppsCollection?.allApps ?? []).flatMap((app) => {
      const shortcut = app.app_type === 1073741824;
      if ((!shortcut && app.app_type !== APP_TYPE_GAME && app.app_type !== 8) || !app.appid || !app.display_name?.trim()) return [];
      return [{ id: String(app.appid >>> 0), name: app.display_name.trim(), last: app.rt_last_time_played ?? 0,
        installed: shortcut || (app.local_per_client_data?.installed ?? app.installed ?? false) }];
    }).sort((a, b) => b.last - a.last);
  } catch {
    return [];
  }
}

/** Installed Steam games whose hero art Steam already caches locally (no network, no fan-art). */
export function installedGameAppIds(): number[] {
  try {
    const store = (globalThis as unknown as { collectionStore?: { allAppsCollection?: { allApps?: Overview[] } } }).collectionStore;
    const apps = store?.allAppsCollection?.allApps ?? [];
    return apps
      .filter((app) => typeof app.appid === "number" && app.app_type === APP_TYPE_GAME && app.local_per_client_data?.installed === true)
      .map((app) => app.appid as number)
      .slice(0, MAX_GAMES);
  } catch {
    return [];
  }
}

export interface InstalledGame { appid: number; name: string; lastPlayed: number }

/** Installed games, most recently played first, with the name Steam shows. */
export function installedGames(): InstalledGame[] {
  try {
    const store = (globalThis as unknown as { collectionStore?: { allAppsCollection?: { allApps?: Overview[] } } }).collectionStore;
    const apps = store?.allAppsCollection?.allApps ?? [];
    return apps
      .filter((app) => typeof app.appid === "number" && app.app_type === APP_TYPE_GAME && app.local_per_client_data?.installed === true)
      .map((app) => ({ appid: app.appid as number, name: app.display_name ?? "", lastPlayed: app.rt_last_time_played ?? 0 }))
      .sort((a, b) => b.lastPlayed - a.lastPlayed)
      .slice(0, MAX_GAMES);
  } catch {
    return [];
  }
}

/** The name Steam shows for a game, when its overview is known. */
export function gameName(appid: number | string): string {
  try {
    const store = (globalThis as unknown as { appStore?: { GetAppOverviewByAppID?(id: number): Overview | undefined } }).appStore;
    return store?.GetAppOverviewByAppID?.(Number(appid))?.display_name ?? "";
  } catch {
    return "";
  }
}

export function libraryHeroUrl(appid: number | string): string {
  return `https://steamloopback.host/assets/${appid}/library_hero.jpg`;
}

const LOOPBACK = "https://steamloopback.host";
const STORE_HASHED = /\/(?:apps|assets)\/(\d+)\/([0-9a-f]{40})\/([\w.-]+\.(?:jpe?g|png|webp))/;
const HASHED_FILENAME = /^([0-9a-f]{40})\/([\w.-]+\.(?:jpe?g|png|webp))$/i;

function loopbackArt(path: unknown): string | null {
  if (typeof path !== "string") return null;
  try {
    const url = new URL(path, LOOPBACK);
    return url.origin === LOOPBACK && /^\/(?:assets|customimages)\//.test(url.pathname) ? url.href : null;
  } catch { return null; }
}

export type HeroSource = "custom" | "hashed" | "plain";
export type ArtKind = "hero" | "logo" | "header" | "portrait";
export interface ArtCandidate { url: string; source: HeroSource }

interface KindSpec {
  plain: string[];
  custom: string;
  /** Overview field holding the hashed path ("<hash>/file.jpg"); only some kinds have one. */
  overviewFile?: string;
}

const KINDS: Record<ArtKind, KindSpec> = {
  hero: { plain: ["library_hero.jpg"], custom: "GetCustomHeroImageURLs" },
  logo: { plain: ["logo.png"], custom: "GetCustomLogoImageURLs" },
  header: { plain: ["header.jpg"], custom: "GetCustomLandcapeImageURLs", overviewFile: "header_filename" },
  portrait: {
    plain: ["library_600x900.jpg", "library_capsule.jpg"],
    custom: "GetCustomVerticalCapsuleURLs",
    overviewFile: "library_capsule_filename",
  },
};

type Store = Record<string, ((...args: unknown[]) => unknown) | undefined>;

function hashedFromStoreUrl(entry: unknown, id: number, spec: KindSpec): string | null {
  if (typeof entry !== "string") return null;
  const match = STORE_HASHED.exec(entry);
  if (!match || match[1] !== String(id) || !spec.plain.includes(match[3])) return null;
  return `${LOOPBACK}/assets/${id}/${match[2]}/${match[3]}`;
}

/**
 * Where Steam serves a game's art, best first: the user's custom art, the content-hashed path Steam's
 * stores report (the flat path 404s for most current store art), then the flat `/assets/` path.
 * Non-Steam shortcuts only have custom art. Steam versions can omit any of these stores.
 */
export function artCandidates(appid: number | string, kind: ArtKind): ArtCandidate[] {
  const id = Number(appid);
  const spec = KINDS[kind];
  const out: ArtCandidate[] = [];
  const add = (url: string | null, source: HeroSource) => {
    if (url && !out.some((c) => c.url === url)) out.push({ url, source });
  };
  try {
    const g = globalThis as unknown as {
      appStore?: Store & { GetAppOverviewByAppID?(id: number): Record<string, unknown> | undefined };
      appDetailsStore?: { GetHeroImagesForAppId?(id: number): { rgHeroImages?: unknown } | undefined; GetLogoImagesForAppId?(id: number): { rgLogoImages?: unknown } | undefined };
    };
    const overview = g.appStore?.GetAppOverviewByAppID?.(id);
    if (overview) {
      try {
        const custom = g.appStore?.[spec.custom]?.(overview);
        if (Array.isArray(custom)) for (const entry of custom) add(loopbackArt(entry), "custom");
      } catch { /* optional accessor */ }
    }
    const listed: unknown[] = [];
    try {
      if (kind === "hero") listed.push(...((g.appDetailsStore?.GetHeroImagesForAppId?.(id)?.rgHeroImages as unknown[] | undefined) ?? []));
      if (kind === "logo") listed.push(...((g.appDetailsStore?.GetLogoImagesForAppId?.(id)?.rgLogoImages as unknown[] | undefined) ?? []));
    } catch { /* details are unavailable until the game is opened */ }
    if (kind === "portrait") {
      for (const getter of ["GetCachedVerticalCapsuleURL", "GetVerticalCapsuleURLForApp"]) {
        try { listed.push(...[g.appStore?.[getter]?.(overview)].flat()); } catch { /* optional accessor */ }
      }
    }
    for (const entry of listed) add(hashedFromStoreUrl(entry, id, spec), "hashed");
    const file = spec.overviewFile ? overview?.[spec.overviewFile] : undefined;
    const named = typeof file === "string" ? HASHED_FILENAME.exec(file) : null;
    if (named) add(`${LOOPBACK}/assets/${id}/${named[1]}/${named[2]}`, "hashed");
  } catch { /* the flat path still serves older art */ }
  for (const file of spec.plain) add(`${LOOPBACK}/assets/${appid}/${file}`, "plain");
  return out;
}

/** The hero Steam itself shows for a game: the best of its candidates. */
export function gameHero(appid: number | string): { url: string; source: HeroSource } {
  return artCandidates(appid, "hero")[0];
}

const APP_ART = /\/(?:assets|customimages|clientassets\/libraryhero)\/(\d+)(?:[_/.p])/;

/** The game a piece of Steam art belongs to (store assets, or a non-Steam shortcut's custom art). */
export function selectedAppIdFromHero(src: string | null | undefined): string | null {
  const match = src ? APP_ART.exec(src) : null;
  return match ? match[1] : null;
}

/** Non-Steam shortcuts get ids from the top half of the 32-bit range; the store knows nothing about them. */
export function isStoreApp(appid: string): boolean {
  const id = Number(appid);
  return Number.isInteger(id) && id > 0 && id < 2 ** 31;
}

/** Older theme builds keep Steam's carousel mounted but do not publish their own selection. */
export function legacyThemeSelection(doc: Document | null) {
  const root = doc?.documentElement;
  if (!root) return;
  const xmb = root.hasAttribute("data-pdc-xmb-active");
  if (!xmb && !root.hasAttribute("data-pdc-bld-active")) return;
  const row = root.querySelector(xmb
    ? '[data-pdc-xmb-home] [data-pdc-xmb-column="games"][data-pdc-xmb-shown="true"] [data-pdc-xmb-kind="game"][data-pdc-xmb-focus="true"]'
    : '[data-pdc-bld-home] [data-pdc-bld-kind="game"][data-pdc-bld-focus="true"]');
  const id = row?.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    ? row.getAttribute(xmb ? "data-pdc-xmb-item" : "data-app-id") : null;
  const appid = id?.match(xmb ? /^g:(\d{1,10})$/ : /^(\d{1,10})$/)?.[1] ?? null;
  return { themeId: xmb ? "hooandee-crossbar" : "hooandee-blades", appid };
}

/**
 * The carousel's selected game. The focused tile is the truth: while Steam cross-fades its blurred
 * hero the previous game's image is still in the page, and a game without art has none at all.
 * A theme that draws its own Home hides the carousel without unmounting it, so a hidden carousel
 * selects nothing: its last hero is not what the user is looking at.
 */
export function selectedAppIdIn(container: Element | null): string | null {
  if (!container?.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return null;
  const focused = container.querySelector(".gpfocus");
  if (focused) {
    const tile = focused.closest('[role="listitem"]');
    const id = tile && container.contains(tile) ? tile.getAttribute("data-id") : null;
    if (id && /^[1-9]\d{0,9}$/.test(id) && Number(id) <= 0xffffffff) return id;
    for (const img of Array.from(focused.querySelectorAll("img"))) {
      const appid = selectedAppIdFromHero(img.getAttribute("src"));
      if (appid) return appid;
    }
    return null;
  }
  const view = container.ownerDocument.defaultView;
  const heroes = Array.from(container.querySelectorAll<HTMLImageElement>('img[src*="hero_blur"]'));
  const shown = heroes.filter((img) => {
    const opacity = view?.getComputedStyle(img).opacity;
    return !opacity || Number(opacity) > 0;
  }).pop();
  return selectedAppIdFromHero(shown?.getAttribute("src"));
}

/** The games beside the focused tile, nearest first, so their media can be looked up ahead of a move. */
export function neighborAppIdsIn(container: Element | null): string[] {
  const tile = container?.querySelector(".gpfocus")?.closest('[role="listitem"]');
  if (!tile) return [];
  const appidOf = (item: Element | null) => {
    for (const img of Array.from(item?.querySelectorAll("img") ?? [])) {
      const appid = selectedAppIdFromHero(img.getAttribute("src"));
      if (appid) return appid;
    }
    return null;
  };
  const ids = [appidOf(tile.nextElementSibling), appidOf(tile.previousElementSibling)];
  return ids.filter((appid): appid is string => appid !== null);
}
