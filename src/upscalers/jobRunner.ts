import { builds } from "../../shared/upscalers/catalog.json";
import { adoptForeignUpscaler, getUpscalerLaunchReceipt, getUpscalersGame, getUpscalersJob, installUpscaler, restoreForeignUpscaler, uninstallUpscaler, recordUpscalerArgs, type MakoProfile } from "../api";
import { afterRecovery, prepareScalerTransition, type ScalerTransition } from "./scalerTransition";
import { saveMakoProfile } from "./makoProfile";
import { launchAfterJob } from "./model";
import { applyManagedLaunch } from "./managedLaunch";
import { readAppDetails } from "../launch/steamApi";
import { parse, SKYRIM_STEAM_APP_ID, SKSE_WRAPPER } from "../launch/compose";
import { geOverlaps, geUpgradesFor, planLaunchOverlay, readableGeLaunch, type GeLaunchPlan, type GeUpgrade } from "./launchOwnership";
import { upscalerErrorCode } from "./errorCode";
import { scalerFailure, scalerFeature } from "../system/featureAnalytics";
import { analyticsConsent, trackProductEvent, type Consent } from "../system/productAnalytics";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import type { UpscalerChoice, UpscalerJob } from "./types";

const POLL_MS = 250;
const MAX_MISSED_STATUS_READS = 3;
/** Someone is waiting for it on the page: this long without any answer. */
const MANUAL_SILENCE_MS = 60_000;

export interface JobGame { appid: string; liveAppid: number; isNonSteam: boolean; retryable?: ReadonlySet<string>; consent?: Consent }
export type JobNotice = { key: string; params?: Record<string, string | number> } | null;
export interface JobUpdate { job: UpscalerJob; finished: boolean; notice: JobNotice }

const listeners = new Set<(update: JobUpdate) => void>();
const tracked = new Set<string>();
const transitions = new Map<string, ScalerTransition>();
const installRequests = new Map<string, { jobId: string; choice: UpscalerChoice }>();
const unseenNotices = new Map<string, { jobId: string; notice: NonNullable<JobNotice> }>();

/** The last job's closing notice for this game, handed out once, so a page opened later still shows it. */
export function takeJobNotice(appid: string): JobNotice {
  const entry = unseenNotices.get(appid);
  unseenNotices.delete(appid);
  return entry?.notice ?? null;
}

export function readInstallRequest(appid: string, jobId?: string): UpscalerChoice | null {
  const request = installRequests.get(appid);
  return request && (jobId === undefined || request.jobId === jobId) ? { ...request.choice } : null;
}

export function readInstallJobId(appid: string): string | undefined {
  return installRequests.get(appid)?.jobId;
}

export function clearInstallRequest(appid: string, jobId: string): void {
  if (installRequests.get(appid)?.jobId === jobId) installRequests.delete(appid);
}

type ConfirmGeTakeover = (upgrades: GeUpgrade[]) => Promise<boolean>;

async function readGeLaunch(game: JobGame, requested: GeUpgrade[], appid?: string): Promise<string> {
  const details = await readAppDetails(game.liveAppid).catch(() => null);
  if (typeof details?.launch !== "string" || details.launchKnown === false || !readableGeLaunch(details.launch, requested, appid)) throw new Error("ge_upgrade_unreadable");
  return details.launch;
}

async function currentGeOverlaps(game: JobGame, requested: GeUpgrade[]) {
  const appid = game.isNonSteam ? undefined : game.appid;
  const launch = await readGeLaunch(game, requested, appid);
  const related = requested.some((key) => parse(launch, appid).envs.some((entry) => entry.name === key));
  const previous = related ? await getUpscalerLaunchReceipt(game.appid, "upscaler") : null;
  return geOverlaps(launch, requested, previous, appid);
}

export async function preflightGe(game: JobGame, choice: UpscalerChoice, confirm?: ConfirmGeTakeover, approved?: GeLaunchPlan): Promise<GeLaunchPlan | undefined> {
  const requested = geUpgradesFor(choice);
  if (!requested.length) return undefined;
  const overlaps = await currentGeOverlaps(game, requested);
  const external = overlaps.filter(({ owned }) => !owned);
  if (approved) {
    if (overlaps.some(({ name, value, owned }) => approved.expected[name] !== value || (!owned && approved.owned?.includes(name)))) {
      throw new Error("ge_upgrade_conflict");
    }
  } else if (external.length) {
    if (!confirm) throw new Error("ge_upgrade_conflict");
    if (!(await confirm(external.map(({ name }) => name)))) throw new Error("ge_upgrade_cancelled");
  }
  return {
    requested, expected: Object.fromEntries(overlaps.map(({ name, value }) => [name, value])),
    owned: overlaps.filter(({ owned }) => owned).map(({ name }) => name),
  };
}

export async function needsGeFrameGenInstall(game: JobGame, enabled: boolean, build?: string): Promise<boolean> {
  const requested: GeUpgrade[] = ["PROTON_MLFG_UPGRADE"];
  if (build?.startsWith("fsr-4")) requested.push("PROTON_FSR4_UPGRADE");
  const overlaps = await currentGeOverlaps(game, requested);
  return overlaps.some(({ name, owned }) => name === "PROTON_MLFG_UPGRADE" ? enabled !== owned : !owned);
}

export async function startInstallJob(game: JobGame, choice: UpscalerChoice, confirmGe?: ConfirmGeTakeover, approved?: GeLaunchPlan, signal?: AbortSignal): Promise<UpscalerJob> {
  const { consent = analyticsConsent() } = game;
  try {
    if (choice.auto_repair_buildid || choice.auto_correction_ticket) return await beginInstall({ ...game, consent }, choice, confirmGe, approved, signal);
    // The launch options went back too, so what was already agreed about them is worked out again.
    const agreed = approved && (async (names: GeUpgrade[]) => names.every((name) => name in approved.expected));
    return await afterRecovery((again) => beginInstall({ ...game, consent }, choice, again && agreed || confirmGe, again ? undefined : approved, signal));
  } catch (error) {
    const code = upscalerErrorCode(error);
    if (!choice.auto_repair_buildid && !choice.auto_correction_ticket && !game.retryable?.has(code)) {
      trackProductEvent("feature_result", `${scalerFeature(choice, "install_scaler")}:${scalerFailure(code)}`, consent);
    }
    throw error;
  }
}

async function beginInstall(game: JobGame, choice: UpscalerChoice, confirmGe?: ConfirmGeTakeover, approved?: GeLaunchPlan, signal?: AbortSignal): Promise<UpscalerJob> {
  const request = { ...choice };
  const repairToken = request.auto_repair_buildid;
  const correctionToken = request.auto_correction_ticket;
  const automatic = repairToken ? { kind: "repair" as const, token: repairToken }
    : correctionToken ? { kind: "correction" as const, token: correctionToken } : undefined;
  const describe = getUpscalersGame(game.appid);
  const detail = await (automatic ? withUpscalerRpcDeadline(describe) : describe);
  const modLaunch = !game.isNonSteam && game.appid === SKYRIM_STEAM_APP_ID && !!detail?.skyrim_upscaling
    && !!detail.recipe_info?.mod_launch_exe && builds.some(({ id, engine }) => id === request.build && engine === "optiscaler");
  if (modLaunch) {
    if (detail?.skyrim_upscaling?.install_ready === false) throw new Error("skyrim_dependencies");
    const launchRead = readAppDetails(game.liveAppid);
    const launch = await (automatic ? withUpscalerRpcDeadline(launchRead) : launchRead).catch(() => null);
    const plan = typeof launch?.launch === "string" && planLaunchOverlay(launch.launch, {}, null, [], game.appid);
    if (!plan || launch?.launchKnown === false || parse(plan.value, game.appid).envAfter) throw new Error("mod_launch_conflict");
  }
  const preflight = detail?.launcher ? Promise.resolve(undefined) : preflightGe(game, request, confirmGe, approved);
  const gePlan = await (automatic ? withUpscalerRpcDeadline(preflight) : preflight);
  const protectedLaunch = !!gePlan || modLaunch;
  const required = protectedLaunch || !!detail?.recipe_info?.automatic_builds?.includes(request.build);
  signal?.throwIfAborted();
  const transition = automatic
    ? await prepareScalerTransition(game, "installed", required, protectedLaunch, { repairToken, correctionToken })
    : await prepareScalerTransition(game, "installed", required, protectedLaunch);
  if (signal?.aborted) {
    await transition?.finish(false);
    signal.throwIfAborted();
  }
  let job: UpscalerJob;
  try {
    const installing = installUpscaler(game.appid, { ...request });
    job = await (automatic ? withUpscalerRpcDeadline(installing) : installing);
  } catch (error) {
    if (!automatic) {
      await transition?.finish(false);
      throw transition?.previousRemoved ? new Error("transition_failed_clean") : error;
    }
    const current = await withUpscalerRpcDeadline(getUpscalersJob()).catch(() => undefined);
    if (current?.appid !== game.appid || current.automatic?.kind !== automatic.kind || current.automatic.token !== automatic.token) {
      transition?.detach?.();
      if (current === undefined || upscalerErrorCode(error) === "job_status_unavailable") {
        throw new Error("job_status_unavailable");
      }
      throw error;
    }
    job = current;
  }
  if (automatic && !job.automatic) job = { ...job, automatic };
  if (transition) transitions.set(job.id, transition);
  trackJob(job, game, automatic ? undefined : request, gePlan);
  return job;
}

/** Follows a job to the end even when the Quick Access Menu closes, then writes the game's launch options. */
export function trackJob(job: UpscalerJob, game: JobGame, request?: UpscalerChoice, gePlan?: GeLaunchPlan): void {
  // Jobs rediscovered after a reload have no permission from their original request.
  const { consent = request ? analyticsConsent() : null } = game;
  if (request && job.kind === "install") installRequests.set(job.appid, { jobId: job.id, choice: { ...request } });
  else if (installRequests.get(job.appid)?.jobId !== job.id) installRequests.delete(job.appid);
  if (tracked.has(job.id)) return;
  tracked.add(job.id);
  if (unseenNotices.get(job.appid)?.jobId !== job.id) unseenNotices.delete(job.appid);
  const automatic = !!job.automatic;
  let missedStatusReads = 0;
  let answered = Date.now();
  let gone = 0;
  let finishing = false;
  const timer = automatic ? undefined : globalThis.setInterval(poll, POLL_MS);
  const later = () => { if (automatic) globalThis.setTimeout(poll, POLL_MS); };
  const close = (next: UpscalerJob, notice: JobNotice) => {
    if (request && !automatic && job.kind === "install" && !game.retryable?.has(next.error ?? "")) {
      const result = next.state !== "done" ? scalerFailure(next.error ?? "")
        : !next.result || (notice && notice.key !== "up.kept") ? "launch_failed" : "configured";
      trackProductEvent("feature_result", `${scalerFeature(request, "install_scaler")}:${result}`, consent);
      if (next.state === "error" && (next.error === "prefix_unavailable" || next.error === "prefix_install_failed")) {
        trackProductEvent("operation_failed", `upscalers:${next.error}`, consent);
      }
    }
    if (timer !== undefined) globalThis.clearInterval(timer);
    tracked.delete(job.id);
    if (next.state === "done" || job.automatic) clearInstallRequest(job.appid, job.id);
    if (notice && !job.automatic) unseenNotices.set(job.appid, { jobId: job.id, notice });
    emit({ job: next, finished: true, notice });
  };
  const lost = (error: string) => {
    const transition = transitions.get(job.id);
    transitions.delete(job.id);
    transition?.detach?.();
    close({ ...job, state: "error", error }, null);
  };
  async function poll() {
    let next = await withUpscalerRpcDeadline(getUpscalersJob(job.id)).catch(() => undefined);
    if (finishing) return;
    if (next === undefined) {
      if (++missedStatusReads < MAX_MISSED_STATUS_READS || (!automatic && Date.now() - answered < MANUAL_SILENCE_MS)) later();
      else {
        finishing = true;
        lost("job_status_unavailable");
      }
      return;
    }
    missedStatusReads = 0;
    answered = Date.now();
    if (!next || next.id !== job.id) {
      if (automatic || ++gone >= MAX_MISSED_STATUS_READS) {
        finishing = true;
        lost("job_replaced");
      }
      return;
    }
    gone = 0;
    if (job.automatic && !next.automatic) next = { ...next, automatic: job.automatic };
    if (next.state === "running") {
      emit({ job: next, finished: false, notice: null });
      later();
      return;
    }
    finishing = true;
    const transition = transitions.get(job.id);
    let notice: JobNotice = null;
    if ((next.ge_transition || next.automatic?.frontend_transition) && !transition) {
      try {
        const checkpoint = next.automatic
          ? await prepareScalerTransition(game, "installed", true, false, { recoveryToken: next.automatic.token })
          : await prepareScalerTransition(game, "installed", true);
        await checkpoint?.finish(false);
        next = { ...next, state: "error", error: "transition_interrupted" };
        notice = { key: "up.error.transition_interrupted" };
      } catch (error) {
        const code = automatic ? upscalerErrorCode(error)
          : error instanceof Error ? error.message : "transition_restore_failed";
        const busy = code === "running" || code === "busy";
        if (automatic && (busy || code === "transition_token" || code === "job_status_unavailable")) {
          lost("job_status_unavailable");
          return;
        }
        if (busy) {
          finishing = false;
          later();
          return;
        }
        next = { ...next, state: "error", error: code };
        notice = { key: `up.error.${next.error}` };
      }
    } else {
      if (!transition || next.state === "done") {
        notice = await applyLaunch(next, { ...game, consent }, gePlan).catch(() => ({ key: "up.error.generic" }));
      }
      if (transition) {
        transitions.delete(job.id);
        const success = next.state === "done" && !!next.result && !notice;
        try {
          await transition.finish(success);
          if (!success && transition.previousRemoved) {
            next = { ...next, state: "error", error: "transition_failed_clean" };
            notice = { key: "up.error.transition_failed_clean" };
          } else if (!success && next.state === "done") {
            next = { ...next, state: "error", error: "transition_failed" };
            if (gePlan) notice = null;
          }
        } catch (error) {
          next = { ...next, state: "error", error: error instanceof Error ? error.message : "transition_restore_failed" };
          notice = { key: `up.error.${next.error}` };
        }
      }
    }
    close(next, notice);
  }
  later();
}

export async function resumeGeInstall(): Promise<void> {
  const job = await getUpscalersJob().catch(() => null);
  if (job?.ge_transition && !job.automatic) {
    trackJob(job, { appid: job.appid, liveAppid: job.ge_transition.live_appid, isNonSteam: job.ge_transition.non_steam });
  }
}

export function onJobUpdate(listener: (update: JobUpdate) => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** Wait for the tracked installer and its launch write; a timeout must not race a live installer. */
export function waitForJobCompletion(jobId: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = onJobUpdate((update) => {
      if (update.job.id !== jobId || !update.finished) return;
      stop();
      if (update.job.state !== "done") reject(new Error(update.job.error || "install_failed"));
      else if (!update.job.result || (update.notice && update.notice.key !== "up.kept")) reject(new Error("launch_failed"));
      else resolve();
    });
  });
}

function emit(update: JobUpdate) {
  for (const listener of listeners) listener(update);
}

async function applyLaunch(job: UpscalerJob, game: JobGame, gePlan?: GeLaunchPlan): Promise<JobNotice> {
  // The HD pack only writes into the recomp's mods: launch options stay as they are.
  if (job.kind === "mhgu_hd") return null;
  const result = job.state === "done" ? job.result : job.leftover ? { overrides: [], args: [], ...job.leftover } : undefined;
  if (!result || result.launcher) return result?.kept?.length ? { key: "up.kept", params: { count: result.kept.length } } : null;
  const appid = game.isNonSteam ? undefined : game.appid;
  const isSkyrim = appid === SKYRIM_STEAM_APP_ID;
  if (!result.overrides && !result.env && !(isSkyrim && result.wrappers) && !job.leftover && !gePlan) return null;
  const kind = job.state === "done" ? job.kind : "install";
  const env = kind === "install" ? Object.fromEntries(Object.entries(result.env ?? {}).filter((pair): pair is [string, string] => pair[1] !== null)) : {};
  // Anything else (an uninstall, an install without them) takes Panel's wrappers out again through the receipt.
  const wrappers = kind === "install" && job.state === "done" ? result.wrappers ?? [] : [];
  const managedSkyrim = isSkyrim && (!!env.PDC_LAUNCH_EXE || wrappers.includes(SKSE_WRAPPER));
  // FSR 4 through Proton is nothing but this switch: one the user had turned off gives way while it is chosen.
  const protonFsr4 = Object.keys(env).filter((name) => /^PROTON_FSR4/.test(name));
  let added: string[] = [];
  let addedOverrides: string[] = [];
  const managed = await applyManagedLaunch(game.appid, game.liveAppid, "upscaler", { env, wrappers, replaceEnv: protonFsr4 }, {
    consent: game.consent,
    restoring: job.state !== "done",
    isNonSteam: game.isNonSteam,
    ...(kind === "install" && job.state === "done" ? { gePlan } : {}),
    boundedRpc: !!job.automatic,
    ...(managedSkyrim || protonFsr4.length ? { requireComplete: true } : {}),
    ...(kind === "install" && job.state === "done" && transitions.has(job.id)
      ? { beforeApply: () => {
        const recording = recordUpscalerArgs(game.appid, added, addedOverrides, []);
        return (job.automatic ? withUpscalerRpcDeadline(recording) : recording).then(() => undefined);
      } } : {}),
    transform: (launch) => {
      const next = launchAfterJob(launch, { ...result, env: undefined }, kind, appid);
      if (!next) return null;
      added = next.added;
      addedOverrides = next.addedOverrides;
      return next.value;
    },
  });
  if (!managed.ok) {
    if (kind === "install" && job.state === "done") {
      const overrides = result.overrides ?? [];
      if (managedSkyrim) return { key: "up.error.mod_launch_conflict", params: {} };
      const value = `WINEDLLOVERRIDES="${overrides.map((o) => o.split("=")[0]).join(",")}=n,b" %command% ${(result.args ?? []).join(" ")}`;
      return { key: "up.launch.failed", params: { value: value.trim() } };
    }
    return { key: "up.error.generic" };
  }
  if (kind === "install" && job.state === "done" && !transitions.has(job.id)) {
    const recording = recordUpscalerArgs(game.appid, added, addedOverrides, []);
    await (job.automatic ? withUpscalerRpcDeadline(recording) : recording).catch(() => undefined);
  }
  return result.kept?.length ? { key: "up.kept", params: { count: result.kept.length } } : null;
}

/** Sets aside, restorable, an OptiScaler another tool put over Panel's. Any other file left behind is the game's. */
async function setAsideReplacedScaler(appid: string): Promise<boolean> {
  try {
    await adoptForeignUpscaler(appid);
    return true;
  } catch (error) {
    const code = upscalerErrorCode(error);
    if (code === "no_foreign") return false;
    throw code === "foreign_helix" ? new Error("foreign") : error;
  }
}

export async function saveExclusiveMakoProfile(game: JobGame, config: Partial<MakoProfile>, restoreMissing = false): Promise<void> {
  await afterRecovery(() => saveExclusiveMako(game, config, restoreMissing));
}

async function saveExclusiveMako(game: JobGame, config: Partial<MakoProfile>, restoreMissing: boolean): Promise<void> {
  const { consent = analyticsConsent() } = game;
  if (!config.scaling_enabled) {
    await saveMakoProfile(game.appid, game.liveAppid, config, game.isNonSteam, { restoreMissing, consent });
    return;
  }
  const detail = await getUpscalersGame(game.appid);
  const foreign = !detail.install && detail.analysis.foreign;
  if (foreign && detail.analysis.foreign_identity?.engine === "helixsr") throw new Error("foreign");
  const transition = await prepareScalerTransition({ ...game, consent }, "mako");
  let setAside = false;
  try {
    if (foreign) setAside = await setAsideReplacedScaler(game.appid);
    // The transition already took HelixSR out.
    if (detail.install && (await getUpscalersGame(game.appid)).install) {
      const job = await uninstallUpscaler(game.appid);
      const completed = waitForJobCompletion(job.id);
      trackJob(job, { ...game, consent });
      await completed;
      const result = await getUpscalersJob(job.id);
      if (result?.id !== job.id) throw new Error("foreign");
      if (result.result?.failed?.length) throw new Error("transition_failed");
      // It may sit under another name, with none of Panel's files left behind.
      if (result.result?.kept?.length || (await getUpscalersGame(game.appid)).analysis.foreign) setAside = await setAsideReplacedScaler(game.appid);
    }
    await saveMakoProfile(game.appid, game.liveAppid, config, game.isNonSteam, { restoreMissing, consent });
  } catch (error) {
    // Back first: the checkpoint only restores a game whose files are where it left them.
    if (setAside) await restoreForeignUpscaler(game.appid).catch(() => undefined);
    await transition?.finish(false);
    throw transition?.previousRemoved ? new Error("transition_failed_clean") : error;
  }
  await transition?.finish(true);
}
