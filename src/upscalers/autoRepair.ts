import { getUpscalersGame, getUpscalersJob, getUpscalersOverview, recordAutoRepair } from "../api";
import { createGameSessionPort } from "../platform/gameSessions";
import { readRunningGame } from "../tdp/runningGame";
import { upscalerErrorCode } from "./errorCode";
import { startInstallJob, trackJob, waitForJobCompletion, type JobGame } from "./jobRunner";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import { prepareScalerTransition } from "./scalerTransition";
import { UPSCALERS_OVERVIEW_EVENT, type AutoCorrection, type AutomaticUpscalerJob, type AutoRepairResult, type UpscalerChoice, type UpscalerJob, type UpscalersOverview } from "./types";

const SESSION_SETTLE_MS = 2500;
const DEFERRED_MARK_SETTLE_MS = 35000;
const DISCOVERY_MS = 60000;

const completionListeners = new Set<(appid: string) => void>();

export function onAutoRepairFinished(listener: (appid: string) => void): () => void {
  completionListeners.add(listener);
  return () => { completionListeners.delete(listener); };
}

type Install = UpscalersOverview["installs"][string];

function keep(install: Install): UpscalerChoice {
  return {
    quality: null, sharpness: null, fg: "off", fg_route: null, model: null,
    ...install.options, build: install.build, proxy: install.proxy,
  };
}

function installOutcome(error: unknown): false | undefined {
  const code = upscalerErrorCode(error);
  if (code === "job_replaced" || code === "job_status_unavailable") return undefined;
  return false;
}

async function reinstall(game: JobGame, choice: UpscalerChoice, signal: AbortSignal): Promise<boolean | undefined> {
  if (signal.aborted || readRunningGame()?.liveAppid === game.liveAppid) return false;
  try {
    const job = await startInstallJob(game, choice, undefined, undefined, signal);
    await waitForJobCompletion(job.id);
    return true;
  } catch (error) {
    return installOutcome(error);
  }
}

async function finish(appid: string, operation: AutomaticUpscalerJob, success: boolean | undefined): Promise<void> {
  if (success === undefined) return;
  const result: AutoRepairResult = operation.kind === "repair"
    ? success ? "success" : "skipped"
    : success ? "correction_success" : "correction_skipped";
  if (await withUpscalerRpcDeadline(recordAutoRepair(appid, result, operation.token)).catch(() => false)) {
    for (const listener of completionListeners) listener(appid);
  }
}

async function repair(game: JobGame, install: Install, signal: AbortSignal): Promise<void> {
  const { auto_repair_buildid: buildid } = install;
  if (!buildid || !await withUpscalerRpcDeadline(recordAutoRepair(game.appid, "pending", buildid)).catch(() => false)) return;
  const success = await reinstall(game, { ...keep(install), auto_repair_buildid: buildid }, signal);
  await finish(game.appid, { kind: "repair", token: buildid }, success);
}

async function correct(game: JobGame, build: string, correction: AutoCorrection, signal: AbortSignal): Promise<void> {
  const { ticket, from, to, state } = correction;
  if (!await withUpscalerRpcDeadline(recordAutoRepair(game.appid, "correction_pending", ticket)).catch(() => false)) return;
  let success: boolean | undefined = false;
  try {
    const current = (await withUpscalerRpcDeadline(getUpscalersGame(game.appid))).install;
    if (current?.build === build) {
      const choice = { ...current.options, ...(state === "rollback_pending" ? from : to), build, auto_correction_ticket: ticket };
      success = await reinstall(game, choice, signal);
    }
  } catch (error) {
    success = installOutcome(error);
  }
  await finish(game.appid, { kind: "correction", token: ticket }, success);
}

function watchGameExits(signal: AbortSignal, refresh: () => void): void {
  const sessions = createGameSessionPort();
  let active = sessions.current()?.liveAppid;
  let sessionTimer: ReturnType<typeof setTimeout>;
  let deferredMarkTimer: ReturnType<typeof setTimeout>;
  const stop = sessions.subscribe((game) => {
    if (active !== undefined && active !== game?.liveAppid) {
      clearTimeout(sessionTimer);
      clearTimeout(deferredMarkTimer);
      sessionTimer = setTimeout(refresh, SESSION_SETTLE_MS);
      deferredMarkTimer = setTimeout(refresh, DEFERRED_MARK_SETTLE_MS);
    }
    active = game?.liveAppid;
  });
  signal.addEventListener("abort", () => {
    stop();
    clearTimeout(sessionTimer);
    clearTimeout(deferredMarkTimer);
  }, { once: true });
}

function isPendingJob(job: UpscalerJob, install: Install | undefined): job is UpscalerJob & { automatic: AutomaticUpscalerJob } {
  const operation = job.automatic;
  if (!operation || !install) return false;
  if (operation.kind === "repair") {
    return install.auto_repair_attempt?.buildid === operation.token && install.auto_repair_attempt.result === "pending";
  }
  const correction = install.auto_correction;
  return correction?.ticket === operation.token && (correction.state === "applying" || correction.state === "rolling_back");
}

export function startAutoRepair(signal: AbortSignal): void {
  if (signal.aborted) return;
  let latest: UpscalersOverview | undefined;
  let working = false;
  let refreshing = false;
  let completedJob: { id: string; success: boolean } | undefined;
  const handledRecoveries = new Set<string>();

  const refresh = () => {
    if (signal.aborted || refreshing) return;
    refreshing = true;
    void withUpscalerRpcDeadline(getUpscalersOverview()).catch(() => undefined).finally(() => { refreshing = false; });
  };

  async function resume(job: UpscalerJob & { automatic: AutomaticUpscalerJob }, game: JobGame): Promise<void> {
    if (completedJob?.id !== job.id) {
      trackJob(job, game);
      const success = await waitForJobCompletion(job.id).then(() => true, installOutcome);
      if (success === undefined) return;
      completedJob = { id: job.id, success };
    }
    await finish(game.appid, job.automatic, completedJob.success);
  }

  async function drain(): Promise<void> {
    working = true;
    try {
      while (latest && !signal.aborted) {
        const overview = latest;
        latest = undefined;
        const previousJob = overview.job;
        if (previousJob && isPendingJob(previousJob, overview.installs[previousJob.appid])) {
          const shortcut = overview.installs[previousJob.appid]?.auto_correction?.shortcut ?? false;
          const liveAppid = Number(previousJob.appid);
          if (Number.isSafeInteger(liveAppid) && liveAppid > 0) {
            await resume(previousJob, { appid: previousJob.appid, liveAppid, isNonSteam: shortcut });
          }
        }
        if (previousJob?.state === "running") continue;
        for (const [appid, install] of Object.entries(overview.installs)) {
          if (signal.aborted) break;
          const correction = install.auto_correction;
          const recovery = install.auto_recovery;
          const needsRepair = install.auto_repair && install.status === "broken";
          const needsCorrection = correction?.state === "pending" || correction?.state === "rollback_pending";
          if (!recovery && !needsRepair && !needsCorrection) continue;
          const liveAppid = Number(appid);
          if (!Number.isSafeInteger(liveAppid) || liveAppid <= 0 || readRunningGame()?.liveAppid === liveAppid) continue;
          const currentJob = await withUpscalerRpcDeadline(getUpscalersJob()).catch(() => undefined);
          if (signal.aborted || currentJob === undefined || currentJob?.state === "running") break;
          if (recovery) {
            const key = `${appid}:${recovery.kind}:${recovery.token}`;
            if (handledRecoveries.has(key)) continue;
            try {
              await prepareScalerTransition({ appid, liveAppid, isNonSteam: recovery.shortcut }, "installed", true, false, { recoveryToken: recovery.token });
              handledRecoveries.add(key);
            } catch (error) {
              const code = upscalerErrorCode(error);
              if (code !== "running" && code !== "busy" && code !== "job_status_unavailable") handledRecoveries.add(key);
              if (code === "transition_recovered") refresh();
            }
          } else if (needsRepair) {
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
    latest = detail;
    if (!working) void drain();
  }, { signal });
  watchGameExits(signal, refresh);
  const discovery = setInterval(() => { if (!readRunningGame()) refresh(); }, DISCOVERY_MS);
  signal.addEventListener("abort", () => clearInterval(discovery), { once: true });
  refresh();
}
