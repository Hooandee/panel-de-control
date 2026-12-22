import { findClassByName, findModule } from "@decky/ui";
import { translateSteamClass } from "../../platform/steamClass";

const cache = new Map<string, string>();
const homeClasses = new Map([
  ["BasicHome", "gamepadui_BasicHome_3LYP1"],
  ["RecentGamesContainer", "gamepadhomerecentgames_RecentGamesContainer_2_cRk"],
  ["RecentGamesBackground", "gamepadhomerecentgames_RecentGamesBackground_1SRox"],
  ["RecentGamesBackgroundImages", "gamepadhomerecentgames_RecentGamesBackgroundImages_30D-8"],
]);

/** Resolves a Steam CSS module key (e.g. "BasicHome") to its hashed class; hashes change per Steam build. */
export function steamClass(key: string): string | null {
  // Vite strips CSS module keys. The bridge may arrive after Ambiente starts.
  const alias = homeClasses.get(key);
  const translated = alias && translateSteamClass(alias);
  if (translated && translated !== alias) return translated;
  if (cache.has(key)) return cache.get(key) ?? null;
  let value: string | null = null;
  try {
    const mod = findModule((m: unknown) => !!m && typeof m === "object" && typeof (m as Record<string, unknown>)[key] === "string");
    value = mod ? (mod as Record<string, string>)[key] : null;
  } catch {
    value = null;
  }
  // Steam's Vite client exposes BasicHome in Decky's CSS map, not the module exports.
  if (!value) {
    try { value = findClassByName?.(key) || null; } catch { return null; }
  }
  if (value) cache.set(key, value);
  return value;
}

export function clearSteamClassCache(): void {
  cache.clear();
}
