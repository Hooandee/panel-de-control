import { accessoryEvent, getAccessoriesState } from "../api";
import { artCandidates, isStoreApp, type ArtCandidate, type HeroSource } from "../ambient/steam/librarySources";
import { recordAmbientEvent } from "../ambient/steam/rpc";
import { readRunningGame } from "../tdp/runningGame";
import { PORTRAIT_W, sendGameInfo } from "./gameInfo";
import { coverCrop, PANEL_H, PANEL_W } from "./pixelFrames";

const POLL_MS = 3000;
const ART_ATTEMPTS = 5;
// The library hero carries no title, so it only stands for the game with its logo on top, as
// Steam's own library shows it; without a logo, the header has the name painted in.
const LOAD_TIMEOUT_MS = 5000;
const LOGO_MAX_W = 0.9;
const LOGO_MAX_H = 0.6;

export type ArtSource = "hero_logo" | "header" | "portrait";
export interface PanelArt { rgb: string; source: ArtSource; origin: HeroSource }

function loadImage(url: string, timeoutMs = LOAD_TIMEOUT_MS): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const timer = setTimeout(() => {
      img.onload = null;
      img.onerror = null;
      img.src = "";
      reject(new Error(`timeout ${url}`));
    }, timeoutMs);
    img.onload = () => {
      clearTimeout(timer);
      resolve(img);
    };
    img.onerror = () => {
      clearTimeout(timer);
      reject(new Error(url));
    };
    img.src = url;
  });
}

async function firstImage(candidates: ArtCandidate[]): Promise<{ img: HTMLImageElement; origin: HeroSource } | null> {
  for (const candidate of candidates) {
    try {
      return { img: await loadImage(candidate.url), origin: candidate.source };
    } catch {
      continue;
    }
  }
  return null;
}

function encode(ctx: CanvasRenderingContext2D, width: number): string {
  const rgba = ctx.getImageData(0, 0, width, PANEL_H).data;
  let rgb = "";
  for (let i = 0; i < rgba.length; i += 4) rgb += String.fromCharCode(rgba[i], rgba[i + 1], rgba[i + 2]);
  return btoa(rgb);
}

function canvasFor(width: number): CanvasRenderingContext2D | null {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = PANEL_H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  return ctx;
}

function drawCovered(ctx: CanvasRenderingContext2D, img: HTMLImageElement, width: number) {
  const crop = coverCrop(img.naturalWidth, img.naturalHeight, width, PANEL_H);
  ctx.drawImage(img, crop.sx, crop.sy, crop.sw, crop.sh, 0, 0, width, PANEL_H);
}

/** The logo laid over the hero, fitted inside the panel and centred. */
export function logoBox(logoW: number, logoH: number, width = PANEL_W, height = PANEL_H): { x: number; y: number; w: number; h: number } {
  const scale = Math.min((width * LOGO_MAX_W) / logoW, (height * LOGO_MAX_H) / logoH);
  const w = logoW * scale;
  const h = logoH * scale;
  return { x: (width - w) / 2, y: (height - h) / 2, w, h };
}

async function heroWithLogo(liveAppid: number): Promise<PanelArt | null> {
  const [hero, logo] = await Promise.all([firstImage(artCandidates(liveAppid, "hero")), firstImage(artCandidates(liveAppid, "logo"))]);
  if (!hero || !logo) return null;
  const ctx = canvasFor(PANEL_W);
  if (!ctx) return null;
  drawCovered(ctx, hero.img, PANEL_W);
  const box = logoBox(logo.img.naturalWidth, logo.img.naturalHeight);
  ctx.drawImage(logo.img, box.x, box.y, box.w, box.h);
  return { rgb: encode(ctx, PANEL_W), source: "hero_logo", origin: hero.origin };
}

async function covered(liveAppid: number, kind: "header" | "portrait", width: number): Promise<{ rgb: string; origin: HeroSource } | null> {
  const found = await firstImage(artCandidates(liveAppid, kind));
  const ctx = found ? canvasFor(width) : null;
  if (!found || !ctx) return null;
  drawCovered(ctx, found.img, width);
  return { rgb: encode(ctx, width), origin: found.origin };
}

export async function panelArt(liveAppid: number): Promise<PanelArt | null> {
  const composed = await heroWithLogo(liveAppid);
  if (composed) return composed;
  const header = await covered(liveAppid, "header", PANEL_W);
  if (header) return { ...header, source: "header" };
  const portrait = await covered(liveAppid, "portrait", PANEL_W);
  return portrait ? { ...portrait, source: "portrait" } : null;
}

export function portraitPixels(liveAppid: number): Promise<{ rgb: string; origin: HeroSource } | null> {
  return covered(liveAppid, "portrait", PORTRAIT_W);
}

/** Sends the running game's art to the panel scenes; only on the Steam Machine. */
export function startAccessoryArtWatcher(): () => void {
  let alive = true;
  let sent: string | null = null;
  let informed: string | null = null;
  // Art Steam hasn't cached yet is asked for again a few times before giving up for the session.
  const misses = new Map<string, number>();
  let portraitMisses = 0;
  let portraitSettled = false;
  let portraitOrigin: HeroSource | null = null;
  let artUsed: PanelArt | null = null;
  let artTries = 0;
  let reported = false;
  let supported: boolean | null = null;
  let busy = false;
  const tick = async () => {
    if (!alive || busy) return;
    busy = true;
    try {
      await step();
    } finally {
      busy = false;
    }
  };
  let stateFor: string | null = null;
  let infoFailures = 0;
  const resetSession = () => {
    sent = null;
    informed = null;
    misses.clear();
    portraitMisses = 0;
    portraitSettled = false;
    portraitOrigin = null;
    artUsed = null;
    artTries = 0;
    reported = false;
    stateFor = null;
    infoFailures = 0;
  };
  const report = (game: { liveAppid: number }) => {
    const detail = JSON.stringify({
      scene: "panel",
      appid: isStoreApp(String(game.liveAppid)) ? game.liveAppid : "shortcut",
      art: artUsed?.source ?? "none",
      art_origin: artUsed?.origin ?? "none",
      portrait: portraitOrigin ? "portrait" : "none",
      portrait_origin: portraitOrigin ?? "none",
      art_tries: artTries,
      portrait_tries: portraitMisses + (portraitOrigin ? 1 : 0),
    });
    void recordAmbientEvent("game_art", detail).catch(() => undefined);
  };
  const step = async () => {
    if (supported === null) {
      try {
        supported = (await getAccessoriesState()).supported;
      } catch {
        return;
      }
    }
    if (!supported) return;
    const game = readRunningGame();
    if (!game || !Number.isFinite(game.liveAppid)) {
      // A relaunch of the same game is a new session: its info and art are sent again.
      resetSession();
      return;
    }
    if (stateFor !== game.appid) {
      resetSession();
      stateFor = game.appid;
    }
    const first = game.appid !== informed;
    if (first || (!portraitSettled && portraitMisses < ART_ATTEMPTS)) {
      informed = game.appid;
      const portrait = await portraitPixels(game.liveAppid);
      if (!alive) return;
      if (portrait) {
        portraitSettled = true;
        portraitOrigin = portrait.origin;
      } else if (++portraitMisses >= ART_ATTEMPTS) {
        portraitSettled = true;
      }
      if (first || portrait) {
        if (!(await sendGameInfo(game.appid, game.liveAppid, portrait?.rgb))) {
          portraitOrigin = null;
          if (++infoFailures < ART_ATTEMPTS) {
            informed = null;
            portraitSettled = false;
          } else {
            portraitSettled = true;
          }
        }
      }
    }
    const exhausted = (misses.get(game.appid) ?? 0) >= ART_ATTEMPTS;
    if (game.appid !== sent && !exhausted) {
      const art = await panelArt(game.liveAppid);
      if (!alive) return;
      artTries += 1;
      let delivered = false;
      if (art) {
        try {
          delivered = await accessoryEvent("game_art", { appid: game.appid, rgb: art.rgb });
        } catch {
          /* counted as a miss below */
        }
      }
      if (art && delivered) {
        sent = game.appid;
        artUsed = art;
      } else {
        misses.set(game.appid, (misses.get(game.appid) ?? 0) + 1);
      }
    }
    const artSettled = sent === game.appid || (misses.get(game.appid) ?? 0) >= ART_ATTEMPTS;
    if (!reported && artSettled && portraitSettled) {
      reported = true;
      report(game);
    }
  };
  const timer = setInterval(() => void tick(), POLL_MS);
  void tick();
  return () => {
    alive = false;
    clearInterval(timer);
  };
}
