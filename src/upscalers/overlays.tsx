import { findSP } from "@decky/ui";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type FC } from "react";
import { createPortal } from "react-dom";

import { getUpscalersOverview } from "../api";
import { translate, useI18n } from "../i18n";
import { registerGlobal } from "../platform/globalComponent";
import { OverGameComposition } from "../platform/overGameComposition";
import { subscribeQamSurface, type QamSurface } from "../platform/qamSurface";
import { onTopCentreReach, topCentreReach } from "../platform/topCentre";
import { readString, writeString } from "../system/pdcStorage";
import { useRunningGame } from "../tdp/useRunningGame";
import { theme } from "../theme";
import { useGameInFront } from "./gameInFront";
import { standaloneName } from "./eclipseLaunch";
import { useOverlayLive } from "./useOverlayLive";
import { startFpsCounterSession } from "./fpsCounter";
import { onJobUpdate } from "./jobRunner";
import { makoName } from "./makoName";
import { MHGU_FSR4, badgeLabel, fallbackLine } from "./model";
import type { ScalerFallback, UpscalersOverview } from "./types";

export type InGameMode = "off" | "start" | "always";
export const IN_GAME_MODES: InGameMode[] = ["off", "start", "always"];

const IN_GAME_KEY = "pdc:upscalers:inGame";
const COVERS_KEY = "pdc:upscalers:covers";
const START_MS = 6000;
/** Launchers and shader builds come first; a game that has shown no upscaler by then is not going to. */
const START_SEARCH_MS = 600000;
const OVERVIEW_RETRY_MS = [2000, 5000, 15000, 30000, 60000];
const STYLE_ID = "pdc-up-cover-style";
const HOST_ID = "pdc-up-ingame";
const COVER_IMAGE = /\/(?:assets|customimages|apps)\/(\d+)(?:\/|p\.|\.)/;

type ProviderFamily = "fsr" | "xess" | "dlss" | "dittosr";
const PROVIDER_NAMES: Record<ProviderFamily, string> = { fsr: "FSR", xess: "XeSS", dlss: "DLSS", dittosr: "DittoSR" };

const badgePill = {
  background: theme.inGameBadge.surface,
  borderRadius: theme.inGameBadge.radius,
  padding: "3px 10px",
  display: "flex",
  gap: theme.space.sm,
} as const;
const badgeDetail = { color: theme.inGameBadge.detail } as const;
const badgeResolution = { ...badgeDetail, fontVariantNumeric: "tabular-nums" } as const;
const badgeWarning = { color: theme.inGameBadge.warn } as const;

interface Badge {
  label: string;
  short: string;
  state: string;
  build: string;
  engine: string | null;
  fsrProfile?: string;
  fg: boolean;
  fgRoute: string | null;
  modFg: string | null;
  fallback: ScalerFallback | null;
}

let installs: Record<string, Badge> = {};
// Covers also name what runs without an upscaler install: Mako's spatial scaling or a frame generator on its own.
let engineCovers: Record<string, Badge> = {};
let sectionOpen = false;
let ghost: { image: string; opacity: number } | null = null;
const listeners = new Set<() => void>();
let overviewRequest = 0;
let overviewPublished = 0;

async function refreshOverview(accept: () => boolean): Promise<void> {
  const request = ++overviewRequest;
  const overview = await getUpscalersOverview();
  if (accept() && request >= overviewPublished) {
    overviewPublished = request;
    applyOverview(overview);
  }
}

function emit(): void {
  for (const listener of [...listeners]) {
    try { listener(); } catch { /* a theme's listener must not cut the broadcast */ }
  }
}

let makoLabels: Record<string, string> = {};

function applyOverview(overview: UpscalersOverview): void {
  const next: Record<string, Badge> = {};
  for (const [appid, install] of Object.entries(overview.installs)) {
    const build = overview.builds.find((b) => b.id === install.build);
    const label = badgeLabel(build, install.options?.model, install.build, install.configured_version ?? undefined);
    const fallback = install.fallback ?? null;
    // The cover must not announce FSR 4 while the log shows another scaler runs.
    const cover = fallback
      ? { label: translate(fallback.observed ? "up.fallback.cover" : "up.fallback.coverNone", { from: fallback.requested, to: fallback.observed ?? "" }), short: fallback.observed ?? translate("up.fallback.coverNone", { from: fallback.requested, to: "" }), state: "fallback" }
      : { label: label.full, short: label.short, state: install.status };
    const fsrProfile = build?.engine === "optiscaler" && build.family === "fsr"
      ? label.full.slice(PROVIDER_NAMES.fsr.length).trimStart() : undefined;
    next[appid] = { ...cover, build: install.build, engine: build?.engine ?? null, fsrProfile, fg: install.options?.fg === "on", fgRoute: install.options?.fg_route ?? null, modFg: install.mod_fg ?? null, fallback };
  }
  for (const appid of overview.mhgu_recomp ?? []) {
    next[appid] ??= { label: MHGU_FSR4, short: MHGU_FSR4, state: "active", build: "mhgu-fsr4", engine: "mhgu", fg: false, fgRoute: null, modFg: null, fallback: null };
  }
  installs = next;
  makoLabels = Object.fromEntries(Object.entries(overview.engines ?? {}).flatMap(([appid, engines]) =>
    engines.mako ? [[appid, makoName(engines.mako.engine === 5 ? 5 : 4, engines.mako.version)]] : []));
  const covers: Record<string, Badge> = {};
  for (const [appid, engines] of Object.entries(overview.engines ?? {})) {
    if (next[appid]) continue;
    const mako = makoLabels[appid] ?? "Mako";
    const lossless = engines.lossless ? `Lossless${engines.lossless.generation === 4 ? " 4" : ""}${engines.lossless.multiplier ? ` ×${engines.lossless.multiplier}` : ""}` : null;
    // Mako's spatial scaler and Lossless Scaling 4 can run together: the cover names both.
    const label = engines.mako?.spatial ? [mako, lossless].filter(Boolean).join(" - ")
      : engines.mako?.fg ? `${mako}${engines.mako.multiplier ? ` ×${engines.mako.multiplier}` : ""}`
      : lossless;
    if (label) covers[appid] = { label, short: label, state: "pending", build: label.toLowerCase(), engine: null, fg: false, fgRoute: null, modFg: null, fallback: null };
  }
  engineCovers = covers;
  emit();
}

export function publishOverview(overview: UpscalersOverview): void {
  overviewPublished = ++overviewRequest;
  applyOverview(overview);
}

const NO_COVERS: Record<string, Badge> = {};

function useCoverLabels(): Record<string, Badge> {
  const installed = useInstalls();
  const [engines, setEngines] = useState(engineCovers);
  const [shown, setShown] = useState(readCoverBadges);
  useEffect(() => {
    const update = () => { setEngines(engineCovers); setShown(readCoverBadges()); };
    update();
    listeners.add(update);
    return () => { listeners.delete(update); };
  }, []);
  return useMemo(() => shown ? { ...engines, ...installed } : NO_COVERS, [engines, installed, shown]);
}

export type CoverBadge = Pick<Badge, "label" | "short" | "state">;

/** What the cover pill of a game says; null when none or when the user hides pills. */
export function coverBadgeFor(appid: string): CoverBadge | null {
  if (!readCoverBadges()) return null;
  const badge = installs[appid] ?? engineCovers[appid];
  return badge ? { label: badge.label, short: badge.short, state: badge.state } : null;
}

function coverBadgeSignature(): string {
  if (!readCoverBadges()) return "";
  const pick = (map: Record<string, Badge>) => Object.entries(map).map(([appid, b]) => `${appid}:${b.label}|${b.short}|${b.state}`).join(",");
  return `${pick(engineCovers)};${pick(installs)}`;
}

/** Calls back only when a cover pill appears, goes or changes. */
export function subscribeCoverBadges(listener: () => void): () => void {
  let last = coverBadgeSignature();
  const check = () => {
    const next = coverBadgeSignature();
    if (next === last) return;
    last = next;
    listener();
  };
  listeners.add(check);
  return () => { listeners.delete(check); };
}

/** Games with a Panel upscaler or engine profile, for a report to describe. */
export function reportedAppids(): string[] {
  return [...new Set([...Object.keys(installs), ...Object.keys(engineCovers)])];
}

export function useInstalls(): Record<string, Badge> {
  const [value, setValue] = useState(installs);
  useEffect(() => {
    const update = () => setValue(installs);
    // A publish between the first render and this effect would otherwise be lost until the next one.
    update();
    listeners.add(update);
    return () => { listeners.delete(update); };
  }, []);
  return value;
}

/** The first comparison shot drawn over the game so the second can be framed the same way. */
export function setCompareGhost(next: { image: string; opacity: number } | null): void {
  ghost = next;
  emit();
}

/** While Escaladores is on screen the pill stays up, whatever the mode, so the user can see what runs. */
export function setUpscalersSectionOpen(open: boolean): void {
  sectionOpen = open;
  emit();
}

export function readInGameMode(): InGameMode {
  const value = readString(IN_GAME_KEY);
  return IN_GAME_MODES.includes(value as InGameMode) ? (value as InGameMode) : "off";
}

export function writeInGameMode(mode: InGameMode): void {
  writeString(IN_GAME_KEY, mode);
  emit();
}

export function readCoverBadges(): boolean {
  return readString(COVERS_KEY) !== "off";
}

export function writeCoverBadges(shown: boolean): void {
  writeString(COVERS_KEY, shown ? "on" : "off");
  emit();
}

export interface CoverScan { labelled: number; images: number; placed: number; skipped: Record<string, number> }
let lastScan: CoverScan | null = null;

/** What the last pass found; canvas-painted shelves leave `images` at 0 while `labelled` games exist. */
export function coverScan(): CoverScan | null {
  return lastScan;
}

function mainWindow(): Window | null {
  try {
    return findSP() ?? null;
  } catch {
    return null;
  }
}

const BADGE_CLASS = "pdc-up-badge";
const HOST_ATTR = "data-pdc-up-host";
const GLYPH = `<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 3 9 15"/><path d="M12 3H3v18h18v-9"/><path d="M16 3h5v5"/><path d="M14 15H9v-5"/></svg>`;
// Logos and blurred backdrops are never the tile itself; icons count only as round tiles (bubbles).
const NOT_TILE = /logo|_hero_blur/i;
const ICON = /icon|\/community_assets\//i;

const COVER_CSS = `
[${HOST_ATTR}="relative"] { position: relative; }
.${BADGE_CLASS} {
  position: absolute; z-index: 3; top: var(--pdc-up-inset, 6px); left: var(--pdc-up-inset, 6px);
  display: inline-flex; align-items: center; gap: 5px; max-width: calc(100% - 2 * var(--pdc-up-inset, 6px));
  padding: 3px 9px 3px 6px; border-radius: 999px; box-sizing: border-box;
  font: 700 11px/15px "Motiva Sans", "Noto Sans", Arial, sans-serif; letter-spacing: .15px; white-space: nowrap;
  color: #f4f7fb; background: rgba(14, 17, 24, .82);
  -webkit-backdrop-filter: blur(10px) saturate(1.4); backdrop-filter: blur(10px) saturate(1.4);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .14), 0 3px 10px rgba(0, 0, 0, .38);
  pointer-events: none; overflow: hidden; text-overflow: ellipsis;
  transform-origin: top left; animation: pdc-up-badge-in 260ms cubic-bezier(.2, .8, .2, 1) both;
}
.${BADGE_CLASS} > svg { flex: none; font-size: 12px; color: #9fb4c8; }
.${BADGE_CLASS} > b { font-weight: 700; overflow: hidden; text-overflow: ellipsis; }
.${BADGE_CLASS}[data-state="active"] > svg { color: #6fe3a1; }
.${BADGE_CLASS}[data-state="active"] { box-shadow: inset 0 0 0 1px rgba(111, 227, 161, .55), 0 3px 10px rgba(0, 0, 0, .38); }
.${BADGE_CLASS}[data-state="broken"] > svg, .${BADGE_CLASS}[data-state="broken"] > b,
.${BADGE_CLASS}[data-state="fallback"] > svg, .${BADGE_CLASS}[data-state="fallback"] > b { color: #ffbe63; }
.${BADGE_CLASS}[data-state="broken"], .${BADGE_CLASS}[data-state="fallback"] { box-shadow: inset 0 0 0 1px rgba(255, 190, 99, .6), 0 3px 10px rgba(0, 0, 0, .38); }
.${BADGE_CLASS}[data-size="s"] { padding: 2px 7px 2px 5px; gap: 4px; font-size: 9.5px; line-height: 13px; }
.${BADGE_CLASS}[data-size="s"] > svg { font-size: 10px; }
.${BADGE_CLASS}[data-round] { top: auto; left: 50%; bottom: 4%; transform: translateX(-50%); animation-name: pdc-up-badge-in-round; }
@keyframes pdc-up-badge-in-round { from { opacity: 0; transform: translateX(-50%) scale(.88); } to { opacity: 1; transform: translateX(-50%); } }
@keyframes pdc-up-badge-in { from { opacity: 0; transform: scale(.88); } to { opacity: 1; transform: none; } }
`;

function appidOf(src: string): string | null {
  return src.match(COVER_IMAGE)?.[1] ?? null;
}

/**
 * Where the pill goes: the box wrapping the image itself. Steam and the themes lift the focused tile with a
 * z-index on an inner wrapper, so a pill on an outer wrapper ends up underneath it.
 */
export function hostOf(img: HTMLImageElement, tile: HTMLElement): HTMLElement {
  const parent = img.parentElement;
  if (!parent || !tile.contains(parent)) return tile;
  // A wrapper taller or wider than the tile is cropped by it (Eclipse's orbs): the pill would fall outside.
  const inner = parent.getBoundingClientRect();
  const outer = tile.getBoundingClientRect();
  return inner.width > outer.width * 1.15 + 8 || inner.height > outer.height * 1.15 + 8 ? tile : parent;
}

/** A collection's collage: the one selectable item around the art shows several games. */
export function isCollection(tile: HTMLElement): boolean {
  let item: HTMLElement | null = tile;
  for (let depth = 0; item && depth < 8 && !item.classList.contains("Focusable"); depth++) item = item.parentElement;
  if (!item?.classList.contains("Focusable")) return false;
  // Themes that draw their own cards make a whole row or screen one selectable item; that is not a collage.
  const own = tile.getBoundingClientRect();
  const outer = item.getBoundingClientRect();
  if (outer.width > own.width * 2.5 || outer.height > own.height * 2.5) return false;
  // Gallery makes its whole carousel, neighbours included, one selectable item; a collection is never screen-wide.
  const view = tile.ownerDocument.defaultView;
  if (view && outer.width >= view.innerWidth * 0.9) return false;
  const appids = new Set<string>();
  for (const img of Array.from(item.querySelectorAll("img"))) {
    const appid = appidOf(img.src);
    if (appid) appids.add(appid);
    if (appids.size > 1) return true;
  }
  return false;
}

/** The visible tile an image belongs to: its ancestors while they stay the image's size, as every theme wraps art. */
export function tileOf(img: HTMLImageElement): HTMLElement | null {
  const box = img.getBoundingClientRect();
  let tile: HTMLElement | null = img.parentElement;
  if (!tile) return null;
  for (let depth = 0; depth < 5; depth++) {
    const parent: HTMLElement | null = tile.parentElement;
    if (!parent || parent === img.ownerDocument.body) break;
    const outer = parent.getBoundingClientRect();
    if (outer.width > box.width * 1.15 + 8 || outer.height > box.height * 1.15 + 8) break;
    // Collapsed layout wrappers (0×0 grid cells) are not the card.
    if (outer.width < box.width * 0.5 || outer.height < box.height * 0.5) break;
    tile = parent;
  }
  return tile;
}

/** Art a theme keeps in the tree but out of sight (Gallery hides Steam's own image under the copy it draws). */
export function isHidden(img: HTMLElement, view: Window): boolean {
  let opacity = 1;
  let node: HTMLElement | null = img;
  for (let depth = 0; node && depth < 8 && node !== img.ownerDocument.body; depth++, node = node.parentElement) {
    const style = view.getComputedStyle(node);
    if (style.visibility === "hidden" || style.display === "none") return true;
    const own = parseFloat(style.opacity);
    opacity *= Number.isNaN(own) ? 1 : own;
    if (opacity < 0.05) return true;
  }
  return false;
}

function isRound(tile: HTMLElement, view: Window): boolean {
  const radius = view.getComputedStyle(tile).borderTopLeftRadius;
  return radius.endsWith("%") ? parseFloat(radius) >= 35 : parseFloat(radius) >= tile.getBoundingClientRect().width * 0.35;
}

interface BadgePlan { small: boolean; relative: boolean; own: boolean; round: boolean; inset: string }

function planBadge(face: Face, view: Window): BadgePlan {
  const { host, tile } = face;
  const style = view.getComputedStyle(tile);
  const radius = parseFloat(style.borderTopLeftRadius) || 0;
  return {
    small: tile.getBoundingClientRect().width < 150,
    relative: view.getComputedStyle(host).position === "static" && host.getAttribute(HOST_ATTR) !== "relative",
    own: !host.hasAttribute(HOST_ATTR),
    round: isRound(tile, view),
    // Keep the pill inside rounded corners, whatever radius the theme gives its tiles; on round tiles it sits at the bottom.
    inset: `${Math.round(Math.max(6, Math.min(14, radius * 0.45 + 4)))}px`,
  };
}

function placeBadge(face: Face, plan: BadgePlan): void {
  const { host, badge } = face;
  let node = host.querySelector<HTMLElement>(`:scope > .${BADGE_CLASS}`);
  if (!node) {
    node = host.ownerDocument.createElement("span");
    node.className = BADGE_CLASS;
    host.appendChild(node);
  }
  const text = plan.small ? badge.short : badge.label;
  if (node.getAttribute("data-label") !== text) {
    node.setAttribute("data-label", text);
    node.innerHTML = `${GLYPH}<b></b>`;
    node.querySelector("b")!.textContent = text;
  }
  if (node.getAttribute("data-state") !== badge.state) node.setAttribute("data-state", badge.state);
  if (node.getAttribute("data-size") !== (plan.small ? "s" : "m")) node.setAttribute("data-size", plan.small ? "s" : "m");
  if (plan.relative) host.setAttribute(HOST_ATTR, "relative");
  else if (plan.own) host.setAttribute(HOST_ATTR, "own");
  if (plan.round !== node.hasAttribute("data-round")) node.toggleAttribute("data-round", plan.round);
  if (node.style.getPropertyValue("--pdc-up-inset") !== plan.inset) node.style.setProperty("--pdc-up-inset", plan.inset);
}

function clearBadge(tile: Element): void {
  tile.querySelector(`:scope > .${BADGE_CLASS}`)?.remove();
  tile.removeAttribute(HOST_ATTR);
}

/** A theme that draws its own pill (`games.upscalerBadge`) marks that surface with this attribute; the scan leaves it alone. */
export const OWN_BADGE_ATTR = "data-pdc-own-badge";
const IMAGE_SELECTOR = "img[src*='/assets/'], img[src*='/customimages/'], img[src*='/apps/']";
const SETTLE_MS = 400;
const MAX_WAIT_MS = 2000;
const RECHECK_FIRST_MS = 3000;
const RECHECK_MAX_MS = 30000;
const RECHECKED = new Set(["size", "collapsed", "hidden", "no_tile"]);

interface Face { img: HTMLImageElement; tile: HTMLElement; host: HTMLElement; badge: Badge; area: number }
type Verdict = Face | string;

function sameVerdict(a: Verdict, b: Verdict): boolean {
  if (typeof a === "string" || typeof b === "string") return a === b;
  return a.tile === b.tile && a.host === b.host && a.badge === b.badge;
}

/** What a tile showing a game's art needs: layout is read here and nowhere else, once per new or changed image. */
function judge(img: HTMLImageElement, badge: Badge, view: Window, limit: number): Verdict {
  const box = img.getBoundingClientRect();
  if (box.width < 56 || box.height < 40 || box.width > limit) return "size";
  const tile = tileOf(img);
  if (!tile) return "no_tile";
  // Art parked in a collapsed wrapper has no card to sit on; the pill would float on its own.
  const tileBox = tile.getBoundingClientRect();
  if (tileBox.width < box.width * 0.5 || tileBox.height < box.height * 0.5) return "collapsed";
  if (ICON.test(img.src) && !isRound(tile, view)) return "icon";
  if (isCollection(tile)) return "collection";
  if (isHidden(img, view)) return "hidden";
  return { img, tile, host: hostOf(img, tile), badge, area: box.width * box.height };
}

/** A tile can hold several copies of the art (Gallery's reflection, crossfade layers); the largest is the face. */
function pickFaces(known: Iterable<Face>): Map<HTMLElement, Face> {
  const faces = new Map<HTMLElement, Face>();
  for (const face of known) {
    const seen = faces.get(face.tile);
    if (!seen || face.area > seen.area) faces.set(face.tile, face);
  }
  // A tilted face can measure smaller than its card and count as a tile of its own; one pill per card.
  for (const [tile, face] of Array.from(faces)) {
    let up = tile.parentElement;
    for (let depth = 0; up && depth < 6; depth++, up = up.parentElement) {
      const outer = faces.get(up);
      if (!outer) continue;
      if (outer.area >= face.area) faces.delete(tile);
      else faces.delete(up);
      break;
    }
  }
  return faces;
}

/**
 * Keeps the pills on the covers of `map`'s games. After the first pass, it re-judges changed covers and affected cards
 * once input settles, keeping the verdict on unrelated art.
 */
export function startCoverScan(view: Window, doc: Document, map: Record<string, Badge>): () => void {
  const win = view as Window & typeof globalThis;
  let limit = view.innerWidth * 0.6;
  const verdicts = new Map<HTMLImageElement, Verdict>();
  const placed = new Map<HTMLElement, string>();
  const dirty = new Set<HTMLImageElement>();
  let settleTimer = 0;
  let recheckTimer = 0;
  let idle = 0;
  let firstAt = 0;
  let recheckDelay = RECHECK_FIRST_MS;
  let nextRecheckAt = 0;
  let replan = false;
  let stopped = false;

  const collect = (node: Node): boolean => {
    if (node.nodeType !== 1) return false;
    const el = node as Element;
    if (el.classList.contains(BADGE_CLASS)) return false;
    const images = el.querySelectorAll<HTMLImageElement>(IMAGE_SELECTOR);
    const isImage = el.matches(IMAGE_SELECTOR);
    if (isImage) dirty.add(el as HTMLImageElement);
    for (const img of Array.from(images)) dirty.add(img);
    return isImage || images.length > 0;
  };
  const ingest = (records: MutationRecord[]): boolean => {
    for (const r of records) {
      const target = r.target as Element;
      if (r.type === "attributes") {
        if (r.attributeName === "src" && target.tagName === "IMG") {
          const img = target as HTMLImageElement;
          dirty.add(img);
          if (appidOf(img.src) || appidOf(r.oldValue ?? "")) {
            const item = target.closest(".Focusable");
            if (item) collect(item);
          }
        } else collect(target);
        continue;
      }
      let coverChanged = false;
      for (const node of [...Array.from(r.addedNodes), ...Array.from(r.removedNodes)]) {
        if (collect(node)) coverChanged = true;
      }
      // A collage can stop or start being a collection when another game's art moves.
      const item = coverChanged && target.closest(".Focusable");
      if (item) collect(item);
    }
    return records.length > 0;
  };

  const place = (faces: Map<HTMLElement, Face>, force: boolean) => {
    const hosts = new Set<HTMLElement>();
    const todo: Array<{ face: Face; key: string }> = [];
    for (const face of faces.values()) {
      hosts.add(face.host);
      const key = `${face.badge.label}|${face.badge.short}|${face.badge.state}`;
      if (!force && placed.get(face.host) === key && face.host.querySelector(`:scope > .${BADGE_CLASS}`)) continue;
      todo.push({ face, key });
    }
    for (const host of Array.from(placed.keys())) {
      if (hosts.has(host)) continue;
      placed.delete(host);
      clearBadge(host);
    }
    // Reads first, writes after: the layout is flushed once for the whole batch.
    const plans = todo.map(({ face }) => planBadge(face, view));
    todo.forEach(({ face, key }, i) => { placeBadge(face, plans[i]); placed.set(face.host, key); });
  };

  const pass = (fromTimer: boolean) => {
    idle = 0;
    if (stopped) return;
    ingest(observer.takeRecords());
    const now = Date.now();
    const due = fromTimer || (nextRecheckAt > 0 && now >= nextRecheckAt);
    // Art that was too small, hidden or collapsed can turn into a tile, and a placed pill's cover can hide or shrink,
    // without any node changing (a class flips).
    if (due) for (const [img, v] of verdicts) if (typeof v !== "string" || RECHECKED.has(v)) dirty.add(img);
    let changed = false;
    for (const img of Array.from(verdicts.keys())) {
      if (img.isConnected) continue;
      verdicts.delete(img);
      changed = true;
    }
    for (const img of Array.from(dirty)) {
      dirty.delete(img);
      const prev = verdicts.get(img);
      const appid = img.isConnected ? appidOf(img.src) : "";
      const badge = appid && !NOT_TILE.test(img.src) ? map[appid] : undefined;
      if (!badge || img.closest(`[${OWN_BADGE_ATTR}]`)) {
        if (verdicts.delete(img)) changed = true;
        continue;
      }
      const next = judge(img, badge, view, limit);
      verdicts.set(img, next);
      if (!prev || !sameVerdict(prev, next)) changed = true;
    }
    const faces = pickFaces(Array.from(verdicts.values()).filter((v): v is Face => typeof v !== "string"));
    place(faces, due || replan);
    replan = false;
    // Our own pills going in or out must not wake the observer again.
    observer.takeRecords();
    const skipped: Record<string, number> = {};
    let watch = faces.size;
    for (const v of verdicts.values()) {
      if (typeof v !== "string") continue;
      skipped[v] = (skipped[v] ?? 0) + 1;
      if (RECHECKED.has(v)) watch++;
    }
    lastScan = { labelled: Object.keys(map).length, images: verdicts.size, placed: faces.size, skipped };
    if (!watch) {
      if (recheckTimer) view.clearTimeout(recheckTimer);
      recheckTimer = 0;
      nextRecheckAt = 0;
      return;
    }
    // A mutation pass that changed no verdict leaves the pending re-check where it was; the backoff only grows when a re-check found nothing new.
    if (!due && !changed && recheckTimer) return;
    if (changed) recheckDelay = RECHECK_FIRST_MS;
    else if (due) recheckDelay = Math.min(recheckDelay * 2, RECHECK_MAX_MS);
    if (recheckTimer) view.clearTimeout(recheckTimer);
    nextRecheckAt = now + recheckDelay;
    recheckTimer = view.setTimeout(() => { recheckTimer = 0; pass(true); }, recheckDelay);
  };

  const wake = () => {
    if (stopped) return;
    const now = Date.now();
    if (!settleTimer) firstAt = now;
    else view.clearTimeout(settleTimer);
    // Keep waiting while input keeps mutating, but never longer than MAX_WAIT_MS in a row.
    const delay = Math.max(0, Math.min(SETTLE_MS, MAX_WAIT_MS - (now - firstAt)));
    settleTimer = view.setTimeout(() => {
      settleTimer = 0;
      if (win.requestIdleCallback) idle = win.requestIdleCallback(() => pass(false), { timeout: 500 });
      else pass(false);
    }, delay);
  };

  const observer = new win.MutationObserver((records: MutationRecord[]) => {
    if (ingest(records)) wake();
  });
  observer.observe(doc.body, { childList: true, subtree: true, attributes: true, attributeOldValue: true, attributeFilter: ["src", OWN_BADGE_ATTR] });
  for (const img of Array.from(doc.querySelectorAll<HTMLImageElement>(IMAGE_SELECTOR))) dirty.add(img);
  const onResize = () => {
    limit = view.innerWidth * 0.6;
    for (const img of verdicts.keys()) dirty.add(img);
    replan = true;
    wake();
  };
  view.addEventListener("resize", onResize);
  pass(false);

  return () => {
    stopped = true;
    observer.disconnect();
    view.removeEventListener("resize", onResize);
    if (settleTimer) view.clearTimeout(settleTimer);
    if (recheckTimer) view.clearTimeout(recheckTimer);
    if (idle && win.cancelIdleCallback) win.cancelIdleCallback(idle);
    for (const host of placed.keys()) clearBadge(host);
    for (const node of Array.from(doc.querySelectorAll(`.${BADGE_CLASS}`))) {
      if (node.parentElement) clearBadge(node.parentElement);
    }
    lastScan = null;
  };
}

/** Puts a pill on every tile showing a game's art, in Steam's library and in any theme that draws its own tiles. */
export const CoverBadges: FC = () => {
  const map = useCoverLabels();
  useEffect(() => {
    // Nothing to mark: the previous run's cleanup already removed the pills.
    if (!Object.keys(map).length) { lastScan = null; return; }
    const view = mainWindow();
    const doc = view?.document;
    if (!view || !doc?.body) return;
    let style = doc.getElementById(STYLE_ID);
    if (!style) {
      style = doc.createElement("style");
      style.id = STYLE_ID;
      doc.head.appendChild(style);
    }
    style.textContent = COVER_CSS;
    return startCoverScan(view, doc, map);
  }, [map]);
  return null;
};

/** A short pill over the running game naming the upscaler Panel installed. Draw-only: input stays with the game. */
export const InGameBadge: FC = () => {
  const { t } = useI18n();
  const map = useInstalls();
  const running = useRunningGame();
  const gameInFront = useGameInFront();
  const [mode, setMode] = useState(readInGameMode);
  const [inSection, setInSection] = useState(sectionOpen);
  const [ghostShot, setGhostShot] = useState(ghost);
  const [surface, setSurface] = useState<QamSurface | null>(null);
  const lastRunningAppid = useRef(running?.liveAppid ?? null);

  useEffect(() => subscribeQamSurface(setSurface), []);
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const badge = running ? map[String(running.liveAppid)] : undefined;
  useEffect(() => {
    const appid = running?.liveAppid ?? null;
    if (appid === lastRunningAppid.current) return;
    lastRunningAppid.current = appid;
    if (!appid) return;
    let active = true;
    refreshOverview(() => active).catch(() => {});
    return () => { active = false; };
  }, [running?.liveAppid]);
  const liveAppid = running ? String(running.liveAppid) : null;
  const [startOver, setStartOver] = useState(false);
  const sectionShown = inSection && !!surface?.visible;
  const reading = sectionShown || (gameInFront && (mode === "always" || (mode === "start" && !startOver)));
  const live_ = useOverlayLive(liveAppid, !!badge || !!(liveAppid && standaloneName(liveAppid)), reading);
  const { live, lossless, makoResolutionWarning, makoMultiplier, makoSpatial } = live_;
  // A spatial-only or idle runtime may not say which model it loaded; the profile's version still does.
  const makoLabel = live_.makoName ?? (running && makoLabels[String(running.liveAppid)]) ?? "Mako";
  const resolution = live?.resolution ? [live.resolution.render[1], live.resolution.output[1]] : null;
  const installedDll = badge?.engine === "dll" && badge.state === "not_run";
  const hasContent = installedDll || !!live || !!lossless || makoResolutionWarning || makoMultiplier !== null || !!makoSpatial;
  const observedFamily = live?.provider_family ?? null;
  const observedName = live?.provider_name ?? (observedFamily ? PROVIDER_NAMES[observedFamily] : null);
  const observedVersion = live?.provider_confidence === "log_provider" ? live.provider_version : null;
  const sparking = live?.provider_source === "dbsz_log";
  const observedScaler = sparking || live?.provider_source === "dlss_iv_log" || live?.provider_source === "dittosr_log" || live?.provider_source === "mhgu_log"
    || (badge && (!badge.engine || badge.engine === "optiscaler") && live?.provider_source === "optiscaler_log");
  const observedProvider = observedScaler && observedName
    ? [observedName, observedVersion, observedVersion && live.provider_model].filter(Boolean).join(" ")
    : null;
  const fallback = live ? live.fallback ?? null : badge?.fallback ?? null;
  const fsrProfile = !fallback && live?.provider_confidence !== "log_provider" && observedProvider === PROVIDER_NAMES.fsr
    ? badge?.fsrProfile : undefined;
  const scalerLabel = fallback ? fallbackLine(fallback, t)
    : observedProvider ?? (badge?.engine === "optiscaler" && live ? "OptiScaler" : badge?.label);
  const fgLabel = lossless
    ? `Lossless Scaling${lossless.model === "lsfg-4.0" ? " 4" : ""} ×${lossless.multiplier} · ${t("up.lsfg.flowScale")} ${Math.round(lossless.flow_scale * 100)} %`
    : sparking && live.fg ? "FSR FG"
    : badge?.fg ? t(`up.fg.pick.${badge.fgRoute ?? "optiscaler"}`) : badge?.modFg ?? null;
  // OptiScaler's own FG reading says nothing about the frame generation a mod runs.
  const fgState = badge?.fg && badge.fgRoute === "helixsr-fg" && !lossless
    ? t(live?.fg_provider_state === "loaded" ? "up.overlay.fgLoaded"
      : live?.fg_provider_state === "prepared" ? "up.overlay.fgPrepared" : "up.overlay.configured")
    : lossless || live?.fg == null || (!badge?.fg && !!badge?.modFg) ? t("up.overlay.configured") : live.fg ? t("up.overlay.generating") : t("up.overlay.paused");

  useEffect(() => {
    const update = () => {
      setMode(readInGameMode());
      setInSection(sectionOpen);
      setGhostShot(ghost);
    };
    update();
    listeners.add(update);
    return () => { listeners.delete(update); };
  }, []);

  useEffect(() => {
    let node: HTMLDivElement | null = null;
    const connect = () => {
      const doc = mainWindow()?.document;
      if (!doc?.body || (node?.ownerDocument === doc && node.isConnected)) return;
      node?.remove();
      doc.getElementById(HOST_ID)?.remove();
      node = doc.createElement("div");
      node.id = HOST_ID;
      doc.body.appendChild(node);
      setHost(node);
    };
    connect();
    const timer = setInterval(connect, 1500);
    return () => { clearInterval(timer); node?.remove(); };
  }, []);

  const topReach = useSyncExternalStore(onTopCentreReach, topCentreReach);
  const [startWindow, setStartWindow] = useState(false);
  const startedFor = useRef<number | null>(null);
  const startTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    startedFor.current = null;
    setStartWindow(false);
    setStartOver(false);
    const search = setTimeout(() => setStartOver(true), START_SEARCH_MS);
    return () => { clearTimeout(search); if (startTimer.current) clearTimeout(startTimer.current); };
  }, [running?.liveAppid]);
  useEffect(() => {
    if (!hasContent || !running || startedFor.current === running.liveAppid) return;
    startedFor.current = running.liveAppid;
    setStartWindow(true);
    startTimer.current = setTimeout(() => { setStartWindow(false); setStartOver(true); }, START_MS);
  }, [running?.liveAppid, hasContent]);

  const visible = hasContent && (sectionShown || (gameInFront && (mode === "always" || (mode === "start" && startWindow))));
  const scalerShown = !!observedProvider || (!!badge && (installedDll || !!live || !visible));
  if (!host) return null;
  const ghostShown = !!ghostShot && !!running;
  return (
    <>
      {(visible || ghostShown) && <OverGameComposition />}
      {ghostShown && createPortal(
        <>
          <img
            src={ghostShot!.image}
            style={{
              position: "fixed", inset: 0, width: "100%", height: "100%", objectFit: "cover",
              zIndex: 2147483000, pointerEvents: "none", opacity: ghostShot!.opacity,
            }}
          />
          <div style={{
            position: "fixed", bottom: 22, left: "50%", transform: "translateX(-50%)", zIndex: 2147483002,
            pointerEvents: "none", padding: "8px 16px", borderRadius: 999, background: "rgba(10,12,18,.8)",
            color: "#fff", font: "600 13px/16px 'Motiva Sans', Arial, sans-serif", whiteSpace: "nowrap",
            boxShadow: "inset 0 0 0 1px rgba(255,255,255,.16)",
          }}>
            {t("up.compare.ghostHint")}
          </div>
        </>,
        host,
      )}
      {(scalerShown || fgLabel || makoResolutionWarning || makoMultiplier !== null || makoSpatial) && createPortal(
        <div
          style={{
            // Top centre: Steam's performance overlay owns the top-left corner and the Quick Access Menu the right.
            // Opaque on purpose: over a running game the translucent fill showed as bare text on a Steam Deck.
            position: "fixed", top: topReach ? topReach + 6 : 10, left: "50%", zIndex: 2147483001, pointerEvents: "none",
            display: "flex", flexDirection: "column", alignItems: "center", gap: 4,
            color: theme.inGameBadge.text, whiteSpace: "nowrap",
            font: "600 11px/15px 'Motiva Sans', 'Noto Sans', Arial, sans-serif",
            opacity: visible ? 0.92 : 0, transform: visible ? "translate(-50%, 0)" : "translate(-50%, -6px)",
            transition: theme.inGameBadge.transition,
          }}
        >
          {scalerShown && <div style={badgePill}>
            <span style={fallback ? badgeWarning : undefined}>{scalerLabel}</span>
            {fsrProfile && <span style={badgeDetail}>{t("up.overlay.profile", { profile: fsrProfile })}</span>}
            {resolution && <span style={badgeResolution}>{resolution[0]}p → {resolution[1]}p</span>}
          </div>}
          {makoSpatial && <div style={badgePill}>
            <span>{makoLabel}</span><span style={badgeResolution}>{`${makoSpatial.render.join("×")} → ${makoSpatial.output.join("×")}`}</span>
          </div>}
          {makoResolutionWarning && <div style={{ ...badgePill, ...badgeWarning }}>
            {t("up.overlay.makoResolution")}
          </div>}
          {makoMultiplier !== null && <div style={badgePill}>
            <span>{`${live_.makoFgName ?? makoLabel}${makoMultiplier === "adaptive" ? "" : ` ×${makoMultiplier}`}`}</span><span style={badgeDetail}>{t("up.overlay.generating")}</span>
          </div>}
          {fgLabel && <div style={badgePill}>
            <span>{fgLabel}</span><span style={badgeDetail}>{fgState}</span>
          </div>}
        </div>,
        host,
      )}
    </>
  );
};

export function startUpscalerOverlays(): () => void {
  const stopCounterSession = startFpsCounterSession();
  const covers = registerGlobal("PanelDeControlUpscalerCovers", CoverBadges);
  const inGame = registerGlobal("PanelDeControlUpscalerInGame", InGameBadge);
  let stopped = false;
  let retry = 0;
  const load = (attempt: number) => {
    refreshOverview(() => !stopped).catch(() => {
      // Right after Steam starts the backend may not answer yet; covers would stay blank until Escaladores opened.
      if (stopped) return;
      retry = window.setTimeout(() => load(attempt + 1), OVERVIEW_RETRY_MS[Math.min(attempt, OVERVIEW_RETRY_MS.length - 1)]);
    });
  };
  load(0);
  // A job tracked after the Quick Access Menu closed finishes without Escaladores open to republish the overview.
  const stopJobs = onJobUpdate((update) => { if (update.finished) load(0); });
  return () => {
    stopped = true;
    stopJobs();
    stopCounterSession();
    window.clearTimeout(retry);
    inGame();
    covers();
  };
}
