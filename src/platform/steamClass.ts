export const STEAM_CLASS_BRIDGE_KEY = "__pdcSteamClassBridge";

/** Steam can finish loading the class map after the first Home render. */
export function translateSteamClass(alias: string): string | undefined {
  const bridge = (globalThis as {
    [STEAM_CLASS_BRIDGE_KEY]?: { translate?(name: string): string };
  })[STEAM_CLASS_BRIDGE_KEY];
  return bridge?.translate?.(alias);
}
