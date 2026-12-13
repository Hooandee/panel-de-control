import { useEffect, useState } from "react";

import { artCandidates, gameName, type InstalledGame } from "../../../ambient/steam/librarySources";

import { hudBackgroundSource, STAGE_WIDTH } from "../../backgroundSource";

export const backgroundGameName = (appid: number) => hudBackgroundSource?.gameName(appid) || gameName(appid);

const PROBE_TIMEOUT_MS = 5000;
/** A game's own landscape art, then the wider store pictures Steam keeps when it has no hero: the first one that loads wins. */
const KINDS = ["hero", "header", "portrait"] as const;

const found = new Map<string, Promise<string | null>>();

function loads(url: string): Promise<boolean> {
  return new Promise((resolve) => {
    const image = new Image();
    const finish = (ok: boolean) => { window.clearTimeout(timer); image.onload = null; image.onerror = null; resolve(ok); };
    const timer = window.setTimeout(() => finish(false), PROBE_TIMEOUT_MS);
    image.onload = () => finish(image.naturalWidth > 0);
    image.onerror = () => finish(false);
    image.src = url;
  });
}

/** The first art of a game that Steam actually has cached, or null when it has none. A miss is not remembered. */
export function resolveGameArt(appid: number, width = STAGE_WIDTH): Promise<string | null> {
  const key = hudBackgroundSource ? `${appid}:${width}` : String(appid);
  const hit = found.get(key);
  if (hit) return hit;

  const pending = hudBackgroundSource ? hudBackgroundSource.image("art", String(appid), width) : (async () => {
    const urls = KINDS.flatMap((kind) => artCandidates(appid, kind).map((candidate) => candidate.url));
    for (const url of new Set(urls)) if (await loads(url)) return url;
    return null;
  })();
  found.set(key, pending);
  void pending.then((url) => { if (url === null) found.delete(key); });
  return pending;
}

/** The art of one game: `url` once found, `settled` once every source has been tried. */
export function useGameArt(appid: number | null, width = STAGE_WIDTH): { url: string | null; settled: boolean } {
  const [state, setState] = useState<{ appid: number; url: string | null } | null>(null);
  useEffect(() => {
    if (appid === null) return undefined;
    let live = true;
    void resolveGameArt(appid, width).then((url) => { if (live) setState({ appid, url }); });
    return () => { live = false; };
  }, [appid, width]);
  const mine = state && state.appid === appid ? state : null;
  return { url: mine?.url ?? null, settled: appid === null || mine !== null };
}

/** The installed games that have art to show, in the order given, once they have been checked; empty until then. */
export function useGamesWithArt(games: InstalledGame[]): InstalledGame[] {
  const [shown, setShown] = useState<InstalledGame[]>([]);
  useEffect(() => {
    let live = true;
    if (hudBackgroundSource) {
      void hudBackgroundSource.catalog().then((catalog) => { if (live) setShown(catalog.games); });
      return () => { live = false; };
    }
    void Promise.all(games.map((game) => resolveGameArt(game.appid))).then((urls) => {
      if (live) setShown(games.filter((_, i) => urls[i] !== null));
    });
    return () => { live = false; };
  }, [games]);
  return shown;
}
