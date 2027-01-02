import { Navigation } from "@decky/ui";

import { addUpscalerMod, addUpscalerUserFile, getMhguHdCandidates, getUpscalerModCandidates, getUpscalerUserFileCandidates, getUpscalersGame, installMhguHd } from "../api";
import { changeEclipse } from "./eclipseLaunch";
import { recordUiEvent } from "../system/uiEvents";
import { upscalerErrorCode } from "./errorCode";
import { trackJob, type JobGame } from "./jobRunner";
import { holdPage } from "./pageMemory";
import type { GameDetail, UserFile } from "./types";

const POLL_MS = 3000;
const LIMIT_MS = 15 * 60 * 1000;
// 1.8 GB on a slow connection, and the console may sleep halfway.
const HD_LIMIT_MS = 12 * 60 * 60 * 1000;

export type UserFileWatchEvent =
  | { type: "watching"; appid: string; dependency: string }
  | { type: "stopped"; appid: string; dependency: string }
  | { type: "refresh"; appid: string; dependency: null }
  | { type: "adopted"; appid: string; dependency: string; detail: GameDetail }
  | { type: "failed"; appid: string; dependency: string; code: string; path?: string };

/** Downloads that start their own change: the upscaler's import follow-up never runs after them. */
const OWN_JOB = new Set(["eclipse", "mhgu_hd"]);

/** Mods have no fixed content to check: a new archive counts once its size holds still between two looks. */
export const MOD_WATCH = "mod";

interface Found { path: string; size?: number; modified?: string; identity?: string }
export type AfterImport = (detail: GameDetail) => void;

// Steam may rename a completed duplicate back over the original path.
const fileKey = ({ path, modified }: Found) => `${path}\0${modified ?? ""}`;

interface Watch {
  appid: string;
  dependency: string;
  known: Set<string>;
  sizes: Map<string, number>;
  until: number;
  expired: string;
  timer: ReturnType<typeof setInterval>;
  busy: boolean;
  list: () => Promise<Found[]>;
  adopt: (path: string) => Promise<GameDetail>;
  ready?: AfterImport;
}

let watch: Watch | null = null;
let generation = 0;
const reinstall = new Set<string>();
const listeners = new Set<(event: UserFileWatchEvent) => void>();

export function updateImportAction(appid: string, ready: AfterImport, modRequired: boolean) {
  if (watch?.appid === appid && !OWN_JOB.has(watch.dependency)) {
    watch.ready = watch.dependency === MOD_WATCH && !modRequired ? undefined : ready;
  }
}

// Steam's browser closes the QAM and unmounts the cards: how a wait failed has to outlive them.
// The download that waited for a running game stays retryable while another one is watched for.
const failures = new Map<string, { code: string | null; download?: Found }>();

const watchKey = ({ appid, dependency }: { appid: string; dependency: string | null }) => `${appid}:${dependency}`;

export const watchFailure = (appid: string, dependency: string): string | null => failures.get(`${appid}:${dependency}`)?.code ?? null;

/** Keeps any download that can still be retried. */
export function recordWatchFailure(appid: string, dependency: string, code: string | null): void {
  const key = `${appid}:${dependency}`;
  const download = failures.get(key)?.download;
  if (code || download) failures.set(key, { code, download });
  else failures.delete(key);
}

export const canRetryEclipse = (appid: string) => !!failures.get(`${appid}:eclipse`)?.download;

export async function retryEclipse(appid: string): Promise<GameDetail | null> {
  const key = `${appid}:eclipse`;
  const file = failures.get(key)?.download;
  if (!file?.identity) return null;
  const { candidates } = await getUpscalerModCandidates(appid);
  if (failures.get(key)?.download !== file) return null;
  const changed = () => {
    failures.delete(key);
    recordUiEvent("upscalers", "file_watch", { appid, dependency: "eclipse", event: "download_changed" }, false);
    return null;
  };
  if (!candidates.some(candidate => fileKey(candidate) === fileKey(file) && candidate.size === file.size
    && candidate.identity === file.identity)) return changed();
  recordUiEvent("upscalers", "file_watch", { appid, dependency: "eclipse", event: "retry" });
  try {
    const detail = await changeEclipse(appid, file.path, file.identity);
    if (failures.get(key)?.download === file) failures.delete(key);
    return detail;
  } catch (error) {
    const code = upscalerErrorCode(error);
    if (failures.get(key)?.download === file) {
      if (code === "mod_download_changed") return changed();
      emit({ type: "failed", appid, dependency: "eclipse", code }, code === "game_running" || code === "busy" ? file : undefined);
    }
    throw error;
  }
}

export const forgetWatchFailure = (appid: string, dependency: string): void => { failures.delete(`${appid}:${dependency}`); };

/** A file picked by hand closes the QAM too: its refusal has to reach the card that comes back. */
export function reportFileFailure(appid: string, dependency: string, code: string): void {
  emit({ type: "failed", appid, dependency, code });
}

function emit(event: UserFileWatchEvent, download?: Found): void {
  const key = watchKey(event);
  if (event.type === "failed") failures.set(key, { code: event.code, download });
  else if (event.type === "watching") recordWatchFailure(event.appid, event.dependency, null);
  else if (event.type === "adopted") failures.delete(key);
  // Never the file's path.
  recordUiEvent("upscalers", "file_watch", { appid: event.appid, dependency: event.dependency, event: event.type,
    ...(event.type === "failed" ? { code: event.code } : {}) }, event.type !== "failed");
  for (const listener of listeners) listener(event);
}

function stop(): Watch | null {
  const current = watch;
  if (current) clearInterval(current.timer);
  watch = null;
  return current;
}

export function onUserFileWatch(listener: (event: UserFileWatchEvent) => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function watchingFor(appid: string, dependency: string): boolean {
  return watch?.appid === appid && watch.dependency === dependency;
}

/** A changed file still has to go into the installed game: GameView reinstalls once the game and any job allow it. */
export function markPendingReinstall(appid: string): void {
  reinstall.add(appid);
}

/** Consumed once. */
export function takePendingReinstall(appid: string): boolean {
  return reinstall.delete(appid);
}

export function cancelUserFileWatch(): void {
  generation++;
  const current = stop();
  if (current) emit({ type: "stopped", appid: current.appid, dependency: current.dependency });
}

async function tick(): Promise<void> {
  const current = watch;
  if (!current || current.busy) return;
  if (Date.now() > current.until) {
    stop();
    emit({ type: "failed", appid: current.appid, dependency: current.dependency, code: current.expired }, failures.get(watchKey(current))?.download);
    return;
  }
  current.busy = true;
  try {
    const candidates = await current.list();
    if (watch !== current) return;
    // A half-written user file doesn't open as an archive yet; a mod waits until its size stops changing.
    const fresh = candidates.find((candidate) => {
      const key = fileKey(candidate);
      if (current.known.has(key)) return false;
      if (candidate.size === undefined) return true;
      const before = current.sizes.get(key);
      current.sizes.set(key, candidate.size);
      return before === candidate.size && candidate.size > 0;
    });
    if (!fresh) return;
    let detail: GameDetail;
    try {
      detail = await current.adopt(fresh.path);
    } catch (error) {
      const code = upscalerErrorCode(error);
      if (watch !== current || code === "busy") return;
      stop();
      const retryable = current.dependency === "eclipse" && code === "game_running" && fresh.identity && fresh.modified && fresh.size;
      emit({ type: "failed", appid: current.appid, dependency: current.dependency, code, path: fresh.path }, retryable ? fresh : failures.get(watchKey(current))?.download);
      return;
    }
    if (watch !== current) {
      emit({ type: "refresh", appid: current.appid, dependency: null });
      return;
    }
    stop();
    current.ready?.(detail);
    if (detail.install && !OWN_JOB.has(current.dependency)) reinstall.add(current.appid);
    emit({ type: "adopted", appid: current.appid, dependency: current.dependency, detail });
  } catch {
    /* the next tick tries again */
  } finally {
    current.busy = false;
  }
}

/** Opens the file's download page in Steam's browser and picks the archive up as soon as it lands in Downloads. */
async function startWatch(appid: string, dependency: string, url: string, list: Watch["list"], adopt: Watch["adopt"], ready?: AfterImport,
  limit = { ms: LIMIT_MS, expired: "watch_expired" }): Promise<void> {
  cancelUserFileWatch();
  const press = generation;
  let known: Set<string>;
  try {
    known = new Set((await list()).map(fileKey));
  } catch (error) {
    if (press === generation) emit({ type: "failed", appid, dependency, code: upscalerErrorCode(error) }, failures.get(watchKey({ appid, dependency }))?.download);
    return;
  }
  if (press !== generation) return;
  watch = { appid, dependency, known, sizes: new Map(), until: Date.now() + limit.ms, expired: limit.expired, timer: setInterval(() => void tick(), POLL_MS), busy: false, list, adopt, ready };
  emit({ type: "watching", appid, dependency });
  // Steam's browser closes the QAM: the game page comes back with the panel.
  holdPage();
  Navigation.NavigateToExternalWeb(url);
}

export function downloadUserFile(appid: string, file: Pick<UserFile, "id" | "page_url" | "download_url">, ready?: AfterImport): Promise<void> {
  return startWatch(appid, file.id, file.download_url ?? file.page_url,
    async () => (await getUpscalerUserFileCandidates(file.id)).candidates,
    (path) => addUpscalerUserFile(appid, file.id, path), ready);
}

/** Opens the mod's download page in Steam's browser and adds the archive once it lands in Downloads. */
export function downloadMod(appid: string, url: string, ready?: AfterImport): Promise<void> {
  return startWatch(appid, MOD_WATCH, url,
    async () => (await getUpscalerModCandidates(appid)).candidates,
    (path) => addUpscalerMod(appid, path), ready);
}

export function downloadEclipse(appid: string, url: string): Promise<void> {
  const filename = decodeURIComponent(new URL(url).pathname.split("/").pop() ?? "");
  const nexus = /^\d+$/.test(filename) ? new RegExp(`[- ]${filename}[- ]`) : null;
  return startWatch(appid, "eclipse", url,
    async () => (await getUpscalerModCandidates(appid)).candidates.filter(candidate => nexus
      ? nexus.test(candidate.filename)
      : candidate.filename.replace(/ \(\d+\)(?=\.(7z|zip|rar)$)/i, "") === filename),
    (path) => changeEclipse(appid, path));
}

/** The HD pack's page: once its ZIP or installer is in Downloads, the backend unpacks it as a job with progress. */
export const MHGU_HD_WATCH = "mhgu_hd";

export function downloadMhguHd(game: JobGame, url: string): Promise<void> {
  return startWatch(game.appid, MHGU_HD_WATCH, url,
    async () => (await getMhguHdCandidates(game.appid)).candidates,
    async (path) => {
      trackJob(await installMhguHd(game.appid, path), game);
      return getUpscalersGame(game.appid);
    }, undefined, { ms: HD_LIMIT_MS, expired: "mhgu_hd_expired" });
}

/** A pack already in Downloads needs no page. */
export async function installFoundMhguHd(game: JobGame): Promise<boolean> {
  const [found] = (await getMhguHdCandidates(game.appid)).candidates;
  if (!found) return false;
  trackJob(await installMhguHd(game.appid, found.path), game);
  return true;
}
