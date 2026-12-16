import { setEclipseMod } from "../api";
import { applyManagedLaunch } from "./managedLaunch";
import type { GameDetail } from "./types";

const recipes = new Map([
  ["12210", { overrides: ["dinput8=n,b", "d3d9=n,b"], args: [] }],
  ["1790600", { overrides: ["dxgi=n,b"], args: ["-dx12"] }],
]);

const changing = new Set<string>();
const recovering = new Map<string, Promise<void>>();

async function sync(appid: string, active: boolean) {
  const recipe = recipes.get(appid);
  if (!recipe) return;
  const result = await applyManagedLaunch(appid, Number(appid), "eclipse", {}, { recipe: active ? recipe : null });
  if (!result.ok) throw new Error("mod_launch_conflict");
}

export async function recoverEclipse(appid: string, state: NonNullable<GameDetail["eclipse"]>["state"]) {
  if (state === "changed" || changing.has(appid)) return;
  const pending = recovering.get(appid);
  if (pending) return pending;
  const recovery = sync(appid, state === "active").finally(() => recovering.delete(appid));
  recovering.set(appid, recovery);
  return recovery;
}

export async function changeEclipse(appid: string, path: string | null) {
  if (changing.has(appid)) throw new Error("busy");
  changing.add(appid);
  try {
    await recovering.get(appid)?.catch(() => undefined);
    if (path !== null && recipes.has(appid)) await sync(appid, false);
    const detail = await setEclipseMod(appid, path);
    try {
      await sync(appid, path !== null);
    } catch (error) {
      if (path !== null) {
        await setEclipseMod(appid, null);
        await sync(appid, false);
      }
      throw error;
    }
    return detail;
  } finally {
    changing.delete(appid);
  }
}
