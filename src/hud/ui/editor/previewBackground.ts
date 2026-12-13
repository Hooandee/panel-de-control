import { useEffect, useMemo, useState } from "react";

import { installedGames, type InstalledGame } from "../../../ambient/steam/librarySources";
import { readString, writeString } from "../../../system/pdcStorage";
import { SCENES } from "../../core/palettes";
import { useGameArt, useGamesWithArt } from "./gameArt";
import { STAGE_WIDTH, listShots, loadShot, type HudShot } from "../../steam/screenshots";

export type BgChoice = "auto" | "dark" | "bright" | `shot:${string}` | `art:${number}`;
export type Resolved = { kind: "dark" } | { kind: "bright" } | { kind: "shot"; id: string; appid: number } | { kind: "art"; appid: number };

const KEY = "pdc:hud2:previewBg";

export function parseChoice(raw: string | null): BgChoice {
  if (raw === "dark" || raw === "bright") return raw;
  if (raw && /^shot:(?:\d+\/\d+\/[\w.-]+|[a-f0-9]{32})$/.test(raw)) return raw as BgChoice;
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

/** How many library games the picker offers, and the View button steps through. */
export const MAX_LIBRARY = 6;

/** The choice that names what is on stage ("auto" shows as what it resolves to). */
export function activeChoice(choice: BgChoice, current: Resolved): BgChoice {
  if (choice !== "auto") return choice;
  return current.kind === "shot" ? `shot:${current.id}` : current.kind === "art" ? `art:${current.appid}` : current.kind;
}

/**
 * The background after the one on stage. Each press shows something clearly different: the newest screenshot of each
 * game (dozens of one game look alike), then library art, then the two plain scenes. The picker keeps every screenshot.
 */
export function nextBackground(choice: BgChoice, current: Resolved, shots: HudShot[], games: InstalledGame[]): BgChoice {
  const perGame = shots.filter((shot, index) => shots.findIndex((other) => other.appid === shot.appid) === index);
  const order: BgChoice[] = [
    ...perGame.map((s) => `shot:${s.id}` as BgChoice),
    ...games.slice(0, MAX_LIBRARY).map((g) => `art:${g.appid}` as BgChoice),
    "dark", "bright",
  ];
  let at = order.indexOf(activeChoice(choice, current));
  if (at < 0 && current.kind === "shot") at = perGame.findIndex((shot) => shot.appid === current.appid);
  return order[(at + 1) % order.length];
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
  const setChoice = (next: BgChoice) => { setChoiceState(next); writeString(KEY, next); };
  const cycle = (): Resolved => {
    const next = nextBackground(choice, current, shots, games);
    setChoice(next);
    return resolveBackground(next, shots, games, liveAppid);
  };
  return { choice, setChoice, cycle, shots, games, current, background };
}
