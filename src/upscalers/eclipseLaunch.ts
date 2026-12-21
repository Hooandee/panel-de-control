import { setEclipseMod } from "../api";
import { applyManagedLaunch } from "./managedLaunch";
import { analyticsConsent, trackProductEvent, type Consent } from "../system/productAnalytics";
import type { GameDetail } from "./types";

const recipes = new Map([
  ["12210", { name: "DLSS-IV 1.3.0 + FusionFix 5.1.2", overrides: ["dinput8=n,b", "d3d9=n,b"], args: [] }],
  ["1790600", { name: "DBSZ Upscaler 1.4.0", overrides: ["dxgi=n,b"], args: ["-dx12"] }],
]);

export const standaloneName = (appid: string) => recipes.get(appid)?.name ?? null;

const changing = new Set<string>();
const recovering = new Map<string, Promise<void>>();

async function sync(appid: string, active: boolean, consent: Consent, restoring: boolean) {
  const recipe = recipes.get(appid);
  if (!recipe) return;
  const result = await applyManagedLaunch(appid, Number(appid), "eclipse", {}, { recipe: active ? recipe : null, consent, restoring });
  if (!result.ok) throw new Error("mod_launch_conflict");
}

export async function recoverEclipse(appid: string, state: NonNullable<GameDetail["eclipse"]>["state"]) {
  if (!recipes.has(appid) || state === "changed" || changing.has(appid)) return;
  const pending = recovering.get(appid);
  if (pending) return pending;
  const recovery = sync(appid, state === "active", null, true).finally(() => recovering.delete(appid));
  recovering.set(appid, recovery);
  return recovery;
}

export async function changeEclipse(appid: string, path: string | null, expected?: string) {
  if (changing.has(appid)) throw new Error("busy");
  changing.add(appid);
  const consent = analyticsConsent();
  const rar = path?.toLowerCase().endsWith(".rar");
  try {
    await recovering.get(appid)?.catch(() => undefined);
    const detail = await (expected === undefined ? setEclipseMod(appid, path) : setEclipseMod(appid, path, expected));
    await sync(appid, path !== null, consent, false).catch(async error => {
      if (path !== null) {
        await setEclipseMod(appid, null);
        await sync(appid, false, consent, true);
      }
      throw error;
    });
    if (rar) trackProductEvent("operation_succeeded", "upscalers:eclipse_rar", consent);
    return detail;
  } catch (error) {
    if (rar) trackProductEvent("operation_failed", "upscalers:eclipse_rar", consent);
    throw error;
  } finally {
    changing.delete(appid);
  }
}
