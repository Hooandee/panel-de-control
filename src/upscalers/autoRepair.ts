import { recordAutoRepair } from "../api";
import { readRunningGame } from "../tdp/runningGame";
import { clearInstallRequest, startInstallJob, trackJob, waitForJobCompletion } from "./jobRunner";
import { UPSCALERS_OVERVIEW_EVENT, type UpscalerChoice, type UpscalersOverview } from "./types";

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

async function repair(appid: string, install: UpscalersOverview["installs"][string], signal: AbortSignal): Promise<void> {
  const { auto_repair_buildid: buildid } = install;
  if (!buildid) return;
  const liveAppid = Number(appid);
  if (!Number.isSafeInteger(liveAppid) || liveAppid <= 0 || readRunningGame()?.liveAppid === liveAppid) return;
  if (!await recordAutoRepair(appid, "pending", buildid).catch(() => false)) return;

  let result: "success" | "skipped" = "skipped";
  try {
    if (!signal.aborted && readRunningGame()?.liveAppid !== liveAppid) {
      const game = { appid, liveAppid, isNonSteam: false };
      const choice = keep(install.options, install.build);
      const job = await startInstallJob(game, { ...choice, auto_repair_buildid: buildid });
      trackJob(job, game, choice);
      try {
        await waitForJobCompletion(job.id);
      } finally {
        clearInstallRequest(appid, job.id);
      }
      result = "success";
    }
  } catch {
    // Background repair cannot approve a takeover or retry a failed install.
  }
  if (await recordAutoRepair(appid, result, buildid).catch(() => false)) {
    for (const listener of completionListeners) listener(appid);
  }
}

export function startAutoRepair(signal: AbortSignal): void {
  if (signal.aborted) return;
  let latest: UpscalersOverview | undefined;
  let working = false;

  async function drain(): Promise<void> {
    working = true;
    try {
      while (latest && !signal.aborted) {
        const overview = latest;
        latest = undefined;
        if (overview.job?.state === "running") continue;
        for (const [appid, install] of Object.entries(overview.installs)) {
          if (signal.aborted) break;
          if (install.auto_repair && install.status === "broken") await repair(appid, install, signal);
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
}
