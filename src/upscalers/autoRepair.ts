import { getUpscalersGame, getUpscalersOverview, recordAutoRepair } from "../api";
import { createGameSessionPort } from "../platform/gameSessions";
import { readRunningGame } from "../tdp/runningGame";
import { clearInstallRequest, startInstallJob, trackJob, waitForJobCompletion, type JobGame } from "./jobRunner";
import { UPSCALERS_OVERVIEW_EVENT, type AutoCorrection, type AutoRepairResult, type UpscalerChoice, type UpscalersOverview } from "./types";

const SESSION_SETTLE_MS = 2500;
const DEFERRED_MARK_SETTLE_MS = 35000;

const completionListeners = new Set<(appid: string) => void>();

export function onAutoRepairFinished(listener: (appid: string) => void): () => void {
  completionListeners.add(listener);
  return () => { completionListeners.delete(listener); };
}

function keep(options: Partial<UpscalerChoice> | undefined, build: string): UpscalerChoice {
  return {
    build, quality: options?.quality ?? null, sharpness: options?.sharpness ?? "soft",
    fg: options?.fg ?? "off", fg_route: options?.fg_route ?? null, model: options?.model ?? null,
    ...(options?.vulkan_native === true ? { vulkan_native: true } : {}),
  };
}

async function reinstall(
  game: JobGame, choice: UpscalerChoice, ticket: Pick<UpscalerChoice, "auto_repair_buildid" | "auto_correction_ticket">, signal: AbortSignal,
): Promise<boolean> {
  if (signal.aborted || readRunningGame()?.liveAppid === game.liveAppid) return false;
  const job = await startInstallJob(game, { ...choice, ...ticket });
  trackJob(job, game, choice);
  try {
    await waitForJobCompletion(job.id);
    return true;
  } finally {
    clearInstallRequest(game.appid, job.id);
  }
}

async function finish(appid: string, result: AutoRepairResult, token: string): Promise<void> {
  if (await recordAutoRepair(appid, result, token).catch(() => false)) {
    for (const listener of completionListeners) listener(appid);
  }
}

async function repair(game: JobGame, install: UpscalersOverview["installs"][string], signal: AbortSignal): Promise<void> {
  const { auto_repair_buildid: buildid } = install;
  if (!buildid || !await recordAutoRepair(game.appid, "pending", buildid).catch(() => false)) return;
  const success = await reinstall(game, keep(install.options, install.build), { auto_repair_buildid: buildid }, signal).catch(() => false);
  await finish(game.appid, success ? "success" : "skipped", buildid);
}

async function correct(game: JobGame, build: string, correction: AutoCorrection, signal: AbortSignal): Promise<void> {
  const { ticket, from, to, state } = correction;
  if (!await recordAutoRepair(game.appid, "correction_pending", ticket).catch(() => false)) return;
  let success = false;
  try {
    const current = (await getUpscalersGame(game.appid)).install;
    if (current?.build === build) {
      const choice = { ...current.options, ...(state === "rollback_pending" ? from : to), build };
      success = await reinstall(game, choice, { auto_correction_ticket: ticket }, signal);
    }
  } catch {
    // Background correction cannot approve a takeover or retry a failed install.
  }
  await finish(game.appid, success ? "correction_success" : "correction_skipped", ticket);
}

function watchGameExits(signal: AbortSignal): void {
  const sessions = createGameSessionPort();
  let wasPlaying = !!sessions.current();
  let sessionTimer: ReturnType<typeof setTimeout>;
  let deferredMarkTimer: ReturnType<typeof setTimeout>;
  const refreshAfterExit = () => {
    if (!signal.aborted && !sessions.current()) void getUpscalersOverview().catch(() => undefined);
  };
  const stop = sessions.subscribe((game) => {
    clearTimeout(sessionTimer);
    clearTimeout(deferredMarkTimer);
    if (wasPlaying && !game) {
      sessionTimer = setTimeout(refreshAfterExit, SESSION_SETTLE_MS);
      // The backend defers marks for short sessions to let launcher restarts settle.
      deferredMarkTimer = setTimeout(refreshAfterExit, DEFERRED_MARK_SETTLE_MS);
    }
    wasPlaying = !!game;
  });
  signal.addEventListener("abort", () => {
    stop();
    clearTimeout(sessionTimer);
    clearTimeout(deferredMarkTimer);
  }, { once: true });
}

export function startAutoRepair(signal: AbortSignal): void {
  if (signal.aborted) return;
  let latest: UpscalersOverview | undefined;
  let working = false;
  let watching = false;

  async function drain(): Promise<void> {
    working = true;
    try {
      while (latest && !signal.aborted) {
        const overview = latest;
        latest = undefined;
        if (overview.job?.state === "running") continue;
        for (const [appid, install] of Object.entries(overview.installs)) {
          if (signal.aborted) break;
          const correction = install.auto_correction;
          const needsRepair = install.auto_repair && install.status === "broken";
          const needsCorrection = correction?.state === "pending" || correction?.state === "rollback_pending";
          if (!needsRepair && !needsCorrection) continue;
          const liveAppid = Number(appid);
          if (!Number.isSafeInteger(liveAppid) || liveAppid <= 0 || readRunningGame()?.liveAppid === liveAppid) continue;
          if (needsRepair) {
            await repair({ appid, liveAppid, isNonSteam: false }, install, signal);
          } else if (needsCorrection) {
            await correct({ appid, liveAppid, isNonSteam: correction.shortcut }, install.build, correction, signal);
          }
        }
      }
    } finally {
      working = false;
    }
  }

  window.addEventListener(UPSCALERS_OVERVIEW_EVENT, ({ detail }) => {
    if (!watching && Object.keys(detail.installs).length > 0) {
      watchGameExits(signal);
      watching = true;
    }
    latest = detail;
    if (!working) void drain();
  }, { signal });
}
