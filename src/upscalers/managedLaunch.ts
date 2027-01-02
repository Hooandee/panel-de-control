import { getMakoStatus, getUpscalerLaunchReceipt, setUpscalerLaunchReceipt } from "../api";
import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { launchShape, parse, serialize, shortcutLaunch, unreadableCause } from "../launch/compose";
import { launchAfterJob, type LaunchChange } from "./model";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import { recordUiEvent } from "../system/uiEvents";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { EMPTY_RECEIPT, mergedReceipts, planGenerators, withPart } from "./generatorLaunch";
import { GE_OVERLAP_KEYS, geLaunchOverlay, planLaunchOverlay, type GeLaunchPlan, type LaunchOverlay, type LaunchOverlayPlan, type LaunchReceipt } from "./launchOwnership";

export interface ManagedLaunchResult {
  ok: boolean;
  pending?: boolean;
  /** Trying again can't change it: the launch options hold something only the user can edit. */
  settled?: boolean;
  preserved: LaunchOverlayPlan["preserved"];
}
export interface ManagedLaunchOptions {
  consent?: Consent;
  restoring?: boolean;
  /** Panel brings a generator's options up to date by itself: the one in use stays the one in use. */
  refresh?: boolean;
  recipe?: LaunchChange | null;
  isNonSteam?: boolean;
  transform?: (launch: string) => string | null;
  requireComplete?: boolean;
  restoreMissing?: boolean;
  beforeApply?: () => Promise<void>;
  cancelled?: () => boolean;
  boundedRpc?: boolean;
  gePlan?: GeLaunchPlan;
  rollbackGe?: { prior: LaunchReceipt["env"]; launchUnchanged: boolean };
}

const writing = new Set<string>();

export async function confirmed(liveAppid: number, value: string, attempts = 3, wanted = () => true): Promise<boolean> {
  for (let attempt = 0; attempt < attempts && wanted(); attempt++) {
    if (attempt) await new Promise((resolve) => setTimeout(resolve, 120));
    const details = await readAppDetails(liveAppid, 400, false).catch(() => null);
    if (details?.launch === value && details.launchKnown !== false) return true;
  }
  return false;
}

function intentReceipt(previous: LaunchReceipt | null, next: LaunchReceipt): LaunchReceipt {
  const env = new Map(previous?.env.map(entry => [entry.name, entry]) ?? []);
  for (const entry of next.env) env.set(entry.name, entry);
  const { parts: _parts, generator: _generator, ...written } = next;
  return {
    ...written,
    ...(previous?.parts ? { parts: previous.parts, generator: previous.generator } : {}),
    ...(previous?.recipe && !next.recipe ? { recipe: previous.recipe } : {}),
    pending: true,
    env: [...env.values()],
    wrappers: next.wrappers.added.length || next.wrappers.before.length > next.wrappers.applied.length ? next.wrappers : previous?.wrappers ?? next.wrappers,
  };
}

function recipePlan(launch: string, desired: LaunchChange | null, previous?: LaunchReceipt["recipe"]) {
  const parsed = parse(launch);
  if (parsed.malformed || parsed.envAfter) return null;
  const flags = parsed.suffix.map(token => token.replace(/^(['"])(.*)\1$/, "$2").toLowerCase());
  if (desired?.args?.includes("-dx12") && flags.some(flag => ["-dx11", "-d3d11", "-vulkan"].includes(flag))) return null;
  const removed = previous?.args.filter(arg => parsed.suffix.filter(token => token === arg).length === 1);
  const args = desired?.args?.filter(arg => removed?.includes(arg) || !flags.includes(arg));
  const next = launchAfterJob(launch, desired
    ? { ...desired, args, removed_args: removed, removed_overrides: previous?.overrides }
    : { ...previous, args: removed }, desired ? "install" : "uninstall");
  if (!next) return null;
  const plan = planLaunchOverlay(next.value, {});
  if (!plan) return null;
  const command = previous?.command ?? parsed.hasCommand;
  if (desired) plan.receipt.recipe = { args: next.added, overrides: next.addedOverrides, command };
  else if (!command) plan.value = serialize({ ...parse(plan.value), hasCommand: false });
  else if (!plan.value && parsed.hasCommand) plan.value = "%command%";
  return plan;
}

/** The one record Panel's generators share; an earlier Panel kept one for each. */
export async function readGeneratorReceipt(appid: string, launch: string, steamAppid?: string): Promise<LaunchReceipt | null> {
  const [shared, lsfg, mako] = await Promise.all([getUpscalerLaunchReceipt(appid, "generator"), getUpscalerLaunchReceipt(appid, "lsfg"), getUpscalerLaunchReceipt(appid, "mako")]);
  if (shared) return shared;
  // That record doesn't say whether Mako generated or only scaled.
  const profile = mako?.wrappers.added.length ? (await getMakoStatus(appid))?.profiles[appid] : null;
  return mergedReceipts(launch, lsfg, mako, steamAppid, profile ? profile.enabled !== false : undefined);
}

export async function applyManagedLaunch(appid: string, liveAppid: number, owner: "lsfg" | "mako" | "upscaler" | "eclipse", desired: LaunchOverlay, options: ManagedLaunchOptions = {}): Promise<ManagedLaunchResult> {
  let preserved: ManagedLaunchResult["preserved"] = { env: [], wrappers: [] };
  const { consent = analyticsConsent() } = options;
  let pending = false;
  let shapes: { from: string; to: string } | undefined;
  const rpc = <T>(result: Promise<T>) => options.boundedRpc ? withUpscalerRpcDeadline(result) : result;
  const finish = (ok: boolean, reason: string, restoredMissing = 0, cause?: string): ManagedLaunchResult => {
    if (ok && (options.restoring || options.rollbackGe)) reason = "restored";
    recordUiEvent("upscalers", "launch", { appid: liveAppid, owner, reason, ...shapes, preservedEnv: preserved.env.length, preservedWrappers: preserved.wrappers.length, ...(preserved.env.length ? { kept: preserved.env.join(" ") } : {}), ...(restoredMissing ? { restoredMissing } : {}), ...(cause ? { cause } : {}) }, ok, consent);
    return { ok, preserved, ...(pending ? { pending: true } : {}), ...(!ok && ["ambiguous", "external_parameters"].includes(reason) ? { settled: true } : {}) };
  };
  if (writing.has(appid)) return finish(false, "busy");
  writing.add(appid);
  try {
    const generator = owner === "lsfg" || owner === "mako" ? owner : null;
    const record = generator ? "generator" : owner;
    const nonSteam = options.isNonSteam ?? (appid.startsWith("ns:") || liveAppid > 0x7fffffff);
    const launchAppid = nonSteam ? undefined : appid;
    const [details, stored] = await Promise.all([readAppDetails(liveAppid, 1200, false), generator ? null : rpc(getUpscalerLaunchReceipt(appid, owner))]);
    const receipt = generator ? await rpc(readGeneratorReceipt(appid, details?.launch ?? "", launchAppid)) : stored;
    pending = !!receipt?.pending;
    if (owner === "eclipse" && !pending && !!receipt?.recipe === !!options.recipe) return finish(true, "unchanged");
    if (options.rollbackGe?.launchUnchanged && !options.rollbackGe.prior.length
      && !receipt?.env.length && !receipt?.wrappers.added.length && !pending) return finish(true, "unchanged");
    if (!details || details.launchKnown === false) return finish(false, "unreadable");
    const transformed = options.transform ? options.transform(details.launch) : details.launch;
    const overlay = transformed === null ? null : options.gePlan ? geLaunchOverlay(details.launch, desired, receipt, options.gePlan, launchAppid) : desired;
    const active = !!Object.keys(desired.env ?? {}).length || !!desired.wrappers?.length;
    const part = active ? { env: desired.env ?? {}, wrappers: desired.wrappers ?? [], generates: desired.generates !== false } : null;
    const plan = owner === "eclipse" ? recipePlan(details.launch, options.recipe ?? null, receipt?.recipe)
      : generator ? planGenerators(details.launch, receipt, withPart(receipt, generator, part, options.refresh), launchAppid, options.restoreMissing)
      : transformed === null || overlay === null ? null : planLaunchOverlay(transformed, overlay, receipt, options.rollbackGe?.prior, launchAppid, options.restoreMissing);
    if (!plan) return finish(false, "ambiguous", 0, unreadableCause(details.launch, launchAppid));
    if (nonSteam) plan.value = shortcutLaunch(plan.value);
    preserved = plan.preserved;
    const externalEnv = options.rollbackGe
      ? preserved.env.filter((name) => !GE_OVERLAP_KEYS.some((key) => key === name))
      : preserved.env;
    // What is left over from an earlier choice and Panel no longer asks for cannot stop the new one.
    const blocksEnv = externalEnv.some((name) => overlay?.env?.[name] !== undefined);
    if (options.requireComplete && (blocksEnv || preserved.wrappers.length)) return finish(false, "external_parameters");
    if (options.gePlan?.requested.some((key) => overlay?.replaceEnv?.includes(key) && preserved.env.includes(key))) {
      return finish(false, "external_parameters");
    }
    const matchesInitial = async () => {
      const current = await readAppDetails(liveAppid, 1200, false).catch(() => null);
      return current?.launch === details.launch && current.launchKnown !== false;
    };
    if (!await matchesInitial()) return finish(false, "changed_during_read");
    await options.beforeApply?.();
    if (plan.value !== details.launch) {
      shapes = { from: launchShape(details.launch, launchAppid), to: launchShape(plan.value, launchAppid) };
      const savedIntent = await rpc(setUpscalerLaunchReceipt(appid, record, intentReceipt(receipt, plan.receipt))).catch(() => false);
      if (!savedIntent) return finish(false, "intent_failed");
      if (!await matchesInitial() || options.cancelled?.()) {
        await rpc(setUpscalerLaunchReceipt(appid, record, receipt ?? EMPTY_RECEIPT)).catch(() => false);
        return finish(false, "changed_before_write");
      }
      pending = true;
      if (!writeLaunchOptions(liveAppid, plan.value, nonSteam, true)) return finish(false, "write_unconfirmed");
      if (!await confirmed(liveAppid, plan.value)) return finish(false, "unconfirmed");
    }
    const saved = await rpc(setUpscalerLaunchReceipt(appid, record, plan.receipt)).catch(() => false);
    if (!saved) return finish(false, "receipt_failed");
    pending = false;
    return finish(true, "confirmed", plan.restoredMissing);
  } catch {
    return finish(false, "unavailable");
  } finally {
    writing.delete(appid);
  }
}
