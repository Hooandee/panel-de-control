import { readRunningGame } from "../tdp/runningGame";
import { analyticsConsent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";
import { startInstallJob, trackJob, waitForJobCompletion, type JobGame } from "./jobRunner";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import type { UpscalerChoice } from "./types";

/**
 * A new version or model chosen while its game runs. The game holds OptiScaler's files open, so the install waits for
 * the game to close; it then runs on its own, page open or not, one game at a time.
 */
interface Pending {
  game: JobGame;
  choice: UpscalerChoice;
  /** True while it waits for Steam to bring the Windows build; false once that wait is over. */
  windows?: boolean;
}

/** Reads whether the Windows build a queued game waits for is on disk; attached by the plugin to keep this module light. */
export type WindowsState =
  | { state: "waiting" }
  | { state: "ready"; choice: UpscalerChoice }
  /** The wait is over without an install; `code` is told to the player. An `unsure` one has to hold for a while. */
  | { state: "over"; code: string | null; unsure?: boolean };
type WindowsProbe = (game: JobGame) => Promise<WindowsState>;
let windowsProbe: WindowsProbe | null = null;
export function setWindowsProbe(probe: WindowsProbe): void {
  windowsProbe = probe;
}

const STORAGE_KEY = "pdc-upscalers-pending-installs";
const POLL_MS = 2000;
const WINDOWS_POLL_MS = 10_000;
let windowsCheckedAt = 0;
const UNSURE_CHECKS = 6;
const unsure = new Map<string, number>();
// The game is still closing, another job holds the service, or a checkpoint is being recovered: try again shortly.
const TRANSIENT = new Set(["running", "busy", "transition_recovered", "transition_pending", "download_failed", "updating"]);
const pending = new Map<string, Pending>();
const failures = new Map<string, string>();
const restarting = new Set<string>();
const listeners = new Set<() => void>();
let watcher: ReturnType<typeof setInterval> | null = null;
let working = false;
let restored = false;
let dismounted = false;

function persist(): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...pending.values()]));
  } catch { /* storage is a convenience: the in-memory queue still applies */ }
}

function restore(): void {
  if (restored) return;
  restored = true;
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as Pending[];
    for (const item of Array.isArray(saved) ? saved : []) {
      if (item?.game?.appid && item.choice?.build && !pending.has(item.game.appid)) {
        item.game.consent = null;
        pending.set(item.game.appid, item);
      }
    }
  } catch { /* unreadable storage: nothing queued */ }
  if (pending.size) watch();
}

function notify(): void {
  for (const listener of listeners) listener();
}

async function run(item: Pending): Promise<void> {
  const retryable = item.windows === false ? new Set([...TRANSIENT, "update_pending"]) : TRANSIENT;
  const job = await startInstallJob({ ...item.game, retryable }, item.choice);
  trackJob(job, item.game, item.choice);
  await waitForJobCompletion(job.id);
}

async function attempt(item: Pending): Promise<void> {
  try {
    await run(item);
    failures.delete(item.game.appid);
  } catch (error) {
    const code = upscalerErrorCode(error);
    if (item.windows === false && code === "update_pending") {
      if (!pending.has(item.game.appid)) put({ ...item, windows: true });
    } else if (TRANSIENT.has(code)) {
      if (!pending.has(item.game.appid)) put(item);
    } else {
      failures.set(item.game.appid, code);
      notify();
    }
    throw error;
  }
}

async function checkWindows(item: Pending): Promise<void> {
  const { appid } = item.game;
  const result = await (windowsProbe ? withUpscalerRpcDeadline(windowsProbe(item.game)) : null)?.catch(() => null);
  if (!result || pending.get(appid) !== item) return;
  if (result.state === "over" && result.unsure) {
    const checks = (unsure.get(appid) ?? 0) + 1;
    unsure.set(appid, checks);
    if (checks < UNSURE_CHECKS) return;
  }
  unsure.delete(appid);
  if (result.state === "ready") put({ game: item.game, choice: result.choice, windows: false });
  if (result.state === "over") {
    if (result.code) failures.set(appid, result.code);
    take(appid);
  }
}

function watch(): void {
  if (watcher || dismounted) return;
  watcher = setInterval(() => {
    if (working) return;
    const running = readRunningGame()?.liveAppid;
    const ready = [...pending.values()].filter((item) => item.game.liveAppid !== running && !restarting.has(item.game.appid));
    const next = ready.find((item) => !item.windows);
    if (!next && ready.length && Date.now() - windowsCheckedAt >= WINDOWS_POLL_MS) {
      windowsCheckedAt = Date.now();
      working = true;
      void Promise.all(ready.map(checkWindows)).finally(() => { working = false; });
      return;
    }
    if (next) {
      working = true;
      take(next.game.appid);
      void attempt(next).catch(() => undefined).finally(() => {
        working = false;
        if (!pending.size) stop();
      });
    }
    if (!pending.size && !working) stop();
  }, POLL_MS);
}

function stop(): void {
  if (watcher) clearInterval(watcher);
  watcher = null;
}

function put(item: Pending): void {
  pending.set(item.game.appid, item);
  persist();
  notify();
  watch();
}

function take(appid: string): Pending | undefined {
  const item = pending.get(appid);
  pending.delete(appid);
  persist();
  notify();
  return item;
}

/** Called when the plugin loads: a queue left by a reload or a Steam restart still installs. */
export function resumePendingInstalls(): void {
  dismounted = false;
  restore();
  if (pending.size) watch();
}

/** Called when the plugin unloads: the copy that loads next owns the saved queue. */
export function stopPendingInstalls(): void {
  dismounted = true;
  stop();
}

export function queueForGameExit(game: JobGame, choice: UpscalerChoice): void {
  restore();
  failures.delete(game.appid);
  const { consent = analyticsConsent() } = game;
  put({ game: { ...game, consent }, choice });
}

export function queueForWindowsVersion(game: JobGame, choice: UpscalerChoice): void {
  restore();
  failures.delete(game.appid);
  const { consent = analyticsConsent() } = game;
  put({ game: { ...game, consent }, choice, windows: true });
}

export function waitingForWindows(appid: string): boolean {
  restore();
  return !!pending.get(appid)?.windows;
}

export function pendingInstall(appid: string): UpscalerChoice | null {
  restore();
  return pending.get(appid)?.choice ?? null;
}

/** The last queued install that failed for good, once. */
export function takePendingFailure(appid: string): string | null {
  const code = failures.get(appid) ?? null;
  failures.delete(appid);
  return code;
}

export function cancelPendingInstall(appid: string): void {
  if (pending.has(appid)) take(appid);
  if (!pending.size && !working) stop();
}

/** Reserves the game's queued install for a restart, so the background watcher leaves it alone. */
export function holdForRestart(appid: string): () => void {
  restarting.add(appid);
  return () => { restarting.delete(appid); };
}

/** For a restart: the game is already closed, so the queued install runs now and the game opens afterwards. */
export async function runPendingInstall(appid: string): Promise<void> {
  if (pending.get(appid)?.windows) return;
  while (working && !pending.has(appid)) await new Promise((resolve) => setTimeout(resolve, 250));
  const item = take(appid);
  if (item) await attempt(item);
}

export function onPendingInstalls(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
