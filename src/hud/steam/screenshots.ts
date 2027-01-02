import { callable } from "@decky/api";
import { hudBackgroundSource } from "../backgroundSource";

export interface HudShot { id: string; appid: number; mtime: number; name?: string }

export { THUMB_WIDTH, STAGE_WIDTH } from "../backgroundSource";
const KEPT = 40;

const list = callable<[], HudShot[]>("list_hud_screenshots");
const get = callable<[string, number], string | null>("get_hud_screenshot");

const cache = new Map<string, Promise<string | null>>();

/** The user's own Steam screenshots, newest first; empty when there are none or the backend cannot read them. */
export async function listShots(): Promise<HudShot[]> {
  try {
    const shots = hudBackgroundSource ? (await hudBackgroundSource.catalog()).shots : await list();
    return Array.isArray(shots) ? shots : [];
  } catch {
    return [];
  }
}

/** One screenshot reduced to `width`; a miss is never remembered, so a later try can succeed. */
export function loadShot(id: string, width: number): Promise<string | null> {
  const key = `${width}:${id}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const pending = (hudBackgroundSource ? hudBackgroundSource.image("shot", id, width) : get(id, width)).then((url) => (typeof url === "string" ? url : null), () => null);
  cache.set(key, pending);
  void pending.then((url) => { if (url === null) cache.delete(key); });
  while (cache.size > KEPT) cache.delete(cache.keys().next().value as string);
  return pending;
}
