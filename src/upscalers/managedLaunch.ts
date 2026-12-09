import { getUpscalerLaunchReceipt, setUpscalerLaunchReceipt } from "../api";
import { SKYRIM_STEAM_APP_ID, SKSE_WRAPPER } from "../launch/compose";
import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { withUpscalerRpcDeadline } from "./rpcDeadline";
import { recordUiEvent } from "../system/uiEvents";
import { GE_OVERLAP_KEYS, geLaunchOverlay, planLaunchOverlay, type GeLaunchPlan, type LaunchOverlay, type LaunchOverlayPlan, type LaunchReceipt } from "./launchOwnership";

export interface ManagedLaunchResult {
  ok: boolean;
  pending?: boolean;
  preserved: LaunchOverlayPlan["preserved"];
}
export interface ManagedLaunchOptions {
  isNonSteam?: boolean;
  transform?: (launch: string) => string | null;
  requireComplete?: boolean;
  restoreMissing?: boolean;
  beforeApply?: () => Promise<void>;
  boundedRpc?: boolean;
  gePlan?: GeLaunchPlan;
  rollbackGe?: { prior: LaunchReceipt["env"]; launchUnchanged: boolean };
}

const writing = new Set<string>();

async function confirmed(liveAppid: number, value: string): Promise<boolean> {
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await new Promise((resolve) => setTimeout(resolve, 120));
    if ((await readAppDetails(liveAppid, 400).catch(() => null))?.launch === value) return true;
  }
  return false;
}

function intentReceipt(previous: LaunchReceipt | null, next: LaunchReceipt): LaunchReceipt {
  const env = new Map(previous?.env.map(entry => [entry.name, entry]) ?? []);
  for (const entry of next.env) env.set(entry.name, entry);
  return {
    ...next,
    pending: true,
    env: [...env.values()],
    wrappers: next.wrappers.added.length ? next.wrappers : previous?.wrappers ?? next.wrappers,
  };
}

export async function applyManagedLaunch(appid: string, liveAppid: number, owner: "lsfg" | "mako" | "upscaler", desired: LaunchOverlay, options: ManagedLaunchOptions = {}): Promise<ManagedLaunchResult> {
  let preserved: ManagedLaunchResult["preserved"] = { env: [], wrappers: [] };
  let pending = false;
  const rpc = <T>(result: Promise<T>) => options.boundedRpc ? withUpscalerRpcDeadline(result) : result;
  const finish = (ok: boolean, reason: string, restoredMissing = 0): ManagedLaunchResult => {
    recordUiEvent("upscalers", "launch", { appid: liveAppid, owner, reason, preservedEnv: preserved.env.length, preservedWrappers: preserved.wrappers.length, ...(restoredMissing ? { restoredMissing } : {}) }, ok);
    return { ok, preserved, ...(pending ? { pending: true } : {}) };
  };
  if (writing.has(appid)) return finish(false, "busy");
  writing.add(appid);
  try {
    const [details, receipt] = await Promise.all([readAppDetails(liveAppid), rpc(getUpscalerLaunchReceipt(appid, owner))]);
    pending = !!receipt?.pending;
    const nonSteam = options.isNonSteam ?? (appid.startsWith("ns:") || liveAppid > 0x7fffffff);
    const launchAppid = nonSteam ? undefined : appid;
    const skse = launchAppid === SKYRIM_STEAM_APP_ID && (desired.wrappers?.includes(SKSE_WRAPPER)
      || receipt?.wrappers.added.includes(SKSE_WRAPPER) || desired.env?.PDC_LAUNCH_EXE
      || receipt?.env.some(({ name }) => name === "PDC_LAUNCH_EXE"));
    const requireKnown = options.gePlan || options.rollbackGe || skse || (options.restoreMissing && receipt);
    if (options.rollbackGe?.launchUnchanged && !options.rollbackGe.prior.length
      && !receipt?.env.length && !receipt?.wrappers.added.length && !pending) return finish(true, "unchanged");
    if (!details || (requireKnown && details.launchKnown === false)) return finish(false, "unreadable");
    const transformed = options.transform ? options.transform(details.launch) : details.launch;
    const overlay = transformed === null ? null : options.gePlan ? geLaunchOverlay(details.launch, desired, receipt, options.gePlan, launchAppid) : desired;
    const plan = transformed === null || overlay === null ? null : planLaunchOverlay(transformed, overlay, receipt, options.rollbackGe?.prior, launchAppid, options.restoreMissing);
    if (!plan) return finish(false, "ambiguous");
    preserved = plan.preserved;
    const externalEnv = options.rollbackGe
      ? preserved.env.filter((name) => !GE_OVERLAP_KEYS.some((key) => key === name))
      : preserved.env;
    if (options.requireComplete && (externalEnv.length || preserved.wrappers.length)) return finish(false, "external_parameters");
    if (options.gePlan?.requested.some((key) => overlay?.replaceEnv?.includes(key) && preserved.env.includes(key))) {
      return finish(false, "external_parameters");
    }
    const matchesInitial = async () => {
      const current = await readAppDetails(liveAppid).catch(() => null);
      return current?.launch === details.launch && (!requireKnown || current.launchKnown !== false);
    };
    if (!await matchesInitial()) return finish(false, "changed_during_read");
    await options.beforeApply?.();
    if (plan.value !== details.launch) {
      const savedIntent = await rpc(setUpscalerLaunchReceipt(appid, owner, intentReceipt(receipt, plan.receipt))).catch(() => false);
      if (!savedIntent) return finish(false, "intent_failed");
      if (!await matchesInitial()) {
        await rpc(setUpscalerLaunchReceipt(appid, owner, receipt ?? { version: 1, env: [], wrappers: { before: [], applied: [], added: [] } })).catch(() => false);
        return finish(false, "changed_before_write");
      }
      pending = true;
      if (!writeLaunchOptions(liveAppid, plan.value, nonSteam, true)) return finish(false, "write_unconfirmed");
      if (!await confirmed(liveAppid, plan.value)) return finish(false, "unconfirmed");
    }
    const saved = await rpc(setUpscalerLaunchReceipt(appid, owner, plan.receipt)).catch(() => false);
    if (!saved) return finish(false, "receipt_failed");
    pending = false;
    return finish(true, "confirmed", plan.restoredMissing);
  } catch {
    return finish(false, "unavailable");
  } finally {
    writing.delete(appid);
  }
}
