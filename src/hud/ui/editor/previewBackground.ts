import { useEffect, useMemo, useState, useSyncExternalStore } from "react";

import { installedGames, type InstalledGame } from "../../../ambient/steam/librarySources";
import { readString, writeString } from "../../../system/pdcStorage";
import { SCENES } from "../../core/palettes";
import { resolveGameArt, useGameArt, useGamesWithArt } from "./gameArt";
import { STAGE_WIDTH, THUMB_WIDTH, listShots, loadShot, type HudShot } from "../../steam/screenshots";

export type BgChoice = "auto" | "dark" | "bright" | `shot:${string}` | `art:${number}`;
export type Resolved = { kind: "dark" } | { kind: "bright" } | { kind: "shot"; id: string; appid: number } | { kind: "art"; appid: number };

const KEY = "pdc:hud2:previewBg";

export function parseChoice(raw: string | null): BgChoice {
  if (raw === "dark" || raw === "bright") return raw;
  if (raw && /^shot:\d+\/\d+\/[\w.-]+$/.test(raw)) return raw as BgChoice;
  if (raw && /^art:\d+$/.test(raw)) return raw as BgChoice;
  return "auto";
}

/**
 * What the stage shows behind the design: the user's pick when it still exists; otherwise the newest of their screenshots,
 * then the art of the running game or the last one played, then the plain dark scene.
 */
export function resolveBackground(choice: BgChoice, shots: HudShot[], games: InstalledGame[], liveAppid: number | null): Resolved {
  if (choice === "dark" || choice === "bright") return { kind: choice };
  if (choice.startsWith("shot:")) {
    const shot = shots.find((s) => s.id === choice.slice(5));
    if (shot) return { kind: "shot", id: shot.id, appid: shot.appid };
  } else if (choice.startsWith("art:")) {
    const appid = Number(choice.slice(4));
    if (games.some((g) => g.appid === appid)) return { kind: "art", appid };
  }
  if (shots[0]) return { kind: "shot", id: shots[0].id, appid: shots[0].appid };
  const appid = liveAppid ?? games[0]?.appid;
  return appid !== undefined ? { kind: "art", appid } : { kind: "dark" };
}

export function backdrop(url: string | null, fallback: "dark" | "bright" = "dark"): string {
  return url ? `center / cover no-repeat url("${url}"), ${SCENES.dark}` : SCENES[fallback];
}

export function useShotUrl(id: string | null, width: number): string | null {
  return useShot(id, width).url;
}

/** A screenshot reduced to `width`; `loading` until the backend has answered, so a picker can show a placeholder rather than a blank. */
export function useShot(id: string | null, width: number): { url: string | null; loading: boolean } {
  const [loaded, setLoaded] = useState<{ id: string; width: number; url: string | null } | null>(null);
  useEffect(() => {
    if (!id) return undefined;
    let live = true;
    void loadShot(id, width).then((url) => { if (live) setLoaded({ id, width, url }); });
    return () => { live = false; };
  }, [id, width]);
  const mine = loaded && loaded.id === id && loaded.width === width ? loaded : null;
  return { url: mine?.url ?? null, loading: id !== null && mine === null };
}

const storedChoice = (): BgChoice => parseChoice(readString(KEY));

const shared = { url: null as string | null, listeners: new Set<() => void>(), asked: false };

function publish(url: string | null): void {
  if (shared.url === url) return;
  shared.url = url;
  shared.listeners.forEach((listener) => listener());
}

/** Looks for the picture every thumbnail is drawn over, once for the whole panel: the stage's own pick, at thumbnail size. */
function resolveShared(): void {
  if (shared.asked) return;
  shared.asked = true;
  const choice = storedChoice();
  if (choice === "dark" || choice === "bright") return;
  void (async () => {
    const shots = choice.startsWith("art:") ? [] : await listShots();
    const shot = choice.startsWith("shot:") ? shots.find((s) => s.id === choice.slice(5)) ?? shots[0] : shots[0];
    if (shot) {
      const url = await loadShot(shot.id, THUMB_WIDTH);
      if (url) { publish(url); return; }
    }
    const wanted = choice.startsWith("art:") ? Number(choice.slice(4)) : null;
    const games = installedGames();
    for (const game of wanted !== null && games.some((g) => g.appid === wanted) ? games.filter((g) => g.appid === wanted) : games) {
      const url = await resolveGameArt(game.appid);
      if (url) { publish(url); return; }
    }
  })();
}

/** Looks again for the thumbnail picture, after the user picks another background. */
export function refreshThumbScene(): void {
  shared.asked = false;
  shared.url = null;
  shared.listeners.forEach((listener) => listener());
  if (shared.listeners.size) resolveShared();
}

/** The CSS background for a thumbnail: the user's picture once it has loaded, the plain scene meanwhile and when there is none. */
export function useThumbScene(): string {
  const url = useSyncExternalStore(
    (listener) => { shared.listeners.add(listener); return () => { shared.listeners.delete(listener); }; },
    () => shared.url,
  );
  useEffect(resolveShared, []);
  const choice = storedChoice();
  const fallback = choice === "bright" ? "bright" : "dark";
  return url && choice !== "dark" && choice !== "bright" ? `center / cover no-repeat url("${url}"), ${SCENES[fallback]}` : SCENES[fallback];
}

export function usePreviewBackground(liveAppid: number | null) {
  const [choice, setChoiceState] = useState<BgChoice>(storedChoice);
  const [shots, setShots] = useState<HudShot[]>([]);
  const installed = useMemo(installedGames, []);
  const games = useGamesWithArt(installed);
  useEffect(() => {
    let live = true;
    void listShots().then((found) => { if (live) setShots(found); });
    return () => { live = false; };
  }, []);
  const current = useMemo(() => resolveBackground(choice, shots, games, liveAppid), [choice, shots, games, liveAppid]);
  const shotUrl = useShotUrl(current.kind === "shot" ? current.id : null, STAGE_WIDTH);
  const art = useGameArt(current.kind === "art" ? current.appid : null);
  const url = current.kind === "shot" ? shotUrl : current.kind === "art" ? art.url : null;
  const background = backdrop(url, current.kind === "bright" ? "bright" : "dark");
  const setChoice = (next: BgChoice) => { setChoiceState(next); writeString(KEY, next); refreshThumbScene(); };
  return { choice, setChoice, shots, games, current, background };
}
